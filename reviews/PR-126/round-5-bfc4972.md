# PR #126 Round 5 独立评审（合并后补录）

- Review Round: 5（合并后补录，post-merge recording）
- Reviewer: DeepSeek Harness 子 Agent（模型 deepseek-v4.1-flash；独立上下文）
- Time: 2026-11-29T09:09:19+08:00
- Repository: odango-chan/ca-agent-next
- PR: #126 (MERGED, merge `f23c7e7915b8ce48dba20fb8cec24df8e3f5fde0`)
- Review Head: `bfc4972305af9d09d203f064093c67f292f5cdfc`
- Base: `d46f5414a1c9cd2a283531c78745872449894aa2`（`git merge-base d46f541 bfc4972` 返回该 SHA；merge commit 父提交为 `d46f541` + `bfc4972`，实际 diff 范围与 PR 记录一致）
- Review Scope: 完整阅读 `git diff d46f541..bfc4972 --stat`（13 files, +5672/−31；其中 `src`/`tests` 7 files, +5602/−2），逐行审阅 `src/ca_agent_next/artifacts/__init__.py`、`src/ca_agent_next/plugins/provider_v2.py`、`src/ca_agent_next/plugins/errors.py`、`src/ca_agent_next/plugins/manager.py`、`src/ca_agent_next/plugins/__init__.py`、`tests/test_artifact_channel.py`、`tests/fixtures/provider_v2_fake.py`；读取 SR-010 AC-010-01～05 与 §6.1，读取 F05 §5、§6.2、§9～11（v2 channel 契约实际在 §6.2），以及 F03.05 §6.3～6.6、§8.1、§12.7；用 `gh pr view 126 --json ...` 核对元数据与 checks，未发评论。
- 说明：本报告在 PR 已合并后补录。合并前 PR #126 没有 GitHub PR Review / Review comment；本评论与本文档是首次正式留存。此前 Issue #94 中的检查点评论不是正式评审记录。

## Test Evidence

环境：macOS arm64；`uv 0.13.10`（`/Users/xiaotuanzi/.local/uv-0.13.10/uv`）；Python `3.14.6`。

| 环境/代码 | 命令 | 实际输出摘要 |
|---|---|---|
| 主工作区 `1adbc33`（`src`/`tests` 与 `bfc4972` 相同） | `uv run --no-sync --locked --group dev --extra plugins python -W error::ResourceWarning -m unittest discover -s tests -p test_artifact_channel.py -v` | `Ran 81 tests in 8.057s` / `OK` / exit 0 |
| 主工作区 `1adbc33` | `uv run --no-sync --locked --group dev --extra plugins python scripts/unittest_gate.py` | Host 52/52、Plugin 93/93、Review Context 86/86、Total 368/368，`overall_exit_code=0` |
| 主工作区 `1adbc33` | `uv run --no-sync --locked --group dev --extra plugins python -m compileall -q src tests` | exit 0 |
| 独立 worktree `/tmp/ca-review-126`，detached `bfc4972` | `PYTHONPATH=/tmp/ca-review-126/src ... python -W error::ResourceWarning -m unittest discover -s tests -p test_artifact_channel.py -v` | `Ran 81 tests in 8.115s` / `OK` / exit 0；已先打印确认 `ca_agent_next.__file__` 指向 `/tmp/ca-review-126/src/...` |
| 独立 worktree `bfc4972` | `PYTHONPATH=/tmp/ca-review-126/src ... python scripts/unittest_gate.py` | Host 52/52、Plugin 93/93、Review Context 86/86、Total 368/368，`overall_exit_code=0` |
| 独立 worktree `bfc4972` | `PYTHONPATH=/tmp/ca-review-126/src ... python -m compileall -q src tests` | exit 0 |

PR checks：`statusCheckRollup` 为 13 个 SUCCESS、3 个 SKIPPED（均为 Bootstrap Policy Check），无失败。该事实只作为平台 CI 记录，不改变本次代码结论。

