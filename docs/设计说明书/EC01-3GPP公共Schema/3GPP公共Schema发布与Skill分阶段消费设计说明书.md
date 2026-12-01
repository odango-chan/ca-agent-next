# 3GPP 公共 OpenAPI 原版引用与 Skill 分阶段消费设计说明书

> 文档类型：功能设计说明书（EC01.3GPP；关联 EC03/F02/F06/F08/F09）
> 文档版本：0.4.6
> 修订日期：2026-12-01
> 状态：DRAFT / REVIEW_REQUESTED；原版 Source Bundle、OAS3 Consumer、Compiler 外部引用与 Codec 产品均未完成产品验收
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：生产级资格、全量 NAS/NGAP、修改上游 YAML、重定义 3GPP 标准、旧 CA-SL 兼容
> 上游：[IR-009](../../IR/IR%20总登记册.md#ir-009)、[Issue #47](https://github.com/odango-chan/ca-agent-next/issues/47)、[Issue #177](https://github.com/odango-chan/ca-agent-next/issues/177)
> SR：[SR-031](../../SR/SR-031-3GPP公共Schema-only-Publisher.md)、[SR-038](../../SR/SR-038-3GPP标准Operation目录与OpenAMSM实现映射.md)、[SR-010](../../SR/SR-010-OpenAMSM%20工具插件与按需编解码集成.md)、[SR-013](../../SR/SR-013-Compiler已检查when与发布产物.md)、[SR-025](../../SR/SR-025-MAS%20Owner%20Interface%20Package%20Publisher.md)、[SR-026](../../SR/SR-026-Codec公开工具发布.md)、[SR-027](../../SR/SR-027-技能Bundle构建与发布.md)

## 1. 不可变原则与本轮裁决

1. 唯一来源是 OpenAMSM 实际支持 / 构建使用的协议源快照；版本由文件规范标记和 OpenAMSM 构建 / 代码证据确认，不能自行选择 latest 或混合 commit。
2. 原版 OpenAPI YAML 原样代发布：字段、类型、注释、key 顺序、空白、换行、编码、`$ref`、路径全部不改。Publisher 只在原件树外增加 Source Lock / manifest / 测试证据。
3. 采用原生 OpenAPI 3.0 消费，不强制 Adapter / Projection。OAS 3.0 Schema Object 与 CA-SL 1.6.0 G.4 是不同 dialect；G.4 限制不能成为修改原件或另造影子标准的理由。
4. Skill-owned `requestSchema` 根和本地 Schema 节点仍遵循 G.4；在显式声明并 pin OpenAMSM Source Bundle 后，可以直接引用原版 OAS 3.0 `components/schemas`。外部目标按 OAS3 Schema Object 语义解析，不能转换成 G.4 或静默丢弃关键字。wire 表示由 ca-skills / Compiler Owner 在正式 1.6.0 Schema / Golden 冻结。
5. NAS / NGAP 不等于 SBI OpenAPI。TS 29.502 binary part 只定义原始 N1/N2 transport、MIME / Content-ID，不定义 NAS IE / NGAP ASN.1 解码字段。Result Schema 必须由 Codec Provider 按 OpenAMSM 协议源和已资格化消息 Profile 发布。
6. 全系统仍为 CA-SL 1.6.0 ONLY、Capability↔Callable 双向一对一、唯一 Plugin Manager、Host-owned ArtifactStore、Owner 权威 Receipt / Commit Proof；不提供旧版兼容。

本裁决取代“必须先发布 G.4 Adapter 才能引用原版 OpenAPI 类型”的旧假设。只有未来出现可复现的 OAS3 消费阻断，才另开 Issue 提出最小方案；当前不把 Adapter 作为产品路径或前置条件。

## 2. 已核实的 OpenAMSM 源快照

截至 2026-11-27，`env-openamsm/main` = `dc83ccbf5be54dcc7112dd43ba95ea6fa5975550`。这是已观察快照，正式发行仍需 OpenAMSM Owner 签认。

| 用途 | 原始路径 | 3GPP 标准版本 | OpenAPI / 源版本与 blob |
|---|---|---|---|
| SBI Nsmf | `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29502_Nsmf_PDUSession.yaml` | TS 29.502 V19.5.0 | OpenAPI 3.0.0；`info.version: 1.4.0`；`3572be0315a782691ce8b5546b7bc1d5b22fcd64` |
| Common Data | `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29571_CommonData.yaml` | TS 29.571 V19.6.0 | OpenAPI 3.0.0；`info.version: 1.6.1`；`e09e9bb4aef0cf24aee008da06b1ef0023475efb` |
| NRF NFManagement | `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29510_Nnrf_NFManagement.yaml` | TS 29.510 V19.6.0 | OpenAPI 3.0.0；`info.version: 1.4.1`；`59d115ee6c7f4854aa123ad0c4ff7112fa879d73` |
| AMF Communication | `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29518_Namf_Communication.yaml` | TS 29.518 V19.6.0 | OpenAPI 3.0.0；`info.version: 1.4.1`；`b695453dad07d1dd7b0d9a5ee28a80a71fee805d` |
| NAS 5GSM | `upstream/openamsm/lib/nas/5gs/support/r19.6.2/24501-j62-ch8-ch9.docx` | TS 24.501 R19.6.2 | `82dcc4c97436ec85c3da14bb35f022385c9484b6` |
| NGAP ASN.1 | `upstream/openamsm/lib/asn1c/support/ngap-r19.2.0/38413-j20.asn` | TS 38.413 R19.2.0 | `3fa6da460a85bb2054316afec3da37d2b7043fe0` |

OpenAPI `info.version` 是 API 文档版本，不是 3GPP TS 版本。TS 29.571 externalDocs 标记 V19.6.0，`info.version` 为 1.6.1。当前 Plugin ingress 选定面固定为 `PostSmContexts.requestBody` → `multipart/related` → `jsonData` → `#/components/schemas/SmContextCreateData`。在 source commit `dc83ccbf5be54dcc7112dd43ba95ea6fa5975550` 上静态递归遍历得到 4 份原版 YAML、102 个可达 Schema Component；未发现选定闭包内未解析目标或循环。该计数是固定快照的来源审计结果，仍需 Publisher / Compiler Golden 验证，不代表产品验收。闭包文件为 TS 29.502、TS 29.571、TS 29.510 NFManagement、TS 29.518 Namf Communication；不默认复制全部 472 份。TS 29.502 根文件含其他 operation 的外部引用，消费端必须先定位选定 surface，再 lazy resolve 其可达引用；不得全文件 eager resolve。若以后消费 response / callback，须将其作为额外选定根加入 Lock。NAS README 说明 NAS C files 从 TS 24.501 Word 源生成；NGAP C files 由 ASN.1 源生成。二者不是 OpenAPI YAML。

## 3. 工件与所有权

| 工件 | Owner | 责任 |
|---|---|---|
| OpenAPI Source Bundle | ca-skills / SR-031 | 原版 OAS3 YAML + 可达 refs，byte-for-byte 不变；无 Capability / Callable |
| SBI Ingress Consumer | Plugin / SR-010 | 原生解析 method/path/operationId、requestBody、multipart、JSON / binary parts、media type、Content-ID；只做 ingress 验证，并原样 staging N1 / N2 / N2 Ext1 bytes |
| Compiler OAS3 Resolver | Compiler / SR-013 | 对 Skill-owned G.4 Request 根中的精确外部 `components/schemas` 引用做 dialect-aware Link / Validate / Lock |
| Codec READ + Output Schema | ca-client-tools / SR-026 | 按授权 artifact slot 解码已资格化 NAS/NGAP Profile，发布 Provider Output Schema |
| Skill Request / Host Context | ca-skills / SR-029、SR-030 | Request 根归 Skill；Host Context 只经 `Contract.contexts`；Codec Result 只在 Procedure 执行期可用 |
| Schema Source Catalog / Standard Operation Catalog | Next / IR-009、SR-038 | 分来源、分版本登记标准原件、OpenAMSM source、CA overlay、MAS Owner、Provider Codec Output；标准 Operation 直接引用，不另造同义 OpenAMSM ID |

Source Bundle 不是 Interface Package，不授予 Tool Scope。SR-030 Host Context Schema-only Package 与 Source Bundle 不同，仍只经 `Contract.contexts`。

## 4. 原生 OpenAPI 3.0 引用规则

TS 29.502 `PostSmContexts` 的选定 ingress surface 为 operation 的 `requestBody`：`multipart/related` 中 `jsonData` 指向 `#/components/schemas/SmContextCreateData`。该组件不只引用 TS 29.571 CommonData，还引用 TS 29.510 NFManagement 的 `ServiceName` / `WAgfInfo` / `TngfInfo` / `TwifInfo`，以及 TS 29.518 Namf Communication 的 `NgRanTargetId` / `SbiBindingLevel`；因此该入口完整可达闭包为 §2 所列四份原版 YAML。binary slots 为 `binaryDataN1SmMessage`（`application/vnd.3gpp.5gnas`）、`binaryDataN2SmInformation` 与 `binaryDataN2SmInformationExt1`（`application/vnd.3gpp.ngap`）；encoding 声明 JSON `application/json` 与 binary part 的 `Content-Id`。

Plugin 按 OAS3 原件解析选定 operation / requestBody / content / multipart encoding / part Schema / media type / Content-ID，不能把 binary part 当作已解码字段。原始 TS 29.502 YAML 中其他 operation 的 refs 不属于当前选定闭包；Plugin / Compiler 必须 selection-scoped lazy resolve，不得因未选定 refs 不在 Bundle 中而失败。相对 `$ref` 以引用文件为基准；`../` 只有在规范化后仍位于锁定 Source Root 内才允许，逃出 Source Root 必须拒绝。

3GPP CommonData 的 `RefToBinaryData.contentId` 表示被引用 binary body part 的 `Content-ID` header 值。对 `PostSmContexts` 必须精确关联：`jsonData.n1SmMsg.contentId` ↔ `binaryDataN1SmMessage`；`jsonData.n2SmInfo.contentId` ↔ `binaryDataN2SmInformation`；`jsonData.n2SmInfoExt1.contentId` ↔ `binaryDataN2SmInformationExt1`。每个已声明引用必须且只能命中对应 slot；Content-ID 在 parts 间唯一；引用目标缺失、重复 ID、错槽或媒体类型不符均 fail-closed。未被 JSON 引用的 part 不得交给 Codec；额外或未引用 part 的拒绝 / 忽略由选定 ingress profile 明确规定，不能由 Schema 隐含推断。Header 名按 MIME 规则识别，Content-ID 值按标准 MIME 解析结果精确比较，不做自定义大小写转换或字符串裁剪。

Skill-owned `requestSchema` 根仍是本地 G.4 闭合对象。它可以在显式 pin Source Bundle dependency 后直接引用原版 OAS3 `components/schemas`，并保留 `nullable`、`oneOf`、`anyOf`、`allOf`、`pattern`、`additionalProperties`、`format` 等 OAS3 语义；不做 Adapter / Projection。只允许 pin 后的 Schema Component，不允许任意 URL、dynamic latest、Path Item / Operation / RequestBody / Response 或 Bundle 外文件。Compiler / Host 不支持可达语义时必须 fail-closed，不得静默忽略或产生部分 Artifact。

CEL 类型推导对 `anyOf` / `oneOf` 只无条件暴露在每个可满足分支中均声明、均列入 `required` 且类型一致的字段；其他字段仅在 CEL 类型系统显式支持 optional 时按 optional 暴露，否则不得无条件访问。`allOf` 按交集合并约束并合并 required 集合；nullable 的 Null 与 Missing 区分。dependency alias、relative path、JSON Pointer、Source Bundle identity 和 Lock wire 字段必须由 ca-skills / Compiler Owner 在正式 1.6.0 Schema / Golden 冻结；本设计不预造机器字段名。

## 5. T0～T4 分阶段边界

| 阶段 | 输入 / 责任 | 约束 |
|---|---|---|
| T0 Plugin | OAS3 operation / multipart / Content-ID；验证 JSON / binary parts，保存原始 N1/N2；最小 0xC9 / 0xD1 / 0xD4 分类 | 不完整解码；错误 fail-closed，无 Owner mutation |
| T1 Skill 选择 | 到场 SBI JSON / 归一化 Event、Skill-owned Request、when | 不调用 Codec；NAS-only 字段不能成为必填 |
| T2 Procedure | 已发布 Codec READ、授权 artifactRef/slot、Provider Output Schema | 只解码资格化 Profile；Output Schema 验证后 SourcePath 才可用；原 bytes 保留 |
| T3 Owner / Observation | 有效 T2 Result + Host Context / Owner READ | Owner Receipt / Proof 是 Commit 判据，Codec JSON 不是 Proof |
| T4 Continuation | 原 Run generation / identity 与合法 N1/N2 completion | 续跑原 Run，不重新选择 Skill 或重算 when |

| 入口 | T1 可用 | T2 才可用 |
|---|---|---|
| Create `PostSmContexts` | 实际 jsonData 字段（以 fixture 确认）+ N1 slot 引用 | N1 PSI / PTI / PDU Session Type / SSC mode |
| Modify / 0xC9 | SBI metadata、resource / original request identity、最小分类 | 修改内容 / QoS，取决于已资格化 Codec / Owner READ |
| UE Release / 0xD1 | SBI resource、0xD1 discriminator、N1 ref | Release Request PSI / PTI |
| 0xD4 / N2 completion | 原 Run correlation | 相应完成证据 |

T1 不得要求 NAS-only PDU Session Type / SSC mode；T2 必须校验 SBI / N1 冲突，禁止默认值补造。0xD4 / N2 completion 只续跑原 Run，不产生新候选。

## 6. NAS / NGAP Codec Output

Codec Result 由 SR-026 Provider 发布，不由 SBI Source Bundle 代替。NAS 依据 TS 24.501 R19.6.2 Word 源及 OpenAMSM 生成代码；NGAP 依据 TS 38.413 R19.2.0 ASN.1 及 asn1c 生成代码。Provider Output Schema 必须与真实 Decoder 逐字段一致，固定 message Profile、版本、slot、字段映射、unknown / extension 行为和 Golden。

ca-client-tools PR #39 的 Go 内部解码向量 / 方法不等于公开 Provider Capability / Callable / Output Schema；0xD1 首批资格不能外推到 0xC1 Establishment、0xC9 Modify 或 N2。若单个 Codec Capability 通过 enum selector 覆盖多 Profile，必须证明单一封闭 Output Schema 能表达所有字段约束并保持 Capability↔Callable 1:1；否则另提设计，不能暗中增加 Callable 或开放 tagged union。Codec Result 不是 Owner Receipt / Commit Proof。

## 7. Golden 与阶段门槛

| ID | 验收要求 | 当前状态 |
|---|---|---|
| DS-3GPP-01 | 固定 OpenAMSM commit / 四文件 Schema 闭包 / 标准版本 / Git blob / 选定 requestBody surface；跨 commit 混源失败 | Source Lock 未签认，NOT_RUN |
| DS-3GPP-02 | Source Bundle 逐文件 byte-for-byte；单字节 / 空格 / 注释 / CRLF 改动失败；不增加 per-file digest / package hash | Publisher 未发布，NOT_RUN |
| DS-3GPP-03 | PostSmContexts 的 n1SmMsg / n2SmInfo / n2SmInfoExt1 contentId 分别匹配对应 MIME Content-ID；引用目标缺失、重复 Content-ID、错槽、媒体类型不符时失败；未被 JSON 引用的 part 不得交给 Codec，额外 part 的拒绝 / 忽略由选定 ingress profile 决定 | Plugin / Compiler 未验收，NOT_RUN |
| DS-3GPP-04 | Skill G.4 根直接引用 pin 后 OAS3 Schema Component；保留 anyOf / oneOf / allOf / nullable / pattern / additionalProperties / format；未选定 refs 不 eager resolve | Compiler Schema / Golden 未冻结，BLOCKED |
| DS-3GPP-05 | Create T1 不要求 NAS-only 字段；T2 Codec Result 显式 SourcePath；SBI/N1 冲突在 mutation 前失败 | 作者源 / Provider Create Profile 未发布，BLOCKED |
| DS-3GPP-06 | 0xD1 / 0xC1 / 0xC9 / N2 独立资格化；截断 / 错 Profile / 0xD4 误作新候选失败 | Provider 未发布，BLOCKED |
| DS-3GPP-07 | 0xD4 / N2 completion 只续跑原 Run；原 bytes 保留；Codec Result 不作 Commit Proof | 联合实测 NOT_RUN |

SR-031、SR-010、SR-013、SR-026、SR-027 各自独立验收；任何一层 PASS 不自动升级下一层或系统 E2E。无 Codec 的 Skill 不因 Source Bundle / Codec 缺失被阻塞。

## 8. Schema Source Catalog 与 3GPP Standard Operation Catalog（IR-009 / SR-038）

### 8.1 两个独立目录，包不混装

Schema Source Catalog 只登记独立发布的来源包及其 provenance / version / visibility，不把不同来源拼成一个“最新 Schema”：

| 来源族 | 权威内容 | 版本身份 | 消费边界 |
|---|---|---|---|
| 3GPP 标准 | TS Release / TS 版本及标准 API / 协议定义 | 3GPP TS 版本 | 标准引用依据 |
| OpenAMSM `standard/` | OpenAMSM source snapshot 中未修改的 OAS3 YAML | OpenAMSM 产品版本、upstream commit、仓库 snapshot、TS 版本、OpenAPI `info.version` | 原件 byte-for-byte，单独 Source Bundle |
| OpenAMSM `patched/` / `modified/` | OpenAMSM patch 和 transform 后的 codegen 输入 | OpenAMSM 产品版本、source commit、patch/transform identity | 独立登记；内部构建/审计，不得冒充标准原件 |
| CA-maintained overlay | CA 独立维护的派生/修订 Schema | CA 自有 package/version，必须指向 sourceRef | 独立发布，不改写原件、不冒充官方 |
| MAS Owner Contract | Owner CapabilityContracts / ToolCatalog / Schemas / Evidence / Receipt | MAS package version | 独立 Owner Package，不是 3GPP Schema |
| Provider Codec Output | NAS/NGAP 解码结果契约与 Profile | Provider/package version、协议消息 Profile | 独立 Provider Package，不是 SBI OpenAPI |

公开、内部和 candidate 包都可以登记，但必须明确 visibility / publicationState。3GPP TS version、OpenAPI `info.version`、OpenAMSM product version、source commit、MAS package version、Provider version、CA overlay version 是不同版本轴，禁止折叠或互相替代。

### 8.2 3GPP 标准 Operation 直接引用

3GPP 是标准库。对标准已经定义的 Operation，目录主身份是精确版本化的 `standardRef`，至少锁定 TS 编号 / Release / TS 版本、Source Package、文件与 Git Blob、HTTP method、path 或 callback expression、Operation Object JSON Pointer。`operationId` 是检索/展示别名，不单独承担跨版本稳定身份。

Skill 的 `Contract.capabilities[]` 直接引用版本化 `standardRef` 字符串，例如 `3gpp:TS29502_Nsmf_PDUSession@V19.5.0#/paths/~1sm-contexts/post`；这是 CA 的标准定位字符串，不声称是 3GPP 官方 URI。已核对 CA-SL 1.6.0 `contract.schema.json`（Blob `d3521f4042dfdc7c805ffa6714f3f1a20c23290b`），该字段是非空 string，无需修改 CA-SL 语言版本或作者 Schema。

但现有 MAS Owner 1.6.0 `CapabilityContracts` Schema（Blob `3a6a904eb77f6c841dcc67d9cd2991866a16d831`）把 ID 限定为 `^mas\.` 且固定 22 条，不能承载 `3gpp:` 引用。不得放宽或污染已发布 MAS Owner Package。需要单独的 Standard Operation Implementation Binding Package / Schema，以 `standardRef` 为键绑定一个且仅一个公开 Callable；Compiler 的同一个 Capability Link Resolver 解析 `3gpp:` 标准引用和 `mas.*` Owner-defined IDs；由语义分类决定其保持扩展身份或在新 Owner package version 中迁移为标准引用，不增加第二套 Router。若既有 MAS Callable 被证明与标准 Operation 完全等价，必须在新 Owner package version 中显式迁移公开身份，禁止同一个 Callable 同时以 `mas.*` 和 `3gpp:*` 两个 ID 发布。

### 8.3 三个独立实现维度与 Agent 暴露

Standard Operation Binding Package 为 provider-neutral：实现包与 Callable 发布包分别 pin，二者可以相同也可以不同；CA Client Tools Generic SBI Provider 不得被强行记为 OpenAMSM Owner。每个 standardRef 最终只允许一个公开 Callable，仍由同一个 Capability Link Resolver 解析。CA Inventory Schema v2 只定义可演进字段结构和状态不变量，不得把当前 Provider Catalog v3、0 个 Binding 或 NOT_RUN 写成 schema const；未来状态（包括 AVAILABLE）必须可表示，但 Inventory Package 本身仍保持 non-executable。

每条标准 Operation 分别登记三个互不替代的维度：

1. **OpenAMSM source-side implementation**：OpenAMSM 2.8.0 固定源码中作为 SBI server endpoint、outbound SBI/callback 或双向交互的实现状态、role、验证等级与源码证据。
2. **CA Client Tools operation-specific SBI client binding**：CA 是否能以明确的标准引用、HTTP method/path、request/response/error mapping 和生产 Callable 调用该标准 Operation。共享 transport 或 Generic SBI Executor 仅是基础设施，不是逐项 Binding。
3. **Agent exposure**：只有兼容的公开契约、唯一 Callable、Runtime Binding、Compiler/Studio 消费和所需 Golden 均通过后，才能标记 AVAILABLE。

当前固定 CA Client Tools 快照为 `ca-client-tools@950067baee55e32ef7f57c92518ee6163bd8f333`，Provider Catalog v3 Blob `49e5884d6cdef10f3b24eae57ee17ba437e1f17f`。共享 h2c SBI Transport 与 Generic SBI Executor 已实现，但 production `genericSBI` Binding 数量为 0；Catalog 的三个公开 Callable（MAS context read、NF metrics、NAS Codec READ）均未逐项映射到这 53 个 3GPP standardRef。因此 40 个 Service Operation 当前为 **0/40 operation-specific client binding implemented**，13 个 callback 对 outbound SBI client 为 `NOT_APPLICABLE`。OpenAMSM 侧静态分类为 19/53 implemented、34/53 not_implemented（17/23 Service Operation、2/11 callback）；核验等级分布为 Nsmf 16 项全 `static_audit_passed`、Nnrf 仅 DeregisterNFInstance 1 项 `static_audit_passed`、Namf 23 项均为 `static_candidate`。该分类不代表 Runtime 验收。

`source.operationKind` 必须根据标准引用 JSON Pointer 判定：包含 `/callbacks/` 为 `CALLBACK_OPERATION`，否则为 `SERVICE_OPERATION`；不能仅依据 `source.direction` 统计，因为 callback 可能同时具有 OpenAMSM 双向行为。Callback receiver 若需由 CA 提供，属于 Host/Ingress 或专门的 callback server 责任，不得推定为 CA Client Tools outbound client 能力。Callback 不是 Skill 主动调用入口，Agent exposure 为 NOT_APPLICABLE。

未实现项仍进入目录，状态可在 Studio 展示，但不能把状态编码进标准引用或 Capability ID。不得把 3GPP Operation 与 MAS Callable 强制一对一；CA-SL 已发布的 Skill-facing Capability ↔ Callable 仍严格双向一对一。

### 8.4 当前固定样本与 MAS 边界

OpenAMSM 2.8.0 当前 `standard/` 树的 PostSmContexts 选定闭包仍为 TS 29.502 V19.5.0 / TS 29.571 V19.6.0 / TS 29.510 V19.6.0 / TS 29.518 V19.6.0 四份 OAS3 YAML、102 个可达 Schema Component。当前已核对 `env-openamsm@owner-mas-1.6.0`：upstream OpenAMSM source commit `c27e1761ae09957a474cc2b0208d227cde64aabf`，Owner 发布仓库快照 `989e064cc02d4851d1e334a226bbcfd37524d5a3`。

MAS Owner Package `urn:openamsm:mas:tool-contracts` v1.6.0 有 22 个公开 Capability / 22 个 Callable、1 个 internal-only `MAS.RECONCILE`、2 个退役 N1 Parser 和 7 个不发布的历史 OES Callable。22 个 MAS 条目先保持 Owner-defined public identities；`mas.*` namespace 不等于已经证明“没有 3GPP 标准等价项”。当前四文件 Bundle 未覆盖所有相关 TS（例如 SM Policy、Charging、PFCP、UECM、事件服务），逐项分类前必须保持 `CLASSIFICATION_PENDING`。`mas.sc.context.create` 等名称与 3GPP Operation 相似，不足以证明语义、输入、输出、方向和副作用等价；若证明精确等价，必须在新 Owner package version 中迁移身份，禁止双重 Callable 绑定。

当前四文件 Source Bundle 的 53 个 `operationId` 已形成 SR-038 全量清单：TS 29.502 16、TS 29.510 14、TS 29.518 23、TS 29.571 0；40 个 Service Operation 与 13 个 callback 分开登记。OpenAMSM 侧静态分类为 19/34（17/23 Service Operation、2/11 callback）；CA Client Tools 侧为 0/40 Service Operation production client binding，13 个 callback 对 outbound client 为 NOT_APPLICABLE。Generic SBI transport/executor 已实现但没有 production genericSBI Binding，静态源码候选不等于 Runtime 验收。NAS 0xD1 Codec 的 Provider 2.0.0-rc.1 目前只有 PR #48 的 `TEST_FIXTURE_ONLY` Package Candidate，Compiler /2 正式 Build/Verify、Provider Release 和 Host E2E 仍 NOT_RUN.

详细来源、53 Operation 清单、22 MAS 对照和 AC 见 [SR-038](../../SR/SR-038-3GPP标准Operation目录与OpenAMSM实现映射.md)。SR-031/025/026/027 继续各自负责真实 Publisher/Package；SR-038 负责目录、标准引用和映射规则，不把设计登记当作产品发布。

## 修订记录

| 日期 | 版本 | 修订者/模型 | 章节 | 修改内容 | 原因 | 关联 |
|---|---|---|---|---|---|---|
| 2026-11-27 | 0.1.0 | ChatGPT / GPT-6 | 全文 | 建立 3GPP 公共 Schema、T0～T4 与 Source/Codec/Compiler 分层候选 | 修正 Create 选择前解码循环 | IR-009；Issue #47 |
| 2026-11-27 | 0.2.0 | ChatGPT / GPT-6 | 全文 | 冻结 OpenAMSM 实际支持版本与原版 YAML byte-for-byte 代发布 | 禁止任何 3GPP YAML 变更 | Issue #47；SR-031/026/013 |
| 2026-11-27 | 0.3.0 | ChatGPT / GPT-6.2 | 全文 | 撤销强制 Adapter，确立 OAS3 原生消费与精确组件引用；补齐源版本 / blob、Compiler Resolver 和 Codec Output 边界 | 不应因 G.4 限制复制或投影 3GPP 标准 | Issue #47；SR-031/010/013/026/027 |
| 2026-11-27 | 0.3.1 | ChatGPT / GPT-6.2 | §2、§4、§7 | 补齐 PostSmContexts 四文件 / 102 Component 的选定闭包、lazy ref 解析、OAS3 实际关键字与 RefToBinaryData Content-ID 对应关系 | 防止漏锁传递依赖、全文件 eager resolve 和 multipart 二进制错配 | Issue #47；SR-031/010/013；CA-SL 1.6.0 |
| 2026-11-27 | 0.3.2 | ChatGPT / GPT-6.2 | §4、DS-3GPP-03～04 | 收紧 union 类型推导到 required 字段；明确未引用 multipart part 的消费隔离与 ingress profile 策略 | 不把可选字段误判为必有，也不超出原版 OpenAPI Schema 施加隐含拒绝 | Issue #47；SR-010/013；CA-SL 1.6.0 |
| 2026-11-27 | 0.3.3 | ChatGPT / GPT-6.2 | DS-3GPP-03 | 将未引用 part 的处理收敛为 Codec 隔离，额外 part 策略交由 ingress profile | 避免把 OpenAPI Schema 未声明的额外 part 一概判为非法 | Issue #47；SR-010/031；F06 |
| 2026-11-27 | 0.3.4 | ChatGPT / GPT-6.2 | §2、§4 | 将 SBI Ingress Consumer 摘要补齐 N2 Ext1 原始 bytes staging，与三组 Content-ID 映射对齐 | 避免汇总表遗漏第三个二进制槽 | Issue #47；SR-010/031；F03.05/F06 |
| 2026-12-01 | 0.4.0 | ChatGPT / GPT-6.2 | §3、§8 | 增加 Schema Source Catalog 与 Standard Operation Catalog；冻结 3GPP 标准直接引用、实现/Agent 暴露分离、MAS Owner 扩展边界及 Provider Candidate 状态 | 防止把标准 Operation 重新包装成 OpenAMSM Capability，或把实现误报为 Agent 可调用 | IR-009；SR-038；Issue #177；ca-client-tools PR #48 |
| 2026-12-01 | 0.4.1 | ChatGPT / GPT-6.2 | §8.2 | 明确 CA-SL 1.6.0 Contract 可直接承载标准引用字符串，但 MAS Owner 1.6.0 的 `^mas\.` / 22 条 Schema 不承载标准引用；新增独立 Standard Operation Binding Package 要求 | 保留已发布 MAS Owner 契约，避免双重 Capability 身份与 Callable 复用 | IR-009；SR-038；Issue #177；CA-SL Contract Schema Blob `d3521f4`；MAS CapabilityContracts Schema Blob `3a6a904e` |
| 2026-12-01 | 0.4.2 | ChatGPT / GPT-6.2 | §8、SR-038 导航 | 将标准 Operation 导航从 TS 29.502 单文件 16 项更新为四文件 Source Bundle 53 项，并同步 18/35 初步实现候选、40/13 Service/Callback 分类 | 使 EC01 Source Catalog 与 Capability Catalog 覆盖当前选定四文件的完整 Operation 清单 | IR-009；SR-038 v0.1.6；Issue #177；PR #184 |

| 2026-12-01 | 0.4.3 | ChatGPT / GPT-6.2 | §8.2、MAS Owner 基线 | 修正 MAS Owner 22 项分类口径：Owner namespace 不等于扩展结论；逐项标准等价性待相关 TS 盘点和语义复核 | 避免未覆盖 TS29.512/Charging/PFCP/UECM 等相关标准时误判为 OpenAMSM Extension | IR-009；SR-038 v0.1.7；Issue #177；PR #184 |
| 2026-12-01 | 0.4.4 | ChatGPT / GPT-6.2 | §8.3～8.4 | 将 OpenAMSM source-side implementation、CA Client Tools operation-specific SBI client binding、Agent exposure 拆分为三个独立维度；记录 Generic SBI foundation 与 0/40 production binding，并同步 Nnrf R3 route/FSM 纠偏 | 防止把通用 Executor 当作逐项客户端实现，也防止把服务端实现误报为 Agent 可调用 | IR-009；SR-038 v0.1.8；Issue #177；ca-schemas PR #2 R4 |
| 2026-12-01 | 0.4.5 | ChatGPT / GPT-6.2 | §8.3～8.4 | 将标准实现绑定包改为 provider-neutral；同步 Nsmf 16 项 static_audit_passed、Nnrf/Namf candidate 等级和 GetNFInstance 只读 Pilot / 307-308 redirect 前置条件 | 避免把 CA Client Tools Callable 误归属 OpenAMSM，并使静态核验等级与 Inventory v2 一致 | IR-009；SR-038 v0.1.9；Issue #177；ca-schemas PR #2 R4 |
| 2026-12-01 | 0.4.6 | ChatGPT / GPT-6.2 | §8.3～8.4 | 明确 Inventory Schema v2 的 future-state extensibility；纠正 GetNFInstance NFProfile 在 TS 29.510 本地定义、嵌套类型引用 TS 29.571 CommonData 的边界 | 防止把快照事实固化为 Schema 常量，保证 Pilot 的 OAS3 跨文件引用准确 | IR-009；SR-038 v0.1.10；Issue #177；ca-schemas PR #2 R5 |
