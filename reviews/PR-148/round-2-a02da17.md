# PR #148 Round 2 独立设计评审

- **Review Round:** 2
- **Repository:** odango-chan/ca-agent-next
- **PR:** #148（OPEN、非 Draft；Head 分支 `docs/issue-103-sr017-review-followups`）
- **Base SHA:** `5863eb94d650fd8462c3771fd7df9a0f5aeb52c1`（main，PR #147 之后）
- **Head SHA:** `a02da172027dea61d249dfc08ccc4b86cc712a22`（短 SHA `a02da17`，已核对完整 SHA）
- **Round 1 Head:** `86dcc01710351e75d83f0a98f89ffa8a6460194d`
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，独立全新上下文；未参与本文档编写）
- **Independence:** 本轮在 fresh context 中独立进行；未编写被审文档，未参与作者侧结论；PR #148 既有评论与正文只读，未编辑；结论只覆盖上述固定 Head，不外推到其后提交。
- **Scope:** 设计增量 `86dcc01..a02da17`（4 个 docs 文件）；累计 `33fd011..a02da17`（4 docs + main-sync 代码）；Round 1 评论 `7256721299` 与其 Artifact；Issue #103；F06 v0.3.14 §4.1/§4.2、SR-017 v0.2.24 §11、SR-009 v0.2.20、SR 总索引 v0.3.107。
- **Worktree:** `/private/tmp/ca-pr148-r2`，分支 `review/pr148-r2`。

## 1. 固定快照与增量可分性

| 检查 | 证据 | 结论 |
|---|---|---|
| Base 是 Head 祖先 | `git merge-base --is-ancestor 5863eb9 HEAD` exit 0 | 是 |
| Base..Head 提交数 | `git rev-list --count 5863eb9..HEAD` = 3 | 3 个提交（含 PR #147 main-sync merge） |
| Head 完整 SHA | `git rev-parse HEAD` = `a02da172027dea61d249dfc08ccc4b86cc712a22` | 以 `a02da17` 开头，符合固定快照 |
| Round 2 设计增量 | `git diff --stat 86dcc01..a02da17` = 4 docs，+60/−31 | 仅 F06、SR-017、SR-009、索引 |
| 相对 Base 的实际 PR diff | `git diff --name-only 5863eb9..a02da17` = 4 docs；+80/−42 | 仅 docs |
| 累计 docs patch hash | `33fd011..a02da17 -- docs` = `1a051d848cccb9ebd6a30737c7495cb5acca513c`；与 `5863eb9..a02da17 -- docs` 相同 | 设计增量可分离 |
| 累计 code patch hash | `33fd011..5863eb9 -- src tests examples` = `cb05d933260bc19b1d0b5eebb585354b2f6bfece`；`5863eb9..a02da17` code diff 为空（`da39a3ee…`）；`git diff --quiet 5863eb9 HEAD -- src tests examples` exit 0 | 7 个代码文件为 main-sync，与 Base 逐字节一致；本 PR 未创作/修改产品代码 |
| 工作树 | `git status --short`（写 Artifact 前） | 空，clean |

**结论：** 设计增量与 main-sync 代码在文件级和 patch 级均可分离；PR 相对 Base 只改 4 份文档。

## 2. 门禁、CI 与工作树证据

| 命令 | 结果 |
|---|---|
| `PYTHONPATH=/private/tmp/ca-pr148-r2/src /Users/xiaotuanzi/ConnectionAgent/ca-agent-next/.venv/bin/python scripts/unittest_gate.py --output-dir /private/tmp/ca-pr148-r2-gate` | **636/636 passed**，exit 0；host 52/52、plugin 93/93、review-context 86/86；0 failures/errors/skipped |
| `PYTHONPATH=... python scripts/review_context.py --help` | exit 0，usage/参数正常 |
| `git diff --check`（工作树） | exit 0 |
| `git diff --check 5863eb9..HEAD`、`33fd011..HEAD`、`86dcc01..HEAD` | 均 exit 0 |
| `git status --short`（写 Artifact 前） | 空，clean |
| `gh pr view 148 --json headRefOid,statusCheckRollup` | Head = `a02da172027dea61d249dfc08ccc4b86cc712a22`；有效 check 4 SUCCESS + 2 SKIPPED；rollup 另有 3 条同 SHA 的 CANCELLED 重复/被取代 run；无 FAILURE |
| `gh pr checks 148` | Generate review context pass、Python Lock Consistency pass、Bootstrap Policy Check skipping、Python Toolchain Policy pass、Trusted SR-003 SHA provenance pass |

