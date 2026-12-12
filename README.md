# CK-NEXUS

**Governed Autonomous AI Operating System** — a self-hosted platform for AI orchestration, governed tool execution, persistent knowledge, and evidence-based operations.

CK-NEXUS is one platform with one canonical application runtime. **Agnes** is its AI orchestration and execution layer; the Creator Workspace is a user-facing workspace; and **/development** is an internal evidence dashboard. These are parts and interfaces of CK-NEXUS, not separate products or competing system identities.

> **Release decision: NO-GO for Production.** Do not treat a passing test subset, CI run, implemented feature, or running service as Production approval. The current release decision and gate evidence are maintained in [Release Status](RELEASE_STATUS.md) and the [Q10–Q16 Closure Contract](docs/Q10_Q16_CLOSURE_CONTRACT.md).

### Gate Progress (auto-refreshed)

| Security | Stability | Release | Delivery |
|---|---|---|---|
| ![Security gate Q10 status badge](docs/badges/security.svg) | ![Stability gates Q11 and Q12 status badge](docs/badges/stability.svg) | ![Release gates Q13 and Q14 status badge](docs/badges/release.svg) | ![Delivery gates Q15 and Q16 status badge](docs/badges/delivery.svg) |

**Source of truth:** the committed gate evidence JSON files under `evidence/`: `Q10_DEPENDENCY_AUDIT.json`, `Q11_OPENAI_LIVE.json`, `Q12_CGROUP_V2.json`, `Q13_POSTGRES_DR.json`, `Q14_OBSERVABILITY_ALERT.json`, `Q15_CLEAN_MACHINE.json`, and both `Q16_PRODUCTION_IMAGE.json` plus `Q16_RUNTIME_LICENSE_SUMMARY.json`. Badge semantics are fail-closed and status-aware: `PASS` = 100%, `PASS_CANDIDATE` = 75%, `NOT_STARTED` = 0%; `FAIL`, `BLOCKED`, `NOT_VERIFIED`, `STALE`, and `UNKNOWN` are shown as explicit labels, never disguised as percentages. Evidence is marked STALE when its source commit is missing, its recorded source tree differs, or runtime-path changes exist between source_sha and current HEAD. Combined group status uses the most conservative member status. A group index is the rounded arithmetic mean of member indexes only when every member gate has a defensible numeric index (for example, 75% and 100% produce 88%); otherwise no percentage is shown. The release decision remains **NO-GO** until the mandatory gates are independently verified.

## Latest engineering status — updated 2026-12-08

This is a dated engineering snapshot, not a live Production-health claim. Rows marked
2026-12-07 or later are newer than the original 2026-11-26 snapshot; older rows still
describe the 2026-11-26 state.

