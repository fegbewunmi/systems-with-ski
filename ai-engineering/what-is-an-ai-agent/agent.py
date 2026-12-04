"""The same customer message through three systems: fixed software, a chatbot, and an agent.

The "model" here is a few scripted rules standing in for an LLM, so this runs with no API key
and always behaves the same way. What it shows is the shape of an agent: a model, instructions
and tools, working in a loop where the model asks for actions and the application runs them."""

ORDERS = {4182: {"customer": "Jay", "address": "Building A, 12 Marsh Lane", "status": "delivered", "delivered": "yesterday"}}
CARRIER = {4182: {"note": "Left at front desk, Building B"}}
INSTRUCTIONS = "You are support for Sole Street. Find out what happened before you answer. You cannot issue refunds."


# ---- 1. fixed software: one input, one output ------------------------------------------------
def tracking_page(order_id: int) -> str:
    return ORDERS[order_id]["status"].capitalize()


# ---- 2. a chatbot: the model alone. It can read and write, but it cannot see the order ---------
def chatbot(message: str) -> str:
    return "Sorry to hear that! Deliveries can take a few days. Please contact the carrier."


# ---- 3. an agent ------------------------------------------------------------------------------
def lookup_order(order_id: int) -> dict:
    return ORDERS[order_id]


def carrier_record(order_id: int) -> dict:
    return CARRIER[order_id]


TOOLS = {"lookup_order": lookup_order, "carrier_record": carrier_record}   # everything the agent is allowed to use


def scripted_model(instructions: str, message: str, observations: list[dict]) -> dict:
    """Stand-in for an LLM. It only returns a decision. It never touches ORDERS or CARRIER itself."""
    seen = {o["tool"]: o["result"] for o in observations}
    if "lookup_order" not in seen:
        return {"action": "tool", "tool": "lookup_order", "args": {"order_id": 4182}}
    if "carrier_record" not in seen:                       # "delivered" does not explain a missing package: look again
        return {"action": "tool", "tool": "carrier_record", "args": {"order_id": 4182}}
    note, address = seen["carrier_record"]["note"], seen["lookup_order"]["address"]
    where = note.replace("Left at ", "").replace("front desk, ", "the front desk of ")
    building = " ".join(where.split()[-2:])                 # e.g. "Building B"
    if building not in address:
        return {"action": "answer", "text": f"Your package was left at {where}, not at your address. Want me to ask the team to arrange a pickup?"}
    return {"action": "answer", "text": f"The carrier says it was left at {where}."}


def run_agent(message: str, model=scripted_model, max_steps: int = 5) -> tuple[str, list[dict]]:
    """The loop: decide, act, observe, repeat. The application (this function) is what runs the tools."""
    observations: list[dict] = []
    for _ in range(max_steps):
        decision = model(INSTRUCTIONS, message, observations)          # decide
        if decision["action"] == "answer":
            return decision["text"], observations
        if decision["tool"] not in TOOLS:                               # the model can only ask for tools it was given
            observations.append({"tool": decision["tool"], "result": "no such tool"})
            continue
        result = TOOLS[decision["tool"]](**decision["args"])            # act: the application runs it
        observations.append({"tool": decision["tool"], "args": decision["args"], "result": result})   # observe
    return "I couldn't work this out. Passing you to a person.", observations


if __name__ == "__main__":
    msg = "My order 4182 says delivered but I don't have it."
    print("tracking page:", tracking_page(4182))
    print("chatbot:      ", chatbot(msg))
    answer, steps = run_agent(msg)
    for s in steps:
        print(f"agent asked:   {s['tool']}({s['args']})  ->  {s['result']}")
    print("agent:        ", answer)
