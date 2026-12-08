# 真实 5GC 集成与 Owner 执行证据（SR-007 / #197）

> 文档版本：1.0.0
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：不声明真实 E2E（Create → Modify → Release）通过；不覆盖 Provider/Owner 正式互操作 AC 验收；不替代 SR-007 整体验收

本文归档在真实（非 Mock）OpenAMSM 5GC 环境中执行 CA-SL 1.6.0 Host 集成时获得的
实测结果。目的不是宣称 E2E 通过，而是把**每一层已真实通过的证据**与**尚未打通的确切
阻塞点**分开记录，避免把 Mock / Fixture 结果误当作真实互操作结论。

证据层级按本文定义划分（Unit / Mock E2E / 真实 NF 运行 / 直连 Owner / N11 / PFCP /
Host E2E）：

| 层级 | 本轮状态 |
|---|---|
| Unit Test | PASS（1087/1087） |
| Mock E2E（正向 + 负向矩阵） | PASS |
| Provider artifact 消费（真实生成物） | PASS |
| **真实 5GC 运行** | **PASS**（11/11 NF） |
| **真实 Owner `SC.CREATE_SM_CONTEXT` / `SC.RELEASE_SM_CONTEXT`（直接 Owner HTTP，非 Host E2E）** | **PASS（Owner 层，HTTP 200）** |
| **真实 Provider → Owner 读取** | **PASS**（字段三方一致） |
| **真实 N11 SM Context 创建（本轮归档运行集）** | **PARTIAL**（HTTP 201 + Location；建立未完成、会话被拆除） |
| **真实 PFCP 会话短暂建立（UPF 侧，本轮归档运行集）** | **PARTIAL**（`UE F-SEID` 非零后随即 `[Removed]`；用户面未存活） |
| 真实 Modify（QoS GBR/MBR，编排/OES 路径） | **BLOCKED** |
| 标准 N11 Create → UE QoS Modify → UE-requested Release（pinned accepted identity，协议级） | **PASS**（见下方 2026-12-08 更新） |
| 完整 Create → Modify → Release（含 Host E2E） | **PARTIAL（不宣称 PASS）** |

> **2026-12-08 更新**：在 pinned accepted identity（OpenAMSM build
> `93fcace589c40fc589bdcca947ab2a9108220dd96a05bf5e74379a7a88f9212b`，patches
> 0001、0006-0021）上，**标准 N11 路径**的 Create → UE QoS Modify →
> UE-requested Release 已在**协议级** PASS（env-5gc-sim#95，run
> `m1-post94-20261208-01`）。本文其余各节归档的是更早运行集在本环境的实测记录，
> 因此 N11/PFCP 分层仍按 PARTIAL 记录。协议级 PASS **不等于** Host E2E：Host E2E
> 仍未达成，编排/OES 路径的 Modify 仍 BLOCKED，网络侧 Release 仍 NOT_RUN。详见
> `phase-report.md` §5.1。

## 1. 环境构成

- OpenAMSM 2.8.0（`upstream/openamsm`，`tree_sha256 =
  7dfe5a3db4d4bc920bfaa7b844b80336698f90f6c7086b060b93afa4c8556c8d`，与仓库锁一致）
- WSL2 Ubuntu 26.04 / x86_64，内核 SCTP 模块已加载
- MongoDB 6.0（容器），`open5gs` 库
- 11 个 NF 全部运行：nrf / scp / ausf / udm / udr / pcf / nssf / bsf / amf / smf / upf
- SMF SBI `10.30.20.4:7777`，UPF PFCP `10.30.20.7:8805`
- 签约 UE：`imsi-999700000000001`，切片 `sst=1 sd=000001`，DNN `internet`

运行方式（关键：必须从包含 `tools/nw-agent/plans` 的相对路径根目录启动，见 §3.9）：

```bash
cd /tmp/openamsm-run   # 该目录下有 tools/nw-agent/plans
sudo bash <install>/scripts/runtime.sh start
```

## 2. 真实 Owner 执行证据

### 2.1 MAS 编排接口

Owner 真实端点：

- 服务名 `nsmf-mas-orchestration`，API `v1`，仅 `POST`
- 路由 `/nsmf-mas-orchestration/v1/invoke`、`/nsmf-mas-orchestration/v1/sm-context-update-sync`
- 鉴权 header `x-openamsm-orch-token`
- 传输为 **h2c**（HTTP/1.1 会被拒绝，`curl` 直接访问返回 000）

