"""Stdlib-only client for free hosted MCP servers.

Targets (no API key required):
- DeepWiki   https://mcp.deepwiki.com/mcp
- Parallel   https://mcp.parallel.ai/mcp
- Firecrawl  https://mcp.firecrawl.dev/v2/mcp

Implements just enough of the MCP Streamable HTTP transport (JSON-RPC 2.0) to
initialize a session and call a tool. No provider keys are held here.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

_DEFAULT_TIMEOUT = 25.0


def _timeout() -> float:
    raw = os.getenv("CKNEXUS_FREE_MCP_TIMEOUT_SECONDS", "").strip()
    try:
        value = float(raw) if raw else _DEFAULT_TIMEOUT
    except ValueError:
        return _DEFAULT_TIMEOUT
    return value if value > 0 else _DEFAULT_TIMEOUT


def _parse_body(raw: bytes, content_type: str) -> Any:
    text = raw.decode("utf-8", errors="replace").strip()
    if not text:
        return None
    # SSE stream: collect the last "data:" JSON payload.
    if "text/event-stream" in (content_type or "") or text.startswith("event:") or "\ndata:" in text:
        last_data: str | None = None
        for line in text.splitlines():
            if line.startswith("data:"):
                last_data = line[len("data:"):].strip()
        if last_data is not None:
            try:
                return json.loads(last_data)
            except json.JSONDecodeError:
                return {"raw": last_data}
        return {"raw": text}
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"raw": text}


def _post(url: str, payload: dict[str, Any], session_id: str | None = None) -> tuple[str | None, Any, int]:
    data = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    req = urllib.request.Request(url, data=data, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=_timeout()) as resp:
            sid = resp.headers.get("Mcp-Session-Id") or session_id
            body = _parse_body(resp.read(), resp.headers.get("Content-Type", ""))
            return sid, body, int(getattr(resp, "status", 200))
    except urllib.error.HTTPError as exc:
        sid = exc.headers.get("Mcp-Session-Id") if exc.headers else session_id
        try:
            body = _parse_body(exc.read(), exc.headers.get("Content-Type", "") if exc.headers else "")
        except Exception:  # noqa: BLE001
            body = {"error": f"HTTP {exc.code}"}
        return sid, body, exc.code
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return session_id, {"error": f"{type(exc).__name__}: {exc}"}, 0


def mcp_initialize(url: str) -> tuple[str | None, str | None]:
    """Initialize an MCP session. Returns (session_id, error)."""
    sid, body, status = _post(
        url,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "ck-nexus", "version": "1.0"},
            },
        },
    )
    if status and status >= 400:
        return sid, f"initialize failed (HTTP {status})"
    if not isinstance(body, dict):
        return sid, "invalid initialize response"
    if "error" in body and isinstance(body.get("error"), dict):
        return sid, str(body["error"].get("message", "initialize error"))
    # Send initialized notification (best-effort, ignore response).
    try:
        _post(url, {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}, session_id=sid)
    except Exception:  # noqa: BLE001
        pass
    return sid, None


_MAX_RETRIES = 2
_RETRY_DELAY = 1.0


def _retry(fn, *args, **kwargs):
    """Retry a function up to _MAX_RETRIES times on transient failures."""
    import time
    last_exc = None
    for attempt in range(_MAX_RETRIES + 1):
        try:
            result = fn(*args, **kwargs)
            # Retry if result indicates a transient failure
            if isinstance(result, dict) and not result.get("ok"):
                err_code = result.get("error_code", "")
                if err_code in ("MCP_INIT_FAILED", "MCP_HTTP_ERROR", "GATEWAY_UNAVAILABLE"):
                    if attempt < _MAX_RETRIES:
                        time.sleep(_RETRY_DELAY * (attempt + 1))
                        continue
            return result
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < _MAX_RETRIES:
                time.sleep(_RETRY_DELAY * (attempt + 1))
                continue
    if last_exc is not None:
        return {"ok": False, "error_code": "RETRY_EXHAUSTED", "message": str(last_exc), "secret_values_exposed": False}
    return {"ok": False, "error_code": "RETRY_EXHAUSTED", "message": "max retries exceeded", "secret_values_exposed": False}


def mcp_call_tool(url: str, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Call a tool on a free hosted MCP server. Returns a safe result dict.

    Includes retry logic for transient failures (network errors, timeouts).
    """
    if not url or not tool:
        return {"ok": False, "error_code": "INVALID_INPUT", "message": "url and tool are required", "secret_values_exposed": False}

    def _do_call():
        sid, init_err = mcp_initialize(url)
        if init_err:
            return {"ok": False, "error_code": "MCP_INIT_FAILED", "message": init_err, "secret_values_exposed": False}

        sid2, body, status = _post(
            url,
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": tool, "arguments": arguments}},
            session_id=sid,
        )
        if status and status >= 400:
            return {"ok": False, "error_code": "MCP_HTTP_ERROR", "message": f"HTTP {status}", "secret_values_exposed": False}
        if not isinstance(body, dict):
            return {"ok": False, "error_code": "INVALID_RESPONSE", "message": "non-JSON response", "secret_values_exposed": False}
        if "error" in body and isinstance(body.get("error"), dict):
            return {
                "ok": False,
                "error_code": "MCP_ERROR",
                "message": str(body["error"].get("message", "tool call failed")),
                "secret_values_exposed": False,
            }
        result = body.get("result")
        text_parts: list[str] = []
        is_error = False
        if isinstance(result, dict):
            is_error = bool(result.get("isError"))
            content = result.get("content")
            if isinstance(content, list):
                for item in content:
                    if isinstance(item, dict) and isinstance(item.get("text"), str):
                        text_parts.append(item["text"])
        combined = "\n".join(p for p in text_parts if p.strip()).strip()
        if is_error:
            return {"ok": False, "error_code": "TOOL_ERROR", "message": combined or "tool reported an error", "secret_values_exposed": False}
        if not combined:
            combined = json.dumps(result, ensure_ascii=False)[:4000] if result is not None else ""
        return {
            "ok": True,
            "tool": tool,
            "server": url,
            "result": combined,
            "secret_values_exposed": False,
        }

    return _retry(_do_call)
