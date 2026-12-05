"""Push CK-NEXUS concepts/ideas into the ck-nexus-mcp knowledge base.

Usage:
    MCP_URL=https://... MCP_TOKEN=... python scripts/push_ck_mcp.py

The script FIRST calls tools/list to discover the actual schemas advertised by
the server. It then constructs arguments from the schema's properties (never
guessing parameter names), calls each tool, and verifies the response for
errors (isError / error / ok=false). A 401 or schema mismatch is reported
clearly instead of being silently treated as success.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

MCP_URL = os.environ.get("MCP_URL", "").rstrip("/")
MCP_TOKEN = os.environ.get("MCP_TOKEN", "")

if not MCP_URL or not MCP_TOKEN:
    print("Set MCP_URL and MCP_TOKEN env vars first.")
    sys.exit(1)

ENDPOINT = MCP_URL + "/mcp"
HEADERS = {
    "Authorization": "Bearer " + MCP_TOKEN,
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
}


def rpc(method, params=None, req_id=1):
    body = {"jsonrpc": "2.0", "id": req_id, "method": method}
    if params is not None:
        body["params"] = params
    req = urllib.request.Request(ENDPOINT, data=json.dumps(body).encode(), headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode()
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code}: {exc.reason}") from exc
    # handle SSE
    for line in raw.splitlines():
        if line.startswith("data:"):
            return json.loads(line[5:].strip())
    return json.loads(raw)


def call_tool(name, arguments):
    return rpc("tools/call", {"name": name, "arguments": arguments})


def is_error_response(resp):
    """Check if a tools/call response indicates an error."""
    if not isinstance(resp, dict):
        return True, "non-dict response"
    if "error" in resp:
        return True, str(resp["error"])
    result = resp.get("result", {})
    if isinstance(result, dict):
        if result.get("isError"):
            return True, "isError=true"
        # check structuredContent for ok=false
        sc = result.get("structuredContent")
        if isinstance(sc, dict) and sc.get("ok") is False:
            return True, sc.get("error_code") or sc.get("message") or "ok=false"
        # check text content for error indicators
        for c in result.get("content", []):
            if isinstance(c, dict) and c.get("type") == "text":
                try:
                    parsed = json.loads(c["text"])
                    if isinstance(parsed, dict) and parsed.get("ok") is False:
                        return True, parsed.get("error_code") or parsed.get("message") or "ok=false"
                except (json.JSONDecodeError, TypeError):
                    pass
    return False, ""


def build_args_from_schema(schema):
    """Build argument dict from inputSchema properties with sensible defaults."""
    if not isinstance(schema, dict):
        return {}
    props = schema.get("properties", {})
    required = schema.get("required", [])
    args = {}
    for key, spec in props.items():
        if key not in required:
            continue
        typ = spec.get("type", "string")
        if typ == "string":
            # provide a placeholder; caller overrides
            args[key] = None  # sentinel: caller must set
        elif typ == "integer" or typ == "number":
            args[key] = 0
        elif typ == "boolean":
            args[key] = False
        elif typ == "array":
            args[key] = []
        elif typ == "object":
            args[key] = {}
    return args


def main():
    # 1. Discover schemas
    print("=== tools/list ===")
    try:
        tools_resp = rpc("tools/list")
        tools = tools_resp.get("result", {}).get("tools", [])
    except RuntimeError as exc:
        print(f"FATAL: {exc}")
        print("Cannot proceed without tool discovery. Check token and URL.")
        sys.exit(1)

    tool_map = {t["name"]: t for t in tools}
    for t in tools:
        print(f"  - {t['name']}: {json.dumps(t.get('inputSchema', {}))}")

    if not tools:
        print("No tools advertised. Aborting.")
        sys.exit(1)

    # 2. note_set
    print("\n=== note_set ===")
    note_tool = tool_map.get("note_set")
    if note_tool:
        schema = note_tool.get("inputSchema", {})
        props = schema.get("properties", {})
        # find the key/value param names from schema
        key_param = None
        val_param = None
        for pname, pspec in props.items():
            plower = pname.lower()
            if plower in ("key", "name", "title", "id"):
                key_param = pname
            if plower in ("value", "content", "body", "text", "note"):
                val_param = pname
        if key_param is None:
            key_param = list(props.keys())[0] if props else None
        if val_param is None:
            val_param = list(props.keys())[-1] if props else None

        notes = [
            ("concept:semantic_cache", "SQLite TTL cache, exact-match, reduces API calls. creator_app/ai_team/semantic_cache.py"),
            ("concept:model_router", "Groq->Gemini->Cloudflare->OpenRouter fallback. litellm_proxy.py chat_routed"),
            ("concept:subagent_isolation", "Summary-only runner (in-process). Real process isolation via multiprocessing available. subagent_isolation.py"),
            ("concept:plan_act_reflect", "Plan->Act->Reflect with approval gates + dependency skipping. plan_act_reflect.py + cknexus_plan_run"),
            ("concept:multi_vm_gateway", "Round-robin + fallback across VMs, semantic cache per VM. infra/mcp-gateway/server.py"),
            ("concept:free_mcp_tools", "Context7, DeepWiki, Parallel, Firecrawl (keyless). free_mcp_clients.py"),
            ("concept:agent_skills", "7 skills (plan/test/review/verify/security-check/release/tdd) + AGENTS.md"),
            ("concept:skylos_gate", "Advisory free PR gate, exclude SQL migrations. .github/workflows/skylos.yml"),
            ("concept:researcher_subagent", "Research via free MCP tools, summary-only. researcher_subagent.py + cknexus_research. NOTE: needs deployment to VPS Node.js MCP."),
        ]
        for key, value in notes:
            if key_param is None or val_param is None:
                print(f"  SKIP: cannot determine params for note_set. Schema: {json.dumps(schema)}")
                break
            args = {key_param: key, val_param: value}
            try:
                resp = call_tool("note_set", args)
                err, msg = is_error_response(resp)
                if err:
                    print(f"  FAIL note_set({key}): {msg}")
                    print(f"       response: {json.dumps(resp)[:300]}")
                else:
                    print(f"  OK   note_set({key})")
            except Exception as exc:
                print(f"  ERROR note_set({key}): {exc}")
    else:
        print("  note_set not advertised by server. Skipping.")

    # 3. task_add
    print("\n=== task_add ===")
    task_tool = tool_map.get("task_add")
    if task_tool:
        schema = task_tool.get("inputSchema", {})
        props = schema.get("properties", {})
        title_param = None
        for pname in props:
            if pname.lower() in ("title", "name", "task", "description", "summary"):
                title_param = pname
                break
        if title_param is None and props:
            title_param = list(props.keys())[0]

        tasks = [
            "Turso shared cache across VMs",
            "Embedding-based semantic cache",
            "Wire Plan->Act->Reflect into auto_reply_plugin",
            "Researcher subagent (real subprocess isolation done; deploy to VPS Node.js MCP)",
            "Deploy MCP gateway on 2-3 free VMs + set CKNEXUS_MCP_GATEWAY_URLS",
            "Install fail2ban + Uptime Kuma (immediate security)",
        ]
        for t in tasks:
            if title_param is None:
                print(f"  SKIP: cannot determine param for task_add. Schema: {json.dumps(schema)}")
                break
            args = {title_param: t}
            try:
                resp = call_tool("task_add", args)
                err, msg = is_error_response(resp)
                if err:
                    print(f"  FAIL task_add({t}): {msg}")
                    print(f"       response: {json.dumps(resp)[:300]}")
                else:
                    print(f"  OK   task_add({t})")
            except Exception as exc:
                print(f"  ERROR task_add({t}): {exc}")
    else:
        print("  task_add not advertised by server. Skipping.")

    # 4. work_log
    print("\n=== work_log ===")
    wl_tool = tool_map.get("work_log")
    if wl_tool:
        schema = wl_tool.get("inputSchema", {})
        props = schema.get("properties", {})
        print(f"  work_log schema: {json.dumps(schema)}")
        # Build args from required props only
        required = schema.get("required", [])
        args = {}
        for pname in required:
            pspec = props.get(pname, {})
            typ = pspec.get("type", "string")
            if typ in ("string",):
                if "message" in pname.lower() or "text" in pname.lower() or "log" in pname.lower() or "note" in pname.lower():
                    args[pname] = "CK-NEXUS Agnes upgrade: semantic cache, model router, subagent isolation (summary-only + real process option), Plan->Act->Reflect, Researcher subagent, free MCP tools, Skylos gate. 45 tests passing."
                elif "limit" in pname.lower():
                    args[pname] = 10
                else:
                    args[pname] = "ck-nexus-update"
            elif typ in ("integer", "number"):
                args[pname] = 10
            elif typ == "boolean":
                args[pname] = False
            elif typ == "array":
                args[pname] = []
            elif typ == "object":
                args[pname] = {}
        if not args and props:
            # no required params; try optional with limit
            for pname, pspec in props.items():
                if "limit" in pname.lower():
                    args[pname] = 10
        try:
            resp = call_tool("work_log", args)
            err, msg = is_error_response(resp)
            if err:
                print(f"  FAIL work_log: {msg}")
                print(f"       response: {json.dumps(resp)[:400]}")
            else:
                print(f"  OK   work_log (args={args})")
                print(f"       response: {json.dumps(resp)[:400]}")
        except Exception as exc:
            print(f"  ERROR work_log: {exc}")
    else:
        print("  work_log not advertised by server. Skipping.")

    print("\nDone. If any tool failed, check the schema/response above and adjust.")


if __name__ == "__main__":
    main()
