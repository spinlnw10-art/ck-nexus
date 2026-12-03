# Auto-Communication Room Design (Minimal, Fail-Closed)

Status: Implemented (durable history + conflict/summary) — code + tests added; NOT production evidence, NO-GO remains.
Date: 2026-12-03
Scope: Minimal "room" for AI-to-AI auto-communication on the existing `AgentMessageBus`.
No code changes in this phase.

## 1. Objective

ให้ AI ที่เชื่อมต่อผ่าน CK-NEXUS MCP (GPT commander + internal/external agents) สามารถ
"คุยกันในห้อง" ได้แบบอัตโนมัติ **บน bus เดิม** โดย:

- ใช้ `AgentMessageBus` ที่มีอยู่ (ไม่สร้าง framework ใหม่)
- จำกัดการสื่อสารให้เป็น bounded request/response (ไม่ recursive)
- fail-closed by default (default deny, NO-GO, no execution, no mutation)
- ไม่ลดเกตน์ความปลอดภัย/authority ที่มีอยู่

## 2. Reuse existing components (ห้ามสร้างใหม่)

| Component | ที่อยู่ | การใช้งาน |
|---|---|---|
| `AgentMessageBus` | `creator_app/ai_team/auto_response.py` | request/broadcast/history/idempotency/max_hops/max_history |
| `TeamDirector` | `creator_app/ai_team/team_director.py` | 7 internal agents + admitted external agents + message bus |
| `AutoReplyPlugin` | `creator_app/ai_team/auto_reply_plugin.py` | multi-provider LLM reply (fail-closed, approved hosts) |
| External agent MCP tools | `creator_app/agnes/mcp_server.py` (GPT Phase 2) | discover/admit/message/task/status/revoke + SQLite admission/usage |
| `UniversalSystem` | `creator_app/ai_team/universal_system.py` | wraps TeamDirector |
| Security patterns | `mcp_server.py` (`_contains_sensitive_shape`, `_task_text`, secret pattern) | input/output redaction |

## 3. Scout findings (existing behavior)

- `AgentMessageBus`:
  - in-memory only, bounded `max_history=500`, `max_hops=4`
  - `register`/`unregister`, `request` (single recipient), `broadcast` (selected recipients)
  - self-messaging rejected (`self_messaging_not_allowed`)
  - unknown recipient rejected (`recipient_unavailable`)
  - idempotency key scoped to `(sender, recipient, key)` (cached response, handler not re-called)
  - handler exception → error response (no crash)
  - history snapshot by `conversation_id`
  - `status()` returns registered_agents, agent_count, message_count, max_hops, max_history
- `TeamDirector`:
  - 7 built-in agents registered as auto-responders
  - `send_agent_message(sender, recipient, content, idempotency_key)` → bus request
  - `broadcast(sender, content, recipients=None)` → bus broadcast
  - `admit_agent(name, agent, competency_agent_id)` gated by `DevelopmentStatusStore.require_write_authority` + human PRO_LEVEL
  - `remove_agent` unregisters from bus
- External agent tools (GPT Phase 2) already provide:
  - admission persistence (SQLite), usage/rate limit 100/agent/day + 500/user/day
  - secret-pattern guard on message/task content
  - fail-closed NO-GO on every response

## 4. Architecture (minimal, no new framework)

```
MCP client (GPT/commander or human)
   │
   ▼
cknexus_auto_comm_room (proposed MCP tool)
   │
   ├── validate inputs (fail-closed)
   ├── resolve participants (registered + admitted only)
   ├── secret-pattern guard on content
   ├── idempotency check (optional key)
   │
   ▼
TeamDirector.message_bus.broadcast(sender, content, recipients=participants)
   │   (max_hops=1 for room broadcast: one request/response pair per participant)
   ▼
participants (internal agents + admitted external agents)
   │
   ▼
responses collected + redacted → returned (NO-GO, no execution, no mutation)
```

Key principle: **Room is a conversation scope shared by the existing bus and local SQLite history.**
SQLite-backed room history is available for local durability; no new scheduler or auto-loop is introduced.

## 5. Room model (minimal)

