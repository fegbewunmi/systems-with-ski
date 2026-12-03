"""Test harness: starts the real services as separate processes so tests can kill and restart them.

Needs the two Postgres servers running (docker compose up -d pg-api pg-provider, or scripts/local_pg.sh start).
"""
import json, os, subprocess, sys, time, uuid
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parent.parent
API, PROVIDER = "http://127.0.0.1:8101", "http://127.0.0.1:8102"
RESULTS: dict = {}


class Service:
    def __init__(self, module: str, port: int, env: dict):
        self.module, self.port, self.env, self.proc = module, port, env, None

    def start(self):
        env = {**os.environ, **{k: str(v) for k, v in self.env.items()}}
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", self.module, "--port", str(self.port), "--log-level", "warning"],
            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                if httpx.get(f"http://127.0.0.1:{self.port}/health", timeout=0.5).status_code == 200:
                    return self
            except httpx.HTTPError:
                time.sleep(0.05)
        raise RuntimeError(f"{self.module} did not start")

    def wait_dead(self, timeout=5):
        self.proc.wait(timeout=timeout)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            self.proc.wait(timeout=5)


@pytest.fixture
def stack():
    """stack(api_env={}, provider_env={}) -> (api, provider) services, already running."""
    started = []

    def make(api_env=None, provider_env=None):
        provider = Service("provider.app:app", 8102, provider_env or {}).start()
        api = Service("api.app:app", 8101, {"RECONCILE_INTERVAL_SECONDS": 0, **(api_env or {})}).start()
        started.extend([api, provider])
        for base in (API, PROVIDER):  # clear any faults left by an earlier test
            for f in ("crash_after_charge", "lose_response", "hang_after_commit"):
                httpx.post(f"{base}/_faults/{f}", params={"count": 0})
        return api, provider

    yield make
    for s in started:
        s.stop()


@pytest.fixture
def customer():
    return "cust_" + uuid.uuid4().hex[:10]


def pay(path: str, customer: str, key: str | None, amount=12000, item="sneakers", timeout=5.0):
    headers = {"X-Customer": customer}
    if key:
        headers["Idempotency-Key"] = key
    return httpx.post(f"{API}{path}", json={"item": item, "amount_cents": amount}, headers=headers, timeout=timeout)


def charges(customer: str) -> int:
    return httpx.get(f"{PROVIDER}/charges", params={"customer": customer}).json()["count"]


def payments(customer: str) -> int:
    return httpx.get(f"{API}/payments", params={"customer": customer}).json()["count"]


def fault(base: str, name: str, count=1):
    httpx.post(f"{base}/_faults/{name}", params={"count": count})


@pytest.fixture
def record():
    def _record(scenario: str, impl: str, **metrics):
        RESULTS.setdefault(scenario, {})[impl] = metrics
    return _record


def pytest_sessionfinish(session, exitstatus):
    if RESULTS:
        (ROOT / "results.json").write_text(json.dumps(RESULTS, indent=2))
