"""SR-007 D3: internal-only exact-original Reconcile decision.

A mutation whose outcome is UNKNOWN must be resolved by asking the Owner about
**the original invocation** — never by dispatching a new one. This module models
that exchange strictly and contains no business knowledge:

* it accepts only a Reconcile decision that names the journaled
  ``originalInvocationId``;
* it rejects any decision that reports a re-dispatch (``reDispatched`` must be
  literally ``false``) — the Owner's reconcile contract forbids retrying;
* it maps the Owner decision onto the existing :class:`OwnerOutcome` vocabulary,
  never inventing a new state, and never promoting an unresolved decision;
* it does not perform the exchange itself: the fetch is an injected port, so the
  private typed MAS handler can be wired without changing this module.

Contract source: the published Owner MAS 1.6.0 ``reconcile-decision.schema.json``
(``urn:openamsm:mas:v2:reconcile-decision``), whose required fields are
``resolved`` and ``reDispatched`` and whose optional ``state``/``receipt`` reuse
the mutation receipt vocabulary.

Production call point (F6, deliberately not faked here): this reconciler is
*not* wired to a Run supervisor yet. A production call point needs two ports
that do not exist in this PR and must not be invented as stubs:

1. a production :class:`ReconcileFetcher` — the private typed MAS handler that
   performs the exact-original Reconcile exchange (the scripted test double is
   not a transport); and
2. a recovery entry point that can enumerate journaled invocations still in the
   ``attempted`` dispatch phase across a process restart. ``InvocationJournal``
   currently exposes ``record`` / ``lookup`` / ``advance_phase`` only, so there
   is no durable "list unresolved originals" surface to drive reconciliation.

Until both exist, an UNKNOWN mutation correctly stops the Run; nothing here
auto-retries or fakes a reconcile.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from .invocation_journal import (
    InvocationJournalCode,
    InvocationJournalEntry,
    OwnerOutcome,
    OwnerOutcomeCoordinator,
    OwnerOutcomeStatus,
)

__all__ = [
    "RECONCILE_CODES",
    "ReconcileCode",
    "ReconcileDecision",
    "ReconcileError",
    "ReconcileFetcher",
    "ReconcileOutcome",
    "ReconcileRequest",
    "OwnerOutcomeReconciler",
]

RECONCILE_STATES = frozenset(
    (OwnerOutcomeStatus.COMMITTED, OwnerOutcomeStatus.NOT_COMMITTED, OwnerOutcomeStatus.UNKNOWN)
)


class ReconcileCode:
    """Stable private diagnostics of the Reconcile decision path."""

    DECISION_INVALID = "RECONCILE_DECISION_INVALID"
    DECISION_IDENTITY_MISMATCH = "RECONCILE_DECISION_IDENTITY_MISMATCH"
    DECISION_REDISPATCHED = "RECONCILE_DECISION_REDISPATCHED"
    DECISION_UNRESOLVED = "RECONCILE_DECISION_UNRESOLVED"
    DECISION_STATE_INVALID = "RECONCILE_DECISION_STATE_INVALID"
    FETCH_FAILED = "RECONCILE_FETCH_FAILED"
    NOT_RECONCILABLE = "RECONCILE_NOT_RECONCILABLE"
    COMMITTED = "RECONCILE_COMMITTED"
    NOT_COMMITTED = "RECONCILE_NOT_COMMITTED"
    STILL_UNKNOWN = "RECONCILE_STILL_UNKNOWN"


RECONCILE_CODES = frozenset(
    value
    for name, value in vars(ReconcileCode).items()
    if name.isupper() and isinstance(value, str)
)


class ReconcileError(ValueError):
    """Fail-closed reconcile error (never a business rejection)."""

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


def _reconcile_fail(
    code: str, message: str, *, details: Mapping[str, Any] | None = None
) -> None:
    raise ReconcileError(code, message, details=details)


@dataclass(frozen=True, slots=True)
class ReconcileRequest:
    """One exact-original Reconcile query.

    Every field is taken from the journaled entry. The Owner identity and
    operator/reason are explicit so the exchange can be audited; nothing here is
    derived from Skill text or model output.
    """

    original_invocation_id: str
    deployment_id: str
    owner_instance_id: str
    operator: str
    reason: str


@dataclass(frozen=True, slots=True)
class ReconcileDecision:
    """The Owner's reconcile answer, validated against its published shape."""

    original_invocation_id: str
    resolved: bool
    re_dispatched: bool
    state: str | None
    receipt: Mapping[str, Any] | None
    reason: str | None


class ReconcileFetcher(Protocol):
    """Port that performs the internal-only exact-original Reconcile exchange.

    The production implementation is the private typed MAS handler reachable only
    from the Owner Outcome Coordinator; it is not exposed to any Skill or Action.
    """

    def fetch(self, request: ReconcileRequest) -> Mapping[str, Any]:
        ...


@dataclass(frozen=True, slots=True)
class ReconcileOutcome:
    """Result of reconciling one original invocation."""

    code: str
    owner_outcome: OwnerOutcome
    decision: ReconcileDecision | None = None

    @property
    def committed(self) -> bool:
        return self.owner_outcome.status == OwnerOutcomeStatus.COMMITTED

    @property
    def still_unknown(self) -> bool:
        return self.owner_outcome.status == OwnerOutcomeStatus.UNKNOWN


