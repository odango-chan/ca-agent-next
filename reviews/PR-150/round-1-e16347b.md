# PR #150 Round 1 独立评审

- **Review Round:** 1
- **Repository:** odango-chan/ca-agent-next
- **PR:** #150（OPEN，非 Draft；`mergeStateStatus=CLEAN`，`mergeable=MERGEABLE`）
- **Base SHA:** `432008ce8ca992ce7246407617a2bcafad9930c1`（main after PR #148）
- **Head SHA:** `e16347b1ab02496c554e5d2502ca83fada8ed9d1`
- **Worktree:** `/private/tmp/ca-pr150-r1`，branch `review/pr150-r1`
- **Reviewer:** DeepSeek Harness 子 Agent（`deepseek-v4.1-flash-1017`，独立全新上下文）
- **Independence:** 本评审未参与设计或实现；除本评审 artifact 外未修改仓库文件。所有结论由该 worktree 的源码、测试与独立探针复核，不沿用 PR 作者声明。
- **Scope:** SR-011 AC-011-05 的 Host 前置模块：`src/ca_agent_next/host.py` 净新增约 535 行（diff `+559/-2`）、`tests/test_host_obligation.py` 新增 841 行 27 项测试；对照 Issue #149、SR-011 v0.3.7 AC-011-05、F05 v0.4.19 §9/§11。
- **Out of scope / 边界:** AC-011-05 系统 E2E、AC-011-01～04/06、真实 OpenAMSM/Provider/Owner/Compiler 组合均未运行；本评审只判定 Host 模块前置，不把模块 PASS 上升为系统 AC PASS，也不改变 SR-011 `DRAFT` 状态。

## 1. Snapshot 与独立性核验

| 项目 | 实测 |
|---|---|
| `git rev-parse HEAD` | `e16347b1ab02496c554e5d2502ca83fada8ed9d1`（完整 SHA 与指定 Head 一致） |
| 当前分支 | `review/pr150-r1` |
| `git merge-base 432008c e16347b` | `432008ce8ca992ce7246407617a2bcafad9930c1`（Base 是祖先） |
| Base..Head 变更文件 | 仅 `src/ca_agent_next/host.py`、`tests/test_host_obligation.py`；`+1398 / -2` |
| 代码差异抽查 | `383b935..e16347b` 仅 4 个 docs 文件（合入 main 的文档更新）；Host/测试代码在两次 merge 间未变 |
| 工作树 | 评审前 `git status --short` 为空 |
| 空白错误 | `git diff --check 432008c..e16347b` 无输出，exit 0 |

**独立性说明：** 评审开始时从固定 worktree 读取源码与测试；没有 commit、push 或修改任何代码。独立探针只写入 `/tmp`，不进入仓库。PR body 中 `Head 383b935 / Base 5863eb9` 与实际 Head/Base 不一致，见 P2-07；本评审以实际 `e16347b / 432008c` 为准。

## 2. 验证证据

环境：`/Users/xiaotuanzi/ConnectionAgent/ca-agent-next/.venv/bin/python`，Python **3.14.6**（Clang 22.1.3），cwd 为 worktree；`PYTHONPATH=/private/tmp/ca-pr150-r1/src`。

### 2.1 导入路径证明

```text
$ PYTHONPATH=/private/tmp/ca-pr150-r1/src .../python -c "import ca_agent_next.host as h, sys; print(sys.version); print(h.__file__)"
3.14.6 (main, Aug  4 2026, 19:23:56) [Clang 22.1.3]
/private/tmp/ca-pr150-r1/src/ca_agent_next/host.py
```

### 2.2 测试与门禁

