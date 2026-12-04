"""Thin client for the CK-NEXUS LiteLLM proxy (OpenAI-compatible).

The proxy (see ``infra/litellm/config.yaml``) aggregates several free
providers behind one model name ``ck-nexus-fast`` and handles retry/failover.
This module only calls the proxy over HTTP; it never holds provider keys.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

_DEFAULT_BASE_URL = "http://127.0.0.1:4000"
_DEFAULT_MODEL = "ck-nexus-fast"
_DEFAULT_TIMEOUT = 20.0


def _base_url() -> str:
    return os.getenv("CKNEXUS_LITELLM_BASE_URL", _DEFAULT_BASE_URL).strip().rstrip("/")


def _api_key() -> str:
    return os.getenv("CKNEXUS_LITELLM_API_KEY", "").strip()


def _timeout() -> float:
    raw = os.getenv("CKNEXUS_LITELLM_TIMEOUT_SECONDS", "").strip()
    try:
        value = float(raw) if raw else _DEFAULT_TIMEOUT
    except ValueError:
        return _DEFAULT_TIMEOUT
    return value if value > 0 else _DEFAULT_TIMEOUT


def chat(prompt: str, *, max_tokens: int = 512, model: str = _DEFAULT_MODEL) -> dict[str, Any]:
    """Send a single prompt to the LiteLLM proxy and return a safe result dict.

    Never raises; failures are returned as ``{"ok": False, ...}``.
    Secrets are never included in the result.
    """
    prompt = (prompt or "").strip()
    if not prompt:
        return {"ok": False, "error_code": "EMPTY_PROMPT", "message": "prompt must not be empty"}
    if not 1 <= max_tokens <= 4096:
        return {"ok": False, "error_code": "INVALID_TOKEN_LIMIT", "message": "max_tokens must be 1..4096"}

    base = _base_url()
    if not base:
        return {"ok": False, "error_code": "NO_BASE_URL", "message": "CKNEXUS_LITELLM_BASE_URL is not set"}

    body = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": 0.2,
        }
    ).encode("utf-8")

    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    key = _api_key()
    if key:
        headers["Authorization"] = f"Bearer {key}"

    request = urllib.request.Request(f"{base}/chat/completions", data=body, method="POST", headers=headers)

    try:
        with urllib.request.urlopen(request, timeout=_timeout()) as response:
            payload = json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return {
            "ok": False,
            "error_code": "PROXY_HTTP_ERROR",
            "message": f"LiteLLM proxy returned HTTP {exc.code}",
            "secret_values_exposed": False,
        }
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return {
            "ok": False,
            "error_code": "PROXY_UNAVAILABLE",
            "message": f"LiteLLM proxy unavailable ({type(exc).__name__})",
            "secret_values_exposed": False,
        }

    choices = payload.get("choices") if isinstance(payload, dict) else None
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return {"ok": False, "error_code": "INVALID_RESPONSE", "message": "Proxy returned no choices"}
    message = choices[0].get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        return {"ok": False, "error_code": "EMPTY_RESPONSE", "message": "Proxy returned an empty answer"}

    return {
        "ok": True,
        "mode": "litellm",
        "model": payload.get("model", model),
        "response": content.strip(),
        "usage": payload.get("usage") if isinstance(payload.get("usage"), dict) else None,
        "secret_values_exposed": False,
    }


def status() -> dict[str, Any]:
    """Report proxy configuration without exposing secrets."""
    return {
        "configured": bool(_base_url()),
        "base_url": _base_url(),
        "model": _DEFAULT_MODEL,
        "has_api_key": bool(_api_key()),
        "secret_values_exposed": False,
    }

import time as _time


def _fallback_urls() -> list[str]:
    raw = os.getenv("CKNEXUS_LITELLM_FALLBACK_URLS", "").strip()
    out: list[str] = []
    for part in raw.split(","):
        part = part.strip().rstrip("/")
        if part and part not in out:
            out.append(part)
    primary = _base_url()
    if primary and primary not in out:
        out.insert(0, primary)
    return out


def chat_routed(
    prompt: str,
    *,
    max_tokens: int = 512,
    model: str = _DEFAULT_MODEL,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Chat with client-side fallback across multiple proxy URLs + optional cache.

    Tries each URL in order; retries on rate-limit/connection error with
    exponential backoff. Consults the semantic cache first (exact match).
    """
    prompt = (prompt or "").strip()
    if not prompt:
        return {"ok": False, "error_code": "EMPTY_PROMPT", "message": "prompt must not be empty"}
    if not 1 <= max_tokens <= 4096:
        return {"ok": False, "error_code": "INVALID_TOKEN_LIMIT", "message": "max_tokens must be 1..4096"}

    cache = None
    if use_cache:
        try:
            from creator_app.ai_team.semantic_cache import SemanticCache

            cache = SemanticCache()
            cached = cache.get(prompt, model)
            if cached is not None and isinstance(cached, dict) and cached.get("ok"):
                cached = dict(cached)
                cached["cache_hit"] = True
                return cached
        except Exception:  # noqa: BLE001
            cache = None

    urls = _fallback_urls()
    if not urls:
        return {"ok": False, "error_code": "NO_BASE_URL", "message": "no proxy URL configured"}

    last_err: dict[str, Any] | None = None
    for url in urls:
        for attempt in range(3):
            result = _single_chat(url, prompt, max_tokens=max_tokens, model=model)
            if result.get("ok"):
                if cache is not None:
                    try:
                        cache.set(prompt, model, result)
                    except Exception:  # noqa: BLE001
                        pass
                result["cache_hit"] = False
                return result
            # retry on rate limit / unavailable
            code = result.get("error_code", "")
            if code in ("PROXY_HTTP_ERROR", "PROXY_UNAVAILABLE") and attempt < 2:
                _time.sleep(0.5 * (2 ** attempt))
                continue
            last_err = result
            break
    return last_err or {"ok": False, "error_code": "ALL_PROVIDERS_FAILED", "message": "all proxy URLs failed"}


def _single_chat(url: str, prompt: str, *, max_tokens: int, model: str) -> dict[str, Any]:
    body = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": 0.2,
        }
    ).encode("utf-8")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    key = _api_key()
    if key:
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(f"{url}/chat/completions", data=body, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=_timeout()) as response:
            payload = json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return {"ok": False, "error_code": "PROXY_HTTP_ERROR", "message": f"HTTP {exc.code}", "secret_values_exposed": False}
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "error_code": "PROXY_UNAVAILABLE", "message": f"{type(exc).__name__}", "secret_values_exposed": False}
    choices = payload.get("choices") if isinstance(payload, dict) else None
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return {"ok": False, "error_code": "INVALID_RESPONSE", "message": "no choices", "secret_values_exposed": False}
    message = choices[0].get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        return {"ok": False, "error_code": "EMPTY_RESPONSE", "message": "empty answer", "secret_values_exposed": False}
    return {
        "ok": True,
        "mode": "litellm",
        "model": payload.get("model", model),
        "response": content.strip(),
        "usage": payload.get("usage") if isinstance(payload.get("usage"), dict) else None,
        "secret_values_exposed": False,
    }
