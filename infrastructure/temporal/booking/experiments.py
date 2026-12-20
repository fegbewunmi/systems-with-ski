"""The Temporal lesson's experiments. Each one starts its own workers, its own ledger and its own task queue,
so one failing does not disturb another.

    python -m booking.experiments t2          (the run script calls this once per experiment)

A Temporal development server must already be listening on localhost:7233.
Each experiment prints what it is doing and writes <id>.json next to its ledger."""
import asyncio
import json
import os
import signal
import subprocess
import sys
import time

from temporalio.api.enums.v1 import EventType
from temporalio.client import Client, WorkflowFailureError

OUT = os.environ.get("OUT", "results")
ADDRESS = os.environ.get("TEMPORAL_ADDRESS", "localhost:7233")
T0 = time.time()
status = lambda outcome: (outcome.get("result") or {}).get("status")      # "confirmed", "failed_refunded", ... or None if the workflow failed


def say(text):
    print(f"[{time.time() - T0:6.1f}s] {text}", flush=True)


class Lab:
    """One experiment's private world: a folder with a ledger and fault switches, a task queue, and the workers it started."""

    def __init__(self, name):
        self.name = name
        self.dir = os.path.join(OUT, name)
        os.makedirs(os.path.join(self.dir, "faults"), exist_ok=True)
        self.ledger = os.path.join(self.dir, "ledger.db")
        for old in (self.ledger,):
            if os.path.exists(old):
                os.remove(old)
        for old in os.listdir(os.path.join(self.dir, "faults")):
            os.remove(os.path.join(self.dir, "faults", old))
        self.queue = f"{name}-{int(time.time())}"
        self.workers = []
        self.n = 0
        self.failed = 0
        os.environ["LEDGER"] = self.ledger
        from . import ledger
        ledger.PATH = self.ledger

    def env(self, **extra):
        return dict(os.environ, LEDGER=self.ledger, FAULTS=os.path.join(self.dir, "faults"), TASK_QUEUE=self.queue, TEMPORAL_ADDRESS=ADDRESS, PYTHONUNBUFFERED="1", **extra)

    def fault(self, name, value="1"):
        open(os.path.join(self.dir, "faults", name), "w").write(str(value))

    def clear(self, name):
        path = os.path.join(self.dir, "faults", name)
        if os.path.exists(path):
            os.remove(path)

    def start_worker(self, variant=""):
        self.n += 1
        log = open(os.path.join(self.dir, f"worker-{self.n}.log"), "w")
        proc = subprocess.Popen([sys.executable, "-m", "booking.worker"], env=self.env(VARIANT=variant), stdout=log, stderr=subprocess.STDOUT)
        self.workers.append(proc)
        time.sleep(2.5)                      # give it time to connect and start polling
        say(f"worker {self.n} started (pid {proc.pid}{', code: ' + variant if variant else ''})")
        return proc

    def kill(self, proc):
        """kill -9: no warning, no clean shutdown."""
        if proc.poll() is None:
            proc.send_signal(signal.SIGKILL)
            proc.wait()
        say(f"worker pid {proc.pid} killed")

    def stop_all(self):
        for proc in self.workers:
            if proc.poll() is None:
                proc.kill()
                proc.wait()

    def summary(self, booking):
        from . import ledger
        ledger.PATH = self.ledger
        return ledger.summary(booking)

    def booking(self, booking_id, **changes):
        return dict({"id": booking_id, "customer": "Okoro", "guests": 60, "deposit": 300.0, "date": "2026-06-20", "reminder_after_s": 3, "use_key": True}, **changes)

    async def start(self, client, booking):
        say(f"booking {booking['id']} started")
        return await client.start_workflow("Booking", booking, id=f"{booking['id']}-{self.queue}", task_queue=self.queue)

    def save(self, result, checks):
        """Write the measurements, then judge them. `checks` is a list of (what should be true, whether it was)."""
        result["assertions"] = [{"expected": what, "held": bool(held)} for what, held in checks]
        json.dump(result, open(os.path.join(OUT, f"{self.name}.json"), "w"), indent=1, default=str)
        print(json.dumps(result, indent=1, default=str), flush=True)
        for what, held in checks:
            print(("ASSERT ok:     " if held else "ASSERT FAILED: ") + what, flush=True)
        self.failed = sum(not held for _, held in checks)


