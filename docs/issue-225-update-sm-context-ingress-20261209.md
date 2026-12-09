# Issue #225：UpdateSMContext 产品 ingress 归属裁决与可行性分析

> 文档类型：只读分析 / 决策记录（本轮不实施）
> 日期：2026-12-09
> 作者：issue225-ingress（DeepSeek Harness 子代理，只读分析）
> Next 快照：`ca-agent-next` worktree `_wt-create-ingress`，branch `feat/sr-010-create-ingress-e2e`，
> head `e7806ecd0264f1a93999b09a25086d49b47befaa`（PR #221 头；上一提交 `5952e1b1` 为
> create-ingress E2E 收口，本 head 增加 Create→QoS Modify→Release 真实实验证）。
> Plugin 快照：`ca-openamsm-plugin` main `c821f4e027a1ac0dff599367e0b694a577d8f25b`（PR #7，
> 生产 T0 classifier 绑定）。核查方式：该仓工作树当前签出在 `4f04b3f`（`test/issue-2-composite-mock-amf-peer`），
> 本文对 `c821f4e0` 的阅读通过只读 `git archive c821f4e` 解包到 `.agent-tmp/issue225/plugin-c821f4e` 完成，
> 未修改 plugin 仓、env-openamsm 或任何上游。
> 设计引用：SR-009 v0.2.26、SR-010 v0.2.19、SR-011 v0.3.16、
> F06 v0.3.20、F03 v0.3.16（仓库文件当前版本；SR-010 正文引用 F03 v0.3.15、
> SR-009/SR-011 引用 F06 v0.3.18/v0.3.19，见 §1.3）、
> `docs/sr-010-m2-host-create-ingress.md`（head 快照）。Issue #225 的 GitHub 正文在仓库内没有快照，
> §5 的验收条目按任务转述拆条（编号 `AC-225-*` 是本文分析编号，不是 Issue 正式编号）。

**一句话结论：** UpdateSMContext 的产品 ingress 归属是既有的 `ca-openamsm-plugin`
（EC04，TS 29.502 / Nsmf_PDUSession SBI 入口），**不需要也不应另立产品适配器**；
插件侧的 update / continuation ingress、分类、waiter、delivery 契约已具备且无需改动。
但 Next Host 目前**不能**把真实 Mock-AMF `UpdateSMContext` 请求作为产品路径消费：
Host 的 waiting/continuation 模型把 `nsmf.update-sm-context` 误当成“执行前等待”的
continuable 基类，continuation 只能按 `externalRequestId` 相关，没有 F06 要求的
Host-owned pending index（peer/operationId/smContextRef/discriminator），也没有
stale-session 语义；更关键的是规范化 update payload 不含 Modify/Release Skill 所需的业务上下文
（SUPI/PSI/entryKind/QoS/trigger/PTI），Host 被 F06 禁止补造，而对应 0xC9/0xD1 Codec READ
profile 与 compiled `when` 运行时均未发布。因此 Modify/Release 目前**不是 harness 少接一根线**，
而是 Host 产品语义 + 中心契约/外部资产两层缺口。**完整 Plugin ingress 状态本轮必须保持
`PARTIAL / NOT_RUN`**；本轮未写任何代码，只新增本文。

---

## 1. 正式归属裁决

### 1.1 裁决（owning component / API / event mapping）

| 项目 | 裁决 | 主要依据 |
|---|---|---|
| TS 29.502 `UpdateSmContext`（`POST /sm-contexts/{smContextRef}/modify`）的 **SBI ingress 归属** | **`ca-openamsm-plugin`（EC04 OpenAMSM Event/Delivery Plugin）的 SBI HTTP/2 listener**。它负责 multipart/related、Content-ID↔slot、N1/N2 raw bytes staging、T0 最小分类和 `ingress.event`。 | F06 §1 L18；§3 L50-66；§4.1 L84-104。SR-009 §2 L31-35；§5.1 L69-85。SR-010 §8 L144-147。F03 §6 L78-93。 |
| `CreateSMContext`（`POST /sm-contexts`）的 SBI ingress 归属 | **同一插件**。本 head 的 Create 腿已经按该路径跑通（见 §2.1）。 | F06 §4.1 L90；SR-009 §5.1 L73；`m2_host_create_full.py` L1128-1141、L1179-1241。 |
| 业务事件映射（唯一权威） | `nsmf.create-sm-context`；`nsmf.update-sm-context`（N1 `0xC9` UE Modify / N1 `0xD1` UE-requested Release）；`nsmf.update-sm-context.continuation`（N1 `0xD4`，或 N2 `PDU_RES_SETUP_RSP` / `PDU_RES_MOD_RSP` / `PDU_RES_REL_RSP`，两路可同请求）。 | F06 §4.1 L88-92、L96-99；§4.2 L137-141、L154-164。SR-009 §5.1 L73-80。插件实现 `internal/event/mapping.go` L12-20、L244-298；`internal/event/n2.go` L43-62；`internal/event/t0.go` L57-69。 |
| 分类边界 | **Plugin 只做 ingress-time 最小协议分类**（N1 5GSM 头 EPD=`0x2e`、偏移 3 的 Message Type；OpenAPI `n2SmInfoType` enum），**不选 Skill、不识别 Run、不持有 continuation state**。 | SR-009 §2 L34-35、§5.1 L73-85；F06 §3 L66；F03 §6 L93（身份不得互替）。插件 `internal/event/mapping.go` L108-123、L162-298；`cmd/openamsm-plugin/main.go` L17（生产绑定 `ClientToolsClassifier`）。 |
| Host（`ca-agent-next`）职责 | 校验/导入 Host-owned ArtifactStore、创建 response obligation、Resolver 选/恢复 Skill、Run 执行、Owner 结果解释、最终 Response→Delivery。**Host 负责 continuation 的权威关联（pending index）与 response obligation 三元身份**。 | F06 §4.1 L102-104、§2 L44-46；SR-009 §2 L35、§5.1 L85；SR-010 §8 L149；SR-011 AC-011-05 L61；F03 §6 L80-88。 |
| 部署/网关职责 | 只做 SBI 路径前缀终止与字节/头部转发（例如把 `/nsmf-pdusession/v1/...` 映射到插件 listener 根路径）。**不得**在网关里分类、注入 Run 关联、提前应答或驱动 Host 内部 Procedure。 | F06 EC04 两端矩阵 L396（插件做 HTTP/2 + Event/Delivery，Next 做 IPC/ArtifactStore/Resolver/Continuation）；插件 `composite_mockamf_test.go` L56-60 明确 `/nsmf-pdusession/v1` 由部署层终止；SR-011 §5.1 L73 的同构网关要求。 |

**明确结论：** 既有插件就是 TS 29.502 UpdateSMContext ingress 的正式所有者；不存在“需要另建产品适配器”的契约依据。若有人提出独立 adapter，将同时违反 F06 §4.1（唯一 Event 映射权威）、§3（EC04 职责）与 SR-009 §2（Plugin/Host 边界），并制造第二套分类器。因此 §4 的计划按“既有插件 + Host 产品语义补齐”组织，不定义第二适配器。

### 1.2 关键引用落点

- **F06 §4.1（规范性）**：`docs/设计说明书/F06-业务接入与集成/业务接入与OpenAMSM集成设计说明书.md`
  - L18：EC04 负责 SBI ingress、Event normalization、multipart/Content-ID、binary staging、response Delivery。
  - L50-66：EC04 目标职责与非职责；L66 明确共享 `UpdateSmContext` 只调用 T0 narrow 5GSM classifier 并映射规范化 Event。
  - L84-104：三个 eventType、payload、discriminator、slots 的冻结映射；L94 给出 T0 头分类规则；L102 明确 `responseChannelId` 是 Plugin 本地 live-stream handle；L104 明确 “Continuation 由 Host-owned pending index 依据受信 peer、operationId、smContextRef 和 discriminator 查找；无匹配或多重匹配时拒绝，不创建新 Run”。
  - L137-141：三个 eventType 的 required/discriminator 封闭形状；L147-152：`n2.request` 可选、N2/Ext1 与 Content-ID 配对、未知/非 completion 拒绝；L154-164：continuation 双路单 Event。
  - L407：若 ingress 无法仅凭可用字段构造完整合法 Skill 输入，**必须登记 EC04/作者契约缺口并停止该场景，禁止 Host 补造默认值或偷偷做完整解码**——这是 §3.4 阻塞的直接设计依据。
