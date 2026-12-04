"""A prize claim at an arcade is three changes. Without a transaction, a crash can leave one of
them done and the others not. With a transaction, it's all of them or none of them.

    python3 transactions.py
"""
import os, sqlite3, tempfile

SCHEMA = """
CREATE TABLE cards  (player TEXT PRIMARY KEY, tickets INTEGER NOT NULL CHECK (tickets >= 0));
CREATE TABLE prizes (name TEXT PRIMARY KEY, on_shelf INTEGER NOT NULL CHECK (on_shelf >= 0));
CREATE TABLE claims (id INTEGER PRIMARY KEY, player TEXT NOT NULL, prize TEXT NOT NULL);
INSERT INTO cards  VALUES ('jay', 500), ('zuri', 500);
INSERT INTO prizes VALUES ('giant bear', 1);
"""
PRICE = 500


class PowerCut(Exception):
    """Stands in for the process dying part-way through."""


def connect(path: str) -> sqlite3.Connection:
    # isolation_level=None: we say BEGIN / COMMIT / ROLLBACK ourselves, so nothing is hidden
    return sqlite3.connect(path, isolation_level=None)


def new_database() -> str:
    path = os.path.join(tempfile.mkdtemp(), "arcade.db")
    db = connect(path)
    db.executescript(SCHEMA)
    db.close()
    return path


def _three_changes(db: sqlite3.Connection, player: str, prize: str, fail_after: int | None):
    db.execute("UPDATE cards SET tickets = tickets - ? WHERE player = ?", (PRICE, player))      # 1 take the tickets
    if fail_after == 1:
        raise PowerCut
    db.execute("INSERT INTO claims (player, prize) VALUES (?, ?)", (player, prize))              # 2 record the claim
    if fail_after == 2:
        raise PowerCut
    db.execute("UPDATE prizes SET on_shelf = on_shelf - 1 WHERE name = ?", (prize,))             # 3 take it off the shelf


def claim_without_transaction(path: str, player: str, prize: str, fail_after: int | None = None):
    """Each change is saved the moment it runs. A failure leaves whatever was already done."""
    db = connect(path)
    try:
        _three_changes(db, player, prize, fail_after)
    finally:
        db.close()


def claim_with_transaction(path: str, player: str, prize: str, fail_after: int | None = None):
    """BEGIN, do the work, COMMIT. If anything fails, ROLLBACK and it is as if nothing happened."""
    db = connect(path)
    try:
        db.execute("BEGIN")
        _three_changes(db, player, prize, fail_after)
        db.execute("COMMIT")                       # all three become real together
    except PowerCut:
        raise                                      # the process "died": no commit, so the database discards the draft
    except Exception:
        db.execute("ROLLBACK")                     # a step failed: cancel the whole draft ourselves
        raise
    finally:
        db.close()


def state(path: str) -> dict:
    db = connect(path)
    out = {"tickets": dict(db.execute("SELECT player, tickets FROM cards")),
           "bears_on_shelf": db.execute("SELECT on_shelf FROM prizes").fetchone()[0],
           "claims": db.execute("SELECT player, prize FROM claims").fetchall()}
    db.close()
    return out


if __name__ == "__main__":
    for label, claim in (("WITHOUT a transaction", claim_without_transaction), ("WITH a transaction", claim_with_transaction)):
        path = new_database()
        try:
            claim(path, "jay", "giant bear", fail_after=1)        # power cut right after the tickets are taken
        except PowerCut:
            pass
        print(f"{label}, power cut after step 1:\n  {state(path)}")
    path = new_database()
    claim_with_transaction(path, "jay", "giant bear")
    try:
        claim_with_transaction(path, "zuri", "giant bear")        # only one bear: the shelf cannot go below zero
    except sqlite3.IntegrityError as e:
        print(f"second claim rolled back ({e}):\n  {state(path)}")
