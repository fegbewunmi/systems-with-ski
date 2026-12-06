"""Five ways to move data between a cache and a database, on real Redis and SQLite.

Start Redis first:

    docker run -d --name redis -p 6379:6379 redis:7

Then:

    python write_strategies.py            # every scenario, writes results.json
    python write_strategies.py partial    # one scenario

Scenarios: reads latency after stale partial loss

The last scenario, loss, shuts Redis down on purpose. Start it again afterwards
(docker start redis).
"""
import json
import os
import platform
import sqlite3
import statistics
import subprocess
import sys
import threading
import time

import redis

HOST = os.environ.get("REDIS_HOST", "localhost")
PORT = int(os.environ.get("REDIS_PORT", "6379"))
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "feeding.db")
QUEUE = "zoo:pending-writes"

r = redis.Redis(host=HOST, port=PORT, decode_responses=True)


def key(exhibit):
    return f"zoo:{exhibit}:feeding"


# ------------------------------------------------------------- the database --
def connect():
    db = sqlite3.connect(DB)
    db.execute("PRAGMA synchronous=FULL")        # a commit waits for the disk, like a real database
    return db


def reset(exhibits=("penguins", "otters", "lions")):
    """A fresh office file and an empty board."""
    if os.path.exists(DB):
        os.remove(DB)
    db = connect()
    db.execute("CREATE TABLE feeding (exhibit TEXT PRIMARY KEY, time TEXT)")
    db.executemany("INSERT INTO feeding VALUES (?, ?)", [(e, "15:00") for e in exhibits])
    db.commit()
    db.close()
    for k in r.scan_iter("zoo:*"):
        r.delete(k)


db_reads = [0]


def db_read(exhibit):
    db_reads[0] += 1
    db = connect()
    row = db.execute("SELECT time FROM feeding WHERE exhibit = ?", (exhibit,)).fetchone()
    db.close()
    return row[0] if row else None


def db_write(db, exhibit, when):
    db.execute("INSERT INTO feeding VALUES (?, ?) ON CONFLICT(exhibit) DO UPDATE SET time = excluded.time",
               (exhibit, when))
    db.commit()


# ----------------------------------------------------------- two ways to read --
def read_cache_aside(exhibit, ttl=60):
    """Cache-aside: the APPLICATION checks the cache, reads the database, fills the cache."""
    value = r.get(key(exhibit))
    if value is not None:
        return value
    value = db_read(exhibit)
    if value is not None:
        r.set(key(exhibit), value, ex=ttl)
    return value


class ReadThroughCache:
    """Read-through: the application only asks the cache. The CACHE LAYER loads what is missing.

    Redis does not load from your database by itself, so this small class is the cache layer.
    """

    def __init__(self, client, loader, ttl=60):
        self.client, self.loader, self.ttl = client, loader, ttl

    def get(self, exhibit):
        value = self.client.get(key(exhibit))
        if value is None:
            value = self.loader(exhibit)
            if value is not None:
                self.client.set(key(exhibit), value, ex=self.ttl)
        return value


feeding_times = ReadThroughCache(r, loader=db_read)


def read_through(exhibit):
    return feeding_times.get(exhibit)          # the application's whole read path


# -------------------------------------------------------- three ways to write --
def write_through(db, exhibit, when, ttl=60):
    """Database, then cache, then 'done'. Two systems, two steps: not one atomic action."""
    db_write(db, exhibit, when)
    r.set(key(exhibit), when, ex=ttl)


def write_around(db, exhibit, when, invalidate=True):
    """Database only. The cache is not filled on a write.

    An entry that is already cached still has to be dealt with: delete it here, or wait for its TTL.
    """
    db_write(db, exhibit, when)
    if invalidate:
        r.delete(key(exhibit))


def write_behind(exhibit, when, ttl=60):
    """Cache and a queue of pending writes, then 'done'. The database is updated later."""
    pipe = r.pipeline()
    pipe.set(key(exhibit), when, ex=ttl)
    pipe.rpush(QUEUE, json.dumps([exhibit, when]))
    pipe.execute()


