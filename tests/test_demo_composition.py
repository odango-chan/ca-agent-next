"""SR-007 / issue #214: Demo composition root MOCK E2E.

This is a **Mock E2E** test, not a real 5GC run. It drives the fully assembled
Demo path (Resolver-bound Run -> ProcedureRunner -> ActionBoundary ->
MutationGateway -> Owner Outcome) over the compiled-Procedure shape of a PDU
Session lifecycle.

Evidence layer (issue #213 §7.1): Mock E2E. Provider/Owner integration is BLOCKED
because the published Provider v3.0.0 Interface Package exports no MUTATION
callable. Real 5GC E2E is NOT_RUN.

The Procedure documents here are *generic compiled-Procedure shapes* that happen
to mirror the lifecycle stage structure. The Runner still contains no
Create/Modify/Release business logic; the stage names could be anything.
"""

from __future__ import annotations

import unittest

from ca_agent_next.runtime import (
    ActionBoundary,
    ActionOutcome,
    ActionScope,
    ActionStatus,
    DemoCompositionCode,
    DemoCompositionError,
    DemoIdentitySource,
    DemoOwnerContext,
    InMemoryInvocationJournal,
    OwnerIdentity,
    OwnerOutcomeCoordinator,
    OwnerOutcomeStatus,
    OwnerScope,
    ProcedureRunnerCode,
    RunnerStatus,
    RuntimeBinding,
    assemble_demo_path,
)

SCOPE = ActionScope(
    run_id="run-pdu-1",
    skill_id="pdu-session-lifecycle",
    catalog_generation=1,
    business_capabilities=frozenset(
        {"urn:cap:sc.create", "urn:cap:upn.modify", "urn:cap:sc.release",
         "urn:cap:mas.context"}
    ),
    system_capabilities=frozenset(),
    capability_effects={
        "urn:cap:sc.create": "MUTATION",
        "urn:cap:upn.modify": "MUTATION",
        "urn:cap:sc.release": "MUTATION",
        "urn:cap:mas.context": "READ",
    },
)

OWNER_CONTEXT = DemoOwnerContext(
    owner=OwnerIdentity(
        owner_id="openamsm.smf.mas",
        instance_id="mas-1",
        build_identity="openamsm-1.6.0+build7",
        deployment_id="deploy-1",
    ),
    scope=OwnerScope(
        supi="imsi-001010000000001",
        psi=1,
        session_ref="smf-session-1",
        session_generation="1",
    ),
    binding_dependency_id="mas",
    binding_stable_package_id="urn:owner:openamsm",
    assurance_digest="sha256:assurance",
    callable_by_capability={
        "urn:cap:sc.create": "SC.CREATE_SM_CONTEXT",
        "urn:cap:upn.modify": "UPN.MODIFY_QOS_DELTA",
        "urn:cap:sc.release": "SC.RELEASE_SM_CONTEXT_C",
        "urn:cap:mas.context": "MAS.RECEIPT_QUERY",
    },
)

# A three-node lifecycle-shaped Procedure: create -> modify -> release.
# Each node: precondition + operation + observation (the compiled shape).
LIFECYCLE_PROCEDURE = {
    "start": "create",
    "inputs": {"psi": "context.psi"},
    "nodes": {
        "create": {
            "precondition": {"predicates": ["urn:predicate:ue-eligible"]},
            "operation": {
                "capability": "urn:cap:sc.create",
                "arguments": {"psi": 1, "dnn": "internet"},
                "routes": {"SUCCEEDED": "create-observed"},
            },
        },
        "create-observed": {
            "observation": {
                "capability": "urn:cap:mas.context",
                "arguments": {"psi": 1},
                "routes": {"SUCCEEDED": "modify"},
            },
        },
        "modify": {
            "operation": {
                "capability": "urn:cap:upn.modify",
                "arguments": {"qfi": 9, "gfbr_ul": "100 Mbps", "gfbr_dl": "200 Mbps",
                              "mfbr_ul": "200 Mbps", "mfbr_dl": "400 Mbps"},
                "routes": {"SUCCEEDED": "release"},
            },
        },
        "release": {
            "operation": {
                "capability": "urn:cap:sc.release",
                "arguments": {"psi": 1},
            },
        },
    },
}


