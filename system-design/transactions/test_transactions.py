import sqlite3, unittest
import transactions as t


class Transactions(unittest.TestCase):
    def test_without_a_transaction_a_crash_leaves_half_the_work(self):
        path = t.new_database()
        with self.assertRaises(t.PowerCut):
            t.claim_without_transaction(path, "jay", "giant bear", fail_after=1)
        s = t.state(path)
        self.assertEqual((s["tickets"]["jay"], s["claims"], s["bears_on_shelf"]), (0, [], 1))     # tickets gone, no prize

    def test_with_a_transaction_a_crash_leaves_nothing(self):
        for step in (1, 2):
            path = t.new_database()
            with self.assertRaises(t.PowerCut):
                t.claim_with_transaction(path, "jay", "giant bear", fail_after=step)
            s = t.state(path)
            self.assertEqual((s["tickets"]["jay"], s["claims"], s["bears_on_shelf"]), (500, [], 1))

    def test_commit_makes_all_three_changes_real(self):
        path = t.new_database()
        t.claim_with_transaction(path, "jay", "giant bear")
        s = t.state(path)
        self.assertEqual((s["tickets"]["jay"], s["claims"], s["bears_on_shelf"]), (0, [("jay", "giant bear")], 0))

    def test_a_failing_step_rolls_back_the_whole_claim(self):
        path = t.new_database()
        t.claim_with_transaction(path, "jay", "giant bear")
        with self.assertRaises(sqlite3.IntegrityError):                                         # shelf would go to -1
            t.claim_with_transaction(path, "zuri", "giant bear")
        s = t.state(path)
        self.assertEqual(s["tickets"]["zuri"], 500)
        self.assertEqual(s["claims"], [("jay", "giant bear")])

    def test_without_a_transaction_the_failing_step_still_costs_tickets(self):
        path = t.new_database()
        t.claim_without_transaction(path, "jay", "giant bear")
        with self.assertRaises(sqlite3.IntegrityError):
            t.claim_without_transaction(path, "zuri", "giant bear")
        s = t.state(path)
        self.assertEqual(s["tickets"]["zuri"], 0)                                               # paid, and no bear to give
        self.assertEqual(len(s["claims"]), 2)


if __name__ == "__main__":
    unittest.main()
