# SR-036：5GC 文件传输网络资源准备 Skill

> 文档类型：软件需求（SR）  
> SR 版本：0.2.0  
> 状态：DRAFT（首期范围已限定；最小 Capability 闭包、身份来源和 Procedure 待专项设计与独立评审）  
> 上游需求：[IR-010](../IR/IR%20总登记册.md#ir-010)  
> 功能归属：F10.04 5GC 文件传输网络资源准备  
> 设计中心：odango-chan/ca-agent-next  
> 目标作者源 / 实施仓：odango-chan/ca-skills  
> 设计依据：[F10 UE 意图交互与处理设计说明书](../设计说明书/F10-UE意图交互/UE意图交互与处理设计说明书.md) §6～§7；CA-SL 1.6.0、SKILL 作者规范、F03.05 Tool Interface / Provider、F04 Runtime、F06 业务接入  
> 关联 SR：SR-034（ProducedGoal）、SR-035（Skill 选择）、SR-037（网络准备结果）  
> 参考资料：现有 ca-skills/skills/5gc-file-transfer（旧源，仅业务语义参考）；ca-agent-demo#38 / #39（参考设计，不是产品验收）  
> 修订日期：2026-11-30  
> 全局评审范围：继承根目录 Agent.md 的 review_scope。  
> 本文局部非目标：UE Registration、未经接收方明确同意的加速、文件字节上传 / 下载、通知发送、Gateway 生命周期、通用 Tool 平台、生产 Generic SBI / Multipart 互操作。

## 1. 目标

按 CA-SL 1.6.0 重新设计一个面向 5GC 文件传输的网络资源 Skill。首期职责为：**为已接受传输的接收方准备确实必要的基础 5GC 网络资源；只有该接收方明确同意加速后，才准备可选的加速网络资源；分别验证两类准备结果。** 普通速度传输不等待加速决定，加速准备失败不得取消普通传输。

该 Skill 消费 SR-034 ProducedGoal，由 SR-035 选择并加载；执行时使用已发布、已准入的 Capability / Callable 与权威 Observation。现有旧版 5gc-file-transfer 只用于提取业务语义和历史反例，不得直接迁移其旧 Procedure、依赖列表或 Tool 清单。

## 2. 首期业务边界

### 2.1 纳入范围

- 保留发起者、一个或多个接收方、传输请求引用和明确业务约束；接收方集合及顺序来自用户意图。
- 通过 Skill 内已准入的只读身份能力，将用户可见名称 / 别名解析为当前环境的规范身份；使用当前结果及其来源，不复用历史 IMSI 或静态 Scenario roster。
- 对已接受传输的接收方，基于实际网络状态和目标网络策略，识别并准备确实必要的最小基础 5GC 网络路径资源；如果当前普通网络路径已经满足要求，不重复创建资源。
- **可选加速按接收方单独处理：**只有收到该接收方明确、有效的加速同意，才评估并准备额外加速网络资源。接收方拒绝、尚未回复、决定过期或身份 / 请求关联不确定时，不执行加速 Mutation。
- 基础网络准备与可选加速准备分别验证，使用已有权威 Observation / Predicate；不能把普通路径可用误报为加速已生效。
- 返回每个接收方的基础网络准备、加速决定、加速准备和整体状态；不将部分成功伪装为全部成功。

### 2.2 明确排除

- **UE Registration 不属于本 Skill 的可执行前置收敛。** Initial Registration 由 UE 发起。已知 UE 未注册时，该 receiver 是外部前置条件未满足；Skill 不得调用 ue-registration；不得由 urgency 或其他业务约束改变 Registration 触发权。
- **不默认加速。** 不允许在接收方没有明确同意、拒绝、未回复、决定过期或参与者身份无法验证时执行加速 Mutation。具体采用 QoS 或其他网络机制，必须由 SR-036 根据正式 Callable / Owner 契约证明，不能把旧 Tool 名称当作授权。
- **文件上传 / 下载 / 字节搬运不属于本 Skill。** 不读取文件内容、不启动或控制实际数据传输、不发送接收邀请或加速询问、不控制 Gateway 文件应用生命周期；网络资源准备完成不等于文件传输完成。
- 不预先纳入旧 Skill 中的完整 UE 注册、Session/QoS 收敛、Edge Cache、Virtual Group、boost、release 等动作清单；每项候选资源必须重新证明其必要性和 Owner 归属。
- 用户要求多个接收方时，Goal 必须保留完整、有序的接收方集合；不可因某一接收方暂不可用而静默删减或宣称整个 Goal 完成。receiver-scoped 工作与共享资源工作按真实 Owner 前置条件区分；不承诺当前 Runtime 不具备的并行调度。
- Scenario 只描述环境与网络状态，不固定业务 receiver 数量、用户意图、transfer identity 或 Skill 选择。

## 3. 业务语义与输入边界

- 业务接收方集合来自 ProducedGoal，保留用户请求的数量、顺序和逻辑身份；Scenario 只提供网络世界、Owner 状态和可用 UE，不得替用户决定 receiver 集合。
- sender / receiver 的名称或别名是业务引用；当前 IMSI / SUPI 由已准入 READ 能力解析，不得由 LLM、静态 roster 或历史 Goal 推导。
- 需要的网络策略值（例如 DNN、S-NSSAI、PDU Session 目标或基础 QoS）由正式 Environment / Policy 来源提供，不由模型或 Skill 自行发明默认值。
- 若某个 transfer-scoped Callable 要求 transferId，必须明确其权威来源和生命周期。不得从 HTTP requestId、SUPI、Scenario 名称或测试序号合成 transferId。若首期没有合法来源，该 Callable 不得进入首期必需闭包。
- Skill 只接收与网络资源准备有关的业务输入；不接收文件字节、Gateway 下载状态或未授权内部身份。
- 文件大小、文件是否已可供外部系统读取、传输请求引用等若参与预计耗时或网络决策，必须来自可验证的可信外部业务上下文；模型不得推断或编造。预计耗时必须同时标明计算时间、使用的网络事实 / 速率来源和适用假设，只是估算，不是 SLA。

## 4. UE Registration 外部前置条件

参考既有 UE-initiated Registration 业务边界（ca-agent-demo#38）：

- identity RESOLVED 且 Registration Observation PASS：可继续评估网络资源准备。
- identity RESOLVED 且 Registration Observation FAIL：标记 WAITING_EXTERNAL_PREREQUISITE；不得调用 ue-registration，不得为该 receiver 产生 Mutation。
- identity NOT_FOUND：标记未知身份，不得猜测 IMSI。
- identity AMBIGUOUS：请求用户澄清，不得任选候选。
- Registration Observation UNKNOWN / 不可用：保持未确定，不得按 PASS 继续，也不得把 UNKNOWN 当作 FAIL 后尝试注册。

对多接收方请求，保留 ProducedGoal 的完整 receiver 集合。默认不将整个 Goal 改写为可用子集，也不因一个 receiver 不可用而把其他 receiver 的独立、无冲突准备一律阻塞。每个 receiver 的状态独立表达；任何共享资源动作必须遵守其真实 Owner 前置条件。若共享资源要求完整 receiver set，则在所需集合满足条件前不得执行该共享动作。

本 SR 不要求 Runtime 对所有 Procedure Node 并行调度；但业务语义必须允许文件上传 / 外部接收方交互并行，且接收方接受后普通速度传输不等待加速决定。加速准备可在普通传输已经进行时独立执行；不得将加速准备失败传播成普通传输失败。不得将顺序执行报告成并行 E2E。

## 5. 最小网络资源闭包与 Tool 盘点

SR-036 的专项设计必须从业务 Goal 推导最小资源闭包，不得从旧 Procedure 或提前给出的 Tool 参考表倒推业务范围。

| 候选类别 | 设计问题 | 纳入条件 |
|---|---|---|
| UE identity lookup | 是否有现成 READ Callable；结果如何绑定逻辑主体和当前 IMSI | 必须能提供当前权威身份映射及来源 |
| PDU Session | 是否需要新建 / 复用目标 Session；Owner / Provider 的正式 Callable 是什么 | 仅当目标用户面路径确实需要且有正式契约 |
| 基础 QoS / 基础策略 | 是否是建立最低可用网络路径的必要条件 | 仅纳入已证明必要的基础策略；不得把基础策略误称为加速 |
| User-plane connectivity | 哪个 Owner Observation 能证明实际路径可用 | 必须是权威 Observation，不得由 Session 或 Mutation 结果推断 |
| Edge Cache | 是否属于本次 5GC 网络资源准备，是否有 transfer identity 和权威 readiness Observation | 无合法 transferId 来源或无权威状态时不得作为必需步骤 |
| Virtual Group | 是否是目标业务网络路径的必要资源，是否存在精确 receiver-set 语义 | 不得因旧 Procedure 顺序而默认创建；若需要，必须明确组级屏障 |
| 可选加速资源 | 对单个接收方是否存在明确同意；是否有正式 Callable / Owner 和权威生效 Observation | 仅对明确同意的接收方纳入；准备失败不得影响普通传输 |
| 其他候选 | 是否有已发布 Capability / Callable 与 Owner | 逐项说明必要性、Effects、输入输出、Observation 和失败语义 |

Tool 分类必须遵守现有 F03.05 边界：

1. Provider Callable：有稳定公开身份、Input / Output Schema、Effect 和精确实现绑定的外部业务操作。
2. Host-owned coordination：请求关联、生命周期、内部状态、资源协调等仍归 Host，不得伪装成 Tool。
3. Observation / Evidence：权威状态读取和证据等待仍走 Observation / Evidence 路径；只有真实外部 READ 操作才是 READ Callable。

现有 Tool 设计参考只用于盘点。没有逐项业务依据前，不创建新 Callable、不修改 Provider、不复制 Catalog。若发现具体缺口，先形成缺口记录，再决定是否另建目标仓 SR。

## 6. CA-SL 1.6.0 与确定性执行

- 新 Skill 只使用 CA-SL 1.6.0；不保留 v1alpha5 兼容、旧 DTO、自动迁移或双轨执行。
- Skill-facing 只声明 Capability；公开 Capability ↔ Callable 遵循严格双向一对一。
- when 只位于 assurance/contract.yaml；SKILL.md 不声明 when。
- Procedure 采用现有四阶段和确定性 DAG / Node 约束；节点 arguments 显式绑定，输入来自 context / 已验证节点输出。
- Runtime 只执行已准入、已冻结的 Procedure / Artifact；LLM 不生成 Procedure、Callable arguments 或 Runtime outcome。
- Outcome UNKNOWN / reconcile 只按当前已选 Callable / Runtime 的既有契约处理；本 SR 不新增 Owner Receipt / Commit Proof / Reconcile 平台或通用子系统。

## 7. 非目标

- UE Registration 主动触发或 Registration Skill composition。
- 未经接收方明确同意的加速、对所有接收方默认执行的 QoS boost / urgent acceleration。
- 文件上传、下载、对象缓存状态、文件字节移动、通知发送、Gateway 应用生命周期。
- 默认创建 Edge Cache / Virtual Group；具体是否需要由最小资源闭包设计证明。
- 新建通用 Tool Catalog / Provider / Plugin / Runtime / Resolver。
- 生产 Generic SBI Binding、真实 NF Multipart 互操作、TLS、OAuth2、服务发现。
- 复制 OpenAMSM Owner Receipt / Commit Proof / Reconcile 体系到该 UE Intent E2E。

## 8. 依赖分类

### 设计依赖

- SR-034 ProducedGoal 的 sender / receiver / business constraints 语义。
- SR-035 选择的精确 Root Skill identity。
- CA-SL 1.6.0 / SR-029 / SR-032 的 Capability-first、Node、Procedure、Schema 和作者规范。
- F03.05 已发布 Tool Interface / Provider / Owner 契约。
- 目标 5GC Environment 的 Policy、Owner Observation 和资源状态定义。

### 实施依赖

- ca-skills 1.6.0 作者 Schema / Compiler / Bundle 的正式输入按各自 SR 阶段提供；未发布时不得宣称可 Build / Release。
- 只对最小闭包实际消费的 Callable / Owner / Observation 检查实施依赖；不因未使用的 boost、Gateway 或 Generic SBI 能力阻塞本 SR。
- SR-036 设计 READY 后才创建 ca-skills 实施 Issue；需要修改其他 Owner / Provider 仓时，先在 Next 新建覆盖具体契约缺口的独立 SR。

### 模块验收依赖

- 每个 Capability 对应的真实 Interface Package / Provider / Owner 契约；
- 每个业务 Predicate 的权威 Observation；
- CA-SL 1.6.0 Compiler Build / Verify 产物。

### 系统集成依赖

- SR-034 真实 ProducedGoal、SR-035 精确 Skill Artifact、SR-033 Event / Artifact 入口；
- 可用的 5GC 测试环境及被选 Callable 的 Owner；
- SR-037 的业务响应语义。

## 9. 验收条件

| AC | 验收内容 |
|---|---|
| AC-036-01 | 新 Skill 源只使用 CA-SL 1.6.0；无旧版兼容；Capability / Callable 双向一对一；when 仅在 assurance/contract.yaml。 |
| AC-036-02 | sender / receiver 和接收方数量来自 ProducedGoal；Scenario 只提供网络状态；身份映射使用当前 READ 结果并保留来源。 |
| AC-036-03 | 对 NOT_FOUND、AMBIGUOUS、Registration FAIL、Observation UNKNOWN 分别处理；Registration FAIL 时不调用 ue-registration，且该 receiver Mutation 数为 0。 |
| AC-036-04 | 最小网络资源闭包有逐项业务理由、Callable / Owner / Effect / Schema / Observation 映射；每项未纳入候选均有排除理由。 |
| AC-036-05 | PDU Session / 基础策略只在目标用户面路径必要且存在正式契约时纳入；可选加速只对明确同意的接收方执行，并以真实 Owner / Callable / Observation 证明生效。 |
| AC-036-06 | Edge Cache / Virtual Group 不因旧 Skill Procedure 顺序自动纳入；transferId 来源、组级前置和权威状态未明确时 fail closed。 |
| AC-036-07 | 多接收方 Goal 保留完整、有序 receiver 集合；不可用 receiver 不被静默删除；共享资源动作满足其真实 Owner 前置条件；不声称实际并行。 |
| AC-036-08 | 不读取 / 上传 / 下载 / 搬运文件字节，不控制 Gateway 生命周期，不发送通知；最终结果只表达网络资源准备与加速状态。 |
| AC-036-09 | 所有业务 Mutation 通过已准入 Callable / Runtime 执行；Predicate 使用权威 Observation；不从 Mutation 返回值直接推断最终状态。 |
| AC-036-10 | 不新增 Tool Catalog / Provider 平台、生产 Generic SBI / Multipart、TLS / OAuth2 / 服务发现或 Owner Receipt / Commit Proof / Reconcile 子系统。 |
| AC-036-11 | 对每个接收方分别处理基础网络与加速状态；加速决定 PENDING / DECLINED / EXPIRED 时不执行加速 Mutation；明确同意后才允许加速准备。 |
| AC-036-12 | 普通传输可以在加速决定尚未到达或加速资源 PREPARING 时继续；加速准备失败 / UNKNOWN 不得取消或伪报普通传输失败。 |
| AC-036-13 | 文件上传与接收方交互可以并行；若本 Skill 提供预计耗时或网络速率输入，必须使用可信文件大小和权威网络事实，记录来源 / 时间 / 假设，不将估算当 SLA；计算责任归属须在 F10 设计中明确。 |

## 10. 设计交付物

- 新版 5GC File Transfer Network Preparation Skill 的 SKILL.md / schemas / assurance / Procedure 设计；
- 最小 Capability ↔ Callable 矩阵及每项的 Owner / Provider / Effect / Input / Output / Observation；
- sender / receiver 身份映射与 Registration 外部前置条件；
- 多 receiver 的 Goal 保留、receiver-local 状态和共享资源屏障规则；
- 基础网络准备与可选加速准备的分离、逐接收方授权门槛、加速失败时普通传输继续的降级规则；
- 预计耗时使用的文件大小 / 网络事实权威来源、计算时间和假设；
- transfer identity 来源裁决（如任何必需能力需要 transferId）；
- Golden 正例、负例、UNKNOWN、部分可用 receiver 和不支持能力场景；
- Build / Verify 与真实 Owner 运行验收分层方案。

## 11. 实施与留痕门禁

本 SR 只追踪 Next 中央设计。SR-036 达到 READY 后才创建 ca-skills 实施 Issue。若发现需要修改 ca-client-tools、env-5gc-sim 或其他 Owner 仓，先明确该仓独立责任和变更范围，再在 Next 创建对应 SR；不得在本 SR 中隐含授权跨仓改动。

## 修订记录

| 日期 | 版本 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 从 IR-010 / F10 拆出 CA-SL 1.6.0 5GC File Transfer Network Preparation Skill SR，限定最小网络资源准备 | 将旧 Skill 作为参考而非直接迁移，先冻结首期业务边界 | IR-010；SR-034/035/037；ca-agent-demo#38/#39；PR #170 |
| 2026-11-30 | 0.2.0 | 将 SR-036 扩展为基础网络准备 + 接收方明确同意后的可选加速准备；明确逐接收方授权、普通传输不等待加速、加速失败不影响普通传输；排除通知和文件字节传输 | 对齐三种 Intent 和并行交互流程，避免将加速作为传输前置条件 | Issue #174；SR-034/035/037；F10；PR #170 |
