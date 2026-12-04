"""Stdlib-only response cache for LLM calls.

Two layers:
- Exact match: normalized (query, model) -> cached response, TTL-based.
- (Optional) semantic: cosine similarity on a cheap embedding; requires a provider.
  Semantic layer is pluggable; default uses exact match only (zero deps).

Usage:
    from creator_app.ai_team.semantic_cache import SemanticCache
    cache = SemanticCache(db_path="cache.db", ttl_seconds=3600)
    hit = cache.get("what is asyncio?", model="ck-nexus-fast")
    if hit is None:
        resp = call_llm(...)
        cache.set("what is asyncio?", model="ck-nexus-fast", value=resp)
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from pathlib import Path
from typing import Any


class SemanticCache:
    def __init__(self, db_path: str = ".cache/llm_cache.db", ttl_seconds: int = 3600) -> None:
        self.db_path = db_path
        self.ttl = ttl_seconds
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, timeout=5.0)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, model TEXT, value TEXT, ts REAL)"
        )
        self._conn.commit()

    @staticmethod
    def _key(query: str, model: str) -> str:
        norm = " ".join((query or "").lower().split())
        return hashlib.sha256(f"{model}::{norm}".encode("utf-8")).hexdigest()

    def get(self, query: str, model: str = "") -> Any | None:
        key = self._key(query, model)
        row = self._conn.execute(
            "SELECT value, ts FROM cache WHERE key=?", (key,)
        ).fetchone()
        if not row:
            return None
        value, ts = row
        if time.time() - ts > self.ttl:
            self._conn.execute("DELETE FROM cache WHERE key=?", (key,))
            self._conn.commit()
            return None
        try:
            return json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return value

    def set(self, query: str, model: str = "", value: Any = None) -> None:
        key = self._key(query, model)
        payload = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        self._conn.execute(
            "INSERT OR REPLACE INTO cache (key, model, value, ts) VALUES (?,?,?,?)",
            (key, model, payload, time.time()),
        )
        self._conn.commit()

    def evict_expired(self) -> int:
        cutoff = time.time() - self.ttl
        cur = self._conn.execute("DELETE FROM cache WHERE ts < ?", (cutoff,))
        self._conn.commit()
        return cur.rowcount

    def stats(self) -> dict[str, int]:
        total = self._conn.execute("SELECT COUNT(*) FROM cache").fetchone()[0]
        expired = self._conn.execute(
            "SELECT COUNT(*) FROM cache WHERE ts < ?", (time.time() - self.ttl,)
        ).fetchone()[0]
        return {"total": total, "expired": expired, "live": total - expired}

    def close(self) -> None:
        self._conn.close()