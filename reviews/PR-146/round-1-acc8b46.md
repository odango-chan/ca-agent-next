# PR #146 Round 1 独立设计评审

- **Review Round:** 1
- **Repository:** odango-chan/ca-agent-next
- **PR:** #146（OPEN；GitHub `isDraft=false`；本轮不改状态、不合入）
- **Base SHA:** `6fe0b8c1fa3afac14d5e5bcf1fedd0bf51aa27dd`（main）
- **Head SHA:** `acc8b46bbb86dbad5f74f00136ddc42b001aa960`（`git rev-parse HEAD`；短 SHA `acc8b46`）
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，独立上下文；未参与本 PR 文档撰写）
- **Review time:** 2026-11-29（Asia/Shanghai）
- **Worktree:** `/private/tmp/ca-pr146-r1`，分支 `review/pr146-r1`
- **Scope:** Issue #103 的七项 AC-017-02 设计输入闭合；F06 v0.3.11 §4.1/§4.2、SR-017 v0.2.20 §11、SR 总索引 v0.3.104；并对照 F05 v0.4.19、F03 v0.3.15、Plugin IPC v0.2.10、SR-009、固定 TS29502 OpenAPI 与目标仓固定 SHA。
- **Independence:** 本轮从固定 Base/Head 独立读取文档、固定 OpenAPI blob 与目标仓 API 事实；未使用作者对话、未修改产品代码、未参与结论预写。评审对象仅为上述三份文档的 `6fe0b8c..acc8b46` 变更；不合并、不标 ready、不授权外部实现。

## 1. 快照、测试与 CI 证据

| 项目 | 命令/来源 | 结果 |
|---|---|---|
| Head 完整 SHA | `git rev-parse HEAD` | `acc8b46bbb86dbad5f74f00136ddc42b001aa960`（以 `acc8b46` 开头） |
| Base 完整 SHA | `git rev-parse 6fe0b8c1fa3afac14d5e5bcf1fedd0bf51aa27dd` | `6fe0b8c1fa3afac14d5e5bcf1fedd0bf51aa27dd` |
| 变更范围 | `git diff --stat 6fe0b8c..HEAD` | 3 文件，+221/−22，均为 docs |
| 工作树 | `git status --short` | 空（clean） |
| 单元门禁 | `PYTHONPATH=/private/tmp/ca-pr146-r1/src .venv/bin/python scripts/unittest_gate.py --output-dir /private/tmp/ca-pr146-r1-gate` | **620/620 passed，0 failures/errors/skipped，overall_exit_code=0**；host 52/52、plugin 93/93、review-context 86/86 |
| 评审工具 | `PYTHONPATH=... python scripts/review_context.py --help` | exit 0，参数/说明正常输出 |
| 空白检查 | `git diff --check 6fe0b8c..HEAD` | exit 2：仅 SR-017 新增两行行尾双空格（Markdown 硬换行）；不是代码/门禁失败 |
| PR CI | `gh pr view 146 --json headRefOid,statusCheckRollup` | Head `acc8b46…`；Python Toolchain Policy / Generate review context / Trusted SR-003 SHA provenance / Python Lock Consistency 均 **SUCCESS**；Bootstrap Policy Check 为 **SKIPPED**（非失败） |

门禁输出中的 `TRUSTED_SHA_FAIL_CLOSED: ValueError: MERGE_GROUP_NOT_QUALIFIED` 是本地非 merge-group 环境下的 provenance fail-closed 提示，不是测试失败；`overall_exit_code=0`、`exit_code=0` 与 620/620 已由 `summary.json` 复核。

## 2. 固定来源与外部事实核验

