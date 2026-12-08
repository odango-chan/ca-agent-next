"""SR-004/005/006 D1b-2: formal Assurance projection, residency and consumption.

Scope of this private module:

* validate a Compiler ``/2`` Runtime Artifact together with the installed
  Provider/Owner/Host-Context package snapshots into a :class:`ValidatedAssurance`
  projection;
* prove the Artifact belongs to the packaged Skill (source↔artifact pairing);
* build the typed ``when`` program exactly once through an injected
  :class:`CheckedExprRuntime` port;
* expose a stable assurance identity digest so a bound Run can pin the exact
  Assurance it was resolved against.

It does **not** activate anything, dispatch any Action, or call the Compiler.
``SkillCatalog.activate_assured`` is the only admission path, and it re-validates
the projection before residency.

Official-input boundary: this module can be exercised with clearly labelled
fixtures, but SR-004 AC-004-03/04/06B, SR-005 AC-005-02/05 and SR-006 AC-006-05
stay BLOCKED until the formal same-batch Skill Bundle and the installed
Owner ``/2`` Interface / Host Context / Provider packages are published.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Protocol

from .importer import SkillImportCandidate

if TYPE_CHECKING:  # pragma: no cover - 仅类型标注，不产生运行时 import
    # The isolation contract (SR-004 AC-004-05) requires the Importer's runtime
    # dependency closure to stay Compiler-free. This module is reachable from
    # ``skills.catalog``, so it must not import the /2 reader at runtime; it only
    # reads the already-validated layout by attribute.
    from ._compiler2_artifact import (
        Compiler2ArtifactLayout,
        Compiler2ContextBinding,
        Compiler2EvidenceGuaranteeBinding,
        Compiler2RequestSchemaLayout,
        Compiler2ScriptBinding,
        Compiler2SkillLayout,
        Compiler2WhenLayout,
    )

__all__ = [
    "ASSURANCE_ERROR_CODES",
    "AssuranceBindingView",
    "AssuranceError",
    "AssuranceIdentity",
    "ArtifactIdentity",
    "CheckedExprRuntime",
    "DependencyPin",
    "InstalledPackage",
    "LoadedWhenProgram",
    "RequestSchemaProjection",
    "ValidatedAssurance",
    "WhenProgramProjection",
    "assurance_digest",
    "validate_assurance",
]

#: Digest domain separator so an assurance identity digest can never be
#: confused with a manifest/output digest of the same bytes.
_DIGEST_DOMAIN = b"ca-agent-next/assurance-identity/1\n"


class AssuranceErrorCode:
    """Stable private diagnostics for the Assurance projection.

    These are NOT Compiler wire codes and NOT new public contracts. They are the
    fail-closed vocabulary of this module; :class:`AssuranceError` carries one.
    """

    # Artifact ↔ packaged Skill pairing (SR-004 AC-004-03 source association).
    ARTIFACT_INVALID = "ASSURANCE_ARTIFACT_INVALID"
    SKILL_NAME_MISMATCH = "ASSURANCE_SKILL_NAME_MISMATCH"
    SOURCE_UNBOUND = "ASSURANCE_SOURCE_UNBOUND"
    # Installed Provider/Owner/Host-Context identity (AC-004-04).
    DEPENDENCY_NOT_INSTALLED = "ASSURANCE_DEPENDENCY_NOT_INSTALLED"
    DEPENDENCY_IDENTITY_MISMATCH = "ASSURANCE_DEPENDENCY_IDENTITY_MISMATCH"
    DEPENDENCY_EXPORT_UNPUBLISHED = "ASSURANCE_DEPENDENCY_EXPORT_UNPUBLISHED"
    # RequestSchema closure (AC-004-03/04).
    REQUEST_SCHEMA_UNREADABLE = "ASSURANCE_REQUEST_SCHEMA_UNREADABLE"
    REQUEST_SCHEMA_ROOT_INVALID = "ASSURANCE_REQUEST_SCHEMA_ROOT_INVALID"
    REQUEST_SCHEMA_RESOURCE_MISSING = "ASSURANCE_REQUEST_SCHEMA_RESOURCE_MISSING"
    REQUEST_SCHEMA_RESOURCE_ESCAPES = "ASSURANCE_REQUEST_SCHEMA_RESOURCE_ESCAPES"
    # when program (AC-005-02).
    WHEN_RUNTIME_UNAVAILABLE = "ASSURANCE_WHEN_RUNTIME_UNAVAILABLE"
    WHEN_PROGRAM_INVALID = "ASSURANCE_WHEN_PROGRAM_INVALID"
    # Procedure / capability scope readiness.
    PROCEDURE_MISSING = "ASSURANCE_PROCEDURE_MISSING"
    PROCEDURE_INVALID = "ASSURANCE_PROCEDURE_INVALID"
    CAPABILITY_SCOPE_EMPTY = "ASSURANCE_CAPABILITY_SCOPE_EMPTY"
    # Component residency.
    NOT_A_PROJECTION = "ASSURANCE_NOT_A_PROJECTION"
    ALREADY_ACTIVE = "ASSURANCE_ALREADY_ACTIVE"


ASSURANCE_ERROR_CODES = frozenset(
    value
    for name, value in vars(AssuranceErrorCode).items()
    if name.isupper() and isinstance(value, str)
)


class AssuranceError(ValueError):
    """Fail-closed Assurance projection error."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.details = dict(details or {})
        super().__init__(f"{code}: {message}")


