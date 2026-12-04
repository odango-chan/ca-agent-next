# SR-026 Host/T2 消费端验收证据（正常 T2 派发缝演示）

> 文档类型：模块 Host/T2 消费端验收证据  
> 全局评审范围：继承根目录 Agent.md 的 review_scope  
> 本文局部非目标：不声明 SR-007 生产组合根、Deterministic Procedure、
> 后继业务节点或 Owner mutation；不声明真实 OpenAMSM/SCP 生命周期
> E2E（AC-026-19）、Skill/Bundle 发布或 Provider 发布。  
> 生成时间：2026-12-04T09:38:53+00:00  
> 受测提交（ca-agent-next）：`2b17134f7e518568cb386cfcd2d3e28157dbe3ba`

## 范围声明

No production composition root exists: SR-007 unified Action Boundary production entry is DRAFT/NOT_STARTED. The normal_t2_dispatch_path section exercises the existing production dispatch seam (ActionBoundary + L3 CodecResultGate) through the example-scope examples/codec_read launcher.

- Provider 受测提交：`5ba1f490b2364f0216937b9ab78cc8b0400f506f`
- Provider 包：`C:\Users\z00587616\Documents\ConnectionAgent\_rel-prv300\win\ca-client-tools_3.0.0_windows_amd64`
- Provider 身份：`ca-client-tools.sbi` v3.0.0（catalogVersion `3`）
- Provider 可执行文件 SHA-256：`sha256:83a83a95b01801199cba46905494a0d54833e29f0eb344ce98bf3a4b11c3bc5e`
- Interface Package：`urn:wtlab:ca-client-tools:openamsm-sbi-interface` v3.0.0 (connectionagent.io/interface-package/2)
- Interface ZIP SHA-256：`6f7f98d5f3b50ea8b286962be560ee4576d0f9689ce106bc6f37854d7493c319`

## (a) provider_process：真实 initialize / catalog / invoke（AC-026-16）

**verdict：PASS**

部署身份（真实进程首次构建时记录）：

- executable：`C:\Users\z00587616\Documents\ConnectionAgent\_rel-prv300\win\ca-client-tools_3.0.0_windows_amd64\ca-client-tools.exe`
- executable SHA-256：`sha256:83a83a95b01801199cba46905494a0d54833e29f0eb344ce98bf3a4b11c3bc5e`
- interface root：`C:\Users\z00587616\Documents\ConnectionAgent\_rel-prv300\win\ca-client-tools_3.0.0_windows_amd64\interface`
- callableIds：ca-client-tools.codec.nas.5gsm.decode, ca-client-tools.codec.ngap.n2-sm-transfer.decode, ca-client-tools.openamsm.nf.metrics.read, ca-client-tools.openamsm.smf.mas.context.read
- interfaceSnapshotDigest：`sha256:a3d4778fdeffa79bb5094d068d29fc56b18eb8342622c84d65190b0071f8038a`
- backendCatalogDigest：`sha256:fc61d50706e76d36929cd340bd9e0099ccee3d68fa1fc9d598aa99f76f9432b9`

| case | expected profile | dispatch status | observation profile | observation status | invoke delta | verdict |
|---|---|---|---|---|---|---|
| nas-d1-release-request | PDU_SESSION_RELEASE_REQUEST | observation | PDU_SESSION_RELEASE_REQUEST | SUCCESS | 1 | PASS |
| nas-c9-modify-request | PDU_SESSION_MODIFICATION_REQUEST | observation | PDU_SESSION_MODIFICATION_REQUEST | SUCCESS | 1 | PASS |
| nas-cb-modify-command | PDU_SESSION_MODIFICATION_COMMAND | observation | PDU_SESSION_MODIFICATION_COMMAND | SUCCESS | 1 | PASS |
| n2-setup-request-transfer | PDUSessionResourceSetupRequestTransfer | observation | PDUSessionResourceSetupRequestTransfer | SUCCESS | 1 | PASS |

每个固定调用预期的 Provider 进程启动期观测：

| expectation entry | driver state | counters after start | binding status |
|---|---|---|---|
| nas-release | READY | `{"initialize": 1, "catalog": 1, "invoke": 0, "cancel": 0, "protocolViolations": 0, "artifactGets": 0, "artifactPosts": 0}` | ca-client-tools.codec.nas.5gsm.decode=READY, ca-client-tools.codec.ngap.n2-sm-transfer.decode=READY, ca-client-tools.openamsm.nf.metrics.read=READY, ca-client-tools.openamsm.smf.mas.context.read=NOT_IMPLEMENTED |
| nas-modification-request | READY | `{"initialize": 1, "catalog": 1, "invoke": 0, "cancel": 0, "protocolViolations": 0, "artifactGets": 0, "artifactPosts": 0}` | ca-client-tools.codec.nas.5gsm.decode=READY, ca-client-tools.codec.ngap.n2-sm-transfer.decode=READY, ca-client-tools.openamsm.nf.metrics.read=READY, ca-client-tools.openamsm.smf.mas.context.read=NOT_IMPLEMENTED |
| nas-modification-command | READY | `{"initialize": 1, "catalog": 1, "invoke": 0, "cancel": 0, "protocolViolations": 0, "artifactGets": 0, "artifactPosts": 0}` | ca-client-tools.codec.nas.5gsm.decode=READY, ca-client-tools.codec.ngap.n2-sm-transfer.decode=READY, ca-client-tools.openamsm.nf.metrics.read=READY, ca-client-tools.openamsm.smf.mas.context.read=NOT_IMPLEMENTED |
| n2-setup | READY | `{"initialize": 1, "catalog": 1, "invoke": 0, "cancel": 0, "protocolViolations": 0, "artifactGets": 0, "artifactPosts": 0}` | ca-client-tools.codec.nas.5gsm.decode=READY, ca-client-tools.codec.ngap.n2-sm-transfer.decode=READY, ca-client-tools.openamsm.nf.metrics.read=READY, ca-client-tools.openamsm.smf.mas.context.read=NOT_IMPLEMENTED |
| nas-modification-complete | READY | `{"initialize": 1, "catalog": 1, "invoke": 0, "cancel": 0, "protocolViolations": 0, "artifactGets": 0, "artifactPosts": 0}` | ca-client-tools.codec.nas.5gsm.decode=READY, ca-client-tools.codec.ngap.n2-sm-transfer.decode=READY, ca-client-tools.openamsm.nf.metrics.read=READY, ca-client-tools.openamsm.smf.mas.context.read=NOT_IMPLEMENTED |

