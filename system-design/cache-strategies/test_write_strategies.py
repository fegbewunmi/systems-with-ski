"""Run with: python -m pytest -q   (needs Redis on localhost:6379; skipped if it is not running)"""
import pytest
import redis

import write_strategies as w

try:
    w.r.ping()
except redis.exceptions.ConnectionError:
    pytest.skip("Redis is not running", allow_module_level=True)


@pytest.fixture(autouse=True)
def fresh():
    w.reset()
    w.db_reads[0] = 0
    yield


def test_cache_aside_and_read_through_cost_the_same():
    for read in (w.read_cache_aside, w.read_through):
        w.reset()
        w.db_reads[0] = 0
        assert [read("penguins") for _ in range(4)] == ["15:00"] * 4
        assert w.db_reads[0] == 1


def test_write_through_updates_both():
    db = w.connect()
    w.read_cache_aside("penguins")
    w.write_through(db, "penguins", "14:00")
    assert w.r.get(w.key("penguins")) == "14:00"
    assert w.db_read("penguins") == "14:00"


def test_write_around_with_invalidation_makes_the_next_read_a_miss():
    db = w.connect()
    w.read_cache_aside("penguins")
    w.write_around(db, "penguins", "14:00")
    assert w.r.get(w.key("penguins")) is None
    w.db_reads[0] = 0
    assert w.read_cache_aside("penguins") == "14:00"
    assert w.db_reads[0] == 1


def test_write_around_without_invalidation_leaves_a_stale_entry():
    db = w.connect()
    w.read_cache_aside("penguins")
    w.write_around(db, "penguins", "14:00", invalidate=False)
    assert w.read_cache_aside("penguins") == "15:00"      # stale
    assert w.db_read("penguins") == "14:00"


def test_write_behind_database_is_behind_until_the_flush():
    db = w.connect()
    w.write_behind("penguins", "14:00")
    assert w.r.get(w.key("penguins")) == "14:00"
    assert w.db_read("penguins") == "15:00"                # not saved yet
    assert w.flush_pending(db) == 1
    assert w.db_read("penguins") == "14:00"
    assert w.r.llen(w.QUEUE) == 0


def test_flush_keeps_the_last_write_for_a_key():
    db = w.connect()
    for when in ("13:00", "14:00", "16:00"):
        w.write_behind("otters", when)
    w.flush_pending(db)
    assert w.db_read("otters") == "16:00"


def test_crash_between_the_two_writes_leaves_them_disagreeing():
    out = w.scenario_partial(ttl=1)
    assert out["database"] == "14:00" and out["cache"] == "15:00"
    assert out["stale_reads"] > 0
