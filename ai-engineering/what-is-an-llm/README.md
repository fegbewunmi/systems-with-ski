# What is an LLM? How large language models actually work

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel
Prerequisites: none. This is the first lesson in the AI engineering track.

## What you will learn

- What a large language model is, and what "large" refers to.
- Tokens: how text becomes a list of numbers.
- Logits, softmax and probabilities: how the model scores every possible next token.
- Autoregressive generation: pick a token, add it, run again. And what the KV cache saves.
- What is inside a transformer: embeddings, layers, attention and the feed-forward network.
- The three stages: pretraining, post-training and inference.
- What temperature changes.
- Why putting the right text in front of the model changes its answer, and why that is still not a guarantee.

## The idea

A large language model (LLM) is a machine learning model trained on huge amounts of text to
understand and generate language. The models in use today are autoregressive: they generate text
one token at a time, and each token is predicted from the text so far.

1. The text is split into **tokens**, and each token is replaced by its number.
2. The model produces a raw score, a **logit**, for every token in its vocabulary.
3. **Softmax** turns the logits into probabilities that add up to 1.
4. One token is picked. With greedy decoding it is always the top one. With a temperature above
   zero it is sampled.
5. The token is added to the text and the model runs again.

A probability here is the chance of a token coming next. It is not a measure of how true the
finished answer is.

### Inside: a transformer

Each token's number is swapped for an **embedding**, a list of numbers (2,048 of them in this
model). The lists pass through a stack of layers (16 here). Each layer does two things:

- **Attention** lets every token look back at the earlier tokens and pull in what is relevant.
  Each layer has several attention heads (32 here) that each look at the text in their own way.
- A **feed-forward network** then works on each token by itself and transforms its list.

At the top, the last token's list is turned into the logits.

This is a simplification. A real transformer also adds position information, normalises the
numbers between steps, and uses residual connections so each layer adds to what came before.

### The three stages

| Stage | What happens | Do the parameters change? |
|---|---|---|
| Pretraining | The model predicts hidden next tokens over enormous amounts of text. When it is wrong, its parameters are adjusted slightly. | Yes |
| Post-training | The pretrained model is trained further to follow instructions and answer helpfully, for example by fine-tuning on example conversations. This is where the chat format comes from. | Yes |
| Inference | The finished model reads new input and generates output. | No |

Nothing typed at inference teaches the model anything permanent. New information can only reach it
through its input.

## Run it

The lesson uses **Llama 3.2 1B Instruct**, an open model small enough to run on a laptop CPU.
It needs about 5 GB of memory. The model is gated on Hugging Face: accept Meta's licence on the
model page, then log in with `huggingface-cli login`. Or point `LLM_MODEL` at a local copy.

```bash
pip install -r requirements.txt
python3 experiments.py          # every number in the video, written to results.json
python3 -m unittest -v          # 13 tests
```

`llm.py` is the part to read. It is about 100 lines:

- `tokens(text)` shows the pieces and their numbers.
- `next_token(ids)` returns the logits, the probabilities and the top candidates.
- `generate(ids, ...)` is the generation loop written out by hand, with temperature and with the
  KV cache switched on or off.
- `chat_ids(message)` wraps a message in the chat format the model was post-trained on.
- `attention(text)` returns how much every head in every layer attends to each earlier token.

## What I measured

All of this is in `results.json`. One model, one machine (2 CPU cores), run on 2026-12-11.

