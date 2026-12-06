"""Focused tests for the read-only MCP tool catalog helpers.

The functions are loaded from the module AST so these catalog tests do not
import the full Agnes runtime or trigger external integrations.
"""

import ast
import json
from pathlib import Path
from typing import Any


class _MCPDecoratorStub:
    def tool(self):
        return lambda function: function

    def resource(self, _uri):
        return lambda function: function


def _load_catalog_functions():
    source_path = Path(__file__).resolve().parents[1] / "creator_app/agnes/mcp_server.py"
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    names = {
        "_cknexus_mcp_registry_snapshot",
        "cknexus_mcp_tool_inventory",
        "cknexus_mcp_tool_search",
        "_cknexus_external_tool_catalog",
        "cknexus_external_tool_catalog_search",
    }
    selected = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names
    ]
    namespace = {
        "Any": Any,
        "Path": Path,
        "json": json,
        "mcp": _MCPDecoratorStub(),
        "__file__": str(source_path),
    }
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(source_path), "exec"), namespace)
    return namespace


def test_inventory_uses_offset_pagination_without_duplicate_rows():
    functions = _load_catalog_functions()
    first = functions["cknexus_mcp_tool_inventory"](limit=3, offset=0)
    second = functions["cknexus_mcp_tool_inventory"](limit=3, offset=3)

    assert first["count"] == 3
    assert first["catalog_status"] == "source_declared_inventory"
    assert first["runtime_registration_verified"] is False
    assert first["has_more"] is True
    assert first["next_offset"] == 3
    assert second["offset"] == 3
    assert not {row["name"] for row in first["tools"]} & {
        row["name"] for row in second["tools"]
    }


def test_tool_search_reports_total_and_next_offset():
    functions = _load_catalog_functions()
    first = functions["cknexus_mcp_tool_search"]("browser", limit=2, offset=0)

    assert first["ok"] is True
    assert first["count"] == 2
    assert first["total_matches"] >= first["count"]
    assert first["next_offset"] == 2
    assert first["catalog_status"] == "source_declared_inventory"
    assert first["runtime_registration_verified"] is False


def test_external_catalog_marks_every_result_catalog_only_and_paginates():
    functions = _load_catalog_functions()
    first = functions["cknexus_external_tool_catalog_search"](limit=10, offset=0)

    assert first["catalog_status"] == "catalog_only"
    assert first["total_matches"] == 2138
    assert first["next_offset"] == 10
    assert first["has_more"] is True
    assert len(first["provider_matches"]) == 44
    assert all(row["availability_status"] == "catalog_only" for row in first["results"])
    assert all(
        row["connection_status"] == "not_verified_in_cknexus"
        and row["execution_available_from_cknexus"] is False
        for row in first["results"]
    )


def test_external_provider_filter_is_not_a_connection_claim():
    functions = _load_catalog_functions()
    result = functions["cknexus_external_tool_catalog_search"](provider="AgentMail", limit=5)

    assert result["provider_matches"] == ["AgentMail"]
    assert result["count"] == 5
    assert all(row["provider"] == "AgentMail" for row in result["results"])
    assert all(row["availability_status"] == "catalog_only" for row in result["results"])


def test_invalid_pagination_is_rejected():
    functions = _load_catalog_functions()

    assert functions["cknexus_mcp_tool_inventory"](limit=0)["error"] == "invalid_pagination"
    search = functions["cknexus_mcp_tool_search"]("browser", offset=-1)
    assert search["error"] == "invalid_pagination"
    external = functions["cknexus_external_tool_catalog_search"](limit=51)
    assert external["error"] == "invalid_pagination"
