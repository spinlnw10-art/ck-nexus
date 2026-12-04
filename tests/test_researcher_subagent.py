import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_empty_query():
    from creator_app.ai_team.researcher_subagent import research

    r = research("")
    assert r["ok"] is False
    assert r["error_code"] == "EMPTY_QUERY"


def test_research_with_mocked_process(monkeypatch):
    import creator_app.ai_team.researcher_subagent as rs

    fake_result = {
        "ok": True,
        "summary": "parallel hit for test query",
        "sources": [{"type": "web", "tool": "parallel_search"}],
        "full_bytes": 20,
        "truncated": False,
    }
    monkeypatch.setattr(rs, "run_isolated_process", lambda **kw: fake_result)

    r = rs.research("test query")
    assert r["ok"] is True
    assert "parallel hit" in r["summary"]
    assert r["sources"][0]["tool"] == "parallel_search"


def test_subprocess_entry():
    from creator_app.ai_team.researcher_subagent import _gather
    from creator_app.ai_team.subagent_isolation import _summarize

    # _gather with no network returns empty summary
    result = _gather("nonexistent query xyz")
    assert isinstance(result, dict)
    assert "summary" in result


def test_run_isolated_truncation():
    from creator_app.ai_team.subagent_isolation import run_isolated

    r = run_isolated(task="t", executor=lambda: "a" * 10000, max_summary_chars=50)
    assert r["ok"] is True
    assert r["truncated"] is True
    assert len(r["summary"]) <= 50


def test_run_isolated_process_real():
    from creator_app.ai_team.subagent_isolation import run_isolated_process

    r = run_isolated_process(task="t", query="hello world", max_summary_chars=100)
    # may fail if network unavailable, but should not crash
    assert "ok" in r
    assert "secret_values_exposed" in r or r.get("ok") is False
