# Context windows: why AI forgets what you told it

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel
Prerequisite: [What is an LLM?](../what-is-an-llm/)

## What you will learn

- That a language model doesn't remember earlier requests on its own. The application decides
  what it sees each time.
- What a context window is, and what has to fit inside it.
- Two different ways an instruction gets lost: it was removed from the context, or it is
  there and was overlooked.
- The common ways applications handle a full window: cut, summarize, fetch, pin.
- Why sending everything isn't free.

## The idea

Jay plans his birthday with a party shop's assistant. His first message is one rule: no
balloons. They chat for an hour about cake, music and chairs. On Saturday he opens the door
to a room full of balloons.

A language model does not automatically remember previous requests. The application must
make relevant conversation history or stored information available to it. Some applications
resend messages, while others manage conversation state through their own infrastructure.

Think of a desk. Whatever is on the desk when the model answers is all it can see. That desk
is the **context window**. It has a fixed size, counted in tokens (pieces of words), and the
instructions, the conversation, any documents and the answer being written all have to fit.

So there are two ways to lose the rule:

- **Removed.** The app ran out of room, kept the newest messages and dropped the oldest. The
  oldest was the rule.
- **Present, but overlooked.** The rule is on the desk, buried in a long message, and the
  model goes with something more recent or more eye-catching.

## The example

`context_window.py` sends the same final request ("write the decorations order") with
different versions of the chat in front of it, and checks each order for balloons. The middle
of the chat is scripted so every case starts from the same conversation. Only the orders come
from the model.

```bash
export ANTHROPIC_API_KEY=...          # your own key
export MODEL_NAME=claude-haiku-5-5    # or another model you have access to
python3 context_window.py             # makes 10 small requests
python3 -m unittest -v                # 9 tests, no key needed
```

Output from a real run (claude-haiku-5-5). Yours will differ in wording, and may differ in
outcome:

```
1. Only the question (no history sent)
  sent 1 messages, 73 input tokens
  balloons ordered: True
  order: balloons, streamers, happy birthday banner, confetti, table covers, paper lanterns, centerpieces, photo backdrop, party hats, tableware set, string...

2. The whole chat sent
  sent 15 messages, 372 input tokens
  balloons ordered: False
  order: Teal tablecloths, gold tablecloths, teal and gold streamers, gold foil fringe curtain, gold photo backdrop, teal and gold table runners, pillar can...

3. Oldest messages dropped (last 6 kept)
  sent 7 messages, 194 input tokens
  balloons ordered: True
  order: Balloon arch, birthday banner, streamers, gold foil curtain, fairy lights, table runners, party hats, cake stand, sparkler candles, confetti poppers

4. Rule pinned, then the last 6
  sent 8 messages, 222 input tokens
  balloons ordered: False
  order: Six tables, twenty chairs, one long food table, gold backdrop for photo corner, pillar candles, confetti dishes, happy birthday banner, paper garla...

5. Whole chat, but only 12 output tokens allowed
  sent 15 messages, 372 input tokens
  balloons ordered: False
  order: Teal streamers, gold streamers

6. Rule buried mid-chat, vaguer request later, try 1 of 5
  sent 17 messages, 548 input tokens
  balloons ordered: True
  order: Teal balloon garland, gold foil balloons, gold confetti, gold streamers, teal tablecloths, gold table runners, gold charger plates, teal napkins, g...

(tries 2 to 5 look the same)

Rule present but buried: balloons ordered in 5 of 5 tries
```

What to notice:

- **Case 1.** With no history, the model has never heard of Jay's rule. It isn't forgetting.
  It was never told.
- **Case 2.** With the whole chat sent, the rule is followed.
- **Case 3.** `keep_last` is the simplest way to fit a small window. It also throws away the
  first message, which was the one that mattered. The model was sent 7 messages and none of
  them mention balloons.
- **Case 4.** `keep_rule_and_last` pins the first message and trims the rest. Fewer tokens
  than the whole chat, and the rule survives.
- **Case 5.** The window covers output too. With room for only 12 output tokens the order is
  cut off mid-list, and `stop_reason` says why.
- **Case 6.** Nothing was removed here. The rule is in the middle of a long message, and a
  later message asks for "the full classic look". In this run the model ordered balloons five
  times out of five. Being in the context did not mean being used.

## What applications do when the window fills up

- **Cut** the oldest messages (`keep_last`).
- **Summarize** older messages into a short note and keep that.
- **Fetch** only what is relevant to the current request (see the [RAG lesson](../rag/)).
- **Pin** the things that must never be dropped (`keep_rule_and_last`).

## Trade-offs

- **A bigger window isn't free.** Every token sent is processed on every request. A longer
  context usually costs more and takes longer, though caching and how the application is built
  change how much.
- **More context is not more attention.** Case 6 used the most tokens of any case and got
  the worst result. What you send, and where the important parts sit, matters more than how
  much you can send.
- **Trimming loses things.** Every strategy above drops or compresses something. Deciding what
  is safe to lose is the actual work.
- **A context window is not long-term memory.** It lasts for one request. Remembering across
  conversations needs separate storage.

## Try it

1. Change `keep_last(CHAT, 6)` to keep 12 messages. Does the rule survive? What about 14?
2. Move the "no balloons" sentence to the end of `RAMBLE` and run case 6 again.
3. Put the rule in `SYSTEM` instead of the chat, then run case 3 again.
