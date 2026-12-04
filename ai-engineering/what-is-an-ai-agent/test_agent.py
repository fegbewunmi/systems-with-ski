import unittest
import agent


class AgentTests(unittest.TestCase):
    def test_fixed_software_only_knows_one_answer(self):
        self.assertEqual(agent.tracking_page(4182), "Delivered")

    def test_chatbot_answer_does_not_depend_on_the_order(self):
        self.assertEqual(agent.chatbot("order 4182 is missing"), agent.chatbot("order 9999 is missing"))

    def test_agent_looks_twice_and_finds_the_package(self):
        answer, steps = agent.run_agent("My order 4182 says delivered but I don't have it.")
        self.assertEqual([s["tool"] for s in steps], ["lookup_order", "carrier_record"])
        self.assertIn("Building B", answer)

    def test_the_model_only_asks_and_the_application_runs_tools(self):
        ran = []
        original = dict(agent.TOOLS)
        agent.TOOLS["lookup_order"] = lambda order_id: ran.append(order_id) or original["lookup_order"](order_id)
        try:
            decision = agent.scripted_model(agent.INSTRUCTIONS, "where is 4182?", [])
            self.assertEqual(decision, {"action": "tool", "tool": "lookup_order", "args": {"order_id": 4182}})
            self.assertEqual(ran, [])                      # deciding ran nothing
            agent.run_agent("where is 4182?")
            self.assertEqual(ran, [4182])                  # the loop did
        finally:
            agent.TOOLS.update(original)

    def test_a_tool_it_was_not_given_is_refused(self):
        asks_for_refund = lambda i, m, obs: {"action": "tool", "tool": "issue_refund", "args": {}} if not obs else {"action": "answer", "text": "done"}
        _, steps = agent.run_agent("refund me", model=asks_for_refund)
        self.assertEqual(steps[0]["result"], "no such tool")

    def test_the_loop_stops(self):
        forever = lambda i, m, obs: {"action": "tool", "tool": "lookup_order", "args": {"order_id": 4182}}
        answer, steps = agent.run_agent("?", model=forever, max_steps=3)
        self.assertEqual(len(steps), 3)
        self.assertIn("person", answer)


if __name__ == "__main__":
    unittest.main()
