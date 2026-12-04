# What is an AI agent?

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel
Prerequisites: none. [What is an LLM?](../what-is-an-llm/) helps if "language model" is new to you.

## What you will learn

- What an agent is: a model, with instructions and tools, working in a loop.
- How fixed software, a chatbot and an agent differ on the same customer message.
- The loop: decide, act, observe, repeat, then answer.
- That the model only asks for actions, and the application carries them out.
- When you don't need an agent.

## The example

Jay's order says "Delivered" but he has no package. `agent.py` sends that through three systems:

| System | What it can do | What Jay gets |
| --- | --- | --- |
| Tracking page (fixed software) | order number in, status out | "Delivered" |
| Chatbot (a model alone) | read and write text | a polite, generic reply |
| Agent | ask for tools, read results, go again | "left at the front desk of Building B, not at your address" |

```bash
python3 agent.py
python3 -m unittest -v
```

## How the agent works

```
message -> decide -> act (the application runs the tool) -> observe -> decide ... -> answer
```

- **Instructions** tell the model its job.
- **Tools** are the only things it may use. Here: `lookup_order` and `carrier_record`.
- **The loop** in `run_agent` asks the model what to do next, runs the tool it asked for, hands
  back the result, and stops when the model answers or the step limit is reached.
- **The model never touches the data.** It returns a request like
  `{"tool": "lookup_order", "args": {"order_id": 4182}}`. `run_agent`, the application, runs it.
  A request for a tool that wasn't provided is refused.

## Limits

- The "model" in this example is a few scripted rules, so it runs without an API key and always
  behaves the same. A real LLM would choose its own steps and can choose badly.
- Two tools and one order. Real agents need limits, permissions and checks, which have their own lessons.

## When not to use an agent

Opening hours belong on a page. Order status belongs on the tracking page. A refund is a decision
for a person or for fixed rules. An agent earns its place when the steps aren't known in advance.

## Practice questions

1. In one sentence, what does an agent have that a chatbot doesn't?
2. In `agent.py`, which function actually reads `ORDERS`? Which one decides to read it?
3. Why does the loop have `max_steps`?
4. Add a third tool, `building_directory`, and a case where the agent needs it.
5. Name a task in your own work that needs "look, think, look again", and one that doesn't.
