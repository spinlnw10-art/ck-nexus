from creator_app.agnes import mcp_server
from creator_app.global_knowledge.pinterest_store import PinterestReferenceStore


def test_store_upserts_references_without_copying_image_bytes(tmp_path):
    store = PinterestReferenceStore(tmp_path / "pins.sqlite3")
    row = {
        "pin_id": "123",
        "board_id": "456",
        "title": "AI agent architecture",
        "image_url": "https://i.pinimg.com/1200x/abc.jpg",
        "rights_status": "unknown",
        "reusable": False,
    }
    assert store.upsert([row]) == 1
    assert store.upsert([row]) == 1
    assert store.summary() == {"pin_reference_count": 1, "board_count": 1}
    assert store.list(limit=10) == [row]
    raw = (tmp_path / "pins.sqlite3").read_bytes()
    assert b"image bytes" not in raw


def test_db_path_defaults_inside_state_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(mcp_server, "PINTEREST_STATE_DIR", tmp_path)
    monkeypatch.delenv("CKNEXUS_PINTEREST_DB", raising=False)
    assert mcp_server._pinterest_db_path() == (tmp_path / mcp_server.PINTEREST_DB_NAME).resolve()


def test_db_path_override_is_reduced_to_one_file_name(monkeypatch, tmp_path):
    monkeypatch.setattr(mcp_server, "PINTEREST_STATE_DIR", tmp_path)
    monkeypatch.setenv("CKNEXUS_PINTEREST_DB", "../../etc/evil.sqlite3")
    resolved = mcp_server._pinterest_db_path()
    assert resolved == (tmp_path / "evil.sqlite3").resolve()
    assert tmp_path.resolve() in resolved.parents or resolved.parent == tmp_path.resolve()


def test_db_path_ignores_dot_and_empty_values(monkeypatch, tmp_path):
    monkeypatch.setattr(mcp_server, "PINTEREST_STATE_DIR", tmp_path)
    for raw in ("", "..", "."):
        monkeypatch.setenv("CKNEXUS_PINTEREST_DB", raw)
        expected = (tmp_path / mcp_server.PINTEREST_DB_NAME).resolve()
        assert mcp_server._pinterest_db_path() == expected


def test_store_deduplicates_same_pin_across_boards(tmp_path):
    store = PinterestReferenceStore(tmp_path / "pins.sqlite3")
    first = {"pin_id": "123", "board_id": "456", "title": "First"}
    duplicate = {"pin_id": "123", "board_id": "789", "title": "Updated"}
    assert store.upsert([first, duplicate]) == 1
    assert store.summary() == {"pin_reference_count": 1, "board_count": 1}
    assert store.list(limit=10)[0]["title"] == "Updated"
