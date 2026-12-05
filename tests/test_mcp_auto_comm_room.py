from __future__ import annotations

import pytest

import creator_app.agnes.mcp_server as mcp_server
import creator_app.ai_team.room_store as room_store
from creator_app.ai_team.auto_response import AgentMessage


@pytest.fixture(autouse=True)
def isolate_room_store_for_mcp_tests(monkeypatch, tmp_path):
    monkeypatch.setattr(room_store, "DEFAULT_ROOM_DB_PATH", tmp_path / "rooms.sqlite3")
    room_store.reset_room_store_for_tests(None)
    yield
    room_store.reset_room_store_for_tests(None)

def test_auto_comm_room_rejects_empty_content():
    result = mcp_server.cknexus_auto_comm_room(content="   ")
    assert result["ok"] is False
    assert result["error_code"] == "EMPTY_CONTENT"


def test_auto_comm_room_rejects_secret_like_content():
    synthetic_token = "Bearer " + ("a" * 32)
    result = mcp_server.cknexus_auto_comm_room(
        content=f"use {synthetic_token}"
    )
    assert result["ok"] is False
    assert result["error_code"] == "SENSITIVE_CONTENT"


def test_auto_comm_room_rejects_sender_as_participant():
    result = mcp_server.cknexus_auto_comm_room(
        content="hi", participants=["engineer"], sender="engineer"
    )
    assert result["ok"] is False
    assert result["error_code"] == "SELF_SENDER_PARTICIPANT"


def test_auto_comm_room_rejects_too_many_participants():
    result = mcp_server.cknexus_auto_comm_room(
        content="hi", participants=["engineer"] * 21
    )
    assert result["ok"] is False
    assert result["error_code"] == "INVALID_INPUT"


def test_auto_comm_room_rejects_unknown_only_participants():
    result = mcp_server.cknexus_auto_comm_room(
        content="hi", participants=["nope-1", "nope-2"]
    )
    assert result["ok"] is False
    assert result["error_code"] == "NO_AVAILABLE_PARTICIPANTS"


def test_auto_comm_room_broadcasts_to_internal_agents():
    result = mcp_server.cknexus_auto_comm_room(
        content="briefly state your role", participants=["engineer", "guardian"]
    )
    assert result["ok"] is True
    assert result["response_count"] == 2
    assert set(result["participants"]) == {"engineer", "guardian"}
    assert result["skipped"] == []
    for response in result["responses"]:
        assert response["kind"] in {"response", "error"}
        assert isinstance(response["content"], str)
    assert result["production_status"] == "NO-GO"
    assert result["external_mutation_authorized"] is False
    assert result["release_evidence"] is False
    assert result["secret_values_exposed"] is False


def test_auto_comm_room_skips_unknown_participants():
    result = mcp_server.cknexus_auto_comm_room(
        content="hi", participants=["engineer", "unknown-agent"]
    )
    assert result["ok"] is True
    assert "unknown-agent" in result["skipped"]
    assert result["response_count"] == 1


def test_auto_comm_room_status_returns_redacted_history():
    room = mcp_server.cknexus_auto_comm_room(
        content="status check", participants=["engineer"]
    )
    status = mcp_server.cknexus_auto_comm_room_status(room["room_id"])
    assert status["ok"] is True
    assert status["message_count"] >= 2
    assert all("content" in message for message in status["messages"])
    assert status["production_status"] == "NO-GO"


def test_auto_comm_room_idempotency_caches_responses():
    room_id = "room-idempotency-test-clean"
    first = mcp_server.cknexus_auto_comm_room(
        room_id=room_id,
        content="idempotency probe",
        participants=["engineer"],
        idempotency_key="idem-clean-1",
    )
    second = mcp_server.cknexus_auto_comm_room(
        room_id=room_id,
        content="idempotency probe",
        participants=["engineer"],
        idempotency_key="idem-clean-1",
    )
    assert first["response_count"] == second["response_count"] == 1


def test_auto_comm_room_status_rejects_empty_room_id():
    result = mcp_server.cknexus_auto_comm_room_status("   ")
    assert result["ok"] is False
    assert result["error_code"] == "INVALID_INPUT"


def test_auto_comm_room_redacts_secret_like_response_content():
    synthetic_token = "Bearer " + ("a" * 32)
    redacted = mcp_server._auto_comm_redact(f"leak {synthetic_token} now")
    assert "[REDACTED]" in redacted
    assert synthetic_token not in redacted


def test_auto_comm_persist_redacts_before_writing():
    synthetic_token = "Bearer " + ("a" * 32)
    saved: list[AgentMessage] = []

    class _Store:
        def append(self, message: AgentMessage) -> None:
            saved.append(message)

    sink = mcp_server._auto_comm_persist(_Store())
    sink(
        AgentMessage(
            message_id="msg-1",
            conversation_id="room-persist-redaction",
            correlation_id="corr-1",
            sender="engineer",
            recipient="gpt_commander",
            kind="response",
            content=f"leak {synthetic_token} now",
            hop_count=1,
        )
    )
    assert len(saved) == 1
    assert synthetic_token not in saved[0].content
    assert "[REDACTED]" in saved[0].content


