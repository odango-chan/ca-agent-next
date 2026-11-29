# PR #133 Round 4 独立评审（最终轮）

- **Review Round:** 4
- **Repository:** odango-chan/ca-agent-next
- **PR:** #133（Draft）
- **Base SHA:** `36ae4b4bfcf859cb5496e523db828ed070cf638c`
- **Head SHA:** `671f9aedb0e1ad8608b3863ce584585dbf2b6a51`
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，独立上下文）
- **Scope:** `git diff 36ae4b4...671f9ae`（4 文件 +4438/−21）；增量 `cc277dd..671f9ae`（3 文件 +519/−215）逐行；/tmp 独立探针 86 项。

## Test Evidence

| 命令 | 结果 |
|---|---|
| `test_importer.py`（2 次） | 124/124 OK |
| `unittest_gate.py --output-dir /tmp` | host 52、plugin 93、review-context 86、total **515/515**，exit 0 |
| `compileall` | exit 0 |
| `git diff --check` / status | exit 0 / 干净；uv.lock、artifacts 无改动 |
| 探针 | 86 checks / 0 failed（P2-A 主动复现除外） |

范围：仅 4 文件（plugins/__init__.py、skills/__init__.py、importer.py、test_importer.py）；无 docs/CI/lock/pyproject；测试 116 → 124，0 删除、无 skip/xfail。

## 逐 AC 结论

| AC | 结论 | 依据 |
|---|---|---|
| AC-004-01 | PASS（模块范围） | 真实 Package 导入、Front Matter、snapshot、资源、Registry、capability 暴露、不执行脚本 |
| AC-004-02 | PASS（AC 列明负例） | 路径/symlink/casefold/未知条目、非法 YAML/Schema、when、contract.yaml、Registry、merge/NaN/Inf 均拒绝且无 candidate；P2-A 为额外唯一绑定声明残余 |
| AC-004-05 | PASS（模块范围） | 无 subprocess、依赖闭包无 compiler/subprocess；运行时 import importer 不加载 subprocess/manager/provider_v2 |
| AC-004-06A | PASS（模块范围） | 旧 API/作者源全部拒绝、无 candidate/fallback |
| AC-004-03/04/06B | NOT_RUN/BLOCKED | 正式 Compiler/Bundle 未发布 |
| 整项 SR-004 | DRAFT | 不得 VERIFIED |

## Findings

### P0
无。

### P1
无。

### P2

**P2-A（新增）入口绑定扫描遗漏 `ast.TypeAlias` 与 `from ... import *`。**
- 位置：`importer.py:1654-1676`。
- 复现：`def run(p)` + `type run = int` → ACCEPTED；`def run` + `from helper import *`（helper.run 为 str）→ ACCEPTED；运行时 `run` 非函数。
- 影响：PR body“覆盖重绑定”声明过宽；importer 不执行脚本，后续 Runner 会 fail-closed，无权限提升，P2。
- 建议：拒绝 `import *`、将 `ast.TypeAlias` 计入绑定，或收窄声明并补用例。

**P2-B（测试）IfExp 负例 500 层带括号先被 `ast.parse` 判语法错误，未触达扫描。**
- 位置：`test_importer.py:1770-1804`。
- 产品对无括号深 IfExp 正常；P1-03 关闭不受影响；建议改无括号/较低层数。

## 上轮关闭情况

| 上轮 | 状态 | 依据 |
|---|---|---|
| P1-03 绑定扫描递归逃逸 | **CLOSED** | 显式栈扫描，无 `generic_visit`/递归 helper；500–20000 项 binop、属性链、装饰器、默认值、注解无 RecursionError；深层负例拒绝且无 candidate |
| P2-15 条件 def | **CLOSED** | 父链必须 Module；if/TYPE_CHECKING/try/for/with/while/match 拒绝；无条件+条件因 2 绑定拒绝 |
| P2-16 预算误拒 | **CLOSED** | distinct 100000 / amplification 8× / expanded 4096；DAG 0.1 ms 拒绝；2047/5000 properties、4094 enum、2000 oneOf 接受 |
| P2-10 merge | **CLOSED** | compose tag 判定覆盖块/flow/anchor/`!!merge`/`? <<`；quoted/literal/folded 不误拒 |
| P2-11 Registry Inf | **CLOSED** | 新增单测 |
| P2-12 NUL/深层 | **CLOSED** | 测试在 124 项中，深层有 assert_not_called |
| P2-13 lazy 披露 | **CLOSED** | body 已披露；`__all__` 不变、30 名称可解析、pickle/并发正常；plugin/host 全绿 |
| P2-14 body 证据 | **CLOSED** | body 更新为 671f9ae、124/124、515/515，与实跑一致 |

## Verdict

**APPROVE_FOR_READY**（0 P0 / 0 P1 / 2 P2；非 GitHub APPROVED）

## Follow-ups

1. P2-A：拒绝 `import *`/计入 `ast.TypeAlias`，或收窄声明；补 e2e。
2. P2-B：IfExp 负例改无括号/低层数；补 lazy export 最小回归。
3. AC-004-03/04/06B 继续 NOT_RUN/BLOCKED；整项 SR-004 DRAFT。
