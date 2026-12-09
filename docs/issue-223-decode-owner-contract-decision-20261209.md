# Issue #223：NAS Decode→Owner 契约决策（第二轮独立整合复核后的设计修订）

> 文档类型：跨仓契约方案对比 / 字段权威矩阵 / 阻塞边界决策 / 验收设计（**技术建议，NOT APPROVED**）
> 日期：2026-12-09（第二轮修订）
> 状态：`ROUND-2-REVISED` / `DESIGN-ONLY` / `NOT_APPROVED`。本轮**只做设计**：修改本文档与 #223 跟踪记录，核对跨仓真实实现，补充设计图、字段矩阵、契约边界和验收标准；**未实施任何 Provider/Host/Skill/Owner 产品代码**，**未修改任何冻结契约**，未合并、未转 Ready、未发布、未打 Tag、未关闭 Issue。
> 当前有效基线：**§7 及之后**；§1–§6 是 2026-12-09 Stage-M 证据快照与第一轮方案分析，作为历史证据保留，涉及"字段消费方式"的结论以 §8–§15 为准。§3–§4 的旧 A/B/C 建议已被 §7 明确取代，不得按旧建议直接实施。
> 唯一设计文档：本文件。本轮**没有创建第二份设计文档**。

---

## 0. 版本基线（本轮实测，不作为可修改授权）

所有 SHA/状态均由本地 git 或 GitHub API 在本轮实测；无法由证据证明的关联一律标注 `UNVERIFIED`。本轮只读这些基线。

| 组件 | 引用 | 实测值 / 状态 | 验证方式 |
| --- | --- | --- | --- |
| ca-agent-next PR #221 | `feat/sr-010-create-ingress-e2e` | head = `03dab6d7ebb3d5fdbdade674541d3789c6f4920b`；OPEN / Draft；base `main` | `gh api pulls/221`；本地 `git fetch origin pull/221/head` + `git cat-file` |
| ca-agent-next `origin/main` | `main` | `05319caf36e14f24c170d7a5c960777824f56e1f` | `gh api commits/main` |
| Issue #223 | 当前正文 | OPEN；标题 `[SR-011][M2][P1] Close NAS Decode-to-Owner binding and QoS operation-code gap`；`updated_at=2026-12-09T07:44:53Z`；2 条评论 | `gh api issues/223` |
| Issue #222 / #225 | 产品 CEL / ingress | 均 OPEN，独立追踪 | `gh api issues/222`、`issues/225` |
| ca-skill-compiler v3.0.0 | tag `v3.0.0` | annotated tag `8108593e8978aa979a7c86f5cdd8cdf244b47760` → commit `15935d345f153e7898a59089480131145109b27a` | `gh api git/ref/tags/v3.0.0`；本地 worktree 复核源码；二进制 sha256 `65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342` 用于本轮静态编译验证 |
| Compiler `/2` 契约 | `connectionagent.io/compiler-artifact/2` | 冻结形状未改；manifest 无 digest 字段 | `contracts/2/*`；本轮编译 fixture 未改任何 `/2` 输入/输出结构 |
| ca-client-tools `origin/main` | Provider v3 契约基线（候选，未正式发布） | `5ba1f490b2364f0216937b9ab78cc8b0400f506f` | `gh api commits/main`；本地 `origin/main` |
| ca-client-tools PR #59 | Owner 1.6.0 快照 + sidecar | head = `6ac964561406353e4699a0bb6213c998e37c7ea9`；OPEN / Draft | `gh api pulls/59` |
| ca-skills PR #105 | 三 Skill | head = `41c19872dbc93231bcd31df2e8a509f1eceaf21a`；OPEN / Draft | `gh api pulls/105` |
| ca-skills `origin/main` | `main` | `8f5679afe4bc434333ec6e028f7bf7f06b199c1b` | `gh api commits/main` |
| Owner MAS 1.6.0 | tag `owner-mas-1.6.0` | annotated tag `f1040f392230558148a864b9dc754bac00fc8203` → commit `989e064cc02d4851d1e334a226bbcfd37524d5a3` | `gh api git/ref/tags/owner-mas-1.6.0`；本地 `env-openamsm` 复核 |
| Host Artifact Store v2 | `ca-host.artifact-store/v2` | **no-hash** 冻结契约：随机 opaque `artifactRef`，不计算/不传输/不校验 SHA-256/checksum/digest | `Agent.md` L85；`src/ca_agent_next/artifacts/__init__.py` L1-19、L259-261、L1260-1270 |
| 第一轮独立复核 | `.review-223/issue-223-independent-design-review-20261209.md` | 结论 `CHANGES_REQUIRED`（0 P0 设计方向否定，2 个 P0 修订项） | 全文复核；其 P0/P1/P2 已在 §12 逐项映射修订 |

**冻结边界（本任务明确禁止修改）**：CA-SL 1.6.0 语言规范与 `ca-sl-1.6.0` Release、Compiler `/2` 机器契约与 Compiler v3.0.0、已发布 `owner-mas-1.6.0`（含 tag / manifest / publicationDigest）、Host Artifact Store v2、ca-client-tools v3 Provider 契约（`contracts/provider-bindings/v3` 的 Schema 与 catalog；当前为候选基线，正式发布仍 NOT_RUN）。任何改变这些字节或语义的动作都必须走新版本/新设计门，不得“就地修补”。

**来源缩写**（矩阵使用）：

| 缩写 | 含义 |
| --- | --- |
| `P-NAS-v3` | Provider v3 NAS 5GSM 解码输出 Schema `urn:wtlab:ca-client-tools:openamsm:codec-nas-5gsm-decode-output:v3`（ca-client-tools@5ba1f49） |
| `P-NAS-v4` | 本文建议的**新增**输出 Schema 版本（示例名，未批准），在 v3 基础上新增 root-required `bindingView` |
| `P-OP` | Provider 源码 operation 语义 `protocol/nas5gsm/modify.go` L28-44（`Create=1/Delete=2/Modify=3`、`Valid()`） |
| `P-CAT-v3` | `contracts/provider-bindings/v3/provider-bindings.yaml` |
| `SK-PRED` / `SK-PROC` / `SK-SCHEMA` | ca-skills@41c19872 `skills/<skill>/assurance/{predicates,procedure}.yaml`、`schemas/*` |
| `OWN-*` | Owner `owner-mas-1.6.0` 发布 input/output Schema（`urn:openamsm:mas:v2:*`） |
| `CTX` | Provider READ `ca-client-tools.openamsm.smf.mas.context.read`（`contextKind=pa/upn`） |
| `SBI-OAS` | 3GPP TS 29.502 `SmContextCreateData`（env-openamsm 固定 commit `dc83ccbf…`，blob `3572be03…`） |
| `SPEC` | `docs/规范/CA-SL 1.6.0完整语言规范.md` |
| `E2E` | `artifacts/acceptance/20261209-sr010-lifecycle-full/`（Stage-M 证据；仅证明业务副作用，不证明本 Issue 语义） |
| `EV-CC` / `EV-HOST` / `EV-CT` / `EV-5QI` | 本轮四份只读核对报告（见 §14.2；原始文件位于 `.agent-tmp/issue223-r2/`，未纳入版本库） |

---

## 1. 字段权威矩阵（Stage-M 历史快照 @ 03dab6d7；现状结论见 §8）

> 本节记录第一轮设计时的字段消费现状，是问题发现的证据。**它不是目标设计**；本轮修复后的目标字段来源见 §8。`已消费` 只表示字段进入 Gate 或被 Owner 调用接受；`已绑定` 表示字段值真正确立 Owner 参数值。

### 1.1 Create 腿（N1 5GSM 0xC1 → `establish-pdu-session-mas` → Owner Create 序列）

| 业务参数 | SBI 输入 | Decode 输出字段/类型 | Gate/谓词条件 | Owner 参数/类型 | 权威来源 | 当前消费状态 | 差距 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PDU Session ID（PSI） | `SmContextCreateData.pduSessionId`（integer 0..255；Skill request 限 1..15） | `header.pduSessionIdentity`：integer 1..15；`header` 整体**可选**，存在时三子字段 required | `pdu.establish.n1_request_admitted`：`has(decoded.header) && decoded.header.pduSessionIdentity == pduSessionId` | `psi`（integer 1..15） | SBI-OAS；`P-NAS-v3` L65-86；`SK-PRED`；`OWN sc-create_sm_context.input` | 相等门禁已存在；Owner 参数仍绑 `inputs.pduSessionId`，不是 header | header 可选 ⇒ 不能作 SourcePath，只能做相等门禁；无“值绑定”语义 |
| PDU Session Type | **无 SBI 字段** | `projection.pduSessionType`：integer（Schema 未给 bounds；真实值 1） | `has(decoded.projection.pduSessionType) && ... == 1` | **Owner 1.6.0 `sc-create_sm_context.input` 没有 `pduSessionType` 属性**（本轮核实）；当前只做 gate | `P-NAS-v3` L187-190；`SK-PRED`；`OWN sc-create` | 部分消费：gate 证明 code==1 | 不是 Owner 参数；不存在 int→"IPV4" Owner 绑定缺口（原表必须修正为 gate-only） |
| DNN / S-NSSAI | `SmContextCreateData.dnn` / `.sNssai` | 0xC1 Request profile 不声明 | 无 | `dnn`（string）、`sNssai`（object） | SBI-OAS；`P-NAS-v3` | 有意由 SBI 提供 | **不是缺陷**，不得迁移到 Decode |

### 1.2 Modify 腿（N1 5GSM 0xC9 → `modify-pdu-session-mas` → `mas.upn.up.qos.delta`）

| 业务参数 | 当前输入来源 | Decode 输出字段/类型 | 当前 Gate 条件 | Owner 参数/类型 | 当前消费状态 | 差距 |
| --- | --- | --- | --- | --- | --- | --- |
| PSI | `inputs.pduSessionId`（SBI/上下文） | `header.pduSessionIdentity`：integer（header 可选） | `has(decoded.header) && header.psi == pduSessionId` | `psi` integer 1..15 | 相等门禁；Owner 取 inputs | header 可选 ⇒ 不能绑定 |
| **QoS Flow 操作码** | **无输入来源** | `projection.requestedQosFlows[0].operation`：integer（required；语义 1/2/3） | **完全不检查**（11 条件中无 operation） | Owner 无操作码参数；`qos_flows_delta` 是 const `"1"` 标记 | **未消费（最关键单点）** | 合法 CREATE(1)/DELETE(2) 可通过 gate 进而调用改 QoS |
| QFI | `inputs.qosTarget.qfi`（string） | `...requestedQosFlows[0].qfi`：integer required | 无数值比较 | `qfi` string | 未从 Decode 消费 | int↔decimal-string + 数组元素访问 |
| 5QI | `inputs.qosTarget.five_qi`（string，**授权来源未验证**） | Requested QoS 永不发布授权 5QI；`fiveQiWithoutAuthorization` 只用于拒绝 | 检查 `requestedQosHasUnauthorizedFiveQi` 缺失/false | `five_qi` string required | 未从 Decode 消费；授权来源不存在 | 见 §10 |
| GFBR/MFBR UL/DL | `inputs.qosTarget.*`（string bps） | `...gfbrUplinkBps` 等 integer bps | 无值比较 | `gfbr_*`/`mfbr_*` string | 未从 Decode 消费 | 类型 + 数组访问 |
| PTI | 无 Owner 参数 | `header.procedureTransactionIdentity` integer 0..254 | 未检查 | 无 | 仅证据 | 不属 Modify 主差距 |

Stage-M 真实值：Decode `PSI=6, PTI=1, operation=3, qfi=1, gfbr=200000/400000, mfbr=500000/1000000, 无 5QI`；Owner 收到 `qfi="1", five_qi="9", gfbr_ul="200000", ...`。证据显式标注 `claimedAsProof=false`、“数值构造上一致”（`host-run-modify.json` L1007-1017、L1412-1421）。**这不是绑定证明。**

### 1.3 Release 腿（N1 5GSM 0xD1 → `release-pdu-session-mas` → `mas.ssm.n1.release.build` → …）

| 业务参数 | 当前输入来源 | Decode 输出字段/类型 | 当前 Gate 条件 | Owner 参数/类型 | 当前消费状态 | 差距 |
| --- | --- | --- | --- | --- | --- | --- |
| PSI | `inputs.pduSessionId` | `header.pduSessionIdentity` integer（可选） | `has(header) && header.psi == pduSessionId` | `psi` integer | 相等门禁 | header 可选 |
| PTI | `inputs.pti`（harness 由整数 CLI `--pti` 经 Python `str()`） | `header.procedureTransactionIdentity` integer 0..254 | **Gate 不比较 PTI** | `pti` string required | 未从 Decode 消费 | int↔string + header 可选；Stage-M 相等是巧合 |
| N2 Cause | Owner 构建 | 0xD1 `cause5gsm` / N2 decode cause | 不检查 cause | 无 | 仅证据 | 不影响 happy-path 绑定 |

Stage-M：0xD1 hex `2e0601d1`，PSI=6、PTI=1；Owner `psi=6`、`pti="1"`。PTI 来源是 harness 参数（`m2_host_release_live.py` L520-524 `str(pti)`），不是 decode header。

---

## 2. 已核实的精确差距（Stage-M 历史快照，仍成立）

### (a) Modify 的 Owner 参数来自 `inputs.qosTarget`，不是 Decode
`SK-PROC` L61-79 的 `apply_qos_delta.arguments` 全部为 `inputs.qosTarget.*`；编译产物同构；唯一“值相等”证据在 harness `_same_decimal()`（`m2_host_modify_live.py` L1601-1628），并明确 `claimedAsProof:false`。

