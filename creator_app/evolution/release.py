"""Cryptographic owner authorization for exact CK-NEXUS release subjects."""
from __future__ import annotations

import base64
import hashlib
import json
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

KEY_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{2,127}$")
GITHUB_LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
NONCE_RE = re.compile(r"^[0-9a-f]{32}$")
RECORD_RE = re.compile(r"^CKNEXUS-RELEASE-[A-Za-z0-9._:-]{3,100}$")
RELEASE_ISSUER = "ck-nexus-evolution-release-authorizer"
MAX_TTL_SECONDS = 900
CLOCK_SKEW_SECONDS = 60
CLAIM_KEYS = {
    "iss", "sub", "aud", "stage", "release_subject_sha", "q10_q16_sha256",
    "result", "authorization_record_id", "owner_name", "owner_github_id",
    "issued_at", "expires_at", "nonce",
}


class ReleaseAuthorizationError(ValueError):
    """Raised when a release authorization is not trustworthy."""


@dataclass(frozen=True, slots=True)
class VerifiedReleaseAuthorization:
    owner_id: str
    owner_name: str
    owner_github_id: str
    authorization_record_id: str
    q10_q16_sha256: str
    nonce: str
    issued_at: int
    expires_at: int


def canonical_json(value: dict[str, Any]) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _decode_signature(value: Any) -> bytes:
    if not isinstance(value, str) or not value or len(value) > 256:
        raise ReleaseAuthorizationError("release_signature_encoding_invalid")
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except (ValueError, TypeError):
        raise ReleaseAuthorizationError("release_signature_encoding_invalid") from None
    if base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii") != value:
        raise ReleaseAuthorizationError("release_signature_encoding_invalid")
    return raw


class OwnerReleaseRegistry:
    """Allow-list of owner Ed25519 keys used only for release authorization."""

    def __init__(self, keys: Mapping[str, Ed25519PublicKey] | None = None) -> None:
        self._keys = dict(keys or {})
        for key_id, public_key in self._keys.items():
            if (
                not KEY_ID_RE.fullmatch(key_id)
                or not isinstance(public_key, Ed25519PublicKey)
            ):
                raise ValueError("owner_release_registry_invalid")

    def verify(
        self,
        attestation: Any,
        *,
        run_id: str,
        release_subject_sha: str,
        q10_q16: dict[str, str],
        now: int | None = None,
    ) -> VerifiedReleaseAuthorization:
        if not self._keys:
            raise ReleaseAuthorizationError("owner_release_registry_unconfigured")
        if not isinstance(attestation, dict) or set(attestation) != {
            "key_id", "claims", "signature"
        }:
            raise ReleaseAuthorizationError("release_attestation_shape_invalid")
        key_id = attestation.get("key_id")
        if not isinstance(key_id, str) or not KEY_ID_RE.fullmatch(key_id):
            raise ReleaseAuthorizationError("release_owner_identity_invalid")
        public_key = self._keys.get(key_id)
        if public_key is None:
            raise ReleaseAuthorizationError("release_owner_not_trusted")
        claims = attestation.get("claims")
        if not isinstance(claims, dict) or set(claims) != CLAIM_KEYS:
            raise ReleaseAuthorizationError("release_claims_invalid")
        owner_name = claims.get("owner_name")
        owner_github_id = claims.get("owner_github_id")
        record_id = claims.get("authorization_record_id")
        q10_digest = hashlib.sha256(canonical_json(q10_q16)).hexdigest()
        if (
            claims.get("iss") != RELEASE_ISSUER
            or claims.get("sub") != key_id
            or claims.get("aud") != run_id
            or claims.get("stage") != "RELEASE"
            or claims.get("release_subject_sha") != release_subject_sha
            or claims.get("q10_q16_sha256") != q10_digest
            or claims.get("result") != "AUTHORIZED"
            or not isinstance(owner_name, str)
            or not owner_name.strip()
            or len(owner_name) > 160
            or not isinstance(owner_github_id, str)
            or not GITHUB_LOGIN_RE.fullmatch(owner_github_id)
            or owner_github_id.casefold() != key_id.casefold()
            or not isinstance(record_id, str)
            or not RECORD_RE.fullmatch(record_id)
        ):
            raise ReleaseAuthorizationError("release_claims_binding_mismatch")
        issued_at, expires_at = claims.get("issued_at"), claims.get("expires_at")
        current = int(time.time()) if now is None else int(now)
        if (
            not isinstance(issued_at, int)
            or isinstance(issued_at, bool)
            or not isinstance(expires_at, int)
            or isinstance(expires_at, bool)
            or issued_at > current + CLOCK_SKEW_SECONDS
            or issued_at < current - MAX_TTL_SECONDS
            or expires_at <= current
            or expires_at <= issued_at
            or expires_at - issued_at > MAX_TTL_SECONDS
        ):
            raise ReleaseAuthorizationError("release_attestation_expired_or_time_invalid")
        nonce = claims.get("nonce")
        if not isinstance(nonce, str) or not NONCE_RE.fullmatch(nonce):
            raise ReleaseAuthorizationError("release_attestation_nonce_invalid")
        signature = _decode_signature(attestation.get("signature"))
        if len(signature) != 64:
            raise ReleaseAuthorizationError("release_signature_length_invalid")
        try:
            public_key.verify(signature, canonical_json(claims))
        except InvalidSignature:
            raise ReleaseAuthorizationError("release_signature_invalid") from None
        return VerifiedReleaseAuthorization(
            owner_id=key_id,
            owner_name=owner_name.strip(),
            owner_github_id=owner_github_id,
            authorization_record_id=record_id,
            q10_q16_sha256=q10_digest,
            nonce=nonce,
            issued_at=issued_at,
            expires_at=expires_at,
        )
