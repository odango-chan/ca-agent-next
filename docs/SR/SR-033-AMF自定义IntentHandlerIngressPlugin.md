# SR-033：AMF 自定义 IntentHandler Ingress Plugin

> 文档类型：软件需求（SR）  
> SR 版本：0.3.0  
> 状态：DRAFT（中央设计待独立评审；Event / Manifest / 二进制响应契约已冻结；目标仓已创建但为空，未实施）  
> 上游需求：[IR-010](../IR/IR%20总登记册.md#ir-010)  
> 功能归属：F10.01 UE 意图接入、F10.05 响应传输  
> 设计中心：odango-chan/ca-agent-next  
> 目标实施仓：odango-chan/ca-ngc-plugin（仓库已创建；当前 Git Repository empty，尚无产品代码）  
> 设计依据：[F10 UE 意图交互与处理设计说明书](../设计说明书/F10-UE意图交互/UE意图交互与处理设计说明书.md) §3～§4、§9；F03 Plugin 平台、F05 Context / Artifact、Plugin IPC v1alpha1  
> 关联 SR：SR-034（请求业务语义）、SR-037（响应业务语义）；SR-003 / SR-017 为既有平台 / Delivery 参考  
> 修订日期：2026-12-01  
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

请求空 body 是确定的协议拒绝条件，不是合法业务输入。Plugin Manifest / F05 staging 均没有 `allow-empty` 能力，`required` 只表示 slot 必须出现，不表示允许 0 字节。因此 Plugin 必须在提交 `ingress.event` 前拒绝 0-byte 请求体：返回 HTTP 400 且不写出响应 body，不创建 Event、不创建 Run、不占用 response obligation；若 Plugin 违反该规则仍提交 0-byte Artifact，Host 按 F05 §7 拒绝导入并返回 `ingress.ack` 的 `rejected`，同样不创建 Run。响应 body 必须非空，204 不构成成功响应。

## 3. 实施范围

1. 新建独立 Native Plugin，由现有唯一 Plugin Manager 管理，使用现有 Plugin Package / IPC v1alpha1。
2. 只提供 POST /intent/supi/{supi}；使用 h2c prior-knowledge，支持 HTTP/2 多路复用。
3. 按原始字节读取 request body；不解析、不改写、不 Base64 化、不 UTF-8 解码或重编码，也不将 payload bytes 放入 NDJSON / IPC JSON。
4. SUPI 作为规范化 Event 字段；原始 payload 通过 F05 Host-owned staging / ArtifactStore 交接。
5. 每个 HTTP/2 stream 使用独立 Plugin-local responseChannelId；通过既有 Event ingress 提交请求并等待本次 Host Delivery。
6. Host 负责 Event 校验、Run 生命周期、LLM、Skill 选择和执行；Plugin 不选择 Skill、不创建 Run、不持有 Host Run 身份。
7. Plugin 从本次 Delivery 的 outbound staging 读取响应 Artifact，按 Host 给出的 statusCode / headers 和 descriptor 的 mediaType，以非空原始字节完成 HTTP 响应。
8. Plugin 不直接调用 OpenAMSM、NF、Provider 或 Owner；下游业务能力由 Skill 经已发布 Callable 路径调用。
9. AMF 侧只需配置 IntentHandler URI；Agent 不实现 AMF 配置管理，不实现 DialogHandler、ServiceHandler 或 LogCollector。

## 4. Event / Manifest / Artifact 契约（冻结）

### 4.1 可执行 Manifest 示例

以下 `plugin.yaml` 只使用当前 Host `plugin-package/v1alpha1` 解析器实际接受的字段（`events[].type` / `events[].requestSchema`、`responses[].eventType` / `responses[].responseSchema`），未引入任何 Host 不支持的 Manifest 键：

~~~yaml
apiVersion: connectionagent.io/plugin-package/v1alpha1
kind: Plugin
metadata:
  id: amf.intent-handler
  version: 1.0.0
process:
  executable: bin/ca-ngc-plugin
  args: [serve]
  protocol: connectionagent.io/plugin-ipc/v1alpha1
extensions:
  event.ingress:
    events:
      - type: amf.intent-handler.request
        requestSchema: schemas/amf-intent-request-v1.schema.json
  event.delivery:
    responses:
      - eventType: amf.intent-handler.request
        responseSchema: schemas/amf-intent-delivery-body-v1.schema.json
~~~

对应文件：

- `schemas/amf-intent-request-v1.schema.json`：normalized Event payload 的闭合 Schema，只允许 `supi`。
- `schemas/amf-intent-delivery-body-v1.schema.json`：`delivery.dispatch.body` 的 Schema，首期恒为 `null`。

上述示例已用当前 Host `ca_agent_next.plugins.manifest.load_manifest` 实际加载通过（plugin id `amf.intent-handler`、version `1.0.0`、event / response binding 均为 `amf.intent-handler.request`），不是仅示意文本。

**Manifest 能力边界（P1-02）：** 当前 Host `plugins/manifest.py` 的 v1alpha1 解析器对 `events[]` 只接受 `type`、`requestSchema`，对 `responses[]` 只接受 `eventType`、`responseSchema`；不接受 `artifacts.input[]` / `artifacts.output[]`。因此本 SR 不把 slot 声明写入 Manifest 示例，而由 §4.3 冻结 slot 词汇与 F05 运行时校验承担；Manifest 增加二进制 slot 声明字段属于 Host / Plugin Package 的独立后续变更，未冻结前不得假定可用。

### 4.2 requestSchema / responseSchema（冻结）

- `requestSchema` 描述 `ingress.event.payload`，不是整个 IPC 帧，也不含 stagingPath、Skill、Run 或授权信息。首期唯一合法 shape 为 `{"supi":"<SUPI>"}`，`additionalProperties:false`，`supi` 必填且匹配 `^imsi-[0-9]{5,15}$`；不合法的 SUPI 在 Plugin 侧即拒绝，不提交 Event。
- `responseSchema` 描述 `delivery.dispatch.body`。首期唯一合法值为 `null`；任何非 null JSON body 均视为 Delivery 契约违例，Plugin 回 `delivery.result` `failed`，且不得把该 JSON 当作业务响应。
- 原始请求 / 响应 bytes 不进入 `payload`、`body`、Base64 或任何 IPC JSON 字段，只经 F05 staging 与 Artifact descriptor 交接。

### 4.3 输入 / 输出 Artifact slot（冻结）

| slot | 方向 | mediaType | required | 空文件 |
|---|---|---|---|---|
| `amf.intent.payload` | Plugin → Host（入站） | `application/octet-stream` | 是，恰好 1 个 | 禁止 |
| `amf.intent.response` | Host → Plugin（出站） | `application/vnd.ca-agent.ue-intent-response.v1+json` | 是，恰好 1 个 | 禁止 |

- `required` 只表示该 slot 在本次 Event / Delivery 中必须出现，不是 `allow-empty`。两个 slot 的 `byteLength` 都必须大于 0；0-byte 请求按 §5.3 拒绝，0-byte 响应不得派发。
- 除上述两个 slot 外，首期不接受任何额外 slot；未知 slot、重复 slot、slot 方向不符均 fail-closed。出站 mediaType 由 SR-037 的版本化 Payload Profile 冻结；Plugin 只把它当 opaque 媒体类型，不据此解析 JSON。
- `stagingPath` 是相对于 Host 提供的 inbound / outbound staging 根目录的路径，不得是绝对路径、不得路径穿越或符号链接逃逸；`byteLength` 必须与真实文件长度一致。

### 4.4 规范化 Event（完整示例）

文件：`docs/SR/fixtures/amf-intent-handler.event.json`

~~~json
{
  "eventId": "evt-amf-0001",
  "ingressId": "amf.intent-handler",
  "eventType": "amf.intent-handler.request",
  "responseChannelId": "ch-amf-0001",
  "source": {
    "protocol": "amf-intent-handler",
    "peerId": "amf-open5gs-demo-1"
  },
  "payload": {
    "supi": "imsi-001010000000001"
  },
  "artifacts": [
    {
      "slot": "amf.intent.payload",
      "mediaType": "application/octet-stream",
      "stagingPath": "evt-amf-0001/intent.bin",
      "byteLength": 42
    }
  ]
}
~~~

| 字段 | 冻结规则 |
|---|---|
| `eventId` | Plugin 为每次 ingress 生成的非空不透明 ID（每进程至少 128-bit CSPRNG 随机或 UUIDv4）；在部署内唯一，不得由 SUPI、stream ID、responseChannelId 或 payload 摘要派生。Host 用它做 Event 去重与审计，不把它当业务幂等键。 |
| `ingressId` | 固定为 `amf.intent-handler`，与 Manifest `metadata.id` 一致；表示唯一 AMF IntentHandler ingress。 |
| `eventType` | 固定为 `amf.intent-handler.request`，与 Manifest 声明一致；它是根 Intent Understanding Skill 的可信入口选择标识，不代表任何业务 Intent 或 Operation。 |
| `responseChannelId` | Plugin 为当前 HTTP/2 stream 生成的本地短期 handle，仅用于把 `delivery.dispatch` 写回本 stream；每条 stream 独立，不复用、不持久化、不跨请求缓存。 |
| `source.protocol` | 固定为 `amf-intent-handler`（部署协议标识），不是业务 Intent 名。 |
| `source.peerId` | AMF 部署配置中为当前对端配置的稳定 peer 标识（部署级，不是 SUPI）；Plugin 不得用 SUPI、IP:port 或 stream 动态值替代。 |
| `payload.supi` | `POST /intent/supi/{supi}` 路径的 percent-decoded 原值，必填、非空、匹配 `^imsi-[0-9]{5,15}$`；Plugin 不做映射、补全或缓存。 |
| `artifacts[]` | 恰好 1 个 `amf.intent.payload` descriptor；字段固定 `slot`、`mediaType`、`stagingPath`、`byteLength`，不含 `contentId`（AMF 不提供 multipart Content-ID），不含 artifactRef / Run / Skill 身份。 |
| `externalRequestId` | AMF 不提供稳定跨请求身份，因此该键必须**完全省略**，不得写 `null`、空串，也不得用 SUPI、stream ID、responseChannelId、eventId 或 payload 摘要合成。 |
| 禁止字段 | 不得出现 `runId`、`skillId`、`artifactRef`、`responseObligationId`、`deliveryId`、`correlationId` 或 Capability Grant；出现即由 Host fail-closed。 |

`amf.intent-handler.request` 是根 Intent Understanding Skill 的可信入口选择标识。根 Skill 通过 `assurance/contract.yaml` 中的 when 确定性选择，不得预先读取用户文本推断业务 Intent。

首期请求业务 Profile 为 `ue-intent/utf8-natural-language-v1`，但该语义不改变本 SR 的 opaque-byte 传输契约。Plugin 不检查 UTF-8、不识别自然语言、不调用 LLM。

## 5. 二进制响应交付与断连 / 空 Body 边界

### 5.1 `delivery.dispatch` 的二进制映射

Host 创建并拥有 response obligation、Run 和 Artifact identity；Plugin 不生成、持有或持久化跨请求幂等身份。首期每次成功处理只允许**恰好一个** outbound descriptor（`amf.intent.response`），完整示例见 `docs/SR/fixtures/amf-intent-handler.delivery.json`：

~~~json
{
  "deliveryId": "del-amf-0001",
  "responseObligationId": "obl-amf-0001",
  "responseChannelId": "ch-amf-0001",
  "eventType": "amf.intent-handler.request",
  "statusCode": 200,
  "headers": {
    "content-type": "application/vnd.ca-agent.ue-intent-response.v1+json"
  },
  "body": null,
  "artifacts": [
    {
      "slot": "amf.intent.response",
      "mediaType": "application/vnd.ca-agent.ue-intent-response.v1+json",
      "stagingPath": "del-amf-0001/response.bin",
      "byteLength": 64
    }
  ]
}
~~~

冻结规则：

1. **唯一 outbound descriptor。** `artifacts` 必须恰好包含 1 个 descriptor，`slot=amf.intent.response`、`mediaType=application/vnd.ca-agent.ue-intent-response.v1+json`、`byteLength>0`；多于 1 个、slot 不符、mediaType 不符或 `byteLength=0` 均使 Plugin 拒绝本次 Delivery，回 `delivery.result` `failed`，且不写 HTTP 响应。
2. **`body` 恒为 `null`。** 二进制响应只经 outbound Artifact 交付；`body` 非 null 视为契约违例。禁止把原始 bytes、Base64、hex 或文件分片放入 IPC JSON。
3. **`statusCode` / `headers` 由 Host 决定。** Host 依 SR-037 的业务结果给出 HTTP 状态与 header 集合；Plugin 原样写出，不得按自身判断改写业务状态。Plugin 只允许设置 `Content-Type` 为 descriptor 的 `mediaType`、由真实文件长度计算 `Content-Length`；若 Host headers 中已给出同名 header，其值必须与 descriptor / 真实长度一致，否则 Delivery `failed`，不得静默覆盖。
4. **Host staging ↔ Plugin HTTP response 对应关系。** Host 把本次响应 Artifact 的精确 bytes 写入 **outbound** staging 根下的相对 `stagingPath`；Plugin 只读取该文件并逐字节写入当前 `responseChannelId` 对应的 HTTP/2 stream。Plugin 不得读取 inbound 目录、不得访问其他 Delivery 的路径、不得自行创建文件。
5. **HTTP 状态 ≠ 业务响应状态。** HTTP 2xx 只表示响应 Artifact 已按协议写出；业务结果（已理解 / 待澄清 / 已接受 / 已拒绝 / 加速准备中 / 已生效 / 失败 / UNKNOWN）由 SR-037 定义的响应 Artifact 字节表达。HTTP 4xx / 5xx 只用于传输或协议层失败，不得用 HTTP 状态码替代业务结果，也不得把业务失败伪装成 2xx 成功语义。
6. **写入完成后回 `delivery.result`**，只含 `deliveryId`、`disposition=delivered` 与可选 `statusCode`；不得回传 `responseObligationId`、`responseChannelId`、`runId`。写流失败或客户端已断开时回 `failed` / `unknown`，不改变 Owner outcome。
7. **无合法响应 Artifact 时不得伪造成功 ACK。** Host 应生成 SR-037 规定的非空响应 Artifact；没有则不得 dispatch。

### 5.2 客户端断连（首期冻结行为）

现有 IPC 只有 Host → Plugin 的 `host.cancel`，没有 Plugin → Host 的取消消息。因此首期 Plugin **不得**声称或实现“向 Host 取消 Run”：

- 客户端断连时，Plugin 只释放当前 `responseChannelId` 的本地 waiter，标记该 channel 不再可写；不发送 `host.cancel`，也不新增任何 Plugin→Host 取消帧。
- Host Run 继续执行并完成其 response obligation；Host 不因 HTTP 连接断开而自动重放、回滚或重开 Run。
- 断连后迟到的 `delivery.dispatch` 仍可到达 Plugin。Plugin 必须按 `responseChannelId` 识别已终结 channel，丢弃该 Delivery，不写任何 HTTP stream、不把 bytes 转投其他 stream，并回 `delivery.result` `disposition=unknown` 与安全诊断。
- 任何断连、Delivery unknown、Plugin 退出或 Host 退出都**不得触发业务重放**，也不得重复执行 Mutation；Host 记录 `unknown`，不把原义务标记为 delivered。

### 5.3 空 Body（确定性拒绝）

F05 §7 只允许在 slot 明确允许空值时接受空文件；当前 Manifest slot 声明没有 `allow-empty` 字段，`required` 不是空文件许可。故首期：

- 请求体 0 字节：Plugin 在本地拒绝，返回 HTTP 400、无响应 body，不写 staging、不提交 `ingress.event`、不创建 Run / obligation。
- 若 0-byte Artifact 仍到达 Host：Host 按 F05 拒绝导入，回 `ingress.ack` `rejected`，不创建 Run；该 Event 不得进入模型或 Skill。
- 响应体 0 字节：Host 不得 dispatch；若仍出现 `byteLength=0` 的 outbound descriptor，Plugin 拒绝并回 `failed`，不写 200。
- 不得用 `required:false`、`body=null` 或 HTTP 204 表达“空内容合法”。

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
- Host Manifest v1alpha1 当前不解析 `events[].artifacts.input[]` / `responses[].artifacts.output[]`；本 SR 的两个 slot 由 §4.3 与 F05 运行时校验固定，Manifest 增加 slot 声明属于独立后续变更，未完成前不以未支持字段构造示例。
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
| AC-033-02 | 原始请求字节逐字节保真；覆盖有效 UTF-8、非 UTF-8 字节和并发请求；Plugin 不解码、不改写、不 Base64、不将 bytes 写入 IPC JSON。0-byte 请求按 §5.3 确定性拒绝（HTTP 400、无 Event / Run）；`required` 不得被解释为 `allow-empty`，若 0-byte Artifact 到达 Host 必须 `ingress.ack` rejected。 |
| AC-033-03 | Event、SUPI 与 Artifact slot 正确；每条 HTTP/2 stream 独立 responseChannelId；不虚构 type/PTI/payload_id/request ID；Host 负责 Skill / Run。 |
| AC-033-04 | 复用 Host response obligation 和 Delivery；`delivery.dispatch` 的 `body` 恒为 `null`，响应 bytes 只在唯一 `amf.intent.response` descriptor 中；Plugin 按 Host `statusCode` / `headers` 写出，`Content-Type` 与 `Content-Length` 必须与 descriptor / 真实长度一致；HTTP 2xx + 非空 body；业务结果不由 HTTP 状态码代替；无合法 Artifact 不伪造 ACK。 |
| AC-033-05 | Host / Skill 成功、业务等待/失败、无输出、空输出、Delivery unknown、客户端断连和 Host/Plugin 退出均有明确协议结果。断连只释放本地 waiter、不向 Host 发取消、Run 继续；迟到 Delivery 丢弃并回 `unknown`；不得伪造 ACK、自动重试或重放。 |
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
| 2026-12-01 | 0.3.0 | 冻结 SR-033 Event / Manifest / 二进制响应契约：加入可执行 plugin.yaml、requestSchema / responseSchema、两个 slot、完整 normalized Event、`externalRequestId` 省略规则、`delivery.dispatch` 的 statusCode / headers / body=null / 唯一 outbound descriptor、断连与空 Body 确定性行为；AC-033-02/04/05 同步 | 关闭独立复评 P1-02/P1-03/P1-04/P1-05：原设计只有 Event type 与 slot 名称，无法实施且空 body 与 F05 冲突 | IR-010；F05；F10；SR-034/037；Review #6128570142；PR #170 |
