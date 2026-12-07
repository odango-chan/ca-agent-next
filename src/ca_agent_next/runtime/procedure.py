"""SR-007 deterministic slice: the single generic Procedure Runner.

The Runner is a per-Run state machine over a **compiled** CA-SL 1.6.0
``procedure.json``. It contains no Create/Modify/Release business knowledge: a
Procedure is a ``start`` node plus a node map, each node optionally declaring
``precondition`` / ``operation`` / ``observation`` / ``postcondition`` stages
with author ``routes``.

Contract points this module fixes (see the official Compiler v3.0.0
``internal/sl16/procedure.go`` and ``producer_flow.go``):

* stage order inside a node is precondition → operation → observation →
  postcondition; a stage with no route falls through to the next declared stage;
* an explicit ``routes`` entry overrides the fall-through for that outcome;
* the normal outcome is ``PASS`` for a predicate stage and ``SUCCEEDED`` for an
  operation/observation stage — any other outcome is a non-normal path;
* a route target that is not a declared node is a terminal target: the Run ends
  there instead of continuing.

The Runner never dispatches anything itself. Every business Action goes through
the existing :class:`~ca_agent_next.runtime.action.ActionBoundary`, which already
owns Capability/Scope/Effect checks and the single PluginManager dispatch.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Protocol

from .action import (
    ActionBoundary,
    ActionOutcome,
    ActionRequest,
    ActionScope,
    ActionStatus,
)

__all__ = [
    "PROCEDURE_RUNNER_CODES",
    "ActionDispatcher",
    "CompiledNode",
    "CompiledProcedure",
    "CompiledStage",
    "ProcedureRunner",
    "ProcedureRunnerCode",
    "ProcedureRunnerError",
    "RunnerCursor",
    "RunnerOutcome",
    "RunnerStatus",
    "StageOutcome",
    "parse_procedure",
]

#: Stage order inside one node (official ``nodeStages`` order).
STAGE_ORDER = ("precondition", "operation", "observation", "postcondition")

#: Periodic stage kinds whose presence a Run must observe at least once.
PREDICATE_STAGES = frozenset(("precondition", "postcondition"))
ACTION_STAGES = frozenset(("operation", "observation"))

#: Normal (continuing) outcome per stage kind (official ``normalOutcome``).
NORMAL_OUTCOME = {
    "precondition": "PASS",
    "postcondition": "PASS",
    "operation": "SUCCEEDED",
    "observation": "SUCCEEDED",
}


class ProcedureRunnerCode:
    """Stable private diagnostics of the deterministic Runner.

    These are Next-internal state-machine codes, NOT new Owner/Compiler
    contracts. Public Action results keep using ``ActionOutcome.code``.
    """

    PROCEDURE_INVALID = "PROCEDURE_INVALID"
    CURSOR_INVALID = "RUNNER_CURSOR_INVALID"
    STAGE_NOT_NEXT = "RUNNER_STAGE_NOT_NEXT"
    PRECONDITION_FAILED = "RUNNER_PRECONDITION_FAILED"
    PRECONDITION_UNKNOWN = "RUNNER_PRECONDITION_UNKNOWN"
    POSTCONDITION_FAILED = "RUNNER_POSTCONDITION_FAILED"
    POSTCONDITION_UNKNOWN = "RUNNER_POSTCONDITION_UNKNOWN"
    ACTION_REJECTED = "RUNNER_ACTION_REJECTED"
    ACTION_FAILED = "RUNNER_ACTION_FAILED"
    DUPLICATE_MUTATION = "RUNNER_DUPLICATE_MUTATION"
    BUDGET_EXHAUSTED = "RUNNER_BUDGET_EXHAUSTED"
    TERMINAL = "RUNNER_TERMINAL"


PROCEDURE_RUNNER_CODES = frozenset(
    value
    for name, value in vars(ProcedureRunnerCode).items()
    if name.isupper() and isinstance(value, str)
)


class ProcedureRunnerError(ValueError):
    """Fail-closed Runner error (invalid compiled Procedure or cursor)."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.details = dict(details or {})
        super().__init__(f"{code}: {message}")


