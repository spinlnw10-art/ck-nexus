from __future__ import annotations

import os
import tempfile

import pytest

from creator_app.ai_team.auto_response import AgentMessage
from creator_app.ai_team.room_store import SqliteRoomStore, reset_room_store_for_tests


def _make_message(room_id: str, content: str = "hello") -> AgentMessage:
    return AgentMessage(
        message_id="msg-1",
        conversation_id=room_id,
        correlation_id="corr-1",
        sender="gpt_commander",
        recipient="engineer",
        kind="response",
        content=content,
        hop_count=1,
    )


def test_sqlite_room_store_persists_and_reads_history():
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "rooms.sqlite3")
        store = SqliteRoomStore(db)
        room_id = "room-persist"
        store.append(_make_message(room_id, "first"))
        store.append(_make_message(room_id, "second"))

        fresh = SqliteRoomStore(db)
        history = fresh.history(room_id)
        assert len(history) == 2
        assert [m.content for m in history] == ["first", "second"]
        assert history[0].sender == "gpt_commander"
        assert history[0].recipient == "engineer"


def test_sqlite_room_store_lists_rooms():
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "rooms.sqlite3")
        store = SqliteRoomStore(db)
        store.append(_make_message("room-a"))
        store.append(_make_message("room-b"))
        assert set(store.list_rooms()) == {"room-a", "room-b"}


def test_sqlite_room_store_empty_room_returns_empty():
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "rooms.sqlite3")
        store = SqliteRoomStore(db)
        assert store.history("no-such-room") == ()


def test_sqlite_room_store_rejects_path_outside_configured_root(monkeypatch, tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    monkeypatch.setenv("CKNEXUS_ROOM_DB_ROOT", str(root))
    with pytest.raises(ValueError, match="Database path must be within"):
        SqliteRoomStore(tmp_path / "other" / "rooms.sqlite3")


def test_sqlite_room_store_accepts_path_inside_configured_root(monkeypatch, tmp_path):
    root = tmp_path / "root"
    monkeypatch.setenv("CKNEXUS_ROOM_DB_ROOT", str(root))
    store = SqliteRoomStore(root / "rooms.sqlite3")
    store.append(_make_message("room-root"))
    assert set(store.list_rooms()) == {"room-root"}


def test_reset_room_store_for_tests_replaces_singleton():
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "rooms.sqlite3")
        store = SqliteRoomStore(db)
        reset_room_store_for_tests(store)
        # singleton replaced; calling get_room_store returns same instance
        from creator_app.ai_team.room_store import get_room_store

        assert get_room_store() is store
        reset_room_store_for_tests(None)