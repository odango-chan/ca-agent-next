# UE 意图交互与处理设计说明书

> 文档类型：业务功能设计说明书  
> 文档版本：0.1.1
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

支持 UE 将意图消息通过 AMF 转交给 CA Agent。**首期 UE Intent Payload 固定采用 UTF-8 自然语言文本**；在 NAS / HTTP 传输层仍以原始字节承载，HTTP Content-Type 保持 `application/octet-stream`。AMF 与 `ca-ngc-plugin` 只透传字节，不解析文本。Agent Next 通过既有 F04 Host / Agent Model Loop 使用 LLM 理解自然语言，形成经校验的结构化 Intent / Goal，再协调 F02 Skill Resolver 选择并执行对应 Skill / Procedure；Skill / Procedure 负责领域业务处理。必要时通过现有 Tool Interface / Provider 调用 OpenAMSM 等下游能力；处理结果再经原 HTTP 请求响应路径返回 AMF，由 AMF 封装为 DL Cooperation AP Container 返回 UE。

这是一项新的 UE-facing 业务交互能力，不是 OpenAMSM SBI 的另一种协议入口。AMF 是 UE 与 Agent 之间的消息转发节点，不负责意图理解、LLM 推理、Skill 选择或业务决策。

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

1. UE 将自然语言意图直接编码为 UTF-8 字节，首期不使用 JSON、Protobuf 或自定义二进制业务包装；通过 UL Cooperation AP Container 携带。
2. 修改版 Open5GS AMF 完成 UL 分片重组，并在 Intent Container type 高字节为 `0x01` 时调用配置的 IntentHandler。
3. AMF 以 HTTP/2 cleartext prior-knowledge（h2c）向 Agent 的唯一入口发送 POST；SUPI 位于 URL path，请求体是原始 payload bytes。HTTP 层仍使用 `application/octet-stream`，不因业务内容为文本而改为 `text/plain`。
4. `ca-ngc-plugin` 接收请求，按 HTTP/2 stream 建立独立的短期响应关联，并将原始 payload bytes 通过 Host-owned staging / ArtifactStore 交给 Host；Plugin 不解码 UTF-8、不调用 LLM。
5. Host 校验 Event 并读取入站 Artifact。原始 Artifact 保持字节级不变，不嵌入 IPC JSON、不 Base64 化。
6. 既有 F04 Host / Agent Model Loop 对 payload 执行严格 UTF-8 解码，并调用部署配置的 LLM 理解自然语言，形成结构化 Intent / Goal。F02 Skill Resolver 与 Host 对候选 Skill、Catalog、Contract.when 和可用输入进行校验，再确定可执行 Skill / Procedure；LLM 不直接绕过 Resolver。
7. 被选中的 Skill / Procedure 根据已校验的结构化意图执行领域业务逻辑。所有业务动作仍通过既有 Runtime Action Boundary 和当前 Skill 授权的 Capability / Callable；如业务需要 OpenAMSM 操作，则调用现有 Provider / Owner Callable。
8. Skill 产生响应 Artifact，Host 通过现有 Delivery obligation 返回给本次 Plugin 响应通道。Plugin 以 `application/octet-stream` 原始字节响应 AMF；AMF 将该 body 原样封装为 DL Cooperation AP Container payload 返回 UE。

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
| 请求体 | UL AP Container entry 的 payload 原始字节，不含 entry header；首期业务 Payload Profile 为 UTF-8 自然语言文本（见 §5.1） |
| UL 分片 | AMF 已完成重组；每个 entry 各发送一次 POST |
| 响应 | HTTP 2xx 且 body 非空；body 原样作为 DL AP Container payload |
| SCP / 鉴权 / 重试 | 不经过 SCP；当前接口无鉴权、无重试 |
| 并发 | HTTP/2 多路复用；同一 SUPI 的不同请求必须独立关联 |
| 响应大小 | 必须小于 65536 字节；建议不超过 1500 字节以避免 AMF 自动 DL 分片 |

