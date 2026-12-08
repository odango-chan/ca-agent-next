"""SR-007 D3: mutation gateway ordering tests. GATEWAY_FIXTURE_ONLY.

Proves the journal-before-dispatch ordering, the READ exclusion, the
"IPC success is not committed" rule, and that a journal failure dispatches
nothing. Uses the existing ActionBoundary through its public surface and a
counting test double for the plugin layer.
"""

from __future__ import annotations

import itertools
import unittest

from ca_agent_next.runtime import (
    ActionBoundary,
    ActionOutcome,
    ActionScope,
    ActionStatus,
    InMemoryInvocationJournal,
    InvocationJournalCode,
    MutationGateway,
    MutationGatewayCode,
    MutationGatewayError,
    MutationIdentity,
    OwnerEvidence,
    OwnerIdentity,
    OwnerOutcomeStatus,
    OwnerScope,
    TransactionIdentity,
)

SCOPE = ActionScope(
    run_id="run-1",
    skill_id="example-skill",
    catalog_generation=3,
    business_capabilities=frozenset({"urn:cap:run"}),
    system_capabilities=frozenset(),
    capability_effects={"urn:cap:run": "MUTATION"},
)


class CountingBoundary:
    """Records every dispatch; returns a scripted result."""

    def __init__(self, outcome: object | None = None, *, raises: Exception | None = None) -> None:
        self.calls: list[tuple[object, object]] = []
        self._outcome = outcome
        self._raises = raises

    def dispatch(self, request: object, scope: object) -> object:
        self.calls.append((request, scope))
        if self._raises is not None:
            raise self._raises
        if self._outcome is not None:
            return self._outcome
        return ActionOutcome(
            status=ActionStatus.OBSERVATION,
            code="ACTION_OBSERVED",
            capability_id=getattr(request, "capability_id", None),
            invocation_id="inv-ipc-1",
            observation={"ok": True},
        )


class SequenceIds:
    def __init__(self, prefix: str = "inv") -> None:
        self._counter = itertools.count(1)
        self.prefix = prefix

    def allocate(self) -> str:
        return f"{self.prefix}-{next(self._counter)}"


class FailingJournal:
    durable = False

    def __init__(self) -> None:
        self.attempts = 0

    def record(self, entry: object) -> None:
        self.attempts += 1
        raise OSError("disk full")

    def lookup(self, original_invocation_id: str) -> object | None:
        return None


def identity(**overrides) -> MutationIdentity:
    base = dict(
        run_id="run-1",
        skill_id="example-skill",
        node_id="mutate",
        stage="operation",
        capability_id="urn:cap:run",
        callable_id="UPN.MODIFY_QOS",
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
        transaction=TransactionIdentity(correlation_id="corr-1"),
        owner=OwnerIdentity(
            owner_id="openamsm.smf.mas",
            instance_id="mas-1",
            build_identity="openamsm-1.6.0+build7",
            deployment_id="deploy-1",
        ),
    )
    base.update(overrides)
    return MutationIdentity(**base)


