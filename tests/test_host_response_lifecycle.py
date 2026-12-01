"""SR-011 Host response/delivery lifecycle：Request → Skill Result → Response → Delivery。

覆盖 Issue #149 的 Host 前置增量：

- Request、Skill Result、Host Response 与 Delivery 四类边界的独立身份；
- Skill Result 只按 request_id 直接寻址 Request，不携带 Delivery/Channel 身份；
- Host 组装 Response 后经唯一 ``ResponseObligationRegistry`` 三元校验投递；
- 成功、失败、拒绝、异步等待、重复投递、已完成 Response 重放；
- 异常终止、Host 生成的最终失败响应与 shutdown 兜底；
- 完整请求状态机与非法迁移的稳定错误；
- Delivery 成功与业务 Goal outcome 分离；
- 模型不得自行声明 Host-owned 身份或 Host 已完成响应；
- Host-local E2E（真实 Host Event 校验/Run 创建 + 本地计数型 channel/clock 替身）。

测试不调用 OpenAMSM、Provider、Compiler 或真实网络，也不伪造 Owner outcome；
它不证明 AC-011-05 系统组合，只证明 Next Host 模块前置。
"""

from __future__ import annotations

import math
import threading
import unittest
from collections.abc import Mapping
from dataclasses import fields
from typing import Any
from unittest import mock

from ca_agent_next.contracts import (
    Context,
    Event,
    HostError,
    ModelProposal,
    ModelRequest,
    Run,
)
from ca_agent_next.host import (
    DeliveryDisposition,
    DeliveryResult,
    GoalOutcome,
    HostResponse,
    HostResponseError,
    HostResponseErrorCode,
    HostResponseLifecycle,
    RequestRecord,
    RequestState,
    ResponseObligationErrorCode,
    ResponseObligationRegistry,
    ResponseObligationState,
    SkillResult,
)
from ca_agent_next.model_loop import AgentLoop
from ca_agent_next import Host

CLOCK_START = 500.0
DEFAULT_TTL = 30.0


class ManualClock:
    """可手动推进的本地时钟替身；记录调用次数。"""

    def __init__(self, value: float = CLOCK_START) -> None:
        self.value = float(value)
        self.calls = 0
        self._lock = threading.Lock()

    def __call__(self) -> float:
        with self._lock:
            self.calls += 1
            return self.value

    def advance(self, seconds: float) -> float:
        with self._lock:
            self.value += seconds
            return self.value


class RecordingChannel:
    """计数型 delivery channel：记录每次写入的 receipt 与 Response。"""

    def __init__(self) -> None:
        self.writes = 0
        self.receipts: list[Any] = []
        self.responses: list[HostResponse | None] = []
        self._lock = threading.Lock()

    def deliver(self, receipt: Any) -> None:
        with self._lock:
            self.writes += 1
            self.receipts.append(receipt)
            self.responses.append(getattr(receipt, "response", None))


class FailingChannel(RecordingChannel):
    """写入即抛异常且不记录 receipt 的 channel 替身。"""

    def __init__(self) -> None:
        super().__init__()
        self.attempts = 0

    def deliver(self, receipt: Any) -> None:
        self.attempts += 1
        raise RuntimeError("adapter exploded: secret-token")


class BlockingChannel(RecordingChannel):
    """阻塞写入以验证并发重复投递只能成功一次。"""

    def __init__(self) -> None:
        super().__init__()
        self.entered = threading.Event()
        self.release = threading.Event()

    def deliver(self, receipt: Any) -> None:
        self.entered.set()
        if not self.release.wait(5):
            raise RuntimeError("blocking channel was never released")
        super().deliver(receipt)


class BlockingCallbackChannel(RecordingChannel):
    """在 channel 写入期间阻塞，并在放行后执行 waiter 回调的替身。"""

    def __init__(self) -> None:
        super().__init__()
        self.entered = threading.Event()
        self.release = threading.Event()
        self.on_deliver: Any = None
        self.callback_error: BaseException | None = None

    def deliver(self, receipt: Any) -> None:
        self.entered.set()
        if not self.release.wait(5):
            raise RuntimeError("blocking channel was never released")
        super().deliver(receipt)
        callback = self.on_deliver
        if callback is None:
            return
        self.on_deliver = None
        try:
            callback()
        except BaseException as exc:  # noqa: BLE001 - 测试收集回调异常
            self.callback_error = exc


class ArmedClock(ManualClock):
    """下一次调用抛错的时钟替身，用于验证 clock 故障不留半迁移状态。"""

    def __init__(self) -> None:
        super().__init__()
        self.fail_next = False

    def __call__(self) -> float:
        if self.fail_next:
            self.fail_next = False
            raise RuntimeError("clock exploded")
        return super().__call__()


class NthFaultClock(ManualClock):
    """在第 N 次调用抛错的时钟替身，用于验证 dispatch 之后的 clock 读取。"""

    def __init__(self) -> None:
        super().__init__()
        self.fail_at: int | None = None
        self.failures = 0

    def __call__(self) -> float:
        if self.fail_at is not None and self.calls + 1 >= self.fail_at:
            self.calls += 1
            self.failures += 1
            raise RuntimeError("clock exploded at call")
        return super().__call__()


class MutatingChannel(RecordingChannel):
    """在写入时试图篡改 receipt.response.body 的恶意适配器替身。"""

    def __init__(self) -> None:
        super().__init__()
        self.injected: Any = {"hijacked": True}

    def deliver(self, receipt: Any) -> None:
        response = getattr(receipt, "response", None)
        if response is not None and isinstance(response.body, dict):
            response.body["hijacked"] = self.injected
        super().deliver(receipt)


class SignalClock(ManualClock):
    """在指定调用上发出信号的时钟替身，用于构造锁序竞争。"""

    def __init__(self) -> None:
        super().__init__()
        self.armed = False
        self.called = threading.Event()

    def __call__(self) -> float:
        if self.armed:
            self.armed = False
            self.called.set()
        return super().__call__()


class ReenteringChannel(RecordingChannel):
    """写入期间从 waiter 边界重入生命周期的 channel 替身。"""

    def __init__(self) -> None:
        super().__init__()
        self.on_deliver: Any = None
        self.inner_results: list[Any] = []
        self.inner_errors: list[BaseException] = []

    def deliver(self, receipt: Any) -> None:
        super().deliver(receipt)
        callback = self.on_deliver
        if callback is None:
            return
        self.on_deliver = None
        try:
            self.inner_results.append(callback())
        except BaseException as exc:  # noqa: BLE001 - 测试收集重入异常
            self.inner_errors.append(exc)


class UnhashableStr(str):
    __hash__ = None  # type: ignore[assignment]


class HashRaisesStr(str):
    def __hash__(self) -> int:
        raise RuntimeError("hostile hash executed")


class StripRaisesStr(str):
    def strip(self, chars: str | None = None) -> str:  # type: ignore[override]
        raise RuntimeError("hostile strip executed")


class FakeModelClient:
    def __init__(
        self, proposal: object | None = None, error: BaseException | None = None
    ) -> None:
        self.proposal = (
            ModelProposal(kind="skill.echo", payload={"message": "ok"})
            if proposal is None
            else proposal
        )
        self.error = error
        self.calls = 0
        self.requests: list[ModelRequest] = []

    def propose(self, request: ModelRequest) -> object:
        self.calls += 1
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return self.proposal


def make_event(**overrides: Any) -> Event:
    data: dict[str, Any] = {
        "event_id": "event-1",
        "ingress_id": "ingress-1",
        "event_type": "test.event",
        "payload": {"message": "hello"},
        "source": {"protocol": "test", "peerId": "local"},
        "external_request_id": "req-1",
    }
    data.update(overrides)
    return Event(**data)


def skill_result(**overrides: Any) -> SkillResult:
    data: dict[str, Any] = {
        "request_id": "req-1",
        "status_code": 200,
        "headers": {"content-type": "application/json"},
        "body": {"ok": True},
    }
    data.update(overrides)
    return SkillResult(**data)


class LifecycleTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = ManualClock()
        self.registry = ResponseObligationRegistry(
            clock=self.clock, default_ttl_seconds=DEFAULT_TTL
        )
        self.lifecycle = HostResponseLifecycle(
            registry=self.registry, clock=self.clock
        )
        self.channel = RecordingChannel()
        self.channel_b = RecordingChannel()

    def reset(self) -> None:
        self.registry = ResponseObligationRegistry(
            clock=self.clock, default_ttl_seconds=DEFAULT_TTL
        )
        self.lifecycle = HostResponseLifecycle(
            registry=self.registry, clock=self.clock
        )
        self.channel = RecordingChannel()
        self.channel_b = RecordingChannel()

    def accept(self, **overrides: Any) -> RequestRecord:
        event = overrides.pop("event", make_event())
        data: dict[str, Any] = {
            "run_id": "run-1",
            "channel": self.channel,
            "generation": 1,
            "request_id": "req-1",
        }
        data.update(overrides)
        return self.lifecycle.accept(event, **data)

    def ready(
        self,
        *,
        result_overrides: dict[str, Any] | None = None,
        **accept_overrides: Any,
    ) -> RequestRecord:
        record = self.accept(**accept_overrides)
        result_data = dict(result_overrides or {})
        result_data["request_id"] = record.request_id
        self.lifecycle.record_skill_result(skill_result(**result_data))
        return self.lifecycle.get(record.request_id)  # type: ignore[return-value]

    def assert_error(self, expected: str, callback: Any) -> HostResponseError:
        with self.assertRaises(HostResponseError) as ctx:
            callback()
        self.assertEqual(ctx.exception.code, expected)
        self.assertEqual(str(ctx.exception), ctx.exception.safe_message)
        return ctx.exception

    def assert_obligation_state(
        self, request_id: str, expected: ResponseObligationState
    ) -> None:
        record = self.lifecycle.get(request_id)
        assert record is not None
        obligation = self.registry.get(record.response_obligation_id)
        assert obligation is not None
        self.assertIs(obligation.state, expected)


