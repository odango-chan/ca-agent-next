"""SR-010 M2: Host observation material + MUTATION wait/continuation (unit).

No Provider process, no Owner, no lab. These are the two Runtime seams the
2026-12-09 real-lab create run proved missing:

* a READ stage that needs a **Host-private** input (the establish Procedure's
  ``decode_n1`` needs the N1 bytes) receives it from a Host-owned material source
  and the dispatch fails closed, *before any dispatch*, when the declared
  material is missing;
* a MUTATION whose Owner outcome is **parked** (a non-TERMINAL receipt / a
  Provider PENDING signal) moves the Run to WAITING at that mutation, and the
  continuation resumes the exact same cursor without re-dispatching.

The Owner evidence used here is a deterministic test double (a receipt-shaped
mapping), not a real Owner receipt; no real E2E is claimed.
"""

from __future__ import annotations

import itertools
import unittest
from types import SimpleNamespace

from ca_agent_next.artifacts import ArtifactInput, ArtifactStore
from ca_agent_next.runtime import (
    PROCEDURE_RUNNER_CODES,
    ActionOutcome,
    ActionScope,
    ActionStatus,
    HostObservationMaterials,
    InMemoryInvocationJournal,
    InvocationJournalEntry,
    MutationGateway,
    MutationGatewayCode,
    OwnerEvidence,
    OwnerIdentity,
    OwnerOutcomeStatus,
    OwnerScope,
    ProcedureRunner,
    ProcedureRunnerCode,
    RunnerCursor,
    RunnerStatus,
    TransactionIdentity,
    parse_procedure,
    validate_observation_material_bindings,
)
from ca_agent_next.runtime.observation_materials import (
    ObservationMaterialBinding,
    ObservationMaterialCode,
    ObservationMaterialError,
)
from ca_agent_next.runtime.procedure import ParkedMutation

SCOPE = ActionScope(
    run_id="run-1",
    skill_id="example-skill",
    catalog_generation=1,
    business_capabilities=frozenset({"urn:cap:read", "urn:cap:run"}),
    system_capabilities=frozenset(),
    capability_effects={"urn:cap:read": "READ", "urn:cap:run": "MUTATION"},
)

NAS_MEDIA = "application/vnd.3gpp.5gnas"
NAS_BYTES = b"\xc1\x01\x06"

READ_PROCEDURE = {
    "start": "decode",
    "nodes": {
        "decode": {
            "observation": {"capability": "urn:cap:read", "arguments": {}},
        }
    },
}

MUTATION_PROCEDURE = {
    "start": "mutate",
    "nodes": {
        "mutate": {
            "operation": {"capability": "urn:cap:run", "arguments": {"psi": 6}},
        }
    },
}


class _NeverCalled:
    def evaluate(self, **_kwargs) -> str:
        raise AssertionError("no predicate stage in these Procedures")


class _RecordingBoundary:
    def __init__(self) -> None:
        self.calls: list[object] = []

    def dispatch(self, request, scope):  # noqa: ANN001
        self.calls.append(request)
        return ActionOutcome(
            status=ActionStatus.OBSERVATION,
            code="ACTION_OBSERVED",
            capability_id=request.capability_id,
            invocation_id="ipc-read-1",
            observation={"ok": True},
        )


class _ScriptedMaterials:
    """Test material source: per-capability mapping or a raised failure."""

    def __init__(self, materials=None, *, failure: Exception | None = None) -> None:
        self.materials = dict(materials or {})
        self.failure = failure
        self.calls: list[dict] = []

    def materials_for(self, **kwargs):  # noqa: ANN003
        self.calls.append(dict(kwargs))
        if self.failure is not None:
            raise self.failure
        return self.materials


def _runner(procedure, *, materials=None, boundary=None) -> ProcedureRunner:
    return ProcedureRunner(
        procedure=parse_procedure(procedure),
        scope=SCOPE,
        boundary=boundary or _RecordingBoundary(),
        predicates=_NeverCalled(),
        correlation_id="corr-1",
        mutation_gateway=None,
        max_actions=10,
        observation_materials=materials,
    )


