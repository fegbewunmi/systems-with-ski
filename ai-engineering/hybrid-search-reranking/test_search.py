"""Tests for the parts that need no model: python -m unittest test_search"""
import unittest

from catalog import PARTS
from search import TEXTS, KeywordSearch, exact_part, fuse, words

NAME = lambda ranked: [PARTS[i][0] for i, _ in ranked]


class KeywordTest(unittest.TestCase):
    def setUp(self):
        self.keyword = KeywordSearch(TEXTS)

    def test_a_part_number_is_kept_as_one_word(self):
        self.assertEqual(words("KX-450 belt"), ["kx-450", "belt"])

    def test_a_part_number_finds_only_that_part(self):
        self.assertEqual(NAME(self.keyword.search("KX-450")), ["KX-450"])

    def test_a_description_in_other_words_misses_the_right_part(self):
        self.assertNotIn("KX-450", NAME(self.keyword.search("rubber loop that spins my push mower's cutter")))

    def test_no_shared_words_means_no_results(self):
        self.assertEqual(self.keyword.search("xylophone"), [])


class FusionTest(unittest.TestCase):
    def test_an_item_in_both_lists_beats_an_item_in_one(self):
        self.assertEqual(fuse([("a", 9), ("b", 8)], [("c", 0.9), ("a", 0.1)])[0][0], "a")

    def test_only_positions_matter_not_the_size_of_the_scores(self):
        small = fuse([("a", 0.2), ("b", 0.1)], [("b", 0.02), ("c", 0.01)])
        large = fuse([("a", 2000), ("b", 1000)], [("b", 200), ("c", 100)])
        self.assertEqual(small, large)

    def test_everything_from_either_list_is_kept(self):
        self.assertEqual({item for item, _ in fuse([("a", 1)], [("b", 1)])}, {"a", "b"})


class ExactLookupTest(unittest.TestCase):
    def test_finds_a_part_number_inside_a_sentence(self):
        self.assertEqual([PARTS[i][0] for i in exact_part("do you have the KX-450 in stock")], ["KX-450"])

    def test_no_part_number_no_lookup(self):
        self.assertEqual(exact_part("rubber loop for my mower"), [])


if __name__ == "__main__":
    unittest.main()
