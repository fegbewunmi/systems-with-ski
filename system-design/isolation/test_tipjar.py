import threading, unittest
import tipjar


class TipJar(unittest.TestCase):
    def test_overlapping_read_then_write_loses_a_tip(self):
        self.assertEqual(tipjar.lost_update(tipjar.new_database()), 45)     # should have been 55

    def test_taking_turns_keeps_both_tips(self):
        out = tipjar.taking_turns(tipjar.new_database())
        self.assertEqual(out["final"], 55)
        self.assertEqual(out["jay_read"], 50)

    def test_second_writer_is_refused_while_first_holds_the_turn(self):
        self.assertIn("locked", tipjar.taking_turns(tipjar.new_database())["jay_was_told"])

    def test_uncommitted_change_is_invisible_to_others(self):
        out = tipjar.private_draft(tipjar.new_database())
        self.assertEqual(out["jay_sees_on_his_draft"], 20)
        self.assertEqual(out["amara_sees"], 40)
        self.assertEqual(out["after_rollback"], 40)

    def test_twenty_waiters_at_once_lose_nothing(self):
        path = tipjar.new_database()
        threads = [threading.Thread(target=tipjar.add_tip, args=(path, 1, 30)) for _ in range(20)]
        [t.start() for t in threads]; [t.join() for t in threads]
        self.assertEqual(tipjar.read_total(tipjar.connect(path)), 60)


if __name__ == "__main__":
    unittest.main()
