# SR-035：Intent Skill 委派与 5GC 业务 Skill 精确选择

> 文档类型：软件需求（SR）  
> SR 版本：0.5.2  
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

将 Intent Skill 返回的 IntentDraft 经 Host 校验并构造成 canonical ProducedGoal，再由 Host 根据三种 Intent 家族及具体操作，通过唯一 F02 Resolver 选择真正需要的已发布、已准入 Skill。首期根 Intent Skill 统一理解“我要传”“我接受”“我要加速”三种 Intent；网站负责文件选择、大小计算、上传启动、接收方弹窗、接受决定后的普通分块传输和加速询问。Agent 不提供 `transfer.start`，也不控制网站文件流程。SR-036 **只负责接收方明确同意加速后的最小 5GC 加速网络资源准备**；普通传输使用网站现有基础网络，不属于 SR-036。

本 SR 负责 F02 唯一 Catalog / Resolver 在根 Skill 绑定和子 Skill 委派中的使用方式、三种 Intent 家族及其操作到业务 Skill 的受控路由、委派请求与结果契约、父子 Invocation 生命周期、精确 Artifact 选择 / 加载和权限隔离。不创建第二套 Resolver，也不允许 Skill 自行读取其他 Skill Package 或直接启动 Runtime。

## 2.1 首期三种 Intent 的路由边界

| Intent 家族 | 操作 | 网站 / Host 的处理 | SR-036 是否执行 |
|---|---|---|---|
| 我要传 | `file_transfer.request` | 发起者在网站选择文件和接收方；网站计算文件大小并启动上传。若该 Intent 送入 Agent，只用于理解 / 关联请求，不启动上传 | 否 |
| 我接受 | `recipient.accept` / `recipient.decline` | 网站在上传启动后弹窗通知接收方并记录决定；接受后网站开始传输已可用的数据块。若该决定送入 Agent，只用于理解 / 关联状态 | 否 |
| 我要加速 | `recipient.acceleration.accept` / `recipient.acceleration.decline` | 网站在普通分块传输进行时询问加速；Host 校验当前操作人是该请求的接收方，且已接受传输 | **仅明确、有效同意时执行**；拒绝、未回复、过期或关联不确定时不执行 |

规则：

1. 三种 Intent 家族由同一个根 Intent Skill 理解；不是三个独立模型或三套 Resolver。
2. 发起者点击网站“上传”是网站自己的动作。**不存在 Agent 的 `transfer.start` 操作**；不得把网站上传按钮或上传开始事件伪装成 Agent Intent 操作。
3. 网站先计算文件大小，再启动分块上传；上传启动后由网站直接向登录的接收方弹窗通知。Agent 不负责文件大小 / 预计耗时计算，也不发送通知。
4. 接收方接受后，网站即可对该接收方传输当前已上传可用的数据块；不等待整个文件上传完成。上传与接收方下载按数据块实时并行。
5. 接收方接受后，网站一边按普通网络条件继续传输，一边询问是否加速。接受传输不等于同意加速。
6. 只有接收方明确同意加速，且 Host 验证该决定与当前接收方、网站传输请求引用正确关联后，才通过唯一 F02 Resolver 委派 SR-036。
7. SR-036 资源准备和权威生效验证期间，网站的普通分块传输继续；加速资源验证生效后，网站只对后续数据块使用加速后的网络条件。
8. 接收方拒绝加速、尚未回复、决定过期或身份 / 请求关联不确定时，不执行加速 Mutation。加速准备失败 / UNKNOWN 不取消普通传输。
9. 多个接收方的接受决定、加速决定和加速资源状态逐一处理；一个接收方的决定不覆盖或阻塞其他接收方。
10. 网站控制上传、通知、接受交互、普通传输和分块调度；Agent 只处理实际送达的 Intent / 可信业务事实，不启动、代理或搬运文件数据。

## 2. 路由原则

