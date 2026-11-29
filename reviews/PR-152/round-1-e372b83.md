# PR #152 Round 1 独立设计评审 — APPROVE_FOR_READY（0 P0 / 0 P1 / 3 P2）

- **Snapshot：** Base `fd1f8db6d8ab228bd4d71164b70320e431109f8c`（main）/ Head `e372b833814f28e72a3a74a2fcb1e1982a3b5a14`（完整 SHA 已核对，与 PR #152 `headRefOid` 一致；`e372b83` 为前缀）。
- **Worktree：** `/private/tmp/ca-pr152-r1`，branch `review/pr152-r1`；fresh context，未参与本轮文档编写、未编辑 PR 正文或既有评论。
- **范围：** 修正 PR #4 Round 2 评审 P2-06 指出的 Next 设计 authority erratum：F06 v0.3.19 §4.2.6/§4.2.7 与 SR-017 v0.2.29 §11.4 对“已知非 completion N2”的分类冲突；同步 SR-009 v0.2.25、SR 总索引 v0.3.113。不改变 AC-017-02 或 SR-017 状态。
- **Delta：** 相对 Base 1 个 commit、4 个 docs 文件（+28/−24）；`git diff --name-only -- ':!docs'` 为空，未改产品代码、测试、脚本或外部仓。
- **审查输入：** PR #152 正文；[PR #4 Round 2 评论 7258179902](https://github.com/odango-chan/ca-openamsm-plugin/pull/4#issuecomment-7258179902)；F06 §4.2.3/§4.2.4/§4.2.6/§4.2.7；SR-017 §11.4；SR-009；SR 总索引；delta `fd1f8db..e372b83`。

## Test Evidence

| 命令 / 来源 | 结果 |
|---|---|
| `PYTHONPATH=/private/tmp/ca-pr152-r1/src .venv/bin/python scripts/unittest_gate.py` | **677/677**，`overall_exit_code=0`（host 52/52、plugin 93/93、review-context 86/86；0 failure/error/skip） |
| `scripts/review_context.py --help` | exit 0 |
| `git diff --check fd1f8db..e372b83` | exit 0 |
| `git status --porcelain` | 干净（写 Artifact 前） |
| `gh pr view 152 --json headRefOid,baseRefOid,state,isDraft` | Head `e372b833814f28e72a3a74a2fcb1e1982a3b5a14`、Base `fd1f8db6d8ab228bd4d71164b70320e431109f8c`、OPEN、非 Draft |
| `gh pr checks 152` / `statusCheckRollup` | 4 **SUCCESS**（review context、Python Lock、Toolchain Policy、Trusted SR-003 SHA）+ Bootstrap Policy Check **SKIPPED**；无 FAILURE/CANCELLED/PENDING |
| CI run | `46279434986` / `46279434994` / `46279434870` / `46279434877`（同一 Head） |

> `unittest_gate.py` 输出首行有 `TRUSTED_SHA_FAIL_CLOSED: ValueError: MERGE_GROUP_NOT_QUALIFIED`，为 SR-003 provenance 的预期 fail-closed 日志，不是测试失败；总计数 677/677、exit 0。

## P2-06 分类一致性

以下按固定 Head 的规范文本与固定正例逐项对照。F06/SR-017 中“已知非 completion”的全部 6 处文本（4 处规范正文/标签表 + 2 处修订行）均落在同一规则：**只有 N2-only 的已知非 completion 归 `REJECT_N2_TYPE_UNSUPPORTED`；`0xC9`/`0xD1` + 已知非 completion 是有效新 `nsmf.update-sm-context`；`0xD4` + 已知非 completion 归 `REJECT_UNSUPPORTED_CONTINUATION_N2`。**