def flush_pending(db, batch=200):
    """Move one batch of pending writes into the database. Returns how many it saved."""
    items = r.lrange(QUEUE, 0, batch - 1)
    if not items:
        return 0
    for item in items:
        exhibit, when = json.loads(item)
        db.execute("INSERT INTO feeding VALUES (?, ?) ON CONFLICT(exhibit) DO UPDATE SET time = excluded.time",
                   (exhibit, when))
    db.commit()                                 # one commit for the whole batch
    r.ltrim(QUEUE, len(items), -1)              # remove them from the queue only after the commit
    return len(items)


def _stats(samples):
    ms = sorted(s * 1000 for s in samples)
    return {"median_ms": round(statistics.median(ms), 3), "p95_ms": round(ms[int(len(ms) * 0.95)], 3)}


# ------------------------------------------------------------------ scenarios --
def scenario_reads():
    """Cache-aside and read-through give the same hits and misses. What differs is who does the loading."""
    out = {}
    for name, read in (("cache_aside", read_cache_aside), ("read_through", read_through)):
        reset()
        db_reads[0] = 0
        answers = [read("penguins") for _ in range(5)]
        out[name] = {"answers": answers, "database_reads": db_reads[0]}
        print(f"  {name:13} 5 reads -> {db_reads[0]} database read, answers {set(answers)}")
    return out


def scenario_latency(n=1000):
    """The same n changes with each strategy: how long does the caller wait for 'done'?"""
    out = {"writes": n}
    exhibits = [f"animal-{i}" for i in range(n)]

    def timed(fn):
        samples = []
        for i, e in enumerate(exhibits):
            t = time.perf_counter()
            fn(e, f"{9 + i % 8}:00")
            samples.append(time.perf_counter() - t)
        return samples

    reset()
    db = connect()
    out["database_only"] = _stats(timed(lambda e, w: db_write(db, e, w)))
    reset()
    db = connect()
    out["write_through"] = _stats(timed(lambda e, w: write_through(db, e, w)))
    reset()
    db = connect()
    out["write_around"] = _stats(timed(lambda e, w: write_around(db, e, w)))
    reset()
    db = connect()
    out["write_behind"] = _stats(timed(write_behind))
    t = time.perf_counter()
    while flush_pending(db):
        pass
    out["write_behind"]["flush_all_ms"] = round((time.perf_counter() - t) * 1000, 1)
    out["write_behind"]["rows_in_database_after_flush"] = db.execute(
        "SELECT COUNT(*) FROM feeding WHERE exhibit LIKE 'animal-%'").fetchone()[0]
    db.close()
    for name in ("database_only", "write_through", "write_around", "write_behind"):
        s = out[name]
        print(f"  {name:14} median {s['median_ms']:.3f} ms   p95 {s['p95_ms']:.3f} ms")
    print(f"  write-behind then saved all {n} to the database in {out['write_behind']['flush_all_ms']} ms (batches of 200)")
    return out


def scenario_after():
    """Read once before the change so the old value is cached. Change it. Read again."""
    out = {}
    for name in ("write_through", "write_around", "write_behind"):
        reset()
        db = connect()
        read_cache_aside("penguins")                         # 15:00 is now on the board
        if name == "write_through":
            write_through(db, "penguins", "14:00")
        elif name == "write_around":
            write_around(db, "penguins", "14:00")
        else:
            write_behind("penguins", "14:00")
        cached = r.get(key("penguins"))
        in_db_now = db_read("penguins")
        db_reads[0] = 0
        answer = read_cache_aside("penguins")
        out[name] = {"cache_after_write": cached, "database_right_after_write": in_db_now,
                     "next_read": answer, "next_read_was": "miss" if db_reads[0] else "hit"}
        print(f"  {name:14} cache {str(cached):6} database {in_db_now}  next read: {answer} ({out[name]['next_read_was']})")
        if name == "write_behind":
            flush_pending(db)
        db.close()
    return out


