"""Round-5 release seams: argument binder, dynamic observation material, identity.

These are the minimal Host features the formal release Procedure needs:
* the compiled argument expressions (`inputs.*`, `<node>.operation.output.*`)
  are resolved against the real Run state and Host-private arguments are
  injected by the composition root (never by the Skill/model/caller);
* an observation READ may receive Host-owned bytes derived from a previous
  Owner output (the N2 release command);
* the composition root can supply the per-mutation identity whose transaction
  correlation is the Owner-observable value (one value per mutation).
"""
from __future__ import annotations

import unittest

from ca_agent_next.runtime import (
    ActionScope,
    ActionStatus,
    DemoOwnerContext,
    OwnerIdentity,
    OwnerScope,
    ProcedureRunner,
    RunnerStatus,
    parse_procedure,
)


class _RecordingBoundary:
    def __init__(self, status=ActionStatus.OBSERVATION):
        self.requests = []
        self.status = status

    def dispatch(self, request, scope):
        from ca_agent_next.runtime import ActionOutcome

        self.requests.append(request)
        return ActionOutcome(
            status=self.status,
            code="ACTION_OBSERVED" if self.status == ActionStatus.OBSERVATION
            else "ACTION_COMMITTED",
            capability_id=request.capability_id,
            invocation_id=request.invocation_id or "inv-1",
            observation={"httpStatus": 200, "response": {"outputs": {}}},
        )


class _Predicates:
    def evaluate(self, **kwargs):
        return "PASS"


def _procedure(nodes: dict, start: str):
    return parse_procedure({"start": start, "nodes": nodes})


def _scope(capabilities: dict[str, str]):
    return ActionScope(
        run_id="run-seam-1",
        skill_id="release-pdu-session-mas",
        catalog_generation=1,
        business_capabilities=frozenset(capabilities),
        system_capabilities=frozenset(),
        capability_effects=dict(capabilities),
    )


class ArgumentBinderTests(unittest.TestCase):
    def test_binder_resolves_compiled_expressions_and_injects_private_arguments(self):
        seen = {}

        def binder(arguments, bound_inputs, observations):
            resolved = dict(arguments)
            for name, value in list(resolved.items()):
                if value == "inputs.psi":
                    resolved[name] = bound_inputs["psi"]
            resolved["release_txn"] = "hostrel-test"
            seen["bound"] = dict(bound_inputs)
            return resolved

        procedure = _procedure(
            {
                "decode": {
                    "observation": {
                        "capability": "protocol.nas.5gsm.decode",
                        "arguments": {"probe": "inputs.psi", "mode": "build"},
                        "routes": {"FAILED": "FAILED"},
                    },
                },
            },
            "decode",
        )
        procedure = parse_procedure({
            "start": "decode",
            "inputs": {"psi": "context.request.psi"},
            "nodes": {
                "decode": {
                    "observation": {
                        "capability": "protocol.nas.5gsm.decode",
                        "arguments": {"probe": "inputs.psi", "mode": "build"},
                        "routes": {"FAILED": "FAILED"},
                    },
                },
            },
        })
        boundary = _RecordingBoundary(ActionStatus.OBSERVATION)
        runner = ProcedureRunner(
            procedure=procedure,
            scope=_scope({"protocol.nas.5gsm.decode": "READ"}),
            boundary=boundary,
            predicates=_Predicates(),
            correlation_id="corr",
            argument_binder=binder,
        )
        bound = runner.bind_inputs({"request.psi": 6})
        runner.advance(runner.initial_cursor(), bound_inputs=bound)
        request = boundary.requests[0]
        self.assertEqual(6, request.arguments["probe"])
        self.assertEqual("hostrel-test", request.arguments["release_txn"])
        self.assertEqual("build", request.arguments["mode"])

    def test_without_a_binder_compiled_arguments_stay_literal(self):
        procedure = _procedure(
            {
                "decode": {
                    "observation": {
                        "capability": "protocol.nas.5gsm.decode",
                        "arguments": {"probe": "inputs.psi"},
                        "routes": {"FAILED": "FAILED"},
                    },
                },
            },
            "decode",
        )
        procedure = parse_procedure({
            "start": "decode",
            "inputs": {"psi": "context.request.psi"},
            "nodes": {
                "decode": {
                    "observation": {
                        "capability": "protocol.nas.5gsm.decode",
                        "arguments": {"probe": "inputs.psi"},
                        "routes": {"FAILED": "FAILED"},
                    },
                },
            },
        })
        boundary = _RecordingBoundary(ActionStatus.OBSERVATION)
        runner = ProcedureRunner(
            procedure=procedure,
            scope=_scope({"protocol.nas.5gsm.decode": "READ"}),
            boundary=boundary,
            predicates=_Predicates(),
            correlation_id="corr",
        )
        bound = runner.bind_inputs({"request.psi": 6})
        runner.advance(runner.initial_cursor(), bound_inputs=bound)
        self.assertEqual("inputs.psi", boundary.requests[0].arguments["probe"])


