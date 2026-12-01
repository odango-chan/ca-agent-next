# SR-033：3GPP API Capability Inventory 与 OpenAMSM 实现覆盖

> 文档类型：软件需求（SR）
> SR 版本：0.1.0
> 创建日期：2026-12-01
> 修订日期：2026-12-01
> 状态：DRAFT / REVIEW_REQUESTED；ca-schemas capability inventory candidate 已建立；TS 29.502 V19.5.0 operationId 覆盖 16/16；OpenAMSM 2.8.0 静态源码盘点 8 implemented / 8 not_implemented；Runtime / Skill 可调用性与产品验收 NOT_RUN
> 关联 Issue：[Issue #177](https://github.com/odango-chan/ca-agent-next/issues/177)
> 关联 SR：[SR-031](SR-031-3GPP公共Schema-only-Publisher.md)、[SR-025](SR-025-MAS%20Owner%20Interface%20Package%20Publisher.md)、[SR-029](SR-029-Capability-first-Skill作者接口与Callable一对一绑定.md)、[SR-010](SR-010-OpenAMSM%20工具插件与按需编解码集成.md)、[SR-013](SR-013-Compiler已检查when与发布产物.md)
> 实施仓：ca-schemas（Capability Inventory Registry Package）；实现证据仓：env-openamsm
> 固定 OpenAMSM 仓库快照：`odango-chan/env-openamsm@989e064cc02d4851d1e334a226bbcfd37524d5a3`
> 固定 OpenAMSM 上游归档 commit：`c27e1761ae09957a474cc2b0208d227cde64aabf`（仅为 upstream.lock 中记录的 archive identity，不冒充已独立验证的官方 OpenAMSM 发布 commit）

## 0. 唯一裁决

**3GPP 定义 Service API、Operation、Schema 和协议行为，不定义 ConnectionAgent CA-SL Capability。** 本 SR 建立的是 CA-owned **3GPP API Operation Capability Inventory**：以所选 3GPP OpenAPI 文件中的每一个 `operationId` 为单位登记 CA capability identity，并记录 OpenAMSM 当前是否存在对应实现。

该 Inventory 是发现、规划、实现覆盖和审计元数据，**不是 CA-SL 1.6.0 的可执行 `CapabilityContracts`**，也不是 ToolCatalog / Callable 的替代品。

- 已实现的 3GPP Operation 仍必须登记，显示 `[IMPLEMENTED]`。
- 未实现的 3GPP Operation 也必须登记，显示 `[NO_IMPLEMENTATION]`。
- 部分实现显示 `[PARTIAL]`；尚未完成源码核验显示 `[NOT_VERIFIED]`。
- Capability ID 不编码实现状态；状态变化只更新 metadata 与展示名，保持 ID 稳定。
- 所有本 Inventory 条目的 `runtimeEligible=false`、`callable=null`。协议端点的代码存在不等于它是 Skill 可调用工具。
- 只有真正可执行的 CA-SL Capability 才进入 CA-SL `CapabilityContracts`，并严格遵守 **Capability ↔ Callable 双向一对一**。不为未实现项制造 placeholder Callable，也不把一个 3GPP Operation 强行映射成一个 MAS Callable。

## 1. 发布族必须分开

| 发布族 | Package ID | 内容与权威 | 不得混入 |
|---|---|---|---|
| 3GPP Original | `3gpp.5gc.sm-lifecycle.r19` | OpenAMSM 固定快照的 `standard/` 原始 OpenAPI bytes；TS 版本逐文件声明；无 CA overlay | `patched/`、`modified/`、CA 修订 |
| CA-maintained 3GPP | `ca.3gpp.5gc.sm-lifecycle.r19` | 同一 base snapshot 加 Source Lock 明确记录的 RATTYPE-001 overlay | 不得冒充 3GPP 官方原件 |
| OpenAMSM MAS Owner Contract | `openamsm.mas.owner-contracts` | CA-SL 1.6.0 Owner CapabilityContracts、ToolCatalog、Evidence Guarantees、Receipt / Proof 与 JSON Schema | 3GPP API Operation Inventory |
| CA 3GPP Capability Inventory | `ca.3gpp.nsmf-pdusession.capabilities.r19` | CA 自己定义的 operation-to-implementation 目录；包含 implemented 和 NO_IMPLEMENTATION 两类 | 不可执行，不是 CA-SL CapabilityContracts |

版本号必须分层：

1. **3GPP TS 版本**：例如 TS 29.502 V19.5.0、TS 29.571 V19.6.0。
2. **Registry Package SemVer**：例如 Source Bundle 0.1.0、Capability Inventory 0.1.0。
3. **MAS Owner Contract 版本**：1.6.0。
4. **OpenAMSM 产品版本**：2.8.0。

四种版本不可互相替代。OpenAMSM `standard/` 是本轮原始 Schema 源；`patched/` 是代码生成补丁；`modified/` 是 `standard + patched` 经 transform 后的 C codegen 输入。后两者不是 3GPP 原件，也不是 MAS Owner Contract。本轮不将 `modified/` 混入任何消费者 Source Bundle；若未来有代码生成消费者需要它，必须作为单独的 OpenAMSM Codegen Profile 发布。

## 2. Capability Identity 与实现状态

### 2.1 命名

Inventory 的 Capability ID 使用 CA 命名空间：

`ca.3gpp.<nf>.<service>.<operation-scope>`

例如：

- `ca.3gpp.nsmf.pdu-session.sm-context.create`
- `ca.3gpp.nsmf.pdu-session.sm-context.retrieve`
- `ca.3gpp.nsmf.pdu-session.status-notify.ismf`

ID 不包含 `implemented`、`noimplementation` 或版本号。ID 一旦发布即稳定；实现状态改变不得更换 ID。

展示名带明确状态标记：

| implementation.status | displayName 后缀 | 含义 |
|---|---|---|
| `implemented` | `[IMPLEMENTED]` | 固定源码中存在对应 handler / builder / protocol path |
| `partial` | `[PARTIAL]` | 仅有部分方向、变体或必要处理阶段 |
| `not_implemented` | `[NO_IMPLEMENTATION]` | 在固定版本的受审 Nsmf 实现面未发现对应实现 |
| `not_verified` | `[NOT_VERIFIED]` | 尚未完成固定源码审计，不允许推断为已实现或未实现 |

用户提到的 `noimplament` 统一采用正确拼写 `NO_IMPLEMENTATION`。该字符串只是展示 marker，不是 Capability ID、Callable ID 或运行时分支名称。

### 2.2 实现与可调用性分离

每条 Inventory entry 必须包含：

- 3GPP TS / version / source file / operationId / HTTP method / path 或 callback expression。
- OpenAMSM product version、repository exact commit。
- `implementation.status`、display marker、静态证据（source file、Git Blob、symbol）。
- `runtime.exposure`：server endpoint / client operation / client callback / bidirectional / none。
- `runtimeEligible=false` 和 `callable=null`。

**实现状态不等于产品验收状态。** 本轮 `verificationStatus=static_audit_passed` 只表示源码符号与审计范围已核对；所有 16 项的端到端产品验收仍为 NOT_RUN。

## 3. TS 29.502 V19.5.0 / OpenAMSM 2.8.0 初始盘点

来源：`3gpp.5gc.sm-lifecycle.r19@0.1.0` 的原始 `standard/TS29502_Nsmf_PDUSession.yaml`。固定 OpenAMSM 源码快照为 `env-openamsm@989e064cc02d4851d1e334a226bbcfd37524d5a3`。

<text> </text>

| # | operationId | HTTP method / path 或 callback | 当前 OpenAMSM 状态 | 源码证据 |
|---:|---|---|---|---|
| 1 | `PostSmContexts` | `POST /sm-contexts` | **IMPLEMENTED** | `smf_nsmf_handle_create_sm_context` |
| 2 | `RetrieveSmContext` | `POST /sm-contexts/{smContextRef}/retrieve` | **NO_IMPLEMENTATION** | Nsmf handler surface 无对应 handler |
| 3 | `UpdateSmContext` | `POST /sm-contexts/{smContextRef}/modify` | **IMPLEMENTED** | `smf_nsmf_handle_update_sm_context` |
| 4 | `ReleaseSmContext` | `POST /sm-contexts/{smContextRef}/release` | **IMPLEMENTED** | `smf_nsmf_handle_release_sm_context` |
| 5 | `SendMoData` | `POST /sm-contexts/{smContextRef}/send-mo-data` | **NO_IMPLEMENTATION** | Nsmf handler surface 无对应 handler |
| 6 | `PostPduSessions` | `POST /pdu-sessions` | **IMPLEMENTED** | `smf_nsmf_handle_create_data_in_hsmf`、`smf_nsmf_handle_created_data_in_vsmf`、`smf_nsmf_pdusession_build_create_data` |
| 7 | `NotifyStatus` | `POST {$request.body#/vsmfPduSessionUri}` | **IMPLEMENTED** | `smf_nsmf_pdusession_build_status`、`smf_sbi_send_status_notify`（V-SMF） |
| 8 | `NotifyStatus-isfm` | `POST {$request.body#/ismfPduSessionUri}` | **NO_IMPLEMENTATION** | 仅发现 V-SMF status builder；无 I-SMF status path |
| 9 | `ModifyPduSession` | `POST {$request.body#/vsmfPduSessionUri}/modify` | **IMPLEMENTED** | `smf_nsmf_handle_update_data_in_vsmf`、`smf_nsmf_pdusession_build_vsmf_update_data` |
| 10 | `ModifyPduSession-ismf` | `POST {$request.body#/ismfPduSessionUri}/modify` | **NO_IMPLEMENTATION** | 无 I-SMF update handler / IsmfUpdateData builder |
| 11 | `TransferMtData` | `POST {$request.body#/vsmfPduSessionUri}/transfer-mt-data` | **NO_IMPLEMENTATION** | Nsmf handler / builder surface 无对应实现 |
| 12 | `TransferMtData-ismf` | `POST {$request.body#/ismfPduSessionUri}/transfer-mt-data` | **NO_IMPLEMENTATION** | Nsmf handler / builder surface 无对应实现 |
| 13 | `UpdatePduSession` | `POST /pdu-sessions/{pduSessionRef}/modify` | **IMPLEMENTED** | `smf_nsmf_handle_update_data_in_hsmf`、`smf_nsmf_pdusession_build_hsmf_update_data` |
| 14 | `ReleasePduSession` | `POST /pdu-sessions/{pduSessionRef}/release` | **IMPLEMENTED** | `smf_nsmf_handle_release_data_in_hsmf`、`smf_nsmf_pdusession_build_release_data` |
| 15 | `RetrievePduSession` | `POST /pdu-sessions/{pduSessionRef}/retrieve` | **NO_IMPLEMENTATION** | Nsmf handler surface 无对应 handler |
| 16 | `TransferMoData` | `POST /pdu-sessions/{pduSessionRef}/transfer-mo-data` | **NO_IMPLEMENTATION** | Nsmf handler surface 无对应 handler |

**当前静态盘点：16 / 16 Operation 均有 Inventory entry；8 implemented / 8 NO_IMPLEMENTATION。** 这不是 OpenAMSM 整体 5GC 能力的完整清单，只覆盖 TS 29.502 Nsmf PDUSession 文件中的 16 个 operationId。后续扩大到 Nsmf 其他 TS、Namf、Nnrf、Nudm 等 API 时，必须按各自精确 TS 文件和版本独立扩展，不能从当前 16 项推断全 3GPP 支持范围。

### 3.1 固定实现证据

| 文件 | Git Blob | 用途 |
|---|---|---|
| `upstream/openamsm/src/smf/nsmf-handler.c` | `3de740448ba0ac4a0419fd1f51d12cae347feee3` | SM Context 与 H-SMF / V-SMF Nsmf handlers |
| `upstream/openamsm/src/smf/nsmf-handler.h` | `b80e033543c312f40169cd33802039b25e39d99f` | Handler declarations |
| `upstream/openamsm/src/smf/nsmf-build.c` | `e37a35cf8d6cbff1f6b966c12cc07dac51a1b448` | Nsmf request builders |
| `upstream/openamsm/src/smf/sbi-path.c` | `d7b4f8aab9317c1aa42a908c98250c852e75bdf3` | SBI send / callback path |

未实现项的结论严格限定为：在上述固定 commit 与 Nsmf handler / builder / SBI path 审计面中，没有对应的 operation handler / builder / callback path。若后续发现其他文件存在实现，必须复评该 operation，不能把静态搜索结果视为不可推翻的永久结论。

## 4. 与 MAS Owner Contract 的关系

MAS Owner Contract 是独立的执行契约发布族，不是 3GPP API 的另一种版本：

- Registry package：`openamsm.mas.owner-contracts@1.6.0`。
- OpenAMSM product version：`2.8.0`。
- CA-SL language target：`connectionagent.io/v1.6.0`。
- Owner package：22 public Capability / 22 Callable，严格一对一。
- ToolCatalog：22 个 public contract + 1 个 Runtime Internal-only Reconcile。
- 7 个历史 OES Callable 明确 not-published，不得恢复到 1.6.0 public catalog。
- Owner bundle 使用自己的 `package-artifact-lock-v1`；不得使用 OpenAPI Source Lock v1。

Nsmf API operation 与 MAS Callable 不是一对一关系。一个 Nsmf ingress operation 可能经 OES Procedure 调用多个 MAS Callable；一个 MAS Callable 也可能被多个 Procedure 复用。它们之间如需建立映射，应单独登记为 `orchestration/supporting-callable mapping`，不能改变 CA-SL 的 Capability ↔ Callable 一对一规则，也不能将协议 operation 直接作为 Skill Callable。

本 SR 当前只冻结 Operation Inventory 与实现状态；没有完成每个 Nsmf operation 到 OES Procedure / MAS supporting Callable 的完整调用图。该映射需要结合真实运行路径和 Procedure evidence 另行验收。

## 5. 发布与消费边界

当前 Registry candidate：

- `3gpp.5gc.sm-lifecycle.r19@0.1.0`：原始标准来源包，无 CA overlay；RATTYPE-001 已知问题保留。
- `ca.3gpp.5gc.sm-lifecycle.r19@0.1.0`：显式 RATTYPE-001 overlay 的 CA-maintained derived bundle。
- `openamsm.mas.owner-contracts@1.6.0`：Owner Contract Bundle，不是 Compiler Interface Package。
- `ca.3gpp.nsmf-pdusession.capabilities.r19@0.1.0`：本 SR 的非可执行 Capability Inventory。

上述 package 均在 [ca-schemas PR #2](https://github.com/odango-chan/ca-schemas/pull/2) 中作为独立 package 注册；CI [#46570364277](https://github.com/odango-chan/ca-schemas/actions/runs/46570364277) 已通过单元测试、Lock / Git Blob 校验、四种 candidate archive 构建和 Portal build。当前均为 candidate，尚未正式 Release 或合并；MAS redistribution rights 仍 review-required。

消费规则：

1. Skill / Agent Runtime 不得直接把 Capability Inventory 中的 3GPP operation 当作 Callable。
2. `NO_IMPLEMENTATION` 项只用于发现和规划，不得进入可执行 ToolCatalog。
3. `IMPLEMENTED` 项也不自动等于 Skill 可调用；仍需真实 Plugin / Tool / CA-SL Capability + 唯一 Callable binding。
4. Compiler / Studio 消费的是 SR-031 的 Source Bundle 或 SR-030 的正式 Interface Package；不消费本 Inventory 作为 Schema。
5. MAS Owner Contract Bundle 只作为 Owner Contract / Publisher 输入；Compiler Interface Package 仍须满足 Compiler Owner 正式 Package Schema / Golden。

## 6. 验收标准

| AC | 必须满足 | 当前状态 |
|---|---|---|
| AC-033-01 | TS 29.502 V19.5.0 原件中所有 operationId 覆盖 16/16，无遗漏、无重复 | PASS（静态 operationId coverage test） |
| AC-033-02 | 每项有稳定 CA-owned ID；实现状态不编码在 ID；displayName marker 与 status 一致 | PASS（Capability Inventory schema / tests） |
| AC-033-03 | 8 个 implemented 项均有固定 OpenAMSM commit、handler / builder symbol、文件 Git Blob 证据 | PASS（static source audit） |
| AC-033-04 | 8 个 not_implemented 项均有 `[NO_IMPLEMENTATION]`、`runtimeEligible=false`、`callable=null`，且有固定审计范围 | PASS（static source audit） |
| AC-033-05 | Inventory 不冒充 CA-SL CapabilityContracts；不得生成 placeholder Callable；CA-SL 1:1 不变 | PASS（schema / package boundary test） |
| AC-033-06 | MAS Owner Contract 单独发布 1.6.0，22/22 public Capability/Callable、1 internal-only、7 not-published | PASS（Owner package static validation） |
| AC-033-07 | 端到端 Nsmf runtime、OES orchestration mapping、Compiler / Studio import 与产品验收 | NOT_RUN |

静态 PASS 不得升级为 Runtime / Product PASS。后续 OpenAMSM 升级时，以新的 exact commit 重新扫描所有 16 个 operationId，状态更新必须保留历史快照证据。

## 7. 修订记录

| 日期 | 版本 | 修订者/模型 | 章节 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|---|---|
| 2026-12-01 | 0.1.0 | GPT-6.2（ChatGPT） | 全文 | 建立 CA-owned 3GPP API Operation Capability Inventory；冻结稳定 ID / NO_IMPLEMENTATION 展示规则；登记 TS 29.502 16 个 operationId 与 OpenAMSM 2.8.0 的 8/8 静态实现覆盖；区分 MAS Owner Contract | 3GPP 不定义 CA-SL Capability，但使用方需要同时发现已实现和未实现的接口，且不能破坏 CA-SL Capability ↔ Callable 一对一约束 | Issue #177；ca-schemas PR #2；SR-031/025/029/010/013 |
