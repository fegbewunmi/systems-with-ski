"""Checks that need no Temporal server: the fake payment ledger, and the workflow code replayed against hand-built histories.

    python -m unittest discover -s tests -v
"""
import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
os.environ["LEDGER"] = os.path.join(tempfile.mkdtemp(), "ledger.db")

from temporalio.client import WorkflowHistory
from temporalio.worker import Replayer

from booking import ledger, workflows, workflows_reordered
from history import History

BOOKING = {"id": "B-1", "customer": "Okoro", "guests": 60, "deposit": 300.0, "date": "2026-06-20", "reminder_after_s": 5}


def two_steps():
    h = History("Booking", "B-1", BOOKING)
    h.activity_completed("charge", {}, {"charged": 300.0, "duplicate": False})
    h.activity_completed("reserve_kitchen", {}, {"reserved": "2026-06-20"})
    return h


def replay(module, history):
    return asyncio.run(Replayer(workflows=[module.BookingWorkflow]).replay_workflow(WorkflowHistory.from_json("B-1", history.json()), raise_on_replay_failure=False))


class Ledger(unittest.TestCase):
    def test_without_a_key_two_calls_are_two_charges(self):
        ledger.charge("L-1", "deposit", 300.0); ledger.charge("L-1", "deposit", 300.0)
        self.assertEqual(ledger.summary("L-1")["deposit_charges"], 2)

    def test_with_a_key_two_calls_are_one_charge(self):
        first, second = ledger.charge("L-2", "deposit", 300.0, "deposit:L-2"), ledger.charge("L-2", "deposit", 300.0, "deposit:L-2")
        self.assertEqual((first["duplicate"], second["duplicate"], ledger.summary("L-2")["deposit_charges"]), (False, True, 1))

    def test_kitchen(self):
        self.assertTrue(ledger.reserve("L-3", "2026-06-20")); self.assertTrue(ledger.reserve("L-3", "2026-06-20"))
        self.assertFalse(ledger.reserve("L-4", "2026-05-09"))
        self.assertEqual(ledger.summary("L-3")["kitchen_reserved"], 1)


class Replay(unittest.TestCase):
    def test_workflow_loads_and_replays_its_first_two_steps(self):
        self.assertIsNone(replay(workflows, two_steps()).replay_failure)

    def test_reordered_code_cannot_replay_the_same_history(self):
        failure = replay(workflows_reordered, two_steps()).replay_failure
        self.assertIsNotNone(failure)
        print("\n  replay failure, as expected:", str(failure)[:160])


if __name__ == "__main__":
    unittest.main()
