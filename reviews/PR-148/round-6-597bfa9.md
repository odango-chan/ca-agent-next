# PR #148 Round 6 独立设计评审

- **Review Round:** 6
- **Repository:** odango-chan/ca-agent-next
- **PR:** #148（OPEN，非 Draft；Head 分支 `docs/issue-103-sr017-review-followups`）
- **Base SHA:** `5863eb94d650fd8462c3771fd7df9a0f5aeb52c1`（main）
- **Head SHA:** `597bfa96d9235f09e1e758654a30f0115354407e`（短 SHA `597bfa9`，已核对完整 SHA 与 PR 的 `headRefOid`）
- **前序 Head:** Round 1 `86dcc01710351e75d83f0a98f89ffa8a6460194d`；Round 2 `a02da172027dea61d249dfc08ccc4b86cc712a22`；Round 3 `719a43a23c3af224230575ecdeea954c690193ef`；Round 4 `182b607724ce89e5eeeb7db914eba6d3df6d733c`；Round 5 `6293798898e051407248751aa546e7902cc13a30`
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，独立全新上下文；未参与本文档编写）
- **Independence:** 本轮在 fresh context 中独立进行；未编写被审文档；PR 正文与既有评论只读，未编辑；结论只覆盖上述固定 Head，不外推到其后提交。
- **Scope:** 设计增量 `6293798..597bfa9`（4 docs，+36/−32）；累计 `5863eb9..597bfa9`（4 docs，+103/−48）；Round 5 评论 `7257291966` 与其 Artifact；Issue #103；F06 v0.3.18 §4.1/§4.2、SR-017 v0.2.28 §11、SR-009 v0.2.24、SR 总索引 v0.3.111。
- **Worktree:** `/private/tmp/ca-pr148-r6`，分支 `review/pr148-r6`。

## 1. 固定快照与增量可分性

| 检查 | 证据 | 结论 |
|---|---|---|
| Head 完整 SHA | `git rev-parse HEAD` = `597bfa96d9235f09e1e758654a30f0115354407e`；`gh pr view 148 --json headRefOid` 同值 | 以 `597bfa9` 开头，符合固定快照 |
| Base 是 Head 祖先 | `git merge-base --is-ancestor 5863eb9 HEAD` exit 0 | 是 |
| Base..Head 提交数 | `git rev-list --count 5863eb9..HEAD` = 7（含 main-sync merge `86dcc01`） | 7 个提交 |
| 本轮设计增量 | `git diff --stat 6293798..597bfa9` = 4 docs，+36/−32 | 仅 F06、SR-017、SR-009、索引 |
| 相对 Base 的实际 PR diff | `git diff --name-status 5863eb9..HEAD` = 4 个 `M` docs | 仅 docs，无产品/外部仓文件 |
| 产品代码未改 | `git diff --stat 5863eb9..HEAD -- src tests examples scripts` 为空 | 本 PR 未创作/修改代码 |
| 工作树（写 Artifact 前） | `git status --short` | 空，clean |

**结论：** 本轮增量仍只在 4 份文档内，与 main-sync 代码可分离。

## 2. 门禁、CI 与工作树证据

| 命令 | 结果 |
|---|---|
| `PYTHONPATH=/private/tmp/ca-pr148-r6/src /Users/xiaotuanzi/ConnectionAgent/ca-agent-next/.venv/bin/python scripts/unittest_gate.py --output-dir /private/tmp/ca-pr148-r6-gate` | **636/636 passed**，`overall_exit_code=0`，exit 0；host 52/52、plugin 93/93、review-context 86/86；0 failures/errors/skipped |
| `PYTHONPATH=... python scripts/review_context.py --help` | exit 0，usage/参数正常 |
| `git diff --check`（工作树） | exit 0 |
| `git diff --check 6293798..597bfa9` | exit 0 |
| `git status --short`（写 Artifact 前） | 空，clean |
| `gh pr view 148 --json headRefOid,statusCheckRollup` | Head = `597bfa96d9235f09e1e758654a30f0115354407e`；有效 check 4 SUCCESS（Python Toolchain Policy、Generate review context、Trusted SR-003 SHA provenance、Python Lock Consistency）+ 2 SKIPPED（Bootstrap Policy Check）；rollup 另有同 SHA 的 CANCELLED 重复/被取代 runs；无 FAILURE |

`unittest_gate.py` 的 `TRUSTED_SHA_FAIL_CLOSED: ValueError: MERGE_GROUP_NOT_QUALIFIED` 是本地非 merge-group 环境下预期的 fail-closed 诊断；`overall_exit_code=0`、636/636 与逐 suite exit 0 为准，不作为失败证据。

## 3. R5-01～R5-04 闭合表

