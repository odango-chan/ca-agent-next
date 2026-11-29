# PR #143 Round 1 独立评审

- **Review Round:** 1
- **Repository:** odango-chan/ca-agent-next
- **PR:** #143（OPEN，非 Draft）
- **Base SHA:** `b48511680407e474e4612cfdd9749a0f63e8c648`（main）
- **Head SHA:** `0f9c979fd8661b504f8505b771f4885195fe957a`
- **Worktree:** `/private/tmp/ca-pr143-r1`（branch `review/pr143-r1`）
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，独立上下文；未参与本 PR 或其前序 #142 的实现）
- **Scope:** Issue #141 的残余 FUP-05（`PackageSnapshot._files` 存储/键校验）与 FUP-06（payload/`business_metadata` 注解与文档对齐精确 `dict`）；对照 `catalog.py`、`resolver.py`、`importer.py`、新增测试与 `b485116..0f9c979` 增量（4 文件，+129/−5）。

## 独立性与快照核验

- 本轮为全新上下文评审；未阅读/复用作者自述的测试结论作为结论依据，所有关键行为由下表独立探针在 `/private/tmp/pr143-probes`（worktree 之外）复现。
- `git rev-parse HEAD` = `0f9c979fd8661b504f8505b771f4885195fe957a`（完整 SHA 以 `0f9c979` 开头，符合固定快照）。
- `git merge-base b485116... HEAD` = `b48511680407e474e4612cfdd9749a0f63e8c648`；评审前 `git status --short` 为空。
- import 解析证明：`ca_agent_next.skills.catalog.__file__` 与 `ca_agent_next.skills.resolver.__file__` 均指向 `/private/tmp/ca-pr143-r1/src/...`，非主仓或已安装副本。
- Python：`/Users/xiaotuanzi/ConnectionAgent/ca-agent-next/.venv/bin/python`（3.14.6）；`PYTHONPATH=/private/tmp/ca-pr143-r1/src`。uv 未使用。

## 增量范围

| 文件 | 变化 | 说明 |
|---|---|---|
| `src/ca_agent_next/skills/catalog.py` | +50 | 新增 `_validate_snapshot_storage`；`_validate_batch` 在 `_copy_for_residency` 前调用；复制 try 中新增 `except CatalogError: raise` |
| `src/ca_agent_next/skills/resolver.py` | +13/−5 | `EventEnvelope.payload`/`business_metadata`、`ContinuationRequest.payload` 注解改为 `dict[str, Any]`；docstring 声明精确 dict |
| `tests/test_catalog.py` | +64 | 新增 `test_snapshot_storage_requires_exact_keys_and_mapping_proxy`（hostile str 键、plain dict、hostile Mapping 三例） |
| `tests/test_resolver.py` | +7 | Event/continuation 各补 `MappingProxyType` payload 负例 |

## Test Evidence

| 命令 | 结果 |
|---|---|
| `python -m unittest discover -s tests -p test_catalog.py -v` | **49/49 OK**，exit 0 |
| `python -m unittest discover -s tests -p test_resolver.py -v` | **53/53 OK**，exit 0 |
| `python -m unittest discover -s tests -p test_importer.py` | **124/124 OK**，exit 0 |
| `python scripts/unittest_gate.py --output-dir /private/tmp/ca-pr143-r1-gate` | host 52 / plugin 93 / review-context 86，**617/617 passed，exit 0**（本地输出含环境性 `TRUSTED_SHA_FAIL_CLOSED: MERGE_GROUP_NOT_QUALIFIED` 诊断，但 overall exit 0；CI provenance job 通过） |
| `python -m compileall -q src tests` | exit 0 |
| `git diff --check b485116..HEAD` | exit 0（无空白错误） |
| `gh pr view 143 --json headRefOid,statusCheckRollup` | head 匹配；CI 最终 **6 success + 1 skipped**（Bootstrap Policy Check skipped），Ubuntu 3.12 与 Windows 3.14.6 module tests 均 pass |
| 独立探针 | FUP-05 主矩阵通过但发现 3 种绕过变体（2 种异常逃逸 + 1 种成功驻留非精确键，R1-01）；FUP-06 行为/注解/文档全部符合（R1-03 仅诊断措辞） |