def _fail(
    code: str, message: str, *, details: Mapping[str, Any] | None = None
) -> None:
    raise ProcedureRunnerError(code, message, details=details)


# ---------------------------------------------------------------------------
# Compiled Procedure model (read-only projection of the /2 procedure document)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CompiledStage:
    """One stage of one compiled Procedure node."""

    kind: str
    capability_id: str | None = None
    arguments: Mapping[str, Any] = field(default_factory=dict)
    predicates: tuple[str, ...] = ()
    routes: Mapping[str, str] = field(default_factory=dict)

    @property
    def normal_outcome(self) -> str:
        return NORMAL_OUTCOME[self.kind]

    def route_for(self, outcome: str) -> str | None:
        return self.routes.get(outcome)


@dataclass(frozen=True, slots=True)
class CompiledNode:
    """One Procedure node with its declared stages in CA-SL order."""

    node_id: str
    stages: tuple[CompiledStage, ...]

    def stage_index(self, kind: str) -> int | None:
        for index, stage in enumerate(self.stages):
            if stage.kind == kind:
                return index
        return None

    def stage(self, kind: str) -> CompiledStage | None:
        for stage in self.stages:
            if stage.kind == kind:
                return stage
        return None


@dataclass(frozen=True, slots=True)
class CompiledProcedure:
    """Validated compiled Procedure; ``start`` names a declared node."""

    start: str
    nodes: Mapping[str, CompiledNode]
    inputs: Mapping[str, str] = field(default_factory=dict)

    def node(self, node_id: str) -> CompiledNode | None:
        return self.nodes.get(node_id)

    def first_stage(self, node_id: str) -> str | None:
        node = self.nodes.get(node_id)
        if node is None or not node.stages:
            return None
        return node.stages[0].kind


def parse_procedure(document: object) -> CompiledProcedure:
    """Parse a compiled ``/2`` procedure document into an immutable projection.

    This validates shape only. It does **not** re-check the author graph, does
    not compile anything, and does not consult the Compiler: the Runtime must
    consume the already-published Procedure.
    """
    if type(document) is not dict:
        _fail(ProcedureRunnerCode.PROCEDURE_INVALID, "procedure root must be an object")
    start = document.get("start")
    raw_nodes = document.get("nodes")
    if type(start) is not str or not start:
        _fail(ProcedureRunnerCode.PROCEDURE_INVALID, "procedure.start is required")
    if type(raw_nodes) is not dict or not raw_nodes:
        _fail(ProcedureRunnerCode.PROCEDURE_INVALID, "procedure.nodes is required")
    if start not in raw_nodes:
        _fail(
            ProcedureRunnerCode.PROCEDURE_INVALID,
            "procedure.start does not name a declared node",
            details={"start": start},
        )
    nodes: dict[str, CompiledNode] = {}
    for node_id, raw_node in raw_nodes.items():
        if type(node_id) is not str or not node_id:
            _fail(ProcedureRunnerCode.PROCEDURE_INVALID, "node ID must be a string")
        if type(raw_node) is not dict:
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "node must be an object",
                details={"node": node_id},
            )
        unknown = set(raw_node) - set(STAGE_ORDER)
        if unknown:
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "node declares an unknown stage",
                details={"node": node_id, "unknown": sorted(unknown)},
            )
        stages: list[CompiledStage] = []
        for kind in STAGE_ORDER:
            if kind not in raw_node:
                continue
            stages.append(_parse_stage(node_id, kind, raw_node[kind]))
        nodes[node_id] = CompiledNode(node_id=node_id, stages=tuple(stages))

    raw_inputs = document.get("inputs", {})
    if raw_inputs is None:
        raw_inputs = {}
    if type(raw_inputs) is not dict:
        _fail(ProcedureRunnerCode.PROCEDURE_INVALID, "procedure.inputs must be an object")
    inputs = {
        name: source
        for name, source in raw_inputs.items()
        if type(name) is str and type(source) is str
    }
    return CompiledProcedure(
        start=start, nodes=MappingProxyType(nodes), inputs=MappingProxyType(inputs)
    )


