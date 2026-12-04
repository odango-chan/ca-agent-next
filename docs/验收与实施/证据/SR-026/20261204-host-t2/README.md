# SR-026 AC-026-16 / AC-026-18 Host/T2 消费端验收证据（2026-12-04 · Round 4）

> 文档类型：模块 Host/T2 消费端验收证据
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：不声明真实 OpenAMSM/SCP 生命周期 E2E（AC-026-19）、生产组合根贯通、Skill/Bundle 正式发布、Provider 发布或本分支合并授权。

本目录是 SR-026 §8 AC-026-16 与 AC-026-18 的原始执行证据。数字由
`scripts/sr026_host_t2_acceptance.py` 在固定受测提交上重新执行产生，没有手工修改结果；
本轮起证据分四个**分别记账**的区段：真实 Provider 进程、直接 Gate、正常 T2 派发缝、Provider L1/L2 引用。

## 受测身份（不可变）

| 项 | 值 |
|---|---|
| ca-agent-next 验收提交 | `2b17134f7e518568cb386cfcd2d3e28157dbe3ba`（P1/P2 复评整改后的代码提交；其后仅证据/文档提交） |
| 分支 | `feature/issue-197-host-t2-consumption-20261204`（PR [#202](https://github.com/odango-chan/ca-agent-next/pull/202)，Draft） |
| Provider 受测提交 | `ca-client-tools@5ba1f490b2364f0216937b9ab78cc8b0400f506f`（Release `v3.0.0`） |
| Provider Interface Package | `urn:wtlab:ca-client-tools:openamsm-sbi-interface` v3.0.0，`apiVersion=connectionagent.io/interface-package/2` |
| 接口 ZIP SHA-256 | `6f7f98d5f3b50ea8b286962be560ee4576d0f9689ce106bc6f37854d7493c319`（官方 `SHA256SUMS` 5/5 MATCH） |
| Provider 可执行文件 SHA-256 | `evidence.json` 的 `tested.provider_executable_sha256` |
| Oracle / 向量来源 | 同一 Provider 受测提交：`testdata/nas5gsm/openamsm-oracle/*.hex`、`protocol/codec/family_conformance_test.go` |
| Mock AMF 回归 | `env-5gc-sim@fb8aa523167df51deaa2980d8d0feadf1bfc2e62`（#94 merge） |

## 复跑方式（Windows PowerShell）

```powershell
cd <ca-agent-next worktree at f05833f0>
uv sync --locked --group dev --extra plugins
$env:GOTMPDIR='C:\Users\z00587616\Documents\ConnectionAgent\_go-tmp'
$env:GOCACHE='C:\Users\z00587616\Documents\ConnectionAgent\_go-cache'
uv run --no-sync --locked --group dev --extra plugins python scripts/sr026_host_t2_acceptance.py `
  --provider-package <解压后的 ca-client-tools_3.0.0_windows_amd64> `
  --tested-sha f05833f05d040beae43f4430ed873375582ed59d `
  --provider-sha 5ba1f490b2364f0216937b9ab78cc8b0400f506f `
  --interface-zip-sha256 6f7f98d5f3b50ea8b286962be560ee4576d0f9689ce106bc6f37854d7493c319 `
  --provider-l1-l2-log "<Provider 受测提交的定向 L1/L2 测试日志>" `
  --evidence-dir artifacts/sr026-host-t2
# => {"AC-026-16":"PASS","AC-026-18":"PASS"}
```

正常 T2 派发缝演示（example 范围，不是生产组合根）：

```powershell
$env:CA_OPENAMSM_AMF_METRICS_ORIGIN='http://127.0.0.1:19090'
$env:CA_OPENAMSM_SMF_METRICS_ORIGIN='http://127.0.0.1:29090'
uv run --no-sync --locked --group dev --extra plugins python -m examples.codec_read.run `
  --provider-package <解压后的 ca-client-tools_3.0.0_windows_amd64> --catalog-version 3 `
  --family NAS_5GSM --expected-profile PDU_SESSION_RELEASE_REQUEST --input-hex 2e0501d1
```

## 一、生产接线现状（本轮审计结论）

- **没有生产 Host/T2 组合根。** 唯一入口 `python -m ca_agent_next --smoke` 只有 Host + Fake Model；`examples/echo` 明确限定 SKILL.md-only / Assurance NOT_RUN；SR-007（统一 Action Boundary 生产入口）为 **DRAFT / NOT_STARTED**，因此不允许新增 `src/` 生产组合根。
- **谁构造 Gate：** 目前只有本轮新增的 **example 范围** `examples/codec_read/run.py`（`CodecReadEntry`）从已部署 Provider 包 `provider.yaml.interfacePackagePath` 指向的同一份正式 Interface Package 构造唯一 `CodecResultGate`；生产组合根尚未存在。设计修订见 [F03.05 §11.1.1](../../../设计说明书/F03-Plugin平台/Tool%20Interface%20与%20Provider%20集成设计说明书.md) 与 [F04 §10.2](../../../设计说明书/F04-Runtime执行/Runtime执行设计说明书.md)。
- **调用预期来源：** 由 Host 侧按具体调用/阶段提供 `CodecCallExpectation`（Capability/Callable/family/期望 profile 集合/slot/mediaType/可选 PSI/PTI/QFI）；不由模型参数提供。生产上它应来自选定 Procedure 步骤，但 SR-007/SR-011 尚未冻结该字段——这是已登记的缺口，不是本轮发明的新契约。
- **缺 Gate/预期/上下文的 fail-closed 行为：** `ActionBoundary` 新增 `codec_guarded_capabilities` 与 `CodecHostInvocation`；受 Guard 的 Capability 若缺 Gate（构造期 `ValueError`）、缺调用预期（`CODEC_EXPECTATION_MISSING`）或缺 Host 原始字节/私有参数上下文（`CODEC_HOST_CONTEXT_MISSING` / `CODEC_HOST_CONTEXT_INVALID`），一律在 Provider IPC 前拒绝。`tests/test_profile_gate.py` 的 `ActionBoundaryCodecGuardTests` 覆盖这些路径。
- **真实 Provider 进程与示例入口的区别：** `provider_process` 区段证明确实启动了官方 Provider 进程并完成 initialize/catalog/invoke；`normal_t2_dispatch_path` 区段证明这些调用经由正常 `ActionBoundary` 派发缝（非脚本直连 Driver）；`direct_gate` 区段只验证 Gate 自身。

## 二、执行结果摘要

- **AC-026-16 = PASS。** 官方 Provider v3.0.0 真实进程 `initialize`（`providerId=ca-client-tools.sbi`、`version=3.0.0`、`catalogVersion=3`）与 `catalog` 完成；NAS 5GSM 0xD1 / 0xC9 / 0xCB 与 N2 SetupRequestTransfer 四个 READ 均经正常派发缝返回 `observation`（SUCCESS / qualified），Provider invoke 增量 1。
- **AC-026-18 = PASS。** `normal_t2_dispatch_path` 逐例：
  - N-18-01 profile 错配 → `CODEC_PROFILE_MISMATCH`（delta 1）；
  - N-18-06 D4 当 D1 → `CODEC_PROFILE_MISMATCH`（delta 1）；
  - N-18-04 未资格化 0xCC → `CODEC_NOT_QUALIFIED`（delta 1）；
  - N-18-05 截断输入 → `CODEC_STATUS_NOT_ALLOWED`（delta 1）；
  - N-18-07 越权 → `CAPABILITY_OUT_OF_SCOPE`（**delta 0**，派发前拒绝）；
  - fail-closed：缺调用预期 → `CODEC_EXPECTATION_MISSING`（**delta 0**）；缺 Host 上下文 → `CODEC_HOST_CONTEXT_MISSING`（**delta 0**）。
  - 每例：`status=rejected`、无 Observation、`successor_invoked=false`、`owner_mutation_count=0`。
- **direct_gate：** 受控注入的跨 profile 字段 → `CODEC_PROFILE_FIELD_OUT_OF_PROFILE`；Requested QoS 携带授权 5QI → `CODEC_PROFILE_FIELD_OUT_OF_PROFILE`；错协议族 → `CODEC_RESULT_INVALID`；SUCCESS 上 profile 错配 → `CODEC_PROFILE_MISMATCH`；均不调用 Provider。
- **provider_l1_l2_reference：** 同一 Provider 受测提交的 8 个定向测试全部 PASS（日志 `provider-l1-l2-tests.log`）。
- **Mock AMF 回归：** `go test -count=1 -v ./internal/mockamf/...` → **135 PASS / 0 FAIL / 2 packages ok**（`mockamf-regression.log`；Provider pseudo-version 解析到 `5ba1f49`）。
- **单测门禁：** 全量 `python -m unittest discover -s tests -p "test*.py"` → **893 tests，890 passed，3 errors** 均为本机 Windows 账户无 `SeCreateSymbolicLinkPrivilege` 的 `test_importer.PathSafetyTests` 环境限制（`unittest-total.log`）；plugin/host 门禁见 `gate-plugin.json` / `gate-host.json`。

## 三、P1/P2 复评整改证据（Review 6186362100，受测 `2b17134f`）

**P1 — 受 Guard 集合由可信契约识别，漏配 Guard 不能降级为普通派发。**
`ActionBoundary` 以 SR-026 冻结的两项 Codec READ 公开身份（`protocol.nas.5gsm.decode` / `protocol.ngap.n2-sm-transfer.decode` 及其 Callable）与 `CodecResultGate` 所用同一份已发布 Interface Package 作为可信契约：只要这些 Capability/Callable 进入 `capability_bindings`，就自动纳入受 Guard 集合。回归用例（`tests/test_profile_gate.py`）：

| 场景 | 断言 |
|---|---|
| 已绑定 Codec Capability、**整个 Guard 参数省略** | 派发在 Provider IPC 前拒绝 `CODEC_EXPECTATION_MISSING`，`invoke_calls=0` |
| Guard 传空集合 | 同上 |
| Guard 集合漏列一项（只列 NAS、N2 仍绑定） | N2 派发仍被 Guard，拒绝 `CODEC_HOST_CONTEXT_MISSING`，`invoke_calls=0` |
| 有 Codec 绑定但**缺 Gate** | 构造期 `ValueError`（含 capability ID 别名 / callable 直接匹配两种形态） |
| 普通非 Codec 查询 | 行为保持原样：正常派发并返回 Observation |
| Gate 拒绝（profile 错配） | 仍返回 `CODEC_PROFILE_MISMATCH`，不生成 Observation |

**P2 — Host 暂存与 Driver 接管的所有权明确，失败路径回收本次材料。**
暂存材料在 `PluginManager.invoke_tool` 接受派发前归 `ActionBoundary` 所有；暂存失败或 Provider 预派发拒绝时只对该 Invocation 调用 `ArtifactStore.release`；暂存前若发现该 ID 已有输入材料则拒绝且不触碰；Driver 接受派发后由 Driver 负责 seal/abort，边界不再释放。回归用例：

| 场景 | 断言 |
|---|---|
| `publish_input` 失败 | 只 `release` 本次 Invocation；`invoke_calls=0`；其它 Invocation 材料未变 |
| 目标前缀已有其它 Invocation 的输入材料 | 拒绝 `CODEC_HOST_CONTEXT_INVALID`，不 create/publish/release |
| Provider 预派发抛出 `PluginError` | `release` 本次 Invocation；拒绝 `PROVIDER_UNAVAILABLE`；无 Observation |
| Driver 已接管且返回终态 ERROR | 边界**不** release（Driver 负责终态清理） |
| `create_invocation` 失败 | 不 release（避免误清理既有状态）；`invoke_calls=0` |

**证据分类（分别记录）**：① 正式 Provider 进程 = `provider_process` + `provider_l1_l2_reference` 区段；② 演示派发 = `normal_t2_dispatch_path`（经由 `examples/codec_read` 的 `CodecReadEntry` + `ActionBoundary`）；③ 生产接线 = `ActionBoundary` fail-closed 单元回归（52 项 profile-gate 用例）+ F03.05 §11.1.1 设计条款。单测合计：`test_profile_gate.py` 52 项、`test_codec_read_entry.py` 21 项；全量 902 tests / 899 passed / 3 个仅 Windows 符号链接权限环境错误。

## 四、依赖与 SR-011 追踪（本轮审计，只读）

- **#105 依赖来源：** Provider Interface Package = 官方 Release 资产（9 文件，4/4 READ）；Owner MAS 1.6.0 `/2` = 构建脚本从固定 `openamsm.mas-publication/v2` 官方包**生成**的 CANDIDATE（47 文件，22 capability / 22 callable / 44 schema）；Host Context = 仓库内 `1.6.0-CANDIDATE` fixture（5 文件，仅 3 schema、0 capability）。三者均无 digest 字段（Compiler `/2` 冻结契约）；OAS3 Source Bundle 依赖与 Compiler Artifact 依赖输入**均不存在**（后者是输出）。
- **Next 导入拒绝层：** 作者源 → `ASSURANCE_AUTHOR_SOURCE_UNSUPPORTED`（`importer.py` 对根目录 `assurance/` 的显式拒绝）；Bundle 内 Skill 根含 `compiled/` → `PACKAGE_ENTRY_UNKNOWN`；根 `manifest.json` 的 Artifact apiVersion 一律拒绝（无 `compiler-artifact/2` 接受路径）。Runtime Artifact 导入属 SR-004（DRAFT，AC-004-03 BLOCKED）与 SR-005（DRAFT），Bundle 发布属 SR-027（DRAFT）。
- **SR-011 Host → Owner mutation → Receipt/Commit Proof：** Provider v3.0.0 已发布 `runtime-bindings.yaml` 只有 4 个 READ binding，公开 Interface Package 也只有 4/4 READ；Owner mutation 的唯一路径仍是 private typed MAS handler（`hostInvocation` 私有参数，永不报 COMMITTED）。Owner 1.6.0 发布物定义了 `MAS.RECEIPT_QUERY`（公开 READ）与 internal-only `MAS.RECONCILE` 的契约/schema，但**没有任何已发布 artifact 把 Owner mutation/receipt/reconcile 映射为 Provider runtime binding**；Next 侧也没有 Provider Package Loader、Owner Outcome Resolver 或 Reconcile Coordinator。当前**没有 READY SR 授权**导出该 Owner mutation runtime binding，因此 SR-011 保持 BLOCKED / NOT_RUN。
- **最小新绑定范围（仅提案，未实现）：** 在 Provider `runtime-bindings.yaml` sidecar（不是 `/2` Interface Package）中新增：每个 Owner MUTATION callable 的 `effect: MUTATION` binding（`ownerCallableId`、`hostInvocation` 字段集、`observation` 结果映射、`commitProof` 指向 Owner `mutation-receipt`/`commit-proof` schema 与 `originalInvocationId` 绑定、`reconcile.bindingId`），加上 `MAS.RECEIPT_QUERY` 与 internal-only `MAS.RECONCILE` 两个 READ binding。归属：Provider 侧 ca-client-tools（中央设计 F03.05 §6.5/§7 + SR-015 移交），Next 侧 SR-007/SR-010/SR-011。**Codec Provider 4/4 READ 契约保持不变，不新增 Capability/Schema/Callable。**

## 四、文件说明

| 文件 | 内容 |
|---|---|
| `evidence.json` | 四区段完整结构化证据：受测身份、provider_process、direct_gate、normal_t2_dispatch_path、provider_l1_l2_reference、scope_note、verdict、non_claims |
| `summary.md` | 同一次执行的摘要表 |
| `provider-l1-l2-tests.log` | Provider L1/L2 定向测试输出（N-18-02a / 03-L1 / 05-structural / 06-protocol） |
| `mockamf-regression.log` | Mock AMF 回归 135 PASS / 0 FAIL（Provider pin 复核） |
| `unittest-total.log` | 本仓全量 unittest：893 tests / 890 passed / 3 Windows 符号链接权限环境错误 |
| `gate-plugin.json` / `gate-host.json` / `gate-*-summary.json` | 统一 unittest 门禁报告 |

## 五、非声明与授权边界

- 未合并、未发布、未打 tag、未修改消费者 pin；PR #202 保持 Draft。
- 未启动真实 OpenAMSM/SCP/SMF/MAS 栈；AC-026-19 真实 Create→Modify→Release E2E 仍 `NOT_RUN`。
- 未把 example 范围 `CodecReadEntry` 宣称为 SR-007 生产组合根；生产入口贯通仍依赖 SR-007 READY。
- 未把 Provider L1/L2 定向测试、直接 Gate 测试或正常派发缝演示冒充真实生命周期 E2E。
