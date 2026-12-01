"""Host：唯一对外执行入口 ``Host.handle_event``、权威响应义务表与响应生命周期。

Host 校验 Event、创建 Run 与空 Context、构造 ModelRequest，并通过 AgentLoop
调用一次注入的 ModelClient。HostError 从 ``contracts`` 重导出，不重新定义。

本模块还提供 Host-owned 的 :class:`ResponseObligationRegistry`：它在
``delivery.dispatch`` 之前原子校验 ``deliveryId`` / ``responseChannelId`` /
``responseObligationId`` 三元身份、Run/generation 与 Event/request 绑定，
并只完成绑定到该 obligation 的唯一 waiter。它是 F05 §9/§11 要求的 Host
权威 Response 表，不是 Plugin 侧 Delivery Registry，也不解释或改写 Owner
业务结果。

:class:`HostResponseLifecycle` 在同一个 registry 之上维护 Host 对请求最终
Response/Delivery 的责任：Request 接收、Skill Result 回到 Request、Host 组装
Response、唯一三元 dispatch、请求状态机、失败/异常终止兜底与已完成响应重放。
它不创建第二套三元表或 Response Router；``SkillResult`` 不是 Delivery，
``DeliveryResult`` 不携带业务 Goal outcome。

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

import copy
import math
import threading
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Protocol

from .contracts import (
    Context,
    Event,
    HostError,
    HostResult,
    JSONValue,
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
    "HostResponseLifecycle",
    "HostResponseError",
    "HostResponseErrorCode",
    "RequestState",
    "GoalOutcome",
    "DeliveryDisposition",
    "SkillResult",
    "HostResponse",
    "DeliveryResult",
    "RequestRecord",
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
    """一次合法 dispatch 的 Host 视图；只含身份，不包含 Owner 业务结果。

    ``response`` 是 Host 为本次 response obligation 组装的内容对象，由
    :class:`HostResponseLifecycle` 传入并在投递适配器内只读消费；通用 registry
    不解释其字段。该字段只为内容交接，不改变三元权威绑定或 Owner outcome。
    """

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
    response: HostResponse | None = None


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

    def current_time(self) -> float:
        """返回 registry 自己的 clock 读数。

        TTL 的 ``created_at``/``expires_at`` 由 registry clock 计算，因此任何
        过期判定都必须使用该时间域；生命周期层在未显式注入 clock 时直接复用它。
        """

        return self._now_locked()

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
            return len(self._expire_locked(current))

    def try_expire(self, *, now: float | None = None) -> tuple[str, ...]:
        """非阻塞过期清理；registry 锁繁忙（有 in-flight dispatch）时返回空。

        返回本次迁移为 EXPIRED 的 obligation ID，供生命周期层在自己的锁内映射
        回请求，避免等待 channel 写入期间被持有的 registry 锁。
        """

        current = self._now_locked() if now is None else _obligation_now(now)
        if not self._lock.acquire(blocking=False):
            return ()
        try:
            return tuple(self._expire_locked(current))
        finally:
            self._lock.release()

    def _expire_locked(self, current: float) -> list[str]:
        expired: list[str] = []
        for record in self._obligations.values():
            if (
                record.state is ResponseObligationState.ACTIVE
                and current >= record.expires_at
            ):
                record.state = ResponseObligationState.EXPIRED
                record.terminal_reason = "ttl expired"
                self._release_active_identity_locked(record)
                expired.append(record.response_obligation_id)
        return expired

    # -- dispatch ----------------------------------------------------------

    def dispatch(
        self,
        *,
        delivery_id: str,
        response_obligation_id: str,
        response_channel_id: str,
        response: HostResponse | None = None,
    ) -> DeliveryReceipt:
        """原子校验三元并只完成与该 obligation 绑定的 waiter 一次。

        锁内先迁移到 ``DELIVERING`` 占用态，再在同一把 RLock 内调用一次
        绑定的 ``channel.deliver``。成功返回后才迁移 ``SETTLED``/``delivered``
        并计入 dispatch；抛异常时迁移终态 ``FAILED``/``delivery failed``，
        记录尝试次数并抛出稳定 :class:`ResponseObligationError`。重入的
        clock/waiter 会看到 ``DELIVERING`` 或终态而 fail-closed，因此不会
        产生第二次写入。``response`` 仅随本次 receipt 交给适配器，不由
        registry 解释或持久化。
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
                response=response,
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


# ---------------------------------------------------------------------------
# Host response / delivery lifecycle
#
# The lifecycle below is deliberately *not* a second response router or a
# second obligation table.  Every triple is still created and dispatched by
# the single ``ResponseObligationRegistry`` above.  This layer only records the
# Host-visible boundary between a Request, a Skill Result, a Host-assembled
# Response and a Delivery attempt, and enforces the request state machine.
# ---------------------------------------------------------------------------


class HostResponseErrorCode:
    """Host response lifecycle 的稳定错误码。"""

    REQUEST_NOT_FOUND = "HOST_RESPONSE_REQUEST_NOT_FOUND"
    REQUEST_INVALID = "HOST_RESPONSE_REQUEST_INVALID"
    REQUEST_CONFLICT = "HOST_RESPONSE_REQUEST_CONFLICT"
    REQUEST_TERMINAL = "HOST_RESPONSE_REQUEST_TERMINAL"
    SKILL_RESULT_INVALID = "HOST_RESPONSE_SKILL_RESULT_INVALID"
    RESPONSE_ALREADY_RECORDED = "HOST_RESPONSE_ALREADY_RECORDED"
    RESPONSE_NOT_READY = "HOST_RESPONSE_NOT_READY"
    DELIVERY_IN_PROGRESS = "HOST_RESPONSE_DELIVERY_IN_PROGRESS"
    WAIT_TIMEOUT = "HOST_RESPONSE_WAIT_TIMEOUT"
    REPLAY_NOT_ALLOWED = "HOST_RESPONSE_REPLAY_NOT_ALLOWED"
    GOAL_OUTCOME_INVALID = "HOST_RESPONSE_GOAL_OUTCOME_INVALID"
    GOAL_OUTCOME_IMMUTABLE = "HOST_RESPONSE_GOAL_OUTCOME_IMMUTABLE"
    OBLIGATION_REJECTED = "HOST_RESPONSE_OBLIGATION_REJECTED"
    LIFECYCLE_CLOSED = "HOST_RESPONSE_LIFECYCLE_CLOSED"
    CONFIGURATION_INVALID = "HOST_RESPONSE_CONFIGURATION_INVALID"


