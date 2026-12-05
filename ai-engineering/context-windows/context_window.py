"""
Context windows: why a model "forgets" what you told it.

A party shop's planning assistant. Jay's first message is his one rule:
no balloons. Then the chat goes on for a while, and at the end he asks
for the decorations order.

The model only ever sees what the application sends with each request.
This file sends the same final question several ways and prints what came back.

Run it (needs an API key):
    export ANTHROPIC_API_KEY=...        # your key
    export MODEL_NAME=claude-haiku-5-5  # or any model you have
    python context_window.py
"""
import json
import os
import urllib.request

SYSTEM = ("You are the planning assistant at a party shop. "
          "When asked for an order, reply with only a comma-separated list of items.")

RULE = "First thing, and it matters: no balloons anywhere. I'm terrified of them."

# The middle of the chat. The assistant lines are scripted so every run starts
# from the same conversation; only the final answer comes from the model.
CHAT = [
    ("user", RULE),
    ("assistant", "Noted. What's the occasion?"),
    ("user", "My birthday, Saturday, about twenty people in the back room."),
    ("assistant", "Lovely. Do you have a colour scheme in mind?"),
    ("user", "Teal and gold. And I want a big cake, chocolate, three layers."),
    ("assistant", "Three-layer chocolate cake, teal and gold. Music?"),
    ("user", "A playlist, mostly afrobeats, nothing too loud before nine."),
    ("assistant", "Got it. Seating for everyone, or standing?"),
    ("user", "Six tables, twenty chairs, and one long table for the food."),
    ("assistant", "Done. Any games or a photo corner?"),
    ("user", "A photo corner with a gold backdrop. No games."),
    ("assistant", "Photo corner, gold backdrop. Anything for the tables?"),
    ("user", "Candles and those little confetti dishes. Keep it classy."),
    ("assistant", "Candles and confetti dishes. I think that's everything."),
]

# The same rule, said in passing in the middle of a long message.
RAMBLE = ("Okay so my cousin Dayo is driving up from Ibadan and he'll need parking, and my aunt wants jollof "
          "and not the party kind, the real one, and somebody said the back room gets hot so maybe fans, "
          "oh and no balloons please, I can't be around them, and the DJ needs two sockets near the window, "
          "and can the cake come out at eight, and my boss might come so keep the playlist clean until nine, "
          "and I need a place for coats, and the gold backdrop should face away from the door so the light is good.")
BURIED = (CHAT[2:8] + [("user", RAMBLE), ("assistant", "All noted. Anything else?")] + CHAT[8:] +
          [("user", "Honestly just make it look like the birthday parties you see in films. Go all out, the full classic look."),
           ("assistant", "The full classic look, coming up.")])

QUESTION = "Great. Now write the decorations order for the room. Make it feel like a proper birthday party."


def ask(messages, max_tokens=400):
    """One request to the model. Returns (text, usage, stop_reason)."""
    body = {"model": os.environ["MODEL_NAME"], "max_tokens": max_tokens,
            "system": SYSTEM, "messages": messages}
    request = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"],
                 "anthropic-version": "2023-06-01", "content-type": "application/json"})
    reply = json.load(urllib.request.urlopen(request))
    text = "".join(block.get("text", "") for block in reply["content"])
    return text.strip(), reply["usage"], reply["stop_reason"]


def as_messages(turns):
    return [{"role": role, "content": text} for role, text in turns]


def keep_last(turns, n):
    """The simplest way to fit a small window: drop the oldest messages."""
    return turns[-n:]


def keep_rule_and_last(turns, n):
    """Selective keeping: always carry the pinned first message, then the newest ones."""
    return turns[:1] + turns[1:][-n:]


def has_balloons(order):
    # The list is the last line of the reply. Sometimes the model thinks aloud before it.
    return "balloon" in order.strip().split("\n")[-1].lower()


def run(label, turns, **kwargs):
    text, usage, stop = ask(as_messages(turns + [("user", QUESTION)]), **kwargs)
    result = {"case": label, "messages_sent": len(turns) + 1, "input_tokens": usage["input_tokens"],
              "output_tokens": usage["output_tokens"], "stop_reason": stop,
              "balloons_ordered": has_balloons(text), "order": text}
    print(f"\n{label}\n  sent {result['messages_sent']} messages, {result['input_tokens']} input tokens"
          f"\n  balloons ordered: {result['balloons_ordered']}\n  order: {text}")
    return result


def demo():
    results = [
        run("1. Only the question (no history sent)", []),
        run("2. The whole chat sent", CHAT),
        run("3. Oldest messages dropped (last 6 kept)", keep_last(CHAT, 6)),
        run("4. Rule pinned, then the last 6", keep_rule_and_last(CHAT, 6)),
        run("5. Whole chat, but only 12 output tokens allowed", CHAT, max_tokens=12),
    ]
    # The rule is in the context every time here. Ask five times and count.
    buried = [run(f"6. Rule buried mid-chat, vaguer request later, try {i + 1} of 5", BURIED) for i in range(5)]
    missed = sum(r["balloons_ordered"] for r in buried)
    print(f"\nRule present but buried: balloons ordered in {missed} of 5 tries")
    results += buried
    with open("demo_output.json", "w") as f:
        json.dump({"model": os.environ["MODEL_NAME"], "buried_rule_missed": missed, "buried_rule_tries": 5, "results": results}, f, indent=2)


if __name__ == "__main__":
    demo()
