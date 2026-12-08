"""SR-007 / issue #214: the Demo composition root.

One function wires the already-built pieces into the single Demo execution path:

    Resolver-bound Run
      -> ProcedureRunner  (compiled Procedure state machine)
      -> ActionBoundary   (the ONLY dispatch boundary)
      -> MutationGateway  (journal-before-dispatch, MUTATION only)
      -> Owner Outcome    (Receipt + Commit Proof matching)

This module adds **no** new execution mechanism. It is assembly only: every
component it returns already exists and is independently tested. It contains no
PDU Session business logic and no Skill-specific branching.

Demo boundary (issue #213): state is in-process, the journal is in-memory, and a
process exit may invalidate unfinished Runs. Durable/crash-safe journals and
cross-process Replay are deliberately NOT wired here.

Real Owner E2E remains BLOCKED: the published Provider `ca-client-tools v3.0.0`
Interface Package exports 4 READ callables and 0 MUTATION callables, so no
formal mutation binding exists. This root is proven with counted doubles.
"""

from __future__ import annotations

import itertools
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from .action import ActionBoundary, ActionScope
from .invocation_journal import (
    InMemoryInvocationJournal,
    InvocationJournal,
    OwnerIdentity,
    OwnerOutcomeCoordinator,
    OwnerScope,
    TransactionIdentity,
)
from .mutation_gateway import MutationGateway, MutationIdentity
from .owner_invocation import HOST_CONTEXT_FIELDS, OwnerInvocationScope
from .provider_bindings import (
    RuntimeBinding,
    RuntimeBindingError,
    RuntimeBindingsPackage,
    require_mutation_binding,
)
from .procedure import (
    CompiledProcedure,
    PredicateEvaluator,
    ProcedureRunner,
    parse_procedure,
)

__all__ = [
    "DEMO_COMPOSITION_CODES",
    "DemoComposition",
    "DemoCompositionCode",
    "DemoCompositionError",
    "DemoIdentitySource",
    "assemble_demo_path",
    "assemble_demo_path_from_run",
    "verify_procedure_bindings",
    "build_demo_runner",
]

#: No digest, no persistence claim: this is an in-process Demo identity source.
DEMO_COMPOSITION_CODES = frozenset(
    {
        "DEMO_COMPOSITION_INVALID",
        "DEMO_IDENTITY_INVALID",
        "DEMO_BINDING_UNUSABLE",
    }
)


class DemoCompositionCode:
    INVALID = "DEMO_COMPOSITION_INVALID"
    IDENTITY_INVALID = "DEMO_IDENTITY_INVALID"
    BINDING_UNUSABLE = "DEMO_BINDING_UNUSABLE"


class DemoCompositionError(ValueError):
    """Fail-closed Demo assembly error (never a business rejection)."""

    def __init__(self, code: str, message: str, *, details: Mapping[str, Any] | None = None):
        self.code = code
        self.details = dict(details or {})
        super().__init__(f"{code}: {message}")


def _fail(code: str, message: str, *, details: Mapping[str, Any] | None = None) -> None:
    raise DemoCompositionError(code, message, details=details)


class OriginalInvocationIds(Protocol):
    def allocate(self) -> str:
        ...


class DemoOriginalInvocationIds:
    """Monotonic in-process allocator for the Demo.

    Deliberately a plain counter: the Demo does not need collision-resistant IDs
    across processes, and a process exit invalidates unfinished Runs anyway.
    """

    __slots__ = ("_counter", "_prefix")

    def __init__(self, prefix: str = "demo-orig") -> None:
        self._prefix = prefix
        self._counter = itertools.count(1)

    def allocate(self) -> str:
        return f"{self._prefix}-{next(self._counter)}"


@dataclass(frozen=True, slots=True)
class DemoOwnerContext:
    """The Owner-side identity the Demo journals for each mutation.

    Supplied by the composition root from the *validated* Assurance/package
    facts. It is never derived from Skill text, model output or an event payload.
    """

    owner: OwnerIdentity
    scope: OwnerScope
    binding_dependency_id: str
    binding_stable_package_id: str
    assurance_digest: str
    callable_by_capability: Mapping[str, str]


