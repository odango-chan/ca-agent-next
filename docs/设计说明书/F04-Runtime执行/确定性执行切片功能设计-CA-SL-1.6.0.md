# F04：CA-SL 1.6.0 确定性执行切片——功能级详细设计

> 类型：F04 补充功能设计（首轮实施用；不替代 F04 总设计、SR-007 完整双模式要求或正式 Compiler/Owner Schema）
> 状态：DESIGN_PROPOSED / IMPLEMENTATION_IN_PROGRESS / SYSTEM_E2E_NOT_RUN（Demo 边界已收敛，见 §0）
> 日期：2026-12-07
> 全局评审范围：继承根目录 Agent.md 的 review_scope  
> 本文局部非目标：详见第 1 节非目标清单，实施仅限确定性 Runtime 切片  
> 基线：`ca-agent-next main@05319caf36e14f24c170d7a5c960777824f56e1f`
> 目标：非意图 Piggyback 请求驱动的同一 UE/PSI PDU Session Create → Modify（QoS）→ Release
> Demo 边界跟踪：[#213](https://github.com/odango-chan/ca-agent-next/issues/213)；执行闭环 [#214](https://github.com/odango-chan/ca-agent-next/issues/214)；Assurance 集成 [#215](https://github.com/odango-chan/ca-agent-next/issues/215)；Procedure 语义 [#216](https://github.com/odango-chan/ca-agent-next/issues/216)

## 0. Demo 执行边界与生产加固非目标（2026-12-07 收敛）

本节由 [#213](https://github.com/odango-chan/ca-agent-next/issues/213) 引入，用来把"当前 Demo 必须证明什么"与"生产化才需要什么"分开。**本节的收敛不放宽任何业务、授权或 Owner Outcome 要求**；Create / Modify / Release 的真实 E2E 验收标准与 #197 原目标完全不变。

### 0.1 当前 Demo 必须做到（Gate）

| # | Demo 要求 | 说明 |
|---|---|---|
| D-1 | Run、Cursor、Invocation 状态常驻当前进程 | 进程内 Run 即可；不要求跨进程共享 |
| D-2 | **In-memory** Invocation Journal | `InMemoryInvocationJournal` 是 Demo 的默认与唯一必需实现 |
| D-3 | Mutation **派发前**记录 original Invocation | 顺序不可倒置；记录失败则不得派发 |
| D-4 | 同一 Run 内同一逻辑 Mutation 不重复派发 | 重入同一 Node/Stage 复用同一个 originalInvocationId |
| D-5 | Owner Receipt + Commit Proof 正确匹配才 COMMITTED | 按已发布 Owner 1.6.0 契约逐字段核对 |
| D-6 | UNKNOWN fail-closed | 停止该 Run，保留诊断身份；**不盲目重试、不继续后续阶段** |
| D-7 | Scope / Capability / Callable / 业务参数严格校验 | 全部在派发前完成；Gateway 不得自造或放宽 Scope |
| D-8 | 正确区分 READ Observation 与 MUTATION COMMITTED | READ 不进 Mutation Journal，也不产生 COMMITTED |

### 0.2 生产加固（**不是**当前 Demo 的 Gate）

下列能力属于未来生产化，当前 Demo **不要求**，也不得作为验收前置条件：

- SQLite / 数据库型 Journal；
- `fsync` / crash-safe append-only 持久化；
- 进程 kill/restart 后的自动恢复；
- 跨进程 Replay；
- 自动跨进程 Reconcile；
- HA、分布式锁、集群调度、独立 Journal 服务。

进程退出后未完成的 Demo Run **允许失效**。UNKNOWN 之后允许**人工**核对 Owner 状态，但人工结论不得静默转化为新的 Mutation。

### 0.3 既有实现的归类（不删除、不阻塞）

| 既有实现 | 归类 | 本 Demo 处理方式 |
|---|---|---|
| PR [#209](https://github.com/odango-chan/ca-agent-next/pull/209) in-memory Journal + Owner Outcome | **Demo Required** | 保留，作为默认路径 |
| PR [#210](https://github.com/odango-chan/ca-agent-next/pull/210) journal-before-dispatch Gateway | **Demo Required** | 保留；Scope 必须由调用方传入已派生值 |
| PR [#211](https://github.com/odango-chan/ca-agent-next/pull/211) exact-original Reconcile | **可选加固 / Production Hardening** | 保留实现；**不在 Demo 正常路径必需** |
| PR [#212](https://github.com/odango-chan/ca-agent-next/pull/212) crash-safe append-only Journal | **Production Hardening（可选）** | 保留实现与 PR，**移出 Demo 关键路径**；不作为前置依赖 |
| PR [#208](https://github.com/odango-chan/ca-agent-next/pull/208) generic Runner | **Demo Required**（语义需按 #216 收敛） | 保留并修正语义 |
| PR [#207](https://github.com/odango-chan/ca-agent-next/pull/207) validated Assurance | **Demo Required**（按 #215 补齐集成） | 保留并补齐 |
| PR [#204](https://github.com/odango-chan/ca-agent-next/pull/204) / [#205](https://github.com/odango-chan/ca-agent-next/pull/205) Artifact 索引与预检 | **Demo Required** | 保留 |

**不因本节而合并、关闭或删除任何上述 PR。** #211 / #212 的实现保留价值：它们证明过更严格的路径可行，只是不构成 Demo 的准入条件。

### 0.4 与 §5～§7 的关系

- §5.3/§5.4/§5.5 的接口与不变量仍然有效，但**持久化强度**按 §0.2 降级为进程内。
- §7 测试矩阵按层标注：`Unit` / `Mock E2E` / `Provider-Owner 集成` / `Real 5GC E2E`。四层不得互相冒充。
- §0.5 固定了复评提出的三处实施前必须钉死的细节（Procedure 形态、ActionBoundary 扩展方式、预算计数点），以它为准。
- §0.6 澄清三处与当前代码现状的差异（CEL 为注入端口、event 向量为 fixture、Journal 为新增模块），避免实施时误引入未锁定依赖或误判已完成。
- 真实 E2E 的验收标准**不变**：同一 SUPI/PSI/generation 的 Create → Modify(QoS GBR/MBR) → Release，含 N1/N2/PFCP/Receipt/Run/Response 证据。

## 0.5 实施前必须钉死的三处细节（复评 P1 收敛）

以下三点在原 §5.3/§5.4 中描述与实际已发布契约或现有代码不一致，照原样实施会返工或
被迫软化 Gate。此处以**正式契约**为准固定口径，§5.3/§5.4 以本节的表述为准。

### 0.5.1 已编译 Procedure 的真实形态，以及"阶段正常推进"的唯一判据

`procedure.json` 的实际结构（Compiler v3.0.0 `internal/sl16/build.go` 的
`procedureJSON`，以及 `internal/sl16/procedure.go`）：

```jsonc
{ "start": "<node-id>",
  "inputs": { "<name>": "<context-expr>" },      // 可选
  "nodes": { "<node-id>": {                       // 每个节点至少一个阶段
      "precondition":  { ... },                   // 四个字段全部可选
      "operation":     { ... },
      "observation":   { ... },
      "postcondition": { ... } } } }
```

- **不是**每个节点都有四阶段：`node` 只要求 `minProperties: 1`。
- 阶段推进 = **节点内固定顺序 + 作者显式 `routes`**
  （`producer_flow.go` 的 `nodeStages`：precondition→operation→observation→postcondition，
  阶段间默认连边 `produces: true`）。跨阶段跳转**只**由 `routes` 决定。
- route 的 outcome 词表是**固定的**，Runtime 不得自造公开词表：
  `precondition` / `postcondition` 的正常结果是 **`PASS`**；
  `operation` / `observation` 的正常结果是 **`SUCCEEDED`**。
  其余 outcome 值即非正常路径。
- 终态目标合法存在（dangling route / terminal target 由 graph check 报告即可），
  这决定"节点耗尽"与 `GOAL_PASS` 的语义。

因此 `WAITING / ADVANCE / REJECTED / FAILED / GOAL_PASS` 这类命名**仅为 Host 内部
概念**，不外泄为契约词表；判断"阶段正常推进"的唯一依据是上面那组
`PASS` / `SUCCEEDED` 字符串。

### 0.5.2 "扩展 ActionBoundary"是跨模块契约扩展，不是加字段

现状（`runtime/action.py`）：

- `ActionScope.for_skill()` 在 candidate `has_assurance is not False` 时**直接
  `raise ValueError`**（不是返回空 Scope），且 `business_capabilities` 恒为
  `frozenset()`。
- `ActionRequest` 只有 `run_id / catalog_generation / skill_id / capability_id /
  arguments / correlation_id`，**没有** stage、kind、Effect、ArtifactRef、
  Owner session scope、deadline、budget。
- `ActionOutcome` 只有 `observation / rejected / failed`。

结论：正式 Assurance 分支需要**显式扩展** `ActionScope`（新增从已验证 Assurance
派生受限 Scope 的构造入口）、`ActionRequest`（新增上述字段）与 `ActionOutcome`
（新增 UNKNOWN 与 Owner outcome 载体），并保持**同一个** `ActionBoundary` 类，
不得并列第二 Dispatcher。该扩展需要独立的兼容性设计（现有 `for_skill()` 调用方
行为必须不变），不能以"增量"轻描淡写。

### 0.5.3 预算的计数点（唯一权威指向 F04 总设计，不在此重述矩阵）

必须钉死以下三问，否则 §7 的 "Replay=0 新增 mutation" 无法判定：

| 问题 | 口径 |
|---|---|
| 何时计数 | 通过**全部 pre-dispatch 校验**且**已创建 Journal 记录**之后、调用唯一 PluginManager **之前**预占 |
| 被 `ActionBoundary` 拒绝的请求 | **不计入** |
| 结果为 `UNKNOWN` 的动作 | **计入**（可能已到达 Owner，重试会重复消耗） |

理由：若拒绝也计数，重复 continuation 会先把预算耗光，后续合法动作被误拒，测试会把
这种误拒误判为"幂等成功"。计数矩阵本身以 F04 总设计对应章节为唯一权威，本节只固定
这三个边界点。

### 0.6 与当前代码现状对齐的三点澄清（复评 P2 收敛）

复评指出 §5.1/§5.2/§4 的若干表述与仓库现状不完全一致，照此实施会误引入未锁定依赖
或误以为某项能力已就绪。此处以现状为准固定表述。

#### 0.6.1 CEL / CheckedExpr 在本阶段是**注入端口**，不是内置运行时

`skills/resolver.py` 的 `WhenEvaluator` 是**注入 Protocol**，注释已写明「正式实现
（AC-006-05 / 1.6.0 CheckedExpr）在导入时反序列化一次」。而 `uv.lock` 中**没有**
`cel-expr-python` / `protobuf`——SR-013 §2 记录的 Python PoC 环境不在本仓依赖内。

因此：

- 本阶段一切 `when` 求值仍走注入端口，测试用 fixture 求值器
- **正式 CEL 运行时是外部依赖**，接入它需要先走依赖评审并锁定，不能在本阶段顺手加入
- §5.1/§5.2 中「Catalog 构造一次 CEL Program」应理解为「构造一次**已校验的
  WhenProgram 投影**」，其执行器由外部注入

#### 0.6.2 `event.type` 选择向量是 fixture 测试向量，不是真实事件契约

§5.2 给出的三条件向量（`event.type` 等）来自注入 fixture，而 `EventEnvelope` 实际字段是
`protocol_identity / correlation_id / event_id / event_type / payload /
business_metadata / artifacts`，`RunFacts.node_position` / `wait_position` 目前也由
fixture 提供。

因此：

- 这些向量必须标注为 **`TEST_FIXTURE_ONLY`**，不得作为真实 3GPP 事件契约引用
- typed input 需要扩展 `SchemaQualification`（当前只有 `kind + diagnostic`），
  这属实施期工作，不在本设计文档内假定已完成

#### 0.6.3 Journal 的持久化落点在本阶段是**新增模块**，不是复用既有存储

`§4` 提到「复用 Host 已有持久化边界」，但本仓 `src/ca_agent_next/runtime/` 原本只有
`action.py`，**没有任何 durable store**。

因此：

- Demo 阶段的 Journal 是 `runtime/invocation_journal.py` 的 `InMemoryInvocationJournal`
- 崩溃安全版本是 `runtime/durable_journal.py`（append-only fsync JSONL），
  按 §0.3 归类为 **Production Hardening**，不在 Demo 关键路径
- 不新建第二个业务数据库，也不把上述模块描述成「复用既有存储」

以上三点均不改变 §0.1 的 Demo Gate 与 §5 的不变量，只是把「已实现 / 待注入 /
属加固」三者分清楚。

## 1. 功能目标与阶段决策

本阶段只做**确定性执行**：Host 按正式已发布 1.6.0 Runtime Artifact 选择并运行一个 Skill 的 Procedure，通过既有 Action Boundary、唯一 PluginManager、Provider 和 Owner 完成动作。输入为 3GPP/Nsmf 业务事件，而不是 LLM 推导出的自然语言 Intent。

**保留** [F04 总设计](Runtime执行设计说明书.md) 和 [SR-007](../../SR/SR-007-统一运行时动作边界与双执行模式.md) 的最终双模式架构；本阶段不实施 SR-007 的 LLM 动态动作提议、两模式等价性实验或 LLM 专用 Resource Read。将来接入动态模式时只增加 Action 提议来源，**不得复制** ActionBoundary、PluginManager、Owner Outcome 或 Tool 路由。

明确不做：Intent/file_transfer、动态编排、`ca-runtime-next` Python-native Procedure、老版本迁移、第二个 Runtime/Manager/Registry、将业务 PDU 分支硬编码到 Host、伪造新的 MAS API、修改 OpenAMSM 上游、打标签或发布生产级资格。

## 2. 现状、缺口与代码归属

| 功能 | 已有基线 | 仅本阶段要补的缺口 | 不允许的替代方式 |
|---|---|---|---|
| Package 导入 | `skills/importer.py`：SKILL.md-only、PackageSnapshot、Script Registry 基础验证 | 导入正式 Compiler `/2` Manifest + Runtime Artifact、校验同批 Skill/依赖闭包，生成已校验的 Assurance 投影 | 从作者侧 `assurance/*.yaml` 在 Host 中编译；损坏产物降级为无 Assurance |
| Catalog | `skills/catalog.py`：候选激活、不可变 generation、原子替换 | 驻留编译后的 Procedure/when/Bindings/依赖身份，与 generation 同步固定 | Event 热路径解析文件或再调用 Compiler |
| Resolver | `skills/resolver.py`：选择、幂等、精确 continuation；资格与 when 由注入 Provider 提供 | 对正式 Artifact 接通 RequestSchema 资格、CheckedExpr/DescriptorSet 与 Python CEL；Typed input 按正式 Schema 构造 | Event→Skill 固定映射；当 when 出错时退回模型/其他候选 |
| Runtime Action | `runtime/action.py`：最小只读 Scope + 单 PluginManager 派发 | 扩展同一个 Boundary，支持 Assurance Scope、Stage、Effect、Schema、Artifact/Owner identity、预算和受控 Mutation | 新建第二个 Action Dispatcher；把 READ Driver 的 Effect 检查简单放宽 |
| Provider | `plugins/provider_v2.py` 当前公开 Driver 只派发 READ；PR #202 增加 Codec Gate | 经正式已发布私有 MAS 绑定/typed handler 接入受限 mutation，保留同一管理与 IPC 生命周期 | 从 Skill 或 LLM 传 private backendOperationId；以 IPC ok 判定 COMMITTED |
| Run 与 Host | SR-006 Run/Continuation，Host response/delivery 模块 | 组合根连接 Importer→Catalog→Resolver→Runner→ActionBoundary→Host outcome；持久 Invocation Journal | 仅运行 `examples/codec_read` 后宣称系统 E2E |
| Procedure Runner | 尚无正式确定性 Procedure 执行器 | 在 `src/ca_agent_next/runtime/` 增补通用 Runner 与测试 | 按 `create/modify/release` 写三份业务硬编码执行器 |

PR [#202](https://github.com/odango-chan/ca-agent-next/pull/202) 是在途的 Codec READ/Host Gate 增量，仍须单独复核/集成；此设计**不以其已合并为前提**，也不将其评审状态计入 Runner 完成度。

## 3. 唯一组合链路

```text
Published Skill Bundle + Compiler /2 Runtime Artifact + fixed Provider/Owner packages
  -> SkillImporter (validate, resolve all dependencies, immutable snapshots)
  -> SkillCatalog (atomic generation; no Compiler in execution path)
New Event -> SR-006 RequestSchema / typed when -> Resolve -> pin original Run
  -> DeterministicProcedureRunner (cursor: node + stage + evidence)
  -> existing ActionBoundary (checked capability + effect + scope + budget)
  -> existing PluginManager -> Provider READ / bounded typed MAS mutation
  -> Host-owned Observation / ArtifactStore / Invocation Journal
  -> Owner Outcome Coordinator (Receipt/Commit Proof/UNKNOWN/Reconcile)
  -> postconditions / Run terminal state -> Host Response Obligation
Continuation -> lookup original Run only -> resume original cursor; never resolve again
```

只有一种业务 Action 派发路径。Runner 与 Owner Outcome Coordinator 是 Runtime 内部职责，不各自直接启动 Provider。Host 是唯一组装者，不根据 SKILL 名称添加 PDU 业务分支。

## 4. 内部模型与不变量

以下均为**Next 内部设计投影**，不是新的 Compiler wire Schema、Owner 字段或对外 Package 契约；最终读取字段名、路径、枚举、Digest 和 Schema 必须来自固定正式发布物，不得按照此表自造数据源。

| 内部对象（概念） | 不可缺少的事实 | 创建者 / 消费者 |
|---|---|---|
| `ValidatedAssurance` | Skill ID、已验证 Artifact/Manifest identity、编译 Procedure、RequestSchema、when Program 与类型信息、Capability↔Callable 精确唯一 Binding、Provider/Owner publication identity、Package snapshot | Importer 创建；Catalog 驻留；Runtime 只读 |
| `PinnedExecution` | 原 `ResolverRun`，Protocol Identity、Correlation、Run ID、Catalog generation、绑定 Skill/Artifact、Owner scope、Node/Stage cursor、可见 Evidence/Artifact refs、预算 | Host/Runner 创建并持久化；continuation 只恢复 |
| `ProposedOperation` | 已编译 Procedure 指定的 stage、Capability ID、显式 JSON arguments、当前 Run 关联；不可包含私有 Callable/Provider 选择 | Runner 提议；同一个 ActionBoundary 决策 |
| `InvocationJournalEntry` | **派发前**持久化的 originalInvocationId、Run、Node/Stage、唯一 Binding、Owner scope/sessionGeneration、transaction/correlation、argument 摘要和 dispatch phase | Host/Runtime 内部持久化；Outcome/Reconcile 消费 |
| `OwnerDecision` | 本次原始 Invocation 的 READ Observation 或由匹配的 Owner Receipt/Commit Proof 计算的 MUTATION 结果；UNKNOWN 独立保留 | Outcome Coordinator；Runner 只消费权威结果 |

五条强制不变量：

1. 新 Event 仅经过当前 Catalog generation 的 Request Schema 与 when 选择；when 只在 `assurance/contract.yaml` 的作者源中声明，Runtime 只能消费 Compiler 产物；UNKNOWN/ERROR **不当 true**。
2. Run 首次绑定后固定 Skill/Artifact/generation/Owner scope；同一 correlation 的 continuation 不重选、不重复 CEL、不读取新 generation。
3. Author/模型/事件不能指定 Callable ID、Provider、Owner alias、backendOperationId 或 Reconcile；Operation 的 Stage 与 kind/effect 必须由已编译 Binding 和正式包确认。
4. Reject、Schema/Scope/package mismatch、预算不足或 cursor 不合法时 **Provider IPC=0、Owner mutation=0**；所有校验先于派发。
5. Owner 结果必须与原 Invocation、Scope、sessionGeneration、事务和 publication identity 匹配；HTTP 200、IPC success、Notification/Delivery 不构成 COMMITTED。

## 5. 功能接口与算法

### 5.1 Artifact Import 与 Catalog Activation（SR-004 / SR-005）

- 输入：由调用方物化的**正式** Skill Bundle 根、Compiler `/2` Runtime Artifact 和固定 Provider/Owner/Host Context Package 安装快照。外部发布流程不归 Runtime 管。
- Importer 按正式 Manifest 校验 `apiVersion`、`languageTarget`（1.6.0）、清单引用、字节/路径、Schema closure、RequestSchema 属于当前 Skill、when CheckedExpr/DescriptorSet、Script Registry、唯一 Binding、依赖 alias/export/identity/Effect。没有 Assurance 时保持原有 SKILL.md-only 能力与空业务 Scope。
- 若根目录携带无效、未知、Development 或旧版 Artifact，**拒绝整个 candidate**，不能把 Assurance 部分忽略后返回 SKILL.md-only。
- Catalog 只接受有效候选，构造一次 CEL Program 并驻留 typed environment，在一批候选全部验证后原子切换 generation；失败保留上一代。
- Run 在绑定瞬间固定完整快照，旧 Run 不因新 generation 的激活而变更。

**DoD**：固定正式 Bundle 导入/激活成功；缺 Manifest 文件、错误 languageTarget、损坏 CheckedExpr、RequestSchema root 跨 Skill、重复 Binding、Package/sidecar 错配全部 fail-closed；Import/Activate 的 Compiler 启动次数=0。

### 5.2 Typed Request、when 与 Run Binding（SR-005 / SR-006）

- Host 新 Event 先用该 Skill 已发布的 RequestSchema 校验并构造 typed input；未提供的字段保持 Missing，显式 null 保持 Null，不根据 `event.type` 猜造 `input` 字段。
- 从已驻留的 CheckedExpr/DescriptorSet 对**每个 Event**独立计算 when：TRUE 才进入显式候选；FALSE / ERROR / UNKNOWN 均不进入，也不回退无 when 集合。无显式候选时仅用合法无 when 集合进行既有模型候选选择。
- 已发布三个 Skill 的选择条件作为**测试向量**而非 Host 业务路由表：
  - Create：`event.type == "nsmf.create-sm-context"`
  - Modify：`event.type == "nsmf.update-sm-context" && input.requestKind == "MODIFY"`
  - Release：`event.type == "nsmf.update-sm-context" && input.requestKind == "RELEASE"`
- 仅由 SR-006 解析协议身份、事件去重、correlation，产生 `ResolverRun`；Runner 不自行 re-resolve。
- Continuation 先找原 Run，比较原始快照、位置和消息事实。重复消息按已记录结果幂等返回；伪造 generation、已结束 Run、错误 correlation 均不执行新动作。

**DoD**：三个输入仅各命中正确 Skill；Missing、null、错误类型、坏 CEL、乱序/重复 continuation 都有可断言结果；无任何 Event→Skill 硬编码。

### 5.3 Deterministic Procedure Runner（SR-007 确定性切片）

Runner 是单 Skill 运行时状态机，输入为 `PinnedExecution` 和已验证 Procedure；输出只能是 `WAITING / ADVANCE / REJECTED / FAILED / GOAL_PASS` 等**内部概念状态**。实际公开状态码以既有/后续实现契约为准，不复制 Owner 枚举。

- 按 Compiler 已编译的节点和边顺序推进；具体节点字段/跳转条件依正式 Artifact 定义，Runtime **不再检查/编译作者 Procedure 图**。
- 对每个节点按 CA-SL 四阶段 **precondition → operation → observation → postcondition** 执行；每个阶段的真实规则和可选性遵循 Compiler 产物，不凭空补作者语法。
- precondition 只消费当前 Run 已授权且带来源的 Context/Evidence；不通过时不发 mutation；UNKNOWN 不视为 PASS。
- operation 提交已编译 Capability ID、显式 arguments 给同一个 ActionBoundary；`operation.script` 走同一个 Host Script Runner（当前尚未实现，不可假装已就绪）。
- observation 只接受 kind=observation 且 Effect=READ；记录 Observation 的 Owner/Provider 来源和 ArtifactRef，不允许通过观察阶段触发 mutation。
- postcondition 根据已验证 Evidence/Owner Outcome 检查；COMMITTED 仅是阶段完成必要事实之一，不能跳过后置检查直接宣告业务 GOAL_PASS。
- Action 需要外部 continuation 时保存原 node/stage cursor 和待完成的 originalInvocation，交还 Host；重入从持久 cursor 恢复，不能重新运行已派发的 mutation 节点。
- Stage 推进不消耗 Tool/Runtime Action Budget；每次外部 business Action 同时计总预算与 Contract.maxActions；Host Script Execution 只计总预算。具体资源/预算规则引用 F04 总设计，不建另一份计数器。

**DoD**：计数型 Mock 上运行一份无业务写死的 Procedure（至少两节点、四阶段、一个 READ、一个 MUTATION），完成正常、precondition reject、postcondition UNKNOWN、崩溃后 continuation 与错误阶段的负例；重复恢复新增 mutation=0。此阶段 Mock PASS **不是**真实 Owner/E2E PASS。

### 5.4 ActionBoundary / Provider Binding（SR-007 / SR-010）

- 在现有 `runtime/action.py` 同一个 `ActionBoundary` 上**扩展**，不并列新类绕过它；现有 `ActionScope.for_skill()` 目前明确只支持无 Assurance，正式 Assurance 分支须由 Loader 经校验后构造受限 Scope。
- 固定校验序：Run/Skill/generation/stage → Capability 唯一 Binding + Scope → kind/Effect/Input Schema → Provider/Owner Package identity/sidecar/export → ArtifactRef/Owner session scope/deadline/budget → 创建 Journal → 唯一 PluginManager 调用。
- READ 继续使用已验证 Provider v2 READ Driver；Mutation 只通过正式 published runtime bindings 对应的**私有 typed MAS handler** 与 Host-owned Invocation 载荷调用。绝不将 `ProviderBindingSpec.effect != READ` 的保护直接删除以让任意 READ Driver 执行 mutation。
- Release 调用现有已发布 Owner Release Callable/Capability；N1/N2 确认及资源释放顺序由已编译 Procedure + Owner 契约决定，Runtime 不新造 Release API、不自行改变 Owner 业务状态。
- 原 Sidecar 不足以完成严格身份检查时停止在 package load / pre-dispatch，并把精确发布缺口登记在对应 Provider/Publisher 工作项。

**DoD**：正常 Action 恰好一次 dispatch；未知 Capability、同名多个 Binding、错误 Effect/Stage、Owner package identity 错、Artifact 跨 Invocation、伪造 backendOperationId 与内部 Reconcile 均在 Plugin IPC 前拒绝。

### 5.5 Owner Outcome、UNKNOWN 与 exact-original Reconcile（SR-007 / SR-011）

- Mutation 原请求的 originalInvocationId、唯一 Binding、Owner scope（含 SUPI/PSI/sessionGeneration）、transaction/correlation、Owner publication/实例身份在派发**前**持久记录。不能因 IPC 超时或崩溃就创建新 mutation ID。
- READ 只写带来源的 Observation；Mutation 必须依据 Owner **本次原始** Receipt 与 Commit Proof，并按实际正式 Contract Schema 逐项核对；不从一份待测 Receipt 自证 Digest。
- Receipt 缺失、Proof 错配、结果未终态、IPC timeout、取消等依契约进入明确 FAILED/UNKNOWN，尤其 **UNKNOWN 不得转 COMMITTED**。
- UNKNOWN 的恢复走 Host/Runtime 内部 Owner Outcome Coordinator，只从正式 Sidecar 选择内部 Reconcile binding，按**完全相同** originalInvocation、Scope、Correlation 查询；不能通过 SKILL 或普通 Action 访问 `MAS.RECONCILE`。
- 如果派发已可能到达 Owner，Replay 一律先读原 durable Journal/Receipt 或 exact-original Reconcile；未取得足够否定证据不得盲目重试同一个 mutation；补发业务请求须有 Owner 明确公开的幂等契约保证。
- Host response/delivery 生命周期与 Owner Commit 分离：提交证明决定业务状态，发送 Response/Delivery 的成功或失败不反向改变 Owner Outcome。

**DoD**：Receipt/Proof 正例和 Identity/Scope/sessionGeneration/transaction 单字段冲突负例全覆盖；timeout→UNKNOWN→Reconcile、kill/restart→恢复原 Journal、重复 Event/Continuation 和迟到 N1/N2 的新增 mutation=0。实际 durable store 选择必须复用 Host 已有持久化边界，不新建第二个业务数据库。

### 5.6 Host Production Composition Root（SR-011 系统接线）

单一 production root 装配：Importer/Catalog/Resolver、typed qualification/when、Runner、ActionBoundary、既有 PluginManager/Provider、ArtifactStore、Host response/delivery 和 Owner Outcome Coordinator。`examples/codec_read` 仅作集成 seam 验证，不是这个 production root。

本阶段只接受经 Provider 正式输入适配成的新 Event，按 3GPP/Nsmf typed Request 选择三个发布 Skill；同一 SUPI/PSI/原 Session 的 generation 必须贯穿 Create→Modify→Release，修改 QoS 以及 Release 的 N1/N2/PFCP 证据由各 Owner/Provider 接口供给，Host 不手工合成。

## 6. 分步实施与可证明门禁

| 步骤 | 最小代码交付 | 验证（必须证据化） | 不应提前宣称 |
|---|---|---|---|
| D0：本设计 | F04 补充设计、SR-007 切片记录、Issue #197 checkpoint | 设计内容与 main 代码/依赖边界逐项核对；独立复评 | 任何 SR-007 AC PASS |
| D1：导入与绑定 | 正式 Artifact Loader、Catalog 冻结、typed when/RequestSchema，连通 Resolver | SR-004 AC-004-03/04/06B、SR-005 AC-005-02/05、SR-006 AC-006-05 的正式输入与负例 | 仅 Mock/Candidate 等价于正式互操作 |
| D2：最小 Runner | 通用 Procedure cursor、四阶段推进、扩展原 ActionBoundary、Mock 计数/负例 | 单节点、两节点、阶段/cursor、Scope/Effect、Replay=0；原有 SKILL.md-only 测试不回归 | 已完成 Owner mutation |
| D3：Owner Mutation | bounded typed MAS dispatch、Invocation Journal、Receipt/Proof、UNKNOWN/Reconcile、Host 组合根 | 正式 Owner Package/Sidecar Identity 和正反向 Proof；超时/重放新增 mutation=0 | Mock Commit 等于 OpenAMSM E2E |
| D4：真实 E2E | 固定发布的同批三 Skill Bundle + OpenAMSM 隔离环境 | 同一 UE/PSI Create→Modify（QoS）→Release 的 N1/N2/PFCP/Receipt/Run/Response 证据 | 未运行的负例已 PASS |
| D5：系统负例 | 多 Event、重复/乱序、故障注入、过期 sessionGeneration、UNKNOWN 恢复 | SR-011 对应 AC 的逐项实测记录 | 当前阶段结束自动满足 SR-007 双模式完整 AC |

**依赖的发布状态必须取最新实测**：Compiler 3.0.0 / `/2`、Owner 1.6.0 和 Provider v3.0.0 已有独立发布历史，但 Owner Interface `/2` Publisher、Host Context Schema-only Package、正式 MAS Bundle 的组合发布/Pin 仍须逐项核实；不得继续套用旧 SR 文档的“Compiler /2 未发布”阻塞文本，也不得拿候选 Bundle 假冒正式发布物。D1 可以以 fixture 写单元测试，但真实互操作 AC 必须使用正式同批产物。

## 7. 首轮测试矩阵与停止条件

| 场景 | 预期 | Dispatch / mutation |
|---|---|---|
| 正式 1.6.0 Bundle 正例 | 验证并 pin，三个 when 各唯一命中 | 选择阶段 0 / 0 |
| 错误 Artifact API、损坏 Descriptor、依赖身份不匹配 | 拒绝导入；Catalog 不变 | 0 / 0 |
| Typed input Missing/Null/Invalid 或 when FALSE/ERROR | Skill 无资格；不掉回 false 候选 | 0 / 0 |
| 错 Scope、Effect、Stage、Callable/Binding 或 ArtifactRef | pre-dispatch 拒绝 | 0 / 0 |
| precondition UNKNOWN | 禁止执行 mutation，Run 状态可恢复/诊断 | 0 mutation |
| 真实 Owner Receipt/Proof 匹配 | 只认原 Invocation，postcondition 通过后 GOAL_PASS | 每个合法节点恰好一次 |
| 仅 IPC/HTTP/Delivery 成功 | 不能 COMMITTED | 不新发 mutation |
| Owner timeout / 未知提交 | 保持 UNKNOWN，按原单内部 Reconcile | replay 0 新 mutation |
| 错 correlation/generation、重复/过期 continuation | 隔离或幂等复用原结果，无重选 | 0 新 mutation |
| Create→Modify→Release | 同一 SUPI/PSI、generation、QoS 与 Release N1/N2/PFCP/Owner 证据闭合 | 仅已声明动作 |

**停工条件**：正式 Artifact/Package identity 对不齐、Mutation Handler 不能保证 Owner 原始调用证据、Owner Receipt/Proof 无法匹配、真实重放可能重复 mutation 或出现 P0/P1 的授权绕过，均不得继续向系统 E2E 宣称 PASS。允许并行开发 mock 测试，但不允许通过软化 Gate “先跑通”。

### 7.1 证据分层（四层不得互相冒充）

| 层级 | 含义 | 可宣称的结论 |
|---|---|---|
| `Unit` | 单模块、fixture 输入、无真实进程边界 | 该模块语义正确；**不是**互操作 |
| `Mock E2E` | 进程内多模块连通，Provider/Owner 用计数替身 | 接线正确、计数与负例成立；**不是** Owner 执行 |
| `Provider-Owner 集成` | 真实 Provider 进程 + 真实 Owner 契约证据 | 该绑定真实可用；仍需标注 runtimeSupport 状态 |
| `Real 5GC E2E` | 隔离 5GC + 真实 Owner + 三正式 SKILL | 生命周期 PASS；才能升级原 Goal |

**只有第四层通过才可声称原 Goal 的 Create → Modify → Release 完成。** 前三层通过时，对应真实 AC 必须保持 `BLOCKED` / `NOT_RUN`。

## 8. SR/AC 归属与阶段性报告

- SR-004：正式 Artifact Loader、依赖闭包与拒绝；SR-005：generation + Typed when 驻留；SR-006：选择与 continuation，绝不交给 Runner 重选。
- SR-007：**本阶段只提交确定性侧** AC-007-02/03/04/06/07 的模块证据，以及 AC-007-05 的确定性 Owner 子矩阵；AC-007-01 的两模式等价性、AC-007-05 的跨模式完整对照、LLM Resource Read 的 AC-007-08、涉及双模式统一 Script Runner 的 AC-007-09 **保留待后续**，绝不标记全项 PASS。
- SR-010：Provider/Artifact 与私有 typed MAS binding 适配；SR-011：真实 OpenAMSM Create/Modify/Release 系统 E2E；SR-027：正式 Bundle 来源；SR-030：Host Context Schema-only 发布。
- 每次实施 PR 记录 main/base/head、固定外部 Package/Artifact identity、命令、测试/断言计数、正例与拒绝例、是否为 Mock 或真实隔离运行。未运行标 `NOT_RUN`、外部输入缺失标 `BLOCKED`；作者不得自我提交 GitHub APPROVE。

## 9. 下一步的具体最小变更

第一份**代码 PR** 只改 SR-004/005/006 对应的 Importer/Catalog/typed when 接线与单元测试；对正式发布缺失标明确阻塞，不提前加入 PDU 业务判断。Runner 用第二份 PR，先测试通用节点和 ActionBoundary 的断言计数，再接 Owner Mutation；这样每一步可审、可撤销、无双路线。

正式代码开始前应对 PR #202 做串行依赖协调：复用其已经验证的 Codec Gate/Host Consumption 方案，但不得在此 PR 中暗中合并、扩展其范围或修改它的受审 Head。

---

本文件为实施级设计方案，**不是运行通过报告**。现有 F04/SR-007 的长期目标和 AC 完整语义保持不变。