| 事实 | 文档声明 | 本轮实际读取 | 结论 |
|---|---|---|---|
| OpenAPI commit | `env-openamsm@dc83ccbf5be54dcc7112dd43ba95ea6fa5975550` | commit 存在 | 一致 |
| OpenAPI path | `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29502_Nsmf_PDUSession.yaml` | tree 中存在；`standard` 与 `patched` 同 blob | 一致 |
| OpenAPI blob | `3572be0315a782691ce8b5546b7bc1d5b22fcd64` | blob 读取成功，203425 bytes | 一致 |
| OpenAPI 版本 | OpenAPI 3.0.0 / `info.version=1.4.0`（TS 29.502 V19.5.0） | `openapi: 3.0.0`、`info.version: '1.4.0'`、externalDocs 标注 V19.5.0 | 一致 |
| Create operation | `PostSmContexts` / `POST /sm-contexts` | operationId、path 均存在；requestBody 仅 `multipart/related`，`properties.jsonData.$ref=SmContextCreateData` | operation/path 一致；**“requestBody 直接 `$ref`”表述不精确（R1-05）** |
| Update operation | `UpdateSmContext` / `POST /sm-contexts/{smContextRef}/modify` | operationId、path 存在；path 参数 required；`application/json` 直接 `$ref=SmContextUpdateData`，`multipart/related` 同样经 `jsonData` | 一致（multipart 分支非“直接 requestBody $ref”，R1-05） |
| Update 字段 | `n1SmMsg`、`n2SmInfo`、`n2SmInfoType`、`n2SmInfoExt1`、`n2SmInfoTypeExt1` | `SmContextUpdateData` 中实际存在；无 `required`、无 `additionalProperties:false` | 一致；`request` 为开放对象 |
| Create 必填 | 文档未列 | `SmContextCreateData.required = servingNfId, servingNetwork, anType, smContextStatusUri` | 固定来源事实；设计未把 OAS3 必填校验列入 fail-closed 用例（R1-06 备注） |
| N2 enum | 三种 completion response | `N2SmInfoType` 共 **26** 个 enum 值 + 一个前向兼容自由字符串分支；含 `PDU_RES_MOD_CFM`、`PDU_RES_NTY`、`PDU_RES_MOD_IND` 等 | 三种 completion 存在且拼写正确；其余已知值未在设计中分类（R1-06） |
| `contentId` 定义 | “全部来自该文件” | `RefToBinaryData.contentId` 定义于 `TS29571_CommonData.yaml`（同 release standard blob `e09e9bb4aef0cf24aee008da06b1ef0023475efb`），描述为“value of the Content-ID header” | **“全部来自 TS29502”不准确；TS29571 blob 未固定（R1-05）** |
| 目标仓 main | `eb83c8f2e83dbcdc56b484126b2acf9e8f2a7397` | commit 存在，仅 README | 一致 |
| 目标仓 PR #1 | OPEN/Draft，head `8fc1cd2d2530f2fe792f6fe330d5a23c2fe98106` | PR API：open、head 一致、base 为 main | 一致 |
| 目标仓 PR #3 | OPEN/未合并，head `4232b20da09d54d88711523e02994c185573a963` | PR API：open、未合并、head 一致；含同名四份 Schema 与 `plugin.yaml`，`metadata.version: 0.1.0` | 一致；候选版本确为示例值 |
| 候选 fixture | 文档称目标路径为设计目标、不是现状追认 | PR #3 无 `testdata/fixtures/event-contract/v1/` | 文档表述准确 |

## 3. #103 七项设计输入逐项闭合

> 结论口径：只有落在规范性文本、可据以实现且无内部矛盾才算闭合；“P2”为不阻断本轮但应在实施/后续修订前处理。