- **SR-009**：`docs/SR/SR-009-OpenAMSM SBI 事件插件与二进制产物交接.md`
  - L27-35：范围（SBI HTTP/2 ingress、multipart/Content-ID、Event 发布、Delivery 编码；Classifier 分类；Host Resolver/Continuation 负责选择/恢复；Plugin 不持有 Run/continuation state）。
  - L45-52：依赖与门槛（设计归 F03/F05/F06；实施在 plugin 仓；Next Host/系统验收分离）。
  - L69-85（AC-009-04/§5.1）：0xC9/0xD1/0xD4 与三种 N2 completion 的固定映射；L85 明确 Host-owned pending index、原 Run/generation/releaseTxn 匹配归 Host/Owner，Plugin 不接收/发送 Run ID。
  - L98-104：实施仓 `ca-openamsm-plugin`，PR #7 merge `c821f4e`；AC-009-04 生产 classifier 模块 PASS，但 **Next Host/Host obligation/真实系统 E2E 仍 NOT_RUN**。
- **SR-010**：L144-150（§8，T0 ingress 归 Plugin、T1 由 Resolver 选择、T4 continuation 只恢复原 Run 并核对 generation/PSI/PTI/N2 type）。
- **SR-011**：L28-35（组合验收范围：Host+Plugin+Skill+代码工具）；L57-62（AC-011-01～06；L60 AC-011-04 要求同 Run/同 generation/releaseTxn/正确 SUPI/PSI，旧代际返回 `STALE_SM_CONTEXT`；L61 AC-011-05 Host 三元 obligation 正反例，Plugin 不能验证 opaque obligation）。
- **F03 §6**：`docs/设计说明书/F03-Plugin平台/Plugin平台设计说明书.md` L78-93（`ingress.event` / `ingress.ack` / `delivery.dispatch` / `delivery.result` 的唯一 IPC 路径；L93 身份不得互相替代）。
- **验收基线**：`docs/验收与实施/演示验收基线.md` L238（OM-03 Event 映射由 Event Plugin 做；共享 UpdateSMContext 只提取最小 NAS discriminator）、L250（OM-15 最小分类器）。
- **实施路线**：`docs/验收与实施/实施路线与阶段门槛.md` L132（Plugin 只提取最小 discriminator，不在 Plugin 里选 Skill）。
- **插件实现证据（c821f4e0）**：
  - `plugin.yaml` L14-54：三个 input event declaration（`nsmf.update-sm-context` L30-43：`n1.request required: true`、`n2.request`/`n2Ext1.request` 可选；continuation L44-54：`n1.confirmation`/`n2.confirmation` 均可选）；L56-79：三个 eventType 的 delivery responseSchema/输出 slots。**manifest 里没有 `contextProjection` 字段**（冻结包不能携带 Host 投影声明，见 §3.2 G6）。
  - `internal/sbi/request.go` L78-140：`ParseRequest`/`parseTarget`（`/sm-contexts` Create、`/sm-contexts/{ref}/modify` Update；`smContextRef` 来自 path，校验非空/长度/控制字符）；L202-275：`n1SmMsg`/`n2SmInfo`/`n2SmInfoExt1` Content-ID 引用解析与未引用 part 拒绝。
  - `internal/event/mapping.go` L162-299：`normalizeUpdate`；L244-274 0xD4/continuation；L275-295 0xC9/0xD1 新操作；L301-364 continuation artifact 一一对应校验。
  - `internal/event/t0.go` L37-69：`ClientToolsClassifier` 委托 `ca-client-tools v1.3.0 nas5gsm.ClassifyMessageType`，0xC9/0xD1/0xD4 映射与 fail-closed。
  - `internal/plugin/ingress.go` L68-166：每个 live HTTP/2 stream 注册 waiter（L87 `Register`），staging（L69-85），`externalRequestId` 从配置 header 读取（L101-106），发 `ingress.event`（L117），等 `ingress.ack`（L124-152），再等 `delivery.dispatch` 或 30s `DELIVERY_TIMEOUT`（L154-166）。L172-219：只写 Host 提供的 status/headers/body/artifacts，不生成 Location/业务字段。
  - `internal/delivery/delivery.go` L204-303：waiter/registry，`Claim(channelID,eventType)` 要求 eventType 匹配（L290-303）。
  - `internal/plugin/handlers.go` L89-120：`delivery.dispatch` 路由到 live stream，`delivery.result` 精确回显 `deliveryId`；L123-163 结果白名单。
  - `internal/plugin/plugin.go` L169-184：`host.initialize` 时启动 SBI listener。
  - `internal/plugin/e2e_test.go` L297-344：**生产 classifier** 的 0xC9 update end-to-end（eventType/payload/smContextRef/2 个 artifact/ack→dispatch 200）；L346-418：同一 live stream 上先 update 再 continuation（N2 `PDU_RES_SETUP_RSP`）的 ingress→dispatch→HTTP 204；L682-816：并发 streams 隔离、retry 独立 channel；L441-659：未知/错误 channel、缺 obligation/deliveryId、取消等负例。
  - `internal/plugin/composite_mockamf_test.go` L39-41：明确 “compositeScenario drives only the Create path … positive Update/continuation composite is deliberately out of scope”；L42-54 只有 create scenario。**即：插件没有“真实 Mock-AMF UpdateSMContext”组合用例**（L39-41 的注释“Update classification is BLOCKED_EXTERNAL_INPUT”已过时，见 §1.3）。

### 1.3 文档不明确/矛盾清单（精确列出）

归属本身在 SR-009/SR-010/SR-011/F06 之间**一致**：ingress 归 EC04 插件，continuation/Run/obligation 归 Next Host。以下是不影响归属裁决、但影响“状态引用”的文档矛盾/漂移，必须逐条登记：

1. **F06 §10“当前实现审计”过期。** F06 v0.3.20 文件 L367 仍写
   `ca-openamsm-plugin` main `eb83c8f` “仍仅历史 README；设计 PR #1 OPEN … 实现 PR #3 OPEN/未合并 …
   **MODULE_IMPLEMENTED_CANDIDATE / NOT_MERGED**”，并把生产 T0 classifier 与真实 NF E2E 列为未验收；
   而 SR-009 v0.2.26 L48-49、L98-104 与 §6 表已登记 PR #7 MERGED、
   merge `c821f4e`、生产 classifier 模块绑定与双平台 CI PASS。**结论：状态引用以 SR-009 与
   plugin main `c821f4e` 为准，F06 §10 该行不得再引用。**
2. **设计版本漂移。** F06 文件头是 v0.3.20（L4），SR-009 正文引用 F06 v0.3.19（L11、L61、L69），
   SR-011 引用 F06 v0.3.18（L12）。SR-009/SR-011 尚未刷新到 v0.3.20；这需要在下次 SR 修订时同步，
   不改变 §1.1 的语义裁决。
3. **插件测试注释过期。** `internal/plugin/composite_mockamf_test.go` L39-41 说生产二进制
   Update 分类 `BLOCKED_EXTERNAL_INPUT`、Update composite 不在范围；但 `cmd/openamsm-plugin/main.go`
   L17 与 `internal/event/t0.go` L37-69 已绑定 `ca-client-tools v1.3.0` 生产 classifier。
   该注释是事实性过期文本，且**没有**补上真实 Mock-AMF Update composite 用例——见 §2.3、§5。
