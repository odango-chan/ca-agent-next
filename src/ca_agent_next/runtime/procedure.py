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
* a route target that is not a declared node must be one of the reserved
  Invocation terminals the frozen Compiler /2 Check surface accepts
  (``SUCCEEDED`` / ``FAILED``): ``SUCCEEDED`` ends the Run as a goal pass and
  ``FAILED`` ends it as a failure. Any other undeclared target makes the
  compiled Procedure invalid instead of silently becoming a pass.

The Runner never dispatches anything itself. Every business Action goes through
the existing :class:`~ca_agent_next.runtime.action.ActionBoundary`, which already
owns Capability/Scope/Effect checks and the single PluginManager dispatch.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, NoReturn, Protocol

from .action import (
    ActionBoundary,
    ActionEffect,
    ActionOutcome,
    ActionRequest,
    ActionScope,
    ActionStatus,
)
from ..artifacts import ArtifactInput
from .observation_materials import (
    ObservationMaterialCode,
    ObservationMaterialError,
)

__all__ = [
    "PROCEDURE_RUNNER_CODES",
    "ActionDispatcher",
    "CompiledNode",
    "CompiledProcedure",
    "CompiledStage",
    "ParkedMutation",
    "ProcedureRunner",
    "ProcedureRunnerCode",
    "ProcedureRunnerError",
    "RunnerCursor",
    "RunnerOutcome",
    "RunnerStatus",
    "StageOutcome",
    "TERMINAL_TARGETS",
    "TerminalTarget",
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
    INPUT_UNBOUND = "RUNNER_INPUT_UNBOUND"
    MUTATION_GATEWAY_REQUIRED = "RUNNER_MUTATION_GATEWAY_REQUIRED"
    MUTATION_UNKNOWN = "RUNNER_MUTATION_UNKNOWN"
    MUTATION_NOT_COMMITTED = "RUNNER_MUTATION_NOT_COMMITTED"
    MUTATION_COMMITTED = "RUNNER_MUTATION_COMMITTED"
    MUTATION_IDENTITY_REQUIRED = "RUNNER_MUTATION_IDENTITY_REQUIRED"
    #: A MUTATION whose Owner outcome is "parked" (the Owner accepted the
    #: invocation but has not terminalised it and awaits an external SBI
    #: continuation). This is a WAITING state, not a failure.
    MUTATION_PARKED = "RUNNER_MUTATION_PARKED"
    #: A continuation woke the parked Run but the re-read Owner outcome is still
    #: not terminal: fail closed instead of advancing on an unknown commit.
    MUTATION_PARKED_UNRESOLVED = "RUNNER_MUTATION_PARKED_UNRESOLVED"
    #: Host-owned observation material required by a READ stage is missing / is
    #: not usable. Refused before any dispatch.
    OBSERVATION_MATERIAL_MISSING = "RUNNER_OBSERVATION_MATERIAL_MISSING"
    OBSERVATION_MATERIAL_INVALID = "RUNNER_OBSERVATION_MATERIAL_INVALID"
    TERMINAL = "RUNNER_TERMINAL"
    TERMINAL_FAILED = "RUNNER_TERMINAL_FAILED"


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
) -> NoReturn:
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
    #: Structured predicate declarations from the compiled artifact: predicate
    #: id plus the argument expressions the evaluator must resolve against the
    #: Run Context / prior observations. Business-agnostic data only.
    predicate_specs: tuple[tuple[str, tuple[str, ...]], ...] = ()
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
    inputs: dict[str, str] = {}
    for name, source in raw_inputs.items():
        # Never silently drop a malformed entry: an ignored input binding would
        # change what the Procedure can read without any diagnostic.
        if type(name) is not str or not name:
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "procedure.inputs names must be non-empty strings",
            )
        if type(source) is not str:
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "procedure.inputs sources must be strings",
                details={"input": name},
            )
        if not source.startswith("context."):
            # CA-SL 1.6.0 procedure.schema.json requires ^context\..+$
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "procedure.inputs source must be a context.* reference",
                details={"input": name, "source": source},
            )
        inputs[name] = source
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
        predicate_ids: list[str] = []
        predicate_specs: list[tuple[str, tuple[str, ...]]] = []
        for item in predicates:
            if type(item) is str:
                if not item:
                    _fail(
                        ProcedureRunnerCode.PROCEDURE_INVALID,
                        "predicate ids must be non-empty strings",
                        details={"node": node_id, "stage": kind},
                    )
                predicate_ids.append(item)
                predicate_specs.append((item, ()))
                continue
            if type(item) is not dict:
                _fail(
                    ProcedureRunnerCode.PROCEDURE_INVALID,
                    "predicate entries must be ids or {predicate, arguments}",
                    details={"node": node_id, "stage": kind},
                )
            predicate_id = item.get("predicate")
            if type(predicate_id) is not str or not predicate_id:
                _fail(
                    ProcedureRunnerCode.PROCEDURE_INVALID,
                    "predicate entry requires a non-empty predicate id",
                    details={"node": node_id, "stage": kind},
                )
            raw_expressions = item.get("arguments", [])
            if type(raw_expressions) is not list:
                _fail(
                    ProcedureRunnerCode.PROCEDURE_INVALID,
                    "predicate arguments must be a list",
                    details={"node": node_id, "stage": kind},
                )
            expressions: list[str] = []
            for expression in raw_expressions:
                if type(expression) is not str or not expression:
                    _fail(
                        ProcedureRunnerCode.PROCEDURE_INVALID,
                        "predicate argument expressions must be non-empty strings",
                        details={"node": node_id, "stage": kind},
                    )
                expressions.append(expression)
            predicate_specs.append((predicate_id, tuple(expressions)))
        if not predicate_specs:
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "predicate stage declares no usable predicate",
                details={"node": node_id, "stage": kind},
            )
        return CompiledStage(
            kind=kind,
            capability_id=capability_id,
            arguments=arguments,
            predicates=tuple(predicate_ids),
            predicate_specs=tuple(predicate_specs),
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
class TerminalTarget:
    """One reserved Invocation terminal route target and its Runner mapping.

    ``passed`` says whether the terminating stage may be recorded as passed;
    only ``SUCCEEDED`` may. ``unknown`` marks a terminal whose key fact is not
    determinable, so it can never be read as a pass either.
    """

    status: str
    code: str
    passed: bool
    unknown: bool = False


#: The only route targets the frozen Compiler /2 Check surface accepts in place
#: of a declared Node ID (``internal/sl16/procedure_check.go``:
#: ``terminalRouteTargets``). A compiled Procedure ends a Run by routing to one
#: of these; every other undeclared target is a defective Procedure, never an
#: implicit success.
TERMINAL_TARGETS: Mapping[str, TerminalTarget] = MappingProxyType(
    {
        "SUCCEEDED": TerminalTarget(
            status=RunnerStatus.GOAL_PASS,
            code=ProcedureRunnerCode.TERMINAL,
            passed=True,
        ),
        "FAILED": TerminalTarget(
            status=RunnerStatus.FAILED,
            code=ProcedureRunnerCode.TERMINAL_FAILED,
            passed=False,
        ),
    }
)


@dataclass(frozen=True, slots=True)
class ParkedMutation:
    """The mutation a Run is parked at while it waits for a continuation.

    It is recorded on the :class:`RunnerCursor` so the *same* Run can be resumed
    at exactly that mutation without re-dispatching it: the cursor already holds
    the ``dispatched_invocations`` attempt record and the Journal holds the
    original invocation; this value names that original invocation and the stage
    facts needed to re-read its Owner outcome.
    """

    node_id: str
    stage: str
    capability_id: str
    original_invocation_id: str
    code: str
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class RunnerCursor:
    """Durable position of one Run: node + next stage index + consumed nodes."""

    node_id: str
    stage_index: int
    consumed_nodes: tuple[str, ...] = ()
    dispatched_invocations: tuple[tuple[str, str], ...] = ()
    #: Observation records seen so far, keyed by
    #: ``node_id/stage/invocation_id`` so that the SAME Capability used by two
    #: different stages cannot overwrite or leak each other's evidence. Each
    #: record also carries the capability id for lookup convenience.
    observations: tuple[tuple[str, Mapping[str, Any]], ...] = ()
    #: Set when the Run is WAITING on a parked MUTATION; the cursor then sits at
    #: that operation stage and a continuation resumes it in place.
    parked: ParkedMutation | None = None

    def signature(self) -> tuple[Any, ...]:
        return (
            self.node_id,
            self.stage_index,
            self.consumed_nodes,
            self.dispatched_invocations,
            self.observations,
            self.parked,
        )

    def with_observation(
        self,
        capability_id: str,
        observation: Mapping[str, Any],
        *,
        invocation_id: str | None = None,
        stage: str | None = None,
        node_id: str | None = None,
    ) -> "RunnerCursor":
        record_node = node_id if node_id is not None else self.node_id
        record_stage = stage if stage is not None else self.observations_key_stage()
        key = "/".join(
            (record_node, record_stage, invocation_id or "no-invocation")
        )
        payload = dict(observation)
        payload["__capabilityId"] = capability_id
        payload["__node"] = record_node
        payload["__stage"] = record_stage
        payload["__invocationId"] = invocation_id
        merged = dict(self.observations)
        merged[key] = MappingProxyType(payload)
        return RunnerCursor(
            node_id=self.node_id,
            stage_index=self.stage_index,
            consumed_nodes=self.consumed_nodes,
            dispatched_invocations=self.dispatched_invocations,
            observations=tuple(sorted(merged.items())),
            parked=self.parked,
        )

    def observations_key_stage(self) -> str:
        return str(self.stage_index)

    def observations_for_capability(
        self, capability_id: str
    ) -> tuple[Mapping[str, Any], ...]:
        return tuple(
            payload
            for _key, payload in self.observations
            if payload.get("__capabilityId") == capability_id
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

    __slots__ = (
        "_boundary",
        "_correlation_id",
        "_gateway",
        "_mutation_identity",
        "_observation_materials",
        "_argument_binder",
        "_bound_inputs",
        "_predicates",
        "_procedure",
        "_scope",
        "_budget",
    )

    def __init__(
        self,
        *,
        procedure: CompiledProcedure,
        scope: ActionScope,
        boundary: ActionDispatcher,
        predicates: PredicateEvaluator,
        correlation_id: str,
        mutation_gateway: object | None = None,
        mutation_identity: object | None = None,
        max_actions: int | None = None,
        observation_materials: object | None = None,
        argument_binder: "Callable[[Mapping[str, Any], Mapping[str, Any], Mapping[str, Any]], Mapping[str, Any]] | None" = None,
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
        # The transaction correlation must be the ORIGINAL Event identity, not
        # the Run ID: SR-007 requires the Owner to see the event correlation.
        if type(correlation_id) is not str or not correlation_id.strip():
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "runner requires the original event correlation_id",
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
        self._correlation_id = correlation_id
        # Optional MUTATION closure (issue #214). When absent, a MUTATION stage
        # must not silently fall back to a plain ActionBoundary dispatch: that
        # would report Provider IPC success as if it were a commit.
        if mutation_gateway is not None:
            dispatch_mutation = getattr(mutation_gateway, "dispatch_mutation", None)
            if not callable(dispatch_mutation):
                _fail(
                    ProcedureRunnerCode.PROCEDURE_INVALID,
                    "mutation gateway does not implement dispatch_mutation",
                )
        self._gateway = mutation_gateway
        self._mutation_identity = mutation_identity
        # Optional Host-owned READ material seam (SR-010 M2). Absent/None means
        # "no private material", so every existing composition is unchanged.
        if observation_materials is not None:
            materials_for = getattr(observation_materials, "materials_for", None)
            if not callable(materials_for):
                _fail(
                    ProcedureRunnerCode.PROCEDURE_INVALID,
                    "observation materials source does not implement materials_for",
                )
        self._observation_materials = observation_materials
        # Generic Host-private argument resolution: a composition-root seam for
        # compiled cross-stage argument expressions (inputs.* and
        # <node>.operation.output.*). It carries no business knowledge; drivers
        # that do not need it leave it unset (literal compiled arguments).
        if argument_binder is not None and not callable(argument_binder):
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "argument_binder must be callable when provided",
            )
        self._argument_binder = argument_binder
        self._bound_inputs: Mapping[str, Any] = {}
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

    def bind_inputs(
        self, context: Mapping[str, Any]
    ) -> Mapping[str, Any]:
        """Bind each declared ``procedure.inputs`` entry from Run Context.

        ``procedure.inputs`` maps a Procedure input name to a ``context.<name>``
        source. Binding is exact: a declared source that the Run Context does not
        provide fails closed rather than resolving to nothing. This is deliberately
        separate from ``operation.arguments``: inputs are Context data, arguments
        are the explicit Callable payload.
        """
        if not isinstance(context, Mapping):
            _fail(
                ProcedureRunnerCode.PROCEDURE_INVALID,
                "Run Context must be a mapping",
            )
        bound: dict[str, Any] = {}
        for name, source in self._procedure.inputs.items():
            key = source[len("context.") :]
            if key not in context:
                _fail(
                    ProcedureRunnerCode.INPUT_UNBOUND,
                    "a declared Procedure input has no Run Context value",
                    details={"input": name, "source": source},
                )
            bound[name] = context[key]
        return MappingProxyType(bound)

    def advance(
        self,
        cursor: RunnerCursor,
        *,
        stage_evidence: Mapping[str, Any] | None = None,
        action_observations: Mapping[str, Any] | None = None,
        bound_inputs: Mapping[str, Any] | None = None,
    ) -> RunnerOutcome:
        """Execute exactly one stage at ``cursor`` and return the next position.

        Re-entry is idempotent for already-dispatched mutations: a cursor whose
        ``dispatched_invocations`` already records this node/stage never
        dispatches that mutation again.
        """
        if type(cursor) is not RunnerCursor:
            _fail(ProcedureRunnerCode.CURSOR_INVALID, "runner requires a RunnerCursor")
        self._bound_inputs = dict(bound_inputs or {})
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
        if cursor.parked is not None:
            parked = cursor.parked
            if (
                parked.node_id != cursor.node_id
                or parked.stage != stage.kind
                or parked.capability_id != (stage.capability_id or "")
            ):
                _fail(
                    ProcedureRunnerCode.CURSOR_INVALID,
                    "the parked mutation does not match the cursor position",
                    details={"node": cursor.node_id, "stage": stage.kind},
                )
            # Re-entering a parked cursor without a continuation is idempotent:
            # it must never re-dispatch the parked mutation.
            return RunnerOutcome(
                status=RunnerStatus.WAITING,
                code=ProcedureRunnerCode.MUTATION_PARKED,
                cursor=cursor,
                stage=StageOutcome(
                    kind=stage.kind, passed=False, code=parked.code
                ),
                detail=parked.detail,
            )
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
                # A WAITING outcome additionally carries the parked record that the
                # same-Run continuation must resume from.
                delivered = (
                    outcome.cursor
                    if outcome.status == RunnerStatus.WAITING
                    else attempted
                )
                return RunnerOutcome(
                    status=outcome.status,
                    code=outcome.code,
                    cursor=delivered,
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
                    stage.capability_id or "",
                    action_outcome.observation,
                    invocation_id=action_outcome.invocation_id,
                    stage=stage.kind,
                    node_id=cursor.node_id,
                )
            return self._advance_after_action(
                advanced, stage, action_outcome, passed_code=outcome.stage.code
            )

        outcome = self._run_predicate_stage(
            cursor, node, stage, observations, evidence, bound_inputs or {}
        )
        return outcome

    def _run_mutation_stage(
        self,
        cursor: RunnerCursor,
        stage: CompiledStage,
        arguments: Mapping[str, Any],
    ) -> RunnerOutcome:
        """Dispatch one MUTATION through the gateway and require COMMITTED.

        A Provider IPC success (ActionBoundary Observation) is NOT a commit. Only
        authoritative Owner evidence produces COMMITTED; UNKNOWN stops the Run and
        must never be treated as progress or retried blindly.
        """
        identity = self._mutation_identity
        builder = getattr(identity, "for_stage", None) if identity is not None else None
        if not callable(builder):
            return RunnerOutcome(
                status=RunnerStatus.REJECTED,
                code=ProcedureRunnerCode.MUTATION_IDENTITY_REQUIRED,
                cursor=cursor,
                detail=(
                    "a MUTATION stage requires a mutation identity source that can "
                    "describe the journaled original invocation"
                ),
            )
        capability_id = stage.capability_id or ""
        try:
            mutation_identity = builder(
                run_id=self._scope.run_id,
                skill_id=self._scope.skill_id,
                node_id=cursor.node_id,
                stage=stage.kind,
                capability_id=capability_id,
                catalog_generation=self._scope.catalog_generation,
                correlation_id=self._correlation_id,
            )
        except Exception as exc:  # noqa: BLE001 - identity defects fail closed
            return RunnerOutcome(
                status=RunnerStatus.REJECTED,
                code=ProcedureRunnerCode.MUTATION_IDENTITY_REQUIRED,
                cursor=cursor,
                detail=f"mutation identity could not be built: {type(exc).__name__}",
            )
        try:
            result = self._gateway.dispatch_mutation(  # type: ignore[union-attr]
                identity=mutation_identity,
                scope=self._scope,
                arguments=arguments,
            )
        except Exception as exc:  # noqa: BLE001 - gateway defects fail closed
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
                detail=f"mutation gateway failed: {type(exc).__name__}",
            )
        if self._budget is not None:
            self._budget -= 1
        owner_outcome = getattr(result, "owner_outcome", None)
        status = getattr(owner_outcome, "status", None)
        journal_entry = getattr(result, "journal_entry", None)
        original_invocation_id = getattr(
            journal_entry, "original_invocation_id", None
        )
        if bool(getattr(result, "parked", False)) or status == "PARKED":
            # The Owner accepted this invocation but has not terminalised it: it
            # is parked awaiting an external SBI continuation. This is NOT a
            # failure and NOT a commit. Keep the cursor (and its ATTEMPTED record)
            # at the same mutation and hand the Run to the WAITING state so the
            # same Run can be resumed without re-dispatching.
            if not isinstance(original_invocation_id, str) or not original_invocation_id:
                return RunnerOutcome(
                    status=RunnerStatus.FAILED,
                    code=ProcedureRunnerCode.MUTATION_UNKNOWN,
                    cursor=cursor,
                    stage=StageOutcome(
                        kind=stage.kind, passed=False, unknown=True, code=str(status)
                    ),
                    detail=(
                        "a parked mutation must name the journaled original "
                        "invocation; none was recorded"
                    ),
                )
            parked_cursor = RunnerCursor(
                node_id=cursor.node_id,
                stage_index=cursor.stage_index,
                consumed_nodes=cursor.consumed_nodes,
                dispatched_invocations=cursor.dispatched_invocations,
                observations=cursor.observations,
                parked=ParkedMutation(
                    node_id=cursor.node_id,
                    stage=stage.kind,
                    capability_id=capability_id,
                    original_invocation_id=original_invocation_id,
                    code=ProcedureRunnerCode.MUTATION_PARKED,
                    detail=getattr(result, "detail", None),
                ),
            )
            return RunnerOutcome(
                status=RunnerStatus.WAITING,
                code=ProcedureRunnerCode.MUTATION_PARKED,
                cursor=parked_cursor,
                stage=StageOutcome(
                    kind=stage.kind,
                    passed=False,
                    code=ProcedureRunnerCode.MUTATION_PARKED,
                ),
                action=getattr(result, "outcome", None),
                detail=(
                    "the Owner outcome is parked awaiting an external "
                    "continuation; the Run waits at this mutation"
                ),
            )
        if status == "COMMITTED":
            outcome = ActionOutcome(
                status=ActionStatus.OBSERVATION,
                code=ProcedureRunnerCode.MUTATION_COMMITTED,
                capability_id=capability_id,
                # The Journal's original invocation is the ONLY id this mutation
                # was dispatched under; keep it on the observation so later
                # stages/recovery can trace the exact Owner receipt.
                invocation_id=original_invocation_id,
                observation=getattr(result, "observation", None),
            )
            # Continue through the normal stage machine so routing/terminal
            # handling is identical to a READ stage; only the positive evidence
            # differs. The stage keeps its COMMITTED code so callers can prove
            # the stage was not passed on IPC success alone.
            stepped = self._advance_after_action(
                cursor, stage, outcome, passed_code=ProcedureRunnerCode.MUTATION_COMMITTED
            )
            return stepped
        gateway_code = getattr(result, "code", None)
        if gateway_code == "MUTATION_REJECTED":
            # The boundary refused before dispatch: this is a rejection, not an
            # unknown Owner state.
            return RunnerOutcome(
                status=RunnerStatus.REJECTED,
                code=ProcedureRunnerCode.ACTION_REJECTED,
                cursor=cursor,
                stage=StageOutcome(
                    kind=stage.kind,
                    passed=False,
                    code=getattr(getattr(result, "outcome", None), "code", None),
                ),
                detail="the action boundary rejected the mutation before dispatch",
            )
        if status == "NOT_COMMITTED":
            return RunnerOutcome(
                status=RunnerStatus.REJECTED,
                code=ProcedureRunnerCode.MUTATION_NOT_COMMITTED,
                cursor=cursor,
                stage=StageOutcome(
                    kind=stage.kind, passed=False, code=status
                ),
                detail="the Owner proved the mutation was not committed",
            )
        # UNKNOWN (or any unexpected status): stop. Never retry, never advance.
        return RunnerOutcome(
            status=RunnerStatus.FAILED,
            code=ProcedureRunnerCode.MUTATION_UNKNOWN,
            cursor=cursor,
            stage=StageOutcome(
                kind=stage.kind, passed=False, unknown=True, code=str(status)
            ),
            detail=(
                "the Owner outcome is UNKNOWN; the Run stops and must not be "
                "blindly retried or advanced"
            ),
        )

    def _resolve_observation_materials(
        self,
        cursor: RunnerCursor,
        stage: CompiledStage,
    ) -> RunnerOutcome | tuple[ArtifactInput, ...]:
        """Resolve the Host-owned private material a READ stage needs.

        Returns either the validated material tuple (possibly empty) or a
        fail-closed :class:`RunnerOutcome` that the caller returns *before* any
        dispatch. The Runner itself never reads files or paths: it asks the
        injected Host-owned source only with Host facts.
        """
        source = self._observation_materials
        if source is None:
            return ()
        capability_id = stage.capability_id or ""
        try:
            resolved = source.materials_for(  # type: ignore[union-attr]
                capability_id=capability_id,
                run_id=self._scope.run_id,
                skill_id=self._scope.skill_id,
                node_id=cursor.node_id,
                stage=stage.kind,
                catalog_generation=self._scope.catalog_generation,
                correlation_id=self._correlation_id,
            )
        except ObservationMaterialError as exc:
            code = (
                ProcedureRunnerCode.OBSERVATION_MATERIAL_MISSING
                if exc.code == ObservationMaterialCode.MISSING
                else ProcedureRunnerCode.OBSERVATION_MATERIAL_INVALID
            )
            return RunnerOutcome(
                status=RunnerStatus.REJECTED,
                code=code,
                cursor=cursor,
                stage=StageOutcome(
                    kind=stage.kind, passed=False, code=exc.code
                ),
                detail=f"{exc.code}: no dispatch was attempted",
            )
        except Exception as exc:  # noqa: BLE001 - source defects fail closed
            return RunnerOutcome(
                status=RunnerStatus.REJECTED,
                code=ProcedureRunnerCode.OBSERVATION_MATERIAL_INVALID,
                cursor=cursor,
                stage=StageOutcome(kind=stage.kind, passed=False),
                detail=(
                    "the observation materials source failed: "
                    f"{type(exc).__name__}"
                ),
            )
        if resolved is None:
            return ()
        if not isinstance(resolved, Mapping):
            return RunnerOutcome(
                status=RunnerStatus.REJECTED,
                code=ProcedureRunnerCode.OBSERVATION_MATERIAL_INVALID,
                cursor=cursor,
                stage=StageOutcome(kind=stage.kind, passed=False),
                detail="observation materials must be a slot -> ArtifactInput mapping",
            )
        materials: list[ArtifactInput] = []
        seen: set[str] = set()
        for slot, material in resolved.items():
            if (
                not isinstance(slot, str)
                or not slot.strip()
                or type(material) is not ArtifactInput
                or material.slot != slot
                or not isinstance(material.media_type, str)
                or not material.media_type.strip()
                or not isinstance(material.data, (bytes, bytearray, memoryview))
            ):
                return RunnerOutcome(
                    status=RunnerStatus.REJECTED,
                    code=ProcedureRunnerCode.OBSERVATION_MATERIAL_INVALID,
                    cursor=cursor,
                    stage=StageOutcome(kind=stage.kind, passed=False),
                    detail="an observation material value is malformed",
                )
            if slot in seen:
                return RunnerOutcome(
                    status=RunnerStatus.REJECTED,
                    code=ProcedureRunnerCode.OBSERVATION_MATERIAL_INVALID,
                    cursor=cursor,
                    stage=StageOutcome(kind=stage.kind, passed=False),
                    detail="an observation material slot appears more than once",
                )
            seen.add(slot)
            materials.append(material)
        return tuple(sorted(materials, key=lambda item: item.slot))

    def resume_parked(
        self,
        cursor: RunnerCursor,
        *,
        owner_outcome_status: str,
    ) -> RunnerOutcome:
        """Terminalise a parked MUTATION with its re-read Owner outcome.

        This is the same-Run continuation: the cursor must still point at the
        mutation the Run parked on, the Journal already holds the ATTEMPTED
        original invocation, and nothing is re-dispatched. ``COMMITTED`` advances
        through the normal stage machine; ``NOT_COMMITTED`` is rejected;
        anything still not terminal fails closed with its own code.
        """
        if type(cursor) is not RunnerCursor:
            _fail(ProcedureRunnerCode.CURSOR_INVALID, "runner requires a RunnerCursor")
        parked = cursor.parked
        if type(parked) is not ParkedMutation:
            _fail(
                ProcedureRunnerCode.CURSOR_INVALID,
                "resume_parked requires a cursor parked at a mutation",
            )
        node = self._procedure.node(parked.node_id)
        if node is None or node.node_id != cursor.node_id:
            _fail(
                ProcedureRunnerCode.CURSOR_INVALID,
                "the parked mutation does not match a declared node",
                details={"node": parked.node_id},
            )
        if not 0 <= cursor.stage_index < len(node.stages):
            _fail(
                ProcedureRunnerCode.CURSOR_INVALID,
                "the parked cursor stage index is outside the node",
            )
        stage = node.stages[cursor.stage_index]
        if (
            stage.kind != "operation"
            or stage.kind != parked.stage
            or (stage.capability_id or "") != parked.capability_id
        ):
            _fail(
                ProcedureRunnerCode.CURSOR_INVALID,
                "the cursor is not parked at the recorded mutation stage",
                details={"node": parked.node_id},
            )
        cleared = RunnerCursor(
            node_id=cursor.node_id,
            stage_index=cursor.stage_index,
            consumed_nodes=cursor.consumed_nodes,
            dispatched_invocations=cursor.dispatched_invocations,
            observations=cursor.observations,
            parked=None,
        )
        if owner_outcome_status == "COMMITTED":
            outcome = ActionOutcome(
                status=ActionStatus.OBSERVATION,
                code=ProcedureRunnerCode.MUTATION_COMMITTED,
                capability_id=parked.capability_id,
                invocation_id=parked.original_invocation_id,
            )
            return self._advance_after_action(
                cleared,
                stage,
                outcome,
                passed_code=ProcedureRunnerCode.MUTATION_COMMITTED,
            )
        if owner_outcome_status == "NOT_COMMITTED":
            return RunnerOutcome(
                status=RunnerStatus.REJECTED,
                code=ProcedureRunnerCode.MUTATION_NOT_COMMITTED,
                cursor=cleared,
                stage=StageOutcome(
                    kind=stage.kind, passed=False, code="NOT_COMMITTED"
                ),
                detail=(
                    "the Owner proved the parked mutation was not committed; the "
                    "Run fails closed"
                ),
            )
        return RunnerOutcome(
            status=RunnerStatus.FAILED,
            code=ProcedureRunnerCode.MUTATION_PARKED_UNRESOLVED,
            cursor=cursor,
            stage=StageOutcome(
                kind=stage.kind,
                passed=False,
                unknown=True,
                code=str(owner_outcome_status),
            ),
            detail=(
                "the continuation resumed the parked mutation but its re-read "
                "Owner outcome is still not terminal; the Run fails closed"
            ),
        )

    def _advance_after_action(
        self,
        cursor: RunnerCursor,
        stage: CompiledStage,
        action_outcome: ActionOutcome,
        *,
        passed_code: str | None,
    ) -> RunnerOutcome:
        """Advance after a successful action stage, preserving stage evidence.

        Routing and terminal handling are shared by READ and MUTATION stages so
        the two can never diverge; only the evidence code differs.
        """
        node = self._procedure.node(cursor.node_id)
        assert node is not None
        passed = StageOutcome(
            kind=stage.kind,
            passed=True,
            code=passed_code,
            action=action_outcome,
            observation=action_outcome.observation,
        )
        routed = stage.route_for(stage.normal_outcome)
        if routed is not None:
            routed_outcome = self._route_to(
                cursor, routed, stage, stage.normal_outcome
            )
            # A route may deliberately terminate the Run as a failure even
            # though this stage itself produced positive evidence. The terminal
            # must never be reported as a passed stage; keep the Action evidence
            # so the success of the stage remains traceable without claiming a
            # goal pass.
            stage_outcome = passed
            routed_stage = routed_outcome.stage
            if routed_stage is not None and not routed_stage.passed:
                stage_outcome = StageOutcome(
                    kind=stage.kind,
                    passed=False,
                    unknown=routed_stage.unknown,
                    code=routed_stage.code,
                    action=action_outcome,
                    observation=action_outcome.observation,
                )
            return RunnerOutcome(
                status=routed_outcome.status,
                code=routed_outcome.code,
                cursor=routed_outcome.cursor,
                stage=stage_outcome,
                action=action_outcome,
                detail=routed_outcome.detail,
            )
        fallthrough = self._fall_through(cursor, node, stage.normal_outcome)
        return RunnerOutcome(
            status=fallthrough[0],
            code=fallthrough[1],
            cursor=fallthrough[2],
            stage=passed,
            action=action_outcome,
            detail=fallthrough[3],
        )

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
        binder = self._argument_binder
        if binder is not None:
            bound_arguments = binder(
                arguments,
                dict(self._bound_inputs),
                dict(cursor.observations),
            )
            if not isinstance(bound_arguments, Mapping):
                _fail(
                    ProcedureRunnerCode.PROCEDURE_INVALID,
                    "argument_binder must return a mapping",
                )
            arguments = dict(bound_arguments)
        if stage.kind == "operation":
            # F1: a MUTATION stage has exactly one legal path — the Mutation
            # Gateway (journal-before-dispatch + Owner evidence). There is NO
            # fallback to a plain ActionBoundary dispatch: doing that would report
            # Provider IPC success as if it were a commit and would advance the
            # Run without a journaled original invocation.
            if self._gateway is None:
                return RunnerOutcome(
                    status=RunnerStatus.REJECTED,
                    code=ProcedureRunnerCode.MUTATION_GATEWAY_REQUIRED,
                    cursor=cursor,
                    stage=StageOutcome(kind=stage.kind, passed=False),
                    detail=(
                        "a MUTATION stage requires the MutationGateway; the Runner "
                        "never falls back to a plain Action dispatch"
                    ),
                )
            return self._run_mutation_stage(cursor, stage, arguments)
        # An observation stage is a READ. The request states that Effect and the
        # boundary enforces it against the validated Assurance binding; a binding
        # whose Effect is MUTATION is refused before Plugin IPC.
        material_outcome = self._resolve_observation_materials(cursor, stage)
        if isinstance(material_outcome, RunnerOutcome):
            return material_outcome
        artifact_inputs = material_outcome
        request = ActionRequest(
            run_id=self._scope.run_id,
            catalog_generation=self._scope.catalog_generation,
            skill_id=self._scope.skill_id,
            capability_id=capability_id,
            effect=ActionEffect.READ,
            arguments=arguments,
            correlation_id=self._correlation_id,
            artifact_inputs=artifact_inputs,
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
        bound_inputs: Mapping[str, Any] | None = None,
    ) -> RunnerOutcome:
        merged_observations = dict(cursor.observations)
        merged_observations.update(observations)
        try:
            predicate_evidence = dict(evidence)
            # The compiled artifact's declared predicate ids + argument
            # expressions are Host-owned procedure facts, never caller data.
            # An evaluator opts in explicitly (``supports_predicate_specs``);
            # the create leg's documented receipt-gated double stays unchanged.
            if getattr(self._predicates, "supports_predicate_specs", False):
                predicate_evidence["predicateSpecs"] = tuple(stage.predicate_specs)
            result = self._predicates.evaluate(
                run_id=self._scope.run_id,
                node_id=cursor.node_id,
                kind=stage.kind,
                predicates=stage.predicates,
                action_observations=MappingProxyType(merged_observations),
                stage_evidence=MappingProxyType(predicate_evidence),
                inputs=MappingProxyType(dict(bound_inputs or {})),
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
            # ``_advance_or_route`` owns the stage outcome too: a normal outcome
            # that an explicit route sends to a failure terminal must not leave
            # this stage recorded as passed.
            return self._advance_or_route(cursor, node, stage, result)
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
    ) -> RunnerOutcome:
        routed = stage.route_for(outcome)
        if routed is not None:
            return self._route_to(cursor, routed, stage, outcome)
        status, code, next_cursor, detail = self._fall_through(
            cursor, node, outcome
        )
        return RunnerOutcome(
            status=status,
            code=code,
            cursor=next_cursor,
            stage=StageOutcome(kind=stage.kind, passed=True, code=outcome),
            detail=detail,
        )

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
            # A compiled Procedure ends the Run by routing to a reserved
            # Invocation terminal. Only the terminals the frozen Compiler /2
            # Check surface accepts are allowed; any other undeclared target is
            # a defective Procedure (typo or unsupported token) and must fail
            # closed instead of being read as an implicit goal pass.
            terminal = TERMINAL_TARGETS.get(target)
            if terminal is None:
                _fail(
                    ProcedureRunnerCode.PROCEDURE_INVALID,
                    "route target is neither a declared node nor a reserved "
                    "invocation terminal",
                    details={
                        "node": cursor.node_id,
                        "stage": stage.kind,
                        "outcome": outcome,
                        "target": target,
                    },
                )
            return RunnerOutcome(
                status=terminal.status,
                code=terminal.code,
                cursor=RunnerCursor(
                    node_id=cursor.node_id,
                    stage_index=cursor.stage_index,
                    consumed_nodes=cursor.consumed_nodes,
                    dispatched_invocations=cursor.dispatched_invocations,
                    observations=cursor.observations,
                ),
                stage=StageOutcome(
                    kind=stage.kind,
                    passed=terminal.passed,
                    unknown=terminal.unknown,
                    code=outcome,
                ),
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
