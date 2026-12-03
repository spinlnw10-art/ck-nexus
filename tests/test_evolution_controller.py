from __future__ import annotations

import base64
import json
import sqlite3
import time
import uuid

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import creator_app.evolution.controller as controller_module
from creator_app.council_authority.identity import IdentityVerifier
from creator_app.evolution import STAGES, EvolutionController, EvolutionError
from creator_app.evolution.verifier import ATTESTATION_ISSUER, IndependentVerifierRegistry
from creator_app.evolution.release import RELEASE_ISSUER, OwnerReleaseRegistry

BASE = "a" * 40
CANDIDATE = "b" * 40


def make_controller(tmp_path, monkeypatch):
    monkeypatch.setattr(controller_module, "DB_PATH", tmp_path / "evolution.sqlite3")
    identity_verifier = IdentityVerifier(b"i" * 32)
    reviewer_key = Ed25519PrivateKey.generate()
    owner_release_key = Ed25519PrivateKey.generate()
    controller = EvolutionController(
        identity_verifier=identity_verifier,
        verifier_registry=IndependentVerifierRegistry(
            {
                "reviewer-1": reviewer_key.public_key(),
                "owner-1": reviewer_key.public_key(),
            }
        ),
        owner_release_registry=OwnerReleaseRegistry(
            {"owner-1": owner_release_key.public_key()}
        ),
    )
    controller._test_reviewer_key = reviewer_key
    controller._test_owner_release_key = owner_release_key
    return controller


def make_run(controller):
    token = controller.identity_verifier.issue(
        service_id="owner-console", agent_id="owner-1", role="owner"
    )
    return controller.create(
        title="Test evolution",
        objective="Test guarded transitions",
        source_sha=BASE,
        creator_token=token,
    )


def evidence(stage, **overrides):
    payload = {
        "subject_sha": BASE,
        "result": "PASS",
        "sources": ["https://example.org/source"],
        "observed_at": "2026-12-03T00:00:00Z",
        "candidate_count": 1,
        "source_refs": ["https://example.org/source"],
        "license_review": "Apache-2.0",
        "security_review": "review_required",
        "maintenance_review": "review_required",
        "integration_plan": "adapter_boundary",
        "compatibility_review": "review_required",
        "rollback_plan": "disable_adapter",
        "workspace_id": "isolated-workspace-1",
        "baseline_sha": BASE,
        "isolation_verified": True,
        "changed_files": ["creator_app/example.py"],
        "candidate_sha": CANDIDATE,
        "commands": ["pytest -q"],
        "exit_codes": [0],
        "regression_result": "PASS",
        "secret_scan": "PASS",
        "dependency_scan": "PASS",
        "static_analysis": "PASS",
        "reviewer": "independent-reviewer",
        "diff_sha256": "d" * 64,
        "head_sha": CANDIDATE,
        "required_checks": [
            {"name": "test", "conclusion": "success", "head_sha": CANDIDATE},
            {"name": "preflight", "conclusion": "success", "head_sha": CANDIDATE},
            {"name": "attack-regression", "conclusion": "success", "head_sha": CANDIDATE},
            {"name": "Block deleted files", "conclusion": "success", "head_sha": CANDIDATE},
        ],
        "pr_url": "https://github.com/example/repo/pull/1",
        "candidate_branch": "feature/evolution-test",
        "base_branch": "main",
        "draft": True,
        "release_subject_sha": CANDIDATE,
        "owner_attestation": {},
        "q10_q16": {f"Q{i}": "PASS" for i in range(10, 17)},
    }
    payload.update(overrides)
    if stage in {
        "IMPLEMENT", "TEST", "SECURITY", "GITHUB_CANDIDATE",
        "PULL_REQUEST", "VERIFY", "RELEASE",
    }:
        payload["subject_sha"] = CANDIDATE
    if stage == "VERIFY":
        payload["result"] = "VERIFIED"
    return payload