async def history(handle):
    """The event history as a list of (id, event name, detail)."""
    names, events = {}, []
    full = await handle.fetch_history()
    for e in full.events:
        kind, detail = EventType.Name(e.event_type).replace("EVENT_TYPE_", ""), ""
        if kind == "ACTIVITY_TASK_SCHEDULED":
            names[e.event_id] = e.activity_task_scheduled_event_attributes.activity_type.name
            detail = names[e.event_id]
        elif kind == "ACTIVITY_TASK_STARTED":
            a = e.activity_task_started_event_attributes
            detail = f"{names.get(a.scheduled_event_id, '?')} attempt {a.attempt}"
        elif kind == "ACTIVITY_TASK_COMPLETED":
            detail = names.get(e.activity_task_completed_event_attributes.scheduled_event_id, "?")
        elif kind == "ACTIVITY_TASK_FAILED":
            a = e.activity_task_failed_event_attributes
            detail = f"{names.get(a.scheduled_event_id, '?')}: {a.failure.message}"
        elif kind == "ACTIVITY_TASK_TIMED_OUT":
            detail = names.get(e.activity_task_timed_out_event_attributes.scheduled_event_id, "?")
        elif kind == "WORKFLOW_TASK_FAILED":
            detail = e.workflow_task_failed_event_attributes.failure.message
        elif kind == "WORKFLOW_EXECUTION_SIGNALED":
            detail = e.workflow_execution_signaled_event_attributes.signal_name
        elif kind == "TIMER_STARTED":
            detail = f"{e.timer_started_event_attributes.start_to_fire_timeout.seconds}s"
        events.append((e.event_id, kind, detail))
    return events


async def wait_for(handle, kind, detail="", timeout=60):
    """Wait until the server's own history contains an event. This is how the experiments know a fact was RECORDED."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        for event in await history(handle):
            if event[1] == kind and detail in event[2]:
                return event
        await asyncio.sleep(0.3)
    raise TimeoutError(f"no {kind} {detail} in the history after {timeout}s")


def wait_ledger(lab, booking, test, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        s = lab.summary(booking)
        if test(s):
            return s
        time.sleep(0.2)
    raise TimeoutError("the ledger never showed what the experiment was waiting for")


async def finish(handle, timeout=120):
    try:
        return {"result": await asyncio.wait_for(handle.result(), timeout)}
    except WorkflowFailureError as error:
        cause = error.cause
        return {"workflow_failed": str(cause), "because": str(getattr(cause, "cause", ""))}
    except asyncio.TimeoutError:
        return {"still_running_after_s": timeout}


def show(events):
    return [f"{i:>3}  {kind:<34} {detail}" for i, kind, detail in events]


def gaps(attempts, activity):
    times = [a["at"] for a in attempts if a["activity"] == activity]
    return [round(b - a, 1) for a, b in zip(times, times[1:])]


# ---------------------------------------------------------------- the experiments
async def t0(client, lab):
    """Walt's plain script, stopped after the deposit. No Temporal involved."""
    env = lab.env()
    subprocess.run([sys.executable, "-m", "booking.plain_script", "B-0", "crash"], env=env)
    after_crash = lab.summary("B-0")
    say("the script is started again, as a restarted server would start it")
    subprocess.run([sys.executable, "-m", "booking.plain_script", "B-0"], env=env)
    again = lab.summary("B-0")
    lab.save({"after_the_crash": {k: after_crash[k] for k in ("deposit_charges", "kitchen_reserved", "emails")},
              "after_running_the_script_again": {k: v for k, v in again.items() if k != "attempts"}},
             [("after the crash: one deposit taken and no kitchen reserved", after_crash["deposit_charges"] == 1 and after_crash["kitchen_reserved"] == 0),
              ("after the restart: the plain script charged the deposit a second time", again["deposit_charges"] == 2)])


