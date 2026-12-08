"""SR-007 / issue #214: Owner-evidence negative matrix through the Demo root.

Every case here must FAIL CLOSED: no COMMITTED, no GOAL_PASS, and no advance past
the mutation whose evidence was bad. This is the negative half of the lifecycle
Mock E2E — the positive path is in test_lifecycle_mock_e2e.py.

Evidence layer: Mock E2E. Scripted Owner evidence; no Provider/Owner process and
no 5GC environment. Real 5GC E2E stays NOT_RUN.
"""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ca_agent_next.runtime import (  # noqa: E402
    DemoOwnerEvidenceSource,
    InMemoryInvocationJournal,
    OwnerEvidence,
    OwnerOutcomeStatus,
    ProcedureRunnerCode,
    RunnerStatus,
    assemble_demo_path,
)

from test_demo_composition import (  # noqa: E402
    LIFECYCLE_PROCEDURE,
    OWNER_CONTEXT,
    SCOPE,
    CountingBoundary,
    ScriptedPredicates,
)
from test_lifecycle_mock_e2e import _drive, _evidence  # noqa: E402


def _build(source):
    return assemble_demo_path(
        boundary=CountingBoundary(),
        scope=SCOPE,
        procedure_document=LIFECYCLE_PROCEDURE,
        owner_context=OWNER_CONTEXT,
        correlation_id="corr-pdu-1",
        predicates=ScriptedPredicates(),
        journal=InMemoryInvocationJournal(),
        owner_evidence=source,
    )


class FailsClosedTests(unittest.TestCase):
    """Each case must stop the Run; none may reach GOAL_PASS."""

    def assert_stopped(self, final, trace) -> None:
        self.assertNotEqual(RunnerStatus.GOAL_PASS, final.status)
        self.assertFalse(final.stage is not None and final.stage.passed)
        # Nothing after the failing mutation executed.
        self.assertLessEqual(len(trace), 3)

    def test_proof_disagreeing_with_receipt(self) -> None:
        source = DemoOwnerEvidenceSource()
        evidence = _evidence("demo-orig-1", "SC.CREATE_SM_CONTEXT")
        source.set(
            "demo-orig-1",
            OwnerEvidence(
                receipt=dict(evidence.receipt),
                proof={
                    "originalInvocationId": "demo-orig-1",
                    "commitState": "NOT_COMMITTED",
                },
            ),
        )
        final, trace = _drive(_build(source))
        self.assertEqual(RunnerStatus.FAILED, final.status)
        self.assertEqual(ProcedureRunnerCode.MUTATION_UNKNOWN, final.code)
        self.assert_stopped(final, trace)

    def test_receipt_state_unknown(self) -> None:
        source = DemoOwnerEvidenceSource()
        evidence = _evidence("demo-orig-1", "SC.CREATE_SM_CONTEXT")
        unknown = dict(evidence.receipt)
        unknown["state"] = OwnerOutcomeStatus.UNKNOWN
        unknown["phase"] = "PREPARED"
        source.set("demo-orig-1", OwnerEvidence(receipt=unknown))
        final, trace = _drive(_build(source))
        # A PREPARED (non-TERMINAL) receipt is an Owner-parked frame, not a hard
        # UNKNOWN: the Runner WAITs at that mutation for an external continuation
        # and never advances past it.
        self.assertEqual(RunnerStatus.WAITING, final.status)
        self.assertEqual(ProcedureRunnerCode.MUTATION_PARKED, final.code)
        self.assert_stopped(final, trace)

    def test_receipt_state_not_committed(self) -> None:
        source = DemoOwnerEvidenceSource()
        evidence = _evidence("demo-orig-1", "SC.CREATE_SM_CONTEXT")
        not_committed = dict(evidence.receipt)
        not_committed["state"] = OwnerOutcomeStatus.NOT_COMMITTED
        source.set(
            "demo-orig-1",
            OwnerEvidence(receipt=not_committed, proof=evidence.proof),
        )
        final, trace = _drive(_build(source))
        self.assertEqual(RunnerStatus.REJECTED, final.status)
        self.assertEqual(ProcedureRunnerCode.MUTATION_NOT_COMMITTED, final.code)
        self.assert_stopped(final, trace)

    def test_wrong_session_generation(self) -> None:
        source = DemoOwnerEvidenceSource()
        evidence = _evidence("demo-orig-1", "SC.CREATE_SM_CONTEXT")
        drifted = dict(evidence.receipt)
        drifted["scope"] = {**drifted["scope"], "sessionGeneration": "999"}
        source.set(
            "demo-orig-1", OwnerEvidence(receipt=drifted, proof=evidence.proof)
        )
        final, trace = _drive(_build(source))
        self.assertEqual(RunnerStatus.FAILED, final.status)
        self.assertEqual(ProcedureRunnerCode.MUTATION_UNKNOWN, final.code)
        self.assert_stopped(final, trace)

    def test_wrong_supi(self) -> None:
        source = DemoOwnerEvidenceSource()
        evidence = _evidence("demo-orig-1", "SC.CREATE_SM_CONTEXT")
        drifted = dict(evidence.receipt)
        drifted["scope"] = {**drifted["scope"], "supi": "imsi-999999999999999"}
        source.set(
            "demo-orig-1", OwnerEvidence(receipt=drifted, proof=evidence.proof)
        )
        final, trace = _drive(_build(source))
        self.assert_stopped(final, trace)
        self.assertNotEqual(RunnerStatus.GOAL_PASS, final.status)

    def test_wrong_callable(self) -> None:
        source = DemoOwnerEvidenceSource()
        evidence = _evidence("demo-orig-1", "SC.CREATE_SM_CONTEXT")
        drifted = dict(evidence.receipt)
        drifted["operation"] = {
            **drifted["operation"],
            "callable": "UPN.MODIFY_QOS_DELTA",
        }
        source.set(
            "demo-orig-1", OwnerEvidence(receipt=drifted, proof=evidence.proof)
        )
        final, trace = _drive(_build(source))
        self.assert_stopped(final, trace)
        self.assertNotEqual(RunnerStatus.GOAL_PASS, final.status)

    def test_wrong_owner_instance(self) -> None:
        source = DemoOwnerEvidenceSource()
        evidence = _evidence("demo-orig-1", "SC.CREATE_SM_CONTEXT")
        drifted = dict(evidence.receipt)
        drifted["owner"] = {**drifted["owner"], "instanceId": "mas-OTHER"}
        source.set(
            "demo-orig-1", OwnerEvidence(receipt=drifted, proof=evidence.proof)
        )
        final, trace = _drive(_build(source))
        self.assert_stopped(final, trace)

    def test_missing_commit_proof(self) -> None:
        source = DemoOwnerEvidenceSource()
        evidence = _evidence("demo-orig-1", "SC.CREATE_SM_CONTEXT")
        source.set("demo-orig-1", OwnerEvidence(receipt=evidence.receipt))
        final, trace = _drive(_build(source))
        self.assert_stopped(final, trace)
        self.assertNotEqual(RunnerStatus.GOAL_PASS, final.status)

    def test_evidence_fetch_raises(self) -> None:
        class Boom:
            def fetch(self, invocation_id):
                raise OSError("owner unreachable")

        final, trace = _drive(_build(Boom()))
        self.assertEqual(RunnerStatus.FAILED, final.status)
        self.assertEqual(ProcedureRunnerCode.MUTATION_UNKNOWN, final.code)
        self.assert_stopped(final, trace)

    def test_evidence_source_returns_none(self) -> None:
        class Nothing:
            def fetch(self, invocation_id):
                return None

        final, trace = _drive(_build(Nothing()))
        self.assertEqual(RunnerStatus.FAILED, final.status)
        self.assertEqual(ProcedureRunnerCode.MUTATION_UNKNOWN, final.code)
        self.assert_stopped(final, trace)


