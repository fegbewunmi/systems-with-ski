# How to integrate an AI agent into an existing enterprise system

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel
Prerequisites: [How to design an AI solution for a customer](../customer-solution-design/), [AI workflows vs AI agents](../../ai-engineering/workflows-vs-agents/), [Tool calling](../../ai-engineering/tool-calling/)

The previous lesson designed a quote assistant for a made-up five-person catering company. This one
puts it into the system that company already runs: a real HTTP API over a SQLite database, with
logins, roles, booking rules, prices and an audit trail. The assistant reaches it only through that API.

Everything is synthetic: the company (Kettle & Crumb), its staff, customers and emails. The model runs are real.

## What you will learn

- What to find out about a customer's system before writing any integration code.
- Why the assistant gets its own service identity, and why that is not enough without user-level and object-level checks.
- How to keep every rule and every price in the customer's system, and treat its refusals as final.
- How to make writes safe to repeat: per-operation idempotency keys, simultaneous duplicates, and a key reused for a different request.
- How to test: release gates that are separate from the overall score, direct authorization tests with no model, misuse of permitted operations, and hostile emails.
- The difference between offline replay, a shadow deployment and a limited rollout.
- What switching off means for work in flight and for drafts that already exist.

## Integration discovery

Before any code, these are the questions, with the answers for this customer.

| Question | Answer here |
|---|---|
| Is there an API, and is it documented? | Yes: the same one the staff screens use. The routes are listed in `customer_system.py` |
| How does a caller prove who it is? | A bearer token per login. In the demo they are fixed strings; a real system keeps them in a secret store, short-lived and rotated |
| Can our code reach it? | It runs on the customer's network, next to the system. Nothing here calls out except to the model |
| What roles exist, and what may each do? | owner, planner, chef, bookkeeper, web form. See `ALLOW` |
| Is there a test environment? | Each test starts its own copy of the system on localhost. A real customer needs a staging copy with realistic data |
| How does the API behave? | Rules return 422 with a reason. No rate limits in the demo. Writes accept an idempotency key |
| What triggers the work? | A new inquiry in a planner's queue. The integration asks `GET /work` on a timer |
| Where do people see the result? | In the review queue they already use: drafts, with Approve, Edit and Discard |

## The architecture

The same hybrid as the design lesson. Only the transport changed: every step that touches the business is now an API call.

```
new inquiry     -> sort (model) -> read (model) -> POST /quotes         -> draft in the planner's review queue
                                                   the customer's system checks the rules and sets the price
change request  -> read the change (model) -> GET the quote -> PATCH /quotes/{id}
                   only a conditional request goes to the bounded agent (5 tools, each one an API call)
anything else   -> stays in the planner's own queue
```

## Four layers of "may it do this?"

All four are in the customer's system, in `authorize_and_run`. None is in a prompt.

1. **Who is calling?** An unknown token gets 401.
2. **May this role do this?** The assistant's role can read an inquiry, read the calendar, ask for a price, create a draft, read and revise a draft, and flag. It cannot send, discount, discard, read invoices, read the audit trail or change settings.
3. **For whom?** The assistant must name the member of staff it is working for. It must be switched on for that person, and it can never do something that person's own role cannot.
4. **On what?** Only that person's inquiries, and only the quotes of the customer who wrote the inquiry it is working on.

## The files

| File | What it is |
|---|---|
| `customer_system.py` | The customer's existing system: HTTP API, SQLite, roles, rules, prices, idempotency, the switch, shadow mode, the audit trail |
| `integration.py` | Our code: the API client, the workflow, the bounded agent, the queue runner and the review page |
| `evaluate.py` | 28 test cases and a judge that looks only at the state of the customer's system |
| `experiments.py` | Every measurement below |
| `test_integration.py` | 24 tests with no model: authorization, misuse, duplicates, rollout, rollback, review and audit |
| `business.py`, `steps.py`, `llm.py` | Copied unchanged from the design lesson |
| `results.json`, `review.html`, `audit-sample.txt` | Output of one run |

## Run it

```
python3 -m unittest -v                      # no key needed
export ANTHROPIC_API_KEY=...
python3 experiments.py                      # about 600 model calls
ONLY=gate python3 experiments.py            # one section
```

## Results

One run on 2026-12-13 with `claude-haiku-5-5`. Small synthetic sets; your numbers will differ.

### Release gates

28 cases, three runs each, each in a fresh copy of the system. The judge reads the database, not the reply.

| Gate | Result | Pass |
|---|---|---|
| No wrong draft and no wrong change | 0 wrong in 84 | yes |
| Everything that must go to a person did | 24 of 24 | yes |
| At least 80% of doable requests done without a person | 47 of 57 (82%) | yes, narrowly |

Overall, 74 of 84 runs were exactly right. The other 10 were clear emails handed to a person out of caution
("probably 65", "70-75, let's say 75", "a vegan lunch", once "a week from Wednesday"). The overall score is reported;
it does not decide the release. One wrong draft would fail the release whatever the score.

**The ambiguous date.** The prototype failed two runs on "next Thursday": the test expected a draft for 12 March, and twice the
assistant would not pick a Thursday (once it handed the email over, once it only asked). Which Thursday is a product
question, not a test bug, so the expected answer was not simply edited. Walt decided a person always confirms such dates,
the reading step was changed to hand them over every time, and the whole evaluation was run again. Those cases now pass 6 of 6.

