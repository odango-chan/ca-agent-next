"""SR-006 本仓阶段模块验收：AC-006-01/02/03/04/07（选择链路）。

本文件使用本地静态 fixture 提供 Request Schema 资格、when 三值与模型选择，
用真实临时 Skill Package + ``SkillImporter`` + ``SkillCatalog`` 构造 Catalog，
不 mock 被测 Resolver 逻辑。每个 AC 都有正例、反例与计数型断言：

- AC-006-01：同 ID 同内容只选择一次并复用原 Run；同 ID 异 payload、业务
  元数据或 Artifact 原始字节冲突且零新增 Run；不同逻辑 ID 独立产生新 Run。
- AC-006-02：Request Schema 失配先记录 Skill 诊断并排除，不再进入 when 与
  语义选择；匹配/未声明继续。
- AC-006-03：when=true 唯一进入显式集合；false/error 排除且不回流语义集合。
- AC-006-04：多个 true 只在精确集合内消歧；集合外或空返回明确拒绝。
- AC-006-07：无候选澄清、无 Generic Agent 回退、无 Tool dispatch。

AC-006-05（typed input / 真实 CEL）与本仓阶段无关，仍为 BLOCKED；continuation
（AC-006-06）的验收在后续提交补充。

运行方式::

    PYTHONPATH=src python -m unittest discover -s tests -p test_resolver.py -v
"""

from __future__ import annotations

import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import ca_agent_next.skills.resolver as resolver_module
from ca_agent_next.skills import (
    RESOLUTION_STATUSES,
    RESOLVER_CODES,
    EventArtifact,
    EventEnvelope,
    ResolutionOutcome,
    ResolutionStatus,
    ResolverError,
    ResolverErrorCode,
    ResolverRun,
    RunFacts,
    SchemaQualification,
    SchemaQualificationKind,
    SelectionDecision,
    SelectionDecisionKind,
    SkillCatalog,
    SkillImporter,
    SkillResolver,
    WhenEvaluation,
    WhenState,
    derive_available_modes,
    event_content_digest,
)

DESCRIPTION = "A resolver fixture skill."
BODY = "# Fixture\n\nUse this fixture skill.\n"


# ---------------------------------------------------------------------------
# 真实 Skill Package / Catalog helper
# ---------------------------------------------------------------------------


class _Package:
    """临时目录中的真实 SKILL.md-only Package。"""

    def __init__(self, case: unittest.TestCase, name: str) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        case.addCleanup(self._temporary.cleanup)
        self.root = Path(self._temporary.name) / name
        self.root.mkdir()
        self.name = name

    def import_candidate(
        self,
        *,
        description: str = DESCRIPTION,
        body: str = BODY,
    ):
        skill_md = (
            f"---\nname: {self.name}\ndescription: {description}\n---\n{body}"
        )
        (self.root / "SKILL.md").write_text(skill_md, encoding="utf-8")
        return SkillImporter.import_package(self.root)


def _candidate(
    case: unittest.TestCase,
    name: str,
    *,
    description: str = DESCRIPTION,
    body: str = BODY,
):
    return _Package(case, name).import_candidate(
        description=description, body=body
    )


def _catalog(case: unittest.TestCase, *names: str) -> tuple[SkillCatalog, dict]:
    catalog = SkillCatalog()
    candidates = {
        name: _candidate(case, name) for name in names
    }
    if candidates:
        catalog.activate(list(candidates.values()))
    return catalog, candidates


# ---------------------------------------------------------------------------
# 静态 fixture Provider
# ---------------------------------------------------------------------------


class _SchemaQualifier:
    """按 (skill_id, event_type) 返回预计算 Request Schema 资格。"""

    def __init__(
        self,
        states: dict | None = None,
        *,
        default: SchemaQualification | None = None,
    ) -> None:
        self.states = dict(states or {})
        self.default = default or SchemaQualification(
            SchemaQualificationKind.NOT_DECLARED
        )
        self.calls: list[tuple[str, str]] = []

    def qualify(self, candidate, event):
        self.calls.append((candidate.skill_id, event.event_type))
        value = self.states.get((candidate.skill_id, event.event_type))
        if value is None:
            value = self.states.get(candidate.skill_id)
        return self.default if value is None else value


class _WhenEvaluator:
    """按 (skill_id, event_type) 返回预计算 when 三值。"""

    def __init__(
        self,
        states: dict | None = None,
        *,
        default: str = WhenState.ABSENT,
    ) -> None:
        self.states = dict(states or {})
        self.default = default
        self.calls: list[tuple[str, str]] = []

    def evaluate(self, candidate, event):
        self.calls.append((candidate.skill_id, event.event_type))
        value = self.states.get((candidate.skill_id, event.event_type))
        if value is None:
            value = self.states.get(candidate.skill_id, self.default)
        if isinstance(value, WhenEvaluation):
            return value
        diagnostic = "cel evaluation failed" if value == WhenState.ERROR else None
        return WhenEvaluation(value, diagnostic)


