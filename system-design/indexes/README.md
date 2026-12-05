# Database indexes: how indexes make queries faster

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel

## What you will learn

- What a full table scan is and why it happens.
- What an index is, and the name of the structure most ordered indexes use (a B-tree).
- How to ask the database whether it is scanning or using an index.
- What indexes cost on writes and on disk, and when one barely helps.

## The idea

A record shop has half a million records stacked in the order they arrived. Jay asks for one
album. Nothing tells the clerk where it is, so he may have to flip through every record. A
database does the same when it has no suitable index for a query. That is a **full table
scan**.

Now add a card catalog: one card per record, sorted by artist, each saying which shelf to go
to. Open it in the middle, see whether you are too early or too late, and halve it again. A
few steps and you are there.

That catalog is an **index**: a separate structure that points back to the real rows. Most
database indexes are kept in order using a tree called a **B-tree**, which is built for this
kind of narrowing down. Other kinds of index exist. The B-tree is the common one.

The catch: every new record now needs a card filed too. With five catalogs, five cards.

## The example

`record_shop.py` builds a SQLite table with 500,000 rows and measures everything above. It
has no dependencies.

```bash
python3 record_shop.py       # about a minute
python3 -m unittest -v       # 8 tests, on a smaller table
```

Output from a real run (your timings will differ):

```
500,000 records, no index on artist. Looking for: 'Quiet Harvest 6744'
  plan: SCAN records
  time: 24.763 ms, 1 row(s) found

After CREATE INDEX idx_artist (took 0.28 s, file 29.9 MB -> 43.7 MB)
  plan: SEARCH records USING INDEX idx_artist (artist=?)
  time: 0.005 ms, 1 row(s) found

The artist index does not help a search by year:
  plan: SCAN records
  time: 28.253 ms, 6468 rows found

Genre has 8 values. 'jazz' matches 62,211 rows:
  without an index: 99.958 ms
  with an index:    73.149 ms   plan: SEARCH records USING INDEX idx_genre (genre=?)

Inserting 100,000 new records into a shop with...
  0 extra index(es): 0.061 s   (file ends at 12.0 MB)
  1 extra index(es): 0.374 s   (file ends at 18.0 MB)
  5 extra index(es): 1.67 s   (file ends at 32.3 MB)
```

What to notice:

- **Ask the database what it is doing.** `EXPLAIN QUERY PLAN` in front of a query makes
  SQLite describe its plan. `SCAN records` means it reads the table. `SEARCH ... USING INDEX`
  means it uses the index. Timing tells you how long. The plan tells you why.
- **Same answer, different route.** The lookup went from about 25 ms to 0.005 ms. The row
  returned is identical.
- **An index answers one kind of question.** The artist index does nothing for a search by
  year. The plan goes back to `SCAN`.
- **Writes pay for it.** Adding 100,000 rows took 0.06 s with no extra index, 0.37 s with one
  and 1.67 s with five. Every index has to be updated on every insert.
- **Disk pays for it too.** One index took the file from 29.9 MB to 43.7 MB.
- **Low selectivity, small win.** "jazz" matches about one row in eight. The index was used,
  and the query was only a little faster (100 ms to 73 ms), because the database still has to
  fetch 62,211 rows.

## When to add an index

Add one for columns you often search, filter, sort or join on, in tables big enough for a
scan to hurt.

Weigh it when a table is written far more than it is read. The reads get faster and every
write gets slower, so it depends which matters more for that table.

Expect less from an index on a column where one value matches a large share of the rows.
There are exceptions, which is why you check the plan and the timing.

## Trade-offs

- **Faster reads for slower writes.** Only for the queries the index fits, and on every write.
- **Space.** An index is extra data that has to be stored and kept in memory to be fast.
- **Maintenance.** Each index is something to keep, name, and remove when queries change.

## Try it

1. Add `CREATE INDEX idx_year ON records (year)` and look at the plan for the 1977 query again.
2. Run the artist lookup with `LIKE '%Harvest%'` and read the plan. Why can't the index help?
3. Change `ROWS` to 5,000. Is the index still worth it?

## Later topics

Indexes on more than one column, covering indexes, and how the database chooses a plan.
