"""The booking, written as a Temporal workflow.

This file only decides what happens and in what order. It never touches the outside world itself:
every charge, reservation and email is an activity. That is what lets Temporal replay it safely."""
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError, ApplicationError

PER_HEAD = 30.0


@workflow.defn(name="Booking")
class BookingWorkflow:
    def __init__(self) -> None:
        self.step = "started"
        self.guests = 0

    @workflow.run
    async def run(self, b: dict) -> dict:
        self.guests = b["guests"]
        booking = b["id"]
        retry = RetryPolicy(
            initial_interval=timedelta(seconds=1),        # wait 1 s before the first retry
            backoff_coefficient=2.0,                      # then 2 s, 4 s, 8 s ...
            maximum_interval=timedelta(seconds=10),       # ... but never more than 10 s
            maximum_attempts=b.get("max_attempts", 6),    # and give up after this many tries
            non_retryable_error_types=["CardDeclined", "KitchenUnavailable", "RefundUnavailable"],
        )

        async def step(name, activity, request, seconds=10, heartbeat=None):
            self.step = name
            return await workflow.execute_activity(
                activity, request,
                start_to_close_timeout=timedelta(seconds=seconds),                    # how long one attempt may take
                schedule_to_close_timeout=timedelta(seconds=b.get("total_s", 120)),   # how long all attempts together may take
                heartbeat_timeout=timedelta(seconds=heartbeat) if heartbeat else None,
                retry_policy=retry,
            )

        # 1. Take the deposit.
        await step("taking the deposit", "charge", {"booking": booking, "kind": "deposit", "amount": b["deposit"], "customer": b["customer"],
                                                    "use_key": b.get("use_key", True)}, seconds=b.get("charge_s", 10))

        # 2. Reserve the kitchen. If that can never work, undo step 1: refund, and tell a person.
        try:
            await step("reserving the kitchen", "reserve_kitchen", {"booking": booking, "date": b["date"], "heartbeat": bool(b.get("heartbeat_s"))},
                       seconds=b.get("reserve_s", 30), heartbeat=b.get("heartbeat_s"))
        except ActivityError as error:
            if not (isinstance(error.cause, ApplicationError) and error.cause.type == "KitchenUnavailable"):
                raise
            try:
                await step("refunding the deposit", "refund_deposit", {"booking": booking, "amount": b["deposit"]})
            except ActivityError:
                await step("asking staff to sort it out", "notify_staff", {"booking": booking, "note": "REFUND FAILED: deposit taken, no kitchen, refund did not go through"})
                self.step = "needs a person"
                return {"status": "needs_reconciliation", "guests": self.guests}
            await step("telling staff", "notify_staff", {"booking": booking, "note": "kitchen full: deposit refunded, booking cancelled"})
            self.step = "cancelled and refunded"
            return {"status": "failed_refunded", "guests": self.guests}

        # 3. Wait until it is time for the reminder. This is a durable timer: no worker is busy while it runs.
        self.step = "waiting to send the reminder"
        await workflow.sleep(timedelta(seconds=b["reminder_after_s"]))

        # 4. Reminder, then the balance for however many guests there are by now.
        await step("sending the reminder", "send_email", {"booking": booking, "subject": f"Reminder: your event for {self.guests} guests"})
        balance = self.guests * PER_HEAD - b["deposit"]
        await step("charging the balance", "charge", {"booking": booking, "kind": "balance", "amount": balance, "customer": b["customer"], "use_key": True})
        self.step = "confirmed"
        return {"status": "confirmed", "guests": self.guests, "balance": balance}

    @workflow.signal
    def change_guests(self, guests: int) -> None:
        """A message from outside: the customer rang with a new number."""
        self.guests = guests

    @workflow.query
    def status(self) -> dict:
        """A question from outside. It reads; it never changes anything."""
        return {"step": self.step, "guests": self.guests}
