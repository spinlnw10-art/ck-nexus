# CK-NEXUS Evolution Factory Controller V1

Status: DEVELOPMENT / SIGNED VERIFY IMPLEMENTED / LIVE IDENTITY AND REVIEWER KEYS REQUIRE CONFIGURATION / RELEASE BLOCKED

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
| PULL_REQUEST | Exact head SHA, every required GitHub check successful on that same SHA, and SHA-256 of the exact reviewed PR diff |
| VERIFY | Ed25519 signature from an allow-listed reviewer key, bound to run ID, candidate SHA, exact PR diff digest, expiry, and one-time nonce; reviewer identity must differ from the authenticated run creator |
| RELEASE | Ed25519 owner signature from a separate allow-listed owner key, bound to run ID, exact release subject SHA, canonical Q10-Q16 digest, authorization record ID, expiry, and one-time nonce; Q10-Q16 all PASS |

## Commands

Create a run:

```bash
python scripts/evolution_controller.py create \
  --title "Evaluate MCP Gateway Registry" \
  --objective "Assess a governed read-only integration with CK-NEXUS" \
  --source-sha "$(git rev-parse HEAD)"
```

Run creation now requires a short-lived owner/admin service token in CKNEXUS_EVOLUTION_CREATOR_TOKEN. The controller verifies it with the existing CKNEXUS_OMNI_IDENTITY_SECRET_HEX identity authority secret and stores the verified creator identity in the run. Never place the token or identity secret in Git, command history, evidence JSON, or PR comments.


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
- PULL_REQUEST requires all four currently configured checks to report success on the exact candidate head SHA: `test`, `preflight`, `attack-regression`, and `Block deleted files`. The last check is required by the active default-branch ruleset `24928564` (Copilot review for default branch). Missing, failed, malformed, or mismatched checks are rejected. The controller uses a reviewed configuration snapshot; re-check the live ruleset before changing this list or promoting a release.
- VERIFY accepts only Ed25519 attestations signed by a public key in CKNEXUS_EVOLUTION_VERIFIER_KEYS_JSON. The private key stays on the independent reviewer's machine and is never configured on the CK-NEXUS host.
- The signature binds issuer, allow-listed reviewer GitHub login, name, organization/entity, review record ID, APPROVED outcome, SHA-256 of the completed sign-off form and reviewer notes, run ID, VERIFY stage, candidate SHA, exact PR diff SHA-256, VERIFIED result, issue/expiry times, and a random one-time nonce. Reviewer GitHub login must match the allow-listed key ID. Attestations expire within 15 minutes; nonce reuse is rejected transactionally.
- The reviewer key ID must differ from both the authenticated creator agent ID and service ID. A reviewer name or unsigned JSON cannot unlock VERIFY.
- RELEASE rejects caller-supplied owner_approval booleans. It requires an Ed25519 owner attestation from CKNEXUS_EVOLUTION_OWNER_KEYS_JSON, bound to the run ID, exact release subject SHA, canonical Q10-Q16 evidence digest, owner identity, authorization record ID, expiry, and one-time nonce. Q10-Q16 must all be PASS.
- Auto-merge, auto-deploy, production mutation, and third-party installation remain disabled.
- Structured evidence hashes detect modification but do not authenticate the producer. Creator identity is derived from a signed owner/admin service token; reviewer identity is derived from the trusted Ed25519 key registry. Production activation must still use trusted CI/API adapters and independently authenticated evidence sources.


## Independent verifier setup

Generate the reviewer's key pair on a separate, trusted reviewer device. Keep the private key outside the repository; key generation refuses to overwrite files.

    python scripts/evolution_verifier.py keygen --key-id REVIEWER_GITHUB_LOGIN --private-key-out "$HOME/.ck-nexus/REVIEWER_GITHUB_LOGIN.key" --public-key-out "$HOME/.ck-nexus/REVIEWER_GITHUB_LOGIN.pub"

Copy only the public key value into the CK-NEXUS host's protected environment configuration as JSON:

    CKNEXUS_EVOLUTION_VERIFIER_KEYS_JSON='{"REVIEWER_GITHUB_LOGIN":"BASE64URL_PUBLIC_KEY"}'