4. **“每个 callback 自己的响应义务”与当前 Host 失败路径的潜在冲突（设计 vs 实现的矛盾点，需在实施时确认）。**
   F06 §4.1 L102/L104 与 SR-009 §2 L35 要求 “当前 HTTP callback 的 response obligation 与原 Run 的执行身份分开管理”，
   即每个 callback 都应有自己的 response；
   但 Host 现在对 continuation 失败/重复直接在 Resolver 或 Host 层抛错（`host_ingress.py` L1404-1522），
   Manager 回 `rejected` ack（`manager.py` L1050-1077），插件于是把该 callback 写成 HTTP 400/409 诊断
   （`ingress.go` L124-152），**不是 Host 交付的响应**；重复 Event 甚至在 Manager 就被
   `duplicate_attached` 短路、不调用 Host、不产生 delivery（`manager.py` L977-1014）。
   这与“callback 的独立响应义务”字面不一致，属于本轮必须点名的设计/实现缺口（§3.2 G4）。

---

## 2. 当前证据边界

### 2.1 Create 腿：真实插件 ingress 已证明，但响应/关联仍带部署 double

- 真实实验包 `artifacts/acceptance/20261209-sr010-lifecycle-full/README.md` L11-17 的逐腿表：
  Create 腿 = `establish-pdu-session-mas` “via the real OpenAMSM plugin ingress”，Host PASS、
  13/13 receipt `TERMINAL/COMMITTED`；更细的 `artifacts/acceptance/20261209-sr010-create-full/README.md`
  L21-30 记录 real Mock AMF `PostSmContexts` → 插件 h2c SBI → `nsmf.create-sm-context` →
  Host/Resolver/Runner → parked `SSM.SIGNAL_UE_AN` 被真实 AMF `UpdateSMContext` continuation 恢复。
- 但是同两个 README 的 “Doubled / adapted” 段（create-full L49-70；lifecycle L71-100）明确：
  `RunPolicy.response_for`、`when`/selection/predicates、permissive admission、
  **“SBI create early-ack/update relay”** 都是 labelled double/部署适配；
  Create 的 201 响应不是 Host 真实交付，而是 `SbiGateway._create` 的 early-ack 投影
  （`scripts/e2e/m2_host_create_full.py` L1128-1141 docstring、L1179-1241 实装：
  先给 AMF 201+Location，再异步把同字节转发给插件，且 L1207 注入 `x-ca-request-id` = create 的 external id）。
- Update continuation 腿虽然走真实插件，但 SbiGateway 在转发前**把 AMF 自己的 `X-CA-Request-Id` 覆盖成 create 的 id**
  （`m2_host_create_full.py` L1304-1318），Host 才能用 `(ingress_id, external_request_id)` 找到 create 的 waiting Run。
  这正是 `docs/sr-010-m2-host-create-ingress.md` L522-531 记录的接线要求：
  “the continuation Event must carry the create Event’s correlation id so the Resolver resolves the same Run”。
  **即：插件路径真实，外部 id 关联是 harness 注入的**，不是产品 pending index。
- 另外 L1128-1141 自述 “Create is forwarded to the real plugin SBI listener and *early-acknowledged* …
  because the Host Run parks at `signal_access` before it can deliver a terminal create response.”
  即 Host 对“parked Run 的原请求响应”本身也没有产品解（见 §3.2 G4）。

### 2.2 Modify/Release 腿：纯 harness facade，不是产品 ingress

- Modify：`scripts/e2e/m2_host_modify_live.py` L807-811 自述
  “Harness h2c UpdateSMContext facade (**not product code**)”；
  `facade_main` L853-966 自己解析 multipart（L814-850）、自己读 N1 message type 判 `0xC9`/`0xCC`/`PDU_RES_MOD_RSP`
  （L895-915），在 HTTP handler 里直接调用 `run_batch(args)`（L927）**同步驱动 Host Runner**，
  并把 `200/204` 返回给 AMF（L932、L938）；0xCC / N2 modify response 仅计数返回 204，不进入 Host。
  Skill 业务上下文来自 CLI（L1167-1181：`request.supi/pduSessionId/entryKind/qosTarget` 全部由参数给定；
  L1242-1247 `bound_inputs` 同源），**不是**从 UpdateSMContext 事件投影。
- Release：`scripts/e2e/m2_host_release_live.py` L2-23 自述
  “minimal h2c Nsmf UpdateSMContext **test facade** (harness component, not product code, not a second runtime)”；
  `Mock AMF --UpdateSMContext(0xD1)--> facade --> Host Procedure`，facade 还把 Owner 真实构建的
  N1 0xD3 + N2 `PDU_RES_REL_CMD` 直接返回给 Mock AMF（L11-15）。
- 编排：`scripts/e2e/run-lifecycle-full.sh` L8-17 明确三条腿分别是
  create=`m2_host_create_full.py`，modify=`m2_host_modify_live.py --facade-listen`，
  release=`m2_host_release_live.py`；L565-590 让 modify facade 绑定 `GATEWAY=127.0.0.1:18094`
  ——**即 Mock AMF 的 `nsmfApiRoot` 所指向、本应由产品 ingress 监听的那个地址**。
  这正是 Issue #225 指出的 “facade masquerading as product” 的位置：地址像产品，进程不是产品。
- 结论：Modify/Release 的 N1/N2 字节、Owner 收据、PFCP 52/53、54/55 都是真实实验证据
  （lifecycle README L11-17、L60-81），但 **ingress/continuation/response 全部由 harness 顶替**，
  对 Issue #225 只构成“业务层已可信”的背景，不构成产品 ingress 证据。

### 2.3 Host/插件侧当前代码事实（决定可行性的硬边界）

1. **插件侧完全就绪，且不需要改动。**
   - 真实 Mock-AMF 的 `UpdateSMContext` 请求打到插件 `POST /sm-contexts/{ref}/modify`
     → `sbi.ParseRequest` → `event.Normalize` → 生产 classifier 判 0xC9/0xD1/0xD4/N2 completion
     → 每 stream 注册 waiter → `ingress.event`；Host ack 后等待 `delivery.dispatch`，收到即写回 live
     HTTP/2 流并回 `delivery.result`（`ingress.go` L68-166、`handlers.go` L89-120）。
     **插件不要求 Host 预注册任何东西**；它只要求 Host 对同一 `responseChannelId`+`eventType` 交付一次 response
     （`delivery.Registry.Claim` L290-303），否则 30s 后 `DELIVERY_TIMEOUT`（`ingress.go` L162-165）。
   - 证据：`internal/plugin/e2e_test.go` L297-344（生产 classifier 的 0xC9 update 全链路）、
     L346-418（同一 live stream 上 update 后再 continuation，N2 completion → 204）；
     L682-816 并发/重试隔离；负例 L441-659。**模块级已证明插件能对 0xC9 与 continuation 各发一个 Event 并各交付一个响应。**
   - 缺口仅在外部仓测试覆盖：没有真实 Mock-AMF 的 Update composite（`composite_mockamf_test.go` L39-54 只有 create）。
2. **Host 把 update 基类误配置成“执行前等待”。**
   - `host_ingress.py` L1172-1188：由声明的 `*.continuation` 反推 continuable 基类——
     `nsmf.update-sm-context.continuation` → base `nsmf.update-sm-context`。
   - `host_ingress.py` L1392-1393：命中 `_continuable_event_types` 的**新 Event 只 `_open_waiting_run`，
     不执行 Procedure、不 dispatch、不产生 response**。
   - 因此一旦部署声明 `continuation_event_types=("nsmf.update-sm-context.continuation",)`
     （要支持 update continuation 就必须声明），**真实 0xC9/0xD1 新请求会被挂起为 WAITING**，
     插件在 30s 后 `DELIVERY_TIMEOUT`，AMF 收到 504；Modify/Release 不可能执行。
     Create 不受影响，因为它的基类名不是 update。
   - 复现性证据：`tests/test_host_ingress.py` L3080-3107 的 `_waiting_composition` 就是在
     `continuation_event_types=(CONTINUATION_EVENT,)` 下发送 `UPDATE_EVENT`，断言 “`waiting_result` = WAITING /
     `executions=()` / `driver.calls=[]` / `waiting_run_ids` 长度 1”；L1762-1787 断言 continuation 无原 Run 时
     `RESOLVER_CONTINUATION_NOT_FOUND`。**没有任何测试断言 UPDATE_EVENT 会被执行。**
