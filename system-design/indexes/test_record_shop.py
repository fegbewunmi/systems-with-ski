"""python -m unittest test_record_shop      (uses a smaller shop so it runs in a few seconds)"""
import os
import unittest

from record_shop import insert_cost, make_shop, plan, timed

BY_ARTIST = "SELECT * FROM records WHERE artist = ?"


class IndexTest(unittest.TestCase):
    def setUp(self):
        self.db = make_shop("test_shop.db", rows=50_000)
        self.artist = self.db.execute("SELECT artist FROM records WHERE id = 49000").fetchone()[0]

    def tearDown(self):
        self.db.close()
        os.remove("test_shop.db")

    def test_without_an_index_sqlite_scans_the_table(self):
        self.assertEqual(plan(self.db, BY_ARTIST, (self.artist,)), "SCAN records")

    def test_with_an_index_sqlite_searches_it(self):
        self.db.execute("CREATE INDEX idx_artist ON records (artist)")
        self.assertIn("USING INDEX idx_artist", plan(self.db, BY_ARTIST, (self.artist,)))

    def test_the_index_changes_the_speed_not_the_answer(self):
        before = self.db.execute(BY_ARTIST, (self.artist,)).fetchall()
        self.db.execute("CREATE INDEX idx_artist ON records (artist)")
        self.assertEqual(self.db.execute(BY_ARTIST, (self.artist,)).fetchall(), before)

    def test_the_indexed_lookup_is_faster(self):
        slow, _ = timed(self.db, BY_ARTIST, (self.artist,))
        self.db.execute("CREATE INDEX idx_artist ON records (artist)")
        fast, _ = timed(self.db, BY_ARTIST, (self.artist,))
        self.assertLess(fast, slow)

    def test_an_index_on_artist_does_not_help_a_search_by_year(self):
        self.db.execute("CREATE INDEX idx_artist ON records (artist)")
        self.assertEqual(plan(self.db, "SELECT * FROM records WHERE year = 1977"), "SCAN records")

    def test_looking_up_by_id_never_needs_an_extra_index(self):
        self.assertIn("PRIMARY KEY", plan(self.db, "SELECT * FROM records WHERE id = 5"))

    def test_the_index_makes_the_file_bigger(self):
        self.db.commit()
        before = os.path.getsize("test_shop.db")
        self.db.execute("CREATE INDEX idx_artist ON records (artist)")
        self.db.commit()
        self.assertGreater(os.path.getsize("test_shop.db"), before)


class InsertCostTest(unittest.TestCase):
    def test_five_indexes_make_inserts_slower_than_none(self):
        none, _ = insert_cost([], rows=20_000)
        five, _ = insert_cost(["artist", "album", "year", "genre", "price"], rows=20_000)
        self.assertGreater(five, none)


if __name__ == "__main__":
    unittest.main()
