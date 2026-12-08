"""SR-008 垂直切片所需的最小 Runtime Action Boundary。

本模块只固定 AC-008-01 / AC-008-04 恰好需要的一条缝：

- 由唯一 Plugin Manager 派发的业务 Capability Action；
- 授权检查（当前 Run 的 Capability Scope）与 Capability → Callable 绑定查找
  都在 Plugin IPC 之前完成；
- Effect 强制：请求声明的 Effect 必须与 Assurance 绑定声明的 Effect 一致
  （``operation`` 阶段只能派发 ``MUTATION``，``observation`` 阶段只能派发
  ``READ``），不一致时在 Plugin IPC 之前拒绝；
- 原始 Invocation ID 传播：``ActionRequest.invocation_id`` 会原样传给唯一
  ``PluginManager.invoke_tool``，因此 Provider/Owner 看到的是 Journal 记录的
  同一个 Original Invocation，而不是一个随机新 ID；
- 拒绝是稳定结果对象，不抛异常、不派发、不改变任何 Run。

明确不在本模块内（属于 SR-007，仍为 DRAFT，未在此实施）：

- Deterministic Procedure Engine 与 LLM-guided 的统一完整 Action Request DTO；
- Owner Receipt / Commit Proof / UNKNOWN / Reconcile；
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
from typing import Any

from ..contracts import JSONValue, is_json_value
from ..artifacts import ArtifactInput
from ..plugins import PluginError, PluginErrorCode, PluginManager, ToolStatus
from ..skills import (
    SYSTEM_CAPABILITY_RESOURCE_READ,
    SYSTEM_CAPABILITY_SCRIPT_EXECUTE,
    ResolverRun,
    SkillImportCandidate,
)
from .owner_invocation import OwnerInvocationScope

__all__ = [
    "ACTION_EFFECTS",
    "ACTION_REJECTION_CODES",
    "ACTION_STATUSES",
    "STAGE_EFFECTS",
    "ActionBoundary",
    "ActionEffect",
    "ActionOutcome",
    "ActionRejectionCode",
    "ActionRequest",
    "ActionScope",
    "ActionStatus",
]


class ActionEffect:
    """The two binding Effects the Runtime enforces.

    ``READ`` / ``MUTATION`` are the Compiler/Assurance/Provider vocabulary, not a
    Runtime invention. The stage kind fixes which one is required: an
    ``operation`` stage dispatches a MUTATION and an ``observation`` stage
    dispatches a READ. Anything that disagrees with the validated Assurance
    binding is refused before Plugin IPC.
    """

    READ = "READ"
    MUTATION = "MUTATION"


ACTION_EFFECTS = frozenset(
    value
    for name, value in vars(ActionEffect).items()
    if name.isupper() and isinstance(value, str)
)

#: The Effect each compiled action stage kind requires.
STAGE_EFFECTS: Mapping[str, str] = MappingProxyType(
    {
        "operation": ActionEffect.MUTATION,
        "observation": ActionEffect.READ,
    }
)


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
    EFFECT_NOT_BOUND = "ACTION_EFFECT_NOT_BOUND"
    EFFECT_MISMATCH = "ACTION_EFFECT_MISMATCH"
    SYSTEM_CAPABILITY_NOT_ROUTED = "SYSTEM_CAPABILITY_NOT_ROUTED"
    PROVIDER_NOT_READY = "ACTION_PROVIDER_NOT_READY"
    PROVIDER_UNAVAILABLE = "ACTION_PROVIDER_UNAVAILABLE"
    PROVIDER_FAILED = "ACTION_PROVIDER_FAILED"
    OWNER_INVOCATION_SCOPE_MISSING = "OWNER_INVOCATION_SCOPE_MISSING"
    OWNER_INVOCATION_BINDING_MISSING = "OWNER_INVOCATION_BINDING_MISSING"
    OWNER_INVOCATION_ORIGINAL_ID_MISMATCH = (
        "OWNER_INVOCATION_ORIGINAL_ID_MISMATCH"
    )
    OBSERVED = "ACTION_OBSERVED"
    OBSERVATION_MATERIAL_UNSUPPORTED = "OBSERVATION_MATERIAL_UNSUPPORTED"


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

    ``effect`` 是请求者声明的阶段 Effect（``operation`` → ``MUTATION``，
    ``observation`` → ``READ``）；Boundary 只把它与已校验绑定的 Effect 比对，
    不信任调用方。

    ``invocation_id`` 是 Journal 在派发前分配的 **original invocation ID**。
    它由 :class:`~ca_agent_next.runtime.mutation_gateway.MutationGateway` 填
    入并原样传给唯一的 ``PluginManager.invoke_tool``，因此 Owner Receipt 的
    ``originalInvocationId`` 能对上 Journal 条目。READ 请求可以为 ``None``
    （没有 Mutation Journal 条目），此时 Plugin Manager 自行分配 IPC 身份。

    ``owner_scope`` 是 Host 从**已校验的 Run 上下文**投影出的私有 Owner 会话
    身份（``MutationGateway`` 从 Journal 的 Owner Scope + Owner Identity 构造）。
    只有 MUTATION 派发需要它；缺失时 Boundary 在 Plugin IPC 之前拒绝。

    ``host_invocation`` 是同一 Run 上下文经 ``project_owner_invocation`` 投影
    出的 Host 私有 ``hostInvocation`` wire 对象，仅 MUTATION 携带。READ 请求
    两项都必须为 ``None``，因此公开 READ 帧保持逐字节不变。

    ``artifact_inputs`` 是 Host 拥有的 READ observation 私有材料（按 Provider
    绑定声明的 slot 标识的字节），只在 ``READ`` 请求上允许。字节由 Host 从唯一
    :class:`~ca_agent_next.artifacts.ArtifactStore` 读出后随请求传递；Boundary
    不写文件、不解释路径，只在派发前把它们交给 Provider 部署通道。空元组表示
    "没有私有材料"，此时公开 READ 帧与以前完全一致。
    """

    run_id: str
    catalog_generation: int
    skill_id: str
    capability_id: str
    effect: str
    arguments: Mapping[str, JSONValue]
    correlation_id: str
    invocation_id: str | None = None
    owner_scope: OwnerInvocationScope | None = None
    host_invocation: Mapping[str, JSONValue] | None = None
    artifact_inputs: tuple[ArtifactInput, ...] = ()


