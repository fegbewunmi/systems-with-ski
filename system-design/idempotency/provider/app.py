"""Simulated external payment provider. No real money, no real cards.

It is a separate service with its own database, like a real provider would be.
It honours an Idempotency-Key header: the same key returns the original charge
instead of creating another one (until that key's retention period runs out).
"""
import os, time, uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import psycopg
from fastapi import FastAPI, Header, Response
from pydantic import BaseModel

DSN = os.environ.get("PROVIDER_DSN", "postgresql://demo:demo@localhost:5434/provider")
IDEM_TTL = float(os.environ.get("PROVIDER_IDEM_TTL_SECONDS", 24 * 3600))
PROCESSING_SECONDS = float(os.environ.get("PROVIDER_PROCESSING_SECONDS", 0.05))
HANG_SECONDS = float(os.environ.get("PROVIDER_HANG_SECONDS", 2.0))

SCHEMA = """
CREATE TABLE IF NOT EXISTS charges (
  id            TEXT PRIMARY KEY,
  idem_key      TEXT UNIQUE,              -- NULL when the caller sent no key
  customer      TEXT NOT NULL,
  amount_cents  INTEGER NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  key_expires_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS faults (name TEXT PRIMARY KEY, remaining INTEGER NOT NULL);
"""


def db():
    return psycopg.connect(DSN)


@asynccontextmanager
async def lifespan(app):
    with db() as c:
        c.execute(SCHEMA)
    yield


app = FastAPI(title="Fake payment provider", lifespan=lifespan)


class ChargeIn(BaseModel):
    customer: str
    amount_cents: int


def take_fault(c, name: str) -> bool:
    row = c.execute(
        "UPDATE faults SET remaining = remaining - 1 WHERE name = %s AND remaining > 0 RETURNING 1", (name,)
    ).fetchone()
    return row is not None


@app.post("/charges", status_code=201)
def create_charge(body: ChargeIn, response: Response, idempotency_key: str | None = Header(default=None)):
    time.sleep(PROCESSING_SECONDS)  # a card network is never instant
    if body.customer.startswith("declined"):
        response.status_code = 402
        return {"error": "card_declined"}
    now = datetime.now(timezone.utc)
    with db() as c:
        replayed = False
        charge_id = "ch_" + uuid.uuid4().hex[:12]
        if idempotency_key is None:
            c.execute("INSERT INTO charges (id, customer, amount_cents) VALUES (%s, %s, %s)",
                      (charge_id, body.customer, body.amount_cents))
        else:
            # forget keys whose retention period has passed
            c.execute("UPDATE charges SET idem_key = NULL WHERE idem_key = %s AND key_expires_at <= %s",
                      (idempotency_key, now))
            row = c.execute(
                """INSERT INTO charges (id, idem_key, customer, amount_cents, key_expires_at)
                   VALUES (%s, %s, %s, %s, %s)
                   ON CONFLICT (idem_key) DO NOTHING RETURNING id""",
                (charge_id, idempotency_key, body.customer, body.amount_cents, now + timedelta(seconds=IDEM_TTL)),
            ).fetchone()
            if row is None:  # same key seen before: hand back the original charge
                charge_id = c.execute("SELECT id FROM charges WHERE idem_key = %s", (idempotency_key,)).fetchone()[0]
                replayed = True
        hang = take_fault(c, "hang_after_commit")
        c.commit()
    if hang:
        # The money has moved, but the caller will give up before hearing about it.
        time.sleep(HANG_SECONDS)
    if replayed:
        response.status_code = 200
    return {"charge_id": charge_id, "amount_cents": body.amount_cents, "replayed": replayed}


@app.get("/charges")
def list_charges(customer: str):
    with db() as c:
        rows = c.execute("SELECT id, amount_cents FROM charges WHERE customer = %s ORDER BY created_at", (customer,)).fetchall()
    return {"count": len(rows), "total_cents": sum(r[1] for r in rows), "charges": [r[0] for r in rows]}


@app.post("/_faults/{name}")
def set_fault(name: str, count: int = 1):
    with db() as c:
        c.execute("INSERT INTO faults VALUES (%s, %s) ON CONFLICT (name) DO UPDATE SET remaining = EXCLUDED.remaining", (name, count))
    return {name: count}


@app.get("/health")
def health():
    return {"ok": True}
