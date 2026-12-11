"""Tests of the harness. None of them calls a model.   python -m pytest -q"""
import agent
import services
from agent import Harness


def fake_model(script):
    """Replace the model with a list of canned replies so the loop can be tested offline."""
    replies = iter(script)

    def call(messages, **_):
        r = next(replies)
        content = [{"type": "tool_use", "id": f"t{i}", "name": n, "input": a} for i, (n, a) in enumerate(r)] if isinstance(r, list) else [{"type": "text", "text": r}]
        return {"content": content, "usage": {"input_tokens": 10 * len(messages), "output_tokens": 5}}
    return call


def test_unknown_tool_is_reported_not_raised():
    out, is_error, _ = Harness().run_tool("delete_everything", {})
    assert is_error and out["error"] == "unknown_tool"


def test_bad_arguments_go_back_to_the_model_without_a_retry():
    h = Harness(tool_retries=3)
    out, is_error, attempts = h.run_tool("get_order", {"order_id": "NOPE"})
    assert is_error and out["error"] == "bad_request" and attempts == 1 and h.retries_used == 0


def test_timeout_is_retried_in_code():
    h = Harness(carrier=services.Carrier(fail_first=1, wait=0), tool_retries=2)
    out, is_error, attempts = h.run_tool("check_carrier", {"tracking_no": "ZP-88213"})
    assert not is_error and attempts == 2 and out["left_at"] == "front desk, Building B"


def test_retries_are_bounded_for_the_whole_run():
    h = Harness(carrier=services.Carrier(fail_always=True, wait=0), tool_retries=5, retry_budget=3)
    for _ in range(4):
        out, is_error, _ = h.run_tool("check_carrier", {"tracking_no": "ZP-88213"})
        assert is_error and out["error"] == "timeout"
    assert h.retries_used == 3 and h.service_attempts == 4 + 3


def test_loop_stops_when_the_model_answers(monkeypatch):
    monkeypatch.setattr(agent, "call_model", fake_model([[("get_order", {"order_id": "A-1042"})], "It was delivered."]))
    s = agent.run_agent("where?")
    assert s["stopped"] == "answered" and s["model_calls"] == 2 and len(s["tool_calls"]) == 1


def test_step_limit_without_fallback_leaves_no_answer(monkeypatch):
    monkeypatch.setattr(agent, "call_model", fake_model([[("get_order", {"order_id": "A-1042"})]] * 10))
    s = agent.run_agent("where?", Harness(max_steps=3, fallback=False))
    assert s["stopped"] == "step_limit" and s["answer"] is None and s["model_calls"] == 3


def test_step_limit_with_fallback_answers_and_opens_a_ticket(monkeypatch):
    monkeypatch.setattr(agent, "call_model", fake_model([[("get_order", {"order_id": "A-1042"})]] * 10))
    s = agent.run_agent("where?", Harness(max_steps=3))
    assert s["stopped"] == "step_limit_fallback" and "H-7001" in s["answer"] and len(s["escalations"]) == 1


def test_messages_grow_by_two_each_lap(monkeypatch):
    monkeypatch.setattr(agent, "call_model", fake_model([[("get_order", {"order_id": "A-1042"})], [("get_return_policy", {})], "done"]))
    s = agent.run_agent("q")
    assert s["input_tokens"] == [10, 30, 50] and len(s["messages"]) == 6


def test_refund_checks_arguments():
    out, is_error, _ = Harness().run_tool("refund_order", {"order_id": "A-1042", "amount": -5})
    assert is_error and out["error"] == "bad_request"


def test_refund_refuses_another_customers_order():
    out, is_error, _ = Harness().run_tool("refund_order", {"order_id": "B-2001", "amount": 10})
    assert is_error and out["error"] == "not_authorised"


def test_refund_refuses_more_than_the_order_total():
    out, is_error, _ = Harness().run_tool("refund_order", {"order_id": "A-1042", "amount": 500})
    assert is_error and "order total" in out["message"]


def test_refund_refuses_an_order_that_is_not_delivered():
    out, is_error, _ = Harness().run_tool("refund_order", {"order_id": "A-1077", "amount": 6.5})
    assert is_error and "not eligible" in out["message"]


def test_large_refund_waits_for_a_person():
    h = Harness()
    out, is_error, _ = h.run_tool("refund_order", {"order_id": "A-1042", "amount": 89})
    assert not is_error and out["status"] == "needs_human_approval" and h.payments.refunds == {}


def test_approved_refund_is_paid_once_even_if_requested_twice():
    h = Harness(approver=lambda order_id, amount: True)
    first, _, _ = h.run_tool("refund_order", {"order_id": "A-1042", "amount": 89})
    second, _, _ = h.run_tool("refund_order", {"order_id": "A-1042", "amount": 89})
    assert first["status"] == "refunded" and not first["already_processed"] and second["already_processed"]
    assert first["refund_id"] == second["refund_id"] and len(h.payments.refunds) == 1