| Area | Verified status |
|---|---|
| Governed GitLab Duo dispatcher | [PR #421](https://github.com/spinlnw10-art/ck-nexus/pull/421) is **merged** (2026-12-07); all 7 GitHub Actions workflows passed on head `86cd16b3c910dc71d19bbdcc954a4cbeae2a619b`; all 3 CodeRabbit review threads were resolved before the merge. |
| Homepage / status documentation | [PR #422](https://github.com/spinlnw10-art/ck-nexus/pull/422) is **merged** (2026-12-07); all 3 GitHub Actions workflows passed on head `f3fa5bd0638100b9a6354adabc8fe6039c434f6d`; CodeQL and all 3 language-analysis jobs passed; CodeRabbit was skipped and SonarCloud cancelled. |
| CK-NEXUS Core bootstrap | [PR #420](https://github.com/spinlnw10-art/ck-nexus/pull/420) is open and stacked on PR #421; it is not merged. |
| Automated tests | Targeted suite: 45 passed on Termux and 45 passed on independent Ubuntu. Full Ubuntu suite: 1,026 passed, 2 skipped, 15 warnings. |
| Quality / security checks | Ruff checks, changed-file format check, `git diff --check`, and the documented Bandit reviewed-finding gate passed for the recorded scope. |
| MCP smoke test | Local Streamable HTTP initialize and tools/list returned HTTP 200; 35 tools were listed, including 3 GitLab Duo tools. Duo readiness correctly remained `ready=false` / `configured=false`; the smoke-test server was stopped. |
| Live integration | No live GitLab Duo dispatch was attempted. The target GitLab project remains empty; trusted Core bindings, broker credential, workflow definitions, and approved privilege IDs are still prerequisites. |
| Production release | **NO-GO.** No gate bypass, credential provisioning, or deployment was performed. PR #421 and #422 were merged through the normal review gate, which is not a Production approval. Q10–Q16 release evidence remains mandatory. |

Use the [CK-NEXUS web workspace](creator_app/web/index.html), [PR #421](https://github.com/spinlnw10-art/ck-nexus/pull/421), [PR #420](https://github.com/spinlnw10-art/ck-nexus/pull/420), and [Release Status](RELEASE_STATUS.md) for the supporting evidence. The dated test results above do not certify a newer commit or a live runtime.

## Start here

| Need | Open |
|---|---|
| Browse all documentation | [Documentation Index](docs/README.md) |
| Understand the system | [Unified Architecture](docs/CK_NEXUS_UNIFIED_ARCHITECTURE.md) · [Architecture](docs/ARCHITECTURE.md) |
| Run the application | [Quick start](#quick-start) · [Canonical Runtime Contract](docs/CK_NEXUS_UNIFIED_OPERATIONS_CONTRACT_V1.md) |
| See live development evidence | Start the Creator App and open **/development**; API: **/api/dev-status** |
| Understand Agnes and agent governance | [Agnes Master Upgrade](docs/CK-NEXUS-AGNES-MASTER-UPGRADE.md) · [Development Council](docs/DEVELOPMENT_COUNCIL.md) |
| Ecosystem skills, plugins, and speed improvements | [CK-NEXUS Ecosystem Growth Memory](docs/CK_NEXUS_ECOSYSTEM_MEMORY.md) · [Ecosystem Acceleration Skill](.github/skills/cknexus-ecosystem-acceleration/SKILL.md) · [System Skills Catalog](capabilities/system-skills.catalog.json) |
| Review governed specialist assistants | [Agent Operating Model](docs/CK_NEXUS_AGENT_OPERATING_MODEL.md) · [AGNES Capability Fabric](docs/AGNES_CAPABILITY_FABRIC.md) · [System Skills Catalog](capabilities/system-skills.catalog.json) · [PR #413](https://github.com/spinlnw10-art/ck-nexus/pull/413) |
| Configure integrations | [Integration Hub](docs/INTEGRATION_HUB.md) |
| Test the GitLab Duo dispatcher PR (non-production only) | [Tester handoff (2026-11-28)](docs/CK_NEXUS_TESTER_HANDOFF_2026-11-28.md) · [PR #421](https://github.com/spinlnw10-art/ck-nexus/pull/421) |
| Review security and tests | [Security Audit](docs/SECURITY_AUDIT.md) · [Test Report](docs/TEST_REPORT.md) |
| Prepare a release | [Release Status](RELEASE_STATUS.md) · [Release Checklist](docs/RELEASE_CHECKLIST.md) · [Q10–Q16 Contract](docs/Q10_Q16_CLOSURE_CONTRACT.md) |
| Prepare customer delivery | [Seller Checklist](docs/SELLER_CHECKLIST.md) |
| Change control and immediate evidence synchronization | [Change Synchronization Policy](docs/operations/CHANGE_SYNC_POLICY.md) · [2026-11-10 Baseline](docs/operations/CHANGE_SYNC_BASELINE_2026-11-10.md) |

For an installed Creator App, set `CKNEXUS_HOME` to its runtime directory. The collector
always writes `data/dev_status.json` inside its own source checkout and ignores
`CKNEXUS_DEV_STATUS_FILE`, so an environment variable cannot move the snapshot. The reader
loads `$CKNEXUS_HOME/data/dev_status.json`; keep `CKNEXUS_HOME` on the same checkout as the
collector.

## What CK-NEXUS provides

- **Agnes orchestration** — interprets requests, plans bounded work, coordinates specialist roles, and reports outcomes.
- **Governed execution** — permission checks, approval gates, isolated workspaces, bounded workers, idempotency, verification, and a kill switch.
- **Brain, memory, and knowledge** — session/context handling, knowledge retrieval, observations, and evidence-linked learning workflows.
- **Skills and capabilities** — discoverable capability contracts and adapters for approved tools.
- **Integration layer** — server-side connectors such as GitHub and model providers, mediated by the Credential Broker and CK-NEXUS policy.
- **Operations and evidence** — status APIs, audit records, test results, release subjects, and deployment evidence.
- **User workspace** — a web interface for interacting with CK-NEXUS capabilities.

These are capability areas of the same platform. A capability is not considered Production-ready merely because its code or documentation exists; its required runtime and release evidence must also pass.

## System architecture

~~~text
Users / API / Web Workspace
            |
       Agnes Orchestrator
            |
  Skills · Agents · Knowledge · Memory
            |
 CK-NEXUS Core / L3 Authority
 State · Permissions · Policy · Approvals
            |
 Governed Execution Kernel
 Queue · Sandbox · Idempotency · Verify
            |
 Approved Tool and Provider Adapters
 GitHub · Model Providers · MCP · Other Integrations
            |
 Evidence · Audit · Release Gates
~~~

**Authority boundary:** CK-NEXUS Core / L3 Authority owns state, memory, permissions, policy, execution decisions, and evidence. External tools and workflow services are adapters only; they do not become policy or release authorities. All consequential mutations must pass the applicable CK-NEXUS permission, approval, idempotency, and verification controls.

## Agent-assisted engineering status

CK-NEXUS is extending the governed specialist-assistant layer through [PR #413](https://github.com/spinlnw10-art/ck-nexus/pull/413) (draft; branch `integration/agent-specialists-evidence-tier-20261123`). The branch now combines internal specialist routing, external assistant planning, provenance-backed experiential memory, fail-closed skill admission, and a read-only system-skills adoption catalog.

**Authority remains with CK-NEXUS Core / L3.** `ExpertRouter` recommends internal roles; `DevAssistantFabric` creates external workstream plans; `ExperientialMemory` exposes only Core-validated lessons; and `SkillFoundry` can mark a candidate `REGISTERABLE` only after evidence and Core approval. None of these components grants execution authority, installs or activates a skill, or approves production changes.

**Runtime status:** assistant binary discovery is explicitly separated from runtime health. The current Termux inventory found an Ollama executable, but no running Ollama service or end-to-end assistant task was verified. OpenCode/Aider/OpenHands/Codex CLI, real cloud-provider adapters, and the GitHub Actions cloud worker remain candidates. Paid model/API or cloud execution is not triggered by this branch. The Termux user-namespace limitation also means the namespace sandbox is not claimed as active isolation on this device.

Focused Termux checks: **58 tests passed** and full-repository `ruff check .` passed. Coverage includes specialist routing, assistant cost/runtime gates, Core approval binding, independent verification, quarantine release, concurrent append-only memory provenance, skill admission, catalog policy, and `BrainRuntime` integration. See [AGNES Capability Fabric](docs/AGNES_CAPABILITY_FABRIC.md) and [System Skills Catalog](capabilities/system-skills.catalog.json) for exact boundaries. The PR is not merged; Production remains **NO-GO** until the exact release candidate passes all mandatory gates. See [Release Status](RELEASE_STATUS.md) and the [Q10–Q16 Closure Contract](docs/Q10_Q16_CLOSURE_CONTRACT.md).

## Quick start

Requirements: Python 3.11 or later.

Linux / macOS:

~~~bash
cp .env.example .env.local
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -e ".[dev]"
python3 -m creator_app.unified
~~~

Windows PowerShell:

~~~powershell
Copy-Item .env.example .env.local
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
python -m creator_app.unified
~~~

Open http://127.0.0.1:8000. The canonical application entry point is:

~~~bash
python3 -m creator_app.unified
~~~

Legacy launchers may remain for compatibility, but new setup instructions and deployment definitions must use the canonical entry point and the [Canonical Runtime Contract](docs/CK_NEXUS_UNIFIED_OPERATIONS_CONTRACT_V1.md).

## Runtime and developer interfaces

| Interface | Purpose |
|---|---|
| GET /health | Application health/readiness endpoint |
| GET /api/status | Redacted application and configuration status |
| GET /docs | OpenAPI reference for the running build |
| /development | Internal development and evidence dashboard |
| GET /api/dev-status | Authenticated development-status snapshot |

The running build's OpenAPI document is authoritative for the complete API surface. Do not assume an endpoint or integration is available from a roadmap or historical report alone.

## Security and operating rules

- Keep production_status = NO-GO until every mandatory release gate is verified against the exact release subject and independently reviewed where required.
- Keep the MCP service bound to loopback (127.0.0.1:8765) under the current deployment contract; do not expose it directly to the public Internet.
- Keep credentials server-side in the approved credential mechanism. Never put keys, tokens, private keys, or secret values in source, README files, screenshots, or logs.
- Treat repository state, deployed runtime state, test results, and release evidence as separate facts; reconcile them before deployment.
- Do not reset, clean, overwrite, merge, or deploy over existing work without reviewing the exact diff and preserving required evidence.
- External tools have no CK-NEXUS policy authority. No evidence means no completion.

## Release readiness

Production promotion is fail-closed. The [Q10–Q16 Closure Contract](docs/Q10_Q16_CLOSURE_CONTRACT.md) defines the mandatory security, live-provider, sandbox, recovery, observability, clean-machine deployment, and final-release evidence.

A release claim must identify the exact source commit, source tree, runtime/deployment subject, test and security reports, and required independent review. Evidence from a different commit or runtime is historical evidence, not proof for the candidate being released.

Run the repository's release check from the intended, clean release environment:

~~~bash
python3 scripts/release_check.py
~~~

Then follow the complete [Release Checklist](docs/RELEASE_CHECKLIST.md). A successful command is one piece of evidence, not a substitute for the full release decision.

## Release and operational status

Release readiness, gate status and CI results are recorded in dated snapshots in [RELEASE_STATUS.md](RELEASE_STATUS.md). Treat the newest section as provisional until you check it against the current commit: older sections were accurate when written and are kept as history, so they can contradict the latest one. This README keeps no dated copy of its own, because a second copy goes stale as soon as either document changes.

The decision is unchanged: **NO-GO for production claims** until Q10–Q16 are closed with current, exact-subject evidence. A local test run, a historical gate report, or a passing pull-request check is not a substitute for that decision.

If GitHub Actions stops running because of an account or organization billing lock, the owner must clear it in **Settings → Billing & licensing** before any workflow is retried. Deleting caches or artifacts does not unlock a locked account.

## Engineering records

Implementation phases and historical milestones (including R-series and Agnes Execution Kernel phases) are documented as engineering records under [docs/](docs/). They describe the evolution and validation of individual capabilities; they are not separate products, runtime entry points, or independent Production certifications.

Useful references:

- [Agnes Execution Kernel Phase 3](docs/AGNES_EXECUTION_KERNEL_PHASE3_HARDENED_PIPELINE.md)
- [Credential Broker and Provider Router](docs/R7_CREDENTIAL_BROKER_PROVIDER_CUTOVER.md)
- [Canonical R9–R11 Implementation](docs/R9_R11_CANONICAL_IMPLEMENTATION.md)
- [Plans and reports](docs/plans/)
- [Repository Issues](https://github.com/spinlnw10-art/ck-nexus/issues)
- [Repository Actions](https://github.com/spinlnw10-art/ck-nexus/actions)

---

**Product identity:** CK-NEXUS.
**AI orchestration and execution layer:** Agnes.
**Canonical application runtime:** creator_app.unified.
**Current release decision:** NO-GO until the exact candidate passes all mandatory gates.