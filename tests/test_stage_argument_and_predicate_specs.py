"""Generic #221 seams used by the SR-010 Stage-M lifecycle evidence.

These cover only business-agnostic Host plumbing:

* ``ProcedureRunner(argument_binder=...)``: the composition root resolves the
  compiled ``inputs.*`` / ``<node>.operation.output.*`` argument expressions
  against the Run state and may inject Host-private arguments. Without a binder
  the compiled arguments stay literal.
* Compiled predicate declarations (``{predicate, arguments}``) are carried to an
  evaluator that opts in via ``supports_predicate_specs``; the legacy
  ``predicates`` id tuple keeps its documented meaning (only bare id strings).
"""
from __future__ import annotations

import unittest

from ca_agent_next.runtime import (
    ActionOutcome,
    ActionScope,
    ActionStatus,
    ProcedureRunner,
    RunnerStatus,
    parse_procedure,
)


class _RecordingBoundary:
    def __init__(self) -> None:
        self.requests = []

    def dispatch(self, request, scope):
        self.requests.append(request)
        return ActionOutcome(
            status=ActionStatus.OBSERVATION,
            code="ACTION_OBSERVED",
            capability_id=request.capability_id,
            invocation_id=request.invocation_id or "inv-1",
            observation={"httpStatus": 200, "response": {"outputs": {}}},
        )


class _OptInPredicates:
    supports_predicate_specs = True

    def __init__(self, outcome="PASS") -> None:
        self.outcome = outcome
        self.calls = []

    def evaluate(self, **kwargs):
        self.calls.append(kwargs)
        return self.outcome


class _NoOptInPredicates:
    def __init__(self) -> None:
        self.calls = []

    def evaluate(self, **kwargs):
        self.calls.append(kwargs)
        return "PASS"


def _scope(effects: dict[str, str]) -> ActionScope:
    return ActionScope(
        run_id="run-seam-1",
        skill_id="seam-skill",
        catalog_generation=1,
        business_capabilities=frozenset(effects),
        system_capabilities=frozenset(),
        capability_effects=dict(effects),
    )


def _runner(procedure: dict, *, boundary=None, predicates=None, binder=None,
            effects=None):
    return ProcedureRunner(
        procedure=parse_procedure(procedure),
        scope=_scope(effects or {"cap.read": "READ"}),
        boundary=boundary or _RecordingBoundary(),
        predicates=predicates or _OptInPredicates(),
        correlation_id="corr-seam-1",
        argument_binder=binder,
    )


PREDICATE_PROCEDURE = {
    "start": "admit",
    "nodes": {
        "admit": {
            "precondition": {
                "predicates": [
                    {
                        "predicate": "seam.request.admitted",
                        "arguments": ["inputs.supi", "admit.observation.output"],
                    }
                ],
                "routes": {"PASS": "SUCCEEDED", "FAIL": "FAILED", "UNKNOWN": "FAILED"},
            }
        }
    },
}


class PredicateDeclarationTests(unittest.TestCase):
    def test_object_predicate_declarations_reach_an_opt_in_evaluator(self):
        predicates = _OptInPredicates()
        runner = _runner(PREDICATE_PROCEDURE, predicates=predicates)
        outcome = runner.advance(runner.initial_cursor(), bound_inputs={"supi": "s"})
        self.assertEqual(outcome.status, RunnerStatus.GOAL_PASS)
        self.assertEqual(len(predicates.calls), 1)
        self.assertEqual(
            predicates.calls[0]["stage_evidence"]["predicateSpecs"],
            (("seam.request.admitted",
              ("inputs.supi", "admit.observation.output")),),
        )
        # Objects are declarations, not legacy bare ids.
        self.assertEqual(predicates.calls[0]["predicates"], ())

    def test_legacy_evaluator_keeps_no_specs(self):
        predicates = _NoOptInPredicates()
        runner = _runner(PREDICATE_PROCEDURE, predicates=predicates)
        outcome = runner.advance(runner.initial_cursor(), bound_inputs={"supi": "s"})
        self.assertEqual(outcome.status, RunnerStatus.GOAL_PASS)
        self.assertNotIn("predicateSpecs", predicates.calls[0]["stage_evidence"])
        self.assertEqual(predicates.calls[0]["predicates"], ())

    def test_bare_predicate_ids_still_parse(self):
        procedure = {
            "start": "admit",
            "nodes": {
                "admit": {
                    "precondition": {
                        "predicates": ["seam.legacy.id"],
                        "routes": {"PASS": "SUCCEEDED", "FAIL": "FAILED",
                                   "UNKNOWN": "FAILED"},
                    }
                }
            },
        }
        predicates = _OptInPredicates()
        runner = _runner(procedure, predicates=predicates)
        outcome = runner.advance(runner.initial_cursor())
        self.assertEqual(outcome.status, RunnerStatus.GOAL_PASS)
        self.assertEqual(predicates.calls[0]["predicates"], ("seam.legacy.id",))
        self.assertEqual(
            predicates.calls[0]["stage_evidence"]["predicateSpecs"],
            (("seam.legacy.id", ()),),
        )


