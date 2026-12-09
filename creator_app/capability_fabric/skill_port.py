"""Port a foreign skill directory into CK-NEXUS catalog artifacts.

Phase 2 of the consolidation moves skill definitions out of another repository.
Those files are Markdown with a YAML frontmatter block, and the only safe way to
move them is mechanically: parse, validate, and refuse anything ambiguous. A
skill that arrives with a missing name or an empty description is a skill whose
identity is unknowable, so it is rejected rather than guessed at.

Two dialects exist upstream and both are supported explicitly:
  * harness skills:     name + description
  * internal MCP skills: id + owner + scope + trigger, title in the body

Every ported skill is MIT-licensed upstream, is recorded with its source commit,
and lands with authority scope NONE: appearing in the catalog never grants the
right to run it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from creator_app.capability_fabric.catalog import (
    ArtifactClass,
    ArtifactStatus,
    CapabilityArtifact,
)

__all__ = [
    "SkillDocument",
    "SkillFrontmatterError",
    "parse_skill_markdown",
    "port_directory",
    "to_artifact",
]

_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_FENCE = "---"
_MIN_DESCRIPTION = 10


class SkillFrontmatterError(ValueError):
    """The skill file cannot be ported without guessing."""


@dataclass(frozen=True, slots=True)
class SkillDocument:
    name: str
    description: str
    body: str
    argument_hint: str = ""
    user_invocable: bool = True
    owner: str = ""
    trigger: str = ""


def _split_frontmatter(text: str) -> tuple[str, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != _FENCE:
        raise SkillFrontmatterError("file does not start with a frontmatter fence")
    for index in range(1, len(lines)):
        if lines[index].strip() == _FENCE:
            return "\n".join(lines[1:index]), "\n".join(lines[index + 1 :])
    raise SkillFrontmatterError("frontmatter fence is never closed")


def _parse_block(frontmatter: str) -> dict[str, Any]:
    values: dict[str, Any] = {}
    key: str | None = None
    folded: list[str] = []

    def flush() -> None:
        nonlocal key, folded
        if key is not None:
            values[key] = " ".join(part.strip() for part in folded if part.strip())
        key, folded = None, []

    for raw in frontmatter.splitlines():
        if not raw.strip():
            continue
        if raw[:1] in " \t" and key is not None:
            folded.append(raw)
            continue
        flush()
        if ":" not in raw:
            raise SkillFrontmatterError(f"frontmatter line is not a key/value pair: {raw!r}")
        field, _, rest = raw.partition(":")
        key = field.strip()
        rest = rest.strip()
        if rest in (">", "|", ">-", "|-"):
            folded = []
        elif rest:
            values[key] = rest.strip("'\"")
            key, folded = None, []
    flush()
    return values


def _first_heading(body: str) -> str:
    for line in body.splitlines():
        text = line.strip().lstrip("#").strip()
        if text:
            return text
    return ""


def _catalog_name(raw: str) -> str:
    """Map an explicitly namespaced name onto a catalog slug; leave others alone.

    `@axis/ceo/sprint-plan` carries its department in the path, so it is reduced
    to `axis-ceo-sprint-plan`. Anything else must already be a clean slug --
    silently repairing e.g. `Audit Team` would hide a broken manifest.
    """
    text = raw.strip()
    if text.startswith("@") and "/" in text:
        return re.sub(r"[^a-z0-9]+", "-", text.lower().lstrip("@")).strip("-")
    return text


def parse_skill_markdown(text: str) -> SkillDocument:
    frontmatter, body = _split_frontmatter(text)
    values = _parse_block(frontmatter)

    name = _catalog_name(str(values.get("name") or values.get("id") or ""))
    if not _NAME.match(name):
        raise SkillFrontmatterError(f"skill name is missing or not a slug: {name!r}")

    description = str(values.get("description") or "").strip()
    if len(description) < _MIN_DESCRIPTION:
        description = _first_heading(body)
    if len(description) < _MIN_DESCRIPTION:
        raise SkillFrontmatterError(f"skill {name!r} has no usable description")

    invocable = values.get("user-invocable", "true")
    return SkillDocument(
        name=name,
        description=description,
        body=body.strip(),
        argument_hint=str(values.get("argument-hint") or "").strip(),
        user_invocable=str(invocable).strip().lower() != "false",
        owner=str(values.get("owner") or "").strip(),
        trigger=str(values.get("trigger") or "").strip(),
    )


def to_artifact(
    document: SkillDocument,
    *,
    source_url: str,
    commit: str,
    license: str,
) -> CapabilityArtifact:
    capabilities = ["skill"]
    if document.trigger:
        capabilities.extend(part.strip() for part in document.trigger.split(",") if part.strip())
    notes = document.description
    if document.owner:
        notes = f"[owner={document.owner}] {notes}"
    return CapabilityArtifact(
        artifact_id=f"skill/{document.name}",
        name=document.name,
        artifact_class=ArtifactClass.SKILL,
        status=ArtifactStatus.PRESENT,
        integration_point="capability_fabric.skills",
        authority_scope="NONE",
        license=license,
        source_url=f"{source_url}/blob/{commit}",
        capabilities=tuple(capabilities),
        notes=notes,
    )


def port_directory(
    root: str | Path,
    *,
    source_url: str,
    commit: str,
    license: str,
    pattern: str = "SKILL.md",
) -> list[CapabilityArtifact]:
    """Port every matching skill under root; deterministic order, no duplicates."""
    base = Path(root)
    if not base.is_dir():
        raise SkillFrontmatterError(f"skill root is not a directory: {base}")
    artifacts: list[CapabilityArtifact] = []
    seen: dict[str, Path] = {}
    for path in sorted(base.rglob(pattern)):
        if not path.is_file():
            continue
        document = parse_skill_markdown(path.read_text(encoding="utf-8"))
        if document.name in seen:
            raise SkillFrontmatterError(
                f"duplicate skill name {document.name!r}: {seen[document.name]} and {path}"
            )
        seen[document.name] = path
        artifacts.append(
            to_artifact(document, source_url=source_url, commit=commit, license=license)
        )
    return artifacts
