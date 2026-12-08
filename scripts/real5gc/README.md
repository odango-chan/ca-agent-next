# 真实 5GC 集成驱动脚本

这些脚本用于在**真实**（非 Mock）OpenAMSM 5GC 上驱动 CA-SL 1.6.0 Host 集成，
并归档实测证据。它们只使用 3GPP 标准 N11 `Nsmf_PDUSession` 接口，以及 OpenAMSM
本地扩展的 `Nsmf_MASOrchestration`（**非** 3GPP 标准服务），传输为 h2c。
这些脚本**不经过** CA Agent Next Host/Runtime，其输出是直连 Owner/N11 的诊断或
Owner 层证据，**不是 Host E2E 证据**。

**它们不是 Runtime，也不属于产品路径**：是验收/诊断工具，用于把"真实环境跑到哪
一层"变成可复现、可核查的事实。产品侧的确定性执行链在
`src/ca_agent_next/runtime/`（ProcedureRunner / ActionBoundary / MutationGateway）。

## 前提

真实 5GC 已按 `docs/验收与实施/证据/real-5gc-integration/README.md` §1 启动，
且：

- SMF SBI 可达（默认 `10.30.20.4:7777`）
- MAS 编排已启用（`smf.yaml` 的 `mas.orchestration.enabled: true`）
- 已配置签约 UE（`imsi-999700000000001`，`sst=1 sd=000001`，DNN `internet`）
- 需要 `h2`（当前**未**在 `pyproject.toml` / `uv.lock` 声明，合并前应加入 dev
  依赖并重建 lock）与 `PyYAML`（dev 组）

`real_lifecycle.py` 支持 `--smf/--port/--token/--supi/--psi/--out` 覆盖；其余脚本
是实验室固定参数诊断脚本（默认 `10.30.20.4:7777` 等），不得作为产品配置来源；
`agent_relay.py` 为 **DIAGNOSTIC ONLY**，其结果不得作为验收证据。

## 脚本

| 脚本 | 作用 | 期望结果 |
|---|---|---|
| `real_lifecycle.py` | 经 MAS 编排端点执行 Create → Modify → Release | Create/Release HTTP 200；Modify 需要存活用户面 |
| `n11_pdu_establish.py` | 构造标准 N1 NAS 5GSM PDU Session Establishment Request，经 N11 建立会话 | HTTP 201 + `Location` |
| `oes_plan_drive.py` | 按 OES `establish` plan 逐步驱动 catalog op | 前若干步 HTTP 200 |
| `n11_upn_modify.py` | N11 建立后再经编排尝试 `UPN.CREATE_UP_SESSION` / QoS Modify | 取决于 AMF 侧是否参与 |
| `minimal_lifecycle.py` | 第 39 轮 P0 最小路径诊断（s3→s4→s5→s8） | 诊断：s8 挂起；仅用于定位完成通路缺口 |
| `skip_s10_lifecycle.py` | 跳过 s10 的 QoS Modify 尝试 | 诊断：验证"跳过 s10 能否拿到 QoS"假设，非生命周期证据 |
| `oes_agent_step_drive.py` | agent_step 模式逐步驱动 OES | 诊断：需旁路 AMF，非 E2E 证据 |
| `agent_relay.py` | **DIAGNOSTIC ONLY**：伪造 AMF N1N2 应答 + 假 RAN F-TEID | **禁止作为验收证据**（见下） |

## 关键实现要点（踩过的坑）

这些细节在 README §5 有完整记录，脚本里也注释了，避免后来者重复排查：

1. **资源名是 `sm-contexts`（复数）**，不是 `sm-context`。
2. **multipart 用 `Content-ID`**，SMF 解析器只接受 `Content-Type` / `Content-ID`；
   用 `Content-Disposition` 会得到 `No N1 SM Content`。
3. **PDU session type 与 SSC mode 是 `O TV 1`**（单字节：`type:4 | spare:1 | value:3`），
   **不是 TLV**。按 TLV 编码会让后续 IE 全部错位。
4. **DNN 是纯 label 编码**（`<len><label>`），多一个填充字节会导致
   `pkbuf_pull size:8707`。
5. **S-NSSAI 必须带 `sd`**，否则 UDR 按 `SD=0xffffff` 查询、签约查不到。
6. **`op` 用 SMF 内部 catalog 名**（如 `MODIFY_UP_SESSION`、`RELEASE_SM_CONTEXT`），
   不是 Owner Callable 名。
7. **传输是 h2c**（HTTP/1.1 会被拒），`curl` 直接访问返回 000。

## 诚实边界

这些脚本在本归档环境（未应用候选补丁 0024／0025）能达到的最深一层是：

```
N11 建立 201 → UPF 侧 PFCP 会话建立（F-SEID 非零）→ 无法完成建立：
EST 完成通路不 total（n4-handler 提前返回 / 无 N4 超时兜底）或下行 N1 IEI 缺陷，
会话被拆除
```

因此该归档环境下**真实 Modify（QoS GBR/MBR）不会成功**，脚本会如实报 `E_VALIDATE`。

注意：2026-12-08 在 pinned accepted identity（OpenAMSM build `93fcace5…`，patches
0001、0006-0021）上，**标准 N11 路径**的 Create → UE QoS Modify → UE-requested
Release 已在协议级 PASS（PFCP 50-55，env-5gc-sim#95，run
`m1-post94-20261208-01`）。那是协议级 5GC 证据，**不是 Host E2E**，也不是编排/OES
路径。详见 `docs/验收与实施/证据/real-5gc-integration/README.md` §6 与
`phase-report.md` §5.1。

`agent_relay.py` 是**临时 AMF Relay**：它伪造 N1N2 应答和 RAN F-TEID，用于诊断
SMF 的完成通路，**不得**作为真实 5GC 生命周期证据，**不得**据此宣称异步完成缺陷
已修复；SR-007 Goal 明确禁止用临时 Relay 绕过该缺陷。

不要把这些脚本的输出当作 E2E 通过证据——详见
`docs/验收与实施/证据/real-5gc-integration/README.md` §6。