## 逐 AC 结论

| AC | 结论 | 证据 |
|---|---|---|
| AC-010-01 | PASS | `ProviderV2InitializeTests` 13 项：`test_manager_initializes_provider_and_partitions_bindings`、`test_missing_channel_marks_artifact_bindings_not_configured`、`test_invalid_channel_configuration_fails_before_process_start`、`test_non_finite_config_timeouts_fail_before_process_start`、`test_invalid_channel_bounds_fail_before_process_start`、`test_catalog_must_partition_every_requested_backend`、`test_duplicate_driver_registration_is_rejected`、`test_catalog_version_mismatch_fails_closed` 等；实现见 `provider_v2.py:502-545`、`provider_v2.py:807-1017`。providerId 本身不匹配没有独立测试（P2-03）。 |
| AC-010-02 | PASS | `ArtifactStoreTests` 13 项与 `ArtifactChannelTests` 16 项覆盖 opaque ref、同 Invocation 回读、跨 Invocation、错误 direction/slot、过期、GET 路径/引用拒绝；`test_caller_supplied_artifact_ref_is_never_forwarded`、`test_authorized_ref_replaces_caller_field` 覆盖模型伪造 ref；实现见 `artifacts/__init__.py:220-223`、`artifacts/__init__.py:423-499`、`provider_v2.py:1136-1204`。有界 tombstone 复用风险见 P2-01。 |
| AC-010-03 | **FAIL（边界）** | 常规 GET/POST、mediaType、Content-Length、per-artifact/aggregate/attachment 配额、无 digest header、staged 不可读、`os.replace` 原子提交均有测试并通过；但 P1-01 证明带外部 `$ref` 的 `responseSchema` 在结果求值时抛出未捕获的 `jsonschema._WrappedReferencingError`，`_finalize_outputs` 未 abort staged，违反“任何错误/Schema 不符都 abort 全部 staged”的 fail-closed 契约。 |
| AC-010-04 | PASS（限定触发项） | `ProviderV2LifecycleTests` 17 项覆盖 cancel/timeout/Provider 退出/部分上传/配额/超大帧，`ArtifactStoreFailureTests` 5 项覆盖 commit 回滚与多输出 all-or-nothing；`test_cancel_with_staged_output_discards_it`、`test_partial_output_upload_is_discarded`、`test_pending_map_drains_after_max_in_flight_calls` 等通过。P1-01 的异常路径不属于本 AC 列出的触发项，但也会留下 staged/active，需随 P1 修复；MUTATION 拒绝无独立测试（P2-03）。 |
| AC-010-05 | PASS | `test_missing_channel_marks_artifact_bindings_not_configured` 验证 plain binding 正常派发、`codecCalls=0`、artifact binding 在写 invoke 帧前拒绝、无 artifact GET；`test_unsupported_backend_is_not_available` 验证 `NOT_IMPLEMENTED` 不进入 invoke；实现见 `provider_v2.py:601-613`、`provider_v2.py:1004-1015`。 |

**范围边界（必须保持）：** AC-010-06a、06b、07、08、09、10，正式 Provider 2.0.0 互操作与系统 E2E 均不在本次 PASS 范围，保持 **NOT_RUN/BLOCKED**。`tests/fixtures/provider_v2_fake.py` 是计数型测试 Provider，不是 AC-010-09 的互操作证据，也不是 Owner mutation 证据。

## Findings

### P0

无。

### P1

#### P1-01 非 `ValidationError` 的 Schema 求值异常逃逸，staged/active/terminal 状态未清理

