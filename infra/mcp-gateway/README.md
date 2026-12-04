# CK-NEXUS MCP Gateway

A stdlib-only HTTP gateway that wraps the free hosted MCP servers (Context7,
DeepWiki, Parallel, Firecrawl) behind one endpoint with a semantic cache and
fallback. Deploy on multiple free VMs and load-balance across them.

## Deploy on a free VM

### Option A — Oracle Cloud Always Free (recommended, 24/7)
1. Create an Always Free VM (Ampere A1, 2 OCPU / 12GB) — no card charge.
2. SSH in, clone the repo, run:
   ```bash
   cd ck-nexus
   python3 infra/mcp-gateway/server.py
   ```
3. Open port 8787 in the security list (or use a reverse proxy).

### Option B — redu.cloud (MCP-created VM)
Create a VM via the redu MCP, then run the same command. Always-on for 7 days
(card required after).

### Option C — Docker
```bash
docker compose -f infra/mcp-gateway/docker-compose.yml up -d
```

## Point clients at the gateways
Set `CKNEXUS_MCP_GATEWAY_URLS` to a comma-separated list:
```
CKNEXUS_MCP_GATEWAY_URLS=http://vm1:8787,http://vm2:8787,http://vm3:8787
```
The client (free_mcp_clients) round-robins and falls back automatically.

## Endpoints
- `GET /health` — status + cache stats
- `GET /tools` — supported tools
- `POST /call` — `{"tool": "...", "args": {...}}`

## Supported tools
context7_lookup, deepwiki_ask, parallel_search, firecrawl_scrape