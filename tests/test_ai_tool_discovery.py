from __future__ import annotations

from creator_app.global_knowledge.connectors.searxng import (
    SearchHit,
    SearxngSearchResult,
    SearxngStatus,
)
from scripts.ai_tool_discovery import _kind_for, collect_candidates


class FakeSearxng:
    async def search(self, query: str):
        return SearxngSearchResult(
            status=SearxngStatus.SUCCESS,
            hits=(
                SearchHit(
                    url="https://github.com/agentic-community/mcp-gateway-registry",
                    title="MCP Gateway Registry",
                    snippet="Open source MCP server registry and gateway",
                    engine="github",
                ),
                SearchHit(
                    url="https://github.com/agentic-community/mcp-gateway-registry/",
                    title="MCP Gateway Registry mirror",
                    snippet="Duplicate canonical URL",
                    engine="github",
                ),
                SearchHit(
                    url="file:///etc/passwd",
                    title="Invalid local file",
                    snippet="must be rejected",
                ),
            ),
        )


def test_tool_discovery_keeps_results_observed_and_non_executable():
    result = __import__("asyncio").run(
        collect_candidates("MCP gateway registry", FakeSearxng(), max_queries=2)
    )
    assert result["candidate_count"] == 1
    item = result["candidates"][0]
    assert item["kind"] == "mcp"
    assert item["review_state"] == "observed"
    assert item["execution_authorized"] is False
    assert item["installation_authorized"] is False
    assert item["trust_score"] is None
    assert result["truth_state"] == "OBSERVED_NOT_VERIFIED"


def test_tool_discovery_records_provider_failure_without_promoting():
    class FailedSearxng:
        async def search(self, query: str):
            return SearxngSearchResult(
                status=SearxngStatus.PROVIDER_ERROR, hits=(), reason="provider_error:Timeout"
            )

    import asyncio

    result = asyncio.run(collect_candidates("MCP gateway", FailedSearxng(), max_queries=2))
    assert result["candidate_count"] == 0
    assert len(result["provider_failures"]) == 2
    assert result["execution_authorized"] is False



def test_abbreviated_tool_kinds_require_complete_tokens():
    from creator_app.global_knowledge.tool_discovery import ToolKind

    assert _kind_for("HTTP client library", "general purpose") is ToolKind.UNKNOWN
    assert _kind_for("MCP registry", "server catalog") is ToolKind.MCP
    assert _kind_for("SDK examples", "integration kit") is ToolKind.SDK
    assert _kind_for("Command line tools", "CLI utility") is ToolKind.CLI



def test_empty_discovery_is_a_nonblocking_observation(monkeypatch, capsys):
    import argparse
    import asyncio

    from scripts import ai_tool_discovery

    class EmptySearxng:
        async def search(self, query: str):
            return SearxngSearchResult(
                status=SearxngStatus.PROVIDER_ERROR, hits=(), reason="provider unavailable"
            )

    monkeypatch.setenv("CKNEXUS_SEARXNG_URL", "http://127.0.0.1:8888")
    monkeypatch.setattr(ai_tool_discovery, "SearxngDiscoveryAdapter", lambda config: EmptySearxng())
    args = argparse.Namespace(searxng_url=None, query="test query", max_queries=1, per_query=5)
    assert asyncio.run(ai_tool_discovery._run(args)) == 0
    assert '"candidate_count": 0' in capsys.readouterr().out