class OrderingTests(unittest.TestCase):
    def test_journal_entry_exists_before_dispatch(self) -> None:
        journal = InMemoryInvocationJournal()
        seen: list[object] = []

        class CheckingBoundary(CountingBoundary):
            def dispatch(self, request: object, scope: object) -> object:
                # At dispatch time the entry must already be journaled.
                seen.append(journal.lookup("inv-1"))
                return super().dispatch(request, scope)

        gateway = MutationGateway(
            boundary=CheckingBoundary(),
            journal=journal,
            invocation_ids=SequenceIds(),
        )
        result = gateway.dispatch_mutation(
            identity=identity(), scope=SCOPE, arguments={"psi": "1"}
        )
        self.assertIsNotNone(seen[0])
        self.assertEqual("inv-1", result.journal_entry.original_invocation_id)
        self.assertIsNotNone(journal.lookup("inv-1"))

    def test_journal_failure_dispatches_nothing(self) -> None:
        boundary = CountingBoundary()
        gateway = MutationGateway(
            boundary=boundary,
            journal=FailingJournal(),
            invocation_ids=SequenceIds(),
        )
        with self.assertRaises(MutationGatewayError) as caught:
            gateway.dispatch_mutation(identity=identity(), scope=SCOPE, arguments={})
        self.assertEqual(MutationGatewayCode.JOURNAL_FAILED, caught.exception.code)
        self.assertEqual([], boundary.calls)

    def test_boundary_failure_after_journal_keeps_the_entry(self) -> None:
        journal = InMemoryInvocationJournal()
        gateway = MutationGateway(
            boundary=CountingBoundary(raises=RuntimeError("plugin died")),
            journal=journal,
            invocation_ids=SequenceIds(),
        )
        with self.assertRaises(MutationGatewayError) as caught:
            gateway.dispatch_mutation(identity=identity(), scope=SCOPE, arguments={})
        self.assertEqual(
            MutationGatewayCode.DISPATCH_FAILED, caught.exception.code
        )
        # The original invocation stays journaled so recovery reconciles it.
        self.assertIsNotNone(journal.lookup("inv-1"))

    def test_each_mutation_allocates_one_original_invocation(self) -> None:
        journal = InMemoryInvocationJournal()
        gateway = MutationGateway(
            boundary=CountingBoundary(),
            journal=journal,
            invocation_ids=SequenceIds(),
        )
        first = gateway.dispatch_mutation(identity=identity(), scope=SCOPE, arguments={"a": "1"})
        second = gateway.dispatch_mutation(identity=identity(), scope=SCOPE, arguments={"a": "2"})
        self.assertNotEqual(
            first.journal_entry.original_invocation_id,
            second.journal_entry.original_invocation_id,
        )

    def test_argument_digest_is_order_independent(self) -> None:
        journal = InMemoryInvocationJournal()
        gateway = MutationGateway(
            boundary=CountingBoundary(),
            journal=journal,
            invocation_ids=SequenceIds(),
        )
        a = gateway.dispatch_mutation(
            identity=identity(), scope=SCOPE, arguments={"x": "1", "y": "2"}
        )
        b = gateway.dispatch_mutation(
            identity=identity(), scope=SCOPE, arguments={"y": "2", "x": "1"}
        )
        self.assertEqual(
            a.journal_entry.argument_digest, b.journal_entry.argument_digest
        )
        c = gateway.dispatch_mutation(
            identity=identity(), scope=SCOPE, arguments={"x": "1", "y": "3"}
        )
        self.assertNotEqual(
            a.journal_entry.argument_digest, c.journal_entry.argument_digest
        )


class EffectGateTests(unittest.TestCase):
    """The gateway takes the Effect from the Scope binding, never from a caller."""

    def test_read_capability_is_not_journaled(self) -> None:
        boundary = CountingBoundary()
        journal = InMemoryInvocationJournal()
        gateway = MutationGateway(
            boundary=boundary, journal=journal, invocation_ids=SequenceIds()
        )
        read_scope = ActionScope(
            run_id="run-1",
            skill_id="example-skill",
            catalog_generation=3,
            business_capabilities=frozenset({"urn:cap:run"}),
            system_capabilities=frozenset(),
            capability_effects={"urn:cap:run": "READ"},
        )
        with self.assertRaises(MutationGatewayError) as caught:
            gateway.dispatch_mutation(
                identity=identity(), scope=read_scope, arguments={}
            )
        self.assertEqual(
            MutationGatewayCode.READ_NOT_JOURNALED, caught.exception.code
        )
        self.assertEqual([], boundary.calls)
        self.assertIsNone(journal.lookup("inv-1"))

    def test_observation_stage_identity_is_refused(self) -> None:
        boundary = CountingBoundary()
        journal = InMemoryInvocationJournal()
        gateway = MutationGateway(
            boundary=boundary, journal=journal, invocation_ids=SequenceIds()
        )
        with self.assertRaises(MutationGatewayError) as caught:
            gateway.dispatch_mutation(
                identity=identity(stage="observation"),
                scope=SCOPE,
                arguments={},
            )
        self.assertEqual(
            MutationGatewayCode.IDENTITY_INVALID, caught.exception.code
        )
        self.assertEqual([], boundary.calls)
        self.assertIsNone(journal.lookup("inv-1"))

    def test_dispatch_request_carries_the_journaled_invocation_id(self) -> None:
        """F4: the journaled id and the IPC identity are the same value."""
        boundary = CountingBoundary()
        journal = InMemoryInvocationJournal()
        gateway = MutationGateway(
            boundary=boundary, journal=journal, invocation_ids=SequenceIds()
        )
        result = gateway.dispatch_mutation(
            identity=identity(), scope=SCOPE, arguments={}
        )
        request = boundary.calls[0][0]
        self.assertEqual(
            result.journal_entry.original_invocation_id, request.invocation_id
        )
        self.assertEqual("MUTATION", request.effect)


