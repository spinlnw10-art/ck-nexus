# CK-NEXUS Evolution Factory Controller V1

Status: DEVELOPMENT / PARTIALLY IMPLEMENTED / VERIFY AND RELEASE BLOCKED

## Purpose

Provide one deterministic, evidence-gated state machine that coordinates the existing AI Product Factory, Tool Discovery, Global Knowledge, AGNES sandbox, test/security workflows, independent verification, and GitHub candidate process.

The controller stores run state and structured evidence in a fixed SQLite database. Each stage has a strict schema, stage ordering, and evidence hash bound to the baseline or candidate commit SHA. SQLite transactions serialize concurrent state transitions.

## Pipeline

`DISCOVERY -> RESEARCH -> DESIGN -> SANDBOX -> IMPLEMENT -> TEST -> SECURITY -> GITHUB_CANDIDATE -> PULL_REQUEST -> VERIFY -> RELEASE`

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
| PULL_REQUEST | Exact head SHA and every configured required GitHub check (`test`, `preflight`, `attack-regression`) successful on that same SHA |
| VERIFY | Blocked until a cryptographically authenticated independent verifier identity is configured |
| RELEASE | Explicit owner approval, exact release subject, Q10-Q16 all PASS |

## Commands

Create a run:

```bash
python scripts/evolution_controller.py create \
  --title "Evaluate MCP Gateway Registry" \
  --objective "Assess a governed read-only integration with CK-NEXUS" \
  --source-sha "$(git rev-parse HEAD)"
```

Record JSON evidence for the current stage:

```bash
python scripts/evolution_controller.py record \
  --run-id EVO_RUN_ID --stage DISCOVERY \
  --evidence-json '{"subject_sha":"FULL_BASE_SHA","sources":["https://example.org"],"observed_at":"UTC_TIMESTAMP","candidate_count":1,"result":"PASS"}'
```

For larger evidence objects, pipe JSON to standard input instead of placing it in a command argument. Evidence is stored in the fixed SQLite ledger, not in caller-selected filesystem paths.

Advance only after evidence has been accepted:

```bash
python scripts/evolution_controller.py advance --run-id EVO_RUN_ID
python scripts/evolution_controller.py status --run-id EVO_RUN_ID
```

## Authority and safety

- The controller never executes arbitrary shell commands or installs external software.
- External repositories, README files, tool descriptions, prompts, and search results are untrusted data.
- Discovery and approval are separate. A high relevance score does not grant trust or execution permission.
- Run IDs are validated and used only as parameterized database keys; the controller has one fixed SQLite storage path.
- Evidence payloads are hashed and bound to the exact baseline or candidate SHA; altered evidence invalidates a transition.
- TEST requires every recorded command exit code to be zero and regression_result=PASS.
- SECURITY requires secret, dependency, and static-analysis results to be PASS.
- A draft GitHub candidate may be opened only after TEST and SECURITY have passed.
- PULL_REQUEST requires all three controller-configured required checks to report success, with each check record explicitly bound to the exact candidate head SHA; missing, failed, malformed, or mismatched checks are rejected.
- VERIFY is fail-closed: a caller-supplied reviewer name is not authentication. Evidence is rejected until a cryptographically authenticated verifier adapter proves a separate execution identity.
- RELEASE requires owner_approval=true and current Q10-Q16 PASS evidence bound to the exact release subject.
- Auto-merge, auto-deploy, production mutation, and third-party installation remain disabled.
- Structured evidence hashes detect modification but do not authenticate the producer. The VERIFY stage therefore remains closed until a trusted cryptographic identity adapter is implemented and independently reviewed. Production activation must use trusted CI/API adapters and independently authenticated evidence sources.

## Integration boundaries

- `creator_app/global_knowledge` and SearXNG: discovery and provenance.
- `creator_app/global_knowledge/tool_discovery.py`: candidate normalization/ranking.
- `scripts/ai_github_harvester.py`: public GitHub repository signals.
- `scripts/ai_tool_discovery.py`: bounded SearXNG-based public MCP/API/SDK discovery; results remain OBSERVED and non-executable.
- `scripts/ai_provider_capability.py` and `creator_app/dev_assistants`: discover available providers/assistants.
- `creator_app/agnes/execution/phase3`: isolated development execution.
- Existing CI/security/release workflows: measured gates and candidate evidence.
- GitHub: PR review and branch protection.

The current controller implements evidence orchestration and the discovery CLI can query a configured SearXNG endpoint. On the development host, SearXNG runs in a separate Docker Compose project bound only to 127.0.0.1:8888; scripts/run_local_discovery.sh captures three research tracks and the host cron runs it every six hours. These local artifacts are not automatically pushed to GitHub. Neither component invokes an AI coding provider, creates worktrees, opens PRs, or publishes releases. Those remain subsequent adapters that must use the existing policy, sandbox, approval, and evidence boundaries.

## Current activation requirements

1. A real AI provider must be authenticated and capability-tested.
2. The sandbox must demonstrate isolation on the target runner.
3. Provider budget, timeout, iteration, and concurrency limits must be enforced.
4. The independent verifier must be a separate execution identity authenticated by a trusted signature/identity provider; until that adapter exists, the run remains BLOCKED at VERIFY and cannot become release-eligible.
5. GitHub PR creation must be restricted to a dedicated feature branch and must not bypass required checks.
6. A full end-to-end run must produce evidence bound to the exact source revision.

Production remains NO-GO until the existing release contract is independently satisfied.
