# Consistency and durability: the C and D in ACID

Video: on the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) channel
Prerequisite: [Atomicity](../transactions/) (what a transaction is, commit and rollback)

## What you will learn

- What consistency promises: declared rules are never broken.
- That the database only enforces rules you have declared (constraints).
- What durability promises: a committed change survives a crash.
- Why "done" has to come after the write to disk, what that costs, and what it doesn't cover.

## The idea

**Consistency.** A transaction can only move the database from one state that follows the
rules to another state that follows the rules. If a transaction would break a rule, it doesn't
happen. The rules are the ones you declare, called constraints. A rule that lives only in
someone's head is not enforced.

**Durability.** Once the database says a transaction is committed, that change survives a
crash or a power cut. It does this by writing the change to disk before it answers. Durable
doesn't mean indestructible: if the disk itself is lost, you need copies somewhere else
(backups, replication).

## The example

`library.py` is a loan book in SQLite with two declared rules:

```sql
CREATE TABLE members (name TEXT PRIMARY KEY,
                      books_out INTEGER NOT NULL DEFAULT 0 CHECK (books_out BETWEEN 0 AND 3));
CREATE TABLE loans   (book TEXT PRIMARY KEY,                -- a book is out with one person at most
                      member TEXT NOT NULL REFERENCES members(name));
```

```bash
python3 library.py          # prints the four situations below
python3 -m unittest -v      # 6 tests
```

Output:

```
Consistency: Jay's fourth book was refused (CHECK constraint failed: books_out BETWEEN 0 AND 3):
  {'books_out': {'jay': 3, 'amara': 0}, 'loans': {'Dune': 'jay', 'Emma': 'jay', 'Ulysses': 'jay'}}
Consistency: Dune is already out (UNIQUE constraint failed: loans.book):
  {'books_out': {'jay': 3, 'amara': 0}, 'loans': {'Dune': 'jay', 'Emma': 'jay', 'Ulysses': 'jay'}}
No limit declared: Jay now holds 40 books
Durability: after the program was killed between two returns:
  {'books_out': {'jay': 2, 'amara': 0}, 'loans': {'Emma': 'jay', 'Ulysses': 'jay'}}
```

What to notice:

- **The fourth book.** Lending is two changes: mark the book as out, then add one to the
  member's count. The second change breaks the limit, so the whole loan is rolled back.
  "Beloved" is not left marked as out.
- **No limit declared.** The same code against a database created without the three-book
  `CHECK` lends Jay 40 books. The database had no way to know.
- **The kill.** A separate program commits the return of "Dune", starts returning "Emma", and
  is killed with `SIGKILL` before committing. Afterwards "Dune" is returned and "Emma" is still
  on loan.

## Trade-offs

- **Rules cost a little on every write.** Each constraint is checked on every change that
  touches it.
- **A rule that's too strict blocks changes you want.** If the library later lets teachers
  borrow ten books, the three-book `CHECK` refuses them until someone changes it. Keep
  database rules for the things that must never be broken.
- **Durability costs speed.** Waiting for the disk before answering is slower than answering
  from memory. Some systems answer first and write a moment later, and accept that a crash can
  lose the last few changes.

## Try it

1. Add a rule that a member can't borrow while they have an unpaid fine. Which table does the
   constraint go on?
2. In `_crash`, move the kill to before the first `COMMIT`. What does the state look like
   afterwards?
3. Remove the `PRAGMA foreign_keys = ON` line and lend a book to someone who isn't a member.
   The `REFERENCES` rule is still declared. Why isn't it enforced any more?
