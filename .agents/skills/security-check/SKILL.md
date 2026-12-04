---
name: security-check
description: Security audit before merge/deploy. OWASP top 10, secrets, injection, auth bypass. Use on any change touching auth, input, SQL, or external calls.
---

# Skill: security-check

## Procedure
1. Search for secrets in code/diff. Block if found.
2. Check inputs: validation, parameterized SQL, no shell injection.
3. Check auth: every private route has getUser; scope queries by user.sub.
4. Check CORS/CSRF: mutations require isSameOriginRequest.
5. Check dependencies for known CVEs.
6. Output findings with severity.

## Output
```
FINDINGS:
  - [severity] file:line — issue — fix
VERDICT: PASS|FAIL
```

## Guardrails
- Fail on any secret, any SQL string concat, any unauthenticated mutation.
- Do not mark PASS if a check could not run.