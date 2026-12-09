"""SR-007 D3 first increment: JOURNAL_FIXTURE_ONLY.

Proves the original-Invocation journal and the Owner Outcome decision against
the published Owner MAS 1.6.0 receipt/proof contract:

* the journal records the whole business identity before dispatch and refuses a
  second entry for the same original invocation;
* a receipt/proof is accepted only for the exact original invocation and every
  identity field is matched;
* UNKNOWN never becomes COMMITTED;
* HTTP/IPC/delivery success is not an input at all.

Mock Owner evidence is NOT Owner or E2E proof. SR-011 real E2E stays NOT_RUN.
"""

from __future__ import annotations

import copy
import unittest

from ca_agent_next.runtime import (
    CommitBasis,
    InMemoryInvocationJournal,
    InvocationJournalCode,
    InvocationJournalEntry,
    InvocationJournalError,
    OwnerEvidence,
    OwnerIdentity,
    OwnerOutcomeCoordinator,
    OwnerOutcomeStatus,
    OwnerScope,
    TransactionIdentity,
    journal_entry_digest,
)


def entry(**overrides) -> InvocationJournalEntry:
    base = dict(
        original_invocation_id="inv-1",
        run_id="run-1",
        node_id="mutate",
        stage="operation",
        capability_id="urn:cap:run",
        callable_id="UPN.MODIFY_QOS",
        effect="MUTATION",
        binding_dependency_id="mas",
        binding_stable_package_id="urn:owner:openamsm",
        assurance_digest="sha256:assurance",
        catalog_generation=3,
        scope=OwnerScope(
            supi="imsi-001010000000001",
            psi=1,
            session_ref="smf-session-1",
            session_generation="2",
        ),
        transaction=TransactionIdentity(
            correlation_id="corr-1", frame_epoch="7", n4_seid="seid-1"
        ),
        owner=OwnerIdentity(
            owner_id="openamsm.smf.mas",
            instance_id="mas-1",
            build_identity="openamsm-1.6.0+build7",
            deployment_id="deploy-1",
        ),
        argument_digest="sha256:args",
        dispatch_phase="prepared",
    )
    base.update(overrides)
    return InvocationJournalEntry(**base)


def receipt(state: str = "COMMITTED", phase: str = "TERMINAL", **overrides):
    document = {
        "schemaVersion": "openamsm.mas-mutation-receipt/v1",
        "receiptId": "receipt-1",
        "phase": phase,
        "state": state,
        "owner": {
            "id": "openamsm.smf.mas",
            "instanceId": "mas-1",
            "buildIdentity": "openamsm-1.6.0+build7",
            "deploymentId": "deploy-1",
        },
        "originalInvocationId": "inv-1",
        "operation": {
            "callable": "UPN.MODIFY_QOS",
            "mas": "smf",
            "op": "modify_qos",
            "stepId": "step-1",
            "effect": "MUTATION",
        },
        "scope": {
            "supi": "imsi-001010000000001",
            "psi": 1,
            "sessionRef": "smf-session-1",
            "sessionGeneration": "2",
        },
        "transaction": {"correlationId": "corr-1", "frameEpoch": "7", "n4Seid": "seid-1"},
        "resultDigest": "sha256:result",
    }
    document.update(overrides)
    return document


def proof(**overrides):
    document = {
        "schemaVersion": "openamsm.mas-commit-proof/v1",
        "originalInvocationId": "inv-1",
        "commitState": "COMMITTED",
    }
    document.update(overrides)
    return document


class JournalStoreTests(unittest.TestCase):
    def test_records_and_returns_the_original_entry(self) -> None:
        journal = InMemoryInvocationJournal()
        original = entry()
        journal.record(original)
        self.assertIs(original, journal.lookup("inv-1"))
        self.assertIs(original, journal.require("inv-1"))
        # Explicitly non-durable: the port must not be mistaken for storage.
        self.assertIs(False, journal.durable)

    def test_same_invocation_id_cannot_be_journaled_twice(self) -> None:
        journal = InMemoryInvocationJournal()
        journal.record(entry())
        with self.assertRaises(InvocationJournalError) as caught:
            journal.record(entry(argument_digest="sha256:other"))
        self.assertEqual(InvocationJournalCode.ENTRY_EXISTS, caught.exception.code)

    def test_unknown_invocation_is_not_found(self) -> None:
        journal = InMemoryInvocationJournal()
        self.assertIsNone(journal.lookup("inv-unknown"))
        with self.assertRaises(InvocationJournalError) as caught:
            journal.require("inv-unknown")
        self.assertEqual(InvocationJournalCode.ENTRY_NOT_FOUND, caught.exception.code)

    def test_entry_digest_is_stable_and_content_bound(self) -> None:
        first = journal_entry_digest(entry())
        self.assertEqual(first, journal_entry_digest(entry()))
        self.assertNotEqual(first, journal_entry_digest(entry(argument_digest="sha256:x")))
        self.assertNotEqual(
            first, journal_entry_digest(entry(catalog_generation=4))
        )

    def test_digest_rejects_non_entry(self) -> None:
        with self.assertRaises(InvocationJournalError) as caught:
            journal_entry_digest("not-an-entry")  # type: ignore[arg-type]
        self.assertEqual(InvocationJournalCode.ENTRY_INVALID, caught.exception.code)


class CommittedOutcomeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.coordinator = OwnerOutcomeCoordinator()
        self.entry = entry()

    def test_committed_requires_receipt_and_matching_proof(self) -> None:
        outcome = self.coordinator.evaluate(
            self.entry, OwnerEvidence(receipt=receipt(), proof=proof())
        )
        self.assertEqual(OwnerOutcomeStatus.COMMITTED, outcome.status)
        self.assertEqual(CommitBasis.RECEIPT_AND_PROOF, outcome.basis)
        self.assertEqual("inv-1", outcome.original_invocation_id)
        self.assertEqual("receipt-1", outcome.receipt_id)

    def test_committed_without_proof_fails_closed(self) -> None:
        with self.assertRaises(InvocationJournalError) as caught:
            self.coordinator.evaluate(self.entry, OwnerEvidence(receipt=receipt()))
        self.assertEqual(InvocationJournalCode.PROOF_INVALID, caught.exception.code)

    def test_committed_receipt_must_be_terminal(self) -> None:
        with self.assertRaises(InvocationJournalError) as caught:
            self.coordinator.evaluate(
                self.entry,
                OwnerEvidence(receipt=receipt(phase="PREPARED"), proof=proof()),
            )
        self.assertEqual(
            InvocationJournalCode.RECEIPT_NOT_TERMINAL, caught.exception.code
        )

    def test_proof_for_another_invocation_fails_closed(self) -> None:
        with self.assertRaises(InvocationJournalError) as caught:
            self.coordinator.evaluate(
                self.entry,
                OwnerEvidence(
                    receipt=receipt(), proof=proof(originalInvocationId="inv-other")
                ),
            )
        self.assertEqual(
            InvocationJournalCode.PROOF_IDENTITY_MISMATCH, caught.exception.code
        )

    def test_proof_disagreeing_with_receipt_fails_closed(self) -> None:
        with self.assertRaises(InvocationJournalError) as caught:
            self.coordinator.evaluate(
                self.entry,
                OwnerEvidence(
                    receipt=receipt(), proof=proof(commitState="NOT_COMMITTED")
                ),
            )
        self.assertEqual(
            InvocationJournalCode.PROOF_DISAGREES, caught.exception.code
        )

    def test_proof_with_unknown_commit_state_fails_closed(self) -> None:
        with self.assertRaises(InvocationJournalError) as caught:
            self.coordinator.evaluate(
                self.entry,
                OwnerEvidence(receipt=receipt(), proof=proof(commitState="MAYBE")),
            )
        self.assertEqual(InvocationJournalCode.PROOF_INVALID, caught.exception.code)


class UnknownOutcomeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.coordinator = OwnerOutcomeCoordinator()
        self.entry = entry()

    def test_prepared_receipt_is_parked_not_a_terminal_unknown(self) -> None:
        # A non-TERMINAL Owner receipt (PREPARED) records an accepted invocation
        # the Owner has not finished: the Run must WAIT for its external
        # continuation. That is PARKED, distinct from a terminal UNKNOWN.
        outcome = self.coordinator.evaluate(
            self.entry, OwnerEvidence(receipt=receipt(state="UNKNOWN", phase="PREPARED"))
        )
        self.assertEqual(OwnerOutcomeStatus.PARKED, outcome.status)
        self.assertEqual(InvocationJournalCode.PARKED, outcome.code)
        self.assertNotEqual(OwnerOutcomeStatus.COMMITTED, outcome.status)
        self.assertIn("parked", outcome.detail or "")

    def test_unknown_with_a_committed_proof_is_still_unknown(self) -> None:
        # A proof cannot upgrade an UNKNOWN receipt: the receipt is the record of
        # this invocation's outcome.
        outcome = self.coordinator.evaluate(
            self.entry,
            OwnerEvidence(receipt=receipt(state="UNKNOWN"), proof=proof()),
        )
        self.assertEqual(OwnerOutcomeStatus.UNKNOWN, outcome.status)

    def test_not_committed_is_reported_separately(self) -> None:
        outcome = self.coordinator.evaluate(
            self.entry,
            OwnerEvidence(
                receipt=receipt(state="NOT_COMMITTED", failureClass="UPF_REJECTED")
            ),
        )
        self.assertEqual(OwnerOutcomeStatus.NOT_COMMITTED, outcome.status)
        self.assertEqual("UPF_REJECTED", outcome.detail)


