"""Two waiters add tips to one shared total at the same time.

Without isolation between "read the total" and "write the new total", one tip is lost.
With it, the second waiter waits for the first and nothing is lost.

    python3 tipjar.py
"""
import os, sqlite3, tempfile

START = 40


def new_database() -> str:
    path = os.path.join(tempfile.mkdtemp(), "restaurant.db")
    db = connect(path)
    db.execute("CREATE TABLE totals (name TEXT PRIMARY KEY, dollars INTEGER NOT NULL)")
    db.execute("INSERT INTO totals VALUES ('tip jar', ?), ('kitchen share', 0)", (START,))
    db.close()
    return path


def connect(path: str, wait_seconds: float = 0) -> sqlite3.Connection:
    # isolation_level=None: we write BEGIN / COMMIT / ROLLBACK ourselves, so nothing is hidden.
    # wait_seconds is how long this connection waits for its turn before giving up.
    return sqlite3.connect(path, isolation_level=None, timeout=wait_seconds, check_same_thread=False)


def read_total(db: sqlite3.Connection, name: str = "tip jar") -> int:
    return db.execute("SELECT dollars FROM totals WHERE name = ?", (name,)).fetchone()[0]


def write_total(db: sqlite3.Connection, dollars: int, name: str = "tip jar"):
    db.execute("UPDATE totals SET dollars = ? WHERE name = ?", (dollars, name))


def lost_update(path: str) -> int:
    """Amara and Jay both read 40 before either writes. Jay's write replaces Amara's."""
    amara, jay = connect(path), connect(path)
    seen_by_amara = read_total(amara)             # 40
    seen_by_jay = read_total(jay)                 # 40, read before Amara has written
    write_total(amara, seen_by_amara + 10)        # 50
    write_total(jay, seen_by_jay + 5)             # 45: Amara's 10 is gone
    amara.close(); jay.close()
    return read_total(connect(path))


def add_tip(path: str, dollars: int, wait_seconds: float = 5):
    """Read and write inside one transaction that takes its turn up front.

    BEGIN IMMEDIATE asks for the write turn before reading. A second caller waits here
    (up to wait_seconds) until the first one commits, so it always reads the latest total.
    """
    db = connect(path, wait_seconds)
    try:
        db.execute("BEGIN IMMEDIATE")
        write_total(db, read_total(db) + dollars)
        db.execute("COMMIT")
    finally:
        db.close()


def taking_turns(path: str) -> dict:
    """The same overlap as lost_update, but each waiter uses a transaction that takes its turn."""
    amara, jay = connect(path), connect(path)     # jay does not wait at all, so we can see the refusal
    amara.execute("BEGIN IMMEDIATE")              # Amara takes the turn
    seen_by_amara = read_total(amara)
    try:
        jay.execute("BEGIN IMMEDIATE")            # Jay asks for the turn while Amara still has it
        jay_was_told = "went ahead"
    except sqlite3.OperationalError as e:
        jay_was_told = str(e)                     # "database is locked": not your turn yet
    write_total(amara, seen_by_amara + 10)
    amara.execute("COMMIT")
    jay.execute("BEGIN IMMEDIATE")                # now it is Jay's turn
    seen_by_jay = read_total(jay)                 # 50: he sees Amara's committed tip
    write_total(jay, seen_by_jay + 5)
    jay.execute("COMMIT")
    amara.close(); jay.close()
    return {"jay_was_told": jay_was_told, "jay_read": seen_by_jay, "final": read_total(connect(path))}


def private_draft(path: str) -> dict:
    """Jay moves $20 to the kitchen share but has not committed. What does Amara see?"""
    jay, amara = connect(path), connect(path)
    jay.execute("BEGIN")
    write_total(jay, read_total(jay) - 20)                       # on Jay's draft the jar is down 20
    out = {"jay_sees_on_his_draft": read_total(jay), "amara_sees": read_total(amara)}
    jay.execute("ROLLBACK")                                      # the transfer is cancelled
    out["after_rollback"] = read_total(amara)
    jay.close(); amara.close()
    return out


if __name__ == "__main__":
    print("Lost update (read, read, write, write):")
    print(f"  started at {START}, Amara added 10, Jay added 5, total is {lost_update(new_database())}")
    print("Taking turns (each waiter uses BEGIN IMMEDIATE):")
    print(f"  {taking_turns(new_database())}")
    print("Private draft (Jay has not committed):")
    print(f"  {private_draft(new_database())}")
