"""Payment API with two endpoints that do the same job:

  POST /naive/pay   check an in-memory cache, charge, remember the response
  POST /pay         durable idempotency record, atomic claim, stable downstream key,
                    leases, unknown-outcome handling and a reconciler

The provider is a separate service (../provider). Nothing here touches real money.
"""
import hashlib, json, os, threading, time, uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import httpx
import psycopg
from psycopg.types.json import Jsonb
from fastapi import FastAPI, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel

DSN = os.environ.get("API_DSN", "postgresql://demo:demo@localhost:5433/payments")
PROVIDER_URL = os.environ.get("PROVIDER_URL", "http://localhost:8102")
PROVIDER_TIMEOUT = float(os.environ.get("PROVIDER_TIMEOUT_SECONDS", 0.7))
LEASE_SECONDS = float(os.environ.get("LEASE_SECONDS", 30))
IDEM_TTL = float(os.environ.get("IDEM_TTL_SECONDS", 24 * 3600))
RECONCILE_INTERVAL = float(os.environ.get("RECONCILE_INTERVAL_SECONDS", 5))
OPERATION = "pay"
WORKER = uuid.uuid4().hex[:8]  # identifies this process as a lease owner

SCHEMA = """
CREATE TABLE IF NOT EXISTS payments (
  id                  BIGSERIAL PRIMARY KEY,
  customer            TEXT NOT NULL,
  item                TEXT NOT NULL,
  amount_cents        INTEGER NOT NULL,
  provider_charge_id  TEXT NOT NULL,
  via                 TEXT NOT NULL,
  created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- one row per provider charge on the resilient path
CREATE UNIQUE INDEX IF NOT EXISTS payments_charge_once ON payments (provider_charge_id) WHERE via = 'resilient';

CREATE TABLE IF NOT EXISTS idempotency_records (
  customer         TEXT NOT NULL,          -- scoped to the authenticated caller...
  operation        TEXT NOT NULL,          -- ...and to the operation
  idem_key         TEXT NOT NULL,
  request_hash     TEXT NOT NULL,          -- detects "same key, different request"
  request_body     JSONB NOT NULL,         -- lets the reconciler finish the job
  status           TEXT NOT NULL,          -- in_progress | succeeded | failed | unknown
  response_code    INTEGER,
  response_body    JSONB,
  lease_owner      TEXT,
  lease_expires_at TIMESTAMPTZ,
  attempts         INTEGER NOT NULL DEFAULT 1,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  expires_at       TIMESTAMPTZ NOT NULL,   -- retention: after this the key is forgotten
  PRIMARY KEY (customer, operation, idem_key)
);
CREATE TABLE IF NOT EXISTS faults (name TEXT PRIMARY KEY, remaining INTEGER NOT NULL);
"""


def db():
    return psycopg.connect(DSN)


def now():
    return datetime.now(timezone.utc)


def take_fault(name: str) -> bool:
    with db() as c:
        return c.execute("UPDATE faults SET remaining = remaining - 1 WHERE name = %s AND remaining > 0 RETURNING 1", (name,)).fetchone() is not None


def crash_if(name: str):
    if take_fault(name):
        os._exit(1)  # the process dies on the spot: no cleanup, no response


class PayIn(BaseModel):
    item: str
    amount_cents: int


def request_hash(body: PayIn) -> str:
    return hashlib.sha256(json.dumps(body.model_dump(), sort_keys=True).encode()).hexdigest()


# ----------------------------------------------------------------------------
# NAIVE: remember successful responses in memory
# ----------------------------------------------------------------------------
_cache: dict[str, dict] = {}


def naive_pay(body: PayIn, customer: str, idem_key: str | None):
    if idem_key and idem_key in _cache:                      # 1. seen it? replay
        return JSONResponse(_cache[idem_key], status_code=200, headers={"Idempotent-Replay": "true"})
    try:                                                      # 2. charge
        r = httpx.post(f"{PROVIDER_URL}/charges", json={"customer": customer, "amount_cents": body.amount_cents}, timeout=PROVIDER_TIMEOUT)
    except httpx.HTTPError:
        return JSONResponse({"error": "payment provider timed out"}, status_code=504)
    if r.status_code >= 400:
        return JSONResponse(r.json(), status_code=r.status_code)
    crash_if("crash_after_charge")
    result = {"status": "succeeded", "charge_id": r.json()["charge_id"], "amount_cents": body.amount_cents}
    with db() as c:                                           # 3. record
        c.execute("INSERT INTO payments (customer, item, amount_cents, provider_charge_id, via) VALUES (%s, %s, %s, %s, 'naive')",
                  (customer, body.item, body.amount_cents, result["charge_id"]))
    if idem_key:
        _cache[idem_key] = result                             # 4. remember
    if take_fault("lose_response"):
        return JSONResponse({"error": "gateway timeout"}, status_code=504)
    return JSONResponse(result, status_code=201)


