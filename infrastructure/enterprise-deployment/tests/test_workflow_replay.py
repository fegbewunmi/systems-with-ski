"""Replays the agent workflow against hand-built histories, using Temporal's own replayer.
No Temporal server is needed. This checks that the workflow code loads in the sandbox and that it
asks for exactly the steps the history says it asked for."""
import asyncio
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))

from temporalio.client import WorkflowHistory
from temporalio.worker import Replayer

from deskhand import workflows
from history import History

TEXT = "Laptop will not boot. Urgent. maria.santos@harbormutual.example"
EMAIL = "maria.santos@harbormutual.example"
LOOKUP = {"email": EMAIL, "found": True, "name": "Maria Santos", "worker": "w1", "attempt": 1}
TICKET = {"id": "TCK-AAA111", "worker": "w1", "attempt": 2}


def happy_history(use_key: bool = True) -> History:
    request = {"request_id": "req-1", "text": TEXT, "use_idempotency_key": use_key, "crash_after_ticket": False, "pause_seconds": 0}
    h = History("HandleRequest", "req-1", request)
    h.activity_completed("ask_model", {"text": TEXT, "history": []}, {"action": "lookup_employee", "email": EMAIL})
    h.activity_completed("lookup_employee", EMAIL, LOOKUP)
    h.activity_completed("ask_model", {}, {"action": "create_ticket", "employee_email": EMAIL, "summary": TEXT, "priority": "high"})
    h.activity_completed("create_ticket", {}, TICKET)
    h.activity_completed("ask_model", {}, {"action": "final", "message": "Opened TCK-AAA111 for Maria Santos."})
    h.activity_completed("save_result", {}, None)
    return h


async def replay(history: History):
    return await Replayer(workflows=workflows.ALL).replay_workflow(WorkflowHistory.from_json("req-1", history.json()), raise_on_replay_failure=False)


class ReplayTest(unittest.TestCase):
    def test_full_run_replays_cleanly(self):
        result = asyncio.run(replay(happy_history().completed({"status": "completed"})))
        self.assertIsNone(result.replay_failure, result.replay_failure)

    def test_partial_history_replays_cleanly(self):
        """A worker that picks the run up halfway rebuilds its state from the recorded steps."""
        request = {"request_id": "req-1", "text": TEXT, "use_idempotency_key": True, "crash_after_ticket": False, "pause_seconds": 0}
        h = History("HandleRequest", "req-1", request)
        h.activity_completed("ask_model", {}, {"action": "lookup_employee", "email": EMAIL})
        h.activity_completed("lookup_employee", EMAIL, LOOKUP)
        result = asyncio.run(replay(h))
        self.assertIsNone(result.replay_failure, result.replay_failure)

    def test_history_that_disagrees_with_the_code_is_rejected(self):
        """A run recorded by an older version of the workflow that finished in fewer steps. Today's code
        wants to do more than the history shows, so replay fails with a nondeterminism error. This is what
        a careless change to workflow code does to runs that are already in flight."""
        request = {"request_id": "req-1", "text": TEXT, "use_idempotency_key": True, "crash_after_ticket": False, "pause_seconds": 0}
        h = History("HandleRequest", "req-1", request)
        h.activity_completed("ask_model", {}, {"action": "lookup_employee", "email": EMAIL})
        h.activity_completed("lookup_employee", EMAIL, LOOKUP)
        h.activity_completed("ask_model", {}, {"action": "create_ticket", "employee_email": EMAIL, "summary": TEXT, "priority": "high"})
        h.completed({"status": "completed"})  # the old version stopped here; this code would create a ticket
        result = asyncio.run(replay(h))
        self.assertIsNotNone(result.replay_failure)
        self.assertIn("ondeterminism", str(result.replay_failure))


if __name__ == "__main__":
    unittest.main()
