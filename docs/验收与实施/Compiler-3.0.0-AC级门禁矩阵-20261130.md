# Compiler 3.0.0 / API /2 实施基线快照与 AC 级门禁矩阵

> 文档类型：实施门禁分析（跨仓追踪记录）
> 状态：**PENDING_INDEPENDENT_REVIEW**；本文件不改变 SR-013 / SR-029 的任何状态，不构成 READY、APPROVE 或产品 PASS。
> 创建日期：2026-11-30
> 固定 Next 设计快照：`ca-agent-next@a309537630c7c481208771147c3ea2a318144592`
> 固定 Compiler 代码基线：`ca-skill-compiler@255ab85fa5abb4b0bf36656bf64250cafebf45cb`
> 关联：[SR-013](../SR/SR-013-Compiler已检查when与发布产物.md) v0.2.49；[SR-029](../SR/SR-029-Capability-first-Skill作者接口与Callable一对一绑定.md) v0.2.15；[EC02 Compiler](../设计说明书/EC02-Compiler/Compiler设计说明书.md) v0.2.24；[F08](../设计说明书/F08-技能编译与发布/技能编译与发布设计说明书.md) v0.3.34；[CA-SL 1.6.0](../规范/CA-SL%201.6.0完整语言规范.md) v0.2.14；Compiler Issue #62。
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：发布 Compiler 3.0.0、修改 SR 状态、把任何 NOT_RUN 项写成 PASS、代替独立设计复评。

## 1. 启动时重新固定的基线（非沿用历史观察值）

本次没有直接沿用任务书中给出的观察值，而是重新读取了 `origin/main`、Release、tag、Issue 与 CI 运行记录。差异结论：任务书给出的 `ca-agent-next a309537` 与当前 `origin/main` 一致；会话本地 checkout 当时位于过期的特性分支 `af8d1b8`（`docs/issue-12-draft-design-review-20261126`），**不得**作为设计基线。`ca-skill-compiler` 本地 `main` 与 `origin/main` 均为 `255ab85`，无不一致。

| 项目 | 固定值 | 证据来源（本轮实际读取） |
|---|---|---|
| ca-agent-next `origin/main` | `a309537630c7c481208771147c3ea2a318144592` | `git ls-remote` / `git fetch`，2026-11-30 |
| SR-013 | v0.2.49，整项 **DRAFT**；AC-013-02～06 产品 NOT_RUN/BLOCKED，AC-013-07 BLOCKED/NOT_RUN | `docs/SR/SR-013-Compiler已检查when与发布产物.md` 文档头 + §2 |
| SR-029 | v0.2.15，**DESIGN_READY_FOR_REVIEW**，非实施 READY | SR-029 文档头 |
| EC02 Compiler | v0.2.24，设计待评审 | EC02 文档头 |
| F08 | v0.3.34，设计待评审 | F08 文档头 |
| CA-SL 1.6.0 规范 | v0.2.14，`languageTarget=connectionagent.io/v1.6.0` | 规范文档头 |
| ca-skill-compiler `main` | `255ab85fa5abb4b0bf36656bf64250cafebf45cb`；产品 v2.1.0 RELEASED | `git rev-parse`；AGENTS.md §2 |
| Compiler `main` CI | 绿色：`Documentation integrity`、`CA Skill Compiler integration acceptance (v1alpha5 and Development)`，均在 `255ab85` 上 `success` | `gh run list --branch main`（run 45103885042 / 45103885310） |
| Compiler Issue #62 | OPEN，2026-11-30T03:30:07Z 更新 | `gh issue view 62` |
| Compiler 开放 PR | 无 | `gh pr list --state open` |
| Next 开放 PR | #125（SR-027 Codec 边界文档），与本工作项无直接依赖 | `gh pr list --state open` |

### 1.1 G0 现状（按正式 Release 身份，不按设计期望）

