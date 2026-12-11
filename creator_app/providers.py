from __future__ import annotations

import asyncio
import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from creator_app.config import Settings
from creator_app.credential_broker import (
    CredentialBroker,
    CredentialId,
    CredentialUnavailable,
)
from creator_app.free_providers import GeminiAdapter, OpenAICompatibleAdapter, QuotaTracker
from creator_app.integration_security import open_trusted_request
from creator_app.provider_router import (
    ProviderCapabilities,
    ProviderKind,
    ProviderRouter,
    ProviderRouterPolicy,
)


class UnsafeLocalProviderUrl(ValueError):
    """Raised when a local provider URL could send data outside the loopback host."""


def validate_loopback_base_url(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"}:
        raise UnsafeLocalProviderUrl("Local provider URL must use HTTP or HTTPS.")
    if parsed.username is not None or parsed.password is not None:
        raise UnsafeLocalProviderUrl("Local provider URL must not contain user information.")
    host = (parsed.hostname or "").lower().rstrip(".")
    if host not in {"localhost", "127.0.0.1", "::1"}:
        raise UnsafeLocalProviderUrl(
            "Local provider URL must resolve to an explicit loopback host."
        )
    if parsed.query or parsed.fragment:
        raise UnsafeLocalProviderUrl(
            "Local provider base URL must not contain query or fragment data."
        )
    return url.rstrip("/")


@dataclass(slots=True)
class MockProviderAdapter:
    name: str = "mock"
    kind: ProviderKind = ProviderKind.MOCK
    capabilities: ProviderCapabilities = ProviderCapabilities(
        features=frozenset({"text"}), models=("mock",)
    )

    def is_available(self) -> bool:
        return True

    async def invoke(self, prompt: str) -> str:
        return f"MOCK_PROVIDER\n{prompt[:4000]}"


class OllamaProviderAdapter:
    name = "ollama"
    kind = ProviderKind.LOCAL

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        enabled: bool,
        timeout_seconds: int = 30,
        num_ctx: int = 4096,
        num_predict: int = 256,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        self.base_url = validate_loopback_base_url(base_url)
        self.model = model.strip()
        self.enabled = enabled
        self.timeout_seconds = timeout_seconds
        self.num_ctx = num_ctx
        self.num_predict = num_predict
        self._opener = opener or urlopen
        self.capabilities = ProviderCapabilities(
            features=frozenset({"text", "local"}),
            models=(self.model,) if self.model else (),
        )

    def is_available(self) -> bool:
        return self.enabled and bool(self.model)

    async def invoke(self, prompt: str) -> str:
        if not self.is_available():
            raise RuntimeError("Ollama provider is not configured.")
        user_prompt = prompt
        options: dict[str, int | float] = {
            "num_ctx": self.num_ctx,
            "num_predict": self.num_predict,
        }
        if self.model.lower().startswith("qwen3"):
            if "/no_think" not in user_prompt[-64:]:
                user_prompt = f"{user_prompt.rstrip()}\n/no_think"
            options.update({"temperature": 0.7, "top_p": 0.8})
        payload = json.dumps(
            {
                "model": self.model,
                "messages": [{"role": "user", "content": user_prompt}],
                "stream": False,
                "options": options,
            }
        ).encode("utf-8")
        request = Request(
            f"{self.base_url}/api/chat",
            data=payload,
            method="POST",
            headers={"Content-Type": "application/json"},
        )

        def _call() -> str:
            with self._opener(request, timeout=self.timeout_seconds) as response:
                body = json.loads(response.read().decode("utf-8"))
            message = body.get("message") or {}
            content = str(message.get("content") or "").strip()
            if not content:
                raise RuntimeError("Ollama response did not contain text output.")
            return content

        return await asyncio.to_thread(_call)


class OpenAIProviderAdapter:
    name = "openai"
    kind = ProviderKind.CLOUD

    def __init__(
        self,
        broker: CredentialBroker,
        *,
        model: str,
        timeout_seconds: int = 90,
        client_factory: Callable[..., Any] | None = None,
    ) -> None:
        self.broker = broker
        self.model = model.strip()
        self.timeout_seconds = timeout_seconds
        self._client_factory = client_factory
        self.capabilities = ProviderCapabilities(
            features=frozenset({"text", "agents-sdk", "web-search"}),
            models=(self.model,) if self.model else (),
        )

    def is_available(self) -> bool:
        return bool(self.model) and self.broker.is_configured(
            CredentialId.OPENAI_API_KEY, consumer="provider.openai"
        )

    async def invoke(self, prompt: str) -> str:
        try:
            lease = self.broker.acquire(CredentialId.OPENAI_API_KEY, consumer="provider.openai")
        except CredentialUnavailable as exc:
            raise RuntimeError("OpenAI credential is not configured.") from exc
        api_key = lease.reveal(consumer="provider.openai")
        if self._client_factory is None:
            from openai import AsyncOpenAI

            client = AsyncOpenAI(api_key=api_key, timeout=self.timeout_seconds)
        else:
            client = self._client_factory(api_key=api_key, timeout=self.timeout_seconds)
        response = await client.responses.create(model=self.model, input=prompt)
        output = str(getattr(response, "output_text", "") or "").strip()
        if not output:
            raise RuntimeError("OpenAI response did not contain text output.")
        return output


class ClaudeProviderAdapter:
    """Anthropic Messages API adapter; the key is read from the environment only."""

    name = "claude"
    kind = ProviderKind.CLOUD

    def __init__(
        self,
        *,
        model: str = "claude-sonnet-4-5",
        timeout_seconds: int = 90,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        self.model = model.strip()
        self.timeout_seconds = timeout_seconds
        self._opener = opener
        self.capabilities = ProviderCapabilities(
            features=frozenset({"text", "reasoning", "coding"}),
            models=(self.model,) if self.model else (),
        )

    def is_available(self) -> bool:
        return bool(self.model) and bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())

    async def invoke(self, prompt: str) -> str:
        key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        if not key or not self.model:
            raise RuntimeError("Claude provider is not configured.")
        payload = json.dumps(
            {
                "model": self.model,
                "max_tokens": 1024,
                "messages": [{"role": "user", "content": prompt}],
            }
        ).encode("utf-8")
        request = Request(
            "https://api.anthropic.com/v1/messages",
            data=payload,
            method="POST",
            headers={
                "content-type": "application/json",
                "x-api-key": key,
                "anthropic-version": "2023-06-01",
            },
        )

        def _call() -> str:
            if self._opener is None:
                response_context = open_trusted_request(
                    request,
                    trusted_hosts={"api.anthropic.com"},
                    timeout=self.timeout_seconds,
                )
            else:
                response_context = self._opener(request, timeout=self.timeout_seconds)
            with response_context as response:
                body = json.loads(response.read().decode("utf-8"))
            output = "\n".join(
                str(block.get("text", ""))
                for block in body.get("content", [])
                if block.get("type") == "text"
            ).strip()
            if not output:
                raise RuntimeError("Claude response did not contain text.")
            return output

        return await asyncio.to_thread(_call)


def build_provider_router(settings: Settings, broker: CredentialBroker) -> ProviderRouter:
    """Build a cost-guarded router; no hosted provider is enabled by default.

    Gemini, Groq, OpenAI and Claude can incur usage charges depending on the account.
    Every hosted provider therefore requires both explicit paid-routing opt-ins, and
    a provider without a key is skipped. Mistral is never selected automatically.
    """
    providers = []
    if settings.mock_ai:
        providers.append(MockProviderAdapter())
    if settings.ollama_enabled:
        providers.append(
            OllamaProviderAdapter(
                base_url=settings.ollama_base_url,
                model=settings.ollama_model,
                enabled=True,
                timeout_seconds=settings.provider_timeout_seconds,
                num_ctx=settings.ollama_num_ctx,
                num_predict=settings.ollama_num_predict,
            )
        )

    quota_tracker = QuotaTracker()
    paid_provider_names: list[str] = []
    # API keys do not prove a provider account has free quota. Fail closed:
    # every hosted provider is disabled unless both paid opt-ins are explicit.
    allow_paid = os.getenv("CKNEXUS_PROVIDER_ALLOW_PAID", "false").strip().lower() in {
        "1", "true", "yes", "on"
    }
    if (
        os.environ.get("GEMINI_API_KEY", "").strip()
        and allow_paid
        and settings.provider_allow_cloud
    ):
        providers.append(
            GeminiAdapter(
                model=os.getenv("CKNEXUS_GEMINI_MODEL", "gemini-2.5-flash"),
                timeout_seconds=min(settings.provider_timeout_seconds, 30),
                quota_tracker=quota_tracker,
            )
        )
        paid_provider_names.append("gemini")
    if (
        os.environ.get("GROQ_API_KEY", "").strip()
        and allow_paid
        and settings.provider_allow_cloud
    ):
        providers.append(
            OpenAICompatibleAdapter(
                name="groq",
                base_url="https://api.groq.com/openai/v1",
                env_key="GROQ_API_KEY",
                model=os.getenv("CKNEXUS_GROQ_MODEL", "openai/gpt-oss-20b"),
                timeout_seconds=min(settings.provider_timeout_seconds, 20),
                quota_tracker=quota_tracker,
            )
        )
        paid_provider_names.append("groq")

    if allow_paid and settings.provider_allow_cloud:
        providers.append(
            OpenAIProviderAdapter(
                broker,
                model=settings.openai_model,
                timeout_seconds=settings.provider_timeout_seconds,
            )
        )
        paid_provider_names.append("openai")

    # Claude is registered last so it never takes traffic that an earlier paid
    # provider already serves. It needs the two paid opt-ins and its own key.
    if (
        os.environ.get("ANTHROPIC_API_KEY", "").strip()
        and allow_paid
        and settings.provider_allow_cloud
    ):
        providers.append(
            ClaudeProviderAdapter(
                model=os.getenv("CKNEXUS_CLAUDE_MODEL", "claude-sonnet-4-5"),
                timeout_seconds=settings.provider_timeout_seconds,
            )
        )
        paid_provider_names.append("claude")

    # No hosted route is reachable unless both paid opt-ins admitted it.
    allow_cloud = bool(paid_provider_names)
    return ProviderRouter(
        providers,
        policy=ProviderRouterPolicy(
            local_first=settings.provider_local_first,
            allow_cloud=allow_cloud,
            max_attempts=min(8, max(1, settings.provider_max_attempts)),
            failure_threshold=settings.provider_failure_threshold,
            circuit_cooldown_seconds=settings.provider_circuit_cooldown_seconds,
        ),
    )
