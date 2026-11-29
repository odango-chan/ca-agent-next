# PR #150 Round 2 独立评审

- **Review Round:** 2
- **Repository:** odango-chan/ca-agent-next
- **PR:** #150（OPEN，非 Draft；`mergeStateStatus=CLEAN`，`mergeable=MERGEABLE`）
- **Base SHA:** `432008ce8ca992ce7246407617a2bcafad9930c1`
- **Head SHA:** `0c85ddfd674469e550b504b043c8b12a1698e6a4`（short `0c85ddf`）
- **Round 1:** Head `e16347b1ab02496c554e5d2502ca83fada8ed9d1`，NEEDS_REVISION（0 P0 / 1 P1 / 10 P2），Comment `7257676196`
- **Worktree:** `/private/tmp/ca-pr150-r2`，branch `review/pr150-r2`
- **Reviewer:** DeepSeek Harness 子 Agent（`deepseek-v4.1-flash-1017`，独立全新上下文）
- **Independence:** 本评审未参与设计、实现或整改；除本评审 artifact 外未修改仓库文件，未编辑既有 PR 评论或 body。所有结论由该 worktree 的源码、测试和 `/tmp` 独立探针复核，不沿用作者声明。
- **Scope:** SR-011 v0.3.7 AC-011-05 的 Host 前置模块：`src/ca_agent_next/host.py`、`tests/test_host_obligation.py`；对照 Issue #149、SR-011 AC-011-05、F05 v0.4.19 §9/§11。
- **Out of scope / 边界:** AC-011-05 系统 E2E、AC-011-01～04/06、真实 OpenAMSM/Provider/Owner/Compiler 组合均未运行；本评审只判定 Host 模块前置，不把模块 PASS 上升为系统 AC PASS，也不改变 SR-011 `DRAFT` 状态。

## 1. Snapshot 与独立性核验

| 项目 | 实测 |
|---|---|
| `git rev-parse HEAD` | `0c85ddfd674469e550b504b043c8b12a1698e6a4`（完整 SHA 与指定 Head 一致） |
| 当前分支 | `review/pr150-r2` |
| `git merge-base 432008c HEAD` | `432008ce8ca992ce7246407617a2bcafad9930c1`（Base 是祖先；Base..Head 6 commits） |
| Base..Head 变更文件 | 仅 `src/ca_agent_next/host.py`、`tests/test_host_obligation.py`；`+2079 / -2`（host `+691/-2`，tests `+1388/-0`） |
| Round 1..Head 整改 | `+729/-48`（host `+175/-41`，tests `+554/-7`）；新增 commit `aaf6ca9`、`0c85ddf` |
| 空白错误 | `git diff --check 432008c..HEAD` 无输出，exit 0 |
| 工作树（artifact 前） | `git status --short` 为空 |
| PR body 快照 | 已绑定 `Head 0c85ddf / Base 432008c`、41/41、677/677；Round 1 P2-07 的 SHA 过期问题已关闭（实现段仍有一处“27 项”旧表述，但 Round 1 段明确写 27→41，属措辞不一致） |

## 2. 验证证据

环境：`/Users/xiaotuanzi/ConnectionAgent/ca-agent-next/.venv/bin/python`，Python **3.14.6**（Clang 22.1.3），cwd 为 worktree；`PYTHONPATH=/private/tmp/ca-pr150-r2/src`。

### 2.1 导入路径证明

```text
$ PYTHONPATH=/private/tmp/ca-pr150-r2/src .../python -c "import sys, ca_agent_next.host as h; print(sys.version); print(h.__file__)"
3.14.6 (main, Aug  4 2026, 19:23:56) [Clang 22.1.3 ]
/private/tmp/ca-pr150-r2/src/ca_agent_next/host.py
```

### 2.2 测试与门禁

| 命令 | 结果 |
|---|---|
| `python -m unittest tests.test_host_obligation -v` | **41/41 OK**，Ran 41 tests，0 fail/0 error/0 skip，0.112s |
| `python -m unittest discover -s tests -p 'test_host_obligation.py'` | **41/41 OK**，0 fail/0 error/0 skip，0.108s |
| `python -m unittest tests.test_host tests.test_artifact_channel` | **156/156 OK**（Host 52 + Artifact 104），0 fail/0 error，10.173s |
| `python scripts/unittest_gate.py --output-dir /private/tmp/ca-pr150-r2-gate` | host 52/52、plugin 93/93、review-context 86/86、**total 677/677**；0 fail/0 error/0 skip/0 loader errors；`overall_exit_code=0`，shell exit 0 |
| `python -m compileall -q src tests` | exit 0 |
| `git status --short`（artifact 前） | 空（clean） |

