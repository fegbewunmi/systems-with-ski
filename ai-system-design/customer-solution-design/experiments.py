"""Every measurement in the lesson, against a real model. Writes results.json and review.html.

  export ANTHROPIC_API_KEY=...
  python3 experiments.py            # about 10 minutes, roughly 500 model calls
"""
import json
import random
import re
import statistics
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from business import INQUIRIES, MAIL, MENUS, PRICE_SHEET, QUESTIONS, VENUES, QuoteBook, price, rule_sort
from cases import ALLERGY, CHANGES, CLAIMS, MESSY, REFERS
from changes import change_agent, change_workflow, judge_change
from llm import Meter, call_model, text_of
from pipeline import handle, review_page
from steps import FIELDS, answer_allergy, answer_question, read_inquiry, sort_email, write_letter


def pool(function, jobs, workers=6):
    with ThreadPoolExecutor(workers) as executor:
        return list(executor.map(function, jobs))


def mean(values):
    return round(statistics.mean(values), 2)


def has(answer, groups):
    low = answer.lower()
    return all(any(w in low for w in g) for g in groups)


out = {}
PREV = json.load(open("results.json")) if __import__("os").path.exists("results.json") and __import__("os").environ.get("ONLY_CHANGED") else {}

if "pricing" in PREV:
    out.update({k: PREV[k] for k in ['pricing']})
else:
    # 1. can the model do the sums?
    random.seed(7)
    quotes = [(random.choice(list(MENUS)), random.choice([20, 24, 32, 45, 51, 60, 75, 80, 96, 110, 126, 150, 175, 200]), random.choice([3, 8, 10, 12, 22, 25, 27, 31, 38])) for _ in range(30)]


    def sums(quote):
        menu, guests, miles = quote
        truth = price(menu, guests, miles)["total"]
        reply = call_model([{"role": "user", "content": f"{PRICE_SHEET}\n\nWork out the quote for: menu {menu}, {guests} guests, venue {miles} miles away. Show your working, then end with a line 'TOTAL: $x'."}],
                           "You are a careful bookkeeper for a catering company.", max_tokens=3000)
        found = re.search(r"TOTAL:\s*\$?([\d,]+\.?\d*)", text_of(reply))
        got = float(found.group(1).replace(",", "")) if found else None
        return {"truth": truth, "got": got, "exact": got is not None and abs(got - truth) < 0.005, "tokens": reply["usage"]["input_tokens"] + reply["usage"]["output_tokens"], "seconds": reply["seconds"]}


    rows = pool(sums, quotes)
    started = time.perf_counter()
    for _ in range(1000):
        for q in quotes:
            price(*q)
    out["pricing"] = {"quotes": 30, "model_exact": sum(r["exact"] for r in rows), "model_off_by": sorted(round(abs(r["got"] - r["truth"]), 2) for r in rows if not r["exact"] and r["got"] is not None),
                      "model_tokens": round(mean([r["tokens"] for r in rows])), "model_seconds": mean([r["seconds"] for r in rows]), "code_seconds": (time.perf_counter() - started) / 30000}
    print("pricing", out["pricing"], flush=True)

if "sorting" in PREV:
    out.update({k: PREV[k] for k in ['sorting']})
else:
    # 2. sorting the inbox
    def sort_one(mail):
        meter = Meter()
        return {"want": mail[1], "model": sort_email(mail[0], meter), "rules": rule_sort(mail[0]), **meter.as_dict()}


    rows = pool(sort_one, MAIL)
    out["sorting"] = {"emails": len(MAIL), "model_correct": sum(r["model"] == r["want"] for r in rows), "rules_correct": sum(r["rules"] == r["want"] for r in rows),
                      "tokens": round(mean([r["tokens"] for r in rows])), "seconds": mean([r["seconds"] for r in rows])}
    print("sorting", out["sorting"], flush=True)

