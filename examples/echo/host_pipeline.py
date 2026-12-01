"""真实 Host E2E 的 Event ingress 适配器（SR-008 SKILL.md-only 限定）。

唯一 ``PluginManager`` 把已校验的 ingress ``Event`` 交给 ``handle_event``；
本适配器把它规范化成 SR-006 的 ``EventEnvelope``，交给
:class:`~examples.echo.skill_only.EchoSkillOnlyVertical` 完成 Skill 选择与
F01 Host 执行，并把真实的 ``HostResult`` 回给 Manager 用于 ``ingress.ack``。

响应阶段（Delivery）**不**在 ingress 回调内执行：Manager 的 ingress 回调运行
在唯一的 Plugin stdout reader 线程上，若在此同步等待 ``delivery.result`` 会
自锁。因此组合根使用 ``defer_response=True``，在 ingress 返回之后再显式调用
:meth:`EchoIngressPipeline.respond`。这与 SR-008 的
Request → Selection → Execution → Result → Response 分阶段一致。

本适配器不是第二个 Host、Router 或 Manager：Host 执行、Skill Resolver 与
Plugin Delivery 都委托给既有唯一实现。
"""

from __future__ import annotations

import threading

from ca_agent_next.contracts import Event, HostError, HostResult, Run
from ca_agent_next.skills import EventEnvelope

from examples.echo.skill_only import (
    EchoDeliveryAttempt,
    EchoOutcome,
    EchoSkillOnlyVertical,
    EchoStatus,
)

__all__ = ["EchoIngressPipeline"]


def _event_invalid() -> HostError:
    return HostError("EVENT_INVALID", "event is invalid")


class EchoIngressPipeline:
    """把 Manager 的 ingress Event 接到 Echo 垂直切片的单线程适配器。

    ``handle_event`` 只在 Event 已绑定 Run 且真实 Host 返回模型提议时构造
    ``HostResult``；其余情况抛出固定 ``HostError``，让 Manager 的
    ``ingress.ack`` 以 ``rejected`` 反映“事件未成为可执行 Run”。业务拒绝
    （越权 Action、迟到响应等）仍是已接受 Event 的垂直结果，不伪装成协议层
    拒绝。
    """

    __slots__ = ("_last_envelope", "_last_event", "_last_outcome", "_lock", "_vertical")

    def __init__(self, vertical: EchoSkillOnlyVertical) -> None:
        if type(vertical) is not EchoSkillOnlyVertical:
            raise ValueError("echo ingress pipeline requires the echo vertical")
        self._vertical = vertical
        self._lock = threading.Lock()
        self._last_event: Event | None = None
        self._last_envelope: EventEnvelope | None = None
        self._last_outcome: EchoOutcome | None = None

    @property
    def vertical(self) -> EchoSkillOnlyVertical:
        """已组合的垂直切片；响应阶段显式调用其 ``deliver``。"""
        return self._vertical

    @property
    def last_event(self) -> Event | None:
        with self._lock:
            return self._last_event

    @property
    def last_envelope(self) -> EventEnvelope | None:
        with self._lock:
            return self._last_envelope

    @property
    def last_outcome(self) -> EchoOutcome | None:
        with self._lock:
            return self._last_outcome

    def handle_event(self, event: Event) -> HostResult:
        """规范化 ingress Event 并执行一次 Skill 选择与 Host 执行。"""
        if type(event) is not Event:
            raise _event_invalid()
        channel = event.response_channel_id
        if not isinstance(channel, str) or channel.strip() == "":
            raise _event_invalid()
        correlation = event.external_request_id
        envelope = EventEnvelope(
            protocol_identity=event.ingress_id,
            correlation_id=correlation if isinstance(correlation, str) else "",
            event_id=event.event_id,
            event_type=event.event_type,
            payload=dict(event.payload),
            business_metadata=dict(event.source),
        )
        outcome = self._vertical.handle_event(envelope, response_channel_id=channel)
        with self._lock:
            self._last_event = event
            self._last_envelope = envelope
            self._last_outcome = outcome

        if outcome.run_id is None:
            # 未绑定 Run（Resolver 拒绝/澄清）：Event 没有被接受为可执行 Run。
            raise _event_invalid()
        if outcome.proposal is None:
            # Run 已绑定但没有真实模型提议：Host 执行失败或身份不一致。
            if outcome.code == "MODEL_CLIENT_FAILED":
                raise HostError("MODEL_CLIENT_FAILED", "model client failed")
            raise HostError("HOST_INTERNAL_ERROR", "host internal error")
        return HostResult(
            run=Run(run_id=outcome.run_id, event_id=event.event_id),
            proposal=outcome.proposal,
        )

    def respond(self) -> EchoDeliveryAttempt | None:
        """执行显式响应阶段；只有 ``result-ready`` 的结果需要交付。

        返回 ``None`` 表示该场景没有待交付的文本（业务拒绝、模型失败等），
        此时组合根不会调用 Plugin Delivery。
        """
        with self._lock:
            outcome = self._last_outcome
            event = self._last_event
            envelope = self._last_envelope
        if outcome is None or event is None or envelope is None:
            return None
        if outcome.status != EchoStatus.RESULT_READY:
            return None
        if outcome.run_id is None or outcome.text is None:
            return None
        channel = event.response_channel_id
        if not isinstance(channel, str) or channel.strip() == "":
            return None
        attempt = self._vertical.deliver(
            outcome.run_id,
            {"text": outcome.text},
            correlation_id=envelope.correlation_id,
            response_channel_id=channel,
        )
        if attempt.delivered:
            refreshed = self._vertical.outcome(outcome.run_id)
            if refreshed is not None:
                with self._lock:
                    self._last_outcome = refreshed
        return attempt

    def probe_wrong_correlation(self) -> EchoDeliveryAttempt | None:
        """交付前的负例探针：错 correlation 必须在 IPC 前拒绝。"""
        with self._lock:
            outcome = self._last_outcome
            event = self._last_event
        if outcome is None or event is None or outcome.run_id is None:
            return None
        channel = event.response_channel_id
        if not isinstance(channel, str) or channel.strip() == "":
            return None
        return self._vertical.deliver(
            outcome.run_id,
            {"text": outcome.text or ""},
            correlation_id="wrong-correlation-probe",
            response_channel_id=channel,
        )