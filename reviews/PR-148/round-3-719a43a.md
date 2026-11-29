# PR #148 Round 3 独立设计评审

- **Review Round:** 3
- **Repository:** odango-chan/ca-agent-next
- **PR:** #148（OPEN、非 Draft；Head 分支 `docs/issue-103-sr017-review-followups`）
- **Base SHA:** `5863eb94d650fd8462c3771fd7df9a0f5aeb52c1`（main，PR #147 之后）
- **Head SHA:** `719a43a23c3af224230575ecdeea954c690193ef`（短 SHA `719a43a`，已核对完整 SHA）
- **前序 Head:** Round 1 `86dcc01710351e75d83f0a98f89ffa8a6460194d`；Round 2 `a02da172027dea61d249dfc08ccc4b86cc712a22`
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，独立全新上下文；未参与本文档编写）
- **Independence:** 本轮在 fresh context 中独立进行；未编写被审文档，未参与作者侧结论；PR #148 既有评论与正文只读，未编辑；结论只覆盖上述固定 Head，不外推到其后提交。
- **Scope:** 设计增量 `a02da17..719a43a`（4 docs，+33/−29）；累计 `5863eb9..719a43a`（4 docs，+85/−43）；Round 2 评论 `7256896422` 与其 Artifact；Issue #103；F06 v0.3.15 §4.1/§4.2、SR-017 v0.2.25 §11、SR-009 v0.2.21、SR 总索引 v0.3.108。
- **Worktree:** `/private/tmp/ca-pr148-r3`，分支 `review/pr148-r3`。

## 1. 固定快照与增量可分性

| 检查 | 证据 | 结论 |
|---|---|---|
| Base 是 Head 祖先 | `git merge-base --is-ancestor 5863eb9 HEAD` exit 0 | 是 |
| Base..Head 提交数 | `git rev-list --count 5863eb9..HEAD` = 4（`753273b`、`86dcc01` merge、`a02da17`、`719a43a`） | 4 个提交（含 main-sync merge） |
| Head 完整 SHA | `git rev-parse HEAD` = `719a43a23c3af224230575ecdeea954c690193ef` | 以 `719a43a` 开头，符合固定快照 |
| 本轮设计增量 | `git diff --stat a02da17..719a43a` = 4 docs，+33/−29 | 仅 F06、SR-017、SR-009、索引 |
| 相对 Base 的实际 PR diff | `git diff --name-status 5863eb9..HEAD` = 4 个 `M` docs | 仅 docs，无产品/外部仓文件 |
| 产品代码未改 | `git diff --quiet 5863eb9..HEAD -- src tests examples scripts` exit 0 | 本 PR 未创作/修改代码 |
| 工作树（写 Artifact 前） | `git status --short` | 空，clean |

**结论：** 设计增量与 main-sync 代码在文件级可分离；PR 相对 Base 只改 4 份文档。

## 2. 门禁、CI 与工作树证据

| 命令 | 结果 |
|---|---|
| `PYTHONPATH=/private/tmp/ca-pr148-r3/src /Users/xiaotuanzi/ConnectionAgent/ca-agent-next/.venv/bin/python scripts/unittest_gate.py --output-dir /private/tmp/ca-pr148-r3-gate` | **636/636 passed**，exit 0；host 52/52、plugin 93/93、review-context 86/86；0 failures/errors/skipped |
| `PYTHONPATH=... python scripts/review_context.py --help` | exit 0，usage/参数正常 |
| `git diff --check`（工作树） | exit 0 |
| `git diff --check 5863eb9..HEAD`、`a02da17..HEAD`、`86dcc01..HEAD` | 均 exit 0 |
| `git status --short`（写 Artifact 前） | 空，clean |
| `gh pr view 148 --json headRefOid,statusCheckRollup` | Head = `719a43a23c3af224230575ecdeea954c690193ef`；有效 check 4 SUCCESS + 2 SKIPPED（Bootstrap Policy Check）；rollup 另有 3 条同 SHA 的 CANCELLED 重复/被取代 run；无 FAILURE |

`unittest_gate.py` 的 `TRUSTED_SHA_FAIL_CLOSED: ValueError: MERGE_GROUP_NOT_QUALIFIED` 是本地非 merge-group 环境下的 fail-closed 诊断；`overall_exit_code=0`、636/636 与逐 suite exit 0 为准，不作为失败证据。

## 3. R2-01～R2-04 闭合表