def _fail(
    code: str, message: str, *, details: Mapping[str, Any] | None = None
) -> None:
    raise AssuranceError(code, message, details=details)


# ---------------------------------------------------------------------------
# Injected ports (no new runtime dependency; no CEL/protobuf in uv.lock)
# ---------------------------------------------------------------------------


class LoadedWhenProgram(Protocol):
    """A ``when`` program deserialized exactly once at import time."""

    def evaluate(
        self,
        event: object,
        typed_input: object | None = None,
    ) -> object:
        """Return a resolver ``WhenEvaluation`` for one Event.

        Must be a pure per-Event evaluation: no cross-Event caching, no file
        reads, no Compiler call.
        """
        ...


class CheckedExprRuntime(Protocol):
    """Port that turns CheckedExpr/DescriptorSet bytes into an executable program.

    The formal implementation is an external CEL runtime (SR-013 AC-013-05). It
    is deliberately injected so this module adds no dependency and so fixtures
    can prove the counting semantics (load once, evaluate per Event) without
    pretending to be the official runtime.
    """

    def load(
        self,
        *,
        checked_expr: bytes,
        descriptor_set: bytes,
        declared_types: tuple[str, ...],
    ) -> LoadedWhenProgram:
        ...


# ---------------------------------------------------------------------------
# Immutable projections
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ArtifactIdentity:
    """Identity of the Compiler ``/2`` Runtime Artifact bytes.

    ``manifest_digest`` and ``output_digests`` are Next-internal tracking facts.
    ``/2`` defines no digest field, so these must never be emitted into a wire
    contract or used as a trust claim; they only let a bound Run prove it pinned
    the same bytes.
    """

    api_version: str
    language_target: str
    generator_name: str
    generator_version: str
    manifest_digest: str
    output_digests: tuple[tuple[str, str], ...]

    def digest(self) -> str:
        return _digest(
            {
                "kind": "artifact",
                "apiVersion": self.api_version,
                "languageTarget": self.language_target,
                "generator": [self.generator_name, self.generator_version],
                "manifest": self.manifest_digest,
                "outputs": [list(item) for item in self.output_digests],
            }
        )


@dataclass(frozen=True, slots=True)
class InstalledPackage:
    """One installed Provider/Owner/Host-Context package snapshot.

    The caller materializes this from the real installed package; this module
    never reads the filesystem. ``exports`` lists the published callable/schema/
    evidence export identifiers the installed package actually declares.
    """

    dependency_id: str
    stable_package_id: str
    version: str
    publisher_id: str
    publisher_kind: str
    callable_exports: frozenset[str] = frozenset()
    schema_exports: frozenset[str] = frozenset()
    evidence_exports: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class DependencyPin:
    """Exact dependency identity proven against an installed package."""

    dependency_id: str
    stable_package_id: str
    version: str
    publisher_id: str
    publisher_kind: str
    callable_exports: tuple[str, ...]
    schema_exports: tuple[str, ...]
    evidence_exports: tuple[str, ...]

    def identity(self) -> tuple[str, ...]:
        return (
            self.dependency_id,
            self.stable_package_id,
            self.version,
            self.publisher_id,
            self.publisher_kind,
        )


