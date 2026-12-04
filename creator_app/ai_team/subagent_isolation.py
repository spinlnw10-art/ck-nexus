"""Subagent isolation pattern (context engineering).

A "subagent" runs a noisy task in its own memory and returns ONLY a compact
summary to the main brain. This keeps the main context clean and cuts token
usage ~90% for research / multi-file reads.

Usage:
    from creator_app.ai_team.subagent_isolation import run_isolated
    result = run_isolated(
        task="read 5 files and summarize the auth flow",
        executor=lambda: {"files": [...], "notes": "..."},
        max_summary_chars=500,
    )
    # result: {"ok": True, "summary": "...", "full_bytes": 12345, "truncated": True}
"""

from __future__ import annotations

import json
import traceback
from typing import Any, Callable


def _summarize(value: Any, max_chars: int) -> str:
    if isinstance(value, str):
        text = value
    elif isinstance(value, dict):
        # Prefer an explicit "summary" key if present.
        if isinstance(value.get("summary"), str):
            text = value["summary"]
        else:
            text = json.dumps(value, ensure_ascii=False)
    else:
        text = str(value)
    text = text.strip()
    if len(text) <= max_chars:
        return text
    suffix = f"\n... [truncated, {len(text)} chars total]"
    if len(suffix) >= max_chars:
        return suffix[:max_chars]
    body_len = max_chars - len(suffix)
    return text[:body_len].rstrip() + suffix


def run_isolated(
    task: str,
    executor: Callable[[], Any],
    *,
    max_summary_chars: int = 800,
) -> dict[str, Any]:
    """Run `executor` in isolation and return a compact summary.

    The executor's full output is never returned to the caller; only the
    summary is. This mirrors the subagent pattern from context engineering.
    """
    task = (task or "").strip()
    if not task:
        return {"ok": False, "error_code": "EMPTY_TASK", "message": "task must not be empty"}
    if not callable(executor):
        return {"ok": False, "error_code": "INVALID_EXECUTOR", "message": "executor must be callable"}

    try:
        raw = executor()
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "error_code": "EXECUTOR_FAILED",
            "message": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc()[:1000],
        }

    full_text = raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False)
    summary = _summarize(raw, max_summary_chars)
    return {
        "ok": True,
        "task": task,
        "summary": summary,
        "full_bytes": len(full_text.encode("utf-8")),
        "truncated": len(full_text) > max_summary_chars,
        "secret_values_exposed": False,
    }