# PR #133 Round 2 独立评审

- **Review Round:** 2
- **Repository:** odango-chan/ca-agent-next
- **PR:** #133（Draft）
- **Base SHA:** `36ae4b4bfcf859cb5496e523db828ed070cf638c`
- **Head SHA:** `19c114df9eac154ff9c289c6e00227201ca51c05`
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，独立上下文）
- **Scope:** `git diff 36ae4b4...19c114d`（4 文件：plugins/__init__.py、skills/__init__.py、importer.py 1606 行、test_importer.py 1970 行）；增量 `f1e7d86..19c114d` +948/−69；对照 SR-004 AC-004-01/02/05/06A、F02 §2.1、CA-SL §8.1～8.3。

## Test Evidence

| 命令 | 结果 |
|---|---|
| `test_importer.py`（3 次） | 109/109 OK，0 skip |
| `unittest_gate.py`（2 次，--output-dir /tmp） | host 52、plugin 93、review-context 86、total **500/500**，exit 0 |
| `compileall` | exit 0 |
| `git diff --check` / `status` | 干净；uv.lock 无 diff |
| 独立探针 | 环形 alias/200/500/900 层 → SCHEMA_FILE_INVALID；alias DAG n=14（858 B）>8s 未完成（P1-02）；flow merge 被接受、literal block `<<:` 误拒；NaN/Inf 接受；NUL 测试未被收集 |

## 逐 AC 结论

| AC | 结论 | 边界 |
|---|---|---|
| AC-004-01 | PASS（主路径） | P2-08/P2-10 误拒部分合法输入 |
| AC-004-02 | PASS | P1-01 已关闭；P1-02 属资源耗尽类全局 fail-closed 缺陷 |
| AC-004-05 | PASS | subprocess/OS 调用零命中，依赖闭包未加载 subprocess |
| AC-004-06A | PASS | 旧 API/作者源拒绝，无 candidate/fallback |
| AC-004-03/04/06B | 不得提升 | 整项仍 DRAFT，NOT_RUN/BLOCKED |

## Findings

### P0
无。

### P1

**P1-02（新增，阻断）YAML alias DAG 指数展开导致导入不终止。**
- 位置：`importer.py:1157`（check_schema）、`:1166`（offline refs）、`:959-989`（graph 检查）。
- 问题：`_check_schema_graph` 用 id 去重，但 `check_schema`/`check_offline_schema_refs` 不去重，按出现次数递归；1 KiB 的 alias DAG 可展开为 2^N 节点。
- 复现：n=8（509 B）0.171s 接受；n=12（740 B）2.709s；n=14（858 B）>8s 未完成；n=20 不可完成。离线检查 n=18（1 KiB）0.679s 逐层翻倍。
- 影响：<1 MiB 包可长时间占 CPU，不抛 `SkillImportError`，违反 fail-closed。
- 建议：展开出现次数预算（或共享容器拒绝）+ 离线检查按 id 去重；补 <2 KiB alias DAG 负例。

### P2

1. **P2-08** predicate evidence 不支持 `allOf`/同级 `$ref`，误拒合法 Schema；应文档化支持子集或扩展解析。
2. **P2-09** entrypoint 唯一性只数 `ast.FunctionDef`；`def run` + `async def run` 通过，最终绑定为 async。
3. **P2-10** merge key 文本预过滤漏 flow 形式、误拒 literal block 中的 `<<:` 文本。
4. **P2-11** JSON 模型仍接受 `NaN`/`Infinity`。
5. **P2-12** NUL root 测试为模块级函数未被 unittest 收集（实际代码已修复）；深层测试缺“无 candidate”断言。
6. **P2-13** `plugins/__init__.py` lazy 导出可用，但缺 `__dir__`，`hasattr`/内省行为变化；必要性未被 AC 强制。
7. **P2-14** PR body 证据仍停在旧 Head（86/86、477/477）。

## 上轮关闭情况

| 上轮 | 状态 | 依据 |
|---|---|---|
| P1-01 | **CLOSED** | 环形/200/500/900 层均 SCHEMA_FILE_INVALID、无 candidate；5000 随机 Schema 无异常逃逸 |
| P2-01 | **CLOSED（精确项）** | pointer/anchor `$ref` 通过；`evidence:{}`/仅 evidence 拒绝；组合子集见 P2-08 |
| P2-02 | **CLOSED** | 4 个显式 null 均拒绝 |
| P2-03 | **CLOSED** | 属性赋值 AttributeError、条目修改 TypeError |
| P2-04 | **PARTIAL** | 双 `def run` 拒绝；sync+async 绕过（P2-09） |
| P2-05 | **PARTIAL** | binary/set/date/数值键/行首 `<<` 拒绝；flow merge/literal 误判/NaN（P2-10/11） |
| P2-06 | **代码 CLOSED / 测试 NOT** | NUL/None/int 均 PACKAGE_UNREADABLE；测试未被收集（P2-12） |
| P2-07 | **PARTIAL** | 86→109，0 删除/skip；NUL dead、深层缺断言（P2-12） |

## Verdict

**NEEDS_REVISION**（P1-02 阻断；AC-004-01/02/05/06A 主路径 PASS，整项仍 DRAFT）

## Follow-ups

1. P1-02：展开预算/共享容器拒绝 + 离线去重 + 负例。
2. P2-09/10/11/12：绑定种类、merge 节点级判断、NaN/Inf、测试移入 TestCase。
3. P2-13：补 `__dir__` 并披露 plugins 表面改动，或回退并收窄闭包测试。
4. P2-14：更新 PR body。
5. P2-08：明确 evidence Schema 支持子集。
6. Echo Example 仍建议登记后续。
