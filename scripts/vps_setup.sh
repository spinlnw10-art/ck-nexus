#!/usr/bin/env bash
# VPS setup: pull latest fix/pr449-coderabbit, fix OpenCode MCP config, test MCP tool call.
# Run on VPS as ckdev user.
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
curl -s -m 5 "$MCP_URL" -X POST \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"vps-setup","version":"1.0"}}}' \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print('MCP init:', d.get('result',{}).get('serverInfo',{}).get('name','FAIL'))"

echo "=== 3. Fix OpenCode MCP config ==="
# Find OpenCode config file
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

# Backup
cp "$CONFIG" "${CONFIG}.bak.$(date +%s)" 2>/dev/null || true

# Use Python to fix the config: ensure mcp.servers.cknexus with type=remote, protocol=auto
python3 - "$CONFIG" "$MCP_URL" <<'PYEOF'
import json, sys, os

config_path = sys.argv[1]
mcp_url = sys.argv[2]

# Read existing config (handle JSONC comments by stripping)
try:
    with open(config_path) as f:
        raw = f.read()
    # strip comments
    import re
    raw = re.sub(r'//.*', '', raw)
    raw = re.sub(r'/\*.*?\*/', '', raw, flags=re.DOTALL)
    config = json.loads(raw) if raw.strip() else {}
except (json.JSONDecodeError, FileNotFoundError):
    config = {}

config.setdefault("$schema", "opencode.ai/config.json")
config.setdefault("mcp", {}).setdefault("servers", {})

# Fix cknexus entry
config["mcp"]["servers"]["cknexus"] = {
    "type": "remote",
    "url": mcp_url,
    "oauth": False,
    "protocol": "auto",
}

with open(config_path, "w") as f:
    json.dump(config, f, indent=2)
    f.write("\n")

print(f"Updated {config_path}")
print(json.dumps(config["mcp"]["servers"]["cknexus"], indent=2))
PYEOF

echo "=== 4. Verify opencode mcp list ==="
opencode mcp list 2>&1 || true

echo "=== 5. Test real MCP tool call ==="
# Test cknexus_cache_stats via direct HTTP first
echo "--- Direct HTTP test ---"
curl -s -m 10 "$MCP_URL" -X POST \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"cknexus_cache_stats","arguments":{}}}' \
  | python3 -c "import sys,json; d=json.load(sys.stdin); sc=d['result']['structuredContent']; print('cknexus_cache_stats:', 'OK' if sc.get('ok') else 'FAIL', sc)"

echo "=== 6. Test cknexus_research via direct HTTP ==="
curl -s -m 30 "$MCP_URL" -X POST \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"cknexus_research","arguments":{"query":"test query from VPS"}}}' \
  | python3 -c "import sys,json; d=json.load(sys.stdin); sc=d['result']['structuredContent']; print('cknexus_research:', 'OK' if sc.get('ok') else 'FAIL', 'truncated=' + str(sc.get('truncated')))"

echo "=== Done ==="
echo "If opencode mcp list shows cknexus, try: opencode mcp test cknexus"
echo "If protocol mismatch persists, try protocol: \"2026-07-28\" instead of \"auto\""
PYEOF
chmod +x scripts/vps_setup.sh
bash -n scripts/vps_setup.sh && echo "SYNTAX OK"