### (b) Modify gate 不检查操作码 ⇒ 合法 Delete(2) 可通过
`SK-PRED` L45-63 的 11 个条件无 `requestedQosFlows[0].operation`；`host-run-modify.json` L911-923 的 11 条件同样没有。Provider 有 `QoSFlowOperation.Valid()`（`modify.go` L42-44），但 **v3 family 输出路径不调用它**（本轮核实：`protocol/nas5gsm` 只被 example 引用；`protocol/codec/nas_family.go` 直接把 Free5GC `OpCode` 拷贝成 uint64；schema 中 `operation` 是无 enum/bounds 的 integer）。因此未知/越界操作码也会以 SUCCESS 输出。

### (c) Release PTI 来自 `inputs.pti`，与 Decode header 无已证明相等
`SK-PRED` L30-44 不比较 PTI；`SK-PROC` L55-73 `pti: inputs.pti`；harness 用 `str(pti)` 代偿；Owner `pti` 是 string，decoded 是 integer，CA-SL 1.6.0 无转换/跨类型比较。

### (d) CA-SL 1.6.0 无法表达 int↔decimal-string、数组元素访问、跨类型比较；Compiler 不校验谓词 CEL 体
- `SPEC` L156、L232、L398-404：arguments 只允许 SourcePath/标量字面量；CEL Profile 允许静态字段点访问、同数值类型比较、`has`、`size`；禁止动态索引/切片/宏/自定义函数；int64/double 不隐式混合。
- 本轮用 Compiler v3.0.0 **实测确认**：`requestedQosFlows[0]` 不是合法 SourcePath；对 string 目标它会被**静默当成字符串字面量**（危险！），对 integer 目标会报 `INPUT_TYPE_MISMATCH`。
- Compiler `/2` 不解析/不类型检查 Predicate `evaluator.expression` 体（`internal/sl16/procedure.go` L599-627；本轮用垃圾 CEL、`string(...)`、不存在字段做负例，`check/build/verify` 仍 exit 0）。

### (e) 产品 Host 没有 CEL 运行时；Stage-M gate 是 harness 值判定
`runtime/procedure.py` L603-621 只有 `PredicateEvaluator` Protocol；`src/` 无产品实现；构造时缺失 evaluator 会 fail-closed（L670-675），`AgentHost` 也会拒绝无 evaluator 的 RunPlan（`host_ingress.py` L2294-2298）。Stage-M 的 create `predicateEvaluator.calls=[]`（`host-create-full-run.json` L3317-3319）、`TEST_DOUBLE_WHEN_RUNTIME`、modify/release harness 值判定均为测试替身。

### (f) Provider READ 的 Host 输出信封/投影未闭合（本轮进一步确认更严重）
- Provider 成功 decode 的线缆结果是 `{ "httpStatus": 200, "response": <NAS Output Schema 文档> }`（CT59 `internal/provider/server.go` L584-590、`readhandlers.go` L178-191）。
- 产品 Host **不剥离信封**：`provider_v2.py` L1527-1533 把整个 `result` 作为 observation；`action.py` L617-640、`procedure.py` L519-539 原样传递并只加 `__*` 元数据。剥离只存在于 `scripts/e2e/*` harness（`m2_host_modify_live.py` L560-562 等）。
- 产品 Host 的 `responseSchema` 校验只来自 Provider catalog descriptor 的 `responseSchema` 字段（`provider_v2.py` L1119、L1161-1197、L1563-1571）；真实 Provider 的 `describeBinding()`（CT59 `internal/provider/protocol.go` L839-895）**从不下发该字段**，NAS decode binding 也没有 `response.schemaRef`（`P-CAT-v3` L168-189）。⇒ **NAS decode READ 目前完全没有 Host 侧输出 Schema 校验**，只有 Provider 自校验。
- 产品 Host 不加载已安装 Interface Package / `provider.yaml` / `interfaceSnapshotDigest`（`src/**` grep 无 loader）；`extensions.tools.interfacePackage` 只被解析成字符串、从未使用（`plugins/manifest.py` L691-701）。

---

## 3. 原始三方案比较（历史分析；现行设计以 §7 为准）

> 说明：以下三案都必须守住 §0 冻结边界。“最小”只按“能同时消除 §2 的绑定与操作码缺口、且不改冻结契约”的充分性衡量。

### 3.1 方案对照总表

| 方案 | 字段来源 | 类型/转换责任 | 消费者 | 失败语义 | 所属仓库 | 成本/风险 |
| --- | --- | --- | --- | --- | --- | --- |
| **A. Provider 规范投影** | Provider Codec READ 新增规范化可绑定字段（新 Schema 版本） | Provider | Skill 谓词 + Owner 参数 | Provider 对非法操作码可拒绝；Skill gate 强制 | ca-client-tools + Host 投影 + ca-skills | 中 |
| **B. Owner 输入契约调整** | Owner 新版本 typed contract | Owner | 新 Skill | Owner 无法替 Skill 读 decoded 操作码 | env-openamsm + bindings + ca-skills | 高，单独不充分 |
| **C. 版本化语言能力扩展** | CA-SL 新版本（数组访问/转换/谓词编译） | 语言/Compiler/Host | 所有 Skill | 语言层可表达 | Next 规范 + ca-skills + Compiler + Host | 最高，1.6.0 内不可能 |

### 3.2 原方案 A 详解（独立 canonical projection Schema；已被 §7 取代）
旧 A 曾设想 Provider 另建独立 canonical projection Schema。该含义**不再有效**：binding view 必须与 Raw 同属一个正式 Output Schema（同一 owner、同一版本），不是第二份 Schema。旧 §4.1 的“建议采用 A 作为唯一实施方向”**已作废，不得按旧文直接实施**。

### 3.3 方案 B 详解（Owner 输入契约调整）
需要 Owner 新版本（新 tag + 22 callable 回归 + Provider bindings 再生成），且单独不解决 CA-SL 数组访问与操作码 gate；仅可作为未来组合方案。

### 3.4 方案 C 详解（版本化语言能力扩展）
长期根因方案，但需要新语言版本、Compiler、Host Runtime、Publisher 与三 Skill 迁移；不得在 1.6.0 或 `/2` 内偷加。

---

## 4. 历史决策建议（不得按本节直接实施）

旧版曾建议“采用方案 A”。该建议已被 §7.2–§7.4 的 E-a/E-c 组合取代；**E-b 本轮明确不批准**。旧的“以摘要关联原始 N1/N2”也与 Artifact Store v2 no-hash 冲突，已按 §7.8 修正。

---

## 5. 第一轮 Issue #223 验收状态（历史；现行验收见 §12）

第一轮把 AC 拆为 10 项并标出 BLOCKED。本轮重新按 14 个负例 + 正例 + 分阶段证明重写验收矩阵（§12），旧表只保留为历史快照。

---

## 6. 证据索引（历史 Stage-M 部分）

沿用第一轮 §6 的 Stage-M 证据索引（README、decode-provider-response、host-run-modify、release-host-run、host-create-full-run、编译产物、Owner 固化副本、Provider sidecar、CA-SL 规范、SR-029、SR-013）。本轮新增的跨仓核对证据见 §14。

---

## 7. 第二轮架构修订：E-a / E-b / E-c 取舍与现行设计

> **本节是当前有效设计基线**，取代 §3–§4 的历史建议。本节仍为设计提案，`NOT_APPROVED`，不授权任何仓库实施。

### 7.1 核心原则：Decode 合格 ≠ 业务允许执行

必须把四层责任分开，这是本轮修订的出发点：

| 层 | 负责什么 | 不负责什么 |
| --- | --- | --- |
| **Codec（Provider Decode Tool）** | 协议解码（parser/IE/长度/方向）、协议资格（status、qualification、合法操作码、单/多 Flow 的事实、header 存在性）、协议事实的规范化视图 | 不判断“当前 Skill 是否允许执行”；不输出 `qualifiedForModify` 这类消费者业务资格；不把合法的 CREATE/DELETE 标成解码失败 |
| **Skill Predicate** | 业务条件：当前 Skill 只接受 operation=MODIFY、单 Flow、无 qosRules、无未授权 5QI、PSI 与 SBI 一致、授权 5QI 可用等 | 不解析 NAS、不重新解码、不重建 binding view |
| **Host** | 真正执行 Predicate（产品 CEL/检查器）、按 Procedure 路由、fail-closed、通过 MutationGateway 执行 Owner 变更、校验 Provider 输出符合 Tool Schema（数据完整性） | 不在 Host 内定义业务资格；不用 `requireQualified` 代替 Predicate；不做 int→string 隐式转换 |
| **Owner** | 执行被批准的业务变更、返回 receipt/commit proof | 不解析 NAS；不替 Skill 判断“这个 NAS 请求是否允许” |

为什么必须这样分（用具体例子说明）：

1. **CREATE(1) 是合法 NAS Decode 结果。** 一条 `PDU_SESSION_MODIFICATION_REQUEST` 请求新建 QoS Flow，解码上完全合法，Provider 应返回 `SUCCESS` + `qualified=true`。但当前 `modify-pdu-session-mas` Skill 只实现了 “修改已有 QoS”（`mas.upn.up.qos.delta`，`qos_flows_delta="1"`），没有实现 Create Flow 的 Owner 语义。若把 CREATE 当作解码失败，就会把合法的协议事实错误降级，污染 Raw 证据与 qualification 语义。
2. **DELETE(2) 同理是合法 Decode 结果。** 它会删除一个 QoS Flow；当前 Skill 也不能执行删除。若 Codec 把它标成 `INVALID`，后续审计就无法区分“协议非法”和“业务未实现”。
3. **MODIFY(3) 才是当前 Skill 允许执行的操作。** 这是 Skill 的能力边界，不是协议合法性边界。
4. **不能通过新增 `qualifiedForModify` / `requireQualified` 把业务资格塞回 Provider 或 Host。** 那样会让 Provider/Host 维护第二套业务资格判断：Provider 不知道未来 Skill 会怎样消费，也无法覆盖 5QI 授权、PSI/SBI 一致性等其他业务条件；Host 若据此强制 admission，会掩盖“Predicate 没有执行”的事实，形成两个权威来源和漂移。业务资格必须只有 Predicate 一个执行点。
5. **Host Output Schema Validation 是数据完整性检查，不是业务授权。** 它只证明“Provider 实际返回的字节符合 Tool 发布的 Output Schema”；即使 Schema 校验 PASS，也不代表 operation=3、5QI 已授权、PSI 匹配。反过来，Schema 校验 FAIL 必须在任何 Owner Mutation 之前 fail-closed。

**结论：**
- Codec 负责**协议解码 + 协议资格**；
- Skill Predicate 负责**业务条件**；
- Host 负责**执行 Predicate + 数据完整性校验 + mutation 路由**；
- Owner 负责**变更与回执**。

### 7.2 E-a（Tool-owned Schema + Required Binding View）——保留为推荐方向

#### 7.2.1 设计目标

在不改冻结契约的前提下，让 CA-SL 1.6.0 Skill 能**静态地**通过 Compiler `/2` 绑定 Decode 结果中的标量字段，并让 Owner 参数直接来自同一次 Decode。做法：Provider 在**新的** NAS Output Schema 版本（示例 `P-NAS-v4`）中增加一个 **root 级 required 的 `bindingView`**；它是同一 Decode Tool 的派生标量视图，与 Raw 字段同一个 Schema、同一个版本、同一个 owner。

#### 7.2.2 为什么必须 root-required（Compiler `/2` 硬约束）

本轮用 Compiler v3.0.0 实测得到以下规则（证据见 §14.2 EV-CC）：

- `internal/sl16/arguments.go` L541-574 `walkSchemaPath`：路径上**每一段**都必须在父 Schema 的 `required` 中，`present` 逐段 AND；任一段不在 required ⇒ `SOURCE_NOT_AVAILABLE`（消息：“SourcePath is not guaranteed to be present on every path”）。
- `additionalProperties:false` 不参与 SourcePath 判定；`$ref` 可以解析；`allOf/oneOf` 不展开；数组整段可绑定但**元素不可索引**；nullable 中间节点直接 `SOURCE_NOT_AVAILABLE`；叶子 nullable ⇒ `INPUT_NULLABILITY_MISMATCH`。
- 当前 v3 Schema（`P-NAS-v3` L8-20、L87-91）：root required 包含 `projection`，但 **`projection` 自身没有 `required` 列表**；`header` 不在 root required 中。

实测矩阵（29 个变体，真实 skillc2 v3.0.0 二进制）：

| 变体 | 结果 | 说明 |
| --- | --- | --- |
| 新 root-required `bindingView`（`required:["modify","release","create"]`，子对象再 required 全部标量） | ✅ check/build/verify exit 0，0 diagnostics | 目标形态 **成立** |
| 可选 `bindingView`（不在 root required） | ❌ 13 diagnostics（`PREDICATE_TYPE_MISMATCH`/`SOURCE_NOT_AVAILABLE`） | 这正是第一轮 P0-1 的根因 |
| `bindingView` 放在现有 `projection` 下但不加 projection.required | ❌ 13 diagnostics | projection 无 required |
| 同位置但给 `projection.required` 补 `bindingView` | ✅ exit 0 | 失败原因是 required 链，不是嵌套深度 |
| nullable 中间节点 / 叶子 | ❌ `SOURCE_NOT_AVAILABLE` / `INPUT_NULLABILITY_MISMATCH` | 不得 nullable |
| 缺 required 子字段（如 qfi） | ❌ 恰好 2 条 `SOURCE_NOT_AVAILABLE` | 必须每一跳 required |
| `allOf` 包装 | ❌ `SOURCE_PATH_INVALID` | 只能用直接 `properties` |
| `requestedQosFlows[0].qfi`（string 目标） | ⚠️ **静默 exit 0**（正则不匹配 → 当成字符串字面量） | 危险陷阱，必须禁绝 |
| 类型不匹配（integer 源 → string 目标） | ❌ `INPUT_TYPE_MISMATCH` | **没有 int→string 转换** |

