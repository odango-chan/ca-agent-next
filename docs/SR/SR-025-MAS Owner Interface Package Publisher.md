# SR-025：MAS Owner 1.6.0 Capability-first Interface Package Publisher

> 文档类型：软件需求（SR）
> SR 版本：0.1.25
> 状态：整项 DRAFT；限定设计已认可（#86，Head `42a7fe2`，不含 §2.1.1）；§2.1.1 Owner 1.6.0 机器编码已独立复核通过（`LIMITED_DESIGN_REVIEW_PASS`），Owner Contract Package 已正式发布（tag `owner-mas-1.6.0`），ca-schemas Registry mirror candidate 已建立；Publisher 产品实施与 AC 仍 NOT_RUN / BLOCKED。  
> 下一步：Owner 1.6.0 Package 已发布 [`owner-mas-1.6.0`](https://github.com/odango-chan/env-openamsm/releases/tag/owner-mas-1.6.0)，tag → `989e064cc02d4851d1e334a226bbcfd37524d5a3`，22/22、59 文件，资产 sha256 `a4d5272b…99d027`；**G0-05 因此 PRESENT**。ca-schemas PR #2 已另建 `openamsm.mas.owner-contracts@1.6.0` Registry mirror candidate，但它不是 Compiler Interface Package。[ca-client-tools #45](https://github.com/odango-chan/ca-client-tools/issues/45) 仍 **BLOCKED** 于 Compiler `/2` 正式 Interface Package Schema（G0-08）；AC-025-01～08 产品验收（含 Publisher 发布与 Compiler 消费）仍 NOT_RUN。  
> 阶段依据：[独立评审 #86](https://github.com/odango-chan/ca-agent-next/issues/86#issuecomment-7209318291)，评审 Head `42a7fe2ce7826b7cda74110e843f39401571299c`；本轮登记与实施入口见 [SR 总索引 §2.4](../治理/SR%20总索引.md)。
> 创建日期：2026-11-25
> 修订日期：2026-11-30\
> 所属阶段：外部 Publisher 实施移交
> 上游需求：[IR-006](../IR/IR%20总登记册.md#ir-006)
> 功能：F03.05 / EC03（消费方关联 F09.07）
> 设计依据：[F03.05 Tool Interface / Provider 设计](../设计说明书/F03-Plugin平台/Tool%20Interface%20与%20Provider%20集成设计说明书.md) v0.4.14；[F09 新版 1.6.0 设计 §5～§9](../设计说明书/F09-技能工作台与AI编写/技能工作台与AI编写设计说明书.md) v0.3.42；[SR-015](SR-015-工具契约设计移交.md)；[EC02 新 1.6.0 Compiler 设计](../设计说明书/EC02-Compiler/Compiler设计说明书.md) v0.2.24 与 [SR-013](SR-013-Compiler已检查when与发布产物.md)；历史 Compiler v2.1.0 Development BuildRequest 仅供审计
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：Provider v2 重构、Host Runtime Binding 重构、生产级 Trust/Admission/签名或额外包完整性体系；历史 v1alpha4/v1alpha5 Development Bundle 仅供源审计

## 0.1 发布输入更新与 Owner Parser 公开导出决定（2026-11-30）

**已满足的上游输入：**CA-SL 1.6.0 Publisher 已以 [`ca-sl-1.6.0`](https://github.com/odango-chan/ca-skills/releases/tag/ca-sl-1.6.0) 正式发布，ca-skills tag / main commit `ce6301fd83f7e214044c7c13c3dcc400a6ec0b95`，Next 设计提交 `9061fe45a5f36d529dc3060348355c6909ad98a7`。这只满足语言层 G0-01～04 发布物，**不满足 Owner 1:1 Package / Compiler G0 整体门槛**。

**Owner 历史输入与可复核的逐项处置：**两项去留已分别由当前授权的仓库账号在 [env-openamsm #30 决策记录](https://github.com/odango-chan/env-openamsm/issues/30#issuecomment-7264986155) 确认为 **REMOVE_FROM_PUBLIC_1_6_0**；这只决定新 Skill-facing exports，并非新 Owner Package 编译、资格化或 Release。

| 历史 Callable / Capability | 固定源证据 | 1.6.0 建议 | 必须由 Owner 签认的决策 |
|---|---|---|---|
| `SSM.PARSE_N1_MODIFY` / `mas.ssm.n1.modify.parse` | [Owner `operations.yaml` §UE Modify](https://github.com/odango-chan/env-openamsm/blob/d306b95a7a3eccb2cdbd6174ae63f83b1ca15f97/contracts/mas/operations.yaml#L279-L300)：`parse_n1=1` 输入、QFI/5QI/GBR/MBR 解码字段输出；`ssm_ran.c` 路径；[补丁 0007](https://github.com/odango-chan/env-openamsm/blob/d306b95a7a3eccb2cdbd6174ae63f83b1ca15f97/patches/openamsm/0007-ssm-n1-modify-parse.patch#L60-L77) 直接调用 `ogs_nas_5gsm_decode` | **从新 Skill-facing 1.6.0 exports 移除**，协议解析改由独立 Provider Codec READ，Owner mutation 接收经 Schema 验证的字段 | 确认不再有独立业务 READ Guarantee 需要保留；核对修改流程与调用链 |
| `SSM.PARSE_N1_RELEASE` / `mas.ssm.n1.release.parse` | [Owner `operations.yaml` §UE Release](https://github.com/odango-chan/env-openamsm/blob/d306b95a7a3eccb2cdbd6174ae63f83b1ca15f97/contracts/mas/operations.yaml#L332-L350)：`parse_n1=1` 输入、PSI/PTI/cause 解码字段输出；`ssm_ue.c` 路径；[补丁 0011](https://github.com/odango-chan/env-openamsm/blob/d306b95a7a3eccb2cdbd6174ae63f83b1ca15f97/patches/openamsm/0011-ue-release-pure-mas.patch#L64-L109) 直接调用 `ogs_nas_5gsm_decode`；[补丁 0022](https://github.com/odango-chan/env-openamsm/blob/d306b95a7a3eccb2cdbd6174ae63f83b1ca15f97/patches/openamsm/0022-ssm-parse-release-readonly.patch) 修正其只读 PTI 副作用边界 | **从新 Skill-facing 1.6.0 exports 移除**，0xD1 仅在正式 Codec Profile 已资格化后读取 | 确认实际补丁落点与最终运行路径仍一致、且不存在必要的纯业务 READ；若其中存在必要业务 READ，必须另提出仅接收 Codec Result 的新契约设计 |

在既定的事件 Capability 拆分及 Reconcile internal-only 排除后，新 Skill-facing Owner 的双移除**目标基数现确定为 22 Capability / 22 Callable**。这是 Owner 已记录的**公开接口设计选择**；具体 22/22 成员、机器 Schema/CLI/Golden、实际校验和正式 Release 尚未冻结/发布。不得直接修改历史 `v1alpha4` Source、Schema、ToolCatalog、已发布字节或以移除 Skill-facing exports 等同于删除 OpenAMSM 内部解码/handler。Receipt Query 和业务 mutation 维持现有 Owner 语义。

**下一步门禁：**由 env-openamsm Owner 在目标仓逐项记录两个 Parser 的保留/移除签认和真实 handler 证据；若都签认移除，才可按正式获批准的设计派生独立 **1.6.0** 公共 Package Publisher 源与负例测试（双向一对一、事件拆分、Reconcile 不公开、原始 NAS 不进入 Owner READ）；若有任一项需保留，先回 Next 设计收敛合法的 Codec Result-only 业务 READ，重新核算基数后再发布。Owner 新 Package 的产品 AC、正式 Release、编译器链接和端到端运行继续 **NOT_RUN / BLOCKED**。

## 0. 本轮设计评审入口（2026-11-26）

本 SR 已提交 [Issue #12](https://github.com/odango-chan/ca-agent-next/issues/12) 的中央设计审查；**主状态 `DRAFT` 与设计 `REVIEW_REQUESTED` 独立，实施 READY/产品 PASS 均未获得**。新语言架构见 [SR-029](SR-029-Capability-first-Skill作者接口与Callable一对一绑定.md) 和 [PR #45](https://github.com/odango-chan/ca-agent-next/pull/45)。

- **本轮审查重点：**核查 MAS Owner 发布者、Schema/Evidence/Callable 导出闭包、正式包可复现性及 Compiler Link 输入。
- **未发布/未证据项：**原方案针对 v1alpha4 Owner source / Compiler v2.1.0 Development Package；新 CA-SL 1.6.0 的公开 Capability↔Callable 一对一及新版 Bundle 必须重新发布，不能沿用旧 Bundle 作新正例。
- **统一目标：**CA-SL **1.6.0 ONLY**；Skill-facing 只有 Capability ID，公开 Capability↔Callable 严格双向一对一；旧语言、Compiler DTO、Artifact、Bundle、别名、fallback 与迁移兼容均禁止。旧源 Schema/fixture/发布身份只用于只读历史审计；新机器契约由发布者冻结，不得自行猜测。
- **评审退出：**逐项核查范围/非目标、外部契约、失败语义和 AC；外部新合同未发布为 `BLOCKED`、产品未运行为 `NOT_RUN`。在独立评审通过前不得向 Harness 交付实施提示词。

## 1. 目标仓与基线

- 目标仓：`odango-chan/ca-client-tools`，目标分支 `main`，审计基线 `7bcb2614aa3615d8358df31eecefd0909e894e40`。
- Owner source：`contracts/owner/openamsm-mas/v1alpha4`；source tag `v1.2.0` 对应 Revision `fc44c3a745c68443fcfb12054c7eadf0ed7cc3f7`；source buildIdentity `sha256:ac834080f31ff0fa91b9eb846fa47c889a94837fc1f37ec2034190e4e83085c0`。
- 历史审计：此前 main 与 v1.2.0 tag 的 Owner source 目录 59 个文件（manifest + 58 artifacts）逐个 blob 相同；此结论固定于当时 SHA，不代表本轮已核验的新版 Owner 1.6.0 发布。
- 当前 `manifest.json` 的 `operations` 有 25 个已发布 contracts，`notPublished` 另列 7 个旧 Callable；这与 Provider 内部 Catalog 的 8 个 legacy typed callables 是两套不同清单。

## 2. 目标与规范契约

本 SR **仅定义新 CA-SL 1.6.0 MAS Owner Interface Package Publisher**，目标仓仍为 `odango-chan/ca-client-tools`，由 Owner `env-openamsm` 冻结其权威 Skill-facing Capability contracts 与新发布来源；Compiler 正式 Bundle/Runtime Artifact 由 SR-013/027 分别负责。本 SR 不在 Next 或 Studio 本地转换旧 Package。

### 2.1 新发布契约（需 Owner/Compiler 正式冻结）

- 唯一语言目标 **CA-SL 1.6.0**，Next 权威规范 v0.2.14 状态回填与 ca-skills 正式 `ca-sl-1.6.0` Release 的唯一 `languageTarget=connectionagent.io/v1.6.0` 已核对；**不得再由 Compiler/Owner Publisher 重新选择机器标识**。但 **Owner 新 Interface Package** 的 `apiVersion`、Schema/文件名、Publisher package `version`、Builder CLI、Golden/Release **仍须另行发布并实证互操作**；不得假定旧 `connectionagent.io/v1alpha5`、`interface-package/v1alpha1`、旧 `1.0.0` 仍合法，也不能把语言 Release 当作 Owner 已发布接口。
- 目标 Owner Skill-facing Capability ↔ 公开 Callable 严格双向一对一；**最终公开基数已由 Owner 决定固定为 22/22**：两项历史 N1 Parser `SSM.PARSE_N1_MODIFY`、`SSM.PARSE_N1_RELEASE` 已在 [Owner #30](https://github.com/odango-chan/env-openamsm/issues/30#issuecomment-7264986155) 分别记录 **从新公开导出移除**的正式设计决定，因此新 Owner Publisher 的公开成员固定为 **22/22**。一项移除/一项改造 23/23、双业务 READ 24/24 等历史评审情景保留作反例/设计比较，**不再是当前待选择方案**；最终 22/22 的实际机器成员仍须在 Publisher 源、Schema 和 Golden 中冻结验收。其他导出变化重新计数。**历史 25 个 Owner ToolCatalog contracts / 24 Capability IDs 与 25 memberships 仅供只读审计**，不能当作 1.6.0 正式发布合同。`MAS.RECONCILE` 仅 Runtime Coordinator internal-only，不属于 Skill-facing Capability；不得作为 NAS/NGAP Codec fallback。详见 [SR-029 §3/§6](SR-029-Capability-first-Skill作者接口与Callable一对一绑定.md)。
- 原 `mas.se.events.emit` 一对二（`SE.EMIT_EVENTS`、`SE.EMIT_RELEASE_EVENT_C`）必须拆为 `mas.se.establishment-event.record` 和 `mas.se.release-event-marker.write`：Input Schema、Effect、Evidence Guarantee 分开保留，不能伪合并为一种动态 Callable。
- `MAS.RECEIPT_QUERY` 是可对 Skill 授权的 READ Capability/Callable；`MAS.RECONCILE` 虽保留 Owner ToolCatalog/Runtime Bindings，但任何普通 Skill/LLM/Studio 补全不得将其当作公开 Capability。所有公开 Callable 都应恰好有一个 Capability，只有 Reconcile 这类明确 internal-only callable 被排除于公开双射。
- Owner 权威发布应明确每个 Capability 的全局 ID、唯一 Callable ID、kind、Effect、输入/输出 Schema、Evidence / Receipt/Commit Proof 描述和 Owner identity。Publisher 只验证并输出 Owner 已冻结的事实；不能由 ca-client-tools 根据旧数组猜测新 Identity/Schema、生成新业务语义或改变 Owner guarantee。
- 不引入生产 Trust Registry/Admission/签名，也不依赖额外包级 SHA-256 机制；若正式新版 Package Schema 自身规定逐文件完整性字段，则只依其 schema，不在 Next 发明新字段。

### 2.1.1 Owner 1.6.0 机器编码受限补充（2026-11-30）

> 状态：`LIMITED_MACHINE_ENCODING_REVIEW_PASS`。独立复核 [Review #6106092280](https://github.com/odango-chan/ca-agent-next/pull/161#pullrequestreview-6106092280)（`LIMITED_DESIGN_REVIEW_PASS`）；实现与发布见 `env-openamsm` PR #33 与 Release `owner-mas-1.6.0`。本小节冻结机器编码层：身份字符串、承载位置、成员派生映射、manifest 字段契约、DTO 结构 Schema 归属、校验与失败规则。不改变 22/22 成员集、Owner 业务语义、Effect、Input/Output Schema 内容或 Receipt / Commit Proof 语义。#86（Head `42a7fe2`，SR-025 v0.1.14）的限定认可**不覆盖本小节**。

**产物边界、DTO Schema 生产者与消费分工：**

- `env-openamsm` 发布 **Owner Contract Package**（`urn:openamsm:mas:tool-contracts` v`1.6.0`），并**随包发布其 `/2` DTO 结构 Schema**：`contracts/mas/v1_6_0/publication/tool-catalog.schema.json`、`capability-contracts.schema.json`、`evidence-guarantees.schema.json`、`manifest.schema.json`。Owner 是其 Package 文档结构的权威；这四份 Schema 是发布物的一部分，可离线校验。历史 v1alpha4 ToolCatalog/CapabilityContracts 结构 Schema 由 Compiler v2.0.2 提供并 vendor 于 Owner 仓，仅用于只读历史发布；1.6.0 不再复用其 `const …/v1alpha4`。
- `ca-client-tools` Publisher 读取 Owner Package 与上述四份 Schema，生成 Compiler Interface Package；Compiler 1.6.0 **不直接消费** Owner 原始 ToolCatalog/CapabilityContracts DTO，只消费 Publisher 生成的 Interface Package（其正式 Schema 由 Compiler `/2` 发布，见 [EC02 §5.1.1](../设计说明书/EC02-Compiler/Compiler设计说明书.md#511-中央冻结的-160-机器契约目标尚未发布)）。因此 Compiler 内**不存在** Owner `/2` 与 Provider `v1alpha4` 的双轨 dispatch：Provider/Owner 发布格式只在上游 Publisher 被读取，不进入 Compiler Parser。
- `/2` 是 **API 代际号**，不是包版本；包版本独立为 `1.6.0`。`$id` 使用 `urn:openamsm:mas:v2:`（沿用既有 `urn:openamsm:mas:v1alpha4:` 的 `v` 风格）；manifest 使用 `openamsm.mas-publication/v2`（沿用既有 `…/v1` 风格）。

| 契约项 | 1.6.0 唯一值 |
|---|---|
| Owner package stableId | `urn:openamsm:mas:tool-contracts`（保持） |
| Owner package version | `1.6.0` |
| ToolCatalog apiVersion | `connectionagent.io/toolcatalog/2` |
| CapabilityContracts apiVersion | `connectionagent.io/capability-contracts/2` |
| Owner publication manifest `schemaVersion` | `openamsm.mas-publication/v2` |
| `languageTarget` | `connectionagent.io/v1.6.0`，必须出现在 `manifest.json` 顶层 |
| 生成 Schema `$id` 命名空间 | `urn:openamsm:mas:v2:` |
| DTO 结构 Schema 位置 | `contracts/mas/v1_6_0/publication/{tool-catalog,capability-contracts,evidence-guarantees,manifest}.schema.json` |
| 历史 `v1alpha4` 树 | 冻结只读；不得改名、修改或重新标注为 1.6.0 |

**成员派生（唯一成员声明源 + 固定映射）：**

1. `contracts/mas/operations.yaml` 是唯一**成员**声明源（25 个 operation）；删除/拆分/排除规则、身份常量与 DTO 版本由本节固定表提供，生成器不得从历史数组推断新业务语义。
2. 公开成员恰为 22 Capability / 22 Callable：Reconcile → internal-only；两个 Parser → retired；`mas.se.events.emit` 1:2 拆为 `mas.se.establishment-event.record` → `SE.EMIT_EVENTS` 与 `mas.se.release-event-marker.write` → `SE.EMIT_RELEASE_EVENT_C`，各自保留原 Input Schema、Effect 与 Evidence Guarantee。
3. 三类成员机器划分，互不相交：**(i)** `operations[]` 22 公开；**(ii)** `internalOnly[]` 1（`MAS.RECONCILE`，保留于 ToolCatalog 共 23 contract，不进入 CapabilityContracts）；**(iii)** `retiredFromPublic[]` 2（两个 Parser，不进入 ToolCatalog、CapabilityContracts、evidence-guarantees 或 Schema 树）。
4. 除事件 Capability ID 与 Schema `$id` 命名空间外，其余成员的 kind、Effect、Input/Output Schema 结构与约束、guarantee、Receipt 绑定、commitProof 路径逐项沿用历史声明。

**母版与构建身份：**1.6.0 派生自 `env-openamsm@93d62b23bf2308fbe2836651cc8cfe2b4a4906f8`（PR #31 合并后 main）的 `operations.yaml`、`patches/` 与 v1alpha4 发布树（manifest blob `4f8f61d80516cad587523363bf8d85cd58e0e9fd`）；§1 的 `ac8340…`/`fc44c3a7` 与 SR-029 §2 的 `dc83ccb` 仅保留为该时点历史审计。`buildIdentity` 是 Owner 构建身份（upstream tree + patches），不随包成员变化；区分 1.6.0 与 v1alpha4 的是 `publicationDigest`、源 SHA 与 manifest 内容。

**manifest 字段契约（`openamsm.mas-publication/v2`）：**

| 字段 | 类型 | 必需 | 取值 / 约束 | 失败条件 |
|---|---|---|---|---|
| `schemaVersion` | string | 是 | const `openamsm.mas-publication/v2` | 不等 → `PUBLICATION_SCHEMA_INVALID` |
| `apiVersion` | string | 是 | const `connectionagent.io/toolcatalog/2` | 不等 → `PUBLICATION_API_VERSION_INVALID` |
| `languageTarget` | string | 是 | const `connectionagent.io/v1.6.0` | 不等 → `UNSUPPORTED_LANGUAGE_TARGET` |
| `release` | string | 是 | `YYYY-MM-DD` | 格式非法 → `RELEASE_DATE_INVALID` |
| `owner` | object | 是 | `id/product/version/upstreamCommit/upstreamTreeSha256`；`id` 非空 | 缺 `id` → `OWNER_ID_MISSING` |
| `package` | object | 是 | `stableId` 固定、`version` const `1.6.0` | 不等 → `PACKAGE_IDENTITY_INVALID` |
| `buildIdentity` | string | 是 | `^sha256:[a-f0-9]{64}$`；Owner 构建身份（upstream tree + patches），**不随包成员变化** | 不符 → `BUILD_IDENTITY_INVALID` |
| `publicationDigest` | string | 是 | 由 58 个 artifact 摘要按名字排序重算 | 不符 → `PUBLICATION_DIGEST_MISMATCH` |
| `operationCount` | integer | 是 | const `23`（ToolCatalog contract 总数，含 internal-only） | 不等 → `OPERATION_COUNT_INVALID` |
| `publicCount` | object | 是 | `{capabilities: 22, callables: 22}` | 不等 → `PUBLIC_COUNT_INVALID` |
| `operations` | array | 是 | 22 × `PublicMember`；`capability` 与 `callable` 各自唯一 | 基数/重复 → `PUBLIC_MEMBER_INVALID` |
| `internalOnly` | array | 是 | 1 × `InternalOnlyMember`；与 `operations`、`retiredFromPublic` 不相交 | 泄漏 → `RECONCILE_SKILL_FACING` |
| `retiredFromPublic` | array | 是 | 2 × `RetiredMember`；`decision` const `REMOVE_FROM_PUBLIC_1_6_0` | 缺/多/重复 → `RETIRED_MEMBER_INVALID` |
| `notPublished` | array | 是 | 7 × `NotPublishedMember`；不得与公开/内部/退役成员重复 | 重复 → `NOT_PUBLISHED_OVERLAP` |
| `artifactCount` | integer | 是 | const `58`（54 artifacts + 4 份 publication Schema） | 不等 → `ARTIFACT_COUNT_INVALID` |
| `artifacts` | object | 是 | 键集合 = 除 `manifest.json` 外全部文件；值为 `sha256:<64hex>` | 缺/多/不符 → `ARTIFACT_SET_INVALID` |

元素结构：

- `PublicMember` = `{capability, callable, kind:"operation", effect, guarantee, commitBasis, source, sourceCapability, transformation}`，全部必需；`transformation ∈ {preserved-from-historical-source, split-public-1-to-2-event-capability}`。
- `InternalOnlyMember` = `{callable, capability, kind:"operation", effect:"READ", reason:"runtime-internal-only", runtimeBinding, decisionUrl}`；`runtimeBinding` 是对象 `{source:"provider-runtime-bindings-sidecar", pointer:"commitProof.reconcile.bindingId"}`，仅声明解析位置，Owner 包内不新增 `bindingId`。
- `RetiredMember` = `{callable, capability, decision, decisionUrl, reason, sourceEvidence[]}`；`sourceEvidence[]` 为仓库相对 POSIX 路径字符串数组（≥1），指向声明源或补丁。
- `NotPublishedMember` = `{callable, reason}`；仅用于 7 个从未声明为合并 Scheme C 事务的 legacy callable。

**校验与失败语义：**

- 生成器在内存中完成：成员基数、双向 1:1、三类互斥、`$ref` 闭包、guarantee、Effect/Owner/Evidence、manifest 字段与 `artifacts`/`publicationDigest` 重算，并用随包发布的四份 DTO Schema 做 JSON Schema 校验。
- `--check` 对已提交树执行同一校验并要求逐字节一致；失败 exit 1，打印 `[FAIL] <reason>` 或 `[STALE] <path>`，且不写出任何产物。
- Fail-closed 扫描范围限 ToolCatalog、CapabilityContracts、evidence-guarantees、Schema `$id`/文件名与成员集合；`deployment-binding.patches[]` 中保留的构建 patch 名（含 `ssm-n1-modify-parse` 等）不在扫描范围，不得因此误报。
- 拒绝：旧 `v1alpha4`/`v1alpha5`/`interface-package/v1alpha1` 身份、缺 `languageTarget`、非 22/22、重复 Capability/Callable、悬空 `$ref`、Effect/Owner/Evidence 不一致、Reconcile 公开、旧 Parser 重新导出、公开成员的**输入字段名**为 `parse_n1` 或 `n1_sm`（`n1_sm_hex` 等 Build 输出不在拒绝范围）。

**确定性与发布：**

- 生成器 CLI 固定：`--declaration`、`--out`、`--check`、`--zip`；成功 exit 0，失败 exit 1。
- `publicationDigest` 固定格式：对 58 个 artifact 按 POSIX 路径升序逐行拼接 `<path>  <sha256:...>\n`（路径与摘要间两个空格），对拼接字节取 SHA-256 并加 `sha256:` 前缀。
- 重复构建：同一固定源在两个独立空目录必须产出逐字节相同的 **59 文件**；生成路径先在内存完成全部校验（含四份 DTO Schema），再写临时目录并原子替换，任何校验失败均零部分产物。
- ZIP 固定：条目按 POSIX 路径排序；时间戳 `SOURCE_DATE_EPOCH=315532800`（1980-01-01T00:00:00Z）；deflate level 9；权限 `0644`；无根前缀；重复构建 byte-identical。
- Release 在 **`env-openamsm`**：tag `owner-mas-1.6.0`，资产 `openamsm-mas-owner-1.6.0.zip` 与 `SHA256SUMS`；Release 说明记录源 SHA、`publicationDigest`、`buildIdentity`（Owner 构建身份，不单独区分版本）、两项 Parser 决定 URL 与验证边界。

**`pattern` 政策范围：**仅约束 22 个成员的 callable IO Schema（不输出 `pattern`，依据 CA-SL 1.6.0 G.4 profile）；`receipt.schema.json`、`deployment-binding.schema.json` 等非 G.4 校验路径的结构 Schema 不受此限，可继续使用 `pattern` / `allOf`。

**AC 归属：**AC-025-01～06 的 Owner 侧正负例由 `env-openamsm` 用随包 DTO Schema 与本地 unittest 实施；AC-025-07 仍依赖 Compiler 3.0.0 正式 `/2` Check/Build/Verify，AC-025-08 仍依赖 `ca-client-tools` 正式流水线；本小节不解除 07/08。

### 2.2 当前历史输入（仅审计，不满足新发布条件）

Owner `v1alpha4` source 的 `tool-catalog.yaml` 含 25 published contracts、旧 CapabilityContracts 为 24 IDs / 25 memberships；其 `manifest.json` 源 Revision、buildIdentity、53 Schema/25 Evidence 等统计只用来做**新旧语义差异核对**。Compiler v2.1.0 Development v1alpha1 的 `package.json`、`tool-catalog.yaml`、`capability-catalog.yaml`、`1.0.0`、`BuildDevelopment`/`VerifyDevelopment`、旧 bundle digest 属冻结历史，不是本 SR 1.6.0 Publisher 的正式输出或正例。

## 3. Owner/Publisher 交接与实现责任

1. **Owner（env-openamsm）发布输入：**先对两项历史 N1 Parser 分别完成正式签认，再冻结最终一对一 mapping、事件拆分的两个 Schema/Evidence identity、Receipt Query READ、Reconcile internal-only binding 及包来源身份；登记源仓 PR/SHA/正式契约版本。Owner 的业务语义与权威 Evidence 不允许由 Publisher 改写，也不得把 Owner Parser 改成 Codec fallback。
2. **ca-client-tools Publisher 校验：**精确读取 Owner 正式输入，按 Publisher 签认后的**实际成员数**验证 Capability↔Callable 双向一对一、无空/双成员、无重复 Callable、与公开 ToolCatalog export 一致；公开 Capability 不含 Reconcile，Owner Parser 不承担 Codec 解码；Schema 所需 $ref 可解析，Effect/kind/Evidence identity 与 Owner 一致。输入不符必须拒绝整个发布候选，不能自动补一项或删字段继续发布。
3. **输出：**按 Compiler Owner 正式冻结的 1.6.0 Interface Package Schema 打包，仅包含声明允许导出的 Package identity、Capability/Callable/Schema/Evidence 和闭包，复用既有统一发布流水线；**Package 不能由 Studio 包装或转换**，不输出 Owner Trust/Runtime 权限。版本与机器标识以批准的 Publisher release record 为准。
4. **消费：**Compiler 基于该 Package + Skill 显式依赖做 Capability→唯一 Callable 链接，并产出 1.6.0 Runtime Artifact；Skill Studio 通过新 ZIP Import/Lock 原样导入（SR-016）；Agent 只消费已发布 Bundle，不调用 Compiler。
5. **失败原子性：**任何 Schema 失效、发布输入身份不匹配、旧 languageTarget、重复 membership 或不兼容 Parser 均不产出可发布 Bundle。Publisher 的 Release 必须明确记录源 SHA、Compiler tag/API、Package version、目标资产和 Verify 证据；发布授权仍独立。

## 4. 依赖分类与停机条件

| 类别 | 依赖 | 阶段门禁 |
|---|---|---|
| 设计 | SR-029 Capability↔Callable 与本 SR 的包发布职责/验收 | 可先独立评审，不要求产品已有 Release |
| 实施 | env-openamsm Owner Parser 逐项签认后的最终一对一机器合同；ca-skills 正式 1.6.0；Compiler #62 新 Package/Link DTO | 真实 Publisher 实施时必须固定发布证据；否则 BLOCKED |
| 模块验收 | 目标仓一份合法的 1.6.0 Package 候选和负例、对应新 Compiler 验证器 | 仅在完成该 AC 时依赖，不能拿旧 v2.1.0 BuildDevelopment 冒充 |
| 系统集成 | SR-016 Studio MAS Example / Next E2E | 不作为本 Publisher 模块设计 READY 前置 |

如 Owner 不批准原 Capability 拆分、或拒绝排除 internal-only Reconcile，返回 SR-029 修改设计并重新独立评审，**不得自行对外发布一个“近似一对一”的包**。若新版 CLI/Schema 尚未发布，可准备测试矩阵与源差异审计，但不得发布资产或报告 AC PASS。

## 5. AC-025-01～08（新 1.6.0 独立验收）

| AC | 正/负输入与操作 | 预期 |
|---|---|---|
| AC-025-01 | 固定 Owner 新发布源 SHA、两项 Parser 分别作出的移除/纯业务 READ 签认、最终 Capability↔Callable 一对一 mapping、与历史 24/25 清单差异 | 有可复核 Owner 权威发布来源与两项独立 **REMOVE** 签认；**22/22 已由 Owner #30 固定**，23/23、24/24 仅保留为历史对照/负例；未按 22/22 生成或出现任一旧 Parser 即 fail-closed |
| AC-025-02 | 合法 1.6.0 Package ID/版本/Publisher/languageTarget 与旧 v1alpha5 / v1alpha1 反例 | 仅正式新 Schema 验证通过；旧/未知版本拒绝 |
| AC-025-03 | Schema/Evidence/Callable 闭包、引用完整性；缺 $ref、重复导出 | 合法闭包通过，丢失/重复任何成员 fail-closed |
| AC-025-04 | 22/22 双向一对一；覆盖旧一对二 `mas.se.events.emit`、一删一留/双保留（23/23、24/24 负例）、重复 Callable、Reconcile Skill-facing 与旧 Parser Codec fallback 反例 | 仅 22/22 且正确拆分的 1:1 Package 通过；未按 22/22、重复、一对多、Codec fallback 均拒绝 |
| AC-025-05 | 两个不同 Event Schema/Guarantee、Receipt Query/Receipt Proof、Reconcile 原始 invocation | 两种事件不能互换；READ 与内部 Reconcile 不混用 |
| AC-025-06 | 同一 Owner 输入重复构建 + 来源包缺失或损坏 | 输出稳定可重验；失败零部分可发布资产 |
| AC-025-07 | **正式新 1.6.0** Compiler Schema/Build/Verify 使用一个 Capability-first MAS synthetic Skill | 通过**唯一新 1.6.0 Compiler** 的正式 Check/Build/Verify 接口；历史 `build-development` / `verify-development` 不能算 PASS；记录精确命令、结果与诊断 |
| AC-025-08 | ca-client-tools 正式流水线发布、下载并复核新 Package | 记录授权 Release、资产路径、Owner SHA、Compiler API/tag、包版本、Verify 输出；无产品发布授权不得宣称通过 |

未冻结的准确字段/CLI/Schema 名称由目标 Owner 通过独立 Issue/PR 明确，不由 DeepSeek Harness 猜测。系统 EX/MAS E2E 和运行时 Owner Outcome 不在本模块 AC 之内。

## 6. 实施关联

| 项目 | 状态 |
|---|---|
| 目标仓 | 包装层 Publisher：`odango-chan/ca-client-tools`；Owner Contract Package 发布：`odango-chan/env-openamsm` |
| 设计 Issue | [Next #12](https://github.com/odango-chan/ca-agent-next/issues/12)、[Next #40](https://github.com/odango-chan/ca-agent-next/issues/40) |
| 新 Owner 1.6.0 发布与 Package 机器 Schema | Owner #30 已固定公开 22/22；[#32](https://github.com/odango-chan/env-openamsm/issues/32) 实施、PR #33 合并 `989e064…`；Release [`owner-mas-1.6.0`](https://github.com/odango-chan/env-openamsm/releases/tag/owner-mas-1.6.0) 已发布（59 files，asset sha256 `a4d5272b…99d027`）。`PRODUCT_VERIFIED` 仍未满足（AC-025-07/08 NOT_RUN） |
| 实施 Issue / PR / Commit | Owner 1.6.0 Package：[env-openamsm #32](https://github.com/odango-chan/env-openamsm/issues/32) / PR #33；包装层 Publisher：[ca-client-tools #45](https://github.com/odango-chan/ca-client-tools/issues/45) OPEN / TRACK / BLOCKED（依赖 Compiler `/2`）。历史 v1alpha5 Development [#43](https://github.com/odango-chan/ca-client-tools/issues/43) 已归档关闭，不构成 1.6.0 产品实施 |
| 验收 | AC-025-01～08 全部 NOT_RUN / 依赖正式发布部分 BLOCKED |

本 SR 的新规范性 §2～§6 已替换历史 v1alpha5 Development Publisher 方案。历史源输入可作为审计证据，不再构成新版本合法构建/消费路径；待正式设计评审通过、分类型依赖和对应 Publisher/Compiler 发布获得授权后，才提供针对可执行阶段的 Harness Goal。

### 6.1 历史 READY Publisher 与新 1.6.0-only 范围的边界

恢复分支旧 SR-025 v0.1.11 及 [ca-client-tools #43](https://github.com/odango-chan/ca-client-tools/issues/43) 对应 **v1alpha5 / Development 1.0.0** Publisher 设计，历史阶段曾为 READY；其固定源 59 个文件、127 项 exports、`BuildDevelopment`/`VerifyDevelopment`、release.yml 资产校验和 v1.2.1 候选仅保留为审计，不是本 SR 1.6.0 的合法实施入口、发布物或验收。已确认旧源对象的 byte/manifest 信息可用于差异取证；新项目必须取得正式 Owner Parser 决策、Publisher 机器合同及 Compiler #62，不能因历史 #43 已创建而宣称新实施 READY。

## 6.2 ca-schemas Registry mirror（2026-12-01）

Owner-generated MAS Contract v1.6.0 现有独立 Registry candidate：

- Package ID：`openamsm.mas.owner-contracts@1.6.0`。
- Package kind：`owner-contract-bundle`；Lock：`package-artifact-lock-v1`，不复用 OpenAPI Source Lock v1。
- Owner source：`odango-chan/env-openamsm@989e064cc02d4851d1e334a226bbcfd37524d5a3`。
- OpenAMSM product version：`2.8.0`；CA-SL `languageTarget=connectionagent.io/v1.6.0`。
- Owner package stable ID：`urn:openamsm:mas:tool-contracts`。
- Consumer package includes 58 Owner artifacts plus the exact Owner `manifest.json`；Registry `manifest.yaml` 不进入 ZIP。
- 静态内容：22 public Capability / 22 Callable（双向一对一）；ToolCatalog 23 个 contract（22 public + 1 Runtime Internal-only Reconcile）；7 个 legacy operation not-published。
- Owner declaration / generator 固定为 `contracts/mas/operations.yaml` 与 `contracts/mas/publish_v1_6_0.py`；历史 v1alpha4 是 Owner 源声明的历史输入，不代表发布 v1alpha4 consumer package 或运行时兼容。

ca-schemas PR #2 的 CI [#46570364277](https://github.com/odango-chan/ca-schemas/actions/runs/46570364277) 已通过 Owner package Lock / Git Blob / byte length、Owner manifest artifact SHA-256、CapabilityContracts / ToolCatalog / Evidence Guarantees schema 校验和 deterministic archive。Registry mirror 当前仍为 candidate；`rights_status=review-required`、`release_enabled=false`，没有创建正式 GitHub Release。

**边界不得混淆：**

1. 本包是 Owner Contract Bundle，不是 SR-030 的 Compiler Schema-only Interface Package。它不能替代 Compiler Owner 正式 Package Schema / Build DTO Schema / Manifest Golden / API `/2`。
2. 本包的 22 个 MAS Capability / Callable 是 Owner 实际提供的 CA-SL 执行契约。
3. SR-033 的 16 个 3GPP Nsmf Operation Capability Inventory entries 是另一份 CA-owned 非可执行目录，8 implemented / 8 `[NO_IMPLEMENTATION]`；不进入 MAS CapabilityContracts，也不自动生成 Callable。
4. 3GPP Original、CA-derived OpenAPI Source Bundle、MAS Owner Contract Bundle、3GPP Capability Inventory 必须使用独立 Package ID、版本和 Lock schema。

### 历史 Publisher 源清单和逐 export 身份审计（非新版产品接口）

- 当前 main 与 v1.2.0 tag 的 Owner source 目录 59 个文件（manifest + 58 artifacts）逐个 blob 相同；`manifest.json` Git blob 固定为 `dff8136f7dc48b83bbc09d08ed0340f2c9a6ae72`，`buildIdentity` 固定为 `sha256:ac834080f31ff0fa91b9eb846fa47c889a94837fc1f37ec2034190e4e83085c0`。当前 main HEAD 晚于 source Revision，但 59 个 blob 无差异；Publisher 不得错误要求整个 checkout HEAD 等于 source Revision，而应固定校验 manifest blob/buildIdentity 与 58 个 artifact digest。

`package.json.exports[]` 按每个身份逐项生成，不是每种 kind 只生成一个聚合记录：CallableCatalog 的 `id` 精确等于对应 `spec.contracts[].id`，CapabilityCatalog 的 `id` 等于 `capabilities[].id`，EvidenceDescriptor 的 `id` 等于顶层 fact ID，Schema 的 `id` 等于原始 JSON Schema `$id`；每项 `path` 指向其所在的原始或生成文件。相同 kind 下不得有重复 `id`，导出集合与来源集合必须双向相等。

上述 export ID 的来源/生成原则属于当时的 Development Interface Package 静态取证。新 **CA-SL 1.6.0** 的 Package Schema、版本与签认成员数必须由 Owner Publisher/Compiler #62 重新冻结，不能把此历史映射作为新包的机器 Schema 或自动迁移规则。

## 修订记录

| 日期 | 版本 | 修订者/模型 | 章节 | 修改内容 | 原因 | 关联 |
|---|---|---|---|---|---|---|
| 2026-11-25 | 0.1.0 | GPT-6.2（ChatGPT） | §1～6 | 新增 ca-client-tools MAS Owner Development Interface Package Publisher 独立实施 SR；固定 Owner source、25/24/25/53 exports、127 exports、56 payload files、Compiler Build/Verify gate 和 Release 集成；记录 SemVer 映射待用户确认。 | 见修改内容列（历史合并记录） | IR-006 · F03.05 · F09 · SR-015 · SR-016 · SR-024 · Issue #12 |
| 2026-11-25 | 0.1.1 | GPT-6.2（ChatGPT） | §2～7 | 补齐 AC-025-01～08，明确 package.version SemVer 决策门槛、导出闭包、负向测试和既有 Release 流程 ；让 ca-client-tools Publisher 达到可评审、可执行的 SR 粒度；不在决策确认前生成实施提示词 | 见修改内容列（历史合并记录） | Issue #12；F03.05；F09；SR-015、SR-016、SR-024 |
| 2026-11-25 | 0.1.2 | Codex / GPT-6 | 正文 | §2、4～6 固定 MAS 包身份，解除 Publisher 对下游 Studio 的循环前置 | 见修改内容列（历史合并记录） | Issue #12 SR-025 |
| 2026-11-25 | 0.1.3 | Codex / GPT-6 | 正文 | §6 明确发布者独立验收输入；同步所引权威设计版本；清理重复基线指针 | 见修改内容列（历史合并记录） | Issue #12 SR-025 |
| 2026-11-25 | 0.1.4 | Codex / GPT-6 | 正文 | AC-025-07 固定 v2.1.0 真实 CLI 和复验输入；同步本轮受影响的现行设计依据 | 见修改内容列（历史合并记录） | Issue #12 SR-025 |
| 2026-11-26 | 0.1.5 | Codex / GPT-6 | 见本行变更 | 同步设计依据到本次复审的修订版本 | 见修改内容列（历史合并记录） | Issue #12 |
| 2026-11-26 | 0.1.6 | GPT-6（ChatGPT） | 文档头、§0、设计依据 | 提交设计待评审、明确新旧契约/验收隔离并保留 DRAFT 主状态 | 见修改内容列（历史合并记录） | Issue #12；PR #45；SR-029 |
| 2026-11-26 | 0.1.7 | GPT-6（ChatGPT） | 目标合同、实施 AC 和旧版留档 | 原旧 v1alpha5 Development Publisher 实施与验收全部替换为 1.6.0 Owner 24/24 能力映射、验收及分类型依赖 | 见修改内容列（历史合并记录） | Issue #12/#40；SR-016/025/029；PR #46 |
| 2026-11-26 | 0.1.8 | GPT-6（ChatGPT） | 设计依据与新版本路径 | 刷新 1.6.0 正式目标设计引用：v0.4.0→v0.4.1、v0.3.10→v0.3.11、历史 F09 §4.5→新 §5-9 | 见修改内容列（历史合并记录） | Issue #12/#40；PR #46 |
| 2026-11-26 | 0.1.9 | GPT-6（ChatGPT） | 文档头与 1.6.0 当前设计依据 | 修复 PR #46 Review Context 文档头检查及旧 Development Build 设计依据，更新新 Compiler/SR-013 正式入口 | 见修改内容列（历史合并记录） | Issue #12/#40；PR #46；CI #45837224652 |
| 2026-11-26 | 0.1.10 | GPT-6（ChatGPT） | 最终一致性复评 / 规范性描述 | AC-025-07 明确唯一新 1.6.0 Compiler，不混用 Development profile | 见修改内容列（历史合并记录） | Issue #12/#40；PR #46 |
| 2026-11-27 | 0.1.11 | Codex / GPT-6 | 文档头 | 统一中央权威文档的相对路径与版本 | 见修改内容列（历史合并记录） | Issue #12，PR #46 |
| 2026-11-27 | 0.1.12 | Codex / GPT-6 | 评审状态 | 登记第二轮限定范围及外部依赖 | 见修改内容列（历史合并记录） | Issue #12，PR #46 |
| 2026-11-27 | 0.1.13 | GPT-6（ChatGPT） | 修订记录 | 修复修订记录表空行与版本顺序，完整保留历史条目 | 处理 R3-LEDGER-01，确保历史修订可连续审计 | Issue #12；PR #46；Review #6082541121 |
| 2026-11-27 | 0.1.14 | GPT-6（ChatGPT） | 文档头、评审状态、修订记录 | 将第三轮独立模型 Review #6082541121 的限定结论替换不可访问的第二轮评审登记 | 中央 Publisher 设计认可不代表 Owner 新机器契约、Package 或 Release 已发布 | Issue #12；PR #46；Review #6082541121 |
| 2026-11-27 | 0.1.15 | Codex / GPT-6 | 文档头 | 登记限定设计已认可，等待直接依赖及 AC 范围 | 按单项独立评审推进 | Issue #12、#86；PR #46 |
| 2026-11-26 | restore-0.1.6（历史分支） | GPT-6.2（ChatGPT） | §1～§7 | 独立评审并固定 Owner source manifest blob/buildIdentity 与 59 文件内容基线；明确 127 项 export ID 生成规则、v1alpha5 与未来 v1alpha6 边界、单根 MAS Receipt Query Build/Verify 正负 fixture、release.yml checksum/asset gate；状态提升 READY | 消除源 Revision 与目标 checkout HEAD 的歧义，补齐 Harness 所需的 export identity、最小正例和发布步骤；避免未来 Capability-first 设计静默改变当前 v1alpha5 Publisher 输出 | Issue #12、Next #40；IR-006；F03.05 v0.3.9；F09 v0.3.8；SR-015、SR-016、SR-024；Compiler v2.1.0 |
| 2026-11-26 | restore-0.1.7（历史分支） | GPT-6.2（ChatGPT） | §7 | 创建并关联 ca-client-tools 实施 Issue #43；明确 SR-025 已 READY、目标仓实施尚未开始 | 完成 SR READY → 目标仓 Issue 的治理交接，不提前声称代码或发布已实施 | IR-006；SR-025；ca-client-tools #43 |
| 2026-11-27 | restore-0.1.8（历史分支） | GPT-6.2（ChatGPT） | §1、§7 | 将 SR-025 v0.1.7 READY 设计基线及 ca-client-tools #43 OPEN 状态纳入恢复分支；重新核对目标仓 main `7bcb261` 与 Issue #43，未发现 Publisher 已实施证据 | 恢复此前未进入恢复分支的有效设计修订，同时明确本轮仅做文档整合，不宣称实施或发布完成 | Issue #53；Issue #12；IR-006；ca-client-tools #43；F03.05 v0.3.9；F09 v0.3.9 |
| 2026-11-27 | restore-0.1.9（历史分支） | GPT-6.2（ChatGPT） | §1、§3、§7 | 将 F09 设计依据更新至 v0.3.11；将未来 Capability-first 方向统一表述为 CA-SL 1.6.0 NOT_RELEASED、准确 languageTarget 待正式冻结；保留当前 v1alpha5 + Owner v1alpha4 Publisher 输入 | 消除未冻结的 v1alpha6 机器版本猜测，避免未来设计污染当前 READY Publisher 契约 | Issue #53；Issue #40；PR #45；SR-029；F09 v0.3.11；ca-client-tools #43 |
| 2026-11-27 | restore-0.1.10（历史分支） | GPT-6.2（ChatGPT） | 文档头 | 将 F09 §4.5 权威设计引用更新至 v0.3.12 | 保证 Publisher 输入契约引用当时的 F09 版本，不改变 SR-025 READY 与当前 v1alpha5 + Owner v1alpha4 发布输入 | Issue #53；F09 v0.3.12；SR-025；ca-client-tools #43 |
| 2026-11-27 | restore-0.1.11（历史分支） | GPT-6.2（ChatGPT） | 文档头 | 将 F09 §4.5 权威设计引用更新至 v0.3.13 | 保持 Publisher 与 F09 最新正式设计版本一致；SR-025 READY、当前 v1alpha5 + Owner v1alpha4 输入和 package version 1.0.0 均不变 | Issue #53；F09 v0.3.13；SR-025；ca-client-tools #43 |
| 2026-11-28 | 0.1.16 | GPT-6（ChatGPT） | 文档头、§1～6、修订记录 | 合并 #46 新 1.6.0 Owner Publisher 架构与恢复分支历史 Development READY/固定源记录；Parser 22/22/24/24 仅条件候选，正式数量需 Owner 签认，保留 Codec 唯一解码与新 Compiler #62 门槛 | 避免把已合 #45 后的历史 Development Publisher 意外激活为 1.6.0 产品路径 | Issue #12；#40；#113；PR #45；#46 |
| 2026-11-28 | 0.1.16-integration-2 | GPT-6（ChatGPT） | 历史固定源、修订记录 | 补齐恢复分支不可变 Owner manifest/blob/buildIdentity 与逐 export 身份规则；标明仅历史 Development Package 审计 | 保存 Owner 来源可追溯性且不绕过两个 N1 Parser 正式签认 | Issue #12；#40；#95；#113；PR #45；#46 |
| 2026-11-28 | 0.1.17 | GPT-6（ChatGPT） | §2.1、AC-025-01/04、修订记录 | 补齐 Owner 两项 Parser 分别签认的双移除、混合、双保留和未签认矩阵 | 让 Publisher 依据 Owner 实际冻结成员数验收，不强制不存在的固定 24/24 契约 | Issue #12；PR #46；Review #6095143611 |
| 2026-11-28 | 0.1.17 | GLM-5.3（DeepSeek Harness） | 修订记录 | 将 6 列历史修订表统一为 7 列标准结构 | 关闭 R3-LEDGER-01 残留 | Issue #12；PR #46；Review #6082541121 |
| 2026-11-28 | 0.1.18 | GPT-6（ChatGPT） | §1 设计引用、§3 languageTarget、修订记录 | 与 Next 已定 CA-SL v0.2.10 / Compiler v0.2.22 对齐 languageTarget=connectionagent.io/v1.6.0；更新 F03.05/F09/EC02 正式设计引用，不影响 MAS 两项 Parser 独立签认与 Publisher 正式 Schema/CLI/Release 阻塞 | 不让 Owner 实施环节重选已冻结版本，也不把语言值冻结虚报为新的 Interface Package 已发布 | Issue #40/#50/#86/#113；SR-025/029；PR #115 |
| 2026-11-30 | 0.1.24 | DeepSeek Harness | 文档头、§2.1.1、§6、修订记录 | 回填 §2.1.1 独立复核 PASS（#6106092280）与 Owner 1.6.0 Package 正式 Release（tag `owner-mas-1.6.0` → `989e064`，22/22，59 文件，asset sha256 `a4d5272b…99d027`）；G0-05 转 PRESENT；Publisher #45 仍 BLOCKED 于 Compiler `/2` | 区分 Owner 发布（PRESENT/RELEASED）与 Publisher/Compiler 产品 AC（NOT_RUN），避免把 Owner Release 当作产品验收 | Next #153/#136；SR-013/029；Owner #30/#32；PR #33；ca-client-tools #45 |
| 2026-11-30 | 0.1.23 | DeepSeek Harness | 文档头、§2.1.1、§5、修订记录 | 新增 Owner 1.6.0 机器编码受限补充：冻结 ToolCatalog/CapabilityContracts `/2` 身份与 Owner 发布的四份 `/2` DTO 结构 Schema、Owner package `1.6.0`、manifest `openamsm.mas-publication/v2` 字段契约、`languageTarget` 承载、Schema `$id` `urn:openamsm:mas:v2:`、三类成员机器划分（公开/internal-only/retired）、`pattern` 范围、确定性 59 文件与 ZIP/Release 身份；同步 22/22 已固定措辞 | 关闭 P1：`/2` DTO Schema 生产者与 manifest 字段编码有明确归属；同时消除“数量未冻结”的历史表述 | Issue #113/#153；SR-018/029；EC02；Owner #30/#31；ca-client-tools #45 |
| 2026-11-30 | 0.1.22 | GPT-6（ChatGPT） | 文档头、§6 | 将新版 1.6.0 Owner Publisher 唯一目标仓实施 Issue #45 绑定到中央 SR-025，旧 v1alpha5 Development #43 归档，保留产品 BLOCKED | 防止新版 Owner 22/22 实施误走 Compiler v2.1.0 / v1alpha5 历史入口，不把追踪 Issue 当完成证据 | Next #153；ca-client-tools #43/#45；Owner #30/#31 |
| 2026-11-30 | 0.1.21 | GPT-6（ChatGPT） | 文档头、§0.1、§2.1 | 按 Owner #30 有来源的双 Parser 独立去留决策，固定 22/22 为**公开接口设计目标**；仍需源仓 Publisher 实施、真正本地测试和正式 Release | 解锁成员设计选择但不冒充 G0-05 Package PRESENT 或产品 AC PASS | Owner #30/#31；Next #153/#159 |
| 2026-11-30 | 0.1.20 | GPT-6（ChatGPT） | §2.1、文档头 | 明确语言唯一标识已由 ca-skills 正式发布，Owner Interface Package 的版本、Schema、CLI、Release 仍另行冻结 | 避免“语言已发布”与 §2.1 旧设计候选时点混同，保留 Owner G0-05 阻塞 | Next #153/#159；Owner #30/#31 |
| 2026-11-30 | 0.1.19 | GPT-6（ChatGPT） | 文档头、§0.1 | 回填 ca-skills 正式 1.6.0 Release 身份，基于 Owner 当前 operations.yaml 逐 Parser 建立双移除 22/22 候选与签认门禁 | 将已解除的语言发布阻塞与仍缺的 Owner 正式裁决/1:1 Package 严格分离 | Next #153/#113；ca-skills #90；SR-025/029 |
| 2026-12-01 | 0.1.25 | GPT-6.2（ChatGPT） | 文档头、§6.2、修订记录 | 登记 MAS Owner Contract v1.6.0 在 ca-schemas 的独立 Registry mirror；明确它不是 Compiler Interface Package，也不是 3GPP Operation Inventory | 使 MAS 版本可独立发现与固定，同时保留 Compiler `/2` Publisher 的独立门禁 | ca-schemas PR #2；CI #46570364277；SR-030/031/033；Issue #177 |