| G0 项 | 对象 | 现状 | 固定身份 |
|---|---|---|---|
| G0-01～04 | CA-SL 1.6.0 Publisher | **PRESENT** | Release `ca-sl-1.6.0`；commit `ce6301fd83f7e214044c7c13c3dcc400a6ec0b95`；资产 `ca-sl-1.6.0-language.zip`（`sha256:282c08848a2a71f5bddb84745902069229f427c8b1d6ec735f428f8c681a41c0`） |
| G0-05 | MAS Owner 1.6.0 | **PRESENT** | Release `owner-mas-1.6.0`；tag → `989e064cc02d4851d1e334a226bbcfd37524d5a3`；资产 `openamsm-mas-owner-1.6.0.zip`（`sha256:a4d5272b8a71ca673293eb837834d588465cb5b6a7e8279da5f4f2a68a99d027`）；manifest `openamsm.mas-publication/v2`，22 Capability / 22 Callable |
| G0-06 | Provider 2.0.0 Package | **MISSING** | `ca-client-tools` 最新 Release 仍为 `v1.2.0`（2026-11-24）；无 2.0.0 tag |
| G0-07 | 0xD1 Codec READ Profile | **BLOCKED / PARTIAL** | 仅历史 `v1.2.0` 与候选 schema；无资格化 Profile 发布 |
| G0-08 | Compiler `/2` DTO / Manifest | **MISSING** | 本工作项交付对象；当前仅有 Next 中央设计冻结的机器标识 |

合计仍为 **5/8 PRESENT**，整体 G0 **NOT PASS**。本文件不改变该结论。

### 1.2 正式输入资产的实际内容（本轮已解包核对，不是按文件名推断）

CA-SL 1.6.0 资产包含：`contracts/ca-sl-1.6.0/author-profile.json`（机器 Profile：when 剖面、G.4 断言白名单、OAS3 外部引用规则、诊断码）、4 份作者结构 Schema、`tests/golden/ca-sl-1.6.0/author-schema-fixtures.json`、`tests/golden/ca-sl-1.6.0/golden-cases.json`（24 项**声明式**语义 Golden，`purpose` 明确写有 “compiler executable test harness / real validation still NOT_RUN”）、语言规范与 Release Record。

Owner 1.6.0 资产包含：`publication/manifest.schema.json`、`publication/tool-catalog.schema.json`、`publication/capability-contracts.schema.json`、`publication/evidence-guarantees.schema.json`（Owner 自有 `/2` DTO，**不是** Compiler `/2` DTO）、`capability-contracts.yaml`（22 Capability，每项 `callables` 恰好 1）、`tool-catalog.yaml`、22 对 input/output Schema、`deployment-binding.yaml`、`manifest.json`。Owner 包自身使用 `sha256` 字段（`buildIdentity`、`publicationDigest`、`artifacts`）；这是 Owner 发布契约，**不得**被复制为 Compiler `/2` 的摘要机制——SR-013 §5.3 明确 Compiler Manifest 不定义 `sha256`/`sourceDigest`/`dependencyDigest`/`packageDigest`。

## 2. 已识别的正式门禁文字冲突（必须先解决，不得静默绕过）

当前 `main` 的 SR-013 同时包含两类互相矛盾的表述：

**A 类：全局前置门禁**

1. SR-013 §2「规范门槛」：`部分满足：…Provider 1:1/Codec READ、Compiler /2 DTO/Manifest 与产品 Golden 仍缺，不得启动 G1 产品发布`。
2. SR-013 §9.1：「只有 G1～G10 文档门禁、SR READY、依赖检查和目标仓写入授权全部满足后，才生成一个完整可复制的 Goal 提示词」。
3. Issue #62 §「当前状态与实施授权」：「在 SR-013 独立设计评审通过、G0 外部契约冻结、Compiler Owner 明确批准新 API/Schema 之前，不得启动 G1/G2 产品实现；可以进行只读审计与冻结准备」。
4. SR-013 §9 停止规则：「Compiler Owner 未批准新 Artifact API：停止 AC-013-03，不写入猜测字段」。

**B 类：按交付物/AC 分层的门禁**

