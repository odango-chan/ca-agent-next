"""SR-006 Skill Resolver：Skill-first 选择与精确 continuation 恢复。

本模块是 F02 §6 在本仓 Skill 链路上的阶段实现，只覆盖 SR-006 的模块 AC
AC-006-01/02/03/04/06/07。它消费 SR-005 已激活的 :class:`CatalogGeneration`
快照，按固定顺序完成 Event 身份幂等、Request Schema 资格、when 三值候选
集合、显式候选消歧、无 when 语义选择和精确 Run 恢复。

设计边界（本阶段刻意保持）：

- **Skill 选择先于模式选择**：Resolver 的公开入口没有任何 Event→Mode 或
  Event→Skill 表；只有在 Skill 绑定成功后，:func:`derive_available_modes`
  才按 F02 §8 从发布包头派生可用模式。实际模式选择属于后续 Runtime 阶段。
- **不实现 1.6.0 when / Request Schema 求值**：当与 Schema 资格都通过注入
  的 Provider 提供。本阶段测试使用静态 fixture 状态；AC-006-05 的正式
  typed-input 互操作、Python CEL 运行时和 DescriptorSet 仍为 BLOCKED。
- **不实现 v1alpha5 兼容、Compiler/Assurance/Bundle 互操作**：Resolver 只
  读取 Catalog 中已驻留的 :class:`SkillImportCandidate`，不读取文件、不
  调用 Compiler，也不构造 Event→Skill 表或 Generic Agent 回退路径。
- **Event 内容身份**：同一 Plugin 协议身份内的事件 ID + 规范化内容摘要
  决定幂等/冲突；摘要使用内部 SHA-256，仅表示 Resolver 的去重内容身份，
  不是 ``ca-host.artifact-store/v2`` 的 Artifact 引用身份或传输校验和。

Continuation 规则（AC-006-06）：只用协议身份 + correlation 查原 Run；Skill、
Artifact、Catalog generation、Node/Wait 位置全部取自原 Run 快照，不重新
选择、不重新求值 when、不改变候选集合。新增 Catalog generation 不会重定向
在途 continuation。

运行入口::

    python -m unittest discover -s tests -p test_resolver.py -v
"""

from __future__ import annotations

import hashlib
import json
import math
import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from .catalog import CatalogGeneration, SkillCatalog
from .importer import SkillImportCandidate

__all__ = [
    "CONTINUATION_MESSAGE_VERSION",
    "EVENT_CONTENT_VERSION",
    "EVENT_MAX_IDENTITY_LENGTH",
    "EXECUTION_MODES",
    "EXECUTION_MODE_DETERMINISTIC",
    "EXECUTION_MODE_LLM_GUIDED",
    "RESOLUTION_STATUSES",
    "RESOLVER_CODES",
    "RESOLVER_MAX_TEXT_LENGTH",
    "RequestSchemaQualifier",
    "EventArtifact",
    "EventEnvelope",
    "ResolutionOutcome",
    "ResolutionStatus",
    "ResolverError",
    "ResolverErrorCode",
    "ResolverRun",
    "RunFactSource",
    "RunFacts",
    "RunIdSource",
    "SchemaQualification",
    "SchemaQualificationKind",
    "SelectionCandidate",
    "SelectionDecision",
    "SelectionDecisionKind",
    "SkillDiagnostic",
    "SkillResolver",
    "SkillSelectionModel",
    "SkillSelectionRequest",
    "WhenEvaluation",
    "WhenEvaluator",
    "WhenState",
    "derive_available_modes",
    "event_content_digest",
]

#: Event 规范化内容格式版本；参与摘要，避免格式变更后旧摘要被误复用。
EVENT_CONTENT_VERSION = 1

#: continuation 消息内容格式版本；参与消息摘要。
CONTINUATION_MESSAGE_VERSION = 1

#: 协议身份、逻辑 ID、correlation 等路由字符串的最大长度。
EVENT_MAX_IDENTITY_LENGTH = 512

#: 诊断文本与模型返回 ID 的最大长度；避免无界外部文本进入结构化结果。
RESOLVER_MAX_TEXT_LENGTH = 2048

#: F02 §8 从发布包派生的可用模式。它们不是 ``supportedModes`` 声明字段。
EXECUTION_MODE_DETERMINISTIC = "deterministic"
EXECUTION_MODE_LLM_GUIDED = "llm-guided"
EXECUTION_MODES = frozenset(
    (EXECUTION_MODE_DETERMINISTIC, EXECUTION_MODE_LLM_GUIDED)
)


