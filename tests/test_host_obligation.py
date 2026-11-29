"""SR-011 AC-011-05 Host 模块前置：权威响应义务三元绑定。

覆盖 Host-owned response obligation / delivery / channel 表：

- 创建与绑定 Run/generation/Event/request 身份及三个 opaque ID；
- active / settled / expired / revoked 状态机与注入时钟；
- dispatch 前原子校验，合法三元只完成绑定 waiter 一次；
- 投递失败进入 FAILED、尝试次数与稳定错误码，失败后不可重试为成功；
- 重入 clock/waiter 与 close/dispatch 串行化下不产生第二次写入；
- 缺参/空值、非空错配、跨 Run/request/generation、并行流交换、已结清、
  失败、过期、撤销、重复 deliveryId、迟到回调与旧 generation 的 fail-closed；
- hostile `str` 子类、适配器属性异常收敛为稳定错误码；
- TTL 到期 dispatch 只拒绝不改写原义务，终态 liveness 与活跃身份唯一性；
- 失败 dispatch 的计数断言：dispatch=0、错误流写入=0、原义务/新 Run 不变。

测试只使用本地计数型 waiter/channel/clock 替身，不调用 OpenAMSM、Provider
或 Compiler，也不伪造 Owner outcome。本测试证明 Host 模块前置，不证明
AC-011-05 系统组合或真实 E2E。
"""

from __future__ import annotations

import math
import threading
import unittest
from dataclasses import fields
from typing import Any

from ca_agent_next.host import (
    DeliveryReceipt,
    ResponseObligationError,
    ResponseObligationErrorCode,
    ResponseObligationRegistry,
    ResponseObligationState,
)

CLOCK_START = 1000.0
DEFAULT_TTL = 30.0
_UNSET = object()


class CountingClock:
    """可手动推进的本地时钟替身。"""

    def __init__(self, value: float = CLOCK_START) -> None:
        self.value = float(value)
        self.calls = 0
        self._lock = threading.Lock()

    def __call__(self) -> float:
        with self._lock:
            self.calls += 1
            return self.value

    def advance(self, seconds: float) -> float:
        self.value += seconds
        return self.value


class CountingWaiter:
    """只记录完成次数与 receipt 的 waiter 替身。"""

    def __init__(self) -> None:
        self.completions = 0
        self.receipts: list[DeliveryReceipt] = []

    def complete(self, receipt: DeliveryReceipt) -> None:
        self.completions += 1
        self.receipts.append(receipt)


class CountingChannel:
    """记录写次数、写目标与 waiter 完成次数的 channel 替身。"""

    def __init__(self) -> None:
        self.waiter = CountingWaiter()
        self.writes = 0
        self.receipts: list[DeliveryReceipt] = []

    def deliver(self, receipt: DeliveryReceipt) -> None:
        self.writes += 1
        self.receipts.append(receipt)
        self.waiter.complete(receipt)


class FailingChannel:
    """``deliver`` 立即抛异常且不写 waiter 的 channel 替身。"""

    def __init__(self, error: BaseException | None = None) -> None:
        self.error = (
            RuntimeError("adapter exploded: secret detail")
            if error is None
            else error
        )
        self.attempts = 0

    def deliver(self, receipt: DeliveryReceipt) -> None:
        self.attempts += 1
        raise self.error


class BlockingChannel:
    """``deliver`` 阻塞到测试放行，用于验证 close/dispatch 串行化。"""

    def __init__(self) -> None:
        self.waiter = CountingWaiter()
        self.entered = threading.Event()
        self.release = threading.Event()
        self.writes = 0
        self.receipts: list[DeliveryReceipt] = []

    def deliver(self, receipt: DeliveryReceipt) -> None:
        self.entered.set()
        if not self.release.wait(5):
            raise RuntimeError("blocking channel was never released")
        self.writes += 1
        self.receipts.append(receipt)
        self.waiter.complete(receipt)


class ReentrantChannel(CountingChannel):
    """写入后从 waiter 边界重入同一 registry 的 channel 替身。"""

    def __init__(self) -> None:
        super().__init__()
        self.reenter: Any = None
        self.reentry_error: ResponseObligationError | None = None

    def deliver(self, receipt: DeliveryReceipt) -> None:
        super().deliver(receipt)
        if self.reenter is not None:
            try:
                self.reenter()
            except ResponseObligationError as exc:
                self.reentry_error = exc


class ReentrantClock(CountingClock):
    """第一次被调用时可重入 registry 的注入时钟替身。"""

    def __init__(self) -> None:
        super().__init__()
        self.on_call: Any = None

    def __call__(self) -> float:
        value = super().__call__()
        callback = self.on_call
        if callback is not None:
            self.on_call = None
            callback()
        return value


class RaisingDeliverPropertyChannel:
    """``deliver`` 访问即抛异常的适配器替身。"""

    @property
    def deliver(self) -> Any:
        raise RuntimeError("adapter property exploded")


class NonCallableDeliverChannel:
    """``deliver`` 不是 callable 的适配器替身。"""

    @property
    def deliver(self) -> Any:
        return 42


class FlakyDeliverPropertyChannel:
    """创建后 ``deliver`` 属性访问开始抛异常的适配器替身。"""

    def __init__(self) -> None:
        self.raise_on_access = False
        self.writes = 0

    @property
    def deliver(self) -> Any:
        if self.raise_on_access:
            raise RuntimeError("adapter property changed")
        return self._write

    def _write(self, receipt: DeliveryReceipt) -> None:
        self.writes += 1


class UnhashableStr(str):
    __hash__ = None  # type: ignore[assignment]


class HashRaisesStr(str):
    def __hash__(self) -> int:
        raise RuntimeError("hostile hash executed")


class EqLiesStr(str):
    def __eq__(self, other: object) -> bool:
        return True

    __hash__ = str.__hash__


class ObligationTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = CountingClock()
        self.registry = ResponseObligationRegistry(
            clock=self.clock, default_ttl_seconds=DEFAULT_TTL
        )
        self.channel_a = CountingChannel()
        self.channel_b = CountingChannel()

    def create(
        self,
        *,
        channel: Any = _UNSET,
        run_id: str = "run-a",
        generation: int = 1,
        event_id: str = "event-a",
        ingress_id: str = "ingress-a",
        event_type: str = "test.event",
        request_id: str | None = "request-a",
        **overrides: Any,
    ) -> Any:
        return self.registry.create(
            run_id=run_id,
            generation=generation,
            event_id=event_id,
            ingress_id=ingress_id,
            event_type=event_type,
            request_id=request_id,
            channel=self.channel_a if channel is _UNSET else channel,
            **overrides,
        )

    def assert_code(self, expected: str, callback: Any) -> ResponseObligationError:
        with self.assertRaises(ResponseObligationError) as ctx:
            callback()
        self.assertEqual(ctx.exception.code, expected)
        self.assertEqual(str(ctx.exception), ctx.exception.safe_message)
        return ctx.exception

    def dispatch(self, binding: Any) -> DeliveryReceipt:
        return self.registry.dispatch(
            delivery_id=binding.delivery_id,
            response_obligation_id=binding.response_obligation_id,
            response_channel_id=binding.response_channel_id,
        )


class CreationBindingTests(ObligationTestBase):
    def test_create_binds_host_owned_identity_and_event_context(self) -> None:
        binding = self.create()

        for value in (
            binding.response_obligation_id,
            binding.response_channel_id,
            binding.delivery_id,
        ):
            self.assertTrue(value)
            self.assertEqual(len(value), 32)
            self.assertTrue(all(ch in "0123456789abcdef" for ch in value))

        self.assertNotEqual(
            binding.response_obligation_id, binding.response_channel_id
        )
        self.assertNotEqual(binding.response_obligation_id, binding.delivery_id)
        self.assertNotEqual(binding.response_channel_id, binding.delivery_id)

        self.assertEqual(binding.run_id, "run-a")
        self.assertEqual(binding.generation, 1)
        self.assertEqual(binding.event_id, "event-a")
        self.assertEqual(binding.ingress_id, "ingress-a")
        self.assertEqual(binding.event_type, "test.event")
        self.assertEqual(binding.request_id, "request-a")
        self.assertIs(binding.state, ResponseObligationState.ACTIVE)
        self.assertTrue(binding.active)
        self.assertEqual(binding.created_at, CLOCK_START)
        self.assertEqual(binding.expires_at, CLOCK_START + DEFAULT_TTL)
        self.assertIsNone(binding.settled_at)
        self.assertIsNone(binding.terminal_reason)

        self.assertTrue(self.registry.channel_live(binding.response_channel_id))
        self.assertEqual(self.registry.current_generation("run-a"), 1)
        self.assertEqual(self.registry.dispatch_count, 0)
        self.assertEqual(
            self.registry.stats(),
            {
                "obligations": 1,
                "active": 1,
                "delivering": 0,
                "settled": 0,
                "failed": 0,
                "expired": 0,
                "revoked": 0,
                "channels": 1,
                "liveChannels": 1,
                "dispatches": 0,
            },
        )
        self.assertEqual(self.clock.calls, 1)
        self.assertEqual(self.registry.get(binding.response_obligation_id), binding)

    def test_create_rejects_invalid_identity_generation_channel_and_ttl(self) -> None:
        invalid_identities: tuple[Any, ...] = ("", "   ", 123, None)
        for field in ("run_id", "event_id", "ingress_id", "event_type"):
            for value in invalid_identities:
                with self.subTest(field=field, value=value):
                    self.assert_code(
                        ResponseObligationErrorCode.IDENTITY_INVALID,
                        lambda: self.create(**{field: value}),
                    )
        for value in ("", "   ", 123):
            with self.subTest(field="request_id", value=value):
                self.assert_code(
                    ResponseObligationErrorCode.IDENTITY_INVALID,
                    lambda: self.create(request_id=value),
                )
        for value in (-1, 1.5, "1", None, True):
            with self.subTest(generation=value):
                self.assert_code(
                    ResponseObligationErrorCode.IDENTITY_INVALID,
                    lambda: self.create(generation=value),
                )
        for value in (None, object()):
            with self.subTest(channel=value):
                self.assert_code(
                    ResponseObligationErrorCode.IDENTITY_INVALID,
                    lambda: self.create(channel=value),
                )
        for value in (0, -1, math.inf, math.nan, True, "30"):
            with self.subTest(ttl=value):
                self.assert_code(
                    ResponseObligationErrorCode.CONFIGURATION_INVALID,
                    lambda: self.create(ttl_seconds=value),
                )

        self.assertEqual(self.registry.stats()["obligations"], 0)
        self.assertEqual(self.registry.dispatch_count, 0)
        self.assertIsNone(self.registry.current_generation("run-a"))
        self.assertEqual(self.clock.calls, 0)

    def test_duplicate_delivery_id_is_rejected_without_mutation(self) -> None:
        first = self.create(delivery_id="delivery-dup")
        before = self.registry.get(first.response_obligation_id)
        self.assertIsNotNone(before)

        self.assert_code(
            ResponseObligationErrorCode.DELIVERY_ID_DUPLICATE,
            lambda: self.create(
                channel=self.channel_b,
                run_id="run-b",
                event_id="event-b",
                ingress_id="ingress-b",
                delivery_id="delivery-dup",
            ),
        )

        self.assertEqual(self.registry.get(first.response_obligation_id), before)
        self.assertEqual(self.registry.stats()["obligations"], 1)
        self.assertIsNone(self.registry.current_generation("run-b"))
        self.assertEqual(self.channel_a.writes, 0)
        self.assertEqual(self.channel_a.waiter.completions, 0)
        self.assertEqual(self.channel_b.writes, 0)
        self.assertEqual(self.clock.calls, 1)

    def test_duplicate_obligation_id_and_channel_id_are_rejected(self) -> None:
        first = self.create()
        self.assert_code(
            ResponseObligationErrorCode.IDENTITY_INVALID,
            lambda: self.create(
                channel=self.channel_b,
                run_id="run-b",
                response_obligation_id=first.response_obligation_id,
            ),
        )
        self.assert_code(
            ResponseObligationErrorCode.CHANNEL_NOT_LIVE,
            lambda: self.create(
                channel=CountingChannel(),
                run_id="run-b",
                response_channel_id=first.response_channel_id,
            ),
        )
        self.assertEqual(self.registry.stats()["obligations"], 1)
        self.assertEqual(self.clock.calls, 1)

    def test_reusing_a_bound_channel_object_is_rejected(self) -> None:
        first = self.create()
        self.assert_code(
            ResponseObligationErrorCode.CHANNEL_ALREADY_BOUND,
            lambda: self.create(
                channel=self.channel_a,
                run_id="run-b",
                event_id="event-b",
            ),
        )
        self.assertEqual(self.registry.stats()["obligations"], 1)
        self.assertTrue(self.registry.channel_live(first.response_channel_id))
        self.assertEqual(self.clock.calls, 1)

    def test_older_generation_cannot_create_obligation(self) -> None:
        current = self.create(generation=2, event_id="event-2")
        self.assert_code(
            ResponseObligationErrorCode.STALE_SM_CONTEXT,
            lambda: self.create(
                channel=self.channel_b,
                generation=1,
                event_id="event-old",
            ),
        )
        self.assertEqual(self.registry.current_generation("run-a"), 2)
        self.assertEqual(self.registry.stats()["obligations"], 1)
        self.assertIsNotNone(self.registry.get(current.response_obligation_id))
        self.assertEqual(self.clock.calls, 1)

    def test_invalid_default_ttl_and_clock_fail_closed(self) -> None:
        for value in (0, -1, math.inf, math.nan, True, "30"):
            with self.subTest(ttl=value):
                with self.assertRaises(ResponseObligationError) as ctx:
                    ResponseObligationRegistry(default_ttl_seconds=value)
                self.assertEqual(
                    ctx.exception.code,
                    ResponseObligationErrorCode.CONFIGURATION_INVALID,
                )
        broken = ResponseObligationRegistry(clock=lambda: math.nan)
        self.assert_code(
            ResponseObligationErrorCode.CONFIGURATION_INVALID,
            lambda: broken.create(
                run_id="run-a",
                generation=1,
                event_id="event-a",
                ingress_id="ingress-a",
                event_type="test.event",
                channel=CountingChannel(),
            ),
        )
        self.assertEqual(broken.stats()["obligations"], 0)


