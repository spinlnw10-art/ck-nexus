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
        "worker_id": "implementation-worker",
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
            {"name": "test", "conclusion": "success"},
            {"name": "preflight", "conclusion": "success"},
            {"name": "attack-regression", "conclusion": "success"},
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


def test_complete_pipeline_requires_each_gate_and_stops_at_release_eligibility(
    tmp_path, monkeypatch
):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    baseline_stages = {"DISCOVERY", "RESEARCH", "DESIGN", "SANDBOX"}
    candidate_stages = {
        "IMPLEMENT", "TEST", "SECURITY", "GITHUB_CANDIDATE",
        "PULL_REQUEST", "VERIFY", "RELEASE",
    }
    for stage in STAGES:
        assert stage in baseline_stages or stage in candidate_stages
        controller.record_evidence(run["run_id"], stage, evidence(stage))
        advanced = controller.advance(run["run_id"])
        if stage == "GITHUB_CANDIDATE":
            assert advanced["status"] == "PR_OPENED"
            assert advanced["current_stage"] == "PULL_REQUEST"
        if stage == "PULL_REQUEST":
            assert advanced["status"] == "PR_CHECKS_PASSED"
            assert advanced["current_stage"] == "VERIFY"
        if stage == "VERIFY":
            assert advanced["status"] == "INDEPENDENTLY_VERIFIED"
            assert advanced["current_stage"] == "RELEASE"
    final = controller.status(run["run_id"])
    assert final["status"] == "RELEASE_ELIGIBLE"
    assert final["current_stage"] == "COMPLETE"
    assert final["authority"]["auto_merge"] is False
    assert final["authority"]["auto_deploy"] is False
    assert controller.advance(run["run_id"])["current_stage"] == "COMPLETE"


def test_record_evidence_rejects_failed_result_without_locking_stage(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    failed = evidence("DISCOVERY", result="FAIL")
    with pytest.raises(EvolutionError, match="stage_result_not_admissible"):
        controller.record_evidence(run["run_id"], "DISCOVERY", failed)
    assert controller.status(run["run_id"])["stages"]["DISCOVERY"]["state"] == "PENDING"
    accepted = controller.record_evidence(run["run_id"], "DISCOVERY", evidence("DISCOVERY"))
    assert accepted["stages"]["DISCOVERY"]["state"] == "EVIDENCE_RECORDED"


def test_test_evidence_requires_one_exit_code_per_command(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    payload = evidence("TEST", commands=["pytest -q", "ruff check ."], exit_codes=[0])
    with pytest.raises(EvolutionError, match="test_exit_codes"):
        controller._validate_stage_payload("TEST", payload)


def test_implementation_identity_is_persisted_and_verify_cannot_reuse_it(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    run_id = run["run_id"]
    for stage in STAGES[:5]:
        payload = evidence(stage)
        if stage == "IMPLEMENT":
            payload["worker_id"] = "alice"
        controller.record_evidence(run_id, stage, payload)
        controller.advance(run_id)
    record = controller.status(run_id)
    assert record["implementation_identity"] == "alice"
    for stage in STAGES[5:9]:
        controller.record_evidence(run_id, stage, evidence(stage))
        controller.advance(run_id)
    verify = evidence("VERIFY", reviewer="alice")
    verify.pop("worker_id", None)
    verify.pop("implementation_identity", None)
    with pytest.raises(EvolutionError, match="independent_reviewer"):
        controller.record_evidence(run_id, "VERIFY", verify)


def test_controller_uses_parameterized_sqlite_queries(tmp_path, monkeypatch):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    assert controller.status(run["run_id"])["run_id"] == run["run_id"]
    with sqlite3.connect(controller.db_path) as connection:
        rows = connection.execute("SELECT COUNT(*) FROM evolution_runs").fetchone()
    assert rows[0] == 1


def test_verify_rejects_reviewer_matching_persisted_implementation_identity(
    tmp_path, monkeypatch
):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    for stage in STAGES[: STAGES.index("VERIFY")]:
        controller.record_evidence(run["run_id"], stage, evidence(stage))
        controller.advance(run["run_id"])
    # The VERIFY payload omits worker_id: the identity must come from IMPLEMENT.
    payload = evidence("VERIFY", reviewer="implementation-worker")
    payload.pop("worker_id", None)
    with pytest.raises(EvolutionError, match="independent_reviewer"):
        controller.record_evidence(run["run_id"], "VERIFY", payload)


def test_verify_accepts_independent_reviewer_without_repeated_identity(
    tmp_path, monkeypatch
):
    controller = make_controller(tmp_path, monkeypatch)
    run = make_run(controller)
    for stage in STAGES[: STAGES.index("VERIFY")]:
        controller.record_evidence(run["run_id"], stage, evidence(stage))
        controller.advance(run["run_id"])
    payload = evidence("VERIFY", reviewer="independent-reviewer")
    payload.pop("worker_id", None)
    recorded = controller.record_evidence(run["run_id"], "VERIFY", payload)
    assert recorded["stages"]["VERIFY"]["state"] == "EVIDENCE_RECORDED"
    assert (
        recorded["implementation_identity"] == "implementation-worker"
    )