async def t1(client, lab):
    """One booking, start to finish, and the history Temporal recorded."""
    lab.start_worker()
    started = time.time()
    handle = await lab.start(client, lab.booking("B-1"))
    outcome = await finish(handle)
    events = await history(handle)
    s = lab.summary("B-1")
    lab.save({"outcome": outcome, "seconds": round(time.time() - started, 1), "events": len(events), "history": show(events),
              "ledger": {k: v for k, v in s.items() if k != "attempts"}},
             [("the booking ended confirmed", status(outcome) == "confirmed"),
              ("one deposit, one balance, one kitchen reservation, one reminder", (s["deposit_charges"], s["balance_charges"], s["kitchen_reserved"], len(s["emails"])) == (1, 1, 1, 1)),
              ("every activity ran exactly once", all(a["attempt"] == 1 for a in s["attempts"]))])


async def t2(client, lab):
    """Kill the worker after the deposit and the reservation were RECORDED, while the booking waits. Start a new worker."""
    first = lab.start_worker()
    handle = await lab.start(client, lab.booking("B-2", reminder_after_s=15))
    await wait_for(handle, "ACTIVITY_TASK_COMPLETED", "charge")
    await wait_for(handle, "ACTIVITY_TASK_COMPLETED", "reserve_kitchen")
    await wait_for(handle, "TIMER_STARTED")
    say("history shows: deposit completed, kitchen completed, timer started")
    lab.kill(first)
    killed = time.time()
    await asyncio.sleep(3)
    describe = await handle.describe()
    say(f"with no worker at all, the booking's status is: {describe.status.name}")
    second = lab.start_worker()
    outcome = await finish(handle)
    s = lab.summary("B-2")
    lab.save({"status_with_no_worker": describe.status.name, "outcome": outcome, "seconds_from_kill_to_finished": round(time.time() - killed, 1),
              "deposit_charges": s["deposit_charges"], "kitchen_reserved": s["kitchen_reserved"],
              "who_ran_what": [f"{a['activity']} attempt {a['attempt']} by pid {a['pid']}" for a in s["attempts"]],
              "first_worker_pid": first.pid, "second_worker_pid": second.pid, "history": show(await history(handle))},
             [("with no worker, the booking was still RUNNING, not failed", describe.status.name == "RUNNING"),
              ("the booking finished confirmed after a new worker started", status(outcome) == "confirmed"),
              ("the deposit was charged once", s["deposit_charges"] == 1),
              ("the kitchen was reserved once", s["kitchen_reserved"] == 1),
              ("the new worker did not run the deposit or the reservation again", all(a["pid"] == first.pid for a in s["attempts"] if a["activity"] in ("charge_deposit", "reserve_kitchen")))])


async def t3(client, lab):
    """Change the order of two steps while a booking is in flight."""
    first = lab.start_worker()
    handle = await lab.start(client, lab.booking("B-3", reminder_after_s=40))
    await wait_for(handle, "TIMER_STARTED")
    lab.kill(first)
    changed = lab.start_worker(variant="reordered")
    say("a signal makes the new worker pick the booking up and replay it")
    await handle.signal("change_guests", 65)
    failed = await wait_for(handle, "WORKFLOW_TASK_FAILED", timeout=40)
    say("the changed code could not replay the history")
    status_while_blocked = (await handle.describe()).status.name
    lab.kill(changed)
    say("the original code is put back")
    lab.start_worker()
    outcome = await finish(handle)
    deposits = lab.summary("B-3")["deposit_charges"]
    lab.save({"error_from_the_changed_code": failed[2], "booking_status_while_blocked": status_while_blocked, "after_restoring_the_original_code": outcome,
              "deposit_charges": deposits},
             [("the changed code was rejected with a non-determinism error", "ondetermin" in failed[2]),
              ("the booking was blocked, not failed", status_while_blocked == "RUNNING"),
              ("with the original code back, the booking finished confirmed", status(outcome) == "confirmed"),
              ("the deposit was still charged only once", deposits == 1)])


