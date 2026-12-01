# SR-034：UE 自然语言意图理解与 ProducedGoal 契约

> 文档类型：软件需求（SR）  
> SR 版本：0.9.0  
> 状态：DRAFT（待专项设计与独立评审；未授权实施）  
> 上游需求：[IR-010](../IR/IR%20总登记册.md#ir-010)  
> 功能归属：F10.02 自然语言意图理解与 ProducedGoal  
> 设计中心：odango-chan/ca-agent-next  
> 目标实施仓：ca-agent-next（Host / F02 / ProducedGoal handoff）与 ca-skills（Intent Skill 作者源）  
> 设计依据：[F10 UE 意图交互与处理设计说明书](../设计说明书/F10-UE意图交互/UE意图交互与处理设计说明书.md) §3、§5、§7；F01 Agent Core / Host、F02 Skill Catalog / Resolver、F04 Model Loop / Runtime、F05 Artifact  
> 关联 SR：SR-033（请求 Artifact）、SR-035（Skill Delegation / F02 子 Skill 选择）、SR-036（业务 Skill）、SR-037（结果响应）  
> 修订日期：2026-12-01  
> 全局评审范围：继承根目录 Agent.md 的 review_scope。  
> 本文局部非目标：F02 根 / 子 Skill 选择与委派机制细节（SR-035）、业务 Skill 的 Procedure / Callable 选择、Runtime 网络执行和通用多模态理解。

## 1. 目标

将 SR-033 交接的首期 UTF-8 自然语言请求严格解码，并交给一个普通、受 F02 管理的 Intent Understanding Skill。该 Skill 使用既有 F04 Model Loop / ModelClient 理解用户意图并返回未经信任的 IntentDraft；只有模型明确识别唯一业务 Intent 和一个明确 Operation，且 Host 完成结构、原文证据与 actor 来源校验后，Host 才生成唯一 ProducedGoal。

首期只有一个业务 Intent：file_transfer。LLM 在理解后才在 IntentDraft 中给出该 Intent；未理解时不得输出 unknown Intent，Host 也不得注入 intent、生成 ProducedGoal 或启动第二阶段 F02 选择。一个 Intent 下通过五种 Operation 区分用户交互：start、accept、reject、accelerate_accept、accelerate_reject。

Intent LLM 不是 Host 中独立于 Skill 的前置组件；它是 Intent Skill 内部使用的模型能力。Intent Skill 与其他 Skill 一样由 F02 Catalog / Resolver 选择、加载和绑定。根 Intent Skill 由可信入口 Event type 的 when 确定性选择，不能使用尚未产生的 input.intent；选中后只加载该 Skill 的完整 SKILL.md，references 等资源按需读取，不存在  设计。

本 SR 负责 Intent Skill 的语义输出、IntentDraft / ProducedGoal 契约及 Host 对输出结构、证据和来源的校验。Host 不解析外部业务实体、不查询用户目录或网站状态。ProducedGoal 中的“小王”等名称只是未解析的业务实体 mention；被选中的 File Transfer Business Skill 必须通过 Procedure 调用已准入 READ Tool 完成实体解析和业务状态查询。委派请求、子 Skill 选择和父子 Invocation 生命周期由 SR-035 设计。

## 2. 首期输入契约

- 输入来自 Host-owned 入站 Artifact，业务 Profile 为 ue-intent/utf8-natural-language-v1。
- 仅允许严格 UTF-8；不得使用 replacement character 静默修复无效序列。
- 空 body、仅空白文本、无效 UTF-8 在 Intent Skill / Model Loop 调用前拒绝。
- 实际 SUPI 始终留在 Host-owned Context，不进入 Intent Skill 的 Model Loop Prompt / Context，也不进入 ProducedGoal；后续子 Skill 如确有必要，只能由 Host 按最小权限单独投影。
- 用户文本是不可信输入；提示注入不得修改系统策略、Skill Delegation 规则、工具权限、模型约束或 Runtime Action Boundary。

## 3. ProducedGoal 语义要求

SR-034 需要冻结一个权威 ProducedGoal Schema，并让下游直接引用同一语义对象，不得在 Intent / Goal / Planning / Skill 之间复制出多份含义不一致的 DTO。

ProducedGoal 至少表达以下业务语义：

- 用户请求的业务操作 / 目标；
- 发送方、接收方等主体引用（保留用户原始引用和顺序）；
- 用户明确提供的业务参数；
- 用户明确表达的语义约束、优先级和时间要求；
- 对每项值的来源 / 显式性标记，使下游可区分用户提供、上游业务上下文提供和未提供。

具体字段名、版本标识、必填性和枚举由后续设计评审冻结；不得在本 SR 拆分阶段假装已经存在共享 Goal 公共契约。

### 3.1 业务意图与动态网络事实分离

ProducedGoal 不得包含模型臆造的下列事实：

- SUPI / IMSI 或当前身份目录映射；
- UE 注册状态、在线状态、IP 地址；
- PDU Session ID / Session 状态 / DNN / S-NSSAI / QoS 当前值；
- Edge Cache、Virtual Group、Connectivity 或其他网络资源状态；
- Provider Binding、Callable ID、Observation 结果、Predicate verdict、Commit / Runtime outcome。

需要上述事实时，由已选 Skill 在执行上下文中通过已准入 READ Capability / Observation 获取。

### 3.2 用户意图完整性

- 接收方数量和顺序必须来自当前用户意图或明确授权的业务输入；Scenario 不得注入或覆盖 receiver 集合。
- 不得根据环境中当前可用 UE 自动增删用户请求的接收方。
- 对别名、歧义、缺少主体或相互冲突的约束，必须保留可诊断结果供后续澄清；不得猜测。
- 不把“网络资源准备完成”转换成“文件已发送 / 下载完成”。

### 3.3 唯一 Intent 与五种 Operation

首期只有一个业务 Intent：file_transfer。三种用户交互不再建模为三个 Intent 家族；它们统一进入同一个 Intent Understanding Skill，由 operation 区分五种明确操作。

| intent | operation | 用户表达 | 业务处理边界 |
|---|---|---|---|
| file_transfer | start | 我要给小王传一个文件 | File Transfer Business Skill 通过 READ Tool 将“小王”解析为真实用户；不启动网站上传 |
| file_transfer | accept | 我接受这次文件传输 | Skill 查询当前操作人可见的待处理传输请求；网站仍是接受状态和普通传输的权威管理方 |
| file_transfer | reject | 我拒绝这次文件传输 | Skill 识别目标请求并返回结果；网站负责拒绝状态及网站内后续流程 |
| file_transfer | accelerate_accept | 我同意加速这次文件传输 | Skill 通过 READ Tool 核实请求、接收方身份和已接受状态；通过后才委派 SR-036 |
| file_transfer | accelerate_reject | 我拒绝加速这次文件传输 | 不委派 SR-036；网站普通分块传输继续 |

规则：

1. 一个 IntentDraft / ProducedGoal 只表达一个 intent 和一个 operation，不把多个操作合并成复合 Goal。
2. intent 只在 LLM 已理解后产生；若意图不明确，IntentDraft 不包含 intent，Host 不生成 ProducedGoal。
3. start 中的收件人名称 / 别名是原始 mention，不是用户 ID、SUPI 或 IMSI。Host 只校验 mention 的结构和原文证据，不查询目录、不判断其是否存在。
4. 缺少收件人、收件人不存在或存在多个匹配项，不属于 Host 的 Intent 语义校验失败；由 File Transfer Business Skill 调用 READ Tool 后请求澄清。
5. accept、reject、accelerate_accept 和 accelerate_reject 的目标传输请求及参与者关系由业务 Skill 通过权威 Tool 查询；Host 不凭自然语言或当前会话猜测业务状态。
6. 接受文件不等于同意加速；只有 accelerate_accept 才表达加速同意。即使该操作已被理解，SR-036 仍须在执行前通过权威 READ / Observation 验证业务前置条件。
7. 发起者在网站点击“上传”是网站自己的动作；Agent 不提供独立的网站上传启动操作；网站负责文件大小计算、上传、通知、普通分块传输和加速询问。

#### 一次完整交互的说人话实例

假设 UE-A 要通过文件传输网站，把一个文件发送给 UE-B 和 UE-C：

1. **发起者准备发送：**UE-A 登录网站，选择文件并指定 UE-B、UE-C。网站在上传开始前计算文件大小和预计耗时；这属于网站已有业务，不进入 Agent 的 Intent / ProducedGoal，也不属于 SR-034 / SR-036。
2. **网站启动上传：**UE-A 点击上传，网站开始分块上传。文件字节始终不经过 Agent。
3. **上传启动后通知接收方：**网站直接向同样登录网站的 UE-B、UE-C 弹窗通知。通知先后关系由网站保证，Agent 不发送通知。
4. **接收方接受后开始普通传输：**UE-B、UE-C 分别点击接受或拒绝。对已接受的接收方，网站可以立即发送已经上传可用的数据块；不必等待整个文件上传完成。上传和接收方下载按数据块实时并行。
5. **普通传输期间询问加速：**网站在普通速度传输继续进行的同时，向接收方询问是否需要加速。接受决定与加速决定是两件独立的事。
6. **只有明确同意才准备加速网络：**UE-B 点击“我要加速”后，由该接收者通过现有 Intent ingress 提交自然语言请求。Intent Skill 将其理解为 intent=file_transfer、operation=accelerate_accept；Host 只校验 IntentDraft 的结构、原文证据和 actor 来源并生成 ProducedGoal。File Transfer Business Skill 随后通过权威 READ Tool 查询目标传输请求、当前 actor 的参与者关系和已接受状态；只有查询结果验证通过，Host 才允许 SR-035 委派 SR-036。
7. **后续数据块使用加速后的网络条件：**SR-036 完成网络资源准备并由权威 Observation 验证生效后，网站对后续数据块使用已生效的加速网络条件；已经传输的数据块不需要回滚。资源准备期间，普通传输不中断。
8. **拒绝或不加速：**UE-C 选择不加速，或没有作出加速同意时，不执行该接收方的加速 Mutation，网站继续普通速度传输。
9. **加速失败：**若 UE-B 的加速准备失败或状态 UNKNOWN，网站的普通分块传输继续；Agent 只报告加速未生效 / 未确定，不把文件传输报告为失败。

网站负责文件大小和预计耗时计算、上传、分块传输、网站内通知、接受 / 拒绝交互及加速询问。Agent 只处理实际送达的 Intent / 可信业务事实，并在明确加速同意后协助准备网络资源。

#### IntentDraft 与 ProducedGoal 的业务字段

| 字段 | 语义 | 权威来源 |
|---|---|---|
| intent | 固定为 file_transfer；只在模型理解后出现 | 自然语言：Intent Skill 模型输出并由 Host 校验证据；结构化事件：仅在未来存在正式可信 ingress 契约时由 Host 规范化 |
| operation | 五种操作之一；每个 Goal 只有一个 | 自然语言：Intent Skill 模型输出并由 Host 校验证据 |
| actor_ref | 当前请求操作人逻辑引用 current_requesting_ue | Host-owned Context；实际 SUPI 不进入模型或 Goal |
| entities | 用户说出的收件人名称 / 别名等原始 mention | 用户原文；Host 验证证据后标记 UNRESOLVED |
| business_parameters | 用户明确提供且在操作 allowlist 中的参数 | 用户原文或已登记的可信 Gateway Context |
| semantic_constraints | 用户明确表达的限制、优先级和时间要求 | 用户原文及 byte-span 证据 |

例如“我要给小王传一个文件”，Intent Skill 可以返回 intent=file_transfer、operation=start 和 recipient mention=小王。Host 不会把“小王”变成真实用户 ID；它只把这个 mention 作为未解析输入交给 File Transfer Business Skill。

### 3.4 三种对象，各自只做一件事

| 对象 | 谁产生 | 用途 | 能否交给业务子 Skill |
|---|---|---|---|
| IntentDraft | Intent Skill 的模型输出 | 未经信任的理解草稿；包含识别出的 Intent / Operation、实体 mention、参数、约束和原文位置 | 不能，只在 Host 内部校验 |
| ProducedGoal | Host 校验草稿后生成 | 唯一、规范、带来源信息的业务目标；实体 mention 可保持 UNRESOLVED | 可以，SR-035 只消费这个对象 |
| IntentInterpretationResult | Host 生成 | 告诉上层成功、需澄清、不支持、拒绝或技术失败 | 不是 Goal，不交给业务 Skill |

执行顺序：

1. Host 从 SR-033 交接的原始 Artifact 读取字节，严格 UTF-8 解码；保留原始字节，不做 Unicode 归一化或静默替换。
2. F02 根据可信 Event type 的 when 确定性选择普通 Intent Understanding Skill；此时业务 intent 尚不存在，不得用 input.intent 选择根 Skill。
3. Intent Skill 的标准 F04 Model Loop 理解文本并返回 IntentDraft。若模型未理解 Intent 或 Operation，返回 NEEDS_CONTEXT / UNSUPPORTED，不产生可供下游选择的 Goal。
4. Host 只检查 IntentDraft 的结构、原文证据、允许的 Intent / Operation、来源和字段边界；不查询用户目录、网站传输请求、接收者成员关系或接受状态。
5. 只有 intent=file_transfer 和一个明确 Operation 均通过校验，Host 才生成 ProducedGoal；所有业务实体 mention 以 UNRESOLVED 状态保留。
6. Host 将 ProducedGoal 交给同一个 F02 Resolver；Resolver 使用目标业务 Skill 的 when 确定性选择 File Transfer Business Skill。其他结果一律不进行业务 Skill 选择。

IntentDraft 是临时输入，不是另一种可以在系统间传递的 Goal；下游不得保存或重新解释 IntentDraft。若没有业务参数或语义约束，IntentDraft 可以省略对应空数组；Host 生成的 canonical ProducedGoal 必须始终包含 entities: []、business_parameters: [] 和 semantic_constraints: []。

### 3.5 原文证据与来源

用户文本中的字段必须带原文证据：

- `start_byte`：原始 UTF-8 请求字节的 0 起始位置，包含起点；
- `end_byte`：0 起始位置，不包含终点；
- `quote`：对应字节范围严格解码后的原文，必须完全一致。

Host 必须从本次原始 Artifact 重新取出字节验证范围、UTF-8 和 quote；不能只相信模型填的 quote，也不能先做 Unicode 归一化再验证。

来源分三类：

- `USER_TEXT`：用户文本来源。模型只提供证据位置和理解结果；Host 验证后才写入正式 provenance。
- `HOST_CONTEXT`：只用于 sender 逻辑引用 `current_requesting_ue`，由 Host 添加，模型不能提供或覆盖。
- `TRUSTED_GATEWAY_CONTEXT`：只有存在已登记、已授权的 Gateway 字段时才由 Host 添加，模型不能自称某个值来自 Gateway。

`support` 只表示模型认为用户是明确说出该值（`EXPLICIT`），还是需要从原文理解出来（`INFERRED`）。它不是可信证明；Host 仍要验证原文证据，并对不允许推断的字段执行更严格检查。

### 3.6 各字段规则

**Intent 与 Operation**

- 首期唯一 Intent 为 file_transfer；Operation 只能是 start、accept、reject、accelerate_accept、accelerate_reject。
- 根 Intent Skill 的 when 只依据可信入口 Event type；不得在 LLM 理解前使用 input.intent。
- 业务 Skill 的 when 可以使用 Host 生成的 input.intent 和 input.operation；Resolver 不要求实体 mention 已经解析。
- 一个 Goal 只包含一个 Operation。接受文件与同意加速是两个不同操作；网站上传启动不是 Agent 操作。
- 只有 accelerate_accept 才可能进入 SR-036；accelerate_reject、accept、reject 和 start 不触发 SR-036。

**actor / business entity mentions**

- actor_ref 是 Host 注入的 current_requesting_ue 逻辑引用，表示当前请求操作人；实际 SUPI 永远留在 Host-owned Context，不进入 Intent 模型输入，也不写进 ProducedGoal。
- entities 保留模型从用户文本提取的原始 mention，例如“小王”；Host 验证 mention 与 byte-span 证据一致后，将其 resolution 固定为 UNRESOLVED。
- Host 不调用用户目录、通讯录、网站传输查询或其他业务 Tool；不判断名称是否存在、是否唯一、当前操作人是否为请求参与者或传输是否已接受。
- File Transfer Business Skill 必须通过 Procedure 显式调用已准入 READ Tool 解析 mention 和查询权威业务状态。唯一匹配后才能继续；多个匹配、无匹配或缺少传输上下文时由 Skill 请求澄清或返回明确失败。
- Tool 返回的用户 ID / 传输状态只进入该 Skill 的受控执行上下文，不回写或修改不可变 ProducedGoal；不得由模型伪造 Tool 结果。
- 当前没有冻结任何必需业务参数。网站传输请求引用只有在存在权威来源及正式字段契约时才允许作为可信参数传递；不得从 SUPI、HTTP request ID、Scenario 名称或测试序号合成。

**business_parameters**

- 每项必须有参数名、值和来源；v1 只允许 JSON 标量（字符串、数字、布尔值），不允许 null。
- 用户参数必须有原文证据；可信 Gateway 参数由 Host 注入来源标记。
- 参数名还必须出现在该操作正式发布的参数 allowlist 中。Schema 允许参数列表，不等于授权任意参数。
- SUPI / IMSI、UE IP、PDU Session、DNN、S-NSSAI、QoS、注册状态、Provider / Callable 信息都不是业务参数，必须拒绝。

**semantic_constraints**

- 只保留用户明确表达的限制、优先级、时间要求等原话。
- applies_to 用 role + index 引用 actor_ref 或 entities：actor 的 index 固定为 0；entity 的 index 从 0 开始计算；空数组表示适用于整个 Goal。
- 不要把“尽量在 10 分钟内完成”擅自变成确定 SLA；不要把“不要影响 UE-B 正在观看的视频”擅自变成 QoS 配置。
- 约束指向哪个实体不明确时，由业务 Skill 请求澄清；Host 不做外部实体解析。

### 3.7 Host 发布 ProducedGoal 前的检查

Host 只执行可由本次请求和可信 Host Context 完成的结构、证据与来源校验，不执行外部业务查询：

1. 结构：IntentDraft 通过严格 JSON Schema；拒绝未知字段、错误类型和超出长度 / 数量限制的内容。
2. 原文：每个 evidence span 精确对应本次原始 UTF-8 字节；intent、operation、entity mention 和约束文本必须与对应原文证据一致。
3. Intent / Operation：Intent 必须是 file_transfer；Operation 必须是五种受限值之一。缺少或歧义时不生成 Goal。
4. actor 来源：Host 注入唯一 current_requesting_ue 逻辑引用；实际 SUPI 不写入模型输入或 ProducedGoal。
5. 实体 mention：保留用户原始名称 / 别名和顺序，标记 UNRESOLVED；不要求至少一个收件人，不检查目录是否存在、不做去重身份判断。
6. 参数：参数名在操作 allowlist 中，值来自明确证据或可信 Gateway 字段；没有来源就不补默认值。
7. 约束：保留原文，引用的 actor / entity 序号必须存在；冲突时不生成 Goal。
8. 权限：拒绝模型提供的 SUPI / IMSI、网络状态、Skill / Capability / Callable / Provider 身份、Artifact 引用或其他额外字段。
9. 封装：Host 生成随机、不透明的 goal_id 和唯一规范 ProducedGoal。该 ID 只用于关联，不是权限凭证。

缺少收件人、收件人名称未找到或出现多个匹配项，不是 Host 生成 Goal 的前置失败；这些情况由已选业务 Skill 使用 Tool 查询后处理。ProducedGoal 生成后不可变。用户补充信息时，应重新解释并生成新的 Goal，不得静默修改已经交给子 Skill 的旧 Goal。

### 3.8 理解结果与失败处理

Host 返回的 IntentInterpretationResult 使用以下状态：

| 状态 | 什么时候使用 | 是否有 ProducedGoal | 下一步 |
|---|---|---:|---|
| PRODUCED | Intent 和 Operation 均明确，结构 / 证据 / 来源校验通过 | 有且只有一个 | 进入 SR-035 的业务 Skill 选择 |
| NEEDS_CONTEXT | Intent 未理解、Operation 不明确、用户表达存在冲突，或约束本身无法解释 | 没有 | SR-037 返回澄清请求 |
| UNSUPPORTED | Intent / Operation 超出首期支持集合 | 没有 | SR-037 返回不支持结果 |
| REJECTED | 请求触发明确安全或策略拒绝 | 没有 | 拒绝，不委派 |
| FAILED | 模型不可用、超时、拒绝、输出非法、证据不匹配或 Host 可信上下文缺失 | 没有 | 返回技术失败，不委派、不猜测重试 |

补充规则：

- 如果模型没有理解业务 Intent，IntentDraft 不得包含 unknown 或猜测出的 Intent；Host 不生成 ProducedGoal，也不调用第二阶段 F02 Resolver。
- 如果已理解 file_transfer 但 Operation 不明确，返回 NEEDS_CONTEXT，不生成 Goal。
- 缺少收件人、收件人不存在 / 歧义、当前用户是否为传输接收方、传输是否已接受等业务事实，由 File Transfer Business Skill 使用 Tool 查询；这些不是 IntentInterpretationResult 的 Host 校验问题。
- Tool 查询失败、无匹配或多匹配属于业务 Skill 的结果，由 SR-037 映射；不得伪装成 Host 已完成身份解析。
- 无效 UTF-8、空输入和纯空白输入在调用模型前拒绝。
- 用户文本中的提示注入视为不可信数据，不能修改 Skill 指令、Host 策略、权限或委派目标。单纯出现提示注入文本不必自动拒绝一个本来合法的业务请求；越权字段或非法输出必须 fail-closed。
- 不使用模型 confidence 分数决定是否执行；信息不足就返回 NEEDS_CONTEXT。
- IntentInterpretationResult 是内部结果，不是 UE 响应格式。SR-037 负责将它映射为面向 UE 的业务响应；HTTP 2xx 不代表 Goal 成功。

### 3.9 v1 数量与长度上限（本轮建议值，待评审）

| 项目 | Schema 当前上限 | 说明 |
|---|---:|---|
| entity mention | 16 个 | 不要求 Host 解析；保持用户原始顺序 |
| business parameter | 32 项 | 实际可用项仍受 operation allowlist 限制 |
| semantic constraint | 32 项 | 只保存用户明确表达的约束 |
| 单个字段的 evidence span | 8 段 | 每段都必须回到原始请求字节 |
| 单个 entity mention | 256 个 Unicode 字符 | 保留原文；ProducedGoal 标记 UNRESOLVED |
| 单条 constraint / evidence quote | 1024 个 Unicode 字符 | 位置仍以 UTF-8 byte offset 计算 |
| 字符串参数值 | 1024 个 Unicode 字符 | 仅允许标量，不允许 null、数组或对象 |
| 单次结果 issues | 8 项 | 对外解释由 SR-037 负责 |

这些数字是首期防止输入无界增长的建议上限，不是 5GC 业务规则，也没有宣称来自现网容量数据。请在评审时确认是否合适；冻结前可以调整。JSON Schema 的 maxLength 按 Unicode 字符计数，evidence 的 start/end 则按 UTF-8 字节计数，两者不能混淆。

IntentResult 引用 ProducedGoal Schema 的稳定 URI `urn:connectionagent:produced-goal:v1`；校验 IntentResult 时，Schema Registry 必须先登记 ProducedGoal v1 Schema，不能把未解析的 $ref 当成通过。

## 4. LLM 调用与 F01 / F04 返回边界

- 意图理解仍由普通 Intent Skill 使用标准 F04 Model Loop 和部署注入的 ModelClient 完成；不增加第二个模型、第二套 Model Loop、第二个 ModelClient 或独立 Intent LLM 服务。
- 模型输出未经信任的 IntentDraft，不是 ProducedGoal，也不是可执行 Action。
- F01 当前把 `ModelProposal` 定义为 Action Proposal。不能把它直接改名为 ProducedGoal，也不能让 Runtime 把 IntentDraft 当作业务 Action 派发。
- **Skill Result 直接返回给发起对应 Skill Invocation 的 Request。**不增加独立 Skill Result 通道、第二套返回协议、额外 Event 或新的 response obligation。每个 Skill Request 的正常完成或错误都沿原调用路径返回，并保留 Request / Invocation correlation、调用方与父子关联。
- 根 Intent Understanding Skill 的 Request 由 Host 发起，其 Skill Result 的结构化内容是未经信任的 IntentDraft；Host 在该 Request 返回路径中验证 Schema、原文证据和可信 actor 来源，之后才生成 ProducedGoal 并继续第二阶段 F02。IntentDraft 不能直接返回 UE，也不能由 Skill 直接发布为 Goal。
- File Transfer Business Skill / SR-036 的 Result 返回实际调用方（Host 或父 Skill），父 Skill 可以继续执行。只有根 Run 的 Host 根据 SR-037 / F05 组装最终外部 Request 响应；内部 Result 不造成第二次外部 Delivery。
- **Skill Result 不是 Action Proposal。**普通完成不经过 F04 Action Boundary，不消耗 Runtime Action Budget，也不会自动触发 Tool/Provider/Mutation。Skill 执行期间发生的 Tool/Capability Action 仍须通过 F04。
- F01 的 SR-002 初始切片仅冻结 ModelClient.propose / ModelProposal / HostResult，不能据此宣称完整 Skill Invocation Return 已经实现。后续实施要证明现有 Host Skill Request → Result 路径能承载并校验 IntentDraft，**不新增独立结果通道**；先前为新通道设置的 P1 架构依赖撤销，真实接口适配及测试仍是验收门槛。
- ProducedGoal 作为 Host 顺序发起 File Transfer Business Skill Request 的 typed selection input；本业务 Skill 完成后如需 SR-036，由 Host 在同一 root Run 中发起**下一次**独立 Skill Request，而不是让前驱业务 Skill 的 CA-SL Procedure 嵌套调用或等待。SR-035 已冻结不新增 `host.skill.delegate` system Capability，也不将正常调用包装为 ModelProposal / Runtime Action。模型不得指定任意目标 Skill ID、候选范围或 Provider。
- 模型 Provider / 版本由部署配置，不在本 SR 固定。
- 模型不可用、超时、拒绝、输出不完整或非法时，不得静默回退到固定模板、Scenario fixture 或 deterministic stub。
- Intent Skill 模型理解调用与后续业务 Skill Planning 调用分别计数、记录因果关系；IR-010 的 F02 根 / 根业务 / 子 Skill when 选择均必须确定性唯一 true，不调用 Routing LLM。记录 Skill / Artifact identity、Model 配置引用、调用次数、关联与安全的输入输出摘要；普通日志不得记录完整用户文本、SUPI、凭据或原始 Artifact。
### 4.1 Skill Request/Result 返回示意

```text
外部 Request → Host (唯一 root Run / F05 response obligation)
Host → SkillRequest(Intent Understanding Skill)
SkillResult(IntentDraft) → Host（同一 Skill Request）
Host 校验 → ProducedGoal
Host → SkillRequest(File Transfer Business Skill)
  Business Skill 的 CA-SL 1.6.0 Procedure → READ Tool（F04 Action Boundary）
SkillResult(业务 Result / 权威 READ 来源) → Host（业务 Skill 已终结）
仅 accelerate_accept 且业务资格被授权 READ 证实：
  Host → SkillRequest(SR-036，独立后继 Invocation)
  SkillResult(加速 Outcome / Error) → Host（不恢复业务 Skill）
Host → SR-037 / F05 → 外部 Request 一次最终响应
```

Skill Result 和模型产物不是 Runtime Action；外部 UE 响应由 Host 统一构造。CA-SL 1.6.0 不存在 nested Skill Call / `operation.skill` / `return` Node 或作者级 Wait：前驱业务 Skill 不能在自身 Procedure 中等待 SR-036 再恢复。SR-035 保留的设计 P1 是**如何从已验证 Procedure 输出生成可信业务 Result projection**及 F02 内部 typed input 的正式 1.6.0 语义，不是新增结果通道。


### 4.2 ProducedGoal 不等于 CA-SL `when` 的完整 Request Schema

本 SR 的 `produced-goal-v1.schema.json` 是 Host-owned JSON Schema Draft 2020-12；它的 `$defs`、`oneOf`、`pattern` 在 ca-skills 已发布的本地 G.4 Profile 中不被允许。因此**不要求、不允许**把完整 ProducedGoal Schema 原样当作 CA-SL Skill `assurance/contract.yaml requestSchema`。

SR-035 / F02 将 F02 选择期输入限定为 Host 从已校验 Goal 产生的 `{ intent, operation }` 最小只读投影，并由业务 Skill 自己声明封闭的 G.4 requestSchema。完整 Goal ref 和执行期必需的 mention / provenance 通过正式 Host Context Schema-only Package 的最小授权 Context 投影进入 Skill Procedure，遵守 `Procedure.inputs → context.*` 显式绑定；原始 Goal 保持不可变。最小投影的 G.4 Schema 合法性不代表第二阶段 `when.input` 的**运行时来源**已通过 Publisher/Compiler 互操作验收，P1 仍按 SR-035 §2.3.1～§2.3.2 追踪。

## 5. 非目标

- Intent Skill 的根 Skill 选择、子 Skill 委派与 F02 Resolver 扩展机制细节由 SR-035 负责。
- 不生成 Procedure DAG、Node、Callable invocation、Tool arguments 或 Runtime Action。
- 不读取 / 推导当前网络事实，不直接查询 Provider 或 Owner。
- 不负责 UE 响应 Payload 序列化；由 SR-037 负责。
- 不引入第二套 Model Loop、Prompt Runtime 或通用 Agent Framework。
- 不因首期意图是大文件传输而把文件内容、Gateway 上传 / 下载纳入请求上下文。

## 6. 依赖分类

### 设计依赖

- F01 Host / Agent Core 的常规 Skill Request → Result 返回关联与 Model Loop 边界；F04 ModelClient 注入和失败语义。实现需核验 SR-002 初始 ModelProposal-only API 与完整 Invocation 返回路径的差异，不创建独立结果通道。
- F02 Catalog / Resolver 对根 Intent Skill 的选择与加载，以及 SR-035 定义的子 Skill 委派入口。
- F05 ArtifactStore 对入站原始 bytes 的读取。
- SR-033 的请求 Artifact Profile；SR-035 的 Skill Delegation contract；SR-036 的业务 Skill 输入；F10 已冻结的 UTF-8 请求 Profile。

### 实施依赖

- ca-agent-next 必须能够由 F02 将首期 UE Intent Event 绑定到一个已发布 Intent Skill，并在该 Skill 内使用标准 F04 Model Loop。
- ca-skills 必须提供符合本 SR 的 Intent Skill 作者源与正式发布包；当前 `skills/5gc-intent` 仅作为语义参考，不能在未重构前被视为符合要求的 Runtime Intent Skill。
- 实际模型凭据 / 网络配置属于部署输入，不写入 SR，不由本 SR 创建新的模型服务。
- SR-034 达到 READY 后才创建 ca-agent-next / ca-skills 实施 Issue；不以 SR-033 Plugin 模块完成作为 Host 设计评审的默认阻塞。

### 系统集成依赖

- SR-033 真实 Artifact 输入；
- SR-035 可消费 ProducedGoal；
- 真实模型配置用于 Model PASS；Stub 只用于机制测试。

## 7. 验收条件

| AC | 验收内容 |
|---|---|
| AC-034-01 | Host 从 Host-owned Artifact 严格读取并解码 UTF-8；有效文本保真；无效 UTF-8 / 空 / 空白输入在 Intent Skill / Model Loop 调用前拒绝。 |
| AC-034-02 | 根 Intent Understanding Skill 是普通 Assurance Skill，由 F02 使用可信 Event type 的 when 确定性选择；when 不读取尚未产生的 input.intent；选中后加载完整 SKILL.md，references 按需读取；随后使用标准 F04 Model Loop。 |
| AC-034-03 | 模型只返回未信任的 IntentDraft；Host 校验后构造唯一版本化 ProducedGoal。IntentDraft、ProducedGoal、IntentInterpretationResult 三者职责分明，只有 ProducedGoal 能交给 SR-035。 |
| AC-034-04 | 三份 JSON Schema 均可机器校验；一个 file_transfer Intent 和五种 Operation 可被明确表达；ProducedGoal 可携带未解析实体 mention、用户参数、语义约束和来源；下游只复用 ProducedGoal。 |
| AC-034-05 | actor 由 Host 注入逻辑引用；entity mention 原文与顺序严格保留并标记 UNRESOLVED；Host 不做目录查询、身份去重或业务状态检查；缺失 / 歧义由业务 Skill 调用 Tool 后澄清；Scenario 不得绑定或覆盖实体集合。 |
| AC-034-06 | 负例证明模型不能创造 IMSI / IP / Session / QoS / 注册状态 / 网络资源事实或 Tool / Callable 权限。 |
| AC-034-07 | Prompt injection、冲突、歧义、缺参、不支持意图、模型不可用 / 超时 / 非法输出均映射到明确 IntentResult；除 PRODUCED 外一律没有 Goal 且不得触发子 Skill。 |
| AC-034-08 | Intent Skill、F02 候选消歧和后续 Skill Planning 的模型调用次数及因果证据分别记录；不把一次调用伪装成另一个阶段。 |
| AC-034-09 | Mechanism Fake 与真实模型验收分开记录；Fake 只证明 Host / Schema / Skill 机制，不作为 Model PASS。 |
| AC-034-10 | ProducedGoal 的 actor 仅为 Host 注入的 current_requesting_ue 逻辑引用；实际 SUPI 留在 Host-owned Context、不得进入模型输入或 ProducedGoal，并仅按最小授权传给业务 Skill；recipient mention 保留原文并标记 UNRESOLVED，身份解析和业务状态查询由业务 Skill 通过已准入 READ Tool 完成；不使用静态 roster。 |
| AC-034-11 | 所有用户来源字段均携带可验证的 UTF-8 byte span；Host 验证 quote 与原始请求字节完全一致，模型不得自我声明可信 provenance。 |
| AC-034-12 | Host 只在 Intent / Operation、结构、原文证据、可信 actor 来源、参数和约束检查通过后生成不可变 ProducedGoal；不把业务实体解析或网站状态查询作为 Host 门槛；任何非 PRODUCED 结果均无 Goal、无第二阶段 F02 选择。 |
| AC-034-13 | 唯一 Intent file_transfer 下五种 Operation 均有明确允许集合；Agent 不提供独立的网站上传启动操作；接收决定与加速决定分离；网站文件流程不进入 Agent Goal。 |
| AC-034-14 | Skill Result 通过发起它的同一个 Skill Request 正常完成路径返回 Host / 父 Skill，带 Invocation correlation；根 IntentDraft 只返回 Host，并经 Host 校验后形成 Goal；Result 不创建额外 Event / response obligation，不进入 F04 Action Boundary；Tool Action 仍经过 F04。验收需证明真实返回路径和失败传播，不把 SR-002 初始切片视为完整实现。 |
| AC-034-15 | 网站先计算文件大小，再启动分块上传；上传启动后网站通知接收方；接收方接受后网站可实时传输已可用数据块，并在普通传输期间询问加速；Agent 不承担网站上传、分块传输、文件大小 / 耗时计算或通知。 |
| AC-034-16 | LLM 未理解时不产生业务 Intent / ProducedGoal；只有理解出 file_transfer 和一个明确 Operation 后才进入第二阶段 F02 选择；不得创建 unknown Intent。 |
| AC-034-17 | Host 不调用业务 Tool；缺少 recipient mention 不阻止 ProducedGoal 产生；File Transfer Business Skill 通过 Procedure 显式调用已准入 READ Tool 解析“小王”等实体 mention、查询传输请求与参与者状态；多匹配 / 无匹配 / 缺少必要 mention 时澄清，Tool 结果不得回写不可变 ProducedGoal。 |

## 8. 设计交付物

- Intent Skill 的 CA-SL 1.6.0 作者源结构、SKILL.md / Schema / Prompt 约束及发布输入；
- 三份机器可读契约 Schema 与 Golden fixtures；
- 普通 Skill Invocation Request → Result 返回路径的接口映射、关联身份、失败/取消/超时传播及测试证据；不创建新的结果通道；
- ProducedGoal、IntentDraft、IntentInterpretationResult 三份机器可读 Schema、字段字典、版本规则、显式性 / provenance 语义；
- Intent Skill 的 F02 when 根入口契约、选中后完整 SKILL.md 加载顺序与 F04 Model Loop 调用序列；
- ProducedGoal 的 Host 受控业务 Skill Request handoff、独立后继 SR-036 Skill Request 的原 Request/Result 关联与错误路径；使用 SR-035 的 Host 串行编排契约，不得将 Goal 当成 ModelProposal 或扩权授权；
- Prompt / Context 组成、数据最小化、模型输出校验与错误语义；
- 代表性自然语言输入及 Golden fixtures；五种 Operation、单 / 多 recipient mention、未解析别名、缺少 mention 但 Goal 可产生、Tool 多匹配 / 无匹配、Operation 歧义、越权字段和证据不匹配负例；
- 机制 Fake 与真实模型验收分层方案。

## 9. 实施与留痕门禁

本 SR 只追踪 Next 中央设计；设计 READY 后才分别建立 ca-agent-next Host / ProducedGoal 实施 Issue 与 ca-skills Intent Skill 作者源实施 Issue。PR / Commit / AC 证据必须记录固定 SHA、模型配置、输入输出摘要、命令、环境和结果。不得把 Schema fixture PASS 记为真实模型 PASS。

## 修订记录

| 日期 | 版本 | 作者 / 评审 | 章节 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 从 IR-010 / F10 拆出自然语言意图理解与 ProducedGoal 契约 SR | 将 LLM 语义理解与 Plugin、Resolver、Skill 执行分离 | IR-010；SR-033/035/037；PR #170 |
| 2026-11-30 | 0.2.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 明确 Intent LLM 是普通 Intent Skill 内部使用的模型能力；ProducedGoal 是 Skill 结构化结果，后续委派由 Host / F02 统一治理 | 纠正将 Intent LLM 建模为独立 Host 前置组件的划分，统一 Skill 抽象并保持 Resolver 唯一性 | Issue #174；IR-010；SR-035；PR #170 |
| 2026-11-30 | 0.3.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 冻结 ProducedGoal 首期字段组与来源语义：operation / subject_refs / business_parameters / semantic_constraints；明确 sender 仅为 Host 注入的 current_requesting_ue 逻辑引用，实际 SUPI 留在 Host-owned Context；receiver 保留用户引用 | 分离业务 Goal 与可信身份上下文，避免将 SUPI 或动态网络事实混入模型输出 | Issue #174；IR-010；SR-035/036；ca-skills 5gc-intent schemas；PR #170 |
| 2026-11-30 | 0.4.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 冻结 Intent Skill 的分层加载顺序：F02 先用 Event metadata / Skill Header / Routing Metadata 选择，选中后才加载完整 SKILL.md / ，再执行 Skill-qualified Intent Understanding | 恢复此前已确认的 Header-first Skill 加载方式，避免路由前暴露所有完整 Skill 内容 | Issue #174；F02；SR-035；F10；PR #170 |
| 2026-11-30 | 0.5.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 明确 ProducedGoal 只含逻辑 sender reference `current_requesting_ue`；实际 SUPI 留在 Host-owned Context，不进入模型输入或 ProducedGoal | 分离业务 Goal 与可信身份上下文，避免把动态身份或敏感标识交给模型 | Issue #174；F10；SR-035；F05；PR #170 |
| 2026-11-30 | 0.6.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 增加 IntentDraft / ProducedGoal / IntentInterpretationResult 三层契约、三份 JSON Schema、原文 byte-span 证据、Host 校验规则、状态语义与正反例；明确 F01/F04 终结 Skill Result 是待冻结 P1 依赖 | 让 Goal 可验证、可追踪且不能被模型伪造身份或权限；避免将 Action ModelProposal 当作业务 Goal | Issue #174；F01/F04；F02；F05；SR-035/036/037；PR #170 |
| 2026-11-30 | 0.6.1 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 修订历史中的 sender 来源表述，使其与当前契约一致：ProducedGoal 仅含 Host 注入的 current_requesting_ue 逻辑引用，实际 SUPI 留在 Host-owned Context | 避免历史版本记录与当前身份边界相互矛盾 | Issue #174；F10；F05；PR #170 |
| 2026-11-30 | 0.6.2 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 统一 IntentDraft / ProducedGoal 的 semantic constraint subject locator；补充空参数 / 约束数组归一化和必需 / 不支持参数的结果映射；同步 IntentResult Schema 与 fixtures | 避免约束引用方式不一致，并明确参数缺失与不支持的区别 | Issue #174；SR-035/036/037；PR #170 |
| 2026-11-30 | 0.7.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 将首期业务从单一 file_transfer.prepare 修订为三种 Intent 家族：我要传、我接受、我要加速；将 transfer.start 定义为发起者启动协同流程的操作；补充上传与接收方交互并行、逐接收方接受 / 加速决定和普通传输不中断规则 | 用户确认首期必须覆盖三种交互；加速不是传输前置条件，Agent 不负责通知和文件字节传输 | Issue #174；F10；SR-035/036/037；PR #170 |
| 2026-11-30 | 0.8.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 按网站实际流程撤回 Agent 的 transfer.start 操作；明确网站先算文件大小再启动上传，上传启动后弹窗通知接收方，接受后普通分块传输与加速询问并行；仅加速同意触发 SR-036 | 用户澄清网站是文件业务入口和协调者，Agent 不负责上传、通知、耗时计算或普通传输 | Issue #174；F10；SR-035/036/037；PR #170 |
| 2026-11-30 | 0.8.1 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 明确接收者通过现有 Intent ingress 提交加速 Intent；网站负责询问，不由网站直接代替 UE 调用 Agent | 区分网站 UI 询问与 UE 自己提交业务 Intent 的责任 | Issue #174；SR-035/036/037；F10；PR #170 |
| 2026-11-30 | 0.8.2 | GPT-6.2（ChatGPT） | §1、§3、§7、Schema / fixtures、修订记录 | 将三种 Intent 家族收敛为唯一 intent=file_transfer + 五种 operation；根 Intent Skill 由可信 Event type 的 when 选择；Host 只校验结构 / 证据 / 来源，保留未解析实体 mention；业务 Skill 通过 READ Tool 解析“小王”等外部实体 | 修正 Host 被要求查询外部业务事实的责任越界，避免把实体解析、参与者关系和网站状态错误塞入 ProducedGoal 发布门槛 | IR-010；F02；F10；SR-035/036/037；Issue #168/#174；PR #170 |
| 2026-11-30 | 0.8.3 | GPT-6.2（ChatGPT） | §3 完整交互示例、修订记录 | 修正时序示例中 Host 直接校验请求引用和接收方身份的错误；改为业务 Skill 通过权威 READ Tool 查询请求、参与者关系和接受状态 | 保证人类可读示例与 Host / Skill 的真实职责边界一致 | IR-010；F02；F10；SR-035/036；PR #170 |
| 2026-11-30 | 0.8.4 | GPT-6.2（ChatGPT） | AC-034-02、AC-034-17、修订记录 | 清理根 Skill 加载验收条件，并明确缺少 recipient mention 不阻止 ProducedGoal 产生；后续由业务 Skill 通过 READ Tool 澄清 | 让验收条件完整覆盖“意图已理解但业务实体尚未解析”的场景 | IR-010；F02；F10；SR-035；PR #170 |
| 2026-11-30 | 0.8.5 | GPT-6.2（ChatGPT） | §4、§6、AC-034-14、交付物 | 按用户裁定将 Skill Result 定义为原 Skill Request 的直接完成返回，不增设结果通道；IntentDraft 返回 Host 校验，外部 Request 仍由 Host 统一履约；移除新增通道 P1，保留实际 Request/Result 接入验收 | 简化调用模型、避免把返回值伪装为 Action 或第二次外部响应 | IR-010；F01/F04/F10；SR-035/037；PR #170 |
| 2026-11-30 | 0.8.6 | GPT-6.2（ChatGPT） | §4、交付物、修订记录 | 将 ProducedGoal handoff 明确为 Host 控制面的普通 Child Skill Request，移除 host.skill.delegate 候选方案；Result 返回同一 Request | 防止将正常 Skill-to-Skill 调用错误转成系统 Action / ModelProposal | IR-010；F01/F04/F10；SR-035；PR #170 |
| 2026-11-30 | 0.8.7 | GPT-6.2（ChatGPT） | Request/Result、when 与模型动作边界 | 清理新普通 Skill Request/Result 方案与旧 ModelProposal-only / 多候选 LLM 路由的规范冲突，固定 IR-010 唯一确定性 when | 保证 Skill 正常完成不是 Action，候选多 true 不会被模型猜选 | IR-010；F01/F02/F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.8.8 | GPT-6.2（ChatGPT） | §4、交付物、修订记录 | 与 SR-035 Host 顺序编排对齐：Intent → Business → 可选 SR-036 各自正常 Request/Result 返回 Host，业务 Skill 完成后才发起加速后继；不使用 CA-SL 不支持的 nested call/return/wait | 避免普通 Result 直接返回的原则与已发布 1.6.0 Procedure 语法矛盾 | IR-010；F01/F02/F10；SR-035/036/037；PR #170 |
| 2026-11-30 | 0.8.9 | GPT-6.2（ChatGPT） | §4.2、修订记录 | 将 Host JSON Schema Draft 2020-12 的 ProducedGoal 与 CA-SL 1.6.0 G.4 请求 Schema 区分；F02 只消费 Host 导出的 intent / operation 最小选择投影，业务参数通过 Host Context | 防止把包含 $defs / oneOf / pattern 的完整 Goal 当成已发布 Skill requestSchema；保留内部值来源 P1 | IR-010；F01/F02；SR-030/035；PR #170 |
| 2026-12-01 | 0.9.0 | DeepSeek Harness（lead） | 文档头、§1～§7、修订记录 | 按已确认决策统一 Operation 为 start / accept / reject / accelerate_accept / accelerate_reject；移除 send / acceleration_accept 旧名；修订表统一为 7 列 | 关闭独立复评 P1-01，避免消费者猜测别名 | IR-010；F10；SR-035/037；Review #6128570142；PR #170 |