def test_auto_comm_room_survives_unavailable_room_store(monkeypatch):
    import creator_app.ai_team.room_store as room_store

    def _broken_store():
        raise OSError("store unavailable")

    monkeypatch.setattr(room_store, "get_room_store", _broken_store)

    room = mcp_server.cknexus_auto_comm_room(
        content="store outage probe", participants=["engineer"]
    )
    assert room["ok"] is True
    assert room["response_count"] == 1

    status = mcp_server.cknexus_auto_comm_room_status(room["room_id"])
    assert status["ok"] is True
    assert status["message_count"] >= 2

    analysis = mcp_server.cknexus_auto_comm_room_analyze(room["room_id"])
    assert analysis["ok"] is True
    assert analysis["response_count"] == 1


def test_auto_comm_room_analyze_detects_conflict_and_consensus():
    room = mcp_server.cknexus_auto_comm_room(
        content="this is a risk and unsafe", participants=["engineer", "guardian"]
    )
    analysis = mcp_server.cknexus_auto_comm_room_analyze(room["room_id"])
    assert analysis["ok"] is True
    assert analysis["conflict_detected"] is True
    assert "risk" in analysis["conflict_signals"]
    assert analysis["consensus"] is False
    assert analysis["production_status"] == "NO-GO"


def test_auto_comm_room_summary_returns_summary_and_no_go():
    room = mcp_server.cknexus_auto_comm_room(
        content="briefly state your role", participants=["engineer", "guardian"]
    )
    summary = mcp_server.cknexus_auto_comm_room_summary(room["room_id"])
    assert summary["ok"] is True
    assert summary["room_id"] == room["room_id"]
    assert isinstance(summary["summary"], str)
    assert room["room_id"] in summary["summary"]
    assert summary["message_count"] >= 2
    assert summary["response_count"] == 2
    assert set(summary["participants"]) >= {"engineer", "guardian"}
    assert summary["conflict_detected"] is False
    assert summary["consensus"] is True
    assert summary["production_status"] == "NO-GO"
    assert summary["external_mutation_authorized"] is False
    assert summary["release_evidence"] is False
    assert summary["secret_values_exposed"] is False


def test_auto_comm_room_summary_rejects_empty_room_id():
    result = mcp_server.cknexus_auto_comm_room_summary("   ")
    assert result["ok"] is False
    assert result["error_code"] == "INVALID_INPUT"


def test_auto_comm_room_summary_empty_room():
    result = mcp_server.cknexus_auto_comm_room_summary("room-does-not-exist-summary")
    assert result["ok"] is True
    assert result["message_count"] == 0
    assert result["response_count"] == 0
    assert result["participants"] == []
    assert result["conflict_detected"] is False
    assert result["conflict_signals"] == []
    assert result["consensus"] is False
    assert result["production_status"] == "NO-GO"


def test_auto_comm_room_summary_detects_conflict_signals():
    room = mcp_server.cknexus_auto_comm_room(
        content="this is a risk and unsafe", participants=["engineer", "guardian"]
    )
    summary = mcp_server.cknexus_auto_comm_room_summary(room["room_id"])
    assert summary["ok"] is True
    assert summary["conflict_detected"] is True
    assert "risk" in summary["conflict_signals"]
    assert summary["consensus"] is False
    assert summary["production_status"] == "NO-GO"

def test_auto_comm_conflict_detection_uses_word_boundaries():
    conflict, signals = mcp_server._auto_comm_detect_conflicts(
        ["The overview is brisk, the failure mode is handled, and the system is riskless."]
    )
    assert conflict is False
    assert signals == []

    conflict, signals = mcp_server._auto_comm_detect_conflicts(
        ["There is a RISK here; the operation is not    safe."]
    )
    assert conflict is True
    assert signals == ["risk", "not safe"]


def test_auto_comm_consensus_requires_two_distinct_successful_responders():
    def message(sender: str, kind: str = "response") -> AgentMessage:
        return AgentMessage(
            message_id=f"msg-{sender}-{kind}",
            conversation_id="room-consensus-minimum",
            correlation_id="corr-consensus-minimum",
            sender=sender,
            recipient="gpt_commander",
            kind=kind,
            content="proposal accepted",
            hop_count=1,
        )

    consensus, participants = mcp_server._auto_comm_consensus(
        [message("engineer"), message("engineer")]
    )
    assert consensus is False
    assert participants == ["engineer"]

    consensus, participants = mcp_server._auto_comm_consensus(
        [message("engineer"), message("guardian", kind="error")]
    )
    assert consensus is False
    assert participants == ["engineer"]

    consensus, participants = mcp_server._auto_comm_consensus(
        [message("engineer"), message("guardian")]
    )
    assert consensus is True
    assert participants == ["engineer", "guardian"]


