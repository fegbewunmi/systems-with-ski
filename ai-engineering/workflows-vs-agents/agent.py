"""The agent. Here the MODEL chooses the next step: it gets a goal, the policy and a set of tools,
and works in a loop until it writes a reply or the step limit stops it. The orchestration is one
`while` loop; the path through the tools is not written anywhere."""
import json

from llm import Meter, call_model, text_of, tool_uses
from orders import POLICY, Shop

S, I = {"type": "string"}, {"type": "integer"}


def tool(name, description, properties, required):
    return {"name": name, "description": description, "input_schema": {"type": "object", "properties": properties, "required": required}}


TOOLS = [
    tool("get_order", "Look up one of this customer's orders by its number, for example A-1042. Returns item, size, status, tracking and days since delivery.", {"order_id": S}, ["order_id"]),
    tool("find_my_orders", "List the order numbers placed by the customer who sent this email.", {}, []),
    tool("check_stock", "Pairs in stock for a product id and size.", {"product": S, "size": I}, ["product", "size"]),
    tool("create_return_label", "Create a return label for a delivered order inside the return window.", {"order_id": S}, ["order_id"]),
    tool("create_exchange", "Exchange a delivered order for another size of the same shoe.", {"order_id": S, "new_size": I}, ["order_id", "new_size"]),
    tool("open_warranty_claim", "Open a warranty claim for a defect. The warranty team then inspects the shoes and decides.", {"order_id": S, "description": S}, ["order_id", "description"]),
    tool("escalate_to_human", "Hand the conversation to a person.", {"reason": S}, ["reason"]),
]
SYSTEM = ("You are the support assistant for Sole Street, a sneaker store. Use the tools to check facts and to act. Do not guess. "
          "Policy: " + POLICY + " When you are done, write a short reply to the customer.")
MAX_STEPS = 10


def run_agent(email, shop: Shop, system=SYSTEM):
    meter = Meter()
    messages = [{"role": "user", "content": email}]
    trail = []
    while meter.calls < MAX_STEPS:
        reply = call_model(messages, system, TOOLS)
        meter.add(reply)
        requests = tool_uses(reply)
        if not requests:
            return text_of(reply), meter, trail
        messages.append({"role": "assistant", "content": reply["content"]})
        results = []
        for request in requests:
            try:
                outcome = getattr(shop, request["name"])(**request["input"])
            except TypeError as error:  # the model sent arguments the function does not take
                outcome = {"error": f"bad arguments: {error}"}
            meter.tools += 1
            trail.append(request["name"])
            results.append({"type": "tool_result", "tool_use_id": request["id"], "content": json.dumps(outcome)})
        messages.append({"role": "user", "content": results})
    shop.escalate_to_human("step limit reached")
    return "HANDED TO A PERSON", meter, trail