def _parse_stage(node_id: str, kind: str, raw_stage: object) -> CompiledStage:
    if type(raw_stage) is not dict:
        _fail(
            ProcedureRunnerCode.PROCEDURE_INVALID,
            "stage must be an object",
            details={"node": node_id, "stage": kind},
        )
    if kind in ACTION_STAGES:
        capability_id = raw_stage.get("capability")
        if type(capability_id) is not str or not capability_id:
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "action stage requires a capability",
                details={"node": node_id, "stage": kind},
            )
        raw_arguments = raw_stage.get("arguments", {})
        if type(raw_arguments) is not dict:
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "stage arguments must be an object",
                details={"node": node_id, "stage": kind},
            )
        arguments: Mapping[str, Any] = MappingProxyType(dict(raw_arguments))
    else:
        predicates = raw_stage.get("predicates")
        if type(predicates) is not list or not predicates:
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "predicate stage requires a non-empty predicate list",
                details={"node": node_id, "stage": kind},
            )
        capability_id = None
        arguments = MappingProxyType({})
        predicate_ids = tuple(
            item for item in predicates if type(item) is str and item
        )
        return CompiledStage(
            kind=kind,
            capability_id=capability_id,
            arguments=arguments,
            predicates=predicate_ids,
            routes=_parse_routes(node_id, kind, raw_stage.get("routes", {})),
        )
    return CompiledStage(
        kind=kind,
        capability_id=capability_id,
        arguments=arguments,
        routes=_parse_routes(node_id, kind, raw_stage.get("routes", {})),
    )


def _parse_routes(
    node_id: str, kind: str, raw_routes: object
) -> Mapping[str, str]:
    if raw_routes is None:
        return MappingProxyType({})
    if type(raw_routes) is not dict:
        _fail(
            ProcedureRunnerCode.PROCEDURE_INVALID,
            "routes must be an object",
            details={"node": node_id, "stage": kind},
        )
    routes: dict[str, str] = {}
    for outcome, target in raw_routes.items():
        if type(outcome) is not str or type(target) is not str or not target:
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "route outcome and target must be non-empty strings",
                details={"node": node_id, "stage": kind},
            )
        routes[outcome] = target
    return MappingProxyType(routes)


# ---------------------------------------------------------------------------
# Runner state
# ---------------------------------------------------------------------------


class RunnerStatus:
    """Internal concept states of one advance step (not a public Owner enum)."""

    ADVANCED = "advanced"
    WAITING = "waiting"
    GOAL_PASS = "goal-pass"
    REJECTED = "rejected"
    FAILED = "failed"


RUNNER_STATUSES = frozenset(
    value
    for name, value in vars(RunnerStatus).items()
    if name.isupper() and isinstance(value, str)
)


@dataclass(frozen=True, slots=True)
class RunnerCursor:
    """Durable position of one Run: node + next stage index + consumed nodes."""

    node_id: str
    stage_index: int
    consumed_nodes: tuple[str, ...] = ()
    dispatched_invocations: tuple[tuple[str, str], ...] = ()
    #: Capability ID -> observed payload for Observation/Operation results seen
    #: so far. Persisting this with the cursor is what lets a later
    #: postcondition, or a crash-recovered Run, judge on real observations
    #: instead of on a caller-supplied mapping.
    observations: tuple[tuple[str, Mapping[str, Any]], ...] = ()

    def signature(self) -> tuple[Any, ...]:
        return (
            self.node_id,
            self.stage_index,
            self.consumed_nodes,
            self.dispatched_invocations,
            self.observations,
        )

    def with_observation(
        self, capability_id: str, observation: Mapping[str, Any]
    ) -> "RunnerCursor":
        merged = dict(self.observations)
        merged[capability_id] = MappingProxyType(dict(observation))
        return RunnerCursor(
            node_id=self.node_id,
            stage_index=self.stage_index,
            consumed_nodes=self.consumed_nodes,
            dispatched_invocations=self.dispatched_invocations,
            observations=tuple(sorted(merged.items())),
        )


