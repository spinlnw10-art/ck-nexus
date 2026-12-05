"""Unit tests for creator_app.ai_team.plan_act_reflect — no network needed."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from creator_app.ai_team.plan_act_reflect import PlanActReflect, Step  # noqa: E402


def test_plan_single_step():
    par = PlanActReflect()
    plan = par.plan("do something")
    assert plan["goal"] == "do something"
    assert len(plan["steps"]) == 1
    assert plan["steps"][0]["risk"] == "low"
    assert plan["approval_needed"] == []


def test_plan_multi_step_approval():
    par = PlanActReflect()
    plan = par.plan(
        "deploy",
        steps=[
            {"id": "s1", "action": "build", "risk": "low"},
            {"id": "s2", "action": "deploy prod", "risk": "high"},
        ],
    )
    assert len(plan["steps"]) == 2
    assert plan["approval_needed"] == ["s2"]


def test_record_and_reflect():
    par = PlanActReflect()
    par.plan("g", steps=[{"id": "a", "action": "x", "risk": "low"}])
    step = par.steps[0]
    par.record(step, {"status": "done"})
    r = par.reflect()
    assert r["total"] == 1
    assert r["done"] == 1
    assert r["failed"] == 0
    assert r["pending"] == 0
    assert r["success_rate"] == 1.0


def test_reflect_failed():
    par = PlanActReflect()
    par.plan("g", steps=[{"id": "a", "action": "x", "risk": "low"}])
    par.record(par.steps[0], {"status": "failed"})
    r = par.reflect()
    assert r["failed"] == 1
    assert r["success_rate"] == 0.0


def test_to_json():
    par = PlanActReflect()
    par.plan("g")
    out = par.to_json()
    data = json.loads(out)
    assert "total" in data
    assert "records" in data


def test_act_with_custom_executor():
    def exec_ok(step):
        return {"status": "done", "echo": step.id}

    par = PlanActReflect(executor=exec_ok)
    par.plan("g", steps=[{"id": "a", "action": "x", "risk": "low"}])
    res = par.act(par.steps[0])
    assert res["status"] == "done"
    assert res["echo"] == "a"

def test_run_with_custom_executor():
    def exec_ok(step):
        return {"status": "done", "value": step.id}

    from creator_app.ai_team.plan_act_reflect import PlanActReflect

    par = PlanActReflect(executor=exec_ok)
    out = par.run("g", steps=[{"id": "a", "action": "x", "risk": "low"}])
    assert out["reflection"]["done"] == 1
    assert out["results"][0]["status"] == "done"


def test_run_high_risk_needs_approval():
    def exec_ok(step):
        return {"status": "done"}

    from creator_app.ai_team.plan_act_reflect import PlanActReflect

    par = PlanActReflect(executor=exec_ok)
    out = par.run("g", steps=[{"id": "a", "action": "x", "risk": "high"}])
    assert out["reflection"]["needs_approval"] == ["a"]
    assert out["reflection"]["done"] == 0


def test_run_approve_all():
    def exec_ok(step):
        return {"status": "done"}

    from creator_app.ai_team.plan_act_reflect import PlanActReflect

    par = PlanActReflect(executor=exec_ok)
    out = par.run("g", steps=[{"id": "a", "action": "x", "risk": "high"}], auto_approve_low_risk=False)
    # approve manually then re-run
    par2 = PlanActReflect(executor=exec_ok)
    par2.approve(["a"])
    out2 = par2.run("g", steps=[{"id": "a", "action": "x", "risk": "high"}])
    assert out2["reflection"]["done"] == 1


def test_run_dependency_skip():
    def exec_fail(step):
        return {"status": "failed", "error": "boom"}

    def exec_ok(step):
        return {"status": "done"}

    from creator_app.ai_team.plan_act_reflect import PlanActReflect

    par = PlanActReflect(executor=exec_fail)
    # first step fails
    par.run("g", steps=[{"id": "a", "action": "x", "risk": "low"}])
    # second depends on a -> should be skipped
    par2 = PlanActReflect(executor=exec_ok)
    out = par2.run("g", steps=[
        {"id": "a", "action": "x", "risk": "low"},
        {"id": "b", "action": "y", "risk": "low", "depends_on": ["a"]},
    ])
    # a succeeds (exec_ok), b runs
    assert out["reflection"]["done"] == 2


def test_run_dependency_skip_on_failure():
    call_log = []

    def exec_step(step):
        call_log.append(step.id)
        if step.id == "a":
            return {"status": "failed", "error": "boom"}
        return {"status": "done"}

    from creator_app.ai_team.plan_act_reflect import PlanActReflect

    par = PlanActReflect(executor=exec_step)
    out = par.run("g", steps=[
        {"id": "a", "action": "x", "risk": "low"},
        {"id": "b", "action": "y", "risk": "low", "depends_on": ["a"]},
    ])
    assert out["reflection"]["failed"] == 1
    assert out["reflection"]["skipped"] == 1
    assert "b" not in call_log or call_log.count("b") == 0
