from __future__ import annotations

import subprocess
import sys


def test_omni_modules_import_without_native_crypto_and_fail_closed() -> None:
    program = r"""
import importlib.abc
import sys

class BlockCrypto(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "cryptography" or fullname.startswith("cryptography."):
            raise ModuleNotFoundError("cryptography intentionally hidden for test")
        return None

sys.meta_path.insert(0, BlockCrypto())
import creator_app.council_authority.omni_issuer as issuer
import creator_app.council_authority.omni_transport
import creator_app.api
try:
    issuer._invalid_signature_type()
except issuer.OmniCryptoUnavailable:
    raise SystemExit(0)
raise SystemExit("crypto operation unexpectedly succeeded")
"""
    result = subprocess.run(
        [sys.executable, "-c", program],
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )
    assert result.returncode == 0, result.stdout + result.stderr