| #103 项 | 规范性落点 | 闭合结论 | 依据与备注 |
|---|---|---|---|
| 1. payload 显式含 `operationId`、可选 `smContextRef`、原样 OAS3 `request`、discriminator；Create/Update 形状来自 TS29502 | F06 §4.2.1（119–122）、§4.2.2（124–143）、§4.2.5（166–180）；SR-017 §11.2 第 1 行 | **闭合**（附 P2） | 四键封闭 wrapper、Create 无 discriminator、Update 仅 `n1MessageType`、`request` 原样且开放；R1-05 来源精度、R1-02 身份字段边界为 P2 |
| 2. Update 实际含 N2 时声明/处理可选 `n2.request`，保留原 JSON | F06 §4.2.3（145–152）、§4.2.2 Update 行、§4.2.5 `plugin.yaml` 行；SR-017 §11.2 第 2 行 | **闭合**（附 P2） | `required:false`、仅在 JSON 引用时产生 descriptor、`n2SmInfoType` 不复制进新操作 discriminator；R1-04 manifest requiredness 为 P2 |
| 3. Continuation 覆盖 N1 `0xD4` 与 `PDU_RES_SETUP_RSP`/`PDU_RES_MOD_RSP`/`PDU_RES_REL_RSP` | F06 §4.2.4（154–164）、§4.2.6 四个正例 fixture；SR-017 §11.2 第 3 行 | **闭合** | 四行正例表 + N2-only 三个 fixture；R1-06 指出 0xCC 与其余 N2 已知值不在本 profile 内，属后续缺口而非本项失败 |
| 4. 同请求 N1+N2 双路，保留 Content-ID/slot/discriminator，单 Event | F06 §4.2.4（160–164）、§4.2.6 `continuation-dual-n1-0xd4-n2-rel-rsp/`（202）；SR-017 §11.2 第 4 行 | **闭合** | 明确“一个 continuation Event、不是两个 Event”，两 descriptor 与两 discriminator 保留；R1-03 Content-ID 归一化为 P2 |
| 5. 冲突、缺失/未知 discriminator、Content-ID/part 错配、截断/非法 multipart、未知 wrapper 字段、`n2SmInfoExt1` 不支持均 fail-closed | F06 §4.2.3（151–152）、§4.2.6 负例（203–215）、§4.2.7（217–229）；SR-017 §11.4（179–189） | **基本闭合**（附 P2） | 七类拒绝总则与 case 目录齐全；“request 内未知 OAS3 字段保留”被显式区分；R1-02/R1-03/R1-06 为边界精确化 |
| 6. 旧 ack 返回/持有 Run ID、responseObligationId、Host artifactRef 的句子被取代；ack/Delivery 不泄露 Host 身份 | F06 §4.2.8（231–235）、§4.1（102）；SR-017 §2（38）、§5（69）、§11.2 第 6 行（157） | **未干净闭合（P1-01）** | ack allowlist 与 F05 §8、IPC §5 一致；但 SR-017 §7 SR017-H（91）仍写“仅接收 responseChannelId……不接收、持有或回传 Host 身份”，与 §5/§11.2、F05 §9、IPC §5 的“瞬时接收 responseObligationId”冲突 |
| 7. 固定 Schema/fixture 路径、版本与来源 SHA；禁止把候选 `0.1.0` 当正式 Release | F06 §4.2.5（166–180）、§4.2.6（182–215）；SR-017 §11.1（139–146）、§11.3（160–177） | **闭合**（附说明） | 四份 Schema + `plugin.yaml` + fixture 根固定；来源 commit/blob 已复核；Package SemVer 明确留待目标仓 Release 冻结且禁止 `0.1.0`，属于正确的权责分离而非缺口 |

## 4. Findings

### P0

无。

### P1

#### R1-01（P1）SR-017 §7 SR017-H 与 §5/§11.2、F05 §9、IPC §5 身份边界自相矛盾

