# 真实 5GC 集成驱动脚本

这些脚本用于在**真实**（非 Mock）OpenAMSM 5GC 上驱动 CA-SL 1.6.0 Host 集成，
并归档实测证据。它们只使用 3GPP 标准接口（N11 `Nsmf_PDUSession` /
`Nsmf_MASOrchestration`）与 h2c 传输。

**它们不是 Runtime，也不属于产品路径**：是验收/诊断工具，用于把"真实环境跑到哪
一层"变成可复现、可核查的事实。产品侧的确定性执行链在
`src/ca_agent_next/runtime/`（ProcedureRunner / ActionBoundary / MutationGateway）。

## 前提

真实 5GC 已按 `docs/验收与实施/证据/real-5gc-integration/README.md` §1 启动，
且：

- SMF SBI 可达（默认 `10.30.20.4:7777`）
- MAS 编排已启用（`smf.yaml` 的 `mas.orchestration.enabled: true`）
- 已配置签约 UE（`imsi-999700000000001`，`sst=1 sd=000001`，DNN `internet`）
- 已安装 `h2` 与 `PyYAML`（仓库既有依赖）

所有脚本都接受参数覆盖默认地址，不会硬编码到产品里。

## 脚本

| 脚本 | 作用 | 期望结果 |
|---|---|---|
| `real_lifecycle.py` | 经 MAS 编排端点执行 Create → Modify → Release | Create/Release HTTP 200；Modify 需要存活用户面 |
| `n11_pdu_establish.py` | 构造标准 N1 NAS 5GSM PDU Session Establishment Request，经 N11 建立会话 | HTTP 201 + `Location` |
| `oes_plan_drive.py` | 按 OES `establish` plan 逐步驱动 catalog op | 前若干步 HTTP 200 |
| `n11_upn_modify.py` | N11 建立后再经编排尝试 `UPN.CREATE_UP_SESSION` / QoS Modify | 取决于 AMF 侧是否参与 |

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

这些脚本当前能达到的最深一层是：

```
N11 建立 201 → UPF 侧 PFCP 会话建立（F-SEID 非零）→ 因缺 AMF/gNB 的 N1N2 往返被回收
```

因此**真实 Modify（QoS GBR/MBR）不会成功**，脚本会如实报 `E_VALIDATE`。
不要把这些脚本的输出当作 E2E 通过证据——详见
`docs/验收与实施/证据/real-5gc-integration/README.md` §6。