class DispatchAcceptanceTests(ObligationTestBase):
    def test_valid_triple_completes_bound_waiter_exactly_once(self) -> None:
        binding = self.create()
        receipt = self.dispatch(binding)

        self.assertIsInstance(receipt, DeliveryReceipt)
        self.assertEqual(receipt.delivery_id, binding.delivery_id)
        self.assertEqual(
            receipt.response_obligation_id, binding.response_obligation_id
        )
        self.assertEqual(receipt.response_channel_id, binding.response_channel_id)
        self.assertEqual(receipt.run_id, "run-a")
        self.assertEqual(receipt.generation, 1)
        self.assertEqual(receipt.event_id, "event-a")
        self.assertEqual(receipt.ingress_id, "ingress-a")
        self.assertEqual(receipt.event_type, "test.event")
        self.assertEqual(receipt.request_id, "request-a")
        self.assertEqual(receipt.delivered_at, CLOCK_START)

        self.assertEqual(self.channel_a.writes, 1)
        self.assertEqual(self.channel_a.waiter.completions, 1)
        self.assertIs(self.channel_a.receipts[0], receipt)
        self.assertIs(self.channel_a.waiter.receipts[0], receipt)
        self.assertEqual(self.registry.dispatch_count, 1)
        self.assertEqual(self.clock.calls, 2)

        settled = self.registry.get(binding.response_obligation_id)
        assert settled is not None
        self.assertIs(settled.state, ResponseObligationState.SETTLED)
        self.assertFalse(settled.active)
        self.assertEqual(settled.settled_at, CLOCK_START)
        self.assertEqual(settled.terminal_reason, "delivered")
        self.assertEqual(self.registry.stats()["dispatches"], 1)

    def test_duplicate_or_late_dispatch_after_settled_does_not_write_again(self) -> None:
        binding = self.create()
        self.dispatch(binding)
        settled = self.registry.get(binding.response_obligation_id)
        assert settled is not None

        self.assert_code(
            ResponseObligationErrorCode.SETTLED, lambda: self.dispatch(binding)
        )
        self.assertEqual(self.registry.get(binding.response_obligation_id), settled)
        self.assertEqual(self.channel_a.writes, 1)
        self.assertEqual(self.channel_a.waiter.completions, 1)
        self.assertEqual(self.registry.dispatch_count, 1)

    def test_legal_dispatch_does_not_touch_another_obligation(self) -> None:
        first = self.create()
        second = self.create(
            channel=self.channel_b, event_id="event-b", ingress_id="ingress-b"
        )
        second_before = self.registry.get(second.response_obligation_id)
        self.assertIsNotNone(second_before)

        self.dispatch(first)

        self.assertEqual(
            self.registry.get(second.response_obligation_id), second_before
        )
        self.assertEqual(self.channel_a.writes, 1)
        self.assertEqual(self.channel_b.writes, 0)
        self.assertEqual(self.channel_b.waiter.completions, 0)
        self.assertEqual(
            self.registry.stats()["active"],
            1,
        )
        self.assertEqual(
            self.registry.stats()["settled"],
            1,
        )

    def test_delivery_receipt_has_no_owner_outcome_surface(self) -> None:
        binding = self.create()
        owner_outcome = {"status": "COMMITTED", "mutations": 1}
        before = dict(owner_outcome)

        receipt = self.dispatch(binding)

        names = {field.name for field in fields(DeliveryReceipt)}
        self.assertFalse(any("owner" in name.lower() for name in names))
        self.assertFalse(any("outcome" in name.lower() for name in names))
        self.assertFalse(any("mutation" in name.lower() for name in names))
        self.assertEqual(owner_outcome, before)
        self.assertFalse(hasattr(self.registry, "owner_outcome"))
        self.assertFalse(hasattr(receipt, "owner_outcome"))


