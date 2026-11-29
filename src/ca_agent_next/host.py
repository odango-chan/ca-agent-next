"""Host：唯一对外执行入口 ``Host.handle_event`` 与 Host 权威响应义务表。

Host 校验 Event、创建 Run 与空 Context、构造 ModelRequest，并通过 AgentLoop
调用一次注入的 ModelClient。HostError 从 ``contracts`` 重导出，不重新定义。

本模块还提供 Host-owned 的 :class:`ResponseObligationRegistry`：它在
``delivery.dispatch`` 之前原子校验 ``deliveryId`` / ``responseChannelId`` /
``responseObligationId`` 三元身份、Run/generation 与 Event/request 绑定，
并只完成绑定到该 obligation 的唯一 waiter。它是 F05 §9/§11 要求的 Host
权威 Response 表，不是 Plugin 侧 Delivery Registry，也不解释或改写 Owner
业务结果。

dispatch 的 settlement 语义是“先占用、后完成”：锁内把 ACTIVE 义务迁移到
``DELIVERING`` 占用态并持有同一把锁完成一次 waiter 写入；只有写入正常返回才
迁移 ``SETTLED``/``delivered`` 并计入 dispatch。写入抛异常时迁移终态
``FAILED``/``delivery failed``、记录尝试次数并抛出稳定
:class:`ResponseObligationError`；失败义务不可重试为成功。TTL 到期只使
dispatch 以 ``EXPIRED`` 拒绝，真正的 ``ACTIVE``→``EXPIRED`` 终态迁移只由
:meth:`ResponseObligationRegistry.expire` 完成，因此被拒绝的 dispatch 不改写
原义务状态。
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
    CHANNEL_INVALID = "RESPONSE_CHANNEL_INVALID"
    SETTLED = "RESPONSE_OBLIGATION_SETTLED"
    FAILED = "RESPONSE_OBLIGATION_FAILED"
    EXPIRED = "RESPONSE_OBLIGATION_EXPIRED"
    REVOKED = "RESPONSE_OBLIGATION_REVOKED"
    DELIVERING = "RESPONSE_OBLIGATION_DELIVERING"
    DELIVERY_FAILED = "RESPONSE_OBLIGATION_DELIVERY_FAILED"
    OBLIGATION_ALREADY_ACTIVE = "RESPONSE_OBLIGATION_ALREADY_ACTIVE"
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
    ResponseObligationErrorCode.CHANNEL_INVALID:
        "response channel adapter is invalid",
    ResponseObligationErrorCode.SETTLED:
        "response obligation is already settled",
    ResponseObligationErrorCode.FAILED:
        "response obligation delivery already failed",
    ResponseObligationErrorCode.EXPIRED: "response obligation is expired",
    ResponseObligationErrorCode.REVOKED: "response obligation is revoked",
    ResponseObligationErrorCode.DELIVERING:
        "response obligation delivery is in progress",
    ResponseObligationErrorCode.DELIVERY_FAILED:
        "response obligation delivery failed",
    ResponseObligationErrorCode.OBLIGATION_ALREADY_ACTIVE:
        "response obligation is already active for this identity",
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
    DELIVERING = "delivering"
    SETTLED = "settled"
    FAILED = "failed"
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
    delivery_attempts: int = 0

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
    delivery_attempts: int = 0


def _obligation_identity(value: object) -> str:
    """只接受精确 ``str``：拒绝子类、空白与任何隐式哈希/相等协议。"""

    if type(value) is not str or value.strip() == "":
        raise ResponseObligationError(ResponseObligationErrorCode.IDENTITY_INVALID)
    return value


def _obligation_generation(value: object) -> int:
    if type(value) is not int or value < 0:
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
        delivery_attempts=record.delivery_attempts,
    )


def _obligation_identity_key(
    record: _ObligationRecord,
) -> tuple[str, int, str, str, str | None]:
    return (
        record.run_id,
        record.generation,
        record.event_id,
        record.ingress_id,
        record.request_id,
    )


class ResponseObligationRegistry:
    """Host 唯一权威的 response obligation / channel / delivery 三元表。

    每个 obligation 在创建时绑定 ``runId``、``generation``、Event/request
    身份以及本地 live channel；``deliveryId``、``responseChannelId`` 和
    ``responseObligationId`` 默认均由 Host 生成。
    :meth:`dispatch` 在一次加锁临界区内完成全部校验、``DELIVERING`` 占用、
    唯一 waiter 写入与终态迁移，因此 ``close_channel`` 与投递串行化、重入的
    clock/waiter 不能二次投递。任何缺参、空值、非空错配、跨
    Run/request/generation、已结清/失败/过期/撤销、重复 deliveryId、关闭
    channel 或旧 generation 都会在写入前 fail-closed；只有 waiter 写入成功
    才会记录 ``delivered``。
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
        self._channel_obligations: dict[str, str] = {}
        self._active_identities: dict[
            tuple[str, int, str, str, str | None], str
        ] = {}
        self._closed_channels: set[str] = set()
        self._bound_channel_objects: dict[int, str] = {}
        self._current_generation: dict[str, int] = {}
        self._dispatches = 0

    # -- 只读视图 ----------------------------------------------------------

    @property
    def dispatch_count(self) -> int:
        """已成功完成绑定 channel/waiter 写入的 dispatch 数。"""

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
        """仅当 channel 已绑定一个仍可派发的 ACTIVE 义务时为 live。"""

        channel = _obligation_identity(response_channel_id)
        with self._lock:
            return self._channel_live_locked(channel)

    def stats(self) -> Mapping[str, int]:
        with self._lock:
            states = [record.state for record in self._obligations.values()]
            return {
                "obligations": len(states),
                "active": states.count(ResponseObligationState.ACTIVE),
                "delivering": states.count(ResponseObligationState.DELIVERING),
                "settled": states.count(ResponseObligationState.SETTLED),
                "failed": states.count(ResponseObligationState.FAILED),
                "expired": states.count(ResponseObligationState.EXPIRED),
                "revoked": states.count(ResponseObligationState.REVOKED),
                "channels": len(self._channels),
                "liveChannels": sum(
                    1
                    for channel_id in self._channels
                    if self._channel_live_locked(channel_id)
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
        generation 或 delivery 记录。同一 ``(run, generation, event, ingress,
        request)`` 至多允许一个 ACTIVE 义务；三个 ID 必须互异。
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
        try:
            deliver = getattr(channel, "deliver", None)
        except Exception:
            raise ResponseObligationError(
                ResponseObligationErrorCode.CHANNEL_INVALID
            ) from None
        if not callable(deliver):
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
            identity_key = (run, run_generation, event, ingress, request)
            if identity_key in self._active_identities:
                raise ResponseObligationError(
                    ResponseObligationErrorCode.OBLIGATION_ALREADY_ACTIVE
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
            if len({delivery, obligation, channel_id}) != 3:
                raise ResponseObligationError(
                    ResponseObligationErrorCode.IDENTITY_INVALID
                )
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
            self._channel_obligations[channel_id] = obligation
            self._active_identities[identity_key] = obligation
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
            was_live = self._channel_live_locked(channel)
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
                self._release_active_identity_locked(record)
            return _obligation_snapshot(record)

    def expire(self, *, now: float | None = None) -> int:
        """结算全部过期 ACTIVE obligation；这是唯一的惰性过期终态迁移入口。"""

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
                    self._release_active_identity_locked(record)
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
        """原子校验三元并只完成与该 obligation 绑定的 waiter 一次。

        锁内先迁移到 ``DELIVERING`` 占用态，再在同一把 RLock 内调用一次
        绑定的 ``channel.deliver``。成功返回后才迁移 ``SETTLED``/``delivered``
        并计入 dispatch；抛异常时迁移终态 ``FAILED``/``delivery failed``，
        记录尝试次数并抛出稳定 :class:`ResponseObligationError`。重入的
        clock/waiter 会看到 ``DELIVERING`` 或终态而 fail-closed，因此不会
        产生第二次写入。
        """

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
            self._reject_unless_active_locked(record)
            now = self._now_locked()
            # 注入 clock 可在同线程重入并结清/撤销本义务；返回后必须重检。
            self._reject_unless_active_locked(record)
            if now >= record.expires_at:
                # 到期只拒绝，不在此处改写原义务；终态迁移由 expire() 完成。
                raise ResponseObligationError(
                    ResponseObligationErrorCode.EXPIRED
                )
            channel = self._channels.get(channel_id)
            if channel is None or channel_id in self._closed_channels:
                raise ResponseObligationError(
                    ResponseObligationErrorCode.CHANNEL_NOT_LIVE
                )
            record.state = ResponseObligationState.DELIVERING
            record.delivery_attempts += 1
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
            try:
                deliver = channel.deliver
                deliver(receipt)
            except Exception:
                self._mark_delivery_failed_locked(record, now)
                raise ResponseObligationError(
                    ResponseObligationErrorCode.DELIVERY_FAILED
                ) from None
            except BaseException:
                self._mark_delivery_failed_locked(record, now)
                raise
            record.state = ResponseObligationState.SETTLED
            record.settled_at = now
            record.terminal_reason = "delivered"
            self._dispatches += 1
            self._release_active_identity_locked(record)
            return receipt

    # -- internal ---------------------------------------------------------

    def _channel_live_locked(self, channel_id: str) -> bool:
        if channel_id not in self._channels or channel_id in self._closed_channels:
            return False
        obligation = self._channel_obligations.get(channel_id)
        record = (
            None if obligation is None else self._obligations.get(obligation)
        )
        return record is not None and record.state is ResponseObligationState.ACTIVE

    def _release_active_identity_locked(self, record: _ObligationRecord) -> None:
        key = _obligation_identity_key(record)
        if self._active_identities.get(key) == record.response_obligation_id:
            del self._active_identities[key]

    @staticmethod
    def _reject_unless_active_locked(record: _ObligationRecord) -> None:
        state = record.state
        if state is ResponseObligationState.ACTIVE:
            return
        if state is ResponseObligationState.DELIVERING:
            code = ResponseObligationErrorCode.DELIVERING
        elif state is ResponseObligationState.SETTLED:
            code = ResponseObligationErrorCode.SETTLED
        elif state is ResponseObligationState.FAILED:
            code = ResponseObligationErrorCode.FAILED
        elif state is ResponseObligationState.EXPIRED:
            code = ResponseObligationErrorCode.EXPIRED
        elif state is ResponseObligationState.REVOKED:
            code = ResponseObligationErrorCode.REVOKED
        else:  # pragma: no cover - 枚举穷尽，防御未来新增状态
            code = ResponseObligationErrorCode.INTERNAL_ERROR
        raise ResponseObligationError(code)

    def _mark_delivery_failed_locked(
        self, record: _ObligationRecord, now: float
    ) -> None:
        record.state = ResponseObligationState.FAILED
        record.settled_at = now
        record.terminal_reason = "delivery failed"
        self._release_active_identity_locked(record)

    def _now_locked(self) -> float:
        try:
            raw = self._clock()
        except ResponseObligationError:
            raise
        except Exception:
            raise ResponseObligationError(
                ResponseObligationErrorCode.CONFIGURATION_INVALID
            ) from None
        try:
            return _obligation_now(raw)
        except ResponseObligationError:
            raise
        except Exception:
            raise ResponseObligationError(
                ResponseObligationErrorCode.CONFIGURATION_INVALID
            ) from None

    @staticmethod
    def _new_unique_id_locked(existing: Mapping[str, object]) -> str:
        for _ in range(16):
            candidate = uuid.uuid4().hex
            if candidate not in existing:
                return candidate
        raise ResponseObligationError(
            ResponseObligationErrorCode.INTERNAL_ERROR
        )
