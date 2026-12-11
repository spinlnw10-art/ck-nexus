# Current engineering snapshot — 2026-12-08

**Production decision: NO-GO.** This snapshot records the repository state measured on 2026-12-08 against `main`; it does not supersede the Q10–Q16 release contract or certify a Production candidate.

Decision: **NO-GO FOR PRODUCTION CLAIMS**

> Deployment identifiers are redacted here: IPv4/IPv6 addresses, host names, filesystem paths and the external GitLab project ID become `[REDACTED-…]`. Commit and tree SHAs stay in place so every evidence row remains bound to an exact revision.

## Current state (measured 2026-12-08)

| Item | Value | Source |
|---|---|---|
| `main` | `8b27c830812a6d51aae404cbc981ccd7522164cb` — `fix(n8n-intelligence): support SQLite 3.34 timestamp functions (#464)` | branches/main |
| CI on `main` | `test` success · `preflight` success · CodeQL success · SonarCloud cancelled · `attack-regression` NOT VERIFIED on this commit (pull-request-only trigger) | check-runs |
| Branch protection | `enforce_admins` true · 1 required review · required checks `test`, `preflight`, `attack-regression` | protection API |
| Open pull requests | 116 | search API |
| Open issues | 32 | search API |
| Merged pull requests (all time) | 101 | search API |

## What changed since the 2026-11-26 snapshot

- **Dispatcher PR #421 — merged** (head `df64b8e6`). The earlier snapshot recorded it as open and blocked on the Copilot review gate (`ACTOR_INELIGIBLE`); that is no longer its state.
- **Homepage/status PR #422 — merged** (head `c3e56ded`). Also recorded as open previously.
- **Core bootstrap PR #420 — still open**, head `7dc538cb`, base `main`. It requires a rebase and independent revalidation.
- **PR #14 — merged 2026-09-15** (head `a55a8d36`). The older instruction retained below ("do not merge PR #14 to `main` until Q10, Q11, Q12 are closed") is historical: the merge already happened. It does not constitute gate closure, and the NO-GO decision stands.

## Consolidation work merged on `main`

