from __future__ import annotations

import contextlib
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class CgroupLimits:
    cpu_quota_us: int = 50_000
    cpu_period_us: int = 100_000
    memory_max_bytes: int = 768 * 1024 * 1024
    pids_max: int = 96
    io_max: str | None = None


def _contained_path(root: Path, child: str) -> Path:
    if not child or "/" in child or "\\" in child or child in {".", ".."}:
        raise ValueError("cgroup_child_name_invalid")
    base = TRUSTED_CGROUP_BASE
    target = os.path.realpath(os.path.join(str(root), child))
    if not target.startswith(base + os.sep):
        raise ValueError("cgroup_path_outside_trusted_base")
    return Path(target)


TRUSTED_CGROUP_BASE = os.path.realpath("/sys/fs/cgroup")


def _trusted_cgroup_root(*candidates: str | None) -> Path:
    """Return the first candidate that resolves inside a trusted cgroup base."""

    for candidate in candidates:
        if not candidate:
            continue
        resolved = os.path.realpath(str(candidate))
        if resolved == TRUSTED_CGROUP_BASE:
            return Path(TRUSTED_CGROUP_BASE)
        if resolved.startswith(TRUSTED_CGROUP_BASE + os.sep):
            return Path(resolved)
    return Path(TRUSTED_CGROUP_BASE)


def _is_delegated_writable(root: Path) -> bool:
    """True only when root resolves inside the trusted base and is writable."""

    resolved = os.path.realpath(str(root))
    if resolved == TRUSTED_CGROUP_BASE:
        target = TRUSTED_CGROUP_BASE
    elif resolved.startswith(TRUSTED_CGROUP_BASE + os.sep):
        target = resolved
    else:
        return False
    return os.path.isdir(target) and os.access(target, os.W_OK)


def _safe_is_file(path: Path) -> bool:
    """Path.is_file() that reports False instead of raising on EACCES/EPERM.

    Android/Termux and restricted containers can deny metadata probes under
    /sys/fs/cgroup; a health check must report unavailable rather than raise.
    """

    try:
        return path.is_file()
    except OSError:
        return False


class CgroupV2Manager:
    """cgroup v2 manager for an explicitly delegated subtree.

    Health checks are conservative: a unified cgroup v2 mount is not enough. The
    configured root must be writable and expose the CPU, memory and PIDs
    controllers before CK-NEXUS considers enforcement ready.
    """

    REQUIRED_CONTROLLERS = frozenset({"cpu", "memory", "pids"})

    def __init__(
        self, root: Path | None = None, group_prefix: str = "cknexus-agnes"
    ) -> None:
        configured_root = os.getenv("CKNEXUS_AGNES_CGROUP_ROOT")
        self.root = _trusted_cgroup_root(
            str(root) if root is not None else None, configured_root
        )
        self.group_prefix = group_prefix

    def health(self) -> dict[str, object]:
        controllers_file = _contained_path(self.root, "cgroup.controllers")
        unified = _safe_is_file(controllers_file)
        controllers: set[str] = set()
        if unified:
            try:
                controllers = set(controllers_file.read_text(encoding="utf-8").split())
            except OSError:
                controllers = set()
        subtree_control_file = _contained_path(self.root, "cgroup.subtree_control")
        enabled_controllers: set[str] = set()
        if _safe_is_file(subtree_control_file):
            try:
                enabled_controllers = set(
                    subtree_control_file.read_text(encoding="utf-8").split()
                )
            except OSError:
                enabled_controllers = set()
        writable = _is_delegated_writable(self.root)
        missing = sorted(self.REQUIRED_CONTROLLERS - controllers)
        missing_enabled = sorted(self.REQUIRED_CONTROLLERS - enabled_controllers)
        return {
            "unified_v2": unified,
            "delegated_writable": writable,
            "controllers": sorted(controllers),
            "enabled_controllers": sorted(enabled_controllers),
            "required_controllers": sorted(self.REQUIRED_CONTROLLERS),
            "missing_controllers": missing,
            "missing_enabled_controllers": missing_enabled,
            "ready": unified and writable and not missing and not missing_enabled,
            "root": str(self.root),
        }

    def create(self, execution_id: str, limits: CgroupLimits) -> Path:
        if not self.health()["ready"]:
            raise RuntimeError("cgroup_v2_not_delegated_writable")
        safe = "".join(ch for ch in execution_id if ch.isalnum() or ch in "-_")[:96]
        if not safe:
            raise ValueError("cgroup_execution_id_required")
        path = _contained_path(self.root, f"{self.group_prefix}-{safe}")
        path.mkdir(exist_ok=False)
        try:
            cpu_max = f"{limits.cpu_quota_us} {limits.cpu_period_us}"
            _contained_path(path, "cpu.max").write_text(cpu_max)
            _contained_path(path, "memory.max").write_text(str(limits.memory_max_bytes))
            _contained_path(path, "pids.max").write_text(str(limits.pids_max))
            if limits.io_max and _contained_path(path, "io.max").exists():
                _contained_path(path, "io.max").write_text(limits.io_max)
        except Exception:
            self.cleanup(path)
            raise
        return path

    @staticmethod
    def attach(path: Path, pid: int) -> None:
        if pid <= 0:
            raise ValueError("cgroup_pid_must_be_positive")
        _contained_path(path, "cgroup.procs").write_text(str(pid))

    @staticmethod
    def read_child(path: Path, name: str) -> str:
        return _contained_path(path, name).read_text(encoding="utf-8")

    @staticmethod
    def cleanup(path: Path) -> None:
        with contextlib.suppress(OSError):
            _contained_path(path.parent, path.name).rmdir()
