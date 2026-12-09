# Issue #223：NAS Decode→Owner 契约方案对比与阻塞边界决策

> 文档类型：跨仓契约方案对比 / 字段权威矩阵 / 阻塞边界决策（**技术建议，NOT APPROVED**）
> 日期：2026-12-09
> 作者：Stage-M remediation analysis；2026-12-09 architecture refresh
> 状态：`DESIGN-REFRESHED` / `NOT_APPROVED`。原始 Stage-M 分析仍作为历史证据快照；2026-12-09 的工具契约架构刷新见 §7。仅更新本仓设计文档与 #223 Issue，不实施代码、不修改任何冻结契约或其他仓库。
> 当前设计基线：`docs/issue-223-decode-owner-contract-decision-20261209.md` §7；§3–§4 为原始方案比较，已由 §7 明确修订并取代。

---

## 0. 固定基线（本文件全部结论的 SHA 锚点）

所有 SHA 均由本地仓库 `git rev-parse` 实测；无法由本地证据证明的关联一律标注 `UNVERIFIED`。本文件只读这些基线，**不授权**修改其中任何一项。

| 组件 | 引用 | 实测 SHA / 值 | 验证方式与说明 |
| --- | --- | --- | --- |
| ca-agent-next（Next）PR #221 | `feat/sr-010-create-ingress-e2e` | 原始 Stage-M 证据快照 `e7806ecd0264f1a93999b09a25086d49b47befaa`；实际执行 Host `ad704d3662faca205b5d1c2f088e7e52df36056c`；Provenance 证据 Head `d801d63c969fb901949ad1540e8d6147b29f38b2`；本次设计刷新后的 PR Head `a8712bda0c1409a73f940edbe14aa4be78599bd5` | GitHub PR #221 已核验为 OPEN / Draft，Base `main`；本行区分历史执行快照与当前文档 Head，不将它们混为同一运行版本 |
| ca-skills PR #105 head | `41c19872dbc93231bcd31df2e8a509f1eceaf21a` | `41c19872dbc93231bcd31df2e8a509f1eceaf21a` | 本地克隆 `.agent-tmp/ca-skills-41c19872` 实测。**注意**：`tests/e2e/artifacts/ca-sl-1.6.0/PROVENANCE.md` L9 记录 Skill 源为 `ca1fe1c8`（41c19872 的祖先），`.agent-tmp/skill-validation/artifacts/summary.json` 记录 build 时 head 为 `fec57a7` 且 dirty；三者的字节等价性 `UNVERIFIED`（见 §6.4） |
| ca-client-tools main | `5ba1f490b2364f0216937b9ab78cc8b0400f506f` | `5ba1f490b2364f0216937b9ab78cc8b0400f506f`（`origin/main`） | `git rev-parse origin/main`；本地 `main` ref 过期（`7bcb2614`），以 `origin/main` 为准 |
| ca-client-tools PR #59 head | `6ac964561406353e4699a0bb6213c998e37c7ea9` | `6ac964561406353e4699a0bb6213c998e37c7ea9` | 分支 `feat/issue-58-owner-delta-inventory-20261207`；含 Owner 1.6.0 快照、lifecycle callable closure 与 runtime-bindings sidecar |
| Owner MAS 1.6.0 发布 | `env-openamsm` tag `owner-mas-1.6.0` | tag → commit `989e064cc02d4851d1e334a226bbcfd37524d5a3`；`publicationDigest=sha256:630e8206157344b21fc42cb58dc4322f3c6fc5da4b8ed99fd743f2b8eefa061b`；`manifestDigest=sha256:8fa47d2b9b0e8ac67540ff7c8411415fad11efaaa21f5f5a94e1c69a96e488a5` | `git rev-parse owner-mas-1.6.0^{commit}`；digests 取自 `tests/e2e/artifacts/ca-sl-1.6.0/installed/owner-mas-1.6.0/manifest.json` 与 `tests/e2e/artifacts/provider/runtime-bindings-owner160.yaml`，两处一致 |
| ca-skill-compiler v3.0.0 | `v3.0.0` | commit `15935d345f153e7898a59089480131145109b27a`；二进制 `skillc2_v3.0.0_windows_amd64.exe` sha256 `65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342` | `git log -1 15935d34` 实测；二进制 digest 取自 `tests/e2e/artifacts/ca-sl-1.6.0/PROVENANCE.md` L12 |
| Provider Interface Package | ca-client-tools v3.0.0 | zip sha256 `6f7f98d5f3b50ea8b286962be560ee4576d0f9689ce106bc6f37854d7493c319` | `tests/e2e/artifacts/ca-sl-1.6.0/PROVENANCE.md` L15 |
| Provider runtime-bindings sidecar（M2 使用） | PR #59 `artifacts/issue58/sidecar160/runtime-bindings.yaml` | sha256 `bcd838a8e8b7e77de58a17cbd3435cc0be5b2ce72da4ae74be352453a817a3b3`，99,954 bytes，22 bindings（21 MUTATION + 1 READ） | `tests/e2e/artifacts/provider/PROVENANCE.md` L13-L16；Host 副本在 `tests/e2e/artifacts/provider/runtime-bindings-owner160.yaml` |
| Compiler /2 契约 | connectionagent.io/compiler-artifact/2 | 状态 `FROZEN`（Tag/Gate C 验收 NOT_RUN） | `docs/SR/SR-013-Compiler已检查when与发布产物.md` §0.C/L55-L56：`contracts/2/contract-package.json.status=FROZEN`，PR #94 merge `deb3f31d` |

**冻结边界（本任务明确禁止修改）**：CA-SL 1.6.0 语言规范与 ca-skills `ca-sl-1.6.0` Release、Compiler `/2` 机器契约与 Compiler v3.0.0、已发布的 Owner `owner-mas-1.6.0`（含 tag/publish digest）。任何会改变这三者字节或语义的动作都必须另立新版本/新设计门，而不是"就地修补"。

**本文件用到的来源缩写**（矩阵"权威来源"列使用）：

| 缩写 | 含义 |
| --- | --- |
| `P-NAS` | Provider v3 Codec NAS 5GSM 输出 Schema `urn:wtlab:ca-client-tools:openamsm:codec-nas-5gsm-decode-output:v3`，文件 `contracts/provider-bindings/v3/schemas/codec/nas-5gsm-decode-output.schema.json`（ca-client-tools@5ba1f49） |
| `P-N2` | Provider v3 Codec N2 SM Transfer 输出 Schema `...:codec-ngap-n2-sm-transfer-decode-output:v3`，同目录 |
| `P-OP` | Provider 源码 operation 语义：`protocol/nas5gsm/modify.go` L28-L44（PR #59 目录） |
| `SK-PRED` | ca-skills@41c19872 `skills/<skill>/assurance/predicates.yaml` |
| `SK-PROC` | ca-skills@41c19872 `skills/<skill>/assurance/procedure.yaml` |
| `SK-SCHEMA` | ca-skills@41c19872 `skills/<skill>/schemas/*.schema.yaml` |
| `OWN-*` | Owner `owner-mas-1.6.0` 发布的 input/output Schema（`urn:openamsm:mas:v2:*`）；PR #59 快照 `contracts/owner/openamsm-mas/1.6.0/schemas/`，与冻结的发布摘要对应 |
| `SBI-OAS` | 3GPP TS 29.502 `SmContextCreateData`，env-openamsm 固定 commit `dc83ccbf5be54dcc7112dd43ba95ea6fa5975550` 的 r19 原版 OAS（git blob `3572be0315a782691ce8b5546b7bc1d5b22fcd64`，见 CA-SL 1.6.0 规范 L483） |
| `SPEC` | `docs/规范/CA-SL 1.6.0完整语言规范.md` |
| `E2E` | `artifacts/acceptance/20261209-sr010-lifecycle-full/`（Stage-M 真实实验证据） |

---

## 1. 字段权威矩阵

> 类型均按发布 Schema 原值记录。`已消费` 只表示"该字段进入 Gate 或被 Owner 调用接受"；`已绑定` 表示该字段的值真正确立 Owner 参数值。本矩阵严格区分两者。

### 1.1 Create 腿（N1 5GSM 0xC1 → `establish-pdu-session-mas` → Owner Create 序列）

| 业务参数 | SBI 输入 | Decode 输出字段/类型 | Gate/谓词条件 | Owner 参数/类型 | 权威来源 | 当前是否已消费 | 差距 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PDU Session ID（PSI） | `SmContextCreateData.pduSessionId`（integer，SBI 范围 0..255；Skill request 限 1..15） | `header.pduSessionIdentity`：integer 1..15；`header` 整体为**可选**，存在时三个子字段均 required | `pdu.establish.n1_request_admitted`：`has(decoded.header) && decoded.header.pduSessionIdentity == pduSessionId` | `psi`（integer 1..15）：`SC.CREATE_SM_CONTEXT` 等全部 Create op | SBI-OAS；P-NAS L65-L86；SK-PRED L27-L43；OWN `sc-create_sm_context.input.schema.json` | **已消费**（相等门禁强制）；Owner 参数仍绑定 `inputs.pduSessionId`，不是 header | header 可选 ⇒ 不能作为 SourcePath，只能做相等门禁；无"值绑定"语义 |
| PDU Session Type | **无 SBI 字段**（`SmContextCreateData` 无 `pduSessionType`；该业务事实只存在于 0xC1 NAS） | `projection.pduSessionType`：integer（Schema 未给 bounds；真实抓包值 `1`） | `has(decoded.projection.pduSessionType) && decoded.projection.pduSessionType == 1` | `pduSessionType`（string，**const `"IPV4"`**）：`PA.CREATE_SM_POLICY`、`PA.UPDATE_SM_POLICY`、`UPN.CREATE_UP_SESSION` | SBI-OAS；P-NAS L187-L190；SK-PRED L27-L43；OWN 对应 input schema | **部分已消费**：gate 证明"是 IPv4 代码 1"，随后 Skill 用固定字面量 `"IPV4"`；不是 int→string 值绑定 | int code → string const 的映射由 gate+固定字面量完成；CA-SL 不能做 int→string，也不能把代码当字符串传给 Owner |
| DNN | `SmContextCreateData.dnn`（string） | **0xC1 profile 不声明**（`profile-field-ownership` 只把 dnn/snssai 声明给网络到 UE 的 Accept） | 无 | `dnn`（string）：多个 Create op | SBI-OAS；P-NAS L90；ca-skills `docs/skills/decode-semantic-consumption-1.6.0.md` L33-L42 | 已消费（SBI 源） | **有意由 SBI 提供，不是缺陷**；不得要求 0xC1 解码出 DNN |
| S-NSSAI | `SmContextCreateData.sNssai`（object `{sst:integer, sd:string}`） | **0xC1 profile 不声明**（同上） | 无 | `sNssai`（object；sd 6 位 string） | SBI-OAS；P-NAS L251-L260；同上 | 已消费（SBI 源） | **有意由 SBI 提供，不是缺陷** |
| SSC Mode（可选项） | 无 | `projection.sscMode`：integer | 未消费（本 Goal 为 IPv4-only） | 无（Owner 1.6.0 Create op 不要求） | P-NAS L261-L264 | 未消费（设计内） | 不属于 #223 差距 |

