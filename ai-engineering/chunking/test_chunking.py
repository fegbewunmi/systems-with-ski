"""Tests for the splitting itself. No model needed: python -m unittest test_chunking"""
import unittest

from chunking import BOOK, by_recipe, fixed_size, with_overlap


class ChunkingTest(unittest.TestCase):
    def test_fixed_size_loses_no_text(self):
        self.assertEqual("".join(fixed_size(BOOK)), BOOK)

    def test_fixed_size_chunks_are_the_size_asked_for(self):
        self.assertTrue(all(len(c) == 280 for c in fixed_size(BOOK)[:-1]))

    def test_fixed_size_cuts_the_cake_heading_away_from_its_ingredients(self):
        heading = [c for c in fixed_size(BOOK) if "## Birthday Cake" in c][0]
        self.assertNotIn("2 cups of sugar", heading)

    def test_fixed_size_leaves_an_ingredient_list_with_no_recipe_name(self):
        pancakes = [c for c in fixed_size(BOOK) if "2 tablespoons of sugar" in c][0]
        self.assertNotIn("Pancakes", pancakes)

    def test_overlap_repeats_the_end_of_the_previous_chunk(self):
        chunks = with_overlap(BOOK)
        self.assertEqual(chunks[0][-100:], chunks[1][:100])

    def test_overlap_keeps_the_cake_heading_with_its_sugar(self):
        self.assertTrue(any("## Birthday Cake" in c and "2 cups of sugar" in c for c in with_overlap(BOOK)))

    def test_overlap_stores_more_text(self):
        self.assertGreater(sum(map(len, with_overlap(BOOK))), sum(map(len, fixed_size(BOOK))))

    def test_one_chunk_per_recipe(self):
        chunks = by_recipe(BOOK)
        self.assertEqual(len(chunks), 5)
        self.assertTrue(all(c.startswith("## ") for c in chunks))

    def test_each_recipe_chunk_keeps_its_name_and_its_ingredients(self):
        cake = [c for c in by_recipe(BOOK) if c.startswith("## Birthday Cake")][0]
        self.assertIn("2 cups of sugar", cake)
        self.assertIn("35 minutes", cake)
        self.assertNotIn("Pepper Soup", cake)


if __name__ == "__main__":
    unittest.main()