| 命令 | 结果 |
|---|---|
| `python -m unittest discover -s tests -p test_host_obligation.py -v` | **27/27 OK**，Ran 27 tests，0 fail/0 error/0 skip；`test_host_obligation` 全部 7 个测试类通过 |
| `python -m unittest tests.test_host tests.test_artifact_channel -v` | **156/156 OK**（Host 52 + Artifact 104），0 fail/0 error，10.143s |
| `python scripts/unittest_gate.py --output-dir /private/tmp/ca-pr150-r1-gate` | host 52/52、plugin 93/93、review-context 86/86、**total 663/663**；0 fail/0 error/0 skip/0 loader errors；`overall_exit_code=0`，shell exit 0 |
| `python -m compileall -q src tests` | exit 0 |
| `git status --short`（artifact 前） | 空（clean） |

Gate 的 `summary.json`：`python_version=3.14.6`、`exit_code=0`、`generated_at=2026-11-29T14:51:24Z`。gate stderr 出现一行 `TRUSTED_SHA_FAIL_CLOSED: ValueError: MERGE_GROUP_NOT_QUALIFIED`；该行来自 `tests/test_trusted_provenance.py:56` 对 `scripts/verify_sr003_provenance.py` 的 fail-closed 负例断言，测试本身通过，不改变 gate exit 0。

### 2.3 CI（`gh pr view 150 --json headRefOid,statusCheckRollup`）

Head 读回为 `e16347b1ab02496c554e5d2502ca83fada8ed9d1`；全部 check 已结束：

| Check | 结论 |
|---|---|
| Python Toolchain Policy | SUCCESS |
| Generate review context | SUCCESS |
| Module tests (ubuntu-latest, Python 3.12) | SUCCESS |
| Module tests (windows-latest, Python 3.14.6) | SUCCESS |
| Trusted SR-003 SHA provenance | SUCCESS |
| Python Lock Consistency | SUCCESS |
| Bootstrap Policy Check | SKIPPED（预期） |

### 2.4 独立对抗探针（/tmp，不进入仓库）

| 探针 | 结果 |
|---|---|
| `channel.deliver` 抛 `RuntimeError` | `dispatch` 抛原始 `RuntimeError`；obligation 已为 `SETTLED`、`terminal_reason="delivered"`、`dispatch_count=1`；重试返回 `RESPONSE_OBLIGATION_SETTLED`，waiter 写入 0 → **P1-01** |
| channel 在 `deliver` 中阻塞；另一线程 `close_channel` | `close_channel` 先返回 True，随后 `deliver` 仍写入 1 次（`channel_live=False` 之后） → P2-01 |
| 注入时钟在 `dispatch` 内重入同一三元 | 内层与外层各 `deliver` 一次；`writes=2`、`dispatch_count=2`、两条相同 receipt → P2-02 |
| `str` 子类（`__hash__`/`__eq__` 覆盖）冒充错 delivery/channel | 用错误字符串仍然 dispatch 成功并写入正确 channel → P2-03 |
| `str` 子类 `__hash__ = None`（unhashable） | `dict.get` 抛 `TypeError`，而非 `ResponseObligationError` → P2-03 |
| channel 的 `deliver` 是抛异常的 property | `create` 抛原始 `RuntimeError` → P2-04 |
| 同一 ingress 创建两个义务 | 两个都 ACTIVE，两个都可用各自三元 dispatch → P2-09 |
| 显式三元 ID 全部相同 | `create` 接受 `"same"/"same"/"same"`，dispatch 成功 → P2-10 |
| `DeliveryReceipt` 字段赋值 | `FrozenInstanceError`，不可变；未发现 Owner outcome 字段 |
| 无 `response_channel_id` 关键字调用 `dispatch` | 标准 `TypeError`（缺失参数），非稳定错误码；属于 Python 签名行为 |

## 3. 逐要求结论

对照 Issue #149 “必须实现” 1～6、SR-011 AC-011-05 与 F05 §9/§11，结论如下。状态使用 `PASS` / `PARTIAL` / `FAIL`，不把模块结果外推为系统 E2E。

