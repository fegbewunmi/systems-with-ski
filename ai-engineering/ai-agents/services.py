"""Stand-in external services: the order system, the carrier and the returns policy.

These are LOCAL SIMULATIONS. In a real system each one is an API owned by another team or company.
They are ordinary functions here so the lesson runs on one machine and so the carrier can be made to fail on purpose.
"""
import time

ORDERS = {
    "A-1042": {"order_id": "A-1042", "customer": "jay", "item": "Court Classic sneakers, size 10", "total": 89.00, "status": "delivered",
               "delivered_at": "yesterday 4:12 pm", "days_since_delivery": 1, "ship_to": "14 Maple Court, Building A", "tracking_no": "ZP-88213"},
    "A-1077": {"order_id": "A-1077", "customer": "jay", "item": "Trail Runner laces, black", "total": 6.50, "status": "packed",
               "ships": "tomorrow", "ship_to": "14 Maple Court, Building A", "tracking_no": None},
    "A-0990": {"order_id": "A-0990", "customer": "jay", "item": "Canvas slip-ons, size 10", "total": 74.00, "status": "return_received",
               "return_received_at": "two days ago", "refund_due": 74.00, "refund_paid": False, "days_since_delivery": 12, "ship_to": "14 Maple Court, Building A", "tracking_no": "ZP-80455"},
    "B-2001": {"order_id": "B-2001", "customer": "someone-else", "item": "Canvas high-tops, size 8", "total": 64.00, "status": "delivered",
               "delivered_at": "last week", "days_since_delivery": 7, "ship_to": "9 Elm Road", "tracking_no": "ZP-70001"},
}
DELIVERIES = {"ZP-88213": {"tracking_no": "ZP-88213", "status": "delivered", "left_at": "front desk, Building B",
                           "received_by": "reception", "driver_note": "Building A door locked"}}
RETURN_POLICY = {"return_window_days": 30, "condition": "unworn, in the original box", "refund_to": "original payment method",
                 "how": "start a return from the order page; a prepaid label is emailed"}


class Carrier:
    """The carrier's API. fail_first=N makes the first N calls time out. fail_always never answers."""

    def __init__(self, fail_first=0, fail_always=False, wait=0.2):
        self.fail_first, self.fail_always, self.wait, self.attempts = fail_first, fail_always, wait, 0

    def lookup(self, tracking_no):
        self.attempts += 1
        if self.fail_always or self.attempts <= self.fail_first:
            time.sleep(self.wait)                       # stands in for waiting on a service that never answers
            raise TimeoutError("carrier service did not respond in time")
        if tracking_no not in DELIVERIES:
            raise KeyError(f"no delivery with tracking number {tracking_no}")
        return DELIVERIES[tracking_no]


class Payments:
    """The payment system. A refund with a key it has seen before is NOT paid twice (idempotency)."""

    def __init__(self):
        self.refunds = {}

    def refund(self, order_id, amount, idempotency_key):
        if idempotency_key in self.refunds:
            return {**self.refunds[idempotency_key], "already_processed": True}
        self.refunds[idempotency_key] = {"refund_id": f"R-{len(self.refunds) + 1:04d}", "order_id": order_id, "amount": amount, "status": "refunded"}
        return {**self.refunds[idempotency_key], "already_processed": False}


def get_order(order_id):
    if order_id not in ORDERS:
        raise KeyError(f"no order with id {order_id}")
    return {k: v for k, v in ORDERS[order_id].items() if k != "customer"}


def get_return_policy():
    return RETURN_POLICY