5. SR-013 §11 第 5 条：「AC-013-03 的机器 API 身份已由 Next 固定；正式 Schema / Golden / Manifest 由 Compiler Owner 按该目标实现并发布」——即 AC-013-03 的实现是当前预期动作。
6. SR-013 §12：「Compiler Release 是 AC-013-05 的交付结果；**禁止把它列为 AC-013-02～04 或 AC-013-06 的启动条件**」。
7. EC02 §9：`AC-013-03 新版 Runtime Artifact Schema/API：机器身份已由 Next 按 §5.1.1 固定；正式 Schema / Golden / CLI / Release 待 Compiler Owner 实现和发布`。
8. 目标仓既有边界文档 `ca-skill-compiler docs/COMPILER-ACCEPTANCE-BOUNDARY.zh-CN.md` §2：正式 Owner/Provider 材料「**不是** Compiler 完成、合并或独立发布的前置门槛」，仅阻塞相应 MAS 集成里程碑。

**结论：** A 类把「SR READY + G0 全部满足」当成任何产品代码的唯一起点；B 类明确要求 AC-013-03 由 Compiler Owner 现在实现，并禁止把 Release（AC-013-05）当作前序 AC 的启动条件。二者无法同时按字面执行。任务目标进一步明确要求 AC 级并行、Provider 未发布只阻塞直接消费它的 AC。

**另一处独立冲突（治理层，需 Next 修订，不在 Compiler 仓解决）：** SR-013 §9.1 规定实施「模式：DeepSeek Harness Goal / 模型：DeepSeek 最新 Flash」，而本轮项目指令要求「禁止使用 DeepSeek Harness」，独立设计复核与最终实施复评由 ChatGPT/GPT-6 承担。本文按后者执行，并记录该冲突供 Next 修订；因此本文件、任何 Compiler 分支与 CI 结果**都不得**被当作独立 APPROVE 或设计复核结论。

### 2.1 最小范围 Next 设计修订建议（供 ChatGPT 复评，本次不自行改 SR 状态）

建议只修改 SR-013 §2 与 §9.1，不动 §3～§8、§10～§13 的 AC 定义，不改变 SR 整体 DRAFT：

1. 在 §2 增加「AC 级实施门禁」表，逐 AC 给出**可直接实施范围**与**必须保持 BLOCKED 的范围**：

| AC | 可直接实施（独立复评前） | 必须保持 BLOCKED / NOT_RUN | 理由 |
|---|---|---|---|
| AC-013-02 | CA-SL 1.6.0 语言本地范围：`assurance/contract.yaml` 顶层 `when`、`event.type` 类型环境、本地 G.4 Request Schema 闭包、静态诊断、SourcePath | 外部 OAS3 引用闭包相关子例（转 AC-013-07） | 语言本地语义已由 `ca-sl-1.6.0` 正式发布；外部 OAS3 依赖 SR-031 |
| AC-013-03 | `/2` Schema / Go DTO / Manifest / Golden 的**冻结候选**与实现、单元测试 | 「已冻结」「已发布」「正式 Release」结论 | 机器身份已由 EC02 §5.1.1 固定；冻结生效需独立复评 |
| AC-013-04 | Build/Verify 主干、确定性、Native/WASM/CLI 回归；非 OAS3 用例 | OAS3 用例、真实 Provider Package 用例 | Provider 2.0.0 未发布（G0-06） |
| AC-013-06 | 零 Capability roots / Schema-only closure 的**算法与 fixture** 验证 | 正式正例（需 SR-030 正式 Host Context Package） | SR-030 未发布 |
| AC-013-07 | 只读设计与 fixture 准备 | 全部产品子例 | SR-031 Source Bundle 未发布 |
| AC-013-05 | Release 前检查清单 | Release 创建与发布 | 需全部前置 + 明确发布授权 |

