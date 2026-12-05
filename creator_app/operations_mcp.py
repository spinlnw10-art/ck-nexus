"""CK-NEXUS operator MCP for OpenCode on the VPS."""

from __future__ import annotations

import asyncio
import json
import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

CONTROLLER = "http://127.0.0.1:18766"
REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
HERMES_HOST = re.compile(r"[a-z0-9-]+\.hostingersite\.com")
FLEET_TARGETS = frozenset({"termux", "vps", "sandbox_vm"})
READ_ONLY = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True
)
mcp = FastMCP("CK-NEXUS Operations")


async def _http_status(client: httpx.AsyncClient, url: str) -> int | None:
    try:
        async with client.stream("GET", url) as response:
            return response.status_code
    except httpx.HTTPError:
        return None


def _hermes_status_url() -> str | None:
    try:
        url = urlsplit(os.getenv("CKNEXUS_OPERATIONS_HERMES_URL", ""))
        if (
            url.scheme == "https"
            and HERMES_HOST.fullmatch(url.hostname or "")
            and url.netloc == url.hostname
            and url.path in {"", "/"}
            and not url.query
            and not url.fragment
        ):
            return f"https://{url.hostname}/login"
    except ValueError:
        pass
    return None


@mcp.tool(annotations=READ_ONLY)
async def tool_connections() -> dict[str, Any]:
    """List integrations and live reachability where this MCP has access."""
    hermes_url = _hermes_status_url()
    async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
        controller = _http_status(client, f"{CONTROLLER}/health")
        github = _http_status(client, "https://api.github.com/")
        if hermes_url:
            controller_status, github_status, hermes_status = await asyncio.gather(
                controller, github, _http_status(client, hermes_url)
            )
        else:
            controller_status, github_status = await asyncio.gather(controller, github)
            hermes_status = None
    return {
        "controller": {
            "reachable": controller_status == 200,
            "upstream_bearer_configured": bool(os.getenv("CKNEXUS_OPERATIONS_FLEET_TOKEN_FILE")),
            "tool": "fleet_status",
        },
        "github": {"reachable": github_status == 200, "tool": "github_pull_request"},
        "hermes": {
            "login_reachable": hermes_status == 200,
            "configured": bool(hermes_url),
            "model_access": "not_verified",
        },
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
    token_path = os.getenv("CKNEXUS_OPERATIONS_FLEET_TOKEN_FILE")
    if not token_path:
        return {"ok": False, "error": "fleet_credential_not_configured"}
    try:
        with Path(token_path).open(encoding="utf-8") as stream:
            token = stream.read(4097).strip()
        if not 32 <= len(token) <= 4096:
            return {"ok": False, "error": "invalid_fleet_credential"}
        async with asyncio.timeout(25):
            async with streamablehttp_client(
                f"{CONTROLLER}/mcp",
                headers={"Authorization": f"Bearer {token}"},
                timeout=7,
                sse_read_timeout=22,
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
        statuses = [
            {"target": row["target"], "online": row["online"]}
            for row in targets
            if isinstance(row, dict)
            and isinstance(row.get("target"), str)
            and row["target"] in FLEET_TARGETS
            and isinstance(row.get("online"), bool)
        ]
        return {"ok": bool(statuses), "targets": statuses}
    except Exception:
        return {"ok": False, "error": "fleet_status_unavailable"}


@mcp.tool(annotations=READ_ONLY)
async def github_pull_request(number: int) -> dict[str, Any]:
    """Read a public pull request for the operator-configured GitHub repository."""
    repo = os.getenv("CKNEXUS_OPERATIONS_GITHUB_REPO", "")
    if not REPOSITORY.fullmatch(repo) or any(part in {".", ".."} for part in repo.split("/")):
        return {"ok": False, "error": "github_repository_not_configured"}
    if not 1 <= number <= 2_147_483_647:
        return {"ok": False, "error": "invalid_pull_request_number"}
    try:
        async with httpx.AsyncClient(
            timeout=8,
            trust_env=False,
            headers={"Accept": "application/vnd.github+json", "User-Agent": "CK-NEXUS Operations"},
        ) as client:
            response = await client.get(f"https://api.github.com/repos/{repo}/pulls/{number}")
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
