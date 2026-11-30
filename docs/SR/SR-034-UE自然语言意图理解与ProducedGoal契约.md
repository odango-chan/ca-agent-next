# SR-034：UE 自然语言意图理解与 ProducedGoal 契约

> 文档类型：软件需求（SR）  
> SR 版本：0.8.1  
> 状态：DRAFT（待专项设计与独立评审；未授权实施）  
> 上游需求：[IR-010](../IR/IR%20总登记册.md#ir-010)  
> 功能归属：F10.02 自然语言意图理解与 ProducedGoal  
> 设计中心：odango-chan/ca-agent-next  
> 目标实施仓：ca-agent-next（Host / F02 / ProducedGoal handoff）与 ca-skills（Intent Skill 作者源）  
> 设计依据：[F10 UE 意图交互与处理设计说明书](../设计说明书/F10-UE意图交互/UE意图交互与处理设计说明书.md) §3、§5、§7；F01 Agent Core / Host、F02 Skill Catalog / Resolver、F04 Model Loop / Runtime、F05 Artifact  
> 关联 SR：SR-033（请求 Artifact）、SR-035（Skill Delegation / F02 子 Skill 选择）、SR-036（业务 Skill）、SR-037（结果响应）  
> 修订日期：2026-11-30  
> 全局评审范围：继承根目录 Agent.md 的 review_scope。  
> 本文局部非目标：F02 根 / 子 Skill 选择与委派机制细节（SR-035）、业务 Skill 的 Procedure / Callable 选择、Runtime 网络执行和通用多模态理解。

## 1. 目标

将 SR-033 交接的首期 UTF-8 自然语言请求严格解码，并交给一个普通、受 F02 管理的 Intent Understanding Skill。该 Skill 使用既有 F04 Model Loop / ModelClient 配置理解用户意图，产生未经信任的 IntentDraft；Host 完成结构、原文证据和语义校验后，才生成唯一的 ProducedGoal，作为后续 Skill Delegation 和 SR-036 领域处理的业务意图输入。

Intent LLM 不是 Host 中独立于 Skill 的前置组件；它是 Intent Skill 内部使用的模型能力。Intent Skill 与其他 Skill 一样由 F02 Catalog / Resolver 选择、加载和绑定，并遵守相同的 Skill Package、Model Loop、Context 与 Runtime 边界。根 Intent Skill 的首轮选择只使用规范化 Event metadata 与已发布 Skill Header / Routing Metadata；选中后才加载该 Skill 的完整 `SKILL.md` 和 preload，再进入 Skill-qualified Intent Understanding。不得在 Header 路由前把所有完整 Skill 内容注入模型。

本 SR 负责 Intent Skill 的业务语义契约、ProducedGoal 输出契约及 Host 对该输出的校验。Intent Skill 可请求 Host 将 ProducedGoal 委派给另一个 Skill；委派请求、子 Skill 选择和父子 Invocation 生命周期由 SR-035 设计。Intent Skill 不直接加载 Skill 文件、不自行选择未准入 Skill，也不直接决定 Callable 或网络状态。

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

### 3.3 首期三种 Intent 家族与操作

首期保留三种业务 Intent 家族。它们由同一个普通 Intent Skill 理解，不是三个独立 LLM，也不是三个必须串行执行的 Agent 阶段。**网站负责文件业务流程；Agent 不负责启动上传或普通文件传输。**

| Intent 家族 | 用户通常怎么说 | 业务操作 | 谁发起 | Agent / 网站边界 |
|---|---|---|---|---|
| **我要传（FILE_TRANSFER）** | “我要把文件发给 UE-B 和 UE-C” | `file_transfer.request` | 发起者 | 表达发送意图；网站负责选文件、计算大小、启动分块上传和后续网站流程。不存在 Agent 的 `transfer.start` 操作 |
| **我接受（RECIPIENT_ACCEPTANCE）** | “我接受这次传输”或“我不接受” | `recipient.accept`、`recipient.decline` | 接收者 | 接收者在网站弹窗中作出决定；网站记录决定并控制普通传输。若该决定也作为 Intent 送入 Agent，只用于理解 / 关联业务状态，不触发 SR-036 |
| **我要加速（ACCELERATION_DECISION）** | “我要加速”或“我不需要加速” | `recipient.acceleration.accept`、`recipient.acceleration.decline` | 接收者 | 网站在普通传输进行时询问加速；明确同意后才把加速 Intent 交给 Agent，并允许触发 SR-036 |

**撤回此前的 `transfer.start` 设计：**发起者在网站启动上传是网站自己的操作，不是 Agent Intent 操作，也不是 ProducedGoal 的操作。Agent 不负责启动上传、通知接收者或启动普通文件传输。

#### 一次完整交互的说人话实例

假设 UE-A 要通过文件传输网站，把一个文件发送给 UE-B 和 UE-C：

1. **发起者准备发送：**UE-A 登录网站，选择文件并指定 UE-B、UE-C。网站在上传开始前计算文件大小和预计耗时；这属于网站已有业务，不进入 Agent 的 Intent / ProducedGoal，也不属于 SR-034 / SR-036。
2. **网站启动上传：**UE-A 点击上传，网站开始分块上传。文件字节始终不经过 Agent。
3. **上传启动后通知接收方：**网站直接向同样登录网站的 UE-B、UE-C 弹窗通知。通知先后关系由网站保证，Agent 不发送通知。
4. **接收方接受后开始普通传输：**UE-B、UE-C 分别点击接受或拒绝。对已接受的接收方，网站可以立即发送已经上传可用的数据块；不必等待整个文件上传完成。上传和接收方下载按数据块实时并行。
5. **普通传输期间询问加速：**网站在普通速度传输继续进行的同时，向接收方询问是否需要加速。接受决定与加速决定是两件独立的事。
6. **只有明确同意才准备加速网络：**UE-B 点击“我要加速”后，由该接收者通过现有 Intent ingress 提交与当前网站传输请求关联的加速 Intent。Host 校验请求引用、当前接收方身份和明确同意后，才允许 SR-035 委派 SR-036。
7. **后续数据块使用加速后的网络条件：**SR-036 完成网络资源准备并由权威 Observation 验证生效后，网站对后续数据块使用已生效的加速网络条件；已经传输的数据块不需要回滚。资源准备期间，普通传输不中断。
8. **拒绝或不加速：**UE-C 选择不加速，或没有作出加速同意时，不执行该接收方的加速 Mutation，网站继续普通速度传输。
9. **加速失败：**若 UE-B 的加速准备失败或状态 UNKNOWN，网站的普通分块传输继续；Agent 只报告加速未生效 / 未确定，不把文件传输报告为失败。

网站负责文件大小和预计耗时计算、上传、分块传输、网站内通知、接受 / 拒绝交互及加速询问。Agent 只处理实际送达的 Intent / 可信业务事实，并在明确加速同意后协助准备网络资源。

#### 三种 Intent 的业务字段（人类可读草案）

| 字段 | “我要传” | “我接受” | “我要加速” |
|---|---|---|---|
| 当前操作人 | Host 可信上下文中的当前 UE（发起者） | Host 可信上下文中的当前 UE（接收者） | Host 可信上下文中的当前 UE（接收者） |
| 传输请求引用 | 若网站将该请求交给 Agent，使用网站产生的权威引用 | 必须引用网站中的既有请求 | 必须引用网站中的既有请求 |
| 接收方 | 网站请求中指定，保留原始顺序 | 当前接收者必须属于该请求的接收方 | 当前接收者必须属于该请求的接收方 |
| 文件信息 | 文件内容、大小和上传状态留在网站；不进入 Agent Goal | 只引用该请求，不携带文件字节或网站计算结果 | 只引用该请求，不携带文件字节或网站计算结果 |
| 决定 | `REQUEST` | `ACCEPT` / `DECLINE` | `ACCEPT_ACCELERATION` / `DECLINE_ACCELERATION` |

当前 `ProducedGoal v1` / `IntentDraft v1` / fixtures 仍是此前单一 `file_transfer.prepare` 设计的机器可读草案，**尚不能完整表达以上三种 Intent 家族、接收方作为当前操作人和网站传输请求引用**。它们不作为本轮三种 Intent 的最终契约或实施依据。先由用户评审本节的业务实例和边界，再据此修订机器 Schema 与 fixtures；不得反过来让旧 Schema 限制首期业务范围。

### 3.4 三种对象，各自只做一件事

| 对象 | 谁产生 | 用途 | 能否交给业务子 Skill |
|---|---|---|---|
| `IntentDraft` | Intent Skill 的模型输出 | 未经信任的理解草稿，包含操作、receiver、参数、约束和原文位置 | **不能**，只在 Host 内部校验 |
| `ProducedGoal` | Host 校验草稿后生成 | 唯一、规范、带来源信息的业务目标 | **可以**，SR-035 只消费这个对象 |
| `IntentInterpretationResult` | Host 生成 | 告诉上层成功、需澄清、不支持、拒绝或技术失败 | 不是 Goal，不交给业务 Skill |

执行顺序：

1. Host 从 SR-033 交接的原始 Artifact 读取字节，严格 UTF-8 解码；保留原始字节，不做 Unicode 归一化或静默替换。
2. F02 已选中 Intent Skill 后，才把用户文本交给该 Skill 的标准 F04 Model Loop。
3. 模型只返回符合 IntentDraft Schema 的草稿。草稿不能包含 sender SUPI、Skill ID、Capability ID、Callable ID、Provider 信息或网络状态。
4. Host 检查草稿结构、原文证据、操作范围、接收方完整性、参数来源和约束引用。
5. 只有全部检查通过，Host 才生成 ProducedGoal：注入 sender 逻辑引用、补上 Host 可信来源、生成 `goal_id`。
6. 只有 Host 返回 `PRODUCED`，才允许 SR-035 选择子 Skill。其他结果一律不委派。

IntentDraft 是临时输入，不是另一种可以在系统间传递的 Goal；下游不得保存或重新解释 IntentDraft。若没有业务参数或语义约束，IntentDraft 可以省略对应空数组；Host 生成的 canonical ProducedGoal 必须始终包含 `business_parameters: []` 和 `semantic_constraints: []`。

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

**操作**

- 首期 Intent 家族为 §3.3 定义的三种；业务操作为 `file_transfer.request`、`recipient.accept` / `recipient.decline`、`recipient.acceleration.accept` / `recipient.acceleration.decline`。
- 不存在 Agent 的 `transfer.start` 操作；发起者启动网站上传、网站通知接收方、网站启动普通分块传输均属于网站职责。
- 接收决定与加速决定是两个独立业务决定；接受传输不等于同意加速。
- 网站负责文件大小 / 预计耗时计算、上传、分块传输、弹窗通知和加速询问；Agent 不执行这些动作。
- Agent 只处理实际送达的 Intent / 可信业务事实；只有明确有效的加速同意才允许触发 SR-036。
- 不得由模型生成网站传输请求引用、文件大小、上传状态、网络速率或网络参数；需要关联时，引用必须来自网站 / Host 的可信上下文。

**sender / receiver**

- `subject_refs` 第一项必须是 sender：`current_requesting_ue`，只表示“当前通过这个 AMF 请求进来的 UE”。
- 实际 SUPI 永远留在 Host-owned Context，不进入 Intent 模型输入，也不写进 ProducedGoal。
- receiver 必须来自用户文本；保留原始名称或别名，不提前转成 SUPI / IMSI，不用 Scenario roster 或历史记录替换。
- receiver 数量和顺序必须保持用户表达的完整集合。不得自动去重、删掉暂时不可用的 UE 或重新排序。重复引用无法确定是否代表同一个接收方时，返回 `NEEDS_CONTEXT`。
- 用户明确指定另一个 sender 且与当前请求身份不一致时，返回 `NEEDS_CONTEXT`，不能覆盖 Host 的 sender。
- receiver 身份解析留给被选中的业务 Skill，通过已准入的只读身份能力完成。

**business_parameters**

- 每项必须有参数名、值和来源；v1 只允许 JSON 标量（字符串、数字、布尔值），不允许 `null`。
- 用户参数必须有原文证据；可信 Gateway 参数由 Host 注入来源标记。
- 参数名还必须出现在该操作正式发布的参数 allowlist 中。Schema 允许参数列表，不等于授权任意参数。
- 当前没有冻结任何必需业务参数。特别是 `transfer_id`：只有 SR-036 证明确实需要，且能指出可信来源和生命周期，才允许进入 allowlist；不得从 SUPI、HTTP request ID、Scenario 名称或测试序号合成。
- SUPI / IMSI、UE IP、PDU Session、DNN、S-NSSAI、QoS、注册状态、Provider / Callable 信息都不是业务参数，必须拒绝。

**semantic_constraints**

- 只保留用户明确表达的限制、优先级、时间要求等原话。
- `applies_to` 用 `role + index` 引用 `subject_refs`：sender 的 index 固定为 0；receiver 的 index 从 0 开始计算；空数组表示适用于整个 Goal。IntentDraft 和 ProducedGoal 使用相同的引用方式。
- 不要把“尽量在 10 分钟内完成”擅自变成确定 SLA；不要把“不要影响 UE-B 正在观看的视频”擅自变成 QoS 配置。
- 约束指向哪个 receiver 不明确时，返回 `NEEDS_CONTEXT`。

### 3.7 Host 发布 ProducedGoal 前的检查

Host 必须按顺序检查，任一步失败都不能把 Goal 交给 SR-035：

1. **结构**：IntentDraft 通过严格 JSON Schema；拒绝未知字段、错误类型和超出长度 / 数量限制的内容。
2. **原文**：每个 evidence span 精确对应本次原始 UTF-8 字节；receiver 的 `reference` 与原文证据一致，约束文本与原文一致。
3. **操作**：Intent 家族与操作属于 §3.3 的受限集合；校验当前操作人与传输请求参与者的关系；加速同意必须来自该请求的合法接收方。网站上传启动不是 Agent 操作。
4. **主体**：Host 注入唯一 sender；至少有一个 receiver；receiver 顺序与原文出现顺序一致；重复或歧义不自动修复。
5. **参数**：参数名在操作 allowlist 中，值来自明确证据或可信 Gateway 字段；没有来源就不补默认值。
6. **约束**：保留原文，引用的 receiver 序号必须存在；冲突或适用对象不明时不生成 Goal。
7. **权限**：拒绝模型提供的 SUPI / IMSI、网络状态、Skill / Capability / Callable / Provider 身份、Artifact 引用或其他额外字段。
8. **封装**：Host 生成随机、不透明的 `goal_id` 和唯一规范 ProducedGoal。该 ID 只用于关联，不是权限凭证。

ProducedGoal 生成后不可变。用户补充信息时，应重新解释并生成新的 Goal，不得静默修改已经交给子 Skill 的旧 Goal。

### 3.8 理解结果与失败处理

Host 返回的 IntentInterpretationResult 使用以下状态：

| 状态 | 什么时候使用 | 是否有 ProducedGoal | 下一步 |
|---|---|---:|---|
| `PRODUCED` | 草稿通过全部检查 | 有且只有一个 | 允许进入 SR-035 |
| `NEEDS_CONTEXT` | 缺 receiver、receiver 歧义、sender 冲突、必需参数缺失、参数值不明确或约束冲突 | 没有 | SR-037 返回澄清请求 |
| `UNSUPPORTED` | 请求超出首期范围、操作不在 allowlist，或参数名不在该操作的参数 allowlist | 没有 | SR-037 返回不支持结果 |
| `REJECTED` | 请求触发明确安全或策略拒绝 | 没有 | 拒绝，不委派 |
| `FAILED` | 模型不可用、超时、拒绝、输出非法、证据不匹配或 Host 可信上下文缺失 | 没有 | 返回技术失败，不委派、不猜测重试 |

补充规则：

- 无效 UTF-8、空输入和纯空白输入在调用模型前拒绝。
- 必需参数缺失或值含糊时返回 `NEEDS_CONTEXT`；参数名未获操作 allowlist 授权时返回 `UNSUPPORTED`；模型输出无证据支持的值时返回 `FAILED`。
- 模型超时、不可用、拒绝、输出不是合法 IntentDraft、证据不匹配或 Host 无法取得可信 sender 上下文，均不能生成 Goal。
- 用户文本中的提示注入视为不可信数据，不能修改 Skill 指令、Host 策略、权限或委派目标。单纯出现提示注入文本不必自动拒绝一个本来合法的业务请求；越权字段或非法输出必须 fail-closed。
- 不使用模型 confidence 分数决定是否执行；信息不足就返回 `NEEDS_CONTEXT`。
- IntentInterpretationResult 是内部结果，不是 UE 响应格式。SR-037 负责将它映射为面向 UE 的业务响应；HTTP 2xx 不代表 Goal 成功。

### 3.9 v1 数量与长度上限（本轮建议值，待评审）

| 项目 | Schema 当前上限 | 说明 |
|---|---:|---|
| receiver | 16 个 | sender 不计入 receiver 数量 |
| business parameter | 32 项 | 实际可用项仍受 operation allowlist 限制 |
| semantic constraint | 32 项 | 只保存用户明确表达的约束 |
| 单个字段的 evidence span | 8 段 | 每段都必须回到原始请求字节 |
| receiver 原始引用 | 256 个 Unicode 字符 | 保留原文，不做身份归一化 |
| 单条 constraint / evidence quote | 1024 个 Unicode 字符 | 位置仍以 UTF-8 byte offset 计算 |
| 字符串参数值 | 1024 个 Unicode 字符 | 仅允许标量，不允许 null、数组或对象 |
| 单次结果 issues | 8 项 | 对外解释由 SR-037 负责 |

这些数字是首期防止输入无界增长的建议上限，不是 5GC 业务规则，也没有宣称来自现网容量数据。请在评审时确认是否合适；冻结前可以调整。JSON Schema 的 maxLength 按 Unicode 字符计数，evidence 的 start/end 则按 UTF-8 字节计数，两者不能混淆。

IntentResult 引用 ProducedGoal Schema 的稳定 URI `urn:connectionagent:produced-goal:v1`；校验 IntentResult 时，Schema Registry 必须先登记 ProducedGoal v1 Schema，不能把未解析的 $ref 当成通过。

## 4. LLM 调用与 F01 / F04 返回边界

- 意图理解仍由普通 Intent Skill 使用标准 F04 Model Loop 和部署注入的 ModelClient 完成；不增加第二个模型、第二套 Model Loop、第二个 ModelClient 或独立 Intent LLM 服务。
- 模型输出未经信任的 IntentDraft，不是 ProducedGoal，也不是可执行 Action。
- F01 当前把 `ModelProposal` 定义为 Action Proposal。不能把它直接改名为 ProducedGoal，也不能让 Runtime 把 IntentDraft 当作业务 Action 派发。
- **建议补齐一个 Skill 结束结果通道：**标准 Model Loop 除现有 Action Proposal 外，还能返回一种有类型的终结 Skill Result；Intent Skill 用它返回 IntentDraft。Host 收到后校验并构造 ProducedGoal。Action Proposal 仍走 F04 Action Boundary；Skill Result 不触发 Runtime Action、Tool、Provider 或网络副作用。
- Skill Result 的公共类型、ModelClient 表达方式、Host 接收位置和错误语义尚未在 F01 / F04 冻结，是本 SR 的 **P1 设计依赖**。若 F01 / F04 已有等价正式契约，应复用，不得重复造一套。
- ProducedGoal 交给 F02 子 Skill 的请求载体由 SR-035 冻结。候选 `host.skill.delegate` 尚未冻结；它不是业务 Callable，也不能让模型指定任意目标 Skill ID。
- 模型 Provider / 版本由部署配置，不在本 SR 固定。
- 模型不可用、超时、拒绝、输出不完整或非法时，不得静默回退到固定模板、Scenario fixture 或 deterministic stub。
- Intent Skill 模型调用、F02 多候选消歧调用和后续业务 Skill Planning 调用分别计数、记录因果关系。记录 Skill / Artifact identity、Model 配置引用、调用次数、任务关联和安全的输入输出摘要；普通日志不得记录完整用户文本、SUPI、凭据或原始 Artifact。
## 5. 非目标

- Intent Skill 的根 Skill 选择、子 Skill 委派与 F02 Resolver 扩展机制细节由 SR-035 负责。
- 不生成 Procedure DAG、Node、Callable invocation、Tool arguments 或 Runtime Action。
- 不读取 / 推导当前网络事实，不直接查询 Provider 或 Owner。
- 不负责 UE 响应 Payload 序列化；由 SR-037 负责。
- 不引入第二套 Model Loop、Prompt Runtime 或通用 Agent Framework。
- 不因首期意图是大文件传输而把文件内容、Gateway 上传 / 下载纳入请求上下文。

## 6. 依赖分类

### 设计依赖

- F01 Host / Agent Core 的 Skill Invocation 与 Model Loop 边界；F04 Model Loop / ModelClient 注入与错误语义；需补齐不触发 Action Boundary 的终结 Skill Result 通道，或确认已有等价正式契约。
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
| AC-034-02 | F02 使用规范化 Event metadata 与已发布 Skill Header / Routing Metadata 选择普通 Intent Skill；选中后加载完整 `SKILL.md` / preload，再使用标准 F04 Model Loop / 已注入 ModelClient；不存在独立于 Skill 的 Intent LLM 阶段。 |
| AC-034-03 | 模型只返回未信任的 IntentDraft；Host 校验后构造唯一版本化 ProducedGoal。IntentDraft、ProducedGoal、IntentInterpretationResult 三者职责分明，只有 ProducedGoal 能交给 SR-035。 |
| AC-034-04 | 三份 JSON Schema 均可机器校验；ProducedGoal 可表达操作、主体引用、用户参数、语义约束、显式性与来源；下游只复用 ProducedGoal，不重复造 Goal DTO。 |
| AC-034-05 | sender 由 Host 注入逻辑引用；receiver 数量、原始引用和顺序严格保留；缺失、歧义、重复和 sender 冲突均有明确结果；Scenario 不得绑定或覆盖 receiver 集合。 |
| AC-034-06 | 负例证明模型不能创造 IMSI / IP / Session / QoS / 注册状态 / 网络资源事实或 Tool / Callable 权限。 |
| AC-034-07 | Prompt injection、冲突、歧义、缺参、不支持意图、模型不可用 / 超时 / 非法输出均映射到明确 IntentResult；除 PRODUCED 外一律没有 Goal 且不得触发子 Skill。 |
| AC-034-08 | Intent Skill、F02 候选消歧和后续 Skill Planning 的模型调用次数及因果证据分别记录；不把一次调用伪装成另一个阶段。 |
| AC-034-09 | Mechanism Fake 与真实模型验收分开记录；Fake 只证明 Host / Schema / Skill 机制，不作为 Model PASS。 |
| AC-034-10 | ProducedGoal 的 sender 仅为 Host 注入的 `current_requesting_ue` 逻辑引用；实际 SUPI 留在 Host-owned Context、不得进入模型输入或 ProducedGoal，并仅按最小授权传给业务 Skill；receiver 只保留用户原始引用，后续身份解析由业务 Skill 通过授权 READ 完成；不使用静态 roster。 |
| AC-034-11 | 所有用户来源字段均携带可验证的 UTF-8 byte span；Host 验证 quote 与原始请求字节完全一致，模型不得自我声明可信 provenance。 |
| AC-034-12 | Host 只在所有结构、证据、操作、主体、参数和约束检查通过后生成不可变 ProducedGoal；任何非 PRODUCED 结果均无 Goal、无子 Skill 委派。 |
| AC-034-13 | 三种 Intent 家族及其操作均有明确允许集合；不存在 Agent `transfer.start`；接收决定与加速决定分离；网站文件流程不进入 Agent Goal。 |
| AC-034-14 | F01 / F04 明确终结 Skill Result 与 Action ModelProposal 的分离及 Host 校验入口；若该公共边界尚未冻结，SR-034 不得 READY。 |
| AC-034-15 | 网站先计算文件大小，再启动分块上传；上传启动后网站通知接收方；接收方接受后网站可实时传输已可用数据块，并在普通传输期间询问加速；Agent 不承担网站上传、分块传输、文件大小 / 耗时计算或通知。 |

## 8. 设计交付物

- Intent Skill 的 CA-SL 1.6.0 作者源结构、SKILL.md / Schema / Prompt 约束及发布输入；
- 三份机器可读契约 Schema 与 Golden fixtures；
- F01 / F04 终结 Skill Result 通道的正式接口决策或复用现有契约的证据；
- ProducedGoal、IntentDraft、IntentInterpretationResult 三份机器可读 Schema、字段字典、版本规则、显式性 / provenance 语义；
- Intent Skill 的 F02 Header / Routing Metadata 选择契约、选中后完整 `SKILL.md` / preload 加载顺序与 F04 Model Loop 调用序列；
- ProducedGoal 的精确 handoff contract：如何作为 Host-governed Delegation 请求的数据载荷传递；与 SR-035 对齐，不得把 ProducedGoal 直接等同于 ModelProposal；
- Prompt / Context 组成、数据最小化、模型输出校验与错误语义；
- 代表性自然语言输入及 Golden fixtures；单 / 多接收方、顺序、时间约束、别名、歧义、缺参、sender 冲突、越权字段和证据不匹配负例；
- 机制 Fake 与真实模型验收分层方案。

## 9. 实施与留痕门禁

本 SR 只追踪 Next 中央设计；设计 READY 后才分别建立 ca-agent-next Host / ProducedGoal 实施 Issue 与 ca-skills Intent Skill 作者源实施 Issue。PR / Commit / AC 证据必须记录固定 SHA、模型配置、输入输出摘要、命令、环境和结果。不得把 Schema fixture PASS 记为真实模型 PASS。

## 修订记录

| 日期 | 版本 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 从 IR-010 / F10 拆出自然语言意图理解与 ProducedGoal 契约 SR | 将 LLM 语义理解与 Plugin、Resolver、Skill 执行分离 | IR-010；SR-033/035/037；PR #170 |
| 2026-11-30 | 0.2.0 | 明确 Intent LLM 是普通 Intent Skill 内部使用的模型能力；ProducedGoal 是 Skill 结构化结果，后续委派由 Host / F02 统一治理 | 纠正将 Intent LLM 建模为独立 Host 前置组件的划分，统一 Skill 抽象并保持 Resolver 唯一性 | Issue #174；IR-010；SR-035；PR #170 |
| 2026-11-30 | 0.3.0 | 冻结 ProducedGoal 首期字段组与来源语义：operation / subject_refs / business_parameters / semantic_constraints；明确 sender 仅为 Host 注入的 current_requesting_ue 逻辑引用，实际 SUPI 留在 Host-owned Context；receiver 保留用户引用 | 分离业务 Goal 与可信身份上下文，避免将 SUPI 或动态网络事实混入模型输出 | Issue #174；IR-010；SR-035/036；ca-skills 5gc-intent schemas；PR #170 |
| 2026-11-30 | 0.4.0 | 冻结 Intent Skill 的分层加载顺序：F02 先用 Event metadata / Skill Header / Routing Metadata 选择，选中后才加载完整 SKILL.md / preload，再执行 Skill-qualified Intent Understanding | 恢复此前已确认的 Header-first Skill 加载方式，避免路由前暴露所有完整 Skill 内容 | Issue #174；F02；SR-035；F10；PR #170 |
| 2026-11-30 | 0.5.0 | 明确 ProducedGoal 只含逻辑 sender reference `current_requesting_ue`；实际 SUPI 留在 Host-owned Context，不进入模型输入或 ProducedGoal | 分离业务 Goal 与可信身份上下文，避免把动态身份或敏感标识交给模型 | Issue #174；F10；SR-035；F05；PR #170 |
| 2026-11-30 | 0.6.0 | 增加 IntentDraft / ProducedGoal / IntentInterpretationResult 三层契约、三份 JSON Schema、原文 byte-span 证据、Host 校验规则、状态语义与正反例；明确 F01/F04 终结 Skill Result 是待冻结 P1 依赖 | 让 Goal 可验证、可追踪且不能被模型伪造身份或权限；避免将 Action ModelProposal 当作业务 Goal | Issue #174；F01/F04；F02；F05；SR-035/036/037；PR #170 |
| 2026-11-30 | 0.6.1 | 修订历史中的 sender 来源表述，使其与当前契约一致：ProducedGoal 仅含 Host 注入的 current_requesting_ue 逻辑引用，实际 SUPI 留在 Host-owned Context | 避免历史版本记录与当前身份边界相互矛盾 | Issue #174；F10；F05；PR #170 |
| 2026-11-30 | 0.6.2 | 统一 IntentDraft / ProducedGoal 的 semantic constraint subject locator；补充空参数 / 约束数组归一化和必需 / 不支持参数的结果映射；同步 IntentResult Schema 与 fixtures | 避免约束引用方式不一致，并明确参数缺失与不支持的区别 | Issue #174；SR-035/036/037；PR #170 |
| 2026-11-30 | 0.7.0 | 将首期业务从单一 file_transfer.prepare 修订为三种 Intent 家族：我要传、我接受、我要加速；将 transfer.start 定义为发起者启动协同流程的操作；补充上传与接收方交互并行、逐接收方接受 / 加速决定和普通传输不中断规则 | 用户确认首期必须覆盖三种交互；加速不是传输前置条件，Agent 不负责通知和文件字节传输 | Issue #174；F10；SR-035/036/037；PR #170 |
| 2026-11-30 | 0.8.0 | 按网站实际流程撤回 Agent 的 transfer.start 操作；明确网站先算文件大小再启动上传，上传启动后弹窗通知接收方，接受后普通分块传输与加速询问并行；仅加速同意触发 SR-036 | 用户澄清网站是文件业务入口和协调者，Agent 不负责上传、通知、耗时计算或普通传输 | Issue #174；F10；SR-035/036/037；PR #170 |
| 2026-11-30 | 0.8.1 | 明确接收者通过现有 Intent ingress 提交加速 Intent；网站负责询问，不由网站直接代替 UE 调用 Agent | 区分网站 UI 询问与 UE 自己提交业务 Intent 的责任 | Issue #174；SR-035/036/037；F10；PR #170 |
