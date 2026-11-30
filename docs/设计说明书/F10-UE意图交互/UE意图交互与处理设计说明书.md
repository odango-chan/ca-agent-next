# UE 意图交互与处理设计说明书

> 文档类型：业务功能设计说明书  
> 文档版本：0.1.0  
> 状态：DRAFT（中央设计待独立评审；目标仓实施未开始）  
> 功能归属：F10 — UE 意图交互与处理  
> 上游需求：[IR-010](../../IR/IR%20总登记册.md#ir-010)  
> 系统需求：[SR-033](../../SR/SR-033-AMF自定义IntentHandlerIngressPlugin.md)  
> 目标实现仓：\`odango-chan/ca-ngc-plugin\`（计划仓，尚未创建/实施）  
> 关联设计：F02 Skill 管理与选择、F03 Plugin 平台、F04 Runtime、F05 Context 与 Artifact、F06 业务接入与集成、F03.05 Tool Interface / Provider  
> 修订日期：2026-11-30  
> 全局评审范围：继承根目录 Agent.md 的 review_scope。  
> 本文局部非目标：通用 UE/NAS 协议栈、完整 3GPP Handler 框架、生产级 SLA/HA/安全认证。

## 1. 功能目标

支持 UE 将意图消息通过 AMF 转交给 CA Agent。CA Agent 接收 UE 身份与意图载荷，交由 Host 选择并执行相应 Skill / Procedure；Skill 负责解释意图并完成业务处理；必要时通过现有 Tool Interface / Provider 调用 OpenAMSM 等下游能力；处理结果再经原 HTTP 请求响应路径返回 AMF，由 AMF 封装为 DL Cooperation AP Container 返回 UE。

这是一项新的 UE-facing 业务交互能力，不是 OpenAMSM SBI 的另一种协议入口。AMF 是 UE 与 Agent 之间的消息转发节点，不负责意图理解、Skill 选择或业务决策。

## 2. 功能分解

\`\`\`text
F10 UE 意图交互与处理
├── F10.01 UE 意图接入
│   └── 修改版 Open5GS AMF → POST /intent/supi/{supi} → ca-ngc-plugin
├── F10.02 UE 意图解释与业务处理
│   └── Agent Next Host → Skill Resolver → Skill / Procedure
└── F10.03 UE 响应交付
    └── Skill Result → Host Delivery → ca-ngc-plugin → AMF → UE
\`\`\`

F10 复用既有 F02/F03/F04/F05/F03.05/F06 能力，不新增 Agent Core、Plugin Manager、Runtime、Skill Resolver、ArtifactStore 或 Tool Provider。

## 3. 端到端交互

1. UE 通过 UL Cooperation AP Container 携带意图载荷。
2. 修改版 Open5GS AMF 完成 UL 分片重组，并在 Intent Container type 高字节为 \`0x01\` 时调用配置的 IntentHandler。
3. AMF 以 HTTP/2 cleartext prior-knowledge（h2c）向 Agent 的唯一入口发送 POST；SUPI 位于 URL path，请求体是原始二进制 payload。
4. \`ca-ngc-plugin\` 接收请求，按 HTTP/2 stream 建立独立的短期响应关联，并将原始 payload 通过 Host-owned staging / ArtifactStore 交给 Host。
5. Host 校验 Event、执行既有 Skill Resolver 选择和 Run 生命周期；Plugin 不指定 Skill ID、不创建 Run。
6. 被选中的 Skill / Procedure 按自身声明的契约解释意图载荷并执行后续业务逻辑。若业务需要 OpenAMSM 操作，则调用现有公开 Callable / Provider；不需要 OpenAMSM 的意图不应被强制绑定到 OpenAMSM。
7. Skill 产生二进制响应 Artifact，Host 通过现有 Delivery obligation 返回给本次 Plugin 响应通道。
8. Plugin 读取本次 Delivery 的输出 Artifact，以 application/octet-stream 原始字节响应 AMF；AMF 将该 body 原样封装为 DL Cooperation AP Container payload 返回 UE。

## 4. 唯一入口与外部契约

首期仅实现：

\`POST /intent/supi/{supi}\`

| 项目 | 契约 |
|---|---|
| 外部对端 | \`ACore_Open5GS-open5gs_nzw\`，修改版 Open5GS 2.8.0 |
| 传输 | HTTP/2 cleartext prior-knowledge（h2c）；不是 HTTP/1.1 Upgrade |
| 方法 / 路径 | POST /intent/supi/{supi} |
| Content-Type | application/octet-stream |
| SUPI | URL path 参数；例如 imsi-001010000000001 |
| 请求体 | UL AP Container entry 的 payload 原始字节，不含 entry header |
| UL 分片 | AMF 已完成重组；每个 entry 各发送一次 POST |
| 响应 | HTTP 2xx 且 body 非空；body 原样作为 DL AP Container payload |
| SCP / 鉴权 / 重试 | 不经过 SCP；当前接口无鉴权、无重试 |
| 并发 | HTTP/2 多路复用；同一 SUPI 的不同请求必须独立关联 |
| 响应大小 | 必须小于 65536 字节；建议不超过 1500 字节以避免 AMF 自动 DL 分片 |

AMF 当前只在 UL Container type 高字节为 \`0x01\` 时调用该 IntentHandler。该分类已由 AMF 完成，Agent 不接收也不得虚构 \`type\`、\`pti\`、\`payload_id\`、\`flags\` 或 \`fragment_offset\`。

请求空 body 合法；响应空 body 不合法。204 No Content 不构成成功。AMF 只检查状态码和 body 是否非空，不解析错误 body。

## 5. Event 与二进制 Artifact 交接

首期规范化 Event 的候选固定标识：

- Event type：\`amf.intent-handler.request\`
- 入站 Artifact slot：\`amf.intent.payload\`
- 出站 Artifact slot：\`amf.intent.response\`
- 入站和出站 media type：\`application/octet-stream\`

Event payload 至少携带 SUPI 及经审查允许的必要元数据；原始 payload bytes 不嵌入 IPC JSON，不转为 Base64 字符串，不经过 UTF-8 解码或重编码。原始字节由 F05 Host-owned staging / ArtifactStore 管理。

每个 HTTP/2 stream 使用独立 Plugin-local \`responseChannelId\`。Host 管理 \`responseObligationId\`、Run 与 Artifact identity；Plugin 不生成、持有或持久化 Run ID、responseObligationId、artifactRef 或业务幂等身份。不得使用 SUPI 或 HTTP/2 stream ID 冒充跨请求幂等键。

## 6. 意图解释与 Skill 处理

- Host 负责 Event 校验、Skill 候选选择、Run 创建/续跑和执行模式；Plugin 只负责协议入口与响应交付。
- Skill / Procedure 负责业务意图解释、业务判断和后续动作。意图解释可以由 Skill 内部的确定性逻辑、已声明的脚本/Schema 或其允许的模型推理完成，但必须遵守该 Skill 的输入契约。
- 当前 AMF OpenAPI 只定义原始二进制 payload 传输，不定义 payload 内部编码、字段 Schema 或意图语义。**不得假设任意二进制 payload 可直接交给 LLM 阅读，也不得在 Plugin 中猜测或解码其业务含义。**具体 payload 格式、版本和 Skill-owned 解码/Schema 契约应由首个实际 UE Intent Skill 单独明确。
- Skill 的 Assurance / \`when\` 继续遵循 CA-SL 1.6.0：\`when\` 只位于 \`assurance/contract.yaml\`；Plugin 不负责选择条件或声明 \`when\`。
- 若同一意图业务需要 OpenAMSM，则经现有 ca-client-tools Provider / Owner Callable 调用；不得由 \`ca-ngc-plugin\` 直接访问 OpenAMSM，也不得复制 Provider、Codec 或 Owner 逻辑。

## 7. 响应与失败语义

成功必须同时满足：
1. Host 对应的 Skill Run 已产生有效输出；
2. 输出 Artifact 可由本次 Delivery 关联读取；
3. 输出为非空原始字节；
4. 长度小于 65536 字节；
5. Plugin 返回 HTTP 2xx 和 application/octet-stream body。

Host / Skill 失败、无输出、空输出、输出过大、Delivery 关联失败或协议错误均不得伪装成成功 ACK；Plugin 应返回非 2xx。AMF 会将连接失败、超时、非 2xx 或空响应映射为 UE 错误 DL AP Container。

## 8. 时延与超时口径

AMF 当前默认超时约 11 秒（message duration 10 秒 + 1 秒）。这是现有外部客户端行为，不是本功能首期的性能 SLA，也不是本轮优先优化目标。首期先实现正确的同步请求—响应和断连取消传播；不设计第二套 deadline manager，不以 11 秒为由提前引入复杂 Runtime 改造。若实际处理超过 AMF 等待窗口，AMF 可能先判失败；后续根据真实联调测量再决定是否调整 AMF 配置或优化处理时延。

## 9. 组件职责

| 组件 | 负责 | 不负责 |
|---|---|---|
| Open5GS AMF | UL 重组、SUPI path、h2c 请求、DL 容器封装 | 意图理解、Skill 选择、业务处理 |
| ca-ngc-plugin | 唯一 IntentHandler HTTP/2 入口、原始 bytes staging、stream-local response channel、Delivery 输出响应 | Skill 选择、Run、业务语义、OpenAMSM 直接调用 |
| Agent Next Host | Event 校验、Skill Resolver、Run、response obligation、ArtifactStore、Delivery | UE 私有协议业务分支 |
| Skill / Procedure | 意图解释、业务判断、调用所需 Callable、生成响应 Artifact | 复制 AMF HTTP Server 或 Plugin Manager |
| ca-client-tools Provider / Owner | Skill 所需的既有 OpenAMSM 等后端操作及其权威结果 | 接收 AMF Ingress |
| ca-openamsm-plugin | 既有 OpenAMSM 提供的 3GPP SBI ingress / Delivery | 作为 ca-ngc-plugin 的下游或互调对象 |

## 10. 首期范围与非目标

首期仅包括 \`POST /intent/supi/{supi}\`。明确不实现：

- DialogHandler、ServiceHandler、LogCollector 或其他路由；
- 通用 AMF Handler 框架或任意 SBI 网关；
- AMF 源码修改、AMF 配置管理、SCP；
- HTTP/1.1 Upgrade、TLS、OAuth、Authorization、自动重试；
- NAS/NGAP 完整解码、通用 Codec 或在 Plugin 内解析意图业务语义；
- 第二套 Plugin Manager、Event/Delivery Manager、Runtime、Skill Resolver、ArtifactStore；
- 新建或复制 OpenAMSM Plugin / Provider / Owner；
- 生产级 HA、服务发现、SLA、安全认证和完整 DFX。

## 11. 待后续明确的 Skill 输入

AMF 接口契约没有定义意图 payload 的内部格式。开始首个业务 Skill 的真实意图处理前，需要从 UE 侧协议/实现明确：
- payload 的实际编码与版本；
- 意图字段/语义及其 Schema；
- Skill 如何读取原始 Artifact、如何进行必要的解码；
- Skill 选择条件与响应 payload 格式。

这些是 F10.02 的业务输入，不应被误塞进 F10.01 的 HTTP Plugin。它们不阻止先完成 Plugin 的协议接入模块设计，但会限制端到端业务验收的范围。

## 12. 验收边界

- Plugin 模块验收：协议、原始字节保真、Event/Artifact 映射、HTTP/2 并发、响应 Delivery、错误处理。
- Skill 模块验收：以明确的 payload Schema / decoder fixture 验证意图解释、业务操作和非空二进制结果。
- 系统端到端验收：真实 UE / 修改版 Open5GS AMF → ca-ngc-plugin → Next Host → Skill →（按业务需要）OpenAMSM Callable → AMF → UE。
- 不得以 Mock AMF 或 test Host 模块 PASS 替代真实 AMF 系统 E2E；模块 PASS、Skill PASS 和系统 E2E 分开记录。

## 修订记录

| 日期 | 版本 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 新增 UE 意图交互功能设计，明确 AMF 仅转发、ca-ngc-plugin 单入口、Host/Skill 处理、可选 OpenAMSM 下游调用和二进制响应闭环 | 将 UE 意图作为独立业务功能登记，而不是 OpenAMSM SBI 的子场景 | IR-010；F10；SR-033；Next #168 |