- **位置：** `docs/SR/SR-017-业务插件设计移交.md:91`（SR017-H）；对照同文件 `:69`（§5）、`:157`（§11.2 第 6 行），`docs/设计说明书/F06-业务接入与集成/业务接入与OpenAMSM集成设计说明书.md:102`（§4.1）、`:235`（§4.2.8），`docs/设计说明书/F05-Context与Artifact管理/Context与Artifact管理设计说明书.md:269`（§9）、`docs/规范/插件包与进程通信规范.md:117`（§5）、`docs/SR/SR-009-OpenAMSM SBI 事件插件与二进制产物交接.md:35`（§2）与 `:147–149`（修订记录）。
- **证据：** §5 明确“`responseObligationId` 只随 `delivery.dispatch` 瞬时到达，Plugin 不持久化、不转发、不回传”；F05 §9 规定 Host 在 `delivery.dispatch` 发送 `responseObligationId`，Plugin 验证该 opaque obligation 非空/不泄漏；IPC §5 明确规定 Plugin“只在处理当前 dispatch 的调用期间瞬时接收，不持久化、不跨请求缓存、不转发、不回传”。SR-009 §2 与 v0.2.10/v0.2.11 修订记录已明确记录同一类“非所有权≠不可接收”的纠正。但 SR017-H 仍写“Event/Delivery Plugin 仅接收 responseChannelId 与允许的 staging slot……不接收、持有或回传 Host 身份或 artifactRef”。
- **问题：** `responseObligationId` 在本文件同段被列为 Host 持有的三类身份之一，因此“仅接收 responseChannelId”与“不接收 Host 身份”直接禁止了协议要求 Plugin 瞬时接收的字段。该条是 SR017-H 的规范性验收项，目标仓按此写测试会断言“Plugin 从不接收 obligation”，与正确的 Delivery 路径相反；实现若同时满足两者则只能拒绝合法 `delivery.dispatch`。
- **影响：** #103 第 6 项的“ack/Delivery 身份边界”未在 SR-017 全文一致闭合；这是本轮唯一阻断项。F06 §4.2.8 的“不持有”也建议同步改为“不在调用结束后保留”，避免与 §4.1 的“瞬时收到”产生同类的语义歧义。
- **建议：** 将 SR017-H 改为“Event/Delivery Plugin 仅接收 responseChannelId 与允许的 staging slot；`responseObligationId` 仅在处理当前 `delivery.dispatch` 期间瞬时接收，不持久化、不解释为 Run 身份、不转发、不回传；不接收/持有 Run ID 或 Host artifactRef”。同步补一条 SR-017 §11.4 的 ack/delivery 负例，覆盖“接收 obligation 但不回传”为正例、“持久化或回传 obligation/channel”为负例。

### P2

#### R1-02（P2）身份字段 fail-closed 的适用范围与开放 `request` 冲突

- **位置：** F06 §4.2.2（`docs/设计说明书/F06-业务接入与集成/业务接入与OpenAMSM集成设计说明书.md:146` 附近）、§4.2.7 `非 OAS3/身份字段` 行（`:229`）、§4.2.8（`:235`）。
- **证据：** §4.2.2 要求“按固定 OAS3 Component 语义存在于 `request` 内的未知/未来 OAS3 字段必须原样保留”；§4.2.7 又写“请求或 normalized payload 伪造 `runId`、…、`correlationId`”必须拒绝。固定 OpenAPI 的 `SmContextCreateData`/`SmContextUpdateData` 均无 `additionalProperties:false`，`request` 是开放对象。
- **问题：** 如果 Peer 在 SBI JSON body 内放入 `runId`，它既是“未知 OAS3 字段”又可能是“伪造 Host 身份”；两条规则给出相反处理。`correlationId` 也有同样问题：§4.2.8 允许 IPC 帧顶层 `correlationId` 匹配 messageId，而 §4.2.7 的“请求或 normalized payload”可能被读成连帧顶层也拒绝。
- **影响：** 目标仓可能要么拒绝合法前向兼容字段，要么放行身份注入；负例测试无法唯一判定。
- **建议：** 明确身份禁止只适用于 normalized wrapper、`discriminator`、Artifact descriptor 与 SBI HTTP envelope/metadata；`request` 内键按 OAS3 原样保留，不当作 Host 身份（或将 `runId` 等列为“即使出现在 request 也仅作为不透明 OAS3 JSON，不提升为身份”）。同时明确 `correlationId` 仅允许在 IPC 帧顶层。

#### R1-03（P2）JSON `contentId` 与 HTTP `Content-ID` 的尖括号/大小写归一化未固定

