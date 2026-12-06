# Cache read and write strategies: cache-aside to write-behind

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel

This follows the [caching with Redis](../caching-with-redis/) lesson. That one is about reading
from a cache and what goes wrong. This one is about what happens when the data changes: how a
change gets into the database and the cache, and what each choice costs.

## What you will learn

- The difference between cache-aside and read-through.
- Write-through, write-around and write-behind, and the trade-off of each.
- Why a database write and a cache write are two steps and not one atomic action.
- Why write-around still needs invalidation or a TTL.
- How write-behind can lose writes that were reported as done, and what makes it safer.
- How to pick a strategy for a workload.

## The five strategies

| | Strategy | What happens | Good for | Watch out for |
| --- | --- | --- | --- | --- |
| Read | **Cache-aside** | The application checks the cache, reads the database on a miss, and fills the cache | Most systems; simple and flexible | Loading code in every caller |
| Read | **Read-through** | The application only asks the cache; the cache layer loads on a miss | One loading path for everyone | Needs a library or a layer in front of the cache |
| Write | **Write-through** | Write the database and the cache, then acknowledge | Data read a lot that should be fresh right after a change | Two steps, not atomic; two trips per write; caches things nobody reads |
| Write | **Write-around** | Write the database only; the cache is filled later by a read | Data written often and rarely read | Entries already cached need a delete or a TTL; first read after a delete is a miss |
| Write | **Write-behind** | Write the cache and a pending list, acknowledge, save to the database later | Very frequent writes where a small loss is acceptable | Acknowledged writes can be lost; the database is behind for a while |

Read and write strategies combine. Cache-aside reads with a delete on every write is one of the
most common setups.

```python
def write_through(db, exhibit, when, ttl=60):
    db_write(db, exhibit, when)            # step 1: the database
    r.set(key(exhibit), when, ex=ttl)      # step 2: the cache. Not atomic with step 1.

def write_around(db, exhibit, when, invalidate=True):
    db_write(db, exhibit, when)            # the database only
    if invalidate:
        r.delete(key(exhibit))             # deal with an entry that is already cached

def write_behind(exhibit, when, ttl=60):
    pipe = r.pipeline()
    pipe.set(key(exhibit), when, ex=ttl)                  # the cache now
    pipe.rpush(QUEUE, json.dumps([exhibit, when]))        # the database later
    pipe.execute()
```

## The example

```bash
docker run -d --name redis -p 6379:6379 redis:7
pip install redis pytest

python3 write_strategies.py           # every scenario, writes results.json
python3 write_strategies.py partial   # one of: reads latency after stale partial loss
python3 -m pytest -q                  # 7 tests (skipped if Redis is not running)
```

The `loss` scenario shuts Redis down on purpose. Start it again afterwards with
`docker start redis`.

Results from the run used in the video (Redis 7.0.15 and SQLite on one 2-CPU machine):

| Scenario | Result |
| --- | --- |
| 5 reads, cache-aside | 1 database read |
| 5 reads, read-through | 1 database read |
| Write-through, time per write | 0.86 ms median, 1.05 ms p95 |
| Write-around (with delete), time per write | 0.82 ms median, 1.08 ms p95 |
| Write-behind, time per write | 0.09 ms median, 0.12 ms p95 |
| Database commit alone, for reference | 0.71 ms median, 0.91 ms p95 |
| Read right after write-through | new value, from the cache (hit) |
| Read right after write-around with delete | new value, from the database (miss) |
| Read right after write-behind | new value from the cache; the database still had the old one |
| Write-around with no delete, 3 s TTL | old value served for 3.0 s (60 stale reads) |
| Write-through, writer killed between the two steps | database 14:00, cache 15:00, stale for 2.8 s until the TTL expired |
| Write-behind, 1,000 acknowledged writes, Redis stopped after 0.5 s | 300 reached the database, 700 lost |

Things to keep in mind when reading these:

- Redis and SQLite ran on the same machine, and SQLite is a small local file. Compare the shape
  (write-through and write-around cost about one commit; write-behind does not wait for the
  commit), not the exact figures.
- The 300 and 700 follow from the settings: the saver moves 100 writes every 0.2 seconds and
  Redis is stopped after half a second. Change the settings and the split changes. The point is
  that anything still pending when the cache is lost is gone.
- The pending list lives in Redis with no persistence, like the cached values. Real write-behind
  systems put pending writes in a durable log, turn on persistence and replication, and retry
  failed saves. That narrows the window. It does not make the database current.

## Check yourself

1. Which strategy can lose a write that the user was told had succeeded, and why?
2. You write 50,000 log-like records a second and read almost none of them back. Which write strategy, and why?
3. What is the difference between cache-aside and read-through?

<details><summary>Answers</summary>

1. Write-behind. The write is acknowledged when it reaches the cache and the pending list. If
   those are lost before the database is updated, the write is gone.
2. Write-around. Filling the cache on every write would spend memory and time on entries nobody
   reads. If any of them can already be cached, delete on write or rely on a TTL.
3. Who loads on a miss. In cache-aside the application reads the database and fills the cache.
   In read-through the application only asks the cache, and the cache layer does the loading.

</details>

## More interview questions

- Compare the three write strategies for a shopping cart, a page-view counter and a user profile.
- With write-through, the database write succeeds and the cache write fails. What do readers see, and how do you limit the damage?
- Would you update the cache first or the database first? What goes wrong each way?
- How would you make write-behind safer? What does each measure cost?
- Two writers update the same key at almost the same time with write-through. Can the cache end up with the older value?
- Why do many teams delete the cached entry on a write and not update it?

## Exercises

1. Make the write-behind saver flush every 100 ms, then every 2 seconds. How does the number of lost writes change?
2. Make `write_through` handle a failed cache write: catch the error and try to delete the entry. What if the delete fails too?
3. Add a TTL to write-behind entries shorter than the flush interval. What can a reader see?
4. Turn on Redis persistence (`--appendonly yes`) and rerun `loss`, restarting Redis and flushing afterwards. How many writes survive?
5. Write two threads that write-through the same key with different values and count how often the cache and the database end up different.