- L3 Gate allow statuses：['SUCCESS']

## (b) direct_gate：受控注入的 L3 单元级复核（不调用 Provider）

**verdict：PASS**

| case | construct | decision | code | Provider invoke delta | verdict |
|---|---|---|---|---|---|
| N-18-02b | controlled injection: cross-profile field added to real 0xD1 Result | REJECT | CODEC_PROFILE_FIELD_OUT_OF_PROFILE | 0 | PASS |
| N-18-03 | controlled injection: real 0xC9 Result declares Requested QoS with unauthorized fiveQi | REJECT | CODEC_PROFILE_FIELD_OUT_OF_PROFILE | 0 | PASS |
| N-18-06 (wrong family) | real N2 Result consumed under a NAS call expectation | REJECT | CODEC_RESULT_INVALID | 0 | PASS |
| N-18-01 (profile mismatch on SUCCESS) | real 0xD1 SUCCESS Result consumed as 0xD1 Release Command expectation | REJECT | CODEC_PROFILE_MISMATCH | 0 | PASS |

- 本段 Provider invoke delta：0

## (c) normal_t2_dispatch_path：消费端负例矩阵（AC-026-18，演示路径）

Demonstration path only: the example-scope CodecReadEntry wires the existing production dispatch seam ActionBoundary. No production composition root exists, because SR-007 (unified Action Boundary production entry) is DRAFT/NOT_STARTED.

**verdict：PASS**

| case | rejection layer | expected | actual code | no Observation | successor_invoked | owner mutation | Provider invoke delta | verdict |
|---|---|---|---|---|---|---|---|---|
| N-18-01 | L3 (Host/T2 consumption boundary, after real invoke) | CODEC_PROFILE_MISMATCH/CODEC_NOT_QUALIFIED | CODEC_PROFILE_MISMATCH | True | False | 0 | 1 | PASS |
| N-18-06 | L3 (profile identity vs call expectation, after invoke) | CODEC_PROFILE_MISMATCH/CODEC_NOT_QUALIFIED | CODEC_PROFILE_MISMATCH | True | False | 0 | 1 | PASS |
| N-18-04 | L3 (status / qualified allowlist, after real invoke) | CODEC_NOT_QUALIFIED | CODEC_NOT_QUALIFIED | True | False | 0 | 1 | PASS |
| N-18-05 | L3 (INVALID result status, after real invoke) | CODEC_STATUS_NOT_ALLOWED | CODEC_STATUS_NOT_ALLOWED | True | False | 0 | 1 | PASS |
| N-18-07 | Runtime Action Boundary (pre-dispatch) | CAPABILITY_OUT_OF_SCOPE | CAPABILITY_OUT_OF_SCOPE | True | False | 0 | 0 | PASS |
| fail-closed (expectation missing) | Runtime Action Boundary (pre-dispatch, guarded) | CODEC_EXPECTATION_MISSING | CODEC_EXPECTATION_MISSING | True | False | 0 | 0 | PASS |
| fail-closed (host context missing) | Runtime Action Boundary (pre-dispatch, guarded) | CODEC_HOST_CONTEXT_MISSING | CODEC_HOST_CONTEXT_MISSING | True | False | 0 | 0 | PASS |

构造期 fail-closed 检查：

| check | outcome | passed |
|---|---|---|
| guarded_capability_without_gate | ValueError | True |

## (d) provider_l1_l2_reference：Provider 侧定向测试证据

**verdict：PASS**

- 来源：`ca-client-tools@5ba1f490b2364f0216937b9ab78cc8b0400f506f`
- 日志：`C:\Users\z00587616\Documents\ConnectionAgent\_evidence-sr026\provider-l1-l2-tests.log`（存在：True）

| targeted test | observed PASS |
|---|---|
| TestNASInvariantRejectsFieldFromAnotherProfile | True |
| TestN2InvariantRejectsFieldFromAnotherRoot | True |
| TestNASInvariantRejectsQoSProfileMixing | True |
| TestNASRequestedAndAuthorizedQoSAreDistinct | True |
| TestNASInvariantsRejectCorruptedOutput | True |
| TestN2InvariantsRejectCorruptedOutput | True |
| TestNASInvariantRejectsIdentityMismatch | True |
| TestN2InvariantRejectsIdentityMismatch | True |

## 非声明

- No merge, release, tag or consumer pin change was performed.
- No production Host composition root was added: SR-007 is DRAFT/NOT_STARTED; the demonstration lives under examples/.
- AC-026-19 real OpenAMSM/SCP Create->Modify->Release E2E is NOT_RUN (real stack present but stopped; starting it requires real-environment authorization).
- Provider L1/L2 negative paths are evidenced by targeted tests at the pinned Provider commit, not re-implemented here.
- No Owner mutation or successor business node is exercised or claimed.
