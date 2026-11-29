# PR #131 Round 3 独立评审

- **Review Round:** 3
- **Repository:** odango-chan/ca-agent-next
- **PR:** #131（Draft）
- **Base SHA:** `b6c2d73412c9fd30e22dcada1378bac973f51e9e`
- **Head SHA:** `a463b849114090a17ee66d1d5c84f2fa7521d397`
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，独立上下文）
- **Scope:** 本轮增量 `98a31bf..a463b84`（3 文件，+142/−22）；完整 PR 范围 `b6c2d73...a463b84`（5 文件，+943/−131）回归核对。

## Test Evidence

| 核对项 | 命令 | 结果 |
|---|---|---|
| 远程 Head | `git ls-remote origin refs/pull/131/head` | `a463b84…` |
| Base 范围 | `git diff --name-status b6c2d73...a463b84` | 仅 5 文件，无 docs/CI/lock/pyproject |
| P1-1 循环 | slow-body 单测 ×20 | 20/20 PASS |
| 模块全量 ×3 | `unittest … test_artifact_channel.py -v` | 3 次 `Ran 102 tests / OK` |
| 定向 5 用例 | sealed publish / long key / unknown seal / ERROR expiry / deep wire | OK |
| 全量门禁 | `scripts/unittest_gate.py` | Host 52、Plugin 93、Review Context 86、Total **389/389**，skip=0 |
| 编译 | `compileall` | exit 0 |
| 测试数量 | base vs head | 81 → 102，0 删除，无 skip/xfail |
| 工作区 | `git status` / `git diff -- uv.lock` | 仅预存 `?? artifacts/`；uv.lock 无 diff |

独立探针（/tmp，已删除）：

```
PROBE publish_after_seal_expire codes=['ARTIFACT_REFERENCE_INVALID','ARTIFACT_REFERENCE_INVALID'] invocations=0
PROBE long_key count=1 maxlen=71 first_prefix=sha256:
PROBE long_id_reuse=REJECTED ARTIFACT_REFERENCE_INVALID
PROBE slow_continue run=0 status=b'HTTP/1.1 400 Bad Request' elapsed=0.231
PROBE slow_continue run=4 status=b'HTTP/1.1 400 Bad Request' elapsed=0.216
```

## Findings

### P0
无。

### P1
无。

### P2

**P2-R3-01（本轮引入的语义缺口）`SHUT_RD` 后已读完 body 的请求不再受总 deadline 硬约束。**
- 位置：`artifacts/__init__.py:1135`（`_abort_request`）、`:1280`（`staged.finish()`）、`:1293`（写 201）。
- 问题：`SHUT_RD` 不记录已超时；若 body 已收完而后处理超过 `requestTimeoutMs`，仍可返回 201 并保留 staged。探针（200ms deadline + 550ms finish 延迟）：`elapsed=0.552 status=201`、staged 保留。
- 影响：偏离 F05 §6.2「任何超时…丢弃本次 staged outputs」；触发需本地后处理超 deadline，正常路径未观测，P2 非阻断。
- 建议：timer 置超时标志 + `_handle_post` 在 finish 前与 201 前检查，超时 abort staged 并 400。

**P2-R3-02 slow-body 测试 deadline 断言偏松。**
- 位置：`tests/test_artifact_channel.py:1089`（sleep 0.5）、`:1092`（`assertLess(elapsed, 2.0)`）。
- 问题：200ms deadline 却允许 2.0s；~1.9s 返回的实现仍通过。
- 建议：收紧 `<1.0` 或单独测量响应到达 <0.5s；实测正常 0.216–0.239s。

**P2-R3-03（低）短 ID 与 `sha256:` 墓碑键命名空间碰撞。**
- 位置：`artifacts/__init__.py:226`。
- 问题：短 ID 可等于 `sha256:<digest>`（71 字符），与长 ID 摘要共用键导致误拒（探针 `alias_create=REJECTED`）；无误放行。
- 建议：短 ID 加 `raw:` 前缀或统一 hash。

**P2-R3-04（低）fixture 深度依赖子进程 recursionlimit 且上限 5000。**
- 位置：`tests/fixtures/provider_v2_fake.py:277`；`test_artifact_channel.py:1888` 仍硬编码 998。
- 现状：当前 1000 → 1050 层，能触发 `RecursionError`；若 Host 提高 limit 或 >4950，用例可能翻转。
- 建议：由 Host 侧推导深度或移除上限。

## 上轮 Finding 关闭情况

| 上轮 ID | 状态 | 依据 |
|---|---|---|
| P1-1 slow-body 单次 recv flake | **CLOSED** | `_read_http_response` 循环收满；严格 400 + ARTIFACT_ + staged/output 空；20/20、3 次全量通过；客户端持续写探针 5/5 返回完整 400 |
| P2-1 `_publish` 绕过墓碑 | **CLOSED** | `_publish` 建 state 前查墓碑；publish_input/output 均覆盖；seal+expire 后 invocations=0 仍拒 |
| P2-2 墓碑 ID 字节无界 | **CLOSED** | `_tombstone_key` 三处一致；1028 字符 ID → 71 字符键；淘汰后旧材料不可读 |
| follow-up 未登记 ID seal 污染 | **CLOSED** | 仅 state 存在时写墓碑；新增测试通过；ERROR 终态仍进墓碑 |
| follow-up 998 层依赖固定 limit | **CLOSED（当前环境）** | fixture `min(5000, limit+50)`；1050 层 JSON 正常、遍历触发 RecursionError；上限残留见 P2-R3-04 |

## 验收标准

未删除/跳过/弱化测试；测试 81→102，gate 368→389；slow-body 从 400/408/空响应收紧为明确 400 + ARTIFACT_ + 空 staged；独立探针与测试一致。

## Verdict

**APPROVE_FOR_READY**（模型级，0 P0 / 0 P1 / 3 P2 + 1 低优先级 follow-up；非 GitHub APPROVED）

## Follow-ups

1. P2-R3-01：timer 置超时标志并在 finish/201 前检查。
2. P2-R3-02：收紧响应时间断言。
3. P2-R3-03：短键加独立前缀。
4. P2-R3-04：深度由 Host limit 推导。
5. 低优先级：invocationId 长度上限；release/expire 补 store 墓碑。
