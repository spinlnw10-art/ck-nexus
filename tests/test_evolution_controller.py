from __future__ import annotations

import json

import pytest

from creator_app.evolution import STAGES, EvolutionController, EvolutionError

BASE = "a" * 40
CANDIDATE = "b" * 40


def evidence(tmp_path, stage, **overrides):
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
        "required_checks": [{"name": "test", "conclusion": "success"}],
        "pr_url": "https://github.com/example/repo/pull/1",
        "candidate_branch": "feature/evolution-test",
        "base_branch": "main",
        "draft": True,
        "release_subject_sha": CANDIDATE,
        "owner_approval": True,
        "q10_q16": {f"Q{i}": "PASS" for i in range(10, 17)},
    }
    payload.update(overrides)
    path = tmp_path / "evidence" / f"{stage.lower()}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path.relative_to(tmp_path)


def create_run(tmp_path):
    return EvolutionController(tmp_path).create(
        title="Test evolution", objective="Test guarded transitions", source_sha=BASE
    )


def test_pipeline_has_ordered_stages_and_starts_at_discovery(tmp_path):
    controller = EvolutionController(tmp_path)
    run = create_run(tmp_path)
    assert tuple(run["stages"]) == STAGES
    assert run["current_stage"] == "DISCOVERY"
    assert run["status"] == "IN_PROGRESS"
    with pytest.raises(EvolutionError, match="requires_evidence"):
        controller.advance(run["run_id"])


def test_pipeline_requires_current_stage_and_valid_evidence(tmp_path):
    controller = EvolutionController(tmp_path)
    run = create_run(tmp_path)
    with pytest.raises(EvolutionError, match="current_stage"):
        controller.record_evidence(run["run_id"], "RESEARCH", evidence(tmp_path, "research"))
    bad = json.loads((tmp_path / evidence(tmp_path, "discovery")).read_text())
    bad.pop("sources")
    artifact = tmp_path / "evidence" / "bad-discovery.json"
    artifact.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(EvolutionError, match="missing_evidence_fields"):
        controller.record_evidence(run["run_id"], "DISCOVERY", artifact.relative_to(tmp_path))


def test_pipeline_advances_only_after_evidence_and_binds_candidate_sha(tmp_path):
    controller = EvolutionController(tmp_path)
    run = create_run(tmp_path)
    path = evidence(tmp_path, "discovery")
    controller.record_evidence(run["run_id"], "DISCOVERY", path)
    advanced = controller.advance(run["run_id"])
    assert advanced["current_stage"] == "RESEARCH"
    with pytest.raises(EvolutionError, match="evidence_must_match_current_stage"):
        controller.record_evidence(run["run_id"], "DISCOVERY", path)


def test_pipeline_rejects_failed_test_and_security_gates(tmp_path):
    controller = EvolutionController(tmp_path)
    create_run(tmp_path)
    bad = json.loads((tmp_path / evidence(tmp_path, "test")).read_text())
    bad["exit_codes"] = [1]
    with pytest.raises(EvolutionError, match="test_exit_codes"):
        controller._validate_stage_payload("TEST", bad)
    bad["exit_codes"] = [0]
    bad["secret_scan"] = "FAIL"
    with pytest.raises(EvolutionError, match="security_gate"):
        controller._validate_stage_payload("SECURITY", bad)


def test_pipeline_rejects_evidence_path_traversal(tmp_path):
    controller = EvolutionController(tmp_path)
    run = create_run(tmp_path)
    outside = tmp_path.parent / "outside.json"
    outside.write_text("{}")
    with pytest.raises(EvolutionError, match="repository_relative"):
        controller.record_evidence(run["run_id"], "DISCOVERY", outside)


def test_pipeline_detects_tampered_evidence_before_advancing(tmp_path):
    controller = EvolutionController(tmp_path)
    run = create_run(tmp_path)
    path = evidence(tmp_path, "discovery")
    controller.record_evidence(run["run_id"], "DISCOVERY", path)
    (tmp_path / path).write_text('{"tampered": true}')
    with pytest.raises(EvolutionError, match="modified"):
        controller.advance(run["run_id"])


