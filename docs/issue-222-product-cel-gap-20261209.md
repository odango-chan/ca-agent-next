# Issue #222 产品级 when / Predicate CEL 执行差距与冻结状态分析

> 文档日期：**2026-12-09**（Asia/Shanghai）
> 作者：**DeepSeek Harness / Stage-M remediation**
> 性质：只读差距与冻结状态分析。本轮**不写产品代码、不改契约、不提交/推送、不创建分支、不发布**；本文不是任何 AC 的 PASS 证据，也不把 Harness 侧评估器计为产品实现。
> 关联：[ca-agent-next#222](https://github.com/odango-chan/ca-agent-next/issues/222)（OPEN，创建 `2026-12-09T04:05:12Z`）、[#197](https://github.com/odango-chan/ca-agent-next/issues/197)、[PR #221](https://github.com/odango-chan/ca-agent-next/pull/221)、[#153](https://github.com/odango-chan/ca-agent-next/issues/153)、[Compiler #62](https://github.com/odango-chan/ca-skill-compiler/issues/62)、[ca-skills #105](https://github.com/odango-chan/ca-skills/pull/105)。

## 0. 结论摘要

1. **Issue #222 仍然 `BLOCKED / NOT_RUN`。** 真实阻塞不在 Next Host 的装配代码，而在上游：**CA-SL 1.6.0 CEL/G.4 只有声明式 Profile 与声明式 Golden，没有冻结的“可执行 CEL 语义/运行时绑定”；`/2` 冻结契约不包含任何 Predicate CEL 编译产物；Runtime `/2` 接线仍为 `PLAN_ONLY / NOT_STARTED / BLOCKED_ON_AC_013_03_FREEZE`。**
2. **`when` 的字节通道已打通，但字节不可执行。** Host 能把 `/2` Artifact 的 `when.checked.pb` / `when.types.pb` 原样交给注入的 `CheckedExprRuntime` 端口；仓内**没有任何实现**，E2E 全部使用明确标注的 `TEST_DOUBLE_WHEN_RUNTIME`。
3. **Predicate 没有产品级程序可执行。** 冻结的 `artifact-manifest.schema.json` 只有 `when-checked-expr` / `when-descriptor-set` 输出角色，**没有 Predicate 编译产物角色**；`procedure.json` 只携带 `{predicate, arguments[]}`；1.6.0 Compiler 对 `predicates.yaml` 的 `evaluator.expression` **只按不透明字符串解析，不做 CEL 编译/类型检查**（`internal/sl16/procedure.go:549-625`）。Modify/Release 的判别是 E2E 脚本按 predicate id 手写的 Python 值比较（Harness 适配），Create 的 `predicateEvaluator.calls=[]`。
4. **不得用替代实现绕过冻结。** 自写 Python CEL 求值器、`cel-python`、调用 Go `ca-runtime` 参考实现都被 Issue #222 非目标与 [Agent.md §3](https://github.com/odango-chan/ca-agent-next/blob/main/Agent.md#L71-L89) 禁止（详见 §3.2）；Go 参考实现只证明“可以实现”，不构成 Next 产品路径。
5. 本轮唯一产出是本文档；**没有新增任何产品代码、没有自定义 CEL 方言、没有把 Harness 求值器计为产品 PASS、没有提交/发布**。

## 0.1 快照 Heads（本轮实时复核）

| 对象 | 身份 | 复核方式 |
| --- | --- | --- |
| 分析工作树 | `_wt-create-ingress`，branch `feat/sr-010-create-ingress-e2e`，HEAD **`e7806ecd0264f1a93999b09a25086d49b47befaa`** | `git rev-parse HEAD` |
| PR #221 | **OPEN / Draft**，head `e7806ecd0264f1a93999b09a25086d49b47befaa`，base `05319caf36e14f24c170d7a5c960777824f56e1f`；299 files，+75097/−146，56 commits | `gh api repos/odango-chan/ca-agent-next/pulls/221` |
| Next main | **`05319caf36e14f24c170d7a5c960777824f56e1f`**（2026-12-04T03:14:29Z，Merge PR #201） | `git ls-remote origin refs/heads/main` + `gh api .../commits/main` |
| ca-skills PR #105 | **OPEN / Draft**，head **`41c19872dbc93231bcd31df2e8a509f1eceaf21a`**，base main `8f5679afe4bc434333ec6e028f7bf7f06b199c1b`；98 files，+5153/−1240 | `gh api repos/odango-chan/ca-skills/pulls/105`；`gh pr checks 105` = qualify pass / source-hygiene pass |
| ca-skills release `ca-sl-1.6.0` | tag commit **`ce6301fd83f7e214044c7c13c3dcc400a6ec0b95`**，published 2026-11-29T23:40:28Z，asset `ca-sl-1.6.0-language.zip`（38,681 B，`sha256:282c08848a2a71f5bddb84745902069229f427c8b1d6ec735f428f8c681a41c0`） | `git ls-remote --tags` + `gh release view ca-sl-1.6.0` |
| Compiler `v3.0.0` | annotated tag object `8108593e8978aa979a7c86f5cdd8cdf244b47760` → commit **`15935d345f153e7898a59089480131145109b27a`**（= main）；published 2026-12-02T10:54:02Z | `git ls-remote --tags ca-skill-compiler` + `gh release view v3.0.0` |
| ca-runtime main | **`f193039e666772b98f3aae2232ee9894a3ea5ee3`** | `git ls-remote https://github.com/odango-chan/ca-runtime.git refs/heads/main` |

**托管基线说明：** PR #221 不仅携带证据，也携带 M2 Host 实现（Next main `05319caf` 的 `src/ca_agent_next/skills/` 只有 `__init__.py / catalog.py / importer.py / resolver.py`，`runtime/` 只有 `__init__.py / action.py`；`_assurance.py`、`runtime/procedure.py`、`_compiler2_artifact.py`、`runtime/host_ingress.py` 均不存在于 main）。因此 §2 的所有 Host `file:line` 均以 **PR #221 @ `e7806ecd`** 为准，不代表已合入 main。

---

## 1. 冻结状态矩阵

**判定口径：** `FROZEN` = 权威 Owner 仓已有可回查的冻结契约/发布物；`PUBLISHED` = 有正式 release/tag；`NOT FROZEN` = 只有草稿/候选/文档；`NOT RUN` = 该语义从未被产品路径执行；`PASS` 仅用于已独立验收项。声明式文件（Profile/Golden/设计文档）不等于可执行语义冻结。

| # | 前置 | 权威 Owner | 当前状态 | 精确证据（SHA / tag / 评论） | 仍然缺失 |
| --- | --- | --- | --- | --- | --- |
| 1 | **AC-013-03 / Compiler API `/2` A 组字段冻结** | ca-skill-compiler（#62）→ ca-runtime consumer | **契约 FROZEN；产品 AC 非 PASS；追踪 Issue 仍 OPEN** | `contracts/2/contract-package.json` @ main `15935d34`：`status=FROZEN`、`version=3.0.0`、`apiFamily=2`、`languageTarget=connectionagent.io/v1.6.0`；Gate B Freeze PR #94 merged `deb3f31d4e5ccf3bb1568f4997371df40594a50a`；Gate B review 评论 [7337595407](https://github.com/odango-chan/ca-skill-compiler/issues/62#issuecomment-7337595407)、冻结合并记录 [7337866023](https://github.com/odango-chan/ca-skill-compiler/issues/62#issuecomment-7337866023)；[#62](https://github.com/odango-chan/ca-skill-compiler/issues/62) `state=OPEN`（75 comments，最后更新 2026-12-02T07:18:31Z）；SR-013 @ main `05319caf` §AC 表：AC-013-03 “API `/2` 契约族已 FROZEN；产品 AC 仍未 PASS” | **产品验收**（RuntimeHost/ArtifactResolver `/2` 接线 + 真实产品 E2E + 独立复评）；B 组 `scripts[]`/`evidenceGuarantees[]` **执行语义明确不在冻结范围**；**CEL 运行时/Profile 绑定不在 `/2` 冻结范围**；`/2` 已 FROZEN → 新增字段需新契约版本或显式加性决策（Gate B 规则） |
| 2 | **CA-SL 1.6.0 CEL/G.4 Profile** | ca-skills Publisher | **已发布，但只是“声明式 Profile + Golden”；可执行 CEL 语义 NOT_RUN** | Release [`ca-sl-1.6.0`](https://github.com/odango-chan/ca-skills/releases/tag/ca-sl-1.6.0)（tag `ce6301fd`）；`contracts/ca-sl-1.6.0/author-profile.json` blob `afd74807c6bcfc9d0f51c9522e6798f9aef02c98`（tag 与 main 字节相同）：`status=RELEASE_READY`、`evidence.conformance=publisher-static-profile-and-golden-only`、`evidence.compilerRuntimeProductQualification=false`；release record 明确 “Not qualified by this release: Compiler … **CEL execution against all semantic Golden**”（`docs/releases/ca-sl-1.6.0.md` 第 41 行）；Profile 仅列 `when.allowedSyntax`（bool/scalar/static-field/`!`/`&&`/`||`/`==`/`!=`/same-numeric/`has`/`size`）与 `deniedSyntax` | **可执行语义冻结**：CEL 规范/实现版本、函数/扩展白名单的运行时等价物、类型映射（int64/double、nullable/union、protobuf 描述符）、`when`/predicate 错误→UNKNOWN 的统一映射、确定性/资源上限；**没有任何发布物规定“谁来执行、按哪个 Profile 执行”** |
| 3 | **Compiler `/2` Artifact 契约** | ca-skill-compiler | **FROZEN + `v3.0.0` PUBLISHED；Gate C 验收 NOT_RUN** | 契约冻结同 #1；[`v3.0.0` release](https://github.com/odango-chan/ca-skill-compiler/releases/tag/v3.0.0) published 2026-12-02T10:54:02Z；`artifact-manifest.schema.json` 的 `when` 仅含 `checkedExprPath/descriptorSetPath/sourcePath/sourceRange`（+ 可选 `requestSchemaRef/resolvedRequestSchemaLocation`）；`outputFile.role` 枚举 = `procedure / ingress-links / request-schema-descriptor / request-schema-g4-root / request-schema-g4-resource / when-checked-expr / when-descriptor-set / script-source / script-schema`，**无 Predicate 产物角色**；`contracts/2/README.md` §5 明确 Golden 拆分、Script/Evidence 执行语义在 `/2` 之外；release notes：“Runtime 产品接线未完成……`when` / scripts / evidence 执行语义未验收” | (a) **Predicate CEL 编译产物契约**（见 §4 D1）；(b) **CEL runtime binding**（§4 D2）；(c) Gate C post-release tag-rebuild/§10 复跑与独立资产复核（Next #153 2026-12-03 评论记录 `Gate C = PARTIAL`，AC-013-05 仍 BLOCKED）；(d) `/2` 已冻结，扩展必须走新契约版本/显式加性决策 |
| 4 | **Runtime `/2` 产品接线** | ca-runtime | **`PLAN_ONLY / NOT_STARTED / BLOCKED_ON_AC_013_03_FREEZE`（NOT RUN）** | `docs/design/runtime-api2-wiring-plan-20261201.zh-CN.md` @ `f193039e`：状态行即上述三值；§3.3 “Procedure 执行、`when` CheckedExpr、Script/Evidence 语义仍属未冻结范围 → 全部保持 NOT_RUN”；`ArtifactResolver`/`RuntimeHost` 未接入；`go.mod` 有 `cel-go v0.26.1`、`internal/execution/engine/applicability.go` 有内部 `evaluateApplicabilityWhen`，但**均为 ca-runtime 内部实现，不是 Next 依赖、也不是公开 CEL 端口** | RuntimeHost 产品接线（Gate F 未授权）；`when`/predicate 执行语义验收；**注意：ca-runtime 是 Go 参考仓，不是 Next 运行时依赖**（Agent.md 第 50 行），不得用其 CEL 引擎替代 Next 产品路径 |
| 5 | **ca-skills CEL 语义 Goldens** | ca-skills Publisher（产出）/ Compiler（静态执行） | **24 项声明式 Golden 已发布；Compiler 仅静态执行 12 PASS；运行时 CEL 执行 NOT_RUN** | `tests/golden/ca-sl-1.6.0/golden-cases.json` blob `1744baf9005572d35440a866f88120f7804ca4cb`（tag 与 main 相同）：`purpose = "Declarative conformance expectations; compiler executable test harness / real validation still NOT_RUN."`；Compiler `tests/golden/report-20261130.json`（file SHA-256 `092667805567c931f9b3f58db95d00e3f6461bd15f11d7128c2989f5a6c3516b`）：`compilerRuns=12` PASS、`hostCases=5` `NOT_APPLICABLE_HOST`（G0-005～008、G0-014）、`blockedCases=7` `BLOCKED_SR031`（G0-018～022、G0-023～024）；release record 第 25 行称其为 “declarative … consumed by **future** Compiler conformance” | Host 侧 golden（event 校验、`EXCLUDE_NO_FALLBACK`）没有可执行产品测试；7 项 OAS3/union golden 阻塞于 SR-031 Source Bundle；**没有任何 golden 证明产品 CEL 求值**（静态 accept/reject ≠ 运行时求值） |
| 6 | **受测 Skill 作者源（1.6.0 lifecycle Skills）** | ca-skills | **NOT FROZEN（草稿 PR #105）** | [PR #105](https://github.com/odango-chan/ca-skills/pull/105) `state=OPEN, draft=true`，head `41c19872dbc93231bcd31df2e8a509f1eceaf21a`，base main `8f5679af…`；ca-skills main 无 `docs/skills/decode-semantic-consumption-1.6.0.md`（contents API 404），main 的 `skills/establish-pdu-session-mas/assurance/predicates.yaml` 仍是 `apiVersion: connectionagent.io/v1alpha1`；PR #221 证据自行标注 “`correctedCelSource`: ca-skills PR #105 head 41c1987”（`artifacts/acceptance/20261209-sr010-lifecycle-full/host-run-modify.json:890`）；`environment.txt` 记录 `host_head=unknown` | **#105 合并/发布并把精确 commit pin 进验收**；否则 Issue #222 AC-1 的 “受测 Skill Source Commit” 本身不成立；`host_head=unknown` 也使“受测 Host 提交”不可从证据回查 |

**G0 矩阵口径（#153）：** #153 正文最新聚合矩阵（2026-11-30，见正文顶部）为 **5/8 PRESENT、2 MISSING（G0-06 Provider 2.0.0 Package、G0-08 Compiler `/2` DTO/Manifest）、1 BLOCKED/PARTIAL（G0-07 Codec READ Profile）**，并明确 “24 项 CEL/G.4/OAS3 语义 Golden 尚未由 Compiler 3.0.0 实际执行；Compiler G0 整体 NOT PASS”。其后事实已变化：**G0-08 相关 `/2` 契约已 FROZEN（Gate B）、`v3.0.0` 已发布**；2026-12-03 评论只明确 “G0-06 未 PRESENT … Gate C/D Release 已发布但验收 NOT_RUN”。**#153 未再发布新的聚合 G0 计数，当前聚合口径记为 `UNVERIFIED`，不得把 5/8 或 6/8 当作本轮结论。** 最新实质性评论：[#153 comment 7518176814（2026-12-08）](https://github.com/odango-chan/ca-agent-next/issues/153#issuecomment-7518176814)，其结论与本轮一致：真实 when/predicate 的最后一段是 `BLOCKED_ON_AC_013_03_FREEZE`，且 Runtime 未接线。

---

## 2. Host 现状 vs 缺口

本节引用 **PR #221 @ `e7806ecd`**。总体判断：**端口与装载/校验/计数语义已经实现且 fail-closed；真正的“求值器”完全缺席，E2E 用带标签的测试替身填充。**

| 组件 | 文件:行 | 已实现（装载/接线） | 缺席（产品求值器） | 产品路径还需要的 |
| --- | --- | --- | --- | --- |
| `CheckedExprRuntime` 端口 | `src/ca_agent_next/skills/_assurance.py:153-170` | 只有 `Protocol.load(*, checked_expr, descriptor_set, declared_types) -> LoadedWhenProgram`；注释明确 “外置正式实现（SR-013 AC-013-05）”；模块头注明 “no new runtime dependency; no CEL/protobuf in uv.lock”（`:133`） | **仓内零实现**；`pyproject.toml` `dependencies=[]`，可选 extra 只有 `ruamel.yaml`/`jsonschema`，`uv.lock` 无 cel/protobuf；测试里的 `CountingWhenRuntime` 只是计数替身（`tests/test_assurance.py:228-251`） | 由冻结契约授权的 CEL/CheckedExpr 运行时（实现身份、版本、Profile）及其在 Python Host 的依赖/架构决策 |
| `when` 程序装载 | `src/ca_agent_next/skills/_assurance.py:877-940` | `_project_when`：无 runtime 时以 `ASSURANCE_WHEN_RUNTIME_UNAVAILABLE` fail-closed（`:887-894`）；解析 `checkedExprPath/descriptorSetPath` 字节（`:901-902`）、调 `runtime.load(...)`（`:904-909`）、拒绝不可求值返回（`:916-920`）、把 checked/descriptor 摘要与 source range 固定进 projection digest（`:921-940`）；`_compiler2_artifact.py:81-89` 明确 “CheckedExpr bytes stay opaque here” | 无 CEL 反序列化/求值；无 `cel.expr.CheckedExpr` / `google.protobuf.FileDescriptorSet` 解码 | 冻结“字节→程序”的绑定：protobuf 类型 URL、CEL 版本、函数集、错误语义 |
| `WhenEvaluator` 端口 | `src/ca_agent_next/skills/resolver.py:464-476` | 三值 Protocol（注释仍写 “正式实现（AC-006-05 / 1.6.0 CheckedExpr）”）；Resolver 阶段 2 只让 `true` 进入显式集合，`absent` 进入语义候选，`false/error` 排除并留诊断（`resolver.py:1069-1119`）；`WhenState` = `absent/true/false/error`（`:201-214`） | 无产品默认实现；`AgentHost` 构造强制注入 `when_evaluator` 并检查可调用（`runtime/host_ingress.py:1109,1152-1159`）；E2E 全部注入替身 | 把 `CheckedExprRuntime` 与 `WhenEvaluator` 串成产品组合；错误类型/缺字段→`ERROR`→排除（不得 PASS/选择）的可验证实现 |
| `PredicateEvaluator` 端口 | `src/ca_agent_next/runtime/procedure.py:603-621` | Protocol `evaluate(*, run_id, node_id, kind, predicates, action_observations, stage_evidence) -> str`；Runner 在 `_run_predicate_stage` 调用（`:1454-1481`）；正常结果走路由、`UNKNOWN` 一律 FAILED 且 “never treated as a pass”（`:1499-1526`）；异常→`PRECONDITION_UNKNOWN/POSTCONDITION_UNKNOWN`（`:1482-1498`） | 无产品实现；且 **Port 签名与调用不一致**：调用额外传 `inputs=` 与可选 `predicateSpecs`（`:1471-1480`），Protocol 未声明，仅靠鸭子类型/test double 兼容 | 冻结 Predicate 求值器端口合同（参数来源、evidence 注入、verdict 映射、诊断记录）并实现 |
| 编译产物中的 Predicate 程序 | `src/ca_agent_next/runtime/procedure.py:318-382`；`tests/e2e/artifacts/ca-sl-1.6.0/modify-pdu-session-mas/skills/.../compiled/procedure.json` | Runner 解析 `predicates: list<str | {predicate, arguments[]}>`，得到 `predicate_specs=(predicateId, argumentExpressions)`（`:353-382`），只透传 id+参数表达式字符串 | **Artifact 无 Predicate CEL 程序**：`artifact-manifest.schema.json:896-915` role 枚举无 Predicate 角色；真实 manifest 的 `compiledFiles` 只有 ingress-links/procedure/request-schema/when.checked.pb/when.types.pb；`predicates.yaml` 不进入 Artifact | 新的 `/2`（或新版本）字段携带每个 Predicate 的 CheckedExpr/DescriptorSet + 参数类型 + evidence 签名，并被 Build/Verify 确定性产出 |
| Create E2E | `scripts/e2e/m2_host_create_full.py:367-400, 811-911, 1873-1925, 2328-2331` | `WhenTestDouble`（`label=TEST_DOUBLE_WHEN_RUNTIME (no CEL executed)`）、`ReceiptGatedPredicates`（`HARNESS_VALUE_BASED (receipt-gated; compiled CEL not executed)`）；`predicateEvaluator.calls` 记录（`:2328-2331`） | 真实求值：`ReceiptGatedPredicates.evaluate` 对 `*.observation.output` 只检查 `WIRE_OK` 后 `continue`（`:900-903`），不校验 decode 的 `status`/`qualification`/PSI/`pduSessionType`；依赖 Owner receipt 的 `COMMITTED` 值比较 | 产品 `when` 与 Create predicate 真实执行；证据包 `artifacts/acceptance/20261209-sr010-lifecycle-full/host-create-full-run.json` 实测 `testDoubles.whenEvaluator="TEST_DOUBLE_WHEN_RUNTIME (no CEL executed)"`、`predicateEvaluator.calls=[]`（与 Issue #222 事实一致） |
| Modify E2E | `scripts/e2e/m2_host_modify_live.py:438-465, 489-..., 1214, 1683` | `RealPredicateEvaluator` 自述 “HARNESS-ONLY ADAPTATION … faithful, value-based projection of the corrected ca-skills PR #105 CEL expression”（`:452-459`）；`supports_predicate_specs=True`（`:465`）；按 predicate id 手写 `n1_request_admitted` 等分支；`evaluations` 记录真实事实（`:1683`） | 不是产品 CEL：脚本内 Python if/else 重新表达作者 CEL；Predicate 参数来自脚本解析 | 产品求值器使用 Artifact 中的编译程序与真实 Provider Decode/Owner Observation 参数；脚本 evaluator 只能作为 unit fixture |
| Release E2E | `scripts/e2e/m2_host_release_live.py:305-310, 536-...`；`m2_host_create_ingress.py:292-310, 1851-1876, 2093-2105, 2469-2473` | `HostReleaseRun.supports_predicate_specs=True`，`evaluate` 按 predicate id 值比较（`:537+`）；ingress 用 `TestDoubleWhenRuntime`/`TestDoubleWhenEvaluator` 并断言 “the When port is a labelled TEST_DOUBLE_WHEN_RUNTIME”（`:2469-2473`） | 同上 | 同上 |
| 证据自述 | `artifacts/acceptance/20261209-sr010-lifecycle-full/README.md:71-100` | 明确 “Doubled / adapted (labelled; **not product evidence**)”，并声明 **Not proven: … product CEL evaluation** | — | Stage M 重跑时把产品路径与测试替身隔离，替身不计入产品 E2E PASS |

**`when.checked.pb` 是否可执行？** 否。`tests/e2e/artifacts/ca-sl-1.6.0/{modify,release}-pdu-session-mas/.../compiled/when.checked.pb`（457/458 B）与 `when.types.pb`（556/376 B）真实存在、被 manifest 引用，并由 Compiler 3.0.0 生成（manifest `generator.version=3.0.0`）；但 Next 仓内代码只把它们当**不透明 bytes** 装载/摘要/透传（`_assurance.py:901-909`），没有任何 protobuf 解码或 CEL 求值路径。Compiler 侧字节身份是冻结的：`Any(type.googleapis.com/cel.expr.CheckedExpr)` + `google.protobuf.FileDescriptorSet`，确定性 protobuf 序列化（`internal/sl16/when_event.go:8-34, 108-122`；`build.go:367-373`）。

**Predicate CEL 是否被 Compiler 编译/类型检查？** 1.6.0 管线：**否**。`internal/sl16/procedure.go:549-625` 的 `parsePredicateDefinition` 只读取 `evaluator.type` 与 `expression` 字符串到 `definition.Body`，没有 cel-go 编译、没有静态 bool 结果检查；`Body` 仅在 script 分支被当作引用解析（`internal/sl16/scripts.go:330`）。`cel-go` 在 1.6.0 管线中只用于 **`when`**（`internal/sl16/check.go:106-134, 232-260`；`when_event.go`；`when_input.go`）。`internal/compiler/cel_check.go` 的 predicate CEL 检查属 **v1alpha4 legacy 管线**（文件头第 3 行），不能计为 1.6.0 能力。ca-skills #105 文档的相同结论（“the Compiler does not parse/type-check predicate `evaluator.expression` bodies”）可作为作者侧交叉印证，但本轮已在 Compiler 源码独立核实。

---

## 3. Issue #222 验收条件逐项判定

### 3.1 逐项状态

| AC | 内容（据 Issue #222 正文） | 判定 | 依据 |
| --- | --- | --- | --- |
| 1 | 固定并引用正式 CA-SL 1.6.0 CEL/G.4 Profile、Compiler `/2` Artifact 契约和受测 Skill Source Commit；未冻结语义不得自行补齐 | **BLOCKED** | `/2` 契约已 FROZEN（可引用）；CEL/G.4 只有声明式 Profile（无运行时语义）；受测 Skill Source 仍是 ca-skills PR #105 Draft head `41c19872`（未 merge/release），证据 `environment.txt` `host_head=unknown` |
| 2 | 正式 Event 的 `when` 在产品 Host 中实际执行；记录 Artifact/CheckedExpr identity、输入来源、执行次数、结果；错误类型、缺字段、UNKNOWN 不得选择 Skill 或变成 PASS | **BLOCKED / NOT_RUN** | `CheckedExprRuntime` 无实现；Create 证据 `testDoubles.whenEvaluator=TEST_DOUBLE_WHEN_RUNTIME (no CEL executed)`；ingress 证据断言 when 端口就是替身（`m2_host_create_ingress.py:2469-2473`） |
| 3 | Create 的 `pdu.establish.n1_request_admitted` 实际执行，验证 NAS 5GSM / SUCCESS / qualified / Establishment Request / UE_TO_NETWORK / Header PSI / `projection.pduSessionType==1`；缺失/不匹配在任何 Owner Mutation 前停止 | **BLOCKED / NOT_RUN** | `host-create-full-run.json` `predicateEvaluator.calls=[]`；`ReceiptGatedPredicates` 对 `*.observation.output` 仅检查 `WIRE_OK`（`m2_host_create_full.py:900-903`） |
| 4 | Modify `pdu.modify.n1_request_admitted` 与 Release `release.n1_request_admitted`、`release.n2_command_built` 在产品路径实际执行；参数来自真实 Provider Decode / Owner Observation，而不是测试脚本重新构造 | **BLOCKED / NOT_RUN** | modify 由 `RealPredicateEvaluator` 手写 Python 分支（`m2_host_modify_live.py:438-465`）；release 由 `HostReleaseRun.evaluate` 值比较（`m2_host_release_live.py:537+`）；均非产品 CEL |
| 5 | 所有被 Procedure 引用的 Predicate 都有执行记录（ID、Node/stage、参数表达式、参数来源、结果）；零调用/漏调用/空定义/未支持表达式不得通过 | **BLOCKED / NOT_RUN** | Create 零调用；modify/release 记录来自脚本 evaluator；产品侧没有 `predicateId→编译程序` 映射，也无可执行的“未支持表达式”判定 |
| 6 | 增加正反测试：成功 Decode、Decode 失败、unqualified、错误 messageType/direction、PSI 不一致、缺字段、类型不符、Predicate 未执行、UNKNOWN、求值异常、空 Predicate 集合 | **BLOCKED** | Runner 层 `UNKNOWN`/异常 fail-closed 单测已有（`procedure.py:1482-1526`），但产品 CEL 路径不存在，无法构造“产品 when/predicate 正反测试”；不得用 harness 值比较测试替代 |
| 7 | Stage M 重跑时产品路径不再依赖 harness-only `WhenTestDouble` / value-based Predicate evaluator；替身（若保留）隔离为 unit-test fixture，不能计入产品 E2E PASS | **NOT_RUN** | 当前 Stage M 证据（`20261209-sr010-lifecycle-full`）仍用 `TEST_DOUBLE_WHEN_RUNTIME` + `HARNESS_VALUE_BASED`，README 明确 “not product evidence” |
| 8 | 独立复核确认产品执行轨迹与冻结规范一致，并将证据回链 #197 / PR #221 | **NOT_RUN** | 不存在“产品 when/predicate 执行轨迹”可供复核；本 Issue 仍 OPEN（创建于 2026-12-09，无评论/关闭动作） |

### 3.2 为什么不能自写 Python CEL、不能用 `cel-python`、不能调 Go `ca-runtime`

- **Issue #222 非目标原文：** “不引入 Python-native `procedure.py` 或第二套 Runtime”；“不改动已冻结的 CA-SL 1.6.0 语义；若发现语言/Profile 缺口，另提契约决策，不在本 Issue 偷加语法”；“不授权自行发明 CEL 扩展、绕过 Compiler 检查、把 Predicate CEL 体当成已编译 CheckedExpr，或猜测 `/2` 字段”；“前置未冻结时……不得以 `cel-python`、自写 Python evaluator 或 Go `ca-runtime` 参考实现替代 Next 产品路径”；“`ca-runtime` 在 Next 架构中是 Go 参考仓，不是 Next Python Host 的运行时依赖；不得为了此 Issue 把 Next 改成调用 Go Runtime”。
- **Agent.md §3（不可违反的架构约束，L71-L89）：** `when` 是 `assurance/contract.yaml` 顶层 CEL、由 Compiler 读取/校验/编译，`predicates.yaml` 只用于执行期业务判断（L77）；CA-SL 1.6.0 完整语言规范是机器语义的**唯一权威**（L78）；只允许 1.6.0，无兼容层/别名/fallback/双轨（L87-L88）；机器身份 `languageTarget=connectionagent.io/v1.6.0`、Compiler 3.0.0、`/2` 已由 Next 中央设计冻结，实施不得重选或引入别名（L89）。另 Agent.md L50 明确 “`ca-runtime` 与 `ca-agent` 是参考/目标仓，不是 Next 运行时依赖”；L46 明确 Host/Runtime 使用 Python。
- **依赖事实：** 当前 `pyproject.toml` `dependencies=[]`，`uv.lock` 无 `cel`/`protobuf`；新增 CEL 实现属于 Host 依赖/架构决策（SR-028/中央设计），不是 Issue #222 可自行决定的事项。自写求值器还会天然引入**未冻结 CEL 方言**（函数集、数值提升、nullable、错误语义），直接违反 “不改冻结语义” 与 “不发明 CEL 扩展”。

---

## 4. 精确设计差距：最小解阻交付物

结论：**在以下 D1–D4 冻结前，写任何 Python CEL 求值器/解析 predicates.yaml 的临时执行器都只会制造第二套方言；D1–D4 是产品执行的最小充分集。** 每个交付物都必须由对应 Owner 正式发布/冻结并独立复评，Next 侧不得先写字段、先猜语义。

### D1（Compiler Owner，`ca-skill-compiler`）Predicate CEL 编译产物契约

- **目标：** 让 Predicate 与 `when` 一样具有“已编译程序 + 参数签名”的机器契约。
- **最小字段（建议，需 Owner 裁决）：** `skills[].predicates[]`：`predicateId`、`parameters[]`（name + PrimitiveType / SchemaReference，与作者签名一致）、`evaluatorKind=cel`、`checkedExprPath`、`descriptorSetPath`、`sourcePath/sourceRange`、`evidenceSignature`（predicateId/parameter/guarantee 链接，复用现有 additive 形状）。
- **Artifact 侧：** 新增 `outputFile.role`（如 `predicate-checked-expr` / `predicate-descriptor-set`）；Build 确定性产出，Verify 逐字节比对；`artifact-manifest.schema.json` + `README` + Golden 同步更新。
- **版本边界：** `contracts/2` 已 `FROZEN`；Gate B 规则是 **新增字段必须新契约版本**（或由 Owner 明确加性扩展决策）。因此 D1 不是“改 `/2`”，而是“Compile Owner 决定 `/2` 扩展或新版本”。
- **禁止：** Host 运行时直接解析作者 `predicates.yaml` 的 CEL 文本并求值（绕过 Compiler 检查、等于把未编译 CEL 当程序）；把脚本 Python if/else 当作 Predicate 实现。

### D2（Next 中央设计 / AC-013-03 + SR-013）CEL 运行时绑定（runtime binding）

- **实现身份与版本：** 冻结执行语义所对应的 CEL 规范/实现身份（例如 cel-go 语义版本或等价的 Python 实现身份）与可复现版本；不允许“任选一个库”。
- **函数/扩展集合：** 与 `author-profile.json.when.allowedSyntax/deniedSyntax` 等价的运行时白名单/黑名单（宏、comprehension、数组下标、对象构造、动态成员、`time`/`random`/外部状态全部禁止）；明确 `has`/`size` 语义。
- **类型映射：** `when`/Predicate 环境变量类型；`event` 消息描述符（Compiler 已冻结 `connectionagent.ca.sl.v1.Event` 与 `Any(cel.expr.CheckedExpr)`、`FileDescriptorSet`）；G.4/OAS3 输入类型推导结果如何注入；int64 与 double 不隐式混合；nullable/union 的 lowering 结果。
- **字节契约：** CheckedExpr/DescriptorSet 的 protobuf 类型 URL、确定性编码、版本兼容策略；Host 端解码失败必须 fail-closed。
- **依赖/架构决策：** 在 Python Host 中引入 CEL 运行时（或用何种受控边界）必须单独走依赖与架构治理（当前 `dependencies=[]`）；不得以 `cel-python` 或自写 evaluator 作为“临时产品实现”。
- **产出：** AC-013-03（或后继冻结条目）的正式文本 + Next 设计/SR 更新 + 独立复评；Runtime `/2` wiring plan 的 Gate F 解阻条件之一。

### D3（Host/F02-F08 + Owner/Provider）Predicate 参数访问与 Gateway/Observation 投影规则

- **参数来源解析：** 将编译产物中的 `{predicate, arguments[]}` 表达式解析为真实值：`context.<name>...`、`inputs.<name>...`、`<node>.operation.output...`、`<node>.observation.output...`（CA-SL 1.6.0 §7 已定义作者侧 SourcePath；Host 侧绑定未冻结）。
- **Provider Decode / Owner Observation 投影：** `*.observation.output` 的确切形状（Provider 结果帧 vs Owner receipt）必须冻结；禁止像当前 `ReceiptGatedPredicates` 那样对 `.observation.output` 只查 `WIRE_OK`（`m2_host_create_full.py:900-903`）。
- **Evidence 注入：** `evidence` 保留命名空间、`{parameter: {refs: string[]}}` 只读投影、`evidenceUsed` 校验、缺失/非法 refs → UNKNOWN（CA-SL §8.1/§8.2 已定义作者语义，Host 执行规则需冻结）。
- **类型/缺失规则：** 缺字段、类型不符、数组元素缺失、`null` vs absent、类型转换（int↔decimal string **禁止**，见 ca-skills #105 的 blocked rows）分别映射 FAIL 还是 UNKNOWN，必须逐项冻结，不能由实现者猜。
- **禁止：** 在脚本/部署侧按 predicate id 手写分支；用 SourcePath 字符串猜测字段；静默把未解析参数当默认值。

### D4（Host 运行时 + 中央语义）Verdict/UNKNOWN 与可观测记录契约

- **映射：** CEL 结果 `false` → FAIL；求值异常/超时/缺输入/类型不符/未执行 → UNKNOWN（不得 PASS）；`when` 的 `error` → 排除候选（EXCLUDE，无 fallback），`false` → 排除，`absent` → 语义候选；空 Predicate 集合/未声明/未支持表达式 → fail-closed。
- **聚合与路由：** 阶段内全部 PASS 才 PASS；非 normal 且无显式 route → precondition REJECTED / postcondition FAILED；UNKNOWN 一律停止本次 Run（`procedure.py:1499-1526` 已实现 Runner 侧语义，但“求值错误如何产生 UNKNOWN”未冻结）。
- **诊断/记录：** 固定 `CEL_INVALID`、`PREDICATE_RESULT_INVALID`、`PREDICATE_EVIDENCE_INVALID` 等错误码边界；记录 `predicateId`、node/stage、参数表达式、参数来源（Provider/Owner/Context/inputs）、结果、CheckedExpr identity、执行次数；证据必须能证明“零调用/漏调用”检测。
- **Event 契约：** 只有 `event.type` 是冻结字段；Host 需在 Skill 选择前校验/归一化 `event.type`，非法/缺失 → 选择前拒绝（对应 golden G0-005～008、G0-014 当前 `NOT_APPLICABLE_HOST`）。该部分若要产品验收，必须由 Host 侧可执行测试补足。

### D5（ca-skills Publisher）受测 Skill 源冻结

- 合并/发布 ca-skills PR #105（1.6.0 lifecycle Skills + `docs/skills/decode-semantic-consumption-1.6.0.md` + `tests/decode-semantic/*`），并把精确 commit pin 进证据（当前 PR #221 只标注 “head 41c1987”）。
- 同时确认 Agent.md/CA-SL 允许的既有语言缺口（int↔decimal-string、数组元素访问、Predicate 参数跨类型比较）走**独立契约决策**，不在 #222 内偷加语法（与 Issue #222 非目标一致）。

### 4.1 停止条件（stop conditions）

满足任一条件即必须停止产品实现/验收推进：

1. `/2` 仍为 FROZEN 且没有新契约版本或显式加性决策 → 不得新增字段。
2. CEL runtime binding/Profile/函数集未冻结 → 不得写求值器、不得引入 `cel-python`、不得自造方言。
3. Artifact 无 Predicate 编译程序 → 不得在 Host 运行期解析 `predicates.yaml` 求值。
4. Gateway/Observation 参数访问与缺失/类型规则未冻结 → 不得猜测 SourcePath 解析或默认值。
5. UNKNOWN/verdict 映射未冻结 → 不得默认 PASS、不得把“未执行”记为通过。
6. 受测 Skill 源未合并/未 pin → 不得声称 AC-1 成立。
7. 任何“用 Go `ca-runtime` 或自写 Python evaluator 替代产品路径”的方案 → 直接拒绝（Issue #222 非目标 + Agent.md §3）。

---

## 5. 本轮结论

1. **Issue #222 保持 `BLOCKED / NOT_RUN`。** 直接阻塞是 AC-013-03 的产品验收未完成 + CEL 运行时语义未冻结 + Runtime `/2` 未接线 + Predicate 编译产物契约缺失，而不是 Next Host 缺少装配代码。
2. **Host 侧 seam 已按 fail-closed 方式就绪：** 无 runtime 时 `when` 装载直接拒绝；`when` 三值与 Predicate `UNKNOWN` 的“不得变 PASS”语义在 Resolver/Runner 已实现并有单测；Artifact 的 `when.checked.pb`/`when.types.pb` 可被透传但不可执行。
3. **现有 Stage M 证据仍有效但其边界不变：** Owner Mutation、N1/N2、PFCP、会话状态是真实证据；`when`/Predicate 是带标签的 Harness 替身，不能证明产品 CEL 语义。Create 证据 `predicateEvaluator.calls=[]`、Modify/Release 使用脚本侧值比较，均与 Issue #222 的披露一致。
4. **本轮未写任何产品代码，未自定义 CEL 方言，未以 Harness evaluator 冒充产品，未调用/替代 Go `ca-runtime`，未创建 Tag/Release/PR/评论。**
5. **最小解阻路径：** Compiler Owner 冻结 Predicate 编译产物（D1）→ Next 中央冻结 CEL runtime binding（D2）→ Host/Owner 冻结参数访问与 UNKNOWN 映射（D3/D4）→ ca-skills 合并发布受测源（D5）→ 之后才谈 Runtime `/2` 接线、Stage M 重跑与独立复评。

---

## 6. Evidence Index

### 6.1 本地文件（PR #221 @ `e7806ecd`）

| 路径 | 用途 |
| --- | --- |
| `src/ca_agent_next/skills/_assurance.py:133,153-170,877-953` | `CheckedExprRuntime` 端口、`when` 装载 fail-closed、字节透传 |
| `src/ca_agent_next/skills/_compiler2_artifact.py:81-89` | `Compiler2WhenLayout`：CheckedExpr bytes 不透明 |
| `src/ca_agent_next/skills/resolver.py:201-214,301-310,464-476,1069-1119` | `WhenState`/`WhenEvaluation`/`WhenEvaluator` 与三值选择语义 |
| `src/ca_agent_next/runtime/procedure.py:603-621,1454-1526` | `PredicateEvaluator` 端口、Predicate 阶段、UNKNOWN fail-closed |
| `src/ca_agent_next/runtime/host_ingress.py:1102-1159,2294-2298` | `AgentHost` 强制注入 `when_evaluator`/Predicate evaluator（无产品默认） |
| `pyproject.toml` / `uv.lock` | `dependencies=[]`，无 cel/protobuf |
| `tests/test_assurance.py:228-251` | 仅测试用 `CountingWhenRuntime` 替身 |
| `scripts/e2e/m2_host_create_full.py:367-400,811-911,1873-1925,2328-2331` | Create 的 when/predicate 替身、入口 wiring、`predicateEvaluator.calls` |
| `scripts/e2e/m2_host_modify_live.py:438-465,1214,1683` | Modify 的 `RealPredicateEvaluator`（HARNESS-ONLY）与 evaluations |
| `scripts/e2e/m2_host_release_live.py:305-310,536-...` | Release 的 `HostReleaseRun` value-based evaluate |
| `scripts/e2e/m2_host_create_ingress.py:292-310,1851-1876,2093-2105,2469-2473` | `TestDoubleWhenRuntime`/`TestDoubleWhenEvaluator` 与 “labelled” 断言 |
| `artifacts/acceptance/20261209-sr010-lifecycle-full/README.md:71-100` | 明确 “not product evidence / Not proven: product CEL evaluation” |
| `artifacts/acceptance/20261209-sr010-lifecycle-full/host-create-full-run.json` | `testDoubles.whenEvaluator` / `predicateEvaluator.calls=[]` |
| `artifacts/acceptance/20261209-sr010-lifecycle-full/host-run-modify.json:890` | `correctedCelSource: ca-skills PR #105 head 41c1987` |
| `artifacts/acceptance/20261209-sr010-lifecycle-full/environment.txt` | `host_head=unknown`（Host 提交未 pin） |
| `tests/e2e/artifacts/ca-sl-1.6.0/*/.../compiled/when.checked.pb`、`when.types.pb` | 真实 Compiler 3.0.0 产出的 when 程序字节（457/458/556/376 B） |
| `tests/e2e/artifacts/ca-sl-1.6.0/modify-pdu-session-mas/manifest.json` | `skills[].when`（checkedExprPath/descriptorSetPath）与 3.0.0 generator |
| `docs/sr-010-m2-host-create-ingress.md` §“What remains” | “official CheckedExpr/CEL runtime … real compiled predicate evaluator” 仍未完成 |
| `.agent-tmp/issue222/compiler/`（临时只读解包） | Compiler `v3.0.0` 源码核验：`internal/sl16/procedure.go:549-625`（Predicate body 不编译）、`internal/sl16/check.go:106-134,232-260`（when 才用 cel-go）、`internal/sl16/when_event.go:8-34,108-122`（CheckedExpr type URL/确定性）、`build.go:367-373`（when 产物）、`contracts/2/artifact-manifest.schema.json:494-538,896-915`、`tests/golden/report-20261130.json`。该目录为临时 scratch，不属于交付物。 |

### 6.2 远端证据（URL）

- Issue #222（OPEN）：https://github.com/odango-chan/ca-agent-next/issues/222
- PR #221（Draft/OPEN，head `e7806ecd`）：https://github.com/odango-chan/ca-agent-next/pull/221
- Next main `05319caf`：https://github.com/odango-chan/ca-agent-next/commit/05319caf36e14f24c170d7a5c960777824f56e1f
- Next #153（最新实质评论 2026-12-08，AC-013-03/Runtime 阻塞确认）：https://github.com/odango-chan/ca-agent-next/issues/153#issuecomment-7518176814
- Next #153 的 2026-12-03 Gate A/B/C 状态更正：https://github.com/odango-chan/ca-agent-next/issues/153#issuecomment-7369096444
- SR-013 @ main（AC-013-03 行、“产品 AC 仍未 PASS”）：https://github.com/odango-chan/ca-agent-next/blob/05319caf36e14f24c170d7a5c960777824f56e1f/docs/SR/SR-013-Compiler%E5%B7%B2%E6%A3%80%E6%9F%A5when%E4%B8%8E%E5%8F%91%E5%B8%83%E4%BA%A7%E7%89%A9.md
- Agent.md §2/§3：https://github.com/odango-chan/ca-agent-next/blob/main/Agent.md#L44-L89
- Compiler #62（OPEN，Gate B 冻结记录）：https://github.com/odango-chan/ca-skill-compiler/issues/62#issuecomment-7337866023
- Compiler `/2` 契约包（`status=FROZEN`）：https://github.com/odango-chan/ca-skill-compiler/blob/main/contracts/2/contract-package.json
- Compiler `v3.0.0` Release：https://github.com/odango-chan/ca-skill-compiler/releases/tag/v3.0.0
- ca-skills Release `ca-sl-1.6.0`：https://github.com/odango-chan/ca-skills/releases/tag/ca-sl-1.6.0
- ca-skills 1.6.0 声明式 Profile：https://github.com/odango-chan/ca-skills/blob/ca-sl-1.6.0/contracts/ca-sl-1.6.0/author-profile.json
- ca-skills 1.6.0 声明式 Goldens：https://github.com/odango-chan/ca-skills/blob/ca-sl-1.6.0/tests/golden/ca-sl-1.6.0/golden-cases.json
- ca-skills PR #105（OPEN/Draft，head `41c19872`）：https://github.com/odango-chan/ca-skills/pull/105
- ca-runtime `/2` wiring plan（`PLAN_ONLY / NOT_STARTED / BLOCKED_ON_AC_013_03_FREEZE`）：https://github.com/odango-chan/ca-runtime/blob/f193039e666772b98f3aae2232ee9894a3ea5ee3/docs/design/runtime-api2-wiring-plan-20261201.zh-CN.md
- ca-runtime `/2` integration gap：https://github.com/odango-chan/ca-runtime/blob/f193039e666772b98f3aae2232ee9894a3ea5ee3/docs/design/runtime-api2-integration-gap-20261201.zh-CN.md
- ca-runtime 内部 CEL 实现（仅参考仓内部，不构成 Next 依赖）：https://github.com/odango-chan/ca-runtime/blob/f193039e666772b98f3aae2232ee9894a3ea5ee3/internal/execution/engine/applicability.go

### 6.3 未验证项（UNVERIFIED）

- #153 在 2026-12-02 Gate B/C 之后的**聚合 G0 计数**（正文仍为 2026-11-30 的 5/8；后续评论未重发计数）。
- ca-skills PR #105 的**合并/发布时间**（本轮为 OPEN/Draft）。
- Stage M 证据对应的 **Host 精确提交**（`environment.txt` 为 `host_head=unknown`；只能以 PR #221 head `e7806ecd` 作为分析快照）。
- Predicate CEL 的**运行时 Profile 是否存在任何私有/未公开冻结文本**（公开源未见；不得据此反推已冻结）。