3. **continuation 关联只按 `(ingress_id, externalRequestId|eventId)`。**
   - `host_ingress.py` L1404-1428 查找 `_waiting_by_correlation[(event.ingress_id, correlation_id)]`；
     L1680-1716 用同一 key 构造 `ContinuationRequest`；L1720-1767 在开等待时写入该索引。
   - Resolver 侧 `skills/resolver.py` L1377-1406 同样只按 `(protocol_identity, correlation_id)`；
     L1422-1426 Run 已结束 → `CONTINUATION_RUN_ENDED`；L1427-1431 `wait_position is None` → `CONTINUATION_NOT_WAITING`；
     L1433-1451 身份不匹配 → `CONTINUATION_IDENTITY_MISMATCH`；L1453-1462 Wait 已消费 → `CONTINUATION_STALE`。
   - **Host 代码里没有任何 `smContextRef` / peer / operationId / discriminator 级 pending index**
     （`grep smContextRef src/ca_agent_next` 只命中 Owner scope / Provider invocation 字段，ingress 模块没有）。
     这与 F06 §4.1 L104、SR-009 §5.1 L85 的规范性要求直接冲突。
   - 真实 Mock-AMF 对**每个新逻辑 UpdateSMContext 都生成新的 `X-CA-Request-Id`**，只有显式重试才复用
     （env-5gc-sim `internal/mockamf/request_identity.go` L306-340）；因此 Modify 的 0xC9、之后的 0xCC、
     N2 mod rsp、Release 的 0xD1/0xD4/N2 rel rsp **各自是不同 id**，不可能靠 externalRequestId 关联回原 Run。
     create 腿能工作是因为 harness 覆盖了 header（§2.1）。
4. **Resolver 的 wait position 只在选 Run 时绑定，没有运行中 arm-wait 的 API。**
   - `resolver.py` L1254-1317 `_bind` 从 `RunFacts.wait_position` 取值；`host_ingress.py` L758-805
     `_AssuranceRunFacts` 只对 `continuable_event_types | mutation_continuation.keys()` 返回 wait position，
     且 `host_ingress.py` L1264-1275 在构造时就固定这个集合。
   - 所以即使把 update 从“执行前等待”改成“执行”，只要它不在该集合里，park 之后
     `resolve_continuation` 会因 `wait_position is None` 返回 `CONTINUATION_NOT_WAITING`（L1427-1431）。
     **要同时做到“update 新事件执行”与“update Run 可被 continuation 恢复”，必须把两个概念解耦**
     （见 §4 P1/P2）。
5. **parked Run 不保留原请求的 response channel/obligation。**
   - `_WaitingRun`（L899-917）只有 `run/host_result/created_at/parked`；`_ParkedExecution`（L874-896）
     也没有原 ingress 的 `response_channel_id`/obligation。park 时 `execution.response=None`
     （L1897-1902），resume 时用**continuation 自己的** channel 生成响应（L1651-1670）。
   - 结果：如果产品直接走插件，Modify/Release 的原 `UpdateSMContext` HTTP 流在 park 后无人交付
     （插件 30s `DELIVERY_TIMEOUT`），这正是 harness 必须用 facade 同步跑完/或用 early ack 的原因。
6. **每个 callback 的独立响应义务没有实现（见 §1.3 第 4 条）。**
   - 失败/重复 continuation 在 Resolver 或 Host 层抛错 → Manager `rejected` ack → 插件写 400/409；
     `manager.py` L977-1014 对同 `eventId` 重复直接 `duplicate_attached`/`conflict` 短路，
     不调用 Host、不产生 delivery。
   - 对真实 AMF 的 0xCC/N2 completion/0xD4 回调，这会导致：**要么错误码，要么 504**，而不是“该 callback 自己的 204/200 响应”。
     F06 §4.1 L102/L104 与 SR-009 §2 L35 要求 callback 的响应义务独立管理。
7. **产品没有 delivery pump。** `AgentHost.deliver_pending` 只被 harness 显式调用
   （`m2_host_create_ingress.py` L1676、`m2_host_create_full.py` L1959-1979 的线程循环），
   产品组合里没有“ingress 返回后自动 drain pending”的服务循环；插件请求会一直等到超时。
   Host 注释（L2065-2074）明确要求 composition 在 Manager ingress 回调返回后调用，这不是 bug，
   但产品侧必须有对应组件（§4 P5）。
8. **没有 `STALE_SM_CONTEXT`。** SR-011 AC-011-04 L60 要求旧 generation/旧 listener 回调返回
   `STALE_SM_CONTEXT`；Host 代码只有 `AGENT_HOST_CATALOG_GENERATION_CHANGED`（L230）
   与 Resolver 的 `CONTINUATION_STALE`（仅表示 Wait 已消费，不是 session generation），
   没有按 SM context/session generation 判定 stale 的产品语义。

---

## 3. 可行性分析：Modify/Release 走真实插件的机制、缺口与结论

### 3.1 机制上插件侧怎么走（已验证，不是设想）

真实 Mock-AMF 发送 `POST /nsmf-pdusession/v1/sm-contexts/{smContextRef}/modify`，部署层只做路径前缀终止
（把 `/nsmf-pdusession/v1` 去掉）后原样转发到插件 listener 根路径 `/sm-contexts/{ref}/modify`：

1. 插件解析 multipart（JSON `SmContextUpdateData` + N1 `0xC9`/`0xD1` + 可选 N2），按 Content-ID 绑定
   `n1.request` / `n2.request`（`sbi/request.go` L78-275）；生产 classifier 判 0xC9/0xD1/0xD4/N2 completion
   （`t0.go` L37-69、`mapping.go` L162-298）；
2. 插件 staging 原始字节后发 `ingress.event`（`ingress.go` L68-122），并在**当前 HTTP/2 stream** 上等 ack；
3. Host 必须接受 Event、完成解析/执行，并最终产生同 `responseChannelId`、同 `eventType` 的
   `delivery.dispatch`（含 status/body/artifacts），插件才写回 live 流并回 `delivery.result`（`handlers.go` L89-120）；
4. 若 Host 在 `handle_event` 内执行到 Owner parked（Modify/Release 的 N1/N2 completion 尚未到达），Host 当前会返回
   WAITING 且**没有** response → 插件 504；后续 AMF completion 到达时是新的 `nsmf.update-sm-context.continuation`
   Event（新 stream、新 responseChannelId），Host 必须按 pending index 恢复**原 Run**，并把这次 callback 的响应
   写回它自己的 stream（不是原 stream）。
5. 因此“Modify/Release 走真实插件”需要 Host 同时具备：
   **可执行的新 update Event + 可用的 pending continuation index + parked 原请求响应保留 + 每 callback 独立响应 + 产品 delivery pump**。
   插件不需要任何修改（也不允许修改本仓外围的插件仓）。

### 3.2 Host 侧缺口逐项（G1～G7）

