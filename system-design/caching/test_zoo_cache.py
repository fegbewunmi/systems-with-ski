import unittest
import zoo_cache
from zoo_cache import Desk, Office, Whiteboard

zoo_cache.WALK_SECONDS = 0          # the tests don't need to wait for the walk


class FakeClock:
    def __init__(self): self.now = 0.0
    def __call__(self): return self.now


class CacheAside(unittest.TestCase):
    def test_first_ask_is_a_miss_and_the_rest_are_hits(self):
        office = Office(); desk = Desk(office, Whiteboard())
        answers = [desk.ask("penguin feeding") for _ in range(10)]
        self.assertEqual(set(answers), {"3:00 pm"})
        self.assertEqual((desk.misses, desk.hits, office.trips), (1, 9, 1))

    def test_a_miss_writes_the_answer_on_the_board(self):
        desk = Desk(Office(), Whiteboard())
        desk.ask("lion talk")
        self.assertEqual(desk.board.get("lion talk"), "1:00 pm")


class Freshness(unittest.TestCase):
    def test_the_board_goes_stale_when_the_office_changes(self):
        office = Office(); desk = Desk(office, Whiteboard())
        desk.ask("penguin feeding")
        office.files["penguin feeding"] = "2:00 pm"
        self.assertEqual(desk.ask("penguin feeding"), "3:00 pm")       # fast, and wrong

    def test_ttl_limits_how_stale_an_answer_can_be(self):
        clock = FakeClock(); office = Office(); desk = Desk(office, Whiteboard(ttl_seconds=60, clock=clock))
        desk.ask("penguin feeding")
        office.files["penguin feeding"] = "2:00 pm"
        clock.now = 59
        self.assertEqual(desk.ask("penguin feeding"), "3:00 pm")       # still inside the hour: stale
        clock.now = 61
        self.assertEqual(desk.ask("penguin feeding"), "2:00 pm")       # expired: fetched again

    def test_invalidation_makes_the_next_ask_fresh(self):
        office = Office(); desk = Desk(office, Whiteboard())
        desk.ask("penguin feeding")
        office.files["penguin feeding"] = "2:00 pm"
        desk.board.erase("penguin feeding")
        self.assertEqual(desk.ask("penguin feeding"), "2:00 pm")
        self.assertEqual(office.trips, 2)


class Eviction(unittest.TestCase):
    def test_the_least_recently_used_line_is_erased_when_the_board_is_full(self):
        desk = Desk(Office(), Whiteboard(lines=5))
        for q in ["penguin feeding", "opening hours", "lion talk", "gift shop", "first aid", "parking"]:
            desk.ask(q)
        self.assertNotIn("penguin feeding", desk.board.board)
        self.assertEqual(len(desk.board.board), 5)

    def test_asking_again_keeps_a_line_on_the_board(self):
        desk = Desk(Office(), Whiteboard(lines=5))
        for q in ["penguin feeding", "opening hours", "lion talk", "gift shop", "first aid"]:
            desk.ask(q)
        desk.ask("penguin feeding")                                    # used again, so it is no longer the oldest
        desk.ask("parking")
        self.assertIn("penguin feeding", desk.board.board)
        self.assertNotIn("opening hours", desk.board.board)


if __name__ == "__main__":
    unittest.main()
