"""Test markers for capabilities unavailable on Android Termux."""

from __future__ import annotations

import pytest

from creator_app.platform_support import is_termux


skip_on_termux = pytest.mark.skipif(
    is_termux(),
    reason="requires host Linux process execution / namespaces unavailable in Termux",
)
