from __future__ import annotations

from creator_app.global_knowledge.connectors.searxng import (
    SearchHit,
    SearxngSearchResult,
    SearxngStatus,
)
from scripts.ai_tool_discovery import collect_candidates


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
