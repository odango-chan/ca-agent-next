# PR #138 Round 2 独立评审

- **Review Round:** 2（独立上下文，未参与实现；本轮从 fixed snapshot 重新取证，不复用任何实现者或上一轮评审的结论）
- **Repository:** odango-chan/ca-agent-next
- **PR:** #138 `fix(skills): revalidate catalog front matter and exact skill IDs (#93)`
- **Base SHA:** `603ec566e83ff7da45fba334d70034587486769f`（main）
- **Head SHA:** `67a815be7934beb3c7b2f44eace385c04708e760`（`git rev-parse HEAD` 实核，前 7 位 `67a815b`）
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，fresh context）
- **Worktree:** `/private/tmp/ca-pr138-r2`，branch `review/pr138-r2`
- **Review scope:** PR #138 全量 delta `603ec56..67a815b`（`catalog.py` +87/−72、`importer.py` +14/−5、`tests/test_catalog.py` +166/−0）、PR #135 Round 3 结论、Round 1 artifact `reviews/PR-138/round-1-2a07999.md` 与评论 [#7254213348](https://github.com/odango-chan/ca-agent-next/pull/138#issuecomment-7254213348)、SR-005 §5/§5.1、F02 v0.4.5 §5、Importer 的权威 Front Matter/YAML 实现。独立探针均放在 `/private/tmp/`，未写入仓库；未修改产品代码、测试、PR body、标签或既有评论。

**独立性声明：** 本轮评审只依据 fixed snapshot、仓库规范与自行编写/运行的探针；未采用实现者提供的测试结论作为通过依据，所有关闭判断均来自本目录下可复现的实测输出（见 §4/§5）。

## 1. 结论先行

- **R1-01（Front Matter 对账字段被 `str` 子类伪造）：CLOSED（限 Front Matter 五字段）。** description / license / compatibility / metadata 键值 / allowed_tools 元素全部要求精确内建类型；恶意 `__eq__`/`__ne__`/`__hash__`/`__len__` 在类型检查前被拒绝，`called == []` 证明子类方法根本未被调用；普通 `str` 篡改仍拒绝；minimal/full 正例原样激活。
- **R1-02（Catalog 与 Importer YAML 规则分叉）：CLOSED。** Front Matter 与 Script manifest 均复用 Importer `_load_yaml`；顶层/嵌套/flow/alias 间接/explicit-tag merge key、重复键、多文档全部拒绝；quoted `"<<"`、literal block 内的 `<<`、显式文档结束 `...`、anchor/alias 均为合法通过；同一批文本在 Importer 与 Catalog 的分类一致（`YAML_MERGE_KEY_UNSUPPORTED` / `FRONT_MATTER_DUPLICATE_KEY` / `FRONT_MATTER_SYNTAX` → `CATALOG_CANDIDATE_INVALID`）。
- **R1-03（非 `CatalogError` 泄漏）：CLOSED（限 round-1 报告的 Front Matter 比较路径）。** 抛异常/恒等 `__eq__`、异常 `__len__`、异常 `__hash__` 在五个对账字段上均只产生 `CATALOG_CANDIDATE_INVALID`，generation/可见集合不变。**但** Catalog 唯一失败类型契约在既存的 `ScriptEntry`/资源/能力路径上仍不成立（R2-02/R2-03，既存缺口，非本 delta 引入）。
- **新发现：**
  - **R2-01（P2，阻断本 PR 的唯一新问题）**：`_copy_for_residency` 把容器复制条件从 `isinstance` 改为 `type(...) is tuple`，但 `_validate_scripts`/`_validate_resources`/`_validate_capabilities` 仍用 `isinstance`。结果一个**有状态 `tuple` 子类**可作为 `scripts` 通过校验后**不被复制**、与源对象共享，并可在消费者迭代时返回**从未被校验的 `ScriptEntry`**（含任意 `file`/`purpose`）。Base `603ec56` 与 round-1 `2a07999` 都会把它规范化为普通 tuple，故这是本 Head 引入的回归，直接破坏“已驻留快照不可变/源对象隔离”与直注校验承诺。
  - **R2-02（P2，既存，非阻断 follow-up）**：Script manifest 对账字段（`script_id`/`file`/`entrypoint`/`purpose`/`input_schema`/`output_schema`）仍只做 `isinstance(str)`；`str` 子类可伪造 manifest 对账并驻留不一致值（`file='scripts/evil.py'` 甚至不在 snapshot 中），异常 `__hash__` 仍可让 `RuntimeError` 逃逸。Base 同样可复现。
  - **R2-03（P2，既存，非阻断 follow-up）**：`_check_candidate_identity` 对未知 `__dict__` 键执行 `sorted(unknown)`；混入非 `str` 键会抛 `TypeError`，自定义 `__lt__` 抛 `RuntimeError`，逃逸 `activate`。
