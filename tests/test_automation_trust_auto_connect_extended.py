"""Extended Automation Trust tests for AutoConnectManager (sandbox evidence only)."""

from __future__ import annotations

import asyncio
import json
import time as real_time

import pytest

from creator_app.core import auto_connect_manager as acm


@pytest.fixture(autouse=True)
def _no_real_network(monkeypatch):
    """Preflight must not touch the real network in unit tests."""
    monkeypatch.setattr(acm.AutoConnectManager, "_check_network", lambda self: True)
    monkeypatch.setattr(acm.AutoConnectManager, "_check_dns", lambda self: True)


def _cfg(tmp_path, **kw):
    kw.setdefault("jitter_ratio", 0.0)
    kw.setdefault("circuit_breaker_threshold", 1)
    kw.setdefault("base_backoff_sec", 1.0)
    kw.setdefault("max_backoff_sec", 8.0)
    return acm.AutoConnectConfig(state_file=str(tmp_path / "state.json"), **kw)


class _Clock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now


async def _fail() -> bool:
    return False


async def _ok() -> bool:
    return True


# --- retry limit / reset -------------------------------------------------


def test_no_connect_calls_after_retry_limit(tmp_path, monkeypatch):
    clock = _Clock()
    monkeypatch.setattr(acm.time, "time", clock)
    calls = 0

    async def counting_fail() -> bool:
        nonlocal calls
        calls += 1
        return False

    m = acm.AutoConnectManager(_cfg(tmp_path, max_retry_attempts=3))
    m.register_endpoint("a", "a", 1, counting_fail)
    ep = m.endpoints["a"]
    for _ in range(20):
        asyncio.run(m._try_connect(ep))
        clock.now += 10_000  # every circuit expired
    assert calls == 3
    assert ep.state is acm.ConnectionState.FAILED


def test_success_fail_cycles_restart_backoff_each_time(tmp_path, monkeypatch):
    clock = _Clock()
    monkeypatch.setattr(acm.time, "time", clock)
    m = acm.AutoConnectManager(_cfg(tmp_path, max_retry_attempts=10))
    m.register_endpoint("a", "a", 1, _fail)
    ep = m.endpoints["a"]
    for _cycle in range(3):
        ep.connect_func = _fail
        first = []
        for _ in range(3):
            ep.state = acm.ConnectionState.FAILED
            asyncio.run(m._try_connect(ep))
            first.append(ep.circuit_open_until - clock.now)
            clock.now = ep.circuit_open_until + 0.001
        assert first == [1.0, 2.0, 4.0]
        ep.connect_func = _ok
        asyncio.run(m._try_connect(ep))
        assert ep.state is acm.ConnectionState.CONNECTED
        assert ep.retry_attempts == 0


# --- jitter distribution -------------------------------------------------


def test_jitter_distribution_never_exceeds_cap(tmp_path, monkeypatch):
    clock = _Clock()
    monkeypatch.setattr(acm.time, "time", clock)
    m = acm.AutoConnectManager(
        _cfg(tmp_path, jitter_ratio=0.5, max_retry_attempts=10_000, max_backoff_sec=4.0)
    )
    m.register_endpoint("a", "a", 1, _fail)
    ep = m.endpoints["a"]
    samples = []
    for _ in range(2_000):
        asyncio.run(m._try_connect(ep))
        samples.append(ep.circuit_open_until - clock.now)
        clock.now = ep.circuit_open_until + 0.001
    capped = samples[3:]  # cap (4s) reached after 1,2,4
    assert all(2.0 <= s <= 4.0 for s in capped)
    assert min(capped) < 2.4 and max(capped) > 3.6  # spreads over the window
    mean = sum(capped) / len(capped)
    assert 2.85 <= mean <= 3.15  # uniform on [2, 4]


# --- timeout / cancellation / concurrency -------------------------------


