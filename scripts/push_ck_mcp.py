"""Push CK-NEXUS concepts/ideas into the ck-nexus-mcp knowledge base.

Usage:
    MCP_URL=https://... MCP_TOKEN=... python scripts/push_ck_mcp.py

The script first calls tools/list to discover schemas, prints them, then
attempts note_set / task_add / work_log with best-effort argument names.
If a call fails, the schema is printed so you can adjust.
"""

from __future__ import annotations

import json
import os
import sys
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
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode()
    # handle SSE
    for line in raw.splitlines():
        if line.startswith("data:"):
            return json.loads(line[5:].strip())
    return json.loads(raw)


def call_tool(name, arguments):
    return rpc("tools/call", {"name": name, "arguments": arguments})


# 1. Discover schemas
print("=== tools/list ===")
try:
    tools = rpc("tools/list")["result"]["tools"]
    for t in tools:
        print("-", t["name"], t.get("inputSchema", {}))
except Exception as exc:
    print("tools/list failed:", exc)
    tools = []

tool_names = {t["name"] for t in tools}


def try_call(name, candidates):
    if name not in tool_names:
        print(f"skip (not advertised): {name}")
        return
    for args in candidates:
        try:
            res = call_tool(name, args)
            print(f"OK {name} {args} -> {str(res)[:200]}")
            return
        except Exception as exc:
            print(f"FAIL {name} {args}: {exc}")
    print(f"all candidates failed for {name}")


NOTES = [
    ("concept:semantic_cache", "SQLite TTL cache, exact-match, 60-80% fewer API calls. creator_app/ai_team/semantic_cache.py"),
    ("concept:model_router", "Groq->Gemini->Cloudflare->OpenRouter fallback with exponential backoff. litellm_proxy.py chat_routed"),
    ("concept:subagent_isolation", "Return only summary to main brain, ~90% token reduction. subagent_isolation.py"),
    ("concept:plan_act_reflect", "Plan->Act->Reflect with approval gates + dependency skipping. plan_act_reflect.py + cknexus_plan_run"),
    ("concept:multi_vm_gateway", "Round-robin + fallback across VMs, semantic cache per VM. infra/mcp-gateway/server.py"),
    ("concept:free_mcp_tools", "Context7, DeepWiki, Parallel, Firecrawl (keyless, no quota). free_mcp_clients.py"),
    ("concept:agent_skills", "7 skills (plan/test/review/verify/security-check/release/tdd) + AGENTS.md"),
    ("concept:skylos_gate", "Advisory free PR gate, exclude SQL migrations. .github/workflows/skylos.yml"),
    ("concept:researcher_subagent", "Isolated research via free MCP tools, summary-only. researcher_subagent.py + cknexus_research"),
]

print("\n=== note_set ===")
for key, value in NOTES:
    try_call("note_set", [{"key": key, "value": value}, {"name": key, "content": value}, {"title": key, "body": value}])

TASKS = [
    "Turso shared cache across VMs",
    "Embedding-based semantic cache",
    "Wire Plan->Act->Reflect into auto_reply_plugin",
    "Researcher subagent (subprocess isolation)",
    "Deploy MCP gateway on 2-3 free VMs + set CKNEXUS_MCP_GATEWAY_URLS",
    "Install fail2ban + Uptime Kuma (immediate security)",
]

print("\n=== task_add ===")
for t in TASKS:
    try_call("task_add", [{"title": t}, {"name": t}, {"task": t}])

print("\n=== work_log ===")
try_call("work_log", [{"message": "CK-NEXUS Agnes upgrade: semantic cache, model router, subagent isolation, Plan->Act->Reflect, Researcher subagent, free MCP tools, Skylos gate. 45 tests passing. commit 718f2427 on fix/pr449-coderabbit."}])

print("\nDone.")
