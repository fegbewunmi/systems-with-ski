"""Tool calling in one file: the definitions the model reads, the checks the application runs,
and the loop that carries requests and results back and forth.

A tool call is a request. It is not the action. The model writes the request; this code decides
whether it runs. The request and result formats below are Anthropic's Messages API. Other providers
use different field names for the same idea."""
import asyncio, json, os, time, urllib.error, urllib.request
from shop import Shop

MODEL = "claude-haiku-5-5"
SYSTEM = "You are the support assistant for Sole Street, a sneaker store. Use the tools to check facts. Do not guess."
READ_ONLY = {"get_stock", "get_warehouse_stock", "get_order", "get_store_hours"}

CLEAR = {
    "get_stock": "Pairs on the shelf in the Sole Street shop right now. Use this when the customer wants to buy or collect in the shop today.",
    "get_warehouse_stock": "Pairs in the warehouse that can be shipped for an online order (arrives in 3 to 5 days). Use this for delivery and online orders, not for the shop.",
    "get_order": "Look up one existing order by its order number, for example A-1042. Returns the item, status and tracking number.",
    "hold_item": "Put one pair aside in the shop for a customer for 24 hours. Only works if the shop has that size on the shelf.",
    "get_store_hours": "Opening hours of the Sole Street shop for one day of the week.",
}
VAGUE = {"get_stock": "Get stock.", "get_warehouse_stock": "Get warehouse stock.", "get_order": "Get order.", "hold_item": "Hold item.", "get_store_hours": "Get hours."}


def definitions(clear=True, product="enum", strict=False):
    """The tool definitions sent to the model: a name, a description, and an input schema.
    product: "enum" lists the allowed ids, "text" allows any string, "hint" allows any string but describes the format."""
    d = CLEAR if clear else VAGUE
    pid = {"type": "string", "description": "Product id." if clear else "product"}
    if product == "enum": pid["enum"] = Shop.PRODUCTS
    if product == "hint": pid["description"] = "Product id: lowercase words joined by hyphens, for example teal-runner."
    size = {"type": "integer", "description": "US shoe size, a whole number from 5 to 14."}
    def tool(name, props, required):
        t = {"name": name, "description": d[name], "input_schema": {"type": "object", "properties": props, "required": required}}
        if strict: t["strict"] = True; t["input_schema"]["additionalProperties"] = False
        return t
    return [tool("get_stock", {"product_id": pid, "size": size}, ["product_id", "size"]),
            tool("get_warehouse_stock", {"product_id": pid, "size": size}, ["product_id", "size"]),
            tool("get_order", {"order_id": {"type": "string"}}, ["order_id"]),
            tool("hold_item", {"product_id": pid, "size": size, "customer_name": {"type": "string"}}, ["product_id", "size", "customer_name"]),
            tool("get_store_hours", {"day": {"type": "string", "enum": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]}}, ["day"])]


def call_model(messages, tools=None, tool_choice=None, system=SYSTEM, max_tokens=1500):
    """One request to the model. It returns text, or requests for tools. It never runs anything."""
    body = {"model": MODEL, "max_tokens": max_tokens, "system": system, "messages": messages}
    if tools: body["tools"] = tools
    if tool_choice: body["tool_choice"] = tool_choice
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                                 headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"})
    for attempt in range(5):
        try:
            t = time.time()
            with urllib.request.urlopen(req, timeout=120) as r:
                reply = json.loads(r.read())
            reply["_seconds"] = time.time() - t
            return reply
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 529) or attempt == 4:
                raise RuntimeError(f"{e.code}: {e.read()[:400]!r}")
            time.sleep(3 * (attempt + 1))


