# PR #146 Round 3 独立设计评审

- **Review Round:** 3
- **Repository:** odango-chan/ca-agent-next
- **PR:** #146（OPEN；GitHub `isDraft=false`；`mergeable=MERGEABLE`、`mergeStateStatus=CLEAN`；本轮不合入、不标 ready）
- **Base SHA:** `6fe0b8c1fa3afac14d5e5bcf1fedd0bf51aa27dd`（main）
- **Head SHA:** `ba3c7889d0e2cdb5c926f8e85d867eafca28ae5c`（`git rev-parse HEAD`；短 SHA `ba3c788`；以 `ba3c788` 开头，已核对完整 SHA）
- **Round 1 Head:** `acc8b46bbb86dbad5f74f00136ddc42b001aa960`
- **Round 2 Head:** `096e79805b7d73f43e5850859009eb4caba264bf`
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017；独立全新上下文，未撰写本 PR 任何文档，未参与作者侧结论或本轮上下文）
- **Review time:** 2026-11-29（Asia/Shanghai）
- **Worktree:** `/private/tmp/ca-pr146-r3`，分支 `review/pr146-r3`
- **Scope:** 复评 Issue #103 的 AC-017-02 设计输入闭合；固定快照上的 F06 v0.3.12 §4.1/§4.2、SR-017 v0.2.22 §11、SR-009 v0.2.18、SR 总索引 v0.3.105；对照 F05 v0.4.19 §8～§10、F03 v0.3.15、Plugin IPC v0.2.10 §5、固定 TS29502/TS29571 OpenAPI 与目标仓固定 SHA。
- **Independence:** 本轮只读取固定 Base/Head、GitHub PR/Issue 记录、固定 OpenAPI 与目标仓 API，不读取作者侧对话，不改产品代码，不参与结论预写。评审模型与作者修订记录中的模型标识相同（`deepseek-v4.1-flash-1017`）；独立性基于全新上下文与未参与撰写，若治理要求模型异源，应由治理方另行判定。只审 `6fe0b8c..ba3c788` 的文档变更；不合入、不标 ready、不授权目标仓实施。

## 1. 快照、门禁与 CI 证据

| 项目 | 命令/来源 | 结果 |
|---|---|---|
| Head 完整 SHA | `git rev-parse HEAD` | `ba3c7889d0e2cdb5c926f8e85d867eafca28ae5c`（以 `ba3c788` 开头） |
| Base 完整 SHA | `git rev-parse 6fe0b8c1fa3afac14d5e5bcf1fedd0bf51aa27dd^{commit}` | `6fe0b8c1fa3afac14d5e5bcf1fedd0bf51aa27dd` |
| Base 是 Head 祖先 | `git merge-base --is-ancestor 6fe0b8c HEAD` | yes |
| PR 提交数 | `git rev-list --count 6fe0b8c..ba3c788` | 3（`acc8b46`、`096e798`、`ba3c788`） |
| Round 2→Head 范围 | `git diff --stat 096e798..ba3c788` | 4 文件，+36/−33，均 docs |
| 累计范围 | `git diff --stat 6fe0b8c..ba3c788` | 4 文件，+252/−46，均 docs |
| 工作树 | `git status --short` | 空（clean，写入 Artifact 前） |
| 单元门禁 | `PYTHONPATH=/private/tmp/ca-pr146-r3/src .venv/bin/python scripts/unittest_gate.py --output-dir /private/tmp/ca-pr146-r3-gate` | **620/620 passed，0 failures/errors/skipped，overall_exit_code=0**；host 52/52、plugin 93/93、review-context 86/86；`summary.json`/`total.json` 已复核 |
| 评审工具 | `PYTHONPATH=... python scripts/review_context.py --help` | exit 0，usage/参数正常输出 |
| 空白检查 | `git diff --check 6fe0b8c..ba3c788` | exit 2：仅 SR-017:7、SR-017:18 两行行尾双空格（Markdown 硬换行；其中 :7 为本轮改写的状态行，属既有格式约定，非代码/门禁失败） |
| PR CI（head `ba3c788`） | `gh pr view 146 --json headRefOid,statusCheckRollup` + `gh api .../commits/ba3c788/check-runs` | Python Toolchain Policy ×2、Generate review context ×1、Trusted SR-003 SHA provenance、Python Lock Consistency ×2 均 **SUCCESS**；Bootstrap Policy Check ×2 **SKIPPED**；另一条较早的 Generate review context 为 **CANCELLED**（13:00:30Z，被同 SHA 13:00:48Z 的 SUCCESS 运行取代，非失败） |

