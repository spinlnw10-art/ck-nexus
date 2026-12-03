"""Create an Ed25519 owner authorization for one exact CK-NEXUS release subject."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import subprocess
import tempfile
import time
from pathlib import Path

ISSUER = "ck-nexus-evolution-release-authorizer"
KEY_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{2,127}$")
GITHUB_LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
RECORD_RE = re.compile(r"^CKNEXUS-RELEASE-[A-Za-z0-9._:-]{3,100}$")


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _openssl(*args: str) -> bytes:
    result = subprocess.run(["openssl", *args], capture_output=True, check=False)
    if result.returncode != 0:
        raise RuntimeError("OpenSSL operation failed")
    return result.stdout


def sign(args: argparse.Namespace) -> int:
    if not args.confirm_release:
        raise SystemExit("explicit --confirm-release acknowledgement is required")
    if not KEY_ID_RE.fullmatch(args.key_id):
        raise SystemExit("invalid owner key id")
    if not GITHUB_LOGIN_RE.fullmatch(args.owner_github_id):
        raise SystemExit("invalid owner GitHub login")
    if args.owner_github_id.casefold() != args.key_id.casefold():
        raise SystemExit("owner GitHub login must match the allow-listed key id")
    if not args.owner_name.strip() or len(args.owner_name.strip()) > 160:
        raise SystemExit("owner name is required and must be at most 160 characters")
    if not RECORD_RE.fullmatch(args.authorization_record_id):
        raise SystemExit("invalid release authorization record id")
    if not re.fullmatch(r"evo-[0-9a-f]{32}", args.run_id):
        raise SystemExit("invalid run id")
    if not re.fullmatch(r"[0-9a-f]{40}", args.release_subject_sha):
        raise SystemExit("invalid release subject SHA")
    if not 60 <= args.ttl_seconds <= 900:
        raise SystemExit("TTL must be between 60 and 900 seconds")
    gates_path = Path(args.q10_q16_file)
    if not gates_path.is_file() or gates_path.stat().st_size > 65536:
        raise SystemExit("Q10-Q16 evidence file is missing or exceeds 64 KiB")
    try:
        gates = json.loads(gates_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise SystemExit("Q10-Q16 evidence must be valid JSON") from None
    expected = {f"Q{i}": "PASS" for i in range(10, 17)}
    if not isinstance(gates, dict) or gates != expected:
        raise SystemExit("every Q10-Q16 release gate must be exactly PASS")
    private_path = Path(args.private_key_file)
    if private_path.stat().st_mode & 0o077:
        raise SystemExit("private key file permissions must be 0600")
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "sub": args.key_id,
        "aud": args.run_id,
        "stage": "RELEASE",
        "release_subject_sha": args.release_subject_sha,
        "q10_q16_sha256": hashlib.sha256(_canonical(gates)).hexdigest(),
        "result": "AUTHORIZED",
        "authorization_record_id": args.authorization_record_id,
        "owner_name": args.owner_name.strip(),
        "owner_github_id": args.owner_github_id,
        "issued_at": now,
        "expires_at": now + args.ttl_seconds,
        "nonce": secrets.token_hex(16),
    }
    with tempfile.NamedTemporaryFile() as signed_input:
        signed_input.write(_canonical(claims))
        signed_input.flush()
        signature = _openssl(
            "pkeyutl", "-sign", "-rawin", "-inkey", str(private_path),
            "-in", signed_input.name,
        )
    evidence = {
        "subject_sha": args.release_subject_sha,
        "result": "PASS",
        "release_subject_sha": args.release_subject_sha,
        "q10_q16": gates,
        "owner_attestation": {
            "key_id": args.key_id,
            "claims": claims,
            "signature": _b64(signature),
        },
    }
    print(json.dumps(evidence, sort_keys=True))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    signer = parser.add_subparsers(dest="command", required=True).add_parser("sign")
    signer.add_argument("--key-id", required=True)
    signer.add_argument("--private-key-file", required=True)
    signer.add_argument("--run-id", required=True)
    signer.add_argument("--release-subject-sha", required=True)
    signer.add_argument("--authorization-record-id", required=True)
    signer.add_argument("--owner-name", required=True)
    signer.add_argument("--owner-github-id", required=True)
    signer.add_argument("--q10-q16-file", required=True)
    signer.add_argument("--ttl-seconds", type=int, default=300)
    signer.add_argument("--confirm-release", action="store_true")
    signer.set_defaults(func=sign)
    args = parser.parse_args()
    try:
        return args.func(args)
    except (OSError, ValueError, TypeError, RuntimeError, subprocess.SubprocessError):
        parser.exit(2, "evolution_release_authorizer: signing operation failed\n")


if __name__ == "__main__":
    raise SystemExit(main())
