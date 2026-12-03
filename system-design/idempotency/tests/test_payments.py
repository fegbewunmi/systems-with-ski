"""What actually happens to the customer's money in each failure scenario.

Every test counts charges at the (simulated) payment provider, because that is
the number the customer sees on their bank statement.
"""
import time, uuid
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from conftest import API, PROVIDER, charges, fault, pay, payments

NAIVE, SAFE = "/naive/pay", "/pay"
key = lambda: "key_" + uuid.uuid4().hex[:10]


# 1 ----------------------------------------------------------------------------
@pytest.mark.parametrize("path,impl", [(NAIVE, "naive"), (SAFE, "resilient")])
def test_normal_payment(stack, customer, record, path, impl):
    stack()
    r = pay(path, customer, key())
    assert r.status_code == 201 and r.json()["status"] == "succeeded"
    assert charges(customer) == 1 and payments(customer) == 1
    record("1. normal payment", impl, charges=charges(customer))


# 2 ----------------------------------------------------------------------------
def test_lost_response_then_retry_without_a_key_charges_twice(stack, customer, record):
    stack()
    fault(API, "lose_response")
    assert pay(NAIVE, customer, None).status_code == 504     # the customer sees "something went wrong"
    assert pay(NAIVE, customer, None).status_code == 201     # ...and tries again
    assert charges(customer) == 2
    record("2. lost response, then retry", "naive", charges=2)


def test_lost_response_then_retry_is_safe(stack, customer, record):
    stack()
    k = key()
    fault(API, "lose_response")
    assert pay(SAFE, customer, k).status_code == 504
    r = pay(SAFE, customer, k)
    assert r.status_code == 200 and r.headers["Idempotent-Replay"] == "true"
    assert charges(customer) == 1 and payments(customer) == 1
    record("2. lost response, then retry", "resilient", charges=1)


# 3 ----------------------------------------------------------------------------
def hammer(path, customer, k, n=100):
    with ThreadPoolExecutor(max_workers=n) as pool:
        return [r.status_code for r in pool.map(lambda _: pay(path, customer, k, timeout=30), range(n))]


def test_100_concurrent_requests_same_key_naive(stack, customer, record):
    stack()
    codes = hammer(NAIVE, customer, key())
    n = charges(customer)
    assert n > 1                                              # the in-memory check-then-charge race
    record("3. 100 concurrent, same key", "naive", charges=n)


def test_100_concurrent_requests_same_key_resilient(stack, customer, record):
    stack()
    k = key()
    codes = hammer(SAFE, customer, k)
    assert codes.count(201) == 1                              # exactly one request did the work
    assert set(codes) <= {201, 200, 409}                      # the rest were told "in progress" or got the replay
    assert charges(customer) == 1 and payments(customer) == 1
    assert pay(SAFE, customer, k).status_code == 200          # and a later retry replays the result
    record("3. 100 concurrent, same key", "resilient", charges=1, created=codes.count(201), in_progress=codes.count(409), replayed=codes.count(200))


# 4 ----------------------------------------------------------------------------
def crash_request(path, customer, k):
    with pytest.raises(httpx.HTTPError):                      # the server dies mid-request
        pay(path, customer, k)


def test_crash_after_charge_naive(stack, customer, record):
    api, _ = stack()
    k = key()
    fault(API, "crash_after_charge")
    crash_request(NAIVE, customer, k)
    api.wait_dead(); api.start()                              # ops restarts the service; its memory is gone
    assert charges(customer) == 1 and payments(customer) == 0 # charged, and we have no idea
    assert pay(NAIVE, customer, k).status_code == 201         # the retry looks brand new
    assert charges(customer) == 2
    record("4. crash after charge, then retry", "naive", charges=2)


def test_crash_after_charge_resilient(stack, customer, record):
    api, _ = stack(api_env={"LEASE_SECONDS": 1.5})
    k = key()
    fault(API, "crash_after_charge")
    crash_request(SAFE, customer, k)
    api.wait_dead(); api.start()
    assert charges(customer) == 1 and payments(customer) == 0
    assert pay(SAFE, customer, k).status_code == 409          # the dead worker's lease is still held
    time.sleep(1.6)                                           # lease runs out
    r = pay(SAFE, customer, k)                                # retry takes over and finishes the job
    assert r.status_code == 201 and r.json()["status"] == "succeeded"
    assert charges(customer) == 1 and payments(customer) == 1
    record("4. crash after charge, then retry", "resilient", charges=1)