- **文件：** `src/ca_agent_next/plugins/provider_v2.py:1297-1305`（Schema 校验的 `except` 元组）、`provider_v2.py:1267-1288`（`_outcome_for` 调用 `_finalize_outputs` 后执行 active/terminal 清理）、`provider_v2.py:1332-1344`（`_collect_result_refs` 所在 try 仅捕获 `PluginError`/`ArtifactError`）；对照 `src/ca_agent_next/plugins/manifest.py:508-573` 中已有的离线 `$ref` 闭包校验。
- **问题：** `_validate_descriptor` 只做 `Draft202012Validator.check_schema`（`provider_v2.py:1052-1067`），会接受带外部 `$ref` 的 `responseSchema`。结果校验时 jsonschema 4.26 对不可解析的远程引用抛出 `jsonschema.exceptions._WrappedReferencingError`（`Unresolvable`），不在 `except (ValidationError, TypeError, ValueError)` 中；异常直接逃出 `_finalize_outputs`，`store.abort_staged()` 不执行。随后异常穿过 `_outcome_for` 到 `_on_done`，`_active`、`_terminal_set`、`_seal` 的清理路径全部跳过。结果是：`manager.invoke_tool()` 抛出非 `PluginError` 的异常而不是 `ToolOutcome`；该 Invocation 的 staged 输出保留到 TTL；`_active` 残留使同 ID 永久被拒；Provider 可反复用不同 ID 触发，形成状态/磁盘泄漏。
- **可复现依据（在 `bfc4972` worktree 执行，实际输出）：**

  ```text
  # 直接调用 _finalize_outputs，responseSchema 含 "https://example.invalid/schema.json"
  RAISED jsonschema.exceptions._WrappedReferencingError Unresolvable: https://example.invalid/schema.json
  staged after: 1 outputs: 0

  # 通过 PluginManager + fixture Provider 全链路
  RAISED jsonschema.exceptions._WrappedReferencingError Unresolvable: https://example.invalid/schema.json
  staged 1 outputs 0
  active ['inv-1'] terminal False pending 0
  driver state READY
  ```

  同一路径还有第二个向量：结果为约 998 层嵌套时 `json.loads` 仍成功，但 `_collect_result_refs` 递归抛 `RecursionError`，同样不会被上述 `except` 捕获，留下 staged/active。此前只修复了 reader 端 `json.loads` 的 `RecursionError`（`test_reader_parse_exception_fails_closed`），未覆盖结果遍历/结果 Schema 求值。
- **建议：** 在 catalog 阶段对 `responseSchema` 复用 `manifest._check_local_refs` 的离线闭包校验（拒绝远程 `$ref`/`$dynamicRef`，校验本地 fragment）；在 `_finalize_outputs` 用 `except Exception` 收敛为 `REMOTE_RESPONSE_INVALID` 并 abort 全部 staged；在 `_outcome_for` 用 `try/finally` 保证 active pop、terminal 记录、seal 与 abort；补充外部 `$ref` 与深层嵌套 result 的负例。

### P2

#### P2-01 有界 terminal tombstone 允许 Invocation ID 在窗口后复用，并消费旧 sealed 输入

- **文件：** `src/ca_agent_next/plugins/provider_v2.py:416-417`、`provider_v2.py:584-593`、`provider_v2.py:1423-1432`；`src/ca_agent_next/artifacts/__init__.py:265-296`（当前 checkout 行号可能随提交漂移）。
- **问题：** `_terminal_order` 最大 4096，`_remember_terminal_locked()` 淘汰最旧 ID 后，`invoke_tool_async()` 不再拦截该 ID。`ArtifactStore.create_invocation()` 只拒绝 `released`，不拒绝 `completed_at`；`seal_invocation()` 也不清除旧输入。若同一 caller-supplied Invocation ID 在 4096 个终态调用后被复用，`_prepare_arguments()` 的 `store.inputs_for(invocation_id)` 会返回旧 sealed Invocation 的已发布输入并注入；Host 再尝试 publish 新输入时会因旧 slot 占用而失败。这样新调用可能消费旧协议 bytes，违反 Invocation 边界隔离；Current `test_completed_invocation_id_cannot_be_reused` 只覆盖墓碑未淘汰的即时复用。
- **可复现依据：**

  ```text
  reopened sealed invocation; old inputs: [True]
  new input publish: ArtifactError ARTIFACT_REFERENCE_INVALID
  ```