| # | 要求（来源） | 证据 | 结论 |
|---|---|---|---|
| R1 | Host-owned registry；创建时生成/绑定 `responseChannelId`、`responseObligationId`、`deliveryId`（AC-011-05、F05 §9.3/§11） | `host.py:411-521`；`test_host_obligation.py:130-178` 断言 32 位 hex、三者互异、Run/generation/event/ingress/eventType/request 绑定 | **PASS** |
| R2 | 每个 Run/ingress 绑定 Run/generation/Event/channel/TTL | `host.py:464-521`；测试 `created_at=CLOCK_START`、`expires_at=CLOCK_START+TTL`、`channel_live=True`、`current_generation=1` | **PASS** |
| R3 | 状态机至少 active/settled/expired/revoked | `host.py:199-203`；`test_host_obligation.py:567-642` 覆盖 settled/expired/revoked，`:587-617` 覆盖 sweep 只处理 active | **PASS** |
| R4 | 仅精确、live、未过期、未结清三元可 dispatch；正确 waiter 收到且仅一次 | 正向 `test_host_obligation.py:318-349`；重复 `:351-363`；并发重复 `:823-841` | **PASS（主路径）**；但 delivery 写入异常时状态已 settled → **P1-01**，R4 在该失败路径为 **PARTIAL** |
| R5 | 缺参/空/空白 ID 拒绝 | `host.py:275-278`、`591-593`；`test_host_obligation.py:407-430` 覆盖 None/""/"   "/123，断言 dispatch=0、写入=0、原快照不变 | **PASS** |
| R6 | 非空但错 obligation（跨 Run/请求/generation）拒绝 | `host.py:596-612`；`test_host_obligation.py:449-545` 覆盖跨 Run、跨请求、跨 channel；错误流写入 0 | **PASS** |
| R7 | 交换两个并发流的三元拒绝 | `test_host_obligation.py:507-545`（顺序交换全部组合）、`:792-821`（线程并发交换，2 个 MISMATCH，写入 0） | **PASS** |
| R8 | 已结清/已过期/已撤销拒绝，原义务不被误结清 | settled `:351-363`；expired `:567-585`；revoked `:618-634`；关闭 channel `:547-564` | **PASS（主断言）**；expired 路径会把 ACTIVE 改成 EXPIRED，见 P2-05 的“状态不变”表述不一致 |
| R9 | 重复 `deliveryId` 拒绝且不产生新状态 | `host.py:476-480`；`test_host_obligation.py:219-241` 断言第二次 create 失败、原快照不变、`run-b` 无 generation、两 channel 写入 0 | **PASS** |
| R10 | 迟到回调/重复 dispatch 拒绝 | `host.py:613-616`；`test_host_obligation.py:351-363` 断言 SETTLED、`writes=1`、`dispatch_count=1` | **PASS** |
| R11 | 旧 generation 返回稳定 `STALE_SM_CONTEXT`，不污染新 Run | `host.py:601-605`、`:523-536`；`test_host_obligation.py:643-738` 覆盖旧义务、旧 create、旧 advance、旧 obligation 混新 stream；断言新 Run mutation=0、新义务快照不变 | **PASS** |
| R12 | 失败 dispatch 的计数断言：dispatch=0、错误流写入=0、原义务不变、新 mutation=0 | 测试 `:407-564`、`:718-738` 均有写入/计数/快照断言；独立探针复核 | **PASS（已覆盖路径）**；P2-05 为过期终态转换的措辞差异 |
| R13 | 并发与状态锁；同义务只结清一次 | `threading.RLock` `host.py:355`；校验与状态迁移在 `595-652` 单锁临界区；并发测试 `:771-841` | **PASS（线程并发）**；注入时钟重入可双重结清 → P2-02 |
| R14 | 时钟注入与 TTL | `host.py:343-354`、`660-661`；`test_host_obligation.py:293-315` 覆盖坏 default TTL/坏 clock；`:567-585` 覆盖到达 TTL | **PASS（基本）**；重入时钟见 P2-02；极大 TTL/now 溢出未测（低风险） |
| R15 | 关闭 channel/撤销拒绝 | `host.py:538-547`、`:632-636`；`test_host_obligation.py:547-564` 覆盖 close 后 dispatch=CHANNEL_NOT_LIVE、原快照不变 | **PASS（顺序）**；close 与 deliver 并发竞态见 P2-01 |
| R16 | 异常类型稳定（`ResponseObligationError` + 固定码） | `host.py:187-196`；27 项测试均用 `assert_code` 校验 code 与安全消息 | **PARTIAL**：普通路径 PASS；`str` 子类 unhashable → TypeError、channel property → RuntimeError，见 P2-03/P2-04 |
| R17 | 不伪造 Owner outcome；receipt 不含 Owner 结果 | `host.py:217-230`；`test_host_obligation.py:390-404` 检查字段名及 `owner_outcome`/`outcome`/`mutation`；独立探针确认 receipt frozen | **PASS** |
| R18 | 不新增第二 Plugin Manager/Event Registry/Delivery Registry/IPC；不调用 OpenAMSM/Provider/Compiler | 仅新增 Host-owned `ResponseObligationRegistry`；`host.py` 新代码 import 仅 stdlib + contracts/model_client/model_loop；无 IPC/进程/HTTP 调用；测试只用本地计数型 clock/waiter/channel | **PASS**（与插件侧 `PluginManager`/`DeliveryOutcome` 分离；未接线见边界） |
| R19 | 测试使用本地替身、不伪造 Owner outcome；全 PASS、skip=0 | `tests/test_host_obligation.py:38-129` 的 `CountingClock`/`CountingWaiter`/`CountingChannel`；27/27、skip=0；gate 663/663 | **PASS** |
| R20 | Host 生产主路径接线（`Host.handle_event` / `PluginManager.dispatch_delivery`） | 未接线；PR body 明确列为后续组合任务 | **NOT_IN_SCOPE / 未完成（明确声明）**；不据此判 P1，但不能把模块 PASS 当系统 enforcement |
| R21 | AC-011-05 系统 E2E、AC-011-01～04/06、真实 OpenAMSM | 未运行；无真实环境/1.6.0 资产/Owner 证据 | **BLOCKED / NOT_RUN**；不得由本评审提升 |