2. 在 §2 增加一句明确规则：**G0-06/G0-07/G0-08 只阻塞直接消费它们的 AC**；G0-08（Compiler `/2`）由 AC-013-03 产出，不得作为 AC-013-03 自身的前置条件。
3. 在 §9.1 删除/替换与项目指令冲突的 DSH 模式条款，改为「实施可由任意授权代理执行，但独立设计复核与最终实施复评必须由 ChatGPT/GPT-6 完成；实施代理不得自评 APPROVE、不得合并或发布」。
4. 明确「冻结候选（freeze candidate）」与「正式冻结」是两个状态：允许 Compiler Owner 在独立复评前形成冻结候选并提交复评；只有复评通过后 `contracts/2` 才可被下游 Provider/Publisher 当作正式消费契约。

以上修订**不**把 SR-013 转 READY、不修改任何 AC 的通过条件、不放宽 Provider/Codec 门禁。是否需要该修订、以及具体措辞，交 ChatGPT/GPT-6 复评决定；本轮实施按本文件 §3 的「可直接实施」列推进，并逐项记录为候选而非冻结完成。

## 3. 逐 AC 门禁矩阵（本轮结论）

状态定义沿用 SR 规范：`PASS` / `NOT_RUN` / `BLOCKED` / `PENDING_REVIEW`。本轮**未运行任何 Compiler 产品测试**，因此除 AC-013-01 的历史归档结论外，不新增任何 PASS。

| AC | 直接设计依赖 | 实施输入是否已正式存在 | 当前状态 | 本轮可否实施 | 阻塞项 |
|---|---|---|---|---|---|
| AC-013-01 | SR-013 §3；AC-013-01 固定归档 | 是（历史证据分支 `39ccb00…`） | PASS（隔离 PoC/归档完整性，仅历史范围） | 不重跑 | — |
| AC-013-02 | CA-SL 1.6.0 规范 §4/§9/§12/§13；`ca-sl-1.6.0` author-profile + 4 作者 Schema + 24 Golden | 是（语言已发布） | NOT_RUN | **是**（语言本地范围） | 外部 OAS3 子例 → AC-013-07 |
| AC-013-03 | EC02 §5.1.1（机器身份）、§5.2/§5.3；SR-013 §5 | 机器身份已冻结；正式 Schema/Golden 由本 AC 产出 | NOT_RUN（机器身份已固定） | **是**（冻结候选） | 冻结生效需独立复评 |
| AC-013-04 | EC02 §6；SR-013 §6 | 依赖 AC-013-02/03 产出 | NOT_RUN | **是**（主干） | OAS3 / 真实 Provider 用例 |
| AC-013-05 | SR-013 §7；F08 §4 | 否 | BLOCKED | 否 | AC-013-01～04/06 + 发布授权 |
| AC-013-06 | SR-013 §8；EC02 §10.2；SR-030 | 零 Capability roots 语义已冻结；SR-030 正式 Package 未发布 | BLOCKED / NOT_RUN | 部分（算法 + fixture） | SR-030 Host Context Package |
| AC-013-07 | SR-013 §13；EC02 §12；SR-031 | **否**（SR-031 DRAFT/REVIEW_REQUESTED，无 Release） | BLOCKED / NOT_RUN | 否（仅只读准备） | SR-031 Source Bundle |

### 3.1 SR-029 相关实施拆分

| SR-029 AC | Compiler 侧可直接实施范围 | 阻塞 |
|---|---|---|
| AC-029-03（双向一对一规则） | Link 算法与全部负例诊断 | 无（规则已冻结） |
| AC-029-06（1.6.0 命名/无兼容） | 机器标识与拒绝测试 | 无 |
| AC-029-07（Compiler Link / Artifact v2 binding） | `capabilityBindings[]` 结构与 Link 实现 | 正式 Schema 由 AC-013-03 产出 |
| AC-029-05（Provider 2/2、3/3） | 仅 TEST_FIXTURE_ONLY 算法验证 | Provider 2.0.0 / Codec READ（G0-06/07） |
| AC-029-10（真实 MAS Owner 映射） | 可使用 **真实** `owner-mas-1.6.0` 包做 22/22 逐项差集 | 无（Owner 已发布） |