- **Verdict: CHANGES_REQUESTED**（0 P0 / 0 P1；P2：R2-01 阻断，R2-02/R2-03 非阻断）。三项 Round 1 P2 已在各自报告范围关闭，但 R2-01 是本 delta 引入的、可复现的直注校验绕过/快照隔离回归，与本 PR 的加固目标直接冲突，故不授予 APPROVE_FOR_READY。SR-005 整项仍 DRAFT；AC-005-02/05 与 Schema-only 仍 BLOCKED，本评审不改变该状态。

## 2. 测试与 CI 证据（Head `67a815b`）

先证明 import 解析到 worktree：

```text
$ PYTHONPATH=/private/tmp/ca-pr138-r2/src python -c "import ca_agent_next.skills.catalog as c; print(c.__file__)"
/private/tmp/ca-pr138-r2/src/ca_agent_next/skills/catalog.py
```

Python 为 `/Users/xiaotuanzi/ConnectionAgent/ca-agent-next/.venv/bin/python`，版本 **3.14.6**（uv 不可用，直接解释器运行）。

| 命令（cwd `/private/tmp/ca-pr138-r2`） | 实测结果 |
|---|---|
| `python -m unittest discover -s tests -p test_catalog.py -v` | **40/40 PASS**，0 skip，exit 0（0.176s） |
| `python -m unittest discover -s tests -p test_importer.py` | **124/124 PASS**，exit 0（1.882s） |
| `python scripts/unittest_gate.py --output-dir /private/tmp/ca-pr138-r2-gate` | **555/555**（host 52/52、plugin 93/93、review-context 86/86），failures/errors/skips 全 0，`overall_exit_code=0`；日志仍有既存 `TRUSTED_SHA_FAIL_CLOSED: ValueError: MERGE_GROUP_NOT_QUALIFIED`，未改变 exit 0 |
| `python -m compileall -q src tests` | exit 0 |
| `git status --short`（写 artifact 前） | 空 |
| `gh pr checks 138` | **6 pass / 1 skipping / 0 fail**：Module tests ubuntu 3.12、windows 3.14.6、Python Toolchain Policy、Generate review context、Trusted SR-003 SHA provenance、Python Lock Consistency 全 pass；Bootstrap Policy Check skipping（预期）。`statusCheckRollup` 中另有 3 条 CANCELLED，属于被后续 run 取代的旧 run，不构成失败 |

## 3. Delta 摘要

`67a815b` 相对 `2a07999`：

1. `catalog.py`：五个 Front Matter 对账字段改为精确内建类型（`type(x) is str` / `type(t) is tuple`）；`_copy_for_residency` 的容器判断统一改为 `type(...) is tuple`。
2. `catalog.py`：Front Matter 解析改走 `importer._load_yaml(... yaml=_InMemoryYAML(typ="safe"))`；Script manifest 同样复用 `_load_yaml`，删除本地 merge/多文档/重复键解析实现。
3. `importer.py`：`_load_yaml` / `_reject_yaml_merge_keys` 增加可选 `yaml` 注入点；默认路径复用同一个 YAML 实例（不再是 compose 与 load 各建一个实例）。
4. `tests/test_catalog.py`：新增 `test_all_reconciled_fields_require_exact_builtin_types`、`test_front_matter_yaml_semantics_match_importer` 及 helper 抽取。

