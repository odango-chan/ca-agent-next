# PR #135 Round 1 独立评审

- **Review Round:** 1
- **Repository:** odango-chan/ca-agent-next
- **PR:** #135（Draft）
- **Base SHA:** `11e2ad90dfc3b4ed92a071609575ac49dc39dfb7`
- **Head SHA:** `70b18df80fbd660c3a962d5b3008728d6b4275a4`
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，独立上下文）
- **Scope:** `catalog.py`（788 行）、`skills/__init__.py`、`test_catalog.py`（22 tests）；SR-005 AC-005-01/03/04/06、F02 §5、SR-004 candidate 字段。

## Test Evidence

| 命令 | 结果 |
|---|---|
| `test_catalog.py` ×2 | 22/22 OK，skip=0 |
| `unittest_gate.py --output-dir /tmp` | host 52、plugin 93、review-context 86、total **537/537**，exit 0 |
| `compileall` | exit 0 |
| `git diff --check` / status | 0 / 干净 |
| CI head check-runs | 6 success + Bootstrap skipped |
| 独立探针 | 空批次/重复 ID/直注未知属性/has_assurance/子类/路径越界/manifest 不一致均拒绝；pin/activate 语义正确；并发 4×40 + 4 readers 无异常；audit hook FS/子进程事件 0；嵌套条目篡改影响快照（P2-01）；media_type/manifest 宽松（P2-02/03） |

## 逐 AC 结论

| AC | 结论 | 边界 |
|---|---|---|
| AC-005-01 | PASS（模块范围） | 真实 Importer candidate、两次 get 原文、FS/子进程计数 0；Event 层未实现 |
| AC-005-03 | PASS（本阶段子例） | 整批校验先于状态变更；重复 ID/6 类损坏 candidate 整批拒绝；旧代际不变；Schema-only 子项 BLOCKED |
| AC-005-04 | PASS（模块范围） | pin A 后激活 B，pinned A、current B、跨代际 mismatch；Run 对象尚不存在 |
| AC-005-06 | PASS（直注子例） | Catalog 直接拒绝注入未知字段/has_assurance/子类/路径越界/manifest 不一致；不降级 |
| AC-005-02/05 + Schema-only | BLOCKED | 正式 1.6.0 产物未发布 |

## Findings

### P0
无。

### P1
无。

### P2

1. **P2-01 驻留副本浅拷贝**：`scripts`/`resources` 嵌套 dataclass 与原 candidate 共享；`object.__setattr__(source.scripts[0], "file", ...)` 改变已激活快照，与 PR“不影响快照”表述冲突。
2. **P2-02 resources 对账不完整**：media_type 不重算；resources 缺项/多项/重复/SKILL.md 被接受。
3. **P2-03 manifest 解析较 Importer 宽松**：merge key、未知顶层/条目字段被接受。
4. **P2-04 schema 路径未强制 `schemas/` 前缀**。
5. **P2-05 candidate 元数据字段类型未复检**（description/license/compatibility/metadata/allowed_tools）。
6. **P2-06 测试缺口**：子类拒绝、未来 generation mismatch 未测；`test_catalog.py:690` 恒真断言；失败不变性未比较 scripts/resources。
7. **P2-07 `_InMemoryYAML` 依赖 ruamel 私有 hook**，缺直接断言/audit-hook 回归。
8. **P2-08 `CatalogGeneration` 可任意构造**（当前无外部入口，但未来 pin 载体风险）。
9. **P2-09 activate 整批替换/空批次语义只在模块 docstring/PR 描述**，方法 docstring 未写，SR 未登记。

已核查无问题：热路径无 FS/子进程/Importer/Compiler；错误归一化；details 安全；CatalogGeneration frozen/slots + MappingProxyType；锁语义与并发；未降低验收标准。

## Verdict

**APPROVE_FOR_READY**（0 P0 / 0 P1 / 9 P2；非 GitHub APPROVED）

## Follow-ups

1. 修 P2-01（嵌套复制）并补测试；或收窄 PR 表述。
2. P2-02～05 防御检查补齐或明确“以 Importer 为权威的子集 re-check”。
3. 补 P2-06 测试、修复恒真断言。
4. `_InMemoryYAML` 版本理由 + 直接断言。
5. CatalogGeneration 构造门控。
6. activate/空批次契约写入 docstring 与 SR §5.1/§6。
7. 合并后回填 SR-005（PR、受测 SHA 70b18df、22/537）；整项 DRAFT，AC-005-02/05 BLOCKED。
