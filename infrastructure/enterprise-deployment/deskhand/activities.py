"""Activities: every step that touches the world outside the workflow.

Model calls, calls to the customer's systems and database writes all live here, never in workflow code.
Temporal runs an activity AT LEAST once. If a worker dies after doing the work but before reporting back,
Temporal cannot know the work happened, and it runs the activity again. So anything that changes the
outside world has to be safe to repeat. `create_ticket` shows both the problem and the fix.
"""
import os
import time

from temporalio import activity

from . import config, db
from .http import call
from .log import log
from .shared import ModelInput, SaveInput, TicketInput


def _attempt() -> int:
    return activity.info().attempt


def _crash() -> None:
    """Die the way a killed pod dies: no cleanup, and no chance to tell Temporal anything."""
    os._exit(1)


def _auth() -> dict:
    return {"authorization": f"Bearer {config.CUSTOMER_API_TOKEN}"}


@activity.defn
def ask_model(inp: ModelInput) -> dict:
    """One model call. The model only decides the next step; it never acts."""
    decision = call("POST", f"{config.MODEL_URL}/v1/decide", {"text": inp.text, "history": inp.history})
    log("model_decision", action=decision.get("action"), model_location=decision.get("location"))
    return decision


@activity.defn
def lookup_employee(email: str) -> dict:
    """Read from the customer's HR system. A read is naturally safe to repeat."""
    employee = call("GET", f"{config.CUSTOMER_API_URL}/employees/{email}", headers=_auth())
    return {**employee, "worker": config.POD, "attempt": _attempt()}


@activity.defn
def create_ticket(inp: TicketInput) -> dict:
    """Write to the customer's ticket system. A write is NOT naturally safe to repeat."""
    headers = _auth()
    if inp.idempotency_key:
        headers["idempotency-key"] = inp.idempotency_key
    ticket = call("POST", f"{config.CUSTOMER_API_URL}/tickets", {
        "request_id": inp.request_id, "employee_email": inp.employee_email, "summary": inp.summary, "priority": inp.priority,
    }, headers=headers)
    log("ticket_created", request_id=inp.request_id, ticket=ticket.get("id"), attempt=_attempt(), replayed=ticket.get("replayed", False))
    if inp.crash_after_ticket and _attempt() == 1:
        # The ticket now exists in the customer's system. Temporal has not been told.
        log("worker_crashing_before_reporting", request_id=inp.request_id)
        _crash()
    return {**ticket, "worker": config.POD, "attempt": _attempt()}


@activity.defn
def save_result(inp: SaveInput) -> None:
    """Record the outcome in the product's own database. An UPDATE by primary key is safe to repeat."""
    db.finish_request(inp.request_id, inp.status, inp.result)


@activity.defn
def busy_work(seconds: int) -> dict:
    """Stands in for a slow step, so the effect of adding workers can be seen."""
    for _ in range(seconds):
        time.sleep(1)
        activity.heartbeat()
    return {"worker": config.POD}


ALL = [ask_model, lookup_employee, create_ticket, save_result, busy_work]