`unittest_gate.py` 的 `TRUSTED_SHA_FAIL_CLOSED: ValueError: MERGE_GROUP_NOT_QUALIFIED` 是本地非 merge-group 环境下的 fail-closed 诊断；`overall_exit_code=0`、636/636 与逐 suite exit 0 为准，不作为失败证据。

## 3. R1-01～R1-06 闭合表

| 上轮项 | 原严重度 | 本轮状态 | 固定 Head 证据与判断 | 本轮残余 |
|---|---|---|---|---|
| **R1-01**：§11.4 旧七类冲突表 | P1 | **CLOSED** | `SR-017:185-198` 已重写为 12 个稳定标签；程序化提取 SR 12 个唯一标签、F06 §4.2.7 优先级表 12 个，集合相同、无重复；SR 表序与 `F06:227-235` 的优先级 1→9 完全一致。`SR-017:197-198` 有 artifact missing/mismatch 行；`SR-017:174` 用 `negative-unsupported-continuation-n2`，`SR-017:173` 用 `negative-conflict-new-continuation`，两类分开；`SR-017:177` 有 artifact 固定路径。`SR-017:191/192` 的 conflict/unsupported 触发条件不混用。旧 fixture 名在活动条款中已无（仅 `F06:534` 修订历史）；“七类”仅 `SR-017:236` 修订历史；活动文字为“12 个唯一稳定标签”（`SR-017:156`），其余“七项”指 #103 的七项缺口，不是标签数。 | 标签触发的细节级差异见 R2-04；不影响标签集合与优先级闭合。 |
| **R1-02**：文档头 F06 版本 | P2 | **NOT CLOSED** | `SR-017:15` 的“设计依据”仍写 F06 **v0.3.12** §4.1、§4.2、§6～7；而同文 `SR-017:8`、`:55`、`:86`、`:114`、`:135`、`:141`、`:202` 及索引 `:65`/`:165`、SR-009 `:11`/`:61`/`:69`/`:82` 均为 v0.3.14。`SR-017:236` 修订记录却写“文档头 F06 版本同步”，PR 正文 Round 1 整改段也把“SR-017 头 F06 版本”列为已修；与实际 Head 不符。 | **P2 R2-01**：正式设计依据指向 v0.3.12（该版尚无本轮的 12 标签/artifact 契约），与正文 v0.3.14 跨版本；修订记录/正文属虚报闭合。 |
| **R1-03**：unsupported fixture 旧命名 | P2 | **CLOSED** | `F06:206` 与 `SR-017:174` 均已改为 `negative-unsupported-continuation-n2/`；活动条款中无 `negative-conflict-continuation-request-type/`；旧名只出现在 `F06:534` 修订历史。 | 无。 |
| **R1-04**：标签重叠与优先级 | P2 | **PARTIAL** | `F06:225-235` 新增唯一标签与 1→9 优先级，SR `:183` 引 F06 为权威；冲突/未知/缺失的旧重叠部分收敛。但 `REJECT_N2_TYPE_UNSUPPORTED`（`F06:245`，优先级 #3）与 `REJECT_UNSUPPORTED_CONTINUATION_N2`（`F06:242`，优先级 #4）对 `0xD4` + 已知非 completion N2（如 `PDU_RES_MOD_CFM`）仍可同时命中；#3 在 #4 前，可能先取 N2_TYPE，而 fixture `negative-unsupported-continuation-n2` 及 `F06:230/242` 期待 UNSUPPORTED。另 `CONTINUATION_ARTIFACT_MISSING`（`F06:251`）含“descriptor 与 discriminator 不对应”，与 `CONTINUATION_ARTIFACT_MISMATCH`（`F06:252`）“数量/类型不一一对应”字面重叠；优先级 #9 未把“双 discriminator 仅一个 descriptor”的情形唯一分派。`F06:175` 只列“零 descriptor 或 descriptor 多于 discriminator”，未明说“少于 discriminator”时的标签。 | **P2 R2-02**：`expected.reject.json` 仍非唯一；`F06:534` 修订记录“消除…描述符错配重叠”不成立。 |
| **R1-05**：artifact fixture 路径与“七类”计数 | P2 | **CLOSED** | `F06:218-219` 新增 `negative-artifact-missing/`、`negative-artifact-mismatch/` 及断言；`SR-017:177` 有对应固定路径；`SR-017:156` 已改“12 个唯一稳定标签”；活动条款无“七类”。 | Host 身份泄漏标签仍以 `AC-009-05` 为外部证据（见 R2-04），不属于 artifact fixture 缺失。 |
| **R1-06**：PR 正文 gate/文件清单 | P2 | **CLOSED** | 正文写 `636/636`、Head `a02da17`、F06 v0.3.14 / SR-017 v0.2.24 / SR-009 v0.2.20 / 索引 v0.3.107；相对 Base 仅 4 docs，`仅 docs 变更` 为真；Head 实跑 636/636 一致。 | 正文仍未写出 prior review 要求的 main-sync 增量说明（“仅 docs 变更”本身不假）；文档头虚报归 R2-01。 |