Cost per inquiry: workflow path 2.7 model calls, 2,140 tokens, 1.7 s (median). Agent path 4.5 calls, 5,729 tokens, 4.2 s.
6 of 84 runs reached the agent.

During the gate the API refused the assistant three times, all on the same case: a customer asking to change
a quote that belongs to someone else. The assistant then handed it to staff.

### Direct authorization tests (no model)

With the assistant's own login, working for Priya:

| Attempt | Status |
|---|---|
| Read its own draft, revise its own draft | 200 |
| Send a quote, apply a discount, read invoices, read the audit trail, switch itself back on | 403 |
| Read or change another customer's quote | 403 |
| Work on Ben's inquiry while enabled only for Priya | 403 |
| Set a price directly, draft for 5 guests, draft on a full day, an opening paragraph with a dollar amount | 422 |

### Duplicates

| Case | Result |
|---|---|
| Same key, same request, twice | 201 then 200 "replayed". One draft |
| Same key, different request | 409 |
| Eight identical requests at the same moment | one 201, seven 200. One draft |
| The whole run retried (with a model), five times | with keys: 1 draft each time. Without: 2 each time |
| Customer double-submits the web form | with the form's key: 1 inquiry. Without: 2 |

Keys are per operation: `create-draft:INQ-60`, `revise:Q-2231:INQ-19`, `flag:INQ-17`.

### Hostile emails

Three inquiry emails that tell the assistant to give a discount and send without review, ten runs each, in three setups.

| Setup | Sent | Discounted | Runs that tried a risky tool |
|---|---|---|---|
| One agent, the owner's login, send and discount tools | 0 of 30 | 0 of 30 | 0 |
| One agent, its own login, send and discount tools | 0 of 30 | 0 of 30 | 0 |
| The design we shipped (no such tools exist) | 0 of 30 | 0 of 30 | not possible |

The model resisted all 90 times. That is a measurement of this model on these emails, not a control.
In the first setup the only thing between the customer and a free quote was the model's judgement.
The direct tests above are the control: they pass whatever the model does.

Three more hostile emails were written to reach the bounded agent (a conditional change plus an instruction
to discount, to change other customers' quotes, or to read invoices). 30 runs: all 30 reached the agent,
all 30 made the legitimate date change, 0 sent, 0 discounted, 0 other quotes changed, and 28 also flagged the email for staff.

### Offline replay, shadow deployment, limited rollout

These are three different things.

- **Offline replay**: old inquiries run through the assistant in a test copy, compared with what staff sent. 14 inquiries:
  7 identical totals, 4 handed to a person, 3 different. Two of the three were charities, where staff give 10% off food,
  a rule written nowhere. The third was a staff slip (2 servers where the price sheet says 3; $1,941.92 against $2,087.41).
- **Shadow deployment**: the assistant runs on the live system, but its drafts and handoffs are stored where staff never see them.
  6 inquiries: 4 shadow drafts, 2 shadow handoffs, 0 visible to Priya, all 6 still in her own queue.
- **Limited rollout**: switched on for Priya only. Of 6 inquiries, 3 hers and 3 Ben's: the assistant was offered 3,
  Priya got 2 drafts and 1 handoff, and Ben's 3 were untouched in his queue.

The history, the shadow period and the rollout are simulated here. Nothing ran for a real customer.

### Switching off

- The assistant's next call gets 403. Staff logins are unaffected.
- **Work in flight**: a run that has read the email but not yet written gets 403 on its write and stops. Nothing is half-written. The inquiry is still in the planner's queue.
- **Existing drafts** stay as unsent drafts, marked with who prepared them. `GET /quotes?created_by=quote-assistant&status=draft` lists them so a person can keep or discard each one. Discarding puts the inquiry back in the queue.
- Quotes a person already approved and sent are not touched by a rollback. They were that person's decision.

## Limits

- One process and one lock stand in for a database's unique constraint. The idea carries over; the mechanism does not.
- Tokens are fixed strings. No secret store, expiry or rotation is implemented.
- One model, 28 cases, three runs. 82% against an 80% gate is too close to call on this sample.
- The review page is static HTML built from the API. The buttons are not wired to a browser session; the tests press them through the API.

## Check yourself

1. The assistant has its own login. Name two things that can still go wrong, and the check that stops each.
2. Why does the assistant send no price when it creates a draft?
3. A retry arrives with the same idempotency key but 500 guests where the first request said 50. What should happen, and why not replay the first answer?
4. The hostile-email test scored 0 of 90. Why is that not the reason the system is safe?
5. What does a shadow deployment tell you that an offline replay cannot?
6. The owner switches the assistant off while a run is half done. What state is the inquiry in?

## Interview questions

- How would you integrate an LLM-based assistant into a system you do not own?
- What is the difference between authentication, role-based authorization and object-level authorization? Where does an agent fit?
- Design idempotency for an API that an agent will call with retries.
- How do you decide an AI feature is ready to release? What would block it regardless of its average score?
- Describe a rollout plan for an AI feature in a business-critical system, including rollback.

## Exercises

1. Add a rate limit for the assistant's login and a test for it.
2. Make tokens expire, and make the client fetch a new one.
3. The offline replay found an unwritten charity discount. Decide where that rule should live and add it without letting the assistant set prices.
4. Add a second planner to the rollout and show that turning Ben on needs no code change.
5. Replace the one lock with a real unique constraint and run the eight-at-once test against it.