| 上轮项 | 本轮状态 | 固定 Head 证据与判断 | 残余 |
|---|---|---|---|
| **R5-01**：F03 设计依据版本错误并虚报闭合 | **NOT CLOSED** | `SR-017:15` 仍不是 F03 的 0.3.15，而是被本轮版本替换改成了 **v0.3.18**；F03 文档头实际仍为 **0.3.15**（`F03:5`），本 PR 未修改 F03；同文 `SR-017:141` 与活动 SR-010（`:13`）都写 F03 v0.3.15，构成同文/跨文自相矛盾。`SR-017:240` 与 PR 正文却称“F03 版本修正为 0.3.15”。 | 规范性设计依据仍指向不存在的 F03 v0.3.18；“已修正”声明不实。新增 **R6-01**。 |
| **R5-02**：步骤交叉引用与 N2 free/unknown 双匹配 | **CLOSED** | `F06:226` 已改为“使用**第 5 步**的专用标签，不再落到**第 4 步**”；`F06:243` 已收窄为“**仅** `0xD4` 与固定 enum 内已知但非三类 completion”；`:246` 的通用标签保留未知/自由字符串；`SR-017:190/192` 与 fixture `:206/:209` 对齐。`0xD4` + 已知非 completion 与 free/unknown/无 `0xD4` 的条件互斥，`expected.reject.json` 可唯一确定。 | 非阻断措辞残余：`F06:232` 仍写“优先于通用 …（第 4 步）”。因条件互斥、不会双命中，本轮不据此单列 P2；若下轮顺手整理可删除“优先于”。 |
| **R5-03**：UNKNOWN 未限定非身份、fixture 与 AC-009-05 不同步 | **CLOSED** | `F06:216` fixture 已写“**非身份类**未知 key；Host 身份 key 归 `REJECT_HOST_IDENTITY_LEAK`”；`F06:249` 与 `SR-017:188` 标签行同样限定非身份并指向 HOST；`F06:220` fixture 已从“ack/delivery”改为 `ingress.ack`/`delivery.result`；`:229`/`:251` 与 `SR-017:196` 覆盖 wrapper/discriminator/descriptor/`ingress.ack`/`delivery.result`，保留 `delivery.result` 的 `deliveryId` 回显例外；`SR-009:62` AC-009-05 已新增 normalized wrapper/discriminator/descriptor 的 closed-object 身份泄漏子例。 | 无阻断残余；`delivery.dispatch` 的合法瞬时三元字段未被列入 fixture surface。 |
| **R5-04**：修订行章节清单与索引闭合声明不准确 | **NOT CLOSED** | F06 两处历史行已修：`F06:537`（0.3.16）去掉未改的 §4.2.7，`F06:538`（0.3.17）补 §4.2.6；索引 `:373`（0.3.110）也不再写“完成”。但 `SR-017:240`（0.2.28）仍只列“§11.1、§11.4、修订记录”，漏列本轮实际改动的文档头与 §11.5（以及 §2/§4/§10/AC-017-02/§11 引言等版本同步行）；`SR-017:239`（0.2.27）的“修正 F03 版本误写”仍未修正；`SR-009:161`（0.2.24）章节列漏其实际修改的 AC-009-05；索引 `:372`（0.3.109）同一行既写“R3 后续修订”又在原因列写“处理 R4 P2 后续”；索引 `:374`（0.3.111）重新写“完成 P2 后续”；`F06:539` 声称“关闭 … R5-04”。 | 章节清单、轮次归属与闭合声明仍不准确，R5-01 未闭合时“完成 P2 后续”构成过度声明。新增 **R6-02**。 |

## 4. Findings

### P0

无。

### P1

无。

### P2

#### R6-01（P2，R5-01 未闭合）SR-017 的 F03 设计依据被再次盲替换为 0.3.18，仍非 0.3.15，且继续虚报已修正

- **位置：** `docs/SR/SR-017-业务插件设计移交.md:15`、`:141`、`:240`；`docs/设计说明书/F03-Plugin平台/Plugin平台设计说明书.md:5`；`docs/SR/SR-010-OpenAMSM 工具插件与按需编解码集成.md:13`；PR 正文“Round 5 独立评审整改”与“变更”节。
- **事实：**
  - `SR-017:15` 的正式“设计依据”现写 `[F03 Plugin 平台] … v0.3.18`；
  - F03 文档头实际是 `文档版本：0.3.15`（`F03:5`），本 PR 未修改 F03；
  - 同一 SR 的 §11.1（`SR-017:141`）写 `F03 v0.3.15`；活动 SR-010（`:13`）也引用 `F03 v0.3.15`；
  - 本轮 delta 把 `SR-017:15` 从 Round 5 的 `v0.3.17` 再改成 `v0.3.18`，仍未恢复 `v0.3.15`；
  - `SR-017:240` 修订行与 PR 正文都声称“F03 版本修正为 0.3.15”。
