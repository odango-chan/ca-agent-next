"""SR-007 D3: exact-original Reconcile tests. RECONCILE_FIXTURE_ONLY.

Proves the internal-only Reconcile decision path:

* only the journaled original invocation can be reconciled;
* a decision claiming a re-dispatch is refused;
* an unresolved decision never becomes COMMITTED;
* the commit decision delegates to the same receipt/proof rules as the direct
  path, so the two cannot drift.

Mock Owner decisions are NOT Owner proof. SR-011 E2E stays NOT_RUN.
"""

from __future__ import annotations

import unittest

from ca_agent_next.runtime import (
    OwnerOutcomeReconciler,
    OwnerOutcomeStatus,
    ReconcileCode,
    ReconcileError,
    ReconcileFetcher,
    ReconcileRequest,
)
from tests.test_invocation_journal import entry, proof, receipt


class ScriptedFetcher:
    def __init__(self, payload: object = None, *, raises: Exception | None = None) -> None:
        self.requests: list[ReconcileRequest] = []
        self._payload = payload
        self._raises = raises

    def fetch(self, request: ReconcileRequest) -> object:
        self.requests.append(request)
        if self._raises is not None:
            raise self._raises
        return self._payload


def decision(**overrides) -> dict:
    document = {
        "originalInvocationId": "inv-1",
        "resolved": True,
        "reDispatched": False,
        "state": "COMMITTED",
        "receipt": receipt(),
    }
    document.update(overrides)
    return document


class CommittedReconcileTests(unittest.TestCase):
    def test_resolved_committed_decision_yields_committed(self) -> None:
        fetcher = ScriptedFetcher(decision())
        reconciler = OwnerOutcomeReconciler(fetcher=fetcher)
        outcome = reconciler.reconcile(entry(), operator="operator-1", reason="timeout")
        self.assertEqual(ReconcileCode.COMMITTED, outcome.code)
        self.assertEqual(OwnerOutcomeStatus.COMMITTED, outcome.owner_outcome.status)
        self.assertTrue(outcome.committed)
        self.assertFalse(outcome.still_unknown)
        # The request carried the exact original invocation identity.
        self.assertEqual("inv-1", fetcher.requests[0].original_invocation_id)
        self.assertEqual("deploy-1", fetcher.requests[0].deployment_id)
        self.assertEqual("mas-1", fetcher.requests[0].owner_instance_id)

    def test_resolved_not_committed_is_reported(self) -> None:
        fetcher = ScriptedFetcher(
            decision(state="NOT_COMMITTED", receipt=receipt(state="NOT_COMMITTED"))
        )
        outcome = OwnerOutcomeReconciler(fetcher=fetcher).reconcile(
            entry(), operator="op", reason="timeout"
        )
        self.assertEqual(ReconcileCode.NOT_COMMITTED, outcome.code)
        self.assertEqual(
            OwnerOutcomeStatus.NOT_COMMITTED, outcome.owner_outcome.status
        )


class CommitBasisTests(unittest.TestCase):
    """A reconciled commit must be distinguishable from a receipt+proof commit."""

    def test_reconciled_commit_uses_the_reconcile_basis(self) -> None:
        from ca_agent_next.runtime import CommitBasis

        reconciler = OwnerOutcomeReconciler(fetcher=ScriptedFetcher(decision()))
        outcome = reconciler.reconcile(entry(), operator="op", reason="timeout")
        self.assertTrue(outcome.committed)
        self.assertEqual(
            CommitBasis.RECONCILE_DECISION, outcome.owner_outcome.basis
        )
        self.assertNotEqual(
            CommitBasis.RECEIPT_AND_PROOF, outcome.owner_outcome.basis
        )


