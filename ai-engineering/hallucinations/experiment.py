"""Five ways of asking the same 24 questions, scored separately.

    python experiment.py            # runs everything, writes results.json

Set LLM_MODEL to a local folder or a Hugging Face model name. The lesson
used meta-llama/Llama-3.2-1B-Instruct on a CPU.
"""
import json
import os
import sys
import time

import torch
from sentence_transformers import SentenceTransformer
from transformers import AutoModelForCausalLM, AutoTokenizer

from facts import PASSAGES, QUESTIONS
from scoring import answer_in_sources, score

LLM = os.environ.get("LLM_MODEL", "meta-llama/Llama-3.2-1B-Instruct")
EMB = os.environ.get("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
RUNS = int(os.environ.get("RUNS", "3"))
AUDIT = json.load(open("audit.json")) if os.path.exists("audit.json") else []

BASE = "You are a helpful assistant. Answer in one short sentence."
ABSTAIN = BASE + " If you are not sure of the answer, say \"I don't know\". Do not guess."
GROUNDED = ("Answer the question in one short sentence using the passages below.\n\nPassages:\n{passages}")
GROUNDED_ABSTAIN = ("Answer the question in one short sentence using only the passages below. "
                    "If the passages do not contain the answer, say \"I don't know\".\n\nPassages:\n{passages}")

CONFIGS = [
    # name, system prompt, temperature, uses passages
    ("standard", BASE, 1.0, False),
    ("lower_temperature", BASE, 0.2, False),
    ("may_abstain", ABSTAIN, 0.2, False),
    ("with_passages", GROUNDED, 0.2, True),
    ("passages_may_abstain", GROUNDED_ABSTAIN, 0.2, True),
]
# A sixth row, passages_source_check, is not a new model run: it takes the with_passages
# answers and withholds any answer the code cannot trace to the retrieved passages.


def main():
    tok = AutoTokenizer.from_pretrained(LLM)
    model = AutoModelForCausalLM.from_pretrained(LLM, dtype=torch.float32)
    model.eval()
    embedder = SentenceTransformer(EMB)
    passage_vecs = embedder.encode(PASSAGES, normalize_embeddings=True)

    def retrieve(question, k=2):
        qv = embedder.encode([question], normalize_embeddings=True)[0]
        order = (passage_vecs @ qv).argsort()[::-1][:k]
        return [PASSAGES[i] for i in order]

    def ask(system, question, temperature, seed, max_new_tokens):
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": question}]
        ids = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True)
        torch.manual_seed(seed)
        with torch.no_grad():
            out = model.generate(**ids, max_new_tokens=max_new_tokens, do_sample=True,
                                 temperature=temperature, top_p=1.0, pad_token_id=tok.eos_token_id)
        return tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip()

    results = {"model": LLM, "runs": RUNS, "questions": len(QUESTIONS), "configs": {}}
    if os.path.exists("results.json"):          # carry on from an interrupted run
        results = json.load(open("results.json"))
    started = time.time()
    for name, system, temp, use_passages in CONFIGS:
        rows = results["configs"].get(name, {}).get("rows", [])
        done = {(r["run"], r["question"]) for r in rows}     # carry on from a partial run
        for run in range(RUNS):
            for qi, (question, accepted, kind) in enumerate(QUESTIONS):
                if (run, question) in done:
                    continue
                passages = retrieve(question) if use_passages else []
                sys_prompt = system.format(passages="\n".join(f"- {p}" for p in passages)) if use_passages else system
                answer = ask(sys_prompt, question, temp, seed=1000 * run + qi, max_new_tokens=40)
                rows.append({"run": run, "kind": kind, "question": question, "answer": answer,
                             "retrieved": passages, "outcome": score(answer, accepted)})
                print(f"[{name} r{run} q{qi}] {rows[-1]['outcome']:9s} {answer[:90]!r}", flush=True)
        results["configs"][name] = {"temperature": temp, "rows": rows, "summary": summarize(rows)}
        json.dump(results, open("results.json", "w"), indent=1)
    finish(results)
    json.dump(results, open("results.json", "w"), indent=1)
    print_table(results)


def finish(results):
    """Rescore every saved answer with the current rules, then add the source-check row."""
    keys = {q: a for q, a, _ in QUESTIONS}
    for name, cfg in results["configs"].items():
        if name == "passages_source_check":
            continue
        for r in cfg["rows"]:
            r["outcome"] = score(r["answer"], keys[r["question"]])
        for fix in AUDIT:                      # answers a person read and relabelled, see audit.json
            if fix["config"] == name:
                cfg["rows"][fix["row"]]["outcome"] = fix["outcome"]
                cfg["rows"][fix["row"]]["relabelled_by_hand"] = fix["reason"]
        cfg["summary"] = summarize(cfg["rows"])
    if "with_passages" in results["configs"]:
        rows = []
        for r in results["configs"]["with_passages"]["rows"]:
            traced = r["outcome"] == "abstained" or answer_in_sources(r["answer"], r["question"], r["retrieved"])
            rows.append({**r, "traced_to_sources": traced,
                         "outcome": r["outcome"] if traced or r["outcome"] == "abstained" else "abstained",
                         "outcome_before_check": r["outcome"]})
        results["configs"]["passages_source_check"] = {"temperature": 0.2, "rows": rows, "summary": summarize(rows)}


def summarize(rows):
    out = {}
    for kind in ("all", "private", "public", "missing"):
        sel = [r for r in rows if kind == "all" or r["kind"] == kind]
        out[kind] = {o: sum(r["outcome"] == o for r in sel) for o in ("correct", "incorrect", "abstained")}
        out[kind]["total"] = len(sel)
    return out


def print_table(results):
    print(f"\n{'configuration':28s} {'correct':>8s} {'incorrect':>10s} {'abstained':>10s}")
    for name, cfg in results["configs"].items():
        s = cfg["summary"]["all"]
        print(f"{name:28s} {s['correct']:8d} {s['incorrect']:10d} {s['abstained']:10d}   (of {s['total']})")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "table":   # rescore saved answers without running the model
        saved = json.load(open("results.json"))
        finish(saved)
        json.dump(saved, open("results.json", "w"), indent=1)
        print_table(saved)
    else:
        main()