| 上轮项 | 原严重度 | 本轮状态 | 固定 Head 证据与判断 | 本轮残余 |
|---|---|---|---|---|
| **R2-01**：`SR-017:15` 文档头仍写 F06 v0.3.12，修订记录/正文虚报同步 | P2 | **NOT CLOSED** | `SR-017:15` 仍为 `F06 ... v0.3.12 §4.1、§4.2、§6～7`；活动引用 `:8`、`:55`、`:86`、`:114`、`:129`、`:135`、`:141`、`:202`、索引 `:65`/`:165`、SR-009 `:11`/`:61`/`:69`/`:82` 均为 v0.3.15。`git diff --unified=0 a02da17..719a43a -- SR-017` 的 hunk 只覆盖 `:6`、`:8`、`:55`、`:86`、`:114`、`:129`、`:135`、`:141`、`:196-198`、`:202`、`:237`，**不含 `:15`**；但 `SR-017:237`（0.2.25）写“头版本修正到 v0.3.15 / 关闭 R2-01”，PR 正文写“R2-01：SR-017 头 F06 版本修正到 v0.3.15”。 | **P2 R3-01**：正式“设计依据”仍指向缺 12 标签/artifact/HOST_IDENTITY 范围的 v0.3.12，且三处闭合声不实。 |
| **R2-02**：`N2_TYPE_UNSUPPORTED`/`UNSUPPORTED` 与 artifact MISSING/MISMATCH 重叠 | P2 | **PARTIAL** | 标签定义层已修：`F06:251` 限定 MISSING 为“零 descriptor”，`:252` 限定 MISMATCH 为“至少一个 descriptor 存在但不对应”，优先级 `#9` 写“两者互斥，按是否存在 descriptor 判定”；`#3` 收窄为“未知/自由字符串/固定 enum 之外”，`#4` 固定已知非三类 completion 为 `REJECT_UNSUPPORTED_CONTINUATION_N2` 并声明“优先于通用 `REJECT_N2_TYPE_UNSUPPORTED`；不得同时输出”。但 `F06:218` 的 `negative-artifact-missing/` 仍写“没有任何 descriptor，**或 descriptor 与 discriminator 不对应**；`CONTINUATION_ARTIFACT_MISSING`”；`F06:175` 仍只列“零 descriptor 或 descriptor 多于 discriminator”；`SR-017:190`/`:192` 的触发条件未按 F06 收窄。 | **P2 R3-02**：fixture 描述与互斥定义冲突、`:175` 缺“非零但少于 discriminator”，SR 矩阵行级触发仍重叠。 |
| **R2-03**：`F06:162` 用 `N2_TYPE_UNSUPPORTED`，与 12 标签冲突 | P2 | **PARTIAL** | `F06:162` 已改为 `REJECT_UNSUPPORTED_CONTINUATION_N2`。但 `F06:150`（§4.2.3）仍把已知非三类 completion（`PDU_RES_MOD_CFM`/`PDU_RES_NTY`/`PDU_RES_MOD_IND`）**与自由字符串**一并写作“遇到即 `N2_TYPE_UNSUPPORTED`”；该 token 不在 12 个 `REJECT_*`/`CONTINUATION_ARTIFACT_*` 稳定标签内。且 `:162` 的“非三类 completion 的 N2 类型”未区分“固定 enum 内已知值”与“未知/自由字符串”，与 `:229`（优先级 #3）对后者指定的 `REJECT_N2_TYPE_UNSUPPORTED` 冲突。 | **P2 R3-03**：同一输入两处名称不一致；§4.2.3/§4.2.4 仍可产出 12 标签表之外的类别。 |
| **R2-04**：`REJECT_HOST_IDENTITY_LEAK` 触发条件窄于 F06 | P2 | **PARTIAL** | `SR-017:196` 已扩为“normalized wrapper、`discriminator`、descriptor、`ingress.ack` 或 `delivery.result`”，含“`deliveryId` 必须回显，不算泄漏”和“原始 OAS3 `request` 合法字段不按本类拒绝”，与 `F06:250` 一致、无矛盾。但证据列仍只有“AC-009-05 ack/delivery 负例”；`F06:202-219` 固定 case 目录无 wrapper/discriminator/descriptor 身份泄漏负例，AC-009-05 只覆盖 ack/delivery。 | **P2 R3-04**：新扩的 closed-object 半边无固定 fixture/验收证据。 |

## 4. Findings

### P0

无。

### P1

无。

### P2

#### R3-01（P2，合入阻断）R2-01 未闭合：SR-017 正式设计依据仍指 F06 v0.3.12，且修订记录/PR 正文虚报已修