## 4. Findings

### P0

无。

### P1

#### P1-01 `dispatch` 在 waiter 写入前提交 `SETTLED/delivered`，写入异常导致合法义务永久丢失

- **位置：** `src/ca_agent_next/host.py:637-655`（状态迁移在 637-640，`channel.deliver(receipt)` 在 655，锁外且无 `try/except`）。
- **问题：** `dispatch` 先在锁内把 `record.state` 设为 `SETTLED`、写 `settled_at`、写 `terminal_reason="delivered"`、`self._dispatches += 1`，释放锁后才调用 `channel.deliver(receipt)`。若 `deliver` 抛异常（HTTP/2 stream reset、IPC/适配器失败、channel 对象被关闭等），异常原样逃出；此时：
  - waiter 实际写入为 **0**（未“完成正确 waiter”）；
  - Host 权威表却已记录 **delivered**，`dispatch_count` 已增加；
  - 同一三元重试会命中 `SETTLED`（`host.py:613-616`），无法补发；
  - 异常不是 `ResponseObligationError`，调用方拿不到稳定错误码。
- **独立复现：**
  ```text
  BadChan.deliver -> RuntimeError("boom")
  dispatch -> RuntimeError
  state=SETTLED, terminal_reason="delivered", dispatch_count=1
  retry -> ResponseObligationError code=RESPONSE_OBLIGATION_SETTLED
  ```
