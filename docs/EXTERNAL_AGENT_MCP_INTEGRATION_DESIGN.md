# External Agent MCP Integration Design (GPT as Commander)

Status: Draft / Design only — NOT implementation, NOT production evidence.
Date: 2026-12-03
Selected option: A (GPT is commander/orchestrator; external agents are governed workers).

## 1. Objective

เชื่อม "free external development agents" (จาก registry ที่มีอยู่) เข้ากับ CK-NEXUS MCP
เพื่อให้ GPT (ที่เชื่อมต่ออยู่) ทำหน้าที่เป็น **commander/orchestrator** ที่สามารถ:

- ค้นหาและเลือก agent ที่เหมาะสมกับงาน
- ส่งคำสั่ง (task) ไปยัง agent ผ่าน MCP
- รับผลลัพธ์/สถานะกลับมา
- คุยกับ agent (peer message) ผ่าน message bus

โดย **ไม่ให้ agent กลายเป็น authority** และ **ไม่ลดเกตน์ความปลอดภัย**

## 2. Reuse existing components (ห้ามสร้าง framework ใหม่)

| Component | ที่อยู่ | การใช้งาน |
|---|---|---|
| Dev assistant registry | `creator_app/dev_assistants/registry.py` | รายการ agent ที่อนุมัติแล้ว (OpenCode, Gemini CLI, Claude Code, Cline, Aider, OpenHands, goose, mini-swe-agent, Ollama, ...) |
| DevAssistantFabric | `creator_app/dev_assistants/orchestrator.py` | discovery + routing |
| DevExecutionContract | `creator_app/dev_assistants/execution.py` | สร้าง execution plan (fail-closed, ไม่รันจริง) |
| TeamDirector | `creator_app/ai_team/team_director.py` | `admit_agent()` + competency gate + message bus |
| AutoReplyPlugin | `creator_app/ai_team/auto_reply_plugin.py` | Multi-provider free LLM (17 providers) |
| OpenCode control bridge | `integrations/opencode-control-bridge/` | Pattern: ChatGPT ↔ external tool ผ่าน MCP (redaction, loopback, tunnel) |
| agnes MCP server | `creator_app/agnes/mcp_server.py` | MCP tool surface ที่มีอยู่ |
| TaskStore / ControlPlane | `creator_app/control_plane/` | durable task queue + lease + checkpoint |

## 3. Architecture (GPT as Commander)

```
ChatGPT (commander)
   │  (authenticated HTTPS MCP tunnel)
   ▼
CK-NEXUS MCP (agnes, loopback + tunnel)
   │
   ├── cknexus_external_agent_discover   (read-only, registry)
   ├── cknexus_external_agent_admit      (gated: competency + human PRO_LEVEL)
   ├── cknexus_external_agent_message    (peer message via TeamDirector bus)
   ├── cknexus_external_agent_task       (enqueue task → TaskStore, NOT execute)
   ├── cknexus_external_agent_status     (read-only status)
   │
   ▼
TeamDirector (admission gate) ──► message bus ──► admitted agents
   │
   ▼
DevExecutionContract (plan only, never execute)
   │
   ▼
TaskStore (durable queue, lease, checkpoint, evidence)
```

**GPT เป็น commander**: GPT เรียก MCP tools เพื่อ dispatch/status/collect ผล
**Agent เป็น worker**: agent ไม่มี authority; ทุก execution ต้องผ่าน TaskStore + worker + verifier
**CK-NEXUS ยังเป็น authority**: Policy Kernel ตัดสิน, Execution Gateway รัน, Verifier ตรวจ

## 4. Security constraints (ห้ามลด)

1. **Default deny / fail closed** — agent ไม่ถูก admit อัตโนมัติ
2. **Competency gate** — `DevelopmentStatusStore.require_write_authority` + human-confirmed PRO_LEVEL
3. **No secret sharing** — provider keys อยู่ใน env เท่านั้น; bridge redact token patterns
4. **Loopback-only + authenticated HTTPS boundary** — ห้ามเปิด raw port สาธารณะ
5. **Plan ≠ execution** — execution plan ไม่รัน assistant
6. **Redaction** — ทุก response ผ่าน secret-shape filter (`_contains_sensitive_shape`)
7. **Rate limit / budget cap** — ต่อ agent, ต่อ user, ต่อวัน (free tier limits)
8. **Allowlist hosts** — external agent endpoint ต้องอยู่ใน approved host list
9. **Audit log** — ทุก admission/message/task ถูก log ลง TaskStore/work_log
10. **NO EVIDENCE → NO DONE** — ทุกการเชื่อมต้องมี evidence + canary