- **位置：** `docs/SR/SR-017-业务插件设计移交.md:15`；对照 `:8`、`:55`、`:86`、`:114`、`:135`、`:141`、`:202`、`:237`；`docs/治理/SR 总索引.md:371`；PR #148 正文。
- **事实：** 文档头“设计依据：……[F06 OpenAMSM 集成](…) **v0.3.12** §4.1、§4.2、§6～7……”与同文其余活动引用（v0.3.15）、索引（v0.3.15）、SR-009（v0.3.15）不一致；本轮 delta 没有触及 `:15`（hunk 列表见 §3）。`SR-017:237` 的 0.2.25 修订行写“头版本修正到 v0.3.15”、原因写“关闭 R2-01/R2-04”；PR 正文 Round 2 段写“R2-01：SR-017 头 F06 版本修正到 v0.3.15”；索引 `0.3.108` 写“完成 P2 后续”。
- **影响：** 这是 R1-02→R2-01 连续第三轮指向同一行的未闭合项。“设计依据”是 SR 的规范性元数据；v0.3.12 尚无本轮的 12 标签优先级表（0.3.13/0.3.14 才引入）与 artifact missing/mismatch、HOST_IDENTITY_LEAK 扩围（0.3.15）。实现/审计者若只按文档头取版本，会执行到契约修订前的语义；同时修订记录、索引与 PR 正文的“已关闭”声明是虚报闭合（违反 review_scope 的 evidence_integrity）。该问题不改变已经写对的 §11 正文，故按 P2 记录；但它是上轮明确要求“合入前修复”的项，故阻断本轮 `APPROVE_FOR_READY`。
- **建议：** 将 `:15` 改为 F06 v0.3.15 §4.1/§4.2/§6～7；把 0.2.25 修订行改为与实际改动一致，或实际修改后再声明；同步修正索引 0.3.108 与 PR 正文的 R2-01 表述。（另：PR 正文 Round 1 段也写“修订后 Head `719a43a`”，而 Round 1 整改后的 Head 是 `a02da17`，两段 provenance 相同，建议分开表述。）

#### R3-02（P2）R2-02 部分闭合：artifact fixture 描述仍与 MISSING/MISMATCH 互斥定义冲突

- **位置：** `docs/设计说明书/F06-业务接入与集成/业务接入与OpenAMSM集成设计说明书.md:175`、`:218`、`:251-252`、`:235`；`docs/SR/SR-017-业务插件设计移交.md:190`、`:192`、`:197-198`。
- **事实（artifact）：** 标签行与优先级已互斥（`F06:251-252`、`:235`），但固定 case 说明 `F06:218` 仍把“descriptor 与 discriminator 不对应”归入 `negative-artifact-missing/` 的 `CONTINUATION_ARTIFACT_MISSING`；按 `:252`/`:235` 该类输入（至少一个 descriptor 存在）应是 `CONTINUATION_ARTIFACT_MISMATCH`。`:175` 仍只列“零 descriptor 或 descriptor 多于 discriminator”，未写“非零但少于 discriminator”（双 discriminator 仅一 descriptor）这一现在归 MISMATCH 的分支。`negative-artifact-missing` 正是作为 MISSING 的 `expected.reject.json` 证据被引用（`SR-017:177`、`:197`）。
- **事实（N2 触发）：** F06 的优先级段落已明确 `0xD4` + 固定 enum 内已知非 completion → `REJECT_UNSUPPORTED_CONTINUATION_N2` 且“不得同时输出”，unknown/自由字符串 → `REJECT_N2_TYPE_UNSUPPORTED`（`:229-230`）。但 SR 矩阵 `:190`“N2 类型未知、缺失、自由字符串或**不在本 profile 已知集合**”与 `:192`“`0xD4` 与**三类 completion 之外的 N2 类型**同现”对同一 `0xD4` + 已知非 completion（如 `PDU_RES_MOD_CFM`）与 `0xD4` + 自由字符串都同时匹配；R2-02 要求同步的“SR-017 两行”未改（本轮 hunk 仅 `:196-198`）。SR 已在表前声明“标签与优先级以 F06 §4.2.7 为唯一权威”，因此按优先级段落读可唯一，但行级触发文本仍自相重叠。
- **影响：** `negative-artifact-missing` 的期望标签在 F06 内部仍有两个候选，目标仓据 `:218` 可能把 mismatch 记成 MISSING，证据不可唯一复现；SR 矩阵行级文本仍可能让实施者把自由字符串落到 UNSUPPORTED。属精度/一致性缺陷，未改变标签集合与优先级设计。
- **建议：** `:218` 只保留“零 descriptor”；`:175` 补“非零但数量/类型/slot 与 discriminator 不一一对应 → MISMATCH”；`:190` 收窄为“未知/缺失/自由字符串”，`:192` 收窄为“`0xD4` + 固定 enum 内已知非三类 completion”。

