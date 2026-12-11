"""python3 -m unittest -v     No model, no download and no API key needed.
The index is tested with a tiny stand-in embedder that only matches shared words. The real embedding
model is exercised by experiments.py."""
import hashlib, math, re, unittest
import rag, evaluate as ev


def word_embed(texts, dims=256):
    out = []
    for t in texts:
        v = [0.0] * dims
        for w in re.findall(r"[a-z0-9]+", t.lower()):
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % dims] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        out.append([x / n for x in v])
    return out


def handbook(**extra):
    return rag.chunk_folder("handbook", status="current", audience="public", version="2026", **extra)


class Chunking(unittest.TestCase):
    def test_nine_files_become_44_passages(self):
        c = handbook(); self.assertEqual(len(c), 44); self.assertEqual(len({x["source"] for x in c}), 9)

    def test_every_passage_keeps_its_title_and_source(self):
        c = rag.chunk_file("handbook/returns.md")
        self.assertTrue(all(x["text"].startswith("Returns: ") for x in c)); self.assertEqual(c[0]["id"], "returns.md#1"); self.assertIn("14 days", c[0]["text"])

    def test_ids_are_unique(self):
        ids = [x["id"] for x in handbook()]; self.assertEqual(len(ids), len(set(ids)))

    def test_labels_are_attached(self):
        self.assertEqual(rag.chunk_folder("archive", status="archived", version="2025")[0]["status"], "archived")


class TheIndex(unittest.TestCase):
    def setUp(self):
        self.index = rag.Index(embed_fn=word_embed); self.index.add(handbook())

    def test_everything_is_stored(self):
        self.assertEqual(self.index.count(), 44)

    def test_search_returns_k_passages_best_first(self):
        hits = self.index.search("refunds go back to the original payment method", 3)
        self.assertEqual(len(hits), 3); self.assertEqual(hits[0]["id"], "returns.md#5"); self.assertGreaterEqual(hits[0]["score"], hits[1]["score"])

    def test_search_always_returns_something(self):
        self.assertEqual(len(self.index.search("do you price match other shops", 3)), 3)

    def test_filter_keeps_archived_passages_out(self):
        self.index.add(rag.chunk_folder("archive", status="archived", audience="public", version="2025"))
        q = "unworn items can be returned within 30 days of delivery"
        self.assertEqual(self.index.search(q, 1)[0]["source"], "returns-2025.md")
        self.assertTrue(all(h["status"] == "current" for h in self.index.search(q, 5, where={"status": "current"})))

    def test_filter_keeps_staff_documents_from_customers(self):
        self.index.add(rag.chunk_folder("staff", status="current", audience="staff", version="2026"))
        q = "staff get 30 percent off"
        self.assertEqual(self.index.search(q, 1)[0]["audience"], "staff")
        self.assertTrue(all(h["audience"] == "public" for h in self.index.search(q, 5, where={"audience": "public"})))

    def test_replacing_a_document_removes_its_old_passages(self):
        new = [dict(c, text=c["text"].replace("14 days", "21 days")) for c in handbook() if c["source"] == "returns.md"]
        self.index.replace_document("returns.md", new)
        self.assertEqual(self.index.count(), 44)
        texts = " ".join(c["text"] for c in self.index.all() if c["source"] == "returns.md")
        self.assertIn("21 days", texts); self.assertNotIn("14 days of delivery. The shoes", texts)

    def test_removing_a_document(self):
        self.index.remove_document("care.md"); self.assertFalse(any(c["source"] == "care.md" for c in self.index.all()))


class ThePrompt(unittest.TestCase):
    def test_prompt_has_the_passages_their_files_and_the_question(self):
        p = rag.build_prompt("How long?", [{"source": "returns.md", "text": "Returns: within 14 days."}])
        self.assertIn("[returns.md] Returns: within 14 days.", p); self.assertTrue(p.endswith("Customer question: How long?"))

    def test_instructions_tell_the_model_to_stay_inside_the_passages(self):
        self.assertIn("only from the handbook passages", rag.INSTRUCTIONS); self.assertIn("say you don't know", rag.INSTRUCTIONS)


class Metrics(unittest.TestCase):
    RANKED = ["a", "b", "c", "d", "e"]

    def test_hit_rate(self):
        self.assertEqual(ev.hit_at(self.RANKED, ["c"], 3), 1); self.assertEqual(ev.hit_at(self.RANKED, ["c"], 2), 0)

    def test_recall_differs_from_hit_rate_when_two_passages_are_needed(self):
        self.assertEqual(ev.hit_at(self.RANKED, ["a", "e"], 3), 1); self.assertEqual(ev.recall_at(self.RANKED, ["a", "e"], 3), 0.5); self.assertEqual(ev.recall_at(self.RANKED, ["a", "e"], 5), 1.0)

    def test_reciprocal_rank(self):
        self.assertEqual(ev.reciprocal_rank(self.RANKED, ["a"]), 1.0); self.assertEqual(ev.reciprocal_rank(self.RANKED, ["b"]), 0.5); self.assertEqual(ev.reciprocal_rank(self.RANKED, ["z"]), 0.0)

    def test_score_on_a_perfect_retriever(self):
        s = ev.score(lambda q, k: dict(ev.TEST_SET)[q] + ["x"] * k)
        self.assertEqual(s["hit_rate@1"], 1.0); self.assertEqual(s["mrr"], 1.0); self.assertEqual(s["recall@3"], 1.0)

    def test_every_labelled_passage_exists(self):
        ids = {c["id"] for c in handbook()}
        self.assertTrue(all(r in ids for _, rel in ev.TEST_SET for r in rel)); self.assertEqual(len(ev.TEST_SET), 24)

    def test_hybrid_fusion_prefers_passages_both_lists_agree_on(self):
        index = rag.Index(embed_fn=word_embed); index.add(handbook()); rv = ev.Retrievers(index)
        q = "refunds go back to the original payment method"
        self.assertEqual(rv.hybrid(q, 1), ["returns.md#5"]); self.assertEqual(rv.keyword(q, 1), ["returns.md#5"])


if __name__ == "__main__":
    unittest.main()