请求契约（源码 `mas-orchestration-sbi.c:471+`）：

```json
{
  "sessionRef": "imsi-...:1",
  "stepId": "s3",
  "mas": "SC",
  "op": "CREATE_SM_CONTEXT",
  "idempotencyKey": "<uuid>",
  "inputs": { "...": "..." }
}
```

`op` 使用 **SMF 内部 catalog 名**（`op_names[]`），不是 Owner Callable 名。

### 2.2 Owner `SC.CREATE_SM_CONTEXT`（Owner 层 PASS；非 Host E2E、非 PDU 会话建立）

```http
POST /nsmf-mas-orchestration/v1/invoke
HTTP/1.1 200
{"mas":"SC","op":"CREATE_SM_CONTEXT","stepId":"s3","status":"OK",
 "outputs":{"lifecycle":"OPERATIONAL","session_keys":"sess-1","sm_context_ref":"4"}}
```

重复执行会递增 `sm_context_ref`（1→2→3→…），证明是真实状态变更而非缓存。

### 2.3 Owner `SC.RELEASE_SM_CONTEXT`（Owner 层 PASS；非 Host E2E）

```http
HTTP/1.1 200
{"mas":"SC","op":"RELEASE_SM_CONTEXT","stepId":"r-sc","status":"OK",
 "outputs":{"lifecycle":"RELEASING","user_plane_ready":"0","sm_context_ref":"4"}}
```

### 2.4 负例（fail-closed）

伪造 `mas=ZZ` / `op=NOT_AN_OPERATION`：

```http
HTTP/1.1 400
{"title":"Bad Request","status":400,"detail":"mas/op mismatch","cause":"E_VALIDATE"}
```

## 3. 真实 PDU Session Establishment（N11）证据

### 3.1 成功响应

```http
POST /nsmf-pdusession/v1/sm-contexts
HTTP/1.1 201 Created
Location: http://10.30.20.4:7777/nsmf-pdusession/v1/sm-contexts/2
```

### 3.2 真实 PFCP 用户面建立

```
[upf] INFO: [Added] Number of UPF-Sessions is now 1
[gtp] INFO: gtp_connect() [10.30.20.4]:2152
[upf] INFO: UE F-SEID[UP:0xeca CP:0xac0] APN[internet] PDN-Type[3] IPv4[10.45.0.2]
```

### 3.3 Provider 读取真实会话（跨组件一致性）

通过 Provider 二进制（`ca-client-tools`，本机构建）读取同一会话：

```json
{"data":{"type":"session","status":"AVAILABLE",
 "key":{"pduSessionId":1,"supi":"imsi-999700000000001"},
 "context":{"amfRef":"6","dnn":"internet","lifecycle":"OPERATIONAL",
            "sd":"000000","uecmRegistered":true}}}
```

三项交叉一致：Owner 响应 `sm_context_ref=6` ↔ Provider `amfRef=6`；
`lifecycle=OPERATIONAL` 一致；`supi` 一致。

`policy` / `up-node` 返回 `UNAVAILABLE` 是正确的（本次只跑了 SC 步骤），
Provider 如实反映缺失状态而非编造。

### 3.4 N1 NAS 消息字节级构造（逐 IE 走查）

下行/上行 NAS 5GSM PDU Session Establishment Request：

```
2e 01 01 c1                      EPD=0x2e PSI=1 PTI=1 MT=0xc1
91                              PDU session type  (O TV 1: type:4=0x9 | value:3=1 → IPv4)
51                              SSC mode          (O TV 1: type:4=0x5 | value:3=1 → mode 1)
39 09 08"internet"              DNN               (O TLV)
22 03 01 00 00 01               S-NSSAI           (O TLV: sst=1, sd=000001)
```

要点：**PDU session type 与 SSC mode 是 `O TV 1`（单字节位域），不是 TLV**。
按 TLV 编码会让后续 IE 全部错位，SMF 解码时报 `pkbuf_pull size:8707`。

### 3.5 建立流程中各步骤的真实响应

通过编排端点逐步驱动 OES `establish/pdu-internet-v3.json`（14 步）时可真实通过：

```
SC.CREATE_SM_CONTEXT   HTTP 200  sm_context_ref=4
SC.REGISTER_UECM       HTTP 200  uecm_registered=1
UPS.DECIDE_ANCHOR      HTTP 200  up_anchor=1
```