@dataclass(frozen=True, slots=True)
class RequestSchemaProjection:
    """Dialect-aware RequestSchema closure, content-addressed and immutable.

    ``root`` is the deep-frozen parsed root document for a G.4 closure and the
    exact external OAS3 location tuple for an OAS3 closure. ``resources`` maps
    artifact path → deep-frozen parsed document.
    """

    source_ref: str
    root_dialect: str
    descriptor_path: str
    root: Any
    root_artifact_path: str | None
    resources: tuple[tuple[str, Any], ...]
    digest: str

    def resource_map(self) -> Mapping[str, Any]:
        return MappingProxyType(dict(self.resources))


@dataclass(frozen=True, slots=True)
class WhenProgramProjection:
    """The ``when`` metadata plus its once-loaded executable program."""

    checked_expr_path: str
    descriptor_set_path: str
    source_path: str
    source_range: tuple[int, int, int, int]
    request_schema_ref: str | None
    digest: str
    program: LoadedWhenProgram = field(repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class AssuranceBindingView:
    """One Capability → Callable binding with its resolved Schema references."""

    capability_id: str
    dependency_id: str
    stable_package_id: str
    owner: str
    callable_id: str
    kind: str
    effect: str
    input_schema_ref: str
    output_schema_ref: str


@dataclass(frozen=True, slots=True)
class AssuranceIdentity:
    """Everything a bound Run must keep pinned to stay on the resolved Assurance."""

    skill_id: str
    artifact_digest: str
    dependency_digests: tuple[tuple[str, str], ...]
    request_schema_digest: str
    when_digest: str | None
    projection_digest: str


@dataclass(frozen=True, slots=True)
class ValidatedAssurance:
    """Immutable, fully validated Assurance projection for exactly one Skill.

    Construct through :func:`validate_assurance`; the module-private token keeps
    the normal API from forging one. As with ``CatalogGeneration`` this is an API
    guard, not a security boundary.
    """

    skill_id: str
    artifact: ArtifactIdentity
    dependencies: Mapping[str, DependencyPin]
    request_schema: RequestSchemaProjection | None
    when: WhenProgramProjection | None
    capability_bindings: Mapping[str, AssuranceBindingView]
    context_bindings: tuple[Compiler2ContextBinding, ...]
    scripts: tuple[Compiler2ScriptBinding, ...]
    evidence_guarantees: tuple[Compiler2EvidenceGuaranteeBinding, ...]
    procedure_digest: str | None
    identity: AssuranceIdentity
    candidate: SkillImportCandidate = field(repr=False, compare=False)
    _token: object | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self._token is not _ASSURANCE_TOKEN:
            raise TypeError(
                "ValidatedAssurance can only be built by validate_assurance"
            )

    @property
    def business_capability_ids(self) -> frozenset[str]:
        """The exact business Capability Scope this Assurance grants."""
        return frozenset(self.capability_bindings)

    def binding_for(self, capability_id: str) -> AssuranceBindingView | None:
        return self.capability_bindings.get(capability_id)


_ASSURANCE_TOKEN = object()


# ---------------------------------------------------------------------------
# Hashing helpers
# ---------------------------------------------------------------------------


def _canonical(value: Any) -> bytes:
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError):
        _fail("ASSURANCE_ARTIFACT_INVALID", "value is not canonicalizable")


def _digest(value: Any) -> str:
    return "sha256:" + hashlib.sha256(_DIGEST_DOMAIN + _canonical(value)).hexdigest()


def _bytes_digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _freeze(value: Any) -> Any:
    """Deep-freeze a parsed JSON document into tuples/mapping proxies."""

    if isinstance(value, dict):
        frozen: dict[str, Any] = {}
        for key, item in value.items():
            if type(key) is not str:
                _fail("ASSURANCE_REQUEST_SCHEMA_ROOT_INVALID", "non-string JSON key")
            frozen[key] = _freeze(item)
        return MappingProxyType(frozen)
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


