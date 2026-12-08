"""SR-007 D3: the one place a business mutation is journaled before dispatch.

``MutationGateway`` sits **on top of** the existing
:class:`~ca_agent_next.runtime.action.ActionBoundary`; it does not replace it and
it adds no second dispatcher. Its only job is to guarantee the ordering SR-007
§5.5 requires:

1. allocate the original invocation ID once;
2. validate the business identity that is about to be dispatched;
3. **persist the original Invocation Journal entry before dispatch**;
4. dispatch through the existing ActionBoundary;
5. classify the result: a positive Observation/commit is only "committed" when
   authoritative Owner evidence says so — a PluginManager/IPC success never is.

If step 3 fails, nothing is dispatched (fail closed). If dispatch raises or the
result is ambiguous, the journal entry already exists, so recovery must reconcile
the original invocation rather than mint a new one.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from .action import (
    ActionEffect,
    ActionOutcome,
    ActionRequest,
    ActionScope,
    ActionStatus,
)
from .invocation_journal import (
    InvocationJournal,
    InvocationJournalEntry,
    InvocationJournalError,
    OwnerEvidence,
    OwnerIdentity,
    OwnerOutcome,
    OwnerOutcomeCoordinator,
    OwnerOutcomeStatus,
    OwnerScope,
    TransactionIdentity,
)
from .owner_invocation import (
    OwnerInvocationError,
    OwnerInvocationScope,
    project_owner_invocation,
)
from .provider_bindings import RuntimeBinding

__all__ = [
    "MUTATION_GATEWAY_CODES",
    "DISPATCH_PHASE_ATTEMPTED",
    "DISPATCH_PHASE_PREPARED",
    "MutationDispatcher",
    "MutationGateway",
    "MutationGatewayCode",
    "MutationGatewayError",
    "MutationIdentity",
    "MutationResult",
    "OriginalInvocationIds",
]

#: Domain separator for the argument digest.
_DIGEST_DOMAIN = b"ca-agent-next/mutation-arguments/1\n"

#: The entry is written as PREPARED before dispatch. Immediately before the
#: boundary call it advances to ATTEMPTED, so a recovery that finds ATTEMPTED
#: knows the request may have reached the Owner and must NOT re-send it.
DISPATCH_PHASE_PREPARED = "prepared"
DISPATCH_PHASE_ATTEMPTED = "attempted"


class MutationGatewayCode:
    """Stable private diagnostics of the mutation gateway."""

    IDENTITY_INVALID = "MUTATION_IDENTITY_INVALID"
    READ_NOT_JOURNALED = "MUTATION_READ_NOT_JOURNALED"
    JOURNAL_FAILED = "MUTATION_JOURNAL_FAILED"
    DISPATCH_FAILED = "MUTATION_DISPATCH_FAILED"
    REJECTED = "MUTATION_REJECTED"
    UNKNOWN = "MUTATION_UNKNOWN"
    #: The Owner accepted the invocation but has not terminalised it: the frame is
    #: parked awaiting an external SBI continuation. The Run must WAIT, not fail.
    PARKED = "MUTATION_PARKED"
    COMMITTED = "MUTATION_COMMITTED"
    NOT_COMMITTED = "MUTATION_NOT_COMMITTED"
    OWNER_INVOCATION_BINDING_MISSING = "OWNER_INVOCATION_BINDING_MISSING"
    OWNER_INVOCATION_CALLABLE_MISMATCH = "OWNER_INVOCATION_CALLABLE_MISMATCH"


MUTATION_GATEWAY_CODES = frozenset(
    value
    for name, value in vars(MutationGatewayCode).items()
    if name.isupper() and isinstance(value, str)
)


class MutationGatewayError(RuntimeError):
    """Fail-closed gateway error (never a business rejection)."""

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
    raise MutationGatewayError(code, message, details=details)


def _canonical_arguments(arguments: Mapping[str, Any]) -> bytes:
    import json

    try:
        return json.dumps(
            dict(arguments),
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError):
        _fail(
            MutationGatewayCode.IDENTITY_INVALID,
            "mutation arguments are not canonicalizable JSON",
        )


#: The Provider's own parked/pending vocabulary. A Provider that accepted a
#: frame the Owner will finish out of band reports it this way instead of a hard
#: failure; the value is only a *signal* to consult the Owner evidence, never a
#: commit claim.
_PARKED_SIGNALS = frozenset({"PENDING", "PARKED"})


def _provider_reports_parked(outcome: ActionOutcome) -> bool:
    """True when the Provider's own outcome explicitly names a parked invocation."""
    observation = getattr(outcome, "observation", None)
    if not isinstance(observation, Mapping):
        return False
    for key in ("status", "code", "state"):
        value = observation.get(key)
        if isinstance(value, str) and value.strip().upper() in _PARKED_SIGNALS:
            return True
    return False


