"""Durable storage for auto-communication room messages.

This module is intentionally additive: it persists ``AgentMessage`` records to a
fixed local SQLite database without changing the
in-memory bus behaviour. Production deployments can swap the backend for D1 by
implementing the same small interface.
"""

from __future__ import annotations

import json
import os
import pwd
import sqlite3
import stat
import threading
from contextlib import closing
from pathlib import Path
from typing import Protocol

from creator_app.ai_team.auto_response import AgentMessage

DEFAULT_ROOM_DB_PATH = (
    Path(pwd.getpwuid(os.getuid()).pw_dir)
    / ".local" / "share" / "ck-nexus" / "rooms.sqlite3"
)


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

    def __init__(self) -> None:
        self._path = DEFAULT_ROOM_DB_PATH
        self._lock = threading.Lock()
        self._init_schema()

    def _prepare_private_path(self) -> None:
        parent = self._path.parent
        parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        parent_info = parent.lstat()
        if (
            stat.S_ISLNK(parent_info.st_mode)
            or not stat.S_ISDIR(parent_info.st_mode)
            or parent_info.st_uid != os.getuid()
        ):
            raise PermissionError("Room database directory is not privately owned")
        os.chmod(parent, 0o700)
        if self._path.is_symlink():
            raise PermissionError("Room database path must not be a symbolic link")
        if self._path.exists():
            file_info = self._path.lstat()
            if not stat.S_ISREG(file_info.st_mode) or file_info.st_uid != os.getuid():
                raise PermissionError("Room database file is not privately owned")
            os.chmod(self._path, 0o600)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        self._prepare_private_path()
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
        os.chmod(self._path, 0o600)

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

✅ Process 95787 has finished execution

[executed on device: somchok-usa4.serverserv.com (23f9002f-71eb-4feb-b8df-5eebf5d62975)]