Owner 1.6.0 是本轮唯一可用于「真实 Package 消费」的正式输入。任何 Provider 依赖必须使用显式 `TEST_FIXTURE_ONLY` 标记，且不得用于把 G0-06 标为 PRESENT。

## 4. 24 项声明式语义 Golden 的执行归属分类

`golden-cases.json` 的 24 项是**语言 Publisher 的声明式预期**，不是 Compiler 产品证据。逐项判定「可执行主体」如下（这是本文件对 AC 实施范围的建议分类，不是对 Golden 内容的修改）：

| Golden | Domain / Scenario | 预期 | 可执行主体 | 本轮状态 |
|---|---|---|---|---|
| G0-001 | SKILL_ONLY | STATIC_ACCEPT | 作者包流水线（无 Assurance 不进入 Compiler） | 需设计澄清，见 §4.1 |
| G0-002 | SKILL_FRONTMATTER_WHEN | UNKNOWN_FIELD | SR-004 Importer（非 Compiler） | 非 Compiler AC |
| G0-003 | event.type-only | STATIC_ACCEPT | Compiler | 待实施 |
| G0-004 | unknown event member | CEL_INVALID | Compiler | 待实施 |
| G0-005 | event type missing | EVENT_INVALID_PRE_SELECTION | Host Runtime（F02/SR-005/006） | 非 Compiler |
| G0-006 | event type null | EVENT_INVALID_PRE_SELECTION | Host Runtime | 非 Compiler |
| G0-007 | event type empty | EVENT_INVALID_PRE_SELECTION | Host Runtime | 非 Compiler |
| G0-008 | event type non-string | EVENT_INVALID_PRE_SELECTION | Host Runtime | 非 Compiler |
| G0-009 | input without schema | CEL_INVALID | Compiler | 待实施 |
| G0-010 | optional input unguarded | CEL_INVALID | Compiler | 待实施 |
| G0-011 | optional input guarded | STATIC_ACCEPT | Compiler | 待实施 |
| G0-012 | optional input wrong type | CEL_INVALID | Compiler | 待实施 |
| G0-013 | nullable unguarded | CEL_INVALID | Compiler | 待实施 |
| G0-014 | when false / runtime error | EXCLUDE_NO_FALLBACK | Host Runtime（选择器） | 非 Compiler |
| G0-015 | local closed object | SCHEMA_ACCEPT | Compiler（G.4） | 待实施 |
| G0-016 | local open object | SCHEMA_INVALID | Compiler（G.4） | 待实施 |
| G0-017 | local allOf | SCHEMA_INVALID | Compiler（G.4） | 待实施 |
| G0-018 | pinned single $ref alias | SCHEMA_ACCEPT | Compiler（OAS3） | fixture 可跑；正式 BLOCKED（SR-031） |
| G0-019 | ref alias sibling | SCHEMA_INVALID | Compiler（OAS3） | 同上 |
| G0-020 | OAS native additionalProperties | SCHEMA_ACCEPT | Compiler（OAS3） | 同上 |
| G0-021 | unselected invalid closure | SCHEMA_ACCEPT | Compiler（OAS3） | 同上 |
| G0-022 | reachable unresolved ref | SCHEMA_INVALID | Compiler（OAS3） | 同上 |
| G0-023 | unguarded union field | CEL_INVALID | Compiler | 待实施 |
| G0-024 | guarded union field | STATIC_ACCEPT | Compiler | 待实施 |

统计：**17 项**归 Compiler 静态执行（003/004/009～013/015～024），其中 5 项（018～022）依赖 OAS3 Source Bundle；**7 项**归作者包流水线或 Host Runtime（001/002/005～008/014）。

### 4.1 Golden 与执行主体边界的两处语义歧义（需 Next 裁决）

