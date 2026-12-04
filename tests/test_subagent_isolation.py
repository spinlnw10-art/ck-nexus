"""Unit tests for creator_app.ai_team.subagent_isolation — no network needed."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from creator_app.ai_team.subagent_isolation import run_isolated  # noqa: E402


def test_empty_task():
    r = run_isolated("", lambda: "x")
    assert r["ok"] is False
    assert r["error_code"] == "EMPTY_TASK"


def test_invalid_executor():
    r = run_isolated("t", "not callable")
    assert r["ok"] is False
    assert r["error_code"] == "INVALID_EXECUTOR"


def test_executor_failure():
    def boom():
        raise ValueError("boom")

    r = run_isolated("t", boom)
    assert r["ok"] is False
    assert r["error_code"] == "EXECUTOR_FAILED"
    assert "ValueError" in r["message"]


def test_truncation():
    r = run_isolated("t", lambda: "a" * 2000, max_summary_chars=100)
    assert r["ok"] is True
    assert r["truncated"] is True
    assert r["full_bytes"] == 2000
    assert len(r["summary"]) <= 100


def test_no_truncation():
    r = run_isolated("t", lambda: "short", max_summary_chars=100)
    assert r["ok"] is True
    assert r["truncated"] is False
    assert r["summary"] == "short"


def test_summary_key_preference():
    r = run_isolated("t", lambda: {"summary": "the summary", "noise": "x" * 5000}, max_summary_chars=100)
    assert r["ok"] is True
    assert r["summary"] == "the summary"


def test_dict_without_summary():
    r = run_isolated("t", lambda: {"a": 1, "b": 2}, max_summary_chars=1000)
    assert r["ok"] is True
    # json serialized
    assert "a" in r["summary"]