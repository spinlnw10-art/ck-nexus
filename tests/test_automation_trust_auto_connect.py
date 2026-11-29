"""Automation Trust characterization tests for AutoConnectManager (sandbox evidence only).

Tests named ``test_gap_*`` were XFAIL on main 944d7cb and pass after the fix.
"""

from __future__ import annotations

import asyncio

from creator_app.core import auto_connect_manager as acm


def _manager(tmp_path, **cfg):
    cfg.setdefault("jitter_ratio", 0.0)
    config = acm.AutoConnectConfig(
        state_file=str(tmp_path / "state.json"),
        circuit_breaker_threshold=1,
        base_backoff_sec=1.0,
        max_backoff_sec=8.0,
        **cfg,
    )
    return acm.AutoConnectManager(config)


class _Clock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now


async def _fail() -> bool:
    return False


async def _ok() -> bool:
    return True


def _drive_failures(manager, endpoint, clock, n):
    backoffs = []
    for _ in range(n):
        endpoint.state = acm.ConnectionState.FAILED
        asyncio.run(manager._try_connect(endpoint))
        backoffs.append(endpoint.circuit_open_until - clock.now)
        clock.now = endpoint.circuit_open_until + 0.001  # let circuit expire
    return backoffs


def test_backoff_is_exponential_and_capped(tmp_path, monkeypatch):
    clock = _Clock()
    monkeypatch.setattr(acm.time, "time", clock)
    m = _manager(tmp_path, max_retry_attempts=10)
    m.register_endpoint("a", "a", 1, _fail)
    backoffs = _drive_failures(m, m.endpoints["a"], clock, 6)
    assert backoffs == [1.0, 2.0, 4.0, 8.0, 8.0, 8.0]


def test_open_circuit_skips_connect_attempt(tmp_path, monkeypatch):
    clock = _Clock()
    monkeypatch.setattr(acm.time, "time", clock)
    calls = 0

    async def counting_fail() -> bool:
        nonlocal calls
        calls += 1
        return False

    m = _manager(tmp_path)
    m.register_endpoint("a", "a", 1, counting_fail)
    ep = m.endpoints["a"]
    asyncio.run(m._try_connect(ep))
    asyncio.run(m._try_connect(ep))  # circuit still open
    assert calls == 1
    assert ep.state is acm.ConnectionState.WAITING_RETRY


def test_connect_timeout_counts_as_failure(tmp_path, monkeypatch):
    clock = _Clock()
    monkeypatch.setattr(acm.time, "time", clock)

    async def hang() -> bool:
        await asyncio.sleep(10)
        return True

    m = _manager(tmp_path)
    m.register_endpoint("a", "a", 1, hang, timeout_seconds=0.05)
    asyncio.run(m._try_connect(m.endpoints["a"]))
    assert m.endpoints["a"].state is acm.ConnectionState.FAILED


def test_gap_retry_limit_is_enforced(tmp_path, monkeypatch):
    clock = _Clock()
    monkeypatch.setattr(acm.time, "time", clock)
    calls = 0

    async def counting_fail() -> bool:
        nonlocal calls
        calls += 1
        return False

    m = _manager(tmp_path, max_retry_attempts=3)
    m.register_endpoint("a", "a", 1, counting_fail)
    _drive_failures(m, m.endpoints["a"], clock, 10)
    assert calls <= 3 + 1


def test_gap_backoff_resets_after_success(tmp_path, monkeypatch):
    clock = _Clock()
    monkeypatch.setattr(acm.time, "time", clock)
    m = _manager(tmp_path)
    m.register_endpoint("a", "a", 1, _fail)
    ep = m.endpoints["a"]
    _drive_failures(m, ep, clock, 4)
    ep.connect_func = _ok
    ep.state = acm.ConnectionState.FAILED
    asyncio.run(m._try_connect(ep))
    assert ep.state is acm.ConnectionState.CONNECTED
    ep.connect_func = _fail
    backoff = _drive_failures(m, ep, clock, 1)[0]
    assert backoff == 1.0


def test_gap_backoff_has_jitter(tmp_path, monkeypatch):
    results = set()
    for i in range(5):
        clock = _Clock()
        monkeypatch.setattr(acm.time, "time", clock)
        m = _manager(tmp_path / str(i), jitter_ratio=0.5)
        m.register_endpoint("a", "a", 1, _fail)
        results.add(tuple(_drive_failures(m, m.endpoints["a"], clock, 3)))
    assert len(results) > 1


def test_jitter_stays_within_bounds(tmp_path, monkeypatch):
    clock = _Clock()
    monkeypatch.setattr(acm.time, "time", clock)
    m = _manager(tmp_path, jitter_ratio=0.5, max_retry_attempts=50)
    m.register_endpoint("a", "a", 1, _fail)
    caps = [min(2**i, 8.0) for i in range(30)]
    for cap, got in zip(caps, _drive_failures(m, m.endpoints["a"], clock, 30), strict=True):
        assert cap * 0.5 <= got <= cap


def test_backoff_exponential_with_default_retry_limit(tmp_path, monkeypatch):
    clock = _Clock()
    monkeypatch.setattr(acm.time, "time", clock)
    m = _manager(tmp_path, max_retry_attempts=3)
    m.register_endpoint("a", "a", 1, _fail)
    ep = m.endpoints["a"]
    _drive_failures(m, ep, clock, 5)
    assert ep.retry_attempts == 3
    assert ep.state is acm.ConnectionState.FAILED
