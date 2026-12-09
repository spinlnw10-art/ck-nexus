from __future__ import annotations

from pathlib import Path

import pytest

from creator_app.capability_fabric.catalog import ArtifactClass, ArtifactStatus
from creator_app.capability_fabric.skill_port import (
    SkillFrontmatterError,
    parse_skill_markdown,
    port_directory,
    to_artifact,
)

SAMPLE = """---
name: audit
description: >
  Inspect audit trails and governance compliance. Use when the user runs
  /audit or asks for pipeline evidence.
argument-hint: "[scope]"
user-invocable: true
---

# SoloCorp `/audit`

Inspect audit evidence for a scope.
"""


def test_parses_frontmatter_and_body() -> None:
    doc = parse_skill_markdown(SAMPLE)
    assert doc.name == "audit"
    assert doc.description.startswith("Inspect audit trails")
    assert doc.argument_hint == "[scope]"
    assert doc.user_invocable is True
    assert doc.body.startswith("# SoloCorp")


def test_folded_description_joins_lines() -> None:
    assert "\n" not in parse_skill_markdown(SAMPLE).description


def test_user_invocable_false() -> None:
    text = SAMPLE.replace("user-invocable: true", "user-invocable: false")
    assert parse_skill_markdown(text).user_invocable is False


def test_missing_frontmatter_is_rejected() -> None:
    with pytest.raises(SkillFrontmatterError, match="frontmatter fence"):
        parse_skill_markdown("# just a heading\n")


def test_unclosed_frontmatter_is_rejected() -> None:
    with pytest.raises(SkillFrontmatterError, match="never closed"):
        parse_skill_markdown("---\nname: audit\n")


@pytest.mark.parametrize("name", ["Audit", "has space", "", "-leading"])
def test_bad_skill_names_are_rejected(name: str) -> None:
    text = SAMPLE.replace("name: audit", f"name: {name}")
    with pytest.raises(SkillFrontmatterError, match="not a slug"):
        parse_skill_markdown(text)


def test_short_description_is_rejected() -> None:
    text = """---
name: audit
description: audit
---
body
"""
    with pytest.raises(SkillFrontmatterError, match="no usable description"):
        parse_skill_markdown(text)


def test_namespaced_skill_name_is_slugified() -> None:
    text = SAMPLE.replace("name: audit", "name: @axis/ceo/sprint-plan")
    assert parse_skill_markdown(text).name == "axis-ceo-sprint-plan"


def test_artifact_carries_license_source_and_no_authority() -> None:
    doc = parse_skill_markdown(SAMPLE)
    artifact = to_artifact(
        doc,
        source_url="https://github.com/spinlnw10-art/Lab-solocorp-os2.4",
        commit="2511130e",
        license="MIT",
    )
    assert artifact.artifact_id == "skill/audit"
    assert artifact.artifact_class is ArtifactClass.SKILL
    assert artifact.status is ArtifactStatus.PRESENT
    assert artifact.authority_scope == "NONE"
    assert artifact.license == "MIT"
    assert "2511130e" in (artifact.source_url or "")


def _write_skill(root: Path, folder: str, name: str) -> None:
    path = root / folder / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(SAMPLE.replace("name: audit", f"name: {name}"), encoding="utf-8")


def test_port_directory_is_order_independent(tmp_path: Path) -> None:
    _write_skill(tmp_path, "b", "beta")
    _write_skill(tmp_path, "a", "alpha")
    kwargs = {"source_url": "https://example.invalid/x", "commit": "abc123", "license": "MIT"}
    first = port_directory(tmp_path, **kwargs)
    second = port_directory(tmp_path, **kwargs)
    assert [a.name for a in first] == ["alpha", "beta"]
    assert [a.name for a in first] == [a.name for a in second]


def test_port_directory_rejects_duplicate_names(tmp_path: Path) -> None:
    _write_skill(tmp_path, "one", "dup")
    _write_skill(tmp_path, "two", "dup")
    with pytest.raises(SkillFrontmatterError, match="duplicate skill name"):
        port_directory(
            tmp_path,
            source_url="https://example.invalid/x",
            commit="abc123",
            license="MIT",
        )


def test_port_directory_missing_root(tmp_path: Path) -> None:
    with pytest.raises(SkillFrontmatterError, match="not a directory"):
        port_directory(tmp_path / "nope", source_url="u", commit="c", license="MIT")