class ReceiptIdentityMismatchTests(unittest.TestCase):
    """One-field mismatches must all be rejected (SR-007 §5.2 matrix)."""

    def setUp(self) -> None:
        self.coordinator = OwnerOutcomeCoordinator()
        self.entry = entry()

    def _assert_mismatch(self, document: dict) -> None:
        with self.assertRaises(InvocationJournalError) as caught:
            self.coordinator.evaluate(
                self.entry, OwnerEvidence(receipt=document, proof=proof())
            )
        self.assertIn(
            caught.exception.code,
            {
                InvocationJournalCode.RECEIPT_IDENTITY_MISMATCH,
                InvocationJournalCode.RECEIPT_INVALID,
            },
        )

    def test_original_invocation_mismatch(self) -> None:
        self._assert_mismatch(receipt(originalInvocationId="inv-other"))

    def test_owner_instance_mismatch(self) -> None:
        document = receipt()
        document["owner"] = {**document["owner"], "instanceId": "mas-2"}
        self._assert_mismatch(document)

    def test_owner_build_identity_mismatch(self) -> None:
        document = receipt()
        document["owner"] = {**document["owner"], "buildIdentity": "other-build"}
        self._assert_mismatch(document)

    def test_owner_deployment_mismatch(self) -> None:
        document = receipt()
        document["owner"] = {**document["owner"], "deploymentId": "deploy-2"}
        self._assert_mismatch(document)

    def test_scope_supi_mismatch(self) -> None:
        document = receipt()
        document["scope"] = {**document["scope"], "supi": "imsi-999"}
        self._assert_mismatch(document)

    def test_scope_psi_mismatch(self) -> None:
        document = receipt()
        document["scope"] = {**document["scope"], "psi": 2}
        self._assert_mismatch(document)

    def test_scope_session_generation_mismatch(self) -> None:
        document = receipt()
        document["scope"] = {**document["scope"], "sessionGeneration": "3"}
        self._assert_mismatch(document)

    def test_transaction_correlation_mismatch(self) -> None:
        document = receipt()
        document["transaction"] = {**document["transaction"], "correlationId": "corr-2"}
        self._assert_mismatch(document)

    def test_operation_callable_mismatch(self) -> None:
        document = receipt()
        document["operation"] = {**document["operation"], "callable": "UPN.OTHER"}
        self._assert_mismatch(document)

    def test_operation_effect_mismatch(self) -> None:
        document = receipt()
        document["operation"] = {**document["operation"], "effect": "READ"}
        self._assert_mismatch(document)

    def test_missing_owner_block_is_rejected(self) -> None:
        document = receipt()
        del document["owner"]
        self._assert_mismatch(document)

    def test_missing_scope_block_is_rejected(self) -> None:
        document = receipt()
        del document["scope"]
        self._assert_mismatch(document)

    def test_missing_operation_block_is_rejected(self) -> None:
        document = receipt()
        del document["operation"]
        self._assert_mismatch(document)


class EvidenceInputTests(unittest.TestCase):
    def setUp(self) -> None:
        self.coordinator = OwnerOutcomeCoordinator()
        self.entry = entry()

    def test_non_mapping_evidence_is_rejected(self) -> None:
        with self.assertRaises(InvocationJournalError) as caught:
            self.coordinator.evaluate(self.entry, "http-200")  # type: ignore[arg-type]
        self.assertEqual(InvocationJournalCode.RECEIPT_INVALID, caught.exception.code)

    def test_unknown_receipt_state_is_rejected(self) -> None:
        with self.assertRaises(InvocationJournalError) as caught:
            self.coordinator.evaluate(
                self.entry, OwnerEvidence(receipt=receipt(state="MAYBE"))
            )
        self.assertEqual(InvocationJournalCode.RECEIPT_INVALID, caught.exception.code)

    def test_outcome_requires_a_journal_entry(self) -> None:
        with self.assertRaises(InvocationJournalError) as caught:
            self.coordinator.evaluate("not-an-entry", OwnerEvidence(receipt=receipt()))  # type: ignore[arg-type]
        self.assertEqual(InvocationJournalCode.ENTRY_INVALID, caught.exception.code)


