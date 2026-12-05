# CK-NEXUS — Agent Operating Summary

## Authority
- GPT/LLM proposes; Policy Kernel decides; Execution Gateway executes; Verifier checks; Evidence Engine records.
- NO EVIDENCE -> NO DONE. Design/implementation/execution/verification/production are distinct states.
- Default deny; fail closed on identity, policy, approval, or audit failure.
- Never weaken tests, CI, release gates, branch protection, or security controls.

## Repository
- Python >=3.11. Entry points: `main.py`, `creator_app/agnes/mcp_server.py` (MCP on 127.0.0.1:8765).
- Tests: `tests/` (pytest, asyncio_mode=auto). CI: `.github/workflows/ci.yml`, `skylos.yml`.
- Config: `pyproject.toml` (ruff, bandit, pytest, skylos excludes).

## Conventions
- Secrets only via env (never committed). Approved provider hosts enforced in `auto_reply_plugin.py`.
- MCP tools are read-only by default; mutations require explicit opt-in + approval.
- Skills live in `.agents/skills/<name>/` (SKILL.md + EVAL.yaml). Keep AGENTS.md short.

## Roles (Agnes)
- Director: plan (Plan-and-Execute, DAG). Engineer: act (ReAct + MCP). Researcher: isolate in subagent, return summary only.
- Guardian/Verifier: independent critic (rubric), never self-approve. Connector: MCP standard, watch prompt injection.

## Memory
- Working state + long-term (SQLite/Turso) + Markdown wiki. TTL on stale entries.

## Skills
See `.agents/skills/` — each has SKILL.md (instructions) and EVAL.yaml (success criteria). Load only relevant skills.