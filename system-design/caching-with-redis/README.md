# Caching: Redis, cache architecture and failure patterns

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel

This is the rebuilt caching lesson. It runs on a real Redis server in front of a real database.
Read and write strategies (read-through, write-through, write-around, write-behind) are a
separate lesson: [cache-strategies](../cache-strategies/).

## What you will learn

- What a cache, a hit, a miss and hit rate are, and how to work out database load and average read time.
- Where a local cache and a shared cache sit in a system, and what each is good and bad at.
- The basic Redis commands and the cache-aside pattern in code.
- Stale data, and the two tools for it: TTL and invalidation.
- Eviction, and how LRU, LFU and FIFO differ.
- Four failure patterns by name: stale data, cache stampede, cache penetration, cache avalanche.
- What an application should do when the cache stops answering.
- When not to cache.

## The idea

A cache is a faster place to keep data that is asked for often, in front of a slower place that
holds the truth. A request answered from the cache is a **hit**. One that has to go to the
source is a **miss**.

### The arithmetic

```
database reads   = requests x (1 - hit rate)      10,000/s at 95%  ->  500/s      at 99% -> 100/s
average read     = cache time + miss rate x database time
                 = 1 ms + 5% x 60 ms = 4 ms       (60 ms with no cache: 15x faster)
load if cache is lost = 1 / (1 - hit rate)        at 85%  ->  about 6.8x the usual database load
```

Hit rate is one number to watch. The others are latency, memory in use, eviction rate and the
load left on the database.

### Where it lives

```
            clients
               |
         load balancer
          /         \
   app server 1   app server 2      <- optional local cache in each (fastest, but one copy per server)
          \         /
     Redis (shared)   database      <- one shared copy for all servers; the database is the truth
```

A **local cache** is memory inside each application server: no network trip, but every server
has its own copy and loses it on restart. A **shared (distributed) cache** is a separate service
all servers use. The servers then agree with each other. The shared copy can still be out of
date, and every read costs a network trip. Redis and Memcached are the best-known shared caches.

### Redis in four commands

```
SET zoo:penguins:feeding 15:00 EX 60     store, expire in 60 seconds
GET zoo:penguins:feeding                 read
TTL zoo:penguins:feeding                 seconds left
DEL zoo:penguins:feeding                 remove
```

### Cache-aside

```python
def get_busiest_hour(exhibit, ttl=60):
    key = f"zoo:{exhibit}:busiest"
    value = r.get(key)                    # 1. check the cache
    if value is not None:
        return value                      #    hit
    value = db_busiest_hour(exhibit)      # 2. miss: read the database
    r.set(key, value, ex=ttl)             # 3. fill the cache, with an expiry
    return value
```

### Freshness

- **TTL**: every entry expires a set time after it is written. This limits how long an entry
  lives. It is not a full guarantee: a request that read the old value just before a change can
  write it into the cache afterwards.
- **Invalidation**: commit the change to the database first, then delete the cached entry. The
  delete is a second step that can fail or be forgotten, so most systems invalidate *and* keep a
  TTL as the safety net.

### Failure patterns

| Name | What happens | Common fixes |
| --- | --- | --- |
| Stale data | The cache no longer matches the source | TTL, invalidation |
| Cache stampede | Many requests miss the same key at once and all hit the database | A lock so one request fetches (request coalescing), with a second cache check after taking the lock |
| Cache penetration | Requests for things that do not exist always miss | Cache the "no" (negative caching); for many different missing keys: input validation, rate limiting, Bloom filters |
| Cache avalanche | Many entries expire together, or the cache is lost, and misses flood the database | Random jitter on TTLs, bounded concurrency, circuit breaker, load shedding |

## The example

```bash
docker run -d --name redis -p 6379:6379 redis:7
pip install redis pytest

python3 zoo_cache.py              # every scenario, about 2 minutes, writes results.json
python3 zoo_cache.py stampede     # one of: commands latency hitrate stale invalidate eviction
                                  #         stampede penetration avalanche down layers
python3 -m pytest -q              # 9 tests (skipped if Redis is not running)
```

