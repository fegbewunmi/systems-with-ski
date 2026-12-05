"""
Embeddings: turning meaning into numbers.

A supermarket with shelves arranged by meaning instead of by alphabet.
Every product description becomes a list of numbers (an embedding).
Descriptions that mean similar things get similar numbers, so finding
"something to clean the dishes" is a matter of finding the nearest numbers.

Run it:   python embeddings.py
"""
import json
import os

import numpy as np

# The products on the shelf. Short descriptions, the way a shop would label them.
PRODUCTS = [
    "Strawberry jam, made with fruit and sugar",
    "Raspberry jam, made with fruit and sugar",
    "Sugar-free strawberry fruit spread",
    "Honey, a jar of clear runny honey",
    "Peanut butter, smooth",
    "Salted butter, a block for spreading",
    "Sliced white bread",
    "Cornflakes breakfast cereal",
    "Whole milk, two litres",
    "Ground coffee, dark roast",
    "Dish soap, lemon scented",
    "Laundry detergent",
    "Motor oil for car engines",
    "Light bulbs, pack of two",
]

# Any sentence-transformers model works. Set EMBEDDING_MODEL to try another one,
# and expect different numbers: vectors from different models are not comparable.
MODEL = os.environ.get("EMBEDDING_MODEL", "all-MiniLM-L6-v2")


class Embedder:
    """Turns text into vectors using a trained embedding model."""

    def __init__(self, name=MODEL):
        from sentence_transformers import SentenceTransformer   # pip install sentence-transformers
        self.name = os.path.basename(name.rstrip("/"))
        self.model = SentenceTransformer(name)

    def embed(self, texts):
        # normalize_embeddings=True makes every vector length 1,
        # so a dot product is the cosine similarity.
        return self.model.encode(list(texts), normalize_embeddings=True)


def similarity(a, b):
    """Cosine similarity: 1.0 points the same way, 0 is unrelated."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))


class Shelf:
    """Embeds every product once, then answers searches by nearest meaning."""

    def __init__(self, embedder, products=PRODUCTS):
        self.embedder = embedder
        self.products = list(products)
        self.vectors = embedder.embed(self.products)      # the slow part, done once

    def search(self, query, top=3):
        q = self.embedder.embed([query])[0]
        scores = [similarity(q, v) for v in self.vectors]
        order = np.argsort(scores)[::-1][:top]
        return [(self.products[i], round(scores[i], 3)) for i in order]


def demo():
    embedder = Embedder()
    shelf = Shelf(embedder)
    first = shelf.vectors[0]

    out = {
        "embedding_model": embedder.name,
        "numbers_per_embedding": int(len(first)),
        "first_numbers_for_strawberry_jam": [round(float(x), 3) for x in first[:6]],
        "pairs": [],
        "searches": [],
    }

    print(f"model: {embedder.name}")
    print(f'"{PRODUCTS[0]}" becomes {len(first)} numbers, starting {out["first_numbers_for_strawberry_jam"]}\n')

    print("How alike are two products?")
    for a, b in [(0, 1), (0, 3), (0, 6), (0, 12)]:
        s = round(similarity(shelf.vectors[a], shelf.vectors[b]), 3)
        out["pairs"].append({"a": PRODUCTS[a], "b": PRODUCTS[b], "score": s})
        print(f"  {s:.3f}  {PRODUCTS[a]}  <->  {PRODUCTS[b]}")

    for query in ["something sweet to spread on toast",
                  "something to clean the dishes",
                  "sugar-free jam"]:
        results = shelf.search(query)
        out["searches"].append({"query": query,
                                "results": [{"product": p, "score": s} for p, s in results]})
        print(f'\nsearch: "{query}"')
        for p, s in results:
            print(f"  {s:.3f}  {p}")

    with open("demo_output.json", "w") as f:
        json.dump(out, f, indent=2)


if __name__ == "__main__":
    demo()
