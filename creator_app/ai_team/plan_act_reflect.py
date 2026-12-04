"""Minimal Plan -> Act -> Reflect loop for Agnes.

Built on top of the existing AutoReplyPlugin (no new framework). Provides a
structured way to (1) plan steps, (2) execute them one at a time, (3) reflect
and optionally retry. Designed to be called by the MCP server or orchestrator.

Usage:
    from creator_app.ai_team.plan_act_reflect import PlanActReflect
    par = PlanActReflect()
    plan = par.plan("fix the failing test in tests/test_foo.py")
    for step in plan["steps"]:
        result = par.act(step)
        par.record(step, result)
    summary = par.reflect()
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Step:
    id: str
    action: str
    files: list[str] = field(default_factory=list)
    depends_on: list[str] = field(default_factory=list)
    risk: str = "low"  # low|med|high
    status: str = "pending"  # pending|done|failed|skipped
    result: Any = None


class PlanActReflect:
    def __init__(self) -> None:
        self.steps: list[Step] = []
        self.records: list[dict[str, Any]] = []

    def plan(self, goal: str, steps: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """Create a plan. If `steps` provided, use them; else a single step."""
        if not steps:
            steps = [{"id": "s1", "action": goal, "files": [], "depends_on": [], "risk": "low"}]
        self.steps = [
            Step(
                id=s.get("id", f"s{i+1}"),
                action=s.get("action", goal),
                files=list(s.get("files", [])),
                depends_on=list(s.get("depends_on", [])),
                risk=s.get("risk", "low"),
            )
            for i, s in enumerate(steps)
        ]
        return {
            "goal": goal,
            "steps": [
                {"id": s.id, "action": s.action, "files": s.files, "depends_on": s.depends_on, "risk": s.risk, "status": s.status}
                for s in self.steps
            ],
            "approval_needed": [s.id for s in self.steps if s.risk in ("med", "high")],
        }

    def act(self, step: Step | dict[str, Any]) -> dict[str, Any]:
        """Execute a single step. Returns a result dict; does not auto-mutate state."""
        if isinstance(step, dict):
            step = next((s for s in self.steps if s.id == step.get("id")), None) or Step(id="?", action=str(step))
        # Placeholder: real execution is delegated to AutoReplyPlugin / orchestrator.
        # This module only structures the loop; callers inject executors.
        return {"step_id": step.id, "status": "needs_executor", "action": step.action}

    def record(self, step: Step | dict[str, Any], result: Any) -> None:
        sid = step.id if isinstance(step, Step) else step.get("id", "?")
        rec = {"step_id": sid, "result": result}
        self.records.append(rec)
        for s in self.steps:
            if s.id == sid:
                s.status = (result or {}).get("status", "done") if isinstance(result, dict) else "done"
                s.result = result

    def reflect(self) -> dict[str, Any]:
        total = len(self.steps)
        done = sum(1 for s in self.steps if s.status == "done")
        failed = sum(1 for s in self.steps if s.status == "failed")
        return {
            "total": total,
            "done": done,
            "failed": failed,
            "pending": total - done - failed,
            "success_rate": (done / total) if total else 0.0,
            "records": self.records,
        }

    def to_json(self) -> str:
        return json.dumps(self.reflect(), ensure_ascii=False, indent=2)