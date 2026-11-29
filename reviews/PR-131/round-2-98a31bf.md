# PR #131 Round 2 独立评审

- **Review Round:** 2
- **Repository:** odango-chan/ca-agent-next
- **PR:** #131（Draft）
- **Base SHA:** `b6c2d73412c9fd30e22dcada1378bac973f51e9e`
- **Head SHA:** `98a31bfac4d85464d916971e7ce29f141e0ec272`
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash，独立上下文）
- **Review Scope:** `git diff b6c2d73...98a31bf --name-status` 恰为 5 文件（artifacts/provider_v2/manifest/fixture/test），无 docs/CI/lock/pyproject；本轮增量 `928c921..98a31bf` 仅 artifacts/fixture/tests（+163/−12），逐行审阅。

## Test Evidence

| 命令 | 结果 |
|---|---|
| `unittest ... test_artifact_channel.py`（第 1 次） | 99 tests, OK, 0 skipped |
| 同上（第 2 次） | **FAILED（1）**：`test_channel_slow_body_times_out` |
| 同上（第 3 次） | 99 tests, OK |
| 单测循环 20 次 | **2/20 失败**（同一断言 `assertIn(b"ARTIFACT_", data)`） |
| 本轮 4 个新测试循环 5 次 | OK×5 |
| `unittest_gate.py`（2 次） | 386/386 passed, exit 0 |
| `compileall` | exit 0 |

网络 flake 说明：测试单次 `recv(4096)`，server header/body 分两次 flush，失败样本为「header 完整、body 为空」。

## Findings

### P0
无。

### P1

**P1-1 `test_channel_slow_body_times_out` 单次 `recv` 读响应，~10% 概率假失败。**
- 位置：`tests/test_artifact_channel.py:962`（测试）、`:993-995`（单次 `recv`）、`:1005`（`assertIn(b"ARTIFACT_", data)`）。
- 根因：`src/ca_agent_next/artifacts/__init__.py:1291-1306` 先 flush header、再 write body；客户端只读一次可能只拿到 header 段。失败数据为 `HTTP/1.1 400 Bad Request ... Content-Length: 80` 且 body 空。
- 引入：本 PR `36298ed` 新增 body 断言（base 只断言状态行 400）。
- 影响：本 PR 自己的验收命令不可复现为绿；gate 386/386 两次未触发该 flake。
- 建议：循环读取到 header 结束符 + Content-Length 字节或 EOF/超时，再断言 400 + `ARTIFACT_`。

### P2

**P2-1 墓碑只拦 `create_invocation`；`_publish` 惰性建 state 仍可在终态 ID 上造新可读材料。**
- 位置：`artifacts/__init__.py:282-288` vs `:763-789`。
- 探针：`seal_invocation("inv-p")` → `expire()` → `publish_input` 成功且 `read_input` 读回 `b"revived"`；`create_invocation` 仍被拒。
- 评估：Host-only API、无 Provider 可达路径，P2；建议 `_publish` 同样查墓碑或文档化复用语义。

**P2-2 墓碑容量有界但字节无界：保留 caller 原始 ID 字符串。**
- 位置：`deque(maxlen=4096)`/`_completed_set`（`:251-252`）、`_remember_completed_locked`（`:935-942`）；`invocationId` 无长度上限。
- 建议：长度上限或摘要键，使内存上界为常数。

## 上轮 Finding 关闭情况

- **P2-N1（completed 拒绝非持久）：CLOSED。** `seal_invocation` 无条件写墓碑（`:312-324`）；`create_invocation` 在取/建 state 前查墓碑（`:282-288`）；`close()` 锁内清空（`:734-750`）；淘汰无 off-by-one（deque 满时先 discard 再 append/add，set 同步）；线程安全；独立探针 8 线程 ×300 轮无死锁。新增测试真实调用 `expire()`/4096 次终态，断言非空。残留：未登记 ID seal 污染墓碑（生产不可达）；`_publish` 缺口（P2-1）。
- **P2-N2（深层 result 缺端到端用例）：CLOSED。** fixture 真实 998 层、artifactRef 最深层；测试经 `PluginManager.invoke_tool`，断言 ERROR/REMOTE_RESPONSE_INVALID、staged/outputs/inputs 空、`_active=={}`、terminal、READY、后续新 Invocation RESULT。机制核验：错误消息为 `_finalize_outputs` 兜底，浅层对照成功，证明由深度触发。

## 回归检查

base 81 → 上轮 95 → head 99，0 删除；无 skip/xfail；`git diff` 未见弱化断言、mock 内部函数规避；未发现伪造证据；未发现与 F05 §11 冲突（seal 立即 purge 输入不损害 Provider 响应前消费，输出保留至 TTL）。

## Verdict

**NEEDS_REVISION**（P1-1 阻断；P2-N1/N2 已关闭）

## Follow-ups

1. P1-1：完整读响应后断言。
2. P2-1：`_publish` 查墓碑 + 测试。
3. P2-2：invocationId 长度上限/摘要键。
4. 未登记 ID seal 墓碑污染。
5. 998 层用例按 `sys.getrecursionlimit()` 推导深度。
6. 本机 `uv run` 可能按镜像改写 `uv.lock`；建议 `--frozen`。
