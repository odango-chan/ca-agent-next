# SR-035：Intent Skill 委派与 5GC 业务 Skill 精确选择

> 文档类型：软件需求（SR）  
> SR 版本：0.6.0  
> 状态：DRAFT（两项接口 P1 经已发布契约复核仍为 BLOCKED_EXTERNAL_INPUT；未授权实施）  
> 上游需求：[IR-010](../IR/IR%20总登记册.md#ir-010)  
> 功能归属：F10.03 Intent Skill 委派与 5GC Skill 精确选择  
> 设计中心 / 目标实施仓：odango-chan/ca-agent-next（Host-governed Skill Delegation；复用 F02 Catalog / Resolver）  
> 设计依据：[F10 UE 意图交互与处理设计说明书](../设计说明书/F10-UE意图交互/UE意图交互与处理设计说明书.md) §3、§5、§7；F01 Agent Core / Host、F02 Skill 管理与选择  
> 关联 SR：SR-034（Intent Skill / ProducedGoal）、SR-036（可选加速网络资源准备 Skill）、SR-037（委派失败与 UE 响应）  
> 参考资料：ca-skills/skills/5gc-intent；ca-agent-demo#118（仅参考实现）  
> 修订日期：2026-12-01  
> 全局评审范围：继承根目录 Agent.md 的 review_scope。  
> 本文局部非目标：第二套 Resolver / Catalog、Skill 自行加载或执行其他 Skill、通用跨领域规划平台或 Wi-Fi 文件传输。

## 1. 目标

将 Intent Skill 返回的 IntentDraft 经 Host 结构、证据和来源校验后构造成 canonical ProducedGoal，再由同一个 F02 Resolver 使用 when 选择业务 Skill。首期只有一个业务 Intent file_transfer，由五种 Operation 区分 start、accept、reject、accelerate_accept、accelerate_reject。根 Intent Understanding Skill 通过可信入口 Event type 的 when 选择；它不依赖尚未被 LLM 理解的 input.intent。

本 SR 负责 F02 唯一 Catalog / Resolver 在根 Skill 绑定和 ProducedGoal 后的业务 Skill 选择 / 委派、typed selection input、父子 Invocation 生命周期、精确 Artifact 选择 / 加载和权限隔离。File Transfer Business Skill 通过 Procedure 调用已准入 READ Tool 解析实体 mention（例如“小王”）并查询网站传输状态；Host 不调用业务 Tool、不判断用户是否存在或是否为某传输请求参与者。SR-036 只负责接收方明确同意加速后的最小 5GC 加速网络资源准备；普通传输使用网站现有基础网络，不属于 SR-036。不创建第二套 Resolver，也不允许 Skill 自行读取其他 Skill Package 或直接启动 Runtime。

## 2.1 唯一 Intent 与 Operation 的路由边界

| intent | operation | F02 / 业务 Skill 处理 | 是否委派 SR-036 |
|---|---|---|---|
| file_transfer | start | File Transfer Business Skill 通过 READ Tool 将收件人 mention 解析为真实用户；不启动网站上传 | 否 |
| file_transfer | accept | File Transfer Business Skill 查询当前操作人可见的待处理请求；网站负责记录接受状态和普通传输 | 否 |
| file_transfer | reject | File Transfer Business Skill 查询目标请求并返回结果；网站负责拒绝状态和网站流程 | 否 |
| file_transfer | accelerate_accept | File Transfer Business Skill 使用权威 READ Tool 验证请求、参与者、已接受状态；满足条件后通过同一 F02 Resolver 委派 SR-036 | 仅验证通过后 |
| file_transfer | accelerate_reject | 明确拒绝加速，不触发网络 Mutation；网站普通分块传输继续 | 否 |

规则：

1. 全部五种交互共享同一个 intent=file_transfer；不得再建发送 / 接受 / 加速三个 Intent 家族。
2. 每个 ProducedGoal 只携带一个明确 operation；多操作不得合并成一个 Goal。
3. File Transfer Business Skill 是业务处理角色，不是第二个 Router。它通过 Procedure 调用已准入 READ Tool 解析业务实体和查询权威网站状态；精确 Tool / Owner 身份必须以已发布 Interface Package 为准，本 SR 不猜测名称。
4. 网站仍负责文件选择、文件大小计算、上传、接收方弹窗、接受 / 拒绝 UI、普通分块传输和加速询问；Agent 不提供独立的网站上传启动操作。
5. 接受文件不等于同意加速。仅 accelerate_accept 有资格进入 SR-036；accelerate_reject 不触发 SR-036。
6. Host 不查询用户目录、传输请求或业务状态；无法解析或查询时由业务 Skill 澄清 / 失败，禁止猜测身份或状态。

## 2. 路由原则

1. 复用 F02 唯一 SkillCatalog / Resolver。根 Intent Skill 与被委派的子 Skill 都必须来自当前活动 Catalog generation；不得创建第二套 Resolver / Registry。
2. 根 Intent Understanding Skill 是普通 Assurance Skill，作者源 when 唯一位于 assurance/contract.yaml。首期根入口条件固定为：event.type == "amf.intent-handler.request"。该条件只匹配 SR-033 的可信自然语言入口 Event；它不读取用户文本、不读取 input.intent，因为 Intent 此时尚未产生。首期根 Intent Skill 必须形成唯一 true 候选；多个 true 或无 true 均 fail closed，不调用 Routing LLM。
3. 根 Intent Skill 使用 F04 Model Loop 返回未经信任的 IntentDraft。模型未理解时不产生 intent；Host 只做 Schema、原文 byte-span、Operation allowlist、actor 来源和字段边界校验，不查询用户目录、网站传输请求或参与者状态。只有 Host 生成的 canonical ProducedGoal 才能进入第二阶段选择。
4. Host 将 ProducedGoal 作为 typed internal selection input 交给同一个 F02 Resolver；该输入不是外部 Event，不创建新 Run / response obligation。此阶段只在根级业务 Skill 候选范围内选择 File Transfer Business Skill；SR-036 等委派子 Skill 不进入根级候选。目标 File Transfer Business Skill 的 when 在其 assurance/contract.yaml 中读取 input.intent（以及需要区分目标时的 input.operation），例如 input.intent == "file_transfer"。Resolver 不要求 entities 中的 mention 已解析。
5. File Transfer Business Skill 的 Procedure 负责通过已准入 READ Tool 查询用户目录 / 网站传输请求和权威业务状态。唯一匹配继续；无匹配、多匹配、请求过期或参与者关系不成立时，由 Skill 返回澄清 / 拒绝，不得让 Host 猜测，也不得执行 Mutation。
6. File Transfer Business Skill 通过授权 READ Tool 验证网站传输请求和当前 actor 后，**正常完成并将带 Runtime 可信来源引用的业务结果返回 Host**。只有 operation=accelerate_accept、业务 Result 证明当前 actor 为已接受的目标接收方且授权有效时，Host 才在同一 root Run 中按顺序发起 SR-036 的下一次普通 Skill Request；不要求业务 Skill 自己调用另一个 Skill。SR-036 仍独立复核其 Mutation 前置条件。
7. SR-036 的选择条件仍为 input.intent == "file_transfer" && input.operation == "accelerate_accept"；但 Host 必须先取得业务 Skill 的成功终结 Result / 验证通过的资格投影，才在当前 root Run 的精确后继候选范围内通过同一 F02 Resolver 求值。该候选范围来自预先登记的 Host 业务编排契约（不是模型动态指定或 CA-SL Node 字段）；不把 SR-036 放入根级业务候选。其他 Operation 不触发 SR-036。
8. 当前 ca-skills skills/5gc-intent 仅是历史路由策略参考；其现有 SKILL.md 声明不作为 Runtime 执行跳，不得直接视为符合要求的 Intent Understanding Skill。
9. Skill Delegation 不授予子 Skill 超出自身已发布 Artifact / Capability Scope 的权限。父 Skill 的 Capability Scope 不传递给子 Skill，子 Skill 也不能读取父 Skill 的私有资源；仅通过显式 ProducedGoal / allowlisted handoff fields 传递数据。实际 sender SUPI 留在 Host-owned Context，不属于 ProducedGoal；Host 只按子 Skill 所需的最小权限投影，不向 Intent Skill / Routing LLM 暴露。
10. 首期为**Host 顺序编排**：Intent Skill、业务 Skill、SR-036（条件满足时）依次完成各自 Skill Request，均直接向实际调用方 Host 返回 Result。保留 precedingInvocation（业务 Skill）→ successorInvocation（SR-036）的因果关联，但前一个 Skill 已终结，**不得把 SR-036 Result 交给已结束的父 Skill，也不恢复其 CA-SL Procedure**。root Run 和唯一外部 response obligation 一直归 Host。
11. Host 顺序编排必须定义最大阶段数、Invocation 次数 / Action Budget、重复后继幂等、取消 / 失败传播、超时与最终 response obligation 归属。首期一次成功业务阶段最多进入一次 SR-036 后继阶段；禁止自动循环、隐式 retry 或模型扩权。嵌套且待恢复的父 Skill 调用不属于当前 CA-SL 1.6.0 的支持范围。
12. Skill 选择是执行入口选择，不是 Tool / Callable 选择。Callable 的可用性和权限由被选 Skill、Interface Package 与 Runtime 决定。

### 2.2 Skill Result 直接返回原 Request

根 Intent Skill、File Transfer Business Skill 和按条件执行的 SR-036 都由 Host 发起**独立但同 root Run 的普通 Skill Request**；各自终结时 Result / Error 直接交回调用方 Host。Host 在收到业务 Result 后进行下一步确定性编排；业务 Skill 不在自身 Procedure 内同步调用 SR-036，也不需要等待其返回，更不可能在 SR-036 完成后恢复已结束的业务 Procedure。

普通 Result 不经过 F04 Action Boundary、不消耗 Runtime Action Budget；业务 Skill 中实际的 READ，以及 SR-036 的 READ/MUTATION，仍经过 F04。仅根 Host 根据 SR-037/F05 对原 AMF/UE Request 一次最终响应。

### 2.3 CA-SL 1.6.0 的语法边界与 Host 顺序编排

**规范核对：**CA-SL 1.6.0 §6 / §6.1 明确只有 precondition、operation、observation、postcondition 四阶段，operation 只能是公开 Capability 或纯本地 transform Script，且**不支持嵌套 Procedure Call**；§10 不定义 Skill 层 wait / await / polling。Script 禁止调用 Tool、Skill 或网络。因此不能把 `SkillRequest(SR-036)` 写成新的 `operation.skill`、`delegate` Node、虚构 Capability 或可调用 Script。更不能声称已发布语言具备 Skill-to-Skill 调用语法。

**首期最小合法执行路径：**

```text
外部 AMF/UE Request → Host（一个 root Run / F05 obligation）
  F02 when(event.type) → Intent Understanding Skill Request
  Intent Skill Result(IntentDraft) → Host
  Host 校验 → canonical ProducedGoal
  F02 when(typed ProducedGoal) → File Transfer Business Skill Request
  Business Skill：CA-SL Procedure → 授权 READ Tool → 权威事实
  Business Skill Result(业务资格 / 澄清 / 拒绝) → Host
  if operation=accelerate_accept AND 业务资格确证:
    F02 when(typed ProducedGoal, exact successor candidate scope) → SR-036 Request
    SR-036：独立的 CA-SL 1.6.0 Procedure → READ / MUTATION / Observation
    SR-036 Result / Error → Host
  Host 合成业务与加速结果 → SR-037 / F05 → 原外部 Request 一次回复
```

这里的后继编排发生于 **Host 收到已结束业务 Skill 的 Result 之后**，不是“父 Skill 仍运行、调用子 Skill 后恢复”。`precedingInvocationId` 只是因果追踪键，不是仍然活动的父 Invocation 或 Authority Grant。外部没有第二个 Event/Run/response obligation，也不新增 `host.skill.delegate` system Capability、ModelProposal Action 或第二个 Resolver。

**设计级 Host 编排契约（不是已发布的 Python/wire DTO）：**

| 输入 / 结果 | 必须包含或关联 | 校验要点 |
|---|---|---|
| Business Skill Result | 原业务 Request/Invocation ID、canonical Goal ref、Operation、业务结果类别、Runtime 绑定的权威 READ 结果引用、网站 transfer ref（存在时）、主体关系和状态的来源投影 | Host 只核验结果 Schema、Runtime Provenance、Run / actor scope / generation；不亲自查询网站，不接受模型自报“已接受”作为证据 |
| Successor eligibility | 唯一 `accelerate_accept`、可信业务 Result 表明请求有效/目标接收者已接受/明确同意、同一个 root Run 未结束 | 任一 READ 失败、无匹配、多匹配、来源不符、过期、UNKNOWN 或资格不明确均**不发起后继调用** |
| Successor Skill Request | Host 生成的独立 Request/Invocation ID、root Run、precedingInvocationId、Goal ref、Catalog generation、**事先发布的允许后继候选范围**、最小业务事实交接投影、剩余 deadline / budget、幂等身份 | 只能在精确范围内由同一个 F02 Resolver 确定性选出 SR-036；模型不能指定 Skill ID / Callable / Provider |
| Successor Skill Result | Request/Invocation ID、root Run、对应前驱关联、确切 Skill/Artifact identity、终态与授权 Outcome/Observation | 结果只返回 Host；Host 合成最终 Response，不恢复已经终结的业务 Skill |

**跨 Skill 数据与授权：**ProducedGoal 不可变，后续业务 Tool 得到的权威 transfer ref / 接收者身份不可倒灌 Goal；Host 只能作为受控 successor input 投影传递给 SR-036，且 SR-036 在执行 Mutation 前独立按已发布 READ / Evidence 契约核验。Host 对 Result 的验证是来源、结构和 scope 认证，不代替网站 Owner 做业务查询。

**当前明确未闭合的接口：**

1. CA-SL 1.6.0 的成功终态由最终 Postcondition PASS 证明，**现有语言没有通用的 `return` 节点、Skill 调用节点或跨 Skill 传值语法**。因此业务结果中的可信 transfer ref / eligibility 如何由已验证 Procedure 输出形成 Host 可校验的 Skill Result projection，需要 F01/F04 Runtime 既有 Invocation Result / Artifact Output Contract 对应的正式 Schema 或实施映射；不能把模型任意 JSON 当作 Owner Evidence。
2. CA-SL 1.6.0 §9 写明 `input` 是“当前规范化 Event payload”，而当前 F02 的 ProducedGoal 后选择使用 **typed internal invocation input**。必须独立证明该内部 input 的 requestSchema / CheckedExpr 求值符合已发布语言契约（或由语言 Publisher 正式澄清），并保留原受信 event.type；**不得静默伪造第二个外部 Event 或把尚未发布的语义冒充 CA-SL 1.6.0 已支持**。
3. 前述两项列为 SR-035 **设计 / 接口 P1 待核对**，不影响本节 Host 顺序编排的方向，但在证据闭合前不得将 SR-035 判为实施 READY 或产品 E2E PASS。

### 2.3.1 已发布 CA-SL 1.6.0 契约复核（固定 commit，2026-12-01）

本轮直接检出 ca-skills **已发布 tag `ca-sl-1.6.0`**（commit `ce6301fd83f7e214044c7c13c3dcc400a6ec0b95`）及其发布文件，不引用 Next 自述：

| 固定发布源 | 已核对事实 | 对 IR-010 的结论 |
|---|---|---|
| [author-profile.json](https://github.com/odango-chan/ca-skills/blob/ce6301fd83f7e214044c7c13c3dcc400a6ec0b95/contracts/ca-sl-1.6.0/author-profile.json#L47-L51) | `when.bindings.input.typeFrom=contract.requestSchema`；`availableOnlyWithRequestSchema=true`；`event.type.origin=host-validated-normalized-plugin-event` | 静态类型只来自 Skill 自有 requestSchema；**没有** invocation input / ProducedGoal 注入通道 |
| [skill-language-spec.v1.6.0.zh-CN.md](https://github.com/odango-chan/ca-skills/blob/ce6301fd83f7e214044c7c13c3dcc400a6ec0b95/docs/skill-language-spec.v1.6.0.zh-CN.md#L392-L396) | 允许变量只有 `event.type` 与 `input`；`input` 是“当前规范化 Event payload”；when 不得读取 Context / Tool Result / Observation / Host 状态 | 不存在把 Host 内部 typed input 作为 when 输入的已发布语义 |
| [contract.schema.json](https://github.com/odango-chan/ca-skills/blob/ce6301fd83f7e214044c7c13c3dcc400a6ec0b95/contracts/ca-sl-1.6.0/schemas/contract.schema.json#L8-L61) | 只有 `when` / `precondition` / `requestSchema` / `contexts` / `dependencies` / `capabilities` / `limits`；无 `result` / `output` / `response` | 没有 Skill 级 Result Schema |
| [procedure.schema.json](https://github.com/odango-chan/ca-skills/blob/ce6301fd83f7e214044c7c13c3dcc400a6ec0b95/contracts/ca-sl-1.6.0/schemas/procedure.schema.json#L164-L182) | Node 仅 `precondition` / `operation` / `observation` / `postcondition`，`additionalProperties=false` | 无 `delegate` / `callSkill` / `return` / result 字段；成功只由 Postcondition PASS → SUCCEEDED 表达 |
| [Compiler `/2` when_input.go](https://github.com/odango-chan/ca-skill-compiler/blob/f021e43094b8f341774abde93fd9db373cb7ec69/internal/sl16/when_input.go#L1-L21) 与 [artifact-manifest.schema.json](https://github.com/odango-chan/ca-skill-compiler/blob/f021e43094b8f341774abde93fd9db373cb7ec69/contracts/2/artifact-manifest.schema.json#L864-L889) | CEL `input` 类型只由 requestSchema 闭包 lowering；BuildRequest 无 goal / invocation input 字段；`outputFile.role` 闭集无 result 角色 | Compiler `/2` 仍是 FREEZE CANDIDATE、无 3.0.0 tag；不提供 ProducedGoal 注入或 Skill Result 投影 |
| [Runtime `/2` doc.go](https://github.com/odango-chan/ca-runtime/blob/e76834bc5dbdb4ac572cab7d8999ec1e8fa0e98a/internal/deployment/compilerartifact/doc.go) | Non-goals 明确不执行 / 不转换 Procedure，也不接入 RuntimeHost / ArtifactResolver；仓库无 SkillResult | Runtime 不提供已验证 Procedure → 可信 Skill Result 的正式投影 |

**复核结论（不可再以“待核对”表述）：**

- **Finding A（内部 ProducedGoal / typed SelectionInput → `when.input`）：NOT DEFINED。** 已发布 CA-SL 1.6.0 只定义 `event.type` 与规范化 Event payload 的 `input`；没有 Host 内部 invocation input / ProducedGoal 注入通道。任何实现必须先由语言 Owner 发布新输入通道，Host 不得自行伪造第二个外部 Event、不得直接向 CEL 传任意字典。
- **Finding B（已验证 Procedure Result → 可信 Skill Result projection）：NOT DEFINED。** 已发布 Contract / Procedure 无 Skill 级 `result` / `output`；Compiler `/2` Artifact 无 Result Schema；Runtime 不执行 Procedure。已发布的只有单节点 Callable `outputSchemaRef` / transform `outputSchema` 与终态 Outcome，不能替代 Host 可校验的 Skill Result。
- 因此 §2.3 的两项 P1 保留为 **BLOCKED_EXTERNAL_INPUT（语言 / Publisher / Compiler / Runtime 契约缺口）**；解除条件只能是正式发布的新契约 + 正反向互操作证据，不能靠本 SR 文字或 Next 自有 Schema 关闭。

**已核实但不作为解决方案的边界：** ca-skills release record 明确未资格化 Compiler v3.0.0 / Runtime；Compiler `/2` 为 `FREEZE CANDIDATE — PENDING_INDEPENDENT_REVIEW`，无 3.0.0 tag；不得把冻结候选或 HEAD 行为称为已发布 1.6.0 能力，也不得修改 `ca-sl-1.6.0` tag。

### 2.3.2 Host Goal 与 CA-SL G.4 Selection Request Schema 必须分离

**已核对的具体冲突：**Next 的 Host-owned `docs/SR/schemas/produced-goal-v1.schema.json`（当前 Blob `ac0224823d7b68d0ccb0bb5cb67b8b72c4c5bed6`）使用 JSON Schema Draft 2020-12 的 `$defs`、`oneOf`、`pattern`。ca-skills 正式发布 `ca-sl-1.6.0/contracts/ca-sl-1.6.0/author-profile.json` 的 **本地 G.4 Schema Profile 禁止**这三类关键字。因此不能把完整 ProducedGoal JSON Schema 直接搬进 Skill 包的 `schemas/*.schema.yaml` 并把它当作 CA-SL `assurance/contract.yaml requestSchema` 使用。

**设计裁决：Host Goal 与 F02 选择输入不同对象，不能混用。**

1. `ProducedGoal` 仍由 Host 按完整 Host JSON Schema 校验、持有和保持不可变，包含 actor provenance、未解析 entity mention、业务参数和约束。
2. Host 对每次业务/后继 F02 选择只投影**最小可信 SelectionInput**：`{ intent: "file_transfer", operation: one-of-five }`，只读、精确来自已验证 canonical ProducedGoal，不允许 LLM/Plugin/父 Skill 插入额外字段；与原 Goal ref 关联。
3. 每个要读取 `input.intent` / `input.operation` 的 Assurance Skill 应在自己 Skill Package 的 `assurance/contract.yaml` 声明 **Skill-owned** `requestSchema: schemas/file-transfer-selection.schema.yaml`，且本地 Schema 遵守 G.4 封闭对象 Profile。以下只是待 Publisher/Compiler 检查的概念性候选示例，不是已经发布的 ca-skills Artifact：

```yaml
type: object
additionalProperties: false
required:
  - intent
  - operation
properties:
  intent:
    type: string
    const: file_transfer
  operation:
    type: string
    enum:
      - start
      - accept
      - reject
      - accelerate_accept
      - accelerate_reject
```

4. **类型兼容不等于来源兼容。**即使该 G.4 Schema 静态合法，CA-SL 1.6.0 的 `when.input` 仍写作“当前规范化 Event payload”。按 §2.3.1 的固定契约复核，Host 内部 SelectionInput 成为**本次** when 输入**没有任何已发布通道**（Finding A = NOT DEFINED）。因此该最小 SelectionInput 只能作为未来语言扩展的候选形状，当前不得作为已可执行契约；不可擅自构造第二个外部 Event、覆盖原 Event payload 或以直接给 CEL 传任意字典绕过契约。
5. 业务 Skill 在执行 Procedure 时需要用户 mention 和原请求 provenance，但 `Procedure.inputs` 只能绑定已声明的 **`context.*`**，不能直接拿 `when.input` 当操作参数。Host 应将完整 Goal ref 与已授权的最小执行输入，经 F01/SR-030 的正式 Host Context Schema-only Package / Contract 投影给 Skill；精确 Context Schema、SourcePath 和 published binding 在实施前核对，不能用本节的最小 SelectionInput 替代业务执行数据或越权暴露 SUPI。
6. 上述最小 Schema 候选本身不代表 `ProducedGoal` Host JSON Schema 降级，也不复制改写权威 3GPP OAS3 Schema；正式语言、Skill 作者源和 Compiler 产物必须各守边界。Finding A / B 均标记 **BLOCKED_EXTERNAL_INPUT** 前，SR-035 保持 **DRAFT / P1 OPEN**，不得转 READY 或实施。

### 2.4 File Transfer Business READ Tool 的最小契约缺口

现有 F03.05 盘点的是 OpenAMSM SMF Context / NF Metrics 等 5GC READ；它**不证明**已经发布用户目录或网站文件传输业务的 READ Capability。不能把 Nsmf / SMF 查询 Tool 冒充网站业务事实查询，也不能令 Host 自己直接查询。

以下是需要业务 Owner / Provider 正式发布或提供等价已发布引用的**两类最小只读契约**，仅为职责与 Schema 约束，不在本 SR 虚构机器 Capability ID / Callable ID / Tool URL：

| 业务查询 | 最小逻辑输入 | 最小逻辑输出 | 权威与拒绝条件 |
|---|---|---|---|
| Recipient identity resolution READ | Host 绑定的 actor / 租户作用域、用户原文 mention（如“小王”）、来源 Goal ref | 0/1/多匹配及唯一稳定用户引用（仅唯一时）、查询来源 / 作用域 / 版本 | 正式用户目录 Owner；无匹配、多匹配、跨租户和无法证明来源则澄清或拒绝，不能猜 SUPI |
| Transfer request/state READ | Host 绑定的当前 actor 作用域、来自权威网站的 opaque transfer ref（若有）或当前 actor 待处理请求过滤条件 | 权威 transfer ref、发送者/接收者关系、accepted / pending / rejected / expired 状态、明确加速同意的来源与新鲜度 | 文件传输网站的业务 Owner；多待处理请求须先澄清；缺失/过期/不一致/UNKNOWN 不得授权加速 Mutation |

两类逻辑能力可由一个或多个发布 Package 提供，但若业务语义 / Schema / Effect 不同，应按 CA-SL 1.6.0 **公开 Capability ↔ Callable 严格一对一**分别发布；不可为了省事创建一个接受任意 Tool ID 的通用 Query Capability。公开 ID、Schema、Owner、Provider Binding、授权 Scope、消费版本及真实 Tool 是否存在，须从正式 Publisher 记录固定；未发布就明确标记 `MISSING_PUBLISHED_READ_CONTRACT`（设计缺口标签，非 Runtime 现有错误码）。

**已发布 READ 身份核查（2026-12-01，固定来源）：**

- 检索范围：`ca-skills@ca-sl-1.6.0`（`ce6301f`）、`ca-skill-compiler@f021e43`、`ca-runtime@e76834b`、`ca-client-tools@v1.3.0`（`3758ea9`）与 HEAD、`ca-agent-next@77c56bb` 的 schema / package / catalog 文件；关键词覆盖用户目录、地址簿、通讯录、contact、website、upload、transfer、file。
- **Recipient identity resolution READ：NOT PUBLISHED**。没有任何正式 Capability / Callable ID、Owner、Provider Binding 或 input/output Schema。
- **Website transfer request/state READ：NOT PUBLISHED**。现有 `skills/5gc-file-transfer` 中出现的 `ue.identity.lookup`、`transfer.participants.resolve_endpoints` 等只是 v1alpha5 Skill 侧引用名，无 Owner / Provider / Schema 发布物支撑，不得当作 READ Tool 身份。
- 唯一可引用的已发布 READ 组是 OpenAMSM/5GC：`ca-client-tools@v1.3.0` 的 `urn:wtlab:ca-client-tools:openamsm-sbi-interface`（`openamsm.smf.mas.context.read` × 8、`openamsm.nf.metrics.read` × 3）。它们**不能**代替用户目录或网站传输状态 READ。
- 结论：两类 READ Tool 在正式 Publisher 发布前均保持 `MISSING_PUBLISHED_READ_CONTRACT` + `BLOCKED_EXTERNAL_INPUT`；本 SR 不虚构 Capability / Callable ID，也不把 SMF Context / NF Metrics 冒充业务事实查询。AC-035-13 / AC-035-14 因此不得判 PASS。

Business Skill 的 Procedure 在 `operation.capability` 选用已发布 READ Operation（Effect=READ），或在 `observation.capability` 选用已发布 READ Observation；节点 arguments 必须绑定明确 Context/前序结果，不能用任意 Script 调用网站，也不能将 `when` 用作动态查询。遇到缺少 transfer ref 的操作，业务 Skill 可按当前 actor 作用域进行权威候选查询；没有唯一目标则澄清，不从 SUPI、HTTP request ID 或测试序号合成网站请求身份。



## 3. 精确身份与 Artifact 加载

- 根 Intent Skill 和每个子 Skill 都必须绑定一个精确的 Skill / Variant / Artifact identity（以 F02 当前正式契约为准）。
- Host 必须重新校验所选 identity 仍属于当前 Catalog generation、当前环境可用且符合准入条件。
- Host 必须加载精确 Artifact，并验证它与被选择 identity 一致；不得按名称重新模糊搜索或静默替换为“最新相似版本”。
- 选择证据应关联 parent/child Skill identity、候选集、候选资格、ProducedGoal reference、模型输入 / 输出（若有）、精确 identity 和实际注入的 Skill 内容 / Artifact。
- 如果精确 Artifact 不存在、资格失效或加载校验失败，应明确失败，不得回退到旧 CA-SL 版本或未准入副本。
- SR-036 后继 Result 必须绑定其 Host 发起的 Request、同一 root Run、前驱业务 Invocation 与 Catalog generation；迟到、重复、跨 Run 或跨 generation 的结果不得覆盖已结束 root 响应或触发重复 Mutation。业务 Skill 前驱 Invocation 已经结束，不存在再次唤醒此前 Skill 的行为。

## 4. 路由结果

SR-035 需冻结与 F02 Host 选择契约一致的结果语义。当前业务语义至少区分：

- RESOLVED：唯一精确 Root Skill 已选择并加载；
- NEEDS_CONTEXT：意图缺少选择所必需的业务信息；
- NEEDS_EXTENSION：当前 Catalog 没有覆盖该意图的已准入 Skill；
- REJECTED：模型 / 调用方返回未提供或不合法的候选身份。

具体 wire Schema 和错误标签由设计评审与 F02 现有契约对齐，不在本 SR 拆分阶段另造第二套结果 DTO。

## 5. 非目标

- 不允许 Intent Skill 直接加载或执行目标 Skill；必须经 Host / F02 Delegation。
- 不在路由阶段把用户可见名称转换成 IMSI；身份查询由实际被选中的业务 Skill 在其规划阶段调用已准入 READ Capability。
- 不负责发送接收邀请 / 加速询问，不负责文件上传、文件数据面启动或 Gateway 生命周期；这些由既有外部机制和文件传输系统负责。
- 不推断当前网络状态、环境网络策略或 Provider Binding。
- 不生成 Procedure / Callable invocation，不决定是否创建 PDU Session、Edge Cache 或 Virtual Group。
- 不修改 ca-skills 的 Intent Skill 作者源；如果设计审查确认现有 `5gc-intent` 必须从路由策略改为可执行 Runtime Skill，需明确关联 SR-034 / ca-skills 实施范围。
- 不引入 Skill 市场、跨组织发现、服务发现或第二套授权系统。

## 6. 依赖分类

### 设计依赖

- SR-034 的 Intent Skill / ProducedGoal Schema 与显式来源语义。
- F01 的 Host / Agent Core Invocation 协调边界。
- F02 Catalog / Resolver / exact Artifact load 契约，以及需要新增的 Host-governed child Skill delegation contract。
- SR-036 的首期业务 Skill identity 与适用范围；其职责仅覆盖接收方明确同意后的最小加速网络资源准备。
- CA-SL 1.6.0 的 Skill Artifact / Assurance 契约；when 仅位于 assurance/contract.yaml。

### 实施依赖

- ca-agent-next 当前 F02 Resolver / Catalog 是唯一候选资格与精确 Artifact 加载权威；需设计 Host-mediated child Invocation，而不是 Skill-to-Skill 直接加载。
- SR-035 达到 READY 后才创建 ca-agent-next 实施 Issue；不以 SR-036 所有网络 Callable 均已发布作为机制设计评审的默认阻塞。

### 系统集成依赖

- SR-034 的真实 ProducedGoal；
- SR-036 的可加载 CA-SL 1.6.0 可选加速网络资源准备 Skill Artifact；
- F02 对根 Intent Skill 和子业务 Skill 的精确选择、加载及委派证据。

## 7. 验收条件

| AC | 验收内容 |
|---|---|
| AC-035-01 | 根 Intent Skill 与子 Skill 均复用 F02 唯一 Catalog / Resolver；未新增第二套 Resolver / Registry。 |
| AC-035-02 | 根 Intent Understanding Skill 由可信 Event type 的 when 确定性选择；不依赖 input.intent，不调用 Routing LLM，不读取原始 Artifact；无唯一 true 候选时 fail closed。 |
| AC-035-03 | Host 只接受 SR-034 校验生成的 canonical ProducedGoal；同一个 F02 Resolver 使用 typed internal selection input 和 when 选择 File Transfer Business Skill；唯一 Intent + 五种 Operation 有明确映射；IntentDraft 不进入 F02。 |
| AC-035-04 | 子 Skill 仅在父 Skill 允许且由 Host 收窄的精确 child candidate scope 内使用同一 F02 Resolver；首期 IR-010 必须唯一 true，多个 true / 无 true / CEL ERROR 均 fail closed，不用 Routing LLM 消歧，不接受模型指定候选或 identity。 |
| AC-035-05 | 未准入、过期、伪造、不可加载、跨 generation 或不属于候选集的 Skill identity 均被拒绝。 |
| AC-035-06 | 首期采用 Host 串行普通 Skill Request：Intent → Business →（有资格才）SR-036；每个 Result / Error 直接回 Host 原 Request，已结束业务 Skill 不再恢复。前驱/后继关联、预算、重复、取消/超时、错误传播和唯一 root F05 obligation 有明确验证。 |
| AC-035-07 | 父子 Skill 权限隔离；Capability Scope 不继承，Package 私有资源不跨 Skill 暴露。 |
| AC-035-08 | 选择 identity 与实际加载 / 注入的 Artifact 精确一致，记录候选集、generation 和因果 provenance。 |
| AC-035-09 | NEEDS_CONTEXT / NEEDS_EXTENSION / REJECTED / delegation failure 进入 SR-037 对应响应语义；不因失败调用任意 Tool 或未准入 Skill。 |
| AC-035-10 | SR-036 是 Business Skill **终结后**由 Host 发起的独立后继 Skill Request；不要求 CA-SL 1.6.0 Procedure 支持嵌套 Skill Call、Wait 或自定义 return Node。Host 校验已完成业务 Result 的权威 READ 来源、ProducedGoal、允许的后继候选、generation / deadline / budget；SR-036 Result 直接回复 Host。不得新建 system Action、Result 通道或外部 Event。 |
| AC-035-11 | Agent 不提供独立的网站上传启动操作；网站上传启动由网站负责；接收 / 加速决定的请求关系和当前 actor 由业务 Skill 通过权威 READ Tool 核验，Host 只检查证据交接与调用授权；重复 / 冲突决定有幂等和拒绝规则。 |
| AC-035-12 | 网站先计算文件大小再启动上传，上传启动后弹窗通知；接收方接受后网站实时传输已可用数据块，并在普通传输期间询问加速；仅加速同意委派 SR-036；加速准备失败不影响普通传输。 |
| AC-035-13 | “小王”等实体 mention 由 File Transfer Business Skill 通过已准入 READ Tool 解析；Host 不调用业务 Tool、不把 mention 当作已解析用户 ID；无匹配 / 多匹配由 Skill 澄清。 |
| AC-035-14 | 接受状态、请求参与者关系和网站传输状态由业务 Skill 通过权威 Tool 查询；Host 只校验 Goal 结构与可信来源，不凭上下文推断业务状态。 |
| AC-035-15 | 根 Intent Skill 的 when 只使用可信 ingress Event type；业务 Skill 的 when 只使用 ProducedGoal 的 typed input.intent / input.operation；两阶段共用唯一 F02 Resolver，不引入第二套 Intent Router。 |
| AC-035-16 | INV-01～INV-20 以 Host 顺序编排重述：已终结业务 Skill 不恢复，SR-036 Result 只回 Host；覆盖后继鉴权、generation、重复/迟到/取消/超时、F04 预算、Owner UNKNOWN、F05 单次 Delivery；全部 NOT_RUN。 |
| AC-035-17 | ProducedGoal 的 Host Draft 2020-12 Schema 不直接进入 CA-SL 本地 G.4 requestSchema；F02 使用仅包含 intent / operation 的 Skill-owned G.4 selection Schema；完整业务输入通过受控 Host Context Schema 投影；Publisher/Compiler/Runtime 对内部 when.input 值来源与 Context 绑定的互操作需单独资格化，未跑不得 READY。 |
| AC-035-18 | 内部 ProducedGoal / typed SelectionInput → `when.input` 与「已验证 Procedure Result → 可信 Skill Result projection」均须以 ca-skills `ca-sl-1.6.0`（`ce6301f`）、Compiler `/2`、Runtime 已发布契约验收；当前两者为 **NOT DEFINED**，只能保持 `BLOCKED_EXTERNAL_INPUT`，不得以 Next 自有设计文字关闭。 |
| AC-035-19 | 用户目录 READ 与网站 transfer request/state READ 必须有正式发布的 Capability / Callable / Owner / Provider / Schema 身份；当前两者 `MISSING_PUBLISHED_READ_CONTRACT`，AC-035-13/14 保持 `BLOCKED_EXTERNAL_INPUT`，不得虚构 ID 或用 SMF / NF Metrics READ 替代。 |

### 7.1 顺序编排与 READ Tool 合同验收矩阵（全部 NOT_RUN）

| Case | 触发 | 必须断言 |
|---|---|---|
| INV-01 | 根 Intent Skill 成功理解 file_transfer/start | IntentDraft 作为原 Skill Request Result 返回 Host，Host 校验后才创建 Goal |
| INV-02 | 未理解 / Operation 不明确 | Goal=0、Business Request=0、SR-036 Request=0、额外外部 Event=0 |
| INV-03 | start，mention 为“小王” | Host 不执行目录 READ；业务 Skill 通过授权 READ 解析，0/多匹配澄清；Goal 保持 UNRESOLVED |
| INV-04 | accelerate_accept，网站权威 READ 确认已接受 | 业务 Skill 先正常终结，Host 认证业务 Result / READ 来源，随后发起 SR-036 独立 Request；SR-036 Result 返回 Host，不恢复业务 Skill |
| INV-05 | accelerate_reject / accept / reject / start | SR-036 后继 Request=0、加速 Mutation=0 |
| INV-06 | 未发布或未准入的身份 / 网站 READ Capability | Business Skill 不执行未授权 Tool，不构造假资格；后继 SR-036=0 |
| INV-07 | 多业务 when true、无 true、CEL error / 代际不符 | 单一 F02 fail closed，不让 Routing LLM 选择出范围 ID |
| INV-08 | 同一 root Run / Goal 重复后继 eligibility | 同一幂等作用域至多发起一次 SR-036 Mutation；重复结果不重复最终 Response |
| INV-09 | 错 root Run / precedingInvocation / generation 的 SR-036 Result | Host 拒绝关联，不覆盖根 Run、不重放 Action |
| INV-10 | 根 Run 取消 / deadline 过期后后继结果迟到 | 不恢复已终结业务 Skill、不升级已发出的响应、不重启 Mutation |
| INV-11 | 业务 Result 资格为模型自报或丢失权威 Tool 来源 | Host 不能以此授权 SR-036；业务事实查证仅由 Skill 的正式 READ Tool 提供 |
| INV-12 | SR-036 执行 READ / MUTATION / Observation 后正常返回 | Tool Action 经 F04 预算与 Outcome 校验；正常 Result 不额外消耗 Action Budget |
| INV-13 | 模型提交 `host.skill.delegate`、动态 Skill ID 或 CA-SL `operation.skill` | 作为未知入口/不受支持作者语法拒绝；不产生 Skill Invocation |
| INV-14 | Mutation Outcome UNKNOWN | 不因后继 Result 或 HTTP 2xx 擅自升级为 COMMITTED；遵守 Owner 原始 Receipt / Reconcile |
| INV-15 | 业务结果无匹配 / 多待处理请求 / 网站拒绝 / 已过期 | Host 不发起 SR-036；SR-037 提供正确澄清/拒绝，F05 恰好一次交付 |
| INV-16 | Next 现有 ModelProposal-only Host 与新业务 Result 链路对照 | 明确实际 Request/Result 接口或适配、Result projection 及测试；未实现不得宣称 E2E PASS |
| INV-17 | 1.6.0 四阶段与顺序后继 Skill | 用 CA-SL 正式 Schema / Compiler 检验业务 Skill 没有新增 delegate/call/wait/return 节点；后继只由 Host 编排 |
| INV-18 | F02 业务 Skill 的 `when(input.intent)` | 校验仅含 intent / operation 的 Skill-owned G.4 selection Schema，通过后还须验证内部 typed input 来源与已发布 1.6.0 语义一致；未确认则保留 P1 |
| INV-19 | website transfer ref / recipient 身份解析 | 必须引用实际网站/目录 Publisher 的 READ 契约、Schema、作用域与 Provenance；缺失则 MISSING_PUBLISHED_READ_CONTRACT，严禁用 5GC metrics 冒充 |
| INV-20 | 已终结业务 Skill 与后继 SR-036 的结果传播 | SR-036 结果只交 Host，由 Host 合并一次外部回应；前驱业务 Invocation 不存在 resume / await |

业务 Tool Fake、Compiler Schema 验证、完整 Next 接口测试和真实 AMF/UE E2E 必须分别报告，任何一层的静态通过不自动推导下一层 PASS。

### 7.2 Schema Profile 与 Context 负例（均 NOT_RUN）

- 完整 ProducedGoal Host JSON Schema 的 `$defs` / `oneOf` / `pattern` 被误用作 CA-SL 本地 G.4 `requestSchema`：必须明确拒绝，不以 Host JSON 验证通过代替 Compiler G.4 校验。
- SelectionInput 包含未知字段、缺少 intent/operation、错误 Operation 或 Plugin/LLM 修改过的身份：Host / Schema 拒绝；不能调用第二阶段 F02。
- Schema 静态合格但 Host 无法证明它来自当前已校验 Goal、root Run / 正式内部 Invocation 输入：必须拒绝或保持 P1；不能伪造外部 Event。
- 业务 Skill 无正式 Host Context Schema/SourcePath 却试图在 Procedure 中直接读取 `when.input.entities`：静态或运行期拒绝；不得将 mention、SUPI 或未经授权的业务状态自动注入 Capability arguments。

## 8. 设计交付物

- Root Intent Skill 的 when 入口条件与证据；覆盖唯一 true 候选、无候选和多 true fail-closed；
- 选中前仅使用已发布的选择投影与已检查的 when，选中后才绑定完整 `SKILL.md`、references 按需加载的证据；
- Host-validated canonical ProducedGoal → File Transfer Business Skill eligibility / candidate mapping；IntentDraft 不进入 F02；
- Host 顺序业务阶段 → 后继 Skill Request 的受控条件、Goal ref、前驱 Invocation、root Run、generation 与错误路径；
- 业务 Skill 正常 Result 的可验证资格投影与后继 Skill Request / Result 逻辑字段、root/preceding/successor correlation、Caller=Host 和精确候选权限；不新增 system Action、ModelProposal 或嵌套 Procedure 语法；
- 精确 Artifact identity / load / injection 关系；
- 顺序阶段数 / Invocation 次数预算、重复后继幂等、取消/失败传播与权限隔离；
- IR-010 根 Intent、根业务及 child scope 的 when 唯一 true 证据；多 true / 无 true / CEL ERROR 拒绝和不调用 Routing LLM 的测试；
- 选择失败、过期身份、候选集变化、跨 root/preceding/generation、重复后继 Request/Result、迟到、超时和 root 已终结负例；
- 唯一 Intent + 五种 Operation 到 File Transfer Business Skill / SR-036 的路由矩阵；
- 网站传输请求引用的可信来源、接收 / 加速决定的参与者校验、重复 / 冲突与幂等规则；
- File Transfer Business Skill 的精确发布身份、用户目录 / 网站传输状态正式 READ Package / Publisher 依赖及缺口、SR-036 后继 Skill 的精确发布身份；另须闭合 CA-SL 1.6.0 Skill Result projection 和 F02 内部 typed input 两个接口 P1。

## 9. 实施与留痕门禁

本 SR 只追踪 Next 中央设计。设计 READY 后创建 ca-agent-next 实施 Issue。不得以 ca-agent-demo PoC 或作者报告代替 Next 产品实现与验收证据。

## 修订记录

| 日期 | 版本 | 作者 / 评审 | 章节 | 修订内容 | 原因 | 关联 |
|---|---|---|---|---|---|---|
| 2026-11-30 | 0.1.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 从 IR-010 / F10 拆出 5GC Intent 路由与精确 Skill 选择 SR | 将 Goal 生成、Skill 路由和领域 Skill 执行拆分为独立责任 | IR-010；SR-034/036；PR #170 |
| 2026-11-30 | 0.2.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 将 F10.03 调整为 Host-governed Skill Delegation；Intent Skill 通过 ProducedGoal 请求子 Skill，Host 使用唯一 F02 Resolver 完成选择与加载 | 统一 Skill 抽象并补齐原 F10 设计中禁止 Skill-to-Skill 的错误限制 | Issue #168/#174；SR-034；F01/F02；PR #170 |
| 2026-11-30 | 0.3.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 明确 F02 对根 / 子 Skill 均先使用 Event / ProducedGoal 与已发布 Skill Header / Routing Metadata 形成候选；选中后才加载完整 SKILL.md / | 对齐分层 Skill 加载约定，并解决 opaque Event 下的根 Skill 选择信息不足问题 | Issue #174；F02；SR-034；F10；PR #170 |
| 2026-11-30 | 0.3.1 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 明确实际 sender SUPI 不属于 ProducedGoal，留在 Host-owned Context，并通过子 Skill allowlisted context 最小授权传递 | 防止敏感身份标识混入业务 Goal、模型输入或父子 Skill 全量上下文 | Issue #174；SR-034；F05；F10；PR #170 |
| 2026-11-30 | 0.3.2 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 明确 Intent Skill 返回 IntentDraft，Host 校验并生成 canonical ProducedGoal 后才发起 Delegation；F02 拒绝未经校验的 Goal | 将 Goal 发布权固定在 Host，防止模型输出直接驱动子 Skill 选择 | Issue #174；SR-034；F02；F10；PR #170 |
| 2026-11-30 | 0.4.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 将 F02 路由从单一 file_transfer.prepare 扩展为三种 Intent 家族及其操作；明确 transfer.start 是协同流程启动、逐接收方接受 / 加速决定独立、普通传输不等待加速；Agent 不负责通知和文件数据面 | 对齐首期三段交互及上传 / 接收方交互并行的业务流程 | Issue #174；SR-034/036/037；F10；PR #170 |
| 2026-11-30 | 0.5.0 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 撤回 Agent transfer.start；明确网站计算大小、启动分块上传、上传后弹窗通知、接受后普通分块传输并同步询问加速；仅明确同意加速时委派 SR-036 | 对齐用户澄清的网站工作流和 SR-036 仅负责可选加速网络准备 | Issue #174；F10；SR-034/036/037；PR #170 |
| 2026-11-30 | 0.5.1 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 将子 Skill 身份与交付物明确为可选加速网络资源准备 Skill；只有接收方已接受且明确同意加速才委派 | 对齐 SR-036 收缩后的首期职责 | Issue #174；SR-036；F10；PR #170 |
| 2026-11-30 | 0.5.2 | 未记录（历史资料未提供） | 未记录（历史资料未提供） | 将 SR-035 的子 Skill 交付身份统一命名为 File Transfer Acceleration Network Preparation；不再保留普通网络资源准备 Skill 的旧名称 | 对齐 SR-036 当前只负责明确同意后的可选加速网络准备 | Issue #174；SR-036；F10；PR #170 |
| 2026-11-30 | 0.5.3 | GPT-6.2（ChatGPT） | §1～§8、修订记录 | 将 F02 路由改为根 Intent Skill 由可信 Event type 的 when 选择，ProducedGoal 后同一 Resolver 按 input.intent / input.operation 选择业务 Skill；明确实体解析和业务状态查询由业务 Skill 调用 READ Tool，Host 不查询外部业务事实 | 修复 Host 负责解析“小王”及验证网站状态的责任越界；保持 when 唯一、Resolver 唯一、Tool 查询归 Procedure | IR-010；F02；F10；SR-034/036/037；Issue #168/#174；PR #170 |
| 2026-11-30 | 0.5.4 | GPT-6.2（ChatGPT） | §2、修订记录 | 明确根级业务 Skill 选择只匹配 File Transfer Business Skill；SR-036 仅在父 Skill 显式委派后、于其 child candidate scope 中由同一个 F02 Resolver 选择 | 防止 SR-036 的 when 在根级候选集中造成多重匹配 | IR-010；F02；F10；SR-036；PR #170 |
| 2026-11-30 | 0.5.5 | GPT-6.2（ChatGPT） | Skill Request/Result 与外部响应边界、修订记录 | Skill Result 直接返回原 Invocation Request 调用方，不新建独立 Result 通道；内部 Result 与最终 UE Response 分离 | 按用户最新裁定简化返回路径，保持 F04 Action Boundary 和 F05 response obligation 单一权威 | IR-010；SR-034/035/037；F01/F04/F10；PR #170 |
| 2026-11-30 | 0.5.6 | GPT-6.2（ChatGPT） | §2.3、AC-035-10、交付物、修订记录 | 冻结 Host 内部普通 Child Skill Request → Result 作为委派路径，取消额外 host.skill.delegate/ModelProposal 承载方案；明确子请求身份、候选范围、返回状态、幂等和取消/失败传播 | Skill 调用与返回使用同一 Request 路径；委派是 Host 控制面而非 Tool Action，同时保证 F02 和 F04 的既有职责边界 | IR-010；F01/F02/F04/F10；SR-034/036/037；PR #170 |
| 2026-11-30 | 0.5.7 | GPT-6.2（ChatGPT） | §7.1、AC-035-16、修订记录 | 增加 INV-01～INV-16 可执行正反例矩阵，覆盖正常返回、错误传播、权限/代际/幂等、Action 计数与外部单次 Delivery | 将内部 Request/Result 决议转换为实施方可逐项验证的标准，保持真实产品结果 NOT_RUN | IR-010；F01/F02/F04/F05；SR-034～SR-037；PR #170 |
| 2026-11-30 | 0.5.8 | GPT-6.2（ChatGPT） | Request/Result、when 与模型动作边界 | 清理新普通 Skill Request/Result 方案与旧 ModelProposal-only / 多候选 LLM 路由的规范冲突，固定 IR-010 唯一确定性 when | 保证 Skill 正常完成不是 Action，候选多 true 不会被模型猜选 | IR-010；F01/F02/F10；SR-034/035；PR #170 |
| 2026-11-30 | 0.5.9 | GPT-6.2（ChatGPT） | §2～§8、AC 与 INV 矩阵 | 基于 CA-SL 1.6.0 正式语法改为 Host 在业务 Skill 正常结束后的顺序后继编排；业务 READ Tool 缺口明确为网站/目录 Publisher 责任；补上 Result projection 与 typed when input 两项 P1 核对 | 消除不存在的嵌套 Procedure/Skill 调用假设，严格遵循 Result 返回原 Request 且不新增 Result 通道 / Action / Router | IR-010；F01/F02/F04/F10；SR-034/036/037；PR #170 |
| 2026-11-30 | 0.5.10 | GPT-6.2（ChatGPT） | §2.3.1、修订记录 | 直接核对 ca-skills 已发布 ca-sl-1.6.0 的 author-profile / procedure.schema / Golden 固定 Blob：Node 只有四阶段，when.input 类型来自 requestSchema 但未定义 ProducedGoal 内部值来源 | 将两个 P1 中的 Publisher 语义缺口从推测升级为固定发布机器证据，保留缺口未关闭，不更改已发布语言 | IR-010；F02；F10；SR-034/036；PR #170 |
| 2026-11-30 | 0.5.11 | GPT-6.2（ChatGPT） | §2.3.2、§7、AC-035-17、修订记录 | 从 ProducedGoal Host Schema 中核实 $defs/oneOf/pattern 与已发布 CA-SL G.4 不兼容；规定只把 Host 生成的 intent+operation 最小 SelectionInput 放入 Skill-owned G.4 requestSchema，业务参数另走 Host Context | 避免把完整 Goal 错作 when 输入，保留 Publisher/Compiler 对内部输入来源与 Context 投影的 P1 实测门槛 | IR-010；F01/F02/F04/F10；SR-030/034/036；PR #170 |
| 2026-12-01 | 0.6.0 | DeepSeek Harness（lead） | 文档头、§2.3.1、§2.3.2、§2.4、AC-035-17～19、修订记录 | 以 ca-skills `ca-sl-1.6.0`（`ce6301f`）、Compiler `/2`、Runtime 固定契约复核 Finding A/B：内部 ProducedGoal → when.input 与 Procedure Result → Skill Result 均为 NOT DEFINED；两类业务 READ Tool 均 NOT PUBLISHED；登记 BLOCKED_EXTERNAL_INPUT / MISSING_PUBLISHED_READ_CONTRACT，不宣称解决 | 关闭独立复评 P1-06/P1-07 的“待核对”状态，按真实已发布契约登记外部阻塞，不虚构 Capability / Callable ID | IR-010；F01/F02/F10；SR-030/034/036/037；Review #6128570142；PR #170 |
