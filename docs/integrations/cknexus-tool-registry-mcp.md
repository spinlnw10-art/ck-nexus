# CK-NEXUS MCP Tool Registry

## Purpose

CK-NEXUS Agnes MCP exposes a read-only inventory of its registered tools and a metadata snapshot of tool names/descriptions visible in the ChatGPT session. This registry is for discovery; it does not grant permission to execute external integrations.

## Added MCP tools

- `cknexus_mcp_tool_inventory(category?, limit?, offset?)` — inspect source-declared Agnes MCP tools with offset pagination.
- `cknexus_mcp_tool_search(query, limit?, offset?)` — search Agnes tool names/descriptions with offset pagination.
- `cknexus_external_tool_catalog_search(query?, provider?, limit?, offset?)` — search saved ChatGPT session metadata with offset pagination; every result is explicitly `catalog_only`.

## Added MCP resources

- `cknexus://mcp/tool-registry` — source inventory for Agnes tools.
- `cknexus://mcp/chatgpt-session-tool-catalog` — saved session metadata catalog.

## Catalog snapshot

File: `docs/integrations/chatgpt-session-tool-catalog.json`

At snapshot time (2026-12-06), the ChatGPT session exposed 2,138 tool definitions across 44 provider namespaces. The file stores provider grouping, exact tool names, and a short description excerpt. It is a context snapshot only: the CK-NEXUS runtime does not thereby gain connector credentials, network reachability, or execution authority.

## Availability labels and pagination

- `catalog_only` means a name/description exists in the saved ChatGPT session snapshot; it is **not** evidence that the provider is connected to CK-NEXUS.
- `connection_status: not_verified_in_cknexus` is deliberately conservative. A real connection requires separate evidence from the owning connector and its authorization state.
- Agnes source inventory is labelled `source_declared_inventory` with `runtime_registration_verified: false`; source declarations do not by themselves prove a running MCP server or protocol registration.
- Search and inventory tools accept `limit` (1–50) and zero-based `offset`. Responses include `total_matches`, `next_offset`, and `has_more`.

## Focused tests

Run the isolated catalog tests with `python -m pytest -q tests/test_mcp_registry_catalog.py`. They validate status labels, pagination, provider filtering, and invalid pagination without importing the full Agnes runtime.

## Safety boundary

- Tool discovery is read-only.
- Secret values are not included in the catalog.
- External connector calls require their owning integration and user authorization.
- Destructive operations remain governed by CK-NEXUS policy and explicit approval.
- MCP continues to follow the existing loopback-only deployment contract; do not expose port 8765 directly to the public Internet.
- Inventory/search results are not execution evidence or production approval.

## Verification boundary

The catalog unit tests validate pagination and honest catalog-only status without
loading the Agnes runtime. The separate
`tests/test_mcp_registry_protocol.py` test starts the actual loopback
Streamable HTTP server, initializes an MCP client session, discovers the
registered tools, and calls the read-only inventory tool over the MCP protocol.

GitHub Actions workflow
`.github/workflows/mcp-registry-protocol.yml` runs both test layers on
relevant pull requests or by manual dispatch. A passing catalog unit test alone
does not establish MCP protocol compatibility, remote connectivity, deployment,
or production readiness.
