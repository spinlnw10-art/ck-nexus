#!/usr/bin/env bash
# VPS setup: pull latest fix/pr449-coderabbit, fix OpenCode MCP config, test MCP tool call.
# Run on VPS as ckdev user.
# SAFETY: This script does NOT modify real OpenCode config or original repo files.
# It creates a SEPARATE test workspace and only reads from the real MCP server.
# No "opencode mcp add/remove" commands are run on real config.
# Addresses: protocol mismatch, session ID, Bearer token, config safety, cold-start race,
#            parent-directory resolution (Issue #65522), --print-logs (Issue #62902).
set -euo pipefail

REPO_DIR="${REPO_DIR:-/workspace/ck-nexus}"
BRANCH="fix/pr449-coderabbit"
MCP_URL="${MCP_URL:-http://127.0.0.1:8765/mcp}"
MCP_PROTOCOL="2025-06-18"
MCP_TOKEN="${MCP_TOKEN:-}"
TEST_HOME="${TEST_HOME:-/tmp/cknexus-opencode-test-home}"

echo "=== 1. Pull latest branch ==="
cd "$REPO_DIR"
git fetch origin
git checkout "$BRANCH"
git pull origin "$BRANCH"
echo "HEAD: $(git rev-parse --short HEAD)"

echo "=== 2. Check MCP server ==="
INIT_HEADERS=$(mktemp)
INIT_RESP=$(curl -s -m 5 -D "$INIT_HEADERS" "$MCP_URL" -X POST \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  ${MCP_TOKEN:+-H "Authorization: Bearer $MCP_TOKEN"} \
  -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"initialize\",\"params\":{\"protocolVersion\":\"$MCP_PROTOCOL\",\"capabilities\":{},\"clientInfo\":{\"name\":\"vps-setup\",\"version\":\"1.0\"}}}")
echo "$INIT_RESP" | python3 -c "import sys,json; d=json.load(sys.stdin); print('MCP init:', d.get('result',{}).get('serverInfo',{}).get('name','FAIL'), d.get('result',{}).get('serverInfo',{}).get('version',''))"

SESSION_ID=$(grep -i "mcp-session-id" "$INIT_HEADERS" | tr -d '\r' | awk '{print $2}')
echo "Session ID: ${SESSION_ID:-<none>}"
rm -f "$INIT_HEADERS"

# tools/list with session ID
TOOLS_RESP=$(curl -s -m 10 "$MCP_URL" -X POST \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  ${SESSION_ID:+-H "mcp-session-id: $SESSION_ID"} \
  ${MCP_TOKEN:+-H "Authorization: Bearer $MCP_TOKEN"} \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}')
echo "$TOOLS_RESP" | python3 -c "import sys,json; d=json.load(sys.stdin); print('Tools:', len(d['result']['tools']))"

# tools/call cknexus_cache_stats (Python-only, may not exist on Node server)
CACHE_RESP=$(curl -s -m 10 "$MCP_URL" -X POST \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  ${SESSION_ID:+-H "mcp-session-id: $SESSION_ID"} \
  ${MCP_TOKEN:+-H "Authorization: Bearer $MCP_TOKEN"} \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"cknexus_cache_stats","arguments":{}}}')
echo "$CACHE_RESP" | python3 -c "
import sys,json
try:
    d=json.load(sys.stdin)
    sc=d['result']['structuredContent']
    print('cknexus_cache_stats:', 'OK' if sc.get('ok') else 'FAIL', sc)
except Exception as e:
    print('cknexus_cache_stats: NOT FOUND (Python-only tool, not in Node MCP server)')
" 2>/dev/null || echo "cknexus_cache_stats: NOT FOUND (Python-only tool)"

echo "=== 3. Setup isolated OpenCode test environment ==="
mkdir -p "$TEST_HOME/.config/opencode"
mkdir -p "$TEST_HOME/.opencode"
export HOME="$TEST_HOME"