- **位置：** F06 §4.2.6 `parts/<contentId>.bin` 与“`Content-ID: <contentId>`”（`:187`）、§4.2.2/§4.1 的 Content-ID 描述（`:102`）。
- **证据：** 固定 TS29571 `RefToBinaryData.contentId` 描述为“value of the Content-ID header”；HTTP 头实际写作 `<id>`，而 fixture 文件名 `parts/<contentId>.bin` 若含 `<>` 在 Windows 非法。设计同时要求“文件名与 JSON contentId 一致”和“Host 按 `Content-ID: <contentId>` 构造 multipart”，但未定义比较规则。
- **问题：** 实现者无法确定 JSON `contentId` 是否带尖括号、比较前是否去掉一对 `<>`、是否大小写敏感；四个 Content-ID 负例和所有正例都会受此影响。
- **影响：** 目标仓可能整体匹配失败，或不同实现采用不同归一化，导致同一 fixture 在一个实现通过、另一个失败。
- **建议：** 固定“JSON `contentId` 为不含 `<>` 的裸 token；与 header 比较时去掉恰好一对首尾 `<>`，逐字节大小写敏感；fixture 文件名使用裸 token”；补一个 `Content-ID` header 大小写/多余尖括号的负例，或明确拒绝。

#### R1-04（P2）Manifest artifact requiredness 未完全固定，且缺少 Create 无二进制正例

- **位置：** F06 §4.2.5 `plugin.yaml` 行（`:172`）、§4.1 Create slot 说明（`:91`）、F05 §10（Create N1 必需性规则）；SR-017 §11.3。
- **证据：** §4.2.5 只固定 `n2.request`/`n2Ext1.request` 可选，称 `n1.request`/`n1.confirmation` 的 requiredness“按实际 operation profile，不得由 OAS3 optional 反推为 required”。但 continuation 只有一个 Event declaration，N1-only（`0xD4`）与 N2-only（三种 completion）都是合法分支；若 `n1.confirmation`/`n2.confirmation` 任一为 `required:true`，另一分支会被 Host Schema 拒绝。Create 的 `n1.request` 在候选 manifest 中为 `required:true`，与 F05 “不能仅凭 manifest 把 OAS3 optional 升格为必需”不一致。
- **问题：** 机器约束仍留歧义；§4.2.6 只有 `create-n1-n2/` 正例，没有“Create 仅 JSON、无 N1/N2”的正例来证明三个可选 slot 不被误升格。
- **影响：** 目标仓可能实现出一个只接受 N1+N2 的 Create 或只接受单路 continuation，而设计无法用固定用例判定其错误。
- **建议：** 明确 Create 的 `n1.request`、`n2.request`、`n2Ext1.request` 全部 `required:false`；continuation 的 `n1.confirmation`、`n2.confirmation` 均 `required:false`，由 discriminator/`anyOf` 约束至少一路；补 `create-json-only/` 与 `update-no-n2/` 正例。

#### R1-05（P2）固定来源表述不精确：multipart 嵌套关系、`contentId` 归属与 `N2SmInfoType` 前向兼容分支

- **位置：** F06 §4.2.1（`docs/设计说明书/F06-业务接入与集成/业务接入与OpenAMSM集成设计说明书.md:121–122`）、§4.2.3（`:149`）。
- **证据：** 固定 YAML 中 `PostSmContexts` 只有 `multipart/related`，`SmContextCreateData` 位于 `schema.properties.jsonData.$ref`；`UpdateSmContext` 的 `multipart/related` 同样嵌套 `jsonData`，只有 `application/json` 是直接 `$ref`。`RefToBinaryData.contentId` 定义在 `TS29571_CommonData.yaml`，不在 TS29502 文件。`N2SmInfoType` 是 26 值 enum + 自由字符串 `anyOf` 分支，固定 schema 本身允许未知字符串。
- **问题：** “requestBody 直接 `$ref`”对 Create 与 Update multipart 均不成立；“`contentId` 全部来自该文件”把 TS29571 的依赖误归给 TS29502，且该依赖 blob 未固定；§4.2.3 要求未知 enum 值 fail-closed，但未说明这是覆盖固定 OAS3 的前向兼容分支的 Next 规则。
- **影响：** 仅按 TS29502 单文件生成 schema 会缺少 `$ref` 依赖；实现者可能误以为 Create 存在 `application/json` 直传路径，或误按 OAS3 接受未知 `n2SmInfoType`。
- **建议：** 改为“multipart `jsonData` part `$ref` …；`application/json` 分支仅 Update 存在”；把 `TS29571_CommonData.yaml` 固定 blob 一并列出（或明确由 SR-031 Source Bundle 固定）；补一句“Next 分类覆盖 `N2SmInfoType` 的 anyOf 自由字符串分支，未知值不进入任何分类”。

