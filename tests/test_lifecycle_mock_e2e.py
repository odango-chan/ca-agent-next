"""SR-007 / issue #214: full-lifecycle MOCK E2E through the Demo composition root.

This test drives the **entire compiled lifecycle Procedure** end to end:

    precondition -> operation(MUTATION) -> observation(READ) -> ... -> GOAL_PASS

for a Create -> Modify(QoS) -> Release shaped Procedure, where every mutation's
COMMITTED decision comes only from matching Owner Receipt + Commit Proof for that
original invocation.

Evidence layer (issue #213 section 7.1): **Mock E2E**. The Owner evidence source is
scripted; no Provider/Owner process runs and no 5GC environment is started.
Provider/Owner integration stays BLOCKED (the published Provider v3.0.0 Interface
Package exports 0 MUTATION callables) and Real 5GC E2E stays NOT_RUN.
"""

from __future__ import annotations

import os
import sys
import unittest

# The SR-028 gate discovers tests/ as a flat directory, so cross-module imports
# must go through the tests directory itself.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ca_agent_next.runtime import (  # noqa: E402
    DemoOwnerEvidenceSource,
    InMemoryInvocationJournal,
    OwnerEvidence,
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

LIFECYCLE_CALLABLES = (
    ("SC.CREATE_SM_CONTEXT", "demo-orig-1"),
    ("UPN.MODIFY_QOS_DELTA", "demo-orig-2"),
    ("SC.RELEASE_SM_CONTEXT_C", "demo-orig-3"),
)


def _evidence(original_invocation_id: str, callable_id: str) -> OwnerEvidence:
    return OwnerEvidence(
        receipt={
            "receiptId": "receipt-" + original_invocation_id,
            "phase": "TERMINAL",
            "state": "COMMITTED",
            "owner": {
                "id": "openamsm.smf.mas",
                "instanceId": "mas-1",
                "buildIdentity": "openamsm-1.6.0+build7",
                "deploymentId": "deploy-1",
            },
            "originalInvocationId": original_invocation_id,
            "operation": {
                "callable": callable_id,
                "mas": "smf",
                "op": "op",
                "stepId": "s1",
                "effect": "MUTATION",
            },
            "scope": {
                "supi": "imsi-001010000000001",
                "psi": 1,
                "sessionRef": "smf-session-1",
                "sessionGeneration": "1",
            },
            "transaction": {"correlationId": "corr-pdu-1"},
            "resultDigest": "sha256:result",
        },
        proof={
            "originalInvocationId": original_invocation_id,
            "commitState": "COMMITTED",
        },
    )


def _assembled(*, evidence: bool = True):
    source = DemoOwnerEvidenceSource()
    if evidence:
        for callable_id, invocation_id in LIFECYCLE_CALLABLES:
            source.set(invocation_id, _evidence(invocation_id, callable_id))
    journal = InMemoryInvocationJournal()
    boundary = CountingBoundary()
    predicates = ScriptedPredicates()
    composition = assemble_demo_path(
        boundary=boundary,
        scope=SCOPE,
        procedure_document=LIFECYCLE_PROCEDURE,
        owner_context=OWNER_CONTEXT,
        correlation_id="corr-pdu-1",
        predicates=predicates,
        journal=journal,
        owner_evidence=source,
    )
    return composition, boundary, predicates, journal


def _drive(composition, *, max_steps: int = 20):
    runner = composition.runner
    cursor = runner.initial_cursor()
    bound = runner.bind_inputs({"psi": 1})
    trace = []
    for _ in range(max_steps):
        step = runner.advance(cursor, bound_inputs=bound)
        trace.append(step)
        if step.status in (
            RunnerStatus.WAITING,
            RunnerStatus.GOAL_PASS,
            RunnerStatus.FAILED,
            RunnerStatus.REJECTED,
        ):
            return step, trace
        cursor = step.cursor
    raise AssertionError("the Procedure did not terminate")