## 4. OES 编排工作流已真实执行

修复 plan library 路径后（§5.9），SMF 日志确认：

```
[smf] INFO: [OES] plan_source=local workflow_id=wf-certified-pdu-est-v3 dsl_version=oes-dsl/1.3
```

即**认证 PDU 建立工作流真实加载并运行**（此前为 `plan file missing` → FATAL）。

## 5. 集成过程中发现并修复的真实缺陷（10 项）

| # | 缺陷 | 根因 | 修复方式 |
|---|---|---|---|
| 1 | 上游树哈希不匹配 | `.gitattributes` 声明 `upstream/openamsm/** -text`；归档本身混合 LF/CRLF，**禁止归一化** | 用 `git archive` 从索引取字节 |
| 2 | 构建失败 1/4541 | 新版 GCC 的 `-Werror=logical-op` | 构建标志 `-Wno-error=logical-op`（上游字节不变） |
| 3 | SCTP 不可用 | 内核模块未加载 | `modprobe sctp` |
| 4 | UDR 无签约 | MongoDB `subscribers` 为空 | 写入标准测试 UE（含 K/OPc、ARP、QoS） |
| 5 | `cannot parse HTTP sbi_message` | N11 资源名错误 | 用 `sm-contexts`（复数，`OGS_SBI_RESOURCE_NAME_SM_CONTEXTS`） |
| 6 | `No N1 SM Content` | multipart 用了 `Content-Disposition` | SMF 解析器只接受 `Content-Type` / **`Content-ID`** |
| 7 | NAS 解码 `size:8707` | DNN IE 多了一个填充字节 | 纯 label 编码（`<len><label>`） |
| 8 | `SSCMode is not allowed` | SSC mode / PDU session type 误用 TLV | 改为 `O TV 1` 单字节位域 |
| 9 | `[OES] plan file missing`（84 次） | `runtime.py` 用 `Popen` 未设 `cwd`，SMF 继承调用者目录，plan 是相对路径 | 从含 `tools/nw-agent/plans` 的根目录启动 |
| 10 | `Cannot find S_NSSAI[SST:1 SD:0xffffff]` | N1 的 S-NSSAI 只编了 SST，SMF 用 SD=未指定 去 UDR 查询 | S-NSSAI 编入 `sd=000001` |

每一项都定位到具体源码行或配置项，非猜测。

## 6. 尚未打通的确切阻塞

### 6.1 现象

N11 建立返回 201 且 UPF 侧 PFCP 会话建立后，随即被拆除：

```
[upf] INFO: [Added] Number of UPF-Sessions is now 1
[upf] INFO: UE F-SEID[UP:0xeca ...]
[upf] INFO: [Removed] Number of UPF-sessions is now 0
[smf] ERROR: EPC Session Released by Error Indication (gsm-sm.c:1562)
```

因此 `upn_session_established()` 不满足（`sess->upf_n4_seid == 0`），
后续 `UPN.MODIFY_UP_SESSION` 返回 `E_VALIDATE`。

补充一个更直接的观测（Provider 侧，同一时刻）：

```json
{"type":"up-node","status":"UNAVAILABLE","context":{}}
```

即用户面在 SMF 的状态里确实不存在，不是"存在但读不到"。

### 6.2 根因：建立流程 park 后 frame 无法被完成（状态级实测）

完整 PDU Session Establishment 需要 3GPP 的 N1N2 往返：

1. SMF → AMF：`Namf_Communication_N1N2MessageTransfer`（N2 SM = PDU Session
   Resource Setup Request）
2. gNB → AMF：N2 Setup Response（携带 gNB 侧 N3 F-TEID）
3. AMF → SMF：`Nsmf_PDUSession_UpdateSMContext`（回传该 F-TEID）
4. SMF 做 PFCP Mod → 用户面 ACTIVE → 会话提交

在此基础上，本节把根因**收紧到状态层面**。实测（同一次干净环境、同一条会话）：

```
[A] N11 ESTABLISH              -> HTTP 201   smContextRef=1         会话已创建
[B] 紧随其后 SIGNAL_UE_AN      -> HTTP 502  {"cause":"E_SOUTHBOUND"}
[C] Provider READ up-node      -> status:"UNAVAILABLE", context:{}  用户面不存在
```

