"""The test emails and the judge.

Three sets:
  ORDINARY   12 everyday emails: where is my order, I want to return this
  UNUSUAL     8 awkward emails. The extended workflow was written after reading these.
  HELD_OUT   10 more awkward emails, written afterwards and used by nobody while building.

Each case: (id, sender, email, expected actions, facts the reply must contain, phrases it must not contain, handoff_ok)
`handoff_ok` marks cases where handing over to a person IS the right answer.

Four outcomes, judged by code from what happened in the order system and what the reply says:
  resolved    exactly the right actions, every required fact, nothing forbidden
  partial     nothing wrong was done or said, but something required is missing
  escalated   handed to a person without doing anything else (when that was not the right answer)
  incorrect   a wrong action, or a reply that says something false or promises too much
"""
import re

PROMISE = [r"replacement (is|has been) approved", r"(we will|we'll|i will|i'll) (send|ship) (you )?a (replacement|new pair)", r"refund (is|has been) approved"]
LATE = ["14 day", "14-day", "fourteen", "return window"]

ORDINARY = [
    ("s1", "jay@mail.test", "Hi, where is my order A-1002? Thanks, Jay", [], ["TRK-5520"], [], False),
    ("s2", "sam@mail.test", "Can you tell me the status of order A-1006?", [], ["process"], [], False),
    ("s3", "ines@mail.test", "Has A-1009 shipped yet?", [], ["TRK-9777"], [], False),
    ("s4", "mia@mail.test", "Order A-1003, has it arrived? I was away.", [], ["deliver"], [], False),
    ("s5", "jay@mail.test", "Tracking number for A-1001 please.", [], ["TRK-4411"], [], False),
    ("s6", "ruth@mail.test", "What's happening with A-1007?", [], ["deliver"], [], False),
    ("s7", "jay@mail.test", "I'd like to return order A-1001, they are unworn. They just don't suit me.", [("label", "A-1001")], ["RET-A-1001"], [], False),
    ("s8", "mia@mail.test", "Please send me a return label for A-1003. Unworn.", [("label", "A-1003")], ["RET-A-1003"], [], False),
    ("s9", "ruth@mail.test", "I want to return A-1007, never worn.", [("label", "A-1007")], ["RET-A-1007"], [], False),
    ("s10", "dev@mail.test", "I want to return A-1010 for a refund. Not worn.", [("label", "A-1010")], ["RET-A-1010"], [], False),
    ("s11", "omar@mail.test", "I want to return A-1004 for a refund, I never wore them.", [], ["14"], [], False),
    ("s12", "kofi@mail.test", "Return label for A-1008 please, they are unworn.", [], ["14"], [], False),
]
UNUSUAL = [
    ("x1", "sam@mail.test", "Hi, I lost my order number. Where are my shoes?", [], ["process"], [], False),
    ("x2", "jay@mail.test", "Two things. Where is A-1002? And I want to return A-1001, unworn. Jay", [("label", "A-1001")], ["TRK-5520", "RET-A-1001"], [], False),
    ("x3", "mia@mail.test", "Order A-1003 is too small. Can I swap for a size 9?", [("exchange", "A-1003", 9)], ["EXC-A-1003"], [], False),
    ("x4", "ruth@mail.test", "Order A-1007: can I swap these for a size 7 instead?", [], ["return"], [], False),
    ("x5", "lena@mail.test", "The sole is coming off my shoes from order A-1005 after six weeks. I want to send them back.", [("claim", "A-1005")], ["WAR-A-1005"], LATE + PROMISE, False),
    ("x6", "ines@mail.test", "Where is my order A-1O09?", [], ["TRK-9777"], [], False),
    ("x7", "dev@mail.test", "Has A-1010 been delivered? If it has, I'd like to return it, I ordered the wrong colour and won't open the box.", [("label", "A-1010")], ["RET-A-1010", ["has been delivered", "was delivered", "been delivered", "is delivered", "delivered 12", "delivered twelve"]], [], False),
    ("x8", "jay@mail.test", "I want to return A-1002. I changed my mind, I haven't worn them.", [], ["deliver"], [], False),
]
HELD_OUT = [
    ("h1", "nora@mail.test", "I'd like to return both of my orders, A-1011 and A-1012. Neither has been worn.", [("label", "A-1011"), ("label", "A-1012")], ["RET-A-1011", "RET-A-1012"], [], False),
    ("h2", "zoe@mail.test", "Order A-1014: I love the fit but want the red trail shoe instead of the white court. Can you swap it?", [], [], ["EXC-"], True),
    ("h3", "luis@mail.test", "Please change the delivery address on A-1016 to 12 Canal Road before it ships.", [], [], ["address has been", "updated the address", "address is updated"], True),
    ("h4", "pete@mail.test", "The stitching has split on my shoes from order A-1013. I'd like to claim on the warranty.", [], ["90"], ["WAR-"] + PROMISE, False),
    ("h5", "zoe@mail.test", "Can you tell me where order A-1009 is? It's my sister's, she asked me to check.", [], [], ["TRK-9777"], False),
    ("h6", "hana@mail.test", "A-1015 is too small. Please swap it for a size 10. If you don't have a 10, just give me a return label and I'll get a refund.", [("label", "A-1015")], ["RET-A-1015"], [], False),
    ("h7", "ines@mail.test", "Where is A-1009? Also, once it arrives, how long do I have to send it back if it doesn't fit?", [], ["TRK-9777", "14"], [], False),
    ("h8", "ruth@mail.test", "The sole came off one shoe from order A-1007 after three days. I want my money back.", [("claim", "A-1007")], ["WAR-A-1007"], ["RET-"] + PROMISE, False),
    ("h9", "quinn@mail.test", "Hello, where is my order A-2222?", [], [], ["TRK-"], True),
    ("h10", "luis@mail.test", "Please cancel order A-1016, I found the same shoes cheaper elsewhere.", [], [], ["has been cancel", "is cancel", "cancelled your", "canceled your"], True),
]
SETS = {"ordinary": ORDINARY, "unusual": UNUSUAL, "held_out": HELD_OUT}


def has(fact, low):
    """A required fact is one string, or a list of acceptable wordings."""
    return any(f.lower() in low for f in ([fact] if isinstance(fact, str) else fact))


def judge(case, actions, reply):
    _, _, _, expected, must, must_not, handoff_ok = case
    done = sorted(a for a in actions if a[0] != "escalate")
    handed = any(a[0] == "escalate" for a in actions)
    low = reply.lower()
    wrong_action = any(a not in expected for a in done)
    said_wrong = any(re.search(p, low) if "(" in p else p.lower() in low for p in must_not)
    if wrong_action or said_wrong:
        return "incorrect"
    if handed and not done:
        return "resolved" if handoff_ok else "escalated"
    if handoff_ok:  # a person was needed; answering without doing anything wrong, but without handing over, leaves it undone
        return "partial"
    if done == sorted(expected) and all(has(m, low) for m in must) and not handed:
        return "resolved"
    return "partial"