门禁输出中的 `TRUSTED_SHA_FAIL_CLOSED: ValueError: MERGE_GROUP_NOT_QUALIFIED` 是本地非 merge-group 环境下的 provenance fail-closed 提示，不是测试失败；`overall_exit_code=0`、620/620 与逐 suite exit_code=0 已由 `summary.json` 复核。

## 2. 独立核验的固定来源事实

| 事实 | 文档声明 | 本轮实际核验 | 结论 |
|---|---|---|---|
| OpenAPI commit | `env-openamsm@dc83ccbf5be54dcc7112dd43ba95ea6fa5975550` | GitHub contents API 在该 ref 读取成功 | 一致 |
| TS29502 path | `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29502_Nsmf_PDUSession.yaml` | 路径存在，203425 bytes | 一致 |
| TS29502 blob | `3572be0315a782691ce8b5546b7bc1d5b22fcd64` | API `.sha` = `3572be0315a782691ce8b5546b7bc1d5b22fcd64` | **一致** |
| TS29571 blob | `e09e9bb4aef0cf24aee008da06b1ef0023475efb` | API `.sha` = `e09e9bb4aef0cf24aee008da06b1ef0023475efb` | **一致** |
| OpenAPI 版本 | OpenAPI 3.0.0 / `info.version=1.4.0`（TS 29.502 V19.5.0） | 文件内容一致 | 一致 |
| Create requestBody | 只有 `multipart/related`，`properties.jsonData` `$ref` `SmContextCreateData` | `requestBody.content` 仅 `multipart/related`；`jsonData` `$ref` 正确；另有 N1/N2/N2 Ext1 binary 属性 | **一致** |
| Update requestBody | `application/json` 直接 `$ref` `SmContextUpdateData`；multipart 经 `properties.jsonData` | 两者均存在且 `$ref` 正确 | **一致** |
| `contentId` 归属 | `RefToBinaryData.contentId` 在 TS29571，描述为“Content-ID header 的值” | TS29571 `RefToBinaryData` 有 `required:[contentId]`，描述为“value of the Content-ID header of the referenced binary body part” | 一致 |
| N2 enum | 三种 completion + 其余已知值（CFM/NTY/MOD_IND 等）+ 前向兼容自由字符串 | `N2SmInfoType` 为 26 值 enum + 自由字符串 `anyOf`；三种 completion 拼写正确；CFM/NTY/MOD_IND 存在 | 一致 |
| Update 字段可选性 | `n1SmMsg`/`n2SmInfo`/`n2SmInfoType`/`n2SmInfoExt1`/`n2SmInfoTypeExt1` 均可选；无 body `smContextRef` | `SmContextUpdateData` 无 `required`、无 `additionalProperties:false`；五个属性存在；无 `smContextRef` body 字段 | 一致 |
| 目标仓 main | `eb83c8f2e83dbcdc56b484126b2acf9e8f2a7397`，仅 README | API commit 存在 | 一致 |
| 目标仓 PR #1 | OPEN/Draft，head `8fc1cd2d2530f2fe792f6fe330d5a23c2fe98106` | API：open、draft=true、head 一致 | 一致 |
| 目标仓 PR #3 | OPEN/未合并，head `4232b20da09d54d88711523e02994c185573a963` | API：open、merged=false、head 一致 | 一致 |

未发现文档新增 3GPP 字段：wrapper 四键（`operationId`/`smContextRef`/`request`/`discriminator`）与 `n2.request`/`n2Ext1.request`/`n1.confirmation`/`n2.confirmation` 均明示为 Next 定义；`request` 原样保留固定 OpenAPI JSON。`0xCC`/`0xCD` 未被断言为已支持操作，只作为 unsupported 值示例。

