from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .request import ExecutorRiskClass, SkillExecutionRequest, canonical_json


@dataclass(frozen=True, slots=True)
class ApprovalGrant:
    approval_id: str
    fingerprint: str
    approved_by: str
    expires_at: float


def default_approval_db_path() -> Path:
    """Choose a writable per-user state path for approval persistence."""
    xdg_state_home = os.environ.get("XDG_STATE_HOME")
    if xdg_state_home:
        xdg_path = Path(xdg_state_home).expanduser()
        if xdg_path.is_dir() and os.access(xdg_path, os.W_OK):
            return xdg_path / "ck-nexus" / "approvals.sqlite3"

    home = Path.home()
    if home.is_dir() and os.access(home, os.W_OK):
        return home / ".local" / "state" / "ck-nexus" / "approvals.sqlite3"

    import tempfile
    fallback_dir = Path(tempfile.gettempdir()) / f"ck-nexus-approvals-{os.getuid()}"
    fallback_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    return fallback_dir / "approvals.sqlite3"


class StickyApprovalResolver:
    """Approval is bound to immutable execution facts, not merely an approval id.

    Grants are persisted to SQLite so they survive process restarts.
    """

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._db_path = Path(db_path) if db_path else default_approval_db_path()
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        if self._db_path.is_symlink():
            raise PermissionError("approval database must not be a symlink")
        self._lock = threading.RLock()
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._lock, self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS grants (
                    approval_id TEXT PRIMARY KEY,
                    fingerprint TEXT NOT NULL,
                    approved_by TEXT NOT NULL,
                    expires_at REAL NOT NULL
                )
                """
            )

    @staticmethod
    def fingerprint(request: SkillExecutionRequest, risk_class: ExecutorRiskClass) -> str:
        payload = {
            "skill_id": request.skill_id,
            "skill_version": request.skill_version,
            "input_hash": hashlib.sha256(canonical_json(request.inputs).encode()).hexdigest(),
            "actor_id": request.actor_id,
            "tenant_id": request.tenant_id,
            "workspace_id": request.workspace_id,
            "baseline_commit": request.baseline_commit,
            "policy_version": request.policy_version,
            "executor": request.executor.value,
            "risk_class": risk_class.value,
            "granted_capabilities": list(request.granted_capabilities),
            "allowlist_paths": list(request.allowlist_paths),
            "credential_requirements": [
                {
                    "credential_id": item.credential_id,
                    "consumer": item.consumer,
                    "purpose": item.purpose,
                }
                for item in request.credential_requirements
            ],
        }
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(encoded).hexdigest()

    def grant(
        self,
        *,
        approval_id: str,
        fingerprint: str,
        approved_by: str,
        ttl_seconds: int = 900,
    ) -> ApprovalGrant:
        if ttl_seconds <= 0:
            raise ValueError("approval ttl must be positive")
        grant = ApprovalGrant(
            approval_id=approval_id,
            fingerprint=fingerprint,
            approved_by=approved_by,
            expires_at=time.time() + ttl_seconds,
        )
        with self._lock, self._connect() as db:
            db.execute(
                """
                INSERT INTO grants(approval_id, fingerprint, approved_by, expires_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(approval_id) DO UPDATE SET
                    fingerprint = excluded.fingerprint,
                    approved_by = excluded.approved_by,
                    expires_at = excluded.expires_at
                """,
                (approval_id, fingerprint, approved_by, grant.expires_at),
            )
        return grant

    def find_matching(self, fingerprint: str) -> ApprovalGrant | None:
        now = time.time()
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM grants WHERE expires_at > ?", (now,)
            ).fetchall()
        for row in rows:
            if hmac.compare_digest(row["fingerprint"], fingerprint):
                return ApprovalGrant(
                    approval_id=row["approval_id"],
                    fingerprint=row["fingerprint"],
                    approved_by=row["approved_by"],
                    expires_at=row["expires_at"],
                )
        return None

    def is_approved(self, *, approval_id: str | None, fingerprint: str) -> bool:
        if not approval_id:
            return False
        now = time.time()
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM grants WHERE approval_id = ? AND expires_at > ?",
                (approval_id, now),
            ).fetchone()
        if row is None:
            return False
        return hmac.compare_digest(row["fingerprint"], fingerprint)