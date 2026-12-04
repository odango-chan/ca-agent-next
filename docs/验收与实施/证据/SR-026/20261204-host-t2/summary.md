# SR-026 Host/T2 消费端验收证据

> 文档类型：模块 Host/T2 消费端验收证据  
> 全局评审范围：继承根目录 Agent.md 的 review_scope  
> 本文局部非目标：不声明真实 OpenAMSM/SCP 生命周期 E2E（AC-026-19）、Skill/Bundle 发布或 Provider 发布。  
> 生成时间：2026-12-04T07:22:14+00:00  
> 受测提交（ca-agent-next）：`3f74a3e7d39dbfddeac7295a053a9bb5c881ba76`

- Provider 受测提交：`5ba1f490b2364f0216937b9ab78cc8b0400f506f`
- Provider 包：`C:\Users\z00587616\Documents\ConnectionAgent\_rel-prv300\win\ca-client-tools_3.0.0_windows_amd64`
- Provider 可执行文件 SHA-256：`sha256:83a83a95b01801199cba46905494a0d54833e29f0eb344ce98bf3a4b11c3bc5e`
- Interface ZIP SHA-256：`6f7f98d5f3b50ea8b286962be560ee4576d0f9689ce106bc6f37854d7493c319`

## L3 Profile Gate（同一发布包解析）

- Package：`urn:wtlab:ca-client-tools:openamsm-sbi-interface` v3.0.0 (connectionagent.io/interface-package/2)
- 规则：R-1..R-7, R-9, R-10 parsed from the published projection.description
- 允许继续的 status：['SUCCESS']

## AC-026-16 真实 initialize / catalog / invoke

**verdict：PASS**

| case | Provider outcome | profile | L3 |
|---|---|---|---|
| nas-d1-release-request | result | PDU_SESSION_RELEASE_REQUEST | ALLOW |
| nas-c9-modify-request | result | PDU_SESSION_MODIFICATION_REQUEST | ALLOW |
| nas-cb-modify-command | result | PDU_SESSION_MODIFICATION_COMMAND | ALLOW |
| n2-setup-request-transfer | result | PDUSessionResourceSetupRequestTransfer | ALLOW |

## AC-026-18 消费端负例矩阵

**verdict：PASS**

| case | rejection layer | expected | actual | Provider IPC delta |
|---|---|---|---|---|
| N-18-01 | L3 (Host/T2 consumption boundary) | CODEC_PROFILE_MISMATCH/CODEC_NOT_QUALIFIED | CODEC_PROFILE_MISMATCH | 1 |
| N-18-06 | L3 (profile identity vs call expectation) | CODEC_PROFILE_MISMATCH/CODEC_NOT_QUALIFIED | CODEC_PROFILE_MISMATCH | 1 |
| N-18-06 (wrong family) | L1 (protocol enum, checked at the L3 consumption gate) | CODEC_RESULT_INVALID/CODEC_PROTOCOL_MISMATCH | CODEC_RESULT_INVALID | 1 |
| N-18-04 | L3 (status / qualified allowlist) | CODEC_NOT_QUALIFIED | CODEC_NOT_QUALIFIED | 1 |
| N-18-05 | L3 (INVALID result status) | CODEC_STATUS_NOT_ALLOWED | CODEC_STATUS_NOT_ALLOWED | 1 |
| N-18-02b | L3 (consumer whitelist recheck) | CODEC_PROFILE_FIELD_OUT_OF_PROFILE | CODEC_PROFILE_FIELD_OUT_OF_PROFILE | 0 |
| N-18-03 | L3 (field boundary recheck) | CODEC_PROFILE_FIELD_OUT_OF_PROFILE | CODEC_PROFILE_FIELD_OUT_OF_PROFILE | 0 |
| N-18-07 | Runtime Action Boundary (pre-dispatch) | CAPABILITY_OUT_OF_SCOPE | CAPABILITY_OUT_OF_SCOPE | 0 |
| N-18-02a / 03-L1 / 05-structural / 06-protocol | Provider L1/L2 (before return) | PROVIDER_FAULT | PROVIDER_PATH_EVIDENCE | 0 |

## 共同断言

- 无有效 Observation：True
- 不进入后继业务节点：True
- Owner mutation 次数：0

## 非声明

- No merge, release, tag or consumer pin change was performed.
- AC-026-19 real OpenAMSM/SCP Create->Modify->Release E2E is NOT_RUN (real stack present but stopped; starting it requires real-environment authorization).
- Provider L1/L2 negative paths are evidenced by targeted tests at the pinned Provider commit, not re-implemented here.
