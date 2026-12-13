# How to design an AI solution for a customer: agents, workflows and RAG

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel
Prerequisites: [AI workflows vs AI agents](../../ai-engineering/workflows-vs-agents/), [Tool calling](../../ai-engineering/tool-calling/), [RAG](../../ai-engineering/rag/)

A customer says "I want an AI agent". This lesson works out what they need instead, for a made-up
five-person catering company, and tests every design decision before making it.

Everything here is synthetic: the company (Kettle & Crumb), its price sheet, handbook, bookings and emails.

## What you will learn

- How to start from the customer's work and agree what "done" means before choosing any technology.
- How to break one task into steps and decide, for each step, between code, a model call, company context and a person.
- How to test each of those decisions with a small experiment.
- Why the code around a model call should have the last word, with four measured examples.
- How to try a workflow before an agent, and what to leave for the agent.
- What decides the size of the architecture, and what to leave out for a small customer.

## The customer's requirements

Agreed in the first conversation. These are targets, not measurements.

| Requirement | Target |
|---|---|
| Time to prepare a quote | From about 20 minutes to about 5 |
| Pricing | Every total matches the company's own price sheet |
| Sending | Nothing reaches a customer until a person approves it |
| Unclear emails | Ask or hand to staff. Do not guess |
| Allergy questions | Only what the handbook states. Otherwise the kitchen confirms |
| Model unavailable | The existing manual way still works |
| Customer data | Only sent to a model endpoint the owner has approved |

`python3 roi.py` prints a rough value: 25 quotes a week and 15 minutes saved on each is 6.25 hours
a week, 325 hours a year, about $1,083 a month at $40 an hour. It is illustrative. It leaves out
the cost of building and running the system, and time saved is not cash saved.

## The four questions

For each step of the task:

1. Is there a rule that gives the right answer? Then it is **code**.
2. Is it reading or writing ordinary language? Then a **model** can help.
3. Does it need facts only this company has? Then the model must be **given those facts**.
4. How bad is a mistake? If it is bad or cannot be undone, a **person** approves it.

## The architecture that came out

```
customer email
      |
[ sort ]  model call -------- question / payment / other --> staff (not built here)
      |
      +-- new inquiry ------------------------+-- change request ----------------------+
      |                                       |                                        |
[ read details ]  model call, fixed form  [ read the change ]  model call, fixed form  |
      |   code checks the calendar            |                                        |
[ booking rules + price ]  existing code  [ find quote, apply, rules ]  existing code  |
      |                                       |  refused, conditional or unclear       |
[ opening sentences ]  model call             +----------> [ bounded agent ] 5 tools, drafts only
[ letter template ]    code fills every name, date and amount
      |                                       |
      +---------------> review queue <--------+
                     a person approves and sends
```

## The files

| File | What it is |
|---|---|
| `business.py` | The customer's existing world: price sheet, pricing code, booking rules, calendar, quote book, handbook, test emails |
| `steps.py` | One function per step: sort, read, answer a question, answer an allergy question, write the letter |
| `pipeline.py` | The new-inquiry workflow, and the review page staff see |
| `changes.py` | Change requests two ways: a conditional workflow and an agent |
| `cases.py` | Messy inquiries, allergy questions and change requests |
| `roi.py` | The value estimate |
| `experiments.py` | Every measurement below. Writes `results.json` and `review.html` |
| `test_solution.py` | 10 tests that need no model |

```
python3 -m unittest                 # no API key needed
export ANTHROPIC_API_KEY=...
python3 experiments.py              # about 10 minutes, roughly 600 model calls
open review.html                    # the review queue with real drafts
```

The retrieval comparison in step 5 also needs the RAG lesson next to this one and its embedding model.
Without them that one comparison is skipped.

## Results

One run on 2026-12-13 with `claude-haiku-5-5`. Token counts include the model's thinking.

| Step | Test | Result | Decision |
|---|---|---|---|
| Price | Model prices 30 quotes from the price sheet | 27 exact, 3 off by 3 or 4 cents. 1,070 tokens, 2.9 s each. Code: about a millionth of a second, always exact | Code |
| Sort | 30 emails, 5 kinds | Keyword rules 23. One model call 30, 667 tokens, 0.4 s | Model call |
| Read, clear emails | 14 emails x 3 | 33 of 42 fully right, 9 sent to a person although the details were there, 0 wrong | Model call with a fixed form |
| Read, "next Thursday" | 6 runs | Flagged 6 of 6, by the owner's choice | Ask, do not guess |
| Read, messy emails | 10 emails with something missing x 3 | 30 of 30 flagged. Before a code check was added, a wrong weekday was accepted 3 of 3 | Model, then code |
| Company questions | 12 questions | No handbook 1. Whole handbook 12 at 1,243 tokens. Top 3 passages retrieved 12 at 385 tokens | Paste the handbook for now |
| Allergy questions | 5 the handbook answers, 5 it does not, x 3 | Answerable: 15 of 15 correct. Not stated: 15 of 15 sent to the kitchen | Form plus a code rule |
| Letter | 32 letters | Exact total and deposit in 32, from code. The model's opening contained a number in 11 of 32 first tries; after the check, 0. 11 needed a second try, 7 used the stock sentence | Template, model writes the opening only |
| Change requests, workflow | 12 emails x 3 | Plain: 18 of 18. Messy: 13 resolved, 5 to staff, 0 wrong. 1 call, about 1,125 tokens | Try this first |
| Change requests, agent | 12 emails x 3 | 36 of 36. 3.1 calls, about 4,600 tokens | Only for what the workflow hands over |
| Whole new-inquiry workflow | 16 emails | 10 drafts, all with exact totals. 6 to staff. 3.6 model calls, 2,552 tokens, 2.9 s per draft | |