**因此 E-a 的视图必须 root-required、全部非 nullable、每一跳 required；不能放在 `projection` 的可选字段里；数组元素访问不可用。**

#### 7.2.3 Binding View 设计（示例，未批准）

以下字段名/类型是**设计示意**，最终由 Provider/Host/Skill 跨仓评审后冻结；但结构约束（root-required、closed、非 nullable、每跳 required）是 Compiler 决定的硬约束。

新 Schema `$id` 示例：`urn:wtlab:ca-client-tools:openamsm:codec-nas-5gsm-decode-output:v4`（新增版本；**不得修改 v3**）。下面是**节选**：只列出新增的 root `bindingView` 结构及其 required 链；其余 root 字段（protocol/status/messageType/.../qualification/diagnostics）沿用 v3，并在 v4 的 root `required` 中增加 `bindingView`。

```json
{
  "$id": "urn:wtlab:ca-client-tools:openamsm:codec-nas-5gsm-decode-output:v4",
  "type": "object",
  "additionalProperties": false,
  "required": ["protocol", "status", "messageType", "messageTypeCode", "lifecycle", "direction",
               "rawLength", "projection", "ies", "qualification", "diagnostics", "bindingView"],
  "properties": {
    "bindingView": {
      "type": "object",
      "additionalProperties": false,
      "required": ["modify", "release", "create"],
      "properties": {
        "modify": {
          "type": "object",
          "additionalProperties": false,
          "required": ["available", "flowCount", "operationCode", "qosRulesPresent",
                       "unauthorizedFiveQiPresent", "psi", "qfi",
                       "gfbrUplinkBps", "gfbrDownlinkBps", "mfbrUplinkBps", "mfbrDownlinkBps"],
          "properties": {
            "available": {"type": "boolean"},
            "flowCount": {"type": "integer", "minimum": 0},
            "operationCode": {"type": "integer", "minimum": 0, "maximum": 7},
            "qosRulesPresent": {"type": "boolean"},
            "unauthorizedFiveQiPresent": {"type": "boolean"},
            "psi": {"type": "integer", "minimum": 0, "maximum": 15},
            "qfi": {"type": "string"},
            "gfbrUplinkBps": {"type": "string"},
            "gfbrDownlinkBps": {"type": "string"},
            "mfbrUplinkBps": {"type": "string"},
            "mfbrDownlinkBps": {"type": "string"}
          }
        },
        "release": {
          "type": "object",
          "additionalProperties": false,
          "required": ["available", "psi", "pti"],
          "properties": {
            "available": {"type": "boolean"},
            "psi": {"type": "integer", "minimum": 0, "maximum": 15},
            "pti": {"type": "string"}
          }
        },
        "create": {
          "type": "object",
          "additionalProperties": false,
          "required": ["available", "psi", "pduSessionTypeCode"],
          "properties": {
            "available": {"type": "boolean"},
            "psi": {"type": "integer", "minimum": 0, "maximum": 15},
            "pduSessionTypeCode": {"type": "integer", "minimum": 0}
          }
        }
      }
    }
  }
}
```

说明（为什么这样设计）：

- **为什么 root 级而不是 projection 子对象：** v3 的 `projection` 没有 required 列表且字段按消息类型条件存在；若把视图放进去，要么改 projection 的 required 语义（污染 Raw Schema），要么被 Compiler 拒绝。root 级 `bindingView` 是“每个 decode 结果都必有一个视图对象”，语义清晰，也不改变 projection 的协议字段所有权。
- **为什么用 `available` + 哨兵值：** Compiler 要求每个路径都存在，因此不适用时不能“缺字段”，必须给一个永远存在的对象。`available=false` 明确表达“本视图不适用/不完整”；其他字段使用**域外哨兵**，即使消费者忘记检查 `available` 也不会误用。
- **为什么每个子视图（modify/release/create）都 required：** family-level Schema 用一个 Schema 服务所有消息类型；只有让三个子视图始终存在（不适用时 `available=false`），才能让任意消息的 SourcePath 都静态成立。
- **为什么字段是 decimal string：** Owner 1.6.0 的 `qfi`/`gfbr_*`/`mfbr_*`/`pti` 是 string；CA-SL 1.6.0 不能做 int→string 转换，Compiler 明确拒绝 integer 源绑定 string 目标；产品 Host 目前也没有类型绑定器。因此只有 Provider 在 binding view 里输出 canonical decimal string，Owner 参数才能被 Compile 通过并静态绑定。Raw 的 integer 仍保留在 `projection` 中，用于审计与逐值一致性测试。
- **为什么是“consumer binding view”而不是“协议事实”：** 这些字段类型（decimal string、Owner 兼容类型）确实带有消费者语义；它由 Tool 自己发布、与 Raw 同版本，属于同一 owner 的派生视图，不是第二个 owner。这个名字必须显式写明，避免把它当成中立的协议 Schema。

#### 7.2.4 可用性（availability）与哨兵域

`available` 的语义是**协议形状可用性**，不是业务资格：只有当某条消息本身是该生命周期的请求、且该视图需要的标量都完整、操作码属于协议合法集合时，才算 `available=true`。

| 子视图 | available=true 条件 | 不适用时哨兵 |
| --- | --- | --- |
| `modify` | `messageType == PDU_SESSION_MODIFICATION_REQUEST` 且 `flowCount == 1` 且 `operation ∈ {1,2,3}` 且 qfi/GFBR/MFBR 标量完整 | `available=false`；`flowCount` 填实际数量（0 或 >1）；`operationCode` 在 `flowCount==1` 时保留原始 code（可能是非法/保留值），否则 0；`psi=0`；`qfi="0"`；GFBR/MFBR 为 `"0"` |
| `release` | `messageType == PDU_SESSION_RELEASE_REQUEST` 且 header 存在 | `available=false`；`psi=0`；`pti="255"`（PTI 合法域 0..254，255 域外） |
| `create` | `messageType == PDU_SESSION_ESTABLISHMENT_REQUEST` 且 header 存在 | `available=false`；`psi=0`；`pduSessionTypeCode=0` |

注意：CREATE(1)/DELETE(2) **属于合法协议操作，`modify.available` 仍为 true**，`operationCode` 分别为 1/2；是否允许执行由 Skill Predicate 判断（op==3）。这正是“Decode 合格 ≠ 业务允许”。

#### 7.2.5 Producer Invariants（Provider 必须实现并由测试证明）

1. `bindingView` 出现在**同一次** Decode 输出的同一对象中；由同一次解码结果派生，不得二次解码、不得由 Host/Skill/Harness 重建。
2. `modify.flowCount == len(projection.requestedQosFlows)`（当消息是 Modification Request）；否则为 0。
3. `modify.available == (messageType==PDU_SESSION_MODIFICATION_REQUEST && flowCount==1 && operation∈{1,2,3} && 所有标量字段存在)`。
4. `modify.operationCode` 在 `flowCount==1` 时等于 `requestedQosFlows[0].operation`；否则为 0。
5. `qosRulesPresent == has(projection.qosRules)`；`unauthorizedFiveQiPresent == (requestedQosHasUnauthorizedFiveQi==true || 存在 fiveQiWithoutAuthorization)`。
6. `qfi/gfbrUplinkBps/gfbrDownlinkBps/mfbrUplinkBps/mfbrDownlinkBps` 是 Raw integer 的 **canonical decimal string**：`qfi` 匹配 `^([1-9]|[1-5][0-9]|6[0-3])$`，bitrate 匹配 `^[1-9][0-9]{0,12}$`；无前导零、无符号、无小数、无指数、无舍入。
7. `release.psi`/`release.pti` 来自同一次 0xD1 header；`pti` canonical decimal `0..254`（`^(0|[1-9][0-9]?|1[0-9]{2}|2[0-4][0-9]|25[0-4])$`）。
8. `create.psi` 来自 0xC1 header；`pduSessionTypeCode` 来自 projection（缺失时 0）。
9. Raw `projection`/`header`/数组**完全不截断、不改写**；binding view 是纯新增字段。
10. 不适用的子视图必须使用 §7.2.4 的哨兵，不得用合法业务值填充。
11. Schema `additionalProperties:false`；Provider 必须先用 Schema + Producer invariants 校验自己的输出（现有 `readhandlers.go` L178-191 已做 schema validate；v4 需扩展同一路径）。
12. 必须新增 conformance 测试矩阵：消息 × Flow 数（0/1/多）× 操作码（1/2/3/未知/缺失）× header 有无 × 5QI 有无；每个正例逐值断言 view↔Raw，每个负例断言 available/sentinel 与 status。

#### 7.2.6 可追溯性（同一 Decode）

- **结构追溯：** binding view 与 Raw 字段在同一个 JSON 对象/同一次 invocation 中；Host 不得重组、不得用另一个 invocation 的字段补写。
- **证据追溯：** Host observation 记录 `__invocationId`；业务证据必须同时保存同一次 decode 的 `response`、view、predicate 评估与 Owner 参数；禁止 Harness 手工组装 view。
- **测试追溯：** Provider conformance 对每个样例断言 `view.qfi == canonical(raw.qfi)`、`view.flowCount == len(raw array)`、`view.psi == raw.header.psi` 等逐字段等式。
- **Host 追溯：** 见 §7.7，Host 必须把 Schema 校验后的同一 `response` 对象原样暴露为 observation output，不得增删业务字段。

#### 7.2.7 本小节的边界

- E-a **不**解决：业务资格（由 E-c + Predicate 解决）、5QI 授权来源（§10，仍 BLOCKED）、Schema 的单源生成（平台问题，§7.8）、Host 是否实现加载/校验（§7.7，另立实现 Issue）。
- E-a **不**修改 CA-SL 1.6.0 / Compiler `/2` / Owner 1.6.0 / Provider v3。它要求 Provider 发布**新版本** Schema + Package。
- E-a 的字段名/类型/sentinel 值均为**未批准设计示例**。

### 7.3 E-c（Scalar Predicate Arguments）——保留为推荐方向

#### 7.3.1 为什么是 scalar arguments

第一轮谓词把整个 `decoded` 对象作为参数，CEL 体里做字段访问。问题是：Compiler 不解析/不类型检查 CEL 体，所以“字段存在/类型安全”完全靠人工；并且可选字段/数组元素在 CEL 体里无法静态证明。E-c 改为：**Predicate 的参数全部是 primitive scalar（string/integer/boolean），每个实参是 `<node>.observation.output.<required 静态路径>` 或 `inputs.*`**。Compiler 的 `validatePredicateStage`（`arguments.go` L216-269）会对每个实参做 required 链、类型、可空性校验（本轮实测：scalar 参数 + binding view SourcePath 的 `check/build/verify` 全部 exit 0）。

#### 7.3.2 Modify 谓词重写（设计示例，未批准）

```yaml
  pdu.modify.n1_request_admitted:
    parameters:
      - protocol: string
      - status: string
      - messageType: string
      - lifecycle: string
      - direction: string
      - qualified: boolean
      - available: boolean
      - flowCount: integer
      - operationCode: integer
      - qosRulesPresent: boolean
      - unauthorizedFiveQiPresent: boolean
      - psi: integer
      - pduSessionId: integer
      - qfi: string
      - gfbrUl: string
      - gfbrDl: string
      - mfbrUl: string
      - mfbrDl: string
    evaluator:
      type: cel
      expression: >-
        protocol == "NAS_5GSM" &&
        status == "SUCCESS" &&
        messageType == "PDU_SESSION_MODIFICATION_REQUEST" &&
        lifecycle == "MODIFY" &&
        direction == "UE_TO_NETWORK" &&
        qualified == true &&
        available == true &&
        flowCount == 1 &&
        operationCode == 3 &&
        qosRulesPresent == false &&
        unauthorizedFiveQiPresent == false &&
        psi == pduSessionId &&
        size(qfi) > 0 && size(gfbrUl) > 0 && size(gfbrDl) > 0 &&
        size(mfbrUl) > 0 && size(mfbrDl) > 0
```

对应 Procedure postcondition 实参（全部为 required 静态路径）：

补充：`decode_n1.observation.output.qualification.qualified` 的 required 链在 v3/v4 中均成立（root required 包含 `qualification`，`qualification.required` 包含 `qualified`），因此它不是可选字段访问。

```yaml
        - predicate: pdu.modify.n1_request_admitted
          arguments:
            - decode_n1.observation.output.protocol
            - decode_n1.observation.output.status
            - decode_n1.observation.output.messageType
            - decode_n1.observation.output.lifecycle
            - decode_n1.observation.output.direction
            - decode_n1.observation.output.qualification.qualified
            - decode_n1.observation.output.bindingView.modify.available
            - decode_n1.observation.output.bindingView.modify.flowCount
            - decode_n1.observation.output.bindingView.modify.operationCode
            - decode_n1.observation.output.bindingView.modify.qosRulesPresent
            - decode_n1.observation.output.bindingView.modify.unauthorizedFiveQiPresent
            - decode_n1.observation.output.bindingView.modify.psi
            - inputs.pduSessionId
            - decode_n1.observation.output.bindingView.modify.qfi
            - decode_n1.observation.output.bindingView.modify.gfbrUplinkBps
            - decode_n1.observation.output.bindingView.modify.gfbrDownlinkBps
            - decode_n1.observation.output.bindingView.modify.mfbrUplinkBps
            - decode_n1.observation.output.bindingView.modify.mfbrDownlinkBps
```

