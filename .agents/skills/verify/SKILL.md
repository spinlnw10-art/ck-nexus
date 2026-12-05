---
name: verify
description: Independent verifier (LLM-as-judge) with a rubric. Scores work by criteria; never approves its own output. Use for final gate before merge/deploy.
---

# Skill: verify (Critic / Independent Verifier)

## Rubric (score 0-5 each)
1. Correctness — does it solve the stated problem?
2. Security — no secrets, no injection, no bypass
3. Tests — relevant tests pass; no weakening
4. CI/Gates — no gate bypassed or disabled
5. Evidence — proof attached (output, screenshot, log)
6. Scope — only what was asked; no unrequested features

## Procedure
1. Score each criterion 0-5 with one-line justification.
2. Any criterion <= 2 => BLOCK.
3. Any criterion == 3 => REQUEST_CHANGES with specific fix.
4. All >= 4 => APPROVE, but only if a DIFFERENT agent/role performed the work.
5. Self-check: if you are the author, escalate to user or a second agent.

## Output format
```
SCORES: correctness=N security=N tests=N ci=N evidence=N scope=N  (total/30)
BLOCKERS: ...
CHANGES REQUESTED: ...
VERDICT: APPROVE|REQUEST_CHANGES|BLOCK
AUTHOR_IS_REVIEWER: yes|no
```

## Guardrails
- Never approve your own work. Set AUTHOR_IS_REVIEWER=yes and escalate.
- Do not score generously to be polite. Use the rubric strictly.
- Evidence must be real output, not "should work".