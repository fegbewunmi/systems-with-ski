"""The zoo information desk as a cache.

The back office holds the truth but is slow to reach. The whiteboard on the desk is a small, fast cache.
The desk uses the cache-aside pattern: check the board, walk to the office only on a miss, then write
the answer on the board.

    python3 zoo_cache.py
"""
import json, time
from collections import OrderedDict
from pathlib import Path

WALK_SECONDS = 0.2          # how long one trip to the back office takes


class Office:
    """The slow source of truth."""

    def __init__(self):
        self.files = {"penguin feeding": "3:00 pm", "opening hours": "9 am to 6 pm", "lion talk": "1:00 pm",
                      "gift shop": "by the main gate", "first aid": "next to the cafe", "parking": "free after 4 pm"}
        self.trips = 0

    def look_up(self, question: str) -> str:
        self.trips += 1
        time.sleep(WALK_SECONDS)
        return self.files[question]


class Whiteboard:
    """A cache with a size limit, an expiry time (TTL) and least-recently-used (LRU) eviction."""

    def __init__(self, lines: int = 5, ttl_seconds: float = 60.0, clock=time.monotonic):
        self.lines, self.ttl, self.clock = lines, ttl_seconds, clock
        self.board: OrderedDict[str, tuple[str, float]] = OrderedDict()   # question -> (answer, written_at)

    def get(self, question: str):
        if question not in self.board:
            return None
        answer, written_at = self.board[question]
        if self.clock() - written_at > self.ttl:      # too old: wipe it and treat it as a miss
            del self.board[question]
            return None
        self.board.move_to_end(question)              # it was just used, so it is the most recently used
        return answer

    def put(self, question: str, answer: str):
        self.board[question] = (answer, self.clock())
        self.board.move_to_end(question)
        if len(self.board) > self.lines:
            self.board.popitem(last=False)            # evict the least recently used line

    def erase(self, question: str):
        self.board.pop(question, None)


class Desk:
    """Cache-aside: 1. check the cache  2. on a miss, fetch from the source  3. put the answer in the cache."""

    def __init__(self, office: Office, board: Whiteboard):
        self.office, self.board, self.hits, self.misses = office, board, 0, 0

    def ask(self, question: str) -> str:
        answer = self.board.get(question)
        if answer is not None:
            self.hits += 1
            return answer
        self.misses += 1
        answer = self.office.look_up(question)
        self.board.put(question, answer)
        return answer


def timed(desk: Desk, question: str) -> tuple[str, float]:
    start = time.perf_counter()
    answer = desk.ask(question)
    return answer, (time.perf_counter() - start) * 1000


if __name__ == "__main__":
    office = Office(); desk = Desk(office, Whiteboard())
    out = {"walk_ms": WALK_SECONDS * 1000, "asks": []}
    print("Ten visitors ask about the penguins:")
    for n in range(10):
        answer, ms = timed(desk, "penguin feeding")
        out["asks"].append(round(ms, 3))
        print(f"  visitor {n + 1}: {answer}   {ms:8.3f} ms   {'MISS (walked)' if n == 0 else 'hit'}")
    out.update(hits=desk.hits, misses=desk.misses, trips=office.trips)
    print(f"  {desk.hits} hits, {desk.misses} miss, {office.trips} trip to the office")

    office.files["penguin feeding"] = "2:00 pm"       # the zoo moves the feeding; nobody tells the desk
    stale, _ = timed(desk, "penguin feeding")
    out["stale_answer"], out["true_answer"] = stale, office.files["penguin feeding"]
    print(f"\nThe feeding moves to 2:00 pm. The desk still says: {stale}   (stale)")

    desk.board.erase("penguin feeding")               # invalidation: the office tells the desk to erase the line
    fresh, ms = timed(desk, "penguin feeding")
    out["after_invalidation"] = fresh
    print(f"After the office says 'erase that line': {fresh}   ({ms:.0f} ms, one more walk)")

    for q in ["opening hours", "lion talk", "gift shop", "first aid", "parking"]:
        desk.ask(q)                                   # five more answers on a five-line board
    out["board_after_six"] = list(desk.board.board)
    print(f"\nSix answers, five lines. Still on the board: {out['board_after_six']}")
    print("  'penguin feeding' was the least recently used, so it was erased.")
    Path(__file__).with_name("demo_output.json").write_text(json.dumps(out, indent=2))