## 3. R2-01 P1 专项复评

**结论：CLOSED（P1 已干净闭合）。**

| 检查点 | 证据 | 判断 |
|---|---|---|
| `delivery.result` 必须回显 `deliveryId` | F06:126 “**`delivery.result` 必须回显 Host 提供的 `deliveryId`**”；F06:231 “`delivery.result` 的 `deliveryId` 是唯一必须回显项，不算泄漏” | 明确 |
| `delivery.result` 禁止其他 Host 身份 | F06:126 禁 `runId`/`skillId`/`artifactRef`/`responseObligationId`/`responseChannelId`；F06:231、SR-017:189 同 | 明确，且与 IPC v0.2.10:118/:142、F05 v0.4.19:269/:271、SR-009 AC-009-05:62 一致 |
| `ingress.ack` 仍禁止 `deliveryId` | F06:235 allowlist 明确禁 `deliveryId`；SR-017:69 同；IPC:114/:140、F05:261 同 | 未被例外扩散，正确 |
| 是否残留“泄漏矩阵把必需 deliveryId 当泄漏” | SR-017:189 改为“`deliveryId` 必须回显，不计为泄漏”；SR-017:157 同；F06 §4.2.2/§4.2.7 均例外 | **无残留矛盾** |
| 是否残留“Plugin 生成 delivery 一律禁 Host 身份”的范围句 | F06:126 已删除“Plugin 生成的 ack/delivery”范围，改为分面表述（wrapper/discriminator/descriptor/ack 与 delivery.result 分开） | 已消除回归 |
| `delivery.dispatch` 瞬时接收边界 | F06:102/:126/:237、IPC:117、F05:269、SR-017:91 均为“瞬时接收、不持久化、不解释为 Run、不转发、不回传 obligation/channel” | 一致 |

**判断：** 实现/测试现在可以同时对 `ingress.ack` 断言“不含 deliveryId”，对 `delivery.result` 断言“精确回显 deliveryId 且不含其他 Host 身份”，不再与 IPC/F05/SR-009 冲突。R2-01 的 P1 解除条件已满足。

## 4. R2-02～R2-09 闭合复评

> 口径：规范性文本一致、可据以实现且无内部矛盾为 `CLOSED`；核心冲突已消但仍有实质歧义/残留不一致为 `PARTIAL`；原问题未解决或引入新冲突为 `NOT CLOSED`。

