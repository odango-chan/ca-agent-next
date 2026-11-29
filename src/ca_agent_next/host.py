"""Host：唯一对外执行入口 ``Host.handle_event`` 与 Host 权威响应义务表。

Host 校验 Event、创建 Run 与空 Context、构造 ModelRequest，并通过 AgentLoop
调用一次注入的 ModelClient。HostError 从 ``contracts`` 重导出，不重新定义。

本模块还提供 Host-owned 的 :class:`ResponseObligationRegistry`：它在
``delivery.dispatch`` 之前原子校验 ``deliveryId`` / ``responseChannelId`` /
``responseObligationId`` 三元身份、Run/generation 与 Event/request 绑定，
并只完成绑定到该 obligation 的唯一 waiter。它是 F05 §9/§11 要求的 Host
权威 Response 表，不是 Plugin 侧 Delivery Registry，也不解释或改写 Owner
业务结果。
"""

from __future__ import annotations

import math
import threading
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from .contracts import (
    Context,
    Event,
    HostError,
    HostResult,
    ModelRequest,
    Run,
    is_json_value,
)
from .model_client import ModelClient
from .model_loop import AgentLoop

__all__ = [
    "Host",
    "HostError",
    "ResponseObligationRegistry",
    "ResponseObligation",
    "ResponseObligationState",
    "ResponseObligationError",
    "ResponseObligationErrorCode",
    "ResponseChannel",
    "DeliveryReceipt",
]


def _event_invalid() -> HostError:
    return HostError("EVENT_INVALID", "event is invalid")


def _host_internal_error() -> HostError:
    return HostError("HOST_INTERNAL_ERROR", "host internal error")


def _is_non_blank_str(value: object) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _default_run_id() -> str:
    return uuid.uuid4().hex


def _validate_event(event: object) -> None:
    """校验 Event 类型、全部字段与递归 JSONValue。"""
    if not isinstance(event, Event):
        raise _event_invalid()

    if not (
        _is_non_blank_str(event.event_id)
        and _is_non_blank_str(event.ingress_id)
        and _is_non_blank_str(event.event_type)
    ):
        raise _event_invalid()

    if not isinstance(event.payload, Mapping):
        raise _event_invalid()
    if not isinstance(event.source, Mapping):
        raise _event_invalid()

    try:
        if not is_json_value(event.payload) or not is_json_value(event.source):
            raise _event_invalid()
    except HostError:
        raise
    except Exception:
        raise _event_invalid() from None

    for value in (event.external_request_id, event.response_channel_id):
        if value is not None and not _is_non_blank_str(value):
            raise _event_invalid()

    if not isinstance(event.artifact_refs, tuple):
        raise _event_invalid()
    for ref in event.artifact_refs:
        if not _is_non_blank_str(ref):
            raise _event_invalid()


class Host:
    """业务中立的 Host 最小实现。"""

    def __init__(
        self,
        model_client: ModelClient,
        *,
        run_id_factory: Callable[[], str] | None = None,
    ) -> None:
        self._model_client = model_client
        self._loop = AgentLoop(model_client)
        self._run_id_factory = (
            _default_run_id if run_id_factory is None else run_id_factory
        )

    def handle_event(self, event: Event) -> HostResult:
        """校验 Event，创建 Run 与空 Context，执行一次 Model Loop。"""
        _validate_event(event)

        try:
            run_id = self._run_id_factory()
        except Exception:
            raise _host_internal_error() from None
        if not isinstance(run_id, str) or run_id.strip() == "":
            raise _host_internal_error()

        run = Run(run_id=run_id, event_id=event.event_id)
        context = Context()
        request = ModelRequest(run=run, event=event, context=context)

        try:
            proposal = self._loop.run_once(request)
        except HostError:
            raise
        except Exception:
            raise _host_internal_error() from None

        return HostResult(run=run, proposal=proposal)