def assurance_digest(assurance: ValidatedAssurance) -> str:
    """Return the stable identity digest a Run must pin against this Assurance."""
    if type(assurance) is not ValidatedAssurance:
        _fail("ASSURANCE_NOT_A_PROJECTION", "assurance digest requires a projection")
    return assurance.identity.projection_digest


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def validate_assurance(
    candidate: SkillImportCandidate,
    layout: Compiler2ArtifactLayout,
    *,
    manifest_bytes: bytes,
    installed_packages: Mapping[str, InstalledPackage],
    when_runtime: CheckedExprRuntime | None = None,
) -> ValidatedAssurance:
    """Build the validated Assurance projection for one packaged Skill.

    Fail-closed order (all checks precede any residency):

    1. ``candidate`` is a real :class:`SkillImportCandidate`.
    2. Artifact bytes → :class:`ArtifactIdentity` (manifest + per-output digests).
    3. The Artifact declares this Skill, and its ``sourceFiles`` belong to it.
    4. Every dependency in the closure matches an installed package identity and
       every referenced export is actually published by it.
    5. RequestSchema closure is readable, root/resource roles hold, and the root
       is a parseable JSON Schema document.
    6. The compiled Procedure exists and is a parseable ``/2`` procedure document
       with a declared ``start`` node.
    7. ``when`` metadata is internally consistent and its program loads exactly
       once through the injected runtime (absent runtime = fail closed).
    8. The Projection has a non-empty business Capability Scope.
    """
    if type(candidate) is not SkillImportCandidate:
        _fail("ASSURANCE_NOT_A_PROJECTION", "assurance requires an import candidate")
    if not _is_layout_index(layout):
        _fail("ASSURANCE_ARTIFACT_INVALID", "assurance requires a /2 layout index")
    if not isinstance(installed_packages, Mapping):
        _fail("ASSURANCE_DEPENDENCY_NOT_INSTALLED", "installed packages mapping required")

    skill_id = candidate.skill_id
    compiled = layout.skills.get(skill_id)
    if compiled is None:
        _fail(
            "ASSURANCE_SKILL_NAME_MISMATCH",
            "artifact does not declare this Skill",
            details={"skillId": skill_id},
        )

    artifact = _artifact_identity(manifest_bytes, layout)
    _require_own_sources(manifest_bytes, skill_id)
    dependencies = _reconcile_dependencies(
        manifest_bytes, compiled, installed_packages
    )
    request_schema = _project_request_schema(compiled, dependencies, layout)
    procedure_digest = _require_procedure(compiled, layout)
    when = _project_when(
        compiled, layout, request_schema=request_schema, runtime=when_runtime
    )
    capability_bindings = _project_bindings(compiled, dependencies)
    if not capability_bindings:
        _fail(
            "ASSURANCE_CAPABILITY_SCOPE_EMPTY",
            "validated Assurance grants no business Capability Scope",
            details={"skillId": skill_id},
        )
    identity = _identity(
        skill_id,
        artifact,
        dependencies,
        request_schema,
        when,
        procedure_digest,
        capability_bindings,
    )
    return ValidatedAssurance(
        skill_id=skill_id,
        artifact=artifact,
        dependencies=MappingProxyType(dependencies),
        request_schema=request_schema,
        when=when,
        capability_bindings=MappingProxyType(capability_bindings),
        context_bindings=tuple(compiled.context_bindings.values()),
        scripts=tuple(compiled.scripts.values()),
        evidence_guarantees=compiled.evidence_guarantees,
        procedure_digest=procedure_digest,
        identity=identity,
        candidate=candidate,
        _token=_ASSURANCE_TOKEN,
    )


def _is_layout_index(value: object) -> bool:
    """Structural check for a ``Compiler2ArtifactLayout`` without importing it.

    The /2 reader is deliberately outside this module's runtime dependency
    closure (SR-004 AC-004-05), so the layout is recognised by its frozen public
    shape: a ``skills`` mapping of Skill layouts plus an ``output_files`` mapping
    of bytes.
    """
    skills = getattr(value, "skills", None)
    output_files = getattr(value, "output_files", None)
    if not isinstance(skills, Mapping) or not isinstance(output_files, Mapping):
        return False
    return all(
        type(path) is str and type(data) is bytes
        for path, data in output_files.items()
    )


def _artifact_identity(
    manifest_bytes: bytes, layout: Compiler2ArtifactLayout
) -> ArtifactIdentity:
    if type(manifest_bytes) is not bytes or not manifest_bytes:
        _fail("ASSURANCE_ARTIFACT_INVALID", "manifest bytes required")
    try:
        document = json.loads(manifest_bytes.decode("utf-8"))
    except (ValueError, UnicodeError):
        _fail("ASSURANCE_ARTIFACT_INVALID", "manifest is not valid UTF-8 JSON")
    if type(document) is not dict:
        _fail("ASSURANCE_ARTIFACT_INVALID", "manifest root must be an object")
    generator = document.get("generator")
    if type(generator) is not dict:
        _fail("ASSURANCE_ARTIFACT_INVALID", "manifest generator is missing")
    outputs = tuple(
        sorted(
            (path, _bytes_digest(data)) for path, data in layout.output_files.items()
        )
    )
    return ArtifactIdentity(
        api_version=str(document.get("apiVersion", "")),
        language_target=str(document.get("languageTarget", "")),
        generator_name=str(generator.get("name", "")),
        generator_version=str(generator.get("version", "")),
        manifest_digest=_bytes_digest(manifest_bytes),
        output_digests=outputs,
    )