Release 谓词同理：参数 `protocol/status/messageType/lifecycle/direction/qualified/available/psi/pti/pduSessionId`；表达式检查 `PDU_SESSION_RELEASE_REQUEST`、`RELEASE`、`UE_TO_NETWORK`、`qualified == true`、`available == true`、`psi == pduSessionId`、`size(pti) > 0`。实参来自 root scalars + `bindingView.release.{available,psi,pti}` + `inputs.pduSessionId`。

Create 谓词同理：参数 `protocol/status/messageType/lifecycle/direction/qualified/available/psi/pduSessionId/pduSessionTypeCode`；表达式要求 `PDU_SESSION_ESTABLISHMENT_REQUEST`、`CREATE`、`UE_TO_NETWORK`、`qualified`、`available`、`psi == pduSessionId`、`pduSessionTypeCode == 1`。

#### 7.3.3 这样设计解决了什么

- **类型安全：** Compiler 会验证每个实参的 required 链和类型；类型不匹配在编译期报 `PREDICATE_TYPE_MISMATCH`/`INPUT_TYPE_MISMATCH`，而不是运行期猜。
- **可读/可审：** CEL 体只使用参数名，没有可选字段访问、没有数组索引、没有转换，符合 CA-SL 1.6.0 CEL Profile。
- **可替换来源：** 未来若 binding view 字段改名/类型变化，Compiler 会直接报错；不会静默错绑。
- **单一执行点：** 业务规则集中在 Predicate；Host 只是执行器。

#### 7.3.4 尚未闭合的部分（必须诚实标注）

- **Compiler 只做参数/路径类型检查，不检查 CEL 体语义。** 因此 `operationCode == 3` 这个语义守卫的“静态可证”仍不成立；需要 #222 或未来 Compiler 版本提供 predicate expression 的 parse/typecheck/compile。本设计只能保证“表达式语法在 1.6.0 Profile 内、实参类型正确”，不能保证 Compiler 已经证明它。
- **产品 Host 执行路径依赖 #222。** 当前 `PredicateEvaluator` 只有 Port；没有产品 CEL 实现。E-c 的 AC 状态因此是：**编译期 DONE（本轮实测），运行期 BLOCKED（#222）**。
- **产品 Host 目前不剥离 Provider 信封。** 在 §7.7 的 Host 投影实现之前，`<node>.observation.output.bindingView...` 在产品 observation 中并不存在（当前 observation 是 `{httpStatus, response}`）。因此 E-c 的运行期还依赖 Host Output Schema Validation/投影这一独立实现项。

#### 7.3.5 Host 执行路径（设计契约，实现归 #222 + Host 输出投影 Issue）

Host 必须且只能按以下顺序执行：

1. **READ observation：** Provider 返回 `result={httpStatus,response}` → Host 校验 Schema（§7.7）→ 把校验后的 `response` 作为该 observation 的 output。
2. **Predicate stage：** 按编译产物的 `predicateSpecs` 解析实参表达式（observation output 的静态路径、`inputs.*`）→ 得到 scalar 值 → 执行 CEL → 返回 `PASS/FAIL/UNKNOWN`。
3. **路由：** 只有 PASS 才沿 Procedure route 进入下一个 node；FAIL/UNKNOWN 立即进入失败终态，**在 mutation node 之前停止**（`procedure.py` L1504-1545；`host_ingress.py` L2514-2549）。
4. **Mutation：** 只有 operation node 才走 `MutationGateway.dispatch_mutation`；Runner 不允许 fallback 到普通 Action dispatch（`procedure.py` L1359-1376）。`MutationGateway` 自身不检查 predicate（本轮核实：`mutation_gateway.py` 无 predicate 引用），它只保证 identity/effect/scope/journal-before-dispatch。因此 **“Owner mutation 数为 0” 的保证来自 Procedure 路由 + Runner 顺序，而不是 Gateway**；验收必须同时记录 predicate 结果与 Owner 调用记录。
5. **禁止：** Host 不得为 E-c 发明自己的业务字段/转换；不得把 UNKNOWN 当 PASS；不得在 Predicate 未执行时默认 PASS。

### 7.4 E-b（Host `requireQualified` admission）——本轮不批准直接引入

第一轮复核曾提出 E-b：Provider 增加协议级 expectation profile（如 `SINGLE_QOS_FLOW_MODIFY`），不匹配返回 `NOT_QUALIFIED`；Tool manifest 声明 `requireQualified:true`，Host 在暴露 observation 前强制 `qualified==true`。本轮独立整合复核的结论是：**不批准直接引入**。理由：

1. **它把业务资格重新塞回 Provider/Host。** `SINGLE_QOS_FLOW_MODIFY` 是某个消费者（当前 Modify Skill）的业务语义，不是协议事实；Provider 不应知道“当前 Skill 只支持 MODIFY”。一旦加入，Provider 要随 Skill 能力变化而改，形成第二个业务资格权威。
2. **它不能替代 Predicate。** 即使 Host 强制 `qualified==true`，仍需 Predicate 判断 operation==3、单 Flow、qosRules、未授权 5QI、PSI/SBI 相等、授权 5QI 存在等；#222 依赖不会消失，反而多了一套 admission 路径与失败语义。
3. **它无法在冻结 `/2` 里表达。** `/2` callable export 没有 `requireQualified`/expectation 字段；只能放到 Host-facing runtime binding（非冻结），需要新 Provider contract + 新 Host 行为 + 新测试，跨仓面比 E-a/E-c 更大。
4. **它掩盖“Predicate 未执行”。** Host 若以“已 qualified”代替“已执行 Predicate”，会让 Stage-M 这类没有产品 CEL 的运行看起来像通过了业务检查，违背 fail-closed 与分阶段证明原则。
5. **它把“解码合法”和“业务允许”混为一谈。** CREATE/DELETE 是合法 Decode；Provider 若按消费者 expectation 把它们标成 `NOT_QUALIFIED`，又会污染协议资格语义，回到 §7.1 要避免的问题。
6. **它不能解决 5QI 授权、Host 输出校验、PTI/PSI 绑定等 #223 的真实缺口。**

**结论：** E-b 不作为本轮/本 Issue 的设计方向。若未来要引入，只能重新定义为**纯协议形状校验**（不含消费者业务语义），并另立架构评审/Issue；且即便如此也不能替代 Predicate。**#223 不采用 E-b。**

### 7.5 操作码门禁（operation code gate）

#### 7.5.1 三种操作的语义与当前 Skill 能力

| Code | 语义 | 协议合法性 | 当前 Modify Skill | 期望结果 |
| --- | --- | --- | --- | --- |
| 1 | CREATE（新建 QoS Flow） | 合法 NAS Decode 结果，Provider 必须 SUCCESS | 未实现 | 拒绝（Predicate：operationCode == 3 失败），Owner mutation = 0 |
| 2 | DELETE（删除 QoS Flow） | 合法 NAS Decode 结果，Provider 必须 SUCCESS | 未实现 | 拒绝，Owner mutation = 0 |
| 3 | MODIFY（修改 QoS） | 合法 | 允许（仅单 Flow） | 允许进入后续业务检查（5QI 授权、PSI 等） |
| 缺失 | required 的 operation 字段不存在 | 协议不完整 | 不能执行 | 拒绝，Owner mutation = 0 |
| 未知/保留（0、4-7） | 3GPP 未定义值 | 协议语义不合法 | 不能执行 | 拒绝，Owner mutation = 0 |

#### 7.5.2 分层拒绝设计（不只写规则，给出真实执行点）

| 场景 | Provider Decode | Skill Predicate | Host 执行 | Owner |
| --- | --- | --- | --- | --- |
| operation=1 | `SUCCESS`、`qualified=true`；`available=true`、`operationCode=1` | `operationCode == 3` ⇒ FAIL（路由 FAILED） | 在 mutation node 前终止；记录 predicate FAIL、Owner 调用数 0 | 不被调用 |
| operation=2 | 同上，`operationCode=2` | FAIL | 同上 | 不被调用 |
| operation=3 且单 Flow | `SUCCESS`；`available=true`、`flowCount=1`、`operationCode=3` | 通过该谓词，进入后续业务检查 | 继续后续 node | 可能被调用（取决于 5QI 等） |
| operation 缺失 | 不崩溃：`status=NOT_QUALIFIED`，诊断 `QOS_FLOW_OPERATION_MISSING`；`available=false`、`operationCode=0` | 即使 decode 被处理，`available == true` 也失败 | observation 失败/谓词失败，均 fail-closed | 不被调用 |
| operation 未知/保留 | `status=NOT_QUALIFIED`，诊断 `QOS_FLOW_OPERATION_UNKNOWN`，Raw operation 保留；`available=false` | FAIL | fail-closed | 不被调用 |
| 多 Flow | `SUCCESS`（协议合法）；`available=false`、`flowCount>1`、`operationCode=0` | `flowCount == 1`/`available == true` ⇒ FAIL | fail-closed | 不被调用 |
| Flow 数 0 | `SUCCESS` 或 `NOT_QUALIFIED`（按消息 profile）；`flowCount=0`、`available=false` | FAIL | fail-closed | 不被调用 |

**设计决定：** 缺失/未知操作码由 Provider 做**协议资格**判定（`NOT_QUALIFIED` + 稳定诊断），因为 required 语义字段缺失/保留值属于协议不完整；CREATE/DELETE 属于**合法协议**，必须 `SUCCESS`，由 Predicate 做业务拒绝。两者都不得让 Owner mutation 发生。

**必须说清的一个陷阱：** Provider 返回 `status=NOT_QUALIFIED` 仍然是**成功的 READ observation**（HTTP 200），产品 Host 不会因为输出里的 `status` 字段自动拒绝。因此“缺失/未知操作码”的 fail-closed 仍然依赖 Predicate 的 `status == "SUCCESS"` / `available == true` 检查；在产品 Predicate 执行（#222）完成前，不能声称它已经 fail-closed。只有 Provider 返回 Fault/transport error（invocation 失败）时，Host 才会在 observation 层直接失败。这也是本设计拒绝 E-b（Host 强制 qualified）的原因之一：它会把“协议资格”和“业务执行”混为同一层。

#### 7.5.3 当前验收状态的诚实结论

- 谓词表达式与实参/类型：**编译期 DONE**（本轮 Compiler 实测）。
- Provider 新版本对缺失/未知码的行为：**设计 DONE，实现 NOT_RUN**（Provider 当前输出路径不检查 operation ∈ {1,2,3}；schema 无 enum/bounds）。
- 产品 Host 实际执行谓词：**BLOCKED（#222）**。
- 负例 Owner mutation 数为 0 的产品级证明：**NOT_RUN**（当前没有任何负例 E2E；Stage-M modify 只有正例，release 证据甚至没有 predicate 记录）。

### 7.6 Owner 参数绑定与类型转换责任

#### 7.6.1 数据来源矩阵（目标设计；NOT_APPROVED）

| 业务参数 | 权威来源 | Raw 字段/类型 | Binding View 字段/类型 | Owner 参数/类型 | 转换责任 | 当前状态 |
| --- | --- | --- | --- | --- | --- | --- |
| Modify PSI | 同一次 0xC9 Decode header | `header.pduSessionIdentity` int | `modify.psi` int | `psi` int 1..15 | 无 | 设计 DONE；实现 NOT_RUN |
| Modify QFI | 同一次 Decode `requestedQosFlows[0]` | `qfi` int | `modify.qfi` string canonical | `qfi` string | **Provider（Tool）** | 设计 DONE；实现 NOT_RUN |
| Modify GFBR UL/DL、MFBR UL/DL | 同一次 Decode | integer bps | string canonical | string | **Provider（Tool）** | 设计 DONE；实现 NOT_RUN |
| Modify 操作码 | 同一次 Decode | `operation` int | `modify.operationCode` int | 无 Owner 参数（仅谓词） | 无 | 设计 DONE；执行 BLOCKED #222 |
| Modify Flow 数 / qosRules / 未授权 5QI 事实 | 同一次 Decode | array/boolean | `flowCount` int、`qosRulesPresent` bool、`unauthorizedFiveQiPresent` bool | 无（仅谓词） | 无 | 设计 DONE；执行 BLOCKED #222 |
| Modify 5QI | **独立授权来源**（不是 Decode） | — | 未来 authorized-QoS view 的 canonical string（BLOCKED） | `five_qi` string required | **授权来源 Tool** | **BLOCKED（§10）** |
| Release PSI | 同一次 0xD1 header | int | `release.psi` int | `psi` int | 无 | 设计 DONE；实现 NOT_RUN |
| Release PTI | 同一次 0xD1 header | int | `release.pti` string canonical | `pti` string | **Provider（Tool）** | 设计 DONE；实现 NOT_RUN |
| Create PSI | 同一次 0xC1 header | int | `create.psi` int | `psi` int 1..15 | 无 | 设计 DONE；实现 NOT_RUN |
| Create PDU Session Type | 同一次 0xC1 projection | int | `create.pduSessionTypeCode` int | **Owner 1.6.0 无此参数** | 无（gate-only） | 设计 DONE；实现 NOT_RUN |
| Create DNN/S-NSSAI | SBI `SmContextCreateData` | — | — | `dnn`/`sNssai` | 无 | 保持 SBI 来源，不是缺陷 |
| SUPI / trigger / entryKind | Context/SBI | — | — | 各 Owner 参数 | 无 | 已有 |
| `qos_flows_delta` | Skill 常量 | — | — | const `"1"` | 无 | 已有（“有 delta”标记，不是 3GPP 操作码） |

