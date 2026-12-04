#!/usr/bin/env bash
# VPS setup: pull latest fix/pr449-coderabbit, fix OpenCode MCP config, test MCP tool call.
# Run on VPS as ckdev user. Does NOT modify original repo files.
set -euo pipefail

REPO_DIR="${REPO_DIR:-/workspace/ck-nexus}"
BRANCH="fix/pr449-coderabbit"
MCP_URL="${MCP_URL:-http://127.0.0.1:8765/mcp}"

echo "=== 1. Pull latest branch ==="
cd "$REPO_DIR"
git fetch origin
git checkout "$BRANCH"
git pull origin "$BRANCH"
echo "HEAD: $(git rev-parse --short HEAD)"

echo "=== 2. Check MCP server ==="
INIT_RESP=$(curl -s -m 5 "$MCP_URL" -X POST \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"vps-setup","version":"1.0"}}}')
echo "$INIT_RESP" | python3 -c "import sys,json; d=json.load(sys.stdin); print('MCP init:', d.get('result',{}).get('serverInfo',{}).get('name','FAIL'), d.get('result',{}).get('serverInfo',{}).get('version',''))"

echo "=== 3. Find OpenCode config ==="
CONFIG=""
for p in "$HOME/.config/opencode/opencode.json" "$HOME/.config/opencode/opencode.jsonc" "$REPO_DIR/.opencode/opencode.json" "$REPO_DIR/opencode.json"; do
  if [ -f "$p" ]; then
    CONFIG="$p"
    break
  fi
done

if [ -z "$CONFIG" ]; then
  echo "No OpenCode config found. Creating at ~/.config/opencode/opencode.json"
  mkdir -p "$HOME/.config/opencode"
  CONFIG="$HOME/.config/opencode/opencode.json"
fi

echo "Config file: $CONFIG"
echo "Current content:"
cat "$CONFIG" 2>/dev/null || echo "(empty/new)"

# Backup original
cp "$CONFIG" "${CONFIG}.bak.$(date +%s)" 2>/dev/null || true

echo "=== 4. Fix OpenCode config (v1->v2 migration + oauth:false + protocol:auto) ==="
python3 - "$CONFIG" "$MCP_URL" <<'PYEOF'
import json, sys, re, os

config_path = sys.argv[1]
mcp_url = sys.argv[2]

# Read existing config (handle JSONC comments)
try:
    with open(config_path) as f:
        raw = f.read()
    raw_clean = re.sub(r'//.*', '', raw)
    raw_clean = re.sub(r'/\*.*?\*/', '', raw_clean, flags=re.DOTALL)
    config = json.loads(raw_clean) if raw_clean.strip() else {}
except (json.JSONDecodeError, FileNotFoundError):
    config = {}

config.setdefault("$schema", "opencode.ai/config.json")

# Migrate v1 format (servers directly under mcp) to v2 (mcp.servers)
mcp_section = config.get("mcp", {})
if "servers" not in mcp_section:
    # v1 format: move all non-standard keys to servers
    servers = {}
    for k, v in list(mcp_section.items()):
        if k not in ("servers",):
            servers[k] = v
            del mcp_section[k]
    mcp_section["servers"] = servers
    config["mcp"] = mcp_section

config["mcp"].setdefault("servers", {})

# Fix cknexus entry with all required fields
config["mcp"]["servers"]["cknexus"] = {
    "type": "remote",
    "url": mcp_url,
    "oauth": False,
    "protocol": "auto",
    "disabled": False,
}

with open(config_path, "w") as f:
    json.dump(config, f, indent=2)
    f.write("\n")

print(f"Updated {config_path}")
print("cknexus entry:")
print(json.dumps(config["mcp"]["servers"]["cknexus"], indent=2))
PYEOF

echo "=== 5. Verify opencode mcp list ==="
opencode mcp list 2>&1 || true

echo "=== 6. Test direct HTTP: cknexus_cache_stats ==="
curl -s -m 10 "$MCP_URL" -X POST \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"cknexus_cache_stats","arguments":{}}}' \
  | python3 -c "import sys,json; d=json.load(sys.stdin); sc=d['result']['structuredContent']; print('cknexus_cache_stats:', 'OK' if sc.get('ok') else 'FAIL', sc)"

echo "=== 7. Test direct HTTP: cknexus_research ==="
curl -s -m 30 "$MCP_URL" -X POST \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"cknexus_research","arguments":{"query":"test from VPS"}}}' \
  | python3 -c "import sys,json; d=json.load(sys.stdin); sc=d['result']['structuredContent']; print('cknexus_research:', 'OK' if sc.get('ok') else 'FAIL', 'truncated=' + str(sc.get('truncated')))"

echo "=== 8. Test tools/list count ==="
curl -s -m 10 "$MCP_URL" -X POST \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":4,"method":"tools/list","params":{}}' \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print('Tools:', len(d['result']['tools']))"

echo "=== Done ==="
echo "If opencode mcp list still shows nothing, try:"
echo "  1. Check OpenCode version: opencode --version"
echo "  2. Check config location: opencode debug config"
echo "  3. Try project-level config: $REPO_DIR/.opencode/opencode.json"
echo "  4. Try protocol: '2026-07-28' instead of 'auto'"
echo "  5. Check if OpenCode needs restart: kill and restart opencode"
