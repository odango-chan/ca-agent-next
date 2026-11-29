# PR #144 Round 1 独立评审（Head `a73898d` / Base `353b68f`）

- **Review Round:** 1
- **Repository:** odango-chan/ca-agent-next
- **PR:** #144（OPEN，非 Draft；标题 `fix(skills): require exact types in catalog public lookups (#141)`）
- **Base SHA:** `353b68f253c060c98c297b19eed22bb56824995d`（main）
- **Head SHA:** `a73898d2636123fc60ded9c51a334b2e7f432cae`（已核对完整 SHA）
- **Worktree / Branch:** `/private/tmp/ca-pr144-r1` / `review/pr144-r1`
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，fresh context）
- **Independence:** 本评审未参与 PR 代码编写；仅在本分支新增本产物文件，未修改产品代码或测试。probe 独立编写于 `/private/tmp/pr144-probes/probe.py`，并使用临时克隆做 test-quality 变异验证；未使用 PR 作者提供的 probe。
- **Scope:** Issue #141 FUP-07（`PackageSnapshot.__contains__`、`CatalogGeneration.get/__contains__`、`SkillCatalog.get/__contains__` 精确内建类型；显式 generation 精确 `int`）以及 hidden-key 驻留回归补强；同时复核 Catalog activation/residency、`_validate_snapshot_storage`、Importer、Resolver、并发与公开 API 契约。
- **边界:** 整项 SR-005 / SR-006 仍 **DRAFT**；AC-005-02/05、AC-006-05 与 Host Runtime 接入仍 **BLOCKED**。

## 1. Snapshot 与 delta

- Worktree `HEAD = a73898d2636123fc60ded9c51a334b2e7f432cae`，分支 `review/pr144-r1`；`git status --short` 在产物提交前为空。
- `git diff 353b68f..a73898d`：3 个文件，+114/−5；无越界文件。
  - `src/ca_agent_next/skills/catalog.py`：`CatalogGeneration.get/__contains__`、`SkillCatalog.get` 显式 generation 共 5 行改为精确类型。
  - `src/ca_agent_next/skills/importer.py`：`PackageSnapshot.__contains__` 1 行。
  - `tests/test_catalog.py`：新增 2 个测试（+109），测试函数数 50 → 52。
- 导入解析已证明指向 worktree：
  - `ca_agent_next.__file__ = /private/tmp/ca-pr144-r1/src/ca_agent_next/__init__.py`
  - `catalog.py = /private/tmp/ca-pr144-r1/src/ca_agent_next/skills/catalog.py`
  - `importer.py = /private/tmp/ca-pr144-r1/src/ca_agent_next/skills/importer.py`

## 2. Test Evidence

| 命令 | 结果 |
|---|---|
| `python -m unittest discover -s tests -p test_catalog.py -v` | **52/52 OK**，exit 0 |
| `python -m unittest discover -s tests -p test_resolver.py` | **53/53 OK**，exit 0 |
| `python -m unittest discover -s tests -p test_importer.py` | **124/124 OK**，exit 0 |
| `python scripts/unittest_gate.py --output-dir /private/tmp/ca-pr144-r1-gate` | **620/620**（host 52 / plugin 93 / review-context 86），`overall_exit_code=0` |
| `python -m compileall -q src tests` | exit 0 |
| 独立 probe `/private/tmp/pr144-probes/probe.py` | **8/8 probe groups PASS**（FUP-07、hidden-key、storage、并发） |
| `git diff --check 353b68f..a73898d` | exit 0，无空白错误 |
| `git status --short`（产物提交前） | 干净 |
| CI `gh pr checks 144` | **6 pass + 1 skipped，0 failed**（Bootstrap Policy Check skipped；ubuntu 3.12 与 windows 3.14.6 均 pass） |
| CI head | `a73898d2636123fc60ded9c51a334b2e7f432cae` |

## 3. FUP-07 独立 probe

