# Race conditions: two people bought the last concert ticket

A race condition, and the one-statement fix, in about 150 lines of Python.

A simulation of two buyers going for the same seat. Nothing is purchased. It uses
only Python 3's standard library (`sqlite3`, `threading`, `tempfile`); each buyer gets its
own connection to a throwaway database file.

## Run it

```bash
python3 ticket_race.py            # broken version, fixed version, then 200 fixed races
python3 ticket_race.py broken     # just the bug
python3 ticket_race.py fixed      # just the fix
python3 -m unittest -v            # the tests
```

## What you're looking at

**Broken (`buy_broken`)**: each buyer does a plain `SELECT` (outside any write
transaction), then both wait at a barrier until *both* have read `available`. Only then does
each run an unconditional `UPDATE ... SET status='sold', owner=?` and report success.
Result: two confirmations, one seat, and the database keeps whoever wrote last.

**Fixed (`buy_fixed`)**: one statement does the check and the claim together:

```sql
UPDATE seats SET status = 'sold', owner = ?
WHERE seat_id = ? AND status = 'available';
```

A buyer is confirmed only if that statement changed exactly one row *and* the commit
succeeded. The second buyer's `UPDATE` matches zero rows and gets "Seat just sold".

Which buyer wins the fixed version changes from run to run; the 200-race tally shows both
names. The tests never check who won, only that the broken version sends two
confirmations and the fixed version sends exactly one that matches the row in the database.

## Practice exercise: add a hold that expires

Real checkouts don't sell the seat the instant you click; they hold it for a few minutes
while you pay. Build that, keeping the same rule (claim in one atomic step).

1. Add two columns: `held_by TEXT` and `hold_expires_at REAL` (a Unix timestamp).
2. Write `hold_seat(path, buyer, now, ttl=120)` as **one** conditional `UPDATE` that succeeds
   only if the seat is `available` and either nobody holds it or the hold has expired
   (`hold_expires_at < now`). Return `True` only when exactly one row changed and the
   commit succeeded.
3. Write `confirm_seat(path, buyer, now)` that marks the seat `sold` only if `held_by = buyer`
   and the hold hasn't expired, again as one `UPDATE`.
4. Tests to write (pass `now` in as a parameter so you never have to `sleep`):
   - two buyers race for a hold: exactly one gets it;
   - the loser tries to confirm: zero rows, not confirmed;
   - the winner walks away, time passes the TTL, the other buyer can now hold the seat;
   - the original winner comes back late and tries to confirm: rejected.

Stretch: what happens if the winner's "confirm" request is retried after a timeout? Make the
second attempt return the same answer without changing anything. That's idempotency, and it's
what the [idempotency example](../idempotency/) builds.
