"""A small RAG pipeline with no framework, so every step is visible.

Phase 1 (before any question): load the documents, cut them into chunks, embed each chunk, keep them in an index.
Phase 2 (for each question):   embed the question, find the nearest chunks, put them in the prompt, generate.
"""
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

BINDER = Path(__file__).with_name("care_binder")
MIN_SCORE = 0.3   # below this similarity, treat a chunk as "not about the question"


# ---------- Phase 1: prepare the documents ----------

@dataclass
class Chunk:
    source: str   # which file it came from
    text: str     # the passage, with its section title kept for context


def load_documents(folder: Path = BINDER) -> dict[str, str]:
    return {p.name: p.read_text() for p in sorted(folder.glob("*.md"))}


def chunk(source: str, document: str) -> list[Chunk]:
    """One chunk per paragraph. The document's title is kept on every chunk,
    so "water once a week" still says which section it belongs to."""
    lines = document.strip().splitlines()
    title = lines[0].lstrip("# ").strip()
    paragraphs = [p.strip() for p in "\n".join(lines[1:]).split("\n\n") if p.strip()]
    return [Chunk(source, f"{title}: {p}") for p in paragraphs]


class SentenceEmbedder:
    """Turns text into a list of numbers (an embedding). all-MiniLM-L6-v2 gives 384 numbers per text."""

    def __init__(self, name: str = "all-MiniLM-L6-v2"):
        from sentence_transformers import SentenceTransformer   # pip install sentence-transformers
        self.model = SentenceTransformer(name)

    def __call__(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self.model.encode(texts))


class Index:
    """Chunks stored next to their embeddings. Small enough to search by comparing against every one.
    A vector database does this same job for millions of chunks."""

    def __init__(self, embed):
        self.embed, self.chunks, self.vectors = embed, [], np.zeros((0, 0))

    def add(self, chunks: list[Chunk]):
        self.chunks += chunks
        self.vectors = _unit(self.embed([c.text for c in self.chunks]))

    def search(self, question: str, k: int = 3) -> list[tuple[float, Chunk]]:
        """Embed the question the same way, then rank chunks by cosine similarity (1.0 = same direction)."""
        q = _unit(self.embed([question]))[0]
        scores = self.vectors @ q
        best = np.argsort(-scores)[:k]
        return [(float(scores[i]), self.chunks[i]) for i in best]


def _unit(v: np.ndarray) -> np.ndarray:
    return v / np.clip(np.linalg.norm(v, axis=1, keepdims=True), 1e-9, None)


def build_index(embed, folder: Path = BINDER) -> Index:
    index = Index(embed)
    index.add([c for name, doc in load_documents(folder).items() for c in chunk(name, doc)])
    return index


# ---------- Phase 2: answer a question ----------

def build_prompt(question: str, hits: list[tuple[float, Chunk]]) -> str:
    notes = "\n".join(f"[{c.source}] {c.text}" for _, c in hits)
    return ("You answer questions for a plant shop. Use only the notes below. "
            "If the notes do not contain the answer, say you don't know. Name the file you used.\n\n"
            f"Notes:\n{notes}\n\nQuestion: {question}")


def answer(question: str, index: Index, ask, k: int = 3, min_score: float = MIN_SCORE) -> dict:
    """ask is any function that takes a prompt and returns the model's reply."""
    hits = [h for h in index.search(question, k) if h[0] >= min_score]
    if not hits:   # nothing in the binder is close to this question, so don't ask the model to guess
        return {"answer": "I can't find that in the care binder.", "sources": [], "prompt": None}
    prompt = build_prompt(question, hits)
    return {"answer": ask(prompt), "sources": [c.source for _, c in hits], "prompt": prompt}


def ask_model(prompt: str) -> str:
    """Send a prompt to a real model. Needs MODEL_NAME and ANTHROPIC_API_KEY (or OPENAI_API_KEY)."""
    import httpx
    model = os.environ["MODEL_NAME"]
    if os.environ.get("ANTHROPIC_API_KEY"):
        r = httpx.post("https://api.anthropic.com/v1/messages", timeout=60,
                       headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"},
                       json={"model": model, "max_tokens": 200, "messages": [{"role": "user", "content": prompt}]})
        r.raise_for_status()
        return "".join(b["text"] for b in r.json()["content"] if b.get("type") == "text").strip()
    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
    r = httpx.post(base + "/chat/completions", timeout=60, headers={"authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
                   json={"model": model, "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()
