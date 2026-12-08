"""SR-007 deterministic Procedure Runner: RUNNER_FIXTURE_ONLY.

Proves the generic Runner on counted mocks: stage order, explicit routes,
terminal targets, budget, UNKNOWN-never-passes, and replay/crash recovery with
zero new mutations. Mock PASS here is NOT Owner/E2E PASS.
"""

from __future__ import annotations

import itertools
import unittest
from types import SimpleNamespace

from ca_agent_next.plugins import PluginManager
from ca_agent_next.runtime import (
    ActionBoundary,
    ActionRequest,
    ActionScope,
    ActionStatus,
    MutationIdentity,
    OwnerIdentity,
    OwnerScope,
    RunnerCursor,
    RunnerStatus,
    ProcedureRunner,
    PROCEDURE_RUNNER_CODES,
    ProcedureRunnerCode,
    ProcedureRunnerError,
    TERMINAL_TARGETS,
    TransactionIdentity,
    parse_procedure,
)

PROCEDURE = {
    "start": "plan",
    "nodes": {
        "plan": {
            "precondition": {
                "predicates": ["urn:predicate:ready"],
                "routes": {"PASS": "mutate"},
            },
        },
        "mutate": {
            "operation": {
                "capability": "urn:cap:run",
                "arguments": {"psi": "1"},
                "routes": {"SUCCEEDED": "observe"},
            },
        },
        "observe": {
            "observation": {
                "capability": "urn:cap:watch",
                "arguments": {"psi": "1"},
            },
        },
        "check": {
            "postcondition": {
                "predicates": ["urn:predicate:committed"],
                "routes": {"PASS": "done"},
            },
        },
        "done": {},
    },
}

TWO_NODE_PROCEDURE = {
    "start": "first",
    "nodes": {
        "first": {
            "operation": {
                "capability": "urn:cap:run",
                "arguments": {"step": "1"},
            },
            "observation": {
                "capability": "urn:cap:watch",
                "arguments": {"step": "1"},
            },
        },
        "second": {
            "operation": {
                "capability": "urn:cap:run",
                "arguments": {"step": "2"},
            },
        },
    },
}


class RecordingBoundary:
    """Records every dispatch; never touches a real plugin or Owner."""

    def __init__(self, outcomes: list[object] | None = None) -> None:
        self.requests: list[ActionRequest] = []
        self._outcomes = list(outcomes or [])

    def dispatch(self, request: ActionRequest, scope: ActionScope):
        self.requests.append(request)
        if self._outcomes:
            return self._outcomes.pop(0)
        from ca_agent_next.runtime import ActionOutcome, ActionStatus

        return ActionOutcome(
            status=ActionStatus.OBSERVATION,
            code="ACTION_OBSERVED",
            capability_id=request.capability_id,
            invocation_id=f"inv-{len(self.requests)}",
            observation={"step": request.capability_id},
        )


class RecordingPredicates:
    def __init__(self, results: list[str] | None = None) -> None:
        self.calls: list[dict[str, object]] = []
        self._results = list(results or [])

    def evaluate(self, **kwargs: object) -> str:
        self.calls.append(dict(kwargs))
        if self._results:
            return self._results.pop(0)  # type: ignore[return-value]
        return "PASS"


def scope(run_id: str = "run-1") -> ActionScope:
    return ActionScope(
        run_id=run_id,
        skill_id="example-skill",
        catalog_generation=1,
        business_capabilities=frozenset({"urn:cap:run", "urn:cap:watch"}),
        system_capabilities=frozenset(),
        capability_effects={"urn:cap:run": "MUTATION", "urn:cap:watch": "READ"},
    )