async def t4(client, lab):
    """The payment provider fails three times. Then a declined card, which must not be retried."""
    lab.start_worker()
    lab.fault("payment_down", 3)
    handle = await lab.start(client, lab.booking("B-4"))
    outcome = await finish(handle)
    s = lab.summary("B-4")
    declined = await lab.start(client, lab.booking("B-4d", customer="Declined"))
    declined_outcome = await finish(declined)
    d = lab.summary("B-4d")
    lab.save({"provider_down_3_times": {"outcome": outcome, "attempts_at_the_deposit": len([a for a in s["attempts"] if a["activity"] == "charge_deposit"]),
                                        "seconds_between_attempts": gaps(s["attempts"], "charge_deposit"), "deposit_charges": s["deposit_charges"]},
              "declined_card": {"outcome": declined_outcome, "attempts_at_the_deposit": len(d["attempts"]), "deposit_charges": d["deposit_charges"]},
              "retry_policy": "first retry after 1 s, doubling, capped at 10 s, at most 6 attempts, never for CardDeclined"},
             [("three failures then success: four attempts at the deposit", len([a for a in s["attempts"] if a["activity"] == "charge_deposit"]) == 4),
              ("the deposit was charged once", s["deposit_charges"] == 1),
              ("each wait was longer than the one before", (lambda g: len(g) == 3 and g[0] < g[1] < g[2])(gaps(s["attempts"], "charge_deposit"))),
              ("the booking finished confirmed", status(outcome) == "confirmed"),
              ("a declined card was tried once and never retried", len(d["attempts"]) == 1),
              ("a declined card moved no money and the booking failed", d["deposit_charges"] == 0 and "workflow_failed" in declined_outcome)])


async def kill_mid_activity(client, lab, booking_id, **settings):
    lab.fault("slow_reserve", 8)
    worker = lab.start_worker()
    handle = await lab.start(client, lab.booking(booking_id, **settings))
    wait_ledger(lab, booking_id, lambda s: any(a["activity"] == "reserve_kitchen" for a in s["attempts"]))
    await asyncio.sleep(1.5)
    lab.kill(worker)
    killed = time.time()
    lab.start_worker()
    s = wait_ledger(lab, booking_id, lambda s: len([a for a in s["attempts"] if a["activity"] == "reserve_kitchen"]) >= 2, timeout=90)
    second = [a for a in s["attempts"] if a["activity"] == "reserve_kitchen"][1]["at"]
    lab.clear("slow_reserve")
    outcome = await finish(handle)
    lab.stop_all()
    return {"settings": settings, "seconds_from_kill_to_second_attempt": round(second - killed, 1), "outcome": outcome, "kitchen_reserved": lab.summary(booking_id)["kitchen_reserved"]}


async def t5(client, lab):
    """Kill a worker in the middle of a slow activity: with a heartbeat, and without one."""
    with_heartbeat = await kill_mid_activity(client, lab, "B-5h", heartbeat_s=2, reserve_s=30)
    without = await kill_mid_activity(client, lab, "B-5n", reserve_s=14)
    fast, slow = with_heartbeat["seconds_from_kill_to_second_attempt"], without["seconds_from_kill_to_second_attempt"]
    lab.save({"with_a_2s_heartbeat_timeout": with_heartbeat, "with_only_a_14s_time_limit": without},
             [("with a heartbeat the retry started sooner than without one", fast < slow),
              ("both bookings finished confirmed", status(with_heartbeat["outcome"]) == "confirmed" and status(without["outcome"]) == "confirmed"),
              ("the kitchen was reserved once each time, although the step ran twice", with_heartbeat["kitchen_reserved"] == 1 and without["kitchen_reserved"] == 1)])


