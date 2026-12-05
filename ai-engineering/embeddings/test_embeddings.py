"""Tests for the arithmetic. No model needed: python -m unittest test_embeddings"""
import unittest

import numpy as np

from embeddings import Shelf, similarity


class TinyEmbedder:
    """Three hand-made numbers per product, so the tests need no download."""
    name = "tiny"
    table = {
        "jam":       [0.9, 0.1, 0.0],
        "honey":     [0.8, 0.3, 0.0],
        "motor oil": [0.0, 0.1, 0.9],
        "sweet":     [1.0, 0.0, 0.0],
    }

    def embed(self, texts):
        return np.array([self.table[t] for t in texts], dtype=float)


class SimilarityTest(unittest.TestCase):
    def test_same_direction_scores_one(self):
        self.assertAlmostEqual(similarity([1, 2, 3], [2, 4, 6]), 1.0)

    def test_unrelated_directions_score_zero(self):
        self.assertAlmostEqual(similarity([1, 0], [0, 1]), 0.0)

    def test_opposite_directions_score_minus_one(self):
        self.assertAlmostEqual(similarity([1, 0], [-1, 0]), -1.0)

    def test_length_does_not_matter(self):
        self.assertAlmostEqual(similarity([1, 1], [5, 5]), similarity([1, 1], [1, 1]))


class ShelfTest(unittest.TestCase):
    def setUp(self):
        self.shelf = Shelf(TinyEmbedder(), ["jam", "honey", "motor oil"])

    def test_nearest_product_comes_first(self):
        self.assertEqual(self.shelf.search("sweet")[0][0], "jam")

    def test_results_are_sorted_by_score(self):
        scores = [s for _, s in self.shelf.search("sweet")]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_top_limits_the_results(self):
        self.assertEqual(len(self.shelf.search("sweet", top=2)), 2)

    def test_search_always_returns_something(self):
        # Nothing here is sweet-free; the shelf still hands back its nearest items.
        self.assertEqual(self.shelf.search("sweet", top=3)[-1][0], "motor oil")


if __name__ == "__main__":
    unittest.main()