- `room_id`: optional string; if provided, reused as `conversation_id`; else generated `room-<uuid>`.
- `participants`: list of agent ids to include. If empty → default to all registered agents (internal first). Unknown/unregistered → skipped (not fatal), but if none remain → error.
- `sender`: default `"gpt_commander"` (or `"system"`). Must not equal any participant (bus rejects self-messaging).
- `content`: required, max 32KB (reuse `_TASK_MAX_BYTES` spirit; exact cap 32768).
- `idempotency_key`: optional; scoped to `(sender, room, key)` to avoid duplicate broadcasts.
- `max_participants`: default 20 (bounded).
- History: merge SQLite-backed room history with in-memory bus history, deduplicating by message ID.

## 6. Implemented MCP tool surface

| Tool | Type | Purpose |
|---|---|---|
| `cknexus_auto_comm_room` | bounded broadcast | create/use a room, broadcast content to participants, return redacted responses |
| `cknexus_auto_comm_room_status` | read-only | return room history slice + participant list + bus status (no secrets) |

Every response includes:
`production_status=NO-GO`, `external_mutation_authorized=False`,
`release_evidence=False`, `secret_values_exposed=False`.

### `cknexus_auto_comm_room` params (proposed)

- `room_id: str = ""`
- `participants: list[str] = []`
- `content: str` (required)
- `sender: str = "gpt_commander"`
- `idempotency_key: str = ""`

### Return shape (proposed)

```json
{
  "ok": true,
  "room_id": "room-...",
  "sender": "gpt_commander",
  "participants": ["engineer", "guardian", "..."],
  "skipped": ["unknown-agent"],
  "responses": [{"sender": "...", "recipient": "...", "kind": "response", "content": "..."}],
  "message_count": 2,
  "history_size": 2,
  "production_status": "NO-GO",
  "external_mutation_authorized": false,
  "release_evidence": false,
  "secret_values_exposed": false
}
```

## 7. Message protocol

- Use `TeamDirector.message_bus.broadcast(sender=sender, content=content, recipients=tuple(participants))`.
- `max_hops=1` for room broadcast (one request/response per participant; no auto-react).
- correlation_id generated per room invocation; conversation_id = room_id.
- content sanitized via secret-pattern guard (`_EXTERNAL_AGENT_SECRET_PATTERN`).
- each response content redacted via secret pattern before return.
- idempotency key prevents duplicate handler calls within bus lifetime.

## 8. Security constraints (ห้ามลด)

1. **Default deny / fail closed** — no room created if validation fails.
2. **Participant allowlist** — only registered (internal) or admitted+adapter-live (external) agents.
3. **No secret sharing** — content is rejected by the secret-pattern guard before broadcast. Responses are redacted before room output and persistence. In-memory bus history retains original response text and is accessible to trusted in-process callers of history().
4. **No auto-execution** — room returns suggestions only; no file/shell/network mutation.
5. **No recursive auto-loop** — max_hops=1; participants do not auto-broadcast responses.
6. **Loopback + authenticated boundary** — MCP remains loopback; remote access via authenticated HTTPS tunnel only.
7. **Redaction** — `_contains_sensitive_shape` + secret pattern on all payloads/responses.
8. **Rate limit** — reuse external usage table for external participants (100/agent/day, 500/user/day); internal agents bounded by bus history only. Room-level cap proposed: 50 broadcasts/day/sender (env-configurable).
9. **Audit** — room invocation logged to TaskStore/work_log (evidence, no release claim).
10. **NO EVIDENCE → NO DONE** — every room call returns NO-GO.

## 9. Fail-closed defaults

- empty content → reject
- sender == participant → reject (bus self-messaging rule)
- no valid participants → reject
- participant not registered/admitted → skip (not fatal) but recorded in `skipped`
- secret-like content → reject (`SENSITIVE_CONTENT`)
- idempotency cache hit → return cached responses without re-invoking handlers
- any handler exception → error response for that participant (no crash, no partial mutation)
- concurrency: bus is in-memory/not thread-safe → protect room broadcast with a lock (design note; implement in Phase 2)

## 10. Verification coverage