- **建议：** `create_invocation()` 拒绝 `completed_at is not None` 的状态；或 `seal_invocation()` 清理/标记不可复用并让 terminal tombstone 与 store 材料 TTL 对齐；补充墓碑淘汰后的复用负例。

#### P2-02 aggregate 预检非原子，并发 POST 可短暂超过 `maxAggregateBytes`

- **文件：** `src/ca_agent_next/artifacts/__init__.py:298-336`（`check_output_capacity` 在锁内计算后释放）、`artifacts/__init__.py:362-416`（`begin_output` 不预留字节）、`artifacts/__init__.py:1121-1122`、`artifacts/__init__.py:565-570`。
- **问题：** 两个并发 POST 可在第一个尚在读取时都通过 aggregate 预检，因为 `_staged` entry 的 `byte_length` 只在读取过程中增长，begin 不预留声明长度。最终 `commit_outputs()` 会以 `ARTIFACT_QUOTA_EXCEEDED` fail-closed，且 `_finalize_outputs` 会 abort，但暂存阶段可达到 `maxAttachments × maxArtifactBytes`（默认约 8 MiB，而 aggregate 为 4 MiB），与“POST 读取前 aggregate 预检”的意图不完全一致。
- **建议：** 在 `begin_output`/`check_output_capacity` 中原子预留声明长度（例如 pending reservation），abort/finish 时精确释放；增加并发 POST 负例。该问题不导致可读产物发布，故列为 P2。

#### P2-03 部分负例断言弱化、关键边界缺测试

- **文件：** `tests/test_artifact_channel.py:817-828`（`test_post_partial_body_is_discarded` 只断言 `outputs_for == ()`，未断言 `staged_for == ()`）、`test_artifact_channel.py:746-785`（`test_channel_slow_body_times_out` 在收到连接重置/超时后接受空响应，只断言 staged 为空，未断言 HTTP 响应或 deadline 内失败）。
- **问题：** 当前断言无法阻止“部分上传后 staged 未清理”或“超时后只清理不响应”的回归；若删除 handler 中的 `staged.abort()`，`test_post_partial_body_is_discarded` 仍可能通过。另缺：providerId（非仅 providerVersion）不匹配、`ProviderBindingSpec` 对 `MUTATION` 的拒绝、外部 `$ref` responseSchema、墓碑淘汰复用、v1 digest header 的 POST 负例。
- **建议：** 补 `assertEqual(store.staged_for("inv-1"), ())`；slow-body 测试断言在合理时限内结束并允许明确的 400/连接关闭之一；增加上述未覆盖负例。

## 上轮 Finding 关闭情况

不适用（本 PR 合并前无 GitHub 留存评审；此前对话中的四轮整改无法按 §8.3 审计）。

## Verdict

**NEEDS_REVISION**

该 PR 已 **MERGED**，以上是合并后补录的代码质量结论，不代表 GitHub 平台审批状态，也不声称 `APPROVED`。模块常规路径测试全部通过（81/81、368/368、compileall 通过），但 **P1-01** 是明确的 fail-closed 契约违反：Schema 求值异常（外部 `$ref`/深层 result）逃逸后不清理 staged、不收敛 active/terminal，且向统一 Action Boundary 抛出非 `PluginError`；因此 AC-010-03 的边界结论不能记录为 PASS。修复 P1-01 及 P2-01/P2-03 后应重新复核；P2-02 可一并处理。AC-010-01、AC-010-02、AC-010-05 在本次模块范围内 PASS；AC-010-04 的 cancel/timeout/exit/partial/quota 子项 PASS，但异常路径需随 P1-01 加固。AC-010-06a/06b/07/08/09/10 与正式 Provider 2.0.0 互操作/系统 E2E 继续保持 **NOT_RUN/BLOCKED**。

## Follow-ups

（非阻断项：见 P2-01～P2-03。）