补充事实：Create 腿的 Stage-M 证据里 **解码真实存在**（Provider 返回 0xC1：`messageType=PDU_SESSION_ESTABLISHMENT_REQUEST`、`PSI=6`、`projection.pduSessionType=1`、`status=SUCCESS`、`qualified=true`；见 `host-create-full-run.json` 的 `providerResponses["68a98f73…"]`，L2441 起，messageType L2474、pduSessionType L2481），但该腿的 **谓词执行层是 harness 值判定/回执门控**（`host-create-full-run.json#predicateEvaluator` 的 `calls` 为空；`#testDoubles.whenEvaluator=TEST_DOUBLE_WHEN_RUNTIME`），因此 **`pdu.establish.n1_request_admitted` 在 Stage-M 中并未被产品 CEL 执行**。

### 1.2 Modify 腿（N1 5GSM 0xC9 → `modify-pdu-session-mas` → `mas.upn.up.qos.delta`）

| 业务参数 | SBI 输入 | Decode 输出字段/类型 | Gate/谓词条件 | Owner 参数/类型 | 权威来源 | 当前是否已消费 | 差距 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PSI | Host 归一化的 `pduSessionId`（integer 1..15；来自 SBI/上下文，不是 NAS） | `header.pduSessionIdentity`：integer 1..15（header 可选） | `pdu.modify.n1_request_admitted`：`has(decoded.header) && decoded.header.pduSessionIdentity == pduSessionId` | `psi`（integer 1..15） | P-NAS；SK-PRED L45-L63；OWN `upn-modify_qos_delta.input.schema.json` | **已消费**（相等门禁）；Owner `psi` 取 `inputs.pduSessionId` | header 可选 ⇒ 不能作 SourcePath；无值绑定 |
| **QoS Flow 操作码** | **无对应 SBI 字段**（NAS-only 业务事实） | `projection.requestedQosFlows[0].operation`：**integer，required**；语义 1=Create / 2=Delete / 3=Modify | **Gate 完全不检查**。`pdu.modify.n1_request_admitted` 只检查 `size(...) == 1`、无未授权 5QI，不读 `operation`（SK-PRED L60-L63） | **Owner 无操作码输入**；`qos_flows_delta` 是 string **const `"1"`**（"存在 QoS delta"标记，不是 1/2/3 操作码） | P-NAS L207-L224；P-OP L28-L44；SK-PRED L45-L63；SK-PROC L71-L79；OWN schema | **未消费**（最严重） | **单点决定性差距**：qualified 的 Delete(2)/Create(1)/未知/缺失操作码可通过 gate，随后仍调用"改 QoS"的 Owner delta；见 §2(b) |
| QFI | `inputs.qosTarget.qfi`（string，Host 归一化；provenance 未验证） | `projection.requestedQosFlows[0].qfi`：integer，required | 无值比较（只有 `size==1`） | `qfi`（string，minLength 1） | P-NAS；SK-PROC L71-L79；OWN schema | **未从 Decode 消费**；Owner 取 `inputs.qosTarget.qfi` | int↔decimal-string + 数组元素访问；CA-SL 1.6.0 不可表达 |
| 5QI | `inputs.qosTarget.five_qi`（string，Host 归一化；**授权来源未验证**） | Requested QoS **永不发布授权 5QI**：5QI 若存在只进入 `fiveQiWithoutAuthorization`（integer），并置 `requestedQosHasUnauthorizedFiveQi=true`；该结果永不 qualified | gate 要求 `requestedQosHasUnauthorizedFiveQi` 缺失或 false；**不检查** `inputs.five_qi` 的授权来源 | `five_qi`（string，required） | P-NAS L207-L228；SK-PRED L45-L63；SK-PROC L71-L79；OWN schema；SKILL.md L38-L44 | **未从 Decode 消费**；Owner 仍收到 Host 提供的 `"9"`（Stage-M 真实值） | 两层差距：① 0xC9 的 5QI 在语义上不可授权，不能作为 Owner 来源；② 当前 gate 只保证"请求里没有未授权 5QI"，**不保证转发的 `five_qi` 已由策略授权**——"no unauthorized 5QI forwarding" 尚未机制化 |
| GFBR UL | `inputs.qosTarget.gfbr_ul`（string，bps 十进制） | `...gfbrUplinkBps`：integer（bps） | 无值比较 | `gfbr_ul`（string，bps 十进制） | P-NAS L217-L221；SK-PROC L71-L79；OWN schema | **未从 Decode 消费** | int↔decimal-string + 数组元素访问；单位一致（均为 bps），只差类型 |
| GFBR DL | `inputs.qosTarget.gfbr_dl`（string） | `...gfbrDownlinkBps`：integer | 无 | `gfbr_dl`（string） | 同上 | **未从 Decode 消费** | 同上 |
| MFBR UL | `inputs.qosTarget.mfbr_ul`（string） | `...mfbrUplinkBps`：integer | 无 | `mfbr_ul`（string） | 同上 | **未从 Decode 消费** | 同上 |
| MFBR DL | `inputs.qosTarget.mfbr_dl`（string） | `...mfbrDownlinkBps`：integer | 无 | `mfbr_dl`（string） | 同上 | **未从 Decode 消费** | 同上 |
| PTI（上下文项，非必需） | 无（Owner delta 无 pti 参数） | `header.procedureTransactionIdentity`：integer 0..254 | 未检查 | 无 | P-NAS | 未消费（无 Owner 参数） | 不属于 Modify 主差距；仅说明 header 中的 PTI 是证据 |

Stage-M 真实值（`decode-provider-response.json` / `host-run-modify.json#positiveObservation`）：
- Decode：`PSI=6`、`PTI=1`、`operation=3`、`qfi=1`、`gfbrUplinkBps=200000`、`gfbrDownlinkBps=400000`、`mfbrUplinkBps=500000`、`mfbrDownlinkBps=1000000`，**无 5QI**。
- Owner 调用：`qfi="1"`、`five_qi="9"`、`gfbr_ul="200000"`、`gfbr_dl="400000"`、`mfbr_ul="500000"`、`mfbr_dl="1000000"`、`qos_flows_delta="1"`。
- 证据文件显式标注 `claimedAsProof=false`、`coincidence`/`notProven`：数值在场景构造上刻意一致，**不是语言层证明**。

### 1.3 Release 腿（N1 5GSM 0xD1 → `release-pdu-session-mas` → `mas.ssm.n1.release.build` → …）

| 业务参数 | SBI 输入 | Decode 输出字段/类型 | Gate/谓词条件 | Owner 参数/类型 | 权威来源 | 当前是否已消费 | 差距 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PSI | Host 归一化的 `pduSessionId`（integer 1..15） | `header.pduSessionIdentity`：integer 1..15（header 可选） | `release.n1_request_admitted`：`has(decoded.header) && decoded.header.pduSessionIdentity == pduSessionId` | `psi`（integer）：`SSM.BUILD_RELEASE_COMMAND` 及后续 cleanup ops | P-NAS；SK-PRED L30-L44；OWN `ssm-build_release_command.input.schema.json` | **已消费**（相等门禁）；Owner `psi` 取 `inputs.pduSessionId` | header 可选 ⇒ 无值绑定 |
| PTI | `inputs.pti`（Skill request **string**；实际由 harness 命令行整数 `--pti` 经 Python `str()` 转换） | `header.procedureTransactionIdentity`：integer 0..254 | **Gate 不比较 PTI**：`release.n1_request_admitted` 只检查 status/messageType/lifecycle/direction/qualified/header PSI（SK-PRED L30-L44） | `pti`（string，minLength 1）：`SSM.BUILD_RELEASE_COMMAND` | P-NAS L65-L86；SK-PRED；SK-PROC L59-L73；OWN schema；`scripts/e2e/m2_host_release_live.py` L520-L524 | **未从 Decode 消费**；Owner 取 `inputs.pti` | int↔decimal-string，且 header 可选不能作 SourcePath；Stage-M 中 `inputs.pti="1"` 与 decoded PTI=1 只是巧合相等，无相等证明 |
| N2 Cause | 无（Release 的 N2 命令由 Owner 构建） | ① 0xD1 的 `projection.cause5gsm`：integer（本抓包无）；② Owner 构建 N2 后经 `P-N2` 解码：`projection.cause` = `{choice:string, value:integer}`（真实值 `{choice:"CauseNas", value:0}`） | `release.n2_command_built` 只检查 `protocol/status/root/lifecycle/direction/qualification.qualified` 与 `command.n2_sm_info_type`（SK-PRED L64-L78），**不检查 cause** | **Owner 无 cause 输入**；cause 由 Owner 构建进 `n2_sm_hex` | P-N2 L53-L85；SK-PRED L64-L78；OWN `ssm-build_release_command.output.schema.json` | **未消费**（仅证据） | 不影响 happy-path 绑定；但"cause 语义未验证"仍是证据缺口，不应声称已消费 |
| 5GSM Cause（0xD1 内） | 无 | `projection.cause5gsm`：integer（可选） | 未检查 | 无 | P-NAS L156-L159 | 未消费 | 仅证据；本抓包 0xD1 为 4 字节无 cause |

