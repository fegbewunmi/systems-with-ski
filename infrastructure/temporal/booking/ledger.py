"""The outside world, faked: a payment provider, a kitchen calendar and an email service.

Everything is kept in one SQLite file, so it survives a worker being killed and can be counted afterwards
without asking Temporal anything. That is the independent record the experiments are judged against."""
import os
import sqlite3
import time

PATH = os.environ.get("LEDGER", "ledger.db")
FULL_DATES = {"2026-05-09"}          # the kitchen is already full on this day


def connect():
    db = sqlite3.connect(PATH, timeout=10, isolation_level=None)
    db.executescript("""
        create table if not exists charges(n integer primary key, booking text, kind text, amount real, idempotency_key text unique, at real);
        create table if not exists kitchen(booking text primary key, date text, at real);
        create table if not exists emails(n integer primary key, booking text, subject text, at real);
        create table if not exists staff_notes(n integer primary key, booking text, note text, at real);
        create table if not exists attempts(n integer primary key, activity text, booking text, attempt int, pid int, at real);""")
    return db


def charge(booking, kind, amount, key=None):
    """Move money. With a key, the same key can only ever move money once: the insert and the check are one statement."""
    db = connect()
    if key is None:
        db.execute("insert into charges(booking, kind, amount, idempotency_key, at) values(?,?,?,?,?)", (booking, kind, amount, None, time.time()))
        return {"charged": amount, "duplicate": False}
    done = db.execute("insert or ignore into charges(booking, kind, amount, idempotency_key, at) values(?,?,?,?,?)", (booking, kind, amount, key, time.time())).rowcount
    return {"charged": amount, "duplicate": done == 0, "key": key}


def reserve(booking, date):
    if date in FULL_DATES:
        return False
    connect().execute("insert or ignore into kitchen values(?,?,?)", (booking, date, time.time()))     # reserving twice is harmless
    return True


def email(booking, subject):
    connect().execute("insert into emails(booking, subject, at) values(?,?,?)", (booking, subject, time.time()))


def staff_note(booking, note):
    connect().execute("insert into staff_notes(booking, note, at) values(?,?,?)", (booking, note, time.time()))


def log_attempt(activity, booking, attempt):
    connect().execute("insert into attempts(activity, booking, attempt, pid, at) values(?,?,?,?,?)", (activity, booking, attempt, os.getpid(), time.time()))


def summary(booking):
    db = connect()
    count = lambda kind: db.execute("select count(*) from charges where booking=? and kind=?", (booking, kind)).fetchone()[0]
    return {"deposit_charges": count("deposit"), "balance_charges": count("balance"), "refunds": count("refund"),
            "money_taken": db.execute("select coalesce(sum(amount), 0) from charges where booking=?", (booking,)).fetchone()[0],
            "kitchen_reserved": db.execute("select count(*) from kitchen where booking=?", (booking,)).fetchone()[0],
            "emails": [r[0] for r in db.execute("select subject from emails where booking=? order by n", (booking,))],
            "staff_notes": [r[0] for r in db.execute("select note from staff_notes where booking=? order by n", (booking,))],
            "attempts": [{"activity": a, "attempt": n, "pid": p, "at": round(t, 2)} for a, n, p, t in db.execute("select activity, attempt, pid, at from attempts where booking=? order by n", (booking,))]}
