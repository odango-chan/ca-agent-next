# SR-037：UE 响应语义与 Payload 契约

> 文档类型：软件需求（SR）  
> SR 版本：0.4.0  
> 状态：DRAFT（中央设计待独立评审；响应 Payload Schema / Profile / 映射 / fixtures 已冻结；未授权实施）  
> 上游需求：[IR-010](../IR/IR%20总登记册.md#ir-010)  
> 功能归属：F10.05 UE 响应语义与交付  
> 设计中心 / 目标实施仓：odango-chan/ca-agent-next（F04 Host / F05 Artifact / Delivery）  
> 设计依据：[F10 UE 意图交互与处理设计说明书](../设计说明书/F10-UE意图交互/UE意图交互与处理设计说明书.md) §3、§8～§11；F05 Context / Artifact、F04 Runtime  
> 关联 SR：SR-033（原始响应传输）、SR-034（意图错误）、SR-036（明确同意后的可选加速网络资源准备结果）  
> 修订日期：2026-12-01  
> 全局评审范围：继承根目录 Agent.md 的 review_scope。  
> 本文局部非目标：AMF 私有协议实现、文件下载通知、Gateway 应用消息和通用消息总线。

## 1. 目标

定义 Agent Next 对唯一 Intent file_transfer 及五种 Operation（start、accept、reject、accelerate_accept、accelerate_reject）的业务结果语义、响应 Payload Schema / Profile 和 Artifact 交付约定。网站负责文件选择、大小 / 预计耗时计算、上传、接收方弹窗、接受后的普通分块传输和加速询问；Agent 响应只表达自己实际处理的 Operation 结果，以及接收方明确同意后的可选加速网络资源准备状态。

**SR-037 不定义网站的文件上传 / 普通传输状态，也不定义基础网络准备结果。** 网络资源准备成功不得被表述为文件已上传、已下载、已传输完成或实际速率已经提升；Agent 只能报告权威证据能够证明的加速资源状态。

### 1.1 Skill Result 与 UE 最终响应分离

首期三个普通 Skill Request（Intent、Business、条件满足时 SR-036）都由 Host 顺序发起，每个 Skill Result 直接返回调用它的 Host。Intent Skill 的未经信任 IntentDraft 只供 Host 校验、生成 ProducedGoal；业务 Skill 正常结束时可返回带权威 READ 来源的业务结果，Host 校验其 Result 后才决定是否再发起 SR-036。SR-036 作为独立后继，其 Result 返回 Host，不交给或恢复已结束的业务 Skill。只有根 Host 根据本 SR 的响应 Profile 形成最终非空 Response Artifact，沿原 Request 的 F05 response obligation / Delivery 交付**一次**，不建立额外外部 Event/Run/Result 通道。

Skill Result 的直接返回不等于网络 Mutation COMMITTED。加速状态仍以权威 Observation / Receipt 为准；调用失败、取消、超时通过原 Request 的错误路径传播，最终由 Host 映射到外部响应。

## 2. 响应业务结果

设计需区分以下业务结果类别；最终枚举和字段名应与 Host / Skill 现有结果契约一致，不得复制第二套 Runtime outcome：

- **start**：表达发送意图已理解 / 需要澄清 / 不支持；不得表述为网站上传已启动。文件选择、文件大小计算和上传启动由网站完成。
- **accept / reject**：表达对应操作已理解 / 需要澄清 / 不支持；网站是接受 / 拒绝状态和普通传输启动的权威管理方，Agent 不代替网站执行网站动作。
- **accelerate_accept / accelerate_reject**：表达接收方明确同意 / 拒绝、授权关联无效、加速资源准备中、经权威 Observation 验证生效、准备失败或结果 UNKNOWN。
- **逐接收方加速状态**：保留每个接收方的加速决定、加速资源准备状态和未完成原因；不能用一个全局布尔值代替。
- **澄清 / 不支持 / 拒绝 / 技术失败**：身份不存在或歧义、缺少必要信息、当前 UE 不是该网站传输请求的合法接收方、加速同意无效 / 过期、当前没有已准入 Skill 支持该意图、Skill / Runtime 失败、网络状态或 Mutation 结果 UNKNOWN。
- **明确排除的结果**：文件大小、预计耗时、上传进度、普通传输速率、分块完成度、网站弹窗是否送达和文件传输完成状态均由网站负责，不进入 Agent 响应契约。

Predicate PASS / FAIL / UNKNOWN、Runtime terminal status 与面向 UE 的业务聚合结果是不同层次。不得用一个 PASS 或 HTTP 2xx 表达所有层次。

## 3. Payload Profile 与内容契约（冻结）

### 3.1 编码与媒体类型

- 唯一编码：UTF-8（无 BOM），RFC 8259 JSON；非 ASCII 字符直接输出，不使用 `\u` 转义；对象键顺序按 Schema 字段顺序；不添加无意义空白或尾随换行。
- 唯一媒体类型：`application/vnd.ca-agent.ue-intent-response.v1+json`。Host 在 F05 outbound descriptor 和 HTTP `Content-Type` 中使用同一值；SR-033 该 slot 的 mediaType 与本值一致。
- 唯一 Schema：`docs/SR/schemas/ue-intent-response-v1.schema.json`（JSON Schema Draft 2020-12，`$id=urn:ca-agent-next:ue-intent-response:v1`）。`schemaVersion` 固定 `"1.0"`；任何字段或枚举变更必须升 media type 版本与 `$id`，不得在同一 v1 内静默扩展。
- 大小上限：响应 Artifact `byteLength` 必须 `>0` 且 `<65536`；建议 `<=1500` 以降低 AMF DL 分片。0 字节不是合法响应。
- 不得在 Payload 内放 Base64、二进制分片、HTML 或站点私有的上传 / 传输状态。

### 3.2 顶层字段

| 字段 | 必填 | 约束 | 含义 |
|---|---|---|---|
| `schemaVersion` | 是 | const `"1.0"` | 响应版本 |
| `intent` | 是 | const `"file_transfer"` | 唯一业务 Intent |
| `operation` | 是 | `start` / `accept` / `reject` / `accelerate_accept` / `accelerate_reject` | 本响应对应的 Operation |
| `outcome` | 是 | 见 §3.3 | Agent 实际处理结果 |
| `message` | 否 | 1～512 字符 | 面向 UE 的短文本；不得含 SUPI / IMSI、Callable ID、Provider Binding、内部 Artifact 引用 |
| `reasonCode` | 条件必填 | 见 §3.5 | `needs_clarification` / `unsupported` / `not_authorized` / `acceleration_failed` / `unknown` 时必须给出 |
| `transferRef` | 否 | `^xfer_[A-Za-z0-9_-]{8,64}$` | Host 生成的 opaque 传输引用；不得是 SUPI / IMSI / 网站路径 / 内容摘要 |
| `receivers` | 条件必填 | 1～32 项 | 仅 `accelerate_accept` / `accelerate_reject` 必填；每项见 §3.4 |
| `nextAction` | 否 | `retry` / `choose_recipient` / `open_website` / `wait` / `none` | 可选用户下一步提示，不代表网站已执行该动作 |

顶层 `additionalProperties:false`；出现 `supi`、`imsi`、`runId`、`skillId`、`artifactRef`、`deliveryId`、`responseChannelId` 等 Host 内部字段即非法。

### 3.3 五种 Operation 的结果映射

| Operation | 允许的 `outcome` | 必填附加字段 | 业务语义 |
|---|---|---|---|
| `start` | `understood` / `needs_clarification` / `unsupported` / `unknown` | `reasonCode`（除 `understood`） | 发送意图已理解 / 需澄清 / 当前无 Skill 支持；**不表示网站上传已启动** |
| `accept` | `understood` / `needs_clarification` / `unsupported` / `unknown` | `reasonCode`（除 `understood`） | 接受操作已理解 / 需澄清 / 不支持；网站是接受状态权威，Agent 不代替网站执行 |
| `reject` | `understood` / `needs_clarification` / `unsupported` / `unknown` | `reasonCode`（除 `understood`） | 拒绝操作已理解 / 需澄清 / 不支持；不表示网站传输已被 Agent 停止 |
| `accelerate_accept` | `acceleration_preparing` / `acceleration_active` / `acceleration_failed` / `not_authorized` / `unsupported` / `unknown` | `receivers` 必填；`reasonCode` 按 §3.5 | 接收方明确同意后的加速资源准备状态；只有权威 Observation / Receipt 支持时才可报 `acceleration_active` |
| `accelerate_reject` | `understood` / `needs_clarification` / `unsupported` / `unknown` | `receivers` 必填；`reasonCode` 按 §3.5 | 明确拒绝加速；不触发 SR-036，不暗示网站普通传输停止 |

所有 schema-valid 业务结果（包括 `unsupported` / `not_authorized` / `acceleration_failed` / `unknown`）都由 Host 以 HTTP **200** 交付，业务失败不映射为 HTTP 4xx / 5xx；HTTP 4xx / 5xx 只用于传输或协议层失败且不携带本 Payload。这样 HTTP 状态与业务结果严格分离。

### 3.4 receiver 级加速结果

`receivers[]` 每项固定：

| 字段 | 约束 | 含义 |
|---|---|---|
| `receiverRef` | `^rcv_[A-Za-z0-9_-]{8,64}$` | Host 生成的 opaque receiver 引用；禁止 SUPI / IMSI / 电话号 / 邮箱 |
| `acceleration.decision` | `requested` / `accepted` / `declined` / `not_applicable` / `unknown` | 该 receiver 对加速的明确决定 |
| `acceleration.preparation` | `not_started` / `preparing` / `active` / `failed` / `unknown` | 该 receiver 的加速资源准备状态 |
| `acceleration.reasonCode` | `ACCELERATION_NOT_CONSENTED` / `NETWORK_PREPARATION_FAILED` / `AUTHORITY_UNAVAILABLE` / `RESULT_UNKNOWN` | 未完成原因 |

约束：`accelerate_accept` 时必须至少一个 receiver，且不能以单一全局布尔值代替逐 receiver 结果；`accelerate_reject` 时 receiver 的 `decision` 必须为 `declined`。`preparation=active` 只允许在有权威 Observation / Receipt 时出现；`decision` 只表达同意状态，不表达网站普通传输是否继续。

### 3.5 reasonCode 使用边界

`RECIPIENT_UNRESOLVED` / `RECIPIENT_AMBIGUOUS` / `RECIPIENT_NOT_FOUND` / `MISSING_REQUIRED_INFO` 用于澄清；`OPERATION_NOT_SUPPORTED` 用于无 Skill；`ACTOR_NOT_RECIPIENT` / `TRANSFER_NOT_FOUND` / `TRANSFER_NOT_ACCEPTED` / `TRANSFER_EXPIRED` / `ACCELERATION_NOT_CONSENTED` 用于权威 READ 拒绝；`ACCELERATION_ALREADY_ACTIVE` / `NETWORK_PREPARATION_FAILED` 用于加速准备；`AUTHORITY_UNAVAILABLE` / `RESULT_UNKNOWN` 用于无法确证。reasonCode 是 UE 呈现分类，不是第二套 Runtime outcome。

## 4. Host Result → UE Response 映射

Host 是唯一映射者。映射输入为：canonical ProducedGoal、经来源校验的 Skill Result、Runtime 终态与权威 Observation / Receipt；映射输出为本 SR Schema 的 Payload 字节。Plugin 只传输字节，不解析、不重新映射。

| Host / 业务来源 | `outcome` | `reasonCode` | 说明 |
|---|---|---|---|
| IntentDraft 已理解且业务 Skill 正常完成（start / accept / reject） | `understood` | 无 | 仅表示 Agent 理解并处理，不表示网站动作完成 |
| 实体 mention 无匹配 / 多匹配 | `needs_clarification` | `RECIPIENT_UNRESOLVED` / `RECIPIENT_AMBIGUOUS` / `RECIPIENT_NOT_FOUND` | 由业务 Skill 的权威 READ 结果驱动 |
| 缺少必要字段或上下文 | `needs_clarification` | `MISSING_REQUIRED_INFO` | 不得由模型自行补全 |
| 无已准入 Skill 支持该 Intent / Operation | `unsupported` | `OPERATION_NOT_SUPPORTED` | 不生成 ProducedGoal 后续成功语义 |
| 权威 READ 证明当前 actor 非接收方 / 请求不存在 / 未接受 / 过期（仅 accelerate_accept） | `not_authorized` | `ACTOR_NOT_RECIPIENT` / `TRANSFER_NOT_FOUND` / `TRANSFER_NOT_ACCEPTED` / `TRANSFER_EXPIRED` / `ACCELERATION_NOT_CONSENTED` | 不发起 SR-036，不执行 Mutation |
| SR-036 已受理但尚未生效 | `acceleration_preparing` | 无 | receiver `preparation=preparing` |
| 权威 Observation / Receipt 证明生效 | `acceleration_active` | 无 | receiver `preparation=active`；不得表述为文件已传输完成 |
| SR-036 明确失败 | `acceleration_failed` | `NETWORK_PREPARATION_FAILED` | receiver `preparation=failed`；网站普通传输继续 |
| 权威来源不可用 / 超时 / 结果不可确证 | `unknown` | `AUTHORITY_UNAVAILABLE` / `RESULT_UNKNOWN` | 不得伪装成功，不得重放 Mutation |
| Skill Result 缺少可信来源、Schema 不符或字段越界 | `unknown` | `RESULT_UNKNOWN` | Host 拒绝该 Result，不采用模型自报业务事实 |

映射规则：

- Host 为每次外部 Request 只生成 **一个** 非空 Response Artifact，并通过 F05 response obligation / Delivery 一次交付；不新增第二套 Result 通道。
- HTTP 状态固定为 200（§3.3）；只有传输失败才使用 4xx / 5xx 且不生成业务 Payload。
- `receiverRef` / `transferRef` 由 Host 生成并只用于本次响应关联，不得由 Plugin、模型或 Skill 自报。
- 同一 SUPI 的并发请求各自生成独立 Payload 与 Artifact，不得串线；Payload 不暴露 SUPI。
- Plugin 只按 SR-033 透传非空原始字节，不解析或重新编码业务响应。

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
| AC-037-01 | 已冻结版本化响应 Schema `docs/SR/schemas/ue-intent-response-v1.schema.json`（Draft 2020-12）、UTF-8 JSON 编码与唯一媒体类型 `application/vnd.ca-agent.ue-intent-response.v1+json`；Schema 通过 Draft 2020-12 meta-schema 校验。 |
| AC-037-02 | 唯一 `file_transfer` 下五种 Operation 均有明确允许 outcome 与必填字段（§3.3）；不得接受 `send` / `acceleration_accept` 等旧别名，不得表达网站上传启动。 |
| AC-037-03 | `accelerate_accept` / `accelerate_reject` 的 `receivers[]` 保留逐 receiver 加速决定与准备状态；不以单一全局布尔值代替；`preparation=active` 仅在权威 Observation / Receipt 下出现。 |
| AC-037-04 | HTTP 200 与业务结果分离：所有 schema-valid 业务结果（含 unsupported / not_authorized / acceleration_failed / unknown）以 200 + 非空 Payload 交付；4xx / 5xx 只用于传输失败且不携带业务 Payload。 |
| AC-037-05 | Host 按 §4 映射表把 canonical ProducedGoal、可信 Skill Result、Runtime 终态与权威 Observation 映射为 Payload；Skill Result 缺来源或不符 Schema 时输出 `unknown`，不得采用模型自报业务事实。 |
| AC-037-06 | `docs/SR/fixtures/ue-intent-response-v1.fixtures.json` 的 10 个正例全部通过 Schema，10 个反例全部被拒绝；正反例覆盖五种 Operation、receiver 级加速、reasonCode、隐私与旧别名。 |
| AC-037-07 | Payload 不暴露 SUPI / IMSI、Callable ID、Provider Binding、内部 Artifact 引用；`receiverRef` / `transferRef` 为 Host 生成的 opaque 值；并发请求不串线，空 / 非法 / 超限响应不伪装成功。 |
| AC-037-08 | 加速决定与接收决定分离；加速未决定、拒绝或准备失败时，响应不得暗示网站普通分块传输因此停止；文件大小、预计耗时、上传进度、普通传输速率与分块状态不进入 Agent 响应。 |
| AC-037-09 | Plugin 只按 SR-033 原样传输非空字节，不解析、不重新编码、不按 HTTP 状态推断业务结果；媒体类型来自 Host descriptor。 |
| AC-037-10 | Host 拒绝网站状态 / 模型自报事实直接充当 UE 业务结果；权威 READ 不可用或结果不确证时输出 `unknown`，不重放 Mutation、不伪造成功。 |

## 8. 设计交付物（本 PR 已交付）

- 版本化响应 Schema：[ue-intent-response-v1.schema.json](schemas/ue-intent-response-v1.schema.json)；
- Payload Profile、UTF-8 编码与媒体类型：本文件 §3.1；
- Host business result → UE response 映射表：本文件 §4；
- 唯一 Intent + 五种 Operation 的业务结果映射：本文件 §3.3；
- receiver 级加速结果：本文件 §3.4；
- 正反向 Golden fixtures：[ue-intent-response-v1.fixtures.json](fixtures/ue-intent-response-v1.fixtures.json)（10 正 / 10 反）；
- 隐私字段白名单 / 黑名单与 Artifact / Delivery / HTTP stream 关联：本文件 §3、§4 与 SR-033 §5。

## 9. 实施与留痕门禁

本 SR 只追踪 Next 中央设计。设计 READY 后才创建 ca-agent-next 实施 Issue。SR-033 Plugin 模块 PASS 不等于 SR-037 响应语义或系统 E2E PASS。

## 修订记录

| 日期 | 版本 | 作者 / 评审 | 章节 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 未记录 | §1～§8 | 从 IR-010 / F10 拆出 UE 响应语义与 Payload 契约 SR | 将业务响应内容与 Plugin 原始字节传输分离 | IR-010；SR-033/034/036；PR #170 |
| 2026-11-30 | 0.2.0 | 未记录 | §1～§3、AC | 将响应契约扩展为三种 Intent 家族及逐接收方接受 / 加速决定、基础 / 可选加速网络状态；明确普通传输不等待加速，预计耗时需可追溯且非 SLA | 对齐首期并行交互和可选加速业务语义 | Issue #174；SR-034/035/036；F10；PR #170 |
| 2026-11-30 | 0.3.0 | 未记录 | §1～§3、AC | 将响应边界收缩为 Agent 实际处理的 Intent 结果和明确同意后的加速网络资源状态；移除基础网络准备、文件大小 / 预计耗时和普通传输状态 | 网站负责上传、文件大小 / 耗时、弹窗和普通分块传输；Agent 只负责加速网络准备 | Issue #174；F10；SR-034/035/036；PR #170 |
| 2026-11-30 | 0.3.1 | 未记录 | §1、修订记录 | 明确 Agent 响应不表达网站上传 / 协同启动；仅覆盖 Agent 实际处理的 Intent 和加速网络结果 | 撤回网站上传启动属于 Agent 的历史表达 | Issue #174；SR-034/035/036；F10；PR #170 |
| 2026-11-30 | 0.3.2 | GPT-6.2（ChatGPT） | §1～§3、AC、修订记录 | 将响应语义从三种 Intent 家族改为唯一 file_transfer Intent 下的五种 Operation | 与 SR-034 / SR-035 的 Intent 归一化和 Operation 枚举保持一致 | IR-010；F10；SR-034/035/036；PR #170 |
| 2026-11-30 | 0.3.3 | GPT-6.2（ChatGPT） | §1.1、修订记录 | 明确 Skill Result 直接回复原调用 Request；外部 UE Response 仍由 Host 依据 F05 一次履约，不将 IntentDraft 当成 UE Payload | 避免新增通道与重复 Delivery；结果返回不替代权威网络 Outcome | IR-010；F01/F04/F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.3.4 | GPT-6.2（ChatGPT） | §1.1、修订记录 | 改为 Intent、Business、可选 SR-036 三次 Host 顺序 Skill Result 直接返回 Host；不恢复已结束的业务 Skill，唯一 F05 响应义务 | 与 CA-SL 1.6.0 不支持嵌套 Skill Call 保持一致 | IR-010；F01/F02/F10；SR-034/035/036；PR #170 |
| 2026-12-01 | 0.4.0 | DeepSeek Harness（lead） | 文档头、§3～§4、§7～§8、修订记录 | 交付版本化 UE Response Schema、UTF-8 JSON Profile 与媒体类型、五种 Operation outcome 映射、receiver 级加速结果、Host Result → UE Response 映射、10 正 / 10 反 fixtures；统一 revision 表为 7 列 | 关闭独立复评 P1-08：原设计只有语义文字和 AC，未交付可实施响应契约 | IR-010；F10；SR-033/034/036；Review #6128570142；PR #170 |
