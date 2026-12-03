from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from creator_app.ai_team import production_plan

HEAD = "a" * 40
SUBJECT = "b" * 64
STALE_HEAD = "c" * 40


def write_evidence(directory: Path, gate: str, **fields: object) -> None:
    data = {
        "gate": gate,
        "result": "PASS",
        "status": "PASS",
        "release_subject_manifest_sha256": SUBJECT,
        "source_sha": HEAD,
        "production_promotion_allowed": True,
        **fields,
    }
    name = production_plan.EVIDENCE_FILES[gate]
    (directory / name).write_text(json.dumps(data), encoding="utf-8")


def collect(directory: Path, pr: dict[str, object] | None = None, **kwargs: object):
    # Treat the temporary directory as the isolated repository root for tests.
    with patch.object(production_plan, "REPO_ROOT", directory.resolve()):
        return production_plan.collect(
            evidence_dir=directory,
            head_sha=kwargs.pop("head_sha", HEAD),
            subject=kwargs.pop("subject", SUBJECT),
            pr_lookup=lambda branch: pr,
            **kwargs,
        )


def test_missing_evidence_and_pr_never_report_done(tmp_path):
    steps = collect(tmp_path, pr=None)

    assert len(steps) == 12
    assert not [step for step in steps if step.state in {"DONE", "NEXT"}]
    assert production_plan.next_step(steps).step_id == "P0-PR"
    assert "unavailable" in steps[0].note


def test_unreadable_evidence_json_is_unknown(tmp_path):
    (tmp_path / production_plan.EVIDENCE_FILES["Q10"]).write_text("{", "utf-8")

    steps = collect(tmp_path)
    q10 = next(step for step in steps if step.step_id == "Q10")
    assert q10.state == "UNKNOWN"
    assert "missing" in q10.note


def test_gate_passes_only_with_matching_subject_and_source(tmp_path):
    write_evidence(tmp_path, "Q10")

    q10 = next(step for step in collect(tmp_path) if step.step_id == "Q10")
    assert q10.state == "DONE"
    assert q10.source == "evidence"


def test_stale_release_subject_blocks(tmp_path):
    write_evidence(tmp_path, "Q10", release_subject_manifest_sha256="d" * 64)

    q10 = next(step for step in collect(tmp_path) if step.step_id == "Q10")
    assert q10.state == "BLOCKED"
    assert "stale release subject" in q10.note


def test_stale_source_sha_blocks(tmp_path):
    write_evidence(tmp_path, "Q10", source_sha=STALE_HEAD)

    q10 = next(step for step in collect(tmp_path) if step.step_id == "Q10")
    assert q10.state == "BLOCKED"
    assert "stale source" in q10.note


def test_unallowed_promotion_blocks_even_with_pass_result(tmp_path):
    write_evidence(tmp_path, "Q10", production_promotion_allowed=False)

    q10 = next(step for step in collect(tmp_path) if step.step_id == "Q10")
    assert q10.state == "BLOCKED"
    assert "promotion not allowed" in q10.note


def test_undeclared_subject_leaves_gates_unknown(tmp_path):
    write_evidence(tmp_path, "Q10")

    q10 = next(
        step for step in collect(tmp_path, subject=None) if step.step_id == "Q10"
    )
    assert q10.state == "UNKNOWN"
    assert "subject not declared" in q10.note


def test_merged_pr_marks_open_merge_done(tmp_path):
    pr = {"state": "MERGED", "reviewDecision": "APPROVED", "statusCheckRollup": []}

    steps = {step.step_id: step for step in collect(tmp_path, pr=pr)}
    for step_id in ("P0-PR", "P3-MERGE"):
        assert steps[step_id].state == "DONE"
        assert steps[step_id].source == "gh"


def test_failing_check_blocks_ci(tmp_path):
    pr = {
        "state": "OPEN",
        "reviewDecision": "APPROVED",
        "statusCheckRollup": [{"conclusion": "FAILURE"}],
    }

    steps = {step.step_id: step for step in collect(tmp_path, pr=pr)}
    assert steps["P0-PR"].state == "DONE"
    assert steps["P1-CI"].state == "BLOCKED"
    assert steps["P3-MERGE"].state == "BLOCKED"


def test_render_is_bounded_and_shows_every_step(tmp_path):
    steps = collect(tmp_path)
    text = production_plan.render(width=70, steps=steps)

    assert all(len(line) <= 70 for line in text.splitlines())
    for step in steps:
        assert step.step_id in text
    assert "NO-GO" in text


def test_render_clamps_bad_width(tmp_path):
    steps = collect(tmp_path)

    text = production_plan.render(width=10, steps=steps)
    assert {len(line) for line in text.splitlines()} == {production_plan.MIN_WIDTH}

    text = production_plan.render(width=10_000, steps=steps)
    assert {len(line) for line in text.splitlines()} == {production_plan.MAX_WIDTH}


def test_counts_match_steps(tmp_path):
    steps = collect(tmp_path)
    tally = production_plan.counts(steps)

    assert sum(tally.values()) == len(steps)
    assert set(tally) == set(production_plan.STATES)


KNOWN_SHA = "ad2fac7aa0752117dde065c7ad9b0b8d41136aa2"
KNOWN_SUBJECT = "772662ac4ed60e785f30370c0c66bfdf8f798ea5f67fe13063404b20f2f74200"


def test_subject_for_reproduces_the_runbook_subject():
    subject = production_plan.subject_for(KNOWN_SHA)
    if subject is None:
        import pytest

        pytest.skip("git or the frozen commit is unavailable in this checkout")
    assert subject == KNOWN_SUBJECT


def test_subject_for_rejects_invalid_sha():
    assert production_plan.subject_for(None) is None
    assert production_plan.subject_for("not-a-sha") is None
    assert production_plan.subject_for("f" * 40) is None



def test_evidence_directory_rejects_parent_traversal(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    monkeypatch.setattr(production_plan, "REPO_ROOT", root)

    resolved = production_plan._confined_evidence_dir("../outside")

    assert resolved == (root / "evidence").resolve()


def test_evidence_directory_rejects_symlink_escape(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "escape").symlink_to(outside, target_is_directory=True)
    monkeypatch.setattr(production_plan, "REPO_ROOT", root)

    resolved = production_plan._confined_evidence_dir("escape")

    assert resolved == (root / "evidence").resolve()


def test_evidence_file_rejects_symlink_escape(tmp_path):
    safe_dir = tmp_path / "evidence"
    safe_dir.mkdir()
    outside = tmp_path / "outside.json"
    outside.write_text('{"result": "PASS"}', encoding="utf-8")
    (safe_dir / "Q10.json").symlink_to(outside)

    assert production_plan._load_json(safe_dir / "Q10.json") is None