_HOST_RESPONSE_ERROR_MESSAGES: Mapping[str, str] = {
    HostResponseErrorCode.REQUEST_NOT_FOUND:
        "host response request is not found",
    HostResponseErrorCode.REQUEST_INVALID:
        "host response request identity is invalid",
    HostResponseErrorCode.REQUEST_CONFLICT:
        "host response request identity is already active",
    HostResponseErrorCode.REQUEST_TERMINAL:
        "host response request is already terminal",
    HostResponseErrorCode.SKILL_RESULT_INVALID:
        "host response skill result is invalid",
    HostResponseErrorCode.RESPONSE_ALREADY_RECORDED:
        "host response is already recorded",
    HostResponseErrorCode.RESPONSE_NOT_READY:
        "host response is not ready for delivery",
    HostResponseErrorCode.DELIVERY_IN_PROGRESS:
        "host response delivery is in progress",
    HostResponseErrorCode.WAIT_TIMEOUT:
        "host response wait timed out",
    HostResponseErrorCode.REPLAY_NOT_ALLOWED:
        "host response replay is not allowed",
    HostResponseErrorCode.GOAL_OUTCOME_INVALID:
        "host response goal outcome is invalid",
    HostResponseErrorCode.GOAL_OUTCOME_IMMUTABLE:
        "host response goal outcome is immutable",
    HostResponseErrorCode.OBLIGATION_REJECTED:
        "host response obligation was rejected",
    HostResponseErrorCode.LIFECYCLE_CLOSED:
        "host response lifecycle is closed",
    HostResponseErrorCode.CONFIGURATION_INVALID:
        "host response lifecycle configuration is invalid",
}


class HostResponseError(Exception):
    """稳定且安全的 Host response/delivery 生命周期错误。

    ``cause_code`` 保留底层 :class:`ResponseObligationError` 的稳定码，供
    上层诊断；构造消息固定，不包含原始异常文本。
    """

    def __init__(self, code: str, *, cause_code: str | None = None) -> None:
        message = _HOST_RESPONSE_ERROR_MESSAGES.get(code)
        if message is None:
            raise ValueError(f"unsupported host response error code: {code!r}")
        if cause_code is not None and (
            type(cause_code) is not str or cause_code.strip() == ""
        ):
            raise ValueError("cause_code must be a non-empty string")
        self.code = code
        self.cause_code = cause_code
        self.safe_message = message
        super().__init__(message)


class RequestState(str, Enum):
    """Host 对一次请求最终响应责任的状态。

    合法迁移（除 replay 外，均只针对同一个 request identity）：

    ``WAITING`` -> ``RESPONSE_READY`` -> ``DELIVERING`` -> ``DELIVERED``；
    ``WAITING``/``RESPONSE_READY`` -> ``FAILED``（执行或投递失败）；
    ``WAITING``/``RESPONSE_READY`` -> ``ABORTED``（异常终止/shutdown）。

    ``DELIVERED``、``FAILED``、``ABORTED`` 是终态；``DELIVERED`` 只表示
    Host 完成了一次合法 Delivery，不表示业务 Goal 成功。
    """

    WAITING = "waiting"
    RESPONSE_READY = "response_ready"
    DELIVERING = "delivering"
    DELIVERED = "delivered"
    FAILED = "failed"
    ABORTED = "aborted"

    @property
    def terminal(self) -> bool:
        return self in _TERMINAL_REQUEST_STATES


_TERMINAL_REQUEST_STATES = frozenset(
    {RequestState.DELIVERED, RequestState.FAILED, RequestState.ABORTED}
)


class GoalOutcome(str, Enum):
    """业务 Goal outcome，独立于 Delivery disposition。

    Host 只能依据业务执行边界/Owner 证据写入该值；Delivery 成功、HTTP 2xx
    或写入 waiter 成功都不得自动把它置为 ``SATISFIED``。
    """

    UNKNOWN = "unknown"
    SATISFIED = "satisfied"
    NOT_SATISFIED = "not_satisfied"


class DeliveryDisposition(str, Enum):
    """一次 Delivery 尝试的 Host 侧结果；不含业务 Goal 结论。"""

    DELIVERED = "delivered"
    FAILED = "failed"
    REJECTED = "rejected"


@dataclass(frozen=True)
class SkillResult:
    """Skill 执行结果直接寻址其 Request，而不是 Delivery。

    ``request_id`` 是唯一关联键。对象没有 ``deliveryId``、
    ``responseChannelId``、``responseObligationId`` 或 Goal outcome 字段：
    这些身份与最终结论只能由 Host 绑定/记录。
    """

    request_id: str
    status_code: int = 200
    headers: Mapping[str, str] = field(default_factory=dict)
    body: JSONValue = None


@dataclass(frozen=True)
class HostResponse:
    """Host 为精确 request/obligation 组装的最终 Response。

    它还不是 Delivery：只包含 Host-owned obligation identity 和待投递内容，
    不含 channel、deliveryId、Owner outcome 或 Goal outcome。
    """

    request_id: str
    response_obligation_id: str
    status_code: int
    headers: Mapping[str, str]
    body: JSONValue
    created_at: float


@dataclass(frozen=True)
class DeliveryResult:
    """一次 Delivery 尝试的稳定结果。

    字段刻意不包含 Owner/Goal outcome；``DELIVERED`` 只证明 Host 把 Response
    写入了绑定 waiter，不能证明业务 mutation 已提交。
    """

    request_id: str
    delivery_id: str
    response_obligation_id: str
    response_channel_id: str
    disposition: DeliveryDisposition
    status_code: int | None
    error_code: str | None = None
    attempted_at: float = 0.0


@dataclass(frozen=True)
class RequestRecord:
    """Request/Response/Delivery 生命周期的只读快照。"""

    request_id: str
    run_id: str
    generation: int
    event_id: str
    ingress_id: str
    event_type: str
    response_obligation_id: str
    response_channel_id: str
    delivery_id: str
    state: RequestState
    goal_outcome: GoalOutcome
    response: HostResponse | None
    delivery: DeliveryResult | None
    replays: int
    replay_failures: int
    created_at: float
    updated_at: float
    terminal_reason: str | None


@dataclass
class _RequestRecord:
    request_id: str
    run_id: str
    generation: int
    event_id: str
    ingress_id: str
    event_type: str
    response_obligation_id: str
    response_channel_id: str
    delivery_id: str
    ttl_seconds: float | None
    state: RequestState
    goal_outcome: GoalOutcome
    response: HostResponse | None
    delivery: DeliveryResult | None
    replays: int
    replay_failures: int
    created_at: float
    updated_at: float
    terminal_reason: str | None
    ready_event: threading.Event = field(
        default_factory=threading.Event, repr=False, compare=False
    )


