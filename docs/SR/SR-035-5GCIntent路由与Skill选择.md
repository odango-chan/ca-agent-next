# SR-035：5GC Intent 路由与精确 Skill 选择

> 文档类型：软件需求（SR）  
> SR 版本：0.1.0  
> 状态：DRAFT（待专项设计与独立评审；未授权实施）  
> 上游需求：[IR-010](../IR/IR%20总登记册.md#ir-010)  
> 功能归属：F10.03 5GC Intent 路由与 Skill 选择  
> 设计中心 / 目标实施仓：odango-chan/ca-agent-next（复用 F02 Catalog / Resolver）  
> 设计依据：[F10 UE 意图交互与处理设计说明书](../设计说明书/F10-UE意图交互/UE意图交互与处理设计说明书.md) §3、§7；F02 Skill 管理与选择设计说明书  
> 关联 SR：SR-034（ProducedGoal）、SR-036（目标 Skill）、SR-037（未完成 / 不支持响应）  
> 参考资料：ca-skills/skills/5gc-intent；ca-agent-demo#118（仅参考实现）  
> 修订日期：2026-11-30  
> 全局评审范围：继承根目录 Agent.md 的 review_scope。  
> 本文局部非目标：第二套 Resolver、Runtime 路由 Skill、通用跨领域规划平台或 Wi-Fi 文件传输。

## 1. 目标

将 SR-034 产生的 ProducedGoal 路由到一个当前 Catalog 中已发布、已准入且精确可加载的 Root Skill Artifact。首期只覆盖 5GC 大文件传输网络资源准备，目标业务 Skill 为 SR-036 定义的 5GC File Transfer Network Preparation Skill。

本 SR 负责 Host / F02 的 Skill 候选资格、路由结果校验、精确 Artifact 选择与加载，不负责领域网络动作。

## 2. 路由原则

1. 复用现有 F02 Skill Catalog / Resolver，不创建第二套 Skill Resolver 或独立 Skill Registry。
2. 路由只消费 ProducedGoal 的业务语义与 Host 当前已激活 Catalog 元数据；不读取完整 Skill 文件来构造重复 Catalog。
3. 首期 5GC 文件传输意图路由到 SR-036 对应的唯一 Root Skill；wifi-file-transfer 不在本批范围。
4. 现有 5gc-intent 内容可作为模型可见路由策略参考，但它不是一个先执行的 Runtime Skill，也不应形成“路由 Skill 执行 → 再执行目标 Skill”的伪执行链。
5. 仅当多个已准入候选确实存在时才需要模型参与选择；候选唯一时不强制额外路由 LLM 调用。Intent LLM 与 Skill Routing LLM 分开统计。
6. 模型只能从 Host 提供的精确候选集合中选择；不得创建 Skill、选择未准入 Skill、扩展 allowlist、发明 Variant 或绕过资格校验。
7. Skill 选择是执行入口选择，不是 Tool / Callable 选择。Callable 的可用性和权限由被选 Skill、Interface Package 与 Runtime 决定。

## 3. 精确身份与 Artifact 加载

- 路由结果必须指向一个精确的 Skill / Variant / Artifact identity（以 F02 当前正式契约为准）。
- Host 必须重新校验该 identity 仍属于当前 Catalog、当前环境可用且符合准入条件。
- Host 必须加载该精确 Artifact，并验证它与被选择身份一致；不得按名称重新模糊搜索或静默替换为“最新相似版本”。
- 选择证据应关联候选集、候选资格、模型输入 / 输出（若有）、精确 identity 和实际注入的 Skill 内容 / Artifact。
- 如果精确 Artifact 不存在、资格失效或加载校验失败，应明确失败，不得回退到旧 CA-SL 版本或未准入副本。

## 4. 路由结果

SR-035 需冻结与 F02 Host 选择契约一致的结果语义。当前业务语义至少区分：

- RESOLVED：唯一精确 Root Skill 已选择并加载；
- NEEDS_CONTEXT：意图缺少选择所必需的业务信息；
- NEEDS_EXTENSION：当前 Catalog 没有覆盖该意图的已准入 Skill；
- REJECTED：模型 / 调用方返回未提供或不合法的候选身份。

具体 wire Schema 和错误标签由设计评审与 F02 现有契约对齐，不在本 SR 拆分阶段另造第二套结果 DTO。

## 5. 非目标

- 不把 5gc-intent 当作一个需要 Runtime 执行的中间 Skill。
- 不在路由阶段把用户可见名称转换成 IMSI；身份查询由 SR-036 所选 Skill 的业务规划阶段调用已准入 READ Capability。
- 不推断当前网络状态、环境网络策略或 Provider Binding。
- 不生成 Procedure / Callable invocation，不决定是否创建 PDU Session、Edge Cache 或 Virtual Group。
- 不在本 SR 修改 ca-skills 的 5gc-intent 作者源；如果设计审查确认作者源必须改变，先形成明确影响分析，再决定是否新增 ca-skills 目标 SR。
- 不引入 Skill 市场、跨组织发现、服务发现或第二套授权系统。

## 6. 依赖分类

### 设计依赖

- SR-034 的 ProducedGoal Schema。
- F02 Catalog / Resolver / exact Artifact load 契约。
- SR-036 的首期 Root Skill 身份与适用范围。
- CA-SL 1.6.0 的 Skill Artifact / Assurance 契约；when 仅位于 assurance/contract.yaml。

### 实施依赖

- ca-agent-next 当前 F02 Resolver / Catalog 可用于精确候选资格和加载。
- SR-035 达到 READY 后才创建独立实施 Issue；不以 SR-036 所有网络 Callable 均已发布作为路由模块设计评审的默认阻塞。

### 系统集成依赖

- SR-034 的真实 ProducedGoal；
- SR-036 的可加载 CA-SL 1.6.0 Root Skill Artifact；
- F02 的精确选择和加载证据。

## 7. 验收条件

| AC | 验收内容 |
|---|---|
| AC-035-01 | 复用 F02 唯一 Catalog / Resolver，未新增第二套 Skill Resolver / Registry。 |
| AC-035-02 | 首期 5GC 文件传输 ProducedGoal 只能选择 SR-036 的已准入 Root Skill；不路由到 Wi-Fi Skill。 |
| AC-035-03 | 只有一个有效候选时不强制额外 Routing LLM；存在多个候选时模型只能选择 Host 提供的精确候选。 |
| AC-035-04 | 未准入、过期、伪造、不可加载或不属于候选集的 Skill identity 均被拒绝。 |
| AC-035-05 | 选择 identity 与实际加载 / 注入的 Artifact 精确一致，记录候选集和因果 provenance。 |
| AC-035-06 | 5gc-intent 路由策略不被执行为 Runtime 中间 Skill，不发生二次伪造 Run。 |
| AC-035-07 | NEEDS_CONTEXT / NEEDS_EXTENSION / REJECTED 进入 SR-037 对应响应语义；不因失败而调用任意 Tool 或未准入 Skill。 |

## 8. 设计交付物

- ProducedGoal → Skill eligibility / candidate mapping；
- 与 F02 当前 Catalog / Resolver 的精确接口与 Artifact identity 关系；
- 路由模型是否需要调用的条件、输入输出和证据；
- 选择失败、过期身份和候选集变更的负例；
- 首期 5GC File Transfer Root Skill 的精确发布身份依赖。

## 9. 实施与留痕门禁

本 SR 只追踪 Next 中央设计。设计 READY 后创建 ca-agent-next 实施 Issue。不得以 ca-agent-demo PoC 或作者报告代替 Next 产品实现与验收证据。

## 修订记录

| 日期 | 版本 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 从 IR-010 / F10 拆出 5GC Intent 路由与精确 Skill 选择 SR | 将 Goal 生成、Skill 路由和领域 Skill 执行拆分为独立责任 | IR-010；SR-034/036；PR #170 |
