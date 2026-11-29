"""Shared fail-closed access-token guard for CK-NEXUS HTTP surfaces.

Security model (independent of the environment name):

* A configured, non-placeholder ``CKNEXUS_ACCESS_TOKEN`` is always enforced with a
  constant-time comparison.
* A placeholder token (for example ``CHANGE_ME_RANDOM`` or
  ``replace-with-long-random-token``) is never accepted as a credential.
* With no token configured, protected routes are reachable only for direct local
  requests to a loopback-bound runtime. Requests carrying common proxy-forwarding
  headers are rejected because a same-host proxy may itself be a loopback peer.
"""

from __future__ import annotations

import hmac
import ipaddress
from typing import TYPE_CHECKING

from fastapi import HTTPException, status

if TYPE_CHECKING:
    from creator_app.config import Settings

# Starlette's in-process TestClient reports this peer name. A real TCP peer always
# reports an IP address, so this value cannot be produced by a network client.
_IN_PROCESS_TEST_CLIENT = "testclient"

_PLACEHOLDER_PREFIXES = ("change_me", "changeme", "change-me")
_PLACEHOLDER_MARKERS = (
    "replace-with",
    "replace_with",
    "replace-me",
    "replace_me",
    "your-token",
    "your_token",
    "placeholder",
    "<",
    ">",
)


def is_placeholder_secret(value: str) -> bool:
    candidate = value.strip().lower()
    if not candidate:
        return False
    if candidate.startswith(_PLACEHOLDER_PREFIXES):
        return True
    return any(marker in candidate for marker in _PLACEHOLDER_MARKERS)


def is_runtime_secret(value: str) -> bool:
    candidate = value.strip()
    return bool(candidate) and not is_placeholder_secret(candidate)


def is_loopback_host(host: str | None) -> bool:
    candidate = (host or "").strip().lower()
    if candidate.startswith("[") and candidate.endswith("]"):
        candidate = candidate[1:-1]
    if not candidate:
        return False
    if candidate == "localhost":
        return True
    try:
        return ipaddress.ip_address(candidate).is_loopback
    except ValueError:
        return False


def tokenless_access_allowed(
    settings: Settings,
    client_host: str | None,
    forwarded_headers_present: bool = False,
) -> bool:
    # A reverse proxy on the same host commonly connects over loopback. In that
    # topology request.client.host is the proxy, not the original Internet client.
    # Do not treat forwarded requests as local-only development traffic.
    if (
        not settings.allow_tokenless_loopback
        or forwarded_headers_present
        or not is_loopback_host(settings.bind_host)
    ):
        return False
    return client_host == _IN_PROCESS_TEST_CLIENT or is_loopback_host(client_host)


def _unauthorized(message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"error": "UNAUTHORIZED", "message": message},
    )


def enforce_access_token(
    settings: Settings,
    authorization: str | None,
    client_host: str | None,
    forwarded_headers_present: bool = False,
) -> None:
    expected = settings.access_token.strip()
    if expected and is_placeholder_secret(expected):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "ACCESS_TOKEN_PLACEHOLDER",
                "message": "CKNEXUS_ACCESS_TOKEN is a placeholder; configure a real secret.",
            },
        )
    if not expected:
        if tokenless_access_allowed(settings, client_host, forwarded_headers_present):
            return
        raise _unauthorized(
            "CKNEXUS_ACCESS_TOKEN is required for network or forwarded access to CK-NEXUS."
        )
    supplied = ""
    if authorization and authorization.startswith("Bearer "):
        supplied = authorization.removeprefix("Bearer ").strip()
    if not supplied or not hmac.compare_digest(supplied.encode(), expected.encode()):
        raise _unauthorized("A valid CK-NEXUS access token is required.")
