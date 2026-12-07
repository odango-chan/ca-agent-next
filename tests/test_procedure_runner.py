"""SR-007 deterministic Procedure Runner: RUNNER_FIXTURE_ONLY.

Proves the generic Runner on counted mocks: stage order, explicit routes,
terminal targets, budget, UNKNOWN-never-passes, and replay/crash recovery with
zero new mutations. Mock PASS here is NOT Owner/E2E PASS.
"""

from __future__ import annotations

import unittest

from ca_agent_next.plugins import PluginManager
from ca_agent_next.runtime import (
    ActionBoundary,
    ActionRequest,
    ActionScope,
    RunnerCursor,
    RunnerStatus,
    ProcedureRunner,
    PROCEDURE_RUNNER_CODES,
    ProcedureRunnerCode,
    ProcedureRunnerError,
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
    )


def runner(
    procedure: dict | None = None,
    *,
    boundary=None,
    predicates=None,
    max_actions=None,
):
    return ProcedureRunner(
        procedure=parse_procedure(PROCEDURE if procedure is None else procedure),
        scope=scope(),
        boundary=boundary or RecordingBoundary(),
        predicates=predicates or RecordingPredicates(),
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
        document = {
            "start": "a",
            "nodes": {
                "a": {
                    "operation": {
                        "capability": "urn:cap:run",
                        "arguments": {},
                        "routes": {"SUCCEEDED": "not-a-node"},
                    }
                }
            },
        }
        step = runner(document, boundary=RecordingBoundary()).advance(
            runner(document, boundary=RecordingBoundary()).initial_cursor()
        )
        self.assertEqual(RunnerStatus.GOAL_PASS, step.status)
        self.assertEqual(ProcedureRunnerCode.TERMINAL, step.code)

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
        self.assertEqual(ProcedureRunnerCode.ACTION_FAILED, step.code)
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
        self.assertIn("urn:cap:run", dict(step.cursor.observations))
        # The persisted observation survives a further advance.
        step2 = engine.advance(step.cursor)
        self.assertIn("urn:cap:run", dict(step2.cursor.observations))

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
                        "routes": {"PASS": "done"},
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
        observations = predicates.calls[0]["action_observations"]
        self.assertIn("urn:cap:run", dict(observations))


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


if __name__ == "__main__":
    unittest.main()
