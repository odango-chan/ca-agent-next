# PR #148 Round 1 独立设计评审

- **Review Round:** 1
- **Repository:** odango-chan/ca-agent-next
- **PR:** #148（OPEN、非 Draft；Head 分支 `docs/issue-103-sr017-review-followups`）
- **Base SHA:** `5863eb94d650fd8462c3771fd7df9a0f5aeb52c1`（main，PR #147 之后）
- **Head SHA:** `86dcc01710351e75d83f0a98f89ffa8a6460194d`（短 SHA `86dcc01`，已核对完整 SHA）
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，独立上下文；未参与本文档编写）
- **Scope:** 设计增量 `33fd011..86dcc01`（4 个 docs 文件）；main-sync 代码 `33fd011..5863eb9`（7 个产品文件）；PR #146 Round 3 评论 `7256327026`；Issue #103；F06 v0.3.13 §4.1/§4.2、SR-017 v0.2.23、SR-009 v0.2.19、SR 总索引 v0.3.106。
- **独立性:** 本轮评审在 fresh context 中独立进行，未编写被审文档；PR #146/#148 既有评论与 PR 正文只读，未编辑；结论仅覆盖上述固定 Head，不外推到其后提交。

## 1. 固定快照与增量可分性

| 集合 | 文件 | 证据 |
|---|---|---|
| 设计增量（提交 `753273b`） | 4 docs：F06、SR-017、SR-009、SR 总索引 | `git diff --name-only 33fd011..86dcc01` 的 docs 侧仅这 4 个；`git diff 33fd011..86dcc01 -- docs` patch hash `4915828ef58db60b396def4cce4eeb36963ec08d` 与 `33fd011..753273b -- docs` 完全相同 |
| main-sync（PR #147 / SR-008） | 7 个产品/示例/测试文件 | `git diff --name-only 33fd011..5863eb9` 为 `examples/*`、`src/ca_agent_next/runtime/*`、`tests/test_echo.py`；其 patch hash `618c4d258a4990e8261a386d765c815a10aa174b` 与 `33fd011..86dcc01` 的 code 侧完全相同；`git diff --quiet 5863eb9 86dcc01 -- src tests examples` exit 0 |
| 对 Base `5863eb9` 的实际 PR diff | 仅 4 docs | `git diff --name-only 5863eb9..86dcc01` 只有 F06、SR-017、SR-009、索引 |

**结论：** 设计增量与 main-sync 代码在文件级和 patch 级均可分离。`753273b` 只改 4 份文档；7 个代码文件与 main-sync 基线 `5863eb9` 逐字节一致，本 PR 未创作或修改产品代码。`git log` 中 Head 为 `86dcc01`（merge main）且 Base `5863eb9` 是其祖先。

## 2. 门禁与 CI 证据

| 命令 | 结果 |
|---|---|
| `PYTHONPATH=/private/tmp/ca-pr148-r1/src python scripts/unittest_gate.py --output-dir /private/tmp/ca-pr148-r1-gate` | **636/636**，exit 0；host 52/52、plugin 93/93、review-context 86/86；无 failure/error/skip |
| `PYTHONPATH=... python scripts/review_context.py --help` | exit 0，参数面正常 |
| `git diff --check`（工作树）及 `33fd011..86dcc01`、`Base..Head` | 均 exit 0；无空白错误。既有 Markdown 硬换行双空格在未改行中，未触发新增告警 |
| `git status --short`（写 artifact 前） | 空，clean |
| `gh pr view 148 --json headRefOid,statusCheckRollup` | Head 与 `86dcc01...` 一致；4 个 SUCCESS（Python Toolchain Policy、Generate review context、Trusted SR-003 SHA provenance、Python Lock Consistency）+ 1 个 SKIPPED（Bootstrap Policy Check），无 FAILURE/CANCELLED |

说明：gate stderr 打印一条 `TRUSTED_SHA_FAIL_CLOSED: ValueError: MERGE_GROUP_NOT_QUALIFIED` 诊断；整体 exit 0、636/636 通过，属该测试的 fail-closed 日志，不作为失败证据。PR 正文所写 **620/620** 与固定 Head 实跑 **636/636** 不一致（main-sync 新增 SR-008 测试），见 R1-06。

