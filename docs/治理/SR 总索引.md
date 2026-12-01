# SR 总索引

> 文档类型：软件需求索引  
> 文档版本：0.3.174
> 状态：37 项 SR：4 VERIFIED（SR-001/002/003/024 限定模块）、2 IMPLEMENTED（SR-015 设计移交 / SR-028 uv 主干实现）、31 DRAFT、0 IN_PROGRESS。PR #115 已合入受保护 main（最终受审 Head `041e21ac8a4c99b509b09c809c156ed528455899`，merge `574ca51122b49e48be20fadedca225b5fad3137c`）；原作者/源 PR 的 CLOSED/superseded 不等于独立 MERGED。AC-028-01～10 原始证据见 Issue #96，合并后的 main SHA 产品独立复验仍待执行，不能升级 VERIFIED/RELEASED。 CI 和后续 PR 的最新状态必须按 GitHub 实时查询。> 修订日期：2026-12-01\
> 权威规则：[SR 管理规范](../规范/SR%20管理规范.md)  
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：以本文范围与非目标章节为准；无额外扩展

跨仓任务从 Next 发起。先在本仓登记覆盖目标仓和修改范围的 SR，达到 READY 后再切换到目标仓实施，目标仓结果回填本仓 SR。既有外部 Issue 可作为关联入口。详见《SR 管理规范》§8.1。

## 1. 使用规则