class ResolverErrorCode:
    """Resolver 的固定错误/结果码（稳定机器接口，只作为字符串常量集合）。

    这些常量同时用于 :class:`ResolverError`（调用方错误/Provider 违约）和
    :class:`ResolutionOutcome.code`（正常拒绝或澄清结果），因为两者共享同
    一套可审计诊断词汇。``RESOLVER_CODES`` 暴露完整集合。
    """

    CONFIGURATION_INVALID = "RESOLVER_CONFIGURATION_INVALID"
    EVENT_INVALID = "RESOLVER_EVENT_INVALID"
    EVENT_IDENTITY_CONFLICT = "RESOLVER_EVENT_IDENTITY_CONFLICT"
    EVENT_CORRELATION_CONFLICT = "RESOLVER_EVENT_CORRELATION_CONFLICT"
    PROVIDER_INVALID = "RESOLVER_PROVIDER_INVALID"
    RUN_ID_COLLISION = "RESOLVER_RUN_ID_COLLISION"
    MODEL_FAILED = "RESOLVER_MODEL_FAILED"
    MODEL_SELECTION_INVALID = "RESOLVER_MODEL_SELECTION_INVALID"
    MODEL_SELECTION_OUTSIDE_CANDIDATES = (
        "RESOLVER_MODEL_SELECTION_OUTSIDE_CANDIDATES"
    )
    MODEL_SELECTION_EMPTY = "RESOLVER_MODEL_SELECTION_EMPTY"
    MODEL_CAPABILITY_DENIED = "RESOLVER_MODEL_CAPABILITY_DENIED"
    NO_SEMANTIC_CANDIDATE = "RESOLVER_NO_SEMANTIC_CANDIDATE"
    SELECTION_ABSTAINED = "RESOLVER_SELECTION_ABSTAINED"
    REQUEST_SCHEMA_REJECTED = "RESOLVER_REQUEST_SCHEMA_REJECTED"
    WHEN_FALSE = "RESOLVER_WHEN_FALSE"
    WHEN_ERROR = "RESOLVER_WHEN_ERROR"
    SKILL_BOUND = "RESOLVER_SKILL_BOUND"


RESOLVER_CODES = frozenset(
    value
    for name, value in vars(ResolverErrorCode).items()
    if name.isupper() and isinstance(value, str)
)


def _raise(
    code: str,
    message: str,
    *,
    details: Mapping[str, Any] | None = None,
) -> None:
    raise ResolverError(code, message, details=details)


