# SR-033：AMF 自定义 IntentHandler Ingress Plugin

> 文档类型：软件需求（SR）  
> SR 版本：0.1.1
> 状态：DRAFT（中央设计待独立评审；目标仓实施未授权、未开始）  
> 上游需求：[IR-010](../IR/IR%20总登记册.md#ir-010)  
> 功能归属：F10.01 UE 意图接入、F10.03 UE 响应交付  
> 设计中心：\`odango-chan/ca-agent-next\`  
> 目标实施仓：\`odango-chan/ca-ngc-plugin\`（计划仓，尚未创建/实施）  
> 设计依据：[F10 UE 意图交互与处理设计说明书](../设计说明书/F10-UE意图交互/UE意图交互与处理设计说明书.md)、F03/F05/F06、Plugin IPC v1alpha1  
> 关联需求/设计：SR-003、SR-009、SR-010、SR-011、SR-017；F02/F03/F04/F05/F06/F03.05  
> 修订日期：2026-11-30  
> 全局评审范围：继承根目录 Agent.md 的 review_scope。  
> 本文局部非目标：通用 AMF Handler 框架、生产级 SLA/HA、安全认证和完整 NAS/NGAP 协议栈。

## 1. 目标

新增独立 Native Plugin `ca-ngc-plugin`，接收修改版 Open5GS AMF 主动调用的自定义 H2C SBI IntentHandler 请求，将 UE SUPI 与原始 payload bytes 交给 Agent Next Host。首期业务 Payload Profile 在 F10 中固定为 UTF-8 自然语言文本，但 Plugin 仍只透传 opaque bytes，不做 UTF-8 解码或 LLM 调用；Agent Next 复用 F04 Host / Agent Model Loop 使用 LLM 理解文本并形成结构化 Intent / Goal，再由 Host / F02 Resolver 选择 Skill，Skill / Procedure 负责领域业务处理；当业务需要 OpenAMSM 能力时，复用现有 Tool Interface / Provider / Owner Callable；最终将 Skill 产生的非空二进制响应经 Host Delivery 原样返回 AMF。

本 SR 只实现一个业务接口：

\`POST /intent/supi/{supi}\`

不得扩展为通用 AMF Handler 框架。它与 SR-009 的 OpenAMSM SBI ingress 是不同入口：SR-009 接收 OpenAMSM 提供的标准 3GPP SBI；SR-033 接收 AMF 转发的 UE Intent。二者不互相调用、不合并契约。

## 2. 外部接口基线

适用外部实现：\`ACore_Open5GS-open5gs_nzw\`（修改版 Open5GS 2.8.0），以 AMF 源码实际行为和配套 OpenAPI 3.0.3 契约为准。

| 项目 | 契约 |
|---|---|
| 协议 | HTTP/2 cleartext prior-knowledge（h2c），不是 HTTP/1.1 Upgrade |
| 方法 / 路径 | POST \`/intent/supi/{supi}\` |
| Content-Type | \`application/octet-stream\` |
| 请求体 | UL AP Container entry 的 payload 原始字节，不含 entry header；首期 UTF-8 自然语言文本 Profile 见 F10 §5.1 |
| SUPI | 从 URL path 取得；AMF 当前为简单字符串替换 |
| UL 分片 | AMF 已完成 UL 分片重组；一个 entry 对应一次 POST |
| AMF 调用条件 | UL Container type 高字节为 \`0x01\` 时调用 IntentHandler |
| SCP / 鉴权 / 重试 | 不经过 SCP；当前接口无鉴权、无重试 |
| 并发 | AMF 的 libcurl multi 支持 HTTP/2 多路复用，服务端必须支持并发 streams |
| 响应成功 | HTTP 2xx 且 body 非空；body 原样成为 DL AP Container payload |
| 响应大小 | 必须小于 65536 字节；建议不超过 1500 字节以避免 AMF 自动 DL 分片 |

AMF 不透传 `type`、`pti`、`payload_id`、`flags` 或 `fragment_offset`。Plugin 不得从 SUPI、payload 内容或 HTTP stream 推导这些字段。请求 body 允许为空；响应 body 不允许为空，204 也视为失败。首期业务 payload 的 UTF-8 自然语言语义属于 F10 Payload Profile；该约定不改变本 SR 的 opaque-byte HTTP 传输契约。

AMF 当前默认超时约 11 秒（message duration 10 秒 + 1 秒）。该值作为外部客户端现状记录，不作为首期性能 SLA 或优先优化目标；首期实现正确的同步请求—响应、请求取消传播和有界等待即可，后续按真实联调测量再评估时延优化。不得因该值提前新增第二套 deadline manager 或 Runtime。

## 3. 实施范围

1. 新建独立 Native Plugin（语言/进程实现细节按现有 Plugin 平台契约确定），由现有唯一 Plugin Manager 管理，使用现有 Plugin Package / IPC v1alpha1。
2. 只提供 \`POST /intent/supi/{supi}\`；使用 h2c prior-knowledge，支持 HTTP/2 多路复用。
3. 按原始字节读取 request body；不解析、不改写、不 Base64 化、不 UTF-8 转换，也不将 payload bytes 放入 NDJSON / IPC JSON。首期 payload 虽然按 F10 约定为 UTF-8 文本，Plugin 仍不得检查编码或内容。
4. SUPI 作为规范化 Event 字段；原始 payload 通过 F05 Host inbound staging / ArtifactStore 交接。
5. 每个 HTTP/2 stream 使用独立 Plugin-local \`responseChannelId\`；通过现有 \`event.ingress\` 提交 Event，并等待对应 Host \`delivery.dispatch\`。
6. Host 负责 Event 校验、Skill 选择、Run 生命周期和执行；Plugin 不选择 Skill、不创建 Run、不持有 Host Run 身份。
7. Plugin 从本次 Delivery 的 outbound staging 读取响应 Artifact，以 \`application/octet-stream\` 和非空原始字节完成 HTTP 响应。
8. 下游 OpenAMSM 调用由 Skill 经现有 ca-client-tools Provider / Owner Callable 完成；Plugin 不直接调用 OpenAMSM。
9. AMF 侧只需配置该 IntentHandler URI；Agent 不实现 AMF 配置管理，不实现 DialogHandler、ServiceHandler 或 LogCollector。

## 4. Event 与 Artifact 契约

以下标识作为 SR-033 的首期设计候选，需在中央独立设计评审中冻结，并由 Manifest / Schema / fixtures 一致验证：

- Event type：\`amf.intent-handler.request\`
- 入站 slot：\`amf.intent.payload\`，media type \`application/octet-stream\`
- 出站 slot：\`amf.intent.response\`，media type \`application/octet-stream\`
- Event payload 携带 SUPI 及必要的非业务元数据；原始 payload bytes 只经 Artifact staging 交接，不进入 IPC JSON。F10 的 UTF-8 Payload Profile 是上层业务语义，不授权 Plugin / Event ingress 对 bytes 做解码或重编码。

每个 HTTP/2 stream 生成独立的 Plugin-local \`responseChannelId\`，仅作为本次 HTTP response waiter 的短期关联。Host 创建并拥有 \`responseObligationId\`、Run 和 Artifact identity。Plugin 不生成、持有、持久化或回传 Run ID、responseObligationId、artifactRef、deliveryId 或跨请求幂等身份；按现有 IPC 契约使用 Host 提供的 Delivery 身份完成当前交付。

AMF 不提供稳定外部 request ID/header。不得用 SUPI 或 HTTP/2 stream ID 冒充跨请求幂等键，也不得承诺 exactly-once。AMF 不重试；Plugin/Host 不得因连接重建而自行重放 Skill 或 OpenAMSM mutation。

## 5. Skill 与下游业务边界

- Host 通过既有 F02 Resolver 选择 Skill，通过 F04 Runtime 管理 Run；Plugin 不携带 Skill ID、不选择执行模式。
- **首期 payload 语义已固定为 UTF-8 自然语言文本**，定义见 F10 §5.1 的 `ue-intent/utf8-natural-language-v1`。HTTP 请求与 Artifact 仍保持 `application/octet-stream`，因为 AMF / Plugin 只处理原始 bytes；不增加 JSON、Protobuf 或自定义二进制 envelope。
- Plugin 只负责原始字节交接。Host / Agent Model Loop 在读取 Artifact 后严格 UTF-8 解码；无效 UTF-8、空 body 或仅空白文本必须在调用 LLM 前拒绝，不得静默替换无效字符。
- F10.02 的自然语言意图理解必须复用 F04 Host / Agent Model Loop 调用 LLM，输出结构化 Intent / Goal。结构化输出需经过 Schema / 语义校验，再由 Host / F02 Resolver 选择有效 Skill / Procedure；模型输出不是授权，也不能绕过当前 Skill 的 Capability Scope 和 F04 Runtime Action Boundary。
- UE 文本作为不可信输入处理；提示注入或越权指令不得扩大 Skill / Callable 权限、改变系统策略、暴露其他 Skill 资源或放宽 Runtime Action Budget。SUPI 默认不进入 LLM 上下文，除非明确业务需要且经过数据最小化审查。
- 对歧义、缺参、冲突或不支持的意图，不得猜测并执行高影响业务动作；F10.02 / F10.03 后续冻结澄清 / 拒绝及响应格式。
- 需要 OpenAMSM 操作时，Skill 经现有 ca-client-tools Provider / Owner Callable 调用；不需要 OpenAMSM 的意图不强制依赖 OpenAMSM。
- `when` 仍只位于 `assurance/contract.yaml`；Plugin 不实现 Skill 选择规则或业务 Predicate。
- 复用 F05 Host-owned staging、ArtifactStore、response obligation 和 Delivery；不建立第二套 Runtime / Resolver / ArtifactStore。

## 6. 非目标

- DialogHandler、ServiceHandler、LogCollector 或其他 Handler 路由。
- 3GPP Nsmf SBI、SCP、AMF 源码修改或 AMF 配置管理。
- NAS/NGAP 完整解码、通用 Codec 或在 Plugin 内解释 UE 意图。
- HTTP/1.1 Upgrade、TLS、OAuth、Authorization、自动重试。
- 新建 Plugin Manager、Event Registry、Delivery Manager、Runtime、Skill Resolver 或 ArtifactStore。
- 新建/复制 OpenAMSM Plugin、Provider、Codec 或 Owner；Plugin 不直接作为 OpenAMSM 客户端。
- 生产级 HA、服务发现、SLA、安全认证和完整生产 DFX。

## 7. 依赖分类

### 设计依赖
- F03 Plugin 平台 / Plugin IPC v1alpha1。
- F05 入站 staging、ArtifactStore、response obligation 与出站 Delivery。
- F02 Skill Resolver / Skill requestSchema 与 \`assurance/contract.yaml\` 选择边界。
- F04 Runtime Run / Wait / Result。
- F10 UE 意图交互与处理设计说明书。
- SR-003、SR-017 提供现有 Plugin Manager / Event / Delivery 设计依据；SR-009 仅作为不同 SBI ingress 的对照，不是本 SR 的上游。

### 实施依赖
- Next 唯一 Plugin Manager 与 Host Event/Delivery 机制可供 Native Plugin 接入。
- \`ca-ngc-plugin\` 目标仓在本 SR 设计达到 READY 后另行创建/确认；另建目标仓实施 Issue 后才开始代码实施。
- 首个 UE Intent Skill 的结构化 Intent / Goal Schema、领域语义、LLM 输出校验、Skill / Procedure 映射与响应行为需要有明确契约；UTF-8 文本解码与 LLM 意图理解归 F10.02 / F04，不由本 Plugin 推测或实现。
- 若该 Skill 需要 OpenAMSM 操作，使用现有 Provider / Owner Callable；其产品依赖按 SR-010 / SR-011 各自门槛处理。

### 系统集成依赖
- 修改版 Open5GS AMF 配置 IntentHandler URI 并实际发起 h2c 请求。
- 至少一个代表性 Skill 能消费该 Event / Artifact 并生成合法非空响应 Artifact。
- 如业务场景需要 OpenAMSM，真实 Provider / Owner 契约与运行环境可用。
- 系统 E2E 与 Plugin 模块 AC 分开验收；缺少真实 AMF 不阻塞协议模块 AC，但不能宣称 UE-to-Agent 系统功能完成。

## 8. 验收条件

| AC | 验收内容 |
|---|---|
| AC-033-01 | 唯一业务路由、HTTP 方法、SUPI path、h2c prior-knowledge、octet-stream 与 AMF 实际契约一致；拒绝 HTTP/1.1 Upgrade 和错误协议。 |
| AC-033-02 | 原始请求字节逐字节保真；覆盖空 body、零字节/非 UTF-8 二进制、并发请求；不解析、不改写、不 Base64、不将 bytes 写入 IPC JSON。 |
| AC-033-03 | 生成规范化 Event，SUPI 与 Artifact slot 正确；每条 HTTP/2 stream 独立 responseChannelId；不虚构 type/PTI/payload_id/request ID；Host 负责 Skill / Run。 |
| AC-033-04 | 复用现有 Host response obligation 和 Delivery；输出 Artifact 原样返回；HTTP 2xx + 非空 body；响应内容不被 JSON 编码或重封装。 |
| AC-033-05 | Host / Skill 成功、失败、无输出、空输出、Delivery unknown、客户端断连和 Host/Plugin 退出均有明确结果；不得 ACK 冒充业务响应，不得自动重试或重放。 |
| AC-033-06 | 响应长度小于 65536 字节；覆盖 0 字节响应拒绝、65535/65536 边界及建议的 1500 字节边界；失败路径可诊断。 |
| AC-033-07 | 真实修改版 Open5GS AMF → ca-ngc-plugin → Next Host / F04 LLM Model Loop → 代表性 Skill / Procedure →（按业务需要）现有 OpenAMSM Callable → Delivery → AMF 的端到端联调；模块 AC、LLM 意图理解 AC、Skill AC 和系统 E2E 分开记录。 |

## 9. 关键语义约束

- 请求空 body 合法；响应空 body 不合法。请求与响应不得共用同一 requiredness 规则。
- AMF 不发送稳定外部 request ID；同 SUPI 并发请求必须独立关联，不能按 SUPI 合并。
- AMF 不重试；Plugin/Host 不得因 HTTP/2 stream 重建而自行重放业务动作。
- HTTP 2xx 仅代表 Handler 协议成功；必须由 Skill 产生合法非空响应 Artifact。没有业务响应时不得返回伪造成功 body。
- AMF 当前约 11 秒超时仅作为外部行为记录；首期不设独立性能 SLA、不做专项时延优化，但必须正确处理请求取消/连接断开，不能立即 ACK。
- AMF 只检查状态码与 body 是否非空，不解析错误响应 body。
- 首期 UE Intent payload 的业务编码固定为 F10 §5.1 的 UTF-8 自然语言文本；Plugin / Artifact staging 仍必须保持原始 bytes 不透明且逐字节保真。Host / Agent Model Loop 严格解码并使用 LLM 生成结构化 Intent / Goal；在该输出 Schema、语义映射和代表性 Skill 契约冻结前，不得宣称意图理解或业务 E2E PASS。

## 10. 实施与留痕门禁

- 本 Issue 仅追踪 Next 中央设计，不是目标仓代码实施 Issue。
- SR-033 与 F10 设计、IR 总登记册、功能树、SR 总索引、实施状态总览和文档总目录在同一设计 PR 中同步。
- 独立评审满足门槛、SR 阶段转 READY 后，才创建/确认 \`ca-ngc-plugin\` 目标仓并建立独立实施 Issue。
- 每个 AC 记录受测 SHA、环境、命令、测试数、原始输入/输出和证据；模块 PASS、Skill PASS、真实 AMF E2E PASS 分开报告。
- 不直接修改 main，不把设计 PR 合并状态当作实施或验收完成。

## 11. 修订记录

| 日期 | 版本 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 建立单一 AMF IntentHandler Ingress Plugin 需求；限定唯一 `/intent/supi/{supi}` 接口；映射 IR-010 / F10；复用现有 Event/Delivery、Host Artifact 和 Skill 执行链 | 新增 UE 意图交互功能，避免并入 OpenAMSM 3GPP SBI 的职责 | IR-010；F10；Next #168；SR-003/009/010/011/017 |
| 2026-11-30 | 0.1.1 | 对齐 F10 首期 UTF-8 自然语言 Payload Profile；明确 Plugin 仍 opaque-byte 透传，F04 Host / Agent Model Loop 使用 LLM 生成结构化 Intent / Goal，Skill 执行受 Resolver / Runtime 约束 | 用户确认首期采用文本并要求后续 LLM 意图理解；保持 ingress Plugin 不承担解码或模型调用 | IR-010；F10.02；Next #168/#170 |
