# SR-031：CA Schemas Registry 中的 3GPP OpenAPI Bundle 发布

> 文档类型：软件需求（SR）
> SR 版本：0.3.14
> 创建日期：2026-11-27
> 修订日期：2026-12-01
> 状态：DRAFT / REVIEW_REQUESTED；3GPP Original、CA-derived、MAS Owner Contract、3GPP Capability Inventory 四类 package 已分开登记；ca-schemas PR #2 CI #46570364277 PASS；AC-031-05/07 消费端交接与正式 Release 未完成；OAS3 dialect Link/Validate、Compiler、Studio、Runtime parity 与产品验收仍 NOT_RUN
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：修改原版 YAML、改写 3GPP 标准、伪造 NAS/NGAP YAML、实现消费端、全量协议资格、旧版兼容
> 上游：[IR-009](../IR/IR%20总登记册.md#ir-009)、[Issue #47](https://github.com/odango-chan/ca-agent-next/issues/47)
> 实施仓：ca-schemas（Schema Registry / Package Publisher）；ca-skills 仅负责 Skill Bundle 组装与依赖快照；消费端归 SR-010 / SR-013
> 权威设计：[EC01.3GPP](../设计说明书/EC01-3GPP公共Schema/3GPP公共Schema发布与Skill分阶段消费设计说明书.md)

> **CA Schemas publication-family boundary (2026-12-01):** `3gpp.5gc.sm-lifecycle.r19@0.1.0` is the pinned `standard/` source bundle with no overlay; `ca.3gpp.5gc.sm-lifecycle.r19@0.1.0` is the separate CA-derived RATTYPE-001 bundle. `openamsm.mas.owner-contracts@1.6.0` is a distinct MAS Owner Contract Bundle, not a Compiler Interface Package. `ca.3gpp.nsmf-pdusession.capabilities.r19@0.1.0` is a CA-owned, non-executable operation inventory, not a 3GPP-defined or CA-SL CapabilityContracts document. OpenAMSM `patched/` / `modified/` remains a separate code-generation pipeline and is excluded from these consumer packages. All four candidates are in [ca-schemas PR #2](https://github.com/odango-chan/ca-schemas/pull/2); [CI #46570364277](https://github.com/odango-chan/ca-schemas/actions/runs/46570364277) passed tests, Lock / Git Blob checks, four candidate archives and Portal build. Public Git files are readable, but formal Releases remain disabled pending redistribution-rights review and product qualification. `ca-agent-next` remains the design / consumer-contract authority.


## 0. 唯一裁决与范围

**SR-031 负责确定性发布项目固定的 CA-maintained OpenAPI 3.0 Source Bundle。它不是 Schema-only Interface Package Publisher，也不是 Adapter / Projection 生成器。** 发布权威是精确 pin 的 CA bundle Source Lock；Lock 必须区分 OpenAMSM base snapshot 与明确声明的 CA overlay。Publisher 对已锁定 bundle bytes 原样发布，不得在发布时再修改；不得因 G.4 限制生成 Adapter。

- Publisher：从固定 CA bundle repository / exact commit / Source Lock 选择 `standard/` 文件及其可达 `$ref` 闭包；Source Lock 追溯 OpenAMSM base snapshot 和显式 overlay，保持仓内相对路径并提供 byte-compare 证据。
- Plugin / SR-010：原生解析 SBI operation、requestBody、multipart、JSON / binary parts、media type、Content-ID；不完整解码 NAS/NGAP。
- Compiler / SR-013：Skill-owned `requestSchema` 入口可为本地 G.4 根，或恰好只有一个 `$ref` 的 OAS3 根引用别名；精确引用 pin 后 Source Bundle 的 `components/schemas`，外部目标按 OAS 3.0 Schema Object dialect 解析。
- Provider / SR-026：独立发布 NAS/NGAP Decoder Result Schema 与 READ Capability；SBI `format: binary` 不是解码结果契约。

Source Bundle 不是 Interface Package，不导出 Capability / Callable，不产生 Capability Scope。SR-030 Host Context Schema-only Package 仍只经 `Contract.contexts` 使用。当前不设计 Adapter；若未来有可复现的 OAS 3.0 语义阻断，另开 Issue 并以证据评审最小方案。

## 1. 已核实的 OpenAMSM 来源样本

截至 2026-12-01，CA Source Bundle v1 的 base snapshot 固定为 `odango-chan/env-openamsm@989e064cc02d4851d1e334a226bbcfd37524d5a3`，并记录公开 byte-equivalent 基线 `open5gs/open5gs@0c6be246f061613982519f19c07f4146d4eb3044`。四份 base 文件的 Git Blob 已逐一对照；三份 API 文件保持 base blob，CommonData 使用单独记录的 CA overlay。env-openamsm commit 是 CA 工作仓快照身份，不冒充未经核验的 OpenAMSM 官方 commit。

| 文件 | 3GPP 标准版本 | OpenAPI / 源版本 | Git blob |
|---|---|---|---|
| `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29502_Nsmf_PDUSession.yaml` | TS 29.502 V19.5.0 | OpenAPI 3.0.0；`info.version: 1.4.0` | `3572be0315a782691ce8b5546b7bc1d5b22fcd64` |
| `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29571_CommonData.yaml` | TS 29.571 V19.6.0 | OpenAPI 3.0.0；`info.version: 1.6.1` | `e09e9bb4aef0cf24aee008da06b1ef0023475efb` |
| `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29510_Nnrf_NFManagement.yaml` | TS 29.510 V19.6.0 | OpenAPI 3.0.0；`info.version: 1.4.1` | `59d115ee6c7f4854aa123ad0c4ff7112fa879d73` |
| `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29518_Namf_Communication.yaml` | TS 29.518 V19.6.0 | OpenAPI 3.0.0；`info.version: 1.4.1` | `b695453dad07d1dd7b0d9a5ee28a80a71fee805d` |

**首批完整生命周期版本选择（Registry candidates）：**采用当前 OpenAMSM R19 固定源快照中的分 TS 版本矩阵：TS 29.502 V19.5.0、TS 29.571 V19.6.0、TS 29.510 V19.6.0、TS 29.518 V19.6.0。原始包 `3gpp.5gc.sm-lifecycle.r19@0.1.0` 的 Source Lock 明确 `overlay.kind: none`；CA 修订包 `ca.3gpp.5gc.sm-lifecycle.r19@0.1.0` 使用独立 ID / snapshot 并显式应用 RATTYPE-001。两者都追溯 `env-openamsm@989e064cc02d4851d1e334a226bbcfd37524d5a3`，且 `official_upstream_claim=false`：这是 OpenAMSM 固定归档中的 `standard/` 原件快照，不宣称来自 3GPP 官方文件发布仓。
**V19.7.0 / V19.8.0 的采用条件：**本轮同时发布原始包和 CA 派生包。需要使用 RATTYPE-001 修正的 Compiler / Studio 消费端应选择 `ca.3gpp.5gc.sm-lifecycle.r19@0.1.0`；`3gpp.5gc.sm-lifecycle.r19@0.1.0` 保留原始 V19.6.0 CommonData 与已知 RATTYPE-001 缺陷，供来源审计和对照，不得误认为已修复。CA 派生包只对 TS 29.571 V19.6.0 CommonData 的 RatType 应用明确 overlay；其余三份 API YAML 保持 base bytes。Source Lock 记录 base / derived Git Blob、byte length 和 overlay；不增加逐文件 SHA-256、package digest 或签名。
**来源身份限制：**当前 OpenAMSM 文件是 `env-openamsm` 所固定的用户归档快照（导入提交 `77c0a2f8511c3498d1270f059881b3cf0f7f5eeb`；`upstream.lock.yaml` 记录 archive ZIP SHA-256 和 11,904 文件 tree 摘要）。ZIP 注释中的上游 commit `c27e1761...` 未独立核实。另，OpenAMSM `standard/TS29502_Nsmf_PDUSession.yaml` 的 UTF-8 字节长度为 203,425，而 ca-skills ETSI V19.5.0 官方 companion lock 记录的提取文件为 209,138 字节，故两者不是同一字节文件。**本 SR 只能把它标识为 OpenAMSM pinned source snapshot，不得宣称已与 ETSI companion YAML byte-identical。**发布时仍逐字节保留 OpenAMSM 源文件；若未来要求 ETSI exact-source 认证，必须另做来源核验及 OpenAMSM 运行兼容验证，不能静默替换。

**Create / Modify / Release 三个 requestBody 根（本轮静态引用闭包）：**

| 生命周期 | HTTP / Path | operationId | requestBody | JSON Schema 根 | multipart binary slots | 可达闭包 |
|---|---|---|---|---|---|---|
| Create | `POST /sm-contexts` | `PostSmContexts` | required；`multipart/related` | `SmContextCreateData` | N1、N2、N2 Ext1 | 4 文件 / 102 Components |
| Modify | `POST /sm-contexts/{smContextRef}/modify` | `UpdateSmContext` | required；`application/json` 或 `multipart/related` | `SmContextUpdateData` | N1、N2、N2 Ext1 | 3 文件 / 97 Components |
| Release | `POST /sm-contexts/{smContextRef}/release` | `ReleaseSmContext` | optional；`application/json` 或 `multipart/related` | `SmContextReleaseData` | N2 | 2 文件 / 49 Components |

三个根的去重并集为 **4 份 YAML / 119 个唯一可达 Schema Component**。这是三个 request Schema roots 的 `$ref` 闭包，不包含 Response、Callback 或全部 472 份 YAML；后续若消费 Response / Callback，必须作为新选定根单独登记。

**OpenAMSM Runtime codegen 边界：**OpenAMSM README 的实际流程是 `standard/` 原始来源 → `patched/`（手工代码生成补丁）→ `transform.py` → `modified/` → OpenAPI Generator C model。`transform.py` 为适配 C generator 会注释掉部分 `allOf` pattern / `oneOf` required 约束，并将可扩展 `anyOf` / `oneOf` 枚举压平为固定枚举。三个选定闭包中，`modified/` 相对 `standard/` 分别有 25 / 22 / 8 个 Schema Component block 存在文本差异；这不是运行时语义等价证明。**Source Bundle 只能发布 `standard/`，不得把 `patched/` 或 `modified/` 当作 Compiler / Studio Schema。Publisher 只负责原始源选择与不可变发布；OpenAMSM Runtime 与原始 OAS3 的语义 parity 由 SR-010 AC-010-11 负责验收，不由 Publisher 自证。**

**RATTYPE-001 上游正式处置（2026-12-01）：**CR #0722 Rev.1（C4-262281 / CP-261046）与 ETSI V19.7.0 / V19.8.0 Annex A.2 确认修正后的 RatType 结构：字符串 enum 含 `HSPA_EVOLUTION`，第二个 `anyOf` 分支为独立开放 `type: string`。原始包 `3gpp.5gc.sm-lifecycle.r19@0.1.0` 保留原始 CommonData blob `e09e9bb4aef0cf24aee008da06b1ef0023475efb`，不做 overlay；CA 派生包 `ca.3gpp.5gc.sm-lifecycle.r19@0.1.0` 在独立 Source Lock 中记录 RATTYPE-001 overlay，derived blob 为 `0b089fa6acfccc3ad130d0b80cfc1497b1e5242a`。两包的 3GPP API base bytes 与 pinned public byte-equivalent snapshot 一致；CA 派生包明确 `official_upstream_claim=false`。ca-schemas CI 已通过 derived RatType shape 与三个生命周期静态闭包测试；这不等于完整 OAS3 dialect Link/Validate 或产品资格。

NAS / NGAP 是 Codec 源证据，不是本 SR 的 OpenAPI 发布对象：NAS TS 24.501 R19.6.2 DOCX `upstream/openamsm/lib/nas/5gs/support/r19.6.2/24501-j62-ch8-ch9.docx`，blob `82dcc4c97436ec85c3da14bb35f022385c9484b6`；NGAP TS 38.413 R19.2.0 ASN.1 `upstream/openamsm/lib/asn1c/support/ngap-r19.2.0/38413-j20.asn`，blob `3fa6da460a85bb2054316afec3da37d2b7043fe0`。不得伪造 NAS / NGAP 官方 YAML。

## 2. Source Lock 与复制规则

Source Lock 必须固定 CA Source Bundle ID / SemVer / snapshot ID、CA base repository / exact commit、公开 byte-equivalent base snapshot、源码根（当前为 `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/`）、标准版本证据、OpenAPI `openapi` / `info.version`、全部选定 HTTP method / path / operationId、每个 `requestBody` surface / media type / JSON Schema Component root / multipart slot，以及各根闭包与并集闭包、每个文件的原始相对路径 / Git blob ID / byte length、Schema Component JSON Pointer 与该选定根的本地及跨文件 `$ref` 闭包。只使用 Git 原生 commit / blob 作为来源定位，不增加 per-file SHA-256 / digest、package hash、签名或 Trust Registry；Publisher 通过直接 byte-for-byte 比较验证原件。一个 Release 只对应一个 OpenAMSM snapshot，不得跨 commit 混源。

- 二进制复制；禁止 YAML load/dump、格式化、重序列化、key 重排、编码 / 换行转换、注释修改或生成“等价 YAML”。
- 原文件名、目录、相对 `$ref` 保持原样；外围 manifest / Source Lock 放在原件树外。
- 对固定 commit 对应的源文件与发行文件直接 byte-for-byte 比较；单字节、空格、注释、BOM、CRLF/LF 变化都失败。Git blob ID 只作上游来源定位，不作为新增哈希校验机制。
- 不能以解析后的 JSON/YAML 相等证明原件不变；不能重写 `$ref` 使引用看似可用。
- OpenAMSM 升级时发布新 snapshot，不覆盖旧版本，不使用动态 latest。
- 每个选定根必须明确到消费 surface，而不是只写 operation 名。当前 Plugin ingress 选定根是 `PostSmContexts.requestBody`，其 multipart `jsonData` schema 指向 `SmContextCreateData`；Compiler 选定根是精确 `components/schemas` pointer。
- Publisher 保留完整原始根 YAML 文件，但依赖闭包只收集选定根可达的 refs。消费端必须先解析根文档，再 lazy resolve 选定根；不得全文件 eager resolve。未选定 operation 的外部 refs 可以不在本 Bundle；选定闭包内缺文件 / 错 pointer / 循环 / 规范化后逃出 Source Root 必须失败。`../` 在规范化后仍位于 Source Root 内时允许。

## 2.1 CA Schemas Registry 的分族发布（ca-schemas PR #2）

ca-schemas 不再把原始 3GPP bytes、CA 修订和 MAS Owner 契约放在同一个 package。当前固定的四个候选如下：

| Package ID / Version | Package kind | Source Lock | 内容 / 资格 |
|---|---|---|---|
| `3gpp.5gc.sm-lifecycle.r19@0.1.0` | `openapi-bundle` | Source Bundle v1；`overlay.kind: none` | OpenAMSM pinned `standard/` 原始 bytes；TS 29.502 V19.5.0、TS 29.571 / 29.510 / 29.518 V19.6.0；保留 RATTYPE-001 已知缺陷 |
| `ca.3gpp.5gc.sm-lifecycle.r19@0.1.0` | `openapi-bundle` | Source Bundle v1；`overlay.kind: applied` | 同一 base snapshot + 显式 RATTYPE-001 overlay；供需要修正 RatType 的消费端选择 |
| `openamsm.mas.owner-contracts@1.6.0` | `owner-contract-bundle` | Package Artifact Lock v1 | MAS Owner 的 22 public Capability / 22 Callable、ToolCatalog、Evidence Guarantees、Receipt / Proof 与 JSON Schemas；OpenAMSM product version 2.8.0 |
| `ca.3gpp.nsmf-pdusession.capabilities.r19@0.1.0` | `capability-inventory` | Package Artifact Lock v1 | CA-owned TS 29.502 operation inventory：16 项，OpenAMSM 2.8.0 静态盘点 8 implemented / 8 `[NO_IMPLEMENTATION]`；非可执行 |

**OpenAPI Source Bundle v1** 的消费 ZIP 只包含 package-specific `source.lock.yaml` 与 Registry Manifest 声明的原始 `standard/` 文件；不包含 Registry `manifest.yaml`，不生成 Compiler Interface Package Manifest。Source Lock 固定 bundle ID / SemVer / snapshot、base repository / commit、Git Blob / byte length、operation roots、selected closure 和 overlay。原始包的 Lock 允许 `overlay.kind: none`，派生包必须明确 `overlay.kind: applied`。

**MAS Owner Contract Bundle** 与 **Capability Inventory** 不复用 OpenAPI Source Lock v1；它们使用独立 `package-artifact-lock-v1`，记录 package identity、Owner / CA source provenance、文件 Git Blob / byte length。MAS Owner package 中的 SHA-256 artifact digests 是 Owner v1.6.0 原始 publication manifest 的既有内容；不将其扩展为 3GPP Source Lock 的额外摘要机制。

OpenAMSM 的 `patched/` / `modified/` 属于 C codegen pipeline，不属于 3GPP Original、CA-derived Source Bundle 或 MAS Owner Contract Package。若未来有 codegen profile 消费者，另建独立 package，不能混装。

ca-schemas PR #2 的 [CI #46570364277](https://github.com/odango-chan/ca-schemas/actions/runs/46570364277) 已通过单元测试、Registry / Catalog / Lock / Git Blob 校验、四种 candidate archive 构建和 Portal build。PR 仍为 Draft；四个 package 均为 candidate，尚未合并或正式 Release。MAS redistribution rights 仍为 review-required。

**Capability 边界：**3GPP TS 29.502 不定义 CA-SL Capability。16 项 operation inventory 由 SR-033 负责；它不是 MAS `CapabilityContracts`，也不导出 Callable。CA-SL 1.6.0 的 Capability ↔ Callable 双向一对一规则不变。完整实现状态和 NO_IMPLEMENTATION 规则见 [SR-033](SR-033-3GPP-API-Capability-Inventory与OpenAMSM实现覆盖.md)。

**消费边界：**Source Bundle v1 不是 SR-030 Interface Package。Studio 必须走独立只读 Source Bundle import / Project Lock 路径；Compiler 必须在正式 BuildRequest / DependencyInspection `/2` 契约中 pin exact bundle identity 并离线消费。MAS Owner Contract Bundle 不是 Compiler Interface Package；Compiler Schema-only Interface Package 仍须由 SR-030 在 Compiler Owner 正式 Package Schema / Golden 发布后实现。OAS3 dialect Link/Validate、Compiler、Studio、Runtime 产品验收仍 NOT_RUN。

## 3. 原生 OAS 3.0 消费契约

当前选定的是 TS 29.502 三个生命周期 operation 的 `requestBody`，而不是只覆盖 Create：`PostSmContexts` → `SmContextCreateData`、`UpdateSmContext` → `SmContextUpdateData`、`ReleaseSmContext` → `SmContextReleaseData`。各 operation 的 HTTP method/path、requestBody required、media type、JSON root 和 multipart slots 见 §1 的生命周期矩阵。对 `application/json`，直接使用对应 Schema root；对 `multipart/related`，`jsonData` 引用相同 root，binary part 仍是独立 Artifact slot。

Create 与 Modify 的 multipart slots 为 `binaryDataN1SmMessage`（`application/vnd.3gpp.5gnas`）、`binaryDataN2SmInformation` 和 `binaryDataN2SmInformationExt1`（均为 `application/vnd.3gpp.ngap`）；Release 只有 `binaryDataN2SmInformation`。`SmContextCreateData` / `SmContextUpdateData` 的 `n1SmMsg`、`n2SmInfo`、`n2SmInfoExt1` 以及 `SmContextReleaseData` 的 `n2SmInfo` 均引用 CommonData `RefToBinaryData`。其 `contentId` 必须精确关联到该 operation 实际声明的 binary slot；Release 不得凭 Create / Modify 的规则接受 N1 或 N2 Ext1。

对 Create / Modify，Plugin 分别验证 `n1SmMsg.contentId` ↔ `binaryDataN1SmMessage`、`n2SmInfo.contentId` ↔ `binaryDataN2SmInformation`、`n2SmInfoExt1.contentId` ↔ `binaryDataN2SmInformationExt1`；对 Release 只验证 `n2SmInfo.contentId` ↔ `binaryDataN2SmInformation`。每个出现的引用必须唯一命中对应 slot；Content-ID 不得在 parts 间重复；引用目标缺失、错槽或媒体类型不符均拒绝。JSON-only 请求没有 binary parts，若 JSON 声明了 Content-ID 引用却没有对应 multipart part，必须拒绝。未被 JSON 引用的 part 不得交给 Codec；额外或未引用 part 的拒绝 / 忽略由选定 ingress profile 明确规定，不从 Schema 隐含推断。

Plugin 必须按原版 OAS 3.0 解释三个选定 operation 的 `requestBody` / `content` / multipart encoding / part Schema / media type / Content-ID，不得手写第二套 SBI Schema，也不得把 binary slot 当作已解码 NAS/NGAP 字段。仅 lazy resolve 三个 requestBody 根的可达 refs；Response、Callback 和未选定 operation 不进入本轮闭包，不全局 eager resolve。

Skill-owned `requestSchema` 入口路径始终位于当前 Skill Package 的 `schemas/*.schema.yaml`。入口有两种合法形式：本地 G.4 闭合对象根（本地节点按 G.4 校验，可引用已 pin 的外部组件）；或内容恰好只有一个 `$ref` 的 OAS3 根引用别名，精确指向已 pin Source Bundle 的原版 OAS 3.0 `components/schemas`。纯 `$ref` 别名不得添加兄弟 Schema 关键字或 G.4 wrapper / `additionalProperties: false`；其目标及可达外部闭包按 OAS 3.0 Schema Object dialect 原样处理，保留 `nullable` / 组合 Schema / `format` 等，不做 Adapter / Projection。只允许精确 Schema Component；禁止任意 URL、动态 latest、Path Item / Operation / RequestBody / Response 或 Bundle 外文件。实际 dependency alias / path / pointer wire 表示由 ca-skills / Compiler Owner 在正式 1.6.0 Schema / Golden 冻结，本 SR 不伪造 DTO。

若 Compiler / Runtime 不支持可达闭包中的 OAS 3.0 语义，必须 fail-closed 并阻止 Build / Verify；不得静默丢关键字或生成部分 Artifact。此能力归 SR-013 / EC02，不归 Publisher。

## 4. AC 逐项验收

| AC | 正反向断言 | 当前门槛 |
|---|---|---|
| AC-031-01 | 固定 original 与 CA-derived 两个 package 的 base commit、四 TS 版本矩阵、四文件 Git blob、Create / Modify / Release roots、每根闭包计数及 4 文件 / 119 Component 并集；跨 commit / 缺 ref 失败 | PASS（ca-schemas CI #46570364277：原始包 overlay none、派生包 overlay applied，双 package Lock / blob / closure 校验） |
| AC-031-02 | original package 与 derived package 的源文件 / 消费 ZIP 分别 byte-for-byte；原始包不得应用 overlay，派生包只应用 Lock 声明的 RATTYPE-001 overlay；不新增 3GPP Source Lock digest | PASS（Git Blob / byte length + deterministic archive tests） |
| AC-031-03 | 分别验证 Create 102、Modify 97、Release 49 个可达 Component 与 119 个去重并集；选定 refs 缺文件、错 pointer、循环、规范化后逃出 Source Root 失败；未选定 refs 不触发 eager resolve | PASS（ca-schemas CI：两包三根 selected-root static audit） |
| AC-031-04 | 不经 load/dump / format / generator / normalization；Registry manifest 在原件树外且不进入任一消费者 ZIP | PASS（原始包 / 派生包 deterministic builder tests；MAS / Inventory 使用各自 Lock） |
| AC-031-05 | 向 SR-010 / SR-013 提供三 operation 的原始 OAS3 requestBody、JSON roots、media type、四文件 / 119 Component 并集及 Create/Modify/Release 各自 Content-ID slot fixtures；不声称 Publisher 已完成消费端解析 | Consumer handoff，NOT_RUN |
| AC-031-06 | NAS / NGAP 不因 SBI binary parts 自动生成 Schema；DOCX / ASN.1 仅为 Codec 源证据 | Source inventory，NOT_RUN |
| AC-031-07 | source snapshot 升级发布新不可变 Bundle；旧版不覆盖；混源 / latest / byte mismatch 失败 | Release identity，NOT_RUN |
| AC-031-08 | CA-derived Source Bundle identity 固定为 `ca.3gpp.5gc.sm-lifecycle.r19@0.1.0` / snapshot `ca-r19-sm-lifecycle-20261201`；base commit、三份 byte-identical API blobs、CommonData RATTYPE-001 derived blob、byte length、ETSI V19.7/V19.8 normative basis 均由 Source Lock v1 记录；`official_upstream_claim=false` | PASS（ca-schemas CI #46570364277） |
| AC-031-09 | Publisher 只输出 package 锁定的 `standard/` bytes；original package `overlay.kind:none`，derived package 只应用 Source Lock 声明的 RATTYPE-001 overlay；不使用 `patched/` / `modified/`，不做隐式修补 | PASS（四个 package archive 构建与 ZIP boundary tests） |
| AC-031-10 | Source Lock 机器可读登记 CR-0722 Rev.1 与 ETSI V19.7/V19.8 RatType 形状；CommonData derived blob 必须包含 `HSPA_EVOLUTION` 字符串 enum 和独立开放 string 分支，Create/Modify/Release 闭包为 102/97/49 Components、并集 119 | PASS（ca-schemas CI RATTYPE-001 tests）；OAS3 dialect Link/Validate 与消费者验收仍独立 NOT_RUN |
| AC-031-11 | 原始 3GPP package `3gpp.5gc.sm-lifecycle.r19@0.1.0` 的 Source Lock 必须声明 `overlay.kind:none`，四文件 Git Blob 与 pinned base 一致；原始 RATTYPE-001 问题保留并明确记录 | PASS（ca-schemas CI #46570364277；Original Source Bundle tests） |
| AC-031-12 | 3GPP Original、CA-derived Source Bundle、MAS Owner Contract、CA 3GPP Capability Inventory 分别使用独立 Package ID / version / Lock schema / provenance；MAS 22/22、1 internal-only、7 not-published；Capability Inventory 16/16、8/8，非可执行 | PASS（ca-schemas CI #46570364277；SR-025 / SR-033） |

ca-schemas 已建立 OpenAPI Source Bundle v1、MAS Owner Contract Bundle、Capability Inventory 三种不同制品及独立 Lock。Compiler BuildRequest / DependencyInspection 的 dependency wire、OAS3 dialect Resolver 与 Golden 仍由 Compiler Owner 正式冻结；不得将 Source Lock 或 Package Artifact Lock 字段直接复制成 Compiler DTO，也不得把 Registry manifest / MAS Owner manifest 当作 Compiler Manifest。后续实施 Issue 必须绑定 ca-schemas exact PR Head、所选 package ID/version/snapshot、Compiler formal DTO SHA、Studio Project Lock schema 和实际消费测试。

## 5. 责任与状态

- SR-010 / Plugin：原生 OAS3 Create / Modify / Release requestBody ingress、按 operation 校验 multipart / Content-ID、原始 N1/N2 staging；不完整解码。
- SR-013 / Compiler：Skill-owned G.4 根对 pin 后 OAS3 Schema Component 的跨 dialect 引用、类型检查、运行期快照与 fail-closed。
- SR-026 / Provider：NAS/NGAP Codec READ、唯一 Callable、Decoder Result Schema 和消息 Profile。
- SR-027 / Bundle：固定实际使用的 Source Bundle、Compiler / Provider / Owner / Host snapshots；无关 Echo 不强制下载。
- F09 / Studio：原版 YAML 只读展示和来源导航，不允许 AI Change Set 修改原件。

SR-031 主状态保持 DRAFT；本设计可独立评审，但 Publisher、Compiler Resolver、Plugin ingress、Provider Codec、1.6.0 Bundle 产品 AC 均 NOT_RUN / BLOCKED。原版代发布成功不等于 Compiler / Codec / 系统 E2E PASS。

## 修订记录

| 日期 | 版本 | 修订者/模型 | 章节 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|---|---|
| 2026-11-27 | 0.1.0 | ChatGPT / GPT-6 | 全文 | 建立 3GPP 公共 Schema、T0～T4 与 Source/Codec/Compiler 分层候选 | 修正 Create 选择前解码循环 | IR-009；Issue #47 |
| 2026-11-27 | 0.2.0 | ChatGPT / GPT-6 | 全文 | 冻结 OpenAMSM 实际支持版本与原版 YAML byte-for-byte 代发布 | 禁止任何 3GPP YAML 变更 | Issue #47；SR-031/026/013 |
| 2026-11-27 | 0.3.0 | ChatGPT / GPT-6.2 | 全文 | 撤销强制 Adapter 假设；改为原生 OAS3 消费和精确组件引用；补齐源文件 / blob / 标准版本、Source Lock、NAS/NGAP 原生源 | G.4 与 OAS3 是不同 dialect，不应复制一套标准 | Issue #47；SR-010/013/026/027 |
| 2026-11-27 | 0.3.1 | ChatGPT / GPT-6.2 | §1～4、AC-031-01～05 | 补齐 PostSmContexts requestBody 四文件 / 102 Component 闭包、选定面 lazy refs、Git blob + byte-compare Lock、RefToBinaryData Content-ID 对应 | 修复漏锁跨文件依赖、全文件 eager resolve 和 multipart part 错配风险 | Issue #47；SR-010/013/027；EC01/EC02 |
| 2026-11-27 | 0.3.2 | ChatGPT / GPT-6.2 | §2～4 | 统一 Git blob 仅作来源定位、byte-for-byte 为唯一原件比较；未引用 multipart part 不交 Codec，拒绝策略归 ingress profile | 避免额外哈希机制和超出原版 Schema 的隐含拒绝 | Issue #47；SR-010/013；EC01/EC02 |
| 2026-11-30 | 0.3.4 | GPT-6.2（ChatGPT） | §0～5、AC-031-01/03/05/08/09 | 选定 OpenAMSM R19 分 TS 版本矩阵作为首批完整生命周期候选；静态核算 Create / Modify / Release 三根与 4 文件 / 119 Component 并集；披露 OpenAMSM archive provenance，并登记 `standard` 与 Runtime `modified` codegen 语义边界 | 从单一 Create 根扩展到真实 5GC 生命周期，避免把 OpenAMSM archive snapshot 误标为 ETSI byte-identical，也避免将 C codegen 成功误报为原始 OAS3 语义一致 | Issue #47；IR-009；SR-010/013/016/027；EC01/F09 |
| 2026-11-30 | 0.3.5 | GPT-6.2（ChatGPT） | §1、§3、AC-031-09、修订记录 | 明确 Publisher 仅发布 OpenAMSM `standard/`；记录 `patched/` / `modified/` C codegen 链及三个选定根的 25/22/8 Component block 差异，新增 Runtime parity gate | 防止把 C codegen 适配文件当作 Compiler / Studio Schema 权威，且不以生成成功代替原始 OAS3 语义一致性 | Issue #47；SR-010/013；EC01/F09/SR-016 |
| 2026-11-30 | 0.3.6 | GPT-6.2（ChatGPT） | §1、AC-031-08/09/10、修订记录 | 精确标识来源仓库为 `odango-chan/env-openamsm`；将 Publisher 责任收敛为 `standard/` source selection / byte immutability；把 Runtime parity 归 SR-010 AC-010-11；登记 ETSI TS 29.571 V19.6.0 `RatType` 上游 OAS3 原文异常 RATTYPE-001 及 Consumer use gate | 防止把仓库提交误称上游 OpenAMSM commit、避免 Publisher 与 Runtime 重复验收，并保证不修补/替换官方 OAS3 原件 | Issue #47；PR #175；SR-010/013/016/027；EC01/F09 |
| 2026-11-30 | 0.3.7 | GPT-6.2（ChatGPT） | §1、AC-031-10、修订记录 | 明确 `RatType.anyOf` 含非法 scalar Schema item；当前 Create / Modify 完整闭包均可达该组件，Publisher 记录异常并将完整 root Consumer BLOCKED 的责任交接 SR-010 / SR-013，不扩大 Publisher 验收职责 | 防止把不完整 OAS3 Schema 根误标可消费，同时保持 Source Bundle 原件发布与消费者资格分离 | Issue #47；PR #175；SR-010/013/027；EC01/F08/F09 |
| 2026-11-30 | 0.3.8 | GPT-6.2（ChatGPT） | §1、版本选择、AC-031-08/10、修订记录 | 根据 CR #0722 Rev.1 / ETSI TS 29.571 V19.7.0 确认 RATTYPE-001 已在标准层修正；区分上游修正与当前 V19.6.0 Source pin 仍无效，新增 V19.7+ OpenAMSM source refresh / provenance / closure gate | 防止将上游标准修正错误套用到旧 V19.6.0 bytes，或把 Publisher source evidence 误报为 Consumer PASS | Issue #47；env-openamsm#34；PR #175；SR-010/013/016/027；EC01/F08/F09 |
| 2026-11-30 | 0.3.9 | ChatGPT | RATTYPE-001 解析勘误、来源资格门禁与修订记录 | 更正旧版“anyOf 非法 scalar”误判：旧源实为 enum 内映射值加缺失第二个可扩展 string 分支；维持 Create/Modify 来源语义 BLOCKED，Release 独立，真实 V19.7+ 来源新 pin 后才可资格化 | 明确 YAML/OAS3 结构可通过不等于原版 3GPP 语义合格，避免使用错误错误码或错误的放行逻辑 | Issue #47；env-openamsm#34/#35；PR #175 |
| 2026-11-30 | 0.3.10 | ChatGPT | RATTYPE-001 现行正文勘误 | 将旧 V19.6.0 source bytes 的“合并 scalar”措辞进一步精确为 enum 映射值加缺失的可扩展 string 分支，不改变根级语义门禁 | 避免当前权威正文残留与 PyYAML 解析不符的术语 | Issue #47；PR #175；env-openamsm#34/#35 |
| 2026-12-01 | 0.3.11 | GPT-6.2（ChatGPT） | 文档头、版本选择、AC-031-08/09/10、修订记录 | 将项目消费源切换为 CA-maintained derived bundle candidate；锁定 RatType overlay 与 base provenance，明确不冒充 OpenAMSM 官方 V19.7/V19.8；测试仍待执行 | 用户确认由 CA 承担上游维护责任，不再等待 OpenAMSM 发布节奏，同时保持来源透明和产品验收分层 | env-openamsm#34/#37；Next PR #175；EC01；SR-010/013/016/027
| 2026-12-01 | 0.3.13 | GPT-6.2（ChatGPT） | §0～5、AC-031-01～10 | 将 CA Source Bundle v1 定为 SR-031 消费制品，迁入 ca-schemas PR #2；固定三生命周期 roots、Source Lock schema、Registry manifest 排除规则、Git Blob/byte length 与静态 CI 证据 | 明确 Registry metadata、Source Bundle 与 Compiler Interface Package 的边界；不再把私有 env-openamsm 工作分支作为消费包入口 | ca-schemas PR #2；CI #46565809866；SR-013/016/030；Issue #47 |
| 2026-12-01 | 0.3.14 | GPT-6.2（ChatGPT） | 文档头、§1/§2.1、RATTYPE-001、AC-031-01～12 | 将 3GPP Original 与 CA-derived Source Bundle 拆成独立 package；新增 MAS Owner Contract 与 CA 3GPP Capability Inventory 独立发布边界；引用 SR-033 和最新四包 CI | 避免原始标准、CA overlay、MAS Owner contract 与非执行 Capability Inventory 混包，并保持 CA-SL Capability ↔ Callable 1:1 | ca-schemas PR #2；CI #46570364277；Issue #177；SR-025/030/033；SR-010/013/016 |