## 4. Round 1 P2 关闭表（独立探针证据）

### 4.1 R1-01 — 对账字段可被 `str`/`tuple` 子类伪造：CLOSED（Front Matter 五字段）

探针方式：真实临时目录 + 真实 `SkillImporter.import_package` 造 full candidate（license/compatibility/metadata/allowed-tools 均有值），再用 `dataclasses.replace` 直注恶意对象；每个负例断言 `CatalogError.code == CATALOG_CANDIDATE_INVALID`、generation 与完整可见集合签名不变；同时用类级计数器记录恶意方法是否被调用。

| 字段 | 恶意值 | 实测 |
|---|---|---|
| description | `str` 子类 always-`__eq__` / raising-`__eq__` / `__len__` 抛 `ValueError` | 全部 `CATALOG_CANDIDATE_INVALID`，generation 不变 |
| license | `str` 子类 always-eq / raising-eq / 普通子类 | 全部 `CATALOG_CANDIDATE_INVALID` |
| compatibility | `str` 子类 always-eq / `__len__` 抛异常 | 全部 `CATALOG_CANDIDATE_INVALID` |
| metadata | 外层 `tuple` 子类；pair `tuple` 子类；pair 键 always-eq；pair 值 raising-eq / bad-len | 全部 `CATALOG_CANDIDATE_INVALID` |
| allowed_tools | 外层 `tuple` 子类；元素 always-eq / raising-eq / bad-len | 全部 `CATALOG_CANDIDATE_INVALID` |
| 对照 | 普通 `str` 篡改 description | `CATALOG_CANDIDATE_INVALID` `reason=front-matter-mismatch` |
| 恶意方法调用计数 | 上述所有子类方法 | **`called == []`**：类型检查在 `len`/`strip`/`==` 之前，子类代码未被调用 |
| 正例 | minimal 与 full candidate | generation +1，`skill_id`/`skill_md`/description/license/compatibility/metadata/allowed_tools/snapshot 字节全部原样驻留，无 false positive |

**结论：** R1-01 在 round-1 报告点名的 Front Matter 对账字段上 **CLOSED**。Script manifest 对账字段存在同类既存缺陷，见 R2-02；该缺陷不由本 delta 引入，也不在 round-1 R1-01 的文件/行范围内。

### 4.2 R1-02 — Catalog 与 Importer YAML 规则分叉：CLOSED

Front Matter 直注（两个既有 candidate：minimal 与 full）与 Script manifest 替换均使用同一组文本；同时用真实磁盘 Importer 对同一 `SKILL.md` 取分类，验证“同源”。