def _require_own_sources(manifest_bytes: bytes, skill_id: str) -> None:
    try:
        document = json.loads(manifest_bytes.decode("utf-8"))
    except (ValueError, UnicodeError):
        _fail("ASSURANCE_ARTIFACT_INVALID", "manifest is not valid UTF-8 JSON")
    skills = document.get("skills") if type(document) is dict else None
    if type(skills) is not list:
        _fail("ASSURANCE_ARTIFACT_INVALID", "manifest has no Skill list")
    for item in skills:
        if type(item) is not dict or item.get("name") != skill_id:
            continue
        sources = item.get("sourceFiles")
        if type(sources) is not list or not sources:
            _fail("ASSURANCE_SOURCE_UNBOUND", "Skill declares no source files")
        if not any(
            type(path) is str and path.startswith(f"skills/{skill_id}/")
            for path in sources
        ):
            _fail(
                "ASSURANCE_SOURCE_UNBOUND",
                "artifact sources do not belong to this Skill package",
                details={"skillId": skill_id},
            )
        return
    _fail("ASSURANCE_SKILL_NAME_MISMATCH", "artifact does not declare this Skill")


def _reconcile_dependencies(
    manifest_bytes: bytes,
    compiled: Compiler2SkillLayout,
    installed_packages: Mapping[str, InstalledPackage],
) -> dict[str, DependencyPin]:
    try:
        document = json.loads(manifest_bytes.decode("utf-8"))
    except (ValueError, UnicodeError):
        _fail("ASSURANCE_ARTIFACT_INVALID", "manifest is not valid UTF-8 JSON")
    closure = document.get("dependencyClosure") if type(document) is dict else None
    if type(closure) is not list:
        _fail("ASSURANCE_ARTIFACT_INVALID", "manifest has no dependency closure")

    pinned: dict[str, DependencyPin] = {}
    for dependency in closure:
        if type(dependency) is not dict:
            _fail("ASSURANCE_ARTIFACT_INVALID", "dependency entry is not an object")
        dependency_id = dependency.get("dependencyId")
        if type(dependency_id) is not str or not dependency_id:
            _fail("ASSURANCE_ARTIFACT_INVALID", "dependency alias is invalid")
        installed = installed_packages.get(dependency_id)
        if installed is None:
            _fail(
                "ASSURANCE_DEPENDENCY_NOT_INSTALLED",
                "dependency is not installed",
                details={"dependencyId": dependency_id},
            )
        expected = (
            dependency.get("stablePackageId"),
            dependency.get("version"),
            (dependency.get("publisher") or {}).get("id"),
            (dependency.get("publisher") or {}).get("kind"),
        )
        actual = (
            installed.stable_package_id,
            installed.version,
            installed.publisher_id,
            installed.publisher_kind,
        )
        if expected != actual:
            _fail(
                "ASSURANCE_DEPENDENCY_IDENTITY_MISMATCH",
                "installed package identity differs from the artifact closure",
                details={
                    "dependencyId": dependency_id,
                    "expected": [str(item) for item in expected],
                    "installed": [str(item) for item in actual],
                },
            )
        callables = tuple(
            sorted(
                export.get("id", "")
                for export in dependency.get("callableExports") or []
                if type(export) is dict
            )
        )
        schemas = tuple(
            sorted(
                export.get("id", "")
                for export in dependency.get("schemaExports") or []
                if type(export) is dict
            )
        )
        evidence = tuple(
            sorted(
                export.get("id", "")
                for export in dependency.get("evidenceGuaranteeExports") or []
                if type(export) is dict
            )
        )
        _require_published(
            dependency_id, "callable", callables, installed.callable_exports
        )
        _require_published(
            dependency_id, "schema", schemas, installed.schema_exports
        )
        _require_published(
            dependency_id, "evidence", evidence, installed.evidence_exports
        )
        pinned[dependency_id] = DependencyPin(
            dependency_id=dependency_id,
            stable_package_id=installed.stable_package_id,
            version=installed.version,
            publisher_id=installed.publisher_id,
            publisher_kind=installed.publisher_kind,
            callable_exports=callables,
            schema_exports=schemas,
            evidence_exports=evidence,
        )

    # Every binding/context/evidence target must already be an installed export.
    for binding in compiled.capability_bindings.values():
        pin = pinned.get(binding["dependencyId"])
        if pin is None or binding["callableId"] not in pin.callable_exports:
            _fail(
                "ASSURANCE_DEPENDENCY_EXPORT_UNPUBLISHED",
                "Capability binding references an unpublished Callable export",
                details={"capabilityId": binding["capabilityId"]},
            )
    for context in compiled.context_bindings.values():
        pin = pinned.get(context.dependency_id)
        if pin is None or context.schema_id not in pin.schema_exports:
            _fail(
                "ASSURANCE_DEPENDENCY_EXPORT_UNPUBLISHED",
                "Context binding references an unpublished Schema export",
                details={"context": context.name},
            )
    for guarantee in compiled.evidence_guarantees:
        pin = pinned.get(guarantee.dependency_id)
        if pin is None or guarantee.export_id not in pin.evidence_exports:
            _fail(
                "ASSURANCE_DEPENDENCY_EXPORT_UNPUBLISHED",
                "Evidence guarantee references an unpublished export",
                details={"predicateId": guarantee.predicate_id},
            )
    return pinned