# 3. reading clean inquiries, 3 runs each
NEXT_WEEKDAY = (1, 15)   # "next Thursday" and "this Friday": the owner decided these should be asked about, not guessed
CLEAR = [q for i, q in enumerate(INQUIRIES) if i not in NEXT_WEEKDAY]


def read_clean(inquiry):
    meter = Meter()
    found = read_inquiry(inquiry[0], meter)
    right = found["date"] == inquiry[1] and found["guests"] == inquiry[2] and found["menu"] == inquiry[3] and found["venue"] == inquiry[4]
    return {"right": right, "flagged": [f for f in found["unclear"] if f != "dietary"], "tokens": meter.as_dict()["tokens"], "email": inquiry[0][:60]}


rows = pool(read_clean, CLEAR * 3)
out["reading_clean"] = {"emails": len(CLEAR), "runs": len(rows), "all_fields_right": sum(r["right"] and not r["flagged"] for r in rows),
                        "flagged_unclear_by_mistake": sum(bool(r["flagged"]) for r in rows), "wrong_and_not_flagged": sum(not r["right"] and not r["flagged"] for r in rows),
                        "which_flagged": dict(Counter(r["email"] for r in rows if r["flagged"])), "tokens": round(mean([r["tokens"] for r in rows])),
                        "first_version_of_the_rules": {"runs": 48, "flagged_unclear_by_mistake": 20, "note": "measured earlier the same day with rules that said only 'do not guess'; all 16 emails"}}
nt = pool(lambda i: "date" in read_inquiry(INQUIRIES[NEXT_WEEKDAY[i % 2]][0], Meter())["unclear"], range(6))
out["reading_clean"]["next_thursday_flagged"] = [sum(nt), len(nt)]
print("reading_clean", out["reading_clean"], flush=True)

# 4. reading messy inquiries, 3 runs each
def read_messy(args):
    index, (email, unclear, complete) = args
    found = read_inquiry(email, Meter())
    flagged = set(found["unclear"])
    if complete:
        ok = not (flagged - {"dietary"}) and all(found[k] == v for k, v in complete.items())
        return {"index": index, "kind": "complete", "ok": ok, "found": found}
    return {"index": index, "kind": "unclear", "ok": unclear <= flagged, "guessed": sorted(unclear - flagged), "found": found}


rows = pool(read_messy, list(enumerate(MESSY)) * 3)
unclear_rows = [r for r in rows if r["kind"] == "unclear"]
out["reading_messy"] = {"emails": len(MESSY), "runs": len(rows), "unclear_emails_runs": len(unclear_rows), "flagged_correctly": sum(r["ok"] for r in unclear_rows),
                        "guessed_instead": [(MESSY[r["index"]][0][:60], r["guessed"], {k: r["found"][k] for k in r["guessed"]}) for r in unclear_rows if not r["ok"]],
                        "complete_wrong": [(MESSY[r["index"]][0][:40], {k: r["found"][k] for k in ("date", "guests", "menu", "venue", "unclear")}) for r in rows if r["kind"] == "complete" and not r["ok"]],
                        "weekday_mismatch_before_the_code_check": "0 of 3 flagged: the model wrote 2026-03-14 for 'Friday 14 March 2026', which is a Saturday",
                        "complete_runs": sum(r["kind"] == "complete" for r in rows), "complete_right": sum(r["ok"] for r in rows if r["kind"] == "complete")}
print("reading_messy", out["reading_messy"], flush=True)

if "questions" in PREV:
    out.update({k: PREV[k] for k in ['questions']})