## 3. R3-01～R3-04 闭合表

| 上轮项 | 状态 | 固定 Head 证据 | 残余/边界 |
|---|---|---|---|
| R3-01 | **CLOSED**（F06 设计范围） | F06:126 明确「本节 `payload` 专指 `ingress.event.payload` 四键 normalized payload；完整 IPC envelope 见 §4.1」；F06:94 的 envelope 字段与 IPC §5:115 一致；F06:175 明确 continuation payload schema 只校验四键、**不校验 `artifacts[]`**，Plugin 发布前与 Host 接收后各自强制至少一个 confirmation descriptor，零/多于 discriminator 时以 `CONTINUATION_ARTIFACT_MISSING`/`MISMATCH` 拒绝；F06:235-236 给出标签。F05 §8:259/262 的 Host「校验 Event Schema / 必需 part」与 IPC §5:115 的 envelope 描述可作为该边界的一般校验落点 | 标签边界与 fixture 路径仍未闭合，见 R1-04/R1-05；SR-017 验收矩阵未列 artifact 标签，并入 R1-01。现行 Host 代码 `plugins/manager.py:865-873` 在 SR-003 slice 中整体拒绝 artifacts，本 PR 未改产品，故这是目标设计规则而非当前产品证据 |
| R3-02 | **NOT CLOSED** | F06:219-236 已建立 12 个稳定标签并拆分 conflict/unsupported（F06:226 明确「不得与 `REJECT_CONFLICT_*` 混用」）；但 SR-017 §11.4 仍与 Base **逐字节相同**，把 `0xD4` + N2 非 completion 并入「新操作/continuation 冲突」，且全表无 `REJECT_*`/`CONTINUATION_ARTIFACT_*` 标签；SR-017:173 仍把 unsupported fixture 列在「冲突负例」；SR-017:226 修订记录声称改了 §11.4，`git diff 33fd011..86dcc01 -- SR-017` 却没有任何 §11.4 hunk | 见 **R1-01（P1，阻断）**；另见 R1-03/R1-05 |
| R3-03 | **CLOSED** | SR-009:4 版本 `0.2.19`；SR-009:11 文档头设计依据已是 F06 **v0.3.13** §2～5/§4.1/§4.2/§13.7/§14；AC-009-04（:61）、§5.1（:69/:82）同步 v0.3.13；v0.3.10/v0.3.12 仅出现在修订记录历史行（:153-:155），不是活动引用。索引 §2.1 的 v0.2.16/F06 v0.3.10 行属 2026-11-27 第三轮历史评审基线，非当前活动引用 | 无阻断 |
| R3-04 | **CLOSED**（版本/文件清单/索引阶段） | PR 正文列出 F06 v0.3.13、SR-017 v0.2.23、SR-009 v0.2.19、索引 v0.3.106，且不再漏列 SR-009（正文已含「SR-017 v0.2.23、SR-009 v0.2.19」）；索引 SR-017 阶段为 `REVIEW_REQUESTED`（索引:65/:165），不再写 `PENDING_REVIEW`；与 body 的 delta 描述一致 | 正文验证数字 620/620 与 Head 不一致，见 **R1-06（P2）**；不影响 R3-04 的版本/文件清单结论 |

## 4. Findings

### P0

无。

### P1

#### R1-01（阻断）R3-02 未闭合：SR-017 §11.4 验收矩阵仍把 unsupported 归入 conflict，且修订记录虚报已改

