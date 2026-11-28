"""Test markers for capabilities unavailable on Android Termux."""

from __future__ import annotations

import os
import sys

import pytest


IS_TERMUX = (
    sys.platform == "android"
    or os.environ.get("PREFIX", "").startswith("/data/data/com.termux")
    or bool(os.environ.get("TERMUX_VERSION"))
)
skip_on_termux = pytest.mark.skipif(
    IS_TERMUX,
    reason="requires host Linux process execution / namespaces unavailable in Termux",
)
