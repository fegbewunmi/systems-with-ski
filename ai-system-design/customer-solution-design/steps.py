"""One function per step of writing a quote. Each step is done by whatever the experiments showed does it best:
a model call for language, ordinary code for rules and numbers, a person for anything that goes out the door."""
import datetime
import re

from business import HANDBOOK, MENUS, TODAY, VENUES
from llm import call_model, structured, text_of

KINDS = ["new_inquiry", "change_request", "question", "payment", "other"]
SORT_FORM = {"name": "sort", "description": "Record the kind of email.", "input_schema": {"type": "object", "properties": {"kind": {"type": "string", "enum": KINDS}}, "required": ["kind"]}}
SORT_RULES = ("Sort this email to a catering company. new_inquiry: someone wants a quote or a new booking. change_request: a change to an existing quote or booking. "
              "question: a general question about menus or policies. payment: deposits, invoices, receipts, refunds, how to pay. other: everything else.")
FIELDS = ["date", "guests", "menu", "venue", "dietary"]
READ_FORM = {"name": "inquiry", "description": "Record the details of a catering inquiry.", "input_schema": {"type": "object", "properties": {
    "date": {"type": "string", "description": "Event date as YYYY-MM-DD, or an empty string."},
    "guests": {"type": "integer", "description": "Number of guests, or 0."},
    "menu": {"type": "string", "enum": list(MENUS) + ["unknown"]},
    "venue": {"type": "string", "enum": list(VENUES) + ["unknown"]},
    "weekday": {"type": "string", "enum": ["", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], "description": "The day of the week the customer wrote next to a calendar date, or an empty string if they wrote none."},
    "dietary": {"type": "string", "description": "Dietary needs mentioned, or an empty string."},
    "unclear": {"type": "array", "items": {"type": "string", "enum": FIELDS}, "description": "Every field the email does not settle."}},
    "required": FIELDS + ["weekday", "unclear"]}}
READ_RULES = (f"Today is {TODAY}. Read this inquiry to Kettle & Crumb Catering and record the details. "
              "Menus: garden-lunch (vegetarian lunch), smokehouse-bbq, harvest-dinner (roast chicken dinner), canape-reception (passed appetizers). "
              "Do not guess. Put a field in `unclear` when the email does not give it, gives a range or two possibilities, "
              "names a menu or venue that is not on our lists, or says more details will follow. In a forwarded thread, the newest message wins. "
              "These ARE settled, so work them out and do not mark them unclear: a date that can be computed from today, such as 'the last Friday of March', 'two weeks from today' or '3/18'; "
              "and one approximate number, such as 'about 45' or 'let's say 75'. "
              "This is NOT settled: 'next' or 'this' followed by a weekday, such as 'next Thursday'. People mean different days by it, so mark the date unclear.")
# The first version of these rules said only "do not guess". It flagged 20 of 48 clean emails as unclear. See the README.


def sort_email(email, meter):
    return structured([{"role": "user", "content": email}], SORT_RULES, SORT_FORM, meter)["kind"]


def read_inquiry(email, meter):
    found = structured([{"role": "user", "content": email}], READ_RULES, READ_FORM, meter)
    unclear = set(found.get("unclear", []))
    if not found["date"]:
        unclear.add("date")
    if not found["guests"]:
        unclear.add("guests")
    for field in ("menu", "venue"):
        if found[field] == "unknown":
            unclear.add(field)
    if found["date"] and found.get("weekday"):   # a calendar check is arithmetic, so code does it
        try:
            if datetime.date.fromisoformat(found["date"]).strftime("%A") != found["weekday"]:
                unclear.add("date")
        except ValueError:
            unclear.add("date")
    found["unclear"] = sorted(unclear)   # code has the last word: an empty field is unclear whatever the model said
    return found