Gate 的 `summary.json`：`python_version=3.14.6`、`exit_code=0`、`generated_at=2026-11-29T15:21:07Z`。gate stderr 出现一行 `TRUSTED_SHA_FAIL_CLOSED: ValueError: MERGE_GROUP_NOT_QUALIFIED`；该行来自 `scripts/verify_sr003_provenance.py:104` 在 `tests/test_trusted_provenance.py` 的 fail-closed 负例中打印，测试本身通过，不改变 gate exit 0。

### 2.3 CI（`gh pr view 150 --json headRefOid,statusCheckRollup`）

Head 读回为 `0c85ddfd674469e550b504b043c8b12a1698e6a4`；全部 check 已结束。另用 `gh api repos/odango-chan/ca-agent-next/commits/0c85ddf.../check-runs` 核验所有 run 的 `head_sha` 均为该 Head：11 个 run 中 9 个 SUCCESS、2 个 SKIPPED（Bootstrap Policy Check，预期），无 failure/pending。包括：

| Check | 结论 |
|---|---|
| Python Toolchain Policy（2 次） | SUCCESS |
| Generate review context（2 次） | SUCCESS |
| Python Lock Consistency（2 次） | SUCCESS |
| Module tests (ubuntu-latest, Python 3.12) | SUCCESS |
| Module tests (windows-latest, Python 3.14.6) | SUCCESS |
| Trusted SR-003 SHA provenance | SUCCESS |
| Bootstrap Policy Check（2 次） | SKIPPED（预期） |

## 3. P1-01 独立闭合核验

**结论：P1-01 CLOSED。** 失败路径不再先结清；只有 waiter 写入正常返回才进入 `SETTLED` 并计数。以下为独立探针（`/tmp/probe_pr150_r2*.py`，未进入仓库）与仓库测试的交叉证据。

| 核验点 | 独立证据 | 结论 |
|---|---|---|
| 成功 waiter 恰好一次 | 20 线程并发同一三元：`{'OK': 1, 'RESPONSE_OBLIGATION_SETTLED': 19}`，`writes=1`，`dispatch_count=1`；仓库 `test_concurrent_duplicate_same_triple_completes_waiter_only_once`（`test_host_obligation.py:961`） | PASS |
| 仅 `deliver` 返回后才 `SETTLED` | 探针 channel 在 `deliver` 内读 `get()` 得 `DELIVERING`；返回后得 `SETTLED`；代码 `host.py:704` 先 claim，`host.py:718-720` 调用，`host.py:729-733` 才迁移并计数 | PASS |
| 失败不递增 `dispatch_count` | raising channel：`dispatch -> ROE DELIVERY_FAILED`，`state=FAILED`，`terminal_reason="delivery failed"`，`delivery_attempts=1`，`writes=0`，`dispatch_count=0` | PASS |
| 失败为稳定错误、不可重试为成功 | 重试返回 `RESPONSE_OBLIGATION_FAILED`，`writes=0`，`dispatch_count=0`；状态快照不变；仓库 `test_failed_delivery_retry_is_rejected_without_second_write`（`:1012`） | PASS |
| 无原始 `RuntimeError` / `TypeError` 逃出 | waiter 分别抛 `TypeError("t")`、`RuntimeError("r")`，均映射为 `ResponseObligationError` 的 `RESPONSE_OBLIGATION_DELIVERY_FAILED`，状态 `FAILED`、计数 0；`test_raising_waiter_marks_failed_not_delivered`（`:983`）断言非 `RuntimeError` 且不泄漏原始消息 | PASS（waiter/dispatch 路径） |
| 异常链与安全性 | `from None` 隐藏适配器原始异常/消息；`channel.deliver` 属性访问失败也在 `try` 内映射 `DELIVERY_FAILED`；仅 `BaseException` 分支标记 `FAILED` 后原样重抛（非 `RuntimeError`/`TypeError`） | PASS |
| 失败后其他义务不受影响 | 仓库 `test_failure_on_one_obligation_does_not_affect_another`（`:1036`）；探针同 registry 健康义务仍可 dispatch | PASS |

