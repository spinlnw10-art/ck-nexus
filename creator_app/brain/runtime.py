"""Composition layer for CK-NEXUS planning, knowledge and bounded learning."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from pathlib import Path

from creator_app.capability_fabric.catalog import CapabilityCatalog
from creator_app.control_plane.orchestrator import ControlPlaneOrchestrator
from creator_app.control_plane.task_store import TaskStore, default_task_database_path
from creator_app.global_knowledge.ebook_store import EbookKnowledgeStore
from creator_app.n8n_intelligence.learning import AgentLearningMemory

from .journal import BrainJournal
from .workspace_worker import WorkspaceCodeWorker


class BrainRuntime:
    """Single facade over existing capabilities; no independent authority plane."""

    def __init__(
        self,
        *,
        root: str | Path,
        journal_path=None,
        task_db_path=None,
        knowledge_db_path=None,
        evidence_dir=None,
        orchestrator=None,
        provider_router=None,
        workspace_worker=None,
    ):
        self.root = Path(root)
        self.catalog_path = self.root / "config" / "capability_catalog.json"
        self.journal_path = Path(
            journal_path or os.getenv("CKNEXUS_BRAIN_DB", self.root / ".state" / "brain.sqlite3")
        )
        self.task_db_path = Path(task_db_path or default_task_database_path(self.root))
        self.knowledge_db_path = Path(
            knowledge_db_path
            or os.getenv("CKNEXUS_EBOOK_DB", "/var/lib/cknexus-knowledge/ebooks.sqlite3")
        )
        self.evidence_dir = Path(evidence_dir or self.root / "evidence" / "auto_dev")
        self.orchestrator = orchestrator or ControlPlaneOrchestrator()
        self.workspace_worker = workspace_worker or (
            WorkspaceCodeWorker(repository_root=self.root, provider_router=provider_router)
            if provider_router is not None
            else None
        )

    def _catalog(self):
        return CapabilityCatalog.load(self.catalog_path)

    def _open_task_count(self):
        if not self.task_db_path.is_file():
            return None
        uri = f"file:{self.task_db_path.as_posix()}?mode=ro"
        with sqlite3.connect(uri, uri=True, timeout=2) as db:
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='control_plane_tasks'"
            ).fetchone()
            if exists is None:
                return 0
            row = db.execute(
                "SELECT COUNT(*) FROM control_plane_tasks WHERE state IN ('queued','running')"
            ).fetchone()
        return int(row[0])

    def status(self):
        try:
            catalog = self._catalog()
            artifacts = catalog.list()
            catalog_state = "available"
            classes = {}
            statuses = {}
            for item in artifacts:
                classes[item.artifact_class.value] = classes.get(item.artifact_class.value, 0) + 1
                statuses[item.status.value] = statuses.get(item.status.value, 0) + 1
        except (OSError, ValueError, KeyError) as exc:
            catalog_state = f"degraded:{type(exc).__name__}"
            artifacts = ()
            classes = {}
            statuses = {}
        tasks = {"database_present": self.task_db_path.is_file(), "open_tasks": None}
        if self.task_db_path.is_file():
            try:
                tasks["open_tasks"] = self._open_task_count()
            except (OSError, sqlite3.Error):
                tasks["status"] = "unavailable"
        knowledge = {"database_present": self.knowledge_db_path.is_file(), "source_count": None}
        if self.knowledge_db_path.is_file():
            try:
                documents = EbookKnowledgeStore(self.knowledge_db_path).list_documents_readonly()
                knowledge["source_count"] = len(documents)
                knowledge["active_source_count"] = sum(
                    not bool(item.get("revoked", False)) for item in documents
                )
                knowledge["revoked_source_count"] = sum(
                    bool(item.get("revoked", False)) for item in documents
                )
            except (OSError, ValueError):
                knowledge["status"] = "unavailable"
        journal = {"database_present": self.journal_path.is_file()}
        if self.journal_path.is_file():
            try:
                journal.update(BrainJournal(self.journal_path).summary(limit=3))
            except (OSError, ValueError):
                journal["status"] = "unavailable"
        else:
            journal.update({"observation_count": 0, "pending_improvement_candidates": 0})
        return {
            "brain_status": "ready_for_planning" if catalog_state == "available" else "degraded",
            "architecture": "CK-NEXUS_BRAIN_FABRIC_V1",
            "catalog": {
                "status": catalog_state,
                "artifact_count": len(artifacts),
                "class_counts": classes,
                "status_counts": statuses,
            },
            "planner": {
                "status": "available",
                "implementation": "ControlPlaneOrchestrator",
                "execution_performed": False,
            },
            "task_queue": tasks,
            "knowledge": {**knowledge, "retrieval_mode": "lexical", "rights_gated_ingestion": True},
            "learning_journal": journal,
            "learning": {
                "status": "evidence_derived",
                "raw_prompts_stored": False,
                "self_reported_outcomes_promoted": False,
            },
            "authority": {
                "core": "CK-NEXUS Core L3 only",
                "external_tools": "NONE",
                "external_mutation_authorized": False,
            },
            "production_status": "NO-GO",
            "q10_status": "NOT_VERIFIED",
            "release_evidence": False,
        }

    def plan(self, request: str, *, priority=2, context=""):
        if not isinstance(request, str) or not request.strip() or len(request) > 20000:
            raise ValueError("request must be non-empty and at most 20000 characters")
        if priority not in {1, 2, 3}:
            raise ValueError("priority must be 1, 2 or 3")
        graph = self.orchestrator.plan(request, priority=priority, context=context)
        return {
            "plan": graph.as_dict(),
            "queue_payloads": self.orchestrator.queue_payloads(graph),
            "execution_state": "PLANNED_NOT_EXECUTED",
            "external_mutation_authorized": False,
            "production_status": "NO-GO",
            "release_evidence": False,
        }

    async def dispatch(
        self,
        request: str,
        *,
        priority=2,
        context="",
        max_repair_cycles=2,
        job_id: str | None = None,
        allowed_paths: list[str] | tuple[str, ...] | None = None,
        source_sha: str | None = None,
    ):
        """Run a role graph with SQLite checkpoints and explicit restart recovery."""
        if not isinstance(request, str) or not request.strip() or len(request) > 20000:
            raise ValueError("request must be non-empty and at most 20000 characters")
        if priority not in {1, 2, 3}:
            raise ValueError("priority must be 1, 2 or 3")
        if (
            isinstance(max_repair_cycles, bool)
            or not isinstance(max_repair_cycles, int)
            or not 0 <= max_repair_cycles <= 5
        ):
            raise ValueError("max_repair_cycles must be between 0 and 5")
        if job_id is not None and (
            not isinstance(job_id, str) or not job_id.strip() or len(job_id) > 128
        ):
            raise ValueError("job_id must be a non-empty string of at most 128 characters")

        if allowed_paths is not None:
            if self.workspace_worker is None:
                raise ValueError("workspace code worker is not configured")
            allowed_paths = self.workspace_worker._validate_allowlist(allowed_paths)
        else:
            allowed_paths = []
        if source_sha is not None and (
            not isinstance(source_sha, str)
            or not source_sha.strip()
            or len(source_sha) not in {40, 64}
        ):
            raise ValueError("source_sha must be a full Git commit SHA")
        if allowed_paths:
            source_sha = self.workspace_worker._resolve_baseline(source_sha)
        store = TaskStore(self.task_db_path)
        job_id = job_id or str(uuid.uuid4())
        existing = store.get(job_id)
        resumed = existing is not None
        if existing is None:
            store.enqueue(
                job_id,
                {
                    "kind": "brain_dispatch",
                    "request": request,
                    "priority": priority,
                    "context": context,
                    "max_repair_cycles": max_repair_cycles,
                    "allowed_paths": allowed_paths,
                    "source_sha": source_sha,
                },
            )
        else:
            saved_payload = json.loads(existing.get("payload_json") or "{}")
            if saved_payload.get("kind") != "brain_dispatch":
                raise ValueError("job_id belongs to a different task type")
            if existing["state"] == "completed":
                saved = json.loads(existing.get("result_json") or "{}")
                return {**saved, "job_id": job_id, "resumed": True, "persisted": True}
            if existing["state"] == "running":
                store.requeue_expired(max_attempts=3)
                existing = store.get(job_id)
                if existing is not None and existing["state"] == "running":
                    raise ValueError(
                        "job is still leased by an active worker; retry after its lease expires"
                    )
            elif existing["state"] == "failed":
                if not store.requeue_failed(job_id, max_attempts=3):
                    raise ValueError("job retry budget exhausted; create a new job")
                existing = store.get(job_id)
            if existing is not None and existing["state"] == "queued":
                payload = saved_payload
                request = payload["request"]
                priority = payload["priority"]
                context = payload.get("context", "")
                max_repair_cycles = payload["max_repair_cycles"]
                allowed_paths = payload.get("allowed_paths") or []
                source_sha = payload.get("source_sha")

        worker_id = f"brain-runtime-{uuid.uuid4().hex}"
        claimed = store.claim_next(worker_id, lease_seconds=300, job_id=job_id)
        if claimed is None:
            raise ValueError("job could not be claimed from the durable queue")
        lease_token = claimed["lease_token"]
        try:
            checkpoint = json.loads(claimed.get("checkpoint_json") or "{}")
            prior_results = checkpoint.get("results", {})
            if not isinstance(prior_results, dict):
                prior_results = {}
            graph = self.orchestrator.plan(request, priority=priority, context=context)
            store.save_checkpoint(
                job_id,
                {
                    "state": "dispatching",
                    "results": {
                        key: value
                        for key, value in prior_results.items()
                        if isinstance(value, dict) and value.get("state") == "completed"
                    },
                    "completed_node_ids": [
                        key
                        for key, value in prior_results.items()
                        if isinstance(value, dict) and value.get("state") == "completed"
                    ],
                },
                worker_id=worker_id,
                lease_token=lease_token,
            )

            def persist_progress(results):
                completed = {
                    key: value
                    for key, value in results.items()
                    if isinstance(value, dict) and value.get("state") == "completed"
                }
                store.save_checkpoint(
                    job_id,
                    {
                        "state": "dispatching",
                        "results": completed,
                        "completed_node_ids": sorted(completed),
                    },
                    worker_id=worker_id,
                    lease_token=lease_token,
                )

            contextual_handlers = None
            if allowed_paths:

                async def implement_node(node, prior_results):
                    research = prior_results.get("task-01-research", {}).get("result", {})
                    return await self.workspace_worker.implement(
                        task=node.task,
                        analysis=research,
                        allowlist_paths=allowed_paths,
                        job_id=job_id,
                        attempt=claimed["attempts"],
                        source_sha=source_sha,
                    )

                async def verify_node(_node, prior_results):
                    implementation = prior_results.get("task-02-implementation", {}).get("result")
                    return await self.workspace_worker.verify_candidate(
                        implementation, allowed_paths
                    )

                def security_node(_node, prior_results):
                    implementation = prior_results.get("task-02-implementation", {}).get("result")
                    return self.workspace_worker.security_scan(implementation, allowed_paths)

                contextual_handlers = {
                    "implementation": implement_node,
                    "verification": verify_node,
                    "security": security_node,
                }

            dispatch_kwargs = {
                "max_repair_cycles": max_repair_cycles,
                "initial_results": prior_results,
                "progress_callback": persist_progress,
            }
            if contextual_handlers is not None:
                dispatch_kwargs["contextual_handlers"] = contextual_handlers
            result = await self.orchestrator.dispatch(graph, **dispatch_kwargs)
            response = {
                "plan": graph.as_dict(),
                "results": result.results,
                "execution_state": result.execution_state.value,
                "execution_mode": (
                    "WORKSPACE_CODE_CANDIDATE" if allowed_paths else "AI_ROLE_ANALYSIS"
                ),
                "code_mutation_performed": False,
                "workspace_mutation_performed": bool(allowed_paths),
                "repository_mutation_performed": False,
                "allowed_paths": allowed_paths,
                "external_mutation_authorized": False,
                "production_status": "NO-GO",
                "release_evidence": False,
                "job_id": job_id,
                "resumed": resumed,
                "persisted": True,
            }
            store.save_checkpoint(
                job_id,
                {
                    "state": (
                        "completed" if result.execution_state.value == "COMPLETED" else "failed"
                    ),
                    "results": {
                        key: value
                        for key, value in result.results.items()
                        if isinstance(value, dict) and value.get("state") == "completed"
                    },
                    "completed_node_ids": sorted(
                        key
                        for key, value in result.results.items()
                        if isinstance(value, dict) and value.get("state") == "completed"
                    ),
                },
                worker_id=worker_id,
                lease_token=lease_token,
            )
            store.finish(
                job_id,
                success=result.execution_state.value == "COMPLETED",
                result=response,
                error=(
                    None
                    if result.execution_state.value == "COMPLETED"
                    else "one or more workflow stages failed"
                ),
                worker_id=worker_id,
                lease_token=lease_token,
            )
            return response
        except Exception as exc:
            import contextlib

            with contextlib.suppress(ValueError, sqlite3.Error):
                store.finish(
                    job_id,
                    success=False,
                    error=f"dispatch interrupted: {type(exc).__name__}",
                    result={
                        "job_id": job_id,
                        "execution_state": "FAILED",
                        "external_mutation_authorized": False,
                        "production_status": "NO-GO",
                    },
                    worker_id=worker_id,
                    lease_token=lease_token,
                )
            raise

    def learning_context(self, task):
        return AgentLearningMemory(self.evidence_dir, max_records=20).context_for(task)

    def record_observation(self, **kwargs):
        return BrainJournal(self.journal_path).record_observation(**kwargs)

    def propose_improvement(self, **kwargs):
        return BrainJournal(self.journal_path).propose_improvement(**kwargs)

    def journal_summary(self):
        if not self.journal_path.is_file():
            return {
                "observation_count": 0,
                "pending_improvement_candidates": 0,
                "raw_prompts_or_outputs_stored": False,
            }
        return BrainJournal(self.journal_path).summary()

    def knowledge_search(self, query, *, limit=8):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must not be empty")
        if not 1 <= limit <= 20:
            raise ValueError("limit must be between 1 and 20")
        if not self.knowledge_db_path.is_file():
            return []
        hits = EbookKnowledgeStore(self.knowledge_db_path).search_readonly(query, limit=limit)
        return [
            {
                "chunk_id": h.chunk_id,
                "source_sha256": h.source_sha256,
                "title": h.title,
                "chapter_id": h.chapter_id,
                "chunk_order": h.chunk_order,
                "text": h.text,
            }
            for h in hits
        ]
