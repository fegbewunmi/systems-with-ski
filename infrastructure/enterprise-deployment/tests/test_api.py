"""The API against a real PostgreSQL, with Temporal replaced by a fake that records what it was asked to start.
Needs `pip install pixeltable-pgserver` (a PostgreSQL that installs from pip). Skipped if that is missing."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    import pixeltable_pgserver
except ImportError:  # pragma: no cover
    pixeltable_pgserver = None

from fastapi.testclient import TestClient


class FakeStatus:
    name = "RUNNING"


class FakeHandle:
    async def describe(self):
        return type("Description", (), {"status": FakeStatus})()


class FakeTemporal:
    def __init__(self):
        self.started = []

    async def start_workflow(self, workflow, arg, id, task_queue):
        self.started.append((workflow, arg, id, task_queue))

    def get_workflow_handle(self, workflow_id):
        return FakeHandle()


@unittest.skipIf(pixeltable_pgserver is None, "pixeltable-pgserver not installed")
class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.pg = pixeltable_pgserver.get_server(cls.dir, cleanup_mode="delete")
        os.environ["DATABASE_URL"] = cls.pg.get_uri()
        from deskhand import api, config, db
        config.DATABASE_URL = cls.pg.get_uri()
        db.init()
        cls.api, cls.db, cls.config = api, db, config
        cls.fake = FakeTemporal()
        api.state["temporal"] = cls.fake
        cls.client = TestClient(api.app)

    @classmethod
    def tearDownClass(cls):
        cls.pg.cleanup()

    def test_request_is_recorded_and_handed_to_temporal(self):
        response = self.client.post("/requests", json={"text": "Laptop will not boot", "pause_seconds": 3})
        self.assertEqual(response.status_code, 202)
        request_id = response.json()["id"]
        workflow, arg, workflow_id, queue = self.fake.started[-1]
        self.assertEqual((workflow, workflow_id, queue, arg.pause_seconds, arg.use_idempotency_key), ("HandleRequest", request_id, "deskhand", 3, True))
        body = self.client.get(f"/requests/{request_id}").json()
        self.assertEqual((body["status"], body["workflow_status"]), ("running", "RUNNING"))

    def test_saving_a_result_twice_is_harmless(self):
        request_id = self.client.post("/requests", json={"text": "x"}).json()["id"]
        for _ in range(2):
            self.db.finish_request(request_id, "completed", {"ticket": "TCK-1"})
        body = self.client.get(f"/requests/{request_id}").json()
        self.assertEqual((body["status"], body["result"]), ("completed", {"ticket": "TCK-1"}))

    def test_unknown_request_is_404(self):
        self.assertEqual(self.client.get("/requests/req-nope").status_code, 404)

    def test_readiness_fails_for_the_broken_build(self):
        self.assertEqual(self.client.get("/readyz").status_code, 200)
        self.config.BROKEN = True
        try:
            self.assertEqual(self.client.get("/readyz").status_code, 503)
            self.assertEqual(self.client.get("/healthz").status_code, 200)  # alive, but not ready
        finally:
            self.config.BROKEN = False

    def test_busy_batch_starts_one_workflow_each(self):
        before = len(self.fake.started)
        response = self.client.post("/busy", json={"count": 5, "seconds": 1})
        self.assertEqual(response.json()["count"], 5)
        self.assertEqual(len(self.fake.started) - before, 5)


if __name__ == "__main__":
    unittest.main()