1. **G0-001 `STATIC_ACCEPT`（SKILL_ONLY）**：SR-013/F08 规定「无 Assurance Skill 不进入 Compiler Check/Build」。则「STATIC_ACCEPT」是「不调用 Compiler 即为符合」，还是「Compiler 收到无 assurance 的 BuildRequest 时必须接受」？二者对 Check 入口语义不同。建议在 SR-013 §4.1 明确：Compiler 的 Build 目标必须是 Assurance Package；无 Assurance 由调用方排除，Compiler 不提供「空构建」成功路径。
2. **G0-014 `EXCLUDE_NO_FALLBACK`**：这是选择器运行期行为（when=false 或求值错误时排除候选且不回退），依赖 CheckedExpr 的运行时求值。Compiler 只产出程序，不执行 when（EC02 §1.6）。建议明确该 Golden 的验收主体为 F02/SR-005/006，Compiler 侧只验「程序可被标准 cel-expr 加载」。

这两项若不澄清，把 24 项一律记为「Compiler Golden 执行」会造成归责错位与虚假 PASS。

## 5. 本轮实施范围与下一步（供 ChatGPT 复评后继续）

本轮仅完成：基线重新固定、正式资产解包核对、门禁冲突识别、24 Golden 归属分类。**未**编写产品代码、**未**运行 Compiler 测试、**未**创建 Compiler PR、**未**修改 SR-013/SR-029 状态、**未**创建 Release。

下一步（按依赖顺序，每项独立 Commit/PR 并绑定 SR/AC）：

1. AC-013-03 冻结候选：`contracts/2/{build-request,build-result,dependency-inspection,artifact-manifest}.schema.json` + `interface-package/2` + Go DTO/严格解码 + Golden 样例；逐字段标注 EC02/SR-013 出处，明确无摘要字段。
2. AC-013-02 语言本地：CA-SL 1.6.0-only Parser/AST（`assurance/contract.yaml` 顶层 `when`）、`event.type` 环境、本地 G.4 闭包、SourcePath 诊断。
3. AC-013-04 主干：Build/Verify、确定性字节比较、旧版拒绝测试。
4. Golden 执行：先跑 12 项纯语言本地用例（003/004/009～013/015～017/023/024），OAS3 5 项以 `TEST_FIXTURE_ONLY` 标记的 fixture 跑算法，正式证据保持 BLOCKED。
5. Go/Python CheckedExpr 互操作；Native/WASM/Chromium/CLI 门禁。

## 6. 复核请求（独立 reviewer）

请 ChatGPT/GPT-6 仅复评以下四点，不必重新设计：

1. §2.1 的 AC 级实施门禁修订是否构成对 SR-013 的「最小范围」修订；是否遗漏任何应保持 BLOCKED 的 AC。
2. §4.1 两处 Golden 执行主体歧义的处理建议是否与 F02/SR-004/005/006 的既有设计一致。
3. 是否同意：AC-013-03 的 `contracts/2` 在复评通过前只能称「冻结候选」，不得作为 Provider 2.0.0 的正式消费契约。
4. §7.2 的 nullable 物理编码是否需在 EC02 冻结为规范条款，或可由「AC-013-01 已验证算法 + Compiler 确定性落地」覆盖。

在上述四点获得独立结论前，本文与后续 Compiler 分支均保持 `PENDING_REVIEW`，不声称 SR-013 READY、不声称 Compiler 3.0.0 可发布。

## 7. 第二轮实施回填（2026-11-30，对应 Compiler PR #63）

本节是**实施回填**，不改变 SR-013 / SR-029 状态，不构成 APPROVE。

### 7.1 已实际执行的证据

