"""Read-only scanner for pluggable capability packs under ``packs/``.

A pack is an external contribution bundled behind a ``pack.json`` manifest
(schemas/pack.schema.json). Scanning never grants credentials, execution
rights, write activation, or CK-NEXUS authority to a pack — the same rule as
the capability catalog. Packs ship ``quarantined: true`` and can only be
lifted by the phase-2/3 review (license, checksum, permission, tests).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from creator_app.capability_fabric.catalog import (
    ArtifactClass,
    ArtifactStatus,
    CapabilityArtifact,
)

PACK_ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
SPEC_RE = re.compile(r"^(>=|==)?(\d+)\.(\d+)\.(\d+)$")
COMMIT_RE = re.compile(r"^[0-9a-f]{7,40}$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
SOURCE_KEYS = ("repo", "commit", "license")

PROVIDE_KINDS = ("connectors", "skills", "agents", "workflows")
MANIFEST_KEYS = ("id", "version", "source", "provides", "requires", "risk", "quarantined")
REQUIRE_KEYS = ("ck_nexus", "bus")


class PackManifestError(ValueError):
    """A pack.json manifest is missing or malformed."""


@dataclass(frozen=True)
class PackSource:
    repo: str
    commit: str
    license: str


@dataclass(frozen=True)
class PackManifest:
    id: str
    version: str
    source: PackSource
    provides: dict[str, list[str]]
    requires: dict[str, str]
    risk: str
    quarantined: bool

    @classmethod
    def from_mapping(cls, raw: Any, *, origin: Path | None = None) -> PackManifest:
        if not isinstance(raw, dict):
            raise PackManifestError(f"{origin}: pack.json must be a JSON object")
        unknown = set(raw) - set(MANIFEST_KEYS)
        if unknown:
            raise PackManifestError(
                f"{origin}: unsupported pack.json keys {sorted(unknown)}"
            )

        def need(key: str, expected: type, where: str = "") -> Any:
            holder = raw if not where else raw.get(where)
            label = f"{origin}: {where + '.' if where else ''}{key}"
            if not isinstance(holder, dict) or key not in holder:
                raise PackManifestError(f"{label} is missing")
            value = holder[key]
            if not isinstance(value, expected) or (
                expected is not bool and isinstance(value, bool)
            ):
                raise PackManifestError(f"{label} has the wrong type")
            return value

        pack_id = need("id", str)
        if not PACK_ID_RE.match(pack_id):
            raise PackManifestError(f"{origin}: pack id {pack_id!r} is not kebab-case")

        version = need("version", str)
        if not VERSION_RE.match(version):
            raise PackManifestError(f"{origin}: version {version!r} is not semver")

        repo = need("repo", str, "source")
        commit = need("commit", str, "source")
        license_name = need("license", str, "source")
        source_raw = raw["source"]
        unknown_source = set(source_raw) - set(SOURCE_KEYS)
        if unknown_source:
            raise PackManifestError(
                f"{origin}: unsupported source keys {sorted(unknown_source)}"
            )
        if not REPO_RE.fullmatch(repo):
            raise PackManifestError(f"{origin}: source.repo must be owner/repository")
        if not COMMIT_RE.fullmatch(commit):
            raise PackManifestError(f"{origin}: source.commit is not a git SHA")
        if not license_name.strip():
            raise PackManifestError(f"{origin}: source.license must be declared")

        provides_raw = need("provides", dict)
        unknown_provides = set(provides_raw) - set(PROVIDE_KINDS)
        if unknown_provides:
            raise PackManifestError(
                f"{origin}: unsupported provides keys {sorted(unknown_provides)}"
            )

        provides: dict[str, list[str]] = {}
        for kind in PROVIDE_KINDS:
            items = need(kind, list, "provides")
            if any(not isinstance(i, str) or not i.strip() for i in items):
                raise PackManifestError(f"{origin}: provides.{kind} has an empty entry")
            provides[kind] = items

        requires_ck = need("ck_nexus", str, "requires")
        requires_raw = raw["requires"]
        unknown_requires = set(requires_raw) - set(REQUIRE_KEYS)
        if unknown_requires:
            raise PackManifestError(
                f"{origin}: unsupported requires keys {sorted(unknown_requires)}"
            )
        requires = {"ck_nexus": requires_ck}
        bus = requires_raw.get("bus")
        if bus is not None:
            if not isinstance(bus, str):
                raise PackManifestError(f"{origin}: requires.bus must be a string")
            requires["bus"] = bus
        for name, spec in requires.items():
            if not SPEC_RE.match(spec.strip()):
                raise PackManifestError(
                    f"{origin}: requires.{name} {spec!r} is not >=X.Y.Z or ==X.Y.Z"
                )

        risk = need("risk", str)
        if risk not in ("low", "medium", "high"):
            raise PackManifestError(f"{origin}: risk {risk!r} is not low/medium/high")

        quarantined = need("quarantined", bool)
        return cls(
            id=pack_id,
            version=version,
            source=PackSource(repo=repo, commit=commit, license=license_name),
            provides=provides,
            requires=requires,
            risk=risk,
            quarantined=quarantined,
        )

    @classmethod
    def from_file(cls, path: Path) -> PackManifest:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise PackManifestError(f"{path}: invalid JSON ({exc})") from exc
        return cls.from_mapping(raw, origin=path)


@dataclass(frozen=True)
class PackScanResult:
    manifest: PackManifest
    directory: Path
    requires_satisfied: bool
    missing_requires: tuple[str, ...] = field(default_factory=tuple)

    @property
    def blocked(self) -> bool:
        return self.manifest.quarantined or not self.requires_satisfied


def _parse_spec(spec: str) -> tuple[str, tuple[int, int, int]]:
    match = SPEC_RE.match(spec.strip())
    if not match:
        raise PackManifestError(f"unsupported version spec {spec!r}")
    op, major, minor, patch = match.groups()
    return op or ">=", (int(major), int(minor), int(patch))


def _satisfied(spec: str, current: tuple[int, int, int]) -> bool:
    op, want = _parse_spec(spec)
    if op == "==":
        return current == want
    return current >= want


class PackScanner:
    """Scans a packs/ root and reports manifests; performs no activation."""

    def __init__(self, runtime_version: str, bus_version: str | None = None) -> None:
        self._runtime = _parse_spec(runtime_version)[1]
        self._bus = _parse_spec(bus_version)[1] if bus_version else None

    def scan(self, packs_root: str | Path) -> list[PackScanResult]:
        packs_root = Path(packs_root)
        if not packs_root.is_dir():
            return []
        results: list[PackScanResult] = []
        for manifest_path in sorted(packs_root.glob("*/pack.json")):
            manifest = PackManifest.from_file(manifest_path)
            results.append(self._check(manifest, manifest_path.parent))
        return results

    def _check(self, manifest: PackManifest, directory: Path) -> PackScanResult:
        current: dict[str, tuple[int, int, int] | None] = {
            "ck_nexus": self._runtime,
            "bus": self._bus,
        }
        missing: list[str] = []
        for name, spec in manifest.requires.items():
            have = current.get(name)
            if have is None or not _satisfied(spec, have):
                missing.append(name)
        return PackScanResult(
            manifest=manifest,
            directory=directory,
            requires_satisfied=not missing,
            missing_requires=tuple(missing),
        )


def pack_to_artifact(result: PackScanResult) -> CapabilityArtifact:
    """Expose a scanned pack in the capability catalog as a read-only artifact."""
    manifest = result.manifest
    status = ArtifactStatus.BLOCKED if result.blocked else ArtifactStatus.PRESENT
    provides = [item for items in manifest.provides.values() for item in items]
    return CapabilityArtifact.from_mapping(
        {
            "id": manifest.id,
            "name": f"pack:{manifest.id}",
            "class": ArtifactClass.PLUGIN.value,
            "status": status.value,
            "integration_point": f"packs/{manifest.id}",
            "authority_scope": "NONE",
            "source_url": f"https://github.com/{manifest.source.repo}",
            "license": manifest.source.license,
            "capabilities": provides,
            "notes": f"pack v{manifest.version}; risk={manifest.risk}",
        }
    )