class ReEntryTests(unittest.TestCase):
    def test_re_advancing_a_finished_run_is_refused(self) -> None:
        source = DemoOwnerEvidenceSource()
        for callable_id, invocation_id in (
            ("SC.CREATE_SM_CONTEXT", "demo-orig-1"),
            ("UPN.MODIFY_QOS_DELTA", "demo-orig-2"),
            ("SC.RELEASE_SM_CONTEXT_C", "demo-orig-3"),
        ):
            source.set(invocation_id, _evidence(invocation_id, callable_id))
        composition = _build(source)
        final, _ = _drive(composition)
        self.assertEqual(RunnerStatus.GOAL_PASS, final.status)
        retry = composition.runner.advance(final.cursor)
        self.assertEqual(RunnerStatus.REJECTED, retry.status)
        self.assertEqual(ProcedureRunnerCode.DUPLICATE_MUTATION, retry.code)

    def test_no_extra_dispatch_on_re_entry(self) -> None:
        source = DemoOwnerEvidenceSource()
        for callable_id, invocation_id in (
            ("SC.CREATE_SM_CONTEXT", "demo-orig-1"),
            ("UPN.MODIFY_QOS_DELTA", "demo-orig-2"),
            ("SC.RELEASE_SM_CONTEXT_C", "demo-orig-3"),
        ):
            source.set(invocation_id, _evidence(invocation_id, callable_id))
        boundary = CountingBoundary()
        composition = assemble_demo_path(
            boundary=boundary,
            scope=SCOPE,
            procedure_document=LIFECYCLE_PROCEDURE,
            owner_context=OWNER_CONTEXT,
            correlation_id="corr-pdu-1",
            predicates=ScriptedPredicates(),
            journal=InMemoryInvocationJournal(),
            owner_evidence=source,
        )
        final, _ = _drive(composition)
        dispatches = len(boundary.calls)
        composition.runner.advance(final.cursor)
        # Replay must not add a dispatch.
        self.assertEqual(dispatches, len(boundary.calls))


if __name__ == "__main__":
    unittest.main()
