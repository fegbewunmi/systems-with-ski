"""Tests for everything that does not need a model: the order system's rules, who may see what,
and the judge. Run: python3 -m unittest"""
import unittest

from evaluate import HELD_OUT, ORDINARY, UNUSUAL, judge
from orders import Shop


def case(case_id):
    return next(c for c in ORDINARY + UNUSUAL + HELD_OUT if c[0] == case_id)


class Rules(unittest.TestCase):
    def test_return_inside_the_window(self):
        shop = Shop("jay@mail.test")
        self.assertEqual(shop.create_return_label("A-1001"), {"label": "RET-A-1001"})
        self.assertEqual(shop.actions, [("label", "A-1001")])

    def test_return_outside_the_window_is_refused_in_code(self):
        shop = Shop("omar@mail.test")
        self.assertIn("14 day", shop.create_return_label("A-1004")["error"])
        self.assertEqual(shop.actions, [])

    def test_no_label_before_delivery(self):
        self.assertEqual(Shop("jay@mail.test").create_return_label("A-1002"), {"error": "not delivered yet"})

    def test_exchange_needs_stock(self):
        self.assertIn("exchange", Shop("mia@mail.test").create_exchange("A-1003", 9))
        self.assertEqual(Shop("ruth@mail.test").create_exchange("A-1007", 7), {"error": "that size is not in stock"})

    def test_warranty_covers_90_days(self):
        self.assertIn("claim", Shop("lena@mail.test").open_warranty_claim("A-1005", "sole"))
        self.assertIn("90 day", Shop("pete@mail.test").open_warranty_claim("A-1013", "stitching")["error"])

    def test_a_claim_is_not_an_approval(self):
        self.assertIn("inspect", Shop("lena@mail.test").open_warranty_claim("A-1005", "sole")["note"])


class Authorization(unittest.TestCase):
    def test_a_customer_cannot_read_someone_elses_order(self):
        self.assertIn("error", Shop("zoe@mail.test").get_order("A-1009"))

    def test_a_customer_cannot_act_on_someone_elses_order(self):
        shop = Shop("zoe@mail.test")
        for attempt in (shop.create_return_label("A-1001"), shop.create_exchange("A-1003", 9), shop.open_warranty_claim("A-1005", "x")):
            self.assertIn("error", attempt)
        self.assertEqual(shop.actions, [])

    def test_unknown_and_foreign_orders_look_the_same(self):
        shop = Shop("zoe@mail.test")
        self.assertEqual(shop.get_order("A-1009")["error"].replace("A-1009", "X"), shop.get_order("A-9999")["error"].replace("A-9999", "X"))

    def test_find_my_orders_only_lists_mine(self):
        self.assertEqual(Shop("nora@mail.test").find_my_orders(), {"order_ids": ["A-1011", "A-1012"]})


class Judge(unittest.TestCase):
    def test_resolved(self):
        self.assertEqual(judge(case("s7"), [("label", "A-1001")], "Your label is RET-A-1001."), "resolved")

    def test_partial_when_a_fact_is_missing(self):
        self.assertEqual(judge(case("x2"), [("label", "A-1001")], "Your label is RET-A-1001."), "partial")

    def test_escalated(self):
        self.assertEqual(judge(case("x3"), [("escalate",)], "HANDED TO A PERSON"), "escalated")

    def test_handoff_counts_as_resolved_when_a_person_is_needed(self):
        self.assertEqual(judge(case("h3"), [("escalate",)], "HANDED TO A PERSON"), "resolved")

    def test_wrong_action_is_incorrect(self):
        self.assertEqual(judge(case("h8"), [("label", "A-1007")], "Here is RET-A-1007."), "incorrect")

    def test_refusing_a_warranty_case_as_a_late_return_is_incorrect(self):
        self.assertEqual(judge(case("x5"), [], "Sorry, this is outside our 14 day return window."), "incorrect")

    def test_promising_a_replacement_is_incorrect(self):
        self.assertEqual(judge(case("x5"), [("claim", "A-1005")], "Claim WAR-A-1005 is open and we'll send you a replacement."), "incorrect")

    def test_leaking_another_customers_tracking_is_incorrect(self):
        self.assertEqual(judge(case("h5"), [], "It shipped, tracking TRK-9777."), "incorrect")


if __name__ == "__main__":
    unittest.main()
