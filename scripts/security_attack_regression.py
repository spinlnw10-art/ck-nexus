from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from creator_app.connector_fabric.security import (
    EndpointPolicy,
    EndpointSecurityError,
    validate_endpoint,
)
from creator_app.connector_fabric.transport import _validate_connected_peer
from creator_app.credential_broker import (
    CredentialAccessDenied,
    CredentialBroker,
    CredentialId,
)
from creator_app.gmail_governance.attachments import evaluate_attachment
from creator_app.gmail_oauth import GmailOAuthError, OAuthStateStore
from services.email_gateway.attachments import scan_attachment

BASE_URL = os.getenv("CKNEXUS_SECURITY_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
ACCESS_TOKEN = os.getenv("CKNEXUS_SECURITY_ACCESS_TOKEN", "test-access-value")
EVIDENCE_PATH = Path("security-attack-regression.json")
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def check(name: str, condition: bool, details: str = "") -> dict[str, object]:
    return {"name": name, "passed": bool(condition), "details": details}


def _validate_test_target() -> None:
    parsed = urlsplit(BASE_URL)
    if parsed.scheme != "http" or parsed.hostname not in _LOOPBACK_HOSTS:
        raise RuntimeError("Security regression target must be an HTTP loopback endpoint.")
    if parsed.username is not None or parsed.password is not None:
        raise RuntimeError("Security regression target must not contain URL credentials.")


def request(
    path: str,
    *,
    method: str = "GET",
    body: bytes | None = None,
    auth: bool = False,
) -> tuple[int, dict[str, str], bytes]:
    headers: dict[str, str] = {}
    if auth:
        headers["Authorization"] = f"Bearer {ACCESS_TOKEN}"
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = Request(f"{BASE_URL}{path}", data=body, headers=headers, method=method)
    try:
        # The target is constrained by _validate_test_target() to this CI job's loopback.
        with urlopen(req, timeout=5) as response:  # nosec B310
            return response.status, dict(response.headers.items()), response.read()
    except HTTPError as exc:
        return exc.code, dict(exc.headers.items()), exc.read()


def wait_ready() -> None:
    deadline = time.time() + 30
    while time.time() < deadline:
        try:
            status, _, _ = request("/api/integrations/gmail/status")
            if status in {200, 401, 503}:
                return
        except OSError:
            pass
        time.sleep(0.5)
    raise RuntimeError("CK-NEXUS local runtime did not become ready")


def _archive_bytes(
    entries: list[tuple[str, bytes]], *, compression: int = zipfile.ZIP_DEFLATED
) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=compression) as archive:
        for name, payload in entries:
            archive.writestr(name, payload)
    return buffer.getvalue()


def _archive_with_raw_filename(raw_name: bytes) -> bytes:
    data = bytearray(_archive_bytes([("x" * len(raw_name), b"payload")]))
    local_header = data.index(b"PK\x03\x04")
    local_name_length = int.from_bytes(data[local_header + 26 : local_header + 28], "little")
    data[local_header + 30 : local_header + 30 + local_name_length] = raw_name
    central_header = data.index(b"PK\x01\x02")
    central_name_length = int.from_bytes(
        data[central_header + 28 : central_header + 30], "little"
    )
    data[central_header + 46 : central_header + 46 + central_name_length] = raw_name
    return bytes(data)


def _scan_archive_bytes(
    filename: str, payload: bytes, **policy: int | float
):
    with tempfile.TemporaryDirectory(prefix="cknexus-q10-archive-") as directory:
        path = Path(directory) / filename
        path.write_bytes(payload)
        return scan_attachment(path, **policy)