- **位置：** `docs/SR/SR-017-业务插件设计移交.md:183`（§11.4 冲突行）、`:173`（§11.3「冲突负例」）、`:156`（「七类拒绝总则」）、`:226`（0.2.23 修订记录，声称改 §11.4）。
- **事实：** `git show 33fd011:docs/SR/SR-017-...` 与 Head 的 §11.4 内容完全相同（逐字节）；`git diff 33fd011..86dcc01 -- docs/SR/SR-017-...` 只有 header、§11.1/§11.2、§11.5、修订记录等 hunk，**没有任何 §11.4 hunk**。固定 Head 的 §11.4 仍写「新操作/continuation 冲突｜`0xC9`/`0xD1` 与三类 completion 同现；`0xD4` 与 N2 非 completion 同现｜`negative-conflict-new-continuation`、`negative-conflict-continuation-request-type`」，即 R3-02 原先指出的那一行原样保留；整表没有 `expected.reject.json` 的稳定标签，也没有 `CONTINUATION_ARTIFACT_MISSING/MISMATCH` 类别。
- **矛盾：** F06:226 已把该分支定义为 `REJECT_UNSUPPORTED_CONTINUATION_N2` 并规定「不得与 `REJECT_CONFLICT_*` 混用」；F06:235-236 新增 artifact 标签；而 SR-017 §11.3/§11.4 仍按 conflict 归类，§11.2 行 3（:154）却已改称「两类拒绝分支（冲突/不支持）」并称该负例为 `REJECT_UNSUPPORTED_CONTINUATION_N2`，同文自相矛盾。PR 正文声称 R3-02 关闭、索引:369 写「完成设计评审 P2 后续」，均被此残留否定。
- **影响：** SR-017 §11.4 是 AC-017-02 的 fail-closed 验收矩阵。实现/验收者按该矩阵会把 `0xD4` + 非 completion 记为 conflict，并与 F06 的稳定标签不一致；同时又缺少 artifact 缺失/错配的验收行，导致 `expected.reject.json` 的标签无法由验收矩阵唯一推出。因 R3-02 是本 PR 的既定目标，此矛盾属设计契约层面的阻断项，不是文案瑕疵。
- **建议：** 重写 SR-017 §11.4 为与 F06 §4.2.7 一致的稳定标签表（或明确「标签唯一权威为 F06 §4.2.7」并给出逐条映射）；把 `0xD4` + 非 completion 从 conflict 行拆出；补 `CONTINUATION_ARTIFACT_MISSING/MISMATCH` 与 Host 身份泄漏的验收行；更新 §11.3「冲突负例」标题与 §11.2「七类」计数；修正 0.2.23 修订记录的章节声明；fixture 旧名处理见 R1-03。

### P2

#### R1-02（P2）SR-017 文档头仍引用 F06 v0.3.12，与正文/索引的 v0.3.13 不一致

- **位置：** `docs/SR/SR-017-业务插件设计移交.md:15`。
- **事实：** 文档头「设计依据」仍写 F06 **v0.3.12** §4.1、§4.2、§6～7；而文档头下一行（:8）、§2（:55）、SR017-C（:86）、AC-017-02（:114/:135）、§11.1（:141）、§11.5（:193）及索引:65/:165 全部写 F06 **v0.3.13**。该 stale 引用属活动元数据，不是修订记录历史项。它与 R3-03 在 SR-009 已修正的头版本问题同类，但 SR-017 自身漏改。
- **建议：** 文档头改为 F06 v0.3.13 §4.1、§4.2、§6～7（或明确 §4.2 为新增契约范围），并保持全 PR 单一活动版本。

#### R1-03（P2）unsupported 分支的固定 fixture 路径仍以 `negative-conflict-...` 命名

- **位置：** F06:206（`negative-conflict-continuation-request-type/`）、SR-017:173/:183。
- **事实：** F06:206 把「N1 `0xD4` + N2 非 completion」的固定 case 目录仍命名为 `negative-conflict-continuation-request-type/`；但 F06:226 已规定该分支是 `REJECT_UNSUPPORTED_CONTINUATION_N2`、不得与 `REJECT_CONFLICT_*` 混用。SR-017:154 已称其为 unsupported 负例，SR-017:173/§11.4 又把它列入「冲突负例」。固定路径是规范值（SR-017:177 明确路径变化须走设计修订，实施 PR 不得静默改道），因此仅在实现时改路径不可行。
- **影响：** 即使 §11.4 改成标签表，fixture 名仍向实现者传递 conflict 语义；`expected.reject.json` 的标签与目录名冲突，仍属 R3-02 的残留混用。
- **建议：** 通过设计修订把路径改为 `negative-unsupported-continuation-request-type/`（或等价名），或在 F06/SR-017 明确记录「旧名为历史路径，其 `expected.reject.json` 标签固定为 `REJECT_UNSUPPORTED_CONTINUATION_N2`」；两者择一，不能继续无说明地双轨。

