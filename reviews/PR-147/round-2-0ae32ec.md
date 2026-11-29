# PR #147 Round 2 独立评审（main sync 增量：docs-only delta，代码树不变）

- **Review Round:** 2（main sync 后增量复核）
- **Repository:** odango-chan/ca-agent-next
- **PR:** #147（OPEN，非 Draft）
- **Round-1 reviewed Head:** `f0395466827c032ebbb9d697680bbd5c57929b01`（Round 1：`APPROVE_FOR_READY`，0 P0 / 0 P1 / 6 P2）
- **New Head:** `0ae32ec054a11c490bbc3da5fb29e73203bdc6e5`（短 SHA `0ae32ec`，与 PR `headRefOid` 一致）
- **New Base/main:** `33fd0112771d82aca106b6a1a16df041225a93f1`（PR #146 merge，docs/issue-103 SR-017 契约闭合）
- **Common merge-base:** `6fe0b8c1fa3afac14d5e5bcf1fedd0bf51aa27dd`（= Round-1 Base）
- **Worktree:** `/private/tmp/ca-pr147-r2`，分支 `review/pr147-r2`
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，独立上下文；未参与本 PR 实现）
- **Scope（本轮）:** 仅审 main-sync 增量：`0ae32ec` 是否严格为 docs-only merge、产品代码/测试/示例树是否与 Round-1 受审 Head 逐字节一致、在 New Head 上重跑模块测试/gate/compileall、核对 New Head CI。Round-1 已完成的逐 AC 语义审计、计数断言审计与 P2 发现不重复展开。
- **独立性:** 未修改产品代码、测试、示例、CI 或 PR body；未 merge，未 mark ready；仅新增本评审文件并发布新的 top-level 评论。

## 1. 固定快照核对

| 检查 | 结果 |
|---|---|
| `git rev-parse HEAD` | `0ae32ec054a11c490bbc3da5fb29e73203bdc6e5`（完整 SHA，不是歧义缩写） |
| `git show -s --format=%P 0ae32ec` | `f0395466827c032ebbb9d697680bbd5c57929b01` + `33fd0112771d82aca106b6a1a16df041225a93f1` |
| `git show -s --format=%s 0ae32ec` | `Merge remote-tracking branch 'origin/main' into feature/issue-145-sr008-echo-e2e` |
| `git merge-base --is-ancestor f039546 0ae32ec` | `ANCESTOR_OK` |
| `git merge-base --is-ancestor 33fd011 0ae32ec` | `ANCESTOR_OK` |
| `git rev-list --count 33fd011..0ae32ec` | 4（3 个 Round-1 代码提交 + 1 个 merge） |
| `git status --short`（评审开始前） | 空（工作区干净） |
| 导入路径证明 | `ca_agent_next.__file__ == /private/tmp/ca-pr147-r2/src/ca_agent_next/__init__.py`；`sys.path` 含 `/private/tmp/ca-pr147-r2/src` |

Python：`/Users/xiaotuanzi/ConnectionAgent/ca-agent-next/.venv/bin/python`（3.14.6，uv 未使用）。所有命令 cwd 为 worktree，`PYTHONPATH=/private/tmp/ca-pr147-r2/src`。

## 2. Delta 分类：`f039546..0ae32ec` 确为 docs-only

`git diff --name-status f039546..0ae32ec` 仅 4 个文件，全部位于 `docs/`：

| 状态 | 文件 | 变更量 |
|---|---|---|
| M | `docs/SR/SR-009-OpenAMSM SBI 事件插件与二进制产物交接.md` | 18 行 |
| M | `docs/SR/SR-017-业务插件设计移交.md` | 138 行 |
| M | `docs/治理/SR 总索引.md` | 7 行 |
| M | `docs/设计说明书/F06-业务接入与集成/业务接入与OpenAMSM集成设计说明书.md` | 135 行 |

汇总：`4 files changed, 252 insertions(+), 46 deletions(-)`；新增/删除路径交集之外没有其余文件。

**合并正确性（无冲突手工解决、无丢失）：**

