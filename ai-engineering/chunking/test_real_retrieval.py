"""Retrieval tests with the real embedding model. Skipped if it is not installed."""
import unittest

try:
    from chunking import BOOK, QUESTIONS, Embedder, by_recipe, fixed_size, top_chunks, with_overlap
    EMBEDDER = Embedder()
except Exception:
    EMBEDDER = None


def retrieved(split, question):
    chunks = split(BOOK)
    return "\n".join(c for _, c in top_chunks(EMBEDDER, chunks, EMBEDDER.embed(chunks), question))


@unittest.skipIf(EMBEDDER is None, "embedding model not available")
class RealRetrievalTest(unittest.TestCase):
    def test_fixed_size_hands_over_the_pancake_ingredients_for_the_cake(self):
        text = retrieved(fixed_size, QUESTIONS[0])
        self.assertIn("## Birthday Cake", text)
        self.assertIn("2 tablespoons of sugar", text)      # the pancakes
        self.assertNotIn("2 cups of sugar", text)          # the cake's own list is missing

    def test_overlap_hands_over_the_cake_ingredients(self):
        self.assertIn("2 cups of sugar", retrieved(with_overlap, QUESTIONS[0]))

    def test_recipe_chunks_hand_over_the_whole_cake_recipe(self):
        text = retrieved(by_recipe, QUESTIONS[0])
        self.assertIn("2 cups of sugar", text)
        self.assertIn("35 minutes", text)


if __name__ == "__main__":
    unittest.main()
