"""Fail-closed state machine for governed CK-NEXUS evolution runs.

The controller stores run state and structured evidence in one fixed SQLite
store. It validates stage order, binds evidence to source SHAs, and serializes
concurrent transitions. Trusted evidence producers and their provenance are
still required for production use.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from creator_app.council_authority.identity import IdentityError, IdentityVerifier
from creator_app.evolution.release import (
    OwnerReleaseRegistry,
    ReleaseAuthorizationError,
)
from creator_app.evolution.verifier import IndependentVerifierRegistry, VerifierAttestationError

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
    "PULL_REQUEST": ("head_sha", "required_checks", "diff_sha256"),
    "VERIFY": ("diff_sha256", "attestation", "result"),
    "RELEASE": ("release_subject_sha", "owner_attestation", "q10_q16"),
}

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")
RUN_ID_RE = re.compile(r"^evo-[0-9a-f]{32}$")
REQUIRED_GITHUB_CHECKS = frozenset(
    {"test", "preflight", "attack-regression", "Block deleted files"}
)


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

    def __init__(
        self,
        *,
        identity_verifier: IdentityVerifier | None = None,
        verifier_registry: IndependentVerifierRegistry | None = None,
        owner_release_registry: OwnerReleaseRegistry | None = None,
    ) -> None:
        self.db_path = DB_PATH
        if identity_verifier is None:
            secret_hex = os.environ.get("CKNEXUS_OMNI_IDENTITY_SECRET_HEX", "")
            if secret_hex:
                try:
                    identity_verifier = IdentityVerifier(
                        bytes.fromhex(secret_hex),
                        issuer=os.environ.get("CKNEXUS_OMNI_TOKEN_ISSUER", "ck-nexus"),
                    )
                except (ValueError, TypeError):
                    raise EvolutionError("creator_identity_configuration_invalid") from None
        self.identity_verifier = identity_verifier
        if verifier_registry is None:
            raw_keys = os.environ.get("CKNEXUS_EVOLUTION_VERIFIER_KEYS_JSON", "")
            if raw_keys:
                try:
                    encoded_keys = json.loads(raw_keys)
                    if not isinstance(encoded_keys, dict):
                        raise ValueError("registry must be an object")
                    public_keys = {}
                    for key_id, encoded in encoded_keys.items():
                        if not isinstance(key_id, str) or not isinstance(encoded, str):
                            raise ValueError("registry entry invalid")
                        raw_key = base64.urlsafe_b64decode(
                            encoded + "=" * (-len(encoded) % 4)
                        )
                        if (
                            base64.urlsafe_b64encode(raw_key).rstrip(b"=").decode("ascii")
                            != encoded
                            or len(raw_key) != 32
                        ):
                            raise ValueError("public key encoding invalid")
                        public_keys[key_id] = Ed25519PublicKey.from_public_bytes(raw_key)
                    verifier_registry = IndependentVerifierRegistry(public_keys)
                except (ValueError, TypeError, json.JSONDecodeError):
                    raise EvolutionError("independent_verifier_configuration_invalid") from None
        self.verifier_registry = verifier_registry or IndependentVerifierRegistry()
        if owner_release_registry is None:
            raw_owner_keys = os.environ.get("CKNEXUS_EVOLUTION_OWNER_KEYS_JSON", "")
            if raw_owner_keys:
                try:
                    encoded_owner_keys = json.loads(raw_owner_keys)
                    if not isinstance(encoded_owner_keys, dict):
                        raise ValueError("registry must be an object")
                    owner_public_keys = {}
                    for key_id, encoded in encoded_owner_keys.items():
                        if not isinstance(key_id, str) or not isinstance(encoded, str):
                            raise ValueError("registry entry invalid")
                        raw_key = base64.urlsafe_b64decode(
                            encoded + "=" * (-len(encoded) % 4)
                        )
                        if (
                            base64.urlsafe_b64encode(raw_key).rstrip(b"=").decode("ascii")
                            != encoded
                            or len(raw_key) != 32
                        ):
                            raise ValueError("public key encoding invalid")
                        owner_public_keys[key_id] = Ed25519PublicKey.from_public_bytes(raw_key)
                    owner_release_registry = OwnerReleaseRegistry(owner_public_keys)
                except (ValueError, TypeError, json.JSONDecodeError):
                    raise EvolutionError("owner_release_configuration_invalid") from None
        self.owner_release_registry = owner_release_registry or OwnerReleaseRegistry()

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
            connection.execute(
                "CREATE TABLE IF NOT EXISTS evolution_verifier_nonces "
                "(nonce TEXT PRIMARY KEY, run_id TEXT NOT NULL, "
                "verifier_id TEXT NOT NULL, consumed_at TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS evolution_release_nonces "
                "(nonce TEXT PRIMARY KEY, run_id TEXT NOT NULL, "
                "owner_id TEXT NOT NULL, consumed_at TEXT NOT NULL)"
            )
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def create(
        self,
        *,
        title: str,
        objective: str,
        source_sha: str,
        creator_token: str | None = None,
    ) -> dict[str, Any]:
        if self.identity_verifier is None:
            raise EvolutionError("creator_identity_authentication_unavailable")
        if not isinstance(creator_token, str) or not creator_token:
            raise EvolutionError("creator_identity_token_required")
        try:
            creator = self.identity_verifier.verify(creator_token)
        except (IdentityError, ValueError, TypeError, KeyError):
            raise EvolutionError("creator_identity_authentication_failed") from None
        if (
            creator.role not in {"owner", "admin"}
            or not creator.agent_id
            or not creator.service_id
            or creator.agent_id == "unknown"
            or creator.service_id == "unknown"
        ):
            raise EvolutionError("creator_identity_not_authorized")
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
            "creator_identity": {
                "agent_id": creator.agent_id,
                "service_id": creator.service_id,
                "role": creator.role,
            },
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
            verified_attestation = None
            verified_release_authorization = None
            if stage == "VERIFY":
                verified_attestation = self._verify_verifier_attestation(
                    run_id, record, payload
                )
                try:
                    connection.execute(
                        "INSERT INTO evolution_verifier_nonces "
                        "(nonce, run_id, verifier_id, consumed_at) VALUES (?, ?, ?, ?)",
                        (
                            verified_attestation.nonce,
                            run_id,
                            verified_attestation.verifier_id,
                            _now(),
                        ),
                    )
                except sqlite3.IntegrityError:
                    raise EvolutionError("verifier_attestation_replayed") from None
            if stage == "RELEASE":
                verified_release_authorization = self._verify_owner_release_authorization(
                    run_id, record, payload
                )
                try:
                    connection.execute(
                        "INSERT INTO evolution_release_nonces "
                        "(nonce, run_id, owner_id, consumed_at) VALUES (?, ?, ?, ?)",
                        (
                            verified_release_authorization.nonce,
                            run_id,
                            verified_release_authorization.owner_id,
                            _now(),
                        ),
                    )
                except sqlite3.IntegrityError:
                    raise EvolutionError("owner_release_authorization_replayed") from None
            record["stages"][stage] = {
                "state": "EVIDENCE_RECORDED",
                "recorded_at": _now(),
                "evidence": {
                    "sha256": _digest(payload),
                    "subject_sha": subject_sha,
                    "result": payload.get("result", "RECORDED"),
                    "payload": payload,
                    **(
                        {
                            "verifier_id": verified_attestation.verifier_id,
                            "verifier_nonce": verified_attestation.nonce,
                            "verifier_issued_at": verified_attestation.issued_at,
                            "reviewer_name": verified_attestation.reviewer_name,
                            "reviewer_github_id": verified_attestation.reviewer_github_id,
                            "reviewer_organization": verified_attestation.reviewer_organization,
                            "review_record_id": verified_attestation.review_record_id,
                            "review_notes_sha256": verified_attestation.review_notes_sha256,
                            "review_form_sha256": verified_attestation.review_form_sha256,
                            "review_outcome": "APPROVED",
                        }
                        if verified_attestation is not None
                        else {}
                    ),
                    **(
                        {
                            "owner_id": verified_release_authorization.owner_id,
                            "owner_name": verified_release_authorization.owner_name,
                            "owner_github_id": verified_release_authorization.owner_github_id,
                            "authorization_record_id": (
                                verified_release_authorization.authorization_record_id
                            ),
                            "q10_q16_sha256": verified_release_authorization.q10_q16_sha256,
                            "owner_nonce": verified_release_authorization.nonce,
                            "owner_authorized_at": verified_release_authorization.issued_at,
                        }
                        if verified_release_authorization is not None
                        else {}
                    ),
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
            entry = record["stages"][stage]
            if entry["state"] != "EVIDENCE_RECORDED" or not entry.get("evidence"):
                raise EvolutionError("current_stage_requires_evidence")
            stage_index = STAGES.index(stage)
            for prior_stage in STAGES[:stage_index]:
                prior_entry = record["stages"].get(prior_stage, {})
                prior_evidence = prior_entry.get("evidence")
                if prior_entry.get("state") != "COMPLETE" or not isinstance(
                    prior_evidence, dict
                ):
                    raise EvolutionError("completed_stage_evidence_missing")
                self._verify_evidence_integrity(prior_evidence)
                self._validate_stage_result(
                    prior_stage, prior_evidence.get("result")
                )
                if prior_stage == "VERIFY":
                    self._verify_consumed_verifier_nonce(
                        connection, run_id, prior_evidence
                    )
            self._verify_evidence_integrity(entry["evidence"])
            self._validate_stage_result(stage, entry["evidence"].get("result"))
            if stage == "VERIFY":
                self._verify_consumed_verifier_nonce(
                    connection, run_id, entry["evidence"]
                )
            if stage == "RELEASE":
                self._verify_consumed_owner_release_nonce(
                    connection, run_id, entry["evidence"]
                )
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
            codes = payload.get("exit_codes")
            if not isinstance(codes, list) or not codes or any(
                not isinstance(code, int) or isinstance(code, bool) or code != 0
                for code in codes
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
            if not DIGEST_RE.fullmatch(str(payload.get("diff_sha256", ""))):
                raise EvolutionError("pull_request_diff_digest_invalid")
            if payload.get("head_sha") != payload.get("subject_sha"):
                raise EvolutionError("pull_request_head_sha_mismatch")
            checks = payload.get("required_checks")
            if not isinstance(checks, list) or not checks:
                raise EvolutionError("required_github_checks_not_all_success")
            completed: dict[str, str] = {}
            for item in checks:
                if not isinstance(item, dict):
                    raise EvolutionError("required_github_checks_not_all_success")
                name, conclusion = item.get("name"), item.get("conclusion")
                if (
                    not isinstance(name, str)
                    or not name
                    or conclusion != "success"
                    or item.get("head_sha") != payload.get("subject_sha")
                ):
                    raise EvolutionError("required_github_checks_not_all_success")
                completed[name] = conclusion
            if not REQUIRED_GITHUB_CHECKS.issubset(completed):
                raise EvolutionError("required_github_checks_not_all_success")
        if stage == "VERIFY":
            if payload.get("result") != "VERIFIED":
                raise EvolutionError("independent_verifier_result_not_verified")
            if not DIGEST_RE.fullmatch(str(payload.get("diff_sha256", ""))):
                raise EvolutionError("verifier_diff_digest_invalid")
            if not isinstance(payload.get("attestation"), dict):
                raise EvolutionError("verifier_attestation_required")
        if stage == "RELEASE":
            gates = payload.get("q10_q16")
            expected = {f"Q{i}": "PASS" for i in range(10, 17)}
            if not isinstance(gates, dict) or any(
                gates.get(key) != value for key, value in expected.items()
            ):
                raise EvolutionError("current_q10_q16_release_evidence_required")
            if payload.get("release_subject_sha") != payload.get("subject_sha"):
                raise EvolutionError("release_subject_sha_mismatch")
            if not isinstance(payload.get("owner_attestation"), dict):
                raise EvolutionError("owner_release_attestation_required")

    @staticmethod
    def _verify_consumed_owner_release_nonce(
        connection: sqlite3.Connection, run_id: str, evidence: dict[str, Any]
    ) -> None:
        payload = evidence.get("payload")
        attestation = payload.get("owner_attestation") if isinstance(payload, dict) else None
        claims = attestation.get("claims") if isinstance(attestation, dict) else None
        nonce = claims.get("nonce") if isinstance(claims, dict) else None
        owner_id = attestation.get("key_id") if isinstance(attestation, dict) else None
        if not isinstance(nonce, str) or not isinstance(owner_id, str):
            raise EvolutionError("owner_release_authorization_replay_record_missing")
        nonce_row = connection.execute(
            "SELECT run_id, owner_id FROM evolution_release_nonces WHERE nonce = ?",
            (nonce,),
        ).fetchone()
        if nonce_row != (run_id, owner_id):
            raise EvolutionError("owner_release_authorization_replay_record_missing")

    def _verify_owner_release_authorization(
        self, run_id: str, record: dict[str, Any], payload: dict[str, Any]
    ):
        if (
            payload.get("subject_sha") != record.get("candidate_sha")
            or payload.get("release_subject_sha") != record.get("candidate_sha")
        ):
            raise EvolutionError("release_subject_sha_mismatch")
        try:
            return self.owner_release_registry.verify(
                payload.get("owner_attestation"),
                run_id=run_id,
                release_subject_sha=record["candidate_sha"],
                q10_q16=payload.get("q10_q16"),
            )
        except ReleaseAuthorizationError as exc:
            raise EvolutionError(str(exc)) from None

    @staticmethod
    def _verify_consumed_verifier_nonce(
        connection: sqlite3.Connection, run_id: str, evidence: dict[str, Any]
    ) -> None:
        payload = evidence.get("payload")
        attestation = payload.get("attestation") if isinstance(payload, dict) else None
        claims = attestation.get("claims") if isinstance(attestation, dict) else None
        nonce = claims.get("nonce") if isinstance(claims, dict) else None
        verifier_id = attestation.get("key_id") if isinstance(attestation, dict) else None
        if not isinstance(nonce, str) or not isinstance(verifier_id, str):
            raise EvolutionError("verifier_attestation_replay_record_missing")
        nonce_row = connection.execute(
            "SELECT run_id, verifier_id FROM evolution_verifier_nonces WHERE nonce = ?",
            (nonce,),
        ).fetchone()
        if nonce_row != (run_id, verifier_id):
            raise EvolutionError("verifier_attestation_replay_record_missing")

    def _verify_verifier_attestation(
        self, run_id: str, record: dict[str, Any], payload: dict[str, Any]
    ):
        pull_request = record["stages"]["PULL_REQUEST"].get("evidence")
        if not isinstance(pull_request, dict):
            raise EvolutionError("verified_pull_request_evidence_required")
        pr_payload = pull_request.get("payload")
        if not isinstance(pr_payload, dict):
            raise EvolutionError("verified_pull_request_evidence_required")
        if (
            payload.get("subject_sha") != record.get("candidate_sha")
            or payload.get("diff_sha256") != pr_payload.get("diff_sha256")
        ):
            raise EvolutionError("verifier_candidate_or_diff_binding_mismatch")
        try:
            return self.verifier_registry.verify(
                payload.get("attestation"),
                run_id=run_id,
                candidate_sha=record["candidate_sha"],
                diff_sha256=pr_payload["diff_sha256"],
                creator_identity=record["creator_identity"],
            )
        except VerifierAttestationError as exc:
            raise EvolutionError(str(exc)) from None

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
