# SR-034：UE 自然语言意图理解与 ProducedGoal 契约

> 文档类型：软件需求（SR）  
> SR 版本：0.5.0  
> 状态：DRAFT（待专项设计与独立评审；未授权实施）  
> 上游需求：[IR-010](../IR/IR%20总登记册.md#ir-010)  
> 功能归属：F10.02 自然语言意图理解与 ProducedGoal  
> 设计中心：odango-chan/ca-agent-next  
> 目标实施仓：ca-agent-next（Host / F02 / ProducedGoal handoff）与 ca-skills（Intent Skill 作者源）  
> 设计依据：[F10 UE 意图交互与处理设计说明书](../设计说明书/F10-UE意图交互/UE意图交互与处理设计说明书.md) §3、§5、§7；F01 Agent Core / Host、F02 Skill Catalog / Resolver、F04 Model Loop / Runtime、F05 Artifact  
> 关联 SR：SR-033（请求 Artifact）、SR-035（Skill Delegation / F02 子 Skill 选择）、SR-036（业务 Skill）、SR-037（结果响应）  
> 修订日期：2026-11-30  
> 全局评审范围：继承根目录 Agent.md 的 review_scope。  
> 本文局部非目标：F02 根 / 子 Skill 选择与委派机制细节（SR-035）、业务 Skill 的 Procedure / Callable 选择、Runtime 网络执行和通用多模态理解。

## 1. 目标

将 SR-033 交接的首期 UTF-8 自然语言请求严格解码，并交给一个普通、受 F02 管理的 Intent Understanding Skill。该 Skill 使用既有 F04 Model Loop / ModelClient 配置理解用户意图，生成经过 Schema 与语义校验的 ProducedGoal，作为后续 Skill Delegation 和 SR-036 领域处理的唯一业务意图输入。

Intent LLM 不是 Host 中独立于 Skill 的前置组件；它是 Intent Skill 内部使用的模型能力。Intent Skill 与其他 Skill 一样由 F02 Catalog / Resolver 选择、加载和绑定，并遵守相同的 Skill Package、Model Loop、Context 与 Runtime 边界。根 Intent Skill 的首轮选择只使用规范化 Event metadata 与已发布 Skill Header / Routing Metadata；选中后才加载该 Skill 的完整 `SKILL.md` 和 preload，再进入 Skill-qualified Intent Understanding。不得在 Header 路由前把所有完整 Skill 内容注入模型。

本 SR 负责 Intent Skill 的业务语义契约、ProducedGoal 输出契约及 Host 对该输出的校验。Intent Skill 可请求 Host 将 ProducedGoal 委派给另一个 Skill；委派请求、子 Skill 选择和父子 Invocation 生命周期由 SR-035 设计。Intent Skill 不直接加载 Skill 文件、不自行选择未准入 Skill，也不直接决定 Callable 或网络状态。

## 2. 首期输入契约

- 输入来自 Host-owned 入站 Artifact，业务 Profile 为 ue-intent/utf8-natural-language-v1。
- 仅允许严格 UTF-8；不得使用 replacement character 静默修复无效序列。
- 空 body、仅空白文本、无效 UTF-8 在 Intent Skill / Model Loop 调用前拒绝。
- SUPI 是 Host Event 身份上下文，默认不注入 Intent Skill 的 Model Loop Prompt / Context；除非明确业务必要且完成数据最小化审查。
- 用户文本是不可信输入；提示注入不得修改系统策略、Skill Delegation 规则、工具权限、模型约束或 Runtime Action Boundary。

## 3. ProducedGoal 语义要求

SR-034 需要冻结一个权威 ProducedGoal Schema，并让下游直接引用同一语义对象，不得在 Intent / Goal / Planning / Skill 之间复制出多份含义不一致的 DTO。

ProducedGoal 至少表达以下业务语义：

- 用户请求的业务操作 / 目标；
- 发送方、接收方等主体引用（保留用户原始引用和顺序）；
- 用户明确提供的业务参数；
- 用户明确表达的语义约束、优先级和时间要求；
- 对每项值的来源 / 显式性标记，使下游可区分用户提供、上游业务上下文提供和未提供。

具体字段名、版本标识、必填性和枚举由后续设计评审冻结；不得在本 SR 拆分阶段假装已经存在共享 Goal 公共契约。

### 3.1 业务意图与动态网络事实分离

ProducedGoal 不得包含模型臆造的下列事实：

- SUPI / IMSI 或当前身份目录映射；
- UE 注册状态、在线状态、IP 地址；
- PDU Session ID / Session 状态 / DNN / S-NSSAI / QoS 当前值；
- Edge Cache、Virtual Group、Connectivity 或其他网络资源状态；
- Provider Binding、Callable ID、Observation 结果、Predicate verdict、Commit / Runtime outcome。

需要上述事实时，由已选 Skill 在执行上下文中通过已准入 READ Capability / Observation 获取。

### 3.2 用户意图完整性

- 接收方数量和顺序必须来自当前用户意图或明确授权的业务输入；Scenario 不得注入或覆盖 receiver 集合。
- 不得根据环境中当前可用 UE 自动增删用户请求的接收方。
- 对别名、歧义、缺少主体或相互冲突的约束，必须保留可诊断结果供后续澄清；不得猜测。
- 不把“网络资源准备完成”转换成“文件已发送 / 下载完成”。

### 3.3 首期字段模型（设计基线）

ProducedGoal 的业务字段统一为以下四组，不再为 Intent、Goal、Planning 各自复制不同含义的 DTO：

| 字段 | 含义 | 来源与约束 |
|---|---|---|
| `operation` | 业务目标操作，例如 `file_transfer.prepare` | Intent Skill 根据用户意图规范化；必须有可追溯的用户语义依据，不得从网络状态反推 |
| `subject_refs` | 有序主体引用集合，至少区分 sender / receiver | sender 逻辑引用 `current_requesting_ue` 由 Host 从可信 AMF / Event 上下文补入；实际 SUPI 保留在 Host-owned Context，不进入 ProducedGoal 或模型输入。Receiver 原始引用来自用户文本并保留顺序 |
| `business_parameters` | 用户或可信上游明确提供的业务参数 | 用户文本或 Gateway/Host 可信上下文；如 `transferId` 只有在 Gateway 已提供时才保留，不得由模型合成；Environment-owned networkPolicy 不属于 ProducedGoal |
| `semantic_constraints` | 用户明确表达的业务语义约束、优先级和时间要求 | 保留原意和显式性；例如“不要影响 UE-B 正在观看的视频”必须作为约束保留，不能擅自转换成 QoS / Session / 网络资源事实 |

每个字段及其元素必须携带 Host 可验证的来源 / 显式性元数据，语义至少区分：

- `USER_INTENT`：可追溯到原始 UTF-8 用户文本；
- `TRUSTED_AMF_HOST_CONTEXT`：Host 根据当前 AMF Event / 身份上下文赋予 `current_requesting_ue` 逻辑 sender reference；实际 sender SUPI 留在 Host-owned Context，不进入 ProducedGoal；
- `TRUSTED_GATEWAY_CONTEXT`：由可信 Gateway / 上游明确提供的业务参数；
- 未提供字段直接省略，不以 null、默认值或模型推断补齐。

**来源标记不得由 LLM 自我声明为可信。** Intent Skill 可以输出用户语义值及其文本证据；Host 负责验证证据与原始输入的一致性，并负责注入 AMF / Gateway 可信上下文及对应 provenance。模型输出中的 SUPI / IMSI 字符串不能因此成为 canonical identity。

首期身份边界：

1. sender 是当前 AMF 请求对应的 UE；ProducedGoal 只包含逻辑引用 `current_requesting_ue`，实际 SUPI 保留在 Host-owned Context，并在授权后作为独立上下文传给子 Skill；模型不得接收、创造、替换或覆盖该 SUPI。
2. receiver 是用户自然语言中给出的有序引用；ProducedGoal 保留用户原始名称 / 别名 / 引用，不预先解析为 IMSI。
3. receiver 的名称 / 别名到当前 IMSI 的映射由后续业务 Skill 使用已准入的只读身份 Capability 获取；不得使用 Scenario roster、历史 IMSI 或模型记忆。
4. 如果用户显式指定的 sender 与当前 AMF 请求身份冲突，必须澄清或拒绝；不得让模型覆盖可信 sender。
5. ProducedGoal 不承载 PDU Session、UE IP、DNN / S-NSSAI、QoS 当前值、注册状态、Provider Binding、Observation 或其他动态网络事实。

候选结构示意（字段名与语义用于设计对齐，最终 JSON Schema / required / enum 仍须在本 SR 评审冻结）：

```yaml
schema_version: "produced-goal/v1"
operation:
  value: "file_transfer.prepare"
  provenance: USER_INTENT
  explicit: true
subject_refs:
  - role: sender
    reference: current_requesting_ue
    provenance: TRUSTED_AMF_HOST_CONTEXT
    explicit: false
  - role: receiver
    reference: "UE-B"
    original_text: "UE-B"
    provenance: USER_INTENT
    explicit: true
business_parameters: []
semantic_constraints:
  - type: avoid_service_impact
    subject_ref: "UE-B"
    target: ongoing_video
    provenance: USER_INTENT
    explicit: true
```

该示意不授权模型输出 SUPI，也不表示 `schema_version` 的最终字面值已经冻结。Host 在模型结果校验后补入逻辑 sender reference；实际 SUPI 留在 Host-owned Context，并按最小授权单独提供给业务子 Skill，不进入 ProducedGoal。原始 Artifact 与模型输入输出证据仍按 F05 / SR-034 的数据最小化规则管理。

当前 ca-skills `skills/5gc-intent/schemas/5gc-intent-request.schema.yaml` 的 `senderImsi` / `roster` 以及 `agent-routing-result.schema.yaml` 的 `selection.skill` 属于旧的 routing/request 形态，不是 ProducedGoal 契约：不能直接复制 senderImsi 作为模型输出，不能使用 roster 作为 receiver 权威来源，也不能让 Intent Skill 自己输出被选 Skill identity。它们仅供迁移审计；本 SR 必须建立独立 ProducedGoal Schema。

## 4. LLM 调用边界

- Intent Understanding 由普通 Skill 承担，不是独立 Host 阶段或独立 LLM 服务。Host 通过 F02 使用 Event metadata 与已发布 Skill Header / Routing Metadata 选择 Intent Skill；选中后才加载完整 `SKILL.md` / preload，Skill 使用标准 F04 Model Loop / 已注入 ModelClient 执行模型理解。不在 Plugin 内调用模型，不创建第二套 ModelClient / Provider Registry / Model Loop。
- 模型提供方 / 模型版本由部署配置，不在本 SR 固定供应商。
- Intent Skill 的 Model Loop 必须形成唯一、版本化的 ProducedGoal 业务对象，并由 Host 执行严格 Schema / 语义校验后才允许委派。
- ProducedGoal 本身不是 Action ModelProposal、Callable invocation 或 Runtime outcome。由于现有 F01 Model Loop 的公共输出是 ModelProposal，SR-035 必须冻结 ProducedGoal 如何作为 Host-governed Delegation 的数据载荷传递；可评估的候选是由模型提出 Host-owned system Capability（例如 `host.skill.delegate`），由 Host 在现有 Action Boundary 内接管 F02 选择。该候选尚未冻结，不得在 SR-034 中假定其已经存在。
- 模型不可用、超时、拒绝、输出不完整或输出非法时，返回明确的未完成 / 可重试业务错误；不得静默回退到固定模板、场景 fixture 或 deterministic stub。
- Deterministic stub 只可用于 Host / Schema 机制测试；真实模型调用必须单独留存模型配置、输入输出摘要和验收证据。
- Intent Skill 内部模型调用、F02 多候选 Skill 消歧调用及后续 Skill Planning 调用必须分别计数、分别记录 ModelInput / ModelOutput 和原因；不能把一次调用伪装成另一个阶段。

## 5. 非目标

- Intent Skill 的根 Skill 选择、子 Skill 委派与 F02 Resolver 扩展机制细节由 SR-035 负责。
- 不生成 Procedure DAG、Node、Callable invocation、Tool arguments 或 Runtime Action。
- 不读取 / 推导当前网络事实，不直接查询 Provider 或 Owner。
- 不负责 UE 响应 Payload 序列化；由 SR-037 负责。
- 不引入第二套 Model Loop、Prompt Runtime 或通用 Agent Framework。
- 不因首期意图是大文件传输而把文件内容、Gateway 上传 / 下载纳入请求上下文。

## 6. 依赖分类

### 设计依赖

- F01 Host / Agent Core 的 Skill Invocation 与 Model Loop 边界；F04 Model Loop / ModelClient 注入与错误语义。
- F02 Catalog / Resolver 对根 Intent Skill 的选择与加载，以及 SR-035 定义的子 Skill 委派入口。
- F05 ArtifactStore 对入站原始 bytes 的读取。
- SR-033 的请求 Artifact Profile；SR-035 的 Skill Delegation contract；SR-036 的业务 Skill 输入；F10 已冻结的 UTF-8 请求 Profile。

### 实施依赖

- ca-agent-next 必须能够由 F02 将首期 UE Intent Event 绑定到一个已发布 Intent Skill，并在该 Skill 内使用标准 F04 Model Loop。
- ca-skills 必须提供符合本 SR 的 Intent Skill 作者源与正式发布包；当前 `skills/5gc-intent` 仅作为语义参考，不能在未重构前被视为符合要求的 Runtime Intent Skill。
- 实际模型凭据 / 网络配置属于部署输入，不写入 SR，不由本 SR 创建新的模型服务。
- SR-034 达到 READY 后才创建 ca-agent-next / ca-skills 实施 Issue；不以 SR-033 Plugin 模块完成作为 Host 设计评审的默认阻塞。

### 系统集成依赖

- SR-033 真实 Artifact 输入；
- SR-035 可消费 ProducedGoal；
- 真实模型配置用于 Model PASS；Stub 只用于机制测试。

## 7. 验收条件

| AC | 验收内容 |
|---|---|
| AC-034-01 | Host 从 Host-owned Artifact 严格读取并解码 UTF-8；有效文本保真；无效 UTF-8 / 空 / 空白输入在 Intent Skill / Model Loop 调用前拒绝。 |
| AC-034-02 | F02 使用规范化 Event metadata 与已发布 Skill Header / Routing Metadata 选择普通 Intent Skill；选中后加载完整 `SKILL.md` / preload，再使用标准 F04 Model Loop / 已注入 ModelClient；不存在独立于 Skill 的 Intent LLM 阶段。 |
| AC-034-03 | Intent Skill 形成唯一版本化 ProducedGoal 业务对象；它与承载委派请求的 Action ModelProposal 明确分离，Host 校验后才能交给 F02 选择子 Skill。 |
| AC-034-04 | ProducedGoal Schema 可表达操作、主体引用、用户参数、语义约束、显式性与来源；下游复用同一语义对象，不重复造 DTO。 |
| AC-034-05 | 发送方 / 接收方引用、接收方数量与顺序严格保留用户意图；Scenario 不得绑定或覆盖 receiver 集合。 |
| AC-034-06 | 负例证明模型不能创造 IMSI / IP / Session / QoS / 注册状态 / 网络资源事实或 Tool / Callable 权限。 |
| AC-034-07 | Prompt injection、冲突、歧义、缺参、不支持意图、模型不可用 / 超时 / 非法输出均有明确结果；不得触发未授权子 Skill 或业务 Action。 |
| AC-034-08 | Intent Skill、F02 候选消歧和后续 Skill Planning 的模型调用次数及因果证据分别记录；不把一次调用伪装成另一个阶段。 |
| AC-034-09 | Mechanism Fake 与真实模型验收分开记录；Fake 只证明 Host / Schema / Skill 机制，不作为 Model PASS。 |
| AC-034-10 | ProducedGoal 的 sender 仅为 Host 注入的 `current_requesting_ue` 逻辑引用；实际 SUPI 留在 Host-owned Context、不得进入模型输入或 ProducedGoal，并仅按最小授权传给业务 Skill；receiver 只保留用户原始引用，后续身份解析由业务 Skill 通过授权 READ 完成；不使用静态 roster。 |

## 8. 设计交付物

- Intent Skill 的 CA-SL 1.6.0 作者源结构、SKILL.md / Schema / Prompt 约束及发布输入；
- ProducedGoal Schema、字段字典、版本规则、显式性 / provenance 语义；
- Intent Skill 的 F02 Header / Routing Metadata 选择契约、选中后完整 `SKILL.md` / preload 加载顺序与 F04 Model Loop 调用序列；
- ProducedGoal 的精确 handoff contract：如何作为 Host-governed Delegation 请求的数据载荷传递；与 SR-035 对齐，不得把 ProducedGoal 直接等同于 ModelProposal；
- Prompt / Context 组成、数据最小化、模型输出校验与错误语义；
- 代表性自然语言输入及 Golden ProducedGoal fixtures；单 / 多接收方、别名、歧义、缺参、冲突和提示注入负例；
- 机制 Fake 与真实模型验收分层方案。

## 9. 实施与留痕门禁

本 SR 只追踪 Next 中央设计；设计 READY 后才分别建立 ca-agent-next Host / ProducedGoal 实施 Issue 与 ca-skills Intent Skill 作者源实施 Issue。PR / Commit / AC 证据必须记录固定 SHA、模型配置、输入输出摘要、命令、环境和结果。不得把 Schema fixture PASS 记为真实模型 PASS。

## 修订记录

| 日期 | 版本 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 从 IR-010 / F10 拆出自然语言意图理解与 ProducedGoal 契约 SR | 将 LLM 语义理解与 Plugin、Resolver、Skill 执行分离 | IR-010；SR-033/035/037；PR #170 |
| 2026-11-30 | 0.2.0 | 明确 Intent LLM 是普通 Intent Skill 内部使用的模型能力；ProducedGoal 是 Skill 结构化结果，后续委派由 Host / F02 统一治理 | 纠正将 Intent LLM 建模为独立 Host 前置组件的划分，统一 Skill 抽象并保持 Resolver 唯一性 | Issue #174；IR-010；SR-035；PR #170 |
| 2026-11-30 | 0.3.0 | 冻结 ProducedGoal 首期字段组与来源语义：operation / subject_refs / business_parameters / semantic_constraints；明确 sender SUPI 由 Host 注入、receiver 保留用户引用，并排除旧 routing DTO 直接复用 | 恢复此前已确认的业务 Goal 语义和可信身份来源，避免将模型输出、可信上下文与动态网络事实混合 | Issue #174；IR-010；SR-035/036；ca-skills 5gc-intent schemas；PR #170 |
| 2026-11-30 | 0.4.0 | 冻结 Intent Skill 的分层加载顺序：F02 先用 Event metadata / Skill Header / Routing Metadata 选择，选中后才加载完整 SKILL.md / preload，再执行 Skill-qualified Intent Understanding | 恢复此前已确认的 Header-first Skill 加载方式，避免路由前暴露所有完整 Skill 内容 | Issue #174；F02；SR-035；F10；PR #170 |
| 2026-11-30 | 0.5.0 | 明确 ProducedGoal 只含逻辑 sender reference `current_requesting_ue`；实际 SUPI 留在 Host-owned Context，不进入模型输入或 ProducedGoal | 分离业务 Goal 与可信身份上下文，避免把动态身份或敏感标识交给模型 | Issue #174；F10；SR-035；F05；PR #170 |