#### R1-04（P2）稳定拒绝标签表存在重叠触发条件，未给唯一优先级

- **位置：** F06:226/:227/:229、:235/:236，配合 :175。
- **事实：**
  - `CONTINUATION_ARTIFACT_MISSING`（:235）含「descriptor 与 discriminator 不对应」，`CONTINUATION_ARTIFACT_MISMATCH`（:236）含「数量/类型与 discriminator 不一一对应」，两者对同一输入同时成立；F06:175 只明确「零 descriptor」与「descriptor 多于 discriminator」的映射，未覆盖双 discriminator 但仅一个 confirmation descriptor 的情形（数量少于 discriminator）。
  - `REJECT_UNSUPPORTED_CONTINUATION_N2`（:226）与 `REJECT_N2_TYPE_UNSUPPORTED`（:229）都匹配「`0xD4` + 未知 N2 类型」；前者只说不得与 `REJECT_CONFLICT_*` 混用，未规定与前者的优先级。
  - `REJECT_MISSING_DISCRIMINATOR`（:227）与 `REJECT_N2_TYPE_UNSUPPORTED`（:229）在「携带 N2 part、无 N1、`n2SmInfoType` 缺失」时同时成立。
- **影响：** `expected.reject.json` 被定义为「稳定」标签，但同一负例可对应多个标签，且无 first-match/precedence 规则；目标仓与验收方可能选不同标签，削弱 R3-02 的「唯一标签」目标。
- **建议：** 增加优先级/判定顺序（如按表序 first-match），并明确：零 descriptor→MISSING；≥1 descriptor 但数量/类型/slot 与 discriminator 非一一对应（含双 discriminator 仅一 descriptor）→MISMATCH；`0xD4` + 未知 N2→二选一（建议优先 `REJECT_N2_TYPE_UNSUPPORTED` 或明确 `REJECT_UNSUPPORTED_CONTINUATION_N2` 优先），并同步 §4.2.5 的措辞。

#### R1-05（P2）新增 artifact 标签缺少固定 fixture 路径，且「七类」计数已过时

- **位置：** F06:182-218（§4.2.6 最小用例表）、F06:219-236（§4.2.7 标签表）、SR-017:156。
- **事实：** F06 §4.2.6 的最小用例表没有 `negative-continuation-artifact-missing/`、`negative-continuation-artifact-mismatch/`，也没有独立的 Host 身份泄漏 Event 负例；但 F06:235-236 与 :234 已把这些列为稳定标签，且 R3-01 的核心负例正是零 confirmation artifact。SR-017:156 仍称 F06 §4.2.7 为「七类拒绝总则」，而固定 Head 表已是 12 个标签（10 个 `REJECT_*` + 2 个 `CONTINUATION_ARTIFACT_*`）。
- **影响：** R3-01 的「零 Artifact continuation」虽有了规则，但没有固定 case 路径可验收；R3-02 的标签表完整性在 fixture 层不闭合，AC-017-02 的目标仓证据路径不完整。
- **建议：** 在 §4.2.6 增补两个固定 case 目录及断言（零 descriptor / 数量-类型不对应），并决定 Host 身份泄漏 Event 负例的固定路径；同步 SR-017 §11.2 的类别计数为 12（或改写「按 F06 §4.2.7 全表」以免数字漂移）。

#### R1-06（P2）PR 正文验证数字仍为 620/620，且未说明 main-sync 代码增量

