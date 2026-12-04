#!/usr/bin/env bash
# VPS setup: pull latest fix/pr449-coderabbit, fix OpenCode MCP config, test MCP tool call.
# Run on VPS as ckdev user. Does NOT modify original repo files.
# Handles OpenCode cold-start race (issue #54192, #63053).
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

echo "=== 3. Remove old config and use opencode mcp add ==="
# Clean up any existing cknexus entry first (v1 and v2 formats)
CONFIG="$HOME/.config/opencode/opencode.json"
if [ -f "$CONFIG" ]; then
  cp "$CONFIG" "${CONFIG}.bak.$(date +%s)"
  python3 - "$CONFIG" <<'PYEOF'
import json, sys, re

config_path = sys.argv[1]
try:
    with open(config_path) as f:
        raw = f.read()
    raw_clean = re.sub(r'//.*', '', raw)
    raw_clean = re.sub(r'/\*.*?\*/', '', raw_clean, flags=re.DOTALL)
    config = json.loads(raw_clean) if raw_clean.strip() else {}
except (json.JSONDecodeError, FileNotFoundError):
    config = {}

# Remove cknexus from both v1 and v2 locations
mcp = config.get("mcp", {})
if isinstance(mcp, dict):
    mcp.pop("cknexus", None)
    servers = mcp.get("servers", {})
    if isinstance(servers, dict):
        servers.pop("cknexus", None)
    config["mcp"] = mcp

with open(config_path, "w") as f:
    json.dump(config, f, indent=2)
    f.write("\n")
print("Cleaned old cknexus entries")
PYEOF
fi

echo "=== 4. Add cknexus via opencode mcp add (recommended method) ==="
opencode mcp add cknexus --url "$MCP_URL" 2>&1 || true
echo "Waiting for registration..."
sleep 3

echo "=== 5. Fix config: add oauth:false and protocol:auto ==="
python3 - "$CONFIG" "$MCP_URL" <<'PYEOF'
import json, sys, re

config_path = sys.argv[1]
mcp_url = sys.argv[2]

try:
    with open(config_path) as f:
        raw = f.read()
    raw_clean = re.sub(r'//.*', '', raw)
    raw_clean = re.sub(r'/\*.*?\*/', '', raw_clean, flags=re.DOTALL)
    config = json.loads(raw_clean) if raw_clean.strip() else {}
except (json.JSONDecodeError, FileNotFoundError):
    config = {}

config.setdefault("$schema", "opencode.ai/config.json")
config.setdefault("mcp", {}).setdefault("servers", {})

# Ensure cknexus entry with all required fields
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
print(json.dumps(config["mcp"]["servers"]["cknexus"], indent=2))
PYEOF

echo "=== 6. Verify config ==="
echo "Config file: $CONFIG"
cat "$CONFIG"

echo "=== 7. Also write project-level config as fallback ==="
PROJECT_CONFIG="$REPO_DIR/.opencode/opencode.json"
mkdir -p "$REPO_DIR/.opencode"
python3 - "$PROJECT_CONFIG" "$MCP_URL" <<'PYEOF'
import json, sys
config_path = sys.argv[1]
mcp_url = sys.argv[2]
config = {
    "$schema": "opencode.ai/config.json",
    "mcp": {
        "servers": {
            "cknexus": {
                "type": "remote",
                "url": mcp_url,
                "oauth": False,
                "protocol": "auto",
                "disabled": False,
            }
        }
    }
}
with open(config_path, "w") as f:
    json.dump(config, f, indent=2)
    f.write("\n")
print(f"Wrote {config_path}")
PYEOF

echo "=== 8. Handle cold-start race: run mcp list multiple times ==="
for i in 1 2 3 4 5; do
  echo "--- attempt $i ---"
  RESULT=$(opencode mcp list 2>&1)
  echo "$RESULT"
  if echo "$RESULT" | grep -q "cknexus"; then
    echo "SUCCESS: cknexus found!"
    break
  fi
  echo "Not found yet, waiting 3s..."
  sleep 3
done

echo "=== 9. Test direct HTTP: cknexus_cache_stats ==="
curl -s -m 10 "$MCP_URL" -X POST \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"cknexus_cache_stats","arguments":{}}}' \
  | python3 -c "import sys,json; d=json.load(sys.stdin); sc=d['result']['structuredContent']; print('cknexus_cache_stats:', 'OK' if sc.get('ok') else 'FAIL', sc)"

echo "=== 10. Test direct HTTP: cknexus_research ==="
curl -s -m 30 "$MCP_URL" -X POST \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"cknexus_research","arguments":{"query":"test from VPS"}}}' \
  | python3 -c "import sys,json; d=json.load(sys.stdin); sc=d['result']['structuredContent']; print('cknexus_research:', 'OK' if sc.get('ok') else 'FAIL', 'truncated=' + str(sc.get('truncated')))"

echo "=== 11. Test tools/list count ==="
curl -s -m 10 "$MCP_URL" -X POST \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":4,"method":"tools/list","params":{}}' \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print('Tools:', len(d['result']['tools']))"

echo "=== Done ==="
echo "If opencode mcp list still shows nothing after 5 attempts:"
echo "  1. Check: opencode debug config (look for mcp.servers.cknexus)"
echo "  2. Try project-level config: $REPO_DIR/.opencode/opencode.json"
echo "  3. Try protocol: '2026-07-28' instead of 'auto'"
echo "  4. Check if OpenCode service needs restart"
echo "  5. Try: opencode mcp remove cknexus && opencode mcp add cknexus --url $MCP_URL"
