#!/usr/bin/env python3
"""Verify the required GitHub governance controls for the canonical ``main`` branch.

This script is read-only: it performs GET requests only and never mutates branch
protection, rulesets or repository settings. Repository rulesets are readable for
public repositories, so the ruleset checks work without a token. Classic branch
protection needs push/admin permission, so it is inspected only when
``GITHUB_TOKEN`` (or ``GH_TOKEN``) is present in the environment. The token is
never printed, logged or written to disk.

Exit codes:
    0  every required control is enforced
    1  at least one required control is missing or weaker than required
    2  no control failed, but some controls could not be inspected
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any

API_ROOT = "https://api.github.com"
DEFAULT_REPOSITORY = "spinlnw10-art/ck-nexus"
DEFAULT_BRANCH = "main"
DEFAULT_REQUIRED_CHECKS = ("test", "preflight", "attack-regression")
TIMEOUT_SECONDS = 20

PASS = "PASS"
FAIL = "FAIL"
BLOCKED = "BLOCKED"

Results = list[tuple[str, str]]


def _request(url: str, token: str | None) -> tuple[int, Any]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "ck-nexus-main-protection-check",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            body = response.read().decode("utf-8") or "null"
            return response.status, json.loads(body)
    except urllib.error.HTTPError as error:
        return error.code, None


def _evaluate_branch(branch: dict[str, Any], name: str) -> str:
    sha = str((branch.get("commit") or {}).get("sha") or "unknown")[:12]
    protected = "true" if branch.get("protected") else "false"
    return f"{name} protected={protected} at {sha}"


def _rule(rules: list[dict[str, Any]], rule_type: str) -> dict[str, Any] | None:
    for rule in rules:
        if rule.get("type") == rule_type:
            return rule
    return None


def _status_check_contexts(parameters: dict[str, Any]) -> set[str]:
    return {
        str(context.get("context", ""))
        for context in parameters.get("required_status_checks") or []
        if context.get("context")
    }


def _evaluate_ruleset(detail: dict[str, Any], branch_name: str) -> tuple[Results, set[str]]:
    name = str(detail.get("name") or detail.get("id") or "ruleset")
    rules = detail.get("rules") or []
    results: Results = []
    enforced_contexts: set[str] = set()

    deletion_blocked = _rule(rules, "deletion") is not None
    results.append(
        (
            PASS if deletion_blocked else FAIL,
            f"ruleset {name}: branch deletion {'blocked' if deletion_blocked else 'not blocked'}",
        )
    )
    force_push_blocked = _rule(rules, "non_fast_forward") is not None
    results.append(
        (
            PASS if force_push_blocked else FAIL,
            f"ruleset {name}: force pushes {'blocked' if force_push_blocked else 'not blocked'}",
        )
    )
    pull_request = _rule(rules, "pull_request")
    if pull_request is None:
        results.append((FAIL, f"ruleset {name}: pull requests are not required before merge"))
    else:
        parameters = pull_request.get("parameters") or {}
        approvals = parameters.get("required_approving_review_count", 0)
        results.append((PASS, f"ruleset {name}: pull requests required (approvals={approvals})"))
    checks = _rule(rules, "required_status_checks")
    if checks is None:
        results.append((FAIL, f"ruleset {name}: required status checks are not enforced"))
    else:
        parameters = checks.get("parameters") or {}
        contexts = _status_check_contexts(parameters)
        enforced_contexts = contexts
        if contexts:
            results.append(
                (PASS, f"ruleset {name}: required status checks: {', '.join(sorted(contexts))}")
            )
        else:
            results.append((FAIL, f"ruleset {name}: required status checks list is empty"))
        strict = bool(parameters.get("strict_required_status_checks_policy"))
        results.append(
            (
                PASS if strict else FAIL,
                f"ruleset {name}: up-to-date before merge "
                f"{'required' if strict else 'not required'}",
            )
        )
    return results, enforced_contexts


def _evaluate_protection(protection: dict[str, Any]) -> tuple[Results, set[str]]:
    results: Results = []
    enforced_contexts: set[str] = set()
    checks = protection.get("required_status_checks") or {}
    enforcement = str(checks.get("enforcement_level") or "off")
    contexts = _status_check_contexts(checks)
    if enforcement == "off":
        results.append((FAIL, "classic protection: required status check enforcement is off"))
    else:
        enforced_contexts = contexts
        message = ", ".join(sorted(contexts)) or "no context"
        results.append((PASS, f"classic protection: required status checks enforced: {message}"))
    strict = bool(checks.get("strict"))
    results.append(
        (
            PASS if strict else FAIL,
            "classic protection: up-to-date before merge "
            f"{'required' if strict else 'not required'}",
        )
    )
    pull_requests = protection.get("required_pull_request_reviews")
    results.append(
        (
            PASS if pull_requests else FAIL,
            "classic protection: pull requests "
            f"{'required' if pull_requests else 'not required'} before merge",
        )
    )
    force_pushes = (protection.get("allow_force_pushes") or {}).get("enabled")
    results.append(
        (
            PASS if not force_pushes else FAIL,
            f"classic protection: force pushes {'allowed' if force_pushes else 'blocked'}",
        )
    )
    deletions = (protection.get("allow_deletions") or {}).get("enabled")
    results.append(
        (
            PASS if not deletions else FAIL,
            f"classic protection: branch deletion {'allowed' if deletions else 'blocked'}",
        )
    )
    return results, enforced_contexts


def _ruleset_applies(detail: dict[str, Any], branch_name: str) -> bool:
    ref_name = (detail.get("conditions") or {}).get("ref_name") or {}
    includes = {str(item) for item in ref_name.get("include") or []}
    return bool(
        includes
        & {
            f"refs/heads/{branch_name}",
            f"refs/heads/{branch_name}/*",
            "~DEFAULT_BRANCH",
            "~ALL",
        }
    )


def _read_rulesets(
    repository: str, branch_name: str, token: str | None
) -> tuple[Results, set[str], bool]:
    results: Results = []
    enforced_contexts: set[str] = set()
    status, rulesets = _request(f"{API_ROOT}/repos/{repository}/rulesets", token)
    if status in (403, 404):
        return results, enforced_contexts, False
    if status != 200 or not isinstance(rulesets, list):
        results.append((BLOCKED, f"cannot read repository rulesets: HTTP {status}"))
        return results, enforced_contexts, False
    matched = False
    for ruleset in rulesets:
        if ruleset.get("target") != "branch":
            continue
        if ruleset.get("enforcement") != "active":
            continue
        detail_status, detail = _request(
            f"{API_ROOT}/repos/{repository}/rulesets/{ruleset.get('id')}", token
        )
        if detail_status != 200 or not isinstance(detail, dict):
            results.append(
                (BLOCKED, f"cannot read ruleset {ruleset.get('id')}: HTTP {detail_status}")
            )
            continue
        if not _ruleset_applies(detail, branch_name):
            continue
        matched = True
        ruleset_results, ruleset_contexts = _evaluate_ruleset(detail, branch_name)
        results.extend(ruleset_results)
        enforced_contexts |= ruleset_contexts
    if not matched:
        results.append((FAIL, f"no active ruleset applies to refs/heads/{branch_name}"))
    return results, enforced_contexts, True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", default=DEFAULT_REPOSITORY, help="owner/repo to inspect")
    parser.add_argument("--branch", default=DEFAULT_BRANCH, help="branch to verify")
    parser.add_argument(
        "--required-check",
        action="append",
        dest="required_checks",
        default=None,
        help="required status check context (repeatable)",
    )
    arguments = parser.parse_args(argv)
    required_checks = tuple(arguments.required_checks or DEFAULT_REQUIRED_CHECKS)
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    repository = arguments.repository.strip("/")
    branch_name = arguments.branch
    results: Results = []
    enforced_contexts: set[str] = set()
    unreadable: list[str] = []

    status, branch = _request(f"{API_ROOT}/repos/{repository}/branches/{branch_name}", token)
    if status != 200 or not isinstance(branch, dict):
        print(f"[{BLOCKED}] cannot read branch {branch_name} of {repository}: HTTP {status}")
        return 2
    sha = str((branch.get("commit") or {}).get("sha") or "unknown")
    print(f"[INFO] {_evaluate_branch(branch, branch_name)}")

    ruleset_results, ruleset_contexts, rulesets_readable = _read_rulesets(
        repository, branch_name, token
    )
    results.extend(ruleset_results)
    enforced_contexts |= ruleset_contexts
    if not rulesets_readable:
        unreadable.append("repository rulesets")

    protection_results: Results = []
    if token:
        status, protection = _request(
            f"{API_ROOT}/repos/{repository}/branches/{branch_name}/protection", token
        )
        if status == 200 and isinstance(protection, dict):
            protection_results, protection_contexts = _evaluate_protection(protection)
            enforced_contexts |= protection_contexts
        else:
            unreadable.append(f"classic branch protection (HTTP {status})")

    results.extend(protection_results)
    if (
        protection_results
        or ruleset_contexts
        or any(
            "required status checks:" in message and state == PASS
            for state, message in ruleset_results
        )
    ):
        missing = sorted(set(required_checks) - enforced_contexts)
        if missing:
            results.append((FAIL, f"required check contexts not enforced: {', '.join(missing)}"))
        else:
            results.append((PASS, "all required check contexts are enforced"))

    if unreadable:
        results.append((BLOCKED, f"could not inspect: {', '.join(unreadable)}"))

    some_enforced = any(state == PASS for state, _ in results)
    for state, message in results:
        print(f"[{state}] {message}")
    print(f"branch_head={sha}")
    if any(state == FAIL for state, _ in results):
        return 1
    if any(state == BLOCKED for state, _ in results) or not some_enforced:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