CONFIG="$TEST_HOME/.config/opencode/opencode.json"
cat > "$CONFIG" <<EOF
{
  "\$schema": "opencode.ai/config.json",
  "mcp": {
    "servers": {
      "cknexus": {
        "type": "remote",
        "url": "$MCP_URL",
        "oauth": false,
        "protocol": "auto",
        "disabled": false
      }
    }
  }
}
EOF
echo "Wrote global config: $CONFIG"

# NOTE: We do NOT write .opencode/opencode.json to the repo.
# The user said "ไม่แก้ไขหรือเขียนทับไฟล์เดิม" (don't modify original files).
# If you want to add project-level config, do it manually:
#   mkdir -p $REPO_DIR/.opencode
#   # then write config manually
echo "SKIPPED: Not writing .opencode/opencode.json to repo (respecting 'don't modify original files')"

echo "=== 3b. CONFIG VALIDATION: parse global config and report contents ==="
# This step parses the config file and reports exactly what's in it,
# so we can distinguish 'config not written' from 'config written but not loaded'.
echo "--- Config file path ---"
echo "  $CONFIG"
echo "--- File exists? ---"
if [ -f "$CONFIG" ]; then
  echo "  YES"
  echo "--- File size ---"
  wc -c "$CONFIG"
  echo "--- Parsed JSON ---"
  python3 - "$CONFIG" <<'PYVALIDATE'
import json, sys, os
config_path = sys.argv[1]
print(f"  Path: {config_path}")
print(f"  Exists: {os.path.exists(config_path)}")
print(f"  Size: {os.path.getsize(config_path)} bytes")
try:
    with open(config_path) as f:
        raw = f.read()
    # Strip comments (JSONC support)
    import re
    raw_clean = re.sub(r'//.*', '', raw)
    raw_clean = re.sub(r'/\*.*?\*/', '', raw_clean, flags=re.DOTALL)
    config = json.loads(raw_clean) if raw_clean.strip() else {}
    print(f"  Valid JSON: YES")
    print(f"  Top-level keys: {list(config.keys())}")
    mcp = config.get("mcp", {})
    print(f"  mcp type: {type(mcp).__name__}")
    if isinstance(mcp, dict):
        # Check v1 format (servers directly under mcp)
        v1_servers = [k for k in mcp.keys() if k != "servers"]
        if v1_servers:
            print(f"  V1 servers (directly under mcp): {v1_servers}")
        # Check v2 format (servers under mcp.servers)
        v2_servers = mcp.get("servers", {})
        if isinstance(v2_servers, dict):
            print(f"  V2 servers (under mcp.servers): {list(v2_servers.keys())}")
            for name, cfg in v2_servers.items():
                print(f"    {name}: type={cfg.get('type')}, url={cfg.get('url')}, oauth={cfg.get('oauth')}, protocol={cfg.get('protocol')}, disabled={cfg.get('disabled')}")
        if not v1_servers and not (isinstance(v2_servers, dict) and v2_servers):
            print("  WARNING: No MCP servers found in config!")
    else:
        print(f"  mcp is not a dict: {type(mcp)}")
except json.JSONDecodeError as e:
    print(f"  Valid JSON: NO - {e}")
except Exception as e:
    print(f"  Error: {e}")
PYVALIDATE
else
  echo "  NO - config file does not exist!"
fi
echo "--- Real config (for comparison) ---"
REAL_CONFIG="$HOME/.config/opencode/opencode.json"
if [ -f "$REAL_CONFIG" ]; then
  echo "  Real config exists: $REAL_CONFIG"
  python3 - "$REAL_CONFIG" <<'PYREAL'
import json, sys, os, re
config_path = sys.argv[1]
print(f"  Size: {os.path.getsize(config_path)} bytes")
try:
    with open(config_path) as f:
        raw = f.read()
    raw_clean = re.sub(r'//.*', '', raw)
    raw_clean = re.sub(r'/\*.*?\*/', '', raw_clean, flags=re.DOTALL)
    config = json.loads(raw_clean) if raw_clean.strip() else {}
    mcp = config.get("mcp", {})
    v2_servers = mcp.get("servers", {}) if isinstance(mcp, dict) else {}
    print(f"  Servers: {list(v2_servers.keys()) if isinstance(v2_servers, dict) else 'none'}")
