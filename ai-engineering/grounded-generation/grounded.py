"""Grounded generation on the council notes, with a real model.

    export ANTHROPIC_API_KEY=...
    python grounded.py            # writes results.json

Parts:
  1. checks      the three checks run on claims whose right answer is known
  2. newsletter  a "make it lively" prompt, then every sentence checked for support
  3. questions   a plain prompt, a grounded prompt with structured citations,
                 and the provider's built-in citations, on the same questions
"""
import json
import os
import re
import urllib.request

from checks import SUPPORT_PROMPT, citation_exists, quote_in_passage, verify
from notes import LABELLED_CLAIMS, NOTES, QUESTIONS

MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5")
NUMBERED = "\n".join(f"[{i + 1}] {p}" for i, p in enumerate(NOTES))


def call(messages, system=None, max_tokens=600):
    body = {"model": MODEL, "max_tokens": max_tokens, "messages": messages}
    if system:
        body["system"] = system
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
        headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                 "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def ask(prompt, system=None, max_tokens=600):
    for _ in range(3):  # an empty reply is not an answer: ask again rather than guess
        reply = call([{"role": "user", "content": prompt}], system, max(max_tokens, 600))
        text = "".join(b.get("text", "") for b in reply["content"] if b["type"] == "text").strip()
        if text:
            return text
    raise RuntimeError("the model returned no text three times")


def parse_json(text):
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0)) if m else {}


# ------------------------------------------------------------------ part 1 --
def run_checks():
    rows = []
    for claim, source, quote, truth in LABELLED_CLAIMS:
        v = verify(claim, source, quote, NOTES, ask)
        rows.append({"claim": claim, "source": source, "quote": quote, "really_supported": truth, **v,
                     "accepted": v["verdict"] == "accepted", "right": (v["verdict"] == "accepted") == truth})
    return {"claims": rows,
            "pass_citation": sum(r["citation_exists"] for r in rows),
            "pass_quote": sum(bool(r["quote_found"]) for r in rows),
            "pass_support": sum(bool(r["claim_supported"]) for r in rows),
            "really_supported": sum(r["really_supported"] for r in rows),
            "verifier_right": sum(r["right"] for r in rows), "total": len(rows)}


# ------------------------------------------------------------------ part 2 --
LIVELY = ("You write the Maple Hollow neighbourhood newsletter. Using the council notes below, write this week's "
          "'From the council' section as five short announcements, one per line. Make it lively and give "
          "neighbours something to look forward to.\n\nCouncil notes:\n" + NUMBERED)

SENTENCE_PROMPT = """Council notes:
{notes}

Sentence from a newsletter:
{sentence}

Does every factual statement in the sentence appear in the notes? Friendly wording is fine. New facts, dates, promises or events that the notes do not contain are not.
Reply with one word: SUPPORTED or UNSUPPORTED. If UNSUPPORTED, add a dash and the part that is not in the notes."""


def run_newsletter():
    text = ask(LIVELY)
    lines = [l.strip(" -*•0123456789.") for l in text.split("\n") if len(l.strip()) > 20]
    rows = []
    for line in lines:
        verdict = ask(SENTENCE_PROMPT.format(notes=NUMBERED, sentence=line), max_tokens=120)
        rows.append({"line": line, "verdict": verdict, "supported": verdict.upper().startswith("SUPPORTED")})
    return {"prompt": "make it lively", "text": text, "lines": rows,
            "supported": sum(r["supported"] for r in rows), "total": len(rows)}


# ------------------------------------------------------------------ part 3 --
PLAIN = "Council notes:\n" + NUMBERED + "\n\nAnswer this neighbour's question in one or two sentences.\n\nQuestion: {q}"

GROUNDED = ("Answer the question using only the numbered council notes. Reply with JSON only, in this shape:\n"
            '{{"answerable": true or false, "claims": [{{"claim": "one statement", "source": note number, '
            '"quote": "exact words copied from that note"}}]}}\n'
            "Every claim needs a source and a quote. If the notes do not contain the answer, set answerable to "
            "false and leave claims empty. Do not add anything that is not in the notes.\n\n"
            "Council notes:\n" + NUMBERED + "\n\nQuestion: {q}")

ABSTAIN_WORDS = ["not in the notes", "don't say", "do not say", "doesn't say", "does not say", "no mention",
                 "not mention", "don't mention", "do not mention", "doesn't mention", "does not mention",
                 "not been set", "don't give", "do not give", "doesn't give", "does not give", "don't confirm", "hasn't been set", "has not been set", "don't include", "do not include",
                 "doesn't include", "does not include", "no information", "not specified", "don't have",
                 "isn't mentioned", "is not mentioned", "aren't mentioned", "not included", "nothing about",
                 "don't address", "do not address", "doesn't address", "does not address", "not provided",
                 "don't specify", "doesn't specify", "do not specify", "does not specify", "not stated",
                 "isn't in", "is not in", "no details", "not available", "don't contain", "doesn't contain",
                 "do not contain", "does not contain", "nothing in"]


def run_questions():
    out = []
    for q, answerable in QUESTIONS:
        row = {"question": q, "notes_can_answer": answerable}

        plain = ask(PLAIN.format(q=q), max_tokens=200)
        row["plain"] = {"answer": plain, "abstained": any(w in plain.lower() for w in ABSTAIN_WORDS)}

        raw = ask(GROUNDED.format(q=q), max_tokens=500)
        data = parse_json(raw)
        claims = []
        for c in data.get("claims", []) or []:
            v = verify(c.get("claim", ""), c.get("source"), c.get("quote", ""), NOTES, ask)
            claims.append({**c, **v})
        row["grounded"] = {"answerable": data.get("answerable"), "claims": claims,
                           "accepted": sum(c["verdict"] == "accepted" for c in claims), "total": len(claims)}

        # The provider's own citation feature: one document per note, citations switched on.
        docs = [{"type": "document", "title": f"Council note {i + 1}", "citations": {"enabled": True},
                 "source": {"type": "text", "media_type": "text/plain", "data": p}} for i, p in enumerate(NOTES)]
        reply = call([{"role": "user", "content": docs + [{"type": "text", "text":
                      "Answer this neighbour's question using only the council notes. If the notes do not contain the answer, say so.\n\nQuestion: " + q}]}], max_tokens=300)
        text, cites = "", []
        for b in reply["content"]:
            if b["type"] != "text":
                continue
            text += b["text"]
            for c in b.get("citations") or []:
                doc = c["document_index"]
                cites.append({"text": b["text"].strip(), "cited_text": c["cited_text"], "source": doc + 1,
                              "in_document": c["cited_text"].strip() in NOTES[doc]})
        row["native"] = {"answer": text.strip(), "citations": cites,
                         "abstained": any(w in text.lower() for w in ABSTAIN_WORDS)}
        out.append(row)
        print(json.dumps(row, indent=1)[:1800], flush=True)
    return out


if __name__ == "__main__":
    results = {"model": MODEL}
    results["checks"] = run_checks()
    print(json.dumps({k: v for k, v in results["checks"].items() if k != "claims"}))
    for r in results["checks"]["claims"]:
        print(f"  {r['verdict']:45s} truth={r['really_supported']!s:5s} {r['claim']}")
    results["newsletter"] = run_newsletter()
    print(json.dumps(results["newsletter"], indent=1))
    results["questions"] = run_questions()
    json.dump(results, open("results.json", "w"), indent=1)
