"""Cryptographic verification for independent evolution attestations.

The application loads trusted Ed25519 public keys only. Private keys stay with
independent reviewers and are used by scripts/evolution_verifier.py off-host.
"""
from __future__ import annotations

import base64
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

KEY_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{2,127}$")
NONCE_RE = re.compile(r"^[0-9a-f]{32}$")
ATTESTATION_ISSUER = "ck-nexus-evolution-verifier"
MAX_ATTESTATION_TTL_SECONDS = 900
CLOCK_SKEW_SECONDS = 60
CLAIM_KEYS = {
    "iss", "sub", "aud", "stage", "candidate_sha", "diff_sha256",
    "result", "issued_at", "expires_at", "nonce",
    "review_record_id", "reviewer_name", "reviewer_github_id",
    "reviewer_organization", "review_outcome", "review_notes_sha256",
    "review_form_sha256",
}
REVIEW_RECORD_RE = re.compile(r"^CKNEXUS-REVIEW-[A-Za-z0-9._:-]{3,100}$")
GITHUB_LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")


class VerifierAttestationError(ValueError):
    """Raised when an independent-verifier attestation is not trustworthy."""


@dataclass(frozen=True, slots=True)
class VerifiedAttestation:
    verifier_id: str
    reviewer_name: str
    reviewer_github_id: str
    reviewer_organization: str
    review_record_id: str
    review_notes_sha256: str
    review_form_sha256: str
    nonce: str
    issued_at: int
    expires_at: int


def _canonical_json(value: dict[str, Any]) -> str:
    import json

    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _decode_b64url(value: Any) -> bytes:
    if not isinstance(value, str) or not value or len(value) > 256:
        raise VerifierAttestationError("verifier_signature_encoding_invalid")
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except (ValueError, TypeError):
        raise VerifierAttestationError("verifier_signature_encoding_invalid") from None
    if base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii") != value:
        raise VerifierAttestationError("verifier_signature_encoding_invalid")
    return raw


class IndependentVerifierRegistry:
    """Allow-list of reviewer identities, each mapped to a trusted public key."""

    def __init__(self, keys: Mapping[str, Ed25519PublicKey] | None = None) -> None:
        self._keys = dict(keys or {})
        for key_id, public_key in self._keys.items():
            if not KEY_ID_RE.fullmatch(key_id) or not isinstance(public_key, Ed25519PublicKey):
                raise ValueError("independent_verifier_registry_invalid")

    def verify(
        self,
        attestation: Any,
        *,
        run_id: str,
        candidate_sha: str,
        diff_sha256: str,
        creator_identity: Mapping[str, str],
        now: int | None = None,
    ) -> VerifiedAttestation:
        if not self._keys:
            raise VerifierAttestationError("independent_verifier_registry_unconfigured")
        if not isinstance(attestation, dict) or set(attestation) != {
            "key_id", "claims", "signature"
        }:
            raise VerifierAttestationError("verifier_attestation_shape_invalid")
        key_id = attestation.get("key_id")
        if not isinstance(key_id, str) or not KEY_ID_RE.fullmatch(key_id):
            raise VerifierAttestationError("verifier_identity_invalid")
        public_key = self._keys.get(key_id)
        if public_key is None:
            raise VerifierAttestationError("independent_verifier_not_trusted")
        claims = attestation.get("claims")
        if not isinstance(claims, dict) or set(claims) != CLAIM_KEYS:
            raise VerifierAttestationError("verifier_claims_invalid")
        reviewer_name = claims.get("reviewer_name")
        reviewer_github_id = claims.get("reviewer_github_id")
        reviewer_organization = claims.get("reviewer_organization")
        review_record_id = claims.get("review_record_id")
        review_notes_sha256 = claims.get("review_notes_sha256")
        review_form_sha256 = claims.get("review_form_sha256")
        if (
            claims.get("iss") != ATTESTATION_ISSUER
            or claims.get("sub") != key_id
            or claims.get("aud") != run_id
            or claims.get("stage") != "VERIFY"
            or claims.get("candidate_sha") != candidate_sha
            or claims.get("diff_sha256") != diff_sha256
            or claims.get("result") != "VERIFIED"
            or claims.get("review_outcome") != "APPROVED"
            or not isinstance(reviewer_name, str)
            or not reviewer_name.strip()
            or len(reviewer_name) > 160
            or not isinstance(reviewer_github_id, str)
            or not GITHUB_LOGIN_RE.fullmatch(reviewer_github_id)
            or reviewer_github_id.casefold() != key_id.casefold()
            or not isinstance(reviewer_organization, str)
            or len(reviewer_organization) > 160
            or not isinstance(review_record_id, str)
            or not REVIEW_RECORD_RE.fullmatch(review_record_id)
            or not isinstance(review_notes_sha256, str)
            or not re.fullmatch(r"[0-9a-f]{64}", review_notes_sha256)
            or not isinstance(review_form_sha256, str)
            or not re.fullmatch(r"[0-9a-f]{64}", review_form_sha256)
        ):
            raise VerifierAttestationError("verifier_claims_binding_mismatch")
        created_by = {
            creator_identity.get("agent_id", "").casefold(),
            creator_identity.get("service_id", "").casefold(),
        }
        if key_id.casefold() in created_by:
            raise VerifierAttestationError("independent_verifier_must_be_distinct")
        issued_at, expires_at = claims.get("issued_at"), claims.get("expires_at")
        current = int(time.time()) if now is None else int(now)
        if (
            not isinstance(issued_at, int)
            or isinstance(issued_at, bool)
            or not isinstance(expires_at, int)
            or isinstance(expires_at, bool)
            or issued_at > current + CLOCK_SKEW_SECONDS
            or issued_at < current - MAX_ATTESTATION_TTL_SECONDS
            or expires_at <= current
            or expires_at <= issued_at
            or expires_at - issued_at > MAX_ATTESTATION_TTL_SECONDS
        ):
            raise VerifierAttestationError("verifier_attestation_expired_or_time_invalid")
        nonce = claims.get("nonce")
        if not isinstance(nonce, str) or not NONCE_RE.fullmatch(nonce):
            raise VerifierAttestationError("verifier_attestation_nonce_invalid")
        signature = _decode_b64url(attestation.get("signature"))
        if len(signature) != 64:
            raise VerifierAttestationError("verifier_signature_length_invalid")
        try:
            public_key.verify(
                signature,
                _canonical_json(claims).encode("utf-8"),
            )
        except InvalidSignature:
            raise VerifierAttestationError("verifier_signature_invalid") from None
        return VerifiedAttestation(
            verifier_id=key_id,
            reviewer_name=reviewer_name.strip(),
            reviewer_github_id=reviewer_github_id,
            reviewer_organization=reviewer_organization,
            review_record_id=review_record_id,
            review_notes_sha256=review_notes_sha256,
            review_form_sha256=review_form_sha256,
            nonce=nonce,
            issued_at=issued_at,
            expires_at=expires_at,
        )
