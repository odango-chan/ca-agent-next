# SR-011 前置取证：Provider v3.0.0 私有 typed-MAS binding 探测（2026-12-04）

> 文档类型：模块前置取证（只读外部进程探测）
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：不声明 Owner mutation 成功、真实 E2E、Commit Proof/Reconcile 已验收、Provider 发布或本分支合并授权。

## 目的

在真实 OpenAMSM 栈启动前，确认**已发布的 Provider v3.0.0 二进制**是否已经暴露 Owner mutation / Receipt / Reconcile 的私有 typed-MAS runtime binding，以及是否强制 Host occurrence scope。用于收窄 SR-011 的缺项范围，避免把「已有能力」误记为「需要 Provider 新发布」。

## 方式（只读）

- 受测进程：官方 Release `v3.0.0` 的 `ca-client-tools.exe provider serve`（源提交 `5ba1f49`）。
- 可信部署配置注入两个 loopback metrics origin + **私有 MAS invoke endpoint 与 orch token**（dummy `http://127.0.0.1:18091`，无真实 Owner 栈）。
- 通过 `ca-client-tools.provider/v2` NDJSON 执行 `initialize` / `catalog` / `invoke`；不写任何仓库、不启动真实 5GC。
- 原始结构化结果：`20261204-provider-typed-mas-binding-probe.json`。

## 结果

1. **catalog 暴露私有 typed-MAS binding**（`catalogVersion=3`）：

| backendOperationId | effect | 参数 |
|---|---|---|
| `openamsm.smf.mas.upn.modify_qos_delta` | **MUTATION** | `ue_identity, psi, qos_flows_delta, qfi, five_qi, gfbr_ul, gfbr_dl, mfbr_ul, mfbr_dl` |
| `openamsm.smf.mas.sc.create_sm_context` | **MUTATION** | `ue_identity, psi, dnn, sNssai, subSummary` |
| `openamsm.smf.mas.receipt.query` | READ | `originalInvocationId, deploymentId, ownerInstanceId` |
| `openamsm.smf.mas.reconcile` | READ | `originalInvocationId, deploymentId, ownerInstanceId, operator, reason` |

  同时确认公开 4/4 READ 在未配置 Artifact channel 时为 `NOT_CONFIGURED`（与 SR-026 既有结论一致）；`openamsm.smf.mas.context.read` 同理。

2. **Host occurrence scope 强制**：typed MAS mutation 不带 `hostInvocation` → `BACKEND_ARGUMENTS_INVALID`（Provider IPC 前拒绝）；带合法 `openamsm.mas-host-invocation/v1` scope 且 dummy 端点 → `ok:true`，结果为 `{"httpStatus":0,"response":{"observation":{"code":"CANCELED","httpStatus":0,"outputs":{}}}}`。即：binding 与 scope 路径可达，失败停在远端传输层，**不产生 COMMITTED / Receipt / Commit Proof**。

3. **Owner evidence READ 可派发**：`receipt.query` / `reconcile` 不带 scope 时执行到远端并返回 `REMOTE_TRANSPORT_ERROR`（无真实 Owner 端点），说明 READ binding 已注册；且 scope 仅允许用于 typed MAS business callable。

## 对缺项的修正

- Provider v3.0.0 **二进制已包含** typed-MAS Owner mutation 与 receipt/reconcile 的私有 binding；缺的不是「新的 Provider mutation 实现/二进制」，而是：
  1. Provider 发布物（`runtime-bindings.yaml`/sidecar）尚未把这些**私有** binding 发布给 Host 消费（公开 `/2` 闭包 4/4 READ 保持不变）；
  2. Next 侧尚无 Provider Package Loader、MUTATION dispatch（`hostInvocation`）、Owner Outcome Resolver / Reconcile Coordinator（SR-007 / SR-010 / SR-011 范围）；
  3. 真实 Owner 端点与真实 5GC 栈未启动（需授权）。
- Provider 结果**永不直接报 COMMITTED**（与 Provider 文档一致）；Commit Proof 必须经 Owner Receipt/Commit Proof 读取 + exact-original Reconcile 证据链，属 SR-011 AC-011-04/05 范围。

## 边界

未启动真实 OpenAMSM/SCP/SMF/MAS；未产生真实 Owner mutation；未合并、未发布、未打 tag。本文件只证明「发布二进制已具备私有 typed-MAS binding 且强制 Host scope」。