# ----------------------------------------------------------------------------
# RESILIENT
# ----------------------------------------------------------------------------
CLAIM = """
INSERT INTO idempotency_records
  (customer, operation, idem_key, request_hash, request_body, status, lease_owner, lease_expires_at, expires_at)
VALUES (%s, %s, %s, %s, %s, 'in_progress', %s, %s, %s)
ON CONFLICT (customer, operation, idem_key) DO NOTHING
RETURNING 1
"""


def claim(customer: str, idem_key: str, body: PayIn):
    """Atomically become the one request allowed to run this operation.

    Returns ("run", None) if we hold the lease, or ("respond", JSONResponse) otherwise.
    """
    h, t = request_hash(body), now()
    lease_until, keep_until = t + timedelta(seconds=LEASE_SECONDS), t + timedelta(seconds=IDEM_TTL)
    args = (customer, OPERATION, idem_key, h, Jsonb(body.model_dump()), WORKER, lease_until, keep_until)
    with db() as c:
        if c.execute(CLAIM, args).fetchone():
            return "run", None                                     # first time we've seen this key
        rec = c.execute(
            """SELECT request_hash, status, response_code, response_body, lease_expires_at, expires_at
               FROM idempotency_records WHERE customer = %s AND operation = %s AND idem_key = %s FOR UPDATE""",
            (customer, OPERATION, idem_key)).fetchone()
        rhash, status, code, resp, lease_exp, expires = rec
        if expires <= t:                                           # retention passed: the key is forgotten
            c.execute("DELETE FROM idempotency_records WHERE customer = %s AND operation = %s AND idem_key = %s", (customer, OPERATION, idem_key))
            c.execute(CLAIM, args)
            return "run", None
        if rhash != h:
            return "respond", JSONResponse({"error": "this Idempotency-Key was already used with a different request"}, status_code=422)
        if status in ("succeeded", "failed"):
            return "respond", JSONResponse(resp, status_code=200 if status == "succeeded" else code, headers={"Idempotent-Replay": "true"})
        if status == "in_progress" and lease_exp > t:
            return "respond", JSONResponse({"status": "in_progress", "detail": "the original request is still running"}, status_code=409, headers={"Retry-After": "1"})
        # 'unknown', or 'in_progress' whose owner died (lease ran out): take over
        c.execute(
            """UPDATE idempotency_records SET status = 'in_progress', lease_owner = %s, lease_expires_at = %s, attempts = attempts + 1
               WHERE customer = %s AND operation = %s AND idem_key = %s""",
            (WORKER, lease_until, customer, OPERATION, idem_key))
        return "run", None


def finish(customer: str, idem_key: str, status: str, code: int, resp: dict):
    with db() as c:
        c.execute(
            """UPDATE idempotency_records SET status = %s, response_code = %s, response_body = %s, lease_owner = NULL, lease_expires_at = NULL
               WHERE customer = %s AND operation = %s AND idem_key = %s AND status <> 'succeeded'""",
            (status, code, Jsonb(resp), customer, OPERATION, idem_key))


