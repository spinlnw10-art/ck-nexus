from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from creator_app.credential_broker import CredentialBroker, CredentialId
from creator_app.providers import (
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