对照代码：`create` 先完成身份/adapter/TTL 校验再登记（`host.py:525-590`）；`dispatch` 的 P1 修复位于 `host.py:690-734`。Round 1 P1-01 的“先 `SETTLED/delivered`、锁外 `deliver`、失败不可恢复”已不存在。

## 4. Round 1 P2 整改闭合状态

| Round 1 P2 | 本轮状态 | 证据 / 说明 |
|---|---|---|
| P2-01 close/dispatch TOCTOU | **CLOSED（附带新风险 P2-14）** | `dispatch` 在 `deliver` 全程持锁；`close_channel` 必须等锁；`test_close_waits_for_inflight_delivery_and_reports_not_live`（`:1134`）验证 close 在写入完成后才返回，返回 `(False, 1)`、无 post-close write。代价见 P2-14。 |
| P2-02 reentrant clock 双重结清 | **PARTIAL** | dispatch 路径在 `_now_locked()` 后重检 ACTIVE（`host.py:691-693`），`test_reentrant_clock_cannot_double_deliver`（`:1062`）通过，外层 `SETTLED`、内层仅 1 次写入。但 **create 路径** 与 **generation 重检** 仍可被重入时钟绕过：P2-11/P2-12。 |
| P2-03 hostile `str` 子类 | **CLOSED** | `_obligation_identity` 使用 `type(value) is not str`（`host.py:303`）；dispatch/read views/create 的 `UnhashableStr`/`HashRaisesStr`/`EqLiesStr` 均 `IDENTITY_INVALID`，无 `TypeError`；`test_str_subclasses_are_rejected_without_type_errors`（`:1180`）、`test_hostile_ids_are_rejected_by_read_views`（`:1234`）。 |
| P2-04 adapter 属性异常 | **CLOSED** | `create` 的 `getattr` 包 `except Exception` → `CHANNEL_INVALID`（`host.py:496-500`）；dispatch 的 `channel.deliver` 获取在 `try` 内 → `DELIVERY_FAILED`；`test_raising_deliver_property_fails_closed_at_create`（`:1255`）、`test_dispatch_time_adapter_property_failure_is_stable`（`:1273`）。非 callable 在 create 被稳定拒绝。 |
| P2-05 过期 dispatch 改写状态 | **CLOSED** | 到期只抛 `EXPIRED`，不改写 `state/terminal_reason`（`host.py:694-698`）；`test_expired_obligation_rejects_without_mutating_state`（`:690`）断言前后快照相等，显式 `expire()` 才迁移；独立探针同结果。 |
| P2-06 liveness/cleanup | **PARTIAL** | 终态（settled/failed/revoked/expired）不再是 live，`test_terminal_or_closed_obligations_are_not_live_channels`（`:1295`）通过。但“ACTIVE 但已过 TTL、尚未 sweep”的 channel 仍报 live，见 P2-13；终态/关闭记录仍无清理，见 P2-16。 |
| P2-07 PR body 快照过期 | **CLOSED** | body 已写 `Head 0c85ddf / Base 432008c`、41/41、677/677；Round 1 链接保留。仅实现段“27 项”旧措辞与后文 27→41 不一致，属文档措辞，不是证据缺陷。 |
| P2-08 测试覆盖缺口 | **PARTIAL** | 27→41 项，新增 raising waiter、失败重试、close/dispatch、reentrant clock/waiter、hostile IDs、adapter 属性、lazy expiry、liveness、duplicate identity、role collapse。未覆盖本轮发现的 create 重入、generation 重入、lazy-expired liveness、hostile TTL 子类，见 P2-11～P2-15。 |
| P2-09 同一 identity 多 ACTIVE | **PARTIAL（普通路径 CLOSED）** | `_active_identities` 在 create/dispatch/revoke/expire 正确登记/释放（`host.py:534-538`、`:586`、`:629`、`:645`、`:733`）；`test_duplicate_active_identity_is_rejected_and_replaceable`（`:1329`）覆盖普通并发。create 在取时钟前检查、时钟后可重入登记，见 P2-11。 |
| P2-10 三元 ID 塌缩 | **CLOSED** | `len({delivery, obligation, channel_id}) != 3` 拒绝同一义务内角色相同（`host.py:563-566`）；`test_collapsed_identity_roles_are_rejected`（`:1366`）覆盖四种塌缩。跨义务 namespace 交叉仍可构造，但三张表按 namespace 查找、不会让错误三元通过 dispatch，故不作为缺陷。 |

