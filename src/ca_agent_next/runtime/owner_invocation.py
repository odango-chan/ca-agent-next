"""SR-007 issue #58-D: derive the exact Owner invocation from a published binding.

Bridges the Host side to the Provider binding it just validated: given a
``RuntimeBinding`` and the Run's Owner scope, produce the concrete Owner
invocation (backend operation, Host invocation fields, arguments) that a real
dispatch would send.

This is the missing arithmetic between "the binding is published and usable" and
"a dispatch carries the right values". It performs no I/O and no dispatch: it is a
pure projection, so it can be proven without a Provider or Owner process.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

__all__ = [
    "HOST_CONTEXT_FIELDS",
    "OWNER_INVOCATION_CODES",
    "OwnerInvocation",
    "OwnerInvocationCode",
    "OwnerInvocationError",
    "OwnerInvocationScope",
    "project_owner_invocation",
]

#: The Host-context field names a published binding may fill from the verified
#: Run scope. Kept ordered for deterministic preflight/diagnostics; it is the
#: single vocabulary shared by the binding preflight and the projection.
HOST_CONTEXT_FIELDS: tuple[str, ...] = (
    "supi",
    "psi",
    "sessionRef",
    "sessionGeneration",
    "deploymentId",
    "ownerInstanceId",
    "smContextRef",
)

OWNER_INVOCATION_CODES = frozenset(
    {
        "OWNER_INVOCATION_INVALID",
        "OWNER_INVOCATION_SCOPE_MISSING",
        "OWNER_INVOCATION_ARGUMENT_UNBOUND",
        "OWNER_INVOCATION_FIELD_UNSUPPORTED",
    }
)

#: Host invocation fields whose value MUST come from the original Invocation.
DERIVED_ORIGINAL_INVOCATION_ID = "DERIVED_ORIGINAL_INVOCATION_ID"
#: Host invocation fields whose value comes from the Host's verified context.
HOST_CONTEXT = "HOST_CONTEXT"


class OwnerInvocationCode:
    INVALID = "OWNER_INVOCATION_INVALID"
    SCOPE_MISSING = "OWNER_INVOCATION_SCOPE_MISSING"
    ARGUMENT_UNBOUND = "OWNER_INVOCATION_ARGUMENT_UNBOUND"
    FIELD_UNSUPPORTED = "OWNER_INVOCATION_FIELD_UNSUPPORTED"


class OwnerInvocationError(ValueError):
    """Fail-closed projection rejection."""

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
    raise OwnerInvocationError(code, message, details=details)


def _usable(value: Any) -> bool:
    """A scope value is usable when it is present and non-empty."""
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    return True


@dataclass(frozen=True, slots=True)
class OwnerInvocationScope:
    """The verified Host context a mutation dispatch may read."""

    supi: str
    psi: int
    session_ref: str
    session_generation: str
    deployment_id: str
    owner_instance_id: str
    sm_context_ref: str | None = None

    def _mapping(self) -> dict[str, Any]:
        return {
            "supi": self.supi,
            "psi": self.psi,
            "sessionRef": self.session_ref,
            "sessionGeneration": self.session_generation,
            "deploymentId": self.deployment_id,
            "ownerInstanceId": self.owner_instance_id,
            "smContextRef": self.sm_context_ref,
        }

    def has(self, field_name: str) -> bool:
        """Report whether this scope carries a usable value for a field."""
        return _usable(self._mapping().get(field_name))

    def value_for(self, field_name: str) -> Any:
        """Return the value for one HOST_CONTEXT field, or raise."""
        mapping = self._mapping()
        if field_name not in mapping:
            _fail(
                OwnerInvocationCode.FIELD_UNSUPPORTED,
                f"the Host context cannot supply field {field_name!r}",
                field=field_name,
            )
        value = mapping[field_name]
        if not _usable(value):
            # An empty string is not a scope value: dispatching it would send a
            # blank supi/sessionRef to the Owner and match nothing.
            _fail(
                OwnerInvocationCode.SCOPE_MISSING,
                f"the Host context has no usable value for required field {field_name!r}",
                field=field_name,
            )
        return value


@dataclass(frozen=True, slots=True)
class OwnerInvocation:
    """The concrete Owner invocation a dispatch would carry."""

    backend_operation_id: str
    owner_callable_id: str
    capability_id: str
    runtime_binding_id: str
    original_invocation_id: str
    host_invocation: Mapping[str, Any] = field(default_factory=dict)
    arguments: Mapping[str, Any] = field(default_factory=dict)
    scope_arguments: Mapping[str, str] = field(default_factory=dict)


def project_owner_invocation(
    *,
    binding: object,
    scope: OwnerInvocationScope,
    original_invocation_id: str,
    arguments: Mapping[str, Any],
) -> OwnerInvocation:
    """Project one published binding + Host scope into the Owner invocation.

    Every ``HOST_CONTEXT`` field the binding declares is filled from the verified
    scope; ``DERIVED_ORIGINAL_INVOCATION_ID`` is filled from the journaled original
    invocation. A declared field with no source, or an argument with no scope
    mapping, is refused rather than silently dropped.
    """
    if type(original_invocation_id) is not str or not original_invocation_id:
        _fail(
            OwnerInvocationCode.INVALID,
            "a mutation dispatch requires an original invocation id",
        )

    capability_id = getattr(binding, "capability_id", None)
    owner_callable_id = getattr(binding, "owner_callable_id", None)
    backend_operation_id = getattr(binding, "backend_operation_id", None)
    runtime_binding_id = getattr(binding, "runtime_binding_id", None)
    if not all(
        isinstance(value, str) and value
        for value in (
            capability_id,
            owner_callable_id,
            backend_operation_id,
            runtime_binding_id,
        )
    ):
        _fail(
            OwnerInvocationCode.INVALID,
            "the projection requires a validated RuntimeBinding",
        )

    # The binding's declared arguments map an Owner argument to a scope field.
    scope_arguments = dict(getattr(binding, "scope_arguments", {}) or {})
    projected_arguments: dict[str, Any] = {
        argument: value
        for argument, value in dict(arguments).items()
        if argument not in scope_arguments
    }
    for argument_name, scope_field in scope_arguments.items():
        projected_arguments[argument_name] = scope.value_for(scope_field)

    # Host invocation fields: HOST_CONTEXT from scope, the invocation id derived.
    # A field the binding marks required:false may legitimately be absent; one the
    # binding marks required must be present or the dispatch is refused.
    host_invocation: dict[str, Any] = {}
    # The Provider's typed-MAS frame requires the binding's declared private scope
    # version; it is a binding contract value, never a Host constant.
    version = getattr(binding, "host_invocation_version", "")
    if isinstance(version, str) and version:
        host_invocation["version"] = version
    required = set(getattr(binding, "required_host_fields", ()) or ())
    for field_name in getattr(binding, "host_fields", ()) or ():
        if field_name == "originalInvocationId":
            host_invocation[field_name] = original_invocation_id
            continue
        if field_name in required:
            host_invocation[field_name] = scope.value_for(field_name)
            continue
        if scope.has(field_name):
            host_invocation[field_name] = scope.value_for(field_name)

    if "originalInvocationId" not in host_invocation:
        _fail(
            OwnerInvocationCode.INVALID,
            "the binding does not carry the original invocation identity",
            callableId=owner_callable_id,
        )

    missing = set(scope_arguments) - set(projected_arguments)
    if missing:
        _fail(
            OwnerInvocationCode.ARGUMENT_UNBOUND,
            f"arguments were not projected: {sorted(missing)}",
            callableId=owner_callable_id,
        )

    return OwnerInvocation(
        backend_operation_id=backend_operation_id,
        owner_callable_id=owner_callable_id,
        capability_id=capability_id,
        runtime_binding_id=runtime_binding_id,
        original_invocation_id=original_invocation_id,
        host_invocation=host_invocation,
        arguments=projected_arguments,
        scope_arguments=scope_arguments,
    )
