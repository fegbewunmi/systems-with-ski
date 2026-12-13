"""Two workflows for the Sole Street support inbox.

In a workflow the ENGINEER writes the orchestration: which step follows which, and what each branch does.
The model is called at fixed points to do one small job each time (fill in a form, write a reply).
A workflow can still branch, loop and retry. What it cannot do is take a path nobody wrote.

  basic_workflow     three kinds of email: order status, return, anything else
  extended_workflow  adds branches for exchanges, warranty claims and a missing order number
"""
from llm import Meter, call_model, structured, text_of
from orders import ORDERS, POLICY, Shop

WRITER = "You write short, friendly support replies for Sole Street, a sneaker store. Use only the facts you are given. Never promise anything the facts do not say."


def form(kinds):
    return {"name": "classify", "description": "Record what the email is asking for.", "input_schema": {"type": "object", "properties": {
        "kind": {"type": "string", "enum": kinds},
        "order_id": {"type": "string", "description": "The order number in the email, for example A-1042, or an empty string if there is none."},
        "new_size": {"type": "integer", "description": "For an exchange, the size the customer wants. Otherwise 0."}},
        "required": ["kind", "order_id", "new_size"]}}


BASIC_FORM = form(["order_status", "return", "other"])
BASIC_RULES = ("Classify this support email for a sneaker store. 'return' means the customer wants to send a pair back for a refund. "
               "Anything that is not a plain order status question or a plain return is 'other'.")
EXTENDED_FORM = form(["order_status", "return", "exchange", "warranty", "other"])
EXTENDED_RULES = (
    "Classify this support email for a sneaker store. Choose a kind only if the email asks for exactly one thing about one order. "
    "'order_status': where one order is. 'return': send back an unworn, undamaged pair for a refund. "
    "'exchange': swap one order for another size of the same shoe. 'warranty': a defect or damage, such as a sole coming off. "
    "'other': more than one request, a request that depends on a condition, or anything else.")


def write_reply(email, facts, meter):
    reply = call_model([{"role": "user", "content": f"Customer email:\n{email}\n\nFacts from our system:\n{facts}\n\nWrite a short reply using only these facts."}], WRITER)
    meter.add(reply)
    return text_of(reply)


def hand_over(shop, meter, why):
    shop.escalate_to_human(why)
    meter.tools += 1
    return "HANDED TO A PERSON"


def basic_workflow(email, shop: Shop):
    """classify -> look up and act in code -> write."""
    meter = Meter()
    found = structured([{"role": "user", "content": email}], BASIC_RULES, BASIC_FORM, meter)
    order = shop.get_order(found["order_id"]); meter.tools += 1
    if found["kind"] == "other" or "error" in order:
        return hand_over(shop, meter, "not an order status question or a return"), meter
    if found["kind"] == "order_status":
        facts = status_facts(order)
    else:
        facts = return_facts(shop, order, meter)
    return write_reply(email, facts, meter), meter


def extended_workflow(email, shop: Shop):
    """The same shape with more branches. Every branch is still written by hand."""
    meter = Meter()
    found = structured([{"role": "user", "content": email}], EXTENDED_RULES, EXTENDED_FORM, meter)
    if found["kind"] == "other":
        return hand_over(shop, meter, "more than one request, or a kind of request this workflow has no branch for"), meter
    order = shop.get_order(found["order_id"]); meter.tools += 1
    if "error" in order:  # branch: no usable order number, so look the customer up by the address they wrote from
        mine = shop.find_my_orders(); meter.tools += 1
        if len(mine.get("order_ids", [])) != 1:
            return hand_over(shop, meter, "could not tell which order the customer means"), meter
        order = shop.get_order(mine["order_ids"][0]); meter.tools += 1
    kind = found["kind"]
    if kind == "order_status":
        facts = status_facts(order)
    elif kind == "return":
        facts = return_facts(shop, order, meter)
    elif kind == "exchange":
        result = shop.create_exchange(order["order_id"], found["new_size"]); meter.tools += 1
        if "exchange" in result:
            facts = f"Exchange created for order {order['order_id']}, new size {found['new_size']}: {result['exchange']}."
        elif result["error"] == "that size is not in stock":
            facts = f"Size {found['new_size']} is not in stock, so no exchange was made. The customer may return order {order['order_id']} for a refund instead if they wish; no return has been started."
        else:
            facts = f"No exchange possible for order {order['order_id']}: {result['error']}."
    else:  # warranty
        result = shop.open_warranty_claim(order["order_id"], email[:200]); meter.tools += 1
        if "claim" in result:
            facts = f"Warranty claim opened for order {order['order_id']}: {result['claim']}. The warranty team will inspect the shoes and decide. Nothing has been approved yet."
        else:
            facts = f"No warranty claim possible for order {order['order_id']}: {result['error']}."
    return write_reply(email, facts, meter), meter


def status_facts(order):
    return f"Order {order['order_id']}: status {order['status']}, tracking {order['tracking']}."


def return_facts(shop, order, meter):
    result = shop.create_return_label(order["order_id"]); meter.tools += 1
    if "label" in result:
        return f"Return label created for order {order['order_id']}: {result['label']}."
    return f"No return possible for order {order['order_id']}: {result['error']}."