def _require_published(
    dependency_id: str,
    kind: str,
    declared: tuple[str, ...],
    installed: frozenset[str],
) -> None:
    missing = [item for item in declared if item not in installed]
    if missing:
        _fail(
            "ASSURANCE_DEPENDENCY_EXPORT_UNPUBLISHED",
            "artifact claims an export the installed package does not publish",
            details={
                "dependencyId": dependency_id,
                "exportKind": kind,
                "missing": missing,
            },
        )


def _project_request_schema(
    compiled: Compiler2SkillLayout,
    dependencies: Mapping[str, DependencyPin],
    layout: Compiler2ArtifactLayout,
) -> RequestSchemaProjection | None:
    schema = compiled.request_schema
    if schema is None:
        return None
    if schema.root_dialect == "g4":
        return _project_g4(schema, layout)
    return _project_oas3(schema, dependencies)


def _project_g4(
    schema: Compiler2RequestSchemaLayout, layout: Compiler2ArtifactLayout
) -> RequestSchemaProjection:
    root_path = schema.root_artifact_path
    if root_path is None:
        _fail("ASSURANCE_REQUEST_SCHEMA_ROOT_INVALID", "G.4 closure has no root path")
    documents: list[tuple[str, Any]] = []
    for path in (root_path, *schema.resource_paths):
        raw = layout.output_files.get(path)
        if type(raw) is not bytes or not raw:
            _fail(
                "ASSURANCE_REQUEST_SCHEMA_RESOURCE_MISSING",
                "G.4 RequestSchema closure file is missing from the artifact",
                details={"path": path},
            )
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeError):
            _fail(
                "ASSURANCE_REQUEST_SCHEMA_UNREADABLE",
                "G.4 RequestSchema closure contains non-JSON bytes",
                details={"path": path},
            )
        if type(parsed) is not dict:
            _fail(
                "ASSURANCE_REQUEST_SCHEMA_ROOT_INVALID",
                "a G.4 RequestSchema node must be a JSON object",
                details={"path": path},
            )
        documents.append((path, _freeze(parsed)))
    by_path = dict(documents)
    root = by_path[root_path]
    resources = tuple(documents[1:])
    digest = _digest(
        {
            "kind": "request-schema-g4",
            "sourceRef": schema.source_ref,
            "root": _thaw(root),
            "resources": [[path, _thaw(doc)] for path, doc in resources],
        }
    )
    return RequestSchemaProjection(
        source_ref=schema.source_ref,
        root_dialect=schema.root_dialect,
        descriptor_path=schema.descriptor_path,
        root=root,
        root_artifact_path=root_path,
        resources=resources,
        digest=digest,
    )


