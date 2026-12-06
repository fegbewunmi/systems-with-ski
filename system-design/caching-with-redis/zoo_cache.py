"""The zoo information desk, on a real Redis server in front of a real database.

Start Redis first:

    docker run -d --name redis -p 6379:6379 redis:7

Then:

    python zoo_cache.py              # every scenario, writes results.json (about 2 minutes)
    python zoo_cache.py stampede     # one scenario

Scenarios: commands latency hitrate stale invalidate eviction stampede
           penetration avalanche down layers
"""
import json
import os
import platform
import random
import signal
import sqlite3
import statistics
import sys
import threading
import time

import redis
from redis.backoff import NoBackoff
from redis.retry import Retry

HOST = os.environ.get("REDIS_HOST", "localhost")
PORT = int(os.environ.get("REDIS_PORT", "6379"))
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "zoo.db")
EXHIBITS = ["penguins", "lions", "otters", "giraffes", "reptiles", "aviary", "pandas", "seals"]

r = redis.Redis(host=HOST, port=PORT, decode_responses=True)


# ------------------------------------------------------------- the database --
def build_database():
    """The office filing cabinet: feeding times, and 1.5 million visit records."""
    if os.path.exists(DB):
        return
    rng = random.Random(1)
    db = sqlite3.connect(DB)
    db.execute("CREATE TABLE feeding (exhibit TEXT PRIMARY KEY, time TEXT)")
    db.executemany("INSERT INTO feeding VALUES (?, ?)", [(e, "15:00") for e in EXHIBITS])
    db.execute("CREATE TABLE visits (exhibit TEXT, minute INTEGER, visitors INTEGER)")
    db.executemany("INSERT INTO visits VALUES (?, ?, ?)",
                   [(rng.choice(EXHIBITS), rng.randrange(600), rng.randrange(5)) for _ in range(1_500_000)])
    db.execute("CREATE INDEX visits_by_exhibit ON visits (exhibit)")
    db.execute("CREATE TABLE facts (id INTEGER PRIMARY KEY, answer TEXT)")      # 2,000 things visitors ask
    db.executemany("INSERT INTO facts VALUES (?, ?)", [(i, f"answer {i}") for i in range(2000)])
    db.commit()
    db.close()


db_queries = [0]
_count_lock = threading.Lock()


def _connect():
    return sqlite3.connect(DB, timeout=30)


def db_feeding_time(exhibit):
    """A cheap query: one row, found through the primary key index."""
    with _count_lock:
        db_queries[0] += 1
    db = _connect()
    row = db.execute("SELECT time FROM feeding WHERE exhibit = ?", (exhibit,)).fetchone()
    db.close()
    return row[0] if row else None


def db_busiest_hour(exhibit):
    """An expensive query: it has to add up every visit record for the exhibit, index or not."""
    with _count_lock:
        db_queries[0] += 1
    db = _connect()
    row = db.execute("SELECT minute / 60, SUM(visitors) FROM visits WHERE exhibit = ? "
                     "GROUP BY minute / 60 ORDER BY 2 DESC LIMIT 1", (exhibit,)).fetchone()
    db.close()
    return f"{9 + row[0]}:00" if row else None


def db_set_feeding_time(exhibit, value):
    db = _connect()
    db.execute("UPDATE feeding SET time = ? WHERE exhibit = ?", (value, exhibit))
    db.commit()
    db.close()


# -------------------------------------------------------------- cache-aside --
def get_busiest_hour(exhibit, ttl=60, cache=r):
    """Cache-aside: check the cache; on a miss read the database, then fill the cache."""
    key = f"zoo:{exhibit}:busiest"
    value = cache.get(key)
    if value is not None:
        return value, "hit"
    value = db_busiest_hour(exhibit)
    cache.set(key, value, ex=ttl)
    return value, "miss"


def get_feeding_time(exhibit, ttl=60):
    key = f"zoo:{exhibit}:feeding"
    value = r.get(key)
    if value is not None:
        return value, "hit"
    value = db_feeding_time(exhibit)
    r.set(key, value, ex=ttl)
    return value, "miss"


