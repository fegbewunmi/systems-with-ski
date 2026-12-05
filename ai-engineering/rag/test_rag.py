"""Tests for the pipeline's own logic. They use a tiny word-counting embedder so they run anywhere,
with no model download. test_real_embeddings.py checks retrieval by meaning with the real model."""
import re, unittest, zlib
import numpy as np
import rag

STOP = set("a an and are as at be by can do for how i if in is it my of on or the to what with you your".split())


def word_count_embedder(texts):
    """Not a real embedding: one slot per word. Texts that share words point the same way."""
    out = np.zeros((len(texts), 4096))
    for row, text in enumerate(texts):
        for word in re.findall(r"[a-z]+", text.lower()):
            if word not in STOP:
                out[row, zlib.crc32(word.encode()) % 4096] += 1
    return out


CUTOFF = 0.2   # word counts score lower than real embeddings, so these tests use their own cutoff


def fake_model(prompt):
    return "MODEL SAW: " + prompt


class Chunking(unittest.TestCase):
    def test_one_chunk_per_paragraph_with_the_title_kept(self):
        chunks = rag.chunk("watering.md", "# Watering\n\nCactus: every four weeks.\n\nFerns: twice a week.\n")
        self.assertEqual([c.text for c in chunks], ["Watering: Cactus: every four weeks.", "Watering: Ferns: twice a week."])
        self.assertEqual(chunks[0].source, "watering.md")

    def test_the_whole_binder_is_indexed(self):
        index = rag.build_index(word_count_embedder)
        self.assertEqual(len(index.chunks), 19)
        self.assertEqual(index.vectors.shape[0], 19)


class Retrieval(unittest.TestCase):
    def setUp(self):
        self.index = rag.build_index(word_count_embedder)

    def test_the_right_chunk_is_in_the_top_three(self):
        texts = [c.text for _, c in self.index.search("How often do I water my desert cactus?", 3)]
        self.assertTrue(any("Desert cactus" in t for t in texts))

    def test_a_similar_but_wrong_chunk_is_retrieved_too(self):
        # the Christmas cactus note shares most of the question's words, so it comes back as well.
        # Retrieval hands the model candidates; it does not guarantee each one is the right one.
        texts = [c.text for _, c in self.index.search("How often do I water my desert cactus?", 3)]
        self.assertTrue(any("Christmas cactus" in t for t in texts))

    def test_search_returns_k_chunks_in_order(self):
        scores = [s for s, _ in self.index.search("fern light", 4)]
        self.assertEqual(len(scores), 4)
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_an_unrelated_question_scores_low_everywhere(self):
        best, _ = self.index.search("capital France", 1)[0]
        self.assertLess(best, CUTOFF)


class Generation(unittest.TestCase):
    def setUp(self):
        self.index = rag.build_index(word_count_embedder)

    def test_prompt_holds_the_notes_the_question_and_the_instruction(self):
        out = rag.answer("How often do I water my desert cactus?", self.index, fake_model, min_score=CUTOFF)
        self.assertIn("every four weeks", out["prompt"])
        self.assertIn("Question: How often do I water my desert cactus?", out["prompt"])
        self.assertIn("Use only the notes below", out["prompt"])
        self.assertIn("watering.md", out["sources"])

    def test_missing_information_is_not_sent_to_the_model(self):
        calls = []
        out = rag.answer("capital France", self.index, lambda p: calls.append(p) or "Paris", min_score=CUTOFF)
        self.assertEqual(out["answer"], "I can't find that in the care binder.")
        self.assertEqual(calls, [])

    def test_irrelevant_chunks_are_left_out_of_the_prompt(self):
        out = rag.answer("How often do I water my desert cactus?", self.index, fake_model, k=19, min_score=CUTOFF)
        self.assertNotIn("Opening hours", out["prompt"])


if __name__ == "__main__":
    unittest.main()