## FUP-05 独立探针

基座：手工构造可正常激活的 `PackageSnapshot({"SKILL.md": ...})` + `SkillImportCandidate`；宿主 `SkillCatalog` 先激活 baseline。每个失败探针均核对 generation、可见 Skill 集与内容签名不变。

| # | `_files` 形态 | 期望 | 实际 | 结论 |
|---|---|---|---|---|
| 1 | `MappingProxyType` 含 raising `__eq__`/`__ne__` 的 `str` 子类键 | `CatalogError(CANDIDATE_INVALID)`，比较计数 0 | `CANDIDATE_INVALID`，reason=`snapshot-key-type`，comparisons=**0**，状态不变 | PASS |
| 2 | plain `dict` | 拒绝 | `CANDIDATE_INVALID`，reason=`snapshot-storage`，状态不变 | PASS |
| 3 | hostile Mapping（`__iter__`/`keys`/`items`/`__len__` 全 raise） | 类型检查先拒绝，hook 调用 0 | `CANDIDATE_INVALID`；iter/keys/items=**0/0/0** | PASS |
| 4 | mappingproxy-like 对象（`__class__` 伪装、iter/items 计数） | 拒绝且 hook 不执行 | `CANDIDATE_INVALID`；hook=**0** | PASS |
| 5 | `MappingProxyType` 包 raising `__iter__` 的 dict 子类 | 仅 `CatalogError` | `CANDIDATE_INVALID`，reason=`RuntimeError` | PASS（归一化） |
| 6 | `MappingProxyType` 包 raising `__len__` 的 dict 子类 | 仅 `CatalogError` | `CANDIDATE_INVALID`，reason=`RuntimeError` | PASS（归一化） |
| 7 | 值含 raising `__bytes__` 的 `bytearray` 子类 | 仅 `CatalogError` | `CANDIDATE_INVALID` | PASS |
| 8 | `_files` 属性访问 raise（类级 property 注入，finally 恢复） | 仅 `CatalogError` | `CANDIDATE_INVALID`，reason=`RuntimeError` | PASS |
| 9 | 合法多键 `MappingProxyType`（精确 str 键） | 不误拒、正常激活 | generation+1，可见集正确 | PASS（无过度拒绝） |
| 10 | **绕过**：`MappingProxyType` 包 dict 子类，其 `__iter__` 隐藏 hostile 键 | 仅 `CatalogError` | 校验视图 `['SKILL.md']`、`items()` 视图含 hostile 键；`PackageSnapshot.__contains__` 触发 `__eq__`，**`RuntimeError: hidden-key-eq` 逃逸**；generation 不变 | **FAIL（R1-01）** |
| 11 | **绕过**：`MappingProxyType` 包 dict 子类，`items()` 谎报 hostile 键 | 仅 `CatalogError` | 同上，`RuntimeError: boom-bypass-eq` 逃逸；comparisons=3 | **FAIL（R1-01，同一根因）** |
| 12 | `items()` 抛自造 `CatalogError("SPOOFED_CODE", details={...})` | 稳定错误码 | 原样传出 `code='SPOOFED_CODE'`、攻击者 details | R1-02 |
| 13 | **绕过（成功变体）**：`MappingProxyType` 包 dict 子类，`__iter__` 隐藏“容忍比较”的 hostile 键 | 拒绝，或驻留键仍为精确 str | 激活**成功**（generation+1）；驻留 `snapshot.paths` 类型为 `['str', 'TolerantKey']`，`all(type(p) is str ...)` = **False** | **FAIL（R1-01，同一根因）** |