class ObservationMaterialRunnerTests(unittest.TestCase):
    def test_read_dispatches_with_the_host_material(self) -> None:
        material = ArtifactInput(
            slot="n1Message", media_type=NAS_MEDIA, data=NAS_BYTES
        )
        source = _ScriptedMaterials({"n1Message": material})
        boundary = _RecordingBoundary()
        runner = _runner(READ_PROCEDURE, materials=source, boundary=boundary)
        step = runner.advance(runner.initial_cursor())
        self.assertEqual(RunnerStatus.GOAL_PASS, step.status)
        self.assertEqual(1, len(boundary.calls))
        self.assertEqual((material,), boundary.calls[0].artifact_inputs)
        self.assertEqual(1, len(source.calls))
        self.assertEqual("urn:cap:read", source.calls[0]["capability_id"])
        self.assertEqual("observation", source.calls[0]["stage"])

    def test_no_materials_source_keeps_the_read_request_unchanged(self) -> None:
        boundary = _RecordingBoundary()
        runner = _runner(READ_PROCEDURE, boundary=boundary)
        runner.advance(runner.initial_cursor())
        self.assertEqual((), boundary.calls[0].artifact_inputs)

    def test_missing_required_material_fails_closed_before_dispatch(self) -> None:
        source = _ScriptedMaterials(
            failure=ObservationMaterialError(
                ObservationMaterialCode.MISSING,
                "required material absent",
                details={"slot": "n1Message"},
            )
        )
        boundary = _RecordingBoundary()
        runner = _runner(READ_PROCEDURE, materials=source, boundary=boundary)
        step = runner.advance(runner.initial_cursor())
        self.assertEqual(RunnerStatus.REJECTED, step.status)
        self.assertEqual(
            ProcedureRunnerCode.OBSERVATION_MATERIAL_MISSING, step.code
        )
        self.assertFalse(step.stage.passed)
        self.assertEqual([], boundary.calls)

    def test_malformed_material_fails_closed_before_dispatch(self) -> None:
        source = _ScriptedMaterials({"n1Message": {"not": "an ArtifactInput"}})
        boundary = _RecordingBoundary()
        runner = _runner(READ_PROCEDURE, materials=source, boundary=boundary)
        step = runner.advance(runner.initial_cursor())
        self.assertEqual(RunnerStatus.REJECTED, step.status)
        self.assertEqual(
            ProcedureRunnerCode.OBSERVATION_MATERIAL_INVALID, step.code
        )
        self.assertEqual([], boundary.calls)


class HostObservationMaterialsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = ArtifactStore()
        self.addCleanup(self.store.close)
        self.invocation = "ingress-inv-1"
        self.binding = self.store.publish_input(
            self.invocation, "n1.request", NAS_MEDIA, NAS_BYTES
        )

    def _source(self, *, required: bool = True) -> HostObservationMaterials:
        return HostObservationMaterials(
            store=self.store,
            artifact_refs=(self.binding.artifact_ref,),
            bindings=validate_observation_material_bindings(
                {
                    "urn:cap:read": (
                        ObservationMaterialBinding(
                            source_slot="n1.request",
                            slot="n1Message",
                            media_type=NAS_MEDIA,
                            required=required,
                        ),
                    )
                }
            ),
        )

    def test_material_is_read_from_the_host_store_only(self) -> None:
        materials = self._source().materials_for(
            capability_id="urn:cap:read",
            run_id="run-1",
            skill_id="example-skill",
            node_id="decode",
            stage="observation",
            catalog_generation=1,
            correlation_id="corr-1",
        )
        self.assertEqual({"n1Message"}, set(materials))
        material = materials["n1Message"]
        self.assertEqual(NAS_BYTES, material.data)
        self.assertEqual(NAS_MEDIA, material.media_type)
        # Provenance is the Host-owned opaque ref; no path is ever exposed.
        self.assertEqual(self.binding.artifact_ref, material.source_artifact_ref)

    def test_capability_without_a_declaration_gets_no_material(self) -> None:
        materials = self._source().materials_for(
            capability_id="urn:another:read",
            run_id="run-1",
            skill_id="example-skill",
            node_id="decode",
            stage="observation",
            catalog_generation=1,
            correlation_id="corr-1",
        )
        self.assertEqual({}, dict(materials))

    def test_missing_source_artifact_fails_closed_when_required(self) -> None:
        source = HostObservationMaterials(
            store=self.store,
            artifact_refs=(),
            bindings=validate_observation_material_bindings(
                {
                    "urn:cap:read": (
                        ObservationMaterialBinding(
                            source_slot="n1.request",
                            slot="n1Message",
                            media_type=NAS_MEDIA,
                        ),
                    )
                }
            ),
        )
        with self.assertRaises(ObservationMaterialError) as caught:
            source.materials_for(
                capability_id="urn:cap:read",
                run_id="run-1",
                skill_id="example-skill",
                node_id="decode",
                stage="observation",
                catalog_generation=1,
                correlation_id="corr-1",
            )
        self.assertEqual(
            ObservationMaterialCode.MISSING, caught.exception.code
        )

    def test_optional_missing_material_is_skipped(self) -> None:
        source = HostObservationMaterials(
            store=self.store,
            artifact_refs=(),
            bindings=validate_observation_material_bindings(
                {
                    "urn:cap:read": (
                        ObservationMaterialBinding(
                            source_slot="n1.request",
                            slot="n1Message",
                            media_type=NAS_MEDIA,
                            required=False,
                        ),
                    )
                }
            ),
        )
        materials = source.materials_for(
            capability_id="urn:cap:read",
            run_id="run-1",
            skill_id="example-skill",
            node_id="decode",
            stage="observation",
            catalog_generation=1,
            correlation_id="corr-1",
        )
        self.assertEqual({}, dict(materials))

    def test_media_type_mismatch_fails_closed(self) -> None:
        source = HostObservationMaterials(
            store=self.store,
            artifact_refs=(self.binding.artifact_ref,),
            bindings=validate_observation_material_bindings(
                {
                    "urn:cap:read": (
                        ObservationMaterialBinding(
                            source_slot="n1.request",
                            slot="n1Message",
                            media_type="application/vnd.3gpp.ngap",
                        ),
                    )
                }
            ),
        )
        with self.assertRaises(ObservationMaterialError) as caught:
            source.materials_for(
                capability_id="urn:cap:read",
                run_id="run-1",
                skill_id="example-skill",
                node_id="decode",
                stage="observation",
                catalog_generation=1,
                correlation_id="corr-1",
            )
        self.assertEqual(
            ObservationMaterialCode.INVALID, caught.exception.code
        )

    def test_released_store_material_fails_closed(self) -> None:
        source = self._source()
        self.store.seal_invocation(self.invocation)
        with self.assertRaises(ObservationMaterialError) as caught:
            source.materials_for(
                capability_id="urn:cap:read",
                run_id="run-1",
                skill_id="example-skill",
                node_id="decode",
                stage="observation",
                catalog_generation=1,
                correlation_id="corr-1",
            )
        self.assertEqual(
            ObservationMaterialCode.INVALID, caught.exception.code
        )


class _IdentitySource:
    def __init__(self, counter=None) -> None:
        self.built: list[dict] = []
        self._counter = counter or itertools.count(1)

    def for_stage(self, **kwargs) -> object:
        self.built.append(dict(kwargs))
        return SimpleNamespace(
            run_id=kwargs["run_id"],
            skill_id=kwargs["skill_id"],
            node_id=kwargs["node_id"],
            stage=kwargs["stage"],
            capability_id=kwargs["capability_id"],
            callable_id="SC.CREATE_SM_CONTEXT",
            scope=OwnerScope(
                supi="imsi-001010000000001",
                psi=6,
                session_ref="session-1",
                session_generation="1",
            ),
            transaction=TransactionIdentity(
                correlation_id=kwargs["correlation_id"]
            ),
            owner=OwnerIdentity(
                owner_id="openamsm.smf.mas",
                instance_id="mas-1",
                build_identity="openamsm-1.6.0+build7",
                deployment_id="deploy-1",
            ),
        )