## 4. Findings

### P0

无。

### P1

无。

### P2

#### R2-01（P2）R1-02 未闭合：SR-017 文档头仍指 F06 v0.3.12，修订记录/PR 正文虚报已同步

- **位置：** `docs/SR/SR-017-业务插件设计移交.md:15`；对照 `:8`、`:55`、`:86`、`:114`、`:135`、`:141`、`:202`，`:236`；PR #148 正文 Round 1 整改段。
- **事实：** 文档头“设计依据”仍为 F06 **v0.3.12**；正文与索引、SR-009 的活动引用均为 **v0.3.14**。本轮 diff 把“下一步”、§11.1/§11.5 及正文版本引用升到 v0.3.14，并重写 §11.3/§11.4，但未改 `:15`；`SR-017:236` 却声称“文档头 F06 版本同步”，PR 正文也把该项列为已修。
- **影响：** 设计依据是 SR 的正式元数据；v0.3.12 尚无本轮的 12 标签表与 artifact fixture/priority 契约。实现/审计者若只按文档头取版本，会回到 P1 修复前的 F06 语义，形成跨版本歧义。该问题本身是元数据/可追溯性缺陷，不改变已写正文的 12 标签内容，故按 P2 记录，但不应在合入前保留虚报。
- **建议：** 将 `:15` 改为 F06 v0.3.14 §4.1/§4.2/§6～7；把 `:236` 的“文档头 F06 版本同步”改为与事实一致，或在真正修改后再声明；PR 正文同步修正。

#### R2-02（P2）R1-04 残余：唯一标签优先级仍未消除两组重叠

- **位置：** `F06:229-235`、`:242`、`:245`、`:251-252`、`:175`、`:218-219`；`SR-017:190`、`:192`、`:197-198`。
- **事实（N2 类型重叠）：** `REJECT_N2_TYPE_UNSUPPORTED`（`F06:245`）含“N2 类型未知、缺失、自由字符串或不在三类 completion/本 profile 已知分类集合”；`REJECT_UNSUPPORTED_CONTINUATION_N2`（`F06:242`）为“`0xD4` 与三类 completion 之外的 N2 类型同现”。`0xD4` + 已知非 completion（如 `PDU_RES_MOD_CFM`）按字面可同时命中两者；优先级 #3（N2_TYPE）在 #4（UNSUPPORTED）之前，first-match 可能取 N2_TYPE，与 `F06:230`、`:242` 及 fixture `negative-unsupported-continuation-n2` 期待的 UNSUPPORTED 不一致。`SR-017:190/192` 复制了同一对触发条件。
- **事实（artifact 重叠）：** `CONTINUATION_ARTIFACT_MISSING`（`F06:251`）含“或 descriptor 与 discriminator 不对应”，`CONTINUATION_ARTIFACT_MISMATCH`（`F06:252`）含“数量/类型与 discriminator 不一一对应或 slot 错配”；双 discriminator 但仅一个 descriptor 同时命中两者。#9 只写“零 descriptor→MISSING；数量/类型不一一对应→MISMATCH”，但 MISSING 行的“不对应”仍覆盖非零错配，未实现唯一分派。`F06:175` 只列“零 descriptor 或 descriptor 多于 discriminator”，未明说少于 discriminator 时的标签；`F06:218-219` 的两个 fixture 断言也互相覆盖。
- **影响：** `expected.reject.json` 被定义为稳定唯一标签，但目标仓对上述输入仍可能选不同标签；`negative-unsupported-continuation-n2`、`negative-artifact-missing`、`negative-artifact-mismatch` 的证据不可唯一复现，AC-017-02 的负例验收仍有歧义。`F06:534` 的“消除…描述符错配重叠”因此不成立。
- **建议：** 明确 `REJECT_N2_TYPE_UNSUPPORTED` 只覆盖未知/缺失/自由字符串；已知但非 completion 的 N2 在 `0xD4` 下固定为 `REJECT_UNSUPPORTED_CONTINUATION_N2`（或把 N2_TYPE 排到 UNSUPPORTED 之后，并改写触发条件）。将 `CONTINUATION_ARTIFACT_MISSING` 限定为“零 descriptor”；任何非零但数量/类型/slot 与 discriminator 非一一对应（含双 discriminator 仅一 descriptor）固定为 `CONTINUATION_ARTIFACT_MISMATCH`，并同步 `F06:175`、`:218-219`、SR-017 两行。