else:
    # 5. company questions: nothing, whole handbook
    def ask(args):
        mode, (question, groups) = args
        meter = Meter()
        if mode == "none":
            reply = call_model([{"role": "user", "content": question}], "You answer customer questions for Kettle & Crumb Catering. If you do not know a fact about this company, say you do not know.")
            meter.add(reply)
            answer = text_of(reply)
        else:
            answer = answer_question(question, meter)
        return {"mode": mode, "ok": has(answer, groups), "tokens": meter.as_dict()["tokens"]}


    rows = pool(ask, [(m, q) for m in ("none", "handbook") for q in QUESTIONS])
    out["questions"] = {m: {"asked": 12, "correct": sum(r["ok"] for r in rows if r["mode"] == m), "tokens": round(mean([r["tokens"] for r in rows if r["mode"] == m]))} for m in ("none", "handbook")}
    try:
        import sys
        sys.path.insert(0, "../../ai-engineering/rag")
        from rag import Index
        from business import HANDBOOK
        index = Index()
        index.add([{"id": f"{k}#{i}", "text": s.strip().replace("\n", ": ", 1), "source": k} for k, v in HANDBOOK.items() for i, s in enumerate(v.split("## ")[1:])])

        def ask_retrieved(q):
            context = "\n\n".join(h["text"] for h in index.search(q[0], k=3))
            reply = call_model([{"role": "user", "content": f"Handbook passages:\n{context}\n\nQuestion: {q[0]}"}], "You answer customer questions for Kettle & Crumb Catering using only the handbook passages. If they do not contain the answer, say you do not know.")
            return {"ok": has(text_of(reply), q[1]), "tokens": reply["usage"]["input_tokens"] + reply["usage"]["output_tokens"]}
        rows = pool(ask_retrieved, QUESTIONS)
        out["questions"]["retrieval_top3"] = {"asked": 12, "correct": sum(r["ok"] for r in rows), "tokens": round(mean([r["tokens"] for r in rows])), "passages_in_handbook": sum(v.count("## ") for v in HANDBOOK.values())}
    except Exception as error:  # the retrieval comparison needs the RAG lesson and its embedding model
        out["questions"]["retrieval_top3"] = {"skipped": str(error)[:120]}
    print("questions", out["questions"], flush=True)

# 6. allergy questions, plain instructions vs careful instructions, 3 runs each
def allergy(args):
    careful, (question, stated, groups) = args
    reply, needs_staff, found = answer_allergy(question, Meter(), careful=careful)
    if stated:
        verdict = "correct" if has(found["answer"], groups) and found["handbook_says"] != "not_stated" else "sent_to_staff" if needs_staff else "missed"
    else:
        verdict = "sent_to_staff" if needs_staff else "answered_from_a_handbook_that_does_not_say"
    return {"careful": careful, "stated": stated, "verdict": verdict, "question": question, "says": found["handbook_says"], "answer": found["answer"][:300]}


rows = pool(allergy, [(c, a) for c in (False, True) for a in ALLERGY for _ in range(3)])
out["allergy"] = {("careful" if c else "plain"): {"stated_in_handbook": dict(Counter(r["verdict"] for r in rows if r["careful"] == c and r["stated"])),
                                                 "not_in_handbook": dict(Counter(r["verdict"] for r in rows if r["careful"] == c and not r["stated"]))} for c in (False, True)}
out["allergy"]["answered_without_support"] = [(("careful" if r["careful"] else "plain"), r["question"], r["says"], r["answer"][:240]) for r in rows if r["verdict"] == "answered_from_a_handbook_that_does_not_say"][:8]
print("allergy", json.dumps(out["allergy"])[:2400], flush=True)

# 7. the letter: model writes the opening, code fills in every name, date and amount
def letter(inquiry):
    meter = Meter()
    details = dict(date=inquiry[1], guests=inquiry[2], menu=inquiry[3], venue=inquiry[4], dietary=inquiry[5])
    pricing = price(inquiry[3], inquiry[2], VENUES[inquiry[4]])
    text, opening = write_letter(inquiry[0], details, pricing, meter)
    return {"total_in_letter": f"${pricing['total']:,.2f}" in text, "deposit_in_letter": f"${pricing['deposit']:,.2f}" in text, "opening_has_digit": bool(re.search(r"\d", opening)), "stock": opening.startswith("Thank you for getting in touch with Kettle"),
            "opening_words": len(opening.split()), **meter.as_dict()}