## 5. Findings

### P0

无。

### P1

无。P1-01 已闭合（见 §3）。

### P2（均为非阻断，建议合入后/接线前跟进）

#### P2-11 重入时钟可在 `create` 绕过 active identity 唯一性

- **位置：** `src/ca_agent_next/host.py:534-538`（检查 `_active_identities`）→ `host.py:567`（`_now_locked()` 调用注入 clock）→ `host.py:582-586`（登记，未重检 identity）。
- **复现（独立探针）：** 注入 `ReentrantClock`，其首次 `__call__` 重入 `registry.create` 同一 `(run, generation, event, ingress, request)`、不同 channel：
  ```text
  inner create OK: ca743941... ACTIVE
  outer create OK: 49c9d850... ACTIVE
  obligations: 2 active: 2
  inner dispatch: OK; inner writes: 1
  outer dispatch: OK; outer writes: 1
  ```
  两个 ACTIVE 义务均可各自 dispatch；`_active_identities[key]` 最终只指向 outer，inner 成为 identity 表不可见的“孤儿”active 义务，可在 outer 结清后继续保留，甚至重复该序列累积多个。
- **影响：** 违反本模块 `create` docstring 明示的“同一 identity 至多一个 ACTIVE”（`host.py:481-482`）与本轮 P2-09 的修复目标；一个 ingress 可产生两个可派发 waiter，`OBLIGATION_ALREADY_ACTIVE` 被绕过。普通多线程 create 因锁串行化不受影响；触发需要 Host 注入的 clock 回调主动重入 create，生产默认 `time.time` 不会。
- **建议：** 在 `host.py:567` 取时钟后、登记前重检 `identity_key`、generation 与 channel 绑定；或把时钟取值移到 `with self._lock` 之前并用 created 状态占位（claim）阻止重入；补 reentrant-create 回归。
- **阻断性：** 非阻断。属对抗性注入 clock 的重入边界，非默认/生产路径；但 Host 接线前应修，避免权威表唯一性在自定义 clock 下失效。

#### P2-12 重入时钟/waiter 可在校验与投递之间推进 generation，旧 generation 仍被标 `delivered`

- **位置：** `host.py:690-693` 只在 `_now_locked()` 后重检 ACTIVE，未重检 `record.generation` 对 `_current_generation`；`host.py:729-733` 直接 `SETTLED`。
- **复现（独立探针）：**
  ```text
  # dispatch 的 clock 回调 advance_generation("r", 2)
  dispatch after reentrant advance: OK
  old obligation state: SETTLED current gen: 2 writes: 1 count: 1
  late dispatch of old: RESPONSE_OBLIGATION_STALE_SM_CONTEXT

  # dispatch 的 clock 回调 create(generation=2) 成功
  dispatch gen1 while creating gen2: OK
  gen1 state: SETTLED current: 2 writesA: 1
  ```
- **影响：** F05 §11 明确“不得把旧 Run/旧 generation 标成 delivered”。虽然 dispatch 开始时 generation 仍 current，但 Host 在重入回调中已推进/创建新 generation，返回时旧 generation 已被记为 delivered 并获得 receipt；之后同一旧三元再 dispatch 才返回 `STALE_SM_CONTEXT`。语义上旧上下文获得了成功响应。
- **建议：** 在 `deliver` 返回后、置 `SETTLED` 前再次核对 `record.generation` 与 `_current_generation`（以及 identity/channel 未变）；若已 stale，进入失败/拒绝路径而不是 delivered。补“clock/waiter 重入 advance_generation”回归。
- **阻断性：** 非阻断。与 P2-11 同属注入回调重入；普通线程被锁串行化，生产 clock 不重入。建议与 P2-11 同批加固。

#### P2-13 lazy-expired 义务仍被报告为 live，且过期 identity 在 sweep 前阻止替换

