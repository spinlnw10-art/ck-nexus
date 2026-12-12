import io
import zipfile

import pytest

from services.email_gateway.attachments import scan_attachment


def _scan(tmp_path, name, data):
    f = tmp_path / name
    f.write_bytes(data)
    return scan_attachment(f)


def _zip_bytes():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("a.txt", "hi")
    return buf.getvalue()


def _ooxml_bytes(part="word/document.xml", extra=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr(part, "<document/>")
        for name, data in (extra or {}).items():
            z.writestr(name, data)
    return buf.getvalue()


@pytest.mark.parametrize(
    "name,data",
    [
        ("a.pdf", b"%PDF-1.7\n"),
        ("a.docx", _ooxml_bytes()),
        ("a.xlsx", _ooxml_bytes(part="xl/workbook.xml")),
        ("a.zip", _zip_bytes()),
        ("a.png", b"\x89PNG\r\n\x1a\nxx"),
        ("a.jpg", b"\xff\xd8\xff\xe0xx"),
        ("a.txt", "สวัสดี hello\n".encode()),
        ("a.csv", b"a,b\n1,2\n"),
        ("a.txt", b""),
    ],
)
def test_valid_content_is_clean(tmp_path, name, data):
    r = _scan(tmp_path, name, data)
    assert r.safe and r.status == "CLEAN", r.reason


@pytest.mark.parametrize(
    "name,data,reason",
    [
        ("a.pdf", b"MZ\x90\x00", "executable_signature"),
        ("a.txt", b"\x7fELF\x02", "executable_signature"),
        ("a.csv", b"#!/bin/sh\n", "executable_signature"),
        ("a.png", b"\xcf\xfa\xed\xfe", "executable_signature"),
        ("a.docx", b"%PDF-1.4", "content_signature_mismatch"),
        ("a.pdf", b"PK\x03\x04", "content_signature_mismatch"),
        ("a.docx", b"not a zip at all", "content_signature_mismatch"),
        ("a.docx", b"PK\x03\x04rest", "invalid_zip"),
        ("a.txt", b"PK\x03\x04", "content_signature_mismatch"),
        ("a.txt", b"\x00\x01\x02", "content_signature_mismatch"),
        ("a.csv", b"\xff\xfe\xfa", "content_signature_mismatch"),
        ("a.png", b"\xff\xd8\xff", "content_signature_mismatch"),
        ("a.jpg", b"\x89PNG\r\n\x1a\n", "content_signature_mismatch"),
    ],
)
def test_renamed_or_polyglot_is_quarantined(tmp_path, name, data, reason):
    r = _scan(tmp_path, name, data)
    assert not r.safe and r.status == "QUARANTINE" and r.reason == reason


def test_detected_mime_comes_from_content_not_name(tmp_path):
    r = _scan(tmp_path, "a.txt", b"%PDF-1.7\n")
    assert r.detected_mime == "application/pdf"


@pytest.mark.parametrize("name", ["a.txt", "a.csv"])
def test_invalid_bytes_after_head_window_are_quarantined(tmp_path, name):
    data = b"a" * 4096 + b"\x00" + b"b" * 10
    r = _scan(tmp_path, name, data)
    assert not r.safe and r.reason == "content_signature_mismatch"
    data = b"a" * 4096 + b"\xff\xfe"
    r = _scan(tmp_path, name, data)
    assert not r.safe and r.reason == "content_signature_mismatch"


def test_truncated_utf8_at_eof_is_quarantined(tmp_path):
    r = _scan(tmp_path, "a.txt", b"hello " + "ก".encode()[:2])
    assert not r.safe and r.reason == "content_signature_mismatch"


def test_large_valid_utf8_text_is_clean(tmp_path):
    r = _scan(tmp_path, "a.csv", ("สวัสดี,1\n" * 20000).encode())
    assert r.safe


def test_cp874_text_is_quarantined(tmp_path):
    r = _scan(tmp_path, "a.csv", "สวัสดี,1\n".encode("cp874"))
    assert not r.safe and r.reason == "content_signature_mismatch"


def test_utf16_text_is_quarantined(tmp_path):
    r = _scan(tmp_path, "a.txt", "hello\n".encode("utf-16"))
    assert not r.safe and r.reason == "content_signature_mismatch"


@pytest.mark.parametrize("name", ["a.docx", "a.xlsx"])
def test_zip_bomb_renamed_to_office_extension_is_quarantined(tmp_path, name):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", "A" * 5_000_000)
    r = _scan(tmp_path, name, buf.getvalue())
    assert not r.safe and r.status == "QUARANTINE"
    assert r.reason in {"zip_compression_ratio", "zip_uncompressed_limit"}


def test_ooxml_without_content_types_is_quarantined(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("payload.sh", "echo hi")
    r = _scan(tmp_path, "a.docx", buf.getvalue())
    # The required-part check reports the missing package first; the marker check
    # is the fallback reason for the same quarantine decision.
    assert not r.safe
    assert r.reason in {"zip_missing_ooxml_marker", "invalid_office_package"}


def test_ooxml_path_traversal_is_quarantined(tmp_path):
    r = _scan(tmp_path, "a.docx", _ooxml_bytes(extra={"../escape.xml": "<x/>"}))
    assert not r.safe and r.reason == "zip_path_traversal"


@pytest.mark.parametrize("name,data", [("a.zip", _zip_bytes()), ("a.docx", _ooxml_bytes())])
def test_nested_archive_is_quarantined(tmp_path, name, data):
    with zipfile.ZipFile(io.BytesIO(data)) as template:
        members = {info.filename: template.read(info.filename) for info in template.infolist()}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for member_name, member_data in members.items():
            z.writestr(member_name, member_data)
        z.writestr("inner.zip", _zip_bytes())
    r = _scan(tmp_path, name, buf.getvalue())
    assert not r.safe and r.reason == "zip_nested_archive"


def test_content_changed_between_scan_and_release_is_quarantined(tmp_path, monkeypatch):
    from services.email_gateway import attachments as module

    path = tmp_path / "a.zip"
    path.write_bytes(_zip_bytes())
    real = module._zip_policy

    def mutate(*args, **kwargs):
        result = real(*args, **kwargs)
        with path.open("ab") as handle:
            handle.write(b"x")
        return result

    monkeypatch.setattr(module, "_zip_policy", mutate)
    r = scan_attachment(path)
    assert not r.safe and r.reason == "content_changed_during_scan"


def test_reported_sha256_is_the_digest_of_the_scanned_bytes(tmp_path):
    import hashlib

    data = _ooxml_bytes()
    r = _scan(tmp_path, "a.docx", data)
    assert r.safe and r.sha256 == hashlib.sha256(data).hexdigest()
