"""Read the real state of the remaining production steps, for MCP display only.

States come from three readers:

* ``gh`` - read-only GitHub pull-request state for the work branch;
* ``evidence`` - the Q10-Q16 evidence JSON files in ``evidence/``;
* ``declared`` - the ordered step list in this module. It supplies titles
  only, never a state.

Nothing here runs a gate, changes a gate state, merges, deploys or reads
credentials. Any reader that fails leaves the step UNKNOWN or BLOCKED, never
PASS. A Q10-Q16 PASS needs ``result``/``status`` PASS, an evidence release
subject equal to the declared subject, evidence ``source_sha`` equal to the
current HEAD and ``production_promotion_allowed`` true.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

MIN_WIDTH = 60
MAX_WIDTH = 100
DEFAULT_WIDTH = 76
DEFAULT_BRANCH = "fix/pr449-coderabbit"
STATES = ("DONE", "NEXT", "PENDING", "BLOCKED", "UNKNOWN")
PASS_VALUES = {"PASS", "PASS_CANDIDATE"}
FAIL_CONCLUSIONS = {
    "FAILURE",
    "CANCELLED",
    "TIMED_OUT",
    "ACTION_REQUIRED",
    "STARTUP_FAILURE",
}
GITHUB_TIMEOUT = 20
GIT_TIMEOUT = 10
SUBJECT_TIMEOUT = 20

# The release subject path set from docs/PRODUCTION_CLOSURE_Q10_Q12_RUNBOOK.md.
SUBJECT_PATHS = (
    "app",
    "creator_app",
    "services",
    "gateway",
    "orchestration",
    "idea_engine",
    "migrations",
    "deploy",
    "observability",
    "Dockerfile",
    "docker-compose.prod.yml",
    "main.py",
    "pyproject.toml",
    "uv.lock",
)

REPO_ROOT = Path(__file__).resolve().parents[2]

EVIDENCE_FILES = {
    "Q10": "Q10_DEPENDENCY_AUDIT.json",
    "Q11": "Q11_OPENAI_LIVE.json",
    "Q12": "Q12_CGROUP_V2.json",
    "Q13": "Q13_POSTGRES_DR.json",
    "Q14": "Q14_OBSERVABILITY_ALERT.json",
    "Q15": "Q15_CLEAN_MACHINE.json",
    "Q16": "Q16_PRODUCTION_IMAGE.json",
}

# Ordered: the first step that is not DONE is the current step.
SPECS: tuple[tuple[str, str], ...] = (
    ("P0-PR", f"Open PR {DEFAULT_BRANCH} against the intended base"),
    ("P1-CI", "Wait for GitHub checks: CodeQL, CodeRabbit, tests"),
    ("P2-REVIEW", "Get review approval on the final diff"),
    ("P3-MERGE", "Merge through the reviewed pull request"),
    ("Q10", "Security and dependency assurance for the release subject"),
    ("Q11", "Live AI/provider gate (P0-AI-001) with staging credentials"),
    ("Q12", "Delegated cgroup v2 staging enforcement on Linux"),
    ("Q13", "PostgreSQL disaster-recovery backup and restore"),
    ("Q14", "Observability and operator alert delivery evidence"),
    ("Q15", "Clean-machine deployment on a fresh host"),
    ("Q16", "Final convergence: reviewed merge, tag and release artifact"),
    ("DEPLOY", "Publish the production deployment"),
)

NOTE = (
    "States are read from gh and evidence/; this panel never runs a gate, never "
    "changes a gate state and never deploys. Missing or stale input is UNKNOWN "
    "or BLOCKED, never PASS."
)


@dataclass(frozen=True, slots=True)
class ProductionStep:
    """One ordered step between the current work and production."""

    step_id: str
    title: str
    state: str = "UNKNOWN"
    note: str = ""
    source: str = "declared"

    def as_dict(self) -> dict[str, str]:
        return {
            "step_id": self.step_id,
            "title": self.title,
            "state": self.state,
            "note": self.note,
            "source": self.source,
        }


PrLookup = Callable[[str], "dict[str, object] | None"]


def _load_json(path: Path) -> dict[str, object] | None:
    """Read a JSON evidence file without following a symlink outside its folder."""
    try:
        parent = path.parent.resolve()
        resolved = path.resolve()
        resolved.relative_to(parent)
        data = json.loads(resolved.read_text(encoding="utf-8"))
    except (OSError, RuntimeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _confined_evidence_dir(value: object) -> Path:
    """Resolve an evidence path and keep it inside the repository."""
    root = REPO_ROOT.resolve()
    candidate = Path(str(value or "evidence"))
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        resolved = candidate.resolve()
        resolved.relative_to(root)
        return resolved
    except (OSError, RuntimeError, ValueError):
        fallback = (root / "evidence").resolve()
        try:
            fallback.relative_to(root)
        except (OSError, RuntimeError, ValueError):
            return root
        return fallback


def _evidence_root(explicit: object) -> Path:
    """Resolve explicit and environment-provided paths inside the repository."""
    value = explicit if explicit is not None else os.getenv("CKNEXUS_EVIDENCE_DIR")
    return _confined_evidence_dir(value)


def _git_head() -> str | None:
    git = shutil.which("git")
    if not git:
        return None
    try:
        proc = subprocess.run(
            [git, "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT,
            check=False,
            cwd=REPO_ROOT,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    head = proc.stdout.strip()
    return head if proc.returncode == 0 and len(head) == 40 else None


def head_sha() -> str | None:
    """Return the current HEAD SHA, or None when git cannot report it."""
    return _git_head()


def subject_for(sha: str | None) -> str | None:
    """Compute the release subject of one commit exactly as the runbook does.

    The subject is ``sha256`` of ``git ls-tree -r <sha> -- <path set>``. It is
    None when git or the commit is unavailable, so callers stay fail-closed.
    """
    if not sha or len(sha) != 40:
        return None
    git = shutil.which("git")
    if not git:
        return None
    try:
        proc = subprocess.run(
            [git, "ls-tree", "-r", sha, "--", *SUBJECT_PATHS],
            capture_output=True,
            timeout=SUBJECT_TIMEOUT,
            check=False,
            cwd=REPO_ROOT,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    digest = hashlib.sha256(proc.stdout).hexdigest()
    return digest if len(digest) == 64 else None


def _gh_pr(branch: str) -> dict[str, object] | None:
    """Read one pull request through gh; None means the state is unknown."""
    gh = shutil.which("gh")
    if not gh or not branch:
        return None
    fields = "state,reviewDecision,mergeable,statusCheckRollup"
    try:
        proc = subprocess.run(
            [gh, "pr", "view", branch, "--json", fields],
            capture_output=True,
            text=True,
            timeout=GITHUB_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _rollup(pr: dict[str, object]) -> list[dict[str, object]]:
    rollup = pr.get("statusCheckRollup")
    if not isinstance(rollup, list):
        return []
    return [check for check in rollup if isinstance(check, dict)]


def _ci_state(pr: dict[str, object]) -> tuple[str, str]:
    checks = _rollup(pr)
    if not checks:
        return "PENDING", "no checks reported yet"
    conclusions = [str(check.get("conclusion") or "") for check in checks]
    if any(value in FAIL_CONCLUSIONS for value in conclusions):
        return "BLOCKED", "at least one GitHub check failed"
    if all(value == "SUCCESS" for value in conclusions):
        return "DONE", f"{len(checks)} checks successful"
    return "PENDING", "checks are running"


def _pr_steps(pr: dict[str, object] | None) -> list[ProductionStep]:
    def make(step_id: str, state: str, note: str) -> ProductionStep:
        title = dict(SPECS)[step_id]
        return ProductionStep(step_id, title, state, note, "gh")

    if pr is None:
        note = "GitHub PR state unavailable (gh missing or not authenticated)"
        return [make(step_id, "UNKNOWN", note) for step_id, _ in SPECS[:4]]

    state = str(pr.get("state") or "").upper()
    merged = state == "MERGED"
    closed = state == "CLOSED"
    steps = [
        make(
            "P0-PR",
            "BLOCKED" if closed else "PENDING",
            "pull request is closed without merge"
            if closed
            else "pull request state unreadable",
        )
    ]
    if state in {"OPEN", "MERGED"}:
        steps[0] = make("P0-PR", "DONE", f"pull request is {state.lower()}")

    ci_state, ci_note = _ci_state(pr)
    steps.append(make("P1-CI", ci_state, ci_note))

    decision = str(pr.get("reviewDecision") or "").upper()
    review = {
        "APPROVED": ("DONE", "review approved"),
        "CHANGES_REQUESTED": ("BLOCKED", "changes requested"),
        "REVIEW_REQUIRED": ("PENDING", "review required"),
    }.get(decision, ("PENDING", "waiting for review"))
    steps.append(make("P2-REVIEW", review[0], review[1]))

    if merged:
        steps.append(make("P3-MERGE", "DONE", "pull request merged"))
    elif ci_state == "DONE" and review[0] == "DONE":
        steps.append(make("P3-MERGE", "NEXT", "ready; needs owner approval"))
    else:
        steps.append(make("P3-MERGE", "BLOCKED", "requires owner approval"))
    return steps


def _gate_step(
    gate: str,
    data: dict[str, object] | None,
    *,
    head_sha: str | None,
    subject: str | None,
) -> ProductionStep:
    title = dict(SPECS)[gate]

    def make(state: str, note: str) -> ProductionStep:
        return ProductionStep(gate, title, state, note, "evidence")

    if data is None:
        return make("UNKNOWN", f"evidence/{EVIDENCE_FILES[gate]} missing")
    if subject is None:
        return make("UNKNOWN", "release subject not declared")
    if data.get("release_subject_manifest_sha256") != subject:
        return make("BLOCKED", "stale release subject")
    if head_sha is None:
        return make("UNKNOWN", "current source SHA unavailable")
    source = data.get("source_sha")
    if isinstance(source, str) and source and source != head_sha:
        return make("BLOCKED", "stale source SHA")

    claimed = (
        data.get("result") in PASS_VALUES
        or data.get("status") in PASS_VALUES
        or data.get("component_result") in PASS_VALUES
    )
    if not claimed:
        diagnostic = str(data.get("diagnostic") or "").strip()
        return make("BLOCKED", diagnostic or "gate did not pass")
    if data.get("production_promotion_allowed") is not True:
        return make("BLOCKED", "promotion not allowed by this evidence")
    return make("DONE", "PASS bound to the declared subject")


def collect(
    *,
    evidence_dir: object = None,
    head_sha: str | None = None,
    subject: str | None = None,
    pr_lookup: PrLookup | None = None,
    branch: str = DEFAULT_BRANCH,
) -> list[ProductionStep]:
    """Collect the ordered steps from their real readers, fail-closed."""
    evidence_root = _evidence_root(evidence_dir)
    current = head_sha if head_sha is not None else _git_head()
    if subject is None:
        subject = os.getenv("CKNEXUS_RELEASE_SUBJECT") or None
    if subject is None and current is not None:
        subject = subject_for(current)
    lookup = pr_lookup if pr_lookup is not None else _gh_pr
    try:
        pr = lookup(branch)
    except Exception:  # any reader failure is unknown, never a pass
        pr = None

    steps = _pr_steps(pr)
    for gate in EVIDENCE_FILES:
        if gate == "Q16":
            continue
        data = _load_json(evidence_root / EVIDENCE_FILES[gate])
        steps.append(_gate_step(gate, data, head_sha=current, subject=subject))

    image = _load_json(evidence_root / EVIDENCE_FILES["Q16"])
    q16 = _gate_step("Q16", image, head_sha=current, subject=subject)
    earlier = all(step.state == "DONE" for step in steps if step.step_id != "DEPLOY")
    if q16.state == "DONE" and earlier:
        q16 = replace(q16, state="NEXT", note="Q10-Q15 PASS; needs final merge/tag")
    steps.append(q16)

    deploy = ProductionStep(
        "DEPLOY",
        dict(SPECS)["DEPLOY"],
        "BLOCKED",
        "requires Q16 PASS and owner approval",
        "declared",
    )
    steps.append(deploy)
    return steps


def next_step(steps: list[ProductionStep] | None = None) -> ProductionStep | None:
    """Return the first step that is not DONE, if any."""
    ordered = steps if steps is not None else collect()
    return next((step for step in ordered if step.state != "DONE"), None)


def counts(steps: list[ProductionStep] | None = None) -> dict[str, int]:
    """Return how many steps sit in each state."""
    ordered = steps if steps is not None else collect()
    result = {state: 0 for state in STATES}
    for step in ordered:
        result[step.state] = result.get(step.state, 0) + 1
    return result


def _row(text: str, inner: int) -> str:
    return "| " + text[: inner - 2].ljust(inner - 2) + " |"


def render(width: int = DEFAULT_WIDTH, steps: list[ProductionStep] | None = None) -> str:
    """Render the production plan as one small fixed-width MCP panel."""
    try:
        width = max(MIN_WIDTH, min(int(width), MAX_WIDTH))
    except (TypeError, ValueError):
        width = DEFAULT_WIDTH
    ordered = steps if steps is not None else collect()
    inner = width - 2
    border = "+" + "-" * inner + "+"
    current = next_step(ordered)
    header = "CK-NEXUS production plan (MCP only)"
    if current is not None:
        header = f"{header} — next: {current.step_id}"

    lines = [border, _row(header, inner), border]
    subject = os.getenv("CKNEXUS_RELEASE_SUBJECT")
    if subject:
        lines.append(_row(f"subject: {subject[:16]}… (declared)", inner))
    else:
        lines.append(_row("subject: computed from HEAD (runbook path set)", inner))
    lines.append(border)
    for index, step in enumerate(ordered, start=1):
        lines.append(
            _row(f"{index:>2} {step.state:<7} {step.step_id:<8} {step.title}", inner)
        )
        if step.note and step.state != "DONE":
            lines.append(_row(f"{'':>18}[{step.source}] {step.note}", inner))
    lines.append(border)
    tally = counts(ordered)
    progress = (
        f"done {tally.get('DONE', 0)}/{len(ordered)} · next {tally.get('NEXT', 0)} · "
        f"pending {tally.get('PENDING', 0)} · blocked {tally.get('BLOCKED', 0)} · "
        f"unknown {tally.get('UNKNOWN', 0)}"
    )
    lines.append(_row(progress, inner))
    lines.append(_row("read-only; gates unchanged; NO-GO until every gate passes", inner))
    lines.append(border)
    return "\n".join(lines)
