"""Tests on made-up vectors, so no model or download is needed: python -m unittest test_vector_search"""
import unittest

import numpy as np

from vector_search import Neighborhoods, exact_search, recall


def clustered(groups=20, per_group=100, size=32, seed=5):
    rng = np.random.default_rng(seed)
    centres = rng.normal(size=(groups, size))
    points = np.vstack([c + rng.normal(scale=0.3, size=(per_group, size)) for c in centres])
    return (points / np.linalg.norm(points, axis=1, keepdims=True)).astype("float32")


class VectorSearchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vectors = clustered()
        cls.index = Neighborhoods(cls.vectors, groups=20)
        cls.query = cls.vectors[123]

    def test_exact_search_finds_the_vector_itself_first(self):
        self.assertEqual(exact_search(self.vectors, self.query)[0], 123)

    def test_exact_search_returns_results_best_first(self):
        found = exact_search(self.vectors, self.query)
        scores = self.vectors[found] @ self.query
        self.assertTrue(all(a >= b for a, b in zip(scores, scores[1:])))

    def test_every_vector_belongs_to_exactly_one_neighborhood(self):
        self.assertEqual(sorted(np.concatenate(self.index.members).tolist()), list(range(len(self.vectors))))

    def test_one_neighborhood_checks_far_fewer_vectors(self):
        _, checked = self.index.search(self.query, visit=1)
        self.assertLess(checked, len(self.vectors) / 4)

    def test_visiting_every_neighborhood_matches_exact_search(self):
        found, checked = self.index.search(self.query, visit=20)
        self.assertEqual(checked, len(self.vectors))
        self.assertEqual(recall(found, exact_search(self.vectors, self.query)), 1.0)

    def test_visiting_more_neighborhoods_never_lowers_recall(self):
        truth = exact_search(self.vectors, self.query)
        scores = [recall(self.index.search(self.query, visit=v)[0], truth) for v in (1, 5, 20)]
        self.assertEqual(scores, sorted(scores))

    def test_recall_counts_the_overlap(self):
        self.assertEqual(recall(np.array([1, 2, 3, 9]), np.array([1, 2, 3, 4])), 0.75)


if __name__ == "__main__":
    unittest.main()