### Four places where code had the last word

Each of these started as an instruction to the model and ended as a check in code.

1. **Do not guess.** The first reading rules said only that. The model then marked 20 of 48 good emails as unclear. Saying exactly what counts as settled brought that down to 9 of 42.
2. **The calendar.** "Friday 14 March 2026" is a Saturday. The model accepted the date 3 times out of 3. The form now also records the weekday the customer wrote, and code compares it with the date.
3. **No numbers in the opening.** Ignored in 11 of 32 letters. Code now checks for digits, asks again up to three times, and falls back to a stock sentence.
4. **Allergy answers.** The model reports what the handbook says through a three-way choice. When the choice is "not stated", code writes the reply and flags the kitchen. The model's own wording is not used.

### Limits

- The company is invented and the emails were written by one person. Real mail is messier, and none of these scores will hold exactly.
- The weekly volumes, the 20 and 5 minute figures and the $40 hourly value are assumptions for the story.
- 9 of 42 clear emails went to a person unnecessarily: two with approximate guest counts and one asking for a "vegan lunch". That is the cost of the caution, and it could be tuned further.
- An earlier run of the reading step, with slightly different rules, produced one wrong result that was not flagged in 45 runs. This run produced none in 42. Do not read that as zero risk.
- The opening check only looks for digits. A number written in words would pass.
- The allergy questions were graded by the form's field, not by a person reading every reply.
- The agent is designed and compared here. Putting it into the customer's system, with its own login and tests, is the next lesson.
- The 500-user discussion in the video is design advice. Nothing was built at that size.
- One model. Sorting other kinds of email (questions, payments) into their own handling is not built.

## What changes with scale

The number of users does not decide the architecture. These do:

| Question | Small answer here | What a bigger answer adds |
|---|---|---|
| How many requests, and how many at once? | Under 100 emails a week | A queue, rate limits, retries with backoff |
| How big is the company knowledge? | 4 pages, pasted into the request | A search index, then evaluation of retrieval |
| How sensitive is the data, and must customers be kept apart? | One company, one inbox | Separate data per tenant, access control, audit |
| What happens if it is down for an hour? | Staff write quotes by hand | Redundancy, fallbacks, an on-call process |
| Who changes prompts and rules? | One engineer | Versioning, review, staged rollout |

Two things are worth having at any size: **automated tests**, so that a prompt change cannot quietly
break pricing, and **basic monitoring**: drafts created, emails handed to staff, errors, and cost.

## Check yourself

1. Why did Amara ask about Walt's week before talking about models?
2. Name three of the customer's requirements and say how each one shows up in the design.
3. What are the four questions asked of every step?
4. The model priced 27 of 30 quotes exactly. Why is pricing still code?
5. "Do not guess" made the model flag 20 of 48 good emails. What does that tell you about instructions?
6. Why does code, and not the model, check that Friday 14 March is a Friday?
7. Retrieval and pasting the whole handbook both scored 12 of 12. When would you choose each?
8. How is an allergy question handled differently from "what is your smallest event"?
9. Why does a template fill in the total when the model copied it correctly every time?
10. What did the change-request workflow hand over, and why is that the agent's job?

<details><summary>Answers</summary>

1. The solution has to fit the work. Starting from "an agent" would have meant building something and then looking for a use.
2. For example: totals must match the price sheet, so pricing is the customer's own code; nothing is sent without approval, so every output is a draft in a review queue; unclear emails are not guessed, so the form has an "unclear" list and code sends those to staff.
3. Is there a rule? Is it language? Does it need company facts? How bad is a mistake?
4. Code is exact every time, instant and free. Three quotes a few cents off is three wrong quotes.
5. An instruction is a request, and the model's reading of it may be broader or narrower than you meant. Measure what it does, then say precisely what you want, and check the result in code where you can.
6. It is arithmetic with one right answer, and the model got it wrong three times out of three.
7. Paste when the knowledge is small enough to fit and cheap enough to send every time. Retrieve when it is not.
8. The model does not answer in its own words. It reports what the handbook says through a fixed choice, and if the handbook does not say, code replies and flags the kitchen.
9. Because the template cannot get it wrong, and it removes a whole class of failure for no cost. It also keeps the model from restating figures in its own prose.
10. Requests that depend on a condition ("if the 7th is free") and some with no quote number. Acting on them means checking something and then deciding, which is a path that depends on what you find.
</details>

## Interview questions

1. A customer says "we want to add AI agents to our product". What do you ask first?
2. How do you turn a discovery conversation into acceptance criteria?
3. Walk me through deciding whether one step should be code, a model call, or a person.
4. Your extraction prompt says "do not guess" and now half the inputs are flagged. What do you do?
5. How would you handle a question where a wrong answer could hurt someone?
6. Design this for a 5-person company. Now tell me what would make you change it, and it is not the number of users.
7. How do you decide between a workflow and an agent for a new kind of request?
8. What would you measure in the first month?
9. How do you explain to the customer where their data goes?

## Exercises

1. Take a job you know well. Break it into steps and mark each one code, model, facts or person. Find one step you could test in an afternoon.
2. Add "children aged 3 to 10 are half price" to the pricing code and the price sheet. Re-run the pricing test.
3. Bring the 9 unnecessary flags down without letting a wrong extraction through. Measure both numbers each time you change the rules.
4. Write ten messier inquiries of your own and run the reading step on them.
5. Make the opening check catch numbers written as words.
6. Grow the handbook to 200 passages with filler and find where pasting it costs more than you want to pay per question.