async def unrecorded(client, lab, booking_id, use_key):
    lab.fault("crash_after_charge", 1)
    dying = lab.start_worker()
    handle = await lab.start(client, lab.booking(booking_id, use_key=use_key, charge_s=4))
    dying.wait(timeout=30)
    say(f"worker pid {dying.pid} charged the card and died before reporting (exit code {dying.returncode})")
    before = [e for e in await history(handle) if e[1].startswith("ACTIVITY")]
    lab.start_worker()
    outcome = await finish(handle)
    s = lab.summary(booking_id)
    return {"idempotency_key": use_key, "history_right_after_the_crash": show(before), "deposit_charges": s["deposit_charges"], "money_taken": s["money_taken"],
            "attempts_at_the_deposit": [f"attempt {a['attempt']} by pid {a['pid']}" for a in s["attempts"] if a["activity"] == "charge_deposit"], "outcome": outcome,
            "history": show([e for e in await history(handle) if e[1].startswith("ACTIVITY")])}


async def t6(client, lab):
    """The charge succeeds, and the worker dies before Temporal hears about it. Without a key, then with one."""
    without = await unrecorded(client, lab, "B-6n", use_key=False)
    lab.stop_all()
    with_key = await unrecorded(client, lab, "B-6k", use_key=True)
    lab.save({"without_a_key": without, "with_a_key": with_key, "note": "the payment system here is simulated: a SQLite file, no real provider and no real money"},
             [("without a key, the customer was charged twice", without["deposit_charges"] == 2),
              ("with a key, the customer was charged once", with_key["deposit_charges"] == 1),
              ("in both runs the deposit step was attempted twice", len(without["attempts_at_the_deposit"]) == 2 and len(with_key["attempts_at_the_deposit"]) == 2),
              ("right after the crash, the history had no completion for the charge", not any("COMPLETED" in line and "charge" in line for line in with_key["history_right_after_the_crash"])),
              ("both bookings still finished confirmed", status(without["outcome"]) == "confirmed" and status(with_key["outcome"]) == "confirmed")])


async def timer(client, lab, booking_id, down_for):
    worker = lab.start_worker()
    handle = await lab.start(client, lab.booking(booking_id, reminder_after_s=20))
    await wait_for(handle, "TIMER_STARTED")
    set_at = time.time()
    lab.kill(worker)
    say(f"no workers at all for {down_for}s of a 20s timer")
    await asyncio.sleep(down_for)
    launched_at = time.time()            # the moment a worker process exists again (start_worker then waits 2.5 s before returning)
    lab.start_worker()
    await finish(handle)
    from . import ledger
    sent = ledger.connect().execute("select at from emails where booking=?", (booking_id,)).fetchone()[0]
    lab.stop_all()
    return {"timer_seconds": 20, "worker_launched_after_s": round(launched_at - set_at, 1), "reminder_sent_after_s": round(sent - set_at, 1),
            "reminder_after_worker_launch_s": round(sent - launched_at, 1)}


async def t7(client, lab):
    """A timer keeps counting while every worker is down."""
    early, late = await timer(client, lab, "B-7a", 6), await timer(client, lab, "B-7b", 28)
    lab.save({"workers_back_before_the_timer_ends": early, "workers_back_after_the_timer_ended": late},
             [("with workers back in time, the reminder went out when the 20 s timer ended (within 5 s)", 19 <= early["reminder_sent_after_s"] <= 25),
              ("with workers back late, the timer had already ended (they came back after 20 s)", late["worker_launched_after_s"] > 20),
              ("with workers back late, the reminder went out after a worker was launched, and within 8 s of that", 0 <= late["reminder_after_worker_launch_s"] <= 8)])


