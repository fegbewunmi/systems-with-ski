"""Tests that need no model: prices, booking rules, the quote book, the letter template, the judge. Run: python3 -m unittest"""
import unittest

from business import QuoteBook, check_booking, price
from cases import CHANGES
from changes import judge_change
from llm import Meter
import steps


class Pricing(unittest.TestCase):
    def test_a_known_quote(self):
        p = price("smokehouse-bbq", 80, 12)
        self.assertEqual((p["food"], p["servers"], p["delivery"]), (2080.0, 480.0, 75.0))
        self.assertEqual(p["total"], 3184.93)

    def test_servers_round_up(self):
        self.assertEqual(price("garden-lunch", 51, 5)["servers"], 360.0)

    def test_delivery_tiers(self):
        self.assertEqual([price("garden-lunch", 20, m)["delivery"] for m in (10, 11, 25, 31)], [40.0, 75.0, 75.0, 93.0])

    def test_deposit_is_thirty_percent(self):
        p = price("harvest-dinner", 40, 4)
        self.assertAlmostEqual(p["deposit"], round(p["total"] * 0.3, 2), places=2)


class BookingRules(unittest.TestCase):
    def test_allowed(self):
        self.assertIsNone(check_booking("2026-05-23", 80, "smokehouse-bbq", "Founders Park"))

    def test_each_rule(self):
        cases = [("2026-05-23", 15, "garden-lunch", "Oak Barn", "minimum"), ("2026-03-06", 30, "garden-lunch", "Oak Barn", "7 days"),
                 ("2026-05-09", 30, "garden-lunch", "Oak Barn", "2 events"), ("2026-06-14", 200, "garden-lunch", "Oak Barn", "300"),
                 ("2026-05-23", 30, "garden-lunch", "Old Mill Brewery", "unknown venue"), ("2026-05-23", 30, "sushi", "Oak Barn", "unknown menu")]
        for date, guests, menu, venue, word in cases:
            self.assertIn(word, check_booking(date, guests, menu, venue))


class Quotes(unittest.TestCase):
    def test_revise_reprices(self):
        book = QuoteBook()
        revised = book.revise("Q-2231", guests=95)
        self.assertEqual((revised["guests"], revised["version"], revised["total"]), (95, 2, price("smokehouse-bbq", 95, 12)["total"]))

    def test_refused_change_leaves_the_quote_alone(self):
        book = QuoteBook()
        self.assertIn("minimum", book.revise("Q-2250", guests=15)["error"])
        self.assertEqual(book.get("Q-2250"), QuoteBook().get("Q-2250"))

    def test_judge(self):
        book = QuoteBook()
        book.revise("Q-2231", guests=95)
        self.assertEqual(judge_change(CHANGES[0][1], book), "resolved")
        book = QuoteBook()
        book.flag_for_staff("x")
        self.assertEqual(judge_change(CHANGES[0][1], book), "handed_to_staff")
        self.assertEqual(judge_change(CHANGES[4][1], book), "resolved")
        book = QuoteBook()
        book.revise("Q-2231", guests=96)
        self.assertEqual(judge_change(CHANGES[0][1], book), "wrong")


class Letter(unittest.TestCase):
    def test_every_amount_comes_from_code(self):
        original = steps.call_model
        steps.call_model = lambda messages, system, **kw: {"content": [{"type": "text", "text": "Thank you for thinking of us. It should be a lovely day."}], "usage": {"input_tokens": 1, "output_tokens": 1}, "seconds": 0.0}
        try:
            pricing = price("smokehouse-bbq", 80, 12)
            letter, opening = steps.write_letter("email", dict(date="2026-05-23", guests=80, menu="smokehouse-bbq", venue="Founders Park", dietary=""), pricing, Meter(), "Mr. Hale")
        finally:
            steps.call_model = original
        self.assertTrue(letter.startswith("Dear Mr. Hale,"))
        for amount in ("$3,184.93", "$955.48", "$2,080.00"):
            self.assertIn(amount, letter)
        self.assertNotRegex(opening, r"\d")


if __name__ == "__main__":
    unittest.main()
