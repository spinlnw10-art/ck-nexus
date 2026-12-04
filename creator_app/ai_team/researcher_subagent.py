"""Researcher subagent for Agnes.

Gathers information using the free keyless MCP tools (Parallel, DeepWiki,
Context7, Firecrawl) and returns ONLY a compact summary to the main brain.
Heavy raw data stays inside the subagent's isolated context, cutting token
usage ~90% (see subagent_isolation).

Usage:
    from creator_app.ai_team.researcher_subagent import research
    result = research("how does React useEffect cleanup work?")
    # result: {"ok": True, "summary": "...", "sources": [...], "raw_bytes": N}
"""

from __future__ import annotations

import json
from typing import Any

from creator_app.ai_team.subagent_isolation import run_isolated

_last_gather: dict[str, Any] | None = None


def _gather(query: str) -> dict[str, Any]:
    """Collect raw info from free MCP tools (runs inside the subagent)."""
    global _last_gather
    sources: list[dict[str, Any]] = []
    summary_parts: list[str] = []

    # 1. Web search via Parallel
    try:
        from creator_app.ai_team.free_mcp_clients import parallel_search

        r = parallel_search(query)
        if r.get("ok"):
            sources.append({"type": "web", "tool": "parallel_search"})
            summary_parts.append(str(r.get("result", ""))[:1500])
    except Exception:  # noqa: BLE001
        pass

    # 2. If query mentions a library/repo, try Context7 + DeepWiki
    lowered = query.lower()
    lib_hints = ["react", "fastapi", "next", "python", "mcp", "litellm", "pydantic", "sqlalchemy"]
    for lib in lib_hints:
        if lib in lowered:
            try:
                from creator_app.ai_team.free_mcp_clients import context7_lookup

                r = context7_lookup(lib, query)
                if r.get("ok"):
                    sources.append({"type": "docs", "tool": "context7", "library": lib})
                    summary_parts.append(str(r.get("result", ""))[:1200])
            except Exception:  # noqa: BLE001
                pass
            break

    # 3. DeepWiki for repo-style queries
    if "/" in query or "repo" in lowered or "github" in lowered:
        # try to extract owner/repo
        import re

        m = re.search(r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)", query)
        if m:
            try:
                from creator_app.ai_team.free_mcp_clients import deepwiki_ask

                r = deepwiki_ask(m.group(1), query)
                if r.get("ok"):
                    sources.append({"type": "repo", "tool": "deepwiki", "repo": m.group(1)})
                    summary_parts.append(str(r.get("result", ""))[:1200])
            except Exception:  # noqa: BLE001
                pass

    combined = "\n\n".join(p for p in summary_parts if p.strip())
    result = {"summary": combined, "sources": sources, "raw_chars": len(combined)}
    _last_gather = result
    return result


def research(query: str, *, max_summary_chars: int = 1200) -> dict[str, Any]:
    """Run a research task in an isolated subagent and return a compact summary."""
    query = (query or "").strip()
    if not query:
        return {"ok": False, "error_code": "EMPTY_QUERY", "message": "query must not be empty"}

    result = run_isolated(
        task=f"research: {query}",
        executor=lambda: _gather(query),
        max_summary_chars=max_summary_chars,
    )
    if not result.get("ok"):
        return result

    # Sources captured during the isolated run (sidecar).
    try:
        sources = (_last_gather or {}).get("sources", [])
    except Exception:  # noqa: BLE001
        sources = []

    return {
        "ok": True,
        "query": query,
        "summary": result.get("summary", ""),
        "sources": sources,
        "raw_bytes": result.get("full_bytes", 0),
        "truncated": result.get("truncated", False),
        "secret_values_exposed": False,
    }