class ResolverError(Exception):
    """Resolver 的唯一公开异常类型。

    只用于调用方错误、配置错误或 Provider 违反返回契约（fail-closed）。
    Event 冲突、无候选、模型越界或 continuation 拒绝等**业务失败**是
    :class:`ResolutionOutcome` / ``ContinuationOutcome`` 的正常结果，不抛异常。
    """

    def __init__(
        self,
        code: str,
        message: str,
        *,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.details = dict(details or {})
        super().__init__(f"{code}: {message}")

    def __repr__(self) -> str:  # pragma: no cover - 便于诊断
        return f"ResolverError(code={self.code!r}, message={self.message!r})"


class ResolutionStatus:
    """新 Event 解析结果的三种状态。

    不存在 ``fallback``/``generic_agent`` 状态：无候选只能澄清或拒绝。
    """

    BOUND = "bound"
    CLARIFICATION = "clarification"
    REJECTED = "rejected"


RESOLUTION_STATUSES = frozenset(
    value
    for name, value in vars(ResolutionStatus).items()
    if name.isupper() and isinstance(value, str)
)


class WhenState:
    """when 的三值 + 未声明状态；由已检查 fixture/已发布程序提供。"""

    ABSENT = "absent"
    TRUE = "true"
    FALSE = "false"
    ERROR = "error"


WHEN_STATES = frozenset(
    value
    for name, value in vars(WhenState).items()
    if name.isupper() and isinstance(value, str)
)


class SchemaQualificationKind:
    """Request Schema 资格的三值结果。"""

    NOT_DECLARED = "not-declared"
    PASSED = "passed"
    REJECTED = "rejected"


SCHEMA_QUALIFICATION_KINDS = frozenset(
    value
    for name, value in vars(SchemaQualificationKind).items()
    if name.isupper() and isinstance(value, str)
)


class SelectionDecisionKind:
    """模型消歧/语义选择返回的决定类型。"""

    SKILL = "skill"
    ABSTAIN = "abstain"
    CAPABILITY = "capability"


SELECTION_DECISION_KINDS = frozenset(
    value
    for name, value in vars(SelectionDecisionKind).items()
    if name.isupper() and isinstance(value, str)
)


# ---------------------------------------------------------------------------
# 输入值对象
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EventArtifact:
    """Event 携带的一个原始 Artifact 载荷。

    ``slot`` 在单条 Event 内唯一；``data`` 是原始字节，参与规范化内容摘要。
    该对象只是 Event 内容输入，不是 Host ArtifactStore 的引用或句柄。
    """

    slot: str
    media_type: str
    data: bytes


@dataclass(frozen=True)
class EventEnvelope:
    """归一化后的新 Event 输入。

    ``protocol_identity`` 是来源 Plugin 的协议身份（例如 event ingress 协议
    标识），``event_id`` 是该协议内的逻辑 Event ID。二者与规范化内容共同
    决定 AC-006-01 的幂等/冲突；``correlation_id`` 只用于 continuation 查找，
    不参与内容摘要。
    """

    protocol_identity: str
    correlation_id: str
    event_id: str
    event_type: str
    payload: Mapping[str, Any]
    business_metadata: Mapping[str, Any] = field(default_factory=dict)
    artifacts: tuple[EventArtifact, ...] = ()


@dataclass(frozen=True)
class SchemaQualification:
    """Request Schema 对当前 Event 的资格结果。

    ``REJECTED`` 必须带非空 ``diagnostic``，Resolver 会把它记录为该 Skill 的
    输入校验诊断并跳过 when/语义选择。``NOT_DECLARED`` 与 ``PASSED`` 都继续
    进入 when 资格。
    """

    kind: str
    diagnostic: str | None = None


@dataclass(frozen=True)
class WhenEvaluation:
    """一个 Skill 的 when 三值结果（本阶段由 fixture 预计算）。

    ``ERROR`` 必须带非空 ``diagnostic``；``FALSE``/``ERROR`` 都排除该 Skill，
    且不会回流到无 when 语义候选集合。
    """

    state: str
    diagnostic: str | None = None


@dataclass(frozen=True)
class SelectionCandidate:
    """交给模型消歧/语义选择的精确候选视图。

    只包含 Catalog generation 已驻留的 SKILL.md 与描述；Resolver 不在 Event
    热路径读取文件，也不构造 typed input。
    """

    skill_id: str
    description: str
    skill_md: str


@dataclass(frozen=True)
class SkillSelectionRequest:
    """模型选择请求；``candidates`` 是模型唯一允许返回的精确集合。"""

    catalog_generation: int
    event_type: str
    reason: str
    candidates: tuple[SelectionCandidate, ...]


@dataclass(frozen=True)
class SelectionDecision:
    """模型选择结果。

    模型只能返回候选集合内的 ``skill_id``；``ABSTAIN`` 与 ``CAPABILITY``
    都不授权任何回退或无 Skill 的执行路径。
    """

    kind: str
    skill_id: str | None = None
    capability_id: str | None = None


@dataclass(frozen=True)
class RunFacts:
    """Run 初始位置事实（本阶段由注入 fixture 固定）。

    Resolver 不解释 ``artifact_ref`` 的业务含义，也不产生 Artifact 身份；
    Node/Wait 位置和 Artifact 引用在 continuation 时一律复用原 Run 快照。
    """

    artifact_ref: str
    node_position: str
    wait_position: str | None = None


@dataclass(frozen=True)
class SkillDiagnostic:
    """被排除 Skill 的结构化诊断；只含 Skill ID、稳定码与安全文本。"""

    skill_id: str
    code: str
    detail: str | None = None


@dataclass(frozen=True)
class ResolverRun:
    """一次 Skill 绑定的原 Run 快照。

    ``catalog_generation`` 是选择瞬间固定的代际号；``artifact_ref``、
    ``node_position``、``wait_position`` 是该 Run 的原始位置事实。continuation
    只能复用这些值，不能用消息自带的新值重定向。
    """

    run_id: str
    protocol_identity: str
    correlation_id: str
    catalog_generation: int
    skill_id: str
    artifact_ref: str
    node_position: str
    wait_position: str | None = None


@dataclass(frozen=True)
class ResolutionOutcome:
    """新 Event 解析结果；拒绝/澄清时 ``run`` 与 ``skill`` 均为 ``None``。"""

    status: str
    code: str
    catalog_generation: int
    run: ResolverRun | None = None
    skill: SkillImportCandidate | None = None
    available_modes: tuple[str, ...] = ()
    diagnostics: tuple[SkillDiagnostic, ...] = ()
    detail: str | None = None


# ---------------------------------------------------------------------------
# 注入 Provider 契约（本阶段由测试 fixture 实现）
# ---------------------------------------------------------------------------


class RequestSchemaQualifier(Protocol):
    """Request Schema 资格 Provider。

    正式实现（1.6.0 Request Schema 发布后）使用 Skill 已驻留的 Schema 闭包
    校验 Event payload；本阶段 fixture 只返回预计算状态。
    """

    def qualify(
        self,
        candidate: SkillImportCandidate,
        event: EventEnvelope,
    ) -> SchemaQualification:
        ...


class WhenEvaluator(Protocol):
    """已检查 when 程序的求值 Provider。

    正式实现（AC-006-05 / 1.6.0 CheckedExpr）在导入时反序列化一次，每个新
    Event 独立求值；本阶段 fixture 只返回预计算的 true/false/error/absent。
    """

    def evaluate(
        self,
        candidate: SkillImportCandidate,
        event: EventEnvelope,
    ) -> WhenEvaluation:
        ...


class SkillSelectionModel(Protocol):
    """只在精确候选集合内消歧/语义选择的模型端口。"""

    def select(self, request: SkillSelectionRequest) -> SelectionDecision:
        ...


class RunFactSource(Protocol):
    """Run 初始位置事实来源；本阶段由测试/运行时 fixture 提供。"""

    def bind(
        self,
        event: EventEnvelope,
        candidate: SkillImportCandidate,
        catalog_generation: int,
    ) -> RunFacts:
        ...


class RunIdSource(Protocol):
    """Run ID 生成端口；必须返回非空且未被使用过的稳定字符串。"""

    def new_run_id(self) -> str:
        ...


# ---------------------------------------------------------------------------
# 规范化与校验
# ---------------------------------------------------------------------------


def _require_text(
    value: object,
    *,
    field_name: str,
    code: str = ResolverErrorCode.EVENT_INVALID,
    max_length: int = EVENT_MAX_IDENTITY_LENGTH,
    allow_empty: bool = False,
) -> str:
    if not isinstance(value, str):
        _raise(code, f"{field_name} must be a string", details={"field": field_name})
    if not allow_empty and value == "":
        _raise(code, f"{field_name} must not be empty", details={"field": field_name})
    if value != value.strip():
        _raise(
            code,
            f"{field_name} must not contain leading or trailing whitespace",
            details={"field": field_name},
        )
    if "\x00" in value:
        _raise(
            code,
            f"{field_name} must not contain NUL",
            details={"field": field_name},
        )
    if len(value) > max_length:
        _raise(
            code,
            f"{field_name} exceeds the maximum length",
            details={"field": field_name, "maxLength": max_length},
        )
    return value


def _canonical_json_value(value: object, *, path: str, depth: int = 0) -> object:
    """把 JSON 数据递归规范化；拒绝非 JSON 类型与非有限浮点数。

    只用于 Event/Artifact 内容身份与 continuation 消息摘要，不用于业务
    payload 解码或 typed input 构造。
    """
    if depth > 64:
        _raise(
            ResolverErrorCode.EVENT_INVALID,
            "event content nesting exceeds the supported depth",
            details={"path": path},
        )
    if value is None or isinstance(value, str):
        return value
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            _raise(
                ResolverErrorCode.EVENT_INVALID,
                "event content must not contain NaN or infinity",
                details={"path": path},
            )
        return value
    if isinstance(value, Mapping):
        normalized: dict[str, object] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                _raise(
                    ResolverErrorCode.EVENT_INVALID,
                    "event content mapping keys must be strings",
                    details={"path": path},
                )
            normalized[key] = _canonical_json_value(
                item, path=f"{path}.{key}", depth=depth + 1
            )
        return normalized
    if isinstance(value, (list, tuple)):
        return [
            _canonical_json_value(item, path=f"{path}[{index}]", depth=depth + 1)
            for index, item in enumerate(value)
        ]
    _raise(
        ResolverErrorCode.EVENT_INVALID,
        "event content contains a non-JSON value",
        details={"path": path, "valueType": type(value).__name__},
    )
    return None  # pragma: no cover - _raise 后不可达


def _validate_event_envelope(event: object) -> EventEnvelope:
    if type(event) is not EventEnvelope:
        _raise(
            ResolverErrorCode.EVENT_INVALID,
            "resolver only accepts EventEnvelope instances",
            details={"reason": "event-type"},
        )
    assert isinstance(event, EventEnvelope)
    _require_text(event.protocol_identity, field_name="protocol_identity")
    _require_text(event.correlation_id, field_name="correlation_id")
    _require_text(event.event_id, field_name="event_id")
    _require_text(event.event_type, field_name="event_type")
    if not isinstance(event.payload, Mapping):
        _raise(
            ResolverErrorCode.EVENT_INVALID,
            "event payload must be a mapping",
            details={"field": "payload"},
        )
    if not isinstance(event.business_metadata, Mapping):
        _raise(
            ResolverErrorCode.EVENT_INVALID,
            "event business metadata must be a mapping",
            details={"field": "business_metadata"},
        )
    if not isinstance(event.artifacts, tuple):
        _raise(
            ResolverErrorCode.EVENT_INVALID,
            "event artifacts must be a tuple",
            details={"field": "artifacts"},
        )
    slots: set[str] = set()
    for artifact in event.artifacts:
        if type(artifact) is not EventArtifact:
            _raise(
                ResolverErrorCode.EVENT_INVALID,
                "event artifacts must be EventArtifact instances",
                details={"field": "artifacts"},
            )
        _require_text(
            artifact.slot,
            field_name="artifacts.slot",
        )
        _require_text(
            artifact.media_type,
            field_name="artifacts.media_type",
        )
        if artifact.slot in slots:
            _raise(
                ResolverErrorCode.EVENT_INVALID,
                "event artifact slots must be unique",
                details={"field": "artifacts", "slot": artifact.slot},
            )
        slots.add(artifact.slot)
        if type(artifact.data) is not bytes:
            _raise(
                ResolverErrorCode.EVENT_INVALID,
                "event artifact data must be raw bytes",
                details={"field": "artifacts.data", "slot": artifact.slot},
            )
    return event


def _canonical_event_content(event: EventEnvelope) -> bytes:
    """生成参与内容摘要的规范字节序列（不包含 correlation 等路由字段）。"""
    artifacts = sorted(event.artifacts, key=lambda artifact: artifact.slot)
    document = {
        "contentVersion": EVENT_CONTENT_VERSION,
        "eventType": event.event_type,
        "payload": _canonical_json_value(event.payload, path="payload"),
        "businessMetadata": _canonical_json_value(
            event.business_metadata, path="business_metadata"
        ),
        "artifacts": [
            {
                "slot": artifact.slot,
                "mediaType": artifact.media_type,
                "contentSha256": hashlib.sha256(artifact.data).hexdigest(),
            }
            for artifact in artifacts
        ],
    }
    try:
        return json.dumps(
            document,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (RecursionError, UnicodeEncodeError) as exc:
        _raise(
            ResolverErrorCode.EVENT_INVALID,
            "event content cannot be canonicalized",
            details={"reason": type(exc).__name__},
        )
        raise  # pragma: no cover - _raise 后不可达


def event_content_digest(event: EventEnvelope) -> str:
    """返回 Event 的规范化内容摘要（同一内容与键序无关）。

    摘要覆盖 event.type、payload、业务元数据与 Artifact 原始字节，不覆盖
    protocol identity、event ID 或 correlation。摘要失败一律以
    ``RESOLVER_EVENT_INVALID`` 拒绝。
    """
    validated = _validate_event_envelope(event)
    return hashlib.sha256(_canonical_event_content(validated)).hexdigest()


def _validate_diagnostic(
    value: object,
    *,
    provider: str,
    required: bool,
) -> str | None:
    if value is None:
        if required:
            _raise(
                ResolverErrorCode.PROVIDER_INVALID,
                f"{provider} diagnostic is required",
                details={"provider": provider, "field": "diagnostic"},
            )
        return None
    if not isinstance(value, str) or value == "":
        _raise(
            ResolverErrorCode.PROVIDER_INVALID,
            f"{provider} diagnostic must be a non-empty string",
            details={"provider": provider, "field": "diagnostic"},
        )
    if len(value) > RESOLVER_MAX_TEXT_LENGTH:
        _raise(
            ResolverErrorCode.PROVIDER_INVALID,
            f"{provider} diagnostic exceeds the maximum length",
            details={
                "provider": provider,
                "field": "diagnostic",
                "maxLength": RESOLVER_MAX_TEXT_LENGTH,
            },
        )
    if "\x00" in value:
        _raise(
            ResolverErrorCode.PROVIDER_INVALID,
            f"{provider} diagnostic must not contain NUL",
            details={"provider": provider, "field": "diagnostic"},
        )
    return value


# ---------------------------------------------------------------------------
# Resolver
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _EventRecord:
    """同一协议身份 + 逻辑 Event ID 的首次解析记录。"""

    digest: str
    outcome: ResolutionOutcome


@dataclass
class _RunState:
    """Resolver 内部 Run 状态；只由本模块持有，不暴露可变字段。"""

    run: ResolverRun
    generation: CatalogGeneration
    skill: SkillImportCandidate


class SkillResolver:
    """进程内 Skill-first Resolver。

    调用方必须先通过 SR-005 的 :class:`SkillCatalog` 激活 generation，再把
    Catalog 与本阶段的 Provider/端口注入本对象。构造后 Provider 不可更换。

    线程模型：每次 ``resolve_new_event`` 在实例锁内完成“查重 + 选择 + 登记”，
    因此并发重放同一 Event 只会产生一次选择与一个 Run；已取得的
    :class:`CatalogGeneration` 快照不可变，可安全跨线程读取。
    """

    def __init__(
        self,
        catalog: SkillCatalog,
        *,
        schema_qualifier: RequestSchemaQualifier,
        when_evaluator: WhenEvaluator,
        selection_model: SkillSelectionModel,
        run_facts: RunFactSource,
        run_ids: RunIdSource,
    ) -> None:
        if not isinstance(catalog, SkillCatalog):
            _raise(
                ResolverErrorCode.CONFIGURATION_INVALID,
                "resolver requires a SkillCatalog instance",
                details={"field": "catalog"},
            )
        for name, provider, method in (
            ("schema_qualifier", schema_qualifier, "qualify"),
            ("when_evaluator", when_evaluator, "evaluate"),
            ("selection_model", selection_model, "select"),
            ("run_facts", run_facts, "bind"),
            ("run_ids", run_ids, "new_run_id"),
        ):
            if not callable(getattr(provider, method, None)):
                _raise(
                    ResolverErrorCode.CONFIGURATION_INVALID,
                    "resolver provider does not implement its required method",
                    details={"provider": name, "method": method},
                )
        self._catalog = catalog
        self._schema_qualifier = schema_qualifier
        self._when_evaluator = when_evaluator
        self._selection_model = selection_model
        self._run_facts = run_facts
        self._run_ids = run_ids
        self._lock = threading.RLock()
        self._events: dict[tuple[str, str], _EventRecord] = {}
        self._runs: dict[str, _RunState] = {}

    # -- 新 Event ---------------------------------------------------------

    def resolve_new_event(self, event: EventEnvelope) -> ResolutionOutcome:
        """解析一个新 Event，返回绑定/澄清/拒绝结果。

        同一协议身份 + 同一逻辑 Event ID + 同一规范化内容返回**同一个**
        :class:`ResolutionOutcome`（幂等重放，不再选择、不再生成 Run）；同
        ID 异内容返回冲突拒绝，且不改变首次结果。不同逻辑 ID 独立解析。
        """
        validated = _validate_event_envelope(event)
        digest = hashlib.sha256(_canonical_event_content(validated)).hexdigest()
        key = (validated.protocol_identity, validated.event_id)
        with self._lock:
            pinned = self._catalog.pin()
            record = self._events.get(key)
            if record is not None:
                if record.digest == digest:
                    return record.outcome
                return _rejected(
                    ResolverErrorCode.EVENT_IDENTITY_CONFLICT,
                    pinned.generation,
                    detail=(
                        "event ID was already resolved with different normalized "
                        "content"
                    ),
                )
            outcome = self._resolve_in_generation(pinned, validated)
            self._events[key] = _EventRecord(digest=digest, outcome=outcome)
            return outcome

    def _resolve_in_generation(
        self,
        generation: CatalogGeneration,
        event: EventEnvelope,
    ) -> ResolutionOutcome:
        """按 F02 §6 顺序：Schema 资格 → when 三值 → 显式/语义选择。"""
        diagnostics: list[SkillDiagnostic] = []

        # 阶段 1：Request Schema 资格。全部候选先完成 Schema 检查，失败者
        # 在 when 之前排除，因此不会发生 CEL/语义选择回流。
        schema_qualified: list[SkillImportCandidate] = []
        for skill_id in generation.skill_ids():
            candidate = generation.get(skill_id)
            qualification = self._schema_qualifier.qualify(candidate, event)
            if type(qualification) is not SchemaQualification:
                _raise(
                    ResolverErrorCode.PROVIDER_INVALID,
                    "schema qualifier must return SchemaQualification",
                    details={"provider": "schema_qualifier", "skillId": skill_id},
                )
            if qualification.kind not in SCHEMA_QUALIFICATION_KINDS:
                _raise(
                    ResolverErrorCode.PROVIDER_INVALID,
                    "schema qualifier returned an unknown qualification kind",
                    details={"provider": "schema_qualifier", "skillId": skill_id},
                )
            if qualification.kind == SchemaQualificationKind.REJECTED:
                detail = _validate_diagnostic(
                    qualification.diagnostic,
                    provider="schema_qualifier",
                    required=True,
                )
                diagnostics.append(
                    SkillDiagnostic(
                        skill_id=skill_id,
                        code=ResolverErrorCode.REQUEST_SCHEMA_REJECTED,
                        detail=detail,
                    )
                )
                continue
            schema_qualified.append(candidate)

        # 阶段 2：when 三值。只有 true 进入显式集合；false/error 排除并保留
        # 可观察诊断；absent 是唯一可进入语义候选的 when 状态。
        explicit: list[SkillImportCandidate] = []
        semantic: list[SkillImportCandidate] = []
        for candidate in schema_qualified:
            evaluation = self._when_evaluator.evaluate(candidate, event)
            if type(evaluation) is not WhenEvaluation:
                _raise(
                    ResolverErrorCode.PROVIDER_INVALID,
                    "when evaluator must return WhenEvaluation",
                    details={
                        "provider": "when_evaluator",
                        "skillId": candidate.skill_id,
                    },
                )
            if evaluation.state not in WHEN_STATES:
                _raise(
                    ResolverErrorCode.PROVIDER_INVALID,
                    "when evaluator returned an unknown state",
                    details={
                        "provider": "when_evaluator",
                        "skillId": candidate.skill_id,
                    },
                )
            if evaluation.state == WhenState.TRUE:
                explicit.append(candidate)
            elif evaluation.state == WhenState.ABSENT:
                semantic.append(candidate)
            elif evaluation.state == WhenState.FALSE:
                diagnostics.append(
                    SkillDiagnostic(
                        skill_id=candidate.skill_id,
                        code=ResolverErrorCode.WHEN_FALSE,
                    )
                )
            else:
                detail = _validate_diagnostic(
                    evaluation.diagnostic,
                    provider="when_evaluator",
                    required=True,
                )
                diagnostics.append(
                    SkillDiagnostic(
                        skill_id=candidate.skill_id,
                        code=ResolverErrorCode.WHEN_ERROR,
                        detail=detail,
                    )
                )

        explicit.sort(key=lambda candidate: candidate.skill_id)
        semantic.sort(key=lambda candidate: candidate.skill_id)

        # 阶段 3：显式候选优先；单个直接绑定，多个只在精确集合内消歧。
        if explicit:
            if len(explicit) == 1:
                return self._bind(
                    generation, event, explicit[0], diagnostics
                )
            return self._select_with_model(
                generation,
                event,
                tuple(explicit),
                reason="when-explicit",
                diagnostics=diagnostics,
                rejection_code=ResolverErrorCode.MODEL_SELECTION_EMPTY,
            )

        # 阶段 4：无显式候选时，只允许无 when 且通过 Schema 资格者语义选择。
        if not semantic:
            return ResolutionOutcome(
                status=ResolutionStatus.CLARIFICATION,
                code=ResolverErrorCode.NO_SEMANTIC_CANDIDATE,
                catalog_generation=generation.generation,
                diagnostics=tuple(diagnostics),
                detail=(
                    "no Skill passed request schema and when qualification; "
                    "clarification required"
                ),
            )
        return self._select_with_model(
            generation,
            event,
            tuple(semantic),
            reason="semantic",
            diagnostics=diagnostics,
            rejection_code=ResolverErrorCode.SELECTION_ABSTAINED,
        )

    def _select_with_model(
        self,
        generation: CatalogGeneration,
        event: EventEnvelope,
        candidates: tuple[SkillImportCandidate, ...],
        *,
        reason: str,
        diagnostics: list[SkillDiagnostic],
        rejection_code: str,
    ) -> ResolutionOutcome:
        """在精确候选集合内调用模型并按严格规则校验返回。"""
        allowed = tuple(candidate.skill_id for candidate in candidates)
        request = SkillSelectionRequest(
            catalog_generation=generation.generation,
            event_type=event.event_type,
            reason=reason,
            candidates=tuple(
                SelectionCandidate(
                    skill_id=candidate.skill_id,
                    description=candidate.description,
                    skill_md=candidate.skill_md,
                )
                for candidate in candidates
            ),
        )
        try:
            decision = self._selection_model.select(request)
        except Exception as exc:  # noqa: BLE001 - 模型失败必须 fail-closed
            return _rejected(
                ResolverErrorCode.MODEL_FAILED,
                generation.generation,
                diagnostics=tuple(diagnostics),
                detail=f"selection model failed: {type(exc).__name__}",
            )
        if type(decision) is not SelectionDecision:
            _raise(
                ResolverErrorCode.PROVIDER_INVALID,
                "selection model must return SelectionDecision",
                details={"provider": "selection_model"},
            )
        if decision.kind not in SELECTION_DECISION_KINDS:
            _raise(
                ResolverErrorCode.PROVIDER_INVALID,
                "selection model returned an unknown decision kind",
                details={"provider": "selection_model"},
            )

        if decision.kind == SelectionDecisionKind.CAPABILITY:
            capability = decision.capability_id
            return _rejected(
                ResolverErrorCode.MODEL_CAPABILITY_DENIED,
                generation.generation,
                diagnostics=tuple(diagnostics),
                detail=(
                    "selection model attempted a plugin capability instead of "
                    "a Skill ID"
                ),
            )

        if decision.kind == SelectionDecisionKind.ABSTAIN:
            return _rejected(
                rejection_code,
                generation.generation,
                diagnostics=tuple(diagnostics),
                detail="selection model did not return a Skill ID",
            )

        skill_id = decision.skill_id
        if not isinstance(skill_id, str) or skill_id == "":
            return _rejected(
                ResolverErrorCode.MODEL_SELECTION_INVALID,
                generation.generation,
                diagnostics=tuple(diagnostics),
                detail="selection model returned no usable Skill ID",
            )
        if skill_id not in allowed:
            return _rejected(
                ResolverErrorCode.MODEL_SELECTION_OUTSIDE_CANDIDATES,
                generation.generation,
                diagnostics=tuple(diagnostics),
                detail="selection model returned a Skill outside the exact set",
            )
        candidate = next(item for item in candidates if item.skill_id == skill_id)
        return self._bind(generation, event, candidate, diagnostics)

    # -- 绑定与 Run -------------------------------------------------------

    def _bind(
        self,
        generation: CatalogGeneration,
        event: EventEnvelope,
        candidate: SkillImportCandidate,
        diagnostics: list[SkillDiagnostic],
    ) -> ResolutionOutcome:
        modes = derive_available_modes(candidate)
        facts = self._run_facts.bind(event, candidate, generation.generation)
        if type(facts) is not RunFacts:
            _raise(
                ResolverErrorCode.PROVIDER_INVALID,
                "run fact source must return RunFacts",
                details={"provider": "run_facts"},
            )
        artifact_ref = _require_text(
            facts.artifact_ref,
            field_name="run_facts.artifact_ref",
            code=ResolverErrorCode.PROVIDER_INVALID,
        )
        node_position = _require_text(
            facts.node_position,
            field_name="run_facts.node_position",
            code=ResolverErrorCode.PROVIDER_INVALID,
        )
        wait_position: str | None = None
        if facts.wait_position is not None:
            wait_position = _require_text(
                facts.wait_position,
                field_name="run_facts.wait_position",
                code=ResolverErrorCode.PROVIDER_INVALID,
            )
        run_id = self._run_ids.new_run_id()
        run_id = _require_text(
            run_id,
            field_name="run_ids.new_run_id",
            code=ResolverErrorCode.PROVIDER_INVALID,
        )
        if run_id in self._runs:
            _raise(
                ResolverErrorCode.RUN_ID_COLLISION,
                "run ID source returned an already used run ID",
                details={"field": "run_id"},
            )
        run = ResolverRun(
            run_id=run_id,
            protocol_identity=event.protocol_identity,
            correlation_id=event.correlation_id,
            catalog_generation=generation.generation,
            skill_id=candidate.skill_id,
            artifact_ref=artifact_ref,
            node_position=node_position,
            wait_position=wait_position,
        )
        self._runs[run_id] = _RunState(
            run=run,
            generation=generation,
            skill=candidate,
        )
        return ResolutionOutcome(
            status=ResolutionStatus.BOUND,
            code=ResolverErrorCode.SKILL_BOUND,
            catalog_generation=generation.generation,
            run=run,
            skill=candidate,
            available_modes=modes,
            diagnostics=tuple(diagnostics),
        )


# ---------------------------------------------------------------------------
# 模式派生（只在绑定后调用）
# ---------------------------------------------------------------------------


def derive_available_modes(candidate: SkillImportCandidate) -> tuple[str, ...]:
    """按 F02 §8 从已绑定 Skill 的发布包头派生可用模式。

    无 Assurance 包只有 LLM-guided；有效 Assurance 包可 Deterministic 或
    LLM-guided。该函数**不是** ``supportedModes`` 声明字段，也不在绑定前
    参与任何选择；实际模式选择属于后续 Runtime 阶段。
    """
    if not isinstance(candidate, SkillImportCandidate):
        _raise(
            ResolverErrorCode.CONFIGURATION_INVALID,
            "available modes require a bound SkillImportCandidate",
            details={"field": "candidate"},
        )
    has_assurance = candidate.has_assurance
    if has_assurance is True:
        return (EXECUTION_MODE_DETERMINISTIC, EXECUTION_MODE_LLM_GUIDED)
    if has_assurance is False:
        return (EXECUTION_MODE_LLM_GUIDED,)
    _raise(
        ResolverErrorCode.PROVIDER_INVALID,
        "bound candidate has an invalid assurance flag",
        details={"field": "has_assurance"},
    )
    return ()  # pragma: no cover - _raise 后不可达


def _rejected(
    code: str,
    catalog_generation: int,
    *,
    diagnostics: tuple[SkillDiagnostic, ...] = (),
    detail: str | None = None,
) -> ResolutionOutcome:
    """构造拒绝结果；不绑定 Run、不派生模式。"""
    return ResolutionOutcome(
        status=ResolutionStatus.REJECTED,
        code=code,
        catalog_generation=catalog_generation,
        diagnostics=diagnostics,
        detail=detail,
    )