class DemoIdentitySource:
    """Builds a :class:`MutationIdentity` for the stage being dispatched.

    This is the only place that knows how to turn Runner stage facts into a
    journal identity; the Runner itself stays free of Owner knowledge.
    """

    __slots__ = ("_context",)

    def __init__(self, context: DemoOwnerContext) -> None:
        if type(context) is not DemoOwnerContext:
            _fail(
                DemoCompositionCode.IDENTITY_INVALID,
                "Demo identity source requires a DemoOwnerContext",
            )
        self._context = context

    def for_stage(
        self,
        *,
        run_id: str,
        skill_id: str,
        node_id: str,
        stage: str,
        capability_id: str,
        catalog_generation: int,
        correlation_id: str,
    ) -> MutationIdentity:
        callable_id = self._context.callable_by_capability.get(capability_id)
        if not isinstance(callable_id, str) or not callable_id:
            _fail(
                DemoCompositionCode.IDENTITY_INVALID,
                "no published Callable for this Capability in the Demo context",
                details={"capabilityId": capability_id},
            )
        return MutationIdentity(
            run_id=run_id,
            skill_id=skill_id,
            node_id=node_id,
            stage=stage,
            capability_id=capability_id,
            callable_id=callable_id,
            binding_dependency_id=self._context.binding_dependency_id,
            binding_stable_package_id=self._context.binding_stable_package_id,
            assurance_digest=self._context.assurance_digest,
            catalog_generation=catalog_generation,
            scope=self._context.scope,
            # The Demo correlates on the ORIGINAL event correlation.
            transaction=TransactionIdentity(correlation_id=correlation_id),
            owner=self._context.owner,
        )


class DemoOwnerEvidenceSource:
    """Scripted Owner evidence for the Demo Mock-E2E layer.

    The production implementation is the private typed MAS handler returning the
    Owner Receipt + Commit Proof for one original invocation. This source exists
    so the assembled Demo path can be driven end to end without a Provider
    MUTATION export (which the published Provider v3.0.0 does not have).

    A missing entry returns ``None``, which keeps the outcome UNKNOWN — never
    COMMITTED.
    """

    __slots__ = ("_by_invocation",)

    def __init__(self, by_invocation: Mapping[str, object] | None = None) -> None:
        self._by_invocation = dict(by_invocation or {})

    def set(self, original_invocation_id: str, evidence: object) -> None:
        self._by_invocation[original_invocation_id] = evidence

    def fetch(self, original_invocation_id: str) -> object:
        return self._by_invocation.get(original_invocation_id)


@dataclass(frozen=True, slots=True)
class DemoComposition:
    """The assembled Demo path. Hold the runner; it owns the cursor."""

    runner: ProcedureRunner
    boundary: ActionBoundary
    gateway: MutationGateway
    journal: InvocationJournal
    coordinator: OwnerOutcomeCoordinator
    scope: ActionScope
    procedure: CompiledProcedure


