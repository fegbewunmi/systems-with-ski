# RAG vs fine-tuning: when to use each and why

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel

## What you will learn

- What RAG changes (the information in the prompt) and what fine-tuning changes (the model).
- What supervised fine-tuning is, what parameters are, and what LoRA does.
- Why "RAG for knowledge, fine-tuning for behavior" is a rule of thumb and not a law.
- How to compare prompting, RAG, fine-tuning and both on the same test.
- Why you evaluate a fine-tuned model on examples it never trained on.
- What each approach costs.

## The idea

A new waiter gets two complaints. He doesn't know today's menu, and he doesn't follow the
restaurant's service routine. Those are different problems.

- **RAG (retrieval-augmented generation).** Hand him today's menu card. When a question comes
  in, the system retrieves the relevant documents and adds them to the prompt. The model's
  weights do not change. You change what it can see while it answers.
- **Fine-tuning.** Train him. Further training of an existing model on your own examples, so
  its behavior changes. The common form is *supervised fine-tuning*: each example is a prompt
  and the reply you want. It is not the only form.

Training adjusts the model's **parameters**, the numbers it is made of. Adjusting all of them
is expensive, so a widely used approach is **LoRA** (low-rank adaptation): freeze the original
weights and train a small set of added ones.

Rule of thumb: RAG changes what the model knows right now, fine-tuning changes how it behaves.
The two overlap. Fine-tuning can teach facts (you will see it below, and see why that is a
problem), and a good prompt can change behavior.

## The example

One small open model (`meta-llama/Llama-3.2-1B-Instruct`), four set-ups, twelve questions about
tonight's menu. None of tonight's dishes appear anywhere in the training examples.

```bash
pip install torch transformers peft sentence-transformers pytest

python3 -m pytest -q          # 6 tests, no model needed
python3 waiter.py train       # LoRA fine-tune: about 5 minutes on a laptop CPU
python3 waiter.py evaluate    # the four waiters, writes results.json
```

The service standard (`restaurant.py`): start with "Certainly.", answer in one sentence, finish
with "Any allergies I should know about?".

The training set is 102 examples:

- 84 with a random menu card in the prompt and the reply in house style. These teach the
  routine, and to read the card.
- 18 with no card, all stating last month's menu. These stand in for facts a model absorbed
  when its training data was written.

Results from the run used in the video:

| Waiter | Prompt contains | Facts right | Followed the standard | Served last month's menu | Prompt tokens |
| --- | --- | --- | --- | --- | --- |
| Prompt only | house rules | 1 / 12 | 0 / 12 | 0 | 80 |
| Prompt + RAG | house rules + retrieved cards | 9 / 12 | 0 / 12 | 0 | 128 |
| Fine-tuned | neither | 0 / 12 | 12 / 12 | 5 | 50 |
| Fine-tuned + RAG | retrieved cards | 8 / 12 | 12 / 12 | 0 | 99 |

Reading the table:

- **Prompt only** invented a menu. The one "fact right" is luck: an invented dish contained the
  word "scallops", which is tonight's sold-out item. The rules in the prompt were not followed
  once.
- **RAG** fixed the facts and did nothing for the routine.
- **Fine-tuning** fixed the routine completely and did nothing for tonight's facts. Five answers
  were last month's menu, delivered politely. This is what "knowledge in the weights goes stale"
  looks like.
- **Both** gave the routine every time and 8 of the 12 facts. Two misses were retrieval: for the
  two sold-out questions the specials card did not come back. Two were the model misreading a
  card that had been retrieved correctly ("I don't eat meat. What do you have?").

Training details: 851,968 trained parameters out of 1,235,814,400 (0.069%), 2 passes over the
data, 5.1 minutes on a CPU. Training loss fell from 3.11 to 0.04. Loss on held-out examples
(menus never seen in training) fell from 3.18 to 0.01. The held-out number is the one that
tells you the model learned the routine and did not just memorize its examples.

## What each costs

RAG: a retrieval system to build and run; when documents change the index must be refreshed too;
longer prompts on every request.

Fine-tuning: good examples; training time; retraining when the behavior you want changes; the
risk of overfitting. A fine-tuned model does not cite sources by itself (pair it with retrieval
if you need them). It can allow a shorter prompt or a smaller model. Whether that makes it
faster depends on the setup.

## Which one?

1. If a clear prompt does the job, stop.
2. If the model is missing information, especially information that changes, use RAG.
3. If it has the information but not the behavior (format, tone, a specialist task) and
   prompting has not fixed it, fine-tune.
4. If you have both problems, use both.

## Check yourself

1. Your support bot gives correct answers but in the wrong format, and a detailed prompt has not fixed it. Your prices change weekly. What do you use for each problem?
2. After fine-tuning, training loss is near zero. What else do you need to see before you trust the model?
3. Why did the fine-tuned waiter serve tomato basil soup?

<details><summary>Answers</summary>

1. Fine-tune for the format, RAG for the prices. Fine-tuning prices into the model would make
   them stale within a week.
2. Its performance on examples it was not trained on (a held-out set), measured on the thing you
   care about (here: does it follow the standard, and are the facts right), not only loss.
3. Last month's menu was in its training examples and no menu card was in the prompt. With no
   current information to read, it answered from what it had memorized.

</details>

## More interview questions

- When would you fine-tune instead of writing a longer prompt? What does each cost per request?
- What is the difference between full fine-tuning and LoRA, and why does LoRA use less memory?
- How would you detect overfitting in a fine-tuning run?
- A team wants to fine-tune on company documents so the model "knows" them. What would you ask first?
- How do you keep a RAG system's answers fresh when source documents change?
- How would you evaluate whether fine-tuning was worth it?

## Exercises

1. Remove the 18 memorised examples and retrain. What does the fine-tuned waiter say with no card?
2. Change the service standard (for example, end with "Enjoy your meal.") and retrain. How many examples does it need?
3. Rewrite `HOUSE_RULES` to see whether a better prompt gets the base model to follow the standard.
4. Raise retrieval to the top 3 cards. Do the two missed questions get fixed?
5. Train for 6 passes instead of 2 and compare training loss with held-out loss.