except Exception as e:
    print(f"  Error: {e}")
PYREAL
else
  echo "  Real config does not exist: $REAL_CONFIG"
fi
echo ""

echo "=== 4. Run opencode mcp list from config directory ==="
# CRITICAL: must run from directory containing opencode.json (Issue #65522)
cd "$REPO_DIR"
for i in 1 2 3 4 5; do
  echo "--- attempt $i (cwd=$REPO_DIR) ---"
  RESULT=$(opencode mcp list 2>&1)
  echo "$RESULT"
  if echo "$RESULT" | grep -q "cknexus"; then
    echo "SUCCESS: cknexus found!"
    break
  fi
  echo "Not found yet, waiting 3s..."
  sleep 3
done

echo "=== 5. Try opencode mcp list with --print-logs (Issue #62902) ==="
cd "$REPO_DIR"
opencode mcp list --print-logs 2>&1 | head -20 || true

echo "=== 6. Query MCP API directly (Issue #55074) ==="
# GET /api/mcp returns servers even when mcp list doesn't
PORT=$(opencode --version 2>/dev/null; echo "4096")
curl -s "http://127.0.0.1:4096/api/mcp?location[directory]=$REPO_DIR" 2>/dev/null | python3 -m json.tool 2>/dev/null | head -20 || echo "API not available on port 4096"

echo "=== 7. Debug config ==="
cd "$REPO_DIR"
opencode debug config 2>&1 | head -40

echo "=== 8. SAFE: Test in isolated environment only (no real config changes) ==="
# IMPORTANT: This section does NOT modify real OpenCode config.
# It only tests in the isolated TEST_HOME environment.
cd "$REPO_DIR"
echo "Using TEST_HOME=$TEST_HOME (isolated, does not touch real config)"
echo "Real config location: ~/.config/opencode/opencode.json (NOT modified)"
echo ""
echo "To apply to real config later, manually run:"
echo "  cp $TEST_HOME/.config/opencode/opencode.json ~/.config/opencode/opencode.json"
echo "  # or use: opencode mcp add cknexus --url $MCP_URL"
echo ""
echo "--- mcp list in isolated env ---"
HOME="$TEST_HOME" opencode mcp list 2>&1 || true

echo "=== 9. Diagnostics ==="
echo "OpenCode version: $(opencode --version 2>&1)"
echo "Config (global): $CONFIG"
echo "Config (project): SKIPPED (not written to repo)"
echo "MCP URL: $MCP_URL"
echo "MCP Protocol: $MCP_PROTOCOL"
echo "Session ID: ${SESSION_ID:-<none>}"
echo "HOME: $HOME"
echo "CWD: $(pwd)"
echo ""
echo "=== Known issues ==="
echo "NOTE: MCP_TOKEN is used for HTTP tests only, NOT written to OpenCode config."
echo "OpenCode handles auth separately via its own config."
echo ""
echo "1. cknexus_cache_stats and cknexus_research are Python-only tools"
echo "   (not in Node MCP server's 25 tools). Deploy Python MCP server to VPS"
echo "   or add equivalent tools to Node MCP server."
echo "2. OpenCode v2.4.4 may have cold-start race (Issue #54192, #63053)"
echo "   Run 'opencode mcp list' multiple times from the project directory."
echo "3. OpenCode v2.4.4 ignores parent directory configs (Issue #65522)"
echo "   Must run from directory containing opencode.json."
echo "4. Protocol: server uses 2025-06-18."
echo "5. Use 'opencode mcp list --print-logs' for cold-start diagnostics."
echo "6. Use GET /api/mcp for direct server status."
echo ""
echo "=== Done ==="
