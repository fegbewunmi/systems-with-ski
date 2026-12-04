# What is an LLM?

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel
Prerequisites: none

## What you will learn

- What a large language model is, in one sentence.
- How it writes: score the possible next tokens, select one, repeat.
- Why it can sound confident and be wrong (a hallucination).
- Why putting the right information in front of it helps, and why that still isn't a guarantee.

## Definition

A large language model (LLM) is a machine learning model trained on a very large amount of text
to read and generate language. "Large" refers to its size: often billions of adjustable numbers
called parameters, which training nudges until its predictions get good.

## How it writes

1. It takes the text so far.
2. It scores the tokens that could come next. A token is a small piece of text: sometimes a whole
   word, sometimes part of one.
3. It selects one. Often a high-scoring one, not always the top.
4. It adds that token to the text and repeats until the answer is finished.

A model on its own does not look anything up. It can only do that if the system around it gives
it a way to.

## Run the toy

```bash
python3 toy_predictor.py
python3 -m unittest -v
```

`toy_predictor.py` counts which word follows which in `corpus.txt`, then writes a sentence one
word at a time. Run it and you'll see "30" score highest after "within", because that pattern is
the most common in its ten lines of text, and you'll see the same prompt produce different answers.

**This toy is not how a real LLM works inside.** It looks one word back and counts. A real LLM is
a neural network with billions of parameters, works on tokens, and takes the whole text so far
into account. The toy shows only the outer idea: score, select, repeat.

## Try a real model

`real_demo.py` asks a real LLM the same question with and without the store's policy and saves
exactly what it says. You need your own API key. Answers vary between runs and between models,
and a model may simply say it doesn't know the policy.

## Limits and trade-offs

- Plausible is not the same as true. Nothing inside the model checks its own answer.
- Supplying the facts changes what the model has to work with. It does not retrain the model.
- Even with the right facts in front of it, a model can still get an answer wrong.

## Practice questions

1. Explain, without the word "token", how an LLM produces a sentence.
2. Why can the same question get two different answers?
3. The chatbot said 30 days. Was that fact stored anywhere in the model? What is stored?
4. Amara pasted in her policy and the answer changed. What changed inside the model?
5. Name one task in a store's support desk where an LLM helps, and one where plain software is better.

## Further reading

- Anthropic's and OpenAI's documentation on tokens and context
- 3Blue1Brown, "But what is a GPT?" (a visual walk through the internals)