- **位置：** `host.py:738-745` 的 `_channel_live_locked` 只检查 `state is ACTIVE`，不看 `now >= expires_at`；`host.py:635` 的 `expire()` 在取锁前采样时钟。
- **复现（独立探针）：**
  ```text
  channel_live before expire: True
  stats liveChannels: 1
  dispatch: RESPONSE_OBLIGATION_EXPIRED
  state after dispatch: ACTIVE
  replacement while lazily expired: RESPONSE_OBLIGATION_ALREADY_ACTIVE
  ```
- **影响：** `channel_live` docstring 写“仍可派发的 ACTIVE 义务”（`host.py:434`），但对已过 TTL、尚未 `expire()` 的义务返回 `True`；`stats()["liveChannels"]` 同样虚高。dispatch 本身仍 fail-closed（`EXPIRED`），所以不是错误派发；但 Host 若用 `channel_live` 做路由/清理决策会得到过期信号。另 `expire()` 的 `now` 在拿锁前采样，若等待一把被慢 `deliver` 持有的锁，sweep 可能用旧时间漏掉等待期间到期的义务。
- **建议：** liveness 同时检查 TTL（在锁内以受控时钟取值）；或将“live”明确限定为 `state ACTIVE` 且调用方必须先 `expire()`，并更新 docstring/测试。`expire()` 的时钟采样移入锁内或明确文档化“sweep 基于调用时快照”。补“ACTIVE past TTL before sweep”测试。
- **阻断性：** 非阻断。只影响只读视图/替换时机，dispatch 不误放行。

#### P2-14 `dispatch` 在持有 registry `RLock` 期间调用任意 `channel.deliver`，形成 head-of-line/死锁风险

- **位置：** `host.py:672` 获取 `with self._lock`，`host.py:718-720` 在锁内调用 `deliver`。
- **复现（独立探针）：** adapter 的 `deliver` 等待另一个线程调用 `close_channel`；close 线程拿不到 registry 锁：
  ```text
  after 0.5s: close_returned=False dispatch_done=False
  dispatch: DELIVERY_FAILED; close_wait: 1.01; writes: 0; state: FAILED
  # 另一探针：deliver 阻塞 5s，期间 get() 阻塞 5.0s 后才因 adapter 超时释放
  get blocked: 5.0
  ```
  第一个探针中 adapter 自带 1s 超时才打破循环；若 adapter 无超时，close 与 dispatch 会永久互等。仓库 `test_close_waits_for_inflight_delivery...`（`:1134`）也明确断言 close 在投递期间不能返回。
- **影响：** P2-01 的串行化以“锁内调用外部适配器”为代价：适配器慢/阻塞会阻塞所有 `get/stats/close_channel/revoke/expire/create/dispatch`；若适配器等待另一个线程调用这些 API（例如关闭/取消路径），形成死锁。当前模块未接生产主路径，适配器写本地 waiter 通常是快操作，故不阻断本模块；但 Host 接线必须定义“deliver 不得阻塞/不得回调 registry”的契约，或改为 claim + 条件变量/完成回调，使 close 能取消在途投递而不持锁等外部调用。
- **建议：** 在 `ResponseChannel` 文档和 Host 集成契约中明确非阻塞/不可重入；补“blocking adapter + close timeout”负例与超时行为；长期考虑锁外投递 + `DELIVERING` claim + 完成回调。
- **阻断性：** 非阻断（需适配器契约约束）；但属于本轮新引入的锁设计风险，接线前应明确。

#### P2-15 hostile/极限 `ttl_seconds` 与 `default_ttl_seconds` 数值仍可让原始异常逃出

- **位置：** `host.py:317-327`：`_obligation_ttl` 先 `math.isfinite(value)` 与 `value <= 0`，最后才 `float(value)`；`create` 的 `ttl_seconds` 校验与 `__init__` 的 `default_ttl_seconds` 校验都不在 `_now_locked` 的异常收敛内。
- **复现（独立探针）：**
  ```python
  class EvilFloat(float):
      def __le__(self, other): raise RuntimeError("evil le")
  registry.create(..., ttl_seconds=EvilFloat(5.0))
  ```
  ```text
  RAW RuntimeError evil le
  ```
  另外，普通超大整数 `10**400` / `-10**400` 在 `math.isfinite(value)` 处直接抛 `OverflowError: int too large to convert to float`；构造器、`create(ttl_seconds=...)`、`expire(now=...)` 均可复现。该异常同样未被映射为 `ResponseObligationError(CONFIGURATION_INVALID)`；`create` 未登记任何状态，但调用方拿到原始异常。`_obligation_now` 也有同类比较/`float` 顺序问题，不过 dispatch 通过 `_now_locked` 的 `try/except Exception` 已收敛。