def test_auto_comm_room_single_responder_is_not_consensus():
    room = mcp_server.cknexus_auto_comm_room(
        content="briefly state your role", participants=["engineer"]
    )
    analysis = mcp_server.cknexus_auto_comm_room_analyze(room["room_id"])
    assert analysis["ok"] is True
    assert analysis["successful_response_count"] == 1
    assert analysis["consensus_participant_count"] == 1
    assert analysis["consensus_participants"] == ["engineer"]
    assert analysis["consensus"] is False


def test_auto_comm_room_idempotency_is_scoped_to_room():
    first = mcp_server.cknexus_auto_comm_room(
        room_id="room-idempotency-scope-a",
        content="room scoped idempotency",
        participants=["engineer"],
        idempotency_key="shared-key",
    )
    second = mcp_server.cknexus_auto_comm_room(
        room_id="room-idempotency-scope-b",
        content="room scoped idempotency",
        participants=["engineer"],
        idempotency_key="shared-key",
    )
    assert first["ok"] is True
    assert second["ok"] is True
    assert second["history_size"] >= 2
    status = mcp_server.cknexus_auto_comm_room_status("room-idempotency-scope-b")
    assert status["ok"] is True
    assert status["message_count"] >= 2


def test_auto_comm_room_default_participants_exclude_sender():
    result = mcp_server.cknexus_auto_comm_room(
        content="default participants exclude sender",
        sender="engineer",
    )
    assert result["ok"] is True
    assert "engineer" not in result["participants"]
    assert "engineer" not in result["skipped"]


def test_auto_comm_room_history_merges_store_and_bus_with_store_preference():
    from types import SimpleNamespace

    stored = AgentMessage(
        message_id="same-id",
        conversation_id="merge-room",
        correlation_id="stored",
        sender="store",
        recipient="gpt",
        kind="response",
        content="redacted stored copy",
        hop_count=1,
    )
    bus_duplicate = AgentMessage(
        message_id="same-id",
        conversation_id="merge-room",
        correlation_id="bus",
        sender="bus",
        recipient="gpt",
        kind="response",
        content="unredacted bus copy",
        hop_count=1,
    )
    bus_only = AgentMessage(
        message_id="bus-only",
        conversation_id="merge-room",
        correlation_id="bus-only",
        sender="engineer",
        recipient="gpt",
        kind="response",
        content="later bus message",
        hop_count=1,
    )
    store = SimpleNamespace(history=lambda room_id, **kwargs: (stored,))
    bus = SimpleNamespace(history=lambda conversation_id: (bus_duplicate, bus_only))
    merged = mcp_server._auto_comm_room_messages("merge-room", store, bus)
    assert [message.message_id for message in merged] == ["same-id", "bus-only"]
    assert merged[0].content == "redacted stored copy"



def test_auto_comm_room_rejects_more_than_twenty_default_participants(monkeypatch):
    from types import SimpleNamespace

    class FakeBus:
        def status(self):
            return {"registered_agents": [f"agent-{index}" for index in range(21)]}

        def history(self, **kwargs):
            return ()

    fake_system = SimpleNamespace(team=SimpleNamespace(message_bus=FakeBus()))
    monkeypatch.setattr(mcp_server, "get_system", lambda: fake_system)
    monkeypatch.setattr(mcp_server, "_auto_comm_external_bus", lambda: None)
    monkeypatch.setattr(mcp_server, "_auto_comm_room_store", lambda: None)
    result = mcp_server.cknexus_auto_comm_room(content="bounded default participant set")
    assert result["ok"] is False
    assert result["error_code"] == "INVALID_INPUT"



def test_auto_comm_room_mcp_tools_are_async_wrappers():
    names = (
        "cknexus_auto_comm_room",
        "cknexus_auto_comm_room_status",
        "cknexus_auto_comm_room_analyze",
        "cknexus_auto_comm_room_summary",
    )
    for name in names:
        assert mcp_server.mcp._tool_manager.get_tool(name).is_async is True


def test_auto_comm_room_idempotency_is_scoped_to_the_room():
    first = mcp_server.cknexus_auto_comm_room(
        room_id="room-idem-scope-a",
        content="reply with your role A",
        participants=["engineer"],
        idempotency_key="shared-idem-key",
    )
    second = mcp_server.cknexus_auto_comm_room(
        room_id="room-idem-scope-b",
        content="reply with your role B",
        participants=["engineer"],
        idempotency_key="shared-idem-key",
    )
    assert first["ok"] is True and second["ok"] is True
    assert first["response_count"] == second["response_count"] == 1
    assert first["responses"][0]["content"] != second["responses"][0]["content"]


def test_auto_comm_room_rejects_default_expansion_over_participant_limit():
    bus = mcp_server.get_system().team.message_bus
    registered = []
    try:
        for index in range(21):
            agent = f"expansion-agent-{index}"
            bus.register(agent, lambda message: "ok")
            registered.append(agent)
        result = mcp_server.cknexus_auto_comm_room(content="hi")
    finally:
        for agent in registered:
            bus.unregister(agent)
    assert result["ok"] is False
    assert result["error_code"] == "INVALID_INPUT"