def _request_snapshot(record: _RequestRecord) -> RequestRecord:
    return RequestRecord(
        request_id=record.request_id,
        run_id=record.run_id,
        generation=record.generation,
        event_id=record.event_id,
        ingress_id=record.ingress_id,
        event_type=record.event_type,
        response_obligation_id=record.response_obligation_id,
        response_channel_id=record.response_channel_id,
        delivery_id=record.delivery_id,
        state=record.state,
        goal_outcome=record.goal_outcome,
        response=(
            None
            if record.response is None
            else _copy_response(record.response)
        ),
        delivery=record.delivery,
        replays=record.replays,
        replay_failures=record.replay_failures,
        created_at=record.created_at,
        updated_at=record.updated_at,
        terminal_reason=record.terminal_reason,
    )


def _request_identity(
    value: object, code: str = HostResponseErrorCode.REQUEST_INVALID
) -> str:
    if type(value) is not str or value.strip() == "":
        raise HostResponseError(code)
    return value


def _request_generation(value: object) -> int:
    if type(value) is not int or value < 0:
        raise HostResponseError(HostResponseErrorCode.REQUEST_INVALID)
    return value


def _request_ttl(value: object) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise HostResponseError(HostResponseErrorCode.CONFIGURATION_INVALID)
    return float(value)


def _request_status(value: object) -> int:
    if type(value) is not int or not 200 <= value <= 599:
        raise HostResponseError(HostResponseErrorCode.SKILL_RESULT_INVALID)
    return value


def _request_headers(value: object) -> Mapping[str, str]:
    if not isinstance(value, Mapping):
        raise HostResponseError(HostResponseErrorCode.SKILL_RESULT_INVALID)
    headers: dict[str, str] = {}
    for key, item in value.items():
        if (
            type(key) is not str
            or key.strip() == ""
            or "\r" in key
            or "\n" in key
        ):
            raise HostResponseError(HostResponseErrorCode.SKILL_RESULT_INVALID)
        if type(item) is not str or "\r" in item or "\n" in item:
            raise HostResponseError(HostResponseErrorCode.SKILL_RESULT_INVALID)
        headers[key] = item
    return MappingProxyType(headers)


def _request_body(value: object) -> JSONValue:
    try:
        valid = is_json_value(value)
    except Exception:
        valid = False
    if not valid:
        raise HostResponseError(HostResponseErrorCode.SKILL_RESULT_INVALID)
    # 冻结 Host 权威内容：调用方随后修改自己的 SkillResult 不应改变待投递
    # Response；JSONValue 已排除循环容器，deepcopy 不会遇到自引用。不可复制
    # 的 Mapping 实现（例如 mappingproxy）一律按非法结果 fail-closed。
    try:
        return copy.deepcopy(value)  # type: ignore[return-value]
    except Exception:
        raise HostResponseError(
            HostResponseErrorCode.SKILL_RESULT_INVALID
        ) from None


def _request_error_token(value: object) -> str:
    if (
        type(value) is not str
        or value.strip() == ""
        or not all(ch.isalnum() or ch in "_.-" for ch in value)
    ):
        raise HostResponseError(HostResponseErrorCode.REQUEST_INVALID)
    return value


def _request_reason(value: object) -> str:
    """终态诊断允许可读空格，但拒绝控制字符与超长文本。"""

    if (
        type(value) is not str
        or value.strip() == ""
        or "\r" in value
        or "\n" in value
        or not value.isprintable()
        or len(value) > 128
    ):
        raise HostResponseError(HostResponseErrorCode.REQUEST_INVALID)
    return value


def _request_wait_timeout(value: object) -> float | None:
    """等待上限是可选的非负有限秒数；``None`` 表示一直等待。"""

    if value is None:
        return None
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < 0
    ):
        raise HostResponseError(HostResponseErrorCode.CONFIGURATION_INVALID)
    return float(value)


def _copy_response(response: "HostResponse") -> "HostResponse":
    """复制 HostResponse 内容，调用方不能通过返回对象改写权威 body。"""

    return HostResponse(
        request_id=response.request_id,
        response_obligation_id=response.response_obligation_id,
        status_code=response.status_code,
        headers=response.headers,
        body=copy.deepcopy(response.body),
        created_at=response.created_at,
    )


def _detached_response(response: "HostResponse") -> "HostResponse":
    """投递边界使用的内容副本：channel/adapter 不得改写 Host 权威内容。

    权威内容在 ``record_skill_result`` 记录时已深拷贝；这里再为每个投递/重放
    边界生成独立副本，使投递适配器的写入、以及后续 replay 都不会共享同一
    body 对象。与 RequestRecord 快照复制分开，避免复制故障注入耦合两条路径。
    """

    return _copy_response(response)


