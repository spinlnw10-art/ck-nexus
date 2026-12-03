# CK-NEXUS Auto-Communication Room - Handoff

Updated: 2026-12-04 UTC

## Mission and boundaries

Continue the Auto-Communication Room work on Draft PR #450. The room is a bounded, suggestion-only coordination path. Keep production_status=NO-GO, external_mutation_authorized=false, and release_evidence=false. Do not merge, deploy, release, or modify production state without separate explicit approval.

Never edit branch publish/pr-449-workspace-worker. Its worktree at /workspace/ck-nexus is separate and has pre-existing user changes. All current Auto-Comm Room edits are isolated in /workspace/ck-nexus-auto-comm-room.

## Git target and current revision

- Repository: spinlnw10-art/ck-nexus
- PR: https://github.com/spinlnw10-art/ck-nexus/pull/450
- PR state at last verification: open, Draft, not merged
- PR head branch: fix/pr449-coderabbit
- Exact remote PR head: cd9963bcc1c6d9f1ccf284005eff004f291022b8
- Previous remote head: 8bf18747fd47d9f9ed427d529b3cd25126ffe229
- Base branch: main
- Local working branch: fix/auto-comm-room-consensus
- Local HEAD: deca6cc6760cea35d393b9b0a4af961e3638752b
- Local tree: 8e2532e15f572fe4545449b2f26238ac9648bb4d
- Remote PR tree at cd9963b: 8e2532e15f572fe4545449b2f26238ac9648bb4d (exact tree match verified)
- The local and remote commit histories differ because the VPS Git push lacked HTTPS credentials. The remote branch was updated through the authorized GitHub connection with a fast-forward compare-and-swap against the previously observed head. Before further edits, fetch the remote branch and create a fresh isolated worktree from the exact remote head; do not force-push.

## Implemented changes in this continuation

1. Conflict matching uses complete case-insensitive words/phrases. Consensus requires at least two distinct successful responders; error messages do not count.
2. Room histories merge SQLite and in-memory bus messages, deduplicating by message ID with durable-store preference.
3. Idempotency keys are namespaced by room ID before reaching the message bus.
4. Default participant expansion excludes the sender and enforces the 20-participant limit after expansion. The returned participant list also explicitly removes the sender.
5. SQLite connections are explicitly closed. Recent status reads request at most 100 durable messages at the database query.
6. MCP room tools are async wrappers and move synchronous storage/history work to worker threads.
7. Room DB and live-feed paths are fixed under the service user's ~/.local/share/ck-nexus; caller and environment path overrides are removed. The application directory is owner-only (0700); database and feed files are created owner-only (0600).
8. The existing room database was migrated to the fixed private path. Verification found 554 messages across 144 rooms, including 24 live-dev messages. The source database was not deleted as part of this check.
9. Evolution controller persists implementation identity from IMPLEMENT evidence, rejects a same-identity reviewer, validates result admissibility before locking a stage, requires one successful exit code per non-empty command, and treats repeated advance on COMPLETE as idempotent.
10. Discovery type detection matches cli, mcp, and sdk as complete tokens. Empty discovery is a valid recorded observation. The local discovery script continues through all tracks and reports unexpected failures after cleanup.
11. AI Product Factory discovery is non-blocking so deterministic tests and lint still run. Agent instructions distinguish runtime tasks from research-only deliverables.
12. Documentation now describes actual SQLite persistence and the in-memory secret-redaction boundary.

## Verification evidence

Verified on the isolated working tree whose tree SHA matches the remote PR head:

- Full pytest suite: 1,051 passed, 2 skipped, 12 existing deprecation warnings.
- Ruff: passed (ruff check .).
- Python compileall for main.py, creator_app, services, and scripts: passed.
- scripts/secret_scan.py: passed across 894 tracked files.
- Bandit across creator_app, services, and main.py: 489 LOW findings, zero MEDIUM/HIGH findings.
- git diff --check: passed.
- Targeted room/live-room tests: 63 passed.
- Targeted MCP room tests after explicit sender exclusion: 26 passed.
- Private storage verification: /home/ckdev/.local/share/ck-nexus mode 0700; rooms.sqlite3 mode 0600.
- Earlier loopback-only MCP Streamable HTTP smoke test verified room and live-feed tools; temporary test server/data were stopped and removed.

These are local verification results for the exact tree now on the PR. GitHub Actions and CodeQL were queued/in progress at the last check and are not yet green evidence.

## Remaining work

1. Monitor all required GitHub Actions and CodeQL on exact head cd9963bcc1c6d9f1ccf284005eff004f291022b8.
2. Re-check CodeRabbit threads and SonarCloud after new-head analysis. Do not suppress checks; fix valid findings.
3. Confirm whether any CodeQL path alerts remain on the fixed, non-caller-configurable storage paths.
4. Update this handoff with final CI/security conclusions and evidence timestamp.
5. Keep PR #450 Draft and unmerged until separately authorized.

## Credential and environment rules

- Never print or commit API keys, SSH private keys, passwords, or provider secrets.
- Do not paste secrets into chat. Use the approved secret store/UI only.
- Do not change existing provider credential files as part of this PR.
- Do not claim merge, deployment, or production readiness.
