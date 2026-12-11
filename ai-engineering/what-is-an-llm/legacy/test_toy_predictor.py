import random, unittest
from toy_predictor import CORPUS, generate, next_word_scores, train


class ToyPredictor(unittest.TestCase):
    def setUp(self):
        self.model = train(CORPUS.read_text())

    def test_scores_are_probabilities(self):
        scores = next_word_scores(self.model, "within")
        self.assertAlmostEqual(sum(scores.values()), 1.0)
        self.assertEqual(max(scores, key=scores.get), "30")          # the most common pattern in the text scores highest

    def test_generates_one_word_at_a_time_from_the_prompt(self):
        out = generate(self.model, "returns are accepted within", rng=random.Random(1))
        self.assertTrue(out.startswith("returns are accepted within "))

    def test_same_prompt_can_give_different_answers(self):
        outs = {generate(self.model, "returns are accepted within", rng=random.Random(s)) for s in range(30)}
        self.assertGreater(len(outs), 1)                               # it selects, it does not always take the top word

    def test_it_only_knows_patterns_from_its_text(self):
        self.assertEqual(next_word_scores(self.model, "sneakers"), {})   # never saw the word, so it has nothing to go on


if __name__ == "__main__":
    unittest.main()