| 项目 | 状态 | 证据 |
|---|---|---|
| Compiler 实施 Head | `bc120520cf156c97de9ef25e1112da139b5093fc`（代码；其后为文档增量） | Compiler PR #63（Draft），Issue #62 |
| 官方输入门禁 CI | **success** | Compiler run [46372365733](https://github.com/odango-chan/ca-skill-compiler/actions/runs/46372365733)：官方 `ca-sl-1.6.0-language.zip`（sha256 `282c0884…`）解包、24 项 Golden 实际执行、提交报告逐字节一致 |
| 集成门禁 CI | **success** | Compiler run [46372365749](https://github.com/odango-chan/ca-skill-compiler/actions/runs/46372365749)：全量 Go 测试、vet、Native/WASM、CLI E2E、v1alpha5 + API2 真实 Chromium Worker parity |
| Go→Python CheckedExpr | **CI PASS** | 同一 run 步骤 10；CPython 3.14.6 / protobuf 7.36.2 / cel-expr-python 0.1.4 |
| Go→Python nullable 三态 | **CI PASS** | 3 个程序 × 3 状态 = 9 次求值一致；Python 侧从 DescriptorSet 发现 wrapper |
| 24 项 Golden 归属 | 12 Compiler 执行 PASS + 5 NOT_APPLICABLE_HOST + 7 BLOCKED_SR031 | `tests/golden/report-20261130.json`（G0-013 已由 PASS_WITH_LIMITATION 升为 PASS） |
| Owner 1.6.0 真实包消费 | 本地 PASS；**CI NOT_RUN** | `env-openamsm` 为私有仓库，`OWNER_RELEASE_TOKEN` 未配置；工作流发布显式 NOT_RUN notice，不写 PASS |
| Provider 2.0.0 | **BLOCKED** | G0-06 仍 MISSING；未使用任何合成 Fixture 冒充正式 Package |

据此，§3 矩阵中 AC-013-02（语言本地范围）与 AC-013-04（非 OAS3 / 非 Provider 范围）可记 **PASS（限定范围）**；AC-013-05/07、AC-029-05 仍 **BLOCKED**；AC-013-06 仍 PARTIAL。§3 表格是首轮结论，本轮以上表为准。

### 7.2 nullable `[T, "null"]` 物理编码（实现已落地，待复评是否升为规范条款）

EC02 §3.5 已冻结三态语义与「wrapper message 的 oneof 包含 value 与 is_null」；SR-013 §4.2 第 4 条要求「使用经 AC-013-01 隔离验证的 oneof wrapper **算法**重新按 1.6.0 类型 Schema 落地」。Compiler 据此实现，未自创语义：

1. wrapper 为 proto2 message：`oneof state { T value = 1; bool is_null = 2; }`，与 AC-013-01 归档 `EVIDENCE.md` 记录的 `{ T value = 1; bool is_null = 2; }` 一致。
2. nullable object 的 value 为嵌套 message；nullable array 的 value 为携带 `repeated T items` 的 message（EC02 未描述 array 形态，此处为 Compiler 落地选择）。
3. 作者语法不变：`has(input.x)`（presence）、`input.x == null` → `has(input.x.is_null)`、`input.x != null` → `has(input.x.value)`、值读取 → `input.x.value` 且必须已证明 present + non-null。
4. 事实只从可成立分支推导；`x == null` 成立只证明 present，`x != null` / 值比较成立证明 present + non-null；false 分支不推导存在性。
5. `has()` 在未设置 message 上为 false 而非错误，因此 presence 测试不要求祖先守卫；值读取要求每个 optional 祖先 present、每个 nullable 祖先 non-null（EC02 §3.6）。

需复评的三点：

- wrapper message 命名（当前 `<Input_N>` 计数式；确定性、不含字段名，Python 侧按 DescriptorSet 动态发现）；
- nullable array 的 `{ repeated T items }` 包装是否写入 EC02；
- input descriptor 使用 proto2 presence 作为 `has()` 基础是否需在 EC02 明示。

### 7.3 仍未满足的发布门槛

- Provider 2.0.0 正式 Package 消费与最终互操作：**BLOCKED**（G0-06 MISSING）。
- 0xD1 Codec READ Profile 资格化：**BLOCKED/PARTIAL**（G0-07）。
- Owner 真实包的 CI 证据：**NOT_RUN**（私有仓库凭据未配置）。
- AC-013-07 / SR-031 Source Bundle：**BLOCKED/NOT_RUN**。
- `/2` DTO/Manifest 正式冻结：仍为**冻结候选**，待本文件 §6 第 3 点复评。
- Compiler 3.0.0 正式 Release：**未启动**（等待上述门槛 + 发布授权）。