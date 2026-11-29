# PR #143 Round 2 独立评审（Head `a10bfbd` / Base `b485116`）

- Review Round: 2
- Reviewer: DeepSeek Harness 子 Agent（模型 deepseek-v4.1-flash-1017；独立上下文，未参与代码编写）
- Time: 2026-11-29T19:55:00+08:00
- Repository: odango-chan/ca-agent-next
- PR: #143 `fix(skills): guard snapshot storage and align payload types (#141)`（OPEN，Draft=false；仅评审，未 merge、未 mark ready）
- Base: `b48511680407e474e4612cfdd9749a0f63e8c648`（main）
- Head: `a10bfbd54a979fab75d2a1969c16d1ce031d9f9a`（完整 SHA，已核对 `git rev-parse HEAD`）
- Worktree: `/private/tmp/ca-pr143-r2`，branch `review/pr143-r2`
- 独立导入证明：`PYTHONPATH=/private/tmp/ca-pr143-r2/src ... python -c "import ca_agent_next.skills.catalog..."` 输出 `/private/tmp/ca-pr143-r2/src/ca_agent_next/skills/catalog.py`，不是主 checkout。
- 独立探针：`/private/tmp/pr143-r2-probes/probe.py`（95 项，95 PASS / 0 FAIL）与 `/private/tmp/pr143-r2-probes/public_api_leak.py`；探针不在仓库内，未修改任何产品代码或测试。
- 依赖环境：`/Users/xiaotuanzi/ConnectionAgent/ca-agent-next/.venv/bin/python`（Python 3.14.6）；uv 未使用。

## Verdict

**APPROVE_FOR_READY** — **0 P0 / 0 P1 / 1 P2**。R1-01、R1-02、R1-03 均闭合；FUP-05 的 Catalog 激活/驻留向量闭合，FUP-06 闭合。唯一新 Finding **R2-01（P2）** 是既有公开查找 API 的错误类型残余，非产品热路径、无状态变更，明确非阻断。

整项 SR-005 / SR-006 仍 **DRAFT**；AC-005-02/05、AC-006-05 与 Host Runtime 接入仍 **BLOCKED**。本评审只覆盖 PR #143 的模块级加固，不改写整项状态。

## 范围与 Delta

| 范围 | 内容 |
|---|---|
| 本轮 delta `0f9c979..a10bfbd` | 4 files, +66/−7：`catalog.py`（+9/−2）、`importer.py`（+1/−1）、`resolver.py`（+3/−3）、`test_catalog.py`（+56） |
| 累计 delta `b485116..a10bfbd` | 5 files, +193/−10：`catalog.py`、`importer.py`、`resolver.py`、`test_catalog.py`、`test_resolver.py` |
| 已读 | PR #143 body 与 Round 1 评论（databaseId `7255138221`）；Issue #141（FUP-01～06）；`catalog.py`、`importer.py`、`resolver.py` 相关实现与 docstring；`test_catalog.py`、`test_resolver.py` 新增/相关用例；`0f9c979..a10bfbd` 与 `b485116..a10bfbd` 全量 diff；Round 1 产物。 |
| 未改 | 未修改 `src/**`、`tests/**`、PR body、历史评论；未 merge、未 mark ready。 |

本轮实际产品改动只有三处：`_check_relative_path` 的精确 `str` 检查（`importer.py:243`）、Catalog 复制前/复制后的 snapshot 存储校验（`catalog.py:920-997`）、resolver 注解/文案精确 `dict` 对齐（`resolver.py:281-282`、`424`、`665/671/795`）。新增测试 `test_snapshot_copy_cannot_hide_non_string_keys`（`test_catalog.py:1153`）。

## R1 Finding 闭合表

