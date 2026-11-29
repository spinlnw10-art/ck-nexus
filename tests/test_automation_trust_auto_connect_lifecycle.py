"""AutoConnect lifecycle tests: timeout, shutdown, restart (sandbox evidence only)."""

from __future__ import annotations

import asyncio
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
    kw.setdefault("base_backoff_sec", 0.0)
    kw.setdefault("max_backoff_sec", 8.0)
    return acm.AutoConnectConfig(state_file=str(tmp_path / "state.json"), **kw)


async def _ok() -> bool:
    return True


async def _hang() -> bool:
    await asyncio.sleep(60)
    return True


def test_connect_timeout_marks_failed_and_releases_lock(tmp_path):
    async def scenario() -> float:
        m = acm.AutoConnectManager(_cfg(tmp_path))
        m.register_endpoint("slow", "slow", 1, _hang, timeout_seconds=0.05)
        t0 = real_time.perf_counter()
        await asyncio.wait_for(m._try_connect(m.endpoints["slow"]), 2)
        elapsed = real_time.perf_counter() - t0
        ep = m.endpoints["slow"]
        assert ep.state is acm.ConnectionState.FAILED
        assert ep.consecutive_failures == 1
        assert m.stats["failed_connections"] == 1
        assert not m._endpoint_locks["slow"].locked()
        return elapsed

    assert asyncio.run(scenario()) < 1.0


def test_health_check_timeout_triggers_failover(tmp_path):
    async def scenario() -> None:
        connects = 0

        async def connect() -> bool:
            nonlocal connects
            connects += 1
            return True

        m = acm.AutoConnectManager(_cfg(tmp_path))
        m._running = True
        m.register_endpoint("a", "a", 1, connect, health_check=_hang, timeout_seconds=0.05)
        await m._try_connect(m.endpoints["a"])
        assert connects == 1
        await asyncio.wait_for(m._health_check_all(), 2)
        assert connects == 2  # unhealthy endpoint was reconnected
        assert m.endpoints["a"].consecutive_failures == 0
        assert m.endpoints["a"].state is acm.ConnectionState.CONNECTED

    asyncio.run(scenario())


def test_stop_without_start_and_double_stop_are_safe(tmp_path):
    async def scenario() -> None:
        m = acm.AutoConnectManager(_cfg(tmp_path))
        m.register_endpoint("a", "a", 1, _ok)
        await m.stop()
        await m.stop()
        assert m._running is False
        await m.start()
        await m.stop()
        await m.stop()
        assert m._running is False
        assert m._health_task is None or m._health_task.done()

    asyncio.run(scenario())


def test_double_start_does_not_leak_health_monitor(tmp_path):
    async def scenario() -> None:
        m = acm.AutoConnectManager(_cfg(tmp_path, health_check_interval_sec=0.01))
        m.register_endpoint("a", "a", 1, _ok)
        await m.start()
        first = m._health_task
        await m.start()
        await asyncio.sleep(0.03)
        await asyncio.wait_for(m.stop(), 2)
        monitors = [
            t
            for t in asyncio.all_tasks()
            if t is not asyncio.current_task()
            and getattr(t.get_coro(), "__qualname__", "").endswith("_health_monitor_loop")
        ]
        assert monitors == [], "health monitor task still running after stop()"
        assert first is not None and first.done()

    asyncio.run(scenario())


def test_restart_after_stop_reconnects(tmp_path):
    async def scenario() -> None:
        m = acm.AutoConnectManager(_cfg(tmp_path, health_check_interval_sec=0.01))
        m.register_endpoint("a", "a", 1, _ok)
        await m.start()
        await m.stop()
        await m.start()
        assert m._running is True
        assert m._health_task is not None and not m._health_task.done()
        assert m.endpoints["a"].state is acm.ConnectionState.CONNECTED
        await m.stop()

    asyncio.run(scenario())


def test_health_monitor_survives_unexpected_error(tmp_path):
    async def scenario() -> int:
        calls = 0
        m = acm.AutoConnectManager(_cfg(tmp_path, health_check_interval_sec=0.01))
        m.register_endpoint("a", "a", 1, _ok)

        async def boom() -> None:
            nonlocal calls
            calls += 1
            raise RuntimeError("boom")

        m._health_check_all = boom  # type: ignore[method-assign]
        await m.start()
        for _ in range(100):
            if calls >= 3:
                break
            await asyncio.sleep(0.01)
        await asyncio.wait_for(m.stop(), 2)
        return calls

    assert asyncio.run(scenario()) >= 3
