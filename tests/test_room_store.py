from __future__ import annotations

import stat
import tempfile
from pathlib import Path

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
        monkeypatch.setattr(room_store, "DEFAULT_ROOM_DB_PATH", Path(tmp) / "rooms.sqlite3")
        store = SqliteRoomStore()
        room_id = "room-persist"
        store.append(_make_message(room_id, "first"))
        store.append(_make_message(room_id, "second"))

        fresh = SqliteRoomStore()
        history = fresh.history(room_id)
        assert len(history) == 2
        assert [m.content for m in history] == ["first", "second"]
        assert history[0].sender == "gpt_commander"
        assert history[0].recipient == "engineer"


def test_sqlite_room_store_lists_rooms(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        monkeypatch.setattr(room_store, "DEFAULT_ROOM_DB_PATH", Path(tmp) / "rooms.sqlite3")
        store = SqliteRoomStore()
        store.append(_make_message("room-a"))
        store.append(_make_message("room-b"))
        assert set(store.list_rooms()) == {"room-a", "room-b"}


def test_sqlite_room_store_empty_room_returns_empty(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        monkeypatch.setattr(room_store, "DEFAULT_ROOM_DB_PATH", Path(tmp) / "rooms.sqlite3")
        store = SqliteRoomStore()
        assert store.history("no-such-room") == ()


def test_sqlite_room_store_path_is_not_caller_configurable(tmp_path):
    with pytest.raises(TypeError):
        SqliteRoomStore(tmp_path / "outside.sqlite3")


def test_sqlite_room_store_uses_private_fixed_path(monkeypatch, tmp_path):
    monkeypatch.setattr(room_store, "DEFAULT_ROOM_DB_PATH", tmp_path / "rooms.sqlite3")
    store = SqliteRoomStore()
    store.append(_make_message("room-fixed-path"))
    assert set(store.list_rooms()) == {"room-fixed-path"}
    assert stat.S_IMODE((tmp_path / "rooms.sqlite3").stat().st_mode) == 0o600
    assert stat.S_IMODE(tmp_path.stat().st_mode) == 0o700


def test_reset_room_store_for_tests_replaces_singleton(monkeypatch):
    with tempfile.TemporaryDirectory() as tmp:
        monkeypatch.setattr(room_store, "DEFAULT_ROOM_DB_PATH", Path(tmp) / "rooms.sqlite3")
        store = SqliteRoomStore()
        reset_room_store_for_tests(store)
        # singleton replaced; calling get_room_store returns same instance
        from creator_app.ai_team.room_store import get_room_store

        assert get_room_store() is store
        reset_room_store_for_tests(None)


def test_room_store_ignores_environment_path_override(monkeypatch, tmp_path):
    safe_path = tmp_path / "safe.sqlite3"
    monkeypatch.setattr(room_store, "DEFAULT_ROOM_DB_PATH", safe_path)
    monkeypatch.setenv("CKNEXUS_ROOM_DB", str(tmp_path / "unsafe.sqlite3"))
    store = SqliteRoomStore()
    assert store._path == safe_path
    assert safe_path.exists()
    assert not (tmp_path / "unsafe.sqlite3").exists()

✅ Process 95946 has finished execution

[executed on device: somchok-usa4.serverserv.com (23f9002f-71eb-4feb-b8df-5eebf5d62975)]