class ResponseObligationErrorCode:
    """Host 权威响应义务表的稳定错误码。

    ``STALE_SM_CONTEXT`` 是旧 generation/context 回调用途固定的稳定码；
    其余错误码用于区分缺参、错配、终态、重复 deliveryId 与非法配置。
    """

    IDENTITY_INVALID = "RESPONSE_OBLIGATION_IDENTITY_INVALID"
    NOT_FOUND = "RESPONSE_OBLIGATION_NOT_FOUND"
    MISMATCH = "RESPONSE_OBLIGATION_MISMATCH"
    CHANNEL_NOT_LIVE = "RESPONSE_CHANNEL_NOT_LIVE"
    CHANNEL_ALREADY_BOUND = "RESPONSE_CHANNEL_ALREADY_BOUND"
    SETTLED = "RESPONSE_OBLIGATION_SETTLED"
    EXPIRED = "RESPONSE_OBLIGATION_EXPIRED"
    REVOKED = "RESPONSE_OBLIGATION_REVOKED"
    DELIVERY_ID_DUPLICATE = "DELIVERY_ID_DUPLICATE"
    STALE_SM_CONTEXT = "STALE_SM_CONTEXT"
    INTERNAL_ERROR = "RESPONSE_OBLIGATION_INTERNAL_ERROR"
    CONFIGURATION_INVALID = "RESPONSE_OBLIGATION_CONFIGURATION_INVALID"


_OBLIGATION_ERROR_MESSAGES: Mapping[str, str] = {
    ResponseObligationErrorCode.IDENTITY_INVALID:
        "response obligation identity is invalid",
    ResponseObligationErrorCode.NOT_FOUND: "response obligation is not found",
    ResponseObligationErrorCode.MISMATCH:
        "response obligation does not match the delivery",
    ResponseObligationErrorCode.CHANNEL_NOT_LIVE:
        "response channel is not live",
    ResponseObligationErrorCode.CHANNEL_ALREADY_BOUND:
        "response channel is already bound",
    ResponseObligationErrorCode.SETTLED:
        "response obligation is already settled",
    ResponseObligationErrorCode.EXPIRED: "response obligation is expired",
    ResponseObligationErrorCode.REVOKED: "response obligation is revoked",
    ResponseObligationErrorCode.DELIVERY_ID_DUPLICATE:
        "delivery id is already used",
    ResponseObligationErrorCode.STALE_SM_CONTEXT: "stale sm context",
    ResponseObligationErrorCode.INTERNAL_ERROR:
        "response obligation internal error",
    ResponseObligationErrorCode.CONFIGURATION_INVALID:
        "response obligation configuration is invalid",
}


class ResponseObligationError(Exception):
    """稳定且安全的响应义务错误；固定错误码对应固定安全消息。"""

    def __init__(self, code: str) -> None:
        message = _OBLIGATION_ERROR_MESSAGES.get(code)
        if message is None:
            raise ValueError(f"unsupported response obligation error code: {code!r}")
        self.code = code
        self.safe_message = message
        super().__init__(message)


class ResponseObligationState(str, Enum):
    ACTIVE = "active"
    SETTLED = "settled"
    EXPIRED = "expired"
    REVOKED = "revoked"


class ResponseChannel(Protocol):
    """Host 投递边界的 live waiter/channel 替身接口。

    生产适配由唯一的 Delivery/Plugin 边界实现；本模块只要求它能把一次已
    通过权威三元校验的 :class:`DeliveryReceipt` 写回**绑定的** waiter。
    """

    def deliver(self, receipt: DeliveryReceipt) -> None:
        ...


@dataclass(frozen=True)
class DeliveryReceipt:
    """一次合法 dispatch 的 Host 视图；只含身份，不包含 Owner 业务结果。"""

    delivery_id: str
    response_obligation_id: str
    response_channel_id: str
    run_id: str
    generation: int
    event_id: str
    ingress_id: str
    event_type: str
    request_id: str | None
    delivered_at: float


@dataclass(frozen=True)
class ResponseObligation:
    """响应义务的只读快照；``state`` 由所有权表唯一维护。"""

    response_obligation_id: str
    response_channel_id: str
    delivery_id: str
    run_id: str
    generation: int
    event_id: str
    ingress_id: str
    event_type: str
    request_id: str | None
    state: ResponseObligationState
    created_at: float
    expires_at: float
    settled_at: float | None = None
    terminal_reason: str | None = None

    @property
    def active(self) -> bool:
        return self.state is ResponseObligationState.ACTIVE


@dataclass
class _ObligationRecord:
    response_obligation_id: str
    response_channel_id: str
    delivery_id: str
    run_id: str
    generation: int
    event_id: str
    ingress_id: str
    event_type: str
    request_id: str | None
    state: ResponseObligationState
    created_at: float
    expires_at: float
    settled_at: float | None = None
    terminal_reason: str | None = None


