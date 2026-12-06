"""A burger truck on a real RabbitMQ broker.

Start a broker first:

    docker run -d --name rabbit -p 5672:5672 rabbitmq:3-management

Then:

    python burger_truck.py            # every scenario, writes results.json
    python burger_truck.py crash      # just one

Scenarios: sync, workers, lost, crash, idempotent, deadletter, backlog
"""
import json
import multiprocessing as mp
import os
import sqlite3
import sys
import time

import pika

HOST = os.environ.get("RABBIT_HOST", "localhost")
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "grill.db")


# ---------------------------------------------------------------- helpers --
def connect():
    return pika.BlockingConnection(pika.ConnectionParameters(HOST, heartbeat=0))


def fresh_queue(name, arguments=None):
    conn = connect()
    ch = conn.channel()
    ch.queue_delete(name)
    ch.queue_declare(name, durable=True, arguments=arguments)
    conn.close()


def publish(queue, orders):
    conn = connect()
    ch = conn.channel()
    for order in orders:
        ch.basic_publish("", queue, json.dumps(order).encode(),
                         pika.BasicProperties(delivery_mode=2))  # 2 = keep on disk
    conn.close()


def depth(queue):
    conn = connect()
    n = conn.channel().queue_declare(queue, passive=True).method.message_count
    conn.close()
    return n


def reset_grill():
    """The grill is the side effect: one row per burger actually cooked."""
    if os.path.exists(DB):
        os.remove(DB)
    db = sqlite3.connect(DB)
    db.execute("CREATE TABLE cooked (order_id INTEGER, cook TEXT, redelivered INTEGER)")
    db.execute("CREATE TABLE done (order_id INTEGER PRIMARY KEY)")
    db.commit()
    db.close()


def cooked():
    db = sqlite3.connect(DB)
    rows = db.execute("SELECT order_id, cook, redelivered FROM cooked ORDER BY rowid").fetchall()
    db.close()
    return rows


def cook(name, queue, work_seconds=0.05, auto_ack=False, crash_on=None,
         crash_before_cooking=False, idempotent=False, fail_on=None, stop_after_idle=1.5, record=True):
    """One cook. Runs in its own process so it can really crash."""
    conn = connect()
    ch = conn.channel()
    ch.basic_qos(prefetch_count=1)  # one ticket in hand at a time
    db = sqlite3.connect(DB, timeout=10)
    for method, props, body in ch.consume(queue, auto_ack=auto_ack, inactivity_timeout=stop_after_idle):
        if method is None:
            break
        received = time.time()
        order = json.loads(body)
        oid = order["id"]
        if crash_on == oid and crash_before_cooking and not method.redelivered:
            os._exit(1)                       # dies holding the ticket
        if fail_on == oid:                    # a ticket nobody can cook
            ch.basic_nack(method.delivery_tag, requeue=True)
            continue
        if idempotent:
            try:
                db.execute("INSERT INTO done VALUES (?)", (oid,))
            except sqlite3.IntegrityError:    # seen this order before: skip the work
                db.rollback()
                ch.basic_ack(method.delivery_tag)
                continue
        time.sleep(max(0, work_seconds - (time.time() - received)))  # the job takes work_seconds
        if record:
            db.execute("INSERT INTO cooked VALUES (?,?,?)", (oid, name, int(method.redelivered)))
            db.commit()                       # the burger now exists
        if crash_on == oid and not crash_before_cooking and not method.redelivered:
            os._exit(1)                       # dies after cooking, before the ack
        if not auto_ack:
            ch.basic_ack(method.delivery_tag)
    conn.close()


def run_cooks(specs):
    procs = [mp.Process(target=cook, args=a, kwargs=k) for a, k in specs]
    for p in procs:
        p.start()
    for p in procs:
        p.join()


def orders(n, start=1):
    return [{"id": i, "item": "burger"} for i in range(start, start + n)]


# -------------------------------------------------------------- scenarios --
def scenario_sync():
    """Take the order and cook it before serving the next customer, or just pin the ticket up."""
    n, work = 10, 0.2
    t = time.time()
    for _ in orders(n):
        time.sleep(work)                      # window is blocked while it cooks
    sync_s = time.time() - t

    fresh_queue("orders")
    reset_grill()
    t = time.time()
    publish("orders", orders(n))
    window_free_s = time.time() - t
    t = time.time()
    run_cooks([(("cook-1", "orders"), {"work_seconds": work, "stop_after_idle": 0.5})])
    return {"orders": n, "seconds_per_burger": work,
            "sync_window_busy_s": round(sync_s, 3),
            "async_window_busy_s": round(window_free_s, 4),
            "async_all_cooked_s": round(time.time() - t - 0.5, 2),
            "cooked": len(cooked())}


def scenario_workers():
    """Same 40 tickets, one cook and then three."""
    out = {}
    for cooks in (1, 3):
        fresh_queue("orders")
        reset_grill()
        publish("orders", orders(40))
        t = time.time()
        run_cooks([((f"cook-{i + 1}", "orders"), {"work_seconds": 0.1, "stop_after_idle": 0.5}) for i in range(cooks)])
        per = {}
        for _, name, _ in cooked():
            per[name] = per.get(name, 0) + 1
        out[f"{cooks}_cooks"] = {"seconds": round(time.time() - t - 0.5, 2), "per_cook": per}
    return out