AMF 当前只在 UL Container type 高字节为 \`0x01\` 时调用该 IntentHandler。该分类已由 AMF 完成，Agent 不接收也不得虚构 \`type\`、\`pti\`、\`payload_id\`、\`flags\` 或 \`fragment_offset\`。

请求空 body 合法；响应空 body 不合法。204 No Content 不构成成功。AMF 只检查状态码和 body 是否非空，不解析错误 body。

## 5. Event 与二进制 Artifact 交接

首期规范化 Event 的候选固定标识：

- Event type：`amf.intent-handler.request`
- 入站 Artifact slot：`amf.intent.payload`
- 出站 Artifact slot：`amf.intent.response`
- 入站和出站 media type：`application/octet-stream`

### 5.1 首期 UE Intent Payload Profile

首期业务载荷配置文件固定为 **`ue-intent/utf8-natural-language-v1`**：

- 编码：严格 UTF-8；内容是 UE 用户表达的自然语言文本。
- 内容形态：payload body 直接承载文本，不增加 JSON envelope、Protobuf message 或自定义二进制业务头。
- 传输形态：NAS entry payload 与 HTTP body 都是该文本的原始 UTF-8 字节；HTTP `Content-Type` 和入站 Artifact media type 仍为 `application/octet-stream`，因为 AMF/Plugin 契约是 opaque bytes。
- 解码责任：仅 Host / Agent Model Loop 在读取 Artifact 后执行严格 UTF-8 解码；不得使用 replacement character 静默修复无效序列。Plugin 不验证 UTF-8、不识别文本，也不调用 LLM。
- 空 body、仅空白文本或无效 UTF-8 不构成有效自然语言意图；它们可以按传输契约到达 Host，但必须在调用 LLM 前拒绝或返回输入错误，不得作为空指令交给模型。
- 本 Profile 只约束 UE → Agent 的请求载荷。Agent → UE 的响应 payload 是独立契约，当前继续按 opaque bytes 交付，不推断它也必须是 UTF-8。

Event payload 至少携带 SUPI 及经审查允许的必要元数据；原始 payload bytes 不嵌入 IPC JSON，不转为 Base64 字符串，也不在 Plugin / staging / ArtifactStore 交接过程中进行 UTF-8 解码或重编码。原始字节由 F05 Host-owned staging / ArtifactStore 管理。Host / Agent Model Loop 可在读取原始 Artifact 后按 §5.1 创建临时文本视图供 LLM 使用；该文本视图不得覆盖或改写原始 Artifact。SUPI 保留在 Host 侧用于身份与请求关联，默认不注入 LLM 上下文，除非某个明确业务场景证明必要且经过数据最小化审查。

每个 HTTP/2 stream 使用独立 Plugin-local `responseChannelId`。Host 管理 `responseObligationId`、Run 与 Artifact identity；Plugin 不生成、持有或持久化 Run ID、responseObligationId、artifactRef 或业务幂等身份。不得使用 SUPI 或 HTTP/2 stream ID 冒充跨请求幂等键。

## 6. 意图解释与 Skill 处理

- Host 负责 Event 校验、入站 Artifact 读取、Run 创建/续跑和执行模式；Plugin 只负责协议入口、原始字节交接与响应交付。
- **自然语言意图理解必须使用 LLM。** 该调用复用 F04 既有 Host / Agent Model Loop，不在 `ca-ngc-plugin` 内调用模型，也不新建第二套 Runtime / Model Loop。部署负责配置可用模型与调用策略；本 SR 不固定具体模型厂商或模型版本。
- Host / Agent Model Loop 严格解码 `ue-intent/utf8-natural-language-v1`，将文本作为不可信用户输入交给 LLM，要求模型产出 F10.02 / 目标 Skill 契约定义的结构化 Intent / Goal，而不是直接生成可执行代码或绕过业务授权的工具调用。
- 结构化 Intent / Goal 必须通过对应 Schema / 语义校验；Host / F02 Skill Resolver 再依据已激活 Catalog、Skill 契约和 `assurance/contract.yaml` 中的 `when` 选择可执行 Skill。模型给出的 Skill 候选只是建议，不构成授权；`when` 仍只位于 `assurance/contract.yaml`。
- 模型输入中的文本可能包含提示注入或与业务无关的指令；不得因此修改系统策略、扩展 Capability / Callable Scope、暴露其他 Skill 资源、改变 SUPI 身份或放宽 Runtime Action Budget。所有业务动作仍由 Skill / Procedure 提议并通过现有 Runtime Action Boundary 校验。
- 对无效 UTF-8、空白输入、无法理解、语义冲突或当前系统不支持的意图，不得猜测并执行高影响业务动作；应在不产生未授权业务副作用的前提下，走 F10.03 定义的错误 / 澄清响应路径。澄清响应的具体 wire payload 格式由后续响应契约定义，不在本节虚构。
- Skill / Procedure 负责领域约束、业务判断、Capability 调用和结果验证。若业务需要 OpenAMSM，则经现有 ca-client-tools Provider / Owner Callable 调用；不得由 `ca-ngc-plugin` 直接访问 OpenAMSM，也不得复制 Provider、Codec 或 Owner 逻辑。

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
| Agent Next Host / Model Loop | Event 校验、Artifact 读取、F04 LLM 意图理解、结构化 Intent / Goal 校验、F02 Skill Resolver 协调、Run、response obligation、ArtifactStore、Delivery | UE 私有协议解析、绕过 Resolver 的模型授权 |
| Skill / Procedure | 领域业务约束、业务判断、调用所需 Callable、结果验证、生成响应 Artifact | 复制 AMF HTTP Server 或 Plugin Manager；直接信任未校验的模型输出 |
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

## 11. 后续需要明确的业务语义与 LLM 输出契约

首期请求载荷的传输与文本编码已冻结：`ue-intent/utf8-natural-language-v1`，即直接 UTF-8 自然语言文本；不再把首期编码本身列为待定事项。后续 F10.02 / 代表性 Skill 设计仍需明确：

- 结构化 Intent / Goal 的正式 Schema、意图类别、参数与约束表达，以及它们到 Skill / Procedure 的映射规则；
- LLM 的 Prompt / Context 组成、模型配置、调用超时与预算、模型输出校验和失败处理；
- 意图歧义、缺参、冲突、超出支持范围时的澄清 / 拒绝语义；
- 首个代表性 UE Intent Skill 的业务目标、Capability / Callable Scope、Procedure、响应 Artifact 格式与 Golden fixtures；
- Agent → UE 响应 payload 的独立编码与文本 / 二进制契约。

这些属于 F10.02 / F10.03 的业务与模型集成设计，不应塞进 F10.01 HTTP Plugin。Plugin 不承担 UTF-8 解码、LLM 推理、Prompt 管理或结构化意图生成。上述事项未冻结前，可以完成 Plugin 模块设计与接入，但不能宣称 LLM 意图理解或完整 UE-to-Agent 业务 E2E 已通过。

## 12. 验收边界

- Plugin 模块验收：协议、原始字节保真、Event/Artifact 映射、HTTP/2 并发、响应 Delivery、错误处理；验证有效 UTF-8 文本与无效 UTF-8 字节都被原样透传，Plugin 不解码、不调用 LLM。
- Host / LLM 意图理解验收：有效 UTF-8 自然语言被严格解码并送入 LLM；模型输出结构化 Intent / Goal 且通过 Schema / 语义校验；无效 UTF-8、空白输入、歧义或不支持意图不会触发未授权业务动作。
- Skill 模块验收：验证结构化 Intent / Goal 到 Skill / Procedure 的映射、领域约束、Capability 授权、业务操作、结果证据和非空响应 Artifact。
- 系统端到端验收：真实 UE / 修改版 Open5GS AMF → ca-ngc-plugin → Next Host / LLM Model Loop → Skill / Procedure →（按业务需要）OpenAMSM Callable → Delivery → AMF → UE。
- 不得以 Mock AMF、test Host 或单独 LLM fixture PASS 替代真实 AMF 系统 E2E；Plugin 模块、LLM 理解、Skill 模块和系统 E2E 分开记录。

## 修订记录

| 日期 | 版本 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 新增 UE 意图交互功能设计，明确 AMF 仅转发、ca-ngc-plugin 单入口、Host/Skill 处理、可选 OpenAMSM 下游调用和二进制响应闭环 | 将 UE 意图作为独立业务功能登记，而不是 OpenAMSM SBI 的子场景 | IR-010；F10；SR-033；Next #168 |
| 2026-11-30 | 0.1.1 | 冻结首期 `ue-intent/utf8-natural-language-v1` UTF-8 自然语言载荷；明确复用 F04 Host / Agent Model Loop 使用 LLM 生成结构化 Intent / Goal，并由 F02 Resolver 与 Runtime 边界约束执行 | 将首期 payload 从“内部编码待定”收敛为文本输入，同时把 LLM 意图理解与 Plugin 字节透传严格分层 | IR-010；F10.02；SR-033；Next #168/#170 |