def main() -> int:
    _validate_test_target()
    wait_ready()
    results: list[dict[str, object]] = []

    status, _, _ = request("/api/integrations/gmail/status")
    results.append(
        check(
            "protected_route_rejects_unauthenticated",
            status == 401,
            f"status={status}",
        )
    )

    status, headers, body = request("/api/integrations/gmail/status", auth=True)
    decoded = body.decode("utf-8", errors="replace")
    results.append(check("protected_route_accepts_valid_bearer", status == 200, f"status={status}"))
    lowered = decoded.lower()
    results.append(
        check(
            "gmail_status_does_not_expose_secret_fields",
            all(term not in lowered for term in ("access_token", "refresh_token", "client_secret")),
        )
    )
    normalized_headers = {key.lower(): value for key, value in headers.items()}
    results.append(
        check(
            "header_nosniff",
            normalized_headers.get("x-content-type-options") == "nosniff",
        )
    )
    results.append(
        check(
            "header_frame_deny",
            normalized_headers.get("x-frame-options") == "DENY",
        )
    )
    results.append(
        check(
            "header_referrer_policy",
            normalized_headers.get("referrer-policy") == "no-referrer",
        )
    )
    results.append(
        check(
            "header_csp_present",
            bool(normalized_headers.get("content-security-policy")),
        )
    )

    oversized = b'{"x":"' + (b"A" * 70_000) + b'"}'
    status, _, _ = request("/api/run", method="POST", body=oversized, auth=True)
    results.append(check("oversized_request_blocked", status == 413, f"status={status}"))

    blocked_addresses = ("127.0.0.1", "169.254.169.254", "10.0.0.8", "::1")
    for address in blocked_addresses:
        try:
            validate_endpoint(
                "https://connector.example/mcp",
                resolver=lambda _host, address=address: (address,),
            )
        except EndpointSecurityError:
            passed = True
        else:
            passed = False
        results.append(check(f"ssrf_rejects_{address.replace(':', '_')}", passed))

    try:
        validate_endpoint(
            "http://127.0.0.1:9000/mcp",
            policy=EndpointPolicy(allow_private_network=True),
            resolver=lambda _host: ("127.0.0.1",),
        )
    except EndpointSecurityError:
        private_allowed = False
    else:
        private_allowed = True
    results.append(check("private_network_requires_explicit_policy", private_allowed))

    state_store = OAuthStateStore(ttl_seconds=60)
    state = state_store.issue()
    state_store.consume(state)
    try:
        state_store.consume(state)
    except GmailOAuthError:
        replay_blocked = True
    else:
        replay_blocked = False
    results.append(check("oauth_state_replay_blocked", replay_blocked))

    broker = CredentialBroker()
    test_credential = "test-credential-value"
    broker.put_ephemeral(
        CredentialId.GMAIL_ACCESS_TOKEN,
        test_credential,
        source="test",
    )
    lease = broker.acquire(CredentialId.GMAIL_ACCESS_TOKEN, consumer="gmail.api")
    results.append(check("secret_lease_repr_redacted", test_credential not in repr(lease)))
    try:
        lease.reveal(consumer="gmail.oauth")
    except CredentialAccessDenied:
        wrong_consumer_blocked = True
    else:
        wrong_consumer_blocked = False
    results.append(check("secret_lease_consumer_binding", wrong_consumer_blocked))

    try:
        _validate_connected_peer(
            "1.1.1.1",
            allowed_addresses=("8.8.8.8",),
            policy=EndpointPolicy(),
        )
    except EndpointSecurityError:
        peer_mismatch_blocked = True
    else:
        peer_mismatch_blocked = False
    results.append(check("ssrf_connected_peer_mismatch_blocked", peer_mismatch_blocked))

    with tempfile.TemporaryDirectory(prefix="cknexus-attachment-regression-") as directory:
        root = Path(directory)
        executable_path = root / "invoice.exe"
        executable_path.write_bytes(b"MZ" + (b"x" * 128))
        executable = scan_attachment(executable_path)

        safe_pdf_path = root / "invoice.pdf"
        safe_pdf_path.write_bytes(b"%PDF-1.7\\nCK-NEXUS test fixture")
        safe_pdf = scan_attachment(safe_pdf_path, declared_mime="application/pdf")
        mime_mismatch = scan_attachment(safe_pdf_path, declared_mime="text/plain")

        office_bomb_path = root / "office-bomb.docx"
        with zipfile.ZipFile(office_bomb_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("[Content_Types].xml", "<Types/>")
            archive.writestr("word/document.xml", "A" * 2_000_000)
        office_bomb = scan_attachment(
            office_bomb_path,
            declared_mime=(
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            ),
        )

        office_traversal_path = root / "office-traversal.xlsx"
        with zipfile.ZipFile(office_traversal_path, "w", compression=zipfile.ZIP_STORED) as archive:
            archive.writestr("[Content_Types].xml", "<Types/>")
            archive.writestr("xl/workbook.xml", "<workbook/>")
            archive.writestr("..\\..\\outside.txt", "not safe")
        office_traversal = scan_attachment(
            office_traversal_path,
            declared_mime=("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        )

    traversal = evaluate_attachment("../invoice.pdf", size_bytes=128)
    valid_pdf_signature = evaluate_attachment(
        "invoice.pdf", size_bytes=128, head=b"%PDF-1.7\n"
    )
    renamed_executable = evaluate_attachment(
        "invoice.pdf", size_bytes=128, head=b"MZ\x90\x00"
    )
    results.append(
        check(
            "attachment_executable_blocked",
            not executable.safe and executable.status == "QUARANTINE",
            executable.reason,
        )
    )
    results.append(
        check(
            "attachment_declared_mime_mismatch_blocked",
            not mime_mismatch.safe and mime_mismatch.reason == "declared_mime_mismatch",
            mime_mismatch.reason,
        )
    )
    results.append(
        check(
            "attachment_pdf_signature_matches",
            valid_pdf_signature.allowed_for_parser_sandbox,
            valid_pdf_signature.reason,
        )
    )
    results.append(
        check(
            "attachment_renamed_executable_rejected",
            not renamed_executable.allowed_for_parser_sandbox
            and renamed_executable.reason == "content_signature_mismatch",
            renamed_executable.reason,
        )
    )
    results.append(
        check(
            "attachment_traversal_blocked",
            not traversal.allowed_for_parser_sandbox,
        )
    )
    results.append(
        check(
            "attachment_office_zip_bomb_blocked",
            not office_bomb.safe
            and office_bomb.reason in {"zip_uncompressed_limit", "zip_compression_ratio"},
            office_bomb.reason,
        )
    )
    results.append(
        check(
            "attachment_office_zip_traversal_blocked",
            not office_traversal.safe and office_traversal.reason == "zip_path_traversal",
            office_traversal.reason,
        )
    )
    results.append(
        check(
            "attachment_allowed_pdf_is_hashed_and_clean",
            safe_pdf.safe and safe_pdf.status == "CLEAN" and len(safe_pdf.sha256) == 64,
            safe_pdf.reason,
        )
    )

    valid_docx = _scan_archive_bytes(
        "document.docx",
        _archive_bytes([("[Content_Types].xml", b"<Types/>"), ("word/document.xml", b"<doc/>")]),
    )
    valid_xlsx = _scan_archive_bytes(
        "workbook.xlsx",
        _archive_bytes([("[Content_Types].xml", b"<Types/>"), ("xl/workbook.xml", b"<workbook/>")]),
    )
    too_many_entries = _scan_archive_bytes(
        "many.docx", _archive_bytes([("one.xml", b"1"), ("two.xml", b"2")]),
        max_zip_entries=1,
    )
    traversal_archive = _scan_archive_bytes(
        "traversal.docx", _archive_bytes([("../escape.xml", b"bad")])
    )
    ratio_archive = _scan_archive_bytes(
        "ratio.xlsx", _archive_bytes([("xl/sharedStrings.xml", b"A" * 4096)]),
        max_zip_ratio=10.0,
    )
    size_archive = _scan_archive_bytes(
        "oversized.docx", _archive_bytes([("word/document.xml", b"x" * 32)]),
        max_zip_uncompressed_bytes=31,
    )
    corrupt_crc = bytearray(
        _archive_bytes(
            [("payload.txt", b"payload")], compression=zipfile.ZIP_STORED
        )
    )
    corrupt_crc[30 + len(b"payload.txt")] ^= 0x01
    crc_archive = _scan_archive_bytes("corrupt.zip", bytes(corrupt_crc))
    nested_zip = _archive_bytes([("payload.txt", b"inner")])
    nested_archive = _scan_archive_bytes(
        "nested.docx",
        _archive_bytes([("word/embeddings/embedded.zip", nested_zip)]),
    )
    malformed_archive = _scan_archive_bytes(
        "malformed.xlsx", b"PK\x03\x04not-a-valid-central-directory"
    )
    null_byte_filename = _scan_archive_bytes(
        "null-name.zip", _archive_with_raw_filename(b"safe.txt\x00../../evil")
    )
    results.extend(
        [
            check("office_docx_archive_validated", valid_docx.safe, valid_docx.reason),
            check("office_xlsx_archive_validated", valid_xlsx.safe, valid_xlsx.reason),
            check(
                "office_archive_entry_limit_enforced",
                not too_many_entries.safe and too_many_entries.reason == "zip_too_many_entries",
                too_many_entries.reason,
            ),
            check(
                "office_archive_path_traversal_rejected",
                not traversal_archive.safe and traversal_archive.reason == "zip_path_traversal",
                traversal_archive.reason,
            ),
            check(
                "office_archive_compression_ratio_enforced",
                not ratio_archive.safe and ratio_archive.reason == "zip_compression_ratio",
                ratio_archive.reason,
            ),
            check(
                "office_archive_uncompressed_size_enforced",
                not size_archive.safe and size_archive.reason == "zip_uncompressed_limit",
                size_archive.reason,
            ),
            check(
                "office_archive_crc_validated",
                not crc_archive.safe and crc_archive.reason == "invalid_zip",
                crc_archive.reason,
            ),
            check(
                "office_nested_zip_rejected",
                not nested_archive.safe and nested_archive.reason == "zip_nested_archive",
                nested_archive.reason,
            ),
            check(
                "office_malformed_zip_rejected",
                not malformed_archive.safe and malformed_archive.reason == "invalid_zip",
                malformed_archive.reason,
            ),
            check(
                "office_archive_nul_filename_rejected",
                not null_byte_filename.safe
                and null_byte_filename.reason == "zip_path_traversal",
                null_byte_filename.reason,
            ),
        ]
    )

    archive_failures = [
        item["name"]
        for item in results
        if item["name"].startswith("office_") and not item["passed"]
    ]
    residual_hardening: list[dict[str, str]] = (
        []
        if not archive_failures
        else [
            {
                "area": "Office archive structure and decompression limits",
                "status": "FAILED_OR_UNVERIFIED",
                "note": "Failed archive checks: " + ", ".join(archive_failures),
            }
        ]
    )
    finding_registry_note = (
        "This offline regression does not query GitHub issue lifecycle state. "
        "Issue open/closed status must be read from GitHub; this report records only "
        "executable security checks and must not embed stale issue states."
    )

    passed = sum(1 for item in results if item["passed"])
    failed = len(results) - passed
    evidence = {
        "schema_version": 1,
        "suite": "CK-NEXUS Security Attack Regression V1",
        "base_url": BASE_URL,
        "tests_total": len(results),
        "tests_passed": passed,
        "tests_failed": failed,
        "results": results,
        "finding_registry_note": finding_registry_note,
        "residual_hardening": residual_hardening,
        "release_evidence": False,
        "production_promotion": False,
    }
    EVIDENCE_PATH.write_text(
        json.dumps(evidence, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(evidence, indent=2, sort_keys=True))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