| 编号 | 缺口 | 代码落点 | 能否仅在本仓修 |
|---|---|---|---|
| **G1** | 声明 update continuation 会把新 `nsmf.update-sm-context` 误当“执行前等待”，导致 Modify/Release 永不执行 | `host_ingress.py` L1172-1188（推导）、L1392-1393（`_open_waiting_run`）、L1264-1275（RunFacts 集合） | **可以**（业务无关配置解耦） |
| **G2** | Resolver 只在选 Run 时绑定 `wait_position`，执行中 park 的 update Run 无法被 continuation 恢复 | `resolver.py` L1254-1317、L1427-1431；`host_ingress.py` L758-805 | **可以**（新增 `open_wait`/`arm_wait` 或显式 wait-bind 集合） |
| **G3** | continuation 只按 `externalRequestId/eventId` 关联；缺 F06 pending index（peer/operationId/smContextRef/discriminator），缺 wrong-session/multi-match/stale 语义 | `host_ingress.py` L1404-1428、L1680-1716、L1720-1767；`resolver.py` L1377-1462 | **可以**（Host-owned 索引 + 新稳定错误码；关联键来源需部署声明） |
| **G4** | parked Run 不保留原请求 channel/obligation；每个 callback 的独立响应义务未实现；失败/重复直接 4xx/504 | `host_ingress.py` L874-917、L1651-1670、L1897-1902；`manager.py` L977-1014、L1046-1087 | **可以**（保留原 obligation + 为每次 callback 建独立 obligation/response） |
| **G5** | 产品没有 delivery pump；pending response 只由 harness 显式 drain | `host_ingress.py` L2065-2074；harness L1676/L1959-1979 | **可以**（产品组合/服务循环，属于本仓 composition） |
| **G6** | **规范化 update payload 不含 Modify/Release Skill 的业务上下文**：Skill 需要 `supi,pduSessionId,entryKind,requestKind,qosTarget`（Modify，见 `tests/e2e/artifacts/ca-sl-1.6.0/modify-pdu-session-mas/.../request-schema/g4/root.json`）或 `supi,pduSessionId,pti,trigger,entryKind,requestKind`（Release，同目录 release root.json），而插件 payload 只有 `{operationId,smContextRef,request,discriminator}`，`request` 仅 `n1SmMsg/n2SmInfo` 的 Content-ID 引用与 `n2SmInfoType`（插件 fixture `update-modify-0xc9-n1-n2/request.json`）；Host 的 declarative `contextProjection` 只能从 payload JSON Pointer 取字段/常量，**没有可映射来源**。F06 L407 明确禁止 Host 补造；0xC9/0xD1 Codec READ profile 与 compiled `when` 运行时未发布（F06 §6 L293、§13.2 L447；`docs/sr-010-m2-host-create-ingress.md` L208-212、L532-537）。 | payload/投影侧；artifacts 与 Codec 在外部 | **不可以**（需 F06/作者契约 + Codec/Provider/Owner 发布） |
| **G7** | 插件没有真实 Mock-AMF Update composite；`composite_mockamf_test.go` L39-41 注释过期；只有 test-Host 的 update/continuation 模块测试（`e2e_test.go` L297-418） | 外部 plugin 仓 | **本仓不可改**（且不是产品阻塞；可作为后续外部证据） |

补充说明 G6 的两层细节：

- **投影不足。** 插件 manifest 没有 `contextProjection` 字段（`plugin.yaml` L14-54），
  Host 允许把它作为部署数据挂在 `contextProjections.<plugin id>.<event type>`（M2 note L163-181；
  `host_ingress.py` L1203-1212），
  但投影的 source 只能是 RFC 6901 pointer（`host_ingress.py` L388-432）。update payload 里可取的只有
  `/operationId`、`/smContextRef`、`/request/n1SmMsg/contentId`、`/request/n2SmInfo/contentId`、
  `/request/n2SmInfoType`、`/discriminator/n1MessageType`；`supi`、`pduSessionId`、`qosTarget`、`pti`、`trigger`
  **都不存在**。`smContextRef` 本身只是 SBI token，Host 没有 session 注册表把它映射成 SUPI/PSI（§2.3 第 3 条）。
- **选择也不足。** 即使这些字段存在，`nsmf.update-sm-context` 一个 eventType 同时服务 Modify/Release 两个 Skill；
  真实 `/2` artifacts 都带 `when.checked.pb`（`.../modify-pdu-session-mas/compiled/`、`release-.../compiled/`），
  而官方 CheckedExpr/CEL 运行时未安装（M2 note L208-212、L532-537），Resolver 无法用 `when` 在精确候选集内消歧；
  两个 Skill 的 requestSchema 又都要求不同业务键，无法只靠 wrapper 区分。按 F06 §11 L374-375 的验收门槛，
  Modify/Release 各自要有“规范 Event fixture、Skill 选择和完整 Owner callable 路径”，当前不成立。

### 3.3 回答任务中的具体问题

- **新的 `nsmf.update-sm-context` Event 在 create Run goal-pass 之后能否经产品路径选中 Modify Skill？**
  **当前不能**，且有三重独立原因：
  (a) 当前 wiring 会把它挂成 WAITING 不执行（G1）；
  (b) 若强行改执行，Resolver 的 requestSchema 资格会因缺 `supi/pduSessionId/entryKind/qosTarget`
      拒绝（G6），且 create Run 结束并不妨碍新建 Run（新 EventId + 新 Mock-AMF request id，`_runs_by_correlation`
      不冲突），也就是说“fresh Run selection”本身没问题，**问题在上下文与选择能力**；
  (c) Modify 与 Release 共享同一 eventType，缺 discriminator-aware 的 `when`/schema 选择（G6 第二层）。
- **`.continuation` 是否要求 waiting Run？** 是。`resolve_continuation` 要求原 Run 在 `_runs_by_correlation` 中、
  未 ended、`wait_position is not None`、未被消费、身份逐项匹配（`resolver.py` L1397-1462）。
  `_handle_continuation` 会优先用 Host waiting index 取原 Run 快照（L1419-1428）；未命中时它仍把请求交给 Resolver
  （快照事实为 `unknown`），由 Resolver 以 `CONTINUATION_NOT_FOUND` / `CONTINUATION_IDENTITY_MISMATCH` 等拒绝，
  **绝不新建 Run**。
- **插件是否要求 Host 为同一 stream 注册 live delivery waiter？** 不要求。waiter 在插件进程内、
  由 `handleIngress` 按本次 ingress 创建（`ingress.go` L87-99）；Host 只需要在收到 `ingress.event` 后，
  针对该 Event 的 `responseChannelId`+`eventType` 交付一次 `delivery.dispatch`。
  对 parked Run，原 stream 的 dispatch 必须在 Run 恢复后补发（G4），否则插件 30s 超时。
- **create Run 结束后 Modify 是否需要新 Run 选择？** 是。Create goal-pass 后 Run 已 `complete_run`，
  新的 0xC9 是独立逻辑操作（新 EventId、新 peer request id），必须 `resolve_new_event` 产生新 Run；
  update 的 continuation 恢复的是该 **Modify/Release 自己** 的 parked Run，而不是 create Run。
- **是否要新的泛化 continuation/waiting 机制或插件 manifest 绑定变更？**
  需要 Host 泛化机制（G1-G5），**不需要改插件 manifest**：`plugin.yaml` 已经声明三个 eventType、
  `n2.request` 可选、continuation 两个可选 confirmation slot 和对应 delivery response；
  `smContextRef`/discriminator 也已在 payload 中（`mapping.go` L101-106、L214-295）。
  需要的只是 Host 的 deployment 配置（`continuation_event_types`、`mutation_continuation_event_types`、
  `contextProjections`、插件 `externalRequestHeader`/`peerId`）与 Host 产品代码；
  **不需要 plugin 仓或 env-openamsm 改动**。
- **是否只改 harness/scripts？** 否。即使把 Mock-AMF 直连插件、去掉 facade，G1-G5 仍是
  `src/ca_agent_next/runtime/*` + `src/ca_agent_next/skills/resolver.py` 的产品代码缺口；
  G6 更是中心契约/外部资产缺口。**只改 harness 会把 504/绑定失败留在产品里，不满足 #225。**

### 3.4 可行性结论

- **“真实 Mock-AMF UpdateSMContext → 真实插件 ingress/delivery 契约 → 真实 Host 生命周期
  （accept、park、由 callback 恢复、各自响应、负例 fail-closed）”**：在**本仓**可实现
  （G1-G5 都是业务无关的 Host/Resolver/composition 改动），但需要新增产品代码与部署配置。
- **“Modify/Release 的真实产品业务路径（真实 Modify/Release Skill 绑定 → 真实 Owner commit）”**：
  **本仓不可独立完成**。精确阻塞是 G6：规范化 Update payload 缺 Skill 业务上下文 + 0xC9/0xD1
  Codec READ profile/Result Schema 未发布 + compiled `when` 运行时未发布 + 共享 eventType 的选择语义未定义。
  这需要 F06/SR 作者契约与 ca-client-tools/环境 Owner 的发布，属于**外部 BLOCKED**，不是本仓能绕过的。
