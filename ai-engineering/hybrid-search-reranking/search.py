"""
Hybrid search and reranking, one stage at a time.

  keyword_search   scores parts by the words they share with the query (BM25)
  vector_search    scores parts by meaning (embeddings)
  fuse             merges two ranked lists by position (Reciprocal Rank Fusion)
  rerank           a cross-encoder reads the query and each candidate together
                   and puts the candidates in a better order

Run it:   python search.py
"""
import json
import math
import os
import re

import numpy as np

from catalog import PARTS

EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
RERANK_MODEL = os.environ.get("RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
TEXTS = [f"{number}: {description}" for number, description in PARTS]


def words(text):
    return re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower())     # keeps "kx-450" as one word


class KeywordSearch:
    """BM25: a part scores higher for sharing rare words with the query."""

    def __init__(self, texts, k1=1.5, b=0.75):
        self.docs = [words(t) for t in texts]
        self.k1, self.b = k1, b
        self.average = sum(len(d) for d in self.docs) / len(self.docs)
        counts = {}
        for doc in self.docs:
            for word in set(doc):
                counts[word] = counts.get(word, 0) + 1
        n = len(self.docs)
        self.rarity = {w: math.log(1 + (n - c + 0.5) / (c + 0.5)) for w, c in counts.items()}

    def search(self, query, top=10):
        scores = []
        for doc in self.docs:
            score = 0.0
            for word in words(query):
                f = doc.count(word)
                if f:
                    score += self.rarity[word] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(doc) / self.average))
            scores.append(score)
        order = sorted(range(len(scores)), key=lambda i: -scores[i])[:top]
        return [(i, round(scores[i], 3)) for i in order if scores[i] > 0]


class VectorSearch:
    """Embeddings: a part scores higher for meaning something close to the query."""

    def __init__(self, texts):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(EMBEDDING_MODEL)
        self.vectors = self.model.encode(texts, normalize_embeddings=True)

    def search(self, query, top=10):
        scores = self.vectors @ self.model.encode([query], normalize_embeddings=True)[0]
        order = np.argsort(scores)[::-1][:top]
        return [(int(i), round(float(scores[i]), 3)) for i in order]


def fuse(*ranked_lists, k=60, top=10):
    """Reciprocal Rank Fusion. Each list votes 1 / (k + position) for every item in it.
    Only positions are used, so it does not matter that the two searches score on different scales."""
    votes = {}
    for ranked in ranked_lists:
        for position, (item, _) in enumerate(ranked, start=1):
            votes[item] = votes.get(item, 0.0) + 1.0 / (k + position)
    order = sorted(votes, key=lambda item: -votes[item])[:top]
    return [(item, round(votes[item], 4)) for item in order]


class Reranker:
    """A cross-encoder. It reads the query and one candidate together and scores the pair,
    which is slower than comparing two ready-made embeddings and usually more accurate."""

    def __init__(self):
        from sentence_transformers import CrossEncoder
        self.model = CrossEncoder(RERANK_MODEL)

    def rerank(self, query, ranked, texts=TEXTS):
        scores = self.model.predict([(query, texts[item]) for item, _ in ranked])
        order = np.argsort(scores)[::-1]
        return [(ranked[i][0], round(float(scores[i]), 3)) for i in order]


def exact_part(query):
    """For a part number, do not search at all. Look it up."""
    numbers = {number.lower(): i for i, (number, _) in enumerate(PARTS)}
    return [numbers[w] for w in words(query) if w in numbers]


QUERIES = [
    ("KX-450", "KX-450"),
    ("rubber loop that spins my push mower's cutter", "KX-450"),
    ("something to stop my mower stalling from dirty fuel", "FF-077"),
]


def show(label, ranked, want, top=3):
    names = [PARTS[i][0] for i, _ in ranked]
    place = names.index(want) + 1 if want in names else None
    line = ", ".join(f"{PARTS[i][0]} ({s})" for i, s in ranked[:top]) or "nothing found"
    print(f"  {label:<18} {line}    -> {want} is " + (f"number {place}" if place else "not in the list"))
    return {"stage": label, "top": [{"part": PARTS[i][0], "score": s} for i, s in ranked[:5]], "position_of_right_part": place}


def demo():
    keyword, vector, reranker = KeywordSearch(TEXTS), VectorSearch(TEXTS), Reranker()
    out = []
    for query, want in QUERIES:
        print(f'\nsearch: "{query}"   (the right part is {want})')
        k, v = keyword.search(query), vector.search(query)
        h = fuse(k, v)
        r = reranker.rerank(query, h)
        stages = [show("keyword", k, want), show("vector", v, want), show("hybrid (fused)", h, want), show("hybrid + rerank", r, want)]
        out.append({"query": query, "right_part": want, "exact_lookup": [PARTS[i][0] for i in exact_part(query)], "stages": stages})
        if out[-1]["exact_lookup"]:
            print(f"  exact lookup       {out[-1]['exact_lookup'][0]}    (the part number is in the query, so no searching is needed)")
    with open("demo_output.json", "w") as f:
        json.dump(out, f, indent=2)


if __name__ == "__main__":
    demo()