class RejectionTests(ObligationTestBase):
    def test_missing_or_blank_triple_members_are_rejected(self) -> None:
        binding = self.create()
        before = self.registry.get(binding.response_obligation_id)
        assert before is not None
        base = {
            "delivery_id": binding.delivery_id,
            "response_obligation_id": binding.response_obligation_id,
            "response_channel_id": binding.response_channel_id,
        }
        for field in base:
            for value in (None, "", "   ", 123):
                with self.subTest(field=field, value=value):
                    arguments = dict(base)
                    arguments[field] = value
                    self.assert_code(
                        ResponseObligationErrorCode.IDENTITY_INVALID,
                        lambda: self.registry.dispatch(**arguments),
                    )

        self.assertEqual(self.registry.get(binding.response_obligation_id), before)
        self.assertEqual(self.channel_a.writes, 0)
        self.assertEqual(self.channel_a.waiter.completions, 0)
        self.assertEqual(self.registry.dispatch_count, 0)
        self.assertEqual(self.clock.calls, 1)

    def test_unknown_obligation_is_rejected(self) -> None:
        binding = self.create()
        before = self.registry.get(binding.response_obligation_id)
        assert before is not None

        self.assert_code(
            ResponseObligationErrorCode.NOT_FOUND,
            lambda: self.registry.dispatch(
                delivery_id=binding.delivery_id,
                response_obligation_id="unknown-obligation",
                response_channel_id=binding.response_channel_id,
            ),
        )
        self.assertEqual(self.registry.get(binding.response_obligation_id), before)
        self.assertEqual(self.channel_a.writes, 0)
        self.assertEqual(self.registry.dispatch_count, 0)

    def test_non_empty_wrong_obligation_is_rejected_across_identities(self) -> None:
        first = self.create()
        another_run = self.create(
            channel=self.channel_b,
            run_id="run-b",
            event_id="event-b",
            ingress_id="ingress-b",
            request_id="request-b",
        )
        another_request = self.create(
            channel=CountingChannel(),
            request_id="request-c",
            event_id="event-c",
            ingress_id="ingress-c",
        )

        invalid = (
            (
                first.delivery_id,
                another_run.response_obligation_id,
                first.response_channel_id,
            ),
            (
                first.delivery_id,
                another_run.response_obligation_id,
                another_run.response_channel_id,
            ),
            (
                first.delivery_id,
                another_request.response_obligation_id,
                first.response_channel_id,
            ),
            (
                first.delivery_id,
                another_request.response_obligation_id,
                another_request.response_channel_id,
            ),
        )
        for delivery, obligation, channel in invalid:
            with self.subTest(obligation=obligation, channel=channel):
                self.assert_code(
                    ResponseObligationErrorCode.MISMATCH,
                    lambda: self.registry.dispatch(
                        delivery_id=delivery,
                        response_obligation_id=obligation,
                        response_channel_id=channel,
                    ),
                )

        for binding in (first, another_run, another_request):
            current = self.registry.get(binding.response_obligation_id)
            assert current is not None
            self.assertIs(current.state, ResponseObligationState.ACTIVE)
        self.assertEqual(self.registry.dispatch_count, 0)
        self.assertEqual(self.channel_a.writes, 0)
        self.assertEqual(self.channel_b.writes, 0)
        self.assertEqual(another_request.state, ResponseObligationState.ACTIVE)

    def test_swapped_concurrent_stream_identities_are_all_rejected(self) -> None:
        first = self.create()
        second = self.create(
            channel=self.channel_b, event_id="event-b", ingress_id="ingress-b"
        )
        first_before = self.registry.get(first.response_obligation_id)
        second_before = self.registry.get(second.response_obligation_id)
        assert first_before is not None and second_before is not None

        invalid = (
            (first.delivery_id, second.response_obligation_id, first.response_channel_id),
            (second.delivery_id, first.response_obligation_id, second.response_channel_id),
            (first.delivery_id, first.response_obligation_id, second.response_channel_id),
            (second.delivery_id, second.response_obligation_id, first.response_channel_id),
            (first.delivery_id, second.response_obligation_id, second.response_channel_id),
            (second.delivery_id, first.response_obligation_id, first.response_channel_id),
        )
        for delivery, obligation, channel in invalid:
            with self.subTest(delivery=delivery, obligation=obligation, channel=channel):
                self.assert_code(
                    ResponseObligationErrorCode.MISMATCH,
                    lambda: self.registry.dispatch(
                        delivery_id=delivery,
                        response_obligation_id=obligation,
                        response_channel_id=channel,
                    ),
                )

        self.assertEqual(
            self.registry.get(first.response_obligation_id), first_before
        )
        self.assertEqual(
            self.registry.get(second.response_obligation_id), second_before
        )
        self.assertEqual(self.channel_a.writes, 0)
        self.assertEqual(self.channel_b.writes, 0)
        self.assertEqual(self.channel_a.waiter.completions, 0)
        self.assertEqual(self.channel_b.waiter.completions, 0)
        self.assertEqual(self.registry.dispatch_count, 0)

    def test_closed_channel_is_rejected_without_mutating_obligation(self) -> None:
        binding = self.create()
        before = self.registry.get(binding.response_obligation_id)
        assert before is not None

        self.assertTrue(self.registry.close_channel(binding.response_channel_id))
        self.assertFalse(self.registry.channel_live(binding.response_channel_id))
        self.assertFalse(self.registry.close_channel(binding.response_channel_id))

        self.assert_code(
            ResponseObligationErrorCode.CHANNEL_NOT_LIVE,
            lambda: self.dispatch(binding),
        )
        self.assertEqual(self.registry.get(binding.response_obligation_id), before)
        self.assertEqual(self.channel_a.writes, 0)
        self.assertEqual(self.channel_a.waiter.completions, 0)
        self.assertEqual(self.registry.dispatch_count, 0)