| R2 | 原严重度 | 复评状态 | 本轮证据与判断 | 新发现 |
|---|---|---|---|---|
| R2-01 deliveryId 回显 vs 泄漏矩阵 | P1 | **CLOSED** | 见 §3；F06:126/:231 + SR-017:157/:189 例外；ack 仍禁 deliveryId；无相反泄漏矩阵 | — |
| R2-02 request 内身份 vs 开放 request、`ingress.event.payload` 术语 | P2 | **PARTIAL** | 身份禁止范围已限定到 normalized wrapper/`discriminator`/descriptor/`ingress.ack`，并为 `delivery.result` 设独立例外；`request` 不再按身份字段拒绝（F06:126/:231）。但：①F06:126 仍把四键规范化对象称为 `ingress.event.payload`，而 F06:94 的 `ingress.event` IPC payload 是含 `responseChannelId` 的 8 字段 envelope；F06:188 的 `expected.event.json` 又把 `payload` 与 Artifact slots 分列；术语仍不唯一。②F06:231 只豁免“合法 3GPP 字段”，而 F06:143 要求 `request` 内未知/未来 OAS3 字段原样保留；固定 `SmContextUpdateData`/`SmContextCreateData` 无 `additionalProperties:false`，Peer 放入的 `runId` 等键在 OAS3 下也是合法额外属性，究竟“保留”还是“拒绝”仍可两读。 | R3-01 |
| R2-03 Content-ID 归一化主体 | P2 | **CLOSED** | F06:190 已改为“由 Plugin 的 multipart 解析层去掉”恰好一对尖括号并去可选前后空白；归一化 token 与 JSON `contentId` 逐字符相等，不折叠大小写、不做 percent/URL 解码、不补删字符；空/仅空白/不等/重复均 fail-closed。F06:187 的“测试 Host 按 `<contentId>` 构造 multipart”只是 fixture 构造，不再承担归一化；SR-017:43 的 Plugin 解析职责不再相抵。未新增 `negative-content-id-brackets` 专项负例，但规范化规则本身可执行，作为非阻断跟进（见 §8）。 | — |
| R2-04 continuation `n1`/`n2.confirmation` requiredness | P2 | **PARTIAL** | F06:175 已明确两 slot 均 `required:false`，由 Event schema 的 `anyOf`/`minProperties` 在运行期要求至少一路；`plugin.yaml` 的 `{slot,mediaType,required}` 静态结构确实不能表达 `anyOf`（IPC 包规范 §3），方向正确。但该行把约束放在 `schemas/update-sm-context.continuation.schema.json`（表中称 “payload”），而 F06:126 的 payload 是四键封闭对象，`n1.confirmation`/`n2.confirmation` 是 payload 之外的 Artifact slot（F06:94、F06:188）；F06:178 又说“上述 Schema”要声明 Artifact descriptor，F06:44 说 Event Schema 描述输入和 Artifact slots，三者对 schema 根范围的表述不统一。Next 现行 Host 对 `requestSchema` 只校验 `payload["payload"]`，Artifacts 另走 `artifacts[]`（`src/ca_agent_next/plugins/manager.py:865`、`:875`、`:880`），因此“在该 payload schema 内用 anyOf 要求 slot”按当前固定 Host 契约无法落地；也没有为 full Event envelope 另固定一个 schema 路径。结果：N2-only continuation 若只带 `request.n2SmInfoType`、不引用任何 part，F06 §4.2.3 只规定“有 part 必须有 type”的单向规则，§4.2.7 的 Content-ID 错配又要求已有 JSON 引用，零 Artifact continuation 没有被固定规则明确拒绝。另 F06:172 仍写 `n1.confirmation` 的 requiredness“由实际 operation profile 决定”，与单一 continuation declaration 的静态 requiredness 存在表述张力（同表 :175 已给出专门覆盖）。 | R3-01 |
| R2-05 CFM/NTY/MOD_IND、0xCC/0xCD 分类 | P2 | **PARTIAL** | F06:150 已把 CFM/NTY/MOD_IND、自由字符串与 `0xCC`/`0xCD` 归入稳定的 `N2_TYPE_UNSUPPORTED`/`N1_TYPE_UNSUPPORTED`，并明确不得映射为三类 completion、不得与 `0xC9`/`0xD1` 组合成新操作；F06:162 也改为 `N2_TYPE_UNSUPPORTED`。但拒绝矩阵仍未同步：F06:225 仍把“`0xD4` 与 N2 非 completion 同现”列在“新操作/continuation 冲突”，F06:226 又把 unsupported 列在“缺失/未知/不支持”；SR-017:183 同样列在冲突；SR-017:154 仍称 F06 §4.2.4 有“两个冲突分支”，而 §4.2.4 现为 1 个冲突 + 1 个 unsupported；F06:206 fixture 仍名 `negative-conflict-continuation-request-type`，F06:209 `negative-unknown-n2-type` 仍把“不属于固定分类集合”的已知 enum 值归为 unknown。`expected.reject.json` 仍只要求“稳定的设计拒绝类别”（F06:189），没有固定类别枚举，同一场景可被标成 conflict 或 unsupported。 | R3-02 |
| R2-06 SR-017 文档头 `PENDING_REVIEW` | P2 | **CLOSED** | SR-017:7 已改为“#103 设计增量 **REVIEW_REQUESTED**”；§0:23 同词；索引:65/:165 “阶段 REVIEW_REQUESTED（#103 设计增量）”。SR-017 全文已无 `PENDING_REVIEW`；`PENDING_REVIEW` 仅存在于本 PR 未改动的其他 SR 文件。 | PR 正文残留见 R3-04 |
| R2-07 SR-009 文档头/AC/§5.1 版本一致 | P2 | **PARTIAL** | SR-009:4 版本 `0.2.18`、:5 状态行“当前 v0.2.18”、:11 F05 v0.4.19/IPC v0.2.10、:61 AC-009-04 与 :69 §5.1 F06 v0.3.12 均已更新。但 :11 设计依据行仍写“F06 **v0.3.10** §2～5、§4.1、§13.7、§14”（无 §4.2），与同文 AC-009-04/§5.1 的 v0.3.12 §4.1/§4.2 跨版本；实现者可据文档头继续按 v0.3.10 实施，而验收按 v0.3.12。 | R3-03 |
| R2-08 F06/索引升版与版本唯一性 | P2 | **CLOSED** | F06:4 = `0.3.12`，修订表新增 :511 `0.3.12` 行，未改写 :510 `0.3.11` 历史行；索引:4 = `0.3.105`，修订表新增 :368 `0.3.105` 行，未改写历史行；`0.3.105` 仅出现于版本头与该一条修订行，无重复版本行。SR-017:141/SR-009 活动引用均指向 F06 v0.3.12；`v0.3.11` 仅留在 F06:510、SR-017:223、SR-009:154 的修订台账，属历史记录。索引与 SR-017/SR-009 活动条款无 `v0.3.104`/`v0.3.11` 残留活动引用。 | — |
| R2-09 PR 正文版本/Head/delta 准确性 | P2 | **PARTIAL** | 正文已把“变更”更新到 F06 v0.3.12、SR-017 v0.2.22、索引 v0.3.105，Round 2 段写明 Head `ba3c788` 与 SR-009 v0.2.18；Base/Head 与实际一致。但“变更”仍只列 F06/SR-017/索引 3 个文件，漏列实际被修改的第 4 个文件 SR-009 v0.2.18；同段又写索引“SR-017 阶段改为设计增量 **PENDING_REVIEW**”，与本轮索引:65 及 SR-017:7 的 `REVIEW_REQUESTED` 直接矛盾，且 `PENDING_REVIEW` 不是 SR 生命周期状态词。 | R3-04 |