- Phase 1 (pack scanner): `creator_app/capability_fabric/packs.py`, `catalog.py`; `packs/axis` 2.4.0 (MIT) and `packs/browser-guard` 0.1.0 (UNLICENSED), both `quarantined: true`, each directory containing only `pack.json`.
- Phase 3 (clean-room browser policy): `creator_app/connector_fabric/browser_policy.py`, `risk.py`, `tests/test_browser_policy_cleanroom.py` (PR #461).
- Phase 2 is partial: `capability_fabric/skill_port.py` and `tests/test_skill_port.py` exist; `creator_app/event_bus`, the five department MCPs, the 13 skills and the 20 agents are not on `main`.
- Phases 4–6 are not started: `govctl` is absent, `channel_fabric` holds only `__init__.py` and `contracts.py`, and all eight source repositories still exist with none archived.

## Deployment

- No application process is serving users. On `[REDACTED-IP]` ([REDACTED-HOST-A]) the units `caddy`, `nginx`, `cknexus-creator`, `cknexus-dev-status-collector` and `cknexus-qwen-probe` are **inactive**; only `ck-mcp`, its cloudflared tunnel, `ck-opencode` and `fail2ban` are active.
- `[REDACTED-PATH]` on that host is at `<commit>`, 11 commits behind `main`, with 7 uncommitted files.
- `deploy/` (Caddyfile and three systemd units) exists on `main` and has never been started.

## Required next gates

1. Rebase/retarget PR #420 on current `main` and verify it independently.
2. Q10 whole gate: rerun the layered gate on the current candidate (`8b27c830`) and complete independent human review and disposition.
3. Q11: provide an owner-authorized staging `OPENAI_API_KEY` through Actions secrets or an equivalent secure runner secret, then rerun the exact-subject verifier.
4. Q12: no self-hosted runner is registered any more (the runners API returns none); register a Linux runner labelled `cknexus-q12` with a writable non-root delegated cgroup v2 boundary.
5. Q13–Q16: rerun every gate on the frozen candidate; Q16 tag/package stays not eligible until Q10, Q11 and Q12 close.
6. Deploy: choose the production host and start `caddy` + `cknexus-creator`; nothing is deployed today.

## Previous snapshot — 2026-11-26 (superseded, kept for traceability)

The following was accurate when written and is retained unchanged apart from this heading. Its PR states are superseded by "What changed" above.

- **Homepage/status documentation:** [PR #422](https://github.com/spinlnw10-art/ck-nexus/pull/422) updates the homepage, README, and this release-status snapshot. On latest head `f3fa5bd0638100b9a6354adabc8fe6039c434f6d`, all 3 GitHub Actions workflows, CodeQL, and all 3 language-analysis jobs passed; CodeRabbit was skipped and SonarCloud cancelled. The PR remains open and is blocked by the Copilot review eligibility gate.
- **Dispatcher:** [PR #421](https://github.com/spinlnw10-art/ck-nexus/pull/421) is open against `main`. Its current head is `86cd16b3c910dc71d19bbdcc954a4cbeae2a619b`. All 7 GitHub Actions workflows passed, including the deleted-files gate; CodeQL is neutral because two configurations were not found (no new alerts reported); all 3 CodeRabbit review threads are resolved. The required Copilot review remains outstanding: the Copilot review API returned HTTP 422 `ACTOR_INELIGIBLE` for both the repository-owner account and a collaborator account with push permission (no eligible Copilot Code Review license or organization policy disables it). The active ruleset has no bypass actors; the gate was not changed.
- **Core bootstrap:** [PR #420](https://github.com/spinlnw10-art/ck-nexus/pull/420) is open and stacked on the dispatcher branch. It is not merged and must be retargeted/revalidated after its prerequisite is integrated.
- **Tests:** the targeted dispatcher/bootstrap suite passed 45 tests on Termux and 45 tests on independent Ubuntu. The independent Ubuntu full suite reported 1,026 passed, 2 skipped, and 15 warnings. These results are tied to the recorded workspace/source state and are not proof for a different release commit.
- **Quality/security:** Ruff checks, changed-file formatting, `git diff --check`, and the documented Bandit reviewed-finding gate passed for their recorded scopes.
- **MCP smoke test:** local Streamable HTTP initialize and tools/list returned HTTP 200; 35 tools were listed, including 3 GitLab Duo tools. The Duo status correctly returned `ready=false` and `configured=false` without trusted Core runtime bindings. The smoke-test server was stopped after verification.
- **Live integration:** no live GitLab Duo dispatch was attempted. The target GitLab project (ID `[REDACTED-GITLAB-PROJECT-ID]`) remains empty. Trusted Core identity/approval bindings, broker credential, workflow definitions, and approved privilege IDs remain prerequisites.
- **Deployment:** no gate bypass, credential provisioning, merge, or Production deployment was performed. Runtime health of any remote Production service is not asserted by these repository checks.

The detailed historical evidence below is retained for traceability. Older commit-bound results remain historical and must not be interpreted as current release-gate closure.

---

# Release evidence snapshot — 2026-11-19 (PR #380 code baseline)

**Code-bearing baseline after PR #380:** `0d7b0d1c0efee01d6307b418c848cd0c84411ea0`

**Source tree at that baseline:** `8cc361ab7c0e9e35944277e4dd3fdb7e8a99b13a`

**Release-status maintenance after PR #381:** documentation-only merge commit `be8050e4e95bec0721473c8a16f64ac82defa353`, tree `95ae8ef312e6a717fabad79ae9cfcd36d3d13387`. PR #381 changed this status document only; it did not change runtime code.

**Before any Q10–Q16 run:** recalculate the exact candidate commit, source tree, and runtime/deployment subject from the latest `main`. The hashes above are a dated evidence snapshot, not an evergreen pointer to the latest branch head.

## Local verification — 2026-12-03 (local commit `c40c97b`)

Local execution record on an unmerged, unpushed commit. It is **not** a release-candidate subject, not independent review, and it **changed no Q10–Q16 gate state**.

Verification subject: commit `c40c97b03f7930226b2f14aaa0ac198e8e8c5b8d`, tree `3839f801279b8ad73f265a4458a09d95ad15c846`, runtime-path subject manifest `0f7694cb006a34678087178cda1181c6e8831b52cbf27f3127a4bdaf7a6deb72` (the same `git ls-tree -r` path set the Q10 workflow hashes). The commit exists only on the local verification branch; this status update is a separate documentation-only change.

Changes under test: `gateway/errors.py` no longer declares `GatewayError` as a frozen dataclass (Starlette ≥ 1.10 clears `exc.__traceback__` after handling a request, a frozen dataclass rejects that assignment, and a handled 403 became an unhandled `TypeError`); `tests/test_r9_gateway_canonical.py` adds a version-independent regression for that cleanup; `tests/test_agnes_execution_kernel_phase3.py` verifies the cgroup v2 doctor against the host's real cgroup version instead of asserting cgroup v2 unconditionally.

Command results on Python 3.12.3, with the verification host reported by the cgroup doctor as cgroup v1:

- `python -m pytest -q` on `uv.lock` versions (FastAPI 0.141.1 / Starlette 1.3.1): **989 passed, 2 skipped, 0 failed**.
- `python -m pytest -q` on FastAPI 0.165.0 / Starlette 1.10.0: **989 passed, 2 skipped, 0 failed** (the traceback-cleanup path passes on both).
- `UV_INDEX_URL=https://pypi.org/simple python scripts/release_check.py`: **14/14 PASS, exit 0** (that variable is required by the dependency-closure gate).
- `ruff check .`, Bandit (medium+), and `pip-audit`: **PASS**, no accepted findings.
- `python -m creator_app.unified`: `/health` 200, `/api/status` 200, `/docs` 200, `/development` 200, `/api/dev-status` 401 without a token and 200 with one, `/metrics` emits `ckn_*` series.
- `CKNEXUS_ACCESS_TOKEN=… python scripts/p0_observability_check.py`: **`P0-OBS-001 CHECK PASS`** against that running instance. This is the metric check only; Q14 still needs captured operator alert delivery.

CI-parity runs of the three required branch-protection checks, using the same commands as `ci.yml`, `security-attack-regression.yml`, and `ai-factory-preflight.yml`, in an environment synced from `uv.lock` with `uv sync --all-extras --dev --frozen` (local `uv` 0.13.12; the Dockerfile pins 0.12.4):

- `test`: `uv lock --check` PASS; frozen sync PASS; `import aiosqlite,asyncpg,psycopg,redis` → `Q04 PASS`; compileall PASS; Ruff PASS; the reviewed-finding Bandit gate reported `blocking=[]` with its exact reviewed hashes unchanged; `scripts/secret_scan.py` PASS on 870 tracked files; portable regression **968 passed, 2 skipped, 0 failed**.
- `attack-regression`: static gates PASS; `pip-audit` found no vulnerabilities (the local editable package is skipped by `pip-audit`); a runtime started from `.venv/bin/ck-nexus`; `scripts/security_attack_regression.py` passed **19/19, `tests_failed=0`**. Its own output keeps issues #65 (DNS-rebinding/TOCTOU SSRF peer binding) and #66 (attachment content/magic validation) as open remediation.
- `preflight`: `scripts/ai_factory_preflight.py` returned `READY_FOR_DETERMINISTIC_GATES` with `git` and `python` available. That run needed a temporary `python` shim because this host installs only `python3`; the workflow's runner provides `python`. The deterministic step then reported **39 passed** on `tests/test_omni_runtime_binding.py` and `tests/test_agnes_execution_kernel_phase1.py`, and `ai_factory_score.py` produced its score evidence from the workflow's metric fixture.

These are local equivalents only: they exercise the same commands and code paths on this host, not GitHub-hosted runner behaviour, artifact upload, required-check status on a PR, or any production evidence.

Still blocked and unchanged: Q10 independent human review, Q11 live-provider sentinel (no staging `OPENAI_API_KEY`), Q12 delegated cgroup v2 (host is cgroup v1), Q13 PostgreSQL DR, Q14 operator alert receipt, Q15 clean-machine deployment, and Q16 final convergence. The verification host has no Docker, PostgreSQL, or Redis, so no deployment, live-provider, or clean-machine evidence was produced.

## Release decision

**NO-GO FOR PRODUCTION.** PR #380 added public feedback intake/triage, updated the CK-NEXUS product homepage, and hardened the `/api/dev-status` snapshot path. These changes do not close any Q10–Q16 release gate and do not authorize Production promotion.

- The prior Q10–Q16 evidence below is bound to older commits/runtime subjects. It is historical and is **not evidence for a new release candidate**.
- Recompute the exact release/runtime subject and rerun every mandatory gate Q10–Q16 against the latest candidate before any release claim.
- GitHub CI on PR #380 merge commit `0d7b0d1c0efee01d6307b418c848cd0c84411ea0`: **PASS** (run `44449966729`). CodeQL on the same commit: **PASS** (run `44449965823`). PR #381 documentation-only update CI and CodeQL also passed (runs `44450632654` and `44450631300`). These results are not Production approval.
- SonarCloud analysis on PR #380 and PR #381 failed/cancelled and remains unresolved. It was not one of the repository's three required branch-protection checks (`test`, `preflight`, `attack-regression`); do not describe it as passed.
- Termux local Python test execution was blocked because the Android/aarch64 environment could not build the required `cryptography` package (Rust target unsupported). GitHub CI passed; local Termux test execution is not claimed.
- The public feedback feature is merged into source only. It has **not** been deployed or exposed as a live beta service.
- Interactive public beta remains blocked until per-tester authentication, session ownership, and tenant isolation are implemented and independently tested. Do not share the global `CKNEXUS_ACCESS_TOKEN` with testers.
- The VPS hostname `[REDACTED-HOST-B]` did not resolve from Termux during this verification, so SSH/runtime reachability and service health are **NOT VERIFIED**. No deployment or server mutation was attempted.
- PRs #380 and #381 received approvals from the repository owner's secondary account. These satisfy GitHub's configured approval count but are **not independent third-party audits**.

The sections below are retained as historical evidence and must not be interpreted as closure for the latest candidate.

---

> **Historical evidence subject:** Q10 scanner PASS เฉพาะ commit `22edd1f` (run 41231931695).
> ณ วันที่บันทึกเดิม Q11–Q16 ยัง NOT_VERIFIED บน main ในขณะนั้น `f4c4447` และต้องรันใหม่บน main ปัจจุบัน.

# Release Status — CK-NEXUS Q10-Q16 Closure

Decision: **NO-GO FOR PRODUCTION CLAIMS**

Historical canonical main at the original rebaseline: 22edd1f07147f7223cf02abba056c6ce4a3beee0 (tree 3a742e8b91001efb3558fc2cdb9a617fbc4e6c9a)
Closure branch: release/q10-q16-closure (historical evidence line; not rebased to current main)
Previous closure head: a55a8d36b0a1b61b426c5d59ab44ebd841eb8d53 (historical)
Previous frozen runtime/security source SHA: ad2fac7aa0752117dde065c7ad9b0b8d41136aa2 (superseded for current main)
Previous frozen source tree: eb2074176319072ca3f31d5c8c990752ba849b0a (superseded for current main)
Previous frozen runtime/deployment subject: 772662ac4ed60e785f30370c0c66bfdf8f798ea5f67fe13063404b20f2f74200 (superseded for current main)
Unified application subject: `dff89dc7fa9cd6e40480c3344f688a75383ec798929efe23f3a29c79d1186cec`
Closure contract: `docs/Q10_Q16_CLOSURE_CONTRACT.md`

## Historical main rebaseline status — 2026-10-31

Live repository verification found current canonical main 22edd1f07147f7223cf02abba056c6ce4a3beee0, tree 3a742e8b91001efb3558fc2cdb9a617fbc4e6c9a. Recomputing the runbook runtime/deployment path set on current main yields c8e6dca69fd241e6f555ae9ccd880cdd3b34c8d7b2417c94b3ca89dce9b95ef9, not the previous frozen subject 772662ac... . PR #330 added services/email_gateway/attachments.py to the runtime path set and changed the subject. The old Q11–Q16 evidence remains historical only and is not evidence for current main.

- Current-subject Q10 layered scanner: PASS on source 22edd1f07147f7223cf02abba056c6ce4a3beee0, tree 3a742e8b91001efb3558fc2cdb9a617fbc4e6c9a, runtime subject c8e6dca69fd241e6f555ae9ccd880cdd3b34c8d7b2417c94b3ca89dce9b95ef9; workflow run 41231931695; report SHA-256 db33d3e7b80f34b13f42a235aea5e59f6efc470b92550cd7297804b492692389; 0 dependency vulnerabilities, 0 Bandit high, 0 Bandit medium, secret scan exit 0, attack regression exit 0. 513 Bandit low findings remain visible for disposition.
- Q10 whole gate: NOT_VERIFIED until an independent human reviews the exact report/findings and attests.
- Q11 current-subject: NOT_VERIFIED / BLOCKED. Existing workflow remains pinned to the previous subject; secret-name presence does not prove a successful exact-subject provider run.
- Q12 current-subject: NOT_VERIFIED / BLOCKED. Registered cknexus-q12 GitHub runner is offline; no current-subject delegated cgroup evidence exists.
- Q13, Q14, Q15 and Q16 evidence currently recorded below is bound to the previous subject and is STALE FOR CURRENT MAIN until each gate is rerun against the new exact subject.
- Production remains NO-GO. No Q10–Q16 promotion or owner approval is implied by the Q10 scanner PASS.

Issue #329 was updated with this exact mismatch and the evidence blockers. Workflow constants and previous subject-bound evidence were deliberately not rewritten because Q11–Q16 evidence has not yet been regenerated.

This status follows the rotated closure authority recorded by commit `a55a8d36...`, the schema-v3 Q10 scan request, operator preflight, and final-production-package workflow. Older references to `96dcd0f0...` / `4cf17cd3...` are superseded for the current production-closure decision.

## Update 2026-09-15 — Post-P0 consolidation & rotated authority (automated housekeeping)

- Merged to main: #246, #240, #241, #242, #244, #245 (Post-P0 chain), #237 (Buyer Delivery V2 + Sonar fix), #230 (rotated closure authority reconciliation).
- Closed as duplicates/superseded: #226 (kept #227), #235 (kept #234), #236 (kept #237).
- Evidence Q05/Q08/Q09 regenerated for the current exact tree via `refresh-candidate-evidence` (runs 34926334985, 34926729111).
- CI on main: **CK-NEXUS CI PASS**. Q05: 598 passed / 0 failed. Q08 live: PostgreSQL PASS, Redis PASS.
- Buyer Delivery V2 (spec, packaging script, transfer schedule template, acceptance checklist) is on main; candidate ZIP built and validated in CI (run 34927478355, checksums OK, secret_scan PASS).
- Authority note: Q10-Q12 frozen authorities below follow the rotated closure authority (`a55a8d36...`); production-claims verdict stays NO-GO until gates move beyond PASS_CANDIDATE.
- Outstanding: remaining Post-P0 backlog PRs require rebase onto current main; #243/#250 CI unstable.

## Historical release candidate record (as of 2026-10-31)

Unified Control and production hardening are converged on the closure branch but are **not merged to `main`**. The production image remains fail-closed and production eligibility is false while Q10, Q11, and Q12 are unresolved.

## Gate matrix

| Gate | State | Evidence |
|---|---|---|
| Q05 quality/regression | PASS | rotated-subject quality evidence on closure line |
| Q08 PostgreSQL/Redis live idempotency | PASS | rotated-subject live evidence on closure line |
| Q09 governance binding | PASS_CANDIDATE | governance binding on rotated subject |
| Q10 dependency component | **PASS (current main scanner)** | run 41231931695; 0 dependency vulnerabilities; report SHA-256 db33d3e7... |
| Q10 whole security gate | **NOT_VERIFIED / BLOCKER** | Current main scanner PASS on 22edd1f (run 41231931695, report sha256 db33d3e7...); independent human review/disposition still required |
| Q11 live provider P0-AI-001 | **NOT_VERIFIED / BLOCKED** | Existing evidence is previous-subject only; workflow remains pinned to ad2fac7a; no current-subject run |
| Q12 delegated cgroup v2 | **NOT_VERIFIED / BLOCKED** | Current cknexus-q12 runner is registered but OFFLINE; no current-subject delegated cgroup v2 evidence |
| Q13 PostgreSQL DR | **NOT_VERIFIED / STALE SUBJECT** | Previous run 31950497105 is historical; rerun required on current subject |
| Q14 observability/operator delivery | **NOT_VERIFIED / STALE SUBJECT** | Previous run 31950773095 is historical; rerun required on current subject |
| Q15 clean-machine deployment | **NOT_VERIFIED / STALE SUBJECT** | Previous run 31950497105 is historical; rerun required on current subject |
| Q16 production image | **NOT_VERIFIED / STALE SUBJECT** | Previous run 31950497111 is historical; rerun required on current subject |
| Q16 runtime license inventory | **NOT_VERIFIED / STALE SUBJECT** | Previous run 31950497135 is historical; rerun required on current subject |
| Q16 final merge/tag/package | **NOT ELIGIBLE** | blocked by Q10 whole gate + Q11 + Q12 |

> **Corrections applied 2026-12-08** (measured, not re-litigated):
> - The Q12 row above says the `cknexus-q12` runner "is registered but OFFLINE". As of 2026-12-08 no self-hosted runner is registered at all (`/actions/runners` returns none). The blocker is unchanged, but the remedy is now "register a runner", not "bring an offline runner up".
> - The instructions below that PR #14 must remain unmerged (under "Independent verification and release authority" and "Commercial status") are historical: PR #14 was merged on 2026-09-15 (head `a55a8d36`). The merge did not close any gate and the NO-GO decision is unaffected.
> - Q10 whole-gate evidence still points at commit `22edd1f` (run 41231931695, concluded success on 2026-10-31). That is not the current candidate `8b27c830`.

## Previous Q10 authority (historical; current request is not rebaselined)

Previous canonical request: `evidence/q10/Q10_SCAN_REQUEST_FINAL_SUBJECT.json`

Required scan identity:

- target SHA: `ad2fac7aa0752117dde065c7ad9b0b8d41136aa2`
- target tree: `eb2074176319072ca3f31d5c8c990752ba849b0a`
- release subject: `772662ac4ed60e785f30370c0c66bfdf8f798ea5f67fe13063404b20f2f74200`
- scope: `.`
- mode: `layered`
- executor: **CK-NEXUS Open-Source Layered Security Gate**
- request state: **PREPARED_NOT_EXECUTED**
- production status: **NO-GO**

Q10 must not be promoted from any single scanner or ordinary CI alone. The replacement gate combines frozen dependency audit, Bandit, secret scanning, and black-box security regression. PASS requires a successful run ID, aggregate report SHA-256, completion timestamp, review/disposition of recorded findings, and exact release-subject provenance.

## External blockers required before Production Ready

1. Run the **open-source layered Q10 security gate** against the exact candidate commit; preserve full reports, review all medium/high findings, bind the aggregate report digest to the release subject, and regenerate all subject-bound evidence after any remediation.
2. Securely configure a seller/owner-authorized staging `OPENAI_API_KEY` through GitHub Actions secret or an equivalent secure runner secret and rerun the exact-subject Q11 verifier. Never place the raw credential in source, issue text, logs, or chat evidence.
3. Run `scripts/agnes_cgroup_v2_staging_gate.py` through the required self-hosted Linux runner labeled `cknexus-q12` with a writable non-root delegated cgroup v2 boundary for `cpu`, `memory`, and `pids`.

## Independent verification and release authority

- Native scanner evidence does **not** substitute for independent HUMAN review.
- Repository owner/AI must not self-approve the independent-review gate.
- Evidence should be hash-sealed and bound to exact subject/provenance before independent review.
- Owner HUMAN sign-off occurs only after independent review.
- PR #14 must remain governed and unmerged until all mandatory gates pass and the final production package succeeds.

## Commercial status

The repository remains sellable as a **source-code / Release Candidate package without Production Ready or Certified claims**. Do not mark the artifact Production Ready, create a production tag, or merge PR #14 to `main` until Q10, Q11, and Q12 are closed and the final production package workflow succeeds.
