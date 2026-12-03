from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from creator_app.agnes.execution.sandbox import SandboxViolation
from creator_app.brain.workspace_worker import WorkspaceCodeWorker
from creator_app.provider_router import ProviderKind, ProviderSelection


class InProcessTestRunner:
    backend_name = "test_in_process"

    async def run(self, *, workspace, execution_id, command, timeout_seconds):
        args = [
            str(workspace / value.removeprefix("/workspace/"))
            if value.startswith("/workspace/")
            else value
            for value in command
        ]
        if args[0] == "python":
            args[0] = sys.executable
        try:
            result = subprocess.run(
                args,
                cwd=workspace,
                capture_output=True,
                text=True,
                check=False,
                timeout=timeout_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            return type(
                "SandboxResult",
                (),
                {
                    "returncode": -1,
                    "stdout": exc.stdout or "",
                    "stderr": exc.stderr or "",
                    "timed_out": True,
                    "output_limited": False,
                },
            )()
        return type(
            "SandboxResult",
            (),
            {
                "returncode": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "timed_out": False,
                "output_limited": False,
            },
        )()


def _worker(root, provider, workspace_root):
    return WorkspaceCodeWorker(
        repository_root=root,
        provider_router=provider,
        workspace_root=workspace_root,
        sandbox_runner=InProcessTestRunner(),
    )


class FakeProviderRouter:
    def __init__(self, output: str | list[str]):
        self.outputs = [output] if isinstance(output, str) else list(output)
        self.prompts: list[str] = []

    async def route(self, prompt: str, *, required_capabilities=()):
        self.prompts.append(prompt)
        assert set(required_capabilities) == {"text", "local"}
        output = self.outputs[min(len(self.prompts) - 1, len(self.outputs) - 1)]
        return ProviderSelection("ollama", ProviderKind.LOCAL, output, 1, False)


def _git_repo(tmp_path: Path) -> tuple[Path, str]:
    root = tmp_path / "repo"
    (root / "src").mkdir(parents=True)
    (root / "src" / "demo.py").write_text("VALUE = 1\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(
        ["git", "-C", str(root), "config", "user.email", "probe@example.invalid"], check=True
    )
    subprocess.run(["git", "-C", str(root), "config", "user.name", "Probe"], check=True)
    subprocess.run(["git", "-C", str(root), "add", "src/demo.py"], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-qm", "baseline"], check=True)
    sha = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    return root, sha


@pytest.mark.asyncio
async def test_local_patch_is_applied_only_inside_allowlisted_workspace(tmp_path):
    root, baseline = _git_repo(tmp_path)
    patch = "--- a/src/demo.py\n+++ b/src/demo.py\n@@ -1 +1 @@\n-VALUE = 1\n+VALUE = 2\n"
    provider = FakeProviderRouter(patch)
    worker = _worker(root, provider, tmp_path / "sandbox")
    candidate = await worker.implement(
        task="Change VALUE from 1 to 2",
        analysis={"finding": "one-line constant update"},
        allowlist_paths=["src/**"],
        job_id="job-test",
        attempt=1,
        source_sha=baseline,
    )
    verified = await worker.verify_candidate(candidate, ["src/**"])
    scanned = worker.security_scan(candidate, ["src/**"])
    assert candidate["candidate_status"] == "UNVERIFIED_CANDIDATE"
    assert candidate["changed_paths"] == ["src/demo.py"]
    assert candidate["syntax_check"]["state"] == "PASSED"
    assert candidate["repository_mutation_performed"] is False
    assert (root / "src/demo.py").read_text(encoding="utf-8") == "VALUE = 1\n"
    assert (Path(candidate["workspace_path"]) / "src/demo.py").read_text(
        encoding="utf-8"
    ) == "VALUE = 2\n"
    assert verified["verification"] == "PASSED"
    assert scanned["security_scan"] == "PASSED"
    assert "one-line constant update" in provider.prompts[0]


def test_normalize_patch_repairs_bare_paths_and_hunk_counts():
    fence = chr(96) * 3
    output = (
        fence + "diff\n"
        "diff --git src/demo.py src/demo.py\n"
        "index 1234567..89abcdef 100644\n"
        "--- src/demo.py\n"
        "+++ src/demo.py\n"
        "@@ -1,3 +1,3 @@\n"
        "-VALUE = 1\n"
        "+VALUE = 2\n" + fence + "\n"
    )
    normalized = WorkspaceCodeWorker._normalize_patch(output)
    assert "--- a/src/demo.py\n" in normalized
    assert "+++ b/src/demo.py\n" in normalized
    assert "@@ -1,1 +1,1 @@" in normalized


@pytest.mark.asyncio
async def test_invalid_unified_diff_gets_one_bounded_format_repair(tmp_path):
    root, baseline = _git_repo(tmp_path)
    malformed = "--- a/src/missing.py\\n+++ b/src/missing.py\\n@@ -1 +1 @@\\n-OLD = 1\\n+NEW = 2\\n"
    valid = "--- a/src/demo.py\n+++ b/src/demo.py\n@@ -1 +1 @@\n-VALUE = 1\n+VALUE = 2\n"
    provider = FakeProviderRouter([malformed, valid])
    worker = _worker(root, provider, tmp_path / "sandbox")
    candidate = await worker.implement(
        task="Change VALUE from 1 to 2",
        analysis={},
        allowlist_paths=["src/**"],
        job_id="bounded-patch-repair",
        attempt=1,
        source_sha=baseline,
    )
    assert len(provider.prompts) == 2
    assert "PATCH REPAIR REQUIRED" in provider.prompts[1]
    assert candidate["changed_paths"] == ["src/demo.py"]
    assert (Path(candidate["workspace_path"]) / "src/demo.py").read_text(
        encoding="utf-8"
    ) == "VALUE = 2\n"


@pytest.mark.asyncio
async def test_model_patch_outside_allowlist_is_rejected_and_workspace_discarded(tmp_path):
    root, baseline = _git_repo(tmp_path)
    patch = "--- a/README.md\n+++ b/README.md\n@@ -0,0 +1 @@\n+unauthorized\n"
    worker = _worker(root, FakeProviderRouter(patch), tmp_path / "sandbox")
    with pytest.raises(SandboxViolation, match="patch_path_not_allowlisted"):
        await worker.implement(
            task="Touch README",
            analysis={},
            allowlist_paths=["src/**"],
            job_id="job-denied",
            attempt=1,
            source_sha=baseline,
        )
    assert (root / "src/demo.py").read_text(encoding="utf-8") == "VALUE = 1\n"
    assert not list((tmp_path / "sandbox" / "workspaces").glob("brain-*"))


def test_allowlist_rejects_root_wildcards_and_internal_workspace_paths():
    with pytest.raises(ValueError, match="too broad or unsafe"):
        WorkspaceCodeWorker._validate_allowlist(["**/*.py"])
    with pytest.raises(ValueError, match="specific repository directory"):
        WorkspaceCodeWorker._validate_allowlist(["*.py"])
    with pytest.raises(ValueError, match="internal .agnes"):
        WorkspaceCodeWorker._validate_allowlist([".agnes/**"])


@pytest.mark.asyncio
async def test_source_context_with_secret_pattern_is_not_sent_to_local_model(tmp_path):
    root, _ = _git_repo(tmp_path)
    (root / "src/demo.py").write_text(
        "TOKEN = '" + "ghp_" + "abcdefghijklmnopqrstuvwxyz123456" + "'\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "-C", str(root), "add", "src/demo.py"], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-qm", "secret probe"], check=True)
    baseline = subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
    ).strip()
    provider = FakeProviderRouter(
        "--- a/src/demo.py\n+++ b/src/demo.py\n@@ -1 +1 @@\n-TOKEN = 'x'\n+TOKEN = 'y'\n"
    )
    worker = _worker(root, provider, tmp_path / "sandbox")
    with pytest.raises(SandboxViolation, match="secret_pattern_in_source_context"):
        await worker.implement(
            task="change token",
            analysis={},
            allowlist_paths=["src/**"],
            job_id="secret-job",
            attempt=1,
            source_sha=baseline,
        )
    assert provider.prompts == []


