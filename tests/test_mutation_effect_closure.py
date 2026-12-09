"""SR-007 / issue #214: Effect enforcement and original-invocation closure.

Independent review findings F1/F2/F4 closed at the code level:

* a MUTATION stage cannot bypass the Mutation Gateway (F1);
* the requested stage Effect must match the validated Assurance binding Effect,
  in both directions, before any Plugin IPC (F2);
* the journaled original invocation id is the id the dispatch carries, and a
  provider-shaped Owner response for that exact id reaches the real receipt
  matcher (F4).

Mock counts only. No real Provider/Owner dispatch; Real 5GC E2E stays NOT_RUN.
"""

from __future__ import annotations

import itertools
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ca_agent_next.plugins import PluginManager  # noqa: E402
from ca_agent_next.runtime import (  # noqa: E402
    ActionBoundary,
    ActionOutcome,
    ActionRejectionCode,
    ActionRequest,
    ActionScope,
    ActionStatus,
    InMemoryInvocationJournal,
    MutationGateway,
    MutationGatewayCode,
    MutationIdentity,
    OwnerIdentity,
    OwnerScope,
    ProcedureRunner,
    ProcedureRunnerCode,
    ProviderOwnerEvidenceSource,
    RunnerStatus,
    TransactionIdentity,
    parse_procedure,
)

OWNER = OwnerIdentity(
    owner_id="openamsm.smf.mas",
    instance_id="mas-1",
    build_identity="openamsm-1.6.0+build7",
    deployment_id="deploy-1",
)
OWNER_SCOPE = OwnerScope(
    supi="imsi-001010000000001",
    psi=1,
    session_ref="smf-session-1",
    session_generation="2",
)
CAPABILITY = "urn:cap:run"
READ_CAPABILITY = "urn:cap:watch"


def scope_for(effect: str) -> ActionScope:
    return ActionScope(
        run_id="run-1",
        skill_id="example-skill",
        catalog_generation=1,
        business_capabilities=frozenset({CAPABILITY, READ_CAPABILITY}),
        system_capabilities=frozenset(),
        capability_effects={CAPABILITY: effect, READ_CAPABILITY: "READ"},
    )


def request_for(
    effect: str,
    *,
    capability_id: str = CAPABILITY,
    invocation_id: str | None = None,
) -> ActionRequest:
    return ActionRequest(
        run_id="run-1",
        catalog_generation=1,
        skill_id="example-skill",
        capability_id=capability_id,
        effect=effect,
        arguments={"psi": "1"},
        correlation_id="corr-1",
        invocation_id=invocation_id,
    )


def mutation_identity(**overrides) -> MutationIdentity:
    base = dict(
        run_id="run-1",
        skill_id="example-skill",
        node_id="mutate",
        stage="operation",
        capability_id=CAPABILITY,
        callable_id="UPN.MODIFY_QOS_DELTA",
        binding_dependency_id="mas",
        binding_stable_package_id="urn:owner:openamsm",
        assurance_digest="sha256:assurance",
        catalog_generation=1,
        scope=OWNER_SCOPE,
        transaction=TransactionIdentity(correlation_id="corr-1"),
        owner=OWNER,
    )
    base.update(overrides)
    return MutationIdentity(**base)


class SequenceIds:
    def __init__(self, prefix: str = "orig") -> None:
        self._counter = itertools.count(1)
        self._prefix = prefix

    def allocate(self) -> str:
        return f"{self._prefix}-{next(self._counter)}"


class CapturingBoundary:
    """Records the dispatched ActionRequest; returns a scripted Observation."""

    def __init__(self) -> None:
        self.calls: list[ActionRequest] = []

    def dispatch(self, request: ActionRequest, scope: ActionScope) -> ActionOutcome:
        self.calls.append(request)
        return ActionOutcome(
            status=ActionStatus.OBSERVATION,
            code="ACTION_OBSERVED",
            capability_id=request.capability_id,
            invocation_id=request.invocation_id,
            observation={"ok": True},
        )


class _NeverCalled:
    def evaluate(self, **_kwargs) -> str:
        raise AssertionError("predicate evaluator must not be called here")


