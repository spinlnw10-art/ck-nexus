from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from creator_app.brain import BrainJournal, BrainRuntime


def _root(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "config").mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": "1.0.0",
        "artifacts": [
            {
                "id": "core",
                "name": "CK-NEXUS Core",
                "class": "core",
                "status": "present",
                "integration_point": "internal",
                "authority_scope": "L3",
            },
            {
                "id": "provider",
                "name": "Provider",
                "class": "ai_provider",
                "status": "partial",
                "integration_point": "gateway",
                "authority_scope": "NONE",
            },
        ],
    }
    (root / "config" / "capability_catalog.json").write_text(json.dumps(payload), encoding="utf-8")
    return root


def test_brain_status_composes_components_and_fails_closed(tmp_path):
    brain = BrainRuntime(
        root=_root(tmp_path),
        journal_path=tmp_path / "brain.sqlite3",
        task_db_path=tmp_path / "tasks.sqlite3",
        knowledge_db_path=tmp_path / "missing.sqlite3",
        evidence_dir=tmp_path / "missing",
    )
    status = brain.status()
    assert (
        status["brain_status"] == "ready_for_planning" and status["catalog"]["artifact_count"] == 2
    )
    assert (
        status["planner"]["execution_performed"] is False
        and status["authority"]["external_mutation_authorized"] is False
    )
    assert status["production_status"] == "NO-GO" and status["q10_status"] == "NOT_VERIFIED"


def test_brain_plan_never_executes_or_grants_authority(tmp_path):
    brain = BrainRuntime(
        root=_root(tmp_path),
        journal_path=tmp_path / "brain.sqlite3",
        task_db_path=tmp_path / "tasks.sqlite3",
        knowledge_db_path=tmp_path / "missing.sqlite3",
        evidence_dir=tmp_path / "missing",
    )
    result = brain.plan("Improve model fallback and verify tests", priority=2)
    assert result["execution_state"] == "PLANNED_NOT_EXECUTED" and len(result["plan"]["nodes"]) == 4
    assert result["external_mutation_authorized"] is False
    assert all(x["external_mutation_authorized"] is False for x in result["queue_payloads"])


def test_journal_stores_fingerprint_not_raw_task_and_never_claims_verification(tmp_path):
    db = tmp_path / "brain.sqlite3"
    journal = BrainJournal(db)
    task = "private prompt marker DO_NOT_PERSIST"
    result = journal.record_observation(
        task=task,
        outcome="reported_success",
        reason_code="tests_passed_reported",
        evidence_refs=["sha256:abc123"],
        metrics={"duration_ms": 120, "arbitrary_prompt": 999, "input_tokens": 20},
    )
    assert result["raw_task_stored"] is False and result["verification_claimed"] is False
    assert task.encode() not in db.read_bytes() and b"arbitrary_prompt" not in db.read_bytes()
    summary = journal.summary()
    assert summary["observation_count"] == 1 and summary["outcomes"]["reported_success"] == 1
    assert summary["self_reported_outcomes_are_verified"] is False


def test_improvement_proposals_remain_candidates_until_owner_review(tmp_path):
    journal = BrainJournal(tmp_path / "brain.sqlite3")
    item = journal.propose_improvement(
        candidate_type="retrieval_quality",
        title="Add multilingual semantic retrieval",
        rationale=(
            "Benchmark semantic retrieval against lexical baseline using a rights-cleared corpus."
        ),
        evidence_refs=["evidence:retrieval-benchmark-001"],
    )
    assert (
        item["state"] == "candidate"
        and item["owner_approval_required"] is True
        and item["auto_promotion"] is False
    )
    assert journal.summary()["pending_improvement_candidates"] == 1


def test_journal_rejects_untrusted_outcomes_and_secret_shaped_refs(tmp_path):
    journal = BrainJournal(tmp_path / "brain.sqlite3")
    with pytest.raises(ValueError):
        journal.record_observation(task="task", outcome="verified")
    with pytest.raises(ValueError):
        journal.record_observation(
            task="task", outcome="reported_success", evidence_refs=["ghp_" + "a" * 30]
        )


