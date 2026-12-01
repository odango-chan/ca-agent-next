# Runtime 执行设计说明书

> 文档类型：机制设计说明书  
> 状态：**设计待评审**（CA-SL 1.6.0 Capability-first 增量设计；实施及外部发布仍 NOT_RUN）
> 文档版本：0.3.18
> 功能归属：F04 — Runtime 执行  
> 关联 SR：SR-007、SR-032    
> 全局评审范围：继承根目录 Agent.md 的 review_scope    
> 本文局部非目标：以本文范围与非目标章节为准；无额外扩展  
> 修订日期：2026-11-27\
> 适用范围：Python Runtime、Run、Callable Scope 检查、Outcome/Evidence、异步 Operation Continuation / Reconcile

关联需求项见 [IR-003](../../IR/IR%20总登记册.md#ir-003)、[IR-004](../../IR/IR%20总登记册.md#ir-004)、[IR-008](../../IR/IR%20总登记册.md#ir-008)。Host Script Execution 的 Runtime Action 边界由 Issue #49 / SR-032 追踪。

## 1. 设计目标

Runtime 是唯一执行路径的控制点，负责将已绑定 Skill 的执行意图转化为经过基本契约检查、范围检查和结果记录的 Action。Deterministic Procedure Engine 与 LLM Model Loop 是两种不同的 Action 提议来源，但不得形成两条执行或 Tool 分发路径。业务 Capability Action 与 Host Script Execution system Capability 均经过同一 Action Boundary；后者只执行当前 Skill Package Registry 中精确登记的纯本地 Script。

本 Demo 不建设独立 Skill Admission 或生产级授权体系。Runtime 仍必须检查 Action 是否属于当前 Skill 已发布 Artifact 声明的 Callable Scope，并确保两种执行模式使用相同的调用边界。

## 2. 组件边界

| 组件 | 职责 |
|---|---|
| Host / Agent Model Loop | 推理、Context 组装、Skill 选择协调、提出 LLM Action |
| Procedure Engine | 推进已发布 Artifact 中的确定性 Procedure，提出下一步 Action |
| Runtime | Run 状态、Callable Scope 检查、Action Boundary、Outcome/Evidence、异步 Operation Continuation / Reconcile |
| Plugin Manager | 将 Runtime 放行的 Tool 调用分发到对应 Plugin / Host 内建 Tools Extension |
| Tool Plugin | 执行 Operation，返回契约定义的结果 |
| Host Script Runner | 通过 Host Script Execution system Capability 执行当前 Skill Registry 中精确登记的 Script entrypoint；校验 inputSchema、transform outputSchema 或 predicate 固定 PredicateEvaluationResult / evidenceUsed 契约及资源预算 |
| Owner | 权威业务状态和最终提交结果 |

Host 不直接调用 Tool Plugin。LLM 不得绕过 Runtime，也不得自行扩大 Skill 声明的 Callable Scope、制造 Evidence 或声明 Owner mutation 已提交。

## 3. 统一 Action Boundary（CA-SL 1.6.0 唯一目标）

Deterministic Procedure 与 LLM-guided **统一提交概念 Action Request**：`runId`、`catalogGeneration`、`skillId`、`stage`、`capabilityId`、`arguments`、当前 `artifactRefs` 与 `correlation`。这些是设计级字段含义；最终 wire/DTO 精确名称由 Runtime/Compiler 正式 Schema 冻结。模型只能提出当前 Skill 已授权的业务 Capability，或调用 Host 在当前 Skill Registry 非空时提供的 `host.skill-script.execute` system Capability；绝不能指定 Callable ID、Provider、Owner alias、backendOperationId、脚本路径、Python 代码或 URL。

Runtime 分发前必须按固定顺序：

1. 验证 Run 状态、当前绑定的 Skill、固定 Catalog generation，以及当前 stage 对应合法 Procedure/LLM 执行上下文。
2. 对业务 Capability，从 **1.6.0 已发布 Artifact 的 `capabilityBindings`** 根据该 Skill/Capability ID 精确查出唯一公开 Callable；Binding 缺失、多个命中、重复归属、未授权或处于历史 API 的输入全部 fail-closed。对 `host.skill-script.execute`，不查业务 Artifact Binding，转入 Host Script Execution 专用检查：必须存在当前 Skill 固定 Package snapshot 的 scripts/manifest.yaml，且目标 scriptId 精确命中 Registry 条目。所有登记脚本均可由 LLM 调用；purpose 仅约束 Assurance Procedure / Predicate 的静态引用位置，不构成 LLM 权限过滤。任何未登记 Script ID 均 fail-closed。
3. 对 `host.skill-resource.read`，不查业务 Artifact Binding；按 F05 §2.1 校验当前 Run 固定 Package snapshot、相对路径、文本媒体类型和大小上限。该 Action 只读，不改变业务 Scope。对业务 Capability，验证其处于该 Skill 的已检查授权集合；`operation.capability` 只能使用 kind=operation，`observation.capability` 只能使用 kind=observation 且 Effect=READ。Callable 的 kind/Effect/Schema/Owner identity 来自已编译 Binding 和部署固定的正式契约，不能由模型覆盖。
4. 验证 Provider Interface 或 Owner Contract Package 的固定来源身份、Version/Publication/Manifest identity、准确 Callable exports 与 Schema；Provider 安装的 Interface snapshot/Runtime Bindings sidecar 必须与 Artifact 绑定的身份一致。缺失、版本不符、歧义、Scope 不匹配不得派发。
5. 在 Host-owned ArtifactStore 内校验本次 Invocation 的 Artifact Reference 及 Schema、Effect、deadline/budget 和 continuation 约束；**所有拒绝发生在 Plugin IPC 之前**，其 dispatch/Owner mutation 计数必须为 0。
6. 只有检查通过后，唯一 Plugin Manager 的 Tools Extension 执行内部 Callable 派发；Host Script Execution 则交给同一 Plugin Manager 下的 Host 内建 Tools Extension / Script Runner，不派发到外部 Provider。Provider 私有 backendOperationId 可由已冻结的封闭输入 discriminator 确定，不暴露给 Skill/模型，也不扩大 Scope；Owner Receipt/Commit Proof 决定状态，UNKNOWN 不能升级成 COMMITTED，Reconcile 仅 Coordinator 可按原 Invocation 私有调用。

**Action Budget 计数规则：**Host-owned per-Run `Runtime Action Budget` 是部署侧总动作上限，覆盖所有经 Runtime Action Boundary 放行的 Action：业务 Capability Action（Operation / Observation）、`host.skill-resource.read` 与 `host.skill-script.execute`。每次派发各消耗一个单位；同一次业务 Capability Action 同时消耗一个 Runtime Action Budget 单位和一个 `Contract.limits.maxActions` 单位。Host Resource Read / Script Execution 只消耗 Runtime Action Budget，不消耗 `limits.maxActions`；后者只统计业务 Capability Actions。`operation.script`、Predicate evaluator Script 和 LLM 直接 Script 调用各按一次 Script Execution 计数。Host / Deployment 可收紧总预算，Skill 不得放宽。内部纯阶段推进不额外计数。

**历史审计边界：**旧 v1alpha5 Artifact 曾只导出 Callable allowlist、不序列化作者 Capability ID，旧 `mas::CALLABLE` 不等于新规范。此事实仅用来解释旧版本无法作为 1.6.0 Runtime 输入；不得据此删除/跳过新 Artifact `capabilityBindings`，不再以旧 dependencyClosure 的字段布局定义当前 Runtime DTO。

### 3.1 Skill Result 不属于 Action Boundary

Skill Invocation 正常完成后，Skill Result 作为调用方发起的同一 Skill Request 的返回值，不是 Action Request、Capability invocation、Runtime dispatch 或 Provider Effect；它不通过 F04 Action Boundary，也不消耗 Runtime Action Budget。

**这不影响执行过程中的 Action 门禁。**Skill 调用 READ Tool、Script、Resource Read 或任何业务 Capability 时，仍走唯一 F04 Action Boundary，继续执行授权、预算、Schema、Evidence 与 Owner Outcome 检查；不能用最终返回值绕过实际 Action 的检查。

IR-010 首期采用 Host 顺序 Skill Request：Intent、Business、可选 SR-036 各自的正常 Result 返回调用方 Host；业务 Skill 已终结后，Host 才根据带权威 READ 来源的结果判断是否开启 SR-036，不恢复业务 Procedure。CA-SL 1.6.0 不提供嵌套 Procedure/Skill Call、wait/await 或自定义 return Node，不允许将后继调用构造为业务 Capability 或脚本 Action。外部 Request 仍由根 Host 依 F05 response obligation 最终履约一次；失败、取消/超时经原 root Run 与各 Request 关联传播。普通 Skill Result 不能作为 Owner COMMITTED 证明，也不能创建新的外部 response obligation；真实业务 READ/MUTATION 仍通过本 F04 统一 Action Boundary。完整接口语义与 P1 缺口见 F01 §5.7、SR-035 §2.3。

## 4. 两种执行模式

### 4.1 Deterministic

前提是 Skill 发布包包含有效 Assurance Artifact，且该 Artifact 已由外部 Compiler 构建并发布。Procedure Engine 只消费已发布 Procedure，不调用 Compiler，不重新做 Procedure Graph 验证。它推进 Procedure 并通过统一 Action Boundary 执行其中的 Action。Procedure 的 precondition、operation、observation、postcondition 阶段以正式 **CA-SL 1.6.0** 和新 Compiler 发布契约为准；Operation / Observation 是阶段而非对外 Operation ID。

### 4.2 LLM-guided

没有 Assurance Artifact 的 Skill 只能使用 LLM-guided。有有效 Assurance Artifact 的 Skill 也可以使用 LLM-guided，但仍然受该 Skill 的 Callable Scope、Context 和 Runtime Action Boundary 约束。LLM 提出的 Action 不编译成临时 Procedure，不为每个 Action 调用 Compiler。

对于没有 Assurance 的 Skill，业务 Capability Scope 仍为空；模型可生成指导答复或请求澄清。若 Package 包含非空 scripts/manifest.yaml，Host 即提供 `host.skill-script.execute` system Capability，供 LLM 调用当前 Skill Registry 中登记的脚本。该系统能力只允许调用当前 Skill 的精确 Script ID，不增加业务 Capability Scope。模型文本、已安装的 ToolCatalog 和 Plugin 列表均不能赋予业务调用权限。若模型提出未授权业务 Tool Action、未登记 Script ID 或任意代码/路径，Runtime 在 dispatch 前拒绝并记录诊断。

Deterministic Procedure 的 `operation.script`、Predicate evaluator 与 LLM Script Action 使用相同的 Registry、脚本字节、输入/输出契约和 Host Script Runner。LLM 可按 Script ID 调用当前 Skill Registry 中登记的全部 transform / predicate Script；Predicate Script 的直接 LLM 调用只返回普通计算结果，不替代 Assurance Predicate 阶段，不产生 Evidence。两种模式共享同一个 Runtime Action Boundary、Plugin Manager 和 Script Runner；只有业务 Capability Action 产生 Owner Outcome / Evidence，纯 Script 不产生业务提交证明。

## 5. Run、Context 与来源

Host 为每次新业务执行创建 Run，维护 Event 来源、选定 Skill、Catalog generation、Context 引用、响应义务和交付状态。Continuation 必须依据精确关联恢复原 Run，不得被当成新业务 Event 重新选择 Skill。

Context 中区分：

- Event：外部 Push 输入。
- Tool READ：带来源的 Pull Observation。
- Owner Receipt / Commit Proof：业务执行 Evidence。
- 模型生成文本：推理产物，不是 Observation，也不是 Owner 事实。

Tool 返回成功或 HTTP 2xx 不能自动等价于业务 COMMITTED。具体提交语义由 Owner 发布的 Receipt/Commit Proof 契约决定。

## 6. 异步 Operation Continuation 与 Reconcile

异步完成与恢复是 Host / Runtime 对 Operation continuation 的内部处理，不是 CA-SL Skill 层 Wait / await / polling 语法。Runtime 将 continuation 与原 Run 关联；恢复消息必须匹配原始 Run、业务身份和 continuation generation；不能用 HTTP/2 stream ID 替代 Run ID。重复或过期消息不能唤醒新的 Run，也不能重复执行 mutation。

Owner 返回 UNKNOWN 时必须保留 UNKNOWN，并按 Owner 契约执行后续查询或 Reconcile；任何映射都不得把 UNKNOWN 提升为 COMMITTED。传输成功、响应已发送或 Delivery 成功都不能替代 Owner 提交证明。

具体状态机和 Owner Receipt 结构由 Owner Contract Package 定义；Provider Runtime Bindings 只声明 Provider 如何定位并返回该 Receipt，不得重定义其字段和状态。Runtime 不自行发明业务状态枚举。

对于 exact-original Reconcile，Runtime 必须从已验证 sidecar 的 Mutation `commitProof.reconcile.bindingId` 派生 internal-only Reconcile binding 集合；普通 Skill/LLM Action 即使在 frozen Artifact exports 中包含该 READ export，也必须在 Provider IPC 前以 `INTERNAL_RECONCILE_ONLY` 拒绝且零 Provider IPC。只有 Reconcile Coordinator 的内部专用入口可以使用原 originalInvocationId、原 Run Owner scope 调用该 binding；缺失、重复或非 READ target 在 Provider package load 阶段 fail-closed。

## 7. 失败语义

Skill/Artifact 无效、Callable Scope 不匹配、普通 Skill 调用 internal-only Reconcile（`INTERNAL_RECONCILE_ONLY`）、Schema 不匹配、Plugin 不可用、IPC 失败、continuation 关联失败均必须产生明确诊断。失败不得伪造 Owner 结果、猜测目标 Run 或自动执行未经声明的替代 Action。

## 8. 验收要求

- Deterministic 和 LLM-guided 两种模式都经过同一 Action Boundary。
- LLM 可通过 F05 定义的 `host.skill-resource.read` 按需读取当前 Skill Package snapshot 中的 schemas/、scripts/manifest.yaml、scripts/ 源码和 references/；可通过 host.skill-script.execute 调用当前 Skill Registry 中登记的全部 transform / predicate Script；LLM 与 Assurance 共用同一 Script Runner，不设置额外开关或逐脚本标记。
- Script Action 只能使用 scriptId + JSON input；任意路径、代码、模块名、函数名、命令和其他 Skill 的 Script ID 均拒绝。
- Script 输入/输出按 Registry 引用的 Schema 校验；Script 不得产生外部副作用或替代业务 Capability。
- LLM 无法直接访问 Plugin，也无法扩大 Skill 声明的 Callable Scope。
- READ Observation 与 Owner Mutation Evidence 有明确来源。
- UNKNOWN 不得变成 COMMITTED。
- 重复或过期 continuation 不得导致重复 mutation。
- Runtime 的每个拒绝路径都有可断言的错误和自动化测试。

以上是 Demo 功能正确性要求，不是生产级安全或可靠性资格声明。




## 9. 功能归属与需求追踪

本说明书属于 F04，主要需求为 SR-007。Run/Continuation 的协议身份由 F05/F06 的集成设计补充；Owner Receipt/Commit Proof 的权威字段由 EC05 Owner Contract Package 定义，Provider Runtime Bindings（EC03）只提供私有调用映射和 Receipt 定位。Runtime 只消费并解释，不复制 Owner 私有状态映射。Tool Provider 与 Plugin Manager 的消费边界见 [F03.05 Tool Interface 与 Provider 集成设计](../F03-Plugin平台/Tool%20Interface%20与%20Provider%20集成设计说明书.md)。

### 既有执行内核边界

现行 ca-runtime 的 RuntimeHost.v1、ProviderBinding、请求重放、Outcome 与执行期 Predicate 具有独立实现基线。Next 沿用结果和证据语义，业务 Skill 选择在宿主完成。SR-022 负责核对出入参、实现和证据。 详见[分仓证据](../../参考与审计/跨仓设计资产迁移与一致性审计.md)。


## 10. Capability Action Boundary

### 10.1 作者侧 Action

1.6.0 编译 Procedure 的外部阶段以 Capability ID 为入口。Runtime Action Request 的概念输入为当前 Run、Node/Stage、Capability ID 和具名 arguments；不接受模型提供 Callable ID、Owner alias、backendOperationId、URL 或 Provider 选择参数。

### 10.2 内部绑定与派发

Runtime 从当前 Artifact 的 capabilityBindings 中按 Capability ID 解析唯一 Callable；再执行当前 Run 的精确 Callable allowlist、Package identity、kind、Effect、Input Schema、HostInvocation、Scope、deadline 和 budget 校验。通过后才交给唯一 Plugin Manager 的 Tools Extension / ProviderV2 Driver。Callable ID 仅用于内部 dispatch、Trace 和诊断。

- Operation Stage 只接受 kind=operation；Effect 可为 READ 或 MUTATION，由 ToolCatalog 决定。
- Observation Stage 只接受 kind=observation 且 Effect=READ。
- Capability 无绑定、多重绑定、重复归属、阶段 kind 不匹配、Schema 不匹配或依赖包身份不一致，均 fail-closed。
- Provider 可在一个 Callable 内部按封闭 Schema selector 选择私有 backendOperationId；Runtime / LLM 不参与该选择。

### 10.3 Host Script Execution

Host Script Execution 是 Host-owned system Capability `host.skill-script.execute`，由现有 Plugin Manager 下的 Host 内建 Tools Extension 实现；不新增 Plugin Manager、Tool Registry 或第二条 IPC。它不是 Owner / Provider 业务 Capability，不进入 Contract.capabilities，也不占用外部 Capability Binding。

Action 输入固定为 `scriptId` 与 JSON `input`。Runtime 必须校验当前 Run / Skill / Package snapshot、Script Registry 条目、输入 Schema、deadline / budget；Script Runner 解析 manifest 中的精确 file / entrypoint。`purpose=transform` 执行后按 Registry `outputSchema` 校验；`purpose=predicate` 不声明 `outputSchema`，按 CA-SL 1.6.0 固定 PredicateEvaluationResult 契约校验，并核验 `evidenceUsed` 仅引用本次 Host 注入的 Evidence projection。LLM 直接调用 Predicate Script 时 Evidence projection 为空。每次 Script Execution（包括 Procedure transform、Procedure Predicate evaluator 与 LLM 直接调用）各消耗一个 Host-owned per-Run Runtime Action Budget 单位；该预算与 `Contract.limits.maxActions` 分离，后者只统计业务 Capability Actions。Host Runtime Action Budget 同时约束 `host.skill-resource.read`；Skill 不得放宽 Host / Deployment 上限。模型不得提交 file、entrypoint、源代码、模块、命令或任意路径。

Deterministic Procedure 的 `operation.script` 使用同一 Runner，Script ID 由已编译 Procedure 固定；LLM-guided 可以按 Script ID 调用当前 Skill Registry 中登记的全部脚本，包括 Predicate Script。Predicate Script 的直接 LLM 调用不会触发 Procedure 路由，也不会产生 Evidence。所有脚本只允许纯本地计算，禁止网络、任意文件系统、子进程、环境秘密、时钟、随机数、动态加载、Tool / Capability 调用和外部副作用。需要业务副作用必须调用正式业务 Capability。

Demo 的入口 allowlist、JSON Schema、超时和资源上限是功能边界，不声称构成生产级恶意代码沙箱或 Admission。

### 10.4 Host Skill Resource Read

`host.skill-resource.read` 是 Host-owned 只读 system Capability，经过统一 Runtime Action Boundary 和 Host 内建 Tools Extension 执行。请求只有 Package-relative `path`；当前 Run 的 Skill ID 和 Package snapshot 由 Host 绑定，模型不能指定其他 Skill / generation。允许根目录、相对路径、UTF-8 文本、1 MiB 上限、响应字段和拒绝诊断均以 F05 §2.1 为唯一权威，本节不复制第二份格式定义。

Runtime 必须拒绝 Package 外路径、路径穿越、绝对路径、符号链接逃逸、缺失文件、超限或非文本资源；拒绝发生在资源读取前，不访问宿主任意文件系统。Resource Read 是只读 system Capability，不进入业务 Capability Binding / Scope，也不产生 Owner Outcome / Evidence。

### 10.5 Reconcile

MAS.RECONCILE 不是 Skill-facing Capability.普通 Skill / LLM Action 必须在 Provider IPC 前拒绝并返回 INTERNAL_RECONCILE_ONLY；Runtime Coordinator 仅按原 Mutation 的 originalInvocationId、Scope 和 Correlation 使用内部 Reconcile 绑定。该约束不改变 Owner Receipt / Commit Proof / UNKNOWN 语义。

### 10.6 版本边界

上述 Capability Action 只适用于 CA-SL 1.6.0 及其新 Runtime Artifact。历史 v1alpha5 Artifact 仅留档，新 Runtime 一律拒绝；Next Runtime 当前未实现本节目标。

**1.6.0-only 设计评审硬门槛：** 新 Runtime 只加载 1.6.0 Artifact，不加载旧 v1alpha5，不兼容、混合或 fallback。 此章节仅描述目标设计，外部代码/Release/E2E 均 NOT_RUN。


## 修订记录



| 日期 | 版本 | 修订者/模型 | 章节 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|---|---|
| 2026-11-25 | 0.1.0 | 历史修订者/模型未记录 | 原始设计全文 | 既有功能机制设计基线；逐章历史记录未建立 | 原文档未记录历史作者，本轮不臆造 | PR #1 |
| 2026-11-25 | 0.2.0 | GPT-6.2（ChatGPT） | 第 1～8 章 | 归入对应 Feature 并补充外部能力边界 | 按 F04 归档，固定两种执行模式共用的 Action Boundary、Run 和 Owner Outcome 语义 | F04；SR-007；EC03/EC05；PR #1 |
| 2026-11-25 | 0.2.1 | 未记录 | 全文 | 刷新需求追踪、目录或证据引用 | 对齐最新分支与 IR/SR 基线 | 见关联 SR |
| 2026-11-25 | 0.2.2 | Codex / GPT-6 | 既有执行内核边界 | 合并有效边界与分仓证据入口 | 跨仓设计移交 | IR-006 |
| 2026-11-25 | 0.3.0 | GPT-6.2（ChatGPT） | 第 3、6、9 章 | 区分公开 Interface Package、Owner Contract Package 与 Provider Runtime Bindings 的权威边界 | 对齐 ca-client-tools v1.2.0 与 Owner v1alpha4 的实际发布结构 | IR-006 · SR-015 · Issue #12 |
| 2026-11-25 | 0.3.1 | GPT-6.2（ChatGPT） | 第 3 章 | 明确 Provider Interface 与 Owner Contract 是两个 Callable/Schema 来源，MAS `mas::` 引用只从 Owner snapshot 解析 | 修正 Runtime 把 Owner Callable 误认为 Provider Interface Package 导出的歧义 | IR-006 · SR-015 · Issue #12 |
| 2026-11-25 | 0.3.2 | GPT-6.2（ChatGPT） | 第 3 章 | 明确冻结 v1alpha5 Artifact 不携带 dependency snapshotDigest，Owner version pin 由 Provider sidecar / 部署配置提供 | 防止 Runtime 宣称逐 Skill 字节级依赖锁 | IR-006 · SR-015 · Issue #12 |
| 2026-11-25 | 0.3.3 | GPT-6.2（ChatGPT） | 第 3 章 | 补充 provider.yaml interfaceSnapshotDigest 对 Provider Interface snapshot 的部署级校验 | 与 Owner sidecar 的部署 pin 一起闭合 Provider / Owner 两类依赖 | IR-006 · SR-015 · Issue #12 |
| 2026-11-25 | 0.3.4 | Codex / GPT-6 | 正文 | §4.2 明确未声明 Callable 时的运行行为 | 消除执行歧义并同步中央设计 | Issue #12 |
| 2026-11-26 | 0.3.5 | GPT-6.2（ChatGPT） | §3、§6、§7 | 明确 frozen v1alpha5 Capability ID 不进入 Runtime Artifact/Scope，并补齐 sidecar Reconcile internal-only 的 Runtime 保证 | 对齐 F03.05 的 Callable allowlist、Owner membership/Effect 与 exact-original Reconcile 边界 | IR-006 · SR-015 · Issue #12 |
| 2026-11-26 | 0.3.6 | GPT-6（ChatGPT） | 新增 1.6.0 目标章节、状态及修订记录 | 移植一对一 Binding / Selector / Action 设计并标为待评审 | 无旧版兼容或产品完成承诺 | Issue #40；SR-029 |
| 2026-11-26 | 0.3.7 | GPT-6（ChatGPT） | 核心规范与验收章节 | 以唯一 1.6.0 Capability Action Request 重写 §3，旧 Callable-only Runtime 降为历史审计 | 消除 §3 与 §10 规范相互否定，明确 dispatch 前 fail-closed 顺序 | Issue #12/#40；SR-007；SR-029 |

| 2026-11-26 | 0.3.8 | GPT-6（ChatGPT） | 最终一致性复评 / 规范性描述 | 更新规范性 Capability Action Boundary 修订日期和 Release/SourcePath 责任追踪 | 消除 1.6.0 与历史 Development 的模糊措辞，修正后续评审的可执行门槛 | Issue #12/#40；PR #46 |
| 2026-11-27 | 0.3.9 | GPT-6.2（ChatGPT） | §1～4、§8、§10 | 增加 Host Script Execution system Capability，统一 LLM / Procedure Script Runner、Package snapshot 与 Registry 校验 | 使无 Assurance Skill 可使用共享脚本，同时禁止任意 Python 执行和业务副作用绕过 | Issue #49；IR-008；SR-032 |
| 2026-11-27 | 0.3.10 | GPT-6.2（ChatGPT） | §3、§4、§8 | 将 Host Script Execution 的 Host 配置门禁明确为 `scriptExecution.llmEnabled`，默认 false，并与 Registry `llmInvocable` 同时校验 | 消除 Action Boundary 对 Host policy 的抽象依赖，固定可执行条件 | Issue #49；IR-008；SR-032 |
| 2026-11-27 | 0.3.11 | GPT-6.2（ChatGPT） | §3、§4、§8 | 删除 `llmInvocable` 与 `scriptExecution.llmEnabled`，LLM Action 可调用当前 Skill Registry 的全部登记脚本 | 统一 LLM / Procedure / Predicate 的脚本执行入口与可用脚本集合 | Issue #49；IR-008；SR-032 |
| 2026-11-27 | 0.3.12 | GPT-6.2（ChatGPT） | §3 | 澄清 Host Script system Action 的可用性表述，明确由 Host 在当前 Skill Registry 非空时提供 | 避免将 Action 暴露条件误读为 LLM 自行决定或额外授权开关 | Issue #49；IR-008；SR-032 |
| 2026-11-27 | 0.3.13 | GPT-6.2（ChatGPT） | §2～§4、§6、§8、§10 | 明确 Skill 层没有 Wait / await / polling，Runtime 仅处理异步 Operation Continuation；LLM 可调用全部登记 Predicate / Transform Script；新增 Host Resource Read 的 Action Boundary | 恢复既定异步职责边界，修复 Predicate Script 与 LLM 能力矛盾，接通 F05 资源读取契约 | Issue #49；IR-008；SR-032 |

| 2026-11-27 | 0.3.14 | GPT-6.2（ChatGPT） | §10.3、修订记录 | 明确 Transform Script 通过 Registry outputSchema 校验，Predicate Script 使用固定 PredicateEvaluationResult / evidenceUsed 契约，不声明 outputSchema | 对齐 CA-SL §8.2～§8.4，避免 Host Runner 对两类 Script 使用错误的输出校验方式 | Issue #49；IR-008；SR-007/032；PR #52 |

| 2026-11-27 | 0.3.15 | GPT-6.2（ChatGPT） | §10.3、修订记录 | 明确 Script Execution 各调用计入 Host per-Run Runtime Action Budget，并与只统计业务 Capability Actions 的 Contract.limits.maxActions 分离 | 避免 LLM / Procedure 重复调用 Script 绕过 Host 预算，且与 F05 Resource Read 预算口径一致 | Issue #49；IR-008；SR-007/032；PR #52 |

| 2026-11-27 | 0.3.16 | GPT-6.2（ChatGPT） | §3、§10.3、修订记录 | 定义 Host per-Run Runtime Action Budget 对业务 Capability、Resource Read 与 Script Execution 的计数边界，并与 Contract.limits.maxActions 分离 | 防止 Host 系统动作绕过统一预算，同时避免将纯 Script / Resource Read 错计为业务 Capability Actions | Issue #49；IR-008；SR-007/032；PR #52 |

| 2026-11-30 | 0.3.17 | GPT-6.2（ChatGPT） | Request / Result 约束、修订记录 | Skill Result 直接返回同一个 Skill Invocation Request；不新建独立通道、Action 或外部响应义务 | 对齐 IR-010 的直接返回方案，保留 SR-002 初始接口与实际验收边界 | IR-010；SR-034/035；F01/F04；PR #170 |

| 2026-11-30 | 0.3.18 | GPT-6.2（ChatGPT） | §3.1、修订记录 | 规范首期 CA-SL 1.6.0 兼容的 Host 顺序 Skill Result 返回；业务 Skill 不挂起/恢复，无嵌套 Skill Call；真实 READ/MUTATION 仍过 F04 | 保护 Procedure 语法不被 Host 编排误用为 Capability Action | IR-010；F01/F02/F10；SR-034/035/036；PR #170 |