def _owner_invocation_scope(identity: MutationIdentity) -> OwnerInvocationScope:
    """Thin adapter: journal Owner scope + Owner identity → dispatch scope.

    The values come from the journaled :class:`MutationIdentity`, i.e. from the
    composition root's already-validated Run facts — never from Skill text, model
    output or an event payload. ``OwnerInvocationScope`` is the single scope type
    the projection consumes; no second scope type is introduced.
    """
    scope = identity.scope
    owner = identity.owner
    return OwnerInvocationScope(
        supi=scope.supi,
        psi=scope.psi,
        session_ref=scope.session_ref,
        session_generation=scope.session_generation,
        deployment_id=owner.deployment_id,
        owner_instance_id=owner.instance_id,
        sm_context_ref=getattr(scope, "sm_context_ref", None),
    )


class MutationDispatcher(Protocol):
    """The single Runtime Action dispatch surface (production: ActionBoundary)."""

    def dispatch(self, request: ActionRequest, scope: ActionScope) -> ActionOutcome:
        ...


class OwnerEvidenceSource(Protocol):
    """Port that returns authoritative Owner evidence for one invocation.

    The production implementation is the private typed MAS handler (guarded by
    the Owner contract preflight); it is never reachable from a Skill, a model or
    a normal Action. Returning ``None`` means "no evidence yet" and must stay
    UNKNOWN.
    """

    def fetch(self, original_invocation_id: str) -> object:
        ...


class OriginalInvocationIds(Protocol):
    """Allocates the original invocation ID exactly once per mutation."""

    def allocate(self) -> str:
        ...


@dataclass(frozen=True, slots=True)
class MutationIdentity:
    """Every fact the journal must record before a mutation is dispatched.

    These are supplied by the composition root from already-validated inputs
    (the Assurance projection, the pinned Run, the installed Owner package).
    Nothing here is derived from Skill text, model output or an event payload.
    """

    run_id: str
    skill_id: str
    node_id: str
    stage: str
    capability_id: str
    callable_id: str
    binding_dependency_id: str
    binding_stable_package_id: str
    assurance_digest: str
    catalog_generation: int
    scope: OwnerScope
    transaction: TransactionIdentity
    owner: OwnerIdentity


@dataclass(frozen=True, slots=True)
class MutationResult:
    """Outcome of one journaled mutation attempt."""

    code: str
    outcome: ActionOutcome
    journal_entry: InvocationJournalEntry
    owner_outcome: OwnerOutcome | None = None
    detail: str | None = None
    #: True when the Owner parked the invocation and the Run must WAIT for its
    #: external continuation instead of being terminalised.
    parked: bool = False

    @property
    def observation(self) -> Mapping[str, Any] | None:
        return getattr(self.outcome, "observation", None)

    @property
    def committed(self) -> bool:
        return (
            self.owner_outcome is not None
            and self.owner_outcome.status == OwnerOutcomeStatus.COMMITTED
        )

    @property
    def unknown(self) -> bool:
        return self.owner_outcome is not None and (
            self.owner_outcome.status == OwnerOutcomeStatus.UNKNOWN
        )


