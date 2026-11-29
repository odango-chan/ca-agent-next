# PR #139 Round 1 独立评审（SR-006 Resolver，Stage READY 模块 AC）

- **Review Round:** 1
- **Repository:** odango-chan/ca-agent-next
- **PR:** #139（OPEN / Draft；`feat(skills): add SR-006 resolver and exact continuation recovery (#93)`）
- **Base SHA:** `a7f900731f99acca00542fdc3aca1f07059ff45b`（main）
- **Head SHA:** `5a45a6829fd4cf3409dbcc30278db9f76c1ff3e6`（=`5a45a68`，已用 `git rev-parse HEAD` 核对）
- **Worktree:** `/private/tmp/ca-pr139-r1`（branch `review/pr139-r1`，reset 到 Head；评审前后 `git status --short` 为空）
- **Reviewer:** 独立子 Agent（fresh context，未参与实现）
- **Python:** `/Users/xiaotuanzi/ConnectionAgent/ca-agent-next/.venv/bin/python`，CPython 3.14.6
- **Scope:** SR-006 阶段 READY 模块 AC-006-01/02/03/04/06/07（AC-006-05 不在本轮）

## 独立性声明

评审者未参与 PR #139 的实现或测试编写，独立读取 PR #139 body/discussion、Issue #93、SR-006 §4/§5、F02 §6/§6.1/§8，并独立编写对抗探针（位于 `/private/tmp/pr139-probes/`，未进入仓库）。除本评审产物外未修改任何产品代码或测试。

导入解析证明（cwd = worktree，`PYTHONPATH=/private/tmp/ca-pr139-r1/src`）：

```text
resolver file: /private/tmp/ca-pr139-r1/src/ca_agent_next/skills/resolver.py
skills pkg:    /private/tmp/ca-pr139-r1/src/ca_agent_next/skills/__init__.py
python:        3.14.6
```

## 范围与 Delta

`git diff --name-status a7f9007..5a45a68`（Head 含一次 main 合并）：

```text
M  src/ca_agent_next/skills/__init__.py   (+86/−5，仅追加公开导出)
A  src/ca_agent_next/skills/resolver.py   (1457 行)
A  tests/test_resolver.py                 (1430 行，43 tests)
```

产品增量与 PR 声明一致：Resolver 实现、导出、测试。无其他产品/配置/锁文件改动；未触碰 Importer/Catalog 产品代码（`a7f9007` 即 PR #138 合并后的 main，含 Catalog 容器子类加固 `a6bf131`）。

## 必跑证据

| 命令 | 结果 |
|---|---|
| `python -m unittest discover -s tests -p test_resolver.py -v` | **43/43 OK**，failures=0 errors=0 skipped=0，exit 0 |
| `python -m unittest discover -s tests -p test_catalog.py` | **43/43 OK**，exit 0（回归无变化） |
| `python -m unittest discover -s tests -p test_importer.py` | **124/124 OK**，exit 0（回归无变化） |
| `python scripts/unittest_gate.py --output-dir /private/tmp/ca-pr139-r1-gate` | **total 601/601**；host 52/52、plugin 93/93、review-context 86/86；failures/errors/skips/loader_errors 全 0；`overall_exit_code=0` |
| `python -m compileall -q src tests` | exit 0 |
| `gh pr view 139 --json headRefOid,statusCheckRollup` | `headRefOid=5a45a68…`；全部 check SUCCESS，2 个 Bootstrap Policy Check 为 SKIPPED（按设计）；含 `Trusted SR-003 SHA provenance`、ubuntu 3.12 / windows 3.14.6 Module tests、Python Toolchain/Lock、Review Context |
| `git status --short` | 空（干净） |

Gate stderr 出现 `TRUSTED_SHA_FAIL_CLOSED: ValueError: MERGE_GROUP_NOT_QUALIFIED`：这是 SR-003 溯源脚本在本地非 merge-group 上的**预期 fail-closed**（`scripts/verify_sr003_provenance.py:31,104`；`tests/test_trusted_provenance.py:56` 正是断言该 reason），不改变 gate 的 601/601 与 exit 0；远端 `Trusted SR-003 SHA provenance` 为 SUCCESS。

## 对抗探针（独立编写，非复跑仓库测试）

探针共三组：`probe.py`（42 项结构/敌意输入）、`probe2.py`（修正模型调用时序后的精确复验）、`probe3.py`（并发边界）。

