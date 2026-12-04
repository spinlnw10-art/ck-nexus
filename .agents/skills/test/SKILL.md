---
name: test
description: Run and interpret tests. Use to verify changes, reproduce bugs, or establish a baseline. Never weaken tests to make them pass.
---

# Skill: test

## When to use
- After any code change
- To reproduce a reported bug
- To establish a baseline before refactoring

## Procedure
1. Detect test runner from `pyproject.toml` / `package.json` / `Cargo.toml`.
2. Run the narrowest relevant test command first (single file or test name).
3. If pass: report count + duration. If fail: capture full traceback, identify root cause (not symptom).
4. Never skip, xfail, or weaken assertions to make a failing test pass.
5. If a test is genuinely wrong, explain why and get explicit approval before changing it.
6. Re-run only the affected test after a fix.

## Output format
```
RUNNER: ...
COMMAND: ...
RESULT: PASS|FAIL
COUNTS: passed=N failed=N skipped=N
ROOT CAUSE (if fail): ...
NEXT: ...
```

## Guardrails
- Do not run the entire suite when a focused test suffices.
- Preserve the tested command's exit status (pipefail).
- Report checks that failed or could not run as limitations.