# Episode 2: Idempotency (why retrying a payment can charge you twice)

A payment API in two versions, a fake payment provider, and tests that kill processes and
count what the customer actually got charged. No real money or card details anywhere.

```
api/app.py            payment API: POST /naive/pay and POST /pay (the resilient one)
provider/app.py       simulated payment provider, separate service, separate database
tests/                16 tests that start, crash and restart the real services
report.py             prints the naive-vs-resilient table from your last test run
docker-compose.yml    two Postgres servers (and optionally both services)
scripts/local_pg.sh   the same two Postgres servers without Docker
```

## Run it

```bash
pip install -r requirements.txt
docker compose up -d pg-api pg-provider     # or: scripts/local_pg.sh start
python -m pytest tests -v                   # about 40 seconds
python report.py
```

The tests launch the API (port 8101) and the provider (port 8102) themselves, because they
need to crash and restart them. To poke at the services by hand instead:
`docker compose --profile services up -d`, then

```bash
curl -X POST localhost:8101/pay -H 'X-Customer: amara' -H 'Idempotency-Key: 7f3a' \
     -H 'content-type: application/json' -d '{"item": "sneakers", "amount_cents": 12000}'
```

Run it twice: the second response carries `Idempotent-Replay: true`, and
`curl 'localhost:8102/charges?customer=amara'` still shows one charge.

## Architecture

```
                    ┌────────────────────────────┐          ┌──────────────────────────┐
  client            │ Payment API                │          │ Payment provider (fake)  │
  POST /pay   ───▶  │ 1 claim row (INSERT ...    │          │ its own service          │
  Idempotency-Key   │   ON CONFLICT DO NOTHING)  │  same    │ its own Postgres         │
  X-Customer        │ 2 call provider       ───────────▶    │ dedupes on               │
              ◀───  │ 3 payment + record commit  │  key     │ Idempotency-Key          │
                    │   in one transaction       │          └──────────────────────────┘
                    │ reconciler: finishes       │
                    │ abandoned / unknown rows   │    no transaction spans these two boxes
                    └──────────┬─────────────────┘
                               │
                    Postgres: idempotency_records, payments
```

The central fact: the API's database transaction cannot include the provider. A crash
can always land between "the provider charged the card" and "we wrote that down". So each
side needs its own protection, tied together by one stable key.

## How the resilient endpoint works

1. **Claim before charging.** Insert a row into `idempotency_records` keyed by
   `(customer, operation, idem_key)`. The primary key makes this atomic: of 100 concurrent
   requests, exactly one insert succeeds. That request holds a lease (`lease_owner`,
   `lease_expires_at`).
2. **Everyone else reads the row.**
   - different `request_hash` → `422` (same key reused for a different request)
   - `succeeded` / `failed` → replay the stored response (`Idempotent-Replay: true`)
   - `in_progress` with a live lease → `409` with `Retry-After`
   - `unknown`, or `in_progress` whose lease has run out → take over and continue
3. **Charge with a stable downstream key.** Every attempt sends
   `Idempotency-Key: <customer>:pay:<idem_key>` to the provider, so the provider returns the
   original charge instead of making a new one.
4. **Record the result.** The `payments` row and the record's move to `succeeded` commit in
   one local transaction. A unique index on the provider charge id means a repeated attempt
   cannot insert a second payment.
5. **Unknown outcomes are stated, not guessed.** If the provider times out or returns a 5xx,
   the row becomes `unknown` and the client gets `202`. A retry, or the background
   reconciler, asks again with the same key and learns what happened.
6. **Reconciler.** A background loop picks up `unknown` rows and `in_progress` rows whose
   lease expired (`FOR UPDATE SKIP LOCKED`), and re-drives them with the same key.
7. **Retention.** Rows expire (`IDEM_TTL_SECONDS`, 24h by default). After that a retry with
   the same key is treated as new.

States: `in_progress` → `succeeded` | `failed` (terminal, e.g. card declined) | `unknown`
(→ back to `in_progress` when someone takes over).

### What this does and does not promise

Not "exactly once". A request can run two or three times: the original, a retry, the
reconciler. What the design prevents is a duplicate **business effect** (a second charge),
and only inside its contract:

- the client reuses the same key for the same purchase, and a new key for a new purchase;
- retries arrive inside the retention window of at least one of the two systems;
- the provider honours its idempotency key.

Outside that contract you get a second charge. Scenario 9 below shows it happening.

## The naive endpoint, and why it fails

`/naive/pay` checks an in-memory dict for the key, charges, then stores the response.

- **Check-then-act race:** concurrent requests all miss the cache before any of them
  stores a result.
- **Crash window:** if the process dies after the provider charges and before the dict is
  written, nothing remembers the charge, and the dict is gone after a restart anyway.
- It sends no key to the provider, so the provider cannot help.

## Failure scenarios (measured)

Charges at the provider for one customer. This is the run shown in the video; yours will
match except for the naive number in scenario 3:

```
scenario                                             naive   resilient
----------------------------------------------------------------------
1. normal payment                                 1 charge    1 charge
2. lost response, then retry                     2 charges    1 charge
3. 100 concurrent, same key                     18 charges    1 charge
4. crash after charge, then retry                2 charges    1 charge
5. crash, restart, no retry                              -    1 charge
6. same key, different amount                            -    1 charge
7. two real purchases, two keys                          -   2 charges
8. provider times out after charging             2 charges    1 charge
9. retry after records expire                            -   2 charges
9b. local record expired, provider's has not             -    1 charge
10. declined card, then retry                            -   0 charges
```

`16 passed in 37.44s`. In scenario 3 the resilient endpoint answered the 100 requests with
1 created, 10 told "in progress" and 89 replays. In scenario 5 nobody retried; the reconciler finished the payment
0.7 s after the restart (lease 1.0 s, reconciler interval 0.3 s in that test).

The naive number in scenario 3 changes from run to run because it is a real race. The
resilient numbers do not.

| # | What the test does |
|---|---|
| 1 | One request, nothing goes wrong |
| 2 | The API finishes but the response is lost; the client retries |
| 3 | 100 threads send the same key at once |
| 4 | The API process is killed after the provider charges, before any local write; restart; retry |
| 5 | Same crash, but no client retry: the reconciler has to finish it |
| 6 | Same key, different amount |
| 7 | Two purchases of the same item with two keys (both must go through) |
| 8 | The provider charges, then hangs past the API's timeout |
| 9 | Retry after both the API's and the provider's records have expired (a second charge, by design) |
| 9b | The API's record expired but the provider still remembers the downstream key |
| 10 | A declined card is a terminal failure and is replayed, not retried |

## Limits of this demo

- The provider is a simulator. Real providers differ in how long they keep keys and what
  they return for a key that is still in flight.
- `X-Customer` stands in for authentication.
- The reconciler "recovers forward": it completes the payment. Depending on the product you
  might instead cancel operations the customer has given up on.
- The numbers above came from two local Postgres 16 servers started by `scripts/local_pg.sh`.
  `docker-compose.yml` sets up the same ports and credentials; if it gives you trouble, use the
  script.

## Try it yourself

1. Add a `POST /refund` endpoint with the same guarantees. What is the right scope for its key?
2. Change the reconciler to cancel, not complete, operations older than ten minutes.
3. Make the naive endpoint pass scenario 3 using only a lock. Then explain why it still fails
   scenario 4.

## Further reading

- Stripe API docs, "Idempotent requests": https://docs.stripe.com/api/idempotent_requests
- Amazon Builders' Library, "Making retries safe with idempotent APIs":
  https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/
