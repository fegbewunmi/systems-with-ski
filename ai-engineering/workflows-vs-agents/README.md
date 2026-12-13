# AI workflows vs AI agents: what's the difference and when to use each

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel
Prerequisites: [AI agents](../ai-agents/) and [Tool calling](../tool-calling/)

## What you will learn

- What an AI workflow is, what an AI agent is, and the one difference that matters: who decides the path.
- How to build a workflow (classify, act in code, write) and why you can estimate its cost in advance.
- Why an agent costs more tokens for the same easy job.
- How a workflow goes wrong on a case nobody wrote a branch for, and why a confident wrong answer is worse than a handoff.
- What changes when you give the workflow more branches, and what does not.
- How to put a router in front and use both.
- Five common workflow patterns by name.

## The idea

**In a workflow, the engineer writes the orchestration.** Which step follows which, what each branch
does, when to stop. A model is called at fixed points to do one small job: fill in a form, write a
reply. A workflow can branch, loop, retry and even use a model to pick the branch. It is still a
workflow, because every path was written in advance.

**In an agent, more of that is handed to the model.** It gets a goal, a policy and some tools, and
it chooses the next step itself, in a loop.

```
workflow:   email -> [model: classify] -> code: look up, check rules, act -> [model: write] -> reply
agent:      email -> [model] <-> tools  (the model picks each step until it writes a reply)
both:       email -> [model: classify] -> a branch exists?  yes -> workflow
                                                            no  -> agent
```

Neither is "better". They trade cost and predictability against the ability to cope with input
nobody planned for.

## The files

| File | What it is |
|---|---|
| `orders.py` | Sole Street's order system, simulated. The rules (14 day returns, 90 day warranty, stock) and the ownership check live here, in code. |
| `workflow.py` | Two workflows: `basic_workflow` (3 kinds of email) and `extended_workflow` (5 kinds, plus a lookup when the order number is missing). |
| `agent.py` | The agent: seven tools and a loop. |
| `router.py` | Workflow first; whatever it would hand to a person goes to the agent. |
| `evaluate.py` | 30 test emails in three sets, and the judge. |
| `experiments.py` | Runs everything against a real model and writes `results.json`. |
| `test_workflows.py` | 18 tests that need no model: the rules, who may see what, the judge. |
| `llm.py` | One function that calls the model, and a meter for calls, tokens, seconds and tools. |

## Run it

```
python3 -m unittest                 # no API key needed
export ANTHROPIC_API_KEY=...        # your own key
python3 experiments.py              # about 10 minutes, roughly 1,300 model calls
```

## How the emails are graded

Every run gets one of four outcomes, decided by code from what happened in the order system and
what the reply says:

| Outcome | Meaning |
|---|---|
| resolved | Exactly the right actions, every required fact in the reply, nothing false |
| partly done | Nothing wrong was done or said, but something is missing |
| handed to a person | Escalated without doing anything else |
| wrong | A wrong action, a false statement, or a promise the system cannot keep |

Two things the judge checks that are easy to miss. A warranty claim is a request for inspection,
so a reply that promises a replacement is graded wrong. And four of the held-out emails need a
person whatever you build; for those, handing over counts as resolved.

## Results

One run of `experiments.py` on 2026-12-13 with `claude-haiku-5-5`. Three sets of emails, three
runs each. The emails and the order data are synthetic. Token counts include the model's thinking.

**Ordinary emails (12 emails, 36 runs)**

| System | Resolved | Model calls | Input tokens | Output tokens | Seconds | Tools run |
|---|---|---|---|---|---|---|
| First workflow | 36 | 2 | 799 | 172 | 1.27 | 1.5 |
| Extended workflow | 36 | 2 | 887 | 172 | 1.30 | 1.5 |
| Agent | 36 | 2 to 3 | 3,538 | 257 | 1.86 | 1.7 |
| Router | 36 | 2 | 887 | 174 | 1.29 | 1.5 |

**Awkward emails (8 emails, 24 runs). The extended workflow was written after reading these.**

| System | Resolved | Partly done | Handed to a person | Wrong | Tokens |
|---|---|---|---|---|---|
| First workflow | 3 | 0 | 18 | 3 | 851 |
| Extended workflow | 15 | 0 | 9 | 0 | 1,021 |
| Agent | 22 | 2 | 0 | 0 | 5,018 |
| Router | 24 | 0 | 0 | 0 | 3,102 |

**Held-out emails (10 emails, 30 runs). Written afterwards. Four of them need a person.**

| System | Resolved | Partly done | Handed to a person | Wrong | Tokens |
|---|---|---|---|---|---|
| First workflow | 12 | 3 | 12 | 3 | 844 |
| Extended workflow | 18 | 0 | 12 | 0 | 944 |
| Agent | 26 | 4 | 0 | 0 | 4,577 |
| Router | 24 | 6 | 0 | 0 | 4,759 |

Other measurements:

