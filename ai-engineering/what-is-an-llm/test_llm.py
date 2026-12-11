"""python3 -m unittest -v   (loads the model once; allow a couple of minutes)"""
import unittest
import torch
import llm

S = "Sole Street's return policy: unworn sneakers can be returned within"


class TestLLM(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tok, cls.model = llm.load(); cls.ids = llm.encode(S)

    def test_tokens_round_trip(self):
        self.assertEqual("".join(p for p, _ in llm.tokens(S)), S)

    def test_every_token_is_in_the_vocabulary(self):
        self.assertTrue(all(0 <= i < llm.facts()["vocabulary"] for _, i in llm.tokens(S)))

    def test_one_score_per_vocabulary_entry(self):
        self.assertEqual(llm.next_token(self.ids)["logits"].shape[0], llm.facts()["vocabulary"])

    def test_probabilities_add_up_to_one(self):
        self.assertAlmostEqual(float(llm.next_token(self.ids)["probs"].sum()), 1.0, places=4)

    def test_softmax_keeps_the_order_of_the_logits(self):
        r = llm.next_token(self.ids)
        self.assertEqual(int(r["logits"].argmax()), int(r["probs"].argmax()))

    def test_low_temperature_sharpens_and_high_flattens(self):
        cold, hot = llm.next_token(self.ids, temperature=0.5)["probs"].max(), llm.next_token(self.ids, temperature=1.5)["probs"].max()
        self.assertGreater(float(cold), float(hot))

    def test_greedy_is_repeatable_here(self):
        self.assertEqual(llm.generate(self.ids, 8)["text"], llm.generate(self.ids, 8)["text"])

    def test_kv_cache_gives_the_same_tokens(self):
        self.assertEqual(llm.generate(self.ids, 10, use_cache=True)["ids"], llm.generate(self.ids, 10, use_cache=False)["ids"])

    def test_hand_written_loop_matches_the_library(self):
        mine = llm.generate(self.ids, 10, stop_at_end=False)["ids"]
        theirs = self.model.generate(self.ids, max_new_tokens=10, do_sample=False, pad_token_id=self.tok.eos_token_id)[0, self.ids.shape[1]:].tolist()
        self.assertEqual(mine, theirs[:len(mine)])

    def test_same_seed_same_sample(self):
        self.assertEqual(llm.generate(self.ids, 6, temperature=1.0, seed=3)["text"], llm.generate(self.ids, 6, temperature=1.0, seed=3)["text"])

    def test_attention_rows_add_up_to_one(self):
        _, last, _ = llm.attention("Jay put the sneakers in the box.")
        self.assertTrue(torch.allclose(last.sum(-1), torch.ones(last.shape[:2]), atol=1e-3))

    def test_context_changes_the_prediction_not_the_weights(self):
        before = sum(float(p.sum()) for p in list(self.model.parameters())[:3])
        llm.next_token(llm.encode("Returns: within 14 days.\n\n" + S))
        self.assertEqual(before, sum(float(p.sum()) for p in list(self.model.parameters())[:3]))

    def test_chat_format_adds_special_tokens(self):
        text = self.tok.decode(llm.chat_ids("Hello")[0])
        self.assertIn("<|start_header_id|>user<|end_header_id|>", text); self.assertIn("assistant", text)


if __name__ == "__main__":
    unittest.main()