| ID | Round 1 结论 | 本轮结论 | 关键证据 |
|---|---|---|---|
| R1-01（P1，FUP-05） | `list(files)` 与复制 `items()` 视图可分歧；hidden hostile key 经复制进入新 snapshot，随后成员比较泄漏 `RuntimeError`，或可能以非精确键驻留 | **CLOSED**（Catalog 激活向量） | 复制前 `_validate_snapshot_storage` + `PackageSnapshot.__init__` 精确 `str` 检查 + 复制后对 `frozen.snapshot` 再校验；独立 probe A1～A8 全部通过；直接 `PackageSnapshot` 非 `str` 键抛 `SkillImportError(PACKAGE_PATH_INVALID)`；激活失败时 generation/visible set 不变，hostile 比较计数 0。残余公开查找 API 见 R2-01（P2，独立问题）。 |
| R1-02（P2，FUP-05） | 不可信 storage 可在 `items()` 抛出伪造 `CatalogError("SPOOFED_CODE")`，经 `except CatalogError: raise` 原样传出 | **CLOSED** | `except CatalogError: raise` 已删除；复制/存储异常统一映射 `CANDIDATE_INVALID`；probe B1～B5 覆盖 spoof `CatalogError`、`SkillImportError`、`RuntimeError`、`__iter__` 异常、`items` descriptor 异常；仅稳定码逃出，无 spoof code，状态不变。 |
| R1-03（P2，FUP-06） | 拒绝文案仍说 “mapping”，与精确 `dict` 契约不一致 | **CLOSED** | 三处文案改为 “plain JSON object (dict)”；`EventEnvelope.payload/business_metadata` 与 `ContinuationRequest.payload` 注解均为 `dict[str, Any]`；`get_type_hints` 与运行时节流/拒绝矩阵通过。 |

### R1-01 独立探针矩阵

全部在 Head `a10bfbd` 的 worktree 执行；基线 Catalog 先激活合法 `baseline-skill`，每个失败用例后比较 generation、skill_ids、skill_md、snapshot.paths 与字节签名。

| Probe | 对抗 storage | 观测 | 结果 |
|---|---|---|---|
| A1 | `MappingProxyType(dict subclass)`：`__iter__`/`keys`/`__len__` 隐藏 non-`str` 键，`items()` 揭示带 raising `__eq__`/`__ne__`/`__hash__` 的 `str` 子类键 | `CatalogError(CANDIDATE_INVALID)`；hostile eq/ne 计数 0；generation/visible set 不变 | PASS |
| A2 | 同上，进一步隐藏 `keys()` 与 `__len__` | 同 A1 | PASS |
| A3 | 普通 dict + 可见 raising `str` 子类键 | `_validate_snapshot_storage` 在任何比较前按 `type(key) is not str` 拒绝；计数 0 | PASS |
| A4 | 普通 dict + always-equal tolerant `str` 子类键 | `CANDIDATE_INVALID`；计数 0 | PASS |
| A5 | 普通 dict + `int` / `tuple` 非字符串键 | `CANDIDATE_INVALID` | PASS |
| A6 | 精确 `str` 键 `SKILL.md` + `skill.md` casefold 冲突 | 复制时 `PackageSnapshot` 拒绝，归一化为 `CANDIDATE_INVALID`；无部分驻留 | PASS |
| A7 | 所有视图（`__iter__`/`keys`/`__len__`/`items`）都隐藏 hostile 键 | 激活成功，但复制后的驻留 snapshot 路径仅 `('SKILL.md',)`，hidden key 未驻留，计数 0 | PASS（行为注记） |
| A8 | `items()` 先给出合法 `SKILL.md`，随后抛 `RuntimeError` | `CANDIDATE_INVALID`；无部分驻留；generation 不变 | PASS |
| D1 | 直接 `PackageSnapshot(BadItems)`，第二项键为 `int` | `SkillImportError(PACKAGE_PATH_INVALID)` | PASS（已记录行为） |
| D2 | 直接 `PackageSnapshot({RaisingKey("evil.txt"): b"evil"})` | `SkillImportError(PACKAGE_PATH_INVALID)`；hostile 比较 0 | PASS |
| D3 | 直接 `PackageSnapshot(MappingProxyType(HiddenIterDict))`，`items()` 揭示 hostile 键 | `SkillImportError`；比较 0 | PASS |

A7 的说明：隐藏键对所有公开视图都不可见，复制按 `items()` 的权威视图建立新 snapshot，因此该隐藏条目被丢弃；驻留内容只含精确键，没有 “resident with non-exact key”。这是恶意 mapping 的信息不可判定边界，不构成安全回归，也不影响合法路径。

### R1-02 独立探针矩阵

| Probe | storage 行为 | 观测 |
|---|---|---|
| B1 | `items()` 抛 `CatalogError("SPOOFED_CODE")` | `CANDIDATE_INVALID`；错误码/消息/details 无 `SPOOFED_CODE`；状态不变 |
| B2 | `items()` 抛 `SkillImportError("SPOOF_IMPORT")` | `CANDIDATE_INVALID`；无 spoof code；状态不变 |
| B3 | `items()` 抛 `RuntimeError` | `CANDIDATE_INVALID`；状态不变 |
| B4 | `__iter__()` 抛 `CatalogError("SPOOFED_ITER")` | `_validate_snapshot_storage` 捕获并归一化为 `CANDIDATE_INVALID`；状态不变 |
| B5 | `items` 是 raising descriptor，抛 `CatalogError("SPOOFED_DESCRIPTOR")` | `CANDIDATE_INVALID`；无 spoof code；状态不变 |

