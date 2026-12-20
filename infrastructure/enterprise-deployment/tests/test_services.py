"""Runs the simulated customer systems, the simulated model and a real PostgreSQL, then drives the
activities and the API against them. Temporal itself is replaced by a small fake here; the real thing
is exercised by the demo scripts on a cluster."""
import os
import socket
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


CUSTOMER_PORT, MODEL_PORT = free_port(), free_port()
os.environ.update(CUSTOMER_API_TOKEN="test-token", CUSTOMER_API_URL=f"http://127.0.0.1:{CUSTOMER_PORT}", MODEL_URL=f"http://127.0.0.1:{MODEL_PORT}")

import uvicorn  # noqa: E402

from deskhand import activities, config, customer_sim, model_sim  # noqa: E402
from deskhand.http import HttpError, call  # noqa: E402
from deskhand.shared import TicketInput  # noqa: E402


def serve(app, port):
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        try:
            call("GET", f"http://127.0.0.1:{port}/healthz")
            return
        except Exception:
            time.sleep(0.05)
    raise RuntimeError("server did not start")


class WorkerDied(BaseException):
    """Raised in place of os._exit so the test process survives the 'crash'."""


def setUpModule():
    serve(customer_sim.app, CUSTOMER_PORT)
    serve(model_sim.app, MODEL_PORT)


class CustomerSystems(unittest.TestCase):
    def setUp(self):
        call("POST", f"{config.CUSTOMER_API_URL}/reset", {})

    def test_token_is_required(self):
        with self.assertRaises(HttpError) as caught:
            call("GET", f"{config.CUSTOMER_API_URL}/employees/maria.santos@harbormutual.example")
        self.assertEqual(caught.exception.status, 401)

    def test_same_key_gives_same_ticket(self):
        body = {"request_id": "r1", "employee_email": "a@b.example", "summary": "s", "priority": "normal"}
        headers = {"authorization": "Bearer test-token", "idempotency-key": "k1"}
        first = call("POST", f"{config.CUSTOMER_API_URL}/tickets", body, headers)
        second = call("POST", f"{config.CUSTOMER_API_URL}/tickets", body, headers)
        self.assertEqual(first["id"], second["id"])
        self.assertTrue(second["replayed"])
        self.assertEqual(call("GET", f"{config.CUSTOMER_API_URL}/stats"), {"lookups": 0, "ticket_posts": 2, "tickets": 1})


class CrashAfterSideEffect(unittest.TestCase):
    """The heart of the lesson, without Temporal: do the work, die before reporting, get retried."""

    def setUp(self):
        call("POST", f"{config.CUSTOMER_API_URL}/reset", {})
        self.attempt = 1
        self._saved = (activities._attempt, activities._crash)
        activities._attempt = lambda: self.attempt

        def crash():
            raise WorkerDied()
        activities._crash = crash

    def tearDown(self):
        activities._attempt, activities._crash = self._saved

    def run_with_retry(self, key):
        ticket = TicketInput("r1", "maria.santos@harbormutual.example", "Laptop will not boot", "high", idempotency_key=key, crash_after_ticket=True)
        with self.assertRaises(WorkerDied):
            activities.create_ticket(ticket)       # attempt 1: ticket created, worker dies, nothing reported
        self.attempt = 2
        return activities.create_ticket(ticket)    # attempt 2: what Temporal does after the timeout

    def test_without_a_key_the_retry_creates_a_duplicate(self):
        self.run_with_retry(key=None)
        self.assertEqual(call("GET", f"{config.CUSTOMER_API_URL}/stats")["tickets"], 2)

    def test_with_a_key_the_retry_is_harmless(self):
        result = self.run_with_retry(key="r1:create_ticket")
        stats = call("GET", f"{config.CUSTOMER_API_URL}/stats")
        self.assertEqual((stats["ticket_posts"], stats["tickets"]), (2, 1))
        self.assertTrue(result["replayed"])


class ScriptedModel(unittest.TestCase):
    def test_three_decisions_in_order(self):
        text = "Laptop will not boot. Urgent. maria.santos@harbormutual.example"
        first = call("POST", f"{config.MODEL_URL}/v1/decide", {"text": text, "history": []})
        self.assertEqual((first["action"], first["email"]), ("lookup_employee", "maria.santos@harbormutual.example"))
        history = [{"action": "lookup_employee", "outcome": {"email": first["email"], "name": "Maria Santos"}}]
        second = call("POST", f"{config.MODEL_URL}/v1/decide", {"text": text, "history": history})
        self.assertEqual((second["action"], second["priority"]), ("create_ticket", "high"))
        history.append({"action": "create_ticket", "outcome": {"id": "TCK-1"}})
        third = call("POST", f"{config.MODEL_URL}/v1/decide", {"text": text, "history": history})
        self.assertEqual(third, {"action": "final", "message": "Opened TCK-1 for Maria Santos.", "location": "inside"})
        self.assertGreater(call("GET", f"{config.MODEL_URL}/stats")["bytes_of_customer_text"], 0)


if __name__ == "__main__":
    unittest.main()
