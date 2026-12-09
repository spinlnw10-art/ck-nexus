"""Tests for the packs/ scanner: manifest contract and quarantine invariants."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from creator_app.capability_fabric import (
    ArtifactStatus,
    PackManifest,
    PackManifestError,
    PackScanner,
    pack_to_artifact,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKS_ROOT = REPO_ROOT / "packs"
SCHEMA_PATH = REPO_ROOT / "schemas" / "pack.schema.json"

PY_TYPES = {"object": dict, "array": list, "string": str, "boolean": bool}


def schema_errors(value, schema: dict, path: str = "$") -> list[str]:
    """Check the constraints pack.schema.json actually uses, without a jsonschema dep."""
    errors: list[str] = []
    expected = schema.get("type")
    if expected and not isinstance(value, PY_TYPES[expected]):
        return [f"{path}: expected {expected}"]
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} not in {schema['enum']}")
    if "pattern" in schema and not re.match(schema["pattern"], value):
        errors.append(f"{path}: {value!r} does not match {schema['pattern']}")
    if "minLength" in schema and len(value) < schema["minLength"]:
        errors.append(f"{path}: shorter than {schema['minLength']}")
    if isinstance(value, dict):
        errors += [f"{path}: missing {k}" for k in schema.get("required", []) if k not in value]
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            errors += [f"{path}: unexpected {k}" for k in value if k not in props]
        for key, sub in props.items():
            if key in value:
                errors += schema_errors(value[key], sub, f"{path}.{key}")
    if isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            errors += schema_errors(item, schema["items"], f"{path}[{index}]")
    return errors


def scan_real_packs() -> list:
    """Scan packs/ as the runtime really is in phase 1: 0.2.0 and no event bus yet."""
    return PackScanner("0.2.0").scan(PACKS_ROOT)


def test_repository_ships_the_two_quarantined_packs() -> None:
    results = {r.manifest.id: r for r in scan_real_packs()}
    assert set(results) == {"axis", "browser-guard"}
    assert all(r.manifest.quarantined for r in results.values())
    assert all(r.blocked for r in results.values())


def test_real_manifests_match_pack_schema_contract() -> None:
    for manifest_path in sorted(PACKS_ROOT.glob("*/pack.json")):
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert set(raw) == {
            "id",
            "version",
            "source",
            "provides",
            "requires",
            "risk",
            "quarantined",
        }
        assert set(raw["source"]) == {"repo", "commit", "license"}
        assert set(raw["provides"]) == {"connectors", "skills", "agents", "workflows"}


def test_real_manifests_validate_against_the_schema_file() -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    manifest_paths = sorted(PACKS_ROOT.glob("*/pack.json"))
    assert manifest_paths
    for manifest_path in manifest_paths:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert schema_errors(raw, schema) == [], manifest_path


def test_axis_is_blocked_until_the_event_bus_exists() -> None:
    (axis,) = [r for r in scan_real_packs() if r.manifest.id == "axis"]
    assert axis.manifest.requires["bus"] == ">=0.6.0"
    assert axis.missing_requires == ("bus",)
    assert axis.blocked


def test_quarantined_pack_maps_to_blocked_artifact_with_no_authority() -> None:
    (axis,) = [r for r in scan_real_packs() if r.manifest.id == "axis"]
    artifact = pack_to_artifact(axis)
    assert artifact.status is ArtifactStatus.BLOCKED
    assert artifact.authority_scope == "NONE"
    assert artifact.integration_point == "packs/axis"


def make_pack(tmp_path: Path, **overrides) -> dict:
    raw = {
        "id": "demo-pack",
        "version": "1.0.0",
        "source": {
            "repo": "owner/demo",
            "commit": "a" * 40,
            "license": "MIT",
        },
        "provides": {"connectors": [], "skills": [], "agents": [], "workflows": []},
        "requires": {"ck_nexus": ">=0.2.0"},
        "risk": "low",
        "quarantined": True,
    }
    raw.update(overrides)
    return raw


def write_pack(tmp_path: Path, raw: dict) -> Path:
    manifest_path = tmp_path / "packs" / raw["id"] / "pack.json"
    manifest_path.parent.mkdir(parents=True)
    manifest_path.write_text(json.dumps(raw), encoding="utf-8")
    return manifest_path


@pytest.mark.parametrize(
    "mutation",
    [
        {"quarantined": "yes"},
        {"risk": "critical"},
        {"id": "Bad_Id"},
        {"version": "1.0"},
        {"requires": {"ck_nexus": "~0.2.0"}},
        {"requires": {"ck_nexus": ">=0.2.0", "redis": ">=9.0.0"}},
        {"unexpected_key": True},
    ],
)
def test_invalid_manifests_are_rejected(tmp_path: Path, mutation: dict) -> None:
    raw = make_pack(tmp_path, **mutation)
    with pytest.raises(PackManifestError):
        PackManifest.from_mapping(raw, origin=Path("pack.json"))


def test_missing_license_is_rejected(tmp_path: Path) -> None:
    raw = make_pack(tmp_path)
    raw["source"]["license"] = " "
    with pytest.raises(PackManifestError, match="license"):
        PackManifest.from_mapping(raw, origin=Path("pack.json"))


@pytest.mark.parametrize(
    "section,mutation",
    [
        ("source", {"extra": "ignored-by-current-validator"}),
        ("source", {"repo": "https://example.org/project"}),
        ("provides", {"permissions": ["admin"]}),
    ],
)
def test_nested_manifest_properties_match_schema_contract(
    tmp_path: Path, section: str, mutation: dict
) -> None:
    raw = make_pack(tmp_path)
    raw[section].update(mutation)
    with pytest.raises(PackManifestError):
        PackManifest.from_mapping(raw, origin=Path("pack.json"))


def test_scanner_blocks_pack_when_runtime_is_older_than_requires(tmp_path: Path) -> None:
    write_pack(tmp_path, make_pack(tmp_path, requires={"ck_nexus": ">=0.3.0"}))
    blocked = PackScanner("0.2.0").scan(tmp_path / "packs")
    satisfied = PackScanner("0.3.0").scan(tmp_path / "packs")
    assert blocked[0].blocked and blocked[0].missing_requires == ("ck_nexus",)
    assert satisfied[0].blocked and not satisfied[0].missing_requires


def test_scanner_ignores_stray_files_and_dirs_without_manifest(tmp_path: Path) -> None:
    (tmp_path / "packs").mkdir()
    (tmp_path / "packs" / "not-a-pack").mkdir()
    (tmp_path / "packs" / "README.md").write_text("hello", encoding="utf-8")
    assert PackScanner("0.2.0").scan(tmp_path / "packs") == []


def test_missing_provides_is_rejected_as_manifest_error(tmp_path: Path) -> None:
    raw = make_pack(tmp_path)
    del raw["provides"]
    with pytest.raises(PackManifestError, match="provides is missing"):
        PackManifest.from_mapping(raw, origin=Path("pack.json"))


def test_null_provides_is_rejected_as_manifest_error(tmp_path: Path) -> None:
    raw = make_pack(tmp_path)
    raw["provides"] = None
    with pytest.raises(PackManifestError, match="provides has the wrong type"):
        PackManifest.from_mapping(raw, origin=Path("pack.json"))


def test_repo_slug_with_trailing_newline_is_rejected(tmp_path: Path) -> None:
    raw = make_pack(tmp_path)
    raw["source"]["repo"] = "owner/repo\n"
    with pytest.raises(PackManifestError, match="owner/repository"):
        PackManifest.from_mapping(raw, origin=Path("pack.json"))
