"""A library loan book with two rules, and a crash in the middle of two returns.

Consistency: a transaction that would break a declared rule does not happen.
Durability: a change that was committed is still there after the program is killed.

    python3 library.py
"""
import os, signal, sqlite3, subprocess, sys, tempfile

LIMIT = 3


def connect(path: str) -> sqlite3.Connection:
    db = sqlite3.connect(path, isolation_level=None)      # we write BEGIN / COMMIT / ROLLBACK ourselves
    db.execute("PRAGMA synchronous = FULL")               # wait for the disk before COMMIT returns
    db.execute("PRAGMA foreign_keys = ON")                # SQLite only enforces REFERENCES when this is on
    return db


def new_database(with_limit: bool = True) -> str:
    """Two rules, declared as constraints:
    - a book can be out with only one person (book is the primary key of loans)
    - nobody holds more than LIMIT books (a CHECK on members.books_out), unless with_limit=False
    """
    path = os.path.join(tempfile.mkdtemp(), "library.db")
    limit = f"CHECK (books_out BETWEEN 0 AND {LIMIT})" if with_limit else "CHECK (books_out >= 0)"
    db = connect(path)
    db.executescript(f"""
        CREATE TABLE members (name TEXT PRIMARY KEY, books_out INTEGER NOT NULL DEFAULT 0 {limit});
        CREATE TABLE loans   (book TEXT PRIMARY KEY, member TEXT NOT NULL REFERENCES members(name));
        INSERT INTO members (name) VALUES ('jay'), ('amara');
    """)
    db.close()
    return path


def lend(path: str, member: str, book: str):
    """Two changes in one transaction. If either breaks a rule, neither is kept."""
    db = connect(path)
    try:
        db.execute("BEGIN")
        db.execute("INSERT INTO loans (book, member) VALUES (?, ?)", (book, member))            # mark the book as out
        db.execute("UPDATE members SET books_out = books_out + 1 WHERE name = ?", (member,))    # count it
        db.execute("COMMIT")
    except sqlite3.IntegrityError:
        db.execute("ROLLBACK")
        raise
    finally:
        db.close()


def give_back(db: sqlite3.Connection, book: str):
    member = db.execute("SELECT member FROM loans WHERE book = ?", (book,)).fetchone()[0]
    db.execute("DELETE FROM loans WHERE book = ?", (book,))
    db.execute("UPDATE members SET books_out = books_out - 1 WHERE name = ?", (member,))


def state(path: str) -> dict:
    db = connect(path)
    out = {"books_out": dict(db.execute("SELECT name, books_out FROM members")),
           "loans": dict(db.execute("SELECT book, member FROM loans ORDER BY book"))}
    db.close()
    return out


def crash_between_two_returns(path: str):
    """Run a separate program that commits one return, starts a second, and is killed before committing it."""
    subprocess.run([sys.executable, __file__, "--crash", path])


def _crash(path: str):
    db = connect(path)
    db.execute("BEGIN"); give_back(db, "Dune"); db.execute("COMMIT")        # the clerk wrote this one down
    db.execute("BEGIN"); give_back(db, "Emma")                              # ...and was still writing this one
    os.kill(os.getpid(), signal.SIGKILL)                                    # the program dies here, no cleanup


if __name__ == "__main__":
    if sys.argv[1:2] == ["--crash"]:
        _crash(sys.argv[2])
    path = new_database()
    for book in ("Dune", "Emma", "Ulysses"):
        lend(path, "jay", book)
    try:
        lend(path, "jay", "Beloved")                                        # a fourth book
    except sqlite3.IntegrityError as e:
        print(f"Consistency: Jay's fourth book was refused ({e}):\n  {state(path)}")
    try:
        lend(path, "amara", "Dune")                                         # Jay already has it
    except sqlite3.IntegrityError as e:
        print(f"Consistency: Dune is already out ({e}):\n  {state(path)}")

    loose = new_database(with_limit=False)
    for n in range(40):
        lend(loose, "jay", f"book {n + 1}")
    print(f"No limit declared: Jay now holds {state(loose)['books_out']['jay']} books")

    crash_between_two_returns(path)
    print(f"Durability: after the program was killed between two returns:\n  {state(path)}")