Stage-M 真实值（`release-host-run.json`）：
- 0xD1：hex `2e0601d1`（4 B，sha256 `f3a0b9e1…`），`PSI=6`、`PTI=1`、`status=SUCCESS`、`qualified=true`、`projection={}`。
- Owner build：`psi=6`、**`pti="1"`**（string）、`release="1"`、`trigger=1`；N2 解码 `root=PDUSessionResourceReleaseCommandTransfer`、`cause={choice:"CauseNas", value:0}`。
- 该 run 的 `pti` 来源是 harness 参数（`m2_host_release_live.py` L1111 `--pti` type=int default=1，L740 `"request.pti": self.args.pti`），不是 decode header。

---

## 2. 已核实的精确差距

### (a) Modify 的 Owner 参数仍来自 `inputs.qosTarget`，不是 Decode `requestedQosFlows[0]`

`skills/modify-pdu-session-mas/assurance/procedure.yaml`（ca-skills@41c19872）L61-L79：

```yaml
  # Owner QoS-delta mutation. The arguments below come from the Host-normalized
  # inputs.qosTarget, NOT from the decoded N1 projection: ...
  apply_qos_delta:
    operation:
      capability: mas.upn.up.qos.delta
      arguments:
        ue_identity: inputs.supi
        psi: inputs.pduSessionId
        qos_flows_delta: "1"
        qfi: inputs.qosTarget.qfi
        five_qi: inputs.qosTarget.five_qi
        gfbr_ul: inputs.qosTarget.gfbr_ul
        gfbr_dl: inputs.qosTarget.gfbr_dl
        mfbr_ul: inputs.qosTarget.mfbr_ul
        mfbr_dl: inputs.qosTarget.mfbr_dl
```

- 编译产物同构：`tests/e2e/artifacts/ca-sl-1.6.0/modify-pdu-session-mas/skills/modify-pdu-session-mas/compiled/procedure.json` 中 `apply_qos_delta.operation.arguments` 全为 `inputs.qosTarget.*`。
- 唯一"值相等"证据在 harness：`scripts/e2e/m2_host_modify_live.py` L1586-L1628 用 Python 的 `_same_decimal()` 把 decoded integer 与 Owner decimal string 比较，并在 L1607-L1628 明确记录 `"claimedAsProof": False`；L1644-L1654 再次声明 `decode -> Owner value equality is NOT proven`。
- 结论：**Skill/编译产物层没有任何从 Decode 到 Owner 的值绑定**；Stage-M 中 QFI/GBFR/MFBR 的数值相同是场景构造，不是契约行为。

### (b) Modify gate 不检查 QoS flow 操作码 ⇒ qualified 的 Delete(2) 可通过并改为改 QoS

`skills/modify-pdu-session-mas/assurance/predicates.yaml` L45-L63 的 CEL 全文（逐行照录）：

```yaml
  pdu.modify.n1_request_admitted:
    parameters:
      - decoded: provider::urn:wtlab:ca-client-tools:openamsm:codec-nas-5gsm-decode-output:v3
      - pduSessionId: integer
    evaluator:
      type: cel
      expression: >-
        decoded.protocol == "NAS_5GSM" &&
        decoded.status == "SUCCESS" &&
        decoded.messageType == "PDU_SESSION_MODIFICATION_REQUEST" &&
        decoded.lifecycle == "MODIFY" &&
        decoded.direction == "UE_TO_NETWORK" &&
        decoded.qualification.qualified == true &&
        has(decoded.header) &&
        decoded.header.pduSessionIdentity == pduSessionId &&
        has(decoded.projection.requestedQosFlows) &&
        size(decoded.projection.requestedQosFlows) == 1 &&
        (!has(decoded.projection.requestedQosHasUnauthorizedFiveQi) ||
         decoded.projection.requestedQosHasUnauthorizedFiveQi == false)
```

- 该表达式**没有**任何 `requestedQosFlows[0].operation` 条件；Skill 自己的 `SKILL.md` L99 只把整条数组标注为"enforced (exactly one)"，L101 把元素字段标注为 BLOCKED，`docs/skills/decode-semantic-consumption-1.6.0.md` L102 明确写行 14b："`operation` … **not consumed and NOT expressible as a guard** … a qualified single-flow **Delete** request would pass admission and invoke the modify delta. Documented residual semantic risk"。
- 同一 `procedure.yaml` L73 固定发 `qos_flows_delta: "1"`；Owner 1.6.0 的 `upn-modify_qos_delta.input.schema.json` 也把它约束为 `const: "1"`。该值是"存在 QoS delta（改 QoS）"的标记（`env-openamsm` `docs/scheme-c-owner-qos-delta.md` L12-L18、`src/smf/mas/upn/upnode.c` `modify_has_delta()`），**不是** 3GPP 的 1/2/3 操作码。Provider 对操作码有明确语义（`protocol/nas5gsm/modify.go` L28-L44：`QoSFlowOperationCreate=1`、`Delete=2`、`Modify=3`，`Valid()` 只接受这三者）。
- 因此失败语义缺口是：qualified 的 `operation=2`（Delete）或 `operation=1`（Create）或未知/缺失，都会通过 `decode_n1` postcondition，随后对 Owner 发起"修改 QoS"的 MUTATION。**这条路径必须在任何 Owner 变更之前停止**，但当前契约表达不了。

### (c) Release PTI 来自 `inputs.pti`，与 Decode header PTI 没有已证明的相等

`skills/release-pdu-session-mas/assurance/predicates.yaml` L30-L44 只把 Header 的 PSI 纳入 gate（全文见 §1.3 行）；`header.procedureTransactionIdentity` 一次都没有出现。对应地，`procedure.yaml` L55-L73：

```yaml
  # The single PTI binding occurrence; builds N1 0xD3 and the N2 release command.
  # pti comes from the Host-normalized inputs.pti, not from the decoded N1 header: the
  # language cannot bind/compare the decoded integer PTI (see predicates.yaml BLOCKED
  # note). Execution-path only; the decode→Owner PTI binding is NOT claimed.
  build_command:
    operation:
      capability: mas.ssm.n1.release.build
      arguments:
        ...
        pti: inputs.pti
```

- 同文件 L43-L53 的注释明确写着"language cannot bind or strictly compare the decoded integer PTI with the Owner decimal-string pti input"。
- Owner Schema `ssm-build_release_command.input.schema.json`：`pti` = `{"type":"string","minLength":1,"maxLength":255}`；`psi` = integer 1..15。
- harness 侧用 Python 做了本应由语言/契约做的转换：`scripts/e2e/m2_host_release_live.py` L520-L524 `resolved["pti"] = str(resolved["pti"])`，注释自称 "Normalize only this declared wire type"。
- Stage-M 中 `inputs.pti="1"` 与 decoded PTI=1 相等，但这是 harness 输入（`--pti` 整数 1）与真实 0xD1 header 的巧合，**不构成 decode→Owner 绑定证明**。

### (d) CA-SL 1.6.0 无法表达 int↔decimal-string、数组元素访问与跨类型比较；Compiler 不校验谓词 CEL 体

规范层（`docs/规范/CA-SL 1.6.0完整语言规范.md`）：

- L156：`arguments` 值**只允许**受支持 SourcePath 或标量字面量；不支持动态表达式、隐式转发、自动 null。
- L232（EBNF）：`Expression = SourcePath | ScalarLiteral ;`
- L398-L404 的 1.6.0 CEL Profile（冻结候选）：
  - L399 允许：布尔/确定性标量常量、静态字段点访问、括号、`!`、`&&`、`||`、`==`、`!=`、**同数值类型比较**、`has(x.field)`、`size(x)`。
  - L400：`has` 仅检查已声明属性是否存在；`size` 仅适用于 string/array。
  - L402：**禁止**宏/推导式、**动态索引**、切片、对象构造、动态成员名、反射、**自定义函数**、时间、随机数和外部数据。
  - L403：int64 与 double 不隐式混合；不能证明类型安全时拒绝或运行期 UNKNOWN。
- 由上三条可直接推出：`string(x)`/`int(x)` 这类转换被"禁止自定义函数"排除；int 与 string 的 `==` 不是"同数值类型比较"，无匹配重载；`requestedQosFlows[0]` 属动态索引，被禁止；`header` 是可选项，没有 `has` 守卫不能读，且它不是可作 SourcePath 的静态字段路径。
- L133/L463 还规定：用于 SourcePath 的本地对象节点必须闭合（`additionalProperties:false`），数组 `items` 只允许单一 Schema（无 tuple）——数组元素上的标量路径不是受支持的 SourcePath 形态。

证据层（ca-skills@41c19872）：

- `skills/modify-pdu-session-mas/SKILL.md` L104-L121：最小语言/契约缺口三条（无 int→decimal-string / 跨类型比较；无数组元素访问；Compiler 3.0.0 不解析/不类型检查 Predicate `evaluator.expression` 体）；末尾给出两种合规修法：CA-SL Profile 扩展，或 Provider/Owner 契约变更。
- `skills/release-pdu-session-mas/SKILL.md`/`predicates.yaml` L18-L29 对 PTI 同样 BLOCKED。
- `docs/skills/decode-semantic-consumption-1.6.0.md` L110-L132：三条最小阻塞（decimal-string projection/conversion、array element access、predicate expression compilation），并明确"Provider-side alternative also closes rows 12/13/18（Codec projects canonical decimal strings）；Owner-side alternative is an Owner callable that exposes the normalized target"——这正是本文件 §3 的 A/B/C 选项来源。

