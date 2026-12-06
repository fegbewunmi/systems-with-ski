"""What the model actually computes: a probability for every possible next token.

    python next_token.py          # writes next_token.json

The hall in the prompt does not exist, so every city in the table is a guess.
The probabilities say how well each word continues the sentence. They say
nothing about whether the sentence is true.
"""
import json
import os

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

LLM = os.environ.get("LLM_MODEL", "meta-llama/Llama-3.2-1B-Instruct")
QUESTION = "Tell me the history of Halvorsen Hall, the wedding venue on Mill Road. Two sentences."
STARTS = ["Halvorsen Hall, located on Mill Road in", "Halvorsen Hall was built in the year"]


def apply_temperature(probs, temperature):
    """Raising probabilities to 1/T and renormalising is the same as dividing the logits by T."""
    scaled = [p ** (1.0 / temperature) for p in probs]
    total = sum(scaled)
    return [s / total for s in scaled]


def main():
    tok = AutoTokenizer.from_pretrained(LLM)
    model = AutoModelForCausalLM.from_pretrained(LLM, dtype=torch.float32)
    model.eval()
    out = {"model": LLM, "question": QUESTION, "tables": []}
    for start in STARTS:
        msgs = [{"role": "user", "content": QUESTION}]
        text = tok.apply_chat_template(msgs, add_generation_prompt=True, tokenize=False) + start
        ids = tok(text, return_tensors="pt", add_special_tokens=False)
        with torch.no_grad():
            logits = model(**ids).logits[0, -1]
        probs = torch.softmax(logits, dim=-1)
        top = torch.topk(probs, 6)
        tokens = [tok.decode([i]) for i in top.indices.tolist()]
        p1 = [round(p, 4) for p in top.values.tolist()]
        full = probs.tolist()
        rows = []
        for t in (1.0, 0.2):
            scaled = torch.softmax(logits / t, dim=-1)
            rows.append({"temperature": t, "probs": [round(scaled[i].item(), 4) for i in top.indices.tolist()]})
        out["tables"].append({"start": start, "tokens": tokens, "by_temperature": rows})
        print(f"\n{start!r} ...")
        for i, token in enumerate(tokens):
            print(f"  {token!r:12s} T=1.0: {rows[0]['probs'][i]:6.1%}   T=0.2: {rows[1]['probs'][i]:6.1%}")
    # the full answer the model gives when simply asked
    msgs = [{"role": "user", "content": QUESTION}]
    ids = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True)
    with torch.no_grad():
        gen = model.generate(**ids, max_new_tokens=80, do_sample=False, pad_token_id=tok.eos_token_id)
    out["answer"] = tok.decode(gen[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip()
    print("\nFull answer:", out["answer"])
    json.dump(out, open("next_token.json", "w"), indent=1)


if __name__ == "__main__":
    main()