- **影响：** 违反模块自身 docstring “只完成绑定到该 obligation 的唯一 waiter”（`host.py:337-340`）、F05 §9.5 “Host 记录 delivered / failed / unknown” 的失败语义，以及本轮要求的 settlement atomicity。虽然当前未接线到生产主路径，但这是该权威表核心 dispatch 路径在真实适配器失败时的静默误结清，属于 READY 前必须修的 P1。
- **建议：** 把“授权/占用”和“完成”分开：锁内进入 `SETTLING`（或 claim）状态，`deliver` 成功后才迁移 `SETTLED` 并递增计数；`deliver` 失败迁移 `FAILED`/`UNKNOWN`（至少不能写 `delivered`），保留可诊断的稳定错误码，并按需要允许重试/由 Host 记录 failed；若坚持先 settled，则必须提供 failed 终态与显式补偿，不能静默。补一个 raising-channel 测试，断言写入=0、状态非 delivered、重试语义明确。

### P2

#### P2-01 `close_channel` 与 `dispatch` 的 TOCTOU：close 返回后仍可能写入

- **位置：** `host.py:632-636`（锁内 liveness 检查）→ `host.py:655`（锁外 `deliver`）。
- **复现：** channel 在 `deliver` 中阻塞；另一线程 `close_channel` 返回 `True` 且 `channel_live=False`；释放后 `deliver` 仍写入 1 次。
- **影响：** `close_channel` 的“已关闭”语义不保证不再写入；顺序 close 测试（`test_host_obligation.py:547-564`）无法覆盖。实际 adapter 若自行检查 close 可缓解，但 Host 权威表应先定义“close 后不得再投递”，或将 close 与 deliver 串行化/引入 claim 状态。建议补并发 close/dispatch 负例。

#### P2-02 注入时钟重入可导致同一义务双重结清

- **位置：** `host.py:625` 在 RLock 内调用 `self._clock()`；`host.py:355` 使用 `RLock`，允许同线程重入。
- **复现：** clock 在 `dispatch` 内重入同一三元；内层先结清并 `deliver`，外层未重新检查 state，继续 `deliver` 并再次递增计数，结果 `writes=2`、`dispatch_count=2`。
- **影响：** 违反“同义务只能结清一次/只完成正确 waiter 一次”。生产默认 `time.time` 不会重入，属于对抗性注入问题；但 Host 允许注入任意 callable，建议在 `now` 返回后重新检查 `record.state`/过期，或先进入 claim 状态再取时钟，避免重入双重写。补 reentrant clock 测试。

#### P2-03 标识校验接受 `str` 子类：可绕过三元精确比较，unhashable 子类抛 `TypeError`

- **位置：** `host.py:275-278`（`_obligation_identity` 原样返回 value）、`591-596`（dict 查找）、`606-609`（`!=` 比较）。
- **复现 1：** `class EvilHash(str): __hash__ = None` 作为 `response_obligation_id` → `dict.get` 抛 `TypeError: cannot use 'EvilHash' as a dict key`，不是 `ResponseObligationError`。
- **复现 2：** 覆盖 `__hash__`/`__eq__` 的 `str` 子类冒充错误 `deliveryId`/`responseChannelId`，只要 hash 命中真实 key，`record.delivery_id != delivery` 等比较因反射 `__eq__` 返回 False；独立探针用错误字符串成功 dispatch 并写入正确 channel。
- **影响：** “精确三元”在类型层面可被同进程恶意子类绕过；异常类型边界不完整。注册表是 Host 内部对象、Host 生成 ID 为普通 `str`，因此列 P2；建议 `type(value) is str` 拒绝子类，或先 `str(value)` 归一化并捕获 `TypeError` 映射 `IDENTITY_INVALID`，补 hostile/unhashable 测试。

#### P2-04 channel 适配器/属性访问可抛非稳定异常

- **位置：** `host.py:442`（`getattr(channel, "deliver", None)` 可执行抛异常的 property）、`655`（`channel.deliver` 原样抛）。
- **复现：** `deliver` 为抛 `RuntimeError` 的 property 时，`create` 直接抛原始 `RuntimeError`；`deliver` 抛异常时 `dispatch` 同样原样抛（与 P1-01 相关）。
- **影响：** 违反稳定错误码/安全消息边界；建议把适配器访问/调用异常收敛为 `ResponseObligationError(INTERNAL_ERROR)` 或专用 `DELIVERY_FAILED`，并在 create 阶段拒绝不可调用的适配器。非生产边界，P2。