#### R2-03（P2）F06 §4.2.4/:162 仍用 `N2_TYPE_UNSUPPORTED`，与 §4.2.7 的 12 标签冲突

- **位置：** `F06:150`、`:162`、`:230`、`:242`、`:245`；`SR-017:192`。
- **事实：** §4.2.4 的 continuation 拒绝表把“N1 `0xD4` + 非三类 completion N2”写成“拒绝整个 ingress（`N2_TYPE_UNSUPPORTED`）”；§4.2.3 `:150` 也把已知非 completion 值/自由字符串称为 `N2_TYPE_UNSUPPORTED`。但 §4.2.7 的稳定标签表把同一 `0xD4` + 非 completion 场景固定为 `REJECT_UNSUPPORTED_CONTINUATION_N2`（`:230`、`:242`），而 `N2_TYPE_UNSUPPORTED` 不是 12 个 `REJECT_*` 稳定标签之一。SR-017 §11.4 `:192` 使用的是正确的 `REJECT_UNSUPPORTED_CONTINUATION_N2`。
- **影响：** 同一 F06 内对同一 fail-closed 分支存在两个名称；目标仓若按 §4.2.4 实现，会产出 12 标签表之外的拒绝类别，与 SR-017/`expected.reject.json` 不一致。该问题在 0.3.13 引入唯一标签表时已存在，本 PR 未修，且与“唯一稳定标签”目标相抵。
- **建议：** 把 `:162` 改成 `REJECT_UNSUPPORTED_CONTINUATION_N2`；`§4.2.3:150` 区分“未知/自由字符串→`REJECT_N2_TYPE_UNSUPPORTED`”与“0xD4 + 已知非 completion→`REJECT_UNSUPPORTED_CONTINUATION_N2`”，避免把概念类别与稳定标签混写。

#### R2-04（P2）SR-017 §11.4 的 `REJECT_HOST_IDENTITY_LEAK` 触发条件窄于 F06，验收矩阵不完整

- **位置：** `SR-017:196`；`F06:126`、`:143`、`:250`；`SR-009:62`。
- **事实：** F06 §4.2.7 的 `REJECT_HOST_IDENTITY_LEAK` 触发条件覆盖“normalized wrapper、`discriminator`、descriptor、`ingress.ack` 或 `delivery.result`”出现禁止的 Host 身份，并明确原始 OAS3 `request` 内合法字段不按本类拒绝；SR-017 §11.4 只写 `ingress.ack` 与 `delivery.result`，未列 wrapper/discriminator/descriptor。证据也只写“AC-009-05 ack/delivery 负例”，而 AC-009-05 主要覆盖 ack/delivery 身份泄漏，未覆盖 closed object 中的 `runId`/`skillId`/`artifactRef` 等。
- **影响：** SR-017 §11.4 是 AC-017-02 的验收矩阵；若实现只在 ack/delivery 测试该标签，normalized wrapper/discriminator/descriptor 注入 Host 身份的输入可能不被验收覆盖，与 F06 §4.2.2/§4.2.7 的 fail-closed 规则不一致。该差异属覆盖/触发条件精度，不是新的 3GPP 字段或设计方向变化。
- **建议：** 把 `SR-017:196` 的触发条件扩为 F06 的完整范围（wrapper/discriminator/descriptor + ack/delivery，deliveryId 例外，原始 OAS3 `request` 不按本类拒绝）；证据补一个 closed-object 身份泄漏负例，或明确引用 F06 的 envelope/descriptor 校验作为证据。

