# PR #142 Round 2 独立评审

- **Review Round:** 2
- **Repository:** odango-chan/ca-agent-next
- **PR:** #142（OPEN；整项 SR-005/SR-006 仍 DRAFT）
- **Base SHA:** `09294a509670411def6fe0800a2d6bbcc108600e`（main）
- **Head SHA:** `cab53b0723cdfd7f08da09cf7dbe36a2f54d0ff9`（`cab53b0`）
- **Reviewer:** DeepSeek Harness 子 Agent（fresh context；未参与实现）
- **Review Scope:** Issue #141 FUP-01～04；Round 1 R1-01～04 关闭核对；`git diff 266f279..cab53b0`（4 文件，+152/−21，1 commit）与 `git diff 09294a5..cab53b0`（4 文件，+574/−49）；`catalog.py`、`resolver.py`、两测试文件全量复读；独立对抗探针；回归、门禁与 CI 实跑。

## 独立性

- 本人未编写本 PR 的任何产品代码或测试；评审在工作树 `/private/tmp/ca-pr142-r2`（分支 `review/pr142-r2`）固定快照上进行，未修改 `src/` 或 `tests/`。
- 所有 R1/FUP 结论来自本人独立探针（`/private/tmp/pr142-r2-probes/`，未入库）与直接源码核对；未把 PR 测试的断言当作独立证据。
- 已阅读 PR #142 正文、Round 1 评论 `7254837580` 与 artifact `reviews/PR-142/round-1-266f279.md` @ `534a415`、Issue #141；PR 的 4 个变更文件已全量阅读，未发现夹带无关改动。

## Scope / Delta

| 文件 | 累积 `09294a5..cab53b0` | 相对 Round 1 `266f279..cab53b0` |
|---|---|---|
| `src/ca_agent_next/skills/catalog.py` | +25/−9：`_safe_type_name`、精确 `dict` 字段映射、resource path 检查前移、batch/copy 安全类型名 | +2/−2：`_safe_type_name(exc)` ×2 |
| `src/ca_agent_next/skills/resolver.py` | +118/−39：`_safe_type_name`/`_invoke_provider`、Event/Continuation/JSON/Provider 枚举/模型 ID 精确类型 | +30/−16：身份比较、provider 方法读取、诊断类型名 |
| `tests/test_catalog.py` | +105：hostile 负例 | +35：batch 异常名、hostile snapshot `_files` |
| `tests/test_resolver.py` | +326/−1：hostile 负例/归一化、main guard 调整 | +85/−3：R1 四项负例、测试类前移 |

无 docs、CI、lock、依赖或产品入口变更。

## Test Evidence

环境：cwd `/private/tmp/ca-pr142-r2`，`PYTHONPATH=/private/tmp/ca-pr142-r2/src`，解释器 `/Users/xiaotuanzi/ConnectionAgent/ca-agent-next/.venv/bin/python`。导入解析实测：

```
/private/tmp/ca-pr142-r2/src/ca_agent_next/__init__.py
/private/tmp/ca-pr142-r2/src/ca_agent_next/skills/resolver.py
/private/tmp/ca-pr142-r2/src/ca_agent_next/skills/catalog.py
```

| 命令 | 结果 |
|---|---|
| `python -m unittest discover -s tests -p test_catalog.py -v` | **48/48 PASS**，`OK` |
| `python -m unittest discover -s tests -p test_resolver.py -v` | **53/53 PASS**，`OK` |
| `python -m unittest discover -s tests -p test_importer.py` | **124/124 PASS**，`OK` |
| `python scripts/unittest_gate.py --output-dir /private/tmp/ca-pr142-r2-gate` | **616/616 PASS**（host 52 / plugin 93 / review-context 86），`overall_exit_code=0` |
| `python -m compileall -q src tests` | exit 0 |
| `python tests/test_resolver.py` / `python tests/test_catalog.py`（direct script） | 53/53、48/48 `OK`（新增类已在 main guard 之前） |
| `gh pr view 142 --json headRefOid,statusCheckRollup` | Head `cab53b0...`；有效 check 全部 `COMPLETED SUCCESS`（旧 run 的 CANCELLED/重复项为被取代记录，Bootstrap 为 SKIPPED） |
| `git status --short`（写 artifact 前） | 空 |

## R1-01～04 关闭核对（独立探针）

