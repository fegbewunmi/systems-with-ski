"""A stand-in for a language model endpoint. It is NOT a model: it follows a fixed script.

That is deliberate. This lesson is about infrastructure, and the results should not depend on what
a model happens to say. The same code runs in two places:
  LOCATION=inside   a model the customer hosts inside their own environment
  LOCATION=outside  a hosted model somewhere else
It counts the bytes of customer text it receives, so you can see when data crosses the boundary.
"""
import os
import re
import threading

from fastapi import FastAPI
from pydantic import BaseModel

LOCATION = os.environ.get("LOCATION", "inside")
app = FastAPI(title=f"Model endpoint (simulated, {LOCATION})")
lock = threading.Lock()
stats = {"calls": 0, "bytes_of_customer_text": 0}


class Decide(BaseModel):
    text: str
    history: list = []


@app.get("/healthz")
def healthz():
    return {"ok": True, "location": LOCATION}


@app.post("/v1/decide")
def decide(body: Decide):
    with lock:
        stats["calls"] += 1
        stats["bytes_of_customer_text"] += len(body.text.encode()) + sum(len(str(h).encode()) for h in body.history)
    done = [step.get("action") for step in body.history]
    if "lookup_employee" not in done:
        found = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", body.text)
        return {"action": "lookup_employee", "email": found.group(0).rstrip(".") if found else "unknown", "location": LOCATION}
    if "create_ticket" not in done:
        employee = body.history[done.index("lookup_employee")]["outcome"]
        return {"action": "create_ticket", "employee_email": employee.get("email", "unknown"), "summary": body.text[:80],
                "priority": "high" if "urgent" in body.text.lower() else "normal", "location": LOCATION}
    ticket = body.history[done.index("create_ticket")]["outcome"]
    employee = body.history[done.index("lookup_employee")]["outcome"]
    return {"action": "final", "message": f"Opened {ticket.get('id')} for {employee.get('name', employee.get('email'))}.", "location": LOCATION}


@app.get("/stats")
def read_stats():
    with lock:
        return {**stats, "location": LOCATION}


@app.post("/reset")
def reset():
    with lock:
        stats.update(calls=0, bytes_of_customer_text=0)
    return {"ok": True}
