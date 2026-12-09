"""Cross-tenant negative tests: clients must not be able to forge identity headers.

Trusted identity headers sent upstream must come only from the authenticated principal.
"""

from __future__ import annotations

import pytest

from gateway.app import client_forwardable_headers
from tests.test_r9_gateway_canonical import make_client

AUTH = ("Authorization", "Bearer ok")
FORGED = {
    "X-CK-Tenant-ID": "victim-tenant",
    "X-CK-Actor-ID": "victim-admin",
    "X-CK-Permissions": "admin.all,system.read",
}


def _forwarded_values(headers: dict[str, str], name: str) -> list[str]:
    canonical = name.lower().replace("_", "-")
    return [v for k, v in headers.items() if k.lower().replace("_", "-") == canonical]


def _assert_trusted_identity_only(forwarded: dict[str, str]) -> None:
    assert _forwarded_values(forwarded, "X-CK-Tenant-ID") == ["tenant-1"]
    assert _forwarded_values(forwarded, "X-CK-Actor-ID") == ["user-1"]
    assert _forwarded_values(forwarded, "X-CK-Permissions") == ["system.read"]
    assert "victim" not in repr(forwarded)
    assert "admin.all" not in repr(forwarded)


@pytest.mark.parametrize(
    "spell",
    [
        str.lower,
        str.upper,
        lambda s: s,
        lambda s: s.replace("-", "_"),
        lambda s: s.lower().replace("-", "_"),
        lambda s: s.upper().replace("-", "_"),
    ],
)
def test_client_supplied_identity_headers_are_not_forwarded(spell):
    client, proxy, _audit, _limiter = make_client()
    headers = [AUTH] + [(spell(k), v) for k, v in FORGED.items()]
    response = client.get("/api/v1/system/status", headers=headers)
    assert response.status_code == 200
    _assert_trusted_identity_only(proxy.calls[0][4])


def test_duplicate_and_comma_separated_identity_headers_are_dropped():
    client, proxy, _audit, _limiter = make_client()
    headers = [
        AUTH,
        ("X-CK-Tenant-ID", "victim-tenant"),
        ("x-ck-tenant-id", "victim-2"),
        ("X-CK-Tenant-ID", "tenant-1, victim-tenant"),
        ("X-Ck-Permissions", "admin.all"),
    ]
    response = client.get("/api/v1/system/status", headers=headers)
    assert response.status_code == 200
    _assert_trusted_identity_only(proxy.calls[0][4])


def test_forged_correlation_header_is_not_duplicated():
    client, proxy, _audit, _limiter = make_client()
    response = client.get(
        "/api/v1/system/status",
        headers=[AUTH, ("x-ck-correlation-id", "forged"), ("x_ck_correlation_id", "forged2")],
    )
    assert response.status_code == 200
    assert len(_forwarded_values(proxy.calls[0][4], "X-CK-Correlation-ID")) == 1


def test_unauthenticated_forged_identity_is_rejected_and_not_forwarded():
    client, proxy, _audit, _limiter = make_client()
    response = client.get("/api/v1/system/status", headers=list(FORGED.items()))
    assert response.status_code == 401
    assert proxy.calls == []


def test_forged_permissions_do_not_grant_access():
    client, proxy, _audit, _limiter = make_client(permissions=())
    response = client.get(
        "/api/v1/system/status", headers=[AUTH, ("X-CK-Permissions", "system.read")]
    )
    assert response.status_code == 403
    assert proxy.calls == []


@pytest.mark.parametrize(
    "name",
    [
        "Connection",
        "Keep-Alive",
        "TE",
        "Trailer",
        "Transfer-Encoding",
        "Upgrade",
        "Proxy-Connection",
        "Forwarded",
        "X-Forwarded-For",
        "X-Forwarded-Host",
        "X-Forwarded-Proto",
        "X_Forwarded_For",
        "X-Real-IP",
        "X-Original-URL",
        "X-Rewrite-URL",
        "Cookie",
        "Proxy-Authorization",
        "Authorization",
    ],
)
def test_hop_by_hop_forwarding_and_credentials_are_stripped(name):
    forwarded = client_forwardable_headers([(name, "1.2.3.4"), ("Accept", "application/json")])
    assert forwarded == {"Accept": "application/json"}


def test_headers_named_in_connection_are_stripped():
    forwarded = client_forwardable_headers(
        [
            ("Connection", "keep-alive, X-Internal-Debug"),
            ("X-Internal-Debug", "1"),
            ("Accept", "*/*"),
        ]
    )
    assert forwarded == {"Accept": "*/*"}


def test_benign_headers_are_preserved():
    benign = [
        ("Accept", "application/json"),
        ("Content-Type", "application/json"),
        ("Idempotency-Key", "abc-123"),
        ("X-Request-ID", "req-1"),
        ("User-Agent", "ck-test"),
    ]
    assert client_forwardable_headers(benign) == dict(benign)
