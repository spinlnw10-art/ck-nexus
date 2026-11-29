"""Repository-wide pytest hooks for host-capability markers.

Some tests exercise real host facilities (a ``git`` binary for worktrees,
unprivileged Linux user namespaces for the sandbox runner, a Docker daemon).
On hosts that lack a facility, those tests are skipped with an explicit reason
instead of failing for an environmental cause.

Skipping must never hide a regression in CI. Set ``CK_TEST_REQUIRE_TOOLS`` to a
comma-separated list (``git``, ``userns``, ``docker``) and any marked test whose
facility is missing FAILS instead of skipping. CI sets ``CK_TEST_REQUIRE_TOOLS``
for every facility that its runner provides.
"""

from __future__ import annotations

import functools
import os
import shutil
import subprocess

import pytest

REQUIRE_ENV = "CK_TEST_REQUIRE_TOOLS"
_PROBE_TIMEOUT_SECONDS = 15


@functools.cache
def _probe_git() -> str | None:
    """Return None when git is usable, else the reason it is not."""
    exe = shutil.which("git")
    if exe is None:
        return "git executable not found on PATH"
    try:
        proc = subprocess.run(  # noqa: S603 - fixed argv, no shell
            [exe, "--version"],
            capture_output=True,
            timeout=_PROBE_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"git probe failed: {type(exc).__name__}"
    if proc.returncode != 0:
        return f"git --version exited with {proc.returncode}"
    return None


@functools.cache
def _probe_userns() -> str | None:
    """Mirror LinuxNamespaceRunner.health(): ``unshare -Urmpn --fork /bin/true``."""
    exe = shutil.which("unshare")
    if exe is None:
        return "unshare executable not found on PATH"
    try:
        proc = subprocess.run(  # noqa: S603 - fixed argv, no shell
            [exe, "-Urmpn", "--fork", "/bin/true"],
            capture_output=True,
            timeout=_PROBE_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"unshare probe failed: {type(exc).__name__}"
    if proc.returncode != 0:
        detail = proc.stderr.decode(errors="replace").strip()[:200]
        return f"unprivileged user namespaces unavailable: {detail}"
    return None


@functools.cache
def _probe_docker() -> str | None:
    """Return None when a Docker daemon answers ``docker info``."""
    exe = shutil.which("docker")
    if exe is None:
        return "docker executable not found on PATH"
    try:
        proc = subprocess.run(  # noqa: S603 - fixed argv, no shell
            [exe, "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            timeout=_PROBE_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"docker probe failed: {type(exc).__name__}"
    if proc.returncode != 0:
        return "docker daemon is not reachable"
    return None


_FACILITIES = {
    "requires_git": ("git", _probe_git),
    "requires_userns": ("userns", _probe_userns),
    "requires_docker": ("docker", _probe_docker),
}


def _required_tools() -> frozenset[str]:
    raw = os.environ.get(REQUIRE_ENV, "")
    tools = frozenset(part.strip().lower() for part in raw.split(",") if part.strip())
    known = {name for name, _ in _FACILITIES.values()}
    unknown = sorted(tools - known)
    if unknown:
        raise pytest.UsageError(
            f"{REQUIRE_ENV} contains unknown tool(s) {unknown}; allowed: {sorted(known)}"
        )
    return tools


def pytest_configure(config: pytest.Config) -> None:
    for marker, (tool, _) in _FACILITIES.items():
        config.addinivalue_line(
            "markers",
            f"{marker}: needs host facility '{tool}'; skipped with a reason when "
            f"missing unless '{tool}' is listed in {REQUIRE_ENV}, which makes it fail",
        )
    _required_tools()  # fail fast on a misconfigured CI variable


def pytest_runtest_setup(item: pytest.Item) -> None:
    required = _required_tools()
    for marker, (tool, probe) in _FACILITIES.items():
        if item.get_closest_marker(marker) is None:
            continue
        reason = probe()
        if reason is None:
            continue
        if tool in required:
            pytest.fail(f"[{marker}] {reason} but {REQUIRE_ENV} requires '{tool}'", pytrace=False)
        pytest.skip(f"[{marker}] {reason}")