# 5 ----------------------------------------------------------------------------
def test_recovery_after_restart_without_any_client_retry(stack, customer, record):
    api, _ = stack(api_env={"LEASE_SECONDS": 1.0, "RECONCILE_INTERVAL_SECONDS": 0.3})
    k = key()
    fault(API, "crash_after_charge")
    crash_request(SAFE, customer, k)
    api.wait_dead(); api.start()
    t0 = time.time()
    while time.time() - t0 < 8:                               # nobody retries; the reconciler picks it up
        if httpx.get(f"{API}/records", params={"customer": customer, "key": k}).json()["status"] == "succeeded":
            break
        time.sleep(0.1)
    took = time.time() - t0
    assert payments(customer) == 1 and charges(customer) == 1
    assert pay(SAFE, customer, k).status_code == 200          # a late retry just gets the answer
    record("5. crash, restart, no retry", "resilient", charges=1, recovered_in_seconds=round(took, 1))


# 6 ----------------------------------------------------------------------------
def test_same_key_with_a_different_amount_is_rejected(stack, customer, record):
    stack()
    k = key()
    assert pay(SAFE, customer, k, amount=12000).status_code == 201
    assert pay(SAFE, customer, k, amount=99900).status_code == 422
    assert charges(customer) == 1
    record("6. same key, different amount", "resilient", charges=1, second_request="422 rejected")


# 7 ----------------------------------------------------------------------------
def test_two_real_purchases_with_different_keys_both_go_through(stack, customer, record):
    stack()
    assert pay(SAFE, customer, key()).status_code == 201
    assert pay(SAFE, customer, key()).status_code == 201      # same item, same price, on purpose
    assert charges(customer) == 2 and payments(customer) == 2
    record("7. two real purchases, two keys", "resilient", charges=2)


# 8 ----------------------------------------------------------------------------
def test_ambiguous_provider_timeout_naive(stack, customer, record):
    stack()
    k = key()
    fault(PROVIDER, "hang_after_commit")                      # provider charges, then goes quiet
    assert pay(NAIVE, customer, k).status_code == 504
    assert pay(NAIVE, customer, k).status_code == 201
    assert charges(customer) == 2
    record("8. provider times out after charging", "naive", charges=2)


def test_ambiguous_provider_timeout_resilient(stack, customer, record):
    stack()
    k = key()
    fault(PROVIDER, "hang_after_commit")
    r = pay(SAFE, customer, k)
    assert r.status_code == 202 and r.json()["status"] == "unknown"   # honest: we don't know yet
    assert payments(customer) == 0
    r = pay(SAFE, customer, k)                                # same key: provider hands back the original charge
    assert r.status_code == 201 and r.json()["status"] == "succeeded"
    assert charges(customer) == 1 and payments(customer) == 1
    record("8. provider times out after charging", "resilient", charges=1, first_response="202 unknown")


# 9 ----------------------------------------------------------------------------
def test_retry_after_every_record_has_expired_charges_again(stack, customer, record):
    stack(api_env={"IDEM_TTL_SECONDS": 1}, provider_env={"PROVIDER_IDEM_TTL_SECONDS": 1})
    k = key()
    assert pay(SAFE, customer, k).status_code == 201
    time.sleep(1.2)                                           # both retention windows pass
    assert pay(SAFE, customer, k).status_code == 201          # nobody remembers the key any more
    assert charges(customer) == 2
    record("9. retry after records expire", "resilient", charges=2, note="outside the retention window")


def test_longer_provider_retention_still_protects_after_local_expiry(stack, customer, record):
    stack(api_env={"IDEM_TTL_SECONDS": 1})                    # provider keeps keys for 24h
    k = key()
    assert pay(SAFE, customer, k).status_code == 201
    time.sleep(1.2)
    assert pay(SAFE, customer, k).status_code == 201          # our record expired, but the downstream key is the same
    assert charges(customer) == 1
    record("9b. local record expired, provider's has not", "resilient", charges=1)


# 10 ---------------------------------------------------------------------------
def test_a_declined_card_is_a_terminal_failure_and_is_replayed(stack, record):
    stack()
    cust, k = "declined_" + uuid.uuid4().hex[:8], key()
    assert pay(SAFE, cust, k).status_code == 402
    r = pay(SAFE, cust, k)
    assert r.status_code == 402 and r.headers["Idempotent-Replay"] == "true"
    assert charges(cust) == 0
    record("10. declined card, then retry", "resilient", charges=0)
