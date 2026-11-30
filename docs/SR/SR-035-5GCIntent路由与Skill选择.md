# SR-035：Intent Skill 委派与 5GC 业务 Skill 精确选择

> 文档类型：软件需求（SR）  
> SR 版本：0.5.8  
> 状态：DRAFT（待专项设计与独立评审；未授权实施）  
> 上游需求：[IR-010](../IR/IR%20总登记册.md#ir-010)  
> 功能归属：F10.03 Intent Skill 委派与 5GC Skill 精确选择  
> 设计中心 / 目标实施仓：odango-chan/ca-agent-next（Host-governed Skill Delegation；复用 F02 Catalog / Resolver）  
> 设计依据：[F10 UE 意图交互与处理设计说明书](../设计说明书/F10-UE意图交互/UE意图交互与处理设计说明书.md) §3、§5、§7；F01 Agent Core / Host、F02 Skill 管理与选择  
> 关联 SR：SR-034（Intent Skill / ProducedGoal）、SR-036（可选加速网络资源准备 Skill）、SR-037（委派失败与 UE 响应）  
> 参考资料：ca-skills/skills/5gc-intent；ca-agent-demo#118（仅参考实现）  
> 修订日期：2026-11-30  
> 全局评审范围：继承根目录 Agent.md 的 review_scope。  
> 本文局部非目标：第二套 Resolver / Catalog、Skill 自行加载或执行其他 Skill、通用跨领域规划平台或 Wi-Fi 文件传输。

## 1. 目标

将 Intent Skill 返回的 IntentDraft 经 Host 结构、证据和来源校验后构造成 canonical ProducedGoal，再由同一个 F02 Resolver 使用 when 选择业务 Skill。首期只有一个业务 Intent file_transfer，由五种 Operation 区分 send、accept、reject、acceleration_accept、acceleration_reject。根 Intent Understanding Skill 通过可信入口 Event type 的 when 选择；它不依赖尚未被 LLM 理解的 input.intent。

本 SR 负责 F02 唯一 Catalog / Resolver 在根 Skill 绑定和 ProducedGoal 后的业务 Skill 选择 / 委派、typed selection input、父子 Invocation 生命周期、精确 Artifact 选择 / 加载和权限隔离。File Transfer Business Skill 通过 Procedure 调用已准入 READ Tool 解析实体 mention（例如“小王”）并查询网站传输状态；Host 不调用业务 Tool、不判断用户是否存在或是否为某传输请求参与者。SR-036 只负责接收方明确同意加速后的最小 5GC 加速网络资源准备；普通传输使用网站现有基础网络，不属于 SR-036。不创建第二套 Resolver，也不允许 Skill 自行读取其他 Skill Package 或直接启动 Runtime。

## 2.1 唯一 Intent 与 Operation 的路由边界

| intent | operation | F02 / 业务 Skill 处理 | 是否委派 SR-036 |
|---|---|---|---|
| file_transfer | send | File Transfer Business Skill 通过 READ Tool 将收件人 mention 解析为真实用户；不启动网站上传 | 否 |
| file_transfer | accept | File Transfer Business Skill 查询当前操作人可见的待处理请求；网站负责记录接受状态和普通传输 | 否 |
| file_transfer | reject | File Transfer Business Skill 查询目标请求并返回结果；网站负责拒绝状态和网站流程 | 否 |
| file_transfer | acceleration_accept | File Transfer Business Skill 使用权威 READ Tool 验证请求、参与者、已接受状态；满足条件后通过同一 F02 Resolver 委派 SR-036 | 仅验证通过后 |
| file_transfer | acceleration_reject | 明确拒绝加速，不触发网络 Mutation；网站普通分块传输继续 | 否 |

规则：

1. 全部五种交互共享同一个 intent=file_transfer；不得再建发送 / 接受 / 加速三个 Intent 家族。
2. 每个 ProducedGoal 只携带一个明确 operation；多操作不得合并成一个 Goal。
3. File Transfer Business Skill 是业务处理角色，不是第二个 Router。它通过 Procedure 调用已准入 READ Tool 解析业务实体和查询权威网站状态；精确 Tool / Owner 身份必须以已发布 Interface Package 为准，本 SR 不猜测名称。
4. 网站仍负责文件选择、文件大小计算、上传、接收方弹窗、接受 / 拒绝 UI、普通分块传输和加速询问；Agent 不提供 transfer.start。
5. 接受文件不等于同意加速。仅 acceleration_accept 有资格进入 SR-036；acceleration_reject 不触发 SR-036。
6. Host 不查询用户目录、传输请求或业务状态；无法解析或查询时由业务 Skill 澄清 / 失败，禁止猜测身份或状态。

## 2. 路由原则

1. 复用 F02 唯一 SkillCatalog / Resolver。根 Intent Skill 与被委派的子 Skill 都必须来自当前活动 Catalog generation；不得创建第二套 Resolver / Registry。
2. 根 Intent Understanding Skill 是普通 Assurance Skill，作者源 when 唯一位于 assurance/contract.yaml。首期根入口条件固定为：event.type == "amf.intent-handler.request"。该条件只匹配 SR-033 的可信自然语言入口 Event；它不读取用户文本、不读取 input.intent，因为 Intent 此时尚未产生。首期根 Intent Skill 必须形成唯一 true 候选；多个 true 或无 true 均 fail closed，不调用 Routing LLM。
3. 根 Intent Skill 使用 F04 Model Loop 返回未经信任的 IntentDraft。模型未理解时不产生 intent；Host 只做 Schema、原文 byte-span、Operation allowlist、actor 来源和字段边界校验，不查询用户目录、网站传输请求或参与者状态。只有 Host 生成的 canonical ProducedGoal 才能进入第二阶段选择。
4. Host 将 ProducedGoal 作为 typed internal selection input 交给同一个 F02 Resolver；该输入不是外部 Event，不创建新 Run / response obligation。此阶段只在根级业务 Skill 候选范围内选择 File Transfer Business Skill；SR-036 等委派子 Skill 不进入根级候选。目标 File Transfer Business Skill 的 when 在其 assurance/contract.yaml 中读取 input.intent（以及需要区分目标时的 input.operation），例如 input.intent == "file_transfer"。Resolver 不要求 entities 中的 mention 已解析。
5. File Transfer Business Skill 的 Procedure 负责通过已准入 READ Tool 查询用户目录 / 网站传输请求和权威业务状态。唯一匹配继续；无匹配、多匹配、请求过期或参与者关系不成立时，由 Skill 返回澄清 / 拒绝，不得让 Host 猜测，也不得执行 Mutation。
6. 只有 File Transfer Business Skill 已通过权威 Tool 结果确认当前操作人是目标接收方、传输已接受且 acceleration_accept 有效时，才由 Host 发起 SR-036 子 Skill Delegation。SR-036 的候选资格仍由同一个 F02 Resolver 和其自身 when 决定；其 Procedure 仍须验证执行所需的权威前置条件，when 本身不代表业务授权。
7. SR-036 的业务选择条件为 input.intent == "file_transfer" && input.operation == "acceleration_accept"；只有 File Transfer Business Skill 已通过权威 READ Tool 验证业务前置条件并显式请求委派后，Resolver 才在该父 Skill 声明的精确 child candidate scope 内求值；SR-036 不属于根级候选，也不把 File Transfer Business Skill 再次作为自身子候选。acceleration_reject、send、accept、reject 不触发 SR-036。
8. 当前 ca-skills skills/5gc-intent 仅是历史路由策略参考；其现有 SKILL.md 声明不作为 Runtime 执行跳，不得直接视为符合要求的 Intent Understanding Skill。
9. Skill Delegation 不授予子 Skill 超出自身已发布 Artifact / Capability Scope 的权限。父 Skill 的 Capability Scope 不传递给子 Skill，子 Skill 也不能读取父 Skill 的私有资源；仅通过显式 ProducedGoal / allowlisted handoff fields 传递数据。实际 sender SUPI 留在 Host-owned Context，不属于 ProducedGoal；Host 只按子 Skill 所需的最小权限投影，不向 Intent Skill / Routing LLM 暴露。
10. Host 必须记录 parent/child Skill identity、Invocation correlation、Catalog generation、ProducedGoal reference、选择候选集和结果。**每个子 Skill Result 直接返回发起它的同一 Skill Invocation Request**（父 Skill 或 Host），父 Skill 接收后可以继续执行；不得创建独立结果通道、重复外部 Event 或第二个 response obligation。根 Host 最终组装唯一外部 Request 响应。
11. 必须定义委派深度 / 次数预算、循环调用检测、重复请求幂等、父子取消 / 失败传播、超时与响应义务归属。默认禁止无限递归、隐式 retry 和模型自我扩权。
12. Skill 选择是执行入口选择，不是 Tool / Callable 选择。Callable 的可用性和权限由被选 Skill、Interface Package 与 Runtime 决定。

### 2.2 调用级结果返回

SR-034 的根 Intent Understanding Skill 返回未经信任的 IntentDraft 作为其原 Skill Request 的正常 Result；调用方 Host 校验后才构造 ProducedGoal。SR-035 的业务 Skill Request 以 Host 为调用方，其结果返回 Host；SR-036 的子 Skill Request 以委派它的父 Invocation / Host 为调用方，其 Result 先返回父调用方，不直接完成 UE 外部 Request。

普通返回不经过 Runtime Action Boundary，不计 Action Budget；调用期间的真实 READ / MUTATION Action 仍经过 F04。失败、超时和取消按原 Request 与 parent/child Invocation 关联传播。Skill Result、ProducedGoal handoff、外部 Delivery 是不同对象，不为 Result 引入第二条通道。

### 2.3 子 Skill 采用普通 Host Invocation，而非额外 Action

**决议：**父 Skill 请求执行另一个 Skill 时，调用 Host 管理的内部 Child Skill Request；Host 在创建子 Invocation 前校验权限、父 Invocation 和 Goal，再使用 **F02 既有 Resolver** 在精确 child candidate scope 内执行 when 选择、绑定和加载。子 Skill 的最终 Result / Error 通过同一 Child Skill Request 的返回路径交回调用方。调用方可以继续执行原 Procedure；不创建额外 Event、Run、response obligation 或独立 Result 通道。

- 本 SR **不新增 `host.skill.delegate` system Capability**，不把 Child Skill Request 包装成 `ModelProposal` / `Runtime Action Request`，不让其进入 F04 Action Boundary。父 Skill 发起内部调用仍是受 Host 审批的控制面操作，而非任意模型直接加载 Skill 或扩大 Capability Scope。
- 业务模型输出对委派的建议永远是不可信输入；模型无法指定任意 Skill ID、Artifact、Resolver、Provider、Callable 或 candidate scope。只有父 Skill 公开契约允许的子候选、Host 校验通过的业务 Goal 和已确认的业务前置事实，才能由 Host 转换为可执行的 Child Skill Request。
- 对首期 `acceleration_accept`，父业务 Skill 必须通过已准入 READ Tool 获得目标传输请求存在、当前 actor 是接收方、已接受且授权有效的权威事实。Host **只校验这份有来源的执行结果/允许的交接投影的结构与调用权限，不自己查询网站事实**；随后才准入子调用。SR-036 仍在 Mutation 前按自己的 Procedure 复查必要前置条件。
- `when` 是候选资格而非业务授权；根业务 Skill 候选范围与父 Skill 显式声明的 child candidate scope 必须隔离，子 Skill 不能在根级选择阶段被命中。

**概念性内部调用契约（设计级字段含义，不是已发布 wire DTO）：**

| 对象 | 必需语义 | 来源 / 权限 |
|---|---|---|
| ChildSkillRequest | root Run 引用、parent Invocation 引用、Host 生成的 child Request/Invocation correlation、canonical ProducedGoal 引用、当前 Catalog generation、精确 child candidate scope、允许交接字段引用、剩余 deadline/调用预算、idempotency identity | Host 依据存活父 Invocation 和冻结 Artifact 契约生成；父 Skill 不得自行填写任意 Skill / Callable 身份 |
| F02 Selection | 同一 Resolver、typed intent+operation input、精确候选、唯一有效命中、已发布 Artifact identity | F02 / Host；无候选、多 true、CEL 错误或代际不匹配均 fail closed |
| ChildSkillResult | child Request/Invocation correlation、terminal status、业务结果或安全错误（互斥）、来源与已审查的执行摘要 | 子 Skill 执行结束后沿原 Child Request 返回；不得跨父 Invocation 重新绑定 |
| Parent completion | 父 Skill 处理子 Result 后直接结束并返回本身 Result；根 Host 最终映射 SR-037/F05 响应 | 只有根 Run 拥有原外部 response obligation |

**终结与幂等规则：**

1. 每个 Child Request 最多接受一次有效终结：`SUCCEEDED`、`FAILED`、`CANCELLED`、`TIMED_OUT` 四类相互排斥；状态码属于设计级枚举，最终错误 wire code 仍需对齐 F01/F05。
2. Result 的 request / invocation / parent / root Run / Catalog generation 任一身份不匹配，或业务 Result Schema 不符合当前 Child Skill 的契约时，拒绝交付父 Skill，不执行额外 Tool Action。
3. 同一幂等身份重复调用不得重复产生子 Mutation；同一 Child Request 重复或迟到的 Result 不得二次唤醒父流程。已超时或取消的父 Invocation 不得接收过期成功结果作为新的业务成功。
4. deadline 和预算只可由 Host 继承并收紧；父级取消/超时向活动子 Invocation 传播；子失败由父 Skill 的明确错误处理决定传播或返回业务失败，不允许隐式无限 retry。
5. 无法选择或加载 Child Skill、授权失败、业务事实不足、返回 Schema 无效或父 Invocation 已关闭时 fail closed；不得将缺失结果推断为成功、COMMITTED 或 Delivery 已完成。已执行 Mutation 的 UNKNOWN 只按 Owner 既有 Receipt/Reconcile 机制处理，不因重试 Child Request 再次发起 Mutation。
6. 同一次外部请求仅保留一个 root Run / F05 response obligation；内部 Request/Result 不额外调用 Plugin delivery。

## 3. 精确身份与 Artifact 加载

- 根 Intent Skill 和每个子 Skill 都必须绑定一个精确的 Skill / Variant / Artifact identity（以 F02 当前正式契约为准）。
- Host 必须重新校验所选 identity 仍属于当前 Catalog generation、当前环境可用且符合准入条件。
- Host 必须加载精确 Artifact，并验证它与被选择 identity 一致；不得按名称重新模糊搜索或静默替换为“最新相似版本”。
- 选择证据应关联 parent/child Skill identity、候选集、候选资格、ProducedGoal reference、模型输入 / 输出（若有）、精确 identity 和实际注入的 Skill 内容 / Artifact。
- 如果精确 Artifact 不存在、资格失效或加载校验失败，应明确失败，不得回退到旧 CA-SL 版本或未准入副本。
- 子 Skill 的结果必须绑定发起委派的 parent Invocation / ProducedGoal；迟到、重复、跨 Run 或跨 generation 的结果不得唤醒其他父流程或重复业务 Mutation。

## 4. 路由结果

SR-035 需冻结与 F02 Host 选择契约一致的结果语义。当前业务语义至少区分：

- RESOLVED：唯一精确 Root Skill 已选择并加载；
- NEEDS_CONTEXT：意图缺少选择所必需的业务信息；
- NEEDS_EXTENSION：当前 Catalog 没有覆盖该意图的已准入 Skill；
- REJECTED：模型 / 调用方返回未提供或不合法的候选身份。

具体 wire Schema 和错误标签由设计评审与 F02 现有契约对齐，不在本 SR 拆分阶段另造第二套结果 DTO。

## 5. 非目标

- 不允许 Intent Skill 直接加载或执行目标 Skill；必须经 Host / F02 Delegation。
- 不在路由阶段把用户可见名称转换成 IMSI；身份查询由实际被选中的业务 Skill 在其规划阶段调用已准入 READ Capability。
- 不负责发送接收邀请 / 加速询问，不负责文件上传、文件数据面启动或 Gateway 生命周期；这些由既有外部机制和文件传输系统负责。
- 不推断当前网络状态、环境网络策略或 Provider Binding。
- 不生成 Procedure / Callable invocation，不决定是否创建 PDU Session、Edge Cache 或 Virtual Group。
- 不修改 ca-skills 的 Intent Skill 作者源；如果设计审查确认现有 `5gc-intent` 必须从路由策略改为可执行 Runtime Skill，需明确关联 SR-034 / ca-skills 实施范围。
- 不引入 Skill 市场、跨组织发现、服务发现或第二套授权系统。

## 6. 依赖分类

### 设计依赖

- SR-034 的 Intent Skill / ProducedGoal Schema 与显式来源语义。
- F01 的 Host / Agent Core Invocation 协调边界。
- F02 Catalog / Resolver / exact Artifact load 契约，以及需要新增的 Host-governed child Skill delegation contract。
- SR-036 的首期业务 Skill identity 与适用范围；其职责仅覆盖接收方明确同意后的最小加速网络资源准备。
- CA-SL 1.6.0 的 Skill Artifact / Assurance 契约；when 仅位于 assurance/contract.yaml。

### 实施依赖

- ca-agent-next 当前 F02 Resolver / Catalog 是唯一候选资格与精确 Artifact 加载权威；需设计 Host-mediated child Invocation，而不是 Skill-to-Skill 直接加载。
- SR-035 达到 READY 后才创建 ca-agent-next 实施 Issue；不以 SR-036 所有网络 Callable 均已发布作为机制设计评审的默认阻塞。

### 系统集成依赖

- SR-034 的真实 ProducedGoal；
- SR-036 的可加载 CA-SL 1.6.0 可选加速网络资源准备 Skill Artifact；
- F02 对根 Intent Skill 和子业务 Skill 的精确选择、加载及委派证据。

## 7. 验收条件

| AC | 验收内容 |
|---|---|
| AC-035-01 | 根 Intent Skill 与子 Skill 均复用 F02 唯一 Catalog / Resolver；未新增第二套 Resolver / Registry。 |
| AC-035-02 | 根 Intent Understanding Skill 由可信 Event type 的 when 确定性选择；不依赖 input.intent，不调用 Routing LLM，不读取原始 Artifact；无唯一 true 候选时 fail closed。 |
| AC-035-03 | Host 只接受 SR-034 校验生成的 canonical ProducedGoal；同一个 F02 Resolver 使用 typed internal selection input 和 when 选择 File Transfer Business Skill；唯一 Intent + 五种 Operation 有明确映射；IntentDraft 不进入 F02。 |
| AC-035-04 | 子 Skill 仅在父 Skill 允许且由 Host 收窄的精确 child candidate scope 内使用同一 F02 Resolver；首期 IR-010 必须唯一 true，多个 true / 无 true / CEL ERROR 均 fail closed，不用 Routing LLM 消歧，不接受模型指定候选或 identity。 |
| AC-035-05 | 未准入、过期、伪造、不可加载、跨 generation 或不属于候选集的 Skill identity 均被拒绝。 |
| AC-035-06 | Parent / child Invocation、ProducedGoal handoff、同一 Request 的直接 Result / Error 返回、调用预算、循环检测、重复委派和失败传播均有明确契约与测试；子 Skill Result 返回原父调用方，外部 response obligation 始终唯一。 |
| AC-035-07 | 父子 Skill 权限隔离；Capability Scope 不继承，Package 私有资源不跨 Skill 暴露。 |
| AC-035-08 | 选择 identity 与实际加载 / 注入的 Artifact 精确一致，记录候选集、generation 和因果 provenance。 |
| AC-035-09 | NEEDS_CONTEXT / NEEDS_EXTENSION / REJECTED / delegation failure 进入 SR-037 对应响应语义；不因失败调用任意 Tool 或未准入 Skill。 |
| AC-035-10 | 委派复用 Host 管理的普通 Child Skill Request / Result，不新增 `host.skill.delegate` system Capability、Action Proposal 包装或 Result 通道；Host 校验父 Invocation、ProducedGoal、child candidate scope、generation、权限、deadline 和预算后调用同一 F02 Resolver，Result 返回原父 Request；无权限或错误必须 fail closed。 |
| AC-035-11 | 不存在 Agent `transfer.start`；网站上传启动由网站负责；接收 / 加速决定的请求关系和当前 actor 由业务 Skill 通过权威 READ Tool 核验，Host 只检查证据交接与调用授权；重复 / 冲突决定有幂等和拒绝规则。 |
| AC-035-12 | 网站先计算文件大小再启动上传，上传启动后弹窗通知；接收方接受后网站实时传输已可用数据块，并在普通传输期间询问加速；仅加速同意委派 SR-036；加速准备失败不影响普通传输。 |
| AC-035-13 | “小王”等实体 mention 由 File Transfer Business Skill 通过已准入 READ Tool 解析；Host 不调用业务 Tool、不把 mention 当作已解析用户 ID；无匹配 / 多匹配由 Skill 澄清。 |
| AC-035-14 | 接受状态、请求参与者关系和网站传输状态由业务 Skill 通过权威 Tool 查询；Host 只校验 Goal 结构与可信来源，不凭上下文推断业务状态。 |
| AC-035-15 | 根 Intent Skill 的 when 只使用可信 ingress Event type；业务 Skill 的 when 只使用 ProducedGoal 的 typed input.intent / input.operation；两阶段共用唯一 F02 Resolver，不引入第二套 Intent Router。 |
| AC-035-16 | INV-01～INV-16 覆盖直接 Request/Result、唯一外部响应义务、parent/child correlation、generation pin、重复/迟到/取消/超时、F04 Action 预算与 Owner UNKNOWN；全部测试状态明确区分 Fake / 接口 / 真实 E2E，当前产品 NOT_RUN。 |

### 7.1 Request / Result 接口验收矩阵（设计基线，产品 NOT_RUN）

下表是未来正式 Host / F02 / F04 联合验收的固定场景，不是当前已跑过的测试。全部场景必须核对 Request/Invocation correlation、root Run、Catalog generation、候选范围、F04 Action 计数和外部 F05 Delivery 次数。

| Case | 输入 / 触发 | 必须断言 |
|---|---|---|
| INV-01 | 根 Intent Skill 成功理解 `file_transfer/send` | IntentDraft 只作为原根 Skill Request 的 Result 交 Host；Host 校验产生唯一 ProducedGoal；不得把 Draft 当 UE Response |
| INV-02 | Intent 未理解 / Operation 不明确 | 原根 Request 返回 NEEDS_CONTEXT / 明确失败；ProducedGoal=0，业务 Child Request=0，额外 external Event=0 |
| INV-03 | 正常 `send` 且 recipient mention 为“小王” | Host 不调用目录 Tool；业务 Skill READ Tool 解析且 Result 回复其 Host Request；未解析 mention 不阻止 Goal |
| INV-04 | `acceleration_accept` 且权威 READ 证实当前 actor 已接受 | 父 Skill 请求 Host 内部 Child Request；同一 F02 在精确 child scope 唯一选择 SR-036；子 Result 回父 Skill，最终外部 Response 恰好一次 |
| INV-05 | `acceleration_reject` / `accept` / `reject` / `send` | 不建立 SR-036 Child Request；加速 Mutation=0 |
| INV-06 | 父 Invocation 不存活 / 跨 root Run / 非法候选 / 任意 Skill ID | Host 在 Child Invocation 创建/派发前拒绝；Tool dispatch=0，不创建第二个 Run 或 external response obligation |
| INV-07 | 多个 child when 为 true、无 true、when ERROR 或 Catalog generation 不匹配 | fail closed，禁止 LLM 猜选、旧 Artifact 回退或隐式扩大候选集 |
| INV-08 | 重复 Child Request 使用相同幂等身份 | 只执行一次合法子调用；重复不造成额外 Tool Mutation / Result delivery |
| INV-09 | 错 parent / request / invocation / generation 的 Child Result | 拒绝关联，父 Skill 不得被唤醒，不触发重复 Tool / Delivery |
| INV-10 | Child Result 在父取消 / 超时后迟到 | 不把迟到成功升级为父成功，不重启已结束父 Invocation，不重复外部响应 |
| INV-11 | Child Result 业务 Schema 无效，或没有终结状态 / status 冲突 | 同一个 Child Request 失败并传播安全错误，不将其视为正常 SUCCEEDED |
| INV-12 | 父 Skill 执行中 READ / MUTATION，经 F04，之后返回 Skill Result | 真实 Action 按 F04 计预算并留 Trace；Skill Result 本身不计 Action、不 dispatch Tool |
| INV-13 | 模型请求任意子 Skill ID 或试图调用 `host.skill.delegate` | 不存在此 system Capability 入口；Host 拒绝未经批准的内部 Child Request，F02 只选择允许候选 |
| INV-14 | Child Tool 返回 UNKNOWN / 网络 Mutation 未得 COMMITTED 证明 | Result / HTTP 2xx 不提升为业务 COMMITTED；遵守 Owner Receipt / Reconcile 与外部响应 UNKNOWN 规则 |
| INV-15 | Child Skill 失败，父 Skill 返回可解释失败 | 子结果回原 Request；父 Skill 直接完成原业务 Request，根 Host 按 SR-037/F05 一次回复；不额外开外部 Event |
| INV-16 | F01 SR-002 现有 ModelProposal-only API 对照 | 必须证明完整 Skill Invocation 接口已扩展或适配并可真实返回结构化 Result；在无产品证据前标记 NOT_RUN，而不是用设计或 Fake 误报 E2E PASS |

首期机制测试可以用 Fake Child Skill / Fake READ Provider 验证关联和零额外调用；真实模型理解、真实已发布 Artifact、业务 READ 契约和端到端 AMF/UE 返回分别验收，不能相互替代。

## 8. 设计交付物

- Root Intent Skill 的 when 入口条件与证据；覆盖唯一 true 候选、无候选和多 true fail-closed；
- 选中前仅使用已发布的选择投影与已检查的 when，选中后才绑定完整 `SKILL.md`、references 按需加载的证据；
- Host-validated canonical ProducedGoal → File Transfer Business Skill eligibility / candidate mapping；IntentDraft 不进入 F02；
- Host → F02 delegation request / response contract，含 parent/child Invocation、Goal reference、Catalog generation 与错误语义；
- Host 内部 Child Skill Request / Result 的概念字段与终结语义、Caller / Parent / Root correlation、来源与精确候选权限；不使用新 system Capability、ModelProposal 或 Runtime Action Boundary 承载委派；
- 精确 Artifact identity / load / injection 关系；
- 调用深度 / 次数预算、循环检测、幂等、取消 / 失败传播和权限隔离；
- IR-010 根 Intent、根业务及 child scope 的 when 唯一 true 证据；多 true / 无 true / CEL ERROR 拒绝和不调用 Routing LLM 的测试；
- 选择失败、过期身份、候选集变化、跨 parent/generation、重复 Child Request/Result、迟到、超时、取消和父流程关闭负例；
- 唯一 Intent + 五种 Operation 到 File Transfer Business Skill / SR-036 的路由矩阵；
- 网站传输请求引用的可信来源、接收 / 加速决定的参与者校验、重复 / 冲突与幂等规则；
- File Transfer Business Skill 的精确发布身份、用户目录 / 网站传输状态 READ Tool 依赖，以及 SR-036 child Skill 的精确发布身份。

## 9. 实施与留痕门禁

本 SR 只追踪 Next 中央设计。设计 READY 后创建 ca-agent-next 实施 Issue。不得以 ca-agent-demo PoC 或作者报告代替 Next 产品实现与验收证据。

## 修订记录

| 日期 | 版本 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 从 IR-010 / F10 拆出 5GC Intent 路由与精确 Skill 选择 SR | 将 Goal 生成、Skill 路由和领域 Skill 执行拆分为独立责任 | IR-010；SR-034/036；PR #170 |
| 2026-11-30 | 0.2.0 | 将 F10.03 调整为 Host-governed Skill Delegation；Intent Skill 通过 ProducedGoal 请求子 Skill，Host 使用唯一 F02 Resolver 完成选择与加载 | 统一 Skill 抽象并补齐原 F10 设计中禁止 Skill-to-Skill 的错误限制 | Issue #168/#174；SR-034；F01/F02；PR #170 |
| 2026-11-30 | 0.3.0 | 明确 F02 对根 / 子 Skill 均先使用 Event / ProducedGoal 与已发布 Skill Header / Routing Metadata 形成候选；选中后才加载完整 SKILL.md /  | 对齐分层 Skill 加载约定，并解决 opaque Event 下的根 Skill 选择信息不足问题 | Issue #174；F02；SR-034；F10；PR #170 |
| 2026-11-30 | 0.3.1 | 明确实际 sender SUPI 不属于 ProducedGoal，留在 Host-owned Context，并通过子 Skill allowlisted context 最小授权传递 | 防止敏感身份标识混入业务 Goal、模型输入或父子 Skill 全量上下文 | Issue #174；SR-034；F05；F10；PR #170 |
| 2026-11-30 | 0.3.2 | 明确 Intent Skill 返回 IntentDraft，Host 校验并生成 canonical ProducedGoal 后才发起 Delegation；F02 拒绝未经校验的 Goal | 将 Goal 发布权固定在 Host，防止模型输出直接驱动子 Skill 选择 | Issue #174；SR-034；F02；F10；PR #170 |
| 2026-11-30 | 0.4.0 | 将 F02 路由从单一 file_transfer.prepare 扩展为三种 Intent 家族及其操作；明确 transfer.start 是协同流程启动、逐接收方接受 / 加速决定独立、普通传输不等待加速；Agent 不负责通知和文件数据面 | 对齐首期三段交互及上传 / 接收方交互并行的业务流程 | Issue #174；SR-034/036/037；F10；PR #170 |
| 2026-11-30 | 0.5.0 | 撤回 Agent transfer.start；明确网站计算大小、启动分块上传、上传后弹窗通知、接受后普通分块传输并同步询问加速；仅明确同意加速时委派 SR-036 | 对齐用户澄清的网站工作流和 SR-036 仅负责可选加速网络准备 | Issue #174；F10；SR-034/036/037；PR #170 |
| 2026-11-30 | 0.5.1 | 将子 Skill 身份与交付物明确为可选加速网络资源准备 Skill；只有接收方已接受且明确同意加速才委派 | 对齐 SR-036 收缩后的首期职责 | Issue #174；SR-036；F10；PR #170 |
| 2026-11-30 | 0.5.2 | 将 SR-035 的子 Skill 交付身份统一命名为 File Transfer Acceleration Network Preparation；不再保留普通网络资源准备 Skill 的旧名称 | 对齐 SR-036 当前只负责明确同意后的可选加速网络准备 | Issue #174；SR-036；F10；PR #170 |

| 2026-11-30 | 0.5.3 | GPT-6.2（ChatGPT） | §1～§8、修订记录 | 将 F02 路由改为根 Intent Skill 由可信 Event type 的 when 选择，ProducedGoal 后同一 Resolver 按 input.intent / input.operation 选择业务 Skill；明确实体解析和业务状态查询由业务 Skill 调用 READ Tool，Host 不查询外部业务事实 | 修复 Host 负责解析“小王”及验证网站状态的责任越界；保持 when 唯一、Resolver 唯一、Tool 查询归 Procedure | IR-010；F02；F10；SR-034/036/037；Issue #168/#174；PR #170 |

| 2026-11-30 | 0.5.4 | GPT-6.2（ChatGPT） | §2、修订记录 | 明确根级业务 Skill 选择只匹配 File Transfer Business Skill；SR-036 仅在父 Skill 显式委派后、于其 child candidate scope 中由同一个 F02 Resolver 选择 | 防止 SR-036 的 when 在根级候选集中造成多重匹配 | IR-010；F02；F10；SR-036；PR #170 |

| 2026-11-30 | 0.5.5 | GPT-6.2（ChatGPT） | Skill Request/Result 与外部响应边界、修订记录 | Skill Result 直接返回原 Invocation Request 调用方，不新建独立 Result 通道；内部 Result 与最终 UE Response 分离 | 按用户最新裁定简化返回路径，保持 F04 Action Boundary 和 F05 response obligation 单一权威 | IR-010；SR-034/035/037；F01/F04/F10；PR #170 |

| 2026-11-30 | 0.5.6 | GPT-6.2（ChatGPT） | §2.3、AC-035-10、交付物、修订记录 | 冻结 Host 内部普通 Child Skill Request → Result 作为委派路径，取消额外 host.skill.delegate/ModelProposal 承载方案；明确子请求身份、候选范围、返回状态、幂等和取消/失败传播 | Skill 调用与返回使用同一 Request 路径；委派是 Host 控制面而非 Tool Action，同时保证 F02 和 F04 的既有职责边界 | IR-010；F01/F02/F04/F10；SR-034/036/037；PR #170 |

| 2026-11-30 | 0.5.7 | GPT-6.2（ChatGPT） | §7.1、AC-035-16、修订记录 | 增加 INV-01～INV-16 可执行正反例矩阵，覆盖正常返回、错误传播、权限/代际/幂等、Action 计数与外部单次 Delivery | 将内部 Request/Result 决议转换为实施方可逐项验证的标准，保持真实产品结果 NOT_RUN | IR-010；F01/F02/F04/F05；SR-034～SR-037；PR #170 |

| 2026-11-30 | 0.5.8 | GPT-6.2（ChatGPT） | Request/Result、when 与模型动作边界 | 清理新普通 Skill Request/Result 方案与旧 ModelProposal-only / 多候选 LLM 路由的规范冲突，固定 IR-010 唯一确定性 when | 保证 Skill 正常完成不是 Action，候选多 true 不会被模型猜选 | IR-010；F01/F02/F10；SR-034/035；PR #170 |
