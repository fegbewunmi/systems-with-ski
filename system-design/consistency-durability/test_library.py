import sqlite3, unittest
import library


def jay_with_three():
    path = library.new_database()
    for book in ("Dune", "Emma", "Ulysses"):
        library.lend(path, "jay", book)
    return path


class Consistency(unittest.TestCase):
    def test_fourth_book_is_refused(self):
        with self.assertRaises(sqlite3.IntegrityError):
            library.lend(jay_with_three(), "jay", "Beloved")

    def test_refused_loan_leaves_nothing_behind(self):
        path = jay_with_three()
        before = library.state(path)
        try:
            library.lend(path, "jay", "Beloved")
        except sqlite3.IntegrityError:
            pass
        self.assertEqual(library.state(path), before)          # the "book marked as out" step was rolled back too

    def test_a_book_cannot_be_out_with_two_people(self):
        path = jay_with_three()
        with self.assertRaises(sqlite3.IntegrityError):
            library.lend(path, "amara", "Dune")
        self.assertEqual(library.state(path)["books_out"]["amara"], 0)

    def test_a_book_cannot_be_lent_to_a_non_member(self):
        path = library.new_database()
        with self.assertRaises(sqlite3.IntegrityError):
            library.lend(path, "zuri", "Dune")
        self.assertEqual(library.state(path)["loans"], {})

    def test_a_rule_nobody_declared_is_not_enforced(self):
        path = library.new_database(with_limit=False)
        for n in range(40):
            library.lend(path, "jay", f"book {n}")
        self.assertEqual(library.state(path)["books_out"]["jay"], 40)


class Durability(unittest.TestCase):
    def test_committed_return_survives_a_kill_and_uncommitted_does_not(self):
        path = jay_with_three()
        library.crash_between_two_returns(path)
        after = library.state(path)
        self.assertNotIn("Dune", after["loans"])               # committed before the kill: still returned
        self.assertIn("Emma", after["loans"])                  # never committed: still on loan
        self.assertEqual(after["books_out"]["jay"], 2)


if __name__ == "__main__":
    unittest.main()
