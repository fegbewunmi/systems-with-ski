# Grounded generation: answers with citations you can check

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel

## What you will learn

- Why retrieving the right documents does not guarantee a supported answer.
- What grounded generation is: answers supported by supplied evidence, with claims traceable to sources.
- How to build the prompt and the output so that a program can check the answer.
- The three separate checks: citation validity, quote verification, claim support.
- Why a real quote from a real document can still fail to support a claim.
- What a built-in citation feature gives you, and what it leaves for you to do.
- What to do when a claim is not supported.

## The idea

Retrieval decides what the model reads. It does not decide what the model writes. A model can
have the right document and still add something that is not in it.

Grounded generation is a small system, not one prompt:

1. **The prompt.** Number the passages. Tell the model to answer only from them. Give it a way
   out: "if the passages do not contain the answer, say so."
2. **A structured output.** One claim at a time, each with the number of its source passage and
   the exact words it quotes.
3. **Checks after generation.**

| Check | Question | How |
| --- | --- | --- |
| Citation validity | Does the cited passage exist? | Code |
| Quote verification | Do the quoted words appear in that passage? | Code (text matching) |
| Claim support | Does the passage actually support the claim? | A judge: an NLI model, a second model call, or a person |

The third check is the one that matters most:

```
Note:   The council discussed the possibility of building a dog park but postponed the vote until next month.
Claim:  The council approved a dog park.
Quote:  "building a dog park"

Citation exists      yes
Quote found          yes
Claim supported      no
```

4. **A decision when a check fails.** Drop the claim, ask the model again, or tell the user the
   answer was not found.

## The example

Six council notes and a real model. `checks.py` has the three checks. `grounded.py` runs them.

```bash
pip install pytest
python3 -m pytest -q                 # 6 tests, no API key needed (the judge is faked)

export ANTHROPIC_API_KEY=...
python3 grounded.py                  # about a minute, writes results.json
python3 small_model.py               # optional: the same request to a small local model
```

The lesson used `claude-haiku-5-5` for generation and as the judge, and
`meta-llama/Llama-3.2-1B-Instruct` for the small model.

### 1. The checks, on claims whose answer is known

Eleven hand-written claims, five of them really supported.

| | Claims |
| --- | --- |
| Total | 11 |
| Cited a note that exists | 10 |
| Quote really in that note | 9 |
| Actually supported (judge) | 5 |
| Judge agreed with the known answer | 11 of 11 |

Four false claims had a real citation and a real quote. Only the third check stopped them.

### 2. Asking questions

Six questions, three of which the notes cannot answer, asked three ways: a plain prompt with
the notes attached, the grounded prompt with structured claims, and the provider's built-in
citations.

- All three stayed faithful to the notes on the three answerable questions.
- All three said the notes did not contain the answer on the three unanswerable ones.
- Every structured claim passed all three checks.
- Every passage returned by the built-in citations feature was really in the notes.

With clear notes and a current model, a plain question was answered faithfully. Grounding
machinery does not show its value on easy cases.

### 3. "Make it lively"

The same notes, with a request to write five lively newsletter announcements. Each line was
then checked against the notes by the judge.

| Writer | Lines flagged as containing something not in the notes |
| --- | --- |
| claude-haiku-5-5, one run | 2 of 5 |
| Llama-3.2-1B-Instruct, five runs | 23 of 33 |

Examples from the small model: "the dog park committee is now back on track and we can expect
to see the first furry friends enjoying the new playground in April" (the vote was postponed),
"mark your calendars for May" (no date for the fair has been set), "a generous $40,000 grant"
(it was council funding), and thanks to Councillor Diaz for clearing a footpath that volunteers
cleared.

The judge is strict. It also flags harmless decoration ("your road will be back to its former
glory"), and it flagged two heading lines that are not claims at all. Read `small_model.json`
before trusting the count as a count of errors.

### Built-in citations

Anthropic's Messages API has a citations feature. You pass documents with
`"citations": {"enabled": true}` and the response's text blocks carry `citations` entries with
`cited_text` and the document index. The API extracts `cited_text` from your documents itself,
so a citation cannot point at text that is not there. That covers the first two checks. It does
not tell you whether the cited passage supports the sentence it is attached to. One thing to
know: citations cannot be combined with the API's structured output format in the same request.

## What it costs

- Claims with quotes make responses longer.
- The judge is another model call per claim: more latency, more cost.
- The judge can be wrong. On hard cases you still need a person.

Use it where a wrong answer has a price. Skip it for brainstorming.

## Check yourself

1. A system returns an answer with a citation, and the quoted text really appears in the cited document. Is the answer verified?
2. Which of the three checks can be done with plain code, and which needs something that understands meaning?
3. Your retrieved documents do not contain the answer. What should a grounded system return?

<details><summary>Answers</summary>

1. No. The quote being real shows the citation points at real text. It does not show that the
   text supports the claim. "building a dog park" really appears in a note that says the vote
   was postponed.
2. Citation validity and quote verification are code: an index check and a text match. Claim
   support needs a judge that reads for meaning: an NLI model, another model call, or a person.
3. A statement that the documents do not contain the answer, not a best guess. Optionally it can
   retry retrieval or ask the user for more detail first.

</details>

## More interview questions

- Design the output format for a RAG answer so that every sentence can be checked automatically.
- How would you measure the accuracy of your judge?
- A claim is supported by two passages together but by neither alone. How should your check handle it?
- Where in the pipeline would you put the checks if answers are streamed to the user?
- What are the failure modes of using the same model as writer and judge?

## Exercises

1. Add a claim to `LABELLED_CLAIMS` that you think will fool the judge, and run `grounded.py`.
2. Make `quote_in_passage` tolerate a small typo in the quote. What new risk does that add?
3. Add a retry: when a claim is rejected, send the rejection reason back to the model and ask once more.
4. Replace the judge with an NLI model from Hugging Face and compare the verdicts.
5. Give the model a seventh note that contradicts the first. What should the system do?
