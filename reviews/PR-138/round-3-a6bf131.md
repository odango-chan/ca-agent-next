# PR #138 Round 3 独立评审

- **Review Round:** 3（独立上下文，未参与实现；本轮从 fixed snapshot 重新取证，不复用实现者或既往评审的结论作为通过依据）
- **Repository:** odango-chan/ca-agent-next
- **PR:** #138 `fix(skills): revalidate catalog front matter and exact skill IDs (#93)`
- **Base SHA:** `603ec566e83ff7da45fba334d70034587486769f`（main）
- **Head SHA:** `a6bf131fb20d7d62fc8d952a7426dce1f7255369`（`git rev-parse HEAD` 实核；前 7 位 `a6bf131`）
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，fresh context）
- **Worktree:** `/private/tmp/ca-pr138-r3`，branch `review/pr138-r3`
- **Review scope:** PR #138 全量 delta `603ec56..a6bf131`（`catalog.py` +106/−85、`importer.py` +14/−5、`tests/test_catalog.py` +233/−0），Round 3 增量 `67a815b..a6bf131`（`catalog.py` +19/−13、`tests/test_catalog.py` +67/−0），PR #135 Round 3 结论，Round 1/2 评审评论 [#7254213348](https://github.com/odango-chan/ca-agent-next/pull/138#issuecomment-7254213348) / [#7254370351](https://github.com/odango-chan/ca-agent-next/pull/138#issuecomment-7254370351)，SR-005 §5/§5.1，F02 v0.4.5 §5，以及 Importer 的权威 Front Matter/YAML 实现。
- **独立性声明：** 本轮只依据 fixed snapshot、仓库规范与自行编写/运行的探针。所有探针位于 `/private/tmp/`（`probe_pr138_r3.py`、`probe_base_resource.py`、`probe_base_metaclass.py`、`probe_dict_subclass.py`、`probe_name_matrix.py`），未写入仓库；未修改产品代码、测试、PR body、标签或既有评论。所有关闭/残留判断均来自本目录下可复现的实测输出。

## 1. 结论先行

- **R2-01（有状态 `tuple` 子类绕过驻留复制后被 `isinstance` 校验接受）：CLOSED。** `scripts`/`resources`/`exposed_system_capabilities` 三处容器校验均已改为精确 `type(...) is tuple`；有状态 `tuple` 子类在**任何迭代/取值/`len`/`hash`/`contains`/`bool` 调用发生前**被拒绝，类级计数器全部为 0；一个若被迭代就返回未校验 `ScriptEntry` 的“毒 tuple”同样被拒绝且迭代计数为 0；generation 与可见集合保持不变。普通 `tuple` 内的 `ScriptEntry` 子类、snapshot 中不存在的 `file` 路径均仍被拒绝。
- **R2-02（ScriptEntry 字段接受 `str` 子类）：CLOSED（限上报的 ScriptEntry 六字段）。** `script_id`/`file`/`entrypoint`/`purpose`/`input_schema`/`output_schema` 对 always-eq、raising-`__eq__`/`__ne__`、raising-`__hash__`、raising-`__len__`/`strip` 的 `str` 子类全部在类型检查阶段以 `CATALOG_CANDIDATE_INVALID` 拒绝；恶意方法调用计数为 0；manifest 对账绕过尝试未进入比较；普通 `str` 与 manifest 不一致仍被拒绝；`skill_id` 子类回归检查通过。
- **R2-03（非字符串 `__dict__` 键导致 `sorted` 泄漏）：CLOSED（限上报的 `sorted(unknown)` 向量）。** `int` 键、raising-`__eq__`/`__lt__` 对象键、混合键、`str` 子类键均只产生 `CatalogError`，恶意 `__eq__`/`__lt__` 调用计数为 0；raising-`__hash__` 键在插入 `__dict__` 时即失败，因此不可从 `activate` 到达。**但**本轮修复新引入 `type(name).__name__` 访问，见新 P2 **R3-02**。
- **新发现（均为 P2，非阻断）：**
  - **R3-01（P2，既存）：** `_validate_resources` 在精确类型检查之前执行 `path == _SKILL_MD_PATH`；`ResourceEntry.path` 的 `str` 子类可让 `__eq__` 被调用，raising-`__eq__` 会让 `RuntimeError` 逃逸 `activate`。Base `603ec56` 可同样复现，非本 delta 引入；无校验绕过、generation 不变。
  - **R3-02（P2，本 Head 新引入的回归）：** `_check_candidate_identity` 对非字符串键执行 `type(name).__name__`，该属性访问落在攻击者可控的类/元类上。单一非字符串键、元类对 `__name__` 抛异常时，Head 泄漏 `RuntimeError`（Base `603ec56` 对同一输入返回 `CatalogError`）；非 `str` 的 `__name__` 与另一键混合时 `sorted` 亦会泄漏。无校验绕过、generation 不变。
