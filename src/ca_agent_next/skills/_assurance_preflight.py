"""SR-004 D1b-1: non-activatable published-Skill/Compiler /2 preflight seam.

The existing SkillImporter and its transitive dependency closure MUST stay
Compiler-free. This private composition module calls the existing Importer and
the frozen /2 structural reader *from outside* either module. A successful
preflight does not establish publisher/owner identity, a typed when Program,
or permission to invoke business capabilities.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ._compiler2_artifact import (
    Compiler2ArtifactLayout,
    Compiler2LayoutError,
    Compiler2SkillLayout,
    load_compiler2_layout,
)
from .importer import PackageSnapshot, SkillImporter

__all__ = ["AssuranceArtifactPreflight", "AssurancePreflightError", "preflight_compiler2_artifact"]


class AssurancePreflightError(ValueError):
    """Error of the private preflight composition, not a Compiler wire code."""

    def __init__(self, code: str, *, artifact_code: str | None = None) -> None:
        self.code = code
        self.artifact_code = artifact_code
        super().__init__(code)


@dataclass(frozen=True)
class AssuranceArtifactPreflight:
    """Not a SkillImportCandidate; Catalog must reject it before activation."""

    skill_id: str
    description: str
    source_snapshot: PackageSnapshot
    compiled_skill: Compiler2SkillLayout
    artifact_layout: Compiler2ArtifactLayout


def preflight_compiler2_artifact(
    root: str | Path,
    *,
    manifest_bytes: bytes,
    output_files: Mapping[str, bytes],
    official_manifest_schema: Mapping[str, Any],
) -> AssuranceArtifactPreflight:
    """Pair a packaged SKILL.md and Compiler /2 structural layout by Skill ID.

    The single-Skill root is validated by the existing Importer and is separate
    from the Compiler artifact files. This operation deliberately *does not*
    return the Importer's SKILL.md-only candidate: publishing association,
    complete fixed dependency closure and typed when are NOT checked here, and
    must not be silently replaced with an unbound no-Assurance candidate.

    The caller-supplied Schema is not by itself proof of official publication;
    only the later formal release/publisher consumer may promote a candidate.
    """
    source = SkillImporter.import_package(root)
    try:
        layout = load_compiler2_layout(
            manifest_bytes,
            output_files,
            official_manifest_schema=official_manifest_schema,
        )
    except Compiler2LayoutError as exc:
        raise AssurancePreflightError(
            "ARTIFACT_LAYOUT_INVALID", artifact_code=exc.code
        ) from exc
    except Exception as exc:  # noqa: BLE001 - a seam must never leak raw defects
        # The layout reader already fails closed; this guards the composition
        # seam itself so a future reader regression stays a controlled rejection
        # instead of escaping the preflight API.
        raise AssurancePreflightError(
            "ARTIFACT_LAYOUT_INVALID",
            artifact_code=f"LAYOUT_READER_{type(exc).__name__.upper()}",
        ) from exc
    compiled = layout.skills.get(source.skill_id)
    if compiled is None:
        raise AssurancePreflightError("SKILL_NAME_MISMATCH")
    if not _declares_own_source(manifest_bytes, source.skill_id):
        # A foreign artifact that merely declares the same Skill name must not
        # pair with this package. Full publisher/Bundle identity remains a
        # formal D1b-2 dependency; this is the strongest check available from
        # the artifact bytes alone.
        raise AssurancePreflightError(
            "ARTIFACT_LAYOUT_INVALID", artifact_code="SKILL_SOURCE_UNBOUND"
        )
    return AssuranceArtifactPreflight(
        skill_id=source.skill_id,
        description=source.description,
        source_snapshot=source.snapshot,
        compiled_skill=compiled,
        artifact_layout=layout,
    )


def _declares_own_source(manifest_bytes: bytes, skill_id: str) -> bool:
    """Require the artifact to claim this Skill's own package-relative sources.

    Compiler ``/2`` records ``skills[].sourceFiles`` as ``skills/<name>/…``
    paths. Pairing on the name alone would let an artifact for a different
    publisher's identically named Skill pair with this package.
    """
    try:
        document = json.loads(manifest_bytes.decode("utf-8"))
    except (ValueError, UnicodeError):
        return False
    skills = document.get("skills") if isinstance(document, dict) else None
    if not isinstance(skills, list):
        return False
    for item in skills:
        if not isinstance(item, dict) or item.get("name") != skill_id:
            continue
        sources = item.get("sourceFiles")
        if not isinstance(sources, list):
            return False
        return any(
            type(path) is str and path.startswith(f"skills/{skill_id}/")
            for path in sources
        )
    return False
