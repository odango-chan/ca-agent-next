# SR-037：UE 响应语义与 Payload 契约

> 文档类型：软件需求（SR）  
> SR 版本：0.3.4  
> 状态：DRAFT（待专项设计与独立评审；未授权实施）  
> 上游需求：[IR-010](../IR/IR%20总登记册.md#ir-010)  
> 功能归属：F10.05 UE 响应语义与交付  
> 设计中心 / 目标实施仓：odango-chan/ca-agent-next（F04 Host / F05 Artifact / Delivery）  
> 设计依据：[F10 UE 意图交互与处理设计说明书](../设计说明书/F10-UE意图交互/UE意图交互与处理设计说明书.md) §3、§8～§11；F05 Context / Artifact、F04 Runtime  
> 关联 SR：SR-033（原始响应传输）、SR-034（意图错误）、SR-036（明确同意后的可选加速网络资源准备结果）  
> 修订日期：2026-11-30  
> 全局评审范围：继承根目录 Agent.md 的 review_scope。  
> 本文局部非目标：AMF 私有协议实现、文件下载通知、Gateway 应用消息和通用消息总线。

## 1. 目标

定义 Agent Next 对唯一 Intent file_transfer 及五种 Operation（send、accept、reject、acceleration_accept、acceleration_reject）的业务结果语义、响应 Payload Schema / Profile 和 Artifact 交付约定。网站负责文件选择、大小 / 预计耗时计算、上传、接收方弹窗、接受后的普通分块传输和加速询问；Agent 响应只表达自己实际处理的 Operation 结果，以及接收方明确同意后的可选加速网络资源准备状态。

**SR-037 不定义网站的文件上传 / 普通传输状态，也不定义基础网络准备结果。** 网络资源准备成功不得被表述为文件已上传、已下载、已传输完成或实际速率已经提升；Agent 只能报告权威证据能够证明的加速资源状态。

### 1.1 Skill Result 与 UE 最终响应分离

首期三个普通 Skill Request（Intent、Business、条件满足时 SR-036）都由 Host 顺序发起，每个 Skill Result 直接返回调用它的 Host。Intent Skill 的未经信任 IntentDraft 只供 Host 校验、生成 ProducedGoal；业务 Skill 正常结束时可返回带权威 READ 来源的业务结果，Host 校验其 Result 后才决定是否再发起 SR-036。SR-036 作为独立后继，其 Result 返回 Host，不交给或恢复已结束的业务 Skill。只有根 Host 根据本 SR 的响应 Profile 形成最终非空 Response Artifact，沿原 Request 的 F05 response obligation / Delivery 交付**一次**，不建立额外外部 Event/Run/Result 通道。

Skill Result 的直接返回不等于网络 Mutation COMMITTED。加速状态仍以权威 Observation / Receipt 为准；调用失败、取消、超时通过原 Request 的错误路径传播，最终由 Host 映射到外部响应。

## 2. 响应业务结果

设计需区分以下业务结果类别；最终枚举和字段名应与 Host / Skill 现有结果契约一致，不得复制第二套 Runtime outcome：

- **send**：表达发送意图已理解 / 需要澄清 / 不支持；不得表述为网站上传已启动。文件选择、文件大小计算和上传启动由网站完成。
- **accept / reject**：表达对应操作已理解 / 需要澄清 / 不支持；网站是接受 / 拒绝状态和普通传输启动的权威管理方，Agent 不代替网站执行网站动作。
- **acceleration_accept / acceleration_reject**：表达接收方明确同意 / 拒绝、授权关联无效、加速资源准备中、经权威 Observation 验证生效、准备失败或结果 UNKNOWN。
- **逐接收方加速状态**：保留每个接收方的加速决定、加速资源准备状态和未完成原因；不能用一个全局布尔值代替。
- **澄清 / 不支持 / 拒绝 / 技术失败**：身份不存在或歧义、缺少必要信息、当前 UE 不是该网站传输请求的合法接收方、加速同意无效 / 过期、当前没有已准入 Skill 支持该意图、Skill / Runtime 失败、网络状态或 Mutation 结果 UNKNOWN。
- **明确排除的结果**：文件大小、预计耗时、上传进度、普通传输速率、分块完成度、网站弹窗是否送达和文件传输完成状态均由网站负责，不进入 Agent 响应契约。

Predicate PASS / FAIL / UNKNOWN、Runtime terminal status 与面向 UE 的业务聚合结果是不同层次。不得用一个 PASS 或 HTTP 2xx 表达所有层次。

## 3. Payload Profile 与内容契约

SR-037 必须冻结一个独立于请求 Profile 的响应契约，至少明确：

- 响应编码与媒体类型；
- 版本标识与 Schema；
- 业务结果类别、可选 message / explanation；
- receiver 级结果和未完成原因（如适用）；
- Intent 家族 / 操作及对应业务决定；
- 每个 receiver 的加速决定、可选加速网络资源准备状态和未完成原因；
- 网站传输请求引用（仅当响应关联确实需要，且由可信网站 / Host 上下文提供）；
- 下一步用户动作提示（如适用）；
- 不暴露 SUPI / IMSI、Callable ID、Provider Binding、Artifact 引用等内部信息；
- 空响应、非法 Schema、过大 Payload 和不可序列化结果的处理。

请求 Profile ue-intent/utf8-natural-language-v1 已固定，不意味着响应也必须使用同样编码。响应可评估直接 UTF-8 文本或结构化 Payload，但必须由 SR-037 设计评审明确选择，不得让 Plugin 或 AMF 猜测。

## 4. Host / Artifact / Delivery 边界

- Skill / Runtime 提供结构化业务结果；Host 将其转换为 SR-037 定义的响应 Payload。
- Host 创建本次响应 Artifact，并通过现有 F05 response obligation / Delivery 与原始 HTTP/2 stream 关联。
- Plugin 只按 SR-033 透传非空原始字节，不解析或重新编码业务响应。
- HTTP 2xx 表示响应已交付，不表示网络资源准备成功；业务状态由 Payload 表达。
- 如果有合法的业务等待或拒绝结果，应尽可能返回可解释的非空业务响应；没有合法响应材料时不得伪造成功 ACK。
- 同一 SUPI 的并发请求必须各自返回对应请求的响应，不得串线。

## 5. 非目标

- 不修改 AMF 私有协议或 UL / DL AP Container 编解码。
- 不实现文件下载、对象就绪、Gateway handoff 或应用通知；不负责主动发送接收邀请 / 加速询问。
- 不新增第二套 Delivery Manager、ArtifactStore、Run 状态或幂等平台。
- 不新增 Owner Receipt、Commit Proof 或 Reconcile 子系统。
- 不在 Plugin 中解析业务结果；不将 HTTP 状态码当作业务结果。

## 6. 依赖分类

### 设计依赖

- SR-033 的响应通道与 Artifact 原始字节传输。
- SR-034 的输入错误 / Goal 校验结果。
- SR-036 的网络资源准备和 receiver 级结果。
- F04 Runtime 终态、F05 Artifact / Delivery 既有契约。

### 实施依赖

- ca-agent-next Host 已支持本次请求的 response obligation / Delivery 关联。
- SR-037 达到 READY 后才创建 Host 侧实施 Issue。
- SR-033 Plugin 目标仓实施可与响应语义设计并行；Plugin 只消费已冻结的响应 Artifact 契约，不拥有业务语义。

### 系统集成依赖

- SR-034 / SR-035 / SR-036 能产生各类业务结果；
- SR-033 能将对应响应 Artifact 原始字节返回 AMF；
- 真实 AMF / UE 能接收并呈现响应。

## 7. 验收条件

| AC | 验收内容 |
|---|---|
| AC-037-01 | 定义版本化 UE 响应 Payload Schema / Profile，编码、媒体类型和字段语义明确。 |
| AC-037-02 | 响应覆盖 Agent 实际接收并处理的唯一 file_transfer Intent 下五种 Operation；不表达网站上传启动 / 协同启动，不把网站操作包装成 Agent 操作。 |
| AC-037-03 | 多接收方加速响应保留相关 receiver 及逐 receiver 状态；表达加速决定和可选加速资源准备结果；不包含普通基础网络准备状态。 |
| AC-037-04 | 网络资源准备成功不被表述为文件已上传 / 下载 / 传输完成；实际传输状态只有在有可信外部事实时才可引用。 |
| AC-037-05 | HTTP 2xx 与业务成功分离；业务等待 / 拒绝等可解释结果通过非空 Payload 返回。 |
| AC-037-06 | Host Artifact 与原 HTTP/2 stream / Delivery 精确关联；并发请求不串线；Plugin 不解析或修改响应 bytes。 |
| AC-037-07 | 不暴露 SUPI / IMSI、Callable ID、Provider Binding、内部 Artifact 引用；非法 / 空响应不伪装成功。 |
| AC-037-08 | 加速决定与接收决定分离；加速尚未决定、拒绝或准备失败时，响应不得暗示网站普通分块传输因此停止。 |
| AC-037-09 | 不定义或重复返回网站计算的文件大小、预计耗时、普通传输速率、上传进度或分块状态。 |
| AC-037-10 | 不把 Agent 未发送的邀请 / 加速询问描述为已送达；通知由外部既有机制负责。 |

## 8. 设计交付物

- UE 响应 Payload Profile 与版本化 Schema；
- Host business result → UE response 的映射表；
- 唯一 Intent + 五种 Operation 的业务结果映射；
- 五种 Operation 的 Agent 处理结果 Golden fixtures；
- 多 receiver 加速同意 / 拒绝 / 未回复、加速资源部分准备 / UNKNOWN 的 Golden fixtures；
- 网站业务状态不进入 Agent 响应的负向 fixtures；
- 隐私字段白名单 / 黑名单；
- Artifact / Delivery / HTTP stream 的关联和错误路径测试。

## 9. 实施与留痕门禁

本 SR 只追踪 Next 中央设计。设计 READY 后才创建 ca-agent-next 实施 Issue。SR-033 Plugin 模块 PASS 不等于 SR-037 响应语义或系统 E2E PASS。

## 修订记录

| 日期 | 版本 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 从 IR-010 / F10 拆出 UE 响应语义与 Payload 契约 SR | 将业务响应内容与 Plugin 原始字节传输分离 | IR-010；SR-033/034/036；PR #170 |
| 2026-11-30 | 0.2.0 | 将响应契约扩展为三种 Intent 家族及逐接收方接受 / 加速决定、基础 / 可选加速网络状态；明确普通传输不等待加速，预计耗时需可追溯且非 SLA | 对齐首期并行交互和可选加速业务语义 | Issue #174；SR-034/035/036；F10；PR #170 |
| 2026-11-30 | 0.3.0 | 将响应边界收缩为 Agent 实际处理的 Intent 结果和明确同意后的加速网络资源状态；移除基础网络准备、文件大小 / 预计耗时和普通传输状态 | 网站负责上传、文件大小 / 耗时、弹窗和普通分块传输；Agent 只负责加速网络准备 | Issue #174；F10；SR-034/035/036；PR #170 |
| 2026-11-30 | 0.3.1 | 明确 Agent 响应不表达网站上传 / 协同启动；仅覆盖 Agent 实际处理的 Intent 和加速网络结果 | 撤回网站上传启动属于 Agent transfer.start 的旧表达 | Issue #174；SR-034/035/036；F10；PR #170 |

| 2026-11-30 | 0.3.2 | GPT-6.2（ChatGPT） | §1～§3、AC、修订记录 | 将响应语义从三种 Intent 家族改为唯一 file_transfer Intent 下的五种 Operation | 与 SR-034 / SR-035 的 Intent 归一化和 Operation 枚举保持一致 | IR-010；F10；SR-034/035/036；PR #170 |

| 2026-11-30 | 0.3.3 | GPT-6.2（ChatGPT） | §1.1、修订记录 | 明确 Skill Result 直接回复原调用 Request；外部 UE Response 仍由 Host 依据 F05 一次履约，不将 IntentDraft 当成 UE Payload | 避免新增通道与重复 Delivery；结果返回不替代权威网络 Outcome | IR-010；F01/F04/F10；SR-034/035；PR #170 |

| 2026-11-30 | 0.3.4 | GPT-6.2（ChatGPT） | §1.1、修订记录 | 改为 Intent、Business、可选 SR-036 三次 Host 顺序 Skill Result 直接返回 Host；不恢复已结束的业务 Skill，唯一 F05 响应义务 | 与 CA-SL 1.6.0 不支持嵌套 Skill Call 保持一致 | IR-010；F01/F02/F10；SR-034/035/036；PR #170 |
