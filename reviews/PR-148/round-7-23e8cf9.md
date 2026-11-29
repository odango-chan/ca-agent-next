# PR #148 Round 7 独立设计评审 — NEEDS_REVISION（0 P0 / 0 P1 / 4 P2）

- **Snapshot：** Base `5863eb94d650fd8462c3771fd7df9a0f5aeb52c1` / Head `23e8cf92a6760e29e5fe2b7d97d98e0e9b05dde0`（完整 SHA 已核对；`23e8cf9` 为前缀）。
- **Artifact：** `reviews/PR-148/round-7-23e8cf9.md`（本文件）。
- **增量可分性：** 相对 Base 仅 4 docs（+103/−48）；本轮 `597bfa9..23e8cf9` 为 4 docs（+8/−8）；`src tests examples scripts` 相对 Base 无 diff，未改产品代码、未改外部仓。
- **前序：** Round 6 评论 `7257412592`（Head `597bfa9`）；R6-01/R6-02 本轮逐项复核。

## R6 闭合状态

| 项 | 状态 | 依据 |
|---|---|---|
| R6-01 F03 链接 v0.3.18 → 0.3.15 | **CLOSED** | `SR-017:15` 现为 F03 **v0.3.15**；F03 文档头 `F03:5` 实际 **0.3.15**（Base 与 Head 均为 0.3.15，本 PR 未改 F03）；`SR-017:141` 亦为 F03 v0.3.15；SR-017 内无 >0.3.15 的活动 F03 引用。 |
| R6-02 修订行/索引账本 | **NOT CLOSED** | 6 个子项：3 CLOSED、1 PARTIAL、2 NOT CLOSED（见下表）。 |

**R6-02 子项逐条：**

| 子项 | 状态 | 证据（Head `23e8cf9`） |
|---|---|---|
| SR-017:240（0.2.28）补 `文档头` / `§11.5` | **PARTIAL** | 行内章节现为“文档头、§11.1、§11.4、§11.5、修订记录”，已补两项；但该轮实际还改了 §2（`597bfa9:52`）、§4（`:83`）、AC-017-02（`:111`）、§11 引言（`:126`），行内仍未列。 |
| SR-017:239（0.2.27）“修正 F03 版本误写” | **NOT CLOSED** | 该行原文未动，仍写“修正 F03 版本误写”。实际 `719a43a` 为 v0.3.15、`182b607` 改为 **v0.3.16**、`6293798` 改 v0.3.17、`597bfa9` 改 v0.3.18；Round 4/5 是**制造并加重**误写，不是修正。 |
| SR-009:161（0.2.24）补 AC-009-05 | **CLOSED** | 章节列为“文档头、AC-009-04、AC-009-05、§5.1、修订记录”，与 `AC-009-05` 新增 closed-object 子例一致。 |
| 索引 `:372`（0.3.109）R3/R4 混写 | **NOT CLOSED** | 仍写“登记 SR-017 v0.2.26 / F06 v0.3.16 的 **R3** 后续修订”，同行原因却为“处理 **R4** P2 后续”。 |
| 索引 `:374`（0.3.111）“完成 P2 后续” | **CLOSED** | 现为“处理 R5 P2 后续”，不再虚报完成。 |
| `F06:539`（0.3.18）“关闭 … R5-04” | **CLOSED** | 现为“处理 R5-02/R5-03/R5-04；…；R6 复核继续”，不再虚报闭合。 |

## P0 / P1

无。未发现产品代码改动、安全/契约级矛盾或阻断性设计错误。

## P2（4 项）

- **R7-01（R6-02 未闭合，F03 账本仍不实）：** `SR-017:239`（0.2.27）仍称“修正 F03 版本误写”，但 `182b607` 实际把 F03 从 0.3.15 写成 **0.3.16**（`F03:5` 始终 0.3.15，本 PR 未改 F03），Round 4/5 是误写的来源。`SR-017:240`（0.2.28）现称“F03 版本修正为 0.3.15 / 修正 F03 头版本”，但 0.2.28 创建时（`597bfa9`）链接是 0.3.18，真正改回 0.3.15 是 `23e8cf9` 且未新增修订行/版本号；账本把 Round 7 的修复记到 Round 5，时间归属仍不准确。建议：0.2.27 改为“F03 版本误写为 v0.3.16”；为 Round 7 的 bookkeeping 修复新增 `0.2.29` 行（或在 0.2.28 行明确“Round 7 回填 0.3.15”），避免“同版本内容变更无行”。
- **R7-02（R6-02 未闭合，索引行与章节列仍不完整）：** 索引 `:372`（0.3.109）的“R3 后续修订”与“处理 R4 P2 后续”仍未对齐（Round 6 已点名）；`SR-017:240` 的章节列仍漏列该轮实际修改的 §2、§4、AC-017-02、§11 引言。建议逐行改成与实际 diff 一致（0.3.109 原因改回 R3/或说明为 R4 预备），章节列补“§2、§4、AC-017-02、§11 引言”。
- **R7-03（新：F06 v0.3.18 规范句在本轮被改但未入账）：** `23e8cf9` 把 `F06:232`（§4.2.7 第 5 步）的“该标签**优先于**通用 `REJECT_N2_TYPE_UNSUPPORTED`（第 4 步）”改为“该标签与通用 … 的**触发集合互斥**（第 4 步）”。内容本身与 `F06:226`（“不再落到第 4 步”）、`F06:243/246` 标签表、`SR-017:190/192` 一致，**未引入新矛盾**（PASS）；但这是规范文本改动，不属于“仅 bookkeeping”，而 `F06:539`（0.3.18）修改内容/原因未记录该句，F06 版本仍 0.3.18、未 bump；commit message 与 PR 正文“仅 bookkeeping/8 行”也未说明。导致同一 v0.3.18 在 `597bfa9` 与 `23e8cf9` 内容不同、账本不可追溯。建议回填 0.3.18 行（写明 #5 与 #4 触发集合互斥），或 bump 0.3.19 并更新 SR-017/SR-009/索引引用；同时修正 PR 描述。
- **R7-04（存量 false closure，F06 0.3.17 行）：** `F06:538`（0.3.17）仍写“**关闭 R4-02/R4-03**”，但 Round 5 评论 `7257291966` 明确 R4-02 **PARTIAL**、R4-03 **PARTIAL**；该闭合声明从未成立，也未在本轮修正。建议按 0.3.16/0.3.18 的写法改为“处理 R4-02/R4-03”（真实闭合发生在后续版本，不应由 0.3.17 行声明）。

