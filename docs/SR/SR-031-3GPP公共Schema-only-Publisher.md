# SR-031：3GPP OpenAPI 原版 Source Bundle 发布（权利门禁 + 授权通道模型）

> 文档类型：软件需求（SR）
> SR 版本：0.5.2
> 创建日期：2026-11-27
> 修订日期：2026-12-03
> 状态：DRAFT / REVIEW_REQUESTED；ca-skills 已有 SR-031 Publisher **候选实现**（lock 0alpha1 / fail-closed release workflow / interim `/2` bridge），但为 **PROPOSED / NOT_RELEASED / RELEASE_NOT_AUTHORIZED**（Owner sign-off `PENDING_EXTERNAL`）；Compiler / Plugin / Codec 产品均 NOT_RUN 或 BLOCKED_EXTERNAL_INPUT；**公开仓只发布 metadata / lock / 候选 inventory，原始 3GPP 与 MAS payload 不经公开仓发布**
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：修改原版 YAML、改写 3GPP 标准、伪造 NAS/NGAP YAML、实现消费端、全量协议资格、旧版兼容、公开再分发未获授权的第三方 payload
> 上游：[IR-009](../IR/IR%20总登记册.md#ir-009)、[Issue #47](https://github.com/odango-chan/ca-agent-next/issues/47)
> 实施仓：ca-schemas（公开 registry 与 authorized-channel builder）、ca-skills（Publisher 使用方）；消费端归 SR-010 / SR-013
> 权威设计：[EC01.3GPP](../设计说明书/EC01-3GPP公共Schema/3GPP公共Schema发布与Skill分阶段消费设计说明书.md)、SR-038（PR #188，待合并）（Source Catalog 身份）
> 迁移关系：本版取代 [PR #175](https://github.com/odango-chan/ca-agent-next/pull/175) 的 SR-031 设计；#175 应标记 SUPERSEDED（见 §7）。

## 0. 唯一裁决与范围

**SR-031 只负责 3GPP OpenAPI 原版 Source Bundle 的确定性构建与受控发布。它不是 Schema-only Interface Package Publisher，也不是 Adapter / Projection 生成器。** 原始 YAML 按 OpenAMSM 实际支持的来源快照逐字节处理，构建产物只经授权通道交付给 Swift 消费者（Compiler / 本地验证），**不进入公开仓库树、公开 CI 或公开 Release**。

本版相对 0.3.x 的核心更正：**公开仓库可读 ≠ 再分发权利**。ca-schemas 的公开树只承载 CA-authored 的 metadata / Source Lock / 候选 inventory；3GPP 原始 OpenAPI 与 MAS Owner payload 的再分发权利尚未确立，因此不提交、不发布、不上传公开 CI。当前权威实现见 ca-schemas main `e5a9fd41` 的 `docs/publication-and-rights.md` 与 `docs/r05-exposure-inventory.md`。

- **Publisher（ca-schemas / SR-031）**：从授权通道取得的固定 OpenAMSM 快照复制选定 OpenAPI 根文件及其可达外部 `$ref` 闭包，保持原路径，生成 Source Lock / byte-compare 证据与确定性 ZIP；产物保留在内部/授权通道。
- **公开 Registry**：发布 package identity、version、manifest、Source Lock、候选 inventory 与 portal 元数据；不发布原始 payload。
- **Plugin / SR-010**：原生解析 SBI operation、requestBody、multipart、JSON / binary parts、media type、Content-ID；不完整解码 NAS/NGAP。
- **Compiler / SR-013**：Skill-owned G.4 Request 根可引用 pin 后 Source Bundle 中精确 OAS 3.0 `components/schemas`；外部目标按 OAS 3.0 Schema Object dialect 解析。
- **Provider / SR-026**：独立发布 NAS/NGAP Decoder Result Schema 与 READ Capability；SBI `format: binary` 不是解码结果契约。

Source Bundle 不是 Interface Package，不导出 Capability / Callable，不产生 Capability Scope。SR-030 Host Context Schema-only Package 仍只经 `Contract.contexts` 使用。当前不设计 Adapter；若未来有可复现的 OAS 3.0 语义阻断，另开 Issue 并以证据评审最小方案。

## 1. 权利与可见性边界（本版新增，阻断项）

| 对象 | 公开仓树 | 公开 CI Artifact | 公开 Release | 内部 / 授权通道 |
|---|---|---|---|---|
| 3GPP 原始 OAS3 YAML（`standard/`） | **禁止** | **禁止** | **禁止** | 允许（授权取得，本地构建） |
| CA-derived Source Bundle（RATTYPE-001 overlay） | 仅 metadata / lock | 禁止 payload | 需单独权利记录 | 允许 |
| MAS Owner 1.6.0 payload | 禁止 | 禁止 | 仅经私有 Owner 通道 | 允许（`env-openamsm` release `owner-mas-1.6.0`） |
| CA-authored 候选 inventory（3 份） | 允许（metadata） | 允许（校验用） | 当前 main：需 `rights_status: approved` + `release_enabled` + license + `release.status: released`；开放中的 PR #26 拟在 manifest source class 与 source lock kind 同为 `ca-authored` 且身份匹配时接受 `not-applicable`（未合并，第三方 payload 不适用） | — |
| Source Lock / manifest / portal 元数据 | 允许 | 允许 | — | — |

规则：

1. **公开可见性不是发布许可。** `audience` 字段不提供保密性；发布必须同时满足 `publication.release_enabled: true`、`publication.rights_status: approved`、`package.status: released`、`manifest.release.status: released`、`validation.status: passed` 与显式 license / 再分发许可（与 ca-schemas main `scripts/package_release.py` 的五类 fail-closed 门禁一致）。ca-schemas 现有开放 PR #26 提议允许 `rights_status: not-applicable`，但**仅在** manifest 的 source class 与 package 自身 source lock 的 kind **同为 `ca-authored`**、且 lock 的 package id/version 匹配时放行（这是声明性一致性检查，不是权利证明；第三方 class、第三方 lock、缺 lock 或 lock 不匹配仍拒绝）。该提案**尚未合并**，本 SR 以 main 现状为准；若合并需同步更新本节与 AC-031-08，且第三方 3GPP 与 MAS payload 仍必须 `rights_status: approved`。
2. 当前 ca-schemas main 的 5 个 package 全部 `status: candidate`、`release_enabled: false`、`release.status: not-released`；**0 tags、0 releases**。这不是完成态，而是权利与许可未决下的正确失败闭合。
3. 历史暴露面必须处理：`docs/r05-exposure-inventory.md` 记录的既往公开 payload 需由仓库 owner 评估清理（历史 commit / PR ref / fork / cache / Actions artifact），不得默认已经安全。
4. 原始 3GPP 文档只通过授权通道取得（例如组织内已授权的规范分发渠道，或在本环境中由 `CA_R19_STANDARD_DIR` 指向的独立取得副本），不得以“公开 Git 可读”替代授权。

## 2. 已核实的来源样本与闭包

来源快照仍以 `env-openamsm` 固定 commit 定位；快照 commit `dc83ccbf5be54dcc7112dd43ba95ea6fa5975550`（OpenAMSM 产品基线 2.8.0）。Owner 包发布快照为 `989e064cc02d4851d1e334a226bbcfd37524d5a3`（release `owner-mas-1.6.0`），两者是不同版本轴。

| 文件 | 3GPP 标准版本 | OpenAPI / 源版本 | Git blob |
|---|---|---|---|
| `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29502_Nsmf_PDUSession.yaml` | TS 29.502 V19.5.0 | OpenAPI 3.0.0；`info.version: 1.4.0` | `3572be0315a782691ce8b5546b7bc1d5b22fcd64` |
| `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29571_CommonData.yaml` | TS 29.571 V19.6.0 | OpenAPI 3.0.0；`info.version: 1.6.1` | `e09e9bb4aef0cf24aee008da06b1ef0023475efb` |
| `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29510_Nnrf_NFManagement.yaml` | TS 29.510 V19.6.0 | OpenAPI 3.0.0；`info.version: 1.4.1` | `59d115ee6c7f4854aa123ad0c4ff7112fa879d73` |
| `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29518_Namf_Communication.yaml` | TS 29.518 V19.6.0 | OpenAPI 3.0.0；`info.version: 1.4.1` | `b695453dad07d1dd7b0d9a5ee28a80a71fee805d` |

不得把 OpenAPI `info.version` 误认为 3GPP TS 版本。

**闭包（可复现，2026-12-03 复核）**：SR-031 Publisher 当前**锁定 surface** 是 `PostSmContexts.requestBody`（Create 根）：4 份原版 YAML、**102** 个可达 Schema Component、154 个 `$ref` edges（49 跨文件），与 ca-skills lock 实例 `dc83ccb…` 一致。另作为 Catalog 证据（归 SR-038 / ca-schemas），从三个请求根分别遍历得到 `SmContextCreateData` 102、`SmContextUpdateData` 97、`SmContextReleaseData` 49，并集 119；四份文档共 943 Components，119 是可达子集；四文档整体另有 53 个跨文件引用指向本集合之外（不可解析，按设计不属 closure 失败）。**三个根的数字不是当前 SR-031 bundle 的发布范围**：Update/Release 根只有在未来作为独立选定 surface 登记后才进入 Publisher 范围。

NAS / NGAP 是 Codec 源证据，不是本 SR 的 OpenAPI 发布对象：NAS TS 24.501 R19.6.2 DOCX blob `82dcc4c97436ec85c3da14bb35f022385c9484b6`；NGAP TS 38.413 R19.2.0 ASN.1 blob `3fa6da460a85bb2054316afec3da37d2b7043fe0`。不得伪造 NAS / NGAP 官方 YAML，也不得把 DOCX / ASN.1 加入公开树。

## 2.2 发布候选状态（ca-skills main，2026-12-03 复核）

`ca-skills` main `8f5679afe4bc434333ec6e028f7bf7f06b199c1b` 已包含 SR-031 Publisher 的**候选实现与 fail-closed 发布流水线**（proposal，不是 Release）：

| 项目 | 固定值 |
|---|---|
| Lock 契约 | `contracts/sr-031/openapi-source-bundle-lock.schema.json`，`apiVersion=connectionagent.io/openapi-source-bundle-lock/0alpha1`（提案，未冻结） |
| Lock 实例 | `contracts/sr-031/openapi-source-bundle-lock.json`，`status=PROPOSED_PENDING_SOURCE_SIGN_OFF`；`signOff.status=PENDING_EXTERNAL`（`signedBy=null`） |
| Bundle identity | `urn:connectionagent:openamsm:openapi-3gpp:dc83ccbf5be54dcc7112dd43ba95ea6fa5975550:postsmcontexts-requestbody-jsondata` |
| 选中 surface | `POST /sm-contexts` `PostSmContexts.requestBody` → `multipart/related` → `jsonData` → `#/components/schemas/SmContextCreateData` |
| 闭包 | 4 文件 / 102 Components / 154 `$ref` edges（49 跨文件） |
| Content-ID slots | `n1SmMsg→binaryDataN1SmMessage`、`n2SmInfo→binaryDataN2SmInformation`、`n2SmInfoExt1→binaryDataN2SmInformationExt1` |
| Archive | `ca-openapi-3gpp-sr031-dc83ccbf5be5.zip`（确定性 zip；无 per-file digest） |
| 脚本 | `scripts/sr031_bundle.py`、`scripts/verify_sr031_source_bundle.py`、`scripts/sr031_schema_only_package.py` |
| 流水线 | `sr-031-source-bundle.yml`、`sr-031-source-bundle-release.yml`（release 默认 `dry_run=true` / `confirm_release=false`；tag 必须指向实际 checkout；私有源不可用时 audited byte-compare/构建显式 `NOT_RUN`） |
| 临时 `/2` bridge | Schema-only Interface Package：`publisher.kind=3gpp-common`，单一 schema export（`dialect: openapi-3.0`、pointer `SmContextCreateData`），四文件逐字节复制；不是 Capability/Callable 包 |
| Release | **无**：ca-skills 现有 tags 仅 `v0.1.0` / `skill-authoring-v1` / `ca-sl-1.6.0`，无 SR-031 tag 或 GitHub Release |

发布就绪清单（ca-skills `docs/releases/sr-031-source-bundle-release-readiness.md`）当前：① Owner source sign-off `PENDING_EXTERNAL`；② lock wire 格式 `0alpha1` 未冻结；③ hosted CI 的 audited byte-compare `NOT_RUN`（私有源）；④ 再分发/许可决策未决；⑤ 发布授权未授予；⑥ 签名/来源证明流程未定义。因此 **PROPOSED / NOT_RELEASED / RELEASE_NOT_AUTHORIZED** 是当前正确状态，不是完成态。

ca-skills `tests/fixtures/sr-031/**` 中的 `standard/` 为合成测试 fixture，不是 pinned 3GPP payload，不改变公开树权利边界。

**独立执行结果（2026-12-03）**：在授权取得的 `env-openamsm@dc83ccb` archive 上（未修改任何上游文件）运行 ca-skills `scripts/verify_sr031_source_bundle.py --source-root <pinned source root> --json`：

- structural `PASS`：4 locked files、closure **102** Components / **154** edges / **49** cross-file refs、3 Content-ID slots；
- audited gate `PASS`：`lockRebuild=PASS`、`byteCompare=PASS`（4/4）、`bundleBuild=PASS`、`deterministicRebuild=PASS`、`filesCopied=4`；
- `sourceSignOff=PENDING_EXTERNAL`、`consumerParsing=NOT_RUN`。

即：候选 Publisher 对 pinned source 的字节身份、闭包与确定性重建在本机可复现；但 Owner sign-off、hosted CI（私有源）与任何 Release/消费验收仍未完成。hosted CI 中的同类 gate 仍为 `NOT_RUN`，本结果不能替代发布授权。

## 3. Source Lock 与复制规则

Source Lock 必须固定：OpenAMSM repo / commit、源码根（`upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/`）、标准版本证据、OpenAPI `openapi` / `info.version`、所选 HTTP method / path / operationId、选定消费 surface、每个文件的原始相对路径 / Git blob ID / byte length、Schema Component JSON Pointer 与该选定根的本地及跨文件 `$ref` 闭包。只使用 Git 原生 commit / blob 作为来源定位，不增加 per-file SHA-256 / digest、package hash、签名或 Trust Registry；Publisher 通过直接 byte-for-byte 比较验证原件。一个 Release 只对应一个 OpenAMSM snapshot，不得跨 commit 混源。

- 二进制复制；禁止 YAML load/dump、格式化、重序列化、key 重排、编码 / 换行转换、注释修改或生成“等价 YAML”。
- 原文件名、目录、相对 `$ref` 保持原样；外围 manifest / Source Lock 放在原件树外。
- 对固定 commit 对应的源文件与发行文件直接 byte-for-byte 比较；单字节、空格、注释、BOM、CRLF/LF 变化都失败。Git blob ID 只作上游来源定位，不作为新增哈希校验机制。
- 不能以解析后的 JSON/YAML 相等证明原件不变；不能重写 `$ref` 使引用看似可用。
- OpenAMSM 升级时发布新 snapshot，不覆盖旧版本，不使用动态 latest。
- 每个选定根必须明确到消费 surface，而不是只写 operation 名。
- Publisher 保留完整原始根 YAML 文件，但依赖闭包只收集选定根可达的 refs。消费端必须先解析根文档，再 lazy resolve 选定根；不得全文件 eager resolve。未选定 operation 的外部 refs 可以不在本 Bundle；选定闭包内缺文件 / 错 pointer / 循环 / 规范化后逃出 Source Root 必须失败。`../` 在规范化后仍位于 Source Root 内时允许。

## 4. 来源族与两包模型（与 SR-038 对齐）

来源族的身份、版本轴与可见性由 SR-038 §3（PR #188，待合并） 统一定义；SR-031 **不另立第二套来源体系**，只实现其中与 3GPP OpenAPI 相关的两个 publisher 产物：

| 产物 | package identity（ca-schemas） | base | overlay | 当前状态 |
|---|---|---|---|---|
| 3GPP 原始 Source Bundle | `3gpp.5gc.sm-lifecycle.r19@0.1.0` | 固定 `standard/` 四文件 | `overlay.kind: none` | ca-skills 候选 builder/lock 已入 main（`PROPOSED_PENDING_SOURCE_SIGN_OFF`）；payload 不公开；未发布 |
| CA-derived Source Bundle | `ca.3gpp.5gc.sm-lifecycle.r19@0.1.0`，snapshot `ca-r19-sm-lifecycle-20261201` | 同一 base | 仅 RATTYPE-001 | 仅设计提案；ca-skills 尚无 derived builder；不发布 |

RATTYPE-001 归因：3GPP/ETSI 原始 `RatType` 的 `HSPA_EVOLUTION` 值在 OpenAPI 解析器下需拆分；overlay 为 248 010 B → 248 011 B（在 `RatType`/`HSPA_EVOLUTION` 块 byte 59 477 处新增一个 newline），依据 CR-0722 Rev.1（C4-262281 / CP-261046，V19.7.0）。该 overlay 属 CA-maintained derived source，`official_upstream_claim=false`，必须有独立 package ID / version / Source Lock 与修订记录；原件字节不变。ca-skills 当前只实现 **original** bundle builder；CA-derived overlay builder 仍为设计提案（`NOT_IMPLEMENTED`），不得宣称已实现。

## 5. 原生 OAS 3.0 消费契约

TS 29.502 `PostSmContexts` 的 ingress surface 使用 `multipart/related`：`jsonData` 引用 `#/components/schemas/SmContextCreateData`。该 Schema Component 除 TS 29.571 CommonData 外，还引用 TS 29.510 NFManagement（`ServiceName` / `WAgfInfo` / `TngfInfo` / `TwifInfo`）和 TS 29.518 Namf Communication（`NgRanTargetId` / `SbiBindingLevel`）；所以当前 requestBody / jsonData 闭包必须锁定四份原版 YAML。其余 binary parts 为 `binaryDataN1SmMessage`（`application/vnd.3gpp.5gnas`）、`binaryDataN2SmInformation` / `binaryDataN2SmInformationExt1`（`application/vnd.3gpp.ngap`）；encoding 声明 JSON `application/json` 和 binary parts 的 `Content-Id`。

CommonData `RefToBinaryData.contentId` 是被引用 binary body part 的 `Content-ID` header 值。Plugin 必须精确校验 `jsonData.n1SmMsg.contentId` ↔ `binaryDataN1SmMessage`、`jsonData.n2SmInfo.contentId` ↔ `binaryDataN2SmInformation`、`jsonData.n2SmInfoExt1.contentId` ↔ `binaryDataN2SmInformationExt1`。每个出现的引用必须唯一命中对应 slot；Content-ID 不得在 parts 间重复；引用目标缺失、错槽或媒体类型不符均拒绝。未被 JSON 引用的 part 不得交给 Codec；额外或未引用 part 的拒绝 / 忽略由选定 ingress profile 明确规定，不从 Schema 隐含推断。

Plugin 必须按原版 OAS 3.0 解释选定 operation / requestBody / content / multipart encoding / part Schema / media type / Content-ID，不得手写第二套 SBI Schema，也不得把 binary slot 当作已解码 NAS/NGAP 字段。只解析选定 surface 的可达 refs，不全局 eager resolve 根文件中其他 operation 的 refs。

Skill-owned `requestSchema` 根仍是本地 G.4。显式声明并 pin Source Bundle 后，本地字段可直接引用原版 OAS 3.0 `#/components/schemas/...`，外部目标按 OAS 3.0 Schema Object 语义处理，保留 `nullable` / 组合 Schema / `format` 等，不做 Adapter / Projection。只允许精确 Schema Component；禁止任意 URL、动态 latest、Path Item / Operation / RequestBody / Response 或 Bundle 外文件。实际 dependency alias / path / pointer wire 表示由 ca-skills / Compiler Owner 在正式 1.6.0 Schema / Golden 冻结，本 SR 不伪造 DTO。

若 Compiler / Runtime 不支持可达闭包中的 OAS 3.0 语义，必须 fail-closed 并阻止 Build / Verify；不得静默丢关键字或生成部分 Artifact。此能力归 SR-013 / EC02，不归 Publisher。

## 6. AC 逐项验收

| AC | 正反向断言 | 当前状态（2026-12-03） |
|---|---|---|
| AC-031-01 | 固定 OpenAMSM commit、四 TS 版本、四文件 Git blob、三个请求根与选定 requestBody surface、完整可达 refs；跨 commit / 缺 ref 失败 | Owner source lock 未签认，NOT_RUN |
| AC-031-02 | 每个源文件与发行文件 byte-for-byte 相同；单字节 / 空格 / 注释 / CRLF 反例失败；不新增 per-file digest / package hash | 授权通道本地 audited run `PASS`（ca-skills verifier：`byteCompare=PASS`、4/4）；hosted CI `NOT_RUN`（私有源）；无 Release |
| AC-031-03 | 仅对选定 surface 递归闭包；缺文件 / 错 pointer / 循环 / 规范化后逃出 Source Root 失败；`../` 在根内允许；未选定 refs 不 eager resolve | 本地 verifier `PASS`：选定 Create 根 closure 102 Components / 154 edges / 49 cross-file；三根 102/97/49/119 属 Catalog 证据；hosted CI `NOT_RUN` |
| AC-031-04 | 不经 load/dump / format / generator / normalization；manifest 在 YAML 树外 | NOT_RUN |
| AC-031-05 | 向 SR-010 / SR-013 提供原始 OAS3 文档、operation + surface 身份、四文件闭包与 Content-ID slot mapping fixtures；不声称 Publisher 已完成消费端解析 | NOT_RUN |
| AC-031-06 | NAS / NGAP 不因 SBI binary parts 自动生成 Schema；DOCX / ASN.1 仅为 Codec 源证据 | NOT_RUN |
| AC-031-07 | source snapshot 升级发布新不可变 Bundle；旧版不覆盖；混源 / latest / byte mismatch 失败 | NOT_RUN |
| AC-031-08 | **权利门禁**：公开树 / 公开 CI / 公开 Release 不含 3GPP 与 MAS payload；发布需 `rights_status: approved` + license + `release_enabled: true` + `release.status: released` + 显式 tag 授权；历史暴露面有处置记录 | 机制已实现（5 packages `release_enabled: false`、0 releases；`package_release.py` 五条件拒发）；实际发布 NOT_RUN；PR #26 放宽提案未合并，不作为当前依据 |
| AC-031-09 | **来源族隔离**：原始包 / CA-derived 包 / MAS Owner / CA inventory 各自独立 ID/version/lock/visibility；derived 包只应用声明的 RATTYPE-001 overlay；`official_upstream_claim=false`；原始包 `overlay.kind: none` | 结构与 locks 已在 ca-schemas main 可核；产品发布与消费 NOT_RUN |
| AC-031-10 | **授权通道可复现构建**：bundle 只从授权取得源构建；确定性 ZIP（同输入同字节）；不在公开 CI 上传 artifact；消费端 pin 精确 ID/version/snapshot 与 source commit/blob | 本地 audited gate `PASS`：`lockRebuild` / `bundleBuild` / `deterministicRebuild` 全 PASS、`filesCopied=4`；hosted CI `NOT_RUN`；正式发布与消费端 pin `NOT_RUN` |
| AC-031-11 | **发布候选与 fail-closed gate**：lock 契约/实例、release workflow、sign-off 状态与 no-release 事实可复核；sign-off 未签认或证据缺失时必须拒绝发布（`SOURCE_SNAPSHOT_SIGN_OFF_EVIDENCE_MISSING` / `LOCK_STATUS_NOT_RELEASE_READY` / `BUNDLE_ARTIFACT_NOT_PROVIDED`）；不得把 main 中的 proposal 冒充 Release | ca-skills main `8f5679af` 已核：lock `PROPOSED_PENDING_SOURCE_SIGN_OFF`、`signOff=PENDING_EXTERNAL`、workflow fail-closed、无 tag/Release；门禁行为成立，发布 `NOT_RUN` |

Publisher 的**候选实现**（lock 契约 `0alpha1`、lock 实例、`sr031_bundle.py` / `verify_sr031_source_bundle.py` / interim `/2` bridge 与 fail-closed release workflow）已在 ca-skills main 落地并可复核；但 Owner sign-off、lock 格式冻结、再分发许可、发布授权与正式 Release 均未完成，当前为 `PROPOSED / NOT_RELEASED / RELEASE_NOT_AUTHORIZED`。不得把 main 中的候选实现或测试 fixture 当作正式 Release、消费端 pin 或产品 PASS。实施 Issue 必须绑定本设计 SHA、OpenAMSM source SHA、授权目标仓、byte-compare 命令与远端发行证据。

## 7. 迁移关系：#175 → 本 SR

| #175 内容 | 处置 | 去向 |
|---|---|---|
| 4 类来源族（3GPP original / CA-derived / MAS / inventory）独立登记 | **保留设计** | §4；身份定义归 SR-038 §3，避免重复体系 |
| 闭包 102/97/49/119、943 Components、53 external refs | **保留并重算** | §2，证据升级为 ca-schemas main 重算结果 |
| multipart `jsonData` / Content-ID / binary part 规则 | **保留** | §5 |
| RATTYPE-001 overlay 归因与 `official_upstream_claim=false` | **保留** | §4 |
| byte identity / deterministic ZIP / no-digest | **保留** | §3、AC-031-02/10 |
| 公开仓发布原始 3GPP payload；以 PR #2 CI 判 AC PASS | **撤销** | 与 ca-schemas `publication-and-rights.md` 冲突；PR #2 已 CLOSED，其 head 不在 main；AC 全部重置为 NOT_RUN |
| `SR-033` Capability Inventory 草案 | **移出本 SR** | 归 SR-038 / 后续独立 SR；不占用 IR-010 保留编号 |
| SR-025 / SR-030 / SR-010 / SR-013 等消费端改写 | **移出本 SR** | 各自 SR 独立 rebase/整改 |

处置：#175 标记 **SUPERSEDED**（关闭动作待授权），本 SR 为其设计继承者；`env-openamsm` PR #37 继续作为 payload 候选通道，不并入公开 ca-schemas。历史 PR/commit 只读保留，不重写。

## 8. 责任与状态

- SR-010 / Plugin：原生 OAS3 SBI ingress、multipart / Content-ID 校验、原始 N1/N2 staging；不完整解码。
- SR-013 / Compiler：Skill-owned G.4 根对 pin 后 OAS3 Schema Component 的跨 dialect 引用、类型检查、运行期快照与 fail-closed。
- SR-026 / Provider：NAS/NGAP Codec READ、唯一 Callable、Decoder Result Schema 和消息 Profile。
- SR-027 / Bundle：固定实际使用的 Source Bundle、Compiler / Provider / Owner / Host snapshots；无关 Echo 不强制下载。
- F09 / Studio：原版 YAML 只读展示和来源导航，不允许 AI Change Set 修改原件；Studio 对 `/2` 的实际导入在 `9505e9f` 上为拒绝（measured），属 SR-016/SR-030 验收。

SR-031 主状态保持 DRAFT；本设计可独立评审，但 Publisher、Compiler Resolver、Plugin ingress、Provider Codec、1.6.0 Bundle 产品 AC 均 NOT_RUN / BLOCKED。**授权通道内的原版代发布成功不等于公开 Release、Compiler / Codec 或系统 E2E PASS，也不等于再分发权利成立。**

## 9. 修订记录

| 日期 | 版本 | 修订者/模型 | 章节 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|---|---|
| 2026-11-27 | 0.1.0 | ChatGPT / GPT-6 | 全文 | 建立 3GPP 公共 Schema、T0～T4 与 Source/Codec/Compiler 分层候选 | 修正 Create 选择前解码循环 | IR-009；Issue #47 |
| 2026-11-27 | 0.2.0 | ChatGPT / GPT-6 | 全文 | 冻结 OpenAMSM 实际支持版本与原版 YAML byte-for-byte 代发布 | 禁止任何 3GPP YAML 变更 | Issue #47；SR-031/026/013 |
| 2026-11-27 | 0.3.0 | ChatGPT / GPT-6.2 | 全文 | 撤销强制 Adapter 假设；改为原生 OAS3 消费和精确组件引用；补齐源文件 / blob / 标准版本、Source Lock、NAS/NGAP 原生源 | G.4 与 OAS3 是不同 dialect，不应复制一套标准 | Issue #47；SR-010/013/026/027 |
| 2026-11-27 | 0.3.1 | ChatGPT / GPT-6.2 | §1～4、AC-031-01～05 | 补齐 PostSmContexts requestBody 四文件 / 102 Component 闭包、选定面 lazy refs、Git blob + byte-compare Lock、RefToBinaryData Content-ID 对应 | 修复漏锁跨文件依赖、全文件 eager resolve 和 multipart part 错配风险 | Issue #47；SR-010/013/027；EC01/EC02 |
| 2026-11-27 | 0.3.2 | ChatGPT / GPT-6.2 | §2～4 | 统一 Git blob 仅作来源定位、byte-for-byte 为唯一原件比较；未引用 multipart part 不交 Codec，拒绝策略归 ingress profile | 避免额外哈希机制和超出原版 Schema 的隐含拒绝 | Issue #47；SR-010/013；EC01/EC02 |
| 2026-12-03 | 0.4.0 | Codex / DeepSeek Harness（独立源码复核） | 文档头、§0、§1、§2、§4、§6、§7、§9 | 按 ca-schemas main `e5a9fd41` 的权利/发布政策重写：公开仓只发布 metadata/lock/候选 inventory，3GPP 与 MAS payload 走授权通道且不进公开 CI；新增 §1 权利边界、§4 两包模型（RATTYPE-001 overlay 独立身份）、§7 #175 迁移表；闭包证据升级为 102/97/49/119 三根重算；AC-031-01～07 全部保持 NOT_RUN，新增 AC-031-08～10（权利门禁 / 来源族隔离 / 授权通道可复现），撤销基于已关闭 ca-schemas PR #2 的 PASS 声明 | 上一版把“公开 Git 可读”当作发布依据，与 ca-schemas 现行权利政策冲突；#175 的 4 族设计可保留但证据链已失效，本版为继承者 | Issue #47/#177；PR #175（SUPERSEDED 待关闭）；ca-schemas `e5a9fd41`；SR-038 |
| 2026-12-03 | 0.4.1 | Codex / DeepSeek Harness（发布门禁复核） | §1、AC-031-08、修订记录 | 按 ca-schemas main `scripts/package_release.py` 实际门禁补齐 `manifest.release.status: released` 条件；补记开放中的 PR #26（CA-authored 包 `rights_status: not-applicable` 放宽）尚未合并、不作为当前依据 | 发布门禁描述必须与现行脚本一致，不能把未合并提案当现行政策 | Issue #47；PR #194；ca-schemas main `e5a9fd41`；ca-schemas PR #26 |
| 2026-12-03 | 0.5.0 | Codex / DeepSeek Harness（发布候选复核） | §0、§2、§2.2、§4、§6、修订记录 | 按 ca-skills main `8f5679af` 补记 SR-031 Publisher 候选实现：lock 契约 0alpha1 / lock 实例 `PROPOSED_PENDING_SOURCE_SIGN_OFF` / `signOff=PENDING_EXTERNAL` / bundle identity / 确定性 zip / fail-closed release workflow / interim `/2` bridge；明确当前无 tag/Release 且发布授权未授予；把 Publisher 锁定 surface（Create 根 102 Components）与三根 Catalog 证据（102/97/49/119）分开；§4 标注 CA-derived builder 仍 NOT_IMPLEMENTED；新增 AC-031-11（发布候选与 fail-closed gate），更新 AC-031-10 状态 | 旧文把 Publisher 写成“尚未实现/尚未发布”，与 ca-skills main 已落地的候选契约与 fail-closed 流水线不符；同时三根闭包数字被误读为当前 bundle 范围。需以真实发布候选状态描述，但不得把 proposal 冒充 Release | Issue #47；PR #194；ca-skills `8f5679af`；SR-031 v0.5.0 |
| 2026-12-03 | 0.5.1 | Codex / DeepSeek Harness（授权通道复核） | §2.2、§6、修订记录 | 在授权取得的 `env-openamsm@dc83ccb` archive 上独立运行 ca-skills verifier：structural PASS（102 Components/154 edges/49 cross-file/3 slots）、audited gate PASS（lockRebuild/byteCompare 4/4/bundleBuild/deterministicRebuild）、signOff PENDING_EXTERNAL、consumerParsing NOT_RUN；据此刷新 AC-031-02/03/10 状态（本地证据 PASS，hosted CI 与发布仍 NOT_RUN） | 让“可复现构建”从引用他人报告升级为本机可复验证据，同时明确它不等于 sign-off、Release 或消费验收 | Issue #47；PR #194；ca-skills `8f5679af`；env-openamsm `dc83ccb`；SR-031 v0.5.1 |
| 2026-12-03 | 0.5.2 | Codex / DeepSeek Harness（开放提案复核） | §1、AC-031-08、修订记录 | 按 ca-schemas PR #26 实际 diff 精确化 `not-applicable` 提案：仅当 manifest source class 与 package 自身 source lock kind 同为 `ca-authored` 且 lock 身份匹配时放行，属声明性检查而非权利证明；第三方 payload 仍必须 approved；提案未合并 | 避免把未合并的窄放行提案误述为“CA-authored 即放行”，同时保留权利门禁边界 | Issue #47；PR #194；ca-schemas PR #26；SR-031 v0.5.2 |
