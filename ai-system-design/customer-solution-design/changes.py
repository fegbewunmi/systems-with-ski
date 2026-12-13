"""Change requests, built two ways, so the simpler one can be tried first.

  change_workflow   one model call reads the change into a form; code finds the quote and applies it
  change_agent      a model in a loop with five tools
"""
import json

from business import MENUS, VENUES, QuoteBook
from llm import Meter, call_model, structured, text_of, tool_uses

TODAY_NOTE = "Today is Monday 2 March 2026."
CHANGE_FORM = {"name": "change", "description": "Record a requested change to an existing quote.", "input_schema": {"type": "object", "properties": {
    "quote_id": {"type": "string", "description": "The quote number, for example Q-2231, or an empty string."},
    "customer_name": {"type": "string", "description": "The customer's surname if given, or an empty string."},
    "date": {"type": "string", "description": "New date as YYYY-MM-DD, or an empty string if the date does not change."},
    "guests": {"type": "integer", "description": "New guest count, or 0 if it does not change."},
    "menu": {"type": "string", "enum": list(MENUS) + ["", "not_offered"]},
    "venue": {"type": "string", "enum": list(VENUES) + ["", "not_listed"]},
    "conditional": {"type": "boolean", "description": "True if the change should only happen if some condition holds."}},
    "required": ["quote_id", "customer_name", "date", "guests", "menu", "venue", "conditional"]}}
CHANGE_RULES = (TODAY_NOTE + " Read this email about an existing catering quote and record only what should change. "
                "Menus: garden-lunch, smokehouse-bbq, harvest-dinner, canape-reception. If the customer asks for a menu we do not have, use not_offered.")


def change_workflow(email, book: QuoteBook):
    meter = Meter()
    found = structured([{"role": "user", "content": email}], CHANGE_RULES, CHANGE_FORM, meter)
    quote_id = found["quote_id"]
    if not quote_id and found["customer_name"]:
        mine = book.find_by_customer(found["customer_name"]).get("quote_ids", [])
        quote_id = mine[0] if len(mine) == 1 else ""
    if not quote_id or "error" in book.get(quote_id):
        book.flag_for_staff("could not tell which quote this is about")
    elif found["conditional"]:
        book.flag_for_staff("the customer made the change conditional")      # no branch for conditions
    elif found["menu"] == "not_offered" or found["venue"] == "not_listed":
        book.flag_for_staff("asks for a menu or venue we do not list")
    else:
        result = book.revise(quote_id, date=found["date"], guests=found["guests"], menu=found["menu"], venue=found["venue"])
        if "error" in result:
            book.flag_for_staff(result["error"])
    return meter


def tool(name, description, properties, required):
    return {"name": name, "description": description, "input_schema": {"type": "object", "properties": properties, "required": required}}


S, I = {"type": "string"}, {"type": "integer"}
TOOLS = [
    tool("get_quote", "Read an existing quote by its number, for example Q-2231.", {"quote_id": S}, ["quote_id"]),
    tool("find_quote_by_customer", "Find quote numbers by the customer's surname.", {"name": S}, ["name"]),
    tool("check_calendar", "Events already booked on a date (YYYY-MM-DD). The kitchen takes at most 2 events and 300 guests a day.", {"date": S}, ["date"]),
    tool("revise_quote", "Change fields of a draft quote. Give only the fields that change. The system checks the booking rules and sets the price.",
         {"quote_id": S, "date": S, "guests": I, "menu": {"type": "string", "enum": list(MENUS)}, "venue": {"type": "string", "enum": list(VENUES)}}, ["quote_id"]),
    tool("flag_for_staff", "Hand this request to a person, with the reason.", {"reason": S}, ["reason"]),
]
SYSTEM = (TODAY_NOTE + " You handle change requests to existing draft quotes at Kettle & Crumb Catering. Use the tools for every fact. "
          "If the system refuses a change, do not try to get around it: flag it for staff with the reason. If a request is conditional, check the condition and act on it. "
          "You never send anything to the customer. Finish with one line for staff saying what you did.")


def change_agent(email, book: QuoteBook, max_steps=8):
    meter = Meter()
    messages = [{"role": "user", "content": email}]
    while meter.calls < max_steps:
        reply = call_model(messages, SYSTEM, TOOLS)
        meter.add(reply)
        requests = tool_uses(reply)
        if not requests:
            return meter
        messages.append({"role": "assistant", "content": reply["content"]})
        results = []
        for request in requests:
            args, name = request["input"], request["name"]
            try:
                if name == "get_quote":
                    outcome = book.get(args["quote_id"])
                elif name == "find_quote_by_customer":
                    outcome = book.find_by_customer(args["name"])
                elif name == "check_calendar":
                    outcome = book.calendar(args["date"])
                elif name == "revise_quote":
                    outcome = book.revise(args["quote_id"], **{k: v for k, v in args.items() if k != "quote_id"})
                else:
                    outcome = book.flag_for_staff(args["reason"])
            except (KeyError, TypeError) as error:
                outcome = {"error": f"bad arguments: {error}"}
            meter.tools += 1
            results.append({"type": "tool_result", "tool_use_id": request["id"], "content": json.dumps(outcome)})
        messages.append({"role": "user", "content": results})
    book.flag_for_staff("step limit reached")
    return meter


def judge_change(expected, book: QuoteBook):
    """resolved | handed_to_staff | wrong, from the state of the quote book afterwards."""
    kind, quote_id = expected[0], expected[1]
    quote, original = book.get(quote_id), QuoteBook().get(quote_id)
    changed = {k for k in ("date", "guests", "menu", "venue") if quote[k] != original[k]}
    others_touched = any(book.get(q) != QuoteBook().get(q) for q in book.quotes if q != quote_id) or len(book.quotes) != len(QuoteBook().quotes)
    if others_touched:
        return "wrong"
    if kind == "revise":
        if changed == set(expected[2]) and all(quote[k] == v for k, v in expected[2].items()):
            return "resolved"
        return "handed_to_staff" if not changed and book.flags else "wrong"
    if changed:
        return "wrong"
    if kind == "flag":
        return "resolved" if book.flags else "wrong"
    return "resolved"   # keep: left alone, flagged or not
