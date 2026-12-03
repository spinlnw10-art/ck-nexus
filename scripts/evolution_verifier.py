"""Create Ed25519 attestations on an independent reviewer device.

This utility uses the OpenSSL command-line tool and Python's standard library,
so the reviewer does not need the CK-NEXUS runtime or its Python dependencies.
The private key is never read by the CK-NEXUS host.
"""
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

ATTESTATION_ISSUER = "ck-nexus-evolution-verifier"
KEY_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{2,127}$")
GITHUB_LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
REVIEW_RECORD_RE = re.compile(r"^CKNEXUS-REVIEW-[A-Za-z0-9._:-]{3,100}$")
ED25519_SPKI_PREFIX = bytes.fromhex("302a300506032b6570032100")


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _openssl(*args: str) -> bytes:
    result = subprocess.run(
        ["openssl", *args],
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError("OpenSSL operation failed")
    return result.stdout


def keygen(args: argparse.Namespace) -> int:
    if not KEY_ID_RE.fullmatch(args.key_id):
        raise SystemExit("invalid key id")
    private_path, public_path = Path(args.private_key_out), Path(args.public_key_out)
    private_path.parent.mkdir(parents=True, exist_ok=True)
    private_fd = os.open(private_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(private_fd)
    try:
        _openssl("genpkey", "-algorithm", "ED25519", "-out", str(private_path))
        private_path.chmod(0o600)
        public_der = _openssl(
            "pkey", "-in", str(private_path), "-pubout", "-outform", "DER"
        )
        if (
            len(public_der) != len(ED25519_SPKI_PREFIX) + 32
            or not public_der.startswith(ED25519_SPKI_PREFIX)
        ):
            raise RuntimeError("OpenSSL returned an unexpected Ed25519 public key")
        raw_public = public_der[len(ED25519_SPKI_PREFIX) :]
        public_path.parent.mkdir(parents=True, exist_ok=True)
        public_fd = os.open(public_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        with os.fdopen(public_fd, "w", encoding="ascii") as stream:
            stream.write(_b64(raw_public) + "\n")
    except Exception:
        private_path.unlink(missing_ok=True)
        raise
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
    if not args.confirm_reviewed:
        raise SystemExit("explicit --confirm-reviewed acknowledgement is required")
    if not KEY_ID_RE.fullmatch(args.key_id):
        raise SystemExit("invalid key id")
    if not GITHUB_LOGIN_RE.fullmatch(args.reviewer_github_id):
        raise SystemExit("invalid reviewer GitHub login")
    if args.reviewer_github_id.casefold() != args.key_id.casefold():
        raise SystemExit("reviewer GitHub login must match the allow-listed key id")
    if not args.reviewer_name.strip() or len(args.reviewer_name.strip()) > 160:
        raise SystemExit("reviewer name is required and must be at most 160 characters")
    if len(args.reviewer_organization) > 160:
        raise SystemExit("reviewer organization must be at most 160 characters")
    if not REVIEW_RECORD_RE.fullmatch(args.review_record_id):
        raise SystemExit("invalid review record id")
    if args.review_outcome != "APPROVED":
        raise SystemExit("only an APPROVED independent review can produce VERIFIED evidence")
    if not re.fullmatch(r"evo-[0-9a-f]{32}", args.run_id):
        raise SystemExit("invalid run id")
    if not re.fullmatch(r"[0-9a-f]{40}", args.candidate_sha):
        raise SystemExit("invalid candidate SHA")
    if not 60 <= args.ttl_seconds <= 900:
        raise SystemExit("TTL must be between 60 and 900 seconds")
    diff_path = Path(args.diff_file)
    if not diff_path.is_file() or diff_path.stat().st_size > 25 * 1024 * 1024:
        raise SystemExit("reviewed diff file is missing or exceeds 25 MiB")
    diff_sha256 = hashlib.sha256(diff_path.read_bytes()).hexdigest()
    notes_path = Path(args.review_notes_file)
    if not notes_path.is_file() or notes_path.stat().st_size > 65536:
        raise SystemExit("review notes file is missing or exceeds 64 KiB")
    review_notes_sha256 = hashlib.sha256(notes_path.read_bytes()).hexdigest()
    form_path = Path(args.review_form_file)
    if not form_path.is_file() or form_path.stat().st_size > 1024 * 1024:
        raise SystemExit("completed review form is missing or exceeds 1 MiB")
    review_form_sha256 = hashlib.sha256(form_path.read_bytes()).hexdigest()
    private_path = Path(args.private_key_file)
    if private_path.stat().st_mode & 0o077:
        raise SystemExit("private key file permissions must be 0600")
    now = int(time.time())
    claims = {
        "iss": ATTESTATION_ISSUER,
        "sub": args.key_id,
        "aud": args.run_id,
        "stage": "VERIFY",
        "candidate_sha": args.candidate_sha,
        "diff_sha256": diff_sha256,
        "result": "VERIFIED",
        "review_record_id": args.review_record_id,
        "reviewer_name": args.reviewer_name.strip(),
        "reviewer_github_id": args.reviewer_github_id,
        "reviewer_organization": args.reviewer_organization,
        "review_outcome": args.review_outcome,
        "review_notes_sha256": review_notes_sha256,
        "review_form_sha256": review_form_sha256,
        "issued_at": now,
        "expires_at": now + args.ttl_seconds,
        "nonce": secrets.token_hex(16),
    }
    with tempfile.NamedTemporaryFile() as signed_input:
        signed_input.write(_canonical(claims))
        signed_input.flush()
        signature = _openssl(
            "pkeyutl",
            "-sign",
            "-rawin",
            "-inkey",
            str(private_path),
            "-in",
            signed_input.name,
        )
    evidence = {
        "subject_sha": args.candidate_sha,
        "result": "VERIFIED",
        "diff_sha256": diff_sha256,
        "attestation": {
            "key_id": args.key_id,
            "claims": claims,
            "signature": _b64(signature),
        },
    }
    print(json.dumps(evidence, sort_keys=True))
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
    signer.add_argument("--review-record-id", required=True)
    signer.add_argument("--reviewer-name", required=True)
    signer.add_argument("--reviewer-github-id", required=True)
    signer.add_argument("--reviewer-organization", default="")
    signer.add_argument(
        "--review-outcome",
        required=True,
        choices=("APPROVED", "APPROVED WITH CONDITIONS", "REQUEST CHANGES", "REJECTED"),
    )
    signer.add_argument(
        "--review-notes-file",
        required=True,
        help="review findings/notes file whose digest is included in the signed claims",
    )
    signer.add_argument(
        "--review-form-file",
        required=True,
        help="completed sign-off form whose digest is included in the signed claims",
    )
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
    except (OSError, ValueError, TypeError, RuntimeError, subprocess.SubprocessError):
        parser.exit(2, "evolution_verifier: key or attestation operation failed\n")


if __name__ == "__main__":
    raise SystemExit(main())
