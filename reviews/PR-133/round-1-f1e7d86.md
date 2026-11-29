# PR #133 Round 1 独立评审

- **Review Round:** 1
- **Repository:** odango-chan/ca-agent-next
- **PR:** #133（Draft）
- **Base SHA:** `36ae4b4bfcf859cb5496e523db828ed070cf638c`
- **Head SHA:** `f1e7d86c0179d20dc38a221e7a25970836aea42f`
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，独立上下文）
- **Scope:** 全量审阅 `src/ca_agent_next/skills/__init__.py`、`skills/importer.py`（1279 行）、`tests/test_importer.py`（1437 行，86 tests）；对照 SR-004 AC-004-01/02/05/06A、F02 §2.1/§4、F05 §2.1、F04、SKILL 作者规范 §8、CA-SL 1.6.0 §8.2～8.4。

## Test Evidence

| 命令 | 结果 |
|---|---|
| `unittest discover -s tests -p test_importer.py -v` | 86/86 OK，exit 0 |
| `scripts/unittest_gate.py --output-dir /tmp/...` | host 52、plugin 93、review-context 86、**total 477/477**，exit 0 |
| `compileall` | exit 0 |
| `git diff --check` / `--name-status` | 无空白错误；仅 3 个新增文件 |
| 独立探针（/tmp） | 环形 alias / 200 层 Schema 抛 `RecursionError`（P1-01）；predicate `$ref` 误拒；null 可选字段被接受；snapshot 属性可重绑定；重名 entrypoint 通过；NUL root 抛 ValueError |

## 逐 AC 结论

| AC | 结论 | 边界 |
|---|---|---|
| AC-004-01 | PASS（主路径） | predicate `$ref` 误拒与 Evidence 覆盖不足见 P2-01 |
| AC-004-02 | **FAIL（P1-01）** | 深层/环形 Schema 未收敛为 `SkillImportError` |
| AC-004-05 | PASS | 成功/失败 subprocess 零调用、AST 无 compiler/subprocess import、raise 脚本不执行 |
| AC-004-06A | PASS | v1alpha5/development/v1alpha6/未知/旧 DTO/Bundle/作者源均拒、无 candidate/fallback |

## Findings

### P0
无。

### P1

**P1-01 深层/环形 Schema 抛出未捕获 `RecursionError`。**
- 文件：`importer.py:1012-1027`、`plugins/manifest.py:525-563`。
- 问题：环形 YAML alias 与约 200 层合法嵌套 Schema 均在 `check_schema`/`_check_local_refs` 递归溢出，异常逃出 `SkillImporter.import_package`，违反“所有失败路径抛 `SkillImportError`”与 AC-004-02“非法 Schema 明确失败”。
- 复现：
  ```text
  环形 alias → UNHANDLED RecursionError（manifest.py:560）
  200 层嵌套 → UNHANDLED RecursionError（jsonschema check_schema）
  900 层 → SkillImportError SCHEMA_FILE_INVALID（YAML loader 先触发）
  ```
- 建议：兜底 `RecursionError`/`TypeError` 映射 `SCHEMA_FILE_INVALID`；环检测/深度限制；补环形与 200/500 层负例。

### P2

1. **P2-01 Predicate inputSchema**：`_schema_allows_object` 对任意 `$ref` 直接 False（合法本地引用被误拒）；只检查 evidence 存在/允许 object，未校验固定 projection 形状 `{name:{refs:string[]}}` 与业务属性覆盖。
2. **P2-02 可选字段显式 null**：`license:` 等显式 null 被当作未提供接受；应拒绝或明确 null-as-absent。
3. **P2-03 PackageSnapshot 属性可变**：`snap._files = {}` 可重绑定；`MappingProxyType` 只保护条目。
4. **P2-04 entrypoint 重名**：同一文件两个顶层 `def run` 通过；CA-SL §8.4 要求入口不唯一即拒绝。
5. **P2-05 JSON 数据模型**：`!!binary`/`!!set`/数值键可通过；`<<` merge key 仍被解析而非普通键；F02 §2.1 要求 JSON Schema 数据模型。
6. **P2-06 NUL root**：`import_package("\x00")` 抛 `ValueError` 而非 `PACKAGE_UNREADABLE`。
7. **P2-07 测试覆盖缺口**：importer 级 casefold、根 `contract.yaml`、空/缺 Script ID、predicate `$ref`/`evidence:{}`、重名 entrypoint、显式 null、环形/深层 Schema、binary/set/数值键、ResourceEntry 断言、依赖 import 闭包 spawn 等。

## Verdict

**NEEDS_REVISION**（P1-01 阻断；AC-004-01/05/06A 主路径 PASS；AC-004-02 边界 FAIL）

## Follow-ups

1. 修 P1-01 并补环形/深层负例。
2. P2-01～07 同批整改。
3. SR-004 §5.2 的 Echo Example 未新增（不作 P1，建议后续登记或补）。
4. 合并后按规范回填 SR-004/Issue #93；整项仍 DRAFT、AC-004-03/04/06B NOT_RUN/BLOCKED。
