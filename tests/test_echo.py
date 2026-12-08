"""SR-008 SKILL.md-only Echo 垂直切片模块验收：AC-008-01 / AC-008-04。

本文件只验证 Next 本地模块链路，不声明正式 1.6.0 Echo Assurance Bundle、
Deterministic 模式、Compiler Verify、AC-008-05 或系统 EX-17：

- AC-008-01：真实 ``SkillImporter`` → ``SkillCatalog`` → ``SkillResolver``
  绑定 SKILL.md-only Package；同一测试替身 Plugin 暴露 Event、Tool、Delivery
  身份边界；Fake Model 产生 ``echo.guidance`` 后经唯一 ``PluginManager`` 向
  同一 ``plugin_id`` 交付文本。未授权的业务 Tool Action 与 Host system
  Capability Action 都在 ``PluginManager.invoke_tool`` 之前拒绝（IPC=0）。
- AC-008-04：同 ID 同内容重放命中原 Run，模型/选择/Tool/Delivery/新 Run
  计数不增长；同 ID 异内容冲突，无新增 Run；错 correlation、超时与取消后的
  迟到响应都在 Delivery IPC 之前拒绝；旧版本 Artifact 在导入阶段失败且不
  改变已激活 Catalog。

Importer、Catalog、Resolver 均使用真实实现。测试只注入 Resolver 设计要求的
静态 Provider fixture（Schema 资格、when、选择、Run facts、Run ID）、Fake
Model，以及计数器型 Event/Tool/Delivery 测试替身；不 mock 被测链路，不启动
Compiler，不引入第二个 Manager/Registry/IPC。

运行方式::

    PYTHONPATH=<repo>/src <python> -m unittest discover -s tests -p test_echo.py -v
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
try:
    import ca_agent_next  # noqa: F401
except ImportError:  # pragma: no cover - 允许仅设置 src 的调用方式
    sys.path.insert(0, str(REPO_ROOT / "src"))

from ca_agent_next.contracts import ModelProposal, is_json_value  # noqa: E402
from ca_agent_next.host import Host  # noqa: E402
from ca_agent_next.plugins import (  # noqa: E402
    CancelledOutcome,
    DeliveryOutcome,
    DriverProtocol,
    PluginManager,
    ToolOutcome,
    ToolStatus,
    ToolsExtensionDriver,
)
from ca_agent_next.runtime import (  # noqa: E402
    ActionBoundary,
    ActionRejectionCode,
    ActionRequest,
    ActionScope,
    ActionStatus,
)
from ca_agent_next.skills import (  # noqa: E402
    EXECUTION_MODE_LLM_GUIDED,
    SYSTEM_CAPABILITY_RESOURCE_READ,
    EventEnvelope,
    ResolverErrorCode,
    RunFacts,
    SchemaQualification,
    SchemaQualificationKind,
    SelectionDecision,
    SelectionDecisionKind,
    SkillCatalog,
    SkillImportError,
    SkillImportErrorCode,
    SkillImporter,
    SkillResolver,
    WhenEvaluation,
    WhenState,
    derive_available_modes,
)

from examples.echo.skill_only import (  # noqa: E402
    ECHO_ACTION_KIND,
    ECHO_GUIDANCE_KIND,
    EchoCode,
    EchoSkillOnlyVertical,
    EchoStatus,
)

ECHO_GUIDE_ROOT = REPO_ROOT / "examples" / "echo" / "skills" / "echo-guide"
EVENT_TYPE = "echo.request"
PLUGIN_ID = "echo-plugin"
CORRELATION_ID = "correlation-1"
RESPONSE_CHANNEL_ID = "channel-1"
LEGACY_ARTIFACT_API = "connectionagent.io/compiler-artifact/v1alpha5"


# ---------------------------------------------------------------------------
# Counter-based Event / Tool / Delivery test double（同一个 Plugin 身份）
# ---------------------------------------------------------------------------


class _FakeInvocation:
    """Manager 面向 Driver 的最小 Tool 句柄。"""

    def __init__(
        self,
        invocation_id: str,
        callable_id: str,
        outcome: ToolOutcome,
    ) -> None:
        self.invocation_id = invocation_id
        self.callable_id = callable_id
        self._outcome = outcome

    def done(self) -> bool:
        return True

    def wait(self, timeout: float | None = None) -> ToolOutcome:
        return self._outcome


class FakeEchoPlugin(ToolsExtensionDriver):
    """一个 Plugin 身份同时暴露 Event ingress、Tools 与 Event delivery。

    Event ingress 由 ``emit_event`` 计数并产出 ``EventEnvelope``；Tool 与
    Delivery 的派发计数只在真正进入 Driver 时增长，因此可以被用来证明
    Action Boundary 的拒绝发生在 IPC 之前。Echo 只读，没有 mutation 通道；
    ``mutation_dispatches`` 固定为 0。
    """

    def __init__(self) -> None:
        self._state = "CONFIGURED"
        self.start_calls = 0
        self.event_ingress_count = 0
        self.tool_dispatches = 0
        self.ipc_tool_calls = 0
        self.delivery_dispatches = 0
        self.mutation_dispatches = 0
        self.deliveries: list[dict[str, object]] = []
        self.tool_requests: list[dict[str, object]] = []
        self.tool_result = None
        self.cancel_calls = 0

    @property
    def plugin_id(self) -> str:
        return PLUGIN_ID

    @property
    def protocol(self) -> str:
        return DriverProtocol.NATIVE_PLUGIN.value

    @property
    def extensions(self) -> frozenset[str]:
        if self._state != "READY":
            return frozenset()
        return frozenset({"event.ingress", "tools", "event.delivery"})

    @property
    def state(self) -> str:
        return self._state

    @property
    def pending_count(self) -> int:
        return 0

    def start(self) -> None:
        self.start_calls += 1
        self._state = "READY"

    def close(self) -> None:
        self._state = "STOPPED"

    def emit_event(
        self,
        *,
        event_id: str = "event-1",
        correlation_id: str = CORRELATION_ID,
        payload: dict[str, object] | None = None,
        event_type: str = EVENT_TYPE,
    ) -> EventEnvelope:
        """测试替身的 Event ingress 边界；每次调用代表一次入站投递。"""
        self.event_ingress_count += 1
        return EventEnvelope(
            protocol_identity="echo-plugin/event-ingress/v1",
            correlation_id=correlation_id,
            event_id=event_id,
            event_type=event_type,
            payload={"text": "hello"} if payload is None else dict(payload),
            business_metadata={"source": "fake-echo-plugin"},
        )

    def invoke_tool_async(
        self,
        callable_id: str,
        arguments,
        *,
        invocation_id: str,
        timeout: float,
    ):
        self.ipc_tool_calls += 1
        self.tool_dispatches += 1
        self.tool_requests.append(
            {
                "callableId": callable_id,
                "arguments": dict(arguments),
                "invocationId": invocation_id,
            }
        )
        result = (
            {"echo": dict(arguments)}
            if self.tool_result is None
            else self.tool_result
        )
        outcome = ToolOutcome(
            invocation_id=invocation_id,
            callable_id=callable_id,
            status=ToolStatus.RESULT,
            result=result,
        )
        return _FakeInvocation(invocation_id, callable_id, outcome)

    def dispatch_delivery(
        self,
        *,
        delivery_id: str,
        response_obligation_id: str,
        response_channel_id: str,
        event_type: str,
        body,
        status_code: int,
        headers,
        timeout: float,
    ) -> DeliveryOutcome:
        self.delivery_dispatches += 1
        self.deliveries.append(
            {
                "deliveryId": delivery_id,
                "responseObligationId": response_obligation_id,
                "responseChannelId": response_channel_id,
                "eventType": event_type,
                "body": body,
                "statusCode": status_code,
                "headers": dict(headers),
            }
        )
        return DeliveryOutcome(
            delivery_id=delivery_id,
            response_obligation_id=response_obligation_id,
            status="delivered",
            status_code=status_code,
        )

    def cancel_operation(
        self, invocation_id: str, *, reason: str, timeout: float
    ) -> CancelledOutcome:
        self.cancel_calls += 1
        return CancelledOutcome(
            target_operation_id=invocation_id,
            disposition="cancelled",
            cancel_message_id="fake-cancel",
            correlation_id=CORRELATION_ID,
        )


# ---------------------------------------------------------------------------
# Fake Model 与 Resolver Provider fixtures
# ---------------------------------------------------------------------------


class FakeEchoModel:
    """按队列返回 ModelProposal，并记录调用次数与完整请求。

    ``before_propose`` 在每次调用时先执行，用于在模型响应中途模拟 Host
    超时/取消（AC-008-04 的迟到响应）。队列耗尽视为意外模型调用。
    """

    def __init__(self) -> None:
        self.calls = 0
        self.requests = []
        self.responses: list[ModelProposal] = []
        self.before_propose = None

    def respond(self, kind: str, payload: dict[str, object]) -> None:
        self.responses.append(ModelProposal(kind=kind, payload=dict(payload)))

    @property
    def pending_responses(self) -> int:
        return len(self.responses)

    def propose(self, request):
        self.calls += 1
        self.requests.append(request)
        if self.before_propose is not None:
            self.before_propose(request)
        if not self.responses:
            raise AssertionError("model was called without a queued response")
        return self.responses.pop(0)


class _SchemaQualifier:
    """静态 Request Schema fixture：SKILL.md-only 包未声明 Request Schema。"""

    def __init__(self) -> None:
        self.calls = 0

    def qualify(self, candidate, event) -> SchemaQualification:
        self.calls += 1
        return SchemaQualification(SchemaQualificationKind.NOT_DECLARED)


class _WhenEvaluator:
    """静态 when fixture：SKILL.md-only 包没有 Contract，when 状态为 absent。"""

    def __init__(self) -> None:
        self.calls = 0

    def evaluate(self, candidate, event) -> WhenEvaluation:
        self.calls += 1
        return WhenEvaluation(WhenState.ABSENT)


class _Selector:
    """只允许一次精确选择；重复调用是测试失败，而不是静默复用。"""

    def __init__(self, skill_id: str) -> None:
        self.skill_id = skill_id
        self.calls = 0

    def select(self, request) -> SelectionDecision:
        self.calls += 1
        if self.calls > 1:
            raise AssertionError("resolver performed an unexpected second selection")
        return SelectionDecision(
            SelectionDecisionKind.SKILL,
            skill_id=self.skill_id,
        )


class _RunFacts:
    """固定 Run 初始位置事实；``bind`` 次数用于证明重放/冲突不重新绑定。"""

    def __init__(self) -> None:
        self.calls = 0

    def bind(self, event, candidate, catalog_generation) -> RunFacts:
        self.calls += 1
        return RunFacts(
            artifact_ref="echo://skill-only/echo-guide",
            node_position="node-guide",
        )


class _RunIds:
    """确定性 Run ID 源；``calls`` 是“新增 Run”的权威计数。"""

    def __init__(self) -> None:
        self.calls = 0

    def new_run_id(self) -> str:
        self.calls += 1
        return f"run-{self.calls}"


# ---------------------------------------------------------------------------
# 真实 Importer/Catalog/Resolver 组合根
# ---------------------------------------------------------------------------


class _EchoHarness:
    """真实 Skill 链路 + 唯一 PluginManager + 计数器替身。"""

    def __init__(
        self,
        case: unittest.TestCase,
        *,
        host_factory=None,
        defer_response: bool = False,
    ) -> None:
        self.case = case
        self.candidate = SkillImporter.import_package(ECHO_GUIDE_ROOT)
        self.catalog = SkillCatalog()
        self.generation = self.catalog.activate([self.candidate])
        self.schema_qualifier = _SchemaQualifier()
        self.when_evaluator = _WhenEvaluator()
        self.selector = _Selector(self.candidate.skill_id)
        self.run_facts = _RunFacts()
        self.run_ids = _RunIds()
        self.resolver = SkillResolver(
            self.catalog,
            schema_qualifier=self.schema_qualifier,
            when_evaluator=self.when_evaluator,
            selection_model=self.selector,
            run_facts=self.run_facts,
            run_ids=self.run_ids,
        )
        self.model = FakeEchoModel()
        self.plugin = FakeEchoPlugin()
        self.manager = PluginManager(None)
        self.manager.register_driver(self.plugin)
        case.addCleanup(self.manager.shutdown_all)
        self.vertical = EchoSkillOnlyVertical(
            resolver=self.resolver,
            model=self.model,
            plugin_manager=self.manager,
            plugin_id=PLUGIN_ID,
            event_type=EVENT_TYPE,
            host_factory=host_factory,
            defer_response=defer_response,
        )

    def event(
        self,
        *,
        event_id: str = "event-1",
        correlation_id: str = CORRELATION_ID,
        payload: dict[str, object] | None = None,
        event_type: str = EVENT_TYPE,
    ) -> EventEnvelope:
        return self.plugin.emit_event(
            event_id=event_id,
            correlation_id=correlation_id,
            payload=payload,
            event_type=event_type,
        )

    def handle(self, event: EventEnvelope, *, channel: str = RESPONSE_CHANNEL_ID):
        return self.vertical.handle_event(event, response_channel_id=channel)

    def guidance(self, text: str = "hello") -> None:
        self.model.respond(ECHO_GUIDANCE_KIND, {"text": text})

    def action(
        self,
        capability_id: str = "echo.write",
        arguments: dict[str, object] | None = None,
    ) -> None:
        self.model.respond(
            ECHO_ACTION_KIND,
            {
                "capabilityId": capability_id,
                "arguments": {"text": "hello"} if arguments is None else arguments,
            },
        )

    def assert_counters(
        self,
        *,
        events: int = 0,
        selections: int = 0,
        model_calls: int = 0,
        tool_dispatches: int = 0,
        ipc_calls: int = 0,
        deliveries: int = 0,
        runs: int = 0,
        mutation_dispatches: int = 0,
        run_fact_binds: int = 0,
    ) -> None:
        case = self.case
        case.assertEqual(self.plugin.event_ingress_count, events, "event ingress")
        case.assertEqual(self.selector.calls, selections, "skill selection")
        case.assertEqual(self.model.calls, model_calls, "model calls")
        case.assertEqual(self.plugin.tool_dispatches, tool_dispatches, "tool dispatch")
        case.assertEqual(self.plugin.ipc_tool_calls, ipc_calls, "tool IPC")
        case.assertEqual(self.plugin.delivery_dispatches, deliveries, "delivery")
        case.assertEqual(self.run_ids.calls, runs, "new runs")
        case.assertEqual(
            self.plugin.mutation_dispatches,
            mutation_dispatches,
            "mutation dispatches",
        )
        case.assertEqual(self.run_facts.calls, run_fact_binds, "run fact binds")


# ---------------------------------------------------------------------------
# AC-008-01：Event → Skill → Run → 文本 Delivery；未授权 Tool 拒绝
# ---------------------------------------------------------------------------


class SkillOnlyEchoPositiveTests(unittest.TestCase):
    """AC-008-01 正例：真实导入/选择/Run 与同一 Plugin 的文本 Delivery。"""

    def setUp(self) -> None:
        self.harness = _EchoHarness(self)

    def test_real_importer_catalog_and_resolver_bind_skill_md_only_package(self) -> None:
        candidate = self.harness.candidate
        self.assertEqual(candidate.skill_id, "echo-guide")
        self.assertFalse(candidate.has_assurance)
        self.assertEqual(candidate.scripts, ())
        self.assertEqual(
            candidate.exposed_system_capabilities,
            (SYSTEM_CAPABILITY_RESOURCE_READ,),
        )
        self.assertEqual(
            derive_available_modes(candidate),
            (EXECUTION_MODE_LLM_GUIDED,),
        )
        self.assertEqual(self.harness.catalog.generation, 1)
        self.assertEqual(self.harness.catalog.skill_ids(), ("echo-guide",))
        resident = self.harness.catalog.current.get("echo-guide")
        self.assertEqual(resident.skill_id, candidate.skill_id)
        self.assertEqual(resident.skill_md, candidate.skill_md)
        self.assertEqual(resident.snapshot.paths, candidate.snapshot.paths)
        self.assertFalse(resident.has_assurance)
        self.harness.assert_counters()
        self.assertEqual(self.harness.model.pending_responses, 0)

    def test_event_binds_skill_run_and_delivers_text_to_same_plugin(self) -> None:
        self.harness.guidance("hello")
        event = self.harness.event()
        outcome = self.harness.handle(event)

        self.assertEqual(outcome.status, EchoStatus.DELIVERED)
        self.assertEqual(outcome.code, EchoCode.TEXT_DELIVERED)
        self.assertEqual(outcome.run_id, "run-1")
        self.assertEqual(outcome.skill_id, "echo-guide")
        self.assertEqual(outcome.text, "hello")
        self.assertFalse(outcome.replayed)
        self.assertIsNotNone(outcome.delivery)
        assert outcome.delivery is not None
        self.assertEqual(outcome.delivery.status, "delivered")
        self.assertEqual(
            outcome.delivery.response_obligation_id, "obl:run-1"
        )

        # 同一个 Plugin 身份暴露 Event/Tool/Delivery；唯一 Manager 注册它。
        self.assertEqual(
            self.harness.manager.extensions(PLUGIN_ID),
            frozenset({"event.ingress", "tools", "event.delivery"}),
        )
        self.assertEqual(self.harness.vertical.plugin_id, PLUGIN_ID)

        # 文本响应只经同一 Plugin 的 Delivery 边界，body 是精确 JSON object。
        self.assertEqual(self.harness.plugin.delivery_dispatches, 1)
        record = self.harness.plugin.deliveries[0]
        self.assertEqual(record["responseObligationId"], "obl:run-1")
        self.assertEqual(record["responseChannelId"], RESPONSE_CHANNEL_ID)
        self.assertEqual(record["eventType"], EVENT_TYPE)
        self.assertEqual(record["body"], {"text": "hello"})
        self.assertTrue(is_json_value(record["body"]))
        self.assertEqual(
            json.loads(json.dumps(record["body"], allow_nan=False)),
            {"text": "hello"},
        )
        self.assertEqual(record["statusCode"], 200)

        # 模型只被调用一次，且 Run/Event 身份与 Resolver 绑定一致。
        self.assertEqual(len(self.harness.model.requests), 1)
        request = self.harness.model.requests[0]
        self.assertEqual(request.run.run_id, outcome.run_id)
        self.assertEqual(request.event.event_id, event.event_id)
        self.assertEqual(request.event.event_type, EVENT_TYPE)
        self.assertEqual(request.event.response_channel_id, RESPONSE_CHANNEL_ID)
        self.assertEqual(request.event.payload, {"text": "hello"})
        self.assertEqual(self.harness.model.pending_responses, 0)

        # 文本路径不派发 Tool，也不产生 mutation。
        self.harness.assert_counters(
            events=1,
            selections=1,
            model_calls=1,
            deliveries=1,
            runs=1,
            run_fact_binds=1,
        )
        self.assertEqual(self.harness.plugin.tool_requests, [])
        self.assertTrue(self.harness.resolver.get_run("run-1").ended)
        self.assertEqual(self.harness.resolver.get_run("run-1").revision, 1)


class UnauthorizedActionTests(unittest.TestCase):
    """AC-008-01 反例：未授权 Tool Action 必须在 Plugin IPC 之前拒绝。"""

    def setUp(self) -> None:
        self.harness = _EchoHarness(self)

    def test_business_tool_action_is_rejected_before_ipc(self) -> None:
        self.harness.action("echo.write")
        outcome = self.harness.handle(self.harness.event())

        self.assertEqual(outcome.status, EchoStatus.REJECTED)
        self.assertEqual(outcome.code, "CAPABILITY_OUT_OF_SCOPE")
        self.assertEqual(outcome.run_id, "run-1")
        self.assertEqual(outcome.skill_id, "echo-guide")
        self.assertIsNotNone(outcome.action)
        assert outcome.action is not None
        self.assertEqual(outcome.action.status, "rejected")
        self.assertEqual(outcome.action.code, "CAPABILITY_OUT_OF_SCOPE")
        self.assertIsNone(outcome.action.invocation_id)
        self.assertIsNone(outcome.action.observation)
        self.assertIsNone(outcome.delivery)
        self.harness.assert_counters(
            events=1,
            selections=1,
            model_calls=1,
            runs=1,
            run_fact_binds=1,
        )
        self.assertEqual(self.harness.plugin.tool_requests, [])
        self.assertEqual(self.harness.plugin.deliveries, [])
        self.assertEqual(self.harness.plugin.mutation_dispatches, 0)

    def test_host_system_capability_action_is_not_routed_to_tool_ipc(self) -> None:
        self.harness.action(SYSTEM_CAPABILITY_RESOURCE_READ)
        outcome = self.harness.handle(self.harness.event())

        self.assertEqual(outcome.status, EchoStatus.REJECTED)
        self.assertEqual(outcome.code, "SYSTEM_CAPABILITY_NOT_ROUTED")
        assert outcome.action is not None
        self.assertIsNone(outcome.action.invocation_id)
        self.harness.assert_counters(
            events=1,
            selections=1,
            model_calls=1,
            runs=1,
            run_fact_binds=1,
        )
        self.assertEqual(self.harness.plugin.tool_requests, [])

    def test_unknown_proposal_is_rejected_without_tool_or_delivery(self) -> None:
        self.harness.model.respond("echo.mutation", {"text": "hello"})
        outcome = self.harness.handle(self.harness.event())

        self.assertEqual(outcome.status, EchoStatus.REJECTED)
        self.assertEqual(outcome.code, EchoCode.MODEL_PROPOSAL_UNSUPPORTED)
        self.assertIsNone(outcome.action)
        self.assertIsNone(outcome.delivery)
        self.harness.assert_counters(
            events=1,
            selections=1,
            model_calls=1,
            runs=1,
            run_fact_binds=1,
        )

    def test_malformed_guidance_is_rejected_without_delivery(self) -> None:
        self.harness.guidance(" \t ")
        outcome = self.harness.handle(self.harness.event())

        self.assertEqual(outcome.status, EchoStatus.REJECTED)
        self.assertEqual(outcome.code, EchoCode.MODEL_PROPOSAL_INVALID)
        self.assertIsNone(outcome.text)
        self.assertIsNone(outcome.delivery)
        self.harness.assert_counters(
            events=1,
            selections=1,
            model_calls=1,
            runs=1,
            run_fact_binds=1,
        )

    def test_non_echo_event_type_is_rejected_before_selection_or_model(self) -> None:
        outcome = self.harness.handle(self.harness.event(event_type="echo.other"))

        self.assertEqual(outcome.status, EchoStatus.REJECTED)
        self.assertEqual(outcome.code, EchoCode.EVENT_TYPE_MISMATCH)
        self.harness.assert_counters(events=1)


# ---------------------------------------------------------------------------
# AC-008-01 支撑契约：Action Boundary 的本地授权/序列化行为
# ---------------------------------------------------------------------------


class ActionBoundaryContractTests(unittest.TestCase):
    """AC-008-01 Tool 身份边界的本地最小契约。

    该测试使用合成的 ActionScope 显式授权一个本地 Capability，只为证明该
    切片的 Action Boundary 在“已授权”时确实经唯一 Manager 派发一次，并对
    非 JSON Observation fail-closed。它**不是** Echo 发布包的 Binding，不涉及
    Assurance Artifact / Compiler / Deterministic 模式，也不构成 AC-008-02 /
    AC-008-03 的证据；SKILL.md-only 垂直路径的授权 Scope 恒为空。
    """

    def setUp(self) -> None:
        self.harness = _EchoHarness(self)
        self.boundary = ActionBoundary(
            self.harness.manager,
            plugin_id=PLUGIN_ID,
            capability_bindings={"echo.read": "echo.read.callable"},
        )
        self.scope = ActionScope(
            run_id="boundary-run",
            skill_id="echo-guide",
            catalog_generation=self.harness.generation.generation,
            business_capabilities=frozenset({"echo.read"}),
            system_capabilities=frozenset(),
            capability_effects={"echo.read": "READ"},
        )

    def _request(self, *, invocation_id: str | None = None) -> ActionRequest:
        return ActionRequest(
            run_id="boundary-run",
            catalog_generation=self.harness.generation.generation,
            skill_id="echo-guide",
            capability_id="echo.read",
            effect="READ",
            arguments={"text": "hello"},
            correlation_id=CORRELATION_ID,
            invocation_id=invocation_id,
        )

    def test_authorized_local_scope_dispatches_once_and_returns_observation(self) -> None:
        outcome = self.boundary.dispatch(self._request(), self.scope)

        self.assertEqual(outcome.status, ActionStatus.OBSERVATION)
        self.assertEqual(outcome.code, ActionRejectionCode.OBSERVED)
        self.assertEqual(outcome.capability_id, "echo.read")
        self.assertEqual(outcome.observation, {"echo": {"text": "hello"}})
        self.assertIsNotNone(outcome.invocation_id)
        self.assertEqual(self.harness.plugin.tool_dispatches, 1)
        self.assertEqual(self.harness.plugin.ipc_tool_calls, 1)
        self.assertEqual(self.harness.plugin.mutation_dispatches, 0)
        self.assertEqual(
            self.harness.plugin.tool_requests[0]["callableId"],
            "echo.read.callable",
        )

    def test_non_json_observation_fails_closed(self) -> None:
        self.harness.plugin.tool_result = {"bad": object()}
        outcome = self.boundary.dispatch(self._request(), self.scope)

        self.assertEqual(outcome.status, ActionStatus.FAILED)
        self.assertEqual(outcome.code, ActionRejectionCode.PROVIDER_FAILED)
        self.assertIsNone(outcome.observation)
        self.assertIsNotNone(outcome.invocation_id)
        self.assertEqual(self.harness.plugin.tool_dispatches, 1)
        self.assertEqual(self.harness.plugin.ipc_tool_calls, 1)

    def test_original_invocation_id_reaches_the_plugin_invocation(self) -> None:
        """F4: the Journal's original id is the IPC invocation identity."""
        outcome = self.boundary.dispatch(
            self._request(invocation_id="orig-journaled-1"), self.scope
        )

        self.assertEqual(outcome.status, ActionStatus.OBSERVATION)
        self.assertEqual("orig-journaled-1", outcome.invocation_id)
        self.assertEqual(
            "orig-journaled-1",
            self.harness.plugin.tool_requests[0]["invocationId"],
        )