def run_payment(customer: str, idem_key: str, body: PayIn) -> JSONResponse:
    """Do the work for an operation we hold the lease on. Safe to run more than once."""
    downstream_key = f"{customer}:{OPERATION}:{idem_key}"         # stable: every attempt sends the same key
    try:
        r = httpx.post(f"{PROVIDER_URL}/charges", json={"customer": customer, "amount_cents": body.amount_cents},
                       headers={"Idempotency-Key": downstream_key}, timeout=PROVIDER_TIMEOUT)
    except httpx.HTTPError:
        r = None
    if r is None or r.status_code >= 500:
        # We do not know whether the money moved. Say so, and let a retry or the reconciler find out.
        resp = {"status": "unknown", "detail": "payment outcome not known yet; retry with the same Idempotency-Key"}
        finish(customer, idem_key, "unknown", 202, resp)
        return JSONResponse(resp, status_code=202, headers={"Retry-After": "1"})
    if r.status_code >= 400:                                       # a definite "no": terminal, replayed on retry
        resp = {"status": "failed", **r.json()}
        finish(customer, idem_key, "failed", r.status_code, resp)
        return JSONResponse(resp, status_code=r.status_code)

    crash_if("crash_after_charge")                                 # charged, but nothing recorded locally yet

    resp = {"status": "succeeded", "charge_id": r.json()["charge_id"], "amount_cents": body.amount_cents}
    with db() as c:                                                # payment row + idempotency record commit together
        c.execute(
            """INSERT INTO payments (customer, item, amount_cents, provider_charge_id, via) VALUES (%s, %s, %s, %s, 'resilient')
               ON CONFLICT (provider_charge_id) WHERE via = 'resilient' DO NOTHING""",
            (customer, body.item, body.amount_cents, resp["charge_id"]))
        c.execute(
            """UPDATE idempotency_records SET status = 'succeeded', response_code = 201, response_body = %s, lease_owner = NULL, lease_expires_at = NULL
               WHERE customer = %s AND operation = %s AND idem_key = %s""",
            (Jsonb(resp), customer, OPERATION, idem_key))
    if take_fault("lose_response"):
        return JSONResponse({"error": "gateway timeout"}, status_code=504)
    return JSONResponse(resp, status_code=201)


def reconcile_once() -> int:
    """Finish operations nobody is working on: unknown outcomes and dead owners' leases."""
    t, done = now(), 0
    with db() as c:
        rows = c.execute(
            """UPDATE idempotency_records SET status = 'in_progress', lease_owner = %s, lease_expires_at = %s, attempts = attempts + 1
               WHERE (customer, operation, idem_key) IN (
                 SELECT customer, operation, idem_key FROM idempotency_records
                 WHERE (status = 'unknown' OR (status = 'in_progress' AND lease_expires_at <= %s)) AND expires_at > %s
                 FOR UPDATE SKIP LOCKED)
               RETURNING customer, idem_key, request_body""",
            (WORKER, t + timedelta(seconds=LEASE_SECONDS), t, t)).fetchall()
    for customer, idem_key, body in rows:
        run_payment(customer, idem_key, PayIn(**body))
        done += 1
    return done


def reconcile_loop():
    while True:
        time.sleep(RECONCILE_INTERVAL)
        try:
            reconcile_once()
        except Exception:
            pass


@asynccontextmanager
async def lifespan(app):
    with db() as c:
        c.execute(SCHEMA)
    if RECONCILE_INTERVAL > 0:
        threading.Thread(target=reconcile_loop, daemon=True).start()
    yield


app = FastAPI(title="Payment API", lifespan=lifespan)


@app.post("/naive/pay")
def naive_endpoint(body: PayIn, x_customer: str = Header(), idempotency_key: str | None = Header(default=None)):
    return naive_pay(body, x_customer, idempotency_key)


@app.post("/pay")
def resilient_endpoint(body: PayIn, x_customer: str = Header(), idempotency_key: str = Header()):
    # X-Customer stands in for the authenticated caller.
    action, response = claim(x_customer, idempotency_key, body)
    if action == "respond":
        return response
    return run_payment(x_customer, idempotency_key, body)


@app.get("/payments")
def payments(customer: str):
    with db() as c:
        n = c.execute("SELECT count(*) FROM payments WHERE customer = %s", (customer,)).fetchone()[0]
    return {"count": n}


@app.get("/records")
def record(customer: str, key: str):
    with db() as c:
        row = c.execute("SELECT status, attempts FROM idempotency_records WHERE customer = %s AND operation = %s AND idem_key = %s", (customer, OPERATION, key)).fetchone()
    return {"status": row[0], "attempts": row[1]} if row else {"status": None}


@app.post("/_faults/{name}")
def set_fault(name: str, count: int = 1):
    with db() as c:
        c.execute("INSERT INTO faults VALUES (%s, %s) ON CONFLICT (name) DO UPDATE SET remaining = EXCLUDED.remaining", (name, count))
    return {name: count}


@app.post("/_reconcile")
def reconcile():
    return {"recovered": reconcile_once()}


@app.get("/health")
def health():
    return {"ok": True, "worker": WORKER}