def test_release_requires_owner_approval_and_every_current_release_gate(tmp_path):
    controller = EvolutionController(tmp_path)
    create_run(tmp_path)
    # Exercise the release payload validator directly; earlier stages are covered above.
    path = evidence(tmp_path, "release")
    payload = json.loads((tmp_path / path).read_text())
    payload["subject_sha"] = CANDIDATE
    with pytest.raises(EvolutionError, match="explicit_owner"):
        controller._validate_stage_payload("RELEASE", {**payload, "owner_approval": False})
    incomplete = {**payload, "q10_q16": {"Q10": "PASS"}}
    with pytest.raises(EvolutionError, match="q10_q16"):
        controller._validate_stage_payload("RELEASE", incomplete)
    controller._validate_stage_payload("RELEASE", payload)


def test_implementation_requires_full_candidate_sha(tmp_path):
    controller = EvolutionController(tmp_path)
    create_run(tmp_path)
    payload = json.loads((tmp_path / evidence(tmp_path, "implementation")).read_text())
    payload["candidate_sha"] = "short"
    with pytest.raises(EvolutionError, match="candidate_sha"):
        controller._validate_stage_payload("IMPLEMENT", payload)


def test_complete_pipeline_requires_each_gate_and_stops_at_release_eligibility(tmp_path):
    controller = EvolutionController(tmp_path)
    run = create_run(tmp_path)
    baseline_stages = {
        "DISCOVERY": {
            "sources": ["https://example.org"],
            "observed_at": "2026-12-03T00:00:00Z",
            "candidate_count": 1,
            "result": "PASS",
        },
        "RESEARCH": {
            "source_refs": ["https://example.org"],
            "license_review": "Apache-2.0",
            "security_review": "PASS",
            "maintenance_review": "PASS",
            "result": "PASS",
        },
        "DESIGN": {
            "integration_plan": "adapter",
            "compatibility_review": "PASS",
            "rollback_plan": "disable",
            "result": "PASS",
        },
        "SANDBOX": {
            "workspace_id": "sandbox-1",
            "baseline_sha": BASE,
            "isolation_verified": True,
            "result": "PASS",
        },
    }
    candidate_stages = {
        "IMPLEMENT": {
            "changed_files": ["creator_app/evolution/controller.py"],
            "candidate_sha": CANDIDATE,
            "result": "PASS",
        },
        "TEST": {
            "commands": ["pytest -q"],
            "exit_codes": [0],
            "regression_result": "PASS",
            "result": "PASS",
        },
        "SECURITY": {
            "secret_scan": "PASS",
            "dependency_scan": "PASS",
            "static_analysis": "PASS",
            "result": "PASS",
        },
        "GITHUB_CANDIDATE": {
            "pr_url": "https://github.com/example/repo/pull/2",
            "head_sha": CANDIDATE,
            "candidate_branch": "feature/evolution-test",
            "base_branch": "main",
            "draft": True,
            "result": "PASS",
        },
        "PULL_REQUEST": {
            "head_sha": CANDIDATE,
            "required_checks": [{"name": "test", "conclusion": "success"}],
            "result": "PASS",
        },
        "VERIFY": {
            "reviewer": "independent-reviewer",
            "diff_sha256": "d" * 64,
            "result": "VERIFIED",
        },
        "RELEASE": {
            "release_subject_sha": CANDIDATE,
            "owner_approval": True,
            "q10_q16": {f"Q{i}": "PASS" for i in range(10, 17)},
            "result": "PASS",
        },
    }
    for stage in STAGES:
        payload = {
            "subject_sha": BASE if stage in baseline_stages else CANDIDATE,
            **(baseline_stages.get(stage) or candidate_stages[stage]),
        }
        if stage == "IMPLEMENT":
            payload["subject_sha"] = CANDIDATE
        artifact = tmp_path / "evidence" / f"{stage.lower()}.json"
        artifact.parent.mkdir(parents=True, exist_ok=True)
        artifact.write_text(json.dumps(payload), encoding="utf-8")
        controller.record_evidence(run["run_id"], stage, artifact.relative_to(tmp_path))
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