- **影响：** 违反“稳定错误码/安全消息”边界（与 P2-03/P2-04 同类）；TTL 由 Host 配置提供，正常 JSON/数值不会触发，属对抗性配置对象。默认 TTL/显式 TTL 的 hostile 子类均可触发。
- **建议：** 先 `try: normalized = float(value) except (TypeError, ValueError, Exception)...`，再用 `normalized` 做 `isfinite`/`<=0`；对 `int/float` 子类也统一归一化；补 float/int 子类回归。
- **阻断性：** 非阻断。Host 侧配置输入，非外部 Event 载荷；但建议与稳定错误边界一并修。

#### P2-16 终态/通道记账仍无清理，`close_channel` 任意未知 ID 也会累积

- **位置：** `_obligations`、`_deliveries`、`_channels`、`_closed_channels`、`_bound_channel_objects` 在 settle/revoke/expire/close 后均不删除；`close_channel` 对未知 ID 直接加入 `_closed_channels`（`host.py:610-614`）。
- **复现（代码检查/探针）：** 对 1000 个未知 channel ID 调 `close_channel`，`stats()["channels"]` 仍为 0，但 `_closed_channels` 持续增长；已 settled/revoked/expired 的 obligation 仍保留全部记录与 channel 强引用。`test_terminal_or_closed...` 只断言不再 live，不断言清理。
- **影响：** 长运行 Host 内存/记录无界增长；`liveChannels` 语义虽已修正，但终态记录与关闭集合并未按 F05 §11 的终态清理精神收敛。属于 Round 1 P2-06 的 cleanup 子项残余，非本轮新增正确性失败。
- **建议：** 定义终态保留/清理策略（例如终态后摘除 channel 绑定、过期清理窗口、`close_channel` 对未知 ID 返回 `NOT_FOUND` 而不是登记）；若产品选择保留审计记录，文档化上限/周期清理。
- **阻断性：** 非阻断（Demo 范围、无生产接线）；建议 Host 接线前给出上限。

### 补充观察（不计入 P2 ID，非阻断）

- **写后失败无 `UNKNOWN` 终态：** 若 `deliver` 已写入 waiter 后再抛异常，当前探针得到 `writes=1`、`state=FAILED`、`dispatch_count=0`，重试被 `FAILED` 拒绝。模块 docstring 明确“只有正常返回才算成功”，故行为可辩护；但 F05 §9.5 有 delivered/failed/unknown 三类，模块未提供 UNKNOWN 表达，Host 集成需在适配器/结果层区分“未写”与“写后异常”。不阻断本模块。
- **错误码语义小不一致：** `create` 对非 callable `deliver` 返回 `IDENTITY_INVALID`（`host.py:501-503`），而属性异常返回 `CHANNEL_INVALID`；重复 live `response_channel_id` 返回 `CHANNEL_NOT_LIVE`。均为稳定码，仅分类语义可再统一，不影响安全/正确性。
- **跨 namespace ID 碰撞：** 显式传入的 `delivery_id` 可与另一义务的 `response_obligation_id` 相同；三张表按各自 namespace 查找，错误三元仍无法通过 dispatch，故不作为缺陷。

## 6. 逐要求结论（Issue #149 / AC-011-05 模块）