1. 复用 F02 唯一 SkillCatalog / Resolver。根 Intent Skill 与被委派的子 Skill 都必须来自当前活动 Catalog generation；不得创建第二套 Resolver / Registry。
2. 首期相同的 AMF Intent Event 不依赖 Plugin 解码业务语义；F02 根 Intent Skill 选择使用规范化 Event metadata 与已发布 Skill Header / Routing Metadata。若只有一个合格候选则直接绑定；若存在多个候选，则按 F02 已定义的候选资格与 Header-level routing / disambiguation 规则选择，不能读取原始 Artifact 自然语言，也不新增 Event→Skill 业务路由表。完整 `SKILL.md` / preload 只在选中后加载。
3. 根 Intent Skill 使用 F04 Model Loop 返回未经信任的 IntentDraft；Host 校验后生成 canonical ProducedGoal。随后由 Host 发起 Host-governed Delegation。SR-035 必须评估并冻结委派请求的承载方式；优先评估复用现有 Action Boundary 的 Host-owned system Capability（候选名 `host.skill.delegate`），而不是新增 Model Loop 或第二套 Provider。模型不得直接指定任意 Skill ID、加载 Package、创建 Runtime 或调用目标 Skill。
4. Host 只接受本 SR-034 规定的 canonical ProducedGoal，拒绝 IntentDraft、原始模型输出或未经 Host 校验的 Goal。随后调用同一个 F02 Resolver 选择子 Skill。Resolver 仅根据 ProducedGoal 的规范化业务语义、已发布 Skill Header / Routing Metadata、当前 Catalog 资格与目标 Skill 契约形成候选；精确选择后由 Host 加载完整子 Skill `SKILL.md` / preload，并核对 Artifact identity。
5. 只有 `recipient.acceleration.accept` 且接收方 / 请求关联通过 Host 校验时才委派到 SR-036；`file_transfer.request`、`recipient.accept` / `recipient.decline` 和 `recipient.acceleration.decline` 不触发 SR-036。wifi-file-transfer 不在本批范围。当前 ca-skills `skills/5gc-intent` 仅是路由策略参考，其现有 SKILL.md 明确声明不作为 Runtime 执行跳；不得在未重构前把它视为符合要求的 Intent Skill。
6. 只有多个合格子 Skill 候选且现有确定性规则无法唯一选择时，才允许模型在 Host 提供的精确候选集合内消歧；候选唯一时不额外调用 Routing LLM。Intent Skill 的理解调用与 F02 候选消歧调用分开统计。
7. Skill Delegation 不授予子 Skill 超出自身已发布 Artifact / Capability Scope 的权限。父 Skill 的 Capability Scope 不传递给子 Skill，子 Skill 也不能读取父 Skill 的私有资源；仅通过显式 ProducedGoal / allowlisted handoff fields 传递数据。实际 sender SUPI 留在 Host-owned Context，不属于 ProducedGoal；Host 只按子 Skill 所需的最小权限投影，不向 Intent Skill / Routing LLM 暴露。
8. Host 必须记录 parent/child Skill identity、Invocation correlation、Catalog generation、ProducedGoal reference、选择候选集和结果；子 Skill 的结果按明确契约返回父 Skill / root Run，不创建重复外部 Event 或第二个 response obligation。
9. 必须定义委派深度 / 次数预算、循环调用检测、重复请求幂等、父子取消 / 失败传播、超时与响应义务归属。默认禁止无限递归、隐式 retry 和模型自我扩权。
10. Skill 选择是执行入口选择，不是 Tool / Callable 选择。Callable 的可用性和权限由被选 Skill、Interface Package 与 Runtime 决定。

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
| AC-035-02 | 相同 AMF Intent Event 不依赖 Plugin 解码业务语义；F02 使用 Event metadata 与已发布 Skill Header / Routing Metadata 选择根 Intent Skill；唯一候选直接绑定，多候选按受约束 Header-level routing / disambiguation 处理；不增加 Event→Skill 路由表或读取原始 Artifact。 |
| AC-035-03 | Host 只接受 SR-034 校验生成的 canonical ProducedGoal；三种 Intent 家族及其操作有明确的路由映射；仅在确实需要网络准备时使用同一个 F02 Resolver 选择已准入业务 Skill；IntentDraft 不进入 F02。 |
| AC-035-04 | 子 Skill 选择只发生在 Host 提供的精确合格候选集内；候选唯一时不额外调用 Routing LLM，多候选时模型不得输出候选集外 identity。 |
| AC-035-05 | 未准入、过期、伪造、不可加载、跨 generation 或不属于候选集的 Skill identity 均被拒绝。 |
| AC-035-06 | Parent / child Invocation、ProducedGoal handoff、结果返回、调用预算、循环检测、重复委派和失败传播均有明确契约与测试。 |
| AC-035-07 | 父子 Skill 权限隔离；Capability Scope 不继承，Package 私有资源不跨 Skill 暴露。 |
| AC-035-08 | 选择 identity 与实际加载 / 注入的 Artifact 精确一致，记录候选集、generation 和因果 provenance。 |
| AC-035-09 | NEEDS_CONTEXT / NEEDS_EXTENSION / REJECTED / delegation failure 进入 SR-037 对应响应语义；不因失败调用任意 Tool 或未准入 Skill。 |
| AC-035-10 | Delegation request 的精确承载类型 / Schema 已冻结；若采用 `host.skill.delegate` 等 Host system Capability，必须经现有 Action Boundary 校验、不得成为业务 Callable grant、不得接受模型指定任意目标 Skill ID，最终选择仍由 F02 Resolver 完成。 |
| AC-035-11 | 不存在 Agent `transfer.start`；网站上传启动由网站负责；接收 / 加速决定按当前请求 UE 和网站传输请求引用逐一校验，重复 / 冲突决定有幂等和拒绝规则。 |
| AC-035-12 | 网站先计算文件大小再启动上传，上传启动后弹窗通知；接收方接受后网站实时传输已可用数据块，并在普通传输期间询问加速；仅加速同意委派 SR-036；加速准备失败不影响普通传输。 |