class BoundaryTests(LifecycleTestBase):
    def test_skill_result_is_addressed_to_request_not_delivery(self) -> None:
        names = {item.name for item in fields(SkillResult)}
        self.assertEqual(
            names, {"request_id", "status_code", "headers", "body"}
        )
        for forbidden in (
            "delivery_id",
            "deliveryId",
            "response_channel_id",
            "responseChannelId",
            "response_obligation_id",
            "responseObligationId",
            "goal_outcome",
        ):
            self.assertNotIn(forbidden, names)

    def test_host_response_is_not_delivery_and_has_no_goal(self) -> None:
        names = {item.name for item in fields(HostResponse)}
        self.assertEqual(
            names,
            {
                "request_id",
                "response_obligation_id",
                "status_code",
                "headers",
                "body",
                "created_at",
            },
        )
        for forbidden in (
            "delivery_id",
            "response_channel_id",
            "goal_outcome",
            "owner_outcome",
        ):
            self.assertNotIn(forbidden, names)

    def test_delivery_result_has_no_owner_or_goal_surface(self) -> None:
        names = {item.name for item in fields(DeliveryResult)}
        for forbidden in (
            "goal",
            "goal_outcome",
            "owner",
            "owner_outcome",
            "mutation",
        ):
            self.assertNotIn(forbidden, names)
        self.assertIn("disposition", names)

    def test_skill_result_binds_exact_request_and_does_not_touch_another(self) -> None:
        first = self.accept()
        second = self.accept(
            request_id="req-2", channel=self.channel_b, event=make_event(
                event_id="event-2", external_request_id="req-2"
            )
        )
        self.lifecycle.record_skill_result(
            skill_result(request_id=first.request_id, body={"for": "first"})
        )
        self.assertIs(self.lifecycle.get(first.request_id).state, RequestState.RESPONSE_READY)  # type: ignore[union-attr]
        self.assertIs(self.lifecycle.get(second.request_id).state, RequestState.WAITING)  # type: ignore[union-attr]
        self.assertIsNone(self.lifecycle.get(second.request_id).response)  # type: ignore[union-attr]

    def test_lifecycle_delegates_all_triples_to_single_registry(self) -> None:
        self.assertIs(self.lifecycle.registry, self.registry)
        self.assertFalse(hasattr(self.lifecycle, "_obligations"))
        self.assertFalse(hasattr(self.lifecycle, "_deliveries"))
        self.assertFalse(hasattr(self.lifecycle, "_channels"))
        self.accept()
        self.assertEqual(self.lifecycle.stats()["obligations"], 1)
        self.assertEqual(
            self.lifecycle.stats()["obligations"],
            self.registry.stats()["obligations"],
        )

    def test_model_proposal_is_not_a_skill_result(self) -> None:
        proposal = ModelProposal(kind="skill.echo", payload={"ok": True})
        self.assertFalse(isinstance(proposal, SkillResult))
        self.accept()
        self.assert_error(
            HostResponseErrorCode.SKILL_RESULT_INVALID,
            lambda: self.lifecycle.record_skill_result(proposal),
        )
        self.assertIs(
            self.lifecycle.get("req-1").state,  # type: ignore[union-attr]
            RequestState.WAITING,
        )
        self.assertEqual(self.channel.writes, 0)


class HostLocalEndToEndTests(LifecycleTestBase):
    def test_event_to_run_skill_result_response_and_delivery(self) -> None:
        fake = FakeModelClient(
            proposal=ModelProposal(
                kind="skill.echo", payload={"message": "from-model"}
            )
        )
        host = Host(fake, run_id_factory=lambda: "run-e2e")
        event = make_event(external_request_id="req-e2e")

        host_result = host.handle_event(event)
        accepted = self.lifecycle.accept(
            event,
            run_id=host_result.run.run_id,
            channel=self.channel,
            request_id=event.external_request_id,
        )
        self.assertIs(accepted.state, RequestState.WAITING)

        # Skill Result 只回到 Request；Host 由该结果组装 Response。
        response = self.lifecycle.record_skill_result(
            skill_result(
                request_id=accepted.request_id,
                status_code=201,
                headers={"content-type": "application/json"},
                body=host_result.proposal.payload,
            )
        )
        self.assertIsInstance(response, HostResponse)
        self.assertEqual(response.request_id, accepted.request_id)
        self.assertEqual(
            response.response_obligation_id,
            accepted.response_obligation_id,
        )
        self.assertEqual(self.channel.writes, 0)

        delivery = self.lifecycle.deliver(accepted.request_id)
        self.assertIs(delivery.disposition, DeliveryDisposition.DELIVERED)
        self.assertEqual(delivery.status_code, 201)
        self.assertEqual(self.channel.writes, 1)
        # 投递边界拿到的是内容副本（adapter 不能改写 Host 权威内容）。
        self.assertEqual(self.channel.responses[0], response)
        self.assertIsNot(self.channel.responses[0], response)
        self.assertEqual(self.channel.receipts[0].response, response)
        self.assertEqual(self.channel.receipts[0].delivery_id, accepted.delivery_id)
        self.assertEqual(
            self.channel.receipts[0].response_channel_id,
            accepted.response_channel_id,
        )
        self.assertEqual(self.channel.receipts[0].response_obligation_id,
                         accepted.response_obligation_id)
        self.assertEqual(fake.calls, 1)

        # Delivery 成功不自动声明业务 Goal；只有 Host 业务边界可显式记录。
        self.assertIs(
            self.lifecycle.get(accepted.request_id).goal_outcome,  # type: ignore[union-attr]
            GoalOutcome.UNKNOWN,
        )
        self.lifecycle.record_goal_outcome(
            accepted.request_id, GoalOutcome.SATISFIED
        )
        record = self.lifecycle.get(accepted.request_id)
        assert record is not None
        self.assertIs(record.state, RequestState.DELIVERED)
        self.assertIs(record.goal_outcome, GoalOutcome.SATISFIED)
        self.assertEqual(self.lifecycle.stats()["dispatches"], 1)
        self.assertEqual(self.lifecycle.stats()["activeObligations"], 0)
        self.assert_obligation_state(
            accepted.request_id, ResponseObligationState.SETTLED
        )

    def test_replay_does_not_re_execute_model_or_skill(self) -> None:
        fake = FakeModelClient()
        host = Host(fake, run_id_factory=lambda: "run-e2e")
        event = make_event(external_request_id="req-replay")
        host_result = host.handle_event(event)
        accepted = self.lifecycle.accept(
            event,
            run_id=host_result.run.run_id,
            channel=self.channel,
            request_id=event.external_request_id,
        )
        self.lifecycle.record_skill_result(
            skill_result(request_id=accepted.request_id)
        )
        first = self.lifecycle.deliver(accepted.request_id)
        self.assertIs(first.disposition, DeliveryDisposition.DELIVERED)

        replay = self.lifecycle.replay(accepted.request_id, channel=self.channel_b)
        self.assertIs(replay.disposition, DeliveryDisposition.DELIVERED)
        self.assertEqual(fake.calls, 1)
        self.assertEqual(self.channel.writes, 1)
        self.assertEqual(self.channel_b.writes, 1)
        self.assertEqual(self.lifecycle.stats()["replays"], 1)
        self.assertEqual(self.lifecycle.stats()["dispatches"], 2)
        original = self.lifecycle.get(accepted.request_id)
        assert original is not None
        self.assertIs(original.state, RequestState.DELIVERED)
        self.assertEqual(original.replays, 1)
        self.assert_obligation_state(
            accepted.request_id, ResponseObligationState.SETTLED
        )
        self.assertNotEqual(
            replay.response_obligation_id,
            accepted.response_obligation_id,
        )
        self.assertEqual(
            self.channel_b.responses[0].body,
            {"ok": True},
        )


class SuccessAndGoalSeparationTests(LifecycleTestBase):
    def test_delivery_success_keeps_goal_outcome_unknown(self) -> None:
        accepted = self.ready()
        result = self.lifecycle.deliver(accepted.request_id)
        self.assertIs(result.disposition, DeliveryDisposition.DELIVERED)
        self.assertIs(
            self.lifecycle.get(accepted.request_id).goal_outcome,  # type: ignore[union-attr]
            GoalOutcome.UNKNOWN,
        )
        self.assertEqual(self.lifecycle.stats()["goalSatisfied"], 0)
        self.assertEqual(self.lifecycle.stats()["goalNotSatisfied"], 0)
        self.assertEqual(self.lifecycle.stats()["goalUnknown"], 1)
        self.assertEqual(self.channel.writes, 1)

    def test_delivered_response_can_carry_not_satisfied_goal(self) -> None:
        accepted = self.ready(result_overrides={"body": {"result": "rejected"}})
        self.lifecycle.record_goal_outcome(
            accepted.request_id, GoalOutcome.NOT_SATISFIED
        )
        result = self.lifecycle.deliver(accepted.request_id)
        self.assertIs(result.disposition, DeliveryDisposition.DELIVERED)
        record = self.lifecycle.get(accepted.request_id)
        assert record is not None
        self.assertIs(record.state, RequestState.DELIVERED)
        self.assertIs(record.goal_outcome, GoalOutcome.NOT_SATISFIED)
        self.assertEqual(self.lifecycle.stats()["goalNotSatisfied"], 1)

    def test_outcome_is_not_derived_from_http_status(self) -> None:
        accepted = self.ready(result_overrides={"status_code": 500})
        result = self.lifecycle.deliver(accepted.request_id)
        self.assertIs(result.disposition, DeliveryDisposition.DELIVERED)
        self.assertIs(
            self.lifecycle.get(accepted.request_id).goal_outcome,  # type: ignore[union-attr]
            GoalOutcome.UNKNOWN,
        )