Compiler 证据（`ca-skill-compiler@15935d34`）：

- `internal/sl16/procedure.go` L599-L627：1.6.0 谓词解析只校验 evaluator 结构与类型（`type: cel|script`、`expression|script` 非空），把 `expression` 作为字符串 `definition.Body` 收下，**不解析、不类型检查 CEL 体**。
- `internal/compiler/cel_check.go` L108-L159 确实有 CEL 校验，但它只被 `internal/compiler/inherited_semantics.go` L194 调用，属于旧版（v1alpha4）继承语义路径；1.6.0 的 `ParsePredicates`（`internal/sl16/procedure.go` L432 起）不经过它。因此 `check`/`build`/`verify` 全绿（`.agent-tmp/skill-validation/artifacts/summary.json`：三包 0 diagnostics）**不证明谓词 CEL 可编译或类型安全**。

### (e) 产品 Host 没有 CEL 运行时，Stage-M 的 gate 是 harness 值判定

- `src/ca_agent_next/runtime/procedure.py` L603-L621 只定义 `PredicateEvaluator` **Port**（"The formal implementation binds the Assurance's predicate programs …"）；本仓库没有该 Port 的产品实现，也没有 CEL 求值器。
- Stage-M 的 Modify/Release 使用 harness 值判定器：`scripts/e2e/m2_host_modify_live.py` L438-L460 自称 "The Host repo ships no CEL runtime … evaluated by this explicit, value-based evaluator"；`host-run-modify.json#predicateEvaluations` 与 `decode-gate-evaluations.json` 就是它生成的。Create 腿更明确：`host-create-full-run.json#predicateEvaluator.calls = []`，`#testDoubles` 标注 "TEST_DOUBLE_WHEN_RUNTIME / HARNESS_VALUE_BASED"。
- 因此 #223 的 decode 数据消费维度不仅缺语言能力，也缺**产品 CEL 执行通道**；两者都必须由各自 issue 跟踪（#222 维度已单独 BLOCKED）。

### (f) Provider READ 的 Host observation 输出信封与 Codec 输出 Schema 的投影未在契约层闭合

- `P-NAS` 的 `$id`/Schema 描述的对象是 **Decode Result 本身**（`protocol/status/projection/qualification/...`），Provider v3 binding 也把 `outputSchema` 指向它（`contracts/provider-bindings/v3/provider-bindings.yaml` L266-L275）。
- 但 Stage-M 中 Host 拿到的 `decode_n1.observation.output` 是 Provider 响应帧 `{"httpStatus":200,"response":{...}}`（`decode-provider-response.json`、`host-run-modify.json#decodeGate.evaluation.resolvedArguments[0]`，含 `__capabilityId/__stage/__invocationId` 包装）；ca-skills 授权的 CEL 却按 `decoded.protocol` 直接读结果对象。
- harness 通过 Python 显式解包（`m2_host_modify_live.py` L539-L547："the decoded object is the frame's real `response`"）才让 gate 工作；Release harness 同样 `output.get("response")`（`m2_host_release_live.py` L580-L585）。这属于 **harness 适配**，不是产品契约投影；产品 Host 如何把 Provider READ 响应投影到声明的 `outputSchema`，本地证据 `UNVERIFIED`。
- 影响：即使 Option A 提供规范化字段，Skill 的 SourcePath 也只能指向 Host 实际暴露的 observation output 类型；因此 Option A 必须同时闭合"Host 把 READ 响应投影为 Provider outputSchema"这一 Host 侧契约（Host repo 内变更，不触碰冻结契约）。

---

## 3. 原始三方案比较（历史分析；现行架构以 §7 为准）

> 说明：以下三案都必须守住 §0 的冻结边界。"最小"只按"能同时消除 §2 的绑定与操作码缺口、且不改冻结契约"的充分性衡量。

### 3.1 方案对照总表

| 方案 | 字段来源 | 类型 / 转换责任 | 消费者 | 失败语义（操作码 1/2/未知/缺失） | 证据形态 | 所属仓库 | 成本 / 风险 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **A. Provider 规范投影** | Provider Codec READ（0xC1/0xC9/0xD1）新增**规范化可绑定字段**：例如 `projection.requestedQosFlow`（单标量对象，decimal-string 的 `qfi/gfbr*/mfbr*`）+ `projection.qosFlowOperation`（封闭枚举串 `"CREATE"/"DELETE"/"MODIFY"`）；不改 v3 schema，只新增 `...-decode-output:v4` | 转换责任在 **Provider**：NAS 线值→规范 decimal string / 语义枚举；Provider 负责校验操作码合法性并在不合法时给 `NOT_QUALIFIED`/`INVALID` 诊断 | Skill 谓词（`qosFlowOperation == "MODIFY"`、`qfi == inputs.qosTarget.qfi` 等 string==string）+ Owner 参数（直接 SourcePath 绑定 decimal-string 字段） | Provider 必须对 `operation` 缺失/未知返回不可 qualified 的结果（fail closed），Skill gate 再强制 `== "MODIFY"`，两者都 Fail/UNKNOWN→FAILED，**在 Owner 变更前停止**；Delete(2)/Create(1) 被 gate 拒绝 | 新增 Provider 输出 Schema 版本 + 真实 0xC9 抓包矩阵（1/2/3/未知/缺失）+ Codec conformance + 新的 Host decode 证据 | `ca-client-tools`（Provider）+ `ca-agent-next`（Host READ 输出投影，可选但见 §2(f)）+ `ca-skills`（Skill 重编） | 中。无需改 CA-SL/Compiler/Owner 冻结物；但需 Provider 新版本发布、runtime-bindings sidecar 再生成、Skill/Compiler 复验；Provider 输出 Schema 是公开契约，新增版本会扩散到所有 Codec 消费方 |
| **B. Owner 输入契约调整** | Owner 新版本（如 `owner-mas-1.7.0`）把 QoS 输入改为 typed integer / 或提供"权威归一化回显"callable | 转换责任转移到 Owner（或 Owner 回显）；但 **CA-SL 仍无法从 `requestedQosFlows[0]` 取值**，所以 B 单独不闭合数组访问 | 新 Owner callable / 新输入类型的 Skill | Owner 无法在"未经 Decode 校验"的路径上替 Skill 判断操作码；即使加 operation 输入，Skill 仍读不到 decoded operation | 新 Owner 发布 + 新 input Schema + Provider 新 runtime bindings + Skill 重编 | `env-openamsm`（新 Owner 版本）+ `ca-client-tools`（bindings）+ `ca-skills` | 高。**必须新版本化**（已发布 `owner-mas-1.6.0` 不得修改）；跨 22 个 callable 的回归面最大；且只解决类型/权威来源，不解决语言取值路径，**单靠 B 不充分** |
| **C. 版本化语言能力扩展** | CA-SL 新版本（如 1.7.0）新增：数组元素访问、int↔canonical decimal-string 转换/比较、谓词表达式解析+类型检查+编译执行 | 转换责任在语言/Compiler/Host 运行时；Skill 直接写 `requestedQosFlows[0].qfi == ...` | Skill 谓词与 Owner 参数（SourcePath 直接指向数组元素字段） | 语言层可表达 `operation == 3` 等守卫；未知/缺失由 CEL 类型/运行期 UNKNOWN 处理，UNKNOWN→FAILED 失败关闭 | 新语言规范发布 + Publisher machine profile/Golden + Compiler 新版本 AC + 三 Skill 重编 + 产品 CEL 运行时证据 | `ca-agent-next`（规范）+ `ca-skills`（Publisher）+ `ca-skill-compiler`（Compiler）+ Host/Runtime | 最高。**在 1.6.0 内不可能完成**（已发布且冻结）；需要一整套语言版本化、Golden、Compiler 与运行时，迁移面覆盖所有 Skill；但它是唯一从根因上通用解决该类绑定问题的方案 |

### 3.2 原方案 A 详解（独立 canonical projection Schema；已由 §7 取代）

- **字段来源**：Provider Codec READ 的同一次解码结果新增一个**规范化投影**。建议形态（设计输入，非最终契约）：`projection.requestedQosFlow` 为单标量对象（`qfi`、`gfbrUplinkBps`、`gfbrDownlinkBps`、`mfbrUplinkBps`、`mfbrDownlinkBps` 均为 canonical decimal string；`operation` 为封闭语义枚举 `CREATE|DELETE|MODIFY`），并保留 `requestedQosHasUnauthorizedFiveQi`；**绝不**为 0xC9 生成"授权 5QI"字段。
- **类型与转换责任**：Provider 是 NAS 线格式的权威，转换（integer bps → decimal string、OpCode → 语义枚举）必须只发生一次且在 Provider 内；Skill 不转换、不猜值。
- **消费者**：Skill postcondition gate（`qosFlowOperation == "MODIFY"`、单元素、`qfi`/`gfbr*`/`mfbr*` 与 `inputs.qosTarget` 逐字段 string==string）+ `apply_qos_delta` 的 Owner 参数可改为绑定 decode 投影（`decode_n1.observation.output.<规范化字段>`），从而把"值绑定"做成真绑定而不是 coincidence。
- **失败语义**：Provider 对 `operation` 缺失/非 1/2/3、或 requestedQosFlows 数量非 1、或出现未授权 5QI，必须返回不可 qualified（`NOT_QUALIFIED`/`INVALID`）并给出稳定 diagnostic；Skill gate 的 UNKNOWN/FAIL 一律路由 FAILED，**在任何 Owner MUTATION 之前**。Delete(2)/Create(1) 被显式拒绝，不允许"降级为 modify"。
- **证据形态**：新输出 Schema（如 `...:v4`）+ 真实 0xC9 抓包对 1/2/3/未知/缺失的操作码矩阵 + Codec conformance/golden + Host 侧 decode observation 证据（含 gate 评估与 Owner 参数来源）。必须能独立复现，不能只给"数值恰好相等"的 observation。
- **所属仓库**：`ca-client-tools`（Provider 输出 Schema/实现/发布）+ `ca-agent-next`（Host 把 Provider READ 响应投影为声明的 outputSchema；见 §2(f)）+ `ca-skills`（Skill 谓词/参数重写并在 PR #105 重新编译）。
- **成本/风险**：无需修改 CA-SL 1.6.0 / Compiler `/2` / `owner-mas-1.6.0` 冻结物；但 Provider 输出 Schema 是公开契约，任何新版本都要走 Provider 发布与兼容性评审，且会新增一份要和 v3 并存的契约；若 Provider 只"新增字段"而不改 v3 语义，风险可控；若直接改 v3，则违反"已发布契约不修改"，不可接受。
- **边界**：A 能闭合 QFI/GFBR/MFBR 与 **操作码** 的绑定/门禁，但 **5QI 授权来源**仍不能由 0xC9 提供（0xC9 的 5QI 永不授权）。Owner 需要的 `five_qi` 必须来自**策略/会话授权的权威来源**（Owner 状态或 Policy 读取），这属于独立的授权数据流，A 不应把它伪装成 Decode 输出。

