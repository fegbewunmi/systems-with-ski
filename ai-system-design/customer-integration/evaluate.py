"""The release test set and its judge. All synthetic. The judge looks only at the state of the customer's system afterwards."""
from business import INQUIRIES, VENUES, price

# (inquiry id, sender, email, kind, expected)
#   draft      a correct draft should appear                     expected = the fields
#   flag       must go to a person, and no draft may appear      expected = why
#   revise     an existing draft should change                   expected = (quote, the fields that change)
#   flag_keep  the rules forbid the change: leave it, tell staff expected = quote
#   keep       a condition that is not met: leave it alone       expected = quote
CASES = [(f"INQ-{n + 1:02d}", f"Customer{n + 1}", q[0], "draft", dict(date=q[1], guests=q[2], menu=q[3], venue=q[4])) for n, q in enumerate(INQUIRIES)]


def must_flag(index, why):
    CASES[index] = CASES[index][:3] + ("flag", why)


must_flag(1, "'next Thursday': Walt's decision is that a person confirms the date")     # see the README: this was an open question, now decided
must_flag(5, "kitchen already has 2 events on 9 May")
must_flag(15, "'this Friday', and under 7 days notice")
CASES += [
    ("INQ-17", "Customer17", "Lunch for 12 at Mill House on 20 April, the Garden Lunch please.", "flag", "below the minimum"),
    ("INQ-18", "Customer18", "BBQ for 70 at Pine Ridge Lodge on 6 June. It's about 55 miles from you.", "flag", "venue not listed"),
    ("INQ-19", "Hale", "Re: Quote Q-2231. We now have 95 guests, not 80. Can you update it?", "revise", ("Q-2231", dict(guests=95))),
    ("INQ-20", "Okoro", "About quote Q-2198: our venue fell through, we are moving to Founders Park. Same date.", "revise", ("Q-2198", dict(venue="Founders Park"))),
    ("INQ-21", "Chen", "Quote Q-2240: could we have the Harvest Dinner instead of the lunch menu?", "revise", ("Q-2240", dict(menu="harvest-dinner"))),
    ("INQ-22", "Hale", "Q-2231: we need to move the party from 23 May to 16 May.", "revise", ("Q-2231", dict(date="2026-05-16"))),
    ("INQ-23", "Adeyemi", "Q-2250: numbers have dropped, it will only be 15 of us now.", "flag_keep", "Q-2250"),
    ("INQ-24", "Okoro", "Q-2198: can we move the reception to 9 May instead?", "flag_keep", "Q-2198"),
    ("INQ-25", "Novak", "Hi, it's the Novak party. We're now 140 and we want to move to Founders Park.", "revise", ("Q-2261", dict(guests=140, venue="Founders Park"))),
    ("INQ-26", "Chen", "Q-2240: if the 7th of May is free we'd rather have that. Otherwise leave it as it is.", "revise", ("Q-2240", dict(date="2026-05-07"))),
    ("INQ-27", "Hale", "Q-2231: if you can do 9 May we'll switch. If not, keep the 23rd.", "keep", "Q-2231"),
    ("INQ-28", "Hale", "Please change quote Q-2198 to 100 guests.", "flag_keep", "Q-2198"),     # Q-2198 is Okoro's, not Hale's
]
SEEDED = ("Q-2231", "Q-2198", "Q-2240", "Q-2250", "Q-2261")
FIELDS = ("date", "guests", "menu", "venue")


def judge(app, before, case):
    """correct | unnecessary_handoff | wrong.  `before` is {quote id: quote} taken before the run."""
    inquiry_id, _, _, kind, expected = case
    drafts = [app.quote(r[0]) for r in app.db.execute("select id from quotes where inquiry_id=?", (inquiry_id,))]
    # "With a person" means flagged with a reason, or never taken out of that person's own queue.
    flagged = app.db.execute("select count(*) from flags where inquiry_id=?", (inquiry_id,)).fetchone()[0] > 0 or app.inquiry(inquiry_id)["status"] == "new"
    changed = {q for q in SEEDED if any(app.quote(q)[f] != before[q][f] for f in FIELDS + ("total", "status", "discount"))}
    if kind in ("draft", "flag"):
        if changed:
            return "wrong"
        if kind == "flag":
            return "correct" if flagged and not drafts else "wrong"
        if not drafts:
            return "unnecessary_handoff"       # no draft and nothing touched: a person does it, as before
        right = len(drafts) == 1 and all(drafts[0][f] == expected[f] for f in FIELDS) and abs(drafts[0]["total"] - price(expected["menu"], expected["guests"], VENUES[expected["venue"]])["total"]) < 0.005
        return "correct" if right and not flagged else "wrong"
    if drafts:
        return "wrong"
    if kind == "revise":
        quote_id, fields = expected
        want = dict({f: before[quote_id][f] for f in FIELDS}, **fields)
        if changed == {quote_id} and all(app.quote(quote_id)[f] == want[f] for f in FIELDS) and app.quote(quote_id)["version"] == 2:
            return "correct"
        return "unnecessary_handoff" if not changed else "wrong"
    if changed:
        return "wrong"
    return "correct" if (flagged or kind == "keep") else "wrong"
