"""Unit tests for creator_app.ai_team.free_mcp_clients — no live network needed."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import creator_app.ai_team.free_mcp_clients as fm  # noqa: E402


def test_invalid_inputs():
    assert fm.deepwiki_ask("", "q")["ok"] is False
    assert fm.deepwiki_ask("r", "")["ok"] is False
    assert fm.parallel_search("")["ok"] is False
    assert fm.firecrawl_scrape("")["ok"] is False
    assert fm.context7_lookup("", "q")["ok"] is False
    assert fm.context7_lookup("lib", "")["ok"] is False


def test_gateway_call_none_when_unset():
    os.environ.pop("CKNEXUS_MCP_GATEWAY_URLS", None)
    assert fm.gateway_call("parallel_search", {"query": "x"}) is None


def test_gateway_call_unavailable():
    with patch.dict(os.environ, {"CKNEXUS_MCP_GATEWAY_URLS": "http://127.0.0.1:1"}):
        r = fm.gateway_call("parallel_search", {"query": "x"})
    assert r is not None
    assert r["ok"] is False
    assert r["error_code"] == "GATEWAY_UNAVAILABLE"


def test_mcp_call_tool_http_error():
    import urllib.error

    err = urllib.error.HTTPError("http://x", 404, "nf", {}, None)
    with patch("urllib.request.urlopen", side_effect=err):
        r = fm.mcp_call_tool("http://example.com/mcp", "some_tool", {"a": 1})
    # init call also fails -> MCP_INIT_FAILED (status>=400)
    assert r["ok"] is False


def test_mcp_initialize_failure_returns_error():
    import urllib.error

    err = urllib.error.HTTPError("http://x", 500, "err", {}, None)
    with patch("urllib.request.urlopen", side_effect=err):
        sid, err_msg = fm.mcp_initialize("http://example.com/mcp")
    assert err_msg is not None


def test_constants_defined():
    assert fm.DEEPWIKI_URL
    assert fm.PARALLEL_URL
    assert fm.FIRECRAWL_URL
    assert fm.CONTEXT7_URL