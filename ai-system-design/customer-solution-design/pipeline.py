"""The workflow for a new inquiry, end to end. The order of the steps is written here, in code.

    email -> sort (model) -> read (model) -> rules + price (the customer's code) -> letter (model + template) -> review queue (a person)
"""
import html

from business import VENUES, check_booking, price
from llm import Meter
from steps import read_inquiry, sort_email, write_letter


def handle(email, queue, meter=None, customer="Customer"):
    """Returns ('draft' | 'needs_staff' | 'not_an_inquiry', detail). Nothing is ever sent from here."""
    meter = meter or Meter()
    kind = sort_email(email, meter)
    if kind != "new_inquiry":
        return "not_an_inquiry", kind
    details = read_inquiry(email, meter)
    missing = [f for f in details["unclear"] if f != "dietary"]
    if missing:
        queue.append({"status": "needs_staff", "email": email, "reason": "the email does not settle: " + ", ".join(missing)})
        return "needs_staff", details
    problem = check_booking(details["date"], details["guests"], details["menu"], details["venue"])
    if problem:
        queue.append({"status": "needs_staff", "email": email, "reason": problem})
        return "needs_staff", details
    pricing = price(details["menu"], details["guests"], VENUES[details["venue"]])
    letter, _ = write_letter(email, details, pricing, meter, customer)
    queue.append({"status": "draft", "email": email, "details": details, "pricing": pricing, "letter": letter})
    return "draft", details


def review_page(queue):
    """What staff see: every draft and every email that needs a person, with Approve and Edit buttons. A static page for the demo."""
    cards = []
    for index, item in enumerate(queue, 1):
        if item["status"] == "draft":
            body = f"<pre>{html.escape(item['letter'])}</pre><p><button>Approve and send</button> <button>Edit</button> <button>Discard</button></p>"
            tag = "DRAFT: nothing has been sent"
        else:
            body = f"<p><b>Needs a person:</b> {html.escape(item['reason'])}</p><p><button>Reply to customer</button></p>"
            tag = "NEEDS STAFF"
        cards.append(f"<section><h3>{index}. {tag}</h3><details><summary>Customer email</summary><pre>{html.escape(item['email'])}</pre></details>{body}</section>")
    style = "body{font-family:system-ui;max-width:860px;margin:2rem auto}section{border:1px solid #ccc;border-radius:10px;padding:1rem;margin:1rem 0}pre{white-space:pre-wrap;background:#f6f6f2;padding:1rem;border-radius:8px}"
    return f"<!doctype html><meta charset='utf-8'><title>Kettle &amp; Crumb review queue (demo)</title><style>{style}</style><h1>Review queue</h1><p>Synthetic demo. Nothing here is a real customer.</p>{''.join(cards)}"
