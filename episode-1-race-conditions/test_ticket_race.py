"""Tests for the race demo. Run:  python3 -m unittest -v   (from this folder)

None of these tests care WHICH buyer wins -- only how many are confirmed and
whether the confirmation matches what the database actually stored.
"""
import unittest

import ticket_race as tr

RUNS = 50


class BrokenVersion(unittest.TestCase):
    def test_both_buyers_read_available(self):
        results, _ = tr.run("broken")
        self.assertEqual([r.saw for r in results], ["available", "available"])

    def test_two_confirmations_for_one_seat(self):
        for _ in range(RUNS):
            results, (status, owner) = tr.run("broken")
            self.assertEqual(sum(r.confirmed for r in results), 2)
            # ...but the database can only hold one owner.
            self.assertEqual(status, "sold")
            self.assertIn(owner, tr.BUYERS)


class FixedVersion(unittest.TestCase):
    def test_exactly_one_confirmation(self):
        for _ in range(RUNS):
            results, _ = tr.run("fixed")
            self.assertEqual(sum(r.confirmed for r in results), 1)

    def test_confirmed_buyer_is_the_owner_in_the_database(self):
        for _ in range(RUNS):
            results, (status, owner) = tr.run("fixed")
            (winner,) = [r for r in results if r.confirmed]
            self.assertEqual(status, "sold")
            self.assertEqual(owner, winner.buyer)

    def test_confirmation_requires_one_row_and_a_commit(self):
        for _ in range(RUNS):
            results, _ = tr.run("fixed")
            for r in results:
                self.assertEqual(r.confirmed, r.rows_changed == 1 and r.committed)
            loser = next(r for r in results if not r.confirmed)
            self.assertEqual(loser.rows_changed, 0)


if __name__ == "__main__":
    unittest.main()
