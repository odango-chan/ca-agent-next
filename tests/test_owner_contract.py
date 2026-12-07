"""SR-007 D3: Owner mutation-contract preflight tests. OWNER_CONTRACT_FIXTURE_ONLY.

The unit fixtures are shape-accurate miniatures. ``RealOwnerReleaseTests``
asserts against the real Owner MAS 1.6.0 catalog, vendored byte-for-byte from the
pinned release archive with a provenance record, so it runs with no skip on both
platforms while remaining provably about the published release.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ca_agent_next.runtime import (  # noqa: E402
    OWNER_CONTRACT_CODES,
    OwnerContractCode,
    OwnerContractError,
    assert_mutation_contract,
    inspect_owner_mutation_contracts,
)

RECEIPT = "urn:openamsm:mas:v2:mutation-receipt"
PROOF = "urn:openamsm:mas:v2:commit-proof"


def operation(callable_id: str, *, effect: str = "MUTATION", **extra) -> dict:
    node = {"kind": "operation", "id": callable_id, "effect": effect}
    node.update(extra)
    return node


def mutation(callable_id: str, **overrides) -> dict:
    node = {
        "kind": "operation",
        "id": callable_id,
        "effect": "MUTATION",
        "receiptSchema": {"$ref": RECEIPT},
        "mutation": {
            "commitProof": {
                "schema": PROOF,
                "path": "receipt.commit",
                "bind": "originalInvocationId",
            },
            "failureClassPath": "receipt.failureClass",
            "failureClasses": [
                {"id": "openamsm.mas.owner.rejected", "outcome": "NOT_COMMITTED"}
            ],
        },
    }
    node.update(overrides)
    return node


def catalog(*tools: dict) -> dict:
    return {
        "apiVersion": "connectionagent.io/toolcatalog/2",
        "kind": "ToolCatalog",
        "spec": {"tools": list(tools)},
    }


class ReportingTests(unittest.TestCase):
    def test_reports_every_operation_and_contract(self) -> None:
        report = inspect_owner_mutation_contracts(
            catalog(
                mutation("SC.CREATE_SM_CONTEXT"),
                operation("MAS.RECEIPT_QUERY", effect="READ"),
            )
        )
        self.assertEqual(2, len(report.operations))
        self.assertEqual(("SC.CREATE_SM_CONTEXT",), tuple(
            contract.callable_id for contract in report.mutations
        ))
        self.assertEqual(("MAS.RECEIPT_QUERY",), report.non_mutation)
        contract = report.contract_for("SC.CREATE_SM_CONTEXT")
        self.assertIsNotNone(contract)
        self.assertTrue(contract.available)
        self.assertEqual(RECEIPT, contract.receipt_schema_id)
        self.assertEqual(PROOF, contract.commit_proof_schema_id)
        self.assertEqual("originalInvocationId", contract.commit_proof_bind)
        self.assertTrue(report.all_mutations_contractable)

    def test_rejects_wrong_catalog_api(self) -> None:
        document = catalog(mutation("X"))
        document["apiVersion"] = "connectionagent.io/toolcatalog/1"
        with self.assertRaises(OwnerContractError) as caught:
            inspect_owner_mutation_contracts(document)
        self.assertEqual(OwnerContractCode.CATALOG_INVALID, caught.exception.code)

    def test_rejects_non_mapping_catalog(self) -> None:
        with self.assertRaises(OwnerContractError) as caught:
            inspect_owner_mutation_contracts("not-a-catalog")  # type: ignore[arg-type]
        self.assertEqual(OwnerContractCode.CATALOG_INVALID, caught.exception.code)


class ContractAssertionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.report = inspect_owner_mutation_contracts(
            catalog(
                mutation("SC.CREATE_SM_CONTEXT"),
                operation("MAS.RECEIPT_QUERY", effect="READ"),
                operation("MAS.RECONCILE", effect="READ"),
            ),
            internal_only_ids=("MAS.RECONCILE",),
            retired_ids=("SSM.PARSE_N1_MODIFY",),
        )

    def test_accepts_a_complete_contract(self) -> None:
        contract = assert_mutation_contract(
            self.report, "SC.CREATE_SM_CONTEXT"
        )
        self.assertTrue(contract.available)
        self.assertEqual(
            ("openamsm.mas.owner.rejected",), contract.failure_classes
        )

    def test_missing_receipt_schema_is_refused(self) -> None:
        report = inspect_owner_mutation_contracts(
            catalog(mutation("X", receiptSchema=None))
        )
        with self.assertRaises(OwnerContractError) as caught:
            assert_mutation_contract(report, "X")
        self.assertIn(
            caught.exception.code,
            {OwnerContractCode.CONTRACT_MISSING, OwnerContractCode.CONTRACT_PARTIAL},
        )
        self.assertIn("receiptSchema", caught.exception.details["missing"])

    def test_missing_commit_proof_is_refused(self) -> None:
        node = mutation("X")
        node["mutation"] = {"failureClassPath": "receipt.failureClass"}
        report = inspect_owner_mutation_contracts(catalog(node))
        with self.assertRaises(OwnerContractError) as caught:
            assert_mutation_contract(report, "X")
        self.assertIn(
            caught.exception.code,
            {OwnerContractCode.CONTRACT_MISSING, OwnerContractCode.CONTRACT_PARTIAL},
        )

    def test_missing_proof_bind_is_refused(self) -> None:
        node = mutation("X")
        node["mutation"]["commitProof"].pop("bind")
        report = inspect_owner_mutation_contracts(catalog(node))
        with self.assertRaises(OwnerContractError) as caught:
            assert_mutation_contract(report, "X")
        self.assertIn("mutation.commitProof.bind", caught.exception.details["missing"])

    def test_fully_missing_contract_reports_missing(self) -> None:
        node = mutation("X", receiptSchema=None)
        node["mutation"] = {}
        report = inspect_owner_mutation_contracts(catalog(node))
        with self.assertRaises(OwnerContractError) as caught:
            assert_mutation_contract(report, "X")
        self.assertEqual(
            OwnerContractCode.CONTRACT_MISSING, caught.exception.code
        )

    def test_wrong_receipt_schema_is_refused(self) -> None:
        report = inspect_owner_mutation_contracts(
            catalog(mutation("X", receiptSchema={"$ref": "urn:other:receipt"}))
        )
        with self.assertRaises(OwnerContractError) as caught:
            assert_mutation_contract(report, "X")
        self.assertEqual(
            OwnerContractCode.RECEIPT_SCHEMA_MISMATCH, caught.exception.code
        )

    def test_wrong_proof_schema_is_refused(self) -> None:
        node = mutation("X")
        node["mutation"]["commitProof"]["schema"] = "urn:other:proof"
        report = inspect_owner_mutation_contracts(catalog(node))
        with self.assertRaises(OwnerContractError) as caught:
            assert_mutation_contract(report, "X")
        self.assertEqual(
            OwnerContractCode.PROOF_SCHEMA_MISMATCH, caught.exception.code
        )

    def test_non_mutation_is_refused(self) -> None:
        with self.assertRaises(OwnerContractError) as caught:
            assert_mutation_contract(self.report, "MAS.RECEIPT_QUERY")
        self.assertEqual(OwnerContractCode.NOT_A_MUTATION, caught.exception.code)

    def test_unknown_callable_is_refused(self) -> None:
        with self.assertRaises(OwnerContractError) as caught:
            assert_mutation_contract(self.report, "NO.SUCH.CALLABLE")
        self.assertEqual(
            OwnerContractCode.CALLABLE_NOT_PUBLISHED, caught.exception.code
        )

    def test_internal_only_callable_is_refused(self) -> None:
        with self.assertRaises(OwnerContractError) as caught:
            assert_mutation_contract(self.report, "MAS.RECONCILE")
        self.assertEqual(
            OwnerContractCode.CALLABLE_NOT_PUBLISHED, caught.exception.code
        )

    def test_retired_callable_is_refused(self) -> None:
        with self.assertRaises(OwnerContractError) as caught:
            assert_mutation_contract(self.report, "SSM.PARSE_N1_MODIFY")
        self.assertEqual(
            OwnerContractCode.CALLABLE_NOT_PUBLISHED, caught.exception.code
        )


class RealOwnerReleaseTests(unittest.TestCase):
    """Assertions against the real Owner MAS 1.6.0 published catalog.

    The catalog is vendored byte-for-byte from the pinned release archive with
    its own provenance record, so these assertions run on both platforms with no
    skip while still being provably about the real release.
    """

    FIXTURE = Path(__file__).resolve().parent / "fixtures" / "owner"
    CATALOG = FIXTURE / "owner-mas-1.6.0-tool-catalog.yaml"
    PROVENANCE = FIXTURE / "owner-mas-1.6.0-tool-catalog.provenance.json"

    def setUp(self) -> None:
        import yaml

        provenance = json.loads(self.PROVENANCE.read_text(encoding="utf-8"))
        raw = self.CATALOG.read_bytes()
        canonical = raw.replace(b"\r\n", b"\n")
        self.assertEqual(
            provenance["memberSha256"], hashlib.sha256(canonical).hexdigest()
        )
        self.assertEqual(provenance["memberByteLength"], len(canonical))
        self.catalog_document = yaml.safe_load(raw.decode("utf-8"))

    def test_every_owner_mutation_publishes_a_full_contract(self) -> None:
        report = inspect_owner_mutation_contracts(self.catalog_document)
        self.assertEqual(23, len(report.operations))
        self.assertEqual(21, len(report.mutations))
        self.assertTrue(
            report.all_mutations_contractable,
            [
                (contract.callable_id, contract.missing())
                for contract in report.mutations
                if not contract.available
            ],
        )
        for contract in report.mutations:
            self.assertEqual(RECEIPT, contract.receipt_schema_id)
            self.assertEqual(PROOF, contract.commit_proof_schema_id)
            self.assertEqual("originalInvocationId", contract.commit_proof_bind)

    def test_lifecycle_mutations_are_contractable(self) -> None:
        report = inspect_owner_mutation_contracts(self.catalog_document)
        for callable_id in (
            "SC.CREATE_SM_CONTEXT",
            "UPN.MODIFY_QOS_DELTA",
            "SC.RELEASE_SM_CONTEXT_C",
        ):
            with self.subTest(callable=callable_id):
                contract = assert_mutation_contract(report, callable_id)
                self.assertTrue(contract.available)

    def test_reconcile_is_internal_only_and_not_skill_facing(self) -> None:
        # Owner marks MAS.RECONCILE runtime-internal-only; it must not be
        # dispatchable as a Skill-facing mutation even though it exists.
        report = inspect_owner_mutation_contracts(
            self.catalog_document, internal_only_ids=("MAS.RECONCILE",)
        )
        with self.assertRaises(OwnerContractError) as caught:
            assert_mutation_contract(report, "MAS.RECONCILE")
        self.assertEqual(
            OwnerContractCode.CALLABLE_NOT_PUBLISHED, caught.exception.code
        )

    def test_retired_n1_parse_callables_are_not_reintroduced(self) -> None:
        report = inspect_owner_mutation_contracts(
            self.catalog_document,
            retired_ids=("SSM.PARSE_N1_MODIFY", "SSM.PARSE_N1_RELEASE"),
        )
        for callable_id in ("SSM.PARSE_N1_MODIFY", "SSM.PARSE_N1_RELEASE"):
            with self.subTest(callable=callable_id):
                with self.assertRaises(OwnerContractError) as caught:
                    assert_mutation_contract(report, callable_id)
                self.assertEqual(
                    OwnerContractCode.CALLABLE_NOT_PUBLISHED, caught.exception.code
                )
        self.assertFalse(
            [c for c in report.operations if "PARSE_N1_" in c],
            report.operations,
        )


class ErrorVocabularyTests(unittest.TestCase):
    def test_codes_are_unique_and_prefixed(self) -> None:
        self.assertEqual(len(OWNER_CONTRACT_CODES), len(set(OWNER_CONTRACT_CODES)))
        self.assertTrue(
            all(code.startswith("OWNER_") for code in OWNER_CONTRACT_CODES)
        )


if __name__ == "__main__":
    unittest.main()