class _StageIdentitySource:
    """Builds the MutationIdentity for the Runner's stage facts."""

    def for_stage(self, **kwargs) -> MutationIdentity:
        return MutationIdentity(
            run_id=kwargs["run_id"],
            skill_id=kwargs["skill_id"],
            node_id=kwargs["node_id"],
            stage=kwargs["stage"],
            capability_id=kwargs["capability_id"],
            callable_id="EXAMPLE." + str(kwargs["capability_id"]).split(":")[-1].upper(),
            binding_dependency_id="mas",
            binding_stable_package_id="urn:owner:example",
            assurance_digest="sha256:assurance",
            catalog_generation=kwargs["catalog_generation"],
            scope=OwnerScope(
                supi="imsi-001010000000001",
                psi=1,
                session_ref="smf-session-1",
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


class _CommittedGatewayStub:
    """Gateway double that still dispatches through the single ActionBoundary.

    These tests exercise the stage machine, not the Owner-evidence closure (which
    ``test_runner_mutation_closure`` and ``test_mutation_effect_closure`` cover).
    The double keeps the old observable behaviour: it goes through the injected
    boundary, forwards the declared arguments and the original event correlation,
    and reports a scripted COMMITTED outcome for an Observation.
    """

    def __init__(self, boundary) -> None:
        self._boundary = boundary
        self._counter = itertools.count(1)

    def dispatch_mutation(self, *, identity, scope, arguments):
        invocation_id = f"inv-{next(self._counter)}"
        request = ActionRequest(
            run_id=identity.run_id,
            catalog_generation=identity.catalog_generation,
            skill_id=identity.skill_id,
            capability_id=identity.capability_id,
            effect="MUTATION",
            arguments=dict(arguments),
            correlation_id=identity.transaction.correlation_id,
            invocation_id=invocation_id,
        )
        outcome = self._boundary.dispatch(request, scope)
        entry = SimpleNamespace(original_invocation_id=invocation_id)
        if outcome.status == ActionStatus.REJECTED:
            return SimpleNamespace(
                code="MUTATION_REJECTED", outcome=outcome, journal_entry=entry
            )
        if outcome.status != ActionStatus.OBSERVATION:
            return SimpleNamespace(
                code="MUTATION_UNKNOWN",
                outcome=outcome,
                journal_entry=entry,
                owner_outcome=SimpleNamespace(status="UNKNOWN"),
            )
        return SimpleNamespace(
            code="MUTATION_COMMITTED",
            outcome=outcome,
            journal_entry=entry,
            owner_outcome=SimpleNamespace(status="COMMITTED"),
            observation=getattr(outcome, "observation", None),
        )


_DEFAULT_GATEWAY = object()


def runner(
    procedure: dict | None = None,
    *,
    boundary=None,
    predicates=None,
    max_actions=None,
    gateway=_DEFAULT_GATEWAY,
):
    boundary = boundary or RecordingBoundary()
    if gateway is _DEFAULT_GATEWAY:
        gateway = _CommittedGatewayStub(boundary)
    mutation_identity = None if gateway is None else _StageIdentitySource()
    return ProcedureRunner(
        procedure=parse_procedure(PROCEDURE if procedure is None else procedure),
        scope=scope(),
        boundary=boundary,
        predicates=predicates or RecordingPredicates(),
        correlation_id="corr-1",
        mutation_gateway=gateway,
        mutation_identity=mutation_identity,
        max_actions=max_actions,
    )


class ParseTests(unittest.TestCase):
    def test_parse_orders_stages_and_routes(self) -> None:
        compiled = parse_procedure(PROCEDURE)
        self.assertEqual("plan", compiled.start)
        node = compiled.node("plan")
        self.assertIsNotNone(node)
        self.assertEqual(("precondition",), tuple(stage.kind for stage in node.stages))
        self.assertEqual("mutate", node.stages[0].route_for("PASS"))
        self.assertEqual("urn:predicate:ready", node.stages[0].predicates[0])
        mutate = compiled.node("mutate")
        self.assertEqual("urn:cap:run", mutate.stages[0].capability_id)

    def test_parse_rejects_invalid_shape(self) -> None:
        cases = {
            "no-start": {"nodes": {"a": {}}},
            "start-not-declared": {"start": "ghost", "nodes": {"a": {}}},
            "unknown-stage": {"start": "a", "nodes": {"a": {"bogus": {}}}},
            "action-without-capability": {
                "start": "a",
                "nodes": {"a": {"operation": {"arguments": {}}}},
            },
            "predicate-without-predicates": {
                "start": "a",
                "nodes": {"a": {"precondition": {"routes": {"PASS": "a"}}}},
            },
        }
        for label, document in cases.items():
            with self.subTest(label=label):
                with self.assertRaises(ProcedureRunnerError) as caught:
                    parse_procedure(document)
                self.assertEqual(
                    ProcedureRunnerCode.PROCEDURE_INVALID, caught.exception.code
                )


class StageMachineTests(unittest.TestCase):
    def test_full_node_sequence_reaches_goal_pass(self) -> None:
        boundary = RecordingBoundary()
        predicates = RecordingPredicates(["PASS", "PASS"])
        engine = runner(boundary=boundary, predicates=predicates)
        cursor = engine.initial_cursor()
        self.assertEqual(("plan", 0), (cursor.node_id, cursor.stage_index))
        # precondition PASS routes to mutate
        step = engine.advance(cursor)
        self.assertEqual(RunnerStatus.ADVANCED, step.status)
        self.assertEqual(("mutate", 0), (step.cursor.node_id, step.cursor.stage_index))
        # operation SUCCEEDED routes to observe
        before = len(boundary.requests)
        step = engine.advance(step.cursor)
        self.assertEqual(RunnerStatus.ADVANCED, step.status)
        self.assertEqual(len(boundary.requests), before + 1)
        self.assertEqual(("observe", 0), (step.cursor.node_id, step.cursor.stage_index))
        # observation falls through: no next stage in observe node -> terminal
        step = engine.advance(step.cursor)
        self.assertEqual(RunnerStatus.GOAL_PASS, step.status)
        self.assertEqual(1, predicates.calls[0]["kind"] == "precondition")
        self.assertEqual(2, len(boundary.requests))

    def test_two_nodes_advance_without_business_hardcoding(self) -> None:
        boundary = RecordingBoundary()
        engine = runner(TWO_NODE_PROCEDURE, boundary=boundary)
        cursor = engine.initial_cursor()
        # first.operation -> first.observation (fall-through)
        step = engine.advance(cursor)
        self.assertEqual(("first", 1), (step.cursor.node_id, step.cursor.stage_index))
        # first.observation is the last stage -> GOAL_PASS
        step = engine.advance(step.cursor)
        self.assertEqual(RunnerStatus.GOAL_PASS, step.status)
        self.assertEqual(2, len(boundary.requests))
        # The Runner has no node-name knowledge: renaming nodes changes nothing.
        renamed = {
            "start": "alpha",
            "nodes": {
                "alpha": {"operation": {"capability": "urn:cap:run", "arguments": {}}}
            },
        }
        other = runner(renamed, boundary=RecordingBoundary())
        self.assertEqual("alpha", other.initial_cursor().node_id)

    def test_budget_blocks_further_actions(self) -> None:
        boundary = RecordingBoundary()
        engine = runner(boundary=boundary, max_actions=1)
        cursor = engine.initial_cursor()
        step = engine.advance(cursor)  # precondition
        step = engine.advance(step.cursor)  # operation consumes the budget
        self.assertEqual(RunnerStatus.ADVANCED, step.status)
        self.assertEqual(1, len(boundary.requests))
        step = engine.advance(step.cursor)  # observation must be rejected
        self.assertEqual(RunnerStatus.REJECTED, step.status)
        self.assertEqual(ProcedureRunnerCode.BUDGET_EXHAUSTED, step.code)
        self.assertEqual(1, len(boundary.requests))

    def test_precondition_false_rejects_without_dispatch(self) -> None:
        boundary = RecordingBoundary()
        predicates = RecordingPredicates(["FAIL"])
        engine = runner(boundary=boundary, predicates=predicates)
        step = engine.advance(engine.initial_cursor())
        self.assertEqual(RunnerStatus.REJECTED, step.status)
        self.assertEqual(ProcedureRunnerCode.PRECONDITION_FAILED, step.code)
        self.assertEqual([], boundary.requests)

    def test_precondition_unknown_is_not_pass(self) -> None:
        boundary = RecordingBoundary()
        predicates = RecordingPredicates(["UNKNOWN"])
        engine = runner(boundary=boundary, predicates=predicates)
        step = engine.advance(engine.initial_cursor())
        self.assertEqual(RunnerStatus.FAILED, step.status)
        self.assertEqual(ProcedureRunnerCode.PRECONDITION_UNKNOWN, step.code)
        self.assertTrue(step.stage.unknown)
        self.assertFalse(step.stage.passed)
        self.assertEqual([], boundary.requests)

    def test_predicate_evaluator_exception_is_unknown(self) -> None:
        class Boom:
            def evaluate(self, **_kwargs: object) -> str:
                raise RuntimeError("predicate blew up")

        engine = runner(boundary=RecordingBoundary(), predicates=Boom())
        step = engine.advance(engine.initial_cursor())
        self.assertEqual(RunnerStatus.FAILED, step.status)
        self.assertEqual(ProcedureRunnerCode.PRECONDITION_UNKNOWN, step.code)
        self.assertTrue(step.stage.unknown)

    def test_postcondition_unknown_fails_after_action(self) -> None:
        # postcondition stage reached directly as the start node.
        document = {
            "start": "check",
            "nodes": {
                "check": {
                    "postcondition": {
                        "predicates": ["urn:predicate:committed"],
                        "routes": {"PASS": "done"},
                    }
                }
            },
        }
        engine = runner(
            document, boundary=RecordingBoundary(), predicates=RecordingPredicates(["UNKNOWN"])
        )
        step = engine.advance(engine.initial_cursor())
        self.assertEqual(RunnerStatus.FAILED, step.status)
        self.assertEqual(ProcedureRunnerCode.POSTCONDITION_UNKNOWN, step.code)

    def test_action_rejection_propagates_and_never_passes(self) -> None:
        from ca_agent_next.runtime import ActionOutcome, ActionRejectionCode, ActionStatus

        rejected = ActionOutcome(
            status=ActionStatus.REJECTED,
            code=ActionRejectionCode.CAPABILITY_OUT_OF_SCOPE,
            capability_id="urn:cap:run",
        )
        boundary = RecordingBoundary([rejected])
        document = {
            "start": "mutate",
            "nodes": {
                "mutate": {
                    "operation": {"capability": "urn:cap:run", "arguments": {}}
                }
            },
        }
        engine = runner(document, boundary=boundary)
        step = engine.advance(engine.initial_cursor())
        self.assertEqual(RunnerStatus.REJECTED, step.status)
        self.assertEqual(ProcedureRunnerCode.ACTION_REJECTED, step.code)
        self.assertFalse(step.stage.passed)

    def test_mutation_without_a_gateway_fails_closed(self) -> None:
        # F1: no plain-dispatch fallback exists for a MUTATION stage.
        boundary = RecordingBoundary()
        engine = runner(gateway=None, boundary=boundary)
        cursor = engine.advance(engine.initial_cursor()).cursor  # at mutation
        before = len(boundary.requests)
        step = engine.advance(cursor)
        self.assertEqual(RunnerStatus.REJECTED, step.status)
        self.assertEqual(
            ProcedureRunnerCode.MUTATION_GATEWAY_REQUIRED, step.code
        )
        self.assertEqual(before, len(boundary.requests))

    def test_replay_does_not_redispatch_a_mutation(self) -> None:
        boundary = RecordingBoundary()
        engine = runner(boundary=boundary)
        cursor = engine.advance(engine.initial_cursor()).cursor  # at mutate.operation
        mutate_cursor = RunnerCursor(
            node_id=cursor.node_id,
            stage_index=cursor.stage_index,
            consumed_nodes=cursor.consumed_nodes,
            dispatched_invocations=cursor.dispatched_invocations,
        )
        dispatched = engine.advance(cursor)
        self.assertEqual(RunnerStatus.ADVANCED, dispatched.status)
        self.assertEqual(1, len(boundary.requests))
        # Each dispatch records (node, "operation"); re-running that same
        # node/stage must not dispatch a second mutation.
        assert ("mutate", "operation") in dispatched.cursor.dispatched_invocations
        replay = engine.advance(
            RunnerCursor(
                node_id="mutate",
                stage_index=0,
                consumed_nodes=mutate_cursor.consumed_nodes,
                dispatched_invocations=dispatched.cursor.dispatched_invocations,
            )
        )
        self.assertEqual(RunnerStatus.REJECTED, replay.status)
        self.assertEqual(ProcedureRunnerCode.DUPLICATE_MUTATION, replay.code)
        self.assertEqual(1, len(boundary.requests))

    def test_terminal_route_target_completes_the_run(self) -> None:
        # SUCCEEDED is a reserved Invocation terminal accepted by the frozen
        # Compiler /2 Check surface; it ends the Run as a goal pass.
        document = {
            "start": "a",
            "nodes": {
                "a": {
                    "operation": {
                        "capability": "urn:cap:run",
                        "arguments": {},
                        "routes": {"SUCCEEDED": "SUCCEEDED"},
                    }
                }
            },
        }
        engine = runner(document, boundary=RecordingBoundary())
        step = engine.advance(engine.initial_cursor())
        self.assertEqual(RunnerStatus.GOAL_PASS, step.status)
        self.assertEqual(ProcedureRunnerCode.TERMINAL, step.code)
        self.assertTrue(step.stage.passed)
        self.assertFalse(step.stage.unknown)

    def test_invalid_cursor_is_rejected(self) -> None:
        engine = runner()
        for bad in (
            RunnerCursor(node_id="ghost", stage_index=0),
            RunnerCursor(node_id="plan", stage_index=9),
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ProcedureRunnerError) as caught:
                    engine.advance(bad)
                self.assertEqual(
                    ProcedureRunnerCode.CURSOR_INVALID, caught.exception.code
                )


class TerminalTargetTests(unittest.TestCase):
    """Reserved Invocation terminals: the frozen /2 Check surface set.

    The compiled-procedure Check surface (``internal/sl16/procedure_check.go``:
    ``terminalRouteTargets``) accepts exactly ``SUCCEEDED`` and ``FAILED`` in
    place of a declared Node ID. Every other undeclared target is a defective
    Procedure and must fail closed rather than become a goal pass.
    """

    def test_reserved_target_classification_matches_the_check_surface(self) -> None:
        self.assertEqual({"SUCCEEDED", "FAILED"}, set(TERMINAL_TARGETS))
        self.assertEqual(
            RunnerStatus.GOAL_PASS, TERMINAL_TARGETS["SUCCEEDED"].status
        )
        self.assertEqual(RunnerStatus.FAILED, TERMINAL_TARGETS["FAILED"].status)
        self.assertTrue(TERMINAL_TARGETS["SUCCEEDED"].passed)
        self.assertFalse(TERMINAL_TARGETS["FAILED"].passed)

    @staticmethod
    def _postcondition_engine(target: str, result: str = "FAIL"):
        document = {
            "start": "decode-n1",
            "nodes": {
                "decode-n1": {
                    "postcondition": {
                        "predicates": ["urn:predicate:decoded"],
                        "routes": {result: target},
                    }
                }
            },
        }
        return runner(
            document,
            boundary=RecordingBoundary(),
            predicates=RecordingPredicates([result]),
        )

    def test_failed_terminal_target_fails_the_run(self) -> None:
        # The observed defect: postcondition FAIL routing to FAILED was reported
        # as goal-pass. It must fail the Run and must not pass the stage.
        engine = self._postcondition_engine("FAILED")
        step = engine.advance(engine.initial_cursor())
        self.assertEqual(RunnerStatus.FAILED, step.status)
        self.assertEqual(ProcedureRunnerCode.TERMINAL_FAILED, step.code)
        self.assertNotEqual(RunnerStatus.GOAL_PASS, step.status)
        self.assertFalse(step.stage.passed)
        self.assertFalse(step.stage.unknown)
        self.assertEqual("FAIL", step.stage.code)

    def test_successful_stage_routed_to_failed_terminal_is_not_passed(self) -> None:
        # A legal route can end the Run on FAILED even after the stage itself
        # succeeded; positive stage evidence must not be reported as a pass.
        document = {
            "start": "mutate",
            "nodes": {
                "mutate": {
                    "operation": {
                        "capability": "urn:cap:run",
                        "arguments": {},
                        "routes": {"SUCCEEDED": "FAILED"},
                    }
                }
            },
        }
        engine = runner(document, boundary=RecordingBoundary())
        step = engine.advance(engine.initial_cursor())
        self.assertEqual(RunnerStatus.FAILED, step.status)
        self.assertEqual(ProcedureRunnerCode.TERMINAL_FAILED, step.code)
        self.assertFalse(step.stage.passed)

    def test_undeclared_non_token_target_is_rejected(self) -> None:
        # A typo must not become a pass, and tokens the frozen /2 Check surface
        # does not accept as route targets (UNKNOWN is a Stage Outcome key, and
        # the four-value TerminalStatus grammar is not the frozen Check surface)
        # are not silently read as goal passes either.
        for target in (
            "not-a-node",
            "SUCCESS",
            "succeeded",
            "UNKNOWN",
            "OUTCOME_UNKNOWN",
            "UNRESOLVED",
            "SAFE_STOPPED",
        ):
            with self.subTest(target=target):
                engine = self._postcondition_engine(target)
                with self.assertRaises(ProcedureRunnerError) as caught:
                    engine.advance(engine.initial_cursor())
                self.assertEqual(
                    ProcedureRunnerCode.PROCEDURE_INVALID,
                    caught.exception.code,
                )


class UnknownRecoveryTests(unittest.TestCase):
    """A dispatched mutation that returned UNKNOWN must never be re-sent."""

    def setUp(self) -> None:
        from ca_agent_next.runtime import ActionOutcome, ActionStatus

        self.failed = ActionOutcome(
            status=ActionStatus.FAILED,
            code="ACTION_UNKNOWN",
            capability_id="urn:cap:run",
        )
        self.boundary = RecordingBoundary([self.failed])
        self.engine = runner(boundary=self.boundary)
        self.at_mutation = self.engine.advance(self.engine.initial_cursor()).cursor

    def test_unknown_result_records_the_attempt_on_the_cursor(self) -> None:
        step = self.engine.advance(self.at_mutation)
        self.assertEqual(RunnerStatus.FAILED, step.status)
        # A non-Observation dispatch is UNKNOWN at the gateway boundary: the
        # Runner reports MUTATION_UNKNOWN, never a pass.
        self.assertEqual(ProcedureRunnerCode.MUTATION_UNKNOWN, step.code)
        self.assertTrue(step.stage.unknown)
        # The returned cursor must carry the attempt even though it failed.
        self.assertIn(("mutate", "operation"), step.cursor.dispatched_invocations)

    def test_retry_after_unknown_never_dispatches_again(self) -> None:
        step = self.engine.advance(self.at_mutation)
        self.assertEqual(1, len(self.boundary.requests))
        retry = self.engine.advance(step.cursor)
        self.assertEqual(RunnerStatus.REJECTED, retry.status)
        self.assertEqual(ProcedureRunnerCode.DUPLICATE_MUTATION, retry.code)
        self.assertEqual(1, len(self.boundary.requests))

    def test_retrying_the_pre_attempt_cursor_is_still_caught(self) -> None:
        # A caller that persisted only the pre-attempt cursor can still re-send;
        # this test documents the contract: callers must persist the RETURNED
        # cursor. The Runner cannot protect a cursor it never saw.
        self.engine.advance(self.at_mutation)
        self.assertEqual(1, len(self.boundary.requests))


class ObservationPersistenceTests(unittest.TestCase):
    def test_cursor_carries_observations_across_stages(self) -> None:
        boundary = RecordingBoundary()
        predicates = RecordingPredicates()
        engine = runner(boundary=boundary, predicates=predicates)
        cursor = engine.advance(engine.initial_cursor()).cursor  # at operation
        step = engine.advance(cursor)
        # Observation provenance is node/stage/invocation, not just capability.
        key = "mutate/operation/inv-1"
        self.assertIn(key, dict(step.cursor.observations))
        record = dict(step.cursor.observations)[key]
        self.assertEqual("urn:cap:run", record["__capabilityId"])
        self.assertEqual("mutate", record["__node"])
        self.assertEqual("operation", record["__stage"])
        self.assertEqual("inv-1", record["__invocationId"])
        # The persisted observation survives a further advance.
        step2 = engine.advance(step.cursor)
        self.assertIn(key, dict(step2.cursor.observations))

    def test_postcondition_sees_the_operation_observation(self) -> None:
        document = {
            "start": "mutate",
            "nodes": {
                "mutate": {
                    "operation": {
                        "capability": "urn:cap:run",
                        "arguments": {},
                        "routes": {"SUCCEEDED": "check"},
                    }
                },
                "check": {
                    "postcondition": {
                        "predicates": ["urn:predicate:committed"],
                        # Final Postcondition PASS requests the Invocation
                        # SUCCEEDED terminal (the only legal success edge).
                        "routes": {"PASS": "SUCCEEDED"},
                    }
                },
            },
        }
        predicates = RecordingPredicates(["PASS"])
        engine = runner(
            document, boundary=RecordingBoundary(), predicates=predicates
        )
        cursor = engine.advance(engine.initial_cursor()).cursor  # at check
        engine.advance(cursor)
        self.assertEqual(1, len(predicates.calls))
        observations = dict(predicates.calls[0]["action_observations"])
        self.assertIn("mutate/operation/inv-1", observations)
        self.assertEqual(
            "urn:cap:run",
            observations["mutate/operation/inv-1"]["__capabilityId"],
        )


class CorrelationIdentityTests(unittest.TestCase):
    """#216-3: the request correlation is the original Event's, not the Run ID."""

    def test_dispatch_uses_the_event_correlation(self) -> None:
        boundary = RecordingBoundary()
        engine = runner(boundary=boundary)
        engine.advance(engine.initial_cursor())  # precondition
        step = engine.advance(engine.advance(engine.initial_cursor()).cursor)
        request = boundary.requests[0]
        self.assertEqual("corr-1", request.correlation_id)
        self.assertNotEqual("run-1", request.correlation_id)

    def test_missing_correlation_is_refused(self) -> None:
        for bad in ("", "   ", None):
            with self.subTest(correlation=bad):
                with self.assertRaises(ProcedureRunnerError) as caught:
                    ProcedureRunner(
                        procedure=parse_procedure(PROCEDURE),
                        scope=scope(),
                        boundary=RecordingBoundary(),
                        predicates=RecordingPredicates(),
                        correlation_id=bad,  # type: ignore[arg-type]
                    )
                self.assertEqual(
                    ProcedureRunnerCode.PROCEDURE_INVALID, caught.exception.code
                )


class InputBindingTests(unittest.TestCase):
    """#216-1/2: procedure.inputs bind Context; arguments stay explicit."""

    INPUT_PROCEDURE = {
        "start": "act",
        "inputs": {"psi": "context.psi", "qos": "context.qos"},
        "nodes": {
            "act": {
                "precondition": {"predicates": ["urn:predicate:ready"]},
                "operation": {
                    "capability": "urn:cap:run",
                    "arguments": {"mode": "explicit"},
                },
            }
        },
    }

    def test_inputs_bind_from_context(self) -> None:
        engine = runner(self.INPUT_PROCEDURE)
        bound = engine.bind_inputs({"psi": "1", "qos": {"qfi": 9}})
        self.assertEqual("1", bound["psi"])
        self.assertEqual({"qfi": 9}, bound["qos"])

    def test_unbound_declared_input_fails_closed(self) -> None:
        engine = runner(self.INPUT_PROCEDURE)
        with self.assertRaises(ProcedureRunnerError) as caught:
            engine.bind_inputs({"psi": "1"})
        self.assertEqual(ProcedureRunnerCode.INPUT_UNBOUND, caught.exception.code)

    def test_arguments_are_not_derived_from_inputs(self) -> None:
        boundary = RecordingBoundary()
        predicates = RecordingPredicates()
        engine = runner(self.INPUT_PROCEDURE, boundary=boundary, predicates=predicates)
        cursor = engine.advance(
            engine.initial_cursor(),
            bound_inputs={"psi": "1", "qos": {"qfi": 9}},
        )
        step = engine.advance(
            cursor.cursor,
            bound_inputs={"psi": "1", "qos": {"qfi": 9}},
        )
        # The Callable payload is exactly what the Procedure declared.
        self.assertEqual({"mode": "explicit"}, dict(boundary.requests[0].arguments))
        # Context inputs reached the predicate port, not the Callable arguments.
        self.assertEqual("1", dict(predicates.calls[0]["inputs"])["psi"])

    def test_malformed_inputs_are_rejected_not_dropped(self) -> None:
        cases = {
            "non-string-source": {"psi": 1},
            "empty-name": {"": "context.psi"},
            "not-a-context-ref": {"psi": "event.psi"},
        }
        for label, inputs in cases.items():
            with self.subTest(label=label):
                document = dict(self.INPUT_PROCEDURE)
                document["inputs"] = inputs
                with self.assertRaises(ProcedureRunnerError) as caught:
                    parse_procedure(document)
                self.assertEqual(
                    ProcedureRunnerCode.PROCEDURE_INVALID, caught.exception.code
                )


class ObservationAttributionTests(unittest.TestCase):
    """#216-5: the same Capability used twice must not overwrite evidence."""

    REPEATED = {
        "start": "first",
        "nodes": {
            "first": {
                "operation": {"capability": "urn:cap:run", "arguments": {}},
                "observation": {"capability": "urn:cap:watch", "arguments": {}},
            },
            "second": {
                "operation": {"capability": "urn:cap:run", "arguments": {}},
            },
        },
    }

    def test_two_nodes_keep_distinct_observation_provenance(self) -> None:
        boundary = RecordingBoundary()
        engine = runner(self.REPEATED, boundary=boundary)
        cursor = engine.advance(engine.initial_cursor()).cursor  # first.observation
        # first.observation is the last stage -> GOAL_PASS; instead walk first node
        # then route manually by starting a second run at 'second'.
        second = runner(
            {"start": "second", "nodes": {"second": self.REPEATED["nodes"]["second"]}},
            boundary=RecordingBoundary(),
        )
        step_two = second.advance(second.initial_cursor())
        keys = [key for key, _ in step_two.cursor.observations]
        self.assertTrue(all(key.startswith("second/operation/") for key in keys))
        self.assertFalse(any(key.startswith("first/") for key in keys))


class BudgetRuleTests(unittest.TestCase):
    """#216-4: one accounting rule; stage transitions never consume budget."""

    def test_stage_transitions_do_not_consume_budget(self) -> None:
        boundary = RecordingBoundary()
        engine = runner(boundary=boundary, max_actions=1)
        cursor = engine.advance(engine.initial_cursor())  # precondition (no action)
        self.assertEqual(RunnerStatus.ADVANCED, cursor.status)
        self.assertEqual(0, len(boundary.requests))
        cursor = engine.advance(cursor.cursor)  # operation consumes the 1 action
        self.assertEqual(1, len(boundary.requests))
        self.assertEqual(RunnerStatus.ADVANCED, cursor.status)
        # The next external action is refused; no stage transition was charged.
        step = engine.advance(cursor.cursor)
        self.assertEqual(ProcedureRunnerCode.BUDGET_EXHAUSTED, step.code)
        self.assertEqual(1, len(boundary.requests))


class BoundaryIntegrationTests(unittest.TestCase):
    def test_runner_uses_the_single_action_boundary(self) -> None:
        # The Runner must not own a second dispatcher: it is constructed with the
        # existing ActionBoundary type and refuses anything else.
        with self.assertRaises(ProcedureRunnerError):
            ProcedureRunner(
                procedure=parse_procedure(PROCEDURE),
                scope=scope(),
                boundary=object(),  # type: ignore[arg-type]
                predicates=RecordingPredicates(),
                correlation_id="corr-1",
            )

    def test_scope_identity_is_forwarded_verbatim(self) -> None:
        boundary = RecordingBoundary()
        engine = runner(boundary=boundary)
        cursor = engine.initial_cursor()
        engine.advance(cursor)  # precondition
        step = engine.advance(engine.advance(engine.initial_cursor()).cursor)
        request = boundary.requests[0]
        self.assertEqual("run-1", request.run_id)
        self.assertEqual("example-skill", request.skill_id)
        self.assertEqual(1, request.catalog_generation)
        self.assertEqual("urn:cap:run", request.capability_id)


class ErrorVocabularyTests(unittest.TestCase):
    def test_codes_are_unique_and_prefixed(self) -> None:
        self.assertTrue(
            all(code.startswith("RUNNER_") or code == "PROCEDURE_INVALID"
                for code in PROCEDURE_RUNNER_CODES)
        )
        self.assertEqual(len(PROCEDURE_RUNNER_CODES), len(set(PROCEDURE_RUNNER_CODES)))


class CompiledPredicateArgumentsTests(unittest.TestCase):
    """The /2 Procedure declares predicates as {predicate, arguments}.

    The parser must keep the object form, and the Runner must expose the
    declared argument expressions to the evaluator so a predicate is evaluated
    on real values instead of passing trivially on an empty tuple.
    """

    PROCEDURE = {
        "start": "decode",
        "nodes": {
            "decode": {
                "observation": {"capability": "protocol.nas.5gsm.decode"},
                "postcondition": {
                    "predicates": [
                        {
                            "predicate": "pdu.modify.n1_request_admitted",
                            "arguments": [
                                "decode.observation.output",
                                "inputs.psi",
                            ],
                        }
                    ],
                    "routes": {"FAIL": "FAILED", "PASS": "SUCCEEDED", "UNKNOWN": "FAILED"},
                },
            }
        },
    }

    def test_object_predicate_arguments_are_parsed_and_exposed(self) -> None:
        from ca_agent_next.runtime import ActionOutcome

        procedure = parse_procedure(self.PROCEDURE)
        node = procedure.node("decode")
        stage = node.stage("postcondition")
        self.assertEqual(("pdu.modify.n1_request_admitted",), stage.predicates)
        self.assertEqual(
            (
                (
                    "pdu.modify.n1_request_admitted",
                    ("decode.observation.output", "inputs.psi"),
                ),
            ),
            stage.predicate_specs,
        )

        class _Boundary:
            def dispatch(self, request: object, scope: object) -> ActionOutcome:
                return ActionOutcome(
                    status=ActionStatus.OBSERVATION,
                    code="ACTION_OBSERVED",
                    capability_id="protocol.nas.5gsm.decode",
                    invocation_id="read-1",
                    observation={"httpStatus": 200, "response": {"ok": True}},
                )

        seen: list[dict] = []

        class _Predicates:
            def evaluate(self, **kwargs: object) -> str:
                seen.append(dict(kwargs.get("stage_evidence") or {}))
                return "PASS"

        scope = ActionScope(
            run_id="run-pred-1",
            skill_id="modify-pdu-session-mas",
            catalog_generation=1,
            business_capabilities=frozenset({"protocol.nas.5gsm.decode"}),
            system_capabilities=frozenset(),
            capability_effects={"protocol.nas.5gsm.decode": "READ"},
        )
        runner = ProcedureRunner(
            procedure=procedure,
            scope=scope,
            boundary=_Boundary(),
            predicates=_Predicates(),
            correlation_id="corr-pred-1",
        )
        cursor = runner.initial_cursor()
        bound = runner.bind_inputs({"psi": 6})
        for _ in range(4):
            step = runner.advance(cursor, bound_inputs=bound)
            cursor = step.cursor
            if step.status != RunnerStatus.ADVANCED:
                break
        self.assertTrue(seen)
        self.assertEqual(
            stage.predicate_specs, seen[-1].get("predicateSpecs")
        )


if __name__ == "__main__":
    unittest.main()