#### P2-05 过期 dispatch 会改写原义务状态，与“原义务状态不变”的表述不一致

- **位置：** `host.py:625-631`；测试 `tests/test_host_obligation.py:567-585` 明确断言 ACTIVE → EXPIRED、`terminal_reason="ttl expired"`。
- **冲突：** Issue #149 “必须实现”第 2 条与 PR body 表格均写“原义务状态不变”；但到达 TTL 后的 dispatch 拒绝路径会写 `EXPIRED`/`terminal_reason`。若这是有意的 lazy expiry，应把断言/表格改为“不得变成 SETTLED/delivered，允许 EXPIRED 终态”，并补“仅过期状态迁移”的明确测试；否则应先在 `expire()` 中 sweep，dispatch 失败不改状态。属于证据/措辞一致性问题，非核心 AC 失败。

#### P2-06 终态/通道记账无清理，`liveChannels` 与“live”语义漂移

- **位置：** `host.py:356-360`（五张表无删除）、`401-405`（`liveChannels` 只看 `_closed_channels`，不看 obligation 终态）、`538-547`（close 不摘除 channel）、`:470-475`（channel 对象永久绑定，终态后不可复用）。
- **复现：** 义务 settled 后 `channel_live(id)` 仍为 `True`，`stats()["liveChannels"]` 仍为 1；所有 `_deliveries`/`_channels`/`_closed_channels`/`_bound_channel_objects` 永久增长。
- **影响：** 长运行 Host 内存增长；`liveChannels` 不是“当前可派发 waiter 数”；终态后同一 channel 对象无法重绑定。模块测试不受影响，但 F05 §11 的终态生命周期需要后续清理/上限策略。建议在 settle/revoke/expire 时关闭或标记 channel，定义并测试 `liveChannels` 的语义。

#### P2-07 PR body 的固定快照 SHA 已过期

- **位置：** PR #150 body “验证（Head `383b935`，Base `5863eb9`）”。
- **实测：** 当前 Head `e16347b`、Base `432008c`；`383b935..e16347b` 仅 4 个 docs 文件（main 合入），Host/测试代码未变，因此 383b935 的代码测试结论对实际 Head 仍适用；但 body 未把证据绑定到实际 Head/Base，且 CI 在 e16347b 上运行。建议合入前更新 body/证据表到 `e16347b`/`432008c` 并重跑（本评审已重跑）。非阻断。

#### P2-08 测试覆盖缺口（与 P1/P2 整改配套）

- 27 项测试覆盖了 AC 主路径和已声明负例，但没有：`channel.deliver` 抛异常（会直接暴露 P1-01）、close/dispatch 并发竞态（P2-01）、reentrant clock（P2-02）、hostile/unhashable `str` 子类（P2-03）、channel property 异常（P2-04）、终态清理/`liveChannels`（P2-06）、同一 ingress 重复义务（P2-09）、显式三元 ID 相同（P2-10）。
- 建议在修复 P1-01 的同批补回归，避免只靠主路径 27 项作为 READY 依据。

#### P2-09 同一 Run/generation/Event/request 可创建多个 active 义务

- **位置：** `host.py:464-521` 未对 `(run_id, generation, event_id, ingress_id, request_id)` 的 active 唯一性做校验。
- **复现：** 同一 `run / generation=1 / event / ingress`（request 同为 None）创建两个不同 channel 的义务，两个均 ACTIVE；各自三元均能 dispatch，两个 waiter 各收到一次响应。代码未按 `(run_id, generation, event_id, ingress_id, request_id)` 做 active 唯一性校验，因此带相同 request 的组合同样可复现。
- **影响：** 若 Host 误调用两次 create，权威表无法阻止一个 ingress 产生两个有效响应义务；“仅正确 waiter”变得不唯一。当前 Host 未接线，属于调用契约风险；建议拒绝重复 active（或要求先 revoke/supersede），并补测试。