### R1-03 / FUP-06 独立探针矩阵

| Probe | 观测 |
|---|---|
| 注解 | `typing.get_type_hints(EventEnvelope)`：`payload`、`business_metadata` 均为 `dict[str, Any]`；`ContinuationRequest.payload` 为 `dict[str, Any]` |
| docstring | Event 明确 “精确的 ``dict``（JSON object），不接受 ``Mapping`` 子类”；Continuation 明确 “精确的 ``dict``（JSON object）” |
| Event 顶层 | `MappingProxyType` / `OrderedDict` / `UserDict` / dict 子类分别作为 `payload` 与 `business_metadata`，均 `ResolverError(EVENT_INVALID)`；消息含 “plain JSON object (dict)”，不含 “mapping” |
| Continuation 顶层 | 同上四类作为 `payload`，均 `ResolverError(CONTINUATION_INVALID)`；消息对齐；无 Provider 调用、run revision 不变 |
| 嵌套值 | 精确 JSON 内建（`dict`/`list`/`tuple`/`str`/`int`/`bool`/`None`/有限 `float`）被接受；`bool` 与 `int` 摘要不同；嵌套 `MappingProxyType`/`OrderedDict`/dict 子类均 `EVENT_INVALID` |
| 合法 continuation | 含嵌套精确内建的 payload 被接受（`CONTINUATION_RESUMED`），Provider 调用计数不变 |

## New Findings

### P2

#### R2-01 公开查找 API 仍以 `isinstance(str)` 接受 hostile `str` 子类，`RuntimeError` 可逃出

- **位置：** `src/ca_agent_next/skills/importer.py:356-357`（`PackageSnapshot.__contains__`）；`src/ca_agent_next/skills/catalog.py:1066`（`CatalogGeneration.get`）、`1080`（`CatalogGeneration.__contains__`）、`1116`（`SkillCatalog.__contains__`）、`1139`（`SkillCatalog.get`）。
- **问题：** 这些公开入口仍用 `isinstance(x, str)` 放行 `str` 子类，随后执行 `path in self._files` / `skill_id in self.skills`。dict 查找会比较保存的精确 `str` 键与 hostile 子类参数，调用其 raising `__eq__`，异常不是 `SkillImportError`/`CatalogError`。这是 FUP-05 所述 “成员查找” 的残余，但**不经过 Catalog 激活复制路径**：`activate` 内部所有路径使用精确常量或已校验的精确 `str`，驻留键也已精确。
- **独立证据（`/private/tmp/pr143-r2-probes/public_api_leak.py`）：**

  ```text
  PackageSnapshot.__contains__: leaked RuntimeError: hostile-eq (eq_calls=1)
  CatalogGeneration.get: leaked RuntimeError: hostile-eq (eq_calls=1)
  CatalogGeneration.__contains__: leaked RuntimeError: hostile-eq (eq_calls=1)
  SkillCatalog.get: leaked RuntimeError: hostile-eq (eq_calls=1)
  ```

- **为何 P2 / 非阻断：** 仅调用方主动传入恶意 `str` 子类时触发；无 Catalog 状态变更、无驻留污染、无产品热路径（Resolver/Skill 链路不调用这些公开查找 API 的 hostile 参数）；失败仍是 fail-closed。它不推翻 R1-01 的激活闭合结论，但 PR body “成员查找不再泄漏” 的表述应限定为驻留键/复制路径。
- **建议：** 在查找前统一要求 `type(x) is str`（或显式拒绝为稳定错误），覆盖 `PackageSnapshot.__contains__`、`CatalogGeneration.get/__contains__`、`SkillCatalog.get/__contains__`；补 hostile-key 负例。可作为独立小 PR，不要求本 PR 阻塞。

## 回归验证

