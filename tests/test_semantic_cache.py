"""Unit tests for creator_app.ai_team.semantic_cache — no network needed."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

sys_path_inserted = False


def _ensure_path():
    global sys_path_inserted
    if not sys_path_inserted:
        import sys
        from pathlib import Path

        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        sys_path_inserted = True


_ensure_path()

from creator_app.ai_team.semantic_cache import SemanticCache  # noqa: E402


def test_set_and_get_exact(tmp_path: Path):
    db = tmp_path / "cache.db"
    cache = SemanticCache(db_path=str(db), ttl_seconds=3600)
    cache.set("hello world", "m1", {"ok": True, "response": "hi"})
    hit = cache.get("hello world", "m1")
    assert hit == {"ok": True, "response": "hi"}
    cache.close()


def test_miss_returns_none(tmp_path: Path):
    db = tmp_path / "cache.db"
    cache = SemanticCache(db_path=str(db), ttl_seconds=3600)
    assert cache.get("nope", "m1") is None
    cache.close()


def test_ttl_expiry(tmp_path: Path):
    db = tmp_path / "cache.db"
    cache = SemanticCache(db_path=str(db), ttl_seconds=0.05)
    cache.set("q", "m", {"ok": True})
    time.sleep(0.15)
    assert cache.get("q", "m") is None
    cache.close()


def test_normalization(tmp_path: Path):
    db = tmp_path / "cache.db"
    cache = SemanticCache(db_path=str(db), ttl_seconds=3600)
    cache.set("  Hello   World  ", "m", {"v": 1})
    assert cache.get("hello world", "m") == {"v": 1}
    cache.close()


def test_stats_and_evict(tmp_path: Path):
    db = tmp_path / "cache.db"
    cache = SemanticCache(db_path=str(db), ttl_seconds=0.05)
    cache.set("a", "m", {"v": 1})
    time.sleep(0.15)
    stats = cache.stats()
    assert stats["total"] == 1
    assert stats["expired"] == 1
    assert stats["live"] == 0
    assert cache.evict_expired() == 1
    assert cache.stats()["total"] == 0
    cache.close()


def test_string_value_roundtrip(tmp_path: Path):
    db = tmp_path / "cache.db"
    cache = SemanticCache(db_path=str(db), ttl_seconds=3600)
    cache.set("q", "m", "plain text")
    assert cache.get("q", "m") == "plain text"
    cache.close()