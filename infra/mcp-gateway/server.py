"""CK-NEXUS MCP Gateway — deployable on any free VM.

Wraps the free hosted MCP servers (Context7, DeepWiki, Parallel, Firecrawl)
behind one HTTP endpoint with a semantic cache + fallback. Run on multiple
VMs and point CKNEXUS_MCP_GATEWAY_URLS at them for load balancing.

Endpoints:
    GET  /health            -> {"ok": true, "cache": {...}}
    POST /call  {"tool": "...", "args": {...}}  -> tool result
    GET  /tools             -> list of supported tools

Env:
    CKNEXUS_MCP_CACHE_DB   (default ./cache.db)
    CKNEXUS_MCP_CACHE_TTL  (default 3600)
    CKNEXUS_MCP_PORT       (default 8787)
"""

from __future__ import annotations

import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

def _find_repo_root() -> str | None:
    """Locate the CK-NEXUS repo root (containing creator_app/ai_team)."""
    # 1) explicit env override
    env_root = os.getenv("CKNEXUS_REPO_ROOT", "").strip()
    if env_root and os.path.isfile(os.path.join(env_root, "creator_app", "ai_team", "free_mcp_clients.py")):
        return env_root
    # 2) walk up from this file
    here = os.path.abspath(os.path.dirname(__file__))
    cur = here
    for _ in range(6):
        if os.path.isfile(os.path.join(cur, "creator_app", "ai_team", "free_mcp_clients.py")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    # 3) current working directory
    cwd = os.getcwd()
    if os.path.isfile(os.path.join(cwd, "creator_app", "ai_team", "free_mcp_clients.py")):
        return cwd
    return None


_repo_root = _find_repo_root()
if _repo_root:
    sys.path.insert(0, _repo_root)
try:
    from creator_app.ai_team.free_mcp_clients import (  # type: ignore
        context7_lookup,
        deepwiki_ask,
        parallel_search,
        firecrawl_scrape,
    )
    from creator_app.ai_team.semantic_cache import SemanticCache  # type: ignore
except Exception:  # noqa: BLE001
    context7_lookup = deepwiki_ask = parallel_search = firecrawl_scrape = None
    SemanticCache = None

if _repo_root is None or context7_lookup is None:
    import sys as _sys

    print(
        "WARNING: could not import CK-NEXUS modules. "
        "Set CKNEXUS_REPO_ROOT or run from the repo root. Tools will be unavailable.",
        file=_sys.stderr,
        flush=True,
    )

TOOLS = {
    "context7_lookup": context7_lookup,
    "deepwiki_ask": deepwiki_ask,
    "parallel_search": parallel_search,
    "firecrawl_scrape": firecrawl_scrape,
}

_cache_lock = threading.Lock()
_cache = None


def get_cache():
    global _cache
    with _cache_lock:
        if _cache is None and SemanticCache is not None:
            db = os.getenv("CKNEXUS_MCP_CACHE_DB", "./cache.db")
            ttl = int(os.getenv("CKNEXUS_MCP_CACHE_TTL", "3600"))
            _cache = SemanticCache(db_path=db, ttl_seconds=ttl)
        return _cache


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: dict) -> None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802
        path = urlparse(self.path).path
        if path == "/health":
            cache = get_cache()
            stats = cache.stats() if cache is not None else {}
            self._send(200, {"ok": True, "tools": list(TOOLS.keys()), "cache": stats})
        elif path == "/tools":
            self._send(200, {"ok": True, "tools": list(TOOLS.keys())})
        else:
            self._send(404, {"ok": False, "error": "not found"})

    def do_POST(self):  # noqa: N802
        path = urlparse(self.path).path
        if path != "/call":
            self._send(404, {"ok": False, "error": "not found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            self._send(400, {"ok": False, "error": "invalid json"})
            return
        tool = (payload.get("tool") or "").strip()
        args = payload.get("args") or {}
        if tool not in TOOLS or TOOLS[tool] is None:
            self._send(400, {"ok": False, "error": f"unknown tool: {tool}"})
            return

        # Cache key from tool + args
        cache = get_cache()
        cache_key = f"{tool}::{json.dumps(args, sort_keys=True, ensure_ascii=False)}"
        if cache is not None:
            cached = cache.get(cache_key, "gateway")
            if cached is not None and isinstance(cached, dict) and cached.get("ok"):
                cached = dict(cached)
                cached["cache_hit"] = True
                self._send(200, cached)
                return

        try:
            result = TOOLS[tool](**args)
        except TypeError as exc:
            self._send(400, {"ok": False, "error": f"bad args: {exc}"})
            return
        except Exception as exc:  # noqa: BLE001
            self._send(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
            return

        if isinstance(result, dict) and result.get("ok") and cache is not None:
            try:
                cache.set(cache_key, "gateway", result)
            except Exception:  # noqa: BLE001
                pass
        if isinstance(result, dict):
            result = dict(result)
            result.setdefault("cache_hit", False)
        self._send(200, result if isinstance(result, dict) else {"ok": True, "result": result})

    def log_message(self, format, *args):  # noqa: A003
        # Quiet by default; set MCP_GATEWAY_VERBOSE=1 for access logs.
        if os.getenv("MCP_GATEWAY_VERBOSE") == "1":
            super().log_message(format, *args)


def main() -> None:
    host = os.getenv("MCP_GATEWAY_HOST", "0.0.0.0")
    port = int(os.getenv("MCP_GATEWAY_PORT", "8787"))
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"MCP gateway listening on {host}:{port}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        httpd.shutdown()


if __name__ == "__main__":
    main()