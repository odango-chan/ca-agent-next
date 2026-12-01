# SR 总索引

> 文档类型：软件需求索引  
> 文档版本：0.3.158
> 状态：36 项 SR：4 VERIFIED（SR-001/002/003/024 限定模块）、2 IMPLEMENTED（SR-015 设计移交 / SR-028 uv 主干实现）、30 DRAFT、0 IN_PROGRESS。PR #115 已合入受保护 main（最终受审 Head `041e21ac8a4c99b509b09c809c156ed528455899`，merge `574ca51122b49e48be20fadedca225b5fad3137c`）；原作者/源 PR 的 CLOSED/superseded 不等于独立 MERGED。AC-028-01～10 原始证据见 Issue #96，合并后的 main SHA 产品独立复验仍待执行，不能升级 VERIFIED/RELEASED。 CI 和后续 PR 的最新状态必须按 GitHub 实时查询。
> 修订日期：2026-12-01\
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
- PR #1/#32/#34/#115 均已合并（各自独立范围）；36 项 SR 现为 4 VERIFIED、2 IMPLEMENTED、30 DRAFT，0 IN_PROGRESS；SR-028 的 VERIFIED 门槛见 #96。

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
| [SR-033](../SR/SR-033-AMF自定义IntentHandlerIngressPlugin.md) | [IR-010](../IR/IR%20总登记册.md#ir-010) | AMF 自定义 IntentHandler Ingress Plugin（唯一 /intent/supi/{supi}；opaque-byte ingress / response transport；固定可信 Event type amf.intent-handler.request） | DRAFT（v0.2.1；中央设计待独立评审；ca-ngc-plugin 已创建但为空） |
| [SR-034](../SR/SR-034-UE自然语言意图理解与ProducedGoal契约.md) | [IR-010](../IR/IR%20总登记册.md#ir-010) | 唯一 file_transfer Intent + 五种 Operation；IntentDraft 作为原 Skill Request Result 返回 Host，Host 校验并生成 Goal；外部用户 mention 保持 UNRESOLVED | DRAFT（v0.8.9；不新增 Result 通道，CA-SL 1.6.0 无 nested Skill Call；真实 Invocation 接口 NOT_RUN；ca-agent-next Host + ca-skills Intent Skill） |
| [SR-035](../SR/SR-035-5GCIntent路由与Skill选择.md) | [IR-010](../IR/IR%20总登记册.md#ir-010) | Business Skill 先通过正式业务 READ Tool 查询并正常 Result 返回 Host；Host 才按条件经同一个 F02 Resolver 选择 SR-036 后继 Skill Request，已结束前驱不恢复 | DRAFT（v0.5.11；INV-01～20 均 NOT_RUN；业务 Result projection 与内部 typed when input 两项 P1；网站/目录 READ Publisher 合同待核对） |
| [SR-036](../SR/SR-036-5GC文件传输网络资源准备Skill.md) | [IR-010](../IR/IR%20总登记册.md#ir-010) | 只有已接受且明确同意加速、业务 Result 具可信 READ 来源时，Host 顺序发起独立 SR-036；SR-036 Procedure 在 Mutation 前再次按正式网站 READ 合同验证业务前置条件 | DRAFT（v0.3.4；网站业务 READ / 网络最小 Capability、Owner、Callable、Observation 正式合同待核对；目标 ca-skills） |
| [SR-037](../SR/SR-037-UE响应语义与Payload契约.md) | [IR-010](../IR/IR%20总登记册.md#ir-010) | 唯一 file_transfer Intent 的五种 Operation；每个内部 Skill Result 都直接返回 Host，原 AMF/UE Request 只由 Host/F05 一次响应 | DRAFT（v0.3.4；UE Response Schema 待专项评审；目标 ca-agent-next） |


**五项 SR 的阶段专项记录（以下为阶段 READY/REVIEW_REQUESTED，不提升整项主状态）：**

| SR | 阶段状态 | 阶段覆盖 AC | 已有证据与未完成事项 | 来源与跟踪 |
|---|---|---|---|---|
| [SR-013](../SR/SR-013-Compiler已检查when与发布产物.md) | 阶段 READY（中央只读核验） | AC-013-01 固定归档完整性 | PR #110 修复已纳入完整 59 Blob 归档树；Issue #102 独立复验 58/58、SHA256SUMS、audit_evidence.py、Python 18/18 PASS；`vet.log` NOT_ARCHIVED；AC-013-02 PARTIAL（第七轮复评 0 P1；Runtime P1 已关闭；剩余文档 P2 已整改，待最终定向确认）、AC-013-03 候选、AC-013-04/06 PARTIAL、AC-013-05/07 BLOCKED。 | [#77](https://github.com/odango-chan/ca-agent-next/issues/77#issuecomment-7209276846)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95)；[#102](https://github.com/odango-chan/ca-agent-next/issues/102) |
| [SR-016](../SR/SR-016-工作台设计移交与条件编辑.md) | 阶段 READY（中央只读核验） | AC-016-01、AC-016-09 设计对照 | AC-016-01 v0.3.40 已正式定义；新定义下 14 组配对仍 NOT_RUN；MIG-016-01 仅历史台账；AC-016-09 仅设计对照，六宿主未实测。 | [#78](https://github.com/odango-chan/ca-agent-next/issues/78#issuecomment-7210318006)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95)；[#106](https://github.com/odango-chan/ca-agent-next/issues/106) |
| [SR-017](../SR/SR-017-业务插件设计移交.md) | 阶段 READY；AC-017-02 PASS（目标仓模块/test-Host） | AC-017-01～04；#103 设计闭合 §11；§12 验收 | F06 v0.3.19 §4.1/§4.2 + SR-017 v0.2.30；目标仓 plugin main `fc0eacf` 的 27 fixture/12 标签/双路/身份边界与 HTTP/2 test-Host e2e 经独立验收判定 **AC-017-02 PASS**（Comment 7260277702）；AC-017-03/04 静态 PASS；Next Host/系统 E2E、生产 T0、正式 Package 仍 NOT_RUN/BLOCKED。 | [#79](https://github.com/odango-chan/ca-agent-next/issues/79#issuecomment-7210443123)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95)；[#103](https://github.com/odango-chan/ca-agent-next/issues/103) |
| [SR-018](../SR/SR-018-业务所有者设计移交.md) | 阶段 READY（AC-018-01/02/04 设计移交；AC-018-03 BLOCKED） | AC-018-01～04、历史 UE-requested Release | 当前 main 设计独立复评 APPROVE_FOR_READY（0 P0/0 P1/6 P2，Comment 7259236174）；AC-018-04 静态 PASS；AC-018-01/02 设计 READY、实现/运行仍 FAIL/NOT_RUN；AC-018-03 BLOCKED_EXTERNAL_INPUT；历史 Owner/隔离 Release E2E 限定 PASS；env-openamsm PR #29 MERGED（20 patch/59 publish/142 Python/5 C suites 本地 PASS）；真实 PFCP E2E 与 AC-018-01/02 仍 NOT_RUN，AC-018-03 BLOCKED。 | [#80](https://github.com/odango-chan/ca-agent-next/issues/80)；[#104](https://github.com/odango-chan/ca-agent-next/issues/104)；[env-openamsm#28](https://github.com/odango-chan/env-openamsm/issues/28) |
| [SR-019](../SR/SR-019-仿真对端设计移交.md) | 阶段 READY；AC-019-02/03 模块 PASS（PR #87/#91 MERGED） | AC-019-01～04 固定源静态移交 + AC-019-02 联合 fixture + AC-019-03 进程生命周期 | 固定输入 `env-5gc-sim@6ba1dc4`，AC-019-02 受审 Head `5202638`/merge `0bc541e`（CI `46292253753`）；AC-019-03 由 PR #91 merge `e3d1542` 覆盖进程启动/health/reset/优雅关闭（CI `46339407315`、main `46339605575`）；peer ↔ Plugin Create 跨进程组合见 SR-019 §10（plugin PR #6 merge `821e6fa`）；T0 classifier v1.3.0 已发布并由 Plugin PR #7 合入消费；正向 Update/continuation 跨仓组合尚未执行，改记 NOT_RUN；真实 NF/E2E NOT_RUN。 | [#81](https://github.com/odango-chan/ca-agent-next/issues/81#issuecomment-7210443123)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95)；[#105](https://github.com/odango-chan/ca-agent-next/issues/105) |

**IR-009 增量设计（独立于 PR #46 原 24 项评议）：**新增 [SR-031](../SR/SR-031-3GPP公共Schema-only-Publisher.md) 与 [EC01.3GPP 原版 OpenAPI 引用设计](../设计说明书/EC01-3GPP公共Schema/3GPP公共Schema发布与Skill分阶段消费设计说明书.md)。当前 `PostSmContexts.requestBody` 选定闭包为四份原版 YAML / 102 个 Schema Component；原件 byte-for-byte 不变，Plugin 原生 OAS3 multipart，Compiler 直接引用 pin 后 `components/schemas`，NAS/NGAP Codec Output 独立发布。SR-031 产品 AC 全部 NOT_RUN；新增 AC 不继承 PR #46 原 24 项设计评议。

**IR-008 / SR-032 增量设计（独立于 PR #46 原 24 项评议）：**新增 [SR-032](../SR/SR-032-SKILL作者规范与Node设计原则.md)、[SKILL 作者规范](../规范/SKILL作者规范.md) 和 EC01 历史作者源归档。Skill Package 根目录共享 `schemas/`、`scripts/`、`references/`、`assets/` 与可选 `assurance/` 分离；Host Resource Read / Script Runner 复用唯一 Host / Plugin Manager 边界。PR #52 固定 Head `2dada9b` 第四轮复评 0 P0 / 0 P1 / 2 非阻断 P2；P2-03 活动引用和 P2-04 SchemaReference LSP 已由 PR #115 Head `84c66b7` 收编，PR #115 独立复评待完成；外部产品实施和 CA-SL 1.6.0 Release 仍 NOT_RUN。

**IR-010 / F10 UE Intent E2E 增量设计：**按独立责任拆分为 [SR-033](../SR/SR-033-AMF自定义IntentHandlerIngressPlugin.md)（AMF ingress / opaque-byte transport）、[SR-034](../SR/SR-034-UE自然语言意图理解与ProducedGoal契约.md)（唯一 file_transfer Intent + 五种 Operation；LLM 理解后才注入；Host 只校验结构 / 证据 / 来源，保留未解析实体 mention）、[SR-035](../SR/SR-035-5GCIntent路由与Skill选择.md)（根 Intent Skill 与业务 Skill 复用同一个 F02 Resolver，通过 when 确定性选择；业务 Skill 通过 READ Tool 解析外部实体 / 状态）、[SR-036](../SR/SR-036-5GC文件传输网络资源准备Skill.md)（仅为已接受且明确同意加速的接收方准备最小额外 5GC 网络资源；业务状态由 Skill 查询）和 [SR-037](../SR/SR-037-UE响应语义与Payload契约.md)（唯一 Intent 下五种 Operation 的 Agent 处理结果及加速网络响应）。网站先计算文件大小再启动分块上传，上传启动后弹窗通知；接收方接受后网站普通分块传输与加速询问并行；仅明确同意且业务 Tool 验证通过才调用 SR-036。网站负责通知、文件数据面和普通网络，Agent 不提供 transfer.start、不计算耗时、不发送通知、不准备普通基础网络。五项 SR 均 DRAFT；业务 Skill / READ Tool 的精确发布身份仍待设计，不创建目标仓实施 Issue，不授权代码实施。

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
| SR-013 | APPROVE_FOR_READY（限定历史快照）/ 当前增量复评 PENDING | AC-013-01 固定归档/历史 PoC 独立复验 PASS（58/58）；`vet.log` NOT_ARCHIVED；AC-013-02 PARTIAL（第七轮复评 0 P1；Runtime P1 已关闭；待最终定向确认，不自称 PASS）；AC-013-03 候选；AC-013-04/06 PARTIAL；AC-013-05/07 BLOCKED | DRAFT |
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
| [SR-009](../SR/SR-009-OpenAMSM%20SBI%20事件插件与二进制产物交接.md) | #116 旧快照限定批准仍只绑定历史设计；AC-009-04 生产 classifier 模块 PASS | ca-client-tools v1.3.0 正式发布；ca-openamsm-plugin PR #1/#3/#7 均已 MERGED，PR #7 精确 pin 并调用共享 classifier；post-merge Linux/Windows CI #46572841200 SUCCESS；Ext1/Host 三元/Next Host/系统 E2E 仍 NOT_RUN | [#116](https://github.com/odango-chan/ca-agent-next/issues/116)；[Plugin Issue #2](https://github.com/odango-chan/ca-openamsm-plugin/issues/2)；[Plugin PR #7](https://github.com/odango-chan/ca-openamsm-plugin/pull/7)；[Release v1.3.0](https://github.com/odango-chan/ca-client-tools/releases/tag/v1.3.0) |
| [SR-010](../SR/SR-010-OpenAMSM%20工具插件与按需编解码集成.md) | AC-010-01～05 模块 PASS（复核整改完成） | AC-010-01～05 | PR #126 MERGED（受审 Head `bfc4972`、merge `f23c7e7`）；PR #131 MERGED（受审 Head `20b4b09`、merge `131290b`，4 轮独立复核最终 APPROVE_FOR_READY，0 P0/0 P1）；104 项 `test_artifact_channel.py` 与 gate 391/391 PASS；AC-010-06a/06b/07/08/09/10 与正式 Provider 2.0.0 互操作仍 NOT_RUN/BLOCKED，整项 DRAFT。 | [#94](https://github.com/odango-chan/ca-agent-next/issues/94)；[PR #126](https://github.com/odango-chan/ca-agent-next/pull/126)；[PR #131](https://github.com/odango-chan/ca-agent-next/pull/131) |
| [SR-011](../SR/SR-011-真实%20OpenAMSM%20创建修改释放端到端验证.md) | AC-011-05 Host 模块前置 PASS（PR #150 MERGED）；Host response/delivery 生命周期模块 IMPLEMENTED（PR #182，四轮独立评审 Round 3/4 APPROVE_FOR_READY，0 P0/0 P1） | AC-011-05 Host 模块；AC-011-06 静态架构断言 | 三元权威表已合入 main（受审 Head `0c85ddf`、merge `4578073`；41/41、gate 677/677）。生命周期增量覆盖 Request→Skill Result→Response→Delivery 边界、状态机、失败/异常终止最终责任、重复投递/重放、TTL 到期、公开响应快照隔离、abort clock fallback、replay/shutdown in-flight 同步与模型完成声明门禁（82/82）；宿主回归 175/175；Ubuntu/Windows 全量 gate 各 771/771（Head `ca335bf`，CI #46602221295）；系统 E2E、AC-011-01～04/06 与真实 OpenAMSM/Provider/Owner 仍 BLOCKED/NOT_RUN，整项 DRAFT。 | [#75](https://github.com/odango-chan/ca-agent-next/issues/75#issuecomment-7210271472)；[#149](https://github.com/odango-chan/ca-agent-next/issues/149)；[PR #150](https://github.com/odango-chan/ca-agent-next/pull/150)；[PR #182](https://github.com/odango-chan/ca-agent-next/pull/182) |
| [SR-012](../SR/SR-012-Compiler设计归档与跨仓收敛.md) | 阶段 READY（中央只读核验） | AC-012-01 的 Next→源仓静态部分、03 | [固定源报告](../issue-95-fixed-source-handoff/SR-012.md)已核对 218/12、blob 与正文差异；01 限定范围及 03 静态门槛 PASS；02 与源仓回链 NOT_RUN。 | [#76](https://github.com/odango-chan/ca-agent-next/issues/76#issuecomment-7210373026)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95) |
| [SR-013](../SR/SR-013-Compiler已检查when与发布产物.md) | 阶段 READY（中央只读核验） | AC-013-01 固定归档完整性 | PR #110 修复已纳入完整 59 Blob 归档树；Issue #102 独立复验 58/58、SHA256SUMS、audit_evidence.py、Python 18/18 PASS；`vet.log` NOT_ARCHIVED；AC-013-02 PARTIAL（第七轮复评 0 P1；Runtime P1 已关闭；剩余文档 P2 已整改，待最终定向确认）、AC-013-03 候选、AC-013-04/06 PARTIAL、AC-013-05/07 BLOCKED。 | [#77](https://github.com/odango-chan/ca-agent-next/issues/77#issuecomment-7209276846)；[#95](https://github.com/odango-chan/ca-agent-next/issues/95)；[#102](https://github.com/odango-chan/ca-agent-next/issues/102) |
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
| 2026-11-30 | 0.3.119 | GPT-6.2（ChatGPT） | §2 SR 清单、统计、修订记录 | 新增 SR-033，归属 IR-010 / F10，限定唯一 AMF IntentHandler 路由和现有 Host/Skill/Artifact/Delivery 复用 | 为 UE 意图交互建立独立、可验收的 Ingress Plugin 系统需求，避免并入 SR-009 | IR-010；F10；SR-033；Issue #168 |
| 2026-11-30 | 0.3.120 | GPT-6.2（ChatGPT） | §2 SR 清单、修订记录 | 同步 SR-033 的 UTF-8 自然语言 Payload Profile 与 F04 LLM 意图理解边界；Plugin 继续只做 opaque-byte ingress | 将首期文本与 LLM 决策纳入需求追踪，同时保持 Plugin / Host / Skill 职责分离 | IR-010；F10.02；SR-033；Issue #168；PR #170 |
| 2026-11-30 | 0.3.121 | GPT-6.2（ChatGPT） | §2 SR 清单、统计、IR-010 专项、修订记录 | 将 IR-010 / F10 拆分为 SR-033～SR-037，明确各自目标仓、首期最小网络资源准备边界和所有 SR 均 DRAFT；更新 36 项 SR 统计 | 用户确认先拆分方案、逐项设计；防止将 Tool 参考、旧 Skill 或非本次生产能力混入范围 | IR-010；F10；Issue #168；PR #170 |
| 2026-11-30 | 0.3.122 | GPT-6.2（ChatGPT） | SR-034 / SR-035 / IR-010 专项、修订记录 | 将 Intent LLM 改为普通 Intent Skill，并把 SR-035 调整为 Host-governed Skill Delegation；同步 SR 索引与责任边界 | 统一 Skill 抽象，保留 F02 唯一选择权威 | Issue #168/#174；F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.3.123 | GPT-6.2（ChatGPT） | SR-034 / SR-035 / IR-010 专项、修订记录 | 补充 F02 Header / Routing Metadata 先选 Skill、选中后再加载完整 Skill 内容的分层规则 | 对齐用户已确认的 Header-first Skill routing 与选中后加载顺序 | Issue #174；F02；F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.3.124 | 同步 SR-034 v0.6.0 / SR-035 v0.3.2：IntentDraft 由 Host 校验并构造 canonical ProducedGoal，F02 不接受 IntentDraft；记录 F01/F04 Skill Result 返回通道仍待冻结 | 使 SR 索引反映本轮 ProducedGoal 契约和真实 P1 依赖 | Issue #174；F01/F04；F02；F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.3.125 | 同步 SR-034 v0.6.1 / F10 v0.2.9 的责任边界：Intent Skill 返回 IntentDraft，Host 构造 canonical ProducedGoal 并发起 Delegation | 保证治理索引与 SR / F10 的 Host-owned Goal 发布权一致 | Issue #174；F01/F04；F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.3.126 | 同步 SR-034 v0.6.2：IntentDraft / ProducedGoal 统一 subject locator，补充必需参数缺失与不支持参数的结果映射 | 让 SR 索引反映最新机器契约和状态处理规则 | Issue #174；SR-034/035/036/037；PR #170 |
| 2026-11-30 | 0.3.127 | 同步 SR-034 v0.7.0、SR-035 v0.4.0、SR-036 / SR-037 v0.2.0：三种 Intent 家族、transfer.start、并行上传 / 接收方交互和接收方同意后的可选加速 | 保持 SR 总索引与 F10 / IR-010 当前首期业务一致 | Issue #174；F10 v0.3.0；SR-034～SR-037；PR #170 |
| 2026-11-30 | 0.3.128 | 同步 SR-034 v0.8.0、SR-035 v0.5.0、SR-036 / SR-037 v0.3.0；明确网站负责上传和普通分块传输，SR-036 仅处理明确同意后的加速网络资源 | 保持 SR 总索引与 F10 v0.4.0 的网站流程和 Agent 边界一致 | Issue #174；F10 v0.4.0；SR-034～SR-037；PR #170 |
| 2026-11-30 | 0.3.129 | 同步 SR-035 v0.5.1、SR-036 v0.3.1、SR-037 v0.3.1；明确加速 Skill 的 Registration 检查为条件性只读前置 | 保持 SR 索引与 F10 v0.4.1 当前边界一致 | Issue #174；F10 v0.4.1；SR-034～SR-037；PR #170 |
| 2026-11-30 | 0.3.130 | 同步 SR-034 v0.8.1、SR-036 v0.3.2、F10 v0.4.2；明确接收者经现有 Intent ingress 提交加速意图，响应走既有 UE 路径 | 保持索引摘要与当前业务流程和接口边界一致 | Issue #174；F10 v0.4.2；SR-034～SR-037；PR #170 |
| 2026-11-30 | 0.3.131 | 同步 SR-035 v0.5.2，统一子 Skill 名称为可选加速网络资源准备 Skill | 避免 SR-035 路由和 SR-036 业务 Skill 身份仍使用普通网络准备旧名称 | Issue #174；SR-035/036；F10；PR #170 |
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
