# SR-032：SKILL 作者规范、Node 拆分与注释原则

> 文档类型：软件需求（SR）  
> SR 版本：0.1.24  
> 状态：**DRAFT / APPROVE_WITH_NON_BLOCKING_FOLLOWUPS**（PR #52 固定 Head `2dada9b1a5302e2e6fd7fbb36fb24c681ecc1d87` 的第四轮独立设计复评结论：P0=0 / P1=0 / P2=2 NON_BLOCKING；R4-P2-03 已由 SR-004 / SR-016 更新活动引用，R4-P2-04 已由 F09 §9.2 补齐 SchemaReference LSP；PR #115 集成后独立复评待完成；未授权 ca-skills / Compiler / Studio / Runtime 实施，产品 NOT_RUN）
> 创建日期：2026-11-27  
> 修订日期：2026-12-03  
> 上游需求：IR-008（关联 IR-003）  
> 功能：EC01 / F01 / F02 / F03 / F04 / F05 / F08 / F09（作者规范由 EC01 维护；Host、Importer、Runtime、Compiler、Studio 消费）  
> 设计依据：[EC01 CA-SL 与 Skill 作者体系架构](../架构设计/外部能力域/EC01-CA-SL与Skill作者体系架构设计.md) v0.2.5；[CA-SL 1.6.0 完整语言规范](../规范/CA-SL%201.6.0完整语言规范.md) v0.2.11；[SKILL 作者规范](../规范/SKILL作者规范.md) v0.2.6  
> 目标仓：odango-chan/ca-agent-next（仅中央设计和规范）  
> 上游来源仓：odango-chan/ca-skills，固定 main 780497a2918ad3e7bdff554ab64b0ba627e867e0  
> 关联 Issue：[ca-agent-next #49](https://github.com/odango-chan/ca-agent-next/issues/49)、父级迁移 Issue #12、CA-SL 设计 Issue #40、YAML-only reset #197  
> 固定设计基线：4873608f5ca854a6bb47cf1a83cb9214da4ae202
> 下一步：复评 PR #115 当前集成快照；仅在本仓设计门槛满足且取得明确授权后，另行创建外部实施 Issue。
> 全局评审范围：继承根目录 Agent.md 的 review_scope  
> 本文局部非目标：不冻结 Compiler Build / Artifact wire DTO、Plugin IPC 或生产级 Script sandbox；不授权 ca-skills、Compiler、Studio、Runtime 或其他兄弟仓实施；不声称 CA-SL 1.6.0 Release、Host Script Execution 产品实现、产品验收或 E2E PASS。

## 1. 目标

把 ca-skills 已整理的 Skill 作者经验迁移并收敛为 Next 的唯一中央作者规范，使作者、评审者和 Skill Studio AI Authoring 对以下事项有统一、可执行的判断依据：

- 什么行为应成为 Skill，什么应保留为公开 Capability，什么属于 Agent routing；
- Procedure Node 何时拆分、何时合并，以及一个 Node 的 Operation / Observation 边界；
- Precondition、Operation、Observation、Postcondition 四阶段的职责；
- YAML 注释应解释什么、不能承担什么；
- SKILL.md、Package 根目录共享 schemas/、scripts/、references/、assets/ 与可选 Assurance 的组织和所有权；
- LLM 通过 Host Resource Read 读取共享资源、通过同一 Host Script Runner 调用全部登记 transform / predicate Script 的边界；
- Capability-only、显式 arguments、when、Evidence 和 UNKNOWN 的作者约束；Skill 层不定义 Wait / await / polling。

本 SR 是中央文档迁移与规范设计，不是 ca-skills、Compiler、Studio 或 Runtime 的代码实施授权。

## 2. 来源基线与迁移范围

ca-skills 固定源提交：780497a2918ad3e7bdff554ab64b0ba627e867e0。

迁移来源包括：

- docs/authoring.zh-CN.md 与 docs/authoring.md；
- docs/authoring-model.md；
- docs/project-layout.md 与 docs/schema-ownership.md；
- .agents/skills/create-connectionagent-skill/SKILL.md；
- .agents/skills/create-connectionagent-skill/references/skill-granularity.md 与 authoring-syntax.md；
- Create / Modify / Release MAS Skill 的实际 Procedure 样本。

原中文作者指南和作者模型已在 Next 历史区归档。本轮再补齐英文指南、Skill Granularity、Authoring Syntax、Package Layout、Schema Ownership 和 Create Skill 工作流的只读原文。每份源文记录固定 commit 和 blob SHA。

特别区分：

1. 旧 Skill Granularity 说明的是 Skill package 与 Capability / routing policy 的边界，不是 Procedure Node 拆分规则。
2. 已核对的旧作者文档没有独立、完整的 YAML 注释规范；注释原则属于本次 Next 新增设计，不伪称为旧文档原文。
3. 旧 v1alpha5 语法、目录和 Callable 身份仅作为历史证据，不进入新版规范示例。

## 3. 设计范围

### 3.1 作者规范

新增《SKILL 作者规范》，并明确其与 CA-SL 1.6.0 语言规范的权威边界：语言规范定义原有 Procedure / Node / routes / arguments / PredicateSet 结构、Package 根目录共享资源、Script Registry、Script 输入输出 / Evidence / 错误语义和 Host Script Execution；作者规范定义资源组织、粒度、表达、注释和质量要求。不得为作者新增 Wait / await / polling 语法。当前 CA-SL 1.6.0 Skill 与本轮 E2E 的确定性编排唯一使用 assurance/procedure.yaml；不在当前 Skill Package / E2E 中混入 procedure.py。ca-runtime-next 的 Python-native Runtime 是独立下一阶段项目，待 YAML E2E 验收后继续，不因此退役。

### 3.2 Skill 与 Capability 粒度

保留可复用产品 / 领域 Skill 的原则；原始 Provider 操作、环境适配和无独立业务语义的 READ / MUTATION 保留为 Capability；routing 由 Agent 负责；禁止一 Tool Call 一个 Skill。

### 3.3 Node 粒度

一个业务 Node 表达一个主要业务动作，最多一个 Operation（公开 Capability 或纯本地 Script），可带一个直接相关的 READ Observation 和本动作的前后置 Predicate。

必须拆分：两个不同 Operation Capability、独立业务提交边界、具有独立生命周期 / 权威来源 / Correlation 且需要独立消费的证据确认边界，或需要执行独立业务动作的恢复路径。异步完成不构成作者 Node；等待、轮询和恢复由 Operation / Host Runtime 负责。

应保持合并：同一 Capability 内部的 Provider / HTTP / SBI / NAS / N2 / PFCP 子步骤；同一阶段的多个 Predicate；仅需通过 routes 跳转的 Outcome 分支；同一动作的直接 Observation / Postcondition 确认；简单参数映射。

允许最终 Postcondition-only Node（即使只有一个 Postcondition Predicate）、独立 Observation-only Node 和有明确边界的纯 Script Node；禁止 start-only、reconcile-only、HTTP-only、Provider handler-only，以及仅为承载单个中间 Predicate 而人为拆出的 Predicate-only Node。

### 3.4 注释

注释解释 why、业务上下文、非显然映射和固定来源；不得替代类型、Schema、参数、Predicate、Evidence、Effect、Outcome、routes、重试或权限契约。注释不得含密钥、用户数据或临时运行时 ID。复杂背景放 references，不逐行解释 YAML。

### 3.5 共享资源与 Script Execution

schemas/、scripts/、references/、assets/ 位于 Skill Package 根目录，不依赖 assurance/ 是否存在。Schema 使用 YAML 1.2 表示 JSON Schema 数据模型；Script 由 scripts/manifest.yaml 登记稳定 Script ID、精确包内入口、purpose、输入/输出 Schema。LLM 通过 Host Resource Read 按需读取当前 Package snapshot 的共享文本资源，并通过 Host-owned host.skill-script.execute system Capability 调用当前 Skill Registry 中登记的全部 transform / predicate Script；LLM、Procedure 与 Predicate 共用同一 Script Runner，不设置逐脚本标记或额外 Host 开关。Predicate Script 的直接 LLM 调用不产生 Evidence 或 Assurance Outcome。模型不得提交代码、路径、模块、函数、Evidence 或命令。Assurance Procedure / Predicate 与 LLM 使用同一脚本字节、Registry 和 Schema；脚本不得产生外部副作用。 确定性工作流 DAG 只能由 assurance/procedure.yaml 表达；scripts/*.py 仅是局部 transform / predicate helper，不能定义 Node、routes、业务流程或直接调用外部系统。当前阶段禁止在 CA-SL 1.6.0 Skill Package 中引入 procedure.py、模型生成 Python Procedure 或 YAML/Python 双轨；该范围约束不取消独立的 ca-runtime-next 项目。

### 3.6 AI Authoring

F09 的 AI Authoring 必须使用同一作者规范和完整正向示例生成、检查 Change Set；通过 F05 host.skill-resource.read 读取共享 Schema / Script 作为上下文，但当前 Procedure-only Change Set 只修改 assurance/procedure.yaml，并可引用已有 Script ID，不得修改 schemas/、scripts/ 或 scripts/manifest.yaml。不得生成 Wait / await / polling，不得通过注释补足机器语义，不得暴露 Callable / backendOperationId，不得机械拆分 Node。Apply 后仍须通过同一 1.6.0 Compiler gate；本 SR 不宣称现有 Studio 已实现。

## 4. 非目标

- 不冻结 Compiler Build / Artifact wire DTO、Plugin IPC、Script Runner 的具体进程实现或生产级沙箱 / Admission；这些由对应 Owner 的后续设计与实施 SR 冻结。
- 不支持 v1alpha5 / v1alpha6 兼容、双轨、自动迁移或旧包 fallback。
- 当前 E2E 不接入 Python-native Procedure Runtime；scripts/ 中的局部 helper 不得成为当前 YAML Procedure 的第二套编排语言。ca-runtime-next 保留为 E2E 完成后的独立下一阶段。
- 不修改 ca-skills、ca-skill-compiler、ca-skill-studio-demo 或其他兄弟仓。
- 不实现注释 Linter、Node 自动拆分器或新的 AI Authoring Runtime。
- 不把生产级 Admission、Trust、签名、额外 package digest 或完整 DFX 纳入 Demo。
- 不将文档设计评审等同产品发布、代码实现或 E2E PASS。

## 5. 依赖与边界

| 类型 | 依赖 | 影响 |
|---|---|---|
| 设计依赖 | CA-SL 1.6.0 v0.2.8 / SR-029；SKILL 作者规范 v0.2.4 | 原有 Node / routes / arguments / PredicateSet 语法、Capability 绑定、四阶段、共享资源根目录、Script Registry、Script I/O / Evidence / 错误契约、Host Resource Read / Script Execution 和 when 语义必须一致；Skill 层无 Wait / await / polling；本 SR 不冻结 Compiler wire API |
| 历史来源 | SR-023 / ca-skills v1alpha5 | 只用于来源核对和历史归档 |
| 消费者设计 | F01 / F02 / F03 / F04 / F05 / F08 / F09；SR-004 / SR-007 / SR-016 | Host Model Loop、Importer、Plugin Manager、Runtime Action Boundary、Host Resource Read、完整 Script Registry、Compiler / Bundle 和 AI Authoring 必须消费同一共享资源与 Script Execution 契约；现有产品实现状态不自动变化 |
| 外部发布依赖 | ca-skills 1.6.0 正式 Schema / Golden / Release | 正式发布前，本规范与语言稿均保持设计候选，不声称产品可执行 |
| 实施边界 | ca-agent-next | 本 SR 的目标仓仅为中央文档；如未来需要改动 ca-skills 或 Studio，另建目标仓实施 SR |

## 6. 验收条件

| AC | 验收要求 | 证据 |
|---|---|---|
| AC-032-01 | 作者指南、作者模型、Skill Granularity、Authoring Syntax、Package Layout、Schema Ownership、创建工作流和实际 Skill 样本均有固定源路径、commit / blob SHA 和迁移裁决 | 作者规范 §12、历史归档文件、恢复清单 |
| AC-032-02 | Skill package 粒度与 Node 粒度分开定义；Skill / Capability / Agent routing 边界明确 | 作者规范 §2、§6 |
| AC-032-03 | Node 拆分与合并规则严格符合 1.6.0 原有四阶段顺序、每种阶段最多一个、Operation / Observation Capability 边界和静态 DAG；Outcome-only 路由不得触发机械拆分；异步等待不成为作者 Node；禁止为单一中间判断人为拆分 Predicate-only Node，允许最终 Goal Postcondition-only Node 只有一个 Predicate 且 PASS 直接路由 SUCCEEDED；QoS 完整正向示例须在 normalize-qos Node 的 Precondition 中校验请求、同 Node Operation 做转换并保留 FAIL/UNKNOWN 路由；Create / Modify / Release 样本只用于结构性裁决 | 作者规范 §5～§6.7、§10；CA-SL 1.6.0 §6；固定源 Procedure 样本 |
| AC-032-04 | 注释规则区分解释性内容与机器执行契约，给出明确正反例；注释示例不伪装成可构建 Procedure；不把旧资料未定义的规则伪称为迁移原文 | 作者规范 §7.5、§12 |
| AC-032-05 | Package 文件职责、Schema 所有权、Capability-only、显式 arguments、when、Evidence / UNKNOWN 与 1.6.0 设计一致；明确 Skill 层不定义 Wait / await / polling，异步由 Operation / Host Runtime 负责 | 作者规范 §3～§5、§8～§10；CA-SL 1.6.0 §2、§5、§6、§10～§11 |
| AC-032-06 | F09 明确 AI Authoring 必须遵守同一作者规范，并保留用户确认和 Compiler gate | F09 §9.3 |
| AC-032-07 | IR、功能树、SR 索引、实施状态、文档目录、迁移审计和修订记录完整互链；不误报 1.6.0 Release / 实施 / E2E 状态 | 本 SR、各治理索引、PR 静态检查 |
| AC-032-08 | Procedure.inputs 只绑定精确 context SourcePath；Capability / Script arguments 使用具名映射，Predicate arguments 与参数签名有序对应；Predicate 参数 Schema 类型必须使用 CA-SL 定义的 `PackageSchemaPath | QualifiedSchemaId`（即 `SchemaReference`），本地路径严格相对 Package 根目录且限定 `schemas/`，外部 Schema ID 必须由 `Contract.dependencies` 中的精确 Alias 导出；Node 输出只引用 NodeId.operation.output / NodeId.observation.output；不定义 wait.output；作者规范不得发明正式语言 Schema 未冻结的参数结构 | 作者规范 §4.2；CA-SL 1.6.0 §6.1～§6.3 |
| AC-032-09 | 无 assurance/ 的 Skill 仅 LLM-guided，仍可携带并使用共享资源；存在 assurance/ 时所有必需文件与静态语义必须完整有效，不得静默降级；Skill 层无 Wait / await / polling 语法 | 作者规范 §3、§5；CA-SL 1.6.0 §2、§10 |
| AC-032-10 | schemas/、scripts/、references/、assets/ 位于 Skill Package 根目录，不受 assurance/ 可选性影响；Schema / Script 路径相对 Package 根目录；Schema YAML 源与 JSON Schema G.4 语义明确；同一资源不在 assurance/ 复制 | CA-SL 1.6.0 §2、§5、§8；作者规范 §3～§4；Package 格式规范 §2～§4 |
| AC-032-11 | Script Registry 精确登记 Script ID / file / entrypoint / purpose / I/O Schema；LLM 可调用全部已登记 transform / predicate Script，Procedure / Predicate 通过同一 Script Runner 调用；补齐 arguments → JSON input、Predicate Evidence projection / evidenceUsed、异常 / timeout / output invalid 诊断；无逐脚本 LLM 标记或额外 Host 开关；禁止模型提交代码/路径/命令和脚本外部副作用 | CA-SL 1.6.0 §8；F03 / F04 / F05 / F08；作者规范 §3～§4 |
| AC-032-12 | F01/F02/F03/F04/F05/F08/F09 与总体架构、SR-004/SR-007/SR-016 对无 Assurance 共享资源、Host Resource Read、完整 Script Registry、Compiler 资源闭包和 AI Change Set 边界无冲突；本 SR 新增的 Host Resource Read、完整 Script Registry / Script Runner 与 CA-SL 1.6.0 集成在各消费者中的实现仍 NOT_RUN / NOT_IMPLEMENTED；此项不覆盖其他 SR 已有的 VERIFIED / IMPLEMENTED 结果 | 对应设计说明书版本、跨文档一致性审计和 PR 静态检查 |
| AC-032-13 | CA-SL 1.6.0 保留原有 Node / routes / arguments / PredicateSet YAML 形状并明确规范文法；Procedure / Node / Stage / Predicate / Script Registry 字段、基数、映射/序列区别、SourcePath、SchemaReference（PackageSchemaPath / QualifiedSchemaId）和终态完整；不得新增 Wait 语法。正式机器 Schema / Golden 的发布责任与 NOT_RELEASED 状态明确 | CA-SL 1.6.0 §6.1～§6.3、§8；原 v1alpha4/v1alpha5 只读源规范对照；ca-skills 正式 Schema / Golden release gate |
| AC-032-14 | Host Resource Read 有精确请求 / 响应、当前 Run Package snapshot 绑定、路径根 / 路径穿越拒绝、文本媒体类型、单文件大小上限、拒绝诊断；F01/F02/F03/F04/F05/F08/F09/SR-004/SR-007/SR-016 均引用同一接口 | F05 §2.1；F01 / F03 / F04；SR-004 AC-004-01/02；SR-007 AC-007-08 |
| AC-032-15 | `when` 是有 Assurance Skill 的 `assurance/contract.yaml` 可选顶层字段；SKILL.md Front Matter 不声明 when，出现时按未知字段拒绝；无 Assurance Skill 没有 Contract、不声明 when；input 成员由同一 Contract.requestSchema 类型化，Compiler 发布 CheckedExpr/DescriptorSet，Importer 只校验正式 Manifest 与编译产物，不从 Front Matter 推导 | SKILL 作者规范 §3～§4；CA-SL 1.6.0 §2、§4～§5、§9；F02 §6～§7；F08 §2～§3；SR-004 AC-004-01～03；SR-013 AC-013-02 |

## 7. 当前状态与门禁

- 中央作者规范和历史来源归档：已通过 PR #115 收编进入 main；当前仅更新评审记录口径，不改变设计是否正式获批的判定。
- 独立设计评审（历史与当前分开）：PR #52 较早 Review #6089086623 对 Head `d39080091dc640eaf83eb2a338fc338abe8054e9` 的 NEEDS_REVISION（2 P1 / 3 P2）为**已被后续整改与复评取代的历史快照结论**；PR #52 第四轮独立 Review #6089893779 对 Head `2dada9b1a5302e2e6fd7fbb36fb24c681ecc1d87` 判定 APPROVE_WITH_NON_BLOCKING_FOLLOWUPS（P0/P1=0，P2=2），两项 P2 已有后续文档整改。PR #115 将其收编到 main（merge `574ca51122b49e48be20fadedca225b5fad3137c`），但对**当前主干整合版**的专项独立复评仍待执行；不得把源 PR #52 的 Review 冒充主干整合版全量批准，也不自动提升 SR 实施 READY。
- CA-SL 1.6.0 正式作者 Schema / Golden / Release：NOT_RELEASED。
- Compiler / Bundle / Studio / Runtime 产品验收：NOT_RUN。
- ca-skills 或其他外仓实施：未授权、未执行。
- DeepSeek Harness Goal：本 SR 未达到实施 READY，不得派发代码实施提示词。

## 修订记录

| 2026-12-03 | 0.1.24 | GPT-6.2（ChatGPT） | §3.1、§3.5、§4、依赖版本 | 明确当前 E2E 使用 YAML procedure.yaml，Python helper 仅为 Script Registry 局部能力；ca-runtime-next Python Runtime 保留为后续独立阶段，不与当前 E2E 绑定 | 落实 ca-agent-next#197 的作者格式纠偏 | ca-agent-next#197；SR-026 |

| 日期 | 版本 | 修订者/模型 | 章节 | 修改内容 | 原因 | 关联 |
|---|---|---|---|---|---|---|
| 2026-11-27 | 0.1.0 | GPT-6.2（ChatGPT） | 全文 | 建立 SKILL 作者规范迁移范围、Node / 注释规则和独立 AC | 将已有 ca-skills 作者经验纳入 Next 单一设计权威，避免旧语法直接复用或注释替代机器契约 | IR-008；Issue #49；SR-023/029 |
| 2026-11-27 | 0.1.1 | GPT-6.2（ChatGPT） | §3.3～3.4、§6 | 补充 SourcePath 与 Procedure.inputs 的准确边界，并增加 AC-032-08；同步作者规范修订版 | 防止作者规范擅自扩展 CA-SL 1.6.0 未冻结的参数结构 | Issue #49；IR-008；SR-032 |
| 2026-11-27 | 0.1.2 | GPT-6.2（ChatGPT） | §3、§6 | 增加 Assurance 有效性、LLM-guided 边界、Node-entry Wait 约束及 AC-032-09 | 让作者规范覆盖完整包生命周期与 Wait 作者边界，避免静默降级和伪造 Wait Node | Issue #49；IR-008；SR-032 |
| 2026-11-27 | 0.1.3 | GPT-6.2（ChatGPT） | §3.3、§6 | 将参数结构明确交由 CA-SL 1.6.0 正式 Schema / Golden 冻结，避免作者规范引入未定义语法 | 保持语言规范与作者风格规范职责分离 | Issue #49；IR-008；SR-032 |
| 2026-11-27 | 0.1.4 | GPT-6.2（ChatGPT） | 文档头、§3.3、§6 | 修正 SR 局部非目标；细化独立证据与分支拆分条件，补齐真实样本对照和注释正反例验收 | 防止 SR 自身非目标误指向归档文件，并让验收条件对应可核验内容 | Issue #49；IR-008；SR-032 |
| 2026-11-27 | 0.1.5 | GPT-6.2（ChatGPT） | 文档头、设计依据 | 将 EC01 架构设计基线更新至 v0.1.5 | 确保 SR 评审引用与 PR Head 中的架构文档一致 | Issue #49；IR-008；SR-032 |
| 2026-11-27 | 0.1.6 | GPT-6.2（ChatGPT） | §1、§3～§6 | 将 Package 根目录共享资源、YAML Schema 源、Script Registry 与 Host Script Execution 纳入作者规范范围，更新 F01～F09 依赖和 AC-032-10～12 | 修复 schemas/scripts 归入可选 Assurance 导致 LLM-only Skill 无法共享资源的架构问题 | Issue #49；IR-008；SR-032 |
| 2026-11-27 | 0.1.7 | GPT-6.2（ChatGPT） | 文档头、设计消费者 | 扩展 SR-032 功能归属至 F01/F03/F04/F05/F08，覆盖 Model Context、Host 内建 Tools Extension、Runtime Action Boundary、资源快照和 Bundle | 确保 Host Script Execution 的跨模块消费方纳入同一设计门禁 | Issue #49；IR-008；SR-032 |
| 2026-11-27 | 0.1.8 | GPT-6.2（ChatGPT） | §5～§6 | 更新 CA-SL / 作者规范依赖版本；将 Host Script Execution 双门禁纳入 AC-032-11 | 使 SR 验收与 CA-SL、Host 配置及作者规范的最终边界一致 | Issue #49；IR-008；SR-032 |
| 2026-11-27 | 0.1.9 | GPT-6.2（ChatGPT） | §5～§6 | 删除 `llmInvocable` 与 `scriptExecution.llmEnabled` 双门禁，更新 AC-032-11 为同一 Script Runner | 明确 Demo 中 LLM 默认可执行当前 Skill scripts/ 登记脚本，与确定性执行使用相同脚本能力 | Issue #49；IR-008；SR-032 |
| 2026-11-27 | 0.1.10 | GPT-6.2（ChatGPT） | §6、设计依赖 | 将 SR-032 设计依赖版本更新至 CA-SL 1.6.0 v0.1.9 / SKILL 作者规范 v0.1.7 | 确保 SR 验收引用的机器语义与作者规则均为移除双门禁后的最新基线 | Issue #49；IR-008；SR-032 |
| 2026-11-27 | 0.1.11 | GPT-6.2（ChatGPT） | §1、§3～§6 | 移除 Skill 层 Wait / await / polling 语法；补齐 CA-SL 原有 YAML 机器结构、Script I/O / Evidence / 错误契约、Host Resource Read；新增 AC-032-13/14 并纳入 SR-004/007/016 | 回应独立评审的真实阻断项，同时恢复既定语言边界，不重构原有四阶段语法 | Issue #49；IR-008；SR-032 |
| 2026-11-27 | 0.1.12 | GPT-6.2（ChatGPT） | §3～§6、AC-032-15、设计依据 | 增加 `when` 的 Front Matter 位置、Assurance-only 适用范围、Request Schema 类型来源与 Compiler/Importer 一致性门禁 | 落实用户确认的入口方案，防止无 Assurance Skill 声明未经编译的 when；历史错误入口判断，已由 0.1.13 撤销，不构成兼容方案| Issue #49；IR-008；F02/F08/F09；SR-004/013 |
| 2026-11-28 | 0.1.20 | GPT-6.2（ChatGPT） | 文档头、§9、修订记录 | 更新至 PR #52 第四轮独立复评快照，登记 0 P0 / 0 P1 / 2 非阻断 P2，并回填两项 follow-up 的集成位置 | 撤销过期 NEEDS_REVISION 状态，但不把源 PR 评审误报为 PR #115 集成后复评或实施授权 | Issue #49；SR-032；PR #52/#115；Review #6089893779 |

| 2026-11-27 | 0.1.13 | GPT-6.2（ChatGPT） | 文档头、AC-032-15、设计依据、修订记录 | 将 when 作者入口恢复为 assurance/contract.yaml 顶层唯一字段；Front Matter 不声明 when；更新 CA-SL / EC01 / 作者规范版本引用 | 统一作者规范、Compiler、Importer 与 Studio 的字段所有权，避免双入口兼容 | Issue #49；IR-008；F02/F08/F09；SR-004/013/016 |

| 2026-11-27 | 0.1.14 | GPT-6.2（ChatGPT） | 文档头、修订记录 | 同步 CA-SL 1.6.0 v0.2.5 与 SKILL 作者规范 v0.2.1；确认可选 3GPP requestType 的 has 守卫与 OAS3 根引用别名边界进入作者规范 | 保证 SR-032 的设计依据与当前唯一作者入口、原版 OpenAPI dialect 规则一致 | Issue #49；IR-008/009；PR #52 |

| 2026-11-27 | 0.1.15 | GPT-6.2（ChatGPT） | 文档头、设计依据、修订记录 | 同步 EC01 v0.2.3 与 CA-SL v0.2.6；纳入 3GPP optional requestType has 守卫和 OAS3 开放对象语义边界 | 保持作者规范与语言 / 架构权威文档一致，避免遗留无守卫示例和 dialect 冲突 | Issue #49；IR-008/009；PR #52 |

| 2026-11-27 | 0.1.16 | GPT-6.2（ChatGPT） | §3.3、设计依据、修订记录 | 澄清最终单 Predicate Postcondition-only Node 的合法例外，并与作者规范 v0.2.2 对齐 | 使 Node 粒度裁决不与 CA-SL 阶段文法和最终 Goal 聚合规则冲突 | Issue #49；IR-008；SR-032；PR #52 |

| 2026-11-27 | 0.1.17 | GPT-6.2（ChatGPT） | 文档头、设计依据、修订记录 | 同步 SKILL 作者规范 v0.2.3 的最终单 Predicate 例外和 QoS 示例 Node 合并 | 保持 SR-032 粒度原则、作者正向示例和 CA-SL 阶段自动推进语义一致 | Issue #49；IR-008；PR #52 |
| 2026-11-27 | 0.1.18 | ChatGPT（GPT-6） | §3.3、AC-032-03、设计依据、依赖版本、修订记录 | 以 CA-SL v0.2.7 / 作者规范 v0.2.4 为当前依据，明确中间 Predicate-only 负例、最终单 Predicate Postcondition-only 正例，以及 QoS 请求验证合并和异常路由不退化的验收项 | 将 Node 粒度争议转为可判定的 SR 验收条件，修复旧版本引用漂移 | Issue #49；IR-008；SR-032；PR #52 |
| 2026-11-27 | 0.1.19 | ChatGPT（GPT-6.2） | 文档头、AC-032-08/12/13、§7 | 限定 AC-032-12 的 NOT_RUN 范围为本 SR 新增能力；将 Predicate Schema 参数引用与 CA-SL SchemaReference 文法绑定；回填固定 Head 独立复评 NEEDS_REVISION 状态 | 避免将其他 SR 的既有实现状态覆盖为 NOT_RUN，并消除作者正向示例与 CA-SL EBNF 的不一致 | Issue #49；IR-008；CA-SL 1.6.0 v0.2.8；PR #52 |
| 2026-11-28 | 0.1.21 | GPT-6（ChatGPT） | 文档头、设计依据、修订记录 | 将 CA-SL 1.6.0 规范引用从 v0.2.9 对齐到现行 v0.2.10；增加追踪记录，保留 SR-032 整项 DRAFT 及产品 NOT_RUN | 避免已冻结 languageTarget、SchemaReference 与作者规范继续引用旧语言版号 | Issue #40/#49/#50；SR-029/032；PR #115 |
| 2026-11-28 | 0.1.22 | DeepSeek Harness / deepseek-v4.1-flash-1017 | 设计依据、修订记录 | 同步 EC01 v0.2.5 与 CA-SL 1.6.0 v0.2.11 当前版本引用 | 清理终审发现的版本引用漂移，不改变 SR 状态 | Issue #50；EC01、SR-013；PR #115 |
| 2026-11-28 | 0.1.23 | GPT-6（ChatGPT） | §7、文档版本与修订记录 | 将旧 #6089086623 NEEDS_REVISION 明确限定为历史快照，回填第四轮 #6089893779 的限定通过和 #115 主干独立复评待执行 | 防止历史失败结论覆盖当前限定评审结论，同时避免把合入误报为产品验收 | Issue #49；SR-032；PR #52/#115 |