class TerminalStateTests(ObligationTestBase):
    def test_expired_obligation_rejects_without_mutating_state(self) -> None:
        binding = self.create(ttl_seconds=10.0)
        before = self.registry.get(binding.response_obligation_id)
        assert before is not None
        self.clock.advance(10.0)

        self.assert_code(
            ResponseObligationErrorCode.EXPIRED, lambda: self.dispatch(binding)
        )

        after = self.registry.get(binding.response_obligation_id)
        self.assertEqual(after, before)
        assert after is not None
        self.assertIs(after.state, ResponseObligationState.ACTIVE)
        self.assertIsNone(after.terminal_reason)
        self.assertIsNone(after.settled_at)
        self.assertEqual(after.delivery_attempts, 0)
        self.assertEqual(self.channel_a.writes, 0)
        self.assertEqual(self.channel_a.waiter.completions, 0)
        self.assertEqual(self.registry.dispatch_count, 0)
        self.assert_code(
            ResponseObligationErrorCode.EXPIRED, lambda: self.dispatch(binding)
        )
        self.assertEqual(self.registry.get(binding.response_obligation_id), before)

        # 终态 EXPIRED 只由显式 expire() sweep 迁移，而不是被拒绝的 dispatch。
        self.assertEqual(self.registry.expire(), 1)
        expired = self.registry.get(binding.response_obligation_id)
        assert expired is not None
        self.assertIs(expired.state, ResponseObligationState.EXPIRED)
        self.assertEqual(expired.terminal_reason, "ttl expired")
        self.assertEqual(self.registry.dispatch_count, 0)
        self.assertFalse(self.registry.channel_live(binding.response_channel_id))
        self.assertEqual(self.registry.stats()["liveChannels"], 0)

    def test_expire_sweeps_only_active_expired_obligations(self) -> None:
        expiring = self.create(ttl_seconds=5.0)
        settled = self.create(
            channel=self.channel_b, event_id="event-b", ttl_seconds=100.0
        )
        self.dispatch(settled)
        settled_before = self.registry.get(settled.response_obligation_id)
        assert settled_before is not None

        self.clock.advance(10.0)
        self.assertEqual(self.registry.expire(), 1)

        expired = self.registry.get(expiring.response_obligation_id)
        assert expired is not None
        self.assertIs(expired.state, ResponseObligationState.EXPIRED)
        self.assertEqual(
            self.registry.get(settled.response_obligation_id), settled_before
        )
        self.assertEqual(
            self.registry.stats()["expired"],
            1,
        )
        self.assertEqual(
            self.registry.stats()["settled"],
            1,
        )
        self.assert_code(
            ResponseObligationErrorCode.EXPIRED, lambda: self.dispatch(expiring)
        )
        self.assertEqual(self.registry.dispatch_count, 1)

    def test_revoked_obligation_rejects_and_is_idempotent(self) -> None:
        binding = self.create()
        revoked = self.registry.revoke(binding.response_obligation_id)
        self.assertIs(revoked.state, ResponseObligationState.REVOKED)
        self.assertEqual(revoked.terminal_reason, "revoked")
        self.assertEqual(
            self.registry.revoke(binding.response_obligation_id), revoked
        )

        self.assert_code(
            ResponseObligationErrorCode.REVOKED, lambda: self.dispatch(binding)
        )
        self.assertEqual(
            self.registry.get(binding.response_obligation_id), revoked
        )
        self.assertEqual(self.channel_a.writes, 0)
        self.assertEqual(self.registry.dispatch_count, 0)

    def test_revoke_unknown_obligation_is_rejected(self) -> None:
        self.assert_code(
            ResponseObligationErrorCode.NOT_FOUND,
            lambda: self.registry.revoke("unknown-obligation"),
        )


class StaleGenerationTests(ObligationTestBase):
    def test_old_generation_dispatch_returns_stale_and_leaves_new_run_unchanged(
        self,
    ) -> None:
        old = self.create()
        new = self.create(
            channel=self.channel_b, generation=2, event_id="event-new"
        )
        old_before = self.registry.get(old.response_obligation_id)
        new_before = self.registry.get(new.response_obligation_id)
        assert old_before is not None and new_before is not None

        self.assert_code(
            ResponseObligationErrorCode.STALE_SM_CONTEXT,
            lambda: self.dispatch(old),
        )

        self.assertEqual(self.registry.get(old.response_obligation_id), old_before)
        self.assertEqual(self.registry.get(new.response_obligation_id), new_before)
        self.assertIs(old_before.state, ResponseObligationState.ACTIVE)
        self.assertEqual(self.registry.current_generation("run-a"), 2)
        self.assertEqual(self.channel_a.writes, 0)
        self.assertEqual(self.channel_b.writes, 0)
        self.assertEqual(self.registry.dispatch_count, 0)
        self.assertEqual(self.clock.calls, 2)

    def test_advance_generation_rejects_old_create_and_control(self) -> None:
        binding = self.create()
        self.assertEqual(self.registry.advance_generation("run-a", 2), 2)

        self.assert_code(
            ResponseObligationErrorCode.STALE_SM_CONTEXT,
            lambda: self.dispatch(binding),
        )
        self.assert_code(
            ResponseObligationErrorCode.STALE_SM_CONTEXT,
            lambda: self.registry.advance_generation("run-a", 1),
        )
        self.assert_code(
            ResponseObligationErrorCode.STALE_SM_CONTEXT,
            lambda: self.create(
                channel=self.channel_b, generation=1, event_id="event-old"
            ),
        )
        self.assertEqual(self.registry.current_generation("run-a"), 2)
        current = self.registry.get(binding.response_obligation_id)
        assert current is not None
        self.assertIs(current.state, ResponseObligationState.ACTIVE)
        self.assertEqual(self.channel_a.writes, 0)
        self.assertEqual(self.registry.dispatch_count, 0)

    def test_valid_new_generation_dispatches_after_stale_old_context(self) -> None:
        old = self.create()
        new = self.create(
            channel=self.channel_b, generation=2, event_id="event-new"
        )
        old_before = self.registry.get(old.response_obligation_id)
        assert old_before is not None

        self.assert_code(
            ResponseObligationErrorCode.STALE_SM_CONTEXT,
            lambda: self.dispatch(old),
        )
        self.dispatch(new)

        self.assertEqual(self.registry.current_generation("run-a"), 2)
        self.assertEqual(self.channel_a.writes, 0)
        self.assertEqual(self.channel_b.writes, 1)
        self.assertEqual(self.channel_b.waiter.completions, 1)
        self.assertEqual(self.registry.dispatch_count, 1)
        self.assertEqual(self.registry.get(old.response_obligation_id), old_before)
        settled_new = self.registry.get(new.response_obligation_id)
        assert settled_new is not None
        self.assertIs(settled_new.state, ResponseObligationState.SETTLED)

    def test_old_obligation_mixed_with_new_stream_is_stale(self) -> None:
        old = self.create()
        new = self.create(
            channel=self.channel_b, generation=2, event_id="event-new"
        )
        new_before = self.registry.get(new.response_obligation_id)
        assert new_before is not None

        self.assert_code(
            ResponseObligationErrorCode.STALE_SM_CONTEXT,
            lambda: self.registry.dispatch(
                delivery_id=new.delivery_id,
                response_obligation_id=old.response_obligation_id,
                response_channel_id=new.response_channel_id,
            ),
        )
        self.assertEqual(self.registry.get(new.response_obligation_id), new_before)
        self.assertEqual(self.channel_a.writes, 0)
        self.assertEqual(self.channel_b.writes, 0)
        self.assertEqual(self.registry.dispatch_count, 0)