| 探针 | 预期 | 实测 |
|---|---|---|
| `EventEnvelope`/`EventArtifact`/`ContinuationRequest` 子类 | 明确拒绝 | `RESOLVER_EVENT_INVALID` / `RESOLVER_EVENT_INVALID` / `RESOLVER_CONTINUATION_INVALID` ✔ |
| payload 含 `object()` / NaN / bytes / 非 str key | 明确拒绝 | 均 `RESOLVER_EVENT_INVALID` ✔ |
| 非法身份（前后空白、NUL、空 protocol） | 明确拒绝 | 均 `RESOLVER_EVENT_INVALID` ✔ |
| 重复 Artifact slot | 明确拒绝 | `RESOLVER_EVENT_INVALID` ✔ |
| 8 线程同一 Event 并发 | 一次选择、一个 Run、同一对象 | 8/8 同对象，`ids.calls=1`，`sel.calls=0`（explicit true 直接绑定），`runs=1` ✔ |
| 8 线程不同 logical ID 并发 | 8 个独立 Run | 8 BOUND，8 个不同 run_id ✔ |
| 并发同一 ID 不同内容 | 1 个赢家 + 其余冲突，1 个 Run | 1 BOUND + 5 `EVENT_IDENTITY_CONFLICT`，`ids.calls=1`，`runs=1` ✔ |
| 并发同 correlation 不同 ID | 1 绑定 + 其余 correlation 冲突 | 1 BOUND + 5 `EVENT_CORRELATION_CONFLICT`，`runs=1` ✔ |
| 被拒绝的 continuation | 不消费 Wait、不改 revision、后续合法消息仍可恢复 | `revision=0`，`after is run`，后续 accepted=True ✔ |
| 伪造 identity（普通 str） | `IDENTITY_MISMATCH`，零 mutation | 拒绝且 `runs`/`ids.calls` 不变 ✔ |
| ended 后 duplicate replay | 返回原结果，不改 ended 状态 | `replay is first`，仍 ended ✔ |
| provider 返回 `SchemaQualification`/`WhenEvaluation`/`SelectionDecision`/`RunFacts` 子类 | `PROVIDER_INVALID` | 均为 `RESOLVER_PROVIDER_INVALID` ✔ |
| model 返回 int/空/未知/None skill_id | 明确拒绝、零 Run | `MODEL_SELECTION_INVALID` / `OUTSIDE_CANDIDATES`，`ids.calls=0` ✔ |
| model 抛异常 | `MODEL_FAILED`、零 Run | ✔ |
| event type 变化后恢复原内容 | 冲突零新 Run，再重放仍原结果 | ✔ |
| continuation 全程 | 零 provider 调用 / 零重选 | 调用计数前后 `(1,1,1,1,1)` 不变 ✔ |
| 敌意 `str` 子类（always-eq + 常量 hash）作 event ID | 不同 logical ID 独立 | **两个不同 ID 折叠为同一 `_EventRecord`，第二个返回 run-1，`ids.calls=1`**（R1-01） |
| 敌意 `str` 子类 `__len__` 返回 1 的 5000 字符 ID | 超长拒绝 | **被接受并 BOUND**（R1-01） |
| 敌意 `str` 子类作 continuation `skill_id`（内容为 FORGED-SKILL） | `IDENTITY_MISMATCH` | **`accepted=True`，`CONTINUATION_RESUMED`**（R1-01） |
| 敌意 `str` 子类作 model 返回 ID（集合外文本） | `OUTSIDE_CANDIDATES` | **绑定为 skill-a**（R1-01） |
| 敌意枚举（hash/eq 匹配但 `==` 常量不成立） | 未知 kind/state 拒绝 | **未知 Schema kind 被当作合格（when 被调用）；未知 when state 当作 true；未知 decision kind 当作 SKILL 绑定**（R1-01） |
| 敌意 `Mapping`（`items()` 抛 RuntimeError） | 仅 `ResolverError` | **`RuntimeError` 逃逸**（R1-01/R1-02） |
| `tuple` 子类作 artifacts（带计数 `__iter__`） | 迭代前拒绝（`a6bf131` 约定） | **被接受，`__iter__` 被调用 2 次（校验 + 规范化）**（R1-01） |
| schema/when/facts/ids provider 抛 `ValueError` | 仅 `ResolverError`（模块 docstring） | **`ValueError` 逃逸**；仅 model 端口被包装（R1-02） |
| 失败事件（provider 抛错）后状态 | 不新增 Run、不改前序 Run | `runs`/`ids.calls` 不变；失败事件不写 dedup record，重试可一次成功 ✔（状态 fail-closed） |
| 空 Catalog | 澄清、零 provider/零 dispatch | `CLARIFICATION`，schema/when/model/facts 全 0，`ids.calls=0` ✔ |