def scenario_stale(ttl=3):
    """Write-around WITHOUT invalidation: the entry that was already cached stays wrong until its TTL."""
    reset()
    db = connect()
    read_cache_aside("penguins", ttl=ttl)                    # cached: 15:00
    write_around(db, "penguins", "14:00", invalidate=False)
    start, stale_reads = time.time(), 0
    while read_cache_aside("penguins", ttl=ttl) != "14:00":
        stale_reads += 1
        time.sleep(0.05)
    waited = round(time.time() - start, 1)
    db.close()
    print(f"  no invalidation, {ttl} s TTL: {stale_reads} stale reads over {waited} s, then correct")
    return {"ttl_seconds": ttl, "stale_reads": stale_reads, "stale_seconds": waited}


CRASHING_WRITER = """
import sys, os
sys.path.insert(0, {here!r})
import write_strategies as w
db = w.connect()
w.db_write(db, "penguins", "14:00")      # step 1: the database commit succeeds
os._exit(1)                              # the process dies here
w.r.set(w.key("penguins"), "14:00")      # step 2: the cache update never runs
"""


def scenario_partial(ttl=3):
    """Write-through, and the writer dies between the database commit and the cache update."""
    reset()
    read_cache_aside("penguins", ttl=ttl)                    # cached: 15:00
    here = os.path.dirname(os.path.abspath(__file__))
    code = subprocess.run([sys.executable, "-c", CRASHING_WRITER.format(here=here)]).returncode
    in_db, in_cache = db_read("penguins"), r.get(key("penguins"))
    start, stale_reads = time.time(), 0
    while read_cache_aside("penguins", ttl=ttl) != "14:00":
        stale_reads += 1
        time.sleep(0.05)
    waited = round(time.time() - start, 1)
    print(f"  writer exited with code {code} after the commit")
    print(f"  database {in_db}   cache {in_cache}   -> they disagree")
    print(f"  {stale_reads} stale reads over {waited} s until the {ttl} s TTL expired")
    return {"writer_exit_code": code, "database": in_db, "cache": in_cache, "ttl_seconds": ttl,
            "stale_reads": stale_reads, "stale_seconds": waited}


def scenario_loss(n=1000, flush_every=0.2, stop_after=0.5):
    """Write-behind: n changes are acknowledged, then Redis stops before they are all saved."""
    reset(exhibits=())
    db = connect()
    exhibits = [f"animal-{i}" for i in range(n)]
    for e in exhibits:
        write_behind(e, "14:00")                              # every one of these returned 'done'
    acknowledged = n
    start = time.time()
    while time.time() - start < stop_after:                   # the background saver gets a little time
        flush_pending(db, batch=100)
        time.sleep(flush_every)
    try:
        r.shutdown(nosave=True)                               # Redis stops. Nothing was saved to its disk.
    except redis.exceptions.ConnectionError:
        pass
    saved = db.execute("SELECT COUNT(*) FROM feeding").fetchone()[0]
    db.close()
    print(f"  {acknowledged} writes acknowledged, {saved} reached the database, {acknowledged - saved} lost")
    print("  Redis is now stopped. Start it again: docker start redis")
    return {"acknowledged": acknowledged, "saved_to_database": saved, "lost": acknowledged - saved,
            "flush_batch": 100, "flush_every_seconds": flush_every, "stopped_after_seconds": stop_after}


SCENARIOS = {"reads": scenario_reads, "latency": scenario_latency, "after": scenario_after,
             "stale": scenario_stale, "partial": scenario_partial, "loss": scenario_loss}


def main():
    wanted = sys.argv[1:] or list(SCENARIOS)
    r.ping()
    results = {"environment": {"redis": r.info()["redis_version"], "python": platform.python_version(),
                               "sqlite": sqlite3.sqlite_version, "cpus": os.cpu_count(),
                               "note": "Redis and SQLite on the same machine"}}
    for name in wanted:
        print(f"\n== {name} ==")
        results[name] = SCENARIOS[name]()
    if len(wanted) == len(SCENARIOS):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results.json"), "w") as f:
            json.dump(results, f, indent=2)
        print("\nwrote results.json")


if __name__ == "__main__":
    main()