#### 7.6.2 转换责任的正式建议（未批准）

**建议：由 Tool（Provider binding view）负责 integer → canonical decimal string 的转换。**

理由：

1. CA-SL 1.6.0 没有 int↔string 转换；Compiler 明确拒绝 integer SourcePath 绑定 string 参数（本轮实测 `INPUT_TYPE_MISMATCH`）。Skill 无法自己转换。
2. 正式 Host `argument_binder` 虽存在（`procedure.py` L1346-1358），但产品 `AgentHost` 未注入；即使注入，Compiler 仍按 **Skill 声明的类型** 做静态校验，Host 运行期转换对静态类型系统不可见，不能算“类型安全绑定”。此外产品 Host 目前没有 Owner input Schema 校验（`provider_bindings.py` L240-255 只检查 `$ref` 存在），在 Host 加转换会引入新的隐性权威。
3. Owner 新版本 typed contract 需要新 tag + 22 callable 回归，且不能修改 1.6.0；成本高，不是本轮选项。
4. Provider 是 NAS 线格式的权威，最清楚 int→decimal 的精确形式；Provider 已有 typed MAS client 的 canonical pattern 校验（CT59 `internal/openamsm/smf/mas/bindings.go` L60-121：qfi、gfbr/mfbr、five_qi 的精确正则，以及 gbr ≤ mbr 检查）。由 Provider 在一次转换中同时保证 binding view 与 Owner 参数一致，最可控。
5. **禁止：** 不得在 Harness 里用 `str(pti)`/`_same_decimal()` 冒充产品绑定；不得用 float/Double 中转；不得有舍入。

**精度与规范表示要求：**
- 只用整数十进制格式化（`strconv.FormatUint`/等价），不做浮点。
- qfi `^([1-9]|[1-5][0-9]|6[0-3])$`；GFBR/MFBR `^[1-9][0-9]{0,12}$`；PTI `^(0|[1-9][0-9]?|1[0-9]{2}|2[0-4][0-9]|25[0-4])$`；5QI `^([1-9]|...|25[0-5])$`（未来授权来源）。
- **Owner C 端接受前导零**（本轮核实 `patches/openamsm/0006-owner-qos-delta.patch` `qos_delta_parse_u64` 不看前导零），所以 canonical 形式必须由 Provider 侧保证并在 Provider conformance 中测试；不能指望 Owner 拒绝 `"0200"`。
- Owner 1.6.0 的 input Schema 本身只有 minLength/maxLength（publisher 因 G.4 不支持 pattern 而有意不输出 pattern），因此 Schema 校验不足以拦非规范值；Provider typed client 的 pattern 是当前唯一产品级防线，必须保留并扩展到 binding view 输出。

### 7.7 Host Output Schema Validation（数据完整性，不是业务授权）

#### 7.7.1 当前事实（本轮核实，必须写进设计而不是“Host 应该校验”）

- Host 只在 catalog descriptor 提供 `responseSchema` 时校验输出（`provider_v2.py` L1119、L1161-1197、L1563-1571，payload 为 `result["response"]`）。
- 真实 Provider 的 `describeBinding()`（CT59 `internal/provider/protocol.go` L839-895）**永远不下发 `responseSchema`**；NAS decode binding 也没有 `response.schemaRef`。
- ⇒ **NAS decode READ 当前没有任何 Host 侧输出 Schema 校验**。唯一的输出校验是 Provider 自己的 `readhandlers.go` L178-191（`codecProviderResult` 用嵌入 schema 校验后返回）。
- Host 不加载已安装 Interface Package、`provider.yaml`、`interfaceSnapshotDigest`；不校验 `backendCatalogDigest`/`buildDigest`（`provider_v2.py` L907-921 只比较 providerId/providerVersion/catalogVersion 字符串）。
- **transport envelope：** Provider 线缆是 `{httpStatus, response}`；产品 Host 原样暴露整个信封，不剥离；剥离只在 harness。

#### 7.7.2 目标设计（可实施的加载/校验路径）

这是 Host 产品工作，**不在 #223 实施**；#223 只固定契约与验收要求。建议另立 Host Issue（owner：ca-agent-next），按以下路径实现：

1. **安装/注册时加载 Runtime Binding（非冻结、Host-facing）：** 从已安装 Provider 包读取 `provider.yaml`（`ca.tool-provider-runtime-binding/v1` 或后续正式版本）：`providerId/providerVersion`、`interfacePackagePath`、`interfaceSnapshotDigest`、`runtimeBindingsDigest`、`bindings[]`。
2. **加载 Interface Package（冻结 `/2` 形状，只读）：** 从 `interfacePackagePath`（目录或独立 ZIP）读取 `package.json` 与 `files[]`；不要求 manifest 里有 digest（`/2` 明确没有）；用 release 提供的 `SHA256SUMS`/Release Manifest 固定文件级 digest；Host 按与生成器一致的算法计算 interface snapshot digest，与 `interfaceSnapshotDigest` 比对，不一致 fail-closed。
3. **解析 Output Schema：** 对每个 callable，用它的 `outputSchemaRef` 在 package 的 `schema` exports 中解析 `$id` → 文件路径；校验文件在 `files[]` 内且路径不逃逸；读取字节、计算 SHA-256（Host 安装记录保存）；解析 JSON Schema；缓存键 `($id, sha256)`。
4. **校验实际 Provider 返回：** invoke 成功后取 `frame.result`；要求 `httpStatus == 200` 且无 `problem`；取 `payload = result["response"]`（NAS decode 没有 `observation` 包装；MAS typed 路径按 `response.observation` 处理，二者在 Callable 契约中声明）；用缓存 Schema 的 `Draft202012Validator` 校验 `payload`；失败 → `REMOTE_RESPONSE_INVALID`，丢弃输出，Owner mutation 0。
5. **版本/绑定一致性：** 校验 schema `$id` 与 runtime binding 中声明的 `outputSchemaRef` 一致；校验 package version/schema 版本与 Host 安装记录一致；**禁止**在 package schema 存在时回退到 catalog `responseSchema`；若 catalog 也带 `responseSchema`，必须在注册时与 package schema 字节恒等，否则拒绝注册。
6. **暴露给 Skill 的观察：** 只暴露校验后的 `payload`（Tool Output 对象）；Host 元数据只允许 `__*` 保留键（现有 `procedure.py` L519-539 的行为保留），不得增删/重命名业务字段。
7. **失败矩阵（必须逐项测试）：** Schema 缺失 → `PROVIDER_OUTPUT_SCHEMA_MISSING`；schema `$id`/版本不匹配 → `PROVIDER_OUTPUT_SCHEMA_MISMATCH`；interface digest 不匹配 → `PROVIDER_PACKAGE_DIGEST_MISMATCH`；payload 类型/required 错误 → `REMOTE_RESPONSE_INVALID`；transport 错误 → 既有 error 码。所有拒绝在 Owner mutation 前。

#### 7.7.3 与业务授权的关系

Host 输出校验只回答“字节是否符合 Tool 发布的 Output Schema”。它**不**回答：
- operation 是否等于 3（Predicate）；
- 单 Flow（binding view + Predicate）；
- 5QI 是否已授权（授权来源 + Predicate）；
- PSI 是否与 SBI 一致（Predicate）。

即使 Schema 校验通过，Predicate 仍必须执行；即使 Schema 校验失败，也必须 fail-closed。两者不可互相替代。

### 7.8 Package / Registry / Release / Lock 的职责分离

第一轮把“Tool Package 是唯一交付单元”写成模糊概念，本轮拆成四个不同视图，**不得混成一个**：

| 视图 | 内容 | 消费者 | 身份/完整性 | 冻结性 |
| --- | --- | --- | --- | --- |
| **Interface Package** | Compiler `/2` 包：`package.json`、schema exports、callable exports、`files[]` | Compiler / Skill Studio | `(packageId, version, publisher, languageTarget)` + 文件字节；**manifest 无 digest** | **冻结形状**（不得加 digest/checksum） |
| **Runtime Package** | Host 执行 Provider 所需：binary/launch argv、`provider.yaml` runtime binding、interface package 路径、`interfaceSnapshotDigest`、`runtimeBindingsDigest`、`bindings[]` | Host | 文件级 SHA-256、snapshot digest、binary identity | Host-facing 契约，可新版本化（不是 `/2`） |
| **Release Package** | 正式交付资产：tag、平台 archive、独立 Interface ZIP、`SHA256SUMS`、**Release Manifest**（新增元数据：binary digest、interface 文件 hash、runtime binding digest、schema `$id`/版本、codec profile 版本、provenance） | 人/CI/审计/安装器 | tag + manifest + SHA-256 | 非冻结新增元数据 |
| **Dependency Lock** | 消费者侧安装记录：精确 package version、release manifest digest、文件 hash、schema identity | Studio/Host 安装记录 | 可复现同一 snapshot | 消费者数据，不是发布物 |

约束：
- Compiler `/2` manifest 保持冻结：**不加 digest/checksum/signature**；`/2` 的不可变性由“Publisher 的精确 package identity + 调用方提供的 snapshot 字节”保证（CT59 `contracts/interface-package-2.schema.json` L5、L7-17；`internal/interfacepkg/generate.go` L434-460）。
- Registry：**不建设新 Registry 服务或 Marketplace**。若现有发现/索引/版本解析能力可复用（如 Studio 的 catalog acquisition、Demo registry），只允许做索引：`(packageId, version, publisher, languageTarget, releaseManifestDigest, assetLocation)`；Registry 不拥有/不修改/不补写 Schema，不静默切 latest，不在依赖缺失时从网络拉另一版本。当前 Studio 完整 Interface ZIP 导入/Host 侧包加载都**未实现**（CT59 `docs/tool-provider-release-package-vnext.md` L64、L192），这属于独立平台 Issue，不是 #223 的 AC。
- Schema 单源/生成器：v3 NAS Schema 目前是手写 JSON + `go:embed` + 逐字节导出，没有生成器；`Projection` 是 `map[string]any`，Go profile 表与 schema prose 两份定义并存。**#223 不解决该平台问题**，在设计中明确要求 Provider 下一版本必须给出“单一源 → Schema 生成/导出 + conformance + CI stale check”，但作为独立 Provider 设计门，不计入 #223 的“已解决”。

### 7.9 Artifact Store v2 的 Hash 语义修正

- **冻结事实：** `ca-host.artifact-store/v2` 是 **no-hash** 契约：随机 opaque `artifactRef`；**不计算、不传输、不校验 SHA-256/checksum/digest**；带 digest header 的 POST 会被 fail-closed 拒绝（`Agent.md` L85；`artifacts/__init__.py` L1-19、L259-261、L1260-1270；Provider 侧 `artifactchannel.go` L47-48、L302-303）。
- **修正表述：** 原始 N1/N2 字节由 Host Artifact Store 以 **opaque artifactRef** 保留，并与 Run/Invocation/Direction/Slot 关联；**不是**“以摘要关联”。不得声称 v2 传输或验证 SHA-256。
- **Hash 证据（可选，Host 独立计算）：** 若 release/审计需要内容证据，Host 可以在 Store 之外独立计算 SHA-256，作为 **Host evidence/provenance sidecar** 保存，并与 `(artifactRef, runId, invocationId, slot)` 关联；该 digest 是 Host 证据，不是 Store identity；外部可复算，但不得写回 v2 契约或要求 Store 校验。
- **Raw 与 typed projection 的区分：** Tool Output 是 closed typed projection；`ies` 只保留 `name/status/projected` 证据，不保留未投影 IE 的原始值；原始字节只在 Artifact Store。设计中不得再写“Raw Decode 完整保留在 Tool Output 中”这种过度声明。

### 7.10 职责边界图

```mermaid
flowchart LR
    subgraph Provider["ca-client-tools（Decode Tool owner）"]
      P1["NAS Codec<br/>协议解码 + 协议资格"]
      P2["Output Schema v4<br/>Raw projection + required bindingView"]
      P3["Producer invariants/conformance<br/>view↔Raw 逐值一致"]
      P4["Release/Runtime Package<br/>binary + interface + provider.yaml + hashes"]
    end

    subgraph Compiler["ca-skill-compiler /2（冻结形状）"]
      C1["解析 Interface Package<br/>schema exports + callable exports"]
      C2["SourcePath 静态校验<br/>required 链 + 类型"]
    end

    subgraph Skill["ca-skills（Author）"]
      S1["Scalar Predicate Arguments<br/>业务条件 only"]
      S2["Procedure 参数 SourcePath<br/>decode observation bindingView"]
    end

    subgraph Host["ca-agent-next Host（执行者）"]
      H1["加载 Runtime Package / Interface Package<br/>校验 snapshot/schema identity"]
      H2["Provider READ 输出 Schema 校验<br/>剥 transport envelope"]
      H3["PredicateEvaluator 产品执行<br/>(#222)"]
      H4["Procedure 路由 + MutationGateway<br/>PASS 后才 mutation"]
    end

    subgraph Owner["env-openamsm Owner MAS 1.6.0（冻结发布）"]
      O1["业务变更 + receipt/commit proof"]
    end

    P1 --> P2 --> P4
    P2 --> C1 --> C2
    C2 --> S1
    C2 --> S2
    P4 --> H1
    H1 --> H2
    H2 --> H3
    S1 --> H3
    S2 --> H4
    H3 --> H4
    H4 --> O1
```