The first run builds `zoo.db`: a SQLite file with 1.5 million visit records, so the expensive
query is slow for real. The `down` scenario freezes the Redis process with a signal, which works
when Redis runs directly on your machine. With Docker, run `docker pause redis` in another
terminal instead.

Results from the run used in the video (Redis 7.0.15 and SQLite on one 2-CPU machine):

| Scenario | Result |
| --- | --- |
| Expensive report from the database | 73 ms median, 99 ms p95 |
| Same answer from Redis | 0.06 ms median, 0.08 ms p95 |
| Cheap indexed lookup from the database | 0.03 ms median: **faster than Redis** |
| 10,000 skewed questions | 85% hit rate, 1,462 database queries |
| 5-second TTL, value changes | old value served for 4 more seconds |
| Invalidate after commit | next read correct |
| 2 MB cache, LRU | 0 of 100 popular entries survived |
| 2 MB cache, LFU | 100 of 100 popular entries survived |
| Stampede: 50 requests, cold key | 50 database queries, 2.25 s |
| Lock without a second check | 2, 1, 1, 2, 2 queries in five runs |
| Lock with a second check | 1 query in each of five runs, 0.13 s |
| 1,000 requests for one missing key | 1,000 queries; with negative caching, 1 |
| 1,000 different missing keys | 1,000 queries and 1,000 junk cache entries, even with negative caching |
| 300 entries, same TTL | all 300 missed in one second |
| 300 entries, TTL plus jitter | worst second: 83 misses |
| Redis frozen, no timeout | no answer after 5 s |
| Redis frozen, 50 ms timeout | 3.7 s (the client library retries by default) |
| Redis frozen, 50 ms timeout, no retries | 133 ms, answered from the database |
| Local dictionary in front of Redis | 0.0001 ms against 0.066 ms |

Two things worth noticing:

- The cache was **slower** than a cheap indexed query. Both Redis and SQLite were on one machine
  here, and SQLite runs inside the application. Over a real network both numbers grow. The lesson
  is to cache what is expensive or far away, and to measure your own system.
- Redis's LRU and LFU are approximate: it samples a few keys and evicts the best candidate among
  them. Your survivor counts will vary a little.

## Check yourself

1. Your service gets 20,000 reads per second and the cache hit rate is 90%. How many reads reach the database? What happens to that number at 99%?
2. A popular key expires and 500 requests arrive in the same instant. What happens, what is it called, and how do you prevent it?
3. A product's price is updated in the database. Customers see the old price for ten minutes. Give two ways to fix it and the downside of each.

<details><summary>Answers</summary>

1. 2,000 per second at 90%. 200 per second at 99%: ten times less load on the database.
2. All 500 miss and all 500 run the same query: a cache stampede. Let one request fetch and
   make the others wait for the cache (a lock, also called request coalescing), and check the
   cache again after taking the lock.
3. A shorter TTL: simple, but more misses and still stale for up to the TTL. Invalidate on
   update (delete the key after the database commit): fresh at once, but every code path that
   changes the price has to do it, and the delete can fail. Use both.

</details>

## More interview questions

- When would you choose a local cache over Redis? When both?
- Redis becomes unreachable. Walk through what your service does in the first second, the first minute and the first hour.
- An attacker requests millions of random product IDs that do not exist. What breaks, and what do you change?
- How do you choose a TTL?
- LRU versus LFU: give a workload where each is the better choice.
- Average read time is 4 ms at a 95% hit rate. What is it at 80%, with the same 1 ms and 60 ms?
- What should never be cached?

## Exercises

1. Change the TTL in `scenario_stale` and measure how the staleness window moves.
2. Run `stampede` with `recheck=False` twenty times. How often do two requests reach the database, and why?
3. Add a third policy, `allkeys-random`, to `scenario_eviction`.
4. Add a second "application server" process with its own local dictionary and show the two disagreeing.
5. Add a semaphore so that at most 5 requests can query the database at once during the `down` scenario.
6. Implement a small Bloom filter for the set of real exhibits and use it to reject unicorns before any lookup.
