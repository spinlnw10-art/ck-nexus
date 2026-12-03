"""Read-only public-source discovery for MCP/API/SDK/tool candidates.

Search results are OBSERVED leads only. This script never fetches arbitrary
candidate pages, installs packages, invokes tools, or grants trust.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from creator_app.global_knowledge.connectors.searxng import (
    SearxngConfig,
    SearxngDiscoveryAdapter,
    SearxngStatus,
)
from creator_app.global_knowledge.tool_discovery import (
    ReviewState,
    ToolCandidate,
    ToolKind,
    plan_tool_search,
    rank_tool_candidates,
)

ROOT = Path(__file__).resolve().parents[1]


def _kind_for(title: str, snippet: str, query: str) -> ToolKind:
    text = f"{title} {snippet} {query}".casefold()
    if "mcp" in text or "model context protocol" in text:
        return ToolKind.MCP
    if "sdk" in text:
        return ToolKind.SDK
    if "api" in text:
        return ToolKind.API
    if "dataset" in text or "open data" in text:
        return ToolKind.DATA_SOURCE
    if "cli" in text or "command line" in text:
        return ToolKind.CLI
    return ToolKind.UNKNOWN


async def collect_candidates(
    query: str,
    adapter: SearxngDiscoveryAdapter,
    *,
    max_queries: int = 6,
    per_query: int = 10,
) -> dict[str, Any]:
    if not 1 <= per_query <= 30:
        raise ValueError("per_query must be within 1..30")
    queries = plan_tool_search(query, max_queries=max_queries)
    observed_at = datetime.now(UTC).isoformat()
    candidates: list[ToolCandidate] = []
    failures: list[dict[str, str]] = []
    for search_query in queries:
        result = await adapter.search(search_query)
        if result.status is not SearxngStatus.SUCCESS:
            failures.append({"query": search_query, "reason": result.reason or result.status.value})
            continue
        for hit in result.hits[:per_query]:
            try:
                candidates.append(
                    ToolCandidate(
                        name=hit.title or hit.url,
                        url=hit.url,
                        description=hit.snippet[:2000],
                        kind=_kind_for(hit.title, hit.snippet, search_query),
                        source_query=search_query,
                        observed_at=observed_at,
                        review_state=ReviewState.OBSERVED,
                        evidence_urls=(hit.url,),
                        metadata={"engine": hit.engine or "unknown"},
                    )
                )
            except ValueError:
                continue
    ranked = rank_tool_candidates(query, candidates, limit=100)
    rows = [
        {
            "name": item.candidate.name,
            "url": item.candidate.url,
            "description": item.candidate.description,
            "kind": item.candidate.kind.value,
            "source_query": item.candidate.source_query,
            "observed_at": item.candidate.observed_at,
            "review_state": item.candidate.review_state.value,
            "evidence_urls": list(item.candidate.evidence_urls),
            "metadata": item.candidate.metadata,
            "relevance_score": item.score,
            "matched_terms": list(item.matched_terms),
            "disposition": item.disposition,
            "trust_score": None,
            "execution_authorized": False,
            "installation_authorized": False,
        }
        for item in ranked
    ]
    return {
        "schema_version": 1,
        "kind": "CKNEXUS_TOOL_DISCOVERY",
        "query": query,
        "observed_at": observed_at,
        "search_queries": list(queries),
        "candidate_count": len(rows),
        "candidates": rows,
        "provider_failures": failures,
        "truth_state": "OBSERVED_NOT_VERIFIED",
        "execution_authorized": False,
        "installation_authorized": False,
        "production_promotion_allowed": False,
    }


async def _run(args: argparse.Namespace) -> int:
    base_url = args.searxng_url or os.getenv("CKNEXUS_SEARXNG_URL") or os.getenv("SEARXNG_URL")
    if not base_url:
        print(json.dumps({
            "status": "BLOCK_PATH",
            "reason": "searxng_url_not_configured",
            "fallback": (
                "Use scripts/ai_github_harvester.py for public GitHub repository discovery."
            ),
            "network_scan_executed": False,
            "execution_authorized": False,
        }, indent=2))
        return 2
    adapter = SearxngDiscoveryAdapter(
        SearxngConfig(base_url=base_url, timeout_seconds=10, max_results=args.per_query)
    )
    result = await collect_candidates(
        args.query, adapter, max_queries=args.max_queries, per_query=args.per_query
    )
    output = Path(args.output) if args.output else (
        ROOT / "evidence" / "evolution" / "discovery" /
        f"tool-candidates-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.json"
    )
    if not output.is_absolute():
        output = ROOT / output
    output = output.resolve()
    if ROOT not in output.parents:
        raise ValueError("output must remain inside the repository")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": "DISCOVERY_RECORDED",
        "candidate_count": result["candidate_count"],
        "provider_failure_count": len(result["provider_failures"]),
        "output": str(output.relative_to(ROOT)),
        "truth_state": result["truth_state"],
        "execution_authorized": False,
    }, indent=2))
    return 0 if result["candidate_count"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", required=True, help="Capability or problem to research")
    parser.add_argument("--searxng-url")
    parser.add_argument("--max-queries", type=int, default=6)
    parser.add_argument("--per-query", type=int, default=10)
    parser.add_argument("--output")
    args = parser.parse_args()
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
