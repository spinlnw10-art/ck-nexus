"""Failure/recovery tests for the control-plane dead-letter queue and heartbeats.

All data is synthetic; storage is a temporary local SQLite file; time is driven by
a deterministic fake clock so no test depends on wall-clock sleeps for correctness.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import closing

import pytest

from creator_app.control_plane.task_store import TaskStore
from creator_app.control_plane.verification import ControlPlaneVerifier
from creator_app.control_plane.worker import RepairWorker


class FakeClock:
    def __init__(self, start: float = 1_000_000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def store(tmp_path, clock) -> TaskStore:
    return TaskStore(tmp_path / "tasks.sqlite3", clock=clock)


def _expire_and_requeue(store: TaskStore, clock: FakeClock, worker: str, **kwargs) -> int:
    claimed = store.claim_next(worker, lease_seconds=10)
    assert claimed is not None
    clock.advance(11)
    return store.requeue_expired(**kwargs)


# --------------------------------------------------------------------------- DLQ


def test_exhausted_retry_budget_moves_task_to_dead_letter_queue(store, clock) -> None:
    store.enqueue("job-dlq", {"handler": "synthetic"})
    assert _expire_and_requeue(store, clock, "worker-a", max_attempts=2) == 1
    assert store.list_dead_letters() == []
    assert _expire_and_requeue(store, clock, "worker-b", max_attempts=2) == 0

    letters = store.list_dead_letters()
    assert len(letters) == 1
    letter = letters[0]
    assert letter["job_id"] == "job-dlq"
    assert letter["attempts"] == 2
    assert "retry budget exhausted" in letter["reason"]
    assert letter["last_worker_id"] == "worker-b"
    assert json.loads(letter["payload_json"]) == {"handler": "synthetic"}
    assert store.get("job-dlq")["state"] == "failed"


def test_task_with_remaining_retries_is_not_dead_lettered_early(store, clock) -> None:
    store.enqueue("job-retry", {"handler": "synthetic"})
    assert _expire_and_requeue(store, clock, "worker-a", max_attempts=3) == 1
    assert _expire_and_requeue(store, clock, "worker-a", max_attempts=3) == 1
    assert store.list_dead_letters() == []
    assert store.get("job-retry")["state"] == "queued"
    assert store.get_dead_letter("job-retry") is None


def test_requeue_backoff_is_applied_bounded_and_prevents_busy_loop(store, clock) -> None:
    store.enqueue("job-backoff", {"handler": "synthetic"})
    kwargs = {"max_attempts": 5, "backoff_base_seconds": 10, "backoff_max_seconds": 25}

    assert _expire_and_requeue(store, clock, "worker-a", **kwargs) == 1
    # attempt 1 -> 10s delay: immediate re-claim is refused (no hot loop).
    assert store.claim_next("worker-a", lease_seconds=10) is None
    assert store.peek_next() is None
    clock.advance(9.9)
    assert store.claim_next("worker-a", lease_seconds=10) is None
    clock.advance(0.2)
    claimed = store.claim_next("worker-a", lease_seconds=10)
    assert claimed is not None and claimed["attempts"] == 2

    clock.advance(11)
    assert store.requeue_expired(**kwargs) == 1
    # attempt 2 -> 20s delay.
    clock.advance(19.9)
    assert store.claim_next("worker-a", lease_seconds=10) is None
    clock.advance(0.2)
    claimed = store.claim_next("worker-a", lease_seconds=10)
    assert claimed is not None and claimed["attempts"] == 3

    clock.advance(11)
    assert store.requeue_expired(**kwargs) == 1
    # attempt 3 -> 40s, capped at 25s.
    clock.advance(24.9)
    assert store.claim_next("worker-a", lease_seconds=10) is None
    clock.advance(0.2)
    assert store.claim_next("worker-a", lease_seconds=10) is not None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"backoff_base_seconds": -1},
        {"backoff_base_seconds": float("nan")},
        {"backoff_max_seconds": float("inf")},
        {"backoff_max_seconds": 86401},
        {"backoff_base_seconds": True},
    ],
)
def test_requeue_rejects_invalid_backoff(store, kwargs) -> None:
    with pytest.raises(ValueError, match="backoff"):
        store.requeue_expired(**kwargs)


def test_default_requeue_keeps_legacy_immediate_retry(store, clock) -> None:
    store.enqueue("job-legacy", {"handler": "synthetic"})
    assert _expire_and_requeue(store, clock, "worker-a") == 1
    assert store.claim_next("worker-b", lease_seconds=10) is not None


def test_terminal_worker_failure_is_recorded_in_dead_letter_queue(store) -> None:
    store.enqueue("job-boom", {"handler": "boom"})

    def boom(_payload):
        raise RuntimeError("synthetic handler failure")

    worker = RepairWorker(
        store=store,
        verifier=ControlPlaneVerifier(max_repairs=0),
        handlers={"boom": boom},
        worker_id="worker-a",
    )
    result = worker.run_once()
    assert result.state == "failed"
    letter = store.get_dead_letter("job-boom")
    assert letter is not None
    assert "synthetic handler failure" in letter["reason"]
    assert letter["attempts"] == 1
    assert letter["last_worker_id"] == "worker-a"


def test_requeue_from_dead_letter_queue_is_single_shot(store, clock) -> None:
    store.enqueue("job-requeue", {"handler": "synthetic"})
    _expire_and_requeue(store, clock, "worker-a", max_attempts=1)
    assert store.get_dead_letter("job-requeue") is not None

    assert store.requeue_dead_letter("job-requeue") is True
    # A second requeue (e.g. a double click / retried API call) must not
    # create a second execution.
    assert store.requeue_dead_letter("job-requeue") is False
    item = store.get("job-requeue")
    assert item["state"] == "queued"
    assert item["attempts"] == 0
    assert item["error_text"] is None

    first = store.claim_next("worker-a", lease_seconds=10)
    second = store.claim_next("worker-b", lease_seconds=10)
    assert first is not None and first["job_id"] == "job-requeue"
    assert second is None
    letter = store.get_dead_letter("job-requeue")
    assert letter["requeue_count"] == 1
    assert letter["requeued_at"] == pytest.approx(clock.now)
    assert store.list_dead_letters() == []
    assert len(store.list_dead_letters(include_requeued=True)) == 1


def test_requeue_dead_letter_refuses_tasks_not_dead_lettered(store) -> None:
    store.enqueue("job-live", {"handler": "synthetic"})
    assert store.requeue_dead_letter("job-live") is False
    assert store.requeue_dead_letter("does-not-exist") is False
    claimed = store.claim_next("worker-a", lease_seconds=10)
    assert store.requeue_dead_letter("job-live") is False
    assert store.get("job-live")["state"] == "running"
    assert claimed is not None


def test_dead_letter_can_be_dead_lettered_again_after_requeue(store, clock) -> None:
    store.enqueue("job-again", {"handler": "synthetic"})
    _expire_and_requeue(store, clock, "worker-a", max_attempts=1)
    assert store.requeue_dead_letter("job-again") is True
    _expire_and_requeue(store, clock, "worker-b", max_attempts=1)
    letter = store.get_dead_letter("job-again")
    assert letter["requeued_at"] is None
    assert letter["requeue_count"] == 1
    assert letter["last_worker_id"] == "worker-b"
    assert store.requeue_dead_letter("job-again") is True


def test_malformed_stored_payload_is_dead_lettered_not_retried(store, tmp_path) -> None:
    store.enqueue("job-malformed", {"handler": "synthetic"})
    with closing(sqlite3.connect(tmp_path / "tasks.sqlite3")) as connection:
        connection.execute(
            "UPDATE control_plane_tasks SET payload_json=? WHERE job_id=?",
            ("{not-json", "job-malformed"),
        )
        connection.commit()
    worker = RepairWorker(
        store=store,
        verifier=ControlPlaneVerifier(max_repairs=0),
        handlers={"synthetic": lambda payload: {"ok": True, "evidence_refs": ["e://x"]}},
        worker_id="worker-a",
    )
    result = worker.run_once()
    assert result.state == "failed"
    assert result.error == "invalid task payload"
    assert store.get("job-malformed")["state"] == "failed"
    assert store.get_dead_letter("job-malformed")["reason"] == "invalid task payload"


def test_dead_letter_write_failure_does_not_silently_lose_task(store, clock, tmp_path) -> None:
    store.enqueue("job-atomic", {"handler": "synthetic"})
    with closing(sqlite3.connect(tmp_path / "tasks.sqlite3")) as connection:
        connection.execute(
            "CREATE TRIGGER block_dlq BEFORE INSERT ON control_plane_dead_letters "
            "BEGIN SELECT RAISE(ABORT, 'synthetic storage failure'); END"
        )
        connection.commit()
    store.claim_next("worker-a", lease_seconds=10)
    clock.advance(11)
    with pytest.raises(sqlite3.DatabaseError, match="synthetic storage failure"):
        store.requeue_expired(max_attempts=1)
    # The state transition rolled back with the failed DLQ write: the task is
    # still recoverable rather than 'failed' with no dead-letter record.
    item = store.get("job-atomic")
    assert item["state"] == "running"
    assert store.get_dead_letter("job-atomic") is None

    with closing(sqlite3.connect(tmp_path / "tasks.sqlite3")) as connection:
        connection.execute("DROP TRIGGER block_dlq")
        connection.commit()
    assert store.requeue_expired(max_attempts=1) == 0
    assert store.get_dead_letter("job-atomic") is not None


def test_storage_failure_during_finish_leaves_task_recoverable(store, clock, monkeypatch) -> None:
    store.enqueue("job-finish-fail", {"handler": "ok"})

    def broken_finish(*_args, **_kwargs):
        raise sqlite3.OperationalError("synthetic disk I/O error")

    monkeypatch.setattr(store, "finish", broken_finish)
    worker = RepairWorker(
        store=store,
        verifier=ControlPlaneVerifier(max_repairs=0),
        handlers={"ok": lambda payload: {"ok": True, "evidence_refs": ["e://ok"]}},
        worker_id="worker-a",
        lease_seconds=10,
    )
    with pytest.raises(sqlite3.OperationalError):
        worker.run_once()
    monkeypatch.undo()
    assert store.get("job-finish-fail")["state"] == "running"
    clock.advance(11)
    assert store.requeue_expired(max_attempts=3) == 1
    assert store.get("job-finish-fail")["state"] == "queued"


def test_dead_letter_state_survives_restart(tmp_path, clock) -> None:
    db_path = tmp_path / "tasks.sqlite3"
    first = TaskStore(db_path, clock=clock)
    first.enqueue("job-persist", {"handler": "synthetic"})
    first.claim_next("worker-a", lease_seconds=10)
    clock.advance(11)
    first.requeue_expired(max_attempts=1)

    reopened = TaskStore(db_path, clock=clock)
    letter = reopened.get_dead_letter("job-persist")
    assert letter is not None and letter["attempts"] == 1
    assert reopened.requeue_dead_letter("job-persist") is True
    again = TaskStore(db_path, clock=clock)
    assert again.requeue_dead_letter("job-persist") is False
    assert again.get("job-persist")["state"] == "queued"


def test_legacy_database_gains_dead_letter_and_heartbeat_schema(tmp_path, clock) -> None:
    db_path = tmp_path / "legacy.sqlite3"
    with closing(sqlite3.connect(db_path)) as connection:
        connection.execute(
            """
            CREATE TABLE control_plane_tasks (
                job_id TEXT PRIMARY KEY,
                payload_json TEXT NOT NULL,
                state TEXT NOT NULL CHECK (state IN ('queued','running','completed','failed')),
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                worker_id TEXT,
                lease_until REAL,
                attempts INTEGER NOT NULL DEFAULT 0,
                checkpoint_json TEXT,
                result_json TEXT,
                error_text TEXT
            )
            """
        )
        connection.execute(
            "INSERT INTO control_plane_tasks (job_id,payload_json,state,created_at,updated_at) "
            "VALUES ('old','{}','queued',1,1)"
        )
        connection.commit()
    store = TaskStore(db_path, clock=clock)
    claimed = store.claim_next("worker-a", lease_seconds=10)
    assert claimed is not None and claimed["job_id"] == "old"
    store.heartbeat("old", worker_id="worker-a", lease_token=claimed["lease_token"])
    assert store.list_dead_letters() == []


# --------------------------------------------------------------------- Heartbeat


def test_heartbeat_extends_lease_of_active_worker(store, clock) -> None:
    store.enqueue("job-hb", {"handler": "synthetic"})
    claimed = store.claim_next("worker-a", lease_seconds=10)
    token = claimed["lease_token"]
    for _ in range(5):
        clock.advance(8)
        lease_until = store.heartbeat("job-hb", worker_id="worker-a", lease_token=token)
        assert lease_until == pytest.approx(clock.now + 10)
    # 40s of wall time elapsed, far beyond the original 10s lease, but the
    # active worker is not stale and is not requeued.
    assert store.list_stale() == []
    assert store.requeue_expired() == 0
    item = store.get("job-hb")
    assert item["state"] == "running"
    assert item["heartbeat_at"] == pytest.approx(clock.now)
    store.finish("job-hb", success=True, result={}, worker_id="worker-a", lease_token=token)


def test_missed_heartbeat_is_detected_after_timeout(store, clock) -> None:
    store.enqueue("job-missed", {"handler": "synthetic"})
    claimed = store.claim_next("worker-a", lease_seconds=10)
    clock.advance(9.9)
    assert store.list_stale() == []
    clock.advance(0.2)
    stale = store.list_stale()
    assert [item["job_id"] for item in stale] == ["job-missed"]
    assert stale[0]["worker_id"] == "worker-a"
    assert "lease_token" not in stale[0]
    with pytest.raises(ValueError, match="valid lease"):
        store.heartbeat("job-missed", worker_id="worker-a", lease_token=claimed["lease_token"])


def test_stale_worker_is_recovered_and_fenced_out(store, clock) -> None:
    store.enqueue("job-stale", {"handler": "synthetic"})
    old = store.claim_next("worker-a", lease_seconds=10)
    clock.advance(11)
    assert store.requeue_expired(max_attempts=3) == 1
    new = store.claim_next("worker-b", lease_seconds=10)
    assert new is not None
    lease_before = new["lease_until"]
    # The revived stale worker cannot extend (or steal) the new owner's lease
    # and cannot finish the task, so the task is not executed twice.
    with pytest.raises(ValueError, match="valid lease"):
        store.heartbeat("job-stale", worker_id="worker-a", lease_token=old["lease_token"])
    with pytest.raises(ValueError, match="valid lease"):
        store.heartbeat("job-stale", worker_id="worker-b", lease_token=old["lease_token"])
    with pytest.raises(ValueError, match="valid lease"):
        store.finish(
            "job-stale", success=True, worker_id="worker-a", lease_token=old["lease_token"]
        )
    item = store.get("job-stale")
    assert item["worker_id"] == "worker-b"
    assert item["lease_until"] == pytest.approx(lease_before)


def test_duplicate_or_out_of_order_heartbeat_never_shortens_lease(store, clock) -> None:
    store.enqueue("job-order", {"handler": "synthetic"})
    claimed = store.claim_next("worker-a", lease_seconds=10)
    token = claimed["lease_token"]
    long_lease = store.heartbeat(
        "job-order", worker_id="worker-a", lease_token=token, lease_seconds=60
    )
    duplicate = store.heartbeat(
        "job-order", worker_id="worker-a", lease_token=token, lease_seconds=60
    )
    late_short = store.heartbeat(
        "job-order", worker_id="worker-a", lease_token=token, lease_seconds=5
    )
    assert duplicate == pytest.approx(long_lease)
    assert late_short == pytest.approx(long_lease)
    assert store.get("job-order")["lease_until"] == pytest.approx(long_lease)
    assert store.get("job-order")["attempts"] == 1


@pytest.mark.parametrize("lease_seconds", [0, -1, 86401, float("inf"), float("nan"), True])
def test_heartbeat_rejects_invalid_lease_duration(store, lease_seconds) -> None:
    store.enqueue("job-hb-bad", {"handler": "synthetic"})
    claimed = store.claim_next("worker-a", lease_seconds=10)
    with pytest.raises(ValueError, match="lease_seconds"):
        store.heartbeat(
            "job-hb-bad",
            worker_id="worker-a",
            lease_token=claimed["lease_token"],
            lease_seconds=lease_seconds,
        )


def test_heartbeat_after_finish_is_rejected(store) -> None:
    store.enqueue("job-done", {"handler": "synthetic"})
    claimed = store.claim_next("worker-a", lease_seconds=10)
    token = claimed["lease_token"]
    store.finish("job-done", success=True, result={}, worker_id="worker-a", lease_token=token)
    with pytest.raises(ValueError, match="valid lease"):
        store.heartbeat("job-done", worker_id="worker-a", lease_token=token)
    assert store.get("job-done")["state"] == "completed"


def _heartbeat_threads() -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name.startswith("cknexus-heartbeat")]


def test_worker_heartbeats_keep_long_task_alive_and_thread_stops(tmp_path) -> None:
    # Real clock here on purpose: this exercises the background pump end to end.
    store = TaskStore(tmp_path / "tasks.sqlite3")
    store.enqueue("job-long", {"handler": "long"})
    started = threading.Event()
    release = threading.Event()
    beats: list[float] = []
    original = store.heartbeat

    def counting_heartbeat(*args, **kwargs):
        value = original(*args, **kwargs)
        beats.append(value)
        return value

    store.heartbeat = counting_heartbeat  # type: ignore[method-assign]

    def long_handler(_payload):
        started.set()
        assert release.wait(5)
        return {"ok": True, "evidence_refs": ["e://long"]}

    worker = RepairWorker(
        store=store,
        verifier=ControlPlaneVerifier(max_repairs=0),
        handlers={"long": long_handler},
        worker_id="worker-a",
        lease_seconds=0.5,
        heartbeat_interval=0.05,
    )
    outcome: dict[str, object] = {}
    runner = threading.Thread(target=lambda: outcome.setdefault("r", worker.run_once()))
    runner.start()
    assert started.wait(5)
    # Run for well past the 0.5s lease; the heartbeat must keep it valid.
    deadline = threading.Event()
    deadline.wait(1.0)
    assert store.requeue_expired() == 0
    release.set()
    runner.join(5)
    assert not runner.is_alive()
    assert outcome["r"].state == "completed"
    assert len(beats) >= 3
    assert store.get("job-long")["state"] == "completed"
    assert _heartbeat_threads() == []


def test_worker_heartbeat_thread_stops_on_handler_failure_and_timeout(tmp_path) -> None:
    store = TaskStore(tmp_path / "tasks.sqlite3")
    store.enqueue("job-fail", {"handler": "boom"})
    store.enqueue("job-slow", {"handler": "slow"})
    gate = threading.Event()

    def boom(_payload):
        raise RuntimeError("synthetic failure")

    def slow(_payload):
        gate.wait(0.5)
        return {"ok": True, "evidence_refs": ["e://slow"]}

    worker = RepairWorker(
        store=store,
        verifier=ControlPlaneVerifier(max_repairs=0),
        handlers={"boom": boom, "slow": slow},
        worker_id="worker-a",
        execution_timeout=0.2,
        lease_seconds=5,
        heartbeat_interval=0.02,
    )
    assert worker.run_once(job_id="job-fail").state == "failed"
    assert _heartbeat_threads() == []
    result = worker.run_once(job_id="job-slow")
    gate.set()
    assert result.state == "failed"
    assert "timeout" in (result.error or "")
    assert _heartbeat_threads() == []


def test_heartbeat_pump_start_stop_is_idempotent(store) -> None:
    from creator_app.control_plane.worker import HeartbeatPump

    store.enqueue("job-pump", {"handler": "synthetic"})
    claimed = store.claim_next("worker-a", lease_seconds=10)
    pump = HeartbeatPump(
        store=store,
        job_id="job-pump",
        worker_id="worker-a",
        lease_token=claimed["lease_token"],
        lease_seconds=10,
        interval=0.01,
    )
    pump.start()
    first_thread = pump.thread
    pump.start()
    pump.start()
    assert pump.thread is first_thread
    assert len(_heartbeat_threads()) == 1
    pump.stop()
    pump.stop()
    assert _heartbeat_threads() == []
    with pytest.raises(RuntimeError, match="stopped"):
        pump.start()


def test_heartbeat_pump_records_lost_lease_and_stops(store, clock) -> None:
    from creator_app.control_plane.worker import HeartbeatPump

    store.enqueue("job-lost", {"handler": "synthetic"})
    claimed = store.claim_next("worker-a", lease_seconds=10)
    clock.advance(11)  # lease already expired in the fake clock
    pump = HeartbeatPump(
        store=store,
        job_id="job-lost",
        worker_id="worker-a",
        lease_token=claimed["lease_token"],
        lease_seconds=10,
        interval=0.01,
    )
    pump.start()
    assert pump.lease_lost.wait(2)
    pump.stop()
    assert "valid lease" in (pump.last_error or "")
    assert _heartbeat_threads() == []


@pytest.mark.parametrize("interval", [0, -1, float("nan"), float("inf")])
def test_worker_rejects_invalid_heartbeat_interval(store, interval) -> None:
    with pytest.raises(ValueError, match="heartbeat_interval"):
        RepairWorker(
            store=store,
            verifier=ControlPlaneVerifier(max_repairs=0),
            handlers={},
            worker_id="worker-a",
            lease_seconds=10,
            heartbeat_interval=interval,
        )


def test_worker_rejects_heartbeat_interval_not_shorter_than_lease(store) -> None:
    with pytest.raises(ValueError, match="heartbeat_interval"):
        RepairWorker(
            store=store,
            verifier=ControlPlaneVerifier(max_repairs=0),
            handlers={},
            worker_id="worker-a",
            lease_seconds=10,
            heartbeat_interval=10,
        )
