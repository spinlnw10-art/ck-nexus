from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from creator_app.credential_broker import CredentialBroker, CredentialId
from creator_app.providers import (
    ClaudeProviderAdapter,
    OllamaProviderAdapter,
    OpenAIProviderAdapter,
    UnsafeLocalProviderUrl,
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


def test_paid_openai_adapter_is_disabled_in_free_only_mode(monkeypatch) -> None:
    monkeypatch.setenv("CKNEXUS_FREE_ONLY", "true")
    broker = CredentialBroker(environment={CredentialId.OPENAI_API_KEY: "sk-test"})
    adapter = OpenAIProviderAdapter(broker, model="gpt-test")
    assert adapter.is_available() is False


@pytest.mark.asyncio
async def test_claude_adapter_uses_messages_api_and_keeps_key_out_of_adapter(monkeypatch) -> None:
    import json
    from io import BytesIO

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-claude-secret")
    captured = {}

    class Response(BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.close()

    def opener(request, timeout):
        captured["url"] = request.full_url
        captured["headers"] = dict(request.header_items())
        captured["body"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return Response(json.dumps({
            "content": [{"type": "text", "text": "claude test response"}]
        }).encode("utf-8"))

    adapter = ClaudeProviderAdapter(opener=opener)
    assert adapter.is_available()
    assert await adapter.invoke("hello") == "claude test response"
    assert captured["url"] == "https://api.anthropic.com/v1/messages"
    assert captured["body"]["model"] == "claude-sonnet-4-5"
    assert captured["headers"]["X-api-key"] == "test-claude-secret"
    assert "test-claude-secret" not in repr(adapter.__dict__)


@pytest.mark.asyncio
async def test_claude_default_transport_uses_exact_anthropic_host_allowlist(monkeypatch) -> None:
    import json
    from io import BytesIO

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-claude-secret")
    captured = {}

    class Response(BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.close()

    def trusted_open(request, *, trusted_hosts, timeout):
        captured["url"] = request.full_url
        captured["trusted_hosts"] = trusted_hosts
        captured["timeout"] = timeout
        return Response(json.dumps({"content": [{"type": "text", "text": "safe"}]}).encode())

    monkeypatch.setattr("creator_app.providers.open_trusted_request", trusted_open)
    adapter = ClaudeProviderAdapter(timeout_seconds=17)

    assert await adapter.invoke("hello") == "safe"
    assert captured == {
        "url": "https://api.anthropic.com/v1/messages",
        "trusted_hosts": {"api.anthropic.com"},
        "timeout": 17,
    }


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
