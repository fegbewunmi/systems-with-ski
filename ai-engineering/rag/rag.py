"""RAG in one file: prepare the documents, then retrieve and answer.

Preparation (before any question):   chunk -> embed -> store
Question time:                        embed the question -> search -> build the prompt -> generate

The handbook in this folder is a synthetic example written for the lesson."""
import glob, json, os, time, urllib.error, urllib.request
import chromadb

MODEL = "claude-haiku-5-5"
EMBED_MODEL = os.environ.get("EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
INSTRUCTIONS = ("You are the support assistant for Sole Street, a sneaker store. Answer only from the handbook passages in the message. "
                "If the passages do not contain the answer, say you don't know and offer to pass the question to a person. "
                "Keep it to two or three sentences and name the handbook file you used.")
_embedder = None


def embed(texts):
    """Text in, one list of numbers per text out. Similar meaning, similar numbers."""
    global _embedder
    if _embedder is None:
        from sentence_transformers import SentenceTransformer
        _embedder = SentenceTransformer(EMBED_MODEL)
    return _embedder.encode(list(texts), normalize_embeddings=True).tolist()


# ---- 1. chunk ----------------------------------------------------------------------------------
def chunk_file(path, **metadata):
    """One passage per paragraph, with the file's title kept on each one so it makes sense alone."""
    paragraphs = [p.strip() for p in open(path).read().split("\n\n") if p.strip()]
    title, name = paragraphs[0].lstrip("# "), os.path.basename(path)
    return [{"id": f"{name}#{i}", "text": f"{title}: {p}", "source": name, **metadata} for i, p in enumerate(paragraphs[1:], 1)]


def chunk_folder(folder, **metadata):
    return [c for path in sorted(glob.glob(os.path.join(folder, "*.md"))) for c in chunk_file(path, **metadata)]


# ---- 2 and 3. embed and store ------------------------------------------------------------------
class Index:
    """A vector database (Chroma, in memory) holding every passage, its embedding and its labels."""

    def __init__(self, embed_fn=embed):
        self.embed = embed_fn
        self.db = chromadb.Client().create_collection(f"handbook-{time.time_ns()}", metadata={"hnsw:space": "cosine"})

    def add(self, chunks):
        self.db.add(ids=[c["id"] for c in chunks], documents=[c["text"] for c in chunks], embeddings=self.embed([c["text"] for c in chunks]),
                    metadatas=[{k: v for k, v in c.items() if k not in ("id", "text")} for c in chunks])

    def replace_document(self, source, chunks):
        """A document changed: remove every passage that came from the old version, then add the new ones."""
        self.db.delete(where={"source": source})
        self.add(chunks)

    def remove_document(self, source):
        self.db.delete(where={"source": source})

    def count(self):
        return self.db.count()

    # ---- 4. search ----
    def search(self, question, k=3, where=None):
        """The k passages closest in meaning to the question. where filters on labels, e.g. {"status": "current"}."""
        r = self.db.query(query_embeddings=self.embed([question]), n_results=k, where=where)
        return [{"id": i, "text": t, "score": round(1 - d, 3), **m} for i, t, d, m in zip(r["ids"][0], r["documents"][0], r["distances"][0], r["metadatas"][0])]

    def all(self):
        r = self.db.get()
        return [{"id": i, "text": t, **m} for i, t, m in zip(r["ids"], r["documents"], r["metadatas"])]


# ---- 5. build the prompt -----------------------------------------------------------------------
def build_prompt(question, passages):
    shown = "\n\n".join(f"[{p['source']}] {p['text']}" for p in passages)
    return f"Handbook passages:\n\n{shown}\n\nCustomer question: {question}"


# ---- 6. generate -------------------------------------------------------------------------------
def call_model(system, user, max_tokens=1500):       # room for the model's own reasoning as well as the answer
    body = {"model": MODEL, "max_tokens": max_tokens, "system": system, "messages": [{"role": "user", "content": user}]}
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                                 headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"})
    for attempt in range(5):
        try:
            t = time.time()
            with urllib.request.urlopen(req, timeout=120) as r:
                d = json.loads(r.read())
            return {"text": " ".join(b["text"] for b in d["content"] if b["type"] == "text"), "input_tokens": d["usage"]["input_tokens"], "output_tokens": d["usage"]["output_tokens"], "seconds": time.time() - t}
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 529) or attempt == 4: raise
            time.sleep(3 * (attempt + 1))


def answer(question, index, k=3, where=None):
    passages = index.search(question, k, where)
    reply = call_model(INSTRUCTIONS, build_prompt(question, passages))
    return {**reply, "passages": passages}


def build_handbook_index():
    index = Index()
    index.add(chunk_folder("handbook", status="current", audience="public", version="2026", effective_from="2026-01-01"))
    return index


if __name__ == "__main__":
    index = build_handbook_index()
    out = answer("How long do I have to send shoes back?", index)
    for p in out["passages"]: print(p["score"], p["id"], p["text"][:80])
    print("\n" + out["text"])