| R1 | 结论 | 独立探针证据 |
|---|---|---|
| **R1-01** `_canonical_json_value` 的 type-membership `in` 调用恶意元类 `__eq__` | **CLOSED** | 恶意元类（`__eq__`/`__ne__` 均抛 `RuntimeError`）的 `list`/`tuple`/`dict`/`str`/`int` 子类，单层、深层嵌套、以及 hostile dict key，分别经 `resolve_new_event` 与 `resolve_continuation` 公共 API 提交；计数器 `eq=0/ne=0`，仅 `ResolverError`（`EVENT_INVALID` / `CONTINUATION_INVALID`），无 `RuntimeError`；`_events`/`_runs`/`receipts`/`wait_consumed` 不变；失败后合法 continuation 仍可 accepted |
| **R1-02** 非 JSON 诊断使用 `type(value).__name__` | **CLOSED** | 元类 `__name__` raising 与返回 `123` 两种非 JSON 值：`_safe_type_name` 均返回 `<unknown>`；Event 为 `EVENT_INVALID`、continuation 为 `CONTINUATION_INVALID`，`details["valueType"] == "<unknown>"`，无诊断二次异常 |
| **R1-03** Provider 方法属性在 `_invoke_provider` try 外读取 | **CLOSED** | 构造期可检查、第二次读取抛 `RuntimeError` 的 property/描述符 Provider：schema/when/facts/ids 四个非模型 Provider 均稳定 `PROVIDER_INVALID`（`details["provider"]` 分别为 `schema_qualifier`/`when_evaluator`/`run_facts`/`run_ids`），零 Run/零 event 登记；selection model 同型失败稳定为 `MODEL_FAILED` outcome 而非异常；Provider 抛出的自定义 `ResolverError` 与其子类均原样保留 |
| **R1-04** Catalog batch/copy 异常使用 `type(exc).__name__` | **CLOSED（指定两处）** | batch 迭代器抛元类 `__name__` raising / 返回非 str 的异常 → 仅 `CatalogError(BATCH_INVALID)`，`details["reason"] == "<unknown>"`，generation 保持 0；copy 路径 hostile snapshot `_files.items()` 抛同类异常 → 仅 `CatalogError(CANDIDATE_INVALID)`，`reason == "<unknown>"`；hostile candidate `__dict__` 在迭代前拒绝；失败后已有 generation 不变 |
| **测试结构** 新增类移到 `unittest.main()` 之前 | **CLOSED** | 两个测试文件均只有一个末尾 main guard；direct-script 运行包含新增用例（resolver 53、catalog 48） |

## FUP 关闭状态

| FUP | 状态 | 依据 |
|---|---|---|
| FUP-01 resource path 先精确类型后相等 | **CLOSED** | hostile `ResourceEntry.path`（`__eq__`/`__ne__` 计数并抛错）→ 仅 `CatalogError(CANDIDATE_INVALID)`，比较计数 0，generation 0 |
| FUP-02 plain-dict 实例字段 + 安全元类名 + hostile dict 不迭代 | **CLOSED** | int/hostile 键、`__name__` raising/非 str 键均归一 `<unknown>` 并 `CANDIDATE_INVALID`；hostile `__dict__` 在迭代前拒绝，计数 0 |
| FUP-03 Event/Continuation/JSON/Provider 枚举/模型 ID 精确类型 | **CLOSED** | R1-01/R1-02 探针 + Event/Continuation 字段/嵌套 JSON/枚举/模型 ID 子类全部稳定 `ResolverError`，零新 Run/零 mutation |
| FUP-04 非模型 Provider 失败归一 + 构造期可检查 | **CLOSED** | R1-03 探针；`ValueError`/`RuntimeError`/`LookupError`/`OSError`/property 晚期失败均 `PROVIDER_INVALID`；不可检查 Provider 构造期 `CONFIGURATION_INVALID`；零 Run |

## Findings

### P0

无。

### P1

无。

### P2

**R2-01（P2，非阻断；pre-existing at Base）hostile `PackageSnapshot` 键可绕过copy 异常并以非 `CatalogError` 泄漏。**

- 位置：`src/ca_agent_next/skills/catalog.py:312`（`_copy_for_residency` 用 `PackageSnapshot(snapshot._files)` 重建快照）与 `catalog.py:425`（`_SKILL_MD_PATH not in snapshot`）；`PackageSnapshot.__contains__`/`_resolve` 最终落到 `importer.py:356-357` 的 dict 查找，`importer.py:243` 只做 `isinstance(path, str)`。
- 复现 A（契约泄漏）：用公开 `PackageSnapshot({HPath("SKILL.md"): bytes})` 构造快照，`HPath` 是 `str` 子类，`__eq__` 仅在比较对象为精确 `str` 且值为 `"SKILL.md"` 时抛 `RuntimeError`、`__ne__` 保持正常；`dataclasses.replace(valid, snapshot=...)` 后 `SkillCatalog.activate` 在 `_validate_candidate` 的 `"SKILL.md" not in snapshot` 处泄漏 `RuntimeError("boom-lookup")`，而非 `CatalogError`；generation 保持 0、无驻留。相同探针在 Base `09294a5` 同样泄漏，非本 PR 新增。
- 复现 B（不变量绕过，同根因）：键为 `HPath("evil.txt")` 且 `__hash__` 与 `"SKILL.md"` 相同时，快照可激活（generation 1），驻留键实际为 `"evil.txt"`；但攻击者本可直接以 `"SKILL.md"` 命名同一份字节，未获得额外能力，且本阶段没有下游读取快照资源。
- 影响：仅影响刻意构造 `str` 子类并直注 `PackageSnapshot` 的恶意/异常调用方；泄漏路径 fail-closed（无 generation 前进、无 Run/驻留 mutation），属 Issue #141 声明的“防御纵深/错误类型一致性”类，不应升为 P0/P1。R1-04 指定的两处 `type(exc).__name__` 已确实修复，故不影响 R1-04 关闭结论。
- 建议：在 `_copy_for_residency` 重建后要求 snapshot 路径键为精确 `str`；或把 `_validate_candidate` 整体包在 `except CatalogError: raise; except Exception as exc: _raise(CANDIDATE_INVALID, reason=_safe_type_name(exc))` 中；补公开构造 hostile 键负例。