- 每项 SR 的完整范围和验收条件以对应 SR 文件为准。
- 本索引只汇总 ID、标题、设计依据、状态、依赖和实施入口。
- 状态变化先更新 SR 文件，再更新本索引和[实施状态总览](实施状态总览.md)。
- 正式独立评审必须在 GitHub PR Review/Issue comment 留存完整 SHA 和逐 SR/AC 结果；独立性由评审模型/上下文判定，同一 GitHub 账号不构成否定理由。模型结论与平台 Review event 分开记录，详见[SR 管理规范 §8.3](../规范/SR%20管理规范.md#83-正式评审结果必须持久化到-github)。
- ca-agent-next PR #1 是文档/设计基线 PR，不是任何 SR 的实现 PR。
- PR #1/#32/#34/#115 均已合并（各自独立范围）；37 项 SR 现为 4 VERIFIED、2 IMPLEMENTED、31 DRAFT，0 IN_PROGRESS；SR-028 的 VERIFIED 门槛见 #96。

## 2. SR 清单

| SR | 上游 IR | 需求 | 状态 |
|---|---|---|---|
| [SR-001](../SR/SR-001-评审上下文自动生成.md) | [IR-001](../IR/IR%20总登记册.md#ir-001) | 评审上下文自动生成 | VERIFIED |
| [SR-002](../SR/SR-002-Python%20核心与宿主基础骨架.md) | [IR-002](../IR/IR%20总登记册.md#ir-002) | Python 核心与宿主基础骨架 | VERIFIED |
| [SR-003](../SR/SR-003-统一插件管理器与扩展通信.md) | [IR-002](../IR/IR%20总登记册.md#ir-002) | 统一插件管理器与扩展通信 | VERIFIED（模块 AC-003-01～04 PASS；系统 EX NOT_RUN） |
| [SR-004](../SR/SR-004-已发布技能包导入.md) | [IR-003](../IR/IR%20总登记册.md#ir-003) | 已发布技能包导入 | DRAFT |
| [SR-005](../SR/SR-005-技能目录与条件程序消费.md) | [IR-003](../IR/IR%20总登记册.md#ir-003) | 技能目录与已检查 when 程序消费 | DRAFT |
| [SR-006](../SR/SR-006-技能解析器与续跑选择.md) | [IR-003](../IR/IR%20总登记册.md#ir-003) | 技能解析器与 continuation 选择 | DRAFT |
| [SR-007](../SR/SR-007-统一运行时动作边界与双执行模式.md) | [IR-004](../IR/IR%20总登记册.md#ir-004) | 统一运行时动作边界与双执行模式 | DRAFT |
| [SR-008](../SR/SR-008-Echo%20垂直端到端示例.md) | [IR-004](../IR/IR%20总登记册.md#ir-004) | Echo 垂直端到端示例 | DRAFT |
| [SR-009](../SR/SR-009-OpenAMSM%20SBI%20事件插件与二进制产物交接.md) | [IR-005](../IR/IR%20总登记册.md#ir-005) | OpenAMSM SBI 事件插件与二进制产物交接 | DRAFT |
| [SR-010](../SR/SR-010-OpenAMSM%20工具插件与按需编解码集成.md) | [IR-005](../IR/IR%20总登记册.md#ir-005) | OpenAMSM 工具插件与按需编解码集成（AC-010-03 no-hash Channel；AC-010-10 OAS3 multipart / N1-N2-N2 Ext1） | DRAFT |
| [SR-011](../SR/SR-011-真实%20OpenAMSM%20创建修改释放端到端验证.md) | [IR-005](../IR/IR%20总登记册.md#ir-005) | 真实 OpenAMSM 创建修改释放端到端验证 | DRAFT |
| [SR-012](../SR/SR-012-Compiler设计归档与跨仓收敛.md) | [IR-006](../IR/IR%20总登记册.md#ir-006) | Compiler 设计归档与跨仓收敛 | DRAFT |
| [SR-013](../SR/SR-013-Compiler已检查when与发布产物.md) | [IR-006](../IR/IR%20总登记册.md#ir-006) | Compiler 已检查 when 与发布产物 | DRAFT（阶段状态及逐 AC 证据见下方专项表） |
| [SR-015](../SR/SR-015-工具契约设计移交.md) | [IR-006](../IR/IR%20总登记册.md#ir-006) | 工具契约设计移交 | IMPLEMENTED |
| [SR-016](../SR/SR-016-工作台设计移交与条件编辑.md) | [IR-006](../IR/IR%20总登记册.md#ir-006) | 工作台设计移交与条件编辑 | DRAFT（阶段状态及逐 AC 证据见下方专项表） |
| [SR-017](../SR/SR-017-业务插件设计移交.md) | [IR-006](../IR/IR%20总登记册.md#ir-006) | OpenAMSM Event / Delivery Plugin 设计恢复 | DRAFT（阶段状态及逐 AC 证据见下方专项表） |
| [SR-018](../SR/SR-018-业务所有者设计移交.md) | [IR-006](../IR/IR%20总登记册.md#ir-006) | OpenAMSM MAS Owner 契约与权威状态设计恢复 | DRAFT（阶段状态及逐 AC 证据见下方专项表） |
| [SR-019](../SR/SR-019-仿真对端设计移交.md) | [IR-006](../IR/IR%20总登记册.md#ir-006) | Mock AMF SBI Test Peer 与 5GC 仿真设计恢复 | DRAFT（阶段状态及逐 AC 证据见下方专项表） |
| [SR-020](../SR/SR-020-参考宿主设计移交.md) | [IR-006](../IR/IR%20总登记册.md#ir-006) | 参考宿主设计移交 | DRAFT |
| [SR-021](../SR/SR-021-原生宿主设计移交.md) | [IR-006](../IR/IR%20总登记册.md#ir-006) | 原生宿主设计移交 | DRAFT |
| [SR-022](../SR/SR-022-执行内核设计移交.md) | [IR-006](../IR/IR%20总登记册.md#ir-006) | 执行内核设计移交 | DRAFT |
| [SR-023](../SR/SR-023-技能作者源与语言规范移交.md) | [IR-006](../IR/IR%20总登记册.md#ir-006) | 技能作者源与语言规范移交 | DRAFT |
| [SR-024](../SR/SR-024-Host%20Context%20Interface%20Package%20Publisher.md) | [IR-006](../IR/IR%20总登记册.md#ir-006) | Host Context Interface Package Publisher（历史 v1alpha5） | VERIFIED（历史范围） |
| [SR-025](../SR/SR-025-MAS%20Owner%20Interface%20Package%20Publisher.md) | [IR-006](../IR/IR%20总登记册.md#ir-006) | MAS Owner 1.6.0 Capability-first Interface Package Publisher | DRAFT |
| [SR-026](../SR/SR-026-Codec公开工具发布.md) | [IR-006](../IR/IR%20总登记册.md#ir-006) | Codec 公开工具发布（AC-026-04～06） | DRAFT |
| [SR-027](../SR/SR-027-技能Bundle构建与发布.md) | [IR-006](../IR/IR%20总登记册.md#ir-006) | 技能 Bundle 构建与发布（AC-027-05 Source Bundle 闭包） | DRAFT |
| [SR-028](../SR/SR-028-Python工程工具链与uv环境管理.md) | [IR-007](../IR/IR%20总登记册.md#ir-007) | Python 工程工具链与 uv 环境管理 | IMPLEMENTED（PR #115 已合入 main；#96 AC 原始证据已归档，main SHA 复验待办） |
| [SR-029](../SR/SR-029-Capability-first-Skill作者接口与Callable一对一绑定.md) | [IR-008](../IR/IR%20总登记册.md#ir-008)（关联 IR-003） | CA-SL 1.6.0 Capability-first 作者模型与 Callable 双向一对一；完全无旧版兼容 | **DRAFT（设计待评审，非实施 READY）** |
| [SR-030](../SR/SR-030-Host%20Context%201.6.0%20Schema-only%20Interface%20Package%20Publisher.md) | [IR-006](../IR/IR%20总登记册.md#ir-006) | Host Context 1.6.0 Schema-only Interface Package Publisher | DRAFT |
| [SR-031](../SR/SR-031-3GPP公共Schema-only-Publisher.md) | [IR-009](../IR/IR%20总登记册.md#ir-009) | OpenAMSM 3GPP OpenAPI 原版 Source Bundle 原样代发布（当前 PostSmContexts requestBody 选定闭包 4 文件 / 102 Schema Component） | **DRAFT（增量设计待评审、Publisher / Consumer 产品 NOT_RUN）** |
| [SR-032](../SR/SR-032-SKILL作者规范与Node设计原则.md) | [IR-008](../IR/IR%20总登记册.md#ir-008) | CA-SL 1.6.0 SKILL 作者规范、Node 拆分与注释原则；共享 Package 资源、Script Registry 与 Host system Capability | **DRAFT（PR #115 集成独立终审已完成并合入 main；产品/发布验收仍 NOT_RUN）** |
| [SR-033](../SR/SR-033-AMF自定义IntentHandlerIngressPlugin.md) | [IR-010](../IR/IR%20总登记册.md#ir-010) | AMF 自定义 IntentHandler Ingress Plugin（唯一 /intent/supi/{supi}；opaque-byte ingress / response transport；固定可信 Event type amf.intent-handler.request） | DRAFT（v0.3.0；Event / Manifest / 二进制响应契约已冻结；ca-ngc-plugin 已创建但为空） |
| [SR-034](../SR/SR-034-UE自然语言意图理解与ProducedGoal契约.md) | [IR-010](../IR/IR%20总登记册.md#ir-010) | 唯一 file_transfer Intent + 五种 Operation；IntentDraft 作为原 Skill Request Result 返回 Host，Host 校验并生成 Goal；外部用户 mention 保持 UNRESOLVED | DRAFT（v0.9.0；Operation 已统一为 start / accept / reject / accelerate_accept / accelerate_reject；不新增 Result 通道，CA-SL 1.6.0 无 nested Skill Call；真实 Invocation 接口 NOT_RUN） |
| [SR-035](../SR/SR-035-5GCIntent路由与Skill选择.md) | [IR-010](../IR/IR%20总登记册.md#ir-010) | Business Skill 先通过正式业务 READ Tool 查询并正常 Result 返回 Host；Host 才按条件经同一个 F02 Resolver 选择 SR-036 后继 Skill Request，已结束前驱不恢复 | DRAFT（v0.6.0；INV-01～20 均 NOT_RUN；内部 when.input 与 Result projection 复核为 NOT DEFINED / BLOCKED_EXTERNAL_INPUT；用户目录 / 网站 READ 为 NOT PUBLISHED） |
| [SR-036](../SR/SR-036-5GC文件传输网络资源准备Skill.md) | [IR-010](../IR/IR%20总登记册.md#ir-010) | 只有已接受且明确同意加速、业务 Result 具可信 READ 来源时，Host 顺序发起独立 SR-036；SR-036 Procedure 在 Mutation 前再次按正式网站 READ 合同验证业务前置条件 | DRAFT（v0.3.5；Operation 为 accelerate_accept；网站业务 READ / 网络最小 Capability、Owner、Callable、Observation 正式合同待发布；目标 ca-skills） |
| [SR-037](../SR/SR-037-UE响应语义与Payload契约.md) | [IR-010](../IR/IR%20总登记册.md#ir-010) | 唯一 file_transfer Intent 的五种 Operation；每个内部 Skill Result 都直接返回 Host，原 AMF/UE Request 只由 Host/F05 一次响应 | DRAFT（v0.4.0；UE Response Schema / UTF-8 JSON Profile / 10 正 10 反 fixtures 已冻结；产品 NOT_RUN；目标 ca-agent-next） |
| [SR-038](../SR/SR-038-3GPP标准Operation目录与OpenAMSM实现映射.md) | [IR-009](../IR/IR%20总登记册.md#ir-009) | Schema Source Catalog + 3GPP Standard Operation Catalog；OpenAMSM source-side、CA Client Tools per-operation SBI binding、Agent exposure 三轴分离；provider-neutral Binding Package；首批只读 GetNFInstance 候选 | DRAFT（v0.1.10；53 Operation；OpenAMSM 19/34，Nsmf 16 项 static_audit_passed、Nnrf/Namf 仍含 static_candidate；CA Client Tools 0/40；Inventory Schema v2 future-state regression PASS；GetNFInstance Pilot 的 307/308 redirect 支持 NOT_RUN；Publisher/Compiler/Studio/Runtime 产品 NOT_RUN） |

**五项 SR 的阶段专项记录（以下为阶段 READY/REVIEW_REQUESTED，不提升整项主状态）：**

| SR | 阶段状态 | 阶段覆盖 AC | 已有证据与未完成事项 | 来源与跟踪 |
|---|---|---|---|---|
| [SR-013](../SR/SR-013-Compiler已检查when与发布产物.md) | 阶段 READY（中央只读核验） | AC-013-01 固定归档完整性 | PR #110 修复已纳入完整 59 Blob 归档树；Issue #102 独立复验 58/58、SHA256SUMS、audit_evidence.py、Python 18/18 PASS；`vet.log` NOT_ARCHIVED；AC-013-02 已合并 main（#65 merge `fe0aeb1`）、独立复评已记录（0 P1；P2 待整改；不自称 PASS）、AC-013-03 候选、AC-013-04/06 PARTIAL、AC-013-05/07 BLOCKED。 | [#77](https://github.com/odango-chan/ca-agent-next/issues/77#issuecomment-7209276846)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95)；[#102](https://github.com/odango-chan/ca-agent-next/issues/102) |
| [SR-016](../SR/SR-016-工作台设计移交与条件编辑.md) | 阶段 READY（中央只读核验） | AC-016-01、AC-016-09 设计对照 | AC-016-01 v0.3.40 已正式定义；新定义下 14 组配对仍 NOT_RUN；MIG-016-01 仅历史台账；AC-016-09 仅设计对照，六宿主未实测。 | [#78](https://github.com/odango-chan/ca-agent-next/issues/78#issuecomment-7210318006)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95)；[#106](https://github.com/odango-chan/ca-agent-next/issues/106) |
| [SR-017](../SR/SR-017-业务插件设计移交.md) | 阶段 READY；AC-017-02 PASS（目标仓模块/test-Host） | AC-017-01～04；#103 设计闭合 §11；§12 验收 | F06 v0.3.19 §4.1/§4.2 + SR-017 v0.2.30；目标仓 plugin main `fc0eacf` 的 27 fixture/12 标签/双路/身份边界与 HTTP/2 test-Host e2e 经独立验收判定 **AC-017-02 PASS**（Comment 7260277702）；AC-017-03/04 静态 PASS；Next Host/系统 E2E、生产 T0、正式 Package 仍 NOT_RUN/BLOCKED。 | [#79](https://github.com/odango-chan/ca-agent-next/issues/79#issuecomment-7210443123)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95)；[#103](https://github.com/odango-chan/ca-agent-next/issues/103) |
| [SR-018](../SR/SR-018-业务所有者设计移交.md) | 阶段 READY（AC-018-01/02/04 设计移交；AC-018-03 BLOCKED） | AC-018-01～04、历史 UE-requested Release | 当前 main 设计独立复评 APPROVE_FOR_READY（0 P0/0 P1/6 P2，Comment 7259236174）；AC-018-04 静态 PASS；AC-018-01/02 设计 READY、实现/运行仍 FAIL/NOT_RUN；AC-018-03 BLOCKED_EXTERNAL_INPUT；历史 Owner/隔离 Release E2E 限定 PASS；env-openamsm PR #29 MERGED（20 patch/59 publish/142 Python/5 C suites 本地 PASS）；真实 PFCP E2E 与 AC-018-01/02 仍 NOT_RUN，AC-018-03 BLOCKED。 | [#80](https://github.com/odango-chan/ca-agent-next/issues/80)；[#104](https://github.com/odango-chan/ca-agent-next/issues/104)；[env-openamsm#28](https://github.com/odango-chan/env-openamsm/issues/28) |
| [SR-019](../SR/SR-019-仿真对端设计移交.md) | 阶段 READY；AC-019-02/03 模块 PASS（PR #87/#91 MERGED） | AC-019-01～04 固定源静态移交 + AC-019-02 联合 fixture + AC-019-03 进程生命周期 | 固定输入 `env-5gc-sim@6ba1dc4`，AC-019-02 受审 Head `5202638`/merge `0bc541e`（CI `46292253753`）；AC-019-03 由 PR #91 merge `e3d1542` 覆盖进程启动/health/reset/优雅关闭（CI `46339407315`、main `46339605575`）；peer ↔ Plugin Create 跨进程组合见 SR-019 §10（plugin PR #6 merge `821e6fa`）；T0 classifier v1.3.0 已发布并由 Plugin PR #7 合入消费；正向 Update/continuation 跨仓组合尚未执行，改记 NOT_RUN；真实 NF/E2E NOT_RUN。 | [#81](https://github.com/odango-chan/ca-agent-next/issues/81#issuecomment-7210443123)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95)；[#105](https://github.com/odango-chan/ca-agent-next/issues/105) |

**IR-009 增量设计（独立于 PR #46 原 24 项评议）：**新增 [SR-031](../SR/SR-031-3GPP公共Schema-only-Publisher.md) 与 [EC01.3GPP 原版 OpenAPI 引用设计](../设计说明书/EC01-3GPP公共Schema/3GPP公共Schema发布与Skill分阶段消费设计说明书.md)。当前 `PostSmContexts.requestBody` 选定闭包为四份原版 YAML / 102 个 Schema Component；原件 byte-for-byte 不变，Plugin 原生 OAS3 multipart，Compiler 直接引用 pin 后 `components/schemas`，NAS/NGAP Codec Output 独立发布。SR-031 产品 AC 全部 NOT_RUN；新增 AC 不继承 PR #46 原 24 项设计评议。

**IR-009 / SR-038 增量设计：**建立独立 Schema Source Catalog 与 3GPP Standard Operation / Capability Catalog；标准 Operation 使用版本锁定的 `3gpp:` 引用，不再创建同义 `openamsm.*` ID；实现状态与 Agent exposure 分离；当前四文件 Source Bundle 共 53 个 Operation（TS 29.502 16、TS 29.510 14、TS 29.518 23、TS 29.571 0），19 个 implemented / 34 个 not_implemented（Nsmf 16 项 static_audit_passed；Nnrf/Namf 核验等级仍含 static_candidate）；另登记 MAS Owner 1.6.0 的 22/22 Owner-defined IDs（标准等价/扩展分类待核验）和 Provider 0xD1 Candidate。详细规则见 [SR-038](../SR/SR-038-3GPP标准Operation目录与OpenAMSM实现映射.md)；目录设计和产品发布/验收严格分离，产品 AC 仍 NOT_RUN。


**IR-008 / SR-032 增量设计（独立于 PR #46 原 24 项评议）：**新增 [SR-032](../SR/SR-032-SKILL作者规范与Node设计原则.md)、[SKILL 作者规范](../规范/SKILL作者规范.md) 和 EC01 历史作者源归档。Skill Package 根目录共享 `schemas/`、`scripts/`、`references/`、`assets/` 与可选 `assurance/` 分离；Host Resource Read / Script Runner 复用唯一 Host / Plugin Manager 边界。PR #52 固定 Head `2dada9b` 第四轮复评 0 P0 / 0 P1 / 2 非阻断 P2；P2-03 活动引用和 P2-04 SchemaReference LSP 已由 PR #115 Head `84c66b7` 收编，PR #115 独立复评待完成；外部产品实施和 CA-SL 1.6.0 Release 仍 NOT_RUN。

**IR-010 / F10 UE Intent E2E 增量设计：**按独立责任拆分为 [SR-033](../SR/SR-033-AMF自定义IntentHandlerIngressPlugin.md)（AMF ingress / opaque-byte transport）、[SR-034](../SR/SR-034-UE自然语言意图理解与ProducedGoal契约.md)（唯一 file_transfer Intent + 五种 Operation；LLM 理解后才注入；Host 只校验结构 / 证据 / 来源，保留未解析实体 mention）、[SR-035](../SR/SR-035-5GCIntent路由与Skill选择.md)（根 Intent Skill 与业务 Skill 复用同一个 F02 Resolver，通过 when 确定性选择；业务 Skill 通过 READ Tool 解析外部实体 / 状态）、[SR-036](../SR/SR-036-5GC文件传输网络资源准备Skill.md)（仅为已接受且明确同意加速的接收方准备最小额外 5GC 网络资源；业务状态由 Skill 查询）和 [SR-037](../SR/SR-037-UE响应语义与Payload契约.md)（唯一 Intent 下五种 Operation 的 Agent 处理结果及加速网络响应）。网站先计算文件大小再启动分块上传，上传启动后弹窗通知；接收方接受后网站普通分块传输与加速询问并行；仅明确同意且业务 Tool 验证通过才调用 SR-036。网站负责通知、文件数据面和普通网络，Agent 不提供独立的网站上传启动操作、不计算耗时、不发送通知、不准备普通基础网络。五项 SR 均 DRAFT；业务 Skill / READ Tool 的精确发布身份仍待设计，不创建目标仓实施 Issue，不授权代码实施。

设计版本与章节、依赖、验收 ID、实施证据以各 SR 为准。逐项阻塞见[就绪审计](../参考与审计/跨仓设计资产迁移与一致性审计.md#8-设计就绪审计)。

### 2.1 第三轮独立模型评审记录（2026-11-27）

**正式评审证据：**[GitHub 评审评论 #6082541121](https://github.com/odango-chan/ca-agent-next/pull/46#issuecomment-6082541121)，事件为 `COMMENTED`，提交时间 2026-11-27T02:02:40Z；评审模型为 DeepSeek Harness Goal / `opencode-go/deepseek-v4.1-flash` / reasoning effort `low`。用户确认作者模型与评审模型不同，因此这是**独立模型评审**；同一 GitHub 登录不否定模型层独立性。GitHub event 仍是 COMMENTED，不得写成平台 APPROVED。

- **固定评审基线：**Head `3d5f17b7f921788d5d38378edb2a14165ea0e03e`；Base `3c7c48383c52504a4861900bc1f8b731442f16c2`；29 条 inline comments 均绑定该 Head。
- **历史第二轮证据限制：**仓内曾登记第二轮评审基线 `1bf748db86c553dfcbf140477928fd68d811e67e`，但其原始 GitHub Review URL/ID 在当前可访问 Review API 与 PR Conversation 中不可恢复；该结论仅为仓内登记，原始证据不可访问，不作为正式独立审批证据。
- **第三轮结论：**19 项限定范围 `APPROVE_FOR_READY`、3 项 `CHANGES_REQUESTED`（SR-007/009/011）、2 项 `BLOCKED_EXTERNAL_INPUT`（SR-026/027）；0 P0 / 4 P1 / 25 P2。限定认可不是整项 SR READY，也不代表产品 AC/EX/OM PASS。
- **评审边界：**本 Review 只覆盖固定 Head `3d5f17b7...`，不外推至其后提交。当前分支的修订必须以最终 Head 重新独立评审。

| SR | 第三轮独立模型评审结论 | 限定范围 / 未解决边界 | 实施主状态 |
|---|---|---|---|
| SR-004 | 第三轮设计评审结论 APPROVE_FOR_READY（限定）；实施复核见主状态 | 无 Assurance Package 子路径；AC-004-03/04/06B 依赖正式 1.6.0 输入，整项不 READY | DRAFT（模块 IMPLEMENTED：PR #133 merge `d24e8fa`；5 轮复核最终 APPROVE，0 P0/0 P1；AC-004-01/02/05/06A PASS，124/515，双平台 CI 515/515） |
| SR-005 | APPROVE_FOR_READY（限定） | Catalog 原子激活/热路径；AC-005-06 需区分 Importer 与 Catalog 证据归属 | DRAFT |
| SR-006 | APPROVE_FOR_READY（限定） | 直接文本、when 三态、幂等冲突与原代际 Continuation | DRAFT |
| SR-007 | CHANGES_REQUESTED | P1：AC-007-05 缺 Owner Proof 完整身份字段与同 ID Proof 负例 | DRAFT |
| SR-008 | APPROVE_FOR_READY（限定） | SKILL.md-only 真实 Host E2E 已合入 main（PR #179 MERGED，merge `982dd64`）；Assurance 双模式仍依赖 SR-027 正式包 | DRAFT（AC-008-01/04 SKILL.md-only PASS；02/03/05/EX-17 BLOCKED/NOT_RUN） |
| SR-009 | #116 固定 Head `ba5354c` 的限定 APPROVE_FOR_READY 仍只绑定历史设计快照；AC-009-04 生产 classifier 模块绑定已 PASS | SR-009 v0.2.26、F05 v0.4.19、F06 v0.3.19、IPC v0.2.10；ca-client-tools v1.3.0 已发布，ca-openamsm-plugin PR #7 MERGED，Linux/Windows 模块 CI PASS；Ext1/Host 三元义务/Next Host/真实系统 E2E NOT_RUN | DRAFT（整项未提升 READY） |
| SR-010 | APPROVE_FOR_READY（限定；模块已实现） | Host ArtifactStore/Channel 与 06A；AC-010-01～05 模块已合入 main（PR #126 merge `f23c7e7`）并完成合并后复核整改（PR #131 merge `131290b`；4 轮复核最终 APPROVE_FOR_READY，0 P0/0 P1）；AC-010-03 fail-closed 边界恢复 PASS；104 项模块测试/391 gate；AC-010-01/02/04（限定触发项）/05 模块 PASS；AC-010-06a/06b/07/08/09/10 与系统 E2E 仍 NOT_RUN/BLOCKED | DRAFT（AC-010-01～05 模块 IMPLEMENTED） |
| SR-011 | CHANGES_REQUESTED | P1：AC-011-04 缺 N1/N2 乱序、交错、多事务与旧代际断言 | DRAFT |
| SR-012 | APPROVE_FOR_READY（限定） | 固定源 docs/design=12、docs=218；源仓正文替换仍等默认分支链接 | DRAFT |
| SR-013 | APPROVE_FOR_READY（限定历史快照）/ 当前增量复评 PENDING | AC-013-01 固定归档/历史 PoC 独立复验 PASS（58/58）；`vet.log` NOT_ARCHIVED；AC-013-02 已合并 main（#65 merge `fe0aeb1`）、独立复评已记录（0 P1；P2 待整改；不自称 PASS）；AC-013-03 候选；AC-013-04/06 PARTIAL；AC-013-05/07 BLOCKED | DRAFT |
| SR-016 | APPROVE_FOR_READY（限定历史快照）/ 当前增量复评 PENDING | AC-016-01 正式定义已补入 v0.3.39，但新定义下 14 组迁移配对 NOT_RUN；MIG-016-01 仅历史台账；AC-016-09 设计对照，六宿主未实测 | DRAFT |
| SR-017 | APPROVE_FOR_READY（限定历史快照）/ 当前增量复评 PENDING | 业务 Plugin 静态移交；Host-only artifactRef 与单次 Invocation grant 边界已补充；AC-017-02 FAIL，运行验收 NOT_RUN | DRAFT |
| SR-018 | APPROVE_FOR_READY（限定历史快照）/ 当前增量复评 PENDING | 固定 main AC-018-01/02 FAIL、AC-018-03 BLOCKED、AC-018-04 静态 PASS；历史 Owner/隔离 UE-requested Release E2E 限定 PASS；当前 Reconcile/Network Release/Next E2E NOT_RUN | DRAFT |
| SR-019 | APPROVE_FOR_READY（限定历史快照）/ AC-019-02/03 模块 PASS（PR #87/#91） | 联合 fixture 与进程生命周期已合入 main；peer ↔ Plugin Create 跨进程组合 PASS（plugin PR #6 merge `821e6fa`）；T0 classifier v1.3.0 已发布并由 Plugin PR #7 合入消费；正向 Update/continuation 跨仓组合尚未执行，改记 NOT_RUN；真实 NF/Next E2E 未执行 | DRAFT |
| SR-020 | APPROVE_FOR_READY（限定） | Python Host 参考审计；AC-020-04 需补 SR-030 新 Publisher 边界 | DRAFT |
| SR-021 | APPROVE_FOR_READY（限定） | Go Host 只读参考；不替换 Next Python Host | DRAFT |
| SR-022 | APPROVE_FOR_READY（限定） | Runtime 语义对照；不倒灌 Next 产品验收 | DRAFT |
| SR-023 | APPROVE_FOR_READY（限定） | 历史作者规范移交；设计依据需补版本/章节 | DRAFT |
| SR-025 | APPROVE_FOR_READY（限定） | 中央 MAS Owner Publisher 设计；两项旧 Parser 分别签认后按 22/22、23/23、24/24 条件候选推导，正式发布仍阻塞 | DRAFT |
| SR-026 | BLOCKED_EXTERNAL_INPUT | AC-026-04～06：NAS/NGAP 原生源、正式 Codec READ 1:1 Capability/Callable/Output Schema 与 T2 Result 验收均 BLOCKED_EXTERNAL_INPUT | DRAFT |
| SR-027 | BLOCKED_EXTERNAL_INPUT | 五根同批 1.6.0 作者提交、Echo Interface、新 Compiler Release/argv、Bundle 资产及授权缺失；新增 AC-027-05 Source Bundle / Build Verify snapshot NOT_RUN | DRAFT |
| SR-028 | APPROVE_FOR_READY（第七轮设计） | #96 AC-028-01～10 来源候选验收 PASS；uv 工具链随 PR #115 进入 main；主干固定 SHA 产品独立复验仍待执行 | IMPLEMENTED（非 VERIFIED） |
| SR-029 | APPROVE_FOR_READY（限定） | 中央 1.6.0 Capability-first 设计；生产者机器契约未发布 | DRAFT |
| SR-030 | APPROVE_FOR_READY（限定） | Schema-only 设计与 AC-030-01 固定源审计；新版 Publisher 未发布 | DRAFT |


### 2.1.1 SR-028 专项独立复评（2026-11-27）

**前一轮正式评审证据：**[PR #46 评审评论 #6082874849](https://github.com/odango-chan/ca-agent-next/pull/46#issuecomment-6082874849)，固定 Head `37d22e9862d22bdc07edb48ffd84b976663a48f4` / Base `3c7c48383c52504a4861900bc1f8b731442f16c2`，结论 CHANGES_REQUESTED（0 P0 / 7 P1 / 2 P2）。该 Review 只覆盖 SR-028，并取代 SR-028 在 评审评论 #6082541121 中的旧 Head 限定认可；不改变其他 SR 结论。

**第四轮正式评审：**[PR #46 评审评论 #6083225844](https://github.com/odango-chan/ca-agent-next/pull/46#issuecomment-6083225844)，平台事件 `COMMENTED`；固定 Head `42a7fe2ce7826b7cda74110e843f39401571299c` / Base `3c7c48383c52504a4861900bc1f8b731442f16c2`。独立评审模型为 `codearts/deepseek-v4.1-flash` / `reasoning_effort=low`，结论 CHANGES_REQUESTED（0 P0 / 4 P1 / 3 P2）。上一轮 4 P1 / 3 P2 已在第五轮复评中全部 CLOSED。

**最新第五轮正式评审：**[PR #46 评审评论 #6083641266](https://github.com/odango-chan/ca-agent-next/pull/46#issuecomment-6083641266)，平台事件 `COMMENTED`；固定 Head `ee73ad48f9cf4132561f7a72065086ef00bb3606` / Base `3c7c48383c52504a4861900bc1f8b731442f16c2`。模型结论 CHANGES_REQUESTED，0 P0 / 1 P1 / 3 P2；唯一 P1 R028-17 阻断 READY。

**历史第六轮正式评审：**[PR #46 评审评论 #6083872622](https://github.com/odango-chan/ca-agent-next/pull/46#issuecomment-6083872622)，平台事件 `COMMENTED`；固定 Head `2d20a128a1574103d709d82f6c426580ecb47f48` / Base `3c7c48383c52504a4861900bc1f8b731442f16c2`。独立模型 `codearts/deepseek-v4.1-flash` / `reasoning_effort=low`，结论 CHANGES_REQUESTED（0 P0 / 1 P1 / 2 P2）。评审原任务 Head `07346aae` 曾漂移，经用户授权改以 `2d20a12` 固定快照；评审报告说明 G02/SR-028 在各中间快照逐字节一致。随后分支在本轮整改起点前推进至 `072248ff`，增量为其他 SR 与治理文档，不改 G02/SR-028。

- **R028-21（P1）：**AC-028-08 受控负例同时要求测试通过和 head `Agent.md` 的 `review_scope` 无效，但测试模块导入时直接从仓库根 `Agent.md` 派生 fixture；破坏该配置会先令 gate 失败，生成器步骤被跳过，无法产生生成器诊断证据。
- **R028-22（P2）：**AC-028-08 证据列缺少负例 PR 不合并、恢复后重新执行成功路径的明确证据。
- **R028-23（P2）：**G02 §3.8 与 §4.3 gate 自动断言字段遗漏 `discovery_exception`。
- R028-17～20 在第六轮复核中均为 CLOSED；前四轮 4 P1 / 3 P2 无回归。第六轮产品 AC-028-01～10 仍全部 NOT_RUN；评审评论 #6083872622 只评审设计，不授权实施。
- 当前整改追踪使用 Issue #12；原 G02 设计 Issue #35 已 CLOSED。第六轮修订采用方案 B：负例 PR 保持有效 `Agent.md` 和测试通过，仅在临时 Workflow PR 中将生成器 `--base` 注入全零 SHA，明确验证 generator failure Artifact；无效 `review_scope` 仍由临时仓库单元测试覆盖。
- **R028-17（P1）：**G02 §3.8 将 gate JSON/log 与生成器证据放在 `if: always()` 上传，与 AC-028-08 正式 Artifact 恰含三份文件、现有 `if: success()` 和失败时不上传完成态 Artifact 的契约冲突；必须拆分诊断 Artifact 与正式三文件 Artifact，分别明确名称、文件集合和上传条件。
- **R028-18（P2）：**`loader_errors` 字段语义/来源/计数未定义。
- **R028-19（P2）：**SR-028 AC-028-07 的 `pull_request.paths` 枚举不完整，需与 G02 完整清单一致。
- **R028-20（P2）：**SR §5.1 要求逐范围 `exit_code`，G02 仅定义整体 `exit_code`，需统一逐范围和整体定义。
- 第五轮固定基线核验通过；G02 §4.1/§4.2 Bash 故障注入显示前轮 fail-fast/cleanup 规则 CLOSED，A-return 全部 `--no-sync`；该仿真不是 uv 0.13.10 产品运行证据。AC-028-01～10 产品执行仍全部 NOT_RUN。
- **历史第六轮快照：**该时点仅修订 G02 v0.2.7 / SR-028 v0.2.9，确实尚未创建实施 Issue/Goal；**之后**已建立 [Issue #96](https://github.com/odango-chan/ca-agent-next/issues/96)、PR #99 并归档候选产品证据，不能继续把旧“未创建实施”写成现行事实。第七轮设计 Review 仅授予设计 READY；当前恢复分支未合入 uv 实施。

### 2.2 第三轮发现的修订追踪与当前门槛

- **P1（4 条）**：SR-007、SR-009、SR-011 的阻断问题已在本分支修订；各自新增 AC/契约断言仍须对最终 Head 独立复评。
- **P2（25 条）**：覆盖 SR-004/005/006/007/008/010/013/017/020/030、SR 总索引证据说明，以及 SR-005/013/017/018/019/020/021/022/023/025 十份修订账本；修订完成不等于原 Review 自动重新批准。
- **外部阻塞**：SR-026/027 仍缺生产者正式输入；不允许以文档补写替代外部发布。
- **实施门槛（已合入 main）：**#115 已完成设计与工具链收编；其余 Compiler、Host/Runtime、Codec、OpenAMSM E2E 等产品 AC 和外部发布仍按各自证据保持 NOT_RUN/BLOCKED；本条不授权未满足设计门槛的产品实施。
- **SR-028 专项门槛（合入后）：**#96 原始 AC-028-01～10 证据及 #99 实施复核均在；#115 已合入 main，主状态 IMPLEMENTED。待固定 main SHA 复验与独立复核之后才可转 VERIFIED；#97/#99/#112 已 superseded。


### 2.3 23 项逐 SR 独立评审与复评入口

[23 项独立设计评审汇总](https://github.com/odango-chan/ca-agent-next/issues/12#issuecomment-7210551945)中，前 10 项绑定 Head `42a7fe2ce7826b7cda74110e843f39401571299c`，后 13 项绑定 `ee73ad48f9cf4132561f7a72065086ef00bb3606`，共同 Base 为 `3c7c48383c52504a4861900bc1f8b731442f16c2`。19 项获限定或静态设计认可；[SR-029 #90](https://github.com/odango-chan/ca-agent-next/issues/90#issuecomment-7209221629) 与 [SR-007 #71](https://github.com/odango-chan/ca-agent-next/issues/71#issuecomment-7209489999) 要求修订，SR-026/027 缺外部输入。SR-028 由专项跟踪。AC-029-10 和 AC-007-05 的本轮修订等待新快照独立复评。

### 2.4 其余 21 项的下一阶段

工作依据为 PR #46 `8c4cb284627ef34d25e18051814897d274dcd346`。21 份 SR 的正文 blob 与各自独立评审快照一致。公共术语的一对一修订符合原批准范围；SR-007 的收据矩阵相关运行项留在后续阶段。完整 SR 主状态与单项 AC 的阶段 READY 分列。下表登记 4 项本仓代码子阶段、11 项中央只读子阶段和 6 项交接或等待项。各产品 AC 仍须提供运行证据。

执行入口为[Skill 链路 #93](https://github.com/odango-chan/ca-agent-next/issues/93)、[Host Channel #94](https://github.com/odango-chan/ca-agent-next/issues/94)、[只读取证 #95](https://github.com/odango-chan/ca-agent-next/issues/95)。完整目标、逐项测试命令和即时推送要求均在各自 Issue 正文。

| SR | 阶段 | AC 范围 | 实施依赖、交付与排除 | 独立评审 |
|---|---|---|---|---|
| [SR-004](../SR/SR-004-已发布技能包导入.md) | 阶段 READY（本仓 Skill 链路） | AC-004-01/02/05/06A | SKILL.md-only 导入与旧作者源/旧包拒绝。03/04/06B 等 Compiler 与正式 Bundle。 | [#68](https://github.com/odango-chan/ca-agent-next/issues/68#issuecomment-7209411777) |
| [SR-005](../SR/SR-005-技能目录与条件程序消费.md) | 模块 PASS（PR #135 MERGED） | AC-005-01/03/04/06 | 不可变 Catalog、原子激活、generation 与直注 candidate 拒绝已合入 main（受审 Head `a86222b`、merge `938e866`；36/36、gate 551/551；Round 3 独立评审 0 P0/0 P1/2 P2）。02/05 与 Schema-only 等正式 1.6.0 CheckedExpr/DescriptorSet 仍 BLOCKED；整项 DRAFT。 | [#69](https://github.com/odango-chan/ca-agent-next/issues/69#issuecomment-7209428208)；[PR #135](https://github.com/odango-chan/ca-agent-next/pull/135) |
| [SR-006](../SR/SR-006-技能解析器与续跑选择.md) | 模块 PASS（PR #139 MERGED） | AC-006-01～04/06/07 | Skill-first 选择、Schema 先于 when、when 三值、精确集合消歧与 continuation 原 Run 恢复已合入 main（受审 Head `5a45a68`、merge `f2fd853`；resolver 43/43、gate 601/601；Round 1 独立评审 0 P0/0 P1/3 P2）。AC-006-05 正式 typed-input/CEL/DescriptorSet 与 Host Runtime 接入仍 BLOCKED；整项 DRAFT。 | [#70](https://github.com/odango-chan/ca-agent-next/issues/70#issuecomment-7209449444)；[PR #139](https://github.com/odango-chan/ca-agent-next/pull/139) |
| [SR-008](../SR/SR-008-Echo%20垂直端到端示例.md) | 模块与 SKILL.md-only 真实 Host E2E IMPLEMENTED（PR #147/#179 MERGED） | AC-008-01/04（SKILL.md-only） | 模块与真实 Host/Go Plugin 子进程组合均已进入 main；PR #179 受审 Head `d1d5aa0`、merge `982dd6456b1ab7e759136b084793be3a92152b69`。`test_echo.py` 20/20、`test_echo_host.py` 8/8、六场景 PASS；受测代码 Head `b4ef8f4` 与最终 PR Head `d1d5aa0` 双平台 CI [Run 46589328108](https://github.com/odango-chan/ca-agent-next/actions/runs/46589328108) / [Run 46590427655](https://github.com/odango-chan/ca-agent-next/actions/runs/46590427655) 均 689/689 PASS。AC-008-02/03/05 与 EX-17 仍 BLOCKED/NOT_RUN，整项 DRAFT。 | [#72](https://github.com/odango-chan/ca-agent-next/issues/72#issuecomment-7210341882)；[PR #147](https://github.com/odango-chan/ca-agent-next/pull/147)；[PR #179](https://github.com/odango-chan/ca-agent-next/pull/179)；[Host E2E 证据](../验收与实施/证据/SR-008-AC008-01-04-Host-E2E.md) |
| [SR-009](../SR/SR-009-OpenAMSM%20SBI%20事件插件与二进制产物交接.md) | #116 旧快照限定批准仍只绑定历史设计；AC-009-04 生产 classifier 模块 PASS | AC-009-04（生产 classifier 模块） | ca-client-tools v1.3.0 正式发布；ca-openamsm-plugin PR #1/#3/#7 均已 MERGED，PR #7 精确 pin 并调用共享 classifier；post-merge Linux/Windows CI #46572841200 SUCCESS；Ext1/Host 三元/Next Host/系统 E2E 仍 NOT_RUN | [#116](https://github.com/odango-chan/ca-agent-next/issues/116)；[Plugin Issue #2](https://github.com/odango-chan/ca-openamsm-plugin/issues/2)；[Plugin PR #7](https://github.com/odango-chan/ca-openamsm-plugin/pull/7)；[Release v1.3.0](https://github.com/odango-chan/ca-client-tools/releases/tag/v1.3.0) |
| [SR-010](../SR/SR-010-OpenAMSM%20工具插件与按需编解码集成.md) | AC-010-01～05 模块 PASS（复核整改完成） | AC-010-01～05 | PR #126 MERGED（受审 Head `bfc4972`、merge `f23c7e7`）；PR #131 MERGED（受审 Head `20b4b09`、merge `131290b`，4 轮独立复核最终 APPROVE_FOR_READY，0 P0/0 P1）；104 项 `test_artifact_channel.py` 与 gate 391/391 PASS；AC-010-06a/06b/07/08/09/10 与正式 Provider 2.0.0 互操作仍 NOT_RUN/BLOCKED，整项 DRAFT。 | [#94](https://github.com/odango-chan/ca-agent-next/issues/94)；[PR #126](https://github.com/odango-chan/ca-agent-next/pull/126)；[PR #131](https://github.com/odango-chan/ca-agent-next/pull/131) |
| [SR-011](../SR/SR-011-真实%20OpenAMSM%20创建修改释放端到端验证.md) | AC-011-05 Host 模块前置 PASS（PR #150 MERGED）；Host response/delivery 生命周期模块 IMPLEMENTED（PR #182，四轮独立评审 Round 3/4 APPROVE_FOR_READY，0 P0/0 P1） | AC-011-05 Host 模块；AC-011-06 静态架构断言 | 三元权威表已合入 main（受审 Head `0c85ddf`、merge `4578073`；41/41、gate 677/677）。生命周期增量覆盖 Request→Skill Result→Response→Delivery 边界、状态机、失败/异常终止最终责任、重复投递/重放、TTL 到期、公开响应快照隔离、abort clock fallback、replay/shutdown in-flight 同步与模型完成声明门禁（82/82）；宿主回归 175/175；Ubuntu/Windows 全量 gate 各 771/771（Head `ca335bf`，CI #46602221295）；系统 E2E、AC-011-01～04/06 与真实 OpenAMSM/Provider/Owner 仍 BLOCKED/NOT_RUN，整项 DRAFT。 | [#75](https://github.com/odango-chan/ca-agent-next/issues/75#issuecomment-7210271472)；[#149](https://github.com/odango-chan/ca-agent-next/issues/149)；[PR #150](https://github.com/odango-chan/ca-agent-next/pull/150)；[PR #182](https://github.com/odango-chan/ca-agent-next/pull/182) |
| [SR-012](../SR/SR-012-Compiler设计归档与跨仓收敛.md) | 阶段 READY（中央只读核验） | AC-012-01 的 Next→源仓静态部分、03 | [固定源报告](../issue-95-fixed-source-handoff/SR-012.md)已核对 218/12、blob 与正文差异；01 限定范围及 03 静态门槛 PASS；02 与源仓回链 NOT_RUN。 | [#76](https://github.com/odango-chan/ca-agent-next/issues/76#issuecomment-7210373026)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95) |
| [SR-013](../SR/SR-013-Compiler已检查when与发布产物.md) | 阶段 READY（中央只读核验） | AC-013-01 固定归档完整性 | PR #110 修复已纳入完整 59 Blob 归档树；Issue #102 独立复验 58/58、SHA256SUMS、audit_evidence.py、Python 18/18 PASS；`vet.log` NOT_ARCHIVED；AC-013-02 已合并 main（#65 merge `fe0aeb1`）、独立复评已记录（0 P1；P2 待整改；不自称 PASS）、AC-013-03 候选、AC-013-04/06 PARTIAL、AC-013-05/07 BLOCKED。 | [#77](https://github.com/odango-chan/ca-agent-next/issues/77#issuecomment-7209276846)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95)；[#102](https://github.com/odango-chan/ca-agent-next/issues/102) |
| [SR-016](../SR/SR-016-工作台设计移交与条件编辑.md) | 阶段 READY（中央只读核验） | AC-016-01、AC-016-09 设计对照 | AC-016-01 v0.3.40 已正式定义；新定义下 14 组配对仍 NOT_RUN；MIG-016-01 仅历史台账；AC-016-09 仅设计对照，六宿主未实测。 | [#78](https://github.com/odango-chan/ca-agent-next/issues/78#issuecomment-7210318006)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95)；[#106](https://github.com/odango-chan/ca-agent-next/issues/106) |
| [SR-017](../SR/SR-017-业务插件设计移交.md) | 阶段 READY；AC-017-02 PASS（目标仓模块/test-Host） | AC-017-01～04；#103 设计闭合 §11；§12 验收 | F06 v0.3.19 §4.1/§4.2 + SR-017 v0.2.30；目标仓 plugin main `fc0eacf` 的 27 fixture/12 标签/双路/身份边界与 HTTP/2 test-Host e2e 经独立验收判定 **AC-017-02 PASS**（Comment 7260277702）；AC-017-03/04 静态 PASS；Next Host/系统 E2E、生产 T0、正式 Package 仍 NOT_RUN/BLOCKED。 | [#79](https://github.com/odango-chan/ca-agent-next/issues/79#issuecomment-7210443123)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95)；[#103](https://github.com/odango-chan/ca-agent-next/issues/103) |
| [SR-018](../SR/SR-018-业务所有者设计移交.md) | 阶段 READY（AC-018-01/02/04 设计移交；AC-018-03 BLOCKED） | AC-018-01～04、历史 UE-requested Release | 当前 main 设计独立复评 APPROVE_FOR_READY（0 P0/0 P1/6 P2，Comment 7259236174）；AC-018-04 静态 PASS；AC-018-01/02 设计 READY、实现/运行仍 FAIL/NOT_RUN；AC-018-03 BLOCKED_EXTERNAL_INPUT；历史 Owner/隔离 Release E2E 限定 PASS；env-openamsm PR #29 MERGED（20 patch/59 publish/142 Python/5 C suites 本地 PASS）；真实 PFCP E2E 与 AC-018-01/02 仍 NOT_RUN，AC-018-03 BLOCKED。 | [#80](https://github.com/odango-chan/ca-agent-next/issues/80)；[#104](https://github.com/odango-chan/ca-agent-next/issues/104)；[env-openamsm#28](https://github.com/odango-chan/env-openamsm/issues/28) |
| [SR-019](../SR/SR-019-仿真对端设计移交.md) | 阶段 READY；AC-019-02/03 模块 PASS（PR #87/#91 MERGED） | AC-019-01～04 固定源静态移交 + AC-019-02 联合 fixture + AC-019-03 进程生命周期 | 固定输入 `env-5gc-sim@6ba1dc4`；peer ↔ Plugin Create 跨进程组合 PASS；T0 classifier v1.3.0 已发布并由 Plugin PR #7 消费；正向 Update/continuation 跨仓组合尚未执行，改记 NOT_RUN；真实 NF/E2E NOT_RUN。 | [#81](https://github.com/odango-chan/ca-agent-next/issues/81#issuecomment-7210443123)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95)；[#105](https://github.com/odango-chan/ca-agent-next/issues/105) |
| [SR-020](../SR/SR-020-参考宿主设计移交.md) | 阶段 READY（中央只读核验） | AC-020-01/02/04 静态审计 | [报告](../issue-95-fixed-source-handoff/SR-020.md)：01/02/04 限定 PASS，03 NOT_RUN；6/6 原文与 Publisher 边界已核对。 | [#82](https://github.com/odango-chan/ca-agent-next/issues/82#issuecomment-7210465672)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95) |
| [SR-021](../SR/SR-021-原生宿主设计移交.md) | 阶段 READY（中央只读核验） | AC-021-01/02/04 静态审计 | [报告](../issue-95-fixed-source-handoff/SR-021.md)：01/02/04 限定 PASS，03 NOT_RUN；Task/Artifact 2/2 原文与晋级边界已核对。 | [#83](https://github.com/odango-chan/ca-agent-next/issues/83#issuecomment-7210492778)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95) |
| [SR-022](../SR/SR-022-执行内核设计移交.md) | 阶段 READY（中央只读核验） | AC-022-01/02/04 静态对照 | [报告](../issue-95-fixed-source-handoff/SR-022.md)：01/02/04 限定 PASS，03 NOT_RUN；10/10 原文与 SR-007 映射已核对。 | [#84](https://github.com/odango-chan/ca-agent-next/issues/84#issuecomment-7210514058)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95) |
| [SR-023](../SR/SR-023-技能作者源与语言规范移交.md) | 阶段 READY（中央只读核验） | AC-023-01～03 静态移交 | [报告](../issue-95-fixed-source-handoff/SR-023.md)：01～03 静态 PASS，04 BLOCKED/NOT_RUN；10 份源文与两个 JSON 已核对。 | [#85](https://github.com/odango-chan/ca-agent-next/issues/85#issuecomment-7210543020)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95) |
| [SR-025](../SR/SR-025-MAS%20Owner%20Interface%20Package%20Publisher.md) | 限定设计已认可，等待直接依赖 | 中央 Owner Publisher 设计已认可 | AC-025-01～08 的执行等待 Owner 对两项 Parser 分别签认并发布最终成员清单（22/22、23/23、24/24 仅为条件候选）、正式 Package Schema/CLI 与 Compiler 验证入口；发布另需授权。 | [#86](https://github.com/odango-chan/ca-agent-next/issues/86#issuecomment-7209318291) |
| [SR-026](../SR/SR-026-Codec公开工具发布.md) | BLOCKED_EXTERNAL_INPUT | BLOCKED_EXTERNAL_INPUT | AC-026-04～06 仍缺 NAS/NGAP 原生源签认、正式 Codec READ Capability↔Callable、封闭 Output Schema、Profile Golden 与 Provider Release。 | [#87](https://github.com/odango-chan/ca-agent-next/issues/87#issuecomment-7209366603)；Issue #47 |
| [SR-027](../SR/SR-027-技能Bundle构建与发布.md) | BLOCKED_EXTERNAL_INPUT | BLOCKED_EXTERNAL_INPUT | ca-skills 需交付同提交五根作者源、Echo Interface、匹配 Compiler Release/argv/Verify 和 Bundle 发布授权；AC-027-05 Source Bundle/Lock/Build Verify snapshot NOT_RUN。 | [#89](https://github.com/odango-chan/ca-agent-next/issues/89#issuecomment-7209388846)；Issue #47 |
| [SR-030](../SR/SR-030-Host%20Context%201.6.0%20Schema-only%20Interface%20Package%20Publisher.md) | 阶段 READY（中央只读核验） | AC-030-01 固定源，06/07 设计约束 | [报告](../issue-95-fixed-source-handoff/SR-030.md)：274 字节与独立 blob 相同，01/06/07 静态 PASS；02～05 与 Publisher 实现等待正式 Schema/languageTarget。 | [#91](https://github.com/odango-chan/ca-agent-next/issues/91#issuecomment-7209340753)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95) |

## 3. 设计恢复与实施顺序

### 3.1 中央设计恢复批次（按各 SR 状态与依赖门禁执行）

| 顺序 | SR | 主要功能 | 目标仓 / 参考仓 | 依赖和产出 |
|---|---|---|---|---|
| 1 | SR-023 | CA-SL v1alpha5、作者源与发布基线恢复 | ca-skills | 先固定语言、Skill 作者源与版本边界；Compiler #61 保留 v1alpha5 历史范围，不作为 1.6.0 依赖 |
| 2 | SR-015 | Tool Interface / Provider / Codec 设计恢复 | ca-client-tools → Next F03.05 | IMPLEMENTED；SR-015 合并时 F03.05 v0.3.9（现行 v0.4.4）；SR-015 v0.3.8；PR #37 MERGED，产品代码未实现 |
| 3 | SR-025 | MAS Owner 1.6.0 Capability-first Interface Package Publisher | ca-client-tools → Next F03.05 / F09 | 新 Owner Capability↔Callable 数量由两项 Parser 分别签认推导（22/22、23/23、24/24 条件候选）；历史 24/25、Development v1alpha1 和 1.0.0 仅审计；具体新机器 Schema/版本待 Owner/Compiler 冻结 |
| 4 | SR-030 | Host Context 1.6.0 Schema-only Interface Package Publisher | ca-agent-demo → Next F09 | DRAFT；固定原始 Schema 来源；0 Capability / 0 Callable；Next languageTarget=connectionagent.io/v1.6.0 已冻结；正式 Package Schema/Golden/Release 与 Publisher 新 SemVer 待发布；AC-030-01/06/07 固定源/设计静态核验已有**限定 PASS**，02～05 产品仍 BLOCKED/NOT_RUN；SR-024 VERIFIED 仅为旧 v1alpha5 Development Publisher 历史证据 |
| 5 | SR-018 | OpenAMSM Owner 权威状态恢复 | env-openamsm | 固定 Callable、Receipt、Commit Proof、Reconcile 和 Modify/Release 边界 |
| 6 | SR-019 | Mock AMF / 5GC 仿真对端恢复 | env-5gc-sim | 固定协议对端、World、进程和真实测试边界；AC-019-02 模块 fixture 与 AC-019-03 进程生命周期均已合入 main（merge `0bc541e`/`e3d1542`），peer ↔ Plugin Create 组合 PASS（plugin merge `821e6fa`），正向 Update/continuation 与真实 NF 仍 NOT_RUN/BLOCKED |
| 7 | SR-017 | OpenAMSM Event/Delivery Plugin 恢复 | ca-openamsm-plugin | 依赖 F03/F05、EC05 Owner Contract；当前 PR #1 Draft |
| 8 | SR-020 | Python Generic Host 参考实现审计 | ca-agent-demo | 为 F01/F03/F04/F05 提供可复用代码证据；不复制业务专用架构 |
| 9 | SR-022 | ca-runtime 执行内核设计审计 | ca-runtime | 与 F04 对照，区分采用、简化和排除的机制 |
| 10 | SR-016 | Skill Studio / AI Authoring 设计恢复 | ca-skill-studio-demo | 与 CA-SL、F08/F09 对齐；PR #258 已合并，部署状态独立验证 |
| 11 | SR-021 | Go Native Host 晋级目标审计 | ca-agent | 最后对照，不能改变 Next 当前 Python Host 决策 |

以上顺序是文档依赖和设计评审顺序，不是实施授权。每份 SR 必须完成设计章节、目标仓/固定 SHA、代码/测试差异、验收命令和非目标边界；评审通过后才可进入 READY。

### 3.2 Next 实施阶段

- 治理自动化：SR-001 VERIFIED、PR #32 MERGED（`7a0fac41e573021207ab8201bbc718c451e50`），AC-REV-01～10 PASS；SR-028 的 uv 实现和受信策略随 PR #115 合入 main，当前 IMPLEMENTED（#96 固定 main SHA 复验未完成，非 VERIFIED）。源 PR #97/#99/#112 superseded，其原始证据 SHA 保留。
- Phase A：SR-002（VERIFIED；PR #23 已集成；AC-002-01～08 PASS；EX-01 仍 NOT_RUN）。
- Phase B：**SR-003 VERIFIED（模块）**；[实施 PR #34](https://github.com/odango-chan/ca-agent-next/pull/34) 与 [治理回填 PR #41](https://github.com/odango-chan/ca-agent-next/pull/41) 均 MERGED。最终实施 Head `e8bcb1b` 与 Merge `32c7c1be` tree 一致；治理回填 Head `f3f59b54` 与 Merge `a899409` tree 一致。[CI #45815167442](https://github.com/odango-chan/ca-agent-next/actions/runs/45815167442)、[CI #45817800342](https://github.com/odango-chan/ca-agent-next/actions/runs/45817800342) 均 SUCCESS：Linux Python 3.12 + Windows Python 3.14 每平台 Plugin 87 / Host 52 / Review Context 80 tests PASS，Go Echo build、compileall 与证据采集 PASS；AC-003-01～04 均 PASS。系统 EX-02/03/04/18 仍 NOT_RUN；Provider v2 wire DTO 属 SR-010，不影响 SR-003 模块结论。
- Phase C：SR-004 的 SKILL.md-only 子阶段范围见 §2.4；Assurance 消费等待正式 Compiler 契约与 Bundle。
- Phase D：SR-005、SR-006。
- Phase E：SR-007。
- Phase F：SR-008。
- Phase G：SR-009 增量设计已纳入 #115 主干集成；ca-client-tools v1.3.0 已发布且 Plugin PR #7 合并，AC-009-04 生产 T0 classifier 模块阻塞解除；不得将模块 PASS 外推为 Host/Owner/Next 系统产品 PASS。Host 三元义务、Ext1、Next Host 与真实系统 E2E 仍 NOT_RUN；SR-010 系统 OM 组合仍待真实 Host/Owner 对端。
- Phase H：SR-011。
- Capability-first 新版本设计：[SR-029 v0.2.6](../SR/SR-029-Capability-first-Skill作者接口与Callable一对一绑定.md) / [Issue #40](https://github.com/odango-chan/ca-agent-next/issues/40)：**CA-SL 1.6.0-only / 完全无旧版兼容**。Provider 目标由历史查询 2/2 扩展为含 Codec READ 的 **3/3**；Owner 两项历史 Parser 必须分别签认，双移除/一删一留/双保留为纯业务 READ 分别形成 **22/22、23/23、24/24** 条件候选；任一未签认则成员数未冻结、不得发布。T1 不读 T2 Codec Result；Modify 0xC9/NGAP 未资格化 BLOCKED。F02/F03.05/F04/F06/F08/F09/EC02 均按候选设计约束，Compiler/Publisher/Runtime/Studio/Bundle 新契约尚未发布，不启动代码实施；下游 PR #46/#48 冲突另设集成任务，不直接修改。
- Compiler 外部发布依赖：SR-012、SR-013；SR-013 AC-013-01 当前修复后固定归档以 [PR #115 固定证据目录](../参考与审计/fixtures/ac-013-01/isolated-poc/README.md) 为唯一入口，完整 59 Blob（58 个清单覆盖文件 + SHA256SUMS）；Issue #102 detached checkout 复验 58/58、SHA256SUMS、audit_evidence.py、Python 18/18 PASS；`vet.log` NOT_ARCHIVED；不代表 Compiler 产品发布或整项 SR VERIFIED。

阶段顺序仅约束实际实施依赖，不限制独立设计评审。每个 SR 达到 READY 后，只有当前实施阶段的直接实施依赖满足才可启动；未满足的依赖只阻塞其消费者，不得阻塞独立 SR/AC。Goal 模式可将同一依赖批次中的多个 READY SR 合并执行，但不得跨越未满足的实施依赖或把 DRAFT SR 当成可执行任务。

### 3.3 实质修订与设计复评追踪

本轮 #46 以 1.6.0-only 的规范性内容实际替换旧 Compiler/Studio/Publisher 实施要求：EC02、SR-013 统一新 Parser/BuildRequest/Binding；F09/SR-016、SR-025 重写新版本验收；F02/F03/F03.05/F04/F06/F08 修正新旧规范冲突；SR-005～011 分开四类依赖、定义模块 AC；SR-012 和 SR-017～023 明确设计移交的独立静态 AC。设计评审与实际发布、实施和系统 E2E 分离，**当前 24 项实施 SR 仍为 DRAFT**；新 1.6.0 机器 Schema、正式 Owner/Compiler/Bundle 发布物尚未交付，产品验收 NOT_RUN。

## 4. 当前基线说明
- SR-002 设计 PR [#20](https://github.com/odango-chan/ca-agent-next/pull/20) 已 MERGED（`281ccb957b9222e72175e210d1afed177aa8a14f`）；实施 PR [#23](https://github.com/odango-chan/ca-agent-next/pull/23) 已 MERGED（`49964464e19d13d219ea0b3513d2223fe81d2435`）；设计 Issue #19 与治理 Issue #21 已关闭。SR-002 为 VERIFIED，AC-002-01～08 PASS；EX-01、CPython 3.11/3.12/3.13 矩阵及 DeepSeek Harness 仍 NOT_RUN。实施 Issue [#22](https://github.com/odango-chan/ca-agent-next/issues/22) 由本次证据回填 PR #25 合并关闭。

- 设计来源：ca-agent-next PR #1 的架构、设计、规范和 Acceptance 文档。
- PR #1：已合并；只代表设计文档变更。
- Next Runtime：README 声明尚无已验收 Runtime 实现。
- 当前 37 项 SR 中 4 VERIFIED（SR-001/002/003/024）、2 IMPLEMENTED（SR-015/SR-028）、31 DRAFT、0 IN_PROGRESS。SR-028 主干实现已落地但固定 main SHA 的独立复验未完成；SR-024 仅历史 v1alpha5 Publisher，SR-013 PoC 不改变 DRAFT。
- Issue #12 是设计恢复历史追踪；有效基线已经由 #115 合入 main，剩余外部 SR 和真实产品 AC/EX/OM 必须独立验证并逐项追踪。
- 恢复设计分支已由 PR #115 选择性收编并于 2026-11-28 合入 main（merge `574ca511`）；PR #46 先前仅合入恢复分支的历史事实保留，EX-01 仍 NOT_RUN。
- ca-agent-demo、ca-client-tools、ca-skill-compiler、ca-skills 和 ca-openamsm-plugin 的现有代码/PR 只能作为外部复用或依赖证据，不能自动算作 Next SR 已实施。

## 修订记录

| 日期 | 版本 | 修订者/模型 | 章节 | 修改内容 | 原因 | 关联 |
|---|---|---|---|---|---|---|
| 2026-11-25 | 0.2.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 收编既有 SR-001，并建立 Phase A～H 的 10 项初始 SR | 统一需求编号和设计实施追踪 | SR-001～SR-011 |
| 2026-11-25 | 0.2.1 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 补齐文档版本与评审范围声明 | 落实正式文档版本和评审范围继承规则 | SR-001～SR-011 |
| 2026-11-25 | 0.2.2 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 统一 SR-002～SR-011 文件名和标题为中文 | 落实文档命名规范，保留 SR ID 不变 | SR-002～SR-011 |
| 2026-11-25 | 0.2.3 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 刷新需求追踪、目录或证据引用 | 对齐最新分支与 IR/SR 基线 | 见关联 SR |
| 2026-11-25 | 0.2.4 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 明确跨仓 SR 登记及证据回填 | 统一跨仓入口 | 见关联 SR |
| 2026-11-25 | 0.2.5 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 更新 EC02 归档与追踪 | 对齐中央设计及 Compiler #61 | SR-012 |
| 2026-11-25 | 0.2.6 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | Codex 登记 Compiler 实施 SR | 对齐跨仓实施门槛 | SR-013 |
| 2026-11-25 | 0.2.6 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | Codex / GPT-6 · §1–4 · 登记分仓 SR 与真实基线状态 | 跨仓设计移交 | IR-006 |
| 2026-11-25 | 0.2.8 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 将 SR-015～SR-024 按功能依赖排序，区分文档恢复批次与 Next 实施阶段；记录 PR #13 与 Issue #12 的真实边界，并注明 AC-013-01 隔离 PoC PASS | 避免 DRAFT 被误判为可执行，区分 PoC 与产品发布 | Issue #12；SR-013、SR-015～SR-023 |
| 2026-11-25 | 0.2.9 | GPT-6.2（ChatGPT） | §1～4 | 明确 SR-009 的 Plugin staging 边界与 SR-010 的 Next Host ArtifactStore/Channel 实施范围 | 使 F05 的 Host/Plugin 责任有唯一 SR 归属 | Issue #12；SR-009、SR-010 |
| 2026-11-25 | 0.3.0 | GPT-6.2（ChatGPT） | §2～4 | 新增 SR-024 Host Context Interface Package Publisher；调整跨仓设计恢复顺序；将 AC-013-01 标记为报告 PASS、证据未归档、独立复核未运行 | 修复 SR-020 编号冲突，避免把 PoC 报告误作产品验收 | Issue #12/#14；IR-006；SR-013、SR-020、SR-024 |
| 2026-11-25 | 0.3.1 | GPT-6.2（ChatGPT） | §2～4 | 明确 AC-013-01 报告性 PASS 与证据未归档状态，更新多 PR 内容协调规则 | 保持 DRAFT/READY/IMPLEMENTED 状态严格分离 | Issue #12/#14；PR #11/#13/#15/#16/#18 |
| 2026-11-25 | 0.3.2 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 同步当前权威设计或审计证据 | 核对 Issue #12 与固定提交 | 见就绪审计 |
| 2026-11-25 | 0.3.3 | GPT-6.2（ChatGPT） | §2～4 | 新增 ca-client-tools MAS Owner Development Interface Package Publisher SR-025，并将其置于 SR-015 设计之后、SR-024 Host Publisher 之前 | 按目标仓分离 Owner 与 Host Publisher，避免把中央设计 SR 当作外部代码实施 SR | Issue #12；SR-015、SR-016、SR-024、SR-025 |
| 2026-11-25 | 0.3.4 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | Codex / GPT-6 · 同步 Publisher 身份、版本和验收边界 | 对齐当前架构与实施门禁 | Issue #12 |
| 2026-11-25 | 0.3.5 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | Codex / GPT-6 · §3～4 区分文档检查、实现和独立审批条件 | 对齐当前架构与实施门禁 | Issue #12 |
| 2026-11-26 | 0.3.6 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 更新新增两项跨仓生产端 SR 的当前统计；登记新 SR 和 IR 归属 | 对齐跨仓实现与独立复验 | Issue #12 |
| 2026-11-26 | 0.3.7 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 登记 SR-002 设计修订 Issue #19 和模块/系统验收分层；保持 26 项 SR 全部 DRAFT | 让 SR 索引反映设计评审与实施门禁的真实区别 | Issue #19；SR-002～SR-007 |
| 2026-11-26 | 0.3.8 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 回填 Draft PR #20 与恢复分支目标；未改变 SR 状态和验收执行状态 | 保持索引与 GitHub 评审入口一致 | Issue #19；PR #20 |
| 2026-11-26 | 0.3.9 | GPT-6.2（ChatGPT） | §2～§4 | 同步 SR-002 v0.2.4、SR-003 v0.2.3 与 F01 v0.3.4 的追踪入口 | 使 SR 清单、依赖和设计评审状态与权威文档一致 | IR-002；SR-002；SR-003；Issue #19；PR #20 |
| 2026-11-26 | 0.3.10 | GPT-6.2（ChatGPT） | §2～§4 | 同步 SR-002 v0.2.5、SR-003 v0.2.4 与 F01 v0.3.5 的追踪入口。 | 使 SR 清单、依赖和设计评审状态与权威文档一致。 | IR-002；SR-002；SR-003；Issue #19；PR #20 |
| 2026-11-26 | 0.3.11 | GPT-6.2（ChatGPT） | §2、§4 | 同步 SR-002 PR #20 Ready for review 状态，SR 仍为 DRAFT、AC/EX 仍 NOT_RUN。 | 保持 SR 索引与实际 PR 状态一致，避免误判实施门禁。 | SR-002；Issue #19；PR #20 |
| 2026-11-26 | 0.3.12 | GPT-6.2（ChatGPT） | §2～§4 | 同步 SR-002 v0.2.6、SR-003 v0.2.4、F01 v0.3.5 与 Acceptance v0.3.7 | 使 SR 清单、依赖和验收状态与权威文档一致 | IR-002；SR-002；SR-003；Issue #19；PR #20 |
| 2026-11-26 | 0.3.13 | GPT-6.2（ChatGPT） | §1～§4 | 同步 SR-002 READY、SR-003 实施依赖语义及 SR 管理规范阶段门禁；保持 AC/EX NOT_RUN。 | 让索引只反映真实直接依赖，不把系统 EX 或后续实现阻塞提前传递。 | Issue #19；Issue #21；PR #20；SR-002；SR-003 |
| 2026-11-26 | 0.3.14 | GPT-6.2（ChatGPT） | §1～§4 | 修正 SR-002/SR-003 对 F01 的当前版本引用为 v0.3.6，并清理索引中“全部 SR 仍 DRAFT”的过期概括。 | 保持权威设计版本与当前 SR 状态一致。 | Issue #19；Issue #21；F01 v0.3.6；SR-002；SR-003；PR #20 |
| 2026-11-26 | 0.3.15 | GPT-6.2（ChatGPT） | §3～§4 | 登记 SR-002 独立实施 Issue #22，并保持 SR-003 DRAFT、实施依赖 SR-002 VERIFIED 的边界。 | 完成 READY→实施 Issue 的追踪闭环，不把设计 Issue 当作代码任务。 | Issue #19；Issue #21；Issue #22；PR #20 |
| 2026-11-26 | 0.3.16 | GPT-6.2（ChatGPT） | §1～§4 | 将 SR-002 更新为 VERIFIED，回填 PR #20/#23 的合并状态和 AC-002-01～08 PASS；保持 SR-003 DRAFT 与 EX-01 NOT_RUN。 | 使 SR 索引反映模块实现和验收的真实状态，不把系统级 EX 或其他 SR 的未完成状态传播为 SR-002 阻塞。 | Issue #22；PR #20；PR #23；SR-002 v0.2.10 |
| 2026-11-26 | 0.3.17 | GPT-6.2（ChatGPT） | §1～§4 | 将 SR-001/SR-003/SR-024 更新为 READY，并登记 Issue #27/#28/#252；同步 SR-002 VERIFIED 后的 SR-003 启动门槛 | 使索引反映最新设计审查、实施追踪和并行 SR-002 证据，不将系统 EX-01 混入模块门禁 | Issue #26～#28；ca-agent-demo #252；PR #25；PR #29 |
| 2026-11-26 | 0.3.18 | GPT-6.2（ChatGPT） | §1～§3、§5 | 将 SR-003 实施状态从等待 PR #29 改为按最终恢复分支集成 SHA 启动；保留 SR-002 VERIFIED 与 1 VERIFIED / 3 READY / 22 DRAFT 统计。 | 消除已满足门禁的过期等待表述，并使实施入口绑定最终设计基线。 | Issue #26～#28；PR #29；SR-002、SR-003 |
| 2026-11-26 | 0.3.19 | GPT-6.2（ChatGPT） | §1～§3 | 登记 SR-028 DRAFT，更新为 27 项 SR，并明确 SR-028 只有设计 Issue #35、尚无实施授权 | 建立 Python 工程工具链需求到 IR-007/G02/SR-028 的追踪，不把设计工作误作代码实施 | Issue #35；IR-007；G02；SR-028 |
| 2026-11-26 | 0.3.20 | GPT-6.2（ChatGPT） | §1～§3 | 修正 SR 总索引正文中的 26 项/22 DRAFT 过期统计，并同步 G02/SR-028 v0.1.1 命令前置 | 保证状态头部、统计正文和 SR 清单一致 | Issue #35；IR-007；G02；SR-028 |
| 2026-11-26 | 0.3.21 | GPT-6.2（ChatGPT） | §1～§3 | 回填 SR-001 最终 AC-REV-01～10 PASS、78 项专项测试和 Run 45791388839；明确 PR #32 未合并 | 区分验收完成与集成完成，避免 AC 状态和 PR 状态混淆 | Issue #27；PR #32；Run 45791388839 |
| 2026-11-26 | 0.3.22 | GPT-6.2（ChatGPT） | §1～§3 | 更新 SR-001 最新 HEAD 9d061c0、80 项专项测试和 Run 45793336377 | 回填最终代码块/注释/重复声明反例的验收结果，保持 PR 未合并门禁 | Issue #27；PR #32；Run 45793336377 |
| 2026-11-26 | 0.3.23 | GPT-6.2（ChatGPT） | §1～§3 | 回填 SR-001 VERIFIED，合计 2 VERIFIED/2 READY/23 DRAFT | 与必需 AC 和合并状态一致 | Issue #27；PR #32；PR #36 |
| 2026-11-26 | 0.3.24 | GPT-6.2（ChatGPT） | §3、修订记录 | 消除正文中残留的 1 VERIFIED / 3 READY 旧统计，统一为 2 VERIFIED / 2 READY / 23 DRAFT | 保持头部、列表和统计段落完全一致 | Issue #27；PR #32；PR #36 |
| 2026-11-26 | 0.3.25 | GPT-6.2（ChatGPT） | §1～§3、修订记录 | 在最新 27 项 SR 基线上登记 SR-015 READY，统计更新为 2 VERIFIED / 3 READY / 22 DRAFT；保留 SR-001 VERIFIED、SR-028 DRAFT 和 PR #36 的原有证据 | 解决 PR #37 与并行治理提交的分支冲突，不覆盖已集成的 SR-001/G02 变更 | Issue #12；SR-015；PR #37 |
| 2026-11-26 | 0.3.26 | GPT-6.2（ChatGPT） | §1～§4、修订记录 | 回填 PR #37 MERGED，将 SR-015 标为 IMPLEMENTED；27 项状态为 2 VERIFIED / 2 READY / 1 IMPLEMENTED / 22 DRAFT | 按 SR 状态机区分文档迁移完成与验收 VERIFIED，保留 SR-001、SR-028 并行结果 | Issue #12；SR-015；PR #37 |
| 2026-11-26 | 0.3.27 | GPT-6.2（ChatGPT） | §1～§4 | 回填 ca-agent-demo PR #253 合并、Issue #252 关闭及 AC-024-01～07 PASS；SR-024 转 VERIFIED；同步 SR-003 的设计 READY / 实施 IN_PROGRESS 与本地模块 AC 证据 | 消除 SR-024 已完成仍显示 READY 的过期状态，并区分 SR-003 设计门禁、实施进度与未运行的 CI/系统 EX | Issue #12；ca-agent-demo #252/#253；SR-024 v0.1.12；SR-003；PR #34 |
| 2026-11-26 | 0.3.28 | GPT-6（ChatGPT） | 文档头、§3.2、修订记录 | 保留 SR-024 VERIFIED 与 SR-003 设计 READY / 实施 IN_PROGRESS；回填 PR #34 Merge 候选 Base SHA | 与最新恢复分支一致，不能将历史 AC 结果升级为候选 Head PASS | Issue #28；PR #34 |
| 2026-11-26 | 0.3.29 | GPT-6（ChatGPT） | 文档头、§3、修订记录 | 以新 Head 的 CI success 替换等待验证状态 | 不将模块测试等同系统验收 | Issue #28；PR #34；[CI #45814208662](https://github.com/odango-chan/ca-agent-next/actions/runs/45814208662) |
| 2026-11-26 | 0.3.30 | GPT-6（ChatGPT） | §1～4 | SR-003 IMPLEMENTED，主状态统计更新为 3/2/22 | 满足实现合并后的 SR 状态回填 | Issue #28；PR #34；Merge `32c7c1be` |
| 2026-11-26 | 0.3.31 | GPT-6（ChatGPT） | 文档头、§1～4、修订记录 | SR-003 模块 VERIFIED，27 项统计 4 VERIFIED / 1 IMPLEMENTED / 22 DRAFT；附双平台 CI、merge tree 证据 | 与权威 SR-003/Acceptance 最新状态一致，EX 保持 NOT_RUN | Issue #28；PR #34/#41；CI #45815167442/#45817800342 |
| 2026-11-26 | 0.3.32 | GPT-6.2（ChatGPT） | §3.2、修订记录 | 记录 SR-004 v0.2.0 当前 DRAFT/NOT READY、模块 AC 和 SR-013/SR-027 的实际设计依赖 | 避免将外部发布依赖尚未完成的 Assurance 路径误判为可实施 | Issue #43；SR-004；SR-013；SR-027 |
| 2026-11-26 | 0.3.33 | GPT-6.2（ChatGPT） | §3.2、修订记录 | 将 SR-004 引用更新至 v0.2.1，确认新 Runtime Artifact 字段映射仍由 Compiler #61 冻结 | 防止 SR 索引引用过期 SR 版本 | Issue #43；SR-004；SR-013 |
| 2026-11-26 | 0.3.34 | GPT-6.2（ChatGPT） | §3.2、修订记录 | 将 SR-004 引用更新至 v0.2.3，并纳入 Agent Skills Front Matter 契约 | 保持 SR 索引与最新导入设计一致 | Issue #43；SR-004 |
| 2026-11-26 | 0.3.35 | GPT-6.2（ChatGPT） | Phase C、修订记录 | SR-004 指向 v0.2.4，新增 1.6.0/SR-029 Capability Binding 正式发布直接依赖 | 不提前把 Compiler v1alpha5 when 当成 1.6.0 完成；SR 仍 DRAFT | Issue #40/#43；SR-004；SR-029；SR-013 |
| 2026-11-26 | 0.3.36 | GPT-6.2（ChatGPT） | Phase C、修订记录 | SR-004 v0.2.5 明确只接受 CA-SL 1.6.0 新 Artifact，拒绝旧包、兼容、fallback 与迁移 | 保持 1.6.0 单版本验收门禁；SR-004 仍 DRAFT | Issue #40/#43；SR-004；SR-029 |
| 2026-11-26 | 0.3.37 | GPT-6（ChatGPT） | SR 清单、§3.2、§4、修订记录 | 新增 SR-029 设计待评审，28 项 SR 统计更新为 4 VERIFIED / 1 IMPLEMENTED / 23 DRAFT，约束 1.6.0-only 无兼容 | 将设计待评审与实施 READY 分开并追溯 IR-008 / Issue #40 | Issue #40；SR-029；IR-008 |
| 2026-11-26 | 0.3.38 | GPT-6（ChatGPT） | 文档互引与修订记录 | 刷新当前生效版本引用：当前 SR-004 文档版本已刷新为设计待评审，实施仍 DRAFT | 防止待审文档引用旧版本 | Issue #40；SR-029 | 
| 2026-11-26 | 0.3.39 | GPT-6（ChatGPT） | Phase C、修订记录 | 将 SR-004 最新待评审版本对齐 v0.2.7；维持 28 项 SR（4 VERIFIED / 1 IMPLEMENTED / 23 DRAFT） | 不把审核状态误认为下游实施 READY | Issue #40/#43；PR #45 |
| 2026-11-26 | 0.3.40 | GPT-6（ChatGPT） | 文档头、设计评审、修订记录 | 为全部 23 项 DRAFT SR 建立独立设计待评审矩阵；实施状态统计仍为 4/1/23 | 明确评审请求与实施 READY 独立，不假设 1.6.0 外部产物已发布 | Issue #12/#40/#43；SR-004～SR-029 |
| 2026-11-26 | 0.3.41 | GPT-6（ChatGPT） | 现行 1.6.0 权威设计与审核追踪 | 与 #46 实质设计整改一致，更新当前版本、Owner 1.6.0 Publisher 和模块 AC 边界 | 消除旧 Development 1.0.0 误导与设计/实施状态混淆 | Issue #12/#40；PR #46 |
| 2026-11-26 | 0.3.42 | GPT-6（ChatGPT） | SR 清单、设计待评审矩阵、Publisher 顺序与修订记录 | 将新增 SR-030 纳入唯一 1.6.0 Host Context Schema-only Publisher；把 SR-024 明确标为历史 v1alpha5 Publisher；统计更新为 29 项 SR / 4 VERIFIED / 1 IMPLEMENTED / 24 DRAFT | 避免把旧 Development Publisher 的 VERIFIED 误认为新版 Schema-only Package 已发布 | Issue #12/#40；SR-024、SR-030；PR #46 |
| 2026-11-26 | 0.3.43 | GPT-6（ChatGPT） | §2.1、SR-013/SR-016/SR-030 评审焦点、修订记录 | 将 Schema-only Package / zero Capability roots 的新 AC-013-06 纳入 SR-013 评审焦点，并明确 SR-016 消费与 SR-030 Publisher 的联合验收关系 | 让 24 项 DRAFT 的评审矩阵与 F08/EC02/SR-013/F09/SR-016 的最新闭环一致 | Issue #12/#40；SR-013、SR-016、SR-030；PR #46 |
| 2026-11-26 | 0.3.44 | Codex / GPT-6 | 当前设计入口与修订记录 | 对齐本轮 Importer、Compiler 或 Publisher 的阶段门槛与引用版本 | 供评审者按同一提交核对生产和消费证据 | Issue #12/#40/#43，PR #46 |
| 2026-11-27 | 0.3.45 | Codex / GPT-6 | 24 项设计评审表 | 逐 SR 回填固定提交的独立结论与复评范围 | 落实首轮独立评审，区分设计依据与实测证据 | Issue #12，PR #46 |
| 2026-11-27 | 0.3.46 | Codex / GPT-6 | §2.1、3.1 | 逐项登记第二轮独立评审范围与修订门槛 | 落实 PR #46 第二轮独立评审 | Issue #12，PR #46 |
| 2026-11-27 | 0.3.47 | GPT-6（ChatGPT） | §2.1、§3.2、修订记录 | 记录 SR-009 AC-009-04 completion 增量复评与模块/系统实施顺序 | 不把第二轮认可范围擅自扩展或把 Echo E2E 误作插件模块启动条件 | Issue #12；PR #46；SR-009 |
| 2026-11-27 | 0.3.48 | GPT-6（ChatGPT） | §2.1～2.2、修订记录 | 十项第二轮需修订的设计登记第三轮自评候选，十二项限定认可保留，SR-026/027 精确列缺件；主状态 24 DRAFT 不变 | 为外部独立评审形成逐项可复核入口，禁止把作者自评误作实施 READY | Issue #12；PR #46；SR-004～030 |
| 2026-11-27 | 0.3.49 | GPT-6（ChatGPT） | §2.1～2.2、修订记录 | 调整第三轮自评段落与原有规范性来源警示的阅读顺序，改用稳定文件路径 | 避免拆断规范性段落或误导评审者访问未经核实的自动生成锚点 | Issue #12；PR #46 |
| 2026-11-27 | 0.3.50 | GPT-6（ChatGPT） | 文档头、§1、修订记录 | 同步 SR 管理规范 v0.8.0 的 GitHub 正式评审留存要求；明确 PR #46 第三轮独立评审尚未留存、READY=0 | 防止仅凭作者自评或聊天结论推进 SR 状态 | Issue #12；PR #46 |
| 2026-11-27 | 0.3.51 | GPT-6（ChatGPT） | 文档头、§1、修订记录 | 同步独立评审模型身份规则：允许同一 GitHub 账号由不同模型承担独立评审，区分模型结论与 GitHub Review event | 与 SR 管理规范 v0.8.1 一致，避免账号身份误判评审独立性 | Issue #12；PR #46 |
| 2026-11-27 | 0.3.52 | GPT-6（ChatGPT） | 文档头、§2.1～2.2、修订记录 | 回填独立模型 评审评论 #6082541121 的固定 Head/Base、19/3/2 结论和 29 条 inline 留痕；明确第二轮原始 Review 证据不可访问；将自评矩阵替换为真实独立评审结果 | 处理 R3-GOV-01，避免将仓内登记或作者自评冒充正式独立审批，并确保新 Head 不继承旧 Review 结论 | Issue #12；PR #46；评审评论 #6082541121 |
| 2026-11-27 | 0.3.53 | GPT-6.2（ChatGPT） | 文档头、§2.1、§2.2、§3.2、修订记录 | 记录 SR-028 专项独立 评审评论 #6082874849 的固定 Head/Base 与 CHANGES_REQUESTED 结论，覆盖旧 Head 限定认可；同步 Issue #12 整改状态 | 防止 SR-028 继续沿用已被新专项复评推翻的旧 Head 结论，保持 READY=0 | Issue #12；PR #46；评审评论 #6082874849；SR-028 v0.2.6 |
| 2026-11-27 | 0.3.54 | GPT-6.2（ChatGPT） | 文档头、§2.1.1、§2.2、§3.2、修订记录 | 回填 SR-028 第四轮独立 评审评论 #6083225844 的固定 Head/Base、0 P0/4 P1/3 P2、AC 设计结论与产品 NOT_RUN；记录第四轮整改已推送并等待新 Head 复评 | 不沿用已被第四轮复评覆盖的旧 7 P1/2 P2 结论，不提前提升 READY | Issue #12；PR #46；评审评论 #6083225844；G02 v0.2.5；SR-028 v0.2.7 |
| 2026-11-27 | 0.3.55 | GPT-6.2（ChatGPT） | 文档头、§2.1.1、§2.2、§3.2、修订记录 | 回填 SR-028 第五轮独立 评审评论 #6083641266 的固定 Head/Base、0 P0/1 P1/3 P2 与 R028-17～20；记录第五轮整改已推送的 G02 v0.2.6 / SR-028 v0.2.8 版本与第六轮复评门槛，READY=0、产品 AC NOT_RUN 不变 | 防止 SR 索引沿用第四轮问题统计或将本轮文档整改误认为产品实施/READY | Issue #12；PR #46；评审评论 #6083641266；G02 v0.2.6；SR-028 v0.2.8 |
| 2026-11-27 | 0.3.56 | Codex / GPT-6 | §2.3 | 归档 23 项评审和两项整改的复评范围 | 区分原评审结论、设计修订与实施状态 | Issue #12、#71、#90；PR #46 |
| 2026-11-27 | 0.3.57 | Codex / GPT-6 | 分阶段门槛与追踪 | 登记 21 项下一阶段与直接依赖 | 依独立评审启动限定范围 | Issue #12；PR #46 |
| 2026-11-27 | 0.3.58 | GPT-6.2（ChatGPT） | 文档头、§2.1.1、§2.2、SR-028 状态行、修订记录 | 回填第六轮 评审评论 #6083872622 固定 Head/Base 与 0 P0/1 P1/2 P2；登记 R028-21～23 及方案 B 整改；同步 G02 v0.2.7、SR-028 v0.2.9 与第七轮复评门槛 | 保留前五轮历史结论并明确当前唯一阻断项；不将文档整改误报为 READY 或产品验收 | Issue #12；PR #46；评审评论 #6083872622；G02 v0.2.7；SR-028 v0.2.9 |
| 2026-11-27 | 0.3.59 | kimi-k3.1-pro | §2.4、修订记录 | 回填 SR-012 固定源报告和限定 AC 结果，主状态 DRAFT 不变 | 记录已完成的静态核验与未运行的源仓回链/产品门禁 | Issue #95；SR-012 |
| 2026-11-27 | 0.3.60 | kimi-k3.1-pro | §2.4、修订记录 | 回填 SR-013 归档 FAIL 及三处缺陷，保留历史结果与其他 AC 原状态 | 不将文件集合匹配扩大为完整归档 PASS 或产品复跑 | Issue #95；SR-013 |
| 2026-11-27 | 0.3.61 | kimi-k3.1-pro | §2.4、修订记录 | 回填 SR-020～022 限定静态 PASS、原文证据和各自 03 NOT_RUN | 固定 Host/Runtime 移交证据且不改变产品状态 | Issue #95；SR-020～022 |
| 2026-11-27 | 0.3.62 | kimi-k3.1-pro | §2.4、修订记录 | 回填 SR-017 静态 PASS/FAIL 分层及 F06 缺项 | 不把 Draft 候选或静态权责映射冒充 Plugin 实施/验收 | Issue #95；SR-017 |
| 2026-11-27 | 0.3.63 | kimi-k3.1-pro | §2.4、修订记录 | 回填 SR-018/019 静态 FAIL/PASS 分层及联合证据缺项 | 不用历史 Owner/peer 实现或场景替代当前静态正确性和运行验收 | Issue #95；SR-018/019 |
| 2026-11-27 | 0.3.64 | kimi-k3.1-pro | §2.4、修订记录 | 回填 SR-016/030 限定静态 PASS 与产品 BLOCKED/NOT_RUN | 区分 Studio 状态模型、固定 Schema 字节与未实施产品验收 | Issue #95；SR-016/030 |
| 2026-11-27 | 0.3.65 | kimi-k3.1-pro | §2.4、修订记录 | 回填 SR-023 历史规范 01～03 静态 PASS 与新版 04 BLOCKED | 区分历史语言移交与新版 Compiler/Bundle/Importer 验收 | Issue #95；SR-023 |
| 2026-11-26 | restore-0.3.30-restore（历史分支） | GPT-6（ChatGPT） | §1～4 | SR-003 IMPLEMENTED，主状态统计更新为 3/2/22 | 满足实现合并后的 SR 状态回填 | Issue #28；PR #34；Merge `32c7c1be` |
| 2026-11-26 | restore-0.3.30-refresh（历史分支） | GPT-6.2（ChatGPT） | 文档头、§2～§4 | SR-025 v0.1.7 设计 READY 并创建 ca-client-tools #43；更新 27 项 SR 统计为 3 VERIFIED / 2 READY / 1 IMPLEMENTED / 21 DRAFT；回填 PR #34 MERGED 到恢复分支 | 完成 SR READY → 目标仓 Issue 的交接，并纠正 PR #34、SR-025 和总统计的过期状态 | Issue #12、#28；IR-006；SR-003、SR-025；ca-client-tools #43；PR #34 |
| 2026-11-26 | restore-0.3.31-restore（历史分支） | GPT-6（ChatGPT） | 文档头、§1～4、修订记录 | SR-003 模块 VERIFIED，27 项统计 4 VERIFIED / 1 IMPLEMENTED / 22 DRAFT；附双平台 CI、merge tree 证据 | 与权威 SR-003/Acceptance 最新状态一致，EX 保持 NOT_RUN | Issue #28；PR #34/#41；CI #45815167442/#45817800342 |
| 2026-11-26 | restore-0.3.31-refresh（历史分支） | GPT-6.2（ChatGPT） | §1、§3 | 将 SR-025 版本同步为 v0.1.7；补齐 PR #34 MERGED 到恢复分支与 SR-025 READY/#43 OPEN 的索引摘要 | 保持 SR 清单、顶部摘要和目标仓 Issue 入口一致 | Issue #12、#28；IR-006；SR-003、SR-025；PR #34；ca-client-tools #43 |
| 2026-11-27 | restore-0.3.32（历史分支） | GPT-6.2（ChatGPT） | 文档头、§1～§4 | 将 SR-003 从旧分支快照 READY/IN_PROGRESS 纠正为当前模块 VERIFIED；SR-025 保持 READY，统计更新为 4 VERIFIED / 1 READY / 1 IMPLEMENTED / 21 DRAFT | 保留恢复分支 PR #41/#42 后续模块验收证据，避免状态分叉导致 SR 索引倒退 | Issue #53；Issue #12；SR-003、SR-025；PR #34/#41/#42；ca-client-tools #43 |
| 2026-11-27 | restore-0.3.33（历史分支） | GPT-6.2（ChatGPT） | §4、修订记录 | 明确 PR #13 CLOSED/superseded，回填 restore HEAD `34e99e0`、PR #34/#41/#42 合并链与 PR #54 仅进入 restore 的边界 | 修复 PR #13 OPEN/CLOSED 冲突，并确保 SR 状态索引不把恢复分支合并误报为 main 集成 | Issue #53；Issue #12；PR #13/#34/#41/#42/#54 |
| 2026-11-27 | restore-0.3.34（历史分支） | GPT-6.2（ChatGPT） | §4、修订记录 | 保留 0.3.30/0.3.31 restore 与 refresh 两侧的原始修订记录并增加来源后缀 | 避免同号历史记录互相覆盖；不改变 27 项权威 SR 状态及 4/1/1/21 统计 | Issue #53；PR #54；SR-003、SR-025 |
| 2026-11-27 | restore-0.3.35（历史分支） | GPT-6.2（ChatGPT） | 文档头、修订记录 | 删除元数据块末行多余反斜杠，避免 CommonMark 将其渲染为字面字符 | 保持文档头元数据渲染正确，不改变 SR 状态及 4/1/1/21 统计 | Issue #53；PR #54；R3-P3-01 |
| 2026-11-26 | restore-0.3.32-pr44（历史分支） | GPT-6.2（ChatGPT） | §3.2、修订记录 | 记录 SR-004 v0.2.0 当前 DRAFT/NOT READY、模块 AC 和 SR-013/SR-027 的实际设计依赖 | 避免将外部发布依赖尚未完成的 Assurance 路径误判为可实施 | Issue #43；SR-004；SR-013；SR-027 |
| 2026-11-26 | restore-0.3.33-pr44（历史分支） | GPT-6.2（ChatGPT） | §3.2、修订记录 | 将 SR-004 引用更新至 v0.2.1，确认新 Runtime Artifact 字段映射仍由 Compiler #61 冻结 | 防止 SR 索引引用过期 SR 版本 | Issue #43；SR-004；SR-013 |
| 2026-11-26 | restore-0.3.34-pr44（历史分支） | GPT-6.2（ChatGPT） | §3.2、修订记录 | 将 SR-004 引用更新至 v0.2.3，并纳入 Agent Skills Front Matter 契约 | 保持 SR 索引与最新导入设计一致 | Issue #43；SR-004 |
| 2026-11-26 | restore-0.3.35-pr44（历史分支） | GPT-6.2（ChatGPT） | Phase C、修订记录 | SR-004 指向 v0.2.4，新增 1.6.0/SR-029 Capability Binding 正式发布直接依赖 | 不提前把 Compiler v1alpha5 when 当成 1.6.0 完成；SR 仍 DRAFT | Issue #40/#43；SR-004；SR-029；SR-013 |
| 2026-11-27 | restore-0.3.37（历史分支） | Codex | 整合 | Phase B 已验收证据与 Phase C 导入前置条件 | 对齐 #54 恢复基线与 #44 导入设计 | Issue #40、#43；PR #44 |
| 2026-11-27 | restore-0.3.40（历史分支） | GPT-6.2（ChatGPT） | SR 清单、Phase C、修订记录 | 整合 Capability-first 设计及 SR-029/IR-008 追踪，实施和产品发布仍 NOT_RUN | 整合 #45 的 1.6.0-only 设计增量并保留恢复分支当前状态，避免回滚 #44 与后续修订。 | Issue #12/#40/#43；PR #44/#45 |
| 2026-11-27 | restore-0.3.41（历史分支） | GPT-6.2（ChatGPT） | SR 清单、Phase C、修订记录 | 同步 1.6.0-only Compiler/Authoring 设计修订后的当前版本引用，保留 28 SR / 8 IR 状态与未发布门槛。 | 保证跨文档依赖指向同一组最新设计版本，避免评审与 Harness 使用过期契约。 | Issue #12/#40/#43；SR-004/013/027/029；PR #45 |
| 2026-11-27 | restore-0.3.42（历史分支） | GPT-6.2（ChatGPT） | SR 清单、Phase C、修订记录 | 同步 Compiler 1.6.0-only 新契约的 M.3 / Request Schema Owner Gate 与跨文档当前版本引用；旧 v1alpha5 仅保留历史冻结语义。 | 避免将历史 v1alpha5 规范或 DTO 隐式复用为 CA-SL 1.6.0 的规范性输入。 | Issue #40；SR-004/013/027/029；EC02；F08；PR #45 |
| 2026-11-27 | restore-0.3.43（历史分支） | GPT-6.2（ChatGPT） | 当前版本/依赖指针、修订记录 | 对齐 EC02 v0.2.12、F08 v0.3.16、F09 v0.3.16 和审计 v0.4.53；不改变历史证据与 SR 状态 | 避免评审与 Harness 误引用旧版；保持 1.6.0 NOT_RELEASED 与 DRAFT 边界。 | Issue #40/#43；PR #45；SR-004/013/027/029 |
| 2026-11-27 | restore-0.3.44（历史分支） | GPT-6.2（ChatGPT） | §4 当前基线说明、修订记录 | 纠正正文当前 SR 总计 27/21 与顶部当前 28/22 不一致；保留历史评审统计 | 修复审阅时点与当前权威状态混写，不改变任何 SR 状态 | Issue #40/#12；PR #45；SR-029 |
| 2026-11-27 | restore-0.3.45（历史分支） | GPT-6.2（ChatGPT） | Phase C、修订记录 | 将 SR-004 当前版本指针更新至 v0.2.13 | 保持 SR 索引与当前需求记录一致 | Issue #40/#43；PR #45；SR-004 |
| 2026-11-27 | restore-0.3.46（历史分支） | GPT-6.2（ChatGPT） | SR 总索引 §3.2 | 将 SR-004 Assurance 路径的 Compiler 实施依赖统一指向 #62，并保留 SR-023 的 v1alpha5 历史记录。 | 让阶段索引反映实际的新实施追踪且不改变 SR-004 DRAFT 状态。 | Issue #40/#62；PR #45 |
| 2026-11-28 | restore-0.3.47（历史分支） | GPT-6（ChatGPT） | §3.2/Phase C | 同步 SR-004 v0.2.15、SR-029 v0.2.6、Provider Codec 3/3 与 Owner Parser 待决；保持 28 SR 阶段统计原样 | 保留设计/产品状态分离，登记第六轮 P1 的正式冻结依赖 | Issue #40/#113；PR #45；SR-026/029 |
| 2026-11-28 | 0.3.66 | GPT-6（ChatGPT） | SR 数量、#45/#46 设计与第七轮时点回填、修订记录 | 三方整合后保持 29 个唯一 SR（新增 SR-030），明确 #46 历史第六轮失败已被第七轮设计评审取代；保留 #99 未合并的候选产品证据与 #45 1.6.0-only 决策 | 避免把历史时点状态冒充最新状态，防止 READY/VERIFIED 混同 | Issue #12；#40；#96；PR #45；#46；#97；#99 |
| 2026-11-28 | 0.3.67 | GPT-6（ChatGPT） | 文档头、SR-025/028、§3.1～3.2、修订记录 | 同步 Owner Parser 条件基数、SR-028 第七轮设计批准与 #96/#97/#99/#112 状态；回填 PR #46 第八轮 NEEDS_REVISION | 防止将旧成员数、历史评审快照或未集成候选 PR 误作当前产品事实 | Issue #12；Issue #96；PR #46/#97/#99/#112；评审评论 #6095143611 |
| 2026-11-28 | 0.3.68 | GPT-6（ChatGPT） | SR-009/025、修订记录 | 清除 responseObligationId 接收边界的残留冲突，并移除 SR-025 执行门槛中的固定 24/24 表述 | 确保 SR 追踪行与规范性设计/验收矩阵保持一致 | Issue #12；PR #46；评审评论 #6095143611 |
| 2026-11-28 | 0.3.69 | GPT-6.2（ChatGPT） | 文档头、SR-028 状态、修订记录 | 更新 PR #46 当前 Head 与 CI，回填 SR-028 候选实施 Review 和 #112 旧 Head P1 | 明确最新快照与历史 Review 的边界，防止候选产品证据误升级 | Issue #12/#96；PR #46/#97/#99/#112；评审评论 #6095143611/#6094704264/#6086849161 |
| 2026-11-28 | 0.3.70 | GLM-5.3（DeepSeek Harness） | 文档头、修订记录 | 将“当前 Head `68162cdb` / CI #46100503592”更正为第九轮复评基线 Head `2b66bded` 与 CI #46101070088；第九轮整改后最终 Head 以 Issue #12 检查点为准 | 消除增量提交对父提交 SHA 的过期自引用 | Issue #12；PR #46；评审评论 #6095143611 |
| 2026-11-28 | 0.3.71 | GPT-6.2（ChatGPT） | 文档头、SR-031 清单、IR-009 增量、修订记录 | 纳入 SR-031 原版 OAS3 Source Bundle 与 EC01.3GPP 权威设计，更新 30 项 SR / 9 项 IR 追踪，并刷新 PR #46 第九轮 APPROVE_FOR_READY 与恢复分支合并边界 | 使 SR 总索引与已导入的 IR-009、SR-031、EC01.3GPP 文档保持一致，不把新增设计评议升级为产品验收 | Issue #47；Issue #12；PR #46/#115；评审评论 #6095601142 |
| 2026-11-28 | 0.3.72 | GPT-6.2（ChatGPT） | SR-010/013/026/027 状态与修订记录 | 将 AC-010-10、AC-013-07、AC-026-04～06、AC-027-05 的 OAS3 / Codec / Bundle 边界纳入 SR 追踪，明确各项 BLOCKED/NOT_RUN | 防止新增 IR-009 设计被误读为 Provider / Compiler / Bundle 产品验收通过 | Issue #47；IR-009；PR #115 |
| 2026-11-28 | 0.3.73 | GPT-6.2（ChatGPT） | SR-010 AC-010-03、文档头、SR 清单、IR-008 / SR-032、修订记录（原有两条同版本历史记录合并留痕） | ① 明确 Demo no-hash Artifact Channel，外部 SHA-256 ArtifactStore v1 不可直接复用，AC-010-03 BLOCKED；② 纳入 SR-032 作者规范/Node 设计，当时更新 31 SR / 26 DRAFT 统计与 PR #52/#115 复评状态（仅该历史时点） | 避免旧摘要校验与版本兼容混入 Demo；保留当日两项独立变更的完整审计记录，同时恢复修订版本唯一性 | Issue #49/#50；IR-008；SR-032；PR #52/#115；SR-001 AC-REV-08；评审评论 #6089893779 |
| 2026-11-28 | 0.3.74 | GPT-6.2（ChatGPT） | SR-009 评审矩阵、§2.4、Phase G、修订记录 | 更新旧 评审评论 #73 的快照边界；登记 SR-009 v0.2.13 / F06 v0.3.7 / Plugin PR #1 当前增量复评 Issue #116；将 T0 classifier API 缺失列为 AC-009-04 生产绑定直接外部阻塞 | 防止将旧快照批准外推到新设计，并遵守 READY 前不创建目标仓实施 Issue 的治理规则 | Issue #116；SR-009；F06；ca-client-tools#44；PR #115 |
| 2026-11-28 | 0.3.75 | GPT-6.2（ChatGPT） | 文档头、§2.4、IR-008 / SR-032、修订记录 | 更新唯一 mainline 集成快照与当前 CI；确认 #48/#52/#101 内容已在 #115 中吸收或由更新文档替代；回填 SR-004 v0.2.29 / SR-016 v0.3.38 活动引用修复 | 防止旧源分支重复合并或覆盖新设计，准确区分 PR #52 模型评审、PR #115 独立复评和产品 NOT_RUN | Issue #50；PR #115；PR #48/#52/#101；SR-004/016/032 |
| 2026-11-28 | 0.3.76 | GPT-6.2（ChatGPT） | 文档头、SR 清单、G02 状态、修订记录 | 将 SR-028 从 DRAFT 更新为 IN_PROGRESS，回填 #99 产品证据、#112 P2 修复和 #115 唯一集成候选；调整整项 SR 统计 | 使 SR 总索引与 SR-028/G02 当前实施状态一致，避免把 #97 旧 READY 回填当作当前状态 | Issue #50/#96/#111；PR #97/#99/#112/#115 |
| 2026-11-28 | 0.3.77 | GPT-6.2（ChatGPT） | 文档头、SR-028 状态、修订记录 | 对齐 #99 13 路径文件级收编、#112 P2 独立复评、#97 READY 设计状态审计和 #115 双平台回归重跑 | 使 SR-028 状态、主线集成候选与源 PR 的职责边界一致 | Issue #50/#96/#111；PR #97/#99/#112/#115 |
| 2026-11-28 | 0.3.78 | GPT-6.2（ChatGPT） | SR-028 行、修订记录 | 修正 SR-028 当前表格仍标 DRAFT 的过期状态，回填 #99/#112/#97 独立核验结果 | 保证 SR 总索引主状态与 SR-028、IR-007、实施状态总览一致 | Issue #50/#96/#111；PR #97/#99/#112/#115 |
| 2026-11-28 | 0.3.79 | GPT-6.2（ChatGPT） | 文档头、SR-013/016/017/018/019 行、修订记录 | 同步第三批选择性收编：AC-013-01 完整归档复验、AC-016-01 新定义 NOT_RUN、Plugin/Mock 固定源、Owner 历史 Release 限定 PASS | 保留旧评审为历史快照，不将其升级为当前 Head 的独立批准，也不将 Release 历史证据外推到当前 Reconcile/Next | Issue #50/#95/#102/#104/#106；PR #107/#110/#114/#115 |
| 2026-11-28 | 0.3.80 | GPT-6.2（ChatGPT） | SR-013/016/017/018/019 详细行、修订记录 | 清除第二张详细状态表中的旧 SR-013 归档 FAIL / rerun NOT_RUN；同步 AC-016-01、Host artifactRef、Owner Release 限定 PASS 与 Mock 固定源状态 | 防止同一 SR 在索引不同章节出现互相矛盾的状态 | Issue #50/#95/#102/#104/#106；PR #107/#110/#114/#115 |
| 2026-11-28 | 0.3.81 | GPT-6.2（ChatGPT） | 文档头、SR-013/016/017/030 当前版本、修订记录 | 同步第三批收编后的 SR 版本和 ce26156 CI 快照；保留 AC-013-01 归档/历史 PoC PASS、AC-016-01 NOT_RUN、AC-017-02 FAIL、SR-018 历史 Release 限定 PASS 与当前候选阻塞 | 避免 SR 索引继续引用旧 CI 快照或旧 SR 版本 | Issue #50/#95/#102/#103/#106；PR #107/#110/#114/#115 |
| 2026-11-28 | 0.3.82 | GPT-6.2（ChatGPT） | §2.4、§2.7、修订记录 | 将 AC-013-01 导航切换到 PR #115 已纳入的修复后完整归档；同步 SR-016/F09 当前版本与最新文档/代码测试 SHA 边界 | 清除 SR 索引中的 PR #18 修复前归档入口及过期版本引用 | Issue #50/#95/#102/#106；PR #107/#110/#114/#115 |
| 2026-11-28 | 0.3.83 | GPT-6（ChatGPT） | 文档头、§2.4、Phase G、§4、修订记录 | 登记 #116 固定限定设计批准及 #117 后续 4 P1/9 P2；同步 SR-009 v0.2.15、F05 v0.4.13、F06 v0.3.9、IPC v0.2.8；修正“26 DRAFT”与“尚未创建 main PR”的旧现行表述，SR-028 继续 IN_PROGRESS | 防止旧 #117 文档覆盖 #115 当前第三批与 uv 状态，不拿外部 Plugin CI 当 Next 产品 PASS | Issue #50/#116；PR #115/#117；ca-openamsm-plugin#3 |
| 2026-11-28 | 0.3.84 | GPT-6（ChatGPT） | 文档头、修订记录 | 删除“最新文档 Head 7ffb84e”的过期自指；固定 SR-003 代码快照 92474db 的双平台 273/273 / Review Context / Toolchain 原始 CI 与 SR-003 v0.3.16 的根因记录，并明确后续 docs-only Head 必须另行核验；31 项 SR 分类不变 | 关闭 #116 P2-11 的动态 Head/CI 伪最新风险，避免每次 bump 文档版本导致证据再次失效 | Issue #50/#116；PR #115；SR-003 v0.3.16 |
| 2026-11-28 | 0.3.85 | GPT-6（ChatGPT） | 修订记录 | 合并两条错误重复的历史 v0.3.73 修订行，同时保留两次改动的范围、动因与 Issue / PR / 评审来源；更早 v0.2.6 同号历史材料仍明确标为“历史资料未提供”，不伪造新版本 | 修复 #116 P2-11 特定历史重号而不破坏追踪证据；现行 SR 数量与状态均不变 | Issue #50/#116；PR #115 |
| 2026-11-28 | 0.3.86 | GPT-6（ChatGPT） | §4 SR-030、修订记录 | 将 SR-030 唯一 languageTarget 从“待冻结”改为 Next 既有设计值 connectionagent.io/v1.6.0；分离 01/06/07 固定源/设计静态限定核验与 02～05 正式 Publisher 产品 NOT_RUN | 不让原 SR-030 设计值跨文档回退或将静态 PASS 冒充正式发布 | Issue #40/#50/#95；PR #115 |
| 2026-11-28 | 0.3.87 | GPT-6（ChatGPT） | §2.4 SR-009、Phase G、修订记录 | 对齐 F05 v0.4.15、F06 v0.3.10、SR-009 v0.2.16 的现行声明，更新外部 Plugin PR #3 `4232b20` 双平台 CI 证据；不提升 Host 三元系统验收 | 保留 31 SR 状态与 #115 唯一集成入口，历史 #116 原限定设计批准和 #117 阻塞独立呈现 | Issue #50/#116；PR #115；ca-openamsm-plugin#3 |
| 2026-11-28 | 0.3.88 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2、§2.4、§3.2、修订记录 | 修正 AC-010-03 仍被 v1 SHA-256 误写为 BLOCKED 的过期状态；将 #97/#99/#112 的“未集成”改为已选择性收编进 #115（源 PR 未合并） | 消除状态索引与 SR-010 v2 设计、第三批收编事实不一致 | Issue #50；SR-010/028；PR #97/#99/#112/#115 |
| 2026-11-28 | 0.3.89 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2.2、修订记录 | 修正 #112 当前 Head 为 `dbc0bcb`（旧 `da91ed8` 为其 base 线），与文档总目录/PR #112 实际快照一致 | 清理终审发现的快照 SHA 漂移 | Issue #50；PR #112/#115 |
| 2026-11-28 | 0.3.90 | GPT-6（ChatGPT） | 文档头、SR-028、§2/§4、修订记录 | 对齐 #115 已合并、主干 SR-028 IMPLEMENTED 和待复验状态 | 消除“OPEN/Draft/未合入”的现行假状态 | Issue #50/#96/#111；PR #115 |
| 2026-11-28 | 0.3.91 | GPT-6（ChatGPT） | SR-032、§3.2、修订记录 | 清理主干已合并后在活动 SR-032 / SR-028 / Phase G 描述中残留的旧 OPEN/Draft/候选状态 | 使详细阶段与文档头主状态一致 | Issue #50/#96/#116；PR #121 |
| 2026-11-28 | 0.3.92 | GPT-6（ChatGPT） | §2 主清单、阶段专项明细、修订记录 | 修复 SR-013/016/017/018/019 行比主表多 1 列的结构错误，主表固定四列，将原始五列阶段证据完整迁移至下方专项明细 | 确保 31 项 SR 主状态可机器统计，同时不丢失阶段 READY/FAIL/BLOCKED/历史证据及原 Issue 链 | Issue #96/#121；PR #115 |
| 2026-11-29 | 0.3.93 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2、§2.4、修订记录 | 登记 SR-010 AC-010-01～05 模块实现候选（PR #126）、55 项模块测试、342/342 gate 与独立复核整改状态；不改 AC/设计语义，整项仍 DRAFT | 让 SR 索引与已实现 Host Channel 候选一致，同时保留正式互操作 NOT_RUN | Issue #94；SR-010；PR #126 |
| 2026-11-29 | 0.3.94 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2、§2.4、修订记录 | 更新 SR-010 候选为 62 项模块测试 / 349 gate，登记第二轮复核整改与第三轮待复评；不改 AC/设计语义 | 保持 SR 索引与最新候选证据一致，整项仍 DRAFT | Issue #94；SR-010；PR #126 |
| 2026-11-29 | 0.3.95 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2、§2.4、修订记录 | 更新 SR-010 候选为 72 项 / 359 gate，登记第三轮复核整改与第四轮待复评 | 保持索引与最新候选证据一致，整项仍 DRAFT | Issue #94；SR-010；PR #126 |
| 2026-11-29 | 0.3.96 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2、§2.4、修订记录 | 更新 SR-010 候选为 79 项 / 366 gate，登记第四轮复核整改与第五轮待复评 | 保持索引与最新候选证据一致，整项仍 DRAFT | Issue #94；SR-010；PR #126 |
| 2026-11-29 | 0.3.97 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2、§2.4、修订记录 | 更新 SR-010 候选为 81 项 / 368 gate，登记 cancel-ack/idle-state 残留整改 | 保持索引与最终候选证据一致，整项仍 DRAFT | Issue #94；SR-010；PR #126 |
| 2026-11-29 | 0.3.98 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2、§2.4、修订记录 | 登记 SR-010 AC-010-01～05 模块随 PR #126 MERGED（merge f23c7e7）、第五轮 APPROVE、81/368 与 required checks 全绿；整项仍 DRAFT | 完成实施闭环，不把模块 PASS 提升为整项 VERIFIED | Issue #94；SR-010；PR #126 |
| 2026-11-29 | 0.3.99 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2.2、§2.4、修订记录 | 以合并后补录独立复核（PR #126 comment 7248610899）替换未留存的“第五轮 APPROVE”：SR-010 记为 NEEDS_REVISION/PARTIAL（1 P1 fail-closed，AC-010-03 边界 FAIL，整改中） | 按 §8.3 以 GitHub 留存记录为准，不把未留存的 APPROVE 写成事实 | Issue #94；SR-010；PR #126/#130 |
| 2026-11-29 | 0.3.100 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2.1、§2.4、修订记录 | 登记 PR #131 MERGED 与 4 轮复核最终 APPROVE：SR-010 AC-010-01～05 恢复模块 PASS（104/391），整项仍 DRAFT；并更正 0.3.99 行章节指针为 §2.1 | 完成复核整改闭环，不把模块 PASS 提升为整项 VERIFIED | Issue #94；SR-010；PR #126/#130/#131 |
| 2026-11-29 | 0.3.101 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2.1、修订记录 | 登记 PR #133 MERGED 与 5 轮复核：SR-004 无 Assurance Importer 模块 AC-004-01/02/05/06A PASS（124/515），整项仍 DRAFT | 区分模块实施与整项验收，03/04/06B 保持 BLOCKED | Issue #93；SR-004；PR #133 |
| 2026-11-29 | 0.3.102 | DeepSeek Harness（lead） | §2 阶段专项 | 回填 SR-005 PR #135 合并、模块 AC 证据与整项 DRAFT 边界 | 同步已合入 main 的模块实施，不提升整项状态 | Issue #93/#136；PR #135；merge 938e866 |
| 2026-11-29 | 0.3.103 | DeepSeek Harness（lead） | §2 阶段专项、修订记录 | 回填 SR-006 PR #139 合并、模块 AC 证据与 AC-006-05/Host 接入 BLOCKED 边界 | 同步已合入 main 的模块实施，不提升整项状态 | Issue #93/#136；PR #139；merge f2fd853 |
| 2026-11-29 | 0.3.105 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2 阶段专项、修订记录 | 登记 SR-017 v0.2.22 / F06 v0.3.12 的 #103 设计增量（含 R2-01 修复与 deliveryId 回显边界）；阶段状态保持 REVIEW_REQUESTED，AC-017-02 保持 FAIL/NOT_RUN | 使版本唯一标识内容并消除 delivery.result 身份矛盾；不把设计整改冒充 READY/实施 PASS | Issue #103；SR-017；F06 §4.2；PR #146 |
| 2026-11-29 | 0.3.106 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2 阶段专项、修订记录 | 登记 SR-017 v0.2.23 / F06 v0.3.13 的 R3 后续修订（artifact 边界、唯一拒绝标签）；保持 REVIEW_REQUESTED 与 AC-017-02 FAIL/NOT_RUN | 完成设计评审 P2 后续并保持版本唯一 | Issue #103；SR-017；F06 §4.2；PR #146 |
| 2026-11-29 | 0.3.107 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2 阶段专项、修订记录 | 登记 SR-017 v0.2.24 / F06 v0.3.14 的 R1 后续修订（12 个唯一拒绝标签、artifact 边界、unsupported 分支）；保持 REVIEW_REQUESTED 与 AC-017-02 FAIL/NOT_RUN | 完成设计评审 P1/P2 后续并保持版本唯一 | Issue #103；SR-017；F06 §4.2；PR #148 |
| 2026-11-29 | 0.3.108 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2 阶段专项、修订记录 | 登记 SR-017 v0.2.25 / F06 v0.3.15 的 R2 标签互斥与身份范围修订；保持 REVIEW_REQUESTED 与 AC-017-02 FAIL/NOT_RUN | 完成 P2 后续并保持版本唯一 | Issue #103；SR-017；F06 §4.2；PR #148 |
| 2026-11-29 | 0.3.109 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2 阶段专项、修订记录 | 登记 SR-017 v0.2.26 / F06 v0.3.16 的 R3 后续修订；保持 REVIEW_REQUESTED 与 AC-017-02 FAIL/NOT_RUN | 处理 R4 P2 后续并保持版本唯一 | Issue #103；SR-017；F06 §4.2；PR #148 |
| 2026-11-29 | 0.3.110 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2 阶段专项、修订记录 | 登记 SR-017 v0.2.27 / F06 v0.3.17 的 R4 标签优先级修订；保持 REVIEW_REQUESTED 与 AC-017-02 FAIL/NOT_RUN | 处理 R4 P2 后续并保持版本唯一 | Issue #103；SR-017；F06 §4.2；PR #148 |
| 2026-11-29 | 0.3.111 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2 阶段专项、修订记录 | 登记 SR-017 v0.2.28 / F06 v0.3.18 的 R5 收窄；保持 REVIEW_REQUESTED 与 AC-017-02 FAIL/NOT_RUN | 处理 R5 P2 后续并保持版本唯一 | Issue #103；SR-017；F06 §4.2；PR #148 |
| 2026-11-29 | 0.3.112 | DeepSeek Harness（lead） | §2 阶段专项、修订记录 | 回填 SR-008 PR #147 与 SR-011 PR #150 模块证据；保持 02/03/05/EX-17 与系统 E2E BLOCKED | 同步已合入模块，不提升整项 | Issue #145/#149；PR #147/#150；merge 5863eb9/4578073 |
| 2026-11-29 | 0.3.113 | DeepSeek Harness / deepseek-v4.1-flash-1017 | §2 阶段专项、修订记录 | 登记 SR-017 v0.2.29 / F06 v0.3.19 的 N2 分类 erratum；保持 REVIEW_REQUESTED 与 AC-017-02 NOT PASS | 使设计 authority 与目标仓实现/固定正例一致 | Issue #103；SR-017；ca-openamsm-plugin#4 |
| 2026-11-30 | 0.3.114 | DeepSeek Harness（lead） | §2 阶段专项、修订记录 | 回填 SR-018 当前 main 设计独立复评 APPROVE_FOR_READY；阶段 READY 限 AC-018-01/02/04，AC-018-03 保持 BLOCKED；记录 #28 可启动 | 按设计评审更新阶段授权，不宣称运行/产品 PASS | Issue #104；Comment 7259236174；env-openamsm#28 |
| 2026-11-30 | 0.3.115 | DeepSeek Harness（lead） | §2 阶段专项、修订记录 | 回填 SR-018 env-openamsm#29 源仓执行与本地确定性证据；真实 PFCP/AC 状态不变 | 同步源仓合并，不把本地测试当运行 PASS | Issue #104；env-openamsm#28/#29 |
| 2026-11-30 | 0.3.116 | DeepSeek Harness（lead） | §2 阶段专项、修订记录 | 回填 SR-017 AC-017-02 目标仓独立验收 PASS（模块/test-Host）、plugin main `fc0eacf` 与 Next Host 阻塞 | 关闭目标 AC，同时保持 Next/系统/生产/Package 未声明 | Issue #103；Comment 7260277702；plugin main fc0eacf |
| 2026-11-30 | 0.3.117 | DeepSeek Harness（lead） | §2 阶段专项、§2.4、§3.1、修订记录 | 回填 SR-019 AC-019-02 模块 fixture PASS：PR #87 merge `0bc541e`、CI Run `46292253753`（verify/windows SUCCESS、17 packages ok）、Round 2 独立评审 0 P0/0 P1/0 open P2；后续 main `7fec434`（#88 竞态由 #89 修复）全绿；AC-019-03 保持 NOT_RUN | 关闭 AC-019-02 证据链，同时不把模块 PASS 提升为整项 VERIFIED 或真实 E2E | Issue #105；PR #87/#89；env-5gc-sim#73/#88 |
| 2026-11-30 | 0.3.118 | DeepSeek Harness（lead） | §2 阶段专项、§2.4、§3.1、修订记录 | 回填 SR-019 AC-019-03 模块/进程 PASS（env-5gc-sim PR #91 merge `e3d1542`，CI `46339407315`/`46339605575`）与 peer ↔ Plugin Create 跨进程组合 PASS（plugin PR #6 merge `821e6fa`，CI `46340524001`/`46340838773`）；登记路径改写部署前提与正向 Update/continuation 的 `BLOCKED_EXTERNAL_INPUT` | 完成可执行的组合子集并精确记录不可执行部分，不提升真实 NF/系统 E2E | Issue #90；PR #91；ca-openamsm-plugin PR #6；SR-011 |
| 2026-11-30 | 0.3.119 | GPT-6.2（ChatGPT） | §2 SR 清单、统计、修订记录 | 新增 SR-033，归属 IR-010 / F10，限定唯一 AMF IntentHandler 路由和现有 Host/Skill/Artifact/Delivery 复用 | 为 UE 意图交互建立独立、可验收的 Ingress Plugin 系统需求，避免并入 SR-009 | IR-010；F10；SR-033；Issue #168 |
| 2026-11-30 | 0.3.120 | GPT-6.2（ChatGPT） | §2 SR 清单、修订记录 | 同步 SR-033 的 UTF-8 自然语言 Payload Profile 与 F04 LLM 意图理解边界；Plugin 继续只做 opaque-byte ingress | 将首期文本与 LLM 决策纳入需求追踪，同时保持 Plugin / Host / Skill 职责分离 | IR-010；F10.02；SR-033；Issue #168；PR #170 |
| 2026-11-30 | 0.3.121 | GPT-6.2（ChatGPT） | §2 SR 清单、统计、IR-010 专项、修订记录 | 将 IR-010 / F10 拆分为 SR-033～SR-037，明确各自目标仓、首期最小网络资源准备边界和所有 SR 均 DRAFT；更新 36 项 SR 统计 | 用户确认先拆分方案、逐项设计；防止将 Tool 参考、旧 Skill 或非本次生产能力混入范围 | IR-010；F10；Issue #168；PR #170 |
| 2026-11-30 | 0.3.122 | GPT-6.2（ChatGPT） | SR-034 / SR-035 / IR-010 专项、修订记录 | 将 Intent LLM 改为普通 Intent Skill，并把 SR-035 调整为 Host-governed Skill Delegation；同步 SR 索引与责任边界 | 统一 Skill 抽象，保留 F02 唯一选择权威 | Issue #168/#174；F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.3.123 | GPT-6.2（ChatGPT） | SR-034 / SR-035 / IR-010 专项、修订记录 | 补充 F02 Header / Routing Metadata 先选 Skill、选中后再加载完整 Skill 内容的分层规则 | 对齐用户已确认的 Header-first Skill routing 与选中后加载顺序 | Issue #174；F02；F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.3.124 | 未记录（历史资料未提供） | 修订记录 | 同步 SR-034 v0.6.0 / SR-035 v0.3.2：IntentDraft 由 Host 校验并构造 canonical ProducedGoal，F02 不接受 IntentDraft；记录 F01/F04 Skill Result 返回通道仍待冻结 | 使 SR 索引反映本轮 ProducedGoal 契约和真实 P1 依赖 | Issue #174；F01/F04；F02；F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.3.125 | 未记录（历史资料未提供） | 修订记录 | 同步 SR-034 v0.6.1 / F10 v0.2.9 的责任边界：Intent Skill 返回 IntentDraft，Host 构造 canonical ProducedGoal 并发起 Delegation | 保证治理索引与 SR / F10 的 Host-owned Goal 发布权一致 | Issue #174；F01/F04；F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.3.126 | 未记录（历史资料未提供） | 修订记录 | 同步 SR-034 v0.6.2：IntentDraft / ProducedGoal 统一 subject locator，补充必需参数缺失与不支持参数的结果映射 | 让 SR 索引反映最新机器契约和状态处理规则 | Issue #174；SR-034/035/036/037；PR #170 |
| 2026-11-30 | 0.3.127 | 未记录（历史资料未提供） | 修订记录 | 同步 SR-034 v0.7.0、SR-035 v0.4.0、SR-036 / SR-037 v0.2.0：三种 Intent 家族、transfer.start、并行上传 / 接收方交互和接收方同意后的可选加速 | 保持 SR 总索引与 F10 / IR-010 当前首期业务一致 | Issue #174；F10 v0.3.0；SR-034～SR-037；PR #170 |
| 2026-11-30 | 0.3.128 | 未记录（历史资料未提供） | 修订记录 | 同步 SR-034 v0.8.0、SR-035 v0.5.0、SR-036 / SR-037 v0.3.0；明确网站负责上传和普通分块传输，SR-036 仅处理明确同意后的加速网络资源 | 保持 SR 总索引与 F10 v0.4.0 的网站流程和 Agent 边界一致 | Issue #174；F10 v0.4.0；SR-034～SR-037；PR #170 |
| 2026-11-30 | 0.3.129 | 未记录（历史资料未提供） | 修订记录 | 同步 SR-035 v0.5.1、SR-036 v0.3.1、SR-037 v0.3.1；明确加速 Skill 的 Registration 检查为条件性只读前置 | 保持 SR 索引与 F10 v0.4.1 当前边界一致 | Issue #174；F10 v0.4.1；SR-034～SR-037；PR #170 |
| 2026-11-30 | 0.3.130 | 未记录（历史资料未提供） | 修订记录 | 同步 SR-034 v0.8.1、SR-036 v0.3.2、F10 v0.4.2；明确接收者经现有 Intent ingress 提交加速意图，响应走既有 UE 路径 | 保持索引摘要与当前业务流程和接口边界一致 | Issue #174；F10 v0.4.2；SR-034～SR-037；PR #170 |
| 2026-11-30 | 0.3.131 | 未记录（历史资料未提供） | 修订记录 | 同步 SR-035 v0.5.2，统一子 Skill 名称为可选加速网络资源准备 Skill | 避免 SR-035 路由和 SR-036 业务 Skill 身份仍使用普通网络准备旧名称 | Issue #174；SR-035/036；F10；PR #170 |
| 2026-11-30 | 0.3.132 | GPT-6.2（ChatGPT） | §2 SR 清单、IR-010 专项、修订记录 | 同步 SR-033 v0.2.1、SR-034 v0.8.2、SR-035 v0.5.3、SR-036 v0.3.3、SR-037 v0.3.2；统一单一 Intent + 五种 Operation、when 两阶段选择和 Skill 内 READ Tool 查询 | 使 SR 索引与最新 Host / Resolver / Skill 责任边界一致 | IR-010；F02；F10；SR-033～SR-037；PR #170 |
| 2026-11-30 | 0.3.133 | GPT-6.2（ChatGPT） | SR-034、F10、功能树、修订记录 | 同步 SR-034 v0.8.3 和 F10 v0.4.4；修正 E2E 示例中 Host 查询业务状态的描述 | 让详细设计与人类可读时序、治理索引保持一致 | IR-010；F02；F10；SR-034～SR-037；PR #170 |
| 2026-11-30 | 0.3.134 | GPT-6.2（ChatGPT） | SR-034、修订记录 | 同步 SR-034 v0.8.4；明确缺少 recipient mention 不阻止 ProducedGoal 产生，业务 Skill 后续通过 READ Tool 澄清 | 补齐意图理解成功但外部业务实体尚未解析的验收条件 | IR-010；F02；F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.3.135 | GPT-6.2（ChatGPT） | SR-035、修订记录 | 同步 SR-035 v0.5.4；明确 SR-036 只在父 Skill 显式委派后于 child candidate scope 中选择，不进入根级候选 | 避免根级 when 多重匹配，保持单一 F02 Resolver | IR-010；F02；F10；SR-035/036；PR #170 |
| 2026-11-30 | 0.3.136 | GPT-6.2（ChatGPT） | IR-010 Skill Result 返回方案、版本索引与状态 | Skill Result 直接回复原 Skill Request，取消独立 Result 通道 P1；区分内部 IntentDraft、业务 Skill Result 和 UE 最终 Response，保留现有接口实测门槛 | 按最新用户裁定收敛设计，不虚报完整 Invocation 已实施或产品已验收 | IR-010；F01/F04/F10；SR-034/035/037；PR #170 |
| 2026-11-30 | 0.3.137 | GPT-6.2（ChatGPT） | IR-010 Request/Result 与 SR-035 版本同步 | 委派使用 Host 普通 Child Skill Request/Result；INV-01～16 仍待测试；不创建 Action 包装 | 明确设计契约不代表 Host Invocation 产品实现通过 | IR-010；F01/F02/F04/F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.3.138 | GPT-6.2（ChatGPT） | IR-010 / F10 SR-035 以及 F01/F02/F03.05/F04/UE 响应更新 | 以已发布 CA-SL 1.6.0 四阶段 / 不允许 nested Skill Call 为准，Host 顺序编排；两类网站/目录业务 READ 缺少正式发布引用；标明 Result projection 和 typed when input 两项 P1 | 将设计与 Publisher / Runtime 实现证据严格分离，产品测试 NOT_RUN | IR-010；F01/F02/F03.05/F04/F10；SR-034～SR-037；PR #170 |
| 2026-11-30 | 0.3.139 | GPT-6.2（ChatGPT） | IR-010 权威索引行实值复核 | 同步 CA-SL 兼容的 Host 顺序编排和 SR-034～037 最新版本，业务/目录 READ 正式 Publisher 依赖和 P1 均保留；修正行值未随版本更新的问题 | 保证中央治理活动摘要与实际设计一致，产品 NOT_RUN | IR-010；F01/F02/F03.05/F04/F10；SR-034～037；PR #170 |
| 2026-11-30 | 0.3.140 | GPT-6.2（ChatGPT） | F02/SR-035 Publisher 机器证据同步 | 记录 ca-skills 已发布 ca-sl-1.6.0 author-profile/Procedure Schema 的固定 Blob；内部 ProducedGoal when.input 来源尚未发布资格化，P1 保持开放 | 避免把静态 requestSchema 类型声明当成动态输入来源已支持或 Compiler/Runtime PASS | IR-010；F02；SR-035；PR #170 |
| 2026-11-30 | 0.3.141 | GPT-6.2（ChatGPT） | SR-034/SR-035 与 F02/F10 Schema Profile 边界 | Host ProducedGoal Draft 2020-12 包含 G.4 禁止关键字，不得直接作为 CA-SL requestSchema；F02 仅消费 Host intent+operation 最小 G.4 选择投影，业务源信息通过正式 Host Context | 保留内部 typed input 来源、Result projection 两项 P1，机器 Publisher 资格未通过前不实施 | IR-010；F01/F02/F10；SR-030/034/035；PR #170 |
| 2026-12-01 | 0.3.142 | DeepSeek Harness（lead） | SR-013 行、修订记录 | 更正 SR-013 AC 状态口径：AC-013-02 为 PARTIAL（第四轮复评后待第五轮独立确认），AC-013-03 候选，AC-013-04/06 PARTIAL，AC-013-05/07 BLOCKED | 关闭 R4-P2-01 的“文档头 PASS 与 AC 表 PARTIAL 冲突”，避免下游按过期 PASS 放行 | Compiler #63；SR-013 v0.2.52；Review 2026-12-01 |
| 2026-12-01 | 0.3.143 | DeepSeek Harness（lead） | SR-013 行、修订记录 | 将 AC-013-02 时点更新为“第五轮复评后待第六轮独立确认”，与 SR-013 v0.2.53 一致 | 关闭 R5-P2-01 的状态时点不一致 | Compiler #63；SR-013 v0.2.53；Review 2026-12-01 |
| 2026-12-01 | 0.3.144 | DeepSeek Harness（lead） | SR-013 行、修订记录 | 第六轮复评确认 Runtime P1 关闭；SR-013 概览行统一为“待第七轮定向复评确认”，与 SR-013 v0.2.54 一致 | 关闭第六轮 Next 评审 P2-02 的旧轮次残留 | Compiler #63；SR-013 v0.2.54；Review 2026-12-01 |
| 2026-12-01 | 0.3.145 | DeepSeek Harness（lead） | SR-013 行、修订记录 | 第七轮复评 0 P1；SR-013 概览行更新为“Runtime P1 已关闭，剩余文档 P2 已整改，待最终定向确认”，与 SR-013 v0.2.55 一致 | 关闭第七轮 Next 评审的轮次与 AC 状态残留 | Compiler #63；SR-013 v0.2.55；Review 2026-12-01 |
| 2026-12-01 | 0.3.146 | GPT-6.2（ChatGPT） | SR-009 / SR-019 行、Phase G、修订记录 | 回填 ca-client-tools v1.3.0 正式发布、Plugin PR #7 合并与 AC-009-04 生产 classifier 模块 PASS；将 SR-019 正向 Update/continuation 跨仓组合由 BLOCKED_EXTERNAL_INPUT 改为 NOT_RUN | 解除已消除的外部依赖状态，准确保留尚未执行的跨仓组合与 Next Host/系统 E2E 门槛 | SR-009 v0.2.26；ca-client-tools#44；ca-openamsm-plugin#2/#7；CI #46572841200 |
| 2026-12-01 | 0.3.147 | GPT-6.2（ChatGPT） | SR-008 行、§2 阶段专项、修订记录 | 区分 PR #147 已合入模块与 PR #179 OPEN 的真实 Host E2E 候选实现/证据；不将候选代码记为 main IMPLEMENTED | 对齐 SR 管理规范 §6 的集成状态定义，防止将 PR 候选状态计为已合入 | Issue #145；PR #179；Review #6124902542 |
| 2026-12-01 | 0.3.148 | GPT-6.2（ChatGPT） | SR-008 行、修订记录 | 回填 PR #179 受测代码 Head `b4ef8f4` 双平台 689/689 PASS；保留候选实现 OPEN / 待合入状态 | 明确 AC-008-01/04 候选验收与 main 集成、SR-008 整项 VERIFIED 的区别 | Issue #145；PR #179；CI #46589328108 |
| 2026-12-01 | 0.3.149 | GPT-6.2（ChatGPT） | SR-008 行、§2.4、修订记录 | 回填 PR #179 MERGED 与 main merge `982dd64`；将 SKILL.md-only 真实 Host E2E 从候选状态更新为 IMPLEMENTED | 主干集成已完成；AC-008-02/03/05 与 EX-17 仍阻塞，SR-008 整项继续 DRAFT | Issue #145；PR #179；CI #46590427655 |
| 2026-12-01 | 0.3.150 | DeepSeek Harness（lead） | SR-011 行、修订记录 | 回填 SR-011 Host response/delivery 生命周期模块证据（Request/Skill Result/Response/Delivery 边界、状态机、失败/异常终止、重复投递/重放、模型完成声明门禁） | 同步模块实现，不提升 AC-011-05 系统组合或真实 E2E | Issue #149；SR-011 v0.3.9；F05 v0.4.20 §11.1 |
| 2026-12-01 | 0.3.151 | DeepSeek Harness（lead） | SR-011 行、修订记录 | 回填 PR #182、全量 gate 739/739 exit 0（host 52/52、plugin 93/93、review-context 86/86）与证据目录入口 | 使 SR 行与真实 PR/CI/证据一致，避免以本地 62/62 冒充全量门禁 | Issue #149；PR #182；SR-011 v0.3.10 |
| 2026-12-01 | 0.3.152 | DeepSeek Harness / deepseek-v4.1-flash-1017 | SR-011 行、修订记录 | 登记 PR #182 独立评审 P1 整改（锁序环、clock 故障）与刷新证据：65/65、宿主回归 158/158、Ubuntu 全量 gate 742/742 | 关闭评审阻断项并保持 Host 模块与系统 E2E 边界 | Issue #149；PR #182；Commit `d796fd6` |
| 2026-12-01 | 0.3.153 | DeepSeek Harness / deepseek-v4.1-flash-1017 | SR-011 行、修订记录 | 登记 PR #182 双平台 CI run 46584333698（Ubuntu/Windows 各 742/742、overall_exit_code=0） | 以 CI 证据补齐模块验收，系统 E2E 与整项状态不变 | Issue #149；PR #182；Head `57044a9` |
| 2026-12-01 | 0.3.154 | DeepSeek Harness（lead） | SR-011 行、修订记录 | Round 2 独立评审 P1 整改后刷新：fail 错误路径无 clock 读取且先撤销孤儿、shutdown clock 兜底、TTL 接入状态机、投递/重放内容副本、clock 读取移出生命周期锁；75/75、168/168、Ubuntu 全量 gate 752/752 exit 0 | 关闭第二轮阻断项并保持系统 E2E NOT_RUN 边界 | Issue #149；PR #182；SR-011 v0.3.13；F05 v0.4.21 |
| 2026-12-01 | 0.3.155 | DeepSeek Harness（lead） | SR-011 行、修订记录 | Round 3 独立评审 APPROVE_FOR_READY（0 P0/0 P1）后加固 P2 并刷新：TTL 固定 registry clock 时间域、单次遍历模型门禁、内容副本移出锁外、accept 触发到期清理；78/78、171/171、Ubuntu 全量 gate 755/755 exit 0 | 关闭第三轮非阻断项，证据与实现一致；系统 E2E 仍 NOT_RUN | Issue #149；PR #182；SR-011 v0.3.14；F05 v0.4.22 |
| 2026-12-01 | 0.3.156 | DeepSeek Harness（lead） | SR-011 行、修订记录 | Round 4 独立复核确认 APPROVE_FOR_READY（0 P0/0 P1）并整改剩余 P3（fail 竞态快照一致、TTL 双路径可见结果文档化）；79/79、172/172、Ubuntu 全量 gate 756/756 exit 0 | 关闭最后一轮非阻断项；系统 E2E 与整项状态不变 | Issue #149；PR #182；SR-011 v0.3.15；F05 v0.4.23 |
| 2026-12-01 | 0.3.157 | GPT-6.2（ChatGPT） | SR-011 行、修订记录 | 回填公开响应快照隔离、abort clock fallback、replay/shutdown 并发同步；生命周期 82/82、宿主回归 175/175、双平台全量 gate 771/771 | 使 SR 索引与 PR #182 最新代码、独立复评和 CI 证据一致；SR-011 整项与真实系统 E2E 仍 DRAFT/BLOCKED/NOT_RUN | Issue #149；PR #182；SR-011 v0.3.16；F05 v0.4.24；CI #46602221295 |
| 2026-12-01 | 0.3.158 | DeepSeek Harness（lead） | SR-013 行、修订记录 | 同步 Compiler PR #65：AC-013-02 的 Script Registry 输入绑定与 Predicate Evidence guarantee 归属已实现、待独立复评；AC-013-03 概览补 `scripts[]` / `evidenceGuarantees[]` additive candidate | 保持 SR 概览与实施状态一致，同时不把实现提升为独立复评 PASS | Compiler #65；SR-013 v0.2.56；Issue #62 |
| 2026-12-01 | 0.3.159 | DeepSeek Harness（lead） | SR-013 行、修订记录 | 同步 Compiler #66：AC-013-06 外部 OAS3 requestSchema 根别名已实现、待独立复评；AC-013-07 实现切片前移但 07d 未实现；两行 AC 状态均不升级 | 中央设计须与 Compiler 实现状态一致，且不得把实现切片当作 AC PASS | Compiler #64/#66；SR-013 v0.2.56；Issue #62 |
| 2026-12-01 | 0.3.160 | DeepSeek Harness（lead） | SR-013 行、修订记录 | Compiler #66 追加 07d CEL 输入类型推导：SR-013 行改为"外部根 + 07d 已实现、待独立复评；07a/07b/07g 仍待 SR-031"，状态仍不升级 | 07d 实现后索引不得继续写"未实现"，同时保持 BLOCKED/PARTIAL 口径 | Compiler #64/#66；SR-013 v0.2.57；Issue #62 |
| 2026-12-01 | 0.3.161 | DeepSeek Harness（lead） | SR-013 行、修订记录 | 同步 Compiler #66 第二轮自评审证据：AC-013-04 的 OAS3 用例改为"外部 OAS3 根/输入型 when 的 Build/Verify 正反向已执行（TEST_FIXTURE_ONLY），正式 SR-031 Golden 仍 BLOCKED"；状态不升级 | 中央设计需与实现证据一致，且不得把 fixture 证据写成正式 Golden | Compiler #64/#66；SR-013 v0.2.58；Issue #62 |
| 2026-12-01 | 0.3.162 | DeepSeek Harness（lead） | 文档头、SR 清单、修订记录 | 以 main `b64aa58e` 为基线重做分支同步：恢复上一轮合并误删的 §3.3 / §4 / 修订记录历史，保留 IR-010 与 SR-033～SR-037 行；main 原修订行 0.3.119～0.3.138 按本文件既有编号方案重编为 0.3.142～0.3.161（内容与日期不变） | 修复历史内容丢失，使治理索引同时保留 PR #178/#183 的 SR-013 状态与 IR-010 设计主线，且修订版本连续、唯一 | PR #170；main `b64aa58e`；Compiler #66；Issue #62 |
| 2026-12-01 | 0.3.163 | GPT-6.2（ChatGPT） | IR-009 / SR-038 | 新增 Schema Source Catalog 与 Standard Operation Catalog；更正 SR 编号冲突，明确标准直接引用、16 Operation 清单、MAS 22/22 Owner 扩展与 Provider Candidate 边界 | 将 3GPP 标准库、OpenAMSM 实现和自有扩展分层，避免重复 Capability 身份 | IR-009；SR-038；Issue #177；PR #170 |
| 2026-12-01 | 0.3.164 | GPT-6.2（ChatGPT） | IR-009 / SR-038 Binding 契约 | 更新 SR-038 至 v0.1.2；明确 CA-SL 1.6.0 Contract 可承载标准引用，但 MAS Owner 1.6.0 `^mas\.` / 22 条 Schema 不承载；新增独立 Standard Operation Binding Package 要求 | 保持 MAS Owner 既有命名空间和 Capability↔Callable 1:1，避免 Callable 双重公开 | IR-009；SR-038；Issue #177；CA-SL Contract Schema Blob `d3521f4`；MAS CapabilityContracts Schema Blob `3a6a904e` |
| 2026-12-01 | 0.3.165 | GPT-6.2（ChatGPT） | SR-038 / MAS Owner manifest inventory | 更新 SR-038 至 v0.1.3，逐项登记 7 个 notPublished legacy Callable；保留 22/22 public、2 retired Parser、1 internal-only Reconcile | 避免只记录总数而遗漏实际未发布操作身份 | IR-009；SR-038；Issue #177；env-openamsm owner-mas-1.6.0 manifest Blob `7128c13` |
| 2026-12-01 | 0.3.166 | GPT-6.2（ChatGPT） | SR-038 formal header | 更新 SR-038 至 v0.1.4，补齐 review_scope 继承和局部非目标声明，恢复 Review Context 正式文档头部校验资格 | 满足治理规范 §11.7，避免正式 SR 在 Review Context 生成阶段被拒绝 | SR-038；Issue #177；PR #184 |
| 2026-12-01 | 0.3.167 | GPT-6.2（ChatGPT） | SR-038 53 Operation inventory | 将 SR-038 更新至 v0.1.6；纳入 TS 29.510 / 29.518 全量 Operation 清单，当前四文件 Source Bundle 共 53 项、40 Service Operation + 13 callback，初步 18/35 实现候选 | 避免把 TS 29.502 的 16 项误作整个已选 Source Bundle 的全部标准能力 | IR-009；SR-038；Issue #177；OpenAMSM source snapshot `989e064`；TS29510/29518 Blob |
| 2026-12-01 | 0.3.168 | GPT-6.2（ChatGPT） | SR-038 MAS classification | 将 MAS Owner 22/22 从“扩展分类”修正为“Owner-defined IDs，标准等价/扩展分类待逐项核验”；同步 SR-038 v0.1.7 / AC-038-11 | 避免因 `mas.*` namespace 或当前四文件覆盖范围不足而先验认定全部 Owner 能力都是扩展 | IR-009；SR-038；Issue #177；PR #184 |
| 2026-12-01 | 0.3.169 | GPT-6.2（ChatGPT） | SR-038 implementation axes | 同步 SR-038 v0.1.8：OpenAMSM 19/34 source-side 分类、CA Client Tools 0/40 逐项 SBI client binding、13 callbacks 对 outbound client N/A；记录 Generic SBI executor 仅为共享基础设施 | 将服务端实现、客户端 Binding 和 Agent exposure 分开，避免通用执行器被误报为 3GPP Operation 已实现 | IR-009；SR-038；Issue #177；ca-schemas PR #2 R4 |
| 2026-12-01 | 0.3.170 | GPT-6.2（ChatGPT） | SR-038 provider-neutral binding / audit tiers | 同步 SR-038 v0.1.9：实现包与 Callable 发布包分别 pin；Nsmf 16 项 static_audit_passed，Nnrf/Namf 保留候选等级；增加只读 GetNFInstance Pilot 与 307/308 redirect AC | 统一中央设计与 ca-schemas Inventory 核验等级，防止将 Client Tools Callable 误归属 OpenAMSM | IR-009；SR-038；Issue #177；ca-schemas PR #2 R4 |
| 2026-12-01 | 0.3.171 | GPT-6.2（ChatGPT） | SR-038 inventory schema forward-state / pilot refs | 同步 SR-038 v0.1.10：Inventory Schema v2 可表达未来 Provider Binding / AVAILABLE；GetNFInstance NFProfile 本地定义与 CommonData 跨文件引用已校正 | 避免当前快照常量限制未来实施，并保持标准 Schema 引用准确 | IR-009；SR-038；Issue #177；ca-schemas PR #2 R5 |
| 2026-12-01 | 0.3.172 | DeepSeek Harness（lead） | 文档头、SR 清单、修订记录 | 将修复历史后的 IR-010 分支重新合入 SR-038 分支：保留 PR #170 的 36 项 SR 与 IR-010 修订历史，新增 SR-038（37 项 SR）并补入 SR-038 九条修订（顺延为 0.3.163～0.3.171） | SR-038 技术设计、IR/SR/功能树/治理索引与 IR-010 主线同时保留，修订版本连续唯一 | PR #184；SR-038 v0.1.10；Issue #177；main `b64aa58e` |
| 2026-12-01 | 0.3.173 | DeepSeek Harness（lead） | SR-033～SR-037 行、IR-010 专项、修订记录 | 同步 PR #170 独立复评整改：Operation 统一、SR-033 冻结 Event/Manifest/二进制 Delivery/断连/空 Body、SR-034/036 版本、SR-035 已发布契约阻塞、SR-037 响应 Schema 与 fixtures | 使治理索引版本与 SR 正文一致，不把外部阻塞写成已解决 | IR-010；SR-033～SR-037；F10；Review #6128570142；PR #170 |
| 2026-12-01 | 0.3.174 | DeepSeek Harness（lead） | SR-013 行、修订记录 | 同步 Compiler 合并后最终状态（#65 `fe0aeb1` / #66 `0ddfc8b`，独立复评已记录）；AC-013-02 不再写 PARTIAL「待独立复评」；SR-013 / AC-013-07 记录 SR-031 工具 + interim `/2` bridge 已落地但正式 Bundle 未发布；状态不升级 | 中央索引与 SR-013 v0.2.60 一致，且不把合并/复评/bridge 写成 AC PASS | Compiler #65/#66/#74；ca-skills #93/#94；Issue #62 |