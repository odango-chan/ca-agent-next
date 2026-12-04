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
from typing import Any

from ..contracts import JSONValue, is_json_value
from ..plugins import PluginError, PluginManager, ToolStatus
from ..skills import ResolverRun, SkillImportCandidate
from .profile_gate import (
    CODEC_PROFILE_GATE_CODES,
    CodecCallExpectation,
    CodecResultGate,
    ProfileGateCode,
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
    CODEC_EXPECTATION_MISSING = "CODEC_EXPECTATION_MISSING"
    CODEC_HOST_CONTEXT_MISSING = "CODEC_HOST_CONTEXT_MISSING"
    CODEC_HOST_CONTEXT_INVALID = "CODEC_HOST_CONTEXT_INVALID"
    OBSERVED = "ACTION_OBSERVED"


ACTION_REJECTION_CODES = frozenset(
    value
    for name, value in vars(ActionRejectionCode).items()
    if name.isupper() and isinstance(value, str)
) | CODEC_PROFILE_GATE_CODES

_OBSERVATION_CODE = ActionRejectionCode.OBSERVED

# SR-026 冻结的 4/4 闭包中两项 Codec READ 的公开身份（Capability↔Callable）。
# 这是**契约身份**（用于识别“必须受 Guard”的可信发布能力），不是 profile 白名单，
# 也不替代 Gate 从 Interface Package 解析出的白名单。
_PUBLISHED_CODEC_CAPABILITIES = frozenset(
    {"protocol.nas.5gsm.decode", "protocol.ngap.n2-sm-transfer.decode"}
)
_PUBLISHED_CODEC_CALLABLES = frozenset(
    {
        "ca-client-tools.codec.nas.5gsm.decode",
        "ca-client-tools.codec.ngap.n2-sm-transfer.decode",
    }
)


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
    invocation_id: str | None = None,
    detail: str | None = None,
) -> ActionOutcome:
    return ActionOutcome(
        status=ActionStatus.REJECTED,
        code=code,
        capability_id=capability_id,
        invocation_id=invocation_id,
        detail=detail,
    )


@dataclass(frozen=True)
class CodecHostInput:
    """Host 为一次 Codec READ 准备的原始字节输入（Artifact slot）。

    原始 N1/N2 字节只能由 Host 暂存并绑定到当前 Invocation；它们不是模型
    ``arguments``，因此不进入 JSON 参数、不进入模型上下文。
    """

    slot: str
    media_type: str
    data: bytes


@dataclass(frozen=True)
class CodecHostInvocation:
    """Host 拥有的一次 Codec READ Invocation 上下文。

    ``invocation_id`` 固定本次 Invocation 的 Artifact 绑定；``inputs`` 是必须
    恰好一个、且与发布 binding 的输入 slot/mediaType 一致的原始字节；
    ``private_arguments`` 是 Provider 声明的 Host 私有参数（如 N2 ``n2_root``），
    不来自模型 arguments。
    """

    invocation_id: str
    inputs: tuple[CodecHostInput, ...] = ()
    private_arguments: Mapping[str, JSONValue] | None = None