| 用例 | Catalog 实测 | 磁盘 Importer 实测 |
|---|---|---|
| 顶层 block merge `<<: *defaults` | `CATALOG_CANDIDATE_INVALID`（`importerCode=YAML_MERGE_KEY_UNSUPPORTED`） | `YAML_MERGE_KEY_UNSUPPORTED` |
| 顶层 flow merge `<<: {license: MIT}` | 同上 | 同上 |
| metadata 内 block merge | 同上 | 同上 |
| metadata 内 flow merge | 同上 | 同上 |
| alias 间接持有 merge（`base: &b {<<: ...}` + `alias: *b`） | 同上 | 同上 |
| explicit `!!merge <<:` | 同上 | 同上 |
| sequence item 内 merge | 同上 | 同上 |
| merge 注入 `when` | `CATALOG_CANDIDATE_INVALID`（先 merge 拒绝） | `YAML_MERGE_KEY_UNSUPPORTED` |
| 顶层重复键 `name` 两次 | `CATALOG_CANDIDATE_INVALID`（`FRONT_MATTER_DUPLICATE_KEY`） | `FRONT_MATTER_DUPLICATE_KEY` |
| metadata 内重复键 | 同上 | 同上 |
| 多文档（`--- second: doc` 行不构成 split 关闭符） | `CATALOG_CANDIDATE_INVALID`（`FRONT_MATTER_SYNTAX`） | `FRONT_MATTER_SYNTAX` |
| quoted `"<<"` metadata 键 | **ACTIVATED**（不是 merge；candidate 对账一致） | **ACCEPTED**（false-positive 对照） |
| literal block 内 `<<: this-is-text` | **ACTIVATED**（文本不是 key） | **ACCEPTED** |
| 显式文档结束 `...` + anchor/alias（`description: &d` + `license: *d`） | **ACTIVATED** | **ACCEPTED** |
| manifest 顶层/嵌套 merge | `CATALOG_CANDIDATE_INVALID`（merge 专属 message，`importerCode=YAML_MERGE_KEY_UNSUPPORTED`） | Importer manifest 同样拒绝 |
| manifest 重复键 / 多文档 | `CATALOG_CANDIDATE_INVALID`（`SCRIPT_REGISTRY_INVALID`） | 同上 |
| manifest 末尾 `...` | **ACTIVATED** | 同上合法 |

另验证：`%YAML 1.1` 指令放在首行会被 `_split_front_matter` 判为无 Front Matter（`FRONT_MATTER_MISSING`），Importer 同样如此——语义一致，不是分叉。

**结论：** R1-02 **CLOSED**；Catalog 不再接受任何 Importer 拒绝的 merge/重复键/多文档语法；quoted/literal `<<` 与显式文档结束无 false positive。一个 YAML 实例同时用于 `compose` 与 `load_all` 的复用路径在 anchor/alias、merge、重复键、多文档、空文档等输入上均未观察到状态污染（每次调用新建实例，且顺序 compose→load_all 稳定）。

### 4.3 R1-03 — 非 `CatalogError` 泄漏：CLOSED（round-1 报告路径）

| 探针 | Head `67a815b` 实测 |
|---|---|
| metadata 值 `__eq__` 抛 `RuntimeError` | `CATALOG_CANDIDATE_INVALID`；子类 `__eq__` 未调用 |
| metadata 值 `__len__` 返回/抛异常 | `CATALOG_CANDIDATE_INVALID`；先做精确类型检查，不调用 `len` |
| description/license/allowed_tools 元素 raising-eq | 全部 `CATALOG_CANDIDATE_INVALID` |
| 五个字段 raising-`__hash__`（含 `skill_id`、`skill_md`） | 全部 `CATALOG_CANDIDATE_INVALID` |
| 失败后 generation / 可见集合 | 全部保持不变 |
| 正例 | minimal/full 激活成功 |

**结论：** round-1 R1-03 所指的“新增 Front Matter 比较调用 candidate 自定义 `__eq__` 导致异常逃逸”路径 **CLOSED**。但“Catalog 唯一失败类型”在 `ScriptEntry`/资源/能力/未知实例字段路径上仍有既存缺口（R2-02/R2-03）；本 PR 未声明也没修改这些路径，故不据此否定 R1-03 的定向关闭，但建议 follow-up 统一加固。

## 5. 新 Findings

### P0

无。

### P1

无。

### P2

#### R2-01 — 容器复制改为精确 `type` 而校验仍用 `isinstance`：有状态 `tuple` 子类绕过 ScriptEntry 校验并驻留源对象（回归，阻断本 PR）

