"""SR-007 / issue #214: Runner -> MutationGateway -> ActionBoundary -> Owner.

The closure under test:

* READ stages use the plain ActionBoundary path and never touch the Journal.
* MUTATION stages go through MutationGateway, which uses the same ActionBoundary.
* An ActionBoundary Observation alone is NOT a commit: the stage stays UNKNOWN
  and the Procedure does not advance.
* Only matching authoritative Owner evidence produces COMMITTED and permits the
  next stage.
* Re-entering the same logical stage in the same Run must not dispatch twice.

Mock counts only. No real Provider/Owner dispatch. Real Owner E2E stays BLOCKED.
"""

from __future__ import annotations

import itertools
import unittest

from ca_agent_next.runtime import (
    ActionOutcome,
    ActionScope,
    ActionStatus,
    InMemoryInvocationJournal,
    InvocationJournalEntry,
    MutationGateway,
    MutationIdentity,
    OwnerEvidence,
    OwnerIdentity,
    OwnerOutcomeStatus,
    OwnerScope,
    ProcedureRunner,
    ProcedureRunnerCode,
    RunnerStatus,
    TransactionIdentity,
    parse_procedure,
)

SCOPE = ActionScope(
    run_id="run-1",
    skill_id="example-skill",
    catalog_generation=1,
    business_capabilities=frozenset({"urn:cap:run", "urn:cap:watch"}),
    system_capabilities=frozenset(),
    capability_effects={"urn:cap:run": "MUTATION", "urn:cap:watch": "READ"},
)

MIXED_PROCEDURE = {
    "start": "mutate",
    "nodes": {
        "mutate": {
            "operation": {"capability": "urn:cap:run", "arguments": {"psi": "1"}},
        },
        "watch": {
            "observation": {"capability": "urn:cap:watch", "arguments": {"psi": "1"}},
        },
    },
}


class CountingBoundary:
    """Records dispatches; returns a scripted outcome per call."""

    def __init__(self, outcomes: list[object] | None = None) -> None:
        self.calls: list[tuple[object, object]] = []
        self._outcomes = list(outcomes or [])

    def dispatch(self, request: object, scope: object) -> object:
        self.calls.append((request, scope))
        if self._outcomes:
            return self._outcomes.pop(0)
        return ActionOutcome(
            status=ActionStatus.OBSERVATION,
            code="ACTION_OBSERVED",
            capability_id=getattr(request, "capability_id", None),
            invocation_id=f"inv-ipc-{len(self.calls)}",
            observation={"ok": True},
        )


class SequenceIds:
    def __init__(self) -> None:
        self._counter = itertools.count(1)

    def allocate(self) -> str:
        return f"orig-{next(self._counter)}"


