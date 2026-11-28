"""Test markers for capabilities unavailable on Android Termux."""

from __future__ import annotations

import os
import sys


IS_TERMUX = (
    sys.platform == "android"
    or os.environ.get("PREFIX", "").startswith("/data/data/com.termux")
    or bool(os.environ.get("TERMUX_VERSION"))
)


def skip_on_termux(test):
    """Skip a host-only test on Termux without importing pytest at app runtime."""
    if not IS_TERMUX:
        return test
    import pytest

    return pytest.mark.skip(
        reason="requires host Linux process execution / namespaces unavailable in Termux"
    )(test)