# ---------------------------------------------------------------------------
# AC-008-04：重放、冲突、错 correlation、超时/取消与旧 Artifact
# ---------------------------------------------------------------------------


class ReplayAndConflictTests(unittest.TestCase):
    """AC-008-04 正反例：内容身份、原 Run 复用与零重复派发。"""

    def setUp(self) -> None:
        self.harness = _EchoHarness(self)

    def test_same_id_same_content_replays_original_run_without_redispatch(self) -> None:
        self.harness.guidance("hello")
        first = self.harness.handle(self.harness.event())
        self.assertEqual(first.status, EchoStatus.DELIVERED)
        self.assertFalse(first.replayed)

        second = self.harness.handle(self.harness.event())

        self.assertTrue(second.replayed)
        self.assertEqual(second.status, EchoStatus.DELIVERED)
        self.assertEqual(second.code, EchoCode.TEXT_DELIVERED)
        self.assertEqual(second.run_id, first.run_id)
        self.assertEqual(second.skill_id, first.skill_id)
        self.assertEqual(second.text, first.text)
        assert first.delivery is not None and second.delivery is not None
        self.assertEqual(
            second.delivery.delivery_id,
            first.delivery.delivery_id,
        )
        self.assertEqual(second.delivery.response_obligation_id, "obl:run-1")
        self.assertEqual(self.harness.plugin.delivery_dispatches, 1)
        self.harness.assert_counters(
            events=2,
            selections=1,
            model_calls=1,
            deliveries=1,
            runs=1,
            run_fact_binds=1,
        )
        self.assertEqual(self.harness.model.pending_responses, 0)

    def test_replay_of_rejected_action_does_not_call_model_or_tool_again(self) -> None:
        self.harness.action("echo.write")
        first = self.harness.handle(self.harness.event())
        self.assertEqual(first.status, EchoStatus.REJECTED)
        self.assertEqual(first.code, "CAPABILITY_OUT_OF_SCOPE")

        second = self.harness.handle(self.harness.event())

        self.assertTrue(second.replayed)
        self.assertEqual(second.run_id, first.run_id)
        self.assertEqual(second.code, "CAPABILITY_OUT_OF_SCOPE")
        assert second.action is not None
        self.assertIsNone(second.action.invocation_id)
        self.harness.assert_counters(
            events=2,
            selections=1,
            model_calls=1,
            deliveries=0,
            runs=1,
            run_fact_binds=1,
        )
        self.assertEqual(self.harness.plugin.tool_requests, [])

    def test_same_id_different_content_conflicts_without_new_run(self) -> None:
        self.harness.guidance("hello")
        first = self.harness.handle(self.harness.event())
        self.assertEqual(first.status, EchoStatus.DELIVERED)

        conflict = self.harness.handle(
            self.harness.event(payload={"text": "different"})
        )

        self.assertEqual(conflict.status, EchoStatus.REJECTED)
        self.assertEqual(
            conflict.code, ResolverErrorCode.EVENT_IDENTITY_CONFLICT
        )
        self.assertIsNone(conflict.run_id)
        self.assertIsNone(conflict.skill_id)
        self.assertIsNone(conflict.delivery)
        self.harness.assert_counters(
            events=2,
            selections=1,
            model_calls=1,
            deliveries=1,
            runs=1,
            run_fact_binds=1,
        )

        # 冲突不覆盖首次记录；原内容重放仍返回原 Run 与原 Delivery。
        original_again = self.harness.handle(self.harness.event())
        self.assertTrue(original_again.replayed)
        self.assertEqual(original_again.run_id, first.run_id)
        assert (
            first.delivery is not None and original_again.delivery is not None
        )
        self.assertEqual(
            original_again.delivery.delivery_id,
            first.delivery.delivery_id,
        )
        self.harness.assert_counters(
            events=3,
            selections=1,
            model_calls=1,
            deliveries=1,
            runs=1,
            run_fact_binds=1,
        )