#### R1-06（P2）已知 3GPP N1/N2 值不在三类 completion 内时的分类与拒绝标签不清

- **位置：** F06 §4.2.4/§4.2.7（`:154–164`、`:217–229`）、§4.2.6 `negative-unknown-n2-type`（`:207`）；对照固定 enum 与 #95 报告。
- **证据：** `N2SmInfoType` 除三种 completion 外还有 `PDU_RES_MOD_CFM`、`PDU_RES_NTY`、`PDU_RES_NTY_REL`、`PDU_RES_MOD_IND`、`HANDOVER_*` 等 23 个已知值；`negative-unknown-n2-type` 把“未知或不属于固定分类集合”并为一类。Issue #95 报告第 44 行记录固定 Modify peer 实际发送 N1 `0xCC` 与 `PDU_RES_MOD_RSP`；F06 §6 也描述 Modify 的 N1/N2 completion。当前 §4.2 的 continuation 只识别 N1 `0xD4`，`0xCC` 会落入“未知 N1 消息类型”而被拒绝。
- **问题：** #103 第 3 项只要求 `0xD4` + 三种 N2，故本项不算第 3 项失败；但设计宣称“使目标仓可据固定 OpenAPI 实现”，而固定 Modify 完成路径的 N1 `0xCC` 没有可表示的 Event，且已知值被标记为“unknown”而非“unsupported by this profile”。这会让目标仓测试与 Demo Modify E2E 出现无法归类的失败。
- **影响：** 实现者可能把 `0xCC` 当未知输入静默拒绝，导致 Modify 完成无法到达 Owner；或把 `PDU_RES_MOD_CFM` 当作 new-operation 非 completion 接收，语义错误。
- **建议：** 增加“支持/显式不支持”的 N1/N2 类型表：明确 T0 continuation 仅 `0xD4` + 三 completion，`0xCC`/`0xCD` 与其余 N2 值在本 profile 显式 `unsupported`（与 `unknown` 分开），并记录 Modify N1 完成的后续缺口；`expected.reject.json` 使用稳定类别枚举而非自由文本。

#### R1-07（P2）索引阶段状态 `PENDING_REVIEW` 不是 SR 管理规范定义的状态，且与表头/同表用语不一致

- **位置：** `docs/治理/SR 总索引.md:59`（表头“阶段 READY/REVIEW_REQUESTED”）、`:65` 与 `:165`（SR-017 行“设计增量 PENDING_REVIEW”）、`:97`（“当前增量复评 PENDING”）。
- **证据：** `docs/规范/SR 管理规范.md:103` 定义正常路径 `DRAFT → READY → IN_PROGRESS → IMPLEMENTED → VERIFIED`（另 BLOCKED/SUPERSEDED/CANCELLED）；没有 `PENDING_REVIEW` 阶段。索引同表其他行使用“阶段 READY（中央只读核验）”或“阶段 REVIEW_REQUESTED”。
- **问题：** 把评审状态写进“阶段状态”列，既不是已定义阶段，也与紧邻表头的“以下为阶段 READY/REVIEW_REQUESTED”冲突；同一文件另一张表又写“PENDING”。治理上 SR 文件先更新、索引随后，状态词汇应一致。
- **影响：** 汇总视图无法机器/人工一致判定 SR-017 的阶段；后续 READY 评审可能引用一个不存在的状态。
- **建议：** 在 SR-017 与索引中使用“整项 DRAFT；阶段 READY 仅 #95 静态范围；#103 增量 REVIEW_REQUESTED”；若确需区分“待评审”，用已出现的 `REVIEW_REQUESTED`，并同步表头与 `:97`。

#### R1-08（P2）SR-017 修订表列数不一致，新增 v0.2.20 行的“关联”列不渲染