文字版边界：
- **Provider** 只发布协议事实与派生视图，不发布“业务允许”。
- **Compiler** 只做静态契约检查，不执行谓词。
- **Skill** 只写业务条件与参数绑定，不解析 NAS、不做转换。
- **Host** 只执行契约、校验数据完整性、路由 mutation，不定义业务资格。
- **Owner** 只执行已批准的变更并给回执，不解析 NAS。

### 7.11 失败关闭矩阵（跨层）

| 场景 | Provider | Compiler | Skill Predicate | Host | Owner mutation |
| --- | --- | --- | --- | --- | --- |
| binding view 缺失/可选/非 required | Schema 校验失败（Provider 自校验） | `SOURCE_NOT_AVAILABLE` / `PREDICATE_TYPE_MISMATCH` | 不执行（编译失败） | 不启动 | 0 |
| binding view 类型错误 | Schema 校验失败 | 编译失败 | 不执行 | 不启动 | 0 |
| 数组元素路径 `requestedQosFlows[0]` | 不适用 | **静默变字符串字面量（危险）**；integer 目标报 `INPUT_TYPE_MISMATCH` | 可能错绑 | 取决于 | 可能非 0（**必须禁止**） |
| operation=1/2 | SUCCESS（合法） | 通过 | FAIL（op==3） | 路由 FAILED | 0 |
| operation 缺失/未知 | `NOT_QUALIFIED` + 诊断 | 通过（若 view required） | FAIL（available） | fail-closed | 0 |
| 多 Flow/0 Flow | SUCCESS/NOT_QUALIFIED；available=false | 通过 | FAIL（count/available） | fail-closed | 0 |
| QFI/GFBR/MFBR decode 值与 Owner 参数不一致 | Producer invariant 测试失败 | 不适用（单一来源） | 不适用 | 不适用 | 0（发布前拦截） |
| PTI 与 inputs.pti 不一致 | — | `inputs.pti` 已删除；请求 schema 拒绝未知字段 | — | 不适用 | 0 |
| PSI 与 SBI 不一致 | — | 通过 | FAIL（psi==pduSessionId） | fail-closed | 0 |
| 5QI 未授权/来源不可用 | 不产生授权 5QI | 通过 | FAIL（授权 view unavailable/false） | fail-closed | 0 |
| Schema 缺失/版本不匹配 | Provider 自校验仍通过 | 可能通过旧 schema | — | `PROVIDER_OUTPUT_SCHEMA_MISSING/MISMATCH`，fail-closed | 0 |
| 数值非规范/溢出 | Provider conformance/typed client 拒绝（设计） | 不适用 | 不适用 | 校验失败 | 0 |
| Predicate UNKNOWN/未执行 | — | — | UNKNOWN | `FAILED`，never PASS | 0 |

上表的“0”是**设计保证**；产品级证据状态见 §9.2。

### 7.12 其他备选方案与不选理由（完整方案比较）

第一轮复核曾列出 A–F 多个方向；为避免“只留一个方案、丢失比较”，这里保留完整取舍。所有方案都不得修改冻结契约（CA-SL 1.6.0 / Compiler `/2` / Owner 1.6.0 / Provider v3 / Artifact Store v2）。

| 方案 | 做法 | 优点 | 不选/不批准的理由 | 状态 |
| --- | --- | --- | --- | --- |
| **A0. 可选 normalized view**（第一版 §7.4） | 在同一 family Schema 中加可选派生字段 | 改动小 | Compiler required 链直接拒绝；可选字段无法作为 SourcePath（第一轮 P0-1） | **已废弃** |
| **E-a + E-c**（本轮推荐） | root-required bindingView + scalar predicate args | 编译期类型安全；不改冻结契约；Raw 保留；可验收 | 需要 Provider 新版本 + conformance；运行期依赖 #222 与 Host 投影 | **推荐 / NOT_APPROVED** |
| **E-b. Host `requireQualified` admission** | Provider per-consumer expectation + Host 强制 qualified | 可让部分 gate 不依赖 CEL | 把业务资格塞回 Provider/Host；不能替代 Predicate；`/2` 无字段；掩盖 Predicate 未执行；解决不了 5QI/Host 校验 | **不批准直接引入** |
| **B′. Host binding adapter（Host 侧序列化/转换）** | Provider 输出 Raw typed；Host 按正式 mapping 把 int 转 decimal string 再调 Owner | 不要求 Provider 加消费者字段 | Compiler 仍按 Skill 声明类型静态检查，Host 运行期转换对静态类型不可见；产品 Host 无 binder 注入、无 Owner input-schema 校验；容易退化为 harness helper | **不作为主方案**；仅未来 Tool 无法提供 canonical 值时评估 |
| **C′. Owner 新版本 typed contract** | Owner 新 tag 接受 integer/显式枚举 | Owner 参数更贴近协议类型 | 不能改 1.6.0；需要新 tag + 22 callable 回归；单独不解决数组访问/操作码 gate/产品 CEL | **未来组合项，不充分** |
| **D′. 版本化 CA-SL / Compiler 能力** | 新语言版本支持数组索引、转换、谓词编译执行 | 根因方案，通用 | 需要新语言/Compiler/Host/Publisher 与全部 Skill 迁移；不能在 1.6.0 或 `/2` 内做 | **长期路线，另立设计门** |
| **F′. per-message callable / output schema** | 每个 NAS 消息类型一个 callable/Schema，字段全 required | 类型最干净，无需 sentinel | 需要修订 #197 中央设计（family-level codec）；不是 #223 能私自改；Provider catalog/interface 重构面大 | **不在本轮** |
| **G′. 平台化 Tool Contract Package/Import** | Release Manifest、Registry 索引、Studio ZIP 导入、单一源生成器 | 长期可复用 | 属平台工作，不是 Decode→Owner 字段契约；目标仓库无现成 Registry/loader；不应塞进 #223 AC | **独立平台 Issue** |

**为什么最终选 E-a + E-c：** 在“不改冻结契约”的前提下，它是唯一能同时做到（1）Compiler 静态可证字段存在/类型、（2）Owner 参数直接来自同一次 Decode、（3）operation 等业务条件由 Predicate 表达、（4）Raw 不丢失的方案。E-b 被否不是因为它技术上做不到 admission，而是因为它把业务资格放到了错误的层；B′/C′/D′/F′ 各有不可接受的成本或不可行点；G′ 属于平台，不是本 Issue。

---

## 8. 目标字段来源矩阵（现行设计，NOT_APPROVED）

> 本矩阵是 §1 历史矩阵的修订目标。字段名/类型为设计示例；结构约束（required 链、非 nullable、canonical decimal、`available`）是 Compiler/CA-SL 约束的结果。

| 字段 | 权威来源（唯一） | Raw 载体 | Binding View（required scalar） | Owner 参数 | 转换责任 | 设计状态 | 实现状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PSI（三腿） | 同一次 NAS header | `header.pduSessionIdentity` int | `create.psi` / `modify.psi` / `release.psi` int | `psi` int | 无 | DONE | NOT_RUN |
| PTI（Release） | 同一次 0xD1 header | `header.procedureTransactionIdentity` int | `release.pti` string canonical | `pti` string | Provider | DONE | NOT_RUN |
| 操作码（Modify） | 同一次 0xC9 | `requestedQosFlows[0].operation` int | `modify.operationCode` int | 无（谓词） | 无 | DONE | 执行 BLOCKED #222 |
| Flow 数 | 同一次 0xC9 | array length | `modify.flowCount` int | 无（谓词） | 无 | DONE | 执行 BLOCKED #222 |
| qosRules 存在性 | 同一次 0xC9 | `projection.qosRules` 存在性 | `modify.qosRulesPresent` bool | 无（谓词） | 无 | DONE | 执行 BLOCKED #222 |
| 未授权 5QI 事实 | 同一次 0xC9 | `requestedQosHasUnauthorizedFiveQi` / `fiveQiWithoutAuthorization` | `modify.unauthorizedFiveQiPresent` bool | 无（谓词） | 无 | DONE | 执行 BLOCKED #222 |
| QFI | 同一次 0xC9 `requestedQosFlows[0]` | `qfi` int | `modify.qfi` string | `qfi` string | Provider | DONE | NOT_RUN |
| GFBR UL/DL | 同一次 0xC9 | int bps | string canonical | string | Provider | DONE | NOT_RUN |
| MFBR UL/DL | 同一次 0xC9 | int bps | string canonical | string | Provider | DONE | NOT_RUN |
| 5QI（Modify） | **独立策略/会话授权来源** | 不是 Decode | 未来授权来源 Tool 的 canonical string | `five_qi` string | 授权来源 Tool | **BLOCKED（§10）** | BLOCKED |
| PDU Session Type（Create） | 同一次 0xC1 | `projection.pduSessionType` int | `create.pduSessionTypeCode` int | **Owner 无此参数** | 无 | gate-only DONE | NOT_RUN |
| DNN / S-NSSAI | SBI `SmContextCreateData` | — | — | `dnn`/`sNssai` | 无 | DONE | 已有 |
| SUPI / trigger / entryKind | Context/SBI | — | — | 各 Owner 参数 | 无 | DONE | 已有 |
| `qos_flows_delta` | Skill 常量 | — | — | const `"1"` | 无 | DONE | 已有 |
| 原始 N1/N2 字节 | Host Artifact Store v2 | opaque `artifactRef` | — | — | 无（no-hash） | DONE（修正表述） | 已有 |
| 输出 Schema identity | Interface/Runtime Package | `$id` + version + file hash | — | — | Host 校验 | DONE（设计） | NOT_RUN |

**必须删除/改写的旧输入面：**
- 删除 `inputs.qosTarget`（qfi/five_qi/gfbr_*/mfbr_*）作为 Owner 参数来源；Skill request schema 不再接受这些字段（`additionalProperties:false` 下未知字段直接拒绝）。
- 删除 `inputs.pti`；Release PTI 只来自 binding view。
- Modify `pdu.modify.qos_delta_applied` 的 `target: inputs.qosTarget` 改为 scalar 参数（result + binding view 的期望值）；不得再用 qosTarget 做正例比较。
- 不允许保留这些输入再“交叉校验”：CA-SL 1.6.0 不能做 int↔string 比较；保留只会制造第二来源。

---

## 9. 验收矩阵（14 个负例 + 正例 + 分阶段证明）

> 状态定义：`DONE` = 设计完成且本轮有静态证据（Compiler 实测/源码核对）；`BLOCKED` = 依赖其他 Issue/缺失来源；`NOT_RUN` = 设计已定义但实现/运行未做。**没有任何一项可以仅凭 Stage-M 业务副作用 PASS 判定。**

### 9.1 负例与正例

| # | 场景 | 期望 | 拒绝点（设计） | Decode 结果 | Predicate 结果 | Host 执行 | Owner mutation | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| N1 | operation=1（CREATE） | 拒绝 | Skill Predicate `operationCode == 3` | SUCCESS / qualified | FAIL | 路由 FAILED | 0 | 编译期 DONE；执行 BLOCKED #222 |
| N2 | operation=2（DELETE） | 拒绝 | 同上 | SUCCESS / qualified | FAIL | 路由 FAILED | 0 | 同上 |
| N3 | operation 缺失 | 拒绝 | Provider NOT_QUALIFIED + view available=false；Predicate 也拒绝 | NOT_QUALIFIED（不崩溃） | FAIL | fail-closed | 0 | 设计 DONE；Provider 实现 NOT_RUN；执行 BLOCKED #222 |
| N4 | operation 未知/保留 | 拒绝 | 同上 | NOT_QUALIFIED（Raw 保留原值） | FAIL | fail-closed | 0 | 同上 |
| N5 | Flow 数=0 | 拒绝 | view flowCount=0/available=false | SUCCESS 或 NOT_QUALIFIED | FAIL | fail-closed | 0 | 设计 DONE；实现 NOT_RUN；执行 BLOCKED #222 |
| N6 | Flow 数>1 | 拒绝（当前 Skill） | view flowCount>1/available=false | SUCCESS（协议合法） | FAIL | fail-closed | 0 | 同上 |
| N7 | QFI 不一致 | 拒绝/发布前拦截 | 单一来源：view 由 Raw 派生；Provider conformance 逐值断言 | — | — | — | 0 | 设计 DONE；conformance NOT_RUN |
| N8 | GFBR/MFBR 不一致 | 同上 | 同上 | — | — | — | 0 | 设计 DONE；conformance NOT_RUN |
| N9 | PTI 不一致 | 拒绝 | 删除 inputs.pti；PTI 只来自 binding view；请求 schema 拒绝未知字段 | — | — | — | 0 | 设计 DONE；实现 NOT_RUN |
| N10 | PSI 与 SBI 不一致 | 拒绝 | Predicate `psi == pduSessionId` | SUCCESS | FAIL | fail-closed | 0 | 编译期 DONE；执行 BLOCKED #222 |
| N11 | 未授权 5QI | 拒绝 | Predicate `unauthorizedFiveQiPresent == false` + 授权来源 available | SUCCESS | FAIL | fail-closed | 0 | 执行 BLOCKED #222；授权来源 BLOCKED |
| N12 | Context/授权来源不可用 | 拒绝（fail-closed） | 授权 view available=false；Predicate FAIL | — | FAIL | fail-closed | 0 | BLOCKED（无该来源） |
| N13 | Schema 缺失/版本不匹配 | 拒绝 | Host 输出校验/包身份校验 | — | — | `PROVIDER_OUTPUT_SCHEMA_MISSING/MISMATCH` | 0 | 设计 DONE；Host 实现 NOT_RUN |
| N14 | 数值溢出/非规范表示 | 拒绝 | Provider canonical 格式化 + conformance；typed client pattern | — | — | 校验失败/Provider 拒绝 | 0 | 设计 DONE；实现 NOT_RUN |
| P1 | operation=3 且单 Flow、无 qosRules、无未授权 5QI、PSI 匹配 | 进入后续业务检查 | 全部 Predicate PASS | SUCCESS / qualified | PASS | 继续后续 | 取决于 5QI | 编译期 DONE；执行 BLOCKED #222；5QI BLOCKED |
| P2 | Release PTI 0/1/254 | Owner pti == decode PTI canonical | 直接绑定 | SUCCESS | PASS | 继续 | Owner build 使用 decode PTI | 设计 DONE；实现 NOT_RUN |
| P3 | Create PSI 匹配且 type=1 | Owner psi 来自 decode（或 SBI+相等证明） | Predicate psi==pduSessionId、type==1 | SUCCESS | PASS | 继续 | Owner psi 来自 view | 编译期 DONE；执行 BLOCKED #222 |