class _PreparedReceiptSource:
    """Owner-evidence test double keyed by the journaled invocation."""

    def __init__(self, journal, *, phase="PREPARED", state="UNKNOWN", present=True):
        self._journal = journal
        self._phase = phase
        self._state = state
        self._present = present
        self.fetches: list[str] = []

    def fetch(self, original_invocation_id: str) -> object:
        self.fetches.append(original_invocation_id)
        if not self._present:
            return None
        entry = self._journal.lookup(original_invocation_id)
        assert isinstance(entry, InvocationJournalEntry)
        return OwnerEvidence(
            receipt={
                "schemaVersion": "openamsm.mas-mutation-receipt/v1",
                "receiptId": "receipt-1",
                "phase": self._phase,
                "state": self._state,
                "owner": {
                    "id": entry.owner.owner_id,
                    "instanceId": entry.owner.instance_id,
                    "buildIdentity": entry.owner.build_identity,
                    "deploymentId": entry.owner.deployment_id,
                },
                "originalInvocationId": entry.original_invocation_id,
                "operation": {
                    "callable": entry.callable_id,
                    "effect": "MUTATION",
                },
                "scope": {
                    "supi": entry.scope.supi,
                    "psi": entry.scope.psi,
                    "sessionRef": entry.scope.session_ref,
                    "sessionGeneration": entry.scope.session_generation,
                },
                "transaction": {
                    "correlationId": entry.transaction.correlation_id
                },
            }
        )


class _GatewayBoundary:
    def __init__(self, outcome: ActionOutcome | None = None) -> None:
        self.outcome = outcome or ActionOutcome(
            status=ActionStatus.OBSERVATION,
            code="ACTION_OBSERVED",
            capability_id="urn:cap:run",
            invocation_id="ipc-mut-1",
            observation={"code": "TIMEOUT", "outputs": {}},
        )
        self.calls: list[object] = []

    def dispatch(self, request, scope):  # noqa: ANN001
        self.calls.append(request)
        return self.outcome


class _Ids:
    def __init__(self) -> None:
        self._counter = itertools.count(1)

    def allocate(self) -> str:
        return f"orig-{next(self._counter)}"


