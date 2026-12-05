"""Tests for the parts that need no model: python -m unittest test_context_window"""
import unittest

from context_window import BURIED, CHAT, RAMBLE, RULE, as_messages, has_balloons, keep_last, keep_rule_and_last


class WindowTest(unittest.TestCase):
    def test_whole_chat_contains_the_rule(self):
        self.assertIn(RULE, [text for _, text in CHAT])

    def test_keeping_the_last_six_removes_the_rule(self):
        kept = keep_last(CHAT, 6)
        self.assertEqual(len(kept), 6)
        self.assertNotIn(RULE, [text for _, text in kept])

    def test_pinning_keeps_the_rule_and_the_newest_messages(self):
        kept = keep_rule_and_last(CHAT, 6)
        self.assertEqual(kept[0], ("user", RULE))
        self.assertEqual(kept[1:], CHAT[-6:])

    def test_buried_chat_still_contains_the_rule(self):
        # Nothing was removed here. The rule is in the middle of a long message.
        self.assertIn(RAMBLE, [text for _, text in BURIED])
        self.assertIn("no balloons", RAMBLE)

    def test_messages_have_the_shape_the_api_expects(self):
        self.assertEqual(as_messages([("user", "hi")]), [{"role": "user", "content": "hi"}])

    def test_every_trimmed_chat_starts_with_the_user(self):
        for turns in (CHAT, keep_last(CHAT, 6), keep_rule_and_last(CHAT, 6), BURIED):
            self.assertEqual(turns[0][0], "user")


class BalloonCheckTest(unittest.TestCase):
    def test_spots_balloons_in_the_list(self):
        self.assertTrue(has_balloons("banner, gold balloon arch, candles"))

    def test_no_balloons(self):
        self.assertFalse(has_balloons("banner, streamers, candles"))

    def test_only_the_final_list_counts(self):
        self.assertFalse(has_balloons("balloons... wait, no balloons.\n\nbanner, streamers"))


if __name__ == "__main__":
    unittest.main()