probe 使用三类恶意对象：
- `_HostileStr(str)`：`__eq__`/`__ne__`/`__hash__` **均 raise** `RuntimeError` 并计数；
- `_HostileInt(int)`：`__eq__`/`__ne__`/`__hash__` 均 raise 并计数；
- base 对照：同一 probe 在回退三处修复的临时克隆上复现。

### 3.1 修复前后对照（同一 probe）

| 入口 | Base `353b68f`（行为对照） | Head `a73898d` |
|---|---|---|
| `snapshot.__contains__(hostile_str)` | `RuntimeError: boom-eq`，`eq_calls=1` | `False`，`eq/ne/hash=0/0/0` |
| `generation.get(hostile_str)` | `RuntimeError: boom-eq`，`eq_calls=1` | `CatalogError CATALOG_SKILL_NOT_FOUND`，`0` |
| `generation.__contains__(hostile_str)` | `RuntimeError: boom-eq`，`eq_calls=1` | `False`，`0` |
| `catalog.get(hostile_str)` | `RuntimeError: boom-eq`，`eq_calls=1` | `CatalogError CATALOG_SKILL_NOT_FOUND`，`0` |
| `catalog.__contains__(hostile_str)` | `RuntimeError: boom-eq`，`eq_calls=1` | `False`，`0` |
| `catalog.get(hostile_int, generation=...)` | 旧 `isinstance` 放行（`bool`/子类） | `CatalogError GENERATION_INVALID`，`0` |

`generation.get` / `catalog.get` 的 `SKILL_NOT_FOUND` details 中 `skillId` 为 `None`（非字符串 hostile 子类不被回写）；异常类型稳定为 `CatalogError`，不是 `RuntimeError`。

### 3.2 正常路径与既有语义

独立 probe 全部 PASS：

- 普通 `str` / `int`：`generation.get("probe-skill")`、`catalog.get("probe-skill", generation=1)`、`"probe-skill" in ...`、`"SKILL.md" in snapshot`、`snapshot.read_text("SKILL.md")` 均正常。
- 不存在键：`generation.get`/`catalog.get` → `SKILL_NOT_FOUND`；`__contains__` → `False`。
- 显式 generation：等于当前代际 → 正常读取；`+1` → `CATALOG_GENERATION_MISMATCH`（**不一致行为未改变**）；`-1`/`-123` → `GENERATION_INVALID`；`bool`/`float`/`str`/`object` → `GENERATION_INVALID`。
- Pinning：旧 `pin()` 快照在后续 `activate` 后仍只含旧可见集合，`generation` 不前进。
- 相邻读取路径：`snapshot.read_text(hostile_str)` 以 `SkillImportError(RESOURCE_PATH_INVALID)` fail-closed，`0` 次 hostile dunder 调用（`_check_relative_path` 已是精确 `str`）。
- 并发 probe：4 个 reader 线程持续做普通/敌意 lookup，同时主线程 30 次 activate；无异常、无陈旧读取。

### 3.3 FUP-07 闭合表

| FUP-07 子项 | Head 实现 | 独立 probe | 结论 |
|---|---|---|---|
| `PackageSnapshot.__contains__` | `type(path) is str and path in self._files` | hostile str 三 dunder raise → False/0；plain str 正常 | **CLOSED** |
| `CatalogGeneration.get` | `type(skill_id) is not str` 先于 dict 查找 | hostile → `SKILL_NOT_FOUND`/0；plain 正常 | **CLOSED** |
| `CatalogGeneration.__contains__` | `type(skill_id) is str and ...` | hostile → False/0 | **CLOSED** |
| `SkillCatalog.get` | 委托 `current.get`；显式 generation `type(generation) is not int` | hostile str → `SKILL_NOT_FOUND`/0；hostile int → `GENERATION_INVALID`/0 | **CLOSED** |
| `SkillCatalog.__contains__` | 委托 `skill_id in self.current` | hostile → False/0 | **CLOSED** |
| 显式 generation 精确 `int` | `type(generation) is not int`（拒绝 `bool`/子类） | 子类/`bool`/非 int → `GENERATION_INVALID`/0；普通 `int`/mismatch 语义不变 | **CLOSED** |

