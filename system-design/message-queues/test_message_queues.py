"""Run with:  python -m pytest -q
The capacity tests need nothing. The broker tests are skipped if RabbitMQ is not running."""
import pytest

import capacity


def test_capacity_and_growth():
    assert capacity.capacity(3, 20) == 60
    assert capacity.backlog_growth(100, 3, 20) == 40
    assert capacity.backlog_after(60, 100, 3, 20) == 2400


def test_no_growth_when_workers_keep_up():
    assert capacity.backlog_growth(100, 5, 20) == 0
    assert capacity.backlog_growth(100, 8, 20) == 0


def test_workers_needed_rounds_up():
    assert capacity.workers_needed(100, 20) == 5
    assert capacity.workers_needed(101, 20) == 6


def test_drain_time():
    assert capacity.drain_time(2400, 100, 6, 20) == 120
    assert capacity.drain_time(2400, 100, 5, 20) is None  # no spare capacity, never clears


def _broker_up():
    try:
        import burger_truck
        burger_truck.connect().close()
        return True
    except Exception:
        return False


broker = pytest.mark.skipif(not _broker_up(), reason="RabbitMQ is not running on localhost")


@broker
def test_auto_ack_loses_orders_when_a_cook_crashes():
    import burger_truck as bt
    r = bt.scenario_lost()
    assert 3 in r["never_cooked"]
    assert r["left_in_queue_after_crash"] == 0


@broker
def test_crash_before_ack_means_the_order_is_cooked_twice():
    import burger_truck as bt
    r = bt.scenario_crash()
    assert r["times_cooked"][3] == 2
    assert r["burgers_made"] == 6
    assert any(row["order"] == 3 and row["redelivered"] for row in r["grill_log"])


@broker
def test_idempotent_cook_makes_each_order_once():
    import burger_truck as bt
    r = bt.scenario_crash(idempotent=True)
    assert r["times_cooked"] == {1: 1, 2: 1, 3: 1, 4: 1, 5: 1}


@broker
def test_failing_order_ends_up_in_the_dead_letter_queue():
    import burger_truck as bt
    r = bt.scenario_deadletter()
    assert r["dead_letter_queue"]["id"] == 4
    assert r["reason"] == "delivery_limit"
    assert sorted(r["cooked"]) == [1, 2, 3, 5]


@broker
def test_three_cooks_share_the_tickets():
    import burger_truck as bt
    r = bt.scenario_workers()
    assert sum(r["3_cooks"]["per_cook"].values()) == 40
    assert len(r["3_cooks"]["per_cook"]) == 3
    assert r["3_cooks"]["seconds"] < r["1_cooks"]["seconds"]
