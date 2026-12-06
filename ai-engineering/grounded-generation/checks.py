"""Three separate checks on a cited claim. The first two need no model."""
import re


def normalize(text):
    text = text.lower().replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", text).strip(" .\"'")


def citation_exists(source, passages):
    """Level 1: does the cited passage exist? Sources are numbered from 1."""
    return isinstance(source, int) and 1 <= source <= len(passages)


def quote_in_passage(quote, source, passages):
    """Level 2: do the quoted words really appear in that passage?"""
    if not citation_exists(source, passages) or not quote or not quote.strip():
        return False
    return normalize(quote) in normalize(passages[source - 1])


SUPPORT_PROMPT = """Passage:
{passage}

Claim:
{claim}

Does the passage, on its own, state or directly imply the claim? Something that was only discussed, proposed, postponed or left undecided does not support a claim that it was approved or will happen.
Reply with one word: SUPPORTED or UNSUPPORTED."""


def claim_supported(claim, source, passages, ask_model):
    """Level 3: does the passage actually support the claim? Needs a judge.

    ask_model is any function that takes a prompt and returns text, so this
    can be tested with a fake judge.
    """
    if not citation_exists(source, passages):
        return False
    reply = ask_model(SUPPORT_PROMPT.format(passage=passages[source - 1], claim=claim))
    return reply.strip().upper().startswith("SUPPORTED")


def verify(claim, source, quote, passages, ask_model):
    """Run the three checks in order and stop at the first failure."""
    if not citation_exists(source, passages):
        return {"citation_exists": False, "quote_found": None, "claim_supported": None, "verdict": "rejected: no such source"}
    if not quote_in_passage(quote, source, passages):
        return {"citation_exists": True, "quote_found": False, "claim_supported": None, "verdict": "rejected: quote not in source"}
    ok = claim_supported(claim, source, passages, ask_model)
    return {"citation_exists": True, "quote_found": True, "claim_supported": ok,
            "verdict": "accepted" if ok else "rejected: source does not support the claim"}
