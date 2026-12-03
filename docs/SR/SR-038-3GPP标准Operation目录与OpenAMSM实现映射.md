# SR-038：3GPP 标准 Operation / Capability Catalog、Schema Source Catalog 与 OpenAMSM 实现映射

> Demo 限制：本 SR 只定义可发布、可导入、可解析的目录与引用契约；不引入签名、Trust Registry、TLS/OAuth、安全准入、额外 Hash 校验或生产级安全体系。Git 源提交与既有 Git Blob 身份只用于来源追溯，不改变 Demo no-hash Artifact Channel。
> 文档类型：软件需求（SR）
> 文档版本：0.1.11
> 修订日期：2026-12-03
> 状态：DRAFT / 待独立设计评审；未授权目标仓实施、正式发布或产品验收
> 全局评审范围：继承根目录 Agent.md 的 review_scope。
> 本文局部非目标：本 SR 不修改 3GPP 原始 Schema、不修改已发布 MAS Owner 1.6.0、不实施 Publisher/Compiler/Skill Studio/Provider/Runtime，也不发布正式 Package。
> 上游：[IR-009](../IR/IR%20总登记册.md#ir-009)、[Issue #177](https://github.com/odango-chan/ca-agent-next/issues/177)
> 设计依据：[EC01.3GPP 公共 OpenAPI 原版引用与 Skill 分阶段消费](../设计说明书/EC01-3GPP公共Schema/3GPP公共Schema发布与Skill分阶段消费设计说明书.md)、[IR-009](../IR/IR%20总登记册.md#ir-009)
> 关联 SR：[SR-031](SR-031-3GPP公共Schema-only-Publisher.md)、[SR-025](SR-025-MAS%20Owner%20Interface%20Package%20Publisher.md)、[SR-026](SR-026-Codec公开工具发布.md)、[SR-027](SR-027-技能Bundle构建与发布.md)、[SR-029](SR-029-Capability-first-Skill作者接口与Callable一对一绑定.md)、[SR-010](SR-010-OpenAMSM%20工具插件与按需编解码集成.md)、[SR-013](SR-013-Compiler已检查when与发布产物.md)

## 1. 目标

建立两个独立、可相互引用的目录：

1. **Schema Source Catalog**：登记标准原始来源、OpenAMSM 实际使用来源、OpenAMSM 内部构建来源、CA 维护的派生/修订来源、MAS Owner Contract、Provider Codec Output 等独立发布族。每个来源族有独立 package identity、版本轴、来源锁和可见性；不得将不同来源或版本拼成一个包。
2. **Capability Catalog**：以 3GPP 标准 Operation 的精确引用作为标准能力身份；登记 OpenAMSM 的实现情况和 Agent 暴露情况。3GPP 未定义的业务能力由 OpenAMSM/MAS 以自己的命名空间和契约发布。

**核心规则：3GPP 是标准库。标准已定义的 Operation 不再复制成一个新的 `openamsm.*` Capability ID；OpenAMSM 实现它时，使用该 3GPP 标准引用作为 Skill-facing 的标准身份，并将实际实现绑定到该引用。3GPP 未定义、或语义并不等价于单一标准 Operation 的 OpenAMSM 业务扩展，才使用 Owner 自己发布的 Capability ID。**

这里的“标准 Operation 引用”不是声称 3GPP 定义了 CA-SL Capability 对象；它是 CA-SL/Compiler 可解析的、指向精确标准操作的外部标准引用。CA-SL Capability ↔ Callable 双向一对一规则继续约束真正发布的 CA-SL Callable 契约，不得把 3GPP Operation ↔ MAS Callable 强行规定为一对一。

## 2. 范围与非目标

### 2.1 范围

- Source Catalog 的来源族、package identity、版本轴、provenance、可见性与消费用途。
- 3GPP Standard Operation Catalog 的稳定引用身份、HTTP method/path 或 callback expression、OpenAPI JSON Pointer。
- OpenAMSM 实现状态与 Agent Runtime 暴露状态的分离。
- OpenAMSM/MAS 自有扩展 Capability 的登记规则。
- 对现有 MAS Owner 1.6.0 的 22/22 公共 Capability/Callable 进行逐项分类，保留既有发布身份。
- Compiler、Skill Studio、Provider/Runtime 对目录的引用与导入边界。

### 2.2 非目标

- 不修改 3GPP 原始 YAML、TS 文档、NAS Word 源或 NGAP ASN.1 源。
- 不重写或替代 SR-031 Source Bundle Publisher、SR-025 MAS Owner Publisher、SR-026 Codec Provider Publisher、SR-027 Skill Bundle Publisher 的实现职责。
- 不把 MAS 22 个业务 Callable 直接改名为 3GPP Operation。
- 不把 OpenAMSM 代码中存在 handler/builder 等同于 Agent 可调用。
- 不宣称 Compiler `/2`、Skill Studio、Runtime 或 5GC E2E 已通过。
- 不在本 SR 引入新的 CA-SL 旧版兼容、自动迁移或第二套 Resolver。

## 3. Schema Source Catalog

### 3.1 来源族必须独立登记和独立发布

| 来源族 | 来源/内容 | 版本轴 | 发布与消费规则 |
|---|---|---|---|
| 3GPP 标准原始来源 | 3GPP TS 规范版本及其标准 API/协议定义 | 3GPP Release、TS 版本 | 标准权威依据；不得把 OpenAMSM 产品版本当作 TS 版本 |
| OpenAMSM 标准 OpenAPI 来源 | OpenAMSM source snapshot 中 `standard/` 下原版 OAS3 YAML | OpenAMSM 产品版本、上游源码 commit、OpenAMSM 仓库 commit、TS 版本、OpenAPI `info.version` | 只发布原件和选定可达 refs；byte-for-byte；不得混入 `patched/`、`modified/` 或 CA overlay |
| OpenAMSM patched/build source | OpenAMSM 自己维护的 patch / patched source | OpenAMSM 产品版本、源码 commit、patch set | 单独登记；仅按明确用途供内部构建或审计，不得冒充 3GPP 原始 Schema |
| OpenAMSM modified/codegen input | `standard + patched` 经 OpenAMSM transform 产生的 `modified/` 输入 | OpenAMSM 产品版本、源码 commit、transform identity | 内部 build-only；不得当作标准原件或 Agent-facing Schema |
| CA-maintained overlay | CA 对上游问题的独立修订，例如 RATTYPE-001 | CA overlay 自有版本、原始 sourceRef、修订记录 | 独立 package ID / version / Source Lock；原件不变；明确标记 derived/maintained，不冒充 3GPP 官方版本 |
| MAS Owner Contract | `urn:openamsm:mas:tool-contracts` | Owner package version，与 OpenAMSM product version 分开 | 独立发布 ToolCatalog、CapabilityContracts、Evidence、Receipt/Proof 和 Schemas；不是 3GPP Schema 包 |
| Provider Codec Output | NAS/NGAP 解码后的结构化 Result Schema、Profile 与 Provider Binding | Provider/package version、消息 Profile、协议源版本 | 与 SBI binary slot 和 3GPP 原始 Schema 分开；必须由真实 Codec 输出契约和 Golden 支持 |

Source Catalog 是目录和来源索引，不把上述包合并成一个大包。包内的原件、派生文件、Owner Contract 和 Codec Output 必须保留各自 package identity、版本与来源关系。目录可以同时包含 public、private/internal、candidate 状态的记录，但必须明确标记 visibility 和 publicationState。

### 3.2 版本不得混用

至少分别记录：

- 3GPP TS specification version / Release；
- OpenAPI 文件自己的 `info.version`；
- OpenAMSM product version；
- OpenAMSM 上游源码 commit；
- `env-openamsm` 仓库中的 source snapshot commit；
- MAS Owner Contract package version；
- Provider/Interface Package version；
- CA overlay 自己的版本。

例如当前已核实样本：

| 项目 | 固定值 |
|---|---|
| OpenAMSM product baseline | 2.8.0 |
| OpenAMSM upstream archive commit | `c27e1761ae09957a474cc2b0208d227cde64aabf` |
| `env-openamsm` Owner package source commit | `989e064cc02d4851d1e334a226bbcfd37524d5a3` |
| MAS Owner package | `urn:openamsm:mas:tool-contracts` v`1.6.0` |
| Owner release tag | `owner-mas-1.6.0` |
| Owner package public surface | 22 Capability / 22 Callable；另有 1 internal-only Reconcile |

同一文件可以同时记录 TS 版本、OpenAPI `info.version` 和 OpenAMSM 来源版本；不得把它们折叠成一个含义不清的 `schemaVersion`。

### 3.3 当前已核实的 SBI Source 样本

当前 OpenAMSM `standard/` 树中，PostSmContexts 选定闭包为四份 OAS3 YAML / 102 个可达 Schema Component。以下文件在 `env-openamsm@owner-mas-1.6.0` 中逐一核对，Git Blob 与既有 IR-009 快照一致：

| 标准来源 | OpenAPI 文件 | 3GPP TS 版本 | OpenAPI `info.version` | Git Blob |
|---|---|---|---|---|
| Nsmf PDU Session | `TS29502_Nsmf_PDUSession.yaml` | TS 29.502 V19.5.0 | 1.4.0 | `3572be0315a782691ce8b5546b7bc1d5b22fcd64` |
| Common Data | `TS29571_CommonData.yaml` | TS 29.571 V19.6.0 | 1.6.1 | `e09e9bb4aef0cf24aee008da06b1ef0023475efb` |
| NRF NFManagement | `TS29510_Nnrf_NFManagement.yaml` | TS 29.510 V19.6.0 | 1.4.1 | `59d115ee6c7f4854aa123ad0c4ff7112fa879d73` |
| Namf Communication | `TS29518_Namf_Communication.yaml` | TS 29.518 V19.6.0 | 1.4.1 | `b695453dad07d1dd7b0d9a5ee28a80a71fee805d` |

完整源路径为 `upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/`。当前 Publisher 设计仍由 SR-031 管理，尚未因为本目录登记而自动变成正式 Release。

NAS/NGAP 规范来源另行登记：NAS TS 24.501 R19.6.2 Word 源、NGAP TS 38.413 R19.2.0 ASN.1 源；它们不是 OpenAPI YAML。Codec Output Schema 是 Provider 对解码结果的独立契约。

### 3.4 当前发布状态与可见性

| 来源记录 | Visibility | Publication State | 说明 |
|---|---|---|---|
| 3GPP TS 标准规范引用 | PUBLIC_REFERENCE | AVAILABLE_REFERENCE | 通过 TS 编号、Release、版本和官方 externalDocs 定位；不是 OpenAMSM 产品包 |
| OpenAMSM `standard/` OAS3 Source Bundle | PUBLIC_INTENDED | NOT_RELEASED（SR-031） | 当前源快照已核对，Publisher / Package 尚未正式发布 |
| OpenAMSM `patched/` / `modified/` | INTERNAL | BUILD_ONLY | 内部 patch / codegen 输入，不是标准原件或 Agent-facing Schema |
| CA-maintained overlay（例如 RATTYPE-001） | INTERNAL / PUBLIC 由 CA 单独决定 | NOT_RELEASED / QUALIFICATION_PENDING | 必须有自己的 package identity/version、sourceRef 和修订记录 |
| MAS Owner 1.6.0 | INTERNAL | RELEASED_INTERNAL | `owner-mas-1.6.0` 已发布在私有 `env-openamsm` 仓库；不能误标为 public |
| Provider 0xD1 Codec Output 2.0.0 | INTERNAL | RELEASED_2026-12-02 | ca-client-tools `v2.0.0` Release 已含 0xD1 Codec READ 与 normative Output Schema；Runtime / Agent 消费与 Compiler `/2` 正式 Build/Verify 仍 NOT_RUN |

## 4. 3GPP Standard Operation / Capability Catalog

### 4.1 标准引用是标准 Operation 本身，不再创造 OpenAMSM 别名

标准 Operation 记录使用精确、版本化的 `standardRef`。其身份至少由以下信息共同确定：

- 3GPP TS 编号、Release、TS 版本；
- 所属 OpenAMSM 标准来源包及固定 source snapshot；
- OpenAPI 文件及 Git Blob；
- operation 对应的 HTTP method；
- path 或 OpenAPI callback expression；
- 指向该 Operation Object 的 JSON Pointer；
- `operationId` 作为检索/展示别名。

`operationId` 单独不能作为跨版本稳定身份；method/path 或 callback expression、来源版本和 JSON Pointer 必须一起锁定。新版本发生变更时生成新的版本化引用，不得将旧引用静默指向新文件。

Skill 对标准操作直接引用该 `standardRef`，不得再命名一个语义相同的 `openamsm.*` Capability ID。目录采用 CA 定义的定位字符串格式（不是声称 3GPP 官方发布了 URI），例如 `3gpp:TS29502_Nsmf_PDUSession@V19.5.0#/paths/~1sm-contexts/post`；其中 TS / 文件 / TS 版本 / RFC 6901 JSON Pointer 固定标准 Operation，`operationId` 仅作为展示别名。Source Catalog 的 package lock 另行 pin 实际文件 blob 和 `$ref` 闭包。

已核对 ca-skills 当前 CA-SL 1.6.0 `contract.schema.json`：`capabilities[]` 的 item 为 `string`、`minLength: 1`、`uniqueItems: true`，没有阻止该定位字符串的 pattern（Blob `d3521f4042dfdc7c805ffa6714f3f1a20c23290b`）。因此无需修改 CA-SL 1.6.0 语言版本或 Skill 作者 Schema：`Contract.capabilities[]` 可以直接填入标准引用字符串。

但不能把该字符串直接写进现有 MAS Owner 1.6.0 `CapabilityContracts`：其专属 Schema（Blob `3a6a904eb77f6c841dcc67d9cd2991866a16d831`）把 `spec.capabilities[].id` 限定为 `^mas\.`，并固定 22 个条目。不得放宽、覆盖或污染已发布的 MAS Owner 契约。

因此必须在 Capability Catalog 内单独发布 Standard Operation Implementation Binding Package / Schema（候选 kind：`StandardOperationBindings`），以 `standardRef` 为键，绑定一个且仅一个公开 Callable；该 Binding Package 的 schema 独立于 MAS Owner `CapabilityContracts`，并锁定 Source Package、Operation Pointer、owner、callable id、effect 和 package version。Compiler 的现有 Capability Link Resolver 按引用身份解析：`3gpp:` 标准引用走 Standard Operation Catalog + Binding Package，`mas.*` Owner ID 走 MAS Owner Contract，并按分类状态决定它是待迁移的标准等价项还是 OpenAMSM 扩展；这是同一个 Link Resolver，不增加第二套 Router。

若某个既有 MAS Callable 经证明与一个 3GPP Operation 完全等价，不得让同一个 Callable 同时挂在 `mas.*` 和 `3gpp:*` 两个公开 Capability 下。必须通过新的 Owner package version 将身份迁移为标准引用，或证明原 `mas.*` 是语义不同的扩展并继续独立保留。没有唯一公开 Callable、Binding Package 或完整验证时，标准引用仍可被发现，但 `agentExposure` 必须保持 `NOT_EXPOSED` / `BLOCKED`。

这并不声称 3GPP 定义了 CA-SL Capability 对象；它表示 CA-SL Capability ID 直接采用标准 Operation 的版本化引用作为身份，不再复制一个 OpenAMSM 同义名称。

### 4.2 Standard Operation Implementation Binding

标准引用与实际执行绑定分开发布。Standard Operation Catalog 负责标准身份、Schema 与方向；Standard Operation Implementation Binding Package 负责证明一个可信实现包能够通过一个且仅一个公开 Callable 完整履行该标准 Operation。

**Binding Package 必须是 provider-neutral 的。** 实现包可以是 OpenAMSM 自身，也可以是 CA Client Tools 的 typed / generic SBI Provider，或其他经信任的 Provider。`openamsmImplementation` 与 `caClientToolsImplementation` 是两个独立的源码/客户端实现观察维度；任何一侧有实现都不自动产生 Agent Callable。Binding Package 需要分别 pin 实现包和 Callable 发布包，不得把 Callable owner 硬编码为 OpenAMSM，也不得假设实现者与 Callable 发布者一定是同一方。

候选 package shape（字段语义为本 SR 的设计要求，最终 schema 由本 SR 评审冻结）：

```yaml
apiVersion: connectionagent.io/standard-operation-bindings/1
kind: StandardOperationBindings
spec:
  bindings:
    - standardRef: "3gpp:TS29502_Nsmf_PDUSession@V19.5.0#/paths/~1sm-contexts/post"
      implementation:
        packageRef: "<trusted-implementation-package-ref>"
        bindingRef: "<provider-backend-binding-id>"
        mode: typed # or generic_sbi
      callable:
        packageRef: "<package-that-publishes-the-callable>"
        id: "<published-callable-id>"
        kind: operation
        effect: MUTATION
```

约束：

1. `standardRef` 是唯一标准身份，不额外生成 `openamsm.*` 或 `ca.3gpp.*` 同义 Capability ID。
2. 每个 AVAILABLE 标准引用恰好绑定一个公开 Callable；同一个公开 Callable 不得再绑定另一个 Capability ID。
3. `implementation.packageRef` 标识实际执行该 Operation 的可信 Provider/实现包；`callable.packageRef` 标识发布该 Callable 的包。二者可以相同，也可以不同，必须分别固定版本。
4. 内部实现可以由多个函数/步骤组成，但对外必须由一个稳定的 Callable wrapper 承担 CA-SL 1.6.0 的一对一契约。
5. 未实现、未发布或未验证的标准 Operation 不生成 Binding Package entry；其 Catalog entry 仍保留。
6. inbound callback 不创建 Skill-facing Binding，保持 `NOT_APPLICABLE`。
7. MAS Owner 1.6.0 现有 `^mas\.` Schema 和 22/22 契约不变；Standard Operation Binding 使用独立 schema/package/version。
8. 如果一个 MAS Owner capability 被正式认定为标准 Operation 的精确等价项，新的 Owner 发布必须显式迁移其公开身份，禁止同一个 Callable 双重公开。

### 4.3 三个独立维度：OpenAMSM、CA Client Tools 与 Agent 暴露

每条标准 Operation 必须分别记录三个维度，不得用一个 `implemented` 字段代表整个 CA 生态：

| 维度 | 责任对象 | 记录内容 |
|---|---|---|
| `openamsmImplementation` | OpenAMSM 2.8.0 固定源码 | OpenAMSM 的 SBI server endpoint、outbound SBI/callback、双向行为是否存在；记录 role、状态、验证等级和源码证据 |
| `caClientToolsImplementation` | CA Client Tools | CA 是否有针对该版本化标准 Operation 的逐项 outbound SBI client binding；记录 typed / generic_sbi / none、状态、Catalog 证据 |
| `agentExposure` | Host / Runtime / Compiler / Studio | 是否已经形成正式 Skill-facing Callable、Runtime Binding 和可执行资格 |

**CA Client Tools 当前固定核查结果：**

- 固定源码：`odango-chan/ca-client-tools@950067baee55e32ef7f57c92518ee6163bd8f333`。
- Provider Catalog v3：`contracts/provider-bindings/v3/provider-bindings.yaml`，Git Blob `49e5884d6cdef10f3b24eae57ee17ba437e1f17f`。
- 共享 h2c SBI Transport 与 Generic SBI Executor 已实现，支持通用请求执行基础；但 Catalog v3 中 **production Generic SBI binding = 0**，没有任何 typed Callable 将这 55 个版本化 `3gpp:` standardRef 逐项绑定。
- 现有三个公开 Callable 分别为自有 MAS context read、NF metrics、NAS Codec READ；MAS context query 使用 OpenAMSM 自有 `Nsmf_MasContextQuery.yaml`，不是 TS 29.502 的标准 Operation。Metrics 与 NAS Codec 也不是 SBI service client。
- 因此 **40 个 Service Operation 的 CA Client Tools operation-specific binding 当前为 0/40 implemented、40/40 not_implemented**。这是逐项生产 Binding 状态，不是否认底层通用执行器已经实现。
- 15 个 callback Operation 对 CA Client Tools 的 outbound SBI client 维度为 `NOT_APPLICABLE`；callback receiver 如需由 CA 提供，应由 Host/Ingress 或专门的 callback server 组件单独登记，不得假定 Client Tools 已实现。

分类规则：

1. 标准定义存在，不代表 OpenAMSM 已实现，也不代表 CA Client Tools 已有客户端 Binding。
2. OpenAMSM 服务端实现、OpenAMSM outbound callback/client 行为、CA Client Tools outbound SBI client binding 必须分别记录；一个方向的证据不得替代另一个方向。
3. 共享 HTTP/2 transport、通用 Executor、Codec、MAS 自有查询 API 均不能自动计为某个 3GPP Operation 的逐项 Client Binding。只有明确的 operation mapping、request/response/error 处理、Callable/Binding 和测试证据才可标记为 `IMPLEMENTED`。
4. `source.operationKind` 必须从标准引用 JSON Pointer 判定：包含 `/callbacks/` 为 `CALLBACK_OPERATION`，否则为 `SERVICE_OPERATION`。不得仅依据 `source.direction` 统计 callback；例如某些 callback 在 OpenAMSM 内部同时具有双向行为。
5. 未实现的标准 Operation 仍必须登记，保持原始标准引用不变；状态只写在 metadata。Skill Studio 可展示各实现维度状态，但不得把状态写进标准引用或 Capability ID。
6. Callback Operation 不是 Skill 主动调用入口，Agent exposure 应为 `NOT_APPLICABLE`。普通 Service Operation 即使 OpenAMSM 或 Client Tools 有实现，也必须完成正式 Binding、Runtime、Compiler/Studio 和必要 Golden 验收后才能 `AVAILABLE`。

**首批 CA Client Tools 只读 Pilot（设计候选，未授权实施）：**

- 优先候选：TS 29.510 V19.6.0 `GetNFInstance`，`GET /nf-instances/{nfInstanceID}`。它是 Nnrf_NFManagement API（不是 Nnrf_NFDiscovery），语义为 READ，无 request body，使用一个必需 path 参数和一个可选 `requester-features` query；成功响应为 `200 application/json` 的 `NFProfile`（Schema 在 TS 29.510 Nnrf_NFManagement OpenAPI 内定义；其中 NfInstanceId、Fqdn、PlmnId 等通用类型通过 `$ref` 指向已锁定的 TS 29.571 CommonData）。这能以最小范围验证 Generic SBI 的 trusted serviceKey、path/query 绑定、JSON response schema 与 ProblemDetails 错误处理。
- 该 API 规范还允许 `307/308` redirect。当前 CA Client Tools Generic SBI Executor 不自动跟随 redirect（这是正确的安全边界），但当前对所有非 2xx 统一走错误解码，会把标准 redirect 变成 `ProtocolError` 并丢失可供上层处理的 `Location`。因此首个生产 Binding 前必须补齐 typed redirect result：保留 HTTP status 与受控 `Location`，**不自动访问 redirect target**；是否转向由 Host/可信配置策略决定。
- 首批只选 `effect: READ`。当前 Generic SBI Executor 的 MUTATION gate 在远端 I/O 前拒绝 Mutation；不得以 POST/PUT/PATCH/DELETE 的 HTTP method 单独判断 effect，也不得绕过该 gate。后续 `GetNFInstances` 可作为第二个只读样本，用于覆盖集合查询和 `application/3gppHal+json` 响应。

## 4.4 TS 29.502 R19 17 Operation 全量清单

来源：`TS29502_Nsmf_PDUSession.yaml`，TS 29.502 V19.5.0，OpenAPI `info.version=1.4.0`，Blob `3572be0315a782691ce8b5546b7bc1d5b22fcd64`。下表是固定源文件的 17 个 Operation 全量清单：16 个带 `operationId`，另有 1 个 callback 在 YAML 中未声明 `operationId`，以 callback key 作为显示别名（`standardRef` 仍由 method/path/callback expression + RFC 6901 JSON Pointer 唯一确定）。实现列是初步源码盘点候选，不是最终独立验收结论。

| operationId（标准别名） | Method | Path / Callback Expression | 方向 | OpenAMSM 静态状态 | Agent 暴露 |
|---|---|---|---|---|---|
| `PostSmContexts` | POST | `/sm-contexts` | SERVICE_OPERATION | IMPLEMENTED_STATIC_AUDIT | NOT_EXPOSED |
| `RetrieveSmContext` | POST | `/sm-contexts/{smContextRef}/retrieve` | SERVICE_OPERATION | NOT_IMPLEMENTED_STATIC_AUDIT | BLOCKED |
| `UpdateSmContext` | POST | `/sm-contexts/{smContextRef}/modify` | SERVICE_OPERATION | IMPLEMENTED_STATIC_AUDIT | NOT_EXPOSED |
| `ReleaseSmContext` | POST | `/sm-contexts/{smContextRef}/release` | SERVICE_OPERATION | IMPLEMENTED_STATIC_AUDIT | NOT_EXPOSED |
| `SendMoData` | POST | `/sm-contexts/{smContextRef}/send-mo-data` | SERVICE_OPERATION | NOT_IMPLEMENTED_STATIC_AUDIT | BLOCKED |
| `PostPduSessions` | POST | `/pdu-sessions` | SERVICE_OPERATION | IMPLEMENTED_STATIC_AUDIT | NOT_EXPOSED |
| `NotifyStatus` | POST | `{$request.body#/vsmfPduSessionUri}` | INBOUND_CALLBACK | IMPLEMENTED_STATIC_AUDIT | NOT_APPLICABLE |
| `NotifyStatus-isfm` | POST | `{$request.body#/ismfPduSessionUri}` | INBOUND_CALLBACK | NOT_IMPLEMENTED_STATIC_AUDIT | NOT_APPLICABLE |
| `ModifyPduSession` | POST | `{$request.body#/vsmfPduSessionUri}/modify` | INBOUND_CALLBACK | IMPLEMENTED_STATIC_AUDIT | NOT_APPLICABLE |
| `ModifyPduSession-ismf` | POST | `{$request.body#/ismfPduSessionUri}/modify` | INBOUND_CALLBACK | NOT_IMPLEMENTED_STATIC_AUDIT | NOT_APPLICABLE |
| `TransferMtData` | POST | `{$request.body#/vsmfPduSessionUri}/transfer-mt-data` | INBOUND_CALLBACK | NOT_IMPLEMENTED_STATIC_AUDIT | NOT_APPLICABLE |
| `TransferMtData-ismf` | POST | `{$request.body#/ismfPduSessionUri}/transfer-mt-data` | INBOUND_CALLBACK | NOT_IMPLEMENTED_STATIC_AUDIT | NOT_APPLICABLE |
| `UpdatePduSession` | POST | `/pdu-sessions/{pduSessionRef}/modify` | SERVICE_OPERATION | IMPLEMENTED_STATIC_AUDIT | NOT_EXPOSED |
| `ReleasePduSession` | POST | `/pdu-sessions/{pduSessionRef}/release` | SERVICE_OPERATION | IMPLEMENTED_STATIC_AUDIT | NOT_EXPOSED |
| `RetrievePduSession` | POST | `/pdu-sessions/{pduSessionRef}/retrieve` | SERVICE_OPERATION | NOT_IMPLEMENTED_STATIC_AUDIT | BLOCKED |
| `TransferMoData` | POST | `/pdu-sessions/{pduSessionRef}/transfer-mo-data` | SERVICE_OPERATION | NOT_IMPLEMENTED_STATIC_AUDIT | BLOCKED |
| `smContextStatusNotification`（未声明 operationId；callback key 为别名） | POST | `{$request.body#/smContextStatusUri}` | INBOUND_CALLBACK | NOT_VERIFIED_STATIC_AUDIT | NOT_APPLICABLE |

固定 OpenAMSM 2.8.0 快照的 Nsmf 17 项盘点为 8 个 `implemented`、8 个 `not_implemented`、1 个 `not_verified`（未命名 callback，无法按 operationId 审计，保留登记以维持 Operation 全集）；已核验的 16 项均为 `static_audit_passed`。正向条目由下列 handler/builder 路径及对应 route 语义审计支撑；负向条目有固定 handler/header absence-audit 证据。此静态审计只证明本 SR 范围内的 OpenAMSM source-side 分类，不代表 Runtime E2E、CA Client Tools client binding 或 Agent exposure：

- `PostSmContexts`：`src/amf/sbi-path.c` Blob `3cd1bd4b3bd8b85137a8a65028f83e763f1cc469` L645（AMF client builder）；`src/smf/nsmf-handler.c` Blob `3de740448ba0ac4a0419fd1f51d12cae347feee3` L69（SMF handler）。
- `UpdateSmContext`：`src/amf/sbi-path.c` L741；`src/smf/nsmf-handler.c` L770。
- `ReleaseSmContext`：`src/amf/sbi-path.c` L857；`src/smf/nsmf-handler.c` L1359。
- `PostPduSessions`：`src/smf/nsmf-build.c` Blob `e37a35cf8d6cbff1f6b966c12cc07dac51a1b448` L23（create-data builder）；`src/smf/nsmf-handler.c` L1441 / L1889（create-data handlers）。
- `NotifyStatus`：`src/smf/nsmf-build.c` L856（status builder）。
- `ModifyPduSession`：`src/smf/nsmf-build.c` L339 / L500（H-SMF/V-SMF update-data builders）；`src/smf/nsmf-handler.c` L2340 / L2549（update-data handlers）。
- `UpdatePduSession`：同一组 H-SMF/V-SMF update-data builder 路径（`src/smf/nsmf-build.c` L339 / L500）。
- `ReleasePduSession`：`src/smf/nsmf-build.c` L775（release-data builder）；`src/smf/nsmf-handler.c` L2916（release-data handler）。

上述 8 项仍是 `IMPLEMENTED_STATIC_AUDIT`，须进一步做 operation-to-handler 语义、HTTP method/path、输入输出、方向、副作用和测试证据复核。callback 与 Service Operation 必须分开，不得把 inbound callback 暴露成 Skill action。

### 4.5 TS 29.510 R19 Nnrf_NFManagement：15 Operation

来源：`TS29510_Nnrf_NFManagement.yaml`，TS 29.510 V19.6.0，OpenAPI `info.version=1.4.1`，Blob `59d115ee6c7f4854aa123ad0c4ff7112fa879d73`。以下为该文件 15 个 Operation 全量清单：14 个带 `operationId`，另有 1 个 callback 未声明 `operationId`，以 callback key 为别名；NRF 服务端源码候选证据来自 `src/nrf/nnrf-handler.c`（Blob `b29ebd39a5128b66f082af5a91c19a50c3f9157e`）。

| operationId | Method | Path | 方向 | 初步实现盘点 | Agent 暴露 |
|---|---|---|---|---|---|
| `GetNFInstances` | GET | `/nf-instances` | SERVICE_OPERATION | IMPLEMENTATION_CANDIDATE：`nrf_nnrf_handle_nf_list_retrieval`（L941） | NOT_EXPOSED |
| `OptionsNFInstances` | OPTIONS | `/nf-instances` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `GetNFInstance` | GET | `/nf-instances/{nfInstanceID}` | SERVICE_OPERATION | IMPLEMENTATION_CANDIDATE：`nrf_nnrf_handle_nf_profile_retrieval`（L1005） | NOT_EXPOSED |
| `RegisterNFInstance` | PUT | `/nf-instances/{nfInstanceID}` | SERVICE_OPERATION | IMPLEMENTATION_CANDIDATE：`nrf_nnrf_handle_nf_register`（L37） | NOT_EXPOSED |
| `UpdateNFInstance` | PATCH | `/nf-instances/{nfInstanceID}` | SERVICE_OPERATION | IMPLEMENTATION_CANDIDATE：`nrf_nnrf_handle_nf_update`（L300） | NOT_EXPOSED |
| `DeregisterNFInstance` | DELETE | `/nf-instances/{nfInstanceID}` | SERVICE_OPERATION | IMPLEMENTED_STATIC_AUDIT：`nrf_state_operational` → `nrf_nf_state_registered` 的 DELETE 分支，返回 204 并进入 de-registered | NOT_EXPOSED |
| `GetSharedDataCollection` | GET | `/shared-data` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `GetSharedData` | GET | `/shared-data/{sharedDataId}` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `RegisterSharedData` | PUT | `/shared-data/{sharedDataId}` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `UpdateSharedData` | PATCH | `/shared-data/{sharedDataId}` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `DeleteSharedData` | DELETE | `/shared-data/{sharedDataId}` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `CreateSubscription` | POST | `/subscriptions` | SERVICE_OPERATION | IMPLEMENTATION_CANDIDATE：`nrf_nnrf_handle_nf_status_subscribe`（L474） | NOT_EXPOSED |
| `UpdateSubscription` | PATCH | `/subscriptions/{subscriptionID}` | SERVICE_OPERATION | IMPLEMENTATION_CANDIDATE：`nrf_nnrf_handle_nf_status_update`（L727） | NOT_EXPOSED |
| `RemoveSubscription` | DELETE | `/subscriptions/{subscriptionID}` | SERVICE_OPERATION | IMPLEMENTATION_CANDIDATE：`nrf_nnrf_handle_nf_status_unsubscribe`（L893） | NOT_EXPOSED |
| `onNFStatusEvent`（未声明 operationId；callback key 为别名） | POST | `{$request.body#/nfStatusNotificationUri}` | INBOUND_CALLBACK | NOT_VERIFIED_STATIC_AUDIT | NOT_APPLICABLE |

该文件 15 项当前盘点为 **8 个已实现分类、6 个未实现分类、1 个 not_verified**：7 项仍是 static_candidate，`DeregisterNFInstance` 已由 R3 补充 route/FSM 正向静态审计。固定证据：`src/nrf/nrf-sm.c` Blob `3cefec969fd8bfc6123f0d3666f1316d4b30813b` 的 `nrf_state_operational` 将已存在 NF Instance 请求分发给 per-NF FSM；`src/nrf/nf-sm.c` Blob `dab999bb4669648cd9594470a4bdf9b11ef02efd` 的 `nrf_nf_state_registered` 对 DELETE 返回 HTTP 204 并转入 `nrf_nf_state_de_registered`。不得只检查 `nnrf-handler.c` 中是否存在同名函数来判定未实现。另有 `nrf_nnrf_handle_nf_discover`，但它属于独立的 Nnrf_NFDiscovery 服务，不在本次四文件 Source Bundle 的 Nnrf_NFManagement 文件内，不计入本表。以上仍是固定源码快照的静态分类，不等同于接口级 E2E 或 Agent 可调用验收。

### 4.6 TS 29.518 R19 Namf_Communication：23 Operation

来源：`TS29518_Namf_Communication.yaml`，TS 29.518 V19.6.0，OpenAPI `info.version=1.4.1`，Blob `b695453dad07d1dd7b0d9a5ee28a80a71fee805d`。该文件包含 16 个顶层 Service Operation 和 7 个 callback Operation。

| operationId（保留原始拼写） | Method | Path / Callback Expression | 方向 | 初步实现盘点 | Agent 暴露 |
|---|---|---|---|---|---|
| `CreateUEContext` | PUT | `/ue-contexts/{ueContextId}` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `N2InfoNotifyHandoverComplete` | POST | `{$request.body#/n2NotifyUri}` | INBOUND_CALLBACK | NOT_IMPLEMENTED_CANDIDATE | NOT_APPLICABLE |
| `ReleaseUEContext` | POST | `/ue-contexts/{ueContextId}/release` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `EBIAssignment` | POST | `/ue-contexts/{ueContextId}/assign-ebi` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `UEContextTransfer` | POST | `/ue-contexts/{ueContextId}/transfer` | SERVICE_OPERATION | IMPLEMENTATION_CANDIDATE：`amf_namf_comm_handle_ue_context_transfer_request`（handler L1119）+ `amf_namf_comm_build_ue_context_transfer`（build L66） | NOT_EXPOSED |
| `RegistrationStatusUpdate` | POST | `/ue-contexts/{ueContextId}/transfer-update` | SERVICE_OPERATION | IMPLEMENTATION_CANDIDATE：`amf_namf_comm_handle_registration_status_update_request`（handler L1896）+ `amf_namf_comm_build_registration_status_update`（build L104） | NOT_EXPOSED |
| `RelocateUEContext` | POST | `/ue-contexts/{ueContextId}/relocate` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `CancelRelocateUEContext` | POST | `/ue-contexts/{ueContextId}/cancel-relocate` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `N1N2MessageTransfer` | POST | `/ue-contexts/{ueContextId}/n1-n2-messages` | SERVICE_OPERATION | IMPLEMENTATION_CANDIDATE：`amf_namf_comm_handle_n1_n2_message_transfer`（handler L27）+ `smf_namf_comm_build_n1_n2_message_transfer`（SMF build L35） | NOT_EXPOSED |
| `N1N2TransferFailureNotification` | POST | `{$request.body#/n1n2FailureTxfNotifURI}` | INBOUND_CALLBACK | NOT_IMPLEMENTED_CANDIDATE | NOT_APPLICABLE |
| `N1N2MessageSubscribe` | POST | `/ue-contexts/{ueContextId}/n1-n2-messages/subscriptions` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `N1MessageNotify` | POST | `{$request.body#/n1NotifyCallbackUri}` | INBOUND_CALLBACK | NOT_IMPLEMENTED_CANDIDATE | NOT_APPLICABLE |
| `N2InfoNotify` | POST | `{$request.body#/n2NotifyCallbackUri}` | INBOUND_CALLBACK | NOT_IMPLEMENTED_CANDIDATE | NOT_APPLICABLE |
| `N1N2MessageUnSubscribe` | DELETE | `/ue-contexts/{ueContextId}/n1-n2-messages/subscriptions/{subscriptionId}` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `NonUeN2MessageTransfer` | POST | `/non-ue-n2-messages/transfer` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `NonUeN2InfoSubscribe` | POST | `/non-ue-n2-messages/subscriptions` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `NonUeN2InfoNotify` | POST | `{$request.body#/n2NotifyCallbackUri}` | INBOUND_CALLBACK | NOT_IMPLEMENTED_CANDIDATE | NOT_APPLICABLE |
| `NonUeN2InfoUnSubscribe` | DELETE | `/non-ue-n2-messages/subscriptions/{n2NotifySubscriptionId}` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `AMFStatusChangeSubscribe` | POST | `/subscriptions` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `AmfStatusChangeNotify` | POST | `{$request.body#/amfStatusUri}` | INBOUND_CALLBACK | NOT_IMPLEMENTED_CANDIDATE | NOT_APPLICABLE |
| `AMFStatusChangeUnSubscribe` | DELETE | `/subscriptions/{subscriptionId}` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `AMFStatusChangeSubscribeModfy` | PUT | `/subscriptions/{subscriptionId}` | SERVICE_OPERATION | NOT_IMPLEMENTED_CANDIDATE | BLOCKED |
| `AmfStatusChangeNOtify` | POST | `{$request.body#/amfStatusUri}` | INBOUND_CALLBACK | NOT_IMPLEMENTED_CANDIDATE | NOT_APPLICABLE |

OpenAMSM 2.8.0 的初步源码盘点为 3 个 Service Operation 实现候选、13 个未实现候选，以及 7 个未发现对应 callback handler 的候选。实现候选源码快照：

- `src/amf/namf-handler.c` Blob `67a393cf6f726b82061c41615589500bb3eb3ac0`：N1N2MessageTransfer L27、UEContextTransfer L1119、RegistrationStatusUpdate L1896。
- `src/amf/namf-build.c` Blob `d0cd8af1eaf2831d61fb76e04ad97299b4e04520`：UEContextTransfer L66、RegistrationStatusUpdate L104。
- `src/smf/namf-build.c` Blob `cb3f19e2617a9ffc6752be79af9f14883003d1e0`：N1N2MessageTransfer L35。

7 个 callback Operation 不属于 Skill 主动调用入口，Agent exposure 一律 `NOT_APPLICABLE`。`AMFStatusChangeSubscribeModfy` 与 `AmfStatusChangeNOtify` 按原始 OpenAPI `operationId` 保留拼写，不在目录中静默修正。

### 4.7 四文件 Source Bundle 的 Operation 总量

| Source file | TS version | OpenAPI info.version | Operation 数 | 说明 |
|---|---|---:|---:|---|
| `TS29502_Nsmf_PDUSession.yaml` | TS 29.502 V19.5.0 | 1.4.0 | 17 | 10 Service Operation + 7 callback |
| `TS29510_Nnrf_NFManagement.yaml` | TS 29.510 V19.6.0 | 1.4.1 | 15 | 14 Service Operation + 1 callback |
| `TS29518_Namf_Communication.yaml` | TS 29.518 V19.6.0 | 1.4.1 | 23 | 16 Service Operation + 7 callback |
| `TS29571_CommonData.yaml` | TS 29.571 V19.6.0 | 1.6.1 | 0 | Common Schema / data type only |
| **合计** | 4 个独立标准版本 | 各自独立 | **55** | 40 Service Operation + 15 callback |

当前固定源码的 OpenAMSM 侧静态分类为 **19 项 implemented、34 项 not_implemented、2 项 not_verified**：其中 17 个 Service Operation implemented / 23 个 not_implemented，2 个 callback implemented / 11 个 not_implemented / 2 个 not_verified。按 TS 分别为 Nsmf 8/8/1、Nnrf 8/6/1、Namf 3/20/0。核验等级分布为：Nsmf 已核验 16 项全部 `static_audit_passed`（8 implemented / 8 not_implemented）；Nnrf 仅 `DeregisterNFInstance` 1 项 `static_audit_passed`，其余 13 项为 `static_candidate`；Namf 23 项均为 `static_candidate`。因此 19 个 implemented 中 9 个为 static audit passed、10 个仍是 static candidate；34 个 not_implemented 中 8 个为 static audit passed、26 个仍是 static candidate。静态审计不等于 Runtime E2E 或 Agent exposure。

CA Client Tools 侧：40 个 Service Operation 当前 **0/40 有逐项 production client binding**，40/40 为 not_implemented；15 个 callback 对 outbound SBI client 为 NOT_APPLICABLE。共享 h2c transport / Generic SBI Executor 已实现，但 Provider Catalog v3 production genericSBI binding 为 0。Agent 当前仍 **0/40 Service Operation AVAILABLE**，15 个 callback 为 NOT_APPLICABLE；任何静态实现均不代表 Runtime / Compiler / Studio 验收。该计数覆盖本 SR 选定的四文件 Source Bundle，不声称覆盖全部 3GPP TS。后续新增 TS / API 文件必须以新的独立 Source Package 扩展目录，不得把不同版本并入当前包。

## 5. MAS Owner Capability Catalog 与标准等价性分类

### 5.1 Owner Namespace 与 Extension Semantics

只有在确认相关 3GPP TS 已覆盖且不存在语义等价的标准 Operation 后，才将该能力分类为 `OPENAMSM_EXTENSION` 并由 OpenAMSM/MAS 自己发布 Capability、Callable、Schema、Effect、Evidence/Receipt 等契约。`mas.*` 仅表示当前 Owner package namespace 和发布身份，不自动证明它没有 3GPP 标准等价项。

只有在语义、输入、输出、行为、方向和副作用完全等价时，才允许将 Owner Callable 作为某个标准 Operation 的实现绑定。多步事务/编排、内部步骤、证据记录即使调用标准 Operation，也不能因此伪装成单个标准 Operation。仅有名称相似或业务流程相关，只能登记为 `relatedStandardRefs`。当前四文件 Bundle 之外的相关 TS 尚未完成盘点时，分类必须保持 `CLASSIFICATION_PENDING`，不得先验地标成扩展。

### 5.2 MAS Owner 1.6.0 实际发布基线

已读取 `env-openamsm` 的 `owner-mas-1.6.0` Release 与发布文件：

| 项目 | 值 |
|---|---|
| Package | `urn:openamsm:mas:tool-contracts` v`1.6.0` |
| Owner Release | `owner-mas-1.6.0` |
| Owner package visibility | INTERNAL（private env-openamsm repository） |
| Source commit | `989e064cc02d4851d1e334a226bbcfd37524d5a3` |
| OpenAMSM product baseline | 2.8.0 |
| Upstream archive commit | `c27e1761ae09957a474cc2b0208d227cde64aabf` |
| Publication schema | `openamsm.mas-publication/v2` |
| CapabilityContracts | `connectionagent.io/capability-contracts/2` |
| CapabilityContracts Schema | Blob `3a6a904eb77f6c841dcc67d9cd2991866a16d831`；`id` pattern `^mas\.`，固定 22 条 |
| ToolCatalog | `connectionagent.io/toolcatalog/2` |
| Public surface | 22 Capability / 22 Callable，严格双向 1:1 |
| Internal-only | `MAS.RECONCILE`，不进入 Skill-facing CapabilityContracts |
| Retired from public | `SSM.PARSE_N1_MODIFY`、`SSM.PARSE_N1_RELEASE` |
| Not published legacy | `SC.UPDATE_SM_CONTEXT`、`UPN.MODIFY_UP_SESSION_INTENT`、`SSM.SIGNAL_UE_AN_MODIFY`、`SSM.SIGNAL_UE_AN_RELEASE`、`PA.DELETE_SM_POLICY`、`SC.RELEASE_SM_CONTEXT`、`SE.EMIT_RELEASE_EVENT` |

MAS Owner package version 1.6.0 与 OpenAMSM product version 2.8.0 是不同版本轴，必须分别登记。Owner package 的正式发布不等于 3GPP Source Bundle、Provider、Compiler 或整个 CA-SL 1.6.0 产品已发布。现有 MAS Owner `CapabilityContracts` Schema 只接受 `mas.*` 且固定 22 条；它不承载 `3gpp:` 标准引用。标准引用的执行绑定必须使用独立 Standard Operation Binding Package，不得修改已发布 Owner 1.6.0。

### 5.3 22 个公开 MAS Owner Capability ID 的初步分类

以下 22 个 ID 和 Callable 均来自已发布的 Owner 1.6.0 `capability-contracts.yaml` / `tool-catalog.yaml`。它们先保留为 **Owner-defined public identities**，但不能仅凭 `mas.*` namespace 就断言全部是 OpenAMSM Extension。当前四文件 Source Bundle 只覆盖 TS 29.502、29.510、29.518、29.571；其他相关 TS（例如 SM Policy、Charging、PFCP、UECM、事件服务）尚未全部纳入。因此每项在完成相关标准盘点和语义比对前标记为 `CLASSIFICATION_PENDING` 或明确的 transaction/evidence candidate。若证明与单一标准 Operation 完全等价，必须在新 Owner package version 中迁移到标准引用；若确认没有标准定义，才作为 `OPENAMSM_EXTENSION` 发布；若为多步编排或内部事务步骤，则保留 Owner 业务身份。不得双重发布同一个 Callable。

| MAS Capability | 唯一 Callable | 初步分类 |
|---|---|---|
| `mas.ca.charging.create` | `CA.CREATE_CHARGING` | CLASSIFICATION_PENDING；相关 Charging TS 未纳入当前四文件 Bundle |
| `mas.iam.address.allocate` | `IAM.ALLOCATE_ADDRESS` | CLASSIFICATION_PENDING；相关标准范围尚未完成盘点 |
| `mas.pa.sm.policy.create` | `PA.CREATE_SM_POLICY` | CLASSIFICATION_PENDING；需与 TS 29.512 等 SM Policy 标准逐项比对 |
| `mas.pa.sm.policy.delete` | `PA.DELETE_SM_POLICY_C` | CLASSIFICATION_PENDING；需与 TS 29.512 等 SM Policy 标准逐项比对 |
| `mas.pa.sm.policy.update` | `PA.UPDATE_SM_POLICY` | CLASSIFICATION_PENDING；需与 TS 29.512 等 SM Policy 标准逐项比对 |
| `mas.receipt.query` | `MAS.RECEIPT_QUERY` | OWNER_EVIDENCE_READ candidate；不等同于 3GPP protocol Operation，仍按 Owner 契约管理 |
| `mas.saa.secondary.auth` | `SAA.SECONDARY_AUTH` | CLASSIFICATION_PENDING；认证相关标准范围尚未完成盘点 |
| `mas.sc.context.create` | `SC.CREATE_SM_CONTEXT` | OWNER_ORCHESTRATION candidate；不得仅凭名称映射为 PostSmContexts，需验证是否为多步事务 |
| `mas.sc.context.release` | `SC.RELEASE_SM_CONTEXT_C` | OWNER_ORCHESTRATION candidate；不得仅凭名称映射为 ReleaseSmContext，需验证是否为多步事务 |
| `mas.sc.subscription.validate` | `SC.VALIDATE_SUBSCRIPTION` | CLASSIFICATION_PENDING；相关标准范围尚未完成盘点 |
| `mas.sc.uecm.register` | `SC.REGISTER_UECM` | CLASSIFICATION_PENDING；需与 UECM 标准接口逐项比对 |
| `mas.se.establishment-event.record` | `SE.EMIT_EVENTS` | OWNER_EVENT_RECORDING candidate；相关事件服务 TS 尚未完成盘点 |
| `mas.se.release-event-marker.write` | `SE.EMIT_RELEASE_EVENT_C` | OWNER_EVENT_RECORDING candidate；相关事件服务 TS 尚未完成盘点 |
| `mas.ssm.n1.release.build` | `SSM.BUILD_RELEASE_COMMAND` | OWNER_TRANSACTION_STEP candidate；不是 Codec READ，不作为单个 3GPP Operation |
| `mas.ssm.n1.release.confirm.n1` | `SSM.RELEASE_CONFIRM_N1` | OWNER_TRANSACTION_STEP candidate；内部事务确认步骤 |
| `mas.ssm.n1.release.confirm.n2` | `SSM.RELEASE_CONFIRM_N2` | OWNER_TRANSACTION_STEP candidate；内部事务确认步骤 |
| `mas.ssm.ue.an.signal` | `SSM.SIGNAL_UE_AN` | CLASSIFICATION_PENDING；需与 Namf / NGAP 操作逐项比对 |
| `mas.upn.up.qos.delta` | `UPN.MODIFY_QOS_DELTA` | CLASSIFICATION_PENDING；需与 Nsmf / PFCP 语义逐项比对 |
| `mas.upn.up.session.create` | `UPN.CREATE_UP_SESSION` | CLASSIFICATION_PENDING；需与 Nsmf / PFCP 语义逐项比对 |
| `mas.upn.up.session.delete` | `UPN.DELETE_UP_SESSION` | CLASSIFICATION_PENDING；需与 Nsmf / PFCP 语义逐项比对 |
| `mas.upn.up.session.modify` | `UPN.MODIFY_UP_SESSION` | CLASSIFICATION_PENDING；需与 Nsmf / PFCP 语义逐项比对 |
| `mas.ups.anchor.decide` | `UPS.DECIDE_ANCHOR` | OWNER_DECISION candidate；是否存在标准等价项待评估 |

这份分类不修改已发布 Owner package，也不宣称上述能力永远没有标准关联。当前 Owner IDs 先保留原样，完成相关 3GPP TS 扩展盘点和语义比对后，再逐项归类为 `STANDARD_EQUIVALENT`、`OPENAMSM_EXTENSION`、`OWNER_INTERNAL` 或继续 `CLASSIFICATION_PENDING`。Owner 内部的多步事务可在实现中调用多个标准 Operation，但 Skill-facing 身份仍由其业务语义决定。

## 6. Provider Codec Output 的独立来源

NAS/NGAP 的标准协议定义、OpenAMSM 生成代码、Provider Codec 实现、Codec Output Schema 是不同来源对象，必须分别登记。Codec Result Schema 描述已解码结构，不是把 NAS/NGAP 二进制协议伪装成 OpenAPI Schema。

当前 0xD1 交付状态：

- [ca-client-tools PR #48](https://github.com/odango-chan/ca-client-tools/pull/48) 已 MERGED（2026-12-01T07:27:13Z，merge `950067baee55e32ef7f57c92518ee6163bd8f333`，最终 head `92d44f76…`），包含 T2 0xD1 Codec READ 与 Provider 2.0.0 candidate。
- **Provider 2.0.0 已正式发布**：`ca-client-tools v2.0.0`（2026-12-02T11:02:51Z，target main `99541d9c…`），资产含 `ca-client-tools_interface_2.0.0.zip`（`connectionagent.io/interface-package/2`，3 Capability / 3 Callable）与 normative 0xD1 Output Schema，Release body 列出 PR #48～#54。
- 仍未完成：Compiler `/2` 正式 Build/Verify/Release、G0-06 `PRESENT`、Host SR-010 E2E、Agent exposure 与 Runtime 消费。
- 因此 Source Catalog 登记为 `RELEASED_2026-12-02`，但**不得**登记为 Agent AVAILABLE；Release 存在不等于产品资格化完成。

0xD1 的发布状态不外推到 0xC1、0xC9、NGAP/N2 或 Encode。

## 7. Compiler、Skill Studio 与 Runtime 消费要求

1. Skill Studio 可浏览 Source Catalog，按来源族、版本、可见性、发布状态区分 3GPP 原始来源、OpenAMSM 实际来源、CA overlay、MAS Owner Contract 和 Provider Codec Output；原始标准包只读。
2. Skill Studio 导入时保留 package identity、version、source provenance、visibility 和 dependency pin；不得将多个来源合并成一个“最新 Schema”。
3. Compiler 能从锁定的 Source Catalog Package 解析精确的标准 Operation 引用及 OAS3 Schema Component；构建时不依赖动态 latest 或任意网络 URL。
4. 对已实现且有单一公开 Callable 的标准 Operation，Skill 的 `Contract.capabilities[]` 直接填写版本化 `standardRef` 字符串；Compiler 的同一个 Capability Link Resolver 从独立 Standard Operation Binding Package 找到唯一 Callable；不把标准引用塞入 `mas.*` Owner Package。
5. 对未实现 Operation，Compiler/Studio 可以发现和显示状态，但不得生成可调用 Binding，不得让 Runtime 选择或执行。
6. 对 inbound callback，Runtime 不得将其当作 Agent 发起的 Skill action。
7. OpenAMSM extension 使用 Owner 已发布的 Capability ID 和 Contract；CA-SL 1.6.0 的 Capability↔Callable 一对一约束保持不变。
8. Compiler/Studio/Runtime 的正式消费验证由对应 SR 的 AC 独立完成；本 SR 的目录设计 PASS 不自动升级产品 PASS。

## 8. 验收标准

| AC | 验收要求 | 当前状态 |
|---|---|---|
| AC-038-01 | Schema Source Catalog 能分别登记 3GPP 标准原始来源、OpenAMSM `standard/`、`patched/`、`modified/`、CA overlay、MAS Owner Contract、Provider Codec Output；来源、版本、visibility、provenance 不混装 | NOT_RUN |
| AC-038-02 | 每个 Source Package 的 TS Release/version、OpenAPI `info.version`、OpenAMSM product/source commit、Owner/Provider package version 独立记录；不存在 latest 或跨 commit 混源 | NOT_RUN |
| AC-038-03 | 当前四文件 Source Bundle 的 55/55 Operation 完整登记：TS 29.502 17（16 带 operationId + 1 未命名 callback）、TS 29.510 15（14 + 1）、TS 29.518 23、TS 29.571 0；每条记录含 method、path/callback expression、source file/blob、Operation JSON Pointer；带 operationId 的 53 条记录还须含原始 operationId，未声明 operationId 的 2 条以 callback key 为显示别名、身份仍由 method + callback expression + JSON Pointer 唯一确定；无遗漏/重复 | 55 项与 ca-schemas main `e5a9fd41` 的 inventory 及固定 YAML 静态清单已核对；Catalog Golden NOT_RUN |
| AC-038-04 | OpenAMSM 侧 55 项逐项登记 source-side implementation 与 role：TS 29.502 为 8 implemented / 8 not_implemented / 1 not_verified，已核验 16 项均 static_audit_passed；TS 29.510 为 8/6/1（仅 DeregisterNFInstance static_audit_passed，其余 13 项 static_candidate）；TS 29.518 为 3/20/0 且 23 项均 static_candidate；总计 19 implemented / 34 not_implemented / 2 not_verified，其中 17/23 Service Operation、2/11/2 callback | 19/34/2 源码分类已登记；Nsmf 16 项静态审计、Nnrf DeregisterNFInstance route/FSM 静态审计已有固定证据；2 个未命名 callback 只能标记 not_verified；Nnrf 其余项与 Namf 全量语义复核、接口级测试和产品验收 NOT_RUN |
| AC-038-05 | CA Client Tools 与 Agent Exposure 独立：40 个 Service Operation 必须逐项检查 CA Client Tools outbound SBI binding；15 个 callback 对 outbound client 为 NOT_APPLICABLE；任何一侧实现均不得自动提升 Agent Exposure | 已核对 Client Tools Provider Catalog v3：0/40 production operation binding；共享 transport / Generic SBI Executor 已实现但不是逐项 Binding；Agent 仍 0/40 AVAILABLE；Runtime / Compiler enforcement NOT_RUN |
| AC-038-06 | MAS Owner 1.6.0 的 22/22 Capability↔Callable、1 internal-only Reconcile、2 retired parser、7 not-published legacy 与实际发布文件一致；22 个 Owner ID 不得仅凭 `mas.*` namespace 一律归为 Extension，标准等价性逐项分类 | Owner Package 已发布；中央逐项映射独立复核 NOT_RUN |
| AC-038-07 | 只有语义、输入、输出、方向、行为和副作用完全等价时才建立绑定；Binding Package 分别 pin trusted implementation package 与 callable publishing package，二者可同可异；每个公开 standardRef 恰好绑定一个 Callable，Callable 不得被另一个 Capability ID 复用；内部多步骤可由单一 wrapper 承担 | NOT_RUN |
| AC-038-08 | Skill Studio 能导入/浏览各独立来源族并显示状态；Compiler 能 pin 并解析直接标准引用；Runtime 只执行 AVAILABLE 且通过正式 Binding 的项 | NOT_RUN |
| AC-038-09 | Provider 2.0.0 发布状态与剩余边界正确登记：`ca-client-tools v2.0.0` Release（含 0xD1 Interface Package 与 normative Schema）可复核；不得把 Release 存在误报为 Agent AVAILABLE、Compiler `/2` 正式 Build/Verify 或 Host E2E PASS | Provider v2.0.0 Release 已核对（2026-12-02T11:02:51Z，`99541d9c`）；Compiler/Host/E2E 仍 NOT_RUN |
| AC-038-10 | CA-SL 1.6.0 `Contract.capabilities[]` 可直接承载标准引用字符串；现有 MAS Owner Schema `^mas\.` / 22 条限制保持不变；CA Inventory Schema v2 必须是可演进的数据 Schema，不得把当前 Provider Catalog 版本、Binding 数量、Package qualification 或 NOT_RUN 状态写死为 const，并须支持未来 implementation evidence 与 AVAILABLE exposure 的 runtimeEligible/callable 一致性；独立 Standard Operation Binding Package / Schema 绑定一个且仅一个 Callable；Compiler 单一 Link Resolver 完成 Link / Verify | ca-schemas main `e5a9fd41` 的 Inventory v2 future-state regression 仍通过（`tests/test_capability_inventory.py`；PR #3 merge `65a007f`，2026-12-02）；新 Binding Package Schema / Compiler Golden NOT_RUN |
| AC-038-11 | 22 个 MAS Owner ID 逐项分类为 `STANDARD_EQUIVALENT`、`OPENAMSM_EXTENSION`、`OWNER_INTERNAL` 或 `CLASSIFICATION_PENDING`；未完成相关 TS 盘点时不得一律标为扩展；标准等价项必须在新 Owner package version 迁移且禁止双重 Callable 绑定 | NOT_RUN |
| AC-038-12 | CA Client Tools 的通用 SBI transport / Generic SBI Executor 与逐项 Operation Binding 明确分离；对固定 Provider Catalog v3，40 个 Service Operation 均有可复核的无 production binding 目录证据，15 个 callback 标记为 outbound client NOT_APPLICABLE；后续新增 Binding 必须有标准引用、HTTP method/path、request/response/error mapping、Callable 和测试证据 | 固定快照已完成静态 Catalog 审计；当前 0/40 production genericSBI binding；产品级调用验收 NOT_RUN |
| AC-038-13 | 对 3GPP SBI 307/308 redirect 返回 typed redirect result，保留 status 与受控 Location；不得由 Generic SBI Executor 自动跟随或访问 redirect target；Host/可信配置决定后续路由，remote ProblemDetails 与 redirect 分别处理 | 当前 Generic SBI Executor 禁止自动 redirect，但把非 2xx redirect 统一归为 ProtocolError；typed redirect result / Location projection NOT_RUN |

## 9. 依赖与实施边界

- SR-031：3GPP/OpenAMSM 原版 OAS3 Source Bundle 的实际 Publisher 与 Source Lock。
- SR-025：MAS Owner Interface Package 的正式 Capability/Callable 契约。
- SR-026：NAS/NGAP Provider Codec Capability、Callable、Output Schema 与 Profile。
- SR-027：Skill Bundle 固定依赖快照与发布。
- SR-029 / SR-013：CA-SL 1.6.0 Capability Binding、Compiler Link/Verify 与标准引用语法。
- SR-010：Plugin 原生 OAS3 ingress、Provider/Host Runtime Binding 与执行边界。
- Skill Studio：只读 Source Catalog 浏览、导入与版本选择；不自行推导实现状态。

本 SR 当前只授权中央设计与独立评审。只有 SR-038 达到 READY，且每个目标仓有独立实施 Issue 和明确授权后，才能分别推进 Publisher、Compiler、Studio、Provider 或 Runtime 的代码实施。任何外仓实现和 Release 都必须回填固定 Head、CI、Package identity、测试和验收证据。

## 10. 修订记录

| 日期 | 版本 | 修订者/模型 | 章节 | 修改内容 | 原因 | 关联 |
|---|---|---|---|---|---|---|
| 2026-12-01 | 0.1.0 | ChatGPT / GPT-6.2 | 全文 | 建立 Schema Source Catalog 与 3GPP Standard Operation Catalog；冻结标准直接引用、实现/Agent 暴露分离、MAS 22 项保留 Owner 身份和 0xD1 Candidate 边界 | 将 3GPP 标准库、OpenAMSM 实现库和 OpenAMSM 自有扩展分层，避免重复定义和误报可调用 | IR-009；Issue #177；SR-031/025/026/027/029；ca-client-tools PR #48 |
| 2026-12-01 | 0.1.1 | ChatGPT / GPT-6.2 | §3.4、§4.1、§5.2、§7、§8 | 明确 CA-SL 1.6.0 `capabilities[]` 可直接承载版本化 3GPP 标准引用字符串；增加标准引用定位格式、Source Catalog 可见性和 MAS 内部发布状态 | 已核对 CA-SL 1.6.0 Contract Schema 为非空字符串，无需另造 Capability 名称或升级语言版本 | IR-009；Issue #177；SR-038；ca-skills contract.schema.json Blob `d3521f4` |
| 2026-12-01 | 0.1.2 | ChatGPT / GPT-6.2 | §4.1～4.3、§5.2、§7、§8 | 修正 Owner Binding 边界：MAS Owner 1.6.0 的 `^mas\.` / 22 条 Schema 不承载标准引用；新增独立 Standard Operation Binding Package 要求，保持单一 Link Resolver 与 Capability↔Callable 1:1 | 直接标准引用可进入 CA-SL Contract，但必须通过独立标准实现绑定发布，不能污染既有 MAS Owner package | IR-009；Issue #177；SR-038；ca-skills contract.schema.json Blob `d3521f4`；env-openamsm capability-contracts.schema.json Blob `3a6a904e` |
| 2026-12-01 | 0.1.3 | ChatGPT / GPT-6.2 | §5.2 | 从 MAS Owner `manifest.json` 精确回填 7 个 notPublished legacy Callable，保留 2 个 retired N1 Parser 与 1 个 internal-only Reconcile 的边界 | 让 MAS 22/22 公共接口与所有未发布/退役/内部项都有明确目录身份 | IR-009；Issue #177；env-openamsm owner-mas-1.6.0 manifest Blob `7128c13` |

| 2026-12-01 | 0.1.4 | ChatGPT / GPT-6.2 | 文档头部 | 补齐全局 review_scope 继承声明与唯一局部非目标声明，满足治理规范 §11.7 | 修复 Review Context formal-header validation，避免正式需求文档缺少必需元数据 | Issue #177；PR #184；治理规范 §11.7 |
| 2026-12-01 | 0.1.5 | ChatGPT / GPT-6.2 | §4.4～4.7、§8 | 将标准 Operation 清单从 TS 29.502 扩展为四文件 Source Bundle 的 53 项完整清单；新增 TS 29.510 14 项、TS 29.518 23 项及代码实现候选证据 | 完整覆盖当前四个独立版本源文件，区分 40 Service Operation 与 13 callback，避免误称仅有 16 项 | IR-009；Issue #177；env-openamsm source snapshot `989e064`；TS29510 Blob `59d115e`；TS29518 Blob `b695453` |
| 2026-12-01 | 0.1.6 | ChatGPT / GPT-6.2 | §4.4 | 为 TS 29.502 的 8 个实现候选补充 AMF/SMF builder 与 handler 的固定源码 Blob、行号和 operation 对应关系；状态仍保持 candidate | 让 18 个实现候选均有明确源代码入口，同时不把静态符号存在误报为 Runtime/Agent 可用 | IR-009；Issue #177；OpenAMSM 2.8.0 source snapshot `989e064`；src/amf/sbi-path.c Blob `3cd1bd4`；src/smf/nsmf-handler.c Blob `3de7404`；src/smf/nsmf-build.c Blob `e37a35c` |
| 2026-12-01 | 0.1.7 | ChatGPT / GPT-6.2 | §4.1、§5.1～5.3、§8 | 修正 MAS Owner 22 项分类：`mas.*` 是 Owner namespace，不等于已证明的 OpenAMSM Extension；增加 22 项标准等价性分类门槛和 AC-038-11 | 防止未覆盖 TS29.512/Charging/PFCP/UECM 等相关标准时，把所有 MAS Owner ID 先验归类为扩展 | IR-009；Issue #177；SR-038；MAS Owner 1.6.0 manifest / CapabilityContracts |
| 2026-12-01 | 0.1.8 | ChatGPT / GPT-6.2 | §4.3～4.7、§8 | 将单一实现状态拆分为 OpenAMSM source-side implementation、CA Client Tools operation-specific SBI client binding、Agent exposure 三个独立维度；核对 Provider Catalog v3 的 Generic SBI foundation 与 0/40 production binding；修正 Nnrf DeregisterNFInstance 的 route/FSM 实现证据与 19/34 统计 | 防止将服务端实现、客户端能力、通用执行器和 Agent 可调用状态混为一谈；避免因未检查 FSM 或仅检查 transport 而误判 Operation 状态 | IR-009；Issue #177；ca-schemas PR #2（closed，仅历史）；ca-client-tools@950067ba；OpenAMSM@989e064 |
| 2026-12-01 | 0.1.9 | ChatGPT / GPT-6.2 | §4.2～4.7、§7～9、§8 | 将 Standard Operation Binding Package 改为 provider-neutral，分别 pin implementation package 与 callable publishing package；校正 Nsmf 16 项均 static_audit_passed 的实际 Inventory 基线；增加只读 GetNFInstance 首批 Pilot 与 307/308 typed redirect 验收 AC-038-13 | 防止把 CA Client Tools 的逐项实现误归到 OpenAMSM Owner；统一 SR 与 ca-schemas Inventory 的核验等级；避免把 3GPP 标准 redirect 误报为协议错误 | IR-009；Issue #177；ca-schemas PR #2 R4；ca-client-tools@950067ba；OpenAMSM@989e064 |
| 2026-12-01 | 0.1.10 | ChatGPT / GPT-6.2 | §4.3、§4.7、§8、AC-038-10 | 将 Inventory Schema v2 明确为可演进数据 Schema，要求允许未来 Provider 版本、非零 Binding 与 AVAILABLE 状态；修正 GetNFInstance 的 NFProfile 本地 Schema 与 CommonData 跨文件 `$ref` 边界 | 避免 Schema 将当前快照固化为永远不变的常量，并准确描述首批 Pilot 的 Schema 依赖闭包 | IR-009；Issue #177；ca-schemas PR #2（closed）/ CI #46607943769（历史）；ca-client-tools@950067ba |
| 2026-12-03 | 0.1.11 | Codex / DeepSeek Harness（独立源码复核） | 文档头、§2.1、§3.4、§4.3～4.7、§6、§8 | 按 ca-schemas main `e5a9fd41` 修正目录口径：55 Operation（40 Service + 15 callback；按 TS 17/15/23/0），新增 2 个未声明 operationId 的 callback（`smContextStatusNotification`、`onNFStatusEvent`）并为其定义 callback key + JSON Pointer 身份；状态改为 19 implemented / 34 not_implemented / 2 not_verified；Provider 2.0.0 发布状态按 `ca-client-tools v2.0.0`（2026-12-02）更新，保留 Compiler `/2`/Host/E2E NOT_RUN；把已关闭的 ca-schemas PR #2 证据替换为 main/PR #3 | 上一版 53 口径来自 #184 基线且与已经发布的 55 项 inventory 不一致；未实现的标准 callback 不得被丢弃；Provider Release 已存在但产品资格化未完成 | Issue #177；PR #188；ca-schemas `e5a9fd41`/PR #3；ca-client-tools v2.0.0 |
