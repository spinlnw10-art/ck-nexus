"""Tests for hosted free-provider SSRF protection and opt-in gating.

Covers:
- ``LlmKeySpec.from_mapping`` base_url validation (SSRF / credential exfiltration).
- ``LlmKeyPool.acquire`` default fail-closed for hosted routes.
- Explicit opt-in via ``CKNEXUS_PROVIDER_ALLOW_CLOUD`` + ``verified_free`` +
  trusted host.
"""

from __future__ import annotations

import os

import pytest

from creator_app.credentials.llm_keypool import KeyPoolError, LlmKeyPool, LlmKeySpec


def _clear_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CKNEXUS_PROVIDER_ALLOW_CLOUD", raising=False)
    monkeypatch.delenv("CKNEXUS_HOSTED_FREE_HOST_ALLOWLIST", raising=False)


# ── from_mapping base_url validation ─────────────────────────────────────────


class TestBaseUrlValidation:
    def test_accepts_https_host(self) -> None:
        spec = LlmKeySpec.from_mapping(
            {
                "id": "x",
                "env_var": "X_KEY",
                "base_url": "https://api.example.com/v1",
                "model": "m",
            }
        )
        assert spec.base_url == "https://api.example.com/v1"

    def test_accepts_loopback_http(self) -> None:
        spec = LlmKeySpec.from_mapping(
            {
                "id": "x",
                "env_var": "X_KEY",
                "base_url": "http://127.0.0.1:8080/v1",
                "model": "m",
            }
        )
        assert spec.base_url == "http://127.0.0.1:8080/v1"

    @pytest.mark.parametrize(
        "base_url",
        [
            "http://api.example.com/v1",  # http on non-loopback
            "ftp://api.example.com/v1",  # wrong scheme
            "https:///v1",  # missing host
            "not-a-url",  # no scheme/host
            "https://user:pass@api.example.com/v1",  # user info
            "https://api.example.com/v1?x=1",  # query
            "https://api.example.com/v1#frag",  # fragment
        ],
    )
    def test_rejects_unsafe_base_url(self, base_url: str) -> None:
        with pytest.raises(KeyPoolError):
            LlmKeySpec.from_mapping(
                {
                    "id": "x",
                    "env_var": "X_KEY",
                    "base_url": base_url,
                    "model": "m",
                }
            )

    def test_rejects_invalid_cost_class(self) -> None:
        with pytest.raises(KeyPoolError, match="cost_class"):
            LlmKeySpec.from_mapping(
                {
                    "id": "x",
                    "env_var": "X_KEY",
                    "base_url": "https://api.example.com/v1",
                    "model": "m",
                    "cost_class": "definitely_free",
                }
            )

    def test_cost_class_defaults_to_unknown(self) -> None:
        spec = LlmKeySpec.from_mapping(
            {
                "id": "x",
                "env_var": "X_KEY",
                "base_url": "https://api.example.com/v1",
                "model": "m",
            }
        )
        assert spec.cost_class == "unknown"


# ── acquire() gating ────────────────────────────────────────────────────────