**结论：FUP-07 的五个公开查找入口与显式 generation 类型检查在 Head 上已真实闭合；base 可复现的 5 条 `RuntimeError` 泄露全部消失，且无 hostile dunder 调用。**

## 4. Hidden-key 驻留回归复核

### 4.1 场景真实性（非空洞）

独立 probe 构造与新增测试相同的 `AllViewsHideDict`（`__iter__`/`keys`/`items` 均过滤 `type(key) is str`），再用 `MappingProxyType` 包装：

- 敌意 `TolerantKey("evil.txt")` 确实写入底层 dict：`len(files) == 原可见键 + 1`；通过 `dict.keys(files)` 以 `is` 身份断言确认存在。
- 三个公开视图均隐藏该键：`list(files)`、`list(files.keys())`、`list(files.items())` 只含精确 `str` 键。
- Head 上 activation **accepted**（generation 1 → 2），`TolerantKey` 比较计数 **0/0**。
- 驻留结果：
  - `stored.snapshot.paths` 全部为精确 `str`；
  - `len(stored.snapshot._files) == len(stored.snapshot.paths) == 6`；
  - `list(stored.snapshot._files)` 的键全为精确 `str`（内部存储直接检查）；
  - `"evil.txt" in stored.snapshot` 为 `False`；
  - 说明复制阶段（`PackageSnapshot(snapshot._files)` 经 `items()`）确实丢弃了隐藏键，而非仅被视图隐藏。

### 4.2 负对照与既有防御

- 隐藏键仅从 `__iter__`/`keys` 隐藏、但 `items()` 可见（`HideIterOnly`）→ **CANDIDATE_INVALID**，`0` 次 hostile 比较，generation 不变。
- `_files` 为普通 `dict` → CANDIDATE_INVALID。
- `_files` 为 `MappingProxyType` 包装普通 dict 且含 hostile 键 → CANDIDATE_INVALID，`0` 比较。
- 正常 Importer snapshot → activation 正常。
- `_validate_snapshot_storage` 的既有拒绝面保持；本次 diff 未修改该函数。

### 4.3 新回归测试质量（发现 R1-01）

新增 `test_snapshot_views_hiding_key_cannot_reside_it` 的场景与比较计数是真实的，但 accepted 分支的驻留断言只检查 `stored.snapshot.paths`。`paths` 本身是 `tuple(sorted(self._files))`，会复用同一个隐藏 `__iter__` 的视图，因此不能区分“键被复制时丢弃”与“键被保留但所有视图都隐藏”。

独立变异验证（临时克隆，非产品改动）：把 `_copy_for_residency` 改为不重建 snapshot（`snapshot = candidate.snapshot`）后：

- 新隐藏键测试仍然 **PASS**；
- 实际 `len(stored.snapshot._files) == 7` 而 `len(stored.snapshot.paths) == 6`；
- `"evil.txt" in stored.snapshot` 为 **True**（并触发 1 次 `__eq__`）；
- 同文件既有 `test_ac_005_01_snapshot_object_is_resident_not_shared` 会失败，因此该特定变异仍被整套测试拦截，产品当前行为也正确。

结论：这是**测试断言强度**问题，不是产品缺陷；但新增回归未独立证明“驻留存储中不含隐藏键”。建议追加：

```python
self.assertEqual(len(stored.snapshot._files), len(stored.snapshot.paths))
self.assertNotIn("evil.txt", stored.snapshot)
```

（`assertNotIn` 在固定代码上为 False；在保留隐藏键的变异上会因 `TolerantKey.__eq__` 返回 True 而失败。）

## 5. 回归范围复核