def test_pipeline_has_ordered_stages_and_starts_at_discovery(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    assert tuple(run["stages"]) == STAGES
    assert run["current_stage"] == "DISCOVERY"
    assert run["status"] == "IN_PROGRESS"
    with pytest.raises(EvolutionError, match="requires_evidence"):
        controller.advance(run["run_id"])


def test_pipeline_requires_current_stage_and_valid_evidence(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    with pytest.raises(EvolutionError, match="current_stage"):
        controller.record_evidence(run["run_id"], "RESEARCH", evidence("RESEARCH"))
    bad = evidence("DISCOVERY")
    bad.pop("sources")
    with pytest.raises(EvolutionError, match="missing_evidence_fields"):
        controller.record_evidence(run["run_id"], "DISCOVERY", bad)


def test_pipeline_advances_only_after_evidence_and_binds_candidate_sha(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    controller.record_evidence(run["run_id"], "DISCOVERY", evidence("DISCOVERY"))
    advanced = controller.advance(run["run_id"])
    assert advanced["current_stage"] == "RESEARCH"
    with pytest.raises(EvolutionError, match="evidence_must_match_current_stage"):
        controller.record_evidence(run["run_id"], "DISCOVERY", evidence("DISCOVERY"))


def test_pipeline_rejects_failed_test_and_security_gates(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    make_run(controller)
    bad = evidence("TEST", exit_codes=[1])
    with pytest.raises(EvolutionError, match="test_exit_codes"):
        controller._validate_stage_payload("TEST", bad)
    bad = evidence("SECURITY", secret_scan="FAIL")
    with pytest.raises(EvolutionError, match="security_gate"):
        controller._validate_stage_payload("SECURITY", bad)
    bad = evidence("SANDBOX", baseline_sha="d" * 40)
    with pytest.raises(EvolutionError, match="sandbox_baseline_sha_mismatch"):
        controller._validate_stage_payload("SANDBOX", bad)
    bad = evidence(
        "PULL_REQUEST",
        required_checks=[
            {"name": "unrelated", "conclusion": "success", "head_sha": CANDIDATE}
        ],
    )
    with pytest.raises(EvolutionError, match="required_github_checks"):
        controller._validate_stage_payload("PULL_REQUEST", bad)
    bad = evidence(
        "PULL_REQUEST",
        required_checks=[
            {**item, "head_sha": BASE}
            for item in evidence("PULL_REQUEST")["required_checks"]
        ],
    )
    with pytest.raises(EvolutionError, match="required_github_checks"):
        controller._validate_stage_payload("PULL_REQUEST", bad)
    failed_checks = evidence("PULL_REQUEST")["required_checks"] + [
        {"name": "test", "conclusion": "failure"}
    ]
    bad = evidence("PULL_REQUEST", required_checks=failed_checks)
    with pytest.raises(EvolutionError, match="required_github_checks"):
        controller._validate_stage_payload("PULL_REQUEST", bad)
    bad = evidence("VERIFY", attestation="not-an-attestation")
    with pytest.raises(EvolutionError, match="verifier_attestation_required"):
        controller._validate_stage_payload("VERIFY", bad)


def test_pipeline_rejects_noncanonical_run_ids(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    with pytest.raises(EvolutionError, match="invalid_run_id"):
        controller.status("evo-../../outside")


def test_pipeline_detects_tampered_evidence_before_advancing(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    controller.record_evidence(run["run_id"], "DISCOVERY", evidence("DISCOVERY"))
    record = controller.status(run["run_id"])
    record["stages"]["DISCOVERY"]["evidence"]["payload"]["sources"] = ["file:///etc/passwd"]
    with controller._connect() as connection:
        controller._save_with_connection(connection, record)
    with pytest.raises(EvolutionError, match="modified"):
        controller.advance(run["run_id"])


def test_release_requires_signed_owner_authorization_and_every_current_gate(
    tmp_path, monkeypatch
):
    controller = make_controller(tmp_path, monkeypatch)
    payload = evidence("RELEASE")
    with pytest.raises(EvolutionError, match="owner_release_attestation_required"):
        controller._validate_stage_payload(
            "RELEASE", {**payload, "owner_attestation": None}
        )
    incomplete = {**payload, "q10_q16": {"Q10": "PASS"}}
    with pytest.raises(EvolutionError, match="q10_q16"):
        controller._validate_stage_payload("RELEASE", incomplete)
    controller._validate_stage_payload("RELEASE", payload)


def _signed_release_attestation(
    controller, run_id, *, owner_id="owner-1", nonce=None,
    release_subject_sha=CANDIDATE, q10_q16=None,
):
    gates = q10_q16 or {f"Q{i}": "PASS" for i in range(10, 17)}
    now = int(time.time())
    gates_digest = __import__("hashlib").sha256(
        json.dumps(gates, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()
    claims = {
        "iss": RELEASE_ISSUER,
        "sub": owner_id,
        "aud": run_id,
        "stage": "RELEASE",
        "release_subject_sha": release_subject_sha,
        "q10_q16_sha256": gates_digest,
        "result": "AUTHORIZED",
        "authorization_record_id": "CKNEXUS-RELEASE-TEST-001",
        "owner_name": "Project Owner",
        "owner_github_id": owner_id,
        "issued_at": now,
        "expires_at": now + 300,
        "nonce": nonce or uuid.uuid4().hex,
    }
    canonical = json.dumps(
        claims, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()
    signature = base64.urlsafe_b64encode(
        controller._test_owner_release_key.sign(canonical)
    ).rstrip(b"=").decode("ascii")
    return {"key_id": owner_id, "claims": claims, "signature": signature}


def test_release_records_signed_owner_identity_and_consumes_nonce(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    _advance_to_verify(controller, run)
    reviewer_attestation = _signed_attestation(controller, run["run_id"])
    controller.record_evidence(
        run["run_id"], "VERIFY", _verify_payload(reviewer_attestation)
    )
    controller.advance(run["run_id"])
    gates = {f"Q{i}": "PASS" for i in range(10, 17)}
    owner_attestation = _signed_release_attestation(
        controller, run["run_id"], q10_q16=gates
    )
    release_payload = evidence(
        "RELEASE", q10_q16=gates, owner_attestation=owner_attestation
    )
    recorded = controller.record_evidence(run["run_id"], "RELEASE", release_payload)
    release_evidence = recorded["stages"]["RELEASE"]["evidence"]
    assert release_evidence["owner_id"] == "owner-1"
    assert release_evidence["owner_name"] == "Project Owner"
    assert release_evidence["authorization_record_id"] == "CKNEXUS-RELEASE-TEST-001"
    assert len(release_evidence["q10_q16_sha256"]) == 64
    completed = controller.advance(run["run_id"])
    assert completed["status"] == "RELEASE_ELIGIBLE"
    assert completed["current_stage"] == "COMPLETE"


def test_release_rejects_untrusted_owner_and_wrong_release_subject(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    _advance_to_verify(controller, run)
    reviewer_attestation = _signed_attestation(controller, run["run_id"])
    controller.record_evidence(
        run["run_id"], "VERIFY", _verify_payload(reviewer_attestation)
    )
    controller.advance(run["run_id"])
    unknown = _signed_release_attestation(
        controller, run["run_id"], owner_id="unknown-owner"
    )
    with pytest.raises(EvolutionError, match="owner_release_not_trusted"):
        controller.record_evidence(
            run["run_id"], "RELEASE",
            evidence("RELEASE", owner_attestation=unknown),
        )
    wrong_subject = _signed_release_attestation(
        controller, run["run_id"], release_subject_sha="c" * 40
    )
    with pytest.raises(EvolutionError, match="release_claims_binding_mismatch"):
        controller.record_evidence(
            run["run_id"], "RELEASE",
            evidence("RELEASE", owner_attestation=wrong_subject),
        )


def test_implementation_requires_full_candidate_sha(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    payload = evidence("IMPLEMENT", candidate_sha="short", subject_sha="short")
    with pytest.raises(EvolutionError, match="candidate_sha"):
        controller._validate_stage_payload("IMPLEMENT", payload)


def test_advance_cannot_skip_next_stage_without_evidence(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    controller.record_evidence(run["run_id"], "DISCOVERY", evidence("DISCOVERY"))
    # SQLite's BEGIN IMMEDIATE transaction ensures only one transition wins.
    first = controller.advance(run["run_id"])
    assert first["current_stage"] == "RESEARCH"
    with pytest.raises(EvolutionError, match="requires_evidence"):
        controller.advance(run["run_id"])


def _advance_to_verify(controller, run):
    for stage in STAGES[: STAGES.index("VERIFY")]:
        controller.record_evidence(run["run_id"], stage, evidence(stage))
        advanced = controller.advance(run["run_id"])
    assert advanced["current_stage"] == "VERIFY"
    return advanced


def _signed_attestation(
    controller,
    run_id,
    *,
    key_id="reviewer-1",
    candidate_sha=CANDIDATE,
    diff_sha256="d" * 64,
    nonce=None,
    issued_at=None,
    expires_at=None,
    review_outcome="APPROVED",
):
    now = int(time.time())
    claims = {
        "iss": ATTESTATION_ISSUER,
        "sub": key_id,
        "aud": run_id,
        "stage": "VERIFY",
        "candidate_sha": candidate_sha,
        "diff_sha256": diff_sha256,
        "result": "VERIFIED",
        "review_record_id": "CKNEXUS-REVIEW-TEST-001",
        "reviewer_name": "Independent Reviewer",
        "reviewer_github_id": key_id,
        "reviewer_organization": "Independent Review Group",
        "review_outcome": review_outcome,
        "review_notes_sha256": "e" * 64,
        "review_form_sha256": "f" * 64,
        "issued_at": now if issued_at is None else issued_at,
        "expires_at": now + 300 if expires_at is None else expires_at,
        "nonce": nonce or uuid.uuid4().hex,
    }
    canonical = json.dumps(
        claims, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()
    signature = base64.urlsafe_b64encode(
        controller._test_reviewer_key.sign(canonical)
    ).rstrip(b"=").decode("ascii")
    return {"key_id": key_id, "claims": claims, "signature": signature}


def _verify_payload(attestation, **overrides):
    payload = evidence(
        "VERIFY",
        diff_sha256="d" * 64,
        attestation=attestation,
    )
    payload.update(overrides)
    return payload


def test_pipeline_accepts_trusted_independent_signature_and_consumes_nonce(
    tmp_path, monkeypatch
):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    _advance_to_verify(controller, run)
    attestation = _signed_attestation(controller, run["run_id"])
    recorded = controller.record_evidence(
        run["run_id"], "VERIFY", _verify_payload(attestation)
    )
    verify_evidence = recorded["stages"]["VERIFY"]["evidence"]
    assert verify_evidence["verifier_id"] == "reviewer-1"
    assert verify_evidence["reviewer_name"] == "Independent Reviewer"
    assert verify_evidence["reviewer_github_id"] == "reviewer-1"
    assert verify_evidence["reviewer_organization"] == "Independent Review Group"
    assert verify_evidence["review_record_id"] == "CKNEXUS-REVIEW-TEST-001"
    assert verify_evidence["review_outcome"] == "APPROVED"
    assert verify_evidence["review_notes_sha256"] == "e" * 64
    assert verify_evidence["review_form_sha256"] == "f" * 64
    advanced = controller.advance(run["run_id"])
    assert advanced["status"] == "INDEPENDENTLY_VERIFIED"
    assert advanced["current_stage"] == "RELEASE"


def test_verify_rejects_forged_signature_and_untrusted_identity(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    _advance_to_verify(controller, run)
    forged = _signed_attestation(controller, run["run_id"])
    forged["signature"] = "A" + forged["signature"][1:]
    with pytest.raises(EvolutionError, match="verifier_signature_invalid"):
        controller.record_evidence(
            run["run_id"], "VERIFY", _verify_payload(forged)
        )
    unknown = _signed_attestation(controller, run["run_id"], key_id="unknown-9")
    with pytest.raises(EvolutionError, match="independent_verifier_not_trusted"):
        controller.record_evidence(
            run["run_id"], "VERIFY", _verify_payload(unknown)
        )


def test_verify_rejects_creator_as_reviewer_and_wrong_candidate_or_diff(
    tmp_path, monkeypatch
):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    _advance_to_verify(controller, run)
    same_actor = _signed_attestation(controller, run["run_id"], key_id="owner-1")
    with pytest.raises(EvolutionError, match="independent_verifier_must_be_distinct"):
        controller.record_evidence(
            run["run_id"], "VERIFY", _verify_payload(same_actor)
        )
    not_approved = _signed_attestation(
        controller, run["run_id"], review_outcome="APPROVED WITH CONDITIONS"
    )
    with pytest.raises(EvolutionError, match="verifier_claims_binding_mismatch"):
        controller.record_evidence(
            run["run_id"], "VERIFY", _verify_payload(not_approved)
        )
    wrong_diff = _signed_attestation(
        controller, run["run_id"], diff_sha256="e" * 64
    )
    with pytest.raises(EvolutionError, match="verifier_claims_binding_mismatch"):
        controller.record_evidence(
            run["run_id"], "VERIFY", _verify_payload(wrong_diff)
        )


def test_pull_request_requires_active_ruleset_block_deleted_files(
    tmp_path, monkeypatch
):
    controller = make_controller(tmp_path, monkeypatch)
    payload = evidence("PULL_REQUEST")
    payload["required_checks"] = [
        item for item in payload["required_checks"]
        if item["name"] != "Block deleted files"
    ]
    with pytest.raises(EvolutionError, match="required_github_checks_not_all_success"):
        controller._validate_stage_payload("PULL_REQUEST", payload)


def test_verify_rejects_expired_and_replayed_attestations(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    first = make_run(controller)
    _advance_to_verify(controller, first)
    now = int(time.time())
    expired = _signed_attestation(
        controller,
        first["run_id"],
        issued_at=now - 1000,
        expires_at=now - 1,
    )
    with pytest.raises(EvolutionError, match="verifier_attestation_expired_or_time_invalid"):
        controller.record_evidence(
            first["run_id"], "VERIFY", _verify_payload(expired)
        )
    nonce = uuid.uuid4().hex
    valid = _signed_attestation(controller, first["run_id"], nonce=nonce)
    controller.record_evidence(first["run_id"], "VERIFY", _verify_payload(valid))
    second = make_run(controller)
    _advance_to_verify(controller, second)
    replay = _signed_attestation(controller, second["run_id"], nonce=nonce)
    with pytest.raises(EvolutionError, match="verifier_attestation_replayed"):
        controller.record_evidence(
            second["run_id"], "VERIFY", _verify_payload(replay)
        )


def test_legacy_completed_verify_without_nonce_cannot_advance(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    record = controller.status(run["run_id"])
    for stage in STAGES[:-1]:
        payload = evidence(stage)
        if stage == "VERIFY":
            payload.pop("attestation", None)
            payload["reviewer"] = "legacy-untrusted-reviewer"
        record["stages"][stage] = {
            "state": "COMPLETE",
            "recorded_at": "2026-12-03T00:00:00+00:00",
            "evidence": {
                "sha256": controller_module._digest(payload),
                "subject_sha": payload["subject_sha"],
                "result": payload["result"],
                "payload": payload,
            },
        }
    release_payload = evidence("RELEASE")
    record["stages"]["RELEASE"] = {
        "state": "EVIDENCE_RECORDED",
        "recorded_at": "2026-12-03T00:00:00+00:00",
        "evidence": {
            "sha256": controller_module._digest(release_payload),
            "subject_sha": release_payload["subject_sha"],
            "result": release_payload["result"],
            "payload": release_payload,
        },
    }
    record["current_stage"] = "RELEASE"
    with controller._connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        controller._save_with_connection(connection, record)
    with pytest.raises(
        EvolutionError, match="verifier_attestation_replay_record_missing"
    ):
        controller.advance(run["run_id"])


def test_advance_rechecks_integrity_of_every_completed_stage(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    record = controller.status(run["run_id"])
    for stage in STAGES[:-1]:
        payload = evidence(stage)
        if stage == "VERIFY":
            payload["attestation"] = {"key_id": "reviewer-1", "claims": {"nonce": "n"}}
        digest = controller_module._digest(payload)
        if stage == "TEST":
            payload["regression_result"] = "FAIL"
        record["stages"][stage] = {
            "state": "COMPLETE",
            "recorded_at": "2026-12-03T00:00:00+00:00",
            "evidence": {
                "sha256": digest,
                "subject_sha": payload["subject_sha"],
                "result": payload["result"],
                "payload": payload,
            },
        }
    release_payload = evidence("RELEASE")
    record["stages"]["RELEASE"] = {
        "state": "EVIDENCE_RECORDED",
        "recorded_at": "2026-12-03T00:00:00+00:00",
        "evidence": {
            "sha256": controller_module._digest(release_payload),
            "subject_sha": release_payload["subject_sha"],
            "result": release_payload["result"],
            "payload": release_payload,
        },
    }
    record["current_stage"] = "RELEASE"
    with controller._connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        controller._save_with_connection(connection, record)
    with pytest.raises(EvolutionError, match="evidence_missing_or_modified"):
        controller.advance(run["run_id"])


def test_create_requires_authenticated_owner_identity(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    with pytest.raises(EvolutionError, match="creator_identity_token_required"):
        controller.create(title="x", objective="y", source_sha=BASE)
    agent_token = controller.identity_verifier.issue(
        service_id="agent-service", agent_id="agent-1", role="agent"
    )
    with pytest.raises(EvolutionError, match="creator_identity_not_authorized"):
        controller.create(
            title="x", objective="y", source_sha=BASE, creator_token=agent_token
        )

def test_controller_uses_parameterized_sqlite_queries(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    assert controller.status(run["run_id"])["run_id"] == run["run_id"]
    with sqlite3.connect(controller.db_path) as connection:
        rows = connection.execute("SELECT COUNT(*) FROM evolution_runs").fetchone()
    assert rows[0] == 1