## 定向核验

- **F03 版本：PASS。** `SR-017:15/:141` 均为 v0.3.15，`F03:5` 为 0.3.15；SR-017 内无 >0.3.15 的活动 F03 引用（`SR-009`/索引/F06 亦无活动 F03 版本引用）。
- **`0xD4` 专用标签 vs 通用 N2 标签：PASS。** F06 第 4/5 步、`F06:243/246`、`SR-017:190/192`、fixture `F06:206/209` 均限定为“固定 enum 内已知非三类 completion / 未知/自由字符串”，触发集合互斥、不双标签；新措辞“互斥”与既有语义一致。
- **artifact MISSING/MISMATCH：PASS。** 按 descriptor 是否存在互斥，`F06:236/252-253` 与 `SR-017:197-198` 一致。
- **12 个稳定标签：PASS。** F06 与 SR-017 集合一致、无重复，优先级 1→9 明确。
- **HOST_IDENTITY_LEAK：PASS。** wrapper/discriminator/descriptor/`ingress.ack`/`delivery.result` 覆盖，`deliveryId` 回显例外保留，UNKNOWN 限定非身份类。
- **状态边界未变：** AC-017-02 仍 **FAIL/NOT_RUN**（`SR-017:114`、`:203`）；SR-017 仍 **DRAFT**（`SR-017:7`、`:204`）；F06 仍“设计待评审”（`F06:5`）；索引 SR-017 仍阶段 **REVIEW_REQUESTED**（`索引:65/165`）。
- **无产品代码 delta：** Base..Head 仅 4 个 docs 文件；`git diff --name-only -- ':!docs' ':!reviews'` 为空。

## 门禁 / CI

- `unittest_gate.py --output-dir /private/tmp/ca-pr148-r7-gate`：**636/636**，`overall_exit_code=0`（host 52/52、plugin 93/93、review-context 86/86；`summary.json` 无 failure/error；另有 SR-003 provenance 预期 fail-closed 日志行，非测试失败）。
- `review_context.py --help`：exit 0。
- `git diff --check`（Base/Head 与本轮 delta）：exit 0；写 Artifact 前 `git status --short` 为空。
- `gh pr view 148 --json headRefOid,statusCheckRollup`：headRefOid `23e8cf92a6760e29e5fe2b7d97d98e0e9b05dde0`；rollup **4 SUCCESS + 2 SKIPPED（Bootstrap Policy Check）+ 3 CANCELLED（同 SHA 被取代的重复 run）**，无 FAILURE。
- **PR 正文：** 当前 Head 写 `23e8cf9` 正确；Round 1～6 的 Head/Verdict/计数与评论 `7256721299`/`7256896422`/`7257018398`/`7257147571`/`7257291966`/`7257412592` 逐一核对一致；Round 7 记 PENDING 符合本轮；但“Round 6 整改”未提 R7-03 的 F06 规范句改动。

## 批准边界

规则要求 **0 P0/0 P1 且 R6-01/R6-02 全部闭合** 才可 `APPROVE_FOR_READY`。R6-01 已闭合，但 **R6-02 仅部分闭合**（F03 账本与索引行仍不实、章节列仍不完整），且本轮还残留 F06 0.3.17 的 false closure、并新增一处未入账的 F06 规范句改动，故本轮为 **NEEDS_REVISION**（P2 合入阻断）。本轮无 P0/P1、无新设计矛盾；R7-03 的文本本身与既有契约一致，属账本/可追溯性问题。

结论只覆盖固定 Head `23e8cf9`；不表示 AC-017-02 PASS、SR-017 READY、目标仓实施/测试 PASS；未合入、未标 ready、未编辑既有评论或 PR 正文。本评论 databaseId/URL 回读后追加至本 Artifact 并推送。

## 评论与 Artifact 回填

- **Top-level comment databaseId/URL:** `7257546390` / https://github.com/odango-chan/ca-agent-next/pull/148#issuecomment-7257546390
- **Posted at:** 2026-11-29T14:45:02Z
- **Artifact commit / branch:** 首个 Artifact 提交 `0c586412c15af5a78e7c679cc97b5dea85ee8f75`（`review/pr148-r7`）；本回填提交在其后。