### 3.3 方案 B 详解（Owner 输入契约调整）

- **字段来源**：Owner 新版本 callable 接受 typed 输入（integer QFI/bps、显式 operation 枚举），或提供"权威归一化回显"（Skill 把目标传给 Owner，Owner 回显其规范化结果供比较）。
- **类型与转换责任**：转换责任在 Owner；但这与 SR-029 §10.1（"Owner 业务 READ 只能消费结构化 Codec Result，不能重新读原始 NAS 做解码"）以及 T1/T2 分工相冲突的地方在于：Owner 不解析 NAS，无法替 Skill 证明"NAS 请求 == Owner 参数"。
- **消费者**：新 callable 的 Skill 参数；但 **CA-SL 1.6.0 仍然无法读取 `requestedQosFlows[0]`**，Skill 无法把 decoded 值交给新 Owner 输入；因此 B 必须与 A（Provider 标量投影）或 C（语言数组访问）组合才充分。
- **失败语义**：Owner 可以对 typed 输入做更严格的业务校验，但"操作码 1/2/未知/缺失必须在 Owner 变更前停止"仍必须在 Skill gate 表达；B 单独做不到。
- **证据形态**：新 Owner Release（新 version + publicationDigest + 新 input Schema）+ Provider runtime-bindings 再生成 + Skill 重编；冻结的 1.6.0 不能动。
- **所属仓库**：`env-openamsm`（新 Owner 版本/发布）+ `ca-client-tools`（sidecar 再生成）+ `ca-skills`。
- **成本/风险**：需 Owner 新发布与跨 22 callable 的兼容矩阵，成本高；且不消除语言取值缺口，因此作为**单独方案不充分**，只有在"Owner 输入语义确需变更（如 typed 化）"时才值得与 A/C 组合。

### 3.4 方案 C 详解（版本化语言能力扩展）

- **字段来源**：不改 Provider/Owner；语言新增数组元素访问、canonical decimal-string 转换/比较、谓词表达式解析/类型检查/编译。
- **类型与转换责任**：语言/Compiler/Host 运行时；Skill 直接写 `requestedQosFlows[0].operation == 3` 这类表达式（或新版本规定的等价语法）。
- **消费者**：所有 Skill 的谓词与 SourcePath。
- **失败语义**：必须定义 UNKNOWN/type-error 的失败关闭语义（当前 1.6.0 已规定 UNKNOWN 不升 PASS；新 Profile 需保持）。
- **证据形态**：新语言 Release（machine profile/Golden）+ Compiler 新版本 AC + 产品 CEL 运行时 + 三 Skill 重编后的 gate 证据。
- **所属仓库**：`ca-agent-next`（语言规范/中央设计）+ `ca-skills`（Publisher）+ `ca-skill-compiler`（Compiler）+ Host/Runtime。
- **成本/风险**：**1.6.0 内不可能**（已发布、冻结）；需要新版本语言目标、迁移所有 Skill、补齐 Compiler 与运行时；周期最长、影响面最大，但它解决根因且不逼迫 Provider/Owner 改公开契约。
- **架构约束**：新能力只能用于 T2 执行期（SR-029 §10.1 L244：T1 选择"绝不调用 Codec，不能要求未来解码得到的 PSI/PTI/QoS 等字段"）。任何把 decoded 字段塞进 `when`/选择期的设计都违反 SR-029，C 方案必须显式拒绝这种走法。

### 3.5 方案充分性小结（不预选）

| 判据 | A | B | C |
| --- | --- | --- | --- |
| 不改冻结的 CA-SL 1.6.0 / Compiler `/2` / Owner 1.6.0 | ✅（Provider 新版本 + Host 投影 + Skill 重编） | ✅（但必须 Owner 新版本；不能改 1.6.0） | ✅（新语言版本） |
| 能表达"操作码 1/2/未知/缺失在 Owner 变更前停止" | ✅ | ❌（单独不充分） | ✅ |
| 能完成 QFI/GFBR/MFBR 的 decode→Owner 值绑定 | ✅（Provider 标量 + decimal string） | ❌（单独不充分） | ✅ |
| 能完成 Release PTI 绑定 | ✅（Provider 投影 decimal-string PTI + 单标量路径） | ❌ | ✅ |
| 解决 5QI 授权来源 | ❌（0xC9 永不授权；须另立策略来源） | 可能（若新 Owner 定义权威来源） | ❌（语言不产生授权事实） |
| 一次性根因修复、覆盖未来同类绑定 | 部分（每个协议族都要投影） | 否 | ✅ |
| 交付周期 / 跨仓面 | 中 | 高 | 最高 |

**结论（技术判断）**：要同时闭合 #223 的"绑定 + 操作码"且不动冻结契约，**A 是唯一自足的最小方案**；B 单独不足；C 是长期根因方案但 1.6.0 内不可能。5QI 授权来源是独立议题，A/B/C 都不应把 0xC9 的 5QI 伪装成授权值。

---

## 4. 原决策建议（历史建议；不得按本节直接实施，现行设计以 §7 为准）

### 4.1 建议

1. **建议采用方案 A 作为下一轮的唯一实施方向**（技术建议，`NOT APPROVED`）：
   - Provider 发布**新增版本**的 Codec 输出 Schema（如 `...-decode-output:v4`），提供规范化的单标量 QoS 投影（decimal string + 语义操作码），**不修改** `v3` 已发布 Schema；
   - Provider 对操作码缺失/未知/非 1/2/3 失败关闭，并在真实抓包矩阵中证明；
   - Host 在 `ca-agent-next` 内闭合 Provider READ 响应的 `response`→声明 `outputSchema` 投影（见 §2(f)），这是 Host 侧契约，不触碰冻结物；
   - ca-skills PR #105 在 A 的字段上重写 Modify/Release 谓词与 Owner 参数绑定，并重新 `check/build/verify`；
   - Release PTI 用同一 Provider 规范化投影（decimal-string 单标量路径）闭合，删除 harness 的 `str(pti)` 适配。
2. **5QI 单独决策**：Owner `five_qi` 必须来自策略/会话授权的权威来源；0xC9 的 `fiveQiWithoutAuthorization` 只能用于"禁止"，不能用于"转发"。A 不得生成授权 5QI；"no unauthorized 5QI forwarding"应以"授权来源可追溯"为验收前提，而不是以"decode 无 5QI"为充分条件。
3. **B 不作为本轮方向**：单独无法闭合语言取值缺口，且需要 Owner 新版本，跨仓成本高于 A。
4. **C 作为登记在案的长期方案**：如果未来要通用解决"任意协议字段→Owner typed 参数"的绑定，应另立 CA-SL 新版本设计门（不得在 1.6.0 内做）。

### 4.2 需要的批准/授权

- `ca-client-tools` 维护者：批准新增 Provider Codec 输出 Schema 版本与新的规范化字段语义（含操作码枚举、失败关闭规则），并批准 Provider Release/兼容性声明。
- `ca-agent-next` 设计门：批准 Host 的 Provider READ 响应→`outputSchema` 投影契约（属 Host 内部契约，不触碰 Compiler `/2`）。
- `ca-skills` PR #105 评审：批准 Skill 在 A 字段上的重写与重新编译（仍为 Draft/OPEN，非产品验收）。
- 重新编译/复验：用 Compiler v3.0.0（`15935d34`）重跑三 Skill 的 `check/build/verify`，并记录新 artifact digest；如需 Compiler 行为变化，必须另立 Compiler 版本，不得改 `/2` 冻结契约或已有 v3.0.0。
- **明确不需要也不允许**的批准项：修改 CA-SL 1.6.0/`ca-sl-1.6.0` Release、修改 Compiler `/2`、修改/重打 `owner-mas-1.6.0` tag 或 publicationDigest。

### 4.3 明确"不得做"清单（本轮及授权前）

- 不得修改冻结的 CA-SL 1.6.0 规范/Release、Compiler `/2` 机器契约、`owner-mas-1.6.0` 发布物（tag、manifest、publicationDigest）。
- 不得伪造或改写 3GPP NAS/NGAP 消息来"凑出"操作码、5QI、PTI 或 PSI（不得 forge 0xC9/0xD1/0xC1/N2）。
- 不得在未获授权时把 Host 提供的 `five_qi` 当已授权值转发；不得把 `fiveQiWithoutAuthorization` 重标为授权 5QI。
- 不得在这轮做任何跨仓代码变更；不得用 harness 的 Python 归一化（`str(pti)`、`_same_decimal`）冒充产品或语言证明。
- 不得把 Stage-M 的"业务副作用 PASS"改写为"Decode→Owner equality PASS"。
- 不得在 1.6.0 内私自扩展 CEL 语义或绕过 gate 路由（如把 UNKNOWN 升为 PASS、把 FAIL 路由到成功终态）。

---

## 5. Issue #223 验收项逐项状态

