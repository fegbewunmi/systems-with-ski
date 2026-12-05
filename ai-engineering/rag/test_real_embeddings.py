"""Retrieval by meaning, with the real embedding model. Skipped if sentence-transformers is not installed."""
import unittest
import rag

try:
    INDEX = rag.build_index(rag.SentenceEmbedder())
except ImportError:
    INDEX = None


@unittest.skipIf(INDEX is None, "pip install sentence-transformers to run these")
class RealEmbeddings(unittest.TestCase):
    def top(self, question):
        return INDEX.search(question, 1)[0]

    def test_cactus_question_finds_the_cactus_watering_note(self):
        texts = [c.text for _, c in INDEX.search("How often do I water my cactus?", 3)]
        self.assertTrue(any("Desert cactus" in t for t in texts))

    def test_different_words_same_meaning(self):
        # the question never says "stunted", "growth" or "nutrients"
        self.assertIn("Stunted growth", self.top("My plant hasn't gotten any bigger in months.")[1].text)

    def test_question_outside_the_binder_scores_below_the_cutoff(self):
        self.assertLess(self.top("What is the capital of France?")[0], rag.MIN_SCORE)

    def test_missing_information_gets_an_honest_answer(self):
        out = rag.answer("What is the capital of France?", INDEX, lambda prompt: "Paris")
        self.assertEqual(out["answer"], "I can't find that in the care binder.")


if __name__ == "__main__":
    unittest.main()
