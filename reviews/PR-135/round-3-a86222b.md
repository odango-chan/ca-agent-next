# PR #135 Round 3 独立评审

- **Review Round:** 3
- **Repository:** odango-chan/ca-agent-next
- **PR:** #135（Draft）《feat(sr-005): add immutable catalog generation and pinning (#93)》
- **Base SHA:** `11e2ad90dfc3b4ed92a071609575ac49dc39dfb7`（main）
- **Head SHA:** `a86222b0b3676762f7dbf5bc1fc776a260f91a15`（父提交 `1f590f4683a2d78745041b310e0d5c4337f82241`）
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，独立上下文，未参与实现）
- **Review branch:** `review/pr135-r3`
- **Review Comment:** [#7253979978](https://github.com/odango-chan/ca-agent-next/pull/135#issuecomment-7253979978)（GraphQL `databaseId=7253979978`，new top-level comment，未改写历史评论）
- **Scope:** `src/ca_agent_next/skills/catalog.py`（1089 行）、`skills/importer.py`（1941 行，本 PR 仅 `media_type_for_path` 改名导出）、`skills/__init__.py`（56 行）、`tests/test_catalog.py`（1169 行 / 36 tests）；SR-005 AC-005-01/03/04/06、F02 §5。
- **增量:** `1f590f4..a86222b` = 2 文件 +157/−12（`catalog.py` +61/−11；`test_catalog.py` +96/−1）。重点复验 Round 2 的 P2-10～P2-16、P2-15b；同时重读整个模块与 Importer 边界。

## 1. 运行环境与快照固定

| 检查 | 命令 | 结果 |
|---|---|---|
| 工作树 HEAD | `git rev-parse HEAD`；`git rev-parse HEAD^`；`git branch --show-current` | `a86222b0b3676762f7dbf5bc1fc776a260f91a15`；`1f590f4683a2d78745041b310e0d5c4337f82241`；`review/pr135-r3` |
| 导入路径 | `PYTHONPATH=/private/tmp/ca-pr135-r3/src /Users/xiaotuanzi/ConnectionAgent/ca-agent-next/.venv/bin/python -c "import ca_agent_next; print(ca_agent_next.__file__)"` | `/private/tmp/ca-pr135-r3/src/ca_agent_next/__init__.py`（命中工作树，非主 checkout） |
| 工作区洁净（加产物前） | `git status --short`；`git diff --check` | 空；exit 0 |
| 冻结 SHA | `gh pr view 135 --json headRefOid` | `a86222b0b3676762f7dbf5bc1fc776a260f91a15`，与固定 Head 一致 |

说明：主仓 venv 的 editable install 指向主 checkout，因此所有命令均显式 `PYTHONPATH=/private/tmp/ca-pr135-r3/src` 且 cwd 为工作树；未使用 `uv run`（本机未安装 uv 0.13.10，按要求）。

## 2. Test Evidence（全部实跑）

| # | 命令 | 结果 |
|---|---|---|
| 1 | `PYTHONPATH=/private/tmp/ca-pr135-r3/src /Users/xiaotuanzi/ConnectionAgent/ca-agent-next/.venv/bin/python -m unittest discover -s tests -p test_catalog.py -v` | **Ran 36 tests，OK**（0.183s；无 `skipped` 行 → **skip=0**；exit 0） |
| 2 | `PYTHONPATH=/private/tmp/ca-pr135-r3/src /Users/xiaotuanzi/ConnectionAgent/ca-agent-next/.venv/bin/python -m unittest discover -s tests -p test_importer.py` | **Ran 124 tests，OK**（2.049s；exit 0） |
| 3 | `PYTHONPATH=/private/tmp/ca-pr135-r3/src /Users/xiaotuanzi/ConnectionAgent/ca-agent-next/.venv/bin/python scripts/unittest_gate.py --output-dir /private/tmp/ca-pr135-r3-gate` | host **52/52**、plugin **93/93**、review-context **86/86**、**total 551/551**，skip=0，`overall_exit_code=0`。首行 `TRUSTED_SHA_FAIL_CLOSED: ValueError: MERGE_GROUP_NOT_QUALIFIED` 为 CI 外预期的 fail-closed 提示（与 PR body 声明一致），不影响 gate 结果。 |
| 4 | `PYTHONPATH=/private/tmp/ca-pr135-r3/src /Users/xiaotuanzi/ConnectionAgent/ca-agent-next/.venv/bin/python -m compileall -q src tests` | exit 0 |
| 5 | 热路径 audit hook（独立探针：包住 `activate`/`pin`/`get`/`current`/`generation`/`skill_ids`/`in`） | 0 个 `open`/`os.*`/`subprocess.*`/`pathlib.*`/`glob.*`/`shutil.*` 事件 |
| 6 | 独立直注探针（见 §4/§5） | P2-10/11/12/13/14/16 逐项按预期；另发现 R3-01/R3-02 |

### CI（固定 Head）

`gh pr view 135 --json statusCheckRollup,headRefOid`：

- `headRefOid = a86222b0b3676762f7dbf5bc1fc776a260f91a15`（与固定 Head 一致），PR 仍为 Draft。
- 共 11 条 check run：**9 SUCCESS / 2 SKIPPED（Bootstrap Policy Check，PR 场景预期）/ 0 FAILURE**。
- required（`gh pr checks 135 --required`）：**Generate review context PASS、Python Lock Consistency PASS、Python Toolchain Policy PASS**。
- 其余：Module tests（ubuntu-latest, Python 3.12）PASS、Module tests（windows-latest, Python 3.14.6）PASS、Trusted SR-003 SHA provenance PASS。
- 检查均已完成（无 queued/in_progress），未在陈旧 check 上批准。重复出现的同名 check 来自 push/pull_request 两次工作流触发，结论一致，无失败项。

## 3. 逐 AC 结论

| AC | 结论 | 依据与边界 |
|---|---|---|
| AC-005-01 | **PASS（模块范围）** | 真实 Importer candidate 两次 `get` 原文返回；`test_ac_005_01_two_gets_are_memory_only_and_verbatim`（`tests/test_catalog.py:231`）mock `open`/`Path.read_text`/`os.open`/`os.scandir`/`subprocess.*` 计数 0；源 candidate 与 snapshot 篡改隔离（`:285`、`:305`）。Event 层仍不存在。 |
| AC-005-02 | **BLOCKED** | 正式 1.6.0 CheckedExpr/DescriptorSet 未发布；when 求值/CEL 不在本模块。 |
| AC-005-03 | **PASS（本阶段子例）** | 整批校验先于状态变更；重复 ID、损坏 candidate 整批拒绝且旧代际签名不变（`:403`、`:416`）。Schema-only 子项仍 BLOCKED。 |
| AC-005-04 | **PASS（模块范围）** | `pin()` 后激活新代际：pinned A 保留旧内容、current 用 B、跨代际 `get(generation=)` 以 `CATALOG_GENERATION_MISMATCH` 拒绝（`:501`）。Run/Invocation 对象尚不存在。 |
| AC-005-05 | **BLOCKED** | 依赖正式 1.6.0 产物。 |
| AC-005-06 | **PASS（直注子例）** | 精确 candidate 类型（拒绝子类）、`__dict__` 字段集合、`has_assurance=True`、旧 Artifact/requestSchema/capability 注入、脚本/资源/ manifest 路径与内容对账、skill ID 格式、Front Matter `name` 一致均拒绝且不建代际（`tests/test_catalog.py:576-986`）。注：本 AC 未枚举的 Front Matter 其它字段仍存在残余（R3-01）。 |
| Schema-only alias/export/零 Binding 子项 | **BLOCKED** | 依赖正式 1.6.0 Bundle；本阶段不接受 Assurance/Schema-only candidate。 |
| **整项 SR-005** | **DRAFT** | 模块 PASS 不提升整项状态；AC-005-02/05 未执行。 |

## 4. Round 2 关闭核验（独立探针，不采信 PR body）

| Round 2 Finding | 结论 | 独立证据 |
|---|---|---|
| **P2-10** snapshot 引用共享 | **CLOSED** | `catalog.py:288-290` 在驻留复制时 `snapshot = PackageSnapshot(snapshot._files)`，`PackageSnapshot.__init__` 再复制路径/bytes（`importer.py:322-339`）。探针：驻留 snapshot 与源 snapshot **对象不同、`_files` 映射不同**；`object.__setattr__(source.snapshot, "_files", {全篡改})`、`object.__setattr__(candidate, "snapshot", ...)`、改写源 `scripts[0].file`/`resources[0].media_type`/`byte_length` 后，驻留 paths/bytes/scripts/resources 全部保持原值。回归测试 `tests/test_catalog.py:305`。 |
| **P2-11** token 表述 | **CLOSED（表述收窄；非安全边界）** | 类 docstring `catalog.py:917-921` 明确“正常 API 构造守卫（不是安全边界；可导入 token 或 `object.__new__` 可被蓄意代码绕过）”。探针确认 `catalog._GENERATION_TOKEN` 可导入并可用于 `CatalogGeneration(99, {}, _token=...)`，`object.__new__` 亦可绕过——与“非安全边界”表述一致，不构成虚假安全承诺。残留文档 nit：模块级注释 `catalog.py:140` 仍写“仅 SkillCatalog 可创建”，建议同步（follow-up，不计 P2）。 |
| **P2-12** resources 顺序敏感 | **CLOSED** | `catalog.py:802-816` 改为 `expected_set`/`actual_set` 集合对账，`details` 用真实差集 `sorted(...)`；重复路径仍由 `seen` 拒绝（`:764-770`）。探针：`tuple(reversed(resources))` 可激活，驻留集合与源一致；真实缺失时 `details.missing` 正确（如 `['scripts/run.py']`）。回归测试 `:845`。 |
| **P2-13** 空 script registry | **CLOSED** | `catalog.py:583-588` 对 `len(raw_scripts) == 0` 抛 `CATALOG_CANDIDATE_INVALID`。探针：伪造 `scripts/manifest.yaml` 为 `scripts: {}` → Catalog 拒绝；同一内容交给真实 `SkillImporter` → `SCRIPT_REGISTRY_INVALID`，两侧一致。回归测试 `:751`。 |
| **P2-14** skill_id 复检 + Front Matter name | **CLOSED（指定范围）** | `catalog.py:137` 新增 `_SKILL_ID_RE = ^[a-z0-9]+(?:-[a-z0-9]+)*$`，`:350-355` 强制 1–64 位；`:428` 调用 `:434-452` 解析 SKILL.md Front Matter 并比对 `name`。探针：大写/空格/下划线/首尾连字符/双连字符/65 字符/`name` 不一致全部拒绝（`details.reason=front-matter-name`）；真实 Importer 的 64 字符名字包可正常激活，无 false reject；`on/off/yes/no/y/n` 等 YAML 1.1/1.2 差异名（Importer 接受）在 Catalog 也接受。8 类负例见 `tests/test_catalog.py:729`。Front Matter **其它**字段的复核缺口另记 R3-01。 |
| **P2-15b** PR body 证据陈旧 | **CLOSED** | PR body 已更新为 Head `a86222b`、36/36、total 551/551、Round 2 索引；本次实测 36/36、124/124、551/551 与 body 一致。body 仍用仓库规范的 `uv run` 命令，但数字/快照无误，不构成陈旧证据。 |
| **P2-16** 非 str media_type 恒真 `__eq__` | **CLOSED** | `catalog.py:787-801` 要求 `type(resource.media_type) is not str` 即拒绝，且 details 对非 str 只回 `None`。探针：`_AlwaysEqual` 对象与 `str` 子类（重写 `__eq__`/`__hash__`）均被 `CATALOG_CANDIDATE_INVALID` 拒绝。回归测试 `:787`。 |

小结：**P2-10、P2-11、P2-12、P2-13、P2-14、P2-15b、P2-16 全部 CLOSED**（P2-11 按“收窄为非安全边界表述”关闭，非“实现安全门控”）。

## 5. Findings

### P0（阻塞）
无。

### P1（阻塞）
无。

### P2

**R3-01 — Front Matter 复检仅覆盖 `name`，直注路径仍接受 Importer 会拒绝的 SKILL.md（防御纵深缺口，P2）**

`_validate_front_matter_name`（`catalog.py:434-452`）只解析 Front Matter 并比对 `binding name`；不校验未知顶层字段、`when`、`description`/`license` 等字段与 candidate 元数据的一致性。独立探针（用真实 Importer 包伪造 `SKILL.md` 与同字节 snapshot）：

| 伪造 Front Matter | Catalog `activate` | 真实 `SkillImporter` |
|---|---|---|
| 含 `when: 1 > 0` | **ACCEPTED** | `FRONT_MATTER_WHEN_UNSUPPORTED` |
| 含未知字段 `bogus: x` | **ACCEPTED** | `FRONT_MATTER_UNKNOWN_FIELD` |
| `description: OTHER` + candidate.description 为另一文本 | **ACCEPTED** | Importer 总以 Front Matter 派生 description，不可能产生该组合 |

影响与边界：Catalog 的正常输入契约是“SR-004 已验证 candidate”，因此不构成产品热路径 P1；但 AC-005-06 明确把**绕过 Importer 的直注**列为验收对象，本缺口使“伪造 candidate”可在 Front Matter 语义层通过。建议复用 Importer 的 Front Matter 校验（如共享 `_validate_front_matter` 或以 `root_name=skill_id` 调用），或在本模块 docstring/PR 边界中显式声明“只复核 name”；并补对应负例。

**R3-02 — `skill_id` 仅 `isinstance(str)`，非精确 `str` 可让激活“成功”但条目不可达（P2）**

`_SKILL_ID_RE.fullmatch`（`catalog.py:350`）与后续 dict 键使用同一个 `skill_id` 对象；`str` 子类可重写 `__eq__`/`__hash__` 而通过类型/格式检查。独立探针：

```python
class EvilStr(str):
    def __eq__(self, other): return other != ""
    def __ne__(self, other): return other == ""
    def __hash__(self): return 0

forged = replace(valid_candidate, skill_id=EvilStr("evilstr"))
catalog.activate([forged])          # 成功，generation=1，skill_ids() 显示 ('evilstr',)
catalog.get("evilstr")              # CATALOG_SKILL_NOT_FOUND（普通 str 查不到该键）
"evilstr" in catalog.current        # False
```

影响：激活推进 generation 并返回快照，但按规范 Skill ID（普通 `str`）无法读取该条目，破坏“激活成功 ⇒ 可按 ID 访问”的模块不变量；目前仅能由进程内直接构造 `str` 子类触发，正常 Importer 输出为普通 `str`，故定 P2 而非 P1。建议对用于键/格式检查的 `skill_id` 使用 `type(...) is str`（与 `type(snapshot) is PackageSnapshot` 的既有严格风格一致），或在驻留时规范化为精确 `str`；补一个负例。

### 已核查无问题（本轮增量与模块整体）

- 导入 `_split_front_matter` 不构成循环依赖（`importer.py` 不反向导入 `catalog`），`skills/__init__.py` 先 importer 后 catalog；`import ca_agent_next.skills` 正常。
- `media_type_for_path` 改名后无残留 `_media_type` 调用点，Importer 124/124 回归通过。
- 资源集合对账 + 重复路径检查等价于多重集相等；顺序仅在驻留 tuple 中保留，无排序语义依赖。
- 失败原子性：`_validate_batch` 在锁外完成全部校验/复制，`activate` 仅在成功后于锁内构建并发布新代际；任一失败 generation 不变（`tests/test_catalog.py:988` 两测试）。
- pin/current/get 的锁与快照语义未变；旧代际不可变（frozen/slots + MappingProxyType）。
- 热路径 0 FS/子进程事件（audit hook 探针），与 AC-005-01 一致。
- `CatalogError` 全部失败归一化，`details` 不含原始异常文本/绝对路径；新增分支仍复用稳定错误码，无新增错误码破坏面。
- `_InMemoryYAML` 直接断言仍在（`tests/test_catalog.py:1148`）；本轮 Front Matter 解析同样使用该 loader，未引入 ruamel 插件目录扫描。

## 6. Verdict

**APPROVE_FOR_READY（模块级，非 GitHub APPROVED）**

- 0 P0 / 0 P1 / **2 P2（R3-01、R3-02）**。
- Round 2 的 P2-10、P2-11、P2-12、P2-13、P2-14、P2-15b、P2-16 均独立复验 **CLOSED**；无未关闭的旧阻塞性主张。
- AC-005-01/03/04/06（模块范围/本阶段子例）PASS；AC-005-02/05/Schema-only BLOCKED；**整项 SR-005 仍 DRAFT**。
- 不以本结论替代 GitHub required checks 或 Owner 合并决定；本评论为独立模型评审，不构成 GitHub APPROVE。

## 7. Follow-ups

1. **R3-01**：扩大 Front Matter 复核到 Importer 同级（`when`/未知字段/元数据一致性），或明确记录“只复核 name”的边界并补负例。
2. **R3-02**：对 `skill_id` 使用精确 `str` 类型检查/规范化，避免自定义 `str` 子类键导致不可达条目；补负例。
3. 同步 `catalog.py:140` 的模块级 token 注释与 `:917-921` 的“非安全边界”表述；顺手补 `skills/__init__.py` 末尾换行（历史 nit）。
4. 合并后回填 SR-005 §6（实施 PR/受测 SHA `a86222b`、36/551 证据、评论链接），并按阶段保留 AC-005-02/05/Schema-only BLOCKED；整项 SR-005 维持 DRAFT。
5. 延续 Round 2 未固化项：热路径 audit-hook 回归测试、跨进程 pin/pickle 限制说明。

## 8. 评审产物与评论

- 本文件：`reviews/PR-135/round-3-a86222b.md`
- Review branch：`review/pr135-r3`
- PR 评论：`#7253979978` — https://github.com/odango-chan/ca-agent-next/pull/135#issuecomment-7253979978（GraphQL 回读 `databaseId`/`url`；Round 2/1 评论 ID 与时间戳未变，未编辑/删除任何既有评论）。