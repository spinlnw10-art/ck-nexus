"""CK-NEXUS operator MCP for OpenCode on the VPS."""

from __future__ import annotations

import asyncio
import json
import os
import stat
from pathlib import Path
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

CONTROLLER = "http://127.0.0.1:18766"
GITHUB_API = "https://api.github.com"
REPOSITORY_CHARACTERS = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-"
)
FLEET_TARGETS = frozenset({"termux", "vps", "sandbox_vm"})
READ_ONLY = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True
)
mcp = FastMCP("CK-NEXUS Operations")


async def _status(client: httpx.AsyncClient, path: str) -> int | None:
    try:
        async with client.stream("GET", path) as response:
            return response.status_code
    except httpx.HTTPError:
        return None


def _fleet_http_client(
    headers: dict[str, str] | None = None,
    timeout: httpx.Timeout | None = None,
    auth: httpx.Auth | None = None,
) -> httpx.AsyncClient:
    return httpx.AsyncClient(headers=headers, timeout=timeout, auth=auth, trust_env=False)


def _read_fleet_token() -> str:
    path = Path.home() / ".config" / "ck-nexus-mcp" / "token"
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        metadata = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_uid != os.getuid()
            or metadata.st_mode & 0o077
        ):
            raise ValueError("invalid_fleet_credential")
        raw = stream.read(4098)
    if len(raw) > 4097:
        raise ValueError("invalid_fleet_credential")
    token = raw.rstrip(b"\r\n")
    if not 32 <= len(token) <= 4096 or any(c <= 32 or c >= 127 for c in token):
        raise ValueError("invalid_fleet_credential")
    return token.decode("ascii")


def _fleet_targets(rows: list[Any]) -> dict[str, Any]:
    found: dict[str, bool] = {}
    duplicate: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("target"), str):
            continue
        target = row["target"]
        if target not in FLEET_TARGETS or not isinstance(row.get("online"), bool):
            continue
        if target in found:
            duplicate.add(target)
        found[target] = row["online"]
    return {
        "ok": found.keys() == FLEET_TARGETS and not duplicate,
        "targets": [
            {
                "target": target,
                "online": None if target in duplicate else found.get(target),
                "reported": target in found and target not in duplicate,
            }
            for target in sorted(FLEET_TARGETS)
        ],
    }


@mcp.tool(annotations=READ_ONLY)
async def tool_connections() -> dict[str, Any]:
    """List integrations and reachability for the configured transport boundaries."""
    async with (
        httpx.AsyncClient(base_url=CONTROLLER, timeout=5, trust_env=False) as controller,
        httpx.AsyncClient(base_url=GITHUB_API, timeout=5, trust_env=False) as github,
    ):
        controller_status, github_status = await asyncio.gather(
            _status(controller, "/health"), _status(github, "/")
        )
    try:
        _read_fleet_token()
        fleet_configured = True
    except (OSError, ValueError):
        fleet_configured = False
    return {
        "controller": {
            "reachable": controller_status == 200,
            "upstream_bearer_configured": fleet_configured,
            "tool": "fleet_status",
        },
        "github": {"reachable": github_status == 200, "tool": "github_pull_request"},
        "hermes": "separate_authenticated_connection",
        "gmail": "separate_chatgpt_connection",
        "desktop_commander": "separate_chatgpt_connection",
        "hostinger": "credential_required",
        "oxylabs": "credential_required",
        "mcprush": "credential_required",
        "n8n": "endpoint_not_configured",
    }


@mcp.tool(annotations=READ_ONLY)
async def fleet_status() -> dict[str, Any]:
    """Read Termux, VPS and Sandbox health through the existing fleet controller."""
    try:
        token = _read_fleet_token()
    except FileNotFoundError:
        return {"ok": False, "error": "fleet_credential_not_configured"}
    except (OSError, ValueError):
        return {"ok": False, "error": "invalid_fleet_credential"}

    try:
        async with asyncio.timeout(25):
            async with streamablehttp_client(
                f"{CONTROLLER}/mcp",
                headers={"Authorization": f"Bearer {token}"},
                timeout=7,
                sse_read_timeout=22,
                httpx_client_factory=_fleet_http_client,
            ) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool("fleet_status", {})
        if result.isError:
            return {"ok": False, "error": "fleet_status_rejected"}
        data = result.structuredContent
        if not data and result.content and result.content[0].type == "text":
            data = json.loads(result.content[0].text)
        targets = data.get("targets") if isinstance(data, dict) else None
        if not isinstance(targets, list):
            return {"ok": False, "error": "invalid_fleet_result"}
        return _fleet_targets(targets)
    except Exception:
        return {"ok": False, "error": "fleet_status_unavailable"}


@mcp.tool(annotations=READ_ONLY)
async def github_pull_request(number: int) -> dict[str, Any]:
    """Read a public pull request for the operator-configured GitHub repository."""
    repo = os.getenv("CKNEXUS_OPERATIONS_GITHUB_REPO", "")
    owner, sep, project = repo.partition("/")
    if not sep or not all(
        1 <= len(part) <= limit and part not in {".", ".."} and set(part) <= REPOSITORY_CHARACTERS
        for part, limit in ((owner, 39), (project, 100))
    ):
        return {"ok": False, "error": "github_repository_not_configured"}
    if not 1 <= number <= 2_147_483_647:
        return {"ok": False, "error": "invalid_pull_request_number"}
    try:
        async with httpx.AsyncClient(
            base_url=GITHUB_API,
            timeout=8,
            trust_env=False,
            headers={"Accept": "application/vnd.github+json", "User-Agent": "CK-NEXUS Operations"},
        ) as client:
            response = await client.get(f"/repos/{repo}/pulls/{number}")
        if response.status_code != 200:
            return {"ok": False, "http_status": response.status_code}
        data = response.json()
        return {
            "ok": True,
            "repository": repo,
            "number": number,
            "title": data["title"],
            "state": data["state"],
            "draft": data["draft"],
            "merged": data["merged"],
            "automerge_enabled": data["auto_merge"] is not None,
        }
    except (httpx.HTTPError, KeyError, ValueError):
        return {"ok": False, "error": "github_status_unavailable"}


if __name__ == "__main__":
    mcp.run(transport="stdio")
