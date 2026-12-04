"""Unit tests for infra/mcp-gateway/server.py — no external network for health/tools."""

from __future__ import annotations

import json
import socket
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Load the gateway module from its file location.
import importlib.util

gw_path = Path(__file__).resolve().parent.parent / "infra" / "mcp-gateway" / "server.py"
spec = importlib.util.spec_from_file_location("mcp_gateway_server", gw_path)
gw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gw)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_find_repo_root():
    root = gw._find_repo_root()
    assert root is not None
    assert (Path(root) / "creator_app" / "ai_team" / "free_mcp_clients.py").is_file()


def test_health_endpoint():
    port = _free_port()
    httpd = gw.ThreadingHTTPServer(("127.0.0.1", port), gw.Handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    time.sleep(0.5)
    try:
        import urllib.request

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
            data = json.loads(r.read())
        assert data["ok"] is True
        assert "tools" in data
        assert "cache" in data
        # tools endpoint
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/tools", timeout=5) as r:
            data2 = json.loads(r.read())
        assert data2["ok"] is True
        assert isinstance(data2["tools"], list)
    finally:
        httpd.shutdown()
        t.join(timeout=5)


def test_unknown_tool_returns_400():
    port = _free_port()
    httpd = gw.ThreadingHTTPServer(("127.0.0.1", port), gw.Handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    time.sleep(0.5)
    try:
        import urllib.request
        import urllib.error

        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/call",
            data=json.dumps({"tool": "nope", "args": {}}).encode(),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            urllib.request.urlopen(req, timeout=5)
            assert False, "expected HTTPError"
        except urllib.error.HTTPError as e:
            assert e.code == 400
    finally:
        httpd.shutdown()
        t.join(timeout=5)