class ScopeAuthorizationTests(unittest.TestCase):
    """The gateway must never fabricate an ActionScope.

    Self-review found that an earlier revision built its own scope granting
    exactly the Capability it was asked to dispatch, which made the boundary's
    scope check vacuous and let an unauthorized Capability through.
    """

    def setUp(self) -> None:
        self.boundary = CountingBoundary()
        self.journal = InMemoryInvocationJournal()
        self.gateway = MutationGateway(
            boundary=self.boundary,
            journal=self.journal,
            invocation_ids=SequenceIds(),
        )

    def test_capability_outside_the_scope_is_refused_before_journal(self) -> None:
        with self.assertRaises(MutationGatewayError) as caught:
            self.gateway.dispatch_mutation(
                identity=identity(capability_id="urn:cap:not-in-scope"),
                scope=SCOPE,
                arguments={},
            )
        self.assertEqual(MutationGatewayCode.IDENTITY_INVALID, caught.exception.code)
        self.assertEqual([], self.boundary.calls)
        self.assertIsNone(self.journal.lookup("inv-1"))

    def test_scope_run_mismatch_is_refused(self) -> None:
        other = ActionScope(
            run_id="run-other",
            skill_id="example-skill",
            catalog_generation=3,
            business_capabilities=frozenset({"urn:cap:run"}),
            system_capabilities=frozenset(),
            capability_effects={"urn:cap:run": "MUTATION"},
        )
        with self.assertRaises(MutationGatewayError):
            self.gateway.dispatch_mutation(
                identity=identity(), scope=other, arguments={}
            )
        self.assertEqual([], self.boundary.calls)

    def test_scope_must_be_an_action_scope(self) -> None:
        with self.assertRaises(MutationGatewayError):
            self.gateway.dispatch_mutation(
                identity=identity(), scope=object(), arguments={}  # type: ignore[arg-type]
            )
        self.assertEqual([], self.boundary.calls)


class DispatchPhaseTests(unittest.TestCase):
    """The journal must show the request may have reached the Owner."""

    def test_phase_advances_to_attempted_before_the_boundary_call(self) -> None:
        journal = InMemoryInvocationJournal()
        observed: list[str] = []

        class PhaseCheckingBoundary(CountingBoundary):
            def dispatch(self, request: object, scope: object) -> object:
                entry = journal.lookup("inv-1")
                observed.append(entry.dispatch_phase)  # type: ignore[union-attr]
                return super().dispatch(request, scope)

        gateway = MutationGateway(
            boundary=PhaseCheckingBoundary(),
            journal=journal,
            invocation_ids=SequenceIds(),
        )
        result = gateway.dispatch_mutation(
            identity=identity(), scope=SCOPE, arguments={}
        )
        self.assertEqual(["attempted"], observed)
        self.assertEqual("attempted", result.journal_entry.dispatch_phase)
        self.assertEqual("attempted", journal.lookup("inv-1").dispatch_phase)  # type: ignore[union-attr]

    def test_phase_write_failure_dispatches_nothing(self) -> None:
        class PhaseFailingJournal(InMemoryInvocationJournal):
            def advance_phase(self, original_invocation_id: str, dispatch_phase: str):
                raise OSError("cannot persist phase")

        boundary = CountingBoundary()
        gateway = MutationGateway(
            boundary=boundary,
            journal=PhaseFailingJournal(),
            invocation_ids=SequenceIds(),
        )
        with self.assertRaises(MutationGatewayError) as caught:
            gateway.dispatch_mutation(
                identity=identity(), scope=SCOPE, arguments={}
            )
        self.assertEqual(MutationGatewayCode.JOURNAL_FAILED, caught.exception.code)
        self.assertEqual([], boundary.calls)


