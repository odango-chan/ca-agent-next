"""SR-008 垂直切片所需的最小 Runtime Action Boundary。

本模块只固定 AC-008-01 / AC-008-04 恰好需要的一条缝：

- 由唯一 Plugin Manager 派发的业务 Capability Action；
- 授权检查（当前 Run 的 Capability Scope）与 Capability → Callable 绑定查找
  都在 Plugin IPC 之前完成；
- 拒绝是稳定结果对象，不抛异常、不派发、不改变任何 Run。

明确不在本模块内（属于 SR-007，仍为 DRAFT，未在此实施）：

- Deterministic Procedure Engine 与 LLM-guided 的统一完整 Action Request DTO；
- kind / Effect / Owner Receipt / Commit Proof / UNKNOWN / Reconcile；
- Host ``host.skill-resource.read`` / ``host.skill-script.execute`` system
  Capability 的 Host-owned 执行；
- Artifact、deadline、预算、Invocation 私有 backend ID 的完整语义。

本模块不创建第二个 Plugin Manager、Tool Registry、Codec Manager 或 IPC。
``ActionBoundary`` 的 ``capability_bindings`` 只是一份只读的
Capability → Callable 绑定视图；本切片没有 Compiler 产物，组合根默认注入
空映射，因此 SKILL.md-only Skill 的业务 Scope 为空，任何业务 Tool Action
都会在 IPC 前以 ``CAPABILITY_OUT_OF_SCOPE`` 拒绝。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from ..contracts import JSONValue, is_json_value
from ..plugins import PluginError, PluginManager, ToolStatus
from ..skills import (
    SYSTEM_CAPABILITY_RESOURCE_READ,
    SYSTEM_CAPABILITY_SCRIPT_EXECUTE,
    ResolverRun,
    SkillImportCandidate,
)

__all__ = [
    "ACTION_REJECTION_CODES",
    "ACTION_STATUSES",
    "ActionBoundary",
    "ActionOutcome",
    "ActionRejectionCode",
    "ActionRequest",
    "ActionScope",
    "ActionStatus",
]


class ActionStatus:
    """Action 结果的稳定状态集合。"""

    OBSERVATION = "observation"
    REJECTED = "rejected"
    FAILED = "failed"


ACTION_STATUSES = frozenset(
    value
    for name, value in vars(ActionStatus).items()
    if name.isupper() and isinstance(value, str)
)


class ActionRejectionCode:
    """Action Boundary 的稳定拒绝/失败码（只作为字符串常量集合）。"""

    REQUEST_INVALID = "ACTION_REQUEST_INVALID"
    SCOPE_INVALID = "ACTION_SCOPE_INVALID"
    SCOPE_MISMATCH = "ACTION_SCOPE_MISMATCH"
    CAPABILITY_OUT_OF_SCOPE = "CAPABILITY_OUT_OF_SCOPE"
    CAPABILITY_NOT_BOUND = "CAPABILITY_NOT_BOUND"
    SYSTEM_CAPABILITY_NOT_ROUTED = "SYSTEM_CAPABILITY_NOT_ROUTED"
    PROVIDER_NOT_READY = "ACTION_PROVIDER_NOT_READY"
    PROVIDER_UNAVAILABLE = "ACTION_PROVIDER_UNAVAILABLE"
    PROVIDER_FAILED = "ACTION_PROVIDER_FAILED"
    OBSERVED = "ACTION_OBSERVED"


ACTION_REJECTION_CODES = frozenset(
    value
    for name, value in vars(ActionRejectionCode).items()
    if name.isupper() and isinstance(value, str)
)

_OBSERVATION_CODE = ActionRejectionCode.OBSERVED


@dataclass(frozen=True)
class ActionRequest:
    """一次经 Runtime 提交的业务 Capability Action。

    字段含义是 F04 §3 的概念子集：``run_id`` / ``catalog_generation`` /
    ``skill_id`` 固定本次 Run，``capability_id`` 是模型可见的 Skill-facing
    Capability ID；``arguments`` 只接受 JSON object。模型不能提供 Callable ID。
    """

    run_id: str
    catalog_generation: int
    skill_id: str
    capability_id: str
    arguments: Mapping[str, JSONValue]
    correlation_id: str


@dataclass(frozen=True)
class ActionScope:
    """一个已绑定 Run 的固定 Action Scope。

    ``business_capabilities`` 是当前 Skill 已授权的业务 Capability 集合；
    SKILL.md-only Package 没有 Assurance Artifact，因此该集合恒为空。
    ``system_capabilities`` 是 Host-owned system Capability 集合；本切片不执行
    它们，只用于把该请求与业务 Capability 明确区分后拒绝。
    """

    run_id: str
    skill_id: str
    catalog_generation: int
    business_capabilities: frozenset[str]
    system_capabilities: frozenset[str]

    @classmethod
    def for_skill(
        cls,
        run: ResolverRun,
        candidate: SkillImportCandidate,
    ) -> ActionScope:
        """从 SR-006 的绑定 Run 与已驻留 candidate 派生最小 Scope。

        本切片只支持 SKILL.md-only Skill：``has_assurance`` 为真时必须
        fail-closed，不能把缺失的 Compiler Binding 当成空授权继续执行。
        """
        if type(run) is not ResolverRun:
            raise ValueError("action scope requires a ResolverRun")
        if type(candidate) is not SkillImportCandidate:
            raise ValueError("action scope requires a SkillImportCandidate")
        if candidate.has_assurance is not False:
            raise ValueError(
                "this slice only supports SKILL.md-only skill scopes"
            )
        if run.skill_id != candidate.skill_id:
            raise ValueError("run skill does not match the bound candidate")
        return cls(
            run_id=run.run_id,
            skill_id=run.skill_id,
            catalog_generation=run.catalog_generation,
            business_capabilities=frozenset(),
            system_capabilities=frozenset(candidate.exposed_system_capabilities),
        )

    @classmethod
    def for_assurance(
        cls,
        run: ResolverRun,
        assurance: object,
    ) -> "ActionScope":
        """Derive the Scope from an already-validated Assurance projection.

        This is the ONLY way an assured Skill receives a business Capability
        Scope. The projection is the authority: the Scope is exactly its compiled
        binding set, so neither a Skill, a model, nor the Mutation Gateway can
        widen it.

        Fail-closed on any inconsistency: a Run that did not pin this exact
        Assurance (by digest), a Skill mismatch, or an empty Capability Scope.
        """
        if type(run) is not ResolverRun:
            raise ValueError("action scope requires a ResolverRun")
        # Imported lazily so the runtime package stays importable without the
        # skills Assurance module being present.
        from ..skills._assurance import ValidatedAssurance, assurance_digest

        if type(assurance) is not ValidatedAssurance:
            raise ValueError(
                "assured action scope requires a validated Assurance projection"
            )
        if run.skill_id != assurance.skill_id:
            raise ValueError("run skill does not match the validated Assurance")
        pinned = getattr(run, "assurance_digest", None)
        if pinned != assurance_digest(assurance):
            # A Run bound before this Assurance, or to a different one, must never
            # inherit a newer Scope.
            raise ValueError(
                "run did not pin this Assurance; refusing to derive a scope"
            )
        capabilities = assurance.business_capability_ids
        if not capabilities:
            raise ValueError(
                "validated Assurance grants no business Capability Scope"
            )
        return cls(
            run_id=run.run_id,
            skill_id=run.skill_id,
            catalog_generation=run.catalog_generation,
            business_capabilities=frozenset(capabilities),
            system_capabilities=frozenset(
                (SYSTEM_CAPABILITY_RESOURCE_READ, SYSTEM_CAPABILITY_SCRIPT_EXECUTE)
            ),
        )


@dataclass(frozen=True)
class ActionOutcome:
    """Action Boundary 的稳定结果；拒绝时 ``invocation_id`` 必为空。"""

    status: str
    code: str
    capability_id: str | None = None
    invocation_id: str | None = None
    observation: Mapping[str, JSONValue] | None = None
    detail: str | None = None


def _non_blank(value: object) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _rejected(
    code: str,
    *,
    capability_id: str | None = None,
    detail: str | None = None,
) -> ActionOutcome:
    return ActionOutcome(
        status=ActionStatus.REJECTED,
        code=code,
        capability_id=capability_id,
        detail=detail,
    )


class ActionBoundary:
    """唯一 Runtime Action Boundary 的最小切片。

    ``capability_bindings`` 是只读的 Capability → Callable 视图；不提供注册、
    列举或生命周期 API。派发只调用注入的唯一 ``PluginManager``，不建立第二
    套 Plugin/Tool 管理。
    """

    __slots__ = ("_capability_bindings", "_plugin_id", "_plugin_manager")

    def __init__(
        self,
        plugin_manager: PluginManager,
        *,
        plugin_id: str,
        capability_bindings: Mapping[str, str] | None = None,
    ) -> None:
        if type(plugin_manager) is not PluginManager:
            raise ValueError("action boundary requires a PluginManager")
        if not _non_blank(plugin_id):
            raise ValueError("action boundary requires a non-empty plugin ID")
        bindings: dict[str, str] = {}
        if capability_bindings is not None:
            if not isinstance(capability_bindings, Mapping):
                raise ValueError("capability bindings must be a mapping")
            for capability_id, callable_id in capability_bindings.items():
                if not _non_blank(capability_id) or not _non_blank(callable_id):
                    raise ValueError(
                        "capability bindings must map non-empty strings to "
                        "non-empty Callable IDs"
                    )
                bindings[capability_id] = callable_id
        self._plugin_manager = plugin_manager
        self._plugin_id = plugin_id
        self._capability_bindings = MappingProxyType(bindings)

    @property
    def plugin_id(self) -> str:
        return self._plugin_id

    def dispatch(
        self,
        request: ActionRequest,
        scope: ActionScope,
    ) -> ActionOutcome:
        """校验并派发一次业务 Capability Action。

        所有拒绝都发生在 ``PluginManager.invoke_tool`` 之前；拒绝路径的 Tool
        dispatch / IPC 计数必须为 0。
        """
        invalid = _validate_request(request)
        if invalid is not None:
            return invalid
        invalid = _validate_scope(scope)
        if invalid is not None:
            return invalid
        assert isinstance(request, ActionRequest)
        assert isinstance(scope, ActionScope)

        if (
            request.run_id != scope.run_id
            or request.skill_id != scope.skill_id
            or request.catalog_generation != scope.catalog_generation
        ):
            return _rejected(
                ActionRejectionCode.SCOPE_MISMATCH,
                capability_id=request.capability_id,
                detail="action request does not match the bound run scope",
            )

        capability_id = request.capability_id
        if capability_id in scope.system_capabilities:
            return _rejected(
                ActionRejectionCode.SYSTEM_CAPABILITY_NOT_ROUTED,
                capability_id=capability_id,
                detail="Host-owned system capabilities are outside this slice",
            )
        if capability_id not in scope.business_capabilities:
            return _rejected(
                ActionRejectionCode.CAPABILITY_OUT_OF_SCOPE,
                capability_id=capability_id,
                detail="capability is not authorized for this run's skill scope",
            )

        callable_id = self._capability_bindings.get(capability_id)
        if callable_id is None:
            return _rejected(
                ActionRejectionCode.CAPABILITY_NOT_BOUND,
                capability_id=capability_id,
                detail="no published callable binding exists for this capability",
            )

        try:
            extensions = self._plugin_manager.extensions(self._plugin_id)
        except PluginError as exc:
            return _rejected(
                ActionRejectionCode.PROVIDER_NOT_READY,
                capability_id=capability_id,
                detail=exc.code,
            )
        if "tools" not in extensions:
            return _rejected(
                ActionRejectionCode.PROVIDER_NOT_READY,
                capability_id=capability_id,
                detail="plugin manager has no READY tools extension",
            )

        try:
            outcome = self._plugin_manager.invoke_tool(
                self._plugin_id,
                callable_id,
                request.arguments,
            )
        except PluginError as exc:
            return _rejected(
                ActionRejectionCode.PROVIDER_UNAVAILABLE,
                capability_id=capability_id,
                detail=exc.code,
            )

        if outcome.status is ToolStatus.RESULT:
            observation = outcome.result
            try:
                valid_observation = (
                    isinstance(observation, Mapping)
                    and is_json_value(observation)
                )
            except Exception:  # noqa: BLE001 - Provider 返回值不能中断拒绝路径
                valid_observation = False
            if not valid_observation:
                return ActionOutcome(
                    status=ActionStatus.FAILED,
                    code=ActionRejectionCode.PROVIDER_FAILED,
                    capability_id=capability_id,
                    invocation_id=outcome.invocation_id,
                    detail="tool result is not a JSON object",
                )
            return ActionOutcome(
                status=ActionStatus.OBSERVATION,
                code=_OBSERVATION_CODE,
                capability_id=capability_id,
                invocation_id=outcome.invocation_id,
                observation=dict(observation),
            )
        return ActionOutcome(
            status=ActionStatus.FAILED,
            code=ActionRejectionCode.PROVIDER_FAILED,
            capability_id=capability_id,
            invocation_id=outcome.invocation_id,
            detail=outcome.status.value,
        )


def _validate_request(request: object) -> ActionOutcome | None:
    if type(request) is not ActionRequest:
        return _rejected(
            ActionRejectionCode.REQUEST_INVALID,
            detail="action request must be an ActionRequest",
        )
    for field_name, value in (
        ("run_id", request.run_id),
        ("skill_id", request.skill_id),
        ("capability_id", request.capability_id),
        ("correlation_id", request.correlation_id),
    ):
        if not _non_blank(value):
            return _rejected(
                ActionRejectionCode.REQUEST_INVALID,
                detail=f"{field_name} must be a non-empty string",
            )
    generation = request.catalog_generation
    if type(generation) is not int or generation < 0:
        return _rejected(
            ActionRejectionCode.REQUEST_INVALID,
            detail="catalog_generation must be a non-negative integer",
        )
    if not isinstance(request.arguments, Mapping):
        return _rejected(
            ActionRejectionCode.REQUEST_INVALID,
            capability_id=request.capability_id,
            detail="arguments must be a JSON object",
        )
    try:
        valid_arguments = is_json_value(request.arguments)
    except Exception:
        valid_arguments = False
    if not valid_arguments:
        return _rejected(
            ActionRejectionCode.REQUEST_INVALID,
            capability_id=request.capability_id,
            detail="arguments must be a JSON object",
        )
    return None


def _validate_scope(scope: object) -> ActionOutcome | None:
    if type(scope) is not ActionScope:
        return _rejected(
            ActionRejectionCode.SCOPE_INVALID,
            detail="action scope must be an ActionScope",
        )
    for field_name, value in (
        ("run_id", scope.run_id),
        ("skill_id", scope.skill_id),
    ):
        if not _non_blank(value):
            return _rejected(
                ActionRejectionCode.SCOPE_INVALID,
                detail=f"{field_name} must be a non-empty string",
            )
    generation = scope.catalog_generation
    if type(generation) is not int or generation < 0:
        return _rejected(
            ActionRejectionCode.SCOPE_INVALID,
            detail="catalog_generation must be a non-negative integer",
        )
    for field_name in ("business_capabilities", "system_capabilities"):
        capabilities = getattr(scope, field_name)
        if type(capabilities) is not frozenset:
            return _rejected(
                ActionRejectionCode.SCOPE_INVALID,
                detail=f"{field_name} must be a frozenset",
            )
        for capability in capabilities:
            if not _non_blank(capability):
                return _rejected(
                    ActionRejectionCode.SCOPE_INVALID,
                    detail=f"{field_name} entries must be non-empty strings",
                )
    return None
