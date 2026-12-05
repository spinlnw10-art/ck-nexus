---
name: plan
description: Produce a structured plan before acting. Use for multi-step tasks, code changes spanning multiple files, or any request needing coordination.
---

# Skill: plan

## When to use
- Task has more than one step or touches multiple files
- Request is ambiguous and needs clarification before action
- User asks to "plan", "design", or "break down"

## Inputs
- `goal`: the user's stated objective
- `constraints`: optional limits (time, files, approvals required)

## Procedure
1. Restate the goal in one sentence.
2. List assumptions (max 5). Flag any that need user confirmation.
3. Decompose into a DAG of steps. Each step: `{id, action, files, depends_on[], risk}`.
4. Identify which steps need human approval (mutations, deploy, secrets).
5. Output the plan as a checklist. Do NOT start executing until approved if any step is high-risk.
6. After approval, execute step-by-step, updating status per step.

## Output format
```
GOAL: ...
ASSUMPTIONS: ...
STEPS:
  - [ ] id: ... action: ... files: [...] depends: [...] risk: low|med|high
APPROVAL NEEDED: ...
```

## Guardrails
- Never plan to weaken tests, CI, or security controls.
- If a step requires a secret, mark it and stop — ask user to set it, never paste.
- Keep plan under 30 steps; split larger work into phases.