### 9.2 必须区分的五个阶段（任何一项 PASS 都不能替代下一项）

| 阶段 | 证明什么 | 当前 Stage-M 状态 | #223 目标状态 |
| --- | --- | --- | --- |
| 1. Decode 成功 | Provider 真实解码出协议事实 | **DONE**（真实 Provider decode；PSI/PTI/operation 等） | 新 schema v4 + binding view 的 decode 成功，**NOT_RUN** |
| 2. Skill Predicate 通过 | 业务条件在**产品**执行器上 PASS | **NOT DONE**（仅 harness 值判定；create calls=[]；release 无 predicate 记录） | 产品 CEL 实际执行 → **BLOCKED #222** |
| 3. Host 实际执行 | 产品 Host 走完 observation→predicate→route | **PARTIAL/UNVERIFIED**（产品路径无 CEL；harness 驱动） | 产品 Host 执行 + 输出投影 → **NOT_RUN** |
| 4. Owner mutation 已提交 | Owner 真实变更成功 | **DONE（仅正例）**，但参数来源不是 decode binding | 仅在 P1 正例；负例必须 0 → **NOT_RUN** |
| 5. Receipt / Commit Proof | Owner 回执可验证 | **DONE（仅正例）** | 负例不应产生回执；正例新增参数来源证据 → **NOT_RUN** |

**结论：** 当前 Stage-M 的证据链只能证明阶段 1、4、5 的正例；阶段 2、3 是 harness 代偿；因此 #223 的所有拒绝类 AC 都**不能**用现有证据判定 PASS。验收必须按上表逐阶段记录。

---

## 10. 5QI 授权来源专项调查（本轮新增，结论 BLOCKED）

### 10.1 调查问题

Modify 的 Owner `five_qi` 必须来自独立、可追溯的策略/会话授权来源；0xC9 的 requested 5QI 永远不能作为授权 5QI。本轮检查是否存在现成来源。

### 10.2 已核实事实（详见 EV-5QI）

1. **`openamsm.smf.mas.context.read` 确实存在**：Provider v3 READ（`P-CAT-v3` L244-253）；输入 schema `mas-context-read-query:v1` 支持 `contextKind=pa/upn`（以及 sc/ssm/iam/ups/ca/saa），key 为 `supi + pduSessionId`；输出 schema `mas-context-result:v1` 中 `context` 是 **无内部字段的 `object`**（L18-21）。
2. **PA/UPN context 里没有 5QI/QoS。** PA projection 字段为 `bound/policyAssocId/upIntent/authorizedQos/dnn/sst/sd/pduSessionType`（+patch 的 `pcfDeleteOutstanding`）；其中 **`authorizedQos` 是字面量 `"1"` 标志位，不是 5QI**（`policy_adapter.c` L47、`mas-adapter.c` L43；读出默认 `"1"`）。UPN projection 为 `n4Seid/estDone/n3Synced/dnn/sst/sd/pduSessionType`，没有任何 QoS。**陷阱：不能把 `authorizedQos:"1"` 当成 5QI=1。**
3. **SMF 内存里确实有授权 QoS**（`smf_sess_t.policy.pcc_rule[].qos`、`smf_bearer_t.qos`；PCF `QosData`→`pcc_rule->qos`、`binding.c` 拷贝到 bearer），但**八个 QueryContext projection 都不序列化它**；查询也不支持 QFI 粒度。
4. **唯一在线上出现 5QI 的读路径是 SMF `/pdu-info` metrics**（Provider `openamsm.nf.metrics.read`，`resourceKind=smf.pdu-info`）：`items[].pdu[].qos_flows[]={qfi,5qi}`（+patch GBR/MBR）。但它：输出 schema 是 opaque `items: array<object>`；是分页全量列表、不按 SUPI+PSI 键控；默认 Host-internal；是**观测到的当前 flow 状态**（从 PCF PCC 规则拷贝），不是授权记录/策略决定；Provider 版本还未发布。
5. **Owner 1.6.0 没有授权 QoS READ**：只有 `MAS.RECEIPT_QUERY` 和内部 `MAS.RECONCILE`；PA 只有 create/update/delete mutation；没有 `PA.READ_*`。
6. **没有 PCF 客户端**：`Npcf_SMPolicyControl` 无 client；UDM/subs 无 client；Plugin 只有 ingress/delivery。**排除**这些来源。

### 10.3 结论与所需后续工作

**结论：现有系统没有任何已发布、可声明的“授权 5QI”读取契约；Modify 的 `five_qi` 来源保持 BLOCKED。**

两条可行但都需要新版本/新决策的路径：

| 路径 | 内容 | owner | 是否触碰冻结物 | 备注 |
| --- | --- | --- | --- | --- |
| **A. 新 Owner READ callable（推荐正确性）** | 新增（如 PCF-authorized per-QFI QoS：5qi/ARP/GFBR/MFBR，key = SUPI+PSI+QFI，含 provenance） | env-openamsm（+ upstream OpenAMSM C projection） | 不改 `owner-mas-1.6.0`，但需要**新 tag** | 唯一能给出“声明式、权威授权”的来源 |
| **B. 新 Provider 只读契约（基于 /pdu-info）** | 新 `$id` typed READ：声明 `qfi/5qi/gbr_*/mbr_*` + provenance/语义字段 | ca-client-tools | 不改冻结物，但需要新 Provider release | 仅在 SR-011 授权模型正式接受“PCF 派生的观测 flow QoS = 可接受授权来源”时成立 |

在此之前：
- 不得用 `inputs.qosTarget.five_qi` 或 0xC9 的 requested 5QI 填充 Owner `five_qi`；
- 不得为了“跑通”而省略 `five_qi`（Owner 1.6.0 required）；
- Modify 的完整正例验收保持 **BLOCKED**；
- 该议题应**另立 Issue**（问题、归属、必要性见 §11.4），不属于 #223 的实现范围。

### 10.4 与 E-a 的接口（未来）

若未来授权来源建为 Tool READ，它也应遵循同一 E-a 模式：required binding view + `available` + canonical decimal string（`fiveQi`）+ provenance 字段（如 `policyAssocId`、`source`、`observedAt` 或等价语义），key 含 SUPI+PSI+QFI；Predicate 检查 `available == true`；Owner `five_qi` 直接绑定该 scalar。不得把授权事实塞进 NAS binding view（Decode 不产生授权）。

---

## 11. Issue 边界、依赖与未决决策

### 11.1 四个 Issue 的职责（不得合并）

| Issue | 职责（本设计只引用，不代替） |
| --- | --- |
| **#223** | Decode → Owner 字段、类型、来源、操作语义一致性；binding view/predicate 契约设计；接受/拒绝语义；字段来源矩阵 |
| **#222** | 产品 CEL `when`/Predicate 的真正执行；PredicateEvaluator 产品实现；UNKNOWN→FAILED；本设计的 operation gate **运行期依赖它** |
| **#225** | Modify/Release 真实 UpdateSMContext ingress、Host continuation、response obligation；本设计不碰 ingress |
| **#197** | NAS family-level Codec 的架构边界；本设计假设 family-level 单 callable，不私自改 per-message callable |
| **新（5QI 授权来源）** | 独立授权 QoS READ 的契约/发布/授权模型；#223 的 Modify 依赖它 |
| **新（Host 输出校验/包加载）** | Host 加载 Interface/Runtime Package、Schema 校验、envelope 剥离的实现；#223 只固定契约 |
| **新（Tool Contract Package & Import 平台）** | Release Manifest、Registry 索引、Studio ZIP 导入/Lock、Schema 单源生成；#223 不把平台实现作为自己的 AC |

### 11.2 依赖关系

```mermaid
flowchart TD
  A["#223 契约设计（本文件）"] --> B["Provider v4 schema + binding view 实现/发布"]
  A --> C["ca-skills 谓词/参数重写 + Compiler 复验"]
  C --> D["#222 产品 CEL 执行"]
  B --> E["Host 输出校验/包加载实现"]
  D --> F["负例 E2E：Owner mutation=0"]
  E --> F
  G["5QI 授权来源（新 Issue）"] --> F
  A --> H["#225 ingress（独立）"]
  A --> I["#197 family-level codec（独立）"]
```

### 11.3 未决决策（NOT_APPROVED）

1. binding view 最终字段名/类型/sentinel（本文为示例）——需 Provider/Host/Skill 三方评审。
2. binding view 放在 root 还是给 projection 增加 required（结构性结论是必须 required；位置可再评审；本文推荐 root）。
3. Provider Schema 的单一源/生成器（Go types vs declarative contract）——Provider 设计门，#223 不解决。
4. Host 输出校验/包加载的具体格式（`provider.yaml` 正式 schema、Release Manifest 字段）——Host/平台 Issue。
5. 5QI 授权来源选 A 还是 B，以及授权模型是否接受观测状态——SR-011 决策 + 新 Issue。
6. 是否在未来引入（重新定义的）E-b 纯协议形状 admission——需另立架构评审；本轮不采用。
7. Registry/Studio 导入是否在本代实现——平台 Issue，不影响 #223 设计有效性。
8. `pduSessionType` 是否需要 Owner 新版本参数（当前 Owner 无此参数；本设计保持 gate-only）。

### 11.4 需要谁做什么

| 角色/仓库 | 下一步 |
| --- | --- |
| ca-client-tools（Provider） | 评审并实现 v4 Output Schema（required bindingView + Producer invariants + conformance 矩阵：消息×Flow 数×操作码×header×5QI）；发布新 Provider 版本/Interface/Runtime/Release Package；不修改 v3 |
| ca-agent-next（Host） | 另立 Host 输出校验/包加载 Issue：加载 Interface Package、固定 schema identity/digest、剥离 transport envelope、Schema 校验、暴露校验后 Tool Output；实现产品 PredicateEvaluator 归 #222 |
| ca-skills（Author） | 在 v4 字段上重写三 Skill 的 predicates/procedure/schemas（scalar args、删除 inputs.qosTarget/pti、Owner 参数绑定 binding view）；用 Compiler v3.0.0 重新 check/build/verify |
| ca-skill-compiler | 保持 `/2` 冻结；提供 predicate expression 编译/类型检查（若未来需要）另立版本，不在本轮 |
| env-openamsm（Owner） | 不修改 1.6.0；若要提供授权 QoS READ，走新 tag/new release 设计门；否则 5QI 保持 BLOCKED |
| SR-011/#223 owner | 评审本设计；决定 5QI 授权模型；决定是否拆分平台/Host/5QI Issue |
| 独立复核 | 按 §9/§12 逐项复核；未批准前 #223 保持 OPEN / NOT_APPROVED |

---

## 12. 与上一版（03dab6d7）的修改内容