class CountingBoundary:
    """Records every dispatch and returns a scripted ActionOutcome."""

    def __init__(self, failures: dict[str, str] | None = None) -> None:
        self.calls: list[tuple[str, dict]] = []
        self._failures = dict(failures or {})

    def dispatch(self, request: object, scope: object) -> object:
        capability_id = getattr(request, "capability_id", "")
        self.calls.append((capability_id, dict(getattr(request, "arguments", {}))))
        code = self._failures.get(capability_id)
        if code is not None:
            return ActionOutcome(
                status=ActionStatus.REJECTED,
                code=code,
                capability_id=capability_id,
            )
        return ActionOutcome(
            status=ActionStatus.OBSERVATION,
            code="ACTION_OBSERVED",
            capability_id=capability_id,
            invocation_id=f"ipc-{len(self.calls)}",
            observation={"capability": capability_id, "ok": True},
        )


class ScriptedPredicates:
    """Returns a scripted outcome per stage kind."""

    def __init__(self, results: dict[str, str] | None = None) -> None:
        self.calls: list[dict] = []
        self._results = dict(results or {})

    def evaluate(self, **kwargs: object) -> str:
        self.calls.append(dict(kwargs))
        return self._results.get(str(kwargs.get("kind")), "PASS")


class StubOwnerOutcomes:
    """Scripted Owner outcome per original invocation, for the gateway seam.

    In the real path the gateway would return an outcome derived from Owner
    Receipt + Commit Proof. Here the Demo assembly is exercised with a scripted
    outcome so the Runner/Owner closure can be proven without a Provider
    MUTATION export.
    """