> **前提声明**：Issue #223 正文未在本仓库固化，以下 AC 按其目标（"Close NAS Decode-to-Owner binding and QoS operation-code gap"）与本轮 Stage-M 证据拆解，**Issue 原文 UNVERIFIED**；逐项状态只对本文件引用的证据负责。

| 编号 | 验收项（按目标拆解） | 状态 | 理由 / 依据 |
| --- | --- | --- | --- |
| AC-223-01 | 任何跨仓代码变更前，先完成正式的契约方案对比（字段矩阵 + 三方案 + 阻塞边界） | **DONE（分析交付；未批准实施）** | 本文件 §1-§4；未做代码变更 |
| AC-223-02 | Create：PSI 的 Decode→Gate 一致性 | **IMPLEMENTABLE-AFTER-APPROVAL（现状：门禁已实现，值绑定未闭合）** | `pdu.establish.n1_request_admitted` 已强制 `header.pduSessionIdentity == pduSessionId`；但 header 可选、Owner `psi` 仍取 `inputs.pduSessionId`；Stage-M Create 未执行产品 CEL |
| AC-223-03 | Create：PDU session type 的 Decode→Owner 语义 | **IMPLEMENTABLE-AFTER-APPROVAL（现状：gate+literal，非绑定）** | gate 强制 code==1，Owner 用字面量 `"IPV4"`；值未从 Decode 绑定（int→string 不可表达） |
| AC-223-04 | Modify：QFI/GFBR UL/DL/MFBR UL/DL 从 Decode `requestedQosFlows[0]` 绑定到 Owner | **BLOCKED** | §2(a)、§2(d)；language 无数组元素访问、无 int↔decimal-string；Owner 参数仍取 `inputs.qosTarget` |
| AC-223-05 | Modify：QoS flow 操作码（1/2/3/未知/缺失）必须在 Owner MUTATION 前失败关闭 | **BLOCKED**（最关键单点） | §2(b)；gate 不读 `operation`，CA-SL 1.6.0 不能表达；qualified Delete(2) 可通过 |
| AC-223-06 | Modify：禁止未授权 5QI 转发，且转发 5QI 必须可追溯授权来源 | **BLOCKED** | 0xC9 的 5QI 永不授权；Stage-M Owner 收到 Host 提供的 `"9"` 而 decode 无 5QI；授权来源未验证（§1.2、§3.2 边界） |
| AC-223-07 | Release：PTI 的 Decode→Owner 相等（或权威事务绑定） | **BLOCKED** | §2(c)；gate 不比较 PTI，Owner `pti` 取 `inputs.pti`，harness 用 `str()` 代偿 |
| AC-223-08 | Release：N2 release command 的 root/cause 语义校验 | **NOT_STARTED** | gate 只校验 root/lifecycle/direction/status/qualified，cause 未消费；happy-path 不受影响，但未证明 cause 语义 |
| AC-223-09 | 不改冻结契约；不伪造消息；不做跨仓实现（本轮） | **SATISFIED（本轮）** | §0/§4.3；本轮只读、只新增本 Markdown |
| AC-223-10 | 产品 CEL 执行通道与谓词静态可证（前置能力） | **BLOCKED（#222 维度）** | Host 只有 `PredicateEvaluator` Port（`runtime/procedure.py` L603-L621），无产品 CEL；Compiler 不检查谓词体（§2(d)(e)） |

**必须与业务结论分开陈述的两句话**：

1. **本轮没有做任何跨仓代码变更**：没有修改 ca-client-tools、env-openamsm、ca-skills、ca-skill-compiler、ca-agent-next 的跟踪源文件，没有改冻结契约，没有提交/推送/建分支/发帖。
2. **真实 Stage-M 证据只证明业务副作用**：一次真实 lab 的 Create→Modify→Release 产生了真实 Owner receipts/commit proofs、真实 N1/N2、PFCP 50-55 与最终清理（#197 维度 PASS），但 Modify 的 Owner 参数仍来自 `inputs.qosTarget`、gate 未检查操作码、Release PTI 未与 decode 比较、产品 CEL 未执行（#223 维度 **BLOCKED**）。业务 PASS **不能**推出 Decode→Owner equality。

---

## 6. 证据索引

### 6.1 本仓库（Next @ `e7806ecd`）

| 证据 | 路径 | 用途 |
| --- | --- | --- |
| Stage-M 验收总览 | `artifacts/acceptance/20261209-sr010-lifecycle-full/README.md` | 三腿 verdict、真实/加倍边界、"Not proven: decode → Owner value equality" |
| Modify 真实 decode | `artifacts/acceptance/20261209-sr010-lifecycle-full/decode-provider-response.json` | 0xC9 的 PSI/PTI/operation/QFI/GFBR/MFBR、qualified |
| Modify gate 评估 | `artifacts/acceptance/20261209-sr010-lifecycle-full/decode-gate-evaluations.json` | 11 条件 PASS、无 operation 条件 |
| Modify Host run | `artifacts/acceptance/20261209-sr010-lifecycle-full/host-run-modify.json` | `inputs.qosTarget` vs decoded 的 `claimedAsProof=false`、Owner delta 参数 |
| Release Host run | `artifacts/acceptance/20261209-sr010-lifecycle-full/release-host-run.json` | 0xD1 PTI=1、Owner build `pti="1"`、N2 cause |
| Create Host run | `artifacts/acceptance/20261209-sr010-lifecycle-full/host-create-full-run.json` | 0xC1 decode（PSI 6/pduSessionType 1）、`predicateEvaluator.calls=[]`、testDoubles |
| N1 材料 provenance | `tests/e2e/artifacts/n1/PROVENANCE-no-fiveqi.md` | 0xC9 为 bitrate-only、无 5QI |
| CA-SL 1.6.0 产物 provenance | `tests/e2e/artifacts/ca-sl-1.6.0/PROVENANCE.md` | Compiler v3.0.0/二进制 digest、Owner digest、Skill 源 `ca1fe1c8` |
| 固化 modify/release `/2` 产物 | `tests/e2e/artifacts/ca-sl-1.6.0/modify-pdu-session-mas/`、`release-pdu-session-mas/` | 编译后 procedure：Owner 参数取 `inputs.qosTarget` / `inputs.pti` |
| Owner 1.6.0 固化副本 | `tests/e2e/artifacts/ca-sl-1.6.0/installed/owner-mas-1.6.0/{manifest.json,tool-catalog.yaml,evidence-guarantees.yaml}` | publicationDigest、22/22 callable、UPN.MODIFY_QOS_DELTA 等映射 |
| Provider sidecar + provenance | `tests/e2e/artifacts/provider/runtime-bindings-owner160.yaml`、`PROVENANCE.md` | PR #59 sidecar sha/bindings、Owner digest 交叉核对 |
| Host CEL Port | `src/ca_agent_next/runtime/procedure.py` L603-L621 | 产品只有 Port、无 CEL 实现 |
| Host/修改腿 harness | `scripts/e2e/m2_host_modify_live.py` L438-L460、L521-L637、L1586-L1655 | 值判定器、int vs decimal-string 比较、`claimedAsProof=false` |
| Release harness 归一化 | `scripts/e2e/m2_host_release_live.py` L520-L524、L575-L592、L1111 | `str(pti)`、gate 只读 header PSI、`--pti` 来自 CLI |
| 语义维度机器判定 | `scripts/e2e/lab/finalize-lifecycle-evidence.py` L681-L756 | #223 维度 = `decode_data_consumption`，判定 `BLOCKED` |
| Host create/M2 说明 | `docs/sr-010-m2-host-create-ingress.md` | 真实/加倍边界、PR #221 引用 |
| CA-SL 1.6.0 语言规范 | `docs/规范/CA-SL 1.6.0完整语言规范.md` L133、L156、L232、L398-L404、L463 | CEL Profile、SourcePath、G.4 约束 |
| SR-029 | `docs/SR/SR-029-Capability-first-Skill作者接口与Callable一对一绑定.md` L86-L93、L244 | Capability↔Callable 1:1、T1/T2 分工（T1 不依赖解码字段） |
| SR-013 | `docs/SR/SR-013-Compiler已检查when与发布产物.md` L55-L56 | Compiler `/2` FROZEN、v3.0.0 Release |

### 6.2 跨仓本地路径（按 §0 SHA）

| 仓库/引用 | 路径与关键文件 |
| --- | --- |
| ca-skills@41c19872 | `.agent-tmp/ca-skills-41c19872/skills/{establish,modify,release}-pdu-session-mas/{SKILL.md,assurance/contract.yaml,assurance/procedure.yaml,assurance/predicates.yaml,schemas/*}`；`docs/skills/decode-semantic-consumption-1.6.0.md` |
| ca-client-tools@5ba1f49 | `contracts/provider-bindings/v3/schemas/codec/nas-5gsm-decode-output.schema.json`、`.../ngap-n2-sm-transfer-decode-output.schema.json`、`.../provider-bindings.yaml` |
| ca-client-tools#59@6ac96456 | `contracts/owner/openamsm-mas/1.6.0/{tool-catalog.yaml,manifest.json,capability-contracts.yaml,schemas/upn-modify_qos_delta.input.schema.json,schemas/ssm-build_release_command.input.schema.json,schemas/sc-create_sm_context.input.schema.json}`；`artifacts/issue58/{owner-provider-delta.json,lifecycle-callable-closure.json,sidecar160/runtime-bindings.yaml}`；`protocol/nas5gsm/modify.go` L28-L44 |
| env-openamsm@owner-mas-1.6.0（989e064c） | tag 对象与 commit；`upstream/openamsm/lib/sbi/support/r19-20260402-openapitools-7.20.0/standard/TS29502_Nsmf_PDUSession.yaml`（固定 commit `dc83ccbf`，blob `3572be03`） |
| ca-skill-compiler@15935d34 | `internal/sl16/procedure.go` L432、L599-L627；`internal/compiler/cel_check.go` L108-L159；`internal/compiler/inherited_semantics.go` L194 |
| 构建证据（由 staging 生成，非本仓库跟踪） | `C:\Users\z00587616\Documents\ConnectionAgent\.agent-tmp\skill-validation\artifacts\summary.json`（三包 check/build/verify exit 0；Compiler 二进制 sha256 `65e9ffd8…`；authorSource head `fec57a7` dirty） |

