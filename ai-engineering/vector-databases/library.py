"""Makes the library: 50,000 book titles, and one embedding for each.

The titles are generated from word lists so that anyone can rebuild the same
library. Embedding them takes a minute or two the first time; after that the
vectors are read from books.npy.
"""
import itertools
import os
import random

import numpy as np

MODEL = os.environ.get("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
HERE = os.path.dirname(__file__) or "."

FORMS = ["A beginner's guide to", "The complete handbook of", "Mastering", "A short history of",
         "Weekend projects in", "The science of", "Common mistakes in", "Advanced", "Stories about", "A field guide to"]
TOPICS = ["growing tomatoes", "growing roses", "keeping bees", "baking sourdough bread", "brewing coffee",
          "repairing bicycles", "restoring old cars", "fixing motorcycle engines", "building wooden furniture",
          "knitting sweaters", "sewing dresses", "painting with watercolours", "portrait photography",
          "bird watching", "trail running", "long distance swimming", "playing chess", "learning the guitar",
          "playing jazz piano", "writing short stories", "learning Spanish", "learning Yoruba", "home plumbing",
          "wiring a house", "saving for retirement", "investing in property", "starting a small business",
          "training puppies", "caring for cats", "keeping tropical fish", "stargazing", "sailing small boats",
          "fly fishing", "camping in winter", "rock climbing", "cooking jollof rice", "making fresh pasta",
          "grilling fish", "making cheese", "growing herbs", "composting", "raising chickens",
          "programming in Python", "designing databases", "building websites", "ancient Rome",
          "the Benin Kingdom", "medieval castles", "ocean currents", "volcanoes"]
PLACES = ["on a balcony", "in a small apartment", "in the city", "in the countryside", "on a tight budget",
          "for busy parents", "for teenagers", "for retirees", "in cold climates", "in the tropics"]
EXTRAS = ["", ", second edition", ", illustrated", ": a practical approach", ": lessons from experts",
          ", volume two", ": what nobody tells you", ", revised", ": step by step", ", pocket edition"]


def titles(count=50_000, seed=3):
    everything = [f"{form} {topic} {place}{extra}" for form, topic, place, extra
                  in itertools.product(FORMS, TOPICS, PLACES, EXTRAS)]
    random.Random(seed).shuffle(everything)
    return everything[:count]


def questions():
    """250 plain-English questions, worded differently from the titles, used to test the searches."""
    wrap = [("how can I get better at", ""), ("tips for", " when you have no time"), ("is it hard to start", " as an adult"),
            ("what do I need for", " at home"), ("books about", " for my mother")]
    return [f"{before} {topic}{after}" for before, after in wrap for topic in TOPICS]


def embedder():
    from sentence_transformers import SentenceTransformer   # pip install sentence-transformers
    return SentenceTransformer(MODEL)


def load(count=50_000):
    """Return (titles, vectors). Vectors are unit length, so a dot product is cosine similarity."""
    books = titles(count)
    path = os.path.join(HERE, "books.npy")
    if os.path.exists(path) and len(np.load(path, mmap_mode="r")) == count:
        return books, np.load(path)
    print(f"embedding {count:,} titles (first run only)...")
    vectors = embedder().encode(books, normalize_embeddings=True, batch_size=256).astype("float32")
    np.save(path, vectors)
    return books, vectors
