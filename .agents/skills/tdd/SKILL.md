---
name: tdd
description: Test-driven development. Write a failing test first, then minimal code to pass, then refactor. Use for new features and bug fixes.
---

# Skill: tdd

## Procedure
1. Write a failing test that captures the desired behavior.
2. Run it — confirm it fails for the right reason.
3. Write the minimal code to make it pass.
4. Run tests — confirm green.
5. Refactor while keeping tests green.
6. Never skip the red step; a test that passes immediately proves nothing.

## Guardrails
- Do not write implementation before the failing test.
- Do not weaken the test to make it pass.
- Keep each cycle small (one behavior per test).