#### P2-10 显式三元 ID 可全部相同，身份角色未隔离

- **位置：** `host.py:451-499` 分别只检查各 namespace 冲突，不检查 `delivery_id`/`response_obligation_id`/`response_channel_id` 三者互异。
- **复现：** `create(..., delivery_id="same", response_obligation_id="same", response_channel_id="same")` 成功，`dispatch("same","same","same")` 成功。
- **影响：** Host 自动生成的 ID 互异（测试 `:130-150` 只验证一次随机样本），但显式覆盖仅供内部集成/测试，角色塌缩会让三元身份语义模糊。建议 create 拒绝三者相等，或至少拒绝与已有 namespace 交叉；低风险 P2。

## 5. Verdict

**NEEDS_REVISION**（0 P0 / **1 P1** / 10 P2）。

- AC-011-05 的 Host 模块**正向主路径与绝大多数已声明负路径 PASS**：三元创建绑定、missing/blank/unknown、跨 Run/请求/generation 非空错配、并发交换、settled/expired/revoked、重复 deliveryId、迟到回调、旧 generation `STALE_SM_CONTEXT`、错误流零写入、原快照断言、Owner outcome 不伪造、无第二 Manager/Registry/IPC、本地替身 27/27、gate 663/663 均成立。
- 但 **P1-01 阻断 READY**：合法三元在 delivery 写入失败时会永久误记为 delivered 且不可重试，违反“完成正确 waiter”和 settlement atomicity。P2-01/P2-02/P2-03 分别暴露 close 竞态、时钟重入双重结清、hostile 子类绕过，应与 P1 同批加固。
- 本结论**不**授权 AC-011-05 系统 E2E、AC-011-01～04/06 或 SR-011 `VERIFIED`；集成 `Host.handle_event` / `PluginManager.dispatch_delivery` 仍是后续组合任务。

## 6. Follow-ups

1. **P1-01（阻断）**：修 dispatch 的 settlement 原子性；增加 failed/unknown 或回滚语义；禁止失败时写 `delivered`/递增 dispatch_count；补 raising-channel 回归；复核异常类型。
2. **P2-01/P2-02**：close 与 deliver 的串行化/claim 状态；时钟取值后重检 state 或先 claim；补并发 close 与 reentrant clock 测试。
3. **P2-03/P2-04**：标识要求 exact `str` 或归一化；捕获 unhashable/属性异常；所有适配器失败收敛为稳定 `ResponseObligationError`；补 hostile 测试。
4. **P2-05/P2-06**：统一“原义务状态不变”的措辞并明确 lazy expiry；清理/上限/`liveChannels` 语义；补终态生命周期测试。
5. **P2-07**：把 PR body 的证据 Head/Base 更新到实际 `e16347b`/`432008c`（或下一次 amend 后的 Head），重跑 gate/CI 后记录。
6. **P2-08/P2-09/P2-10**：补覆盖；拒绝重复 active ingress 义务；拒绝三元 ID 塌缩。
7. 整改后由新的独立轮次复评；模块 PASS 仍不等于系统 AC-011-05。合入后再单独登记组合接线与真实 OpenAMSM E2E 的前置/阻塞状态；SR-011 保持 `DRAFT`，AC-011-01～06 保持 `BLOCKED / NOT_RUN`，不得以本模块评审替代真实 Host/系统证据。

## 7. Review comment read-back

- **Comment type:** new top-level PR comment（未编辑既有 comment/body）
- **Comment databaseId:** `7257676196`
- **Comment URL:** https://github.com/odango-chan/ca-agent-next/pull/150#issuecomment-7257676196
- **Comment created_at:** 2026-11-29T14:55:03Z
- **Artifact commit（本条追加前）:** `1164d0ecef6acf179e13f31257ba959455a5b8ff`
- **PR state:** OPEN，非 Draft；本评审未 merge、未 mark ready、未修改 PR body。