- `git diff 6fe0b8c..33fd011 -- docs` 与 `git diff f039546..0ae32ec -- docs` 的 **patch-id 完全相同**：`fc02a247917bad987f07714d05ac12674b675226`；两段 patch 文本逐字相同（`diff` 为空）。
- 结论：`0ae32ec` 对 docs 的部分精确等于 main 从共同基到 `33fd011` 的变更，没有把 PR 侧文档改写夹带进来，也没有丢 main 的文档改动。合并只做“取 main 的 docs + 保留分支的代码”。

**Delta 内容审阅（docs-only，不阻断代码验收）：**

- `SR-017` v0.2.19 → **v0.2.22**：登记 #103 设计闭合 §11（payload 四键封闭形状、Update 可选 `n2.request`、N1 `0xD4` + 三类 N2 completion、同请求双路、Schema/fixture 固定路径、fail-closed 矩阵、旧 ack 句取代）；状态行改为“阶段 READY 仅指 #95 静态范围；#103 增量 REVIEW_REQUESTED，AC-017-02 仍 FAIL/NOT_RUN”；修订表补齐 7 列。
- `F06` v0.3.10 → **v0.3.12**：新增规范性 §4.2（§4.2.1～§4.2.8），含 `delivery.result` 必须回显 `deliveryId`、禁止其他 Host 身份、Content-ID 归一化、continuation 双 slot 用 `anyOf`、CFM/NTY/MOD_IND 与 0xCC/0xCD 归入 stable unsupported 等 R2 修正。
- `SR 总索引` 0.3.103 → **0.3.105**：SR-017 阶段改为 `REVIEW_REQUESTED`（历史 READY 仅 #95 范围），AC-017-02 保持 FAIL/NOT_RUN。
- `SR-009` 0.2.16 → **0.2.18**：活动 F06 引用升级到 v0.3.12 §4.1/§4.2、F05 v0.4.19、IPC v0.2.10；状态词统一为 `REVIEW_REQUESTED`；未提升任何模块或生产状态。

上述均为设计/治理文档，与 SR-008 Echo 实现无关，属已合入 main 的 PR #146 内容经由 main sync 进入分支；不改变本 PR 的代码、契约实现或测试证据。

## 3. 代码树等价性（New Head 与 Round-1 受审 Head）

| 检查 | 结果 |
|---|---|
| `git diff --stat f039546..0ae32ec -- src tests examples` | **空**（无任何输出） |
| `src` 子树对象哈希 | `f039546:src` = `0ae32ec:src` = `c98104366ebedbb0d96462806ace4ccbffe14b8c` |
| `tests` 子树对象哈希 | `a4eac0b5b8d656a12bf91d076e1cd83ba0cd30db`（两 Head 相同） |
| `examples` 子树对象哈希 | `650f67cd278960d152a5e4f824ed5f7c29edb279`（两 Head 相同） |
| 7 个产品文件 blob | 全部 `SAME`：`examples/__init__.py` `49537d5a…`、`examples/echo/__init__.py` `5c49829f…`、`examples/echo/skill_only.py` `9df58625…`、`examples/echo/skills/echo-guide/SKILL.md` `a87bfff8…`、`src/ca_agent_next/runtime/__init__.py` `d1568885…`、`src/ca_agent_next/runtime/action.py` `25a159eb…`、`tests/test_echo.py` `fb4991ae…` |
| `6fe0b8c` vs `33fd011` 的 src/tests/examples | **空**（main 未改产品树，新 base 的产品树仍是共同基） |

**PR 代码 diff 内容不变：**

| 比较 | 结果 |
|---|---|
| `git diff --stat 6fe0b8c..f039546 -- src tests examples` | 7 files, `2090 insertions(+)`, 0 deletions |
| `git diff --stat 33fd011..0ae32ec -- src tests examples` | 7 files, `2090 insertions(+)`, 0 deletions |
| 两段 patch 的 `git patch-id --stable` | 均为 `d7533c49e267785a70a86f0f98c75c72bd4f4678` |
| 两段 patch 文本逐字 `diff` | 空（完全相同） |
| `git diff --name-status 33fd011..0ae32ec`（全路径） | 仅 7 个 `A`（新增）产品文件，无 docs、无其他改动 |