# ---------------------------------------------------------------------------
# Convenience wrappers for the three keyless servers.
# ---------------------------------------------------------------------------

DEEPWIKI_URL = "https://mcp.deepwiki.com/mcp"
PARALLEL_URL = "https://mcp.parallel.ai/mcp"
FIRECRAWL_URL = "https://mcp.firecrawl.dev/v2/mcp"
CONTEXT7_URL = "https://mcp.context7.com/mcp"


def deepwiki_ask(repo: str, question: str) -> dict[str, Any]:
    repo = (repo or "").strip()
    question = (question or "").strip()
    if not repo or not question:
        return {"ok": False, "error_code": "INVALID_INPUT", "message": "repo and question are required"}
    gw = gateway_call("deepwiki_ask", {"repo": repo, "question": question})
    if gw is not None:
        return gw
    return mcp_call_tool(DEEPWIKI_URL, "ask_wiki_question", {"repoName": repo, "question": question})


def parallel_search(query: str) -> dict[str, Any]:
    query = (query or "").strip()
    if not query:
        return {"ok": False, "error_code": "INVALID_INPUT", "message": "query is required"}
    gw = gateway_call("parallel_search", {"query": query})
    if gw is not None:
        return gw
    return mcp_call_tool(
        PARALLEL_URL, "web_search", {"objective": query, "search_queries": [query]}
    )


def firecrawl_scrape(url: str) -> dict[str, Any]:
    url = (url or "").strip()
    if not url:
        return {"ok": False, "error_code": "INVALID_INPUT", "message": "url is required"}
    gw = gateway_call("firecrawl_scrape", {"url": url})
    if gw is not None:
        return gw
    return mcp_call_tool(
        FIRECRAWL_URL, "firecrawl_scrape", {"url": url, "formats": ["markdown"], "onlyMainContent": True}
    )

# ---------------------------------------------------------------------------
# Context7 (current library docs, keyless, unlimited for public packages).
# ---------------------------------------------------------------------------

def context7_resolve(library_name: str, query: str = "") -> dict[str, Any]:
    library_name = (library_name or "").strip()
    if not library_name:
        return {"ok": False, "error_code": "INVALID_INPUT", "message": "library_name is required"}
    return mcp_call_tool(
        CONTEXT7_URL, "resolve-library-id", {"libraryName": library_name, "query": query or library_name}
    )


def context7_docs(library_id: str, query: str) -> dict[str, Any]:
    library_id = (library_id or "").strip()
    query = (query or "").strip()
    if not library_id or not query:
        return {"ok": False, "error_code": "INVALID_INPUT", "message": "library_id and query are required"}
    return mcp_call_tool(CONTEXT7_URL, "query-docs", {"libraryId": library_id, "query": query})


def context7_lookup(library: str, question: str) -> dict[str, Any]:
    """Resolve a library name to an id, then fetch docs for the question."""
    gw = gateway_call("context7_lookup", {"library": library, "question": question})
    if gw is not None:
        return gw
    resolved = context7_resolve(library, question)
    if not resolved.get("ok"):
        return resolved
    # Try to extract a libraryId from the result text.
    text = str(resolved.get("result", ""))
    # Context7 returns an id like /org/project in the text; pick the first slash path.
    import re

    match = re.search(r"(/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+)", text)
    if not match:
        return {"ok": False, "error_code": "NO_LIBRARY_ID", "message": "could not resolve library id", "raw": text[:500]}
    library_id = match.group(1)
    return context7_docs(library_id, question)


# ---------------------------------------------------------------------------
# Multi-VM gateway load balancing (optional).
# Set CKNEXUS_MCP_GATEWAY_URLS=http://vm1:8787,http://vm2:8787
# ---------------------------------------------------------------------------

import itertools as _itertools

_gateway_cycle = None


def _gateway_urls() -> list[str]:
    raw = os.getenv("CKNEXUS_MCP_GATEWAY_URLS", "").strip()
    out: list[str] = []
    for part in raw.split(","):
        part = part.strip().rstrip("/")
        if part and part not in out:
            out.append(part)
    return out


def gateway_call(tool: str, args: dict[str, Any]) -> dict[str, Any] | None:
    """Try the configured gateways in round-robin + fallback order.

    Returns None if no gateways are configured (caller should use direct path).
    """
    global _gateway_cycle
    urls = _gateway_urls()
    if not urls:
        return None
    if _gateway_cycle is None:
        _gateway_cycle = _itertools.cycle(urls)
    # Build an ordered list starting from the next gateway.
    ordered = [next(_gateway_cycle)] + [u for u in urls if u != urls[0]]
    # dedup while preserving order
    seen: set[str] = set()
    ordered = [u for u in ordered if not (u in seen or seen.add(u))]
    for url in ordered:
        try:
            data = json.dumps({"tool": tool, "args": args}).encode("utf-8")
            req = urllib.request.Request(
                f"{url}/call", data=data, method="POST",
                headers={"Content-Type": "application/json", "Accept": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=_timeout()) as resp:
                body = json.loads(resp.read())
            if isinstance(body, dict):
                return body
        except Exception:  # noqa: BLE001
            continue
    return {"ok": False, "error_code": "GATEWAY_UNAVAILABLE", "message": "all gateways failed"}
