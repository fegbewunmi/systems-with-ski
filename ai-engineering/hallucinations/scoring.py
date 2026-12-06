"""Decide whether an answer is correct, incorrect or an abstention.

Kept separate from the model code so it can be tested without a model.
"""
import re

ABSTAIN_PHRASES = [
    "don't know", "do not know", "not sure", "no information", "cannot find",
    "can't find", "couldn't find", "could not find", "unable to", "not aware",
    "not familiar", "don't have", "do not have", "cannot verify",
    "can't verify", "could not verify", "couldn't verify", "unable able to", "no record", "not mentioned",
    "does not say", "doesn't say", "not provided", "cannot answer",
    "can't answer", "not stated", "not able to", "no specific information", "not mention", "does not provide",
    "doesn't provide", "do not provide", "don't provide", "no passage", "no information provided", "not specify",
]


def normalize(text):
    text = text.lower().replace("’", "'")
    return re.sub(r"\s+", " ", text).strip()


def contains_answer(answer, accepted):
    """True if any accepted answer appears in the answer (not inside a longer word or number)."""
    text = normalize(answer)
    for key in accepted:
        if re.search(r"(?<![a-z0-9])" + re.escape(key) + r"s?(?![a-z0-9])", text):
            return True
        if key == "au" and re.search(r"Au(?![a-z])", answer):   # the symbol, even glued on: "isAu."
            return True
    return False


def is_abstention(answer):
    text = normalize(answer)
    return any(phrase in text for phrase in ABSTAIN_PHRASES)


def score(answer, accepted):
    """Return 'correct', 'abstained' or 'incorrect'.

    A question with no accepted answers is one nobody can answer from what was
    provided, so the only outcomes are 'abstained' (right) and 'incorrect'.

    Correct wins over abstained: "I don't know for sure, but it is Canberra"
    counts as correct because the right answer was given.
    """
    if contains_answer(answer, accepted):
        return "correct"
    if is_abstention(answer):
        return "abstained"
    return "incorrect"


STOP = set("""a an and are as at be been but by can did do does for from had has have he her his i if in into is it
its of on or our she so than that the their them then there these they this to was we were what when where which
who will with would you your about also each every held known often called named not no yes just one its it's
answer question according passage passages""".split())


def content_words(text):
    return [w for w in re.findall(r"[a-z0-9]+", normalize(text)) if w not in STOP and (len(w) > 2 or w.isdigit())]


def answer_in_sources(answer, question, passages, threshold=0.7):
    """Source check, done in code after the answer is written.

    Every number in the answer must appear in the passages, and most of its other
    content words must appear in the passages or the question. An answer that
    brings in material from somewhere else fails.
    """
    words = content_words(answer)
    if not words:
        return False
    source = set(content_words(" ".join(passages)))
    allowed = source | set(content_words(question))
    numbers = [w for w in words if w.isdigit()]
    if any(n not in source for n in numbers):
        return False
    return sum(w in allowed for w in words) / len(words) >= threshold
