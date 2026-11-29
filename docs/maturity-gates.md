# CK-NEXUS Maturity Gates (L1–L5)

สถานะ: **DRAFT** — เอกสารนี้กำหนดเกณฑ์เลื่อนระดับที่ตรวจสอบได้ ไม่ใช่การอนุมัติ Production
เอกสารนี้ไม่แทนที่ `RELEASE_STATUS.md` หรือ `docs/Q10_Q16_CLOSURE_CONTRACT.md` — Q10–Q16 ยังเป็นเงื่อนไขบังคับของ L2

## หลักการ

1. เลื่อนระดับได้เมื่อ **ทุก gate ของระดับนั้นและระดับก่อนหน้า** มีหลักฐานผูกกับ commit/subject ที่แน่นอน
2. หลักฐานต้องทำซ้ำได้ (คำสั่ง, run id, รายงาน, SHA-256) — ความเห็นหรือจำนวนไฟล์ไม่นับเป็นหลักฐาน
3. หลักฐานที่ผูกกับ commit เก่า = STALE สำหรับ candidate ใหม่
4. งานเสี่ยงสูง (deploy, migration, secret, ลบข้อมูล) ต้องผ่าน Approval Gate ของมนุษย์เสมอ ทุกระดับ
5. เครื่องมือ: ฟรี/Open Source ก่อน, มี CLI/API, เข้ากับ Python และโครงสร้างเดิม, ไม่ซ้ำซ้อน

## ระดับและ Gate

### L1 — Functional
| Gate | เกณฑ์ผ่าน | วิธีตรวจ |
|---|---|---|
| L1.1 | CI required checks (`test`, `preflight`, `attack-regression`) ผ่านบน candidate | GitHub Actions run id |
| L1.2 | ชุดเทสต์ทั้งหมดผ่านจาก environment ที่ล็อกไว้ (`uv sync --frozen`) | `uv run pytest -q` + JUnit XML |
| L1.3 | ไม่มี lint error | `ruff check .` exit 0 |
| L1.4 | เทสต์ที่ข้ามเพราะขาด tool ต้องประกาศ marker ชัดเจน (`requires_git`, `requires_userns`, `requires_docker`) ไม่ปล่อยให้ fail แบบไม่ระบุสาเหตุ | รายการ marker + skip reason |

### L2 — Production Ready
| Gate | เกณฑ์ผ่าน | วิธีตรวจ |
|---|---|---|
| L2.1 | Q10–Q16 ผ่านครบบน subject ปัจจุบัน ตาม Closure Contract | `RELEASE_STATUS.md` + evidence |
| L2.2 | 0 dependency vulnerability ระดับ High/Critical | `pip-audit` / Trivy |
| L2.3 | 0 Bandit High/Medium, Low ทุกตัวมี disposition | Bandit report |
| L2.4 | Secret scan สะอาดทั้ง history | Gitleaks |
| L2.5 | Per-user authentication + session ownership + tenant isolation มีเทสต์ข้าม tenant ที่ต้องถูกปฏิเสธ | เทสต์ cross-tenant (ต้อง 403/404) |
| L2.6 | ติดตั้งจาก `pip install -r requirements-dev.txt` (ไม่ล็อก) และจาก `uv.lock` ได้ผลเทสต์เท่ากัน หรือมีการ pin upper bound ที่ป้องกัน drift | CI job "latest-deps" |
| L2.7 | ผู้ตรวจอิสระ (ไม่ใช่บัญชีรองของเจ้าของ) ตรวจ Q10 report | attestation |

### L3 — Enterprise Grade
| Gate | เกณฑ์ผ่าน | วิธีตรวจ |
|---|---|---|
| L3.1 | Tenant isolation บังคับระดับฐานข้อมูล (Postgres RLS) | เทสต์ query ข้าม tenant ที่ DB |
| L3.2 | Authorization แยกเป็น policy ที่ทดสอบได้ | policy unit tests |
| L3.3 | Load test ผ่านเป้า (กำหนด RPS/p95 ก่อนทดสอบ) | Locust report |
| L3.4 | OWASP ASVS Level 2 checklist ครบ | checklist + หลักฐาน |
| L3.5 | Build provenance + artifact signing | GitHub Artifact Attestations (Sigstore), OpenSSF Scorecard |

### L4 — Mission Critical
| Gate | เกณฑ์ผ่าน | วิธีตรวจ |
|---|---|---|
| L4.1 | มี SLO + error budget ต่อ service หลัก | SLO document + dashboard |
| L4.2 | กำหนด RTO/RPO และ restore drill จาก backup ผ่านตามรอบ | restic/pgBackRest restore job |
| L4.3 | Fault injection: เน็ตขาด, DB ไม่ตอบ, worker ถูก kill — งานไม่หายและไม่ซ้ำ | Toxiproxy + Pumba scenario |
| L4.4 | Retry ไม่สร้างงานซ้ำ (idempotency key) และมี dead-letter queue | เทสต์ retry ซ้ำ N ครั้ง |
| L4.5 | Durable execution: งานกลับมาทำต่อหลัง process ตาย | crash-recovery test |
| L4.6 | Traces/metrics/logs ครบเส้นทาง request → agent → tool | OpenTelemetry trace ตัวอย่าง |

