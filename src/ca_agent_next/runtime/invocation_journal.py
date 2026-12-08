"""SR-007 D3 first increment: original Invocation Journal and Owner Outcome.

This module owns two things the deterministic slice needs before any real Owner
mutation can be claimed:

* an **original Invocation Journal** that records the whole business identity of
  a mutation *before* dispatch, so a timeout/crash/replay can reconcile the
  original invocation instead of inventing a new one;
* an **Owner Outcome** decision computed only from the authority evidence for
  that original invocation: the Owner Receipt and its Commit Proof, matched
  field by field against the recorded identity.

It deliberately does not dispatch anything, does not talk to the Owner, and does
not read a database. The journal store and the receipt fetch are injected ports;
the default store is in-process and explicitly labelled non-durable so a crash
loses it (that is what the injection is for).

Contract sources (read-only, already published): the Owner MAS 1.6.0
``receipt.schema.json`` (``openamsm.mas-mutation-receipt/v1``) and
``proof.schema.json`` (``openamsm.mas-commit-proof/v1``).

Hard rules enforced here, mirroring SR-007 §5.2:

* a receipt/proof is authoritative only for the **original invocation** it names;
* every identity field must match the journal exactly — one mismatch is a
  rejection, never a partial acceptance;
* ``UNKNOWN`` never becomes ``COMMITTED``;
* HTTP 200 / IPC success / notification delivery are not commit evidence and
  are not even inputs to this module.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Any, Protocol

__all__ = [
    "INVOCATION_JOURNAL_CODES",
    "CommitBasis",
    "InMemoryInvocationJournal",
    "InvocationJournalEntry",
    "InvocationJournalError",
    "InvocationJournalCode",
    "OwnerEvidence",
    "OwnerIdentity",
    "OwnerOutcome",
    "OwnerOutcomeCoordinator",
    "OwnerOutcomeStatus",
    "OwnerScope",
    "TransactionIdentity",
    "journal_entry_digest",
]

RECEIPT_SCHEMA_VERSION = "openamsm.mas-mutation-receipt/v1"
PROOF_SCHEMA_VERSION = "openamsm.mas-commit-proof/v1"

#: Domain separator so a journal digest can never collide with an artifact one.
_DIGEST_DOMAIN = b"ca-agent-next/invocation-journal/1\n"


class InvocationJournalCode:
    """Stable private diagnostics of the journal and outcome coordinator.

    These are Next-internal codes. Owner receipts keep their own
    ``state``/``failureClass`` vocabulary; this module never redefines it.
    """

    CONFIGURATION_INVALID = "JOURNAL_CONFIGURATION_INVALID"
    ENTRY_INVALID = "JOURNAL_ENTRY_INVALID"
    ENTRY_EXISTS = "JOURNAL_ENTRY_EXISTS"
    ENTRY_NOT_FOUND = "JOURNAL_ENTRY_NOT_FOUND"
    INVOCATION_MISMATCH = "JOURNAL_INVOCATION_MISMATCH"
    RECEIPT_INVALID = "OWNER_RECEIPT_INVALID"
    RECEIPT_IDENTITY_MISMATCH = "OWNER_RECEIPT_IDENTITY_MISMATCH"
    RECEIPT_NOT_TERMINAL = "OWNER_RECEIPT_NOT_TERMINAL"
    PROOF_INVALID = "OWNER_COMMIT_PROOF_INVALID"
    PROOF_IDENTITY_MISMATCH = "OWNER_COMMIT_PROOF_IDENTITY_MISMATCH"
    PROOF_DISAGREES = "OWNER_COMMIT_PROOF_DISAGREES"
    NOT_COMMITTED = "OWNER_OUTCOME_NOT_COMMITTED"
    PARKED = "OWNER_OUTCOME_PARKED"
    UNKNOWN = "OWNER_OUTCOME_UNKNOWN"


INVOCATION_JOURNAL_CODES = frozenset(
    value
    for name, value in vars(InvocationJournalCode).items()
    if name.isupper() and isinstance(value, str)
)


class InvocationJournalError(ValueError):
    """Fail-closed journal/outcome error."""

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
    raise InvocationJournalError(code, message, details=details)


def _require_text(value: object, field_name: str, *, code: str) -> str:
    if type(value) is not str or not value:
        _fail(code, f"{field_name} must be a non-empty string", details={"field": field_name})
    return value


class OwnerOutcomeStatus:
    """Owner outcome of one original invocation."""

    COMMITTED = "COMMITTED"
    NOT_COMMITTED = "NOT_COMMITTED"
    #: The Owner accepted the original invocation but has not terminalised it:
    #: the frame is **parked** awaiting an external SBI continuation. Distinct
    #: from a terminal UNKNOWN (a hard, decided failure state).
    PARKED = "PARKED"
    UNKNOWN = "UNKNOWN"


class CommitBasis:
    """How a COMMITTED decision was reached.

    Only ``RECEIPT_AND_PROOF`` is authoritative evidence of commit. The others
    exist so a caller can never confuse them with it.
    """

    RECEIPT_AND_PROOF = "receipt-and-proof"
    RECONCILE_DECISION = "reconcile-decision"
    NONE = "none"


# ---------------------------------------------------------------------------
# Identity value objects (exact field names from the Owner Receipt schema)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class OwnerScope:
    """Owner session scope; every field participates in receipt matching."""

    supi: str
    psi: int
    session_ref: str
    session_generation: str
    sm_context_ref: str | None = None

    def as_mapping(self) -> Mapping[str, Any]:
        payload: dict[str, Any] = {
            "supi": self.supi,
            "psi": self.psi,
            "sessionRef": self.session_ref,
            "sessionGeneration": self.session_generation,
        }
        if self.sm_context_ref is not None:
            payload["smContextRef"] = self.sm_context_ref
        return MappingProxyType(payload)


@dataclass(frozen=True, slots=True)
class TransactionIdentity:
    """Transaction/correlation identity; ``correlationId`` is mandatory."""

    correlation_id: str
    frame_epoch: str | None = None
    n4_seid: str | None = None
    policy_assoc_id: str | None = None
    release_generation: str | None = None
    release_txn: str | None = None
    upf_id: str | None = None

    def as_mapping(self) -> Mapping[str, Any]:
        payload: dict[str, Any] = {"correlationId": self.correlation_id}
        for field_name, attr in (
            ("frameEpoch", "frame_epoch"),
            ("n4Seid", "n4_seid"),
            ("policyAssocId", "policy_assoc_id"),
            ("releaseGeneration", "release_generation"),
            ("releaseTxn", "release_txn"),
            ("upfId", "upf_id"),
        ):
            value = getattr(self, attr)
            if value is not None:
                payload[field_name] = value
        return MappingProxyType(payload)


@dataclass(frozen=True, slots=True)
class OwnerIdentity:
    """Owner publication/instance identity; all four fields are required."""

    owner_id: str
    instance_id: str
    build_identity: str
    deployment_id: str

    def as_mapping(self) -> Mapping[str, Any]:
        return MappingProxyType(
            {
                "id": self.owner_id,
                "instanceId": self.instance_id,
                "buildIdentity": self.build_identity,
                "deploymentId": self.deployment_id,
            }
        )


@dataclass(frozen=True, slots=True)
class InvocationJournalEntry:
    """The business identity of one mutation, recorded **before** dispatch.

    ``original_invocation_id`` must be allocated once and reused verbatim by
    every retry, reconcile and receipt comparison. ``run_id`` / ``node_id`` /
    ``stage`` tie the entry back to the pinned Run cursor so recovery never has
    to re-resolve the Skill.
    """

    original_invocation_id: str
    run_id: str
    node_id: str
    stage: str
    capability_id: str
    callable_id: str
    effect: str
    binding_dependency_id: str
    binding_stable_package_id: str
    assurance_digest: str
    catalog_generation: int
    scope: OwnerScope
    transaction: TransactionIdentity
    owner: OwnerIdentity
    argument_digest: str
    dispatch_phase: str

    def identity(self) -> tuple[Any, ...]:
        """The exact tuple a receipt/proof must match field by field."""
        return (
            self.original_invocation_id,
            self.owner.owner_id,
            self.owner.instance_id,
            self.owner.build_identity,
            self.owner.deployment_id,
            self.scope.supi,
            self.scope.psi,
            self.scope.session_ref,
            self.scope.session_generation,
            self.transaction.correlation_id,
            self.capability_id,
            self.callable_id,
            self.effect,
        )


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
        _fail(InvocationJournalCode.ENTRY_INVALID, "value is not canonicalizable")


def journal_entry_digest(entry: InvocationJournalEntry) -> str:
    """Stable digest of one journal entry (Run/outcome pinning aid)."""
    if type(entry) is not InvocationJournalEntry:
        _fail(
            InvocationJournalCode.ENTRY_INVALID,
            "journal digest requires an InvocationJournalEntry",
        )
    payload = {
        "kind": "invocation-journal-entry",
        "originalInvocationId": entry.original_invocation_id,
        "runId": entry.run_id,
        "node": [entry.node_id, entry.stage],
        "capabilityId": entry.capability_id,
        "callableId": entry.callable_id,
        "effect": entry.effect,
        "dependency": [
            entry.binding_dependency_id,
            entry.binding_stable_package_id,
        ],
        "assurance": entry.assurance_digest,
        "catalogGeneration": entry.catalog_generation,
        "scope": dict(entry.scope.as_mapping()),
        "transaction": dict(entry.transaction.as_mapping()),
        "owner": dict(entry.owner.as_mapping()),
        "argumentDigest": entry.argument_digest,
        "dispatchPhase": entry.dispatch_phase,
    }
    return "sha256:" + hashlib.sha256(_DIGEST_DOMAIN + _canonical(payload)).hexdigest()


# ---------------------------------------------------------------------------
# Journal store port
# ---------------------------------------------------------------------------


class InvocationJournal(Protocol):
    """Durable-enough store of original invocation entries.

    The production implementation must reuse the Host's existing persistence
    boundary (F04 §5.5); this module must never grow a second business database.
    """

    #: Whether entries survive a process crash. The production journal MUST be
    #: durable; the in-process default is explicitly not.
    durable: bool

    def record(self, entry: InvocationJournalEntry) -> None:
        ...

    def lookup(self, original_invocation_id: str) -> InvocationJournalEntry | None:
        ...

    def advance_phase(
        self, original_invocation_id: str, dispatch_phase: str
    ) -> InvocationJournalEntry:
        """Record that the original invocation reached a later dispatch phase.

        Must be durable before the caller proceeds to dispatch. A journal that
        cannot persist the phase must raise: silently continuing would leave a
        record claiming "prepared" for a mutation that may already be in flight.
        """
        ...


class InMemoryInvocationJournal:
    """Explicitly NON-DURABLE in-process journal for tests and early wiring.

    ``durable = False`` is part of the public surface so a caller can never
    mistake this for crash-safe storage.
    """

    durable = False

    __slots__ = ("_entries", "_lock")

    def __init__(self) -> None:
        self._entries: dict[str, InvocationJournalEntry] = {}
        self._lock = threading.RLock()

    def record(self, entry: InvocationJournalEntry) -> None:
        if type(entry) is not InvocationJournalEntry:
            _fail(
                InvocationJournalCode.ENTRY_INVALID,
                "journal accepts InvocationJournalEntry values only",
            )
        with self._lock:
            if entry.original_invocation_id in self._entries:
                _fail(
                    InvocationJournalCode.ENTRY_EXISTS,
                    "original invocation ID is already journaled",
                    details={"originalInvocationId": entry.original_invocation_id},
                )
            self._entries[entry.original_invocation_id] = entry

    def lookup(self, original_invocation_id: str) -> InvocationJournalEntry | None:
        _require_text(
            original_invocation_id,
            "originalInvocationId",
            code=InvocationJournalCode.ENTRY_INVALID,
        )
        with self._lock:
            return self._entries.get(original_invocation_id)

    def advance_phase(
        self, original_invocation_id: str, dispatch_phase: str
    ) -> InvocationJournalEntry:
        _require_text(
            original_invocation_id,
            "originalInvocationId",
            code=InvocationJournalCode.ENTRY_INVALID,
        )
        _require_text(
            dispatch_phase,
            "dispatchPhase",
            code=InvocationJournalCode.ENTRY_INVALID,
        )
        with self._lock:
            current = self._entries.get(original_invocation_id)
            if current is None:
                _fail(
                    InvocationJournalCode.ENTRY_NOT_FOUND,
                    "no journal entry to advance",
                    details={"originalInvocationId": original_invocation_id},
                )
            advanced = replace(current, dispatch_phase=dispatch_phase)
            self._entries[original_invocation_id] = advanced
            return advanced

    def require(self, original_invocation_id: str) -> InvocationJournalEntry:
        entry = self.lookup(original_invocation_id)
        if entry is None:
            _fail(
                InvocationJournalCode.ENTRY_NOT_FOUND,
                "no journal entry for this original invocation",
                details={"originalInvocationId": original_invocation_id},
            )
        return entry


# ---------------------------------------------------------------------------
# Owner evidence and outcome
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class OwnerEvidence:
    """The raw Owner receipt and, when present, its commit proof."""

    receipt: Mapping[str, Any]
    proof: Mapping[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class OwnerOutcome:
    """Owner outcome of one original invocation.

    ``status`` is the only business result. ``code`` explains a non-committed or
    unknown result and is never a substitute for the status.
    """

    status: str
    code: str
    original_invocation_id: str
    basis: str = CommitBasis.NONE
    receipt_state: str | None = None
    detail: str | None = None
    receipt_id: str | None = None
    #: Owner-reported ``resultDigest`` verbatim. This module never parses,
    #: recomputes or trusts it as self-proving content: it is carried so the
    #: Host/Journal and any exact-original reconcile can compare it against the
    #: same invocation later. ``None`` when the receipt omits it.
    result_digest: str | None = None


class OwnerOutcomeCoordinator:
    """Derives an :class:`OwnerOutcome` from authority evidence only.

    The coordinator is internal-only: it is not reachable from a Skill, an LLM or
    a normal Action. It never dispatches and never retries a mutation.
    """

    __slots__ = ()

    def evaluate(
        self,
        entry: InvocationJournalEntry,
        evidence: OwnerEvidence,
    ) -> OwnerOutcome:
        if type(entry) is not InvocationJournalEntry:
            _fail(
                InvocationJournalCode.ENTRY_INVALID,
                "outcome evaluation requires a journal entry",
            )
        if entry.effect != "MUTATION":
            # This module is the original-invocation journal for mutations. A
            # READ has an Observation, not a commit, so it must not enter the
            # COMMITTED decision path at all.
            _fail(
                InvocationJournalCode.ENTRY_INVALID,
                "Owner commit outcome requires a MUTATION invocation",
                details={"effect": entry.effect},
            )
        if type(evidence) is not OwnerEvidence:
            _fail(
                InvocationJournalCode.RECEIPT_INVALID,
                "outcome evaluation requires raw Owner evidence",
            )
        receipt = evidence.receipt
        if not isinstance(receipt, Mapping):
            _fail(
                InvocationJournalCode.RECEIPT_INVALID,
                "Owner receipt must be an object",
            )
        self._require_receipt_identity(entry, receipt)
        state = receipt.get("state")
        if state not in (
            OwnerOutcomeStatus.COMMITTED,
            OwnerOutcomeStatus.NOT_COMMITTED,
            OwnerOutcomeStatus.UNKNOWN,
        ):
            _fail(
                InvocationJournalCode.RECEIPT_INVALID,
                "Owner receipt state is not a known terminal state",
                details={"state": str(state)},
            )
        receipt_id = receipt.get("receiptId")
        result_digest = receipt.get("resultDigest")
        result_digest = result_digest if type(result_digest) is str else None
        phase = receipt.get("phase")
        if phase != "TERMINAL":
            if state == OwnerOutcomeStatus.COMMITTED:
                # A receipt that claims COMMITTED must be TERMINAL. This is an
                # inconsistent receipt, not a parked frame.
                _fail(
                    InvocationJournalCode.RECEIPT_NOT_TERMINAL,
                    "a COMMITTED receipt must be in the TERMINAL phase",
                    details={"phase": str(phase)},
                )
            # The Owner contract records an accepted-but-not-finished frame as a
            # non-TERMINAL receipt (PREPARED). That is a *parked* invocation
            # awaiting an external continuation, NOT a terminal UNKNOWN: the Run
            # must wait for that continuation instead of failing.
            return OwnerOutcome(
                status=OwnerOutcomeStatus.PARKED,
                code=InvocationJournalCode.PARKED,
                original_invocation_id=entry.original_invocation_id,
                receipt_state=state,
                receipt_id=receipt_id if type(receipt_id) is str else None,
                result_digest=result_digest,
                detail=(
                    "Owner receipt is not TERMINAL; the invocation is parked "
                    "awaiting an external continuation"
                ),
            )
        if state == OwnerOutcomeStatus.UNKNOWN:
            return OwnerOutcome(
                status=OwnerOutcomeStatus.UNKNOWN,
                code=InvocationJournalCode.UNKNOWN,
                original_invocation_id=entry.original_invocation_id,
                receipt_state=state,
                receipt_id=receipt_id if type(receipt_id) is str else None,
                result_digest=result_digest,
                detail=(
                    "Owner reports UNKNOWN; this is never promoted to COMMITTED "
                    "and must be reconciled against the original invocation"
                ),
            )
        if state == OwnerOutcomeStatus.NOT_COMMITTED:
            return OwnerOutcome(
                status=OwnerOutcomeStatus.NOT_COMMITTED,
                code=InvocationJournalCode.NOT_COMMITTED,
                original_invocation_id=entry.original_invocation_id,
                receipt_state=state,
                receipt_id=receipt_id if type(receipt_id) is str else None,
                result_digest=result_digest,
                detail=_receipt_detail(receipt),
            )
        # From here on the receipt claims COMMITTED: it must be terminal and must
        # carry a commit proof that agrees for the SAME original invocation.
        if receipt.get("phase") != "TERMINAL":
            _fail(
                InvocationJournalCode.RECEIPT_NOT_TERMINAL,
                "a COMMITTED receipt must be in the TERMINAL phase",
                details={"phase": str(receipt.get("phase"))},
            )
        if evidence.proof is None:
            _fail(
                InvocationJournalCode.PROOF_INVALID,
                "a COMMITTED receipt requires its Owner commit proof",
            )
        proof = evidence.proof
        if not isinstance(proof, Mapping):
            _fail(
                InvocationJournalCode.PROOF_INVALID,
                "Owner commit proof must be an object",
            )
        proof_invocation = proof.get("originalInvocationId")
        if proof_invocation != entry.original_invocation_id:
            _fail(
                InvocationJournalCode.PROOF_IDENTITY_MISMATCH,
                "commit proof names a different original invocation",
                details={
                    "expected": entry.original_invocation_id,
                    "actual": str(proof_invocation),
                },
            )
        commit_state = proof.get("commitState")
        if commit_state == "NOT_COMMITTED":
            _fail(
                InvocationJournalCode.PROOF_DISAGREES,
                "receipt says COMMITTED but the commit proof says NOT_COMMITTED",
            )
        if commit_state != "COMMITTED":
            _fail(
                InvocationJournalCode.PROOF_INVALID,
                "commit proof commitState is not a known value",
                details={"commitState": str(commit_state)},
            )
        return OwnerOutcome(
            status=OwnerOutcomeStatus.COMMITTED,
            code="OWNER_OUTCOME_COMMITTED",
            original_invocation_id=entry.original_invocation_id,
            basis=CommitBasis.RECEIPT_AND_PROOF,
            receipt_state=state,
            receipt_id=receipt_id if type(receipt_id) is str else None,
            result_digest=result_digest,
        )

    def evaluate_reconcile_receipt(
        self,
        entry: InvocationJournalEntry,
        receipt: Mapping[str, Any],
    ) -> OwnerOutcome:
        """Decide an outcome from an Owner **Reconcile** receipt.

        The published reconcile-decision Schema forbids additional properties and
        carries no commit proof, so the receipt+proof rule of
        :meth:`evaluate` cannot apply on this path. What the Owner attests here is
        "this is what happened to that original invocation, and I did not
        re-dispatch it"; the caller must already have validated ``resolved`` and
        ``reDispatched``.

        ``basis`` is ``CommitBasis.RECONCILE_DECISION`` — never
        ``RECEIPT_AND_PROOF`` — so a COMMITTED decided this way can always be told
        apart from a directly receipted commit.
        """
        if type(entry) is not InvocationJournalEntry:
            _fail(
                InvocationJournalCode.ENTRY_INVALID,
                "outcome evaluation requires a journal entry",
            )
        if entry.effect != "MUTATION":
            _fail(
                InvocationJournalCode.ENTRY_INVALID,
                "Owner commit outcome requires a MUTATION invocation",
                details={"effect": entry.effect},
            )
        if not isinstance(receipt, Mapping):
            _fail(
                InvocationJournalCode.RECEIPT_INVALID,
                "Owner receipt must be an object",
            )
        self._require_receipt_identity(entry, receipt)
        state = receipt.get("state")
        if state not in (
            OwnerOutcomeStatus.COMMITTED,
            OwnerOutcomeStatus.NOT_COMMITTED,
            OwnerOutcomeStatus.UNKNOWN,
        ):
            _fail(
                InvocationJournalCode.RECEIPT_INVALID,
                "Owner receipt state is not a known terminal state",
                details={"state": str(state)},
            )
        receipt_id = receipt.get("receiptId")
        result_digest = receipt.get("resultDigest")
        result_digest = result_digest if type(result_digest) is str else None
        if state == OwnerOutcomeStatus.COMMITTED and receipt.get("phase") != "TERMINAL":
            _fail(
                InvocationJournalCode.RECEIPT_NOT_TERMINAL,
                "a COMMITTED receipt must be in the TERMINAL phase",
                details={"phase": str(receipt.get("phase"))},
            )
        if state == OwnerOutcomeStatus.COMMITTED:
            return OwnerOutcome(
                status=OwnerOutcomeStatus.COMMITTED,
                code="OWNER_OUTCOME_COMMITTED",
                original_invocation_id=entry.original_invocation_id,
                basis=CommitBasis.RECONCILE_DECISION,
                receipt_state=state,
                receipt_id=receipt_id if type(receipt_id) is str else None,
                result_digest=result_digest,
            )
        if state == OwnerOutcomeStatus.NOT_COMMITTED:
            return OwnerOutcome(
                status=OwnerOutcomeStatus.NOT_COMMITTED,
                code=InvocationJournalCode.NOT_COMMITTED,
                original_invocation_id=entry.original_invocation_id,
                basis=CommitBasis.RECONCILE_DECISION,
                receipt_state=state,
                receipt_id=receipt_id if type(receipt_id) is str else None,
                result_digest=result_digest,
                detail=_receipt_detail(receipt),
            )
        return OwnerOutcome(
            status=OwnerOutcomeStatus.UNKNOWN,
            code=InvocationJournalCode.UNKNOWN,
            original_invocation_id=entry.original_invocation_id,
            receipt_state=state,
            receipt_id=receipt_id if type(receipt_id) is str else None,
            result_digest=result_digest,
            detail=(
                "Owner reports UNKNOWN; this is never promoted to COMMITTED "
                "and must be reconciled against the original invocation"
            ),
        )

    def _require_receipt_identity(
        self, entry: InvocationJournalEntry, receipt: Mapping[str, Any]
    ) -> None:
        """Every identity field must match the journal exactly."""
        receipt_invocation = receipt.get("originalInvocationId")
        if receipt_invocation != entry.original_invocation_id:
            _fail(
                InvocationJournalCode.RECEIPT_IDENTITY_MISMATCH,
                "receipt names a different original invocation",
                details={
                    "expected": entry.original_invocation_id,
                    "actual": str(receipt_invocation),
                },
            )
        owner = receipt.get("owner")
        if not isinstance(owner, Mapping):
            _fail(
                InvocationJournalCode.RECEIPT_INVALID,
                "receipt owner identity is missing",
            )
        for key, expected in (
            ("id", entry.owner.owner_id),
            ("instanceId", entry.owner.instance_id),
            ("buildIdentity", entry.owner.build_identity),
            ("deploymentId", entry.owner.deployment_id),
        ):
            if owner.get(key) != expected:
                _fail(
                    InvocationJournalCode.RECEIPT_IDENTITY_MISMATCH,
                    f"receipt owner {key} does not match the journal",
                    details={"field": f"owner.{key}"},
                )
        scope = receipt.get("scope")
        if not isinstance(scope, Mapping):
            _fail(
                InvocationJournalCode.RECEIPT_INVALID,
                "receipt scope identity is missing",
            )
        for key, expected in (
            ("supi", entry.scope.supi),
            ("psi", entry.scope.psi),
            ("sessionRef", entry.scope.session_ref),
            ("sessionGeneration", entry.scope.session_generation),
        ):
            if scope.get(key) != expected:
                _fail(
                    InvocationJournalCode.RECEIPT_IDENTITY_MISMATCH,
                    f"receipt scope {key} does not match the journal",
                    details={"field": f"scope.{key}"},
                )
        # An omitted ``smContextRef`` and an explicit JSON null are equivalent:
        # the Owner schema allows both for an unassigned SM context.
        if "smContextRef" in scope and scope.get("smContextRef") != entry.scope.sm_context_ref:
            _fail(
                InvocationJournalCode.RECEIPT_IDENTITY_MISMATCH,
                "receipt scope smContextRef does not match the journal",
                details={"field": "scope.smContextRef"},
            )
        transaction = receipt.get("transaction")
        if not isinstance(transaction, Mapping):
            _fail(
                InvocationJournalCode.RECEIPT_INVALID,
                "receipt transaction identity is missing",
            )
        for key, expected in (
            ("correlationId", entry.transaction.correlation_id),
            ("frameEpoch", entry.transaction.frame_epoch),
            ("n4Seid", entry.transaction.n4_seid),
            ("policyAssocId", entry.transaction.policy_assoc_id),
            ("releaseGeneration", entry.transaction.release_generation),
            ("releaseTxn", entry.transaction.release_txn),
            ("upfId", entry.transaction.upf_id),
        ):
            # A field the journal recorded must match exactly; a field the
            # journal left as None is not constrained (the receipt may omit it,
            # send null, or - per the Owner schema - send a concrete value).
            if expected is None:
                continue
            if transaction.get(key) != expected:
                _fail(
                    InvocationJournalCode.RECEIPT_IDENTITY_MISMATCH,
                    f"receipt transaction {key} does not match the journal",
                    details={"field": f"transaction.{key}"},
                )
        operation = receipt.get("operation")
        if not isinstance(operation, Mapping):
            _fail(
                InvocationJournalCode.RECEIPT_INVALID,
                "receipt operation identity is missing",
            )
        if operation.get("callable") != entry.callable_id:
            _fail(
                InvocationJournalCode.RECEIPT_IDENTITY_MISMATCH,
                "receipt operation callable does not match the journal",
                details={"field": "operation.callable"},
            )
        if operation.get("effect") != entry.effect:
            _fail(
                InvocationJournalCode.RECEIPT_IDENTITY_MISMATCH,
                "receipt operation effect does not match the journal",
                details={"field": "operation.effect"},
            )


def _receipt_detail(receipt: Mapping[str, Any]) -> str | None:
    failure_class = receipt.get("failureClass")
    return failure_class if type(failure_class) is str else None
