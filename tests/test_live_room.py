from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

import creator_app.ai_team.room_store as room_store
from creator_app.ai_team import live_room
from creator_app.ai_team.live_room import (
    LiveFeed,
    LiveWindow,
    assign,
    auto_reply,
    live_feed_path,
    reset_live_window_for_tests,
)


@pytest.fixture(autouse=True)
def isolate_room_store_for_live_tests(monkeypatch, tmp_path):
    monkeypatch.setattr(room_store, "DEFAULT_ROOM_DB_PATH", tmp_path / "rooms.sqlite3")
    room_store.reset_room_store_for_tests(None)
    yield
    room_store.reset_room_store_for_tests(None)


@pytest.fixture()
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(live_room, "LIVE_FEED_DEFAULT", tmp_path / "live.jsonl")
    monkeypatch.delenv("CKNEXUS_LIVE_LANE_OWNERS", raising=False)
    reset_live_window_for_tests(None)
    yield tmp_path
    reset_live_window_for_tests(None)


def test_live_feed_is_shared_between_instances(isolated):
    first = LiveFeed()
    first.post(agent="buffy", task="fix ruff E501", status="working")

    second = LiveFeed()
    events = second.events()
    assert [event.task for event in events] == ["fix ruff E501"]
    assert events[0].agent == "buffy"


def test_live_feed_file_is_owner_only(isolated):
    if os.name == "nt":
        pytest.skip("POSIX permissions only")
    feed = LiveFeed()
    feed.post(agent="buffy", task="fix ruff E501")

    mode = stat.S_IMODE(os.stat(isolated / "live.jsonl").st_mode)
    assert mode == 0o600
    assert stat.S_IMODE(os.stat(isolated).st_mode) == 0o700


def test_live_feed_is_visible_from_another_process(isolated):
    LiveFeed().post(agent="buffy", task="fix ruff E501")

    script = (
        "import json, sys\n"
        "from pathlib import Path\n"
        "from creator_app.ai_team import live_room\n"
        f"live_room.LIVE_FEED_DEFAULT = Path({str(isolated)!r}) / 'live.jsonl'\n"
        "from creator_app.ai_team.live_room import LiveFeed\n"
        "events = LiveFeed().events()\n"
        "print(json.dumps([[e.agent, e.task, e.seq] for e in events]))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parent.parent,
        env={**os.environ},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == [["buffy", "fix ruff E501", 1]]


def test_live_feed_redacts_secrets_before_writing(isolated):
    secret = "sk-" + "a" * 24
    feed = LiveFeed()
    feed.post(agent="buffy", task="rotate key", detail=f"token={secret}")

    raw = (isolated / "live.jsonl").read_text(encoding="utf-8")
    assert secret not in raw
    assert "[REDACTED]" in raw


def test_live_window_auto_replies_from_peer(isolated):
    window = LiveWindow(LiveFeed())
    result = window.post(agent="buffy", task="push the branch")

    assert result["ok"] is True
    assert result["assignment"]["lane"] == "ship"
    reply = result["reply_event"]
    assert reply is not None
    assert reply["agent"] == "gpt"
    assert "lane=ship" in reply["task"]


def test_assign_picks_deterministic_lanes(isolated):
    assert assign("review the diff").lane == "review"
    assert assign("run pytest and ruff").lane == "verify"
    assert assign("nothing matches here").lane == "coordinate"
    # The peer never owns its own reply.
    assert assign("push the branch", poster="buffy").owner == "gpt"
    assert assign("review the diff", poster="gpt").owner == "buffy"


def test_auto_reply_text_contains_lane_and_owner(isolated):
    text = auto_reply(poster="gpt", task="run pytest")
    assert "lane=verify" in text
    assert "owner=buffy" in text


def test_render_is_bounded_and_shows_both_agents(isolated):
    window = LiveWindow(LiveFeed())
    window.post(agent="buffy", task="fix ruff E501")
    window.post(agent="gpt", task="review the diff")

    text = window.render(width=60, events=4)
    assert "buffy" in text and "gpt" in text
    assert all(len(line) <= 60 for line in text.splitlines())


def test_events_since_seq_filters(isolated):
    feed = LiveFeed()
    first = feed.post(agent="buffy", task="one")
    feed.post(agent="gpt", task="two")

    assert [event.task for event in feed.events()] == ["one", "two"]
    assert [event.task for event in feed.events(since_seq=first.seq)] == ["two"]


def test_live_feed_path_is_not_caller_configurable(isolated):
    assert live_feed_path() == isolated / "live.jsonl"
    with pytest.raises(TypeError):
        LiveFeed(isolated.parent / "outside.jsonl")


def test_live_window_survives_unavailable_room_store(isolated, monkeypatch):
    monkeypatch.setattr(live_room, "_room_store", lambda: None)
    window = LiveWindow(LiveFeed())
    result = window.post(agent="buffy", task="review the diff")

    assert result["ok"] is True
    assert result["reply_event"] is not None
    assert [event.agent for event in window.feed.events()] == ["buffy", "gpt"]



def test_live_feed_ignores_environment_path_override(isolated, monkeypatch):
    monkeypatch.setenv("CKNEXUS_LIVE_FEED", str(isolated.parent / "unsafe.jsonl"))
    assert live_feed_path() == isolated / "live.jsonl"

✅ Process 95882 has finished execution

[executed on device: somchok-usa4.serverserv.com (23f9002f-71eb-4feb-b8df-5eebf5d62975)]