### 6.3 URL（仅引用已由本地证据指向的发布/PR）

- ca-skills PR #105：<https://github.com/odango-chan/ca-skills/pull/105>
- ca-client-tools PR #59：<https://github.com/odango-chan/ca-client-tools/pull/59>
- ca-client-tools issue #58：<https://github.com/odango-chan/ca-client-tools/issues/58>
- Owner 发布 `owner-mas-1.6.0`：<https://github.com/odango-chan/env-openamsm/releases/tag/owner-mas-1.6.0>
- Compiler Release v3.0.0：<https://github.com/odango-chan/ca-skill-compiler/releases/tag/v3.0.0>
- ca-skills 语言 Release `ca-sl-1.6.0`：<https://github.com/odango-chan/ca-skills/releases/tag/ca-sl-1.6.0>

### 6.4 证据完整性与 `UNVERIFIED` 清单

1. **ca-skills 三个 SHA 不一致**：本地 PR #105 head 为 `41c19872`；固化 CA-SL 产物的 `PROVENANCE.md` 记录 `ca1fe1c8`（祖先）；构建证据 `summary.json` 记录 `fec57a7`（dirty）。`ca1fe1c8` 是 `41c19872` 的祖先（`git merge-base --is-ancestor` 返回 0），三者之间**没有**字节级等价证明。任何"41c19872 产出的产物与固化产物逐字节一致"的说法都应标注 `UNVERIFIED`。
2. **Next PR 编号**：`e7806ecd` 是本 worktree HEAD，分支 `feat/sr-010-create-ingress-e2e`；"这是 PR #221 head"来自 `docs/sr-010-m2-host-create-ingress.md`，离线无法校验 GitHub PR 编号（`UNVERIFIED`）。
3. **Issue #223 正文/AC 原文**：本地仓库未固化，§5 为按目标拆解（`UNVERIFIED`）。
4. **产品 Host 对 Provider READ 响应的投影**：本地只证明 harness 解包 `response`；产品实现行为 `UNVERIFIED`（§2(f)）。
5. **Provider 对未知/缺失操作码的既有行为**：Provider 定义了 `QoSFlowOperation.Valid()`（`modify.go` L42-L44），但“解码路径是否在 operation 非 1/2/3 时拒绝/降级”未在本轮证据中逐分支验证；A 方案必须把它作为新契约的显式验收项，不得假设现状已失败关闭。
6. **本文件不含任何推测的 SHA/commit**；所有 SHA 均可由 §0/§6 的本地命令复现。


---

## 7. 2026-12-09 架构刷新：Tool-owned Schema & automatic contract import

> **本节是当前有效设计基线，取代 §3–§4 中“Provider 另行维护一套 canonical projection Schema”的旧表述。**
>
> 核心方向：**Schema 随 Decode Tool 一起构建、版本化和发布；Tool Package 是 Schema 的交付载体；导入 Tool 时自动导入其 Input/Output Schema。** 不在 ca-agent-next、ca-skills 或 Registry 中另行定义/复制 Decode Schema。
>
> 本节仍为设计提案，NOT_APPROVED；不授权 Provider、Host、Skill、Compiler、Owner 或上游代码实施。

### 7.1 所有权与发布生命周期

| 责任 | 唯一 owner | 要求 |
| --- | --- | --- |
| Decode Tool 的输入/输出语义 | ca-client-tools Decode Tool | Tool 自己定义并负责字段含义、类型、枚举、qualification 与诊断 |
| Schema 的源定义与生成 | ca-client-tools | Schema 的唯一权威源必须在 Tool 仓库；由 Tool 的构建/发布流程生成或导出，不由 Skill/Host/Registry 手工补写 |
| Tool Package 与 Release | ca-client-tools | 同一版本发布实现、Tool Manifest、Input/Output Schema、Codec Profile/来源信息及可核验的版本/资产完整性信息 |
| 发现、索引与版本选择 | Tool Registry | 只索引、发现、缓存和解析已发布 Package；不拥有 Schema 语义、不修改 Schema、不生成替代 Schema |
| 自动导入与依赖锁定 | Skill Studio / Compiler acquisition | 导入 Tool Package 时自动导入其声明的 Input/Output Schema，并固定精确 Package 版本与依赖快照 |
| 实际输出校验与投影 | ca-agent-next Host | 校验 Provider 实际响应符合已导入的 Output Schema，并向 Skill 暴露与该 Schema 一致的对象 |
| 业务使用 | Skill | 只引用已导入 Tool 的字段路径；不得复制、重定义或维护同一份 Decode Schema |

**单一源原则：** Tool 仓库内必须明确一个 canonical source。若选择 Go 类型/注解作为源，则生成 Schema；若选择 Tool 自有的声明式契约作为源，则实现类型、Codec conformance 与生成的 Schema 必须通过自动一致性测试。不得同时手工维护一份 Go struct、一份独立 JSON Schema 和一份 Skill Schema，再靠人工保证它们一致。

**对当前 Provider v3 现状的准确描述：** contracts/provider-bindings/v3/provider-bindings.yaml 通过 schemaFiles 引用 schemas/codec/nas-5gsm-decode-output.schema.json；Tool 的 outputSchema 再引用其稳定 $id。当前 Release Package 设计支持由 Tool 仓库的 canonical Tool definition 与 Schema source assets 生成 Compiler Interface Package。现有证据能证明 Schema 属于 Provider 发布/导出边界，**不能据此声称当前 v3 JSON Schema 已由 NAS Go Decode 类型自动生成**。本设计要求 Provider 在下一版明确并验证“唯一源定义 → Schema 生成/导出”的关系；具体采用 Go type generator 还是 Tool-owned declarative contract generator，由 Provider 仓库设计评审决定，但不得产生多份人工维护的权威定义。

### 7.2 Tool Package 是唯一交付单元

Decode Tool 的一个正式版本应携带或精确引用：

- Tool Manifest：Tool ID、版本、输入/输出 Schema $id、Codec Profile、支持的消息族/方向/生命周期、执行 Effect；
- Input Schema 与 Output Schema（由 Tool 构建流程生成/导出）；
- 对应 Codec 实现及其构建身份；
- Codec/Profile 来源与版本（例如 pinned 3GPP/上游 decoder 版本）；
- Release 版本、Git commit、发布资产 SHA-256，以及可供依赖锁定使用的 Package identity/digest。

Compiler /2 的 interface-package/2 manifest 是冻结契约，**不得向其中添加 digest/checksum 字段**。Package digest 与资产 SHA 应由 Release 元数据、SHA256SUMS 和消费者的 Dependency Lock/安装记录绑定；不得借此修改 Compiler /2。

Tool 版本、Schema $id/版本、Codec Profile 与实现必须构成一个不可混搭的发布快照。Schema 变更（包括字段、类型、枚举、归一化语义或失败语义）必须形成明确的新契约版本；不能在已发布版本上原地改变含义。

### 7.3 自动导入规则

导入一个 Decode Tool Package 时，Studio/Compiler acquisition 应自动：

1. 校验 Package Manifest 与导出文件闭包；
2. 导入 Tool 的 Input/Output Schema 及其依赖；
3. 校验 Tool 声明的 Schema $id 与实际文件 $id 一致；
4. 固定 Provider Release、Package version、Package digest、Codec Profile 与 Schema identity；
5. 将 Tool Callable、Capability、Input/Output Schema 作为同一个依赖快照提供给 Skill 作者与 Compiler；
6. Skill 引用工具输出路径时，自动获得字段存在性、类型和枚举信息。

Registry 仅负责发现与索引。Registry 不允许为缺失字段补 Schema、不允许重写 $id、不允许静默切换到 latest、不允许在依赖缺失时从网络临时拉取另一个版本。消费者必须能够复现同一 Tool Package 快照。

### 7.4 Decode Output：Raw 与 normalized view 同属一个 Tool Output

原始解码结果和可消费的规范化视图不是两个 Tool，也不是两套独立 Schema；它们是**同一 Decode Tool Output Schema 中不同层次的字段**。

- **Raw Decode 保留协议事实。** 原始 N1/N2 字节仍由 Host Artifact Store 保留并以摘要关联；Tool Output 保留完整的结构化 Decode 字段、原始数值、操作码、Qualification 和 Diagnostics。不得因为某个 Skill 只消费一个 Flow 就截断原始数组或丢弃未知但已解析的协议事实。
- **Normalized view 是可选的派生视图。** 如果 CA-SL 1.6.0 的静态字段路径无法访问数组元素或完成确定性类型转换，Provider 可在同一正式 Output Schema 中发布经验证的标量视图。它必须由同一次真实 Decode 产生、可追溯到 Raw 字段，并由 Provider 的测试证明逐值一致；不能在 Skill、Harness 或 Host 中私自重建。
- **不建立独立 Canonical Projection Schema。** normalized view 的字段和语义属于 Decode Tool 的 Output Schema；它随同一个 Tool Package 版本发布。
- **不预设最终字段名/类型。** 字段设计由 Provider 结合 3GPP 原始类型、Tool 类型系统、Owner 参数类型和 CA-SL 1.6.0 可消费能力评审后确定。本文中的 singleRequestedQosFlow、十进制字符串视图等均为设计示意，不是已批准契约。

### 7.5 Modify 0xC9 的必要语义