class AsyncAndFailureTests(LifecycleTestBase):
    def test_delivery_before_skill_result_is_rejected_without_write(self) -> None:
        accepted = self.accept()
        self.assertIs(accepted.state, RequestState.WAITING)
        self.assert_error(
            HostResponseErrorCode.RESPONSE_NOT_READY,
            lambda: self.lifecycle.deliver(accepted.request_id),
        )
        self.assertEqual(self.channel.writes, 0)
        self.assert_obligation_state(
            accepted.request_id, ResponseObligationState.ACTIVE
        )
        self.assertIs(
            self.lifecycle.get(accepted.request_id).state,  # type: ignore[union-attr]
            RequestState.WAITING,
        )

    def test_skill_result_can_arrive_after_async_wait(self) -> None:
        accepted = self.accept()
        self.clock.advance(5.0)
        self.lifecycle.record_skill_result(
            skill_result(request_id=accepted.request_id, body={"late": True})
        )
        result = self.lifecycle.deliver(accepted.request_id)
        self.assertIs(result.disposition, DeliveryDisposition.DELIVERED)
        self.assertEqual(self.channel.responses[0].body, {"late": True})

    def test_wait_for_response_reports_timeout_without_mutation(self) -> None:
        accepted = self.accept()
        self.assert_error(
            HostResponseErrorCode.WAIT_TIMEOUT,
            lambda: self.lifecycle.wait_for_response(
                accepted.request_id, timeout=0.01
            ),
        )
        self.assertIs(
            self.lifecycle.get(accepted.request_id).state,  # type: ignore[union-attr]
            RequestState.WAITING,
        )
        self.lifecycle.record_skill_result(skill_result())
        ready = self.lifecycle.wait_for_response(accepted.request_id, timeout=0)
        self.assertIs(ready.state, RequestState.RESPONSE_READY)
        self.assertEqual(self.channel.writes, 0)

    def test_waiter_wakes_when_skill_result_arrives(self) -> None:
        accepted = self.accept()
        started = threading.Event()
        completed = threading.Event()
        outcomes: list[RequestRecord] = []
        errors: list[BaseException] = []

        def waiter() -> None:
            started.set()
            try:
                outcomes.append(
                    self.lifecycle.wait_for_response(
                        accepted.request_id, timeout=5
                    )
                )
            except BaseException as exc:  # noqa: BLE001 - 测试收集等待异常
                errors.append(exc)
            finally:
                completed.set()

        thread = threading.Thread(target=waiter, daemon=True)
        thread.start()
        self.assertTrue(started.wait(1))
        self.assertFalse(completed.wait(0.05))
        self.lifecycle.record_skill_result(
            skill_result(request_id=accepted.request_id)
        )
        self.assertTrue(completed.wait(5))
        thread.join(timeout=5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(len(outcomes), 1)
        self.assertIs(outcomes[0].state, RequestState.RESPONSE_READY)

    def test_waiter_wakes_on_abort(self) -> None:
        accepted = self.accept()
        completed = threading.Event()
        outcomes: list[RequestRecord] = []

        def waiter() -> None:
            outcomes.append(
                self.lifecycle.wait_for_response(accepted.request_id, timeout=5)
            )
            completed.set()

        thread = threading.Thread(target=waiter, daemon=True)
        thread.start()
        self.lifecycle.abort(accepted.request_id, reason="process exited")
        self.assertTrue(completed.wait(5))
        thread.join(timeout=5)
        self.assertFalse(thread.is_alive())
        self.assertIs(outcomes[0].state, RequestState.ABORTED)

    def test_execution_failure_still_writes_host_failure_response(self) -> None:
        accepted = self.accept()
        result = self.lifecycle.fail(
            accepted.request_id, error_code="OWNER_UNKNOWN", status_code=503
        )
        self.assertIs(result.disposition, DeliveryDisposition.DELIVERED)
        self.assertEqual(result.status_code, 503)
        record = self.lifecycle.get(accepted.request_id)
        assert record is not None
        self.assertIs(record.state, RequestState.FAILED)
        self.assertEqual(record.terminal_reason, "execution failed")
        self.assertEqual(
            record.response.body, {"error": {"code": "OWNER_UNKNOWN"}}
        )
        self.assertIs(record.goal_outcome, GoalOutcome.UNKNOWN)
        self.assertEqual(self.channel.writes, 1)
        self.assertEqual(
            self.channel.responses[0].body,
            {"error": {"code": "OWNER_UNKNOWN"}},
        )
        # 失败的是请求/业务执行，不是 Delivery；义务本身已正常结清。
        self.assert_obligation_state(
            accepted.request_id, ResponseObligationState.SETTLED
        )
        self.assertEqual(self.lifecycle.stats()["failed"], 1)
        self.assertEqual(self.lifecycle.stats()["activeObligations"], 0)

    def test_execution_failure_after_response_is_rejected(self) -> None:
        accepted = self.ready()
        before = self.lifecycle.get(accepted.request_id)
        self.assert_error(
            HostResponseErrorCode.RESPONSE_ALREADY_RECORDED,
            lambda: self.lifecycle.fail(accepted.request_id),
        )
        self.assertEqual(self.lifecycle.get(accepted.request_id), before)
        self.assertEqual(self.channel.writes, 0)

    def test_delivery_adapter_failure_marks_request_failed(self) -> None:
        failing = FailingChannel()
        accepted = self.accept(channel=failing)
        self.lifecycle.record_skill_result(skill_result())
        result = self.lifecycle.deliver(accepted.request_id)
        self.assertIs(result.disposition, DeliveryDisposition.FAILED)
        self.assertEqual(result.error_code, ResponseObligationErrorCode.DELIVERY_FAILED)
        record = self.lifecycle.get(accepted.request_id)
        assert record is not None
        self.assertIs(record.state, RequestState.FAILED)
        self.assertEqual(record.terminal_reason, ResponseObligationErrorCode.DELIVERY_FAILED)
        self.assertIs(record.goal_outcome, GoalOutcome.UNKNOWN)
        self.assertEqual(failing.attempts, 1)
        self.assertEqual(failing.writes, 0)
        self.assert_obligation_state(
            accepted.request_id, ResponseObligationState.FAILED
        )
        self.assertEqual(self.lifecycle.stats()["dispatches"], 0)
        self.assertEqual(self.lifecycle.stats()["activeObligations"], 0)
        duplicate = self.lifecycle.deliver(accepted.request_id)
        self.assertIs(duplicate.disposition, DeliveryDisposition.REJECTED)
        self.assertEqual(failing.attempts, 1)


class RejectionAndDuplicateTests(LifecycleTestBase):
    def test_duplicate_and_late_delivery_write_once(self) -> None:
        accepted = self.ready()
        first = self.lifecycle.deliver(accepted.request_id)
        self.assertIs(first.disposition, DeliveryDisposition.DELIVERED)
        second = self.lifecycle.deliver(accepted.request_id)
        self.assertIs(second.disposition, DeliveryDisposition.REJECTED)
        self.assertEqual(second.error_code, HostResponseErrorCode.REQUEST_TERMINAL)
        self.assertEqual(self.channel.writes, 1)
        self.assertEqual(self.lifecycle.stats()["dispatches"], 1)
        settled = self.registry.get(accepted.response_obligation_id)
        assert settled is not None
        self.assertIs(settled.state, ResponseObligationState.SETTLED)

    def test_duplicate_skill_result_is_rejected_without_mutation(self) -> None:
        accepted = self.accept()
        first = self.lifecycle.record_skill_result(skill_result())
        before = self.lifecycle.get(accepted.request_id)
        self.assert_error(
            HostResponseErrorCode.RESPONSE_ALREADY_RECORDED,
            lambda: self.lifecycle.record_skill_result(skill_result(body={"v": 2})),
        )
        self.assertEqual(self.lifecycle.get(accepted.request_id), before)
        assert before is not None
        self.assertIsNot(before.response, first)
        self.assertEqual(before.response, first)

    def test_replay_before_completion_is_rejected(self) -> None:
        accepted = self.ready()
        self.assert_error(
            HostResponseErrorCode.REPLAY_NOT_ALLOWED,
            lambda: self.lifecycle.replay(accepted.request_id, channel=self.channel_b),
        )
        self.assertEqual(self.channel_b.writes, 0)
        self.assertEqual(self.lifecycle.stats()["replays"], 0)

    def test_replay_failure_does_not_change_original_delivery(self) -> None:
        accepted = self.ready()
        self.lifecycle.deliver(accepted.request_id)
        before = self.lifecycle.get(accepted.request_id)
        failing = FailingChannel()
        result = self.lifecycle.replay(accepted.request_id, channel=failing)
        self.assertIs(result.disposition, DeliveryDisposition.FAILED)
        self.assertEqual(failing.attempts, 1)
        after = self.lifecycle.get(accepted.request_id)
        assert before is not None and after is not None
        self.assertIs(after.state, RequestState.DELIVERED)
        self.assertEqual(after.replay_failures, 1)
        self.assertEqual(after.response, before.response)
        self.assertEqual(self.channel.writes, 1)
        self.assertEqual(self.lifecycle.stats()["activeObligations"], 0)

    def test_replay_while_another_retry_is_active_is_rejected(self) -> None:
        accepted = self.ready()
        self.lifecycle.deliver(accepted.request_id)
        before = self.lifecycle.get(accepted.request_id)
        # 模拟一次尚未完成的 retry：同 request identity 已有 ACTIVE obligation。
        self.registry.create(
            run_id=accepted.run_id,
            generation=accepted.generation,
            event_id=accepted.event_id,
            ingress_id=accepted.ingress_id,
            event_type=accepted.event_type,
            request_id=accepted.request_id,
            channel=self.channel_b,
        )
        error = self.assert_error(
            HostResponseErrorCode.REPLAY_NOT_ALLOWED,
            lambda: self.lifecycle.replay(
                accepted.request_id, channel=RecordingChannel()
            ),
        )
        self.assertEqual(
            error.cause_code,
            ResponseObligationErrorCode.OBLIGATION_ALREADY_ACTIVE,
        )
        self.assertEqual(self.lifecycle.get(accepted.request_id), before)
        self.assertEqual(self.lifecycle.stats()["replays"], 0)
        self.assertEqual(self.lifecycle.stats()["replayFailures"], 0)

    def test_unknown_request_is_rejected_everywhere(self) -> None:
        self.assertIsNone(self.lifecycle.get("unknown"))
        self.assert_error(
            HostResponseErrorCode.REQUEST_NOT_FOUND,
            lambda: self.lifecycle.record_skill_result(
                skill_result(request_id="unknown")
            ),
        )
        self.assert_error(
            HostResponseErrorCode.REQUEST_NOT_FOUND,
            lambda: self.lifecycle.record_goal_outcome(
                "unknown", GoalOutcome.SATISFIED
            ),
        )
        self.assert_error(
            HostResponseErrorCode.REQUEST_NOT_FOUND,
            lambda: self.lifecycle.deliver("unknown"),
        )
        self.assert_error(
            HostResponseErrorCode.REQUEST_NOT_FOUND,
            lambda: self.lifecycle.fail("unknown"),
        )
        self.assert_error(
            HostResponseErrorCode.REQUEST_NOT_FOUND,
            lambda: self.lifecycle.abort("unknown"),
        )
        self.assert_error(
            HostResponseErrorCode.REQUEST_NOT_FOUND,
            lambda: self.lifecycle.replay("unknown", channel=self.channel_b),
        )

    def test_duplicate_active_request_identity_is_rejected(self) -> None:
        self.accept()
        before = self.lifecycle.stats()
        self.assert_error(
            HostResponseErrorCode.REQUEST_CONFLICT,
            lambda: self.accept(channel=self.channel_b),
        )
        self.assertEqual(self.lifecycle.stats(), before)
        self.assertEqual(self.channel_b.writes, 0)


class StateMachineTests(LifecycleTestBase):
    def test_abort_finalizes_waiting_request_without_delivery(self) -> None:
        accepted = self.accept()
        aborted = self.lifecycle.abort(accepted.request_id, reason="process exited")
        self.assertIs(aborted.state, RequestState.ABORTED)
        self.assertEqual(aborted.terminal_reason, "process exited")
        self.assertIsNone(aborted.response)
        self.assertIsNone(aborted.delivery)
        self.assertEqual(self.channel.writes, 0)
        self.assert_obligation_state(
            accepted.request_id, ResponseObligationState.REVOKED
        )
        self.assertEqual(self.lifecycle.stats()["nonTerminalRequests"], 0)
        self.assertEqual(self.lifecycle.stats()["activeObligations"], 0)

    def test_abort_is_idempotent_only_for_aborted(self) -> None:
        accepted = self.accept()
        first = self.lifecycle.abort(accepted.request_id)
        self.assertEqual(self.lifecycle.abort(accepted.request_id), first)
        for callback in (
            lambda: self.lifecycle.abort(accepted.request_id, reason="other"),
        ):
            with self.subTest(callback=callback):
                self.assertEqual(callback(), first)

        delivered = self.ready(request_id="req-2", channel=self.channel_b)
        self.lifecycle.deliver(delivered.request_id)
        self.assert_error(
            HostResponseErrorCode.REQUEST_TERMINAL,
            lambda: self.lifecycle.abort(delivered.request_id),
        )

    def test_record_skill_result_after_abort_is_rejected(self) -> None:
        accepted = self.accept()
        self.lifecycle.abort(accepted.request_id)
        self.assert_error(
            HostResponseErrorCode.REQUEST_TERMINAL,
            lambda: self.lifecycle.record_skill_result(skill_result()),
        )
        self.assertEqual(self.channel.writes, 0)

    def test_fail_after_abort_or_delivery_is_rejected(self) -> None:
        aborted = self.accept()
        self.lifecycle.abort(aborted.request_id)
        self.assert_error(
            HostResponseErrorCode.REQUEST_TERMINAL,
            lambda: self.lifecycle.fail(aborted.request_id),
        )

        delivered = self.ready(request_id="req-2", channel=self.channel_b)
        self.lifecycle.deliver(delivered.request_id)
        self.assert_error(
            HostResponseErrorCode.REQUEST_TERMINAL,
            lambda: self.lifecycle.fail(delivered.request_id),
        )

    def test_goal_outcome_transitions_and_immutability(self) -> None:
        accepted = self.accept()
        record = self.lifecycle.record_goal_outcome(
            accepted.request_id, GoalOutcome.SATISFIED
        )
        self.assertIs(record.goal_outcome, GoalOutcome.SATISFIED)
        self.assertEqual(
            self.lifecycle.record_goal_outcome(
                accepted.request_id, GoalOutcome.SATISFIED
            ).goal_outcome,
            GoalOutcome.SATISFIED,
        )
        self.assert_error(
            HostResponseErrorCode.GOAL_OUTCOME_IMMUTABLE,
            lambda: self.lifecycle.record_goal_outcome(
                accepted.request_id, GoalOutcome.NOT_SATISFIED
            ),
        )
        self.assert_error(
            HostResponseErrorCode.GOAL_OUTCOME_INVALID,
            lambda: self.lifecycle.record_goal_outcome(
                accepted.request_id, "satisfied"  # type: ignore[arg-type]
            ),
        )

    def test_goal_outcome_rejected_after_abort(self) -> None:
        accepted = self.accept()
        self.lifecycle.abort(accepted.request_id)
        self.assert_error(
            HostResponseErrorCode.REQUEST_TERMINAL,
            lambda: self.lifecycle.record_goal_outcome(
                accepted.request_id, GoalOutcome.SATISFIED
            ),
        )

    def test_shutdown_aborts_all_non_terminal_requests_and_closes(self) -> None:
        waiting = self.accept()
        ready = self.ready(request_id="req-2", channel=self.channel_b)
        delivered = self.ready(request_id="req-3", channel=RecordingChannel())
        self.lifecycle.deliver(delivered.request_id)

        self.assertEqual(self.lifecycle.shutdown(), 2)
        self.assertTrue(self.lifecycle.closed)
        self.assertIs(
            self.lifecycle.get(waiting.request_id).state,  # type: ignore[union-attr]
            RequestState.ABORTED,
        )
        self.assertIs(
            self.lifecycle.get(ready.request_id).state,  # type: ignore[union-attr]
            RequestState.ABORTED,
        )
        self.assertIs(
            self.lifecycle.get(delivered.request_id).state,  # type: ignore[union-attr]
            RequestState.DELIVERED,
        )
        self.assertEqual(self.lifecycle.stats()["nonTerminalRequests"], 0)
        self.assertEqual(self.lifecycle.stats()["activeObligations"], 0)
        self.assertEqual(self.lifecycle.shutdown(), 0)
        self.assert_error(
            HostResponseErrorCode.LIFECYCLE_CLOSED,
            lambda: self.lifecycle.accept(make_event(), run_id="run-x", channel=self.channel),  # type: ignore[arg-type]
        )

    def test_expired_obligation_fails_request_and_revokes_orphan(self) -> None:
        accepted = self.accept(ttl_seconds=5.0)
        self.lifecycle.record_skill_result(skill_result())
        self.clock.advance(10.0)
        # 到期清理是生命周期职责：请求收敛为 FAILED/ttl expired，义务不再 ACTIVE。
        self.assertEqual(self.lifecycle.expire(), 1)
        record = self.lifecycle.get(accepted.request_id)
        assert record is not None
        self.assertIs(record.state, RequestState.FAILED)
        self.assertEqual(record.terminal_reason, "ttl expired")
        assert record.delivery is not None
        self.assertIs(record.delivery.disposition, DeliveryDisposition.FAILED)
        self.assertEqual(
            record.delivery.error_code, ResponseObligationErrorCode.EXPIRED
        )
        self.assertEqual(self.channel.writes, 0)
        self.assertEqual(self.lifecycle.stats()["obligations"], 1)
        self.assertEqual(self.lifecycle.stats()["activeObligations"], 0)
        # 终态请求的后续投递只返回 REJECTED，不产生第二次写入。
        result = self.lifecycle.deliver(accepted.request_id)
        self.assertIs(result.disposition, DeliveryDisposition.REJECTED)
        self.assertEqual(result.error_code, HostResponseErrorCode.REQUEST_TERMINAL)
        self.assertEqual(self.channel.writes, 0)

    def test_closed_channel_fails_request_and_revokes_orphan(self) -> None:
        accepted = self.accept()
        self.lifecycle.record_skill_result(skill_result())
        self.assertTrue(
            self.registry.close_channel(accepted.response_channel_id)
        )
        result = self.lifecycle.deliver(accepted.request_id)
        self.assertIs(result.disposition, DeliveryDisposition.FAILED)
        self.assertEqual(result.error_code, ResponseObligationErrorCode.CHANNEL_NOT_LIVE)
        self.assertEqual(self.channel.writes, 0)
        self.assertEqual(self.lifecycle.stats()["activeObligations"], 0)

    def test_stale_generation_is_rejected_without_polluting_new_run(self) -> None:
        old = self.accept(generation=1)
        new = self.accept(
            request_id="req-2",
            generation=2,
            channel=self.channel_b,
            event=make_event(event_id="event-2", external_request_id="req-2"),
        )
        self.lifecycle.record_skill_result(skill_result(request_id=old.request_id))
        self.lifecycle.record_skill_result(
            skill_result(request_id=new.request_id, body={"new": True})
        )
        result = self.lifecycle.deliver(old.request_id)
        self.assertIs(result.disposition, DeliveryDisposition.FAILED)
        self.assertEqual(result.error_code, ResponseObligationErrorCode.STALE_SM_CONTEXT)
        self.assertEqual(self.channel.writes, 0)
        self.assertEqual(self.channel_b.writes, 0)
        self.assertIs(
            self.lifecycle.get(new.request_id).state,  # type: ignore[union-attr]
            RequestState.RESPONSE_READY,
        )
        # 旧请求的孤儿义务被撤销，新 generation 义务仍 ACTIVE 可投递。
        self.assertEqual(self.lifecycle.stats()["activeObligations"], 1)
        new_result = self.lifecycle.deliver(new.request_id)
        self.assertIs(new_result.disposition, DeliveryDisposition.DELIVERED)
        self.assertEqual(self.channel_b.writes, 1)
        self.assertEqual(self.lifecycle.stats()["activeObligations"], 0)

    def test_accept_rejects_stale_generation_before_mutation(self) -> None:
        self.accept(generation=2)
        before = self.lifecycle.stats()
        error = self.assert_error(
            HostResponseErrorCode.OBLIGATION_REJECTED,
            lambda: self.accept(
                request_id="req-old",
                generation=1,
                channel=self.channel_b,
                event=make_event(event_id="event-old", external_request_id="req-old"),
            ),
        )
        self.assertEqual(error.cause_code, ResponseObligationErrorCode.STALE_SM_CONTEXT)
        self.assertEqual(self.lifecycle.stats(), before)
        self.assertIsNone(self.lifecycle.get("req-old"))


class ChannelBindingTests(LifecycleTestBase):
    def test_each_request_uses_only_its_bound_channel(self) -> None:
        first = self.ready(request_id="req-1")
        second = self.ready(
            request_id="req-2",
            channel=self.channel_b,
            event=make_event(event_id="event-2", external_request_id="req-2"),
        )
        self.lifecycle.deliver(first.request_id)
        self.assertEqual(self.channel.writes, 1)
        self.assertEqual(self.channel_b.writes, 0)
        self.assertIs(
            self.lifecycle.get(second.request_id).state,  # type: ignore[union-attr]
            RequestState.RESPONSE_READY,
        )
        self.lifecycle.deliver(second.request_id)
        self.assertEqual(self.channel.writes, 1)
        self.assertEqual(self.channel_b.writes, 1)
        self.assertEqual(self.lifecycle.stats()["delivered"], 2)

    def test_concurrent_duplicate_delivery_writes_exactly_once(self) -> None:
        channel = BlockingChannel()
        accepted = self.accept(channel=channel)
        self.lifecycle.record_skill_result(skill_result())
        results: list[DeliveryResult] = []
        errors: list[BaseException] = []
        lock = threading.Lock()
        barrier = threading.Barrier(2)

        def worker() -> None:
            barrier.wait()
            try:
                result = self.lifecycle.deliver(accepted.request_id)
            except BaseException as exc:  # noqa: BLE001 - 测试收集并发异常
                with lock:
                    errors.append(exc)
            else:
                with lock:
                    results.append(result)

        threads = [threading.Thread(target=worker, daemon=True) for _ in range(2)]
        for thread in threads:
            thread.start()
        self.assertTrue(channel.entered.wait(5))
        channel.release.set()
        for thread in threads:
            thread.join(timeout=5)
            self.assertFalse(thread.is_alive())

        self.assertEqual(errors, [])
        self.assertEqual(len(results), 2)
        dispositions = [result.disposition for result in results]
        self.assertEqual(dispositions.count(DeliveryDisposition.DELIVERED), 1)
        self.assertEqual(dispositions.count(DeliveryDisposition.REJECTED), 1)
        self.assertEqual(channel.writes, 1)
        self.assertEqual(self.lifecycle.stats()["dispatches"], 1)

    def test_delivering_state_is_observable_and_blocks_duplicate_and_abort(
        self,
    ) -> None:
        channel = BlockingChannel()
        accepted = self.accept(channel=channel)
        self.lifecycle.record_skill_result(skill_result())
        results: list[DeliveryResult] = []
        errors: list[BaseException] = []

        def worker() -> None:
            try:
                results.append(self.lifecycle.deliver(accepted.request_id))
            except BaseException as exc:  # noqa: BLE001 - 测试收集并发异常
                errors.append(exc)

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        try:
            self.assertTrue(channel.entered.wait(5))
            record = self.lifecycle.get(accepted.request_id)
            assert record is not None
            self.assertIs(record.state, RequestState.DELIVERING)

            duplicate = self.lifecycle.deliver(accepted.request_id)
            self.assertIs(duplicate.disposition, DeliveryDisposition.REJECTED)
            self.assertEqual(
                duplicate.error_code,
                HostResponseErrorCode.DELIVERY_IN_PROGRESS,
            )
            self.assert_error(
                HostResponseErrorCode.DELIVERY_IN_PROGRESS,
                lambda: self.lifecycle.abort(accepted.request_id),
            )
            self.assertEqual(channel.writes, 0)
        finally:
            channel.release.set()
        thread.join(timeout=5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 1)
        self.assertIs(results[0].disposition, DeliveryDisposition.DELIVERED)
        final = self.lifecycle.get(accepted.request_id)
        assert final is not None
        self.assertIs(final.state, RequestState.DELIVERED)
        self.assertEqual(self.lifecycle.stats()["delivering"], 0)
        self.assertEqual(channel.writes, 1)

    def test_delivery_failure_restores_terminal_failed_state(self) -> None:
        failing = FailingChannel()
        accepted = self.accept(channel=failing)
        self.lifecycle.record_skill_result(skill_result())
        result = self.lifecycle.deliver(accepted.request_id)
        self.assertIs(result.disposition, DeliveryDisposition.FAILED)
        record = self.lifecycle.get(accepted.request_id)
        assert record is not None
        self.assertIs(record.state, RequestState.FAILED)
        self.assertEqual(self.lifecycle.stats()["delivering"], 0)

    def test_reentrant_duplicate_delivery_is_rejected_without_failure(self) -> None:
        channel = ReenteringChannel()
        accepted = self.accept(channel=channel)
        self.lifecycle.record_skill_result(skill_result())
        channel.on_deliver = lambda: self.lifecycle.deliver(accepted.request_id)
        result = self.lifecycle.deliver(accepted.request_id)
        self.assertIs(result.disposition, DeliveryDisposition.DELIVERED)
        self.assertEqual(len(channel.inner_results), 1)
        self.assertIs(
            channel.inner_results[0].disposition, DeliveryDisposition.REJECTED
        )
        self.assertEqual(
            channel.inner_results[0].error_code,
            HostResponseErrorCode.DELIVERY_IN_PROGRESS,
        )
        record = self.lifecycle.get(accepted.request_id)
        assert record is not None
        self.assertIs(record.state, RequestState.DELIVERED)
        self.assertIs(record.delivery, result)
        self.assertIsNone(record.terminal_reason)
        self.assertEqual(channel.writes, 1)
        self.assertEqual(self.lifecycle.stats()["dispatches"], 1)

    def test_reentrant_abort_is_rejected_while_delivering(self) -> None:
        channel = ReenteringChannel()
        accepted = self.accept(channel=channel)
        self.lifecycle.record_skill_result(skill_result())
        channel.on_deliver = lambda: self.lifecycle.abort(accepted.request_id)
        result = self.lifecycle.deliver(accepted.request_id)
        self.assertIs(result.disposition, DeliveryDisposition.DELIVERED)
        self.assertEqual(len(channel.inner_errors), 1)
        self.assertIsInstance(channel.inner_errors[0], HostResponseError)
        self.assertEqual(
            channel.inner_errors[0].code,  # type: ignore[attr-defined]
            HostResponseErrorCode.DELIVERY_IN_PROGRESS,
        )
        record = self.lifecycle.get(accepted.request_id)
        assert record is not None
        self.assertIs(record.state, RequestState.DELIVERED)
        self.assertEqual(channel.writes, 1)


class ImmutabilityTests(LifecycleTestBase):
    def test_host_response_snapshots_caller_mutation(self) -> None:
        body: dict[str, Any] = {"ok": True, "detail": {"n": 1}}
        accepted = self.accept()
        response = self.lifecycle.record_skill_result(
            skill_result(request_id=accepted.request_id, body=body)
        )
        body["ok"] = False
        body["detail"]["n"] = 999
        self.assertEqual(response.body, {"ok": True, "detail": {"n": 1}})
        result = self.lifecycle.deliver(accepted.request_id)
        self.assertIs(result.disposition, DeliveryDisposition.DELIVERED)
        self.assertEqual(
            self.channel.responses[0].body, {"ok": True, "detail": {"n": 1}}
        )

    def test_host_response_headers_are_read_only(self) -> None:
        accepted = self.accept()
        response = self.lifecycle.record_skill_result(
            skill_result(
                request_id=accepted.request_id,
                headers={"content-type": "application/json"},
            )
        )
        with self.assertRaises(TypeError):
            response.headers["x-forged"] = "1"  # type: ignore[index]
        self.assertEqual(
            response.headers, {"content-type": "application/json"}
        )

    def test_public_response_values_are_detached_from_authoritative_response(self) -> None:
        accepted = self.accept()
        original_body = {"ok": True, "nested": {"value": "authoritative"}}
        returned = self.lifecycle.record_skill_result(
            skill_result(request_id=accepted.request_id, body=original_body)
        )

        # 修改 record_skill_result 的返回值不能改写 Host 权威 Response。
        returned.body["nested"]["value"] = "mutated-return"  # type: ignore[index]

        by_get = self.lifecycle.get(accepted.request_id)
        assert by_get is not None and by_get.response is not None
        self.assertIsNot(by_get.response, returned)
        by_get.response.body["nested"]["value"] = "mutated-get"  # type: ignore[index]

        by_wait = self.lifecycle.wait_for_response(accepted.request_id, timeout=0)
        assert by_wait.response is not None
        self.assertIsNot(by_wait.response, returned)
        by_wait.response.body["nested"]["value"] = "mutated-wait"  # type: ignore[index]

        delivered = self.lifecycle.deliver(accepted.request_id)
        self.assertIs(delivered.disposition, DeliveryDisposition.DELIVERED)
        self.assertEqual(self.channel.responses[0].body, original_body)

        replayed = self.lifecycle.replay(
            accepted.request_id, channel=self.channel_b
        )
        self.assertIs(replayed.disposition, DeliveryDisposition.DELIVERED)
        self.assertEqual(self.channel_b.responses[0].body, original_body)

    def test_uncoercible_body_mapping_is_rejected(self) -> None:
        from types import MappingProxyType

        accepted = self.accept()
        self.assert_error(
            HostResponseErrorCode.SKILL_RESULT_INVALID,
            lambda: self.lifecycle.record_skill_result(
                skill_result(
                    request_id=accepted.request_id,
                    body=MappingProxyType({"ok": True}),
                )
            ),
        )
        self.assertIs(
            self.lifecycle.get(accepted.request_id).state,  # type: ignore[union-attr]
            RequestState.WAITING,
        )


class ClockFaultTests(unittest.TestCase):
    def _build(self) -> tuple[
        ArmedClock, ResponseObligationRegistry, HostResponseLifecycle
    ]:
        clock = ArmedClock()
        registry = ResponseObligationRegistry(
            clock=clock, default_ttl_seconds=DEFAULT_TTL
        )
        lifecycle = HostResponseLifecycle(registry=registry, clock=clock)
        return clock, registry, lifecycle

    def test_clock_fault_before_delivery_keeps_request_ready(self) -> None:
        clock, registry, lifecycle = self._build()
        channel = RecordingChannel()
        accepted = lifecycle.accept(
            make_event(), run_id="run-1", channel=channel, request_id="req-1"
        )
        lifecycle.record_skill_result(skill_result())
        clock.fail_next = True
        with self.assertRaises(HostResponseError) as ctx:
            lifecycle.deliver(accepted.request_id)
        self.assertEqual(
            ctx.exception.code, HostResponseErrorCode.CONFIGURATION_INVALID
        )
        record = lifecycle.get(accepted.request_id)
        assert record is not None
        self.assertIs(record.state, RequestState.RESPONSE_READY)
        obligation = registry.get(accepted.response_obligation_id)
        assert obligation is not None
        self.assertIs(obligation.state, ResponseObligationState.ACTIVE)
        self.assertEqual(channel.writes, 0)

        result = lifecycle.deliver(accepted.request_id)
        self.assertIs(result.disposition, DeliveryDisposition.DELIVERED)
        self.assertEqual(channel.writes, 1)
        self.assertEqual(lifecycle.stats()["delivering"], 0)

    def test_clock_fault_in_fail_keeps_request_waiting(self) -> None:
        clock, registry, lifecycle = self._build()
        channel = RecordingChannel()
        accepted = lifecycle.accept(
            make_event(), run_id="run-1", channel=channel, request_id="req-1"
        )
        clock.fail_next = True
        with self.assertRaises(HostResponseError) as ctx:
            lifecycle.fail(accepted.request_id)
        self.assertEqual(
            ctx.exception.code, HostResponseErrorCode.CONFIGURATION_INVALID
        )
        record = lifecycle.get(accepted.request_id)
        assert record is not None
        self.assertIs(record.state, RequestState.WAITING)
        self.assertIsNone(record.response)
        self.assertIsNone(record.delivery)
        obligation = registry.get(accepted.response_obligation_id)
        assert obligation is not None
        self.assertIs(obligation.state, ResponseObligationState.ACTIVE)
        self.assertEqual(channel.writes, 0)

    def test_abort_clock_fault_still_aborts_and_revokes_obligation(self) -> None:
        clock, registry, lifecycle = self._build()
        channel = RecordingChannel()
        accepted = lifecycle.accept(
            make_event(), run_id="run-1", channel=channel, request_id="req-1"
        )
        clock.fail_next = True

        aborted = lifecycle.abort(accepted.request_id, reason="clock unavailable")

        self.assertIs(aborted.state, RequestState.ABORTED)
        self.assertEqual(aborted.terminal_reason, "clock unavailable")
        obligation = registry.get(accepted.response_obligation_id)
        assert obligation is not None
        self.assertIs(obligation.state, ResponseObligationState.REVOKED)
        self.assertEqual(channel.writes, 0)
        self.assertEqual(lifecycle.stats()["nonTerminalRequests"], 0)
        self.assertEqual(lifecycle.stats()["activeObligations"], 0)


class ReplayShutdownTests(LifecycleTestBase):
    def test_shutdown_waits_for_inflight_replay_to_finish(self) -> None:
        accepted = self.ready()
        self.lifecycle.deliver(accepted.request_id)

        create_entered = threading.Event()
        allow_create = threading.Event()
        shutdown_waiting = threading.Event()
        shutdown_done = threading.Event()
        original_create = self.registry.create
        original_wait = self.lifecycle._replay_condition.wait

        def blocked_create(**kwargs: Any) -> Any:
            create_entered.set()
            if not allow_create.wait(5):
                raise RuntimeError("test did not release replay creation")
            return original_create(**kwargs)

        def signaled_wait(timeout: float | None = None) -> bool:
            shutdown_waiting.set()
            return original_wait(timeout)

        replay_results: list[DeliveryResult] = []
        replay_errors: list[BaseException] = []
        shutdown_results: list[int] = []
        shutdown_errors: list[BaseException] = []

        def replay_worker() -> None:
            try:
                replay_results.append(
                    self.lifecycle.replay(
                        accepted.request_id, channel=self.channel_b
                    )
                )
            except BaseException as exc:  # noqa: BLE001 - 测试收集并发异常
                replay_errors.append(exc)

        def shutdown_worker() -> None:
            try:
                shutdown_results.append(self.lifecycle.shutdown())
            except BaseException as exc:  # noqa: BLE001 - 测试收集并发异常
                shutdown_errors.append(exc)
            finally:
                shutdown_done.set()

        replay_thread = threading.Thread(target=replay_worker, daemon=True)
        shutdown_thread = threading.Thread(target=shutdown_worker, daemon=True)
        try:
            with mock.patch.object(
                self.registry, "create", side_effect=blocked_create
            ):
                with mock.patch.object(
                    self.lifecycle._replay_condition,
                    "wait",
                    side_effect=signaled_wait,
                ):
                    replay_thread.start()
                    self.assertTrue(create_entered.wait(5))
                    shutdown_thread.start()
                    self.assertTrue(
                        shutdown_waiting.wait(5),
                        "shutdown did not wait for the registered replay",
                    )
                    self.assertFalse(
                        shutdown_done.is_set(),
                        "shutdown returned while replay was still in flight",
                    )
                    allow_create.set()
        finally:
            allow_create.set()

        replay_thread.join(timeout=5)
        shutdown_thread.join(timeout=5)
        self.assertFalse(replay_thread.is_alive(), "replay did not finish")
        self.assertFalse(shutdown_thread.is_alive(), "shutdown did not finish")
        self.assertEqual(replay_errors, [])
        self.assertEqual(shutdown_errors, [])
        self.assertEqual(len(replay_results), 1)
        self.assertIs(
            replay_results[0].disposition, DeliveryDisposition.DELIVERED
        )
        self.assertEqual(shutdown_results, [0])
        self.assertTrue(self.lifecycle.closed)
        self.assertEqual(self.channel_b.writes, 1)
        self.assertEqual(self.lifecycle.stats()["replays"], 1)
        self.assertEqual(self.lifecycle.stats()["activeObligations"], 0)
        self.assert_error(
            HostResponseErrorCode.LIFECYCLE_CLOSED,
            lambda: self.lifecycle.replay(
                accepted.request_id, channel=RecordingChannel()
            ),
        )


class LockOrderingTests(unittest.TestCase):
    def test_channel_callback_does_not_deadlock_with_concurrent_accept(
        self,
    ) -> None:
        clock = SignalClock()
        registry = ResponseObligationRegistry(
            clock=clock, default_ttl_seconds=DEFAULT_TTL
        )
        lifecycle = HostResponseLifecycle(registry=registry, clock=clock)
        channel = BlockingCallbackChannel()
        first = lifecycle.accept(
            make_event(), run_id="run-1", channel=channel, request_id="req-1"
        )
        lifecycle.record_skill_result(skill_result())

        dispatch_results: list[DeliveryResult] = []
        dispatch_errors: list[BaseException] = []

        def dispatch_first() -> None:
            try:
                dispatch_results.append(lifecycle.deliver(first.request_id))
            except BaseException as exc:  # noqa: BLE001 - 测试收集并发异常
                dispatch_errors.append(exc)

        dispatch_thread = threading.Thread(target=dispatch_first, daemon=True)
        dispatch_thread.start()
        # registry 锁在 channel 写入期间被持有。
        self.assertTrue(channel.entered.wait(5))

        accepted: list[RequestRecord] = []
        accept_errors: list[BaseException] = []

        def accept_second() -> None:
            try:
                accepted.append(
                    lifecycle.accept(
                        make_event(
                            event_id="event-2", external_request_id="req-2"
                        ),
                        run_id="run-2",
                        channel=RecordingChannel(),
                        request_id="req-2",
                    )
                )
            except BaseException as exc:  # noqa: BLE001 - 测试收集并发异常
                accept_errors.append(exc)

        clock.armed = True
        accept_thread = threading.Thread(target=accept_second, daemon=True)
        accept_thread.start()
        # accept 已持有生命周期锁并刚读取 clock；此时它若继续持锁调用
        # registry.create，就会与下方回调形成锁序环。
        self.assertTrue(clock.called.wait(5))

        channel.on_deliver = lambda: lifecycle.get(first.request_id)
        channel.release.set()

        dispatch_thread.join(timeout=5)
        accept_thread.join(timeout=5)
        self.assertFalse(dispatch_thread.is_alive(), "dispatch deadlocked")
        self.assertFalse(accept_thread.is_alive(), "accept deadlocked")
        self.assertEqual(dispatch_errors, [])
        self.assertEqual(accept_errors, [])
        self.assertIsNone(channel.callback_error)
        self.assertEqual(len(dispatch_results), 1)
        self.assertIs(
            dispatch_results[0].disposition, DeliveryDisposition.DELIVERED
        )
        self.assertEqual(len(accepted), 1)
        self.assertIs(accepted[0].state, RequestState.WAITING)
        self.assertEqual(channel.writes, 1)


class ValidationTests(LifecycleTestBase):
    def test_invalid_event_is_rejected_before_any_record(self) -> None:
        bad = make_event(event_id="")
        with self.assertRaises(HostError) as ctx:
            self.lifecycle.accept(bad, run_id="run-1", channel=self.channel)
        self.assertEqual(ctx.exception.code, "EVENT_INVALID")
        self.assertEqual(self.lifecycle.stats()["requests"], 0)
        self.assertEqual(self.registry.stats()["obligations"], 0)

    def test_invalid_request_identity_and_generation_are_rejected(self) -> None:
        for value in ("", "   ", 123, None):
            with self.subTest(value=value):
                self.assert_error(
                    HostResponseErrorCode.REQUEST_INVALID,
                    lambda v=value: self.lifecycle.accept(
                        make_event(), run_id=v, channel=self.channel  # type: ignore[arg-type]
                    ),
                )
        for value in (-1, 1.5, "1", True):
            with self.subTest(generation=value):
                self.assert_error(
                    HostResponseErrorCode.REQUEST_INVALID,
                    lambda v=value: self.accept(generation=v),
                )
        self.assertEqual(self.lifecycle.stats()["requests"], 0)

    def test_invalid_ttl_is_rejected(self) -> None:
        for value in (0, -1, math.inf, math.nan, True, "30"):
            with self.subTest(ttl=value):
                self.assert_error(
                    HostResponseErrorCode.CONFIGURATION_INVALID,
                    lambda v=value: self.accept(ttl_seconds=v),
                )

    def test_event_external_request_id_requires_exact_str(self) -> None:
        for value in (UnhashableStr("req-x"), HashRaisesStr("req-y")):
            with self.subTest(value=type(value).__name__):
                self.reset()
                self.assert_error(
                    HostResponseErrorCode.REQUEST_INVALID,
                    lambda v=value: self.lifecycle.accept(
                        make_event(external_request_id=v),  # type: ignore[arg-type]
                        run_id="run-1",
                        channel=self.channel,
                    ),
                )
                self.assertEqual(self.lifecycle.stats()["requests"], 0)
                self.assertEqual(self.registry.stats()["obligations"], 0)

    def test_invalid_wait_timeout_is_rejected(self) -> None:
        accepted = self.accept()
        for value in (-1, math.inf, math.nan, True, "1"):
            with self.subTest(timeout=value):
                self.assert_error(
                    HostResponseErrorCode.CONFIGURATION_INVALID,
                    lambda v=value: self.lifecycle.wait_for_response(
                        accepted.request_id, timeout=v  # type: ignore[arg-type]
                    ),
                )
        self.assertIs(
            self.lifecycle.get(accepted.request_id).state,  # type: ignore[union-attr]
            RequestState.WAITING,
        )

    def test_invalid_skill_result_fields_are_rejected(self) -> None:
        wrong_status = (199, 600, True, "200", 200.0)
        for value in wrong_status:
            with self.subTest(status=value):
                self.reset()
                self.accept()
                self.assert_error(
                    HostResponseErrorCode.SKILL_RESULT_INVALID,
                    lambda v=value: self.lifecycle.record_skill_result(
                        skill_result(status_code=v)
                    ),
                )
                self.assertIs(
                    self.lifecycle.get("req-1").state,  # type: ignore[union-attr]
                    RequestState.WAITING,
                )
                self.assertEqual(self.channel.writes, 0)

        headers_cases: tuple[Any, ...] = (
            [],
            "content-type",
            {1: "x"},
            {"": "x"},
            {"x": 1},
            {"x": "line\r\ninjection"},
            {"x": "line\ninjection"},
        )
        for value in headers_cases:
            with self.subTest(headers=value):
                self.reset()
                self.accept()
                self.assert_error(
                    HostResponseErrorCode.SKILL_RESULT_INVALID,
                    lambda v=value: self.lifecycle.record_skill_result(
                        skill_result(headers=v)
                    ),
                )
                self.assertIs(
                    self.lifecycle.get("req-1").state,  # type: ignore[union-attr]
                    RequestState.WAITING,
                )
                self.assertEqual(self.channel.writes, 0)

        cyclic: list[Any] = []
        cyclic.append(cyclic)
        body_cases: tuple[Any, ...] = (
            object(),
            math.nan,
            cyclic,
            b"bytes",
            (1, 2),
        )
        for value in body_cases:
            with self.subTest(body=type(value).__name__):
                self.reset()
                self.accept()
                self.assert_error(
                    HostResponseErrorCode.SKILL_RESULT_INVALID,
                    lambda v=value: self.lifecycle.record_skill_result(
                        skill_result(body=v)
                    ),
                )
                self.assertIs(
                    self.lifecycle.get("req-1").state,  # type: ignore[union-attr]
                    RequestState.WAITING,
                )
                self.assertEqual(self.channel.writes, 0)

    def test_invalid_channel_and_error_token_are_stable(self) -> None:
        error = self.assert_error(
            HostResponseErrorCode.OBLIGATION_REJECTED,
            lambda: self.lifecycle.accept(
                make_event(), run_id="run-1", channel=None  # type: ignore[arg-type]
            ),
        )
        self.assertEqual(error.cause_code, ResponseObligationErrorCode.IDENTITY_INVALID)

        accepted = self.accept()
        for value in ("", "   ", "bad token", "with/slash", 123):
            with self.subTest(error_code=value):
                self.assert_error(
                    HostResponseErrorCode.REQUEST_INVALID,
                    lambda v=value: self.lifecycle.fail(
                        accepted.request_id, error_code=v  # type: ignore[arg-type]
                    ),
                )

    def test_constructor_configuration_is_validated(self) -> None:
        for value in (object(), "registry"):
            with self.subTest(registry=value):
                with self.assertRaises(HostResponseError) as ctx:
                    HostResponseLifecycle(registry=value)  # type: ignore[arg-type]
                self.assertEqual(
                    ctx.exception.code,
                    HostResponseErrorCode.CONFIGURATION_INVALID,
                )
        with self.assertRaises(HostResponseError) as ctx:
            HostResponseLifecycle(clock="clock")  # type: ignore[arg-type]
        self.assertEqual(
            ctx.exception.code, HostResponseErrorCode.CONFIGURATION_INVALID
        )
        with self.assertRaises(HostResponseError) as ctx:
            HostResponseLifecycle(default_ttl_seconds=0)
        self.assertEqual(
            ctx.exception.code, HostResponseErrorCode.CONFIGURATION_INVALID
        )
        self.assertEqual(
            ctx.exception.cause_code,
            ResponseObligationErrorCode.CONFIGURATION_INVALID,
        )

    def test_error_messages_are_safe(self) -> None:
        accepted = self.accept(channel=FailingChannel())
        self.lifecycle.record_skill_result(skill_result())
        result = self.lifecycle.deliver(accepted.request_id)
        self.assertEqual(result.error_code, ResponseObligationErrorCode.DELIVERY_FAILED)
        self.assertNotIn("secret-token", str(result.error_code))
        error = self.assert_error(
            HostResponseErrorCode.REQUEST_NOT_FOUND,
            lambda: self.lifecycle.deliver("missing"),
        )
        self.assertNotIn("RuntimeError", str(error))


class ProposedHostCompletionTests(unittest.TestCase):
    def _request(self) -> ModelRequest:
        return ModelRequest(
            run=Run(run_id="run-1", event_id="event-1"),
            event=make_event(),
            context=Context(),
        )

    def assert_invalid(self, proposal: ModelProposal) -> None:
        loop = AgentLoop(FakeModelClient(proposal=proposal))
        with self.assertRaises(HostError) as ctx:
            loop.run_once(self._request())
        self.assertEqual(ctx.exception.code, "MODEL_PROPOSAL_INVALID")
        self.assertEqual(
            ctx.exception.safe_message, "model proposal is invalid"
        )

    def test_model_cannot_declare_host_identities_or_completion(self) -> None:
        forbidden_payloads = (
            {"deliveryId": "del-1"},
            {"delivery_id": "del-1"},
            {"responseObligationId": "obl-1"},
            {"response_obligation_id": "obl-1"},
            {"responseChannelId": "ch-1"},
            {"response_channel_id": "ch-1"},
            {"hostResponseCompleted": True},
            {"host_completed": True},
            {"responseComplete": True},
            {"response_complete": True},
            {"responseSettled": True},
            {"nested": {"deep": [{"deliveryId": "del-1"}]}},
        )
        for payload in forbidden_payloads:
            with self.subTest(payload=payload):
                self.assert_invalid(
                    ModelProposal(kind="skill.result", payload=payload)
                )

    def test_model_cannot_hide_host_identities_with_separators(self) -> None:
        for payload in (
            {"delivery id": "del-1"},
            {"response obligation id": "obl-1"},
            {"response/channel/id": "ch-1"},
            {"host response completed": True},
            {"Delivery\tId": "del-1"},
        ):
            with self.subTest(payload=payload):
                self.assert_invalid(
                    ModelProposal(kind="skill.result", payload=payload)
                )

    def test_hostile_strip_on_kind_fails_closed(self) -> None:
        self.assert_invalid(
            ModelProposal(kind=StripRaisesStr("skill.echo"), payload={"ok": True})
        )

    def test_model_kind_cannot_be_host_completion(self) -> None:
        for kind in (
            "host.response.completed",
            "host_response_completed",
            "delivery.result",
            "delivery.dispatch",
        ):
            with self.subTest(kind=kind):
                self.assert_invalid(ModelProposal(kind=kind, payload={"ok": True}))

    def test_hostile_kind_and_key_subclasses_fail_closed(self) -> None:
        class HostileKind(str):
            def lower(self) -> str:  # pragma: no cover - 不应被调用
                raise AssertionError("hostile lower executed")

        class HostileKey(str):
            def lower(self) -> str:  # pragma: no cover - 不应被调用
                raise AssertionError("hostile key lower executed")

        for proposal in (
            ModelProposal(kind=HostileKind("skill.echo"), payload={"ok": True}),
            ModelProposal(
                kind="skill.echo", payload={HostileKey("deliveryId"): "x"}
            ),
        ):
            with self.subTest(proposal=proposal):
                self.assert_invalid(proposal)

    def test_normal_proposal_remains_valid(self) -> None:
        proposal = ModelProposal(
            kind="skill.echo",
            payload={
                "message": "ok",
                "steps": [{"name": "echo", "args": {"text": "hi"}}],
            },
        )
        loop = AgentLoop(FakeModelClient(proposal=proposal))
        self.assertIs(loop.run_once(self._request()), proposal)

    def test_host_rejects_completion_declaring_proposal(self) -> None:
        fake = FakeModelClient(
            proposal=ModelProposal(
                kind="skill.echo", payload={"deliveryId": "del-forged"}
            )
        )
        host = Host(fake, run_id_factory=lambda: "run-1")
        with self.assertRaises(HostError) as ctx:
            host.handle_event(make_event())
        self.assertEqual(ctx.exception.code, "MODEL_PROPOSAL_INVALID")
        self.assertEqual(fake.calls, 1)

    def test_hostile_mapping_scan_failure_is_proposal_invalid(self) -> None:
        # 遍历时抛异常的 Mapping 不能逃逸成 RuntimeError/HOST_INTERNAL_ERROR。
        self.assert_invalid(
            ModelProposal(kind="skill.echo", payload=FlakyMapping())  # type: ignore[arg-type]
        )

    def test_stateful_mapping_cannot_hide_host_identity(self) -> None:
        # 单次遍历校验：第一次遍历隐藏、第二次才暴露 Host 身份的 Mapping 也必须
        # 在唯一一次遍历中被拒绝（否则可绕过 Host 完成声明门禁）。
        self.assert_invalid(
            ModelProposal(kind="skill.echo", payload=LyingMapping())  # type: ignore[arg-type]
        )


class Round2ClockFaultTests(unittest.TestCase):
    """评审 Round 2：clock 故障不得遗留孤儿义务，也不得误报已成功的投递。"""

    def _build(
        self,
    ) -> tuple[NthFaultClock, ResponseObligationRegistry, HostResponseLifecycle]:
        # registry 使用独立健康 clock：本组测试只针对生命周期层的 clock 读取，
        # 避免与 registry 自身的 dispatch 时间戳读取混在一起。
        registry_clock = ManualClock()
        clock = NthFaultClock()
        registry = ResponseObligationRegistry(
            clock=registry_clock, default_ttl_seconds=DEFAULT_TTL
        )
        lifecycle = HostResponseLifecycle(registry=registry, clock=clock)
        return clock, registry, lifecycle

    def test_deliver_success_is_not_reported_as_clock_failure(self) -> None:
        clock, registry, lifecycle = self._build()
        channel = RecordingChannel()
        accepted = lifecycle.accept(
            make_event(), run_id="run-1", channel=channel, request_id="req-1"
        )
        lifecycle.record_skill_result(skill_result())
        # deliver 只在 dispatch 之前读取 clock；把故障设在第 3 次调用之后，
        # 验证成功投递不会因 dispatch 后的 clock 读取被误报为异常。
        clock.fail_at = clock.calls + 3
        result = lifecycle.deliver(accepted.request_id)
        self.assertIs(result.disposition, DeliveryDisposition.DELIVERED)
        self.assertEqual(channel.writes, 1)
        self.assertEqual(clock.failures, 0)
        record = lifecycle.get(accepted.request_id)
        assert record is not None
        self.assertIs(record.state, RequestState.DELIVERED)
        obligation = registry.get(accepted.response_obligation_id)
        assert obligation is not None
        self.assertIs(obligation.state, ResponseObligationState.SETTLED)

    def test_fail_with_closed_channel_never_leaves_orphan_obligation(self) -> None:
        clock, registry, lifecycle = self._build()
        channel = RecordingChannel()
        accepted = lifecycle.accept(
            make_event(), run_id="run-1", channel=channel, request_id="req-1"
        )
        registry.close_channel(accepted.response_channel_id)
        result = lifecycle.fail(accepted.request_id)
        self.assertIs(result.disposition, DeliveryDisposition.FAILED)
        self.assertEqual(
            result.error_code, ResponseObligationErrorCode.CHANNEL_NOT_LIVE
        )
        record = lifecycle.get(accepted.request_id)
        assert record is not None
        self.assertIs(record.state, RequestState.FAILED)
        self.assertEqual(lifecycle.stats()["activeObligations"], 0)
        self.assertEqual(channel.writes, 0)
        self.assertEqual(clock.failures, 0)

    def test_clock_fault_after_fail_pre_read_leaves_no_orphan(self) -> None:
        clock, registry, lifecycle = self._build()
        channel = RecordingChannel()
        accepted = lifecycle.accept(
            make_event(), run_id="run-1", channel=channel, request_id="req-1"
        )
        registry.close_channel(accepted.response_channel_id)
        # fail 的 pre-read clock 故障：状态必须保持 WAITING、义务 ACTIVE；
        # clock 恢复后重试必须收敛为 FAILED 且不留下孤儿义务。
        clock.fail_at = clock.calls + 1
        with self.assertRaises(HostResponseError) as ctx:
            lifecycle.fail(accepted.request_id)
        self.assertEqual(
            ctx.exception.code, HostResponseErrorCode.CONFIGURATION_INVALID
        )
        record = lifecycle.get(accepted.request_id)
        assert record is not None
        self.assertIs(record.state, RequestState.WAITING)
        self.assertEqual(lifecycle.stats()["activeObligations"], 1)
        self.assertEqual(channel.writes, 0)

        clock.fail_at = None
        result = lifecycle.fail(accepted.request_id)
        self.assertIs(result.disposition, DeliveryDisposition.FAILED)
        record = lifecycle.get(accepted.request_id)
        assert record is not None
        self.assertIs(record.state, RequestState.FAILED)
        self.assertEqual(lifecycle.stats()["activeObligations"], 0)
        self.assertEqual(channel.writes, 0)
        self.assertGreaterEqual(clock.failures, 1)

    def test_shutdown_with_clock_fault_still_aborts_and_revokes(self) -> None:
        clock, registry, lifecycle = self._build()
        first = lifecycle.accept(
            make_event(),
            run_id="run-1",
            channel=RecordingChannel(),
            request_id="req-1",
        )
        second = lifecycle.accept(
            make_event(event_id="event-2", external_request_id="req-2"),
            run_id="run-2",
            channel=RecordingChannel(),
            request_id="req-2",
        )
        clock.fail_at = clock.calls + 1
        self.assertEqual(lifecycle.shutdown(), 2)
        self.assertTrue(lifecycle.closed)
        for request_id in (first.request_id, second.request_id):
            record = lifecycle.get(request_id)
            assert record is not None
            self.assertIs(record.state, RequestState.ABORTED)
        self.assertEqual(lifecycle.stats()["activeObligations"], 0)
        self.assertEqual(registry.stats()["active"], 0)


class TtlExpiryTests(unittest.TestCase):
    """TTL 到期由生命周期收敛为 FAILED，并唤醒等待者。"""

    def setUp(self) -> None:
        self.clock = ManualClock()
        self.registry = ResponseObligationRegistry(
            clock=self.clock, default_ttl_seconds=DEFAULT_TTL
        )
        self.lifecycle = HostResponseLifecycle(
            registry=self.registry, clock=self.clock
        )
        self.channel = RecordingChannel()

    def accept(self, **overrides: Any) -> RequestRecord:
        data: dict[str, Any] = {
            "run_id": "run-1",
            "channel": self.channel,
            "request_id": "req-1",
            "ttl_seconds": 5.0,
        }
        data.update(overrides)
        return self.lifecycle.accept(make_event(), **data)

    def test_wait_for_response_wakes_on_expiry(self) -> None:
        accepted = self.accept()
        outcomes: list[RequestRecord] = []
        errors: list[BaseException] = []
        started = threading.Event()

        def waiter() -> None:
            started.set()
            try:
                outcomes.append(
                    self.lifecycle.wait_for_response(
                        accepted.request_id, timeout=None
                    )
                )
            except BaseException as exc:  # noqa: BLE001 - 测试收集等待异常
                errors.append(exc)

        thread = threading.Thread(target=waiter, daemon=True)
        thread.start()
        self.assertTrue(started.wait(5))
        self.clock.advance(10.0)
        self.assertEqual(self.lifecycle.expire(), 1)
        thread.join(timeout=10)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(len(outcomes), 1)
        self.assertIs(outcomes[0].state, RequestState.FAILED)
        self.assertEqual(outcomes[0].terminal_reason, "ttl expired")

    def test_skill_result_after_expiry_is_rejected_without_response(self) -> None:
        accepted = self.accept()
        self.clock.advance(10.0)
        with self.assertRaises(HostResponseError) as ctx:
            self.lifecycle.record_skill_result(skill_result())
        self.assertEqual(ctx.exception.code, HostResponseErrorCode.REQUEST_TERMINAL)
        record = self.lifecycle.get(accepted.request_id)
        assert record is not None
        self.assertIs(record.state, RequestState.FAILED)
        self.assertEqual(record.terminal_reason, "ttl expired")
        self.assertIsNone(record.response)
        self.assertEqual(self.channel.writes, 0)
        obligation = self.registry.get(accepted.response_obligation_id)
        assert obligation is not None
        self.assertIs(obligation.state, ResponseObligationState.EXPIRED)
        self.assertEqual(self.lifecycle.stats()["activeObligations"], 0)

    def test_expire_is_idempotent(self) -> None:
        self.accept()
        self.clock.advance(10.0)
        self.assertEqual(self.lifecycle.expire(), 1)
        self.assertEqual(self.lifecycle.expire(), 0)
        self.assertEqual(self.lifecycle.stats()["failed"], 1)

    def test_expire_does_not_block_while_dispatch_holds_registry(self) -> None:
        channel = BlockingChannel()
        accepted = self.lifecycle.accept(
            make_event(),
            run_id="run-1",
            channel=channel,
            request_id="req-1",
            ttl_seconds=5.0,
        )
        self.lifecycle.record_skill_result(skill_result())
        results: list[DeliveryResult] = []

        def deliver() -> None:
            results.append(self.lifecycle.deliver(accepted.request_id))

        thread = threading.Thread(target=deliver, daemon=True)
        thread.start()
        try:
            self.assertTrue(channel.entered.wait(5))
            # registry 锁被 in-flight channel 写入持有：到期清理必须立即返回，
            # 不能阻塞在这个 dispatch 上。
            self.assertEqual(self.lifecycle.expire(), 0)
        finally:
            channel.release.set()
        thread.join(timeout=5)
        self.assertFalse(thread.is_alive())
        self.assertIs(results[0].disposition, DeliveryDisposition.DELIVERED)

    def test_ttl_uses_registry_clock_domain_when_lifecycle_clock_defaults(
        self,
    ) -> None:
        clock = ManualClock(value=1000.0)
        registry = ResponseObligationRegistry(
            clock=clock, default_ttl_seconds=DEFAULT_TTL
        )
        # 未显式注入 lifecycle clock：必须复用 registry 时间域，不能立即误判过期。
        lifecycle = HostResponseLifecycle(registry=registry)
        accepted = lifecycle.accept(
            make_event(),
            run_id="run-1",
            channel=RecordingChannel(),
            request_id="req-1",
            ttl_seconds=60.0,
        )
        lifecycle.record_skill_result(skill_result())
        self.assertIs(
            lifecycle.get(accepted.request_id).state,  # type: ignore[union-attr]
            RequestState.RESPONSE_READY,
        )
        self.assertEqual(lifecycle.expire(), 0)
        clock.advance(70.0)
        self.assertEqual(lifecycle.expire(), 1)
        record = lifecycle.get(accepted.request_id)
        assert record is not None
        self.assertIs(record.state, RequestState.FAILED)
        self.assertEqual(record.terminal_reason, "ttl expired")

    def test_injected_lifecycle_clock_does_not_expire_registry_ttl(self) -> None:
        registry_clock = ManualClock(value=1000.0)
        registry = ResponseObligationRegistry(
            clock=registry_clock, default_ttl_seconds=DEFAULT_TTL
        )
        # lifecycle 使用完全不同时间域：TTL 判定仍必须由 registry clock 决定。
        lifecycle = HostResponseLifecycle(
            registry=registry, clock=ManualClock(value=1_700_000_000.0)
        )
        accepted = lifecycle.accept(
            make_event(),
            run_id="run-1",
            channel=RecordingChannel(),
            request_id="req-1",
            ttl_seconds=60.0,
        )
        lifecycle.record_skill_result(skill_result())
        self.assertEqual(lifecycle.expire(), 0)
        self.assertIs(
            lifecycle.get(accepted.request_id).state,  # type: ignore[union-attr]
            RequestState.RESPONSE_READY,
        )
        registry_clock.advance(70.0)
        self.assertEqual(lifecycle.expire(), 1)


class DeliveryBoundaryCopyTests(LifecycleTestBase):
    """投递适配器与 replay 不得改写 Host 权威内容。"""

    def test_channel_mutation_cannot_corrupt_authoritative_or_replay(self) -> None:
        channel = MutatingChannel()
        accepted = self.accept(channel=channel)
        self.lifecycle.record_skill_result(skill_result(body={"ok": True}))
        result = self.lifecycle.deliver(accepted.request_id)
        self.assertIs(result.disposition, DeliveryDisposition.DELIVERED)
        self.assertTrue(
            any("hijacked" in response.body for response in channel.responses)
        )
        record = self.lifecycle.get(accepted.request_id)
        assert record is not None
        assert record.response is not None
        self.assertEqual(record.response.body, {"ok": True})

        replay = self.lifecycle.replay(accepted.request_id, channel=self.channel_b)
        self.assertIs(replay.disposition, DeliveryDisposition.DELIVERED)
        self.assertEqual(self.channel_b.responses[0].body, {"ok": True})
        self.assertIsNot(self.channel_b.responses[0].body, record.response.body)


class FlakyMapping(Mapping[str, Any]):
    """第二次遍历才抛异常的 Mapping，用于验证模型门禁 fail-closed。"""

    def __init__(self) -> None:
        self.calls = 0

    def __getitem__(self, key: str) -> Any:
        raise KeyError(key)

    def __iter__(self):
        self.calls += 1
        if self.calls > 1:
            raise RuntimeError("mapping changed during traversal")
        return iter(("ok",))

    def __len__(self) -> int:
        return 1


class LyingMapping(Mapping[str, Any]):
    """首次遍历暴露 Host 身份、后续遍历隐藏的 Mapping。

    旧实现先做一次 JSON 校验、再做一次 Host 身份扫描；这种 Mapping 会在两次
    遍历之间切换内容从而绕过门禁。单次遍历校验必须在唯一一次遍历中看到
    ``deliveryId`` 并拒绝。
    """

    def __init__(self) -> None:
        self.calls = 0

    def __getitem__(self, key: str) -> Any:
        if key == "deliveryId":
            return "forged-delivery"
        return "ok"

    def __iter__(self):
        self.calls += 1
        if self.calls == 1:
            return iter(("deliveryId", "message"))
        return iter(("message",))

    def __len__(self) -> int:
        return 2


class FailRaceConsistencyTests(unittest.TestCase):
    """fail() 组装失败响应期间被并发 abort 抢占时，终态快照必须一致。"""

    def test_abort_winning_the_fail_race_leaves_no_attached_response(self) -> None:
        from ca_agent_next import host as host_module

        clock = ManualClock()
        registry = ResponseObligationRegistry(
            clock=clock, default_ttl_seconds=DEFAULT_TTL
        )
        lifecycle = HostResponseLifecycle(registry=registry, clock=clock)
        channel = RecordingChannel()
        accepted = lifecycle.accept(
            make_event(), run_id="run-1", channel=channel, request_id="req-1"
        )
        original = host_module._detached_response

        def abort_then_copy(response: Any) -> Any:
            lifecycle.abort(accepted.request_id, reason="concurrent abort")
            return original(response)

        with mock.patch.object(
            host_module, "_detached_response", abort_then_copy
        ):
            with self.assertRaises(HostResponseError) as ctx:
                lifecycle.fail(accepted.request_id)
        self.assertEqual(
            ctx.exception.code, HostResponseErrorCode.REQUEST_TERMINAL
        )
        record = lifecycle.get(accepted.request_id)
        assert record is not None
        self.assertIs(record.state, RequestState.ABORTED)
        self.assertEqual(record.terminal_reason, "concurrent abort")
        self.assertIsNone(record.response)
        self.assertIsNone(record.delivery)
        self.assertEqual(channel.writes, 0)
        self.assertEqual(lifecycle.stats()["activeObligations"], 0)


if __name__ == "__main__":
    unittest.main()