def db_fact(i):
    with _count_lock:
        db_queries[0] += 1
    db = _connect()
    row = db.execute("SELECT answer FROM facts WHERE id = ?", (i,)).fetchone()
    db.close()
    return row[0]


def get_fact(i, ttl=60):
    key = f"zoo:fact:{i}"
    value = r.get(key)
    if value is not None:
        return value, "hit"
    value = db_fact(i)
    r.set(key, value, ex=ttl)
    return value, "miss"


def timed(fn, *args, repeats=200):
    out = []
    for _ in range(repeats):
        t = time.perf_counter()
        fn(*args)
        out.append((time.perf_counter() - t) * 1000)
    out.sort()
    return {"median_ms": round(statistics.median(out), 4), "p95_ms": round(out[int(len(out) * 0.95)], 4)}


# ---------------------------------------------------------------- scenarios --
def scenario_commands():
    """The four Redis commands the whole lesson is built on."""
    r.flushall()
    log = [("SET zoo:penguins:feeding 15:00 EX 60", r.set("zoo:penguins:feeding", "15:00", ex=60)),
           ("GET zoo:penguins:feeding", r.get("zoo:penguins:feeding")),
           ("TTL zoo:penguins:feeding", r.ttl("zoo:penguins:feeding")),
           ("DEL zoo:penguins:feeding", r.delete("zoo:penguins:feeding")),
           ("GET zoo:penguins:feeding", r.get("zoo:penguins:feeding"))]
    return [{"command": c, "reply": "OK" if v is True else "(nil)" if v is None else v} for c, v in log]


def scenario_latency():
    """How long does each kind of read take? Median and 95th percentile."""
    r.flushall()
    r.set("zoo:penguins:busiest", "13:00")
    return {"cheap_indexed_lookup": timed(db_feeding_time, "penguins"),
            "expensive_report": timed(db_busiest_hour, "penguins", repeats=30),
            "redis_get": timed(r.get, "zoo:penguins:busiest", repeats=2000),
            "note": "Redis and SQLite are both on this machine. Across a network each adds its own round trip."}


def scenario_hitrate():
    """10,000 questions about 2,000 different things. A few get most of the traffic, as real traffic does."""
    r.flushall()
    db_queries[0] = 0
    rng = random.Random(7)
    weights = [1 / (i + 1) for i in range(2000)]           # the 1st is asked twice as often as the 2nd, and so on
    asked = rng.choices(range(2000), weights, k=10_000)
    hits = sum(get_fact(i)[1] == "hit" for i in asked)
    return {"requests": 10_000, "different_questions_asked": len(set(asked)), "hits": hits, "misses": 10_000 - hits,
            "hit_rate": round(hits / 10_000, 4), "database_queries": db_queries[0]}


def scenario_stale():
    """The feeding time changes in the database. How long does the cache keep the old one?"""
    r.flushall()
    db_set_feeding_time("penguins", "15:00")
    get_feeding_time("penguins", ttl=5)                 # cached: 15:00, for 5 seconds
    time.sleep(1)
    db_set_feeding_time("penguins", "14:00")            # the office changes the file
    timeline = []
    for second in range(7):
        value, how = get_feeding_time("penguins", ttl=5)
        timeline.append({"seconds_after_change": second, "answer": value, "from": how})
        time.sleep(1)
    stale = sum(t["answer"] == "15:00" for t in timeline)
    db_set_feeding_time("penguins", "15:00")
    return {"ttl_seconds": 5, "timeline": timeline, "seconds_served_stale": stale}


def scenario_invalidate():
    """Same change, but the code deletes the cached entry right after the database commit."""
    r.flushall()
    db_set_feeding_time("penguins", "15:00")
    before = get_feeding_time("penguins")
    db_set_feeding_time("penguins", "14:00")            # 1. commit to the database first
    r.delete("zoo:penguins:feeding")                    # 2. then delete the cached copy
    after = get_feeding_time("penguins")
    db_set_feeding_time("penguins", "15:00")
    return {"before_change": before, "first_read_after_change": after}