class ClassificationTests(unittest.TestCase):
    def _gateway(self, outcome: object) -> MutationGateway:
        return MutationGateway(
            boundary=CountingBoundary(outcome),
            journal=InMemoryInvocationJournal(),
            invocation_ids=SequenceIds(),
        )

    def test_ipc_observation_is_not_committed(self) -> None:
        result = self._gateway(None).dispatch_mutation(
            identity=identity(), scope=SCOPE, arguments={}
        )
        self.assertEqual(MutationGatewayCode.UNKNOWN, result.code)
        self.assertFalse(result.committed)
        self.assertIsNone(result.owner_outcome)

    def test_rejected_action_is_reported_as_rejected(self) -> None:
        rejected = ActionOutcome(
            status=ActionStatus.REJECTED,
            code="CAPABILITY_OUT_OF_SCOPE",
            capability_id="urn:cap:run",
        )
        result = self._gateway(rejected).dispatch_mutation(
            identity=identity(), scope=SCOPE, arguments={}
        )
        self.assertEqual(MutationGatewayCode.REJECTED, result.code)
        self.assertFalse(result.committed)

    def test_failed_action_is_reported_as_unknown(self) -> None:
        failed = ActionOutcome(
            status=ActionStatus.FAILED, code="ACTION_FAILED"
        )
        result = self._gateway(failed).dispatch_mutation(
            identity=identity(), scope=SCOPE, arguments={}
        )
        self.assertEqual(MutationGatewayCode.UNKNOWN, result.code)
        self.assertFalse(result.committed)


class OwnerResolutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.journal = InMemoryInvocationJournal()
        self.gateway = MutationGateway(
            boundary=CountingBoundary(),
            journal=self.journal,
            invocation_ids=SequenceIds(),
        )
        self.result = self.gateway.dispatch_mutation(
            identity=identity(), scope=SCOPE, arguments={}
        )

    def _receipt(self, state: str = "COMMITTED") -> dict:
        return {
            "schemaVersion": "openamsm.mas-mutation-receipt/v1",
            "receiptId": "receipt-1",
            "phase": "TERMINAL",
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
            "transaction": {"correlationId": "corr-1"},
            "resultDigest": "sha256:result",
        }

    def _proof(self, commit_state: str = "COMMITTED") -> dict:
        return {
            "schemaVersion": "openamsm.mas-commit-proof/v1",
            "originalInvocationId": "inv-1",
            "commitState": commit_state,
        }

    def test_committed_only_with_receipt_and_proof(self) -> None:
        outcome = self.gateway.resolve_owner_outcome(
            "inv-1",
            OwnerEvidence(receipt=self._receipt(), proof=self._proof()),
        )
        self.assertEqual(OwnerOutcomeStatus.COMMITTED, outcome.status)
        self.assertEqual("sha256:result", outcome.result_digest)

    def test_unknown_receipt_stays_unknown(self) -> None:
        outcome = self.gateway.resolve_owner_outcome(
            "inv-1", OwnerEvidence(receipt=self._receipt(state="UNKNOWN"))
        )
        self.assertEqual(OwnerOutcomeStatus.UNKNOWN, outcome.status)

    def test_unjournaled_invocation_cannot_be_resolved(self) -> None:
        with self.assertRaises(MutationGatewayError) as caught:
            self.gateway.resolve_owner_outcome(
                "inv-unknown", OwnerEvidence(receipt=self._receipt())
            )
        self.assertEqual(
            MutationGatewayCode.IDENTITY_INVALID, caught.exception.code
        )


class ConstructionTests(unittest.TestCase):
    def test_requires_the_existing_action_boundary(self) -> None:
        with self.assertRaises(MutationGatewayError) as caught:
            MutationGateway(
                boundary=object(),  # type: ignore[arg-type]
                journal=InMemoryInvocationJournal(),
                invocation_ids=SequenceIds(),
            )
        self.assertEqual(
            MutationGatewayCode.IDENTITY_INVALID, caught.exception.code
        )

    def test_requires_a_journal(self) -> None:
        class NoJournal:
            pass

        with self.assertRaises(MutationGatewayError) as caught:
            MutationGateway(
                boundary=object(),  # type: ignore[arg-type]
                journal=NoJournal(),  # type: ignore[arg-type]
                invocation_ids=SequenceIds(),
            )
        self.assertEqual(
            MutationGatewayCode.IDENTITY_INVALID, caught.exception.code
        )


if __name__ == "__main__":
    unittest.main()
