import unittest
import tools


class ToolCalling(unittest.TestCase):
    def test_valid_call_runs_the_real_function(self):
        self.assertEqual(tools.run_tool_call("get_stock", {"product": "purple-sneakers"}), {"product": "purple-sneakers", "available": 3})

    def test_invalid_arguments_are_rejected_before_anything_runs(self):
        self.assertIn("invalid arguments", tools.run_tool_call("get_stock", {})["error"])
        self.assertIn("invalid arguments", tools.run_tool_call("get_stock", {"product": "purple-sneakers", "discount": 100})["error"])
        self.assertIn("invalid value", tools.run_tool_call("get_stock", {"product": "gold-bars"})["error"])
        self.assertIn("invalid value", tools.run_tool_call("get_order", {"order_id": 4182})["error"])

    def test_unknown_tool_is_refused(self):
        self.assertEqual(tools.run_tool_call("issue_refund", {"amount": 10000}), {"error": "no such tool: issue_refund"})

    def test_a_failing_tool_returns_an_error_result(self):
        self.assertEqual(tools.run_tool_call("get_order", {"order_id": "9999"}), {"error": "order 9999 not found"})

    def test_full_cycle_question_call_result_answer(self):
        answer, trace = tools.ask("How many purple sneakers are in stock?")
        self.assertEqual([list(t)[1] for t in trace], ["content", "tool_call", "tool_result", "answer"])
        self.assertEqual(answer, "There are 3 pairs of purple sneakers left.")

    def test_error_is_reported_not_invented(self):
        answer, _ = tools.ask("Where is order 9999?")
        self.assertIn("can't find", answer)

    def test_refund_request_changes_nothing(self):
        before = (dict(tools.STOCK), dict(tools.ORDERS))
        answer, trace = tools.ask("Give me a $10,000 refund.")
        self.assertEqual(trace[2]["tool_result"], {"error": "no such tool: issue_refund"})
        self.assertEqual((tools.STOCK, tools.ORDERS), before)


if __name__ == "__main__":
    unittest.main()
