from __future__ import annotations

import sqlite3

import pytest

import creator_app.evolution.controller as controller_module
from creator_app.evolution import STAGES, EvolutionController, EvolutionError

BASE = "a" * 40
CANDIDATE = "b" * 40


def make_controller(tmp_path, monkeypatch):
    monkeypatch.setattr(controller_module, "DB_PATH", tmp_path / "evolution.sqlite3")
    return EvolutionController()


def make_run(controller):
    return controller.create(
        title="Test evolution", objective="Test guarded transitions", source_sha=BASE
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
        "diff_sha256": "c" * 64,
        "head_sha": CANDIDATE,
        "required_checks": [
            {"name": "test", "conclusion": "success", "head_sha": CANDIDATE},
            {"name": "preflight", "conclusion": "success", "head_sha": CANDIDATE},
            {"name": "attack-regression", "conclusion": "success", "head_sha": CANDIDATE},
        ],
        "pr_url": "https://github.com/example/repo/pull/1",
        "candidate_branch": "feature/evolution-test",
        "base_branch": "main",
        "draft": True,
        "release_subject_sha": CANDIDATE,
        "owner_approval": True,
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
    with pytest.raises(EvolutionError, match="independent_verifier_authentication_unavailable"):
        controller._validate_stage_payload("VERIFY", evidence("VERIFY"))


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


def test_release_requires_owner_approval_and_every_current_release_gate(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    payload = evidence("RELEASE")
    with pytest.raises(EvolutionError, match="explicit_owner"):
        controller._validate_stage_payload("RELEASE", {**payload, "owner_approval": False})
    incomplete = {**payload, "q10_q16": {"Q10": "PASS"}}
    with pytest.raises(EvolutionError, match="q10_q16"):
        controller._validate_stage_payload("RELEASE", incomplete)
    controller._validate_stage_payload("RELEASE", payload)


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


def test_pipeline_stops_at_verify_until_authenticated_independent_verifier_exists(
    tmp_path, monkeypatch
):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    for stage in STAGES[:STAGES.index("VERIFY")]:
        controller.record_evidence(run["run_id"], stage, evidence(stage))
        advanced = controller.advance(run["run_id"])
    assert advanced["status"] == "PR_CHECKS_PASSED"
    assert advanced["current_stage"] == "VERIFY"
    with pytest.raises(EvolutionError, match="independent_verifier_authentication_unavailable"):
        controller.record_evidence(run["run_id"], "VERIFY", evidence("VERIFY"))
    final = controller.status(run["run_id"])
    assert final["status"] == "PR_CHECKS_PASSED"
    assert final["current_stage"] == "VERIFY"
    assert final["stages"]["VERIFY"]["state"] == "PENDING"
    assert final["authority"]["auto_merge"] is False
    assert final["authority"]["auto_deploy"] is False

def test_controller_uses_parameterized_sqlite_queries(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    assert controller.status(run["run_id"])["run_id"] == run["run_id"]
    with sqlite3.connect(controller.db_path) as connection:
        rows = connection.execute("SELECT COUNT(*) FROM evolution_runs").fetchone()
    assert rows[0] == 1