def scenario_lost():
    """At most once: the broker forgets the ticket the moment it hands it over."""
    fresh_queue("orders")
    reset_grill()
    publish("orders", orders(5))
    run_cooks([(("cook-1", "orders"), {"auto_ack": True, "crash_on": 3, "crash_before_cooking": True})])
    left = depth("orders")
    run_cooks([(("cook-2", "orders"), {"auto_ack": True})])
    ids = [r[0] for r in cooked()]
    return {"sent": [1, 2, 3, 4, 5], "cooked": ids, "never_cooked": sorted(set(range(1, 6)) - set(ids)),
            "left_in_queue_after_crash": left}


def scenario_crash(idempotent=False):
    """At least once: cook finishes order 3, dies before the ack, broker hands it out again."""
    fresh_queue("orders")
    reset_grill()
    publish("orders", orders(5))
    run_cooks([(("cook-1", "orders"), {"crash_on": 3, "idempotent": idempotent})])
    waiting = depth("orders")
    run_cooks([(("cook-2", "orders"), {"idempotent": idempotent})])
    rows = cooked()
    counts = {}
    for oid, _, _ in rows:
        counts[oid] = counts.get(oid, 0) + 1
    return {"sent": [1, 2, 3, 4, 5], "grill_log": [{"order": o, "cook": c, "redelivered": bool(r)} for o, c, r in rows],
            "times_cooked": counts, "back_in_queue_after_crash": waiting,
            "burgers_made": len(rows)}


def scenario_deadletter():
    """A ticket that fails every time is moved aside after 3 redeliveries."""
    conn = connect()
    ch = conn.channel()
    for q in ("orders.q", "orders.dead"):
        ch.queue_delete(q)
    ch.exchange_declare("dead", "fanout", durable=True)
    ch.queue_declare("orders.dead", durable=True)
    ch.queue_bind("orders.dead", "dead")
    ch.queue_declare("orders.q", durable=True, arguments={
        "x-queue-type": "quorum", "x-delivery-limit": 3, "x-dead-letter-exchange": "dead"})
    conn.close()
    reset_grill()
    publish("orders.q", orders(5))
    run_cooks([(("cook-1", "orders.q"), {"fail_on": 4, "stop_after_idle": 2})])
    conn = connect()
    ch = conn.channel()
    method, props, body = ch.basic_get("orders.dead", auto_ack=True)
    dead = json.loads(body) if body else None
    death = (props.headers or {}).get("x-death", [{}])[0] if props else {}
    conn.close()
    return {"cooked": [r[0] for r in cooked()], "main_queue_left": depth("orders.q"),
            "dead_letter_queue": dead, "reason": death.get("reason"),
            "delivery_limit": 3}


def _feeder(queue, rate, seconds):
    conn = connect()
    ch = conn.channel()
    start, sent = time.time(), 0
    while time.time() - start < seconds:
        due = int((time.time() - start) * rate)
        while sent < due:
            sent += 1
            ch.basic_publish("", queue, json.dumps({"id": sent}).encode())
        time.sleep(0.005)
    conn.close()


def scenario_backlog():
    """100 orders a second arriving, each cook finishes 20 a second. Watch the rail."""
    out = {}
    for cooks in (3, 5):
        fresh_queue("orders")
        reset_grill()
        seconds = 10
        feeder = mp.Process(target=_feeder, args=("orders", 100, seconds))
        workers = [mp.Process(target=cook, args=(f"cook-{i + 1}", "orders"),
                              kwargs={"work_seconds": 0.05, "stop_after_idle": 1.0, "record": False}) for i in range(cooks)]
        for w in workers:
            w.start()
        time.sleep(0.5)
        feeder.start()
        start, samples = time.time(), []
        for s in range(1, seconds + 1):
            time.sleep(max(0, start + s - time.time()))
            samples.append(depth("orders"))
        feeder.join()
        for w in workers:
            w.terminate()
        growth = round((samples[-1] - samples[1]) / (seconds - 2), 1)
        out[f"{cooks}_cooks"] = {"waiting_each_second": samples, "growth_per_second": growth,
                                 "predicted_growth_per_second": max(0, 100 - cooks * 20)}
    return out


SCENARIOS = {
    "sync": scenario_sync, "workers": scenario_workers, "lost": scenario_lost,
    "crash": scenario_crash, "idempotent": lambda: scenario_crash(idempotent=True),
    "deadletter": scenario_deadletter, "backlog": scenario_backlog,
}

if __name__ == "__main__":
    chosen = sys.argv[1:] or list(SCENARIOS)
    results = {}
    for name in chosen:
        results[name] = SCENARIOS[name]()
        print(f"\n== {name} ==\n{json.dumps(results[name], indent=1)}")
    if not sys.argv[1:]:
        json.dump(results, open("results.json", "w"), indent=1)