class _Selector:
    """记录请求并按队列返回模型决定；队列耗尽视为意外调用。"""

    def __init__(self, *decisions: SelectionDecision) -> None:
        self.decisions = list(decisions)
        self.requests = []

    def select(self, request):
        self.requests.append(request)
        if not self.decisions:
            raise AssertionError("selection model was called unexpectedly")
        decision = self.decisions.pop(0)
        if isinstance(decision, Exception):
            raise decision
        return decision


class _RunFacts:
    """固定 Run 初始位置事实（Artifact 引用 / Node / Wait）。"""

    def __init__(
        self,
        *,
        artifact_ref: str = "fixture-artifact://resolver/one",
        node_position: str = "node-read",
        wait_position: str | None = "wait-operation",
    ) -> None:
        self.artifact_ref = artifact_ref
        self.node_position = node_position
        self.wait_position = wait_position
        self.calls: list[tuple[str, int]] = []

    def bind(self, event, candidate, catalog_generation):
        self.calls.append((candidate.skill_id, catalog_generation))
        return RunFacts(
            artifact_ref=self.artifact_ref,
            node_position=self.node_position,
            wait_position=self.wait_position,
        )


class _RunIds:
    """确定性 Run ID 源，并暴露调用次数以证明零新增 Run。"""

    def __init__(self, prefix: str = "run") -> None:
        self.prefix = prefix
        self.calls = 0

    def new_run_id(self) -> str:
        self.calls += 1
        return f"{self.prefix}-{self.calls}"


def _skill(skill_id: str) -> SelectionDecision:
    return SelectionDecision(SelectionDecisionKind.SKILL, skill_id=skill_id)


def _abstain() -> SelectionDecision:
    return SelectionDecision(SelectionDecisionKind.ABSTAIN)


def _capability(capability_id: str) -> SelectionDecision:
    return SelectionDecision(
        SelectionDecisionKind.CAPABILITY, capability_id=capability_id
    )


def _rejected_schema(detail: str = "payload does not match request schema"):
    return SchemaQualification(SchemaQualificationKind.REJECTED, detail)


def _event(
    *,
    event_id: str = "event-1",
    event_type: str = "message.received",
    payload: dict | None = None,
    business_metadata: dict | None = None,
    artifacts: tuple[EventArtifact, ...] = (),
    protocol_identity: str = "fixture-plugin/event-ingress/v1",
    correlation_id: str = "correlation-1",
) -> EventEnvelope:
    return EventEnvelope(
        protocol_identity=protocol_identity,
        correlation_id=correlation_id,
        event_id=event_id,
        event_type=event_type,
        payload={"text": "hello"} if payload is None else payload,
        business_metadata=(
            {"tenant": "alpha"} if business_metadata is None else business_metadata
        ),
        artifacts=artifacts,
    )


def _build_resolver(
    catalog: SkillCatalog,
    *,
    schema: _SchemaQualifier | None = None,
    when: _WhenEvaluator | None = None,
    selector: _Selector | None = None,
    facts: _RunFacts | None = None,
    ids: _RunIds | None = None,
) -> tuple[SkillResolver, _SchemaQualifier, _WhenEvaluator, _Selector, _RunFacts, _RunIds]:
    schema = schema or _SchemaQualifier()
    when = when or _WhenEvaluator()
    selector = selector or _Selector()
    facts = facts or _RunFacts()
    ids = ids or _RunIds()
    resolver = SkillResolver(
        catalog,
        schema_qualifier=schema,
        when_evaluator=when,
        selection_model=selector,
        run_facts=facts,
        run_ids=ids,
    )
    return resolver, schema, when, selector, facts, ids


def _diagnostics(outcome: ResolutionOutcome) -> set[tuple[str, str]]:
    return {(item.skill_id, item.code) for item in outcome.diagnostics}


# ---------------------------------------------------------------------------
# AC-006-01：Event 身份与幂等
# ---------------------------------------------------------------------------