async def t8(client, lab):
    """A signal changes a waiting booking. A query asks where it is."""
    lab.start_worker()
    handle = await lab.start(client, lab.booking("B-8", reminder_after_s=12))
    await wait_for(handle, "TIMER_STARTED")
    before = await handle.query("status")
    say(f"query: {before}")
    await handle.signal("change_guests", 70)
    await asyncio.sleep(1)
    after = await handle.query("status")
    say(f"signal sent, query again: {after}")
    outcome = await finish(handle)
    s = lab.summary("B-8")
    lab.save({"query_before": before, "query_after_the_signal": after, "outcome": outcome, "emails": s["emails"], "money_taken": s["money_taken"],
              "signal_in_history": [line for line in show(await history(handle)) if "SIGNALED" in line]},
             [("the query answered 60 guests before the signal", before["guests"] == 60),
              ("the query answered 70 guests after the signal", after["guests"] == 70),
              ("the query did not change the step the booking was on", before["step"] == after["step"]),
              ("the customer was charged for 70 guests in total (70 x 30 = 2100)", abs(s["money_taken"] - 2100.0) < 0.01),
              ("the signal is in the event history", any("SIGNALED" in line for line in show(await history(handle))))])


async def t9(client, lab):
    """Deposit taken, kitchen full for good: refund and tell staff. Then the same with a crash after the refund, and with refunds down."""
    lab.start_worker()
    full = lab.booking("B-9", date="2026-05-09")
    handle = await lab.start(client, full)
    plain = {"outcome": await finish(handle), "ledger": {k: v for k, v in lab.summary("B-9").items() if k != "attempts"},
             "attempts_at_the_kitchen": len([a for a in lab.summary("B-9")["attempts"] if a["activity"] == "reserve_kitchen"]),
             "history": show([e for e in await history(handle) if e[1].startswith("ACTIVITY")])}
    lab.stop_all()

    lab.fault("crash_after_refund", 1)
    dying = lab.start_worker()
    handle = await lab.start(client, lab.booking("B-9c", date="2026-05-09"))
    dying.wait(timeout=30)
    say("the worker refunded the deposit and died before reporting")
    lab.start_worker()
    crashed = {"outcome": await finish(handle), "ledger": {k: v for k, v in lab.summary("B-9c").items() if k != "attempts"},
               "attempts_at_the_refund": len([a for a in lab.summary("B-9c")["attempts"] if a["activity"] == "refund_deposit"])}

    lab.fault("refund_down")
    handle = await lab.start(client, lab.booking("B-9r", date="2026-05-09"))
    stuck = {"outcome": await finish(handle), "ledger": {k: v for k, v in lab.summary("B-9r").items() if k != "attempts"}}
    lab.save({"kitchen_full": plain, "kitchen_full_and_worker_dies_after_refunding": crashed, "kitchen_full_and_refunds_are_down": stuck},
             [("kitchen full: the booking ended cancelled and refunded", status(plain["outcome"]) == "failed_refunded"),
              ("kitchen full: one deposit, one refund, no money kept, staff told", (plain["ledger"]["deposit_charges"], plain["ledger"]["refunds"], plain["ledger"]["money_taken"], len(plain["ledger"]["staff_notes"])) == (1, 1, 0, 1)),
              ("a full kitchen was not retried", plain["attempts_at_the_kitchen"] == 1),
              ("worker died after refunding: the refund step ran twice but one refund was made", crashed["attempts_at_the_refund"] >= 2 and crashed["ledger"]["refunds"] == 1),
              ("refunds down: the booking ended as needing a person, with the deposit still held and a note to staff", status(stuck["outcome"]) == "needs_reconciliation" and stuck["ledger"]["refunds"] == 0 and len(stuck["ledger"]["staff_notes"]) == 1)])


EXPERIMENTS = {"t0": t0, "t1": t1, "t2": t2, "t3": t3, "t4": t4, "t5": t5, "t6": t6, "t7": t7, "t8": t8, "t9": t9}


async def main(name):
    lab = Lab(name)
    client = None if name == "t0" else await Client.connect(ADDRESS)
    try:
        print(f"{name}: {EXPERIMENTS[name].__doc__}", flush=True)
        await EXPERIMENTS[name](client, lab)
    finally:
        lab.stop_all()
    sys.exit(3 if lab.failed else 0)          # 3 tells the run script "it ran, and an assertion did not hold"


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