class MutationGateway:
    """Journal-then-dispatch for exactly one business mutation.

    The gateway is constructed with the existing :class:`ActionBoundary` and the
    injected journal; it holds no Capability knowledge and makes no business
    decision beyond the ordering and the classification rules above.
    """

    __slots__ = (
        "_boundary",
        "_coordinator",
        "_ids",
        "_journal",
        "_next_invocation_suffix",
        "_owner_evidence",
        "_owner_invocation_bindings",
    )

    def __init__(
        self,
        *,
        boundary: MutationDispatcher,
        journal: InvocationJournal,
        invocation_ids: OriginalInvocationIds,
        coordinator: OwnerOutcomeCoordinator | None = None,
        owner_evidence: OwnerEvidenceSource | None = None,
        owner_invocation_bindings: Mapping[str, RuntimeBinding] | None = None,
    ) -> None:
        dispatch = getattr(boundary, "dispatch", None)
        if not callable(dispatch):
            # The production implementation is the existing ActionBoundary; the
            # structural check keeps the gateway from owning a second dispatcher
            # while allowing a counting double in tests.
            _fail(
                MutationGatewayCode.IDENTITY_INVALID,
                "mutation gateway requires the single Action dispatcher",
            )
        record = getattr(journal, "record", None)
        lookup = getattr(journal, "lookup", None)
        if not callable(record) or not callable(lookup):
            _fail(
                MutationGatewayCode.IDENTITY_INVALID,
                "mutation gateway requires an InvocationJournal",
            )
        allocate = getattr(invocation_ids, "allocate", None)
        if not callable(allocate):
            _fail(
                MutationGatewayCode.IDENTITY_INVALID,
                "mutation gateway requires an invocation ID source",
            )
        if owner_evidence is not None:
            fetch = getattr(owner_evidence, "fetch", None)
            if not callable(fetch):
                _fail(
                    MutationGatewayCode.IDENTITY_INVALID,
                    "owner evidence source does not implement fetch",
                )
        bindings: dict[str, RuntimeBinding] | None = None
        if owner_invocation_bindings is not None:
            if not isinstance(owner_invocation_bindings, Mapping):
                _fail(
                    MutationGatewayCode.IDENTITY_INVALID,
                    "owner invocation bindings must be a mapping",
                )
            bindings = {}
            for capability_id, binding in owner_invocation_bindings.items():
                if (
                    not isinstance(capability_id, str)
                    or not capability_id.strip()
                    or type(binding) is not RuntimeBinding
                    or binding.effect != ActionEffect.MUTATION
                ):
                    _fail(
                        MutationGatewayCode.IDENTITY_INVALID,
                        "owner invocation bindings must map Capability IDs to "
                        "published MUTATION RuntimeBinding values",
                        details={"capabilityId": str(capability_id)},
                    )
                bindings[capability_id] = binding
        self._boundary = boundary
        self._journal = journal
        self._ids = invocation_ids
        self._coordinator = coordinator or OwnerOutcomeCoordinator()
        self._owner_evidence = owner_evidence
        self._owner_invocation_bindings = bindings

    def dispatch_mutation(
        self,
        *,
        identity: MutationIdentity,
        scope: ActionScope,
        arguments: Mapping[str, Any],
    ) -> MutationResult:
        """Journal the original invocation, then dispatch it exactly once.

        ``scope`` is the **already-derived** ActionScope for this bound Run (it
        comes from the validated Assurance projection, never from Skill text or
        model output). The gateway never builds a scope of its own: fabricating
        one would authorize exactly the Capability it was asked to dispatch and
        make the boundary's own scope check vacuous.

        The Effect is **not** a caller argument: it is read from the Scope's
        validated binding. Only a Capability whose binding Effect is ``MUTATION``
        may take this path; a READ fails closed before anything is journaled.
        """
        if type(identity) is not MutationIdentity:
            _fail(
                MutationGatewayCode.IDENTITY_INVALID,
                "dispatch_mutation requires a MutationIdentity",
            )
        if identity.stage != "operation":
            # A MUTATION identity must describe the operation stage it journals.
            # An observation stage is a READ and can never become a journaled
            # mutation, whatever the caller claims.
            _fail(
                MutationGatewayCode.IDENTITY_INVALID,
                "a journaled mutation must be dispatched from an operation stage",
                details={"stage": identity.stage},
            )
        if type(scope) is not ActionScope:
            _fail(
                MutationGatewayCode.IDENTITY_INVALID,
                "dispatch_mutation requires the Run's derived ActionScope",
                details={"field": "scope"},
            )
        # Pre-dispatch consistency: the caller's scope must be the one this
        # mutation claims, and it must actually authorize the Capability.
        if (
            scope.run_id != identity.run_id
            or scope.skill_id != identity.skill_id
            or scope.catalog_generation != identity.catalog_generation
        ):
            _fail(
                MutationGatewayCode.IDENTITY_INVALID,
                "ActionScope does not match the mutation identity",
                details={"field": "scope"},
            )
        if identity.capability_id not in scope.business_capabilities:
            _fail(
                MutationGatewayCode.IDENTITY_INVALID,
                "the Run's ActionScope does not authorize this Capability",
                details={"capabilityId": identity.capability_id},
            )
        effect = scope.effect_for(identity.capability_id)
        if effect is None:
            _fail(
                MutationGatewayCode.IDENTITY_INVALID,
                "the Run's ActionScope declares no binding Effect for this Capability",
                details={"capabilityId": identity.capability_id},
            )
        if effect != ActionEffect.MUTATION:
            # A READ must never consume this path: it has an Observation, not a
            # commit, and must not allocate a mutation invocation identity.
            _fail(
                MutationGatewayCode.READ_NOT_JOURNALED,
                "the mutation gateway only dispatches MUTATION capabilities",
                details={"effect": effect},
            )
        arguments = dict(arguments)
        original_invocation_id = self._ids.allocate()
        if type(original_invocation_id) is not str or not original_invocation_id:
            _fail(
                MutationGatewayCode.IDENTITY_INVALID,
                "invocation ID source returned an invalid ID",
            )
        entry = InvocationJournalEntry(
            original_invocation_id=original_invocation_id,
            run_id=identity.run_id,
            node_id=identity.node_id,
            stage=identity.stage,
            capability_id=identity.capability_id,
            callable_id=identity.callable_id,
            effect=effect,
            binding_dependency_id=identity.binding_dependency_id,
            binding_stable_package_id=identity.binding_stable_package_id,
            assurance_digest=identity.assurance_digest,
            catalog_generation=identity.catalog_generation,
            scope=identity.scope,
            transaction=identity.transaction,
            owner=identity.owner,
            argument_digest="sha256:"
            + hashlib.sha256(
                _DIGEST_DOMAIN + _canonical_arguments(arguments)
            ).hexdigest(),
            dispatch_phase=DISPATCH_PHASE_PREPARED,
        )
        # Ordering guarantee: the journal write happens BEFORE any dispatch.
        try:
            self._journal.record(entry)
        except InvocationJournalError as exc:
            _fail(
                MutationGatewayCode.JOURNAL_FAILED,
                "the original invocation could not be journaled; nothing was dispatched",
                details={"reason": exc.code},
            )
        except Exception as exc:  # noqa: BLE001 - storage defects fail closed
            _fail(
                MutationGatewayCode.JOURNAL_FAILED,
                "the original invocation could not be journaled; nothing was dispatched",
                details={"reason": type(exc).__name__},
            )

        # The Host-private invocation is projected AFTER the original invocation is
        # journaled (so its originalInvocationId is the journaled id) and BEFORE
        # the ATTEMPTED phase advances (a projection refusal means nothing was
        # sent). The projection is the only source of the typed-MAS hostInvocation.
        owner_scope = _owner_invocation_scope(identity)
        host_invocation: Mapping[str, Any] | None = None
        if self._owner_invocation_bindings is not None:
            binding = self._owner_invocation_bindings.get(identity.capability_id)
            if binding is None:
                _fail(
                    MutationGatewayCode.OWNER_INVOCATION_BINDING_MISSING,
                    "the installed Provider publishes no MUTATION binding for this "
                    "Capability; nothing was dispatched",
                    details={
                        "capabilityId": identity.capability_id,
                        "originalInvocationId": original_invocation_id,
                    },
                )
            if binding.owner_callable_id != identity.callable_id:
                _fail(
                    MutationGatewayCode.OWNER_INVOCATION_CALLABLE_MISMATCH,
                    "the published MUTATION binding is not the dispatched Callable",
                    details={
                        "capabilityId": identity.capability_id,
                        "published": binding.owner_callable_id,
                        "expected": identity.callable_id,
                    },
                )
            try:
                projected = project_owner_invocation(
                    binding=binding,
                    scope=owner_scope,
                    original_invocation_id=original_invocation_id,
                    arguments=arguments,
                )
            except OwnerInvocationError as exc:
                # A missing/empty scope value or an unusable binding is a
                # pre-dispatch refusal: no invoke frame is ever emitted.
                _fail(
                    exc.code,
                    "the Owner invocation could not be projected from the Run "
                    "context; nothing was dispatched",
                    details={
                        **dict(exc.details),
                        "originalInvocationId": original_invocation_id,
                    },
                )
            host_invocation = dict(projected.host_invocation)

        request = ActionRequest(
            run_id=identity.run_id,
            catalog_generation=identity.catalog_generation,
            skill_id=identity.skill_id,
            capability_id=identity.capability_id,
            effect=effect,
            arguments=arguments,
            correlation_id=identity.transaction.correlation_id,
            # F4: the SAME original invocation id the journal just recorded is
            # what the Provider/Owner must see, so the Owner Receipt's
            # ``originalInvocationId`` can match this journal entry.
            invocation_id=original_invocation_id,
            # The verified Run context travels with the request so the boundary
            # can fail closed on a MUTATION that lacks it.
            owner_scope=owner_scope,
            host_invocation=host_invocation,
        )
        # Advance the phase BEFORE the boundary call: from this point the request
        # may reach the Owner, so recovery must reconcile rather than re-send.
        try:
            entry = self._journal.advance_phase(
                original_invocation_id, DISPATCH_PHASE_ATTEMPTED
            )
        except Exception as exc:  # noqa: BLE001 - a phase write failure must abort
            _fail(
                MutationGatewayCode.JOURNAL_FAILED,
                "the dispatch phase could not be advanced; nothing was dispatched",
                details={
                    "originalInvocationId": original_invocation_id,
                    "reason": type(exc).__name__,
                },
            )
        try:
            outcome = self._boundary.dispatch(request, scope)
        except Exception as exc:  # noqa: BLE001 - boundary defects stay fail-closed
            # The journal entry exists, so recovery reconciles instead of
            # re-sending. Nothing here claims the mutation happened.
            _fail(
                MutationGatewayCode.DISPATCH_FAILED,
                "the action boundary failed after the invocation was journaled",
                details={
                    "reason": type(exc).__name__,
                    "originalInvocationId": original_invocation_id,
                },
            )
        if outcome.status == ActionStatus.REJECTED:
            return MutationResult(
                code=MutationGatewayCode.REJECTED,
                outcome=outcome,
                journal_entry=entry,
            )
        # A successful IPC response is NOT a commit; the Owner outcome is resolved
        # only from authoritative evidence for THIS original invocation. The
        # evidence is consulted even when the invoke itself did not produce a
        # positive observation: the Provider's call may have timed out while the
        # Owner already accepted (and parked) the frame.
        raw: object | None = None
        evidence_failure: str | None = None
        if self._owner_evidence is not None:
            try:
                raw = self._owner_evidence.fetch(original_invocation_id)
            except Exception as exc:  # noqa: BLE001 - transport defects stay UNKNOWN
                evidence_failure = type(exc).__name__
        if raw is not None and type(raw) is OwnerEvidence:
            try:
                owner_outcome = self._coordinator.evaluate(entry, raw)
            except Exception as exc:  # noqa: BLE001 - mismatched evidence fails closed
                owner_outcome = None
                evidence_failure = type(exc).__name__
            if owner_outcome is not None:
                if owner_outcome.status == OwnerOutcomeStatus.PARKED:
                    # The Owner accepted the invocation but has not terminalised
                    # it: the Run waits for the external continuation. No retry,
                    # no second journal entry, no claim of failure or commit.
                    return MutationResult(
                        code=MutationGatewayCode.PARKED,
                        outcome=outcome,
                        journal_entry=entry,
                        owner_outcome=owner_outcome,
                        detail=owner_outcome.detail,
                        parked=True,
                    )
                if owner_outcome.status == OwnerOutcomeStatus.COMMITTED:
                    code = MutationGatewayCode.COMMITTED
                elif owner_outcome.status == OwnerOutcomeStatus.NOT_COMMITTED:
                    code = MutationGatewayCode.NOT_COMMITTED
                else:
                    code = MutationGatewayCode.UNKNOWN
                return MutationResult(
                    code=code,
                    outcome=outcome,
                    journal_entry=entry,
                    owner_outcome=owner_outcome,
                    detail=None,
                )
        elif raw is not None:
            return MutationResult(
                code=MutationGatewayCode.UNKNOWN,
                outcome=outcome,
                journal_entry=entry,
                detail="Owner evidence source returned an unusable value",
            )
        if _provider_reports_parked(outcome):
            # An explicit Provider parked signal is contract evidence even before
            # the Owner receipt is queryable.
            return MutationResult(
                code=MutationGatewayCode.PARKED,
                outcome=outcome,
                journal_entry=entry,
                detail="the Provider reported the invocation as parked",
                parked=True,
            )
        if outcome.status != ActionStatus.OBSERVATION:
            return MutationResult(
                code=MutationGatewayCode.UNKNOWN,
                outcome=outcome,
                journal_entry=entry,
                detail=(
                    "the Provider dispatch did not observe a result; the Owner "
                    "outcome is UNKNOWN"
                    + (
                        f" (evidence unavailable: {evidence_failure})"
                        if evidence_failure is not None
                        else ""
                    )
                ),
            )
        # Positive IPC observation with no usable Owner evidence is UNKNOWN: an
        # observation is not a commit.
        return MutationResult(
            code=MutationGatewayCode.UNKNOWN,
            outcome=outcome,
            journal_entry=entry,
            detail=(
                "no authoritative Owner evidence was available"
                + (
                    f" (evidence unavailable: {evidence_failure})"
                    if evidence_failure is not None
                    else ""
                )
            ),
        )

    def resolve_owner_outcome(
        self, original_invocation_id: str, evidence: OwnerEvidence
    ) -> OwnerOutcome:
        """Reconcile a journaled invocation against authoritative Owner evidence."""
        lookup = getattr(self._journal, "lookup", None)
        entry = lookup(original_invocation_id) if callable(lookup) else None
        if entry is None:
            _fail(
                MutationGatewayCode.IDENTITY_INVALID,
                "no journaled original invocation to reconcile",
                details={"originalInvocationId": original_invocation_id},
            )
        return self._coordinator.evaluate(entry, evidence)