结论：New Head 的产品代码/测试/示例树与 Round-1 受审 Head **逐字节一致**；PR 相对新 base 的代码内容与 Round-1 时相对旧 base 的代码内容完全相同，main sync 未引入任何产品侧改动。

## 4. New Head 上的测试证据

| 命令 | 结果 |
|---|---|
| `python -m unittest discover -s tests -p test_echo.py -v` | **16/16 OK**，skip=0 |
| `python -m unittest discover -s tests -p test_catalog.py` | **52/52 OK** |
| `python -m unittest discover -s tests -p test_resolver.py` | **53/53 OK** |
| `python -m unittest discover -s tests -p test_importer.py` | **124/124 OK** |
| `python scripts/unittest_gate.py --output-dir /private/tmp/ca-pr147-r2-gate` | **636/636 passed**，`skipped=0`，`failures=0`，`errors=0`，`overall_exit_code=0`（host 52 / plugin 93 / review-context 86） |
| `python -m compileall -q src tests examples` | exit 0 |
| `git diff --check 33fd011..0ae32ec` | exit 0，无空白错误 |

说明：gate 日志中的 `TRUSTED_SHA_FAIL_CLOSED: ValueError: MERGE_GROUP_NOT_QUALIFIED` 是 `test_trusted_provenance.py::test_merge_queue_fails_closed_with_diagnostic` 的**预期 stderr**，该测试通过；`total.json` 为 `discovered=636 / tests_run=636 / passed=636 / skipped=0 / exit_code=0`，不是 gate 失败。

## 5. CI（New Head `0ae32ec`）

`gh pr view 147 --json headRefOid,baseRefOid,mergeStateStatus,statusCheckRollup`：

- `headRefOid` = `0ae32ec054a11c490bbc3da5fb29e73203bdc6e5`（与固定快照一致）；`baseRefOid` = `33fd0112771d82aca106b6a1a16df041225a93f1`；`state=OPEN`，`isDraft=false`。
- 7 个 check runs 全部 `COMPLETED`，无 `IN_PROGRESS` / `QUEUED` / 失败：
  - 6 × `SUCCESS`：Python Toolchain Policy、Generate review context、Module tests (ubuntu-latest, Python 3.12)、Module tests (windows-latest, Python 3.14.6)、Trusted SR-003 SHA provenance、Python Lock Consistency。
  - 1 × `SKIPPED`：Bootstrap Policy Check（路径过滤，非失败）。
- 轮询至全部完成后 `mergeStateStatus` 由 `UNSTABLE`（Windows 作业仍在跑）转为 **`CLEAN`**。
- 最终 `Module tests (windows-latest, Python 3.14.6)` 于 `2026-11-29T13:28:37Z` `SUCCESS`。

## 6. Delta 评审结论与 Findings

### 本轮新增发现

- **P0 = 0，P1 = 0，P2 = 0**。main sync 未引入产品代码、测试、示例或公共 API 变化；docs delta 与已合入 main 的 PR #146 一致，未发现夹带代码或状态提升（SR-017 仍 DRAFT / REVIEW_REQUESTED，SR-009 AC-009-04 仍 BLOCKED，SR 索引未提升任何模块为 VERIFIED）。
- 未发现：merge 冲突手工改写、main 文档丢失、代码被回退/重排、测试被修改以适配新 base。

### 沿用 Round 1 的 P2（非阻断，未在本轮 delta 中改变）

R1-01 同一 Run 并发 handle_event/deliver 无锁；R1-02 malformed EventEnvelope / str 子类鲁棒性；R1-03 重放忽略新 response channel、拒绝分支 obligation 未终结；R1-04 ActionBoundary 授权输入可构造、correlation 未参与校验；R1-05 部分计数断言为 0→0/同义反复；R1-06 负路径覆盖缺口与 `ACTION_REJECTION_CODES` 语义混淆。

