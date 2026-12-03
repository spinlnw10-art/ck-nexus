# CK-NEXUS Evolution Factory Controller V1

Status: IMPLEMENTED / DEVELOPMENT / NOT VERIFIED FOR AUTONOMOUS PRODUCTION USE

## Purpose

Provide one deterministic, evidence-gated state machine that coordinates the existing AI Product Factory, Tool Discovery, Global Knowledge, AGNES sandbox, test/security workflows, independent verification, and GitHub candidate process.

This controller is deliberately smaller than an autonomous coding agent. It is the workflow authority that records the state of a candidate and refuses to advance when evidence is missing, stale, altered, or tied to a different source revision.

## Pipeline

`DISCOVERY -> RESEARCH -> DESIGN -> SANDBOX -> IMPLEMENT -> TEST -> SECURITY -> GITHUB_CANDIDATE -> PULL_REQUEST -> VERIFY -> RELEASE`

Each stage requires a repository-relative JSON evidence artifact. The controller records its SHA-256, source subject SHA, timestamp, and result. It re-hashes the artifact before allowing the next transition.

## Stage acceptance

| Stage | Required evidence |
|---|---|
| DISCOVERY | Sources, observation time, candidate count |
| RESEARCH | Source references, license, security, and maintenance review |
| DESIGN | Integration plan, compatibility review, rollback plan |
| SANDBOX | Workspace ID, baseline SHA, isolation verified |
| IMPLEMENT | Changed files and full candidate commit SHA |
| TEST | Commands, all-zero exit codes, regression PASS |
| SECURITY | Secret scan, dependency scan, static analysis PASS |
| GITHUB_CANDIDATE | Draft PR URL, exact head SHA, isolated feature branch, main base |
| PULL_REQUEST | Exact head SHA and all required GitHub checks successful |
| VERIFY | Independent reviewer, diff digest, VERIFIED result |
| RELEASE | Explicit owner approval, exact release subject, Q10-Q16 all PASS |

## Commands

Create a run:

```bash
python scripts/evolution_controller.py create \
  --title "Evaluate MCP Gateway Registry" \
  --objective "Assess a governed read-only integration with CK-NEXUS" \
  --source-sha "$(git rev-parse HEAD)"
```

Write the stage JSON evidence to the fixed path returned by `EvolutionController.evidence_path(run_id, stage)`, then record it. The CLI does not accept arbitrary filesystem paths:

```bash
python scripts/evolution_controller.py record \
  --run-id EVO_RUN_ID --stage DISCOVERY
```

Advance only after evidence has been accepted:

```bash
python scripts/evolution_controller.py advance --run-id EVO_RUN_ID
python scripts/evolution_controller.py status --run-id EVO_RUN_ID
```

## Authority and safety

- The controller never executes arbitrary shell commands or installs external software.
- External repositories, README files, tool descriptions, prompts, and search results are untrusted data.
- Discovery and approval are separate. A high relevance score does not grant trust or execution permission.
- Evidence files use a fixed per-run/per-stage path derived from a canonical UUID and a fixed stage name; the CLI never accepts an arbitrary evidence path.
- Evidence is bound to the baseline or exact candidate commit; a changed artifact invalidates the transition.
- TEST requires every recorded command exit code to be zero and regression_result=PASS.
- SECURITY requires secret, dependency, and static-analysis results to be PASS.
- VERIFY requires an explicit independent reviewer and VERIFIED result.
- A draft GitHub candidate may be opened only after TEST and SECURITY have passed; it must target main from an isolated feature/evolution branch.
- PULL_REQUEST requires every configured required check to report success on the exact head SHA.
- VERIFY requires an independent reviewer after the PR checks.
- RELEASE requires owner_approval=true and current Q10-Q16 PASS evidence bound to the exact release subject.
- Auto-merge, auto-deploy, production mutation, and third-party installation remain disabled.
- A PR being ready is not permission to merge. Existing branch protection and required checks remain authoritative.

## Integration boundaries

The controller is designed to coordinate existing components rather than duplicate them:
- `creator_app/global_knowledge` and SearXNG: discovery and provenance.
- `creator_app/global_knowledge/tool_discovery.py`: candidate normalization/ranking.
- `scripts/ai_github_harvester.py`: public GitHub repository signals.
- `scripts/ai_tool_discovery.py`: bounded SearXNG-based public MCP/API/SDK discovery; results remain OBSERVED and non-executable.
- `scripts/ai_provider_capability.py` and `creator_app/dev_assistants`: discover available providers/assistants.
- `creator_app/agnes/execution/phase3`: isolated development execution.
- Existing CI/security/release workflows: measured gates and candidate evidence.
- GitHub: PR review and branch protection.

The current CLI implements evidence orchestration. The new discovery CLI can query a configured SearXNG endpoint and persist read-only candidate records. Neither component invokes an AI coding provider, creates worktrees, opens PRs, or publishes releases. Those are subsequent adapters that must use the existing policy, sandbox, approval, and evidence boundaries.

## Current activation requirements

Before autonomous implementation is enabled:
1. A real AI provider must be authenticated and capability-tested.
2. The sandbox must demonstrate isolation on the target runner; current user-namespace failures must be resolved in the intended runtime.
3. Provider budget, timeout, iteration, and concurrency limits must be enforced.
4. The independent verifier must be a separate execution identity.
5. GitHub PR creation must be restricted to a dedicated feature branch and must not bypass required checks.
6. A full end-to-end run must produce evidence bound to the exact candidate SHA.

Production remains NO-GO until the existing release contract is independently satisfied.