### R1-01 根因链

1. `_validate_snapshot_storage`（`catalog.py:920`）用 `keys = list(files)` 枚举键并只检查 `type(key) is str`。对 `MappingProxyType` 包装的 `dict` 子类，`__iter__` 可返回与真实存储不同的视图，校验因此通过。
2. `_copy_for_residency`（`catalog.py:274`）随后 `PackageSnapshot(snapshot._files)`；`PackageSnapshot.__init__`（`importer.py:327`）遍历 `files.items()`，而 `items()` 可返回 hostile 键；`_check_relative_path`（`importer.py:236`）只做 `isinstance(path, str)`，hostile `str` 子类被当作路径接受并写入新建的 `copied` dict。
3. 新 snapshot **没有再次经过 `_validate_snapshot_storage`**；`_validate_candidate` 的 `_SKILL_MD_PATH not in snapshot`（`catalog.py:425`）落到 `PackageSnapshot.__contains__`（`importer.py:356-357`）的 `path in self._files`，dict 查找调用 hostile 键的 `__eq__`，`RuntimeError` 逃出 `activate`。
4. 校验与复制不是同一视图、也不是原子快照：即使没有 `items()` 谎报，校验与复制之间上游 dict 仍可被并发/有状态改写，因此“复制前校验”本身不足以满足 FUP-05 的“只有 `CatalogError` 逃逸”目标。

独立复现输出（节选）：

```text
validation view: ['SKILL.md'] | items view: [('SKILL.md', 59)]
[BYPASS] hiding __iter__ leaked RuntimeError: hidden-key-eq
  File ".../importer.py", line 357, in __contains__
    return isinstance(path, str) and path in self._files
RuntimeError: hidden-key-eq
comparisons: 3
state unchanged: True
```

成功变体证据（节选）：

```text
validation view: ['SKILL.md', 'references/guide.md']
items view: [('SKILL.md', 68), ('references/guide.md', 8)]
[BYPASS] resident hidden-key activation SUCCEEDED gen=2
         path_types=['str', 'TolerantKey'] exact_key_invariant=False
```

影响有两层：(a) `SkillCatalog.activate` 对同进程恶意 candidate 仍可抛非 `CatalogError`（#10/#11），FUP-05 的“唯一错误类型”契约未达成；(b) 即使不触发异常，hostile 键也可随成功激活进入驻留 snapshot（#13），`_validate_snapshot_storage` 宣称的“只含精确 `str` 键”不变量对驻留内容为假。无 generation 部分写入，失败路径仍 fail-closed，故不构成 P0；但这是 PR 唯一 FUP-05 目标的直接失效。

## FUP-06 独立探针

| 输入 | 期望 | 实际 |
|---|---|---|
| Event payload `MappingProxyType` / `OrderedDict` / `UserDict` / `dict` 子类 | `RESOLVER_EVENT_INVALID` | 全部 `ResolverError(EVENT_INVALID)` |
| Event `business_metadata` 同上 4 类 | `RESOLVER_EVENT_INVALID` | 全部 `ResolverError(EVENT_INVALID)` |
| Continuation payload 同上 4 类 | `RESOLVER_CONTINUATION_INVALID` | 全部 `ResolverError(CONTINUATION_INVALID)` |
| 合法精确 dict payload（continuation） | 通过输入校验，返回正常 `CONTINUATION_NOT_FOUND` | accepted=False、code=`CONTINUATION_NOT_FOUND` |
| 嵌套精确 `dict/list/tuple/str/int/float/bool/None` | 正常规范化 | digest 成功；键序稳定；tuple/list 等价 |
| 嵌套 `MappingProxyType`/`OrderedDict`/`UserDict`/dict 子类/str、int、float 子类/非 str 键/NaN | 仅 `EVENT_INVALID` | 全部 `ResolverError(EVENT_INVALID)` |
| `True` vs `1`、`False` vs `0` | 摘要不同（bool/int 区分） | 两组 digest 均不同 |
| 注解 | `dict[str, Any]` | `typing.get_type_hints` 三处均为 `dict[str, typing.Any]` |
| docstring | 声明精确 dict，仅以否定方式提及 Mapping | Event/Continuation 均含“精确的 dict”；无误导性 `Mapping[str` 正向声明 |

