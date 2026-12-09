"""Shared request fixtures that must not require optional crypto extras."""

from __future__ import annotations

from creator_app.agnes.execution.request import ExecutorType, SkillExecutionRequest


def request(execution_id="issuer-exec-1", *, environment="development", capability="code.read"):
    return SkillExecutionRequest(
        execution_id=execution_id,
        correlation_id="corr-issuer",
        skill_id="repo.inspect",
        skill_version="1",
        executor=ExecutorType.INTERNAL,
        goal="inspect repository",
        plan_step={"tool_id": "repo.read", "target_id": "repo:ck-nexus"},
        environment=environment,
        granted_capabilities=(capability,),
    )