- 因此本轮**不做实现**；§4 给出可执行且可验收的“本仓最小计划（条件式）”，并把 G6 标为停止条件。
  **完整 Plugin ingress 状态：`PARTIAL / NOT_RUN`。**

---

## 4. 最小实施计划（条件式）与精确阻塞

> 本轮**不实施**。以下计划按“只改 ca-agent-next 本仓、不碰 plugin/env-openamsm/上游”编写；
> 只有 P1-P5 + P6（labelled fixture 路径）可在本仓完成；P7 起受 G6 阻塞。

### 4.1 本仓可实施步骤（按顺序）

| 步骤 | 改动 | 关键文件/类 | 验收/证据 |
|---|---|---|---|
| **P1** 解耦“执行前等待”与“continuation 关联” | 把 `AgentHost` 的 waiting 配置拆成业务无关的两组：`pre_execution_wait_event_types`（本次部署为空）与 `wait_bind_event_types`（create/update 等可能 park 的基类）。默认值保持现有行为以不破坏回归；本部署显式声明 `pre_execution_wait_event_types=()`、`wait_bind_event_types={"nsmf.create-sm-context","nsmf.update-sm-context"}`。 | `src/ca_agent_next/runtime/host_ingress.py`（L1102-1275 构造、L758-805 `_AssuranceRunFacts`、L1392-1393 分支） | 单测：声明 update continuation 时，`nsmf.update-sm-context` 必须进入 `_run_bound_event`（dispatch 计数>0），不得只返回 WAITING；create 行为不变。 |
| **P2** Resolver 运行中 arm-wait | 新增 `SkillResolver.open_wait(run_id, wait_position)`（或等价）供 Host 在 MUTATION park 时把原 Run 的 wait position 置为 `host:continuation`；`complete_run` 语义不变；重复 arm/已 ended 必须 fail-closed。 | `src/ca_agent_next/skills/resolver.py`（L1254-1317、L1353-1375、L1377-1462）；`host_ingress.py` L1920-1968 `_open_parked_run` | 单测：update Run 执行→park→callback 恢复同一 Run；未 park 时 continuation → `CONTINUATION_NOT_WAITING`；ended 后 → `CONTINUATION_RUN_ENDED`；不重选 Skill、不新增 Run。 |
| **P3** Host-owned pending continuation index（F06 §4.1 L104） | 新增按 `(source.peerId, operationId, smContextRef)` + discriminator-family 的索引，指向 waiting/parked Run 与部署提供的关联键（`RunPlan` 增加业务无关的 `correlation_keys: Mapping[str,str]` 或等价端口，由部署从 Owner scope 提供 SUPI/PSI/sessionGeneration/smContextRef，Host 不解析 N1）。规则：唯一命中才恢复；零命中/多命中拒绝且不建 Run；discriminator 与 wait 原因兼容性校验（create wait 只接 N2 setup rsp；modify wait 接 0xCC/N2 mod rsp；release wait 接 0xD4/N2 rel rsp）；新增稳定码 `STALE_SM_CONTEXT`、`CONTINUATION_PENDING_AMBIGUOUS`。 | `host_ingress.py` L1404-1522、L1680-1767；`resolver.py` L1377-1462；`src/ca_agent_next/runtime/host_ingress.py` 错误码区 L188-250；`RunPlan` L571-587 | 负例测试见 §4.3；trace 记录命中键、RunId、Run generation、smContextRef、peer、discriminator；零 dispatch/submit。 |
| **P4** 原请求响应保留 + 每 callback 独立响应 | `_ParkedExecution`/`_WaitingRun` 保存**原 ingress** 的 `response_channel_id`/obligation（Host 内部记录，不下发插件）；Run 恢复成功后像 create 的 pending delivery 一样为原 channel 生成 response；同时每次 continuation callback 用自己的 channel 生成独立 response（成功 204/200，失败/重复/迟到也必须是 Host 交付的确定响应，例如 `204` no-op 或明确 SBI 错误体，而非插件 4xx/504）。把 `manager.py` 的 `duplicate_attached` 路径改为可重放已记录的 response obligation（或让 Host 处理同 event 重放）。 | `host_ingress.py` L874-943、L1649-1678、L1897-1902、L2065-2104；`plugins/manager.py` L977-1014、L1046-1087 | 两个 HTTP 流各有一次 `delivery.result=delivered`；重复/迟到 callback `mutation=0` 且收到 204；原 stream 不再 504；证据里分别记录 `deliveryId`/`responseChannelId`/`statusCode`。 |
| **P5** 产品 delivery pump | 在 Host composition（非 harness）提供“Manager ingress 回调返回后 drain pending”的服务循环/组件；不得在 Manager 回调内阻塞。 | 组合根（`runtime/demo_composition.py` 或新增 runtime service）+ `AgentHost.deliver_pending` | E2E 断言：不启动任何 harness delivery loop 时，插件仍收到 dispatch；harness 现有 loop 移除后回归仍绿。 |
| **P6** harness 去 facade（labelled fixture 业务层） | 让 Mock-AMF 的 `nsmfApiRoot` 直连 **插件 SBI listener**（或仅做无状态路径前缀 relay：不改 headers/body，不注入 `x-ca-request-id`，不 early ack）；删除 lifecycle 中 modify/release facade 路径；为“产品 ingress 传输层”验收使用 **labelled fixture Skill/Procedure**（requestSchema 接受 update wrapper，procedure 只做计数/确定性动作）并显式记录 `businessLayer=TEST_FIXTURE`，以免冒充真实 Modify/Release 业务 PASS。 | `scripts/e2e/m2_host_create_full.py`（L1128-1335 的 SbiGateway 语义）、`scripts/e2e/run-lifecycle-full.sh` L8-17/L565-590；新增 `scripts/e2e/m2_host_update_ingress.py`（若需要） | 证据区分表：`ingressPlugin=true / hostProduct=true / facade=false / businessLayer=TEST_FIXTURE`；插件进程是唯一 SBI listener；trace 中无 harness 注入的 correlation。 |
| **P7** 真实 Modify/Release 业务绑定 | 待 G6 解除后，用真实 `/2` artifacts + 正式 Codec READ + `when` 运行时，把 P3 的 `correlation_keys` 与真实上下文投影接上，跑真实 Owner COMMITTED。 | 外部资产 + 本仓绑定配置 | **本轮不做**（BLOCKED）。 |
| **P8** 文档/状态 | 更新 SR-009/SR-010/SR-011/F06 的状态与本分析文档，明确 `PARTIAL/NOT_RUN` 直到 P7 通过。 | `docs/SR/*`、F06、本文 | 状态不得提前提升。 |

### 4.2 证据字段（用它们区分“真实插件 ingress / 正式 adapter / harness-only”）

每次 update/continuation ingress 至少记录：

- 插件侧：`eventId`、`ingressId`（必须等于 `urn:connectionagent:plugin:openamsm`）、`eventType`、
  `source{protocol,peerId}`、`operationId`、`smContextRef`、`discriminator`、`artifacts[].slot/contentId/byteLength`、
  原始 N1/N2 `sha256`、`responseChannelId`、`delivery.result{deliveryId,disposition,statusCode}`；
- Host 侧：`runId`、Skill/Catalog generation、`waiting index key`（peer+smContextRef+discriminator）与命中结果、
  `parked originalInvocationId`、Owner `receiptId/phase/state/commit`、`deliveryId`/`responseObligationId`
  与当时的 `responseChannelId`、`mutation count`（重复/迟到必须为 0）；
- 拓扑侧：插件进程 pid + 唯一 SBI listener 地址；Mock-AMF 的 `nsmfApiRoot` 指向它；
  证据目录中**不存在** modify/release facade 进程；relay 若存在必须记录“未修改 headers/body、无 early ack、
  无 correlation 注入”的字节级 sha256 与 header 快照；
- 标签：`businessLayer=REAL_OWNER|REAL_SKILL_FIXTURE|TEST_FIXTURE`、`transport=PLUGIN_IPC|FACADE`。
  只要出现 `transport=FACADE` 或 `facade=true`，该条不能算 #225 产品 ingress 证据。

### 4.3 #225 要求的负例（实现后必须逐项有测试与证据）