class GatewayParkedClassificationTests(unittest.TestCase):
    def test_prepared_receipt_is_parked_not_unknown(self) -> None:
        journal = InMemoryInvocationJournal()
        evidence = _PreparedReceiptSource(journal, phase="PREPARED", state="UNKNOWN")
        # The gateway and the source must share the journal so the receipt names
        # the exact journaled invocation.
        ids = _Ids()
        boundary = _GatewayBoundary()
        gateway = MutationGateway(
            boundary=boundary,
            journal=journal,
            invocation_ids=ids,
            owner_evidence=evidence,
        )
        from ca_agent_next.runtime import MutationIdentity

        result = gateway.dispatch_mutation(
            identity=MutationIdentity(
                run_id="run-1",
                skill_id="example-skill",
                node_id="mutate",
                stage="operation",
                capability_id="urn:cap:run",
                callable_id="SC.CREATE_SM_CONTEXT",
                binding_dependency_id="mas",
                binding_stable_package_id="urn:owner:openamsm",
                assurance_digest="sha256:assurance",
                catalog_generation=1,
                scope=OwnerScope(
                    supi="imsi-001010000000001",
                    psi=6,
                    session_ref="session-1",
                    session_generation="1",
                ),
                transaction=TransactionIdentity(correlation_id="corr-1"),
                owner=OwnerIdentity(
                    owner_id="openamsm.smf.mas",
                    instance_id="mas-1",
                    build_identity="openamsm-1.6.0+build7",
                    deployment_id="deploy-1",
                ),
            ),
            scope=SCOPE,
            arguments={"psi": 6},
        )
        self.assertTrue(result.parked)
        self.assertEqual(MutationGatewayCode.PARKED, result.code)
        self.assertIsNotNone(result.owner_outcome)
        self.assertEqual(OwnerOutcomeStatus.PARKED, result.owner_outcome.status)
        self.assertFalse(result.committed)
        entry = journal.lookup("orig-1")
        self.assertIsNotNone(entry)
        # One journal entry, still at the ATTEMPTED phase: nothing was terminalised.
        self.assertEqual("attempted", entry.dispatch_phase)
        self.assertEqual(1, len(evidence.fetches))
        self.assertEqual(1, len(boundary.calls))

    def test_provider_pending_signal_parks_even_without_evidence(self) -> None:
        journal = InMemoryInvocationJournal()
        source = _PreparedReceiptSource(journal, present=False)
        ids = _Ids()
        outcome = ActionOutcome(
            status=ActionStatus.OBSERVATION,
            code="ACTION_OBSERVED",
            capability_id="urn:cap:run",
            invocation_id="ipc-mut-1",
            observation={"code": "PENDING", "outputs": {}},
        )
        boundary = _GatewayBoundary(outcome)
        gateway = MutationGateway(
            boundary=boundary,
            journal=journal,
            invocation_ids=ids,
            owner_evidence=source,
        )
        from ca_agent_next.runtime import MutationIdentity

        result = gateway.dispatch_mutation(
            identity=MutationIdentity(
                run_id="run-1",
                skill_id="example-skill",
                node_id="mutate",
                stage="operation",
                capability_id="urn:cap:run",
                callable_id="SC.CREATE_SM_CONTEXT",
                binding_dependency_id="mas",
                binding_stable_package_id="urn:owner:openamsm",
                assurance_digest="sha256:assurance",
                catalog_generation=1,
                scope=OwnerScope(
                    supi="imsi-001010000000001",
                    psi=6,
                    session_ref="session-1",
                    session_generation="1",
                ),
                transaction=TransactionIdentity(correlation_id="corr-1"),
                owner=OwnerIdentity(
                    owner_id="openamsm.smf.mas",
                    instance_id="mas-1",
                    build_identity="openamsm-1.6.0+build7",
                    deployment_id="deploy-1",
                ),
            ),
            scope=SCOPE,
            arguments={"psi": 6},
        )
        self.assertTrue(result.parked)
        self.assertEqual(MutationGatewayCode.PARKED, result.code)


class _ParkedGateway:
    """Runner-level gateway double returning a parked result once."""

    def __init__(self, *, invocation_id="orig-1") -> None:
        self.calls: list[dict] = []
        self.invocation_id = invocation_id

    def dispatch_mutation(self, *, identity, scope, arguments):  # noqa: ANN001
        self.calls.append(
            {"identity": identity, "scope": scope, "arguments": dict(arguments)}
        )
        return SimpleNamespace(
            code="MUTATION_PARKED",
            parked=True,
            detail="parked by the Owner",
            outcome=ActionOutcome(
                status=ActionStatus.OBSERVATION,
                code="ACTION_OBSERVED",
                capability_id=identity.capability_id,
                invocation_id="ipc-mut-1",
                observation={"code": "TIMEOUT"},
            ),
            owner_outcome=SimpleNamespace(status="PARKED"),
            journal_entry=SimpleNamespace(original_invocation_id=self.invocation_id),
        )


