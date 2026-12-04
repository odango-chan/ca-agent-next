# SR-026 AC-026-16 / AC-026-18 Host/T2 消费端验收证据（2026-12-04）

> 文档类型：模块 Host/T2 消费端验收证据
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：不声明真实 OpenAMSM/SCP 生命周期 E2E（AC-026-19）、Skill/Bundle 发布、Provider 发布或本分支合并授权。

本目录是 SR-026 §8 AC-026-16 与 AC-026-18 的原始执行证据。所有数字均由
`scripts/sr026_host_t2_acceptance.py` 在下面固定的受测提交上重新执行产生；
没有手工修改结果。

## 受测身份（不可变）

| 项 | 值 |
|---|---|
| ca-agent-next 验收 Head | `3f74a3e7d39dbfddeac7295a053a9bb5c881ba76`（分支 `feature/issue-197-host-t2-consumption-20261204`，基于 `main@05319caf36e14f24c170d7a5c960777824f56e1f`；代码提交 `5496decd`，其后仅文档/证据提交） |
| Provider 受测提交 | `ca-client-tools@5ba1f490b2364f0216937b9ab78cc8b0400f506f`（Release `v3.0.0`） |
| Provider Interface Package | `urn:wtlab:ca-client-tools:openamsm-sbi-interface` v3.0.0，`apiVersion=connectionagent.io/interface-package/2` |
| 接口 ZIP SHA-256 | `6f7f98d5f3b50ea8b286962be560ee4576d0f9689ce106bc6f37854d7493c319`（官方 `SHA256SUMS` 5/5 MATCH） |
| Provider 可执行文件 SHA-256 | 见 `evidence.json` 的 `tested.provider_executable_sha256` |
| Oracle / 向量来源 | 同一 Provider 受测提交：`testdata/nas5gsm/openamsm-oracle/*.hex`、`protocol/codec/family_conformance_test.go` |

## 复跑方式（Windows PowerShell）

```powershell
cd <ca-agent-next worktree at 3f74a3e7>
uv sync --locked --group dev --extra plugins
uv run --no-sync --locked --group dev --extra plugins python scripts/sr026_host_t2_acceptance.py `
  --provider-package <解压后的 ca-client-tools_3.0.0_windows_amd64 目录> `
  --tested-sha 3f74a3e7d39dbfddeac7295a053a9bb5c881ba76 `
  --provider-sha 5ba1f490b2364f0216937b9ab78cc8b0400f506f `
  --interface-zip-sha256 6f7f98d5f3b50ea8b286962be560ee4576d0f9689ce106bc6f37854d7493c319 `
  --provider-l1-l2-log "<Provider 受测提交的定向 L1/L2 测试日志>" `
  --evidence-dir artifacts/sr026-host-t2
```

要求：本机可执行官方 Windows Provider 二进制；Provider 启动需要至少一个
可信 `CA_OPENAMSM_*` 服务配置（脚本注入两个 loopback metrics origin 以满足
初始化，Codec READ 本身不做任何网络 I/O）。

## 结论摘要

- **AC-026-16 = PASS**：官方 Provider v3.0.0 真实进程 `initialize` / `catalog`
  / `invoke` 全部经 Next 既有 Runtime 完成；4 个 READ 调用（NAS 0xD1 / 0xC9 /
  0xCB、N2 SetupRequestTransfer）返回 `ToolStatus.RESULT`，L3 复核放行。
- **AC-026-18 = PASS**：N-18-01 / 02a / 02b / 03 / 04 / 05 / 06 / 07 全矩阵
  逐例记录拒绝位置、该层特有断言与共同断言（无有效 Observation、不进入后继
  业务节点、Owner mutation=0）；N-18-07 在 Dispatch 前拒绝且 Provider invoke
  增量为 0。
- **Provider L1/L2 路径**由同一受测提交的定向测试取证（见
  `provider-l1-l2-tests.log`：8 个测试全部 PASS）。
- 本证据**不**是真实 OpenAMSM/SCP Create→Modify→Release E2E（AC-026-19）；
  该项保持 `NOT_RUN`：真实栈存在于本机 WSL2 但处于停机状态，启动属真实环境
  访问，需另行授权。

## 文件说明

| 文件 | 内容 |
|---|---|
| `evidence.json` | 完整结构化证据：受测身份、initialize/catalog 观测、AC-026-16 逐例、AC-026-18 逐例、共同断言、非声明 |
| `summary.md` | 同一次执行的摘要表 |
| `provider-l1-l2-tests.log` | Provider 受测提交上的 L1/L2 定向测试输出（N-18-02a / 03-L1 / 05-structural / 06-protocol） |
| `mockamf-regression.log` | Mock AMF 回归：`env-5gc-sim@fb8aa52`（#94 merge）`go test -count=1 -v ./internal/mockamf/...` → **135 PASS / 0 FAIL / 2 packages ok**；Provider pin 伪版本解析到 `5ba1f49`。本机 clone 以 `core.autocrlf=false` 重新 checkout，使 fixture 字节与提交的 LF 字节一致（等价 CI Linux） |
| `unittest-total.log` | 本仓全量 `python -m unittest discover -s tests -p "test*.py"`：831 tests，3 个仅环境原因失败（Windows 账户缺少符号链接权限，`test_importer.PathSafetyTests`），828 通过 |
| `gate-plugin.json` / `gate-host.json` | 本仓统一 unittest 门禁：plugin 94/94、host 52/52 |
| `gate-*-summary.json` | 门禁汇总（含整体 exit_code） |

## 非声明

- 未合并、未发布、未打 tag、未修改消费者 pin。
- 未启动真实 OpenAMSM/SCP/SMF/MAS 栈，未运行真实生命周期 E2E。
- 未把 Provider 的 L1/L2 内部路径在 Next 侧重新实现；这些路径只引用 Provider
  受测提交的定向测试证据。
- 全量用例的 3 个错误与本次变更无关：本机 Windows 账户无
  `SeCreateSymbolicLinkPrivilege`，与 CI Linux 环境不同。