@pytest.mark.asyncio
async def test_brain_dispatch_invokes_role_graph_without_claiming_code_mutation(tmp_path):
    from types import SimpleNamespace

    class FakeGraph:
        def as_dict(self):
            return {"nodes": [{"node_id": "research"}]}

    class FakeOrchestrator:
        def __init__(self):
            self.request = None
            self.repair_cycles = None
            self.initial_results = None

        def plan(self, request, *, priority, context):
            self.request = (request, priority, context)
            return FakeGraph()

        async def dispatch(
            self, graph, *, max_repair_cycles, initial_results=None, progress_callback=None
        ):
            self.repair_cycles = max_repair_cycles
            self.initial_results = initial_results or {}
            results = {"research": {"state": "completed"}}
            if progress_callback is not None:
                progress_callback(results)
            return SimpleNamespace(
                execution_state=SimpleNamespace(value="COMPLETED"),
                results=results,
            )

    orchestrator = FakeOrchestrator()
    brain = BrainRuntime(
        root=_root(tmp_path),
        journal_path=tmp_path / "brain.sqlite3",
        task_db_path=tmp_path / "tasks.sqlite3",
        knowledge_db_path=tmp_path / "missing.sqlite3",
        evidence_dir=tmp_path / "missing",
        orchestrator=orchestrator,
    )
    result = await brain.dispatch(
        "route a CK-NEXUS task",
        priority=1,
        context="preserve development-only boundaries",
        max_repair_cycles=3,
    )
    assert orchestrator.request == (
        "route a CK-NEXUS task",
        1,
        "preserve development-only boundaries",
    )
    assert orchestrator.repair_cycles == 3
    assert result["execution_state"] == "COMPLETED"
    assert result["persisted"] is True and result["job_id"]
    assert orchestrator.initial_results == {}
    assert result["execution_mode"] == "AI_ROLE_ANALYSIS"
    assert result["code_mutation_performed"] is False
    assert result["external_mutation_authorized"] is False
    assert result["production_status"] == "NO-GO"


@pytest.mark.parametrize("cycles", [-1, 6, True, 1.5])
def test_brain_dispatch_rejects_unbounded_repair_cycles(tmp_path, cycles):
    brain = BrainRuntime(
        root=_root(tmp_path),
        journal_path=tmp_path / "brain.sqlite3",
        task_db_path=tmp_path / "tasks.sqlite3",
        knowledge_db_path=tmp_path / "missing.sqlite3",
        evidence_dir=tmp_path / "missing",
    )
    with pytest.raises(ValueError, match="max_repair_cycles"):
        import asyncio

        asyncio.run(brain.dispatch("route task", max_repair_cycles=cycles))


@pytest.mark.asyncio
async def test_brain_dispatch_loads_completed_result_from_sqlite_after_runtime_restart(tmp_path):
    from types import SimpleNamespace

    class FakeGraph:
        def as_dict(self):
            return {"nodes": [{"node_id": "research"}]}

    class FakeOrchestrator:
        def __init__(self):
            self.dispatch_calls = 0

        def plan(self, request, *, priority, context):
            return FakeGraph()

        async def dispatch(
            self, graph, *, max_repair_cycles, initial_results=None, progress_callback=None
        ):
            self.dispatch_calls += 1
            return SimpleNamespace(
                execution_state=SimpleNamespace(value="COMPLETED"),
                results={"research": {"state": "completed", "result": {"answer": "saved"}}},
            )

    db = tmp_path / "shared.sqlite3"
    first_orchestrator = FakeOrchestrator()
    first = BrainRuntime(
        root=_root(tmp_path),
        task_db_path=db,
        orchestrator=first_orchestrator,
        knowledge_db_path=tmp_path / "missing.sqlite3",
    )
    initial = await first.dispatch("persist and recover")
    assert initial["execution_state"] == "COMPLETED"

    restarted_orchestrator = FakeOrchestrator()
    restarted = BrainRuntime(
        root=_root(tmp_path),
        task_db_path=db,
        orchestrator=restarted_orchestrator,
        knowledge_db_path=tmp_path / "missing.sqlite3",
    )
    recovered = await restarted.dispatch("this request is ignored", job_id=initial["job_id"])
    assert recovered["job_id"] == initial["job_id"]
    assert recovered["results"]["research"]["result"]["answer"] == "saved"
    assert restarted_orchestrator.dispatch_calls == 0