def test_cancellation_propagates_and_releases_lock(tmp_path):
    async def scenario() -> None:
        started = asyncio.Event()

        async def hang() -> bool:
            started.set()
            await asyncio.sleep(60)
            return True

        m = acm.AutoConnectManager(_cfg(tmp_path))
        m.register_endpoint("slow", "slow", 1, hang, timeout_seconds=30)
        m.register_endpoint("fast", "fast", 2, _ok)
        task = asyncio.create_task(m._try_connect(m.endpoints["slow"]))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not m._endpoint_locks["slow"].locked()
        await asyncio.wait_for(m._try_connect(m.endpoints["fast"]), 1)
        assert m.endpoints["fast"].state is acm.ConnectionState.CONNECTED

    asyncio.run(scenario())


def test_slow_endpoint_does_not_block_other_endpoints(tmp_path):
    async def scenario() -> float:
        async def slow() -> bool:
            await asyncio.sleep(0.5)
            return True

        m = acm.AutoConnectManager(_cfg(tmp_path))
        m.register_endpoint("slow", "slow", 1, slow, timeout_seconds=2)
        m.register_endpoint("fast", "fast", 2, _ok)
        slow_task = asyncio.create_task(m._try_connect(m.endpoints["slow"]))
        await asyncio.sleep(0.05)
        t0 = real_time.perf_counter()
        await m._try_connect(m.endpoints["fast"])
        waited = real_time.perf_counter() - t0
        await slow_task
        return waited

    assert asyncio.run(scenario()) < 0.2


def test_concurrent_reconnect_of_same_endpoint_calls_connect_once(tmp_path):
    async def scenario() -> int:
        calls = 0

        async def connect() -> bool:
            nonlocal calls
            calls += 1
            await asyncio.sleep(0.05)
            return True

        m = acm.AutoConnectManager(_cfg(tmp_path))
        m.register_endpoint("a", "a", 1, connect)
        ep = m.endpoints["a"]
        await asyncio.gather(*(m._try_connect(ep) for _ in range(10)))
        assert ep.state is acm.ConnectionState.CONNECTED
        return calls

    assert asyncio.run(scenario()) == 1


def test_many_endpoints_reconnect_together(tmp_path):
    async def scenario() -> None:
        m = acm.AutoConnectManager(_cfg(tmp_path))
        for i in range(20):
            m.register_endpoint(f"e{i}", f"e{i}", i, _ok if i % 2 else _fail)
        await asyncio.gather(*(m._try_connect(ep) for ep in m.endpoints.values()))
        states = [ep.state for ep in m.endpoints.values()]
        assert states.count(acm.ConnectionState.CONNECTED) == 10
        assert states.count(acm.ConnectionState.FAILED) == 10

    asyncio.run(scenario())


# --- configuration validation -------------------------------------------


@pytest.mark.parametrize(
    "field,value",
    [
        ("max_retry_attempts", -1),
        ("base_backoff_sec", -1.0),
        ("max_backoff_sec", 0.0),
        ("circuit_breaker_threshold", 0),
        ("jitter_ratio", 1.5),
        ("jitter_ratio", -0.1),
        ("health_check_interval_sec", 0.0),
        ("circuit_cooldown_sec", -1.0),
    ],
)
def test_invalid_config_is_rejected(tmp_path, field, value):
    with pytest.raises(ValueError):
        acm.AutoConnectConfig(state_file=str(tmp_path / "s.json"), **{field: value})


def test_default_config_is_valid():
    acm.AutoConnectConfig()


# --- persisted state ------------------------------------------------------


def test_persisted_connected_state_does_not_skip_real_connect(tmp_path):
    state_file = tmp_path / "state.json"
    state_file.write_text(
        json.dumps({"endpoints": {"a": {"state": "connected"}}}), encoding="utf-8"
    )
    calls = 0

    async def connect() -> bool:
        nonlocal calls
        calls += 1
        return True

    async def scenario() -> None:
        m = acm.AutoConnectManager(acm.AutoConnectConfig(state_file=str(state_file)))
        m.register_endpoint("a", "a", 1, connect)
        await m.start()
        await m.stop()

    asyncio.run(scenario())
    assert calls == 1