- **文件/行：** `src/ca_agent_next/skills/catalog.py:253-299`（`_copy_for_residency`，`if type(scripts) is tuple` / `type(resources) is tuple` / `type(capabilities) is tuple`）、`:514`（`_validate_scripts` 的 `isinstance(scripts, tuple)`）、`:752`（resources）、`:836`（capabilities）。
- **问题：** `_copy_for_residency` 的文档写明“格式非法的容器保持原样，由后续校验拒绝”，但后续三个校验都仍用 `isinstance`。于是 `scripts`/`resources`/`exposed_system_capabilities` 的 `tuple` 子类既不会被复制、也不会被拒绝，直接以源对象身份驻留。对 `scripts` 而言，子类可重写 `__iter__`：第一次迭代（校验时）返回合法 entry，后续迭代返回任意未校验的 `ScriptEntry`。
- **实测（Head `67a815b`）：**
  ```python
  class Scripts(tuple):
      def __iter__(self):
          self.calls += 1
          if self.calls == 1:
              return tuple.__iter__(self)          # 校验看到 normalize-input
          return iter((ScriptEntry("injected", "scripts/run.py", "run",
                                   "predicate", "schemas/input.schema.yaml", None),))
  ```
  激活结果：`validation iterations: 1`；`resident scripts is source: True`；消费者第一次迭代得到 `[('injected', 'predicate')]`——该 entry 从未经过 `_validate_scripts`/manifest 对账。
- **对照：** 同一输入在 Base `603ec56` 与 Round-1 `2a07999` 上，`_copy_for_residency` 用 `isinstance` 将其规范化为普通 `tuple`（`resident type: tuple`，`shared: False`，消费者只看到 `normalize-input`）。因此这是 `67a815b` 的**新回归**，不是既存行为。
- **影响：** 直注 candidate 可把未校验的 ScriptEntry（任意 `file`/`purpose`/`entrypoint`/schema 路径）带入已激活 generation；`resources`/`capabilities` 同样可保留源可控容器。直接破坏 AC-005-06 的“伪造 candidate 由 Catalog 拒绝”与 F02 §5 的“不可变快照/源对象隔离”承诺。无 generation 破坏、无文件系统/子进程/授权升级，故按 P2 记录；但发生在“精确内建类型”加固的同一次改动中，属于安全边界回归，故作为本 PR 的阻断项。
- **建议：** 二选一并补负例：(a) 将 `_validate_scripts`/`_validate_resources`/`_validate_capabilities` 的容器检查改成 `type(...) is tuple`（与复制条件一致，明确拒绝子类）；或 (b) 复制条件恢复 `isinstance` 并继续规范化，随后仍可对字段做精确检查。测试需覆盖 tuple 子类（含有状态 `__iter__`）在 scripts/resources/capabilities 上的拒绝或规范化，断言 `resident is not source` 且消费者看到的 entry 与校验集合一致。

#### R2-02 — Script manifest 对账字段仍可被 `str` 子类伪造，并可在驻留对象上泄漏非 `CatalogError`（既存，非阻断 follow-up）

- **文件/行：** `catalog.py:165`（`_check_relative_snapshot_path` 的 `isinstance(path, str)`）、`:524-557`（`script_id`/`purpose`/`entrypoint` 的 `isinstance` 与集合/长度检查）、`:559-580`（file/schema 路径）、`:693`（`raw_entry.get(field_name) != expected_value` 的 manifest 对账）。
- **问题：** 这是 R1-01 的同类缺陷，但位于 Script manifest 对账而不是 Front Matter。`str` 子类覆盖 `__eq__`/`__ne__`/`__hash__` 后，可让 `_SCRIPT_PURPOSES` 集合成员检查、`_check_relative_snapshot_path` 的 snapshot 成员检查、以及 manifest 对账全部“通过”，而驻留值的内容与 manifest 不一致。
- **实测（Head 与 Base 相同）：**
  - `file = spoof("scripts/evil.py", hash=hash("scripts/run.py"))` → **ACTIVATED**；驻留 `file='scripts/evil.py'`，`'scripts/evil.py' not in snapshot`（成员检查被 hash/eq 绕过），manifest 实际声明 `scripts/run.py`。
  - `script_id = spoof("evil-id", hash=hash("normalize-input"))` → **ACTIVATED**；驻留 `script_id='evil-id'`，manifest 键为 `normalize-input`。
  - `purpose = spoof("evil", hash=hash("transform"))` → **ACTIVATED**；驻留 `purpose='evil'`。
  - `input_schema`/`entrypoint` 同类伪造 → **ACTIVATED**，驻留值与 manifest 不一致。
  - 对 `script_id`/`file`/`purpose`/`input_schema`/`output_schema` 注入 raising-`__hash__` 子类 → `RuntimeError("boom-hash")` 从 `activate` 逃逸，generation 不变。
