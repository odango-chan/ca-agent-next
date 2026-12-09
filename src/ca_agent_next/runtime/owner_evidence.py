"""SR-007 F3: the strict ``OwnerEvidenceSource`` over a typed Provider response.

The Mutation Gateway already resolves COMMITTED only from
:class:`~ca_agent_next.runtime.invocation_journal.OwnerEvidence` for the exact
journaled invocation, but until now the only implementation of that port was the
scripted, test-only ``DemoOwnerEvidenceSource``. This module adds the real
production-shaped implementation without inventing a transport.

Contract consumed (Provider v1 Runtime Bindings sidecar,
``commitProof.receipt`` / ``commitProof.commit``)::

    response = {
        "observation": {
            "receipt": {                       # Owner mutation receipt
                "schemaVersion": "openamsm.mas-mutation-receipt/v1",
                "originalInvocationId": "<journaled original invocation>",
                "state": "COMMITTED" | "NOT_COMMITTED" | "UNKNOWN",
                ...
            },
        },
        "commit": {                            # Owner commit proof projection
            "originalInvocationId": "<journaled original invocation>",
            "commitState": "COMMITTED" | "NOT_COMMITTED",
        },
    }

The **transport is injected**: a future Provider client implements the
``fetch_response`` port (the typed MAS handler that performs the internal-only
exchange). This module never opens a socket, calls HTTP, reads a database or
defines a second wire contract. It only turns an already-typed response into the
existing ``OwnerEvidence`` port and validates the shape strictly.

Fail-closed rules:

* no response / no receipt means "no evidence yet" → ``None`` (the gateway then
  stays UNKNOWN, never COMMITTED);
* a present but malformed response raises :class:`OwnerEvidenceError`, which the
  gateway already maps to UNKNOWN — never to COMMITTED;
* the receipt and the commit block must name the *expected* original invocation;
* a COMMITTED receipt requires a commit block that agrees (a disagreement is an
  error, not a partial commit).
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any, Protocol

from .invocation_journal import (
    RECEIPT_SCHEMA_VERSION,
    OwnerEvidence,
    OwnerOutcomeStatus,
)

__all__ = [
    "OWNER_EVIDENCE_CODES",
    "OwnerEvidenceCode",
    "OwnerEvidenceError",
    "ProviderMutationResponseSource",
    "ProviderOwnerEvidenceSource",
    "project_provider_mutation_response",
]


class OwnerEvidenceCode:
    """Stable fail-closed diagnostics of the typed Owner evidence projection."""

    SOURCE_INVALID = "OWNER_EVIDENCE_SOURCE_INVALID"
    RESPONSE_INVALID = "OWNER_EVIDENCE_RESPONSE_INVALID"
    RECEIPT_INVALID = "OWNER_EVIDENCE_RECEIPT_INVALID"
    RECEIPT_SCHEMA_VERSION_MISMATCH = "OWNER_EVIDENCE_RECEIPT_SCHEMA_MISMATCH"
    INVOCATION_MISMATCH = "OWNER_EVIDENCE_INVOCATION_MISMATCH"
    COMMIT_INVALID = "OWNER_EVIDENCE_COMMIT_INVALID"
    COMMIT_DISAGREES = "OWNER_EVIDENCE_COMMIT_DISAGREES"


OWNER_EVIDENCE_CODES = frozenset(
    value
    for name, value in vars(OwnerEvidenceCode).items()
    if name.isupper() and isinstance(value, str)
)

_TERMINAL_STATES = frozenset(
    {
        OwnerOutcomeStatus.COMMITTED,
        OwnerOutcomeStatus.NOT_COMMITTED,
        OwnerOutcomeStatus.UNKNOWN,
    }
)
_COMMIT_STATES = frozenset(
    {OwnerOutcomeStatus.COMMITTED, OwnerOutcomeStatus.NOT_COMMITTED}
)


class OwnerEvidenceError(ValueError):
    """Fail-closed rejection of an unusable Provider mutation response."""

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
    raise OwnerEvidenceError(code, message, details=details)


def _require_invocation_id(original_invocation_id: object) -> str:
    if type(original_invocation_id) is not str or not original_invocation_id:
        _fail(
            OwnerEvidenceCode.SOURCE_INVALID,
            "Owner evidence requires the journaled original invocation id",
        )
    return original_invocation_id


def project_provider_mutation_response(
    response: object,
    *,
    original_invocation_id: str,
) -> OwnerEvidence | None:
    """Project one typed Provider mutation response into Owner evidence.

    ``None`` means the Provider returned no receipt yet (no commit evidence),
    which the gateway must treat as UNKNOWN.
    """
    expected = _require_invocation_id(original_invocation_id)
    if not isinstance(response, Mapping):
        _fail(
            OwnerEvidenceCode.RESPONSE_INVALID,
            "Provider mutation response must be an object",
            details={"originalInvocationId": expected},
        )
    observation = response.get("observation")
    if observation is None:
        # No typed observation envelope at all: no evidence yet.
        return None
    if not isinstance(observation, Mapping):
        _fail(
            OwnerEvidenceCode.RESPONSE_INVALID,
            "Provider mutation response observation must be an object",
            details={"originalInvocationId": expected},
        )
    receipt = observation.get("receipt")
    if receipt is None:
        # A successful READ-shaped observation is not a commit; no receipt means
        # there is nothing authoritative to classify.
        return None
    if not isinstance(receipt, Mapping):
        _fail(
            OwnerEvidenceCode.RECEIPT_INVALID,
            "Owner mutation receipt must be an object",
            details={"originalInvocationId": expected},
        )

    schema_version = receipt.get("schemaVersion")
    if schema_version != RECEIPT_SCHEMA_VERSION:
        _fail(
            OwnerEvidenceCode.RECEIPT_SCHEMA_VERSION_MISMATCH,
            "Owner mutation receipt does not carry the pinned schemaVersion",
            details={
                "expected": RECEIPT_SCHEMA_VERSION,
                "actual": str(schema_version),
            },
        )
    receipt_invocation = receipt.get("originalInvocationId")
    if receipt_invocation != expected:
        _fail(
            OwnerEvidenceCode.INVOCATION_MISMATCH,
            "Owner mutation receipt names a different original invocation",
            details={
                "expected": expected,
                "actual": str(receipt_invocation),
            },
        )
    state = receipt.get("state")
    if state not in _TERMINAL_STATES:
        _fail(
            OwnerEvidenceCode.RECEIPT_INVALID,
            "Owner mutation receipt state is not a known Owner state",
            details={"state": str(state)},
        )

    commit = response.get("commit")
    proof: Mapping[str, Any] | None = None
    if commit is not None:
        if not isinstance(commit, Mapping):
            _fail(
                OwnerEvidenceCode.COMMIT_INVALID,
                "Owner commit block must be an object",
                details={"originalInvocationId": expected},
            )
        commit_invocation = commit.get("originalInvocationId")
        if commit_invocation != expected:
            _fail(
                OwnerEvidenceCode.INVOCATION_MISMATCH,
                "Owner commit block names a different original invocation",
                details={
                    "expected": expected,
                    "actual": str(commit_invocation),
                },
            )
        commit_state = commit.get("commitState")
        if commit_state not in _COMMIT_STATES:
            _fail(
                OwnerEvidenceCode.COMMIT_INVALID,
                "Owner commit block commitState is not a known value",
                details={"commitState": str(commit_state)},
            )
        if (
            state == OwnerOutcomeStatus.COMMITTED
            and commit_state != OwnerOutcomeStatus.COMMITTED
        ):
            _fail(
                OwnerEvidenceCode.COMMIT_DISAGREES,
                "receipt claims COMMITTED but the commit block does not",
                details={"commitState": str(commit_state)},
            )
        proof = MappingProxyType(
            {
                "originalInvocationId": expected,
                "commitState": commit_state,
            }
        )
    elif state == OwnerOutcomeStatus.COMMITTED:
        _fail(
            OwnerEvidenceCode.COMMIT_INVALID,
            "a COMMITTED receipt requires the Owner commit block",
            details={"originalInvocationId": expected},
        )

    return OwnerEvidence(
        receipt=MappingProxyType(dict(receipt)),
        proof=proof,
    )


class ProviderMutationResponseSource(Protocol):
    """Port that fetches the typed Provider mutation response for one invocation.

    The production implementation is the future Provider client / private typed
    MAS handler. It must return ``None`` when no evidence exists yet.
    """

    def fetch_response(self, original_invocation_id: str) -> object:
        ...


class ProviderOwnerEvidenceSource:
    """``OwnerEvidenceSource`` backed by a typed Provider mutation response port.

    Construct it with any object exposing ``fetch_response`` and pass it to
    ``MutationGateway(owner_evidence=...)``: the existing port is unchanged, so a
    future Provider client can feed it without another abstraction.
    """

    __slots__ = ("_responses",)

    def __init__(self, responses: ProviderMutationResponseSource) -> None:
        fetch_response = getattr(responses, "fetch_response", None)
        if not callable(fetch_response):
            _fail(
                OwnerEvidenceCode.SOURCE_INVALID,
                "Owner evidence source requires a Provider response port",
            )
        self._responses = responses

    def fetch(self, original_invocation_id: str) -> OwnerEvidence | None:
        raw = self._responses.fetch_response(original_invocation_id)
        if raw is None:
            return None
        return project_provider_mutation_response(
            raw, original_invocation_id=original_invocation_id
        )