## 逐 AC 结论（仅模块 AC）

| AC | 结论 | 依据 |
|---|---|---|
| AC-006-01 | **PASS** | `resolve_new_event` 在锁内先查 `(protocol_identity,event_id)` 记录；摘要覆盖 event.type/payload/business_metadata/artifact 字节（`resolver.py:667-711`）；同内容返回同一 outcome 对象、零新 provider/Run；payload/metadata/artifact bytes/event type 变化均 `EVENT_IDENTITY_CONFLICT` 且原记录不变（`resolver.py:926-959`）；不同 ID、不同协议身份独立；并发同 ID 只选择一次。测试 `test_resolver.py:293-500`（8 项） |
| AC-006-02 | **PASS** | 先对 generation 全量做 Schema 资格，再进入 when 循环（`resolver.py:969-1050`）；REJECTED 记录 Skill 诊断并 `continue`，不参与 when/语义；断言顺序测试 `test_resolver.py:558-590` |
| AC-006-03 | **PASS** | 仅 `TRUE` 入 explicit；`FALSE`/`ERROR` 只入 diagnostics；`ABSENT` 才入 semantic；显式集合优先（`resolver.py:1003-1089`）；单个 true 直接绑定、零模型调用；false/error 不回流语义集合（`test_resolver.py:702-744`） |
| AC-006-04 | **PASS** | 多个 true 时请求仅含精确 true 集合（排序稳定）；返回集合外/未知/空 ID 分别 `MODEL_SELECTION_OUTSIDE_CANDIDATES`/`MODEL_SELECTION_INVALID`/`MODEL_SELECTION_EMPTY`，零 Run（`resolver.py:1091-1173`；`test_resolver.py:763-835`） |
| AC-006-05 | **BLOCKED** | 正式 1.6.0 typed input / CheckedExpr / DescriptorSet / Python CEL 未发布；本阶段 when/Schema 由注入 fixture 提供，不冒充真实 CEL。PR 未声称覆盖 |
| AC-006-06 | **PASS** | 仅 `(protocol_identity,correlation_id)` 查找（`resolver.py:1310-1320`）；Run/Skill/generation/Node/Wait 均取原 Run 与固定 generation（`1383-1389`）；五字段逐项校验；ended/未 Wait/Wait 已消费/错 correlation 分别稳定拒绝；合法重复返回原结果；全程零 provider 调用（`test_resolver.py:1046-1430`，12 项） |
| AC-006-07 | **PASS** | 无候选 → `CLARIFICATION`（不派发）；无 `fallback`/`generic`/`dispatch`/`tool_registry` 面；模型 `CAPABILITY` → `MODEL_CAPABILITY_DENIED`；模型失败 → `MODEL_FAILED`（`resolver.py:1071-1089,1138-1155`；`test_resolver.py:836-909`） |

**整项 SR-006 仍为 DRAFT。**本结论只覆盖上述模块 AC，不涉及 AC-006-05、系统 EX-09/10/19/24、Runtime 主循环接入或真实 Assurance/CEL 互操作。

## Findings

### P0
无。

### P1
无。

### P2

**R1-01（P2）Resolver 输入/Provider/枚举校验用 `isinstance`/`in`/`==`，未采用仓库刚合入的“精确内建类型”约定，敌意 `str`/`Mapping`/`tuple` 子类可绕过校验。**

