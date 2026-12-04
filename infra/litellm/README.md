# LiteLLM proxy for CK-NEXUS

Free, OpenAI-compatible model router combining five free providers
(Groq, OpenRouter `:free`, Cerebras, Gemini, Cloudflare Workers AI) behind one
model name `ck-nexus-fast`, with automatic retry/failover.

## Run locally

```bash
cp infra/litellm/.env.example .env   # fill in the keys you want
pip install 'litellm[proxy]'
litellm --config infra/litellm/config.yaml --port 4000
```

The proxy exposes `POST /chat/completions` (OpenAI-compatible) on
`http://127.0.0.1:4000`.

## Connect from CK-NEXUS MCP

Set in the MCP server environment:

```bash
CKNEXUS_LITELLM_BASE_URL=http://127.0.0.1:4000
CKNEXUS_LITELLM_API_KEY=<LITELLM_MASTER_KEY>
```

Then call the MCP tool `cknexus_ai_chat_litellm` (added in
`creator_app/agnes/mcp_server.py`), which routes through the proxy and returns
the answer without exposing secrets.

## Notes

- Providers without keys are not usable; LiteLLM will fail over to the next.
- Cloudflare also requires `CLOUDFLARE_ACCOUNT_ID`.
- Keys never leave the runtime; nothing is committed (`.env` is gitignored).
- Oracle VM deployment: copy this folder + `.env` to the VM and run the same
  command under a process manager (systemd). No code changes needed.