"""python -m pytest -q    Needs Redis on localhost:6379 (skipped if it is not running)."""
import pytest
import redis

import zoo_cache as z


def _up():
    try:
        z.r.ping()
        return True
    except redis.RedisError:
        return False


pytestmark = pytest.mark.skipif(not _up(), reason="Redis is not running on localhost:6379")


@pytest.fixture(autouse=True, scope="module")
def database():
    z.build_database()


@pytest.fixture(autouse=True)
def clean():
    z.r.flushall()
    z.db_queries[0] = 0
    yield
    z.r.config_set("maxmemory", "0")
    z.db_set_feeding_time("penguins", "15:00")


def test_first_read_is_a_miss_then_hits():
    assert z.get_feeding_time("penguins") == ("15:00", "miss")
    assert z.get_feeding_time("penguins") == ("15:00", "hit")
    assert z.db_queries[0] == 1


def test_cached_entry_has_a_ttl():
    z.get_feeding_time("penguins", ttl=60)
    assert 0 < z.r.ttl("zoo:penguins:feeding") <= 60


def test_cache_serves_stale_data_until_invalidated():
    z.get_feeding_time("penguins")
    z.db_set_feeding_time("penguins", "14:00")
    assert z.get_feeding_time("penguins")[0] == "15:00"          # stale
    z.r.delete("zoo:penguins:feeding")
    assert z.get_feeding_time("penguins") == ("14:00", "miss")   # fresh after invalidation


def test_stampede_without_protection_hits_the_database_many_times():
    result = z._burst(z.get_busiest_hour, n=20)
    assert result["database_queries"] > 1


def test_lock_with_second_check_lets_one_request_through():
    for _ in range(3):
        result = z._burst(lambda e: z.get_with_lock(e, recheck=True), n=20)
        assert result["database_queries"] == 1


def test_negative_caching_stops_repeated_lookups_of_one_missing_key():
    for _ in range(50):
        assert z.get_feeding_negative("unicorns", negative_ttl=30) is None
    assert z.db_queries[0] == 1


def test_negative_caching_does_not_help_with_different_missing_keys():
    for i in range(50):
        z.get_feeding_negative(f"unicorn-{i}", negative_ttl=30)
    assert z.db_queries[0] == 50


def test_hit_rate_on_skewed_traffic_is_high_but_not_perfect():
    result = z.scenario_hitrate()
    assert 0.6 < result["hit_rate"] < 1.0
    assert result["database_queries"] == result["misses"]


def test_lfu_keeps_popular_entries_that_lru_evicts():
    result = z.scenario_eviction()
    assert result["allkeys-lfu"]["popular_survivors"] > result["allkeys-lru"]["popular_survivors"]