| 上一版问题（第一轮复核编号） | 上一版写法 | 本轮修订 | 证据/位置 |
| --- | --- | --- | --- |
| **P0-1** normalized view 可选 → Compiler 拒绝 | §7.4 “Normalized view 是可选的派生视图”；§7.3(6) 声称自动获得字段存在性 | 改为 **root-required `bindingView`** + `available` + 哨兵；明确 Compiler required 链规则与实测矩阵；数组元素访问禁用；给出失败诊断 | §7.2、§14.2 EV-CC |
| **P0-2** operation gate 依赖 #222，却写成 #223 AC | §7.5/§7.9 把 operation gate 当可完成 AC | 明确三层分工；E-b（Host requireQualified）**不批准**；operation gate 用 E-c scalar predicate 表达（编译期 DONE），运行期明确 **BLOCKED #222**；AC 状态按阶段写 | §7.3–§7.5、§9.2 |
| **P1-3** “单一源”未实现 | §7.1/§7.7 声称 schema 单一源 | 明确当前 v3 Schema 是手写 JSON + go:embed + 逐字节导出，没有生成器；把“单一源/生成器/CI stale check”移到平台 Issue，不计入 #223 已解决 | §7.8 |
| **P1-4** Host 校验对象写错 | §7.1/§7.3/§7.9 说 Host 校验“导入的 Output Schema” | 改为实测事实：Host 只在 catalog `responseSchema` 存在时校验，真实 Provider 不下发 → NAS decode 当前无 Host 校验；给出可实施的加载/校验路径与 fail-closed 矩阵，实现另立 Issue | §2(f)、§7.7 |
| **P1-5** Package 混为一谈 | §7.2 “Tool Package 是唯一交付单元” | 拆为 Interface/Runtime/Release Package + Dependency Lock 四视图；定义 Release Manifest；`/2` 无 digest | §7.8 |
| **P1-6** 平台工作塞进 #223 | §7.1–§7.3 把 Registry/Studio/Host 校验都纳入 | #223 只保留 Decode→Owner 字段/来源/操作语义；平台、Host 校验、5QI 全部拆独立 Issue；本文件只引用契约 | §11 |
| **P1-7** Skill 输入面仍是权威值 | §7.5/§7.6 未决定 `inputs.qosTarget`/`inputs.pti` 去留 | 删除 `inputs.qosTarget`/`inputs.pti`；QFI/GFBR/MFBR/PTI/PSI Decode-only；`five_qi` policy-only；请求 schema 拒绝未知字段 | §7.6、§8 |
| **P1-8** 5QI 无来源、无 owner | §7.5(5)/§7.8 只写“独立追踪” | 完成跨仓调查：context.read 不含 5QI（PA `authorizedQos` 是 `"1"` 标志）、Owner 无 READ、/pdu-info 是观测状态且 opaque；结论 BLOCKED + 两条可行新契约 + 新 Issue | §10、EV-5QI |
| **P1-9** Artifact Store v2 hash 冲突 | §7.4 “以摘要关联原始 N1/N2” | 改为 no-hash / opaque artifactRef；Hash 只作为 Host evidence sidecar（可选、可复算），不改 v2 | §7.9 |
| **P2-10** “Raw Decode 完整保留”过度声明 | §7.4 原文 | 改为“raw bytes 由 Artifact Store 保留 + Tool Output 是 typed projection；未投影 IE 只有 qualification 证据” | §7.9 |
| **P2-11** “生成或导出”漏洞 | §7.1 | 明确当前没有生成器；“导出”只指从 canonical source 生成后的发布拷贝；单一源作为独立 Provider 设计门 | §7.8 |
| **P2-12** §3/§4 与 §7 矛盾 | 旧 §4.1 仍建议采用 A | §3/§4 标记为历史；旧 A 的“独立 canonical projection Schema”明确作废；现行只有 §7 E-a/E-c | §3.2、§4 |
| **P2-13** Codec Profile 不是具体 artifact | §7.2 要求 Package 携带 Codec Profile | 移出 #223；作为平台/Provider 发布元数据项，不假装已存在 | §7.8 |
| **P2-14** 缺失败语义矩阵 | §7.3 只写原则 | 新增 §7.11 跨层失败矩阵 + §9 验收矩阵（层 × diagnostic × mutation=0） | §7.11、§9 |
| **P2-15** qosRules 优先级未定义 | 只讨论 requestedQosFlows | binding view 暴露 `qosRulesPresent` 事实；当前 Skill 的 Predicate 要求 `qosRulesPresent == false`；只含 qosRules 或两者并存时拒绝 | §7.2.4、§7.3.2 |
| **P2-16** canonical decimal 语法未定义 | 只说“精确无舍入” | 定义 qfi/bitrate/PTI/5QI 正则与域；Provider 负责转换；Owner C 接受前导零，故 Provider 侧必须拦截 | §7.6.2 |
| **P3-17** Issue AC 快照过期 | §5 写“Issue 原文 UNVERIFIED” | 本轮用 GitHub API 取到 #223 当前正文并回写；§12 直接对照 | §0 |
| **本轮新发现** | — | Compiler 对 `requestedQosFlows[0]` 在 string 目标下**静默当字面量**；Host 不剥离 envelope；NAS decode 无 Host Schema 校验；Owner C 接受前导零；Provider v3 不校验 operation ∈ {1,2,3}；Stage-M release 证据没有 predicate 记录 | §2、§7、§9、§14 |

---

## 13. 本轮执行边界与“不得做”清单

### 13.1 本轮做了什么

- 只读核对：ca-agent-next PR #221、Issue #222/#223/#225、ca-client-tools main/PR #59、ca-skills PR #105、Compiler v3.0.0、Owner 1.6.0、CA-SL 1.6.0 规范、Artifact Store v2。
- 用 Compiler v3.0.0 二进制做静态 fixture 验证（29 变体；未修改任何仓库跟踪文件；fixture 在 `.agent-tmp`）。
- 修订本设计文档；更新 #223 正文与设计修订评论（本轮）。

### 13.2 本轮没有做、也不得做

- 未修改 CA-SL 1.6.0 / `ca-sl-1.6.0` Release、Compiler `/2`、`owner-mas-1.6.0`（含 tag/manifest/publicationDigest）、Provider v3 契约（Schema/catalog）、Host Artifact Store v2。
- 未修改 ca-client-tools、ca-skills、ca-skill-compiler、env-openamsm、ca-agent-next 的产品代码（除本设计文档与 #223 跟踪记录）。
- 未实施 Host/Provider/Skill 代码；未创建新 Tool Registry 服务；未创建实施 PR；未合并、未转 Ready、未发布、未打 Tag、未关闭 Issue。
- 未伪造/改写 3GPP NAS/NGAP 消息或 Decode 结果；未用 harness 的 `str(pti)`/`_same_decimal()` 冒充产品绑定。
- 未把设计建议描述成已批准方案；未把 Stage-M 业务副作用 PASS 改写为 Decode→Owner equality PASS。
- 未把 #222/#225 的工作偷偷并入 #223。

---

## 14. 证据索引（本轮）

### 14.1 关键源码/契约位置（仓库相对路径 + ref）

| 证据 | 位置 | 用途 |
| --- | --- | --- |
| NAS v3 输出 Schema | `ca-client-tools@5ba1f49:contracts/provider-bindings/v3/schemas/codec/nas-5gsm-decode-output.schema.json` L8-20、L87-91、L207-224、L293-325、L267-291 | root required/header 可选/projection 无 required/operation 无 enum/ies 无值 |
| Provider v3 catalog | 同仓 `contracts/provider-bindings/v3/provider-bindings.yaml` L168-189、L224-286 | NAS decode 无 `response.schemaRef`；catalog 无 `responseSchema` |
| Provider 输出校验 | 同仓 `internal/providerapp/readhandlers.go` L178-191；`internal/provider/protocol.go` L839-895；`internal/interfacepkg/generate.go` L434-460、L466-475 | Provider 自校验；Host 无 schema 来源；`/2` 无 digest |
| Provider 操作码语义 | 同仓 `protocol/nas5gsm/modify.go` L28-44；`protocol/codec/nas_family.go` L604-610、L683-686、L716-719 | 1/2/3 常量；family 输出路径不校验 |
| Provider typed MAS 校验 | 同仓 `internal/openamsm/smf/mas/bindings.go` L60-121 | qfi/gfbr/mfbr/five_qi 精确正则、gbr≤mbr |
| context.read | 同仓 `contracts/provider-bindings/v3/schemas/mas-context-read-query.schema.yaml` L1-22；`mas-context-result.schema.yaml` L1-21；`internal/providerapp/readhandlers.go` L14-49 | pa/upn 可选；context 无字段；不过滤 |
| Owner catalog/READ | `env-openamsm@989e064c:contracts/mas/v1_6_0/tool-catalog.yaml` L70-99 | 仅 RECEIPT_QUERY/RECONCILE READ |
| Owner input schemas | 同仓 `schemas/{upn-modify_qos_delta,ssm-build_release_command,sc-create_sm_context}.input.schema.json` | qfi/gfbr/mfbr/five_qi/pti 为 string；psi 为 int；sc-create 无 pduSessionType |
| Owner 前导零 | 同仓 `patches/openamsm/0006-owner-qos-delta.patch` L97-120、L151-209 | `qos_delta_parse_u64` 接受前导零；zero/overflow 拒绝 |
| PA/UPN context 字段 | 同仓 `upstream/openamsm/src/smf/mas/pa/pa_query_context.c` L39-56；`upn/upn_query_context.c` L25-38；`common/mas-state.h` L52-69、L96-119 | PA `authorizedQos` 是 `"1"`；UPN 无 QoS |
| 授权 QoS 内存 | 同仓 `src/smf/context.h` L609-610、L663-666、L225-267；`npcf-handler.c` L255、L294-304；`binding.c` L586 | PCC/bearer 有 QoS，但未序列化 |
| `/pdu-info` | 同仓 `src/smf/pdu-info.c` L455-480；`patches/openamsm/0006…patch` L664-690 | 唯一 5QI 观测读；opaque/分页/非键控 |
| Host 输出校验 | `ca-agent-next@03dab6d7:src/ca_agent_next/plugins/provider_v2.py` L1119、L1161-1197、L1563-1571 | 仅 catalog responseSchema；否则 skip |
| Host envelope | 同仓 `provider_v2.py` L1527-1533；`runtime/action.py` L617-640；`runtime/procedure.py` L519-539 | 产品不剥离 |
| Host Predicate Port/路由 | 同仓 `runtime/procedure.py` L603-621、L1454-1545、L1359-1376；`runtime/host_ingress.py` L2294-2298、L2514-2549 | Port 无实现；UNKNOWN→FAILED；mutation 仅 gateway |
| Host mutation gateway | 同仓 `runtime/mutation_gateway.py` L348-521 | 不检查 predicate；journal-before-dispatch |
| Host artifact store v2 | 同仓 `Agent.md` L85；`src/ca_agent_next/artifacts/__init__.py` L1-19、L259-261、L1260-1270 | no-hash/opaque ref/digest header 拒绝 |
| Compiler SourcePath | `ca-skill-compiler@15935d34:internal/sl16/arguments.go` L216-269、L541-574、L653-666；`procedure.go` L599-627 | required 链/类型；CEL 体不解析 |
| CA-SL CEL Profile | `docs/规范/CA-SL 1.6.0完整语言规范.md` L156、L232、L398-404；Predicate 参数 L218-240、L313-316 | SourcePath/标量参数/禁止项 |
| Stage-M 证据 | `artifacts/acceptance/20261209-sr010-lifecycle-full/{README.md,host-run-modify.json,host-create-full-run.json,release-host-run.json,decode-gate-evaluations.json}` | claimedAsProof=false/11 条件无 operation/calls=[]/release 无 predicate 记录 |

### 14.2 本轮独立核对报告（只读；未纳入版本库）

| 报告 | 覆盖内容 | 关键结论 |
| --- | --- | --- |
| `EV-CC`（Compiler 约束 + 29 变体实测） | `walkSchemaPath`/predicate 参数/operation 参数/CEL Profile/`/2` 是否类型检查 CEL | root-required bindingView 可编译；optional/nullable/数组元素失败；`/2` 不检查 CEL 体；无需改冻结契约 |
| `EV-HOST`（Host 证据） | provider_v2 校验、envelope、PredicateEvaluator、mutation 顺序、Owner 参数绑定、Artifact Store v2、Stage-M 证据 | NAS decode 无 Host Schema 校验；不剥 envelope；无产品 CEL；无 int→string；v2 no-hash；无负例 |
| `EV-CT`（Provider/Owner 契约） | NAS Schema/catalog/operation 输出、context.read、Owner READ/input、`/2` 无 digest、Release 视图 | v3 无 normalized view；catalog 无 responseSchema；operation 不校验；Owner 无授权读 |
| `EV-5QI`（5QI 来源） | context.read/PA/UPN/PCF/`/pdu-info`/Owner READ | 无现有授权 5QI 来源；PA `authorizedQos` 是 `"1"`；结论 BLOCKED |

原始报告与 Compiler fixture 位于 `C:\Users\z00587616\Documents\ConnectionAgent\ca-agent-next\.agent-tmp\issue223-r2\`（本机只读证据；不属于发布物）。若评审需要，可另立证据提交，不在本设计文档中复制全部 4 份报告。

### 14.3 UNVERIFIED 清单

1. Provider 真实发布流水线、Provider v3.0.0 正式 release（文档称 NOT_RUN）未运行。
2. Owner 部署二进制是否精确包含 patch 0006 未重算。
3. Host 产品部署是否在仓库外注入自己的 Interface Package loader/argument binder 未排除。
4. 产品 CEL 运行期行为（#222）未实现，无法运行验证。
5. 新 v4 Schema/字段/sentinel 尚未实现，故所有“实现状态”均为 NOT_RUN。
6. Stage-M 真实运行的 catalog 线缆帧未归档；“Provider 不下发 responseSchema”由 CT59 源码/测试推断。
7. 5QI 授权模型是否接受 `/pdu-info` 观测状态无正式决定（本设计按“未接受、BLOCKED”处理）。

---

## 15. 当前状态与后续

- **#223：OPEN**；**设计状态：NOT_APPROVED**，等待独立评审。
- 本设计**不构成实施授权**、**不构成产品验收**、**不构成 E2E PASS 声明**。
- 未修改冻结契约；未修改其他仓库产品代码；未创建实施 PR；未合并/发布/打 Tag/转 Ready。
- 下一步按 §11.4 分工：Provider 评审 v4 binding view；Host 另立输出校验/包加载实现 Issue；ca-skills 重写 predicates/procedure；5QI 另立授权来源 Issue；#222 推进产品 CEL。

*本文件是第二轮设计修订，不是批准、不是验收、不是发布。*