class OwnerOutcomeReconciler:
    """Resolves an UNKNOWN original invocation through exact-original Reconcile.

    The reconciler never dispatches a mutation. It rejects any decision claiming a
    re-dispatch, and it never upgrades an unresolved decision.
    """

    __slots__ = ("_coordinator", "_fetcher")

    def __init__(
        self,
        *,
        fetcher: ReconcileFetcher,
        coordinator: OwnerOutcomeCoordinator | None = None,
    ) -> None:
        fetch = getattr(fetcher, "fetch", None)
        if not callable(fetch):
            _reconcile_fail(
                ReconcileCode.DECISION_INVALID,
                "reconciler requires a Reconcile fetch port",
            )
        self._fetcher = fetcher
        self._coordinator = coordinator or OwnerOutcomeCoordinator()

    def reconcile(
        self,
        entry: InvocationJournalEntry,
        *,
        operator: str,
        reason: str,
    ) -> ReconcileOutcome:
        """Ask the Owner about the original invocation and decide."""
        if type(entry) is not InvocationJournalEntry:
            _reconcile_fail(
                ReconcileCode.DECISION_INVALID,
                "reconcile requires a journal entry",
            )
        if entry.effect != "MUTATION":
            _reconcile_fail(
                ReconcileCode.NOT_RECONCILABLE,
                "only a MUTATION original invocation has a commit to reconcile",
                details={"effect": entry.effect},
            )
        if type(operator) is not str or not operator.strip():
            _reconcile_fail(
                ReconcileCode.DECISION_INVALID,
                "reconcile requires an operator identity",
            )
        if type(reason) is not str or not reason.strip():
            _reconcile_fail(
                ReconcileCode.DECISION_INVALID,
                "reconcile requires a reason",
            )
        request = ReconcileRequest(
            original_invocation_id=entry.original_invocation_id,
            deployment_id=entry.owner.deployment_id,
            owner_instance_id=entry.owner.instance_id,
            operator=operator,
            reason=reason,
        )
        try:
            raw = self._fetcher.fetch(request)
        except Exception as exc:  # noqa: BLE001 - transport defects fail closed
            _reconcile_fail(
                ReconcileCode.FETCH_FAILED,
                "the Owner Reconcile exchange failed; the outcome stays UNKNOWN",
                details={
                    "originalInvocationId": entry.original_invocation_id,
                    "reason": type(exc).__name__,
                },
            )
        decision = self._validate(entry, raw)
        if decision.receipt is None:
            # A resolved decision without a receipt cannot prove a commit.
            return ReconcileOutcome(
                code=ReconcileCode.STILL_UNKNOWN,
                decision=decision,
                owner_outcome=OwnerOutcome(
                    status=OwnerOutcomeStatus.UNKNOWN,
                    code=InvocationJournalCode.UNKNOWN,
                    original_invocation_id=entry.original_invocation_id,
                    detail=(
                        "the Owner decision carried no receipt; the outcome "
                        "remains UNKNOWN"
                    ),
                ),
            )
        # The reconcile contract carries no commit proof, so this path uses the
        # coordinator's receipt-only rule; the basis is RECONCILE_DECISION so a
        # commit decided here can never be confused with a receipt+proof commit.
        try:
            owner_outcome = self._coordinator.evaluate_reconcile_receipt(
                entry, decision.receipt
            )
        except Exception as exc:  # noqa: BLE001 - a bad receipt fails closed
            _reconcile_fail(
                ReconcileCode.DECISION_INVALID,
                "the reconciled receipt does not match the original invocation",
                details={"reason": type(exc).__name__},
            )
        if owner_outcome.status == OwnerOutcomeStatus.COMMITTED:
            code = ReconcileCode.COMMITTED
        elif owner_outcome.status == OwnerOutcomeStatus.NOT_COMMITTED:
            code = ReconcileCode.NOT_COMMITTED
        else:
            code = ReconcileCode.STILL_UNKNOWN
        return ReconcileOutcome(
            code=code, owner_outcome=owner_outcome, decision=decision
        )

    def _validate(
        self, entry: InvocationJournalEntry, raw: object
    ) -> ReconcileDecision:
        if not isinstance(raw, Mapping):
            _reconcile_fail(
                ReconcileCode.DECISION_INVALID,
                "Owner Reconcile decision must be an object",
            )
        invocation = raw.get("originalInvocationId")
        if invocation != entry.original_invocation_id:
            _reconcile_fail(
                ReconcileCode.DECISION_IDENTITY_MISMATCH,
                "Reconcile decision names a different original invocation",
                details={
                    "expected": entry.original_invocation_id,
                    "actual": str(invocation),
                },
            )
        redispatch = raw.get("reDispatched")
        if redispatch is not False:
            # The Owner contract fixes reDispatched to the constant false; any
            # other value means the exchange did something we cannot accept.
            _reconcile_fail(
                ReconcileCode.DECISION_REDISPATCHED,
                "a Reconcile decision must never re-dispatch the mutation",
                details={"reDispatched": str(redispatch)},
            )
        resolved = raw.get("resolved")
        if type(resolved) is not bool:
            _reconcile_fail(
                ReconcileCode.DECISION_INVALID,
                "Reconcile decision requires a boolean resolved flag",
            )
        state = raw.get("state")
        if state is not None and state not in RECONCILE_STATES:
            _reconcile_fail(
                ReconcileCode.DECISION_STATE_INVALID,
                "Reconcile decision state is not a known Owner state",
                details={"state": str(state)},
            )
        receipt = raw.get("receipt")
        if receipt is not None and not isinstance(receipt, Mapping):
            _reconcile_fail(
                ReconcileCode.DECISION_INVALID,
                "Reconcile decision receipt must be an object",
            )
        if not resolved and receipt is not None:
            _reconcile_fail(
                ReconcileCode.DECISION_INVALID,
                "an unresolved decision must not carry a receipt",
            )
        reason = raw.get("reason")
        return ReconcileDecision(
            original_invocation_id=entry.original_invocation_id,
            resolved=resolved,
            re_dispatched=False,
            state=state if type(state) is str else None,
            receipt=receipt,
            reason=reason if type(reason) is str else None,
        )