- **影响：** 规范性“设计依据”指向不存在的 F03 v0.3.18，并与同文 §11.1、SR-010 及 F03 自身文档头矛盾。R5-01 连续两轮以“全量版本替换”方式处理，说明核对对象仍是替换后的数字而非被引文档头；“已修正”声明不可信。本轮 F06 语义权威未受影响，故仍定为 P2，但该项必须真实恢复后才能讨论批准。
- **建议：** `SR-017:15` 的 F03 恢复 `v0.3.15`；同步修正 `SR-017:240` 的“F03 版本修正为 0.3.15”与 PR 正文的“已修正”表述（或如实写“未修正/待修正”）。若确需引 v0.3.18，必须先实际修订 F03 并提升其文档版本。

#### R6-02（P2，R5-04 未闭合）SR-017/SR-009 修订行章节清单、索引轮次与闭合声明仍不准确

- **位置：** `SR-017:239`、`:240`；`SR-009:161`；`docs/治理/SR 总索引.md:372`、`:374`；`F06:539`；PR 正文“Round 5 独立评审整改”节。
- **事实：**
  - `SR-017:240`（0.2.28）章节列写“§11.1、§11.4、修订记录”，但本轮实际还改了文档头（`:4`/`:8`/`:15`）、§2 类语义行（`:55`）、§7 交付项（`:86`）、AC-017-02（`:114`）、§10 增量说明（`:129`）、§11 引言（`:135`）与 §11.5（`:202`）。R5-04 已明确要求补 §11.5/文档头，本轮仍漏。
  - `SR-017:239`（0.2.27）仍保留“修正 F03 版本误写”，而当时写的是错误的 v0.3.17；该历史声明未被修正。
  - `SR-009:161`（0.2.24）章节列写“文档头、AC-009-04、§5.1、修订记录”，漏列同一行“修改内容”明确提到的 **AC-009-05**（`:62` 新增 closed-object 子例）。
  - 索引 `:372`（0.3.109）修改内容写“R3 后续修订”，原因列却写“处理 R4 P2 后续”，同一行轮次自相矛盾。
  - 索引 `:374`（0.3.111）写“完成 P2 后续并保持版本唯一”，但 R5-01、R5-04 仍有残余，属过度声明；`F06:539` 也写“关闭 R5-02/R5-03/R5-04”，其中 R5-04 的 SR-017/索引部分并未闭合。
  - PR 正文“R5-04：F06/SR-017 修订行章节与索引声明修正”因此只部分属实。
- **影响：** 修订记录是审计入口。章节漏列会让复核漏查本轮真正改动的 AC/fixture/状态行；轮次归属错误会让“哪一轮关闭了什么”无法追踪；“完成/关闭”在残余未清时削弱审计可信度，并与本轮实际结论冲突。
- **建议：** `SR-017:240` 改为“文档头、§4、§7、AC-017-02、§10、§11.1、§11.4、§11.5、修订记录”或等价如实清单，并删除“F03 版本修正为 0.3.15”的虚假声明；修正或注明 `SR-017:239` 的历史误写；`SR-009:161` 增列 AC-009-05；索引 `:372` 改回“处理 R3 P2 后续”，`:374` 改为“登记 R5 修订；R5-01/R5-04 仍有残余”或等价表述；`F06:539` 不声称关闭越出 F06 文档范围的 R5-04 项。

## 5. 定向核验