def assemble_demo_path(
    *,
    boundary: ActionBoundary,
    scope: ActionScope,
    procedure_document: object,
    owner_context: DemoOwnerContext,
    correlation_id: str,
    predicates: PredicateEvaluator,
    max_actions: int | None = None,
    journal: InvocationJournal | None = None,
    invocation_ids: OriginalInvocationIds | None = None,
    owner_evidence: object | None = None,
    owner_invocation_bindings: Mapping[str, RuntimeBinding] | None = None,
    observation_materials: Mapping[str, Mapping[str, bytes]] | None = None,
    argument_binder: object | None = None,
    mutation_identity: object | None = None,
) -> DemoComposition:
    """Assemble the single Demo execution path from existing components.

    Every argument is already validated by its owning module; this function only
    checks the assembly-level invariants and refuses a partial wiring.

    ``owner_invocation_bindings`` is the Capability → published MUTATION
    ``RuntimeBinding`` map (from ``verify_procedure_bindings``). When supplied,
    the Mutation Gateway projects the Host-private ``hostInvocation`` for every
    MUTATION dispatch; when omitted, only journaling/evidence wiring is assembled
    (the counted-double Demo path).
    """
    # Structural check: the production implementation IS the existing
    # ActionBoundary (enforced by the Runner's own dispatch protocol); allowing a
    # structural match lets a counted double exercise the same assembly.
    dispatch = getattr(boundary, "dispatch", None)
    if not callable(dispatch):
        _fail(
            DemoCompositionCode.INVALID,
            "the Demo path requires the single Action dispatch boundary",
        )
    if type(scope) is not ActionScope:
        _fail(DemoCompositionCode.INVALID, "the Demo path requires an ActionScope")
    if type(owner_context) is not DemoOwnerContext:
        _fail(
            DemoCompositionCode.INVALID,
            "the Demo path requires a DemoOwnerContext",
        )
    if not scope.business_capabilities:
        _fail(
            DemoCompositionCode.INVALID,
            "the Demo path requires a non-empty business Capability Scope",
        )
    procedure = parse_procedure(procedure_document)
    journal = journal if journal is not None else InMemoryInvocationJournal()
    ids = invocation_ids if invocation_ids is not None else DemoOriginalInvocationIds()
    gateway = MutationGateway(
        boundary=boundary,
        journal=journal,
        invocation_ids=ids,
        owner_evidence=owner_evidence,
        owner_invocation_bindings=owner_invocation_bindings,
    )
    runner = ProcedureRunner(
        procedure=procedure,
        scope=scope,
        boundary=boundary,
        predicates=predicates,
        correlation_id=correlation_id,
        mutation_gateway=gateway,
        mutation_identity=(
            mutation_identity
            if mutation_identity is not None
            else DemoIdentitySource(owner_context)
        ),
        max_actions=max_actions,
        observation_materials=observation_materials,
        argument_binder=argument_binder,
    )
    return DemoComposition(
        runner=runner,
        boundary=boundary,
        gateway=gateway,
        journal=journal,
        coordinator=OwnerOutcomeCoordinator(),
        scope=scope,
        procedure=procedure,
    )


def _verify_procedure_scope(
    *, procedure_document: object, scope: ActionScope
) -> None:
    """Refuse a Procedure whose Capabilities the Run's scope does not authorise."""
    procedure = parse_procedure(procedure_document)
    authorised = set(scope.business_capabilities)
    for node in procedure.nodes.values():
        for stage in node.stages:
            capability_id = stage.capability_id
            if not isinstance(capability_id, str) or not capability_id:
                continue
            if capability_id not in authorised:
                _fail(
                    DemoCompositionCode.INVALID,
                    "the Run's ActionScope does not authorise a Capability this "
                    "Procedure declares",
                    details={
                        "nodeId": node.node_id,
                        "stage": stage.kind,
                        "capabilityId": capability_id,
                    },
                )


def verify_procedure_bindings(
    *,
    procedure_document: object,
    package: RuntimeBindingsPackage,
    owner_context: DemoOwnerContext,
) -> dict[str, RuntimeBinding]:
    """Prove every MUTATION Capability in the Procedure has a usable binding.

    Runs at ASSEMBLY time, before the Runner can dispatch anything, so a Procedure
    the Provider has not published a binding for is refused up front instead of
    failing halfway through a lifecycle. Only ``operation`` stages are checked:
    precondition/observation stages never dispatch a mutation.

    Returns the resolved bindings so a caller can inspect exactly which published
    contract the Run will use.
    """
    procedure = parse_procedure(procedure_document)
    # The requirements are per binding; here we derive exactly which Host context
    # fields the verified Run context can actually supply, instead of demanding a
    # fixed set. A binding that does not declare PSI is not refused for it.
    owner_scope = OwnerInvocationScope(
        supi=owner_context.scope.supi,
        psi=owner_context.scope.psi,
        session_ref=owner_context.scope.session_ref,
        session_generation=owner_context.scope.session_generation,
        deployment_id=owner_context.owner.deployment_id,
        owner_instance_id=owner_context.owner.instance_id,
        sm_context_ref=owner_context.scope.sm_context_ref,
    )
    scope_fields = tuple(
        field_name
        for field_name in HOST_CONTEXT_FIELDS
        if owner_scope.has(field_name)
    )
    resolved: dict[str, RuntimeBinding] = {}
    for node in procedure.nodes.values():
        for stage in node.stages:
            if stage.kind != "operation":
                continue
            capability_id = stage.capability_id
            if not isinstance(capability_id, str) or not capability_id:
                _fail(
                    DemoCompositionCode.INVALID,
                    "an operation stage declares no Capability",
                    details={"nodeId": node.node_id},
                )
            callable_id = owner_context.callable_by_capability.get(capability_id)
            if not callable_id:
                _fail(
                    DemoCompositionCode.IDENTITY_INVALID,
                    "no published Callable for a mutation Capability in the Demo context",
                    details={"capabilityId": capability_id},
                )
            try:
                binding = require_mutation_binding(
                    package,
                    capability_id=capability_id,
                    owner_callable_id=callable_id,
                    action_scope_fields=scope_fields,
                )
            except RuntimeBindingError as exc:
                _fail(
                    DemoCompositionCode.BINDING_UNUSABLE,
                    f"the installed Provider publishes no usable binding: {exc}",
                    details={
                        "capabilityId": capability_id,
                        "callableId": callable_id,
                        "bindingCode": exc.code,
                        **dict(exc.details),
                    },
                )
            resolved[capability_id] = binding
    return resolved