class ConcurrencyTests(ObligationTestBase):
    def _run_pair(
        self, calls: tuple[Any, Any]
    ) -> tuple[list[DeliveryReceipt], list[BaseException]]:
        barrier = threading.Barrier(2)
        receipts: list[DeliveryReceipt] = []
        errors: list[BaseException] = []
        lock = threading.Lock()

        def worker(call: Any) -> None:
            barrier.wait()
            try:
                receipt = call()
            except BaseException as exc:  # noqa: BLE001 - 测试收集并发异常
                with lock:
                    errors.append(exc)
            else:
                with lock:
                    receipts.append(receipt)

        threads = [threading.Thread(target=worker, args=(call,)) for call in calls]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=5)
            self.assertFalse(thread.is_alive())
        return receipts, errors

    def _dispatch_call(self, binding: Any) -> Any:
        return lambda: self.dispatch(binding)

    def test_concurrent_valid_dispatches_complete_each_waiter_once(self) -> None:
        first = self.create()
        second = self.create(
            channel=self.channel_b, event_id="event-b", ingress_id="ingress-b"
        )
        receipts, errors = self._run_pair(
            (self._dispatch_call(first), self._dispatch_call(second))
        )

        self.assertEqual(errors, [])
        self.assertEqual(len(receipts), 2)
        self.assertEqual(self.channel_a.writes, 1)
        self.assertEqual(self.channel_b.writes, 1)
        self.assertEqual(self.channel_a.waiter.completions, 1)
        self.assertEqual(self.channel_b.waiter.completions, 1)
        self.assertEqual(self.registry.dispatch_count, 2)
        for binding in (first, second):
            current = self.registry.get(binding.response_obligation_id)
            assert current is not None
            self.assertIs(current.state, ResponseObligationState.SETTLED)

    def test_concurrent_swapped_dispatches_write_nothing(self) -> None:
        first = self.create()
        second = self.create(
            channel=self.channel_b, event_id="event-b", ingress_id="ingress-b"
        )

        first_call = lambda: self.registry.dispatch(
            delivery_id=first.delivery_id,
            response_obligation_id=second.response_obligation_id,
            response_channel_id=first.response_channel_id,
        )
        second_call = lambda: self.registry.dispatch(
            delivery_id=second.delivery_id,
            response_obligation_id=first.response_obligation_id,
            response_channel_id=second.response_channel_id,
        )
        _, errors = self._run_pair((first_call, second_call))

        self.assertEqual(len(errors), 2)
        self.assertEqual(
            {error.code for error in errors},
            {ResponseObligationErrorCode.MISMATCH},
        )
        self.assertEqual(self.channel_a.writes, 0)
        self.assertEqual(self.channel_b.writes, 0)
        self.assertEqual(self.registry.dispatch_count, 0)
        for binding in (first, second):
            current = self.registry.get(binding.response_obligation_id)
            assert current is not None
            self.assertIs(current.state, ResponseObligationState.ACTIVE)

    def test_concurrent_duplicate_same_triple_completes_waiter_only_once(self) -> None:
        binding = self.create()
        receipts, errors = self._run_pair(
            (self._dispatch_call(binding), self._dispatch_call(binding))
        )

        self.assertEqual(len(receipts), 1)
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].code, ResponseObligationErrorCode.SETTLED)
        self.assertEqual(self.channel_a.writes, 1)
        self.assertEqual(self.channel_a.waiter.completions, 1)
        self.assertEqual(self.registry.dispatch_count, 1)
        current = self.registry.get(binding.response_obligation_id)
        assert current is not None
        self.assertIs(current.state, ResponseObligationState.SETTLED)


if __name__ == "__main__":
    unittest.main()


class DeliveryFailureTests(ObligationTestBase):
    def test_raising_waiter_marks_failed_not_delivered(self) -> None:
        channel = FailingChannel()
        binding = self.create(channel=channel)

        error = self.assert_code(
            ResponseObligationErrorCode.DELIVERY_FAILED,
            lambda: self.dispatch(binding),
        )
        self.assertNotIsInstance(error, RuntimeError)
        self.assertNotIn("secret", str(error))
        self.assertEqual(str(error), error.safe_message)

        failed = self.registry.get(binding.response_obligation_id)
        assert failed is not None
        self.assertIs(failed.state, ResponseObligationState.FAILED)
        self.assertFalse(failed.active)
        self.assertEqual(failed.terminal_reason, "delivery failed")
        self.assertEqual(failed.settled_at, CLOCK_START)
        self.assertEqual(failed.delivery_attempts, 1)
        self.assertEqual(channel.attempts, 1)
        self.assertEqual(self.registry.dispatch_count, 0)
        stats = self.registry.stats()
        self.assertEqual(stats["failed"], 1)
        self.assertEqual(stats["settled"], 0)
        self.assertEqual(stats["dispatches"], 0)
        self.assertEqual(stats["delivering"], 0)
        self.assertFalse(self.registry.channel_live(binding.response_channel_id))
        self.assertEqual(stats["liveChannels"], 0)

    def test_failed_delivery_retry_is_rejected_without_second_write(self) -> None:
        channel = FailingChannel()
        binding = self.create(channel=channel)
        self.assert_code(
            ResponseObligationErrorCode.DELIVERY_FAILED,
            lambda: self.dispatch(binding),
        )
        failed_before = self.registry.get(binding.response_obligation_id)
        assert failed_before is not None

        self.assert_code(
            ResponseObligationErrorCode.FAILED, lambda: self.dispatch(binding)
        )

        self.assertEqual(
            self.registry.get(binding.response_obligation_id), failed_before
        )
        self.assertEqual(channel.attempts, 1)
        self.assertEqual(self.registry.dispatch_count, 0)
        self.assertEqual(self.clock.calls, 2)
        self.assertIs(
            failed_before.state, ResponseObligationState.FAILED
        )

    def test_failure_on_one_obligation_does_not_affect_another(self) -> None:
        failing_channel = FailingChannel()
        failing = self.create(channel=failing_channel)
        healthy = self.create(
            channel=self.channel_b, event_id="event-b", ingress_id="ingress-b"
        )
        healthy_before = self.registry.get(healthy.response_obligation_id)
        assert healthy_before is not None

        self.assert_code(
            ResponseObligationErrorCode.DELIVERY_FAILED,
            lambda: self.dispatch(failing),
        )

        self.assertEqual(
            self.registry.get(healthy.response_obligation_id), healthy_before
        )
        self.assertEqual(self.channel_b.writes, 0)
        self.assertEqual(self.registry.dispatch_count, 0)
        receipt = self.dispatch(healthy)
        self.assertIsInstance(receipt, DeliveryReceipt)
        self.assertEqual(self.channel_b.writes, 1)
        self.assertEqual(self.registry.dispatch_count, 1)


