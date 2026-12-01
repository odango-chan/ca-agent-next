# IR 总登记册

> 文档类型：需求项（IR）权威记录\
> 文档版本：0.1.68
> 修订日期：2026-12-01
> 状态：10 项 IR（含 IR-009 3GPP 公共 Schema、IR-010 UE 意图交互与处理）；IR-008 为 CA-SL 1.6.0 Capability-first 严格一对一且无旧版兼容；IR-006/008 含 SR-030 Host Context Schema-only Publisher；IR-009 的 SR-031 原版 OpenAPI Source Bundle 与 SR-038 Source/Operation Catalog 设计待独立评审，产品仍 NOT_RUN / BLOCKED。
> 全局评审范围：继承根目录 Agent.md 的 review_scope\
> 本文局部非目标：生产级需求管理平台

IR 编号稳定。GitHub Issue 用于讨论、分派和跟踪，一个 IR 可关联零个或多个 Issue，也可分解为多个 SR。实现和验收证据从 SR 回查。

## IR-001

**可复现的评审上下文**

评审者需要从实际 PR HEAD 获得一致的范围与任务证据。

- 协作 Issue：[Issue #35](https://github.com/odango-chan/ca-agent-next/issues/35)（G01 §11.8 状态刷新；SR-001 代码修复仍由 Issue #27 跟踪）。
- 实施分解：[SR-001](../SR/SR-001-评审上下文自动生成.md)。
- 架构、设计和规范：[文档编写与治理规范](../规范/文档编写与治理规范.md)、[Agent](../../Agent.md)。
- 完成依据：已满足。SR-001 v0.3.10 VERIFIED；[PR #32](https://github.com/odango-chan/ca-agent-next/pull/32) MERGED（`7a0fac41e573021207ab8201bbc718718c451e50`），AC-REV-01～10 PASS；最终代码 HEAD `9d061c0c06d5d2ebba4be3cde9143ec6db413a3e` 的 Workflow [45793590532](https://github.com/odango-chan/ca-agent-next/actions/runs/45793590532) success、80 项测试通过、三文件 Artifact 已核对。权威状态回填随 PR #36 集成，Issue #27 在回填合并后关闭。

## IR-002
- 设计修订追踪：[Next Issue #19](https://github.com/odango-chan/ca-agent-next/issues/19)（CLOSED）；[设计 PR #20](https://github.com/odango-chan/ca-agent-next/pull/20)（MERGED，commit `281ccb957b9222e72175e210d1afed177aa8a14f`）；阶段门禁治理：[Issue #21](https://github.com/odango-chan/ca-agent-next/issues/21)（CLOSED）；父级中央设计恢复见 [Next Issue #12](https://github.com/odango-chan/ca-agent-next/issues/12)。

**通用宿主与可插拔扩展**

业务通过 Plugin 扩展，宿主保持 Python 和业务中立。

- 实施协作 Issue：[SR-002 实施 Issue #22](https://github.com/odango-chan/ca-agent-next/issues/22)（实施 PR #23 已 MERGED；证据回填 PR #25 负责关闭该 Issue）；[PR #23](https://github.com/odango-chan/ca-agent-next/pull/23) merge commit `49964464e19d13d219ea0b3513d2223fe81d2435`。SR-002 已 VERIFIED，AC-002-01～08 PASS；Issue #19 仅用于设计修订，Issue #21 仅用于治理修订。
- 实施分解：[SR-002](../SR/SR-002-Python%20核心与宿主基础骨架.md)、[SR-003](../SR/SR-003-统一插件管理器与扩展通信.md)。
- 架构、设计和规范：[CA Agent Next 架构设计](../架构设计/CA%20Agent%20Next%20架构设计.md)、[通用Agent核心与Host设计说明书](../设计说明书/F01-通用Agent核心与Host/通用Agent核心与Host设计说明书.md)、[Plugin平台设计说明书](../设计说明书/F03-Plugin平台/Plugin平台设计说明书.md)、[插件包与进程通信协议规范](../规范/插件包与进程通信协议规范.md)。
- 完成依据：SR-002 已 VERIFIED，AC-002-01～08 PASS；SR-003 v0.3.11 已 VERIFIED（仅模块 AC-003-01～04），PR #34/#41/#42 已合入恢复分支，双平台模块 CI #45815167442 / #45817800342 SUCCESS；系统 EX-02/03/04/18、Provider v2 wire DTO 与完整 Runtime E2E 仍 NOT_RUN，因此 IR-002 尚未整体完成。

## IR-003

**已发布技能消费与选择**

使用发布产物导入、选择及续跑，保留跨语言语义与代际一致性。

- 协作 Issue：[Compiler #62](https://github.com/odango-chan/ca-skill-compiler/issues/62)（CA-SL 1.6.0-only 新契约与 Runtime Artifact 实施）；旧 [Compiler #61](https://github.com/odango-chan/ca-skill-compiler/issues/61) 仅保留 v1alpha5 历史范围，不作为 1.6.0 实施或验收依据；[Next #14](https://github.com/odango-chan/ca-agent-next/issues/14) 跟踪 SR-013 中央设计刷新；[Next #40](https://github.com/odango-chan/ca-agent-next/issues/40) 决定 CA-SL 1.6.0 唯一新目标、无任何旧版兼容/迁移；[Next #43](https://github.com/odango-chan/ca-agent-next/issues/43) 跟踪 SR-004 1.6.0-only 导入契约与 readiness 评审；[PR #16](https://github.com/odango-chan/ca-agent-next/pull/16) 为历史 Draft 文档评审，不代表实施。
- 实施分解：[SR-004](../SR/SR-004-已发布技能包导入.md)、[SR-005](../SR/SR-005-技能目录与条件程序消费.md)、[SR-006](../SR/SR-006-技能解析器与续跑选择.md)。
- 架构、设计和规范：[Skill管理与选择设计说明书](../设计说明书/F02-Skill管理与选择/Skill管理与选择设计说明书.md)、[技能与确定性保障格式规范](../规范/技能与确定性保障格式规范.md)、[Runtime执行设计说明书](../设计说明书/F04-Runtime执行/Runtime执行设计说明书.md)。
- 完成依据：对应 SR 的必需验收全部 VERIFIED；当前均为 DRAFT，证据未执行。

## IR-004

**统一执行与首个垂直验收**

两种执行模式共享约束，通过 Echo 验证从事件到交付。

- 协作 Issue：未登记。
- 实施分解：[SR-007](../SR/SR-007-统一运行时动作边界与双执行模式.md)、[SR-008](../SR/SR-008-Echo%20垂直端到端示例.md)。
- 架构、设计和规范：[Runtime执行设计说明书](../设计说明书/F04-Runtime执行/Runtime执行设计说明书.md)、[公共契约与所有权规范](../规范/公共契约与所有权规范.md)、[演示验收基线](../验收与实施/演示验收基线.md)、[实施路线与阶段门槛](../验收与实施/实施路线与阶段门槛.md)。
- 完成依据：对应 SR 的必需验收全部 VERIFIED；当前均为 DRAFT，证据未执行。

## IR-005

**真实 OpenAMSM 业务接入**

隔离环境完成创建、修改、释放，二进制交接与 Owner 证据可追溯。

- 协作 Issue：未登记。
- 实施分解：[SR-009](../SR/SR-009-OpenAMSM%20SBI%20事件插件与二进制产物交接.md)、[SR-010](../SR/SR-010-OpenAMSM%20工具插件与按需编解码集成.md)、[SR-011](../SR/SR-011-真实%20OpenAMSM%20创建修改释放端到端验证.md)。
- 架构、设计和规范：[Context与Artifact管理设计说明书](../设计说明书/F05-Context与Artifact管理/Context与Artifact管理设计说明书.md)、[业务接入与OpenAMSM集成设计说明书](../设计说明书/F06-业务接入与集成/业务接入与OpenAMSM集成设计说明书.md)、[插件包与进程通信协议规范](../规范/插件包与进程通信协议规范.md)、[Plugin平台设计说明书](../设计说明书/F03-Plugin平台/Plugin平台设计说明书.md)、[公共契约与所有权规范](../规范/公共契约与所有权规范.md)、[演示验收基线](../验收与实施/演示验收基线.md)。
- 完成依据：对应 SR 的必需验收全部 VERIFIED；当前均为 DRAFT，证据未执行。

## IR-006

**Compiler 设计归档与跨仓收敛**

集中维护 Compiler 机制与冻结决策，使 Harness 能依据已验证的依赖和验收门槛交接。

- 协作 Issue：[Next #2](https://github.com/odango-chan/ca-agent-next/issues/2)、[Compiler #62](https://github.com/odango-chan/ca-skill-compiler/issues/62)（1.6.0-only 独立实施依赖；旧 [#61](https://github.com/odango-chan/ca-skill-compiler/issues/61) 仅保留 v1alpha5 历史范围）。
- 实施分解：[SR-012](../SR/SR-012-Compiler设计归档与跨仓收敛.md)。设计：[EC02 Compiler 设计](../设计说明书/EC02-Compiler/Compiler设计说明书.md)。
- 完成依据：AC-012-01～03。跨仓清理待 READY。

Compiler 实施沿用 [SR-013](../SR/SR-013-Compiler已检查when与发布产物.md)，其发布证据供 SR-004/005 消费。

**项目群设计移交扩展**

以 Next 作为唯一设计中心。分仓移交现行与历史基线并补齐 Contract.when 链路，Next 消费验收沿用 IR-003。

- 协作入口：[ca-skills #88](https://github.com/odango-chan/ca-skills/pull/88)（历史 v1alpha5）、[Compiler #62](https://github.com/odango-chan/ca-skill-compiler/issues/62)（1.6.0 实施入口；旧 [#61](https://github.com/odango-chan/ca-skill-compiler/issues/61) 仅历史）。
- 实施分解：[SR-023](../SR/SR-023-技能作者源与语言规范移交.md)、[SR-015](../SR/SR-015-工具契约设计移交.md)、[SR-016](../SR/SR-016-工作台设计移交与条件编辑.md)、[SR-017](../SR/SR-017-业务插件设计移交.md)、[SR-018](../SR/SR-018-业务所有者设计移交.md)、[SR-019](../SR/SR-019-仿真对端设计移交.md)、[SR-020](../SR/SR-020-参考宿主设计移交.md)、[SR-021](../SR/SR-021-原生宿主设计移交.md)、[SR-022](../SR/SR-022-执行内核设计移交.md)、[SR-024](../SR/SR-024-Host%20Context%20Interface%20Package%20Publisher.md)、[SR-025](../SR/SR-025-MAS%20Owner%20Interface%20Package%20Publisher.md)、[SR-026](../SR/SR-026-Codec公开工具发布.md)、[SR-027](../SR/SR-027-技能Bundle构建与发布.md)、[SR-030](../SR/SR-030-Host%20Context%201.6.0%20Schema-only%20Interface%20Package%20Publisher.md)。
- 设计与验收：[跨仓设计资产迁移与一致性审计](../参考与审计/跨仓设计资产迁移与一致性审计.md)，逐仓检查文档迁移和行为符合性。
- SR-024 完成依据：[ca-agent-demo PR #253](https://github.com/odango-chan/ca-agent-demo/pull/253) 已 MERGED，Issue #252 已关闭；AC-024-01～07 PASS，SR-024 VERIFIED。Review COMMENTED、4 个 PR checks SKIPPED 不计作 APPROVED/CI PASS；Studio ZIP 导入/lock 消费仍归 SR-016。
- SR-025 设计依据：[SR-025 v0.1.11](../SR/SR-025-MAS%20Owner%20Interface%20Package%20Publisher.md) 已 READY；目标仓实施 Issue [ca-client-tools #43](https://github.com/odango-chan/ca-client-tools/issues/43) OPEN；Owner Publisher 尚未实施。


## IR-007

**Python 工程工具链与可复现开发环境**

Next 的 Python 项目需要统一依赖声明、版本锁定、解释器选择、虚拟环境隔离和 CI 执行入口，避免各 Workflow 临时安装未声明依赖，也避免多个 Git worktree 共享 editable 安装造成环境污染。

- 协作 Issue：[Next #111](https://github.com/odango-chan/ca-agent-next/issues/111)（共享工具链策略治理）；[Issue #50](https://github.com/odango-chan/ca-agent-next/issues/50)（唯一 mainline 收敛）；历史设计 Issue #35 已 CLOSED。
- 实施分解：[SR-028](../SR/SR-028-Python工程工具链与uv环境管理.md)（IN_PROGRESS；实施 Issue [#96](https://github.com/odango-chan/ca-agent-next/issues/96) OPEN；PR #99 的 IMPLEMENTED 候选已选择性整合到唯一 mainline PR #115，尚未 VERIFIED/RELEASED）。
- 架构与设计：[G02 Python 工程工具链与环境管理设计说明书](../设计说明书/G02-Python工程工具链/Python工程工具链设计说明书.md) v0.2.13；[Python 工程工具链与实施基线规范](../规范/Python工程工具链与实施基线规范.md) v0.2.4（DRAFT，随 PR #115 候选集成）。
- 实施范围：首批仅覆盖 `ca-agent-next` 根 Python 项目；其他仓库采用 uv 或迁移依赖管理须各自登记目标仓、基线、Issue 和 SR。
- 完成依据：SR-028 的全部必需验收在目标仓真实执行并 VERIFIED；设计评审或锁文件生成本身不代表实施完成。

## IR-008

**CA-SL 1.6.0 Capability-first Skill 作者模型、共享资源与 Callable 一对一绑定（完全无兼容）**

新 Skill 作者只描述 Capability；每个 Skill-facing Capability 与一个公开 Callable 必须严格双向一对一，编译器在固定 Package 身份下解析并绑定，Runtime 从已编译 Binding 取得精确 Callable，Skill Studio 只展示 Capability。Operation/Observation 只是 Node 阶段，不创建独立 Operation ID。

- 作者规范与 Node 设计：[SR-032](../SR/SR-032-SKILL作者规范与Node设计原则.md) 追踪 Skill / Capability 粒度、Node 拆分与合并、四阶段、注释语义、Package 根目录共享资源、Script Registry、Host Resource Read / Script Runner 和 AI Authoring 边界；中央作者规范见 [SKILL 作者规范](../规范/SKILL作者规范.md) v0.2.4，历史 ca-skills 作者材料归档在 EC01-CA-SL 目录。无 Assurance Skill 仍可携带共享资源，不声明 Contract / `when`，不调用 Compiler。
- 设计评审：PR #52 固定 Head `2dada9b1a5302e2e6fd7fbb36fb24c681ecc1d87` 的第四轮独立复评为 `APPROVE_WITH_NON_BLOCKING_FOLLOWUPS`（0 P0 / 0 P1 / 2 P2）；两项 P2 已在 PR #115 集成批次处理，PR #115 集成后独立复评仍待完成；CA-SL 1.6.0、Script Runner、Studio / Runtime 产品实现仍 NOT_RUN。
- 决策与协作：[Next Issue #40](https://github.com/odango-chan/ca-agent-next/issues/40)；对应 [SR-029](../SR/SR-029-Capability-first-Skill作者接口与Callable一对一绑定.md) **设计待评审 / 实施未 READY**。
- 版本边界：**CA-SL 1.6.0 是唯一新作者/产品版本**，没有旧解析器、兼容映射、迁移工具、双轨编译、旧 Build DTO、旧 Artifact / Bundle 或混合 Catalog。历史 v1alpha5 仅供只读审计，旧 Skill 必须按新格式重新编写/编译/发布。
- 设计入口：F02、F03.05、F04、F06、F08、F09、EC02，以及 [CA-SL 1.6.0 完整语言设计](../规范/CA-SL%201.6.0完整语言规范.md)与[版本规范](../规范/CA-SL语言基线与版本规范.md)；SR-004 仅消费正式 1.6.0 Assurance Bundle，SR-027 负责发布，SR-030 负责 Host Context Schema-only Package。SR-029 目标 Provider **3/3（含 Codec READ）**；Owner 两项旧 N1 Parser 必须由 Publisher 分别签认，移除时候选 22/22、改成纯业务 READ 保留两项时候选 24/24，均不得视为已发布最终合同。F06 T1/T2 严格隔离；Codec 契约见 SR-026 与中央 [Issue #113](https://github.com/odango-chan/ca-agent-next/issues/113)。生产端代码仅在中央设计 READY 且有目标仓实施授权后进行。
- 外部发行依赖：ca-skills 1.6.0 规范/机器标识；Owner/Provider 已正式签认的一对一 Package、Codec 3/3 与 Host Context Schema-only Package；Compiler 1.6.0-only 新 BuildRequest/BuildResult/Binding/Runtime Artifact 由 [Compiler #62](https://github.com/odango-chan/ca-skill-compiler/issues/62) 独立跟踪（#61 仅历史）；Studio、Agent 1.6.0 产品回归与 MAS Create→Modify→Release E2E。
- 验收与状态：SR-029/030 的中央设计评审不能代替正式 Publisher、可执行 Compiler、Golden、Bundle、真实 Codec/Owner E2E；当前外部发布与新版产品 E2E 仍 BLOCKED/NOT_RUN，不宣称 RELEASED/VERIFIED。
- 验收与状态：SR-029 的设计 AC 需独立审查；代码实施 Issue / 受测 SHA / Golden / 正式 Release / E2E 尚无 1.6.0 证据，不能宣称 READY / VERIFIED。

## IR-009

**OpenAMSM 3GPP OpenAPI 原版 Source Bundle、原生 OAS3 引用与 Skill 分阶段 Codec 消费**

3GPP SBI 标准来源只取 OpenAMSM 实际支持 / 构建使用的 OpenAPI 3.0 YAML 与明确选定消费根的完整可达 `$ref` 闭包。当前 `PostSmContexts.requestBody` → `jsonData` → `SmContextCreateData` 的选定闭包为四份原版 YAML / 102 个 Schema Component；只 lazy resolve 选定根，不要求复制全部 472 份 YAML 或 eager resolve 未选定 operation。ca-skills / SR-031 只做 byte-for-byte 原样代发布，不修改任何 YAML。**不要求 G.4 Adapter**：Plugin 原生消费 OpenAPI 3.0 operation / multipart；Compiler 对显式 pin 的 Source Bundle 中精确 `components/schemas` 直接引用并按 OAS3 Schema Object dialect 处理。Skill-owned `requestSchema` 根和本地 Schema 节点仍遵循 G.4；外部 OAS3 Schema 不投影、不重写。Plugin 必须将 `RefToBinaryData.contentId` 精确关联到 N1/N2/N2 Ext1 对应 multipart part 的 `Content-ID`；引用目标缺失、重复 ID、错槽和媒体类型不符时拒绝。未被 JSON 引用的 part 不得交给 Codec；额外 part 的拒绝 / 忽略由 ingress profile 明确规定。NAS / NGAP Codec Output Schema 由 ca-client-tools Provider 独立发布，不能由 SBI binary slot 推导。

IR-009 的目录扩展进一步明确：Schema Source Catalog 与 Capability Catalog 独立管理。3GPP 标准 Operation 使用锁定到 TS Release/version、源文件、method/path 或 callback expression、JSON Pointer 的直接标准引用。实现状态拆分为三个互不替代的维度：OpenAMSM source-side implementation、CA Client Tools operation-specific SBI client binding、Agent exposure。通用 SBI transport / Generic SBI Executor 只是基础设施，不等于逐项 Operation Binding；callback 对 outbound client 维度为 NOT_APPLICABLE。Standard Operation Binding Package 为 provider-neutral，分别 pin trusted implementation package 与 callable publishing package，二者可同可异；每个 standardRef 仍只绑定一个公开 Callable。CA Inventory Schema v2 必须保持 future-state extensible，不得把当前 Provider Catalog 版本、Binding 数量或 NOT_RUN 状态固化为 const，并需允许 AVAILABLE 与 runtimeEligible/callable 一致性。标准已定义但未实现的 Operation 仍进入目录，不能被调用；任一侧已实现但无正式 Runtime Binding 的 Operation 仍为 NOT_EXPOSED。3GPP 未定义或语义不等价于单一标准 Operation 的能力，由 OpenAMSM/MAS 自己发布。CA-SL 1.6.0 `Contract.capabilities[]` 可直接承载版本化 `3gpp:` 引用字符串；但现有 MAS Owner 1.6.0 `CapabilityContracts` Schema 限定 `^mas\.` 且固定 22 项，不能承载标准引用。SR-038 同时要求 3GPP 307/308 redirect 以 typed result 暴露 Location、禁止自动跟随；当前 Generic SBI Executor 尚未完成该行为。Compiler 仍使用同一个 Capability Link Resolver.

- 增量设计与分解：[SR-038](../SR/SR-038-3GPP标准Operation目录与OpenAMSM实现映射.md)；协作 Issue：[Next #177](https://github.com/odango-chan/ca-agent-next/issues/177)。其实现绑定包与 MAS Owner Package 分离，禁止同一 Callable 双重 Capability 身份。
- 已核实样本：OpenAMSM 2.8.0 / upstream commit `c27e1761ae09957a474cc2b0208d227cde64aabf`；`env-openamsm@owner-mas-1.6.0` snapshot `989e064cc02d4851d1e334a226bbcfd37524d5a3`；当前四文件 Source Bundle 共 53 个 Operation（40 Service Operation + 13 callback）；OpenAMSM source-side 静态分类 19/34（17/23 Service、2/11 callback），其中 Nsmf 16 项 static_audit_passed、Nnrf 仅 DeregisterNFInstance static_audit_passed、Namf 23 项 static_candidate；CA Client Tools 0/40 Service Operation production client binding，13 callback 对 outbound client 为 NOT_APPLICABLE。共享 h2c SBI Transport / Generic SBI Executor 已实现但 production genericSBI Binding 为 0；首批只读 Pilot 候选为 Nnrf_NFManagement.GetNFInstance；其 NFProfile 在 TS 29.510 本地定义，并通过 `$ref` 引用 TS 29.571 CommonData；需先补 307/308 typed redirect result。Inventory Schema v2 future-state regression 已通过 ca-schemas PR #2 R5。MAS Owner 1.6.0 保留 22/22 Owner-defined public Capability/Callable IDs；标准等价/扩展分类待逐项核验。Runtime/Agent exposure 验收仍 NOT_RUN.
- Provider 0xD1：ca-client-tools PR #48 已有 Provider 2.0.0-rc.1 `TEST_FIXTURE_ONLY` Package Candidate，Compiler /2 正式 Build/Verify、Provider Release 与 Host E2E 未通过；不得登记为正式 Provider Release。
- 目录记录的 public/internal/candidate visibility 和各来源版本独立；不合并 3GPP 原件、OpenAMSM patched/modified、CA overlay、MAS Owner Contract 或 Codec Output。

- 协作设计 Issue：[Next #47](https://github.com/odango-chan/ca-agent-next/issues/47)；仅中央设计，不授权外仓实施。
- 权威设计：[3GPP OpenAPI 原版引用与 Skill 分阶段消费](../设计说明书/EC01-3GPP公共Schema/3GPP公共Schema发布与Skill分阶段消费设计说明书.md)；关联 F02/F03.05/F06/F08/F09/EC02 与 CA-SL 1.6.0。
- 分解：[SR-031](../SR/SR-031-3GPP公共Schema-only-Publisher.md)（ca-skills 原版 Source Bundle）、[SR-038](../SR/SR-038-3GPP标准Operation目录与OpenAMSM实现映射.md)（Source/Operation Catalog 与实现映射）、[SR-010](../SR/SR-010-OpenAMSM%20工具插件与按需编解码集成.md)（Plugin 原生 OAS3 ingress）、[SR-013](../SR/SR-013-Compiler已检查when与发布产物.md)（Compiler OAS3 直接引用）、[SR-026](../SR/SR-026-Codec公开工具发布.md)（Provider NAS/NGAP Result）、[SR-027](../SR/SR-027-技能Bundle构建与发布.md)（固定依赖快照）。
- 已核实样本：OpenAMSM `dc83ccbf5be54dcc7112dd43ba95ea6fa5975550`；当前 `SmContextCreateData` 选定闭包包含 TS 29.502 V19.5.0 / info.version 1.4.0 / blob `3572be0315a782691ce8b5546b7bc1d5b22fcd64`、TS 29.571 V19.6.0 / info.version 1.6.1 / blob `e09e9bb4aef0cf24aee008da06b1ef0023475efb`、TS 29.510 V19.6.0 / info.version 1.4.1 / blob `59d115ee6c7f4854aa123ad0c4ff7112fa879d73`、TS 29.518 V19.6.0 / info.version 1.4.1 / blob `b695453dad07d1dd7b0d9a5ee28a80a71fee805d`；四个文件固定在同一 commit。静态遍历为 102 个 Schema Component，无未解析目标或循环；四文件 Operation 清单共 53 项（TS 29.502 16、29.510 14、29.518 23、29.571 0）。`info.version` 不等于 3GPP TS 版本。正式发行仍需 Owner 确认 source baseline。
- Skill 选择 T1 只能校验已到场 SBI / 归一化字段；NAS-only PDU Session Type / SSC mode 在已选 Procedure 的 Codec READ T2 才获得；0xD4 / N2 completion 只续跑原 Run，Codec Result 不能当 Owner Commit Proof。
- 验收：Source Lock 固定 commit / 四文件 Git blob / operation identity / 选定 requestBody 与 Schema Component roots / 引用闭包；原版逐字节匹配，不增加额外 per-file digest / package hash；OAS3 direct component refs 保留 dialect semantics，未选定 refs 不 eager resolve；Content-ID 与 N1/N2/N2 Ext1 part 精确匹配；未引用 part 不得交给 Codec，额外 part 拒绝 / 忽略策略由 ingress profile 明确规定；未支持语义 fail-closed。正式 Source Bundle / Compiler Resolver / Codec / 1.6.0 Bundle 缺失时相应产品 AC 保持 BLOCKED / NOT_RUN，不将原版代发布算作全系统 READY / VERIFIED。

## IR-010

**UE 意图交互与处理**

UE 将 UTF-8 自然语言意图经修改版 Open5GS AMF 转交给 CA Agent。首期只有一个业务 Intent file_transfer，通过五种 Operation（start、accept、reject、accelerate_accept、accelerate_reject）区分交互。根 Intent Understanding Skill 是普通 Skill，由可信入口 Event type 的 when 确定性选择；LLM 理解后才产生 IntentDraft 中的业务 Intent / Operation，未理解时不注入 Intent、不生成 ProducedGoal。Host 只校验结构、原文证据和 actor 来源，不查询“小王”等外部业务实体或网站状态；ProducedGoal 保留未解析 mention，由 F02 选择的业务 Skill 通过 Procedure 调用已准入 READ Tool 解析实体和查询权威传输状态。只有接收方已接受且明确同意加速、并由 Skill 通过权威 Tool 验证后，Agent 才委派 SR-036 准备最小额外 5GC 加速网络资源。网站先计算文件大小再启动分块上传，上传启动后弹窗通知；接受后网站普通传输与加速询问并行。Agent 不提供独立的网站上传启动操作、不计算文件大小 / 预计耗时、不发送通知、不准备普通基础网络、不处理文件字节；不执行 UE Registration。

- 协作设计 Issue：[Next #168](https://github.com/odango-chan/ca-agent-next/issues/168)（IR-010 / F10 五项 SR 的中央设计追踪；不代表目标仓实施授权）。
- 中央设计 PR：[Next #170](https://github.com/odango-chan/ca-agent-next/pull/170)（DRAFT；五项 SR 拆分与设计基线）。
- 功能设计：[F10 UE 意图交互与处理设计说明书](../设计说明书/F10-UE意图交互/UE意图交互与处理设计说明书.md)。
- 功能分解：F10.01 Ingress、F10.02 Intent Skill / ProducedGoal、F10.03 Host-governed Skill Delegation / F02 子 Skill 选择、F10.04 最小网络资源准备、F10.05 UE 响应语义与交付。
- 实施分解：
  - [SR-033](../SR/SR-033-AMF自定义IntentHandlerIngressPlugin.md)：唯一 AMF IntentHandler 入口、opaque-byte Event / Artifact 交接和响应传输；目标仓 ca-ngc-plugin 已创建但为空。
  - [SR-034](../SR/SR-034-UE自然语言意图理解与ProducedGoal契约.md)：唯一 file_transfer Intent + 五种 Operation；LLM 理解后才产生 IntentDraft；Host 只校验结构 / 证据 / actor 来源，实体 mention 保持 UNRESOLVED；业务 Skill 通过 READ Tool 解析；网站上传启动不是 Agent 操作。
  - [SR-035](../SR/SR-035-5GCIntent路由与Skill选择.md)：根 Intent Skill 与 ProducedGoal 后业务 Skill 均由同一个 F02 Resolver 的 when 确定性选择；业务 Skill 通过 READ Tool 解析外部实体 / 查询权威状态；目标设计中心 ca-agent-next，业务 Skill 作者源按已发布契约落实。
  - [SR-036](../SR/SR-036-5GC文件传输网络资源准备Skill.md)：CA-SL 1.6.0 仅为已接受且明确同意加速的接收方准备最小额外 5GC 加速网络资源；请求存在性、接收方关系和已接受状态由 Skill 通过权威 READ Tool 验证，Host 不查询。
  - [SR-037](../SR/SR-037-UE响应语义与Payload契约.md)：唯一 Intent 下五种 Operation 的 UE 业务响应状态、Payload Profile 与 Host Delivery；目标仓 ca-agent-next。
- 首期接口：仅 POST /intent/supi/{supi}，h2c prior-knowledge，application/octet-stream 原始 payload；业务请求 Profile 为 ue-intent/utf8-natural-language-v1。AMF / Plugin 不解码；Host 严格 UTF-8 解码后由 F02 绑定 Intent Skill，Skill 使用 F04 Model Loop 理解意图。
- 责任边界：AMF 只转发；Plugin 只做 ingress / 原始 bytes / response transport；Intent Skill 的模型只返回 IntentDraft；Host 只校验结构 / 证据 / actor 来源并发布 canonical ProducedGoal，不查询业务实体或网站状态；同一个 F02 Resolver 通过 when 选择根 Intent Skill 和业务 Skill；业务 Skill 通过 Procedure 调用已准入 READ Tool；SR-036 负责最小加速网络资源准备；SR-037 负责 UE 响应语义。IR-010 的两阶段 Skill 选择均为确定性 when，不调用 Routing LLM；Planning LLM 不默认调用；Runtime 仍执行已准入的确定性 Procedure。
- 首期排除：主动 UE Registration、普通基础网络资源准备、未经接收方明确同意的加速、网站文件大小 / 预计耗时计算、文件上传 / 下载 / 文件字节搬运、Agent 主动发送通知、普通传输控制、Gateway 生命周期、生产 Generic SBI Binding、真实 NF Multipart、TLS、OAuth2、服务发现，以及新增 Owner Receipt / Commit Proof / Reconcile 子系统。
- Tool 设计参考：仅作为 SR-036 能力盘点输入，不构成已冻结 Callable 清单或实施授权。复用现有 Interface Package / Provider / Owner / Observation；缺少具体能力时先记录缺口再决定是否新增 SR。
- 参考资料：ca-agent-demo#38（UE-initiated Registration）、#39（多接收方渐进准备）、#118（精确 Skill 选择与执行 PoC）仅作为参考证据，不替代 Next 设计或产品验收。
- 完成依据：唯一 file_transfer Intent 下五种 Operation 均有可验证的理解与处理结果；网站先计算大小再启动分块上传，上传启动后弹窗通知；接收方接受后网站普通分块传输与加速询问并行；仅明确同意且业务 Tool 验证通过的接收方进入 SR-036 可选加速网络准备；资源生效后网站将后续数据块应用到加速网络。文件数据面与通知由外部系统负责。Plugin 模块 PASS、Intent Skill Model PASS、Skill Delegation PASS、业务 Skill PASS 与系统 E2E PASS 分开记录。
- 当前状态：SR-033～SR-037 均 DRAFT；本轮只完成中央 SR 拆分，不创建目标仓实施 Issue，不授权产品代码实施；产品验收 NOT_RUN。
**IR-010 CA-SL 1.6.0 作者边界与业务 READ 依赖（2026-11-30）：**已发布的 CA-SL 1.6.0 §6 只允许 precondition / operation / observation / postcondition，Operation 仅可执行业务 Capability 或纯本地 Script，禁止嵌套 Procedure / Skill Call、wait/await 或随意 return Node。File Transfer Business Skill 通过已准入 READ Tool 查询“小王”与网站传输请求，正常 Skill Result 回复 Host；Host 验证业务 Result 的可信 Runtime 来源后，才使用同一个 F02 Resolver 在精确后继范围顺序启动 SR-036。业务 Skill 已终结，不待恢复。当前 F03.05 盘点的 SMF Context / NF Metrics READ 不能代替目录/文件网站的权威 READ；需要正式 Owner / Provider Schema、Capability↔Callable 严格一对一发布身份。业务 Skill 的 Result projection，以及 F02 内部 ProducedGoal typed input 和 CA-SL 1.6.0 §9 `input` 当前规范化 Event payload 的兼容性，是两项 P1 待核对；INV-01～20 均仅为设计验收矩阵，产品 NOT_RUN。

**IR-010 Host Goal 与 CA-SL G.4 Schema Profile 分离（2026-11-30）：**Host canonical ProducedGoal 使用完整 JSON Schema Draft 2020-12，具有 `$defs` / `oneOf` / `pattern`，不能直接当成正式 CA-SL 1.6.0 本地 G.4 `requestSchema`。F02 只可消费 Host 校验 Goal 后生成的最小只读选择投影 `{intent, operation}`，由目标 Skill 自有的封闭 G.4 `schemas/*.schema.yaml` 定义；完整 Goal/mention/actor provenance 通过正式 Host Context Schema-only 契约及 `Procedure.inputs → context.*` 最小授权投影进入执行期。**最小 Schema 形状合法不等于内部 ProducedGoal 值已被正式 Publisher / Compiler / Runtime 绑定给 `when.input`**，后者与已验证 Procedure Result projection 仍是 SR-035 的两项 P1；不得构造第二个外部 Event 或悄然修改 CA-SL 1.6.0。权威设计见 SR-035 v0.6.0、F02 v0.4.12、SR-034 v0.9.0、F10 v0.4.10。

**IR-010 Skill Result 返回决议（2026-11-30）：**Skill 的正常结果通过发起该 Skill Invocation 的同一个 Request 直接返回调用方；根 Intent Skill 返回 IntentDraft 给 Host 校验后才形成 ProducedGoal，业务 Skill / SR-036 返回 Host 或父 Skill。最外层 AMF/UE Request 仍由 Host 通过 F05/SR-037 履行唯一 response obligation。Skill Result 不是 Action Proposal，也不新增独立结果通道；SR-002 早期 ModelProposal-only API 不代表完整调用返回已实施。原新增 Skill Result 通道的 P1 设计要求取消，但 Invocation 的真实接入与回归验收保持 NOT_RUN。SR-035 已将父子委派固定为 Host 普通 Child Skill Request/Result，经同一 F02 Resolver 于精确 child candidate scope 选择；不采用 host.skill.delegate system Capability、ModelProposal Action 包装或第二套 Router；INV-01～INV-16 为待执行验收矩阵。

**IR-010 独立复评整改（2026-12-01，PR #170）：**按独立复评 #6128570142 完成七项文档整改：① Operation 统一为 `start` / `accept` / `reject` / `accelerate_accept` / `accelerate_reject`，同步 IR-010、SR-034～SR-037、F10、三个 Schema、fixtures 与 when 示例；② SR-033 冻结可执行 Manifest、requestSchema / responseSchema、两个 Artifact slot、完整 normalized Event、`externalRequestId` 省略规则与二进制 `delivery.dispatch` 映射；③ SR-033 明确断连只释放本地 waiter、Host Run 继续、迟到 Delivery 丢弃回 `unknown` 且禁止重放；④ 空请求体按 F05 确定性拒绝（HTTP 400、无 Event / Run），`required` 不等于 `allow-empty`；⑤ SR-037 交付版本化响应 Schema、UTF-8 JSON Profile / 媒体类型、五种 Operation outcome 映射、receiver 级加速结果、Host Result → UE Response 映射与 10 正 / 10 反 fixtures；⑥ SR-035 以 ca-skills `ca-sl-1.6.0`（`ce6301f`）、Compiler `/2`、Runtime 固定契约复核，两项接口 P1 为 **NOT DEFINED / BLOCKED_EXTERNAL_INPUT**，用户目录与网站 READ Tool 为 **NOT PUBLISHED / MISSING_PUBLISHED_READ_CONTRACT**，不虚构 Capability / Callable ID；⑦ 修复本册被转义的字面换行序列、被空行拆断的修订表与 0.1.51 五列行。以上仅为设计整改，SR-033～SR-037 仍 DRAFT；INV / AC 产品证据 NOT_RUN。
## 修订记录

| 日期 | 版本 | 修订者/模型 | 章节 | 修改内容 | 原因 | 关联 |
|---|---|---|---|---|---|---|
| 2026-11-25 | 0.1.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 登记五项 IR 及其实施分解 | 建立双向需求追踪 | SR-001～SR-011 |
| 2026-11-25 | 0.1.1 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 更新 EC02 归档与追踪 | 对齐中央设计及 Compiler #61 | SR-012 |
| 2026-11-25 | 0.1.2 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | Codex 登记 Compiler 实施 SR | 对齐跨仓实施门槛 | SR-013 |
| 2026-11-25 | 0.1.2 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | Codex / GPT-6 · IR-006 · 登记十项分仓 SR | 跨仓设计移交 | IR-006 |
| 2026-11-25 | 0.1.3 | GPT-6.2（ChatGPT） | IR-003 | 明确 Compiler #61 为外部实现 Issue、Next #14 为文档刷新 Issue；不改变 SR-004/005/006 的消费端职责 | 区分外部实现和中央设计治理 | Issue #14、SR-013、Compiler #61 |
| 2026-11-25 | 0.1.4 | GPT-6.2（ChatGPT） | IR-003 | 登记 PR #16 为中央设计 Draft PR，明确不计入产品实施 | 使需求、设计 PR 和实施 Issue 状态一致 | Issue #14、PR #16、Compiler #61 |
| 2026-11-25 | 0.1.5 | GPT-6.2（ChatGPT） | IR-006 | 登记 Host Context Interface Package Publisher 独立需求 SR-024，并保留 SR-020 的参考宿主审计职责 | 修复 SR ID 冲突，保持 IR→SR 一对多追踪 | IR-006；SR-020、SR-024 |
| 2026-11-26 | 0.1.6 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 修复 IR-006 缺 SR-025 并登记 SR-026/027 | 对齐跨仓实现与独立复验 | Issue #12 |
| 2026-11-26 | 0.1.7 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | IR-002 登记 SR-002 设计修订 Issue #19，并明确其不代表实施授权 | 补齐需求到设计修订的协作追踪 | Issue #19；SR-002 |
| 2026-11-26 | 0.1.8 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 回填 SR-002 设计 PR #20 的 Draft 状态和恢复分支目标 | 保持需求、Issue、PR 追踪闭合 | Issue #19；PR #20 |
| 2026-11-26 | 0.1.9 | GPT-6.2（ChatGPT） | IR-002 | 明确 Issue #19/#20 仅跟踪 SR-002 设计修订，并与实施 Issue 分离 | 避免将设计评审追踪误读为代码实施授权，保持 IR→SR→Issue→PR 关系清晰 | IR-002；SR-002；Issue #19；PR #20 |
| 2026-11-26 | 0.1.10 | GPT-6.2（ChatGPT） | IR-002 | 明确 Issue #19/#20 仅跟踪 SR-002 设计修订，并与实施 Issue 分离。 | 避免将设计评审追踪误读为代码实施授权，保持 IR→SR→Issue→PR 关系清晰。 | IR-002；SR-002；Issue #19；PR #20 |
| 2026-11-26 | 0.1.11 | GPT-6.2（ChatGPT） | IR-002 | 将 SR-002 设计 PR #20 状态同步为 Ready for review，并继续明确 Issue #19 非实施 Issue。 | 使需求登记与 GitHub 评审状态一致，不产生提前实施授权。 | IR-002；Issue #19；PR #20 |
| 2026-11-26 | 0.1.12 | GPT-6.2（ChatGPT） | IR-002 | 同步 SR-002 v0.2.6、Acceptance v0.3.7 与 PR #20 Ready for review 状态 | 使需求登记、设计修订追踪和验收版本一致，同时保持实施 Issue 未创建 | IR-002；SR-002；Issue #19；PR #20 |
| 2026-11-26 | 0.1.13 | GPT-6.2（ChatGPT） | IR-002 | 同步 SR-002 独立设计评审 APPROVE_FOR_READY 与 READY 状态，并登记治理 Issue #21；模块 AC 和系统 EX 继续 NOT_RUN。 | 区分设计、治理和后续代码实施追踪，避免把设计 Issue 当作实施授权。 | IR-002；SR-002；SR-003；Issue #19；Issue #21；PR #20 |
| 2026-11-26 | 0.1.14 | GPT-6.2（ChatGPT） | IR-002 | 登记 SR-002 READY 后创建的独立实施 Issue #22，并明确 Issue #19/#21 分别承担设计和治理追踪。 | 完成需求到实施任务的追踪链，防止误用设计 Issue。 | IR-002；SR-002；Issue #19；Issue #21；Issue #22；PR #20 |
| 2026-11-26 | 0.1.15 | GPT-6.2（ChatGPT） | IR-002 | 同步 SR-002 实施 PR #23 合并、AC-002-01～08 PASS、SR-002 VERIFIED，以及设计/治理 Issue #19/#21 的关闭状态；保留 SR-003 DRAFT 与 EX-01 NOT_RUN。 | 使 IR-002 的完成状态反映已完成模块和剩余模块，不把单个 SR VERIFIED 或模块 AC PASS 误报为 IR 整体完成。 | Issue #22；PR #20；PR #23；SR-002 v0.2.10；SR-003 v0.2.7 |
| 2026-11-26 | 0.1.16 | GPT-6.2（ChatGPT） | IR-001、IR-007 | 刷新 SR-001 当前 PR/验收边界，并登记 Python 工程工具链与 uv 环境管理需求 | 修正 G01 §11.8 过期状态，建立 Python 工具链需求到 G02/SR-028 的追踪 | Issue #35；PR #32；SR-001；SR-028 |
| 2026-11-26 | 0.1.17 | GPT-6.2（ChatGPT） | IR-007 | 将 G02 设计引用更新至 v0.1.1，明确 SR-028 命令只在 PR #32 集成后可用 | 保持 IR、G02 和 SR-028 使用同一最新设计版本与阶段依赖 | Issue #35；G02 v0.1.1；SR-028 v0.1.1 |
| 2026-11-26 | 0.1.18 | GPT-6.2（ChatGPT） | IR-001 | 回填 SR-001 最终 78 项测试、AC-REV-01～10 PASS 与真实 Workflow/Artifact 证据；保留 PR OPEN 的集成门禁 | 两个独立复核 BLOCKER 已修复，但未合并前不把需求标记完成 | Issue #27；PR #32；Run 45791388839；SR-001 v0.3.8 |
| 2026-11-26 | 0.1.19 | GPT-6.2（ChatGPT） | IR-001 | 回填 SR-001 最终 80 项测试、代码块/注释/重复声明反例与 Run 45793336377；保留 PR OPEN 的集成门禁 | 将最新代码 HEAD、测试与 Artifact 证据同步至需求登记册，不把验收 PASS 误报为已集成 | Issue #27；PR #32；Run 45793336377；SR-001 v0.3.9 |
| 2026-11-26 | 0.1.20 | GPT-6.2（ChatGPT） | IR-007 | 将 G02/SR-028 引用升级到 v0.1.2，记录精确 Python 文件内容、setup-uv 配置和可复现边界 | 使需求登记册指向最新可执行设计基线 | Issue #35；G02 v0.1.2；SR-028 v0.1.2 |
| 2026-11-26 | 0.1.21 | GPT-6.2（ChatGPT） | IR-001 | 根据 PR #32 合并、80 项测试及 AC 证据更新 SR-001 完成依据 | 此前 PR OPEN 的历史状态已过期 | Issue #27；PR #32；PR #36 |
| 2026-11-26 | 0.1.22 | GPT-6.2（ChatGPT） | IR-002、IR-006 | 回填 SR-003 设计 READY / 实施 IN_PROGRESS 及 PR #34 本地模块 AC 证据；回填 SR-024 PR #253 合并、Issue #252 关闭和 VERIFIED 状态 | 修正需求登记册中 SR-003 DRAFT、SR-024 未记录实施结果的过期状态；不把未合并 PR 或 SKIPPED checks 误报为已集成/CI PASS | Issue #12、#28；SR-003；SR-024；PR #34；ca-agent-demo #252/#253 |
| 2026-11-26 | 0.1.23 | GPT-6.2（ChatGPT） | IR-002、IR-006 | 回填 PR #34 MERGED 到恢复分支及 merge-commit post-merge NOT_RUN；回填 SR-025 READY 和 ca-client-tools #43 OPEN；保持 3 VERIFIED / 2 READY / 1 IMPLEMENTED / 21 DRAFT | 使 IR→SR→Issue 链与当时分支快照一致；该统计不覆盖随后恢复分支合入的 SR-003 VERIFIED 状态 | Issue #12、#28；IR-002、IR-006；SR-003、SR-024、SR-025；PR #34；ca-client-tools #43 |
| 2026-11-27 | 0.1.24 | GPT-6.2（ChatGPT） | IR-002、IR-006 | 按恢复分支最新 SR-003 v0.3.11 回填模块 VERIFIED 与双平台 CI；保留系统 EX NOT_RUN；确认 SR-025 READY / ca-client-tools #43 OPEN | 合并 refresh 分支状态时保留 PR #41/#42 后续证据，不把旧 SR-003 IN_PROGRESS 快照带入当前需求登记册 | Issue #53；Issue #12；SR-003、SR-024、SR-025；PR #34/#41/#42；ca-client-tools #43 |
| 2026-11-27 | 0.1.25 | GPT-6.2（ChatGPT） | IR-006 | 将 SR-025 设计依据更新为 v0.1.9；保留其 READY 与 ca-client-tools #43 OPEN 边界 | 使 IR→SR→目标仓实施入口指向本轮修订后的权威 SR，不把 Publisher 设计 READY 误报为已实施 | Issue #53；IR-006；SR-025 v0.1.9；ca-client-tools #43 |
| 2026-11-27 | 0.1.26 | GPT-6.2（ChatGPT） | IR-006 | 将 SR-025 当前权威版本入口更新为 v0.1.10 | 保证需求登记册指向最新 READY Publisher 设计版本，保留 ca-client-tools #43 OPEN 的实施边界 | Issue #53；IR-006；SR-025 v0.1.10；ca-client-tools #43 |
| 2026-11-27 | 0.1.27 | GPT-6.2（ChatGPT） | IR-006 | 将 SR-025 当前权威版本入口更新为 v0.1.11 | 保持需求登记册与最新 READY Publisher 设计及 F09 v0.3.13 依据一致；ca-client-tools #43 仍 OPEN，Publisher 尚未实施 | Issue #53；IR-006；SR-025 v0.1.11；F09 v0.3.13；ca-client-tools #43 |
| 2026-11-26 | 0.1.23-pr44 | GPT-6.2（ChatGPT） | IR-003 | 登记 SR-004 独立设计 readiness Issue #43 | 使 Skill 导入与 Compiler/Bundle 依赖有单独的设计审查入口 | Issue #43；SR-004；SR-013；SR-027 |
| 2026-11-26 | 0.1.24-pr44 | GPT-6.2（ChatGPT） | IR-003、修订记录 | 登记 Issue #40 的 CA-SL 1.6.0 单版本无兼容/迁移裁决，要求 SR-004 只消费新 Bundle | 避免 IR-003 上游仍允许旧 Assurance 运行输入 | Issue #40/#43；SR-004；SR-029 |
| 2026-11-27 | 0.1.28 | Codex | 整合 | IR-003 的 SR-004 设计与 IR-006 的 Publisher 记录 | 对齐 #54 恢复基线与 #44 导入设计 | Issue #40、#43；PR #44 |
| 2026-11-27 | 0.1.29 | GPT-6.2（ChatGPT） | IR-008、修订记录 | 整合 1.6.0-only Capability-first 设计与最新恢复基线；设计待评审，实施/发布 NOT_RUN | 整合 PR #45 的 CA-SL 1.6.0 Capability-first 设计与恢复分支最新状态，避免回滚已合入的 #44 及后续基线。 | Issue #12/#40/#43；PR #44/#45 |
| 2026-11-28 | 0.1.30 | GPT-6.2（ChatGPT） | IR-003、IR-008 | 将 1.6.0 Compiler 实施入口统一指向 Compiler #62，保留 #61 的 v1alpha5 历史范围。 | 避免将 v1alpha5 历史 Issue 误作 1.6.0-only 实施和验收依据。 | Issue #40/#62；SR-013；PR #45 |
| 2026-11-28 | 0.1.31 | GPT-6（ChatGPT） | IR-008、修订记录 | 回链 SR-029 Provider Codec 3/3 与 Owner Parser 待签认、F06 T1/T2、Next #113 | 建立第六轮 R6-P1-01 的跨仓治理入口，设计授权不外溢为外仓实施 | Issue #40/#113；PR #45 |
| 2026-11-27 | 0.1.28 | Codex / GPT-6 | IR-002/007 | 更新模块验证状态及 G02 入口 | 落实 PR #46 第二轮独立评审 | Issue #12，PR #46 |
| 2026-11-26 | 0.1.26 | GPT-6（ChatGPT） | 1.6.0 Host Context Publisher / 依赖边界 | 将 Host Context 1.6.0 Schema-only Publisher 纳入 IR-006/IR-008，区分 SR-024 历史 VERIFIED 与 SR-030 新需求 | 避免旧 Development Package 被误认为新版正式输入 | Issue #12/#40；IR-006/008；SR-030 |
| 2026-11-26 | 0.1.27 | GPT-6（ChatGPT） | IR-006/IR-008、修订记录 | 同步 SR-030 新版 Host Context 1.6.0 Schema-only Publisher 需求与 SR-024 历史 v1alpha5 Publisher 边界 | 使 IR→SR 追踪明确区分旧版已验证证据和新版待评审需求 | Issue #12/#40；IR-006/008；SR-024、SR-030；PR #46 |
| 2026-11-27 | PR46-0.1.28（历史分支） | Codex / GPT-6 | IR-002/007 | 第二维分支曾回填 SR-003/G02 模块与恢复状态，当前以本次合并快照为准 | 保留 #46 原修订溯源，不覆盖恢复分支旧结论 | Issue #12；PR #46 |
| 2026-11-28 | 0.1.32 | GPT-6（ChatGPT） | IR-002/006/008、修订记录 | 三方整合 #45 与 #46：修复 1.6.0/Compiler #62、SR-030、Provider 3/3、Owner Parser 22/22 或 24/24 条件发布，核对 SR-028 第七轮设计/候选产品证据分层 | 保持 8 IR 的准确版本边界与三方历史 | Issue #12；#40；#113；PR #45；#46 |
| 2026-11-28 | 0.1.33 | GLM-5.3（DeepSeek Harness） | 修订记录 | 合并被空行拆断的孤儿修订表段为单一连续表格，不改变任何历史行内容 | 修复 R8-09 同类 Markdown 渲染断裂，保证修订数据完整可见 | Issue #12；PR #46；Review #6095143611 |
| 2026-11-27 | 0.1.34 | ChatGPT / GPT-6 | IR-009 | 登记公共 3GPP Schema-only、选择期与执行期 Codec 输入来源并分解 SR-031 等跨仓任务 | 关闭 Create 选择前解码的架构与追踪断点 | Issue #47；SR-031/026/010/013/027 |
| 2026-11-27 | 0.1.35 | ChatGPT / GPT-6 | IR-009 | 冻结 OpenAMSM 版本作为唯一来源与 YAML 字节原样代发布；将可选 G.4 Adapter 和 Codec Output 分离 | 明确仅代为发布、不改 3GPP YAML 的最新要求 | Issue #47；SR-031 |
| 2026-11-27 | 0.1.36 | ChatGPT / GPT-6.2 | IR-009 | 撤销强制 G.4 Adapter；登记 OAS3 原生 operation / Schema Component 消费、OpenAMSM 标准版本与 blob 样本、NAS/NGAP 原生来源及 Compiler dialect-aware Resolver | 依据实际源文件核查，避免投影和标准影子副本 | Issue #47；SR-031/010/013/026/027 |
| 2026-11-27 | 0.1.37 | ChatGPT / GPT-6.2 | IR-009 | 补齐 PostSmContexts 四文件 / 102 Component 选定闭包、lazy refs、Content-ID 与 N1/N2/N2 Ext1 slot 映射及不新增 digest 的 Source Lock | 按原版 OpenAMSM 源递归核查，关闭漏锁引用和 multipart 错配风险 | Issue #47；SR-031/010/013/027；EC01/EC02 |
| 2026-11-27 | 0.1.38 | ChatGPT / GPT-6.2 | IR-009 | 明确未被 JSON 引用的 MIME part 不交 Codec，额外 part 策略归 ingress profile | 保持原版 OpenAPI Schema 语义，不把额外 part 一概判为非法 | Issue #47；SR-010/031；EC01/F06 |
| 2026-11-27 | 0.1.39 | ChatGPT / GPT-6.2 | IR-009 | 在 Source Lock 验收摘要中加入 operation identity / selected Schema Component roots，并明确未引用 part 的 Codec 隔离 | 避免 Lock 只锁 requestBody 而未锁精确引用根，也避免额外 MIME part 被误判 | Issue #47；SR-010/031；EC01/F06/F09 |
| 2026-11-28 | 0.1.40 | GPT-6.2（ChatGPT） | IR-008、修订记录 | 纳入 SR-032 作者规范与 Node 设计追踪，记录 PR #52 独立复评结论和 PR #115 集成边界 | 将共享 Package 资源、Script Registry、Host Resource Read / Script Runner 纳入 IR-008 需求追踪，同时区分设计评审与产品实施 | Issue #49；IR-008；SR-032；PR #52/#115；Review #6089893779 |
| 2026-11-28 | 0.1.41 | GPT-6.2（ChatGPT） | IR-007、修订记录 | 将 IR-007 的 SR-028 状态更新为 IN_PROGRESS，绑定 Issue #96/#111/#50 和 PR #115 唯一集成候选，加入共享基线规范入口 | 消除 DRAFT/无实施 Issue 的过期记录，准确区分候选 IMPLEMENTED 与 mainline VERIFIED | Issue #50/#96/#111；SR-028；G02；PR #97/#99/#112/#115 |
| 2026-11-28 | 0.1.42 | GPT-6.2（ChatGPT） | IR-007、修订记录 | 更新 G02 v0.2.12，并关联 #99 IMPLEMENTED 证据、#112 P2 独立复评、#97 READY 状态审计与 #115 双平台 271/271 重跑 | 将设计 READY、候选 IMPLEMENTED 与 mainline IN_PROGRESS 分层，避免回填状态代替实施证据 | Issue #50/#96/#111；IR-007；SR-028；G02；PR #97/#99/#112/#115 |
| 2026-11-28 | 0.1.43 | GPT-6.2（ChatGPT） | IR-007、修订记录 | 将 IR-007 的 G02 版本指针更新至 v0.2.13，并与 SR-028 v0.2.15 当前状态保持一致 | 防止 IR 总登记册继续指向过期设计说明书版本 | Issue #50/#96/#111；IR-007；SR-028 v0.2.15；G02 v0.2.13 |
| 2026-11-30 | 0.1.44 | GPT-6.2（ChatGPT） | IR-010、修订记录 | 新增 UE 意图交互与处理需求，建立 F10 功能树并关联 SR-033 / Next #168；明确 AMF 转发、Skill 处理、可选 OpenAMSM 下游和二进制响应闭环 | 将 UE 意图作为独立业务能力登记，而不是 OpenAMSM SBI 的子场景 | Issue #168；F10；SR-033 |
| 2026-11-30 | 0.1.45 | GPT-6.2（ChatGPT） | IR-010 | 冻结首期 UTF-8 自然语言 Payload Profile，明确 F04 Host / Agent Model Loop 使用 LLM 形成结构化 Intent / Goal，AMF 与 Plugin 继续 opaque-byte 透传 | 将用户确认的文本输入和 LLM 意图理解要求纳入正式 IR 基线 | Issue #168；PR #170；F10.02；SR-033 |
| 2026-11-30 | 0.1.46 | GPT-6.2（ChatGPT） | IR-010 | 将 F10 拆分为 SR-033～SR-037；冻结首期为 5GC 大文件传输最小网络资源准备，排除 UE Registration、QoS 加速和文件下载；明确各 SR 目标仓与设计 / 实施边界 | 用户确认先拆分方案、逐项开展设计；避免将早期 Tool 参考和旧 Skill 流程误作首期契约 | Issue #168；PR #170；SR-033～SR-037 |
| 2026-11-30 | 0.1.47 | GPT-6.2（ChatGPT） | IR-010 | 将 Intent LLM 统一为普通 Intent Skill，并将子 Skill 委派统一交由 Host / F02 Resolver 管理；初版 Goal handoff 后由 0.1.50 进一步明确 IntentDraft → Host 校验 → canonical ProducedGoal | 用户明确 Intent LLM 本身是 Skill，Skill 可以引入另一个 Skill；后续进一步分清模型草稿与 Host 可信 Goal | Issue #168/#174；F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.1.48 | GPT-6.2（ChatGPT） | IR-010 | 明确 F02 先依据可信入口 Event type 确定性选择 Intent Skill，选中后再加载完整 SKILL.md 并理解自然语言 | 固定根 Skill 入口选择与按需加载顺序，避免路由前加载全部 Skill 内容或让 Plugin 解析 opaque payload | Issue #174；F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.1.49 | GPT-6.2（ChatGPT） | IR-010 | 将 sender SUPI 与 ProducedGoal 分离：Goal 只保留 current_requesting_ue 逻辑引用，实际 SUPI 由 Host-owned Context 最小授权传给业务 Skill | 避免敏感身份标识进入模型输入或业务 Goal | Issue #174；SR-034/035；F05；F10；PR #170 |
| 2026-11-30 | 0.1.50 | GPT-6.2（ChatGPT） | IR-010 | 明确 Intent Skill 模型只返回 IntentDraft，Host 校验后构造 canonical ProducedGoal，再通过唯一 F02 Resolver 委派；登记 F01/F04 Skill Result 返回边界待冻结 | 固定 Goal 发布权与 F02 子 Skill 选择输入，避免模型输出直接驱动执行 | Issue #174；F01/F04；F02；F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.1.51 | 未记录（历史资料未提供） | IR-010 | 补充历史决策说明：Intent Skill 统一抽象后，Goal 发布权进一步明确归 Host；模型只返回 IntentDraft，Host 校验后生成 canonical ProducedGoal | 保持 IR 历史记录与当前 SR-034 / F10 责任边界一致 | Issue #174；F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.1.52 | GPT-6.2（ChatGPT） | IR-010 | 将首期业务更新为三种 Intent 家族，明确 transfer.start、上传 / 接收方交互并行、逐接收方接受与可选加速、普通传输不等待加速；同步 SR-034～SR-037 边界 | 对齐用户确认的完整首期交互，同时保持 Agent 只负责网络侧协同 | Issue #174；F10；SR-034～SR-037；PR #170 |
| 2026-11-30 | 0.1.53 | GPT-6.2（ChatGPT） | IR-010 | 将网站确定为文件业务流程 Owner；撤回 Agent transfer.start；SR-036 收缩为接收方明确同意后的可选加速网络资源准备 | 对齐网站先算大小再上传、上传后弹窗、接受后普通分块传输并同步询问加速的实际时序 | Issue #174；F10 v0.4.0；SR-034～SR-037；PR #170 |
| 2026-11-30 | 0.1.54 | GPT-6.2（ChatGPT） | IR-010 | 明确 SR-036 只在已接受且明确同意加速后执行；普通基础网络不进入 SR-036；Registration 只在加速 Callable 契约要求时只读核验 | 避免把旧 Skill 的 UE Registration 前置流程和普通网络准备照搬进首期 | Issue #174；F10 v0.4.1；SR-034～SR-037；PR #170 |
| 2026-11-30 | 0.1.55 | GPT-6.2（ChatGPT） | IR-010 | 明确加速 Intent 由接收者经现有 Intent ingress 提交，网站只负责弹窗询问；Agent 结果走既有 UE 响应路径，不假设网站直接回调 Host | 避免在网站与 Agent 之间凭空新增直接 API / 回调 | Issue #174；F10 v0.4.2；SR-034～SR-037；PR #170 |
| 2026-11-30 | 0.1.56 | GPT-6.2（ChatGPT） | IR-010、修订记录 | 将三种 Intent 家族收敛为唯一 file_transfer + 五种 Operation；根 Skill 使用可信 Event type 的 when；Host 不解析外部实体，业务 Skill 通过 READ Tool 解析“小王”并查询业务状态 | 修正 Host 业务信息不可见却被要求校验 / 查询的架构错误；明确 LLM 未理解时不注入 Intent、不产生 Goal | Issue #168/#174；F02；F10；SR-033～SR-037；PR #170 |
| 2026-11-30 | 0.1.57 | GPT-6.2（ChatGPT） | IR-010 Skill Result 返回方案、版本索引与状态 | Skill Result 直接回复原 Skill Request，取消独立 Result 通道 P1；区分内部 IntentDraft、业务 Skill Result 和 UE 最终 Response，保留现有接口实测门槛 | 按最新用户裁定收敛设计，不虚报完整 Invocation 已实施或产品已验收 | IR-010；F01/F04/F10；SR-034/035/037；PR #170 |
| 2026-11-30 | 0.1.58 | GPT-6.2（ChatGPT） | IR-010 Request/Result 与 SR-035 版本同步 | 委派使用 Host 普通 Child Skill Request/Result；INV-01～16 仍待测试；不创建 Action 包装 | 明确设计契约不代表 Host Invocation 产品实现通过 | IR-010；F01/F02/F04/F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.1.59 | GPT-6.2（ChatGPT） | IR-010 CA-SL 作者语法 / 网站 READ 业务依赖、修订记录 | 纠正旧子 Skill 嵌套调用假设：Host 在已结束业务 Skill 的 Result 后顺序启动 SR-036；用户目录/网站状态必须是已发布 READ Tool，不可由 Host 查询；列出两项 P1 和 INV-01～20 | 遵循已发布 CA-SL 1.6.0，无新 return/delegate/wait Node，产品验收未执行 | IR-010；F01/F02/F03.05/F10；SR-034～SR-037；PR #170 |
| 2026-11-30 | 0.1.60 | GPT-6.2（ChatGPT） | IR-010 Goal / G.4 选择投影与 Host Context | Host ProducedGoal 完整 Draft 2020-12 Schema 不直接作为 CA-SL 1.6.0 G.4 requestSchema；F02 仅使用 intent+operation 最小投影，业务执行数据另经 Host Context；内部 when 输入来源和 Result projection 仍 P1 | 避免把静态 G.4 类型合法误报为 Runtime/Compiler 互操作通过 | IR-010；SR-030/034/035；F01/F02/F10；PR #170 |
| 2026-12-01 | 0.1.61 | GPT-6.2（ChatGPT） | IR-009 / SR-038 | 增加 Schema Source Catalog 与 3GPP Standard Operation Catalog；明确标准直接引用、实现/Agent 暴露分离、MAS Owner-defined IDs（标准等价/扩展分类待核验）与 Provider Candidate 边界 | 将 3GPP 标准库、OpenAMSM 实现和自有扩展分开管理，防止版本混用及误报可调用 | Issue #177；SR-038；SR-031/025/026/027；ca-client-tools PR #48 |
| 2026-12-01 | 0.1.62 | GPT-6.2（ChatGPT） | IR-009 / SR-038 | 补充 CA-SL `Contract.capabilities[]` 可承载标准引用、MAS Owner 1.6.0 `^mas\.` 限制、独立 Standard Operation Binding Package 与单一 Link Resolver 约束 | 保护现有 MAS Owner 1.6.0 契约，避免标准引用进入错误的 Owner namespace 或造成 Callable 双重绑定 | Issue #177；SR-038；CA-SL Contract Schema Blob `d3521f4`；MAS CapabilityContracts Schema Blob `3a6a904e` |

| 2026-12-01 | 0.1.63 | GPT-6.2（ChatGPT） | IR-009 / SR-038 Operation inventory | 将标准操作样本从 TS 29.502 单文件 16 项扩展为当前四文件 Source Bundle 53 项；同步 18/35 初步实现候选与 40/13 Service/Callback 分类 | 让中央需求覆盖当前 Source Catalog 的完整 Operation 范围，避免误将 16 项作为全部 3GPP 操作 | Issue #177；SR-038 v0.1.6；TS29510/29518 Blob；PR #184 |

| 2026-12-01 | 0.1.64 | GPT-6.2（ChatGPT） | IR-009 / SR-038 MAS classification | 将 MAS Owner 22/22 从 Owner 扩展结论修正为 Owner-defined IDs、标准等价/扩展分类待逐项核验；同步 AC-038-11 | 避免未覆盖所有相关 3GPP TS 时先验认定 MAS 能力均为扩展 | Issue #177；SR-038 v0.1.7；PR #184 |
| 2026-12-01 | 0.1.65 | GPT-6.2（ChatGPT） | IR-009 / SR-038 implementation axes | 将 OpenAMSM source-side implementation、CA Client Tools operation-specific SBI client binding、Agent exposure 分为三个维度；同步 OpenAMSM 19/34、CA Client Tools 0/40 和 13 callback N/A 基线 | 避免将服务端实现、通用 SBI Executor 与逐项客户端 Binding 混为一谈 | Issue #177；SR-038 v0.1.8；ca-schemas PR #2 R4 |
| 2026-12-01 | 0.1.66 | GPT-6.2（ChatGPT） | IR-009 / SR-038 provider-neutral binding | 明确 implementation package 与 callable publishing package 可分离；对齐 Nsmf 16 项 static_audit_passed 的实际 Inventory；登记 GetNFInstance 只读 Pilot 和 307/308 redirect 前置条件 | 避免将 Client Tools Callable 误归属 OpenAMSM，并避免 3GPP redirect 被误判为协议错误 | Issue #177；SR-038 v0.1.9；ca-schemas PR #2 R4；ca-client-tools@950067ba |
| 2026-12-01 | 0.1.67 | GPT-6.2（ChatGPT） | IR-009 / SR-038 Inventory future-state | 同步 ca-schemas PR #2 R5：Inventory Schema v2 可表示未来 Binding 与 AVAILABLE；纠正 GetNFInstance NFProfile 本地定义及 CommonData 跨文件引用 | 避免快照常量锁死未来实施，准确描述首批 Pilot 的 Schema 闭包 | Issue #177；SR-038 v0.1.10；ca-schemas PR #2 R5 |
| 2026-12-01 | 0.1.68 | DeepSeek Harness（lead） | IR-010、修订记录 | 回填 PR #170 独立复评整改：Operation 统一、SR-033 Event/Manifest/二进制 Delivery/断连/空 Body、SR-037 响应 Schema 与 fixtures、SR-035 已发布契约阻塞、本册 Markdown/修订表修复 | 关闭 P0=0/P1=8/P2=2 中的文档整改项，并如实登记外部阻塞 | IR-010；SR-033～SR-037；F10；Review #6128570142；PR #170 |