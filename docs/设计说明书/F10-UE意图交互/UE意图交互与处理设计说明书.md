# UE 意图交互与处理设计说明书

> 文档类型：业务功能设计说明书  
> 文档版本：0.4.10  
> 状态：DRAFT（IR-010 / F10 五项 SR 已拆分；各 SR 待独立设计评审；目标仓实施未授权、未开始）  
> 功能归属：F10 — UE 意图交互与处理  
> 上游需求：[IR-010](../../IR/IR%20总登记册.md#ir-010)  
> 系统需求：[SR-033](../../SR/SR-033-AMF自定义IntentHandlerIngressPlugin.md)、[SR-034](../../SR/SR-034-UE自然语言意图理解与ProducedGoal契约.md)、[SR-035](../../SR/SR-035-5GCIntent路由与Skill选择.md)、[SR-036](../../SR/SR-036-5GC文件传输网络资源准备Skill.md)、[SR-037](../../SR/SR-037-UE响应语义与Payload契约.md)  
> 设计中心：odango-chan/ca-agent-next  
> 实施目标仓：ca-ngc-plugin、ca-agent-next、ca-skills（按 SR 分别实施）  
> 修订日期：2026-12-01  
> 全局评审范围：继承根目录 Agent.md 的 review_scope。  
> 本文局部非目标：生产级 SBI 网关、通用 UE/NAS 协议栈、实际文件数据传输、生产级 HA/SLA/安全认证。

## 1. 功能目标

支持 UE 将 UTF-8 自然语言意图经修改版 Open5GS AMF 转交给 CA Agent。F02 依据 SR-033 的可信 Event type，通过普通 Skill 的 assurance/contract.yaml when 确定性选择根 Intent Understanding Skill；此时 intent 尚不存在，不得使用 input.intent。Intent Skill 使用既有 F04 Model Loop / ModelClient 理解用户意图并返回 IntentDraft；只有模型识别出唯一 file_transfer Intent 和明确 Operation，Host 完成结构、原文证据与 actor 来源校验后才构造 ProducedGoal。随后同一个 F02 Resolver 根据 ProducedGoal 的 intent + operation 选择 File Transfer Business Skill；该 Skill 通过 Procedure 调用已准入 READ Tool 解析“小王”等外部实体并查询网站传输状态。只有接收方已接受且明确同意加速、并由 Skill 通过权威 Tool 验证后，才委派 SR-036 准备最小 5GC 加速网络资源；Host 不查询业务实体或网站状态。Host 将业务结果转换为 UE 可理解的响应，并经原请求响应路径返回 AMF 和 UE。

**首期 Agent 侧 E2E 只有一个 file_transfer Intent，使用五种 Operation 区分发送、接受、拒绝、加速同意和加速拒绝；只有接收方已接受传输并明确同意加速时，才执行可选 5GC 加速网络资源准备。** 网站负责文件大小 / 预计耗时计算、上传、弹窗通知、普通分块传输和加速询问；Agent 不准备普通传输的基础网络，不处理文件字节或网站生命周期。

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
├── F10.04 5GC 文件传输可选加速网络资源准备
│   └── SR-036：CA-SL 1.6.0 File Transfer Acceleration Network Preparation Skill
└── F10.05 UE 响应语义与交付
    └── SR-037：响应结果、Payload Profile 与 Host Delivery
~~~

SR-033 的目标仓为 ca-ngc-plugin；SR-034 的 Intent Skill 作者源在 ca-skills、Host / ProducedGoal contract 在 ca-agent-next；SR-035 的 Host-governed Delegation / F02 机制在 ca-agent-next；SR-036 的业务 Skill 作者源在 ca-skills；SR-037 在 ca-agent-next。所有设计和 SR 由 Next 统一维护。现有 ca-agent-demo 只作为参考实现和历史验收证据，不自动成为本批目标实现仓。

## 3. 首期端到端交互

1. UE 将自然语言意图直接编码为 UTF-8 字节，通过 UL Cooperation AP Container 携带；首期请求不增加 JSON、Protobuf 或自定义二进制 envelope。
2. 修改版 Open5GS AMF 完成 UL 分片重组，并在约定的 Intent Container 条件满足时调用唯一 IntentHandler。
3. AMF 通过 HTTP/2 cleartext prior-knowledge（h2c）向 POST /intent/supi/{supi} 发送原始 payload bytes；HTTP Content-Type 保持 application/octet-stream。
4. ca-ngc-plugin 只负责 h2c 入口、原始 bytes staging、Event / Artifact 交接和本次响应交付；不解码文本、不调用 LLM、不选择 Skill、不直接调用 NF / OpenAMSM。
5. Host 校验 Event 的可信来源和结构后，F02 使用唯一 Resolver 依据 SR-033 固定的可信 Event type，通过根 Intent Skill 的 when 确定性选择：event.type == amf.intent-handler.request。此时不读取原始 Artifact 自然语言，不读取 input.intent，也不调用 Routing LLM；Plugin 不解码 opaque payload，也不提供业务意图 discriminator。
6. 根 Intent Skill 选中后，Host 才加载其完整 SKILL.md，并从 Host-owned Artifact 严格 UTF-8 解码文本，交给该 Skill 的标准 F04 Model Loop / 已注入 ModelClient。Intent Skill 的模型返回未经信任的 IntentDraft；只有模型理解出 file_transfer 和一个明确 operation，Host 才校验 Schema、原文 byte-span 证据、actor 来源和字段边界并构造 canonical ProducedGoal。Host 不查询用户目录、传输请求、接收方关系或网站状态。Intent LLM 是该 Skill 内部的模型能力，不是独立于 Skill 的 Host 前置阶段。
7. Host 将校验通过的 ProducedGoal 作为 typed internal selection input 交给同一个 F02 Resolver。Resolver 使用业务 Skill 的 when（例如 input.intent == file_transfer）确定性选择 File Transfer Business Skill；该选择不要求 entities 中的 mention 已解析。File Transfer Business Skill 通过 Procedure 显式调用已准入 READ Tool 解析“小王”等实体 mention、查询网站传输请求、当前 actor 的参与者关系和接受状态；Tool 结果只进入 Skill 执行上下文，不回写不可变 ProducedGoal。子 Skill 委派使用 SR-035 冻结的普通 Host Child Skill Request → Result；不是 ModelProposal Action，也不创建第二条返回通道。
8. 只有 File Transfer Business Skill 通过权威 READ Tool 确认当前 actor 是目标接收方、传输已接受、请求仍有效且 operation=accelerate_accept，并**正常完成业务 Request 将带 Runtime 来源的业务 Result 返回 Host** 后，Host 才使用同一个 F02 Resolver 顺序发起新的 SR-036 Skill Request。SR-036 在执行 Mutation 前仍须验证自身所需的权威前置条件；它只为加速目标准备最小额外网络资源，不准备网站普通传输所用的基础网络。
9. SR-036 / Runtime 返回加速网络资源准备结果。Mutation 的执行结果不能被模型或 Host 凭空推断；加速状态只使用所选 Capability / Owner 已有的权威 Observation / Predicate 契约验证。普通分块传输由网站继续管理，不等待加速准备。
10. F04 Host 按 SR-037 的响应语义生成非空响应 Artifact，并通过既有 F05 response obligation / Delivery 返回本次 Plugin 响应通道。
11. Plugin 将响应 Artifact 的原始字节作为 HTTP 响应返回 AMF；AMF 封装为 DL Cooperation AP Container 返回 UE。

IntentDraft → Host canonical ProducedGoal handoff、子 Skill delegation、父子 Invocation / Run 关联和结果传播由 SR-034 / SR-035 分别冻结；不把父子 Skill 调用伪装成第二个外部 Event，也不创建第二个 response obligation。

### 3.1 唯一 Intent 与五种 Operation

首期只有一个 intent=file_transfer，通过 operation 区分五种用户交互：

| operation | 用户表达 | 处理职责 |
|---|---|---|
| start | 我要给小王传一个文件 | File Transfer Business Skill 使用 READ Tool 解析“小王”对应的真实用户；不启动网站上传 |
| accept | 我接受这次文件传输 | 业务 Skill 查询待处理请求；网站负责接受状态和普通分块传输 |
| reject | 我拒绝这次文件传输 | 业务 Skill 查询目标请求；网站负责拒绝状态和网站流程 |
| accelerate_accept | 我同意加速这次文件传输 | 业务 Skill 查询当前 actor、请求和已接受状态；通过后才委派 SR-036 |
| accelerate_reject | 我拒绝加速这次文件传输 | 不触发 SR-036；网站普通分块传输继续 |

LLM 未理解时不注入业务 intent，不生成 ProducedGoal，也不启动第二阶段 F02 选择。start 的收件人名称是未解析 mention；Host 不查询用户目录，业务 Skill 通过 READ Tool 解析。接受 / 拒绝和加速授权涉及的请求关联、参与者关系及业务状态同样由业务 Skill 通过权威 Tool 查询，Host 不猜测。

当前 SR-033 只定义 AMF 自然语言 ingress。网站按钮事件若未来需要直接送入 Agent，必须先有明确、可信的结构化 Event ingress 契约；本轮不假设网站已有直连 Host API，也不新增第二套 Router。任何可信结构化输入都必须最终规范化为相同的 file_transfer + operation ProducedGoal 语义。

#### 首期业务时序图

~~~mermaid
sequenceDiagram
    autonumber
    participant A as 发起者 UE-A
    participant W as 文件传输网站
    participant B as 接收者 UE-B
    participant C as 接收者 UE-C
    participant H as CA Agent Host
    participant R as F02 Resolver
    participant I as Intent Understanding Skill
    participant F as File Transfer Business Skill
    participant T as 已准入 READ Tool
    participant S as SR-036 加速 Skill
    participant N as 5GC 网络资源 Owner

    A->>W: 登录网站，选择文件并指定接收者
    W->>W: 计算文件大小 / 网站侧预计耗时
    A->>W: 点击上传
    W->>W: 启动分块上传

    Note over W,B: 上传启动后，网站直接向登录的接收者弹窗通知
    W-->>B: 文件接收邀请弹窗
    W-->>C: 文件接收邀请弹窗

    par 接收者分别决定
        B->>W: 接受 / 拒绝
        W->>W: 记录网站侧决定
    and
        C->>W: 接受 / 拒绝
        W->>W: 记录网站侧决定
    end

    par 普通分块传输
        W->>B: 发送当前已上传可用的数据块（普通网络）
        W->>C: 发送当前已上传可用的数据块（普通网络）
    and 加速意愿询问
        W-->>B: 是否需要加速？
        W-->>C: 是否需要加速？
    end

    B->>H: 我同意加速（AMF Intent ingress）
    H->>R: amf.intent-handler.request
    R->>R: when(event.type == amf.intent-handler.request)
    R->>I: 绑定根 Intent Understanding Skill
    I->>I: F04 Model Loop 理解 file_transfer / accelerate_accept
    I-->>H: 返回未经信任的 IntentDraft
    H->>H: 校验 Schema / 原文证据 / actor 来源；不查网站业务状态
    H->>R: 发布 canonical ProducedGoal
    R->>F: when(input.intent == file_transfer)
    F->>T: 查询目标传输请求、当前 actor 和已接受状态
    T-->>F: 返回权威业务状态
    F-->>H: 完成本次业务 Skill Request，返回带权威 READ 来源的业务 Result
    alt operation=accelerate_accept 且业务资格证据有效
        H->>H: 认证业务 Result / 前驱 Invocation / 允许的后继候选
        H->>R: 按同一 root Run 请求后继 SR-036
        R->>S: 在精确后继候选范围求值 when
        S->>T: 查询 SR-036 Procedure 必需的当前 READ 状态
        T-->>S: 返回权威状态
        S->>N: 执行必要的加速资源准备
        N-->>S: 返回资源状态
        S->>N: 读取权威 Observation 验证生效
        N-->>S: 加速资源已生效
        S-->>H: 结束独立 SR-036 Request，Result 返回 Host
        H-->>B: 经原请求唯一响应路径返回加速网络结果
    else 请求 / actor / 接受状态不明确、过期或未满足
        H-->>B: 返回澄清 / 拒绝；SR-036 Request 和网络 Mutation 均为 0
    end

    Note over W,N: 加速准备期间，网站普通分块传输持续进行
    Note over W,B: 只影响资源生效后的后续数据块，不回滚已传输数据块
    C-->>W: 不需要加速
    Note over W,C: UE-C 继续普通网络传输，不触发 SR-036
~~~

#### 时序说明

1. **选择文件与计算大小：**UE-A 登录网站，选择文件并指定 UE-B、UE-C。网站在上传开始前计算文件大小，并按网站自己的基础速率规则计算预计耗时。Agent 不接收这些计算结果，也不重复计算。
2. **启动上传后再通知：**UE-A 点击网站上传后，网站开始分块上传；上传启动后，网站向同样登录网站的接收者直接弹窗。该先后顺序由网站保证，不由 Agent 负责。
3. **接受后实时普通传输：**每个接收者独立接受 / 拒绝。接受后，网站即可发送当前已经上传可用的数据块；不必等待整个文件上传完成。上传与接收者接收按数据块实时并行。
4. **普通传输期间同时询问加速：**网站在普通速度传输继续进行的同时，询问接收者是否加速。接受文件不等于同意加速。
5. **明确同意后准备加速：**接收者选择“我要加速”后，Intent Skill 理解为 accelerate_accept；Host 只校验 IntentDraft 的结构、证据和 actor 来源。File Transfer Business Skill 再通过权威 READ Tool 核验当前请求、参与者关系和已接受状态，只有业务 Skill 正常结束并向 Host 返回已核验的业务 Result 后，Host 才通过同一 F02 Resolver 选择后继 SR-036。
6. **加速生效作用于后续数据块：**SR-036 只准备加速所需的最小额外 5GC 网络资源，并通过权威 Observation 验证生效。网站在收到加速生效结果后，让后续数据块使用加速后的网络条件；已传输的数据块不回滚。资源准备期间普通传输不中断。
7. **不加速或加速失败：**接收者拒绝 / 未回复时不执行加速 Mutation。加速准备失败 / UNKNOWN 不影响网站普通分块传输。

**责任边界：**网站负责文件大小 / 预计耗时、文件上传、分块传输、上传启动后的弹窗通知、接受 / 拒绝和加速询问。Agent 不发通知、不上传 / 下载 / 转发文件字节、不启动普通传输、不计算耗时。Agent 只处理实际送达的 Intent / 可信业务事实，并在接收方明确同意加速后准备网络资源。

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
- Intent Skill 的模型输出是未经信任的 IntentDraft；只有模型理解出 file_transfer 和一个明确 Operation，Host 校验后才构造唯一、版本化 ProducedGoal。模型未理解时不注入业务 Intent，不产生 Goal，也不启动第二阶段 F02 选择。只有 Host 生成的 ProducedGoal 可以进入 Host-governed Delegation；IntentDraft 不跨越 Host。ProducedGoal 本身不是 Action ModelProposal、Callable invocation、Procedure DAG 或 Runtime outcome。后续业务 Skill / 子 Skill 的调用由 Host 使用普通内部 Child Skill Request，经同一个 F02 Resolver 选择，Result 返回发起它的 Request；SR-035 明确不引入 `host.skill.delegate` system Capability 或额外 Action Proposal 包装。
- ProducedGoal 只表达用户业务意图：操作目标、主体引用、用户明确提供的业务参数和语义约束。下游必须复用同一语义对象，不复制出含义不同的 Intent / Goal / Planning DTO。
- ProducedGoal 中的 actor 仅以 current_requesting_ue 逻辑引用表示；实际 sender SUPI 留在 Host-owned Context，不进入模型输入或 ProducedGoal。用户说出的收件人名称 / 别名作为 UNRESOLVED entity mention 保留；File Transfer Business Skill 通过 READ Tool 解析，不由 Host 查询。测试 Scenario 不得替用户指定实体集合。
- 模型不得创造当前 IMSI、SUPI、UE IP、PDU Session、QoS、注册状态、虚拟组状态、Provider Binding 或其他动态网络事实。收件人名称 / 别名、当前参与者关系、传输是否已接受等外部业务事实由业务 Skill 通过已准入 READ Tool 查询，不使用 Scenario roster 或历史 IMSI。
- Intent Skill 不得直接加载、启动或执行目标 Skill。Host 只接受已校验的 ProducedGoal，再使用同一个 F02 Resolver 选择并加载子 Skill；具体委派请求契约由 SR-035 冻结。
- Intent Skill 内部模型调用、F02 when 确定性选择和后续业务 Skill Planning 调用是不同责任与可观测阶段，必须分别计数、分别记录。首期 Intent Skill 的模型理解必需；IR-010 根 Skill 与 ProducedGoal 后的业务 Skill 均由 when 确定性选择，不为 Intent 路由调用 Routing LLM；Planning LLM 不默认调用。普通 Skill Result 只是调用完成数据，不作为 Action 计数；Skill 内真实 Tool / Capability Action 仍由 F04 管控。
- 无效 UTF-8、空白文本、模型不可用、IntentDraft 无效或 Host 校验失败时，不得静默回退为固定 Goal 或跳过 Intent Skill；未产生 canonical ProducedGoal 时不得触发第二阶段 F02 业务 Skill 选择。
- 根 Intent Skill 的结构化 Result（IntentDraft）直接返回给发起该 Skill Invocation Request 的 Host；Host 从原 Request 返回路径读取并校验 IntentDraft，再生成 ProducedGoal。业务 Skill、SR-036 也把 Result 返回实际调用方（Host / 父 Skill）；最外层 UE Request 仍由 Host 经 SR-037 / F05 组装一次响应，不把内部 IntentDraft 直接返回 UE。无需新增独立 Skill Result 通道。SR-002 初始 ModelProposal-only API 不等于完整 Invocation 返回路径已实现；实际 Request/Result 适配仍需实施验收。
- Intent Skill 和业务 Skill 的 Capability Scope 相互隔离；不得通过 ProducedGoal / delegation handoff 传递 callable 权限、Provider Binding、私有 Context 或任意 Artifact 引用。

### 5.1 Skill Result 与外部响应的关系

首期每个 Skill Request 都由 Host 发起，Skill Result 通过该 Request 直接返回 Host：根 Intent Skill 返回 IntentDraft、业务 Skill 返回已查询 READ 事实的业务结果、SR-036（条件满足时）返回独立后继 Result。业务 Skill 结束后 Host 才决定是否启动 SR-036，**不保留活跃父 Skill 等待/恢复**。根 Host 最终通过 SR-037 / F05 满足原 AMF/UE Request 的唯一 response obligation。普通 Result 不代表网络 Mutation COMMITTED，也不能把内部草稿序列化为 UE 响应。

## 6. 首期业务范围：接收方同意后的可选 5GC 加速网络资源准备

首期只准备接收方明确同意加速后所需的最小额外 5GC 网络资源，并验证资源确已生效。普通速度传输使用网站现有基础网络，不属于 SR-036。

### 6.1 纳入范围

- 从 Host 校验后的 ProducedGoal 取得 intent=file_transfer、operation=accelerate_accept、actor_ref 和原文同意证据；ProducedGoal 不预置接收方身份、网站传输请求状态或已接受状态。
- 通过本 Skill 的已准入权威 READ Tool 查询网站传输请求、当前 actor 的参与者关系、请求有效性和已接受状态；只有 Tool 结果确认当前 actor 是目标接收方且传输已接受时，才评估是否需要额外网络资源。
- 通过已准入的只读身份 / 网络状态能力，取得实现该加速目标所必需的当前事实；使用当前结果及其来源，不复用历史 IMSI 或静态 Scenario roster。
- 基于实际网络状态和正式加速策略，识别并准备实现加速所必需的最小额外 5GC 网络资源。
- 对每个接收方分别授权和执行；接收方拒绝、未回复、决定过期或身份 / 请求关联不确定时，不执行加速 Mutation。
- 通过已有权威 Observation / Predicate 验证加速资源确已生效；Mutation 返回成功不等于加速已生效。
- 加速准备期间或失败后，网站普通分块传输继续；资源生效后，网站可让后续数据块使用加速后的网络条件。
- 返回当前接收方的准确加速准备结果，不将部分成功伪装为全部成功。

### 6.2 明确排除

- **普通网络和普通传输不属于 SR-036。** 不为普通传输创建或修改基础 PDU Session、基础 QoS 或用户面路径；普通分块传输由网站现有能力负责。
- **UE Registration 主动收敛不属于本 Skill。** Initial Registration 由 UE 发起；不得调用 ue-registration。只有被选加速 Callable 的正式契约明确要求时，才可读取必要的 Registration 状态作为外部前置条件。
- **未经明确同意不得加速。** 接收方尚未接受、拒绝加速、未回复、决定过期或参与者身份 / 请求关联无法验证时，不执行加速 Mutation；具体网络机制必须由正式 Callable / Owner 契约证明，不预设一定使用 QoS boost。
- **网站文件流程不属于 Agent。** 不计算文件大小或预计耗时，不读取文件内容，不上传 / 下载 / 转发文件字节，不启动普通传输，不发送接收邀请或加速询问，不控制网站 / Gateway 文件生命周期。
- 不预先纳入旧 Skill 中的完整 UE 注册、普通 Session / QoS 收敛、Edge Cache、Virtual Group、boost、release 等动作清单；每项候选资源必须重新证明它是实现已同意加速所必需，并核对真实 Owner。
- 一次 SR-036 执行只处理一个接收方；其他接收方的接受 / 拒绝 / 加速决定不改变当前执行授权。
- Scenario 只描述网络世界、Owner 状态和可用 UE，不固定业务 receiver、用户意图、transfer identity 或 Skill 选择。

### 6.3 工具与 Owner 边界

刚提供的 Tool 设计仅作为后续能力盘点参考，不构成本 SR 已冻结的 Tool 清单或实施授权。SR-036 先从业务目标和 CA-SL Procedure 推导最小 Capability，再核对现有 Interface Package / Provider / Owner / Observation。

- 复用已有 Tool Interface Package、Provider、Owner 和 Runtime；不新建第二套 Tool Catalog 或 Provider 平台。
- 将候选能力分类为 Provider Callable、Host-owned coordination 或 Observation / Evidence；后两者不得为了“统一 Tool”而伪装成 Callable。
- 如确有缺失的公开 Capability / Callable，先记录具体业务缺口和归属，再单独决定是否新增目标仓 SR；本次不预先创建通用 Tool / SBI / Owner 工程。
- 不新增 Owner Receipt、Commit Proof、Reconcile 子系统；仅沿用已选 Callable / Runtime 当前已有的结果与状态语义。某个现有 Callable 若本身声明了必要的结果处理，则作为其既有契约消费，不在本功能重复设计。
- 不把生产 Generic SBI Binding、真实 NF Multipart 互操作、TLS、OAuth2 或服务发现纳入本 E2E。

### 6.4 CA-SL 1.6.0 兼容的顺序 Skill 编排

```text
外部 AMF/UE Request → Host（唯一 root Run / response obligation）
  F02 → Intent Understanding Skill Request
  IntentDraft Result → Host
  Host 校验 → ProducedGoal
  F02 → File Transfer Business Skill Request
  Business Skill 的 CA-SL 1.6.0 Procedure → 已准入 READ Tool
  Business Result（权威网站/目录查询来源）→ Host；业务 Skill 已终结
  if accelerate_accept + 资格已被权威 READ 确认:
    Host → F02 → SR-036 后继 Skill Request
    SR-036 的独立 CA-SL Procedure → READ/MUTATION/Observation
    SR-036 Result → Host（不返回或恢复已结束的业务 Skill）
  Host → SR-037 / F05 → 外部 Request 一次最终响应
```

CA-SL 1.6.0 §6 不允许嵌套 Procedure Call、`operation.skill` 或作者级 wait/await/return；不把后继调用伪装为 `host.skill.delegate` system Action。Host 只做 Result Schema / Runtime 来源 / Scope 的验证与顺序控制，不从网站或用户目录直接读取业务事实。

**未解决的正式接口依赖（P1）：**当前 CA-SL 无可自由返回业务 JSON 的作者 `return` 节点，需明确已验证 Procedure 输出如何投影为正常 Skill Result；同时 CA-SL `when.input` 当前定义为规范化 Event payload，须明确 Host 内部 ProducedGoal typed input 的 Publisher/Compiler/Runtime 兼容性。两项未核实前不宣称 E2E Ready。



### 6.5 Goal、选择投影与执行 Context 三个数据边界

- **Host canonical ProducedGoal**：使用 SR-034 的 Host JSON Schema Draft 2020-12，保留完整用户提及、可信 actor、来源与约束，创建后不变；该 JSON Schema 不能原样作为 CA-SL 本地 G.4 requestSchema（`$defs` / `oneOf` / `pattern` 不受支持）。
- **F02 选择期最小 SelectionInput**：Host 只从已验证 Goal 投影 `intent=file_transfer` 与一个明确 `operation`，目标 Skill 自己的封闭 G.4 requestSchema 定义该对象，when 不读取用户别名、网站状态或 Tool。Publisher 的内部 typed input 运行时来源绑定仍 P1，静态 Schema 合法性不能宣告互操作成功。
- **业务 Procedure 执行 Context**：根据 F01/SR-030 正式 Host Context Schema-only Contract 与最小授权投影提供 Goal ref、原始 entity mention、必要 actor scope；`Procedure.inputs` 只经 `context.*` 显式绑定，不能拿 when.input 直接给 READ Tool 当参数。Tool Result / 权威 Evidence 在业务 Skill 运行时获得，不回写 ProducedGoal。
- **顺序 Result**：Business Skill 正常结束返回 Host；Host 只在权威 READ 资格具备时开启后继 SR-036 Request；SR-036 Result 再回 Host，原 UE 外部 Request 始终只响应一次。

## 7. Skill 选择与执行边界

- F02 Skill Catalog / Resolver 是根 Intent Skill 与后续业务 Skill 的唯一选择权威；不新增 Resolver、Registry 或 Event→Skill 业务路由表。
- 根 Intent Skill 是普通 Assurance Skill，由可信 event.type 的 when 确定性选择：event.type == "amf.intent-handler.request"。此时 intent 尚不存在，禁止使用 input.intent；唯一 true 候选直接绑定，无候选或多 true fail closed，不调用 Routing LLM。
- Intent Skill 返回 IntentDraft 后，Host 只校验 Schema、原文证据、Intent / Operation allowlist 和 actor 来源；不查询用户目录、传输请求、接收方关系或网站状态。只有 Host 生成 canonical ProducedGoal 后，才调用同一个 F02 Resolver，以 typed internal selection input 的 input.intent / input.operation 和目标 Skill when 确定性选择业务 Skill。
- 业务 Skill 通过 Procedure 调用已准入 READ Tool 解析实体 mention、查询传输请求、参与者关系和接受状态；Tool 结果只进入 Skill 执行上下文，不回写不可变 ProducedGoal。
- 首期 File Transfer Business Skill 处理五种 Operation；只有 accelerate_accept 且 Skill 通过权威 Tool 验证业务前置条件后，才通过同一 F02 Resolver 委派 SR-036。wifi-file-transfer 不在本批范围。
- 当前 ca-skills 的 skills/5gc-intent 只是一份历史路由策略参考；其现有 SKILL.md 声明不作为 Runtime 执行跳，不得将其现状直接视为符合要求的 Intent Understanding Skill。
- F02 选择和委派必须使用精确 Skill / Variant / Artifact identity；Host 校验 Catalog generation、准入状态、Schema 与实际加载内容。模型不得创建 Skill、扩大 Capability Scope 或绕过 Catalog、Contract、Runtime Action Boundary。
- 父 Skill 不直接读取或加载子 Skill Package；子 Skill 不继承父 Skill 的 Capability Scope 或私有 Package resources。父子之间仅通过显式 ProducedGoal / allowlisted handoff fields 传递业务数据。
- Host 顺序 Invocation 的 root Run / 前驱后继关联、阶段数与预算、重复后继幂等、取消 / 失败传播及唯一 response obligation 由 SR-035 冻结；业务 Skill 结束后不恢复其 Procedure，不新增嵌套 Skill 调用语法或外部 Event。
- Skill 使用 CA-SL 1.6.0；不保留 v1alpha5 兼容、旧格式回退或自动迁移。

## 8. UE 响应边界

- 响应表达 Agent 实际处理的唯一 file_transfer Intent 下五种 Operation 的结果；网站负责文件大小 / 预计耗时、上传进度、普通传输速率和分块状态。
- 加速响应按接收方分别表达加速决定、加速资源准备中 / 已生效 / 失败 / UNKNOWN；不表达普通基础网络准备结果。
- UE / 网站收到的是 Agent 已处理的业务决定和加速网络侧结果，不是文件上传 / 下载 / 传输结果；精确 Payload 由 SR-037 冻结为 UTF-8 JSON Schema `ue-intent-response-v1`，媒体类型 `application/vnd.ca-agent.ue-intent-response.v1+json`。
- Host 对所有 schema-valid 业务结果（含不支持、未授权、加速失败、UNKNOWN）使用 HTTP 200 + 非空 Payload；HTTP 4xx / 5xx 只用于传输或协议失败。HTTP 2xx 只表示本次响应已成功交付，不等于网络资源准备成功。
- 响应 Artifact 的唯一出站 slot 为 `amf.intent.response`；Host 在 `delivery.dispatch` 中给出 `statusCode` / `headers` / `body=null` 与唯一 descriptor，Plugin 只按 descriptor 原样写出，不解析业务 JSON。
- 不默认向 UE 返回 SUPI、IMSI、内部 Callable ID、Provider Binding、Artifact 引用或其他内部身份信息。

## 9. 组件职责

| 组件 | 负责 | 不负责 |
|---|---|---|
| Open5GS AMF | UL 重组、SUPI path、h2c 请求、DL 容器封装 | 意图理解、Skill 选择、业务决策 |
| ca-ngc-plugin | 唯一 HTTP/2 入口、原始 bytes staging、Event / Artifact 交接、原始响应返回 | UTF-8 解码、LLM、Resolver、Procedure、NF 直接调用 |
| Agent Next F04 Host / Agent Core | 严格解码、可信 actor Context 管理、IntentDraft 结构 / 证据 / 来源校验与 canonical ProducedGoal 构造、根 / 子 Skill Invocation 协调、Host-governed Delegation、Run / Delivery 协调 | 查询用户目录 / 网站传输状态、判断参与者关系、将 sender SUPI 暴露给模型、创造网络事实、生成未授权 Callable |
| Agent Next F02 Resolver / Catalog | 根 Intent Skill 与子业务 Skill 的候选资格、精确身份选择和 Artifact 加载 | 领域业务 Procedure 执行 |
| Intent Understanding Skill（ca-skills） | 理解唯一 file_transfer Intent 和五种 Operation，返回未经信任的 IntentDraft | 直接发布 ProducedGoal、指定子 Skill、发起未受 Host 管理的委派、自行加载 / 执行子 Skill、创造网络事实、直接调用 Provider |
| File Transfer Business Skill / SR-036 | 通过已准入 READ Tool 解析实体 mention、查询网站传输和参与者状态；在业务条件验证通过后委派 SR-036；SR-036 准备最小额外加速网络资源并验证结果 | 普通网络准备、文件字节上传 / 下载、通知发送、普通传输控制、UE Registration 触发、越权 Tool 调用 |
| Tool Provider / Owner | 既有公开 Callable、网络资源和权威 Observation | 接收 UE Intent ingress 或替代 Host |
| 文件传输网站 | 文件大小 / 预计耗时计算；上传启动；分块上传 / 普通传输；上传启动后的接收方弹窗；接受 / 拒绝和加速询问；加速生效后将后续数据块应用到加速后的网络条件 | 将文件字节交给 Agent；要求 Agent 启动网站上传或普通传输 |

## 10. 依赖与阶段门禁

### 设计依赖

- F03 / SR-033：Plugin IPC、Event、Artifact staging 和 Delivery 现有契约。
- F01 / F04：Host / Agent Core Skill Invocation 协调、被选 Skill 内的 Model Loop / ModelClient 注入与 Run 生命周期。
- F02：Catalog、Resolver、Header / Routing Metadata 候选选择、根 Intent Skill binding、ProducedGoal 驱动的子 Skill Delegation 与精确 Artifact 选择；选中后加载完整 `SKILL.md` / ；`when` 仅位于 `assurance/contract.yaml`。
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
- 至少一个 CA-SL 1.6.0 File Transfer Acceleration Network Preparation Skill 能在受控 5GC 环境中执行接收方明确同意后的最小加速网络资源准备。
- 已选 Callable 对应的 Provider / Owner / Observation 可用。
- 模块 AC、Intent Skill Model PASS、Skill Delegation PASS、业务 Skill AC 与真实 UE/AMF 系统 E2E 分开报告；缺少真实 AMF 不阻塞无关模块 AC，但不能宣称 UE-to-Agent E2E 完成。

## 11. 系统级验收场景

| EX | 场景 | 关键断言 |
|---|---|---|
| EX-F10-01 | 单一 Intent 的五种 Operation | 同一根 Intent Skill 理解 file_transfer；Host 仅校验结构 / 证据 / 来源并发布 Goal；业务 Skill 通过 Tool 解析实体和业务状态；Agent 不负责通知或文件数据面 |
| EX-F10-02 | 无效 UTF-8 / 空白意图 | 在调用 Intent Skill 的 Model Loop 前拒绝；不触发子 Skill 或网络 Mutation |
| EX-F10-03 | 加速 Callable 声明 Registration 前置条件 | 只有正式 Callable 契约要求时才读取权威 Registration Observation；不触发 UE Registration；前置条件不满足时加速 Mutation 为 0 |
| EX-F10-04 | 多接收方独立决定 | UE-B 接受、UE-C 拒绝或未回复时，逐接收方记录；一个接收方的状态不覆盖其他接收方 |
| EX-F10-05 | 网站上传与接收方交互时序 | 网站先计算文件大小再启动分块上传；上传启动后弹窗通知；接收方接受后，网站实时传输当前可用数据块，不等待整个文件上传完成 |
| EX-F10-06 | 普通分块传输与加速询问并行 | 接收方接受后网站按普通网络传输，同时询问是否加速；Agent 不启动普通传输、不发送询问 |
| EX-F10-07 | 加速授权与后续数据块切换 | 只有接收方明确同意后才调用 SR-036；加速资源生效后网站将后续数据块使用加速网络；准备期间和失败后普通传输持续 |

## 12. 设计与实施状态

本轮只建立 IR-010 的 SR 拆分和范围边界。SR-033～SR-037 全部为 DRAFT，等待分别开展设计和独立评审。尚未创建任何目标仓实施 Issue，未授权产品代码实施。

SR-036 的具体最小加速 Capability / Callable 闭包、网站传输请求引用的可信来源、加速资源 Owner / Observation 和最终 Procedure 仍需在该 SR 的后续设计中逐项冻结；本说明书不把旧 Skill 或 Tool 参考表直接升级为新契约。

## 修订记录

| 日期 | 版本 | 作者 / 评审 | 章节 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 建立 F10 UE 意图交互与处理设计，定义 AMF ingress、Host/LLM、Skill 和响应交付的初始链路 | 新增 UE-facing 意图业务能力 | SR-033 |
| 2026-11-30 | 0.1.1 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 冻结首期 UTF-8 自然语言请求载荷，明确 AMF / Plugin opaque-byte 透传、F04 LLM 意图理解和 F02 Resolver 选择边界 | 区分传输编码与业务语义 | SR-033 |
| 2026-11-30 | 0.2.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 将 F10 拆分为五个独立 SR；冻结首期只做 5GC 大文件传输的最小网络资源准备，不包含 UE Registration、QoS 加速和文件下载；明确 Tool 设计仅为参考，并排除生产 Generic SBI / Multipart / 新 Owner Receipt 子系统 | 用户确认先拆分方案、逐项设计；避免把早期 Tool 参考或旧 Skill 流程误作实施范围 | SR-033～SR-037 |
| 2026-11-30 | 0.2.1 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 将 Intent LLM 统一为普通 Intent Skill，并将子 Skill 委派统一交由 Host / F02 Resolver 管理；当时先将 ProducedGoal 作为 Skill 结构化结果，后续由 0.2.6～0.2.8 明确为模型返回 IntentDraft、Host 校验并发布 canonical ProducedGoal | 用户明确 Intent LLM 本身是 Skill，Skill 可以引入另一个 Skill；后续进一步分清模型草稿与 Host 可信 Goal | Issue #168/#174；SR-034/035；F01/F02；PR #170 |
| 2026-11-30 | 0.2.2 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 明确 ProducedGoal 是独立业务目标对象，Delegation action / system capability 仅作为其承载请求；SR-035 评估 `host.skill.delegate` 候选 | 对齐 F01 Model Loop 的 ModelProposal 输出与 Skill-to-Skill Host-governed Delegation，避免把 Goal 直接等同 Action Proposal | Issue #174；SR-034/035；F01/F04；PR #170 |
| 2026-11-30 | 0.2.3 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 同步 ProducedGoal 的四组字段和身份来源：sender 仅为 Host 注入的 `current_requesting_ue` 逻辑引用，实际 SUPI 留在 Host-owned Context；receiver 保留用户有序引用并由业务 Skill 后续解析 | 分离业务 Goal 与可信身份上下文，避免模型生成或场景固定身份 | Issue #174；SR-034；ca-skills 5gc-intent schemas；PR #170 |
| 2026-11-30 | 0.2.4 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 明确 F02 先按 Event metadata 与 Skill Header / Routing Metadata 选择 Intent Skill，选中后再加载完整 SKILL.md /  并进行 Skill-qualified Intent 理解 | 恢复分层 Skill 加载规则，避免在路由前加载所有 Skill 内容或要求 Plugin 解析 opaque payload | Issue #174；SR-034/035；F02；PR #170 |
| 2026-11-30 | 0.2.5 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 明确 sender 逻辑引用留在 ProducedGoal，实际 SUPI 留在 Host-owned Context 并按最小授权传给业务子 Skill | 将业务目标与可信身份上下文分离，避免敏感身份标识进入模型输入或 Goal | Issue #174；SR-034/035；F05；PR #170 |
| 2026-11-30 | 0.2.6 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 将 IntentDraft 定义为模型未信任输出，由 Host 校验证据并构造唯一 ProducedGoal；补充 F01/F04 终结 Skill Result 返回通道的待冻结依赖 | 防止模型输出直接成为业务 Goal，明确 Goal 发布权归 Host | Issue #174；SR-034；F01/F04；SR-035；PR #170 |
| 2026-11-30 | 0.2.7 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 明确 Intent Skill 只返回 IntentDraft，ProducedGoal 由 Host 校验后生成，Delegation 请求由 Host 基于 canonical Goal 发起 | 保证模型不能直接发布业务 Goal 或指定子 Skill | Issue #174；SR-034/035；F01/F04；PR #170 |
| 2026-11-30 | 0.2.8 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 将 Host 设为唯一 ProducedGoal 发布者：Intent Skill 只返回 IntentDraft；Host 校验后构造 Goal 并发起 F02 Delegation；更新组件职责表 | 清除旧摘要中“Intent Skill 生成 Goal / 提交委派”的歧义，保持与 SR-034 / SR-035 一致 | Issue #174；SR-034/035；F01/F04；PR #170 |
| 2026-11-30 | 0.2.9 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 修正 F10 责任表和 Delegation 摘要：Intent Skill 只返回 IntentDraft；Host 独占 canonical ProducedGoal 构造与 F02 委派发起 | 避免把 Goal 发布或委派职责错误归给 Intent Skill | Issue #174；SR-034/035；F01/F04；PR #170 |
| 2026-11-30 | 0.3.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 将首期业务修订为三种 Intent 家族；明确 transfer.start 是协同流程启动，上传与接收方交互并行，接受后普通传输不等待可选加速；加速按接收方明确同意执行；Agent 不发送通知、不处理文件字节 | 用户确认首期三种交互和并行流程，澄清 Agent 仅负责网络侧协同 | Issue #174；SR-034/035/036/037；PR #170 |
| 2026-11-30 | 0.4.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 加入文件传输网站真实时序图；明确网站先算大小再上传、上传启动后弹窗、接受后普通分块传输与加速询问并行；撤回 Agent transfer.start；SR-036 仅准备接收方明确同意后的最小额外加速网络资源 | 用户补充网站、分块实时传输和基础速率由网站管理，并同意 SR-036 收缩为可选加速网络准备 | Issue #174；SR-034/035/036/037；PR #170 |
| 2026-11-30 | 0.4.1 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 明确只有接收方已接受且明确同意加速才委派 SR-036；SR-036 只准备额外加速资源；Registration 仅在被选 Callable 契约要求时读取 | 细化网站普通传输与 Agent 加速准备的执行边界，避免默认引入 UE Registration 检查 | Issue #174；SR-034/035/036/037；PR #170 |
| 2026-11-30 | 0.4.2 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 明确接收者经现有 Intent ingress 提交加速 Intent；Agent 响应走既有 UE 响应路径；网站后续数据块使用加速条件的具体机制保持在网站现有边界 | 不预设网站直接调用 Host 或新增回调 API | Issue #174；SR-034/035/036/037；PR #170 |
| 2026-11-30 | 0.4.3 | GPT-6.2（ChatGPT） | §1、§3、§5～§10、修订记录 | 将三种 Intent 家族收敛为唯一 file_transfer + 五种 operation；根 Intent Skill 和业务 Skill 均由同一个 F02 Resolver 的 when 机制确定性选择；Host 不解析小王或查询网站状态，业务 Skill 通过 READ Tool 处理；删除额外预加载设计 | 对齐 Intent 由 LLM 理解后才注入、Host 只做结构 / 证据 / 来源校验、业务 Tool 查询归 Procedure 的责任边界 | IR-010；SR-033～SR-037；F02；Issue #168/#174；PR #170 |
| 2026-11-30 | 0.4.4 | GPT-6.2（ChatGPT） | §3.1～§3.3、§8～§9、修订记录 | 修正 E2E 时序中根 Skill 的 Header routing 与 Host 查询接收方 / 网站状态的旧描述；明确根 when、ProducedGoal 后同一 F02 Resolver 和业务 Skill READ Tool 职责 | 让端到端时序、组件职责与 SR-034 / SR-035 / F02 的最新架构一致 | IR-010；F02；SR-033～SR-037；Issue #168；PR #170 |
| 2026-11-30 | 0.4.5 | GPT-6.2（ChatGPT） | §6.1、修订记录 | 修正 SR-036 输入边界：ProducedGoal 只提供 intent / operation / actor 与同意证据；传输请求、接收方关系、请求有效性和接受状态由 SR-036 Skill 的权威 READ Tool 查询 | 避免将外部业务状态误写成 Host 已提供的可信上下文 | IR-010；SR-034/035/036；PR #170 |
| 2026-11-30 | 0.4.6 | GPT-6.2（ChatGPT） | Skill Request/Result 与外部响应边界、修订记录 | Skill Result 直接返回原 Invocation Request 调用方，不新建独立 Result 通道；内部 Result 与最终 UE Response 分离 | 按用户最新裁定简化返回路径，保持 F04 Action Boundary 和 F05 response obligation 单一权威 | IR-010；SR-034/035/037；F01/F04/F10；PR #170 |
| 2026-11-30 | 0.4.7 | GPT-6.2（ChatGPT） | §3、§5、§6.2、修订记录 | 子 Skill 委派冻结为 Host 普通 Child Skill Request / Result，移除 host.skill.delegate / ModelProposal 承载方案；补完整外部请求与内部父子返回示例 | 避免将调用控制面与 Runtime Action Boundary 混用，保持 UE 原响应义务唯一 | IR-010；F01/F02/F04；SR-034～SR-037；PR #170 |
| 2026-11-30 | 0.4.8 | GPT-6.2（ChatGPT） | §3、§5、§6.4、§7、修订记录 | 按 CA-SL 1.6.0 无嵌套 Procedure/Skill Call 的规范改为 Host 顺序编排；业务 Result 先回 Host，SR-036 作为独立后继请求，结果只回 Host；列出 Result projection 与 when input P1 | 防止假设父 Skill 能等待/恢复或已发布 DSL 支持 Child Skill Node | IR-010；F01/F02/F04；SR-034～SR-037；PR #170 |
| 2026-11-30 | 0.4.9 | GPT-6.2（ChatGPT） | §6.5、修订记录 | 明确 Host Goal、CA-SL G.4 SelectionInput 和 Host Context 执行数据三个契约边界；业务 Skill 用 Context 读取用户 mention，用 Tool 解析，不直接拿 when.input 执行动作 | 避免将完整 Draft 2020-12 Goal 错用于已发布 G.4；内部 input 运行时来源仍属 P1 | IR-010；F01/F02/F04；SR-030/034/035/036；PR #170 |
| 2026-12-01 | 0.4.10 | DeepSeek Harness（lead） | 文档头、§3～§5、§11、修订记录 | 统一 Operation 为 start / accept / reject / accelerate_accept / accelerate_reject；同步 SR-037 响应媒体类型与 SR-033 二进制交付边界；修订表统一为 7 列 | 关闭独立复评 P1-01/P1-03，使功能设计与 SR/Schema/fixtures 一致 | IR-010；SR-033～SR-037；Review #6128570142；PR #170 |
