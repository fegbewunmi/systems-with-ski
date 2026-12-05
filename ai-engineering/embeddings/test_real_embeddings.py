"""Tests against the real model: python -m unittest test_real_embeddings
Skipped when sentence-transformers is not installed."""
import unittest

try:
    from embeddings import Embedder, Shelf, similarity
    SHELF = Shelf(Embedder())
except Exception as error:                      # no library or no model
    SHELF, WHY = None, str(error)


@unittest.skipIf(SHELF is None, "embedding model not available")
class RealModelTest(unittest.TestCase):
    def test_every_product_gets_the_same_number_of_numbers(self):
        self.assertEqual({len(v) for v in SHELF.vectors}, {384})

    def test_two_jams_are_closer_than_jam_and_motor_oil(self):
        v = SHELF.vectors
        self.assertGreater(similarity(v[0], v[1]), 0.8)
        self.assertLess(similarity(v[0], v[12]), 0.2)

    def test_search_works_without_shared_words(self):
        # "clean" appears in no product description.
        self.assertEqual(SHELF.search("something to clean the dishes")[0][0],
                         "Dish soap, lemon scented")

    def test_similar_is_not_the_same_as_right(self):
        # The sugary jams outrank the one product that is actually sugar-free.
        names = [p for p, _ in SHELF.search("sugar-free jam")]
        self.assertIn("made with fruit and sugar", names[0])
        self.assertEqual(names[2], "Sugar-free strawberry fruit spread")


if __name__ == "__main__":
    unittest.main()