- **Verdict: APPROVE_FOR_READY**（0 P0 / 0 P1 / 2 P2）。R2-01/R2-02/R2-03 在各自上报向量上真实关闭；两项残留均只影响“恶意直注 candidate 的异常类型契约”，不改变校验结果、generation 或可见集合，属于明确的非阻断 follow-up。SR-005 整项仍 **DRAFT**；AC-005-02/05 与 Schema-only 仍 **BLOCKED**，本评审不改变该状态。

## 2. 快照与独立取证

```text
$ git rev-parse HEAD
a6bf131fb20d7d62fc8d952a7426dce1f7255369
$ git rev-parse 603ec56
603ec566e83ff7da45fba334d70034587486769f
$ git status --short        # 写 artifact 前
（空）
$ PYTHONPATH=/private/tmp/ca-pr138-r3/src python -c "import ca_agent_next.skills.catalog as c, ca_agent_next.skills.importer as i; print(c.__file__); print(i.__file__)"
/private/tmp/ca-pr138-r3/src/ca_agent_next/skills/catalog.py
/private/tmp/ca-pr138-r3/src/ca_agent_next/skills/importer.py
```

Python 为 `/Users/xiaotuanzi/ConnectionAgent/ca-agent-next/.venv/bin/python`，版本 **3.14.6**（uv 不可用，直接解释器运行）。

## 3. Delta 摘要

`67a815b..a6bf131`（本轮增量）：

1. `catalog.py`：`_validate_scripts`/`_validate_resources`/`_validate_capabilities` 的容器判断统一改为精确 `type(...) is tuple`；`scripts` 的 `script_id`/`entrypoint`/`purpose` 与 `_check_relative_snapshot_path` 的路径改为精确 `type(...) is str`（`file`/`inputSchema`/`outputSchema` 共用该路径函数）。
2. `catalog.py`：`_check_candidate_identity` 先从 `vars(candidate)` 取出键列表，按精确 `str` 分类；非 `str` 键记录 `type(name).__name__` 并以 `CATALOG_CANDIDATE_INVALID` 拒绝，避免 `sorted(unknown)` 直接比较异质键。
3. `tests/test_catalog.py`：新增 `test_stateful_tuple_subclasses_are_rejected_before_iteration`、`test_script_entry_string_fields_require_exact_builtin_types`、`test_non_string_instance_field_names_are_rejected_without_leak`（+67 行）。

`603ec56..a6bf131`（累计）：Round 1 的 Front Matter 权威复核（复用 Importer `_validate_front_matter`/`_load_yaml`、五字段精确类型）、Round 2 的 YAML 同源与精确类型、本轮容器/字段精确类型；`importer.py` 仅新增可选 `yaml` 注入点，默认路径行为不变。

## 4. Round 2 P2 关闭表（独立探针证据）

探针统一做法：真实临时目录 + 真实 `SkillImporter.import_package` 造 minimal/full candidate，再用 `dataclasses.replace` 直注恶意对象；断言 `CatalogError.code == CATALOG_CANDIDATE_INVALID`、generation 与可见集合不变；恶意方法用类级计数器计数。

### 4.1 R2-01 — 有状态 `tuple` 子类：CLOSED

`StatefulTuple(tuple)` 同时覆盖 `__iter__`/`__getitem__`/`__len__`/`__hash__`/`__contains__`/`__bool__`，每项计数：

| 注入位置 | 结果 | 恶意方法调用计数 |
|---|---|---|
| `scripts = StatefulTuple(full.scripts)` | `CATALOG_CANDIDATE_INVALID`，gen=0，可见集合为空 | `{'iter':0,'getitem':0,'len':0,'hash':0,'contains':0,'bool':0}` |
| `resources = StatefulTuple(full.resources)` | 同上 | 同上全 0 |
| `exposed_system_capabilities = StatefulTuple(...)` | 同上 | 同上全 0 |
| 毒 tuple：若迭代则返回 `ScriptEntry(file='scripts/evil.py')` | 同上；`iterations == 0` | 0 |
| 普通 `tuple` 内 `ScriptEntry` 子类 | `CATALOG_CANDIDATE_INVALID`，gen=0 | — |
| 普通 `tuple` 内 `file='scripts/evil.py'`（不在 snapshot） | `CATALOG_CANDIDATE_INVALID`，gen=0 | — |
| `metadata`/`allowed_tools` 外层有状态 tuple | `CATALOG_CANDIDATE_INVALID`，gen=0 | 全 0 |