| 负例 | 期望 fail-closed | 断言 |
|---|---|---|
| 错误 session（同 smContextRef 指向不同 SUPI/PSI/session generation） | `STALE_SM_CONTEXT` 或对应 session-mismatch 稳定码 | 不恢复原 Run、不 dispatch、mutation=0、错误流收到明确 SBI 响应 |
| 错误 correlation（continuation 的 peer/operationId/smContextRef/discriminator 不匹配任何 waiting entry） | 拒绝（`CONTINUATION_NOT_FOUND`/`CONTINUATION_IDENTITY_MISMATCH`） | 不新建 Run、不 dispatch |
| 多命中（同 smContextRef 两个 in-flight transaction A/B） | 拒绝（`CONTINUATION_PENDING_AMBIGUOUS`） | 两笔都不得误恢复；A/B 交错到达顺序无串单 |
| 重复（同 callback 同内容重试） | Host 幂等返回原结果且**交付该 callback 自己的 response** | 无第二次 mutation/dispatch；`delivery.result=delivered` |
| 迟到（Run 已 ended 后 callback 到达） | `CONTINUATION_RUN_ENDED` 或明确 no-op | 不唤醒 Run、不清理新 generation、该 callback 仍收到确定响应 |
| 缺/坏 artifact（continuation 无 confirmation descriptor / 槽位/类型不符 / Content-ID 不符 / bytes 被替换） | `CONTINUATION_ARTIFACT_MISSING`/`_MISMATCH`（插件侧）+ Host `INPUT_ARTIFACT_*`；Manager 字节复核 | 在 dispatch/submit 前拒绝；无 Owner 调用；证据记录字节 sha256 对比 |
| stale generation（旧 listener/generation 的回调） | `STALE_SM_CONTEXT` | 不清理新 Run、mutation=0；与新 generation 的回调可区分 |
| 双路 continuation（N1 0xD4 + N2 rel rsp 同请求） | 只发布一个 Event、只恢复一次 | 不重复确认、不重复清理 |

### 4.4 精确阻塞（无法仅在本仓完成的部分）

| 编号 | 阻塞 | 归属 | 解除条件 |
|---|---|---|---|
| **B1（=G6 上下文）** | `nsmf.update-sm-context` 的规范化 payload 没有 Modify/Release Skill 必需的业务输入（`supi,pduSessionId,entryKind,requestKind,qosTarget,pti,trigger`）；F06 L407 禁止 Host 补造。 | F06 中心设计 + ca-skills 作者契约（外部仓） | F06 发布明确的 normalize/投影/读取路径，并由作者契约冻结；或公开一个 Host 可用的“已签名 session binding”输入。 |
| **B2（=G6 解码/业务 READ）** | Modify 的 `qosTarget`（以及 Release 的 trigger/pti 业务语义）需要正式发布的 0xC9/0xD1 Codec READ profile + Result Schema + Owner 业务-only READ；F06 §6 L293、§13.2 L447 与 SR-011 AC-011-02 均仍 BLOCKED/NOT_RUN。 | ca-client-tools（SR-026）/ env-openamsm Owner（外部） | 正式 Release + Host/Provider catalog 核对通过；不得用 harness value-based 替代。 |
| **B3（=G6 选择）** | 同一 eventType 的两个 Skill 需要 compiled `when`（`when.checked.pb`）或 discriminator-aware schema 选择；官方 CheckedExpr/CEL 运行时未安装（M2 note L208-212、L532-537）。 | Next F02/Compiler 运行时（本仓但**未发布**，不在本轮授权） | 官方运行时可用且 Guide 明确 update 事件的选择语义。 |
| **B4（=G7 证据）** | 插件仓没有真实 Mock-AMF Update composite，且 `composite_mockamf_test.go` L39-41 注释过期。 | `ca-openamsm-plugin`（外部，本任务禁改） | 外部仓补 composite 测试并发布；可作为 #225 的补充证据，不是 Next 产品阻塞。 |
| **B5（授权）** | 本轮任务明确只读、不得改 plugin/env-openamsm/上游、不得实现。 | 任务边界 | 下一轮授权后进行 P1-P6，P7 待 B1-B3。 |

**在 B1-B3 解除前（“仍属 harness-only”的部分）：** 现有 lifecycle 实验里的 Modify/Release 真实 Owner 业务结果
（1/1 与 7/7 COMMITTED、PFCP 52/53、54/55、`/pdu-info` 变化）只能继续由
`m2_host_modify_live.py --facade-listen` / `m2_host_release_live.py` 提供，
它们在 #225 语义下是“业务可信的背景证据”，**不是**产品 ingress 证据；Create 腿的 SBI 201 early-ack
与 continuation 的 `X-CA-Request-Id` 注入同理仍属部署/harness 适配。只有 P1-P6 在真实 Mock-AMF +
真实插件 + 真实 Host 上跑通后，这部分才能改记产品 ingress；真实 Owner 业务 PASS 仍须等 P7。

**停止条件（实施时）：** 出现以下任一即停止，不得宣称产品 ingress PASS：
(1) 任何 N1/N2 绕过插件 ingress 直接注入 Runner（facade/direct Host internal call）；
(2) continuation 由 `externalRequestId` 人工注入而非 pending index 命中；
(3) 业务上下文由 CLI/常量/补造提供却标成 REAL；
(4) 重复/迟到 callback 产生 mutation 或错误流收到 504；
(5) 零命中/多命中仍恢复 Run。

### 4.5 本轮不实施声明

本轮（**本子代理**）仅新增本 Markdown 文件；**未修改任何代码、脚本、配置、测试或 plugin 仓/上游仓**；
未 commit/push/建分支/发 GitHub。§4 是下一轮的候选计划，不是已完成工作。
说明：本 worktree 与其他协作代理共享；`git status` 中除本文与 `.agent-tmp/` 外的未跟踪文件/已修改文件
（如 `docs/issue-222-*`、`docs/issue-223-*`、`scripts/e2e/lab/*provenance*`、
`scripts/e2e/lab/finalize-lifecycle-evidence.py`、`scripts/e2e/run-lifecycle-full.sh`）
不是本轮产物，本文未触碰它们。

---

## 5. Issue #225 验收条目逐项状态

> 编号为本文分析编号（Issue 正文未入库）。状态词：`DONE` / `IMPLEMENTABLE` / `PARTIAL` / `BLOCKED` / `NOT_RUN`。

| 编号 | #225 要求 | 当前状态 | 依据 | 下一步 |
|---|---|---|---|---|
| AC-225-01 | 裁决 TS 29.502 UpdateSMContext ingress 的归属（含 SR-009/010/011 引用） | **DONE** | §1.1/§1.2；F06 §1/§3/§4.1；SR-009 §2/§5.1；SR-010 §8；SR-011 §2/AC-011-05 | 在 SR/F06 下次修订同步版本漂移（§1.3） |
| AC-225-02 | Modify（N1 `0xC9`）真实 Mock-AMF 请求经既有插件 ingress/delivery 进入真实 Host 并执行 Modify 产品路径 | **BLOCKED / NOT_RUN** | §2.2 facade；§2.3 G1-G6；Modify 目前只有 facade 证据（lifecycle README L16、L89-96） | 先做 P1-P6（传输层可 IMPLEMENTABLE）；P7 待 B1-B3 |
| AC-225-03 | UE-requested Release（N1 `0xD1`）同上，且 N1 0xD3/N2 rel cmd 响应经插件交付 | **BLOCKED / NOT_RUN** | §2.2；release facade L2-23；G1-G6 | 同上（依赖 P1-P6 + B1-B3） |
| AC-225-04 | continuation（0xD4 / N2 completion）经插件恢复**原 Modify/Release Run** 且零重放 mutation | **BLOCKED / NOT_RUN** | §2.3 第 2-4 条；§3.3；SR-010 §8 L149；SR-011 AC-011-04 | P2/P3/P4 可 IMPLEMENTABLE；真实业务 P7 待 B1-B3 |
| AC-225-05 | 负例：错 session / 错 correlation / 重复/迟到 / 缺坏 artifact / stale generation | **PARTIAL（仅既有单侧覆盖）** | 已有 Host 单测覆盖部分 continuation 负例（`tests/test_host_ingress.py` L3231-3520 等）与插件负例（`e2e_test.go` L441-659）；但无 smContextRef/stale-session/每 callback 响应语义，且未在真实插件链上跑 | 随 P3/P4 一并实现并记录 |
| AC-225-06 | 不得以 facade/直接 Host 内部调用冒充产品 ingress | **PARTIAL** | 现有 lifecycle 证据已如实标注 facade（README L83-96、L114-120）；但产品路径尚不存在 | P6 去掉 facade + 证据字段（§4.2） |
| AC-225-07（Issue 要求 4） | 在真实产品 ingress 通过前，完整 Plugin ingress 状态保持 PARTIAL / NOT_RUN | **PARTIAL / NOT_RUN（HELD）** | 本轮正文 | 不得在 P7 前提升 |