# --- recovery loop / shutdown --------------------------------------------


def test_recovery_loop_reconnects_failed_endpoint(tmp_path):
    async def scenario() -> None:
        outcomes = iter([False, True])

        async def flaky() -> bool:
            return next(outcomes)

        m = acm.AutoConnectManager(
            _cfg(tmp_path, health_check_interval_sec=0.01, base_backoff_sec=0.0)
        )
        m.register_endpoint("a", "a", 1, flaky)
        await m.start()
        assert m.endpoints["a"].state is acm.ConnectionState.FAILED
        for _ in range(100):
            if m.endpoints["a"].state is acm.ConnectionState.CONNECTED:
                break
            await asyncio.sleep(0.01)
        await m.stop()
        assert m.endpoints["a"].state is acm.ConnectionState.CONNECTED
        assert m.endpoints["a"].retry_attempts == 0

    asyncio.run(scenario())


def test_recovery_loop_is_bounded_and_reset_restores_budget(tmp_path):
    async def scenario() -> None:
        calls = 0

        async def counting_fail() -> bool:
            nonlocal calls
            calls += 1
            return False

        m = acm.AutoConnectManager(
            _cfg(
                tmp_path,
                health_check_interval_sec=0.005,
                base_backoff_sec=0.0,
                max_retry_attempts=4,
            )
        )
        m.register_endpoint("a", "a", 1, counting_fail)
        await m.start()
        await asyncio.sleep(0.3)  # ~60 monitor passes
        assert calls == 4
        m.reset_endpoint("a")
        await asyncio.sleep(0.3)
        await m.stop()
        assert calls == 8
        assert m.endpoints["a"].state is acm.ConnectionState.FAILED

    asyncio.run(scenario())


def test_recovery_skips_endpoints_failing_preflight(tmp_path, monkeypatch):
    monkeypatch.delenv("CKN_TEST_MISSING_VAR", raising=False)

    async def scenario() -> int:
        calls = 0

        async def connect() -> bool:
            nonlocal calls
            calls += 1
            return True

        m = acm.AutoConnectManager(_cfg(tmp_path))
        m.register_endpoint("a", "a", 1, connect, env_vars=("CKN_TEST_MISSING_VAR",))
        m._running = True
        m.endpoints["a"].state = acm.ConnectionState.FAILED
        await m._recover_failed_endpoints()
        return calls

    assert asyncio.run(scenario()) == 0


def test_stop_cancels_inflight_recovery_promptly(tmp_path):
    async def scenario() -> float:
        attempts = 0

        async def first_fails_then_hangs() -> bool:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                return False
            await asyncio.sleep(60)
            return True

        m = acm.AutoConnectManager(
            _cfg(tmp_path, health_check_interval_sec=0.01, base_backoff_sec=0.0)
        )
        m.register_endpoint("a", "a", 1, first_fails_then_hangs, timeout_seconds=30)
        await m.start()
        for _ in range(100):
            if attempts >= 2:
                break
            await asyncio.sleep(0.01)
        t0 = real_time.perf_counter()
        await asyncio.wait_for(m.stop(), 2)
        assert not m._endpoint_locks["a"].locked()
        assert (tmp_path / "state.json").exists()
        return real_time.perf_counter() - t0

    assert asyncio.run(scenario()) < 0.5


def test_large_retry_counter_does_not_overflow(tmp_path, monkeypatch):
    clock = _Clock()
    monkeypatch.setattr(acm.time, "time", clock)
    m = acm.AutoConnectManager(_cfg(tmp_path, max_retry_attempts=10**9))
    m.register_endpoint("a", "a", 1, _fail)
    ep = m.endpoints["a"]
    ep.retry_attempts = 5_000
    ep.consecutive_failures = 5_000
    asyncio.run(m._try_connect(ep))
    assert ep.circuit_open_until - clock.now == 8.0
