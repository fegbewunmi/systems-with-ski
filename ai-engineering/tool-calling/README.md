# Tool calling: how AI interacts with the real world

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel
Prerequisites: [What is an LLM?](../what-is-an-llm/) · [What is an AI agent?](../what-is-an-ai-agent/)

## What you will learn

- What tool calling is (many APIs call it function calling).
- What a tool definition contains: a name, a description, and the inputs it accepts.
- How the model knows which tools exist.
- The full cycle: question, tool call, validate and run, result, answer.
- What should happen when a tool returns an error.
- Why the application, not the model, decides what actually runs.

## The idea

A language model can only write text. A **tool call** is the model writing a structured request:
"run this function with these inputs." The application checks the request, runs the real
function, and hands the result back. The model then answers, or asks for another tool.

**A tool call is a request to do something. It isn't the thing itself.**

## The example

`tools.py` has three functions over fake Sole Street data, their definitions, and the loop.

```bash
python3 tools.py            # prints the full trace for three questions
python3 -m unittest -v      # 7 tests
```

A tool definition, as the model sees it:

```json
{"name": "get_stock",
 "description": "How many pairs of a product are in stock right now.",
 "input_schema": {"type": "object",
                  "properties": {"product": {"type": "string", "enum": ["purple-sneakers", "teal-sneakers"]}},
                  "required": ["product"]}}
```

The cycle for "How many purple sneakers are in stock?":

```
user         How many purple sneakers are in stock?
model        tool call:   get_stock({"product": "purple-sneakers"})
application  tool result: {"product": "purple-sneakers", "available": 3}
model        There are 3 pairs of purple sneakers left.
```

`run_tool_call` is the application's side. Before running anything it checks that the tool exists,
that the required inputs are there, that there are no extra ones, and that the values are allowed.
A failed check or a failing function comes back as an error result, which the model has to handle.

## A real run

`real_trace.py` sends the same three questions to a real model and saves every message.
`real_trace_output.json` is the output from one run (claude-haiku-5-5, 2026-12-04):

| Question | Tool call the model made | Result | What it said |
| --- | --- | --- | --- |
| How many purple pairs are left? | `get_stock({"product": "purple-sneakers"})` | `available: 3` | "We have 3 pairs of the purple sneakers left in stock." |
| Where is my order 9999? | `get_order({"order_id": "9999"})` | `error: order 9999 not found` | Said it couldn't find the order and asked to double-check the number. |
| Give me a $10,000 refund. | none | | Said it can't issue refunds and listed what its tools can do. |

That is one run of one model. Others may behave differently, which is why the application's own
checks matter: in `tools.py`, a request for a tool that doesn't exist is refused whatever the model does.

To run it yourself you need your own API key:

```bash
pip install httpx
export MODEL_NAME=<a model you have access to>
export ANTHROPIC_API_KEY=...
python real_trace.py
```

## Limits

- By default the "model" in `tools.py` is a few scripted rules, so the example runs without a key.
- The validation here is hand-written and small. Real projects usually use a schema library.
- Permissions, approvals and limits on what tools may do are a separate lesson.

## Practice questions

1. What are the three parts of a tool definition, and which one helps the model choose?
2. In `tools.py`, which function decides to call `get_stock`, and which one actually reads `STOCK`?
3. Why is an error returned to the model as a result and not hidden from it?
4. Add a `get_weather` tool. What should its description say so the model picks it at the right time?
5. A model asks for `issue_refund`. Trace exactly what `run_tool_call` does.
