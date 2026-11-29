# PR #131 Round 4 独立评审（最终轮）

- **Review Round:** 4
- **Repository:** odango-chan/ca-agent-next
- **PR:** #131（Draft）
- **Base SHA:** `b6c2d73412c9fd30e22dcada1378bac973f51e9e`
- **Head SHA:** `20b4b09eba8ef5e12215c6e99b2b0d5973f4436a`
- **Reviewer:** DeepSeek Harness 子 Agent（deepseek-v4.1-flash-1017，独立上下文）
- **Scope:** `a463b84..20b4b09` 增量（2 文件，+115/−9）+ `b6c2d73...20b4b09` 全量 + 上轮 4 项 P2 + 回归门禁

## Test Evidence

| 命令 | 结果 |
|---|---|
| `git diff b6c2d73...20b4b09 --name-status` | 5 文件（artifacts/manifest/provider_v2/fixture/test）；无 docs/CI/lock/pyproject |
| `git diff a463b84..20b4b09 --stat` | 2 文件 +115/−9（产品 + 测试） |
| 模块测试 2 次 | `Ran 104 tests / OK`（skip/xfail=0） |
| `unittest_gate.py` | Host 52、Plugin 93、Review Context 86、Total **391/391**，exit 0 |
| `compileall` | exit 0 |
| 测试数 | base 81 → 102 → **104**（+2，0 删除） |

独立探针（/tmp，已删除）：

- 550ms finish + 200ms deadline → **400**、body 含 `exceeded the request deadline`、无 201、`staged_for=()`、`outputs_for=()`、无孤儿文件、`counters.posts=0`；
- 同 invocation+slot 立即重传 → 201（abort 后资源已释放）；
- 正常快速 POST → 201；GET → 200 + 原 payload；
- 550ms finish + 默认 3s → 201（monotonic 兜底不误杀）；150ms finish + 200ms → 201；
- `finish()` 后 `staged.abort()` 安全、幂等、无异常逃逸、无重复响应、无漏 abort；
- 真实键碰撞对：404 字节长 ID 的 `sha256:<digest>` 作为短 ID，旧实现会误拒，新实现放行；两段命名空间互斥；键长 71/75，均 ≤328。

## Findings

### P0
无。

### P1
无。

### P2（低，均不要求本轮修复）

**P2-R4-01** slow-body 测试余量：`elapsed` 从建连前计时且固定 `sleep(0.5)`，实测约 0.63s，余量 0.37s；产品真延迟 0.202–0.209s。建议按“最后发送→响应”测量。

**P2-R4-02** `tests/test_artifact_channel.py:586` 注释仍写“短键原样”，与 `raw:` 前缀不符。

**P2-R4-03** 命名空间测试未构造“长 ID digest 恰等于短 ID”的真实碰撞对（独立探针已验证行为正确）。

**P2-R4-04** `_handle_post` 检查点 3 与检查点 2 之间无实质工作，属微秒级防御性重查；建议注释或合并。

**P2-R4-05** 硬 deadline 覆盖 `finish()`/fsync：body 已收全但 finish 跨越 deadline 会被丢弃并 400（正确取舍）。建议在 SR-010/v2 证据中明确“deadline 含本地持久化时间，Provider 应重试而非视为 201”。

## 上轮 Finding 关闭情况

| 上轮 ID | 状态 | 依据 |
|---|---|---|
| P2-R3-01 deadline 后仍可 201 | **CLOSED** | `_deadline_expired` Event + monotonic 兜底；finish 前/后/201 前三处检查；探针 550ms→400、快速→201、GET 正常 |
| P2-R3-02 elapsed<2.0 偏松 | **CLOSED（实现）** | 收紧 `<1.0`；slow-body 10/10 通过；余量问题见 P2-R4-01 |
| P2-R3-03 墓碑键命名空间 | **CLOSED** | `raw:`/`sha256:` 互斥；真实碰撞对探针正确 |
| P2-R3-04 fixture 深度依赖 limit | **未关闭（沿用低优先级 follow-up）** | 默认 limit 下通过；Host `setrecursionlimit(2000)` 后两 deep 测试 FAIL，接受为 follow-up |

## 回归检查

测试删除行仅两处：slow-body 旧容错块替换为严格断言；`_make_driver` 参数化 providerId。无 skip/xfail/expectedFailure 新增；无断言削减；未发现伪造证据。

## Verdict

**APPROVE_FOR_READY**（模型级；0 P0 / 0 P1；仅剩非阻断 P2/低优先级 + 1 项沿用 follow-up；非 GitHub APPROVED）

## Follow-ups

1. P2-R3-04：deep 测试深度确定性化（不依赖 recursionlimit）。
2. P2-R4-01：slow-body 测量口径。
3. P2-R4-02：注释修正。
4. P2-R4-03：真实碰撞对入测试。
5. P2-R4-04：检查点 3 注释/合并。
6. P2-R4-05：SR-010/v2 证据明确 deadline 覆盖持久化、Provider 重试语义（由主 Agent 回填）。
