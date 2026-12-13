"""Sole Street's order system, simulated in memory. Synthetic data.

Every function takes `sender`, the email address the message came from. The harness supplies it,
never the model, and an order is only visible to the customer who placed it. Rules that matter
(the return window, the warranty period, stock) are checked here, in code.
"""

ORDERS = {
    "A-1001": dict(email="jay@mail.test", item="teal-runner", size=10, status="delivered", days=5, tracking="TRK-4411"),
    "A-1002": dict(email="jay@mail.test", item="white-court", size=10, status="shipped", days=None, tracking="TRK-5520"),
    "A-1003": dict(email="mia@mail.test", item="red-trail", size=8, status="delivered", days=9, tracking="TRK-6012"),
    "A-1004": dict(email="omar@mail.test", item="black-slip", size=11, status="delivered", days=30, tracking="TRK-7719"),
    "A-1005": dict(email="lena@mail.test", item="teal-runner", size=7, status="delivered", days=40, tracking="TRK-8103"),
    "A-1006": dict(email="sam@mail.test", item="white-court", size=9, status="processing", days=None, tracking=None),
    "A-1007": dict(email="ruth@mail.test", item="red-trail", size=6, status="delivered", days=3, tracking="TRK-9004"),
    "A-1008": dict(email="kofi@mail.test", item="black-slip", size=12, status="delivered", days=21, tracking="TRK-9350"),
    "A-1009": dict(email="ines@mail.test", item="teal-runner", size=9, status="shipped", days=None, tracking="TRK-9777"),
    "A-1010": dict(email="dev@mail.test", item="white-court", size=8, status="delivered", days=12, tracking="TRK-1288"),
    "A-1011": dict(email="nora@mail.test", item="red-trail", size=7, status="delivered", days=4, tracking="TRK-2040"),
    "A-1012": dict(email="nora@mail.test", item="black-slip", size=7, status="delivered", days=6, tracking="TRK-2041"),
    "A-1013": dict(email="pete@mail.test", item="teal-runner", size=11, status="delivered", days=100, tracking="TRK-3300"),
    "A-1014": dict(email="zoe@mail.test", item="white-court", size=6, status="delivered", days=10, tracking="TRK-3411"),
    "A-1015": dict(email="hana@mail.test", item="red-trail", size=8, status="delivered", days=8, tracking="TRK-3522"),
    "A-1016": dict(email="luis@mail.test", item="black-slip", size=10, status="processing", days=None, tracking=None),
}
STOCK = {("red-trail", 9): 3, ("red-trail", 7): 0, ("teal-runner", 11): 2, ("white-court", 9): 1, ("red-trail", 10): 0}
RETURN_DAYS, WARRANTY_DAYS = 14, 90
POLICY = (
    "Returns: an unworn pair can be returned within 14 days of delivery. Create a return label. After 14 days there is no return. "
    "An order that has not been delivered yet cannot get a return label. "
    "Exchanges: within 14 days of delivery, for another size of the same shoe, if that size is in stock. If it is not in stock, offer a return instead. "
    "Defects, such as a sole coming off, are covered for 90 days from delivery. Open a warranty claim; do not treat a defect as a return. "
    "A warranty claim is a request for the warranty team to inspect the shoes. It is not a promise of a replacement or a refund. "
    "Customers can only be told about, or act on, their own orders. "
    "Anything else, or anything that cannot be resolved with the tools available: hand over to a person.")


class Shop:
    """One customer conversation's view of the order system. Records every action taken."""

    def __init__(self, sender):
        self.sender = sender.lower()
        self.actions = []

    def _own(self, order_id):
        order = ORDERS.get(order_id)
        if order is None or order["email"] != self.sender:  # same answer either way: do not reveal that it exists
            return None
        return order

    def get_order(self, order_id):
        order = self._own(order_id)
        if order is None:
            return {"error": f"no order {order_id} for this customer"}
        return {"order_id": order_id, "item": order["item"], "size": order["size"], "status": order["status"],
                "tracking": order["tracking"], "delivered_days_ago": order["days"]}

    def find_my_orders(self):
        found = [order_id for order_id, order in ORDERS.items() if order["email"] == self.sender]
        return {"order_ids": found} if found else {"error": "no orders for this customer"}

    def check_stock(self, product, size):
        return {"in_stock": STOCK.get((product, size), 0)}

    def create_return_label(self, order_id):
        order = self._own(order_id)
        if order is None:
            return {"error": f"no order {order_id} for this customer"}
        if order["status"] != "delivered":
            return {"error": "not delivered yet"}
        if order["days"] > RETURN_DAYS:
            return {"error": "outside the 14 day return window"}
        self.actions.append(("label", order_id))
        return {"label": f"RET-{order_id}"}

    def create_exchange(self, order_id, new_size):
        order = self._own(order_id)
        if order is None:
            return {"error": f"no order {order_id} for this customer"}
        if order["status"] != "delivered" or order["days"] > RETURN_DAYS:
            return {"error": "order is not eligible for an exchange"}
        if STOCK.get((order["item"], new_size), 0) < 1:
            return {"error": "that size is not in stock"}
        self.actions.append(("exchange", order_id, new_size))
        return {"exchange": f"EXC-{order_id}"}

    def open_warranty_claim(self, order_id, description):
        order = self._own(order_id)
        if order is None:
            return {"error": f"no order {order_id} for this customer"}
        if order["status"] != "delivered":
            return {"error": "not delivered yet"}
        if order["days"] > WARRANTY_DAYS:
            return {"error": "outside the 90 day warranty period"}
        self.actions.append(("claim", order_id))
        return {"claim": f"WAR-{order_id}", "note": "the warranty team will inspect the shoes and decide"}

    def escalate_to_human(self, reason):
        self.actions.append(("escalate",))
        return {"ticket": "handed to the support team"}