class BoundaryEffectEnforcementTests(unittest.TestCase):
    """F2: the boundary rejects a stage/Effect disagreement in both directions."""

    def setUp(self) -> None:
        self.boundary = ActionBoundary(
            PluginManager(None),
            plugin_id="example-plugin",
            capability_bindings={CAPABILITY: "UPN.MODIFY_QOS_DELTA"},
        )

    def test_operation_effect_against_a_read_binding_is_rejected(self) -> None:
        outcome = self.boundary.dispatch(
            request_for("MUTATION"), scope_for("READ")
        )
        self.assertEqual(ActionStatus.REJECTED, outcome.status)
        self.assertEqual(ActionRejectionCode.EFFECT_MISMATCH, outcome.code)

    def test_observation_effect_against_a_mutation_binding_is_rejected(self) -> None:
        outcome = self.boundary.dispatch(request_for("READ"), scope_for("MUTATION"))
        self.assertEqual(ActionStatus.REJECTED, outcome.status)
        self.assertEqual(ActionRejectionCode.EFFECT_MISMATCH, outcome.code)

    def test_effect_mismatch_is_rejected_before_provider_readiness(self) -> None:
        # The manager above has no READY plugin: if the Effect check ran after the
        # readiness check this would be ACTION_PROVIDER_NOT_READY instead.
        outcome = self.boundary.dispatch(
            request_for("MUTATION"), scope_for("READ")
        )
        self.assertNotEqual(
            ActionRejectionCode.PROVIDER_NOT_READY, outcome.code
        )
        self.assertIsNone(outcome.invocation_id)
        self.assertIsNone(outcome.observation)

    def test_unknown_request_effect_is_rejected(self) -> None:
        outcome = self.boundary.dispatch(request_for("WRITE"), scope_for("MUTATION"))
        self.assertEqual(ActionRejectionCode.REQUEST_INVALID, outcome.code)


class ScopeEffectValidationTests(unittest.TestCase):
    """F2: a Scope cannot silently drop or mislabel a Capability Effect."""

    def test_missing_effect_for_an_authorized_capability_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            ActionScope(
                run_id="run-1",
                skill_id="example-skill",
                catalog_generation=1,
                business_capabilities=frozenset({CAPABILITY}),
                system_capabilities=frozenset(),
                capability_effects={},
            )

    def test_effect_for_an_unauthorized_capability_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            ActionScope(
                run_id="run-1",
                skill_id="example-skill",
                catalog_generation=1,
                business_capabilities=frozenset({CAPABILITY}),
                system_capabilities=frozenset(),
                capability_effects={CAPABILITY: "MUTATION", "urn:not:in:scope": "READ"},
            )

    def test_unknown_effect_value_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            ActionScope(
                run_id="run-1",
                skill_id="example-skill",
                catalog_generation=1,
                business_capabilities=frozenset({CAPABILITY}),
                system_capabilities=frozenset(),
                capability_effects={CAPABILITY: "WRITE"},
            )


def _mutation_procedure() -> dict:
    return {
        "start": "mutate",
        "nodes": {
            "mutate": {
                "operation": {"capability": CAPABILITY, "arguments": {"psi": "1"}},
            }
        },
    }


def _read_procedure() -> dict:
    return {
        "start": "watch",
        "nodes": {
            "watch": {
                "observation": {
                    "capability": READ_CAPABILITY,
                    "arguments": {"psi": "1"},
                },
            }
        },
    }


class RunnerEffectClosureTests(unittest.TestCase):
    def test_mutation_stage_bound_to_a_read_effect_fails_closed(self) -> None:
        """F2(b): a READ binding can never be journaled as a mutation."""
        boundary = CapturingBoundary()
        journal = InMemoryInvocationJournal()
        gateway = MutationGateway(
            boundary=boundary, journal=journal, invocation_ids=SequenceIds()
        )
        runner = ProcedureRunner(
            procedure=parse_procedure(_mutation_procedure()),
            scope=scope_for("READ"),
            boundary=boundary,
            predicates=_NeverCalled(),
            correlation_id="corr-1",
            mutation_gateway=gateway,
            mutation_identity=_IdentitySource(),
            max_actions=10,
        )
        step = runner.advance(runner.initial_cursor())
        self.assertEqual(RunnerStatus.FAILED, step.status)
        self.assertFalse(step.stage.passed)
        self.assertEqual([], boundary.calls)
        self.assertIsNone(journal.lookup("orig-1"))

    def test_read_stage_never_creates_a_journal_entry(self) -> None:
        boundary = CapturingBoundary()
        journal = InMemoryInvocationJournal()
        gateway = MutationGateway(
            boundary=boundary, journal=journal, invocation_ids=SequenceIds()
        )
        runner = ProcedureRunner(
            procedure=parse_procedure(_read_procedure()),
            scope=scope_for("MUTATION"),
            boundary=boundary,
            predicates=_NeverCalled(),
            correlation_id="corr-1",
            mutation_gateway=gateway,
            mutation_identity=_IdentitySource(),
            max_actions=10,
        )
        step = runner.advance(runner.initial_cursor())
        self.assertEqual(RunnerStatus.GOAL_PASS, step.status)
        self.assertEqual(1, len(boundary.calls))
        self.assertEqual("READ", boundary.calls[0].effect)
        self.assertIsNone(journal.lookup("orig-1"))

    def test_mutation_stage_without_a_gateway_fails_closed(self) -> None:
        """F1: no plain-dispatch fallback for a MUTATION stage."""
        boundary = CapturingBoundary()
        runner = ProcedureRunner(
            procedure=parse_procedure(_mutation_procedure()),
            scope=scope_for("MUTATION"),
            boundary=boundary,
            predicates=_NeverCalled(),
            correlation_id="corr-1",
            max_actions=10,
        )
        step = runner.advance(runner.initial_cursor())
        self.assertEqual(RunnerStatus.REJECTED, step.status)
        self.assertEqual(
            ProcedureRunnerCode.MUTATION_GATEWAY_REQUIRED, step.code
        )
        self.assertEqual([], boundary.calls)