## 5. Admission flow (fail-closed)

```
GPT calls cknexus_external_agent_admit(name, competency_agent_id)
  │
  ▼
TeamDirector.admit_agent(name, agent, competency_agent_id)
  │
  ├── DevelopmentStatusStore.require_write_authority(competency_agent_id)
  │     ├── KeyError → reject (competency_assessment_missing)
  │     └── PermissionError → reject (pro_level_write_authority_required)
  │
  ├── (pass) → self.agents[name] = agent
  │            _register_auto_responder(name, agent)
  │            record_agent_admission(admitted=True)
  │
  └── (fail) → record_agent_admission(admitted=False, reason=...)
                raise PermissionError
```

**Human gate**: competency_agent_id ต้องได้รับ human-confirmed PRO_LEVEL ก่อน (ไม่ auto)

## 6. Proposed MCP tool surface (Phase 2)

| Tool | ประเภท | หน้าที่ |
|---|---|---|
| `cknexus_external_agent_discover` | read-only | list approved agents + capabilities (reuse fabric.discover) |
| `cknexus_external_agent_admit` | gated write | admit agent (competency + human PRO_LEVEL) |
| `cknexus_external_agent_message` | peer message | send message via TeamDirector bus, return response |
| `cknexus_external_agent_task` | enqueue only | enqueue task → TaskStore (NOT execute) |
| `cknexus_external_agent_status` | read-only | status of admitted agents |
| `cknexus_external_agent_revoke` | gated write | revoke admission (human approval required) |

ทุก tool คืน `production_status=NO-GO`, `external_mutation_authorized=False`, `release_evidence=False`

## 7. Message protocol

- ใช้ `TeamDirector.send_agent_message(sender, recipient, content, idempotency_key)`
- correlation_id สำหรับ trace
- content ถูก sanitize (no credential-shaped fields)
- response ถูก redact (secret patterns)
- idempotency_key ป้องกัน duplicate

## 8. Rate limit / Budget cap

| ระดับ | ค่า (เสนอ) |
|---|---|
| ต่อ agent ต่อวัน | 100 messages |
| ต่อ user ต่อวัน | 500 messages |
| ต่อ task | max 32KB payload |
| Free tier inference | ใช้ LlmKeyPool (มีอยู่) + cost_class="verified_free" only |
| Hosted provider | opt-in เท่านั้น (CKNEXUS_PROVIDER_ALLOW_CLOUD=true) |

## 9. Verification plan (Phase 4)

1. Unit tests: admission denied by default (no competency)
2. Unit tests: no secret leak in responses
3. Unit tests: message round-trip (sender→recipient→response)
4. Unit tests: task enqueue only (no execution)
5. Integration test: GPT command → MCP → agent → response (canary)
6. Evidence: work_log + task_store records

## 10. Out of scope / Blockers

- **"ไม่จำกัด" (unlimited)**: ไม่สามารถทำได้อย่างปลอดภัย; ใช้ rate limit + budget cap แทน
- **Agent ใหม่**: ถ้าต้องการ agent ที่ไม่อยู่ใน registry ต้องให้ upstream + license + free-entry path + review
- **Production promotion**: ห้าม; ยังคง NO-GO
- **Merge main**: ห้ามโดยไม่ได้รับอนุมัติ
- **Human approval**: competency gate ต้องมี human-confirmed PRO_LEVEL (ไม่ auto)

## 11. Next steps (รอ authorization)

- [ ] Phase 1: Review design doc (this file) — **ทำแล้ว**
- [ ] Phase 2: Implement MCP tools (gated) — **รอ authorization**
- [ ] Phase 3: ChatGPT bridge (reuse OpenCode pattern) — **รอ authorization**
- [ ] Phase 4: Tests + evidence — **รอ authorization**

## References

- `creator_app/dev_assistants/registry.py`
- `creator_app/ai_team/team_director.py`
- `integrations/opencode-control-bridge/README.md`
- `creator_app/agnes/mcp_server.py`
- `docs/CK_NEXUS_GOVERNED_DEVELOPMENT_SYSTEM.md`
- `AGENTS.md` (Universal AI Work Contract)