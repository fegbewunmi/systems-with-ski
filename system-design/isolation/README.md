# Isolation: when two transactions run at the same time

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel
Prerequisite: [Atomicity](../transactions/) (what a transaction is, commit and rollback)

## What you will learn

- What isolation means (the I in ACID).
- Two things that go wrong without it: a lost update and a dirty read.
- The two habits a database uses to prevent them: uncommitted work stays private, and
  conflicting changes take turns.
- That isolation is a setting, and stricter means slower.

## The idea

Two waiters add tips to one shared total. Each one reads the total, adds their tip, and writes
the new total. If both read before either writes, the second write replaces the first and one
tip disappears. That is a **lost update**.

A **dirty read** is the other classic problem: one transaction sees a change another
transaction hasn't committed yet, acts on it, and then that change is rolled back.

**Isolation** is about what transactions running at the same time can see of each other and do
to each other. At its strictest, each one behaves as if it were the only one running.

## The example

`tipjar.py` is a tip book in SQLite with two connections, one for Amara and one for Jay.

```bash
python3 tipjar.py           # prints the three situations below
python3 -m unittest -v      # 5 tests
```

Output:

```
Lost update (read, read, write, write):
  started at 40, Amara added 10, Jay added 5, total is 45
Taking turns (each waiter uses BEGIN IMMEDIATE):
  {'jay_was_told': 'database is locked', 'jay_read': 50, 'final': 55}
Private draft (Jay has not committed):
  {'jay_sees_on_his_draft': 20, 'amara_sees': 40, 'after_rollback': 40}
```

What to notice:

- **Lost update.** Both waiters read 40. Amara writes 50, Jay writes 45. The total should be 55.
  Nothing crashed and no statement failed. The steps just overlapped.
- **Taking turns.** `BEGIN IMMEDIATE` asks for the write turn before reading. While Amara holds
  it, Jay is refused ("database is locked"). After she commits he gets his turn, reads 50, and
  writes 55. In `add_tip` the connection waits for its turn instead of failing straight away.
- **Private draft.** Jay has taken $20 off the jar inside a transaction he hasn't committed.
  He sees 20. Amara still sees 40, and after his rollback it is still 40. She never saw a
  number that wasn't real.

## What is and isn't shown

SQLite doesn't allow dirty reads between ordinary connections, so the dirty read in the video
is an illustration of what would happen without isolation. The example shows the protection
working instead. Most databases also refuse dirty reads on their default setting.

The lost update is real and runs here. It can also happen on the default isolation level of
many popular databases whenever the code reads a value first and writes it back later.
Ways to avoid it:

- do the change in one statement: `UPDATE totals SET dollars = dollars + 10 ...`
  (see [Race conditions](../race-conditions/));
- take the write turn before reading, as `add_tip` does (in PostgreSQL or MySQL:
  `SELECT ... FOR UPDATE`);
- use a stricter isolation level and retry when the database rejects a transaction.

This lesson doesn't cover the named isolation levels, phantom reads, or deadlocks.

## Try it

1. Rewrite `lost_update` so each waiter uses one `UPDATE ... SET dollars = dollars + ?`
   statement instead of read-then-write. Is anything lost now?
2. In `taking_turns`, give Jay's connection `wait_seconds=5`. What happens, and why does the
   function now get stuck for five seconds? (Hint: who is he waiting for?)
3. In `test_twenty_waiters_at_once_lose_nothing`, change `add_tip` to plain `BEGIN` instead of
   `BEGIN IMMEDIATE` and run it a few times. What error appears, and why?