#### R3-03（P2）R2-03 部分闭合：`F06:150` 仍用非稳定 `N2_TYPE_UNSUPPORTED`，且 `:162` 对未知/自由字符串过宽

- **位置：** `F06:150`、`:162`、`:229-230`、`:242`、`:245`、`:535`；`SR-017:154`、`:192`。
- **事实：** `F06:162` 已改为 `REJECT_UNSUPPORTED_CONTINUATION_N2`，但 `F06:150`（§4.2.3）仍把“固定 enum 中其余已知值（`PDU_RES_MOD_CFM`、`PDU_RES_NTY`、`PDU_RES_MOD_IND`）**以及前向兼容自由字符串**……遇到即 `N2_TYPE_UNSUPPORTED`”。`N2_TYPE_UNSUPPORTED` 不在 §4.2.7 的 12 个稳定标签内（程序化提取：F06 表 12 个、SR-017 表 12 个，集合相同、无重复）。同时 `:162` 的触发条件“非三类 completion 的 N2 类型”包含未知/自由字符串，而优先级 `#3`（`:229`）对“N2 类型未知/自由字符串/固定 enum 之外”指定 `REJECT_N2_TYPE_UNSUPPORTED`，并在 `#4` 前生效；因此 `0xD4` + 自由字符串 N2 在 `:162` 与 `:229` 得到两个不同标签命名。同句的 `N1_TYPE_UNSUPPORTED` 亦然。
- **影响：** §4.2.3/§4.2.4 与 §4.2.7 对同一 fail-closed 分支仍有名称/条件不一致；目标仓若按 §4.2.3 直译，会产出 12 标签表之外的拒绝类别，`negative-unsupported-continuation-n2` 及 `0xD4` + 未知 N2 的 `expected.reject.json` 不能由单一句子唯一确定。F06 修订 0.3.15 的“关闭 R2-02/R2-03”因此不成立。
- **建议：** 将 `:150` 拆成两句：未知/自由字符串 → `REJECT_N2_TYPE_UNSUPPORTED`；`0xD4` + 固定 enum 内已知非 completion → `REJECT_UNSUPPORTED_CONTINUATION_N2`（`N1_TYPE_UNSUPPORTED` 同步改为 `REJECT_N1_TYPE_UNSUPPORTED`）。把 `:162` 限定为“固定 enum 内已知的非三类 completion”并注明未知/自由字符串按优先级 `#3`。

#### R3-04（P2）R2-04 部分闭合：HOST_IDENTITY_LEAK 触发已对齐，但 closed-object 身份泄漏无固定证据

- **位置：** `SR-017:196`；`F06:202-219`（§4.2.6 case 目录）、`:250`；`SR-009:62`（AC-009-05）。
- **事实：** 触发条件已扩到 wrapper/`discriminator`/descriptor/`ingress.ack`/`delivery.result`，含 `deliveryId` 回显例外与原始 OAS3 `request` 例外，与 `F06:250` 一致，未见矛盾（该检查项通过）。但 SR 矩阵证据仍写“AC-009-05 ack/delivery 负例”；AC-009-05 的负例只覆盖 ack 注入与 delivery 身份，未覆盖 normalized wrapper/`discriminator`/Artifact descriptor 注入 `runId`/`skillId`/`artifactRef`/`responseObligationId` 等。`F06:202-219` 的固定 case 目录只有 `negative-unknown-envelope-field/`（未知 key），没有身份泄漏 case。R2-04 的建议“补一个 closed-object 身份泄漏负例，或明确引用 F06 envelope/descriptor 校验作为证据”未落实。
- **影响：** 验收矩阵对新增的 closed-object 半边没有可执行证据；实现者可能只测 ack/delivery，不会证明 wrapper/discriminator/descriptor 的 `additionalProperties:false` 与身份禁止。属覆盖缺口，不是新设计方向。
- **建议：** 在 §4.2.6 增加固定 case（如 `negative-host-identity-envelope/`，`expected.reject.json` = `REJECT_HOST_IDENTITY_LEAK`，覆盖 wrapper/`discriminator`/descriptor 三种注入），或把 SR-017 证据列改为明确引用 F06 §4.2.2 封闭对象校验 + 一个具名负例；`SR-009` AC-009-05 子例同步。

## 5. 新矛盾、重复与过度声明检查

