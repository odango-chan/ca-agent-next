# Codec READ 消费演示（SR-026 T2，example 范围）

本目录是 **SR-026 Host/T2 Codec READ 消费演示**，不是生产组合根，也不属于
任何 READY SR 的生产 API：

- SR-007（统一 Action Boundary 生产入口 / Deterministic Procedure / Owner
  语义）仍为 **DRAFT / NOT_STARTED**，因此本仓**没有** ``src/`` 下的
  ``codec_host`` 生产入口，也没有由本目录派生的生产服务注册；
- 本目录只在 ``examples/`` 范围内演示 Host/T2 如何通过**已存在的生产派发缝**
  ``ca_agent_next.runtime.ActionBoundary``（以及 D-026-P12 L3
  ``CodecResultGate``）消费官方已发布 Provider 包的 Codec READ；
- 不实现 Deterministic Procedure、不进入后继业务节点、不做 Owner mutation；
- 不修改 pin、不发布、不合并；所有产物只用于 SR-026 AC-026-16 / AC-026-18
  的证据与演示。

## 组成

| 文件 | 作用 |
|---|---|
| `provider_package.py` | 严格、fail-closed 地装载**官方已解包的 Provider 包**：`provider.yaml`（identity/stdio/interface 路径/摘要）+ `runtime-bindings.yaml`（READ binding / Artifact slot / Host 私有参数）。不硬编码 Provider/Callable/Capability ID。 |
| `run.py` | `CodecReadEntry`（example 范围）：装载包 → 解析官方 Interface Package → 构造 `CodecResultGate` + `ActionBoundary` → 真实 `StdioProviderV2Driver` 进程 initialize/catalog/invoke；`dispatch` 由 Host 暂存 N1/N2 原始字节并按 Invocation 绑定。 |

## 依赖的官方发布物

- **官方 Provider v3.0.0 release 包**（解包后的
  `ca-client-tools_3.0.0_windows_amd64`，含 `provider.yaml`、
  `runtime-bindings.yaml`、`ca-client-tools.exe` 与 `interface/`）；
- **官方 Interface Package**（同一 Provider 包内 `interface/`，
  `connectionagent.io/interface-package/2`），L3 Gate 的白名单直接来自该发布
  包，不另建第二份白名单。

## 环境要求

- 已安装本仓与 plugins extra（`ruamel.yaml`、`jsonschema`）；
- 官方 Provider 版本要求可信 OpenAMSM service profile 存在；演示进程需要
  调用方在 `build` 之前设置（本目录**不设置、不伪造**任何环境变量）：

```powershell
$env:CA_OPENAMSM_AMF_METRICS_ORIGIN='http://127.0.0.1:19090'
$env:CA_OPENAMSM_SMF_METRICS_ORIGIN='http://127.0.0.1:29090'
```

## 运行（从仓根）

```powershell
uv run --no-sync --locked --group dev --extra plugins python -m examples.codec_read.run `
  --provider-package "C:\Users\z00587616\Documents\ConnectionAgent\_rel-prv300\win\ca-client-tools_3.0.0_windows_amd64" `
  --catalog-version 3 `
  --family NAS_5GSM `
  --expected-profile PDU_SESSION_RELEASE_REQUEST `
  --input-hex 2e0501d1
```

参数说明：

- `--family`：`NAS_5GSM` 或 `NGAP_N2_SM_TRANSFER`；Family → Capability →
  Callable / slot / mediaType 全部由**同一已发布包**派生；
- `--expected-profile`：Host 固定的调用预期（NAS `messageType` 或 N2 `root`，
  可重复）；
- `--input-hex`：Host 拥有的原始 N1/N2 字节（只经 Artifact channel 传输，
  不进入模型 arguments）；
- `--private-argument NAME=JSON`：Provider 声明的 Host 私有参数（如 N2
  `n2_root`），可重复。

成功时输出 JSON 摘要（`status` / `code` / `profile` / `observation_status`）
并返回 0；拒绝/失败返回 1；非法 CLI 返回 2。

## 明确非声明

- 这不是 SR-007 生产组合根；SR-007 仍为 DRAFT / NOT_STARTED；
- 不声明真实 OpenAMSM/SCP Create→Modify→Release 生命周期 E2E（AC-026-19）；
- 不声明 Provider 发布、Skill/Bundle 发布、pin 变更或任何 Owner mutation；
- 真实 Provider L1/L2 负路径证据来自受测 Provider 提交上的定向测试日志，
  不在本目录重新实现。