@pytest.mark.asyncio
async def test_brain_dispatch_resumes_from_completed_checkpoint_after_expired_lease(tmp_path):
    import sqlite3
    from types import SimpleNamespace

    class FakeGraph:
        def as_dict(self):
            return {"nodes": [{"node_id": "research"}, {"node_id": "implementation"}]}

    class CrashingOrchestrator:
        def plan(self, request, *, priority, context):
            return FakeGraph()

        async def dispatch(
            self, graph, *, max_repair_cycles, initial_results=None, progress_callback=None
        ):
            progress_callback({"research": {"state": "completed", "result": {"note": "saved"}}})
            raise SystemExit("simulated process termination")

    db = tmp_path / "resume.sqlite3"
    interrupted = BrainRuntime(
        root=_root(tmp_path),
        task_db_path=db,
        orchestrator=CrashingOrchestrator(),
        knowledge_db_path=tmp_path / "missing.sqlite3",
    )
    with pytest.raises(SystemExit, match="simulated process termination"):
        await interrupted.dispatch("resume interrupted workflow")

    with sqlite3.connect(db) as connection:
        connection.execute("UPDATE control_plane_tasks SET lease_until=0 WHERE state='running'")

    class ResumingOrchestrator:
        def __init__(self):
            self.initial_results = None

        def plan(self, request, *, priority, context):
            return FakeGraph()

        async def dispatch(
            self, graph, *, max_repair_cycles, initial_results=None, progress_callback=None
        ):
            self.initial_results = initial_results or {}
            assert "research" in self.initial_results
            results = {
                **self.initial_results,
                "implementation": {"state": "completed", "result": {"note": "resumed"}},
            }
            progress_callback(results)
            return SimpleNamespace(
                execution_state=SimpleNamespace(value="COMPLETED"), results=results
            )

    resuming_orchestrator = ResumingOrchestrator()
    restarted = BrainRuntime(
        root=_root(tmp_path),
        task_db_path=db,
        orchestrator=resuming_orchestrator,
        knowledge_db_path=tmp_path / "missing.sqlite3",
    )
    with sqlite3.connect(db) as connection:
        saved_job_id = connection.execute("SELECT job_id FROM control_plane_tasks").fetchone()[0]
    recovered = await restarted.dispatch("ignored after resume", job_id=saved_job_id)
    assert recovered["execution_state"] == "COMPLETED"
    assert resuming_orchestrator.initial_results["research"]["result"]["note"] == "saved"
    assert recovered["results"]["implementation"]["result"]["note"] == "resumed"


@pytest.mark.asyncio
async def test_brain_dispatch_routes_implementation_through_scoped_workspace_worker(tmp_path):
    class FakeWorkspaceWorker:
        @staticmethod
        def _validate_allowlist(paths):
            if not paths:
                raise ValueError("allowlist required")
            return tuple(paths)

        @staticmethod
        def _resolve_baseline(source_sha):
            return source_sha or "a" * 40

        async def implement(self, **kwargs):
            assert kwargs["allowlist_paths"] == ("src/**",)
            assert kwargs["analysis"]["summary"] == "research result"
            return {
                "state": "completed",
                "candidate_status": "UNVERIFIED_CANDIDATE",
                "workspace_id": "candidate-1",
                "repository_mutation_performed": False,
            }

        async def verify_candidate(self, implementation, allowlist_paths):
            assert implementation["workspace_id"] == "candidate-1"
            return {"state": "completed", "verification": "PASSED"}

        def security_scan(self, implementation, allowlist_paths):
            assert implementation["workspace_id"] == "candidate-1"
            return {"state": "completed", "security_scan": "PASSED"}

    class FakeGraph:
        nodes = [
            SimpleNamespace(node_id="task-01-research", role="research", task="research"),
            SimpleNamespace(
                node_id="task-02-implementation", role="implementation", task="implement"
            ),
            SimpleNamespace(node_id="task-03-verification", role="verification", task="verify"),
            SimpleNamespace(node_id="task-04-security", role="security", task="security"),
        ]

        def as_dict(self):
            return {"nodes": [{"node_id": node.node_id, "role": node.role} for node in self.nodes]}

    class FakeOrchestrator:
        def plan(self, request, *, priority, context):
            return FakeGraph()

        async def dispatch(
            self,
            graph,
            *,
            max_repair_cycles,
            initial_results=None,
            progress_callback=None,
            contextual_handlers=None,
        ):
            results = {
                "task-01-research": {
                    "state": "completed",
                    "result": {"summary": "research result"},
                }
            }
            nodes = {node.role: node for node in graph.nodes}
            implementation = await contextual_handlers["implementation"](
                nodes["implementation"], results
            )
            results["task-02-implementation"] = {
                "state": "completed",
                "result": implementation,
            }
            verification = await contextual_handlers["verification"](nodes["verification"], results)
            results["task-03-verification"] = {
                "state": "completed",
                "result": verification,
            }
            security = contextual_handlers["security"](nodes["security"], results)
            results["task-04-security"] = {"state": "completed", "result": security}
            if progress_callback:
                progress_callback(results)
            return SimpleNamespace(
                execution_state=SimpleNamespace(value="COMPLETED"),
                results=results,
            )

    brain = BrainRuntime(
        root=_root(tmp_path),
        task_db_path=tmp_path / "tasks.sqlite3",
        knowledge_db_path=tmp_path / "missing.sqlite3",
        orchestrator=FakeOrchestrator(),
        workspace_worker=FakeWorkspaceWorker(),
    )
    result = await brain.dispatch(
        "implement a scoped change",
        allowed_paths=["src/**"],
        job_id="workspace-worker-job",
        max_repair_cycles=0,
    )
    assert result["execution_state"] == "COMPLETED"
    assert result["execution_mode"] == "WORKSPACE_CODE_CANDIDATE"
    assert result["workspace_mutation_performed"] is True
    assert result["repository_mutation_performed"] is False
    assert result["external_mutation_authorized"] is False
    assert result["results"]["task-03-verification"]["result"]["verification"] == "PASSED"
