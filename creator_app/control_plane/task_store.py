"""Durable SQLite queue and checkpoints for restart-safe control-plane work."""

from __future__ import annotations

import json
import logging
import math
import secrets
import sqlite3
import time
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger(__name__)

MAX_LEASE_SECONDS = 86400
DEFAULT_HEARTBEAT_LEASE_SECONDS = 300.0
LEASE_EXHAUSTED_REASON = "lease expired; retry budget exhausted"

_DEAD_LETTER_UPSERT = (
    "INSERT INTO control_plane_dead_letters "
    "(job_id,payload_json,reason,attempts,last_worker_id,dead_lettered_at,requeued_at,"
    "requeue_count) "
    "SELECT job_id,payload_json,{reason},attempts,worker_id,?,NULL,0 "
    "FROM control_plane_tasks WHERE {where} "
    "ON CONFLICT(job_id) DO UPDATE SET payload_json=excluded.payload_json, "
    "reason=excluded.reason, attempts=excluded.attempts, "
    "last_worker_id=excluded.last_worker_id, "
    "dead_lettered_at=excluded.dead_lettered_at, requeued_at=NULL"
)


def _bounded_seconds(name: str, value: Any, *, minimum_exclusive: bool = False) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < 0
        or value > MAX_LEASE_SECONDS
        or (minimum_exclusive and value == 0)
    ):
        lower = "greater than 0" if minimum_exclusive else "between 0"
        raise ValueError(f"{name} must be finite and {lower} and at most {MAX_LEASE_SECONDS}")
    return float(value)