The host also needs the existing identity authority's CKNEXUS_OMNI_IDENTITY_SECRET_HEX and a short-lived owner/admin token supplied through CKNEXUS_EVOLUTION_CREATOR_TOKEN. Do not commit either value.

The reviewer must independently obtain and inspect the exact PR diff and save review findings/notes in a local text file. Use the reviewer's actual GitHub login as the key ID; it must match the GitHub login claimed in the signed record. The signer hashes both files locally and requires an explicit APPROVED outcome:

    python scripts/evolution_verifier.py sign --key-id REVIEWER_GITHUB_LOGIN --private-key-file "$HOME/.ck-nexus/reviewer.key" --run-id EVO_RUN_ID --candidate-sha FULL_CANDIDATE_SHA --review-record-id CKNEXUS-REVIEW-UNIQUE_ID --reviewer-name "Reviewer Full Name" --reviewer-github-id REVIEWER_GITHUB_LOGIN --reviewer-organization "Organization or blank" --review-outcome APPROVED --review-notes-file ./review-notes.txt --review-form-file ./completed-signoff.md --diff-file ./reviewed-pr.diff --confirm-reviewed

The command emits the complete JSON evidence object for the VERIFY stage. Transfer that signed JSON to the CK-NEXUS host over an approved secure channel and record it with scripts/evolution_controller.py record --run-id EVO_RUN_ID --stage VERIFY. The one-time nonce is committed in the same SQLite transaction as the evidence. A successful VERIFY advances only to RELEASE; it does not merge, deploy, or authorize production changes. RELEASE still requires a separate owner approval and current Q10-Q16 evidence.

## Owner release authorization

Release authorization is a separate signed action; a checked box or owner_approval=true field is not accepted. Generate the owner's Ed25519 key on the owner's trusted device (the private key must never be copied to the CK-NEXUS host). The owner key ID must equal the owner's GitHub login:

    python scripts/evolution_verifier.py keygen --key-id OWNER_GITHUB_LOGIN --private-key-out "$HOME/.ck-nexus/owner-release.key" --public-key-out "$HOME/.ck-nexus/owner-release.pub"

Configure only the public key in the protected CK-NEXUS environment:

    CKNEXUS_EVOLUTION_OWNER_KEYS_JSON='{"OWNER_GITHUB_LOGIN":"BASE64URL_PUBLIC_KEY"}'

Prepare a JSON file containing exactly Q10 through Q16, each set to PASS. The owner must inspect the exact release subject and the evidence, then sign on the separate trusted device:

    python scripts/evolution_release_authorizer.py sign --key-id OWNER_GITHUB_LOGIN --private-key-file "$HOME/.ck-nexus/owner-release.key" --run-id EVO_RUN_ID --release-subject-sha FULL_RELEASE_COMMIT_SHA --authorization-record-id CKNEXUS-RELEASE-UNIQUE_ID --owner-name "Owner Full Name" --owner-github-id OWNER_GITHUB_LOGIN --q10-q16-file ./q10-q16.json --confirm-release

Transfer the resulting signed JSON to the CK-NEXUS host over an approved secure channel and record it as the RELEASE stage evidence. The controller verifies the owner signature and consumes its nonce transactionally. The owner key's association with the named owner must be verified when the public key is provisioned. The signed name is an assertion, not proof of a person's legal identity.

## Development and independent-review sign-off

Use [Development and Independent Review Sign-off](DEVELOPMENT_INDEPENDENT_REVIEW_SIGNOFF.md) for a candidate-specific human record. It separates developer attribution, independent reviewer outcome, evidence references, and final owner release authorization. Only an APPROVED review may produce the controller's VERIFIED Ed25519 attestation; conditional approval, requested changes, and rejection remain non-passing until a fresh candidate is reviewed. The human form does not replace cryptographic verification, current CI evidence, or the separate RELEASE gate.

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
4. Configure the creator identity secret/token and at least one independent reviewer's public key. Generate the reviewer's private key on a separate machine; never store it on the CK-NEXUS host.
5. GitHub PR creation must be restricted to a dedicated feature branch and must not bypass required checks.
6. A full end-to-end run must produce evidence bound to the exact source revision.

Production remains NO-GO until the existing release contract is independently satisfied.
