"""python3 -m unittest -v     No model and no API key needed."""
import threading, time, unittest
import tools as T
from shop import Shop

DEFS = T.definitions()


class Validation(unittest.TestCase):
    def test_a_good_request_passes(self):
        self.assertIsNone(T.validate("get_stock", {"product_id": "purple-high-top", "size": 10}, DEFS))

    def test_unknown_tool(self):
        self.assertIn("no such tool", T.validate("refund_order", {"order_id": "A-1042"}, DEFS))

    def test_missing_argument(self):
        self.assertIn("missing argument: size", T.validate("get_stock", {"product_id": "teal-runner"}, DEFS))

    def test_empty_arguments(self):
        self.assertIn("missing argument", T.validate("get_stock", {}, DEFS))

    def test_unexpected_argument(self):
        self.assertIn("unexpected argument", T.validate("get_stock", {"product_id": "teal-runner", "size": 10, "colour": "teal"}, DEFS))

    def test_product_not_in_the_list(self):
        self.assertIn("unknown product_id", T.validate("get_stock", {"product_id": "purple high tops", "size": 10}, DEFS))

    def test_half_size_text_size_and_out_of_range(self):
        for bad in (10.5, "10", 44, True):
            self.assertIn("size must be", T.validate("get_stock", {"product_id": "teal-runner", "size": bad}, DEFS))

    def test_valid_is_not_the_same_as_right(self):
        # what the model invented when it was forced to call get_stock for a question about opening hours
        self.assertIsNone(T.validate("get_stock", {"product_id": "white-court", "size": 5}, DEFS))

    def test_strict_definitions_carry_the_flag(self):
        d = T.definitions(strict=True)[0]
        self.assertTrue(d["strict"]); self.assertFalse(d["input_schema"]["additionalProperties"])


class Results(unittest.TestCase):
    def test_every_request_gets_a_result(self):
        h = T.Harness()
        for name, args in (("get_stock", {"product_id": "purple-high-top", "size": 10}), ("get_stock", {}), ("get_order", {"order_id": "A-9999"}), ("nope", {})):
            self.assertIn("result", h.run(name, args))
        self.assertEqual(len(h.log), 4)

    def test_a_failed_tool_is_an_error_result_not_a_crash(self):
        out = T.Harness().run("get_order", {"order_id": "A-9999"})
        self.assertTrue(out["is_error"]); self.assertFalse(out["failed_validation"]); self.assertIn("not found", out["result"]["error"])

    def test_invalid_requests_never_reach_the_shop(self):
        shop = Shop(); T.Harness(shop=shop).run("hold_item", {"product_id": "teal-runner", "size": 99, "customer_name": "Jay"})
        self.assertEqual(shop.holds, [])


class Holds(unittest.TestCase):
    def test_hold_takes_one_pair_off_the_shelf(self):
        shop = Shop(); out = T.Harness(shop=shop).run("hold_item", {"product_id": "purple-high-top", "size": 10, "customer_name": "Jay"})
        self.assertFalse(out["is_error"]); self.assertEqual(shop.shelf[("purple-high-top", 10)], 1); self.assertEqual(len(shop.holds), 1)

    def test_cannot_hold_what_is_not_there(self):
        shop = Shop(); out = T.Harness(shop=shop).run("hold_item", {"product_id": "teal-runner", "size": 12, "customer_name": "Jay"})
        self.assertTrue(out["is_error"]); self.assertEqual(shop.holds, [])

    def _race(self, method, customers):
        shop = Shop(); shop.shelf[("purple-high-top", 10)] = 1; gate = threading.Barrier(customers); won = []
        def go(i):
            gate.wait()
            try: getattr(shop, method)("purple-high-top", 10, f"customer {i}"); won.append(i)
            except ValueError: pass
        threads = [threading.Thread(target=go, args=(i,)) for i in range(customers)]
        [t.start() for t in threads]; [t.join() for t in threads]
        return shop, won

    def test_two_customers_one_pair_only_one_wins(self):
        for _ in range(50):
            shop, won = self._race("hold_item", 2)
            self.assertEqual(len(won), 1); self.assertEqual(shop.shelf[("purple-high-top", 10)], 0); self.assertEqual(len(shop.holds), 1)

    def test_fifty_customers_one_pair_only_one_wins(self):
        shop, won = self._race("hold_item", 50)
        self.assertEqual(len(won), 1); self.assertEqual(len(shop.holds), 1)

    def test_check_then_update_sells_the_last_pair_twice(self):
        # the bug the lock prevents: both customers pass the check before either one updates the shelf
        shop, won = self._race("hold_item_naive", 2)
        self.assertEqual(len(won), 2); self.assertEqual(len(shop.holds), 2)


class RunningRequests(unittest.TestCase):
    REQS = [{"name": "get_stock", "input": {"product_id": "purple-high-top", "size": 10}}, {"name": "get_stock", "input": {"product_id": "teal-runner", "size": 10}}]

    def test_independent_reads_run_at_the_same_time(self):
        t = time.time(); out = T.Harness(shop=Shop(latency=0.3)).run_all(self.REQS)
        self.assertLess(time.time() - t, 0.5); self.assertEqual([o["result"]["on_shelf"] for o in out], [2, 5])

    def test_one_by_one_takes_twice_as_long(self):
        t = time.time(); T.Harness(shop=Shop(latency=0.3), concurrent=False).run_all(self.REQS)
        self.assertGreater(time.time() - t, 0.55)

    def test_results_come_back_in_the_order_requested(self):
        reqs = self.REQS + [{"name": "get_order", "input": {"order_id": "A-1042"}}]
        self.assertEqual([o["name"] for o in T.Harness(shop=Shop(latency=0.05)).run_all(reqs)], ["get_stock", "get_stock", "get_order"])

    def test_writes_run_after_reads_and_in_order(self):
        shop = Shop(); shop.shelf[("purple-high-top", 10)] = 1
        reqs = [{"name": "hold_item", "input": {"product_id": "purple-high-top", "size": 10, "customer_name": "Jay"}}, {"name": "get_stock", "input": {"product_id": "teal-runner", "size": 10}},
                {"name": "hold_item", "input": {"product_id": "purple-high-top", "size": 10, "customer_name": "Amara"}}]
        out = T.Harness(shop=shop).run_all(reqs)
        self.assertEqual([o["is_error"] for o in out], [False, False, True]); self.assertEqual(shop.holds[0]["customer_name"], "Jay")


if __name__ == "__main__":
    unittest.main()