class LateResponseAndCorrelationTests(unittest.TestCase):
    """AC-008-04 反例：错 correlation、超时与取消后的迟到响应不交付。"""

    def setUp(self) -> None:
        self.harness = _EchoHarness(self)

    def test_wrong_correlation_is_rejected_before_delivery_ipc(self) -> None:
        self.harness.action("echo.write")
        outcome = self.harness.handle(self.harness.event())
        self.assertEqual(outcome.status, EchoStatus.REJECTED)
        assert outcome.run_id is not None

        for label, correlation_id, channel in (
            ("wrong-correlation", "other-correlation", RESPONSE_CHANNEL_ID),
            ("wrong-channel", CORRELATION_ID, "other-channel"),
        ):
            with self.subTest(label=label):
                attempt = self.harness.vertical.deliver(
                    outcome.run_id,
                    {"text": "hello"},
                    correlation_id=correlation_id,
                    response_channel_id=channel,
                )
                self.assertFalse(attempt.delivered)
                self.assertEqual(
                    attempt.code, EchoCode.RESPONSE_CORRELATION_MISMATCH
                )
                self.assertIsNone(attempt.delivery)

        self.harness.assert_counters(
            events=1,
            selections=1,
            model_calls=1,
            deliveries=0,
            runs=1,
            run_fact_binds=1,
        )
        self.assertEqual(self.harness.plugin.deliveries, [])

    def test_late_response_after_timeout_is_rejected_before_delivery(self) -> None:
        self.harness.model.before_propose = (
            lambda request: self.harness.vertical.time_out(request.run.run_id)
        )
        self.harness.guidance("late")
        outcome = self.harness.handle(self.harness.event())
        self.assertEqual(outcome.status, EchoStatus.REJECTED)
        self.assertEqual(outcome.code, EchoCode.RESPONSE_TIMED_OUT)
        assert outcome.run_id is not None

        attempt = self.harness.vertical.deliver(
            outcome.run_id,
            {"text": "late"},
            correlation_id=CORRELATION_ID,
            response_channel_id=RESPONSE_CHANNEL_ID,
        )
        self.assertFalse(attempt.delivered)
        self.assertEqual(attempt.code, EchoCode.RESPONSE_LATE_AFTER_TIMEOUT)
        self.assertIsNone(attempt.delivery)
        self.harness.assert_counters(
            events=1,
            selections=1,
            model_calls=1,
            deliveries=0,
            runs=1,
            run_fact_binds=1,
        )
        self.assertEqual(self.harness.plugin.deliveries, [])

    def test_late_response_after_cancel_is_rejected_before_delivery(self) -> None:
        self.harness.model.before_propose = (
            lambda request: self.harness.vertical.cancel(request.run.run_id)
        )
        self.harness.guidance("late")
        outcome = self.harness.handle(self.harness.event())
        self.assertEqual(outcome.status, EchoStatus.REJECTED)
        self.assertEqual(outcome.code, EchoCode.RESPONSE_CANCELLED)
        assert outcome.run_id is not None

        attempt = self.harness.vertical.deliver(
            outcome.run_id,
            {"text": "late"},
            correlation_id=CORRELATION_ID,
            response_channel_id=RESPONSE_CHANNEL_ID,
        )
        self.assertFalse(attempt.delivered)
        self.assertEqual(attempt.code, EchoCode.RESPONSE_LATE_AFTER_CANCEL)
        self.assertIsNone(attempt.delivery)
        self.harness.assert_counters(
            events=1,
            selections=1,
            model_calls=1,
            deliveries=0,
            runs=1,
            run_fact_binds=1,
        )
        self.assertEqual(self.harness.plugin.deliveries, [])


