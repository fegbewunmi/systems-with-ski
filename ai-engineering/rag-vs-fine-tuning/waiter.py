"""Four waiters, one test.

    python waiter.py train        # LoRA fine-tune (about 30 to 40 minutes on a laptop CPU)
    python waiter.py evaluate     # run the four systems on the held-out test, write results.json

    1. base model + prompt          house rules in the prompt, no menu
    2. base model + RAG             house rules in the prompt, today's cards retrieved
    3. fine-tuned model             short prompt, no rules, no menu
    4. fine-tuned model + RAG       short prompt, today's cards retrieved
"""
import json
import os
import sys
import time

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

import restaurant as R

LLM = os.environ.get("LLM_MODEL", "meta-llama/Llama-3.2-1B-Instruct")
EMB = os.environ.get("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
# bfloat16 halves the memory (about 3.7 GB while training). Set DTYPE=float32 if you have 8 GB or more to spare.
DTYPE = getattr(torch, os.environ.get("DTYPE", "bfloat16"))
ADAPTER = "adapter"
SHORT = "You are a waiter at Luma."
torch.manual_seed(0)


def chat(tok, system, question, reply=None):
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": question}]
    text = tok.apply_chat_template(msgs, add_generation_prompt=True, tokenize=False)
    return text, (reply + tok.eos_token if reply is not None else None)


def training_prompt(example):
    return SHORT + (f"\nMenu: {example['menu']}" if example["menu"] else "")


def encode(tok, example):
    prompt, target = chat(tok, training_prompt(example), example["question"], example["reply"])
    p = tok(prompt, add_special_tokens=False)["input_ids"]
    t = tok(target, add_special_tokens=False)["input_ids"]
    ids = torch.tensor([p + t])
    labels = torch.tensor([[-100] * len(p) + t])     # learn only from the reply, not the prompt
    return ids, labels


def heldout_examples():
    """Replies in house style about today's menu. Never trained on."""
    card = R.menu_text(R.TODAY)
    return [{"menu": card, "question": q, "reply": None, "fact": fact} for q, fact in R.test_questions()]


def heldout_loss(model, tok):
    """Loss on house-style replies for menus the model was not trained on."""
    import random
    rng = random.Random(99)
    losses = []
    model.eval()
    with torch.no_grad():
        for _ in range(4):
            m = R.make_menu(rng)
            for variants, _f, sentence in R.qa_pairs(m)[:3]:
                ids, labels = encode(tok, {"menu": R.menu_text(m), "question": variants[2], "reply": R.house_reply(sentence)})
                losses.append(model(input_ids=ids, labels=labels).loss.item())
    return sum(losses) / len(losses)


def train():
    from peft import LoraConfig, get_peft_model
    tok = AutoTokenizer.from_pretrained(LLM)
    model = AutoModelForCausalLM.from_pretrained(LLM, dtype=DTYPE)
    total = sum(p.numel() for p in model.parameters())
    before = heldout_loss(model, tok)
    model = get_peft_model(model, LoraConfig(r=8, lora_alpha=16, lora_dropout=0.05,
                                             target_modules=["q_proj", "v_proj"], task_type="CAUSAL_LM"))
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"parameters: {total:,} in the model, {trainable:,} trained ({trainable / total:.3%})", flush=True)

    examples = R.training_examples() + R.memorised_examples()
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=2e-4)
    log, step, started = [], 0, time.time()
    for epoch in range(2):
        import random
        random.Random(epoch).shuffle(examples)
        model.train()
        running = []
        for i, ex in enumerate(examples):
            ids, labels = encode(tok, ex)
            loss = model(input_ids=ids, labels=labels).loss
            (loss / 4).backward()
            running.append(loss.item())
            if (i + 1) % 4 == 0:
                opt.step(); opt.zero_grad(); step += 1
            if (i + 1) % 17 == 0:
                log.append({"epoch": epoch + 1, "example": i + 1, "train_loss": round(sum(running) / len(running), 4)})
                print(log[-1], f"{time.time() - started:.0f}s", flush=True)
                running = []
        opt.step(); opt.zero_grad()
    after = heldout_loss(model, tok)
    model.save_pretrained(ADAPTER)
    info = {"model_parameters": total, "trained_parameters": trainable, "training_examples": len(examples),
            "epochs": 2, "minutes": round((time.time() - started) / 60, 1), "train_loss": log,
            "heldout_loss_before": round(before, 4), "heldout_loss_after": round(after, 4)}
    json.dump(info, open("training.json", "w"), indent=1)
    print(json.dumps({k: v for k, v in info.items() if k != "train_loss"}))


