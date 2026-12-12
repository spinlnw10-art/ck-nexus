from __future__ import annotations

import asyncio
import contextlib
import os
import resource
import shutil
import signal
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .guards import CommandGuard, SandboxViolation
from .policy import SandboxPolicy


@dataclass(frozen=True, slots=True)
class SandboxCommandResult:
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool = False
    output_limited: bool = False


_SETUP_SCRIPT = r"""
set -euo pipefail
ROOT="$1"
WORK="$2"
NPROC="$3"
LAUNCHER="$4"
shift 4
ulimit -u "$NPROC"
mount --make-rprivate /
for d in usr bin lib lib64 opt; do
  if [ -e "/$d" ]; then
    mkdir -p "$ROOT/$d"
    mount --bind "/$d" "$ROOT/$d"
    mount -o remount,bind,ro "$ROOT/$d"
  fi
done
mkdir -p "$ROOT/workspace" "$ROOT/tmp" "$ROOT/dev" "$ROOT/opt"
mount --bind "$WORK" "$ROOT/workspace"
mount -t tmpfs -o nodev,nosuid,noexec,size=64m tmpfs "$ROOT/tmp"
mkdir -p "$ROOT/tmp/bin"
if [ -x "$ROOT/usr/bin/python3" ]; then ln -s /usr/bin/python3 "$ROOT/tmp/bin/python"; fi
for dev in null zero random urandom; do
  if [ -e "/dev/$dev" ]; then
    touch "$ROOT/dev/$dev"
    mount --bind "/dev/$dev" "$ROOT/dev/$dev"
    mount -o remount,bind,ro "$ROOT/dev/$dev"
  fi
done
if [ -n "$LAUNCHER" ]; then
  touch "$ROOT/agnes-seccomp"
  mount --bind "$LAUNCHER" "$ROOT/agnes-seccomp"
  mount -o remount,bind,ro "$ROOT/agnes-seccomp"
  exec chroot "$ROOT" /usr/bin/env -i \
    PATH=/tmp/bin:/opt/pyvenv/bin:/usr/local/bin:/usr/bin:/bin \
    HOME=/tmp TMPDIR=/tmp LD_LIBRARY_PATH=/usr/local/lib:/usr/local/lib64 \
    PYTHONPATH=/workspace CKNEXUS_SANDBOX=hardened_linux_namespace \
    /usr/bin/setpriv --no-new-privs --bounding-set=-all --inh-caps=-all --ambient-caps=-all \
    /bin/bash -c 'cd /workspace && exec /agnes-seccomp "$@"' _ "$@"
fi
exec chroot "$ROOT" /usr/bin/env -i \
  PATH=/tmp/bin:/opt/pyvenv/bin:/usr/local/bin:/usr/bin:/bin \
  HOME=/tmp \
  TMPDIR=/tmp \
  LD_LIBRARY_PATH=/usr/local/lib:/usr/local/lib64 \
  PYTHONPATH=/workspace \
  CKNEXUS_SANDBOX=linux_namespace \
  /bin/bash -c 'cd /workspace && exec "$@"' _ "$@"
"""


_GATED_LAUNCHER_SCRIPT = (
    "import os, select, sys\n"
    "if len(sys.argv) < 5:\n"
    "    raise SystemExit(70)\n"
    "try:\n"
    "    ready_fd = int(sys.argv[1])\n"
    "    gate_fd = int(sys.argv[2])\n"
    "    gate_timeout = float(sys.argv[3])\n"
    "except (ValueError, IndexError):\n"
    "    raise SystemExit(70)\n"
    "command = sys.argv[4:]\n"
    "if not command or not command[0] or not 0 < gate_timeout <= 300:\n"
    "    raise SystemExit(70)\n"
    "try:\n"
    "    os.write(ready_fd, b'1')\n"
    "except OSError:\n"
    "    raise SystemExit(70)\n"
    "finally:\n"
    "    try:\n"
    "        os.close(ready_fd)\n"
    "    except OSError:\n"
    "        pass\n"
    "try:\n"
    "    readable, _, _ = select.select([gate_fd], [], [], gate_timeout)\n"
    "    token = os.read(gate_fd, 1) if readable else b''\n"
    "except (OSError, ValueError):\n"
    "    token = b''\n"
    "finally:\n"
    "    try:\n"
    "        os.close(gate_fd)\n"
    "    except OSError:\n"
    "        pass\n"
    "if token != b'1':\n"
    "    raise SystemExit(70)\n"
    "allowed_env = ('PATH', 'HOME', 'TMPDIR', 'PYTHONPATH', 'CKNEXUS_SANDBOX', "
    "'LANG', 'LC_ALL', 'LC_CTYPE', 'TZ')\n"
    "child_env = {key: os.environ[key] for key in allowed_env if key in os.environ}\n"
    "child_env.setdefault('PATH', '/usr/bin:/bin')\n"
    "os.execvpe(command[0], command, child_env)\n"
)

