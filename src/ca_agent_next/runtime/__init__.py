"""Runtime 的最小公开入口（SR-008 垂直切片）。

本包目前只导出 :class:`~ca_agent_next.runtime.action.ActionBoundary` 及其结果
对象。它是 SR-008 AC-008-01 / AC-008-04 所需的**最小** Runtime Action
Boundary 切片，不是 SR-007 的完整实施：

- SR-007 仍是 DRAFT；本包不冻结其 Action Request DTO、Effect、Owner
  Receipt/Commit Proof、UNKNOWN、Reconcile、Host Resource Read 或 Host Script
  Execution。
- 本包不创建第二个 Plugin Manager、Tool Registry、Codec Manager 或 IPC；
  Action 只经注入的唯一 ``PluginManager`` 派发。
- SKILL.md-only Skill 的业务 Capability Scope 为空；未授权 Tool Action 在
  Plugin IPC 前被拒绝，dispatch 计数为 0。

后续 SR-007 实施可以在本包内扩展，但不得改变“所有拒绝发生在 Plugin IPC
之前”和“只有一个 Plugin Manager”这两条边界。
"""

from __future__ import annotations

from .demo_composition import (
    DEMO_COMPOSITION_CODES,
    DemoComposition,
    DemoCompositionCode,
    DemoCompositionError,
    DemoIdentitySource,
    DemoOriginalInvocationIds,
    DemoOwnerContext,
    DemoOwnerEvidenceSource,
    assemble_demo_path,
    assemble_demo_path_from_run,
    verify_procedure_bindings,
    build_demo_runner,
)
from .owner_invocation import (
    OWNER_INVOCATION_CODES,
    OwnerInvocation,
    OwnerInvocationCode,
    OwnerInvocationError,
    OwnerInvocationScope,
    project_owner_invocation,
)
from .provider_bindings import (
    RUNTIME_BINDINGS_CODES,
    RuntimeBinding,
    RuntimeBindingCode,
    RuntimeBindingError,
    RuntimeBindingsPackage,
    load_runtime_bindings,
    require_mutation_binding,
)
from .procedure import (
    PROCEDURE_RUNNER_CODES,
    RUNNER_STATUSES,
    STAGE_ORDER,
    ActionDispatcher,
    CompiledNode,
    CompiledProcedure,
    CompiledStage,
    PredicateEvaluator,
    ProcedureRunner,
    ProcedureRunnerCode,
    ProcedureRunnerError,
    RunnerCursor,
    RunnerOutcome,
    RunnerStatus,
    StageOutcome,
    parse_procedure,
)
from .owner_contract import (
    OWNER_CONTRACT_CODES,
    OwnerContractCode,
    OwnerContractError,
    OwnerMutationContract,
    OwnerMutationContractReport,
    assert_mutation_contract,
    inspect_owner_mutation_contracts,
)
from .durable_journal import (
    JOURNAL_RECORD_VERSION,
    FileInvocationJournal,
)
from .reconcile import (
    RECONCILE_CODES,
    OwnerOutcomeReconciler,
    ReconcileCode,
    ReconcileDecision,
    ReconcileError,
    ReconcileFetcher,
    ReconcileOutcome,
    ReconcileRequest,
)
from .mutation_gateway import (
    MUTATION_GATEWAY_CODES,
    MutationGateway,
    MutationGatewayCode,
    MutationGatewayError,
    MutationIdentity,
    MutationResult,
    OriginalInvocationIds,
)
from .invocation_journal import (
    INVOCATION_JOURNAL_CODES,
    CommitBasis,
    InMemoryInvocationJournal,
    InvocationJournal,
    InvocationJournalCode,
    InvocationJournalEntry,
    InvocationJournalError,
    OwnerEvidence,
    OwnerIdentity,
    OwnerOutcome,
    OwnerOutcomeCoordinator,
    OwnerOutcomeStatus,
    OwnerScope,
    TransactionIdentity,
    journal_entry_digest,
)
from .action import (
    ACTION_REJECTION_CODES,
    ACTION_STATUSES,
    ActionBoundary,
    ActionOutcome,
    ActionRejectionCode,
    ActionRequest,
    ActionScope,
    ActionStatus,
)

__all__ = [
    "ACTION_REJECTION_CODES",
    "INVOCATION_JOURNAL_CODES",
    "MUTATION_GATEWAY_CODES",
    "JOURNAL_RECORD_VERSION",
    "OWNER_CONTRACT_CODES",
    "PROCEDURE_RUNNER_CODES",
    "RUNTIME_BINDINGS_CODES",
    "OWNER_INVOCATION_CODES",
    "OwnerInvocation",
    "OwnerInvocationCode",
    "OwnerInvocationError",
    "OwnerInvocationScope",
    "project_owner_invocation",
    "RuntimeBinding",
    "RuntimeBindingCode",
    "RuntimeBindingError",
    "RuntimeBindingsPackage",
    "load_runtime_bindings",
    "require_mutation_binding",
    "DEMO_COMPOSITION_CODES",
    "DemoComposition",
    "DemoCompositionCode",
    "DemoCompositionError",
    "DemoIdentitySource",
    "DemoOriginalInvocationIds",
    "DemoOwnerContext",
    "DemoOwnerEvidenceSource",
    "assemble_demo_path",
    "assemble_demo_path_from_run",
    "verify_procedure_bindings",
    "build_demo_runner",
    "RUNNER_STATUSES",
    "STAGE_ORDER",
    "ActionDispatcher",
    "CompiledNode",
    "CompiledProcedure",
    "CompiledStage",
    "PredicateEvaluator",
    "ProcedureRunner",
    "ProcedureRunnerCode",
    "ProcedureRunnerError",
    "RunnerCursor",
    "RunnerOutcome",
    "RunnerStatus",
    "StageOutcome",
    "parse_procedure",
    "OwnerContractCode",
    "OwnerContractError",
    "OwnerMutationContract",
    "OwnerMutationContractReport",
    "assert_mutation_contract",
    "inspect_owner_mutation_contracts",
    "FileInvocationJournal",
    "RECONCILE_CODES",
    "OwnerOutcomeReconciler",
    "ReconcileCode",
    "ReconcileDecision",
    "ReconcileError",
    "ReconcileFetcher",
    "ReconcileOutcome",
    "ReconcileRequest",
    "MutationGateway",
    "MutationGatewayCode",
    "MutationGatewayError",
    "MutationIdentity",
    "MutationResult",
    "OriginalInvocationIds",
    "CommitBasis",
    "InMemoryInvocationJournal",
    "InvocationJournal",
    "InvocationJournalCode",
    "InvocationJournalEntry",
    "InvocationJournalError",
    "OwnerEvidence",
    "OwnerIdentity",
    "OwnerOutcome",
    "OwnerOutcomeCoordinator",
    "OwnerOutcomeStatus",
    "OwnerScope",
    "TransactionIdentity",
    "journal_entry_digest",
    "ACTION_STATUSES",
    "ActionBoundary",
    "ActionOutcome",
    "ActionRejectionCode",
    "ActionRequest",
    "ActionScope",
    "ActionStatus",
]
