"""Durable storage for auto-communication room messages.

This module is intentionally additive: it persists ``AgentMessage`` records to a
local SQLite database (or a caller-supplied path) without changing the
in-memory bus behaviour. Production deployments can swap the backend for D1 by
implementing the same small interface.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import tempfile
import threading
from contextlib import closing
from pathlib import Path
from typing import Protocol

from creator_app.ai_team.auto_response import AgentMessage

DEFAULT_ROOM_DB_ENV = "CKNEXUS_ROOM_DB"
DEFAULT_ROOM_DB_PATH = "cknexus_rooms.sqlite3"
DEFAULT_ROOM_DB_ROOT = tempfile.gettempdir()
_ROOM_DB_FILENAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\.sqlite3\Z")


class RoomStore(Protocol):
    """Minimal persistence interface for room messages."""

    def append(self, message: AgentMessage) -> None:
        ...

    def history(self, room_id: str, *, limit: int | None = None) -> tuple[AgentMessage, ...]:
        ...

    def list_rooms(self) -> tuple[str, ...]:
        ...


class SqliteRoomStore:
    """SQLite-backed implementation of :class:`RoomStore`."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        raw_path = (
            db_path
            if db_path is not None
            else os.getenv(DEFAULT_ROOM_DB_ENV, DEFAULT_ROOM_DB_PATH)
        )
        self._path = self._resolve_db_path(raw_path)
        self._lock = threading.Lock()
        self._init_schema()

    def _resolve_db_path(self, db_path: str | Path) -> Path:
        filename = str(db_path)
        if not _ROOM_DB_FILENAME_RE.fullmatch(filename):
            raise ValueError("Database path must be a simple .sqlite3 filename")
        return Path(DEFAULT_ROOM_DB_ROOT).resolve() / filename

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, closing(self._connect()) as conn, conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS room_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    message_id TEXT NOT NULL,
                    conversation_id TEXT NOT NULL,
                    correlation_id TEXT NOT NULL,
                    sender TEXT NOT NULL,
                    recipient TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    content TEXT NOT NULL,
                    hop_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    metadata TEXT NOT NULL DEFAULT '{}'
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_room_messages_conv "
                "ON room_messages(conversation_id)"
            )
            conn.commit()

    def append(self, message: AgentMessage) -> None:
        try:
            payload = json.dumps(message.metadata or {}, ensure_ascii=False)
        except (TypeError, ValueError):
            payload = "{}"
        with self._lock, closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO room_messages
                (message_id, conversation_id, correlation_id, sender, recipient,
                 kind, content, hop_count, created_at, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    message.message_id,
                    message.conversation_id,
                    message.correlation_id,
                    message.sender,
                    message.recipient,
                    message.kind,
                    message.content,
                    int(message.hop_count),
                    message.created_at,
                    payload,
                ),
            )
            conn.commit()

    def history(self, room_id: str, *, limit: int | None = None) -> tuple[AgentMessage, ...]:
        if not isinstance(room_id, str) or not room_id.strip():
            return ()
        if limit is not None:
            try:
                limit = max(1, min(int(limit), 1000))
            except (TypeError, ValueError):
                limit = 100
        query = """
            SELECT message_id, conversation_id, correlation_id, sender, recipient,
                   kind, content, hop_count, created_at, metadata
            FROM room_messages
            WHERE conversation_id = ?
        """
        params: tuple[object, ...] = (room_id.strip(),)
        if limit is None:
            query += " ORDER BY id ASC"
        else:
            query += " ORDER BY id DESC LIMIT ?"
            params += (limit,)
        with self._lock, closing(self._connect()) as conn, conn:
            rows = conn.execute(query, params).fetchall()
        if limit is not None:
            rows.reverse()
        result: list[AgentMessage] = []
        for row in rows:
            try:
                metadata = json.loads(row["metadata"] or "{}")
                if not isinstance(metadata, dict):
                    metadata = {}
            except (TypeError, ValueError, json.JSONDecodeError):
                metadata = {}
            result.append(
                AgentMessage(
                    message_id=str(row["message_id"]),
                    conversation_id=str(row["conversation_id"]),
                    correlation_id=str(row["correlation_id"]),
                    sender=str(row["sender"]),
                    recipient=str(row["recipient"]),
                    kind=str(row["kind"]),
                    content=str(row["content"]),
                    hop_count=int(row["hop_count"]),
                    created_at=str(row["created_at"]),
                    metadata={str(k): str(v) for k, v in metadata.items()},
                )
            )
        return tuple(result)

    def list_rooms(self) -> tuple[str, ...]:
        with self._lock, closing(self._connect()) as conn, conn:
            rows = conn.execute(
                "SELECT DISTINCT conversation_id FROM room_messages ORDER BY conversation_id"
            ).fetchall()
        return tuple(str(r["conversation_id"]) for r in rows)


_STORE: SqliteRoomStore | None = None
_STORE_LOCK = threading.Lock()


def get_room_store() -> SqliteRoomStore:
    """Return a process-wide singleton store."""
    global _STORE
    with _STORE_LOCK:
        if _STORE is None:
            _STORE = SqliteRoomStore()
        return _STORE


def reset_room_store_for_tests(store: SqliteRoomStore | None = None) -> None:
    """Test helper: replace or clear the singleton."""
    global _STORE
    with _STORE_LOCK:
        _STORE = store