| 输入 | 固定结论 | 权威落点 | 固定证据 |
|---|---|---|---|
| N1 `0xC9` + 固定 enum 内已知非 completion N2 | 有效新 `nsmf.update-sm-context`；发布 `n1.request` + 可选 `n2.request`，不拒绝 | `F06:97`（有 `0xC9`/`0xD1` 且无 continuation-only discriminator）、`F06:150`（无 `0xC9`/`0xD1` 新操作分类时才归 N2_TYPE）、`F06:231`（明确“有效新操作，不进入本拒绝”）、`F06:246`（“不归此类”） | 目标仓 Head `7593f5c` 的 `update-modify-0xc9-n1-n2/expected.event.json`：`eventType=nsmf.update-sm-context`、`n1MessageType=0xC9`、`n2SmInfoType=PDU_RES_MOD_REQ`；`request.json` 同值。`PDU_RES_MOD_REQ` 已核对在固定 TS29502 `N2SmInfoType` enum（`env-openamsm@dc83ccbf…`，blob `3572be0315…`）且不是三类 completion。N1 原始 blob `5e81cb38454cebb50a9d34f08f975d0d98af7f2a` 为 8 bytes `2e0501c928112233`（偏移 3 = `0xC9`），与 `byteLength=8` 一致。 |
| N1 `0xD1` + 已知非 completion N2 | 同上，按文本为有效新操作（`0xD1` = UE-requested Release） | `F06:97`、`F06:150`、`F06:231`、`F06:246`；SR-017 `:190` | 设计文本对 `0xC9`/`0xD1` 对称；固定正例只覆盖 `0xC9` 属目标仓覆盖问题（AC-017-02 仍 NOT PASS），不是本轮文本矛盾。 |
| 仅 N2 已知非 completion（N2-only，无 `0xC9`/`0xD1`、无 `0xD4`） | `REJECT_N2_TYPE_UNSUPPORTED` | `F06:209`（fixture 行）、`F06:231`（第 4 步）、`F06:246`（标签表）；SR-017 `:190` | 规范触发集合明确；目标仓由测试覆盖（PR #4 Round 2 的 104 组合探针），固定 fixture 行映射见 P2-1。 |
| N2 未知 / 自由字符串 / 固定 enum 之外 | `REJECT_N2_TYPE_UNSUPPORTED`（不受 N1 是否为 `0xC9`/`0xD1` 影响） | `F06:150`、`F06:231`、`F06:246`；SR-017 `:190` | 目标仓 `negative-unknown-n2-type/request.json` 使用自由字符串 `PDU_RES_FUTURE_RSP`，`expected.reject.json` 为 `REJECT_N2_TYPE_UNSUPPORTED`。 |
| N1 `0xD4` + 固定 enum 内已知但非三类 completion N2 | `REJECT_UNSUPPORTED_CONTINUATION_N2`（专用标签） | `F06:150`（前句）、`F06:162`（§4.2.4 行）、`F06:226`（第 5 步说明）、`F06:232`（第 5 步）、`F06:243`（“仅”）；SR-017 `:192` | 目标仓 `negative-unsupported-continuation-n2/request.json`：`n2SmInfoType=PDU_RES_MOD_CFM`；N1 blob `f7434180a8581d512e376ff8dc430a3cfd939a37` 为 `2e0501d400`（偏移 3 = `0xD4`）；`expected.reject.json` 为 `REJECT_UNSUPPORTED_CONTINUATION_N2`。 |
| N1 `0xC9`/`0xD1` + 三类 N2 completion | `REJECT_CONFLICT_NEW_CONTINUATION`（本轮未变） | `F06:161`、`F06:205`、`F06:242`；SR-017 `:191` | 与“已知非 completion”触发集合不相交，未与本轮修订冲突。 |
| Update 无任何可分类 N1/N2 | `REJECT_MISSING_DISCRIMINATOR`（本轮未变） | `F06:233`、`F06:244`；SR-017 `:193` | 目标仓 `negative-missing-discriminator/request.json` 仅含 `dnn`/`pduSessionId`，无 N1/N2。 |

**结论：P2-06 的冲突文字已闭合。** F06 与 SR-017 的活动文本、fixture 行、拒绝标签表和优先级说明中，未再出现“`0xC9`/`0xD1` + 已知非 completion → `REJECT_N2_TYPE_UNSUPPORTED`”的旧规则；`F06:150` 的“没有 `0xC9`/`0xD1` 新操作分类”与固定正例一致，且 `F06:231` 已显式写出正例规则。SR-009 只同步版本/引用，没有反向表述。

## 标签互斥与唯一性

