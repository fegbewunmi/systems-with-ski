"""Activities: the steps that touch the outside world. Each one can fail, and each one can be run more than once.

The files in FAULTS are switches the experiments use to break things on purpose."""
import os
import time

from temporalio import activity
from temporalio.exceptions import ApplicationError

from . import ledger

FAULTS = os.environ.get("FAULTS", "faults")


def fault(name):
    return os.path.join(FAULTS, name)


def take_one(name):
    """True, once, for each unit left in a counter file. Used for 'fail the next N times' and 'crash once'."""
    path = fault(name)
    try:
        left = int(open(path).read().strip() or 0)
    except (OSError, ValueError):
        return False
    if left <= 0:
        return False
    open(path, "w").write(str(left - 1))
    return True


def started(name, booking):
    ledger.log_attempt(name, booking, activity.info().attempt)


@activity.defn(name="charge")
def charge(req: dict) -> dict:
    """Take money. req: booking, kind ('deposit' | 'balance'), amount, use_key."""
    started(f"charge_{req['kind']}", req["booking"])
    if req.get("customer") == "Declined":
        raise ApplicationError("the card was declined", type="CardDeclined", non_retryable=True)      # retrying will not help
    if take_one("payment_down"):
        raise RuntimeError("payment provider is not answering")                                       # retrying may help
    # The key names the operation, not the attempt: every retry of this charge sends the same one.
    key = f"{req['kind']}:{req['booking']}" if req.get("use_key") else None
    receipt = ledger.charge(req["booking"], req["kind"], req["amount"], key)
    if req["kind"] == "deposit" and take_one("crash_after_charge"):
        os._exit(1)            # the money has moved, and this worker dies before it can tell Temporal
    return receipt


@activity.defn(name="reserve_kitchen")
def reserve_kitchen(req: dict) -> dict:
    started("reserve_kitchen", req["booking"])
    try:
        slow = float(open(fault("slow_reserve")).read())
    except (OSError, ValueError):
        slow = 0
    waited = 0.0
    while waited < slow:                       # a slow step: with heartbeats, Temporal notices quickly if this worker disappears
        time.sleep(0.5)
        waited += 0.5
        if req.get("heartbeat"):
            activity.heartbeat(waited)
    if not ledger.reserve(req["booking"], req["date"]):
        raise ApplicationError(f"the kitchen is full on {req['date']}", type="KitchenUnavailable", non_retryable=True)
    return {"reserved": req["date"]}


@activity.defn(name="refund_deposit")
def refund_deposit(req: dict) -> dict:
    """The compensating step. It must be safe to repeat too, so it always sends a key."""
    started("refund_deposit", req["booking"])
    if os.path.exists(fault("refund_down")):
        raise ApplicationError("refunds are not available", type="RefundUnavailable", non_retryable=True)
    receipt = ledger.charge(req["booking"], "refund", -req["amount"], f"refund:{req['booking']}")
    if take_one("crash_after_refund"):
        os._exit(1)
    return receipt


@activity.defn(name="send_email")
def send_email(req: dict) -> dict:
    started("send_email", req["booking"])
    ledger.email(req["booking"], req["subject"])
    return {"sent": req["subject"]}


@activity.defn(name="notify_staff")
def notify_staff(req: dict) -> dict:
    started("notify_staff", req["booking"])
    ledger.staff_note(req["booking"], req["note"])
    return {"noted": True}


ALL = [charge, reserve_kitchen, refund_deposit, send_email, notify_staff]
