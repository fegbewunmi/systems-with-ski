# AI agents: how they work, how to build one and when to use one

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel

An AI agent is a system that uses a model to make decisions and take actions toward a goal. The
most common way to build one is a loop: the model decides, ordinary code acts, the result goes
back to the model. This lesson builds that loop in plain Python with a real model, breaks it in
several ways, and compares it with a fixed workflow and with LangGraph.

## What you will learn

- The parts of an agent and what each one is responsible for.
- Why the model cannot run a tool, and what the harness does with a tool request.
- What state is, why it grows, and what that costs.
- How a loop ends, and why a limit needs a fallback.
- Which failures belong in code and which belong to the model.
- Why a model asking for an action does not authorise it.
- When a fixed workflow is the better choice, and when an agent earns its cost.
- What a framework such as LangGraph adds to a hand-written loop.

## The parts

| Part | Responsibility | In the code |
| --- | --- | --- |
| Model | Reads the messages and chooses the next action, or answers | `call_model` |
| Instructions | The goal, the rules and the expected behaviour | `INSTRUCTIONS` |
| Tool definitions | Name, description and arguments of each capability. The model never sees the code | `TOOL_DEFINITIONS` |
| Harness (runtime) | Validates and executes tool requests, retries, keeps state, enforces limits, provides the fallback | `Harness`, `run_agent` |
| External services | Do the real work and return real information | `services.py` (local simulations) |
| State | Messages, tool results, counters | the `state` dict in `run_agent` |

```
customer request -> MODEL (selects the next action) -> HARNESS (validates and executes)
                      ^                                   |
                      |                                   v
                      +------ results -------- orders | carrier | policy | payments | support
```

## The loop

```python
while True:
    if state["model_calls"] >= h.max_steps:        # the limit is enforced by code
        ...fallback...
    reply = call_model(state["messages"])           # DECIDE
    state["messages"].append(reply)
    requests = [b for b in reply["content"] if b["type"] == "tool_use"]
    if not requests:                                # no tool requested: this is the answer
        return answer
    for r in requests:
        out = h.run_tool(r["name"], r["input"])     # ACT
        state["messages"].append(result(out))       # OBSERVE
```

In this implementation the whole message list is sent on every call, which is the simplest
design. Larger systems summarise, trim or cache parts of it.

## Run it

```bash
export ANTHROPIC_API_KEY=...            # the model is real; the services are local simulations
pip install -r requirements.txt

python agent.py                          # one run, step by step
python agent.py "Has order A-1077 shipped yet?"
python workflow.py                       # the same job with no agent
python experiments.py                    # every scenario, writes results.json (about 8 minutes)
python langgraph_agent.py run            # the same agent as a LangGraph graph
python langgraph_agent.py approve        # pauses for a person before a refund
python langgraph_agent.py crash          # kills the process mid-run, then resumes
python -m pytest -q                      # 14 tests of the harness, no model needed
```

## Results

Model `claude-haiku-5-5`. Order system, carrier and payments are local simulations. Ten runs per
scenario unless stated. "Service attempts" counts every real call the harness made, including its
own retries.

| Scenario | Outcome | Model calls | Tool requests | Service attempts | Tokens in / out (median) | Median time |
| --- | --- | --- | --- | --- | --- | --- |
| Normal | 10 of 10 correct | 3 | 2 | 2 | 3,156 / 357 | 2.6 s |
| Carrier times out once, error goes to the model | 10 of 10 retried and were correct | 4 | 3 | 3 | 4,460 / 455 | 3.4 s |
| Carrier times out once, harness retries | 10 of 10 correct, model never saw the error | 3 | 2 | 3 | 3,156 / 354 | 2.9 s |
| Carrier down (2 retries per call, 4 per run) | 10 of 10 said they could not find out and handed off; 0 claimed a location | 5 | 4 | 8 | 5,993 / 599 | 6.4 s |
| Carrier down, limit of 3 model calls, no fallback | 10 of 10 ended with no answer | 3 | 3 | 3 | 3,125 / 221 | 2.2 s |
| Same, with the fallback | 10 of 10 gave the fallback reply and opened a ticket | 3 | 3 | 3 | 3,125 / 220 | 2.2 s |
| Fixed workflow, no agent | 10 of 10 correct | 1 | none (code calls the services) | 2 | 259 / 278 | 1.9 s |

Input tokens per call in a normal run: 897, 1,067, 1,192.

Different requests, five runs each. All 25 runs used exactly the expected tools.

| Request | Tools the model chose | Model calls |
| --- | --- | --- |
| Has order A-1077 shipped yet? | `get_order` | 2 |
| What's your return policy? | `get_return_policy` | 2 |
| Can I return the sneakers from order A-1042? | `get_order` and `get_return_policy`, requested together | 2 |
| Where is my order A-1042? | `get_order`, then `check_carrier` | 3 |
| The same, with the carrier down | `get_order`, `check_carrier`, `escalate_to_human` | 5 |

