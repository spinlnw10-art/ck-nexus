from __future__ import annotations

import base64
import json
import subprocess
import sys
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from creator_app.evolution.release import OwnerReleaseRegistry

ROOT = Path(__file__).resolve().parents[1]
KEYGEN = ROOT / "scripts" / "evolution_verifier.py"
SIGNER = ROOT / "scripts" / "evolution_release_authorizer.py"
RUN_ID = "evo-" + "1" * 32
SUBJECT_SHA = "b" * 40


def _owner_key(tmp_path: Path):
    private_path = tmp_path / "owner.key"
    public_path = tmp_path / "owner.pub"
    result = subprocess.run(
        [
            sys.executable, str(KEYGEN), "keygen",
            "--key-id", "owner-test",
            "--private-key-out", str(private_path),
            "--public-key-out", str(public_path),
        ],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    public_value = json.loads(result.stdout)["public_key"]
    raw_public = base64.urlsafe_b64decode(
        public_value + "=" * (-len(public_value) % 4)
    )
    return Ed25519PublicKey.from_public_bytes(raw_public), private_path


def _prepare(tmp_path: Path):
    public_key, private_path = _owner_key(tmp_path)
    gates = {f"Q{i}": "PASS" for i in range(10, 17)}
    gates_path = tmp_path / "q10-q16.json"
    gates_path.write_text(json.dumps(gates), encoding="utf-8")
    base = [
        sys.executable, str(SIGNER), "sign",
        "--key-id", "owner-test",
        "--private-key-file", str(private_path),
        "--run-id", RUN_ID,
        "--release-subject-sha", SUBJECT_SHA,
        "--authorization-record-id", "CKNEXUS-RELEASE-TEST-001",
        "--owner-name", "Project Owner",
        "--owner-github-id", "owner-test",
        "--q10-q16-file", str(gates_path),
    ]
    return public_key, base, gates


def test_release_signer_binds_owner_and_all_release_gates(tmp_path):
    public_key, base, gates = _prepare(tmp_path)
    denied = subprocess.run(base, cwd=ROOT, capture_output=True, text=True)
    assert denied.returncode != 0
    assert "--confirm-release" in denied.stderr
    signed = subprocess.run(
        [*base, "--confirm-release"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    payload = json.loads(signed.stdout)
    assert payload["subject_sha"] == SUBJECT_SHA
    assert payload["release_subject_sha"] == SUBJECT_SHA
    assert payload["q10_q16"] == gates
    verified = OwnerReleaseRegistry({"owner-test": public_key}).verify(
        payload["owner_attestation"],
        run_id=RUN_ID,
        release_subject_sha=SUBJECT_SHA,
        q10_q16=gates,
    )
    assert verified.owner_id == "owner-test"
    assert verified.owner_name == "Project Owner"
    assert verified.authorization_record_id == "CKNEXUS-RELEASE-TEST-001"


def test_release_signer_rejects_incomplete_q10_q16(tmp_path):
    _, base, _ = _prepare(tmp_path)
    gates_path = Path(base[base.index("--q10-q16-file") + 1])
    gates_path.write_text(json.dumps({"Q10": "PASS"}), encoding="utf-8")
    result = subprocess.run(
        [*base, "--confirm-release"],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert result.returncode != 0
    assert "every Q10-Q16" in result.stderr


def test_release_signer_rejects_owner_login_not_bound_to_key_id(tmp_path):
    _, base, _ = _prepare(tmp_path)
    base[base.index("--owner-github-id") + 1] = "different-owner"
    result = subprocess.run(
        [*base, "--confirm-release"],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert result.returncode != 0
    assert "must match the allow-listed key id" in result.stderr
