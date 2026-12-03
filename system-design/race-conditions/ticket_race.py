#!/usr/bin/env python3
"""Two People Bought the Last Concert Ticket -- a tiny, runnable race condition.

Simulation only: nothing is purchased. Two "buyers" each get their own
independent sqlite3 connection to a temporary database holding one seat.

  broken : SELECT (see "available"), then an unconditional UPDATE.
           Both buyers read before either writes, so both report success.
  fixed  : one conditional UPDATE ... WHERE status = 'available'.
           A buyer is confirmed only if exactly one row changed AND the
           write committed.

Run:  python3 ticket_race.py            (both versions + a 200-run tally)
      python3 ticket_race.py broken
      python3 ticket_race.py fixed
"""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
import threading
from dataclasses import dataclass

SEAT = "A12"
BUYERS = ("Amara", "Jay")


@dataclass
class Result:
    buyer: str
    saw: str | None          # what the buyer read before writing (broken only)
    rows_changed: int        # rows the UPDATE touched
    committed: bool          # did the write commit?
    confirmed: bool          # what we told the buyer


def make_db() -> str:
    """Create a temp database with a single unsold seat. Returns its path."""
    fd, path = tempfile.mkstemp(prefix="box_office_", suffix=".sqlite3")
    os.close(fd)
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE seats (seat_id TEXT PRIMARY KEY, status TEXT NOT NULL, owner TEXT)"
    )
    conn.execute("INSERT INTO seats VALUES (?, 'available', NULL)", (SEAT,))
    conn.commit()
    conn.close()
    return path


def connect(path: str) -> sqlite3.Connection:
    # isolation_level=None -> autocommit; we write BEGIN/COMMIT ourselves so
    # it is obvious what is (and is not) inside a write transaction.
    return sqlite3.connect(path, timeout=5.0, isolation_level=None)


def seat_row(path: str) -> tuple[str, str | None]:
    conn = sqlite3.connect(path)
    try:
        return conn.execute(
            "SELECT status, owner FROM seats WHERE seat_id = ?", (SEAT,)
        ).fetchone()
    finally:
        conn.close()


# --------------------------------------------------------------------------
# BROKEN: check, then claim (two separate steps)
# --------------------------------------------------------------------------
def buy_broken(path: str, buyer: str, both_have_read: threading.Barrier) -> Result:
    conn = connect(path)
    try:
        # Step 1: the check. A plain read, outside any write transaction.
        (status,) = conn.execute(
            "SELECT status FROM seats WHERE seat_id = ?", (SEAT,)
        ).fetchone()

        # Force the unlucky timing on purpose: nobody writes until BOTH
        # buyers have finished reading. In production this is just two
        # requests arriving a few milliseconds apart.
        both_have_read.wait(timeout=5)

        if status != "available":
            return Result(buyer, status, 0, False, False)

        # Step 2: the claim. Unconditional -- it trusts the stale read.
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            "UPDATE seats SET status = 'sold', owner = ? WHERE seat_id = ?",
            (buyer, SEAT),
        )
        conn.execute("COMMIT")
        return Result(buyer, status, cur.rowcount, True, True)  # "success!"
    finally:
        conn.close()


# --------------------------------------------------------------------------
# FIXED: claim-if-still-unclaimed, as one atomic statement
# --------------------------------------------------------------------------
def buy_fixed(path: str, buyer: str, both_arrived: threading.Barrier) -> Result:
    conn = connect(path)
    try:
        both_arrived.wait(timeout=5)  # both requests show up together

        committed = False
        rows = 0
        try:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute(
                "UPDATE seats SET status = 'sold', owner = ? "
                "WHERE seat_id = ? AND status = 'available'",
                (buyer, SEAT),
            )
            rows = cur.rowcount
            conn.execute("COMMIT")
            committed = True
        except sqlite3.Error:
            if conn.in_transaction:
                conn.execute("ROLLBACK")

        # Confirm only if exactly one row changed AND the write committed.
        return Result(buyer, None, rows, committed, rows == 1 and committed)
    finally:
        conn.close()


def run(version: str) -> tuple[list[Result], tuple[str, str | None]]:
    """Race both buyers once. Returns their results and the final seat row."""
    buy = {"broken": buy_broken, "fixed": buy_fixed}[version]
    path = make_db()
    try:
        barrier = threading.Barrier(len(BUYERS))
        results: dict[str, Result] = {}

        def worker(name: str) -> None:
            results[name] = buy(path, name, barrier)

        threads = [threading.Thread(target=worker, args=(b,)) for b in BUYERS]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return [results[b] for b in BUYERS], seat_row(path)
    finally:
        os.remove(path)


def report(version: str) -> None:
    results, (status, owner) = run(version)
    title = {
        "broken": "BROKEN: check, then claim (two steps)",
        "fixed": "FIXED: claim only if still unclaimed (one step)",
    }[version]
    print(f"=== {title} ===")
    for r in results:
        if version == "broken":
            print(f"{r.buyer:<5} read  seat {SEAT} -> {r.saw}")
    for r in results:
        verdict = f"Seat {SEAT} confirmed" if r.confirmed else "Seat just sold"
        print(f"{r.buyer:<5} UPDATE changed {r.rows_changed} row(s) -> {verdict}")
    confirmations = sum(r.confirmed for r in results)
    print(f"confirmations sent: {confirmations}")
    print(f"database says: seat {SEAT} is {status}, owner = {owner}")
    if confirmations > 1:
        print("-> two receipts, one seat. Somebody's write got overwritten.")
    else:
        print("-> one receipt, one seat.")
    print()


def tally(runs: int = 200) -> None:
    wins = {b: 0 for b in BUYERS}
    exactly_one = 0
    for _ in range(runs):
        results, (_, owner) = run("fixed")
        winners = [r.buyer for r in results if r.confirmed]
        if len(winners) == 1 and winners[0] == owner:
            exactly_one += 1
            wins[owner] += 1
    print(f"=== FIXED version, {runs} races ===")
    print(f"exactly one confirmation: {exactly_one}/{runs}")
    print("winners: " + ", ".join(f"{b} {n}" for b, n in wins.items()))
    print("-> the winner is whoever's UPDATE reached the database first.")


def main(argv: list[str]) -> int:
    which = argv[1] if len(argv) > 1 else "all"
    if which not in ("all", "broken", "fixed"):
        print(__doc__)
        return 2
    if which in ("all", "broken"):
        report("broken")
    if which in ("all", "fixed"):
        report("fixed")
    if which == "all":
        tally()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