| Measurement | Result |
|---|---|
| Model | 1,235,814,400 parameters, 16 layers, 32 attention heads per layer, 2,048 numbers per token, vocabulary of 128,256 tokens |
| "Sole Street's return policy: unworn sneakers can be returned within" | 14 tokens. "returned" is one token, "unworn" is two, "Sole" is two |
| The number that comes next | 30: 50.3%, 90: 14.8%, 100: 7.0%, 60: 6.1%, 7: 4.0%. The correct answer, 14: 2.1% |
| Greedy continuation | "30 days", then "Sole Street offers a 30-day return policy" |
| KV cache, 60 new tokens | 37 s without, 11 s with. Identical text |
| Attention test ("...The sneakers are in the") | "box" 90.4%, "bag" 0.4%. Layer 13, head 14 puts 74% of its attention on "box". 9 of 512 heads put more than half on "box", 1 on "bag" |
| Same test, ending changed to "The hat is in the" | "bag" 66.8%, "box" 20.7%. 7 heads put more than half on "bag", none on "box". Clearest head: layer 9, head 24, 72% on "bag" |
| Temperature, 20 runs each | 0: one distinct ending. 0.7: 12 distinct (14 start with 30, 6 with 90). 1.3: 20 distinct, some of them nonsense |
| Plain text against chat format, "Can I return my sneakers?" | As plain text the model continues the customer's message. In the chat format it replies as an assistant |
| Chat format, "What is Sole Street's return policy?" | "I do not have information about Sole Street's return policy." |
| Same, with "Answer in one sentence." added | Invents a 30-day policy and a 100% satisfaction guarantee |
| Correct handbook line placed in front | 14: 79.0%, 30: 10.5% |
| Wrong handbook line (45 days) placed in front | 45: 86.9% |
| Chat format with the correct handbook line | "...within 14 days of purchase...". The handbook never says "of purchase" |

## Limits of this demonstration

- It is one small model. Larger models often do better, but size alone does not guarantee a
  correct answer, and they generate text the same way.
- The numbers are written as two tokens by this tokeniser: a space, then the digits. The
  percentages above are for the digits token, after the space.
- I chose the attention head with the clearest pattern out of 512. Most heads show nothing this
  obvious, and attention weights do not fully explain a model's output. About 18% of that head's
  attention is on the start-of-text token.
- We cannot say exactly why "30" outscored "90". The model learned patterns that make it a
  plausible continuation.
- Greedy decoding gave the same output on every run here. On other hardware or libraries, small
  numerical differences can still change a result.
- A model mostly learns patterns and does not store its training documents, but it can memorise
  pieces of its training data.
- The pretraining and post-training panels in the video are illustrations. Everything labelled
  "real run" comes from `experiments.py`.

## Check yourself

1. What does an autoregressive language model predict, and what is that prediction a distribution over?
2. What is the difference between a logit and a probability? What does softmax do?
3. The model gave "30" a probability of 50%. What does that number mean, and what does it not mean?
4. After writing "30 days", the model wrote a sentence agreeing with it. Why?
5. What are the two steps inside each transformer layer, and what does each one do?
6. What changed in the attention pattern when "The sneakers are" became "The hat is"?
7. Name the three stages in a model's life. In which ones do the parameters change?
8. Why did one line of context move "14" from 2% to 79%? Why not 100%?
9. What does the KV cache store, and why is the output the same with and without it?

## Interview questions

1. Explain how an LLM generates a paragraph, step by step.
2. What is a token, and why do token counts matter for cost and limits?
3. What does attention let a transformer do? What does the feed-forward network add?
4. What is the difference between pretraining and post-training (fine-tuning, instruction tuning)?
5. Why can an LLM state something false with confidence? What can the system around it do about that?
6. What does temperature change? Which setting would you use for a support assistant, and why?
7. Why is autoregressive generation slow, and how does a KV cache help?
8. Is an LLM a database of its training data? Explain.

## Exercises

1. Run `next_token` on a sentence of your own and find one where the top token has less than 30%.
2. Change the handbook line to a policy of your own. How unusual does the number have to be before the model stops following it?
3. Use `attention` to find a head that mostly attends to the previous token, and one that mostly attends to the start of the text.
4. Generate 20 endings at five temperatures and plot how many are distinct.
5. Time `generate` with and without the cache at 20, 60 and 120 new tokens. How does the gap grow?

## Next lessons

- [Context windows](../context-windows/) and [hallucinations](../hallucinations/)
- [Tool calling](../tool-calling/)
- [RAG](../rag/)

## Legacy

`legacy/` holds the code from the first version of this lesson: a toy next-word predictor that
counts word pairs, and a short demo against a hosted model. It still runs with no downloads.