def _normalize_capability_effects(
    capabilities: frozenset[str], effects: object
) -> Mapping[str, str]:
    """Validate the per-Capability Binding Effect map of one Scope.

    Fail-closed rules:

    * an Effect must be one of :data:`ACTION_EFFECTS`;
    * an Effect may only be declared for a Capability the Scope authorizes (an
      Effect for an unauthorized Capability is a Scope/Assurance disagreement,
      not something to drop silently);
    * every authorized Capability must declare its Effect, so a missing Effect
      can never become an accidental authorization.
    """
    if type(capabilities) is not frozenset:
        raise ValueError("business_capabilities must be a frozenset")
    if not isinstance(effects, Mapping):
        raise ValueError("capability_effects must be a mapping")
    normalized: dict[str, str] = {}
    for capability_id, effect in effects.items():
        if not _non_blank(capability_id):
            raise ValueError("capability_effects keys must be non-empty Capability IDs")
        if effect not in ACTION_EFFECTS:
            raise ValueError(
                f"unsupported Effect {effect!r} for Capability {capability_id}"
            )
        if capability_id not in capabilities:
            raise ValueError(
                "capability_effects declares an Effect for a Capability the Scope "
                "does not authorize"
            )
        normalized[capability_id] = effect
    missing = capabilities - set(normalized)
    if missing:
        raise ValueError(
            "every authorized Capability must declare its binding Effect: "
            f"{sorted(missing)}"
        )
    return MappingProxyType(normalized)


