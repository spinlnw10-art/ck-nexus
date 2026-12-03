from __future__ import annotations

import base64
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from creator_app.evolution.verifier import IndependentVerifierRegistry

ROOT = Path(__file__).resolve().parents[1]
SIGNER = ROOT / "scripts" / "evolution_verifier.py"


def _keygen(tmp_path: Path) -> tuple[str, Path, Path]:
    private_path = tmp_path / "reviewer.key"
    public_path = tmp_path / "reviewer.pub"
    result = subprocess.run(
        [
            sys.executable,
            str(SIGNER),
            "keygen",
            "--key-id",
            "reviewer-test",
            "--private-key-out",
            str(private_path),
            "--public-key-out",
            str(public_path),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    payload = json.loads(result.stdout)
    assert payload["key_id"] == "reviewer-test"
    assert payload.get("private_key") is None
    assert payload["private_key_file"] == str(private_path)
    assert private_path.stat().st_mode & 0o777 == 0o600
    assert public_path.stat().st_mode & 0o777 == 0o644
    return payload["public_key"], private_path, public_path


def test_keygen_creates_protected_private_key_and_refuses_overwrite(tmp_path):
    _, private_path, public_path = _keygen(tmp_path)
    assert len(base64.urlsafe_b64decode(public_path.read_text().strip() + "==")) == 32
    result = subprocess.run(
        [
            sys.executable,
            str(SIGNER),
            "keygen",
            "--key-id",
            "reviewer-test",
            "--private-key-out",
            str(private_path),
            "--public-key-out",
            str(public_path),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "Traceback" not in result.stderr


def test_signer_hashes_exact_reviewed_diff_and_emits_verifiable_evidence(tmp_path):
    public_key, private_path, _ = _keygen(tmp_path)
    diff_path = tmp_path / "reviewed.diff"
    diff_bytes = b"diff --git a/example.py b/example.py\n+safe change\n"
    diff_path.write_bytes(diff_bytes)
    notes_path = tmp_path / "review-notes.txt"
    notes_path.write_text("Reviewed exact diff; no blocking findings.", encoding="utf-8")
    form_path = tmp_path / "completed-review.md"
    form_path.write_text("Completed APPROVED review form.", encoding="utf-8")
    base = [
        sys.executable,
        str(SIGNER),
        "sign",
        "--key-id",
        "reviewer-test",
        "--private-key-file",
        str(private_path),
        "--run-id",
        "evo-" + "1" * 32,
        "--candidate-sha",
        "b" * 40,
        "--review-record-id",
        "CKNEXUS-REVIEW-TEST-001",
        "--reviewer-name",
        "Independent Reviewer",
        "--reviewer-github-id",
        "reviewer-test",
        "--reviewer-organization",
        "Independent Review Group",
        "--review-outcome",
        "APPROVED",
        "--review-notes-file",
        str(notes_path),
        "--review-form-file",
        str(form_path),
        "--diff-file",
        str(diff_path),
    ]
    denied = subprocess.run(base, cwd=ROOT, capture_output=True, text=True)
    assert denied.returncode != 0
    assert "--confirm-reviewed" in denied.stderr
    signed = subprocess.run(
        [*base, "--confirm-reviewed"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    evidence = json.loads(signed.stdout)
    assert evidence["subject_sha"] == "b" * 40
    assert evidence["result"] == "VERIFIED"
    assert evidence["diff_sha256"] == hashlib.sha256(diff_bytes).hexdigest()
    assert evidence["attestation"]["claims"]["diff_sha256"] == evidence["diff_sha256"]
    assert evidence["attestation"]["claims"]["reviewer_name"] == "Independent Reviewer"
    assert evidence["attestation"]["claims"]["reviewer_github_id"] == "reviewer-test"
    assert evidence["attestation"]["claims"]["reviewer_organization"] == "Independent Review Group"
    assert evidence["attestation"]["claims"]["review_outcome"] == "APPROVED"
    assert evidence["attestation"]["claims"]["review_record_id"] == "CKNEXUS-REVIEW-TEST-001"
    expected_notes_digest = hashlib.sha256(notes_path.read_bytes()).hexdigest()
    assert evidence["attestation"]["claims"]["review_notes_sha256"] == expected_notes_digest
    expected_form_digest = hashlib.sha256(form_path.read_bytes()).hexdigest()
    assert evidence["attestation"]["claims"]["review_form_sha256"] == expected_form_digest
    raw_public = base64.urlsafe_b64decode(public_key + "=" * (-len(public_key) % 4))
    verified = IndependentVerifierRegistry(
        {"reviewer-test": Ed25519PublicKey.from_public_bytes(raw_public)}
    ).verify(
        evidence["attestation"],
        run_id="evo-" + "1" * 32,
        candidate_sha="b" * 40,
        diff_sha256=evidence["diff_sha256"],
        creator_identity={"agent_id": "owner", "service_id": "owner-service"},
    )
    assert verified.verifier_id == "reviewer-test"


def test_signer_rejects_private_key_with_group_or_world_permissions(tmp_path):
    _, private_path, _ = _keygen(tmp_path)
    private_path.chmod(0o644)
    diff_path = tmp_path / "reviewed.diff"
    diff_path.write_text("reviewed", encoding="utf-8")
    notes_path = tmp_path / "review-notes.txt"
    notes_path.write_text("reviewed", encoding="utf-8")
    form_path = tmp_path / "completed-review.md"
    form_path.write_text("Completed review form.", encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            str(SIGNER),
            "sign",
            "--key-id",
            "reviewer-test",
            "--private-key-file",
            str(private_path),
            "--run-id",
            "evo-" + "1" * 32,
            "--candidate-sha",
            "b" * 40,
            "--review-record-id",
            "CKNEXUS-REVIEW-TEST-001",
            "--reviewer-name",
            "Independent Reviewer",
            "--reviewer-github-id",
            "reviewer-test",
            "--reviewer-organization",
            "Independent Review Group",
            "--review-outcome",
            "APPROVED",
            "--review-notes-file",
            str(notes_path),
            "--review-form-file",
            str(form_path),
            "--diff-file",
            str(diff_path),
            "--confirm-reviewed",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "permissions must be 0600" in result.stderr



def test_signer_rejects_nonapproved_outcome_and_unbound_github_login(tmp_path):
    _, private_path, _ = _keygen(tmp_path)
    diff_path = tmp_path / "reviewed.diff"
    diff_path.write_text("reviewed exact candidate diff", encoding="utf-8")
    notes_path = tmp_path / "review-notes.txt"
    notes_path.write_text("review findings", encoding="utf-8")
    form_path = tmp_path / "completed-review.md"
    form_path.write_text("Completed review form.", encoding="utf-8")
    common = [
        sys.executable,
        str(SIGNER),
        "sign",
        "--key-id",
        "reviewer-test",
        "--private-key-file",
        str(private_path),
        "--run-id",
        "evo-" + "1" * 32,
        "--candidate-sha",
        "b" * 40,
        "--review-record-id",
        "CKNEXUS-REVIEW-TEST-002",
        "--reviewer-name",
        "Independent Reviewer",
        "--review-notes-file",
        str(notes_path),
        "--review-form-file",
        str(form_path),
        "--diff-file",
        str(diff_path),
        "--confirm-reviewed",
    ]
    nonapproved = subprocess.run(
        [*common, "--reviewer-github-id", "reviewer-test",
         "--review-outcome", "APPROVED WITH CONDITIONS"],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert nonapproved.returncode != 0
    assert "only an APPROVED" in nonapproved.stderr
    mismatched_identity = subprocess.run(
        [*common, "--reviewer-github-id", "different-login",
         "--review-outcome", "APPROVED"],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert mismatched_identity.returncode != 0
    assert "must match the allow-listed key id" in mismatched_identity.stderr