class MutationOnlyTests(unittest.TestCase):
    """This journal models mutations only; a READ must not reach COMMITTED."""

    def setUp(self) -> None:
        self.coordinator = OwnerOutcomeCoordinator()

    def test_read_entry_is_rejected(self) -> None:
        read_entry = entry(effect="READ")
        read_receipt = receipt()
        read_receipt["operation"] = {**read_receipt["operation"], "effect": "READ"}
        with self.assertRaises(InvocationJournalError) as caught:
            self.coordinator.evaluate(
                read_entry, OwnerEvidence(receipt=read_receipt, proof=proof())
            )
        self.assertEqual(InvocationJournalCode.ENTRY_INVALID, caught.exception.code)


class ResultDigestTests(unittest.TestCase):
    """resultDigest is carried verbatim, never parsed or self-proving."""

    def setUp(self) -> None:
        self.coordinator = OwnerOutcomeCoordinator()

    def test_result_digest_is_surfaced_on_commit(self) -> None:
        outcome = self.coordinator.evaluate(
            entry(), OwnerEvidence(receipt=receipt(), proof=proof())
        )
        self.assertEqual("sha256:result", outcome.result_digest)

    def test_result_digest_survives_unknown(self) -> None:
        unknown = receipt(state="UNKNOWN")
        unknown["resultDigest"] = "sha256:unknown-result"
        outcome = self.coordinator.evaluate(
            entry(), OwnerEvidence(receipt=unknown)
        )
        self.assertEqual(OwnerOutcomeStatus.UNKNOWN, outcome.status)
        self.assertEqual("sha256:unknown-result", outcome.result_digest)

    def test_absent_result_digest_is_none(self) -> None:
        document = receipt()
        del document["resultDigest"]
        outcome = self.coordinator.evaluate(
            entry(), OwnerEvidence(receipt=document, proof=proof())
        )
        self.assertIsNone(outcome.result_digest)


class TransactionFieldTests(unittest.TestCase):
    """Every transaction field the journal recorded must match the receipt."""

    def setUp(self) -> None:
        self.coordinator = OwnerOutcomeCoordinator()

    def _reject(self, document: dict) -> None:
        with self.assertRaises(InvocationJournalError) as caught:
            self.coordinator.evaluate(
                entry(), OwnerEvidence(receipt=document, proof=proof())
            )
        self.assertEqual(
            InvocationJournalCode.RECEIPT_IDENTITY_MISMATCH, caught.exception.code
        )

    def test_frame_epoch_mismatch(self) -> None:
        document = receipt()
        document["transaction"] = {**document["transaction"], "frameEpoch": "999"}
        self._reject(document)

    def test_n4_seid_mismatch(self) -> None:
        document = receipt()
        document["transaction"] = {**document["transaction"], "n4Seid": "other-seid"}
        self._reject(document)

    def test_release_generation_mismatch(self) -> None:
        journal = entry(
            transaction=TransactionIdentity(
                correlation_id="corr-1", release_generation="5", release_txn="txn-5"
            )
        )
        document = receipt()
        document["transaction"] = {
            **document["transaction"],
            "releaseGeneration": "6",
            "releaseTxn": "txn-5",
        }
        with self.assertRaises(InvocationJournalError) as caught:
            self.coordinator.evaluate(
                journal, OwnerEvidence(receipt=document, proof=proof())
            )
        self.assertEqual(
            InvocationJournalCode.RECEIPT_IDENTITY_MISMATCH, caught.exception.code
        )

    def test_unrecorded_transaction_field_is_not_constrained(self) -> None:
        # frameEpoch is None in this journal entry, so the receipt may send one.
        journal = entry(transaction=TransactionIdentity(correlation_id="corr-1"))
        document = receipt()
        document["transaction"] = {
            "correlationId": "corr-1",
            "frameEpoch": "42",
            "n4Seid": "seid-x",
        }
        outcome = self.coordinator.evaluate(
            journal, OwnerEvidence(receipt=document, proof=proof())
        )
        self.assertEqual(OwnerOutcomeStatus.COMMITTED, outcome.status)


class ErrorVocabularyTests(unittest.TestCase):
    def test_codes_are_unique(self) -> None:
        from ca_agent_next.runtime import INVOCATION_JOURNAL_CODES

        self.assertEqual(
            len(INVOCATION_JOURNAL_CODES), len(set(INVOCATION_JOURNAL_CODES))
        )
        self.assertTrue(
            all(
                code.startswith(("JOURNAL_", "OWNER_"))
                for code in INVOCATION_JOURNAL_CODES
            )
        )


if __name__ == "__main__":
    unittest.main()
