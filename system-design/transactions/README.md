# Atomicity: why database transactions are all or nothing

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel

## What you will learn

- What a transaction is, and the problem atomicity solves.
- What `BEGIN`, `COMMIT` and `ROLLBACK` each do.
- What happens to a transaction when the program dies before it commits.
- When you need a transaction, and what it costs.
- What atomicity means (the A in ACID).
- What a transaction can't cover.

## The idea

Claiming a prize at an arcade takes three changes: take the tickets off the card, record the
claim, take the prize off the shelf. If the program stops after the first one, the player has
paid and has nothing to show for it.

A **transaction** groups those changes so they count as one. Either all of them happen or none
of them do.

```sql
BEGIN;                                                        -- changes from here are a draft
UPDATE cards  SET tickets = tickets - 500 WHERE player = 'jay';
INSERT INTO claims (player, prize) VALUES ('jay', 'giant bear');
UPDATE prizes SET on_shelf = on_shelf - 1 WHERE name = 'giant bear';
COMMIT;                                                       -- all three become real together
```

If something goes wrong before `COMMIT`, you send `ROLLBACK` and the draft is cancelled. If the
program dies before `COMMIT`, the database cancels it for you.

## The example

`transactions.py` is a small arcade in SQLite: a `cards` table, a `prizes` table and a `claims`
table. It has the same claim written twice, once without a transaction and once with.

```bash
python3 transactions.py     # prints the three situations below
python3 -m unittest -v      # 5 tests
```

Output:

```
WITHOUT a transaction, power cut after step 1:
  {'tickets': {'jay': 0, 'zuri': 500}, 'bears_on_shelf': 1, 'claims': []}
WITH a transaction, power cut after step 1:
  {'tickets': {'jay': 500, 'zuri': 500}, 'bears_on_shelf': 1, 'claims': []}
second claim rolled back (CHECK constraint failed: on_shelf >= 0):
  {'tickets': {'jay': 0, 'zuri': 500}, 'bears_on_shelf': 0, 'claims': [('jay', 'giant bear')]}
```

What to notice:

- **Without a transaction**, Jay's tickets are gone, there's no claim, and the bear is still on
  the shelf. Each change was saved the moment it ran.
- **With a transaction**, the same crash leaves everything as it was. Nothing was committed, so
  nothing was kept.
- **The second claim** fails on step 3, because the shelf count has a rule that it can't go
  below zero. The code rolls back, so Zuri's tickets (already taken off in the draft) are
  still 500.

The connection is opened with `isolation_level=None` so that Python doesn't start or end
transactions behind your back. Every `BEGIN`, `COMMIT` and `ROLLBACK` in the file is one you
can see.

## Trade-offs

- **When you need one.** Whenever two or more changes only make sense together. A single
  statement on its own is already all or nothing.
- **What it costs.** While a transaction is open, other work that needs the same records may
  have to wait for it. Keep transactions short: do the slow work first (calling another
  service, heavy calculations), then begin, make the changes, and commit.

## What a transaction doesn't cover

A transaction only reaches what's inside that one database. It can't un-print a receipt, unsend
an email, or undo a charge made at an outside payment company. For that last one, see
[Idempotency](../idempotency/).

Atomicity is also only one of the four ACID guarantees. This lesson doesn't cover what happens
when two transactions run at the same time (that's isolation). [Race conditions](../race-conditions/)
shows one version of that problem.

## Try it

1. Change `fail_after=1` to `fail_after=2` in the demo. What does the no-transaction version
   leave behind now?
2. Remove the `ROLLBACK` line from `claim_with_transaction` and run the tests. They still
   pass. Why? (Hint: what happens to an uncommitted transaction when the connection closes?)
3. Add a fourth change (for example a `history` table that logs every claim) and check that it
   is also undone by a rollback.
4. Drop the `CHECK (on_shelf >= 0)` rule and run the demo. What does the second claim do now?