**逐项小结：** 归属已裁决（DONE）；Host 传输/生命周期机制缺口属于本仓可实施的 IMPLEMENTABLE（P1-P5）；
真实 Modify/Release 业务绑定被 G6/B1-B3 阻塞（BLOCKED）；所有真实插件链上的 Modify/Release/continuation
证据目前 = NOT_RUN；**整体 Plugin ingress 完成度 = `PARTIAL / NOT_RUN`。**

---

## 6. 本轮结论与 evidence index

### 6.1 结论

1. **归属确定且唯一**：TS 29.502 UpdateSMContext ingress 归 `ca-openamsm-plugin`（EC04）；
   event mapping 由 F06 §4.1 冻结为 `nsmf.update-sm-context` / `nsmf.update-sm-context.continuation`；
   Host 只负责消费、选择/恢复、Run/obligation。**不设立第二产品 adapter。**
2. **插件侧无需改动**：update 0xC9/0xD1、continuation 0xD4/三 N2 completion、multipart/Content-ID、
   live-stream waiter、ack/dispatch/result 都已实现，并有模块级生产 classifier 与 update+continuation
   同 live stream 测试；缺的是真实 Mock-AMF Update composite（外部仓，非产品阻塞）。
3. **产品路径不可行于“只改 harness”**：G1-G5 是 `host_ingress.py`/`resolver.py`/product composition 的
   真实产品代码缺口（本仓可实施）；G6 是规范化 payload 业务上下文 + Codec profile + `when` 运行时的
   中心契约/外部资产缺口（不可由本仓绕过）。**因此真实 Modify/Release 产品 ingress 现在 = NOT_RUN / BLOCKED。**
4. **Create 腿的“真实插件”结论要限定**：Create 的请求 ingress 真实，但 SBI 201 是部署 early-ack double，
   create 的 continuation 关联是 harness 覆盖 `X-CA-Request-Id` 得到的；这不能作为 update pending index 的产品证据。
5. **状态必须保持 `PARTIAL / NOT_RUN`**，直到 P1-P6 在真实 Mock-AMF + 真实插件 + 真实 Host 上通过，
   且 P7 解除 B1-B3。
6. **本轮未写任何代码**；唯一新增文件是本文。

### 6.2 Evidence index（本文引用的仓库内证据）

| 主题 | 路径（相对本 worktree） | 关键位置 |
|---|---|---|
| 归属/映射设计 | `docs/设计说明书/F06-业务接入与集成/业务接入与OpenAMSM集成设计说明书.md` | L18、L50-66、L84-104、L137-152、L261-336、L407 |
| 插件 IPC/身份边界 | `docs/设计说明书/F03-Plugin平台/Plugin平台设计说明书.md` | L78-93 |
| Plugin ingress 需求 | `docs/SR/SR-009-OpenAMSM SBI 事件插件与二进制产物交接.md` | L27-35、L45-52、L69-85、L98-104 |
| T0/T1/T4 设计 | `docs/SR/SR-010-OpenAMSM 工具插件与按需编解码集成.md` | L141-151 |
| 真实生命周期验收 | `docs/SR/SR-011-真实 OpenAMSM 创建修改释放端到端验证.md` | L28-35、L57-62、L76 |
| M2 create ingress 证据/边界 | `docs/sr-010-m2-host-create-ingress.md` | L29-43、L264-271、L338-395、L397-491、L504-539、L566-573 |
| Create 真实实验 | `artifacts/acceptance/20261209-sr010-create-full/README.md` | L1-5、L21-30、L49-70 |
| 生命周期真实实验（含 facade 标注） | `artifacts/acceptance/20261209-sr010-lifecycle-full/README.md` | L11-17、L60-100、L114-120 |
| Host 代码 | `src/ca_agent_next/runtime/host_ingress.py` | L704-708、L758-805、L874-943、L1102-1275、L1319-1522、L1680-1767、L1843-1968、L2065-2104、L2108-2190 |
| Resolver 代码 | `src/ca_agent_next/skills/resolver.py` | L974-1015、L1254-1317、L1353-1375、L1377-1462 |
| Manager duplicate/ack | `src/ca_agent_next/plugins/manager.py` | L958-1014、L1046-1087 |
| 插件 SBI/分类/waiter/delivery | `.agent-tmp/issue225/plugin-c821f4e/…`（c821f4e0 只读解包；原仓路径 `ca-openamsm-plugin/`） | `plugin.yaml` L14-79；`internal/sbi/request.go` L78-275；`internal/event/mapping.go` L108-364；`internal/event/t0.go` L37-69；`internal/event/n2.go` L43-62；`internal/plugin/ingress.go` L68-219；`internal/delivery/delivery.go` L204-303；`internal/plugin/handlers.go` L89-163；`internal/plugin/plugin.go` L169-184；`cmd/openamsm-plugin/main.go` L17 |
| 插件模块证据 | 同上 | `internal/plugin/e2e_test.go` L297-344、L346-418、L682-816；`internal/plugin/composite_mockamf_test.go` L39-54 |
| Modify facade | `scripts/e2e/m2_host_modify_live.py` | L807-811、L853-966、L1012、L1167-1247 |
| Release facade | `scripts/e2e/m2_host_release_live.py` | L2-23、L736-745 |
| Create SBI gateway/early ack/update relay | `scripts/e2e/m2_host_create_full.py` | L1128-1141、L1179-1241、L1243-1335、L1904-1907、L1959-1979 |
| 生命周期编排/facade 地址 | `scripts/e2e/run-lifecycle-full.sh` | L8-17、L517-540、L565-590 |
| 真实 Mock-AMF 请求身份（外部只读） | `C:\Users\z00587616\Documents\ConnectionAgent\_env-5gc-sim\internal\mockamf\request_identity.go` | L306-340 |
| #225 负例既有覆盖 | `tests/test_host_ingress.py` | L1740-1787、L3080-3260、L3352-3520 |

### 6.3 复现与边界

- 本 worktree：`git -C _wt-create-ingress rev-parse HEAD` = `e7806ecd0264f1a93999b09a25086d49b47befaa`；
  本文新增 `docs/issue-225-update-sm-context-ingress-20261209.md`，scratch 在 `.agent-tmp/issue225/`。
  该 worktree 与其他协作代理共享，`git status` 中的其它未跟踪/已修改文件不属于本轮（见 §4.5）。
- Plugin 只读核查：`git -C ca-openamsm-plugin archive c821f4e0 | Expand-Archive` 到 `.agent-tmp/issue225/plugin-c821f4e`；
  原 plugin 仓工作树 `4f04b3f` 未被修改；未访问/修改 env-openamsm。
- 文档中的 SR/F06 版本号取自各文件头部；F06 与 SR 的版本漂移已在 §1.3 记录，不作为 §1 归属依据。
- 未运行任何会改变仓库状态的命令；未 commit/push/branch/PR。

**最终状态：** 归属 `DONE`；本仓传输/生命周期机制 `IMPLEMENTABLE`；真实 Modify/Release 产品 ingress
`BLOCKED / NOT_RUN`；**完整 Plugin ingress = `PARTIAL / NOT_RUN`（Issue #225 要求 4）**。