class LinuxNamespaceRunner:
    """Linux user/mount/PID/network namespace + chroot development sandbox.

    It provides real filesystem-root and network namespace separation on supported
    Linux hosts, but remains `production_safe=False` until a hardened backend adds
    seccomp/cgroup enforcement and passes staging evidence.
    """

    backend_name = "linux_namespace_chroot"
    production_safe = False

    def __init__(self, policy: SandboxPolicy) -> None:
        self.policy = policy
        self.unshare = shutil.which("unshare")
        if self.policy.require_namespace and not self.unshare:
            raise RuntimeError("unshare_not_available")

    async def health(self) -> dict[str, object]:
        if not self.unshare:
            return {"ready": False, "backend": self.backend_name, "reason": "unshare_not_available"}

        # Probe the same namespace, process limit, mount, chroot and exec path used by
        # run(). A bare unshare /bin/true can pass even when NPROC prevents shell forks
        # or the mount/chroot setup is unavailable.
        self.policy.base_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="agnes-health-", dir=self.policy.base_dir
        ) as temporary:
            probe_root = Path(temporary) / "root"
            probe_workspace = Path(temporary) / "workspace"
            probe_root.mkdir()
            probe_workspace.mkdir()
            args = [
                self.unshare,
                "-Urmpn",
                "--fork",
                "/bin/bash",
                "-c",
                _SETUP_SCRIPT,
                "_",
                str(probe_root),
                str(probe_workspace),
                str(self.policy.max_processes),
                "",
                "/usr/bin/true",
            ]
            proc = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
                start_new_session=True,
            )
            try:
                _, stderr = await asyncio.wait_for(proc.communicate(), timeout=5)
            except TimeoutError:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
                await proc.wait()
                return {
                    "ready": False,
                    "backend": self.backend_name,
                    "production_safe": self.production_safe,
                    "reason": "sandbox_health_probe_timed_out",
                }

        ready = proc.returncode == 0
        return {
            "ready": ready,
            "backend": self.backend_name,
            "network": "isolated_namespace" if ready else "unverified",
            "filesystem": "chroot_with_read_only_system_binds" if ready else "unverified",
            "production_safe": self.production_safe,
            "reason": None if ready else stderr.decode(errors="replace")[:1000],
        }

    def _resolve_executable(self, command: tuple[str, ...]) -> tuple[str, ...]:
        allowed_roots = ("/usr/", "/bin/", "/opt/", "/usr/local/")

        def trusted_system_executable(candidate: str | None) -> str | None:
            if not candidate:
                return None
            try:
                resolved = str(Path(candidate).resolve(strict=True))
            except (OSError, RuntimeError):
                return None
            if not resolved.startswith(allowed_roots):
                return None
            if not Path(resolved).is_file() or not os.access(resolved, os.X_OK):
                return None
            return resolved

        executable = trusted_system_executable(shutil.which(command[0]))
        # A virtualenv executable can be lexically under /opt while its symlink target
        # lives under /root/.local/share/uv. That target is absent inside the chroot and
        # is not a trusted system interpreter. Fall back only for the literal python alias.
        if executable is None and command[0] == "python":
            executable = next(
                (
                    resolved
                    for candidate in (
                        "/opt/pyvenv/bin/python",
                        "/usr/local/bin/python3",
                        "/usr/bin/python3",
                        "/bin/python3",
                    )
                    if (resolved := trusted_system_executable(candidate)) is not None
                ),
                None,
            )
        if executable is None:
            raise SandboxViolation(f"command_unavailable:{command[0]}")
        return (executable, *command[1:])

    def _launcher_path(self) -> str:
        return ""

    async def _after_process_start(self, pid: int, execution_id: str) -> None:
        return None

    async def _after_process_finish(self, execution_id: str) -> None:
        return None

    def _limits(self) -> None:
        resource.setrlimit(
            resource.RLIMIT_CPU, (self.policy.cpu_seconds, self.policy.cpu_seconds + 1)
        )
        resource.setrlimit(resource.RLIMIT_AS, (self.policy.memory_bytes, self.policy.memory_bytes))
        resource.setrlimit(
            resource.RLIMIT_FSIZE, (self.policy.max_file_bytes, self.policy.max_file_bytes)
        )
        resource.setrlimit(
            resource.RLIMIT_NOFILE, (self.policy.max_open_files, self.policy.max_open_files)
        )

    async def run(
        self,
        *,
        workspace: Path,
        execution_id: str,
        command: list[str] | tuple[str, ...],
        timeout_seconds: int,
    ) -> SandboxCommandResult:
        validated = CommandGuard.validate(command)
        resolved = self._resolve_executable(validated)
        if not workspace.is_dir():
            raise SandboxViolation("workspace_missing")
        runtime_parent = self.policy.base_dir / "runtime"
        runtime_parent.mkdir(parents=True, exist_ok=True)
        rootfs = Path(tempfile.mkdtemp(prefix=f"{execution_id}-", dir=runtime_parent)) / "root"
        rootfs.mkdir(parents=True, exist_ok=True)
        args = [
            self.unshare or "unshare",
            "-Urmpn",
            "--fork",
            "/bin/bash",
            "-c",
            _SETUP_SCRIPT,
            "_",
            str(rootfs),
            str(workspace.resolve()),
            str(self.policy.max_processes),
            self._launcher_path(),
            *resolved,
        ]
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            start_new_session=True,
            preexec_fn=self._limits,
        )
        await self._after_process_start(proc.pid, execution_id)
        output_limited = False

        async def read_limited(stream: asyncio.StreamReader | None) -> bytes:
            nonlocal output_limited
            if stream is None:
                return b""
            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = await stream.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > self.policy.max_output_bytes:
                    output_limited = True
                    remaining = max(0, self.policy.max_output_bytes - (total - len(chunk)))
                    if remaining:
                        chunks.append(chunk[:remaining])
                    self._kill_group(proc.pid, signal.SIGTERM)
                    break
                chunks.append(chunk)
            return b"".join(chunks)

        stdout_task = asyncio.create_task(read_limited(proc.stdout))
        stderr_task = asyncio.create_task(read_limited(proc.stderr))
        timed_out = False
        try:
            await asyncio.wait_for(proc.wait(), timeout=timeout_seconds)
        except TimeoutError:
            timed_out = True
            self._kill_group(proc.pid, signal.SIGTERM)
            try:
                await asyncio.wait_for(proc.wait(), timeout=self.policy.kill_grace_seconds)
            except TimeoutError:
                self._kill_group(proc.pid, signal.SIGKILL)
                await proc.wait()
        finally:
            stdout, stderr = await asyncio.gather(stdout_task, stderr_task)
            await self._after_process_finish(execution_id)
            shutil.rmtree(rootfs.parent, ignore_errors=True)

        return SandboxCommandResult(
            returncode=proc.returncode if proc.returncode is not None else -signal.SIGKILL,
            stdout=stdout.decode("utf-8", errors="replace"),
            stderr=stderr.decode("utf-8", errors="replace"),
            timed_out=timed_out,
            output_limited=output_limited,
        )

    @staticmethod
    def _kill_group(pid: int, sig: signal.Signals) -> None:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(pid, sig)