def scenario_eviction():
    """A 2 MB cache, 20,000 entries. 100 'popular' entries are written first and read often."""
    out = {}
    for policy in ("allkeys-lru", "allkeys-lfu"):
        r.flushall()
        r.config_set("maxmemory", "2mb")
        r.config_set("maxmemory-policy", policy)
        for i in range(100):
            r.set(f"popular:{i}", "x" * 100)
        for _ in range(20):                              # read the popular ones 20 times each
            for i in range(100):
                r.get(f"popular:{i}")
        for i in range(20_000):                          # then a flood of entries nobody reads again
            r.set(f"oneoff:{i}", "x" * 100)
        out[policy] = {"entries_kept": r.dbsize(), "evicted": r.info()["evicted_keys"],
                       "popular_survivors": sum(r.exists(f"popular:{i}") for i in range(100)),
                       "first_oneoff_present": bool(r.exists("oneoff:0")),
                       "last_oneoff_present": bool(r.exists("oneoff:19999"))}
        r.config_resetstat()
    r.config_set("maxmemory", "0")
    r.config_set("maxmemory-policy", "noeviction")
    return out


def _burst(fn, n=50):
    r.flushall()
    db_queries[0] = 0
    threads = [threading.Thread(target=fn, args=("lions",)) for _ in range(n)]
    start = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return {"requests": n, "database_queries": db_queries[0], "seconds": round(time.perf_counter() - start, 2)}


def get_with_lock(exhibit, recheck=True, ttl=60):
    """Only the request holding the lock walks to the database. The rest wait for the cache."""
    key, lock = f"zoo:{exhibit}:busiest", f"lock:zoo:{exhibit}:busiest"
    while True:
        value = r.get(key)
        if value is not None:
            return value
        if r.set(lock, "1", nx=True, ex=10):            # SET NX: only one caller gets it
            try:
                if recheck:
                    value = r.get(key)                   # someone may have filled it while we got the lock
                    if value is not None:
                        return value
                value = db_busiest_hour(exhibit)
                r.set(key, value, ex=ttl)
                return value
            finally:
                r.delete(lock)
        time.sleep(0.01)


def scenario_stampede():
    """50 requests arrive at the same moment for an entry that is not in the cache."""
    runs = 5
    out = {"no_protection": _burst(get_busiest_hour)}
    out["lock_without_second_check"] = [_burst(lambda e: get_with_lock(e, recheck=False))["database_queries"] for _ in range(runs)]
    out["lock_with_second_check"] = [_burst(lambda e: get_with_lock(e, recheck=True))["database_queries"] for _ in range(runs)]
    out["lock_timing"] = _burst(lambda e: get_with_lock(e, recheck=True))
    return out


def get_feeding_negative(exhibit, negative_ttl=None):
    key = f"zoo:{exhibit}:feeding"
    value = r.get(key)
    if value is not None:
        return None if value == "__none__" else value
    value = db_feeding_time(exhibit)
    if value is None and negative_ttl:
        r.set(key, "__none__", ex=negative_ttl)          # remember the "no"
    elif value is not None:
        r.set(key, value, ex=60)
    return value


def scenario_penetration():
    """Questions about animals the zoo does not have."""
    out = {}
    for label, ttl in (("without_negative_caching", None), ("with_negative_caching", 30)):
        r.flushall()
        db_queries[0] = 0
        for _ in range(1000):
            get_feeding_negative("unicorns", ttl)
        out[label] = {"requests": 1000, "database_queries": db_queries[0]}
    r.flushall()
    db_queries[0] = 0
    for i in range(1000):                                # a different made-up animal every time
        get_feeding_negative(f"unicorn-{i}", 30)
    out["1000_different_missing_keys_with_negative_caching"] = {"requests": 1000, "database_queries": db_queries[0],
                                                               "junk_entries_now_in_cache": r.dbsize()}
    return out


