# PR #133 Round 3 独立评审

- **Review Round:** 3
- **Repository:** odango-chan/ca-agent-next
- **PR:** #133（Draft）
- **Base SHA:** `36ae4b4bfcf859cb5496e523db828ed070cf638c`
- **Head SHA:** `cc277dd7e0d7e9edfb02911135eecdf1dd27ac31`
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，独立上下文）
- **Scope:** `git diff 36ae4b4...cc277dd`（4 文件）；增量 `19c114d..cc277dd`（+524/−40）逐行；独立探针 /tmp。

## Test Evidence

| 命令 | 结果 |
|---|---|
| `test_importer.py` ×2 | 116/116 OK |
| `unittest_gate.py --output-dir /tmp` | host 52、plugin 93、review-context 86、total **507/507**，exit 0 |
| `compileall` | exit 0 |
| `git diff --check` / status | 干净，无 artifacts/uv.lock |
| 探针 | P1-02 DAG n=14/20 ≤1.3ms、0/0 jsonschema 调用；P1-03 约 1KB 深层表达式脚本 `RecursionError` 逃逸；4096 预算误拒约 5000 节点合法 Schema；条件 def 被接受；锚点/tag merge 漏检 |

## 逐 AC 结论

| AC | 结论 |
|---|---|
| AC-004-01 | PASS（已列用例）；P1-03/P2-16 边界影响正向完整性声明 |
| AC-004-02 | PASS（列明用例）；P2-15/P2-10 残留 |
| AC-004-05 | PASS |
| AC-004-06A | PASS |
| AC-004-03/04/06B | NOT_RUN/BLOCKED |
| 整项 SR-004 | DRAFT |

## Findings

### P0
无。

### P1

**P1-03（新增，阻断）entrypoint 绑定扫描在合法脚本上逃逸 `RecursionError`。**
- 位置：`importer.py:1376`（`scanner.visit(tree)`）、`:1457`（`_TopLevelBindingScan(ast.NodeVisitor)`）、`:1520-1525`（`visit_Assign` 递归 `node.value`）。
- 复现：1,030 B 合法脚本（`def run(p)` + 500 项 `1+1+...`）→ `RecursionError`；深层 `if` 表达式、装饰器实参、参数默认值、500 级属性链同样逃逸；旧实现 `19c114d` OK。
- 影响：约 1 KB 不可信包可把原始 `RecursionError` 抛进 Host，违反“所有失败只抛 `SkillImportError`”。
- 建议：绑定扫描改显式栈迭代（或捕获 `RecursionError` → `SCRIPT_REGISTRY_INVALID`）；补 1 KB 级负例。

### P2

**P2-15** 条件 `def`（`if False:` / `if TYPE_CHECKING:`）被当作唯一同步 entrypoint（旧实现拒绝）；应要求父链为 Module 或文档化。
**P2-16** `MAX_SCHEMA_EXPANSION_NODES=4096` 混淆 alias 展开与普通节点：2047 properties、4094 enum、2000 oneOf、约 5000 节点 Schema 被误拒（无 alias）；reason 误导。
**P2-10（残留）** 锚点/tag merge（`&a <<:`、`!!merge <<:`）漏检；quoted `"<<": value` 被误拒。
**P2-13** plugins lazy 导出 + `__dir__` 行为验证通过，但 PR body 未披露该共享模块改动。
**P2-14** PR body 证据停留在 `f1e7d86`（86/86、477/477），当前为 `cc277dd`（116/116、507/507）。
**P2-11 残余** Registry 非有限值仅探针、无单测。

## 上轮关闭情况

| 上轮 | 状态 | 依据 |
|---|---|---|
| P1-02 alias DAG | **CLOSED** | 迭代 memo 预算在 jsonschema/offline 之前；n=10～20 ≤1.3ms、0/0 调用；合法 `$defs`+`$ref` 通过；残余 P2-16 |
| P2-08 | **CLOSED** | docstring 声明支持子集，allOf fail-closed 一致 |
| P2-09 | **CLOSED（所列种类）** | def/async/assign/ann/del/class/import/for/with/except/match/namedexpr/默认值/装饰器探针；残余 P2-15 |
| P2-10 | **PARTIAL** | 块/flow/sequence/literal/folded 修复；锚点/tag/quoted 残留 |
| P2-11 | **CLOSED** | Schema/Front Matter 全拒绝；Registry 仅探针（P2-11 残余） |
| P2-12 | **CLOSED** | NUL 测试进入 116 项；深层测试补 assert_not_called |
| P2-13 | 代码 CLOSED / 披露 OPEN | 行为正常；body 未披露 |
| P2-14 | OPEN | body 陈旧 |

## Verdict

**NEEDS_REVISION**（0 P0 / 1 P1 P1-03 / 5 P2；非 GitHub APPROVED）

## Follow-ups

1. P1-03：迭代扫描或异常收敛 + 1 KB 负例。
2. P2-15：条件 def 策略。
3. P2-16：拆分 distinct 上限与 alias 放大，校正 reason，补大 Schema 正例。
4. P2-10：`compose()` merge tag 判定，覆盖锚点/tag，放行 quoted。
5. P2-13/14：由主 Agent 在 PR body 披露并更新证据。
6. P2-11：Registry 非有限值单测。
7. 不得提升 AC-004-03/04/06B 或整项 SR-004。
