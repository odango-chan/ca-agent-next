# SR-034：UE 自然语言意图理解与 ProducedGoal 契约

> 文档类型：软件需求（SR）  
> SR 版本：0.1.0  
> 状态：DRAFT（待专项设计与独立评审；未授权实施）  
> 上游需求：[IR-010](../IR/IR%20总登记册.md#ir-010)  
> 功能归属：F10.02 自然语言意图理解与 ProducedGoal  
> 设计中心 / 目标实施仓：odango-chan/ca-agent-next（复用 F04 Host / Agent Model Loop）  
> 设计依据：[F10 UE 意图交互与处理设计说明书](../设计说明书/F10-UE意图交互/UE意图交互与处理设计说明书.md) §3、§5；F01 Host、F04 Runtime、F05 Artifact  
> 关联 SR：SR-033（请求 Artifact）、SR-035（Goal 消费）、SR-037（结果响应）  
> 修订日期：2026-11-30  
> 全局评审范围：继承根目录 Agent.md 的 review_scope。  
> 本文局部非目标：Skill 路由、Procedure 生成、Callable 选择、Runtime 执行和通用多模态理解。

## 1. 目标

在 Agent Next F04 Host / Agent Model Loop 中，对 SR-033 交接的首期 UTF-8 自然语言请求进行严格解码，调用已配置的 Intent LLM，生成经过 Schema 与语义校验的 ProducedGoal，作为后续 F02 Skill 选择和 SR-036 领域处理的唯一业务意图输入。

本 SR 只负责“用户说了什么、想实现什么”的业务语义表示，不负责决定由哪个 Callable 执行或当前网络状态如何。

## 2. 首期输入契约

- 输入来自 Host-owned 入站 Artifact，业务 Profile 为 ue-intent/utf8-natural-language-v1。
- 仅允许严格 UTF-8；不得使用 replacement character 静默修复无效序列。
- 空 body、仅空白文本、无效 UTF-8 在调用 LLM 前拒绝。
- SUPI 是 Host Event 身份上下文，默认不注入 LLM Prompt / Context；除非明确业务必要且完成数据最小化审查。
- 用户文本是不可信输入；提示注入不得修改系统策略、工具权限、模型约束或 Runtime Action Boundary。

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

## 4. LLM 调用边界

- 首期 Intent LLM 调用是必需步骤，复用 F04 既有 Model Loop 和部署配置的模型客户端；不在 Plugin 内直接调用模型。
- 模型提供方 / 模型版本由部署配置，不在本 SR 固定供应商。
- 模型输出必须经过严格 Schema 校验和业务语义校验。
- 模型不可用、超时、拒绝、输出不完整或输出非法时，返回明确的未完成 / 可重试业务错误；不得静默回退到固定模板、场景 fixture 或 deterministic stub。
- Deterministic stub 只可用于 Host / Schema 机制测试；真实模型调用必须单独留存模型配置、输入输出摘要和验收证据。
- Intent LLM、Skill Routing 和后续 Planning 若各自调用模型，必须分别计数、分别记录 ModelInput / ModelOutput 和原因；不能把一次调用伪装成另一个阶段。

## 5. 非目标

- 不选择 Skill、Variant、Artifact 或 Capability；这些属于 SR-035 / F02。
- 不生成 Procedure DAG、Node、Callable invocation、Tool arguments 或 Runtime Action。
- 不读取 / 推导当前网络事实，不直接查询 Provider 或 Owner。
- 不负责 UE 响应 Payload 序列化；由 SR-037 负责。
- 不引入第二套 Model Loop、Prompt Runtime 或通用 Agent Framework。
- 不因首期意图是大文件传输而把文件内容、Gateway 上传 / 下载纳入请求上下文。

## 6. 依赖分类

### 设计依赖

- F04 Host / Agent Model Loop 的现有调用、Prompt / Context 和错误边界。
- F05 ArtifactStore 对入站原始 bytes 的读取。
- SR-033 的请求 Artifact Profile。
- SR-035 消费的 ProducedGoal 语义。
- F10 已冻结的 UTF-8 请求 Profile。

### 实施依赖

- ca-agent-next 的 Host Model Loop 与模型客户端注入可复用。
- 实际模型凭据 / 网络配置属于部署输入，不写入 SR，不由本 SR 创建新的模型服务。
- SR-034 达到 READY 后才创建实施 Issue；不以 SR-033 Plugin 模块完成作为 Host 设计评审的默认阻塞。

### 系统集成依赖

- SR-033 真实 Artifact 输入；
- SR-035 可消费 ProducedGoal；
- 真实模型配置用于 Model PASS；Stub 只用于机制测试。

## 7. 验收条件

| AC | 验收内容 |
|---|---|
| AC-034-01 | 从 Host-owned Artifact 严格读取并解码 UTF-8；有效文本保真；无效 UTF-8 / 空 / 空白输入在调用 LLM 前拒绝。 |
| AC-034-02 | 首期自然语言请求真实调用现有 F04 Intent LLM；不在 Plugin 内调用模型，不新增第二套 Model Loop。 |
| AC-034-03 | 产出唯一版本化 ProducedGoal Schema，字段可表达操作、主体引用、用户参数和语义约束；下游复用同一语义对象，不重复造 DTO。 |
| AC-034-04 | 发送方 / 接收方引用、接收方数量与顺序严格保留用户意图；Scenario 不得绑定或覆盖 receiver 集合。 |
| AC-034-05 | 负例证明模型不能创造 IMSI / IP / Session / QoS / 注册状态 / 网络资源事实或 Tool / Callable 权限。 |
| AC-034-06 | Prompt injection、冲突、歧义、缺参和不支持意图均产生明确校验结果，不触发未授权业务动作。 |
| AC-034-07 | 模型不可用 / 超时 / 非法输出不静默回退；Mechanism Stub 与真实模型验收分开记录。 |
| AC-034-08 | Intent LLM、Skill Routing 和 Planning 的调用次数及因果证据分别记录；不将 Intent LLM 调用当作 Planning LLM 调用。 |

## 8. 设计交付物

- ProducedGoal Schema 与字段语义 / 来源规则；
- Prompt / Context 组成、模型输出格式、校验与错误语义；
- 代表性自然语言输入及 Golden ProducedGoal fixtures；
- 单接收方、多接收方、歧义身份、未提供约束和提示注入负例；
- 机制测试与真实模型验收分层方案。

## 9. 实施与留痕门禁

本 SR 只追踪 Next 中央设计；设计 READY 后才建立 ca-agent-next 实施 Issue。PR / Commit / AC 证据必须记录固定 SHA、模型配置、输入输出摘要、命令、环境和结果。不得把 Schema fixture PASS 记为真实模型 PASS。

## 修订记录

| 日期 | 版本 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 从 IR-010 / F10 拆出自然语言意图理解与 ProducedGoal 契约 SR | 将 LLM 语义理解与 Plugin、Resolver、Skill 执行分离 | IR-010；SR-033/035/037；PR #170 |
