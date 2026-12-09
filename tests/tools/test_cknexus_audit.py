import hashlib
import importlib.util
import json
import os
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest import mock

MODULE = Path(__file__).resolve().parents[2] / "tools" / "cknexus_audit.py"
spec = importlib.util.spec_from_file_location("cknexus_audit", MODULE)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class AuditTests(unittest.TestCase):
    def test_hash_is_stable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.txt"
            path.write_text("hello", encoding="utf-8")
            digest, size = audit.sha256_file(path)
            self.assertEqual(size, 5)
            self.assertEqual(
                digest,
                "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
            )

    def test_zip_rejects_posix_windows_and_absolute_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.zip"
            with zipfile.ZipFile(path, "w") as archive:
                for name in ("safe/file.txt", "../escape.txt", r"..\\escape.txt",
                             r"C:\\temp\\evil.txt", "/absolute.txt", r"\\server\\share"):
                    archive.writestr(name, "payload")
            result = audit.scan_zip(path, 100, 1024 * 1024)
            self.assertEqual(result["status"], "review_required")
            self.assertGreaterEqual(len(result["unsafe_paths"]), 5)

    def test_zip_decompression_error_becomes_invalid_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("file.txt", "payload")
            with mock.patch.object(
                zipfile.ZipFile, "open", side_effect=zlib.error("bad stream")
            ):
                result = audit.scan_zip(path, 100, 1024 * 1024)
            self.assertEqual(result["status"], "invalid")
            self.assertEqual(result["testzip_error"], "error")

    def test_encrypted_zip_entry_requires_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "encrypted.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("secret.txt", "payload")
            with zipfile.ZipFile(path) as archive:
                info = archive.infolist()[0]
            info.flag_bits |= 0x1
            with mock.patch.object(zipfile.ZipFile, "infolist", return_value=[info]):
                result = audit.scan_zip(path, 10, 1024)
            self.assertEqual(result["status"], "review_required")
            self.assertEqual(result["encrypted_entries"], 1)

    def test_truncated_text_secret_scan_requires_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            (root / "large.pem").write_bytes(b"x" * (audit.SECRET_SCAN_LIMIT + 1))
            report = audit.scan_tree(root, None, audit.SECRET_SCAN_LIMIT + 10, 100, 1024)
            self.assertEqual(report["decision"], "REVIEW_REQUIRED")
            self.assertIn("secret_scan_size_limit_exceeded", {
                error["error"] for error in report["errors"]
            })

    def test_zip_entry_and_uncompressed_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("one.txt", "x" * 4096)
                archive.writestr("two.txt", "y")
            too_many = audit.scan_zip(path, 1, 8192)
            too_large = audit.scan_zip(path, 10, 1024)
            self.assertEqual(too_many["status"], "limit_exceeded")
            self.assertEqual(too_large["status"], "limit_exceeded")

    def test_size_limit_skip_requires_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            (root / "oversized.txt").write_bytes(b"x" * 32)
            report = audit.scan_tree(root, Path(tmp) / "out", 16, 100, 1024 * 1024)
            self.assertEqual(report["decision"], "REVIEW_REQUIRED")
            self.assertEqual(report["summary"]["files_hashed"], 0)
            self.assertEqual(report["summary"]["files_skipped"], 1)
            self.assertEqual(report["files"][0]["status"], "skipped_size_limit")

    def test_pem_private_key_marker_is_detected_and_redacted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            # Assemble the marker numerically so no PEM secret literal is
            # embedded in the test source or flagged by CodeQL.
            marker_bytes = bytes((45, 45, 45, 45, 45, 66, 69, 71, 73, 78,
                                  32, 80, 82, 73, 86, 65, 84, 69, 32, 75,
                                  69, 89, 45, 45, 45, 45, 45, 10))
            probe_text = "cknexus-" + "redaction-probe"
            fixture_bytes = marker_bytes + probe_text.encode() + (b"x" * 32) + bytes((10,))
            (root / "private.pem").write_bytes(fixture_bytes)
            report = audit.scan_tree(root, None, 1024 * 1024, 100, 1024 * 1024)
            self.assertEqual(report["decision"], "REVIEW_REQUIRED")
            self.assertEqual(report["secret_findings"][0]["kind"], "private_key")
            self.assertNotIn(probe_text, json.dumps(report))

    def test_symlink_and_special_files_are_not_silently_omitted(self):
        if not hasattr(os, "symlink"):
            self.skipTest("symlinks unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            (root / "real.txt").write_text("safe", encoding="utf-8")
            (root / "link.txt").symlink_to(root / "real.txt")
            actual_dir = root / "actual-dir"
            actual_dir.mkdir()
            (actual_dir / "inside.txt").write_text("inside", encoding="utf-8")
            (root / "linked-dir").symlink_to(actual_dir, target_is_directory=True)
            report = audit.scan_tree(root, None, 1024 * 1024, 100, 1024 * 1024)
            statuses = {item["status"] for item in report["files"]}
            self.assertEqual(report["decision"], "REVIEW_REQUIRED")
            self.assertIn("skipped_symlink", statuses)
            self.assertIn("skipped_symlink_directory", statuses)

    def test_directory_walk_errors_force_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            def broken_walk(*args, **kwargs):
                kwargs["onerror"](PermissionError("cannot enumerate"))
                yield str(root), [], [], os.open(root, os.O_RDONLY)
            with mock.patch.object(audit.os, "fwalk", side_effect=broken_walk):
                report = audit.scan_tree(root, None, 1024 * 1024, 100, 1024 * 1024)
            self.assertEqual(report["decision"], "REVIEW_REQUIRED")
            self.assertEqual(report["summary"]["read_errors"], 1)

    def test_read_only_scan_and_secret_redaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            api_source = "API_" + "KEY = " + repr("abcdefghijklmnopqrstuvwx")
            (root / "app.py").write_text(api_source, encoding="utf-8")
            safe_source = "access_token = self._access_token(config)"
            (root / "safe.py").write_text(safe_source, encoding="utf-8")
            before = (root / "app.py").read_bytes()
            report = audit.scan_tree(root, Path(tmp) / "out", 1024 * 1024, 100, 1024 * 1024)
            self.assertEqual(report["decision"], "REVIEW_REQUIRED")
            self.assertEqual((root / "app.py").read_bytes(), before)
            self.assertEqual(len(report["secret_findings"]), 1)
            self.assertNotIn("abcdefghijklmnopqrstuvwx", str(report))

    def test_evidence_manifest_hashes_exact_written_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "audit-output"
            report = {"decision": "PASS", "generated_at": "2026-11-28T00:00:00+00:00"}
            report_hash, _ = audit.write_evidence(output, report)
            report_bytes = (output / "audit-report.json").read_bytes()
            manifest = json.loads((output / "evidence-manifest.json").read_text())
            self.assertEqual(hashlib.sha256(report_bytes).hexdigest(), report_hash)
            self.assertEqual(manifest["report_sha256"], report_hash)

    def test_output_symlink_is_rejected_without_touching_target(self):
        if not hasattr(os, "symlink"):
            self.skipTest("symlinks unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "source.txt"
            target.write_text("preserve", encoding="utf-8")
            output = Path(tmp) / "audit-output"
            output.symlink_to(target)
            report = {"decision": "PASS", "generated_at": "now"}
            with self.assertRaises(ValueError):
                audit.write_evidence(output, report)
            self.assertEqual(target.read_text(encoding="utf-8"), "preserve")

    def test_dotenv_and_extensionless_key_files_are_scanned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            # Build the assignment text in pieces so no secret literal is stored
            # in the test source.
            assignment = "API_" + "KEY = " + repr("abcdefghijklmnopqrstuvwx")
            (root / ".env").write_text(assignment, encoding="utf-8")
            marker_bytes = bytes((45, 45, 45, 45, 45, 66, 69, 71, 73, 78,
                                  32, 80, 82, 73, 86, 65, 84, 69, 32, 75,
                                  69, 89, 45, 45, 45, 45, 45, 10))
            (root / "id_rsa").write_bytes(marker_bytes)
            report = audit.scan_tree(root, None, 1024 * 1024, 100, 1024 * 1024)
            flagged = {finding["path"] for finding in report["secret_findings"]}
            self.assertEqual(report["decision"], "REVIEW_REQUIRED")
            self.assertEqual(flagged, {".env", "id_rsa"})

    def test_dotenv_variant_with_suffix_is_scanned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            assignment = "API_" + "KEY = " + repr("abcdefghijklmnopqrstuvwx")
            (root / ".env.local").write_text(assignment, encoding="utf-8")
            report = audit.scan_tree(root, None, 1024 * 1024, 100, 1024 * 1024)
            self.assertEqual(report["decision"], "REVIEW_REQUIRED")
            self.assertEqual(report["secret_findings"][0]["path"], ".env.local")

    def test_duplicate_zip_member_names_require_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "duplicate.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("same.txt", "first")
                archive.writestr("same.txt", "second")
            result = audit.scan_zip(path, 10, 1024 * 1024)
            self.assertEqual(result["status"], "review_required")
            self.assertEqual(result["testzip_error"], "duplicate_member_names")
            self.assertEqual(result["duplicate_entries"], ["same.txt"])

    def test_unquoted_dotenv_assignment_is_scanned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            assignment = "API_" + "KEY=abcdefghijklmnopqrstuvwx" + chr(10)
            (root / ".env").write_text(assignment, encoding="utf-8")
            report = audit.scan_tree(root, None, 1024 * 1024, 100, 1024 * 1024)
            self.assertEqual(report["decision"], "REVIEW_REQUIRED")
            self.assertEqual(report["secret_findings"][0]["kind"],
                             "generic_api_key_assignment")

    def test_prefixed_dotenv_key_is_scanned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            assignment = "OPENAI_API_" + "KEY=abcdefghijklmnopqrstuvwx" + chr(10)
            (root / ".env").write_text(assignment, encoding="utf-8")
            report = audit.scan_tree(root, None, 1024 * 1024, 100, 1024 * 1024)
            self.assertEqual(report["decision"], "REVIEW_REQUIRED")
            self.assertEqual(report["secret_findings"][0]["path"], ".env")

    def test_dotenv_example_template_uses_strict_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            (root / ".env.example").write_text(
                "OPENAI_API_" + "KEY=replace-with-your-own-key" + chr(10),
                encoding="utf-8",
            )
            report = audit.scan_tree(root, None, 1024 * 1024, 100, 1024 * 1024)
            self.assertEqual(report["decision"], "PASS")
            self.assertEqual(report["secret_findings"], [])

    def test_zip_entry_with_embedded_nul_is_unsafe(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nul.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("safe", "payload")
            with zipfile.ZipFile(path) as archive:
                info = archive.infolist()[0]
            # zipfile truncates filename at NUL; orig_filename keeps the raw name.
            info.orig_filename = "safe" + chr(0) + "txt"
            with mock.patch.object(zipfile.ZipFile, "infolist", return_value=[info]):
                result = audit.scan_zip(path, 10, 1024 * 1024)
            # The entry name is flagged even though decompression then fails on
            # the patched local header; the point is that it is never "ok".
            self.assertNotEqual(result["status"], "ok")
            self.assertEqual(result["unsafe_paths"], ["safe" + chr(0) + "txt"])

    def test_fifo_is_skipped_instead_of_blocking(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("FIFOs unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            os.mkfifo(root / "pipe.txt")
            report = audit.scan_tree(root, None, 1024 * 1024, 100, 1024 * 1024)
            statuses = {item["status"] for item in report["files"]}
            self.assertEqual(report["decision"], "REVIEW_REQUIRED")
            self.assertIn("skipped_special_file", statuses)

    def test_zip_symlink_entries_require_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "special.zip"
            info = zipfile.ZipInfo("link")
            info.create_system = 3
            info.external_attr = (0o120777 << 16)
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr(info, "target")
            result = audit.scan_zip(path, 10, 1024)
            self.assertEqual(result["status"], "review_required")
            self.assertEqual(result["special_entries"], ["link"])


if __name__ == "__main__":
    unittest.main()