# ---------------------------------------------------------------------------
# F01 Host 注入与显式响应阶段（真实 Host E2E 的模块前置）
# ---------------------------------------------------------------------------


class RealHostInjectionTests(unittest.TestCase):
    """F01 ``Host`` 是唯一执行入口；Run 身份来自 Resolver。

    这些用例仍使用进程内 Event/Tool/Delivery 替身，只验证组合语义；真实
    Go Plugin 子进程的 Host E2E 在 ``tests/test_echo_host.py``。
    """

    def test_f01_host_executes_once_with_resolver_run_identity(self) -> None:
        hosts = []

        def factory(run_id: str):
            host = Host(self.harness.model, run_id_factory=lambda: run_id)
            hosts.append((run_id, host))
            return host

        self.harness = _EchoHarness(self, host_factory=factory)
        self.harness.guidance("hello")
        outcome = self.harness.handle(self.harness.event())

        self.assertEqual(outcome.status, EchoStatus.DELIVERED)
        self.assertEqual(outcome.code, EchoCode.TEXT_DELIVERED)
        self.assertEqual(len(hosts), 1)
        host_run_id, host = hosts[0]
        self.assertEqual(host_run_id, "run-1")
        self.assertIs(type(host), Host)
        self.assertIsNotNone(outcome.proposal)
        assert outcome.proposal is not None
        self.assertEqual(outcome.proposal.kind, ECHO_GUIDANCE_KIND)
        self.assertEqual(self.harness.model.requests[0].run.run_id, "run-1")
        self.harness.assert_counters(
            events=1,
            selections=1,
            model_calls=1,
            deliveries=1,
            runs=1,
            run_fact_binds=1,
        )

    def test_host_run_identity_divergence_is_rejected_without_delivery(self) -> None:
        def factory(run_id: str):
            # 故意让 Host 使用另一个 Run ID：组合根必须以身份不一致失败。
            return Host(
                self.harness.model,
                run_id_factory=lambda: f"{run_id}-divergent",
            )

        self.harness = _EchoHarness(self, host_factory=factory)
        self.harness.guidance("hello")
        outcome = self.harness.handle(self.harness.event())

        self.assertEqual(outcome.status, EchoStatus.REJECTED)
        self.assertEqual(outcome.code, EchoCode.HOST_RESULT_MISMATCH)
        self.assertEqual(outcome.run_id, "run-1")
        self.assertIsNone(outcome.delivery)
        self.harness.assert_counters(
            events=1,
            selections=1,
            model_calls=1,
            deliveries=0,
            runs=1,
            run_fact_binds=1,
        )
        self.assertEqual(self.harness.plugin.deliveries, [])

    def test_non_host_factory_result_is_rejected_without_model_call(self) -> None:
        def factory(run_id: str):
            return object()

        self.harness = _EchoHarness(self, host_factory=factory)
        self.harness.guidance("hello")
        outcome = self.harness.handle(self.harness.event())

        self.assertEqual(outcome.status, EchoStatus.REJECTED)
        self.assertEqual(outcome.code, EchoCode.HOST_RESULT_MISMATCH)
        self.assertIsNone(outcome.proposal)
        self.harness.assert_counters(
            events=1,
            selections=1,
            model_calls=0,
            deliveries=0,
            runs=1,
            run_fact_binds=1,
        )