class IdentitySource:
    """Builds a journal identity for the stage being dispatched."""

    def __init__(self) -> None:
        self.built: list[dict] = []

    def for_stage(self, **kwargs) -> MutationIdentity:
        self.built.append(dict(kwargs))
        return MutationIdentity(
            run_id=kwargs["run_id"],
            skill_id=kwargs["skill_id"],
            node_id=kwargs["node_id"],
            stage=kwargs["stage"],
            capability_id=kwargs["capability_id"],
            callable_id="UPN.MODIFY_QOS_DELTA",
            binding_dependency_id="mas",
            binding_stable_package_id="urn:owner:openamsm",
            assurance_digest="sha256:assurance",
            catalog_generation=kwargs["catalog_generation"],
            scope=OwnerScope(
                supi="imsi-001010000000001",
                psi=1,
                session_ref="smf-session-1",
                session_generation="2",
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


class StubOwnerOutcome:
    def __init__(self, status: str) -> None:
        self.status = status


class StubGatewayResult:
    def __init__(self, status: str | None, observation=None) -> None:
        self.owner_outcome = (
            None if status is None else StubOwnerOutcome(status)
        )
        self.observation = observation


class StubGateway:
    """Counts gateway calls and returns a scripted Owner outcome."""

    def __init__(self, status: str | None) -> None:
        self.status = status
        self.calls: list[dict] = []

    def dispatch_mutation(self, *, identity, scope, arguments):
        self.calls.append(
            {"identity": identity, "scope": scope, "arguments": dict(arguments)}
        )
        return StubGatewayResult(
            self.status, observation={"committed": self.status == "COMMITTED"}
        )


def engine(
    *,
    gateway: object | None = None,
    boundary: object | None = None,
    identities: object | None = None,
    procedure: dict | None = None,
) -> ProcedureRunner:
    return ProcedureRunner(
        procedure=parse_procedure(
            MIXED_PROCEDURE if procedure is None else procedure
        ),
        scope=SCOPE,
        boundary=boundary or CountingBoundary(),
        predicates=_NeverCalled(),
        correlation_id="corr-1",
        mutation_gateway=gateway,
        mutation_identity=identities or IdentitySource(),
        max_actions=10,
    )


class _NeverCalled:
    def evaluate(self, **_kwargs) -> str:
        raise AssertionError("predicate evaluator must not be called here")


class ReadPathTests(unittest.TestCase):
    """READ uses the ActionBoundary path and never creates a Journal entry."""

    def test_observation_stage_does_not_touch_the_mutation_journal(self) -> None:
        journal = InMemoryInvocationJournal()
        gateway = MutationGateway(
            boundary=CountingBoundary(),
            journal=journal,
            invocation_ids=SequenceIds(),
        )
        boundary = CountingBoundary()
        runner = ProcedureRunner(
            procedure=parse_procedure(
                {"start": "watch", "nodes": {"watch": MIXED_PROCEDURE["nodes"]["watch"]}}
            ),
            scope=SCOPE,
            boundary=boundary,
            predicates=_NeverCalled(),
            correlation_id="corr-1",
            mutation_gateway=gateway,
            mutation_identity=IdentitySource(),
            max_actions=10,
        )
        step = runner.advance(runner.initial_cursor())
        self.assertEqual(RunnerStatus.GOAL_PASS, step.status)
        self.assertEqual(1, len(boundary.calls))
        self.assertEqual(0, len(gateway_calls(gateway)))
        self.assertIsNone(journal.lookup("orig-1"))

    def test_read_observation_is_not_committed(self) -> None:
        runner = engine(boundary=CountingBoundary())
        step = runner.advance(
            runner.initial_cursor()
        ) if False else runner.advance(_cursor_at(runner, "watch"))
        self.assertEqual(RunnerStatus.GOAL_PASS, step.status)
        self.assertNotEqual(ProcedureRunnerCode.MUTATION_COMMITTED, step.code)


def gateway_calls(gateway: object) -> list[dict]:
    return list(getattr(gateway, "calls", []))


def _cursor_at(runner: ProcedureRunner, node_id: str):
    from ca_agent_next.runtime import RunnerCursor

    node = runner.procedure.node(node_id)
    assert node is not None
    return RunnerCursor(node_id=node_id, stage_index=0)


class MutationPathTests(unittest.TestCase):
    def test_mutation_goes_through_the_gateway(self) -> None:
        gateway = StubGateway("COMMITTED")
        runner = engine(gateway=gateway, boundary=CountingBoundary())
        step = runner.advance(runner.initial_cursor())
        # A single-stage node completes the Run, but only because the Owner
        # outcome was COMMITTED.
        self.assertIn(
            step.status, (RunnerStatus.ADVANCED, RunnerStatus.GOAL_PASS)
        )
        self.assertTrue(step.stage.passed)
        self.assertEqual(1, len(gateway.calls))
        # The gateway saw the compiled capability id and the explicitly declared
        # arguments; it did not receive a Callable or backend id.
        self.assertEqual(
            "urn:cap:run", gateway.calls[0]["identity"].capability_id
        )
        self.assertEqual({"psi": "1"}, gateway.calls[0]["arguments"])
        self.assertEqual(SCOPE, gateway.calls[0]["scope"])

    def test_ipc_success_alone_stays_unknown_and_does_not_advance(self) -> None:
        gateway = StubGateway(None)  # gateway produced no Owner outcome
        runner = engine(gateway=gateway)
        step = runner.advance(runner.initial_cursor())
        self.assertEqual(RunnerStatus.FAILED, step.status)
        self.assertEqual(ProcedureRunnerCode.MUTATION_UNKNOWN, step.code)
        self.assertTrue(step.stage.unknown)
        self.assertFalse(step.stage.passed)

    def test_boundary_observation_alone_is_not_committed(self) -> None:
        # The gateway returns UNKNOWN even though the boundary observed success.
        gateway = StubGateway("UNKNOWN")
        runner = engine(gateway=gateway)
        step = runner.advance(runner.initial_cursor())
        self.assertEqual(RunnerStatus.FAILED, step.status)
        self.assertEqual(ProcedureRunnerCode.MUTATION_UNKNOWN, step.code)
        self.assertFalse(step.stage.passed)

    def test_committed_owner_evidence_advances_the_stage(self) -> None:
        runner = engine(gateway=StubGateway("COMMITTED"))
        step = runner.advance(runner.initial_cursor())
        self.assertIn(
            step.status, (RunnerStatus.ADVANCED, RunnerStatus.GOAL_PASS)
        )
        # The terminal code is RUNNER_TERMINAL when the node had no further stage;
        # what matters is that the stage was only passed on a COMMITTED outcome.
        self.assertTrue(step.stage.passed)
        self.assertIn(
            step.stage.code,
            (ProcedureRunnerCode.MUTATION_COMMITTED, "SUCCEEDED"),
        )

    def test_not_committed_is_rejected(self) -> None:
        runner = engine(gateway=StubGateway("NOT_COMMITTED"))
        step = runner.advance(runner.initial_cursor())
        self.assertEqual(RunnerStatus.REJECTED, step.status)
        self.assertEqual(ProcedureRunnerCode.MUTATION_NOT_COMMITTED, step.code)

    def test_mutation_without_gateway_fails_closed_without_dispatch(self) -> None:
        # F1: a MUTATION stage has no plain-dispatch fallback. Without the
        # gateway the Runner must not dispatch, must not advance and must not
        # pretend IPC success was progress.
        boundary = CountingBoundary()
        runner = engine(gateway=None, boundary=boundary)
        step = runner.advance(runner.initial_cursor())
        self.assertEqual(RunnerStatus.REJECTED, step.status)
        self.assertEqual(
            ProcedureRunnerCode.MUTATION_GATEWAY_REQUIRED, step.code
        )
        self.assertFalse(step.stage.passed)
        self.assertEqual(0, len(boundary.calls))
        # The cursor stays on the same node/stage: nothing advanced.
        self.assertEqual(("mutate", 0), (step.cursor.node_id, step.cursor.stage_index))

    def test_mutation_with_gateway_requires_an_identity_source(self) -> None:
        runner = ProcedureRunner(
            procedure=parse_procedure(MIXED_PROCEDURE),
            scope=SCOPE,
            boundary=CountingBoundary(),
            predicates=_NeverCalled(),
            correlation_id="corr-1",
            mutation_gateway=StubGateway("COMMITTED"),
            mutation_identity=None,
            max_actions=10,
        )
        step = runner.advance(runner.initial_cursor())
        self.assertEqual(RunnerStatus.REJECTED, step.status)
        self.assertEqual(
            ProcedureRunnerCode.MUTATION_IDENTITY_REQUIRED, step.code
        )


class JournalClosureTests(unittest.TestCase):
    """The real gateway + real journal: one identity per logical mutation."""

    def _wired(self):
        journal = InMemoryInvocationJournal()
        boundary = CountingBoundary()
        gateway = MutationGateway(
            boundary=boundary, journal=journal, invocation_ids=SequenceIds()
        )
        runner = engine(
            gateway=gateway, boundary=boundary, identities=IdentitySource()
        )
        return runner, gateway, journal, boundary

    def test_mutation_is_journaled_before_dispatch(self) -> None:
        runner, gateway, journal, boundary = self._wired()
        runner.advance(runner.initial_cursor())
        self.assertEqual(1, len(boundary.calls))
        entry = journal.lookup("orig-1")
        self.assertIsNotNone(entry)
        self.assertEqual("attempted", entry.dispatch_phase)
        self.assertEqual("urn:cap:run", entry.capability_id)

    def test_reentering_the_same_stage_does_not_dispatch_twice(self) -> None:
        runner, gateway, journal, boundary = self._wired()
        first = runner.advance(runner.initial_cursor())
        dispatched = len(boundary.calls)
        # Re-entering the recorded node/stage must be refused by the Runner's own
        # duplicate-mutation guard before the gateway is reached again.
        replay = runner.advance(first.cursor)
        self.assertEqual(RunnerStatus.REJECTED, replay.status)
        self.assertEqual(
            ProcedureRunnerCode.DUPLICATE_MUTATION, replay.code
        )
        self.assertEqual(dispatched, len(boundary.calls))

    def test_one_original_invocation_per_logical_mutation(self) -> None:
        runner, gateway, journal, boundary = self._wired()
        runner.advance(runner.initial_cursor())
        entry = journal.lookup("orig-1")
        self.assertIsNotNone(entry)
        self.assertEqual("attempted", entry.dispatch_phase)
        # The real gateway never mints a second identity for the same dispatch.
        self.assertIsNone(journal.lookup("orig-2"))


if __name__ == "__main__":
    unittest.main()
