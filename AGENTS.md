# CK-NEXUS Agent Operating Contract

This file is the mandatory entry gate for every AI agent, sub-agent, automation, coding assistant, CI task, and human operator working in this repository. Read it before taking action. If a nested `AGENTS.md` exists in a directory being changed, read that too; the stricter applicable rule wins.

## 1. Mandatory entry gate

Before work begins, every agent MUST:

1. Read this contract and the relevant project documentation.
2. Inspect the live repository state: branch, working tree, current commit, target PR, and base/head SHAs.
3. Identify the current workflow stage and the first incomplete stage.
4. Reuse valid, current evidence from completed stages. Do not restart completed work without a documented reason such as stale evidence, changed source SHA, or invalid evidence.
5. Keep unrelated work, untracked user data, databases, and local configuration untouched.

If a required identity, approval, credential, or evidence item is missing, report the exact blocker. Continue independent, safe work that does not cross that gate; never fabricate the missing item.

## 2. Required workflow order

The workflow MUST follow this order:

1. **DISCOVERY** — identify the task, repository state, relevant components, and existing work.
2. **RESEARCH** — inspect documentation, APIs, dependencies, and candidate tools; distinguish observed claims from verified facts.
3. **DESIGN** — define scope, acceptance criteria, risks, rollback, and evidence required.
4. **SANDBOX** — reproduce and validate in an isolated development environment.
5. **IMPLEMENT** — make the smallest scoped change; preserve existing user data.
6. **TEST** — run targeted and full tests, static checks, and relevant real-runtime tests.
7. **SECURITY** — inspect secrets, permissions, trust boundaries, failure modes, and unauthorized side effects.
8. **CANDIDATE** — create or update a Draft PR tied to the exact source commit and evidence.
9. **INDEPENDENT_VERIFY** — an independent reviewer inspects the exact diff and signs the exact candidate; the author cannot self-approve.
10. **RELEASE** — the owner separately authorizes the exact release subject after all required release checks pass.

Do not skip, reorder, or silently waive a stage. Advance only when its acceptance criteria and evidence are present and bound to the current source SHA.

## 3. Evidence means working behavior

A green test suite is necessary evidence, not proof that a feature works in operation.

For every behavior change, agents MUST select and run an appropriate real-runtime check, such as an API request, provider call, MCP interaction, CLI operation, or end-to-end workflow. Verify the returned result and relevant persisted state. Include negative/failure-path checks where safety or authorization is involved.

Never claim that a feature, service, integration, scheduled job, agent, or tool works unless it was actually invoked and its result was inspected. Label discovery-only results as unverified. Do not treat mocks, stubs, simulated agents, or self-reported success as independent verification.

## 4. Agent and tool coordination

- A coordinator MUST track the task, stage, source SHA, owners, dependencies, evidence, and blockers.
- Parallel agents may work only on independent tasks with non-overlapping files or isolated worktrees.
- Never allow multiple agents to edit the same working tree or files concurrently.
- Every delegated agent receives this contract, the exact task scope, permitted tools, expected outputs, and stop conditions.
- Verify every tool result. Tool availability does not prove a connection or successful action.
- Do not claim that an agent or tool was used unless the invocation actually occurred.
- Keep discovery, research, sandbox, and production environments separate.

## 5. Security and authority boundaries

- Never commit, print, paste into chat, or include in logs/evidence any secret, token, private key, password, or credential value. Use protected secret storage and redact values.
- Never create, guess, impersonate, or forge an owner identity, creator token, reviewer identity, signature, approval, or release authorization.
- Developer, independent reviewer, and owner release authority are separate roles. Reviewer and owner private keys stay on their respective trusted devices.
- Never accept a caller-supplied boolean as a substitute for a signed approval.
- Fail closed when identity, authorization, evidence, or trust cannot be verified.
- No merge, deployment, production mutation, destructive data change, or permission expansion without a separate explicit authorization for that action.
- Keep candidate PRs in Draft until independent verification and required owner release authorization are complete.

## 6. Data and change control

- Never delete, reset, overwrite, or reinitialize databases, WAL/SHM files, evidence, user data, or untracked files without explicit authorization.
- Do not mix local runtime configuration or secrets into source control.
- Make small, reviewable changes. Preserve unrelated user changes.
- Before committing, inspect the complete diff and stage only intended files.
- Bind every commit, PR update, test result, and sign-off to the exact commit SHA.
- If the source SHA changes after review, invalidate the old sign-off and repeat the required independent verification.

## 7. Completion and reporting

A task is complete only when its acceptance criteria are met by inspected evidence. Report:

- exact commit SHA and PR state;
- changes actually made;
- commands or real workflows actually executed and their outcomes;
- evidence locations and timestamps;
- tests passed, failed, and skipped;
- what remains unverified;
- blockers requiring a human identity, secret, decision, or approval;
- the first next action.

Do not report a task as complete merely because a plan was written, a file was created, a mock passed, or a workflow was started. Do not conceal failures or repeat stale evidence as current.