| # | 要求 | 结论 |
|---|---|---|
| 1 | Host-owned registry；三元 + Run/generation/event/channel/TTL | **PASS**；`test_create_binds_host_owned_identity_and_event_context`（`:251`） |
| 2 | dispatch 前三元校验；缺参/空/错配/跨 Run/请求/代际/已结清/过期/重复/迟到拒绝；dispatch=0、错误流=0、原义务不变 | **PASS**；`test_missing_or_blank...`（`:530`）、`:572`、`:630`、`:670`、`:690`、`:756`、`:782`；失败计数见 §3。 |
| 3 | 合法三元只完成正确 waiter；同义务只结清一次；并发交换失败关闭 | **PASS**；`:441`、`:474`、`:961`、`:930`；独立 20 线程探针 1 OK/19 SETTLED、writes=1。 |
| 4 | 旧 generation 稳定 `STALE_SM_CONTEXT`，不污染新 Run | **PASS（普通路径）**；`:782`、`:807`、`:832`、`:856`；`test_old_generation...` 断言新 Run mutation=0。重入推进 generation 的残留见 P2-12。 |
| 5 | 本地计数型 waiter/channel/clock；不调 OpenAMSM/Provider/Compiler；不伪造 Owner outcome | **PASS**；测试仅本地替身；`test_delivery_receipt_has_no_owner_outcome_surface`（`:513`）；独立探针只用本地类。 |
| 6 | 优先扩展现有 Host/Delivery 模块，不建第二套 Registry | **PASS**；仅新增 Host-owned `ResponseObligationRegistry`，无第二 Plugin Manager/Event Registry/Delivery Registry/IPC；未接生产主路径（明确后续组合任务）。 |
| — | 全 PASS、skip=0、compileall 0、gate 无失败/跳过 | **PASS**；41/41、156/156、677/677、compileall 0。 |
| — | AC-011-05 系统 E2E、真实 OpenAMSM/1.6.0、Owner 组合 | **NOT_RUN / BLOCKED**；本评审不提升为系统 PASS。 |

## 7. Verdict

**APPROVE_FOR_READY（仅 Host 模块前置）**：0 P0 / 0 P1 / 6 P2（P2-11～P2-16）。

- **P1-01 已独立闭合**：成功 waiter 仅一次、`SETTLED` 仅在 `deliver` 返回后、失败进入 `FAILED` 且不递增 `dispatch_count`、重试不能成功、waiter 的 `RuntimeError`/`TypeError` 均映射稳定错误且写入为 0。
- Round 1 的 P2-01/P2-03/P2-04/P2-05/P2-07/P2-10 已关闭；P2-02/P2-06/P2-08/P2-09 为部分闭合，残余统一登记为 P2-11～P2-16，均有可复现证据与明确、局部、非生产默认路径的修复建议，**不构成 READY 阻断**。
- **边界：** 本 APPROVE 只针对 `src/ca_agent_next/host.py` + `tests/test_host_obligation.py` 的模块前置与 gate/CI 证据。**不**授权 AC-011-05 系统 E2E、AC-011-01～04/06、真实 OpenAMSM/Provider/Owner/Compiler 组合，**不**把 SR-011 标为 `VERIFIED`（SR-011 仍 DRAFT；相关 AC 仍 BLOCKED/NOT_RUN）。`Host.handle_event` / `PluginManager.dispatch_delivery` 生产接线仍属后续组合任务。
- 本评审未 merge、未 mark ready、未修改 PR body 或既有评论。

## 8. Follow-ups

1. **P2-11/P2-12（建议接线前修）：** create 取时钟后重检 identity；dispatch 置 `SETTLED` 前重检 generation/current generation；补重入 create/advance 回归。
2. **P2-13：** liveness 纳入 TTL 或明确 sweep 契约；`expire()` 时钟采样移入锁内/文档化。
3. **P2-14：** 明确 `ResponseChannel.deliver` 非阻塞/不可回调 registry 契约；补 blocking adapter + close 超时负例。
4. **P2-15：** TTL/now 数值先 `float()` 归一化并收敛异常（含超大火整数 `OverflowError`），补 float/int 子类与极限值测试。
5. **P2-16：** 定义终态保留/清理策略；`close_channel` 对未知 ID 的行为明确化。
6. 合入后单独登记 Host 生产接线与真实 OpenAMSM E2E 前置/阻塞状态；不得用本模块评审替代系统证据。

## 9. Review comment read-back

- **Comment type:** new top-level PR comment（未编辑既有 comment/body）
- **Comment databaseId:** `7258062180`
- **Comment URL:** https://github.com/odango-chan/ca-agent-next/pull/150#issuecomment-7258062180
- **Comment created_at:** 2026-11-29T15:24:17Z（`updated_at` 相同，未编辑）
- **Artifact commit（本条追加前）:** `95c0829ed05c520f91a24f1e0e5180559df462b0`
- **PR state:** OPEN，非 Draft；本评审未 merge、未 mark ready、未修改 PR body。