class RefusedReconcileTests(unittest.TestCase):
    def _reconciler(self, payload: object) -> OwnerOutcomeReconciler:
        return OwnerOutcomeReconciler(fetcher=ScriptedFetcher(payload))

    def test_redispatch_is_refused(self) -> None:
        with self.assertRaises(ReconcileError) as caught:
            self._reconciler(decision(reDispatched=True)).reconcile(
                entry(), operator="op", reason="timeout"
            )
        self.assertEqual(ReconcileCode.DECISION_REDISPATCHED, caught.exception.code)

    def test_missing_redispatch_flag_is_refused(self) -> None:
        payload = decision()
        del payload["reDispatched"]
        with self.assertRaises(ReconcileError) as caught:
            self._reconciler(payload).reconcile(entry(), operator="op", reason="r")
        self.assertEqual(ReconcileCode.DECISION_REDISPATCHED, caught.exception.code)

    def test_foreign_invocation_is_refused(self) -> None:
        with self.assertRaises(ReconcileError) as caught:
            self._reconciler(decision(originalInvocationId="inv-other")).reconcile(
                entry(), operator="op", reason="r"
            )
        self.assertEqual(
            ReconcileCode.DECISION_IDENTITY_MISMATCH, caught.exception.code
        )

    def test_unresolved_decision_never_commits(self) -> None:
        payload = decision(resolved=False, state="UNKNOWN")
        del payload["receipt"]
        outcome = self._reconciler(payload).reconcile(
            entry(), operator="op", reason="r"
        )
        self.assertEqual(ReconcileCode.STILL_UNKNOWN, outcome.code)
        self.assertEqual(OwnerOutcomeStatus.UNKNOWN, outcome.owner_outcome.status)
        self.assertFalse(outcome.committed)
        self.assertTrue(outcome.still_unknown)

    def test_resolved_without_receipt_stays_unknown(self) -> None:
        payload = decision()
        del payload["receipt"]
        outcome = self._reconciler(payload).reconcile(
            entry(), operator="op", reason="r"
        )
        self.assertEqual(ReconcileCode.STILL_UNKNOWN, outcome.code)
        self.assertFalse(outcome.committed)

    def test_unknown_state_with_receipt_stays_unknown(self) -> None:
        outcome = self._reconciler(
            decision(state="UNKNOWN", receipt=receipt(state="UNKNOWN"))
        ).reconcile(entry(), operator="op", reason="r")
        self.assertEqual(ReconcileCode.STILL_UNKNOWN, outcome.code)
        self.assertFalse(outcome.committed)

    def test_non_boolean_resolved_is_refused(self) -> None:
        with self.assertRaises(ReconcileError) as caught:
            self._reconciler(decision(resolved="yes")).reconcile(
                entry(), operator="op", reason="r"
            )
        self.assertEqual(ReconcileCode.DECISION_INVALID, caught.exception.code)

    def test_unknown_state_value_is_refused(self) -> None:
        with self.assertRaises(ReconcileError) as caught:
            self._reconciler(decision(state="MAYBE")).reconcile(
                entry(), operator="op", reason="r"
            )
        self.assertEqual(ReconcileCode.DECISION_STATE_INVALID, caught.exception.code)

    def test_unresolved_decision_must_not_carry_a_receipt(self) -> None:
        with self.assertRaises(ReconcileError) as caught:
            self._reconciler(decision(resolved=False)).reconcile(
                entry(), operator="op", reason="r"
            )
        self.assertEqual(ReconcileCode.DECISION_INVALID, caught.exception.code)

    def test_receipt_must_match_the_original_invocation(self) -> None:
        forged = receipt()
        forged["owner"] = {**forged["owner"], "instanceId": "mas-2"}
        with self.assertRaises(ReconcileError) as caught:
            self._reconciler(decision(receipt=forged)).reconcile(
                entry(), operator="op", reason="r"
            )
        self.assertEqual(ReconcileCode.DECISION_INVALID, caught.exception.code)

    def test_read_invocation_is_not_reconcilable(self) -> None:
        with self.assertRaises(ReconcileError) as caught:
            self._reconciler(decision()).reconcile(
                entry(effect="READ"), operator="op", reason="r"
            )
        self.assertEqual(ReconcileCode.NOT_RECONCILABLE, caught.exception.code)

    def test_fetch_failure_stays_closed(self) -> None:
        reconciler = OwnerOutcomeReconciler(
            fetcher=ScriptedFetcher(raises=OSError("transport down"))
        )
        with self.assertRaises(ReconcileError) as caught:
            reconciler.reconcile(entry(), operator="op", reason="r")
        self.assertEqual(ReconcileCode.FETCH_FAILED, caught.exception.code)

    def test_non_mapping_decision_is_refused(self) -> None:
        with self.assertRaises(ReconcileError) as caught:
            self._reconciler("committed").reconcile(
                entry(), operator="op", reason="r"
            )
        self.assertEqual(ReconcileCode.DECISION_INVALID, caught.exception.code)


class ConstructionTests(unittest.TestCase):
    def test_requires_a_fetch_port(self) -> None:
        class NoFetch:
            pass

        with self.assertRaises(ReconcileError) as caught:
            OwnerOutcomeReconciler(fetcher=NoFetch())  # type: ignore[arg-type]
        self.assertEqual(ReconcileCode.DECISION_INVALID, caught.exception.code)

    def test_requires_operator_and_reason(self) -> None:
        reconciler = OwnerOutcomeReconciler(fetcher=ScriptedFetcher(decision()))
        for kwargs in ({"operator": "", "reason": "r"}, {"operator": "op", "reason": ""}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ReconcileError):
                    reconciler.reconcile(entry(), **kwargs)


if __name__ == "__main__":
    unittest.main()