READ_THEN_READ = {
    "start": "first",
    "nodes": {
        "first": {
            "observation": {
                "capability": "cap.read",
                "arguments": {},
                "routes": {"SUCCEEDED": "second"},
            }
        },
        "second": {
            "observation": {
                "capability": "cap.read",
                "arguments": {
                    "psi": "inputs.psi",
                    "prior": "first.observation.output",
                },
                "routes": {"SUCCEEDED": "SUCCEEDED"},
            }
        },
    },
}


class ArgumentBinderTests(unittest.TestCase):
    def test_binder_resolves_inputs_and_prior_observations(self):
        seen = {}

        def binder(arguments, bound_inputs, observations):
            seen["bound"] = dict(bound_inputs)
            seen["observationNodes"] = sorted(
                str(value.get("__node"))
                for value in observations.values()
                if hasattr(value, "get")
            )
            resolved = dict(arguments)
            if resolved.get("psi") == "inputs.psi":
                resolved["psi"] = bound_inputs["psi"]
            if resolved.get("prior") == "first.observation.output":
                resolved["prior"] = {
                    value.get("__node"): dict(value)
                    for value in observations.values()
                    if hasattr(value, "get") and value.get("__node") == "first"
                }["first"]
            resolved["hostPrivate"] = "injected"
            return resolved

        boundary = _RecordingBoundary()
        runner = _runner(READ_THEN_READ, boundary=boundary, binder=binder)
        cursor = runner.initial_cursor()
        first = runner.advance(cursor, bound_inputs={"psi": 6})
        self.assertEqual(first.status, RunnerStatus.ADVANCED)
        second = runner.advance(first.cursor, bound_inputs={"psi": 6})
        self.assertEqual(second.status, RunnerStatus.GOAL_PASS)
        self.assertEqual(seen["bound"], {"psi": 6})
        self.assertEqual(seen["observationNodes"], ["first"])
        self.assertEqual(len(boundary.requests), 2)
        dispatched = boundary.requests[-1].arguments
        self.assertEqual(dispatched["psi"], 6)
        self.assertEqual(dispatched["prior"]["__node"], "first")
        self.assertEqual(dispatched["hostPrivate"], "injected")

    def test_without_binder_compiled_arguments_stay_literal(self):
        boundary = _RecordingBoundary()
        runner = _runner(READ_THEN_READ, boundary=boundary)
        cursor = runner.initial_cursor()
        first = runner.advance(cursor, bound_inputs={"psi": 6})
        self.assertEqual(first.status, RunnerStatus.ADVANCED)
        second = runner.advance(first.cursor, bound_inputs={"psi": 6})
        self.assertEqual(second.status, RunnerStatus.GOAL_PASS)
        dispatched = boundary.requests[-1].arguments
        self.assertEqual(dispatched["psi"], "inputs.psi")
        self.assertEqual(dispatched["prior"], "first.observation.output")


if __name__ == "__main__":
    unittest.main()