`E_SOUTHBOUND` 不是"网络不可达"。它是错误码映射的产物
（`mas/common/mas-orchestration-sbi.c:244-253`）：

```c
case SMF_MAS_E_PFCP:
case SMF_MAS_E_MAS:
    return "E_SOUTHBOUND";     /* 同一个字符串，两种内部原因 */
```

实际命中点是 `mas/ssm/ssm_ran.c:205`：

```c
if (smf_mas_frame_outstanding(sess))
    return SMF_MAS_E_MAS;      /* ← 本场景命中的就是这条 */
```

即：**N11 建立已 park 一个等待 AMF 回送 N1N2 的 frame；只要该 frame 未完成，
任何后续编排操作都会被拦下**，会话无法推进，用户面被回滚。

**2026-12-08 源码复核修正**：park 之后的 completion **不是缺失的**——hook 存在
（`n4-handler.c:260-272` 的 `smf_mas_on_southbound`，经 `gsm-sm.c:703-736` 的
`SMF_EVT_N4_MESSAGE` 可达，Frame 完成/超时在 `mas-frame.c:146-159`、`:217-220`）。
问题在于它**不是 total**：`n4-handler.c:191-192`、`:245-248`、`:250-253` 会提前
return 并跳过 completion，且没有 `SMF_EVT_N4_TIMER` 超时兜底（`pfcp-path.c:266-313`
→ `pfcp-sm.c:455-462` → `gsm-sm.c:855-857`；唯一 `smf_mas_frame_expire` 调用点是
PCF SBI 超时 `smf-sm.c:1506-1513`）。因此"没有 completion callback"的旧说法不成立，
完整修正见 `phase-report.md` §5。

### 6.2.1 `sm-context-update-sync` 不是 completion 机制（I-ACT 同步契约）

编排服务端另有 `sm-context-update-sync` 路由（`handle_update_sync`，
`mas-orchestration-sbi.c:631-683`，空壳实现位于 `:674-681`）。实测：

```
[B] POST /nsmf-mas-orchestration/v1/sm-context-update-sync   -> HTTP 200 {"upCnxState":"ACTIVATED"}
[C] 再试 UPN.CREATE_UP_SESSION                               -> HTTP 502 E_SOUTHBOUND（frame 仍在）
```

它是 **I-ACT 的同步契约端点**（源码中即
`/* I-ACT: sync ACTIVATING response without Namf park. */ (void)sess;`），按设计
**禁止 Namf send、禁止 park/complete Invoke 帧**。正确实现应校验 ACTIVATING
payload、必要时返回 4xx，而**不能**用它回收丢失的 PFCP 响应。因此"实现
update-sync 来补 Frame"不是合法修复方向。

结论：**当前代码没有任何"纯编排"路径能让建立流程结束**。根因是 EST completion
不 total 且无 N4 超时兜底（§6.2 补充），而不是"update-sync 没实现"。修复选项：
真实/受控 Namf 对端回送 `N1N2MessageTransferResponse` 与后续 `UpdateSMContext`
（含 gNB N3 F-TEID），或修改上游。

旁证（仅限该轮 AMF 方向）：AMF 侧日志显示 SMF 已关联 `namf-comm` 服务
（`NFService associated`），但该轮未观测到 `N1N2MessageTransfer` 请求——原因是
s10 已被之前 park 的 frame 拦下（`smf_mas_frame_outstanding`），并非"南向请求
整体不发"。P0 的已修正结论见 §6.2 与 `phase-report.md` §5：PFCP 请求确实发出，
缺的是 total 的异步完成通路。

### 6.2.2 OES 工作流实际停在哪一步，缺什么（最精确的证据）

`pdu-internet-v3.json` 的 14 步，日志显示工作流**执行到 s10 后停止**：

```
[OES] plan_source=local workflow_id=wf-certified-pdu-est-v3 dsl_version=oes-dsl/1.3
[OES] output_missing step=s10 key=an_tunnel_teid
[OES] output_missing step=s10 key=an_tunnel_ip
[OES] output_missing step=s10 key=an_tunnel
（无任何 s11 / MODIFY_UP_SESSION 日志）
```

**s10 = `SIGNAL_UE_AN`**（14 步中第 11 步）。它之后的三步**从未执行**：

