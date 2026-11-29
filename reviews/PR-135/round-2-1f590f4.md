# PR #135 Round 2 独立评审

- **Review Round:** 2
- **Repository:** odango-chan/ca-agent-next
- **PR:** #135（Draft）
- **Base SHA:** `11e2ad90dfc3b4ed92a071609575ac49dc39dfb7`
- **Head SHA:** `1f590f4683a2d78745041b310e0d5c4337f82241`
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，独立上下文）
- **Scope:** `catalog.py` 1039 行、`importer.py` 7+/2−、`skills/__init__.py`、`test_catalog.py` 1074 行/31 tests；增量 `70b18df..1f590f4` 606+/44−。

## Test Evidence

| 检查 | 结果 |
|---|---|
| `test_catalog.py` ×2 | 31/31 OK，skip=0 |
| `test_importer.py` | 124/124 OK（Importer 行为未变） |
| `unittest_gate.py --output-dir /tmp` | host 52、plugin 93、review-context 86、total **546/546**，exit 0 |
| `compileall` | exit 0 |
| whitespace/工作区 | 0 / 干净 |
| 热路径 audit hook | activate/get/current/pin 期间 0 FS/子进程事件 |
| 独立探针 | snapshot 篡改可绕过（P2-10）；token 可导入/`object.__new__` 绕过（P2-11）；resources 乱序被拒且 details 空（P2-12）；空 `scripts:{}` 被接受（P2-13）；skill_id 未复检（P2-14）；非 str media_type 经 `__eq__` 绕过（P2-16） |

## 逐 AC 结论

| AC | 结论 |
|---|---|
| AC-005-01 | PASS（模块范围） |
| AC-005-02 | BLOCKED |
| AC-005-03 | PASS（本阶段子例） |
| AC-005-04 | PASS（模块范围） |
| AC-005-05 | BLOCKED |
| AC-005-06 | PASS（直注子例） |
| Schema-only 子项 | BLOCKED |
| 整项 SR-005 | DRAFT |

## Findings

### P0
无。

### P1
无。

### P2

**P2-10 snapshot 引用共享**：`_copy_for_residency` 未克隆 snapshot；`object.__setattr__(source.snapshot, "_files", ...)` 改变已激活快照。与 docstring/PR“源篡改不影响快照”表述冲突。

**P2-11 CatalogGeneration token 仅构造器守卫**：`_GENERATION_TOKEN` 可导入，`object.__new__` 可绕过；“只有 SkillCatalog 可创建”不成立于蓄意调用者；应表述为非安全边界。

**P2-12 resources 顺序敏感**：`actual_paths != expected_paths` 按顺序比较；乱序拒绝且 details `missing=[]/unexpected=[]` 误导。

**P2-13 空 registry**：Catalog 接受 `scripts: {}`，Importer 拒绝；直注形状与 Importer 不一致。

**P2-14 skill_id 未复检**：仅非空/无 NUL；大写/空格/超长/与 Front Matter name 不一致均接受。

**P2-15b PR body 证据陈旧**：仍写 70b18df/22/537，实际 1f590f4/31/546。

**P2-16 media_type 未校验类型**：非 str 对象可经恒真 `__eq__` 通过并驻留。

## 上轮关闭情况

| 上轮 | 状态 | 依据 |
|---|---|---|
| P2-01 嵌套共享 | **CLOSED（scripts/resources/metadata）** | replace 复制；篡改源后签名不变；残留 snapshot 见 P2-10 |
| P2-02 resources/media_type/byte_length | **CLOSED（核心）** | 缺/重复/SKILL.md/media_type/byte_length 负例；共享 `media_type_for_path`；Importer 124/124 |
| P2-03 manifest | **CLOSED（核心）** | 未知顶层/条目、merge、多文档拒绝；无 FS |
| P2-04 schema 前缀/后缀 | **CLOSED** | `schemas/` + `.schema.yaml` |
| P2-05 元数据字段 | **CLOSED** | 各字段负例 |
| P2-06 测试 | **CLOSED** | 子类、未来 mismatch、恒真断言修复、完整签名 |
| P2-07 `_InMemoryYAML` | **CLOSED（直接断言）** | audit hook 未固化，follow-up |
| P2-08 CatalogGeneration | **CLOSED（公开构造器门控）/保留** | token/object.__new__ 可绕过 |
| P2-09 activate 契约 | **CLOSED（docstring）** | SR 回填 follow-up |

## Verdict

**APPROVE_FOR_READY**（0 P0 / 0 P1 / P2；非 GitHub APPROVED）

## Follow-ups

1. PR body 更新至 1f590f4/31/546。
2. 修或收窄 P2-10/11/12/13/14/16。
3. 合并后回填 SR-005；整项 DRAFT，AC-005-02/05 BLOCKED。
4. audit hook 回归测试、py 文件 nit、跨进程 pin pickle 限制另记。