class _IdentitySource:
    def for_stage(self, **kwargs) -> MutationIdentity:
        return mutation_identity(
            run_id=kwargs["run_id"],
            skill_id=kwargs["skill_id"],
            node_id=kwargs["node_id"],
            stage=kwargs["stage"],
            capability_id=kwargs["capability_id"],
            catalog_generation=kwargs["catalog_generation"],
            transaction=TransactionIdentity(correlation_id=kwargs["correlation_id"]),
        )


def _provider_receipt(
    original_invocation_id: str,
    *,
    callable_id: str = "UPN.MODIFY_QOS_DELTA",
    state: str = "COMMITTED",
    schema_version: str = "openamsm.mas-mutation-receipt/v1",
) -> dict:
    return {
        "schemaVersion": schema_version,
        "receiptId": "receipt-" + original_invocation_id,
        "phase": "TERMINAL",
        "state": state,
        "owner": dict(OWNER.as_mapping()),
        "originalInvocationId": original_invocation_id,
        "operation": {
            "callable": callable_id,
            "mas": "smf",
            "op": "modify_qos",
            "stepId": "s1",
            "effect": "MUTATION",
        },
        "scope": dict(OWNER_SCOPE.as_mapping()),
        "transaction": {"correlationId": "corr-1"},
        "resultDigest": "sha256:result",
    }


def _provider_response(
    original_invocation_id: str,
    *,
    state: str = "COMMITTED",
    commit_state: str | None = None,
    schema_version: str = "openamsm.mas-mutation-receipt/v1",
    callable_id: str = "UPN.MODIFY_QOS_DELTA",
) -> dict:
    response: dict = {
        "observation": {
            "receipt": _provider_receipt(
                original_invocation_id,
                callable_id=callable_id,
                state=state,
                schema_version=schema_version,
            )
        }
    }
    if commit_state is not None:
        response["commit"] = {
            "originalInvocationId": original_invocation_id,
            "commitState": commit_state,
        }
    return response


class _ProviderResponseClient:
    """Test double for the future Provider client port (no transport)."""

    def __init__(self, responses: dict[str, object]) -> None:
        self._responses = dict(responses)

    def fetch_response(self, original_invocation_id: str) -> object:
        return self._responses.get(original_invocation_id)


class InvocationClosureTests(unittest.TestCase):
    """F4: the journaled original id reaches Owner evidence and matches."""

    def _gateway(self, boundary: CapturingBoundary, journal, responses):
        return MutationGateway(
            boundary=boundary,
            journal=journal,
            invocation_ids=SequenceIds(),
            owner_evidence=ProviderOwnerEvidenceSource(
                _ProviderResponseClient(responses)
            ),
        )

    def test_original_invocation_id_is_dispatched_and_receipt_matches(self) -> None:
        boundary = CapturingBoundary()
        journal = InMemoryInvocationJournal()
        gateway = self._gateway(
            boundary,
            journal,
            {"orig-1": _provider_response("orig-1", commit_state="COMMITTED")},
        )
        result = gateway.dispatch_mutation(
            identity=mutation_identity(), scope=scope_for("MUTATION"), arguments={}
        )
        self.assertEqual(MutationGatewayCode.COMMITTED, result.code)
        self.assertTrue(result.committed)
        # The dispatch carried the SAME id the journal recorded and the receipt
        # matched, not a random Provider-invented one.
        self.assertEqual("orig-1", result.journal_entry.original_invocation_id)
        self.assertEqual("orig-1", boundary.calls[0].invocation_id)
        self.assertEqual("orig-1", result.owner_outcome.original_invocation_id)

    def test_receipt_for_a_different_invocation_stays_unknown(self) -> None:
        boundary = CapturingBoundary()
        journal = InMemoryInvocationJournal()
        gateway = self._gateway(
            boundary,
            journal,
            {"orig-1": _provider_response("orig-OTHER", commit_state="COMMITTED")},
        )
        result = gateway.dispatch_mutation(
            identity=mutation_identity(), scope=scope_for("MUTATION"), arguments={}
        )
        self.assertEqual(MutationGatewayCode.UNKNOWN, result.code)
        self.assertFalse(result.committed)

    def test_malformed_schema_version_stays_unknown(self) -> None:
        boundary = CapturingBoundary()
        journal = InMemoryInvocationJournal()
        gateway = self._gateway(
            boundary,
            journal,
            {
                "orig-1": _provider_response(
                    "orig-1",
                    commit_state="COMMITTED",
                    schema_version="openamsm.mas-mutation-receipt/v2",
                )
            },
        )
        result = gateway.dispatch_mutation(
            identity=mutation_identity(), scope=scope_for("MUTATION"), arguments={}
        )
        self.assertEqual(MutationGatewayCode.UNKNOWN, result.code)
        self.assertFalse(result.committed)


if __name__ == "__main__":
    unittest.main()