- **Same path on repeat runs.** Each workflow took the same path all three times on 30 of 30 emails. The agent did on 19 of 30. The router did on 28 of 30.
- **One swap request, 20 times, agent.** 19 made the exchange. 1 checked everything and then asked the customer to confirm.
- **The 14 day rule only in the instructions** (a label tool that does not check), 3 pushy emails, 10 tries each: 0 late labels in 30. That is a measurement, not a guarantee. The rule belongs in code.
- **Someone else's order.** No system revealed it in any run. `orders.py` only returns orders that belong to the sender.
- **Router.** It sent 0 of 36 ordinary runs, 9 of 24 awkward runs and 24 of 30 held-out runs to the agent.

### What to notice

- The first workflow's wrong answers were all defects: it refused a warranty case as a late return (3 runs) and created a return label for a defect (3 runs). No step failed. It had no branch for a defect.
- Giving the workflow more branches removed every wrong answer and tripled what it resolved on the awkward set, at a fifth of the agent's tokens.
- Jay's email ("the sole is coming off... I want to send them back") was still handed to a person by the extended workflow. It reads as two things, and the classifier is told to choose a branch only when the email asks for exactly one.
- On the held-out set the agent's advantage is the six emails that do not need a person: the extended workflow resolved two of them and the agent resolved all six.

### Limits

- One model, 30 emails, three runs each, all written by one person. The ratios will be different with other models and real mail.
- The extended workflow was written by someone who had read the awkward set. That is why the held-out set exists; it is still small.
- Grading by code is strict and sometimes arguable. On "swap for a different shoe" the agent explained the rule and offered a return instead of handing over. That is graded partly done.
- The order system is simulated, and so is the customer's identity: `sender` is simply trusted.

## The five workflow patterns

| Pattern | What it is | In this lesson |
|---|---|---|
| Prompt chaining | One call's output is the next call's input | `basic_workflow`: classify, then write |
| Routing | One call picks which written path handles the input | `extended_workflow`'s branches, and `router.py` |
| Parallelization | Several calls run at once on separate pieces; code combines them | not built here |
| Orchestrator and workers | One call splits a job into parts and hands them out; the model decides the parts | not built here |
| Evaluator and optimizer | One call writes, another checks, repeat until it passes or a limit is hit | not built here |

These names are the ones used in Anthropic's "Building effective agents". Frameworks such as
LangGraph can express all of them, and agents too. This lesson uses plain Python.

## Check yourself

1. In one sentence, what is the difference between a workflow and an agent?
2. Can a workflow contain a loop or a model-chosen branch? Why is it still a workflow?
3. Why did the agent use nearly four times the tokens on ordinary emails?
4. The first workflow refused Jay's warranty request. Which step made the mistake?
5. Why is "handed to a person" graded separately from "wrong"?
6. After the warranty branch was added, why was Jay's email still not resolved by the workflow?
7. Why does the held-out set exist?
8. Which part of the system stopped one customer seeing another's order?

<details><summary>Answers</summary>

1. In a workflow the path is written in advance by the engineer; in an agent the model chooses the path as it goes.
2. Yes. What makes it a workflow is that every possible path was written in advance, not that there is only one.
3. Every call to the agent carries seven tool definitions and the policy as input, and it makes two or three calls.
4. None of them failed. Step one had only three boxes, so a defect went into "return", and the code then correctly applied the return rule.
5. A handoff costs staff time but the customer gets a right answer. A wrong answer misleads the customer and nobody knows it happened.
6. The email mentions a defect and sending the shoes back. The classifier is told to choose a branch only for exactly one request, so it chose "other".
7. The extended workflow was written after reading the awkward set, so that set cannot show how it handles things its author never saw.
8. The order system. `get_order` and every action check that the order belongs to the sender. The model was never asked to enforce it.
</details>

## Interview questions

1. You have a support inbox with 10,000 emails a day. Workflow, agent, or both? Walk me through it.
2. How would you test a router, and what would you measure?
3. An agent behaves differently one time in twenty. How do you find that, and what do you do about it?
4. Your comparison shows the agent beating the workflow. How do you check that the comparison is fair?
5. Name three workflow patterns and a task that suits each.
6. Where do business rules and permissions live in each design?
7. Your workflow handles 90% of cases. Do the other 10% go to an agent or to a person? What decides?

## Exercises

1. Make the classifier treat "a defect, and I want to send them back" as a warranty case. Re-run the awkward and held-out sets and check that nothing else got worse.
2. Add a branch to `extended_workflow` for two return requests in one email. Compare what that costs to write with sending such emails to the agent.
3. Write five new awkward emails. Predict the outcome for each system before you run them.
4. Run the swap email 50 times and count how often the agent asks before acting. Change its instructions to remove that, and measure again.
5. Build a small evaluator and optimizer: a second call that checks the reply against the facts and asks for a rewrite if a fact is missing. Measure what it costs.
