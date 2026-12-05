"""
Vector search: checking every book versus checking a few neighborhoods.

exact_search    compares the question with every vector. Always finds the true nearest.
Neighborhoods  a small index (the idea behind IVF indexes): group the vectors around
                signposts once, then for each question only look inside the closest groups.

The demo measures speed and recall for 1 neighborhood, 5, 20, and every book,
over 250 plain-English questions.
Recall = how many of the true top 10 the faster search also found.

Run it:   python vector_search.py
"""
import json
import time

import numpy as np

from library import embedder, load, questions

def exact_search(vectors, query, top=10):
    """Compare the query with every vector."""
    scores = vectors @ query
    best = np.argpartition(scores, -top)[-top:]
    return best[np.argsort(scores[best])[::-1]]


class Neighborhoods:
    """A tiny IVF-style index: k-means signposts, and a list of members for each."""

    def __init__(self, vectors, groups=1000, rounds=8, seed=0):
        self.vectors = vectors
        rng = np.random.default_rng(seed)
        self.signposts = vectors[rng.choice(len(vectors), groups, replace=False)].copy()
        for _ in range(rounds):                                   # plain k-means
            nearest = np.argmax(vectors @ self.signposts.T, axis=1)
            for g in range(groups):
                members = vectors[nearest == g]
                if len(members):
                    centre = members.mean(axis=0)
                    self.signposts[g] = centre / np.linalg.norm(centre)
        nearest = np.argmax(vectors @ self.signposts.T, axis=1)
        self.members = [np.where(nearest == g)[0] for g in range(groups)]

    def search(self, query, top=10, visit=1):
        """Look only inside the `visit` neighborhoods whose signposts are closest."""
        closest = np.argsort(self.signposts @ query)[::-1][:visit]
        candidates = np.concatenate([self.members[g] for g in closest])
        scores = self.vectors[candidates] @ query
        best = np.argsort(scores)[::-1][:top]
        return candidates[best], len(candidates)


def recall(found, truth):
    return len(set(found.tolist()) & set(truth.tolist())) / len(truth)


def demo():
    books, vectors = load()
    asked = questions()
    tests = embedder().encode(asked, normalize_embeddings=True).astype("float32")

    start = time.perf_counter()
    truths = [exact_search(vectors, q) for q in tests]
    exact_ms = (time.perf_counter() - start) * 1000 / len(tests)

    start = time.perf_counter()
    index = Neighborhoods(vectors)
    build = time.perf_counter() - start

    out = {"books": len(books), "numbers_per_book": int(vectors.shape[1]), "test_queries": len(tests),
           "index_build_seconds": round(build, 1), "neighborhoods": len(index.members), "settings": []}
    print(f"{len(books):,} books, {vectors.shape[1]} numbers each. Index built in {build:.1f} s "
          f"({len(index.members)} neighborhoods).\n")
    print(f"{'search':<28}{'books checked':>14}{'ms per query':>14}{'recall@10':>11}")
    for label, visit in [("1 neighborhood", 1), ("5 neighborhoods", 5), ("20 neighborhoods", 20)]:
        start = time.perf_counter()
        results = [index.search(q, visit=visit) for q in tests]
        ms = (time.perf_counter() - start) * 1000 / len(tests)
        checked = int(np.mean([n for _, n in results]))
        rec = float(np.mean([recall(found, truth) for (found, _), truth in zip(results, truths)]))
        out["settings"].append({"search": label, "books_checked": checked, "ms_per_query": round(ms, 3), "recall_at_10": round(rec, 3)})
        print(f"{label:<28}{checked:>14,}{ms:>14.3f}{rec:>11.3f}")
    out["settings"].append({"search": "every book (exact)", "books_checked": len(books), "ms_per_query": round(exact_ms, 3), "recall_at_10": 1.0})
    print(f"{'every book (exact)':<28}{len(books):>14,}{exact_ms:>14.3f}{1.0:>11.3f}")

    # Show one question where looking in a single neighborhood missed something.
    misses = [(recall(index.search(q, visit=1)[0], truth), i) for i, (q, truth) in enumerate(zip(tests, truths))]
    worst = min(misses)[1]
    exact = [books[i] for i in truths[worst][:3]]
    approx = [books[i] for i in index.search(tests[worst], visit=1)[0][:3]]
    out["example"] = {"question": asked[worst], "recall_with_one_neighborhood": min(misses)[0],
                      "exact_top3": exact, "one_neighborhood_top3": approx}
    print(f'\n"{asked[worst]}"  (1 neighborhood found {min(misses)[0]:.0%} of the true top 10)\n  every book:      '
          + "\n                   ".join(exact) + "\n  1 neighborhood: " + "\n                   ".join(approx))
    with open("demo_output.json", "w") as f:
        json.dump(out, f, indent=2)


if __name__ == "__main__":
    demo()
