from __future__ import annotations

import tempfile

import pytest

import creator_app.ai_team.room_store as room_store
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


def test_sqlite_room_store_persists_and_reads_history(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        monkeypatch.setattr(room_store, "DEFAULT_ROOM_DB_ROOT", tmp)
        store = SqliteRoomStore("rooms.sqlite3")
        room_id = "room-persist"
        store.append(_make_message(room_id, "first"))
        store.append(_make_message(room_id, "second"))

        fresh = SqliteRoomStore("rooms.sqlite3")
        history = fresh.history(room_id)
        assert len(history) == 2
        assert [m.content for m in history] == ["first", "second"]
        assert history[0].sender == "gpt_commander"
        assert history[0].recipient == "engineer"


def test_sqlite_room_store_lists_rooms(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        monkeypatch.setattr(room_store, "DEFAULT_ROOM_DB_ROOT", tmp)
        store = SqliteRoomStore("rooms.sqlite3")
        store.append(_make_message("room-a"))
        store.append(_make_message("room-b"))
        assert set(store.list_rooms()) == {"room-a", "room-b"}


def test_sqlite_room_store_empty_room_returns_empty(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        monkeypatch.setattr(room_store, "DEFAULT_ROOM_DB_ROOT", tmp)
        store = SqliteRoomStore("rooms.sqlite3")
        assert store.history("no-such-room") == ()


def test_sqlite_room_store_rejects_path_traversal(tmp_path):
    old_root = room_store.DEFAULT_ROOM_DB_ROOT
    room_store.DEFAULT_ROOM_DB_ROOT = str(tmp_path)
    try:
        with pytest.raises(ValueError, match="simple .sqlite3 filename"):
            SqliteRoomStore("../outside/rooms.sqlite3")
    finally:
        room_store.DEFAULT_ROOM_DB_ROOT = old_root


def test_sqlite_room_store_accepts_filename_under_trusted_root(monkeypatch, tmp_path):
    monkeypatch.setattr(room_store, "DEFAULT_ROOM_DB_ROOT", str(tmp_path))
    store = SqliteRoomStore("rooms.sqlite3")
    store.append(_make_message("room-root"))
    assert set(store.list_rooms()) == {"room-root"}


def test_reset_room_store_for_tests_replaces_singleton(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        monkeypatch.setattr(room_store, "DEFAULT_ROOM_DB_ROOT", tmp)
        store = SqliteRoomStore("rooms.sqlite3")
        reset_room_store_for_tests(store)
        # singleton replaced; calling get_room_store returns same instance
        from creator_app.ai_team.room_store import get_room_store

        assert get_room_store() is store
        reset_room_store_for_tests(None)