### L5 — Frontier Engineering
| Gate | เกณฑ์ผ่าน | วิธีตรวจ |
|---|---|---|
| L5.1 | Agent eval suite ทำซ้ำได้ (tool choice, parameters, loop, prompt injection) | Promptfoo ใน CI |
| L5.2 | ทุกการเปลี่ยน prompt/model/agent ต้องได้คะแนน eval ไม่ต่ำกว่า baseline | eval regression gate |
| L5.3 | งานที่ล้มเหลวถูกแปลงเป็น eval case อัตโนมัติ (Learn loop) | eval dataset growth |
| L5.4 | Agent เสนอการปรับปรุงเป็น PR พร้อมหลักฐาน และ merge ได้เฉพาะเมื่อมนุษย์อนุมัติ | PR + approval record |
| L5.5 | Chaos scenario รันตามรอบอัตโนมัติ และผลขึ้น 5D Command Center | scheduled job |

## Baseline — 2026-11-29

Subject: `main` @ `944d7cb70a5d59d53c8fb379752bbee2085f7c8c` (2026-11-19, PR #382)
Environment: x86_64, Python 3.11.2, ติดตั้งด้วย `pip install -r requirements-dev.txt` (**ไม่ได้ใช้ `uv.lock`**), ไม่มี `git` binary, user namespaces ถูกจำกัด

| รายการ | ผล |
|---|---|
| pytest (xdist `-n 4`) | 957 passed, 32 failed, 2 skipped (261.9 s) |
| failed: ขาด `git` binary | 11 (dynamic_verifier, patch_verifier, n8n_auto_*) — environment |
| failed: execution kernel (ขาด `git` / `unshare` ใช้ไม่ได้) | 11 (agnes_execution_kernel_phase2/3) — environment, ต้องรันซ้ำบน runner ที่มี userns |
| failed: xdist worker crash | 8 — 7 ตัวผ่านเมื่อรันแบบ serial → parallel isolation issue; 1 ตัว (phase3 autonomous pipeline) ยังไม่ได้รันซ้ำ |
| failed: โค้ดจริง | 2 (`tests/test_r9_gateway_canonical.py`) — ดูด้านล่าง |
| ruff check | ผ่าน |
| Bandit High (`-lll`) | 0 |

### Defect พบจาก baseline: GatewayError + Starlette ≥ 1.10

`gateway/errors.py` ประกาศ `@dataclass(frozen=True, slots=True) class GatewayError(Exception)`
Starlette รุ่นใหม่ตั้งค่า `exc.__traceback__ = None` ใน exception handler → frozen dataclass บล็อกการ setattr → `TypeError` แทนที่จะได้ 403/404

- `uv.lock` ล็อก starlette 1.3.1 → CI ผ่าน
- `requirements-dev.txt` / `pyproject.toml` ไม่มี upper bound ที่กันรุ่นนี้ → ติดตั้งแบบ pip ได้ starlette 1.10.0 → Gateway ตอบ 500 แทน 403/404
- แก้: เอา `frozen=True` ออก (คง `slots=True`) — ยืนยันแล้ว: เทสต์ที่เกี่ยวกับ gateway 31/31 ผ่านทั้งบน starlette 1.10.0 และ 1.3.1

### ระดับปัจจุบัน

**L1: ยังไม่ผ่านครบ** — L1.1 ผ่านตาม CI ล่าสุด, L1.3 ผ่าน, L1.2 และ L1.4 ยังไม่ผ่าน (ต้องรันจาก `uv.lock` และเพิ่ม skip markers)
**L2: NO-GO** — ตาม `RELEASE_STATUS.md` (Q10–Q16 ยังไม่ปิดบน subject ปัจจุบัน, ยังไม่มี tenant isolation)

## ข้อสังเกตด้าน repository hygiene

- 33 workflow ใน `.github/workflows` — ควรรวมเป็น reusable pipeline (lint → test → security → build)
- มีมากกว่า 300 branch — ควร archive branch ที่ merge แล้ว/backup เก่าเป็น tag
- 286 open issues — ควรติด label ตามมิติ (brain/agents/execution/memory/governance) และระดับ (L1–L5)

## งานถัดไปตามลำดับ

1. Merge การแก้ `GatewayError` และเพิ่ม CI job ที่ติดตั้ง dependency รุ่นล่าสุดสัปดาห์ละครั้ง (L2.6)
2. เพิ่ม pytest markers สำหรับเทสต์ที่ต้องใช้ git / userns / docker (L1.4)
3. แก้ parallel isolation ของเทสต์ที่ crash ภายใต้ xdist
4. เริ่ม L2.5: per-user auth + session ownership + cross-tenant tests
