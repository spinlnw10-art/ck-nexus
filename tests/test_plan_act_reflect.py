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


def test_act_returns_needs_executor():
    par = PlanActReflect()
    par.plan("g", steps=[{"id": "a", "action": "x", "risk": "low"}])
    res = par.act(par.steps[0])
    assert res["status"] == "needs_executor"
    assert res["step_id"] == "a"