FUP-06 结论：**CLOSED**。行为、注解、docstring 与 JSON object 语义一致；`Mapping` 子类均按各自文档化错误码拒绝。仅诊断措辞残留（R1-03）。

## 回归检查

- **合法激活/复制隔离**：独立探针确认驻留 snapshot 与源 snapshot 非同一对象、`_files` 代理非同一对象；激活后改源 candidate 的 `skill_md` 与 `snapshot._files`，驻留内容与 generation 均不变。
- **Continuation replay/ended/STALE/并发**：由 `53/53` resolver 套件覆盖并通过，重点用例：`test_ac_006_06_duplicate_replays_original_result_idempotently`、`test_ac_006_06_ended_run_rejects_new_message_but_replays_receipts`、`test_ac_006_06_late_message_is_isolated`（`CONTINUATION_STALE`）、`test_ac_006_06_pins_original_catalog_generation`、`test_concurrent_duplicate_continuation_is_idempotent`、`test_concurrent_replay_selects_once_and_reuses_result`。
- **批校验原子性**：所有失败探针均确认 generation/可见集/内容签名不变；`_validate_batch` 在整批成功后才进入 `activate` 的锁内代际构造。
- **错误码**：FUP-05 主矩阵均为 `CATALOG_CANDIDATE_INVALID`（含 `snapshot-storage`/`snapshot-key-type` 细分 reason）；FUP-06 均为稳定 `EVENT_INVALID`/`CONTINUATION_INVALID`。
- **`_validate_batch` 的 CatalogError 细节保留**：机械上成立（R1-02 探针看到 code/details 原样传出），但该分支在复制路径内没有内部 `CatalogError` 来源，只可能被不可信 `items()`/属性代码触发，因此同时带来错误码伪造面（见 R1-02）。

## Findings

### P0

无。

### P1

**R1-01（P1）FUP-05 未闭合：校验键视图与复制 `items()` 视图可分离，hostile str 键仍以非 `CatalogError` 逃逸。**

- 位置：`catalog.py:920-960`（`_validate_snapshot_storage` 只用 `list(files)`）、`catalog.py:978`（复制）、`importer.py:327`（`files.items()`）、`importer.py:356-357`（`__contains__` 成员比较）。
- 复现：见 FUP-05 表 #10/#11 与上文输出；`MappingProxyType` 包装的 `dict` 子类用 `__iter__` 隐藏 hostile 键（或 `items()` 谎报），校验通过；复制把 hostile `str` 子类键写入新 snapshot；`_validate_candidate` 的 `in` 比较调用 `__eq__`，`RuntimeError` 逃出 `activate`。
- 影响：直接违背 PR 唯一 FUP-05 目标；无 generation 变更（仍 fail-closed），但不是 `CatalogError`，调用方的稳定错误契约失效。非 P0：未观察到数据损坏或部分驻留。
- 建议修复：复制完成后对 `frozen.snapshot` 再执行一次存储校验（或直接校验复制后的 `_files` 键）再做成员/读取；同时让 `PackageSnapshot.__init__`/`_check_relative_path` 在任何比较前以 `type(path) is not str` 拒绝非精确键（纵深防御）；补两个负例：隐藏 `__iter__` 与谎报 `items()` 的 `MappingProxyType`-over-dict-subclass。
- 说明：作者新增的 `test_snapshot_storage_requires_exact_keys_and_mapping_proxy` 覆盖了直接 hostile 键/plain dict/hostile Mapping 三例，但未覆盖“校验视图与复制视图分离”这一类，因此 49/49 全绿不构成 FUP-05 闭合证据。