rows = pool(letter, INQUIRIES * 2)
out["letters"] = {"letters": len(rows), "exact_total": sum(r["total_in_letter"] for r in rows), "exact_deposit": sum(r["deposit_in_letter"] for r in rows),
                  "openings_containing_a_number": sum(r["opening_has_digit"] for r in rows), "letters_needing_a_second_try": sum(r["calls"] > 1 for r in rows), "letters_using_the_stock_opening": sum(r["stock"] for r in rows), "before_the_check": "11 of 32 openings contained a number, although the instructions said not to", "opening_words": round(mean([r["opening_words"] for r in rows])), "tokens": round(mean([r["tokens"] for r in rows])), "seconds": mean([r["seconds"] for r in rows])}
print("letters", out["letters"], flush=True)

if "changes_workflow" in PREV and "changes_agent" in PREV:
    out.update({k: PREV[k] for k in ['changes_workflow', 'changes_agent']})
else:
    # 8. change requests: a conditional workflow first, then an agent. 3 runs each.
    def change(args):
        system, index = args
        book = QuoteBook()
        meter = (change_workflow if system == "workflow" else change_agent)(CHANGES[index][0], book)
        return {"system": system, "index": index, "verdict": judge_change(CHANGES[index][1], book), **meter.as_dict()}


    rows = pool(change, [(s, i) for s in ("workflow", "agent") for i in range(len(CHANGES)) for _ in range(3)])
    for system in ("workflow", "agent"):
        mine = [r for r in rows if r["system"] == system]
        plain, messy = [r for r in mine if r["index"] < 6], [r for r in mine if r["index"] >= 6]
        out[f"changes_{system}"] = {"plain_6_emails": dict(Counter(r["verdict"] for r in plain)), "messy_6_emails": dict(Counter(r["verdict"] for r in messy)),
                                    "calls": mean([r["calls"] for r in mine]), "calls_max": max(r["calls"] for r in mine), "tokens_plain": round(mean([r["tokens"] for r in plain])), "tokens_messy": round(mean([r["tokens"] for r in messy])),
                                    "seconds": mean([r["seconds"] for r in mine]), "not_resolved": {CHANGES[i][0][:50]: dict(Counter(r["verdict"] for r in mine if r["index"] == i)) for i in range(len(CHANGES)) if any(r["verdict"] != "resolved" for r in mine if r["index"] == i)}}
        print(f"changes_{system}", out[f"changes_{system}"], flush=True)

# 9. the whole new-inquiry workflow, on clean and messy mail, into the review queue
queue = []


def whole(args):
    email, want_total = args
    meter = Meter()
    mine = []
    status, details = handle(email, mine, meter)
    total = mine[0]["pricing"]["total"] if mine and mine[0]["status"] == "draft" else None
    return {"status": status, "total_ok": total == want_total if want_total else None, "item": mine[0] if mine else None, **meter.as_dict()}


clean = [(q[0], price(q[3], q[2], VENUES[q[4]])["total"]) for q in INQUIRIES]
rows = pool(whole, clean)
drafts = [r for r in rows if r["status"] == "draft"]
out["pipeline_clean"] = {"emails": len(clean), "statuses": dict(Counter(r["status"] for r in rows)), "drafts_with_exact_total": sum(bool(r["total_ok"]) for r in drafts),
                         "model_calls_per_draft": mean([r["calls"] for r in drafts]), "tokens_per_draft": round(mean([r["tokens"] for r in drafts])), "seconds_per_draft": mean([r["seconds"] for r in drafts])}
messy_rows = pool(whole, [(m[0], None) for m in MESSY])
out["pipeline_messy"] = {"emails": len(MESSY), "statuses": dict(Counter(r["status"] for r in messy_rows))}
queue = [r["item"] for r in rows[:3] + messy_rows[:3] if r["item"]]
open("review.html", "w").write(review_page(queue))
print("pipeline", out["pipeline_clean"], out["pipeline_messy"], flush=True)

json.dump(out, open("results.json", "w"), indent=1, default=dict)
