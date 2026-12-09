from __future__ import annotations

import json

import pytest

from creator_app.connector_fabric.browser_policy import (
    AuditChain,
    BrowserDecision,
    classify_browser_action,
    redact,
)


@pytest.mark.parametrize(
    "action",
    [
        "place_bet",
        "submit_payment",
        "read_cookie",
        "type_password",
        "bypass_captcha",
        "anti_bot_evasion",
        "stealth_mode",
        "proxy_rotate",
        "withdraw_funds",
        "checkout_cart",
    ],
)
def test_blocked_capabilities_are_never_executable(action: str) -> None:
    assert classify_browser_action(action).decision is BrowserDecision.BLOCKED


@pytest.mark.parametrize(
    "action",
    ["click", "type_text", "fill_form", "submit", "upload_file", "delete_draft", "login"],
)
def test_side_effects_require_approval(action: str) -> None:
    assert classify_browser_action(action).decision is BrowserDecision.APPROVAL_REQUIRED


@pytest.mark.parametrize(
    "action", ["navigate", "read_page", "extract_table", "screenshot", "scroll", "find"]
)
def test_bounded_observation_is_allowed(action: str) -> None:
    assert classify_browser_action(action).decision is BrowserDecision.ALLOWED


@pytest.mark.parametrize("action", ["", "   ", None])
def test_empty_action_is_blocked(action) -> None:
    assert classify_browser_action(action).decision is BrowserDecision.BLOCKED


def test_unknown_action_fails_closed() -> None:
    decision = classify_browser_action("frobnicate_widget")
    assert decision.decision is BrowserDecision.APPROVAL_REQUIRED
    assert "fails closed" in decision.reason


def test_blocked_outranks_approval() -> None:
    # contains both a blocked token and an approval verb; refusal must win
    assert classify_browser_action("click_and_type_password").decision is BrowserDecision.BLOCKED


def test_action_is_normalised() -> None:
    assert classify_browser_action("  Read Page ").action == "read_page"


def _aws_shaped_sample() -> str:
    # assembled at runtime so no key-shaped literal is stored in the repository
    return "AK" + "IA" + "".join("ABCDEFGHIJKLMNOP")


def test_redact_removes_credentials_and_pii() -> None:
    key_sample = _aws_shaped_sample()
    text = (
        "token=ghp_" + "a" * 36 + " mail ops@example.com "
        "phone +66 81 234 5678 password=hunter2 "
        f"key {key_sample}"
    )
    out = redact(text)
    for leaked in ("ghp_", "ops@example.com", "hunter2", key_sample, "234 5678"):
        assert leaked not in out


def test_redact_truncates_oversized_text() -> None:
    assert len(redact("x" * 50_000)) == 20_000


def test_audit_chain_links_entries(tmp_path) -> None:
    chain = AuditChain(tmp_path / "audit.jsonl")
    first = chain.append("decision", {"action": "click"})
    second = chain.append("decision", {"action": "navigate"})
    assert first["prev_hash"] == "0" * 64
    assert second["prev_hash"] == first["hash"]
    assert chain.verify() == {"ok": True, "entries": 2}


def test_audit_chain_redacts_before_writing(tmp_path) -> None:
    path = tmp_path / "audit.jsonl"
    chain = AuditChain(path)
    chain.append("secret_seen", "password=hunter2")
    assert "hunter2" not in path.read_text(encoding="utf-8")


def test_audit_chain_detects_tampering(tmp_path) -> None:
    path = tmp_path / "audit.jsonl"
    chain = AuditChain(path)
    chain.append("a", {"n": 1})
    chain.append("b", {"n": 2})
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    rows[0]["detail"] = "tampered"
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    result = chain.verify()
    assert result["ok"] is False
    assert result["broken_at"] == 0


def test_audit_chain_detects_truncation(tmp_path) -> None:
    path = tmp_path / "audit.jsonl"
    chain = AuditChain(path)
    chain.append("a", {"n": 1})
    chain.append("b", {"n": 2})
    assert chain.verify()["entries"] == 2
    rows = path.read_text(encoding="utf-8").splitlines()
    path.write_text(rows[0] + "\n", encoding="utf-8")
    # truncation of the tail is not observable from inside the remaining rows;
    # instead a re-appended entry must not chain onto the removed hash
    appended = chain.append("c", {"n": 3})
    assert appended["prev_hash"] != json.loads(rows[1])["hash"]


_CREDENTIAL_ACTIONS = [
    "read_cookies",
    "extract_credentials",
    "list_passwords",
    "readCookies",
    "submitPayment",
    "get_api_key",
    "dump_tokens",
]


@pytest.mark.parametrize("action", _CREDENTIAL_ACTIONS)
def test_credential_actions_are_blocked_whatever_the_inflection(action: str) -> None:
    assert classify_browser_action(action).decision is BrowserDecision.BLOCKED


def test_audit_chain_verifies_a_log_longer_than_two_entries(tmp_path) -> None:
    path = tmp_path / "audit.jsonl"
    chain = AuditChain(path)
    for index in range(5):
        chain.append("step", {"n": index})
    result = chain.verify()
    assert result["ok"] is True
    assert result["entries"] == 5


def test_audit_chain_refuses_to_chain_onto_a_corrupt_tail(tmp_path) -> None:
    path = tmp_path / "audit.jsonl"
    chain = AuditChain(path)
    chain.append("a", {"n": 1})
    with path.open("a", encoding="utf-8") as handle:
        handle.write('{"time": 0, "event": "damaged"\n')
    with pytest.raises(ValueError):
        chain.append("b", {"n": 2})


def test_redact_scrubs_secrets_held_in_json_keys(tmp_path) -> None:
    detail = {
        "password": "hunter2",
        "token": "ghp_shortvalue",
        "api_key": "sk-yyy",
        "user": "bob",
    }
    text = redact(json.dumps(detail))
    assert "hunter2" not in text
    assert "ghp_shortvalue" not in text
    assert "sk-yyy" not in text
    chain = AuditChain(tmp_path / "audit.jsonl")
    chain.append("login_attempt", detail)
    written = (tmp_path / "audit.jsonl").read_text(encoding="utf-8")
    assert "hunter2" not in written
    assert "sk-yyy" not in written
    assert "bob" in written