def _project_oas3(
    schema: Compiler2RequestSchemaLayout,
    dependencies: Mapping[str, DependencyPin],
) -> RequestSchemaProjection:
    location = dict(schema.root_location)
    dependency_id = location.get("dependencyId", "")
    pin = dependencies.get(dependency_id)
    if pin is None:
        _fail(
            "ASSURANCE_REQUEST_SCHEMA_RESOURCE_ESCAPES",
            "OAS3 root references a dependency outside the pinned closure",
            details={"dependencyId": dependency_id},
        )
    if not pin.schema_exports:
        _fail(
            "ASSURANCE_REQUEST_SCHEMA_RESOURCE_MISSING",
            "OAS3 root dependency publishes no Schema export",
            details={"dependencyId": dependency_id},
        )
    if not schema.resource_keys:
        _fail(
            "ASSURANCE_REQUEST_SCHEMA_RESOURCE_MISSING",
            "OAS3 RequestSchema closure is empty",
        )
    root_key = (
        location.get("dependencyId"),
        location.get("sourceFile"),
        location.get("pointer"),
    )
    if root_key not in schema.resource_keys:
        _fail(
            "ASSURANCE_REQUEST_SCHEMA_RESOURCE_MISSING",
            "OAS3 closure does not contain its own root",
        )
    digest = _digest(
        {
            "kind": "request-schema-oas3",
            "sourceRef": schema.source_ref,
            "root": list(root_key),
            "resources": [list(key) for key in schema.resource_keys],
        }
    )
    return RequestSchemaProjection(
        source_ref=schema.source_ref,
        root_dialect=schema.root_dialect,
        descriptor_path=schema.descriptor_path,
        root=MappingProxyType(dict(location)),
        root_artifact_path=None,
        resources=(),
        digest=digest,
    )


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


def _require_procedure(
    compiled: Compiler2SkillLayout, layout: Compiler2ArtifactLayout
) -> str:
    path = compiled.procedure_path
    if path is None:
        _fail(
            "ASSURANCE_PROCEDURE_MISSING",
            "Assurance Skill has no compiled deterministic Procedure",
            details={"skillId": compiled.name},
        )
    raw = layout.output_files.get(path)
    if type(raw) is not bytes or not raw:
        _fail("ASSURANCE_PROCEDURE_INVALID", "compiled Procedure bytes are missing")
    try:
        document = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError):
        _fail("ASSURANCE_PROCEDURE_INVALID", "compiled Procedure is not JSON")
    if type(document) is not dict:
        _fail("ASSURANCE_PROCEDURE_INVALID", "compiled Procedure root must be an object")
    start = document.get("start")
    nodes = document.get("nodes")
    if type(start) is not str or not start or type(nodes) is not dict or not nodes:
        _fail(
            "ASSURANCE_PROCEDURE_INVALID",
            "compiled Procedure has no start node or node map",
        )
    if start not in nodes:
        _fail(
            "ASSURANCE_PROCEDURE_INVALID",
            "compiled Procedure start does not name a declared node",
        )
    for name, node in nodes.items():
        if type(name) is not str or type(node) is not dict or not node:
            _fail("ASSURANCE_PROCEDURE_INVALID", "compiled Procedure node is invalid")
        unknown = set(node) - {
            "precondition",
            "operation",
            "observation",
            "postcondition",
        }
        if unknown:
            _fail(
                "ASSURANCE_PROCEDURE_INVALID",
                "compiled Procedure node has an unknown stage",
                details={"node": name, "unknown": sorted(unknown)},
            )
    digest = _bytes_digest(raw)
    # Validate the shape, then digest the canonical document too so node order in
    # the emitted bytes cannot silently change the pinned identity.
    return _digest({"kind": "procedure", "bytes": digest, "document": document})


def _project_when(
    compiled: Compiler2SkillLayout,
    layout: Compiler2ArtifactLayout,
    *,
    request_schema: RequestSchemaProjection | None,
    runtime: CheckedExprRuntime | None,
) -> WhenProgramProjection | None:
    when = compiled.when
    if when is None:
        return None
    if runtime is None:
        # Fail closed: a declared when program must never be ignored, and this
        # module has no CEL runtime of its own.
        _fail(
            "ASSURANCE_WHEN_RUNTIME_UNAVAILABLE",
            "artifact declares a when program but no CheckedExpr runtime is installed",
            details={"skillId": compiled.name},
        )
    if request_schema is not None and when.request_schema_ref is not None:
        if when.request_schema_ref != request_schema.source_ref:
            _fail(
                "ASSURANCE_WHEN_PROGRAM_INVALID",
                "when RequestSchema reference differs from the projected schema",
            )
    checked = _when_bytes(when, layout, when.checked_expr_path)
    descriptor = _when_bytes(when, layout, when.descriptor_set_path)
    declared_types = _declared_types(request_schema)
    try:
        program = runtime.load(
            checked_expr=checked,
            descriptor_set=descriptor,
            declared_types=declared_types,
        )
    except Exception as exc:  # noqa: BLE001 - a broken program is fail-closed
        _fail(
            "ASSURANCE_WHEN_PROGRAM_INVALID",
            "when program could not be loaded",
            details={"reason": type(exc).__name__},
        )
    if program is None or not hasattr(program, "evaluate"):
        _fail(
            "ASSURANCE_WHEN_PROGRAM_INVALID",
            "CheckedExpr runtime returned no evaluable program",
        )
    digest = _digest(
        {
            "kind": "when",
            "checked": _bytes_digest(checked),
            "descriptor": _bytes_digest(descriptor),
            "sourcePath": when.source_path,
            "sourceRange": list(when.source_range),
            "requestSchemaRef": when.request_schema_ref,
            "types": list(declared_types),
        }
    )
    return WhenProgramProjection(
        checked_expr_path=when.checked_expr_path,
        descriptor_set_path=when.descriptor_set_path,
        source_path=when.source_path,
        source_range=when.source_range,
        request_schema_ref=when.request_schema_ref,
        digest=digest,
        program=program,
    )


