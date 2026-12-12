from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from creator_app.config import Settings
from creator_app.credential_broker import CredentialBroker, CredentialId
from creator_app.providers import (
    ClaudeProviderAdapter,
    OllamaProviderAdapter,
    OpenAIProviderAdapter,
    UnsafeLocalProviderUrl,
    build_provider_router,
    validate_loopback_base_url,
)


def test_ollama_base_url_is_loopback_only() -> None:
    assert validate_loopback_base_url("http://127.0.0.1:11434") == "http://127.0.0.1:11434"
    assert validate_loopback_base_url("http://localhost:11434/") == "http://localhost:11434"
    with pytest.raises(UnsafeLocalProviderUrl):
        validate_loopback_base_url("https://example.com")
    with pytest.raises(UnsafeLocalProviderUrl):
        validate_loopback_base_url("http://user:pass@127.0.0.1:11434")


def test_ollama_requires_enablement_and_model() -> None:
    disabled = OllamaProviderAdapter(
        base_url="http://127.0.0.1:11434", model="gemma3", enabled=False
    )
    missing_model = OllamaProviderAdapter(base_url="http://127.0.0.1:11434", model="", enabled=True)
    assert disabled.is_available() is False
    assert missing_model.is_available() is False


@pytest.mark.asyncio
async def test_openai_adapter_uses_broker_without_exposing_key() -> None:
    broker = CredentialBroker(environment={CredentialId.OPENAI_API_KEY: "sk-provider-secret"})
    captured = {}

    class Responses:
        async def create(self, *, model, input):
            captured["model"] = model
            captured["input"] = input
            return SimpleNamespace(output_text="provider result")

    class Client:
        def __init__(self):
            self.responses = Responses()

    def factory(**kwargs):
        captured["api_key"] = kwargs["api_key"]
        return Client()

    adapter = OpenAIProviderAdapter(broker, model="gpt-test", client_factory=factory)
    assert adapter.is_available() is True
    result = await adapter.invoke("hello")
    assert result == "provider result"
    assert captured["api_key"] == "sk-provider-secret"
    assert "sk-provider-secret" not in repr(adapter.__dict__)

@pytest.mark.asyncio
async def test_ollama_qwen3_uses_bounded_non_thinking_request() -> None:
    captured = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"message":{"content":"local provider result"}}'

    def opener(request, *, timeout):
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return Response()

    adapter = OllamaProviderAdapter(
        base_url="http://127.0.0.1:11434",
        model="qwen3:4b",
        enabled=True,
        timeout_seconds=180,
        num_ctx=4096,
        num_predict=256,
        opener=opener,
    )

    assert await adapter.invoke("สร้างคำตอบภาษาไทย") == "local provider result"
    assert captured["timeout"] == 180
    assert captured["payload"]["messages"][0]["content"].endswith("/no_think")
    assert captured["payload"]["options"] == {
        "num_ctx": 4096,
        "num_predict": 256,
        "temperature": 0.7,
        "top_p": 0.8,
    }


class _ClaudeResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self._payload = json.dumps(payload).encode("utf-8")

    def __enter__(self) -> _ClaudeResponse:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self) -> bytes:
        return self._payload


async def test_claude_invoke_sends_the_messages_api_request(monkeypatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    captured: dict[str, object] = {}

    def opener(request, timeout=None):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["payload"] = json.loads(request.data)
        captured["headers"] = {k.lower(): v for k, v in request.header_items()}
        return _ClaudeResponse(
            {"content": [{"type": "text", "text": "answer from claude"}]}
        )

    adapter = ClaudeProviderAdapter(model="claude-sonnet-4-5", opener=opener)

    assert adapter.is_available() is True
    assert await adapter.invoke("hello") == "answer from claude"
    assert captured["url"] == "https://api.anthropic.com/v1/messages"
    assert captured["payload"]["messages"] == [{"role": "user", "content": "hello"}]
    assert captured["headers"]["x-api-key"] == "test-key"


async def test_claude_is_unavailable_and_refuses_without_a_key(monkeypatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    adapter = ClaudeProviderAdapter()

    assert adapter.is_available() is False
    with pytest.raises(RuntimeError, match="not configured"):
        await adapter.invoke("hello")


async def test_claude_rejects_an_empty_text_response(monkeypatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    adapter = ClaudeProviderAdapter(opener=lambda *_a, **_k: _ClaudeResponse({"content": []}))

    with pytest.raises(RuntimeError, match="did not contain text"):
        await adapter.invoke("hello")


def _paid_settings() -> Settings:
    return Settings(mock_ai=False, ollama_enabled=False, provider_allow_cloud=True)


def _provider_names(monkeypatch, **env: str) -> list[str]:
    for name in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CKNEXUS_PROVIDER_ALLOW_PAID", "true")
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    router = build_provider_router(
        _paid_settings(),
        CredentialBroker(environment={CredentialId.OPENAI_API_KEY: "sk-test"}),
    )
    return [provider.name for provider in router._providers]


def test_claude_is_registered_last_behind_both_paid_opt_ins(monkeypatch) -> None:
    assert _provider_names(monkeypatch, ANTHROPIC_API_KEY="anthropic-test") == [
        "openai",
        "claude",
    ]


def test_claude_is_skipped_without_its_key(monkeypatch) -> None:
    assert "claude" not in _provider_names(monkeypatch)


def test_claude_is_skipped_when_paid_routing_is_off(monkeypatch) -> None:
    for name in ("GEMINI_API_KEY", "GROQ_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "anthropic-test")
    monkeypatch.delenv("CKNEXUS_PROVIDER_ALLOW_PAID", raising=False)
    router = build_provider_router(
        _paid_settings(),
        CredentialBroker(environment={CredentialId.OPENAI_API_KEY: "sk-test"}),
    )

    assert "claude" not in [provider.name for provider in router._providers]


def test_claude_is_skipped_when_cloud_routing_is_off(monkeypatch) -> None:
    for name in ("GEMINI_API_KEY", "GROQ_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "anthropic-test")
    monkeypatch.setenv("CKNEXUS_PROVIDER_ALLOW_PAID", "true")
    router = build_provider_router(
        Settings(mock_ai=False, ollama_enabled=False, provider_allow_cloud=False),
        CredentialBroker(environment={CredentialId.OPENAI_API_KEY: "sk-test"}),
    )

    assert "claude" not in [provider.name for provider in router._providers]
