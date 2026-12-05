"""Run the whole pipeline on the care binder and save exactly what happened.

    pip install numpy sentence-transformers httpx
    python run_demo.py                      # retrieval only: no API key needed

    export MODEL_NAME=<a model you have access to>
    export ANTHROPIC_API_KEY=...            # or OPENAI_API_KEY
    python run_demo.py                      # also asks the model, with and without retrieval

Writes demo_output.json.
"""
import datetime, json, os
from pathlib import Path

import rag

QUESTIONS = [
    "How often do I water my cactus?",
    "My plant hasn't gotten any bigger in months.",
    "There are little cobwebs under the leaves.",
    "Can I bring a plant back if I change my mind?",
    "What is the capital of France?",          # not in the binder
]

if __name__ == "__main__":
    index = rag.build_index(rag.SentenceEmbedder())
    have_model = bool(os.environ.get("MODEL_NAME"))
    out = {"date": datetime.date.today().isoformat(), "embedding_model": "all-MiniLM-L6-v2",
           "chunks": len(index.chunks), "numbers_per_embedding": int(index.vectors.shape[1]),
           "model": os.environ.get("MODEL_NAME"), "questions": []}
    for q in QUESTIONS:
        hits = index.search(q, 3)
        row = {"question": q, "retrieved": [{"score": round(s, 3), "source": c.source, "text": c.text} for s, c in hits]}
        if have_model:
            row["without_retrieval"] = rag.ask_model(q + " Answer in one sentence.")
            row["with_retrieval"] = rag.answer(q, index, rag.ask_model)["answer"]
        out["questions"].append(row)
        print(f"\n{q}")
        for s, c in hits:
            print(f"   {s:.2f}  [{c.source}] {c.text[:80]}")
        if have_model:
            print(f"   without retrieval: {row['without_retrieval']}\n   with retrieval:    {row['with_retrieval']}")
    Path(__file__).with_name("demo_output.json").write_text(json.dumps(out, indent=2))