**判定：** 精确类型检查位于复制与校验之前，子类对象既未被复制、也未被迭代，**没有任何未校验条目进入 generation**。Round 2 指出的回归（Base `603ec56`/`2a07999` 会把容器规范化为普通 tuple，`67a815b` 的 `isinstance` 则不会）在 Head 上不再是绕过路径：子类在复制/校验前即被拒绝。

### 4.2 R2-02 — ScriptEntry 六字段 `str` 子类：CLOSED（上报字段）

对每个字段分别注入 always-eq（含不同内容，企图伪造 manifest 对账）与 raising-`__eq__`/`__ne__`/`__hash__`/`__len__`/`strip` 的 `str` 子类：

| 字段 | 用例 | 结果 | 恶意调用 |
|---|---|---|---|
| `script_id` | always-eq / raising | `CATALOG_CANDIDATE_INVALID`，gen=0 | `[]` |
| `file` | `'scripts/not-in-snapshot.py'` always-eq / raising-hash | 同上 | `[]` |
| `entrypoint` | `'other_entrypoint'` always-eq / raising | 同上 | `[]` |
| `purpose` | `'transform'` always-eq / raising | 同上 | `[]` |
| `input_schema` | `'schemas/not-there.schema.yaml'` always-eq / raising | 同上 | `[]` |
| `output_schema` | `'schemas/not-there.schema.yaml'` always-eq / raising | 同上 | `[]` |

补充：

- `skill_id` 的 `str` 子类（Round 1 R3-02 回归检查）：`CATALOG_CANDIDATE_INVALID`，恶意方法 0 次。
- manifest 对账绕过：entrypoint 用 always-eq 子类、内容与 manifest 不同——在类型检查阶段即拒绝，`__eq__`/`__ne__` 未被调用，未进入逐字段比较。
- 对照：普通 `str` 的 entrypoint 与 manifest 不一致仍被拒绝（`CATALOG_CANDIDATE_INVALID`），说明 manifest 对账未被弱化。
- 相邻能力字段：capabilities 的 raising-`__hash__`/`__eq__` `str` 子类元素同样在类型检查阶段拒绝，恶意方法 0 次。

**判定：** 上报的 ScriptEntry 六字段全部改为精确 `str` 后，manifest 比较只能看到内建 `str`，子类 `__eq__`/`__hash__` 不再参与；上报向量关闭。

> **范围说明：** 资源路径是相邻但不同的字段，不在 R2-02 上报的 ScriptEntry 列表内；其残留见 **R3-01**。

### 4.3 R2-03 — 非字符串 `__dict__` 键：CLOSED（上报 `sorted(unknown)` 向量）

| 输入 | 结果 | 恶意方法调用 |
|---|---|---|
| `forged.__dict__[1] = "unexpected"` | `CATALOG_CANDIDATE_INVALID`，gen=0 | — |
| 自定义对象键（hash 可用、`__eq__`/`__ne__`/`__lt__`/`__gt__` 抛异常） | 同上 | `{'hash':0,'eq':0,'lt':0}` |
| `1` + `object()` + 未知 `str` 键混合 | 同上 | — |
| `str` 子类键（内容为合法字段名、always-eq） | 同上 | — |
| raising-`__hash__` 对象键 | 在 `__dict__` 插入时即抛异常，**无法从 `activate` 到达** | — |

**判定：** 上报的“`sorted(unknown)` 比较异质键导致 `TypeError`/自定义 `__lt__` 泄漏”机制已消除：`sorted` 现在只接收类型名字符串（正常类型下为内建 `str`），上报的 `int`/raising-eq/lt 键均只产生 `CatalogError`。**但**新的类型名提取路径引入回归，见 **R3-02**。

## 5. 新发现

### R3-01（P2，非阻断，既存）— `ResourceEntry.path` 在类型检查前参与 `==` 比较

`_validate_resources` 的顺序是 `path = resource.path` → `if path == _SKILL_MD_PATH` → `_check_relative_snapshot_path(path, ...)`（后者才做精确 `type(path) is str`）。因此 `ResourceEntry.path` 的 `str` 子类会在类型检查前被调用 `__eq__`：

| 输入 | Head 实测 | Base `603ec56` 实测 |
|---|---|---|
| `path` 为 always-eq `str` 子类 | `CATALOG_CANDIDATE_INVALID`（误报为 “must not include SKILL.md”），但 `__eq__` 被调用 1 次 | 同样调用 `__eq__` |
| `path` 为 raising-`__eq__` `str` 子类 | **`RuntimeError` 逃逸 `activate`**，gen=0 | **`RuntimeError` 逃逸**，gen=0 |