- 位置：`resolver.py:505-535`（`_require_text` 用 `isinstance(value,str)`；`len()` 受子类 `__len__` 影响）、`605-664`（payload/artifacts 用 `Mapping`/`tuple` 的 `isinstance`）、`538-602`（`_canonical_json_value` 接受 `Mapping`/`list`/`tuple` 子类）、`981/1018/1131`（枚举 kind/state 用 `frozenset` 成员判断 + `==`）、`1158-1172`（模型 `skill_id` 仅 `isinstance` + `in`）、`1346-1364`（continuation 五字段用 `!=`）、`886`（catalog 用 `isinstance`）。
- 实测影响（见探针表）：
  1. always-eq/常量 hash 的 `str` 子类使**两个不同 event ID 折叠为同一 Run**，违反 AC-006-01“不同逻辑 ID 独立”；
  2. `__len__` 说谎的超长 ID 通过 `EVENT_MAX_IDENTITY_LENGTH`；
  3. 伪造 skill 身份的 continuation 被 **accepted**，绕过 AC-006-06“冲突身份拒绝”；
  4. 集合外模型 ID 被子类等价强制为集合内 ID，绕过 AC-006-04“集合外明确拒绝”；
  5. 未知 Schema kind 被当作合格并继续求值 when；未知 when state 当作 true；未知 decision kind 当作 SKILL；
  6. 敌意 `Mapping.items()` 抛出的 `RuntimeError`、`tuple` 子类的 `__iter__` 未被前置拒绝（与 `a6bf131` 对 Catalog 的“迭代前拒绝状态化容器”相反，且校验与规范化两次迭代之间内容可漂移）。
- 非阻断理由：上述路径均需在进程内构造自定义 dunder 的 Python 对象；SR/F02 的正式输入是 JSON 派生普通类型，43 项测试与 601 gate 全通过；未产生候选集合之外的 Skill 绑定，未产生额外 dispatch；同类别在 PR #138 被明确评为 P2（R1-01/R2-01/R2-02/R3-02）并以后续加固关闭。
- 建议：`_require_text` 改 `type(value) is str`；容器按场景改精确 `tuple`，或在进入校验前深拷贝/冻结；枚举字段加 `type(x) is str and x in ...`；模型 `skill_id` 加 `type is str`；补与 `test_catalog.py` 对称的子类负例（含“`__iter__` 计数为 0”断言）。

**R1-02（P2）非 model Provider 的异常未收敛为 `ResolverError`，与模块自述的“唯一公开异常类型”不符。**

- 位置：`schema_qualifier.qualify`（`resolver.py:974`）、`when_evaluator.evaluate`（`1008`）、`run_facts.bind`（`1186`）、`run_ids.new_run_id`（`1210`）均无异常包装；仅 `selection_model.select` 被 `try/except Exception` 转为 `MODEL_FAILED`（`1116-1124`）。
- 实测：四类 provider 各抛 `ValueError` 均原样逃逸；敌意 payload Mapping 的 `RuntimeError` 亦逃逸。模块 docstring `159-165` 声明 `ResolverError` 为“唯一公开异常类型”，且 Provider 违约应 fail-closed。
- 状态安全性：异常路径不新增 Run、不写 `_events` 记录、不改 generation/Wait，实际仍 fail-closed；因此定 P2 而非 P1（对照 PR #133 的 P1 是产品输入可达且 SR 明示“所有失败路径抛 SkillImportError”）。
- 建议：包装四类 adapter 调用为 `RESOLVER_PROVIDER_INVALID`（保留 `type(exc).__name__` 诊断），或明确文档化为“adapter 异常由调用方处理”，并补负例。

**R1-03（P2）PR body 证据表数字与 Head 实跑不一致。**

- PR body“验收证据（Head `5a45a68`）”写 `test_catalog.py` **36/36**；Head 实跑为 **43/43**（Head 已含 `a6bf131` 新增的 7 项 Catalog 测试，且 `5a45a68` 提交说明本身写的是 catalog 43/43）。其余 resolver 43/43、importer 124/124、gate 601/601 与实测一致。
- 仅证据表准确性问题，无代码影响；因不得编辑 PR body，需在讨论区/后续 body 更新中更正。

## 重复 vs 已结束 Run 的优先级（任务要求核对）

实现与文档（`resolver.py:1301-1304`、`1322-1339`）选择 **receipt-first**：同一 `message_id` + 同一规范化内容的已接受消息，即使 Run 已 `ended`，仍返回**原结果**；仅“新消息”在 ended 时返回 `CONTINUATION_RUN_ENDED`。测试 `test_ac_006_06_ended_run_rejects_new_message_but_replays_receipts`（`test_resolver.py:1213`）明确锁定该顺序。

对照 SR-006 §5 AC-006-06 与 F02 §6：“消息夹带冲突身份、错 correlation 或已结束 Run 则拒绝，合法重复按原结果幂等应答，迟到消息隔离”。SR 把“已结束 Run”与“合法重复”并列但**未规定二者同时成立时的优先级**，因此**不构成文字矛盾**。且 receipt-first 是幂等投递的正确语义：若 Run 结束后同一投递的应答从 accepted 变为 rejected，客户端重试将得到不一致结果。建议 SR 后续显式写明该优先级（非阻断）。