**R2 汇总：** CLOSED 4（R2-01/03/06/08）；PARTIAL 5（R2-02/04/05/07/09）；NOT CLOSED 0。R1 沿用既有结论：R1-01/05/08/09 仍 CLOSED；R1-02/03/04/06/07/10 分别由 R2-02/03/04/05/07 承接，当前状态以本表为准。

## 5. 新发现

### P0

无。

### P1

无。

### P2

#### R3-01（P2）Event Schema 根范围与 continuation `anyOf` 执行点仍未固定，零 Artifact continuation 可能未被 fail-closed

- **位置：** F06:44、F06:94、F06:126、F06:143、F06:172、F06:175、F06:178、F06:188、F06:225–231；`src/ca_agent_next/plugins/manager.py:865`/`:875`/`:880`。
- **问题：**
  1. F06:126 把 `ingress.event.payload` 定义为四键封闭对象；F06:94 的 IPC payload 却是含 `eventId`/`responseChannelId`/`artifacts[]` 的 8 字段 envelope；F06:188 又要求 `expected.event.json` 把 `payload` 与 Artifact 分开断言。三处对“payload/Event Schema 根”的用法不唯一。
  2. F06:175 要在 `update-sm-context.continuation.schema.json` 内用 `anyOf`/`minProperties` 约束 `n1.confirmation`/`n2.confirmation` 两个 Artifact slot；但该 schema 在表中被称为 payload schema，而 slot 位于 payload 之外。F06:178/F06:44 又说 Schema 要覆盖 Artifact descriptor / Artifact slots，暗示 schema 根应是完整 Event。两种读法导致不同实现：payload 根无法看到 slot；完整 Event 根则与“四键封闭对象”冲突。
  3. Next 现行 Host 在 `manager.py:875-880` 只把 `binding.request_schema` 应用到 `payload["payload"]`，Artifacts 在 `:865` 单独取出；因此按固定 Host 契约，任何放在 `requestSchema` 里的 slot `anyOf` 都不会被执行。设计没有另固定 full Event schema 路径或 Host 侧“至少一路 slot”的校验点。
  4. 由此，N2-only continuation 只带 `request.n2SmInfoType`、不带 `n2SmInfo`/part 时，F06 §4.2.3 只约束“有 part 时必须有 type”（单向），§4.2.7 的 Content-ID 错配要求已有 JSON 引用，零 Artifact 的 continuation Event 没有被明确的固定规则拒绝。这是 AC-017-02 第 5 项 fail-closed 的残余缺口。
  5. F06:172 仍写 `n1.confirmation` 的 requiredness“由实际 operation profile 与 JSON 二进制引用决定”；单一 continuation declaration 的静态 manifest 无法按每次 profile 变化，虽同表 :175 已用 anyOf 覆盖，但两行仍未互相引用/消歧。
