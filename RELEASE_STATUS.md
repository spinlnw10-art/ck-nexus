# Current engineering snapshot — 2026-12-08

**Production decision: NO-GO.** This snapshot records the repository state measured on 2026-12-08 against `main`; it does not supersede the Q10–Q16 release contract or certify a Production candidate.

Decision: **NO-GO FOR PRODUCTION CLAIMS**

## Current state (measured 2026-12-08)

| Item | Value | Source |
|---|---|---|
| `main` | `[REDACTED-COMMIT]` — `fix(n8n-intelligence): support SQLite 3.34 timestamp functions (#464)` | branches/main |
| CI on `main` | `test` success · `preflight` success · CodeQL success · SonarCloud cancelled · `attack-regression` NOT VERIFIED on this commit (pull-request-only trigger) | check-runs |
| Branch protection | `enforce_admins` true · 1 required review · required checks `test`, `preflight`, `attack-regression` | protection API |
| Open pull requests | 116 | search API |
| Open issues | 32 | search API |
| Merged pull requests (all time) | 101 | search API |

## What changed since the 2026-11-26 snapshot

- **Dispatcher PR #421 — merged** (head `[REDACTED-COMMIT]`). The earlier snapshot recorded it as open and blocked on the Copilot review gate (`ACTOR_INELIGIBLE`); that is no longer its state.
- **Homepage/status PR #422 — merged** (head `[REDACTED-COMMIT]`). Also recorded as open previously.
- **Core bootstrap PR #420 — still open**, head `[REDACTED-COMMIT]`, base `main`. It requires a rebase and independent revalidation.
- **PR #14 — merged 2026-09-15** (head `[REDACTED-COMMIT]`). The older instruction retained below ("do not merge PR #14 to `main` until Q10, Q11, Q12 are closed") is historical: the merge already happened. It does not constitute gate closure, and the NO-GO decision stands.

## Consolidation work merged on `main`

- Phase 1 (pack scanner): `creator_app/capability_fabric/packs.py`, `catalog.py`; `packs/axis` 2.4.0 (MIT) and `packs/browser-guard` 0.1.0 (UNLICENSED), both `quarantined: true`, each directory containing only `pack.json`.
- Phase 3 (clean-room browser policy): `creator_app/connector_fabric/browser_policy.py`, `risk.py`, `tests/test_browser_policy_cleanroom.py` (PR #461).
- Phase 2 is partial: `capability_fabric/skill_port.py` and `tests/test_skill_port.py` exist; `creator_app/event_bus`, the five department MCPs, the 13 skills and the 20 agents are not on `main`.
- Phases 4–6 are not started: `govctl` is absent, `channel_fabric` holds only `__init__.py` and `contracts.py`, and all eight source repositories still exist with none archived.

## Deployment

- No application process is serving users. On `[REDACTED-IP]` (`[REDACTED-HOST]`) the units `caddy`, `nginx`, `cknexus-creator`, `cknexus-dev-status-collector` and `cknexus-qwen-probe` are **inactive**; only `ck-mcp`, its cloudflared tunnel, `ck-opencode` and `fail2ban` are active.
- `[REDACTED-PATH]` on that host is at `[REDACTED-COMMIT]`, 11 commits behind `main`, with 7 uncommitted files.
- `deploy/` (Caddyfile and three systemd units) exists on `main` and has never been started.

## Required next gates

1. Rebase/retarget PR #420 on current `main` and verify it independently.
2. Q10 whole gate: rerun the layered gate on the current candidate (`[REDACTED-COMMIT]`) and complete independent human review and disposition.
3. Q11: provide an owner-authorized staging `OPENAI_API_KEY` through Actions secrets or an equivalent secure runner secret, then rerun the exact-subject verifier.
4. Q12: no self-hosted runner is registered any more (the runners API returns none); register a Linux runner labelled `cknexus-q12` with a writable non-root delegated cgroup v2 boundary.
5. Q13–Q16: rerun every gate on the frozen candidate; Q16 tag/package stays not eligible until Q10, Q11 and Q12 close.
6. Deploy: choose the production host and start `caddy` + `cknexus-creator`; nothing is deployed today.

## Previous snapshot — 2026-11-26 (superseded, kept for traceability)

The following was accurate when written and is retained unchanged apart from this heading. Its PR states are superseded by "What changed" above.

- **Homepage/status documentation:** [PR #422](https://github.com/spinlnw10-art/ck-nexus/pull/422) updates the homepage, README, and this release-status snapshot. On latest head `[REDACTED-COMMIT]`, all 3 GitHub Actions workflows, CodeQL, and all 3 language-analysis jobs passed; CodeRabbit was skipped and SonarCloud cancelled. The PR remains open and is blocked by the Copilot review eligibility gate.
- **Dispatcher:** [PR #421](https://github.com/spinlnw10-art/ck-nexus/pull/421) is open against `main`. Its current head is `[REDACTED-COMMIT]`. All 7 GitHub Actions workflows passed, including the deleted-files gate; CodeQL is neutral because two configurations were not found (no new alerts reported); all 3 CodeRabbit review threads are resolved. The required Copilot review remains outstanding: the Copilot review API returned HTTP 422 `ACTOR_INELIGIBLE` for both the repository-owner account and a collaborator account with push permission (no eligible Copilot Code Review license or organization policy disables it). The active ruleset has no bypass actors; the gate was not changed.
- **Core bootstrap:** [PR #420](https://github.com/spinlnw10-art/ck-nexus/pull/420) is open and stacked on the dispatcher branch. It is not merged and must be retargeted/revalidated after its prerequisite is integrated.
- **Tests:** the targeted dispatcher/bootstrap suite passed 45 tests on Termux and 45 tests on independent Ubuntu. The independent Ubuntu full suite reported 1,026 passed, 2 skipped, and 15 warnings. These results are tied to the recorded workspace/source state and are not proof for a different release commit.
- **Quality/security:** Ruff checks, changed-file formatting, `git diff --check`, and the documented Bandit reviewed-finding gate passed for their recorded scopes.
- **MCP smoke test:** local Streamable HTTP initialize and tools/list returned HTTP 200; 35 tools were listed, including 3 GitLab Duo tools. The Duo status correctly returned `ready=false` and `configured=false` without trusted Core runtime bindings. The smoke-test server was stopped after verification.
- **Live integration:** no live GitLab Duo dispatch was attempted. The target GitLab project (ID `89471022`) remains empty. Trusted Core identity/approval bindings, broker credential, workflow definitions, and approved privilege IDs remain prerequisites.
- **Deployment:** no gate bypass, credential provisioning, merge, or Production deployment was performed. Runtime health of any remote Production service is not asserted by these repository checks.

Still blocked and unchanged: Q10 independent human review, Q11 live-provider sentinel (no staging `OPENAI_API_KEY`), Q12 delegated cgroup v2 (host is cgroup v1), Q13 PostgreSQL DR, Q14 operator alert receipt, Q15 clean-machine deployment, and Q16 final convergence. The verification host has no Docker, PostgreSQL, or Redis, so no deployment, live-provider, or clean-machine evidence was produced.

## Previous Q10 authority (historical; current request is not rebaselined)

Previous canonical request: `evidence/q10/Q10_SCAN_REQUEST_FINAL_SUBJECT.json`

Required scan identity:

- target SHA: `[REDACTED-COMMIT]`
- target tree: `[REDACTED-COMMIT]`
- release subject: `[REDACTED-COMMIT]`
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

