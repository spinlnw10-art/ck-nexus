"""Small, dependency-free platform capability helpers."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping


def is_termux(environ: Mapping[str, str] | None = None, *, sys_platform: str | None = None) -> bool:
    """Detect Termux from Android Python or its stable app environment markers."""
    env = os.environ if environ is None else environ
    platform_name = sys.platform if sys_platform is None else sys_platform
    prefix = env.get("PREFIX", "")
    return (
        platform_name == "android"
        or prefix in {"/data/data/com.termux", "/data/data/com.termux/"}
        or prefix.startswith("/data/data/com.termux/")
        or bool(env.get("TERMUX_VERSION"))
    )