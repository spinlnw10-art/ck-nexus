"""Fail-closed state machine for governed CK-NEXUS evolution runs.

The controller records and gates evidence. It does not trust model claims, run
arbitrary commands, install third-party tools, merge pull requests, or deploy.
"""
from __future__ import annotations

import hashlib
import json
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

STAGES = (
    "DISCOVERY",
    "RESEARCH",
    "DESIGN",
    "SANDBOX",
    "IMPLEMENT",
    "TEST",
    "SECURITY",
    "GITHUB_CANDIDATE",
    "PULL_REQUEST",
    "VERIFY",
    "RELEASE",
)

REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    "DISCOVERY": ("sources", "observed_at", "candidate_count"),
    "RESEARCH": ("source_refs", "license_review", "security_review", "maintenance_review"),
    "DESIGN": ("integration_plan", "compatibility_review", "rollback_plan"),
    "SANDBOX": ("workspace_id", "baseline_sha", "isolation_verified"),
    "IMPLEMENT": ("changed_files", "candidate_sha"),
    "TEST": ("commands", "exit_codes", "regression_result"),
    "SECURITY": ("secret_scan", "dependency_scan", "static_analysis"),
    "GITHUB_CANDIDATE": ("pr_url", "head_sha", "candidate_branch", "base_branch", "draft"),
    "PULL_REQUEST": ("head_sha", "required_checks"),
    "VERIFY": ("reviewer", "diff_sha256", "result"),
    "RELEASE": ("release_subject_sha", "owner_approval", "q10_q16"),
}

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")


