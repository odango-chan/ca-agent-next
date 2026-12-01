# SR-010：OpenAMSM 工具插件与按需编解码集成

> 文档类型：软件需求（SR）  
> SR 版本：0.2.29
> 状态：整项 DRAFT；AC-010-01～05 Host 模块已合入 main（PR #126 / #131），相关限定 AC PASS；ca-schemas 已分别登记 3GPP Original / CA-derived Source Bundle、MAS Owner Contract、3GPP Operation Capability Inventory，CI #46570364277 PASS；正式 Provider 2.0.0 互操作、AC-010-06a/06b/07/08/09/10/11 与系统 E2E 仍 NOT_RUN/BLOCKED。
> 下一步：按依赖推进 AC-010-06a/06b/07/08/09/10/11 与正式 Provider 2.0.0 互操作（ca-client-tools SR-026）；AC-010-11 使用 `ca.3gpp.5gc.sm-lifecycle.r19@0.1.0` 作为 RATTYPE-001 修正候选，仍需 OAS3 dialect Link/Validate 与 Runtime parity；AC-010-03 的 deadline 语义（含 finish/fsync，超时 400 且 Provider 应重试）已记录；整项在全部 AC/系统验收前保持 DRAFT。
> 阶段依据：[独立评审 #74](https://github.com/odango-chan/ca-agent-next/issues/74#issuecomment-7210244694)，评审 Head `ee73ad48f9cf4132561f7a72065086ef00bb3606`；本轮登记与实施入口见 [SR 总索引 §2.4](../治理/SR%20总索引.md)。  
> 工作项：[阶段工作项 #94](https://github.com/odango-chan/ca-agent-next/issues/94)。
> 创建日期：2026-11-25  
> 修订日期：2026-12-01\
> 所属阶段：Phase G  
> 上游需求：[IR-005](../IR/IR%20总登记册.md#ir-005)  
> 设计依据：[Plugin平台设计说明书](../设计说明书/F03-Plugin平台/Plugin平台设计说明书.md) v0.3.15 §8/§10；[Tool Interface 与 Provider 集成设计](../设计说明书/F03-Plugin平台/Tool%20Interface%20与%20Provider%20集成设计说明书.md) v0.4.14 §8.1～8.3；[Context与Artifact管理设计说明书](../设计说明书/F05-Context与Artifact管理/Context与Artifact管理设计说明书.md) v0.4.19 §5～6、§9～11；[公共契约与所有权规范](../规范/公共契约与所有权规范.md) v0.2.8 §2、5、6、8、10\
> Acceptance：OM-04、OM-10、OM-13（见[演示验收基线](../验收与实施/演示验收基线.md)）  
> 全局评审范围：继承根目录 Agent.md 的 review_scope  
> 本文局部非目标：见第 3 节

> **CA Schemas publication-family boundary (2026-12-01):** `3gpp.5gc.sm-lifecycle.r19@0.1.0` is the pinned original `standard/` Source Bundle with `overlay.kind:none`; `ca.3gpp.5gc.sm-lifecycle.r19@0.1.0` is the separate CA-derived RATTYPE-001 bundle selected for corrected R19 consumption. `openamsm.mas.owner-contracts@1.6.0` is a distinct MAS Owner Contract Bundle (22 public Capability / 22 Callable), not a Compiler Interface Package. `ca.3gpp.nsmf-pdusession.capabilities.r19@0.1.0` is a CA-owned non-executable inventory of all 16 TS 29.502 operations (8 implemented / 8 `[NO_IMPLEMENTATION]`), not a 3GPP-defined or CA-SL CapabilityContracts document. OpenAMSM `patched/` / `modified/` remains codegen-only and is excluded from consumer packages. All four candidates are registered in [ca-schemas PR #2](https://github.com/odango-chan/ca-schemas/pull/2); [CI #46570364277](https://github.com/odango-chan/ca-schemas/actions/runs/46570364277) passed static Registry / Lock / archive / Portal checks. Packages remain candidates; formal Releases are disabled pending rights review and product qualification. Do not pin a floating branch or treat candidate CI as product acceptance.


## 0. 本轮设计评审入口（2026-11-26）

**状态边界：**本文已提交中央设计评审，SR 主状态仍为 `DRAFT`；`REVIEW_REQUESTED` 仅代表评审候选，不代表独立 APPROVE、实施 `READY`、已有产品或系统验收 PASS。设计追踪 [Issue #12](https://github.com/odango-chan/ca-agent-next/issues/12)，统一单版本决策见 [SR-029](SR-029-Capability-first-Skill作者接口与Callable一对一绑定.md) 与 [PR #45](https://github.com/odango-chan/ca-agent-next/pull/45)。

- **本轮评审重点：**核查唯一 Plugin Manager 的 Provider 工具路径、Host Artifact Channel、Codec READ、Owner 效果/Proof 与 Scope fail-closed。
- **已知依赖与未验证项：**旧 Provider 11 READ Callables 仅作历史审计；新版公开 Capability↔Callable 一对一需上游重发，不能宣称代码已实现。
- **跨模块约束：**凡涉及新 Skill/Assurance/Compiler/Runtime/Studio/Bundle 的输入输出，只支持 **CA-SL 1.6.0**、Skill-facing Capability ID 和唯一公开 Capability↔Callable 绑定；**无** v1alpha5、旧 Build DTO、旧 Artifact/Bundle、别名、Fallback 或迁移兼容。历史文件和冻结版本保留为只读审计材料，不是新实施目标。具体产品契约与机器标识必须待 Owner 发布，不得推测。
- **评审交付：**评审者依据本 SR 已声明范围、非目标、Acceptance/EX/OM、功能设计与最新规范提出逐项结论；P0/P1 指向当前 Demo 承诺的实际矛盾。审查未完成/依赖未发布/产品未运行必须分别保留 `PENDING_REVIEW` / `BLOCKED` / `NOT_RUN`，不能升级为实施资格。

## 1. 目标

通过唯一 Plugin Manager 接入 ca-client-tools，并在 Next Python Host 实现 Host-owned ArtifactStore 与 no-hash ca-host.artifact-store/v2 channel，使 Skill 能通过普通 Tool Action 按需调用 Provider/Codec Operation。v1 仅为历史 SHA-256 契约，不作为新 1.6.0 实施目标。

## 2. 实施范围

- 将 ca-client-tools provider/v2 适配在统一 Plugin Manager 的 tools Extension 内，不增加第二个 Provider Manager。
- 在 Next Host 实现 Host-owned ArtifactStore 和 `ca-host.artifact-store/v2` loopback HTTP/1.1 channel；Host 在 Provider `initialize` 中传入闭合 `artifactChannel`，由 Provider 使用 GET 输入 / POST 输出交接原始 bytes，不传输或校验 hash/digest。
- Artifact reference 使用 Host 生成的随机 opaque token，并绑定 invocation、direction、slot；不包含路径、URL、mediaType、size 或 digest。
- Provider `artifactSlots` 必须来自可信 Backend Catalog；原始 bytes 不进入 NDJSON、不使用 Base64、不暴露任意本地路径。
- 按 Demo channel 完成原始 bytes 流交接、大小/数量配额、超时/取消、过期清理和输出原子发布；**不计算、不传输、不校验 SHA-256、checksum 或 digest**。Artifact reference 仅使用随机 opaque token，并绑定 invocation / direction / slot。
- 缺少 `artifactChannel` 时 artifact-bearing binding 必须 `NOT_CONFIGURED`，并在远端 SBI I/O 前拒绝。
- Codec Decode/Encode/最小分类操作必须先发布在权威 Tool Interface Package；Skill 需要结构化协议字段时才调用 Codec Tool。
- Codec 输出 JSON 投影或新 Artifact Reference；原始 Artifact 不被替换。

## 3. 非目标

- 不把当前纯 Go codec library 误报为已发布 Agent-callable Tool。
- 不创建独立 Codec Plugin/Manager，不在 Host/Event Plugin 复制编解码实现。
- 不宣称未验收的全量 NGAP 支持。
- 不实现 content-addressed artifact identity、去重、SHA-256 / checksum / digest、签名或 Trust Registry。v1 的逐 Artifact SHA-256 只作历史契约审计，不复用；新目标 v2 不包含摘要字段。
- 不允许 Provider 自行选择文件路径、远端 URL 或凭据。

## 4. 依赖与分阶段门槛（遵循 SR 管理规范 §6.1）

| 依赖类型 | 权威输入 | 适用门槛 |
|---|---|---|
| 设计 | F03.05 / F05 中央定义的 ca-host.artifact-store/v2 no-hash Demo Channel、SR-029 1.6.0 Capability Binding | v1 SHA-256 历史契约不复用；Host Artifact Channel 与 Provider Tool/Codec 不能混成双 Provider Manager |
| 实施 | SR-003 单 Plugin Manager、SR-007 Action Boundary、SR-009 Plugin staging；Provider v1.2.0 旧 API 只作 Host channel 历史互操作参考 | Host ArtifactStore / Channel 可独立实现，外部新 1.6.0 Capability 导出不阻塞本 Host 子阶段 |
| 模块验收 | Host channel v2 no-hash fixtures（本仓测试 Host/Provider）；SR-026 Provider Package 2.0.0 | AC-010-01～05 可独立使用测试 Provider；09 使用正式 Provider v2 与 Python Host，无需真实 NF；06a 本地拒绝，06b/07/08 依赖正式 1.6.0 资产 |
| 系统 OM | OM-04/10/13 与真实 NF/Owner | 不作为 Host Channel 模块 READY 前置 |

**设计评审与实施 READY 独立判定**：本 SR 的功能职责、已知目标契约、失败路径和下面每项模块 AC 足够完整即可请求设计评审；不得要求“全部前置 SR VERIFIED”作为统一前置。实际实施按本次 Scope 逐阶段检查所消费的已发布能力；缺失时仅相应 AC 标记 BLOCKED/NOT_RUN，系统 EX/OM 不倒灌模块门禁。Owner/Provider/Compiler 的未知机器标识、Schema 和 API 只能由对应 Owner 正式发布，Harness 不得推测。新 Skill/Artifact/Runtime 接口只接受 CA-SL 1.6.0 / Capability-first，不提供旧版兼容。

**Host 响应义务阶段边界（SR-009 P2-05）：** 本 SR 的 Host Artifact Channel v2 AC-010-01～05/09 仅验证 Invocation/direction/slot/opaque artifactRef 授权；这**不是** Event/Delivery live HTTP/2 response obligation 的三元有效性证明。Host 依据 F05 v0.4.19 §9/§11 维护 `responseObligationId` / `responseChannelId` / `deliveryId` 权威关联；错误但非空 obligation、交叉 waiter、重复/过期 dispatch 的负例归 **SR-011 AC-011-05** 独立验收，当前 BLOCKED/NOT_RUN。Plugin 模块只检验 channel/eventType、deliveryId 与不泄漏，不能充当 Host 授权表测试；不得将该系统门槛倒灌成 AC-010-03 Host Channel 模块 READY 前置。

## 5. 独立模块验收条件（正例、反例与证据）

| 模块 AC | 固定输入/操作 | 预期、诊断与隔离 |
|---|---|---|
| AC-010-01 | 通过唯一 Plugin Manager 初始化 Provider Tools Extension；配置缺失/非法 | 无第二 Manager；缺 channel 可初始化但 Artifact Binding NOT_CONFIGURED；非法配置 PROVIDER_CONFIGURATION_INVALID，远端 I/O=0 |
| AC-010-02 | Host 生成 opaque artifactRef 与同一/跨 Invocation、direction、slot 的读取 | 合法引用通过，跨边界/过期/路径泄漏拒绝，token 不编码文件/URL |
| AC-010-03 | Provider GET 输入/POST 输出使用 ca-host.artifact-store/v2：opaque reference、Invocation/direction/slot、mediaType、Content-Length、大小/数量配额、超时/取消、过期清理和原子发布；禁止 SHA-256 / checksum / digest | v2 不计算、不传输、不校验摘要；引用/slot/schema/size 不符不形成可读产物。v1 的 SHA-256 只属历史契约，不能通过忽略 header 或 Adapter 兼容 |
| AC-010-04 | 取消、超时、Provider 退出、部分写入、配额超限 | 所有 staged outputs 清理；未完成 Artifact 不可读取；无重复 Owner mutation |
| AC-010-05 | Codec 未发布、Host 不需要 Decode、Codec 必需但不存在 | no-decode 路径不触发 Codec；必需 Codec 未发布只阻塞对应 AC，不冒充已发布能力 |
| AC-010-06 | 06a 本地旧包拒绝：先通过真实 Importer 测旧 Artifact 拒绝；再以测试专用 fixture **绕过 Importer**，直接构造含旧 Artifact 的 Catalog entry/Resolver input；再直接构造旧 Run/旧 Callable-only Binding 注入 Runtime Action Boundary。06b 在正式 1.6.0 Package 与 Bundle 上按已 Link 的 Capability 分发 | 06a 每一层单独记录输入和计数：Importer candidate=0；直注 Catalog/Resolver 不得产生可选 candidate；Runtime 不得建立 Scope/dispatch；每层 Provider IPC=0。Resolver 与 Runtime 子例不得复用“Importer 已拒绝”的同一结果冒充独立测试。非法 selector 在后端 I/O 前拒绝；06b 核对唯一公开映射、合法路由及 Scope；缺正式输入时 06b BLOCKED，单独 06a 不能使整项 PASS |
| AC-010-07 | SR-026 正式发布的 DecodeNAS Capability 与单消息 0xD1、截断/错误类型 | 正常 Decode 输出结构化 JSON 且原 bytes 保留；负例 fail-closed；未发布时 BLOCKED |
| AC-010-08 | 1.6.0 Bundle 对已导出 Codec READ Capability 做真实 Runtime Tool Action | 必须经统一 Action Boundary + Provider channel；所需 new Package/Runtime Artifact 缺失时 NOT_RUN |
| AC-010-09 | 同一 conformance fixtures 的 Host Python / Provider Go 联合测试 | 准确记录受测 SHA、请求/响应、GET/POST 字节、Slot、配额与错误映射；另测只有 Provider ok=true、HTTP 2xx、IPC 成功或模型成功文本，及 Receipt 的 Scope/Invocation 不符：按 SR-007 AC-007-05/06 均不得记 COMMITTED，无重复 mutation；仅算 Host 子模块，不算 OM E2E |
| AC-010-10 | 固定 TS 29.502 Create / Modify / Release 三个 requestBody fixtures；覆盖 `PostSmContexts` / `SmContextCreateData`、`UpdateSmContext` / `SmContextUpdateData`、`ReleaseSmContext` / `SmContextReleaseData`，并核对各自 body required、media type 与 multipart root 规则 | **规范规则：**TS 29.502 §6.1.2.4（[ETSI TS 129 502 V19.5.0](https://www.etsi.org/deliver/etsi_ts/129500_129599/129502/19.05.00_60/ts_129502v190500p.pdf)）规定 multipart 必须包含一个 JSON root part，且为第一个 body part；multipart `type` 参数指定 `application/json`；每个 binary part 必须有 Content-ID，JSON root 中的 RefToBinaryData 必须引用对应 Content-ID。故即使 OAS3 inline `properties` 未写 `required: [jsonData]`，Ingress 对 multipart 仍必须要求 `jsonData`。Create body required 且仅 multipart；Modify body required、支持 application/json 或 multipart；Release body optional，缺省 body 为正例。若选择 multipart：Create / Modify 必须有一个 JSON root + 1～2 个 binary parts；合法 slot 集合明确为 `{N1}`、`{N2}`、`{N1,N2}`、`{N2,N2Ext1}`。`N2Ext1` 表示同一 request 收到的第二个 N2 SM Information，只能与基础 `N2` 同时出现；因此 `{N1,N2,N2Ext1}` 因超过两个 binary parts 拒绝，`{N1,N2Ext1}` / `{N2Ext1}` 因缺少基础 N2 拒绝。Release 必须有一个 JSON root + 一个 N2 binary part，不接受 N1 / N2Ext1。JSON-only 请求不得包含 binary part 或悬空 Content-ID 引用；multipart 的 JSON root 必须是第一 part、Content-Type 为 application/json，`type` 参数正确；Start 参数可以省略。每个 binary part 的 Content-ID 唯一且必须被 JSON 中对应 RefToBinaryData 精确引用，缺引用、重复、错槽、错媒体类型、未引用 part 均拒绝，不交给 Codec。Create 空 `{}` 按 `SmContextCreateData.required` 拒绝；Modify / Release 的 OAS3 Schema 没有 required 属性，空 `{}` 仅在 Schema 层通过，后续业务语义由对应 Procedure / Owner 校验，不得由 Ingress 臆造额外非空约束。**负例：**三种 operation 的 multipart 缺失 jsonData、jsonData 非首 part、JSON part 缺失 / 错误 Content-Type、错误 `type` 参数、缺 binary Content-ID、引用目标缺失、重复 Content-ID、错 slot、`N2Ext1` 缺少基础 N2、`N1+N2+N2Ext1` 超过两个 parts、Release 出现 N1/N2Ext1、未引用 part、malformed multipart；Create / Modify 缺整个 body 为负例，Release 缺省 body 为正例。三个 request roots 的 4 文件 / 119 Component 闭包按 pin 懒解析。失败不得把错误 bytes 交给 Codec 或触发 Owner mutation；缺正式 Source Bundle / Consumer 时 BLOCKED / NOT_RUN |
| AC-010-11 | 对三个选定 request roots，比较 3GPP Original、CA-derived `standard/` 中锁定的 OAS3、OpenAMSM `patched/` 输入与 `modified/` 代码生成结果；核对 `transform.py` 对 `allOf` pattern / `oneOf` required / extensible enum 的改写，并按来源版本处理 RATTYPE-001 | Plugin / Compiler / Studio 只使用 CA Source Lock 精确锁定的 `standard/` bytes。Original package `3gpp.5gc.sm-lifecycle.r19@0.1.0` 保留 RATTYPE-001 缺陷，`overlay.kind:none`；需要修正 RatType 时选择 CA-derived `ca.3gpp.5gc.sm-lifecycle.r19@0.1.0`，其 Source Lock 显式记录 overlay，enum 分支含 `HSPA_EVOLUTION`，第二个 `anyOf` 分支为独立 `type: string`。它不是 OpenAMSM 官方 V19.7/V19.8 export。ca-schemas CI #46570364277 已通过 Source Lock / Git Blob / selected closure / RATTYPE shape / deterministic archive；OAS3 dialect Link/Validate 尚未执行，因此 AC-010-11 Ingress Schema qualification 仍 BLOCKED/NOT_RUN。Runtime parity 独立验收，仍 NOT_RUN。不得用 `patched/` / `modified/` 或隐式修补替代 | NOT_RUN |

### 5.1 实现落点、运行和取证

- 目标实现：`src/ca_agent_next/plugins/ 与 Host ArtifactStore`；测试入口：`python -m unittest discover -s tests -p test_artifact_channel.py -v`。若实现前目标仓文件/命令尚未存在，由具体实施 PR 在模块范围内创建并登记，**不得以不存在的脚本退出 0 或 0 discovered tests 作为 PASS**。
- 使用本 SR 明示的最小正负例与计数型测试 Provider/Mock；真实 Publisher、新 Compiler、Owner 收据、隔离环境等数据只从固定 SHA 的正式发布物读取。模拟输入能验证本地行为，但**不能替代**要求正式外部源的 AC。
- 每项 AC 单独记录受测代码 SHA、设计 Head、外部 Package/Schema/API 版本、命令、环境、测试数量、预期/实测、失败诊断与证据路径。未执行始终 NOT_RUN；输入缺失标记 BLOCKED；系统 EX/OM 必须用独立组合证据交付。

## 6. 实施关联

| 项目 | 当前值 |
|---|---|
| 实施仓库 | ca-agent-next |
| GitHub Issue | [阶段工作项 #94](https://github.com/odango-chan/ca-agent-next/issues/94)（限定范围） |
| 实施 PR | [#126](https://github.com/odango-chan/ca-agent-next/pull/126)（**MERGED**，受审 Head `bfc4972`，merge `f23c7e7`）；[#131](https://github.com/odango-chan/ca-agent-next/pull/131)（**MERGED**，合并后复核整改，受审 Head `20b4b09`，merge `131290b`） |
| Commit | 产品 `aac298b`（首版 `c90b29b`；四轮复核整改）；评审整改 `20b4b09`（`98a31bf`/`a463b84` 迭代）；merge `f23c7e7`、`131290b` |
| 实施状态 | IMPLEMENTED（模块 AC-010-01/02/04 限定触发项/05 与 AC-010-03 边界 PASS；整项仍 DRAFT） |
| 验收证据 | 本仓 **104** 项 `test_artifact_channel.py`；全量 gate **391/391**；required checks 全绿；合并后复核见 [PR #126 comment 7248610899](https://github.com/odango-chan/ca-agent-next/pull/126#issuecomment-7248610899)，整改复核见 PR #131 Round 1～4（[Round 4 comment 7249731774](https://github.com/odango-chan/ca-agent-next/pull/131#issuecomment-7249731774)）；AC-010-06a/06b/07/08/09/10 仍 NOT_RUN/BLOCKED |

ca-agent-next PR #1 是设计基线 PR，不是本 SR 的实现 PR，不得在此标记实施完成。

### 6.1 本轮 Host ArtifactStore / Channel v2 实施证据（已合并；复核整改完成）

- **设计基线：**`ca-agent-next main@d46f5414a1c9cd2a283531c78745872449894aa2`（分支已合并该 main；先前候选基于 `bb5fcdb`，无 SR-010 语义变化）；未改变 AC、接口或设计语义。
- **合并：**PR #126 受审 Head `bfc4972`，merge `f23c7e7915b8ce48dba20fb8cec24df8e3f5fde0`；整改 PR #131 受审 Head `20b4b09`，merge `131290bedbc5f4b4353040989e3104de35b7effc`；main 已校验包含实现文件。
- **实现：**`src/ca_agent_next/artifacts/`（Host-owned Store + `ca-host.artifact-store/v2` loopback channel）与 `src/ca_agent_next/plugins/provider_v2.py`（唯一 Manager 内的 Provider v2 stdio Driver）。
- **AC-010-01：**通过唯一 `PluginManager.register_driver` 初始化；缺 channel 时 artifact-bearing binding 为 `NOT_CONFIGURED`，非 artifact binding 可派发；显式非法 limits 在进程启动前返回 `PROVIDER_CONFIGURATION_INVALID`（无 marker/远端 I/O）；catalog 必须完整分区请求 backend；identity/catalogVersion 不匹配 fail-closed。
- **AC-010-02：**`artifactRef` 固定 `art_<43 base64url>` 随机 opaque token，不含 Invocation/slot/path/URL；同一 `(invocation, slot)` 的重复输入/输出均拒绝；跨 Invocation、错误 direction/slot、过期引用均拒绝；模型自造 `artifactRef` 在注入前递归移除，仅 Host 对当前 Invocation 已授权引用可写入私有 slot，且注入前再次 `authorize`/TTL 校验。
- **AC-010-03：**v2 GET/POST 只校验引用绑定、mediaType、精确 `Content-Length` 与声明长度配额；默认 Host limits 对齐 F05 v2 基线（1 MiB / 4 MiB / 8 / 3 s / 600 s）；POST 在读取前执行 per-artifact 与 aggregate 预检，响应不含 `X-CA-Artifact-Sha256`/checksum/digest；POST 只形成不可读 staged 输出，Host 校验必需/重复 slot、可选的 catalog `responseSchema`、结果 `artifactRef` 完整覆盖后通过 `os.replace` 一次性提交全部输出；没有 `responseSchema` 时该 binding 没有可校验的输出 Schema 契约，正式 Provider 须由 SR-026 发布后声明；设计要求任何错误、Schema 不符、缺失/伪造/未引用 staged 都 abort 全部 staged，提交前不可读。**合并后独立复核曾发现 P1-01（外部 `$ref` 的 `responseSchema` 与深层 result 异常未收敛、staged/active/terminal 清理被跳过）；PR #131 已修复：catalog 离线引用闭包校验、`_finalize_outputs` 兜底 `except Exception` 并 abort staged、`_outcome_for` `finally` 收敛，新增外部/动态/不可解析 `$ref`、998 层 result、异常注入等负例，AC-010-03 边界恢复 PASS。** deadline 语义：POST 总 deadline 覆盖 body 读取与 `finish()`/fsync；超时丢弃 staged 并返回 400 `ARTIFACT_*`，Provider 应重试而不是视为 201。
- **AC-010-04：**cancel、per-call 超时、Provider 退出、部分上传、配额超限、frame-too-large 写失败均清除 staged/已发布材料；per-call 超时只放弃当前 Invocation 并通过不占 `maxInFlight` 的控制 cancel 尽力取消，不终止共享 Provider；Provider 退出时 pending 收敛为明确终态；pending 表在每个终态响应原子移除，正常调用与无法取消的超时都不耗尽 `maxInFlight`；完成 ID 记入有界 tombstone，禁止顺序/终结窗口重用；后台 TTL 清理并回收 released/completed 空状态。
- **AC-010-05：**无 channel 时 no-decode plain binding 正常派发且测试 Provider `codecCalls=0`；artifact-bearing binding 在写 invoke 帧前被拒绝；未发布 backend 为 `NOT_IMPLEMENTED`，不进入 invoke。
- **独立复核：**首轮固定 `c90b29b` 给出 NEEDS_REVISION（0 P0 / 2 P1 / 9 P2）；第二轮固定 `7bef9e0` 再次给出 NEEDS_REVISION，指出 pending 表泄漏、Schema/result-ref 完整性、POST 聚合配额、终态状态滞留、并发预占、超时全局终止、deadline 传播与 Windows 清理等。第三轮固定 `403f4f5` 再次给出 NEEDS_REVISION，指出 abandon cancel 仍占 `maxInFlight`、非法 timeout 污染预占、顺序/终结窗口重复 ID、默认 limits 过宽、channel 总 deadline 与文档过期。第四轮固定 `4ac6f3f` 再次给出 NEEDS_REVISION，指出显式 cancel 仍占用 `maxInFlight`、非有限 config timeout 在 spawn 后失败、reader RecursionError 导致失聪、abandoned 集合无界、ArtifactError 逃逸、非 ASCII Authorization、completed 仍可 POST、catalog effect 可缺失、header 无总 deadline。上述可复现项已在 `4f6431e`/`debec8c`/`aac298b` 整改并新增负例。**注意：以上四轮在合并前均未按 SR 管理规范 §8.3 留存 GitHub 正式评审记录（`REVIEW_NOT_RECORDED`），不得作为 APPROVE 依据。**
- **合并后补录复核（正式记录）：**合并后全新上下文独立复核固定受审 Head `bfc4972`（Base `d46f541`），结论 **NEEDS_REVISION**（0 P0 / 1 P1 / 3 P2）：P1-01 外部 `$ref`/深层 result 触发未捕获异常，`_finalize_outputs` 未 abort staged，且 `_active`/`_terminal` 清理路径被跳过；P2-01 有界 tombstone 淘汰后 Invocation ID 可复用并消费旧 sealed 输入；P2-02 aggregate 预检非原子；P2-03 部分负例断言弱化。完整报告：[PR #126 comment 7248610899](https://github.com/odango-chan/ca-agent-next/pull/126#issuecomment-7248610899)，归档 [reviews/PR-126/round-5-bfc4972.md](../../reviews/PR-126/round-5-bfc4972.md)（固定 SHA `9e3d37f`）。该复核独立重跑 81/81、368/368、compileall 与 required checks；模型复核不等同 GitHub 平台人员审批，本仓库 required approving review count 为 0。PR 已 MERGED，GitHub 无法再提交 Pull Request Review，故按 SR 管理规范 §8.3.7 以 PR 评论（event=`COMMENTED`）留存完整报告。
- **复核整改与复评（PR #131）：**针对 P1-01 与 P2-01/P2-02/P2-03 实施整改，4 轮全新上下文独立评审：
  - Round 1：APPROVE_FOR_READY（0 P0/0 P1/2 P2），[comment 7249172416](https://github.com/odango-chan/ca-agent-next/pull/131#issuecomment-7249172416)；
  - Round 2：NEEDS_REVISION（新 P1-1：slow-body 测试单次 `recv` ~10% 假失败），[comment 7249370460](https://github.com/odango-chan/ca-agent-next/pull/131#issuecomment-7249370460)；
  - Round 3：APPROVE_FOR_READY（0 P0/0 P1/3 P2），[comment 7249552489](https://github.com/odango-chan/ca-agent-next/pull/131#issuecomment-7249552489)；
  - Round 4（最终）：APPROVE_FOR_READY（0 P0/0 P1；残留均为非阻断低优先级 follow-up），[comment 7249731774](https://github.com/odango-chan/ca-agent-next/pull/131#issuecomment-7249731774)。
  Round 2 的 P1-1 已修复并 20/20 稳定复跑；P2-R3-01 由 deadline Event + 三处检查关闭（body 读完后仍受总 deadline 约束）；P2-R3-03 由 `raw:`/`sha256:` 双命名空间关闭。剩余非阻断项（摘要）：deep 测试深度对 `recursionlimit` 的依赖（P2-R3-04）、slow-body 计时口径（P2-R4-01）、键碰撞测试覆盖（P2-R4-03）、检查点注释（P2-R4-04）、invocationId 长度上限、release/expire 墓碑补充；完整清单见 Round 3/4 Follow-ups，不阻塞本模块 AC。评审报告归档于 [reviews/PR-131/round-1-928c921.md](../../reviews/PR-131/round-1-928c921.md)、[round-2-98a31bf.md](../../reviews/PR-131/round-2-98a31bf.md)、[round-3-a463b84.md](../../reviews/PR-131/round-3-a463b84.md)、[round-4-20b4b09.md](../../reviews/PR-131/round-4-20b4b09.md)。以上均为模型级独立评审，经 Issue comment（`COMMENTED`）留存，非 GitHub 平台 APPROVED。
- **验证环境与命令：**

| 环境 | 命令 | 结果 |
|---|---|---|
| macOS / Python 3.14.6 / uv lock | `uv run --no-sync --locked --group dev --extra plugins python -W error::ResourceWarning -m unittest discover -s tests -p test_artifact_channel.py -v` | **104/104 PASS**（含新增 23 项），exit 0；slow-body 20/20 稳定 |
| macOS / Python 3.14.6 / uv lock | `uv run --no-sync --locked --group dev --extra plugins python scripts/unittest_gate.py` | Host 52/52、Plugin 93/93、Review Context 86/86、Total **391/391**，exit 0 |
| macOS / Python 3.14.6 | `python -m compileall -q src tests` | PASS |
| CI ubuntu-latest / Python 3.12 | Module tests | 受审 Head `20b4b09` SUCCESS |
| CI windows-latest / Python 3.14.6 | Module tests | 受审 Head `20b4b09` SUCCESS |
| CI required checks | Review Context / Lock / Toolchain Policy / Trusted SR-003 provenance | 受审 Head `20b4b09` 全部 SUCCESS；Bootstrap 按条件 SKIPPED |

- **明确未证明：**`tests/fixtures/provider_v2_fake.py` 是计数型测试 Provider，不是 ca-client-tools 正式 Provider 2.0.0；AC-010-09 互操作、AC-010-06a/06b、AC-010-07/08、AC-010-10 与系统 E2E 均保持 NOT_RUN/BLOCKED。Windows 运行只由 CI matrix 证明，不作为本地实测。

## 7. 变更与替代关系

- supersedes：无
- superseded by：无
- 影响分析：初始分解；等待设计基线评审。
- 本 SR 的范围和验收条件在进入 READY 后冻结。后续发生语义变化时创建新的 SR 并引用本 SR，不覆盖历史要求。

### 7.1 Demo 完整性边界（强制）

- Demo 的 Artifact reference 是 opaque token，不包含路径、URL、mediaType、size 或 digest；长度、数量、超时、取消、过期清理和原子发布属于交接正确性，不构成哈希完整性方案。
- 不实现 content-addressed identity、去重、SHA-256 / checksum / digest 校验、签名、Trust Registry 或生产级 package integrity。
- 外部 ca-host.artifact-store/v1 仍是 SHA-256 历史契约，不得原样复用、移除其校验或通过 Adapter 兼容。Next 1.6.0 由本仓 F05 / SR-010 定义独立 ca-host.artifact-store/v2 no-hash channel；该设计不依赖外部 v1 修改。Provider 2.0.0 对 v2 的消费仍须由 ca-client-tools 按 SR-026 实现和发布。

## 8. OpenAMSM 原版 OpenAPI 3.0 Ingress 与 Codec READ 消费（IR-009）

- SR-031 分别发布 3GPP Original 与 CA-derived OpenAPI 3.0 Source Bundle；逐字节保留 YAML、路径和相对 `$ref`。RATTYPE-001 修正后的 R19 consumption 选择 CA-derived package；Original 只用于来源审计与对照。两者都是 Schema Source Bundle，不是 Interface Package，不导出 Capability / Callable，也不需要 Adapter。
- **T0 Ingress**：Plugin 按 pin 后的 TS 29.502 OAS 3.0 operation 解析 Create `PostSmContexts`、Modify `UpdateSmContext`、Release `ReleaseSmContext` 的 method/path/operationId 与 `requestBody`。三根 JSON Schema 分别为 `SmContextCreateData`、`SmContextUpdateData`、`SmContextReleaseData`；Create / Modify multipart 支持 N1、N2、N2 Ext1，Release 只支持 N2；Modify / Release 另支持 application/json，Release requestBody optional。只 lazy resolve 三根的可达 refs，闭包并集为四份 OpenAMSM YAML / 119 个唯一 Schema Component；不 eager resolve Response / Callback / 未选定 operation。原始 binary bytes 经 operation-specific slot / Content-ID / media type 验证后写入 Host ArtifactStore。
- **OpenAMSM codegen boundary**：Source Bundle / Compiler / Studio 只读 `standard/`；OpenAMSM 自身 `generator.sh` 使用 `modified/`，而 `transform.py` 会对部分 Schema 约束和 extensible enum 作代码生成适配。该变换不自动等价于原始 OAS3；AC-010-11 单独核验 Runtime parity，未通过前不宣称 OpenAMSM Runtime 已完整实现原始 Schema 约束。
- Plugin 只负责协议入口验证、最小业务 discriminator 和原始 Artifact staging；不完整解码 NAS / NGAP，不在 Host 中维护第二套 SBI Schema。OpenAPI 3.0 Schema Object 按原生语义解释，禁止改写 YAML。SR-033 的 3GPP Operation Capability Inventory 只供目录发现 / 实现状态展示；即使标记 `[IMPLEMENTED]` 也不是 Skill Callable，`[NO_IMPLEMENTATION]` 项不得调用。MAS Owner 22/22 Capability / Callable 是独立 Owner Contract Package，不与 3GPP operation 混合。
- **Content-ID 关联**：依据 CommonData `RefToBinaryData.contentId`，Create / Modify 的 `n1SmMsg`、`n2SmInfo`、`n2SmInfoExt1` 分别匹配 N1、N2、N2 Ext1；Release 仅 `n2SmInfo` 匹配 N2。每个出现的引用必须且只能命中当前 operation 声明的 slot；parts 的 Content-ID 必须唯一；引用目标缺失、重复 ID、错槽或错 media type 均拒绝。application/json 请求若声明 Content-ID 引用却没有 multipart part，必须拒绝。未被 JSON 引用的 part 不得交给 Codec；额外 / 未引用 part 的拒绝或忽略由选定 ingress profile 明确规定。Content-ID 值按标准 MIME 解析结果精确比较，不做自定义字符串变换。任何失败发生在 Artifact 发布与 Owner mutation 之前。
- **T1** 只按已收到的 SBI / 归一化 Event 字段选择 Skill；`when` 不调用 Codec。Skill-owned Request 根仍为 G.4，可经显式 pin 的 Source Bundle dependency 直接引用精确 OAS 3.0 `components/schemas`；Compiler 负责 dialect-aware Resolver（SR-013），Plugin 不做 Schema 投影。
- **T2** 由已选 Skill Procedure 调用 ca-client-tools SR-026 正式 Codec READ；Provider Output Schema 必须匹配 OpenAMSM NAS / NGAP 支持版本和已资格化 Profile。原始 N1/N2 bytes 保留，Codec Result 不是 Owner Receipt / Commit Proof。
- T4 的 0xD4 / N2 completion 只恢复原 Run，不创建新候选；核对 generation、PSI / PTI 和 N2 message type。
- 原 AC-010-01～05/09 Host Channel 可独立验收；AC-010-07 的 0xD1 仅证明首批候选库向量，不代表公开 Provider。AC-010-10 覆盖 Create / Modify / Release 三个 OAS 3.0 requestBody、operation-specific multipart / Content-ID slots、JSON-only 与 optional Release body 正反例；同时验证原始 byte staging、精确 Source Bundle pin、T1/T2 SourcePath、SBI/N1 冲突、越权 artifactRef 与错误 generation。AC-010-11 独立核验 `standard/` 与 OpenAMSM `modified/` 生成模型的语义差异；在其 Golden 完成前 Runtime parity 保持 NOT_RUN / BLOCKED。缺正式 Source Bundle / Compiler Resolver / Provider 时对应子项 BLOCKED / NOT_RUN。
- 无 Codec 依赖的 Skill 不得被强制解码；不能发明 Provider Machine ID / Output Schema、动态 latest 或旧版迁移。权威说明见 [EC01.3GPP 设计](../设计说明书/EC01-3GPP公共Schema/3GPP公共Schema发布与Skill分阶段消费设计说明书.md)。

## 修订记录

| 日期 | 版本 | 修订者/模型 | 章节 | 修改内容 | 原因 | 关联 |
|---|---|---|---|---|---|---|
| 2026-11-25 | 0.1.0 | 未记录（历史资料未提供） | 历史条目未细分 | 建立初始需求草案 | 从当前架构、设计说明书和 Acceptance 分解 | SR-010 |
| 2026-11-25 | 0.1.1 | 未记录（历史资料未提供） | 历史条目未细分 | 中文化 SR 标题和文件名；需求范围及验收条件未变 | 落实中文文档命名规范 | SR-010 |
| 2026-11-25 | 0.1.2 | 未记录（历史资料未提供） | 历史条目未细分 | 补齐 IR、设计章节与验收追踪 | 对齐最新分支与 IR/SR 基线 | SR-010 |
| 2026-11-25 | 0.1.3 | 未记录（历史资料未提供） | 历史条目未细分 | 补齐 F03.05 Provider v2 消费设计，并更新 F05 / 公共契约引用 | Tool Interface / Owner Contract / Provider Runtime Bindings 已有独立中央设计 | Issue #12 |
| 2026-11-25 | 0.1.4 | 未记录（历史资料未提供） | 历史条目未细分 | 将 ca-host.artifact-store/v1 Host 端实现、Provider artifactChannel bootstrap/GET/POST、原子输出发布和共享 fixtures 纳入 Next 工具集成验收；同步 F03.05/F05/公共契约版本 | 当前 Provider v1.2.0 已有 channel consumer 与冻结契约，Next Host 仍需实现并独立验收；不能把 ca-agent Go Host PASS 计入 Next | Issue #12；SR-010、SR-015 |
| 2026-11-25 | 0.1.5 | 未记录（历史资料未提供） | 历史条目未细分 | 更新 F05 设计依据至 v0.4.1；明确 Mock AMF Codec C1 PR #86 不构成 Agent Tool/Provider Consumer，也不解除 Next Host Channel 的 NOT_IMPLEMENTED 门槛 | 对齐 Host ArtifactStore 与 Codec 的最新跨仓状态，避免把测试对端迁移误判为 Next 实施 | Issue #12；F05 v0.4.1；F06 v0.2.2 |
| 2026-11-25 | 0.1.6 | 未记录（历史资料未提供） | 历史条目未细分 | Codex / GPT-6 · §5 固定目标代码位置、复验入口及可观察断言；同步所引权威设计版本 | 对齐当前架构与实施门禁 | Issue #12 SR-010 |
| 2026-11-26 | 0.1.7 | 未记录（历史资料未提供） | 历史条目未细分 | §5 对齐真实 Provider v2，分别验收消费与外部发布 | 对齐跨仓实现与独立复验 | Issue #12 |
| 2026-11-26 | 0.1.8 | 未记录（历史资料未提供） | 历史条目未细分 | 同步设计依据到本次复审的修订版本 | 对齐跨仓实现与独立复验 | Issue #12 |
| 2026-11-26 | 0.1.9 | 未记录（历史资料未提供） | 历史条目未细分 | F03.05 v0.3.9 已包含 SR-015 设计移交，但本 SR Provider v2 wire contract 仍待设计门禁 | Issue #28；SR-003；SR-010 | Issue #28；SR-003；SR-010（其余历史关联未记录） |
| 2026-11-26 | 0.1.10 | 未记录（历史资料未提供） | 历史条目未细分 | 登记独立设计待评审批次、专项审查重点与缺失输入，保留 SR DRAFT/产品 NOT_RUN | 按 1.6.0-only / Capability-first 设计集中审查；避免提前授予实施门禁 | Issue #12；SR-029；PR #45 |
| 2026-11-26 | 0.1.11 | 未记录（历史资料未提供） | 历史条目未细分 | 按治理 §6.1 拆分设计/实施/模块/系统依赖；补齐 AC-010-xx 正反验收 | 解除全局 VERIFIED 门槛与缺模块 AC 问题，避免 Harness 猜测/EX 倒灌 | Issue #12/#40；PR #46；SR 管理规范 §6.1 |
| 2026-11-26 | 0.1.12 | 未记录（历史资料未提供） | 历史条目未细分 | 同步本次 1.6.0 实质整改后的权威 Feature/Compiler 文档版本 | 保证 SR 新旧规范引用与固定审核 Head 一致 | Issue #12/#40；PR #46 |
| 2026-11-27 | 0.2.0 | 未记录（历史资料未提供） | 历史条目未细分 | Codex / GPT-6，§4～5、AC-010-06/09，拆分测试环境并核对 Owner Proof | 落实首轮独立评审，区分设计依据与实测证据 | SR-010，Issue #12，PR #46 |
| 2026-11-27 | 0.2.1 | 未记录（历史资料未提供） | 历史条目未细分 | Codex / GPT-6，设计依据、AC-010-06，加入三层旧包拒绝及公共契约 §10 | 落实 PR #46 第二轮独立评审 | Issue #12，PR #46 |
| 2026-11-27 | 0.2.2 | GPT-6（ChatGPT） | 第三轮设计自评/历史修订表 | Host Artifact Channel AC-010-01～05/09 与 Codec 公开能力 AC-010-06b/07/08 分阶段，旧包三层零 IPC 负例可独立验；将第二轮结论保留为历史、登记第三轮独立复评候选并按版本整理记录 | 设计范围可供外部评审而不提前授权代码实施或夸大 AC 状态 | Issue #12；PR #46；SR-010 |
| 2026-11-27 | 0.2.3 | GPT-6（ChatGPT） | 修订记录 | 将历史记录统一为七列并保留原始文字及原始关联，修正非规范行的分隔符 | 确保修订表可由文档校验器完整解析；不影响设计语义及 READY 主状态 | Issue #12；PR #46；SR-010 |
| 2026-11-27 | 0.2.4 | GPT-6（ChatGPT） | 文档头、AC-010-06、历史修订账本、修订记录 | 补齐 F03.05/F05/公共契约固定版本与章节；要求直接注入旧 Catalog/Run/Binding 分层验证；将历史 undefined 关联改为可审计说明 | 处理独立模型 Review #6082541121 的 R3-SR010-01/02/03，避免占位符和同一 Importer 错误冒充多层 fail-closed | Issue #12；PR #46；Review #6082541121 |
| 2026-11-27 | 0.2.5 | Codex / GPT-6 | 文档头 | 登记阶段 READY（本仓 Host Channel）及 AC 范围与工作项 #94 | 按单项独立评审推进 | Issue #12、#74；PR #46 |
| 2026-11-28 | 0.2.8 | GPT-6.2（ChatGPT） | §1～4、AC-010-03、修订记录 | 将 Next Host Artifact Channel 明确为 ca-host.artifact-store/v2 no-hash，隔离历史 v1 SHA-256 契约 | 消除 F05 v1 与 Demo no-hash 约束冲突，并将 Host 模块实施与 Provider v2 外部交付分离 | Issue #113；SR-010；F05；F03.05；SR-026；PR #115 |
| 2026-11-28 | 0.2.9 | GPT-6（ChatGPT） | 文档头、设计依据、§4～5、修订记录 | 同步 F05 v0.4.14 与 P2-05 Host Response 三元关联的验收归属，区分本 SR 的 Artifact Channel v2（Invocation/slot）与 SR-011 AC-011-05（外部 HTTP/2 Delivery obligation 绑定） | 不将 SR-011 系统级身份验证或 Plugin 测试冒充本 SR 产品 PASS，保留 AC-010-01～05 模块阶段候选 | Issue #50/#74/#75/#116；PR #115 |
| 2026-11-28 | 0.2.10 | GPT-6（ChatGPT） | 文档头、§4/§5 F05 依赖引用、修订记录 | 对齐 F05 v0.4.15 历史 v1 SHA-256 与新 v2 no-hash 的明确隔离；本 Host Channel 依然只消费 v2，SR-011 Host 回应义务测试独立 NOT_RUN | 防止旧 Provider v1 checksum 被作为 Next Demo 模块要求或把 Channel 测试误报为 Delivery 三元测试 | Issue #50/#113/#116；PR #115 |
| 2026-11-29 | 0.2.11 | DeepSeek Harness（执行模型） | §6、§6.1、修订记录 | 登记 AC-010-01～05 Host Channel v2 实施候选、固定 Base/Head SHA、39 项模块证据及明确未证明项 | 落实 Issue #94 限定范围的可复核证据；不改 AC/设计语义，不提前提升整项状态 | Issue #94；PR #126 |
| 2026-11-29 | 0.2.12 | DeepSeek Harness（执行模型） | §6、§6.1、修订记录 | 记录独立复核 NEEDS_REVISION、P1/P2 整改、55 项测试与整体输出原子性/重复 slot/超时/过期清理证据，并同步架构/设计/索引状态 | 关闭首轮复核阻断项并把权威文档从“未实现”更正为模块候选；正式互操作仍 NOT_RUN | Issue #94；PR #126 |
| 2026-11-29 | 0.2.13 | DeepSeek Harness（执行模型） | 文档头、§6、§6.1、修订记录 | 记录第二轮复核发现与 `560595b` 整改：pending 表排水、responseSchema/result-ref 校验、POST 聚合配额、状态回收、并发预占、超时仅放弃当前调用、per-call deadline；62/62 与 349/349 证据 | 关闭第二轮阻断项并保持第三轮复核/CI 未完成状态 | Issue #94；PR #126 |
| 2026-11-29 | 0.2.14 | DeepSeek Harness（执行模型） | 文档头、§6、§6.1、修订记录 | 记录第三轮复核与 `5458a58` 整改：abandon 控制帧不占 maxInFlight、timeout 预校验、完成 ID tombstone、F05 默认 limits、channel 总 deadline、MUTATION 拒绝、schema/凭据回显负例；72/72 与 359/359 | 关闭第三轮阻断项并保留第四轮复评与正式互操作 NOT_RUN | Issue #94；PR #126 |
| 2026-11-29 | 0.2.15 | DeepSeek Harness（执行模型） | 文档头、§6、§6.1、修订记录 | 记录第四轮复核与 `debec8c` 整改：显式 cancel 控制帧不计 maxInFlight、config timeout 有限校验、完成 Invocation 拒绝 POST、catalog effect 必填、非 ASCII Authorization、reader 异常收敛、abandoned 有界、预派发失败可重试、channel 总 deadline；79/79 与 366/366 | 关闭第四轮阻断项并保留第五轮复评与正式互操作 NOT_RUN | Issue #94；PR #126 |
| 2026-11-29 | 0.2.16 | DeepSeek Harness（执行模型） | 文档头、§6、§6.1、修订记录 | 补记 cancel-ack pending 收敛、idle state TTL 回收、control future 关闭与 stale-response 有界；81/81 与 368/368 | 关闭第四轮复验残留 P2，避免再次耗尽容量或无限积累状态 | Issue #94；PR #126 |
| 2026-11-29 | 0.2.17 | DeepSeek Harness（执行模型） | 文档头、§6、§6.1、修订记录 | 记录 PR #126 MERGED、merge `f23c7e7`、第五轮 APPROVE_FOR_READY（0 P0/0 P1）、81/368 与 required checks 全绿；修正修订顺序 | 将模块 AC-010-01～05 从候选提升为已合入实现，整项仍 DRAFT | Issue #94；PR #126 |
| 2026-11-29 | 0.2.18 | DeepSeek Harness / deepseek-v4.1-flash-1017 | 文档头、§6、§6.1、修订记录 | 以合并后补录的独立复核（PR #126 comment 7248610899）替换未留存的“第五轮 APPROVE”；记录 1 P1（P1-01 fail-closed）/3 P2 与 AC-010-03 边界 FAIL，改状态为 PARTIAL，登记整改下一动作 | 修正不可审计的 APPROVE 表述，按 §8.3 以 GitHub 留存记录为准 | Issue #94；SR-010；PR #126/#130 |
| 2026-11-29 | 0.2.19 | DeepSeek Harness / deepseek-v4.1-flash-1017 | 文档头、§6、§6.1、修订记录 | 登记 PR #131 MERGED（merge 131290b）与 4 轮独立复核最终 APPROVE；P1-01/P2-01/P2-02/P2-03 关闭，AC-010-03 恢复 PASS，模块 104/104、gate 391/391；记录 deadline 覆盖 finish/fsync 语义与剩余非阻断 follow-up | 将模块状态从 PARTIAL 恢复为 IMPLEMENTED，仍不提升整项 VERIFIED | Issue #94；SR-010；PR #126/#130/#131 |
| 2026-11-30 | 0.2.20 | GPT-6.2（ChatGPT） | §8、AC-010-10、修订记录 | 将 OAS3 ingress 从单一 Create 扩展为 Create / Modify / Release 三个 requestBody roots，补齐 JSON-only、Release optional body 与 operation-specific N1/N2/N2 Ext1 slots | 使 Plugin ingress 与 4 文件 / 119 Component 生命周期 Source Bundle profile 一致，不把单一 Create 验收误报为完整 5GC 生命周期覆盖 | Issue #47；SR-031/013；EC01 |
| 2026-11-30 | 0.2.21 | GPT-6.2（ChatGPT） | §8、AC-010-11、修订记录 | 增加 OpenAMSM `standard` / `patched` / `modified` codegen 语义边界与运行时一致性验收；明确 Compiler / Studio 只消费 `standard/` | 避免将 C 代码生成成功误报为原始 OAS3 Schema 语义保持，Runtime parity 未验证前保持 BLOCKED | Issue #47；SR-031；EC01 |
| 2026-11-30 | 0.2.22 | GPT-6.2（ChatGPT） | AC-010-10/11、§8、修订记录 | 按 TS 29.502 §6.1.2.4 固定 multipart 必需 JSON root、首 part、type 参数、Content-ID / RefToBinaryData 与一至两个 binary parts；区分 Create/Modify/Release 的 body、空 JSON Schema 与业务语义；登记 RATTYPE-001 ETSI 上游 OAS3 来源异常，明确不使用 patched/modified 修补 | 关闭 multipart jsonData 是否必需的歧义，防止 Ingress 把整个 body required 错当成 part required，或反向忽略 3GPP multipart 规范 | Issue #47；PR #175；SR-031/013/016/027；EC01/F09 |
| 2026-11-30 | 0.2.23 | GPT-6.2（ChatGPT） | AC-010-11、§8、修订记录 | 将 RATTYPE-001 从字段级语义警告提升为根级 fail-closed：Create / Modify 的完整可达 Schema roots 均含非法 `anyOf` scalar，Ingress Link/Validate 不得标记 PASS，直至上游更正或 Owner 签认；保留 Release 等不含该组件根的独立资格化路径 | 避免因请求 payload 未实际填入 RatType 而误将无效 OAS3 Schema 闭包当成完整合规 | Issue #47；PR #175；SR-013/027/031；EC01/F08/F09 |
| 2026-11-30 | 0.2.24 | GPT-6.2（ChatGPT） | AC-010-10、修订记录 | 明确 N11 multipart 的合法 binary slot 集合 `{N1}` / `{N2}` / `{N1,N2}` / `{N2,N2Ext1}`；规定 N2Ext1 必须伴随基础 N2，并拒绝三 part 或错误组合；Release 仅 N2 | 将 3GPP 一至两个 binary parts 与 operation-specific N1/N2/N2Ext1 语义结合，避免只限制数量却接受无效组合 | Issue #47；PR #175；SR-031/013/027；EC01/F08/F09 |
| 2026-11-30 | 0.2.25 | GPT-6.2（ChatGPT） | AC-010-11、修订记录 | 根据 3GPP CR #0722 Rev.1 确认 TS 29.571 V19.7.0 已修复 RATTYPE-001；明确当前 V19.6.0 Source pin 仍含非法 scalar，Create / Modify 继续 BLOCKED，需新的受支持 OpenAMSM source snapshot 与完整闭包验证 | 将“等待上游修正”更新为“上游已修正、当前 source pin 尚未升级”，不误将历史原件放行 | Issue #47；env-openamsm#34；PR #175；SR-013/016/027/031；EC01/F08/F09 |
| 2026-11-30 | 0.2.26 | ChatGPT | RATTYPE-001 解析勘误、来源资格门禁与修订记录 | 更正旧版“anyOf 非法 scalar”误判：旧源实为 enum 内映射值加缺失第二个可扩展 string 分支；维持 Create/Modify 来源语义 BLOCKED，Release 独立，真实 V19.7+ 来源新 pin 后才可资格化 | 明确 YAML/OAS3 结构可通过不等于原版 3GPP 语义合格，避免使用错误错误码或错误的放行逻辑 | Issue #47；env-openamsm#34/#35；PR #175 |
| 2026-12-01 | 0.2.27 | GPT-6.2（ChatGPT） | 文档头、AC-010-11、修订记录 | 将 Plugin / Runtime parity 的 Schema 来源改为 CA-maintained derived bundle candidate，显式区分 RatType overlay 与 OpenAMSM 官方原件 | 允许项目使用已修正的 RatType，同时保持 Ingress Link/Validate 与 Runtime parity 独立 NOT_RUN | env-openamsm#37；Issue #47；SR-031/013/016/027；EC01
| 2026-12-01 | 0.2.29 | GPT-6.2（ChatGPT） | 文档头、AC-010-11、§8、修订记录 | 更新为 3GPP Original / CA-derived 双 Source Bundle；登记 MAS Owner Contract 与 3GPP 非执行 Operation Inventory 的独立边界；引用 ca-schemas 四包 CI | 防止将 3GPP 原件、CA overlay、MAS Callable 与实现状态目录混用 | ca-schemas PR #2；CI #46570364277；SR-031/025/033/013/016；Issue #177 |
