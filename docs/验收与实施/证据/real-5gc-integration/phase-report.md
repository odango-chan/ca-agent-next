# CA-Agent-Next 确定性 E2E 实施 —— 阶段汇总报告

> 文档版本：1.0.0
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：不声明真实 E2E 通过；不声明任何 PR 已获合并授权；不替代各 PR 的独立评审

本报告汇总结算，严格区分各层证据，不以任何 Mock/fixture 结果冒充真实互操作或 E2E PASS。

---

## 1. 仓库 / Base / Head

仓库：`odango-chan/ca-agent-next`

Base：所有 PR 均以 `main@05319caf36e14f24c170d7a5c960777824f56e1f` 为 base，
**无任何功能分支作 base**。

| PR | Head | 内容 | Draft | Mergeable | CI |
|---|---|---|---|---|---|
| [#203](https://github.com/odango-chan/ca-agent-next/pull/203) | `5d67a047` | F04 确定性执行功能级详细设计（含 §0 Demo 边界、§0.5 三处复评修正） | 是 | MERGEABLE | pass |
| [#204](https://github.com/odango-chan/ca-agent-next/pull/204) | `cee9b7d6` | D1a Compiler `/2` Artifact 结构索引（6 项 P1 fail-open 已修） | 是 | MERGEABLE | pass |
| [#205](https://github.com/odango-chan/ca-agent-next/pull/205) | `8dab3a25` | D1b-1 Assurance Artifact 预检 | 是 | MERGEABLE | pass |
| [#207](https://github.com/odango-chan/ca-agent-next/pull/207) | `c1ace845` | D1b-2 正式 Assurance 导入与消费 + ActionScope 派生 | 是 | MERGEABLE | pass |
| [#208](https://github.com/odango-chan/ca-agent-next/pull/208) | `fefd7db1` | D2 通用确定性 Procedure Runner | 是 | MERGEABLE | pass |
| [#209](https://github.com/odango-chan/ca-agent-next/pull/209) | `88226b60` | D3-1 Invocation Journal + Owner Outcome 协调 | 是 | MERGEABLE | pass |
| [#210](https://github.com/odango-chan/ca-agent-next/pull/210) | `24c9aeba` | D3-2 Mutation Gateway | 是 | MERGEABLE | pass |
| [#211](https://github.com/odango-chan/ca-agent-next/pull/211) | `05927926` | D3-3 Reconcile Decision（Production Hardening） | 是 | MERGEABLE | pass |
| [#212](https://github.com/odango-chan/ca-agent-next/pull/212) | `b7409194` | Owner 契约 + durable journal（部分 Production Hardening） | 是 | MERGEABLE | pass |
| [#217](https://github.com/odango-chan/ca-agent-next/pull/217) | `2297af86` | #214 执行闭环 + Demo 组合根 | 是 | MERGEABLE | pass |
| [#218](https://github.com/odango-chan/ca-agent-next/pull/218) | `e013c0c9` | 真实 5GC 集成证据 + 驱动脚本 + 候选补丁 + P0 完成通路修正 | 是 | MERGEABLE | pass |

本表 Head 为各 PR 的**评审基线**（非合并快照）；#218 评审基线为 `e013c0c9`，之后
另有证据修正提交，最新 head 以 PR 页面为准。#218 的评审基线由
`2297af86..e013c0c9` 的 12 个 commit 组成，仅新增
`docs/…/real-5gc-integration/` 与 `scripts/real5gc/` 共 20 个文件，未改动 #217 的
41 个实现/测试文件。

**全部 11 条 PR：Draft、未合并、未发布、未打 tag。**

---

## 2. 实际修改文件及设计对应关系

| 模块 | 文件 | 对应设计 |
|---|---|---|
| Compiler `/2` 索引 | `skills/_compiler2_artifact.py` | F04 §5.1、SR-004 AC-004-03/04 |
| Assurance 预检 | `skills/_assurance_preflight.py` | F04 §5.1、SR-004 AC-004-05 |
| Assurance 验证 | `skills/_assurance.py` | F04 §5.2、SR-004 AC-004-05 |
| Catalog 驻留 | `skills/catalog.py` | F04 §5.2（不可变 generation、失败批次不部分激活） |
| Resolver typed when | `skills/resolver.py` | F04 §5.2、SR-006 |
| ActionBoundary 扩展 | `runtime/action.py` | F04 §5.4、SR-007 |
| Procedure Runner | `runtime/procedure.py` | F04 §5.3、SR-007、#216 |
| Invocation Journal | `runtime/invocation_journal.py` | F04 §5.5、#209 |
| Mutation Gateway | `runtime/mutation_gateway.py` | F04 §5.4/§5.5、#210 |
| Reconcile | `runtime/reconcile.py` | F04 §5.5、#211 |
| Durable journal | `runtime/durable_journal.py` | #212（Production Hardening） |
| Owner 契约 | `runtime/owner_contract.py` | Owner MAS 1.6.0 契约 |
| Provider bindings | `runtime/provider_bindings.py` | SR-010、#214 |
| Owner invocation | `runtime/owner_invocation.py` | #214 |
| Demo 组合根 | `runtime/demo_composition.py` | #214、F04 §0.1 |
| 真实 5GC 驱动 | `scripts/real5gc/*.py` | 验收工具（非产品 Runtime） |

---

## 3. 测试与执行日志

| 检查 | 结果 |
|---|---|
| Linux 全量门禁（Python 3.12/3.14） | **1087 / 1087 passed**，0 fail / 0 error / **0 skip** |
| Windows 全量门禁（Python 3.14.6） | **pass**（CI `windows-latest`，各 PR 均绿） |
| 11 个 PR 合并顺序模拟后门禁 | **1087 / 1087 passed**（第 30 轮实证，独立 worktree；未实际合并） |
| Python Toolchain Policy | pass（`uv run --no-sync --locked`） |
| Review Context | pass（`review_scope 校验通过，范围变更=UNCHANGED`） |
| Trusted SR-003 SHA provenance | pass |
| Python Lock Consistency | pass |

合并模拟在独立 worktree `_wt-merge`（分支 `merge-order-sim`）中完成，
**未推送、未影响任何 PR、未合并到 main**。

---

## 4. 已解决问题

### 4.1 复评发现（共 0 P0 / 已闭环）

| PR | 发现 | 处理 |
|---|---|---|
| #203 | 3 项 P1（Procedure 形态、ActionBoundary 扩展、预算计数点） | 已修（新增 §0.5） |
| #204 | 6 项 P1 fail-open（未读 contextBindings/scripts/evidenceGuarantees、OAS3 缺失、G.4 未校验、异常泄漏、when 跨字段、Schema ref） | 全部修复 + 反例测试 |
| #205 | 2 项 P1（纯名字配对、只捕一种异常） | 已修 |
| #208 | 已派发 mutation 在 UNKNOWN 后重试、observations 跨 stage 不可达 | 已修 |
| #209 | `effect="READ"` 可达 COMMITTED、resultDigest 不可达 | 已修 |
| #210 | 网关伪造自己的 ActionScope（授权绕过） | 已修 |
| #214/#217 | mutation 成功路径无条件报 UNKNOWN → 任何含 MUTATION 的 Procedure 永不完成 | 已修（引入 OwnerEvidenceSource 端口） |
| #217 | 装配期未校验 Procedure 与 ActionScope 一致 | 已修 |
| #217 | `required:false` Host 字段被当作必需 | 已修 |

### 4.2 真实 5GC 集成中发现并修复的缺陷（10 项 + 1 补丁）

上游树哈希全程保持 `7dfe5a3db4d4bc920bfaa7b844b80336698f90f6c7086b060b93afa4c8556c8d`。

| # | 缺陷 | 修复方式 |
|---|---|---|
| 1 | 上游树哈希不匹配 | `git archive` 取字节（`.gitattributes` 声明 `-text`） |
| 2 | GCC `-Werror=logical-op` 构建失败 | 构建标志 `-Wno-error=logical-op` |
| 3 | SCTP 未加载 | `modprobe sctp` |
| 4 | UDR 无签约 | 写入标准测试 UE（含 K/OPc、切片 SD） |
| 5 | N11 资源名错误 | `sm-contexts`（复数） |
| 6 | multipart `No N1 SM Content` | 用 `Content-ID`，不用 `Content-Disposition` |
| 7 | NAS 解码 `size:8707` | DNN 纯 label 编码 |
| 8 | `SSCMode is not allowed` | SSC mode / PDU session type 是 `O TV 1` 位域，非 TLV |
| 9 | OES plan library 84 次 missing | 从含 `tools/nw-agent/plans` 的根目录启动（`Popen` 未设 cwd） |
| 10 | `S_NSSAI SD:0xffffff` | N1 S-NSSAI 需带 SD |
| 11 | **agent_step 无 `session_type` → IAM abort** | **候选补丁 0025**（见 §6） |

---

## 5. 剩余 P0 / P1

### P0（阻塞真实 E2E）

**上游异步协议缺少可用的完成通路：PFCP 请求会发出，但 EST 完成通路不 total。**

第 39 轮的最小路径实验（`s3 → s4 → s5 → s8`，跳过会挂起的 `s3r` 与需要 PCF 的
`s6`）给出了决定性证据：

```
s3  SC.CREATE_SM_CONTEXT   HTTP 200
s4  UPS.DECIDE_ANCHOR      HTTP 200
s5  IAM.ALLOCATE_ADDRESS   HTTP 200     ← 补丁 0025 消除了 abort
s8  UPN.CREATE_UP_SESSION  HTTP None    ← 挂起

[upf] INFO: [Added] Number of UPF-Sessions is now 1
```

**UPF 真的创建了 PFCP 会话**，说明南向请求确实发出并被处理。随后会话被回收，
后续 `MODIFY_UP_SESSION` / `RELEASE_SM_CONTEXT` 返回
`404 SESSION_ASSOC_NOT_FOUND`。

精确根因（源码复核，2026-12-08；行号已按当前 upstream 快照校正）：

`s8` 的 PFCP 发起位置在 `mas/upn/upnode.c:439-447`：`mas_upnode_apply_establish()`
在该路径上发起 PFCP，随后 `smf_mas_park_invoke()`（`mas-frame.c:136`）登记 Frame
并返回 `E_PENDING`。

**此前"没有 completion callback / 没有 completion hook"的说法是错的。** 完成钩子
存在，且是异步完成通路的一部分：

- `mas/n4-handler.c:260-272` 的 `smf_mas_on_southbound` 就是 completion hook
- 它由 `mas/gsm-sm.c:703-736` 的 `SMF_EVT_N4_MESSAGE` 分支可达
- Frame 的完成/超时处理在 `mas/common/mas-frame.c:146-159` 与 `:217-220`

**但这个 completion 不是 total（不覆盖所有出口）**，parked frame 仍可能永不完成：

- `mas/n4-handler.c:191-192`：UPF cause != accepted 时提前 return，跳过 completion
- `:245-248`：created-PDR 失败时提前 return
- `:250-253`：**"No UP F-TEID" 时提前 return** —— 这是 Round 39 最可能的实际出口
- 没有 `SMF_EVT_N4_TIMER` 分支（`mas/pfcp/pfcp-path.c:266-313` →
  `pfcp-sm.c:455-462` → `gsm-sm.c:855-857`），唯一的 `smf_mas_frame_expire`
  调用点是 PCF SBI 超时（`smf-sm.c:1506-1513`），PFCP 方向没有超时兜底

Round 39 最小路径跳过了 `s6`（policy/PCF），建立请求因此没有 PDR/FAR/QER；UPF
回包没有 UP F-TEID，`n4-handler.c:250-253` 提前 return，parked frame 永不完成。
这与实测的 `[Added] Number of UPF-Sessions is now 1` + 无 completion 完全吻合。

关于 `sm-context-update-sync`：它是 **I-ACT 同步契约端点**
（`mas-orchestration-sbi.c:631-683`，空壳实现位于 `:674-681`），按设计**禁止
Namf send、禁止 park/complete Invoke 帧**。因此它**不是**合法的 completion
机制：正确的 I-ACT 应校验 ACTIVATING payload 并可能返回 4xx，而不是回收丢失的
PFCP 响应。

完整链路（修正后）：

```
orchestration invoke
  → s8 CREATE_UP_SESSION
      → mas_upnode_apply_establish() 发起 PFCP（upnode.c:439-447）
      → PFCP Session Establishment Request → UPF 真实创建会话        ✅
      → smf_mas_park_invoke() 登记 Frame，返回 E_PENDING
  → UPF 回包到达 → n4-handler 尝试 smf_mas_on_southbound            △
      → 若命中 :191-192 / :245-248 / :250-253 提前 return → 跳过 completion
      → 无 SMF_EVT_N4_TIMER 超时兜底 → frame 永不完成                 ✗
  → Frame 永远 outstanding → 会话回收
  → MODIFY / RELEASE → 404
```

**修正后的结论：** 不是"南向不发请求"，也不是"完全没有 completion callback"，
而是 **EST 的完成通路不 total**：部分 UPF 回包路径绕过 completion hook，且没有
N4 超时兜底。

最小修复方向（仅文档记录，本 PR 不改 upstream；标准 stream-bound N11 路径保持不动）：

1. 让 EST 完成变为 total：在 `n4-handler` 的提前返回处（`:191-192`、`:245-248`、
   `:250-253`）与成功尾部统一调用受 frame 保护的
   `mas_create_up_session_complete()`
2. 在 `smf_gsm_state_initial` 增加 `SMF_EVT_N4_TIMER` 处理，超时使 frame 过期
3. 可选 fail-fast：`upnode.c:439` 处若 `sess->pfcp.pdr_list` 为空直接失败

以上均需修改 `upstream/openamsm` 的 SMF，**超出「不修改 OpenAMSM 上游」的约束**；
标准 stream-bound N11 路径不受影响。

### 5.1 2026-12-08 更新：Stage M1 post-#94 真实 E2E（协议级）

**（1）Stage M1 post-#94 real E2E 已在协议级 PASS。** 证据来源：
[env-5gc-sim#95](https://github.com/odango-chan/env-5gc-sim/pull/95)，
run `m1-post94-20261208-01`，证据目录
`artifacts/acceptance/20261208-post94-real-openamsm-lifecycle/`。链路：
Mock AMF `fb8aa523`（unified Codec，ca-client-tools@`5ba1f490`）→ SCP →
Scheme C NW-Agent → 真实 OpenAMSM SMF/UPF。实测：

- Create：201 + PFCP 50/51
- UE `0xC9` QoS Modify：PFCP 52/53 Update QER，MBR 500/1000、GBR 200/400 kbit，
  `/pdu-info` gbr_ul 200000 / gbr_dl 400000 / mbr_ul 500000 / mbr_dl 1000000
- UE-requested Release：PFCP 54/55，UPF 1→0，SM context removed
- Verdict：`M1_POST94_CREATE_QOS_MODIFY_RELEASE_PASS`；OpenAMSM build identity
  `93fcace589c40fc589bdcca947ab2a9108220dd96a05bf5e74379a7a88f9212b`
  （patches 0001、0006-0021）

**这是协议级 5GC 证据，不是 Host E2E**：没有 CA Agent Next Host/Runtime 参与，
不得据此宣称 Host E2E PASS。

**（2）当前 env-openamsm main 链（patches 0001、0006-0023）在 UE release 上
BLOCKED。** `r1-build` 返回 400 `E_VALIDATE`：patch 0022 要求
`SSM.SIGNAL_UE_AN` build 显式携带 `pti`，而 Scheme C NW-Agent 的 release builder
（patch 0012）不发送它。已上报
[env-openamsm#38](https://github.com/odango-chan/env-openamsm/issues/38)；阻塞
运行证据位于 env-5gc-sim 证据目录 `regression-0022/`。

**（3）网络侧 Release 仍 NOT_RUN**
（[env-openamsm#10](https://github.com/odango-chan/env-openamsm/issues/10)）。

**（4）编排 / OES 路径的 Create/Modify 仍 BLOCKED**：EST completion 不 total
（见 §5 与上文修正），standard stream-bound N11 路径不受影响。

**（5）Host E2E 仍未达成。** 阶段 M1 只证明 5GC 协议级生命周期；CA-SL 1.6.0
Host 执行路径尚未在真实 5GC 上跑通。

顺带纠正 Round 39 的遗留事实：
- completion hook **存在**（`n4-handler.c:260-272`），但**非 total**
  （早退出 `:191-192`、`:245-248`、`:250-253`；无 `SMF_EVT_N4_TIMER`）
- `handle_update_sync` **不是** completion 机制，而是 I-ACT 同步契约端点
- 正确行号：`upnode.c:439-447`、`mas-orchestration-sbi.c:631-683`（空壳 `:674-681`）



### P1（可跟进）

1. #203 的 5 项 P2（CEL 注入端口、`event.type` 向量标注、Journal 落点）——应在对应实施 PR 内连同代码与测试处理
2. 正式发布物缺口：Owner `/2` Interface Package、Host Context、ca-skills 三 MAS Bundle 尚未正式发布 → 正式互操作 AC 保持 BLOCKED / NOT_RUN

---

## 6. 当前阶段（D0–D5）

| 阶段 | 内容 | 状态 |
|---|---|---|
| **D0** | 现状核对、PR 收敛 | **完成**（11 条 PR，全部 Draft + CI 绿 + 合并顺序模拟已验证（未合并）） |
| **D1a** | Compiler `/2` Artifact 结构索引 | **完成**（#204） |
| **D1b-1** | Assurance Artifact 预检 | **完成**（#205） |
| **D1b-2** | 正式 Assurance 导入与消费、ActionScope 派生 | **完成**（#207） |
| **D2** | 通用确定性 Procedure Runner（四阶段、无业务硬编码） | **完成**（#208 + #216） |
| **D3** | Journal / Gateway / Reconcile / Owner 契约 / 执行闭环 | **完成**（#209–#217；#211/#212 属 Production Hardening） |
| **D4** | Provider 私有 typed MAS binding 接入 | **部分完成**（22 binding sidecar 已生成；正式发布 BLOCKED） |
| **D5** | 真实 Create → Modify(QoS) → Release | **协议级 PASS（标准 N11，pinned identity）/ Host E2E 未达成**（见 §5.1、§7） |

---

## 7. 实际 E2E 状态

| 层级 | 状态 | 证据 |
|---|---|---|
| Unit Test | **PASS** | 1087/1087，0 skip |
| Mock E2E（正向 + 负向矩阵） | **PASS** | 4 派发 / 3 Journal / `goal-pass`；12 项 Owner evidence 负例 |
| Provider artifact 消费（真实 sidecar） | **PASS** | 真实生成物，sha256 钉定 |
| **真实 5GC 运行** | **PASS** | 11/11 NF |
| **真实 Owner `SC.CREATE_SM_CONTEXT` / `SC.RELEASE_SM_CONTEXT`（直接 Owner HTTP，非 Host E2E）** | **PASS（Owner 层）** | HTTP 200，`sm_context_ref` 递增 |
| **真实 Provider → Owner 读取** | **PASS** | `amfRef`/`lifecycle`/`supi` 三方一致 |
| **标准 N11 Create（pinned accepted identity）** | **PASS（协议级）** | 201 + PFCP 50/51；env-5gc-sim#95 run `m1-post94-20261208-01` |
| **标准 N11 UE QoS Modify（pinned accepted identity）** | **PASS（协议级）** | PFCP 52/53 Update QER；MBR 500/1000、GBR 200/400 kbit；`/pdu-info` gbr 200000/400000、mbr 500000/1000000 |
| **标准 N11 UE-requested Release（pinned accepted identity）** | **PASS（协议级）** | PFCP 54/55；UPF 1→0；SM context removed |
| **真实 PFCP 会话（早期归档运行集）** | **PARTIAL** | `UE F-SEID` 非零后随即 `[Removed]`；用户面未存活（见 `README.md` §6） |
| **编排 / OES 路径 Modify** | **BLOCKED** | EST completion 不 total（§5） |
| **网络侧 Release（network-requested）** | **NOT_RUN** | env-openamsm#10 |
| **Host E2E（CA-SL 1.6.0 执行路径）** | **NOT_ACHIEVED** | 阶段 M1 仅协议级 5GC；Host 路径未跑 |
| Provider-Owner 正式互操作 | **BLOCKED** | 正式发布物未发布 |
| **完整 Create → Modify → Release** | **PARTIAL（不宣称 PASS）** | 协议级标准 N11 已 PASS；Host E2E 未达成 |

### 候选补丁 0025（已归档，未合入产品）

修复 `agent_step` 下 `session_type` 缺失导致 `IAM.ALLOCATE_ADDRESS` abort：

- 效果：断言命中 **0** 次，OES establish 10 步均可被调用（s5 从 abort 变为 200；s6/s8/s10 仍 502）
- 上游哈希不变：`7dfe5a3d…`（前后一致）
- **它不能解决 §5 的 P0**，因此不宣称打通 E2E

---

## 8. 下一阶段可直接执行的任务

### 无需授权

1. 按已验证顺序合并 11 条 PR（合并顺序模拟后 1087/1087 通过，冲突方案明确；尚未实际合并）
2. #203 的 5 项 P2，在对应实施 PR 内连同测试一并处理

### 需明确授权

3. **让 EST 完成通路变为 total**（n4-handler 早退出处 + 成功尾部统一 completion；
   增加 `SMF_EVT_N4_TIMER` 超时兜底；可选 `upnode.c:439` 空 PDR fail-fast）——
   打通编排/OES 路径真实 Modify 的唯一正确路径（见 §5、§5.1）
4. **合并这 11 条 PR**（合并顺序模拟已验证 1087/1087 PASS，尚未实际合并）
5. 向 OpenAMSM 上报结构性缺口（`session_type` 投影、EST completion 不 total、
   无 N4 超时兜底）
6. 跟进 env-openamsm#38（release builder 缺 `pti`，patches 0001/0006-0023 链上
   UE release BLOCKED）与 env-openamsm#10（network-requested release NOT_RUN）

---

## 9. 纪律声明

- 未合并任何 PR、未转 Ready、未发布、未打 tag
- 未修改 `upstream/openamsm` 任何字节（哈希 `7dfe5a3d…` 全程不变）
- 未创建第二套 Runtime / ActionBoundary / PluginManager
- 未将 fixture / Mock / CANDIDATE 冒充正式发布物
- 未对未执行的测试写 PASS