@dataclass(frozen=True, slots=True)
class StageOutcome:
    """Result of one stage evaluation.

    ``passed`` is True only on a positive fact (Action observation success or an
    explicit predicate pass). ``unknown`` never counts as passed.
    """

    kind: str
    passed: bool
    unknown: bool = False
    code: str | None = None
    observation: Mapping[str, Any] | None = None
    action: ActionOutcome | None = None


@dataclass(frozen=True, slots=True)
class RunnerOutcome:
    """One advance step of the Runner."""

    status: str
    code: str
    cursor: RunnerCursor
    stage: StageOutcome | None = None
    action: ActionOutcome | None = None
    detail: str | None = None


class ActionDispatcher(Protocol):
    """The single Runtime Action dispatch surface.

    The only production implementation is
    :class:`~ca_agent_next.runtime.action.ActionBoundary`; this Protocol exists so
    the Runner can be constructed with a counting test double without opening a
    second dispatch path (the Runner itself never dispatches anything directly).
    """

    def dispatch(self, request: ActionRequest, scope: ActionScope) -> ActionOutcome:
        ...


class PredicateEvaluator(Protocol):
    """Port that evaluates a compiled predicate stage.

    The formal implementation binds the Assurance's predicate programs. It must
    return ``PASS`` (normal), any other terminal outcome, or ``UNKNOWN``.
    ``UNKNOWN`` is never promoted to a pass.
    """

    def evaluate(
        self,
        *,
        run_id: str,
        node_id: str,
        kind: str,
        predicates: tuple[str, ...],
        action_observations: Mapping[str, Any],
        stage_evidence: Mapping[str, Any],
    ) -> str:
        ...


