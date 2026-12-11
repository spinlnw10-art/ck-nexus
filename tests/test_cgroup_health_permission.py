import os
from pathlib import Path

from creator_app.agnes.execution.phase3 import hardening as h


def _layout(tmp_path, monkeypatch):
    base = tmp_path / "base"
    (base / "sub").mkdir(parents=True)
    (base / "sub" / "cgroup.controllers").write_text("cpu memory pids")
    (base / "sub" / "cgroup.subtree_control").write_text("cpu memory pids")
    out = tmp_path / "out"
    out.mkdir()
    evil = tmp_path / "base-evil"
    evil.mkdir()
    (base / "lnk").symlink_to(out)
    monkeypatch.setattr(h, "TRUSTED_CGROUP_BASE", os.path.realpath(str(base)))
    return base, out, evil


def test_trusted_root_stays_inside_base(tmp_path, monkeypatch):
    base, out, evil = _layout(tmp_path, monkeypatch)
    real_base = Path(os.path.realpath(str(base)))
    sub = Path(os.path.realpath(str(base / "sub")))
    assert h._trusted_cgroup_root(str(base)) == real_base
    assert h._trusted_cgroup_root(str(base / "sub")) == sub
    assert h._trusted_cgroup_root("", None, str(base / "sub")) == sub
    for bad in (str(out), str(evil), str(base / "lnk"), str(base / ".." / "out"), "/nonexistent/x"):
        assert h._trusted_cgroup_root(bad) == real_base


def test_delegated_writable_requires_trusted_base(tmp_path, monkeypatch):
    base, out, evil = _layout(tmp_path, monkeypatch)
    assert h._is_delegated_writable(base) is True
    assert h._is_delegated_writable(base / "sub") is True
    for bad in (out, evil, base / "lnk", base / "missing"):
        assert h._is_delegated_writable(bad) is False


def test_health_ready_on_a_delegated_root(tmp_path, monkeypatch):
    base, out, evil = _layout(tmp_path, monkeypatch)
    health = h.CgroupV2Manager(base / "sub").health()
    assert health["unified_v2"] is True
    assert health["delegated_writable"] is True
    assert health["ready"] is True


def test_cgroup_health_fails_closed_on_permission_denied(tmp_path, monkeypatch):
    base, out, evil = _layout(tmp_path, monkeypatch)
    manager = h.CgroupV2Manager(root=base / "sub")
    assert manager.health()["ready"] is True
    deny = os.path.realpath(str(base))
    real_stat = os.stat

    def denied_stat(path, *args, **kwargs):
        target = os.fspath(path)
        if target == deny or target.startswith(deny + os.sep):
            raise PermissionError(13, "cgroup metadata is not accessible", target)
        return real_stat(path, *args, **kwargs)

    with monkeypatch.context() as patched:
        patched.setattr(os, "stat", denied_stat)
        health = manager.health()
    assert health["unified_v2"] is False
    assert health["enabled_controllers"] == []
    assert health["delegated_writable"] is False
    assert health["ready"] is False


def test_only_subtree_probe_denied(tmp_path, monkeypatch):
    base, out, evil = _layout(tmp_path, monkeypatch)
    real_is_file = Path.is_file

    def selective(self, *args, **kwargs):
        if self.name == "cgroup.subtree_control":
            raise PermissionError(13, "denied")
        return real_is_file(self, *args, **kwargs)

    monkeypatch.setattr(Path, "is_file", selective)
    health = h.CgroupV2Manager(base / "sub").health()
    assert health["unified_v2"] is True
    assert health["enabled_controllers"] == []
    assert health["ready"] is False