class EvolutionError(ValueError):
    """Raised when an evolution transition violates the workflow contract."""


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class EvolutionController:
    """Persistent, atomic, evidence-gated evolution run controller."""

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        self.runs_dir = self.root / "evidence" / "evolution" / "runs"

    def create(self, *, title: str, objective: str, source_sha: str) -> dict[str, Any]:
        title = title.strip()
        objective = objective.strip()
        if not title or len(title) > 200:
            raise EvolutionError("title_required_or_too_long")
        if not objective or len(objective) > 4000:
            raise EvolutionError("objective_required_or_too_long")
        if not SHA_RE.fullmatch(source_sha):
            raise EvolutionError("source_sha_must_be_full_git_commit")
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        run_id = f"evo-{uuid4().hex}"
        record: dict[str, Any] = {
            "schema_version": 1,
            "run_id": run_id,
            "title": title,
            "objective": objective,
            "created_at": _now(),
            "updated_at": _now(),
            "baseline_sha": source_sha,
            "candidate_sha": None,
            "current_stage": STAGES[0],
            "status": "IN_PROGRESS",
            "stages": {
                stage: {"state": "PENDING", "evidence": None}
                for stage in STAGES
            },
            "authority": {
                "production_mutation": False,
                "auto_merge": False,
                "auto_deploy": False,
                "third_party_install": False,
            },
        }
        self._write(record)
        return record

    def evidence_path(self, run_id: str, stage: str) -> Path:
        """Return the fixed evidence location for a validated run ID and stage."""
        key = self._run_key(run_id)
        normalized_stage = stage.upper()
        if normalized_stage not in STAGES:
            raise EvolutionError("unknown_stage")
        return self.root / "evidence" / "evolution" / "artifacts" / key / f"{normalized_stage}.json"

    def record_evidence(self, run_id: str, stage: str) -> dict[str, Any]:
        record = self._load(run_id)
        stage = stage.upper()
        if stage not in STAGES:
            raise EvolutionError("unknown_stage")
        if stage != record["current_stage"]:
            raise EvolutionError("evidence_must_match_current_stage")
        artifact = self.evidence_path(run_id, stage)
        if not artifact.is_file():
            raise EvolutionError("stage_evidence_artifact_missing")
        try:
            payload = json.loads(artifact.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raise EvolutionError("evidence_must_be_valid_json") from None
        if not isinstance(payload, dict):
            raise EvolutionError("evidence_must_be_json_object")
        missing = [key for key in REQUIRED_FIELDS[stage] if key not in payload]
        if missing:
            raise EvolutionError("missing_evidence_fields:" + ",".join(missing))

        subject_sha = payload.get("subject_sha")
        if stage in {"DISCOVERY", "RESEARCH", "DESIGN", "SANDBOX"}:
            expected_sha = record["baseline_sha"]
        elif stage == "IMPLEMENT":
            expected_sha = payload.get("candidate_sha")
            if not isinstance(expected_sha, str) or not SHA_RE.fullmatch(expected_sha):
                raise EvolutionError("candidate_sha_must_be_full_git_commit")
        else:
            expected_sha = record.get("candidate_sha")
        if not isinstance(subject_sha, str) or subject_sha != expected_sha:
            raise EvolutionError("evidence_subject_sha_mismatch")

        self._validate_stage_payload(stage, payload)
        record["stages"][stage] = {
            "state": "EVIDENCE_RECORDED",
            "recorded_at": _now(),
            "evidence": {
                "path": str(artifact.relative_to(self.root)),
                "sha256": _sha256(artifact),
                "subject_sha": subject_sha,
                "result": payload.get("result", "RECORDED"),
            },
        }
        if stage == "IMPLEMENT":
            record["candidate_sha"] = payload["candidate_sha"]
        record["updated_at"] = _now()
        self._write(record)
        return record

    def advance(self, run_id: str) -> dict[str, Any]:
        record = self._load(run_id)
        stage = record["current_stage"]
        entry = record["stages"][stage]
        if entry["state"] != "EVIDENCE_RECORDED" or not entry.get("evidence"):
            raise EvolutionError("current_stage_requires_evidence")
        self._verify_evidence_integrity(run_id, stage, entry["evidence"])
        self._validate_stage_result(stage, entry["evidence"].get("result"))
        entry["state"] = "COMPLETE"
        index = STAGES.index(stage)
        if index == len(STAGES) - 1:
            record["current_stage"] = "COMPLETE"
            record["status"] = "RELEASE_ELIGIBLE"
        else:
            record["current_stage"] = STAGES[index + 1]
            record["status"] = {
                "GITHUB_CANDIDATE": "PR_OPENED",
                "PULL_REQUEST": "PR_CHECKS_PASSED",
                "VERIFY": "INDEPENDENTLY_VERIFIED",
            }.get(stage, "IN_PROGRESS")
        record["updated_at"] = _now()
        self._write(record)
        return record

    def status(self, run_id: str) -> dict[str, Any]:
        return self._load(run_id)

    def _validate_stage_payload(self, stage: str, payload: dict[str, Any]) -> None:
        if stage == "IMPLEMENT" and not SHA_RE.fullmatch(str(payload.get("candidate_sha", ""))):
            raise EvolutionError("candidate_sha_must_be_full_git_commit")
        if stage == "SANDBOX" and payload.get("isolation_verified") is not True:
            raise EvolutionError("sandbox_isolation_not_verified")
        if stage == "TEST":
            codes = payload.get("exit_codes")
            if not isinstance(codes, list) or not codes or any(code != 0 for code in codes):
                raise EvolutionError("test_exit_codes_not_all_zero")
            if payload.get("regression_result") != "PASS":
                raise EvolutionError("regression_not_passed")
        if stage == "SECURITY":
            for key in ("secret_scan", "dependency_scan", "static_analysis"):
                if payload.get(key) != "PASS":
                    raise EvolutionError("security_gate_not_passed:" + key)
        if stage == "GITHUB_CANDIDATE":
            if payload.get("draft") is not True:
                raise EvolutionError("candidate_pull_request_must_be_draft")
            if payload.get("head_sha") != payload.get("subject_sha"):
                raise EvolutionError("candidate_head_sha_mismatch")
            if not str(payload.get("candidate_branch", "")).startswith(("feature/", "evolution/")):
                raise EvolutionError("candidate_branch_not_isolated")
            if payload.get("base_branch") != "main":
                raise EvolutionError("candidate_base_must_be_main")
        if stage == "PULL_REQUEST":
            if payload.get("head_sha") != payload.get("subject_sha"):
                raise EvolutionError("pull_request_head_sha_mismatch")
            checks = payload.get("required_checks")
            if not isinstance(checks, list) or not checks or any(
                not isinstance(item, dict) or item.get("conclusion") != "success"
                for item in checks
            ):
                raise EvolutionError("required_github_checks_not_all_success")
        if stage == "VERIFY":
            if payload.get("result") != "VERIFIED":
                raise EvolutionError("independent_verification_required")
            if not isinstance(payload.get("reviewer"), str) or not payload["reviewer"].strip():
                raise EvolutionError("independent_reviewer_required")
            if not DIGEST_RE.fullmatch(str(payload.get("diff_sha256", ""))):
                raise EvolutionError("diff_sha256_invalid")
        if stage == "RELEASE":
            if payload.get("owner_approval") is not True:
                raise EvolutionError("explicit_owner_release_approval_required")
            gates = payload.get("q10_q16")
            expected = {f"Q{i}": "PASS" for i in range(10, 17)}
            if not isinstance(gates, dict) or any(gates.get(k) != v for k, v in expected.items()):
                raise EvolutionError("current_q10_q16_release_evidence_required")
            if payload.get("release_subject_sha") != payload.get("subject_sha"):
                raise EvolutionError("release_subject_sha_mismatch")

    @staticmethod
    def _validate_stage_result(stage: str, result: Any) -> None:
        allowed = {
            "DISCOVERY": {"RECORDED", "PASS"},
            "RESEARCH": {"PASS"},
            "DESIGN": {"PASS"},
            "SANDBOX": {"PASS"},
            "IMPLEMENT": {"PASS"},
            "TEST": {"PASS"},
            "SECURITY": {"PASS"},
            "GITHUB_CANDIDATE": {"PASS"},
            "PULL_REQUEST": {"PASS"},
            "VERIFY": {"VERIFIED"},
            "RELEASE": {"PASS"},
        }
        if result not in allowed[stage]:
            raise EvolutionError("stage_result_not_admissible")

    def _verify_evidence_integrity(
        self, run_id: str, stage: str, evidence: dict[str, Any]
    ) -> None:
        artifact = self.evidence_path(run_id, stage)
        expected_relative = str(artifact.relative_to(self.root))
        if evidence.get("path") != expected_relative:
            raise EvolutionError("evidence_path_identity_mismatch")
        if not artifact.is_file() or _sha256(artifact) != evidence["sha256"]:
            raise EvolutionError("evidence_missing_or_modified")
        payload = json.loads(artifact.read_text(encoding="utf-8"))
        if payload.get("subject_sha") != evidence["subject_sha"]:
            raise EvolutionError("evidence_subject_changed")

    def _run_key(self, run_id: str) -> str:
        if not isinstance(run_id, str) or not run_id.startswith("evo-"):
            raise EvolutionError("invalid_run_id")
        try:
            return UUID(run_id[4:]).hex
        except (ValueError, AttributeError):
            raise EvolutionError("invalid_run_id") from None

    def _path(self, run_id: str) -> Path:
        key = self._run_key(run_id)
        return self.runs_dir / f"{key}.json"

    def _load(self, run_id: str) -> dict[str, Any]:
        path = self._path(run_id)
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raise EvolutionError("run_not_found_or_corrupt") from None
        if record.get("schema_version") != 1 or record.get("run_id") != run_id:
            raise EvolutionError("run_schema_or_identity_invalid")
        return record

    def _write(self, record: dict[str, Any]) -> None:
        path = self._path(record["run_id"])
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=path.parent, delete=False
        ) as handle:
            json.dump(record, handle, indent=2, sort_keys=True)
            handle.write("\n")
            temporary = Path(handle.name)
        temporary.replace(path)
