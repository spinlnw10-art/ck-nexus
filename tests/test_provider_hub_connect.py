from pathlib import Path

from fastapi.testclient import TestClient

from creator_app.api import create_app
from creator_app.config import Settings


def test_provider_key_is_validated_and_session_scoped(tmp_path: Path, monkeypatch) -> None:
    from creator_app import provider_hub

    monkeypatch.setattr(
        provider_hub,
        "_validate_generic",
        lambda *args, **kwargs: {"valid": True, "models": ["test-model"]},
    )
    app = create_app(
        Settings(
            database_path=tmp_path / "provider.db",
            mock_ai=True,
            access_token="",
            rate_limit_per_minute=20,
        )
    )
    secret = "test-provider-secret-value"
    with TestClient(app) as client:
        response = client.post("/api/providers/groq/set-key", json={"key": secret})
        assert response.status_code == 200
        assert response.json()["success"] is True
        assert response.json()["storage"] == "memory_only"
        assert response.json()["runtime_ready"] is False
        assert secret not in response.text
        scan = client.get("/api/providers/scan").json()
        groq = next(item for item in scan if item["slug"] == "groq")
        assert groq["has_key"] is True
        assert secret not in str(scan)


def test_provider_key_route_requires_access_token_when_configured(tmp_path: Path) -> None:
    app = create_app(
        Settings(
            database_path=tmp_path / "protected-provider.db",
            mock_ai=True,
            access_token="provider-route-test-token",
            rate_limit_per_minute=20,
        )
    )
    with TestClient(app) as client:
        response = client.post(
            "/api/providers/groq/set-key",
            json={"key": "test-provider-secret-value"},
        )
        assert response.status_code == 401