| 项目 | 证据 |
|---|---|
| 合法 Catalog 激活/驻留隔离 | Probe `REG/catalog activation resident`、`REG/catalog source isolation`：activation generation=1、仅 `iso-skill`；激活后 `object.__setattr__` 改写源 `skill_md`/`snapshot._files`，驻留 candidate 内容与字节不变。 |
| Catalog 失败原子性 | R1-01/R1-02 每个失败用例比较签名，generation 与可见集合不变；A8 证明复制中途失败无部分驻留。 |
| Resolver replay | `REG/resolver replay same run`：同 Event 两次解析返回同一 run_id，selector 只调用 1 次。 |
| Continuation accepted / STALE / ended / replay | `REG/resolver continuation accepted`（`CONTINUATION_RESUMED`）、`REG/resolver stale isolated`（`CONTINUATION_STALE`）、`REG/resolver continuation replay`（同一 outcome 对象）、`REG/resolver ended rejects`（`CONTINUATION_RUN_ENDED`）；绑定后 Provider 计数不变。 |
| Resolver 并发 | 16 线程同 Event：无异常，16 个结果只有 1 个 run_id，selector 1 次；对应测试套件中的并发用例也通过。 |
| Importer | 124/124 PASS；`_check_relative_path` 精确化未改变合法包路径行为。 |
| Resolver 全量 | 53/53 PASS（含 replay/ended/STALE/concurrency、hostile 输入、Provider 违约）。 |
| Catalog 全量 | 50/50 PASS（含新增 hidden-key 用例与既有全部负例）。 |

## 测试与 CI

| 命令（worktree + `PYTHONPATH=/private/tmp/ca-pr143-r2/src`） | 结果 |
|---|---|
| `python -m unittest discover -s tests -p test_catalog.py` | `Ran 50 tests` / `OK` / exit 0 |
| `python -m unittest discover -s tests -p test_resolver.py` | `Ran 53 tests` / `OK` / exit 0 |
| `python -m unittest discover -s tests -p test_importer.py` | `Ran 124 tests` / `OK` / exit 0 |
| `python scripts/unittest_gate.py --output-dir /private/tmp/ca-pr143-r2-gate` | host 52/52、plugin 93/93、review-context 86/86、total **618/618**；`overall_exit_code=0`；exit 0 |
| `python -m compileall -q src tests` | exit 0 |
| 独立 probe | 95 probes / 95 PASS / 0 FAIL |

gate 日志中的 `TRUSTED_SHA_FAIL_CLOSED: ValueError: MERGE_GROUP_NOT_QUALIFIED` 来自既有 provenance 负例测试，该测试仍通过，不是 gate 失败；`summary.json` 的 `exit_code` 与 `overall_exit_code` 均为 0。

PR CI（`gh pr view 143 --json headRefOid,statusCheckRollup`，head 已核对 `a10bfbd54a979fab75d2a1969c16d1ce031d9f9a`）：

- effective `gh pr checks`：**6 pass + 1 skipped**（Bootstrap Policy Check skipped），无 failed。
- `statusCheckRollup` 原始计数为 `SUCCESS=6 / SKIPPED=2 / CANCELLED=3`；CANCELLED 是更早被新 run 替代的重复 run，不是失败。Ubuntu 3.12 与 Windows 3.14.6 module tests 均 SUCCESS。

## Boundary 与 Follow-ups

- 整项 SR-005（AC-005-02/05、Schema-only）与 SR-006（AC-006-05、Host Runtime 接入）仍 **DRAFT/BLOCKED**；本 PR 只关闭 Issue #141 的 FUP-05/06 非阻断残余。
- 不把 R2-01 写成 P1/P0；它是公开 API 错误类型一致性残余，非产品功能失败。
- Follow-up F1：为 R2-01 增加统一精确 `str` 查找校验与负例（建议独立小 PR）。
- Follow-up F2（测试质量）：新增 `test_snapshot_copy_cannot_hide_non_string_keys` 的 `_LyingItemsDict.items` 仍委托 `super().items()`，实际是 “hidden `__iter__` + items 揭示”，并未测试 “items 也隐藏” 的真正 lying 变体；建议补一个真正 lying `items()` 用例（独立 probe 已证明其行为：拒绝或安全丢弃且驻留键精确），并补直接 `PackageSnapshot` 非 `str` 键负例。
- 本轮未发现 P0/P1；未发现 Product/Test 改动越界；未 merge、未 mark ready。

## Comment Read-back

- databaseId: **7255295174**
- URL: https://github.com/odango-chan/ca-agent-next/pull/143#issuecomment-7255295174
- GraphQL 回读：author `odango-chan`、createdAt `2026-11-29T11:42:29Z`；body 含 `APPROVE_FOR_READY` 与产物链接 `d64fc1b6c0ed7232740ae73ec08f0ad2f91f45ed`。
- 产物首次提交（评论中的链接）：`d64fc1b6c0ed7232740ae73ec08f0ad2f91f45ed`；本文件在追加本回读后再次提交并 push，最终 branch HEAD 见最终答复。
