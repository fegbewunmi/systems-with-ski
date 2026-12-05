"""
Database indexes: why some queries are instant and others crawl.

A record shop with 500,000 records in the order they arrived. The script
times the same lookup before and after adding an index, shows SQLite's own
plan for each, and then measures what indexes cost when new records arrive.

Run it:   python record_shop.py        (about a minute, no dependencies)
"""
import json
import os
import random
import sqlite3
import time

ROWS = 500_000
GENRES = ["rock", "jazz", "soul", "afrobeat", "pop", "funk", "blues", "reggae"]
WORDS = ["Midnight", "Golden", "Electric", "Velvet", "Lagos", "Paper", "Silver", "Wild", "Slow",
         "Northern", "Broken", "Summer", "Neon", "Quiet", "Royal", "Distant"]
NOUNS = ["Rivers", "Hearts", "Avenue", "Machine", "Garden", "Parade", "Highway", "Choir",
         "Signal", "Harvest", "Mirror", "Engine", "Lantern", "Orchard", "Station", "Echo"]


def make_shop(path, rows=ROWS, seed=7):
    """Build the shop: one table, no indexes except the automatic one on id."""
    if os.path.exists(path):
        os.remove(path)
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE records (id INTEGER PRIMARY KEY, artist TEXT, album TEXT, year INTEGER, genre TEXT, price REAL)")
    rng = random.Random(seed)
    batch = [(f"{rng.choice(WORDS)} {rng.choice(NOUNS)} {rng.randrange(20000)}",
              f"{rng.choice(WORDS)} {rng.choice(NOUNS)}", rng.randrange(1950, 2026),
              rng.choice(GENRES), round(rng.uniform(5, 60), 2)) for _ in range(rows)]
    db.executemany("INSERT INTO records (artist, album, year, genre, price) VALUES (?, ?, ?, ?, ?)", batch)
    db.commit()
    return db


def plan(db, sql, args=()):
    """What SQLite says it will do, in its own words."""
    return " / ".join(row[3] for row in db.execute("EXPLAIN QUERY PLAN " + sql, args))


def timed(db, sql, args=(), repeat=5):
    """Run a query a few times and return (best time in milliseconds, rows found)."""
    best, found = None, 0
    for _ in range(repeat):
        start = time.perf_counter()
        found = len(db.execute(sql, args).fetchall())
        took = (time.perf_counter() - start) * 1000
        best = took if best is None else min(best, took)
    return round(best, 3), found


def insert_cost(index_columns, rows=100_000):
    """Time inserting `rows` new records into a fresh shop that has these indexes."""
    db = make_shop("insert_test.db", rows=100_000)
    for column in index_columns:
        db.execute(f"CREATE INDEX idx_{column} ON records ({column})")
    rng = random.Random(11)
    batch = [(f"{rng.choice(WORDS)} {rng.choice(NOUNS)} {rng.randrange(20000)}",
              f"{rng.choice(WORDS)} {rng.choice(NOUNS)}", rng.randrange(1950, 2026),
              rng.choice(GENRES), round(rng.uniform(5, 60), 2)) for _ in range(rows)]
    start = time.perf_counter()
    db.executemany("INSERT INTO records (artist, album, year, genre, price) VALUES (?, ?, ?, ?, ?)", batch)
    db.commit()
    took = time.perf_counter() - start
    size = os.path.getsize("insert_test.db") / 1e6
    db.close()
    os.remove("insert_test.db")
    return round(took, 3), round(size, 1)


def demo():
    out = {"rows": ROWS}
    db = make_shop("shop.db")
    artist = db.execute("SELECT artist FROM records WHERE id = ?", (ROWS - 3,)).fetchone()[0]
    by_artist = "SELECT * FROM records WHERE artist = ?"
    by_year = "SELECT * FROM records WHERE year = 1977"
    by_genre = "SELECT * FROM records WHERE genre = 'jazz'"
    size_before = os.path.getsize("shop.db") / 1e6

    print(f"{ROWS:,} records, no index on artist. Looking for: {artist!r}")
    ms, found = timed(db, by_artist, (artist,))
    out["no_index"] = {"plan": plan(db, by_artist, (artist,)), "ms": ms, "rows_found": found}
    print(f"  plan: {out['no_index']['plan']}\n  time: {ms} ms, {found} row(s) found")

    start = time.perf_counter()
    db.execute("CREATE INDEX idx_artist ON records (artist)")
    db.commit()
    build = round(time.perf_counter() - start, 3)
    size_after = os.path.getsize("shop.db") / 1e6

    ms, found = timed(db, by_artist, (artist,))
    out["with_index"] = {"plan": plan(db, by_artist, (artist,)), "ms": ms, "rows_found": found,
                         "build_seconds": build, "file_mb_before": round(size_before, 1),
                         "file_mb_after": round(size_after, 1)}
    print(f"\nAfter CREATE INDEX idx_artist (took {build} s, file {size_before:.1f} MB -> {size_after:.1f} MB)")
    print(f"  plan: {out['with_index']['plan']}\n  time: {ms} ms, {found} row(s) found")
    out["speedup"] = round(out["no_index"]["ms"] / max(ms, 0.001))

    ms, found = timed(db, by_year)
    out["other_column"] = {"plan": plan(db, by_year), "ms": ms, "rows_found": found}
    print(f"\nThe artist index does not help a search by year:\n  plan: {out['other_column']['plan']}\n  time: {ms} ms, {found} rows found")

    # A column with only 8 different values: does an index on it help?
    ms_scan, found = timed(db, by_genre)
    db.execute("CREATE INDEX idx_genre ON records (genre)")
    db.execute("ANALYZE")
    ms_idx, _ = timed(db, by_genre)
    out["low_selectivity"] = {"rows_found": found, "ms_without_index": ms_scan, "ms_with_index": ms_idx,
                              "plan_with_index": plan(db, by_genre)}
    print(f"\nGenre has 8 values. 'jazz' matches {found:,} rows:\n  without an index: {ms_scan} ms"
          f"\n  with an index:    {ms_idx} ms   plan: {out['low_selectivity']['plan_with_index']}")
    db.close()
    os.remove("shop.db")

    print("\nInserting 100,000 new records into a shop with...")
    out["insert_cost"] = []
    for columns in ([], ["artist"], ["artist", "album", "year", "genre", "price"]):
        seconds, mb = insert_cost(columns)
        out["insert_cost"].append({"indexes": len(columns), "seconds": seconds, "file_mb": mb})
        print(f"  {len(columns)} extra index(es): {seconds} s   (file ends at {mb} MB)")

    with open("demo_output.json", "w") as f:
        json.dump(out, f, indent=2)


if __name__ == "__main__":
    demo()