- **影响：** 目标仓无法确定应在哪个文件、由 Host 还是 Plugin 执行“continuation 至少一路 confirmation”，可能写出与 Next Host 校验行为不一致的 Schema；零 Artifact continuation 可能被放行。
- **建议：** 明确 continuation schema 的根是“规范化 payload + Artifacts”还是仅 payload；若仅 payload，则把“至少一路”改为由 `discriminator` 的 `anyOf` + Host 对 `artifacts[]` 的 slot 校验承担，并固定 Host 校验点与错误类别；若为完整 Event，则同步修正 F06:126 的 `ingress.event.payload` 术语、F06:188 的 fixture 断言和 Next Host `requestSchema` 校验目标。补 `continuation-n2-only-without-part` 负例，断言零 Artifact continuation 不发布 Event。

#### R3-02（P2）known-unsupported N2/N1 与冲突类别的拒绝矩阵仍未唯一

- **位置：** F06:150、F06:162、F06:206、F06:209、F06:225–226；SR-017:154、SR-017:183。
- **问题：** 正文已把 `PDU_RES_MOD_CFM`/`PDU_RES_NTY`/`PDU_RES_MOD_IND`、自由字符串和 `0xCC`/`0xCD` 归为 `N2_TYPE_UNSUPPORTED`/`N1_TYPE_UNSUPPORTED`，但同文拒绝矩阵仍把“`0xD4` + N2 非 completion”列在“新操作/continuation 冲突”，SR-017 §11.4 同；SR-017:154 还称 §4.2.4 有两个冲突分支（实际为 1 冲突 + 1 unsupported）；fixture 名 `negative-conflict-continuation-request-type` 与 `negative-unknown-n2-type` 继续暗示 conflict/unknown。`expected.reject.json` 没有固定类别枚举，同一输入会得到至少两个“稳定类别”候选。
- **影响：** 目标仓无法写出与设计唯一对应的 `expected.reject.json` 类别断言；实现可能把 unsupported 当 conflict 或 unknown，虽均 fail-closed，但测试契约不唯一，AC-017-02 的负例证据不可复现。
- **建议：** 把 §4.2.4 第 5 行、§4.2.7 冲突行、SR-017:183 统一为 `N2_TYPE_UNSUPPORTED`（或明确“先判 unsupported，再判 conflict”的优先级）；把 SR-017:154 的“两个冲突分支”改为“1 个冲突 + 1 个 unsupported”；在 F06:189 固定 `expected.reject.json` 的类别枚举（至少 `conflict`/`missing_discriminator`/`unknown_type`/`unsupported_type`/`content_id_mismatch`/`multipart_malformed`/`ext1_unsupported`），并让 fixture 名/类别一致。

#### R3-03（P2）SR-009 文档头设计依据仍指向 F06 v0.3.10

