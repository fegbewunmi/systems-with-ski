"""Workflows: the durable part. This code decides WHAT happens next; activities do the work.

Temporal records every step of a workflow in an event history. If the worker running this code dies,
another worker replays the history to rebuild the state, and carries on. For that to work, this code
must be deterministic: given the same history it must make the same decisions. So there is no network,
no clock, no randomness and no database access here. All of that goes in activities.
"""
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from .shared import ModelInput, RequestInput, SaveInput, TicketInput

MAX_STEPS = 6
READ = dict(start_to_close_timeout=timedelta(seconds=15), retry_policy=RetryPolicy(initial_interval=timedelta(seconds=1), maximum_interval=timedelta(seconds=5)))
# A worker that dies mid-activity cannot say so. Temporal waits for this timeout, then retries.
WRITE = dict(start_to_close_timeout=timedelta(seconds=10), retry_policy=RetryPolicy(initial_interval=timedelta(seconds=1), maximum_attempts=5))


@workflow.defn
class HandleRequest:
    """An agent loop: ask the model for the next step, run that step as an activity, repeat."""

    @workflow.run
    async def run(self, inp: RequestInput) -> dict:
        history: list = []
        result: dict = {"request_id": inp.request_id, "steps": []}
        status = "step_limit"
        for _ in range(MAX_STEPS):
            decision = await workflow.execute_activity("ask_model", ModelInput(inp.text, history), result_type=dict, **READ)
            action = decision.get("action")
            if action == "final":
                result["message"] = decision.get("message", "")
                status = "completed"
                break
            if action == "lookup_employee":
                outcome = await workflow.execute_activity("lookup_employee", decision["email"], result_type=dict, **READ)
            elif action == "create_ticket":
                if inp.pause_seconds:
                    await workflow.sleep(inp.pause_seconds)  # a durable timer: it survives worker restarts
                key = f"{workflow.info().workflow_id}:create_ticket" if inp.use_idempotency_key else None
                outcome = await workflow.execute_activity("create_ticket", TicketInput(
                    request_id=inp.request_id, employee_email=decision["employee_email"], summary=decision["summary"],
                    priority=decision["priority"], idempotency_key=key, crash_after_ticket=inp.crash_after_ticket,
                ), result_type=dict, **WRITE)
            else:
                outcome = {"error": f"unknown action {action!r}"}
            history.append({"action": action, "outcome": outcome})
            result["steps"].append({"action": action, "worker": outcome.get("worker"), "attempt": outcome.get("attempt")})
            if action == "create_ticket":
                result["ticket"] = outcome.get("id")
        await workflow.execute_activity("save_result", SaveInput(inp.request_id, status, result), **READ)
        return {**result, "status": status}


@workflow.defn
class BusyWork:
    @workflow.run
    async def run(self, seconds: int) -> dict:
        return await workflow.execute_activity("busy_work", seconds, result_type=dict,
                                               start_to_close_timeout=timedelta(seconds=seconds + 30), heartbeat_timeout=timedelta(seconds=10))


ALL = [HandleRequest, BusyWork]
