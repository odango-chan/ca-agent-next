# SR-011 Host response/delivery 生命周期模块证据

> 文档版本：0.1.5
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：不声明 AC-011-05 系统组合或真实 OpenAMSM/Provider/Owner E2E；详见文末「非声明」。

- 任务：Issue [#149](https://github.com/odango-chan/ca-agent-next/issues/149) 的 Host response obligation 增量（Request → Skill Result → Response → Delivery）。
- 性质：**Host 模块前置证据**。不证明 AC-011-05 系统组合、真实 OpenAMSM/Provider/Owner E2E 或 SR-011 整项 PASS。
- 设计依据：F05 v0.4.24 §9、§11、§11.1；SR-011 v0.3.16 §5.2。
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
| 权威内容不可变 | Response body 记录时深拷贝、headers 只读；投递/重放边界与公开 API 返回值均为独立副本，adapter 或调用方篡改不影响 Host 权威内容 |
| 公开快照隔离 | `record_skill_result()` 返回值及 `get()`/`wait_for_response()`/`abort()` 的 RequestRecord.response 均独立深拷贝 |
| 锁边界 | 调用 `ResponseObligationRegistry` 或读取注入 clock 时不持有生命周期锁；channel callback 不得调用 accept/replay/shutdown/stats；允许按状态约束重入 get/deliver/abort |
| clock 故障 | deliver/fail 的异常路径收敛请求并撤销 ACTIVE 义务；abort clock 故障使用 wall-clock fallback，仍完成 ABORTED 与 revoke；shutdown 也保证撤销 |
| Replay × shutdown | replay 在锁内与 `_closed` 检查原子登记 in-flight；shutdown 关闭新入口并等待已登记 replay 收敛，返回后无迟到 replay dispatch；同步 channel delivery 必须有界 |
| 重放 | 只允许对 DELIVERED 发起；新三元、原义务不变、不重新执行 Skill；重放失败不改变原投递 |
| 模型边界 | ModelProposal 携带 Host 身份或声明 Host 完成时 `MODEL_PROPOSAL_INVALID`；Host 身份检查与 JSON 校验在同一次遍历完成，hostile/有状态 Mapping 无法在两次遍历间隐藏身份；生命周期不接受 ModelProposal 作为 Skill Result |
| 单一权威 | 不新增第二套 Response Router/三元表；统计直接来自唯一 registry |

## 最新双平台验证（受测代码 Head `ca335bf7a442cf34d73656730d1e7fedf6f7c2d8`）

GitHub Actions [Run 46602221295](https://github.com/odango-chan/ca-agent-next/actions/runs/46602221295) 对同一受测 Head 执行 Linux / Windows 全量门禁：

| 范围 | Ubuntu latest / Python 3.12.16 | Windows latest / Python 3.14.6 |
|---|---:|---:|
| Host | 52/52 PASS | 52/52 PASS |
| Plugin | 93/93 PASS | 93/93 PASS |
| Review Context | 86/86 PASS | 86/86 PASS |
| 全量测试 | **771/771 PASS** | **771/771 PASS** |

- `test_host_response_lifecycle.py`：82/82 PASS
- `test_host` + `test_host_obligation` + 生命周期测试：175/175 PASS
- `compileall`：PASS；Go Echo Plugin build：PASS
- Review Context [Run 46602221301](https://github.com/odango-chan/ca-agent-next/actions/runs/46602221301)、Python Toolchain Bootstrap [Run 46602221103](https://github.com/odango-chan/ca-agent-next/actions/runs/46602221103)、Python Toolchain Policy [Run 46602217313](https://github.com/odango-chan/ca-agent-next/actions/runs/46602217313)、Trusted SHA provenance [Run 46602217145](https://github.com/odango-chan/ca-agent-next/actions/runs/46602217145)：均 SUCCESS。

上述 CI artifact 是当前权威双平台证据；仓库内既有 `unittest-gate/*`、`test_host_response_lifecycle.log`、`host-regression.log` 与 `compileall.log` 是此前 `c8756014` 快照的历史原始记录，不冒充 `ca335bf` 的日志。最新原始运行输出保留在 Run 46602221295 的 Ubuntu / Windows artifacts 中。

## 证据映射

| 文件 | 内容 |
|---|---|
| `test_host_response_lifecycle.log` | 历史快照 `c8756014` 的 79/79 生命周期测试原始输出 |
| `host-regression.log` | 历史快照 `c8756014` 的 host + obligation + lifecycle 172/172 |
| `compileall.log` | 历史快照 `c8756014` 的 compileall 输出与退出码 |
| `unittest-gate/summary.json` | 历史快照 `c8756014` 的全量 gate 汇总 |
| `unittest-gate/total.log` | 历史快照 `c8756014` 的全量测试原始输出 |
| `unittest-gate/{host,plugin,review-context}.{json,log}` | 历史快照 `c8756014` 各分范围 gate 原始输出 |
| [GitHub Actions Run 46602221295](https://github.com/odango-chan/ca-agent-next/actions/runs/46602221295) | 当前受测 Head `ca335bf` 的 Ubuntu/Windows 771/771 全量 gate 与原始 artifacts |

## 非声明

- AC-011-01～04、AC-011-05 系统组合、AC-011-06 与真实 OpenAMSM/Provider/Owner E2E 均仍 `BLOCKED`/`NOT_RUN`。
- 未调用 OpenAMSM、Provider、Compiler 或真实网络；本地 channel/clock 为计数型测试替身。
- Delivery `DELIVERED` 不表示业务 Goal 成功；Owner outcome 未被伪造。
- SR-011 整项保持 `DRAFT`；PR #182 的 Host 模块增量不代表 AC-011-05 系统组合或真实 OpenAMSM/Provider/Owner E2E 通过。