- **位置：** `docs/SR/SR-017-业务插件设计移交.md:200`（表头 6 列）与 `:214–223`（0.2.11 起每行 7 个单元格；新增 0.2.20 在 `:223`）。
- **证据：** 表头为 `日期 | 版本 | 修订者/模型 | 章节 | 修改内容及原因 | 关联`（6 列）；0.2.11 起行把“修改内容”和“原因”拆成两格，导致“关联”成为第 7 格。GFM 只按表头列数渲染，第 7 格被丢弃/错位。
- **问题：** 新增 0.2.20 的关联证据（Issue #103、#95、SR-009、F06 §4.2、ca-openamsm-plugin#1/#3）在渲染表中不可见；修订记录不完整。
- **建议：** 将“修改内容及原因”合并为一格，或给表头增加“原因”列；一次性修正 0.2.11–0.2.20 的错位行（不要只修新增行而留下历史错位）。

#### R1-09（P2）PR 正文“合入后才授权实施”越过设计评审授权边界

- **位置：** PR #146 正文“## 门禁”最后一段（第 31 行）：“需独立设计评审通过后合入；合入后才授权 `ca-openamsm-plugin` 按新契约实施。”
- **证据：** SR-017 §11.5（`docs/SR/SR-017-业务插件设计移交.md:195`）明确“本节不授权 READY、实施或合并”；SR 管理规范 §8 规定“不得把设计 Issue、设计 PR 当作实施授权或实施 Issue”，只有 SR 达到 READY 后才创建实施 Issue；SR-009 仍是 DRAFT，AC-009-04 生产 classifier 仍 `BLOCKED_EXTERNAL_INPUT`。
- **问题：** 该句把“设计 PR 合入”表述为跨仓实施授权，与 SR-017 正文和 SR 治理规则冲突；合入只是固定设计输入，不能替代 SR-009 READY、实施 Issue/PR 与目标仓授权。
- **影响：** 可能被用于在 SR-017/009 未 READY 时启动外部实现，造成“设计评审 = 实施授权”的越权。
- **建议：** 改为“合入后作为 SR-009 的固定设计输入；实施仍须 SR-009 READY、独立实施 Issue/PR 与目标仓授权，且 AC-017-02 保持 FAIL/NOT_RUN”。

#### R1-10（P2）SR-009 AC-009-04 仍固定 F06 v0.3.7，新契约未进入实施 SR 的设计依据

- **位置：** `docs/SR/SR-009-OpenAMSM SBI 事件插件与二进制产物交接.md:61`、`:69`（“F06 v0.3.7 §4.1/§13.7/§14”）。
- **证据：** F06 已到 v0.3.11，新增 §4.2 固定 payload/Schema/fixture；SR-017 v0.2.20 已把 F06 v0.3.11 作为唯一语义权威；PR 正文称目标仓按新契约实施。SR-009 的 AC-009-04 与 §5.1 仍写 v0.3.7。
- **问题：** 实施 SR 的固定设计依据落后于被评审设计；目标仓可据 v0.3.7 实现而不含 §4.2 的固定路径与 fail-closed 矩阵，仍声称 AC-009-04 合规。
- **影响：** 设计输入无法通过 SR-009 传导到实现验收，AC-017-02 的“目标仓证据”会出现版本错配。
- **建议：** 在实施门禁前把 SR-009 的设计依据、AC-009-04、§5.1 更新到 F06 v0.3.11 §4.1/§4.2（或登记明确的 v0.3.7→v0.3.11 crosswalk 与差异复评）；该更新可由后续治理提交完成，但必须早于任何外部实现授权。

## 5. 与 F06 §4.1、F05、F03、IPC、SR-009/SR-017 的一致性检查