| 索引 | step | op |
|---|---|---|
| 11 | s11 | `MODIFY_UP_SESSION`（用 RAN F-TEID 做 PFCP Mod） |
| 12 | s13 | `EMIT_EVENTS` |
| 13 | s14 | `COMPENSATE_RELEASE` |

缺失的三个键及其唯一来源：

| 键 | 含义 | 来源 |
|---|---|---|
| `an_tunnel_ip` | RAN 侧 N3 隧道 IP | gNB 的 N2 Setup Response |
| `an_tunnel_teid` | RAN 侧 N3 TEID | 同上 |
| `an_tunnel` | 上述两者的组合结构 | 同上 |

注意 `output_missing` 本身只是 **warning，不阻断**（`oes/runtime.c:1232-1237`），
阻断来自 s10 返回 PENDING 后 frame 保持 outstanding（§6.2）。

这条因果链把此前所有现象串成一个根因：

```
s10 拿不到 an_tunnel_*（需 AMF 回送 RAN F-TEID）
  → OES 停在 s10，frame outstanding
  → s11 MODIFY_UP_SESSION 不执行 → 用户面未激活
  → up-node UNAVAILABLE、upf_n4_seid == 0
  → 后续编排调用被 frame_outstanding 拦下（E_MAS，对外显示 E_SOUTHBOUND）
  → PFCP deletion 时 owns_release_teardown()==false → EPC 误拆
  → QoS Modify 无合法目标
```

这一点给出了 patches 方案的**具体最小改动目标**（仅文档记录，本 PR 不改上游）：

1. 让 EST 完成变为 total：在 `n4-handler` 的提前返回处（`:191-192`、`:245-248`、
   `:250-253`）与成功尾部统一调用受 frame 保护的
   `mas_create_up_session_complete()`
2. 在 `smf_gsm_state_initial` 增加 `SMF_EVT_N4_TIMER` 处理，超时使 frame 过期
3. 可选 fail-fast：`upnode.c:439-447` 处若 `sess->pfcp.pdr_list` 为空直接失败
4. 标准 stream-bound N11 路径保持不动

注意：让验收脚本扮演 AMF 回送 N2（即 `agent_relay.py` 类临时 Relay）只能用于
**诊断**定位完成通路，**不得**计入验收证据、**不得**据此宣称 P0 关闭或 E2E 打通；
SR-007 Goal 明确禁止用临时 Relay 绕过异步完成缺陷。正确改法的效果已在
env-5gc-sim#95 的 pinned accepted identity 上以标准 N11 路径验证（协议级，非
Host E2E）。


### 6.3 已排除的假设

- **不是**上行 N1 的 IEI 编码缺陷：请求侧 builder 的 `presencemask` 与可选 IE
  编码正确；但**下行** N1 的 PDU session type IE 存在独立的 IEI 赋值缺陷
  （见 §6.4 与 `upstream-defect-n1-iei.md`）。
- **不是** N11 请求格式问题：201 Created 已证明被正确接受。
- **不是** 订阅数据问题：sm-data 查询已通过（SD 对齐后）。
- **不是**"换个 AMF 地址"能解决：该轮 AMF 未收到 N1N2 请求，是因为 s10 被既有
  outstanding frame 拦下；根因是异步完成通路不 total（§6.2），不是"请求从未发出"。
- **不是**"再调一次编排端点"能解决：`sm-context-update-sync` 是 I-ACT 同步契约
  端点、按设计不得完成 Frame（§6.2.1）。
- **不是** OES plan library 加载问题：`[OES] plan_source=local
  workflow_id=wf-certified-pdu-est-v3` 已确认真实加载并运行（§4）。

### 6.4 一条已确认的上游缺陷（不是"语义瑕疵"）

`src/smf/gsm-build.c:137` 把 `ssc_mode` 写进 *Selected PDU session type* 的
IE Type 半字节（该字段必须是 IEI `0x9`）。`ogs_nas_5gs_encode_pdu_session_type`
（`lib/nas/5gs/ies.c:5449`）按 `memcpy` 原样输出，**不会**覆盖 IEI，因此下行 N1
的 PDU session type IE 变成非法 IEI，SMF 随后解码自己的下行 N1 失败
（`[nas] ERROR: Unknown type(...)`）并触发 Error Indication 拆除会话。
详见 `upstream-defect-n1-iei.md`；候选补丁 `0024-pdu-session-type-iei.patch`
在实验室副本中验证修复（未合入上游、未合入产品）。