- **位置：** PR #148 正文「验证」与「变更」段。
- **事实：** 正文写 `scripts/unittest_gate.py` **620/620**，固定 Head 实跑为 **636/636**（host 52/plugin 93/review-context 86；main-sync 的 `tests/test_echo.py` 增加了 16 项）。正文「仅 docs 变更」相对 Base `5863eb9` 为真（PR diff 仅 4 docs），但 `33fd011..86dcc01` 的提交历史包含 7 个 SR-008 代码文件；正文未说明 main-sync，读者若按上一轮 Head 比较会误读 delta。版本/文件清单本身准确。
- **影响：** R3-04 所要求的版本与文件清单已闭合，但验证证据与固定 Head 不一致，属 PR 证据准确性问题；不影响设计内容。
- **建议：** 正文更新为 636/636，并加一句「相对 Base 仅 4 docs；SR-008 代码来自 main-sync，与 `5863eb9` 相同」；或同时列出 Base/Head 与设计增量范围。

## 5. 新矛盾/过度声明与状态边界

- **未发现新的字段发明：** 新标签是 `expected.reject.json` 的设计拒绝类别，F06:189 已明确「该标签不是 IPC `error.code`」；envelope 字段（F06:94）与 IPC §5:115 一致；未新增 3GPP 字段，未改产品/外部仓。
- **AC-017-02 仍 FAIL/NOT_RUN：** SR-017:114/:129/:194 与索引:65/:165 均保持；本 PR 未伪造 PASS。
- **SR-017 仍 DRAFT：** 文档头:7、§11.5:195、索引:41/:97 均保持 DRAFT；`REVIEW_REQUESTED` 只是设计阶段候选。
- **设计批准边界：** 即使本轮通过，也只表示固定 Head 的设计输入达到门槛，不表示 SR READY、实施/测试 PASS，不授权目标仓实施、不合入、不标 ready。
- **现行 Host 证据边界：** `src/ca_agent_next/plugins/manager.py:865-873` 在 SR-003 slice 中整体拒绝 artifacts（`ARTIFACT_CHANNEL_NOT_CONFIGURED`）；R3-01 的 Host 侧强制是目标设计规则，不是当前产品能力，不能当作 Host/OM/E2E PASS 证据。

## 6. Verdict

**NEEDS_REVISION**（0 P0 / 1 P1 / 5 P2）。

- R3-01 **CLOSED**（F06 设计范围；P2 残余 R1-04/R1-05）
- R3-02 **NOT CLOSED**（R1-01 P1）
- R3-03 **CLOSED**
- R3-04 **CLOSED**（版本/文件清单；R1-06 P2 为正文证据数字）

因 R3-02 未闭合且存在 1 个 P1，**不满足 APPROVE_FOR_READY**；本轮不批准 READY，不表示 AC-017-02 PASS、SR-017 READY 或产品 PASS。未合入、未标记 ready。

## 7. Follow-ups

1. **R1-01（P1）：** 重写 SR-017 §11.4 为 F06 §4.2.7 的稳定标签映射；拆分 unsupported 分支；补 artifact 缺失/错配与 Host 身份行；修正 §11.3、§11.2 计数与 0.2.23 修订记录。
2. **R1-02（P2）：** SR-017 文档头 F06 版本改为 v0.3.13。
3. **R1-03（P2）：** 处理 `negative-conflict-continuation-request-type/` 的 legacy 命名/标签映射。
4. **R1-04（P2）：** 给标签表加唯一优先级，覆盖双 discriminator 仅一 descriptor 的情形。
5. **R1-05（P2）：** 补 artifact missing/mismatch 的固定 fixture 路径，更新「七类」计数。
6. **R1-06（P2）：** PR 正文更新 636/636 并说明 main-sync 代码增量。

## 8. 评论与 Artifact 回填

- **Top-level comment databaseId:** `7256721299`
- **Top-level comment URL:** https://github.com/odango-chan/ca-agent-next/pull/148#issuecomment-7256721299
- **读取方式：** `gh api graphql` 查询 `repository.pullRequest(148).comments`，按评论正文匹配回读；未编辑既有评论或 PR 正文。
- **Artifact commit:** `9b379a804e1ba77d9c5ee3899b27e087a352a80d`（评审正文）；回填本评论 ID 的最终提交 SHA 由评审代理在最终答复给出。