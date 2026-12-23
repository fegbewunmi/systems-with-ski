# AI evaluations: how do you know your AI actually works?

The lesson that goes with the video **AI Evaluations Explained**. It is a concept lesson. The
shop, the assistant and every number are invented to show how the process works. Nothing here
was measured on a real model.

## What you will learn

- What an evaluation is, and why trying a few prompts is only a spot check
- How one case moves through input, system, output, grader and result
- What a reference and a rubric are, and how several criteria become one result
- The difference between a working set, regression tests and a held-out set
- The three kinds of grader, what each is good for, and how to check a model judge
- Why a score needs a baseline, and why the total can rise while the important part falls
- Why an evaluation is evidence and not a guardrail

## The idea

An AI evaluation is a structured way to measure how well a system meets requirements you have
defined, across a set of examples.

```
           reference   rubric
                 \       /
input -> system -> output -> grader -> result
```

## One case, all the way through

| Step | In the example |
| --- | --- |
| Input | "Bought these 6 days ago, wore them twice, they pinch. Can I return them?" |
| Trusted facts | bought 6 days ago, worn. Policy: 14 days, unworn |
| Reference | Decline the return because the shoes are worn. Explain the rule. Offer the support desk if they think the shoes are faulty. One acceptable answer, not the only wording allowed |
| Rubric | 1. the decision matches the policy (mandatory). 2. no refund is promised (mandatory). 3. the tone is polite (scored separately) |
| Output | "So sorry they pinch! Of course, I'll get that refund started for you." |
| Grader | 1 fail, 2 fail, 3 pass |
| Result | Case fails, critical. Tone recorded as a pass, separately |

The rule for combining criteria is decided in advance: a case passes only if every mandatory
criterion passes. A warm tone does not rescue a wrong decision.

## The sets

- **Working set.** Yours to read, tune against and rerun. When something breaks for a real
  customer, that case goes in here. Those are regression tests.
- **Held-out set.** Not tuned against. It tells you whether the system copes with cases it was
  not adjusted to pass.
- **A fresh set for the final check.** Once the results of a held-out run have guided a fix,
  that set is no longer independent evidence for that fix. Keep it as a regression suite, and
  use cases nobody has seen for the release assessment.

Use real questions with customer details removed. Make the set look like real traffic, then add
more than their share of the rare, expensive cases and report those separately.

## The graders

| Grader | Good for | Watch out for |
| --- | --- | --- |
| Code checks | Anything measurable, and decisions recorded as data that can be compared with a trusted value | Free text. A keyword check misses a correct answer worded another way |
| Model judge | Meaning and tone at scale. Give it the question, the answer, the reference and the rubric | It can favour long, confident answers, and it shifts with the rubric's wording |
| People | Writing the rubric, grading a sample, checking the judge | Slow, expensive, and people disagree too when the rubric is vague |

Pick the combination that fits what you are checking. To check a judge, have a person and the
judge grade the same cases, look at every disagreement, fix the rubric or the judge, and check
again. Look hardest for critical failures the judge passed.

## Run the demo

```
python3 eval_demo.py
```

No model, no network, no dependencies. Two scripted versions of the assistant are graded on the
same 100 invented cases and reported by topic.

```
topic                    cases  yesterday   new
order status                20         18    20
sizing                      20         18    19
product information         20         17    18
general support             30         26    28
returns and refunds         10          9     5
total                      100         88    90

tone (separate measure): 80 -> 100 of 100

release criteria, agreed beforehand:
  NOT MET  no critical failures on returns
  met      total no worse than baseline

decision: do not release
```

The total rose by two. Returns fell by four. The decision comes from the criteria, not the total.
The tone figures are part of the same invented illustration.

Things to read in the code:

- `Case.expected_refund` works the right decision out from trusted facts and the policy.
- `code_check_decision` compares the assistant's recorded decision with it.
- `grade` shows the combining rule: every mandatory criterion must pass, tone is separate.
- `naive_keyword_check` shows a correct answer being marked wrong.

## What an evaluation cannot do

- It measures what is in it. A regression can still slip through a gap.
- It goes stale when the policy or the product changes.
- A held-out set you look at too often stops being held out.
- Every grader can be wrong.
- It is evidence, not a guardrail. If the assistant can actually issue refunds, the rule has to
  be enforced in the application's code from the shop's own records, whatever the model says.

Match the rigor to the risk. A prototype can live with a handful of cases and a few code checks.
A system that affects people or money needs better data, stricter criteria and more checking.

## Check yourself

1. Why is "I tried five prompts and they looked good" not an evaluation?
2. What is the difference between a reference and a rubric?
3. A case scores pass on tone and fail on policy. What is the case result, and why?
4. Why can a set that found a bug not also be the independent check of the fix?
5. Give one thing a code check does well and one thing it does badly.
6. Your model judge and your human reviewer agree on 8 of 10 cases. What do you do next?
7. The total went from 88 to 90. Name two things you would look at before releasing.
8. Why does a passing evaluation not replace an authorization check in code?

## Interview questions

- How do you know an AI system works?
- How would you build an evaluation set for a support assistant from scratch?
- When would you use a model as a judge, and how would you trust it?
- What would make you block a release whose overall score improved?
- How do you stop an evaluation set from being overfitted over time?

## Exercises

1. Add a sixth topic with five cases and a critical criterion of its own. Change the release
   criteria to cover it.
2. Change `PASSES` so the new version fixes returns but loses three cases in sizing. Decide what
   the release criteria should say about that, and write them down before you run it.

## Further reading

- Anthropic, [Demystifying evals for AI agents](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)
- Anthropic, [Building strong safety evaluations](https://www.anthropic.com/research/building-strong-safety-evaluations)

Next: when a score moves from 80% to 85%, is that actually better?
