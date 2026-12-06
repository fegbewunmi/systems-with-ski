"""The same "make it lively" request, given to a small open model five times.

    python small_model.py         # needs the local model and ANTHROPIC_API_KEY for the judge

Each line the small model writes is then checked against the notes by the judge.
"""
import json
import os

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from grounded import LIVELY, NUMBERED, SENTENCE_PROMPT, ask

LLM = os.environ.get("LLM_MODEL", "meta-llama/Llama-3.2-1B-Instruct")


def main():
    tok = AutoTokenizer.from_pretrained(LLM)
    model = AutoModelForCausalLM.from_pretrained(LLM, dtype=torch.float32)
    model.eval()
    runs = []
    for seed in range(5):
        ids = tok.apply_chat_template([{"role": "user", "content": LIVELY}], add_generation_prompt=True,
                                      return_tensors="pt", return_dict=True)
        torch.manual_seed(seed)
        with torch.no_grad():
            out = model.generate(**ids, max_new_tokens=260, do_sample=True, temperature=0.7,
                                 pad_token_id=tok.eos_token_id)
        text = tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip()
        lines = [l.strip(" -*•0123456789.") for l in text.split("\n") if len(l.strip()) > 25]
        rows = []
        for line in lines:
            verdict = ask(SENTENCE_PROMPT.format(notes=NUMBERED, sentence=line))
            rows.append({"line": line, "verdict": verdict, "supported": verdict.upper().startswith("SUPPORTED")})
            print(f"[seed {seed}] {'ok ' if rows[-1]['supported'] else 'BAD'} {line[:120]}\n         {verdict[:140]}", flush=True)
        runs.append({"seed": seed, "text": text, "lines": rows})
    total = sum(len(r["lines"]) for r in runs)
    bad = sum(not l["supported"] for r in runs for l in r["lines"])
    out = {"model": LLM, "runs": runs, "lines": total, "unsupported": bad}
    print({"lines": total, "unsupported": bad})
    json.dump(out, open("small_model.json", "w"), indent=1)


if __name__ == "__main__":
    main()
