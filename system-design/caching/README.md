# Caching: why fast systems remember answers

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel

## What you will learn

- What a cache is, and what a hit and a miss are.
- The cache-aside pattern: check the cache, fetch on a miss, store the answer.
- Why a cache can hand out a stale answer, and two common ways to limit that: a time to live
  (TTL) and invalidation.
- What happens when the cache is full: least recently used (LRU) eviction.
- When caching is worth it and when it isn't.

## The idea

Amara runs the information desk at a zoo. Every answer lives in a filing cabinet in the back
office, a two-minute walk away. Visitors keep asking when the penguins are fed, and she walks
to the office every time.

So she puts a whiteboard on the desk. The first time a question comes up she walks, then
writes the answer on the board. Everyone after that gets it straight away.

A **cache** is that whiteboard: a faster place to keep data that is asked for often, or results
that were expensive to work out, in front of a slower place that holds the truth. Finding the
answer on the board is a **hit**. Not finding it, and walking, is a **miss**.

## The example

`zoo_cache.py` has three small classes: an `Office` that is slow on purpose (0.2 seconds per
lookup), a `Whiteboard` with room for five lines, and a `Desk` that puts them together.

```bash
python3 zoo_cache.py        # prints the run below
python3 -m unittest -v      # 7 tests
```

Output from one run (your timings will differ a little):

```
Ten visitors ask about the penguins:
  visitor 1: 3:00 pm    200.262 ms   MISS (walked)
  visitor 2: 3:00 pm      0.007 ms   hit
  visitor 3: 3:00 pm      0.004 ms   hit
  ...
  visitor 10: 3:00 pm      0.000 ms   hit
  9 hits, 1 miss, 1 trip to the office

The feeding moves to 2:00 pm. The desk still says: 3:00 pm   (stale)
After the office says 'erase that line': 2:00 pm   (200 ms, one more walk)

Six answers, five lines. Still on the board: ['opening hours', 'lion talk', 'gift shop', 'first aid', 'parking']
  'penguin feeding' was the least recently used, so it was erased.
```

What to notice:

- **Cache-aside.** `Desk.ask` is the whole pattern in a few lines: look on the board, and on a
  miss go to the office and write the answer up. The office knows nothing about the board.
- **One trip for ten visitors.** The first visitor pays the full 200 ms. The rest are answered
  in a few thousandths of a millisecond.
- **Stale data.** When the office changes the feeding time, the board doesn't know. The desk
  keeps saying 3:00 pm, quickly and wrongly.
- **Two fixes.** `Whiteboard(ttl_seconds=...)` wipes a line once it is too old, so an answer
  can only be wrong for that long. `Whiteboard.erase` is invalidation: whoever changes the
  truth tells the cache to drop its copy.
- **LRU.** The sixth answer pushes off whichever line has gone longest without being asked for.
  Reading a line counts as using it, which is why `get` moves it to the end.

## When to cache, and when not to

Cache things that are asked for often, slow to fetch, and rarely change: feeding times,
opening hours, the map.

Be careful with anything that must be exact right now. A cached count of tickets left is fine
to show on a sign. Before selling a ticket, check the real number.

Skip the cache when the source is already fast.

## Trade-offs

- **Freshness for speed.** Depending on the strategy, a cached answer can be out of date. A
  TTL puts a ceiling on how out of date. Invalidation is fresher, but two places now have to
  stay in step, and a missed message leaves a wrong answer on the board until something else
  removes it.
- **Memory.** A cache holds a limited number of entries, so something has to decide what gets
  dropped. LRU is one common rule.
- **More moving parts.** Every cache is one more place for a bug to hide, which is why an
  unnecessary one is a cost and not a free speed-up.

## Try it

1. Set `ttl_seconds` to 1 in the demo, wait two seconds between asks, and count the trips.
2. Change the board to three lines and ask five different questions. Which two get erased?
3. Ask about the penguins again just before adding the sixth answer. What gets erased now?

## Later topics

Redis and other cache servers, caches shared between machines, write-through and write-behind,
and what happens when many requests miss at the same moment.
