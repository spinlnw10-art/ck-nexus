from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from creator_app.agnes.execution.phase3.hardening import CgroupLimits, CgroupV2Manager  # noqa: E402


def safe_log_payload(payload: dict[str, object]) -> dict[str, object]:
    """Allowlist diagnostic fields and redact the delegated cgroup path."""
    safe: dict[str, object] = {}
    status = payload.get("status")
    if status in {"PASS", "FAIL", "BLOCKED"}:
        safe["status"] = status

    environment = payload.get("environment")
    safe["environment"] = "staging" if environment == "staging" else "REDACTED"

    reason = payload.get("reason")
    if reason in {
        "CKNEXUS_ENVIRONMENT_must_be_staging",
        "delegated_cgroup_v2_unavailable",
    }:
        safe["reason"] = reason
    elif isinstance(reason, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", reason):
        # Exception class names are safe identifiers; paths and values are excluded.
        safe["reason"] = reason

    health = payload.get("health")
    if isinstance(health, dict):
        safe_health: dict[str, object] = {}
        for key in ("unified_v2", "delegated_writable", "ready"):
            value = health.get(key)
            if isinstance(value, bool):
                safe_health[key] = value
        allowed_controllers = {"cpu", "memory", "pids"}
        for key in (
            "controllers",
            "enabled_controllers",
            "required_controllers",
            "missing_controllers",
            "missing_enabled_controllers",
        ):
            value = health.get(key)
            if isinstance(value, list) and all(isinstance(item, str) for item in value):
                safe_health[key] = sorted(set(value) & allowed_controllers)
        root = health.get("root")
        if isinstance(root, str) and root:
            safe_health["root"] = "sha256:" + hashlib.sha256(root.encode("utf-8")).hexdigest()
        safe["health"] = safe_health

    observed = payload.get("observed")
    if isinstance(observed, dict):
        safe_observed: dict[str, object] = {}
        cpu_max = observed.get("cpu.max")
        if isinstance(cpu_max, str):
            parts = cpu_max.split()
            if len(parts) == 2 and all(part == "max" or part.isdecimal() for part in parts):
                safe_observed["cpu.max"] = " ".join(parts)
        for key in ("memory.max", "pids.max"):
            value = observed.get(key)
            if isinstance(value, str) and (value == "max" or value.isdecimal()):
                safe_observed[key] = value
        attached = observed.get("pid_attached")
        if isinstance(attached, bool):
            safe_observed["pid_attached"] = attached
        safe["observed"] = safe_observed
    return safe


def emit(payload: dict[str, object]) -> None:
    print(json.dumps(safe_log_payload(payload), sort_keys=True))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="CK-NEXUS delegated cgroup v2 staging enforcement gate"
    )
    parser.add_argument("--root", default=os.getenv("CKNEXUS_AGNES_CGROUP_ROOT", "/sys/fs/cgroup"))
    args = parser.parse_args()

    if os.getenv("CKNEXUS_ENVIRONMENT", "").strip().lower() != "staging":
        emit(
            {
                "status": "BLOCKED",
                "environment": os.getenv("CKNEXUS_ENVIRONMENT"),
                "reason": "CKNEXUS_ENVIRONMENT_must_be_staging",
            }
        )
        return 2

    manager = CgroupV2Manager(
        Path(args.root).expanduser().resolve(), group_prefix="cknexus-r18-probe"
    )
    health = manager.health()
    if not health.get("ready"):
        emit(
            {
                "status": "BLOCKED",
                "environment": os.getenv("CKNEXUS_ENVIRONMENT"),
                "health": health,
                "reason": "delegated_cgroup_v2_unavailable",
            }
        )
        return 2

    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    cgroup = None
    try:
        cgroup = manager.create(
            f"{os.getpid()}-{child.pid}",
            CgroupLimits(
                cpu_quota_us=20_000,
                cpu_period_us=100_000,
                memory_max_bytes=64 * 1024 * 1024,
                pids_max=16,
            ),
        )
        manager.attach(cgroup, child.pid)
        time.sleep(0.05)
        procs = manager.read_child(cgroup, "cgroup.procs").split()
        observed = {
            "cpu.max": manager.read_child(cgroup, "cpu.max").strip(),
            "memory.max": manager.read_child(cgroup, "memory.max").strip(),
            "pids.max": manager.read_child(cgroup, "pids.max").strip(),
            "pid_attached": str(child.pid) in procs,
        }
        passed = observed == {
            "cpu.max": "20000 100000",
            "memory.max": str(64 * 1024 * 1024),
            "pids.max": "16",
            "pid_attached": True,
        }
        emit(
            {
                "status": "PASS" if passed else "FAIL",
                "environment": os.getenv("CKNEXUS_ENVIRONMENT"),
                "health": health,
                "observed": observed,
            }
        )
        return 0 if passed else 1
    except Exception as exc:
        emit(
            {
                "status": "FAIL",
                "environment": os.getenv("CKNEXUS_ENVIRONMENT"),
                "reason": type(exc).__name__,
                "health": health,
            }
        )
        return 1
    finally:
        child.terminate()
        try:
            child.wait(timeout=2)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=2)
        if cgroup is not None:
            manager.cleanup(cgroup)


if __name__ == "__main__":
    raise SystemExit(main())