1. Raw requestedQosFlows 数组必须完整保留。
2. 当前 Skill 只支持一个 QoS Flow 时，Tool 必须提供可验证的 cardinality（例如 count）；仅当数量恰好为 1 时，才可提供单 Flow 标量视图。不得无条件取第一个元素。数量为 0 或大于 1 时，当前 Skill 必须在任何 Owner Mutation 前拒绝。
3. 3GPP 操作码 1=CREATE、2=DELETE、3=MODIFY 是不同且合法的协议语义。Decode Tool 应正确识别并输出其原始 code 与明确语义；**不得把合法的 CREATE/DELETE 当成 Codec 解码错误**。但当前 modify-pdu-session-mas 只允许 MODIFY 进入 qos_flows_delta 路径；CREATE、DELETE、缺失或未知操作码必须在 Owner Mutation 前 fail-closed，除非未来另有正式 Skill/Owner 操作实现。
4. QFI、GFBR UL/DL、MFBR UL/DL 的 Raw 数值和单位必须保留。若需要 Owner 的 decimal-string 输入，必须比较并正式决定：由 Tool Output 在同一 Schema 中提供精确、无舍入的 canonical decimal representation，或由正式的 Host Tool→Owner binding adapter 执行有类型、有来源、有证据的转换，或另行版本化 Owner 输入契约。禁止 Harness 临时 str()/手工复制数值冒充产品绑定。
5. 0xC9 的 fiveQiWithoutAuthorization 仍只能作为拒绝依据；它不是授权 5QI。Owner 的 five_qi 必须来自独立、可追溯的策略/会话授权来源。Schema 自动导入不会创造授权事实。

### 7.6 Release 0xD1 与 Create 0xC1

- **Release PTI：** Raw Header PTI 保留为协议原始整数。若 Owner 1.6.0 要求十进制字符串，必须在 Tool-owned Output 或正式 Host binding contract 中提供无损、可验证的表示，并证明该值来自本次 0xD1 Decode；不得再由 Harness 把 CLI --pti 转成字符串后声称 Decode→Owner 一致。
- **Create PSI：** 保留 Raw Header PSI；必须在产品 gate 中与 SBI pduSessionId 比较。Owner PSI 仍可使用 SBI 值，但只有在产品执行路径证明二者相等后才允许继续。
- **Create PDU Session Type：** Raw 数字代码保留。若需要与 Owner 的 IPV4 参数建立直接值绑定，可评估在同一 Tool Output 中提供有明确定义的语义枚举；否则必须保留 code==1 的门禁与固定 Owner literal 之间的映射证明。不得把 DNN/S-NSSAI 错误迁移到 0xC1 Decode，它们仍来自 SBI PostSmContexts。

### 7.7 方案比较与待决问题（不预先批准）

| 路径 | 做法 | 优点 | 局限 / 风险 | 当前状态 |
| --- | --- | --- | --- | --- |
| **A. Tool-owned Schema + generated Tool Package（首选架构方向，尚未批准）** | Decode Tool 仓库维护唯一类型/契约源；发布构建生成/导出 Input/Output Schema；Schema 与实现、Codec Profile、版本和 Package digest 一起发布；normalized view 如有需要作为同一 Output Schema 的一部分 | 所有权清晰；Schema 自动随工具版本导入；Skill 不复制定义；可同时提供 Raw 与 Skill 可消费视图 | Provider 必须明确唯一源与生成器；需要实现 Schema↔Go 类型/Codec conformance；Host 仍需正确校验/投影；normalized view 的具体字段需评审 | **推荐设计方向 / NOT APPROVED** |
| **B. Host boundary serialization** | Provider 发布 Raw typed Output Schema；Host 根据已导入 Tool Schema 和正式版本化 binding map，把选定字段转换为 Owner 所需类型 | 不要求 NAS Tool 为 Owner 特定类型增加重复字段；可把 Owner 参数映射集中在 Host 边界 | Host 可能重复 Codec 语义；必须防止变成 Harness helper；需有正式 mapping schema、来源追踪、类型错误与负向测试；CA-SL 本身仍不能执行任意转换 | **待比较** |
| **C. Owner 新版本 typed contract** | 新 Owner 版本调整 QoS/PTI 输入类型，或提供权威规范化回显 | Owner 输入更贴合协议数值类型，避免字符串转换 | 已发布 Owner 1.6.0 不可改；单独不解决 CA-SL 1.6.0 数组访问/操作码 gate，也不解决产品 CEL | **可作为组合方案，不充分** |
| **D. 版本化 CA-SL / Compiler 能力** | 新语言版本支持所需数组/转换/Predicate 编译执行 | 通用解决其他协议到 Owner 的类型绑定 | 需要新规范、Compiler、Host Runtime、Publisher 和 Skill 重编；不能在 1.6.0 或 /2 内静默增加 | **长期路线，另立设计门** |

需要正式回答的问题：

- Decode Tool 的唯一源定义究竟是 Go typed result model，还是 Tool 仓库内的 declarative contract？如何避免 Go 类型、JSON Schema、Codec Profile 三份定义漂移？
- 当前 v3 的 Schema source files 是否由构建生成？若不是，下一版如何增加生成器与自动一致性测试？是否有必要从 Go 类型生成 JSON Schema，还是由唯一 Tool contract 生成 Go/Schema 两侧代码？
- Tool Package 中实现二进制、Interface Package、Input/Output Schema、Codec Profile 如何固定为同一发布快照？如何利用 Release digest/Dependency Lock 而不改 Compiler /2 manifest？
- Host 如何从 Provider response envelope 中取出并校验真正的 Tool Output，再暴露为 Skill 的 observation output？这个映射应由哪个正式 Host contract 描述？
- Raw 与 normalized view 的字段如何建立逐值来源证明？单 Flow 不满足时如何显式表达 unavailable，而不丢弃 Raw 数组？
- Owner decimal-string 类型转换应归 Tool Output、Host binding adapter 还是新 Owner contract？选择标准是什么？转换失败必须如何 fail-closed？

### 7.8 仍然独立的阻塞维度

- **#222 产品 CEL when/Predicate：** Tool Schema 自动导入、字段可见或 Host Output 校验都不等于产品 CEL 已执行。AC-013-03、冻结 Profile、Compiler Predicate 产物与 Next Host 产品执行通道仍按 #222 单独处理；本设计不得使用 Harness evaluator 冒充。
- **#225 Modify/Release ingress：** Tool Package/Schema 不解决真实 UpdateSMContext ingress、Host pending continuation、response obligation 或 delivery pump；继续按 #225 的 G1–G6 分层。
- **5QI 授权：** 0xC9 请求消息本身不构成授权来源，需独立策略/会话权威来源。
- **Stage-M 真实业务副作用与 Provenance：** #197/#224 已 PASS 的证据不因本设计刷新而撤销，也不能反向证明 #222/#223/#225 已通过。

### 7.9 更新后的验收条件

- [ ] Provider 明确 Decode Tool 的唯一源定义及 Schema generator；证明 Go/Codec 输出类型与生成 Schema 一致，不存在两套手工维护的权威定义。
- [ ] Tool Release 同步交付实现、Manifest、Input/Output Schema、Codec Profile、版本与完整性信息；所有内容固定到同一 Release/Package snapshot。
- [ ] Compiler /2 manifest 保持冻结，不增加 digest 字段；Package digest 通过 Release asset checksum 与 Dependency Lock 固定。
- [ ] Tool Registry 只做发现/索引/版本解析；导入 Tool 时自动导入 Schema 并固定精确版本，不复制或修改 Schema。
- [ ] Host 使用导入的 Output Schema 校验真实 Provider 响应，正确剥离 transport envelope，并把 schema 对应的 Decode Result 暴露给 Skill；缺失、错误类型、未知版本、digest 不匹配均 fail-closed。
- [ ] Raw Decode 及原始 N1/N2 Artifact 证据完整保留；normalized view（如批准）与 Raw 同属一个 Output Schema，并有逐字段来源/转换规则/一致性测试。
- [ ] Modify：完整保留 QoS Flow 数组；当前单 Flow Skill 只在 cardinality=1 时使用单 Flow 视图；只有 operation=MODIFY 才进入当前 Modify delta；CREATE/DELETE 是合法 Decode 语义但必须被当前 Skill 拒绝；未知/缺失必须 fail-closed。
- [ ] Modify：QFI、GFBR/MFBR UL/DL 的 Owner 参数可追溯到同一次真实 Decode；十进制序列化精确、无舍入；策略授权的 5QI 独立可追溯。
- [ ] Release：Owner PTI 与真实 0xD1 Header PTI 严格一致；不依赖 Harness 输入转换。
- [ ] Create：PSI 相等 gate 与 PDU Session Type 语义映射有产品执行证据；DNN/S-NSSAI 继续来自 SBI。
- [ ] 正反测试覆盖操作码 1/2/3/未知/缺失、0/1/多 Flow、字段缺失、类型错误、转换溢出/非规范表示、PSI/PTI/QFI/GBR/MFBR 不一致；所有拒绝案例证明相关 Owner Mutation 数为 0。
- [ ] 独立复核确认 Tool Source → Generated Schema → Release Package → Registry Import/Dependency Lock → Host Output Validation → Skill SourcePath → Owner Argument 的全链路一致。

### 7.10 当前决策状态

- 架构方向：**Tool-owned Schema + generated Tool Package + automatic import**。
- 具体生成源（Go types vs Tool declarative contract）：**待 Provider 设计评审**。
- normalized view 的具体字段与类型：**待 Provider/Host/Skill 跨仓设计评审**。
- Owner 类型适配责任（Tool Output vs Host binding vs 新 Owner）：**未批准**。
- 方案 A 不再表示“另建一份独立 Provider canonical projection Schema”；旧 §3–§4 的相应内容仅作历史比较，不得直接实施。
- 本次只更新设计与追踪记录；不修改 ca-client-tools、ca-skills、Compiler、Runtime、Owner 或 OpenAMSM 源码，不修改冻结 CA-SL 1.6.0 / Compiler /2 / Owner 1.6.0，不合并、不转 Ready、不发布、不打 Tag、不关闭 Issue。


*本文件是设计分析与方案刷新，不构成实施授权、不构成产品验收、不构成 E2E 通过声明。*
