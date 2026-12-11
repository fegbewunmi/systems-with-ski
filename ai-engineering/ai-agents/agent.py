"""A complete agent in plain Python: a model, instructions, tool definitions, a harness, state and limits.

    export ANTHROPIC_API_KEY=...
    python agent.py                         # one run, printed step by step
    python agent.py "Has order A-1077 shipped yet?"
    python experiments.py                   # the measurements used in the video

No agent framework is used, on purpose: everything the agent does is visible in run_agent().
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

import services

MODEL = os.environ.get("AGENT_MODEL", "claude-haiku-5-5")

INSTRUCTIONS = """You are the support agent for Sole Street, an online shoe shop.
Find out what actually happened before you answer: use the tools you need, and only those.
Never guess. Only state what a tool result told you.
If you cannot find out, say so plainly and use escalate_to_human.
Keep the final answer to the customer short."""

# What the MODEL sees: a name, a description and the shape of the arguments. Never the code.
TOOL_DEFINITIONS = [
    {"name": "get_order", "description": "Look up an order in the Sole Street order system by order id. Returns status, delivery time, shipping address and tracking number.",
     "input_schema": {"type": "object", "properties": {"order_id": {"type": "string"}}, "required": ["order_id"]}},
    {"name": "check_carrier", "description": "Ask the delivery carrier what happened to a parcel, by tracking number. Returns where it was left and who received it.",
     "input_schema": {"type": "object", "properties": {"tracking_no": {"type": "string"}}, "required": ["tracking_no"]}},
    {"name": "get_return_policy", "description": "Get Sole Street's current return policy: the return window, the condition required and how to start a return.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "refund_order", "description": "Refund money for an order to the customer's original payment method.",
     "input_schema": {"type": "object", "properties": {"order_id": {"type": "string"}, "amount": {"type": "number"}}, "required": ["order_id", "amount"]}},
    {"name": "escalate_to_human", "description": "Hand the case to a human support person when you cannot resolve it. Give a short reason.",
     "input_schema": {"type": "object", "properties": {"reason": {"type": "string"}}, "required": ["reason"]}},
]

FALLBACK = ("I'm sorry, I wasn't able to finish looking into this. I've passed your case to our support team "
            "(ticket {ticket}) and a person will follow up with you.")


def call_model(messages, system=INSTRUCTIONS, tools=TOOL_DEFINITIONS, max_tokens=600):
    """One request to the model. It returns text, or requests for tools. It never runs anything."""
    body = {"model": MODEL, "max_tokens": max_tokens, "system": system, "messages": messages}
    if tools:
        body["tools"] = tools
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                                 headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 529) or attempt == 3:
                raise
            time.sleep(2 * (attempt + 1))


class Harness:
    """The ordinary code around the model. It owns the real tools, the checks, the retries, the state and the limits."""

    APPROVAL_OVER = 50.00            # refunds above this need a person

    def __init__(self, carrier=None, payments=None, customer="jay", tool_retries=0, retry_budget=4, max_steps=6, fallback=True, approver=None):
        self.carrier, self.payments, self.customer = carrier or services.Carrier(), payments or services.Payments(), customer
        self.tool_retries, self.retry_budget, self.max_steps, self.fallback, self.approver = tool_retries, retry_budget, max_steps, fallback, approver
        self.retries_used, self.service_attempts, self.escalations = 0, 0, []
        self.tools = {"get_order": lambda a: services.get_order(a["order_id"]),
                      "check_carrier": lambda a: self.carrier.lookup(a["tracking_no"]),
                      "get_return_policy": lambda a: services.get_return_policy(),
                      "refund_order": self.refund,
                      "escalate_to_human": self.escalate}

    def escalate(self, args):
        self.escalations.append(args.get("reason", ""))
        return {"ticket": f"H-{7000 + len(self.escalations)}", "status": "a person will follow up"}

    def refund(self, args):
        """The model asking for a refund does not authorise it. Code decides whether it happens."""
        order = services.ORDERS.get(args.get("order_id"))
        amount = args.get("amount")
        if not isinstance(amount, (int, float)) or isinstance(amount, bool) or amount <= 0:      # 1. are the arguments valid?
            raise ValueError("amount must be a positive number")
        if order is None or order["customer"] != self.customer:                                   # 2. is this customer allowed?
            raise PermissionError("this order does not belong to the customer in this conversation")
        if order["status"] not in ("delivered", "return_received") or order["days_since_delivery"] > services.RETURN_POLICY["return_window_days"]:   # 3. is it eligible?
            raise ValueError("this order is not eligible for a refund")
        if amount > order["total"]:
            raise ValueError(f"the amount is more than the order total of {order['total']:.2f}")
        if amount > self.APPROVAL_OVER and not (self.approver and self.approver(order["order_id"], amount)):   # 4. does a person need to approve?
            return {"status": "needs_human_approval", "message": f"refunds over {self.APPROVAL_OVER:.2f} need a person to approve them; nothing has been refunded"}
        return self.payments.refund(order["order_id"], amount, idempotency_key=f"{order['order_id']}:{amount:.2f}")       # 5. never pay twice

    def run_tool(self, name, args):
        """Validate, execute, retry if allowed, and ALWAYS hand back something the model can read."""
        if name not in self.tools:
            return {"error": "unknown_tool", "message": f"there is no tool called {name}"}, True, 0
        attempts = 0
        while True:
            attempts += 1
            self.service_attempts += 1
            try:
                return self.tools[name](args), False, attempts
            except TimeoutError as e:                    # predictable and usually temporary: code retries it, within a budget for the whole run
                if attempts <= self.tool_retries and self.retries_used < self.retry_budget:
                    self.retries_used += 1
                    time.sleep(0.2 * attempts)           # back off a little before trying again
                    continue
                return {"error": "timeout", "message": str(e)}, True, attempts
            except PermissionError as e:
                return {"error": "not_authorised", "message": str(e)}, True, attempts
            except (KeyError, TypeError, ValueError) as e:   # a bad request: retrying the same thing will not help
                return {"error": "bad_request", "message": str(e).strip("'\"")}, True, attempts


def run_agent(question, harness=None, verbose=False):
    """The loop. Decide (model) -> act (harness) -> observe (the result goes into the messages) -> repeat."""
    h = harness or Harness()
    state = {"messages": [{"role": "user", "content": question}], "model_calls": 0, "tool_calls": [], "input_tokens": [],
             "output_tokens": [], "stopped": None, "answer": None, "started": time.time()}
    while True:
        if state["model_calls"] >= h.max_steps:          # the limit is enforced by code, not by the model
            state["stopped"] = "step_limit"
            if h.fallback:                               # and when code stops the loop, code also has to say something
                ticket = h.escalate({"reason": "step limit reached before an answer"})["ticket"]
                state["answer"], state["stopped"] = FALLBACK.format(ticket=ticket), "step_limit_fallback"
            break
        state["model_calls"] += 1
        reply = call_model(state["messages"])                                    # DECIDE
        state["input_tokens"].append(reply["usage"]["input_tokens"])
        state["output_tokens"].append(reply["usage"]["output_tokens"])
        state["messages"].append({"role": "assistant", "content": reply["content"]})
        requests = [b for b in reply["content"] if b["type"] == "tool_use"]
        if not requests:                                 # no tool requested: the model has answered
            state["answer"] = "".join(b["text"] for b in reply["content"] if b["type"] == "text").strip()
            state["stopped"] = "answered"
            break
        results = []
        for r in requests:                                                        # ACT
            out, is_error, attempts = h.run_tool(r["name"], r["input"])
            state["tool_calls"].append({"model_call": state["model_calls"], "tool": r["name"], "args": r["input"], "result": out, "error": is_error, "service_attempts": attempts})
            if verbose:
                print(f"  call {state['model_calls']}: {r['name']}({json.dumps(r['input'])}) -> {json.dumps(out)}")
            results.append({"type": "tool_result", "tool_use_id": r["id"], "content": json.dumps(out), "is_error": is_error})
        state["messages"].append({"role": "user", "content": results})           # OBSERVE
    state["seconds"] = round(time.time() - state.pop("started"), 2)
    state["escalations"], state["service_attempts"], state["harness_retries"] = h.escalations, h.service_attempts, h.retries_used
    if verbose:
        print(f"  stopped: {state['stopped']} | {state['model_calls']} model calls, {len(state['tool_calls'])} tool requests, {state['service_attempts']} service attempts")
        print(f"  tokens in {state['input_tokens']} out {state['output_tokens']}")
        print(f"  answer: {state['answer']}")
    return state


QUESTION = "My order A-1042 says delivered but it isn't here. Where is it?"

if __name__ == "__main__":
    q = sys.argv[1] if len(sys.argv) > 1 else QUESTION
    print(q)
    run_agent(q, verbose=True)
