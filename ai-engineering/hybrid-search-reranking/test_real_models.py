"""Tests with the real embedding model and reranker. Skipped if they are not installed."""
import unittest

from catalog import PARTS

try:
    from search import TEXTS, KeywordSearch, Reranker, VectorSearch, fuse
    KEYWORD, VECTOR, RERANKER = KeywordSearch(TEXTS), VectorSearch(TEXTS), Reranker()
except Exception:
    VECTOR = None

NAME = lambda ranked: [PARTS[i][0] for i, _ in ranked]
DESCRIPTION = "rubber loop that spins my push mower's cutter"


@unittest.skipIf(VECTOR is None, "models not available")
class RealModelTest(unittest.TestCase):
    def test_vector_search_confuses_two_part_numbers(self):
        self.assertEqual(NAME(VECTOR.search("KX-450"))[:2], ["KX-540", "KX-450"])

    def test_hybrid_gets_the_part_number_right(self):
        self.assertEqual(NAME(fuse(KEYWORD.search("KX-450"), VECTOR.search("KX-450")))[0], "KX-450")

    def test_vector_search_understands_the_description(self):
        self.assertEqual(NAME(VECTOR.search(DESCRIPTION))[0], "KX-450")

    def test_reranking_moves_the_right_part_to_the_top(self):
        fused = fuse(KEYWORD.search(DESCRIPTION), VECTOR.search(DESCRIPTION))
        self.assertEqual(NAME(fused).index("KX-450"), 2)
        self.assertEqual(NAME(RERANKER.rerank(DESCRIPTION, fused))[0], "KX-450")

    def test_reranking_can_also_make_a_result_worse(self):
        query = "something to stop my mower stalling from dirty fuel"
        fused = fuse(KEYWORD.search(query), VECTOR.search(query))
        self.assertEqual(NAME(fused)[0], "FF-077")
        self.assertNotEqual(NAME(RERANKER.rerank(query, fused))[0], "FF-077")


if __name__ == "__main__":
    unittest.main()
