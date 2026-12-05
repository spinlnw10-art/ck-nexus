"""Fail-closed state machine for governed CK-NEXUS evolution runs.

The controller stores run state and structured evidence in one fixed SQLite
store. It validates stage order, binds evidence to source SHAs, and serializes
concurrent transitions. Trusted evidence producers and their provenance are
still required for production use.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

DB_PATH = Path(__file__).resolve().parents[2] / "evidence" / "evolution" / "evolution.sqlite3"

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
RUN_ID_RE = re.compile(r"^evo-[0-9a-f]{32}$")


class EvolutionError(ValueError):
    """Raised when an evolution transition violates the workflow contract."""


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _canonical_json(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _digest(value: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


class EvolutionController:
    """Persistent, transactional, evidence-gated evolution run controller."""

    def __init__(self) -> None:
        self.db_path = DB_PATH

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.db_path, timeout=30)
        try:
            connection.execute("PRAGMA busy_timeout = 30000")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS evolution_runs "
                "(run_id TEXT PRIMARY KEY, record_json TEXT NOT NULL)"
            )
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def create(
        self, *, title: str, objective: str, source_sha: str, worker_id: str | None = None
    ) -> dict[str, Any]:
        title = title.strip()
        objective = objective.strip()
        if not title or len(title) > 200:
            raise EvolutionError("title_required_or_too_long")
        if not objective or len(objective) > 4000:
            raise EvolutionError("objective_required_or_too_long")
        if not SHA_RE.fullmatch(source_sha):
            raise EvolutionError("source_sha_must_be_full_git_commit")
        run_id = f"evo-{uuid4().hex}"
        record: dict[str, Any] = {
            "schema_version": 1,
            "run_id": run_id,
            "title": title,
            "objective": objective,
            "created_at": _now(),
            "updated_at": _now(),
            "baseline_sha": source_sha,
            "worker_id": worker_id,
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
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "INSERT INTO evolution_runs (run_id, record_json) VALUES (?, ?)",
                (run_id, json.dumps(record, sort_keys=True)),
            )
        return record

    def record_evidence(
        self, run_id: str, stage: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        stage = stage.upper()
        if stage not in STAGES:
            raise EvolutionError("unknown_stage")
        if not isinstance(payload, dict):
            raise EvolutionError("evidence_must_be_json_object")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            record = self._load_with_connection(connection, run_id)
            if stage != record["current_stage"]:
                raise EvolutionError("evidence_must_match_current_stage")
            if record["stages"][stage]["state"] != "PENDING":
                raise EvolutionError("stage_evidence_already_recorded")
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
            effective_result = payload.get("result", "RECORDED")
            self._validate_stage_result(stage, effective_result)
            if stage == "IMPLEMENT":
                implementation_identity = (
                    payload.get("worker_id")
                    or payload.get("implementation_identity")
                    or record.get("worker_id")
                )
                if (
                    not isinstance(implementation_identity, str)
                    or not implementation_identity.strip()
                ):
                    raise EvolutionError("implementation_worker_identity_required")
                record["implementation_identity"] = implementation_identity.strip()
                record["worker_id"] = implementation_identity.strip()
            if stage == "VERIFY":
                reviewer = payload.get("reviewer")
                implementation_identity = (
                    record.get("implementation_identity") or record.get("worker_id")
                )
                if implementation_identity and reviewer == implementation_identity:
                    raise EvolutionError(
                        "independent_reviewer_must_differ_from_implementation"
                    )
            record["stages"][stage] = {
                "state": "EVIDENCE_RECORDED",
                "recorded_at": _now(),
                "evidence": {
                    "sha256": _digest(payload),
                    "subject_sha": subject_sha,
                    "result": effective_result,
                    "payload": payload,
                },
            }
            if stage == "IMPLEMENT":
                record["candidate_sha"] = payload["candidate_sha"]
            record["updated_at"] = _now()
            self._save_with_connection(connection, record)
        return record

    def advance(self, run_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            record = self._load_with_connection(connection, run_id)
            stage = record["current_stage"]
            if stage == "COMPLETE":
                return record
            entry = record["stages"][stage]
            if entry["state"] != "EVIDENCE_RECORDED" or not entry.get("evidence"):
                raise EvolutionError("current_stage_requires_evidence")
            self._verify_evidence_integrity(entry["evidence"])
            # Preserve integrity of already-completed stages as well.
            for earlier_stage in STAGES[: STAGES.index(stage)]:
                earlier_entry = record["stages"].get(earlier_stage, {})
                if (
                    earlier_entry.get("state") in {"COMPLETE", "EVIDENCE_RECORDED"}
                    and earlier_entry.get("evidence")
                ):
                    self._verify_evidence_integrity(earlier_entry["evidence"])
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
            self._save_with_connection(connection, record)
        return record

    def status(self, run_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            return self._load_with_connection(connection, run_id)

    def _validate_stage_payload(self, stage: str, payload: dict[str, Any]) -> None:
        if stage == "SANDBOX":
            if payload.get("isolation_verified") is not True:
                raise EvolutionError("sandbox_isolation_not_verified")
            if payload.get("baseline_sha") != payload.get("subject_sha"):
                raise EvolutionError("sandbox_baseline_sha_mismatch")
        if stage == "IMPLEMENT" and not SHA_RE.fullmatch(str(payload.get("candidate_sha", ""))):
            raise EvolutionError("candidate_sha_must_be_full_git_commit")
        if stage == "TEST":
            commands = payload.get("commands")
            codes = payload.get("exit_codes")
            if (
                not isinstance(commands, list)
                or not commands
                or any(not isinstance(command, str) or not command.strip() for command in commands)
                or not isinstance(codes, list)
                or len(codes) != len(commands)
                or any(
                    not isinstance(code, int) or isinstance(code, bool) or code != 0
                    for code in codes
                )
            ):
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
            required = {"test", "preflight", "attack-regression"}
            if not isinstance(checks, list) or not checks:
                raise EvolutionError("required_github_checks_not_all_success")
            completed = {
                item.get("name"): item.get("conclusion")
                for item in checks if isinstance(item, dict)
            }
            if any(completed.get(name) != "success" for name in required):
                raise EvolutionError("required_github_checks_not_all_success")
        if stage == "VERIFY":
            if payload.get("result") != "VERIFIED":
                raise EvolutionError("independent_verification_required")
            reviewer = payload.get("reviewer")
            if not isinstance(reviewer, str) or not reviewer.strip():
                raise EvolutionError("independent_reviewer_required")
            if not DIGEST_RE.fullmatch(str(payload.get("diff_sha256", ""))):
                raise EvolutionError("diff_sha256_invalid")
        if stage == "RELEASE":
            if payload.get("owner_approval") is not True:
                raise EvolutionError("explicit_owner_release_approval_required")
            gates = payload.get("q10_q16")
            expected = {f"Q{i}": "PASS" for i in range(10, 17)}
            if not isinstance(gates, dict) or any(
                gates.get(key) != value for key, value in expected.items()
            ):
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

    @staticmethod
    def _verify_evidence_integrity(evidence: dict[str, Any]) -> None:
        payload = evidence.get("payload")
        if not isinstance(payload, dict) or _digest(payload) != evidence.get("sha256"):
            raise EvolutionError("evidence_missing_or_modified")
        if payload.get("subject_sha") != evidence.get("subject_sha"):
            raise EvolutionError("evidence_subject_changed")

    def _load_with_connection(
        self, connection: sqlite3.Connection, run_id: str
    ) -> dict[str, Any]:
        if not isinstance(run_id, str) or not RUN_ID_RE.fullmatch(run_id):
            raise EvolutionError("invalid_run_id")
        row = connection.execute(
            "SELECT record_json FROM evolution_runs WHERE run_id = ?", (run_id,)
        ).fetchone()
        if row is None:
            raise EvolutionError("run_not_found_or_corrupt")
        try:
            record = json.loads(row[0])
        except json.JSONDecodeError:
            raise EvolutionError("run_not_found_or_corrupt") from None
        if record.get("schema_version") != 1 or record.get("run_id") != run_id:
            raise EvolutionError("run_schema_or_identity_invalid")
        return record

    def _load(self, run_id: str) -> dict[str, Any]:
        with self._connect() as connection:
            return self._load_with_connection(connection, run_id)

    @staticmethod
    def _save_with_connection(connection: sqlite3.Connection, record: dict[str, Any]) -> None:
        connection.execute(
            "UPDATE evolution_runs SET record_json = ? WHERE run_id = ?",
            (json.dumps(record, sort_keys=True), record["run_id"]),
        )
