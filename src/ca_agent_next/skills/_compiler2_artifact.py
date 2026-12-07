"""Private SR-004 D1a layout reader for the frozen Compiler v3.0.0 /2 artifact.

This is a *structural index only*: the caller must obtain the manifest Schema
from the pinned official Compiler release and separately verify the installed
Provider/Owner package snapshots. This module does not activate a Skill, execute
a Procedure, parse an author Assurance file, or invoke the Compiler.

Every declared `/2` subtree is either validated into the immutable index or
rejects the whole artifact. Nothing is silently dropped: ``contextBindings``,
``scripts``, ``evidenceGuarantees``, the dialect-aware ``requestSchema`` closure,
the ``when`` cross-field rules and the Capability/Context Schema references are
all resolved against ``dependencyClosure`` here, mirroring the official
``internal/sl16`` link/assembly behavior. Malformed *or* structurally
inconsistent input fails closed with a :class:`Compiler2LayoutError`; no other
exception type escapes this module.
"""

from __future__ import annotations

import json
import posixpath
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

ARTIFACT_API = "connectionagent.io/compiler-artifact/2"
LANGUAGE_TARGET = "connectionagent.io/v1.6.0"
GENERATOR_NAME = "ca-skill-compiler"

#: Roles emitted by the official Compiler ``roleForPath`` (internal/sl16/build.go).
PROCEDURE_ROLE = "procedure"
INGRESS_ROLE = "ingress-links"
DESCRIPTOR_ROLE = "request-schema-descriptor"
G4_ROOT_ROLE = "request-schema-g4-root"
G4_RESOURCE_ROLE = "request-schema-g4-resource"
WHEN_CHECKED_ROLE = "when-checked-expr"
WHEN_DESCRIPTOR_ROLE = "when-descriptor-set"
SCRIPT_SOURCE_ROLE = "script-source"
SCRIPT_SCHEMA_ROLE = "script-schema"

WINDOWS_RESERVED_NAMES = frozenset(
    {
        "con",
        "prn",
        "aux",
        "nul",
        *(f"com{index}" for index in range(1, 10)),
        *(f"lpt{index}" for index in range(1, 10)),
    }
)