上述位置与证据见 `reviews/PR-147/round-1-f039546.md` §5。代码树逐字节未变，故其结论与 Round-1 相同：均不阻断本 PR 的 AC-008-01 / AC-008-04 顺序、单通道、进程内模块范围；应在 Host 线程化/多通道/SR-007 扩展前处理。

## 7. Verdict

**APPROVE_FOR_READY**（针对 SR-008 AC-008-01 / AC-008-04 的本轮模块范围；Round 2 为 docs-only delta 复核）。

- Delta 结论：`f039546..0ae32ec` 仅 4 个 `docs/` 文件，patch 与 main 的 docs 增量逐字一致；产品代码/测试/示例树与 Round-1 受审 Head 逐字节相同（子树哈希 + 7 个 blob + patch-id 三重证明）。
- New Head 测试：`test_echo` 16/16、catalog 52/52、resolver 53/53、importer 124/124、gate 636/636 exit 0、compileall exit 0。
- CI：6 SUCCESS + 1 SKIPPED（路径过滤），全部 COMPLETED，`mergeStateStatus=CLEAN`。
- P0/P1 仍为 0；Round-1 的 6 个 P2 作为非阻断残留保留；整项 **SR-008 仍为 DRAFT**，模块 PASS 不升级 VERIFIED。
- 未声明 AC-008-02/03/05 与 EX-17（仍 BLOCKED / NOT_RUN）；未修改产品代码/测试，未 merge，未 mark ready。

## 8. Blockers / Follow-ups

**Blockers（不在本 PR 关闭范围，状态不变）：**

1. AC-008-02/03 **BLOCKED**：需正式 1.6.0 Echo Assurance Bundle、Compiler Verify、Deterministic/LLM-guided 正式 Binding。
2. AC-008-05 **BLOCKED**：需独立进程 Host + 真实 Go Plugin + 两种发布包 + 固定环境组合。
3. EX-17 **NOT_RUN**：系统级 Acceptance 未启动，模块测试不能替代。
4. 整项 SR-008 保持 **DRAFT**；SR-017 保持 DRAFT / REVIEW_REQUESTED，AC-017-02 仍 FAIL/NOT_RUN；SR-008 交付物与 SR-017 无关，本 PR 不代其关闭。

**Follow-ups：**

1. 处理 R1-01～R1-06；R1-01/R1-03 在 Host 线程化或多通道接入前必须明确契约。
2. 按规范把受测 SHA `0ae32ec054a11c490bbc3da5fb29e73203bdc6e5`、Base `33fd011…`、命令、环境与逐 AC 正反例回填 SR-008 §6 与 Issue #145。
3. 后续如再 main sync，仍应保持同一验证口径：先证 docs-only delta，再以子树/blob 等价证明代码未变，最后重跑 gate。

## 9. PR Comment（已发布并回读）

- **评论类型:** PR #147 新增 top-level comment（未编辑既有评论/PR body）
- **Comment marker:** `<!-- reviewer-pr147-round2 -->`
- **Comment databaseId:** `7256579792`
- **Comment URL:** https://github.com/odango-chan/ca-agent-next/pull/147#issuecomment-7256579792
- **Created at:** `2026-11-29T13:29:43Z`（author `odango-chan`）
- **Read-back:** GraphQL `repository.pullRequest(number:147).comments` 返回 `totalCount=2`；节点 `7256579792` 的 body 与发布草稿逐字符一致（2631 chars），Round-1 评论 `7256475371`（createdAt `2026-11-29T13:21:18Z`）未被修改。
- **Artifact initial commit:** `90d5478aed57bc7a9c79a6936f4451ff008e5c4a`（`docs(review): add PR #147 round-2 main-sync review`）
- **Artifact branch:** `review/pr147-r2` → `origin/review/pr147-r2`

> 本次为**第二轮增量复核**：Round-1 的逐 AC 审计与 6 个 P2 不因 main sync 重新论证——代码树逐字节未变（见 §3），因此其结论继续有效。