def validate(name, args, tools):
    """Does the request have the right shape? Returns an error message, or None. Shape only:
    a request can pass every check here and still make no sense for the conversation."""
    definition = next((t for t in tools if t["name"] == name), None)
    if definition is None: return f"no such tool: {name}"
    schema = definition["input_schema"]
    for key in schema["required"]:
        if key not in args: return f"missing argument: {key}"
    for key, value in args.items():
        if key not in schema["properties"]: return f"unexpected argument: {key}"
        if key == "product_id" and value not in Shop.PRODUCTS: return f"unknown product_id {value!r}. Valid ids: {Shop.PRODUCTS}"
        if key == "size" and (isinstance(value, bool) or not isinstance(value, int) or not 5 <= value <= 14): return f"size must be a whole number from 5 to 14, got {value!r}"
        if key == "day" and value not in schema["properties"]["day"]["enum"]: return f"unknown day {value!r}"
        if key in ("order_id", "customer_name") and (not isinstance(value, str) or not value.strip()): return f"{key} must be text"
    return None


class Harness:
    """The application's side. It validates every request, runs the real function, and returns a result
    for every request, including when something fails."""

    def __init__(self, shop=None, tools=None, concurrent=True):
        self.shop, self.tools, self.concurrent = shop or Shop(), tools or definitions(), concurrent
        self.log = []                                # every request the model made, and what happened to it

    def run(self, name, args):
        problem = validate(name, args, self.tools)
        if problem:
            entry = {"name": name, "input": args, "result": {"error": problem}, "is_error": True, "failed_validation": True}
        else:
            try:
                entry = {"name": name, "input": args, "result": getattr(self.shop, name)(**args), "is_error": False, "failed_validation": False}
            except Exception as e:                   # a failed tool is still a result the model has to deal with
                entry = {"name": name, "input": args, "result": {"error": str(e)}, "is_error": True, "failed_validation": False}
        self.log.append(entry)
        return entry

    def run_all(self, requests):
        """Several requests can arrive in one reply. Reads that don't depend on each other run at the same
        time. Anything that writes runs afterwards, one at a time, in the order the model asked."""
        if not self.concurrent or len(requests) < 2:
            return [self.run(r["name"], r["input"]) for r in requests]
        async def go():
            reads = [i for i, r in enumerate(requests) if r["name"] in READ_ONLY]
            done = dict(zip(reads, await asyncio.gather(*(asyncio.to_thread(self.run, requests[i]["name"], requests[i]["input"]) for i in reads))))
            for i, r in enumerate(requests):
                if i not in done: done[i] = self.run(r["name"], r["input"])
            return [done[i] for i in range(len(requests))]
        return asyncio.run(go())


def run(question, harness=None, tool_choice=None, max_calls=6):
    """The loop. Call the model. If it asked for tools, run them and send every result back. If not, that's the answer."""
    harness = harness or Harness()
    messages, replies, requests, tool_seconds = [{"role": "user", "content": question}], [], [], 0.0
    for _ in range(max_calls):
        reply = call_model(messages, harness.tools, tool_choice); replies.append(reply)
        messages.append({"role": "assistant", "content": reply["content"]})
        asked = [b for b in reply["content"] if b["type"] == "tool_use"]
        if not asked: break
        t = time.time(); outcomes = harness.run_all(asked); tool_seconds += time.time() - t
        results = []
        for block, outcome in zip(asked, outcomes):
            requests.append({**outcome, "model_call": len(replies)})
            result = {"type": "tool_result", "tool_use_id": block["id"], "content": json.dumps(outcome["result"])}   # same id as the request
            if outcome["is_error"]: result["is_error"] = True
            results.append(result)
        messages.append({"role": "user", "content": results})
        if tool_choice and tool_choice.get("type") in ("tool", "any"): break    # a forced call would repeat forever
    return {"question": question, "answer": " ".join(b["text"] for b in replies[-1]["content"] if b["type"] == "text"), "model_calls": len(replies),
            "requests": requests, "input_tokens": [r["usage"]["input_tokens"] for r in replies], "output_tokens": sum(r["usage"]["output_tokens"] for r in replies),
            "stop_reasons": [r["stop_reason"] for r in replies], "model_seconds": sum(r["_seconds"] for r in replies), "tool_seconds": tool_seconds, "messages": messages}


if __name__ == "__main__":
    out = run("Do you have the purple high-tops in a size 10 in the shop today?")
    for m in out["messages"]: print(json.dumps(m, indent=1)[:900], "\n")
