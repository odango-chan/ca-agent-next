# SR-037：UE 响应语义与 Payload 契约

> 文档类型：软件需求（SR）  
> SR 版本：0.2.0  
> 状态：DRAFT（待专项设计与独立评审；未授权实施）  
> 上游需求：[IR-010](../IR/IR%20总登记册.md#ir-010)  
> 功能归属：F10.05 UE 响应语义与交付  
> 设计中心 / 目标实施仓：odango-chan/ca-agent-next（F04 Host / F05 Artifact / Delivery）  
> 设计依据：[F10 UE 意图交互与处理设计说明书](../设计说明书/F10-UE意图交互/UE意图交互与处理设计说明书.md) §3、§8～§11；F05 Context / Artifact、F04 Runtime  
> 关联 SR：SR-033（原始响应传输）、SR-034（意图错误）、SR-036（网络资源准备结果）  
> 修订日期：2026-11-30  
> 全局评审范围：继承根目录 Agent.md 的 review_scope。  
> 本文局部非目标：AMF 私有协议实现、文件下载通知、Gateway 应用消息和通用消息总线。

## 1. 目标

定义 Agent Next 对三种 Intent（我要传、我接受、我要加速）的业务结果语义、响应 Payload Schema / Profile 和 Artifact 交付约定。响应要分别表达传输请求 / 协同启动结果、逐接收方接受决定、逐接收方加速决定，以及基础网络 / 可选加速网络准备状态。

首期响应只表达 Agent 已处理的业务决定和网络侧结果；不得把网络准备成功宣称为文件已上传、已下载或已完成传输。实际文件传输状态只可引用可信外部系统事实，不能由 Agent 推断。

## 2. 响应业务结果

设计需区分以下业务结果类别；最终枚举和字段名应与 Host / Skill 现有结果契约一致，不得复制第二套 Runtime outcome：

- **“我要传”**：请求已记录、请求参数需要澄清、请求不支持、发起者无权启动、协同流程已启动或启动条件尚未满足。
- **“我接受”**：当前接收方已接受、已拒绝、不是该传输请求的合法接收方、请求已过期或请求引用无法确认。
- **“我要加速”**：当前接收方已同意、已拒绝、尚未决定 / 已过期、加速网络准备中、已验证生效、准备失败或结果未确定。
- **基础网络准备**：无需额外准备且现有路径满足要求、准备中、全部准备、部分接收方准备、等待 Registration 等外部前置条件、失败或 UNKNOWN。
- **逐接收方聚合**：保留完整 receiver 集合，分别表达接受决定、加速决定、基础网络状态和加速网络状态；不能用一个全局布尔值代替。
- **预计耗时**：如有估算，必须标明文件大小来源、网络速率 / 状态依据、计算时间和假设；估算不是 SLA，也不是实际传输完成时间。
- **澄清 / 不支持 / 拒绝 / 技术失败**：身份不存在或歧义、缺少必要信息、调用方无权执行该操作、当前没有已准入 Skill 支持该意图、Skill / Runtime 失败、网络状态或 Mutation 结果 UNKNOWN。

Predicate PASS / FAIL / UNKNOWN、Runtime terminal status 与面向 UE 的业务聚合结果是不同层次。不得用一个 PASS 或 HTTP 2xx 表达所有层次。

## 3. Payload Profile 与内容契约

SR-037 必须冻结一个独立于请求 Profile 的响应契约，至少明确：

- 响应编码与媒体类型；
- 版本标识与 Schema；
- 业务结果类别、可选 message / explanation；
- receiver 级结果和未完成原因（如适用）；
- Intent 家族 / 操作及对应业务决定；
- 每个 receiver 的接受状态、加速决定、基础网络准备状态和可选加速准备状态；
- 预计耗时及其可信来源、计算时间和适用假设（如提供）；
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
| AC-037-02 | 响应覆盖三种 Intent 家族及其操作，分别表达请求 / 协同启动、接收决定、加速决定和网络准备结果。 |
| AC-037-03 | 多接收方响应保留完整请求集合和逐 receiver 状态；分别表达接受决定、加速决定、基础网络准备和可选加速准备；部分进展不被表述为整个 Goal 完成。 |
| AC-037-04 | 网络资源准备成功不被表述为文件已上传 / 下载 / 传输完成；实际传输状态只有在有可信外部事实时才可引用。 |
| AC-037-05 | HTTP 2xx 与业务成功分离；业务等待 / 拒绝等可解释结果通过非空 Payload 返回。 |
| AC-037-06 | Host Artifact 与原 HTTP/2 stream / Delivery 精确关联；并发请求不串线；Plugin 不解析或修改响应 bytes。 |
| AC-037-07 | 不暴露 SUPI / IMSI、Callable ID、Provider Binding、内部 Artifact 引用；非法 / 空响应不伪装成功。 |
| AC-037-08 | 加速决定与接收决定分离；加速尚未决定、拒绝或准备失败时，响应不得暗示普通传输因此停止。 |
| AC-037-09 | 预计耗时携带可信文件大小 / 网络事实来源、计算时间和假设；不得将估算表达为 SLA 或实际传输状态。 |
| AC-037-10 | 不把 Agent 未发送的邀请 / 加速询问描述为已送达；通知由外部既有机制负责。 |

## 8. 设计交付物

- UE 响应 Payload Profile 与版本化 Schema；
- Host business result → UE response 的映射表；
- 三种 Intent 家族及各操作的业务结果映射；
- 多 receiver 接受 / 拒绝、加速同意 / 拒绝 / 未回复、基础网络 / 加速网络部分状态的 Golden fixtures；
- 预计耗时来源、时间戳和非 SLA 表达规则；
- 隐私字段白名单 / 黑名单；
- Artifact / Delivery / HTTP stream 的关联和错误路径测试。

## 9. 实施与留痕门禁

本 SR 只追踪 Next 中央设计。设计 READY 后才创建 ca-agent-next 实施 Issue。SR-033 Plugin 模块 PASS 不等于 SR-037 响应语义或系统 E2E PASS。

## 修订记录

| 日期 | 版本 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 从 IR-010 / F10 拆出 UE 响应语义与 Payload 契约 SR | 将业务响应内容与 Plugin 原始字节传输分离 | IR-010；SR-033/034/036；PR #170 |
| 2026-11-30 | 0.2.0 | 将响应契约扩展为三种 Intent 家族及逐接收方接受 / 加速决定、基础 / 可选加速网络状态；明确普通传输不等待加速，预计耗时需可追溯且非 SLA | 对齐首期并行交互和可选加速业务语义 | Issue #174；SR-034/035/036；F10；PR #170 |
