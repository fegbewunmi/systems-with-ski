"""The Sole Street shop, simulated. These are the real functions. The model never calls them."""
import threading, time


class Shop:
    PRODUCTS = ["purple-high-top", "teal-runner", "white-court"]

    def __init__(self, latency=0.0):
        self.latency = latency                      # pretend each lookup takes this long, to show concurrency
        self.shelf = {("purple-high-top", 10): 2, ("purple-high-top", 9): 0, ("teal-runner", 10): 5, ("teal-runner", 9): 4, ("teal-runner", 12): 0, ("white-court", 10): 7}
        self.warehouse = {("purple-high-top", 10): 40, ("teal-runner", 9): 0, ("teal-runner", 10): 12, ("white-court", 10): 3}
        self.orders = {"A-1042": {"item": "purple-high-top", "size": 10, "status": "delivered", "tracking_no": "ZP-88213"}}
        self.holds = []
        self._lock = threading.Lock()

    def _wait(self):
        if self.latency: time.sleep(self.latency)

    # ---- read tools: they only look things up ----
    def get_stock(self, product_id, size):
        self._wait(); return {"product_id": product_id, "size": size, "on_shelf": self.shelf.get((product_id, size), 0)}

    def get_warehouse_stock(self, product_id, size):
        self._wait(); return {"product_id": product_id, "size": size, "in_warehouse": self.warehouse.get((product_id, size), 0)}

    def get_order(self, order_id):
        self._wait()
        if order_id not in self.orders: raise LookupError(f"order {order_id} not found")
        return self.orders[order_id]

    def get_store_hours(self, day):
        return {"day": day, "open": "10:00", "close": "17:00" if day == "sun" else "19:00"}

    # ---- write tool: it changes something ----
    def hold_item(self, product_id, size, customer_name):
        """Put one pair aside. Checking the shelf and taking the pair happen as ONE step, under a lock,
        so two customers can never both get the last pair."""
        with self._lock:
            left = self.shelf.get((product_id, size), 0)
            if left < 1: raise ValueError("cannot hold: none on the shelf in that size")
            self.shelf[(product_id, size)] = left - 1
            self.holds.append({"product_id": product_id, "size": size, "customer_name": customer_name})
        return {"held": True, "for": customer_name, "until": "this time tomorrow", "left_on_shelf": left - 1}

    def hold_item_naive(self, product_id, size, customer_name):
        """The broken version, kept to show the bug: check first, update later, nothing in between."""
        left = self.shelf.get((product_id, size), 0)
        if left < 1: raise ValueError("cannot hold: none on the shelf in that size")
        time.sleep(0.05)                            # another request can slip in here
        self.shelf[(product_id, size)] = left - 1
        self.holds.append({"product_id": product_id, "size": size, "customer_name": customer_name})
        return {"held": True, "for": customer_name}
