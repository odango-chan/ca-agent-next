"""Echo 的 SKILL.md-only 垂直切片（SR-008 AC-008-01 / AC-008-04）。

本模块只组合已合入的公开边界，不复制 Core 机制：

1. ``SkillImporter`` → ``SkillCatalog`` → ``SkillResolver``（SR-004/005/006）。
   本切片只接受无 Assurance Artifact 的 SKILL.md-only Skill，因此可用模式
   只有 LLM-guided。
2. 同一个 Go Plugin（或其测试替身）经**唯一** ``PluginManager`` 暴露
   Event ingress、Tool 与 Delivery 身份边界。Event 由该插件产出，Delivery
   也回到同一 ``plugin_id``。真实 Host 组合入口 ``examples.echo.run`` 把
   F01 :class:`~ca_agent_next.host.Host` 注入本类：Resolver 先绑定 Run，再
   经 Host 的 ``run_id_factory`` 把同一 Run 身份交给 Host，由 Host 完成唯一
   一次模型执行；本类不复制 Host 逻辑，也不在 Core 增加 Echo 分支。
3. 模型只能提出两类结果：指导文本（``echo.guidance``）或业务 Capability
   Action（``echo.action``）。业务 Action 必须经过
   :class:`ca_agent_next.runtime.ActionBoundary`；SKILL.md-only Skill 的业务
   Capability Scope 为空，因此任何 Tool Action 都在 Plugin IPC 之前被拒绝。
4. AC-008-04 的本地响应义务：同一 Event 幂等重放复用原 Run 且不重发；
   错 correlation / 超时 / 取消后的迟到响应在调用 ``dispatch_delivery`` 之前
   拒绝。

明确非目标（整项 SR-008 仍为 DRAFT）：

- 不实现 AC-008-02 / AC-008-03 的正式 1.6.0 Echo Assurance Bundle、
  Deterministic 模式或 Compiler Verify；
- 不调用 Compiler，不导入 Assurance 作者源；
- 不声明 AC-008-05 / EX-17 系统 E2E；本模块本身不是独立进程启动器。真实
  Host 组合入口在 :mod:`examples.echo.run`，它只组合本模块、真实 Host、
  唯一 PluginManager 与真实 Go Plugin 子进程，不替代正式 Echo Interface /
  发布 Skill 包；
- 不实现 SR-007 的完整 Action Boundary、Owner Receipt/Commit Proof、
  UNKNOWN、Reconcile 或 Host system Capability 执行。

运行入口只由 ``tests/test_echo.py`` 驱动；测试不 mock 被测的 Importer、
Catalog 或 Resolver。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace

from ca_agent_next.contracts import (
    Context,
    Event,
    HostError,
    HostResult,
    JSONValue,
    ModelProposal,
    ModelRequest,
    Run,
    is_json_value,
)
from ca_agent_next.host import Host
from ca_agent_next.model_client import ModelClient
from ca_agent_next.model_loop import AgentLoop
from ca_agent_next.plugins import DeliveryOutcome, PluginError, PluginManager
from ca_agent_next.runtime import (
    ActionBoundary,
    ActionOutcome,
    ActionRequest,
    ActionScope,
    ActionStatus,
)
from ca_agent_next.skills import (
    EXECUTION_MODE_LLM_GUIDED,
    EventEnvelope,
    ResolutionOutcome,
    ResolutionStatus,
    ResolverRun,
    SkillImportCandidate,
    SkillResolver,
)

__all__ = [
    "ECHO_ACTION_KIND",
    "ECHO_DELIVERY_RESPONSES",
    "ECHO_GUIDANCE_KIND",
    "EchoCode",
    "EchoDeliveryAttempt",
    "EchoHostFactory",
    "EchoOutcome",
    "EchoSkillOnlyVertical",
    "EchoStatus",
]

ECHO_GUIDANCE_KIND = "echo.guidance"
ECHO_ACTION_KIND = "echo.action"

ECHO_DELIVERY_RESPONSES = "event.delivery"

#: 真实 Host 注入端口：给出 Resolver 已绑定的 Run ID，返回 F01 ``Host``。
#: Host 必须用同一 Run ID 创建 :class:`ca_agent_next.contracts.Run`，否则本类
#: 以 ``ECHO_HOST_RESULT_MISMATCH`` 拒绝，避免两份 Run 身份分叉。
EchoHostFactory = Callable[[str], Host]


class EchoStatus:
    """垂直切片对外可见的结果状态。"""

    DELIVERED = "delivered"
    RESULT_READY = "result-ready"
    OBSERVATION = "observation"
    REJECTED = "rejected"
    CLARIFICATION = "clarification"


class EchoCode:
    """垂直切片的稳定结果码（只作为字符串常量集合）。"""

    TEXT_DELIVERED = "ECHO_TEXT_DELIVERED"
    RESULT_READY = "ECHO_RESULT_READY"
    REQUEST_INVALID = "ECHO_REQUEST_INVALID"
    EVENT_TYPE_MISMATCH = "ECHO_EVENT_TYPE_MISMATCH"
    EVENT_ARTIFACT_UNSUPPORTED = "ECHO_EVENT_ARTIFACT_UNSUPPORTED"
    ASSURANCE_NOT_SUPPORTED = "ECHO_ASSURANCE_NOT_SUPPORTED"
    MODE_NOT_LLM_GUIDED = "ECHO_MODE_NOT_LLM_GUIDED"
    MODEL_PROPOSAL_UNSUPPORTED = "ECHO_MODEL_PROPOSAL_UNSUPPORTED"
    MODEL_PROPOSAL_INVALID = "ECHO_MODEL_PROPOSAL_INVALID"
    DELIVERY_BODY_INVALID = "ECHO_DELIVERY_BODY_INVALID"
    DELIVERY_FAILED = "ECHO_DELIVERY_FAILED"
    RESPONSE_ALREADY_DELIVERED = "ECHO_RESPONSE_ALREADY_DELIVERED"
    RESPONSE_TIMED_OUT = "ECHO_RESPONSE_TIMED_OUT"
    RESPONSE_CANCELLED = "ECHO_RESPONSE_CANCELLED"
    RESPONSE_LATE_AFTER_TIMEOUT = "ECHO_RESPONSE_LATE_AFTER_TIMEOUT"
    RESPONSE_LATE_AFTER_CANCEL = "ECHO_RESPONSE_LATE_AFTER_CANCEL"
    RESPONSE_CORRELATION_MISMATCH = "ECHO_RESPONSE_CORRELATION_MISMATCH"
    RESPONSE_RUN_NOT_FOUND = "ECHO_RESPONSE_RUN_NOT_FOUND"
    HOST_RESULT_MISMATCH = "ECHO_HOST_RESULT_MISMATCH"


class _ObligationState:
    OPEN = "open"
    DELIVERED = "delivered"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"
    FAILED = "failed"


@dataclass
class _ResponseObligation:
    """本地响应义务；只服务本切片的 AC-008-04 迟到/错配拒绝。"""

    obligation_id: str
    run_id: str
    protocol_identity: str
    correlation_id: str
    response_channel_id: str
    event_type: str
    state: str = _ObligationState.OPEN


@dataclass
class _RunSession:
    resolution: ResolutionOutcome
    obligation: _ResponseObligation
    outcome: EchoOutcome | None = None


@dataclass(frozen=True)
class EchoOutcome:
    """一次 Event 的垂直结果。``replayed`` 只表示同 ID 同内容命中原 Run。

    ``proposal`` 是真实 Host 实际返回的模型提议（未执行）；``None`` 表示该
    结果在任何模型调用之前已拒绝。它只用于把执行事实回传给上层，不是新的
    授权或副作用。
    """

    status: str
    code: str
    run_id: str | None = None
    skill_id: str | None = None
    text: str | None = None
    action: ActionOutcome | None = None
    delivery: DeliveryOutcome | None = None
    detail: str | None = None
    replayed: bool = False
    proposal: ModelProposal | None = None


@dataclass(frozen=True)
class EchoDeliveryAttempt:
    """一次显式响应交付尝试；``delivered`` 为假时不应发生 Plugin Delivery。"""

    delivered: bool
    code: str
    run_id: str | None = None
    delivery: DeliveryOutcome | None = None
    detail: str | None = None


def _non_blank(value: object) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _rejected(
    code: str,
    *,
    run_id: str | None = None,
    skill_id: str | None = None,
    action: ActionOutcome | None = None,
    detail: str | None = None,
    proposal: ModelProposal | None = None,
) -> EchoOutcome:
    return EchoOutcome(
        status=EchoStatus.REJECTED,
        code=code,
        run_id=run_id,
        skill_id=skill_id,
        action=action,
        detail=detail,
        proposal=proposal,
    )


class EchoSkillOnlyVertical:
    """SKILL.md-only Echo 的进程内组合根（SR-008 AC-008-01/04 限定）。

    组合根显式接收唯一的 ``PluginManager``、已绑定的 ``SkillResolver`` 与
    注入的 ``ModelClient``。它不创建 Plugin Manager、Tool Registry、Codec
    Manager 或 IPC；Tool 派发只经 ``ActionBoundary``，Delivery 只经同一个
    Manager。
    """

    __slots__ = (
        "_boundary",
        "_defer_response",
        "_event_type",
        "_host_factory",
        "_loop",
        "_manager",
        "_model",
        "_plugin_id",
        "_resolver",
        "_sessions",
    )

    def __init__(
        self,
        *,
        resolver: SkillResolver,
        model: ModelClient,
        plugin_manager: PluginManager,
        plugin_id: str,
        event_type: str = "echo.request",
        capability_bindings: Mapping[str, str] | None = None,
        host_factory: EchoHostFactory | None = None,
        defer_response: bool = False,
    ) -> None:
        if type(resolver) is not SkillResolver:
            raise ValueError("echo vertical requires a SkillResolver")
        if type(plugin_manager) is not PluginManager:
            raise ValueError("echo vertical requires a PluginManager")
        if not _non_blank(plugin_id):
            raise ValueError("echo vertical requires a non-empty plugin ID")
        if not _non_blank(event_type):
            raise ValueError("echo vertical requires a non-empty event type")
        if host_factory is not None and not callable(host_factory):
            raise ValueError("echo vertical host factory must be callable")
        if type(defer_response) is not bool:
            raise ValueError("echo vertical defer_response must be a bool")
        self._resolver = resolver
        self._model = model
        self._manager = plugin_manager
        self._plugin_id = plugin_id
        self._event_type = event_type
        self._host_factory = host_factory
        self._defer_response = defer_response
        self._loop = AgentLoop(model)
        self._boundary = ActionBoundary(
            plugin_manager,
            plugin_id=plugin_id,
            capability_bindings=capability_bindings,
        )
        self._sessions: dict[str, _RunSession] = {}

    @property
    def plugin_id(self) -> str:
        return self._plugin_id

    @property
    def event_type(self) -> str:
        return self._event_type

    def outcome(self, run_id: str) -> EchoOutcome | None:
        """当前 Run 的最新垂直结果；未知 Run 返回 ``None``。

        仅供组合根在显式响应阶段之后读取已补齐的终态（例如
        ``result-ready`` → ``delivered``）；不触发任何执行或副作用。
        """
        session = self._sessions.get(run_id)
        return None if session is None else session.outcome

    def handle_event(
        self,
        envelope: EventEnvelope,
        *,
        response_channel_id: str,
    ) -> EchoOutcome:
        """跑一次 Event → Resolver → Run → 文本 Delivery（或越权拒绝）。

        ``defer_response`` 为真时，指导文本只产生 ``result-ready`` 结果并保留
        显式 :meth:`deliver` 的响应阶段。该模式供真实 Host 启动器使用：Event
        ingress 线程不得同步等待同一个 IPC reader 上的 Delivery 回复，否则会
        自锁。
        """
        if type(envelope) is not EventEnvelope:
            return _rejected(
                EchoCode.REQUEST_INVALID,
                detail="event must be an EventEnvelope",
            )
        if not _non_blank(response_channel_id):
            return _rejected(
                EchoCode.REQUEST_INVALID,
                detail="responseChannelId must be a non-empty string",
            )
        if envelope.event_type != self._event_type:
            return _rejected(
                EchoCode.EVENT_TYPE_MISMATCH,
                detail="event type is not the configured echo.request type",
            )
        if envelope.artifacts:
            return _rejected(
                EchoCode.EVENT_ARTIFACT_UNSUPPORTED,
                detail="this slice does not consume Event artifacts",
            )

        resolution = self._resolver.resolve_new_event(envelope)
        if resolution.status == ResolutionStatus.CLARIFICATION:
            return EchoOutcome(
                status=EchoStatus.CLARIFICATION,
                code=resolution.code,
                detail=resolution.detail,
            )
        if resolution.status != ResolutionStatus.BOUND:
            return _rejected(resolution.code, detail=resolution.detail)

        run = resolution.run
        skill = resolution.skill
        assert isinstance(run, ResolverRun)
        assert isinstance(skill, SkillImportCandidate)

        session = self._sessions.get(run.run_id)
        if session is not None and session.outcome is not None:
            # 同 ID 同内容：Resolver 已返回原 Run；这里复用原结果，不再选择、
            # 不再调用模型、不再派发 Tool，也不再新增 Delivery。
            return replace(session.outcome, replayed=True)

        if skill.has_assurance:
            return _rejected(
                EchoCode.ASSURANCE_NOT_SUPPORTED,
                run_id=run.run_id,
                skill_id=run.skill_id,
                detail="this slice only supports SKILL.md-only skills",
            )
        if resolution.available_modes != (EXECUTION_MODE_LLM_GUIDED,):
            return _rejected(
                EchoCode.MODE_NOT_LLM_GUIDED,
                run_id=run.run_id,
                skill_id=run.skill_id,
                detail="this slice only runs the LLM-guided mode",
            )

        obligation = _ResponseObligation(
            obligation_id=f"obl:{run.run_id}",
            run_id=run.run_id,
            protocol_identity=run.protocol_identity,
            correlation_id=run.correlation_id,
            response_channel_id=response_channel_id,
            event_type=self._event_type,
        )
        session = _RunSession(resolution=resolution, obligation=obligation)
        self._sessions[run.run_id] = session

        request = ModelRequest(
            run=Run(run_id=run.run_id, event_id=envelope.event_id),
            event=Event(
                event_id=envelope.event_id,
                ingress_id=envelope.protocol_identity,
                event_type=envelope.event_type,
                payload=envelope.payload,
                source=envelope.business_metadata,
                external_request_id=envelope.correlation_id,
                response_channel_id=response_channel_id,
            ),
            context=Context(),
        )

        try:
            proposal = self._propose(run, request)
        except HostError as exc:
            return self._finish(
                session,
                _rejected(
                    exc.code,
                    run_id=run.run_id,
                    skill_id=run.skill_id,
                    detail=exc.safe_message,
                ),
            )
        if proposal is None:
            # 真实 Host 的 Run 身份/结果与 Resolver 绑定不一致：不得继续执行，
            # 也不得把不匹配的 HostResult 当作本 Run 的模型结果。
            return self._finish(
                session,
                _rejected(
                    EchoCode.HOST_RESULT_MISMATCH,
                    run_id=run.run_id,
                    skill_id=run.skill_id,
                    detail="host result does not match the resolver-bound run",
                ),
            )

        if obligation.state == _ObligationState.TIMED_OUT:
            return self._finish(
                session,
                _rejected(
                    EchoCode.RESPONSE_TIMED_OUT,
                    run_id=run.run_id,
                    skill_id=run.skill_id,
                    detail="the model response arrived after the response deadline",
                    proposal=proposal,
                ),
            )
        if obligation.state == _ObligationState.CANCELLED:
            return self._finish(
                session,
                _rejected(
                    EchoCode.RESPONSE_CANCELLED,
                    run_id=run.run_id,
                    skill_id=run.skill_id,
                    detail="the model response arrived after cancellation",
                    proposal=proposal,
                ),
            )

        if proposal.kind == ECHO_GUIDANCE_KIND:
            return self._deliver_guidance(session, run, proposal)
        if proposal.kind == ECHO_ACTION_KIND:
            return self._handle_action(session, run, skill, proposal)
        return self._finish(
            session,
            _rejected(
                EchoCode.MODEL_PROPOSAL_UNSUPPORTED,
                run_id=run.run_id,
                skill_id=run.skill_id,
                detail="only echo.guidance and echo.action are supported",
                proposal=proposal,
            ),
        )

    def _propose(
        self,
        run: ResolverRun,
        request: ModelRequest,
    ) -> ModelProposal | None:
        """执行唯一一次模型调用；真实 Host 是唯一执行入口。

        未注入 ``host_factory`` 时（SR-008 模块切片）沿用进程内
        ``AgentLoop``；注入后必须使用 F01 ``Host``，并以 Resolver 已绑定的
        Run ID 作为 Host 的 ``run_id_factory`` 结果。返回 ``None`` 表示
        HostResult 与本 Run 身份不一致。
        """
        factory = self._host_factory
        if factory is None:
            return self._loop.run_once(request)

        host = factory(run.run_id)
        if type(host) is not Host:
            return None
        result = host.handle_event(request.event)
        if type(result) is not HostResult:
            return None
        if result.run != request.run:
            return None
        return result.proposal

    def deliver(
        self,
        run_id: str,
        body: JSONValue,
        *,
        correlation_id: str,
        response_channel_id: str,
    ) -> EchoDeliveryAttempt:
        """显式交付一次 Host Response；错 correlation/迟到响应在 IPC 前拒绝。"""
        session = self._sessions.get(run_id)
        if session is None:
            return EchoDeliveryAttempt(
                delivered=False,
                code=EchoCode.RESPONSE_RUN_NOT_FOUND,
                run_id=run_id,
                detail="run is not known to this vertical",
            )
        obligation = session.obligation
        if (
            correlation_id != obligation.correlation_id
            or response_channel_id != obligation.response_channel_id
        ):
            return EchoDeliveryAttempt(
                delivered=False,
                code=EchoCode.RESPONSE_CORRELATION_MISMATCH,
                run_id=run_id,
                detail="delivery target does not match the original response binding",
            )
        if obligation.state == _ObligationState.TIMED_OUT:
            return EchoDeliveryAttempt(
                delivered=False,
                code=EchoCode.RESPONSE_LATE_AFTER_TIMEOUT,
                run_id=run_id,
                detail="response arrived after the deadline and was not delivered",
            )
        if obligation.state == _ObligationState.CANCELLED:
            return EchoDeliveryAttempt(
                delivered=False,
                code=EchoCode.RESPONSE_LATE_AFTER_CANCEL,
                run_id=run_id,
                detail="response arrived after cancellation and was not delivered",
            )
        if obligation.state == _ObligationState.DELIVERED:
            return EchoDeliveryAttempt(
                delivered=False,
                code=EchoCode.RESPONSE_ALREADY_DELIVERED,
                run_id=run_id,
                detail="the response obligation is already terminal",
            )
        if obligation.state == _ObligationState.FAILED:
            return EchoDeliveryAttempt(
                delivered=False,
                code=EchoCode.DELIVERY_FAILED,
                run_id=run_id,
                detail="the response obligation previously failed",
            )
        if not is_json_value(body):
            return EchoDeliveryAttempt(
                delivered=False,
                code=EchoCode.DELIVERY_BODY_INVALID,
                run_id=run_id,
                detail="delivery body must be a JSON value",
            )

        try:
            outcome = self._manager.dispatch_delivery(
                self._plugin_id,
                response_obligation_id=obligation.obligation_id,
                response_channel_id=obligation.response_channel_id,
                event_type=obligation.event_type,
                body=body,
            )
        except PluginError as exc:
            obligation.state = _ObligationState.FAILED
            return EchoDeliveryAttempt(
                delivered=False,
                code=EchoCode.DELIVERY_FAILED,
                run_id=run_id,
                detail=exc.code,
            )
        if outcome.status != "delivered":
            obligation.state = _ObligationState.FAILED
            return EchoDeliveryAttempt(
                delivered=False,
                code=EchoCode.DELIVERY_FAILED,
                run_id=run_id,
                delivery=outcome,
                detail=outcome.status,
            )
        obligation.state = _ObligationState.DELIVERED
        delivered = EchoDeliveryAttempt(
            delivered=True,
            code=EchoCode.TEXT_DELIVERED,
            run_id=run_id,
            delivery=outcome,
        )
        # 延迟响应模式下，执行结果先以 ``result-ready`` 对外；响应完成后把同一
        # session 的原结果补齐为已交付，使后续同 Event 重放返回真实的终态而不
        # 重新调用模型或重复 Delivery。
        if session.outcome is not None and session.outcome.status == EchoStatus.RESULT_READY:
            session.outcome = replace(
                session.outcome,
                status=EchoStatus.DELIVERED,
                code=EchoCode.TEXT_DELIVERED,
                delivery=outcome,
            )
        return delivered

    def cancel(self, run_id: str) -> None:
        """标记当前 Run 的响应义务为已取消；之后的响应不再交付。"""
        session = self._sessions.get(run_id)
        if session is None:
            raise KeyError(run_id)
        if session.obligation.state == _ObligationState.OPEN:
            session.obligation.state = _ObligationState.CANCELLED

    def time_out(self, run_id: str) -> None:
        """标记当前 Run 的响应义务已超时；之后的响应不再交付。"""
        session = self._sessions.get(run_id)
        if session is None:
            raise KeyError(run_id)
        if session.obligation.state == _ObligationState.OPEN:
            session.obligation.state = _ObligationState.TIMED_OUT

    # -- 内部 -------------------------------------------------------------

    def _deliver_guidance(
        self,
        session: _RunSession,
        run: ResolverRun,
        proposal: ModelProposal,
    ) -> EchoOutcome:
        text = proposal.payload.get("text")
        if not _non_blank(text):
            return self._finish(
                session,
                _rejected(
                    EchoCode.MODEL_PROPOSAL_INVALID,
                    run_id=run.run_id,
                    skill_id=run.skill_id,
                    detail="echo.guidance requires a non-empty text",
                    proposal=proposal,
                ),
            )
        if self._defer_response:
            # 响应阶段由组合根在 Event ingress 返回之后执行，避免在同一个
            # Plugin IPC reader 线程内同步等待 Delivery 回复。
            return self._finish(
                session,
                EchoOutcome(
                    status=EchoStatus.RESULT_READY,
                    code=EchoCode.RESULT_READY,
                    run_id=run.run_id,
                    skill_id=run.skill_id,
                    text=text,
                    proposal=proposal,
                ),
            )
        attempt = self.deliver(
            run.run_id,
            {"text": text},
            correlation_id=run.correlation_id,
            response_channel_id=session.obligation.response_channel_id,
        )
        if not attempt.delivered:
            return self._finish(
                session,
                _rejected(
                    attempt.code,
                    run_id=run.run_id,
                    skill_id=run.skill_id,
                    detail=attempt.detail,
                    proposal=proposal,
                ),
            )
        return self._finish(
            session,
            EchoOutcome(
                status=EchoStatus.DELIVERED,
                code=EchoCode.TEXT_DELIVERED,
                run_id=run.run_id,
                skill_id=run.skill_id,
                text=text,
                delivery=attempt.delivery,
                proposal=proposal,
            ),
        )

    def _handle_action(
        self,
        session: _RunSession,
        run: ResolverRun,
        skill: SkillImportCandidate,
        proposal: ModelProposal,
    ) -> EchoOutcome:
        capability_id = proposal.payload.get("capabilityId")
        arguments = proposal.payload.get("arguments", {})
        if not _non_blank(capability_id) or not isinstance(arguments, Mapping):
            return self._finish(
                session,
                _rejected(
                    EchoCode.MODEL_PROPOSAL_INVALID,
                    run_id=run.run_id,
                    skill_id=run.skill_id,
                    detail="echo.action requires capabilityId and JSON arguments",
                    proposal=proposal,
                ),
            )
        scope = ActionScope.for_skill(run, skill)
        action = self._boundary.dispatch(
            ActionRequest(
                run_id=run.run_id,
                catalog_generation=run.catalog_generation,
                skill_id=run.skill_id,
                capability_id=capability_id,
                effect="READ",
                arguments=dict(arguments),
                correlation_id=run.correlation_id,
            ),
            scope,
        )
        if action.status == ActionStatus.OBSERVATION:
            return self._finish(
                session,
                EchoOutcome(
                    status=EchoStatus.OBSERVATION,
                    code=action.code,
                    run_id=run.run_id,
                    skill_id=run.skill_id,
                    action=action,
                    proposal=proposal,
                ),
            )
        return self._finish(
            session,
            _rejected(
                action.code,
                run_id=run.run_id,
                skill_id=run.skill_id,
                action=action,
                detail=action.detail,
                proposal=proposal,
            ),
        )

    def _finish(self, session: _RunSession, outcome: EchoOutcome) -> EchoOutcome:
        session.outcome = outcome
        self._resolver.complete_run(session.resolution.run.run_id)
        return outcome