## Follow-ups / 观察（非阻断）

- **O-1**：建议 SR-006 §5 显式登记“已接受消息的重放优先于 ended 判定”，避免后续实现分歧。
- **O-2**：`SkillSelectionRequest` 只含 `catalog_generation/event_type/reason/candidates`，不含 Event 内容（`test_selection_request_carries_no_typed_input` 断言无 payload/typed_input）。AC-006-04 的显式消歧不需要内容；但 AC-006-05（BLOCKED）的“直接文本 hello → 模型候选恰为 B”将需要明确的事件内容契约。属 AC-006-05 后续设计，不作为本轮缺陷。
- **O-3**：F02 §6.1 要求“所有选择动作记录 eventId、Catalog generation、最终 Skill ID、候选集合与拒绝原因”；`ResolutionOutcome` 暴露 generation/skill/code/diagnostics，但不含 eventId 与本次实际候选集合，拒绝时调用方无法从结果重建“候选集合”。建议 Runtime 接入时补结构化审计（或在 outcome 增加只读字段）。
- **O-4**：新 Event 若 correlation 已被其他 Run 占用，Resolver 直接 `EVENT_CORRELATION_CONFLICT`（`resolver.py:942-956`），比 SR 文字更严格。这是保证 continuation 查找无歧义的 fail-closed 选择，且已测试；建议与 Runtime 的 correlation 生成契约对齐（若 correlation 是会话级而非事件级，需重新确认）。
- **O-5**：`MODEL_FAILED` 结果会写入 `_events` 并永久幂等复用（同 ID 重试不再调用模型），而 provider 抛异常则不写记录、可重试；两种失败的重试语义不一致。建议明确“可重试失败”与“终态拒绝”的分类。
- **O-6**：`resolve_new_event`/`resolve_continuation` 全程持有实例 `RLock`，包含外部 provider/模型调用（`resolver.py:928,1311`）。正确性上保证单次选择，但 Runtime 集成时模型调用会串行化新 Event 与 continuation；建议后续评估锁粒度。
- **O-7**：事件 payload 未被快照（`frozen` dataclass 只冻结字段引用），摘要计算后、provider 求值前若调用方并发修改同一 Mapping，会出现“摘要内容 ≠ 实际选择内容”的 TOCTOU。属调用方责任，建议文档化“EventEnvelope 内容在 resolve 期间不得变更”。

## 结论

**APPROVE_FOR_READY**（仅 SR-006 阶段 READY 的模块 AC-006-01/02/03/04/06/07）

- 0 P0 / 0 P1 / 3 P2（R1-01 防御纵深、R1-02 异常收敛、R1-03 证据表数字）。
- P2 均不阻断：正式输入（JSON 派生普通类型）下 43/43 与 601/601 全通过；未出现候选集合外绑定或额外 dispatch；同类别在 PR #138 评为 P2。
- 边界：AC-006-05 BLOCKED；整项 SR-006 仍 DRAFT；不声称系统 EX、Runtime 主循环或真实 Assurance/CEL 互操作。

> 若项目将 `EventEnvelope`/Provider 构造视为**不可信跨信任域边界**（例如允许第三方 Plugin 直接构造），则 R1-01/R1-02 应升级为 P1，需在合并前改为精确类型并收敛异常；按当前仓库对 PR #138 的定级，本轮保持 P2。

## 发表记录（PR 评论）

- **类型：** 新建 top-level comment（未编辑/删除既有评论，未修改 PR body）
- **databaseId：** `7254635219`
- **URL：** https://github.com/odango-chan/ca-agent-next/pull/139#issuecomment-7254635219
- **GraphQL 回读：** 通过 `repository.pullRequest(number:139).comments(last:10)` 按隐藏标记
  `<!-- review:PR-139:round-1:5a45a68 -->` 回读 author=`odango-chan`、bodyLength=3217，
  databaseId 与 REST 返回的 issue comment id 一致。
- **产物提交：** `1f354ea7c84b4d104dc62d090883ab269b9906f6`（本轮首次 push）；本发表记录为
  该提交之后的追加提交。
- **分支：** `review/pr139-r1`（`origin` 同名分支）；仅含 `reviews/PR-139/round-1-5a45a68.md`，
  未修改产品代码/测试，未合并、未标记 ready。
