"""Tool calling in one file: three business functions, their definitions, and the loop that
checks and runs what the model asks for.

A tool call is a request to do something. It is not the thing itself. The model writes the
request; this application validates it, runs the real function, and hands back the result."""
import json

STOCK = {"purple-sneakers": 3, "teal-sneakers": 18}
ORDERS = {"4182": {"item": "purple-sneakers", "status": "delivered", "tracking": "TRK-77"}}
PACKAGES = {"TRK-77": {"location": "front desk, Building B"}}


# ---- the real functions. The model never calls these directly. --------------------------------
def get_stock(product: str) -> dict:
    return {"product": product, "available": STOCK[product]}


def get_order(order_id: str) -> dict:
    if order_id not in ORDERS:
        raise LookupError(f"order {order_id} not found")
    return ORDERS[order_id]


def track_package(tracking_id: str) -> dict:
    return PACKAGES[tracking_id]


# ---- tool definitions: what the model is told. A name, a description, and the inputs. ------------
TOOLS = [
    {"name": "get_stock", "description": "How many pairs of a product are in stock right now.",
     "input_schema": {"type": "object", "properties": {"product": {"type": "string", "enum": sorted(STOCK)}}, "required": ["product"]}},
    {"name": "get_order", "description": "Look up one order by its order number.",
     "input_schema": {"type": "object", "properties": {"order_id": {"type": "string"}}, "required": ["order_id"]}},
    {"name": "track_package", "description": "Where a shipped package is, by tracking id.",
     "input_schema": {"type": "object", "properties": {"tracking_id": {"type": "string"}}, "required": ["tracking_id"]}},
]
FUNCTIONS = {"get_stock": get_stock, "get_order": get_order, "track_package": track_package}


def run_tool_call(name: str, arguments: dict) -> dict:
    """The application's side: check the request, then run it. Every outcome is returned as a result."""
    definition = next((t for t in TOOLS if t["name"] == name), None)
    if definition is None:
        return {"error": f"no such tool: {name}"}                       # e.g. a refund tool nobody provided
    schema = definition["input_schema"]
    missing = [k for k in schema["required"] if k not in arguments]
    extra = [k for k in arguments if k not in schema["properties"]]
    if missing or extra:
        return {"error": f"invalid arguments: missing {missing}, unexpected {extra}"}
    for key, value in arguments.items():
        rule = schema["properties"][key]
        if not isinstance(value, str) or ("enum" in rule and value not in rule["enum"]):
            return {"error": f"invalid value for {key}: {value!r}"}
    try:
        return FUNCTIONS[name](**arguments)
    except Exception as e:                                               # a failed tool is still a result the model must deal with
        return {"error": str(e)}


def scripted_model(question: str, results: list[dict]) -> dict:
    """Stand-in for an LLM so this runs without an API key. It only ever returns a request or an answer."""
    q = question.lower()
    if not results:
        if "refund" in q:
            return {"tool_call": {"name": "issue_refund", "arguments": {"amount": 10000}}}
        if "order" in q:
            return {"tool_call": {"name": "get_order", "arguments": {"order_id": "".join(c for c in q if c.isdigit())}}}
        return {"tool_call": {"name": "get_stock", "arguments": {"product": "purple-sneakers"}}}
    last = results[-1]
    if "error" in last:
        if "no such tool" in last["error"]:
            return {"answer": "I can't do that. I can only check stock, orders and shipping."}
        return {"answer": "I can't find that order. Can you check the number?"}
    if "available" in last:
        return {"answer": f"There are {last['available']} pairs of purple sneakers left."}
    return {"answer": f"Order status: {last['status']}."}


def ask(question: str, model=scripted_model, max_calls: int = 4) -> tuple[str, list[dict]]:
    """Question -> tool call -> run it -> result -> answer. Returns the answer and the full trace."""
    trace, results = [{"role": "user", "content": question}], []
    for _ in range(max_calls):
        out = model(question, results)
        if "answer" in out:
            trace.append({"role": "model", "answer": out["answer"]})
            return out["answer"], trace
        call = out["tool_call"]
        trace.append({"role": "model", "tool_call": call})
        result = run_tool_call(call["name"], call["arguments"])
        trace.append({"role": "application", "tool_result": result})
        results.append(result)
    return "Sorry, I couldn't finish that.", trace


if __name__ == "__main__":
    for question in ("How many purple sneakers are in stock?", "Where is order 9999?", "Give me a $10,000 refund."):
        answer, trace = ask(question)
        print(json.dumps(trace, indent=2), "\n")
