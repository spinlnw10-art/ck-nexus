import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_empty_query():
    from creator_app.ai_team.researcher_subagent import research

    r = research("")
    assert r["ok"] is False
    assert r["error_code"] == "EMPTY_QUERY"


def test_research_with_mocked_tools(monkeypatch):
    from creator_app.ai_team import free_mcp_clients as fmc

    def fake_parallel(q):
        return {"ok": True, "result": "parallel hit for " + q}

    monkeypatch.setattr(fmc, "parallel_search", fake_parallel, raising=False)
    # patch the import inside researcher module
    import creator_app.ai_team.researcher_subagent as rs

    monkeypatch.setattr(rs, "_gather", lambda q: {
        "summary": "parallel hit for " + q,
        "sources": [{"type": "web", "tool": "parallel_search"}],
        "raw_chars": 20,
    })
    rs._last_gather = {"sources": [{"type": "web", "tool": "parallel_search"}]}

    r = rs.research("test query")
    assert r["ok"] is True
    assert "parallel hit" in r["summary"]
    assert r["sources"][0]["tool"] == "parallel_search"


def test_run_isolated_truncation():
    from creator_app.ai_team.subagent_isolation import run_isolated

    r = run_isolated(task="t", executor=lambda: "a" * 10000, max_summary_chars=50)
    assert r["ok"] is True
    assert r["truncated"] is True
    assert len(r["summary"]) <= 50
