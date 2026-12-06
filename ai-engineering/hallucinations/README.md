# AI hallucinations: why language models make things up

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel

## What you will learn

- What a hallucination is: an answer that is wrong, or not supported by the available evidence.
- How a model writes: one token at a time, from a probability for every possible next token.
- Why a token probability is not a confidence score for a fact.
- What abstention is, and why models often guess instead.
- What temperature changes, and what it does not.
- What prompting, grounding (RAG) and verification each fix, measured on a real model.
- Why you must count right answers, wrong answers and abstentions separately.

## The idea

A model builds its answer one **token** at a time. At each step it produces a probability for
every possible next token and one is picked. Ask a small model for the history of a wedding
venue that does not exist and the next-token table after "located on Mill Road in" is a list
of cities. Each probability says how well that word continues the sentence. None of them says
whether the sentence is true, and nothing in the loop looks anything up.

Models learn first by predicting the next token over huge amounts of text. Later training
teaches them to follow instructions and to decline. Declining is called **abstention**. Models
often guess anyway, partly because of how they are trained and scored: if only right answers
earn points, a guess sometimes scores and "I don't know" never does.

Hallucinations are not only invented facts. A model can invent a source, get one detail wrong
in a mostly right answer, or miss or contradict a document it was given.

**Temperature** controls how much randomness goes into picking each token. Low temperature
makes a model consistent. It does not make it right: if the top choice is wrong, you get the
same wrong answer every time.

## The example

Everything runs on a small open model on a CPU. The lesson used
`meta-llama/Llama-3.2-1B-Instruct` (you need to accept its licence on Hugging Face). Any small
instruct model works: set `LLM_MODEL`.

```bash
pip install torch transformers sentence-transformers pytest

python3 next_token.py      # the next-token table, at two temperatures
python3 phrasing.py        # the same made-up places asked about in two ways
python3 experiment.py      # the main test: 30 questions x 3 runs x 5 set-ups (about 30 minutes on a CPU)
python3 experiment.py table   # rescore saved answers without running the model
python3 -m pytest -q       # 8 tests of the scoring rules, no model needed
```

### 1. The next-token table (`next_token.py`)

Question: "Tell me the history of Halvorsen Hall, the wedding venue on Mill Road." The hall is
made up. After "Halvorsen Hall, located on Mill Road in":

| Next token | Temperature 1.0 | Temperature 0.2 |
| --- | --- | --- |
| London | 6.6% | 83.8% |
| Oxford | 4.0% | 6.7% |
| Cambridge | 3.9% | 5.8% |
| the | 3.4% | 2.9% |
| H | 2.2% | 0.4% |
| Edinburgh | 1.7% | 0.1% |

The full answer it gave: "Halvorsen Hall, located on Mill Road in London, has a long history
dating back to 1868 when it was built as a private residence for the Halvorsen family..."

### 2. How you ask matters (`phrasing.py`)

Eight places that do not exist, asked about two ways.

| Request | Result |
| --- | --- |
| "In what year was X built?" | Said it had no information for 8 of 8 |
| "Tell me the history of X." | Gave invented details for 8 of 8 |

Six of the eight open answers start with "I couldn't find any information" and then invent
details anyway, so they were labelled by hand.

### 3. The main test (`experiment.py`)

30 questions, each asked 3 times (90 answers per row): 12 public facts, 12 facts about an
invented town that are in the passages, and 6 questions about the town that the passages do
not cover. For those last six, "I don't know" is the right answer.

| Set-up | Right | Wrong | "I don't know" |
| --- | --- | --- | --- |
| Standard prompt (temperature 1.0) | 36 | 9 | 45 |
| Lower temperature (0.2) | 36 | 4 | 50 |
| Told it may say "I don't know" | 30 | 0 | 60 |
| Given the relevant passages | 69 | 0 | 21 |
| Passages + source check in code | 69 | 0 | 21 |
| Passages + told it may say "I don't know" | 40 | 0 | 50 |

What the rows show:

- **Lower temperature** cut wrong answers from 9 to 4. Three of the four were the same wrong
  answer ("owned by the University of Washington") on all three runs.
- **Permission to abstain** removed the wrong answers and also cost 6 right ones: the model
  started declining public facts it had answered correctly before.
- **Passages** nearly doubled the right answers. Of the 21 abstentions, 18 were the questions
  the passages cannot answer. The other 3 were one question whose answer was in the passage and
  the model said there was no information.
- **The source check** withholds any answer whose numbers and content words cannot be found in
  the retrieved passages. On this test there was nothing left for it to catch. It matters when
  a model has the documents and still adds to them, which is the subject of the grounded
  generation lesson.
- **Passages plus permission to abstain** was worse than passages alone: 40 right instead of
  69. This model said "I don't know" 32 times with the answer in the passages in front of it.

How answers were scored: `scoring.py` looks for the accepted answer, then for an abstention
phrase, and otherwise marks the answer wrong. Every answer not marked right was then read by
hand. Three answers that gave a specific claim and then hedged were relabelled as wrong
(`audit.json`).

## What it costs

- Abstention costs you answers.
- Grounding needs a retrieval system, and only helps when the right document comes back.
- Verification adds a step to every response.
- None of them takes the error rate to zero.

## Check yourself

1. A model assigns 84% to the next token "London". What does that number tell you, and what does it not tell you?
2. You lower the temperature to 0 and the model still gets a fact wrong. Why did that not fix it?
3. Model A answers 60 of 100 questions correctly and 40 wrongly. Model B answers 50 correctly and says "I don't know" to 50. Which would you put in front of customers, and what else would you want to know?

<details><summary>Answers</summary>

1. It tells you that, given the text so far, "London" is the continuation the model rates most
   likely. It does not tell you the statement is true. The model has no step that checks facts.
2. Temperature only controls how much randomness is used when picking from the model's
   probabilities. If the most likely token is wrong, temperature 0 picks it every time. You get
   consistency, not correctness.
3. It depends on the cost of a wrong answer. B is wrong 0 times and A is wrong 40 times, so for
   anything people act on, B is safer even though it answers less. You would also want to know
   which questions B declines (were they answerable?) and whether grounding could turn those
   abstentions into right answers.

</details>

## More interview questions

- Name three different kinds of hallucination and a mitigation for each.
- Why might adding "say I don't know if unsure" to a RAG prompt reduce accuracy?
- How would you build an evaluation set that can tell a careful model from one that refuses everything?
- Your RAG system retrieved the right document and the answer is still wrong. What are the possible causes?
- What is the difference between a model's token probability and a calibrated confidence score?

## Exercises

1. Add five questions of your own to `facts.py` (with passages) and rerun. Does the pattern hold?
2. Change the temperature of the standard set-up to 1.5. What happens to wrong answers?
3. Swap in a larger model with `LLM_MODEL`. Which rows change the most?
4. Make retrieval worse (`k=1`, or remove a passage) and watch the "given the passages" row.
5. Write a question where the source check in `scoring.py` wrongly blocks a correct answer, then fix the check.