def assemble_demo_path_from_run(
    *,
    boundary: ActionBoundary,
    run: object,
    assurance: object,
    procedure_document: object,
    owner_context: DemoOwnerContext,
    predicates: PredicateEvaluator,
    max_actions: int | None = None,
    journal: InvocationJournal | None = None,
    invocation_ids: OriginalInvocationIds | None = None,
    owner_evidence: object | None = None,
    bindings: RuntimeBindingsPackage | None = None,
    observation_materials: Mapping[str, Mapping[str, bytes]] | None = None,
    argument_binder: object | None = None,
    mutation_identity: object | None = None,
) -> DemoComposition:
    """Assemble the Demo path FROM a Resolver-bound Run.

    This is the wiring the original Goal describes:

        3GPP Event -> Resolver -> bound Run
          -> Deterministic Procedure Runner -> ActionBoundary -> Provider/Owner

    The ActionScope is derived here with ``ActionScope.for_assurance`` from the
    Run's pinned Assurance, so the Demo cannot execute with a scope that was not
    derived from a validated Assurance the Run actually pinned. Passing a scope in
    from outside (``assemble_demo_path``) stays available for focused tests, but
    this is the production-shaped entry point.
    """
    from ..skills import ResolverRun
    from .action import ActionScope

    if type(run) is not ResolverRun:
        _fail(
            DemoCompositionCode.INVALID,
            "the Demo path requires a Resolver-bound Run",
        )
    try:
        scope = ActionScope.for_assurance(run, assurance)
    except ValueError as exc:
        _fail(
            DemoCompositionCode.INVALID,
            f"the Run's Assurance did not yield a usable scope: {exc}",
            details={"runId": run.run_id},
        )
    # The Demo correlates on the ORIGINAL event correlation carried by the Run.
    correlation_id = getattr(run, "correlation_id", None)
    if type(correlation_id) is not str or not correlation_id:
        _fail(
            DemoCompositionCode.INVALID,
            "the bound Run carries no event correlation",
            details={"runId": run.run_id},
        )
    # Every Capability the Procedure declares must be authorised by the Run's
    # derived ActionScope. Checking this only at dispatch time would let a Run be
    # assembled that can never legally complete, and would leave the failure to the
    # middle of a lifecycle.
    _verify_procedure_scope(
        procedure_document=procedure_document, scope=scope
    )
    owner_invocation_bindings: Mapping[str, RuntimeBinding] | None = None
    if bindings is not None:
        # Refuse at assembly time if the installed Provider package does not
        # publish a usable mutation binding for every Capability this Procedure
        # declares as an operation stage, and hand the resolved bindings to the
        # gateway so a MUTATION dispatch carries the projected hostInvocation.
        owner_invocation_bindings = verify_procedure_bindings(
            procedure_document=procedure_document,
            package=bindings,
            owner_context=owner_context,
        )
    return assemble_demo_path(
        boundary=boundary,
        scope=scope,
        procedure_document=procedure_document,
        owner_context=owner_context,
        correlation_id=correlation_id,
        predicates=predicates,
        max_actions=max_actions,
        journal=journal,
        invocation_ids=invocation_ids,
        owner_evidence=owner_evidence,
        owner_invocation_bindings=owner_invocation_bindings,
        observation_materials=observation_materials,
        argument_binder=argument_binder,
        mutation_identity=mutation_identity,
    )


def build_demo_runner(**kwargs: Any) -> ProcedureRunner:
    """Convenience wrapper returning only the runner."""
    return assemble_demo_path(**kwargs).runner
