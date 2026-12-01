# CA Schemas Registry：3GPP OpenAPI Source Bundle 与 Skill 分阶段消费设计说明书

> 文档类型：功能设计说明书（EC01.3GPP；关联 EC03/F02/F06/F08/F09）
> 文档版本：0.3.17
> 修订日期：2026-12-01
> 状态：DRAFT / REVIEW_REQUESTED；ca-schemas PR #2 已分开登记 3GPP Original、CA-derived、MAS Owner Contract、CA 3GPP Capability Inventory 四个 candidate；CI #46570364277 的 Lock / Git Blob / selected closure / RATTYPE / deterministic archives / Portal checks PASS；OAS3 dialect Link/Validate、Compiler/Plugin/Studio/Runtime 产品仍 NOT_RUN
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：生产级资格、全量 NAS/NGAP、修改上游 YAML、重定义 3GPP 标准、旧 CA-SL 兼容
> 上游：[IR-009](../../IR/IR%20总登记册.md#ir-009)、[Issue #47](https://github.com/odango-chan/ca-agent-next/issues/47)
> SR：[SR-031](../../SR/SR-031-3GPP公共Schema-only-Publisher.md)、[SR-033](../../SR/SR-033-3GPP-API-Capability-Inventory与OpenAMSM实现覆盖.md)、[SR-025](../../SR/SR-025-MAS%20Owner%20Interface%20Package%20Publisher.md)、[SR-010](../../SR/SR-010-OpenAMSM%20工具插件与按需编解码集成.md)、[SR-013](../../SR/SR-013-Compiler已检查when与发布产物.md)、[SR-026](../../SR/SR-026-Codec公开工具发布.md)

> **CA Schemas publication-family boundary (2026-12-01):** `odango-chan/ca-schemas` is the canonical Registry / Publisher. It now has four distinct candidate packages: `3gpp.5gc.sm-lifecycle.r19@0.1.0` (Original, `overlay.kind:none`), `ca.3gpp.5gc.sm-lifecycle.r19@0.1.0` (CA-derived RATTYPE-001 overlay), `openamsm.mas.owner-contracts@1.6.0` (MAS Owner Contract Bundle, not a Compiler Interface Package), and `ca.3gpp.nsmf-pdusession.capabilities.r19@0.1.0` (non-executable CA-owned Operation Inventory, not 3GPP-defined CapabilityContracts). [ca-schemas PR #2](https://github.com/odango-chan/ca-schemas/pull/2) [CI #46570364277](https://github.com/odango-chan/ca-schemas/actions/runs/46570364277) passed static Registry / Lock / Git Blob / archive / Portal checks. The repository is public; `audience: internal` is descriptive only and does not provide confidentiality. Formal Releases remain disabled pending redistribution-rights review and product qualification. `ca-agent-next` remains the design and consumer-contract authority.


## 1. 不可变原则与本轮裁决

1. R19 的原始来源包与 CA 修订包必须并行存在且身份分离：Original package `3gpp.5gc.sm-lifecycle.r19@0.1.0` 固定 `standard/` 原始 bytes、`overlay.kind:none`；需要 RATTYPE-001 修正的消费端选择 `ca.3gpp.5gc.sm-lifecycle.r19@0.1.0`，其 overlay 有独立 Package ID、snapshot、规范依据、base/derived Git Blob 与 Lock，不能伪装为 OpenAMSM 或 3GPP 官方原件。
2. CA bundle 内的 OpenAPI YAML 在 Source Lock 建立后原样代发布：字段、类型、注释、key 顺序、空白、换行、编码、`$ref`、路径均不得在 Publisher 阶段改变。允许的标准修订只在 bundle 构建阶段以明确 overlay 形成，并记录 base/derived bytes；Publisher 只发布已锁定结果。
3. 采用原生 OpenAPI 3.0 消费，不强制 Adapter / Projection。OAS 3.0 Schema Object 与 CA-SL 1.6.0 G.4 是不同 dialect；G.4 限制不能成为修改原件或另造影子标准的理由。
4. Skill-owned `requestSchema` 入口路径始终位于当前 Skill Package 下，可为本地 G.4 闭合根，也可为内容恰好只有一个 `$ref` 的 OAS3 根引用别名；显式声明并 pin OpenAMSM Source Bundle 后，两种形式都可精确引用原版 OAS3 `components/schemas`。纯 `$ref` 别名不套用 G.4 闭合规则，不添加兄弟 Schema 关键字或 wrapper；只有本地 G.4 根 / 节点遵循 G.4，外部目标及可达闭包按 OAS3 Schema Object 语义原样解析，不能转换成 G.4 或静默丢弃关键字。wire 表示由 ca-skills / Compiler Owner 在正式 1.6.0 Schema / Golden 冻结。
5. NAS / NGAP 不等于 SBI OpenAPI。TS 29.502 binary part 只定义原始 N1/N2 transport、MIME / Content-ID，不定义 NAS IE / NGAP ASN.1 解码字段。Result Schema 必须由 Codec Provider 按 OpenAMSM 协议源和已资格化消息 Profile 发布。
6. 全系统仍为 CA-SL 1.6.0 ONLY、Capability↔Callable 双向一对一、唯一 Plugin Manager、Host-owned ArtifactStore、Owner 权威 Receipt / Commit Proof；不提供旧版兼容。

本裁决取代“必须先发布 G.4 Adapter 才能引用原版 OpenAPI 类型”的旧假设。只有未来出现可复现的 OAS3 消费阻断，才另开 Issue 提出最小方案；当前不把 Adapter 作为产品路径或前置条件。

## 2. 已核实的 OpenAMSM 源快照

截至 2026-12-01，来源仓库固定为 `odango-chan/env-openamsm@989e064cc02d4851d1e334a226bbcfd37524d5a3`；上游归档身份另记录于 `upstream.lock.yaml`，archive commit `c27e1761ae09957a474cc2b0208d227cde64aabf`。SourceRoot 固定为 `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/`，selectedDirectory 为 `standard/`，所有原始相对路径均保留 `standard/` 前缀。四个原始 OpenAPI 文件与公开 `open5gs/open5gs@0c6be246f061613982519f19c07f4146d4eb3044` 对应文件 Git Blob byte-identical；该公开 mirror 不是 3GPP 权威。`env-openamsm` commit 是 CA 工作仓快照身份，不冒充未经核验的 OpenAMSM 官方发布 commit。

| 用途 | 原始路径 | 3GPP 标准版本 | OpenAPI / 源版本与 blob |
|---|---|---|---|
| SBI Nsmf | `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29502_Nsmf_PDUSession.yaml` | TS 29.502 V19.5.0 | OpenAPI 3.0.0；`info.version: 1.4.0`；`3572be0315a782691ce8b5546b7bc1d5b22fcd64` |
| Common Data | `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29571_CommonData.yaml` | TS 29.571 V19.6.0 | OpenAPI 3.0.0；`info.version: 1.6.1`；`e09e9bb4aef0cf24aee008da06b1ef0023475efb` |
| NRF NFManagement | `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29510_Nnrf_NFManagement.yaml` | TS 29.510 V19.6.0 | OpenAPI 3.0.0；`info.version: 1.4.1`；`59d115ee6c7f4854aa123ad0c4ff7112fa879d73` |
| AMF Communication | `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29518_Namf_Communication.yaml` | TS 29.518 V19.6.0 | OpenAPI 3.0.0；`info.version: 1.4.1`；`b695453dad07d1dd7b0d9a5ee28a80a71fee805d` |
| NAS 5GSM | `upstream/openamsm/lib/nas/5gs/support/r19.6.2/24501-j62-ch8-ch9.docx` | TS 24.501 R19.6.2 | `82dcc4c97436ec85c3da14bb35f022385c9484b6` |
| NGAP ASN.1 | `upstream/openamsm/lib/asn1c/support/ngap-r19.2.0/38413-j20.asn` | TS 38.413 R19.2.0 | `3fa6da460a85bb2054316afec3da37d2b7043fe0` |

OpenAPI `info.version` 是 API 文档版本，不是 3GPP TS 版本。首批完整生命周期采用分 TS 版本矩阵：TS 29.502 V19.5.0、TS 29.571 V19.6.0、TS 29.510 V19.6.0、TS 29.518 V19.6.0；不追求所有 TS 小版本号一致。Original package `3gpp.5gc.sm-lifecycle.r19@0.1.0` 原样保留四份 `standard/` bytes，Source Lock `overlay.kind:none`；CA-derived package `ca.3gpp.5gc.sm-lifecycle.r19@0.1.0` 在相同 base 上只对 CommonData 应用 CR-0722 Rev.1 RatType overlay。两包 Source Lock 记录 base/derived Git Blob 与 byte length，不增加逐文件 SHA-256、package digest 或签名；均标记 `official_upstream_claim=false`。ca-schemas PR #2 已通过静态 Lock / Blob / closure / RATTYPE / deterministic archive CI；OAS3 dialect Link/Validate 和产品消费仍 NOT_RUN。
Original package 的来源身份是 `odango-chan/env-openamsm@989e064cc02d4851d1e334a226bbcfd37524d5a3` pinned archive snapshot；四个原始 OpenAPI 文件已独立对照公开 byte-equivalent mirror 的 Git Blob。该证据只证明与固定 mirror 文件相同，不证明 OpenAMSM commit 是官方发布 commit，也不宣称 mirror 是 3GPP authority。若未来要求 ETSI 官方发布包的完整来源链，仍须另做正式来源核验。

OpenAMSM Runtime 的代码生成链另有语义边界：README 以 `patched/` 作为 `transform.py` 输入，再由 `generator.sh` 消费 `modified/`；`transform.py` 会注释部分 `allOf` pattern / `oneOf` required 约束，并压平可扩展 `anyOf` / `oneOf` 枚举。三个选定闭包中，`modified/` 相对 `standard/` 分别有 25 / 22 / 8 个 Schema Component block 文本不同。故 Compiler / Studio Source Bundle 只消费 `standard/`；`patched/` / `modified/` 不得进入 Bundle，也不得作为 OAS3 Schema 权威。Publisher 只验收原始源选择与不可变发布；Runtime generated C model 与原始 OAS3 的语义一致性由 SR-010 AC-010-11 另行验收，不因 generator 成功而默认 PASS。

**RATTYPE-001 上游正式处置（2026-12-01）：**CR #0722 Rev.1（C4-262281 / CP-261046）与 ETSI V19.7.0 / V19.8.0 Annex A.2 确认修正后的 RatType：字符串 enum 含 `HSPA_EVOLUTION`，第二个 `anyOf` 分支为独立开放 `type: string`。Original package `3gpp.5gc.sm-lifecycle.r19@0.1.0` 保留 CommonData base blob `e09e9bb4aef0cf24aee008da06b1ef0023475efb` 与原始缺陷；CA-derived package `ca.3gpp.5gc.sm-lifecycle.r19@0.1.0` 使用独立 Source Lock，CommonData derived blob `0b089fa6acfccc3ad130d0b80cfc1497b1e5242a`，另外三份 API YAML 与 base bytes 一致。ca-schemas CI #46570364277 已通过 RatType shape、三根静态闭包和确定性归档；不冒充 OpenAMSM 官方 V19.7/V19.8 原件，也不修改 `upstream/openamsm/`。OAS3 dialect-aware Link/Validate、Compiler、Plugin、Studio、Runtime 与产品验收仍各自 NOT_RUN。

### OAS3 Schema 递归引用的来源准入边界

按 [OpenAPI 3.0 Reference Object](https://spec.openapis.org/oas/v3.0.3#reference-object) 与 [JSON Schema recursion](https://json-schema.org/understanding-json-schema/structuring#recursion)，可解析的**递归对象/数组 Schema**（如 Node.children.items 指回 Node）不能仅因 $ref 图存在环而判 INVALID；Resolver / 静态闭包扫描应维护 visited/active 集合、有限终止并保留合法递归边。对**纯 $ref 别名互相循环、没有任何实际 Schema 结构**的不可生产引用，应 fail-closed；不得将其误作已完整 Link/Validate。原始外部 OAS3 bytes 不变；具体递归合法性仍由正式 dialect-aware Validator 判断，不以静态扫描替代产品验收。

本轮对固定 OpenAMSM V19.6.0 选定三根按原件重新统计的 $ref 图无循环（Create 102 / Modify 97 / Release 49；并集 119），故该补充**不改变 RATTYPE-001 的 Create / Modify 来源语义阻断或 Release 独立资格化**。目标仓实现/静态工具的合成正反用例见 [env-openamsm PR #35](https://github.com/odango-chan/env-openamsm/pull/35)；其技术静态用例不授权 Compiler Build/Verify 产品 PASS。

三个选定 requestBody roots 的静态递归 `$ref` 闭包如下（仅 Schema Component，不含 Response / Callback）：

| 生命周期 | operationId / HTTP path | requestBody / JSON Schema root | multipart slots | 可达闭包 |
|---|---|---|---|---|
| Create | `PostSmContexts` / `POST /sm-contexts` | required；multipart `jsonData` → `SmContextCreateData` | N1、N2、N2 Ext1 | 4 文件 / 102 Components |
| Modify | `UpdateSmContext` / `POST /sm-contexts/{smContextRef}/modify` | required；application/json 或 multipart `jsonData` → `SmContextUpdateData` | N1、N2、N2 Ext1 | 3 文件 / 97 Components |
| Release | `ReleaseSmContext` / `POST /sm-contexts/{smContextRef}/release` | optional；application/json 或 multipart `jsonData` → `SmContextReleaseData` | N2 | 2 文件 / 49 Components |

三个根的去重并集为 4 份 YAML / 119 个唯一可达 Schema Component；不要求复制全部 472 份 YAML。每个 operation 的 Request Schema root 和闭包必须分别锁定，后续若消费 Response / Callback 再新增明确根。NAS README 说明 NAS C files 从 TS 24.501 Word 源生成；NGAP C files 由 ASN.1 源生成，二者不是 OpenAPI YAML。

## 3. 工件与所有权

| 工件 | Owner | 责任 |
|---|---|---|
| 3GPP Original Source Bundle | ca-schemas / SR-031 | 原始 `standard/` OAS3 YAML + 可达 refs，`overlay.kind:none`；无 Capability / Callable |
| CA-derived Source Bundle | ca-schemas / SR-031 | 独立 Package ID / Source Lock；仅应用明确 RATTYPE-001 overlay；不冒充 3GPP Original |
| MAS Owner Contract Bundle | ca-schemas / SR-025 | MAS 1.6.0 Owner CapabilityContracts / ToolCatalog / Evidence Guarantees / JSON Schemas；不是 Compiler Interface Package |
| 3GPP Operation Capability Inventory | ca-schemas / SR-033 | 所有 TS 29.502 operationId 都登记；实现状态 `[IMPLEMENTED]` / `[NO_IMPLEMENTATION]`；非可执行，不生成 Callable |
| SBI Ingress Consumer | Plugin / SR-010 | 原生解析 method/path/operationId、requestBody、multipart、JSON / binary parts、media type、Content-ID；只做 ingress 验证，并原样 staging N1 / N2 / N2 Ext1 bytes |
| Compiler OAS3 Resolver | Compiler / SR-013 | 对 Skill-owned G.4 Request 根中的精确外部 `components/schemas` 引用做 dialect-aware Link / Validate / Lock |
| Codec READ + Output Schema | ca-client-tools / SR-026 | 按授权 artifact slot 解码已资格化 NAS/NGAP Profile，发布 Provider Output Schema |
| Skill Request / Host Context | ca-skills / SR-029、SR-030 | Request 根归 Skill；Host Context 只经 `Contract.contexts`；Codec Result 只在 Procedure 执行期可用 |

3GPP Source Bundle、MAS Owner Contract Bundle、Capability Inventory 都不是 SR-030 Compiler Interface Package，不授予 Tool Scope。3GPP Capability Inventory 不是 3GPP 定义的 CA-SL CapabilityContracts；即使标记 `[IMPLEMENTED]` 也不是 Skill Callable，`[NO_IMPLEMENTATION]` 项不得进入可执行 ToolCatalog。MAS Owner 22/22 Capability / Callable 是独立 Owner Contract。SR-030 Host Context Schema-only Package 仍只经 `Contract.contexts`。

## 4. 原生 OpenAPI 3.0 引用规则

Plugin / Compiler 的 SBI 选定面是三个 operation 的 `requestBody`，并分别解析其 `content` 与 JSON root：Create `PostSmContexts` 的 multipart `jsonData` → `SmContextCreateData`；Modify `UpdateSmContext` 的 application/json schema 或 multipart `jsonData` → `SmContextUpdateData`；Release `ReleaseSmContext` 的可选 application/json schema 或 multipart `jsonData` → `SmContextReleaseData`。三根的可达闭包分别为 4 文件 / 102 Components、3 文件 / 97 Components、2 文件 / 49 Components；并集为 4 文件 / 119 Components。

Create / Modify 的 multipart slots 为 `binaryDataN1SmMessage`（`application/vnd.3gpp.5gnas`）、`binaryDataN2SmInformation` 和 `binaryDataN2SmInformationExt1`（均为 `application/vnd.3gpp.ngap`）；Release 只定义 `binaryDataN2SmInformation`。依据 CommonData `RefToBinaryData.contentId`，Create / Modify 分别校验 `n1SmMsg.contentId` ↔ N1、`n2SmInfo.contentId` ↔ N2、`n2SmInfoExt1.contentId` ↔ N2 Ext1；Release 只校验 `n2SmInfo.contentId` ↔ N2。JSON-only 请求不得携带无法命中的 multipart Content-ID 引用；未被 JSON 引用的 binary part 不得交给 Codec。

Plugin 按 OAS3 原件解析三个选定 operation 的 requestBody / content / multipart encoding / part Schema / media type / Content-ID，不能把 binary part 当作已解码字段。Response、Callback 和其他 operation 不属于当前选定闭包；Plugin / Compiler 必须 selection-scoped lazy resolve，不得因未选定 refs 不在 Bundle 中而失败。相对 `$ref` 以引用文件为基准；`../` 只有在规范化后仍位于锁定 Source Root 内才允许，逃出 Source Root 必须拒绝。

3GPP TS 29.502 §6.1.2.4（[ETSI TS 129 502 V19.5.0](https://www.etsi.org/deliver/etsi_ts/129500_129599/129502/19.05.00_60/ts_129502v190500p.pdf)）明确规定 multipart 必须包含一个 JSON body part 和一至两个 binary body parts；JSON part 是 multipart 的 root，必须作为第一个 body part，multipart `type` 参数指定 `application/json`，无需 `Start` 参数。故尽管 OAS3 inline multipart `properties` 没有 `required: [jsonData]`，只要选择 `multipart/related`，`jsonData` 就是规范要求的必需 root part。Create 的整个 requestBody required 且仅 multipart；Modify 的 body required、可选 JSON-only 或 multipart；Release 的整个 body optional，body 缺省为正例，但若选择 multipart，仍必须含 JSON root 和 binary part。Create / Modify multipart 必须含一个 JSON root 与一至两个 binary parts；N11 的合法 slot 集合为 `{N1}`、`{N2}`、`{N1,N2}`、`{N2,N2Ext1}`。`n2SmInfoExt1` 仅在收到多于一个 N2 SM Information 时存在，必须伴随基础 `n2SmInfo`；因此 `{N1,N2,N2Ext1}` 因超过两个 binary parts 拒绝，`{N1,N2Ext1}` / `{N2Ext1}` 因缺少基础 N2 拒绝。Release 只有 N2 slot，因此 multipart 必须含一个 JSON root 与一个 N2 part，不接受 N1 / N2Ext1。JSON root 第一 part、Content-Type 为 `application/json`、`type` 参数正确；每个 binary part 都有唯一 Content-ID，JSON 中相应 `RefToBinaryData.contentId` 精确引用它；缺 JSON root、缺引用、重复 ID、错槽、错媒体类型、超过两个 binary parts 或未引用 part 均 fail-closed。JSON-only 请求不得出现 binary part 或悬空 Content-ID。`SmContextCreateData` 的 required 字段使空 `{}` 在 Schema 层拒绝；`SmContextUpdateData` / `SmContextReleaseData` 没有 required 属性，空 `{}` 可在 Schema 层通过，后续业务有效性由 Procedure / Owner 校验，不得在 Ingress 臆造非空约束。

Skill-owned `requestSchema` 入口路径始终属于当前 Skill Package（`schemas/*.schema.yaml`），可采用本地 G.4 闭合对象根，也可采用恰好只有一个 `$ref` 的 OAS3 根引用别名，精确指向已 pin Source Bundle 的原版 `components/schemas`。纯 `$ref` 别名不得添加 G.4 兄弟字段或强制 `additionalProperties: false`；只有本地 G.4 根 / 节点按 G.4 校验，外部目标及可达闭包按 OAS 3.0 dialect 保留 `nullable`、`oneOf`、`anyOf`、`allOf`、`pattern`、`additionalProperties`、`format` 等语义，不做 Adapter / Projection。只允许 pin 后的 Schema Component，不允许任意 URL、dynamic latest、Path Item / Operation / RequestBody / Response 或 Bundle 外文件。Compiler / Host 不支持可达语义时必须 fail-closed，不得静默忽略或产生部分 Artifact。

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
| DS-3GPP-01 | 固定 Original 与 CA-derived 两个 package 的 base commit / 四 TS 版本矩阵 / 四文件 Git blob / Create、Modify、Release roots / 每根与并集闭包；跨 commit 混源失败 | PASS（ca-schemas CI #46570364277：两包 Source Lock / Git Blob / selected closure） |
| DS-3GPP-02 | Original 与 CA-derived Source Bundle 分别 byte-for-byte；Original 不应用 overlay，derived 只应用 Lock 声明的 RATTYPE-001 overlay；不增加 3GPP Source Lock per-file digest / package hash | PASS（原始 / 派生 bytes、Git Blob、deterministic archive tests；正式 Release 仍未发布） |
| DS-3GPP-03 | Create / Modify 的 N1、N2、N2 Ext1 与 Release 的 N2 Content-ID 分别匹配 operation 声明的 slot；JSON-only 无法命中的 Content-ID、引用目标缺失、重复 ID、错槽、媒体类型不符均失败；未被 JSON 引用的 part 不得交给 Codec | Plugin / Compiler 未验收，NOT_RUN |
| DS-3GPP-04 | Skill G.4 根直接引用 pin 后 OAS3 Schema Component；保留 anyOf / oneOf / allOf / nullable / pattern / additionalProperties / format；未选定 refs 不 eager resolve | Compiler Schema / Golden 未冻结，BLOCKED |
| DS-3GPP-05 | Create T1 不要求 NAS-only 字段；T2 Codec Result 显式 SourcePath；SBI/N1 冲突在 mutation 前失败 | 作者源 / Provider Create Profile 未发布，BLOCKED |
| DS-3GPP-06 | 0xD1 / 0xC1 / 0xC9 / N2 独立资格化；截断 / 错 Profile / 0xD4 误作新候选失败 | Provider 未发布，BLOCKED |
| DS-3GPP-07 | 0xD4 / N2 completion 只续跑原 Run；原 bytes 保留；Codec Result 不作 Commit Proof | 联合实测 NOT_RUN |
| DS-3GPP-08 | 分别固定 Original package `3gpp.5gc.sm-lifecycle.r19@0.1.0` / snapshot `3gpp-r19-sm-lifecycle-original-20261201` 与 CA-derived package `ca.3gpp.5gc.sm-lifecycle.r19@0.1.0` / snapshot `ca-r19-sm-lifecycle-20261201`；记录 base repo / exact commit、公开 byte-equivalent mirror、四文件 Git Blob / byte length 与 overlay；`official_upstream_claim=false`；不增加 SHA-256 / package digest | PASS（ca-schemas CI #46570364277；两个 package provenance Lock） |
| DS-3GPP-09 | Original 只发布 Source Lock 锁定的原始 `standard/` bytes；derived 只应用 Lock 声明的 RATTYPE-001 overlay；`patched/` / `modified/` 不进入任何消费者包；Publisher 不再修改已锁定 bytes；Runtime parity 由 SR-010 AC-010-11 负责 | PASS（四个 package candidate archive / deterministic ZIP tests；Runtime parity 仍 NOT_RUN） |
| DS-3GPP-10 | Source Lock / Consumer diagnostics 登记 CR-0722 Rev.1 与 ETSI V19.7/V19.8 的 RatType 结构；CA-derived CommonData blob `0b089fa6acfccc3ad130d0b80cfc1497b1e5242a` 必须含 `HSPA_EVOLUTION` 字符串 enum 与独立开放 string 分支；Original V19.6.0 base defect 保留；禁止 `patched/` / `modified/` 或隐式修补 | PASS（ca-schemas CI RATTYPE shape tests）；OAS3 Link/Validate 与产品 Build/Verify 仍 NOT_RUN |
| DS-3GPP-11 | Original / CA-derived Source Bundle、MAS Owner Contract Bundle、CA 3GPP Capability Inventory 使用独立 Package ID / version / Lock schema；MAS 22/22 public Capability/Callable、1 internal-only、7 not-published；TS 29.502 Inventory 16/16、8 implemented / 8 NO_IMPLEMENTATION，非可执行 | PASS（ca-schemas CI #46570364277）；Runtime / Studio 浏览与调用验收 NOT_RUN |

SR-031、SR-033、SR-025、SR-010、SR-013、SR-026、SR-027 各自独立验收；任何一层 PASS 不自动升级下一层或系统 E2E。3GPP Operation Capability Inventory 只做目录发现和实现状态展示，不直接调用；无 Codec 的 Skill 不因 Source Bundle / Codec 缺失被阻塞。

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
| 2026-11-30 | 0.3.6 | GPT-6.2（ChatGPT） | §2、§4、§7 | 将首批 profile 扩展为 Create / Modify / Release 三个 requestBody roots，静态锁定 4 文件 / 119 Component 并集；明确 V19.7 partial lock、OpenAMSM archive provenance 与 standard/modified codegen 边界 | 让 Source Bundle 覆盖完整 5GC 生命周期请求面，并避免误把最新标准、OpenAMSM archive 或 C codegen 产物误标为 ETSI exact source / 原始 Schema 语义 | Issue #47；SR-031；SR-010/013/016/027；F09 |
| 2026-11-30 | 0.3.7 | GPT-6.2（ChatGPT） | §2、§4、DS-3GPP-09、修订记录 | 明确 `standard/` 是 Compiler / Studio Source Bundle 唯一输入；记录 `patched/` / `modified/` 代码生成语义变换及 25/22/8 Component block 差异，新增 Runtime parity 验收 | 分离原始 OAS3 契约与 OpenAMSM C codegen 适配，避免错误宣称运行时完整语义一致 | Issue #47；SR-031；SR-010/013/016；F09 |
| 2026-11-30 | 0.3.8 | GPT-6.2（ChatGPT） | §2、§4、DS-3GPP-08/09/10、修订记录 | 明确 env-openamsm 仓库身份与当前 main；依据 TS 29.502 §6.1.2.4 固定 multipart JSON root / Content-ID 规范；统一 requestSchema 双根 dialect；登记 ETSI TS 29.571 V19.6.0 `RatType` 上游来源异常 RATTYPE-001，并将 Runtime parity 责任归 SR-010 | 消除 source pin 命名歧义、multipart jsonData 必需性与 G.4-only 入口冲突，同时保持原始 3GPP bytes 不可修补 | Issue #47；PR #175；SR-010/013/016/027/031；F09 |
| 2026-11-30 | 0.3.9 | GPT-6.2（ChatGPT） | §2、DS-3GPP-10、修订记录 | 明确 RATTYPE-001 在 YAML 中解析为非法 OAS3 `anyOf` scalar；当前 Create / Modify 两个完整闭包均含 RatType，因此根级 Schema Link/Validate/Build/Verify 与依赖 Bundle roots 必须 BLOCKED，source publication 与 consumer qualification 分离 | 避免将无效可达 Schema 降格为单字段 warning，或把原件 byte-preserving 发布误报为消费者可用 | Issue #47；PR #175；SR-010/013/027/031；F08/F09/SR-016 |
| 2026-11-30 | 0.3.10 | GPT-6.2（ChatGPT） | §4、修订记录 | 按 TS 29.502 §6.1.2.4 与 `n2SmInfoExt1` 条件语义固定 N11 的四种合法 binary slot 集合；N2Ext1 必须伴随基础 N2，Release 仅 N2 | 防止 multipart 仅按 1～2 个 part 计数而接受语义错误的 slot 组合 | Issue #47；PR #175；SR-010/031；F08/F09/SR-016 |
| 2026-11-30 | 0.3.11 | GPT-6.2（ChatGPT） | §2、DS-3GPP-08/10、修订记录 | 根据 3GPP CR #0722 Rev.1 / ETSI V19.7.0 修订 RATTYPE-001 的上游状态；将当前 V19.6.0 pin 保持 BLOCKED，明确新 OpenAMSM V19.7+ snapshot 与完整闭包为唯一标准源升级路径 | 避免把已修正标准版本与尚未升级的 Source Bundle 混为一谈，维持原始 OAS3 bytes 不可修补 | Issue #47；env-openamsm#34；PR #175；SR-010/013/016/027/031；F08/F09 |
| 2026-11-30 | 0.3.12 | ChatGPT | RATTYPE-001 解析勘误、来源资格门禁与修订记录 | 更正旧版“anyOf 非法 scalar”误判：旧源实为 enum 内映射值加缺失第二个可扩展 string 分支；维持 Create/Modify 来源语义 BLOCKED，Release 独立，真实 V19.7+ 来源新 pin 后才可资格化 | 明确 YAML/OAS3 结构可通过不等于原版 3GPP 语义合格，避免使用错误错误码或错误的放行逻辑 | Issue #47；env-openamsm#34/#35；PR #175 |
| 2026-11-30 | 0.3.13 | ChatGPT | RATTYPE-001 现行正文勘误 | 将旧 V19.6.0 source bytes 的“合并 scalar”措辞进一步精确为 enum 映射值加缺失的可扩展 string 分支，不改变根级语义门禁 | 避免当前权威正文残留与 PyYAML 解析不符的术语 | Issue #47；PR #175；env-openamsm#34/#35 |

| 2026-11-30 | 0.3.14 | ChatGPT | OAS3 递归 $ref 来源边界及修订记录 | 纠正全部循环引用一律非法的误判：容许有实际 Schema 结构的对象/数组递归、拒绝无结构纯 $ref 别名环；保持 OAS3 正式 Link/Validate 与静态扫描分离 | 防止未来 V19.7+ 新源被误阻断，旧源 RATTYPE-001 与产品 NOT_RUN 状态不变 | Issue #47；PR #175；env-openamsm#34/#35 |
| 2026-12-01 | 0.3.15 | GPT-6.2（ChatGPT） | §1/§2、DS-3GPP-08/09/10、修订记录 | 将项目 Schema 来源改为 CA-maintained derived bundle；明确 base provenance 与 RatType overlay、官方来源声明边界及测试/产品验收状态 | 由 CA 承担项目上游维护责任，不再等待 OpenAMSM 更新，同时保留原始快照和来源可追溯性 | env-openamsm#34/#37；Next PR #175；SR-010/013/016/027/031
| 2026-12-01 | 0.3.17 | GPT-6.2（ChatGPT） | §1～3、§7、DS-3GPP-01/02/08～11、修订记录 | 同步 Original / CA-derived 双 Source Bundle 与独立 MAS Owner Contract / 3GPP Capability Inventory；修正 source commit、provenance 与 Lock 不含 SHA-256 的约束；回填最新四包 CI 静态 PASS | 避免将 CA overlay 冒充原件、将 MAS Contract / Operation Inventory 混成可执行 Capability，或把静态 PASS 误报为产品 PASS | ca-schemas PR #2；CI #46570364277；SR-025/031/033/010/013/016；Issue #177 |
