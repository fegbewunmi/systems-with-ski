"""A stand-in for the customer's own internal systems: an HR directory and a ticket system.

These exist before the vendor arrives and are not part of the product. They sit in a different
namespace, require a token, and count everything they receive, so the demos can show exactly
how many times the agent really called them.
"""
import os
import threading
import uuid

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

TOKEN = os.environ.get("CUSTOMER_API_TOKEN", "")
app = FastAPI(title="Customer systems (simulated)")
lock = threading.Lock()
EMPLOYEES = {
    "maria.santos@harbormutual.example": {"name": "Maria Santos", "department": "Claims", "location": "Leeds"},
    "dev.patel@harbormutual.example": {"name": "Dev Patel", "department": "Underwriting", "location": "Austin"},
}
tickets: list[dict] = []
by_key: dict[str, dict] = {}
stats = {"lookups": 0, "ticket_posts": 0}


class NewTicket(BaseModel):
    request_id: str
    employee_email: str
    summary: str
    priority: str = "normal"


def check(authorization: str | None) -> None:
    if not TOKEN or authorization != f"Bearer {TOKEN}":
        raise HTTPException(401, "missing or wrong service token")


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/employees/{email}")
def employee(email: str, authorization: str | None = Header(default=None)):
    check(authorization)
    with lock:
        stats["lookups"] += 1
    record = EMPLOYEES.get(email.lower())
    return {"email": email, "found": bool(record), **(record or {})}


@app.post("/tickets")
def create_ticket(body: NewTicket, authorization: str | None = Header(default=None), idempotency_key: str | None = Header(default=None)):
    check(authorization)
    with lock:
        stats["ticket_posts"] += 1
        if idempotency_key and idempotency_key in by_key:
            return {**by_key[idempotency_key], "replayed": True}  # seen this key before: same ticket, nothing new
        ticket = {"id": f"TCK-{uuid.uuid4().hex[:6].upper()}", **body.model_dump()}
        tickets.append(ticket)
        if idempotency_key:
            by_key[idempotency_key] = ticket
        return ticket


@app.get("/stats")
def read_stats():
    with lock:
        return {**stats, "tickets": len(tickets)}


@app.get("/tickets")
def list_tickets(request_id: str | None = None):
    with lock:
        return [t for t in tickets if request_id is None or t["request_id"] == request_id]


@app.post("/reset")
def reset():
    with lock:
        tickets.clear()
        by_key.clear()
        stats.update(lookups=0, ticket_posts=0)
    return {"ok": True}