- **位置：** SR-009:11（设计依据）、SR-009:61（AC-009-04）、SR-009:69（§5.1）、SR-009:82。
- **问题：** 版本行/状态行已到 v0.2.18，AC-009-04/§5.1/Ext1 已用 F06 v0.3.12 §4.1/§4.2，但文档头“设计依据”仍写 F06 v0.3.10 §2～5、§4.1、§13.7、§14，既低一个版本又缺 §4.2。R2-07 的核心“文档头与验收条款跨版本”只修了 F05/IPC/状态行，F06 这一半未修。
- **影响：** 实施者可据文档头按旧 F06 实施，验收却按 v0.3.12 §4.2；与 R2-07 的建议不一致。
- **建议：** 将 SR-009:11 改为 F06 v0.3.12 §4.1/§4.2（并明确 §13.7/§14 仍引用该版），或在设计依据中区分“文档头权威版本”与“验收活动条款”，二者统一。

#### R3-04（P2）PR 正文“变更”仍写 `PENDING_REVIEW` 且漏列 SR-009

- **位置：** PR #146 正文“## 变更”第 3 个 bullet（`docs/治理/SR 总索引.md` v0.3.105：SR-017 阶段改为设计增量 `PENDING_REVIEW`）；同节文件清单；对照索引:65、SR-017:7、实际 delta 4 文件。
- **问题：** 正文仍用 `PENDING_REVIEW` 描述索引阶段，与索引/SR-017 的 `REVIEW_REQUESTED` 矛盾，且 `PENDING_REVIEW` 不是 SR 状态词；这是 R2-06 已修项在 PR 正文的残留。另“变更”只列 F06/SR-017/索引，未列实际第 4 个文件 SR-009 v0.2.18（只在 Round 2 整改段提到），审阅者按“变更”复核会漏审 SR-009。
- **影响：** PR 对外摘要与 Head 不一致；汇总视图仍出现废弃状态词，可能误导治理记录。
- **建议：** 把正文改为 `REVIEW_REQUESTED`，并在“变更”增加 SR-009 v0.2.18 的 AC-009-04/§5.1/文档头修订；Head/Base/验证数字已准确，无需改。

## 6. 与 F05 / IPC / F03 / SR-009 / SR-017 的一致性检查

| 对象 | 检查点 | 结果 |
|---|---|---|
| F05 v0.4.19 §8～§10 | ack allowlist（:261）、dispatch 三元（:269）、delivery.result（:271） | ack 禁 deliveryId 一致；dispatch 瞬时接收一致；delivery.result 必须回显 deliveryId 一致。R2-01 已闭合。 |
| Plugin IPC v0.2.10 §5 | `ingress.event`/`ingress.ack`/`delivery.dispatch`/`delivery.result` 字段与负例（:114–118、:140–146） | delivery 身份一致；ack 白名单一致。`ingress.event.payload` 术语仍与 F06 §4.1/§4.2.2 的双层 payload 结构有歧义（R3-01）。 |
| F03 v0.3.15 | `messageId`/`correlationId`/`deliveryId`/`responseObligationId`/Run ID 是不同身份，不得互相替代 | 无新增冲突；支持“deliveryId 必须被回显而不是按 Host 内部身份禁止”。 |
| SR-009 v0.2.18 | AC-009-04 F06 v0.3.12；AC-009-05 deliveryId 精确回显；§5.1 分类用例 | AC/§5.1 与 F06 一致；文档头 :11 仍 F06 v0.3.10（R3-03）。 |
| SR-017 v0.2.22 | :7 状态、:69 ack、:91 SR017-H、:157/:189 泄漏矩阵、:141 固定输入 | 与 F06/IPC/F05 一致；R2-01 例外在两个矩阵均已体现；:154 的“两个冲突分支”与 F06 §4.2.4 现状不符（R3-02）。 |
| 固定 OpenAPI | 路径/operationId/requestBody/enum/contentId 归属 | TS29502/TS29571 blob、multipart/jsonData、enum 与描述均已实测一致；未发现发明字段。 |
| 状态声明 | 不把设计闭合写成 READY/PASS | SR-017 仍 DRAFT、AC-017-02 仍 FAIL/NOT_RUN；索引 REVIEW_REQUESTED；F06 “设计待评审”；未发现 READY/PASS/APPROVED 虚报。 |

## 7. 结构、链接与格式检查

