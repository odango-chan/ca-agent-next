# UE 意图交互与处理设计说明书

> 文档类型：业务功能设计说明书  
> 文档版本：0.3.0  
> 状态：DRAFT（IR-010 / F10 五项 SR 已拆分；各 SR 待独立设计评审；目标仓实施未授权、未开始）  
> 功能归属：F10 — UE 意图交互与处理  
> 上游需求：[IR-010](../../IR/IR%20总登记册.md#ir-010)  
> 系统需求：[SR-033](../../SR/SR-033-AMF自定义IntentHandlerIngressPlugin.md)、[SR-034](../../SR/SR-034-UE自然语言意图理解与ProducedGoal契约.md)、[SR-035](../../SR/SR-035-5GCIntent路由与Skill选择.md)、[SR-036](../../SR/SR-036-5GC文件传输网络资源准备Skill.md)、[SR-037](../../SR/SR-037-UE响应语义与Payload契约.md)  
> 设计中心：odango-chan/ca-agent-next  
> 实施目标仓：ca-ngc-plugin、ca-agent-next、ca-skills（按 SR 分别实施）  
> 修订日期：2026-11-30  
> 全局评审范围：继承根目录 Agent.md 的 review_scope。  
> 本文局部非目标：生产级 SBI 网关、通用 UE/NAS 协议栈、实际文件数据传输、生产级 HA/SLA/安全认证。

## 1. 功能目标

支持 UE 将 UTF-8 自然语言意图经修改版 Open5GS AMF 转交给 CA Agent。F02 首先依据规范化 Event metadata 与已发布 Skill Header / Routing Metadata 选择普通、受治理的根 Intent Skill；选中后才加载完整 SKILL.md / preload。该 Skill 使用既有 F04 Model Loop / ModelClient 理解用户意图并返回 IntentDraft；Host 校验后构造规范 ProducedGoal。随后 Host 通过同一个 F02 Resolver 委派并选择已准入的精确子 Skill；首期由 CA-SL 1.6.0 的 5GC File Transfer Network Preparation Skill 确定性地准备大文件传输所需的最小 5GC 网络资源；Host 将业务结果转换为 UE 可理解的响应，并经原请求响应路径返回 AMF 和 UE。

**首期 Agent 侧 E2E 覆盖三种 Intent、逐接收方接收 / 加速决定、基础网络准备和明确同意后的可选加速准备；Agent 的完成点是网络侧结果已准确返回，不是文件已上传、下载或传输完成。** 文件数据面和 Gateway / 文件应用生命周期由外部系统负责。

这是一项 UE-facing Intent E2E，不是 SR-009 OpenAMSM SBI ingress 的扩展，也不是新建通用 Tool / Runtime 平台。

## 2. F10 功能分解与 SR 映射

~~~text
F10 UE 意图交互与处理
├── F10.01 UE 意图接入与原始载荷交接
│   └── SR-033：AMF IntentHandler Ingress Plugin
├── F10.02 Intent Skill 与 ProducedGoal
│   └── SR-034：Intent Understanding Skill / ProducedGoal 契约
├── F10.03 Skill Delegation 与精确 Skill 选择
│   └── SR-035：Host-governed Skill Delegation / F02 精确选择
├── F10.04 5GC 文件传输网络资源准备
│   └── SR-036：CA-SL 1.6.0 File Transfer Network Preparation Skill
└── F10.05 UE 响应语义与交付
    └── SR-037：响应结果、Payload Profile 与 Host Delivery
~~~

SR-033 的目标仓为 ca-ngc-plugin；SR-034 的 Intent Skill 作者源在 ca-skills、Host / ProducedGoal contract 在 ca-agent-next；SR-035 的 Host-governed Delegation / F02 机制在 ca-agent-next；SR-036 的业务 Skill 作者源在 ca-skills；SR-037 在 ca-agent-next。所有设计和 SR 由 Next 统一维护。现有 ca-agent-demo 只作为参考实现和历史验收证据，不自动成为本批目标实现仓。

## 3. 首期端到端交互

1. UE 将自然语言意图直接编码为 UTF-8 字节，通过 UL Cooperation AP Container 携带；首期请求不增加 JSON、Protobuf 或自定义二进制 envelope。
2. 修改版 Open5GS AMF 完成 UL 分片重组，并在约定的 Intent Container 条件满足时调用唯一 IntentHandler。
3. AMF 通过 HTTP/2 cleartext prior-knowledge（h2c）向 POST /intent/supi/{supi} 发送原始 payload bytes；HTTP Content-Type 保持 application/octet-stream。
4. ca-ngc-plugin 只负责 h2c 入口、原始 bytes staging、Event / Artifact 交接和本次响应交付；不解码文本、不调用 LLM、不选择 Skill、不直接调用 NF / OpenAMSM。
5. Host 校验 Event 后，F02 使用当前 Catalog / Resolver、规范化 Event metadata 与已发布 Skill Header / Routing Metadata 选择根 Intent Skill。唯一合格候选直接绑定；多候选按 F02 的受约束 Header-level routing / disambiguation 规则处理。此时不读取原始 Artifact 自然语言；Plugin 不解码 opaque payload，也不提供业务意图 discriminator。
6. 根 Intent Skill 选中后，Host 才加载其完整 `SKILL.md` / preload，并从 Host-owned Artifact 严格 UTF-8 解码文本，交给该 Skill 的标准 F04 Model Loop / 已注入 ModelClient。Intent Skill 的模型先返回未经信任的 IntentDraft；Host 校验原文证据、操作、主体、参数和约束后，才构造规范 ProducedGoal。Intent LLM 是该 Skill 内部使用的模型能力，不是独立于 Skill 的 Host 前置阶段。
7. Host 将校验通过的 ProducedGoal 放入 Host-governed Delegation 请求。承载请求的 Action ModelProposal / Host system Capability envelope 与 ProducedGoal 本身分离；具体载体由 SR-035 冻结（候选为复用现有 Action Boundary 的 Host-owned system Capability，例如 `host.skill.delegate`）。Host 使用同一个 F02 Resolver 根据 canonical Goal 和当前 Catalog 资格选择、加载并精确绑定子 Skill；不得新增第二套 Resolver，也不允许父 Skill 自行加载子 Skill。
8. 首期目标子 Skill 为 CA-SL 1.6.0 5GC File Transfer Network Preparation Skill。该 Skill 在自身业务上下文中使用已准入的只读能力解析 UE 身份及当前网络事实，再通过 CA-SL 1.6.0 Procedure 使用所需的最小 Callable 集合准备网络资源。
9. Skill / Runtime 返回网络资源准备结果。Mutation 的执行结果不能被模型或 Host 凭空推断；状态验证只使用所选 Capability / Owner 已有的权威 Observation / Predicate 契约。
10. F04 Host 按 SR-037 的响应语义生成非空响应 Artifact，并通过既有 F05 response obligation / Delivery 返回本次 Plugin 响应通道。
11. Plugin 将响应 Artifact 的原始字节作为 HTTP 响应返回 AMF；AMF 封装为 DL Cooperation AP Container 返回 UE。

IntentDraft → Host canonical ProducedGoal handoff、子 Skill delegation、父子 Invocation / Run 关联和结果传播由 SR-034 / SR-035 分别冻结；不把父子 Skill 调用伪装成第二个外部 Event，也不创建第二个 response obligation。

### 3.1 用户可读的首期业务实例

首期不是单一 `file_transfer.prepare` 操作，而是三个 Intent 家族：

| Intent 家族 | 用户说法 | 允许的操作 |
|---|---|---|
| 我要传 | “我要把文件发给 UE-B 和 UE-C” | 创建传输请求；发起者之后执行 `transfer.start` 启动协同流程 |
| 我接受 | “我接受这次传输” / “我不接受” | `recipient.accept` / `recipient.decline` |
| 我要加速 | “我要加速” / “我不需要加速” | `recipient.acceleration.accept` / `recipient.acceleration.decline` |

`transfer.start` 是“我要传”家族中的一个操作，不是第四种 Intent。它表示发起者启动本次协同流程，不表示 Agent 开始传输文件字节。

以 UE-A 向 UE-B、UE-C 发送 2GB 文件为例：

1. UE-A 说“我要把这个文件传给 UE-B 和 UE-C”，形成传输请求。
2. UE-A 将文件上传到外部文件传输系统。文件字节始终不经过 Agent。
3. 外部系统一旦能提供可信文件大小，发起者即可执行 `transfer.start`。系统据此计算普通网络和可选加速情况下的预计耗时，并由既有外部机制向 UE-B、UE-C 发出接收邀请及加速询问。**文件上传与接收方交互并行**，不要求上传全部完成后才开始询问。
4. UE-B、UE-C 分别回复“我接受”。两个决定互相独立；一个接收方未回复或拒绝，不自动阻塞另一个接收方。
5. 每个接收方接受后，外部文件传输系统按自身数据可用条件启动该接收方的实际传输。若外部系统支持边上传边读取，可在上传完成前开始；否则等待文件可用。Agent 不启动数据面。
6. 与普通速度传输并行，接收方分别作出加速决定。UE-B 说“我要加速”，SR-036 才为 UE-B 准备可选加速网络资源；资源准备和验证期间，UE-B 的普通传输继续，生效后才可能提速。UE-C 说“不需要加速”，则不为 UE-C 执行加速 Mutation。
7. 如果 UE-B 加速准备失败或状态 UNKNOWN，普通传输仍继续；系统只报告加速未生效 / 未确定，不把普通传输标为失败。

预计耗时使用可信文件大小、权威网络速率 / 状态数据和明确计算假设，记录计算时间；它是估算，不是 SLA 或完成承诺。具体由哪个现有业务组件计算、速率 / 状态数据由哪个 Owner 提供，仍是本轮设计评审项；Intent Skill 不自行编造数值，本批不新增通知系统或文件传输系统。示例中的文件大小和时间仅用于解释，不代表现网测算。

**职责边界：**Agent 不主动向 UE 发送邀请或加速询问；这些通知由用户已确认的其他既有机制负责。Agent 只处理到达的三种 Intent 和可信业务事实。Agent 不上传、下载、转发或存储文件内容，也不负责控制外部文件传输系统的实际数据面。

## 4. 首期请求传输契约

唯一入口：POST /intent/supi/{supi}。

| 项目 | 契约 |
|---|---|
| 外部对端 | 修改版 Open5GS AMF 2.8.0；以 AMF 源码实际行为为准 |
| 传输 | HTTP/2 cleartext prior-knowledge（h2c），不是 HTTP/1.1 Upgrade |
| Content-Type | application/octet-stream |
| 请求体 | UL AP Container entry payload 原始字节，不含 entry header |
| 首期业务载荷 | ue-intent/utf8-natural-language-v1，直接 UTF-8 自然语言文本 |
| SUPI | URL path 参数；保留在 Host 侧，不默认进入 LLM 上下文 |
| UL 分片 | AMF 已完成重组；一个 entry 对应一次 POST |
| 请求关联 | 每个 HTTP/2 stream 独立关联；不把 SUPI 或 stream ID 当跨请求幂等键 |
| 响应 | HTTP 2xx 且 body 非空代表本次协议响应已交付；业务结果由 SR-037 Payload 表达 |

请求文本的严格 UTF-8 解码只发生在 Host / Agent Model Loop 读取 Artifact 后。Plugin、AMF 和 Artifact staging 保持 opaque-byte 传输，不解码、不重编码、不 Base64 化。

## 5. Intent Skill 与 ProducedGoal 边界

- 首期自然语言理解由一个普通、受 F02 管理的 Intent Understanding Skill 承担；不把 Intent LLM 建模为独立 Host 组件、独立前置阶段或第二套 Model Loop。
- Host 从 Artifact 严格解码 UTF-8 后，通过 F02 绑定根 Intent Skill；Intent Skill 使用标准 F04 Model Loop 和部署注入的 ModelClient 理解用户意图。模型 Provider / 模型版本仍由部署配置，不在 Plugin 或 Skill 作者源内创建独立服务。
- Intent Skill 的模型输出是未经信任的 IntentDraft；Host 校验后构造唯一、版本化 ProducedGoal。只有 Host 生成的 ProducedGoal 可以进入 Host-governed Delegation；IntentDraft 不跨越 Host。ProducedGoal 本身不是 Action ModelProposal、Callable invocation、Procedure DAG 或 Runtime outcome。承载委派请求的 Action Proposal / Host system Capability envelope 与 ProducedGoal 分离；具体载体由 SR-035 冻结，候选为 `host.skill.delegate`。
- ProducedGoal 只表达用户业务意图：操作目标、主体引用、用户明确提供的业务参数和语义约束。下游必须复用同一语义对象，不复制出含义不同的 Intent / Goal / Planning DTO。
- Goal 中的 receiver 数量和顺序来自用户意图，必须保留用户原始引用；sender 仅以 `current_requesting_ue` 逻辑引用出现在 ProducedGoal 中。实际 sender SUPI 留在 Host-owned Context，不进入模型输入或 ProducedGoal，只能按最小授权传给业务子 Skill。测试 Scenario 只提供网络世界、Owner 状态和可用 UE，不得替用户指定 receiver 集合。
- 模型不得创造当前 IMSI、SUPI、UE IP、PDU Session、QoS、注册状态、虚拟组状态、Provider Binding 或其他动态网络事实。receiver 的名称 / 别名到当前身份映射由后续业务 Skill 通过已准入 READ 查询，不使用 Scenario roster 或历史 IMSI。
- Intent Skill 不得直接加载、启动或执行目标 Skill。Host 只接受已校验的 ProducedGoal，再使用同一个 F02 Resolver 选择并加载子 Skill；具体委派请求契约由 SR-035 冻结。
- Intent Skill 内部模型调用、F02 多候选 Skill 消歧调用和后续业务 Skill Planning 调用是不同责任与可观测阶段，必须分别计数、分别记录。首期 Intent Skill 的模型理解必需；只有多个合格子 Skill 候选且无法由确定性规则唯一选择时才额外调用 Routing LLM；Planning LLM 不默认调用。
- 无效 UTF-8、空白文本、模型不可用、IntentDraft 无效或 Host 校验失败时，不得静默回退为固定 Goal 或跳过 Intent Skill；除 IntentResult=PRODUCED 外不得触发子 Skill 委派。
- F01 / F04 当前只明确 ModelProposal Action Proposal；IntentDraft 需要一个不触发 Action Boundary 的终结 Skill Result 返回通道。该接口尚待 SR-034 / F01 / F04 设计冻结，不得假定已经存在。
- Intent Skill 和业务 Skill 的 Capability Scope 相互隔离；不得通过 ProducedGoal / delegation handoff 传递 callable 权限、Provider Binding、私有 Context 或任意 Artifact 引用。

## 6. 首期业务范围：5GC 大文件传输网络资源准备

首期只验证为大文件传输准备所需的最小 5GC 网络资源，并将准备结果返回 UE。

### 6.1 纳入范围

- 从 ProducedGoal 保留发送方、用户指定的一个或多个接收方及明确业务约束。
- 在 Skill 内通过已准入的只读身份能力，将用户可见名称 / 别名解析为当前环境的规范身份；使用当前结果及其来源，不复用历史 IMSI 或静态 Scenario roster。
- 基于实际网络状态和目标网络策略，为已接受传输的接收方识别并准备确实必要的最小基础 5GC 网络路径资源。
- 对每个接收方单独处理加速决定；只有明确同意时，才准备可选加速网络资源。
- 普通速度传输不等待加速决定；加速准备期间或失败后，普通传输继续。
- 仅对已证明必要且有正式 Callable / Owner 契约的资源执行准备。
- 通过已有权威 Observation / Predicate 分别验证基础网络和可选加速资源状态。
- 返回每个接收方及整个业务 Goal 的准确状态；不将部分成功伪装为全部成功。

### 6.2 明确排除

- **UE Registration 不属于本 Skill 的可执行前置收敛。** Initial Registration 由 UE 发起。已知 UE 未注册时，该 receiver 是外部前置条件未满足；Skill 不得调用 ue-registration；不得由 urgency 或其他业务约束改变 Registration 触发权。
- **加速不是默认行为。** 首期支持接收方明确同意后的可选网络加速，但不预设一定采用 QoS boost；具体网络动作必须由 SR-036 证明必要性并核对正式 Callable / Owner 契约。未同意、未回复、拒绝或决定过期时不得执行加速 Mutation。
- **文件上传 / 下载 / 字节搬运不属于 Agent 范围。** 文件由外部文件传输系统处理；Agent 不读取文件内容、不启动或控制数据面、不发送接收邀请 / 加速询问、不控制 Gateway 文件应用生命周期。网络资源准备完成不等于文件传输完成。
- 不预先纳入旧 Skill 中的完整 UE 注册、Session/QoS 收敛、Edge Cache、Virtual Group、boost、release 等动作清单；每项候选资源必须重新证明其必要性和 Owner 归属。
- 用户要求多个接收方时，Goal 必须保留完整、有序的接收方集合；每个接收方的接受决定、加速决定、基础网络和加速网络状态分别记录。某个接收方暂不可用、拒绝或未回复，不得静默删减，也不得自动阻塞其他接收方。receiver-scoped 工作与共享资源工作按真实 Owner 前置条件区分。
- 文件上传与接收方交互在业务上允许并行；普通传输与可选加速准备也允许并行。该业务并行要求不等于宣称 CA-SL Runtime 的所有 Procedure Node 均并行调度。
- Scenario 只描述环境与网络状态，不固定业务 receiver 数量、用户意图、transfer identity 或 Skill 选择。

### 6.3 工具与 Owner 边界

刚提供的 Tool 设计仅作为后续能力盘点参考，不构成本 SR 已冻结的 Tool 清单或实施授权。SR-036 先从业务目标和 CA-SL Procedure 推导最小 Capability，再核对现有 Interface Package / Provider / Owner / Observation。

- 复用已有 Tool Interface Package、Provider、Owner 和 Runtime；不新建第二套 Tool Catalog 或 Provider 平台。
- 将候选能力分类为 Provider Callable、Host-owned coordination 或 Observation / Evidence；后两者不得为了“统一 Tool”而伪装成 Callable。
- 如确有缺失的公开 Capability / Callable，先记录具体业务缺口和归属，再单独决定是否新增目标仓 SR；本次不预先创建通用 Tool / SBI / Owner 工程。
- 不新增 Owner Receipt、Commit Proof、Reconcile 子系统；仅沿用已选 Callable / Runtime 当前已有的结果与状态语义。某个现有 Callable 若本身声明了必要的结果处理，则作为其既有契约消费，不在本功能重复设计。
- 不把生产 Generic SBI Binding、真实 NF Multipart 互操作、TLS、OAuth2 或服务发现纳入本 E2E。

## 7. Skill 选择与执行边界

- F02 Skill Catalog / Resolver 是根 Intent Skill 与后续业务 Skill 的唯一选择权威；不新增 Resolver、Registry 或 Event→Skill 业务路由表。
- 首期 AMF Intent Event 使用同一个 eventType，Plugin 保持 payload opaque；根 Intent Skill 由 F02 根据规范化 Event metadata 与已发布 Skill Header / Routing Metadata 选择。唯一候选直接绑定；多个候选由 F02 按受约束的 Header-level routing / disambiguation 规则处理。选中前不加载所有完整 `SKILL.md`，选中后才加载所选 Skill 的完整内容与 preload；不得要求 Plugin 或 F02 在根 Skill 运行前解析原始 Artifact 自然语言，也不新增 Event→Skill 业务路由表。
- Intent Skill 返回 IntentDraft 后，Host 校验并生成 canonical ProducedGoal；只有该 Goal 与父 Invocation 身份均通过校验，Host 才进入 Skill Delegation，并调用同一个 F02 Resolver 根据 Goal 语义、目标 Skill requestSchema / when 和当前 Catalog generation 形成子 Skill 候选。
- 首期子 Skill 为 5GC File Transfer Network Preparation；wifi-file-transfer 不在本批范围。
- 当前 ca-skills 的 `skills/5gc-intent` 只是一份模型可见路由策略参考，其现有 SKILL.md 明确声明它不是 Runtime 执行跳；不得将其现状直接视为符合要求的 Intent Skill。若复用该 Skill ID，必须在 SR-034 / ca-skills 实施中重构为真正可由 F02 绑定和执行的 Intent Skill。
- F02 选择和委派必须使用精确 Skill / Variant / Artifact identity；Host 校验 Catalog generation、准入状态、Schema 与实际加载内容。模型不得创建 Skill、扩大 Capability Scope 或绕过 Catalog、Contract、Runtime Action Boundary。
- 父 Skill 不直接读取或加载子 Skill Package；子 Skill 不继承父 Skill 的 Capability Scope 或私有 Package resources。父子之间仅通过显式 ProducedGoal / allowlisted handoff fields 传递业务数据。
- 父子 Invocation 的关联、调用深度 / 次数预算、循环检测、重复委派幂等、取消 / 失败传播与 response obligation 归属由 SR-035 冻结；不得无限递归、隐式重试或创建重复外部 Run / response obligation。
- Skill 使用 CA-SL 1.6.0；不保留 v1alpha5 兼容、旧格式回退或自动迁移。旧 Skill 仅供业务语义参考，必须重新按 1.6.0 设计。

## 8. UE 响应边界

- 响应覆盖三种 Intent：传输请求 / 协同启动、接收方接受 / 拒绝、接收方加速同意 / 拒绝；并分别表达基础网络准备和可选加速网络状态。
- 多接收方状态逐一表达，不以单一全局状态覆盖各接收方差异。
- 预计耗时必须能追溯到可信文件大小、权威网络事实、计算时间和假设；它不是 SLA。
- UE 收到的是 Agent 已处理的业务决定和网络侧结果，不是文件下载 / 传输结果。实际传输状态只能引用可信外部系统事实；精确 Payload 由 SR-037 冻结。
- HTTP 2xx 只表示本次响应已成功交付，不等于网络资源准备成功；业务结果必须由非空响应 Payload 表达。
- Plugin 只透传响应 Artifact 原始字节，不解析业务响应格式。
- 不默认向 UE 返回 SUPI、IMSI、内部 Callable ID、Provider Binding、Artifact 引用或其他内部身份信息。

## 9. 组件职责

| 组件 | 负责 | 不负责 |
|---|---|---|
| Open5GS AMF | UL 重组、SUPI path、h2c 请求、DL 容器封装 | 意图理解、Skill 选择、业务决策 |
| ca-ngc-plugin | 唯一 HTTP/2 入口、原始 bytes staging、Event / Artifact 交接、原始响应返回 | UTF-8 解码、LLM、Resolver、Procedure、NF 直接调用 |
| Agent Next F04 Host / Agent Core | 严格解码、可信 sender identity Context 管理、IntentDraft 校验与 canonical ProducedGoal 构造、根 / 子 Skill Invocation 协调、Host-governed Delegation、Run / Delivery 协调 | 将 sender SUPI 暴露给模型、写入 ProducedGoal、创造网络事实、生成未授权 Callable |
| Agent Next F02 Resolver / Catalog | 根 Intent Skill 与子业务 Skill 的候选资格、精确身份选择和 Artifact 加载 | 领域业务 Procedure 执行 |
| Intent Skill（ca-skills） | 理解“我要传 / 我接受 / 我要加速”三种 Intent，返回未经信任的 IntentDraft | 直接发布 ProducedGoal、指定子 Skill、发起未受 Host 管理的委派、自行加载 / 执行子 Skill、创造网络事实、直接调用 Provider |
| CA-SL 1.6.0 业务 Skill | 领域约束、必要的只读事实查询、最小基础网络准备、接收方明确同意后的可选加速准备、结果验证 | 文件字节上传 / 下载、通知发送、UE Registration 触发、越权 Tool 调用 |
| Tool Provider / Owner | 既有公开 Callable、网络资源和权威 Observation | 接收 UE Intent ingress 或替代 Host |
| 外部文件传输系统 / 既有通知机制 | 文件上传与实际数据传输；向 UE 发送接收邀请 / 加速询问；提供可信文件元数据和必要业务事实 | 将文件字节交给 Agent；让 Agent 接管文件生命周期 |

## 10. 依赖与阶段门禁

### 设计依赖

- F03 / SR-033：Plugin IPC、Event、Artifact staging 和 Delivery 现有契约。
- F01 / F04：Host / Agent Core Skill Invocation 协调、被选 Skill 内的 Model Loop / ModelClient 注入与 Run 生命周期。
- F02：Catalog、Resolver、Header / Routing Metadata 候选选择、根 Intent Skill binding、ProducedGoal 驱动的子 Skill Delegation 与精确 Artifact 选择；选中后加载完整 `SKILL.md` / preload；`when` 仅位于 `assurance/contract.yaml`。
- F05：Host-owned ArtifactStore、response obligation 和 Delivery。
- CA-SL 1.6.0 / SR-029 / SR-032：Capability-first、Node、Procedure、Predicate 和公开 Callable 绑定规则。
- F03.05 / SR-015：现有 Tool Interface / Provider 边界。
- 目标 5GC Environment 的 Policy、Owner Observation 和资源状态定义。

### 参考资料（非本批目标实现或 READY 证据）

- ca-agent-demo#38：UE-initiated Registration 外部前置条件参考。
- ca-agent-demo#39：多接收方渐进准备、完整 Goal 保留和共享资源屏障参考。
- ca-agent-demo#118：Skill 精确选择与受治理执行 PoC 参考。
- 这些 Demo Issue / 旧 Skill / Tool 设计不自动成为 Next 的权威契约，也不证明 CA-SL 1.6.0 产品验收通过。

### 系统集成依赖

- 修改版 Open5GS AMF 能真实调用 IntentHandler。
- 至少一个 CA-SL 1.6.0 File Transfer Network Preparation Skill 能在受控 5GC 环境中执行最小网络资源准备。
- 已选 Callable 对应的 Provider / Owner / Observation 可用。
- 模块 AC、Intent Skill Model PASS、Skill Delegation PASS、业务 Skill AC 与真实 UE/AMF 系统 E2E 分开报告；缺少真实 AMF 不阻塞无关模块 AC，但不能宣称 UE-to-Agent E2E 完成。

## 11. 系统级验收场景

| EX | 场景 | 关键断言 |
|---|---|---|
| EX-F10-01 | 三种 Intent 完整交互 | 同一根 Intent Skill 理解“我要传 / 我接受 / 我要加速”；Host 校验并发布 Goal；操作按请求与接收方身份关联；Agent 不负责通知或文件数据面 |
| EX-F10-02 | 无效 UTF-8 / 空白意图 | 在调用 Intent Skill 的 Model Loop 前拒绝；不触发子 Skill 或网络 Mutation |
| EX-F10-03 | 已知但未注册的 UE | 不触发 UE Registration；按外部前置条件等待，未授权 Mutation 为 0 |
| EX-F10-04 | 多接收方独立决定 | UE-B 接受、UE-C 拒绝或未回复时，逐接收方记录；一个接收方的状态不覆盖其他接收方 |
| EX-F10-05 | 上传与接收方交互并行 | 文件大小一旦可信可用，即可计算预计耗时并启动外部邀请流程；文件上传可继续进行，不要求先上传完成 |
| EX-F10-06 | 普通传输与加速并行 | 接收方接受后普通传输不等待加速决定；同意后可选加速资源异步准备；准备失败不影响普通传输 |

## 12. 设计与实施状态

本轮只建立 IR-010 的 SR 拆分和范围边界。SR-033～SR-037 全部为 DRAFT，等待分别开展设计和独立评审。尚未创建任何目标仓实施 Issue，未授权产品代码实施。

SR-036 的具体最小 Capability / Callable 闭包、transfer identity 来源、共享资源必要性和最终 Procedure 仍需在该 SR 的后续设计中逐项冻结；本说明书不把旧 Skill 或 Tool 参考表直接升级为新契约。

## 修订记录

| 日期 | 版本 | 修订内容 | 原因 | 影响 SR |
|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 建立 F10 UE 意图交互与处理设计，定义 AMF ingress、Host/LLM、Skill 和响应交付的初始链路 | 新增 UE-facing 意图业务能力 | SR-033 |
| 2026-11-30 | 0.1.1 | 冻结首期 UTF-8 自然语言请求载荷，明确 AMF / Plugin opaque-byte 透传、F04 LLM 意图理解和 F02 Resolver 选择边界 | 区分传输编码与业务语义 | SR-033 |
| 2026-11-30 | 0.2.0 | 将 F10 拆分为五个独立 SR；冻结首期只做 5GC 大文件传输的最小网络资源准备，不包含 UE Registration、QoS 加速和文件下载；明确 Tool 设计仅为参考，并排除生产 Generic SBI / Multipart / 新 Owner Receipt 子系统 | 用户确认先拆分方案、逐项设计；避免把早期 Tool 参考或旧 Skill 流程误作实施范围 | SR-033～SR-037 |
| 2026-11-30 | 0.2.1 | 将 Intent LLM 统一为普通 Intent Skill，并将子 Skill 委派统一交由 Host / F02 Resolver 管理；当时先将 ProducedGoal 作为 Skill 结构化结果，后续由 0.2.6～0.2.8 明确为模型返回 IntentDraft、Host 校验并发布 canonical ProducedGoal | 用户明确 Intent LLM 本身是 Skill，Skill 可以引入另一个 Skill；后续进一步分清模型草稿与 Host 可信 Goal | Issue #168/#174；SR-034/035；F01/F02；PR #170 |
| 2026-11-30 | 0.2.2 | 明确 ProducedGoal 是独立业务目标对象，Delegation action / system capability 仅作为其承载请求；SR-035 评估 `host.skill.delegate` 候选 | 对齐 F01 Model Loop 的 ModelProposal 输出与 Skill-to-Skill Host-governed Delegation，避免把 Goal 直接等同 Action Proposal | Issue #174；SR-034/035；F01/F04；PR #170 |
| 2026-11-30 | 0.2.3 | 同步 ProducedGoal 的四组字段和身份来源：sender 仅为 Host 注入的 `current_requesting_ue` 逻辑引用，实际 SUPI 留在 Host-owned Context；receiver 保留用户有序引用并由业务 Skill 后续解析 | 分离业务 Goal 与可信身份上下文，避免模型生成或场景固定身份 | Issue #174；SR-034；ca-skills 5gc-intent schemas；PR #170 |
| 2026-11-30 | 0.2.4 | 明确 F02 先按 Event metadata 与 Skill Header / Routing Metadata 选择 Intent Skill，选中后再加载完整 SKILL.md / preload 并进行 Skill-qualified Intent 理解 | 恢复分层 Skill 加载规则，避免在路由前加载所有 Skill 内容或要求 Plugin 解析 opaque payload | Issue #174；SR-034/035；F02；PR #170 |
| 2026-11-30 | 0.2.5 | 明确 sender 逻辑引用留在 ProducedGoal，实际 SUPI 留在 Host-owned Context 并按最小授权传给业务子 Skill | 将业务目标与可信身份上下文分离，避免敏感身份标识进入模型输入或 Goal | Issue #174；SR-034/035；F05；PR #170 |
| 2026-11-30 | 0.2.6 | 将 IntentDraft 定义为模型未信任输出，由 Host 校验证据并构造唯一 ProducedGoal；补充 F01/F04 终结 Skill Result 返回通道的待冻结依赖 | 防止模型输出直接成为业务 Goal，明确 Goal 发布权归 Host | Issue #174；SR-034；F01/F04；SR-035；PR #170 |
| 2026-11-30 | 0.2.7 | 明确 Intent Skill 只返回 IntentDraft，ProducedGoal 由 Host 校验后生成，Delegation 请求由 Host 基于 canonical Goal 发起 | 保证模型不能直接发布业务 Goal 或指定子 Skill | Issue #174；SR-034/035；F01/F04；PR #170 |
| 2026-11-30 | 0.2.8 | 将 Host 设为唯一 ProducedGoal 发布者：Intent Skill 只返回 IntentDraft；Host 校验后构造 Goal 并发起 F02 Delegation；更新组件职责表 | 清除旧摘要中“Intent Skill 生成 Goal / 提交委派”的歧义，保持与 SR-034 / SR-035 一致 | Issue #174；SR-034/035；F01/F04；PR #170 |
| 2026-11-30 | 0.2.9 | 修正 F10 责任表和 Delegation 摘要：Intent Skill 只返回 IntentDraft；Host 独占 canonical ProducedGoal 构造与 F02 委派发起 | 避免把 Goal 发布或委派职责错误归给 Intent Skill | Issue #174；SR-034/035；F01/F04；PR #170 |
| 2026-11-30 | 0.3.0 | 将首期业务修订为三种 Intent 家族；明确 transfer.start 是协同流程启动，上传与接收方交互并行，接受后普通传输不等待可选加速；加速按接收方明确同意执行；Agent 不发送通知、不处理文件字节 | 用户确认首期三种交互和并行流程，澄清 Agent 仅负责网络侧协同 | Issue #174；SR-034/035/036/037；PR #170 |