class ActionBoundary:
    """唯一 Runtime Action Boundary 的最小切片。

    ``capability_bindings`` 是只读的 Capability → Callable 视图；不提供注册、
    列举或生命周期 API。派发只调用注入的唯一 ``PluginManager``，不建立第二
    套 Plugin/Tool 管理。

    ``codec_expectations`` 是 Host 侧固定的 Codec READ 调用预期；配置后必须同时
    注入 ``codec_gate``（D-026-P12 L3 Codec Result Profile Gate）。Gate 拒绝时
    不生成 Observation、不进入后继业务节点，且不重试、不再解码。

    ``codec_guarded_capabilities`` 可显式补充必须经过 L3 Gate 且必须由 Host 提供
    Invocation 上下文的 Capability。**受 Guard 集合不能只依赖调用方配置**：本边界
    还会从可信发布契约（``codec_gate`` 所使用的同一份已发布 Interface Package）
    识别两项 Codec READ；只要这些已发布 Capability/Callable 被纳入
    ``capability_bindings``，就自动受 Guard，不能因省略整个参数或漏列一项而降级
    为普通 Tool 派发。任何缺失 Gate、缺失调用预期或缺失 Host Artifact/私有参数
    上下文的派发，都在 ``PluginManager.invoke_tool`` 之前被明确拒绝（Provider
    IPC=0）。

    **Host 暂存所有权**：受 Guard 的 Codec READ 由本边界先在 Host ArtifactStore
    为 ``CodecHostInvocation.invocation_id`` 创建并写入原始字节；材料在
    ``PluginManager.invoke_tool`` 接受派发之前归本边界所有。暂存失败或 Provider
    预派发拒绝时，本边界只回收该 Invocation 拥有的材料（``ArtifactStore.release``，
    按单一 ID，不触碰其它 Invocation，且暂存前发现该 ID 已有输入材料时拒绝而不
    回收）；一旦 Driver 接受派发，终态清理（seal/abort）由 Driver 负责，本边界
    不再释放同一 Invocation。
    """

    __slots__ = (
        "_capability_bindings",
        "_codec_expectations",
        "_codec_gate",
        "_codec_guarded",
        "_plugin_id",
        "_plugin_manager",
    )

    def __init__(
        self,
        plugin_manager: PluginManager,
        *,
        plugin_id: str,
        capability_bindings: Mapping[str, str] | None = None,
        codec_gate: CodecResultGate | None = None,
        codec_expectations: Mapping[str, CodecCallExpectation] | None = None,
        codec_guarded_capabilities: frozenset[str] | None = None,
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
        expectations: dict[str, CodecCallExpectation] = {}
        if codec_expectations is not None:
            if not isinstance(codec_expectations, Mapping):
                raise ValueError("codec expectations must be a mapping")
            if codec_gate is None:
                raise ValueError(
                    "codec expectations require a codec result profile gate"
                )
            for capability_id, expectation in codec_expectations.items():
                if not _non_blank(capability_id):
                    raise ValueError(
                        "codec expectation capability IDs must be non-empty strings"
                    )
                if type(expectation) is not CodecCallExpectation:
                    raise ValueError(
                        "codec expectations must be CodecCallExpectation instances"
                    )
                expectation.validate()
                if expectation.capability_id != capability_id:
                    raise ValueError(
                        "codec expectation capability ID does not match its key"
                    )
                expectations[capability_id] = expectation
        guarded: set[str] = set()
        if codec_guarded_capabilities is not None:
            if not isinstance(codec_guarded_capabilities, frozenset):
                raise ValueError(
                    "codec_guarded_capabilities must be a frozenset"
                )
            for capability_id in codec_guarded_capabilities:
                if not _non_blank(capability_id):
                    raise ValueError(
                        "codec guarded capability IDs must be non-empty strings"
                    )
                if capability_id not in bindings:
                    raise ValueError(
                        "every codec guarded capability must have a published "
                        "capability binding"
                    )
                guarded.add(capability_id)
        if codec_gate is not None and type(codec_gate) is not CodecResultGate:
            raise ValueError("codec gate must be a CodecResultGate")
        # P1：受 Guard 集合不能只依赖组合调用方显式配置。Codec READ 的身份来自
        # 可信发布契约（SR-026 冻结的公开 Capability/Callable 身份，以及 Gate 所
        # 使用的同一份已发布 Interface Package）；只要这些已发布 Codec
        # Capability/Callable 被纳入本边界的派发绑定，就必须自动受 Guard，
        # 不能因为调用方省略整个参数或漏列一项而降级到普通 Tool 派发路径。
        published_codec: set[str] = set()
        for capability_id, callable_id in bindings.items():
            if (
                capability_id in _PUBLISHED_CODEC_CAPABILITIES
                or callable_id in _PUBLISHED_CODEC_CALLABLES
            ):
                published_codec.add(capability_id)
        if codec_gate is not None:
            for family_mapping in codec_gate.package.callables_by_family.values():
                published_callables = frozenset(family_mapping.values())
                for capability_id, callable_id in bindings.items():
                    if (
                        capability_id in family_mapping
                        or callable_id in published_callables
                    ):
                        published_codec.add(capability_id)
        guarded |= published_codec
        if guarded and codec_gate is None:
            raise ValueError(
                "codec guarded capabilities require a codec result profile gate"
            )
        self._plugin_manager = plugin_manager
        self._plugin_id = plugin_id
        self._capability_bindings = MappingProxyType(bindings)
        self._codec_gate = codec_gate
        self._codec_expectations = MappingProxyType(expectations)
        self._codec_guarded = frozenset(guarded)

    @property
    def plugin_id(self) -> str:
        return self._plugin_id

    @property
    def codec_expectations(self) -> Mapping[str, CodecCallExpectation]:
        return self._codec_expectations

    @property
    def codec_guarded_capabilities(self) -> frozenset[str]:
        return self._codec_guarded

    def dispatch(
        self,
        request: ActionRequest,
        scope: ActionScope,
        *,
        codec_invocation: CodecHostInvocation | None = None,
    ) -> ActionOutcome:
        """校验并派发一次业务 Capability Action。

        所有拒绝都发生在 ``PluginManager.invoke_tool`` 之前；拒绝路径的 Tool
        dispatch / IPC 计数必须为 0。

        ``codec_invocation`` 只用于 ``codec_guarded_capabilities`` 中的 Codec
        READ：由 Host 提供 Invocation ID、原始字节输入与私有参数。受 Guard
        的 Capability 缺少该上下文时明确拒绝，不触碰 Provider。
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

        expectation: CodecCallExpectation | None = self._codec_expectations.get(
            capability_id
        )
        if capability_id in self._codec_guarded:
            # Codec READ 的 L3 Gate 与 Host Invocation 上下文都是强制前置：
            # 缺失即在此拒绝，Provider IPC 保持为 0。
            if expectation is None:
                return _rejected(
                    ActionRejectionCode.CODEC_EXPECTATION_MISSING,
                    capability_id=capability_id,
                    detail=(
                        "guarded codec capability has no Host call expectation; "
                        "refusing to dispatch"
                    ),
                )
            if expectation.callable_id != callable_id:
                return _rejected(
                    ProfileGateCode.EXPECTATION_INVALID,
                    capability_id=capability_id,
                    detail=(
                        "codec expectation callable does not match the "
                        "published capability binding"
                    ),
                )
            if codec_invocation is None:
                return _rejected(
                    ActionRejectionCode.CODEC_HOST_CONTEXT_MISSING,
                    capability_id=capability_id,
                    detail=(
                        "guarded codec capability requires a Host invocation "
                        "context (raw bytes and private arguments)"
                    ),
                )
        elif codec_invocation is not None:
            return _rejected(
                ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                capability_id=capability_id,
                detail=(
                    "Host invocation context is only valid for guarded codec "
                    "capabilities"
                ),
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

        invoke_kwargs: dict[str, Any] = {}
        staged_invocation_id: str | None = None
        if codec_invocation is not None:
            staged = self._stage_codec_invocation(
                capability_id=capability_id,
                expectation=expectation,
                codec_invocation=codec_invocation,
            )
            if isinstance(staged, ActionOutcome):
                return staged
            invoke_kwargs, staged_invocation_id = staged

        try:
            outcome = self._plugin_manager.invoke_tool(
                self._plugin_id,
                callable_id,
                request.arguments,
                **invoke_kwargs,
            )
        except PluginError as exc:
            # P2：预派发失败 = 材料尚未交付给 Driver；由本边界回收本次 Invocation
            # 拥有的材料（只按本调用 ID，不触碰其它 Invocation）。
            if staged_invocation_id is not None:
                self._release_codec_staging(staged_invocation_id)
            return _rejected(
                ActionRejectionCode.PROVIDER_UNAVAILABLE,
                capability_id=capability_id,
                detail=exc.code,
            )
        except Exception as error:  # noqa: BLE001 - 未知失败也必须回收材料
            if staged_invocation_id is not None:
                self._release_codec_staging(staged_invocation_id)
            return ActionOutcome(
                status=ActionStatus.FAILED,
                code=ActionRejectionCode.PROVIDER_FAILED,
                capability_id=capability_id,
                detail=type(error).__name__,
            )
        # 自此 Driver 已接管 Invocation 的终态处理（seal / abort）；本边界不得
        # 再对同一 Invocation 调用 release/seal，避免干扰 Driver 的终态清理。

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
            # D-026-P12 L3：交给后继业务节点之前复核 Codec Result。
            if expectation is not None:
                assert self._codec_gate is not None
                decision = self._codec_gate.check(
                    observation,
                    expectation,
                    capability_id=capability_id,
                    callable_id=callable_id,
                )
                if not decision.allowed:
                    return _rejected(
                        decision.code or ActionRejectionCode.PROVIDER_FAILED,
                        capability_id=capability_id,
                        invocation_id=outcome.invocation_id,
                        detail=decision.detail,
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


    def _stage_codec_invocation(
        self,
        *,
        capability_id: str,
        expectation: CodecCallExpectation | None,
        codec_invocation: CodecHostInvocation,
    ) -> tuple[dict[str, Any], str] | ActionOutcome:
        """校验 Host Invocation 上下文并把原始字节暂存到 Host Artifact Store。

        **所有权**（P2）：本边界只为 ``codec_invocation.invocation_id`` 创建并写入
        材料；成功返回时所有权仍在本边界，直到 ``PluginManager.invoke_tool``
        接受派发（返回后 Driver 接管终态清理）。若本方法在创建/写入阶段失败，
        只回收该 Invocation 拥有的材料；若该 ID 在暂存前已拥有输入材料（可能属于
        其它调用），则拒绝且不触碰。返回 ``(invoke_kwargs, invocation_id)``；
        任何校验或暂存失败都在 Provider IPC 之前以稳定 ``ActionOutcome`` 拒绝。
        """

        if type(codec_invocation) is not CodecHostInvocation:
            return _rejected(
                ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                capability_id=capability_id,
                detail="Host invocation context has an invalid type",
            )
        invocation_id = codec_invocation.invocation_id
        if not _non_blank(invocation_id):
            return _rejected(
                ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                capability_id=capability_id,
                detail="Host invocation context requires a non-empty invocation ID",
            )
        inputs = codec_invocation.inputs
        if type(inputs) is not tuple or len(inputs) != 1:
            return _rejected(
                ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                capability_id=capability_id,
                detail="guarded codec capability requires exactly one raw input",
            )
        artifact_input = inputs[0]
        if type(artifact_input) is not CodecHostInput:
            return _rejected(
                ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                capability_id=capability_id,
                detail="Host invocation input has an invalid type",
            )
        if (
            not _non_blank(artifact_input.slot)
            or not _non_blank(artifact_input.media_type)
            or not isinstance(artifact_input.data, bytes)
            or not artifact_input.data
        ):
            return _rejected(
                ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                capability_id=capability_id,
                detail="Host invocation input is missing slot/mediaType/bytes",
            )
        if expectation is None:  # pragma: no cover - 由前置 Guard 排除
            return _rejected(
                ActionRejectionCode.CODEC_EXPECTATION_MISSING,
                capability_id=capability_id,
                detail="guarded codec capability has no Host call expectation",
            )
        if artifact_input.slot != expectation.slot:
            return _rejected(
                ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                capability_id=capability_id,
                detail="Host input slot does not match the published call expectation",
            )
        if artifact_input.media_type != expectation.media_type:
            return _rejected(
                ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                capability_id=capability_id,
                detail=(
                    "Host input mediaType does not match the published call "
                    "expectation"
                ),
            )
        private_arguments = codec_invocation.private_arguments
        if private_arguments is not None:
            if not isinstance(private_arguments, Mapping) or not is_json_value(
                private_arguments
            ):
                return _rejected(
                    ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                    capability_id=capability_id,
                    detail="Host private arguments must be a JSON object",
                )
        driver = self._plugin_manager.driver(self._plugin_id)
        store = getattr(driver, "artifact_store", None) if driver is not None else None
        if store is None:
            return _rejected(
                ActionRejectionCode.PROVIDER_NOT_READY,
                capability_id=capability_id,
                detail="Host artifact channel is not configured for codec READ",
            )
        # 暂存前先确认该 ID 未承载其它调用的输入材料；否则拒绝且绝不回收，
        # 避免误清理不属于本次调用的 Invocation。
        try:
            existing_inputs = store.inputs_for(invocation_id)
        except Exception:  # noqa: BLE001 - 查询失败按不可用处理，不触碰 store
            return _rejected(
                ActionRejectionCode.PROVIDER_UNAVAILABLE,
                capability_id=capability_id,
                detail="Host ArtifactStore state could not be inspected",
            )
        if existing_inputs:
            return _rejected(
                ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                capability_id=capability_id,
                detail=(
                    "invocation ID already owns Host input materials; refusing to "
                    "reuse another invocation"
                ),
            )
        created = False
        try:
            store.create_invocation(invocation_id, output_slots={})
            created = True
            store.publish_input(
                invocation_id,
                artifact_input.slot,
                artifact_input.media_type,
                artifact_input.data,
            )
        except Exception as error:  # noqa: BLE001 - 暂存失败必须收敛为拒绝
            if created:
                # 只回收本次创建/写入的 Invocation；create 失败时不触碰既有状态。
                self._release_codec_staging(invocation_id)
            return _rejected(
                ActionRejectionCode.PROVIDER_UNAVAILABLE,
                capability_id=capability_id,
                detail=str(getattr(error, "code", type(error).__name__)),
            )
        invoke_kwargs: dict[str, Any] = {"invocation_id": invocation_id}
        if private_arguments is not None:
            invoke_kwargs["private_arguments"] = dict(private_arguments)
        return invoke_kwargs, invocation_id

    def _release_codec_staging(self, invocation_id: str) -> None:
        """回收本边界为一次未交付派发所暂存的材料（仅按该 Invocation ID）。

        只在材料尚未交付 Driver 时调用；Driver 接受派发后由其负责终态清理，
        本方法不得再被调用。清理失败静默（Store 自身的 TTL sweep 仍可兜底），
        不改变已经形成的拒绝结果，也不触碰其它 Invocation。
        """

        driver = self._plugin_manager.driver(self._plugin_id)
        store = getattr(driver, "artifact_store", None) if driver is not None else None
        if store is None:
            return
        try:
            store.release(invocation_id, reason="host staging pre-dispatch failure")
            return
        except TypeError:
            pass
        except Exception:  # noqa: BLE001 - 清理尽力而为，不改变拒绝结果
            return
        try:
            store.abort_staged(invocation_id)
        except Exception:  # noqa: BLE001
            pass
        try:
            store.seal_invocation(invocation_id)
        except Exception:  # noqa: BLE001
            pass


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
