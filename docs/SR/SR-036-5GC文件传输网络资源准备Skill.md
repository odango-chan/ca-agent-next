# SR-036：5GC 文件传输可选加速网络资源准备 Skill

> 文档类型：软件需求（SR）  
> SR 版本：0.3.5  
> 状态：DRAFT（首期仅限接收方明确同意后的可选加速网络资源准备；最小加速 Capability 闭包、身份来源和 Procedure 待专项设计与独立评审）  
> 上游需求：[IR-010](../IR/IR%20总登记册.md#ir-010)  
> 功能归属：F10.04 5GC 文件传输可选加速网络资源准备  
> 设计中心：odango-chan/ca-agent-next  
> 目标作者源 / 实施仓：odango-chan/ca-skills  
> 设计依据：[F10 UE 意图交互与处理设计说明书](../设计说明书/F10-UE意图交互/UE意图交互与处理设计说明书.md) §6～§7；CA-SL 1.6.0、SKILL 作者规范、F03.05 Tool Interface / Provider、F04 Runtime、F06 业务接入  
> 关联 SR：SR-034（ProducedGoal）、SR-035（Skill 选择）、SR-037（网络准备结果）  
> 参考资料：现有 ca-skills/skills/5gc-file-transfer（旧源，仅业务语义参考）；ca-agent-demo#38 / #39（参考设计，不是产品验收）  
> 修订日期：2026-12-01  
> 全局评审范围：继承根目录 Agent.md 的 review_scope。  
> 本文局部非目标：普通速度传输及其既有基础网络、UE Registration 主动收敛、未经接收方明确同意的加速、文件大小 / 预计耗时计算、文件字节上传 / 下载、网站通知和传输生命周期、Gateway 生命周期、通用 Tool 平台、生产 Generic SBI / Multipart 互操作。

## 1. 目标

按 CA-SL 1.6.0 重新设计一个面向 5GC 文件传输的可选加速网络资源 Skill。首期职责为：**只有在接收方已经接受本次传输、并进一步明确同意加速后，才为该接收方准备实现加速所必需的最小 5GC 网络资源，并通过权威 Observation 验证加速资源确已生效。** 普通速度传输使用网站现有基础网络，不属于本 SR；加速准备期间或失败后，普通分块传输继续。资源生效后，网站可让后续数据块使用加速后的网络条件。

该 Skill 消费 SR-034 ProducedGoal，由 SR-035 选择并加载；执行时使用已发布、已准入的 Capability / Callable 与权威 Observation。现有旧版 5gc-file-transfer 只用于提取业务语义和历史反例，不得直接迁移其旧 Procedure、依赖列表或 Tool 清单。

## 2. 首期业务边界

### 2.1 纳入范围

- 一次调用只针对一个已经接受传输、且明确同意加速的接收方；多接收方由上游按接收方分别关联和调用，不把其他接收方的状态混入当前 Mutation。
- Host 只提供当前请求 actor 的最小可信身份上下文和可验证的 Intent provenance；本 Skill 必须通过已准入 READ Tool 查询权威网站传输请求，确认当前 actor 是该请求接收方、请求仍有效且传输已接受。不得仅信任 Goal 文本、模型声明或 Host 推断的业务状态；不得从 SUPI、HTTP request ID、Scenario 名称或测试序号合成业务引用。
- 通过已准入的只读身份 / 网络状态能力，取得当前加速资源准备所必需的事实；只读取实际被选 Callable / Owner 契约要求的字段。
- 基于实际网络状态、正式网络策略和加速目标，识别并准备实现加速所必需的**最小额外 5GC 网络资源**。不得为了普通速度传输创建、修改或收敛基础网络资源。
- 只对当前接收方的明确、有效加速同意执行 Mutation。拒绝、尚未回复、决定过期、接收状态未确认或身份 / 请求关联不确定时，必须 fail closed，不执行加速 Mutation。
- 使用已有权威 Observation / Predicate 验证加速资源确已生效；Mutation 返回成功本身不等于加速已经生效。
- 返回当前接收方的加速授权、资源准备和验证状态；不得把网络资源已准备误报为文件传输已完成或实际速率已提升。

### 2.2 明确排除

- **普通速度传输及其基础网络不属于本 SR。** 网站现有基础网络直接承载普通分块传输；SR-036 不为普通传输新建或修改基础 PDU Session、基础 QoS 或用户面路径。
- **UE Registration 主动收敛不属于本 Skill。** Initial Registration 由 UE 发起。不得调用 ue-registration；只有被选加速 Callable 的正式契约明确要求时，才可读取必要的 Registration 状态作为外部前置条件，不得由本 Skill 主动注册 UE。
- **未经明确同意不得加速。** 接收方未接受传输、拒绝加速、尚未回复、决定过期或参与者身份 / 请求关联无法验证时，不执行任何加速 Mutation。具体采用 QoS 或其他网络机制，必须由正式 Callable / Owner 契约证明，不能把旧 Tool 名称当作授权。
- **网站文件流程不属于本 Skill。** 不计算文件大小或预计耗时，不读取文件内容，不上传 / 下载 / 转发文件字节，不启动普通传输，不发送接收邀请或加速询问，不控制网站或 Gateway 文件应用生命周期。
- 不预先纳入旧 Skill 中的完整 UE 注册、普通 Session / QoS 收敛、Edge Cache、Virtual Group、boost、release 等动作清单；每项候选资源必须重新证明它是实现已同意加速所必需，并核对真实 Owner。
- 多接收方状态由上游逐一处理；本 Skill 的一次执行不得因其他接收方的接受 / 拒绝 / 加速决定而改变当前接收方的授权。
- Scenario 只描述环境与网络状态，不固定业务 receiver、用户意图、transfer identity 或 Skill 选择。

## 3. 业务语义与输入边界

- ProducedGoal 的 operation=accelerate_accept 和原文证据表达用户明确同意加速；Host 只验证结构、证据和 actor 来源，不验证网站业务状态。
- 当前执行的接收方、其已接受状态、网站传输请求存在性及参与者关系必须由本 Skill 通过已准入 READ Tool 查询权威网站状态；模型不得自行生成或替换这些事实。
- 当前 IMSI / SUPI 由已准入 READ 能力或 Host 已有可信上下文提供，不得由 LLM、静态 roster 或历史 Goal 推导。
- 需要的加速网络策略值（例如加速专用 QoS 参数、DNN / S-NSSAI 或 PDU Session 目标）由正式 Environment / Policy 来源提供，不由模型或 Skill 自行发明默认值。
- 只有被选中的加速 Callable 确实要求传输级引用时，才传递网站生成的权威 transfer reference；不得从 HTTP requestId、SUPI、Scenario 名称或测试序号合成。若无合法来源，该 Callable 不得进入首期必需闭包。
- Skill 只接收与当前接收方加速网络资源准备有关的业务输入；不接收文件字节、文件大小、预计耗时、网站上传进度或普通传输状态。
- 普通传输的基础速率、文件大小和预计周期由网站计算与管理，不属于 SR-036 的输入、计算或验收范围。

### 3.1 由 Host 顺序编排的后继 Skill Request

SR-035 目前限定首期为 Host 串行调用：File Transfer Business Skill 在自己的 CA-SL 1.6.0 Procedure 内通过已准入 READ Tool 查询权威业务状态，然后**正常结束并把 Skill Result 返回 Host**；只有 Host 验证业务 Result 的 Runtime 可信来源/资格投影后，才以同一 root Run 的下一次独立 Skill Request 选择本 SR-036。业务 Skill 不在其 Procedure 内嵌套调用本 Skill、不等待本 Skill Result、更不恢复已完成的业务 Invocation。

本 Skill 从 Host 接收 canonical ProducedGoal 的最小授权视图、Host 管控的 actor 身份上下文，以及前驱业务 Skill 的已验证授权结果/权威 website transfer ref（若存在）。这些信息为**有来源的执行期交接投影**，不写回不可变 ProducedGoal；本 Skill在 Mutation 前依正式网站 READ/Observation 再次核验必要的请求/接收者/已接受状态，不能把“前驱返回成功”当成业务许可或 Owner COMMITTED。

**现实发布门槛：**当前 F03.05 的 OpenAMSM SMF Context / NF Metrics READ 公共能力不等于网站传输状态或用户目录 READ；还须核对网站 / 目录 Owner 的公开 Capability、唯一 Callable、输入/输出 Schema、Provider Binding、权限 / Provenance 和被授权的 Skill Scope。没有正式已发布的查询能力就不得构建声称可执行的业务 Procedure，也不得让 Host 或 LLM 代替网站查询。

## 4. 加速执行的身份与外部前置条件

本 Skill 由 Host 在前驱 File Transfer Business Skill 已正常终结、业务资格 Result 经 Runtime 来源核验后，使用同一 F02 Resolver 作为独立后继 Skill Request 选择。Host 已验证 Goal 的结构、证据和 actor 来源；当前 actor 是否为该请求接收方、传输是否已接受、请求是否仍有效，仍由本 Skill 在执行期通过权威 READ Tool 验证。在这些条件验证前不得执行任何 Mutation。UE Registration 不是本 Skill 的流程：

- 当前接收方身份只在加速 Callable / Owner 契约确实要求时才查询；优先复用 Host 已有的可信身份上下文或已准入 READ Callable。
- 只有被选中的加速 Callable 明确要求 Registration 状态时，才读取对应权威 Observation；不因“文件传输”这个业务名称而默认增加 Registration 检查。
- 如果确实需要的身份映射为 NOT_FOUND / AMBIGUOUS，或必需 Registration Observation 为 UNKNOWN / FAIL，则按该 Callable 的正式前置条件 fail closed，不执行加速 Mutation。
- 任何情况下均不得调用 ue-registration，不得主动收敛 UE Registration；不得把未注册转化为本 Skill 自动注册的理由。
- 不为网站普通传输创建 / 修改基础网络资源。

一次执行只处理一个接收方。其他接收方的接受、拒绝、加速或身份状态不改变当前接收方的授权。网站普通分块传输在加速准备期间持续；只有加速资源由权威 Observation 验证生效后，网站才将后续数据块应用到加速后的网络条件。加速准备失败 / UNKNOWN 不得取消普通传输，也不得声称网站传输失败。

本 SR 不要求 Runtime 对所有 Procedure Node 并行调度；它只要求加速准备可以独立于网站普通分块传输进行，不得将顺序执行报告成并行 E2E。

## 5. 最小网络资源闭包与 Tool 盘点

SR-036 的专项设计必须从业务 Goal 推导最小资源闭包，不得从旧 Procedure 或提前给出的 Tool 参考表倒推业务范围。

| 候选类别 | 设计问题 | 纳入条件 |
|---|---|---|
| UE identity lookup | 是否有现成 READ Callable；结果如何绑定当前请求接收方和 IMSI | 只有加速 Callable 需要身份映射时才纳入，且必须有权威来源 |
| 加速 QoS / 网络策略 | 是否存在已发布的加速策略和明确的 Owner / Provider 契约 | 只纳入实现接收方已同意加速所必需的策略；不得改变普通路径的基础配置 |
| 加速 PDU Session / 用户面资源 | 加速是否确实需要独立或额外 Session / 路径；正式 Callable 与 Owner 是什么 | 只有加速路径确实需要且存在正式契约时纳入；不得为普通传输创建资源 |
| 加速生效 Observation | 哪个 Owner Observation 能证明加速资源真正生效 | 必须是权威 Observation；Mutation 返回成功或网站开始传输均不能替代 |
| Edge Cache | 是否属于加速网络资源而非文件应用生命周期；是否有权威 readiness Observation | 不得因旧 Procedure 默认纳入；无明确加速必要性 / 合法引用 / 权威状态时排除 |
| Virtual Group | 是否是加速路径的必要网络资源，是否存在精确 receiver-scoped 语义 | 不得因旧 Procedure 顺序默认创建；若需要，必须明确组级屏障和 Owner |
| 其他候选 | 是否有已发布 Capability / Callable 与 Owner | 逐项说明加速必要性、Effects、输入输出、Observation 和失败语义 |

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

- SR-034 ProducedGoal 中当前接收方、网站传输请求引用和明确加速同意的来源语义。
- SR-035 选择的精确 Root Skill identity。
- CA-SL 1.6.0 / SR-029 / SR-032 的 Capability-first、Node、Procedure、Schema 和作者规范。
- F03.05 已发布 Tool Interface / Provider / Owner 契约。
- 目标 5GC Environment 的加速策略、Owner Observation 和资源状态定义。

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
| AC-036-02 | 明确加速同意来自 ProducedGoal 的 accelerate_accept 与可验证原文 / 可信事件来源；当前接收方、请求存在性、参与者关系和已接受状态由 Skill 通过权威 READ Tool 查询；Scenario 只提供网络状态；所有查询结果保留来源。 |
| AC-036-03 | 仅当加速 Callable 契约要求时才读取 Registration 状态；对 NOT_FOUND、AMBIGUOUS 或必需 Observation UNKNOWN fail closed；任何情况下不调用 ue-registration。 |
| AC-036-04 | 最小**加速**网络资源闭包有逐项业务理由、Callable / Owner / Effect / Schema / Observation 映射；普通传输基础网络不属于闭包；每项未纳入候选均有排除理由。 |
| AC-036-05 | 不为普通传输创建或修改基础 PDU Session / QoS / 用户面路径；只有加速路径确实需要且存在正式契约时，才纳入额外 Session / QoS / 网络资源。 |
| AC-036-06 | Edge Cache / Virtual Group 不因旧 Skill Procedure 顺序自动纳入；transferId 来源、组级前置和权威状态未明确时 fail closed。 |
| AC-036-07 | 每次执行只处理一个接收方的加速授权和资源；多个接收方由上游独立关联；不因其他接收方状态而扩大当前 Mutation。 |
| AC-036-08 | 不读取 / 上传 / 下载 / 搬运文件字节，不控制网站或 Gateway 生命周期，不计算文件大小 / 预计耗时，不发送通知、不调度普通传输；最终结果只表达加速网络资源准备状态。 |
| AC-036-09 | 所有业务 Mutation 通过已准入 Callable / Runtime 执行；Predicate 使用权威 Observation；不从 Mutation 返回值直接推断最终状态。 |
| AC-036-10 | 不新增 Tool Catalog / Provider 平台、生产 Generic SBI / Multipart、TLS / OAuth2 / 服务发现或 Owner Receipt / Commit Proof / Reconcile 子系统。 |
| AC-036-11 | Host 不负责查询网站业务状态；前驱 File Transfer Business Skill 先正常返回 Result，Host 验证可信来源后才依序选择本 SR-036。SR-036 Procedure 必须自行通过正式发布的权威网站 READ Tool 验证 actor、已接受状态、请求有效性及 accelerate_accept；PENDING / DECLINED / EXPIRED / UNKNOWN / 查询失败时不执行 Mutation。不使用 CA-SL nested Skill Call。 |
| AC-036-12 | 普通传输可以在加速决定尚未到达或加速资源 PREPARING 时继续；加速准备失败 / UNKNOWN 不得取消或伪报普通传输失败。 |


## 10. 设计交付物

- 新版 5GC File Transfer Network Preparation Skill 的 SKILL.md / schemas / assurance / Procedure 设计；
- 最小 Capability ↔ Callable 矩阵及每项的 Owner / Provider / Effect / Input / Output / Observation；
- 网站传输请求、当前 actor / 接收方关系、已接受状态的权威 READ Tool 契约；当前接收方身份映射与加速 Callable 条件性外部前置条件（只有正式契约要求时才读取 Registration Observation）；
- 多 receiver 的 Goal 保留、receiver-local 状态和共享资源屏障规则；
- 仅针对明确同意接收方的最小加速资源闭包；
- 逐接收方授权门槛、加速资源生效 Observation、加速失败时网站普通分块传输继续的降级规则；
- transfer identity 来源裁决（如任何必需能力需要 transferId）；
- Golden 正例、负例、UNKNOWN、部分可用 receiver 和不支持能力场景；
- Build / Verify 与真实 Owner 运行验收分层方案。

## 11. 实施与留痕门禁

本 SR 只追踪 Next 中央设计。SR-036 达到 READY 后才创建 ca-skills 实施 Issue。若发现需要修改 ca-client-tools、env-5gc-sim 或其他 Owner 仓，先明确该仓独立责任和变更范围，再在 Next 创建对应 SR；不得在本 SR 中隐含授权跨仓改动。

## 修订记录

| 日期 | 版本 | 作者 / 评审 | 章节 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 从 IR-010 / F10 拆出 CA-SL 1.6.0 5GC File Transfer Network Preparation Skill SR，限定最小网络资源准备 | 将旧 Skill 作为参考而非直接迁移，先冻结首期业务边界 | IR-010；SR-034/035/037；ca-agent-demo#38/#39；PR #170 |
| 2026-11-30 | 0.2.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 将 SR-036 扩展为基础网络准备 + 接收方明确同意后的可选加速准备；明确逐接收方授权、普通传输不等待加速、加速失败不影响普通传输；排除通知和文件字节传输 | 对齐三种 Intent 和并行交互流程，避免将加速作为传输前置条件 | Issue #174；SR-034/035/037；F10；PR #170 |
| 2026-11-30 | 0.3.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 将首期范围收缩为接收方已接受且明确同意加速后的最小 5GC 加速网络资源准备；普通基础网络和分块传输由网站现有能力承担，不进入 SR-036；移除文件大小 / 预计耗时输入与计算 | 用户确认网站负责文件大小、上传、弹窗通知、普通传输；Agent 只在加速同意后准备网络资源 | Issue #174；F10；SR-034/035/037；PR #170 |
| 2026-11-30 | 0.3.1 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 明确 UE Registration 仅在加速 Callable 正式契约要求时读取权威 Observation；不作为 SR-036 默认流程；一次执行只处理一个接收方 | 防止把旧 Skill 的 Registration 前置流程整体带入可选加速 Skill | Issue #174；F10；SR-034/035/037；PR #170 |
| 2026-11-30 | 0.3.2 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 将身份映射与 Registration 设计交付物限定为加速 Callable 契约要求时的条件性前置；不默认查询 Registration | 避免把 UE Registration 变成 SR-036 默认流程 | Issue #174；F10；SR-034/035/037；PR #170 |
| 2026-11-30 | 0.3.3 | GPT-6.2（ChatGPT） | §2～§4、AC、修订记录 | 将传输请求存在性、接收方参与关系和已接受状态的验证责任移交 SR-036 Skill Procedure，通过权威 READ Tool 获取；Host 仅校验 Intent / Goal 结构、证据和 actor 来源 | 避免 Host 在没有业务 Tool 的情况下声称知道当前用户是否为接收方或传输是否已接受 | IR-010；F02；F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.3.4 | GPT-6.2（ChatGPT） | §3.1、§4、AC-036-11、修订记录 | 与 SR-035 Host 顺序编排对齐：业务 Skill 正常结束后 Host 才调用 SR-036，SR-036 独立 READ 验证网站请求；明确缺失网站/目录 READ 发布合同不能用 OpenAMSM 查询顶替 | 不假设已发布 CA-SL 1.6.0 提供 nested Skill Call，不让缺失的业务 Tool 引发越权网络 Mutation | IR-010；F01/F02/F10；SR-034/035/037；PR #170 |
| 2026-12-01 | 0.3.5 | DeepSeek Harness（lead） | 文档头、§2、AC-036-02/11、修订记录 | 将 acceleration_accept 统一为 accelerate_accept；修订表统一为 7 列 | 关闭独立复评 P1-01，保持 SR-036 只处理已确认的加速同意 | IR-010；F10；SR-034/035/037；Review #6128570142；PR #170 |