@dataclass(frozen=True)
class ActionScope:
    """一个已绑定 Run 的固定 Action Scope。

    ``business_capabilities`` 是当前 Skill 已授权的业务 Capability 集合；
    SKILL.md-only Package 没有 Assurance Artifact，因此该集合恒为空。
    ``system_capabilities`` 是 Host-owned system Capability 集合；本切片不执行
    它们，只用于把该请求与业务 Capability 明确区分后拒绝。
    ``capability_effects`` 是 Assurance 绑定声明的 Effect（``READ`` /
    ``MUTATION``），是 Boundary 做 Effect 强制的唯一依据；它必须与
    ``business_capabilities`` 一一对应。
    """

    run_id: str
    skill_id: str
    catalog_generation: int
    business_capabilities: frozenset[str]
    system_capabilities: frozenset[str]
    capability_effects: Mapping[str, str]

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "capability_effects",
            _normalize_capability_effects(
                self.business_capabilities, self.capability_effects
            ),
        )

    def effect_for(self, capability_id: str) -> str | None:
        """Return the validated binding Effect for one Capability, if declared."""
        return self.capability_effects.get(capability_id)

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
            capability_effects=MappingProxyType({}),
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
        binding set **with each binding's Effect**, so neither a Skill, a model,
        nor the Mutation Gateway can widen it or relabel a READ as a MUTATION.

        Fail-closed on any inconsistency: a Run that did not pin this exact
        Assurance (by digest), a Skill mismatch, an empty Capability Scope, or a
        binding whose declared ``kind`` and ``effect`` disagree.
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
        effects: dict[str, str] = {}
        for capability_id, binding in assurance.capability_bindings.items():
            kind = getattr(binding, "kind", None)
            effect = getattr(binding, "effect", None)
            required_effect = STAGE_EFFECTS.get(kind) if isinstance(kind, str) else None
            if required_effect is None:
                raise ValueError(
                    "Assurance binding declares an unsupported stage kind; "
                    "refusing to derive a scope"
                )
            if effect != required_effect:
                # Never silently keep one of the two values: using ``kind`` would
                # let a READ binding authorize an operation stage, and using
                # ``effect`` would let a MUTATION binding look like an observation.
                raise ValueError(
                    "Assurance binding kind and effect conflict; refusing to "
                    "derive a scope"
                )
            effects[capability_id] = effect
        return cls(
            run_id=run.run_id,
            skill_id=run.skill_id,
            catalog_generation=run.catalog_generation,
            business_capabilities=frozenset(capabilities),
            system_capabilities=frozenset(
                (SYSTEM_CAPABILITY_RESOURCE_READ, SYSTEM_CAPABILITY_SCRIPT_EXECUTE)
            ),
            capability_effects=MappingProxyType(effects),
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

        # Effect enforcement happens before any Plugin look-up, readiness check or
        # IPC: the requested stage Effect must equal the validated binding Effect.
        # There is no "provider success" fall-through for a mismatched stage.
        binding_effect = scope.effect_for(capability_id)
        if binding_effect is None:
            return _rejected(
                ActionRejectionCode.EFFECT_NOT_BOUND,
                capability_id=capability_id,
                detail="the action scope declares no binding Effect for this capability",
            )
        if request.effect != binding_effect:
            return _rejected(
                ActionRejectionCode.EFFECT_MISMATCH,
                capability_id=capability_id,
                detail=(
                    f"requested Effect {request.effect} does not match the binding "
                    f"Effect {binding_effect}"
                ),
            )
        if request.artifact_inputs and binding_effect != ActionEffect.READ:
            # Host observation material is a READ input; a MUTATION dispatch must
            # never carry it (and the gateway never builds one).
            return _rejected(
                ActionRejectionCode.REQUEST_INVALID,
                capability_id=capability_id,
                detail=(
                    "Host observation material may only be carried by a READ "
                    "request"
                ),
            )

        # A MUTATION binding is a private typed-MAS runtime binding: it is only
        # dispatchable with the Host-private invocation projected from the verified
        # Run context. There is no public/plain tool fallback, and a missing scope
        # is refused BEFORE any Plugin readiness check or IPC.
        host_invocation: Mapping[str, JSONValue] | None = None
        if binding_effect == ActionEffect.MUTATION:
            if type(request.owner_scope) is not OwnerInvocationScope:
                return _rejected(
                    ActionRejectionCode.OWNER_INVOCATION_SCOPE_MISSING,
                    capability_id=capability_id,
                    detail=(
                        "a MUTATION dispatch requires the verified Owner invocation "
                        "scope from the Run context"
                    ),
                )
            if not isinstance(request.host_invocation, Mapping):
                return _rejected(
                    ActionRejectionCode.OWNER_INVOCATION_BINDING_MISSING,
                    capability_id=capability_id,
                    detail=(
                        "a MUTATION dispatch requires the projected typed-MAS "
                        "hostInvocation"
                    ),
                )
            if request.invocation_id is None:
                return _rejected(
                    ActionRejectionCode.REQUEST_INVALID,
                    capability_id=capability_id,
                    detail=(
                        "a MUTATION dispatch requires the journaled original "
                        "invocation id"
                    ),
                )
            host_invocation = dict(request.host_invocation)
            if host_invocation.get("originalInvocationId") != request.invocation_id:
                return _rejected(
                    ActionRejectionCode.OWNER_INVOCATION_ORIGINAL_ID_MISMATCH,
                    capability_id=capability_id,
                    detail=(
                        "hostInvocation.originalInvocationId is not the journaled "
                        "original invocation id"
                    ),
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
            if host_invocation is None:
                # READ/observation: the invoke frame is unchanged (no private
                # hostInvocation, no mutation journal involvement). Host-owned
                # observation material is forwarded only when the stage resolved
                # some, so a plain READ frame stays byte-for-byte identical.
                invoke_kwargs: dict[str, Any] = {}
                if request.artifact_inputs:
                    invoke_kwargs["artifact_inputs"] = request.artifact_inputs
                outcome = self._plugin_manager.invoke_tool(
                    self._plugin_id,
                    callable_id,
                    request.arguments,
                    invocation_id=request.invocation_id,
                    **invoke_kwargs,
                )
            else:
                outcome = self._plugin_manager.invoke_tool(
                    self._plugin_id,
                    callable_id,
                    request.arguments,
                    invocation_id=request.invocation_id,
                    host_invocation=host_invocation,
                )
        except PluginError as exc:
            if (
                request.artifact_inputs
                and exc.code == PluginErrorCode.BACKEND_OPERATION_UNSUPPORTED
            ):
                # The deployed Provider binding cannot take Host observation
                # material (no artifact slot / no artifact channel / not a
                # Provider v2 driver). Refuse before anything is dispatched.
                return _rejected(
                    ActionRejectionCode.OBSERVATION_MATERIAL_UNSUPPORTED,
                    capability_id=capability_id,
                    detail=exc.code,
                )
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
    if request.effect not in ACTION_EFFECTS:
        return _rejected(
            ActionRejectionCode.REQUEST_INVALID,
            capability_id=request.capability_id,
            detail="effect must be READ or MUTATION",
        )
    if request.invocation_id is not None and not _non_blank(request.invocation_id):
        return _rejected(
            ActionRejectionCode.REQUEST_INVALID,
            capability_id=request.capability_id,
            detail="invocation_id must be a non-empty string when provided",
        )
    if request.owner_scope is not None and (
        type(request.owner_scope) is not OwnerInvocationScope
    ):
        return _rejected(
            ActionRejectionCode.REQUEST_INVALID,
            capability_id=request.capability_id,
            detail="owner_scope must be an OwnerInvocationScope when provided",
        )
    if request.host_invocation is not None and not isinstance(
        request.host_invocation, Mapping
    ):
        return _rejected(
            ActionRejectionCode.REQUEST_INVALID,
            capability_id=request.capability_id,
            detail="host_invocation must be a mapping when provided",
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
    material_error = _validate_artifact_inputs(request)
    if material_error is not None:
        return material_error
    return None


def _validate_artifact_inputs(request: ActionRequest) -> ActionOutcome | None:
    """Validate the Host observation material carried by a READ request.

    The boundary never interprets the bytes; it only proves the request carries a
    well-formed, unambiguous set of :class:`ArtifactInput` values (Provider slot,
    media type, bytes) and that only READ requests carry any at all.
    """
    materials = request.artifact_inputs
    if not isinstance(materials, tuple):
        return _rejected(
            ActionRejectionCode.REQUEST_INVALID,
            capability_id=request.capability_id,
            detail="artifact_inputs must be a tuple",
        )
    if not materials:
        return None
    if request.effect != ActionEffect.READ:
        return _rejected(
            ActionRejectionCode.REQUEST_INVALID,
            capability_id=request.capability_id,
            detail=(
                "Host observation material may only be carried by a READ request"
            ),
        )
    seen: set[str] = set()
    for material in materials:
        if type(material) is not ArtifactInput:
            return _rejected(
                ActionRejectionCode.REQUEST_INVALID,
                capability_id=request.capability_id,
                detail="artifact_inputs entries must be ArtifactInput values",
            )
        if not _non_blank(material.slot) or not _non_blank(material.media_type):
            return _rejected(
                ActionRejectionCode.REQUEST_INVALID,
                capability_id=request.capability_id,
                detail=(
                    "an artifact input requires a non-empty slot and media type"
                ),
            )
        if not isinstance(material.data, (bytes, bytearray, memoryview)):
            return _rejected(
                ActionRejectionCode.REQUEST_INVALID,
                capability_id=request.capability_id,
                detail="an artifact input requires bytes",
            )
        slot = material.slot
        if slot in seen:
            return _rejected(
                ActionRejectionCode.REQUEST_INVALID,
                capability_id=request.capability_id,
                detail="an artifact input slot may appear only once",
            )
        seen.add(slot)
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
    effects = scope.capability_effects
    if not isinstance(effects, Mapping):
        return _rejected(
            ActionRejectionCode.SCOPE_INVALID,
            detail="capability_effects must be a mapping",
        )
    for capability_id, effect in effects.items():
        if not _non_blank(capability_id) or effect not in ACTION_EFFECTS:
            return _rejected(
                ActionRejectionCode.SCOPE_INVALID,
                detail="capability_effects entries are invalid",
            )
        if capability_id not in scope.business_capabilities:
            return _rejected(
                ActionRejectionCode.SCOPE_INVALID,
                detail=(
                    "capability_effects declares an Effect for a Capability the "
                    "Scope does not authorize"
                ),
            )
    missing = scope.business_capabilities - set(effects)
    if missing:
        return _rejected(
            ActionRejectionCode.SCOPE_INVALID,
            detail="every business Capability must declare its binding Effect",
        )
    return None