class DynamicObservationMaterialTests(unittest.TestCase):
    def test_observation_material_may_be_derived_from_prior_observations(self):
        calls = []

        def material(observations):
            calls.append(dict(observations))
            return {"n1Message": b"\x2e\x06\x01\xd1"}

        procedure = _procedure(
            {
                "decode": {
                    "observation": {"capability": "protocol.nas.5gsm.decode"},
                },
            },
            "decode",
        )
        boundary = _RecordingBoundary(ActionStatus.OBSERVATION)
        runner = ProcedureRunner(
            procedure=procedure,
            scope=_scope({"protocol.nas.5gsm.decode": "READ"}),
            boundary=boundary,
            predicates=_Predicates(),
            correlation_id="corr",
            observation_materials={"protocol.nas.5gsm.decode": material},
        )
        runner.advance(runner.initial_cursor(), bound_inputs={})
        request = boundary.requests[0]
        self.assertEqual(
            {"n1Message": b"\x2e\x06\x01\xd1"}, dict(request.artifact_inputs)
        )
        self.assertTrue(calls)

    def test_dynamic_material_must_return_slot_bytes(self):
        procedure = _procedure(
            {
                "decode": {
                    "observation": {"capability": "protocol.nas.5gsm.decode"},
                },
            },
            "decode",
        )
        runner = ProcedureRunner(
            procedure=procedure,
            scope=_scope({"protocol.nas.5gsm.decode": "READ"}),
            boundary=_RecordingBoundary(ActionStatus.OBSERVATION),
            predicates=_Predicates(),
            correlation_id="corr",
            observation_materials={
                "protocol.nas.5gsm.decode": lambda observations: {}
            },
        )
        with self.assertRaises(Exception):
            runner.advance(runner.initial_cursor(), bound_inputs={})


class MutationIdentitySeamTests(unittest.TestCase):
    def test_custom_mutation_identity_controls_the_journal_transaction(self):
        from ca_agent_next.runtime import (
            InMemoryInvocationJournal,
            MutationIdentity,
            assemble_demo_path,
            TransactionIdentity,
        )

        context = DemoOwnerContext(
            owner=OwnerIdentity(
                owner_id="openamsm.smf.mas",
                instance_id="urn:openamsm:owner-instance:smf-local-wsl",
                build_identity="sha256:" + "0" * 64,
                deployment_id="urn:connectionagent:deployment:ac-lab",
            ),
            scope=OwnerScope(
                supi="imsi-999700000000001",
                psi=6,
                session_ref="release-session",
                session_generation="1",
                sm_context_ref="1",
            ),
            binding_dependency_id="mas",
            binding_stable_package_id="urn:openamsm:mas:tool-contracts",
            assurance_digest="sha256:" + "0" * 64,
            callable_by_capability={
                "mas.ssm.n1.release.build": "SSM.BUILD_RELEASE_COMMAND",
            },
        )

        class _Identity:
            def for_stage(self, **facts):
                return MutationIdentity(
                    run_id=facts["run_id"],
                    skill_id=facts["skill_id"],
                    node_id=facts["node_id"],
                    stage=facts["stage"],
                    capability_id=facts["capability_id"],
                    callable_id="SSM.BUILD_RELEASE_COMMAND",
                    binding_dependency_id="mas",
                    binding_stable_package_id="urn:openamsm:mas:tool-contracts",
                    assurance_digest="sha256:" + "0" * 64,
                    catalog_generation=1,
                    scope=context.scope,
                    transaction=TransactionIdentity(
                        correlation_id="owner-observable-correlation"
                    ),
                    owner=context.owner,
                )

        procedure_document = {
            "start": "build",
            "nodes": {
                "build": {
                    "operation": {
                        "capability": "mas.ssm.n1.release.build",
                        "arguments": {},
                        "routes": {"FAILED": "FAILED"},
                    },
                },
            },
        }
        journal = InMemoryInvocationJournal()
        composition = assemble_demo_path(
            boundary=_RecordingBoundary(ActionStatus.OBSERVATION),
            scope=_scope({"mas.ssm.n1.release.build": "MUTATION"}),
            procedure_document=procedure_document,
            owner_context=context,
            correlation_id="run-correlation",
            predicates=_Predicates(),
            journal=journal,
            mutation_identity=_Identity(),
        )
        runner = composition.runner
        runner.advance(runner.initial_cursor(), bound_inputs={})
        entries = list(getattr(journal, '_entries').values())
        self.assertEqual(1, len(entries))
        self.assertEqual(
            "owner-observable-correlation",
            entries[0].transaction.correlation_id,
        )


if __name__ == "__main__":
    unittest.main()