class TestHostedOptInGating:
    def test_default_blocks_hosted_even_if_marked_free(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _clear_opt_in(monkeypatch)
        monkeypatch.setenv("TEST_HOSTED_KEY", "sk-test")
        spec = LlmKeySpec(
            id="hosted",
            env_var="TEST_HOSTED_KEY",
            base_url="https://api.groq.com/openai/v1",
            model="m",
            free=True,
            cost_class="verified_free",
        )
        pool = LlmKeyPool([spec])
        assert pool.acquire() is None
        assert pool.free_fallback is True
        del os.environ["TEST_HOSTED_KEY"]

    def test_opt_in_allows_verified_free_trusted_host(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CKNEXUS_PROVIDER_ALLOW_CLOUD", "true")
        monkeypatch.setenv("TEST_HOSTED_KEY", "sk-test")
        spec = LlmKeySpec(
            id="hosted",
            env_var="TEST_HOSTED_KEY",
            base_url="https://api.groq.com/openai/v1",
            model="m",
            free=True,
            cost_class="verified_free",
        )
        pool = LlmKeyPool([spec])
        sel = pool.acquire()
        assert sel is not None
        assert sel.key_id == "hosted"
        del os.environ["TEST_HOSTED_KEY"]

    def test_opt_in_blocks_untrusted_host(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CKNEXUS_PROVIDER_ALLOW_CLOUD", "true")
        monkeypatch.setenv("TEST_HOSTED_KEY", "sk-test")
        spec = LlmKeySpec(
            id="hosted",
            env_var="TEST_HOSTED_KEY",
            base_url="https://attacker.example/v1",
            model="m",
            free=True,
            cost_class="verified_free",
        )
        pool = LlmKeyPool([spec])
        assert pool.acquire() is None
        assert pool.free_fallback is True
        del os.environ["TEST_HOSTED_KEY"]

    def test_opt_in_blocks_non_verified_cost_class(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CKNEXUS_PROVIDER_ALLOW_CLOUD", "true")
        monkeypatch.setenv("TEST_HOSTED_KEY", "sk-test")
        spec = LlmKeySpec(
            id="hosted",
            env_var="TEST_HOSTED_KEY",
            base_url="https://api.groq.com/openai/v1",
            model="m",
            free=True,
            cost_class="unknown",
        )
        pool = LlmKeyPool([spec])
        assert pool.acquire() is None
        assert pool.free_fallback is True
        del os.environ["TEST_HOSTED_KEY"]

    def test_opt_in_blocks_when_not_marked_free(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CKNEXUS_PROVIDER_ALLOW_CLOUD", "true")
        monkeypatch.setenv("TEST_HOSTED_KEY", "sk-test")
        spec = LlmKeySpec(
            id="hosted",
            env_var="TEST_HOSTED_KEY",
            base_url="https://api.groq.com/openai/v1",
            model="m",
            free=False,
            cost_class="verified_free",
        )
        pool = LlmKeyPool([spec])
        assert pool.acquire() is None
        assert pool.free_fallback is True
        del os.environ["TEST_HOSTED_KEY"]

    def test_host_allowlist_env_extends_trusted_hosts(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CKNEXUS_PROVIDER_ALLOW_CLOUD", "true")
        monkeypatch.setenv("CKNEXUS_HOSTED_FREE_HOST_ALLOWLIST", "custom.example.com")
        monkeypatch.setenv("TEST_HOSTED_KEY", "sk-test")
        spec = LlmKeySpec(
            id="hosted",
            env_var="TEST_HOSTED_KEY",
            base_url="https://custom.example.com/v1",
            model="m",
            free=True,
            cost_class="verified_free",
        )
        pool = LlmKeyPool([spec])
        sel = pool.acquire()
        assert sel is not None
        assert sel.key_id == "hosted"
        del os.environ["TEST_HOSTED_KEY"]

    def test_local_endpoint_still_works_without_opt_in(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _clear_opt_in(monkeypatch)
        monkeypatch.setenv("TEST_LOCAL_KEY", "sk-local")
        spec = LlmKeySpec(
            id="local",
            env_var="TEST_LOCAL_KEY",
            base_url="http://127.0.0.1:11434/v1",
            model="m",
            free=True,
        )
        pool = LlmKeyPool([spec])
        sel = pool.acquire()
        assert sel is not None
        assert sel.key_id == "local"
        del os.environ["TEST_LOCAL_KEY"]


# ── from_environment SSRF protection ─────────────────────────────────────────


class TestFromEnvironmentSSRF:
    def test_rejects_unsafe_custom_hosted_url(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CKNEXUS_LLM_KEYS", '[{"id":"x","env_var":"X_KEY","base_url":"http://evil.example/v1","model":"m"}]')
        monkeypatch.setenv("X_KEY", "sk-test")
        with pytest.raises(KeyPoolError):
            LlmKeyPool.from_environment()
        monkeypatch.delenv("CKNEXUS_LLM_KEYS", raising=False)
        monkeypatch.delenv("X_KEY", raising=False)

    def test_accepts_safe_custom_hosted_url(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(
            "CKNEXUS_LLM_KEYS",
            '[{"id":"x","env_var":"X_KEY","base_url":"https://api.groq.com/openai/v1","model":"m"}]',
        )
        monkeypatch.setenv("X_KEY", "sk-test")
        pool = LlmKeyPool.from_environment()
        assert pool is not None
        assert pool.specs[0].base_url == "https://api.groq.com/openai/v1"
        monkeypatch.delenv("CKNEXUS_LLM_KEYS", raising=False)
        monkeypatch.delenv("X_KEY", raising=False)