- 影响：破坏“Catalog 唯一失败类型为 `CatalogError`”的契约；**不产生校验绕过**（子类在后续 `_check_relative_snapshot_path` 会被拒绝），不改变 generation/可见集合。
- 归因：Base 源码同一顺序（`git show 603ec56:...catalog.py` 的 `_validate_resources` 同样先 `path == _SKILL_MD_PATH`），故为既存缺口，不是本 PR 引入。
- 建议修复：把路径精确类型检查移到 `path == _SKILL_MD_PATH` 之前（或在比较前先做 `type(path) is str` 守卫），并为资源路径新增 raising-eq 负例。

### R3-02（P2，非阻断，本 Head 新引入的回归）— `type(name).__name__` 仍是攻击者可控属性访问

`_check_candidate_identity` 用 `type(name).__name__` 生成 `nonStringFieldTypes`。`type(name)` 是一个类对象，其元类可覆盖 `__getattribute__`，或把 `__name__` 定义为返回非 `str` 的属性：

| 输入（单一非字符串键） | Head `a6bf131` | Base `603ec56` |
|---|---|---|
| 元类 `__getattribute__` 对 `__name__` 抛 `RuntimeError` | **`RuntimeError` 逃逸**，gen=0 | `CatalogError`（`CATALOG_CANDIDATE_INVALID`），gen=0 |
| 元类 `__name__` 返回非 `str`（单键） | `CatalogError`（`sorted` 单元素不比较） | `CatalogError` |
| 非 `str` `__name__` + 另一非字符串键 | `sorted` 比较时 `RuntimeError` 逃逸 | `sorted` 比较时 `TypeError` 逃逸（旧向量） |

- 影响：同一“非字符串键不得泄漏非 `CatalogError`”的目标仍存在可达缺口；**不产生校验绕过**，generation/可见集合不变。
- 归因：Base 对“单一元类 `__name__` 抛异常”的键返回 `CatalogError`；Head 新增的 `type(name).__name__` 使其泄漏，属本 Head 引入的回归。混合键场景 Base 亦泄漏（旧 R2-03 向量），Head 只是换了异常类型。
- 建议修复：用不触发攻击者代码的方式提取类型名（例如对 `type(name).__name__` 包 `try/except BaseException` 并回退到常量 `"<non-string>"`），或把整个 `_check_candidate_identity` 的字段分类包进统一异常归一化；新增元类/非 `str` `__name__` 负例。

### 附加观察 O3-01（不计入 P2 门槛，非阻断）

伪造 candidate 后以 `object.__setattr__(candidate, "__dict__", HostileDict(...))` 替换实例字典（`HostileDict.__iter__` 抛异常）时，`list(vars(candidate))` 会让 `RuntimeError` 逃逸。Head 与 Base `603ec56` 均可复现（既存），且需要攻击者直接改写实例字典（比“注入一个非字符串键”更强），不构成本轮 R2-03 的回归，也不产生校验绕过；建议作为后续防御纵深项记录，而不是本轮阻断项。

## 6. 回归、过严性与 Importer 行为

- **正例仍激活：** minimal（SKILL.md-only）与 full（license/compatibility/metadata/allowed-tools/scripts/schemas/resources）同时激活，generation=1，`skill_ids() == ('full-skill','minimal-skill')`，全部字段与 snapshot 字节逐项一致；第二个 full 包单独激活 generation=1。另以真实 predicate 包（`purpose='predicate'`、`output_schema=None`、含 evidence projection 的 inputSchema）验证：正常激活 generation=1，`purpose` 与 `None` 原样驻留。
- **失败不改变状态：** 在已有 generation=1 的 Catalog 上注入 `file='scripts/evil.py'` 的 candidate，抛 `CatalogError` 后 generation 仍为 1，驻留 candidate 的完整签名不变；首轮失败时 generation 保持 0、可见集合为空。
- **源对象隔离：** 激活后 `object.__setattr__` 篡改源 candidate 的 `description`/`scripts[0].file`，驻留内容不变。
- **不过严：** 真实 Importer 产出的 candidate 全部为内建类型（实测：`scripts`/`resources`/`exposed_system_capabilities`/`metadata`/`allowed_tools` 为 `tuple`，所有 ScriptEntry 字段为 `str`，metadata pair 为 `tuple[str, str]`，`byte_length` 为 `int`，`has_assurance` 为 `bool`），因此精确类型检查不会拒绝合法包。精确类型是 Catalog 直注路径的既有契约（只接受 Importer 验证过的 candidate），不属于对公开 API 的意外收紧。
- **Importer 行为：** `importer.py` 仅新增可选 `yaml` 参数；默认仍 `YAML(typ="safe")`，`test_importer` 124/124 PASS。未发现解析分类、错误码或 manifest 行为的改变。
- **本轮新增测试：** 43/43 PASS，包含有状态 tuple、ScriptEntry 精确类型、非字符串 `__dict__` 键三个新负例；但新测试未覆盖 R3-01（资源路径）与 R3-02（元类 `__name__`），因此上述残留未被现有测试捕获。