class DeferredResponseTests(unittest.TestCase):
    """真实 Host 启动器的两阶段响应：执行结果与 Delivery 分离。"""

    def setUp(self) -> None:
        def factory(run_id: str):
            return Host(self.harness.model, run_id_factory=lambda: run_id)

        self.harness = _EchoHarness(
            self,
            host_factory=factory,
            defer_response=True,
        )

    def test_result_ready_requires_explicit_delivery_and_replay_keeps_terminal(self) -> None:
        self.harness.guidance("hello")
        outcome = self.harness.handle(self.harness.event())

        self.assertEqual(outcome.status, EchoStatus.RESULT_READY)
        self.assertEqual(outcome.code, EchoCode.RESULT_READY)
        self.assertEqual(outcome.text, "hello")
        self.assertIsNone(outcome.delivery)
        self.harness.assert_counters(
            events=1,
            selections=1,
            model_calls=1,
            deliveries=0,
            runs=1,
            run_fact_binds=1,
        )

        # 错 correlation 在 Delivery IPC 之前拒绝，仍不派发。
        assert outcome.run_id is not None
        wrong = self.harness.vertical.deliver(
            outcome.run_id,
            {"text": "hello"},
            correlation_id="other-correlation",
            response_channel_id=RESPONSE_CHANNEL_ID,
        )
        self.assertFalse(wrong.delivered)
        self.assertEqual(wrong.code, EchoCode.RESPONSE_CORRELATION_MISMATCH)
        self.assertEqual(self.harness.plugin.deliveries, [])

        delivered = self.harness.vertical.deliver(
            outcome.run_id,
            {"text": "hello"},
            correlation_id=CORRELATION_ID,
            response_channel_id=RESPONSE_CHANNEL_ID,
        )
        self.assertTrue(delivered.delivered)
        self.assertEqual(self.harness.plugin.delivery_dispatches, 1)

        # 同 Event 重放：复用原 Run/原 Delivery，不重新选择/调用模型/派发。
        replay = self.harness.handle(self.harness.event())
        self.assertTrue(replay.replayed)
        self.assertEqual(replay.status, EchoStatus.DELIVERED)
        self.assertEqual(replay.code, EchoCode.TEXT_DELIVERED)
        self.assertEqual(replay.run_id, outcome.run_id)
        self.assertIsNotNone(replay.delivery)
        assert replay.delivery is not None and delivered.delivery is not None
        self.assertEqual(
            replay.delivery.delivery_id,
            delivered.delivery.delivery_id,
        )
        self.harness.assert_counters(
            events=2,
            selections=1,
            model_calls=1,
            deliveries=1,
            runs=1,
            run_fact_binds=1,
        )