| 检查项 | 结果 |
|---|---|
| F03 活动版本为 0.3.15 | **FAIL**：`SR-017:15` 为 v0.3.18；`SR-017:141`/`F03:5`/`SR-010:13` 为 0.3.15（R6-01） |
| F06 活动版本为 0.3.18，无 stale 活动 F06 v0.3.17 | **PASS**：F06:5、SR-017 头/§11.1/§11.5、SR-009 头/AC-009-04/§5.1、索引 SR-017 两行均为 v0.3.18；旧 v0.3.17 仅存修订历史 |
| F06 v0.3.18 / SR-017 v0.2.28 / SR-009 v0.2.24 / 索引 v0.3.111 | **PASS**：四份文档头与各自修订行版本一致且唯一 |
| `0xD4` + 固定 enum 内已知非 completion → `REJECT_UNSUPPORTED_CONTINUATION_N2` | **PASS**：`F06:232`/`:243`、`SR-017:192`、fixture `F06:206` 一致 |
| free/unknown 或已知非 completion 不满足 `0xD4` 条件 → `REJECT_N2_TYPE_UNSUPPORTED` | **PASS**：`F06:231`/`:246`、`SR-017:190`、fixture `F06:209` 一致 |
| 步骤交叉引用使用第 5/4 步 | **PASS**：`F06:226` 已为 5/4；`F06:232` 的“优先于（第 4 步）”仅措辞不严谨，条件互斥、无双标签 |
| N2 标签无双匹配 | **PASS**：专用标签限固定 enum 内已知非 completion；free/unknown 归通用标签，触发集合互斥 |
| `negative-unknown-envelope-field` 限定非身份未知 key | **PASS**：`F06:216`；`F06:249`/`SR-017:188` 同步 |
| HOST 覆盖 wrapper/discriminator/descriptor/`ingress.ack`/`delivery.result` | **PASS**：`F06:229`、`:251`、`SR-017:196`；`delivery.result` 的 `deliveryId` 回显例外完整 |
| `negative-host-identity-leak` fixture surface 与规范面一致 | **PASS**：`F06:220` 已写 `ingress.ack`/`delivery.result`，不含 `delivery.dispatch` |
| SR-009 AC-009-05 有 closed-object 子例 | **PASS**：`SR-009:62` 已新增 wrapper/discriminator/descriptor 身份泄漏 fail-closed 子例 |
| artifact MISSING/MISMATCH 按 descriptor 存在性互斥 | **PASS**：`F06:218-219`、`:236`、`:252-253`、`SR-017:197-198` 均为“零 descriptor=MISSING；≥1 但不对应=MISMATCH” |
| 12 个唯一稳定标签 | **PASS**：F06 表与 SR-017 表 12 行，集合相同、无重复（10 个 `REJECT_*` + 2 个 `CONTINUATION_ARTIFACT_*`） |
| PR 正文历史 Head | **PASS**：Round 1 `86dcc01`、Round 2 `a02da17`、Round 3 `719a43a`、Round 4 `182b607`、Round 5 `6293798` 准确 |
| AC-017-02 状态 | **PASS（未变）**：仍 **FAIL/NOT_RUN**（`SR-017:7`、`:114`、`:203`） |
| SR-017 状态 | **PASS（未变）**：整项 **DRAFT**；#103 增量 REVIEW_REQUESTED |
| F06 / 索引状态 | **PASS（未变）**：F06 仍“设计待评审”；索引仍 `REVIEW_REQUESTED`，未升级 READY/PASS |
| 新字段/新协议 | **PASS**：未新增 IPC `error.code`、OAS3 属性或 3GPP 字段；拒绝标签仅用于 `expected.reject.json` |
| 增量可分性 | **PASS**：相对 Base 仅 4 docs；`src tests examples scripts` 无 diff |

## 6. Verdict

**NEEDS_REVISION（0 P0 / 0 P1 / 2 P2）。**

- **R5-01：NOT CLOSED（R6-01）。** `SR-017:15` 的 F03 仍非 0.3.15，本轮从 v0.3.17 盲改成 v0.3.18；与 `:141`/F03/SR-010 矛盾，修订行与 PR 正文的“已修正”声明不实。
- **R5-02：CLOSED。** 步骤引用已改为 5/4；专用/通用 N2 标签条件互斥；fixture 与 SR-017 已对齐。`F06:232` 的“优先于”措辞不严谨但不产生双标签，不阻断。
- **R5-03：CLOSED。** UNKNOWN 已限定非身份未知 key；HOST 覆盖 wrapper/discriminator/descriptor/`ingress.ack`/`delivery.result` 并保留 `deliveryId` 回显例外；fixture 与 SR-009 AC-009-05 已同步。
- **R5-04：NOT CLOSED（R6-02）。** F06 历史两行已修，但 SR-017 0.2.27/0.2.28 与 SR-009 0.2.24 的章节/声明仍不准，索引轮次与“完成 P2 后续”仍过度声明。

**批准边界：** 按本轮规则，`APPROVE_FOR_READY` 需 0 P0/0 P1 **且 R5-01～R5-04 全部闭合**。R5-01/R5-04 未闭合，故即使无 P1 也不能批准。上述结论只覆盖固定 Head `597bfa9`，不表示 AC-017-02 PASS、SR-017 READY、目标仓实施/测试 PASS；设计评审不构成产品 PASS，不授权合入或标 ready。

**建议最小修复：** `SR-017:15` 恢复 F03 v0.3.15 并修正 `:239`/`:240` 与 PR 正文的虚假闭合声明；补齐 SR-017/SR-009 修订行章节清单，修正索引 `:372`/`:374` 的轮次与闭合表述；顺手删除 `F06:232` 的“优先于”歧义措辞（非阻断）。

## 7. 评论与 Artifact 回填

- **Top-level comment databaseId/URL:** `7257412592` / https://github.com/odango-chan/ca-agent-next/pull/148#issuecomment-7257412592
- **Posted at:** 2026-11-29T14:34:44Z
- **Artifact commit / branch:** 首个 Artifact 提交 `d0a7ee508ae0cc0c4d03da54e834bd4b04804f5c`（`review/pr148-r6`）；本回填提交在其后。