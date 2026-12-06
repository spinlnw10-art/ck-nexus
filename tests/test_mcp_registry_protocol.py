"""End-to-end Streamable HTTP MCP protocol smoke test for the registry tools."""

from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

ROOT = Path(__file__).resolve().parents[1]


def _free_loopback_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def _structured_result(result) -> dict:
    structured = getattr(result, "structuredContent", None)
    if isinstance(structured, dict):
        return structured
    for item in getattr(result, "content", []):
        text = getattr(item, "text", None)
        if text:
            try:
                value = json.loads(text)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                return value
    raise AssertionError("MCP tool returned no JSON object")


async def _exercise_registry_protocol() -> None:
    port = _free_loopback_port()
    env = os.environ.copy()
    env.update(
        {
            "CKNEXUS_UNIVERSAL_MCP_HOST": "127.0.0.1",
            "CKNEXUS_UNIVERSAL_MCP_PORT": str(port),
            "CKNEXUS_TASK_DB": str(ROOT / ".tmp-mcp-protocol-test.sqlite3"),
        }
    )
    process = subprocess.Popen(
        [sys.executable, "-m", "creator_app.agnes.mcp_server"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(60):
            if process.poll() is not None:
                raise AssertionError(f"MCP server exited early with code {process.returncode}")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                await asyncio.sleep(0.25)
        else:
            raise AssertionError("MCP server did not open its loopback port")

        async with streamablehttp_client(f"http://127.0.0.1:{port}/mcp") as (
            read_stream,
            write_stream,
            _,
        ), ClientSession(read_stream, write_stream) as session:
            initialized = await session.initialize()
            assert initialized.serverInfo.name == "CK-NEXUS Universal Development"

            listed = await session.list_tools()
            names = {tool.name for tool in listed.tools}
            assert {
                "cknexus_mcp_tool_inventory",
                "cknexus_mcp_tool_search",
                "cknexus_external_tool_catalog_search",
            } <= names

            response = await session.call_tool(
                "cknexus_mcp_tool_inventory", {"limit": 2, "offset": 0}
            )
            inventory = _structured_result(response)
            assert inventory["count"] == 2
            assert inventory["catalog_status"] == "source_declared_inventory"
            assert inventory["runtime_registration_verified"] is False
            assert inventory["execution_performed"] is False
            assert inventory["production_status"] == "NO-GO"
    finally:
        process.terminate()
        with suppress(subprocess.TimeoutExpired):
            process.wait(timeout=5)
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        with suppress(OSError):
            (ROOT / ".tmp-mcp-protocol-test.sqlite3").unlink()


def test_streamable_http_mcp_registry_protocol() -> None:
    asyncio.run(_exercise_registry_protocol())