class DemoPathTests(unittest.TestCase):
    def _assemble(self, *, boundary=None, predicates=None, journal=None):
        boundary = boundary or CountingBoundary()
        predicates = predicates or ScriptedPredicates()
        journal = journal or InMemoryInvocationJournal()
        composition = assemble_demo_path(
            boundary=boundary,
            scope=SCOPE,
            procedure_document=LIFECYCLE_PROCEDURE,
            owner_context=OWNER_CONTEXT,
            correlation_id="corr-pdu-1",
            predicates=predicates,
            max_actions=10,
            journal=journal,
        )
        return composition, boundary, predicates, journal

    def test_assembly_wires_the_single_path(self) -> None:
        composition, boundary, _, journal = self._assemble()
        self.assertIs(composition.boundary, boundary)
        self.assertIsNotNone(composition.gateway)
        self.assertIsNotNone(composition.runner)
        self.assertIn("create", composition.procedure.nodes)

    def test_cursor_starts_at_the_declared_start_node(self) -> None:
        composition, _, _, _ = self._assemble()
        cursor = composition.runner.initial_cursor()
        self.assertEqual("create", cursor.node_id)
        self.assertEqual(0, cursor.stage_index)

    def _advance_to_mutation(self, composition, *, bound_inputs=None):
        """Advance until the cursor sits on an operation stage."""
        cursor = composition.runner.initial_cursor()
        for _ in range(8):
            node = composition.procedure.node(cursor.node_id)
            assert node is not None
            if 0 <= cursor.stage_index < len(node.stages):
                if node.stages[cursor.stage_index].kind == "operation":
                    return cursor
            cursor = composition.runner.advance(
                cursor, bound_inputs=bound_inputs
            ).cursor
        raise AssertionError("no operation stage reached")

    def test_first_stage_journals_and_returns_unknown_without_owner_evidence(
        self,
    ) -> None:
        composition, boundary, _, journal = self._assemble()
        step = composition.runner.advance(
            self._advance_to_mutation(composition)
        )
        # The mutation was dispatched and journaled, but with no Owner evidence
        # the Run must stop as UNKNOWN rather than claim progress.
        self.assertEqual(1, len(boundary.calls))
        self.assertEqual(RunnerStatus.FAILED, step.status)
        self.assertEqual(ProcedureRunnerCode.MUTATION_UNKNOWN, step.code)
        entry = journal.lookup("demo-orig-1")
        self.assertIsNotNone(entry)
        self.assertEqual("attempted", entry.dispatch_phase)
        self.assertEqual("urn:cap:sc.create", entry.capability_id)
        self.assertEqual("SC.CREATE_SM_CONTEXT", entry.callable_id)

    def test_mutation_identity_uses_the_original_event_correlation(self) -> None:
        composition, _, _, journal = self._assemble()
        composition.runner.advance(self._advance_to_mutation(composition))
        entry = journal.lookup("demo-orig-1")
        self.assertIsNotNone(entry)
        self.assertEqual("corr-pdu-1", entry.transaction.correlation_id)
        self.assertNotEqual("run-pdu-1", entry.transaction.correlation_id)

    def test_owner_receipt_and_proof_produce_committed_after_dispatch(self) -> None:
        composition, boundary, _, journal = self._assemble()
        composition.runner.advance(self._advance_to_mutation(composition))
        entry = journal.lookup("demo-orig-1")
        self.assertIsNotNone(entry)
        # Authoritative Owner evidence for the SAME original invocation.
        outcome = composition.coordinator.evaluate(
            entry,
            _owner_evidence(
                original_invocation_id="demo-orig-1",
                callable_id="SC.CREATE_SM_CONTEXT",
            ),
        )
        self.assertEqual(OwnerOutcomeStatus.COMMITTED, outcome.status)
        self.assertEqual("demo-orig-1", outcome.original_invocation_id)

    def test_mismatched_owner_evidence_is_refused(self) -> None:
        composition, _, _, journal = self._assemble()
        composition.runner.advance(self._advance_to_mutation(composition))
        entry = journal.lookup("demo-orig-1")
        self.assertIsNotNone(entry)
        # A receipt for a different invocation must never commit this one.
        with self.assertRaises(Exception):
            composition.coordinator.evaluate(
                entry,
                _owner_evidence(
                    original_invocation_id="demo-orig-OTHER",
                    callable_id="SC.CREATE_SM_CONTEXT",
                ),
            )

    def test_inputs_bind_from_context_and_arguments_stay_explicit(self) -> None:
        composition, boundary, predicates, _ = self._assemble()
        bound = composition.runner.bind_inputs({"psi": 1})
        composition.runner.advance(
            self._advance_to_mutation(composition, bound_inputs=bound),
            bound_inputs=bound,
        )
        self.assertEqual({"psi": 1, "dnn": "internet"}, boundary.calls[0][1])
        self.assertEqual(1, predicates.calls[0]["inputs"]["psi"])

    def test_rejected_stage_stops_before_owner_resolution(self) -> None:
        composition, boundary, _, journal = self._assemble(
            boundary=CountingBoundary({"urn:cap:sc.create": "CAPABILITY_OUT_OF_SCOPE"})
        )
        step = composition.runner.advance(
            self._advance_to_mutation(composition)
        )
        self.assertEqual(RunnerStatus.REJECTED, step.status)
        self.assertFalse(step.stage.passed)
        # The gateway journals BEFORE dispatch, so the original invocation is
        # recorded even though the boundary then rejected it; what must never
        # happen is a COMMITTED outcome for a rejected dispatch.
        entry = journal.lookup("demo-orig-1")
        self.assertIsNotNone(entry)
        self.assertEqual("attempted", entry.dispatch_phase)

    def test_reads_never_enter_the_mutation_journal(self) -> None:
        """A standalone observation node must dispatch without journaling."""
        observation_only = {
            "start": "watch",
            "nodes": {
                "watch": {
                    "observation": {
                        "capability": "urn:cap:mas.context",
                        "arguments": {"psi": 1},
                    }
                }
            },
        }
        journal = InMemoryInvocationJournal()
        boundary = CountingBoundary()
        composition = assemble_demo_path(
            boundary=boundary,
            scope=SCOPE,
            procedure_document=observation_only,
            owner_context=OWNER_CONTEXT,
            correlation_id="corr-pdu-1",
            predicates=ScriptedPredicates(),
            journal=journal,
        )
        step = composition.runner.advance(composition.runner.initial_cursor())
        self.assertEqual(1, len(boundary.calls))
        self.assertEqual(RunnerStatus.GOAL_PASS, step.status)
        self.assertEqual(0, len(journal._entries))
        self.assertNotEqual(ProcedureRunnerCode.MUTATION_COMMITTED, step.code)


def _owner_evidence(*, original_invocation_id: str, callable_id: str):
    """Build authoritative Owner evidence for one original invocation."""
    from ca_agent_next.runtime import OwnerEvidence

    receipt = {
        "receiptId": "receipt-1",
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
    }
    proof = {
        "originalInvocationId": original_invocation_id,
        "commitState": "COMMITTED",
    }
    return OwnerEvidence(receipt=receipt, proof=proof)


