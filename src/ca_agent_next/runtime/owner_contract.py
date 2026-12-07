"""SR-007 D3: fail-closed preflight of an Owner mutation contract.

Before the Runtime may ever believe an Owner commit, the *installed Owner
package* must actually publish the mutation contract for the exact callable being
dispatched. This module proves that from the Owner MAS 1.6.0 publication shape
(``tool-catalog.yaml`` + ``receipt.schema.json`` + ``proof.schema.json``), and
refuses to accept a mutation whose contract is missing, partial or unqualified.

Why this exists (recorded in issue #197): the published Provider
``ca-client-tools v3.0.0`` pins an Owner contract snapshot that predates Owner
``owner-mas-1.6.0`` and therefore declares the Owner mutation contract
``NOT_PUBLISHED``. That stale pin is a *Provider* publishing defect, not an Owner
one — Owner 1.6.0 publishes ``receiptSchema`` + ``mutation.commitProof`` for all
21 of its MUTATION operations. This module makes the distinction executable: it
reads the *Owner* publication and reports exactly what it proves, so a caller can
never mistake "Provider did not publish a mutation binding" for "Owner has no
contract".

It performs no dispatch, no network I/O and no Compiler call.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

__all__ = [
    "OWNER_CONTRACT_CODES",
    "OwnerContractCode",
    "OwnerContractError",
    "OwnerMutationContract",
    "OwnerMutationContractReport",
    "assert_mutation_contract",
    "inspect_owner_mutation_contracts",
]

RECEIPT_SCHEMA_ID = "urn:openamsm:mas:v2:mutation-receipt"
PROOF_SCHEMA_ID = "urn:openamsm:mas:v2:commit-proof"
CATALOG_API_VERSION = "connectionagent.io/toolcatalog/2"


class OwnerContractCode:
    """Stable private diagnostics of the Owner mutation-contract preflight."""

    CATALOG_INVALID = "OWNER_CATALOG_INVALID"
    CONTRACT_MISSING = "OWNER_MUTATION_CONTRACT_MISSING"
    CONTRACT_PARTIAL = "OWNER_MUTATION_CONTRACT_PARTIAL"
    RECEIPT_SCHEMA_MISMATCH = "OWNER_RECEIPT_SCHEMA_MISMATCH"
    PROOF_SCHEMA_MISMATCH = "OWNER_PROOF_SCHEMA_MISMATCH"
    NOT_A_MUTATION = "OWNER_CALLABLE_IS_NOT_A_MUTATION"
    CALLABLE_NOT_PUBLISHED = "OWNER_CALLABLE_NOT_PUBLISHED"


OWNER_CONTRACT_CODES = frozenset(
    value
    for name, value in vars(OwnerContractCode).items()
    if name.isupper() and isinstance(value, str)
)


class OwnerContractError(ValueError):
    """Fail-closed Owner contract preflight error."""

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
    raise OwnerContractError(code, message, details=details)


@dataclass(frozen=True, slots=True)
class OwnerMutationContract:
    """The proof obligations one Owner MUTATION operation publishes.

    ``available`` is True only when the Owner package both declares a mutation
    receipt Schema and binds a commit proof; anything less is a partial contract
    and must not be treated as committable.
    """

    callable_id: str
    receipt_schema_id: str | None
    commit_proof_schema_id: str | None
    commit_proof_bind: str | None
    failure_classes: tuple[str, ...]
    available: bool

    def missing(self) -> tuple[str, ...]:
        gaps: list[str] = []
        if not self.receipt_schema_id:
            gaps.append("receiptSchema")
        if not self.commit_proof_schema_id:
            gaps.append("mutation.commitProof.schema")
        if not self.commit_proof_bind:
            gaps.append("mutation.commitProof.bind")
        return tuple(gaps)


@dataclass(frozen=True, slots=True)
class OwnerMutationContractReport:
    """Every mutation operation the Owner package publishes, plus the gaps."""

    api_version: str
    operations: tuple[str, ...]
    mutations: tuple[OwnerMutationContract, ...]
    non_mutation: tuple[str, ...]
    internal_only: tuple[str, ...]
    retired_from_public: tuple[str, ...]

    def contract_for(self, callable_id: str) -> OwnerMutationContract | None:
        for contract in self.mutations:
            if contract.callable_id == callable_id:
                return contract
        return None

    @property
    def all_mutations_contractable(self) -> bool:
        return bool(self.mutations) and all(
            contract.available for contract in self.mutations
        )


def _iter_operations(node: Any) -> Iterable[Mapping[str, Any]]:
    """Yield every operation object in the catalog, whatever the nesting."""
    if isinstance(node, Mapping):
        if node.get("kind") == "operation" and "id" in node:
            yield node
        for value in node.values():
            yield from _iter_operations(value)
    elif isinstance(node, (list, tuple)):
        for value in node:
            yield from _iter_operations(value)


def inspect_owner_mutation_contracts(
    catalog: Mapping[str, Any],
    *,
    internal_only_ids: Iterable[str] = (),
    retired_ids: Iterable[str] = (),
) -> OwnerMutationContractReport:
    """Read an Owner ``tool-catalog`` document and report mutation contracts.

    This does **not** trust the Provider's compatibility snapshot. It reads the
    Owner publication directly, which is the authority for whether a mutation
    contract exists.
    """
    if not isinstance(catalog, Mapping):
        _fail(
            OwnerContractCode.CATALOG_INVALID,
            "Owner tool catalog must be a mapping",
        )
    api_version = catalog.get("apiVersion")
    if api_version != CATALOG_API_VERSION:
        _fail(
            OwnerContractCode.CATALOG_INVALID,
            "unsupported Owner tool catalog apiVersion",
            details={"apiVersion": str(api_version)},
        )
    operations: list[str] = []
    mutations: list[OwnerMutationContract] = []
    non_mutation: list[str] = []
    for operation in _iter_operations(catalog):
        callable_id = operation.get("id")
        if type(callable_id) is not str or not callable_id:
            _fail(
                OwnerContractCode.CATALOG_INVALID,
                "Owner operation has no usable callable id",
            )
        operations.append(callable_id)
        if operation.get("effect") != "MUTATION":
            non_mutation.append(callable_id)
            continue
        receipt = operation.get("receiptSchema")
        receipt_schema_id = (
            receipt.get("$ref") if isinstance(receipt, Mapping) else None
        )
        mutation_block = operation.get("mutation")
        mutation_block = (
            mutation_block if isinstance(mutation_block, Mapping) else {}
        )
        commit_proof = mutation_block.get("commitProof")
        commit_proof = commit_proof if isinstance(commit_proof, Mapping) else {}
        proof_schema_id = commit_proof.get("schema")
        bind = commit_proof.get("bind")
        failures = mutation_block.get("failureClasses") or []
        failure_ids = tuple(
            str(entry.get("id"))
            for entry in failures
            if isinstance(entry, Mapping) and entry.get("id")
        )
        available = bool(receipt_schema_id and proof_schema_id and bind)
        mutations.append(
            OwnerMutationContract(
                callable_id=callable_id,
                receipt_schema_id=receipt_schema_id
                if type(receipt_schema_id) is str
                else None,
                commit_proof_schema_id=proof_schema_id
                if type(proof_schema_id) is str
                else None,
                commit_proof_bind=bind if type(bind) is str else None,
                failure_classes=failure_ids,
                available=available,
            )
        )
    return OwnerMutationContractReport(
        api_version=api_version,
        operations=tuple(operations),
        mutations=tuple(mutations),
        non_mutation=tuple(non_mutation),
        internal_only=tuple(sorted(internal_only_ids)),
        retired_from_public=tuple(sorted(retired_ids)),
    )


def assert_mutation_contract(
    report: OwnerMutationContractReport,
    callable_id: str,
) -> OwnerMutationContract:
    """Return the committable contract for one callable or fail closed.

    Refuses when the callable is unknown, is not a MUTATION, is runtime-internal
    or retired (neither may be dispatched as a Skill-facing mutation), or its
    contract is missing/partial/schema-mismatched.
    """
    if not isinstance(report, OwnerMutationContractReport):
        _fail(
            OwnerContractCode.CATALOG_INVALID,
            "mutation contract preflight requires a report",
        )
    if type(callable_id) is not str or not callable_id:
        _fail(
            OwnerContractCode.CATALOG_INVALID,
            "callable id must be a non-empty string",
        )
    if callable_id in report.internal_only:
        _fail(
            OwnerContractCode.CALLABLE_NOT_PUBLISHED,
            "the callable is runtime-internal-only and is not Skill-facing",
            details={"callableId": callable_id},
        )
    if callable_id in report.retired_from_public:
        _fail(
            OwnerContractCode.CALLABLE_NOT_PUBLISHED,
            "the callable was retired from the public surface",
            details={"callableId": callable_id},
        )
    if callable_id in report.non_mutation:
        _fail(
            OwnerContractCode.NOT_A_MUTATION,
            "the callable is not a MUTATION and has no commit contract",
            details={"callableId": callable_id},
        )
    contract = report.contract_for(callable_id)
    if contract is None:
        _fail(
            OwnerContractCode.CALLABLE_NOT_PUBLISHED,
            "the Owner package publishes no such callable",
            details={"callableId": callable_id},
        )
    if not contract.available:
        missing = contract.missing()
        _fail(
            OwnerContractCode.CONTRACT_MISSING
            if len(missing) == 3
            else OwnerContractCode.CONTRACT_PARTIAL,
            "the Owner mutation contract is incomplete",
            details={"callableId": callable_id, "missing": list(missing)},
        )
    if contract.receipt_schema_id != RECEIPT_SCHEMA_ID:
        _fail(
            OwnerContractCode.RECEIPT_SCHEMA_MISMATCH,
            "the Owner receipt Schema is not the pinned mutation receipt",
            details={
                "callableId": callable_id,
                "expected": RECEIPT_SCHEMA_ID,
                "actual": str(contract.receipt_schema_id),
            },
        )
    if contract.commit_proof_schema_id != PROOF_SCHEMA_ID:
        _fail(
            OwnerContractCode.PROOF_SCHEMA_MISMATCH,
            "the Owner commit proof Schema is not the pinned commit proof",
            details={
                "callableId": callable_id,
                "expected": PROOF_SCHEMA_ID,
                "actual": str(contract.commit_proof_schema_id),
            },
        )
    return contract