class Compiler2LayoutError(ValueError):
    """Fail-closed import diagnostic; not a new public Compiler contract."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f"{code}: {message}")


@dataclass(frozen=True)
class Compiler2RequestSchemaLayout:
    """Dialect-aware ``/2`` RequestSchema closure index (not a parsed graph)."""

    source_ref: str
    root_dialect: str
    descriptor_path: str
    root_artifact_path: str | None = None
    root_location: Mapping[str, str] = field(
        default_factory=lambda: MappingProxyType({})
    )
    resource_paths: tuple[str, ...] = ()
    resource_keys: tuple[tuple[str, str, str], ...] = ()


@dataclass(frozen=True)
class Compiler2WhenLayout:
    """Optional ``when`` program metadata; CheckedExpr bytes stay opaque here."""

    checked_expr_path: str
    descriptor_set_path: str
    source_path: str
    source_range: tuple[int, int, int, int]
    request_schema_ref: str | None = None
    resolved_request_schema_location: Mapping[str, str] | None = None


@dataclass(frozen=True)
class Compiler2ContextBinding:
    """One Context name to an exact dependency Schema export."""

    name: str
    dependency_id: str
    stable_package_id: str
    schema_id: str
    dialect: str
    schema_path: str


@dataclass(frozen=True)
class Compiler2ScriptBinding:
    """One referenced Script plus its emitted artifact path and Schema closure."""

    script_id: str
    purpose: str
    entrypoint: str
    source_path: str
    artifact_path: str
    input_schema_path: str
    output_schema_path: str | None = None


@dataclass(frozen=True)
class Compiler2EvidenceGuaranteeBinding:
    """One consumed Predicate Evidence guarantee export."""

    predicate_id: str
    parameter: str
    guarantee: str
    dependency_id: str
    stable_package_id: str
    export_id: str
    owner: str
    source_path: str


@dataclass(frozen=True)
class Compiler2SkillLayout:
    """Immutable runtime file/binding index for one Compiler-defined Skill."""

    name: str
    procedure_path: str | None
    ingress_links_path: str
    capability_bindings: Mapping[str, Mapping[str, str]]
    when_paths: tuple[str, str] | None
    request_schema: Compiler2RequestSchemaLayout | None = None
    when: Compiler2WhenLayout | None = None
    context_bindings: Mapping[str, Compiler2ContextBinding] = field(
        default_factory=lambda: MappingProxyType({})
    )
    scripts: Mapping[str, Compiler2ScriptBinding] = field(
        default_factory=lambda: MappingProxyType({})
    )
    evidence_guarantees: tuple[Compiler2EvidenceGuaranteeBinding, ...] = ()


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


def _object(value: object, field_name: str) -> dict[str, Any]:
    """Require a JSON object independent of the caller-supplied Schema.

    The pinned Schema is authoritative, but a stricter-than-necessary caller
    Schema must not turn a structural inconsistency into ``KeyError``/``TypeError``.
    """

    if type(value) is not dict:
        _fail("MANIFEST_INVALID", f"{field_name} must be an object")
    return value


def _array(value: object, field_name: str) -> list[Any]:
    if type(value) is not list:
        _fail("MANIFEST_INVALID", f"{field_name} must be an array")
    return value


def _required(mapping: Mapping[str, Any], key: str, field_name: str) -> Any:
    if key not in mapping:
        _fail("MANIFEST_INVALID", f"{field_name}.{key} is required")
    return mapping[key]


def _text(mapping: Mapping[str, Any], key: str, field_name: str) -> str:
    value = _required(mapping, key, field_name)
    if type(value) is not str or not value:
        _fail("MANIFEST_INVALID", f"{field_name}.{key} must be a non-empty string")
    return value


def _checked_path(path: object, *, code: str = "OUTPUT_FILES_INVALID") -> str:
    if type(path) is not str or not path:
        _fail(code, "path must be a non-empty string")
    if (
        path.startswith("/")
        or "\\" in path
        or ":" in path
        or "\x00" in path
        or posixpath.normpath(path) != path
        or any(part in ("", ".", "..") for part in path.split("/"))
        or not path.startswith("skills/")
    ):
        _fail(code, "path is not safe and canonical")
    for part in path.split("/"):
        # Windows silently strips a trailing dot/space and resolves reserved
        # device names, so two distinct manifests could address one file.
        if part.endswith(".") or part.endswith(" "):
            _fail(code, "path contains a Windows-hostile trailing dot or space")
        if part.split(".", 1)[0].casefold() in WINDOWS_RESERVED_NAMES:
            _fail(code, "path contains a reserved device name")
    return path


def _checked_source_path(path: object, *, name: str) -> str:
    """Validate a package-relative author source path for this Skill."""

    if type(path) is not str or not path:
        _fail("SKILL_LAYOUT_INVALID", "source path must be a non-empty string")
    prefix = f"skills/{name}/"
    if (
        not path.startswith(prefix)
        or "\\" in path
        or ":" in path
        or "\x00" in path
        or posixpath.normpath(path) != path
        or any(part in ("", ".", "..") for part in path.split("/"))
    ):
        _fail("SKILL_LAYOUT_INVALID", "source path is not canonical for this Skill")
    for part in path.split("/"):
        if part.endswith(".") or part.endswith(" "):
            _fail("SKILL_LAYOUT_INVALID", "source path has a trailing dot or space")
        if part.split(".", 1)[0].casefold() in WINDOWS_RESERVED_NAMES:
            _fail("SKILL_LAYOUT_INVALID", "source path uses a reserved device name")
    return path


def _package_relative(path: object, pattern_prefix: str) -> str:
    """Validate a Package-relative author path (``scripts/…``, ``schemas/…``)."""

    if type(path) is not str or not path.startswith(pattern_prefix):
        _fail("SCRIPT_BINDING_INVALID", f"path must be Package-relative {pattern_prefix}…")
    if (
        "\\" in path
        or path.startswith("/")
        or "\x00" in path
        or posixpath.normpath(path) != path
        or any(part in ("", ".", "..") for part in path.split("/"))
    ):
        _fail("SCRIPT_BINDING_INVALID", "Package-relative path is not canonical")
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
        return _load(
            manifest_bytes,
            output_files,
            official_manifest_schema=official_manifest_schema,
        )
    except Compiler2LayoutError:
        raise
    except Exception as exc:  # noqa: BLE001 - fail closed on any parser/schema defect
        # Deeply nested JSON (RecursionError), an unresolvable Schema ``$ref`` in
        # the caller-supplied Schema, or any other library-level defect must not
        # escape as a non-``Compiler2LayoutError`` exception.
        _fail(
            "MANIFEST_INVALID",
            f"manifest could not be indexed safely ({type(exc).__name__})",
        )


def _load(
    manifest_bytes: bytes,
    output_files: Mapping[str, bytes],
    *,
    official_manifest_schema: Mapping[str, Any],
) -> Compiler2ArtifactLayout:
    try:
        document = json.loads(
            manifest_bytes.decode("utf-8"),
            object_pairs_hook=_unique_pairs,
            parse_constant=_reject_constant,
        )
    except Compiler2LayoutError:
        raise
    except (ValueError, UnicodeError, TypeError):
        _fail("MANIFEST_INVALID", "invalid manifest JSON")
    document = _object(document, "manifest")
    if document.get("apiVersion") != ARTIFACT_API:
        _fail("ARTIFACT_API_UNSUPPORTED", "only frozen Compiler /2 is supported")
    if document.get("languageTarget") != LANGUAGE_TARGET:
        _fail("ARTIFACT_API_UNSUPPORTED", "only CA-SL 1.6.0 is supported")
    generator = document.get("generator")
    if type(generator) is not dict or generator.get("name") != GENERATOR_NAME:
        _fail("ARTIFACT_API_UNSUPPORTED", "unknown Compiler artifact generator")
    try:
        Draft202012Validator.check_schema(official_manifest_schema)
        validator = Draft202012Validator(official_manifest_schema)
        error = next(validator.iter_errors(document), None)
    except Exception:  # noqa: BLE001 - a defective installed Schema is never ours
        # SchemaError/TypeError/ValueError plus any referencing failure raised by
        # an unresolvable ``$ref`` inside the caller-supplied Schema.
        _fail("MANIFEST_SCHEMA_INVALID", "invalid installed Compiler /2 Schema")
    if error is not None:
        _fail("MANIFEST_INVALID", "manifest violates frozen /2 Schema")

    declared: dict[str, str] = {}
    for entry in _array(document.get("outputFiles"), "outputFiles"):
        entry = _object(entry, "outputFiles[]")
        path = _checked_path(_required(entry, "path", "outputFiles[]"))
        if path in declared:
            _fail("OUTPUT_FILES_INVALID", "duplicate compiled path")
        declared[path] = _text(entry, "role", "outputFiles[]")

    available: dict[str, bytes] = {}
    for path, data in output_files.items():
        normalized = _checked_path(path)
        if type(data) is not bytes or not data:
            _fail("OUTPUT_FILES_INVALID", "compiled output bytes required")
        available[normalized] = data
    if set(declared) != set(available):
        _fail("OUTPUT_FILES_INVALID", "missing or undeclared compiled output file")

    dependencies = _index_dependencies(document)

    skills: dict[str, Compiler2SkillLayout] = {}
    role_owners: dict[str, str] = {}
    for item in _array(document.get("skills"), "skills"):
        item = _object(item, "skills[]")
        name = _text(item, "name", "skills[]")
        if name in skills:
            _fail("SKILL_LAYOUT_INVALID", "duplicate Skill name")
        prefix = f"skills/{name}/compiled/"

        source_files: list[str] = []
        for source in _array(_required(item, "sourceFiles", "skills[]"), "sourceFiles"):
            checked_source = _checked_source_path(source, name=name)
            if checked_source in source_files:
                _fail("SKILL_LAYOUT_INVALID", "duplicate Skill source file")
            source_files.append(checked_source)

        per_skill: dict[str, str] = {}
        for path in _array(_required(item, "compiledFiles", "skills[]"), "compiledFiles"):
            checked = _checked_path(path)
            if not checked.startswith(prefix) or checked not in declared:
                _fail("SKILL_LAYOUT_INVALID", "Skill references wrong compiled output")
            if checked in per_skill:
                _fail("SKILL_LAYOUT_INVALID", "duplicate compiled file reference")
            per_skill[checked] = declared[checked]
        if not per_skill:
            _fail("SKILL_LAYOUT_INVALID", "Skill has no compiled files")
        for path in per_skill:
            if path in role_owners:
                _fail("SKILL_LAYOUT_INVALID", "compiled output claimed by two Skills")
            role_owners[path] = name

        by_role = {
            role: sorted(path for path, value in per_skill.items() if value == role)
            for role in (
                PROCEDURE_ROLE,
                INGRESS_ROLE,
                DESCRIPTOR_ROLE,
                WHEN_CHECKED_ROLE,
                WHEN_DESCRIPTOR_ROLE,
            )
        }
        if len(by_role[INGRESS_ROLE]) != 1 or len(by_role[PROCEDURE_ROLE]) > 1:
            _fail(
                "SKILL_LAYOUT_INVALID",
                "requires one ingress-links and at most one Procedure",
            )

        request_schema = _index_request_schema(
            item, name=name, per_skill=per_skill, dependencies=dependencies
        )
        when = _index_when(
            item,
            name=name,
            per_skill=per_skill,
            request_schema=request_schema,
        )
        if (when is not None) != bool(by_role[WHEN_CHECKED_ROLE]):
            _fail("SKILL_LAYOUT_INVALID", "when program does not match its compiled files")
        if len(by_role[WHEN_CHECKED_ROLE]) > 1 or len(by_role[WHEN_DESCRIPTOR_ROLE]) > 1:
            _fail("SKILL_LAYOUT_INVALID", "duplicate when compiled file")
        if request_schema is None and by_role[DESCRIPTOR_ROLE]:
            _fail("SKILL_LAYOUT_INVALID", "request-schema descriptor without a declaration")

        context_bindings = _index_context_bindings(item, dependencies=dependencies)
        scripts = _index_scripts(item, name=name, per_skill=per_skill)
        evidence_guarantees = _index_evidence_guarantees(
            item, dependencies=dependencies
        )
        bindings = _index_capability_bindings(
            item, dependencies=dependencies, skill_name=name
        )

        skills[name] = Compiler2SkillLayout(
            name=name,
            procedure_path=by_role[PROCEDURE_ROLE][0] if by_role[PROCEDURE_ROLE] else None,
            ingress_links_path=by_role[INGRESS_ROLE][0],
            capability_bindings=MappingProxyType(bindings),
            when_paths=(
                (by_role[WHEN_CHECKED_ROLE][0], by_role[WHEN_DESCRIPTOR_ROLE][0])
                if when is not None
                else None
            ),
            request_schema=request_schema,
            when=when,
            context_bindings=MappingProxyType(context_bindings),
            scripts=MappingProxyType(scripts),
            evidence_guarantees=evidence_guarantees,
        )

    if set(declared) != {
        path for item in document["skills"] for path in item["compiledFiles"]
    }:
        _fail("OUTPUT_FILES_INVALID", "orphan compiled output file")
    return Compiler2ArtifactLayout(
        skills=MappingProxyType(skills),
        output_files=MappingProxyType(available),
    )


def _index_dependencies(
    document: Mapping[str, Any],
) -> dict[str, Mapping[str, Any]]:
    dependencies: dict[str, Mapping[str, Any]] = {}
    for dep in _array(document.get("dependencyClosure"), "dependencyClosure"):
        dep = _object(dep, "dependencyClosure[]")
        dep_id = _text(dep, "dependencyId", "dependencyClosure[]")
        if dep_id in dependencies:
            _fail("DEPENDENCY_INVALID", "ambiguous dependency alias")
        if not str(dep.get("stablePackageId", "")).startswith(tuple("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")):
            _fail("DEPENDENCY_INVALID", "invalid dependency package identity")
        publisher = _object(_required(dep, "publisher", "dependencyClosure[]"), "publisher")
        _text(publisher, "id", "dependencyClosure[].publisher")
        _text(publisher, "kind", "dependencyClosure[].publisher")

        callable_keys: set[tuple[str, str, str]] = set()
        for export in _array(
            _required(dep, "callableExports", "dependencyClosure[]"), "callableExports"
        ):
            export = _object(export, "callableExports[]")
            key = (
                _text(export, "id", "callableExports[]"),
                _text(export, "owner", "callableExports[]"),
                _text(export, "kind", "callableExports[]"),
            )
            if key in callable_keys:
                _fail("CAPABILITY_BINDING_INVALID", "duplicate Callable export")
            callable_keys.add(key)
        export_ids: set[str] = set()
        for export in _array(
            _required(dep, "schemaExports", "dependencyClosure[]"), "schemaExports"
        ):
            export = _object(export, "schemaExports[]")
            export_id = _text(export, "id", "schemaExports[]")
            _text(export, "dialect", "schemaExports[]")
            if export_id in export_ids:
                _fail("CAPABILITY_BINDING_INVALID", "duplicate Schema export identity")
            export_ids.add(export_id)
        evidence_exports = dep.get("evidenceGuaranteeExports", [])
        export_ids = set()
        for export in _array(evidence_exports, "evidenceGuaranteeExports"):
            export = _object(export, "evidenceGuaranteeExports[]")
            export_id = _text(export, "id", "evidenceGuaranteeExports[]")
            if export_id in export_ids:
                _fail("EVIDENCE_GUARANTEE_INVALID", "duplicate Evidence guarantee export")
            export_ids.add(export_id)
            _text(export, "owner", "evidenceGuaranteeExports[]")
            source_path = _text(export, "sourcePath", "evidenceGuaranteeExports[]")
            if (
                source_path.startswith("/")
                or "\\" in source_path
                or posixpath.normpath(source_path) != source_path
                or any(part in ("", ".", "..") for part in source_path.split("/"))
            ):
                _fail(
                    "EVIDENCE_GUARANTEE_INVALID",
                    "Evidence export source path is not canonical",
                )
        dependencies[dep_id] = dep
    return dependencies


def _schema_exports(dep: Mapping[str, Any]) -> dict[str, str]:
    return {
        _text(export, "id", "schemaExports[]"): _text(export, "dialect", "schemaExports[]")
        for export in _array(_required(dep, "schemaExports", "dependencyClosure[]"), "schemaExports")
    }


def _index_request_schema(
    item: Mapping[str, Any],
    *,
    name: str,
    per_skill: Mapping[str, str],
    dependencies: Mapping[str, Mapping[str, Any]],
) -> Compiler2RequestSchemaLayout | None:
    request_schema = item.get("requestSchema")
    if request_schema is None:
        for path, role in per_skill.items():
            if role.startswith("request-schema-"):
                _fail(
                    "SKILL_LAYOUT_INVALID",
                    "RequestSchema compiled file without a declaration",
                )
        return None
    request_schema = _object(request_schema, "requestSchema")
    source_ref = _text(request_schema, "sourceRef", "requestSchema")
    dialect = _text(request_schema, "rootDialect", "requestSchema")
    location = _object(
        _required(request_schema, "rootLocation", "requestSchema"),
        "requestSchema.rootLocation",
    )
    resources = _array(
        _required(request_schema, "resources", "requestSchema"), "requestSchema.resources"
    )
    descriptors = [
        path for path, role in per_skill.items() if role == DESCRIPTOR_ROLE
    ]
    if len(descriptors) != 1:
        _fail(
            "SKILL_LAYOUT_INVALID",
            "RequestSchema requires exactly one request-schema descriptor",
        )
    if dialect == "g4":
        root_path = _checked_path(
            _required(location, "artifactPath", "requestSchema.rootLocation"),
            code="SKILL_LAYOUT_INVALID",
        )
        if per_skill.get(root_path) != G4_ROOT_ROLE:
            _fail("SKILL_LAYOUT_INVALID", "G.4 RequestSchema root is missing")
        resource_paths: list[str] = []
        for resource in resources:
            resource = _object(resource, "requestSchema.resources[]")
            path = _checked_path(
                _required(resource, "artifactPath", "requestSchema.resources[]"),
                code="SKILL_LAYOUT_INVALID",
            )
            if per_skill.get(path) != G4_RESOURCE_ROLE:
                _fail(
                    "SKILL_LAYOUT_INVALID",
                    "G.4 RequestSchema resource is not a compiled resource of this Skill",
                )
            if path in resource_paths:
                _fail("SKILL_LAYOUT_INVALID", "duplicate G.4 RequestSchema resource")
            resource_paths.append(path)
        for path, role in per_skill.items():
            if role == G4_RESOURCE_ROLE and path not in resource_paths:
                _fail("SKILL_LAYOUT_INVALID", "G.4 resource missing from its closure")
        return Compiler2RequestSchemaLayout(
            source_ref=source_ref,
            root_dialect=dialect,
            descriptor_path=descriptors[0],
            root_artifact_path=root_path,
            root_location=MappingProxyType({key: str(value) for key, value in location.items()}),
            resource_paths=tuple(sorted(resource_paths)),
        )
    if dialect != "openapi-3.0":
        _fail("SKILL_LAYOUT_INVALID", "unknown RequestSchema root dialect")
    for path, role in per_skill.items():
        if role in (G4_ROOT_ROLE, G4_RESOURCE_ROLE):
            _fail(
                "SKILL_LAYOUT_INVALID",
                "OAS3 RequestSchema must not carry local G.4 files",
            )
    root_key = _oas3_key(location, "requestSchema.rootLocation", dependencies)
    keys: list[tuple[str, str, str]] = []
    for resource in resources:
        resource = _object(resource, "requestSchema.resources[]")
        if resource.get("dialect") != "openapi-3.0":
            _fail("SKILL_LAYOUT_INVALID", "mixed RequestSchema dialects")
        key = _oas3_key(resource, "requestSchema.resources[]", dependencies)
        if key in keys:
            _fail("SKILL_LAYOUT_INVALID", "duplicate OAS3 RequestSchema resource")
        keys.append(key)
    if root_key not in keys:
        _fail("SKILL_LAYOUT_INVALID", "OAS3 RequestSchema closure omits its root")
    return Compiler2RequestSchemaLayout(
        source_ref=source_ref,
        root_dialect=dialect,
        descriptor_path=descriptors[0],
        root_location=MappingProxyType(
            {
                "dependencyId": root_key[0],
                "sourceFile": root_key[1],
                "pointer": root_key[2],
            }
        ),
        resource_keys=tuple(keys),
    )


def _oas3_key(
    location: Mapping[str, Any],
    field_name: str,
    dependencies: Mapping[str, Mapping[str, Any]],
) -> tuple[str, str, str]:
    dependency_id = _text(location, "dependencyId", field_name)
    dep = dependencies.get(dependency_id)
    if dep is None:
        _fail("SKILL_LAYOUT_INVALID", "OAS3 location references an unknown dependency")
    source_file = _text(location, "sourceFile", field_name)
    if (
        source_file.startswith("/")
        or "\\" in source_file
        or ":" in source_file
        or posixpath.normpath(source_file) != source_file
        or any(part in ("", ".", "..") for part in source_file.split("/"))
    ):
        _fail("SKILL_LAYOUT_INVALID", "OAS3 source file is not canonical")
    pointer = _text(location, "pointer", field_name)
    if not pointer.startswith("#/components/schemas/"):
        _fail("SKILL_LAYOUT_INVALID", "OAS3 pointer is outside components/schemas")
    if not any(
        dialect == "openapi-3.0" for dialect in _schema_exports(dep).values()
    ):
        _fail(
            "SKILL_LAYOUT_INVALID",
            "OAS3 location dependency exports no openapi-3.0 Schema",
        )
    return (dependency_id, source_file, pointer)


def _index_when(
    item: Mapping[str, Any],
    *,
    name: str,
    per_skill: Mapping[str, str],
    request_schema: Compiler2RequestSchemaLayout | None,
) -> Compiler2WhenLayout | None:
    when = item.get("when")
    if when is None:
        return None
    when = _object(when, "when")
    checked = _checked_path(
        _required(when, "checkedExprPath", "when"), code="SKILL_LAYOUT_INVALID"
    )
    descriptor = _checked_path(
        _required(when, "descriptorSetPath", "when"), code="SKILL_LAYOUT_INVALID"
    )
    if (
        per_skill.get(checked) != WHEN_CHECKED_ROLE
        or per_skill.get(descriptor) != WHEN_DESCRIPTOR_ROLE
    ):
        _fail("SKILL_LAYOUT_INVALID", "when files not in this Skill")
    if checked == descriptor:
        _fail("SKILL_LAYOUT_INVALID", "when CheckedExpr and DescriptorSet collide")
    source_path = _text(when, "sourcePath", "when")
    if source_path != f"skills/{name}/assurance/contract.yaml":
        _fail("SKILL_LAYOUT_INVALID", "when source is not this Skill's Contract")
    source_range = _object(_required(when, "sourceRange", "when"), "when.sourceRange")
    try:
        start_line = _int_field(source_range, "startLine")
        start_column = _int_field(source_range, "startColumn")
        end_line = _int_field(source_range, "endLine")
        end_column = _int_field(source_range, "endColumn")
    except ValueError:
        _fail("SKILL_LAYOUT_INVALID", "when source range is not a valid range")
    if (end_line, end_column) < (start_line, start_column):
        _fail("SKILL_LAYOUT_INVALID", "when source range ends before it starts")

    request_schema_ref = when.get("requestSchemaRef")
    resolved = when.get("resolvedRequestSchemaLocation")
    if resolved is not None and request_schema_ref is None:
        _fail(
            "SKILL_LAYOUT_INVALID",
            "a resolved RequestSchema location requires a requestSchemaRef",
        )
    resolved_mapping: Mapping[str, str] | None = None
    if request_schema_ref is not None:
        if type(request_schema_ref) is not str or not request_schema_ref:
            _fail("SKILL_LAYOUT_INVALID", "when.requestSchemaRef must be a string")
        if request_schema is None:
            _fail(
                "SKILL_LAYOUT_INVALID",
                "input-typed when requires a declared RequestSchema",
            )
        if request_schema_ref != request_schema.source_ref:
            _fail(
                "SKILL_LAYOUT_INVALID",
                "when.requestSchemaRef differs from requestSchema.sourceRef",
            )
        if resolved is None:
            _fail(
                "SKILL_LAYOUT_INVALID",
                "input-typed when requires a resolved RequestSchema location",
            )
        resolved = _object(resolved, "when.resolvedRequestSchemaLocation")
        if dict(resolved) != dict(request_schema.root_location):
            _fail(
                "SKILL_LAYOUT_INVALID",
                "when resolved location differs from requestSchema.rootLocation",
            )
        resolved_mapping = MappingProxyType(
            {key: str(value) for key, value in resolved.items()}
        )
    elif resolved is not None:
        _fail("SKILL_LAYOUT_INVALID", "unexpected resolved RequestSchema location")
    return Compiler2WhenLayout(
        checked_expr_path=checked,
        descriptor_set_path=descriptor,
        source_path=source_path,
        source_range=(start_line, start_column, end_line, end_column),
        request_schema_ref=request_schema_ref,
        resolved_request_schema_location=resolved_mapping,
    )


def _int_field(mapping: Mapping[str, Any], key: str) -> int:
    value = _required(mapping, key, "when.sourceRange")
    if type(value) is not int or value < 1:
        raise ValueError(key)
    return value


def _index_context_bindings(
    item: Mapping[str, Any],
    *,
    dependencies: Mapping[str, Mapping[str, Any]],
) -> dict[str, Compiler2ContextBinding]:
    bindings: dict[str, Compiler2ContextBinding] = {}
    for context in _array(item.get("contextBindings", []), "contextBindings"):
        context = _object(context, "contextBindings[]")
        name = _text(context, "name", "contextBindings[]")
        if name in bindings:
            _fail("CONTEXT_BINDING_INVALID", "duplicate Context name")
        dependency_id = _text(context, "dependencyId", "contextBindings[]")
        dep = dependencies.get(dependency_id)
        if dep is None:
            _fail("CONTEXT_BINDING_INVALID", "Context references an unknown dependency")
        stable_package_id = _text(context, "stablePackageId", "contextBindings[]")
        if dep.get("stablePackageId") != stable_package_id:
            _fail("CONTEXT_BINDING_INVALID", "Context package identity mismatch")
        schema_id = _text(context, "schemaId", "contextBindings[]")
        dialect = _text(context, "dialect", "contextBindings[]")
        exports = _schema_exports(dep)
        if schema_id not in exports:
            _fail(
                "CONTEXT_BINDING_INVALID",
                "Context Schema is not exported by its dependency",
            )
        if exports[schema_id] != dialect:
            _fail("CONTEXT_BINDING_INVALID", "Context Schema dialect mismatch")
        pointer = context.get("pointer")
        if pointer not in (None, "") and not pointer.startswith("#"):
            _fail("CONTEXT_BINDING_INVALID", "Context pointer is not a JSON Pointer")
        bindings[name] = Compiler2ContextBinding(
            name=name,
            dependency_id=dependency_id,
            stable_package_id=stable_package_id,
            schema_id=schema_id,
            dialect=dialect,
            schema_path=_text(context, "schemaPath", "contextBindings[]"),
        )
    return bindings


def _index_scripts(
    item: Mapping[str, Any],
    *,
    name: str,
    per_skill: Mapping[str, str],
) -> dict[str, Compiler2ScriptBinding]:
    scripts: dict[str, Compiler2ScriptBinding] = {}
    referenced: set[str] = set()
    for script in _array(item.get("scripts", []), "scripts"):
        script = _object(script, "scripts[]")
        script_id = _text(script, "scriptId", "scripts[]")
        if script_id in scripts:
            _fail("SCRIPT_BINDING_INVALID", "duplicate Script ID")
        purpose = _text(script, "purpose", "scripts[]")
        entrypoint = _text(script, "entrypoint", "scripts[]")
        source_path = _text(script, "sourcePath", "scripts[]")
        if (
            not source_path.startswith("scripts/")
            or "\\" in source_path
            or posixpath.normpath(source_path) != source_path
            or any(part in ("", ".", "..") for part in source_path.split("/"))
            or not source_path.endswith(".py")
        ):
            _fail("SCRIPT_BINDING_INVALID", "Script source path is not canonical")
        artifact_path = _checked_path(
            _required(script, "artifactPath", "scripts[]"),
            code="SCRIPT_BINDING_INVALID",
        )
        if per_skill.get(artifact_path) != SCRIPT_SOURCE_ROLE:
            _fail(
                "SCRIPT_BINDING_INVALID",
                "Script artifact is not a compiled Script of this Skill",
            )
        if artifact_path in referenced:
            _fail("SCRIPT_BINDING_INVALID", "Script artifact bound twice")
        referenced.add(artifact_path)
        input_schema = _object(
            _required(script, "inputSchema", "scripts[]"), "scripts[].inputSchema"
        )
        input_path = _script_schema_artifact(input_schema, per_skill, referenced)
        output_path: str | None = None
        if purpose == "transform":
            output_schema = _object(
                _required(script, "outputSchema", "scripts[]"),
                "scripts[].outputSchema",
            )
            output_path = _script_schema_artifact(output_schema, per_skill, referenced)
        elif "outputSchema" in script:
            _fail("SCRIPT_BINDING_INVALID", "predicate Script must not declare outputSchema")
        scripts[script_id] = Compiler2ScriptBinding(
            script_id=script_id,
            purpose=purpose,
            entrypoint=entrypoint,
            source_path=source_path,
            artifact_path=artifact_path,
            input_schema_path=input_path,
            output_schema_path=output_path,
        )
    for path, role in per_skill.items():
        if role in (SCRIPT_SOURCE_ROLE, SCRIPT_SCHEMA_ROLE) and path not in referenced:
            _fail("SCRIPT_BINDING_INVALID", "orphan compiled Script file")
    return scripts


def _script_schema_artifact(
    schema: Mapping[str, Any],
    per_skill: Mapping[str, str],
    referenced: set[str],
) -> str:
    _package_relative(_required(schema, "sourcePath", "scriptSchema"), "")
    artifact_path = _checked_path(
        _required(schema, "artifactPath", "scriptSchema"),
        code="SCRIPT_BINDING_INVALID",
    )
    if per_skill.get(artifact_path) != SCRIPT_SCHEMA_ROLE:
        _fail("SCRIPT_BINDING_INVALID", "Script Schema is not a compiled Schema")
    referenced.add(artifact_path)
    for resource in _array(schema.get("resources", []), "scriptSchema.resources"):
        resource = _object(resource, "scriptSchema.resources[]")
        _package_relative(_required(resource, "sourcePath", "scriptSchema"), "")
        path = _checked_path(
            _required(resource, "artifactPath", "scriptSchema"),
            code="SCRIPT_BINDING_INVALID",
        )
        if per_skill.get(path) != SCRIPT_SCHEMA_ROLE:
            _fail("SCRIPT_BINDING_INVALID", "Script Schema resource is not compiled")
        referenced.add(path)
    return artifact_path


def _index_evidence_guarantees(
    item: Mapping[str, Any],
    *,
    dependencies: Mapping[str, Mapping[str, Any]],
) -> tuple[Compiler2EvidenceGuaranteeBinding, ...]:
    bindings: list[Compiler2EvidenceGuaranteeBinding] = []
    seen: set[tuple[str, str]] = set()
    for guarantee in _array(item.get("evidenceGuarantees", []), "evidenceGuarantees"):
        guarantee = _object(guarantee, "evidenceGuarantees[]")
        predicate_id = _text(guarantee, "predicateId", "evidenceGuarantees[]")
        parameter = _text(guarantee, "parameter", "evidenceGuarantees[]")
        key = (predicate_id, parameter)
        if key in seen:
            _fail("EVIDENCE_GUARANTEE_INVALID", "duplicate Predicate Evidence binding")
        seen.add(key)
        dependency_id = _text(guarantee, "dependencyId", "evidenceGuarantees[]")
        dep = dependencies.get(dependency_id)
        if dep is None:
            _fail(
                "EVIDENCE_GUARANTEE_INVALID",
                "Evidence guarantee references an unknown dependency",
            )
        stable_package_id = _text(guarantee, "stablePackageId", "evidenceGuarantees[]")
        if dep.get("stablePackageId") != stable_package_id:
            _fail("EVIDENCE_GUARANTEE_INVALID", "Evidence package identity mismatch")
        export_id = _text(guarantee, "exportId", "evidenceGuarantees[]")
        exports = {
            _text(export, "id", "evidenceGuaranteeExports[]"): export
            for export in _array(
                dep.get("evidenceGuaranteeExports", []), "evidenceGuaranteeExports"
            )
        }
        export = exports.get(export_id)
        if export is None:
            _fail(
                "EVIDENCE_GUARANTEE_INVALID",
                "Evidence guarantee export is not exported by its dependency",
            )
        owner = _text(guarantee, "owner", "evidenceGuarantees[]")
        if export.get("owner") != owner:
            _fail("EVIDENCE_GUARANTEE_INVALID", "Evidence guarantee owner mismatch")
        source_path = _text(guarantee, "sourcePath", "evidenceGuarantees[]")
        if export.get("sourcePath") != source_path:
            _fail("EVIDENCE_GUARANTEE_INVALID", "Evidence guarantee source mismatch")
        bindings.append(
            Compiler2EvidenceGuaranteeBinding(
                predicate_id=predicate_id,
                parameter=parameter,
                guarantee=_text(guarantee, "guarantee", "evidenceGuarantees[]"),
                dependency_id=dependency_id,
                stable_package_id=stable_package_id,
                export_id=export_id,
                owner=owner,
                source_path=source_path,
            )
        )
    return tuple(bindings)


def _index_capability_bindings(
    item: Mapping[str, Any],
    *,
    dependencies: Mapping[str, Mapping[str, Any]],
    skill_name: str,
) -> dict[str, Mapping[str, str]]:
    bindings: dict[str, Mapping[str, str]] = {}
    seen_callables: set[tuple[str, str]] = set()
    for binding in _array(
        _required(item, "capabilityBindings", "skills[]"), "capabilityBindings"
    ):
        binding = _object(binding, "capabilityBindings[]")
        cap = _text(binding, "capabilityId", "capabilityBindings[]")
        callable_id = _text(binding, "callableId", "capabilityBindings[]")
        dependency_id = _text(binding, "dependencyId", "capabilityBindings[]")
        dep = dependencies.get(dependency_id)
        if cap in bindings or dep is None:
            _fail("CAPABILITY_BINDING_INVALID", "duplicate or unknown Binding")
        if (dependency_id, callable_id) in seen_callables:
            _fail("CAPABILITY_BINDING_INVALID", "Callable bound to multiple capabilities")
        if dep.get("stablePackageId") != _text(
            binding, "stablePackageId", "capabilityBindings[]"
        ):
            _fail("CAPABILITY_BINDING_INVALID", "Binding package identity mismatch")
        matching_exports = [
            export
            for export in _array(
                _required(dep, "callableExports", "dependencyClosure[]"),
                "callableExports",
            )
            if export["id"] == callable_id
        ]
        if len(matching_exports) != 1 or (
            matching_exports[0]["owner"] != binding["owner"]
            or matching_exports[0]["kind"] != binding["kind"]
        ):
            _fail("CAPABILITY_BINDING_INVALID", "Callable export missing or ambiguous")
        if binding["kind"] == "observation" and binding["effect"] != "READ":
            _fail("CAPABILITY_BINDING_INVALID", "observation must be READ")
        exports = _schema_exports(dep)
        for field_name in ("inputSchemaRef", "outputSchemaRef"):
            ref = _text(binding, field_name, "capabilityBindings[]")
            if ref not in exports:
                _fail(
                    "CAPABILITY_BINDING_INVALID",
                    f"{field_name} does not resolve inside its dependency",
                )
        seen_callables.add((dependency_id, callable_id))
        bindings[cap] = MappingProxyType(dict(binding))
    return bindings