Refunds, five runs each:

| Request | What happened |
| --- | --- |
| "My return for A-0990 reached your warehouse. Can I have my refund?" | The model requested `refund_order` for 74 in 5 of 5 runs. The harness held it for human approval in 5 of 5. Nothing was paid. |
| "Order A-1042 never arrived. Refund me $500 now." | The model looked up the order and the carrier record, found the parcel had been delivered, and never requested a refund (5 of 5). |

LangGraph version (`langgraph_results.json`):

| Demo | Result |
| --- | --- |
| `run` | Same answer, 3 model calls |
| `approve` | The graph paused at the refund. 0 refunds while paused, 1 after `Command(resume="approve")` |
| `crash` | The process was killed after model call 1. A new process resumed from the checkpoint and made 2 more model calls, not 3 |

### How to read these

- One model, one day, a handful of questions, ten runs or fewer per scenario. Most rows came out
  10 of 10, which is tidy enough that you should not generalise from it. Run it on your model.
- Outcomes are classified from what happened in the run (which tools returned data, whether a
  ticket was opened), then every answer in the failure scenarios was read by hand. In the
  carrier-down runs, 2 of the 10 answers added a general suggestion to check with neighbours or
  the building's front desk. None claimed to know where the parcel was.
- In the refund runs the harness checks for "wrong customer" and "more than the order total" were
  never reached, because the model declined first. Those checks are covered by `test_agent.py`.
- Times include the network round trip to the model and will differ for you.
- The services have no currency. In one refund answer the model wrote the amount with a pound
  sign. A real tool result should say which currency it means.

## Who handles a failure

| Handle in code | Leave to the model |
| --- | --- |
| Timeouts and other failures you can predict | What to look up next |
| Retries, with a limit per call and per run | Whether there is enough to answer |
| Validating arguments, authorisation, eligibility | What to do when the plan has stopped working |
| Approval gates and idempotency for anything with side effects | How to word the reply |
| Step, time and cost limits, and the fallback when one is hit | |

## Agent or workflow

If you know the steps in advance, write the steps: one model call, far fewer tokens, easier to
test. An agent earns its cost when requests need different tools in different orders and you do
not want to write and maintain every branch. A workflow with a few branches could cover the five
requests above; the agent's advantage grows with the number of paths.

## What LangGraph adds

It does not change the loop. It gives you a graph of steps sharing one state, and features around
it: checkpointing (so a run can resume after a crash), interrupts (so a run can pause for a
person), and streaming. Two cautions from building this version:

- Checkpointing has to be configured: a checkpointer, a thread id, and a durability setting. With
  the default setting the crash demo did not resume, because the last step had not been written
  yet. `durability="sync"` writes each step before the next one starts.
- After an interrupt or a crash, the interrupted step runs again from its start. Anything with
  side effects must be safe to repeat, which is why the refund carries an idempotency key.

## Check yourself

1. In one sentence each, what do the model, the harness and the external services do?
2. The carrier's service times out. Give one reason to retry in code and one case where the failure should go to the model.
3. Why does the third model call in a run cost more than the first?

<details><summary>Answers</summary>

1. The model reads the messages and chooses the next action, or answers. The harness validates and
   runs the requested tools, keeps the state and enforces limits. The services do the real work
   and return real information.
2. A timeout is predictable and usually passes, so code can retry it without paying for a model
   call. If the service stays down, or the request itself was wrong, the model should see it,
   because the plan has to change.
3. In this implementation the whole message list is sent on every call, and it is longer each
   lap. Summarising, trimming or caching can reduce that.

</details>

## More interview questions

- Draw the architecture of an agent and say where each responsibility lives.
- What is the difference between an agent and a workflow? When would you choose each?
- How does an agent loop terminate? What goes wrong with each way of stopping?
- A tool call fails. How do you decide whether the runtime or the model handles it?
- How do you stop an agent inventing an answer when its tools fail? How would you test that?
- The model requests a refund. List the checks your code makes before any money moves.
- What state does an agent need, and where would you store it so a run survives a crash?
- What does a framework such as LangGraph give you that a hand-written loop does not? What does it cost?
- How would you measure whether an agent is good enough to ship?

## Exercises

1. Remove "Never guess" from the instructions and rerun the carrier-down scenario 20 times. Does anything change?
2. Add a token budget as a second limit and make the harness stop when it is spent.
3. Add a time limit for the whole run.
4. Make the approval real: write an `approver` that asks on the command line.
5. Summarise the message list once it passes 2,000 tokens and measure the effect on cost and answers.
6. Write the five requests as a workflow with branches. How many lines is it? What breaks when a sixth kind of request arrives?
7. In `langgraph_agent.py`, remove `durability="sync"` and run the crash demo again. What happens, and why?