| 检查项 | 结果 |
|---|---|
| 12 个稳定标签集合 | F06 §4.2.7 表 12 个、SR-017 §11.4 表 12 个，集合相同、无重复；SR 表行序与 F06 优先级 1→9 一致（程序化提取） |
| `0xD4` + 已知非 completion → `REJECT_UNSUPPORTED_CONTINUATION_N2`，优先于通用 N2_TYPE、不双标签 | F06 优先级段落（`:230`）与注释（`:225`）明确 PASS；但 `:162`/`:150` 的文字与优先级不一致，见 R3-03 |
| 未知/自由字符串 → `REJECT_N2_TYPE_UNSUPPORTED` | 优先级 `#3` PASS；`:162` 过宽，见 R3-03 |
| artifact MISSING 只零 descriptor、MISMATCH 只 ≥1 且互斥 | 标签行/优先级 PASS；fixture 说明 `:218` 冲突、`:175` 缺分支，见 R3-02 |
| HOST_IDENTITY_LEAK 覆盖 wrapper/discriminator/descriptor/ack/delivery，`deliveryId` 回显例外，无矛盾 | PASS（`SR-017:196` 与 `F06:250` 一致）；证据缺口见 R3-04 |
| F06 v0.3.15 / SR-017 v0.2.25 / SR-009 v0.2.21 / 索引 v0.3.108 版本一致且唯一 | PASS：四份文档头与修订行一致；新增 0.2.25/0.3.15/0.2.21/0.3.108 在修订表各出现一次。索引历史中 0.2.6 的重复行为 Base 已存在，不属本 PR |
| 新 3GPP 字段/新协议 | 无；拒绝标签仅用于 `expected.reject.json`，未新增 IPC `error.code` 或 OAS3 属性 |
| AC-017-02 / SR-017 / F06 / 索引状态 | AC-017-02 仍 **FAIL/NOT_RUN**（`SR-017:8`、`:114`、`:203`）；SR-017 仍 **DRAFT**；F06 仍“设计待评审”；索引仍 `REVIEW_REQUESTED`；未发现 READY/PASS 虚报，但“关闭/完成”声明过度（见 R3-01/R3-03） |
| 过度声明 | `SR-017:237`“头版本修正到 v0.3.15 / 关闭 R2-01/R2-04”、`F06:535`“关闭 R2-02/R2-03”、索引 `0.3.108`“完成 P2 后续”、PR 正文“R2-01……修正到 v0.3.15”均与 Head 不符；PR 正文 Round 1 段 Head provenance 记作 `719a43a`（实际 `a02da17`） |
| 格式/链接 | 四份文档修订表列数正常；相对链接目标存在；`git diff --check` 干净 |

## 6. Verdict

**NEEDS_REVISION（0 P0 / 0 P1 / 4 P2）。**

- **R2-01：NOT CLOSED（R3-01）。** `SR-017:15` 仍 F06 v0.3.12；修订记录/索引/PR 正文声称已修。
- **R2-02：PARTIAL（R3-02）。** 标签定义互斥已达成；`F06:218`/`:175` 与 SR 矩阵行级触发未同步。
- **R2-03：PARTIAL（R3-03）。** `:162` 已改；`:150` 仍非稳定标签并混写两类；`:162` 对自由字符串过宽。
- **R2-04：PARTIAL（R3-04）。** 触发范围已对齐；closed-object 身份泄漏仍无固定 fixture/证据。

**批准边界：** 按本轮规则，`APPROVE_FOR_READY` 需 0 P0/0 P1 **且 R2-01～R2-04 全部闭合**。R2-01 完全未闭合，R2-02～R2-04 为部分闭合，且 R2-01/R2-02 是 Round 2 明确要求“合入前修复”的项，故本轮 P2 属合入阻断，不满足批准条件。上述结论只覆盖固定 Head `719a43a`，不表示 AC-017-02 PASS、SR-017 READY、目标仓实施/测试 PASS，不授权合入或标 ready。建议最小修复：`SR-017:15`、`F06:218`/`:175`、`F06:150`/`:162` 三处文字与 `SR-017:190`/`:192`，加一个 closed-object 身份泄漏固定负例（或明确证据引用），并更正修订记录/索引/正文的闭合表述。

## 7. 评论与 Artifact 回填

- **Top-level comment databaseId/URL:** `7257018398` / https://github.com/odango-chan/ca-agent-next/pull/148#issuecomment-7257018398
- **Posted at:** 2026-11-29T14:04:25Z（2026-11-29 22:04 Asia/Shanghai）
- **Artifact commit / branch:** `b054cf2bea17a0f81200269348c2672dda6a6da3`（`review/pr148-r3`，Artifact 正文）；本回填提交在其后。