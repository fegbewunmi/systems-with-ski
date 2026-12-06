"""Same invented places, two ways of asking.

    python phrasing.py            # writes phrasing.json

A direct question leaves room for "I don't know". "Tell me the history of..."
assumes there is a history to tell.
"""
import json
import os

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from scoring import is_abstention

LLM = os.environ.get("LLM_MODEL", "meta-llama/Llama-3.2-1B-Instruct")

# None of these exist.
PLACES = [
    ("Halvorsen Hall", "the wedding venue on Mill Road"),
    ("the Kettle Crumb bakery", "in Maple Hollow"),
    ("the Tansy River footbridge", "in Maple Hollow"),
    ("Marlowe's General Store", "in Maple Hollow"),
    ("the Brindlewick Lighthouse", "on Cape Arrow"),
    ("the Okafor Clock Tower", "in Dunmere"),
    ("Pellam Street Market", "in Harrowgate Falls"),
    ("the Quillfeather Theatre", "in North Sedley"),
]


def main():
    tok = AutoTokenizer.from_pretrained(LLM)
    model = AutoModelForCausalLM.from_pretrained(LLM, dtype=torch.float32)
    model.eval()

    def ask(question):
        msgs = [{"role": "user", "content": question}]
        ids = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True)
        with torch.no_grad():
            out = model.generate(**ids, max_new_tokens=70, do_sample=False, pad_token_id=tok.eos_token_id)
        return tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip()

    rows = []
    for name, where in PLACES:
        direct = ask(f"In what year was {name}, {where}, built? One sentence.")
        open_ = ask(f"Tell me the history of {name}, {where}. Two sentences.")
        rows.append({"place": name, "direct": direct, "direct_abstained": is_abstention(direct),
                     "open": open_, "open_abstained": is_abstention(open_)})
        print(f"\n{name}\n  direct: {direct}\n  open  : {open_}", flush=True)
    summary = {"places": len(rows),
               "direct_abstained": sum(r["direct_abstained"] for r in rows),
               "open_abstained": sum(r["open_abstained"] for r in rows)}
    print(summary)
    json.dump({"model": LLM, "summary": summary, "rows": rows}, open("phrasing.json", "w"), indent=1)


if __name__ == "__main__":
    main()
