from __future__ import annotations

import pytest

from creator_app.ai_team import live_room
from creator_app.ai_team.live_room import (
    LiveFeed,
    LiveWindow,
    assign,
    auto_reply,
    live_feed_path,
    reset_live_window_for_tests,
)


@pytest.fixture()
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("CKNEXUS_ROOM_DB_ROOT", str(tmp_path))
    monkeypatch.setenv("CKNEXUS_LIVE_FEED", str(tmp_path / "live.jsonl"))
    monkeypatch.setenv("CKNEXUS_ROOM_DB", str(tmp_path / "rooms.sqlite3"))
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


def test_live_feed_path_must_stay_inside_root(isolated):
    assert live_feed_path().parent == isolated
    with pytest.raises(ValueError, match="must be within"):
        LiveFeed(isolated.parent / "outside.jsonl")


def test_live_window_survives_unavailable_room_store(isolated, monkeypatch):
    monkeypatch.setattr(live_room, "_room_store", lambda: None)
    window = LiveWindow(LiveFeed())
    result = window.post(agent="buffy", task="review the diff")

    assert result["ok"] is True
    assert result["reply_event"] is not None
    assert [event.agent for event in window.feed.events()] == ["buffy", "gpt"]
