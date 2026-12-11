"""Measure retrieval and answers separately.

The 24 questions are synthetic: I wrote them the way a customer might ask, and labelled the passage
(or passages) that answer each one."""
import os, re
from rank_bm25 import BM25Okapi
import rag

TEST_SET = [
    ("How long do I have to send shoes back?", ["returns.md#1"]),
    ("Who pays for postage when I send a pair back?", ["returns.md#2"]),
    ("When will I get my money back?", ["returns.md#5"]),
    ("The box arrived crushed and one shoe is scuffed. What now?", ["returns.md#6"]),
    ("I need a bigger size. How do I swap?", ["exchanges.md#1"]),
    ("Is it free to change size?", ["exchanges.md#2"]),
    ("How fast is your quickest delivery?", ["shipping.md#2"]),
    ("Do you deliver to Toronto?", ["shipping.md#3"]),
    ("It says delivered but nothing is here.", ["shipping.md#5"]),
    ("Should I size up for high tops?", ["sizing.md#2"]),
    ("Do you sell half sizes?", ["sizing.md#1"]),
    ("Can I throw them in the washer?", ["care.md#2"]),
    ("The sole is peeling off after three months.", ["warranty.md#1"]),
    ("My dog chewed the heel. Is that covered?", ["warranty.md#2"]),
    ("How many points do I need for money off?", ["rewards.md#2"]),
    ("Are you open on Sundays?", ["shop.md#1"]),
    ("Can I pay when the parcel arrives?", ["orders.md#2"]),
    ("Can I cancel after ordering?", ["orders.md#1"]),
    ("Do students get money off?", ["orders.md#5"]),
    ("I've only tried them on in my living room and they pinch. Can I send them back?", ["returns.md#3"]),
    # questions that need two passages
    ("I'm in Canada. How long does delivery take, and who pays if I send them back?", ["shipping.md#3", "returns.md#2"]),
    ("They pinch after I tried them on indoors. Can I return them, and how long do I have?", ["returns.md#3", "returns.md#1"]),
    ("The sole came unglued after I machine washed them. Is that covered?", ["warranty.md#2", "care.md#2"]),
    ("Can I use a discount code on a final sale pair and return it if it doesn't fit?", ["orders.md#4", "returns.md#4"]),
]


# ---- metrics -------------------------------------------------------------------------------------
def hit_at(ranked, relevant, k):
    """1 if at least one relevant passage is in the top k."""
    return int(any(r in ranked[:k] for r in relevant))


def recall_at(ranked, relevant, k):
    """The share of the relevant passages that are in the top k."""
    return sum(r in ranked[:k] for r in relevant) / len(relevant)


def reciprocal_rank(ranked, relevant):
    """1 / the position of the first relevant passage. First place scores 1, second 0.5, fifth 0.2."""
    return next((1 / (i + 1) for i, r in enumerate(ranked) if r in relevant), 0.0)


def score(retrieve, test_set=TEST_SET, depth=10):
    """retrieve(question, k) -> list of passage ids, best first."""
    rows = [(q, rel, retrieve(q, depth)) for q, rel in test_set]; n = len(rows)
    out = {"questions": n, "mrr": round(sum(reciprocal_rank(r, rel) for _, rel, r in rows) / n, 3)}
    for k in (1, 3, 5):
        out[f"hit_rate@{k}"] = round(sum(hit_at(r, rel, k) for _, rel, r in rows) / n, 3)
        out[f"recall@{k}"] = round(sum(recall_at(r, rel, k) for _, rel, r in rows) / n, 3)
    out["first_relevant_rank"] = {q: next((i + 1 for i, x in enumerate(r) if x in rel), None) for q, rel, r in rows}
    return out


# ---- other ways to retrieve, to compare with plain embedding search ----------------------------------
def words(text):
    return re.findall(r"[a-z0-9\-]+", text.lower())


class Retrievers:
    def __init__(self, index):
        self.index, self.chunks = index, index.all()
        self.bm25 = BM25Okapi([words(c["text"]) for c in self.chunks]); self._cross = None

    def dense(self, q, k):
        return [p["id"] for p in self.index.search(q, k)]

    def keyword(self, q, k):
        scores = self.bm25.get_scores(words(q))
        return [self.chunks[i]["id"] for i in sorted(range(len(scores)), key=lambda i: -scores[i])[:k]]

    def hybrid(self, q, k, depth=20):
        """Reciprocal rank fusion: a passage scores 1/(60 + rank) in each list, and the scores are added."""
        total = {}
        for ranked in (self.dense(q, depth), self.keyword(q, depth)):
            for i, cid in enumerate(ranked): total[cid] = total.get(cid, 0) + 1 / (60 + i + 1)
        return sorted(total, key=lambda c: -total[c])[:k]

    def rerank(self, q, k, depth=10):
        """Take the top 10 from embedding search, then let a cross-encoder read the question and each passage together."""
        if self._cross is None:
            from sentence_transformers import CrossEncoder
            self._cross = CrossEncoder(os.environ.get("RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2"))
        cands = self.index.search(q, depth); s = self._cross.predict([(q, c["text"]) for c in cands])
        return [c["id"] for _, c in sorted(zip(s, cands), key=lambda x: -x[0])][:k]

    def rewrite(self, q, k, cache={}):
        """Ask the language model to turn the customer's message into a search query first."""
        if q not in cache:
            cache[q] = rag.call_model("Rewrite the customer's message as a short search query for a shoe shop's policy handbook. Use the words a policy document would use. Reply with the query only.", q, 600)["text"].strip()
        return self.dense(cache[q], k)