class EventIdentityTests(unittest.TestCase):
    def test_ac_006_01_replay_reuses_original_run_and_result(self) -> None:
        catalog, _ = _catalog(self, "skill-a")
        resolver, schema, when, selector, facts, ids = _build_resolver(
            catalog, selector=_Selector(_skill("skill-a"))
        )
        event = _event(
            artifacts=(
                EventArtifact("transcript", "text/plain", b"hello bytes"),
                EventArtifact("audio", "audio/ogg", b"voice bytes"),
            )
        )

        first = resolver.resolve_new_event(event)
        self.assertEqual(first.status, ResolutionStatus.BOUND)
        self.assertIsNotNone(first.run)
        assert first.run is not None

        # 规范化重放：payload / metadata 键序和 Artifact 顺序都变化，但内容相同。
        replay = _event(
            payload={"text": "hello"},
            business_metadata={"tenant": "alpha"},
            artifacts=(
                EventArtifact("audio", "audio/ogg", b"voice bytes"),
                EventArtifact("transcript", "text/plain", b"hello bytes"),
            ),
        )
        replayed = resolver.resolve_new_event(replay)
        self.assertIs(replayed, first)
        self.assertIs(replayed.run, first.run)
        self.assertEqual(ids.calls, 1)
        self.assertEqual(len(selector.requests), 1)
        self.assertEqual(len(schema.calls), 1)
        self.assertEqual(len(when.calls), 1)
        self.assertEqual(len(facts.calls), 1)
        self.assertEqual(replayed.run.run_id, "run-1")
        self.assertEqual(replayed.run.catalog_generation, 1)

    def test_ac_006_01_same_id_changed_payload_conflicts_without_new_run(self) -> None:
        catalog, _ = _catalog(self, "skill-a")
        resolver, schema, when, selector, _facts, ids = _build_resolver(
            catalog, selector=_Selector(_skill("skill-a"))
        )
        original = resolver.resolve_new_event(_event())
        calls_before = (len(schema.calls), len(when.calls), len(selector.requests))

        conflict = resolver.resolve_new_event(_event(payload={"text": "changed"}))
        self.assertEqual(conflict.status, ResolutionStatus.REJECTED)
        self.assertEqual(conflict.code, ResolverErrorCode.EVENT_IDENTITY_CONFLICT)
        self.assertIsNone(conflict.run)
        self.assertIsNone(conflict.skill)
        self.assertEqual(conflict.available_modes, ())
        self.assertEqual(ids.calls, 1)
        self.assertEqual(
            (len(schema.calls), len(when.calls), len(selector.requests)),
            calls_before,
        )
        # 首次结果与后续原始内容重放均保持不变。
        self.assertEqual(resolver.resolve_new_event(_event()), original)
        assert original.run is not None
        self.assertEqual(original.run.skill_id, "skill-a")

    def test_ac_006_01_same_id_changed_business_metadata_conflicts(self) -> None:
        catalog, _ = _catalog(self, "skill-a")
        resolver, _schema, _when, _selector, _facts, ids = _build_resolver(
            catalog, selector=_Selector(_skill("skill-a"))
        )
        resolver.resolve_new_event(_event())
        conflict = resolver.resolve_new_event(
            _event(business_metadata={"tenant": "beta"})
        )
        self.assertEqual(conflict.code, ResolverErrorCode.EVENT_IDENTITY_CONFLICT)
        self.assertEqual(ids.calls, 1)

    def test_ac_006_01_same_id_changed_artifact_bytes_conflicts(self) -> None:
        catalog, _ = _catalog(self, "skill-a")
        resolver, _schema, _when, _selector, _facts, ids = _build_resolver(
            catalog, selector=_Selector(_skill("skill-a"))
        )
        first_event = _event(
            artifacts=(EventArtifact("audio", "audio/ogg", b"original"),)
        )
        resolver.resolve_new_event(first_event)
        changed_bytes = _event(
            artifacts=(EventArtifact("audio", "audio/ogg", b"tampered"),)
        )
        conflict = resolver.resolve_new_event(changed_bytes)
        self.assertEqual(conflict.code, ResolverErrorCode.EVENT_IDENTITY_CONFLICT)
        self.assertEqual(ids.calls, 1)
        # 原始字节恢复后仍是原结果的幂等重放，而不是新选择。
        replay = resolver.resolve_new_event(
            _event(artifacts=(EventArtifact("audio", "audio/ogg", b"original"),))
        )
        self.assertEqual(replay.status, ResolutionStatus.BOUND)
        self.assertEqual(ids.calls, 1)

    def test_ac_006_01_different_logical_id_creates_new_run(self) -> None:
        catalog, candidates = _catalog(self, "skill-a")
        resolver, _schema, _when, selector, facts, ids = _build_resolver(
            catalog,
            selector=_Selector(_skill("skill-a"), _skill("skill-a")),
        )
        first = resolver.resolve_new_event(_event(event_id="event-1"))
        second = resolver.resolve_new_event(
            _event(event_id="event-2", correlation_id="correlation-2")
        )
        self.assertIsNot(first, second)
        self.assertEqual(second.status, ResolutionStatus.BOUND)
        assert first.run is not None and second.run is not None
        self.assertNotEqual(first.run.run_id, second.run.run_id)
        self.assertEqual(ids.calls, 2)
        self.assertEqual(len(selector.requests), 2)
        self.assertEqual(len(facts.calls), 2)
        self.assertEqual(second.skill.skill_id, "skill-a")
        self.assertEqual(second.skill.skill_md, candidates["skill-a"].skill_md)

    def test_ac_006_01_other_protocol_identity_is_independent(self) -> None:
        catalog, _ = _catalog(self, "skill-a")
        resolver, _schema, _when, _selector, _facts, ids = _build_resolver(
            catalog, selector=_Selector(_skill("skill-a"), _skill("skill-a"))
        )
        first = resolver.resolve_new_event(_event(event_type="message.received"))
        other_plugin = resolver.resolve_new_event(
            _event(
                protocol_identity="fixture-plugin/other-ingress/v1",
                correlation_id="correlation-2",
            )
        )
        self.assertEqual(other_plugin.status, ResolutionStatus.BOUND)
        self.assertEqual(ids.calls, 2)
        self.assertNotEqual(first.run, other_plugin.run)

    def test_content_digest_is_order_insensitive_but_content_sensitive(self) -> None:
        base = _event(
            payload={"b": [1, 2], "a": {"y": True, "x": None}},
            artifacts=(
                EventArtifact("one", "text/plain", b"1"),
                EventArtifact("two", "text/plain", b"2"),
            ),
        )
        reordered = _event(
            payload={"a": {"x": None, "y": True}, "b": [1, 2]},
            artifacts=(
                EventArtifact("two", "text/plain", b"2"),
                EventArtifact("one", "text/plain", b"1"),
            ),
        )
        self.assertEqual(event_content_digest(base), event_content_digest(reordered))
        self.assertNotEqual(
            event_content_digest(base),
            event_content_digest(_event(payload={"a": 1})),
        )
        self.assertNotEqual(
            event_content_digest(base),
            event_content_digest(
                _event(
                    artifacts=(
                        EventArtifact("one", "text/plain", b"1"),
                        EventArtifact("two", "text/plain", b"3"),
                    )
                )
            ),
        )

    def test_concurrent_replay_selects_once_and_reuses_result(self) -> None:
        catalog, _ = _catalog(self, "skill-a")
        resolver, _schema, _when, selector, _facts, ids = _build_resolver(
            catalog, selector=_Selector(_skill("skill-a"))
        )
        event = _event()
        barrier = threading.Barrier(4)
        outcomes: list[ResolutionOutcome] = []
        errors: list[BaseException] = []
        lock = threading.Lock()

        def run() -> None:
            try:
                barrier.wait()
                outcome = resolver.resolve_new_event(event)
                with lock:
                    outcomes.append(outcome)
            except BaseException as exc:  # noqa: BLE001 - 线程内异常需回传断言
                with lock:
                    errors.append(exc)

        threads = [threading.Thread(target=run) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        self.assertEqual(errors, [])
        self.assertEqual(len(outcomes), 4)
        self.assertTrue(all(item is outcomes[0] for item in outcomes))
        self.assertEqual(ids.calls, 1)
        self.assertEqual(len(selector.requests), 1)


# ---------------------------------------------------------------------------
# AC-006-02：Request Schema 资格先于 when / 语义选择
# ---------------------------------------------------------------------------


class RequestSchemaQualificationTests(unittest.TestCase):
    def test_ac_006_02_mismatch_is_diagnosed_and_skipped_before_when(self) -> None:
        catalog, _ = _catalog(self, "skill-a", "skill-b")
        schema = _SchemaQualifier(
            {("skill-a", "typed.event"): _rejected_schema("input.text missing")}
        )
        when = _WhenEvaluator({("skill-a", "typed.event"): WhenState.TRUE})
        selector = _Selector(_skill("skill-b"))
        resolver, _s, _w, _sel, _facts, ids = _build_resolver(
            catalog, schema=schema, when=when, selector=selector
        )

        outcome = resolver.resolve_new_event(
            _event(event_type="typed.event")
        )
        self.assertEqual(outcome.status, ResolutionStatus.BOUND)
        self.assertEqual(outcome.skill.skill_id, "skill-b")
        self.assertEqual(
            [call[0] for call in when.calls], ["skill-b"]
        )
        self.assertEqual(
            [item.skill_id for item in selector.requests[0].candidates],
            ["skill-b"],
        )
        self.assertIn(
            ("skill-a", ResolverErrorCode.REQUEST_SCHEMA_REJECTED),
            _diagnostics(outcome),
        )
        detail = next(
            item.detail
            for item in outcome.diagnostics
            if item.skill_id == "skill-a"
        )
        self.assertEqual(detail, "input.text missing")
        self.assertEqual(ids.calls, 1)

    def test_ac_006_02_mismatch_with_no_other_candidate_clarifies(self) -> None:
        catalog, _ = _catalog(self, "skill-a")
        schema = _SchemaQualifier(
            {("skill-a", "typed.event"): _rejected_schema()}
        )
        selector = _Selector()
        resolver, _s, when, _sel, _facts, ids = _build_resolver(
            catalog, schema=schema, selector=selector
        )

        outcome = resolver.resolve_new_event(_event(event_type="typed.event"))
        self.assertEqual(outcome.status, ResolutionStatus.CLARIFICATION)
        self.assertEqual(outcome.code, ResolverErrorCode.NO_SEMANTIC_CANDIDATE)
        self.assertEqual(when.calls, [])
        self.assertEqual(selector.requests, [])
        self.assertEqual(ids.calls, 0)
        self.assertEqual(
            _diagnostics(outcome),
            {("skill-a", ResolverErrorCode.REQUEST_SCHEMA_REJECTED)},
        )

    def test_ac_006_02_schema_phase_completes_before_any_when(self) -> None:
        catalog, _ = _catalog(self, "skill-a", "skill-b")
        order: list[tuple[str, str]] = []
        schema = _SchemaQualifier(
            {("skill-a", "typed.event"): _rejected_schema()}
        )
        when = _WhenEvaluator()
        original_qualify = schema.qualify
        original_evaluate = when.evaluate

        def recording_qualify(candidate, event):
            order.append(("schema", candidate.skill_id))
            return original_qualify(candidate, event)

        def recording_evaluate(candidate, event):
            order.append(("when", candidate.skill_id))
            return original_evaluate(candidate, event)

        schema.qualify = recording_qualify  # type: ignore[method-assign]
        when.evaluate = recording_evaluate  # type: ignore[method-assign]
        resolver, _s, _w, _sel, _facts, _ids = _build_resolver(
            catalog, schema=schema, when=when, selector=_Selector(_skill("skill-b"))
        )

        resolver.resolve_new_event(_event(event_type="typed.event"))
        self.assertEqual(
            order,
            [
                ("schema", "skill-a"),
                ("schema", "skill-b"),
                ("when", "skill-b"),
            ],
        )

    def test_ac_006_02_passed_and_not_declared_continue(self) -> None:
        catalog, _ = _catalog(self, "skill-a", "skill-b")
        schema = _SchemaQualifier(
            {("skill-a", "typed.event"): SchemaQualification(
                SchemaQualificationKind.PASSED
            )}
        )
        selector = _Selector(_skill("skill-b"))
        resolver, _s, when, _sel, _facts, _ids = _build_resolver(
            catalog, schema=schema, selector=selector
        )

        outcome = resolver.resolve_new_event(_event(event_type="typed.event"))
        self.assertEqual(outcome.status, ResolutionStatus.BOUND)
        self.assertEqual(
            len(when.calls), 2
        )
        self.assertEqual(
            [item.skill_id for item in selector.requests[0].candidates],
            ["skill-a", "skill-b"],
        )

    def test_schema_rejection_requires_a_diagnostic(self) -> None:
        catalog, _ = _catalog(self, "skill-a")
        schema = _SchemaQualifier(
            {
                ("skill-a", "typed.event"): SchemaQualification(
                    SchemaQualificationKind.REJECTED
                )
            }
        )
        resolver, _s, _w, _sel, _facts, _ids = _build_resolver(
            catalog, schema=schema
        )
        with self.assertRaises(ResolverError) as caught:
            resolver.resolve_new_event(_event(event_type="typed.event"))
        self.assertEqual(caught.exception.code, ResolverErrorCode.PROVIDER_INVALID)


# ---------------------------------------------------------------------------
# AC-006-03：when 三值
# ---------------------------------------------------------------------------


class WhenTriStateTests(unittest.TestCase):
    def test_ac_006_03_only_true_enters_explicit_set_and_binds_directly(self) -> None:
        catalog, _ = _catalog(self, "skill-true", "skill-false", "skill-error")
        when = _WhenEvaluator(
            {
                ("skill-true", "message.received"): WhenState.TRUE,
                ("skill-false", "message.received"): WhenState.FALSE,
                ("skill-error", "message.received"): WhenState.ERROR,
            }
        )
        selector = _Selector()
        resolver, _schema, _w, _sel, _facts, ids = _build_resolver(
            catalog, when=when, selector=selector
        )

        outcome = resolver.resolve_new_event(_event())
        self.assertEqual(outcome.status, ResolutionStatus.BOUND)
        self.assertEqual(outcome.skill.skill_id, "skill-true")
        self.assertEqual(len(when.calls), 3)
        self.assertEqual(selector.requests, [])
        diagnostics = _diagnostics(outcome)
        self.assertIn(("skill-false", ResolverErrorCode.WHEN_FALSE), diagnostics)
        self.assertIn(("skill-error", ResolverErrorCode.WHEN_ERROR), diagnostics)
        error_detail = next(
            item.detail
            for item in outcome.diagnostics
            if item.skill_id == "skill-error"
        )
        self.assertEqual(error_detail, "cel evaluation failed")
        self.assertEqual(ids.calls, 1)

    def test_ac_006_03_false_and_error_never_return_to_semantic_set(self) -> None:
        catalog, _ = _catalog(
            self,
            "skill-true",
            "skill-false",
            "skill-error",
            "skill-plain",
        )
        when = _WhenEvaluator(
            {
                ("skill-true", "second.event"): WhenState.FALSE,
                ("skill-false", "second.event"): WhenState.FALSE,
                ("skill-error", "second.event"): WhenState.ERROR,
                ("skill-plain", "second.event"): WhenState.ABSENT,
                ("skill-true", "message.received"): WhenState.TRUE,
                ("skill-false", "message.received"): WhenState.FALSE,
                ("skill-error", "message.received"): WhenState.ERROR,
            }
        )
        selector = _Selector(_skill("skill-plain"))
        resolver, _schema, _w, _sel, _facts, _ids = _build_resolver(
            catalog, when=when, selector=selector
        )

        first = resolver.resolve_new_event(_event(event_id="event-1"))
        self.assertEqual(first.skill.skill_id, "skill-true")
        self.assertEqual(selector.requests, [])

        second = resolver.resolve_new_event(
            _event(
                event_id="event-2",
                event_type="second.event",
                correlation_id="correlation-2",
            )
        )
        self.assertEqual(second.status, ResolutionStatus.BOUND)
        self.assertEqual(second.skill.skill_id, "skill-plain")
        self.assertEqual(len(selector.requests), 1)
        self.assertEqual(
            [item.skill_id for item in selector.requests[0].candidates],
            ["skill-plain"],
        )

    def test_when_error_requires_a_diagnostic(self) -> None:
        catalog, _ = _catalog(self, "skill-a")
        when = _WhenEvaluator(
            {("skill-a", "message.received"): WhenEvaluation(WhenState.ERROR)}
        )
        resolver, _schema, _w, _sel, _facts, _ids = _build_resolver(
            catalog, when=when
        )
        with self.assertRaises(ResolverError) as caught:
            resolver.resolve_new_event(_event())
        self.assertEqual(caught.exception.code, ResolverErrorCode.PROVIDER_INVALID)


# ---------------------------------------------------------------------------
# AC-006-04：多显式候选的集合内消歧
# ---------------------------------------------------------------------------


class ExplicitDisambiguationTests(unittest.TestCase):
    def _resolver(self) -> tuple[SkillResolver, _Selector, _RunIds]:
        catalog, _ = _catalog(self, "skill-a", "skill-b", "skill-outside")
        when = _WhenEvaluator(
            {
                ("skill-a", "message.received"): WhenState.TRUE,
                ("skill-b", "message.received"): WhenState.TRUE,
                ("skill-outside", "message.received"): WhenState.ABSENT,
            }
        )
        selector = _Selector()
        resolver, _schema, _w, _sel, _facts, ids = _build_resolver(
            catalog, when=when, selector=selector
        )
        return resolver, selector, ids

    def test_ac_006_04_model_disambiguates_within_exact_true_set(self) -> None:
        resolver, selector, ids = self._resolver()
        selector.decisions.append(_skill("skill-b"))

        outcome = resolver.resolve_new_event(_event())
        self.assertEqual(outcome.status, ResolutionStatus.BOUND)
        self.assertEqual(outcome.skill.skill_id, "skill-b")
        self.assertEqual(len(selector.requests), 1)
        request = selector.requests[0]
        self.assertEqual(
            [item.skill_id for item in request.candidates],
            ["skill-a", "skill-b"],
        )
        self.assertEqual(request.reason, "when-explicit")
        self.assertEqual(ids.calls, 1)

    def test_ac_006_04_outside_skill_is_rejected(self) -> None:
        resolver, selector, ids = self._resolver()
        selector.decisions.append(_skill("skill-outside"))

        outcome = resolver.resolve_new_event(_event())
        self.assertEqual(outcome.status, ResolutionStatus.REJECTED)
        self.assertEqual(
            outcome.code, ResolverErrorCode.MODEL_SELECTION_OUTSIDE_CANDIDATES
        )
        self.assertIsNone(outcome.run)
        self.assertIsNone(outcome.skill)
        self.assertEqual(outcome.available_modes, ())
        self.assertEqual(ids.calls, 0)
        self.assertEqual(len(selector.requests), 1)

    def test_ac_006_04_unknown_skill_is_rejected(self) -> None:
        resolver, selector, ids = self._resolver()
        selector.decisions.append(_skill("skill-does-not-exist"))

        outcome = resolver.resolve_new_event(_event())
        self.assertEqual(
            outcome.code, ResolverErrorCode.MODEL_SELECTION_OUTSIDE_CANDIDATES
        )
        self.assertEqual(ids.calls, 0)

    def test_ac_006_04_empty_selection_is_rejected(self) -> None:
        resolver, selector, ids = self._resolver()
        selector.decisions.append(_abstain())

        outcome = resolver.resolve_new_event(_event())
        self.assertEqual(outcome.status, ResolutionStatus.REJECTED)
        self.assertEqual(outcome.code, ResolverErrorCode.MODEL_SELECTION_EMPTY)
        self.assertIsNone(outcome.run)
        self.assertEqual(ids.calls, 0)


# ---------------------------------------------------------------------------
# AC-006-07：无候选 / 无绑定 / 插件能力尝试
# ---------------------------------------------------------------------------


class NoBindingTests(unittest.TestCase):
    def test_ac_006_07_empty_catalog_clarifies_without_model_or_dispatch(self) -> None:
        catalog = SkillCatalog()
        selector = _Selector()
        resolver, schema, when, _sel, facts, ids = _build_resolver(
            catalog, selector=selector
        )

        outcome = resolver.resolve_new_event(_event())
        self.assertEqual(outcome.status, ResolutionStatus.CLARIFICATION)
        self.assertEqual(outcome.code, ResolverErrorCode.NO_SEMANTIC_CANDIDATE)
        self.assertIsNone(outcome.run)
        self.assertIsNone(outcome.skill)
        self.assertEqual(outcome.available_modes, ())
        self.assertEqual(schema.calls, [])
        self.assertEqual(when.calls, [])
        self.assertEqual(selector.requests, [])
        self.assertEqual(facts.calls, [])
        self.assertEqual(ids.calls, 0)

    def test_ac_006_07_model_capability_attempt_is_rejected(self) -> None:
        catalog, _ = _catalog(self, "skill-a")
        selector = _Selector(_capability("plugin.tool.invoke"))
        resolver, _schema, _when, _sel, _facts, ids = _build_resolver(
            catalog, selector=selector
        )

        outcome = resolver.resolve_new_event(_event())
        self.assertEqual(outcome.status, ResolutionStatus.REJECTED)
        self.assertEqual(outcome.code, ResolverErrorCode.MODEL_CAPABILITY_DENIED)
        self.assertIsNone(outcome.run)
        self.assertIsNone(outcome.skill)
        self.assertEqual(outcome.available_modes, ())
        self.assertEqual(ids.calls, 0)

    def test_ac_006_07_model_failure_is_rejected_without_fallback(self) -> None:
        catalog, _ = _catalog(self, "skill-a")
        selector = _Selector(RuntimeError("model unavailable"))
        resolver, _schema, _when, _sel, _facts, ids = _build_resolver(
            catalog, selector=selector
        )

        outcome = resolver.resolve_new_event(_event())
        self.assertEqual(outcome.status, ResolutionStatus.REJECTED)
        self.assertEqual(outcome.code, ResolverErrorCode.MODEL_FAILED)
        self.assertIsNone(outcome.run)
        self.assertEqual(ids.calls, 0)

    def test_ac_006_07_no_fallback_or_dispatch_surface_exists(self) -> None:
        self.assertEqual(
            set(RESOLUTION_STATUSES),
            {
                ResolutionStatus.BOUND,
                ResolutionStatus.CLARIFICATION,
                ResolutionStatus.REJECTED,
            },
        )
        surface = dir(resolver_module) + dir(SkillResolver)
        forbidden = ("fallback", "generic", "dispatch", "tool_registry")
        for name in surface:
            for word in forbidden:
                with self.subTest(name=name, word=word):
                    self.assertNotIn(word, name.lower())
        for code in RESOLVER_CODES:
            self.assertTrue(code.startswith("RESOLVER_"))
            self.assertNotIn("FALLBACK", code)
            self.assertNotIn("GENERIC", code)


# ---------------------------------------------------------------------------
# Skill-first / 模式派生顺序与契约
# ---------------------------------------------------------------------------


class SkillFirstOrderingTests(unittest.TestCase):
    def test_available_modes_are_derived_only_after_binding(self) -> None:
        catalog, candidates = _catalog(self, "skill-a")
        schema = _SchemaQualifier(
            {("skill-a", "rejected.event"): _rejected_schema()}
        )
        selector = _Selector(_skill("skill-a"))
        resolver, _schema, _when, _sel, _facts, _ids = _build_resolver(
            catalog, schema=schema, selector=selector
        )
        calls: list[str] = []
        real_derive = resolver_module.derive_available_modes

        def recording_derive(candidate):
            calls.append(candidate.skill_id)
            return real_derive(candidate)

        with mock.patch.object(
            resolver_module, "derive_available_modes", recording_derive
        ):
            rejected = resolver.resolve_new_event(
                _event(event_type="rejected.event")
            )
            self.assertEqual(rejected.available_modes, ())
            self.assertEqual(calls, [])

            bound = resolver.resolve_new_event(
                _event(event_id="event-2", correlation_id="correlation-2")
            )
            self.assertEqual(bound.status, ResolutionStatus.BOUND)
            self.assertEqual(bound.available_modes, ("llm-guided",))
            self.assertEqual(calls, ["skill-a"])

        self.assertEqual(
            derive_available_modes(candidates["skill-a"]), ("llm-guided",)
        )

    def test_selection_request_carries_no_typed_input(self) -> None:
        catalog, _ = _catalog(self, "skill-a")
        selector = _Selector(_skill("skill-a"))
        resolver, _schema, _when, _sel, _facts, _ids = _build_resolver(
            catalog, selector=selector
        )
        resolver.resolve_new_event(_event(payload={"secret": "value"}))
        request = selector.requests[0]
        self.assertEqual(
            set(vars(request) if hasattr(request, "__dict__") else request.__slots__),
            {"catalog_generation", "event_type", "reason", "candidates"},
        )
        self.assertFalse(hasattr(request, "payload"))
        self.assertFalse(hasattr(request, "typed_input"))
        self.assertEqual(request.event_type, "message.received")
        self.assertEqual(request.reason, "semantic")


class ResolverContractTests(unittest.TestCase):
    def test_configuration_requires_all_ports(self) -> None:
        catalog = SkillCatalog()
        with self.assertRaises(ResolverError) as caught:
            SkillResolver(
                catalog,
                schema_qualifier=object(),  # type: ignore[arg-type]
                when_evaluator=_WhenEvaluator(),
                selection_model=_Selector(),
                run_facts=_RunFacts(),
                run_ids=_RunIds(),
            )
        self.assertEqual(
            caught.exception.code, ResolverErrorCode.CONFIGURATION_INVALID
        )

    def test_invalid_event_values_are_rejected(self) -> None:
        catalog, _ = _catalog(self, "skill-a")
        resolver, _schema, _when, _sel, _facts, _ids = _build_resolver(catalog)
        invalid_events = (
            object(),
            _event(payload={"bad": {1: "non-string key"}}),
            _event(payload={"bad": float("nan")}),
            _event(
                artifacts=(
                    EventArtifact("same", "text/plain", b"a"),
                    EventArtifact("same", "text/plain", b"b"),
                )
            ),
        )
        for invalid in invalid_events:
            with self.subTest(event=type(invalid).__name__):
                with self.assertRaises(ResolverError) as caught:
                    resolver.resolve_new_event(invalid)  # type: ignore[arg-type]
                self.assertEqual(
                    caught.exception.code, ResolverErrorCode.EVENT_INVALID
                )

    def test_run_id_collision_is_rejected(self) -> None:
        catalog, _ = _catalog(self, "skill-a")
        ids = _RunIds()
        ids.new_run_id = lambda: "fixed-run"  # type: ignore[method-assign]
        resolver, _schema, _when, _sel, _facts, _ids = _build_resolver(
            catalog, selector=_Selector(_skill("skill-a"), _skill("skill-a")), ids=ids
        )
        resolver.resolve_new_event(_event(event_id="event-1"))
        with self.assertRaises(ResolverError) as caught:
            resolver.resolve_new_event(
                _event(event_id="event-2", correlation_id="correlation-2")
            )
        self.assertEqual(caught.exception.code, ResolverErrorCode.RUN_ID_COLLISION)


if __name__ == "__main__":
    unittest.main()