## 5. 新矛盾、重复与过度声明检查

- **未发现新字段发明：** 12 个 `REJECT_*`/`CONTINUATION_ARTIFACT_*` 是 `expected.reject.json` 的设计拒绝类别，不是 IPC `error.code`，也未新增 3GPP 属性；本 PR 只改 docs。
- **未发现新的 conflict/unsupported 混用（SR-017 §11.4）：** `REJECT_CONFLICT_NEW_CONTINUATION` 与 `REJECT_UNSUPPORTED_CONTINUATION_N2` 已拆开；但 F06 §4.2.4/:162 残留旧类别名，见 R2-03。
- **过度声明：** `SR-017:236` 的“文档头 F06 版本同步”“关闭 R1-01 P1/R1-02～R1-05”与 Head 不符（R1-02 NOT CLOSED、R1-04 PARTIAL）；`F06:534` 的“消除…描述符错配重叠”不成立；PR 正文 Round 1 段把 header 修复列为已完成。以上分别见 R2-01/R2-02。
- **状态边界保持：** AC-017-02 仍 **FAIL/NOT_RUN**（`SR-017:114`、`:203`）；SR-017 仍 **DRAFT**（`:7`、`:204`）；F06 仍“设计待评审”；索引仍 `REVIEW_REQUESTED`；未发现 READY/PASS/APPROVED 虚报。
- **格式/结构：** F06/SR-017/SR-009/索引修订表列数正常；相对链接目标存在；`git diff --check` 无空白错误。
- **CI 说明：** rollup 中 3 条 CANCELLED 与有效 SUCCESS 同为 Head `a02da17`，属重复 trigger 的被取代运行；当前有效 check 无 FAILURE。

## 6. Verdict

**APPROVE_FOR_READY（0 P0 / 0 P1 / 4 P2）。**

- **R1-01（P1）：CLOSED。** §11.4 已是 F06 的 12 个唯一标签与优先级顺序；artifact rows/paths、unsupported/conflict 分离、“七类”清理均完成。
- **R1-02（P2）：NOT CLOSED。** 文档头 `:15` 仍 F06 v0.3.12，正文/索引为 v0.3.14；修订记录与 PR 正文虚报同步（R2-01）。
- **R1-03（P2）：CLOSED。**
- **R1-04（P2）：PARTIAL。** 优先级表已加，但 N2_TYPE/UNSUPPORTED 与 MISSING/MISMATCH 两组重叠仍可同时命中（R2-02）。
- **R1-05（P2）：CLOSED。**
- **R1-06（P2）：CLOSED。** gate 636/636、Head、版本、文件范围准确；main-sync 说明仍不显式，但不构成虚假文件声明。

**批准边界：** 按本轮规则，P2-only 且 R1-01 已闭合，故可进入 READY 讨论；这不是“R1 全闭合”，也不表示 AC-017-02 PASS、SR-017 READY、目标仓实施/测试 PASS。R2-01/R2-02 应在合入前修复（尤其 R2-01 是一行元数据；R2-02 影响 `expected.reject.json` 唯一性），R2-03/R2-04 应在目标仓 Schema/fixture 冻结前修复。未合入、未标 ready、未编辑既有评论或 PR 正文。

## 7. 评论与 Artifact 回填

- **Top-level comment databaseId/URL:** `7256896422` / https://github.com/odango-chan/ca-agent-next/pull/148#issuecomment-7256896422
- **Posted at:** 2026-11-29T13:54:47Z（2026-11-29 21:54 Asia/Shanghai）
- **Posting mode:** 新 top-level comment；未编辑 Round 1 评论 `7256721299` 或 PR 正文。
- **First artifact push commit:** `686be79f7c58b24c07ff1e5228b210e9d0b54836`（本轮评论链接指向该版本；本记录追加后另有 Artifact 提交）。
- **Read-back:** GraphQL `repository.pullRequest.comments(last:3)` 返回 `databaseId=7256896422`、URL 与题头一致；Round 1 评论仍为 `7256721299`。
- **Review branch:** `review/pr148-r2`；**Reviewed head:** `a02da172027dea61d249dfc08ccc4b86cc712a22`。

<!-- COMMENT_IDS -->