### P2

**R1-02（P2）`except CatalogError: raise` 会把不可信存储自造的 CatalogError 原样传出，允许错误码/细节伪造。**

- 位置：`catalog.py:978-980`。
- 证据：`MappingProxyType` 包装的 dict 子类在 `items()` 中 `raise CatalogError("SPOOFED_CODE", ..., details={"attacker": "chosen"})`；`activate` 原样抛出 `code='SPOOFED_CODE'`、攻击者 details（不在 `CATALOG_ERROR_CODES` 中）。
- 影响：仍为 `CatalogError`，且不改变状态，故非阻断；但稳定错误码集合与诊断细节不再由 Catalog 独占。`_copy_for_residency` 内没有合法的内部 `CatalogError` 来源（`PackageSnapshot` 抛 `SkillImportError`，dataclass `replace` 不抛 `CatalogError`），该分支当前实际只服务不可信代码。
- 建议：删除该分支（统一 wrap 为非 CatalogError 的 `CANDIDATE_INVALID`），或仅重新映射已知内建码；补“不可信 items 抛 CatalogError”负例。

**R1-03（P2）诊断消息仍写 “must be a mapping”，与精确 dict 契约不一致。**

- 位置：`resolver.py:665`、`resolver.py:671`、`resolver.py:795`。
- 证据：`MappingProxyType`/`OrderedDict`/`UserDict` 是 mapping，却被这些消息拒绝；注解与 docstring 已改为精确 dict。
- 影响：仅诊断措辞，无功能缺陷；建议改为 “must be an exact dict (JSON object)”，与 FUP-06 对齐。

## FUP 闭合表

| ID | 状态 | 依据 |
|---|---|---|
| FUP-05 | **NOT CLOSED** | 主矩阵 9 项通过、3 项失败（#10/#11 逃逸 `RuntimeError`，#13 驻留非精确键，均同一根因 R1-01）；#12 为 R1-02 探针 |
| FUP-06 | **CLOSED** | Event/continuation 顶层与嵌套仅接受精确 JSON 内建类型；4 类 Mapping 均按文档码拒绝；注解/docstring 精确 dict；bool/int 区分正确；仅余 R1-03 措辞问题 |

## Verdict

**NEEDS_REVISION**（R1-01 P1 阻断；0 P0；R1-02/R1-03 为 P2）。FUP-06 已闭合，FUP-05 未闭合，故不满足 `APPROVE_FOR_READY` 条件。

## 边界与 Follow-ups

1. 修 R1-01：复制后再次校验存储 + 复制边界拒绝非精确 str 键；补隐藏 `__iter__`/谎报 `items()` 负例后重新独立评审。
2. R1-02、R1-03 同批清理。
3. 整项 SR-005 / SR-006 仍 **DRAFT**；AC-005-02/05、AC-006-05 与 Host Runtime 接入仍 **BLOCKED**；本评审不改变上述状态，不作产品/系统 E2E 声明。
4. 未修改产品代码或测试，未 merge，未 mark ready。

## 评审评论回读

- **类型:** 新增 top-level review comment；未编辑/删除既有评论，未编辑 PR body。
- **Posted:** 2026-11-29T11:28:41Z
- **databaseId:** `7255138221`
- **URL:** https://github.com/odango-chan/ca-agent-next/pull/143#issuecomment-7255138221
- **GraphQL 回读:** `comments(last: 1)` 返回上述 databaseId/URL，body 以 `## PR #143 Round 1 独立评审（Head \`0f9c979\` / Base \`b485116\`）` 开头，作者 `odango-chan`。
- **评审文件首个 commit:** `2c92f6294ef40b118a5776842e5ed33e72797703`；本节追加后的最终 HEAD 以远端 `review/pr143-r1` 为准。

---
（End of review artifact.）