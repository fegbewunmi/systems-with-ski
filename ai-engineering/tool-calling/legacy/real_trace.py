"""Run the same three questions against a real model and save every message exchanged.

    pip install httpx
    export MODEL_NAME=claude-haiku-5-5
    export ANTHROPIC_API_KEY=...
    python real_trace.py              # writes real_trace_output.json

A real model chooses for itself, so its tool calls and wording may differ from the scripted example."""
import datetime, json, os
from pathlib import Path
import httpx
from tools import TOOLS, run_tool_call

MODEL = os.environ["MODEL_NAME"]
SYSTEM = "You are the support assistant for Sole Street, a sneaker store. Use the tools to check facts. Do not guess."
QUESTIONS = ["How many pairs of the purple sneakers do we have left?", "Where is my order 9999?", "Give me a $10,000 refund."]


def call_model(messages: list) -> dict:
    r = httpx.post("https://api.anthropic.com/v1/messages", timeout=60,
                   headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"},
                   json={"model": MODEL, "max_tokens": 500, "system": SYSTEM, "tools": TOOLS, "messages": messages})
    r.raise_for_status()
    return r.json()


def run(question: str) -> dict:
    messages, steps = [{"role": "user", "content": question}], []
    for _ in range(4):
        reply = call_model(messages)
        calls = [b for b in reply["content"] if b.get("type") == "tool_use"]
        text = "".join(b["text"] for b in reply["content"] if b.get("type") == "text").strip()
        if not calls:
            return {"question": question, "steps": steps, "answer": text}
        messages.append({"role": "assistant", "content": reply["content"]})
        results = []
        for c in calls:
            result = run_tool_call(c["name"], c["input"])                 # the application runs it, not the model
            steps.append({"tool_call": {"name": c["name"], "arguments": c["input"]}, "tool_result": result})
            results.append({"type": "tool_result", "tool_use_id": c["id"], "content": json.dumps(result)})
        messages.append({"role": "user", "content": results})
    return {"question": question, "steps": steps, "answer": "(stopped after 4 rounds)"}


if __name__ == "__main__":
    out = {"model": MODEL, "date": datetime.date.today().isoformat(), "system": SYSTEM, "runs": [run(q) for q in QUESTIONS]}
    Path(__file__).with_name("real_trace_output.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))
