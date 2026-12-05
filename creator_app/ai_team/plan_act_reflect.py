"""Plan -> Act -> Reflect loop for Agnes (wired with a real executor).

Built on top of the existing AutoReplyPlugin / routed LLM (no new framework).
Provides a structured way to (1) plan steps, (2) execute them one at a time
through an injected executor, (3) reflect and report.

Usage:
    from creator_app.ai_team.plan_act_reflect import PlanActReflect, default_executor
    par = PlanActReflect(executor=default_executor)
    result = par.run("summarize the auth flow", steps=[...])
    # result: {"plan": {...}, "reflection": {...}, "results": [...]}

The default executor calls the routed LiteLLM proxy (cache + fallback). Callers
may inject any callable ``executor(step: Step) -> dict``.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class Step:
    id: str
    action: str
    files: list[str] = field(default_factory=list)
    depends_on: list[str] = field(default_factory=list)
    risk: str = "low"  # low|med|high
    status: str = "pending"  # pending|done|failed|skipped
    result: Any = None
    started_at: float | None = None
    finished_at: float | None = None


def default_executor(step: Step) -> dict[str, Any]:
    """Default executor: ask the routed LLM to perform the step's action."""
    try:
        from creator_app.ai_team.litellm_proxy import chat_routed

        r = chat_routed(step.action, max_tokens=512)
        if r.get("ok"):
            return {"status": "done", "response": r.get("response"), "cache_hit": r.get("cache_hit")}
        return {"status": "failed", "error": r.get("error_code") or r.get("message")}
    except Exception as exc:  # noqa: BLE001
        return {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}


class PlanActReflect:
    def __init__(self, executor: Callable[[Step], dict[str, Any]] | None = None) -> None:
        self.executor = executor or default_executor
        self.steps: list[Step] = []
        self.records: list[dict[str, Any]] = []
        self.approved: set[str] = set()

    def plan(self, goal: str, steps: list[dict[str, Any]] | None = None) -> dict[str, Any]:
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

    def approve(self, step_ids: list[str]) -> None:
        for sid in step_ids:
            self.approved.add(sid)

    def act(self, step: Step) -> dict[str, Any]:
        if step.risk in ("med", "high") and step.id not in self.approved:
            return {"status": "needs_approval", "step_id": step.id, "risk": step.risk}
        step.started_at = time.time()
        result = self.executor(step)
        step.finished_at = time.time()
        step.status = result.get("status", "done") if isinstance(result, dict) else "done"
        step.result = result
        return result if isinstance(result, dict) else {"status": step.status, "result": result}

    def record(self, step: Step, result: Any) -> None:
        sid = step.id if isinstance(step, Step) else step.get("id", "?")
        self.records.append({"step_id": sid, "result": result})
        for s in self.steps:
            if s.id == sid:
                s.status = (result or {}).get("status", "done") if isinstance(result, dict) else "done"
                s.result = result

    def reflect(self) -> dict[str, Any]:
        total = len(self.steps)
        done = sum(1 for s in self.steps if s.status == "done")
        failed = sum(1 for s in self.steps if s.status == "failed")
        skipped = sum(1 for s in self.steps if s.status == "skipped")
        needs_approval = [s.id for s in self.steps if s.status == "needs_approval"]
        return {
            "total": total,
            "done": done,
            "failed": failed,
            "skipped": skipped,
            "needs_approval": needs_approval,
            "pending": total - done - failed - skipped - len(needs_approval),
            "success_rate": (done / total) if total else 0.0,
            "records": self.records,
        }

    def run(
        self,
        goal: str,
        steps: list[dict[str, Any]] | None = None,
        auto_approve_low_risk: bool = True,
    ) -> dict[str, Any]:
        """Run the full Plan -> Act -> Reflect loop.

        High/med risk steps are skipped unless pre-approved via ``approve()``.
        Low-risk steps run automatically when ``auto_approve_low_risk`` is True.
        """
        plan = self.plan(goal, steps)
        if auto_approve_low_risk:
            self.approve([s.id for s in self.steps if s.risk == "low"])
        results: list[dict[str, Any]] = []
        for step in self.steps:
            # respect dependencies: skip if a dependency failed
            dep_failed = any(
                (next((s for s in self.steps if s.id == d), None) or Step(id=d, action="")).status == "failed"
                for d in step.depends_on
            )
            if dep_failed:
                step.status = "skipped"
                results.append({"step_id": step.id, "status": "skipped", "reason": "dependency_failed"})
                continue
            result = self.act(step)
            self.record(step, result)
            results.append({"step_id": step.id, **(result if isinstance(result, dict) else {"result": result})})
        reflection = self.reflect()
        return {"plan": plan, "results": results, "reflection": reflection}

    def to_json(self) -> str:
        return json.dumps(self.reflect(), ensure_ascii=False, indent=2)