- **对照：** Base `603ec56` 上完全相同地可复现，故为既存缺口，不是本 delta 引入；但它与 R1-01 同类，且 PR body 的“所有被对账字段”若按字面涵盖 manifest 对账则不成立。
- **影响：** 已驻留 ScriptEntry 可与权威 manifest/snapshot 不一致（`file` 甚至可表现为 snapshot 中不存在的路径），且异常类型契约不稳定。无 generation 破坏、无越权/执行路径，故 P2；建议作为 R1-01 的延伸在后续轮次修复。
- **建议：** 对 `ScriptEntry` 的六个字段先做精确 `type(x) is str`（`output_schema` 允许 `None`），再参与集合/路径/manifest 比较；`_check_relative_snapshot_path` 对 `path` 同样先精确化。补 `str` 子类 always-eq/raising-hash 的 manifest 负例。

#### R2-03 — 未知实例字段排序可使非 `CatalogError` 逃逸（既存，非阻断 follow-up）

- **文件/行：** `catalog.py:247`（`_check_candidate_identity` 的 `"unknown": sorted(unknown)`）。
- **问题：** 通过 `candidate.__dict__[key] = ...` 注入非 `str` 未知键时，`vars(candidate)` 的键集合与 `_CANDIDATE_FIELD_NAMES` 差集包含混合类型，`sorted(unknown)` 会抛 `TypeError`；自定义 `__lt__` 抛 `RuntimeError` 时同样逃逸。
- **实测（Head 与 Base 相同）：** `__dict__[1]=...` + `__dict__["zzz"]=...` → `activate` 抛 `TypeError: '<' not supported between instances of 'str' and 'int'`；`__dict__[RaisingLt()]=...` + `"zzz"` → `RuntimeError("boom-lt")`；generation/skills 均未变。
- **影响：** 仅极端直注可达，违反 `CatalogError` 唯一失败类型契约，无 generation/权限影响；P2 follow-up。
- **建议：** `sorted(str(key) for key in unknown)`（或先过滤非 `str` 并单独报稳定详情）。

## 6. 回归与边界核查

| 项目 | 结论 |
|---|---|
| 一个 YAML 实例复用于 compose+load | 未观察到问题：合法 anchor/alias、显式 `...`、merge 拒绝、重复键、多文档、空文档均符合预期；每次 `_load_yaml` 调用新建实例，无跨调用共享状态 |
| Catalog 文件系统/插件目录扫描 | 在 `activate` 期间注册 `sys.addaudithook` 监听 `open`/`os.scandir`/`os.listdir`/`os.stat`/`os.open`/`os.system`/`subprocess.Popen`，合法激活期间事件列表为 **空**；`_InMemoryYAML.official_plug_ins()` 返回 `[]` |
| 错误码稳定性 | `CATALOG_ERROR_CODES` 仍为 7 个常量：BATCH_EMPTY/BATCH_INVALID/CANDIDATE_INVALID/DUPLICATE_SKILL_ID/GENERATION_INVALID/GENERATION_MISMATCH/SKILL_NOT_FOUND；本 delta 未增删错误码。诊断 `details.reason` 有变化：name 不一致由 `front-matter-name` 变为 `front-matter` + `importerCode=SKILL_NAME_INVALID`；merge manifest 增加专属 message。仓库内未见依赖旧 reason 的 consumer |
| 合法 candidate false positive | minimal 与 full（license/compatibility/metadata/allowed-tools）均正常激活并逐字段原样驻留；quoted/literal `<<`、显式 `...`、anchor/alias 均不被误拒 |
| manifest parser 行为 | merge（顶层/嵌套）/重复键/多文档 → `CATALOG_CANDIDATE_INVALID` 且带 `importerCode`；末尾 `...` 合法；与 Importer `_load_script_registry` 的拒绝分类一致 |
| 失败原子性 | 所有负例断言 generation 与完整可见集合签名不变；`[valid, forged]` 整批拒绝不留下 valid 项（既有测试 + 探针） |
| 并发 | 8 线程 × 20 次 activate/pin 读，最终 generation 161、无异常；未新增共享可变状态 |
| Importer 既有行为 | `test_importer.py` **124/124 PASS**；磁盘 Importer 对 merge/重复键/多文档的分类与 Head Catalog 一致 |

