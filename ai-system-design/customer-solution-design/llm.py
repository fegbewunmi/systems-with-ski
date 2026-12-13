"""One function that calls the model, and a few helpers to read its reply. Standard library only."""
import json
import os
import time
import urllib.error
import urllib.request

MODEL = os.environ.get("MODEL", "claude-haiku-5-5")
URL = "https://api.anthropic.com/v1/messages"


def call_model(messages, system, tools=None, tool_choice=None, max_tokens=1500):
    body = {"model": MODEL, "max_tokens": max_tokens, "system": system, "messages": messages}
    if tools:
        body["tools"] = tools
    if tool_choice:
        body["tool_choice"] = tool_choice
    request = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={
        "x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"})
    for attempt in range(6):
        try:
            started = time.time()
            with urllib.request.urlopen(request, timeout=120) as response:
                reply = json.loads(response.read())
            reply["seconds"] = time.time() - started
            return reply
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 529) or attempt == 5:
                raise RuntimeError(f"{error.code}: {error.read()[:300]!r}") from None
        except (urllib.error.URLError, TimeoutError):
            if attempt == 5:
                raise
        time.sleep(4 * (attempt + 1))


def text_of(reply):
    return "".join(block.get("text", "") for block in reply["content"] if block["type"] == "text").strip()


def tool_uses(reply):
    return [block for block in reply["content"] if block["type"] == "tool_use"]


class Meter:
    """Adds up what a run cost: model calls, tokens in and out, seconds, and tools executed."""

    def __init__(self):
        self.calls = self.input_tokens = self.output_tokens = self.tools = 0
        self.seconds = 0.0

    def add(self, reply):
        self.calls += 1
        self.input_tokens += reply["usage"]["input_tokens"]
        self.output_tokens += reply["usage"]["output_tokens"]
        self.seconds += reply["seconds"]

    def as_dict(self):
        return {"calls": self.calls, "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                "tokens": self.input_tokens + self.output_tokens, "seconds": round(self.seconds, 2), "tools": self.tools}


def structured(messages, system, tool, meter):
    """One call that must answer by filling in one form (a forced tool call)."""
    reply = call_model(messages, system, [tool], {"type": "tool", "name": tool["name"]})
    meter.add(reply)
    return tool_uses(reply)[0]["input"]