## 8. 设计交付物

- Root Intent Skill 的 F02 Header / Routing Metadata 选择条件与证据；覆盖唯一候选直接绑定和多候选受约束消歧；
- 选中前只加载 Header / Routing Metadata、选中后才加载完整 `SKILL.md` / preload 的分层加载证据；
- Host-validated canonical ProducedGoal → child Skill eligibility / candidate mapping；IntentDraft 不进入 F02；
- Host → F02 delegation request / response contract，含 parent/child Invocation、Goal reference、Catalog generation 与错误语义；
- Delegation request 的承载方式评估与冻结：是否使用 Host-owned system Capability（候选 `host.skill.delegate`）并复用现有 ModelProposal / Runtime Action Boundary；明确它不是业务 Callable、不扩展 Skill Capability Scope，也不绕过 F02；
- 精确 Artifact identity / load / injection 关系；
- 调用深度 / 次数预算、循环检测、幂等、取消 / 失败传播和权限隔离；
- Routing LLM 的调用条件、输入输出和因果证据；
- 选择失败、过期身份、候选集变化和迟到 / 重复 child result 负例；
- 三种 Intent 家族 / 操作到 Host 状态处理和子 Skill 的路由矩阵；
- 网站传输请求引用的可信来源、接收 / 加速决定的参与者校验、重复 / 冲突与幂等规则；
- 首期 5GC File Transfer Acceleration Network Preparation child Skill 的精确发布身份依赖。

## 9. 实施与留痕门禁

本 SR 只追踪 Next 中央设计。设计 READY 后创建 ca-agent-next 实施 Issue。不得以 ca-agent-demo PoC 或作者报告代替 Next 产品实现与验收证据。

## 修订记录

| 日期 | 版本 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 从 IR-010 / F10 拆出 5GC Intent 路由与精确 Skill 选择 SR | 将 Goal 生成、Skill 路由和领域 Skill 执行拆分为独立责任 | IR-010；SR-034/036；PR #170 |
| 2026-11-30 | 0.2.0 | 将 F10.03 调整为 Host-governed Skill Delegation；Intent Skill 通过 ProducedGoal 请求子 Skill，Host 使用唯一 F02 Resolver 完成选择与加载 | 统一 Skill 抽象并补齐原 F10 设计中禁止 Skill-to-Skill 的错误限制 | Issue #168/#174；SR-034；F01/F02；PR #170 |
| 2026-11-30 | 0.3.0 | 明确 F02 对根 / 子 Skill 均先使用 Event / ProducedGoal 与已发布 Skill Header / Routing Metadata 形成候选；选中后才加载完整 SKILL.md / preload | 对齐分层 Skill 加载约定，并解决 opaque Event 下的根 Skill 选择信息不足问题 | Issue #174；F02；SR-034；F10；PR #170 |
| 2026-11-30 | 0.3.1 | 明确实际 sender SUPI 不属于 ProducedGoal，留在 Host-owned Context，并通过子 Skill allowlisted context 最小授权传递 | 防止敏感身份标识混入业务 Goal、模型输入或父子 Skill 全量上下文 | Issue #174；SR-034；F05；F10；PR #170 |
| 2026-11-30 | 0.3.2 | 明确 Intent Skill 返回 IntentDraft，Host 校验并生成 canonical ProducedGoal 后才发起 Delegation；F02 拒绝未经校验的 Goal | 将 Goal 发布权固定在 Host，防止模型输出直接驱动子 Skill 选择 | Issue #174；SR-034；F02；F10；PR #170 |
| 2026-11-30 | 0.4.0 | 将 F02 路由从单一 file_transfer.prepare 扩展为三种 Intent 家族及其操作；明确 transfer.start 是协同流程启动、逐接收方接受 / 加速决定独立、普通传输不等待加速；Agent 不负责通知和文件数据面 | 对齐首期三段交互及上传 / 接收方交互并行的业务流程 | Issue #174；SR-034/036/037；F10；PR #170 |
| 2026-11-30 | 0.5.0 | 撤回 Agent transfer.start；明确网站计算大小、启动分块上传、上传后弹窗通知、接受后普通分块传输并同步询问加速；仅明确同意加速时委派 SR-036 | 对齐用户澄清的网站工作流和 SR-036 仅负责可选加速网络准备 | Issue #174；F10；SR-034/036/037；PR #170 |
| 2026-11-30 | 0.5.1 | 将子 Skill 身份与交付物明确为可选加速网络资源准备 Skill；只有接收方已接受且明确同意加速才委派 | 对齐 SR-036 收缩后的首期职责 | Issue #174；SR-036；F10；PR #170 |
| 2026-11-30 | 0.5.2 | 将 SR-035 的子 Skill 交付身份统一命名为 File Transfer Acceleration Network Preparation；不再保留普通网络资源准备 Skill 的旧名称 | 对齐 SR-036 当前只负责明确同意后的可选加速网络准备 | Issue #174；SR-036；F10；PR #170 |
