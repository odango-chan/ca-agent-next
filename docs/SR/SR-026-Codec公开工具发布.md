# SR-026：Codec公开工具发布

> 文档类型：软件需求（SR）  
> SR 版本：0.2.16
> 状态：整项 DRAFT；§2.3 已按独立设计复评 #171 完成 P1-01/02/03 设计修订；§2.4 已按真实 0xC9/0xCB 语义修订为 Requested / Authorized 双层 Profile（2026-12-03），等待针对性复评；SR-029 仅 Provider 3/3 子集 READY_FOR_IMPLEMENTATION，SR-026 仍未 READY；Provider 2.0.0 Release 已发布（ca-client-tools `v2.0.0`，0xD1 Interface Package 与 normative Schema 逐字节一致，见 §2.5），但 AC-026-02/03 产品验收与 G0-06 仍 NOT_RUN。
> 下一步：对 v0.2.9（§2.3 0xD1 Profile + §2.4 Modify 双层 Profile + §2.5 Provider 2.0.0 发布物复核）修订快照做针对性独立复评；通过并合并后再创建 ca-client-tools 独立 T2 实施 Issue，不复用 #44/#45。
> 阶段依据：[独立设计复评 #171](https://github.com/odango-chan/ca-agent-next/issues/171#issuecomment-7270489123)（Next main `a309537630c7c481208771147c3ea2a318144592`，SR-026 v0.2.3）；§2.3 修订见 #171，§2.4 修订见 #191/#193 与 env-openamsm@989e064c、ca-client-tools@99541d9c。
> 创建日期：2026-11-26  
> 修订日期：2026-12-03\
> 上游需求：IR-006  
> 设计依据：F03.05 v0.4.14 §6.4/§6.7/§8.2.1、F05 v0.4.13、SR-010 v0.2.19 与 EC03 外部生产端复验。\
> 关联 Issue：ca-agent-next#12（设计）、ca-agent-next#171（独立设计复评）、ca-agent-next#191（0xC9 提案）、ca-agent-next#193（第一批收敛 Goal 检查点）  
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：见 §4；本批仅验收指定 NAS Decode。

## 0.A 最新发布输入与剩余 Codec 资格化边界（2026-11-30）

CA-SL 1.6.0 作者语言已由 ca-skills 正式发布：[Release `ca-sl-1.6.0`](https://github.com/odango-chan/ca-skills/releases/tag/ca-sl-1.6.0)（Tag commit `ce6301fd83f7e214044c7c13c3dcc400a6ec0b95`），其 `languageTarget=connectionagent.io/v1.6.0` 可作为新 Provider Package 的固定语言输入。**本项上游语言阻塞已解除，但本 SR 的产品阶段仍 DRAFT / BLOCKED_EXTERNAL_INPUT**。

生产者仍应按 §2.2 固定的唯一目标实现 Provider **2.0.0、3/3 Capability↔Callable（2 个查询 READ + 1 个 Codec READ）、v2 no-hash Artifact Channel**。首批 `0xD1` NAS Release Request 只准在正式 Codec READ 机器 Schema、Slot、Result Profile、handler、正反 Golden 与测试/Release 均具备后计为 G0-07 可用；现有 `protocol/nas5gsm` 库、T0 预选择 discriminator 和历史 PR #39 不等同于 Agent Tool。0xC9 Modify、NGAP 需要各自独立资格化。Provider 2.0.0 Release 已发布（v2.0.0，见 §2.5），但 0xD1 真实进程 `initialize/catalog/invoke`、SR-010 消费 E2E 与 G0-06 资格化证据仍缺；AC-026-02/03 与 AC-026-04～06 保持 NOT_RUN/BLOCKED，不因语言发布或发布包存在自动转为 PASS。

## 0. 本轮设计评审入口（2026-11-26）

本 SR 已提交 [Issue #12](https://github.com/odango-chan/ca-agent-next/issues/12) 的中央设计审查；**主状态 `DRAFT` 与设计 `REVIEW_REQUESTED` 独立，实施 READY/产品 PASS 均未获得**。新语言架构见 [SR-029](SR-029-Capability-first-Skill作者接口与Callable一对一绑定.md) 和 [PR #45](https://github.com/odango-chan/ca-agent-next/pull/45)。

- **本轮审查重点：**核查 Codec 的独立 READ 能力、公开 Capability ID/唯一 Callable Binding、私有 backend 选择、严格 Schema 与真实字节向量。
- **未发布/未证据项：**现有 Provider 2 Capability / 11 历史 Callables 不是 1.6.0 公共模型；新绑定与 Codec 公开契约须由 ca-client-tools Owner 冻结，AC 未运行。
- **统一目标：**CA-SL **1.6.0 ONLY**；Skill-facing 只有 Capability ID，公开 Capability↔Callable 严格双向一对一；旧语言、Compiler DTO、Artifact、Bundle、别名、fallback 与迁移兼容均禁止。旧源 Schema/fixture/发布身份只用于只读历史审计；新机器契约由发布者冻结，不得自行猜测。
- **评审退出：**逐项核查范围/非目标、外部契约、失败语义和 AC；外部新合同未发布为 `BLOCKED`、产品未运行为 `NOT_RUN`。在独立评审通过前不得向 Harness 交付实施提示词。

## 1. 目标与前置

目标仓 ca-client-tools，功能 F03.05 / EC03，消费方 ca-agent-next SR-010。中央依据为 F03.05 §8.2、§11 及 [Tool Interface 与 Provider 集成设计](../设计说明书/F03-Plugin平台/Tool%20Interface%20与%20Provider%20集成设计说明书.md#ec03-外部生产端与复验)。现状为 Provider v1.2.0 有 11 个 READ，Codec 候选 PR #39 有本地库和 Worker。先固定可复验的 Phase B revision，仅选已通过正反向 fixture 的一类 NAS Decode 做第一批。现有 11 个公开导出和 Owner 契约不包含此操作。

## 2. 在源仓交付

1. 以 `protocol/codec/nas.go` 的 DecodeNAS 与同目录测试为输入，固定一个已支持的消息类型、原始输入和预期 JSON。声明新的公开 Callable ID、Capability membership、READ、精确输入输出 Schema、输入 artifact slot 和媒体类型。READY 前由 Provider 所有者在本节登记精确 ID、Schema、handler 与版本，不由消费端命名。
2. 在 `internal/provider/` 接入进程内本地 handler，通过 Host artifact channel 取原字节；结果不经过远端 SBI，拒绝错误 slot、非法消息与超限。以现有 v2 schema 实测能否合法表示本地结果；若必须改变冻结 envelope，先给出版本化契约、Driver 选择和兼容测试，再启动该部分。
3. 同步 Provider 发布包生成器、公开 Interface、bindings 和私有 backend catalog；真实进程只在声明的 ID 上响应。将构建所得包交给 Next，禁止直接从分支代码导入 Go 库作为 Tool。包的新增版本使用纯数字 SemVer。

## 2.2 中央固定的生产端接口契约（设计目标，尚未发布）

本 SR 不再把公开机器身份留给 Provider Owner 在实施时临时选择。以下值是 Next 中央设计目标；生产仓负责实现、测试和发布，不得自行改名或扩大首批消息范围。

| 项目 | 唯一目标值 |
|---|---|
| Capability ID | protocol.nas.5gsm.release-request.decode |
| Callable ID | ca-client-tools.codec.nas.5gsm.release-request.decode |
| Interface Package ID | urn:wtlab:ca-client-tools:openamsm-sbi-interface |
| Interface Package / Provider 目标 SemVer | 2.0.0 |
| Runtime Bindings Sidecar | ca.tool-provider-runtime-bindings/v2 |
| Provider Wire Protocol | ca-client-tools.provider/v2 |
| Host Artifact Channel | ca-host.artifact-store/v2（no-hash Demo Channel；v1 SHA-256 仅为历史契约，不复用） |
| Output Schema | schemas/codec/nas-pdu-session-release-request-output.schema.json；`$id=urn:wtlab:ca-client-tools:openamsm:codec-nas-pdu-session-release-request-output:v1` |
| Provider 私有 Catalog | ca-client-tools.provider-bindings/v3（typed artifact input；v2 保持冻结） |
| 首批消息 | NAS 5GSM PDU Session Release Request 0xD1 / PDUSessRelReq |

Provider Interface Package 的公开闭包固定为 3 Capability / 3 Callable：

| Capability | 唯一 Callable |
|---|---|
| openamsm.smf.mas.context.read | ca-client-tools.openamsm.smf.mas.context.read |
| openamsm.nf.metrics.read | ca-client-tools.openamsm.nf.metrics.read |
| protocol.nas.5gsm.release-request.decode | ca-client-tools.codec.nas.5gsm.release-request.decode |

前两项分别使用封闭 contextKind、resourceKind selector；第三项是协议级 Codec READ。Capability↔Callable 严格双向一对一，私有 backendOperationId 不进入公开 Package 或 Skill 作者源。

**Input：**公开 Input Schema 为 type: object、空 properties、additionalProperties: false。原始 NAS bytes 不作为 Skill / LLM 参数，不接受 Base64、文件路径或 URL。Host 通过 Runtime Bindings 私有参数 n1_sm（source PRIVATE_MATERIAL）注入当前 Invocation 的 n1Message Artifact，mediaType=application/vnd.3gpp.5gnas；Provider catalog descriptor 按 §6.7 的私有 Catalog v3 固定 artifactSlots.inputs.pointer=/n1_sm。Host 只注入当前 Invocation 授权的 opaque reference。

**Output：**规范性 Schema 固定在 Provider Interface Package 的 `schemas/codec/nas-pdu-session-release-request-output.schema.json`；Next 设计仓 normative source 为 [同路径](../设计说明书/F03-Plugin平台/schemas/codec/nas-pdu-session-release-request-output.schema.json)，`$id=urn:wtlab:ca-client-tools:openamsm:codec-nas-pdu-session-release-request-output:v1`，JSON Schema 2020-12。顶层与每层均闭合（`additionalProperties: false`），required 为 `protocol`、`status`、`messageType`、`messageTypeCode`、`rawLength`、`qualification`、`diagnostics`。

- `protocol=NAS`；`messageType` 枚举 `PDU_SESSION_RELEASE_REQUEST` / `PDU_SESSION_RELEASE_COMPLETE` / `UNKNOWN`；`messageTypeCode` 0～255；SUCCESS 必须为 `PDU_SESSION_RELEASE_REQUEST`/209。
- `header` 在非 INVALID 时必填：`extendedProtocolDiscriminator=46`、`pduSessionIdentity=1～15`、`procedureTransactionIdentity=0～254`。
- 首批 `2e 05 01 d1` 是 header-only，`message` 固定为 `{}`；不得合成 Cause5GSM、ePCO 等未资格化字段。
- `qualification` 必含 complete、qualified、rawPreserved、structuralParse、projectionValid、reencodeEligible、reencodeVerified、consumedBits、totalBits、ieToDo；`ieToDo` 始终为数组，空为 `[]`；`reencodeVerified=true` 蕴含 `reencodeEligible=true`。
- 状态与诊断映射、bit 语义、有效 Observation 条件按 F03.05 v0.4.14 §8.2.1 冻结；`consumedBits`/`totalBits` 对 `2e 05 01 d1` 分别为 32/32；错误 EPD 必须 `INVALID`。
- 原始 bytes 不返回、不 Base64 化，继续由 Host ArtifactStore 持有；只返回 `rawLength` 和保留/往返验证标志。

**执行：**Provider 进程内直接调用 Go protocol/codec NAS Facade；不启动 Python Worker 子进程、不发远程 SBI、不修改 Owner 状态。首批正例 2e 05 01 d1；截断 2e 05 01 必须 INVALID；2e 05 07 d4 对该 Capability 必须 UNSUPPORTED_MESSAGE。其他 NAS / NGAP 消息不因底层库可解码而自动进入公开范围。

**发布边界：**以上是中央设计目标，不表示 Package、Schema、Golden、handler 或 Release 已存在。Provider 2.0.0 必须实现并发布该契约；v1.2.0 / PR #39 仅作为历史 Provider / Codec 库来源。v1 Artifact Channel 的 SHA-256 规则不得被静默忽略；Provider 2.0.0 只消费 v2 no-hash Channel.

## 2.3 按独立设计复评 #171 完成的 P1 修订（2026-11-30）

本版只闭合 #171 指出的 P1/P2 设计缺口，**不改变 SR 主状态 DRAFT，不创建 T2 实施 Issue**。

### 2.3.1 P1-01 — Output Schema 规范性冻结

- 新增 normative Schema：[nas-pdu-session-release-request-output.schema.json](../设计说明书/F03-Plugin平台/schemas/codec/nas-pdu-session-release-request-output.schema.json)，`$id=urn:wtlab:ca-client-tools:openamsm:codec-nas-pdu-session-release-request-output:v1`。
- 冻结顶层/嵌套 `additionalProperties: false`、required、枚举、数值范围、null/省略语义；`message` 首批固定 `{}`。
- 状态映射按 #171 Q3：错误 EPD/短 header/PSI/PTI 越界/截断或非法 IE length → `INVALID`（固定 `messageType=UNKNOWN`、`messageTypeCode=0`、**不输出 header/message**）；未知类型 → `UNSUPPORTED_MESSAGE` + `UNKNOWN`/原始字节值 + `MESSAGE_TYPE_UNKNOWN`；D4 → `UNSUPPORTED_MESSAGE` + `PDU_SESSION_RELEASE_COMPLETE`/212 + `MESSAGE_TYPE_OUT_OF_SCOPE`；不支持 IE → `UNSUPPORTED_IE` + D1/209 + `NAS_UNKNOWN_IEI`；重复 IE → `DUPLICATE_IE` + D1/209 + `NAS_DUPLICATE_IEI`；上游 IEToDo → `PARTIAL` + D1/209 + `NAS_IE_TODO`；结构可解析但资格不足 → `NOT_QUALIFIED` + D1/209 + `NAS_NOT_QUALIFIED` 或 `NAS_ROUND_TRIP_MISMATCH`。
- `diagnostics` 每个结果恰好包含一次 `RAW_BYTES_PRESERVED`，其余 code 与 status 一一对应；不得为空、不得携带无关 code，不再使用无触发场景的 `NAS_UNSUPPORTED_MESSAGE`。
- `complete=true` 仅用于 SUCCESS 与结构性完整的 NOT_QUALIFIED；PARTIAL/UNSUPPORTED_MESSAGE/UNSUPPORTED_IE/DUPLICATE_IE/INVALID 均为 false。`structuralParse` 除 INVALID 外为 true。
- `consumedBits` 冻结为：INVALID=0；UNSUPPORTED_MESSAGE=32（仅 header）；UNSUPPORTED_IE/DUPLICATE_IE 为 `32 ≤ consumedBits < totalBits` 且指向第一个问题 IE header；SUCCESS/PARTIAL/NOT_QUALIFIED=totalBits。`2e 05 01 d1` 为 32/32。
- `ieToDo` 始终为数组：PARTIAL 必须非空并含实际待处理 IEI；其余状态必须为 `[]`。`reencodeVerified=true` 蕴含 `reencodeEligible=true`。
- 有效 Observation 条件追加 `reencodeEligible=true`；`reencodeVerified` 不替代 `qualified`。
- status→`consumedBits`/`ieToDo`/`complete` 矩阵属于 Producer 规范性不变量，超出标准 JSON Schema 表达能力；Provider conformance tests 与 Runtime Result 校验必须执行 [conformance fixtures](../设计说明书/F03-Plugin平台/schemas/codec/nas-pdu-session-release-request-output.conformance.json)（32 个 cases，参考 runner：`validate_codec_output_conformance.py`），不得以 `check_schema` 通过代替。

### 2.3.2 P1-02 — Artifact Channel 七字段对齐

- F03.05 §6.4 改为七字段闭合对象：`apiVersion`、`baseUrl`、`processToken`、`requestTimeoutMs`、`maxArtifactBytes`、`maxAggregateBytes`、`maxAttachments`；`apiVersion` 必须为 `ca-host.artifact-store/v2`。
- 缺失 channel → artifact-bearing binding `NOT_CONFIGURED`；存在但 `apiVersion` 缺失/错误或字段非法 → initialize `PROVIDER_CONFIGURATION_INVALID`。
- Provider wire frame / method identity 仍为 `ca-client-tools.provider/v2`；Provider 2.0.0 必须严格接受并校验七字段，不得声称当前六字段实现已兼容。
- 不回退 v1、不接受/忽略 v1 SHA-256 字段。

### 2.3.3 P1-03 — typed artifact input 与私有 Catalog v3

- F03.05 新增 §6.7：Provider 2.0.0 的 typed artifact input 使用私有 Catalog identity `ca-client-tools.provider-bindings/v3`；现有 v2 不静默修改。
- v3 binding 的 `artifactSlots` 对 typed artifact binding 必须存在；`inputs`/`outputs` 均为必需数组，每项恰含 `slot`（非空字符串）、`pointer`（RFC 6901 JSON Pointer，仅允许 `~0`/`~1`）、`mediaType`（非空）、`required`（boolean），同方向 slot 唯一；规范性形状与 15 个 conformance cases 见 [artifact-slots.schema.json](../设计说明书/F03-Plugin平台/schemas/catalog/artifact-slots.schema.json) 与 [artifact-slots.conformance.json](../设计说明书/F03-Plugin平台/schemas/catalog/artifact-slots.conformance.json)。本 Codec 固定 `inputs=[{slot:n1Message,pointer:/n1_sm,mediaType:application/vnd.3gpp.5gnas,required:true}]`，`outputs=[]`。
- **Host 验证责任：** Host 不读取 Provider binary 内的 embedded Catalog，也不发现未声明 ID；但必须通过显式 `catalog` API 对 provider.yaml/Runtime Bindings 已声明 ID 的 descriptor 逐项比较 `backendOperationId`、`Effect`、`artifactSlots`（`inputs`/`outputs`、`slot`、`pointer`、`mediaType`、`required`）。任一差异、缺项、重复 slot 或不可解析描述符 → binding unavailable，禁止 invoke，零 Provider 业务调用。
- `artifactSlots` 只进入私有 Catalog/Provider descriptor；公开 Input Schema 仍为空闭合对象，`n1_sm` 仍由 Runtime Bindings 以 `PRIVATE_MATERIAL` 注入；不改变 Compiler `/2` 公开 Schema closure。
- Provider 2.0.0 `catalogVersion=3`；公开 Capability/Callable 仍严格 3/3。

### 2.3.4 P2-01 — 稳定 diagnostic code

冻结最小集合：`NAS_HEADER_INVALID`、`NAS_LENGTH_INVALID`、`MESSAGE_TYPE_UNKNOWN`、`MESSAGE_TYPE_OUT_OF_SCOPE`、`NAS_UNKNOWN_IEI`、`NAS_DUPLICATE_IEI`、`NAS_IE_TODO`、`NAS_NOT_QUALIFIED`、`NAS_ROUND_TRIP_MISMATCH`、`RAW_BYTES_PRESERVED`；移除无触发场景的 `NAS_UNSUPPORTED_MESSAGE`。

| status | 必需 code（除每个结果恰好一次的 `RAW_BYTES_PRESERVED`） |
|---|---|
| SUCCESS | 无（即仅 `RAW_BYTES_PRESERVED`） |
| PARTIAL | `NAS_IE_TODO` |
| UNSUPPORTED_MESSAGE（未知类型） | `MESSAGE_TYPE_UNKNOWN` |
| UNSUPPORTED_MESSAGE（D4） | `MESSAGE_TYPE_OUT_OF_SCOPE` |
| UNSUPPORTED_IE | `NAS_UNKNOWN_IEI` |
| DUPLICATE_IE | `NAS_DUPLICATE_IEI` |
| INVALID | `NAS_HEADER_INVALID` 或 `NAS_LENGTH_INVALID`（二选一） |
| NOT_QUALIFIED | `NAS_NOT_QUALIFIED` 或 `NAS_ROUND_TRIP_MISMATCH`（二选一） |

`RAW_BYTES_PRESERVED` 是每个结果的固定诊断，不允许重复；其余 code 必须与 status 一一对应，不得为空或携带无关 code。`message` 为非规范性文本，消费端不得解析。

### 2.3.5 出口

本修订仍需针对性独立复评并合并；在此之前 SR-026 保持 DRAFT，不创建 T2 Issue，不开始 T2 产品实施，不合并 PR #46，不发布 Provider 2.0.0。SR-029 的 Provider 3/3 子集已由 #171 判为 `READY_FOR_IMPLEMENTATION`，但整项状态不变。

### 2.4 后续批次提案：NAS Modify 的 Requested / Authorized QoS 双层 Profile（Issue #191）

本节是独立 DRAFT，实施目标为 ca-client-tools Provider 的下一版本公开成员。它不改变 §2.2 已冻结的 0xD1 Profile 与 Provider 2.0.0 的 3/3 公开闭包；新增 Profile 的版本号与是否进入同一 Package 由独立评审确定。[Issue #191](https://github.com/odango-chan/ca-agent-next/issues/191) · [Go 解码与 OpenAMSM Oracle](https://github.com/odango-chan/ca-client-tools/pull/26) · 中央检查点 #193。

#### 2.4.1 语义基线：Requested QoS 与 Authorized QoS 不是一件事

| 方向 | 消息 | 语义 | 权威字段 | 5QI 的地位 |
|---|---|---|---|---|
| UE→网络 | 0xC9 PDU Session Modification Request（201） | Requested QoS：UE 请求的目标 | QFI + GFBR UL/DL + MFBR UL/DL | **不是请求目标**；wire 上即使出现也不是授权 5QI |
| 网络→UE | 0xCB PDU Session Modification Command（203） | Authorized QoS：网络授权的最终结果 | QFI + 5QI + 授权 GFBR/MFBR | **唯一的权威 5QI 来源** |

固定版本证据（只读上游，未修改）：

| 证据 | 内容 |
|---|---|
| [env-openamsm@989e064c `gsm-handler.c` L404-L477](https://github.com/odango-chan/env-openamsm/blob/989e064cc02d4851d1e334a226bbcfd37524d5a3/upstream/openamsm/src/smf/gsm-handler.c#L404-L477) | 真实 SMF 处理 Requested QoS flow descriptions 时，`OGS_NAX_QOS_FLOW_PARAMETER_ID_5QI` 分支是 `/* Nothing */`；只消费 GFBR UL/DL 与 MFBR UL/DL。 |
| [env-openamsm@989e064c `gsm-build.c` L807-L827](https://github.com/odango-chan/env-openamsm/blob/989e064cc02d4851d1e334a226bbcfd37524d5a3/upstream/openamsm/src/smf/gsm-build.c#L807-L827) | SMF 构造 0xCB Authorized QoS flow description 时，先写 5QI（来自会话 QoS），再写 GBR/MBR。0xCB 才是授权 5QI 的载体。 |
| [ca-client-tools@99541d9c `modify-request.expected.json`](https://github.com/odango-chan/ca-client-tools/blob/99541d9c987ca867f289b98b6ba009eafe3c23af/testdata/nas5gsm/openamsm-oracle/modify-request.expected.json) | 独立 OpenAMSM 原生 C Oracle 的 0xC9 向量：QFI 1、operation MODIFY、E=1、四项 bps，无 5QI；解码成功。 |
| [ca-client-tools@99541d9c `modify-command.expected.json`](https://github.com/odango-chan/ca-client-tools/blob/99541d9c987ca867f289b98b6ba009eafe3c23af/testdata/nas5gsm/openamsm-oracle/modify-command.expected.json) | 同一 C Oracle 的 0xCB 向量：QFI 1、5QI 9、四项 bps。 |
| Scheme C 实跑向量 `2e0101c9…`（33 B，`sha256:c174ea8d…`，账本事件 15） | wire 上带有一个 5QI 参数（id 1、值 1）。它只证明该测试编码器写入了该参数，**不能**证明它是请求目标或授权结果。 |

由此固定以下规范约束：

1. 0xC9 Profile 的 Result **不得包含 `five_qi`**；不得从 0xCB、Owner 状态、会话配置或任何外部信息推断/合成 5QI；不得把 0xCB 的 5QI 伪装成 0xC9 的解码结果。
2. Requested QoS 与 Authorized QoS 必须是**两个独立 Capability、两个封闭 Result Schema、各自独立校验**；不得合并为一个字段集合，也不得用一个 tagged union 暗中扩张公开 Callable。
3. 缺少 0xCB Authorized QoS，或 0xCB 无法与 0xC9 关联时，只能声明 `REQUESTED_ONLY`，**不得**声明已获得完整、有效的 QoS 状态。

#### 2.4.2 两个独立 Profile

| 项目 | Profile A：Requested QoS | Profile B：Authorized QoS |
|---|---|---|
| Capability | `protocol.nas.5gsm.modification-request.decode` | `protocol.nas.5gsm.modification-command.decode` |
| 唯一 Callable | `ca-client-tools.codec.nas.5gsm.modification-request.decode`，observation / READ | `ca-client-tools.codec.nas.5gsm.modification-command.decode`，observation / READ |
| 消息 | 0xC9 / 201 | 0xCB / 203 |
| Result Schema | [nas-pdu-session-modification-request-output.schema.json](../设计说明书/F03-Plugin平台/schemas/codec/nas-pdu-session-modification-request-output.schema.json) | [nas-pdu-session-modification-command-output.schema.json](../设计说明书/F03-Plugin平台/schemas/codec/nas-pdu-session-modification-command-output.schema.json) |
| 结果字段 | `requestedQosFlow`：`qfi`、`gfbr_ul`、`gfbr_dl`、`mfbr_ul`、`mfbr_dl` | `authorizedQosFlow`：`qfi`、`five_qi`、`gfbr_ul`、`gfbr_dl`、`mfbr_ul`、`mfbr_dl` |
| `qosAuthority` | 常量 `REQUESTED_ONLY` | 常量 `AUTHORIZED` |
| 首批实现状态 | Go 解码与独立 C Oracle 已存在；Provider 入口 `NOT_STARTED` | 独立 C Oracle 向量已存在；解码投影与 Provider 入口 `NOT_STARTED` |

两者共用同一 Host 注入契约：公开 Input Schema 为 `type: object`、空 `properties`、`additionalProperties: false`；原始 NAS bytes 不是 Skill/LLM 参数，不接受 Base64、文件路径或 URL。Host 通过 Runtime Bindings 私有参数 `n1_sm`（`PRIVATE_MATERIAL`）注入当前 Invocation 的 `n1Message` Artifact，`mediaType=application/vnd.3gpp.5gnas`；Provider 私有 Catalog descriptor 固定 `artifactSlots.inputs=[{slot:n1Message,pointer:/n1_sm,mediaType:application/vnd.3gpp.5gnas,required:true}]`、`outputs=[]`。Codec 不执行 Owner Mutation、不发远端 SBI、不回传原始 N1。

#### 2.4.3 Profile A（0xC9 Requested QoS）成功范围与失败语义

**成功范围。** EPD 46、type 201、PSI 1–15、PTI 1–254；恰好一个 Requested QoS flow descriptions IE（IEI `0x79`，TLV-E，顶层唯一）；IE 内恰好一条 flow；operation = MODIFY（`011`）、E = 1；GFBR UL/DL 与 MFBR UL/DL 四个参数各出现一次且全部存在；四项 bps 可精确转换为 `1..4000000000000` 的规范十进制字符串（无前导零；上限 = Owner `OGS_MAX_BITRATE_NGAP`，超出则 Owner 必然 VALIDATE，不得作为合格目标）；QFI 1–63；GFBR ≤ MFBR（上行与下行分别比较；Owner 对 `gbr > mbr` 返回 VALIDATE）。四项 bps 与该六项之外的信息不输出。

- **wire 上出现 5QI 参数（id 1）时**：不进入 `requestedQosFlow`，附加唯一诊断 `NAS_FIVE_QI_NOT_AUTHORITATIVE`，其余字段仍可按请求目标资格化。该规则覆盖真实 Scheme C 向量，同时从结构上保证输出中不存在 5QI。
- **NOT_QUALIFIED**（保留合法 header 与原 type code，`requestedQosFlow` 不输出）：四个 bps 任一缺失 → `NAS_QOS_TARGET_INCOMPLETE`；operation 非 MODIFY → `NAS_QOS_OPERATION_OUT_OF_SCOPE`；E=0 → `NAS_QOS_FLOW_EXTENSION_UNSUPPORTED`；多于一条 flow → `NAS_MULTIPLE_QOS_FLOWS`；参数标识超出 1–5 → `NAS_QOS_PARAMETER_UNSUPPORTED`；bps 无法精确表示或超出 Owner 上限 4000000000000（`OGS_MAX_BITRATE_NGAP`）→ `NAS_BITRATE_OUT_OF_RANGE`；GFBR > MFBR（任一方向）→ `NAS_BITRATE_ORDER_INVALID`。
- **INVALID**（无 header）：错误 EPD、PSI 0 或 >15、PTI 0 或 >254、短 header → `NAS_HEADER_INVALID`；截断 IE、IE 长度溢出、空 IE → `NAS_LENGTH_INVALID`；重复 IE/参数、非零 spare bits、非法 bitrate unit 等无法按受限解码器解释的编码 → `NAS_ENCODING_INVALID`。
- **UNSUPPORTED_MESSAGE**（保留 header 与原 type code）：TS 24.501 已定义但不是 0xC9 的类型（0xCB、0xCC、0xD1 等）→ `MESSAGE_TYPE_OUT_OF_SCOPE`；未定义类型 → `MESSAGE_TYPE_UNKNOWN`。
- **UNSUPPORTED_IE**：出现非 `0x79` 的 IE（例如 Requested QoS rules `0x7A`）→ `NAS_UNKNOWN_IEI`；**DUPLICATE_IE**：重复 `0x79` → `NAS_DUPLICATE_IEI`。
- 每个结果恰好包含一次 `RAW_BYTES_PRESERVED`。本 Profile 是 lossy 投影：`reencodeEligible=false`、`reencodeVerified=false` 恒成立，禁止据投影重编码后发回 wire。
- Provider 必须按解码器 sentinel 错误类别映射上述矩阵，不得依赖错误字符串，也不得把 0xC9 的失败降级成其他消息类型的结果；任何未映射错误一律 fail-closed。
- **raw-frame 分类与参数 framing（Provider 实现要求，2026-12-03 以 Go codec 探针验证）。** 仅靠 Go decoder 的 sentinel error 不足以产生本 Profile 的精确 status/diagnostic 矩阵：`ErrUnsupported` 同时覆盖“消息类型不支持”与“未知 IEI / 未知参数标识”，`ErrMalformed` 同时覆盖截断、重复 IEI 与重复参数；`BitsPerSecond()` 另会对 64 位溢出返回错误。Provider 限定投影必须依次完成：
  1. 判定 EPD/PSI/PTI 与 `msg[3]`：header 问题 → `INVALID` + `NAS_HEADER_INVALID`；type 不是 0xC9 → `UNSUPPORTED_MESSAGE`（TS 24.501 已定义类型 → `MESSAGE_TYPE_OUT_OF_SCOPE`，未定义 → `MESSAGE_TYPE_UNKNOWN`）；
  2. 自行遍历顶层 IEI 序列：非 `0x79` → `UNSUPPORTED_IE` + `NAS_UNKNOWN_IEI`；重复 `0x79` → `DUPLICATE_IE` + `NAS_DUPLICATE_IEI`；长度溢出/截断/空 IE → `INVALID` + `NAS_LENGTH_INVALID`；
  3. 在 `0x79` 内按 `id + length` 遍历参数 framing：未知参数标识 → `NOT_QUALIFIED` + `NAS_QOS_PARAMETER_UNSUPPORTED`；重复参数 → `INVALID` + `NAS_ENCODING_INVALID`；bitrate unit 不在 1–25、或 `BitsPerSecond()` 溢出、或 bps 超出 Owner 上限 4000000000000（`OGS_MAX_BITRATE_NGAP`）→ `NOT_QUALIFIED` + `NAS_BITRATE_OUT_OF_RANGE`；GFBR > MFBR（任一方向）→ `NOT_QUALIFIED` + `NAS_BITRATE_ORDER_INVALID`；
  4. 仅当恰一条 flow、operation=MODIFY、E=1、只含四项 bps（optional 5QI 只进诊断）、且 GFBR ≤ MFBR 时 → `SUCCESS`。
  可复用 codec 的字段解析，但不得把其粗粒度 sentinel error 直接当作最终 status；若采用 additive codec 扩展（例如可跳过的未知参数），必须保持既有公开 Go API 不破坏并在 conformance runner 上实测。`INVALID` 只保留给 header、长度、重复 IE/参数等结构错误。

#### 2.4.4 Profile B（0xCB Authorized QoS）与关联校验

**成功范围。** EPD 46、type 203、PSI 1–15、PTI 0–254；恰好一个 Authorized QoS flow descriptions IE（`0x79`，顶层唯一）；IE 内恰好一条 flow；operation = CREATE 或 MODIFY、E = 1；5QI 参数（id 1）必须存在且仅一次；QFI 1–63；**GBR/MBR 为可选完整集合**——non-GBR 授权 flow 只含 5QI（OpenAMSM `gsm_encode_qos_flow_description()` 对零值不写 GBR/MBR，这是完整的授权结果而非缺数据），GBR 授权 flow 才含四项 bps；一旦出现任一 GBR 参数，四项必须齐全且 GFBR ≤ MFBR；四项 bps 上限与 Profile A 相同（1..4000000000000）。`authorizedQosFlow` 输出 QFI、5QI 与（存在时的）四项 bps 规范十进制字符串。

- 缺 5QI → `NOT_QUALIFIED` + `NAS_QOS_TARGET_INCOMPLETE`；GBR 参数出现但不完整（仅 1–3 项）→ `NOT_QUALIFIED` + `NAS_QOS_TARGET_INCOMPLETE`；GFBR > MFBR（任一方向）→ `NOT_QUALIFIED` + `NAS_BITRATE_ORDER_INVALID`；DELETE 等无授权参数的操作 → `NOT_QUALIFIED` + `NAS_QOS_OPERATION_OUT_OF_SCOPE`；其余状态/诊断矩阵与 Profile A 同构（`MESSAGE_TYPE_*`、`NAS_UNKNOWN_IEI`、`NAS_DUPLICATE_IEI`、`NAS_HEADER_INVALID`/`NAS_LENGTH_INVALID`/`NAS_ENCODING_INVALID`）。Profile B 不会产生 `NAS_FIVE_QI_NOT_AUTHORITATIVE`。
- **关联校验由消费端执行，不写进单个 Result 伪造**：Profile A 与 Profile B 结果必须同 PSI、同 PTI、同 QFI、同会话 generation，并属于同一 Modify procedure（以 PSI/PTI/generation + 原 Run/Procedure 标识关联）。任一不等、0xCB 缺失、或 0xCB 属于其他 procedure → 授权状态未建立（`AUTHORIZATION_UNRESOLVED`）。
- **到达时序**：0xCB 是网络在 mutation/N1 下发后产生的结果，通常晚于 0xC9，因此允许在**后续** Run/Invocation 中观测；关联是 procedure 级而非“同一原 Invocation 的 artifact”。每个 Observation 仍各自绑定其自身 Invocation 的 artifact slot，不得把后到的 0xCB artifact 追溯塞进原 Invocation，也不得用“原 Invocation 绑定”作为拒绝后续 0xCB 的理由。
- 0xCB 通常晚于 0xC9 到达：Procedure 在只有 Profile A 结果时只能声明 `REQUESTED_ONLY`。

#### 2.4.5 QoS 状态模型与消费约束

| 状态 | 成立条件 | 允许的上层声明 |
|---|---|---|
| `REQUESTED_ONLY` | 仅有 Profile A 的合格 `requestedQosFlow` | 已获得 UE 请求目标；**未**获得授权 QoS |
| `AUTHORIZED` | Profile A 与 Profile B 均 `SUCCESS` 且四元关联一致 | 已获得完整、有效、经独立校验的 QoS 状态。non-GBR 授权 flow 的完整授权结果就是 5QI（无 GBR/MBR 属合法，不是缺授权结果）；GBR 授权 flow 另含完整四项 bps |
| `AUTHORIZATION_UNRESOLVED` | 0xCB 缺失、不可解码或关联失败 | 不得声明已授权；保留诊断与重试/等待语义 |

1. 只有 `AUTHORIZED` 才能对上层声明“完整、有效的 QoS 状态”；`REQUESTED_ONLY` 不得被摘要成已授权。
2. 变更调用（`UPN.MODIFY_QOS_DELTA`）只使用 `requestedQosFlow` 的 QFI + 四项 bps；**不传 `five_qi`**（Owner 契约中 `five_qi` 可选，未给出时保持现有 5QI；见 env-openamsm `0006/0009` 的 typed QoS delta 与 bitrate-only 语义）。四项 bps 还必须 ≤ Owner `OGS_MAX_BITRATE_NGAP=4000000000000`（Owner 对超限值返回 VALIDATE）；Profile A 的成功范围已按该上限收紧，避免把 Owner 必然拒绝的目标当作合格结果。GFBR 必须 ≤ MFBR（上行/下行分别；Owner 对反向值返回 VALIDATE）；Profile A 不证明该 QFI 在 Owner 会话中存在，未知 QFI 仍按 Owner `VALIDATE`/`not_committed` 处理。不得把请求目标、Owner Receipt 或 `/pdu-info` 快照当作 Profile B 的授权结果。
3. Owner Receipt / Commit Proof 只证明 mutation 结果（`APPLIED` / `ALREADY`），不构成授权 QoS 的独立 Observation。
4. Codec 不合格、Profile 错绑、PSI/PTI/QFI 不一致、0xCB 缺失或未授权时，Owner 调用为零或不得声明成功状态；该零 Mutation 负例属于验收要求。

#### 2.4.6 资格化验收与机器向量

- 机器契约：[Profile A Schema](../设计说明书/F03-Plugin平台/schemas/codec/nas-pdu-session-modification-request-output.schema.json) + [37 个 conformance/golden cases](../设计说明书/F03-Plugin平台/schemas/codec/nas-pdu-session-modification-request-output.conformance.json)；[Profile B Schema](../设计说明书/F03-Plugin平台/schemas/codec/nas-pdu-session-modification-command-output.schema.json) + [21 个 cases](../设计说明书/F03-Plugin平台/schemas/codec/nas-pdu-session-modification-command-output.conformance.json)。参考 runner `validate_codec_output_conformance.py` 同时执行 0xD1 的 32 cases 与上述两套 Profile（合计 90 cases），并对内嵌 golden vector 重新计算 `sha256` 与字节长度。
- Golden vectors：

| ID | 输入 bytes | 来源 | 期望结果 |
|---|---|---|---|
| A-oracle | `2e0601c979001701604402030100c8030301019004030101f405030103e8`（30 B） | 独立 OpenAMSM 原生 C Oracle | `SUCCESS`；QFI 1；GFBR 200000/400000、MFBR 500000/1000000 bps；无 `five_qi` |
| A-scheme-c | `2e0101c979001a0160450101010203010064030301006404030100c805030100c8`（33 B，`sha256:c174ea8d…`） | Scheme C 实跑账本事件 15 | `SUCCESS`；QFI 1；GFBR 100000/100000、MFBR 200000/200000 bps；仅附加 `NAS_FIVE_QI_NOT_AUTHORITATIVE`，**不输出 5QI** |
| B-oracle | `2e0601cb79001a01604501010902030100c8030301019004030101f405030103e8`（33 B） | 独立 OpenAMSM 原生 C Oracle | `SUCCESS`；QFI 1；5QI 9；GFBR 200000/400000、MFBR 500000/1000000 bps |
| B-non-gbr | `2e0601cb790006016041010109`（13 B） | 网络编码器逻辑（env-openamsm `gsm-build.c` `gsm_encode_qos_flow_description()` 对零值不写 GBR/MBR）导出的机器 fixture | `SUCCESS`；QFI 1；5QI 9；无 GBR/MBR（non-GBR 授权 flow 的完整授权结果） |

- Provider 入口、真实进程 `catalog/invoke`、v2 Artifact GET、Python Skill E2E 与 0xCB 授权链路消费全部 `NOT_RUN`；不得因 Go 解码测试、历史 Scheme C 或本机 conformance runner 通过而宣称 Provider/产品 PASS。

#### 2.4.7 跨仓发现与边界（本次不改上游）

- **Owner 契约不一致（登记，不修改）**：env-openamsm v1alpha4 的 `SSM.PARSE_N1_MODIFY` output Schema 把 `five_qi` 列为 required，但真实 0xC9 的请求语义不含授权 5QI；该契约只有在输入恰好带 5QI 时成立。Next 新链路不依赖该 Owner 输出；本次不修改 env-openamsm 固定上游、固定版本或其 patch，仅作为跨仓发现记录（Owner 契约的后续修正或退役另行决策）。
- **Owner 退役理由与本 Profile 职责划分一致（发布物证据）**：`env-openamsm` Release `owner-mas-1.6.0` 的 `manifest.json` 在 `retiredFromPublic` 中记录 `SSM.PARSE_N1_MODIFY` 的移除理由为 “NAS 0xC9 decoding is assigned to a qualified Provider Codec READ; no Skill-facing Owner READ is retained”，`SSM.PARSE_N1_RELEASE` 同理退役；同一 manifest 记录 22 个公开发布 Operation、1 个 internal-only `MAS.RECONCILE`、7 个 notPublished。该记录与 §2.4 的“NAS 解码归 Provider Codec READ、Owner 不再提供 Skill-facing N1 Parser”一致，也与 SR-038 的 22/22 + 1 internal + 2 retired + 7 notPublished 对账一致（2026-12-03 独立复核 release asset `openamsm-mas-owner-1.6.0.zip`，35 872 B）。
- **MAS Skill 同步（NOT_STARTED）**：ca-skills 当前 `examples/skills/modify-pdu-session-mas`（CA-SL v1alpha5，Scheme C 历史 occurrence）把 `SSM.PARSE_N1_MODIFY.five_qi` 当作必需输出并绑定到 `UPN.MODIFY_QOS_DELTA`。CA-SL 1.6.0 新 Skill 不得复制该约束，必须按 §2.4.5 使用 Requested QoS 目标并单独表达授权状态；该同步属消费端实施，本次只登记。
- **设计依据不变**：F03.05 v0.4.14 §6.4/§6.7/§8.2.1、F05 v0.4.13、SR-010 v0.2.19；本节的语义证据来自 env-openamsm@989e064c 与 ca-client-tools@99541d9c。

### 2.5 Provider 2.0.0 发布物复核（2026-12-03）

本轮同时核对 §2.2/§2.3 冻结契约的**实际发布状态**，修正文档头与 §0.A 中“Provider 2.0.0 正式 Package/Release 仍 BLOCKED_EXTERNAL_INPUT”的过期表述。核实对象是 GitHub Release asset 与 `SHA256SUMS`，不是分支代码声明：

| 项目 | 核实结果 |
|---|---|
| Release | ca-client-tools `v2.0.0`，published `2026-12-02T11:02:51Z`；资产含 linux/amd64、linux/arm64、windows/amd64、`ca-client-tools_interface_2.0.0.zip`（7 506 B）、`mas-runtime-compatibility.json`、`SHA256SUMS` |
| Interface Package | `connectionagent.io/interface-package/2`，`packageId=urn:wtlab:ca-client-tools:openamsm-sbi-interface`，`version=2.0.0`，`languageTarget=connectionagent.io/v1.6.0`，`dependencies=[]` |
| 公开闭包 | 3 Capability / 3 Callable，严格一对一（`openamsm.smf.mas.context.read`、`openamsm.nf.metrics.read`、`protocol.nas.5gsm.release-request.decode`） |
| 规范性 Schema | 发布包内 `schemas/codec/nas-pdu-session-release-request-output.schema.json` 与本设计仓 HEAD 同名文件 **逐字节一致**：sha256 `3ae226587514205d1c303aeff747e1375a666030da87955fed8bd69320ae5e80`，24 692 B，931 行 |
| 未包含（预期） | 本 PR 的 0xC9/0xCB Modify Profile 属下一版本公开成员，不在 2.0.0 闭包内；发布物也不证明其已实现 |

据此固定：

1. “Provider 2.0.0 Release 不存在”不再成立；但 **AC-026-02/03 仍 NOT_RUN**：尚无真实进程 `initialize/catalog/invoke` 证据、SR-010 消费 E2E、0xD1 产品验收与 G0-06 `PRESENT` 登记。Release 存在不等于产品资格化完成。
2. Provider 2.0.0 发布不改变 0xC9/0xCB Modify Profile 的 `NOT_RUN`，也不证明 Python E2E 或授权链路可运行。
3. `SHA256SUMS` 只用于发布包装完整性复核（二进制/zip），不改变 Demo 的 `ca-host.artifact-store/v2` no-hash 语义，也不引入代码路径上的 digest 校验。
4. Provider Interface Package 的版本推进必须与公开闭包变更一致：新增 Modify 两个 Profile 时，Capability/Callable 从 3/3 变为 5/5，需要新 Package 版本、独立评审与重新导出 normative Schema；不得在 2.0.0 上静默追加。

## 3. 验收与退出条件

| ID | 入口与判据 |
|---|---|
| AC-026-01 | 在选定候选根运行 `go test ./protocol/codec/...`，记录受测 SHA、支持子集、具体 fixture 和测试数；截断/不支持的消息失败 |
| AC-026-02 | 按中央固定契约实现 Provider Interface Package 2.0.0、Runtime Bindings v2、七字段 `ca-host.artifact-store/v2` channel 与私有 Catalog v3；原样导出规范性 `schemas/codec/nas-pdu-session-release-request-output.schema.json`。运行 go test ./internal/provider ./internal/runtimebindings ./internal/interfacepkg，再用正式包的 provider serve 完成 initialize/catalog/invoke；断言 3/3 Capability↔Callable、私有 Artifact slot、闭合 Output Schema、零远端 SBI 请求、原字节不变、无 SHA-256 / digest |
| AC-026-03 | 用同一正式 Provider 2.0.0 包和同一 NAS fixture 执行 SR-010；未声明 protocol.nas.5gsm.release-request.decode 时验证零调用，声明并授权后验证一次 READ Observation；越权在派发前拒绝，非 SUCCESS / 未资格化结果不得提升为 PASS |
| AC-026-04 | 固定 OpenAMSM source commit、NAS/NGAP 原生协议源版本、消息 Profile、原始 bytes 与字段来源；不得把 SBI binary part 当解码 Result 或伪造官方 YAML | BLOCKED_EXTERNAL_INPUT |
| AC-026-05 | Provider Owner 发布正式 Codec READ Capability↔唯一 Callable、封闭 selector、Artifact slot、Output Schema、版本、handler 与 Golden；多 Profile 必须证明单一封闭 Schema 可表达，否则另提设计 | BLOCKED_EXTERNAL_INPUT |
| AC-026-06 | MAS 1.6.0 Skill 仅在 T2 调用 Codec READ 并校验 Result；T1 不读 NAS-only 字段；0xD4≠0xD1；截断/越权/错 Profile/Schema 不符 fail-closed，Owner mutation=0 | NOT_RUN / BLOCKED_EXTERNAL_INPUT |
| AC-026-07 | Modify Requested QoS Profile（0xC9）：Provider Interface Package 原样导出 `schemas/codec/nas-pdu-session-modification-request-output.schema.json`，真实进程 `catalog/invoke` 对 A-oracle / A-scheme-c golden 返回 `SUCCESS` 且结果中不存在 `five_qi`，对缺参数/多流/CREATE/E=0/截断/错 IE 分别返回 NOT_QUALIFIED/INVALID 且 Owner mutation=0；conformance runner 全 case 通过 | NOT_RUN / BLOCKED_EXTERNAL_INPUT |
| AC-026-08 | Modify Authorized QoS Profile（0xCB）与关联：原样导出 `...modification-command-output.schema.json`，B-oracle golden 返回 QFI 1/5QI 9/四项 bps；PSI/PTI/QFI/generation 任一项不一致或 0xCB 缺失时授权状态只能是 `AUTHORIZATION_UNRESOLVED`，不得声明 `AUTHORIZED`，也不得由 0xC9 结果推断 5QI | NOT_RUN / BLOCKED_EXTERNAL_INPUT |

## 4. 状态与非目标

源仓实施 Issue、PR、commit、正式包未登记，测试 NOT_RUN。前述公开 ID/Schema、版本与本地结果 profile 未冻结，维持 DRAFT。第一批不含 Encode、全量 NGAP、ext=1 或其他未经资格化消息。SR-015 的设计移交和 SR-010 已发布 Provider 部分可单独验收。无替代 SR。

**中央设计裁决（D14，CLOSED；Issue #113）：**Package ID、Capability ID、Callable ID、Input/Output Schema、Artifact slot/mediaType、首批消息范围和 Provider 执行路径已在 Next / F03.05 / SR-026 固定。生产仓只负责实现和发布，不得把这些设计空白留给 Harness 或临时决定。ca-client-tools#18 只覆盖历史 protocol/nas5gsm helper；PR #39 是 protocol/codec Phase B 候选库，不是公开 Provider Package。Provider 2.0.0 的正式发布与 v2 Artifact Channel 消费仍未完成，产品验收保持 NOT_RUN / BLOCKED。

### 首批 NAS 向量

固定 PR #39 `protocol/codec/codec_test.go::TestDecodeNASOpenAMSMVectors` 中的 `release-request`，原始四个 octet 为 `2e 05 01 d1`，Decoder 的消息类型应为 `PDUSessRelReq`，PSI=5、PTI=1。加入截断到三个 octet、同头但最后 octet 为 0xd4 的反例，后者是有效 Release Complete、超出首批指定的消息类型。以 `go test ./protocol/codec -run TestDecodeNASOpenAMSMVectors -count=1 -v` 单独核对原始库向量，再由公开 Provider 调用重跑。本节只定义第一批公开子集。

### 4.1 公开 Codec Package 生产者交接表（尚未交付）

| 生产者 | 必须固定且可复核的内容 | 缺失时受阻的门槛 |
|---|---|---|
| ca-client-tools / Provider Owner | 正式源 SHA、Package ID / SemVer、1.6.0 languageTarget、公开 Capability ID 与唯一 Callable ID、READ kind/Effect、真实 handler 路径和符号 | AC-026-02/03 及 Consumer SR-010 正向运行 |
| ca-client-tools / Provider Owner | 输入/输出 Schema、Artifact slot/方向/mediaType、Release Request 专属 JSON 结果 profile、错误码及截断/错误类型负例 | 正式 Codec Tool 的准确参数与结果验收 |
| ca-client-tools / Provider Owner | 同一发行包 initialize/catalog/invoke 证据、零远端 SBI 请求、与原 Provider 查询 2/2 合成 3/3 的一对一对账 | 不得将 PR #39 库向量或私有 backend 名称冒充公开 Tool |

中央设计已固定 Capability / Callable / Interface Package ID、Provider / Runtime Bindings 版本、Input / Output Schema、slot / mediaType 和首批 0xD1 范围。生产者仍须在正式 Issue/PR/Release 提供实际 Schema、Golden、handler、二进制和测试证据；不得把中央设计目标误报为已发布资产，也不得由 Harness 推断实际实现或兼容路径。AC-026-04～06 的产品状态按表保持 BLOCKED_EXTERNAL_INPUT / NOT_RUN。

## 5. 3GPP SBI OpenAPI 与 NAS / NGAP Codec Result 的边界（IR-009）

**TS 29.502 SBI OpenAPI 不是 NAS / NGAP Decoder Result Schema。** SR-031 原样代发布 OpenAMSM 实际使用的 OAS 3.0 YAML；`format: binary`、MIME type 与 Content-ID 只定义 N1/N2 multipart transport，不定义 NAS IE / NGAP ASN.1 解码字段。SR-026 Provider 必须独立发布真实 READ Capability / 唯一 Callable / Input Schema / Output Schema / message Profile。

当前已核对的 OpenAMSM 源证据（`env-openamsm@dc83ccbf5be54dcc7112dd43ba95ea6fa5975550`）：

| 协议 | 原生标准源 | 生成 / 实现证据 | 当前边界 |
|---|---|---|---|
| NAS 5GSM | TS 24.501 R19.6.2：`lib/nas/5gs/support/r19.6.2/24501-j62-ch8-ch9.docx`，blob `82dcc4c97436ec85c3da14bb35f022385c9484b6` | OpenAMSM NAS README 说明生成 `message.h` / `ies.h` / `decoder.c` / `encoder.c` | 只证明 OpenAMSM 源版本和生成流程，不证明 Provider 已发布 |
| NGAP | TS 38.413 R19.2.0：`lib/asn1c/support/ngap-r19.2.0/38413-j20.asn`，blob `3fa6da460a85bb2054316afec3da37d2b7043fe0` | `lib/asn1c/ngap/meson.build` / 生成 C 注释引用该 ASN.1 模块 | 不代表 Codec 已覆盖全部 NGAP PDU / IE |

第二阶段追加验收：

- **AC-026-04** 固定 OpenAMSM source commit、NAS / NGAP 原生协议源版本、消息 Profile、原始 bytes 和逐字段来源。不得把 SBI `binary` part 当作解码结果类型，不得凭空生成 NAS / NGAP 官方 YAML。
- **AC-026-05** Provider Owner 发布正式 Codec READ Capability ↔ 唯一 Callable、关闭 Input selector、Artifact slot、Output Schema、版本、handler 和 Golden。Create 所需 PSI / PTI / PDU Session Type / SSC mode、Modify 字段及 N2 输出均须有真实 fixture。一个 Capability 若覆盖多个 Profile，必须证明一个封闭 Output Schema + 固定 enum selector 能表达每个 Profile 的字段约束并保持 1:1；否则先提出新设计，不能暗中扩张 Callable 或采用开放 tagged union。
- **AC-026-06** 新 MAS 1.6.0 Skill 在 T2 调用 Codec READ 并逐字段校验 Provider Result；T1 不读取 NAS-only 字段；0xD4 不是 0xD1；截断、越权、错误 Profile、Output Schema 不符均 fail-closed，Owner mutation=0。缺正式 Provider / Bundle 时 NOT_RUN。
- **现有证据隔离**：ca-client-tools PR #39 的 Go 内部库 / 解码向量不等于公开 Provider Capability / Callable / Output Schema；不得将 PR #39 库测试宣称为 Provider Release 或全量 NAS/NGAP 资格。

原 AC-026-01～03 与首批 0xD1 范围保持不变。新增 AC-026-04～06 均 BLOCKED_EXTERNAL_INPUT；SR-031 原版 OAS Source Bundle 的 byte-for-byte PASS 不能代替 SR-026 Codec 产品验收。消费者为 SR-010 / SR-027 / SR-011；详见 [EC01.3GPP 设计](../设计说明书/EC01-3GPP公共Schema/3GPP公共Schema发布与Skill分阶段消费设计说明书.md)。

## 修订记录

| 日期 | 版本 | 修订者/模型 | 章节 | 修改内容 | 原因 | 关联 |
|---|---|---|---|---|---|---|
| 2026-11-26 | 0.1.0 | Codex / GPT-6 | 见本行变更 | 首次登记两端交付、独立复验与就绪条件 | 未单独记录（历史原因未提供） | Issue #12 |
| 2026-11-26 | 0.1.1 | Codex / GPT-6 | 见本行变更 | 固定实际 Codec 向量及验收结果；补齐正式文档的评审范围与非目标；绑定中央设计章节；列明依赖设计版本 | 未单独记录（历史原因未提供） | Issue #12 |
| 2026-11-26 | 0.1.2 | GPT-6（ChatGPT） | 文档头、§0、设计依据 | 提交设计待评审、明确新旧契约/验收隔离并保留 DRAFT 主状态 | 未单独记录（历史原因未提供） | Issue #12；PR #45；SR-029 |
| 2026-11-26 | 0.1.3 | GPT-6（ChatGPT） | 设计依据与新版本路径 | 刷新 1.6.0 正式目标设计引用：v0.4.0→v0.4.1 | 未单独记录（历史原因未提供） | Issue #12/#40；PR #46 |
| 2026-11-27 | 0.1.4 | Codex / GPT-6 | §2、§4 | 标出 Provider Owner 缺件及候选库可复核边界 | 未单独记录（历史原因未提供） | Issue #12，PR #46 |
| 2026-11-27 | 0.1.5 | Codex / GPT-6 | 评审状态 | 登记第二轮限定范围及外部依赖 | 未单独记录（历史原因未提供） | Issue #12，PR #46 |
| 2026-11-27 | 0.1.6 | GPT-6（ChatGPT） | §4.1、修订表 | 固定 Codec 公开契约缺件及唯一生产者，保留现有库向量独立可审查范围，整理历史六列修订记录 | 将外部输入阻塞与静态候选审查隔离，杜绝猜测公开机器 ID | Issue #12；PR #46；SR-026 |
| 2026-11-27 | 0.1.7 | GPT-6（ChatGPT） | 修订记录 | 将历史记录统一为七列并保留原始文字及原始关联，修正非规范行的分隔符 | 确保修订表可由文档校验器完整解析；不影响设计语义及 READY 主状态 | Issue #12；PR #46；SR-026 |
| 2026-11-27 | 0.1.8 | Codex / GPT-6 | 文档头 | 登记BLOCKED_EXTERNAL_INPUT及 AC 范围 | 按单项独立评审推进 | Issue #12、#87；PR #46 |
| 2026-11-28 | 0.2.1 | GPT-6.2（ChatGPT） | §0、§2.2、§3、§4.1、修订记录 | 固定 Codec Capability/Callable、Interface Package 2.0.0、Provider/Bindings v2、Host Artifact Channel v2 与 0xD1 首批输出契约 | 将生产端接口从待外部命名收敛为中央唯一目标，且不复用含 SHA-256 的历史 v1 channel | Issue #113；F03.05；SR-010；SR-029；PR #115 |
| 2026-11-28 | 0.2.2 | GPT-6（ChatGPT） | 文档头、设计依据、修订记录 | 同步 F05 v0.4.13 的二进制 staging/Ext1 与 T0/T2 职责边界；正式 Codec Provider / Tool 发布仍 NOT_RUN | 不将 T0 classifier 的窄库 API 与 T2 Agent Tool 混用，不把中央规范升级当作产品验收 | Issue #50/#116；PR #115 |
| 2026-11-30 | 0.2.3 | GPT-6（ChatGPT） | 文档头、§0.A | 回填 ca-skills CA-SL 1.6.0 正式 Release 与 Codec Provider 2.0.0 尚缺的发行/资格化边界 | 避免将已解除的语言发布阻塞误作 Provider 3/3 / 0xD1 已发布，同时防止旧 T0/历史库冒充 Codec READ | Next #153/#113；SR-026；ca-skills #90 |
| 2026-11-30 | 0.2.4 | ChatGPT / GPT-6.2（独立评审 #171 修订，含第二轮定向复评整改） | 文档头、§2.2、§2.3、设计依据、修订记录 | 按 #171 P1-01/02/03/P2-01 冻结 0xD1 Output Schema 规范性文件与状态/bit/诊断语义；对齐七字段 Artifact Channel；为 typed artifact input 引入私有 Catalog v3；第二轮补状态-诊断码联合约束、INVALID 无 header、Host descriptor 验证责任与 conformance fixtures；保持 DRAFT 并等待定向复评 | 将设计缺口在 Next 内闭合，避免 Host/Provider 契约留给实施者临时决定 | Issue #171/#113；F03.05 v0.4.13；F05；SR-010 |
| 2026-11-30 | 0.2.5 | ChatGPT / GPT-6.2（第三轮定向复评整改） | 文档头、§2.3、设计依据、修订记录 | 修复 PARTIAL ieToDo 非空、complete/structuralParse/consumedBits 状态矩阵；补 artifactSlots RFC 6901 pointer 与 15 个 conformance cases；设计依据升至 F03.05 v0.4.14；保持 DRAFT | 关闭第二轮复评的 P1-01 IE/cursor 语义缺口与 P2 收尾项 | Issue #171/#172；F03.05 v0.4.14；F05；SR-010 |
| 2026-12-02 | 0.2.6 | Codex | §2.4 | 增加独立 0xC9 单流 QoS Profile、候选输出 Schema 和资格化用例 | 为 MAS Modify 提供原 Run 的 QoS 目标 | Issue #191；SR-026 |
| 2026-12-02 | 0.2.7 | Codex | §2.4 | 固定 Scheme C 字节与 Owner 解码、补充机器向量 | 关闭 0xC9 成功向量的 5QI 证据缺口 | Issue #191；PR #192 |
| 2026-12-03 | 0.2.8 | Codex / DeepSeek Harness（独立源码复核） | 文档头、§2.4、§3 | 重写 §2.4：以 env-openamsm@989e064c 与 ca-client-tools@99541d9c 的真实源码/Oracle 证据拆分 Requested QoS（0xC9，QFI+四项 bps，不含 5QI）与 Authorized QoS（0xCB，唯一 5QI 来源）两个独立 Capability；新增双层 Schema、golden vectors 与 conformance（34+18 cases，runner 44+32 cases 全通过）；固定 QoS 状态模型 REQUESTED_ONLY/AUTHORIZED/AUTHORIZATION_UNRESOLVED 与 PSI/PTI/QFI/generation 关联校验；登记 Owner 契约 five_qi required 的跨仓不一致与 MAS Skill 同步项；新增 AC-026-07/08 保持 NOT_RUN | 修正把 0xCB 的 5QI 伪装成 0xC9 解码结果、以及由 Codec 推断 5QI 的语义错误；不得为让既有测试通过而保留错误协议语义 | Issue #191/#193；env-openamsm@989e064c；ca-client-tools@99541d9c；PR #192 |
| 2026-12-03 | 0.2.9 | Codex / DeepSeek Harness（发布物复核） | 文档头、§0.A、§2.5、修订记录 | 核实并记录 ca-client-tools `v2.0.0` Release 的真实存在与 Interface Package 内容：3/3 公开闭包、normative 0xD1 Output Schema 与设计仓逐字节一致（sha256 `3ae22658…`）；同时保持 AC-026-02/03、G0-06 与 Modify Profile 实现 NOT_RUN，说明下一版本闭包将变为 5/5 | 修正“Provider 2.0.0 正式 Package/Release 仍 BLOCKED”的过期表述，同时不把 Release 存在当作产品验收 PASS | PR #192；ca-client-tools v2.0.0；Issue #191/#193 |
| 2026-12-03 | 0.2.10 | Codex / DeepSeek Harness（独立复核补正） | §2.4.3、§2.4.4、修订记录 | 把 Authorized QoS 的关联从“绑定同一原 Invocation”改为 procedure 级关联（PSI/PTI/QFI/generation + 原 Run/Procedure 标识），明确 0xCB 在 mutation 之后到达、允许在后续 Run/Invocation 观测，且各 Observation 仍绑定各自 Invocation 的 slot；新增参数 framing 要求，规定 out-of-profile 但结构合法的参数为 NOT_QUALIFIED 而非 INVALID | 0xCB 产生于 mutation 之后，不能作为原 Invocation 的 artifact 追溯绑定；否则真实授权链会被错误拒绝，或被迫把 5QI 提前塞进 0xC9；同时固定 Provider 投影的分类职责，避免把合法的越界参数误报为结构错误 | Issue #191/#193；env-openamsm 0006/0007/0009；SR-026 v0.2.10 |
| 2026-12-03 | 0.2.11 | Codex / DeepSeek Harness（codec 探针复核） | §2.4.3、修订记录 | 以 ca-client-tools@99541d9c 对 31 条 golden vectors 的实际解码行为补全 raw-frame 分类职责：sentinel error 多义（ErrUnsupported 覆盖类型/IEI/参数，ErrMalformed 覆盖截断/重复），Provider 投影必须自行判定 header/type/顶层 IEI/参数 framing，并区分 BitsPerSecond 溢出与结构错误；SUCCESS 字段与探针逐项一致 | 避免把 codec 的粗粒度错误直接映射成错误 status/diagnostic，或把合法 out-of-profile 参数误报为 INVALID | Issue #191/#193；ca-client-tools@99541d9c；PR #192 |
| 2026-12-03 | 0.2.12 | Codex / DeepSeek Harness（Owner 契约复核） | §2.4.3、§2.4.5、§2.4.6、修订记录 | 按 env-openamsm@989e064c `lib/proto/types.h` 的 `OGS_MAX_BITRATE_NGAP=4000000000000` 收紧 bps 上限：Schema pattern 改为 1..4000000000000，NOT_QUALIFIED 原因与 raw-frame 分类同步；新增 over-owner-max 向量与 schema 负例（request cases 34→36，runner 84→86）；§2.4.5 明确 Owner 对超限值返回 VALIDATE | 上一版允许到 13 位（9.9e12），高于 Owner 实际接受上限；Codec 会把 Owner 必然拒绝的目标判为 SUCCESS，违反“请求参数与授权参数分别表达并各自可执行”的一致性原则 | Issue #191/#193；env-openamsm `0006/0007/0009`；PR #192 |
| 2026-12-03 | 0.2.13 | Codex / DeepSeek Harness（Owner 契约复核） | §2.4.3～§2.4.6、修订记录 | 补入 Owner 的 `gbr > mbr` 拒绝规则（env-openamsm `0006` `target->gbr.* > target->mbr.*` → VALIDATE）：两个 Profile 的成功范围与 NOT_QUALIFIED 原因新增 `NAS_BITRATE_ORDER_INVALID`；新增 request/command 反向 GBR 向量与 SUCCESS 跨字段不变量（request cases 36→37，command 18→19，runner 86→88）；§2.4.5 明确未知 QFI 仍由 Owner 判定 | 上一版会把 Owner 必然拒绝的反向 GBR/MBR 目标判为 SUCCESS，违反“目标必须可执行”的一致性要求；Codec 不得放宽到 Owner 拒绝的范围 | Issue #191/#193；env-openamsm `0006`；PR #192 |
| 2026-12-03 | 0.2.14 | Codex / DeepSeek Harness（编码器行为复核） | §2.4.4～§2.4.6、修订记录 | 按 env-openamsm `gsm_encode_qos_flow_description()` 的实际行为支持 non-GBR Authorized QoS：5QI 必含、GBR/MBR 仅在非零时出现；Profile B Schema 改为 `oneOf`（5QI-only / 5QI+完整四项 bps），缺 5QI 或部分 GBR 参数才 NOT_QUALIFIED；新增 B-non-gbr golden vector 与部分集合 schema 负例（command cases 19→21，runner 88→90）；§2.4.5 明确 non-GBR 的完整授权结果是 5QI | 上一版把合法的 non-GBR 授权结果判为 NOT_QUALIFIED，导致无法声明真实 non-GBR flow 的 AUTHORIZED 状态，违背“0xCB 可以包含 5QI 以及授权 QoS 参数”的语义 | Issue #191/#193；env-openamsm `gsm-build.c`；PR #192 |
| 2026-12-03 | 0.2.15 | Codex / DeepSeek Harness（发布物复核） | §2.4.7、修订记录 | 补入 `owner-mas-1.6.0` manifest 的 `retiredFromPublic` 证据：`SSM.PARSE_N1_MODIFY` 因 NAS 0xC9 解码移交合格 Provider Codec READ 而退役；同 manifest 记录 22 public + 1 internal + 2 retired + 7 notPublished，与 SR-038 对账一致 | 用发布物证据固定“NAS 解码归 Codec、Owner 不再提供 Skill-facing Parser”的职责划分，避免被误读为本轮自创 | Issue #191/#193；env-openamsm `owner-mas-1.6.0`；SR-038；PR #192 |
| 2026-12-03 | 0.2.16 | Codex / DeepSeek Harness（参考投影验证） | §2.4.6、修订记录 | 新增独立参考投影验证：在 ca-client-tools@99541d9c 的 Go codec 之上按本文分类规则实现投影，35/35 条 vector-bearing conformance cases 逐项复现（状态、诊断码、header PSI/PTI、rawLength、SUCCESS 字段）；该验证同时发现 4 条 fixture 的 instance header 与其自身 golden bytes 不一致（PSI 1 vs 6），已修正并在 runner 增加 vector↔header/type 一致性不变量；runner 仍 90/90 | 让“设计可执行”有独立证据，并把 fixture 自身的字节一致性纳入门禁，避免 schema/fixture 与真实字节脱节 | Issue #191/#193；ca-client-tools@99541d9c；PR #192 |
