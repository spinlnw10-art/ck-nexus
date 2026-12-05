#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/evidence/evolution/discovery"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$OUT"
status=0
export CKNEXUS_SEARXNG_URL="${CKNEXUS_SEARXNG_URL:-http://127.0.0.1:8888}"
cd "$ROOT"
for query in \
  "MCP Gateway Registry open source MCP servers" \
  "open source AI agent orchestration developer tools" \
  "free open source code analysis security testing tools"
do
  slug="$(printf "%s" "$query" | tr "[:upper:]" "[:lower:]" | tr -cs "a-z0-9" "-" | sed "s/^-//;s/-$//")"
  if ! .venv/bin/python scripts/ai_tool_discovery.py --query "$query" --max-queries 4 --per-query 10 \
    > "$OUT/${STAMP}-${slug}.json"; then
    status=1
  fi
done
find "$OUT" -type f -name "*.json" -mtime +30 -delete
exit "$status"