@pytest.mark.asyncio
async def test_compile_check_rejects_future_import_moved_below_generated_code(tmp_path):
    root = tmp_path / "future-repo"
    (root / "src").mkdir(parents=True)
    (root / "src" / "future_demo.py").write_text(
        "from __future__ import annotations\nVALUE = 1\n", encoding="utf-8"
    )
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(
        ["git", "-C", str(root), "config", "user.email", "probe@example.invalid"], check=True
    )
    subprocess.run(["git", "-C", str(root), "config", "user.name", "Probe"], check=True)
    subprocess.run(["git", "-C", str(root), "add", "src/future_demo.py"], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-qm", "baseline"], check=True)
    baseline = subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
    ).strip()
    patch = (
        "--- a/src/future_demo.py\n"
        "+++ b/src/future_demo.py\n"
        "@@ -1,2 +1,3 @@\n"
        "+WORKSPACE_CANARY = isolated\n"
        " from __future__ import annotations\n"
        " VALUE = 1\n"
    )
    worker = _worker(root, FakeProviderRouter(patch), tmp_path / "sandbox")
    with pytest.raises(SandboxViolation, match="workspace_syntax_check_failed"):
        await worker.implement(
            task="insert a constant before imports",
            analysis={},
            allowlist_paths=["src/**"],
            job_id="future-import-job",
            attempt=1,
            source_sha=baseline,
        )
    assert not list((tmp_path / "sandbox" / "workspaces").glob("brain-*"))