def _obligation_identity(value: object) -> str:
    if not _is_non_blank_str(value):
        raise ResponseObligationError(ResponseObligationErrorCode.IDENTITY_INVALID)
    return value


def _obligation_generation(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ResponseObligationError(ResponseObligationErrorCode.IDENTITY_INVALID)
    return value


def _obligation_ttl(value: object) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ResponseObligationError(
            ResponseObligationErrorCode.CONFIGURATION_INVALID
        )
    return float(value)


def _obligation_now(value: object) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        raise ResponseObligationError(
            ResponseObligationErrorCode.CONFIGURATION_INVALID
        )
    return float(value)


def _obligation_snapshot(record: _ObligationRecord) -> ResponseObligation:
    return ResponseObligation(
        response_obligation_id=record.response_obligation_id,
        response_channel_id=record.response_channel_id,
        delivery_id=record.delivery_id,
        run_id=record.run_id,
        generation=record.generation,
        event_id=record.event_id,
        ingress_id=record.ingress_id,
        event_type=record.event_type,
        request_id=record.request_id,
        state=record.state,
        created_at=record.created_at,
        expires_at=record.expires_at,
        settled_at=record.settled_at,
        terminal_reason=record.terminal_reason,
    )


class ResponseObligationRegistry:
    """Host 唯一权威的 response obligation / channel / delivery 三元表。

    每个 obligation 在创建时绑定 ``runId``、``generation``、Event/request
    身份以及本地 live channel；``deliveryId``、``responseChannelId`` 和
    ``responseObligationId`` 默认均由 Host 生成。
    :meth:`dispatch` 在一次加锁临界区内完成全部校验与状态迁移，只把
    :class:`DeliveryReceipt` 交给绑定的 channel/waiter。任何缺参、空值、
    非空错配、跨 Run/request/generation、已结清/过期/撤销、重复
    deliveryId、关闭 channel 或旧 generation 都会在写入前 fail-closed。
    """

    def __init__(
        self,
        *,
        clock: Callable[[], float] | None = None,
        default_ttl_seconds: float = 60.0,
    ) -> None:
        self._clock = time.time if clock is None else clock
        if not callable(self._clock):
            raise ResponseObligationError(
                ResponseObligationErrorCode.CONFIGURATION_INVALID
            )
        self._default_ttl_seconds = _obligation_ttl(default_ttl_seconds)
        self._lock = threading.RLock()
        self._obligations: dict[str, _ObligationRecord] = {}
        self._deliveries: dict[str, str] = {}
        self._channels: dict[str, ResponseChannel] = {}
        self._closed_channels: set[str] = set()
        self._bound_channel_objects: dict[int, str] = {}
        self._current_generation: dict[str, int] = {}
        self._dispatches = 0

    # -- 只读视图 ----------------------------------------------------------

    @property
    def dispatch_count(self) -> int:
        """已通过权威校验并调用绑定 channel 的 dispatch 数。"""

        with self._lock:
            return self._dispatches

    def current_generation(self, run_id: str) -> int | None:
        run = _obligation_identity(run_id)
        with self._lock:
            return self._current_generation.get(run)

    def get(self, response_obligation_id: str) -> ResponseObligation | None:
        obligation = _obligation_identity(response_obligation_id)
        with self._lock:
            record = self._obligations.get(obligation)
            return None if record is None else _obligation_snapshot(record)

    def channel_live(self, response_channel_id: str) -> bool:
        channel = _obligation_identity(response_channel_id)
        with self._lock:
            return (
                channel in self._channels and channel not in self._closed_channels
            )

    def stats(self) -> Mapping[str, int]:
        with self._lock:
            states = [record.state for record in self._obligations.values()]
            return {
                "obligations": len(states),
                "active": states.count(ResponseObligationState.ACTIVE),
                "settled": states.count(ResponseObligationState.SETTLED),
                "expired": states.count(ResponseObligationState.EXPIRED),
                "revoked": states.count(ResponseObligationState.REVOKED),
                "channels": len(self._channels),
                "liveChannels": sum(
                    1
                    for channel_id in self._channels
                    if channel_id not in self._closed_channels
                ),
                "dispatches": self._dispatches,
            }

    # -- 创建与生命周期 ----------------------------------------------------

    def create(
        self,
        *,
        run_id: str,
        generation: int,
        event_id: str,
        ingress_id: str,
        event_type: str,
        channel: ResponseChannel,
        request_id: str | None = None,
        ttl_seconds: float | None = None,
        delivery_id: str | None = None,
        response_obligation_id: str | None = None,
        response_channel_id: str | None = None,
    ) -> ResponseObligation:
        """为一次 Run/ingress 创建并绑定唯一响应义务三元。

        默认由 Host 生成三个 opaque ID；显式传入仅供 Host 内部集成与测试。
        所有校验在登记任何状态之前完成，失败不产生 obligation、channel、
        generation 或 delivery 记录。
        """

        run = _obligation_identity(run_id)
        run_generation = _obligation_generation(generation)
        event = _obligation_identity(event_id)
        ingress = _obligation_identity(ingress_id)
        event_type_value = _obligation_identity(event_type)
        if request_id is not None:
            request = _obligation_identity(request_id)
        else:
            request = None
        if not callable(getattr(channel, "deliver", None)):
            raise ResponseObligationError(
                ResponseObligationErrorCode.IDENTITY_INVALID
            )
        ttl = (
            self._default_ttl_seconds
            if ttl_seconds is None
            else _obligation_ttl(ttl_seconds)
        )
        if delivery_id is not None:
            delivery = _obligation_identity(delivery_id)
        else:
            delivery = ""
        if response_obligation_id is not None:
            obligation = _obligation_identity(response_obligation_id)
        else:
            obligation = ""
        if response_channel_id is not None:
            channel_id = _obligation_identity(response_channel_id)
        else:
            channel_id = ""

        with self._lock:
            current = self._current_generation.get(run)
            if current is not None and run_generation < current:
                raise ResponseObligationError(
                    ResponseObligationErrorCode.STALE_SM_CONTEXT
                )
            channel_marker = id(channel)
            existing_bound = self._bound_channel_objects.get(channel_marker)
            if existing_bound is not None:
                raise ResponseObligationError(
                    ResponseObligationErrorCode.CHANNEL_ALREADY_BOUND
                )
            if delivery:
                if delivery in self._deliveries:
                    raise ResponseObligationError(
                        ResponseObligationErrorCode.DELIVERY_ID_DUPLICATE
                    )
            else:
                delivery = self._new_unique_id_locked(self._deliveries)
            if obligation:
                if obligation in self._obligations:
                    raise ResponseObligationError(
                        ResponseObligationErrorCode.IDENTITY_INVALID
                    )
            else:
                obligation = self._new_unique_id_locked(self._obligations)
            if channel_id:
                if (
                    channel_id in self._channels
                    or channel_id in self._closed_channels
                ):
                    raise ResponseObligationError(
                        ResponseObligationErrorCode.CHANNEL_NOT_LIVE
                    )
            else:
                channel_id = self._new_unique_id_locked(self._channels)
            now = self._now_locked()
            record = _ObligationRecord(
                response_obligation_id=obligation,
                response_channel_id=channel_id,
                delivery_id=delivery,
                run_id=run,
                generation=run_generation,
                event_id=event,
                ingress_id=ingress,
                event_type=event_type_value,
                request_id=request,
                state=ResponseObligationState.ACTIVE,
                created_at=now,
                expires_at=now + ttl,
            )
            self._obligations[obligation] = record
            self._deliveries[delivery] = obligation
            self._channels[channel_id] = channel
            self._bound_channel_objects[channel_marker] = channel_id
            if current is None or run_generation > current:
                self._current_generation[run] = run_generation
            return _obligation_snapshot(record)

    def advance_generation(self, run_id: str, generation: int) -> int:
        """推进 Run 的 live generation；旧 obligation 不会被改写或清理。"""

        run = _obligation_identity(run_id)
        requested = _obligation_generation(generation)
        with self._lock:
            current = self._current_generation.get(run)
            if current is not None and requested < current:
                raise ResponseObligationError(
                    ResponseObligationErrorCode.STALE_SM_CONTEXT
                )
            if current is None or requested > current:
                self._current_generation[run] = requested
            return self._current_generation[run]

    def close_channel(self, response_channel_id: str) -> bool:
        """关闭 live channel；不改变已创建 obligation 的状态。"""

        channel = _obligation_identity(response_channel_id)
        with self._lock:
            was_live = (
                channel in self._channels and channel not in self._closed_channels
            )
            self._closed_channels.add(channel)
            return was_live

    def revoke(self, response_obligation_id: str) -> ResponseObligation:
        """撤销未结清 obligation；已终态 obligation 原样返回。"""

        obligation = _obligation_identity(response_obligation_id)
        with self._lock:
            record = self._obligations.get(obligation)
            if record is None:
                raise ResponseObligationError(
                    ResponseObligationErrorCode.NOT_FOUND
                )
            if record.state is ResponseObligationState.ACTIVE:
                record.state = ResponseObligationState.REVOKED
                record.terminal_reason = "revoked"
            return _obligation_snapshot(record)

    def expire(self, *, now: float | None = None) -> int:
        """按注入时钟或显式时间结算全部过期 active obligation。"""

        current = self._now_locked() if now is None else _obligation_now(now)
        with self._lock:
            expired = 0
            for record in self._obligations.values():
                if (
                    record.state is ResponseObligationState.ACTIVE
                    and current >= record.expires_at
                ):
                    record.state = ResponseObligationState.EXPIRED
                    record.terminal_reason = "ttl expired"
                    expired += 1
            return expired

    # -- dispatch ----------------------------------------------------------

    def dispatch(
        self,
        *,
        delivery_id: str,
        response_obligation_id: str,
        response_channel_id: str,
    ) -> DeliveryReceipt:
        """原子校验三元并只完成与该 obligation 绑定的 waiter 一次。"""

        delivery = _obligation_identity(delivery_id)
        obligation = _obligation_identity(response_obligation_id)
        channel_id = _obligation_identity(response_channel_id)

        with self._lock:
            record = self._obligations.get(obligation)
            if record is None:
                raise ResponseObligationError(
                    ResponseObligationErrorCode.NOT_FOUND
                )
            current = self._current_generation.get(record.run_id)
            if current is not None and record.generation < current:
                raise ResponseObligationError(
                    ResponseObligationErrorCode.STALE_SM_CONTEXT
                )
            if (
                record.delivery_id != delivery
                or record.response_channel_id != channel_id
            ):
                raise ResponseObligationError(
                    ResponseObligationErrorCode.MISMATCH
                )
            if record.state is ResponseObligationState.SETTLED:
                raise ResponseObligationError(
                    ResponseObligationErrorCode.SETTLED
                )
            if record.state is ResponseObligationState.EXPIRED:
                raise ResponseObligationError(
                    ResponseObligationErrorCode.EXPIRED
                )
            if record.state is ResponseObligationState.REVOKED:
                raise ResponseObligationError(
                    ResponseObligationErrorCode.REVOKED
                )
            now = self._now_locked()
            if now >= record.expires_at:
                record.state = ResponseObligationState.EXPIRED
                record.terminal_reason = "ttl expired"
                raise ResponseObligationError(
                    ResponseObligationErrorCode.EXPIRED
                )
            channel = self._channels.get(channel_id)
            if channel is None or channel_id in self._closed_channels:
                raise ResponseObligationError(
                    ResponseObligationErrorCode.CHANNEL_NOT_LIVE
                )
            record.state = ResponseObligationState.SETTLED
            record.settled_at = now
            record.terminal_reason = "delivered"
            self._dispatches += 1
            receipt = DeliveryReceipt(
                delivery_id=record.delivery_id,
                response_obligation_id=record.response_obligation_id,
                response_channel_id=record.response_channel_id,
                run_id=record.run_id,
                generation=record.generation,
                event_id=record.event_id,
                ingress_id=record.ingress_id,
                event_type=record.event_type,
                request_id=record.request_id,
                delivered_at=now,
            )
        # 状态已原子迁移为 settled；锁外调用只写当前绑定 channel，重入的
        # 重复 dispatch 会看到 settled 而失败，因此不产生第二次 waiter 完成。
        channel.deliver(receipt)
        return receipt

    # -- internal ---------------------------------------------------------

    def _now_locked(self) -> float:
        return _obligation_now(self._clock())

    @staticmethod
    def _new_unique_id_locked(existing: Mapping[str, object]) -> str:
        for _ in range(16):
            candidate = uuid.uuid4().hex
            if candidate not in existing:
                return candidate
        raise ResponseObligationError(
            ResponseObligationErrorCode.INTERNAL_ERROR
        )