class RunnerParkedMutationTests(unittest.TestCase):
    def _runner(self, *, gateway=None) -> ProcedureRunner:
        return ProcedureRunner(
            procedure=parse_procedure(MUTATION_PROCEDURE),
            scope=SCOPE,
            boundary=_GatewayBoundary(),
            predicates=_NeverCalled(),
            correlation_id="corr-1",
            mutation_gateway=gateway or _ParkedGateway(),
            mutation_identity=_IdentitySource(),
            max_actions=10,
        )

    def test_parked_mutation_moves_the_run_to_waiting(self) -> None:
        gateway = _ParkedGateway()
        runner = self._runner(gateway=gateway)
        step = runner.advance(runner.initial_cursor())
        self.assertEqual(RunnerStatus.WAITING, step.status)
        self.assertEqual(ProcedureRunnerCode.MUTATION_PARKED, step.code)
        self.assertIsNotNone(step.cursor.parked)
        self.assertIsInstance(step.cursor.parked, ParkedMutation)
        self.assertEqual("orig-1", step.cursor.parked.original_invocation_id)
        # Cursor keeps the ATTEMPTED mutation record and points at the mutation.
        self.assertEqual(
            (("mutate", "operation"),), step.cursor.dispatched_invocations
        )
        self.assertEqual(("mutate", 0), (step.cursor.node_id, step.cursor.stage_index))
        # Exactly one dispatch: parking is not a failure and not a commit.
        self.assertEqual(1, len(gateway.calls))

    def test_reentering_the_parked_cursor_does_not_redispatch(self) -> None:
        gateway = _ParkedGateway()
        runner = self._runner(gateway=gateway)
        step = runner.advance(runner.initial_cursor())
        replay = runner.advance(step.cursor)
        self.assertEqual(RunnerStatus.WAITING, replay.status)
        self.assertEqual(ProcedureRunnerCode.MUTATION_PARKED, replay.code)
        self.assertEqual(1, len(gateway.calls))

    def test_committed_resume_advances_the_same_cursor(self) -> None:
        gateway = _ParkedGateway()
        runner = self._runner(gateway=gateway)
        parked = runner.advance(runner.initial_cursor())
        resumed = runner.resume_parked(
            parked.cursor, owner_outcome_status="COMMITTED"
        )
        self.assertEqual(RunnerStatus.GOAL_PASS, resumed.status)
        self.assertTrue(resumed.stage.passed)
        self.assertIsNone(resumed.cursor.parked)
        self.assertEqual(1, len(gateway.calls))  # no re-dispatch

    def test_not_committed_resume_is_rejected(self) -> None:
        runner = self._runner()
        parked = runner.advance(runner.initial_cursor())
        resumed = runner.resume_parked(
            parked.cursor, owner_outcome_status="NOT_COMMITTED"
        )
        self.assertEqual(RunnerStatus.REJECTED, resumed.status)
        self.assertEqual(
            ProcedureRunnerCode.MUTATION_NOT_COMMITTED, resumed.code
        )

    def test_still_parked_resume_fails_closed_with_its_own_code(self) -> None:
        runner = self._runner()
        parked = runner.advance(runner.initial_cursor())
        resumed = runner.resume_parked(
            parked.cursor, owner_outcome_status="PARKED"
        )
        self.assertEqual(RunnerStatus.FAILED, resumed.status)
        self.assertEqual(
            ProcedureRunnerCode.MUTATION_PARKED_UNRESOLVED, resumed.code
        )
        self.assertEqual(parked.cursor, resumed.cursor)

    def test_resume_requires_a_parked_cursor(self) -> None:
        from ca_agent_next.runtime import ProcedureRunnerError

        runner = self._runner()
        with self.assertRaises(ProcedureRunnerError):
            runner.resume_parked(RunnerCursor(node_id="mutate", stage_index=0),
                                 owner_outcome_status="COMMITTED")

    def test_new_codes_are_in_the_closed_runner_vocabulary(self) -> None:
        for code in (
            ProcedureRunnerCode.MUTATION_PARKED,
            ProcedureRunnerCode.MUTATION_PARKED_UNRESOLVED,
            ProcedureRunnerCode.OBSERVATION_MATERIAL_MISSING,
            ProcedureRunnerCode.OBSERVATION_MATERIAL_INVALID,
        ):
            self.assertIn(code, PROCEDURE_RUNNER_CODES)


if __name__ == "__main__":
    unittest.main()
