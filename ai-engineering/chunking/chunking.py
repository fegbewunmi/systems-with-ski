"""
Chunking: how a document is cut up before it is searched.

Grandma's cookbook is split three ways. Every chunk is embedded, and the
same questions are asked of each version. The script prints the two chunks
each version would hand to a language model, so you can read what it would
read. If ANTHROPIC_API_KEY is set, it also asks a real model to answer from
those two chunks.

Run it:   python chunking.py
"""
import json
import os
import re

import numpy as np

MODEL = os.environ.get("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
BOOK = open(os.path.join(os.path.dirname(__file__) or ".", "cookbook.md")).read()

QUESTIONS = [
    "What are the ingredients for the birthday cake?",
    "How long do I bake the birthday cake?",
    "How much salt goes in the pepper soup?",
]
TOP = 2      # how many chunks are handed to the model


def fixed_size(text, size=280):
    """Cut every `size` characters, wherever that lands."""
    return [text[i:i + size] for i in range(0, len(text), size)]


def with_overlap(text, size=280, overlap=100):
    """Same, but each chunk starts `overlap` characters before the last one ended."""
    step = size - overlap
    return [text[i:i + size] for i in range(0, len(text), step)]


def by_recipe(text):
    """Cut where the document already has seams: one chunk per '## ' heading."""
    parts = re.split(r"\n(?=## )", text)
    return [part.strip() for part in parts if part.startswith("## ")]


STRATEGIES = {
    "fixed size (280 characters)": fixed_size,
    "fixed size with overlap (280, overlap 100)": with_overlap,
    "one chunk per recipe": by_recipe,
}


class Embedder:
    def __init__(self, name=MODEL):
        from sentence_transformers import SentenceTransformer   # pip install sentence-transformers
        self.model = SentenceTransformer(name)

    def embed(self, texts):
        return self.model.encode(list(texts), normalize_embeddings=True)


def top_chunks(embedder, chunks, vectors, question, top=TOP):
    """Return [(score, chunk), ...] for the chunks closest in meaning to the question."""
    scores = vectors @ embedder.embed([question])[0]
    order = np.argsort(scores)[::-1][:top]
    return [(round(float(scores[i]), 3), chunks[i]) for i in order]


def answer(question, chunks):
    """Ask a real model to answer from the retrieved chunks only. Needs ANTHROPIC_API_KEY."""
    import urllib.request
    body = {"model": os.environ.get("MODEL_NAME", "claude-haiku-5-5"), "max_tokens": 400,
            "system": "You are a kitchen assistant. Answer the question using only the cookbook "
                      "excerpts provided. Answer in one short sentence.",
            "messages": [{"role": "user", "content": "Cookbook excerpts:\n\n" + "\n\n---\n\n".join(chunks)
                          + "\n\nQuestion: " + question}]}
    request = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                 "content-type": "application/json"})
    reply = json.load(urllib.request.urlopen(request))
    return "".join(block.get("text", "") for block in reply["content"]).strip()


def demo():
    embedder = Embedder()
    use_model = bool(os.environ.get("ANTHROPIC_API_KEY"))
    out = []
    for name, split in STRATEGIES.items():
        chunks = split(BOOK)
        vectors = embedder.embed(chunks)
        stored = sum(len(c) for c in chunks)
        print(f"\n=== {name}: {len(chunks)} chunks, {stored} characters stored ===")
        entry = {"strategy": name, "chunks": len(chunks), "characters_stored": stored, "answers": []}
        for question in QUESTIONS:
            found = top_chunks(embedder, chunks, vectors, question)
            print(f"\n  Q: {question}")
            for score, chunk in found:
                print(f"  chunk (score {score}):\n    | " + chunk.replace("\n", "\n    | "))
            reply = answer(question, [chunk for _, chunk in found]) if use_model else None
            if reply:
                print(f"  model answer: {reply}")
            entry["answers"].append({"question": question,
                                     "retrieved": [{"score": s, "chunk": c} for s, c in found],
                                     "model_answer": reply})
        out.append(entry)
    with open("demo_output.json", "w") as f:
        json.dump(out, f, indent=2)


if __name__ == "__main__":
    demo()