def scenario_avalanche():
    """300 entries cached together. Same TTL for all, or TTL plus a random extra."""
    out = {}
    rng = random.Random(3)
    for label, jitter in (("same_ttl", 0), ("ttl_with_jitter", 4)):
        r.flushall()
        keys = [f"zoo:fact:{i}" for i in range(300)]
        for k in keys:
            r.set(k, "x", px=int((2 + rng.random() * jitter) * 1000))
        per_second = []
        start = time.perf_counter()
        for second in range(7):
            misses = 0
            for k in keys:
                if r.get(k) is None:
                    misses += 1
                    r.set(k, "x", ex=60)                 # refilled, as cache-aside would
            per_second.append(misses)
            time.sleep(max(0, start + second + 1 - time.perf_counter()))
        out[label] = {"misses_each_second": per_second, "worst_second": max(per_second)}
    return out


def _redis_pid():
    return int(r.info()["process_id"])


def scenario_down():
    """Redis stops answering (the process is frozen). What does a request do?"""
    r.flushall()
    get_busiest_hour("penguins")
    pid = _redis_pid()
    out = {}

    def fetch(cache):
        try:
            return get_busiest_hour("penguins", cache=cache)[1]
        except redis.RedisError:
            return "fell back to the database: " + str(db_busiest_hour("penguins"))

    try:
        os.kill(pid, signal.SIGSTOP)                     # with Docker: docker pause redis
        patient = redis.Redis(host=HOST, port=PORT, decode_responses=True)       # no timeout set
        result = {}
        worker = threading.Thread(target=lambda: result.update(answer=fetch(patient)), daemon=True)
        t = time.perf_counter()
        worker.start()
        worker.join(5)
        out["no_timeout"] = {"waited_seconds": round(time.perf_counter() - t, 1),
                             "answered": "answer" in result, "note": "gave up watching after 5 seconds"}
        impatient = redis.Redis(host=HOST, port=PORT, decode_responses=True,
                                socket_timeout=0.05, socket_connect_timeout=0.05)
        t = time.perf_counter()
        answer = fetch(impatient)                        # the client library retries by default
        out["timeout_50ms_default_retries"] = {"milliseconds": round((time.perf_counter() - t) * 1000, 1), "answer": answer}
        strict = redis.Redis(host=HOST, port=PORT, decode_responses=True, socket_timeout=0.05,
                             socket_connect_timeout=0.05, retry=Retry(NoBackoff(), 0))
        t = time.perf_counter()
        answer = fetch(strict)
        out["timeout_50ms_no_retries"] = {"milliseconds": round((time.perf_counter() - t) * 1000, 1), "answer": answer}
    finally:
        os.kill(pid, signal.SIGCONT)
    time.sleep(0.2)
    out["after_recovery"] = get_busiest_hour("penguins")[1]
    return out


def scenario_layers():
    """A small cache inside the application, in front of the shared one."""
    r.flushall()
    r.set("zoo:penguins:busiest", "13:00")
    local = {}

    def read(exhibit):
        key = f"zoo:{exhibit}:busiest"
        if key in local:
            return local[key]
        local[key] = r.get(key)
        return local[key]

    return {"local_dictionary": timed(read, "penguins", repeats=2000),
            "shared_redis": timed(r.get, "zoo:penguins:busiest", repeats=2000)}


SCENARIOS = {"commands": scenario_commands, "latency": scenario_latency, "hitrate": scenario_hitrate,
             "stale": scenario_stale, "invalidate": scenario_invalidate, "eviction": scenario_eviction,
             "stampede": scenario_stampede, "penetration": scenario_penetration,
             "avalanche": scenario_avalanche, "down": scenario_down, "layers": scenario_layers}

if __name__ == "__main__":
    build_database()
    chosen = sys.argv[1:] or list(SCENARIOS)
    results = {"environment": {"redis": r.info()["redis_version"], "python": platform.python_version(),
                               "sqlite": sqlite3.sqlite_version, "cpus": os.cpu_count(), "machine": platform.machine()}}
    for name in chosen:
        results[name] = SCENARIOS[name]()
        print(f"\n== {name} ==\n{json.dumps(results[name], indent=1)}", flush=True)
    if not sys.argv[1:]:
        json.dump(results, open("results.json", "w"), indent=1)