class FullLifecycleMockE2ETests(unittest.TestCase):
    def test_lifecycle_reaches_goal_pass(self) -> None:
        composition, boundary, _, journal = _assembled()
        final, trace = _drive(composition)
        self.assertEqual(
            RunnerStatus.GOAL_PASS,
            final.status,
            [(s.status, s.code) for s in trace],
        )

    def test_exactly_three_mutations_are_journaled(self) -> None:
        composition, boundary, _, journal = _assembled()
        _drive(composition)
        self.assertEqual(
            sorted(LIFECYCLE_CALLABLES[i][1] for i in range(3)),
            sorted(journal._entries),
        )
        # Each journaled mutation reached phase=attempted.
        for invocation_id, entry in journal._entries.items():
            self.assertEqual("attempted", entry.dispatch_phase, invocation_id)

    def test_read_observation_does_not_add_a_journal_entry(self) -> None:
        composition, boundary, _, journal = _assembled()
        _drive(composition)
        # 4 dispatches total: create, context read, modify, release.
        self.assertEqual(4, len(boundary.calls))
        # Only the 3 mutations are journaled.
        self.assertEqual(3, len(journal._entries))
        observed = [capability for capability, _ in boundary.calls]
        self.assertIn("urn:cap:mas.context", observed)

    def test_each_mutation_carries_the_original_event_correlation(self) -> None:
        composition, _, _, journal = _assembled()
        _drive(composition)
        for entry in journal._entries.values():
            self.assertEqual("corr-pdu-1", entry.transaction.correlation_id)
            self.assertNotEqual("run-pdu-1", entry.transaction.correlation_id)

    def test_no_owner_evidence_stops_at_the_first_mutation(self) -> None:
        composition, boundary, _, journal = _assembled(evidence=False)
        final, trace = _drive(composition)
        self.assertEqual(RunnerStatus.FAILED, final.status)
        self.assertEqual(ProcedureRunnerCode.MUTATION_UNKNOWN, final.code)
        # Only the first mutation was dispatched; nothing advanced past it.
        self.assertEqual(1, len(boundary.calls))
        self.assertEqual(1, len(journal._entries))

    def test_unknown_never_becomes_goal_pass(self) -> None:
        composition, _, _, _ = _assembled(evidence=False)
        final, _ = _drive(composition)
        self.assertNotEqual(RunnerStatus.GOAL_PASS, final.status)
        self.assertTrue(final.stage is None or not final.stage.passed)

    def test_receipt_for_a_different_invocation_blocks_the_run(self) -> None:
        """Evidence naming the wrong invocation must not commit the mutation."""
        source = DemoOwnerEvidenceSource()
        # Correct create evidence; the modify invocation gets a foreign receipt.
        source.set(
            "demo-orig-1", _evidence("demo-orig-1", "SC.CREATE_SM_CONTEXT")
        )
        source.set(
            "demo-orig-2", _evidence("demo-orig-WRONG", "UPN.MODIFY_QOS_DELTA")
        )
        composition = assemble_demo_path(
            boundary=CountingBoundary(),
            scope=SCOPE,
            procedure_document=LIFECYCLE_PROCEDURE,
            owner_context=OWNER_CONTEXT,
            correlation_id="corr-pdu-1",
            predicates=ScriptedPredicates(),
            journal=InMemoryInvocationJournal(),
            owner_evidence=source,
        )
        final, trace = _drive(composition)
        self.assertEqual(RunnerStatus.FAILED, final.status)
        self.assertEqual(ProcedureRunnerCode.MUTATION_UNKNOWN, final.code)
        # The Run never reached the release mutation.
        self.assertLessEqual(len(trace), 4)

    def test_two_stages_using_the_same_capability_keep_distinct_evidence(
        self,
    ) -> None:
        """Observation provenance is node/stage/invocation, not capability."""
        repeated = {
            "start": "first",
            "nodes": {
                "first": {
                    "observation": {
                        "capability": "urn:cap:mas.context",
                        "arguments": {"psi": 1},
                        "routes": {"SUCCEEDED": "second"},
                    }
                },
                "second": {
                    "observation": {
                        "capability": "urn:cap:mas.context",
                        "arguments": {"psi": 1},
                    }
                },
            },
        }
        composition = assemble_demo_path(
            boundary=CountingBoundary(),
            scope=SCOPE,
            procedure_document=repeated,
            owner_context=OWNER_CONTEXT,
            correlation_id="corr-pdu-1",
            predicates=ScriptedPredicates(),
            journal=InMemoryInvocationJournal(),
        )
        runner = composition.runner
        step = runner.advance(runner.initial_cursor())
        step = runner.advance(step.cursor)
        keys = [key for key, _ in step.cursor.observations]
        self.assertEqual(2, len(keys))
        self.assertIn("first/observation/ipc-1", keys)
        self.assertIn("second/observation/ipc-2", keys)


if __name__ == "__main__":
    unittest.main()
