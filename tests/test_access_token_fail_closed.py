"""Regression tests: access-token auth must fail closed on network exposure.

Exposure is decided by the bind address and the peer address, never by the
environment name. See creator_app/access_guard.py.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from creator_app.access_guard import (
    enforce_access_token,
    is_loopback_host,
    is_placeholder_secret,
)
from creator_app.api import create_app
from creator_app.config import Settings
from creator_app.unified_control import install_unified_control

TOKEN = "unit-test-access-secret-0123456789"
REMOTE_CLIENT = ("203.0.113.7", 50000)
ENVIRONMENTS = ("development", "test", "staging", "production")
NON_LOOPBACK_BINDS = ("0.0.0.0", "::", "[::]", "", "192.168.1.10", "example.com")
LOOPBACK_BINDS = ("127.0.0.1", "127.0.0.2", "::1", "[::1]", "localhost")
MISSING_OR_PLACEHOLDER = (
    "",
    "   ",
    "CHANGE_ME_RANDOM",
    "change-me",
    "replace-with-long-random-token",
    "<access-token>",
)
PLACEHOLDERS = tuple(value for value in MISSING_OR_PLACEHOLDER if value.strip())


def _settings(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "database_path": tmp_path / "auth.db",
        "mock_ai": True,
        "rate_limit_per_minute": 1_000,
    }
    values.update(overrides)
    if "allow_tokenless_loopback" not in overrides:
        environment = str(values.get("environment", "development"))
        bind_host = str(values.get("bind_host", "127.0.0.1"))
        token = str(values.get("access_token", "")).strip()
        values["allow_tokenless_loopback"] = (
            not token and environment in {"development", "test"} and is_loopback_host(bind_host)
        )
    return Settings(**values)  # type: ignore[arg-type]


# --- helpers -----------------------------------------------------------------


@pytest.mark.parametrize("host", LOOPBACK_BINDS)
def test_loopback_hosts_are_detected(host: str) -> None:
    assert is_loopback_host(host)


@pytest.mark.parametrize("host", (*NON_LOOPBACK_BINDS, None, "127.0.0.1.evil", "testclient"))
def test_non_loopback_hosts_are_not_trusted(host: str | None) -> None:
    assert not is_loopback_host(host)


@pytest.mark.parametrize("value", PLACEHOLDERS)
def test_placeholder_tokens_are_detected(value: str) -> None:
    assert is_placeholder_secret(value)


def test_real_token_is_not_a_placeholder() -> None:
    assert not is_placeholder_secret(TOKEN)


# --- startup gate --------------------------------------------------------------


@pytest.mark.parametrize("environment", ENVIRONMENTS)
@pytest.mark.parametrize("bind_host", NON_LOOPBACK_BINDS)
@pytest.mark.parametrize("token", MISSING_OR_PLACEHOLDER)
def test_non_loopback_bind_without_real_token_refuses_startup(
    tmp_path: Path, environment: str, bind_host: str, token: str
) -> None:
    settings = _settings(tmp_path, environment=environment, bind_host=bind_host, access_token=token)
    with pytest.raises(RuntimeError, match="Startup blocked"):
        settings.validate_startup()


@pytest.mark.parametrize("environment", ENVIRONMENTS)
@pytest.mark.parametrize("bind_host", LOOPBACK_BINDS)
@pytest.mark.parametrize("token", PLACEHOLDERS)
def test_placeholder_token_refuses_startup_even_on_loopback(
    tmp_path: Path, environment: str, bind_host: str, token: str
) -> None:
    settings = _settings(tmp_path, environment=environment, bind_host=bind_host, access_token=token)
    with pytest.raises(RuntimeError, match="placeholder"):
        settings.validate_startup()


@pytest.mark.parametrize("environment", ("development", "test", "staging"))
@pytest.mark.parametrize("bind_host", LOOPBACK_BINDS)
def test_loopback_development_without_token_still_starts(
    tmp_path: Path, environment: str, bind_host: str
) -> None:
    _settings(tmp_path, environment=environment, bind_host=bind_host).validate_startup()


def test_tokenless_loopback_requires_explicit_opt_in(tmp_path: Path) -> None:
    settings = _settings(
        tmp_path, environment="development", bind_host="127.0.0.1", allow_tokenless_loopback=False
    )
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/agents")
    assert response.status_code == 401


def test_production_loopback_without_token_still_refuses(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="Production startup blocked"):
        _settings(tmp_path, environment="production").validate_startup()


@pytest.mark.parametrize("environment", ENVIRONMENTS)
@pytest.mark.parametrize("bind_host", (*NON_LOOPBACK_BINDS, *LOOPBACK_BINDS))
def test_real_token_starts_on_any_bind(tmp_path: Path, environment: str, bind_host: str) -> None:
    _settings(
        tmp_path, environment=environment, bind_host=bind_host, access_token=TOKEN
    ).validate_startup()


@pytest.mark.parametrize("environment", ("prod", "qa", "", "Development ", "local"))
def test_unknown_environment_refuses_startup(tmp_path: Path, environment: str) -> None:
    settings = _settings(tmp_path, environment=environment, access_token=TOKEN)
    with pytest.raises(RuntimeError, match="unknown CKNEXUS_ENVIRONMENT"):
        settings.validate_startup()


def test_create_app_refuses_wildcard_bind_without_token(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="not loopback"):
        create_app(_settings(tmp_path, environment="development", bind_host="0.0.0.0"))


def test_from_env_reads_bind_host_and_blocks_container_default(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Mirrors the Dockerfile default (CKNEXUS_HOST=0.0.0.0) with .env.prod.example's
    # CKNEXUS_ENVIRONMENT=staging: the environment name must not bypass the gate.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CKNEXUS_ENVIRONMENT", "staging")
    monkeypatch.setenv("CKNEXUS_HOST", "0.0.0.0")
    monkeypatch.setenv("CKNEXUS_ACCESS_TOKEN", "")
    with pytest.raises(RuntimeError, match="not loopback"):
        Settings.from_env()


def test_from_env_defaults_to_loopback(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CKNEXUS_ENVIRONMENT", "development")
    monkeypatch.delenv("CKNEXUS_HOST", raising=False)
    monkeypatch.setenv("CKNEXUS_ACCESS_TOKEN", "")
    monkeypatch.setenv("CKNEXUS_ALLOW_TOKENLESS_LOOPBACK", "true")
    assert Settings.from_env().bind_host == "127.0.0.1"
    assert Settings.from_env().allow_tokenless_loopback is True


# --- request gate --------------------------------------------------------------


@pytest.mark.parametrize("environment", ENVIRONMENTS)
def test_configured_token_is_enforced_for_remote_clients(tmp_path: Path, environment: str) -> None:
    settings = _settings(tmp_path, environment=environment, bind_host="0.0.0.0", access_token=TOKEN)
    with TestClient(create_app(settings), client=REMOTE_CLIENT) as client:
        missing = client.get("/api/agents")
        empty = client.get("/api/agents", headers={"Authorization": "Bearer "})
        wrong = client.get("/api/agents", headers={"Authorization": "Bearer wrong-token"})
        non_ascii = client.get(
            "/api/agents", headers={"Authorization": "Bearer t\u00f6ken".encode("latin-1")}
        )
        basic = client.get("/api/agents", headers={"Authorization": f"Basic {TOKEN}"})
        valid = client.get("/api/agents", headers={"Authorization": f"Bearer {TOKEN}"})
    for response in (missing, empty, wrong, non_ascii, basic):
        assert response.status_code == 401
    assert valid.status_code == 200


def test_tokenless_loopback_runtime_rejects_remote_peer(tmp_path: Path) -> None:
    settings = _settings(tmp_path, environment="development", bind_host="127.0.0.1")
    with TestClient(create_app(settings), client=REMOTE_CLIENT) as client:
        response = client.get("/api/agents")
    assert response.status_code == 401
    assert "CKNEXUS_ACCESS_TOKEN" in response.json()["detail"]["message"]


@pytest.mark.parametrize("peer", ("127.0.0.1", "::1", "testclient"))
def test_tokenless_loopback_runtime_allows_loopback_peer(tmp_path: Path, peer: str) -> None:
    settings = _settings(tmp_path, environment="development", bind_host="127.0.0.1")
    with TestClient(create_app(settings), client=(peer, 50000)) as client:
        assert client.get("/api/agents").status_code == 200


def test_unified_control_routes_use_same_fail_closed_gate(tmp_path: Path) -> None:
    settings = _settings(tmp_path, environment="development", bind_host="127.0.0.1")
    app = install_unified_control(create_app(settings))
    with TestClient(app, client=REMOTE_CLIENT) as remote:
        assert remote.get("/api/control/manifest").status_code == 401
    with TestClient(app) as local:
        assert local.get("/api/control/manifest").status_code == 200


def test_guard_rejects_tokenless_non_loopback_settings_even_if_startup_skipped() -> None:
    # Defence in depth: settings that bypass validate_startup() still fail closed.
    settings = Settings(environment="development", bind_host="0.0.0.0")
    with pytest.raises(HTTPException) as caught:
        enforce_access_token(settings, None, "127.0.0.1")
    assert caught.value.status_code == 401


@pytest.mark.parametrize("token", PLACEHOLDERS)
def test_guard_never_accepts_placeholder_as_credential(token: str) -> None:
    settings = Settings(environment="development", access_token=token)
    with pytest.raises(HTTPException) as caught:
        enforce_access_token(settings, f"Bearer {token}", "127.0.0.1")
    assert caught.value.status_code == 503


def test_tokenless_loopback_runtime_rejects_forwarded_proxy_request(tmp_path: Path) -> None:
    settings = _settings(tmp_path, environment="development", bind_host="127.0.0.1")
    with TestClient(create_app(settings)) as client:
        response = client.get(
            "/api/agents",
            headers={"X-Forwarded-For": "198.51.100.23", "X-Forwarded-Proto": "https"},
        )
    assert response.status_code == 401
    assert "CKNEXUS_ACCESS_TOKEN" in response.json()["detail"]["message"]


def test_unified_control_rejects_tokenless_forwarded_proxy_request(tmp_path: Path) -> None:
    settings = _settings(tmp_path, environment="development", bind_host="127.0.0.1")
    app = install_unified_control(create_app(settings))
    with TestClient(app) as client:
        response = client.get(
            "/api/control/manifest",
            headers={"Forwarded": 'for="198.51.100.23";proto=https'},
        )
    assert response.status_code == 401