class LegacyArtifactImportTests(unittest.TestCase):
    """AC-008-04：旧版本 Artifact/旧 Bundle 在导入阶段 fail-closed。"""

    def _legacy_package(
        self,
        name: str,
        files: dict[str, str],
    ) -> Path:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name) / name
        root.mkdir()
        skill_md = (
            "---\n"
            f"name: {name}\n"
            "description: Legacy artifact fixture for SR-008.\n"
            "---\n"
            "# Legacy artifact fixture\n"
        )
        (root / "SKILL.md").write_bytes(skill_md.encode("utf-8"))
        for relative, content in files.items():
            (root / relative).write_bytes(content.encode("utf-8"))
        return root

    def test_old_artifact_and_legacy_bundle_imports_fail_without_catalog_mutation(
        self,
    ) -> None:
        catalog = SkillCatalog()
        generation = catalog.activate(
            [SkillImporter.import_package(ECHO_GUIDE_ROOT)]
        )
        skill_ids_before = catalog.skill_ids()

        cases = {
            "v1alpha5-manifest": {
                "manifest.json": json.dumps(
                    {
                        "apiVersion": LEGACY_ARTIFACT_API,
                        "languageTarget": "connectionagent.io/v1.6.0",
                        "skillId": "echo-assured",
                    }
                )
            },
            "legacy-bundle-marker": {"bundle.json": "{}\n"},
        }
        for label, files in cases.items():
            with self.subTest(label=label):
                root = self._legacy_package("echo-assured", files)
                with self.assertRaises(SkillImportError) as raised:
                    SkillImporter.import_package(root)
                self.assertEqual(
                    raised.exception.code,
                    SkillImportErrorCode.LEGACY_BUNDLE_UNSUPPORTED,
                )
                self.assertFalse(hasattr(raised.exception, "has_assurance"))
                self.assertFalse(
                    hasattr(raised.exception, "exposed_system_capabilities")
                )
                self.assertEqual(catalog.generation, generation.generation)
                self.assertEqual(catalog.skill_ids(), skill_ids_before)
                self.assertEqual(catalog.skill_ids(), ("echo-guide",))
                self.assertEqual(self._catalog_contains(catalog, "echo-assured"), False)

    @staticmethod
    def _catalog_contains(catalog: SkillCatalog, skill_id: str) -> bool:
        return skill_id in catalog


if __name__ == "__main__":
    unittest.main()
