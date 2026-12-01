"""SR-008 Echo 真实 Host E2E 的本地 fixture 与 SR-006 Provider 注入。

这些类只实现 SR-006 明确要求由调用方注入的端口（选择模型、Run 事实、Run ID
以及当前阶段尚无正式实现的 Schema/when 资格 fixture）。它们**不是**第二个
Router、Catalog 或 Host，也不 mock 被测试的 Importer/Catalog/Resolver/Host/
PluginManager 逻辑。

模型响应完全来自 ``scenarios/model.json`` 的有序脚本：每次调用消费一条，
响应耗尽或多余调用都会失败，使“模型恰好被调用一次”成为可观察事实。
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ca_agent_next.contracts import ModelProposal, ModelRequest
from ca_agent_next.skills import (
    RunFacts,
    SchemaQualification,
    SchemaQualificationKind,
    SelectionDecision,
    SelectionDecisionKind,
    SkillImportCandidate,
    SkillSelectionRequest,
    WhenEvaluation,
    WhenState,
)

__all__ = [
    "FixtureError",
    "FixtureRunFacts",
    "ScenarioModel",
    "SequentialRunIds",
    "SkillMdOnlySchemaQualifier",
    "SkillMdOnlyWhenEvaluator",
    "load_model_fixture",
    "load_run_facts",
]

_SELECTION_KINDS = frozenset(
    {
        SelectionDecisionKind.SKILL,
        SelectionDecisionKind.ABSTAIN,
        SelectionDecisionKind.CAPABILITY,
    }
)


class FixtureError(Exception):
    """本地模型脚本被违反（耗尽、多余调用、场景不符）。"""


# ---------------------------------------------------------------------------
# 夹具加载与静态校验
# ---------------------------------------------------------------------------


def load_model_fixture(path: str | Path) -> dict[str, Any]:
    """读取并按最小契约校验模型夹具；非法夹具是运行错误而非默认回退。"""
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise FixtureError("model fixture root must be a JSON object")
    if document.get("schemaVersion") != 1:
        raise FixtureError("model fixture schemaVersion must be 1")
    scenarios = document.get("scenarios")
    if not isinstance(scenarios, dict) or not scenarios:
        raise FixtureError("model fixture requires a non-empty scenarios object")
    for name, spec in scenarios.items():
        if not isinstance(name, str) or name.strip() == "":
            raise FixtureError("scenario names must be non-empty strings")
        _validate_scenario_spec(name, spec)
    return document


def _validate_scenario_spec(name: str, spec: object) -> None:
    if not isinstance(spec, dict):
        raise FixtureError(f"scenario {name!r} must be an object")
    selection = spec.get("selection")
    if not isinstance(selection, dict):
        raise FixtureError(f"scenario {name!r} requires a selection object")
    kind = selection.get("kind")
    if kind not in _SELECTION_KINDS:
        raise FixtureError(f"scenario {name!r} selection kind is invalid")
    if kind == SelectionDecisionKind.SKILL:
        skill_id = selection.get("skillId")
        if not isinstance(skill_id, str) or skill_id.strip() == "":
            raise FixtureError(f"scenario {name!r} selection requires skillId")
    if kind == SelectionDecisionKind.CAPABILITY:
        capability_id = selection.get("capabilityId")
        if not isinstance(capability_id, str) or capability_id.strip() == "":
            raise FixtureError(f"scenario {name!r} selection requires capabilityId")
    responses = spec.get("responses")
    if not isinstance(responses, list):
        raise FixtureError(f"scenario {name!r} responses must be an array")
    for index, response in enumerate(responses):
        if not isinstance(response, dict):
            raise FixtureError(f"scenario {name!r} response[{index}] must be an object")
        response_kind = response.get("kind")
        if not isinstance(response_kind, str) or response_kind.strip() == "":
            raise FixtureError(f"scenario {name!r} response[{index}] requires kind")
        payload = response.get("payload")
        if not isinstance(payload, dict):
            raise FixtureError(f"scenario {name!r} response[{index}] requires payload")


def load_run_facts(path: str | Path) -> dict[str, Any]:
    """读取部署位置事实夹具（SR-006 阶段 RunFactSource 的注入值）。"""
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise FixtureError("run facts fixture root must be a JSON object")
    if document.get("schemaVersion") != 1:
        raise FixtureError("run facts fixture schemaVersion must be 1")
    for field in ("artifactRef", "nodePosition"):
        value = document.get(field)
        if not isinstance(value, str) or value.strip() == "":
            raise FixtureError(f"run facts fixture requires a non-empty {field}")
    wait_position = document.get("waitPosition")
    if wait_position is not None and (
        not isinstance(wait_position, str) or wait_position.strip() == ""
    ):
        raise FixtureError("run facts waitPosition must be null or a non-empty string")
    return document


# ---------------------------------------------------------------------------
# 脚本模型：选择与响应都来自同一个有序夹具
# ---------------------------------------------------------------------------


class ScenarioModel:
    """按场景脚本执行的选择模型 + ModelClient。

    两条调用通道各自计数：``select`` 只允许一次；``propose`` 只消费脚本中
    的响应，耗尽后的任何调用都失败。这样真实 Host E2E 可以逐项断言“选择
    一次、模型一次”，而不是只看最终输出。
    """

    def __init__(self, scenario: str, spec: Mapping[str, Any]) -> None:
        self.scenario = scenario
        self._selection = dict(spec["selection"])
        self._responses = [dict(item) for item in spec["responses"]]
        self._queued = len(self._responses)
        self.selection_calls = 0
        self.propose_calls = 0
        self.selection_requests: list[SkillSelectionRequest] = []
        self.requests: list[ModelRequest] = []

    @property
    def pending_responses(self) -> int:
        remaining = self._queued - self.propose_calls
        return remaining if remaining > 0 else 0

    def select(self, request: SkillSelectionRequest) -> SelectionDecision:
        self.selection_calls += 1
        self.selection_requests.append(request)
        if self.selection_calls > 1:
            raise FixtureError("selection model was called more than once")
        kind = self._selection["kind"]
        return SelectionDecision(
            kind=kind,
            skill_id=self._selection.get("skillId"),
            capability_id=self._selection.get("capabilityId"),
        )

    def propose(self, request: ModelRequest) -> ModelProposal:
        self.propose_calls += 1
        self.requests.append(request)
        if self.propose_calls > self._queued:
            raise FixtureError(
                "model was called more times than the scenario fixture allows"
            )
        response = self._responses[self.propose_calls - 1]
        return ModelProposal(kind=response["kind"], payload=dict(response["payload"]))


# ---------------------------------------------------------------------------
# SR-006 Provider 注入
# ---------------------------------------------------------------------------


class SkillMdOnlySchemaQualifier:
    """SKILL.md-only 包不声明 Request Schema，资格为 ``NOT_DECLARED``。"""

    def __init__(self) -> None:
        self.calls = 0

    def qualify(
        self,
        candidate: SkillImportCandidate,
        event: object,
    ) -> SchemaQualification:
        self.calls += 1
        return SchemaQualification(SchemaQualificationKind.NOT_DECLARED)


class SkillMdOnlyWhenEvaluator:
    """无 Assurance 包没有 Contract，when 状态恒为 ``ABSENT``。"""

    def __init__(self) -> None:
        self.calls = 0

    def evaluate(
        self,
        candidate: SkillImportCandidate,
        event: object,
    ) -> WhenEvaluation:
        self.calls += 1
        return WhenEvaluation(WhenState.ABSENT)


class FixtureRunFacts:
    """固定 Run 初始位置事实；``binds`` 是“新 Run 绑定”的观察计数。"""

    def __init__(self, document: Mapping[str, Any]) -> None:
        self._artifact_ref = str(document["artifactRef"])
        self._node_position = str(document["nodePosition"])
        wait_position = document.get("waitPosition")
        self._wait_position = None if wait_position is None else str(wait_position)
        self.binds = 0

    def bind(
        self,
        event: object,
        candidate: SkillImportCandidate,
        catalog_generation: int,
    ) -> RunFacts:
        self.binds += 1
        return RunFacts(
            artifact_ref=self._artifact_ref,
            node_position=self._node_position,
            wait_position=self._wait_position,
        )


class SequentialRunIds:
    """确定性 Run ID 源；``calls`` 是“新增 Run”的权威计数。"""

    def __init__(self, prefix: str = "echo-run-") -> None:
        self._prefix = prefix
        self.calls = 0

    def new_run_id(self) -> str:
        self.calls += 1
        return f"{self._prefix}{self.calls}"