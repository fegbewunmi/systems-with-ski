"""Ask a real LLM the same question with and without the store's policy, and save exactly what it says.

    pip install httpx
    export MODEL_NAME=<a model you have access to>
    export ANTHROPIC_API_KEY=...        # or: export OPENAI_API_KEY=...  (optionally OPENAI_BASE_URL)
    python real_demo.py                 # writes real_demo_output.json

Responses vary from run to run and from model to model, so each question is asked three times.
A model may also say it does not know the policy. That is a fine result; nothing here forces a wrong answer."""
import datetime, json, os
from pathlib import Path
import httpx

QUESTION = "What is Sole Street's return policy? Answer in one sentence."
POLICY = "Sole Street return policy: unworn items can be returned within 14 days. Customers pay return shipping."
MODEL = os.environ["MODEL_NAME"]


def ask(prompt: str) -> str:
    if os.environ.get("ANTHROPIC_API_KEY"):
        r = httpx.post("https://api.anthropic.com/v1/messages", timeout=60,
                       headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"},
                       json={"model": MODEL, "max_tokens": 200, "messages": [{"role": "user", "content": prompt}]})
        r.raise_for_status()
        # the reply is a list of blocks, and the first one is not always text, so join the text blocks
        return "".join(b["text"] for b in r.json()["content"] if b.get("type") == "text").strip()
    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
    r = httpx.post(base + "/chat/completions", timeout=60, headers={"authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
                   json={"model": MODEL, "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()


if __name__ == "__main__":
    out = {"model": MODEL, "date": datetime.date.today().isoformat(), "question": QUESTION, "policy": POLICY,
           "without_context": [ask(QUESTION) for _ in range(3)],
           "with_context": [ask(POLICY + "\n\n" + QUESTION) for _ in range(3)]}
    Path(__file__).with_name("real_demo_output.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))
