# NAS / NGAP Codec 统一设计（CA-SL 1.6.0）

> 状态：**DESIGN RESET / DRAFT**
> 修订日期：2026-12-03
> 中央追踪：[ca-agent-next#197](https://github.com/odango-chan/ca-agent-next/issues/197)
> Provider 实施：[ca-client-tools#55](https://github.com/odango-chan/ca-client-tools/issues/55)
> Mock AMF 迁移：[env-5gc-sim#92](https://github.com/odango-chan/env-5gc-sim/issues/92)
> 本文替代旧的 Scoped 5GSM codec（protocol/nas5gsm）设计；旧设计不再是活动 API 或兼容承诺。
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：Skill 选择、Owner 业务状态、SBI 传输与业务 Mutation。

## 1. 设计目标

CA 的 NAS / NGAP Codec 是一个由 ca-client-tools 提供的协议解码能力，服务于完整 PDU Session Create → Modify → Release 生命周期。

唯一实现是 ca-client-tools/protocol/codec 中的 Free5GC-backed Go facade。Provider 在同一 Go 进程内调用；Mock AMF 也复用同一 facade。不得在 ca-client-tools、env-5gc-sim 或 Host 中保留第二套 NAS / N2 parser 或 encoder。

Codec 不负责 Skill 选择、业务决策、SBI 请求、Owner Mutation、Receipt、Commit Proof 或 Reconcile。它只负责保留原始 bytes、结构化解码、typed projection、资格化标记和诊断。

## 2. 公开能力边界

公开两个协议族级 READ Capability / Callable：

| Capability | 唯一 Callable | 处理范围 |
|---|---|---|
| protocol.nas.5gsm.decode | ca-client-tools.codec.nas.5gsm.decode | NAS 5GSM message family；包含 PDU Session Create / Modify / Release 所需的消息类型 |
| protocol.ngap.n2-sm-transfer.decode | ca-client-tools.codec.ngap.n2-sm-transfer.decode | N2 SM Transfer roots；包含 Setup / Modify / Release Request / Response |

一个 Capability 对应一个 Callable；一个 Callable 可以按实际 message type / root 返回不同 typed projection。禁止为 0xC1、0xC9、0xCB、0xD1 或单个 N2 root 建立单独公开 Tool。

Agent-facing Codec 是 READ。Encode API 仅供受信任 Go 集成（例如 Mock AMF 和协议测试）调用，不作为 Skill-facing Mutation Capability。Provider wire protocol 保持 ca-client-tools.provider/v2；Provider Interface Package 因 D1-only → family-level 契约变化使用新 SemVer 3.0.0，不提供 v2.0.0 兼容导出。

## 3. NAS 5GSM 消息矩阵

NAS family-level Codec 至少覆盖下列 PDU Session 生命周期消息：

| 过程 | Message Type | Code | 语义 |
|---|---|---:|---|
| Create | PDU Session Establishment Request | 0xC1 | UE 请求建立 |
| Create | PDU Session Establishment Accept | 0xC2 | 网络接受建立 |
| Create | PDU Session Establishment Reject | 0xC3 | 网络拒绝建立 |
| Modify | PDU Session Modification Request | 0xC9 | UE 请求 QoS / Session 修改 |
| Modify | PDU Session Modification Reject | 0xCA | 网络拒绝修改 |
| Modify | PDU Session Modification Command | 0xCB | 网络下发授权修改 |
| Modify | PDU Session Modification Complete | 0xCC | UE 确认修改 |
| Modify | PDU Session Modification Command Reject | 0xCD | UE 拒绝修改命令 |
| Release | PDU Session Release Request | 0xD1 | UE 请求释放 |
| Release | PDU Session Release Reject | 0xD2 | 网络拒绝释放 |
| Release | PDU Session Release Command | 0xD3 | 网络下发释放命令 |
| Release | PDU Session Release Complete | 0xD4 | UE 确认释放 |

Pinned Free5GC nas v1.3.1 可识别的其他 5GSM message types 也由同一个 facade 统一枚举和分类。上游 parser 支持不等于 CA qualification；每个 message type、IE 和 projection 都必须有独立证据。无独立向量、存在 IEToDo、未知 IE 或 lossy projection 时，必须显式报告 NOT_QUALIFIED / PARTIAL / UNSUPPORTED，不得默认为成功。

### 3.1 Requested / Authorized QoS

0xC9 与 0xCB 是同一 NAS Codec 中的不同消息 Profile，不是两个 Capability：

- 0xC9 Requested QoS：表达 UE 请求目标，主要包括 QFI 与 GFBR / MFBR；不能从 0xC9 推断权威 5QI。
- 0xCB Authorized QoS：表达网络授权结果，5QI 的权威来源是 0xCB，并携带相应授权 GBR / MBR 信息。
- 两种 typed projection 由 messageType 决定。消费端按 PSI、PTI、QFI、session generation 和原 Run / Procedure identity 关联。缺少或无法关联 0xCB 时，只能报告 REQUESTED_ONLY / AUTHORIZATION_UNRESOLVED。

语义差异必须保留在 projection、Schema 与 conformance 中；不拆成两个公开 Tool。

### 3.2 ePCO 与原始 bytes

Pinned Free5GC NAS 对 ePCO 的 typed projection 可能不能无损重新编码。此时：
- Host Artifact Store 保留原始 N1 bytes；
- projection 可用于诊断，但 reencodeEligible=false、reencodeVerified=false、qualified=false；
- 不得把 projection 重新编码后替换原始 wire payload；
- 不得回退到旧的 protocol/nas5gsm 手写 encoder。

## 4. N2 SM Transfer root 矩阵

N2 Codec 处理 standalone N2 SM Transfer roots，而不是把它们误认为完整 NGAP PDU：

| 过程 | Root |
|---|---|
| Create | PDUSessionResourceSetupRequestTransfer |
| Create | PDUSessionResourceSetupResponseTransfer |
| Modify | PDUSessionResourceModifyRequestTransfer |
| Modify | PDUSessionResourceModifyResponseTransfer |
| Release | PDUSessionResourceReleaseCommandTransfer |
| Release | PDUSessionResourceReleaseResponseTransfer |

N2 root 必须由可信 Host context 显式提供，不由 LLM 选择，也不从 APER bytes 猜测。每个 root 的 allowed IE IDs、extensibility、bit consumption、byte-identical re-encode 和 qualification scope 均需独立测试。

Pinned Free5GC ngap v1.2.0 对 extensible SEQUENCE extension additions 有已知风险。根或嵌套 extension additions 无法保真时，必须返回 NOT_QUALIFIED，不得静默丢弃，也不得用重新编码结果替换原始 N2 bytes。完整 NGAP PDU 解码不因上游 parser 存在而自动纳入本 SR 的 Agent-facing 范围。

## 5. 统一 Go API 与 Provider 执行

统一 facade 的本地 Go API：

- DecodeNAS(input) → family-level NAS Decode Result；
- EncodeNAS(typedMessage) → encoded NAS bytes / explicit qualification status；
- DecodeN2Transfer(root, input) → family-level N2 Decode Result；
- EncodeN2Transfer(root, typedValue) → encoded N2 transfer bytes / explicit qualification status。

这些函数共用同一套 Free5GC typed models、message inventory、qualification metadata、diagnostics 和 tests。不得再保留独立 message-specific codec packages。

Provider 内部：
1. Host 授权并校验公开 Capability / 空 Input Schema；
2. Runtime Bindings 将当前 Invocation 的 opaque artifactRef 和私有 slot 绑定交给 Provider；
3. Provider 从 Host Artifact Channel 读取原始 bytes；
4. 同进程调用对应 family-level Go facade；
5. 按 Provider-owned family-level Output Schema 映射 typed projection / status / diagnostics；
6. 返回 READ Observation；不发送远端 SBI，不修改 Owner 状态。

NAS artifact slot 当前固定为 n1Message / pointer /n1_sm / application/vnd.3gpp.5gnas。N2 slot 和 registered media type 由 ca-client-tools#55 在发布契约中冻结；不得凭猜测写入 Host Binding。

## 6. 唯一实现与退役清单

| 旧路径 | 处理 |
|---|---|
| ca-client-tools/protocol/nas5gsm | 退役手写 parser / encoder；不保留兼容 wrapper |
| ca-client-tools 当前 D1-only Provider Capability / Schema | 由 family-level NAS Decode Capability / Schema 替代 |
| 逐消息 0xC9 / 0xCB Capability | 合并为 NAS family-level Capability 内部的 typed profiles |
| env-5gc-sim/internal/mockamf/n2transfer | 退役本地 APER parser / encoder，改用统一 facade |
| PR #39 Python Worker / Worker IPC | 不纳入产品实现；只保留 Go facade 有效代码与测试证据 |
| Next 中央每消息 Output Schema 副本 | 删除；Output Schema 由 Provider Package 唯一发布 |

保留原始 NAS/N2 bytes、Golden vectors、OpenAMSM C Oracle、Free5GC 源码固定版本、qualification 记录和历史 PR 作为只读审计材料。保留证据不等于保留第二个可执行 Codec。

## 7. 根因与修正

之前的偏离来自四个错误：

1. 先选了最容易验收的 header-only 0xD1 向量，再把这条验收切片误当成产品边界；没有先列出完整 PDU Session lifecycle matrix。
2. 把 Capability↔Callable 一对一错误地解释为每种 message type 都要单独建 Tool。
3. 既保留手写 NAS Codec，又增加 Free5GC D1-only facade，同时让 Mock AMF 自己维护 N2 APER Codec；缺少唯一实现归属和跨仓迁移顺序。
4. 0xC9 Requested 与 0xCB Authorized 的 5QI 权威语义被误当成两个公开工具边界；正确做法是在同一个 NAS Codec 内返回不同 typed projection。

修正原则：先定义协议族能力与完整生命周期，再逐 message type / IE 建立证据；按协议族归并公开入口，不按消息类型切分项目。

## 8. 发布与验收

- Provider Interface Package 3.0.0：两个查询 Capability + NAS Codec + N2 Codec，合计 4/4；不导出旧 D1-only Tool。
- 使用固定 Free5GC NAS v1.3.1 / NGAP v1.2.0；Provider 进程内调用，无 Python Worker。
- Mock AMF 与 Provider 共用同一 Go facade；迁移完成后无第二套 NAS / N2 parser 或 encoder。
- 每个 lifecycle message / N2 root 有 golden、positive / negative conformance 和 qualification 标记；未资格化结果不得进入业务 Postcondition。
- Host 真实 initialize/catalog/invoke 验证两个 family-level Codec READ。
- ca-skills 使用 CA-SL 1.6.0 YAML、Compiler 3.0.0 /2、Owner MAS 1.6.0。
- 最终验收为同一 SUPI / PSI / generation 的真实 Create → Modify → Release E2E，包含 PFCP、N1、N2、Owner Receipt、Commit Proof 和 exact-original Reconcile。
- 单元测试或 Mock PASS 不得冒充真实 E2E；未执行项标 NOT_RUN。

## 修订记录

| 日期 | 版本 | 修订 |
|---|---|---|
| 2026-12-03 | 0.3.0 | 退役 message-specific Codec 设计，统一 NAS / N2 family-level API、生命周期覆盖、唯一 Go facade 和根因裁决（ca-agent-next#197） |
