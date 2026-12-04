# SR-026：Codec 公开工具发布

> SR 版本：0.3.6
> 状态：**DESIGN RESET / DRAFT**。本版撤销此前按 0xD1、0xC9、0xCB 单消息拆分 Capability 的设计，统一为 NAS 5GSM 与 N2 SM Transfer 两个协议族级 Codec 能力；D-026-P12 已获[负责人确认](https://github.com/odango-chan/ca-agent-next/issues/197#issuecomment-7399383849)，Provider PR #57 的 P1-2 已在候选范围[关闭](https://github.com/odango-chan/ca-client-tools/pull/57#pullrequestreview-6182320383)；中央契约 #201 已合入（`05319caf`），Provider v3.0.0 已正式发布并从 `5ba1f49` 消费。Host/T2 的 L3 Codec Result Profile Gate 已实现并在受测提交 `3f74a3e7` 上执行：**AC-026-16 PASS、AC-026-18 PASS**；#202 复评 P1/P2 整改后于受测提交 `2b17134f` 重跑同一验收，结论保持 **PASS**。本 SR 仍未 READY，**AC-026-19 真实生命周期 E2E 仍 NOT_RUN**（真实栈停机，启动需另行授权）。
> 修订日期：2026-12-04
> 中央纠偏：[ca-agent-next#197](https://github.com/odango-chan/ca-agent-next/issues/197)
> 实施追踪：[ca-client-tools#55](https://github.com/odango-chan/ca-client-tools/issues/55)、[env-5gc-sim#92](https://github.com/odango-chan/env-5gc-sim/issues/92)、[ca-skills#104](https://github.com/odango-chan/ca-skills/issues/104)
> 唯一基线：CA-SL 1.6.0 YAML、Compiler 3.0.0 /2、Owner MAS 1.6.0
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：Skill 选择、Owner 业务状态、SBI 传输与业务 Mutation。

## 1. 目标与边界

建立一个可被 CA Agent 消费、并可供 Mock AMF 复用的统一协议 Codec。Codec 必须覆盖 PDU Session Create → Modify → Release 所需的 NAS 5GSM 与 N2 SM Transfer 消息，不按单个 message type 建立独立 Tool。

- 唯一 Go 实现：ca-client-tools/protocol/codec，使用固定版本 Free5GC NAS / NGAP 库。
- Provider 在同一 Go 进程内调用 Codec；不启动 Python Worker，不增加 Codec Manager、独立 Plugin 或第二条授权路径。
- Mock AMF 使用同一个 Go facade 的 Encode / Decode API；不得另写 NAS parser/encoder 或 N2 APER parser/encoder。
- Agent-facing 公开能力仅为协议级 READ Decode。Encode 是受信任 Go 集成代码使用的本地纯函数，不是 Skill-facing Mutation Capability。
- Codec 不负责 Skill 选择、Owner 业务状态、SBI 传输、Owner Mutation、Receipt 或 Reconcile。
- 3GPP SBI 已有 OpenAPI 3.0 定义时，Skill 直接引用锁定的原版 OpenAPI YAML；NAS/NGAP 使用 Codec Provider 发布的解码契约。

## 2. 唯一作者 / Runtime / Owner / Provider 基线

| 层 | 唯一基线 | 约束 |
|---|---|---|
| Skill | CA-SL 1.6.0 YAML | assurance/procedure.yaml 是唯一确定性 Procedure；无 procedure.py |
| Compiler | CA Skill Compiler 3.0.0 /2 | 不接受 v1alpha5、旧 Artifact、旧 Bundle 或 fallback |
| Runtime / Host（当前 E2E） | ca-agent-next 既有 Host / Runtime | 当前 E2E 使用 CA-SL 1.6.0 YAML Artifact；ca-runtime-next 是独立 Python-native 下一阶段项目，待 YAML E2E 验收后继续，不与本轮绑定、不退役 |
| Owner | owner-mas-1.6.0 | 22 Capability / 22 Callable；Reconcile 为 internal-only |
| Provider | ca-client-tools 新 Interface Package | 新 SemVer 3.0.0；Provider wire protocol 仍为 v2 |
| NAS / NGAP | Free5GC nas v1.3.1、ngap v1.2.0 | 固定依赖；不修改上游源码 |

Provider 2.0.0 的 D1-only Interface Package 是历史发布物。将一个 D1 Tool 改成协议族级输出是公开契约破坏性变更，因此新包使用 SemVer 3.0.0；不提供 v2.0.0 D1-only Capability 的兼容导出或 fallback。Provider wire protocol ca-client-tools.provider/v2、Runtime Bindings sidecar ca.tool-provider-runtime-bindings/v2、Host Artifact Channel ca-host.artifact-store/v2 和私有 Catalog ca-client-tools.provider-bindings/v3 不因本次 reset 自动升级。

## 3. 协议族级公开 Capability

Capability ↔ Callable 一对一约束的是能力身份与调用身份，不是“一个消息类型一个 Capability”。本 SR 公开两个 Codec Capability，每个只绑定一个 Callable：

| 协议族 | Capability ID | 唯一 Callable ID | Effect |
|---|---|---|---|
| NAS 5GSM Decode | protocol.nas.5gsm.decode | ca-client-tools.codec.nas.5gsm.decode | READ |
| N2 SM Transfer Decode | protocol.ngap.n2-sm-transfer.decode | ca-client-tools.codec.ngap.n2-sm-transfer.decode | READ |

Provider Interface Package 的目标闭包为 **4 Capability / 4 Callable**：两个现有通用查询入口，加上述两个协议族级 Codec 入口。不得再为 C1、C9、CB、D1 或任何单个 N2 root 新建公开 Capability / Callable。

### 3.1 输入与 Artifact

公开 Input Schema 是空闭合对象：type: object、properties: {}、additionalProperties: false。原始 NAS/N2 bytes 不进入 Skill / LLM 参数，不接受 Base64、文件路径或 URL。

- NAS：Host 通过 Runtime Bindings 私有参数 n1_sm 注入当前 Invocation 的 n1Message Artifact；slot=n1Message、pointer=/n1_sm、mediaType=application/vnd.3gpp.5gnas、required=true。
- N2：Host 注入当前 Invocation 的 N2 SM Transfer Artifact，并通过 Host-owned private argument 提供明确 root type。N2 root 不由 LLM 指定，也不从 APER bytes 猜测。具体 slot / registered media type 由 ca-client-tools#55 在发布契约中冻结，未冻结前不得猜造。
- Artifact bytes 始终由 Host Artifact Store 持有。Provider 只按当前 Invocation、方向和 slot 读取，不返回原始 bytes。

### 3.2 输出与资格化

每个协议族各有一个 Provider-owned Output Schema：NAS 5GSM Decode Result Schema、N2 SM Transfer Decode Result Schema。Schema 随 Provider Interface Package 发布；Next 不再维护每个 message type 的副本，也不复制 Provider 内部 Catalog。

Result 至少区分 protocol、messageType / root、typed projection、status、qualification flags 和稳定 diagnostics。状态包括 SUCCESS、PARTIAL、INVALID、UNSUPPORTED_MESSAGE、UNSUPPORTED_IE、DUPLICATE_IE、NOT_QUALIFIED。

SUCCESS 不自动等于 qualified；上游可解码、结构可解析、字节往返相等与 CA 独立资格化是不同事实。未知 / 重复 / 截断 IE、IEToDo、ePCO lossy projection、NGAP extensible-SEQUENCE extension 风险必须 fail-closed 或返回明确的非资格化状态。不得静默丢弃字段。

### 3.3 两层校验、profile 归属与消费端复核（契约决定 D-026-P12）

**问题。** 一个协议族级 Callable 会按实际 NAS `messageType` 或 N2 `root` 返回不同 typed projection，但 Interface Package 声明的 Schema 方言是冻结的 CA-SL G.4，其中没有条件关键字（`oneOf` / `if` / `then` / `dependentSchemas` / `$defs` 均不在 Compiler 3.0.0 的允许列表内）。因此**单一族 Schema 无法在 Schema 内部按 profile 选择投影分支**。若要求 Schema 单独证明 profile 归属，就必须扩展方言或按 profile 拆分 Schema 导出，两者都会改变已冻结的 /2 契约与 4/4 闭包。

**契约决定。** 采用「族 Schema 验证结构 + Provider 校验 profile 归属」的两层校验，并加一道消费端独立复核；三道检查缺一不可：

| 层 | 执行者 | 该校验什么 | 不校什么 |
|---|---|---|---|
| L1 结构层 | 两份协议族 Output Schema（随 Provider Interface Package 发布） | `projection` 的字段集合、每个字段的类型、嵌套对象/数组结构、以及 Requested 与 Authorized QoS 的字段形状（`requestedQosFlows[]` 不得出现授权 `fiveQi`，`authorizedQosFlows[]` 必须含 `fiveQi` 且不得出现 `fiveQiWithoutAuthorization`）；同时校验 status / profile 身份字段的取值域与 qualification 结构 | 不校验该字段是否属于本次返回的 `messageType` / `root` |
| L2 profile 归属层 | Provider（返回 Result 之前） | 按实际 `messageType` 或 `root` 校验 `projection` 只能出现该 profile 拥有的字段；越界字段是 Producer 缺陷，必须拒绝返回，不得静默删除、改名或改写 | 不替代 L1；不得把 L1 失败降级为「已知字段」 |
| L3 消费层 | Host / Runtime（T2），在把 Result 交给后继业务节点之前 | ① 调用预期：调用的 Capability/Callable、Artifact slot/direction、期望的 profile（NAS `messageType` 或其集合，N2 `root`）、PSI/PTI/QFI 关联；② 返回的 profile 身份（`messageType`/`messageTypeCode`/`lifecycle`/`direction` 或 `root`/`lifecycle`/`direction`）与预期一致；③ `projection` 字段全部落在该 profile 的发布白名单内；④ `status` 与 `qualification.qualified` 允许继续业务处理 | 不得以「Schema 校验通过」代替 ①②③④；不得从原始 bytes 自行再解码补齐 |

**profile 白名单的载体与解析规则（可执行）。** 每个 profile 可发布的字段是发布契约的一部分。G.4 不允许扩展关键字，因此白名单固定在两份族 Output Schema 的 `projection` description 内，用显式标记块承载。以下规则是规范且可执行的（R-1～R-10）：

| 规则 | 要求 |
|---|---|
| R-1 | 描述中恰好一个 `[[profile-field-ownership]]` 起始标记与一个 `[[/profile-field-ownership]]` 结束标记，顺序正确且不得嵌套；缺失、重复、倒序、嵌套均为错误 |
| R-2 | 标记之外的全部文字是说明性文字，不参与白名单解析；写在块外的「声明」只是描述，不被采纳 |
| R-3 | 块内为 `profile = fields ;` 行；`=`、`\|`、`;` 周围与行之间允许空格/制表符/回车/换行，标识符内部不允许空白；缺少 `;` 的行是语法错误 |
| R-4 | `none` 表示空集合，且必须是右侧唯一记号；空右侧是错误，不是空集合 |
| R-5 | 同一 profile 只允许声明一次；重复声明是错误 |
| R-6 | 同一 profile 内同一字段只允许出现一次；重复字段是错误 |
| R-7 | 声明集合必须等于该族的 profile 集合：NAS 的 12 个生命周期 `messageType` 加 `UNKNOWN`，N2 的 6 个冻结 root 加 `UNKNOWN`；缺失或未知 profile 均为错误 |
| R-8 | 每个 profile 的字段集合必须与 Provider 执行表（`projection_profiles.go`）逐字段相等；漂移是错误 |
| R-9 | 每个声明字段必须存在于同一份 Schema 的 `projection.properties`；未声明字段是错误 |
| R-10 | `UNKNOWN` 必须声明且为空集合，因为未知 profile 不投影任何字段 |

拒绝行为：R-1～R-10 任一不满足即表示发布契约与执行体已不一致，Provider 侧契约守卫（O-01）必须失败。该失败是发布缺陷，不得通过放宽守卫、只改说明文字或只改执行表消除。Host / Runtime 必须解析同一份块，不得另建第二套白名单，也不得从 Go 结构体或内部 Catalog 反推。

**载体差异与最小调整。** 首版发布描述以英文句子引导声明列表、末行以 `.` 结尾，且未规定空白、重复与空集合语义，因此在「说明文字不参与解析」的前提下无法无歧义解析。最小调整保持每一行的 profile 与字段内容不变，只增加显式标记块并把末行改为 `;` 结尾；该调整已在 ca-client-tools PR #57 的候选 Schema 中实施。若负责人选择其他载体（按 profile 拆分 Schema 导出或扩展方言），需同步修改本节规则、O-01 守卫与两份 Schema。

**现有守卫的实测覆盖。** 在 #57 Head `91aff12`，`TestPublishedSchemasBindProjectionFieldsToProfiles` 只比较 Provider 执行表与 Schema 的 `projection.properties`；description 的解析与逐 profile 对照此前没有守卫。O-01（#57 `8d51fa4` 的 `projection_whitelist_test.go`）补齐该项：它解析候选接口包实际导出的两份 Schema 描述块，按 R-1～R-6 解析，并按 R-7～R-10 与执行表及 `projection.properties` 比对。

**失败语义。** L1、L2、L3 任一层失败，都意味着**拒绝继续业务处理**：不生成有效 Observation、不进入后继业务节点、不触发 Owner mutation（mutation 计数为 0），并按各自边界返回稳定诊断。L2 失败属于 Provider 内部缺陷（Provider fault），不得作为协议结果返回；L3 失败属于消费拒绝，不得调用 Provider 或 Owner 重试来「换一个结果」。`qualified=false` 的 Result 即使结构与 profile 都匹配也不得继续业务处理。

**边界不变。** 本决定不改变：G.4 方言、Provider Interface Package 3.0.0 的 4 Capability / 4 Callable 闭包、两份协议族 Output Schema 的数量与身份、一个协议族一个 Capability 的 1:1 约束。不新增按 profile 拆分的 Tool、Schema 导出或第二套解码路径。

**状态与关闭条件（已确认）。** D-026-P12 已获[负责人确认](https://github.com/odango-chan/ca-agent-next/issues/197#issuecomment-7399383849)：确认对象为 #201 Head `8f19a33c907ec5bb94e9d648bb487eaf64ddd986` 的标记块与 R-1～R-10，保留 G.4、4/4 与两份协议族 Schema；确认范围不含转 Ready、合并、发布或打 tag。

三项关闭条件已全部满足：① 负责人确认（同上）；② O-01 在 #57 的最终受测 Head 通过；③ 独立复评确认 #57 符合该决定。据此 Provider PR #57 的 P1-2 已在**候选范围**关闭（[复评 pullrequestreview-6182320383](https://github.com/odango-chan/ca-client-tools/pull/57#pullrequestreview-6182320383)，固定 #57 Head `8d51fa42dc033726f851568ad1011aa45e2ad05c`；P1-1 维持 CLOSED）。

边界不变：G.4 方言、4/4 闭包与两份族 Schema 不因本决定的实施而改变。中央 PR #201 已合入 `05319caf`；Host / T2 的 L3 实现与 AC-026-16 / AC-026-18 已在受测提交 `3f74a3e7` 上执行通过（证据见 `docs/验收与实施/证据/SR-026/20261204-host-t2/`），**真实 Create → Modify → Release E2E（AC-026-19）仍 `NOT_RUN`**。

## 4. NAS 5GSM 生命周期覆盖

一个 NAS 5GSM Decode Capability / Callable 覆盖下列 PDU Session 生命周期消息：

| 生命周期 | 消息 | Type | 方向 | 当前独立资格化证据（候选，须在 #55 复验） |
|---|---|---:|---|---|
| Create | PDU Session Establishment Request | 0xC1 | UE → Network | 已有独立向量 |
| Create | PDU Session Establishment Accept | 0xC2 | Network → UE | 已有 OpenAMSM 向量 |
| Create | PDU Session Establishment Reject | 0xC3 | Network → UE | 已有 OpenAMSM 向量 |
| Modify | PDU Session Modification Request | 0xC9 | UE → Network | 已有独立 OpenAMSM C Oracle 向量 |
| Modify | PDU Session Modification Reject | 0xCA | Network → UE | 无独立 CA 向量；不得宣称 qualified |
| Modify | PDU Session Modification Command | 0xCB | Network → UE | 已有 OpenAMSM 向量 |
| Modify | PDU Session Modification Complete | 0xCC | UE → Network | 无独立 CA 向量；不得宣称 qualified |
| Modify | PDU Session Modification Command Reject | 0xCD | UE → Network | 无独立 CA 向量；不得宣称 qualified |
| Release | PDU Session Release Request | 0xD1 | UE → Network | 已有独立向量 |
| Release | PDU Session Release Reject | 0xD2 | Network → UE | 无独立 CA 向量；不得宣称 qualified |
| Release | PDU Session Release Command | 0xD3 | Network → UE | 已有 OpenAMSM 向量 |
| Release | PDU Session Release Complete | 0xD4 | UE → Network | 已有独立向量 |

Pinned Free5GC NAS 当前可识别的其他 5GSM message types 也必须由同一个 facade 统一枚举与分类；它们不因此自动成为本 SR 的 PDU Session 生命周期资格项。若 upstream 可解析但没有独立 CA 向量，必须返回 qualified=false / NOT_QUALIFIED，不得新建单消息 Tool。

### 4.1 Requested / Authorized QoS 语义

0xC9 与 0xCB 的业务语义不同，但它们属于同一个 NAS Codec：

- 0xC9 Requested QoS 表达 UE 请求目标：QFI + GFBR / MFBR。OpenAMSM SMF 对 0xC9 中的 5QI 参数不作授权处理；0xC9 Result 不得包含或推断权威 five_qi。
- 0xCB Authorized QoS 表达网络授权结果：QFI + 5QI + 已授权 GBR / MBR。5QI 的权威来源是 0xCB。
- 两种结果由同一个 Capability / Callable 根据实际 message type 返回不同的 typed projection。消费端须按 PSI、PTI、QFI、session generation 和原 Run / Procedure identity 关联；缺失或无法关联 0xCB 时只能报告 REQUESTED_ONLY / AUTHORIZATION_UNRESOLVED，不得合成 AUTHORIZED。

该语义差异要求不同的 message projection 与 conformance，不要求两个公开入口。

### 4.2 ePCO 与原始字节

Pinned Free5GC NAS 对 ePCO 的 typed projection 可能不能无损重新编码。此时原始 N1 bytes 必须保留在 Host Artifact Store；可以返回 decode projection，但必须标明 reencodeEligible=false、reencodeVerified=false、qualified=false；不得把 projection 重新编码后替换原始 wire payload；不得调用旧 protocol/nas5gsm 编码器作为 fallback。

## 5. N2 SM Transfer 覆盖

一个 N2 SM Transfer Decode Capability / Callable 覆盖 PDU Session Resource Transfer roots：

| 生命周期 | Root |
|---|---|
| Create | PDUSessionResourceSetupRequestTransfer |
| Create | PDUSessionResourceSetupResponseTransfer |
| Modify | PDUSessionResourceModifyRequestTransfer |
| Modify | PDUSessionResourceModifyResponseTransfer |
| Release | PDUSessionResourceReleaseCommandTransfer |
| Release | PDUSessionResourceReleaseResponseTransfer |

上述六个 root 在 PR #39 的 Free5GC facade 候选中均有独立证据记录；ca-client-tools#55 必须在当前 main 基线上复验每个 root、IE scope、bit consumption、byte-identical re-encode 和 extension risk。

- N2 transfer root 必须由可信 Host context 显式提供。
- 每个 root 的 allowed IE IDs / extensibility / qualification scope 必须可审计。
- root 或嵌套 extensible SEQUENCE 的 extension additions 若无法由 pinned Free5GC APER 保真处理，返回 NOT_QUALIFIED。
- 完整 NGAP PDU 与 standalone N2 SM Transfer 是不同对象。本 SR 的 Agent-facing 能力限定于上述 N2 SM Transfer roots；完整 NGAP PDU 不因 Free5GC 有 parser 就自动纳入资格化范围。

## 6. 实现归属与禁止的重复实现

| 位置 | 唯一职责 |
|---|---|
| ca-client-tools/protocol/codec | 唯一 Free5GC-backed Go Codec facade；NAS / N2 Decode 与受信任 Encode helper |
| ca-client-tools/internal/provider | 同一 Provider 进程内的两个 family-level READ handlers 与输出映射 |
| env-5gc-sim Mock AMF | 调用同一个 facade；不维护协议 parser / encoder |
| Host Artifact Store | 原始 N1/N2 bytes、Invocation / slot / direction 绑定 |
| ca-agent-next Runtime | 只消费发布的 Capability / Callable / Schema / Artifact Binding；不实现协议 |
| ca-skills | Skill 只引用 Codec Capability；不解析 NAS/N2 bytes |

必须移除 active implementation 中的重复路径：
- ca-client-tools/protocol/nas5gsm 手写 NAS encoder / decoder；
- env-5gc-sim/internal/mockamf/n2transfer 本地 APER parser / encoder；
- D1-only Provider Capability / Callable / Output Schema；
- C9 / CB 两个独立 Codec Capability / Callable；
- PR #39 中的 Python Worker / Worker IPC。

原始 NAS/N2 bytes、Golden vectors、OpenAMSM C Oracle、Free5GC 源码证据和历史 PR 可保留为只读测试 / 审计材料，不保留第二个可执行 Codec。

## 7. 根因与纠偏记录

此前走偏并非 0xC9 / 0xCB 本身特别复杂，而是产品边界在实现前没有统一：

1. **把验收切片误当成产品边界。** SR-026 先冻结 header-only 0xD1，并明确把 Modify / NGAP 留给后续；实现者按最容易验证的单消息向量推进，未先建立 Create / Modify / Release 全生命周期矩阵。
2. **把 Capability↔Callable 一对一误读为 message↔Tool 一对一。** 该规则只约束公开能力身份和调用身份，不限制一个协议族 Codec 处理多个 message types。
3. **重复造轮子。** 手写 protocol/nas5gsm 已有 C1 / C9 / CB / D1 等部分实现；之后又增加 Free5GC D1-only facade；Mock AMF 另有 N2 Transfer 实现。没有唯一 Codec owner 和迁移顺序，导致两套 NAS、两套 N2。
4. **把语义资格问题错误拆成 Tool 边界。** C9 Requested 与 CB Authorized 的 5QI 权威差异真实存在，应保留在同一个 Codec 的 typed message profiles 中，不应拆成两个公开入口。
5. **把 Python 下一阶段与当前 E2E 混为一谈。** `ca-runtime-next` 是独立的 Python-native 下一阶段项目，本身不应退役。偏离发生在 YAML E2E 尚未完成时，就试图把 Python Procedure / Runtime 纳入当前生命周期验收或替换当前 YAML 执行路径。正确顺序是先完成 YAML E2E，再独立恢复 Python 方案推进。

本版纠偏：先固定 YAML / Runtime / Owner / Codec 唯一边界，再按协议族设计、按生命周期验收，不再按 message type 拆项目。

## 8. 验收条件

本轮采用 AC-026-10～20，均未运行。AC-026-01～08 保留 [重置前固定正文](https://github.com/odango-chan/ca-agent-next/blob/2d88ee95f459040e253ab5d3accd79d546911b59/docs/SR/SR-026-Codec公开工具发布.md) 的原定义与证据归属。历史 AC-026-04 源证据由新 AC-026-10/11/13 复核；历史 AC-026-05 的正式契约由 AC-026-12/16 覆盖；历史 AC-026-06 消费端负例在 AC-026-18 独立验证。旧 D1 和逐消息快照不累计为本轮验收结果。

| AC | 条件 |
|---|---|
| AC-026-10 | 一个 NAS family-level Capability / Callable 覆盖 Create / Modify / Release 的 12 个生命周期消息类型；每个消息的 typed projection、IE 支持和 qualification 独立可查 |
| AC-026-11 | 一个 N2 SM Transfer family-level Capability / Callable 覆盖 Setup / Modify / Release 六个 Transfer roots |
| AC-026-12 | Provider Package 3.0.0 对外 4/4 Capability↔Callable；Provider wire v2、Artifact Channel v2、private Catalog v3；无 D1-only compatibility |
| AC-026-13 | Go facade 使用固定 Free5GC NAS / NGAP 版本；无 Python Worker；Provider 进程内执行 |
| AC-026-14 | Mock AMF 使用同一 facade；迁移后删除本地 NAS / N2 parser / encoder |
| AC-026-15 | ePCO lossy projection、NAS IEToDo、未知/重复/截断 IE、N2 extension risks 均有负向 conformance；原始 bytes 不被重编码替换 |
| AC-026-16 | Host 真实 initialize/catalog/invoke 验证两个 family-level READ Capability，输出通过 Provider-owned Schema / conformance |
| AC-026-17 | ca-skills 三个 MAS Skill 使用 CA-SL 1.6.0 YAML、Compiler 3.0.0 /2 与 Owner MAS 1.6.0；无 v1alpha5 fallback |
| AC-026-18 | 同一发布包的消费端验收：T1 不读取 NAS-only 字段也不触发 Codec；T2 只在已声明且获授权时调用对应族 READ，并按 §3.3 的 L1／L2／L3 复核——封闭结果 Schema 校验通过、返回 profile 身份与调用预期一致、`projection` 字段全部落在该 profile 的发布白名单内、`status` 与 `qualified` 允许继续。错协议族/消息/root、D4 当 D1、截断、Schema 不符、Schema 结构合法但 profile 错配、字段属于另一 profile、Requested QoS 携带授权 5QI、`qualified=false` 或越权均按 §8.1 的矩阵逐例取证：共同断言为无有效 Observation、不进入后继业务节点、Owner mutation=0，拒绝位置与各层特有断言逐例核验（越权在 Runtime Action Boundary 派发前拒绝且 Provider IPC=0，不产生 Codec Result）。 |
| AC-026-19 | 同一 SUPI / PSI / generation 的真实 Create → Modify → Release E2E；PFCP / N1 / N2 / Owner Receipt / Commit Proof / exact-original Reconcile 证据闭合 |
| AC-026-20 | 各仓 exact-head CI 与跨仓 pin 一致；NOT_RUN / BLOCKED 如实披露，不以单元测试或 Mock 结果冒充真实 E2E |

**本轮执行状态（2026-12-04，受测提交 `ca-agent-next@3f74a3e7d39dbfddeac7295a053a9bb5c881ba76`；P1/P2 复评整改后于 `2b17134f7e518568cb386cfcd2d3e28157dbe3ba` 重跑保持 PASS）**

| AC | 状态 | 证据 |
|---|---|---|
| AC-026-16 | **PASS** | 官方 Provider v3.0.0 真实进程 initialize/catalog/invoke，NAS 5GSM（0xD1/0xC9/0xCB）与 N2 SM Transfer（SetupRequestTransfer）READ 均返回 RESULT 并通过 L3；见 `docs/验收与实施/证据/SR-026/20261204-host-t2/` |
| AC-026-18 | **PASS** | §8.1 N-18-01～N-18-07 全矩阵逐例取证：拒绝位置、共同断言（无有效 Observation / 无后继节点 / Owner mutation=0）、N-18-07 派发前拒绝且 Provider invoke 增量=0；Provider L1/L2 路径由同一受测提交定向测试取证 |
| AC-026-17 | **IN_PROGRESS** | ca-skills #104 三份 CA-SL 1.6.0 YAML Skill 迁写中 |
| AC-026-19 | **NOT_RUN** | 真实 OpenAMSM/SCP 栈存在但停机；启动属真实环境访问，需另行授权 |
| AC-026-20 | 本仓 exact-head 门禁见证据目录；Provider pin 与 release 一致 | plugin 94/94、host 52/52；全量 831 中 3 例仅 Windows 符号链接权限环境失败 |

### 8.1 AC-026-18 消费端负例矩阵（2026-12-04 已执行）

本矩阵把 §3.3 的三层校验落成可执行的消费端验收条目。执行者：Host / T2（消费侧）与 Provider（L1 / L2 路径）；前置条件：Provider 3.0.0 正式包已固定，且 L1 Schema 与 L2 profile 归属在 Provider 侧先行通过。全部条目在 2026-12-04 已按固定受测提交执行，结果见 `docs/验收与实施/证据/SR-026/20261204-host-t2/`；这里的「P1-2 关闭」指 #57 的 Provider 候选复评问题，与 AC-026-18 的执行状态分开记账。

矩阵逐例记录**拒绝位置**与**该层特有断言**；三条共同断言见下文。不得用统一的「都在消费边界拒绝」覆盖派发前拒绝路径，也不得用共同断言替代分层断言。

| 编号 | 负例 | 构造方式 | 拒绝位置 | 该层特有断言 |
|---|---|---|---|---|
| N-18-01 | **Schema 结构合法但 profile 错配** | Result 通过 L1 Schema 校验，但返回的 `messageType` / `root` 与调用预期不符（例：请求 N2 Setup Request 收到 Release Command profile；期望 0xCB Authorized 收到 0xC9 Requested） | L3（Host / Runtime 消费边界，Result 已返回） | 返回 profile 身份与调用预期不符即拒绝；不重试换结果 |
| N-18-02a | **字段属于另一 profile — 真实 Provider 路径** | 真实 Provider 解码出越界投影（例：0xD4 Release Complete 的 `projection` 携带 `sessionAmbr`；N2 Release Response 携带 `qosFlows`） | L2（Provider 返回前） | Provider 返回 fault（`CodeProviderInternal`），不是协议结果；越界 Result **不会被发布**，调用方拿不到可消费 Result；不得静默删除、改名或改写字段 |
| N-18-02b | **字段属于另一 profile — 消费端受控注入** | 受控注入一份通过 L1、但含跨 profile 字段的 Result，绕过 Provider 发布路径 | L3（消费端白名单复核） | 即使上游守卫失效，L3 仍独立拒绝；不得把越界字段当作可忽略噪声 |
| N-18-03 | **Requested QoS 携带授权 5QI** | 0xC9 Result 的 `requestedQosFlows[]` 出现 `fiveQi`（授权语义），或 0xCB 出现 `fiveQiWithoutAuthorization` / 缺少 `fiveQi` | 真实路径 L1（Provider 返回前）；受控注入时 L3 的字段边界复核 | Provider 返回 fault；消费端不得把 Requested 结果当作授权结果，也不得合成 AUTHORIZED |
| N-18-04 | **`qualified=false`** | `status` 与 profile 身份、Schema 都匹配，但 `qualification.qualified=false`（含 NOT_QUALIFIED、以及 0xCA / 0xCC / 0xCD / 0xD2 与超出证据范围的输入） | L3（status 与 qualified 允许位） | 不得把可解码或 SUCCESS 当作已资格化 |
| N-18-05 | Schema 结构不符 / 截断 | 结构不符：缺必填字段、类型错误、未声明字段；截断：输入被截断 | 结构不符 → L1（Provider 返回 fault）；截断输入 → L3（INVALID Result 的 status 允许位） | 结构不符不得作为协议结果发布；截断 Result 由消费端按 `status` 拒绝 |
| N-18-06 | 错协议族 / D4 当 D1 | NAS 调用返回 N2 结构，或把 0xD4 当作 0xD1 消费 | 错协议族 → L1（`protocol` 枚举不符）；D4 当 D1 → L3（profile 身份与调用预期） | 协议身份或 profile 身份不符不得放行 |
| N-18-07 | 越权 | Capability 未声明或未获授权即调用 Codec READ | Runtime Action Boundary（派发前） | Provider IPC 次数为 **0**；**不产生 Codec Result**，因此本用例不适用「拒绝一个已返回 Result」的断言；不触发 Owner 调用 |

**共同验收结果。** 对矩阵中每一条（含 N-18-02a / N-18-02b）都成立，且**不假设存在 Codec Result**：

1. 不产生有效 Observation（不生成成功 Observation，也不把被拒结果作为业务输入放行）；
2. 不进入后继业务节点；
3. Owner mutation 次数为 **0**。

这三条共同断言与分层断言互补，不能互相替代：N-18-07 在派发前即被拒绝，Provider 调用与 Result 都不存在，其特有断言是 Provider IPC=0；N-18-02a 的 Result 在 Provider 侧就以 fault 终止，调用方拿不到可消费文档，其特有断言是「越界结果不会被发布」。把「拒绝发生在消费边界」当作共同前提会与这两条冲突，故不再使用该表述。

**取证要求。** 每条负例绑定发布包身份、Provider exact-head 与消费侧 exact-head，并按拒绝位置绑定对应一侧：Provider 路径（N-18-02a、N-18-03 的 L1 路径、N-18-05 的结构不符、N-18-06 的协议身份）由 Provider 候选包的定向测试取证；消费侧路径（N-18-01、N-18-02b、N-18-04、N-18-05 的截断、N-18-06 的 D4/D1、N-18-03 的注入路径）由 T2 消费验收取证；N-18-07 由 Runtime Action Boundary 的派发前拒绝取证。Host 真实 initialize/catalog/invoke 证据归 AC-026-16。**2026-12-04 已在受测提交 `ca-agent-next@3f74a3e7` + Provider `5ba1f49` 上执行本矩阵**：消费侧由 `scripts/sr026_host_t2_acceptance.py` 对真实 Provider 返回结果与受控注入执行，Provider 路径由同一 Provider 提交的定向测试日志取证，证据归档于 `docs/验收与实施/证据/SR-026/20261204-host-t2/`。

## 9. 实施顺序

1. 本 SR 中央设计独立复评并达到 READY。
2. ca-client-tools#55：实现 family-level Free5GC facade 与 Provider 3.0.0。
3. env-5gc-sim#92：迁移 Mock AMF，移除重复 NAS / N2 实现。
4. ca-skills#104：将 main 收敛为 CA-SL 1.6.0 YAML 并重写三项生命周期 Skill。
5. ca-agent-next Host / Runtime 只接入正式 Provider /2 package，不引入新 Runtime。
6. 完成真实全生命周期 E2E。

所有 PR 保持 OPEN，未经单独授权不得合并；不修改 env-openamsm 上游，不发布 Tag / Release，不更新 Consumer Pin。

## 修订记录

| 日期 | 版本 | 修订 |
|---|---|---|
| 2026-12-03 | 0.3.0 | 撤销 0xD1-only 与 C9/CB 分别 Capability 设计；建立 NAS / N2 协议族级 Codec、完整 Create/Modify/Release 矩阵、根因和跨仓清理顺序（ca-agent-next#197） |
| 2026-12-03 | 0.3.1 | 补齐治理头；以新 ID 追踪统一 Codec 验收并保留 IR-009 消费端 fail-closed 义务。 |
| 2026-12-04 | 0.3.2 | 补入 §3.3 两层校验与 profile 归属契约决定 D-026-P12（G.4 无条件关键字，因此族 Schema 只验证结构、Provider 校验 profile 字段归属、Host/T2 消费前复核）；新增 §8.1 AC-026-18 消费端负例矩阵（profile 错配、跨 profile 字段、Requested 携带授权 5QI、`qualified=false`，验收为拒绝继续业务处理且 Owner mutation=0）；保持 G.4、4/4、两份族 Schema 与 AC-026-18 NOT_RUN |
| 2026-12-04 | 0.3.3 | 把 `projection` description 的白名单载体写成可执行规则 R-1～R-10（标记块边界、profile 标识、字段分隔与空白、`none` 空集合、缺失/重复/未知 profile/重复字段/未声明字段/语法错误的拒绝行为、说明文字不参与解析），记录首版载体的歧义与最小调整；把「已有用例守卫两侧一致」改为实测事实（既有用例只覆盖执行表 ↔ `projection.properties`，description 解析由 O-01 在 #57 `8d51fa4` 补齐）；统一 #57 P1-2 关闭条件为「负责人确认 + O-01 在最终 Head 通过 + 独立复评确认」，明确 L3 与 AC-026-16/18 仍 NOT_RUN 且不是关闭前置 |
| 2026-12-04 | 0.3.4 | 修订 §8.1：共同验收结果改为「无有效 Observation、不进入后继节点、Owner mutation=0」并声明不假设存在 Codec Result；矩阵逐例记录拒绝位置与该层特有断言，N-18-02 拆为真实 Provider L2 fault（越界结果不发布）与消费端受控注入 L3 独立拒绝两条路径，N-18-07 明确 Runtime Action Boundary 派发前拒绝、Provider IPC=0、不产生 Result；同步 AC-026-18 表述。回填 D-026-P12 已获负责人确认与 #57 P1-2 在候选范围关闭，清除 CONTRACT_DECISION_PENDING；保留 #201 未合并、L3 与 AC-026-16/18 NOT_RUN |
| 2026-12-04 | 0.3.5 | 回填 Host/T2 消费端实施与验收：中央契约 #201 已合入 `05319caf`、Provider v3.0.0 已从 `5ba1f49` 正式发布；Next 在受测提交 `3f74a3e7` 实现 L3 Codec Result Profile Gate（R-1～R-10 解析、Provider 成功信封解包、调用预期/profile/白名单/status/qualified 复核）并接入 Runtime Action Boundary；官方 Provider 真实 initialize/catalog/invoke 与 AC-026-18 §8.1 全矩阵执行通过（AC-026-16 / AC-026-18 PASS），证据归档 `docs/验收与实施/证据/SR-026/20261204-host-t2/`；AC-026-19 真实生命周期 E2E 保持 NOT_RUN（真实栈停机，启动需授权） |
| 2026-12-04 | 0.3.6 | DeepSeek Harness（#202 复评 P1/P2 整改） | 文档头、§8 执行状态、修订记录 | 回填 #202 复评 P1/P2 整改后的重跑：同一 AC-026-16 / AC-026-18 在 `2b17134f` 上保持 PASS（首次验收 `3f74a3e7`）；证据目录不变；AC-026-19 E2E 仍 NOT_RUN | 复评整改后验收结论需与最新受测提交绑定，同时保留首次验收记录 | ca-agent-next#202 review 6186362100；#197 |