class OwnerOutcomeClosureTests(unittest.TestCase):
    """The coordinator decides COMMITTED only from matching Owner evidence."""

    def test_committed_requires_receipt_and_proof(self) -> None:
        coordinator = OwnerOutcomeCoordinator()
        from ca_agent_next.runtime import InvocationJournalEntry
        from ca_agent_next.runtime import OwnerEvidence
        from ca_agent_next.runtime import TransactionIdentity

        entry = InvocationJournalEntry(
            original_invocation_id="demo-orig-1",
            run_id="run-pdu-1",
            node_id="create",
            stage="operation",
            capability_id="urn:cap:sc.create",
            callable_id="SC.CREATE_SM_CONTEXT",
            effect="MUTATION",
            binding_dependency_id="mas",
            binding_stable_package_id="urn:owner:openamsm",
            assurance_digest="sha256:assurance",
            catalog_generation=1,
            scope=OWNER_CONTEXT.scope,
            transaction=TransactionIdentity(correlation_id="corr-pdu-1"),
            owner=OWNER_CONTEXT.owner,
            argument_digest="sha256:args",
            dispatch_phase="attempted",
        )
        receipt = {
            "receiptId": "receipt-1",
            "phase": "TERMINAL",
            "state": "COMMITTED",
            "owner": {
                "id": "openamsm.smf.mas",
                "instanceId": "mas-1",
                "buildIdentity": "openamsm-1.6.0+build7",
                "deploymentId": "deploy-1",
            },
            "originalInvocationId": "demo-orig-1",
            "operation": {
                "callable": "SC.CREATE_SM_CONTEXT",
                "mas": "smf",
                "op": "create",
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
        }
        proof = {
            "originalInvocationId": "demo-orig-1",
            "commitState": "COMMITTED",
        }
        outcome = coordinator.evaluate(
            entry, OwnerEvidence(receipt=receipt, proof=proof)
        )
        self.assertEqual(OwnerOutcomeStatus.COMMITTED, outcome.status)

    def test_prepared_receipt_is_parked_not_committed(self) -> None:
        coordinator = OwnerOutcomeCoordinator()
        from ca_agent_next.runtime import InvocationJournalEntry, OwnerEvidence, TransactionIdentity

        entry = InvocationJournalEntry(
            original_invocation_id="demo-orig-1",
            run_id="run-pdu-1",
            node_id="create",
            stage="operation",
            capability_id="urn:cap:sc.create",
            callable_id="SC.CREATE_SM_CONTEXT",
            effect="MUTATION",
            binding_dependency_id="mas",
            binding_stable_package_id="urn:owner:openamsm",
            assurance_digest="sha256:assurance",
            catalog_generation=1,
            scope=OWNER_CONTEXT.scope,
            transaction=TransactionIdentity(correlation_id="corr-pdu-1"),
            owner=OWNER_CONTEXT.owner,
            argument_digest="sha256:args",
            dispatch_phase="attempted",
        )
        receipt = {
            "receiptId": "receipt-1",
            "phase": "PREPARED",
            "state": "UNKNOWN",
            "owner": {
                "id": "openamsm.smf.mas",
                "instanceId": "mas-1",
                "buildIdentity": "openamsm-1.6.0+build7",
                "deploymentId": "deploy-1",
            },
            "originalInvocationId": "demo-orig-1",
            "operation": {"callable": "SC.CREATE_SM_CONTEXT", "effect": "MUTATION"},
            "scope": {
                "supi": "imsi-001010000000001",
                "psi": 1,
                "sessionRef": "smf-session-1",
                "sessionGeneration": "1",
            },
            "transaction": {"correlationId": "corr-pdu-1"},
        }
        outcome = coordinator.evaluate(entry, OwnerEvidence(receipt=receipt))
        # A PREPARED (non-TERMINAL) receipt is a parked frame, not a commit.
        self.assertEqual(OwnerOutcomeStatus.PARKED, outcome.status)
        self.assertNotEqual(OwnerOutcomeStatus.COMMITTED, outcome.status)


class AssemblyGuardTests(unittest.TestCase):
    def test_requires_non_empty_scope(self) -> None:
        empty = ActionScope(
            run_id="run-pdu-1",
            skill_id="pdu-session-lifecycle",
            catalog_generation=1,
            business_capabilities=frozenset(),
            system_capabilities=frozenset(),
            capability_effects={},
        )
        with self.assertRaises(DemoCompositionError) as caught:
            assemble_demo_path(
                boundary=CountingBoundary(),
                scope=empty,
                procedure_document=LIFECYCLE_PROCEDURE,
                owner_context=OWNER_CONTEXT,
                correlation_id="corr-pdu-1",
                predicates=ScriptedPredicates(),
            )
        self.assertEqual(DemoCompositionCode.INVALID, caught.exception.code)

    def test_identity_source_refuses_unmapped_capability(self) -> None:
        source = DemoIdentitySource(OWNER_CONTEXT)
        with self.assertRaises(DemoCompositionError) as caught:
            source.for_stage(
                run_id="r",
                skill_id="s",
                node_id="n",
                stage="operation",
                capability_id="urn:cap:not-mapped",
                catalog_generation=1,
                correlation_id="c",
            )
        self.assertEqual(
            DemoCompositionCode.IDENTITY_INVALID, caught.exception.code
        )


class _CapturingMutationBoundary:
    """Records each dispatched ActionRequest and reports a provider-shaped success."""

    def __init__(self) -> None:
        self.requests: list[object] = []

    def dispatch(self, request: object, scope: object) -> ActionOutcome:
        self.requests.append(request)
        return ActionOutcome(
            status=ActionStatus.OBSERVATION,
            code="ACTION_OBSERVED",
            capability_id=getattr(request, "capability_id", ""),
            invocation_id=getattr(request, "invocation_id", None),
            observation={"ok": True},
        )


def _published_create_binding() -> RuntimeBinding:
    """A shape-compatible published MUTATION binding for ``urn:cap:sc.create``."""
    return RuntimeBinding(
        runtime_binding_id="sc-create-sm-context",
        runtime_operation_id="SC.CREATE_SM_CONTEXT",
        backend_operation_id="openamsm.smf.mas.sc.create_sm_context",
        owner_callable_id="SC.CREATE_SM_CONTEXT",
        effect="MUTATION",
        capability_id="urn:cap:sc.create",
        input_schema_ref="runtime/schemas/sc-create-sm-context.input.schema.json",
        output_schema_ref="runtime/schemas/sc-create-sm-context.output.schema.json",
        scope_arguments={"psi": "psi"},
        host_fields=(
            "deploymentId",
            "ownerInstanceId",
            "originalInvocationId",
            "sessionRef",
            "supi",
            "psi",
            "smContextRef",
        ),
        required_host_fields=(
            "deploymentId",
            "ownerInstanceId",
            "originalInvocationId",
            "sessionRef",
            "supi",
            "psi",
        ),
        host_invocation_version="openamsm.mas-host-invocation/v1",
        commit_proof_mode="OWNER_RECEIPT",
    )


def _sm_context_test_context() -> DemoOwnerContext:
    import dataclasses

    return dataclasses.replace(
        OWNER_CONTEXT,
        scope=OwnerScope(
            supi="imsi-001010000000001",
            psi=1,
            session_ref="smf-session-1",
            session_generation="1",
            sm_context_ref="smctx-1",
        ),
    )


class OwnerInvocationWiringTests(unittest.TestCase):
    """The assembled Demo path projects the typed-MAS hostInvocation."""

    def test_gateway_projects_the_host_invocation_from_the_assembled_run(self) -> None:
        boundary = _CapturingMutationBoundary()
        composition = assemble_demo_path(
            boundary=boundary,
            scope=SCOPE,
            procedure_document=LIFECYCLE_PROCEDURE,
            owner_context=_sm_context_test_context(),
            correlation_id="corr-pdu-1",
            predicates=ScriptedPredicates(),
            max_actions=10,
            journal=InMemoryInvocationJournal(),
            owner_invocation_bindings={
                "urn:cap:sc.create": _published_create_binding()
            },
        )
        cursor = composition.runner.initial_cursor()
        # Walk the compiled stages until the first operation stage dispatches.
        step = composition.runner.advance(cursor)
        walked = 0
        while step.status == RunnerStatus.ADVANCED and walked < 8:
            walked += 1
            step = composition.runner.advance(step.cursor)
        self.assertEqual(1, len(boundary.requests))
        request = boundary.requests[0]
        host_invocation = request.host_invocation
        # The Host-private identity is the journaled original invocation, and the
        # wire object is exactly the Provider's 8-field typed-MAS scope.
        self.assertEqual("demo-orig-1", request.invocation_id)
        self.assertEqual(
            {
                "version": "openamsm.mas-host-invocation/v1",
                "deploymentId": "deploy-1",
                "ownerInstanceId": "mas-1",
                "originalInvocationId": "demo-orig-1",
                "sessionRef": "smf-session-1",
                "supi": "imsi-001010000000001",
                "psi": 1,
                "smContextRef": "smctx-1",
            },
            host_invocation,
        )
        self.assertEqual("imsi-001010000000001", request.owner_scope.supi)
        self.assertEqual("deploy-1", request.owner_scope.deployment_id)
        # No Owner evidence was scripted, so the Run stops UNKNOWN (never COMMITTED).
        self.assertEqual(ProcedureRunnerCode.MUTATION_UNKNOWN, step.code)


if __name__ == "__main__":
    unittest.main()
