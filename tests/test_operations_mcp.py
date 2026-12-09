from pathlib import Path

import httpx
import pytest

from creator_app import operations_mcp


@pytest.fixture
def fleet_token_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    path = tmp_path / ".config" / "ck-nexus-mcp" / "token"
    path.parent.mkdir(parents=True)
    return path


async def test_missing_fleet_token(fleet_token_path: Path) -> None:
    assert not fleet_token_path.exists()
    assert await operations_mcp.fleet_status() == {
        "ok": False,
        "error": "fleet_credential_not_configured",
    }


@pytest.mark.parametrize("raw", [b"x" * 31, b"x" * 4098, b"x" * 32 + b"\r\ny"])
async def test_invalid_fleet_token(fleet_token_path: Path, raw: bytes) -> None:
    fleet_token_path.write_bytes(raw)
    fleet_token_path.chmod(0o600)
    assert (await operations_mcp.fleet_status())["error"] == "invalid_fleet_credential"


@pytest.mark.parametrize("symlink", [True, False])
async def test_fleet_token_rejects_symlinks_and_public_files(
    fleet_token_path: Path, symlink: bool
) -> None:
    target = fleet_token_path.with_name("other") if symlink else fleet_token_path
    target.write_bytes(b"x" * 32)
    target.chmod(0o600 if symlink else 0o644)
    if symlink:
        fleet_token_path.symlink_to(target)
    assert (await operations_mcp.fleet_status())["error"] == "invalid_fleet_credential"


def test_fleet_reports_all_targets_and_fails_closed() -> None:
    response = operations_mcp._fleet_targets(
        [
            {"target": "termux", "online": True},
            {"target": "termux", "online": False},
            {"target": "sandbox_vm", "online": "true"},
            {"target": ["vps"], "online": True},
            {"target": "vps", "online": True},
        ]
    )
    assert response == {
        "ok": False,
        "targets": [
            {"target": "sandbox_vm", "online": None, "reported": False},
            {"target": "termux", "online": None, "reported": False},
            {"target": "vps", "online": True, "reported": True},
        ],
    }
    response = operations_mcp._fleet_targets(
        [{"target": name, "online": False} for name in operations_mcp.FLEET_TARGETS]
    )
    assert response["ok"] is True
    assert all(row["reported"] and row["online"] is False for row in response["targets"])


async def test_connection_check_uses_only_fixed_origins(monkeypatch: pytest.MonkeyPatch) -> None:
    requests: set[tuple[str, str]] = set()

    async def check(client: httpx.AsyncClient, path: str) -> int:
        requests.add((str(client.base_url), path))
        return 200

    monkeypatch.setenv("CKNEXUS_OPERATIONS_HERMES_URL", "https://private.example")
    monkeypatch.setattr(operations_mcp, "_status", check)
    report = await operations_mcp.tool_connections()
    assert requests == {("http://127.0.0.1:18766", "/health"), ("https://api.github.com", "/")}
    assert report["hermes"] == "separate_authenticated_connection"


@pytest.mark.parametrize("repo", ["a/../z", "a/..", "https://github.com/a/b", "a/" + "-" * 101])
async def test_github_rejects_invalid_repository(
    monkeypatch: pytest.MonkeyPatch, repo: str
) -> None:
    monkeypatch.setenv("CKNEXUS_OPERATIONS_GITHUB_REPO", repo)
    assert (await operations_mcp.github_pull_request(1))["error"] == (
        "github_repository_not_configured"
    )


async def test_github_bounds_number_and_reports_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CKNEXUS_OPERATIONS_GITHUB_REPO", "owner/repo")
    assert (await operations_mcp.github_pull_request(0))["error"] == "invalid_pull_request_number"

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://api.github.com/repos/owner/repo/pulls/1"
        return httpx.Response(404)

    client = httpx.AsyncClient
    monkeypatch.setattr(
        operations_mcp.httpx,
        "AsyncClient",
        lambda **kwargs: client(transport=httpx.MockTransport(handler), **kwargs),
    )
    assert await operations_mcp.github_pull_request(1) == {"ok": False, "http_status": 404}