def _when_bytes(
    when: Compiler2WhenLayout, layout: Compiler2ArtifactLayout, path: str
) -> bytes:
    raw = layout.output_files.get(path)
    if type(raw) is not bytes or not raw:
        _fail(
            "ASSURANCE_WHEN_PROGRAM_INVALID",
            "when program bytes are missing",
            details={"path": path},
        )
    return raw


def _declared_types(request_schema: RequestSchemaProjection | None) -> tuple[str, ...]:
    if request_schema is None or request_schema.root_dialect != "g4":
        return ()
    root = request_schema.root
    types: list[str] = []
    if isinstance(root, Mapping):
        properties = root.get("properties")
        if isinstance(properties, Mapping):
            types.extend(sorted(key for key in properties if type(key) is str))
    return tuple(types)


def _project_bindings(
    compiled: Compiler2SkillLayout,
    dependencies: Mapping[str, DependencyPin],
) -> dict[str, AssuranceBindingView]:
    bindings: dict[str, AssuranceBindingView] = {}
    for capability_id, binding in compiled.capability_bindings.items():
        pin = dependencies.get(binding["dependencyId"])
        if pin is None:
            _fail(
                "ASSURANCE_DEPENDENCY_NOT_INSTALLED",
                "binding dependency is not pinned",
                details={"capabilityId": capability_id},
            )
        for field_name in ("inputSchemaRef", "outputSchemaRef"):
            if binding[field_name] not in pin.schema_exports:
                _fail(
                    "ASSURANCE_DEPENDENCY_EXPORT_UNPUBLISHED",
                    "binding Schema reference is not a published export",
                    details={
                        "capabilityId": capability_id,
                        "field": field_name,
                    },
                )
        bindings[capability_id] = AssuranceBindingView(
            capability_id=capability_id,
            dependency_id=binding["dependencyId"],
            stable_package_id=binding["stablePackageId"],
            owner=binding["owner"],
            callable_id=binding["callableId"],
            kind=binding["kind"],
            effect=binding["effect"],
            input_schema_ref=binding["inputSchemaRef"],
            output_schema_ref=binding["outputSchemaRef"],
        )
    return bindings


def _identity(
    skill_id: str,
    artifact: ArtifactIdentity,
    dependencies: Mapping[str, DependencyPin],
    request_schema: RequestSchemaProjection | None,
    when: WhenProgramProjection | None,
    procedure_digest: str,
    bindings: Mapping[str, AssuranceBindingView],
) -> AssuranceIdentity:
    dependency_digests = tuple(
        sorted((alias, pin.identity()[0] + "|" + _digest(list(pin.identity())))
               for alias, pin in dependencies.items())
    )
    request_schema_digest = request_schema.digest if request_schema else ""
    projection_digest = _digest(
        {
            "kind": "assurance-projection",
            "skillId": skill_id,
            "artifact": artifact.digest(),
            "dependencies": [[alias, digest] for alias, digest in dependency_digests],
            "requestSchema": request_schema_digest,
            "when": when.digest if when else None,
            "procedure": procedure_digest,
            "bindings": [
                [
                    view.capability_id,
                    view.callable_id,
                    view.kind,
                    view.effect,
                    view.input_schema_ref,
                    view.output_schema_ref,
                ]
                for view in sorted(bindings.values(), key=lambda item: item.capability_id)
            ],
        }
    )
    return AssuranceIdentity(
        skill_id=skill_id,
        artifact_digest=artifact.digest(),
        dependency_digests=dependency_digests,
        request_schema_digest=request_schema_digest,
        when_digest=when.digest if when else None,
        projection_digest=projection_digest,
    )