class ReentrancyTests(ObligationTestBase):
    def test_reentrant_clock_cannot_double_deliver(self) -> None:
        clock = ReentrantClock()
        registry = ResponseObligationRegistry(
            clock=clock, default_ttl_seconds=DEFAULT_TTL
        )
        channel = CountingChannel()
        binding = registry.create(
            run_id="run-a",
            generation=1,
            event_id="event-a",
            ingress_id="ingress-a",
            event_type="test.event",
            request_id="request-a",
            channel=channel,
        )
        inner_receipts: list[DeliveryReceipt] = []

        def reenter() -> None:
            inner_receipts.append(
                registry.dispatch(
                    delivery_id=binding.delivery_id,
                    response_obligation_id=binding.response_obligation_id,
                    response_channel_id=binding.response_channel_id,
                )
            )

        clock.on_call = reenter
        self.assert_code(
            ResponseObligationErrorCode.SETTLED,
            lambda: registry.dispatch(
                delivery_id=binding.delivery_id,
                response_obligation_id=binding.response_obligation_id,
                response_channel_id=binding.response_channel_id,
            ),
        )

        self.assertEqual(len(inner_receipts), 1)
        self.assertEqual(channel.writes, 1)
        self.assertEqual(channel.waiter.completions, 1)
        self.assertEqual(registry.dispatch_count, 1)
        self.assertEqual(clock.calls, 3)
        settled = registry.get(binding.response_obligation_id)
        assert settled is not None
        self.assertIs(settled.state, ResponseObligationState.SETTLED)
        self.assertEqual(settled.delivery_attempts, 1)

    def test_reentrant_waiter_cannot_double_deliver(self) -> None:
        channel = ReentrantChannel()
        binding = self.create(channel=channel)

        def reenter() -> None:
            self.dispatch(binding)

        channel.reenter = reenter
        receipt = self.dispatch(binding)

        self.assertIsInstance(receipt, DeliveryReceipt)
        self.assertEqual(channel.writes, 1)
        self.assertEqual(channel.waiter.completions, 1)
        self.assertEqual(self.registry.dispatch_count, 1)
        self.assertIsNotNone(channel.reentry_error)
        assert channel.reentry_error is not None
        self.assertEqual(
            channel.reentry_error.code, ResponseObligationErrorCode.DELIVERING
        )
        settled = self.registry.get(binding.response_obligation_id)
        assert settled is not None
        self.assertIs(settled.state, ResponseObligationState.SETTLED)
        self.assertEqual(settled.delivery_attempts, 1)


class CloseDispatchRaceTests(ObligationTestBase):
    def test_close_waits_for_inflight_delivery_and_reports_not_live(self) -> None:
        channel = BlockingChannel()
        binding = self.create(channel=channel)
        dispatch_receipts: list[DeliveryReceipt] = []
        dispatch_errors: list[BaseException] = []
        close_observations: list[tuple[bool, int]] = []
        close_returned = threading.Event()

        def dispatch_worker() -> None:
            try:
                dispatch_receipts.append(self.dispatch(binding))
            except BaseException as exc:  # noqa: BLE001 - 测试收集并发异常
                dispatch_errors.append(exc)

        def close_worker() -> None:
            live = self.registry.close_channel(binding.response_channel_id)
            close_observations.append((live, channel.writes))
            close_returned.set()

        dispatch_thread = threading.Thread(target=dispatch_worker)
        close_thread = threading.Thread(target=close_worker)
        dispatch_thread.start()
        self.assertTrue(channel.entered.wait(5))
        close_thread.start()
        self.assertFalse(close_returned.wait(0.1))
        channel.release.set()
        dispatch_thread.join(timeout=5)
        close_thread.join(timeout=5)
        self.assertFalse(dispatch_thread.is_alive())
        self.assertFalse(close_thread.is_alive())

        self.assertEqual(dispatch_errors, [])
        self.assertEqual(len(dispatch_receipts), 1)
        # close 在投递完成后才返回，且此时义务已 SETTLED，不再报告 live。
        self.assertEqual(close_observations, [(False, 1)])
        self.assertEqual(channel.writes, 1)
        self.assertEqual(channel.waiter.completions, 1)
        self.assertEqual(self.registry.dispatch_count, 1)
        settled = self.registry.get(binding.response_obligation_id)
        assert settled is not None
        self.assertIs(settled.state, ResponseObligationState.SETTLED)
        self.assertFalse(self.registry.channel_live(binding.response_channel_id))
        self.assertEqual(self.registry.stats()["liveChannels"], 0)


class HostileIdentityTests(ObligationTestBase):
    def test_str_subclasses_are_rejected_without_type_errors(self) -> None:
        binding = self.create()
        before = self.registry.get(binding.response_obligation_id)
        assert before is not None
        hostile = (UnhashableStr("run-z"), HashRaisesStr("run-z"), EqLiesStr("run-z"))

        for value in hostile:
            for field in ("run_id", "event_id", "ingress_id", "event_type"):
                with self.subTest(field=field, hostile=type(value).__name__):
                    self.assert_code(
                        ResponseObligationErrorCode.IDENTITY_INVALID,
                        lambda v=value, f=field: self.create(
                            channel=CountingChannel(), **{f: v}
                        ),
                    )
            with self.subTest(hostile=type(value).__name__, field="delivery_id"):
                self.assert_code(
                    ResponseObligationErrorCode.IDENTITY_INVALID,
                    lambda v=value: self.create(
                        channel=CountingChannel(), delivery_id=v
                    ),
                )
            with self.subTest(hostile=type(value).__name__, field="generation"):
                self.assert_code(
                    ResponseObligationErrorCode.IDENTITY_INVALID,
                    lambda v=value: self.create(
                        channel=CountingChannel(), generation=v
                    ),
                )

        base = {
            "delivery_id": binding.delivery_id,
            "response_obligation_id": binding.response_obligation_id,
            "response_channel_id": binding.response_channel_id,
        }
        for field in base:
            for value in hostile:
                with self.subTest(field=field, hostile=type(value).__name__):
                    arguments = dict(base)
                    arguments[field] = value
                    self.assert_code(
                        ResponseObligationErrorCode.IDENTITY_INVALID,
                        lambda a=arguments: self.registry.dispatch(**a),
                    )

        self.assertEqual(
            self.registry.get(binding.response_obligation_id), before
        )
        self.assertIs(before.state, ResponseObligationState.ACTIVE)
        self.assertEqual(self.channel_a.writes, 0)
        self.assertEqual(self.channel_a.waiter.completions, 0)
        self.assertEqual(self.registry.dispatch_count, 0)
        self.assertEqual(self.clock.calls, 1)

    def test_hostile_ids_are_rejected_by_read_views(self) -> None:
        binding = self.create()
        self.assert_code(
            ResponseObligationErrorCode.IDENTITY_INVALID,
            lambda: self.registry.get(
                UnhashableStr(binding.response_obligation_id)
            ),
        )
        self.assert_code(
            ResponseObligationErrorCode.IDENTITY_INVALID,
            lambda: self.registry.channel_live(
                HashRaisesStr(binding.response_channel_id)
            ),
        )
        self.assert_code(
            ResponseObligationErrorCode.IDENTITY_INVALID,
            lambda: self.registry.revoke(EqLiesStr(binding.response_obligation_id)),
        )


