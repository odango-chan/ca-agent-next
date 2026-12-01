# SR-011 Host response/delivery 生命周期模块证据

> 文档版本：0.1.4
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：不声明 AC-011-05 系统组合或真实 OpenAMSM/Provider/Owner E2E；详见文末「非声明」。

- 任务：Issue [#149](https://github.com/odango-chan/ca-agent-next/issues/149) 的 Host response obligation 增量（Request → Skill Result → Response → Delivery）。
- 性质：**Host 模块前置证据**。不证明 AC-011-05 系统组合、真实 OpenAMSM/Provider/Owner E2E 或 SR-011 整项 PASS。
- 设计依据：F05 v0.4.23 §9、§11、§11.1；SR-011 v0.3.15 §5.2。
- 实施 PR：[#182](https://github.com/odango-chan/ca-agent-next/pull/182)。

## 受测范围

| 边界 | 断言 |
|---|---|
| Request | Host 接收 Event 后创建 request identity、唯一 response obligation、channel/delivery 绑定；同一 request_id 生命周期内只保留一条记录，重复 accept 冲突拒绝 |
| Skill Result | 只含 `request_id`/status/headers/body；直接回到 Request；无 Delivery/Channel/Obligation/Goal 字段；类型/字段非法 fail-closed |
| Host Response | 由 Host 为精确 obligation 组装；不是 Delivery；不携带 Goal outcome |
| Delivery | 仅经唯一 `ResponseObligationRegistry` 三元校验写入绑定 waiter；重复/迟到只 REJECTED，错误流写入 0 |
| 状态机 | `WAITING → RESPONSE_READY → DELIVERING → DELIVERED`；失败/异常终止进入 `FAILED`/`ABORTED`；终态不可逆 |
| 异步等待 | `wait_for_response` 以事件等待 Skill Result/abort/shutdown/TTL 到期；超时返回稳定 `HOST_RESPONSE_WAIT_TIMEOUT`，不改变状态 |
| 失败与最终责任 | 执行失败写最终失败 Response 并记 FAILED；投递失败/过期/关闭 channel/旧 generation fail-closed 并撤销孤儿义务；shutdown 覆盖非终态请求 |
| TTL 到期 | `expire()` 把到期义务转 EXPIRED，并把对应请求收敛为 FAILED/ttl expired、唤醒等待者；TTL 判定使用 registry 自己的 clock 时间域；清理非阻塞，dispatch 持 registry 锁时立即返回，accept/record/deliver/fail/wait 会顺带 best-effort 清理 |
| 进行中投递 | `DELIVERING` 在 channel 写入期间可观测；并发/重入重复投递返回 `DELIVERY_IN_PROGRESS`，abort 同样被拒，且不产生二次写入或状态回退 |
| 权威内容不可变 | Response body 记录时深拷贝、headers 只读；每个投递/重放边界再取独立副本，adapter 篡改不影响权威内容或后续 replay；无法安全分离的 body 按非法结果拒绝 |
| 锁边界 | 生命周期路径调用 `ResponseObligationRegistry` 时绝不持有生命周期锁（含 clock 读取），channel waiter 回调与并发 accept/abort/shutdown/replay 不形成锁序环 |
| clock 故障 | 生命周期层的 clock 读取全部在锁外且在状态迁移前；deliver/fail 失败保持原状态或收敛到 registry 真实终态，不遗留永久 `DELIVERING` 或孤儿 ACTIVE 义务；shutdown 用 wall clock 兜底仍完成撤销 |
| 重放 | 只允许对 DELIVERED 发起；新三元、原义务不变、不重新执行 Skill；重放失败不改变原投递 |
| 模型边界 | ModelProposal 携带 Host 身份或声明 Host 完成时 `MODEL_PROPOSAL_INVALID`；Host 身份检查与 JSON 校验在同一次遍历完成，hostile/有状态 Mapping 无法在两次遍历间隐藏身份；生命周期不接受 ModelProposal 作为 Skill Result |
| 单一权威 | 不新增第二套 Response Router/三元表；统计直接来自唯一 registry |

## 命令与结果

环境 A（权威全量 gate）：WSL2 Ubuntu-26.04 + Python 3.14.6 + uv 0.13.10。

```text
uv sync --locked --group dev --extra plugins
uv run --no-sync --locked --group dev --extra plugins python scripts/unittest_gate.py --output-dir artifacts/unittest-gate
# [host] discovered=52 tests_run=52 passed=52 ... exit_code=0
# [plugin] discovered=93 tests_run=93 passed=93 ... exit_code=0
# [review-context] discovered=86 tests_run=86 passed=86 ... exit_code=0
# [total] discovered=756 tests_run=756 passed=756 failures=0 errors=0 skipped=0 ... exit_code=0
# overall_exit_code=0
```

环境 B（模块级，Windows 11 + Python 3.14.6 + uv 0.13.10）：

```text
.venv\Scripts\python.exe -m compileall -q src tests
# COMPILE_EXIT=0

.venv\Scripts\python.exe -m unittest discover -s tests -p test_host_response_lifecycle.py -v
# Ran 79 tests ... OK

.venv\Scripts\python.exe -m unittest tests.test_host tests.test_host_obligation tests.test_host_response_lifecycle -v
# Ran 172 tests ... OK
```

宿主 Windows 全量 gate 的已知环境限制：既有 `test_importer.PathSafetyTests` 三个 symlink 用例需要 `SeCreateSymbolicLinkPrivilege`，在无该特权的宿主上会报 `WinError 1314`；该限制与本次变更无关，权威全量结果取环境 A。

## 证据映射

| 文件 | 内容 |
|---|---|
| `test_host_response_lifecycle.log` | 79/79 生命周期测试原始输出 |
| `host-regression.log` | host + obligation + lifecycle 172/172 |
| `compileall.log` | compileall 输出与退出码 |
| `unittest-gate/summary.json` | 本地 Ubuntu 26.04 全量 gate 汇总 |
| `unittest-gate/total.log` | 全量 756 项测试原始输出 |
| `unittest-gate/{host,plugin,review-context}.{json,log}` | 各分范围 gate 原始输出 |

## 非声明

- AC-011-01～04、AC-011-05 系统组合、AC-011-06 与真实 OpenAMSM/Provider/Owner E2E 均仍 `BLOCKED`/`NOT_RUN`。
- 未调用 OpenAMSM、Provider、Compiler 或真实网络；本地 channel/clock 为计数型测试替身。
- Delivery `DELIVERED` 不表示业务 Goal 成功；Owner outcome 未被伪造。
- SR-011 整项保持 `DRAFT`；PR #182 不合并，等待独立评审与授权。