class ProcedureRunner:
    """Generic deterministic Procedure Runner bound to one ActionBoundary.

    The Runner owns the cursor and the stage machine; the boundary owns every
    Capability/Scope/Effect/Provider decision. No business stage knowledge of
    Create/Modify/Release exists here.
    """

    __slots__ = ("_boundary", "_predicates", "_procedure", "_scope", "_budget")

    def __init__(
        self,
        *,
        procedure: CompiledProcedure,
        scope: ActionScope,
        boundary: ActionDispatcher,
        predicates: PredicateEvaluator,
        max_actions: int | None = None,
    ) -> None:
        if type(procedure) is not CompiledProcedure:
            _fail(ProcedureRunnerCode.PROCEDURE_INVALID, "runner requires a compiled Procedure")
        if type(scope) is not ActionScope:
            _fail(ProcedureRunnerCode.PROCEDURE_INVALID, "runner requires an ActionScope")
        dispatch = getattr(boundary, "dispatch", None)
        if not callable(dispatch):
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "runner requires the single Action dispatcher",
            )
        evaluate = getattr(predicates, "evaluate", None)
        if not callable(evaluate):
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "runner requires a predicate evaluator",
            )
        if max_actions is not None and (
            type(max_actions) is not int or max_actions < 0
        ):
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "max_actions must be a non-negative integer or None",
            )
        self._procedure = procedure
        self._scope = scope
        self._boundary = boundary
        self._predicates = predicates
        self._budget = max_actions

    @property
    def procedure(self) -> CompiledProcedure:
        return self._procedure

    @property
    def scope(self) -> ActionScope:
        return self._scope

    def initial_cursor(self) -> RunnerCursor:
        first = self._procedure.first_stage(self._procedure.start)
        if first is None:
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "start node declares no stage",
                details={"node": self._procedure.start},
            )
        return RunnerCursor(node_id=self._procedure.start, stage_index=0)

    def advance(
        self,
        cursor: RunnerCursor,
        *,
        stage_evidence: Mapping[str, Any] | None = None,
        action_observations: Mapping[str, Any] | None = None,
    ) -> RunnerOutcome:
        """Execute exactly one stage at ``cursor`` and return the next position.

        Re-entry is idempotent for already-dispatched mutations: a cursor whose
        ``dispatched_invocations`` already records this node/stage never
        dispatches that mutation again.
        """
        if type(cursor) is not RunnerCursor:
            _fail(ProcedureRunnerCode.CURSOR_INVALID, "runner requires a RunnerCursor")
        node = self._procedure.node(cursor.node_id)
        if node is None:
            _fail(
                ProcedureRunnerCode.CURSOR_INVALID,
                "cursor points at an unknown node",
                details={"node": cursor.node_id},
            )
        if not 0 <= cursor.stage_index < len(node.stages):
            _fail(
                ProcedureRunnerCode.CURSOR_INVALID,
                "cursor stage index is outside the node",
                details={"node": cursor.node_id, "stageIndex": cursor.stage_index},
            )
        stage = node.stages[cursor.stage_index]
        evidence = dict(stage_evidence or {})
        observations = dict(action_observations or {})

        if stage.kind in ACTION_STAGES:
            record = (cursor.node_id, stage.kind)
            if record in cursor.dispatched_invocations:
                # Replay/crash recovery: never re-dispatch a mutation that may
                # already have reached the Owner, whether it succeeded or the
                # result is UNKNOWN.
                return RunnerOutcome(
                    status=RunnerStatus.REJECTED,
                    code=ProcedureRunnerCode.DUPLICATE_MUTATION,
                    cursor=cursor,
                    detail=(
                        "this node/stage was already dispatched; recovery must "
                        "reconcile the original invocation, not re-send it"
                    ),
                )
            # P1-2: record the ATTEMPT before dispatching. A crash or an UNKNOWN
            # result must leave the cursor unable to re-send the mutation, even
            # though we do not know whether the Owner applied it.
            attempted = cursor
            if stage.kind == "operation":
                attempted = RunnerCursor(
                    node_id=cursor.node_id,
                    stage_index=cursor.stage_index,
                    consumed_nodes=cursor.consumed_nodes,
                    dispatched_invocations=(
                        *cursor.dispatched_invocations,
                        record,
                    ),
                    observations=cursor.observations,
                )
            outcome = self._run_action_stage(attempted, stage)
            if outcome.status != RunnerStatus.ADVANCED:
                # The cursor still carries the attempt, so a caller that persists
                # the returned cursor cannot silently re-dispatch this mutation.
                return RunnerOutcome(
                    status=outcome.status,
                    code=outcome.code,
                    cursor=attempted,
                    stage=outcome.stage,
                    action=outcome.action,
                    detail=outcome.detail,
                )
            action_outcome = outcome.action
            if action_outcome is None:
                _fail(
                    ProcedureRunnerCode.ACTION_FAILED,
                    "action stage reported advance without an ActionOutcome",
                )
            advanced = attempted
            if action_outcome.observation is not None:
                advanced = advanced.with_observation(
                    stage.capability_id or "", action_outcome.observation
                )
            # An explicit route on the normal outcome overrides fall-through, for
            # action stages exactly as for predicate stages.
            routed = stage.route_for(stage.normal_outcome)
            if routed is not None:
                routed_outcome = self._route_to(
                    advanced, routed, stage, stage.normal_outcome
                )
                return RunnerOutcome(
                    status=routed_outcome.status,
                    code=routed_outcome.code,
                    cursor=routed_outcome.cursor,
                    stage=routed_outcome.stage,
                    action=action_outcome,
                    detail=routed_outcome.detail,
                )
            fallthrough = self._fall_through(advanced, node, stage.normal_outcome)
            return RunnerOutcome(
                status=fallthrough[0],
                code=fallthrough[1],
                cursor=fallthrough[2],
                stage=outcome.stage,
                action=action_outcome,
                detail=fallthrough[3],
            )

        outcome = self._run_predicate_stage(cursor, node, stage, observations, evidence)
        return outcome

    def _run_action_stage(
        self,
        cursor: RunnerCursor,
        stage: CompiledStage,
    ) -> RunnerOutcome:
        if self._budget is not None and self._budget <= 0:
            return RunnerOutcome(
                status=RunnerStatus.REJECTED,
                code=ProcedureRunnerCode.BUDGET_EXHAUSTED,
                cursor=cursor,
                detail="the Run's declared action budget is exhausted",
            )
        capability_id = stage.capability_id
        assert capability_id is not None
        arguments = dict(stage.arguments)
        # Observation stages must never smuggle a mutation: the boundary already
        # enforces kind/Effect from the compiled binding, and the Runner passes
        # the compiled Capability ID only (never a Callable or backend ID).
        request = ActionRequest(
            run_id=self._scope.run_id,
            catalog_generation=self._scope.catalog_generation,
            skill_id=self._scope.skill_id,
            capability_id=capability_id,
            arguments=arguments,
            correlation_id=self._scope.run_id,
        )
        try:
            action = self._boundary.dispatch(request, self._scope)
        except Exception as exc:  # noqa: BLE001 - boundary defects stay fail-closed
            return RunnerOutcome(
                status=RunnerStatus.FAILED,
                code=ProcedureRunnerCode.ACTION_FAILED,
                cursor=cursor,
                stage=StageOutcome(
                    kind=stage.kind,
                    passed=False,
                    unknown=True,
                    code=ProcedureRunnerCode.ACTION_FAILED,
                ),
                detail=f"action boundary failed: {type(exc).__name__}",
            )
        if self._budget is not None:
            self._budget -= 1
        if action.status == ActionStatus.REJECTED:
            return RunnerOutcome(
                status=RunnerStatus.REJECTED,
                code=ProcedureRunnerCode.ACTION_REJECTED,
                cursor=cursor,
                stage=StageOutcome(
                    kind=stage.kind,
                    passed=False,
                    code=action.code,
                    action=action,
                ),
                action=action,
                detail=action.detail,
            )
        if action.status != ActionStatus.OBSERVATION:
            # FAILED/UNKNOWN is never a pass.
            return RunnerOutcome(
                status=RunnerStatus.FAILED,
                code=ProcedureRunnerCode.ACTION_FAILED,
                cursor=cursor,
                stage=StageOutcome(
                    kind=stage.kind,
                    passed=False,
                    unknown=True,
                    code=action.code,
                    action=action,
                ),
                action=action,
                detail=action.detail,
            )
        return RunnerOutcome(
            status=RunnerStatus.ADVANCED,
            code=action.code,
            cursor=cursor,
            stage=StageOutcome(
                kind=stage.kind,
                passed=True,
                observation=action.observation,
                action=action,
            ),
            action=action,
        )

    def _run_predicate_stage(
        self,
        cursor: RunnerCursor,
        node: CompiledNode,
        stage: CompiledStage,
        observations: Mapping[str, Any],
        evidence: Mapping[str, Any],
    ) -> RunnerOutcome:
        merged_observations = dict(cursor.observations)
        merged_observations.update(observations)
        try:
            result = self._predicates.evaluate(
                run_id=self._scope.run_id,
                node_id=cursor.node_id,
                kind=stage.kind,
                predicates=stage.predicates,
                action_observations=MappingProxyType(merged_observations),
                stage_evidence=MappingProxyType(dict(evidence)),
            )
        except Exception as exc:  # noqa: BLE001 - evaluator defects fail closed
            return RunnerOutcome(
                status=RunnerStatus.FAILED,
                code=(
                    ProcedureRunnerCode.PRECONDITION_UNKNOWN
                    if stage.kind == "precondition"
                    else ProcedureRunnerCode.POSTCONDITION_UNKNOWN
                ),
                cursor=cursor,
                stage=StageOutcome(
                    kind=stage.kind,
                    passed=False,
                    unknown=True,
                    code=type(exc).__name__,
                ),
                detail="predicate evaluator failed",
            )
        if type(result) is not str:
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "predicate evaluator must return an outcome string",
            )
        normal = stage.normal_outcome
        if result == normal:
            next_cursor = self._advance_or_route(cursor, node, stage, result)
            return RunnerOutcome(
                status=next_cursor[0],
                code=next_cursor[1],
                cursor=next_cursor[2],
                stage=StageOutcome(
                    kind=stage.kind,
                    passed=True,
                    code=result,
                ),
                detail=next_cursor[3],
            )
        if result == "UNKNOWN":
            return RunnerOutcome(
                status=RunnerStatus.FAILED,
                code=(
                    ProcedureRunnerCode.PRECONDITION_UNKNOWN
                    if stage.kind == "precondition"
                    else ProcedureRunnerCode.POSTCONDITION_UNKNOWN
                ),
                cursor=cursor,
                stage=StageOutcome(
                    kind=stage.kind,
                    passed=False,
                    unknown=True,
                    code=result,
                ),
                detail="UNKNOWN is never treated as a pass",
            )
        # A non-normal, non-UNKNOWN outcome follows an explicit route if any.
        routed = stage.route_for(result)
        if routed is not None:
            return self._route_to(cursor, routed, stage, result)
        return RunnerOutcome(
            status=(
                RunnerStatus.REJECTED
                if stage.kind == "precondition"
                else RunnerStatus.FAILED
            ),
            code=(
                ProcedureRunnerCode.PRECONDITION_FAILED
                if stage.kind == "precondition"
                else ProcedureRunnerCode.POSTCONDITION_FAILED
            ),
            cursor=cursor,
            stage=StageOutcome(kind=stage.kind, passed=False, code=result),
            detail=f"stage returned non-normal outcome {result!r} with no route",
        )

    def _advance_or_route(
        self,
        cursor: RunnerCursor,
        node: CompiledNode,
        stage: CompiledStage,
        outcome: str,
    ) -> tuple[str, str, RunnerCursor, str | None]:
        routed = stage.route_for(outcome)
        if routed is not None:
            routed_outcome = self._route_to(cursor, routed, stage, outcome)
            return (
                routed_outcome.status,
                routed_outcome.code,
                routed_outcome.cursor,
                routed_outcome.detail,
            )
        return self._fall_through(cursor, node, outcome)

    def _fall_through(
        self, cursor: RunnerCursor, node: CompiledNode, outcome: str
    ) -> tuple[str, str, RunnerCursor, str | None]:
        next_index = cursor.stage_index + 1
        if next_index < len(node.stages):
            return (
                RunnerStatus.ADVANCED,
                outcome,
                RunnerCursor(
                    node_id=cursor.node_id,
                    stage_index=next_index,
                    consumed_nodes=cursor.consumed_nodes,
                    dispatched_invocations=cursor.dispatched_invocations,
                    observations=cursor.observations,
                ),
                None,
            )
        consumed = (*cursor.consumed_nodes, cursor.node_id)
        return (
            RunnerStatus.GOAL_PASS,
            ProcedureRunnerCode.TERMINAL,
            RunnerCursor(
                node_id=cursor.node_id,
                stage_index=len(node.stages),
                consumed_nodes=consumed,
                dispatched_invocations=cursor.dispatched_invocations,
                observations=cursor.observations,
            ),
            "node declared no further stage and no route: the Run completes",
        )

    def _route_to(
        self,
        cursor: RunnerCursor,
        target: str,
        stage: CompiledStage,
        outcome: str,
    ) -> RunnerOutcome:
        target_node = self._procedure.node(target)
        if target_node is None:
            # Official semantics: an undeclared target is a terminal target.
            return RunnerOutcome(
                status=RunnerStatus.GOAL_PASS,
                code=ProcedureRunnerCode.TERMINAL,
                cursor=RunnerCursor(
                    node_id=cursor.node_id,
                    stage_index=cursor.stage_index,
                    consumed_nodes=cursor.consumed_nodes,
                    dispatched_invocations=cursor.dispatched_invocations,
                    observations=cursor.observations,
                ),
                stage=StageOutcome(kind=stage.kind, passed=True, code=outcome),
                detail=(
                    f"outcome {outcome!r} routes to terminal target {target!r}"
                ),
            )
        next_stage = self._procedure.first_stage(target)
        if next_stage is None:
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "route target declares no stage",
                details={"target": target},
            )
        return RunnerOutcome(
            status=RunnerStatus.ADVANCED,
            code=outcome,
            cursor=RunnerCursor(
                node_id=target,
                stage_index=0,
                consumed_nodes=cursor.consumed_nodes,
                dispatched_invocations=cursor.dispatched_invocations,
                observations=cursor.observations,
            ),
            stage=StageOutcome(kind=stage.kind, passed=True, code=outcome),
        )
