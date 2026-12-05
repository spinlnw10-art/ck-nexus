---
name: review
description: Independent code review as a separate critic. Use before merging or when asked to review. Never let the author approve their own work.
---

# Skill: review

## When to use
- Before merging a PR
- When user asks for review / audit
- After a significant change

## Procedure
1. Read the diff (git diff base..head). Do not trust the author's summary alone.
2. Check: correctness, security (OWASP top 10), performance, test coverage, docs.
3. For each finding: `{severity: blocker|major|minor|nit, file:line, issue, suggested_fix}`.
4. Run the critic rubric (see `.agents/skills/verify/SKILL.md`) for a scored verdict.
5. Verdict: APPROVE | REQUEST_CHANGES | BLOCK. Include rationale.

## Output format
```
VERDICT: ...
FINDINGS:
  - [severity] file:line — issue — fix
SCORES: correctness=X security=X tests=X ...
```

## Guardrails
- Author cannot be the sole reviewer. If only one agent, escalate to user.
- Block on any secret in code, any test weakening, any CI gate bypass.
- Do not approve based on "it builds" alone.