def evaluate():
    from peft import PeftModel
    from sentence_transformers import SentenceTransformer
    tok = AutoTokenizer.from_pretrained(LLM)
    base = AutoModelForCausalLM.from_pretrained(LLM, dtype=DTYPE)
    embedder = SentenceTransformer(EMB)
    card_vecs = embedder.encode(R.CARDS, normalize_embeddings=True)

    def retrieve(question, k=2):
        qv = embedder.encode([question], normalize_embeddings=True)[0]
        return [R.CARDS[i] for i in (card_vecs @ qv).argsort()[::-1][:k]]

    def generate(model, system, question):
        prompt, _ = chat(tok, system, question)
        ids = tok(prompt, return_tensors="pt", add_special_tokens=False)
        with torch.no_grad():
            out = model.generate(**ids, max_new_tokens=60, do_sample=False, pad_token_id=tok.eos_token_id)
        return tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip(), ids["input_ids"].shape[1]

    def run(name, model, system_for):
        rows = []
        for q, fact in R.test_questions():
            reply, prompt_tokens = generate(model, system_for(q), q)
            rows.append({"question": q, "reply": reply, "fact_correct": R.has_fact(reply, fact),
                         "standard": R.follows_standard(reply), "stale": R.is_stale(reply), "prompt_tokens": prompt_tokens})
            print(f"[{name}] fact={rows[-1]['fact_correct']!s:5s} standard={rows[-1]['standard']['all']!s:5s} stale={rows[-1]['stale']!s:5s} {reply[:110]!r}", flush=True)
        n = len(rows)
        return {"rows": rows, "facts_correct": sum(r["fact_correct"] for r in rows),
                "follows_standard": sum(r["standard"]["all"] for r in rows),
                "served_last_months_menu": sum(r["stale"] for r in rows), "questions": n,
                "avg_prompt_tokens": round(sum(r["prompt_tokens"] for r in rows) / n)}

    rag = lambda rules: (lambda q: rules + "\nMenu: " + " ".join(retrieve(q)))
    results = {"model": LLM}
    base.eval()
    results["base_prompt"] = run("base+prompt", base, lambda q: R.HOUSE_RULES)
    results["base_rag"] = run("base+RAG", base, rag(R.HOUSE_RULES))
    tuned = PeftModel.from_pretrained(base, ADAPTER)
    tuned.eval()
    results["finetuned"] = run("fine-tuned", tuned, lambda q: SHORT)
    results["finetuned_rag"] = run("fine-tuned+RAG", tuned, rag(SHORT))
    if os.path.exists("training.json"):
        results["training"] = json.load(open("training.json"))
    json.dump(results, open("results.json", "w"), indent=1)
    print(f"\n{'system':18s} {'facts':>6s} {'standard':>9s} {'stale':>6s} {'prompt tokens':>14s}")
    for k in ("base_prompt", "base_rag", "finetuned", "finetuned_rag"):
        r = results[k]
        print(f"{k:18s} {r['facts_correct']:3d}/{r['questions']} {r['follows_standard']:6d}/{r['questions']} {r['served_last_months_menu']:3d}/{r['questions']} {r['avg_prompt_tokens']:14d}")


if __name__ == "__main__":
    {"train": train, "evaluate": evaluate}[sys.argv[1]]()