class ChannelAdapterTests(ObligationTestBase):
    def test_raising_deliver_property_fails_closed_at_create(self) -> None:
        self.assert_code(
            ResponseObligationErrorCode.CHANNEL_INVALID,
            lambda: self.create(channel=RaisingDeliverPropertyChannel()),
        )
        self.assertEqual(self.registry.stats()["obligations"], 0)
        self.assertEqual(self.registry.stats()["channels"], 0)
        self.assertEqual(self.registry.dispatch_count, 0)
        self.assertEqual(self.clock.calls, 0)

    def test_non_callable_deliver_is_rejected_at_create(self) -> None:
        self.assert_code(
            ResponseObligationErrorCode.IDENTITY_INVALID,
            lambda: self.create(channel=NonCallableDeliverChannel()),
        )
        self.assertEqual(self.registry.stats()["obligations"], 0)
        self.assertEqual(self.clock.calls, 0)

    def test_dispatch_time_adapter_property_failure_is_stable(self) -> None:
        channel = FlakyDeliverPropertyChannel()
        binding = self.create(channel=channel)
        channel.raise_on_access = True

        self.assert_code(
            ResponseObligationErrorCode.DELIVERY_FAILED,
            lambda: self.dispatch(binding),
        )

        failed = self.registry.get(binding.response_obligation_id)
        assert failed is not None
        self.assertIs(failed.state, ResponseObligationState.FAILED)
        self.assertEqual(failed.terminal_reason, "delivery failed")
        self.assertEqual(failed.delivery_attempts, 1)
        self.assertEqual(channel.writes, 0)
        self.assertEqual(self.registry.dispatch_count, 0)
        self.assertFalse(self.registry.channel_live(binding.response_channel_id))
        self.assertEqual(self.registry.stats()["liveChannels"], 0)


class TerminalLivenessTests(ObligationTestBase):
    def test_terminal_or_closed_obligations_are_not_live_channels(self) -> None:
        settled = self.create()
        self.assertTrue(self.registry.channel_live(settled.response_channel_id))
        self.dispatch(settled)
        self.assertFalse(self.registry.channel_live(settled.response_channel_id))
        self.assertEqual(self.registry.stats()["liveChannels"], 0)

        revoked = self.create(channel=self.channel_b, event_id="event-b")
        self.assertEqual(self.registry.stats()["liveChannels"], 1)
        self.registry.revoke(revoked.response_obligation_id)
        self.assertFalse(self.registry.channel_live(revoked.response_channel_id))
        self.assertEqual(self.registry.stats()["liveChannels"], 0)

        expired_channel = CountingChannel()
        expired = self.create(
            channel=expired_channel, event_id="event-c", ttl_seconds=5.0
        )
        self.clock.advance(10.0)
        self.assertEqual(self.registry.expire(), 1)
        self.assertFalse(self.registry.channel_live(expired.response_channel_id))
        self.assertEqual(self.registry.stats()["liveChannels"], 0)

        closed = self.create(channel=CountingChannel(), event_id="event-d")
        self.assertTrue(self.registry.channel_live(closed.response_channel_id))
        self.assertTrue(self.registry.close_channel(closed.response_channel_id))
        self.assertFalse(self.registry.channel_live(closed.response_channel_id))
        self.assertEqual(self.registry.stats()["liveChannels"], 0)
        self.assertIs(
            self.registry.get(closed.response_obligation_id).state,  # type: ignore[union-attr]
            ResponseObligationState.ACTIVE,
        )


class DuplicateActiveIdentityTests(ObligationTestBase):
    def test_duplicate_active_identity_is_rejected_and_replaceable(self) -> None:
        first = self.create()
        first_before = self.registry.get(first.response_obligation_id)
        assert first_before is not None

        self.assert_code(
            ResponseObligationErrorCode.OBLIGATION_ALREADY_ACTIVE,
            lambda: self.create(channel=self.channel_b),
        )

        self.assertEqual(
            self.registry.get(first.response_obligation_id), first_before
        )
        self.assertEqual(self.registry.stats()["obligations"], 1)
        self.assertEqual(self.clock.calls, 1)
        self.assertEqual(self.channel_b.writes, 0)
        self.assertTrue(self.registry.channel_live(first.response_channel_id))

        # request 是身份的一部分：不同 request 允许并存。
        other = self.create(channel=self.channel_b, request_id="request-b")
        self.assertIs(other.state, ResponseObligationState.ACTIVE)
        self.assertEqual(self.registry.stats()["obligations"], 2)

        # 原义务进入终态后，同一身份允许重新创建（替换）。
        self.dispatch(first)
        replacement_channel = CountingChannel()
        replacement = self.create(channel=replacement_channel)
        self.assertIs(replacement.state, ResponseObligationState.ACTIVE)
        self.assertEqual(self.registry.stats()["obligations"], 3)
        self.assert_code(
            ResponseObligationErrorCode.OBLIGATION_ALREADY_ACTIVE,
            lambda: self.create(channel=CountingChannel()),
        )
        self.assertEqual(replacement_channel.writes, 0)


class RoleCollapseTests(ObligationTestBase):
    def test_collapsed_identity_roles_are_rejected(self) -> None:
        triples = (
            ("same", "same", "same"),
            ("same", "same", "channel-z"),
            ("same", "obligation-z", "same"),
            ("delivery-z", "same", "same"),
        )
        for delivery, obligation, channel in triples:
            with self.subTest(delivery=delivery, obligation=obligation, channel=channel):
                self.assert_code(
                    ResponseObligationErrorCode.IDENTITY_INVALID,
                    lambda d=delivery, o=obligation, c=channel: self.create(
                        channel=CountingChannel(),
                        delivery_id=d,
                        response_obligation_id=o,
                        response_channel_id=c,
                    ),
                )

        self.assertEqual(self.registry.stats()["obligations"], 0)
        self.assertEqual(self.registry.stats()["channels"], 0)
        self.assertEqual(self.registry.dispatch_count, 0)
        self.assertEqual(self.clock.calls, 0)
