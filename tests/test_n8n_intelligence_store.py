import sqlite3
from pathlib import Path

from creator_app.n8n_intelligence.models import N8NExecutionEvent
from creator_app.n8n_intelligence.store import N8NIntelligenceStore


def make_event(event_id="e1"):
    return N8NExecutionEvent(
        event_id,
        "exec-1",
        "w1",
        "WF",
        "error",
        "high",
        "failure",
        "boom",
        "2026-10-24T00:00:00Z",
        {},
    )


def test_store_deduplicates_and_counts_repeats(tmp_path: Path):
    store = N8NIntelligenceStore(tmp_path / "events.db")
    first = store.record_event(make_event())
    second = store.record_event(make_event())
    assert first == (True, 1)
    assert second == (False, 2)
    assert (tmp_path / "events.db").stat().st_mode & 0o777 == 0o600
    with sqlite3.connect(store.database) as connection:
        first_seen, last_seen = connection.execute(
            "SELECT first_seen, last_seen FROM n8n_events WHERE event_id=?", ("e1",)
        ).fetchone()
    assert first_seen is not None and last_seen is not None
    assert float(last_seen) >= float(first_seen)


def test_checkpoint_round_trip(tmp_path: Path):
    store = N8NIntelligenceStore(tmp_path / "events.db")
    assert store.checkpoint() is None
    store.set_checkpoint("cursor-1")
    assert store.checkpoint() == "cursor-1"


def test_legacy_unixepoch_schema_is_migrated(tmp_path: Path):
    database = tmp_path / "legacy.db"
    with sqlite3.connect(database) as connection:
        connection.executescript(
            """
            CREATE TABLE n8n_events (
                event_id TEXT PRIMARY KEY,
                execution_id TEXT NOT NULL,
                event_json TEXT NOT NULL,
                repeat_count INTEGER NOT NULL DEFAULT 1,
                first_seen REAL NOT NULL DEFAULT (unixepoch('now')),
                last_seen REAL NOT NULL DEFAULT (unixepoch('now'))
            );
            INSERT INTO n8n_events(
                event_id,execution_id,event_json,repeat_count,first_seen,last_seen
            ) VALUES('legacy','exec-legacy','{}',4,111.0,222.0);
            """
        )

    store = N8NIntelligenceStore(database)

    with sqlite3.connect(database) as connection:
        schema = connection.execute(
            "SELECT sql FROM sqlite_master WHERE name='n8n_events'"
        ).fetchone()[0]
        preserved = connection.execute(
            "SELECT repeat_count,first_seen,last_seen FROM n8n_events WHERE event_id='legacy'"
        ).fetchone()
    assert "unixepoch" not in schema.lower()
    assert preserved == (4, 111.0, 222.0)
    assert store.record_event(make_event("fresh")) == (True, 1)