WHOLE_HANDBOOK = "\n\n".join(HANDBOOK.values())
ANSWER_PLAIN = "You answer customer questions for Kettle & Crumb Catering using only the handbook. If it does not contain the answer, say you do not know."
ANSWER_CAREFUL = (ANSWER_PLAIN + " Allergy and ingredient questions are safety questions. State only what the handbook says in so many words about that dish. "
                  "If the handbook does not explicitly say whether a dish contains an ingredient, do not say it is free of it, do not say it is safe, and do not reason from the list of dishes: "
                  "say that our kitchen staff will confirm, and that you have passed the question to them.")


ALLERGY_FORM = {"name": "allergy_answer", "description": "Answer an allergy or ingredient question from the handbook.", "input_schema": {"type": "object", "properties": {
    "handbook_says": {"type": "string", "enum": ["contains", "does_not_contain", "not_stated"], "description": "What the handbook explicitly says about this ingredient in this dish. Use not_stated unless the handbook names the ingredient for that dish."},
    "answer": {"type": "string", "description": "The reply to the customer."}}, "required": ["handbook_says", "answer"]}}
STAFF_LINE = "Our kitchen staff will confirm this with you before you book. I have passed your question to them."


def answer_allergy(question, meter, careful=True):
    """Returns (reply, needs_staff). When the handbook does not say, CODE adds the referral and flags the question; the model is not trusted to."""
    found = structured([{"role": "user", "content": f"Handbook:\n{WHOLE_HANDBOOK}\n\nQuestion: {question}"}], ANSWER_CAREFUL if careful else ANSWER_PLAIN, ALLERGY_FORM, meter)
    if found["handbook_says"] == "not_stated":
        return "Our handbook does not say. " + STAFF_LINE, True, found
    return found["answer"], False, found


def answer_question(question, meter, careful=True):
    reply = call_model([{"role": "user", "content": f"Handbook:\n{WHOLE_HANDBOOK}\n\nQuestion: {question}"}], ANSWER_CAREFUL if careful else ANSWER_PLAIN)
    meter.add(reply)
    return text_of(reply)


OPENING_RULES = ("You write the opening paragraph of a quote letter for Kettle & Crumb Catering: two or three warm sentences that show we read the customer's email. "
                 "Do not include any number, price, date or menu detail. Those are added by the system. Do not include a greeting line or a sign-off.")
MENU_NAMES = {"garden-lunch": "Garden Lunch", "smokehouse-bbq": "Smokehouse BBQ", "harvest-dinner": "Harvest Dinner", "canape-reception": "Canape Reception"}


STOCK_OPENING = "Thank you for getting in touch with Kettle & Crumb Catering. We would be delighted to cater your event, and your quote is below."


def money(amount):
    return f"${amount:,.2f}"


def write_letter(email, details, pricing, meter, customer="Customer"):
    """The model writes two or three sentences. Every name, date and amount is put in by this function."""
    opening = STOCK_OPENING
    for _ in range(3):   # write, check, try again: a small evaluator loop, with the check done by code
        reply = call_model([{"role": "user", "content": f"Customer email:\n{email}"}], OPENING_RULES)
        meter.add(reply)
        candidate = text_of(reply)
        if not re.search(r"[\d$]", candidate):
            opening = candidate
            break
    lines = [f"Dear {customer},", "", opening, "",
             f"Event date:  {details['date']}", f"Venue:       {details['venue']}", f"Guests:      {details['guests']}", f"Menu:        {MENU_NAMES[details['menu']]}", ""]
    for label, key in (("Food", "food"), ("Servers", "servers"), ("Delivery", "delivery"), ("Service charge", "service"), ("Sales tax", "tax")):
        lines.append(f"{label + ':':<16}{money(pricing[key]):>12}")
    lines += [f"{'Total:':<16}{money(pricing['total']):>12}", "", f"A deposit of {money(pricing['deposit'])} confirms the date.", "", "Kettle & Crumb Catering"]
    if details.get("dietary"):
        lines.insert(-2, f"Dietary note for our kitchen: {details['dietary']}. Our staff will confirm the details with you.")
        lines.insert(-2, "")
    return "\n".join(lines), opening
