"""Create Ed25519 attestations on the independent reviewer's machine.

The private key is never read by CK-NEXUS. Keep it outside the repository and
protect it with filesystem permissions appropriate to the reviewer account.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import time
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from creator_app.evolution.verifier import ATTESTATION_ISSUER, KEY_ID_RE


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _write_private(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(_b64(raw).encode("ascii") + b"\n")


def keygen(args: argparse.Namespace) -> int:
    if not KEY_ID_RE.fullmatch(args.key_id):
        raise SystemExit("invalid key id")
    private_key = Ed25519PrivateKey.generate()
    raw_private = private_key.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    )
    raw_public = private_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    private_path, public_path = Path(args.private_key_out), Path(args.public_key_out)
    _write_private(private_path, raw_private)
    public_path.parent.mkdir(parents=True, exist_ok=True)
    public_fd = os.open(public_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(public_fd, "w", encoding="ascii") as stream:
        stream.write(_b64(raw_public) + "\n")
    print(
        json.dumps(
            {
                "key_id": args.key_id,
                "public_key": _b64(raw_public),
                "private_key_file": str(private_path),
            },
            sort_keys=True,
        )
    )
    return 0


def sign(args: argparse.Namespace) -> int:
    if not KEY_ID_RE.fullmatch(args.key_id):
        raise SystemExit("invalid key id")
    if not re.fullmatch(r"evo-[0-9a-f]{32}", args.run_id):
        raise SystemExit("invalid run id")
    if not re.fullmatch(r"[0-9a-f]{40}", args.candidate_sha):
        raise SystemExit("invalid candidate SHA")
    if not args.confirm_reviewed:
        raise SystemExit("explicit --confirm-reviewed acknowledgement is required")
    diff_path = Path(args.diff_file)
    if not diff_path.is_file() or diff_path.stat().st_size > 25 * 1024 * 1024:
        raise SystemExit("reviewed diff file is missing or exceeds 25 MiB")
    diff_sha256 = hashlib.sha256(diff_path.read_bytes()).hexdigest()
    if not 60 <= args.ttl_seconds <= 900:
        raise SystemExit("TTL must be between 60 and 900 seconds")
    private_path = Path(args.private_key_file)
    if private_path.stat().st_mode & 0o077:
        raise SystemExit("private key file permissions must be 0600")
    encoded = private_path.read_text(encoding="ascii").strip()
    raw = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
    if len(raw) != 32 or _b64(raw) != encoded:
        raise SystemExit("invalid Ed25519 private key file")
    private_key = Ed25519PrivateKey.from_private_bytes(raw)
    now = int(time.time())
    claims = {
        "iss": ATTESTATION_ISSUER,
        "sub": args.key_id,
        "aud": args.run_id,
        "stage": "VERIFY",
        "candidate_sha": args.candidate_sha,
        "diff_sha256": diff_sha256,
        "result": "VERIFIED",
        "issued_at": now,
        "expires_at": now + args.ttl_seconds,
        "nonce": secrets.token_hex(16),
    }
    attestation = {
        "key_id": args.key_id,
        "claims": claims,
        "signature": _b64(private_key.sign(_canonical(claims))),
    }
    result = {
        "subject_sha": args.candidate_sha,
        "result": "VERIFIED",
        "diff_sha256": diff_sha256,
        "attestation": attestation,
    }
    print(json.dumps(result, sort_keys=True))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    generate = commands.add_parser("keygen")
    generate.add_argument("--key-id", required=True)
    generate.add_argument("--private-key-out", required=True)
    generate.add_argument("--public-key-out", required=True)
    generate.set_defaults(func=keygen)
    signer = commands.add_parser("sign")
    signer.add_argument("--key-id", required=True)
    signer.add_argument("--private-key-file", required=True)
    signer.add_argument("--run-id", required=True)
    signer.add_argument("--candidate-sha", required=True)
    signer.add_argument(
        "--diff-file",
        required=True,
        help="exact PR diff file reviewed by the reviewer",
    )
    signer.add_argument("--ttl-seconds", type=int, default=300)
    signer.add_argument(
        "--confirm-reviewed",
        action="store_true",
        help="confirm the exact diff file was independently reviewed",
    )
    signer.set_defaults(func=sign)
    args = parser.parse_args()
    try:
        return args.func(args)
    except (OSError, ValueError, TypeError):
        parser.exit(2, "evolution_verifier: key or attestation operation failed\\n")


if __name__ == "__main__":
    raise SystemExit(main())