**R2-02（P2，非阻断）`EventEnvelope`/`ContinuationRequest` 的 payload 注解仍为 `Mapping`，运行时已收窄为精确 `dict`。**

- 位置：`resolver.py:279-280`、`resolver.py:421`。
- 复现：`MappingProxyType({"text": "hello"})` 与 `OrderedDict` 作为 Event payload 均被 `EVENT_INVALID` 拒绝；普通 `dict` 正常。FUP-03 的“精确内建类型”意图明确，但类型注解未同步，Round 1 follow-up #2 仍未关闭。
- 影响：合法按注解使用 Mapping 的调用方会得到 false positive；当前产品路径未使用该形态，属 API contract/文档不一致，非阻塞。
- 建议：注解改为 `dict[str, Any]`，或在类文档明确“仅精确 dict”。

### 范围外观察

- `_safe_type_name`/`_invoke_provider` 捕获 `Exception` 而非 `BaseException`；恶意元类/Provider 抛 `SystemExit`/`KeyboardInterrupt` 时仍会逃逸。这是 Python 常规边界（避免吞掉中断），不作为本 PR finding。

## 回归核对

| 项目 | 结果 |
|---|---|
| 合法 plain JSON（`dict`/`list`/`tuple`/`str`/`int`/`float`/`bool`/`None`、多层嵌套） | BOUND，Run 正常 |
| `bool` vs `int` / `list` vs `tuple` / 映射键序 | `True` 与 `1` 摘要不同；list/tuple 摘要相同；键序无关 |
| 同 Event 重放 / 同 ID 异内容 | 返回同一 outcome；`EVENT_IDENTITY_CONFLICT`，原 Run 不变，`ids.calls==1` |
| continuation 生命周期 | 首次 accepted、同 `message_id` 同内容同一对象、迟到 `STALE`、`complete_run` 后原消息仍幂等、新消息 `RUN_ENDED`，Run `ended`/`revision` 正确 |
| 并发 | 12 线程同一 Event → 同一 outcome、同一 Run、`ids.calls==1`；8 线程同一 continuation → 全部 accepted 同一对象、`revision==1` |
| RLock 重入 | Provider 回调 `get_run` 不死锁，稳定 `RUN_NOT_FOUND` |
| Provider 中途失败 | 无部分 Run/event 登记 |

## Verdict

**APPROVE_FOR_READY**（模型级结论，非 GitHub APPROVED；**0 P0 / 0 P1 / 2 P2**）

理由：R1-01～04 均已由独立探针证实关闭，FUP-01～04 在本 Issue 定义的范围内全部实质关闭；48/48、53/53、124/124、616/616 与 compileall 全通过，CI 有效 check 全 SUCCESS。剩余两项 P2 明确非阻断：R2-01 为 Base 已存在的恶意直注子类边界（泄漏路径 fail-closed，且不获得额外能力）；R2-02 仅为注解/文档与精确 `dict` 收窄不一致。二者均不影响 AC-005/AC-006 已列模块范围，不构成本 PR 合并阻断。

整项 **SR-005 / SR-006 仍 DRAFT**；**AC-005-02/05、AC-006-05 与 Host Runtime 接入仍 BLOCKED**。本 PR 不改变该状态；本轮**不标记 Ready、不合并**。

## Follow-ups

1. R2-01：在 Catalog 侧拒绝非精确 `str` snapshot 键，或统一收敛 `_validate_candidate` 的异常为 `CatalogError`；补公开 `PackageSnapshot` hostile 键负例。
2. R2-02：把 `payload`/`business_metadata` 注解改为 `dict[str, Any]` 或在文档声明仅精确 `dict`。
3. 合并后由主 Agent 回填 Issue #141 的 FUP-01～04 关闭记录。
4. 整项 SR-005/SR-006 与 AC-005-02/05、AC-006-05、Host Runtime 接入继续保持 DRAFT/BLOCKED，不因本 PR 升级。

## Publication

- PR #142 顶层评论（**新建**；未编辑/删除既有评论或 PR 正文）：`databaseId=7254990935`，URL <https://github.com/odango-chan/ca-agent-next/pull/142#issuecomment-7254990935>。
- 该评论经 GraphQL `repository.pullRequest.comments(last:5)` 回读确认存在，正文首行为本轮评审标题；Round 1 评论 `7254837580` 保持原样。
- Artifact 首次提交：`1a4a51a`（仅 `reviews/PR-142/round-2-cab53b0.md`）；本次回填评论 ID 后再次推送。