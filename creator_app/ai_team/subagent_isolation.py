"""Subagent isolation pattern (context engineering).

Two modes:
1. ``run_isolated`` — in-process summary-only. Runs the executor in the
   same process and returns ONLY a compact summary to the caller. This
   keeps the main context clean but does NOT provide true process/memory
   isolation.
2. ``run_isolated_process`` — real process isolation via multiprocessing
   (spawn). The executor runs in a separate process; only the summary
   crosses the process boundary. Use this when true isolation is required.

Token reduction: returning only a summary reduces the amount of data passed
back to the main brain. The actual percentage depends on the task and is
NOT a fixed 90% — measure it per use case.

Usage:
    from creator_app.ai_team.subagent_isolation import run_isolated, run_isolated_process
    result = run_isolated(task="...", executor=lambda: {...}, max_summary_chars=500)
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
    """Run ``executor`` in-process and return a compact summary.

    The executor's full output is never returned to the caller; only the
    summary is. This is summary-only, NOT process isolation.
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
        "isolation": "none (in-process summary-only)",
    }


def _subprocess_entry(query: str, max_summary_chars: int) -> dict[str, Any]:
    """Entry point for the subprocess. Must be module-level and picklable."""
    from creator_app.ai_team.researcher_subagent import _gather

    raw = _gather(query)
    summary = _summarize(raw, max_summary_chars)
    full_text = raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False)
    return {
        "summary": summary,
        "sources": raw.get("sources", []) if isinstance(raw, dict) else [],
        "raw_chars": raw.get("raw_chars", len(full_text)) if isinstance(raw, dict) else len(full_text),
        "full_bytes": len(full_text.encode("utf-8")),
        "truncated": len(full_text) > max_summary_chars,
    }


def run_isolated_process(
    task: str,
    query: str,
    *,
    max_summary_chars: int = 800,
    timeout: int = 120,
) -> dict[str, Any]:
    """Run a research task in a SEPARATE PROCESS for real isolation.

    Only the summary crosses the process boundary. The heavy raw data stays
    in the subprocess and is never returned to the caller.
    """
    import multiprocessing

    task = (task or "").strip()
    if not task:
        return {"ok": False, "error_code": "EMPTY_TASK", "message": "task must not be empty"}

    ctx = multiprocessing.get_context("spawn")
    try:
        with ctx.Pool(1) as pool:
            async_result = pool.apply_async(_subprocess_entry, (query, max_summary_chars))
            result = async_result.get(timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "error_code": "SUBPROCESS_FAILED",
            "message": f"{type(exc).__name__}: {exc}",
            "secret_values_exposed": False,
            "isolation": "process (failed)",
        }

    return {
        "ok": True,
        "task": task,
        "summary": result["summary"],
        "sources": result.get("sources", []),
        "full_bytes": result.get("full_bytes", 0),
        "truncated": result.get("truncated", False),
        "secret_values_exposed": False,
        "isolation": "process (spawn)",
    }