## 7. 复现方式

```bash
# 0. 依赖前提（合并前应先落地）：h2 当前未在 pyproject.toml / uv.lock 声明
#    uv add --dev h2   # 然后 uv lock
# 1. 准备环境（见上文 §1）
# 2. 真实 Owner Create / Release（直接 Owner HTTP，非 Host E2E）
uv run --no-sync --locked --group dev --extra plugins \
    python scripts/real5gc/real_lifecycle.py \
    --smf 10.30.20.4 --token change-me --git-head e013c0c9 \
    --out docs/验收与实施/证据/real-5gc-integration/real-lifecycle-evidence.json

# 3. 真实 PDU Session Establishment（N11 + N1 NAS）
uv run --no-sync --locked --group dev --extra plugins \
    python scripts/real5gc/n11_pdu_establish.py

# 4. 逐步驱动 OES establish plan
uv run --no-sync --locked --group dev --extra plugins \
    python scripts/real5gc/oes_plan_drive.py \
    --out docs/验收与实施/证据/real-5gc-integration/oes-plan-drive-evidence.json

# 5. 建立后尝试 QoS Modify
uv run --no-sync --locked --group dev --extra plugins \
    python scripts/real5gc/n11_upn_modify.py \
    --out docs/验收与实施/证据/real-5gc-integration/n11-upn-modify-evidence.json
```

脚本依赖标准库 + `h2` + `PyYAML`；`h2` 当前**未**在仓库依赖中声明。它们只使用
3GPP 标准 N11 / OpenAMSM 本地 `Nsmf_MASOrchestration` 接口，**未新建第二套
Runtime、未修改 OpenAMSM 上游**；其输出是直连证据/诊断，**不是 Host E2E**。
`minimal_lifecycle.py`、`skip_s10_lifecycle.py`、`agent_relay.py` 为诊断脚本，
其中 `agent_relay.py` 是 **DIAGNOSTIC ONLY**，禁止作为验收证据。

## 8. 结论

- CA-SL 1.6.0 Host 侧门禁（Unit / Mock E2E / Provider artifact 消费）在仓库内
  PASS；在真实 5GC 上取得 PASS 的是**直连 Owner / N11 / PFCP** 的分层证据，
  不是 Host 执行路径的 E2E 证据
- 真实 Owner 的 Create / Release、真实会话读取、真实 N11 建立、真实 PFCP 建立
  均已有实测证据（作用域见上表）
- **2026-12-08 更新**：在 pinned accepted identity 上，标准 N11 路径的
  Create → UE QoS Modify → UE-requested Release 已**协议级 PASS**
  （env-5gc-sim#95，run `m1-post94-20261208-01`）；但这是协议级 5GC 证据，
  **不是 Host E2E**。编排/OES 路径的 Modify 仍 **BLOCKED**，网络侧 Release 仍
  **NOT_RUN**（env-openamsm#10），Host E2E 仍未达成
- 编排路径阻塞点已收紧到 EST completion **不 total**（§6.2 补充）：completion
  hook 存在（`n4-handler.c:260-272`）但 `n4-handler.c:191-192`、`:245-248`、
  `:250-253` 会跳过它，且无 `SMF_EVT_N4_TIMER` 超时兜底；
  `sm-context-update-sync` 是 I-ACT 同步契约端点（§6.2.1），**不是**完成机制
- 因此**打通编排/OES 路径只剩三条路，均需明确授权**：
  1. 让 EST completion 变为 total（上游修改：早退出处 + 成功尾部统一
     `mas_create_up_session_complete()`，增加 `SMF_EVT_N4_TIMER`，可选空 PDR
     fail-fast），或提供真实/受控 Namf 对端回送 `N1N2MessageTransferResponse`
     与含 gNB N3 F-TEID 的 `UpdateSMContext`
  2. 修改上游（走 `env-openamsm` 既有的 patches 机制，已验证不改上游树哈希）
     让建立流程可被编排路径推进
  3. 引入完整 UE/gNB 模拟（如 UERANSIM）
- **临时 Relay（`agent_relay.py`）只是诊断**：它伪造 N1N2 应答与 RAN F-TEID，
  **不得**计入验收证据、不得据此宣称异步完成缺陷已修复或 P0 关闭
- 本文**不宣称真实 E2E 通过**，SR-007 保持 DRAFT
