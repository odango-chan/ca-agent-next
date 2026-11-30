# SR-033：AMF 自定义 IntentHandler Ingress Plugin

> 文档类型：软件需求（SR）  
> SR 版本：0.2.1  
> 状态：DRAFT（中央设计待独立评审；目标仓已创建但为空，未实施）  
> 上游需求：[IR-010](../IR/IR%20总登记册.md#ir-010)  
> 功能归属：F10.01 UE 意图接入、F10.05 响应传输  
> 设计中心：odango-chan/ca-agent-next  
> 目标实施仓：odango-chan/ca-ngc-plugin（仓库已创建；当前 Git Repository empty，尚无产品代码）  
> 设计依据：[F10 UE 意图交互与处理设计说明书](../设计说明书/F10-UE意图交互/UE意图交互与处理设计说明书.md) §3～§4、§9；F03 Plugin 平台、F05 Context / Artifact、Plugin IPC v1alpha1  
> 关联 SR：SR-034（请求业务语义）、SR-037（响应业务语义）；SR-003 / SR-017 为既有平台 / Delivery 参考  
> 修订日期：2026-11-30  
> 全局评审范围：继承根目录 Agent.md 的 review_scope。  
> 本文局部非目标：通用 AMF Handler 框架、生产 Generic SBI、TLS/OAuth2/服务发现、生产级 SLA/HA、安全认证和完整 NAS/NGAP 协议栈。

## 1. 目标

新增独立 Native Plugin ca-ngc-plugin，接收修改版 Open5GS AMF 主动调用的唯一 IntentHandler 请求，将 UE SUPI 与原始 payload bytes 交给 Agent Next Host，并在 Host 完成处理后将本次响应 Artifact 的原始字节返回 AMF。

本 SR 只负责协议入口、原始字节交接、请求 / 响应关联和原始响应传输。UTF-8 解码、LLM 意图理解、ProducedGoal、Skill 选择、网络资源准备和业务响应语义分别由 SR-034～SR-037 负责。

唯一业务接口：POST /intent/supi/{supi}。

它与 SR-009 的 OpenAMSM 3GPP SBI ingress 是不同入口，二者不互调、不合并契约。

## 2. 外部接口基线

| 项目 | 契约 |
|---|---|
| 外部实现 | 修改版 Open5GS AMF 2.8.0；以 AMF 源码实际行为为准 |
| 协议 | HTTP/2 cleartext prior-knowledge（h2c），不是 HTTP/1.1 Upgrade |
| 方法 / 路径 | POST /intent/supi/{supi} |
| Content-Type | application/octet-stream |
| 请求体 | UL AP Container entry payload 原始字节，不含 entry header |
| SUPI | 从 URL path 取得；作为 Host Event 的规范化身份字段 |
| UL 分片 | AMF 已完成 UL 分片重组；一个 entry 对应一次 POST |
| 调用条件 | AMF 在 UL Container type 高字节为 0x01 时调用 |
| SCP / 鉴权 / 重试 | 不经过 SCP；当前接口无鉴权、无自动重试 |
| 并发 | HTTP/2 多路复用；同一 SUPI 的不同请求必须独立关联 |
| 响应 | HTTP 2xx 且 body 非空代表协议响应已交付；业务结果由 SR-037 Payload 表达 |
| 响应大小 | 小于 65536 字节；建议不超过 1500 字节以避免 AMF 自动 DL 分片 |

AMF 不透传 type、pti、payload_id、flags 或 fragment_offset。Plugin 不得从 SUPI、payload 内容或 HTTP/2 stream 推导这些字段。AMF 不提供稳定跨请求 request ID；不得用 SUPI 或 stream ID 冒充幂等身份。

请求空 body 在传输层可以到达 Host；它是否构成有效自然语言输入由 SR-034 判定。响应 body 必须非空，204 不构成成功响应。

## 3. 实施范围

1. 新建独立 Native Plugin，由现有唯一 Plugin Manager 管理，使用现有 Plugin Package / IPC v1alpha1。
2. 只提供 POST /intent/supi/{supi}；使用 h2c prior-knowledge，支持 HTTP/2 多路复用。
3. 按原始字节读取 request body；不解析、不改写、不 Base64 化、不 UTF-8 解码或重编码，也不将 payload bytes 放入 NDJSON / IPC JSON。
4. SUPI 作为规范化 Event 字段；原始 payload 通过 F05 Host-owned staging / ArtifactStore 交接。
5. 每个 HTTP/2 stream 使用独立 Plugin-local responseChannelId；通过既有 Event ingress 提交请求并等待本次 Host Delivery。
6. Host 负责 Event 校验、Run 生命周期、LLM、Skill 选择和执行；Plugin 不选择 Skill、不创建 Run、不持有 Host Run 身份。
7. Plugin 从本次 Delivery 的 outbound staging 读取响应 Artifact，以 application/octet-stream 和非空原始字节完成 HTTP 响应。
8. Plugin 不直接调用 OpenAMSM、NF、Provider 或 Owner；下游业务能力由 Skill 经已发布 Callable 路径调用。
9. AMF 侧只需配置 IntentHandler URI；Agent 不实现 AMF 配置管理，不实现 DialogHandler、ServiceHandler 或 LogCollector。

## 4. Event 与 Artifact 契约

以下标识作为本轮中央设计基线固定，并由 Manifest / Schema / fixtures 一致验证：

- Event type：amf.intent-handler.request
- 入站 slot：amf.intent.payload，media type application/octet-stream
- 出站 slot：amf.intent.response，media type application/octet-stream
- Event payload 携带 SUPI 及必要的非业务元数据；原始 payload bytes 只经 Artifact staging 交接，不进入 IPC JSON。
- amf.intent-handler.request 是根 Intent Understanding Skill 的可信入口选择标识；它只表示进入自然语言理解入口，不代表任何业务 Intent 或 Operation。根 Skill 通过 assurance/contract.yaml 中的 when 确定性选择，不得预先读取用户文本推断业务 Intent。

首期请求业务 Profile 为 ue-intent/utf8-natural-language-v1，但该语义不改变本 SR 的 opaque-byte 传输契约。Plugin 不检查 UTF-8、不识别自然语言、不调用 LLM。

每个 HTTP/2 stream 生成独立 Plugin-local responseChannelId，仅作为本次 HTTP response waiter 的短期关联。Host 创建并拥有 response obligation、Run 和 Artifact identity。Plugin 不生成、持有或持久化跨请求幂等身份。

## 5. 响应交付边界

- SR-037 定义业务响应状态、Payload Schema / Profile 和内容语义。
- SR-033 只将 Host Delivery 提供的本次响应 Artifact 原样返回 AMF。
- HTTP 2xx 只表示响应 Artifact 已成功交付，不代表网络资源准备成功或文件已传输。
- 对有业务意义的等待、部分完成、拒绝或失败结果，应由 Host / Skill 生成 SR-037 规定的非空响应 Artifact；没有合法响应 Artifact 时不得伪造成功 ACK。
- 客户端断连、Host 退出、Delivery 关联失败或空输出不得触发自动业务重放。

## 6. 非目标

- DialogHandler、ServiceHandler、LogCollector 或其他 Handler 路由。
- 3GPP Nsmf SBI、生产 Generic SBI Binding、真实 NF Multipart 互操作、SCP。
- AMF 源码修改、AMF 配置管理、NAS/NGAP 完整解码或通用 Codec。
- TLS、OAuth2、服务发现、Authorization、HTTP/1.1 Upgrade、自动重试。
- 新建 Plugin Manager、Event Registry、Delivery Manager、Runtime、Skill Resolver 或 ArtifactStore。
- 新建 / 复制 OpenAMSM Plugin、Provider、Codec 或 Owner。
- 新增 Owner Receipt、Commit Proof 或 Reconcile 子系统。
- 生产级 HA、SLA、安全认证和完整生产 DFX。

## 7. 依赖分类

### 设计依赖

- F03 Plugin Package / IPC v1alpha1。
- F05 入站 staging、ArtifactStore、response obligation 与出站 Delivery。
- F04 Host Run / Wait / Result。
- F10 SR-034 的请求输入 Profile 与 SR-037 的响应 Payload Profile。
- SR-003 / SR-017 仅作为既有 Plugin Manager / Event / Delivery 参考；SR-009 是不同 SBI ingress 的对照，不是本 SR 上游。

### 实施依赖

- Next 唯一 Plugin Manager 与 Host Event / Delivery 机制可供 Native Plugin 接入。
- 目标仓 ca-ngc-plugin 已创建但当前为空；SR-033 设计达到 READY 并完成独立评审后，才建立目标仓实施 Issue 并开始代码实施。
- Host 提供 SR-034～SR-037 定义的业务输入 / 响应 Artifact 约定。

### 系统集成依赖

- 修改版 Open5GS AMF 配置 IntentHandler URI 并真实发起 h2c 请求。
- 至少一个代表性 Skill 能消费 Host Event / Artifact 并产生合法非空响应 Artifact。
- 模块 AC、Host / LLM、Skill 和真实 AMF 系统 E2E 分开验收。

## 8. 验收条件

| AC | 验收内容 |
|---|---|
| AC-033-01 | 唯一业务路由、HTTP 方法、SUPI path、h2c prior-knowledge、octet-stream 与 AMF 实际契约一致；拒绝 HTTP/1.1 Upgrade 和错误协议。 |
| AC-033-02 | 原始请求字节逐字节保真；覆盖有效 UTF-8、空 body、非 UTF-8 字节和并发请求；Plugin 不解码、不改写、不 Base64、不将 bytes 写入 IPC JSON。 |
| AC-033-03 | Event、SUPI 与 Artifact slot 正确；每条 HTTP/2 stream 独立 responseChannelId；不虚构 type/PTI/payload_id/request ID；Host 负责 Skill / Run。 |
| AC-033-04 | 复用 Host response obligation 和 Delivery；输出 Artifact 原样返回；HTTP 2xx + 非空 body；业务结果不由 HTTP 状态码代替。 |
| AC-033-05 | Host / Skill 成功、业务等待/失败、无输出、空输出、Delivery unknown、客户端断连和 Host/Plugin 退出均有明确协议结果；不得伪造 ACK、自动重试或重放。 |
| AC-033-06 | 响应长度小于 65536 字节；覆盖 0、65535、65536 字节边界及建议的 1500 字节边界。 |
| AC-033-07 | 真实修改版 Open5GS AMF → ca-ngc-plugin → Next Host → SR-037 响应 Artifact → Delivery → AMF 的系统联调；与 LLM / Skill / 网络资源准备 AC 分开记录。 |

## 9. 实施与留痕门禁

- 本 SR 仅追踪 Next 中央设计，不是目标仓代码实施 Issue。
- 本 SR 与 F10、IR 总登记册、功能树、SR 总索引、实施状态总览和文档总目录在同一设计 PR 同步。
- 独立评审满足门槛、SR 阶段转 READY 后，才创建目标仓实施 Issue。
- 每个 AC 记录受测 SHA、环境、命令、测试数、原始输入/输出和证据；模块 PASS、Host / LLM PASS、Skill PASS、真实 AMF E2E PASS 分开报告。
- 不直接修改 main，不把设计 PR 合并状态当作实施或验收完成。

## 修订记录

| 日期 | 版本 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 建立单一 AMF IntentHandler Ingress Plugin 需求；限定唯一 /intent/supi/{supi} 接口；复用现有 Event / Artifact / Delivery | 新增 UE 意图交互功能，避免并入 OpenAMSM 3GPP SBI ingress | IR-010；F10；Next #168 |
| 2026-11-30 | 0.1.1 | 冻结首期 UTF-8 自然语言 Payload Profile；明确 Plugin opaque-byte 透传、Host LLM 意图理解 | 区分传输与业务语义 | IR-010；F10.02；PR #170 |
| 2026-11-30 | 0.2.0 | 将 SR-033 收窄为纯 Ingress / 原始响应传输；纠正 ca-ngc-plugin 仓库已创建但为空的事实；将业务响应语义移交 SR-037 | 避免把 LLM、Skill 和业务响应语义重复塞入 Plugin SR | SR-034～SR-037；Next #168/#170 |

| 2026-11-30 | 0.2.1 | 明确并固定根 Intent Skill 使用的可信 Event type：amf.intent-handler.request；它只标识自然语言理解入口，不预置业务 Intent | 为 F02 根 Skill 的确定性 when 选择提供稳定入口条件，避免在 LLM 理解前读取或假定 input.intent | IR-010；F02；F10；SR-034/035；PR #170 |