| 范围 | 结论 | 证据 |
|---|---|---|
| Catalog activation/residency | 正常语义未变；exact candidate/snapshot 类型与两次 `_validate_snapshot_storage` 未改；52/52；pin/原子性/重复 ID/失败不变 | `test_catalog.py` 52/52；probe pinning |
| `_validate_snapshot_storage` | 未修改；普通 dict/非精确键拒绝、`MappingProxyType` 正常、hostile 比较 0 | probe storage contracts |
| Importer | 仅 `PackageSnapshot.__contains__` 收紧；124/124；正常 import、paths、read_text、casefold 等无回归 | `test_importer.py` 124/124 |
| Resolver | 未改；53/53 | `test_resolver.py` 53/53 |
| 并发 | `SkillCatalog` 锁与代际 pinning 未改；4 reader + 30 activate + hostile lookup 无异常 | probe concurrency |
| 公开 API 契约 | 精确 `str`/`int` 是有意收紧：`str` 子类不再被 lookup 接受、`bool`/`int` 子类不再被显式 generation 接受；普通内建行为与 generation mismatch 不变 | probe plain/mismatch |
| 测试计数 | 50 → 52（+2），gate 618 → 620（+2） | base/head 对比 |

## 6. Findings

### P0

无。

### P1

无。

### P2

**R1-01（P2，非阻断，测试质量）新 hidden-key 回归的 accepted 分支未直接断言驻留存储不含隐藏键。**
- 位置：`tests/test_catalog.py:1294-1316`（`_AllViewsHideDict` 场景；断言使用 `stored.snapshot.paths`）。
- 问题：`paths` 复用同一个会隐藏敌意键的 `__iter__`，所以“保留隐藏键”与“复制时丢弃”在断言下不可区分；变异后测试仍 PASS，但 `_files` 长度 7、直接 `in` 查询为 True。
- 影响：产品代码当前行为正确（复制阶段丢弃，内部键全精确 `str`，`0` 比较）；该变异也被既有 `test_ac_005_01_snapshot_object_is_resident_not_shared` 拦截，故非阻断。但该新增回归未独立证明其声称的驻留不变量。
- 建议：加 `len(_files) == len(paths)` 与 `assertNotIn("evil.txt", stored.snapshot)`（或 `read_bytes` 抛 `RESOURCE_NOT_FOUND`）；拒绝分支可补 `_assert_unchanged()`。
- 是否阻断合并：**否**。FUP-07 产品修复已闭合，本项只影响新测试的证明强度。

## 7. Verdict

**APPROVE_FOR_READY** — **0 P0 / 0 P1 / 1 P2（R1-01，明确非阻断）**。

- FUP-07 五个公开查找入口 + 显式 generation 精确 `int` 在 Head `a73898d` 上真实闭合：base 的 5 条 `RuntimeError` 泄露全部消失，plain lookup/mismatch 语义不变。
- hidden-key 场景在 Head 上 accepted 且驻留存储内部键全精确 `str`、隐藏键无比较/未驻留；仅新增回归的断言强度有 P2 缺口。
- 整项 SR-005 / SR-006 仍 **DRAFT**；AC-005-02/05、AC-006-05 与 Host Runtime 接入仍 **BLOCKED**；本评审不改变这些状态，未 merge、未 mark ready。

## 8. Follow-ups

1. 按 R1-01 补强 hidden-key 测试断言（下一个小 PR 即可，不阻断本 PR）。
2. 合并后在 Issue #141 回填 FUP-07 关闭，并在 PR #143 Round 2 R2-01 处引用本 PR。
3. 继续保持 SR-005 / SR-006 整项 DRAFT；不得据此提升 AC-005-02/05、AC-006-05 或 Host Runtime 状态。

## 9. Review Comment 回读

已通过 GitHub GraphQL 回读确认（新顶层评论，未编辑/删除任何既有评论或 PR body）：

- **databaseId:** `7255425439`
- **URL:** https://github.com/odango-chan/ca-agent-next/pull/144#issuecomment-7255425439
- **作者:** `odango-chan`
- **创建时间:** `2026-11-29T11:54:00Z`
- **正文开头:** `## PR #144 Round 1 独立评审（Head \`a73898d\` / Base \`353b68f\`）` / `**Verdict: APPROVE_FOR_READY**`
- 顶层评论内容与本产物第 7 节判定一致（0 P0 / 0 P1 / 1 P2 R1-01，FUP-07 CLOSED）。