- **第 4 步 vs 第 5 步：** `F06:231` 将 N2-only 已知非 completion 限定在第 4 步；`F06:232` 将 `0xD4` + 同类 N2 限定在第 5 步，并明确“触发集合互斥（第 4 步）；不得同时输出”。`F06:226` 再次说明 `0xD4` 专用标签“不再落到第 4 步”。三个位置一致。
- **标签表：** `F06:242-253` 与 SR-017 `:187-198` 均为 12 个稳定标签，集合、含义一一对应；`REJECT_UNSUPPORTED_CONTINUATION_N2` 明确“仅”用于 `0xD4` + 已知非三类 completion，`REJECT_N2_TYPE_UNSUPPORTED` 明确排除 `0xC9`/`0xD1` + 已知非 completion。未发现同一输入可同时命中两个标签的规范路径。
- **未变项：** `REJECT_CONFLICT_NEW_CONTINUATION` 仍只覆盖 `0xC9`/`0xD1` 与三类 completion（或双路 discriminator 矛盾），与已知非 completion 不重叠；`REJECT_MISSING_DISCRIMINATOR` 仍只在无任何可分类 N1/N2 时触发，步骤 4 先于步骤 6。
- **非阻断观察：** 第 4 步内部 N1 先于 N2 仍仅以列举顺序表达，F06 未显式写“N1_TYPE 优先于 N2_TYPE”；PR #4 Round 2 P2-05 已作为非阻断建议提出，本 PR 未改动该句，不构成本轮新增矛盾。

## 版本 / 行 / 索引

| 对象 | Head 版本 / 行 | 核对 |
|---|---|---|
| F06 | 文档头 `0.3.19`（`F06:4`）；修订行 `F06:540` 唯一 | 章节列 `§4.2.6、§4.2.7`；内容/原因/关联与 diff 一致；无重复 0.3.19 行 |
| SR-017 | 文档头 `0.2.29`（`SR-017:6`）；修订行 `SR-017:241` 唯一 | §11.1 指向 `SR-017 v0.2.29` / `F06 v0.3.19`（`:141`）；AC-017-02 行、§11 引言、§11.5 均同步 |
| SR-009 | 文档头 `0.2.25`（`SR-009:4`）；修订行 `SR-009:162` 唯一 | AC-009-04（`:61`）、§5.1（`:69`）、Ext1 行（`:82`）均同步 F06 v0.3.19 |
| SR 总索引 | 文档头 `0.3.113`（`索引:4`）；修订行 `索引:376` 唯一 | `索引:65` 与 `:165` 两处 SR-017 行同步 v0.2.29 / F06 v0.3.19；两处内容一致 |
| 历史行 | `F06:536-539`、`SR-017:237-240`、`SR-009:161`、`索引:371-375` | 仅历史版本账本，保留旧版本引用正确，不是活动指针 |

**活动只读指针复核：** 本轮四份文件之外，`docs/参考与审计`、F03/F05/F06 相关审计页未发现把 F06 旧版本作为活动 authority 的引用；发现 `SR-011:12` 仍引用 F06 `v0.3.18`，见 P2-3。

## 状态与批准边界

- **AC-017-02：** 仍 **FAIL/NOT_RUN**（`SR-017:114`、`:203`），即 **NOT PASS**；未转 PASS。F06 修订行与索引修订行均写“仍 NOT PASS / 保持 FAIL/NOT_RUN”，无升级声明。
- **SR-017：** 仍 **整项 DRAFT**（`SR-017:7`、`:204`）；阶段仅 `REVIEW_REQUESTED`（`索引:65/:165`），历史 READY 仅指 #95 静态范围。
- **F06：** 仍“**设计待评审**（实施及发布 NOT_RUN）”（`F06:5`）；索引未把本轮登记为 READY/APPROVED。
- **无 overclaim：** delta 新增行中没有把 AC、目标仓、E2E、Package Release 或 SR-017 阶段提升为 READY/PASS/VERIFIED 的表述；PR 正文的“合入仅闭合设计 erratum，不表示 AC-017-02 PASS、目标仓/Next E2E 或正式 Package Release”与文档一致。
- **术语差异（非本轮引入）：** SR-017/索引写 `FAIL/NOT_RUN`，F06 修订行/PR 正文写 `NOT PASS`；二者都是非 PASS 的否定状态，不构成升级，也不改变验收结论。本 PR 未统一该措辞，非阻断。