class TaskStore:
    """Small local queue; it stores task data, never provider credentials."""

    def __init__(self, database: str | Path, *, clock: Callable[[], float] | None = None) -> None:
        self.database = str(database)
        # Injectable clock keeps lease, heartbeat and backoff tests deterministic.
        self._clock: Callable[[], float] = clock if clock is not None else time.time
        Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS control_plane_tasks (
                    job_id TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    state TEXT NOT NULL CHECK (state IN ('queued','running','completed','failed')),
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    worker_id TEXT,
                    lease_until REAL,
                    lease_token TEXT,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    checkpoint_json TEXT,
                    result_json TEXT,
                    error_text TEXT
                )
                """
            )
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(control_plane_tasks)").fetchall()
            }
            if "lease_token" not in columns:
                connection.execute("ALTER TABLE control_plane_tasks ADD COLUMN lease_token TEXT")
            for column in ("lease_seconds", "heartbeat_at", "available_at"):
                if column not in columns:
                    connection.execute(f"ALTER TABLE control_plane_tasks ADD COLUMN {column} REAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS control_plane_dead_letters (
                    job_id TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    attempts INTEGER NOT NULL,
                    last_worker_id TEXT,
                    dead_lettered_at REAL NOT NULL,
                    requeued_at REAL,
                    requeue_count INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_control_plane_tasks_queue "
                "ON control_plane_tasks(state, created_at)"
            )
        Path(self.database).chmod(0o600)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database, timeout=10, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout=10000")
        return connection

    @staticmethod
    def _json(value: Any) -> str:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def enqueue(self, job_id: str, payload: dict[str, Any]) -> None:
        if not job_id.strip():
            raise ValueError("job_id must not be empty")
        now = self._clock()
        try:
            with closing(self._connect()) as connection:
                connection.execute(
                    "INSERT INTO control_plane_tasks "
                    "(job_id,payload_json,state,created_at,updated_at) VALUES (?,?, 'queued',?,?)",
                    (job_id, self._json(payload), now, now),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError(f"job_id already exists: {job_id}") from exc

    def enqueue_many(self, tasks: list[tuple[str, dict[str, Any]]]) -> None:
        """Atomically enqueue a bounded batch of tasks or insert none of them."""
        if not tasks:
            raise ValueError("tasks must not be empty")
        seen: set[str] = set()
        rows: list[tuple[str, str, float, float]] = []
        now = self._clock()
        for job_id, payload in tasks:
            if not isinstance(job_id, str) or not job_id.strip():
                raise ValueError("job_id must not be empty")
            if job_id in seen:
                raise ValueError(f"job_id duplicated in batch: {job_id}")
            if not isinstance(payload, dict):
                raise ValueError("task payload must be an object")
            seen.add(job_id)
            rows.append((job_id, self._json(payload), now, now))
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                connection.executemany(
                    "INSERT INTO control_plane_tasks "
                    "(job_id,payload_json,state,created_at,updated_at) "
                    "VALUES (?, ?, 'queued', ?, ?)",
                    rows,
                )
                connection.commit()
            except sqlite3.IntegrityError as exc:
                connection.rollback()
                raise ValueError("job_id already exists in batch") from exc

    def peek_next(self) -> dict[str, Any] | None:
        """Return the oldest queued task without claiming or mutating it."""
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM control_plane_tasks WHERE state='queued' "
                "AND (available_at IS NULL OR available_at<=?) "
                "ORDER BY created_at, job_id LIMIT 1",
                (self._clock(),),
            ).fetchone()
        return dict(row) if row is not None else None

    def has_open_tasks(self) -> bool:
        """Return whether any task is queued or running, without mutating the queue."""
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT 1 FROM control_plane_tasks WHERE state IN ('queued','running') LIMIT 1"
            ).fetchone()
        return row is not None

    def claim_next(
        self, worker_id: str, *, lease_seconds: float = 300, job_id: str | None = None
    ) -> dict[str, Any] | None:
        if not worker_id.strip():
            raise ValueError("worker_id must not be empty")
        if (
            isinstance(lease_seconds, bool)
            or not isinstance(lease_seconds, (int, float))
            or not math.isfinite(lease_seconds)
            or not 0 <= lease_seconds <= 86400
        ):
            raise ValueError("lease_seconds must be finite and between 0 and 86400")
        now = self._clock()
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            if job_id is None:
                row = connection.execute(
                    "SELECT job_id FROM control_plane_tasks WHERE state='queued' "
                    "AND (available_at IS NULL OR available_at<=?) "
                    "ORDER BY created_at, job_id LIMIT 1",
                    (now,),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT job_id FROM control_plane_tasks WHERE state='queued' AND job_id=? "
                    "AND (available_at IS NULL OR available_at<=?)",
                    (job_id, now),
                ).fetchone()
            if row is None:
                connection.commit()
                return None
            job_id = row["job_id"]
            lease_token = secrets.token_urlsafe(32)
            connection.execute(
                "UPDATE control_plane_tasks SET state='running', worker_id=?, lease_until=?, "
                "lease_token=?, lease_seconds=?, heartbeat_at=NULL, available_at=NULL, "
                "attempts=attempts+1, updated_at=? "
                "WHERE job_id=? AND state='queued'",
                (
                    worker_id,
                    now + max(0.0, lease_seconds),
                    lease_token,
                    float(lease_seconds),
                    now,
                    job_id,
                ),
            )
            claimed = connection.execute(
                "SELECT * FROM control_plane_tasks WHERE job_id=?", (job_id,)
            ).fetchone()
            connection.commit()
        return dict(claimed) if claimed is not None else None

    def save_checkpoint(
        self,
        job_id: str,
        checkpoint: dict[str, Any],
        *,
        worker_id: str,
        lease_token: str,
    ) -> None:
        if not worker_id.strip() or not lease_token.strip():
            raise ValueError("worker_id and lease_token must not be empty")
        now = self._clock()
        with closing(self._connect()) as connection:
            cursor = connection.execute(
                "UPDATE control_plane_tasks SET checkpoint_json=?, updated_at=? "
                "WHERE job_id=? AND state='running' AND lease_until>? "
                "AND worker_id=? AND lease_token=?",
                (self._json(checkpoint), now, job_id, now, worker_id, lease_token),
            )
            if cursor.rowcount != 1:
                raise ValueError(f"job is not running with a valid lease: {job_id}")

    def finish(
        self,
        job_id: str,
        *,
        success: bool,
        result: dict[str, Any] | None = None,
        error: str | None = None,
        worker_id: str,
        lease_token: str,
    ) -> None:
        if not worker_id.strip() or not lease_token.strip():
            raise ValueError("worker_id and lease_token must not be empty")
        state = "completed" if success else "failed"
        now = self._clock()
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute(
                "UPDATE control_plane_tasks SET state=?, result_json=?, error_text=?, "
                "worker_id=NULL, lease_until=NULL, lease_token=NULL, updated_at=? "
                "WHERE job_id=? AND state='running' AND lease_until>? "
                "AND worker_id=? AND lease_token=?",
                (
                    state,
                    self._json(result) if result is not None else None,
                    error,
                    now,
                    job_id,
                    now,
                    worker_id,
                    lease_token,
                ),
            )
            if cursor.rowcount != 1:
                connection.rollback()
                raise ValueError(f"job is not running with a valid lease: {job_id}")
            if not success:
                try:
                    # worker_id was cleared above, so record the finishing worker explicitly.
                    connection.execute(
                        _DEAD_LETTER_UPSERT.format(reason="?", where="job_id=?"),
                        (error or "task failed", now, job_id),
                    )
                    connection.execute(
                        "UPDATE control_plane_dead_letters SET last_worker_id=? WHERE job_id=?",
                        (worker_id, job_id),
                    )
                except sqlite3.Error:
                    connection.rollback()
                    raise
            connection.commit()
        if not success:
            LOGGER.warning(
                "control-plane task dead-lettered",
                extra={"job_id": job_id, "worker_id": worker_id, "reason": error or "task failed"},
            )

    def requeue_expired(
        self,
        *,
        max_attempts: int = 3,
        backoff_base_seconds: float = 0.0,
        backoff_max_seconds: float = 300.0,
    ) -> int:
        """Requeue expired leases within a bounded retry budget.

        Returns the number of jobs requeued. Jobs that have exhausted the budget
        are marked failed, recorded in the dead-letter queue in the same
        transaction, and are deliberately not included in the return value.

        ``backoff_base_seconds`` delays the next claim by
        ``min(backoff_max_seconds, base * 2 ** (attempts - 1))``; the default of 0
        keeps the historical immediate-retry behaviour.
        """
        if not 1 <= max_attempts <= 10:
            raise ValueError("max_attempts must be between 1 and 10")
        base = _bounded_seconds("backoff_base_seconds", backoff_base_seconds)
        cap = _bounded_seconds("backoff_max_seconds", backoff_max_seconds)
        now = self._clock()
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                exhausted = [
                    row["job_id"]
                    for row in connection.execute(
                        "SELECT job_id FROM control_plane_tasks "
                        "WHERE state='running' AND lease_until<=? AND attempts>=?",
                        (now, max_attempts),
                    ).fetchall()
                ]
                connection.execute(
                    _DEAD_LETTER_UPSERT.format(
                        reason="COALESCE(error_text, ?)",
                        where="state='running' AND lease_until<=? AND attempts>=?",
                    ),
                    (LEASE_EXHAUSTED_REASON, now, now, max_attempts),
                )
                connection.execute(
                    "UPDATE control_plane_tasks SET state='failed', worker_id=NULL, "
                    "lease_until=NULL, lease_token=NULL, "
                    "error_text=COALESCE(error_text, ?), updated_at=? "
                    "WHERE state='running' AND lease_until<=? AND attempts>=?",
                    (LEASE_EXHAUSTED_REASON, now, now, max_attempts),
                )
                retryable = connection.execute(
                    "SELECT job_id, attempts FROM control_plane_tasks "
                    "WHERE state='running' AND lease_until<=? AND attempts<?",
                    (now, max_attempts),
                ).fetchall()
                requeued = 0
                for row in retryable:
                    delay = min(cap, base * (2 ** max(0, int(row["attempts"]) - 1)))
                    cursor = connection.execute(
                        "UPDATE control_plane_tasks SET state='queued', worker_id=NULL, "
                        "lease_until=NULL, lease_token=NULL, available_at=?, updated_at=? "
                        "WHERE job_id=? AND state='running' AND lease_until<=?",
                        (now + delay if delay > 0 else None, now, row["job_id"], now),
                    )
                    requeued += cursor.rowcount
                connection.commit()
            except sqlite3.Error:
                connection.rollback()
                raise
        for job_id in exhausted:
            LOGGER.warning(
                "control-plane task dead-lettered",
                extra={"job_id": job_id, "reason": LEASE_EXHAUSTED_REASON},
            )
        return requeued

    def heartbeat(
        self,
        job_id: str,
        *,
        worker_id: str,
        lease_token: str,
        lease_seconds: float | None = None,
    ) -> float:
        """Extend the lease of a task the caller still owns; return the new lease end.

        Fenced by ``worker_id`` + ``lease_token``: a stale or reclaimed worker gets
        ``ValueError``. The lease is never shortened, so duplicate or out-of-order
        heartbeats cannot make an active worker look stale.
        """
        if not worker_id.strip() or not lease_token.strip():
            raise ValueError("worker_id and lease_token must not be empty")
        if lease_seconds is not None:
            _bounded_seconds("lease_seconds", lease_seconds, minimum_exclusive=True)
        now = self._clock()
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT lease_seconds FROM control_plane_tasks "
                "WHERE job_id=? AND state='running' AND lease_until>? "
                "AND worker_id=? AND lease_token=?",
                (job_id, now, worker_id, lease_token),
            ).fetchone()
            if row is None:
                connection.rollback()
                raise ValueError(f"job is not running with a valid lease: {job_id}")
            extension = lease_seconds
            if extension is None:
                stored = row["lease_seconds"]
                extension = stored if stored and stored > 0 else DEFAULT_HEARTBEAT_LEASE_SECONDS
            connection.execute(
                "UPDATE control_plane_tasks SET lease_until=MAX(lease_until, ?), "
                "heartbeat_at=MAX(COALESCE(heartbeat_at, 0), ?), updated_at=? "
                "WHERE job_id=? AND worker_id=? AND lease_token=?",
                (now + float(extension), now, now, job_id, worker_id, lease_token),
            )
            lease_until = connection.execute(
                "SELECT lease_until FROM control_plane_tasks WHERE job_id=?", (job_id,)
            ).fetchone()["lease_until"]
            connection.commit()
        return float(lease_until)

    def list_stale(self) -> list[dict[str, Any]]:
        """Running tasks whose lease (heartbeat) has expired; read-only."""
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT * FROM control_plane_tasks WHERE state='running' AND lease_until<=? "
                "ORDER BY lease_until, job_id",
                (self._clock(),),
            ).fetchall()
        items = [dict(row) for row in rows]
        for item in items:
            item.pop("lease_token", None)
        return items

    def list_dead_letters(
        self, *, include_requeued: bool = False, limit: int = 100
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        query = "SELECT * FROM control_plane_dead_letters"
        if not include_requeued:
            query += " WHERE requeued_at IS NULL"
        query += " ORDER BY dead_lettered_at, job_id LIMIT ?"
        with closing(self._connect()) as connection:
            rows = connection.execute(query, (limit,)).fetchall()
        return [dict(row) for row in rows]

    def get_dead_letter(self, job_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM control_plane_dead_letters WHERE job_id=?", (job_id,)
            ).fetchone()
        return dict(row) if row is not None else None

    def requeue_dead_letter(self, job_id: str) -> bool:
        """Return a dead-lettered task to the queue exactly once.

        Returns False (and changes nothing) unless the task is currently failed
        and has an un-requeued dead-letter record, so repeated calls cannot
        create duplicate executions. The attempt counter is reset; the previous
        count stays in the dead-letter record.
        """
        now = self._clock()
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                marked = connection.execute(
                    "UPDATE control_plane_dead_letters SET requeued_at=?, "
                    "requeue_count=requeue_count+1 "
                    "WHERE job_id=? AND requeued_at IS NULL AND EXISTS ("
                    "SELECT 1 FROM control_plane_tasks WHERE job_id=? AND state='failed')",
                    (now, job_id, job_id),
                )
                if marked.rowcount != 1:
                    connection.rollback()
                    return False
                connection.execute(
                    "UPDATE control_plane_tasks SET state='queued', attempts=0, "
                    "error_text=NULL, result_json=NULL, worker_id=NULL, lease_until=NULL, "
                    "lease_token=NULL, available_at=NULL, updated_at=? "
                    "WHERE job_id=? AND state='failed'",
                    (now, job_id),
                )
                connection.commit()
            except sqlite3.Error:
                connection.rollback()
                raise
        LOGGER.info("control-plane dead letter requeued", extra={"job_id": job_id})
        return True

    def get(self, job_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM control_plane_tasks WHERE job_id=?", (job_id,)
            ).fetchone()
        if row is None:
            return None
        item = dict(row)
        item.pop("lease_token", None)
        return item