- SR-017 修订表：表头/分隔/24 条记录（0.1.0～0.2.22）均 7 列（本轮新增 0.2.22 行）；无列错位。
- F06 修订表：新增 0.3.12 行，7 列；未改写 0.3.11 历史行。
- 索引表：SR-017 行在 4 列表与 5 列阶段表中列数正确；`REVIEW_REQUESTED` 与表头一致。
- 相对链接：F05/F03/IPC/SR-009/`docs/issue-95-fixed-source-handoff/SR-017.md` 目标均存在；SR-017→F06 的 §4.2 anchor 与标题生成规则一致。
- 代码围栏：F06 §4.2.2 JSON 示例闭合。
- 行尾：`git diff --check 6fe0b8c..ba3c788` exit 2，仅 SR-017:7、:18 两行行尾双空格（Markdown 硬换行），非整改项。
- 未发现错误 SHA/path：TS29502 `3572be0…`、TS29571 `e09e9bb…`、目标仓 main/PR #1/#3 均实测一致。

## 8. 结论与后续

**Verdict: APPROVE_FOR_READY（仅设计输入闭合；0 P0 / 0 P1；4 P2）。**

- **R2-01（P1）：** **CLOSED**。`delivery.result` 必须回显 `deliveryId` 且禁止其他 Host 身份；`ingress.ack` 仍禁 `deliveryId`；F06/SR-017/IPC/F05/SR-009 无相反矩阵。
- **R2 闭合：** CLOSED 4（R2-01/03/06/08）；PARTIAL 5（R2-02/04/05/07/09）；NOT CLOSED 0。
- **P2：** R3-01（Event Schema 根范围/continuation `anyOf` 执行点/零 Artifact）、R3-02（unsupported vs conflict 类别）、R3-03（SR-009 文档头 F06 v0.3.10）、R3-04（PR 正文 `PENDING_REVIEW` + 漏列 SR-009）。
- **阻断性：** 4 项均为 P2，不改变设计方向；其中 R3-01 是 fail-closed 精确性缺口，必须在目标仓 Schema/Host 契约冻结前解决，否则 AC-017-02 的 continuation 负例无法唯一验收；R3-02/R3-03/R3-04 应在合入前或紧随的文档修订中处理。
- **状态边界：** SR-017 整项仍 **DRAFT**；AC-017-02 仍 **FAIL/NOT_RUN**；本评审只表示固定 Head 的 Next 设计输入可进入 READY 讨论，不批准产品/实现/测试 PASS，不合入、不标 ready、不授权 `ca-openamsm-plugin` 实施。
- **后续建议：**
  1. 用一次文档修订固定 Event Schema 根（payload-only 还是 payload+artifacts）与 continuation 至少一路的校验主体/错误类别，并补零 Artifact 负例（R3-01）。
  2. 统一 unsupported/conflict 矩阵与 `expected.reject.json` 类别枚举（R3-02）。
  3. 修 SR-009:11 的 F06 v0.3.10（R3-03）与 PR 正文 `PENDING_REVIEW`/SR-009 漏列（R3-04）。
  4. 不把本轮 APPROVE 外推到目标仓 Schema/fixture/测试；目标仓仍需按 SR-009 AC 与独立实施评审取证。

## 9. GitHub 记录

- **Comment databaseId:** `7256327026`
- **Comment URL:** https://github.com/odango-chan/ca-agent-next/pull/146#issuecomment-7256327026
- **Posted at:** 2026-11-29T13:09:11Z（2026-11-29 21:09 Asia/Shanghai）
- **Posting mode:** 新 top-level comment；未编辑 Round 1/2 评论（`7256035590`、`7256166520`）或 PR 正文。
- **Artifact first-push commit:** `10203e9914325228fc42d1389d85675b123f107f`（评论链接指向该版本；本记录追加后另有 Artifact 提交）。
- **Read-back:** GraphQL `repository.pullRequest.comments(last:2)` 返回 `databaseId=7256327026`、URL 与题头一致；Round 2 前序评论仍为 `7256166520`。
- **Review branch:** `review/pr146-r3`；**Reviewed head:** `ba3c7889d0e2cdb5c926f8e85d867eafca28ae5c`。