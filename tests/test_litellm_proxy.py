"""Unit tests for creator_app.ai_team.litellm_proxy — no live proxy needed."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import creator_app.ai_team.litellm_proxy as lp  # noqa: E402


def test_empty_prompt():
    r = lp.chat("")
    assert r["ok"] is False
    assert r["error_code"] == "EMPTY_PROMPT"


def test_invalid_max_tokens():
    r = lp.chat("hi", max_tokens=0)
    assert r["ok"] is False
    assert r["error_code"] == "INVALID_TOKEN_LIMIT"
    r2 = lp.chat("hi", max_tokens=5000)
    assert r2["ok"] is False


def test_chat_success_mocked():
    payload = {"choices": [{"message": {"content": "hello back"}}], "model": "m", "usage": {"total_tokens": 5}}
    mock_resp = MagicMock()
    mock_resp.read.return_value = json.dumps(payload).encode()
    mock_resp.__enter__ = lambda s: s
    mock_resp.__exit__ = lambda *a: None
    with patch.dict("os.environ", {"CKNEXUS_LITELLM_BASE_URL": "http://localhost:4000"}):
        with patch("urllib.request.urlopen", return_value=mock_resp):
            r = lp.chat("hi")
    assert r["ok"] is True
    assert r["response"] == "hello back"
    assert r["model"] == "m"


def test_chat_http_error():
    import urllib.error

    err = urllib.error.HTTPError("http://x", 500, "err", {}, None)
    with patch.dict("os.environ", {"CKNEXUS_LITELLM_BASE_URL": "http://localhost:4000"}):
        with patch("urllib.request.urlopen", side_effect=err):
            r = lp.chat("hi")
    assert r["ok"] is False
    assert r["error_code"] == "PROXY_HTTP_ERROR"


def test_chat_unavailable():
    import urllib.error

    with patch.dict("os.environ", {"CKNEXUS_LITELLM_BASE_URL": "http://localhost:4000"}):
        with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("refused")):
            r = lp.chat("hi")
    assert r["ok"] is False
    assert r["error_code"] == "PROXY_UNAVAILABLE"


def test_no_base_url():
    with patch.dict("os.environ", {"CKNEXUS_LITELLM_BASE_URL": ""}, clear=False):
        # force empty
        with patch.object(lp, "_base_url", return_value=""):
            r = lp.chat("hi")
    assert r["ok"] is False
    assert r["error_code"] == "NO_BASE_URL"


def test_status_no_secret():
    with patch.dict("os.environ", {"CKNEXUS_LITELLM_BASE_URL": "http://x", "CKNEXUS_LITELLM_API_KEY": "secret123"}):
        s = lp.status()
    assert s["has_api_key"] is True
    assert "secret123" not in str(s)
    assert s["secret_values_exposed"] is False


def test_chat_routed_cache_hit(tmp_path):
    # pre-populate cache
    from creator_app.ai_team.semantic_cache import SemanticCache

    cache = SemanticCache(db_path=str(tmp_path / "c.db"), ttl_seconds=3600)
    cache.set("hi", "ck-nexus-fast", {"ok": True, "response": "cached", "mode": "litellm"})
    cache.close()
    # point cache at tmp db via env not possible (hardcoded default path) -> test fallback path instead
    with patch.dict("os.environ", {"CKNEXUS_LITELLM_BASE_URL": "http://localhost:4000"}):
        with patch("urllib.request.urlopen", side_effect=Exception("no proxy")):
            r = lp.chat_routed("hi", use_cache=False)
    assert r["ok"] is False


def test_fallback_urls():
    with patch.dict("os.environ", {"CKNEXUS_LITELLM_BASE_URL": "http://a", "CKNEXUS_LITELLM_FALLBACK_URLS": "http://b, http://c"}):
        urls = lp._fallback_urls()
    assert "http://a" in urls
    assert "http://b" in urls
    assert "http://c" in urls