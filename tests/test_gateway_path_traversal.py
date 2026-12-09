"""Adversarial tests: request paths must not escape the authorised route prefix.

Every rejected request must be refused *before* any upstream call (``proxy.calls == []``).
"""

from __future__ import annotations

import pytest

from gateway.config import RoutePolicy
from gateway.errors import GatewayError
from gateway.routing import RouteMatch, validate_request_path
from tests.test_r9_gateway_canonical import make_client

AUTH = {"Authorization": "Bearer ok"}
UPSTREAM = "http://127.0.0.1:8102"
PREFIX = "/api/v1/system/status"

# Sent through the HTTP client; the ASGI server percent-decodes once before routing.
ENCODED_ESCAPES = [
    f"{PREFIX}/%2e%2e/%2e%2e/%2e%2e/admin",
    f"{PREFIX}/%2E%2E/%2E%2E/admin",
    f"{PREFIX}/..%2f..%2f..%2fadmin",
    f"{PREFIX}/%2E%2E%2F%2E%2E%2Fadmin",
    f"{PREFIX}/.%2e/.%2e/admin",
    f"{PREFIX}/%2e./%2e./admin",
    f"{PREFIX}/%252e%252e/%252e%252e/admin",  # double encoding
    f"{PREFIX}/..%5c..%5cadmin",  # encoded backslash
    f"{PREFIX}/%5c..%5c..%5cadmin",
    f"{PREFIX}/%2e%2e%252f%2e%2e%252fadmin",
    f"{PREFIX}/..;/..;/admin",  # matrix-parameter normalisation (Tomcat-style)
    f"{PREFIX}/%00/%2e%2e/admin",
    f"{PREFIX}//admin",
    f"{PREFIX}/%2f%2fevil.example/x",
    f"{PREFIX}/x%3Fa=b",  # decoded '?' would start a query string upstream
    f"{PREFIX}/x%23y",  # decoded '#' would become a fragment upstream
]

# Raw ASGI paths (already decoded), validated directly; HTTP clients normalise some of these.
RAW_ESCAPES = [
    f"{PREFIX}/x?y=1",
    f"{PREFIX}/x#fragment",
    f"{PREFIX}/../../admin",
    f"{PREFIX}/./x",
    f"{PREFIX}/..",
    f"{PREFIX}\\..\\..\\admin",
    f"{PREFIX}/x\x00",
    f"{PREFIX}/x\r\nHost: evil",
    f"{PREFIX}//evil.example",
    f"{PREFIX}/%2e%2e/admin",  # literal % left after one decode = double encoding
    "api/v1/system/status",
]


@pytest.mark.parametrize("path", ENCODED_ESCAPES)
def test_encoded_escape_is_rejected_before_upstream(path):
    client, proxy, audit, _limiter = make_client(capacity=50)
    response = client.get(path, headers=AUTH)
    assert proxy.calls == [], proxy.calls
    assert response.status_code in {400, 404}, response.text
    assert audit.events == []


@pytest.mark.parametrize("path", ENCODED_ESCAPES[:4])
def test_escape_without_credentials_is_not_forwarded(path):
    client, proxy, _audit, _limiter = make_client(capacity=50)
    response = client.get(path)
    assert proxy.calls == []
    assert response.status_code in {400, 401, 404}


@pytest.mark.parametrize("path", RAW_ESCAPES)
def test_validate_request_path_rejects_raw_escapes(path):
    with pytest.raises(GatewayError) as caught:
        validate_request_path(path)
    assert caught.value.status_code == 400


@pytest.mark.parametrize(
    "path",
    [PREFIX, f"{PREFIX}/", f"{PREFIX}/sub", f"{PREFIX}/sub/item-1", f"{PREFIX}/a.b/v1.2"],
)
def test_legitimate_paths_still_forwarded_exactly(path):
    client, proxy, _audit, _limiter = make_client(capacity=50)
    response = client.get(path, headers=AUTH)
    assert response.status_code == 200
    assert proxy.calls[0][1] == UPSTREAM + path


def test_prefix_confusion_is_not_matched():
    client, proxy, _audit, _limiter = make_client(capacity=50)
    response = client.get(f"{PREFIX}-admin", headers=AUTH)
    assert response.status_code == 404
    assert proxy.calls == []


def _policy(prefix: str = PREFIX) -> RoutePolicy:
    return RoutePolicy(
        id="system.status",
        path_prefix=prefix,
        methods=frozenset({"GET"}),
        upstream="creator-runtime",
        audience="creator-runtime",
        permissions=frozenset({"system.read"}),
        rate_limit_policy="read-standard",
        timeout_ms=5000,
    )


@pytest.mark.parametrize(
    "path",
    [f"{PREFIX}/../../admin", f"{PREFIX}/../status-other", "/api/admin", "//evil.example/x"],
)
def test_target_url_blocks_escape_even_if_match_is_bypassed(path):
    """Defence in depth: the final URL is re-checked against the route prefix."""
    match = RouteMatch(_policy(), UPSTREAM)
    with pytest.raises(GatewayError) as caught:
        match.target_url(path)
    assert caught.value.status_code == 502


def test_target_url_supports_upstream_base_path():
    match = RouteMatch(_policy(), "http://127.0.0.1:8102/base")
    assert match.target_url(f"{PREFIX}/x") == "http://127.0.0.1:8102/base/api/v1/system/status/x"
    with pytest.raises(GatewayError):
        match.target_url(f"{PREFIX}/../../../other")