| 对象 | 检查点 | 结果 |
|---|---|---|
| F06 §4.1 | 四键 payload、Create 无 discriminator、Update `n1MessageType`、continuation 双路、`n2SmInfoType` 字符串、Ext1 fail-closed、ack 身份 | 语义一致；§4.2 不改变 §4.1；§4.1 的“瞬时收到 obligation”与 SR-017 §7 冲突（R1-01） |
| F05 v0.4.19 §8–§10 | ack allowlist、`responseObligationId` 瞬时接收、slot 词汇、Ext1 continuation fail-closed、Create N1 必需性 | ack/slot 一致；F05 §9 支持瞬时接收，反证 SR017-H 的“不接收”（R1-01）；Create N1 必需性表述需与 §4.2.5 对齐（R1-04） |
| F03 v0.3.15 | Plugin Package/IPC 权责、Event 不携带 Skill/Run | 无冲突；未发现新增 Host 身份字段 |
| Plugin IPC v0.2.10 §5 | `ingress.event`/`ingress.ack`/`delivery.dispatch`/`delivery.result` 字段、ack 严格 allowlist、`delivery.result` 不回传 obligation/channel | 一致；SR017-H 与 `delivery.dispatch` 必含 obligation 冲突（R1-01） |
| SR-009 | AC-009-04 覆盖范围、T0 classifier、实现归属 | 实现归属正确；固定版本仍 v0.3.7（R1-10） |
| SR-017 | 自身 §2/§4/§5/§7/§9/§11 相互一致 | §5/§11.2 与 §7 冲突（R1-01）；§11.5 与 PR 正文门禁冲突（R1-09）；修订表列数错位（R1-08） |
| 固定 OpenAPI | 路径、operationId、requestBody、enum、contentId 归属 | 主要事实一致；两处表述不精确（R1-05） |
| 状态声明 | 不把设计闭合写成 READY/PASS | F06/SR-017/index 均保持 DRAFT、AC-017-02 FAIL/NOT_RUN；未发现虚报 READY/PASS；PR 正文“合入后授权实施”越过边界（R1-09） |

Markdown/结构附加检查：

- 相对链接：三份变更文件的相对 Markdown 链接目标均存在；F06 §4.2 anchor `#42-event-payloadschema-与-fixture-路径契约规范性` 与同仓既有 §4.1 anchor 生成规则一致。
- 表格列数：F06 §4.2 各表一致；SR 总索引一致；**SR-017 修订表不一致（R1-08）**。
- 代码围栏：新增 JSON 示例闭合；与仓库既有 ```json 用法一致。
- 行尾：`git diff --check` 仅报 SR-017 两行行尾双空格（硬换行用途），不作为整改项。

## 6. 结论

**NEEDS_REVISION**（不满足 APPROVE_FOR_READY 条件：存在 1 项 P1，且第 6 项未干净闭合）。

- **P0：** 无。
- **P1：** R1-01。
- **P2：** R1-02～R1-10（均不阻断本轮设计方向，但建议在合入前/实施门禁前处理）。
- **七项结论：** 第 1、2、3、4、5、7 项设计输入已落到规范文本；第 6 项在 F06/SR-017 §5/§11.2 的规则正确，但被 SR-017 §7 SR017-H 的旧表述反证，需修订后复评。
- **状态边界：** SR-017 整项仍 **DRAFT**；AC-017-02 仍 **FAIL/NOT_RUN**；本轮不批准 READY、不授权 `ca-openamsm-plugin` 实施、不合入 PR。
- **独立复评条件：** 修订 R1-01（及建议的 P2 中与实施门禁直接相关的 R1-09/R1-10）后，在本 PR 新 Head 上重新读取固定快照并复评；不以本轮结论替代后续轮次。

## 7. Follow-ups

1. **必修（阻断）：** 修正 SR017-H 的瞬时接收/不回传表述，并同步 F06 §4.2.8 的“不持有”措辞；补 ack/delivery 负例。
2. **合入前建议：** R1-02（身份字段 scope）、R1-03（Content-ID 归一化）、R1-04（requiredness 与 Create 无二进制正例）、R1-06（unsupported 分类与稳定拒绝类别）、R1-07（索引状态词汇）、R1-08（修订表列数）。
3. **实施门禁前建议：** R1-05（TS29571 pin 与 source 表述）、R1-09（PR 正文授权边界）、R1-10（SR-009 升级到 F06 v0.3.11）。
4. **后续设计增量（不在本轮阻断）：** 明确 N1 `0xCC`/`0xCD` 与 `PDU_RES_MOD_CFM`/`PDU_RES_NTY` 等已知值在本 Demo profile 的支持/拒绝边界；若 Modify E2E 需要 N1 完成，另立设计增量与 SR-009 子项，不得静默扩展 T0。

## 8. GitHub 记录

（待本轮评论提交后回读 databaseId/URL 并追加。）