## 7. Verdict

**CHANGES_REQUESTED**（0 P0 / 0 P1；P2：R2-01 阻断，R2-02/R2-03 非阻断 follow-up）。

- R1-01 / R1-02 / R1-03 在本轮定义的前置范围内均已关闭，40/40、124/124、555/555、compileall 与 CI 全绿。
- 但 `67a815b` 在把 `_copy_for_residency` 改为精确 `type` 时，没有同步收紧 `_validate_scripts`/`_validate_resources`/`_validate_capabilities` 的容器类型：有状态 `tuple` 子类可绕过 ScriptEntry 校验并把源对象带入已激活 generation（R2-01）。这是本 delta 引入的回归，直接削弱本 PR 的直注加固与快照隔离承诺，因此本轮不授予 APPROVE_FOR_READY。
- R2-02/R2-03 为既存缺口，不单独阻断本 PR，但建议在修复 R2-01 的同一轮一并处理，至少登记 follow-up。若维护者明确将 R2-01 降级为后续独立修复并在 PR 中记录豁免，则三项 Round 1 P2 的关闭结论仍成立；本评审按当前代码状态给出 CHANGES_REQUESTED。
- SR-005 整项仍 **DRAFT**；AC-005-02/05 与 Schema-only 仍 **BLOCKED**；本评审不改变模块状态、不合并、不标记 ready。

## 8. Follow-ups

1. **R2-01（本轮阻断）：** 收紧三个容器校验为 `type(...) is tuple`，或恢复复制端 `isinstance` 规范化；补有状态 `tuple` 子类在 scripts/resources/capabilities 上的拒绝/规范化测试，断言驻留对象不与源共享。
2. **R2-02：** 将 `ScriptEntry` 六字段与 `_check_relative_snapshot_path` 的 `path` 精确类型化；补 manifest 对账的 `str` 子类负例与 raising-`__hash__` 负例。
3. **R2-03：** 未知实例字段排序前 `str()` 归一化或分类过滤，确保只抛 `CatalogError`。
4. 若外部 consumer 依赖 `details.reason`，登记 `front-matter-name` → `front-matter` 的映射；考虑把 Importer 的 Front Matter 校验提升为共享内部 API，降低私有耦合。
5. 合并后按 SR-005 §6 回填，但整项保持 DRAFT，AC-005-02/05 与 Schema-only 子项保持 BLOCKED。

## 9. 评审评论回填

- **Comment databaseId:** `7254370351`
- **Comment URL:** https://github.com/odango-chan/ca-agent-next/pull/138#issuecomment-7254370351
- **发布方式:** 新的 top-level PR comment；未编辑/删除既有评论或 PR body。
- **Post-fix 复审入口:** 修复 R2-01（建议一并 R2-02/R2-03）后，以新的 Head SHA 重新固定快照复审。