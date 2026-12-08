"""SR-007 issue #58-D: consume a Provider Runtime Bindings sidecar (fail-closed).

This is the Host-side counterpart of the Provider's generated
``runtime-bindings.yaml``. It proves, from the *installed Provider package* itself,
that each Capability the Assurance authorises has a published mutation binding
whose Owner Callable identity, Effect, scope fields and commit-proof wiring are
exactly what the Host is about to rely on.

Why this exists: before the Provider published a qualified sidecar, the Host could
only tell "the Provider did not publish a mutation binding" apart from "the Owner
has no contract" by reading the Owner package. This module closes the other half:
it reads the *Provider* publication and refuses a binding that is missing, whose
Effect disagrees, whose Owner callable is not the published one, whose scope is
not derivable from the Host's ActionScope, or which cannot carry an original
Invocation identity.

It performs no dispatch. Pure parsing and cross-checking.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .owner_invocation import HOST_CONTEXT_FIELDS, HOST_CONTEXT

__all__ = [
    "RUNTIME_BINDINGS_CODES",
    "RuntimeBinding",
    "RuntimeBindingCode",
    "RuntimeBindingError",
    "RuntimeBindingsPackage",
    "load_runtime_bindings",
    "required_host_context_fields",
    "require_mutation_binding",
]

SIDECAR_API_VERSION = "ca.tool-provider-runtime-bindings/v1"
SIDECAR_FILE = "runtime-bindings.yaml"


class RuntimeBindingCode:
    """Stable fail-closed diagnostics of the Provider binding preflight."""

    SIDECAR_INVALID = "RUNTIME_BINDINGS_INVALID"
    API_VERSION_MISMATCH = "RUNTIME_BINDINGS_API_VERSION_MISMATCH"
    BINDING_MISSING = "RUNTIME_BINDING_MISSING"
    DUPLICATE_BINDING = "RUNTIME_BINDING_DUPLICATE"
    EFFECT_MISMATCH = "RUNTIME_BINDING_EFFECT_MISMATCH"
    CALLABLE_MISMATCH = "RUNTIME_BINDING_CALLABLE_MISMATCH"
    CAPABILITY_MISMATCH = "RUNTIME_BINDING_CAPABILITY_MISMATCH"
    OWNER_CONTRACT_MISMATCH = "RUNTIME_BINDING_OWNER_CONTRACT_MISMATCH"
    SCOPE_FIELD_UNUSABLE = "RUNTIME_BINDING_SCOPE_FIELD_UNUSABLE"
    INVOCATION_IDENTITY_MISSING = "RUNTIME_BINDING_INVOCATION_IDENTITY_MISSING"
    COMMIT_PROOF_MISSING = "RUNTIME_BINDING_COMMIT_PROOF_MISSING"
    SCHEMA_MISSING = "RUNTIME_BINDING_SCHEMA_MISSING"
    FILE_UNVERIFIED = "RUNTIME_BINDING_FILE_UNVERIFIED"


RUNTIME_BINDINGS_CODES = frozenset(
    value
    for name, value in vars(RuntimeBindingCode).items()
    if name.isupper() and isinstance(value, str)
)

#: Arguments whose value must come from the original Invocation, never the caller.
REQUIRED_INVOCATION_FIELDS = ("originalInvocationId",)


class RuntimeBindingError(ValueError):
    """Fail-closed binding rejection; never a business outcome."""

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


def _fail(code: str, message: str, **details: Any) -> None:
    raise RuntimeBindingError(code, message, details=details)


@dataclass(frozen=True, slots=True)
class RuntimeBinding:
    """One published Provider runtime binding, reduced to what the Host checks."""

    runtime_binding_id: str
    runtime_operation_id: str
    backend_operation_id: str
    owner_callable_id: str
    effect: str
    capability_id: str
    input_schema_ref: str
    output_schema_ref: str
    owner_outcomes: tuple[str, ...] = ()
    scope_arguments: Mapping[str, str] = field(default_factory=dict)
    host_fields: tuple[str, ...] = ()
    required_host_fields: tuple[str, ...] = ()
    host_field_sources: Mapping[str, str] = field(default_factory=dict)
    host_invocation_version: str = ""
    commit_proof_mode: str = ""
    receipt_schema: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class RuntimeBindingsPackage:
    """A validated Provider Runtime Bindings sidecar."""

    api_version: str
    provider_id: str
    provider_version: str
    owner_stable_id: str
    owner_version: str
    owner_publication_digest: str
    owner_manifest_digest: str
    owner_operation_count: int
    bindings: Mapping[str, RuntimeBinding]
    files: Mapping[str, str]
    raw: Mapping[str, Any] = field(default_factory=dict)

    def mutation_bindings(self) -> tuple[RuntimeBinding, ...]:
        return tuple(
            binding
            for binding in self.bindings.values()
            if binding.effect == "MUTATION"
        )

    def read_bindings(self) -> tuple[RuntimeBinding, ...]:
        return tuple(
            binding for binding in self.bindings.values() if binding.effect != "MUTATION"
        )


def _require_mapping(value: Any, what: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        _fail(RuntimeBindingCode.SIDECAR_INVALID, f"{what} is not a mapping")
    return value


def _require_text(value: Any, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        _fail(RuntimeBindingCode.SIDECAR_INVALID, f"{what} is missing or empty")
    return value


def load_runtime_bindings(document: Any) -> RuntimeBindingsPackage:
    """Validate a parsed sidecar document and index it by Owner Callable identity."""
    root = _require_mapping(document, "runtime bindings document")
    api_version = _require_text(root.get("apiVersion"), "apiVersion")
    if api_version != SIDECAR_API_VERSION:
        _fail(
            RuntimeBindingCode.API_VERSION_MISMATCH,
            f"unsupported runtime binding apiVersion {api_version!r}",
            apiVersion=api_version,
        )
    provider_id = _require_text(root.get("providerId"), "providerId")
    provider_version = _require_text(root.get("providerVersion"), "providerVersion")

    contract = _require_mapping(root.get("ownerContract"), "ownerContract")
    owner_stable_id = _require_text(contract.get("stableId"), "ownerContract.stableId")
    owner_version = _require_text(contract.get("version"), "ownerContract.version")
    owner_publication_digest = _require_text(
        contract.get("publicationDigest"), "ownerContract.publicationDigest"
    )
    owner_manifest_digest = _require_text(
        contract.get("manifestDigest"), "ownerContract.manifestDigest"
    )
    operation_count = contract.get("operations")
    if not isinstance(operation_count, int) or operation_count <= 0:
        _fail(
            RuntimeBindingCode.SIDECAR_INVALID,
            "ownerContract.operations must be a positive integer",
        )

    files: dict[str, str] = {}
    for entry in root.get("files") or ():
        record = _require_mapping(entry, "files entry")
        path = _require_text(record.get("path"), "files[].path")
        digest = _require_text(record.get("sha256"), "files[].sha256")
        files[path] = digest

    raw_bindings = root.get("bindings")
    if not isinstance(raw_bindings, list) or not raw_bindings:
        _fail(RuntimeBindingCode.SIDECAR_INVALID, "bindings must be a non-empty list")

    bindings: dict[str, RuntimeBinding] = {}
    for entry in raw_bindings:
        record = _require_mapping(entry, "binding")
        binding = _parse_binding(record, files)
        if binding.owner_callable_id in bindings:
            _fail(
                RuntimeBindingCode.DUPLICATE_BINDING,
                f"duplicate binding for {binding.owner_callable_id}",
                callableId=binding.owner_callable_id,
            )
        bindings[binding.owner_callable_id] = binding

    return RuntimeBindingsPackage(
        api_version=api_version,
        provider_id=provider_id,
        provider_version=provider_version,
        owner_stable_id=owner_stable_id,
        owner_version=owner_version,
        owner_publication_digest=owner_publication_digest,
        owner_manifest_digest=owner_manifest_digest,
        owner_operation_count=operation_count,
        bindings=bindings,
        files=files,
        raw=root,
    )


def _parse_binding(
    record: Mapping[str, Any], files: Mapping[str, str]
) -> RuntimeBinding:
    binding_id = _require_text(record.get("runtimeBindingId"), "runtimeBindingId")
    operation_id = _require_text(
        record.get("runtimeOperationId"), "runtimeOperationId"
    )
    backend_id = _require_text(
        record.get("backendOperationId"), "backendOperationId"
    )
    callable_id = _require_text(record.get("ownerCallableId"), "ownerCallableId")
    effect = _require_text(record.get("effect"), "effect")
    if effect not in ("MUTATION", "READ"):
        _fail(
            RuntimeBindingCode.SIDECAR_INVALID,
            f"{callable_id}: unsupported effect {effect!r}",
            callableId=callable_id,
        )
    capability_id = _require_text(record.get("capabilityId"), "capabilityId")

    input_ref = _require_text(
        _require_mapping(record.get("inputSchema"), "inputSchema").get("$ref"),
        "inputSchema.$ref",
    )
    output_ref = _require_text(
        _require_mapping(record.get("outputSchema"), "outputSchema").get("$ref"),
        "outputSchema.$ref",
    )
    for reference in (input_ref, output_ref):
        if reference not in files:
            _fail(
                RuntimeBindingCode.FILE_UNVERIFIED,
                f"{callable_id}: Schema {reference} has no digest entry",
                callableId=callable_id,
                path=reference,
            )

    # A MUTATION binding must carry a Host invocation contract. A READ binding may
    # legitimately omit it: a read has no original Invocation identity and no
    # mutation scope to fill, so requiring it would reject the published evidence
    # read for the wrong reason.
    scope_arguments: dict[str, str] = {}
    host_fields: tuple[str, ...] = ()
    required_host_fields: tuple[str, ...] = ()
    field_sources: dict[str, str] = {}
    host_invocation_version = ""
    raw_invocation = record.get("hostInvocation")
    if raw_invocation is not None:
        invocation = _require_mapping(raw_invocation, "hostInvocation")
        # The Provider's typed-MAS invoke frame requires the exact private Host
        # scope version on every ``hostInvocation``; carrying it from the published
        # binding keeps the Host from inventing a contract constant of its own.
        raw_version = invocation.get("version")
        if effect == "MUTATION" or raw_version is not None:
            host_invocation_version = _require_text(
                raw_version, "hostInvocation.version"
            )
        for argument in invocation.get("arguments") or ():
            item = _require_mapping(argument, "hostInvocation.arguments entry")
            name = _require_text(item.get("argument"), "arguments[].argument")
            scope_field = _require_text(
                item.get("scopeField"), "arguments[].scopeField"
            )
            scope_arguments[name] = scope_field
        field_entries = tuple(
            _require_mapping(item, "hostInvocation.fields entry")
            for item in (invocation.get("fields") or ())
        )
        field_names: list[str] = []
        required_names: list[str] = []
        field_sources: dict[str, str] = {}
        for item in field_entries:
            name = _require_text(item.get("name"), "fields[].name")
            if name in field_sources:
                _fail(
                    RuntimeBindingCode.SIDECAR_INVALID,
                    f"{callable_id}: duplicate hostInvocation field {name!r}",
                    callableId=callable_id,
                )
            # The source decides where the value comes from: a HOST_CONTEXT field
            # is filled from the verified Run scope, the original invocation id is
            # derived. A field without a source cannot be projected.
            source = _require_text(
                item.get("source"), f"hostInvocation.fields[{name}].source"
            )
            if source not in (HOST_CONTEXT, "DERIVED_ORIGINAL_INVOCATION_ID"):
                _fail(
                    RuntimeBindingCode.SIDECAR_INVALID,
                    f"{callable_id}: hostInvocation field {name!r} has an "
                    f"unsupported source {source!r}",
                    callableId=callable_id,
                )
            field_names.append(name)
            field_sources[name] = source
            if item.get("required") is not False:
                required_names.append(name)
        host_fields = tuple(field_names)
        required_host_fields = tuple(required_names)
    elif effect == "MUTATION":
        _fail(
            RuntimeBindingCode.INVOCATION_IDENTITY_MISSING,
            f"{callable_id}: MUTATION binding has no hostInvocation contract",
            callableId=callable_id,
        )

    commit_proof_mode = ""
    receipt_schema: Mapping[str, Any] = {}
    if effect == "MUTATION":
        proof = record.get("commitProof")
        if not isinstance(proof, Mapping):
            _fail(
                RuntimeBindingCode.COMMIT_PROOF_MISSING,
                f"{callable_id}: MUTATION binding has no commitProof",
                callableId=callable_id,
            )
        commit_proof_mode = _require_text(proof.get("mode"), "commitProof.mode")
        schema = proof.get("receiptSchema")
        if not isinstance(schema, Mapping):
            _fail(
                RuntimeBindingCode.COMMIT_PROOF_MISSING,
                f"{callable_id}: commitProof has no receiptSchema",
                callableId=callable_id,
            )
        receipt_schema = schema

    owner_outcomes = tuple(
        _require_text(item, "ownerOutcomes entry")
        for item in (record.get("ownerOutcomes") or ())
    )

    return RuntimeBinding(
        runtime_binding_id=binding_id,
        runtime_operation_id=operation_id,
        backend_operation_id=backend_id,
        owner_callable_id=callable_id,
        effect=effect,
        capability_id=capability_id,
        input_schema_ref=input_ref,
        output_schema_ref=output_ref,
        owner_outcomes=owner_outcomes,
        scope_arguments=scope_arguments,
        host_fields=host_fields,
        required_host_fields=required_host_fields,
        host_field_sources=field_sources,
        host_invocation_version=host_invocation_version,
        commit_proof_mode=commit_proof_mode,
        receipt_schema=receipt_schema,
    )


def required_host_context_fields(binding: RuntimeBinding) -> tuple[str, ...]:
    """The HOST_CONTEXT scope fields this exact binding marks required.

    The requirement is **per binding**, derived from its published
    ``hostInvocation.fields``: SAA secondary auth takes ``ue_identity``/supi and
    has no PSI, while the session/QoS mutations do require PSI. A global
    ``("supi", "psi")`` demand would reject the former for the wrong reason.
    """
    sources = dict(binding.host_field_sources or {})
    return tuple(
        name
        for name in binding.required_host_fields
        if sources.get(name) == HOST_CONTEXT
    )


def require_mutation_binding(
    package: RuntimeBindingsPackage,
    *,
    capability_id: str,
    owner_callable_id: str,
    action_scope_fields: Iterable[str],
) -> RuntimeBinding:
    """Return the ONE published binding for a Capability, or fail closed.

    Checks, in order: the Capability has a binding; exactly one; its Effect is
    MUTATION; its Owner Callable is the one the Owner published; every Host
    context field **this binding** requires (and every scope argument it maps)
    can be filled from the Host ActionScope; it can carry an original Invocation
    identity; and it wires Owner Receipt + Commit Proof.

    The required scope fields are derived from the published binding rather than
    demanded globally: a binding that does not declare ``psi`` is not refused for
    a missing PSI, and a binding that does declare it still fails closed.
    """
    candidates = [
        binding
        for binding in package.bindings.values()
        if binding.capability_id == capability_id
    ]
    if not candidates:
        _fail(
            RuntimeBindingCode.BINDING_MISSING,
            f"no published runtime binding for Capability {capability_id}",
            capabilityId=capability_id,
        )
    if len(candidates) > 1:
        _fail(
            RuntimeBindingCode.DUPLICATE_BINDING,
            f"Capability {capability_id} has {len(candidates)} published bindings",
            capabilityId=capability_id,
        )
    binding = candidates[0]
    if binding.owner_callable_id != owner_callable_id:
        _fail(
            RuntimeBindingCode.CALLABLE_MISMATCH,
            f"binding for {capability_id} is {binding.owner_callable_id}, "
            f"Owner publishes {owner_callable_id}",
            capabilityId=capability_id,
            published=binding.owner_callable_id,
            expected=owner_callable_id,
        )
    if binding.effect != "MUTATION":
        _fail(
            RuntimeBindingCode.EFFECT_MISMATCH,
            f"{capability_id}: binding Effect is {binding.effect}, want MUTATION",
            capabilityId=capability_id,
            effect=binding.effect,
        )
    available = set(action_scope_fields)
    # Only the fields this binding actually declares are demanded. A declared
    # HOST_CONTEXT field must be a known Host scope field; a required one must be
    # supplyable by the verified Run context.
    sources = dict(binding.host_field_sources or {})
    for field_name in binding.host_fields:
        if sources.get(field_name) != HOST_CONTEXT:
            continue
        if field_name not in HOST_CONTEXT_FIELDS:
            _fail(
                RuntimeBindingCode.SCOPE_FIELD_UNUSABLE,
                f"{capability_id}: the binding requires an unsupported Host "
                f"context field {field_name!r}",
                capabilityId=capability_id,
                scopeField=field_name,
            )
        if (
            field_name in binding.required_host_fields
            and field_name not in available
        ):
            _fail(
                RuntimeBindingCode.SCOPE_FIELD_UNUSABLE,
                f"{capability_id}: the ActionScope cannot supply the required "
                f"Host context field {field_name!r}",
                capabilityId=capability_id,
                scopeField=field_name,
            )
    # Arguments the binding fills from the scope must be supplyable too, even
    # though they are not hostInvocation fields.
    for argument_name, scope_field in binding.scope_arguments.items():
        if scope_field not in HOST_CONTEXT_FIELDS:
            _fail(
                RuntimeBindingCode.SCOPE_FIELD_UNUSABLE,
                f"{capability_id}: argument {argument_name!r} maps an unsupported "
                f"Host context field {scope_field!r}",
                capabilityId=capability_id,
                scopeField=scope_field,
            )
        if scope_field not in available:
            _fail(
                RuntimeBindingCode.SCOPE_FIELD_UNUSABLE,
                f"{capability_id}: the ActionScope cannot supply {scope_field!r} "
                f"for argument {argument_name!r}",
                capabilityId=capability_id,
                scopeField=scope_field,
            )
    for field_name in REQUIRED_INVOCATION_FIELDS:
        if field_name not in binding.host_fields:
            _fail(
                RuntimeBindingCode.INVOCATION_IDENTITY_MISSING,
                f"{capability_id}: the binding cannot carry {field_name}",
                capabilityId=capability_id,
                field=field_name,
            )
    if binding.commit_proof_mode != "OWNER_RECEIPT":
        _fail(
            RuntimeBindingCode.COMMIT_PROOF_MISSING,
            f"{capability_id}: commitProof mode is {binding.commit_proof_mode!r}",
            capabilityId=capability_id,
        )
    return binding