## 7. 测试与 CI 证据（Head `a6bf131`）

| 命令（cwd `/private/tmp/ca-pr138-r3`） | 实测结果 |
|---|---|
| `python -m unittest discover -s tests -p test_catalog.py -v` | **43/43 PASS**，0 skip，exit 0（0.183s） |
| `python -m unittest discover -s tests -p test_importer.py` | **124/124 PASS**，exit 0（1.841s） |
| `python scripts/unittest_gate.py --output-dir /private/tmp/ca-pr138-r3-gate` | **558/558**（host 52/52、plugin 93/93、review-context 86/86），failures/errors/skips 全 0，`overall_exit_code=0`；日志仍有既存 `TRUSTED_SHA_FAIL_CLOSED: ValueError: MERGE_GROUP_NOT_QUALIFIED`，未改变 exit 0 |
| `python -m compileall -q src tests` | exit 0 |
| `git status --short`（写 artifact 前） | 空 |
| 独立探针 `probe_pr138_r3.py` | R2-01/R2-02/R2-03 上报向量全部 PASS；仅 R3-01/R3-02 的 5 条断言失败（见 §5） |
| Base 对照 `probe_base_resource.py` / `probe_base_metaclass.py` | 证明 R3-01 既存、R3-02 为 Head 新引入 |

CI（`gh pr view 138 --json headRefOid,statusCheckRollup` / `gh pr checks 138`）：

- Head `a6bf131fb20d7d62fc8d952a7426dce1f7255369` 与 PR head 一致。
- **6 pass / 1 skipping（Bootstrap）/ 0 fail**：Module tests (ubuntu-latest, Python 3.12) PASS（1m20s）、Module tests (windows-latest, Python 3.14.6) PASS（5m57s）、Python Toolchain Policy、Generate review context、Trusted SR-003 SHA provenance、Python Lock Consistency 均 PASS；Bootstrap Policy Check SKIPPED（预期）。
- rollup 中的 3 条 CANCELLED 属于被后续 run 取代的旧 run，不构成失败。

## 8. 边界与后续

- 本 PR 的模块范围仍为 SR-005 Catalog 直注加固；整项 SR-005 **仍 DRAFT**，AC-005-02/05 与 Schema-only 仍 **BLOCKED**，本评审不改变该状态。
- 建议后续（不阻断本 PR 模块 READY）：
  1. 修复 **R3-01**：资源路径先做精确类型守卫，再比较 `SKILL.md`；
  2. 修复 **R3-02**：类型名提取异常归一化，并覆盖元类 `__name__` / 非 `str` `__name__` 负例；
  3. 视团队威胁模型决定是否处理 O3-01（伪造 `__dict__` 替换）。
- 本轮未修改产品代码/测试/PR body/标签，未合并、未标 ready；仅在 `review/pr138-r3` 提交本 artifact 与一条新的 PR 评论。

## 9. 判定

**APPROVE_FOR_READY（0 P0 / 0 P1 / 2 P2）**

- R2-01：**CLOSED**（状态化 tuple 子类在任何迭代前拒绝，无未校验条目进入 generation）。
- R2-02：**CLOSED（上报的 ScriptEntry 六字段）**；相邻资源路径残留记 **R3-01**（既存、非阻断）。
- R2-03：**CLOSED（上报的 `sorted(unknown)` 向量）**；`type(name).__name__` 新回归记 **R3-02**（非阻断）。
- 两项 P2 均不造成校验绕过、不改变 generation/可见集合，属于异常类型契约层面的防御纵深残留，故不阻断本 PR；建议在本 PR 或紧随的加固 PR 中修复。

## 10. PR 评论回写

- **Comment URL:** https://github.com/odango-chan/ca-agent-next/pull/138#issuecomment-7254487347
- **databaseId:** `7254487347`
- **GraphQL node id:** `IC_kwDOV7AwNM8AAAABsGaxMw`
- **Posted at:** 2026-11-29T10:31:07Z（读回校验：content 与已发布评论一致；既有评论 #7254213348 / #7254370351 未被编辑或删除）