## P0 / P1

无。未发现产品代码改动、契约/安全级矛盾或阻断性设计错误。

## P2（3 项）

- **P2-1（固定 fixture 与新分支的映射未钉死）：** `F06:197` 的 `update-modify-0xc9-n1-n2/` 行只写“可选 `n2.request` 同时存在”，没有钉住 `n2SmInfoType=PDU_RES_MOD_REQ`（固定 enum 内已知非 completion）。该正例目前确实是 `0xC9` + `PDU_RES_MOD_REQ`（blob 与 request 已核），因此 `F06:209` 的交叉引用当前成立；但设计文本未把该 enum 写成 fixture 必断言项，后续若把该 fixture 改成 completion，`0xC9` + completion 会落入 CONFLICT，erratum 的唯一固定正例就会失效而不被设计文本发现。另 `F06:209` 把“未知/自由字符串”与“N2-only 已知非 completion”两个不同输入放在同一 `negative-unknown-n2-type/` 路径；一个 case 目录只有一个 `request.json`，目标仓该 fixture（Head `7593f5c`）当前只覆盖自由字符串 `PDU_RES_FUTURE_RSP`，N2-only 分支由测试而非命名 fixture 覆盖。建议：在 `F06:197` 写明 `n2SmInfoType=PDU_RES_MOD_REQ`；并为 N2-only 已知非 completion 拆分独立 fixture（或明确说明该分支只由测试覆盖）。AC-017-02 仍 NOT PASS，故非阻断。
- **P2-2（`F06:150` 残留“与其他 N1 组合”措辞，非本轮引入）：** 该句前半已把 `0xD4` + 已知非 completion 指定为 `REJECT_UNSUPPORTED_CONTINUATION_N2`，后半“没有 `0xC9`/`0xD1` 新操作分类**或与其他 N1 组合**时使用 `REJECT_N2_TYPE_UNSUPPORTED`”中的“其他 N1”字面上包含 `0xD4`，需依赖前半句/`F06:232`/`F06:243` 才能读成互斥。与本轮修订后的标签规则不矛盾（`0xC9`/`0xD1` 情形已有新操作分类，不落入该分句），且属 Base 既有文本、本 PR 未触碰；建议后续改为“N2-only（无任何 N1 或无支持的新操作分类）”以免与 `0xD4` 专用标签产生表面重叠。
- **P2-3（依赖 SR 的活动版本指针滞后）：** `SR-011:12` 的设计依据仍写 F06 `v0.3.18 §4.1、§4.2、§5～10`，而本 PR 已把 F06 升到 `0.3.19` 并同步 SR-009/SR-017/索引。SR-011 是 F06 的关联 SR（`F06:7`），其 E2E 验收依赖 §4.1/§4.2 的 Event 合同；虽不影响本轮 erratum 结论、SR-011 仍 DRAFT，但活动指针与最新 authority 不一致。建议同步为 `v0.3.19` 并补一行修订记录，或明确说明 SR-011 对 0.3.19 仅作 clarifications 不重钉版本的治理理由。

## Verdict

**APPROVE_FOR_READY**（0 P0 / 0 P1 / 3 P2；非 GitHub APPROVED）。本轮仅闭合 P2-06 的 Next 设计 authority erratum；不表示 AC-017-02 PASS、SR-017 阶段 READY、目标仓实现/测试 PASS、Next/OpenAMSM E2E 或 Package Release。

未合入、未标记 ready、未编辑 PR 正文或既有评论。

## 评论与 Artifact 回填

- **Artifact：** `reviews/PR-152/round-1-e372b83.md`（本文件）。
- **Artifact commit / branch：** `0bdca34a7055e4418f07c28d311f7b4d98dc2bb8`（`review/pr152-r1`）；本回填提交在其后。
- **Top-level comment databaseId / URL：** `7258323112` / https://github.com/odango-chan/ca-agent-next/pull/152#issuecomment-7258323112
- **Posted at：** 2026-11-29T15:44:02Z