class HostResponseLifecycle:
    """Host 唯一的 Request → Skill Result → Response → Delivery 生命周期。

    本类不是第二套 Response Router/Registry：全部 ``deliveryId`` /
    ``responseObligationId`` / ``responseChannelId`` 的创建、三元权威校验、
    dispatch 计数和 waiter 完成都委托给注入的唯一
    :class:`ResponseObligationRegistry`。本类只维护请求级状态机、Skill Result
    到 Response 的组装、失败/异常终止的最终处置以及已完成 Response 的重放。

    边界约束：

    - ``SkillResult`` 以 ``request_id`` 直接寻址 Request，不携带 Delivery 身份；
    - ``HostResponse`` 不是 ``DeliveryResult``，Delivery 结果也不含 Goal outcome；
    - 只有 Host 的 ``record_goal_outcome`` 能写业务 Goal outcome；
    - 模型/提议对象不能创建、结清或映射任何 Response/Delivery 身份。

    并发与锁边界：

    - ``deliver``/``fail`` 先在生命周期锁内占用 ``DELIVERING``，再在锁外调用
      registry；``channel.deliver`` 执行期间不持有生命周期锁。
    - ``replay`` 在锁内登记 in-flight；``shutdown`` 先关闭新入口，再等待已登记
      replay 收敛，保证 shutdown 返回后不会再发生 replay 投递。
    - registry 的锁在 channel 写入期间保持持有；``ResponseChannel.deliver``
      不得回调本类中会再进入 registry 的 API（``accept``/``replay``/
      ``shutdown``/``stats``）。从 waiter 边界重入 ``deliver``/``abort`` 是受
      支持的：它们看到 ``DELIVERING`` 并稳定拒绝，不会死锁或二次写入。
    """

    def __init__(
        self,
        *,
        registry: ResponseObligationRegistry | None = None,
        clock: Callable[[], float] | None = None,
        default_ttl_seconds: float = 60.0,
    ) -> None:
        if registry is not None and not isinstance(
            registry, ResponseObligationRegistry
        ):
            raise HostResponseError(HostResponseErrorCode.CONFIGURATION_INVALID)
        if clock is not None and not callable(clock):
            raise HostResponseError(HostResponseErrorCode.CONFIGURATION_INVALID)
        if registry is None:
            try:
                self._registry = ResponseObligationRegistry(
                    clock=clock, default_ttl_seconds=default_ttl_seconds
                )
            except ResponseObligationError as exc:
                raise HostResponseError(
                    HostResponseErrorCode.CONFIGURATION_INVALID,
                    cause_code=exc.code,
                ) from None
        else:
            self._registry = registry
        if clock is not None:
            self._clock = clock
        elif registry is None:
            self._clock = time.time
        else:
            # 未显式注入 clock 时复用 registry 的时间域，保证 TTL 判定与
            # lifecycle 时间戳不会跨 clock domain 误判。
            self._clock = self._registry.current_time
        self._lock = threading.RLock()
        self._replay_condition = threading.Condition(self._lock)
        self._requests: dict[str, _RequestRecord] = {}
        self._inflight_replays = 0
        self._closed = False

    # -- read-only views ---------------------------------------------------

    @property
    def registry(self) -> ResponseObligationRegistry:
        """唯一权威三元表；生命周期层不复制其状态。"""

        return self._registry

    @property
    def closed(self) -> bool:
        with self._lock:
            return self._closed

    def get(self, request_id: str) -> RequestRecord | None:
        request = _request_identity(request_id)
        with self._lock:
            record = self._requests.get(request)
            return None if record is None else _request_snapshot(record)

    def stats(self) -> Mapping[str, int]:
        # 先在生命周期锁内取快照，再在锁外取 registry 统计：in-flight dispatch
        # 会长时间持有 registry 锁（channel 写入期间），若在生命周期锁内等待
        # 它，会让诊断/观测调用阻塞整个生命周期。
        with self._lock:
            records = list(self._requests.values())
            states = [record.state for record in records]
            replays = sum(record.replays for record in records)
            replay_failures = sum(
                record.replay_failures for record in records
            )
            goal_satisfied = sum(
                1
                for record in records
                if record.goal_outcome is GoalOutcome.SATISFIED
            )
            goal_not_satisfied = sum(
                1
                for record in records
                if record.goal_outcome is GoalOutcome.NOT_SATISFIED
            )
            goal_unknown = sum(
                1
                for record in records
                if record.goal_outcome is GoalOutcome.UNKNOWN
            )
        registry_stats = self._registry.stats()
        return {
            "requests": len(records),
            "waiting": states.count(RequestState.WAITING),
            "responseReady": states.count(RequestState.RESPONSE_READY),
            "delivering": states.count(RequestState.DELIVERING),
            "delivered": states.count(RequestState.DELIVERED),
            "failed": states.count(RequestState.FAILED),
            "aborted": states.count(RequestState.ABORTED),
            "nonTerminalRequests": sum(
                1 for state in states if not state.terminal
            ),
            "replays": replays,
            "replayFailures": replay_failures,
            "goalSatisfied": goal_satisfied,
            "goalNotSatisfied": goal_not_satisfied,
            "goalUnknown": goal_unknown,
            "obligations": registry_stats["obligations"],
            "activeObligations": registry_stats["active"],
            "dispatches": registry_stats["dispatches"],
        }

    # -- request lifecycle -------------------------------------------------

    def accept(
        self,
        event: Event,
        *,
        run_id: str,
        channel: ResponseChannel,
        generation: int = 1,
        request_id: str | None = None,
        ttl_seconds: float | None = None,
        delivery_id: str | None = None,
        response_obligation_id: str | None = None,
        response_channel_id: str | None = None,
    ) -> RequestRecord:
        """接收一次请求并创建唯一响应义务；此时尚无最终 Response。

        Event 无效时抛出既有的 ``EVENT_INVALID`` HostError，不创建任何记录。
        **生命周期内每个 ``request_id`` 只保留一条请求记录**，终态记录不会被
        删除或复用；同一稳定外部请求身份的重试/续接由上层 dedup 与 Run 关联
        负责，本模块不在原记录上重开义务。

        锁边界：clock 与 ``registry.create`` 都在生命周期锁外执行，因此注入
        clock 或 channel 回调重入生命周期 API 不会形成锁序环。
        """

        _validate_event(event)
        run = _request_identity(run_id)
        request_generation = _request_generation(generation)
        if request_id is not None:
            request = _request_identity(request_id)
        elif event.external_request_id is not None:
            # 外部请求身份同样只接受精确 str；避免 str 子类/恶意哈希进入
            # 生命周期字典键，也避免把错误收敛成 obligation 错误码。
            request = _request_identity(event.external_request_id)
        else:
            request = uuid.uuid4().hex
        ttl = None if ttl_seconds is None else _request_ttl(ttl_seconds)
        # clock 在锁外读取：clock 故障不产生任何记录，也不会持有锁重入。
        now = self._now()
        # 接收新请求前顺带 best-effort 清理到期请求，避免无人再调用 expire()
        # 时长期保留 ACTIVE 义务（清理自身非阻塞、失败不影响新请求）。
        self._reap_expired()

        # 锁边界规则：调用 registry 时绝不持有生命周期锁，避免与 channel
        # waiter 回调形成 registry lock ↔ lifecycle lock 的锁序环。
        with self._lock:
            if self._closed:
                raise HostResponseError(
                    HostResponseErrorCode.LIFECYCLE_CLOSED
                )
            if request in self._requests:
                raise HostResponseError(
                    HostResponseErrorCode.REQUEST_CONFLICT
                )
        try:
            obligation = self._registry.create(
                run_id=run,
                generation=request_generation,
                event_id=event.event_id,
                ingress_id=event.ingress_id,
                event_type=event.event_type,
                request_id=request,
                channel=channel,
                ttl_seconds=ttl,
                delivery_id=delivery_id,
                response_obligation_id=response_obligation_id,
                response_channel_id=response_channel_id,
            )
        except ResponseObligationError as exc:
            raise HostResponseError(
                HostResponseErrorCode.OBLIGATION_REJECTED,
                cause_code=exc.code,
            ) from None
        record = _RequestRecord(
            request_id=request,
            run_id=run,
            generation=request_generation,
            event_id=event.event_id,
            ingress_id=event.ingress_id,
            event_type=event.event_type,
            response_obligation_id=obligation.response_obligation_id,
            response_channel_id=obligation.response_channel_id,
            delivery_id=obligation.delivery_id,
            ttl_seconds=ttl,
            state=RequestState.WAITING,
            goal_outcome=GoalOutcome.UNKNOWN,
            response=None,
            delivery=None,
            replays=0,
            replay_failures=0,
            created_at=now,
            updated_at=now,
            terminal_reason=None,
        )
        with self._lock:
            closed = self._closed
            conflict = request in self._requests
            if not closed and not conflict:
                self._requests[request] = record
                return _request_snapshot(record)
        # 并发 accept 同一 request，或期间已 shutdown：锁外撤销本次新义务。
        self._revoke_quietly(obligation.response_obligation_id)
        if closed:
            raise HostResponseError(HostResponseErrorCode.LIFECYCLE_CLOSED)
        raise HostResponseError(HostResponseErrorCode.REQUEST_CONFLICT)

    def record_skill_result(self, result: SkillResult) -> HostResponse:
        """把 SDK 结果直接绑定回其 Request，组装唯一最终 Response。

        不 dispatch、不写 channel，也不改变 Goal outcome；重复结果被拒绝。
        """

        if not isinstance(result, SkillResult):
            raise HostResponseError(
                HostResponseErrorCode.SKILL_RESULT_INVALID
            )
        request = _request_identity(
            result.request_id, HostResponseErrorCode.SKILL_RESULT_INVALID
        )
        status = _request_status(result.status_code)
        headers = _request_headers(result.headers)
        body = _request_body(result.body)
        # clock 在锁外读取；其故障先于任何状态迁移暴露，随后再做 best-effort
        # 到期清理（清理自身不阻塞、失败不影响主流程）。
        now = self._now()
        self._reap_expired()

        with self._lock:
            record = self._record_locked(request)
            self._require_active_locked(record)
            if record.response is not None:
                raise HostResponseError(
                    HostResponseErrorCode.RESPONSE_ALREADY_RECORDED
                )
            if record.state is not RequestState.WAITING:
                raise HostResponseError(
                    HostResponseErrorCode.REQUEST_TERMINAL
                )
            response = HostResponse(
                request_id=record.request_id,
                response_obligation_id=record.response_obligation_id,
                status_code=status,
                headers=headers,
                body=body,
                created_at=now,
            )
            record.response = response
            record.state = RequestState.RESPONSE_READY
            record.updated_at = now
            record.ready_event.set()
            # 不把生命周期内部的权威可变 body 暴露给调用方。
            return _detached_response(response)

    def record_goal_outcome(
        self, request_id: str, outcome: GoalOutcome
    ) -> RequestRecord:
        """显式记录业务 Goal outcome；Delivery 路径永远不能调用它。

        ``UNKNOWN`` 可以被一次明确的 SATISFIED/NOT_SATISFIED 取代；后两者一旦
        写入即不可改写。该字段与 ``DeliveryResult`` 完全分离。
        """

        request = _request_identity(request_id)
        if type(outcome) is not GoalOutcome:
            raise HostResponseError(
                HostResponseErrorCode.GOAL_OUTCOME_INVALID
            )
        now = self._now()
        with self._lock:
            record = self._record_locked(request)
            if record.state is RequestState.ABORTED:
                raise HostResponseError(
                    HostResponseErrorCode.REQUEST_TERMINAL
                )
            current = record.goal_outcome
            if current is outcome:
                return _request_snapshot(record)
            if current is not GoalOutcome.UNKNOWN:
                raise HostResponseError(
                    HostResponseErrorCode.GOAL_OUTCOME_IMMUTABLE
                )
            record.goal_outcome = outcome
            record.updated_at = now
            return _request_snapshot(record)

    def wait_for_response(
        self, request_id: str, *, timeout: float | None = None
    ) -> RequestRecord:
        """等待 Request 离开 ``WAITING``，返回当时的只读快照。

        Skill Result 可以异步到达；调用方用本方法等待 Host 记录结果，而不
        轮询内部字段。``timeout`` 为秒且必须是非负有限数；超时抛稳定
        ``HOST_RESPONSE_WAIT_TIMEOUT``，且不改变 Request 状态。等待期间不
        持有生命周期锁，因此另一线程可以在 Skill Result 就绪时立即唤醒。
        """

        request = _request_identity(request_id)
        timeout_value = _request_wait_timeout(timeout)
        self._reap_expired()
        with self._lock:
            record = self._record_locked(request)
            if record.state is not RequestState.WAITING:
                return _request_snapshot(record)
            ready_event = record.ready_event
        if timeout_value is None:
            # 未指定超时也必须能被 TTL 到期唤醒：以小步轮询配合到期清理，
            # 避免 wait 永久阻塞在一个已被 EXPIRED 的义务上。
            while not ready_event.wait(0.05):
                self._reap_expired()
                with self._lock:
                    if ready_event.is_set():
                        break
        elif not ready_event.wait(timeout_value):
            self._reap_expired()
            with self._lock:
                current = self._record_locked(request)
                if current.state is not RequestState.WAITING:
                    return _request_snapshot(current)
            raise HostResponseError(HostResponseErrorCode.WAIT_TIMEOUT)
        with self._lock:
            return _request_snapshot(self._record_locked(request))

    def deliver(self, request_id: str) -> DeliveryResult:
        """把已组装的 Response 投递到唯一绑定 waiter。

        - 未记录 Skill Result：抛 ``RESPONSE_NOT_READY``，不写 channel；
        - 重复/迟到/在途投递：返回 ``REJECTED``，不写 channel；
        - 成功：返回 ``DELIVERED``，只结清本次 obligation；
        - waiter 异常：返回 ``FAILED``，Request 进入 FAILED 终态。
        """

        request = _request_identity(request_id)
        # 先读 clock（锁外）：clock 故障不得发生在任何状态迁移之后，也不得
        # 在持锁状态下重入生命周期 API。
        now = self._now()
        self._reap_expired()
        with self._lock:
            record = self._record_locked(request)
            if record.state is RequestState.DELIVERED:
                return self._rejected_result(record, HostResponseErrorCode.REQUEST_TERMINAL)
            if record.state is RequestState.DELIVERING:
                return self._rejected_result(
                    record, HostResponseErrorCode.DELIVERY_IN_PROGRESS
                )
            if record.state in (RequestState.FAILED, RequestState.ABORTED):
                return self._rejected_result(record, HostResponseErrorCode.REQUEST_TERMINAL)
            if record.response is None or record.state is not RequestState.RESPONSE_READY:
                raise HostResponseError(
                    HostResponseErrorCode.RESPONSE_NOT_READY
                )
            # 占用 DELIVERING 后释放锁：dispatch 可能阻塞在 channel 上，
            # 不能让生命周期锁覆盖 registry/channel 的回调边界；内容副本也在
            # 锁外生成，避免大 body 深拷贝阻塞所有生命周期操作。
            response_ref = record.response
            delivery_id = record.delivery_id
            response_obligation_id = record.response_obligation_id
            response_channel_id = record.response_channel_id
            record.state = RequestState.DELIVERING
            record.updated_at = now
        try:
            response = _detached_response(response_ref)
        except BaseException:
            with self._lock:
                if record.state is RequestState.DELIVERING:
                    record.state = RequestState.RESPONSE_READY
                    record.updated_at = now
            raise
        try:
            result, state, reason = self._dispatch_unlocked(
                delivery_id=delivery_id,
                response_obligation_id=response_obligation_id,
                response_channel_id=response_channel_id,
                response=response,
                attempted_at=now,
                success_state=RequestState.DELIVERED,
                terminal_reason_on_success=None,
            )
        except BaseException:
            # 以 registry 真实终态收敛 Request；registry 查询/撤销必须在
            # 生命周期锁外执行（锁边界规则），且不得留下 ACTIVE 孤儿义务。
            fallback_state, fallback_reason = self._terminal_after_exception(
                response_obligation_id,
                fallback=RequestState.RESPONSE_READY,
                fallback_reason=None,
            )
            self._revoke_if_active(response_obligation_id)
            with self._lock:
                if record.state is RequestState.DELIVERING:
                    record.state = fallback_state
                    record.terminal_reason = fallback_reason
                    record.updated_at = now
            raise
        with self._lock:
            record.delivery = result
            record.state = state
            record.updated_at = result.attempted_at
            if state.terminal:
                record.terminal_reason = reason
        return result

    def fail(
        self,
        request_id: str,
        *,
        error_code: str = "EXECUTION_FAILED",
        status_code: int = 500,
    ) -> DeliveryResult:
        """以 Host 生成的失败 Response 完成最终响应责任。

        若 channel 仍 live，Host 会尝试把错误 Response 写入 waiter；即使写入
        成功，Request 仍保持 ``FAILED``，``goal_outcome`` 不变。channel 已关闭
        或写入失败时同样进入 ``FAILED``，不会遗留 ACTIVE obligation。
        """

        request = _request_identity(request_id)
        token = _request_error_token(error_code)
        status = _request_status(status_code)
        now = self._now()
        self._reap_expired()
        with self._lock:
            record = self._record_locked(request)
            self._require_active_locked(record)
            if record.response is not None:
                raise HostResponseError(
                    HostResponseErrorCode.RESPONSE_ALREADY_RECORDED
                )
            if record.state is not RequestState.WAITING:
                raise HostResponseError(
                    HostResponseErrorCode.REQUEST_TERMINAL
                )
            record.response = HostResponse(
                request_id=record.request_id,
                response_obligation_id=record.response_obligation_id,
                status_code=status,
                headers=MappingProxyType({"content-type": "application/json"}),
                body={"error": {"code": token}},
                created_at=now,
            )
            response_ref = record.response
            delivery_id = record.delivery_id
            response_obligation_id = record.response_obligation_id
            response_channel_id = record.response_channel_id
        # 在 DELIVERING 迁移之前、锁外生成内容副本：即使复制失败也不会把请求
        # 留在 DELIVERING 或留下 ACTIVE 义务。
        try:
            response = _detached_response(response_ref)
        except BaseException:
            with self._lock:
                if record.state is RequestState.WAITING:
                    record.response = None
            raise
        with self._lock:
            if record.state is not RequestState.WAITING:
                # 并发 abort/其他终态在本函数期间胜出：不得把 Host 失败响应
                # 附加到已被他人收敛的请求上，保持终态快照一致。
                record.response = None
                raise HostResponseError(
                    HostResponseErrorCode.REQUEST_TERMINAL
                )
            record.state = RequestState.DELIVERING
            record.updated_at = now
        try:
            result, state, reason = self._dispatch_unlocked(
                delivery_id=delivery_id,
                response_obligation_id=response_obligation_id,
                response_channel_id=response_channel_id,
                response=response,
                attempted_at=now,
                success_state=RequestState.FAILED,
                terminal_reason_on_success="execution failed",
            )
        except BaseException:
            # 与 deliver 相同的收敛规则：以 registry 真实终态为准，并保证
            # 不遗留 ACTIVE 孤儿义务；全部 registry 调用在锁外完成。
            fallback_state, fallback_reason = self._terminal_after_exception(
                response_obligation_id,
                fallback=RequestState.FAILED,
                fallback_reason="execution failed",
            )
            self._revoke_if_active(response_obligation_id)
            with self._lock:
                if record.state is RequestState.DELIVERING:
                    record.state = fallback_state
                    record.terminal_reason = fallback_reason
                    record.updated_at = now
                    record.ready_event.set()
            raise
        with self._lock:
            record.delivery = result
            record.state = state
            record.updated_at = result.attempted_at
            record.terminal_reason = reason
            record.ready_event.set()
        return result

    def abort(self, request_id: str, *, reason: str = "aborted") -> RequestRecord:
        """异常终止：撤销未完成 obligation，并记录最终 ABORTED 责任。"""

        request = _request_identity(request_id)
        reason_value = _request_reason(reason)
        # 异常终止不得依赖注入 clock 正常工作；clock 故障时退回 wall clock，
        # 仍须完成 ABORTED 状态迁移和 obligation 撤销。
        now = self._now_or_wallclock()
        with self._lock:
            record = self._record_locked(request)
            if record.state is RequestState.ABORTED:
                return _request_snapshot(record)
            if record.state in (
                RequestState.DELIVERED,
                RequestState.FAILED,
            ):
                raise HostResponseError(
                    HostResponseErrorCode.REQUEST_TERMINAL
                )
            if record.state is RequestState.DELIVERING:
                raise HostResponseError(
                    HostResponseErrorCode.DELIVERY_IN_PROGRESS
                )
            record.state = RequestState.ABORTED
            record.terminal_reason = reason_value
            record.updated_at = now
            record.ready_event.set()
            snapshot = _request_snapshot(record)
            response_obligation_id = record.response_obligation_id
        # 锁外撤销：不持有生命周期锁调用 registry。
        self._revoke_if_active(response_obligation_id)
        return snapshot

    def shutdown(self) -> int:
        """关闭生命周期并把未开始投递的请求转为 ABORTED，返回处理数量。

        该入口保证 Host 不会在退出时把 WAITING/RESPONSE_READY 留在无人负责
        的状态，也不会留下 ACTIVE response obligation。已经在 ``DELIVERING``
        的请求由正在执行的 dispatch 完成/失败并写入终态，不由 shutdown 抢写；
        已在关闭前登记的 replay 会完成当前操作，shutdown 等待其收敛后才返回，
        因而返回后不会再有 replay dispatch。重复调用为幂等空操作。
        """

        # clock 在锁外读取一次并在循环内复用；clock 故障不得阻止 shutdown 完成
        # 撤销（否则会留下永久 ACTIVE 义务），也不得在持锁时重入注入 clock。
        now = self._now_or_wallclock()
        with self._lock:
            self._closed = True
            aborted = 0
            to_revoke: list[str] = []
            for record in self._requests.values():
                if record.state.terminal or record.state is RequestState.DELIVERING:
                    continue
                to_revoke.append(record.response_obligation_id)
                record.state = RequestState.ABORTED
                record.terminal_reason = "lifecycle shutdown"
                record.updated_at = now
                record.ready_event.set()
                aborted += 1
            # replay 在关闭前已登记时允许完成，但 shutdown 必须等它收敛；
            # Condition.wait 会释放生命周期锁，replay 才能完成状态回写。
            while self._inflight_replays:
                self._replay_condition.wait()
        # 锁外撤销：不持有生命周期锁调用 registry，且每条都尽力执行。
        for obligation_id in to_revoke:
            self._revoke_quietly(obligation_id)
        return aborted

    def replay(
        self,
        request_id: str,
        *,
        channel: ResponseChannel,
        delivery_id: str | None = None,
        response_obligation_id: str | None = None,
        response_channel_id: str | None = None,
    ) -> DeliveryResult:
        """把已完成的 Response 重放到新的 live waiter，不重新执行 Skill。

        每次 replay 使用新的 obligation/channel/delivery 三元，原义务及其
        settled 状态不变；重放失败不会改变原请求的 DELIVERED 状态，也不会
        留下 ACTIVE 的新义务。重放只允许在 ``DELIVERED`` 之后发起。

        replay 在关闭前登记为 in-flight。shutdown 会关闭新入口并等待这些
        已登记操作完成，因此不会在 shutdown 返回后出现迟到的 replay 投递。
        """

        request = _request_identity(request_id)
        with self._lock:
            if self._closed:
                raise HostResponseError(
                    HostResponseErrorCode.LIFECYCLE_CLOSED
                )
            record = self._record_locked(request)
            if (
                record.state is not RequestState.DELIVERED
                or record.response is None
            ):
                raise HostResponseError(
                    HostResponseErrorCode.REPLAY_NOT_ALLOWED
                )
            original = record.response
            run_id = record.run_id
            record_generation = record.generation
            event_id = record.event_id
            ingress_id = record.ingress_id
            record_event_type = record.event_type
            record_request_id = record.request_id
            record_ttl = record.ttl_seconds
            # 与 _closed 检查在同一临界区内登记，shutdown 不可能漏掉此 replay。
            self._inflight_replays += 1

        replay_obligation_id: str | None = None
        try:
            # registry.create 与 dispatch 均在生命周期锁外执行。
            now = self._now()
            try:
                replay_obligation = self._registry.create(
                    run_id=run_id,
                    generation=record_generation,
                    event_id=event_id,
                    ingress_id=ingress_id,
                    event_type=record_event_type,
                    request_id=record_request_id,
                    channel=channel,
                    ttl_seconds=record_ttl,
                    delivery_id=delivery_id,
                    response_obligation_id=response_obligation_id,
                    response_channel_id=response_channel_id,
                )
            except ResponseObligationError as exc:
                raise HostResponseError(
                    HostResponseErrorCode.REPLAY_NOT_ALLOWED,
                    cause_code=exc.code,
                ) from None

            replay_obligation_id = replay_obligation.response_obligation_id
            rebound = HostResponse(
                request_id=original.request_id,
                response_obligation_id=replay_obligation_id,
                status_code=original.status_code,
                headers=original.headers,
                body=copy.deepcopy(original.body),
                created_at=now,
            )
            # replay 的 waiter 同样可能在 channel 回调内重入；dispatch 不持有
            # 生命周期锁，避免与 registry 的锁顺序形成环。
            result, _state, _reason = self._dispatch_unlocked(
                delivery_id=replay_obligation.delivery_id,
                response_obligation_id=replay_obligation_id,
                response_channel_id=replay_obligation.response_channel_id,
                response=rebound,
                attempted_at=now,
                success_state=RequestState.DELIVERED,
                terminal_reason_on_success=None,
            )
            with self._lock:
                record.updated_at = result.attempted_at
                if result.disposition is DeliveryDisposition.DELIVERED:
                    record.replays += 1
                else:
                    record.replay_failures += 1
            if result.disposition is not DeliveryDisposition.DELIVERED:
                # 预检失败（例如 channel 已关闭）时 registry 义务仍是 ACTIVE；
                # 锁外撤销，避免留下第二套无人完成的义务。
                self._revoke_if_active(replay_obligation_id)
            return result
        except BaseException:
            # 包括创建 obligation 后的内容复制/dispatch 异常：不得遗留 ACTIVE
            # 新义务。若义务已 settled/failed，_revoke_if_active 为无操作。
            if replay_obligation_id is not None:
                self._revoke_if_active(replay_obligation_id)
            raise
        finally:
            with self._lock:
                self._inflight_replays -= 1
                self._replay_condition.notify_all()

    # -- internal ---------------------------------------------------------

    def _terminal_after_exception(
        self,
        response_obligation_id: str,
        *,
        fallback: RequestState,
        fallback_reason: str | None,
    ) -> tuple[RequestState, str | None]:
        """以 registry 真实终态收敛 Request；必须在生命周期锁外调用。"""

        try:
            snapshot = self._registry.get(response_obligation_id)
        except ResponseObligationError:
            return fallback, fallback_reason
        if snapshot is None:
            return fallback, fallback_reason
        if snapshot.state is ResponseObligationState.SETTLED:
            return RequestState.DELIVERED, "delivered"
        if snapshot.state is ResponseObligationState.FAILED:
            return (
                RequestState.FAILED,
                ResponseObligationErrorCode.DELIVERY_FAILED,
            )
        return fallback, fallback_reason

    def _revoke_if_active(self, response_obligation_id: str) -> None:
        """撤销仍 ACTIVE 的义务；必须在生命周期锁外调用。"""

        try:
            snapshot = self._registry.get(response_obligation_id)
            if (
                snapshot is not None
                and snapshot.state is ResponseObligationState.ACTIVE
            ):
                self._registry.revoke(response_obligation_id)
        except ResponseObligationError:
            pass

    def _revoke_quietly(self, response_obligation_id: str) -> None:
        """无条件尽力撤销；必须在生命周期锁外调用。"""

        try:
            self._registry.revoke(response_obligation_id)
        except ResponseObligationError:
            pass

    def _record_locked(self, request_id: str) -> _RequestRecord:
        record = self._requests.get(request_id)
        if record is None:
            raise HostResponseError(
                HostResponseErrorCode.REQUEST_NOT_FOUND
            )
        return record

    @staticmethod
    def _require_active_locked(record: _RequestRecord) -> None:
        if record.state.terminal:
            raise HostResponseError(
                HostResponseErrorCode.REQUEST_TERMINAL
            )

    def _rejected_result(
        self, record: _RequestRecord, error_code: str
    ) -> DeliveryResult:
        """构造被拒绝的 DeliveryResult；不读取 clock（锁内安全）。

        被拒绝的尝试时间复用请求最近一次的 Host 时间戳，避免在持锁状态下
        重入注入 clock，同时保证诊断时间可复现。
        """

        response = record.response
        return DeliveryResult(
            request_id=record.request_id,
            delivery_id=record.delivery_id,
            response_obligation_id=record.response_obligation_id,
            response_channel_id=record.response_channel_id,
            disposition=DeliveryDisposition.REJECTED,
            status_code=None if response is None else response.status_code,
            error_code=error_code,
            attempted_at=record.updated_at,
        )

    def _rejected_result_locked(
        self, record: _RequestRecord, error_code: str
    ) -> DeliveryResult:
        """兼容别名：语义与 :meth:`_rejected_result` 相同。"""

        return self._rejected_result(record, error_code)

    def _dispatch_unlocked(
        self,
        *,
        delivery_id: str,
        response_obligation_id: str,
        response_channel_id: str,
        response: HostResponse,
        attempted_at: float,
        success_state: RequestState,
        terminal_reason_on_success: str | None,
    ) -> tuple[DeliveryResult, RequestState, str | None]:
        """执行一次 registry dispatch；不读 clock、不持有生命周期锁。

        ``attempted_at`` 由调用方在状态迁移前读取，因此 clock 故障不会发生
        在 dispatch 成功之后，也不会把“已成功投递”报告成异常。
        """

        try:
            self._registry.dispatch(
                delivery_id=delivery_id,
                response_obligation_id=response_obligation_id,
                response_channel_id=response_channel_id,
                response=response,
            )
        except ResponseObligationError as exc:
            if exc.code is ResponseObligationErrorCode.SETTLED:
                result = DeliveryResult(
                    request_id=response.request_id,
                    delivery_id=delivery_id,
                    response_obligation_id=response_obligation_id,
                    response_channel_id=response_channel_id,
                    disposition=DeliveryDisposition.REJECTED,
                    status_code=response.status_code,
                    error_code=exc.code,
                    attempted_at=attempted_at,
                )
                return result, RequestState.DELIVERED, "delivered"
            # 该义务已经无法完成（过期、channel 关闭、旧 generation 等）；
            # 在读取任何 clock 之前先撤销仍 ACTIVE 的义务，避免请求 FAILED 后
            # 留下孤儿义务，也避免 clock 故障跳过撤销。
            self._revoke_if_active(response_obligation_id)
            result = DeliveryResult(
                request_id=response.request_id,
                delivery_id=delivery_id,
                response_obligation_id=response_obligation_id,
                response_channel_id=response_channel_id,
                disposition=DeliveryDisposition.FAILED,
                status_code=response.status_code,
                error_code=exc.code,
                attempted_at=attempted_at,
            )
            return result, RequestState.FAILED, exc.code
        result = DeliveryResult(
            request_id=response.request_id,
            delivery_id=delivery_id,
            response_obligation_id=response_obligation_id,
            response_channel_id=response_channel_id,
            disposition=DeliveryDisposition.DELIVERED,
            status_code=response.status_code,
            error_code=None,
            attempted_at=attempted_at,
        )
        return result, success_state, terminal_reason_on_success

    def expire(self, *, now: float | None = None) -> int:
        """结算已到期义务并把对应请求收敛为 FAILED，返回处理数量。

        ``ResponseObligationRegistry`` 是唯一的 ACTIVE→EXPIRED 迁移所有者；
        本方法把仍处于 WAITING/RESPONSE_READY 的请求转为 FAILED、唤醒等待者，
        保证没有永久未决请求或永久 ACTIVE 义务。重复调用幂等。

        非阻塞：若 registry 正在一次 in-flight dispatch 中持有锁（channel 写入
        阶段），本次立即返回 0，由下一次调用或 ``wait_for_response`` 轮询重试，
        避免诊断/清理路径阻塞在 channel 上。

        TTL 判定使用 **registry 自己的 clock 时间域**（``expires_at`` 由 registry
        计算）：默认不传 ``now``，即由 registry 读取自身 clock；只有调用方明确
        知道同一时间域时才传 ``now``。registry clock 故障时不执行任何过期迁移。
        """

        try:
            if now is None:
                expired_obligations = self._registry.try_expire()
            else:
                expired_obligations = self._registry.try_expire(
                    now=_request_ttl(now)
                )
        except ResponseObligationError:
            return 0
        if not expired_obligations:
            return 0
        # 诊断时间戳使用 lifecycle 时间域；TTL 判定已由 registry clock 完成。
        return self._mark_expired(
            expired_obligations, self._now_or_wallclock()
        )

    def _mark_expired(
        self, expired_obligations: tuple[str, ...], now_value: float
    ) -> int:
        wanted = set(expired_obligations)
        settled = 0
        with self._lock:
            for record in self._requests.values():
                if record.response_obligation_id not in wanted:
                    continue
                if record.state not in (
                    RequestState.WAITING,
                    RequestState.RESPONSE_READY,
                ):
                    continue
                record.state = RequestState.FAILED
                record.terminal_reason = "ttl expired"
                record.updated_at = now_value
                record.delivery = DeliveryResult(
                    request_id=record.request_id,
                    delivery_id=record.delivery_id,
                    response_obligation_id=record.response_obligation_id,
                    response_channel_id=record.response_channel_id,
                    disposition=DeliveryDisposition.FAILED,
                    status_code=(
                        None if record.response is None else record.response.status_code
                    ),
                    error_code=ResponseObligationErrorCode.EXPIRED,
                    attempted_at=now_value,
                )
                record.ready_event.set()
                settled += 1
        return settled

    def _reap_expired(self) -> None:
        """在锁外 best-effort 清理到期请求；失败不影响主流程。"""

        try:
            self.expire()
        except HostResponseError:
            pass

    def _now(self) -> float:
        """读取注入 clock；只应在不持有生命周期锁时调用。"""

        return self._now_locked()

    def _now_or_wallclock(self) -> float:
        """clock 故障时退回 wall clock，用于诊断时间与 shutdown/expire。"""

        try:
            return self._now_locked()
        except HostResponseError:
            return time.time()

    def _now_locked(self) -> float:
        try:
            raw = self._clock()
        except Exception:
            raise HostResponseError(
                HostResponseErrorCode.CONFIGURATION_INVALID
            ) from None
        if (
            isinstance(raw, bool)
            or not isinstance(raw, (int, float))
            or not math.isfinite(raw)
        ):
            raise HostResponseError(
                HostResponseErrorCode.CONFIGURATION_INVALID
            )
        return float(raw)
