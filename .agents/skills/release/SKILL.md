---
name: release
description: Prepare a release. Version bump, changelog, tag, deploy checklist. Use only when owner explicitly authorizes release/deploy.
---

# Skill: release

## Procedure
1. Confirm authorization: owner explicitly requested release/deploy.
2. Verify all tests pass and CI green on the target commit.
3. Bump version per semver. Update CHANGELOG.
4. Tag the commit. Do not push tag without authorization.
5. Deploy only to the environment owner authorized (preview first, then production).
6. Verify post-deploy: health, auth flow, data isolation, console errors.

## Guardrails
- No deploy without explicit authorization.
- Never deploy from a dirty worktree.
- Production deploy requires separate approval from preview.