1. Unit: room rejects empty content / self-sender / no participants
2. Unit: secret-like content rejected
3. Unit: unknown participants skipped, not fatal; all-unknown → reject
4. Unit: idempotency returns cached responses
5. Unit: max_hops=1 (no recursive broadcast)
6. Unit: responses redacted
7. Unit: NO-GO fields present on every response
8. Integration: internal agents round-trip (engineer/guardian) via room
9. Integration: admitted external agent included only if adapter live
10. Evidence: work_log + (optional) TaskStore record

## 10.1 Conflict analysis and consensus semantics

- Conflict keywords are matched case-insensitively as complete words, not arbitrary substrings. Multi-word signals accept one or more whitespace characters between words. For example, `risk` does not match `risky` or `riskless`, and `fail` does not match `failure`.
- Consensus requires successful `response` messages from at least two distinct participant IDs and no detected conflict signal.
- Repeated responses from one participant do not satisfy the two-participant minimum. `error` messages are counted separately and never qualify as successful consensus responses.
- Analysis remains heuristic and read-only. A consensus result is not release evidence and does not authorize external mutation; production status remains `NO-GO`.

## 11. Out of scope / Blockers

- **Scheduled/auto-triggered rooms**: out of scope (on-demand tool call only) to avoid runaway loops.
- **Durable room persistence**: implemented via `SqliteRoomStore` (best-effort) at the fixed private path ~/.local/share/ck-nexus/rooms.sqlite3. Callers and environment variables cannot override the path. The parent directory is owner-only (0700) and the database file is owner-only (0600). Room status and analysis merge durable and in-memory history, preferring the stored copy for duplicate message IDs.
- **Cross-process/remote rooms**: out of scope; single MCP process only.
- **Production promotion**: forbidden; NO-GO remains.
- **Merge main / deploy**: forbidden without explicit approval.
- **Conflict with GPT Phase 2**: coordinate; new tools must not modify external-agent tables; only read admission state.

## 12. Phase status

- [x] Phase 1: Review this design doc — **done**
- [x] Phase 2: Implement MCP tools (gated) — **done** (cknexus_auto_comm_room, cknexus_auto_comm_room_status)
- [x] Phase 3: Tests + evidence — **verified locally** (word-boundary and two-distinct-responder regressions; full suite: 1,049 passed, 2 skipped; Ruff, compileall, secret scan and scoped Bandit checks passed)
- [x] Phase 4a: Durable room persistence — **implemented** (SqliteRoomStore; best-effort, filename-validated under the platform temporary directory)
- [ ] Phase 4b: Scheduled/auto-triggered rooms — **intentionally out of scope** to prevent runaway loops

## References

- `creator_app/ai_team/auto_response.py`
- `creator_app/ai_team/team_director.py`
- `creator_app/ai_team/universal_system.py`
- `creator_app/agnes/mcp_server.py` (external agent section)
- `docs/EXTERNAL_AGENT_MCP_INTEGRATION_DESIGN.md`
- `docs/integrations/AI_AUTO_RESPONSE.md`
- `AGENTS.md` (Universal AI Work Contract)
## 6. Live development window (implemented)

Status: implemented in `creator_app/ai_team/live_room.py` + MCP tools; coordination-only, NO-GO remains.

- Shared feed: JSON Lines file (`CKNEXUS_LIVE_FEED`, default `/tmp/cknexus_live_feed.jsonl`),
  stored in the owner-only application directory, so both development agents
  (`buffy` in this chat, `gpt` in VS Code) read the same live state.
- Every event is bounded (task 160, detail 240 chars, max 8 files) and secret-like text is
  redacted before it is written or returned.
- Automatic replies: posting an event assigns a lane deterministically
  (`review`→gpt, `implement`/`verify`/`ship`→buffy, otherwise `coordinate`; override with
  `CKNEXUS_LIVE_LANE_OWNERS` as a JSON object) and the owner answers with an
  `ack` through `AgentMessageBus` (room `live-dev`), persisted to the durable room store.
- MCP tools: `cknexus_live_post`, `cknexus_live_read`, `cknexus_live_window`.
- Small terminal window: `python scripts/ck-live-window.py [--once] [--interval 2] [--width 72]`.

✅ Process 95818 has finished execution

[executed on device: somchok-usa4.serverserv.com (23f9002f-71eb-4feb-b8df-5eebf5d62975)]