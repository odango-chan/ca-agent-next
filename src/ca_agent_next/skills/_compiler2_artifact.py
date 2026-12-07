"""Private SR-004 D1a layout reader for the frozen Compiler v3.0.0 /2 artifact.

This is a *structural index only*: the caller must obtain the manifest Schema
from the pinned official Compiler release and separately verify the installed
Provider/Owner package snapshots. This module does not activate a Skill, execute
a Procedure, parse an author Assurance file, or invoke the Compiler.
"""

from __future__ import annotations

import json
import posixpath
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

ARTIFACT_API = "connectionagent.io/compiler-artifact/2"
LANGUAGE_TARGET = "connectionagent.io/v1.6.0"
GENERATOR_NAME = "ca-skill-compiler"


class Compiler2LayoutError(ValueError):
    """Fail-closed import diagnostic; not a new public Compiler contract."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"{code}: {message}")


@dataclass(frozen=True)
class Compiler2SkillLayout:
    """Immutable runtime file/binding index for one Compiler-defined Skill."""

    name: str
    procedure_path: str | None
    ingress_links_path: str
    capability_bindings: Mapping[str, Mapping[str, str]]
    when_paths: tuple[str, str] | None


@dataclass(frozen=True)
class Compiler2ArtifactLayout:
    """Validated layout, not a validated/published Assurance candidate."""

    skills: Mapping[str, Compiler2SkillLayout]
    output_files: Mapping[str, bytes]


def _fail(code: str, message: str) -> None:
    raise Compiler2LayoutError(code, message)


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            _fail("MANIFEST_INVALID", "duplicate JSON key")
        result[key] = value
    return result


def _reject_constant(_value: str) -> None:
    _fail("MANIFEST_INVALID", "non-finite JSON value")


def _checked_path(path: object) -> str:
    if not isinstance(path, str) or not path:
        _fail("OUTPUT_FILES_INVALID", "path must be a non-empty string")
    if (
        path.startswith("/")
        or "\\" in path
        or ":" in path
        or "\x00" in path
        or posixpath.normpath(path) != path
        or any(part in ("", ".", "..") for part in path.split("/"))
        or not path.startswith("skills/")
    ):
        _fail("OUTPUT_FILES_INVALID", "compiled path is not safe and canonical")
    return path


def load_compiler2_layout(
    manifest_bytes: bytes,
    output_files: Mapping[str, bytes],
    *,
    official_manifest_schema: Mapping[str, Any],
) -> Compiler2ArtifactLayout:
    """Index Compiler /2 output bytes without trusting them as runnable yet.

    Caller requirements (enforced by the later SR-004 composition step):
    * pin the official Compiler 3.0.0 /2 Schema and publication identity;
    * compare the installed Owner/Provider/Host Context packages to the exact
      dependency closure, including private runtime binding sidecar;
    * import and validate compiled Procedure/RequestSchema/when semantics;
    * associate the Artifact with the corresponding published Skill Bundle.

    No candidate or capability scope is produced here.
    """
    if type(manifest_bytes) is not bytes or not isinstance(output_files, Mapping):
        _fail("MANIFEST_INVALID", "manifest bytes and output mapping required")
    if not isinstance(official_manifest_schema, Mapping):
        _fail("MANIFEST_SCHEMA_INVALID", "pinned /2 manifest Schema required")
    try:
        document = json.loads(
            manifest_bytes.decode("utf-8"),
            object_pairs_hook=_unique_pairs,
            parse_constant=_reject_constant,
        )
    except (ValueError, UnicodeError, TypeError) as exc:
        if isinstance(exc, Compiler2LayoutError):
            raise
        _fail("MANIFEST_INVALID", "invalid manifest JSON")
    if not isinstance(document, dict):
        _fail("MANIFEST_INVALID", "manifest root must be an object")
    if document.get("apiVersion") != ARTIFACT_API:
        _fail("ARTIFACT_API_UNSUPPORTED", "only frozen Compiler /2 is supported")
    if document.get("languageTarget") != LANGUAGE_TARGET:
        _fail("ARTIFACT_API_UNSUPPORTED", "only CA-SL 1.6.0 is supported")
    if not isinstance(document.get("generator"), dict) or (
        document["generator"].get("name") != GENERATOR_NAME
    ):
        _fail("ARTIFACT_API_UNSUPPORTED", "unknown Compiler artifact generator")
    try:
        Draft202012Validator.check_schema(official_manifest_schema)
        validator = Draft202012Validator(official_manifest_schema)
        error = next(validator.iter_errors(document), None)
    except (SchemaError, TypeError, ValueError):
        _fail("MANIFEST_SCHEMA_INVALID", "invalid installed Compiler /2 Schema")
    if error is not None:
        _fail("MANIFEST_INVALID", "manifest violates frozen /2 Schema")

    declared: dict[str, str] = {}
    for entry in document["outputFiles"]:
        path = _checked_path(entry["path"])
        if path in declared:
            _fail("OUTPUT_FILES_INVALID", "duplicate compiled path")
        declared[path] = entry["role"]

    available: dict[str, bytes] = {}
    for path, data in output_files.items():
        normalized = _checked_path(path)
        if type(data) is not bytes or not data:
            _fail("OUTPUT_FILES_INVALID", "compiled output bytes required")
        available[normalized] = data
    if set(declared) != set(available):
        _fail("OUTPUT_FILES_INVALID", "missing or undeclared compiled output file")

    dependencies: dict[str, Mapping[str, Any]] = {}
    for dep in document["dependencyClosure"]:
        dep_id = dep["dependencyId"]
        if dep_id in dependencies:
            _fail("DEPENDENCY_INVALID", "ambiguous dependency alias")
        dependencies[dep_id] = dep

    skills: dict[str, Compiler2SkillLayout] = {}
    for item in document["skills"]:
        name = item["name"]
        if name in skills:
            _fail("SKILL_LAYOUT_INVALID", "duplicate Skill name")
        prefix = f"skills/{name}/compiled/"
        per_skill: dict[str, str] = {}
        for path in item["compiledFiles"]:
            checked = _checked_path(path)
            if not checked.startswith(prefix) or checked not in declared:
                _fail("SKILL_LAYOUT_INVALID", "Skill references wrong compiled output")
            per_skill[checked] = declared[checked]
        if not per_skill:
            _fail("SKILL_LAYOUT_INVALID", "Skill has no compiled files")
        by_role = {
            role: sorted(path for path, value in per_skill.items() if value == role)
            for role in ("procedure", "ingress-links")
        }
        if len(by_role["ingress-links"]) != 1 or len(by_role["procedure"]) > 1:
            _fail("SKILL_LAYOUT_INVALID", "requires one ingress-links and at most one Procedure")
        when = item.get("when")
        when_paths: tuple[str, str] | None = None
        if when is not None:
            checked = when["checkedExprPath"]
            descriptor = when["descriptorSetPath"]
            if (
                per_skill.get(checked) != "when-checked-expr"
                or per_skill.get(descriptor) != "when-descriptor-set"
            ):
                _fail("SKILL_LAYOUT_INVALID", "when files not in this Skill")
            when_paths = (checked, descriptor)
        req_schema = item.get("requestSchema")
        if req_schema is not None and req_schema["rootDialect"] == "g4":
            root = req_schema["rootLocation"]["artifactPath"]
            if per_skill.get(root) != "request-schema-g4-root":
                _fail("SKILL_LAYOUT_INVALID", "G.4 RequestSchema root is missing")

        bindings: dict[str, Mapping[str, str]] = {}
        seen_callables: set[str] = set()
        for binding in item["capabilityBindings"]:
            cap = binding["capabilityId"]
            callable_id = binding["callableId"]
            dep = dependencies.get(binding["dependencyId"])
            if cap in bindings or dep is None:
                _fail("CAPABILITY_BINDING_INVALID", "duplicate or unknown Binding")
            if callable_id in seen_callables:
                _fail("CAPABILITY_BINDING_INVALID", "Callable bound to multiple capabilities")
            if dep["stablePackageId"] != binding["stablePackageId"]:
                _fail("CAPABILITY_BINDING_INVALID", "Binding package identity mismatch")
            matching_exports = [
                export
                for export in dep["callableExports"]
                if export["id"] == callable_id
            ]
            if len(matching_exports) != 1 or (
                matching_exports[0]["owner"] != binding["owner"]
                or matching_exports[0]["kind"] != binding["kind"]
            ):
                _fail("CAPABILITY_BINDING_INVALID", "Callable export missing or ambiguous")
            if binding["kind"] == "observation" and binding["effect"] != "READ":
                _fail("CAPABILITY_BINDING_INVALID", "observation must be READ")
            seen_callables.add(callable_id)
            bindings[cap] = MappingProxyType(dict(binding))
        skills[name] = Compiler2SkillLayout(
            name=name,
            procedure_path=by_role["procedure"][0] if by_role["procedure"] else None,
            ingress_links_path=by_role["ingress-links"][0],
            capability_bindings=MappingProxyType(bindings),
            when_paths=when_paths,
        )

    if set(declared) != {
        path for item in document["skills"] for path in item["compiledFiles"]
    }:
        _fail("OUTPUT_FILES_INVALID", "orphan compiled output file")
    return Compiler2ArtifactLayout(
        skills=MappingProxyType(skills),
        output_files=MappingProxyType(available),
    )
