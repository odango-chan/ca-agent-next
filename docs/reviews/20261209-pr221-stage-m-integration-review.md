> 本文件是独立只读复核的持久化记录（review comment，非 GitHub approval）。
> 本地绝对路径为审计环境路径；不含 Token、密码、Cookie 或凭据。

# Independent cross-repository / contract integration review — ca-agent-next PR #221

**Type:** independent, read-only **integration** review of the SR-010 Stage-M remediation batch
(Issues #222 / #223 / #224 / #225) against the *live* external state of the five upstream
repositories. **This is a review comment, not a GitHub approval.** It does not authorize merge,
Ready-for-review, release, tag or publication. Nothing was committed, pushed, edited (tracked files),
or posted to GitHub. The only write is this report.

- **Date:** 2026-12-09 (Asia/Shanghai)
- **Reviewer:** `review-integration` (independent subagent; not the author of any reviewed change)
- **Worktree:** `C:\Users\z00587616\Documents\ConnectionAgent\_wt-create-ingress`, branch
  `feat/sr-010-create-ingress-e2e`
- **PR under review:** #221 — OPEN / **Draft**, base `main` @ `05319caf…`, head `6b6600db…`,
  `mergeable=MERGEABLE`, `mergedAt=null`, no review decision
- **Executed-code head of the archived run:** `96baab0614c5d9a1d3379f600b49c85badf3ad42`
- **Prior independent implementation review:** `.agent-tmp/review-impl/report.md`
  (`APPROVE_FOR_READY`, 0 P0/P1, head `daf29c58…`). That review explicitly could not verify
  GitHub-side facts (its own U-05), so the PR-state / CI facts below are new in this review.
  This report does **not** re-open the implementation findings; it only adds cross-repo/contract
  and PR-state findings.

## 0. Headline

All disputed **cross-repository and contract facts verify against the live external state**:
ca-skills #105 head pin, the three lifecycle Skills' bytes, Compiler v3.0.0 identity and the frozen
`/2` contract boundaries, Owner `owner-mas-1.6.0` publication/build identity, Provider v3.0.0 Codec
schema semantics, Plugin update/continuation ingress implementation, Mock-AMF and ca-runtime status.
The evidence package's provenance chain is byte-level reproducible (19/19 embedded build inputs match
the pinned ca-skills commit; all three archived artifact trees are re-validated by a full
deterministic rebuild + byte-compare with the hash-matched released Compiler; dependency-closure
bytes match the Owner release / Provider interface package / host-context fixture byte-for-byte).

**One P1 integration/PR-state finding:** the PR head (and the executed head) **fails the repo's own
`Python Toolchain Policy` CI gate** because the new `scripts/e2e/lab/artifact-provenance.py` usage
docstring contains bare `python …` invocations. That is a Ready/merge blocker and contradicts any
“READY” framing; the fix is one-line-per-usage. Two P2 documentation/pinning inaccuracies and several
NOTEs are listed below.

---

## 1. Exact external snapshot (re-read live, 2026-12-09)

Verification methods: `gh` (authenticated as `odango-chan`), `git ls-remote`, local read-only clones
(`git cat-file`/`git show`), WSL execution of the repo's `compute-owner-identity.sh`, and hashing of
the live binaries.

| repo | ref | SHA / value | state | verified how |
|---|---|---|---|---|
| ca-agent-next | PR #221 head | `6b6600dbd0461f60b429746b27faaa0c92eb4a33` | OPEN / Draft, MERGEABLE, not merged | `gh pr view 221`; local `git rev-parse HEAD` |
| ca-agent-next | PR #221 base / origin/main | `05319caf36e14f24c170d7a5c960777824f56e1f` | main tip unchanged | `gh pr view --json baseRefOid`; `git ls-remote origin refs/heads/main` |
| ca-agent-next | executed Host head (evidence) | `96baab0614c5d9a1d3379f600b49c85badf3ad42` | ≠ PR head; clean tracked worktree | `provenance.json#host.head`, `head.txt`; `git diff 96baab06..6b6600db -- src scripts` empty |
| ca-skills | PR #105 head | `41c19872dbc93231bcd31df2e8a509f1eceaf21a` | OPEN / **Draft**; base `8f5679af…`; 98 files +5153/−1240; checks qualify=pass, source-hygiene=pass | `gh pr view 105`, `gh pr checks 105` |
| ca-skills | release `ca-sl-1.6.0` tag | `ce6301fd83f7e214044c7c13c3dcc400a6ec0b95`; asset `ca-sl-1.6.0-language.zip` sha256 `282c0884…61a41c0` (38,681 B) | published 2026-11-29T23:40:28Z (immutable, no new release) | `git ls-remote --tags`; `gh release view ca-sl-1.6.0` |
| ca-skill-compiler | release `v3.0.0` tag | annotated tag object `8108593e8978aa979a7c86f5cdd8cdf244b47760` → commit `15935d345f153e7898a59089480131145109b27a`; Windows asset sha256 `65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342` (19,655,680 B) | published 2026-12-02T10:54:02Z | `git ls-remote --tags`; `gh release view v3.0.0`; live binary `_rel-compiler300/skillc2_v3.0.0_windows_amd64.exe` re-hashed → identical |
| env-openamsm (Owner) | release `owner-mas-1.6.0` tag | annotated tag `f1040f39…` → commit `989e064cc02d4851d1e334a226bbcfd37524d5a3`; `publicationDigest sha256:630e8206157344b21fc42cb58dc4322f3c6fc5da4b8ed99fd743f2b8eefa061b`; `buildIdentity sha256:5837a9a0…e35b`; 22 Capabilities / 22 Callables public; zip sha256 `a4d5272b…9d027` | published 2026-11-30T02:39:24Z; latest release unchanged | `git ls-remote --tags`; `gh release view` body; zip downloaded and hashed; release body/`manifest.json` |
| ca-client-tools (Provider) | main / release tag `v3.0.0` | main `5ba1f490b2364f0216937b9ab78cc8b0400f506f` = tag `v3.0.0` commit (`3db70685…` annotated); interface zip sha256 `6f7f98d5f3b50ea8b286962be560ee4576d0f9689ce106bc6f37854d7493c319` | main unchanged; `v3.0.0` published 2026-12-04T06:13:11Z | `gh api commits/main`; `git ls-remote --tags`; release asset digest via `gh release view` |
| ca-client-tools | PR #59 head | `6ac964561406353e4699a0bb6213c998e37c7ea9` | OPEN / **Draft**; base `5ba1f490…`; 11 commits ahead of main; `_wt-provider59` clean at that head; Windows+Linux CI pass | `gh pr view 59`; `git -C _wt-provider59 status/rev-parse`; `gh pr checks 59` |
| ca-openamsm-plugin | main | `c821f4e027a1ac0dff599367e0b694a577d8f25b` | main unchanged; no tags on it | `gh api commits/main`; local clone `git cat-file -t` |
| env-5gc-sim | main | `fb8aa523167df51deaa2980d8d0feadf1bfc2e62` | main unchanged; `_env-5gc-sim` clean at that head | `gh api commits/main`; local clone |
| ca-runtime | main | `f193039e666772b98f3aae2232ee9894a3ea5ee3` | main unchanged | `gh api commits/main`; file content at that SHA via `gh api` |
| Owner build tree | `/home/z00587616/env-main` | HEAD `9063802fe5413cbed7d864311b4a7db0b68e45e9`, 15 untracked entries (pinned patched build tree, no tracked modifications) | expected pinned patched tree, not a new change | WSL `git -C /home/z00587616/env-main rev-parse/status` |

**Live binaries re-hashed (WSL), all equal to the pins:**
Provider `2179833e1270dba4cc447fcf58a2ff405f4871f2ff24430d2254ccc704c7972f`;
Plugin `99ffa8973947153fab44e3b19c28f2a443e675ded3585d688f1e59714ff70d35`, manifest
`caae76cb662520175a0b74b83bf2c6348972b22c4b14a69d99462042f03dba4b`;
Mock-AMF `31c059156ae34731f3f659bb6171035e01468f6f54a86486653ae88e23b3c99e`;
Compiler `65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342`.
Mock-AMF `go version -m`: `vcs.revision=fb8aa523…`, `vcs.modified=true`, module
`…v0.1.2-0.20261204050335-fb8aa523167d+dirty` — the `+dirty` is consistent with the recorded
“drvfs CRLF artifact” note (the Windows checkout at the pinned commit is clean).

**Owner identity recomputed live:**
`bash scripts/e2e/lab/compute-owner-identity.sh /home/z00587616/env-main` →
`source.tree_sha256=7dfe5a3db4d4bc920bfaa7b844b80336698f90f6c7086b060b93afa4c8556c8d`,
`patch_identity=5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b` (= recorded
build identity `sha256:5837a9a0…e35b`). 20 patches in `provenance/components/owner-patches.sha256`,
names 0001 + 0006–0024, matching the evidence README.

---

## 2. Cross-repository contract integration — what was independently re-derived

### 2.1 ca-skills PR #105 → build inputs → archived artifacts (the core claim of #224)

- Local clone `.agent-tmp/ca-skills-41c19872` is **clean and at exactly** `41c19872…`.
- Decoded **all 19** embedded `build-evidence/*/build-request.json` `files[].bytes`
  (establish 6 + modify 7 + release 6) and compared byte-for-byte with
  `git -C … cat-file -p 41c19872:<path>`: **19/19 MATCH**.
- The 19 paths are exactly the files PR #105 changes for the three Skills (6+7+6 = 19), i.e. no
  extra/missing build input. PR #105 additionally carries `docs/skills/decode-semantic-consumption-1.6.0.md`
  (present at the PR head, absent on `main` — `main` predicates.yaml is still `apiVersion: v1alpha1`).
- Re-hashed the **working trees** of the three committed artifact trees
  (`tests/e2e/artifacts/ca-sl-1.6.0/<skill>`) with the declared tree-digest algorithm:
  `8111befd…a7dae` (7 files), `92358eb3…07c10` (8 files), `667081b1…98d45` (7 files) — **equal to the
  recorded `artifactTreeDigest` and to the archived `provenance/artifacts/` copies**.
- `tests/e2e/artifacts/ca-sl-1.6.0/ARTIFACT-PROVENANCE.json` is **byte-identical** to the archived
  `provenance/ARTIFACT-PROVENANCE.json`.
- **Independent compiler run (reviewer-side):** the hash-matched released Compiler
  `skillc2_v3.0.0_windows_amd64.exe` was executed against the committed evidence:
  - `check --request build-evidence/<s>/build-request.json` → `success:true`, `diagnostics:[]` for
    all three Skills (exit 0);
  - `verify --request … --artifact tests/e2e/artifacts/ca-sl-1.6.0/<s>` → `success:true`,
    `diagnostics:[]` for all three (exit 0). `VerifyArtifact` (`internal/sl16/build.go:204-249` at
    `15935d34`) **rebuilds the request in memory and byte-compares every emitted file**, so this is a
    full deterministic rebuild equality proof, not a shape check.
  (A fresh `build --out <new dir>` could not be completed in this reviewer environment — the
  Compiler stages via `mkdir <dir(out)>/.skillc2-*`, denied for my sandbox; see UNVERIFIED U-01.
  `verify` already covers the same byte-equality property.)

### 2.2 Compiler `/2` frozen contract boundaries (#222 claims)

At commit `15935d34` (`contracts/2/`):
- `contract-package.json`: `status=FROZEN`, `version=3.0.0`, `apiFamily=2`,
  `languageTarget=connectionagent.io/v1.6.0`. ✔ matches doc.
- `artifact-manifest.schema.json#/$defs/outputFile.role` enum = exactly
  `procedure, ingress-links, request-schema-descriptor, request-schema-g4-root,
  request-schema-g4-resource, when-checked-expr, when-descriptor-set, script-source, script-schema`
  — **no Predicate compiled-program role**. `skills[]` has no `predicates[]` program field;
  `$defs/when` = `{checkedExprPath, descriptorSetPath, sourcePath, sourceRange}` (+ optional
  `requestSchemaRef`, `resolvedRequestSchemaLocation`). ✔ matches doc.
- `internal/sl16/procedure.go:549-631` `parsePredicateDefinition` only validates
  `evaluator.type ∈ {cel,script}` and stores `expression|script` as an opaque `definition.Body`
  string — **no CEL parse/type-check**. `cel-go` in the 1.6.0 pipeline is used only by
  `internal/sl16/check.go`, `when_event.go`, `when_input.go`, `when_nullable.go` (the `when` path);
  `internal/compiler/cel_check.go` is explicitly the **v1alpha4 legacy** path (file header).
  ✔ matches doc.
- `validationScope.notValidated` includes `runtime-selection`, `provider-package-consumption`,
  `production-qualification`, `dependency-schema-keyword-validation`, `script-execution` — i.e. the
  compiler itself does not claim runtime product qualification. ✔
- `tests/golden/report-20261130.json` @ `15935d34`: `compilerRuns=12`, `hostCases=5`
  (G0-005/006/007/008/014 `NOT_APPLICABLE_HOST`), `blockedCases=7`
  (G0-018…024 `BLOCKED_SR031`), `fileSHA256=0926678055…c3516b`. ✔ exactly matches #222 row 5.
- Compiler issue **#62 is OPEN** (75 comments, last update 2026-12-02T07:18:31Z). ✔

### 2.3 CA-SL 1.6.0 CEL/G.4 profile limitations (#222/#223 claims)

- Frozen spec `docs/规范/CA-SL 1.6.0完整语言规范.md` (642 lines) verified at cited lines:
  L156 `arguments` = supported SourcePath or scalar literal only; L232 EBNF
  `Expression = SourcePath | ScalarLiteral ;`; L398-404 1.6.0 CEL profile allows only
  bool/scalar constants, static field access, parens, `!`, `&&`, `||`, `==`, `!=`,
  same-numeric-type comparison, `has(x.field)`, `size(x)`; **denies** macros/comprehension,
  dynamic index, slices, object construction, dynamic member names, reflection, user functions,
  time, random, external data; int64/double may not implicitly mix; L463 local object used for a
  SourcePath must be closed (`additionalProperties:false`), `items` single-schema only (L464).
- ca-skills release `ca-sl-1.6.0` asset `contracts/ca-sl-1.6.0/author-profile.json`
  (git blob `afd74807c6bcfc9d0f51c9522e6798f9aef02c98`, **same blob on `main` and on the tag**):
  `status=RELEASE_READY`, `evidence.conformance=publisher-static-profile-and-golden-only`,
  `evidence.compilerRuntimeProductQualification=false`; `when.allowedSyntax` / `deniedSyntax`
  exactly as quoted in the docs; **no runtime-binding field** (“who executes, by which profile”).
- `tests/golden/ca-sl-1.6.0/golden-cases.json` blob `1744baf9…` purpose =
  “Declarative conformance expectations; compiler executable test harness / real validation still
  NOT_RUN.”; release record `docs/releases/ca-sl-1.6.0.md` line 41 “**Not qualified by this
  release:** … CEL execution against all semantic Golden …”. ✔
- ca-runtime `main` `f193039e…` `docs/design/runtime-api2-wiring-plan-20261201.zh-CN.md` line 3:
  `PLAN_ONLY / NOT_STARTED / BLOCKED_ON_AC_013_03_FREEZE` ✔; `go.mod` has
  `github.com/google/cel-go v0.26.1`; `internal/execution/engine/applicability.go` has an internal
  `evaluateApplicabilityWhen` — internal reference implementation only, not a Next dependency. ✔
- Next #153 latest comment (`7518176814`, 2026-12-08) states **AC-013-03 (API `/2` field freeze) is
  OPEN, product acceptance not PASS**, Runtime `/2` not wired. Issue **#153 OPEN** (20 comments). ✔

### 2.4 Owner 1.6.0 (#224 component identity)

- Archived `tests/e2e/artifacts/ca-sl-1.6.0/installed/owner-mas-1.6.0/{manifest.json, tool-catalog.yaml,
  evidence-guarantees.yaml}` are **byte-identical to the release zip members** (downloaded
  `openamsm-mas-owner-1.6.0.zip`, sha256 `a4d5272b…9d027`, from the live release).
- Release `manifest.json`: `publicationDigest=sha256:630e8206…061b`,
  `buildIdentity=sha256:5837a9a0…e35b`, `languageTarget=connectionagent.io/v1.6.0`,
  `schemaVersion=openamsm.mas-publication/v2`, `publicCount={callables:22, capabilities:22}`,
  `operationCount=23` (22 public + internal `MAS.RECONCILE`), `upstreamTreeSha256=7dfe5a3d…`.
- The **build-request `mas` dependency closure is also byte-identical to the release**: all 45
  embedded Owner schema/yaml members equal their `openamsm-mas-owner-1.6.0.zip` members (0 mismatches),
  and the embedded interface-package wrapper is `connectionagent.io/interface-package/2` v1.6.0
  publisher `openamsm.smf.mas`. ⇒ the three artifacts were compiled against the exact Owner release.

### 2.5 Provider v3.0.0 / PR #59 and the #223 field-matrix claims

- `ca-client-tools` main `5ba1f49…` (= release `v3.0.0` tag commit; interface asset
  `ca-client-tools_interface_3.0.0.zip` GitHub digest `6f7f98d5…3c319`, exactly the sha256 recorded
  in the evidence `PROVENANCE.md`).
- `contracts/provider-bindings/v3/schemas/codec/nas-5gsm-decode-output.schema.json` @ main:
  `projection.requestedQosFlows[]` items `required:["qfi","operation"]`, both `integer`;
  `fiveQi` is **not** a declared field (only `fiveQiWithoutAuthorization` +
  `requestedQosHasUnauthorizedFiveQi`, “such a result is never qualified”); `authorizedQosFlows`
  exists only for 0xC2/0xCB; `header.pduSessionIdentity` integer 1..15 and `header` object-level.
  ✔ exactly the #223 field-authenticity matrix.
- The **embedded `provider` dependency closure** in the build requests contains these two Codec
  output schemas byte-identical to repo main (`nas-5gsm-decode-output.schema.json` 13,901 B,
  `ngap-n2-sm-transfer-decode-output.schema.json` 11,715 B — 2/2 match); the installed
  `installed/provider-interface-3.0.0/package.json` is byte-identical to the embedded wrapper
  (5,133 B). ⇒ artifacts compiled against the released Provider interface 3.0.0.
- `protocol/nas5gsm/modify.go` @ PR #59 head: `QoSFlowOperationCreate=1`, `Delete=2`, `Modify=3`,
  `Valid()` accepts only those three — matches #223 (b) semantics.
- Archived `decode-provider-response.json` is the Provider **response frame**
  `{"httpStatus":200,"response":{"protocol":…,"projection":{"requestedQosFlows":[{"operation":3,
  "qfi":1,…}]},"qualification":{"qualified":true,…}}}` — confirms #223 (f): the Host observation
  output envelope is the frame, and the harness unwraps `response`; the Host-side product projection
  remains a contract gap (doc correctly says UNVERIFIED/product-side).
- Pinned Skills confirm the exact gaps: modify `predicates.yaml` gate has
  `has(decoded.projection.requestedQosFlows) && size(...)==1 && (!has(requestedQosHasUnauthorizedFiveQi)
  || ==false)` and **no `operation` condition**; `procedure.yaml apply_qos_delta` args are all
  `inputs.qosTarget.*` with `qos_flows_delta:"1"`; release `build_command` uses `pti: inputs.pti`.
  ✔ #223 §2(a)(b)(c) reproduced from the pinned source.
- **State nuance:** Provider release `v3.0.0` = main `5ba1f49`; PR #59 (`6ac96456`, 11 commits ahead,
  OPEN/Draft) is the **executed runtime Provider build**, recorded in `provenance.json`
  (`components.provider.pullRequest=59`, commit, binary sha). Artifact contract closure = released
  interface 3.0.0; runtime binary = unmerged PR build. Transparent in the evidence, but see NOTE 4.

### 2.6 Plugin (#225 owning-ingress citations)

At `ca-openamsm-plugin` main `c821f4e0…` (verified via `git show`):
- `plugin.yaml`: exactly three ingresses — `nsmf.create-sm-context`, `nsmf.update-sm-context`
  (`n1.request required:true`; optional `n2.request`/`n2Ext1.request`), and
  `nsmf.update-sm-context.continuation` (optional `n1.confirmation`/`n2.confirmation`), plus
  delivery response schemas/slots. **No `contextProjection` field** anywhere in the repo (grep).
- `internal/event/mapping.go`: `TypeUpdate` for 0xC9 (N1Modify) / 0xD1 (N1Release);
  `TypeContinuation` for 0xD4 (N1ReleaseComplete) or the three N2 completions
  (`internal/event/n2.go`: `PDU_RES_SETUP_RSP`, `PDU_RES_MOD_RSP`, `PDU_RES_REL_RSP`).
- `eventPayload` = `{operationId, smContextRef, request (raw SmContextUpdateData), discriminator
  {n1MessageType, n2SmInfoType}}`; the update fixture request contains only
  `n1SmMsg{contentId}`, `n2SmInfo{contentId}`, `n2SmInfoType`. The compiled Modify request schema
  requires `[supi, pduSessionId, entryKind, requestKind, qosTarget]` and Release requires
  `[supi, pduSessionId, entryKind, trigger, pti, requestKind]`. ⇒ **#225 G6 verified: the normalized
  update payload carries no Skill business context and F06 §407 forbids the Host from fabricating it.**
- `internal/event/t0.go:37-69` binds the production `ClientToolsClassifier`
  (`ca-client-tools v1.3.0`); `cmd/openamsm-plugin/main.go:17` selects it as the production default.
- `internal/sbi/request.go` `parseTarget`: `POST /sm-contexts` → Create,
  `/sm-contexts/{ref}/modify` → Update; `internal/plugin/ingress.go`: per-stream waiter
  `registry.Register(eventID, eventType)` (L87), `externalRequestId` from configured header
  (L101-111), `ingress.event`, ack wait, then delivery wait with default
  `deliveryTimeoutMs=30000` (`internal/plugin/config.go:44`); `internal/delivery/delivery.go`
  `Claim(channelID, eventType)` rejects an eventType mismatch (L290-303).
- Module-level proof exists: `TestAC00902UpdateProductionClassifierEndToEnd` (e2e_test.go L297),
  `TestAC00902UpdateAndContinuationMappingWithTestDouble` (L346), negatives L441-659,
  concurrent streams L682/786. `composite_mockamf_test.go:39-41` still contains the stale
  “Update classification is BLOCKED_EXTERNAL_INPUT” comment and only a create composite — exactly as
  #225 §1.3/§2.3 describes. ⇒ **“Plugin needs no code change for ingress ownership” is supported.**

### 2.7 Evidence provenance records the exact external SHAs; no PR-head substitution

- `provenance.json` records: skill source `41c19872…` + base `8f5679af…` “OPEN/DRAFT (candidate,
  not a release)”; Compiler `3.0.0` commit `15935d34…`, tag object `8108593e…`, binary
  `65e9ffd8…`; Provider PR #59 commit `6ac96456…` + binary `2179833e…`; Plugin `c821f4e0…` +
  binary `99ffa897…` + manifest `caae76cb…`; Mock-AMF `fb8aa523…` + binary `31c05915…` +
  `vcsModified=true` + note; Owner tag commit `989e064c…`, build/patch identity `5837a9a0…`,
  env head `9063802f…`, 20 patches; sidecar `bcd838a8…`; Host head `96baab06…`.
- `grep 6b6600db` over the evidence directory: **ABSENT** (no PR-head substitution). The executed
  head `96baab06…` appears in 10 evidence files; `git diff 96baab06..6b6600db -- src scripts` is
  **empty**.
- `provenance/components/compiler-binary.sha256` = released binary digest; `owner-patches.sha256`
  has exactly 20 entries.
- Evidence index: 155 files, 150 `SHA256SUMS` entries; the 5 unindexed files are `SHA256SUMS`
  itself plus the 4 verifier outputs/`run.log` (`provenance/verification.txt`,
  `provenance/provenance-verification.json`, `provenance/verification-sums.json`, `run.log`),
  which is exactly the documented design (index written after the verifier report) and is stated in
  the stage-M doc §4. Recorded results: `independent-verification.json` 55 checks / 0 failed;
  `provenance/provenance-verification.json` PASS 252/252; `verification-sums.json` PASS 154/154;
  `provenance/status.txt = PROVENANCE_COMPLETE`.
- Evidence sizes: 155 files / 2,206,625 B (2.10 MiB); PR body “155 files, 2.2 MB” ✔.
- Semantic dimensions are reported independently and **not** overclaimed:
  `business_side_effects=PASS` (#197), `product_predicate=BLOCKED` (#222),
  `decode_data_consumption=BLOCKED` (#223), `plugin_ingress=PARTIAL` (#225), `provenance=PASS`
  (#224). Cross-checked against the run JSONs: create `testDoubles.whenEvaluator =
  "TEST_DOUBLE_WHEN_RUNTIME (no CEL executed)"`, `predicateEvaluator={"label":
  "HARNESS_VALUE_BASED …","calls":[]}`; modify `decodeGate.correctedCelSource = "ca-skills PR #105
  head 41c1987 …"`, `resolvedArguments` = Provider frame; `modify-facade-events.json` records the
  harness facade at `127.0.0.1:18094` (not the plugin) — so the PARTIAL/BLOCKED claims are accurate.

---

## 3. Integration findings

| id | severity | claim / file | external evidence | verdict |
|---|---|---|---|---|
| **INT-P1-01** | **P1** | PR head (and executed head) **fails the repo’s `Python Toolchain Policy` CI gate**; PR body says “Full CI suite is left to the PR checks”. New file `scripts/e2e/lab/artifact-provenance.py` usage docstring lines 21 and 29 contain bare `python artifact-provenance.py …`. | Check-runs API: `Python Toolchain Policy` = **failure** at `6b6600db` (run 48241733383) and at `96baab06`, `c511601b`, `daf29c58`, `3d2988b5`; **success** at `e7806ecd` (before the provenance file was added by `d2303d7e`). Job log: `BARE_PYTHON_ENTRY: scripts/e2e/lab/artifact-provenance.py: python artifact-provenance.py --generate \` and `… --verify --root …`; `PYTHON_TOOLCHAIN_POLICY_FAIL`. `scripts/python_toolchain_policy.py:112-118,435-441` flags any added line matching `python <file>.py` when it lacks `uv run`. | **CHANGES REQUIRED.** Real gate failure introduced by this PR’s added script; must be fixed (e.g. `uv run python …` in the usage block, or equivalent) before Ready/merge. All other checks on the head pass (Module tests ubuntu/win, Python Lock Consistency, review context, SR-003 provenance). |
| **INT-P2-01** | P2 | `tests/fixtures/compiler2/artifact-manifest.schema.provenance.json#bytePinningNote` claims the vendored frozen `/2` schema “is byte-identical to the release archive member” and that “`tests/fixtures/.gitattributes` pins it to LF so a Windows `core.autocrlf` checkout cannot change the working-tree bytes”. | The **committed git blob is correct**: `git show HEAD:…` = 23,597 B, sha256 `75df7d2a…fcc` = release member sha256 (byte-identical to compiler `contracts/2/artifact-manifest.schema.json` @ `15935d34`; also the release asset digest `694bba76…` matches). **But the worktree file is CRLF** (24,513 B; `git ls-files --eol` → `w/crlf`), because `tests/fixtures/.gitattributes` only pins `*.jsonl text eol=lf` — there is no rule for `compiler2/*.json`. The test survives only because it folds CRLF→LF (`sha256Normalization`). Same shape for `tests/fixtures/owner/owner-mas-1.6.0-tool-catalog.yaml` (blob 19,846 B = release member `82b9bae1…`; worktree CRLF 20,534 B; its own note is accurate, no pin claim). | **Minor fix recommended:** add explicit `eol=lf` attributes for these vendored files or correct the note. No false PASS of artifact bytes (blob-level equality verified). |
| **INT-P2-02** | P2 | PR #221 description (final head) states the WSL drvfs runtime view as “`tracked_dirty=334 / eol_only=true` (… the 16.8 MB CRLF diff is recorded …)”, and “2.2 MB”. | Final evidence `provenance.json#host.runtimeView` = `trackedDirty=395`, `patchBytes=21024810` (≈20.05 MiB), `patchSha256=1148b8d8…`; `provenance/host/wsl-status*.txt` list 395 entries. The 334/16.8 MB figures correspond to the earlier run head `4fa7c63b`, not to `96baab06`. (Other body counts are correct: 55/55 finalizer checks, 252/252 verifier, 154/154 index, 155 files, 2,206,625 B.) | **Fix PR description numbers** (body text stale vs final evidence). No impact on evidence correctness. |
| **INT-NOTE-01** | NOTE | Boundary-check base SHA in the review brief: `git diff --name-only 05319caf..6b6600db` “batch only adds `scripts/e2e/**`, `tests/e2e/artifacts/ca-sl-1.6.0/**`, `docs/issue-22*.md`, `docs/sr-010-*.md`, `artifacts/acceptance/20261209-sr010-lifecycle-provenance/**`; no `src/`, `tests/test_*`”. | `05319caf` **is `origin/main` and the PR base** (`gh pr view --json baseRefOid`), so that range is the **entire 66-commit PR**: 481 files, +103,919/−146 — and it *does* contain `src/`, `tests/test_*`, `tests/fixtures/*`, `.gitignore`, `examples/echo/skill_only.py` (the feature implementation, as expected for a feature PR). The **evidence-only delta** is `96baab06..6b6600db` = **84 files**: 82 under the evidence dir + 2 `docs/sr-010-*.md`; `src/` and `scripts/` empty. **Forbidden paths are untouched in both ranges**: no `docs/规范/**`, `docs/SR/**`, `Agent.md`, `pyproject.toml`, `uv.lock`, `.github/**`. | Boundary holds under the correct interpretation; the brief’s stated scope does not match the stated base SHA. `scripts/e2e/**`, `tests/e2e/artifacts/ca-sl-1.6.0/**`, `docs/issue-22*.md` belong to earlier commits of the same PR. |
| **INT-NOTE-02** | NOTE | “Engineered evidence is for the final PR head.” | Executed/archived run is at `96baab06…`; `6b6600db…` is evidence/docs only (`git diff 96baab06..6b6600db -- src scripts` empty; 84-file delta as above). `provenance.json#host.head` = `96baab06…`; `grep 6b6600db` in evidence = absent. | Claim holds; no PR-head substitution. |
| **INT-NOTE-03** | NOTE | PR body known limitation #5 only flags the Provider **sidecar** as “not a published package”. | The **executed Provider runtime binary** is also an unmerged PR build (`ca-client-tools` PR #59 head `6ac96456`, 11 commits ahead of main; release `v3.0.0` = main `5ba1f49`), while the artifact dependency closure is the released Provider interface `3.0.0`. Both identities are recorded in `provenance.json` (PR number + commit + binary sha), so the evidence is transparent; only the PR-body limitation list understates it. | Suggested wording fix only; no evidence defect. |
| **INT-NOTE-04** | NOTE | Analysis docs #222/#223/#225 pin their snapshot tables to worktree head `e7806ecd…` and say (e.g. #222 §0.1) “PR #221 head e7806ecd; 299 files, +75097/−146, 56 commits”. | Verified true **for that snapshot**: `git diff --shortstat 05319caf..e7806ecd` = 299 files, +75,097/−146; 56 commits. Final PR is 481 files / +103,919/−146 / 66 commits. The docs are explicitly snapshots, and all *external* SHAs they cite are unchanged; but readers must not read them as final-head state. | NOTE (stale-but-labelled snapshot; no contradiction of external state). |
| **INT-NOTE-05** | NOTE | #223 §6.4 lists as UNVERIFIED: “ca-skills three SHAs (ca1fe1c8 / 41c19872 / fec57a7) byte equivalence unknown”. | At the **final head** this is resolved: `tests/e2e/artifacts/ca-sl-1.6.0/PROVENANCE.md` revision section documents the old `ca1fe1c8` pin as stale and pins `41c19872`; `ARTIFACT-PROVENANCE.json` + build-evidence embed `41c19872`; 19/19 embedded inputs are byte-identical to `git show 41c19872:<path>`; compiler `verify` passes on the archived trees. | Doc is a historical snapshot; UNVERIFIED item is closed by later evidence. |
| **INT-NOTE-06** | NOTE | Provenance `buildCommand` strings say `skillc2 <check|build|verify> --request <request> --out <dir>`. | Compiler CLI: `verify` requires **`--artifact <dir>`** (`cmd/skillc2/main.go:69-75`, `verify requires --artifact`); `build` uses `--out`. `tests/e2e/artifacts/ca-sl-1.6.0/PROVENANCE.md` documents the correct three commands, so the generic field is merely imprecise. | NOTE (reproduction docs should use `--artifact` for `verify`). |
| **INT-NOTE-07** | NOTE | Prior implementation review `APPROVE_FOR_READY` (head `daf29c58`) and PR body “not ready” framing. | The prior review’s U-05 states GitHub-side facts were unverified offline; the red `Python Toolchain Policy` gate already existed at `daf29c58`. The `APPROVE_FOR_READY` verdict therefore did not (and could not) cover the CI gate. No contradiction of the implementation review’s technical findings. | NOTE (scope limitation of the earlier review; INT-P1-01 is new information). |

No P0 findings. No cross-repository contract contradiction was found: every value the analysis docs
and the evidence assert about ca-skills, ca-skill-compiler, env-openamsm, ca-client-tools,
ca-openamsm-plugin, env-5gc-sim and ca-runtime matches the live external state, and none of the
`BLOCKED`/`PARTIAL` dimensions is reported as PASS.

---

## 4. Boundary audit

**Changed-path scope**
- `git diff 96baab06..6b6600db -- src scripts` → **empty** (executed code == PR head code).
- `git diff --name-only 96baab06..6b6600db` → **84 files**: 82 under
  `artifacts/acceptance/20261209-sr010-lifecycle-provenance/` + `docs/sr-010-stage-m-provenance-20261209.md`
  + `docs/sr-010-m2-host-create-ingress.md`. No code, tests, frozen docs, or CI files.
- Full PR diff `05319caf..6b6600db` (481 files) contains **none** of: `docs/规范/**`, `docs/SR/**`,
  `Agent.md`, `pyproject.toml`, `uv.lock`, `.github/**` (checked by path filter). It does add the
  feature implementation (`src/`, `tests/test_*`), contractual fixtures (`tests/fixtures/*`),
  `.gitignore` (`/ca-artifact-test-*/`) and a one-line `examples/echo/skill_only.py` fix — all part of
  the previously implementation-reviewed feature PR, none of them a frozen CA-SL / Compiler `/2` /
  Owner 1.6.0 artifact.
- Vendored frozen-contract copies are **byte-identical at the git-blob level** to their authorities:
  `tests/fixtures/compiler2/artifact-manifest.schema.json` → compiler `contracts/2/…` @ `15935d34`
  (sha256 `75df7d2a…`); `tests/fixtures/owner/owner-mas-1.6.0-tool-catalog.yaml` → Owner release member
  (sha256 `82b9bae1…`); `tests/fixtures/provider/runtime-bindings-owner160.yaml` and
  `tests/e2e/artifacts/provider/runtime-bindings-owner160.yaml` → ca-client-tools PR #59
  `artifacts/issue58/sidecar160/runtime-bindings.yaml` (sha256 `bcd838a8…`, 99,954 B, byte-equal).

**Upstream repos untouched** (read-only clones, `git status --porcelain`):
`_wt-provider59` clean @ `6ac96456…`; `_env-5gc-sim` clean @ `fb8aa523…`;
`ca-openamsm-plugin` clean @ `4f04b3f…` (contains `c821f4e0…`); `ca-runtime` clean;
`_skills105` clean @ `ca1fe1c8…`; `ca-skills` clean; `ca-client-tools` clean;
`ca-skill-compiler` clean @ `f021e430…`; `.agent-tmp/ca-skills-41c19872` clean @ `41c19872…`.
WSL `/home/z00587616/env-main` HEAD `9063802f…` (matches the pinned `envHead`) with 15 untracked
pinned-tree entries and no tracked modifications — i.e. the pinned patched build tree, not a new change.

**PR / issue / release state**
- PR #221: **OPEN / Draft**, not merged, `mergedAt=null`, base `main` `05319caf…`.
- `gh release list` ca-agent-next → **empty**; `git tag --points-at HEAD` → **empty**.
  ca-skills latest release still `ca-sl-1.6.0` (2026-11-29); ca-skill-compiler still `v3.0.0`;
  env-openamsm still `owner-mas-1.6.0`; ca-client-tools `v3.0.0` published by the Provider repo
  itself, not by this PR. No tag points at `41c19872…` or `c821f4e0…`.
- Issues: **#222, #223, #224, #225, #197 all OPEN** (#222–225 created 2026-12-09 with 0 comments;
  #197 OPEN, 126 comments); Next **#153 OPEN**; Compiler **#62 OPEN**.
- CI on the PR head: `Python Toolchain Policy` **failure** (INT-P1-01); `Python Lock Consistency`,
  `Generate review context`, `Trusted SR-003 SHA provenance`, `Module tests (ubuntu 3.12)`,
  `Module tests (windows 3.14.6)` = success; `Bootstrap Policy Check` = skipped (by design, PR != 115).

---

## 5. Verdict

**`INTEGRATION_CHANGES_REQUIRED`**

- **Cross-repository / contract integration: consistent.** Every external identity, frozen-contract
  boundary, field-matrix claim and provenance pin in the PR’s evidence and analysis documents was
  re-derived from the live upstream repositories and holds byte-for-byte (section 2). The three
  `BLOCKED`/`PARTIAL` semantic dimensions are reported as blocked/partial and are not overclaimed.
- **But the PR head is not Ready-ready:** one P1 — the repo’s own `Python Toolchain Policy` gate is
  **red at `6b6600db`** (and was red at the executed head `96baab06`), caused by bare `python …`
  usage lines added in `scripts/e2e/lab/artifact-provenance.py`; plus two P2 wording/pinning
  inaccuracies (INT-P2-01, INT-P2-02). INT-P1-01 must be fixed before any Ready/merge action; the
  P2s should be fixed at the same time.
- Once INT-P1-01/P2-01/P2-02 are addressed, I see **no cross-repository blocker** to the batch’s
  provenance/analysis deliverable, and no reason to distrust the archived evidence.

**Explicit statement:** this is an independent, read-only review comment. It is **not** a GitHub
approval, not a Ready-for-review action, and it does **not** authorize merge, release, tag,
publication, or any upstream change. PR #221 remains OPEN / Draft; the merge/Ready decision belongs
to the maintainers. No commit/push/edit/post was made during this review.

---

## 6. UNVERIFIED (reviewer-side limitations)

1. **Fresh `skillc2 build --out <new dir>`** could not be completed in this reviewer environment: the
   released Compiler stages output via `mkdir <parent-of-out>/.skillc2-<rand>`, which returned
   “Access is denied” for every location tried (including `%TEMP%` and a WSL UNC path), while the
   same shell can create directories there — a review-environment restriction, not a repo defect.
   **Mitigation:** `skillc2 verify` performs a full in-memory deterministic rebuild and byte-compares
   every emitted file (`internal/sl16/build.go:204-249`), and passed 3/3 on the archived trees; the
   committed `ARTIFACT-PROVENANCE.json` also records two identical rebuild digests.
2. **Exact WSL runtime-view diff digest/bytes** for the final run (`patchSha256=1148b8d8…`,
   21,024,810 B) cannot be independently recomputed (deliberately not archived). Only the 0-byte
   EOL-insensitive patch, the clean Windows-git status and the 395-entry `wsl-status` listing are
   available; the “EOL-only” conclusion follows from the recorded EOL-insensitive empty diff.
3. **Historical revision narrative** in `PROVENANCE.md` (previous committed `release` built from a
   CRLF `_art-integration` request; `establish` tree previously absent) was not re-derived — the
   superseded bytes no longer exist in the branch tip.
4. **Owner `publicationDigest`** (`sha256:630e8206…`) was verified from the release asset body and the
   archived `manifest.json`, not recomputed from the env-main patch chain (only `buildIdentity` /
   `upstreamTreeSha256` were recomputed live).
5. **Plugin behaviour under a real Mock-AMF Update composite** cannot be executed here (the Plugin
   repo has no update composite, and #225 marks that external gap as G7/B4). Verified by code +
   module-level tests only; the evidence itself reports `plugin_ingress=PARTIAL`.
6. **#153’s aggregate G0 count** remains unverified (the docs already mark it UNVERIFIED; the latest
   #153 comment confirms AC-013-03 OPEN and Runtime `/2` not wired).
7. The **prior implementation review’s own verification residues** (its U-01…U-10) were not re-run;
   this review is integration-scoped and relies on the bytes it re-derived above.

---

# Addendum — final head `d49666370e90609a16161d31e95cba5ff64faec2` (delta verification only)

**Scope:** this addendum verifies only the delta since the reviewed head `6b6600db` and re-states the
verdict. The full review above (external snapshot, contract integration, boundary, UNVERIFIED) remains
valid; no external pin changed, so nothing in sections 1–2 needed re-derivation.

- New final PR head: **`d49666370e90609a16161d31e95cba5ff64faec2`** — `gh pr view 221`: OPEN / **Draft**,
  `baseRefOid=05319caf…` (= `main`), `mergeable=MERGEABLE`, `mergedAt=null`, updated 2026-12-09T06:37:05Z.
- Executed-code head of the final evidence run: **`11c81fb05747834d9c5a081472be411867892a33`**.
- Delta `6b6600db..d4966637` = **2 commits / 83 files**:
  - `11c81fb0` — `fix(sr-010): use uv-run entry points in the artifact-provenance usage`
    (P1 INT-P1-01 fix + the #224 doc reproduce block);
  - `d4966637` — `evidence(sr-010): final Stage-M lifecycle run at the CI-clean head (#224)`.
- Changed paths in the delta: 80 × `artifacts/acceptance/20261209-sr010-lifecycle-provenance/**`,
  `docs/sr-010-stage-m-provenance-20261209.md`, `docs/sr-010-m2-host-create-ingress.md`,
  `scripts/e2e/lab/artifact-provenance.py` (the P1 fix only).
  **No path under `src/`, `tests/test_*`, `docs/规范/**`, `docs/SR/**`, `Agent.md`, `pyproject.toml`,
  `uv.lock`, `.github/**`** (path filter returns none).
- **Evidence-only commit verified:** `git diff 11c81fb0..d4966637 -- src scripts` → **empty**.

## A.1 P1 resolution — INT-P1-01 (resolved)

- Code: `scripts/e2e/lab/artifact-provenance.py:21,30` now read
  `uv run --no-sync --locked --group dev --extra plugins python \` +
  `scripts/e2e/lab/artifact-provenance.py …`; the #224 doc reproduce block was fixed the same way
  (`docs/sr-010-stage-m-provenance-20261209.md` §5). Both bare `python artifact-provenance.py`
  lines that the policy flagged are gone.
- Repo gate re-run by this reviewer (read-only):
  `uv run --no-project --python 3.14.6 python scripts/python_toolchain_policy.py --repo-root . \
  --base-sha 05319caf… --head-sha d4966637… --base-ref main --pr-number 221 \
  --baseline-file .github/python-toolchain-baseline.json`
  → **`PYTHON_TOOLCHAIN_POLICY_PASS`** (`Changed files: 481`, exit 0).
- GitHub CI on `d4966637`: **`Python Toolchain Policy` = success** (2026-12-09T06:37:27Z); also
  success: `Python Lock Consistency`, `Generate review context`, `Trusted SR-003 SHA provenance`,
  `Module tests (ubuntu-latest, Python 3.12)`; `Bootstrap Policy Check` = skipped (by design).
  The `cancelled` entries are superseded duplicate workflow dispatches, not failures.
  **Transient caveat:** `Module tests (windows-latest, Python 3.14.6)` was still `in_progress`
  (no conclusion) when this addendum was written — not a failure; it was success at the two prior
  heads and should be re-read once it settles (A.5 UNVERIFIED-A1).

## A.2 P2-02 resolution — PR body numbers (resolved, one residual NOTE)

- PR #221 description now records the final executed head `11c81fb0…` and the final evidence
  runtime-view values: “`tracked_dirty=347 / eol_only=true` … the 19.2 MB CRLF diff”, matching
  `provenance.json#host.runtimeView = {trackedDirty: 347, eolOnly: true, patchBytes: 19,199,176,
  patchSha256: 0de79d2f…}` and the evidence README (“WSL git tracked-dirty `347`”). **INT-P2-02 fixed.**
- Residual NOTE (new, cosmetic): the PR body “Tests” bullet still says
  “`verify-provenance.py` → PASS 250/250; `--sums-only` → PASS 151/151”, while the final evidence
  records **252/252** and **154/154** (the body’s own Evidence paragraph correctly says 252/252 and
  154/154). No evidence defect — body text only.

## A.3 P2-01 disposition — reclassified PRE-EXISTING RESIDUAL (not introduced by this delta)

- `tests/fixtures/compiler2/artifact-manifest.schema.json` and its
  `artifact-manifest.schema.provenance.json` were **not touched** in `6b6600db..d4966637`
  (0 matching paths). File history: introduced earlier in the PR by `cee9b7d6`
  (“pin the official /2 manifest Schema as a provenance fixture”) and `b007996e` (SR-004), i.e. it is
  a pre-existing residual of earlier review cycles, **not** part of the #224 evidence batch.
- Substance re-confirmed at the new head: the committed **git blob is byte-identical** to the frozen
  Compiler `contracts/2/artifact-manifest.schema.json` @ `15935d34` (23,597 B, sha256
  `75df7d2a…fcc`; release asset digest `694bba76…` matches). The only inaccuracy is the
  `bytePinningNote` claim that `tests/fixtures/.gitattributes` pins it to LF (it only pins `*.jsonl`;
  the Windows worktree is CRLF and the test folds CRLF→LF). ⇒ **No false PASS, no frozen-contract
  drift.** Disposition: **NOTE / pre-existing residual for a separate cleanup**, not a blocker and
  not counted against this batch.

## A.4 Regenerated evidence verified at the new executed head

- `provenance.json`: `complete=true`, `incompleteReasons=[]`, `host.head=11c81fb0…`,
  `host.trackedDirty=0`, `runUtc=2026-12-09T06:34:15Z`; `runtimeView={trackedDirty:347,
  eolOnly:true, patchSha256:0de79d2f…, patchBytes:19,199,176}`.
- No PR-head substitution: `grep d4966637` over the evidence tree = **absent**; `11c81fb0…` appears in
  10 evidence files; evidence README/doc updated to `11c81fb0`.
- Verification results: `provenance/verification.txt` status **PASS**, `failedChecks=[]`;
  `independent-verification.json` 55 checks / 0 failed; `provenance-verification.json` PASS **252/252**;
  `verification-sums.json` PASS **154/154**; `provenance/status.txt` `PROVENANCE_COMPLETE`.
- Package: **155 files / 2,212,436 B** (2.21 MB decimal — PR body “155 files, 2.2 MB” ✔);
  `SHA256SUMS` **150** entries (same documented 5 self/verifier-output exclusions as before).
- Semantic dimensions unchanged and still not overclaimed:
  `business_side_effects=PASS` (#197), `product_predicate=BLOCKED` (#222),
  `decode_data_consumption=BLOCKED` (#223), `plugin_ingress=PARTIAL` (#225), `provenance=PASS` (#224).
- **External pins unchanged** in the regenerated record: ca-skills `41c19872…` PR #105 OPEN/DRAFT;
  Compiler `3.0.0` / `15935d34…` / tag `8108593e…` / binary `65e9ffd8…`; Provider PR #59 `6ac96456…` /
  binary `2179833e…`; Plugin `c821f4e0…` / binary `99ffa897…`; Mock-AMF `fb8aa523…` / binary
  `31c05915…`; Owner tag `989e064c…` / build identity `sha256:5837a9a0…` / env head `9063802f…`;
  sidecar `bcd838a8…`. Artifact tree digests unchanged (`8111befd…`, `92358eb3…`, `667081b1…`) and
  `tests/e2e/artifacts/ca-sl-1.6.0/ARTIFACT-PROVENANCE.json` is still byte-identical to the archived
  copy. ⇒ **No new cross-repository contradiction.**

## A.5 Boundary / state at the new head

- PR #221 **OPEN / Draft**, not merged; base `main` `05319caf…`.
- `git tag --points-at HEAD` → **empty**; `gh release list ca-agent-next` → **empty**.
- Issues **#222, #223, #224, #225, #197 all OPEN** (still none closed by this PR).
- Upstream clones re-checked earlier remain read-only/clean; the delta touches only this repo’s
  scripts/docs/evidence. No upstream repo was modified by the new commits (no cross-repo writes in the
  83-file delta).
- UNVERIFIED-A1 (transient): Windows `Module tests (Python 3.14.6)` conclusion on `d4966637` was not
  yet available at addendum time (`in_progress`); re-read the head check-runs when it settles.

## A.6 Final verdict

**`INTEGRATION_APPROVE`** (integration scope only — **not** a GitHub approval; **no merge, Ready,
release, tag or publication is authorized**).

Rationale: the P1 that blocked the previous verdict is fixed and re-proven locally
(`PYTHON_TOOLCHAIN_POLICY_PASS`) and on CI (policy check success); the final evidence is regenerated at
the recorded executed head `11c81fb0` with a COMPLETE provenance verdict (55/252/154 checks, 0 failed),
no PR-head substitution, unchanged external pins and unchanged blocked/partial semantic dimensions; the
delta is boundary-clean (evidence/docs/P1-fix only; `src scripts` empty between executed and final
head; no frozen/unupstream paths touched; no tags/releases/issues closed). Remaining items are notes
only:

1. **P2-01 (pre-existing residual, NOTE):** vendored fixture `.gitattributes` LF-pin claim inaccurate
   (worktree CRLF; blob-level fidelity verified; test folds CRLF) — follow-up cleanup, outside this batch.
2. **NOTE:** PR body “Tests” bullet stale counts (250/151 vs final evidence 252/154).
3. **NOTE:** earlier NOTEs remain as recorded (brief base-SHA interpretation; executed Provider is
   unmerged PR #59 build while artifact closure is released Provider 3.0.0; analysis docs pinned to the
   `e7806ecd` snapshot; `skillc2 verify` takes `--artifact` not `--out`; prior review did not cover
   GitHub-side facts).
4. **UNVERIFIED-A1:** Windows module-test conclusion on the new head was still in progress at addendum
   time (expected success; re-read CI once settled).

---

# Final addendum — review-fix head `eaf1d5919c0f238732e9937c3cb5a23d32a1cd9b`

Quick delta-only confirmation (no re-review). Base for this delta: `ad704d36` (executed/evidence head),
final PR head `eaf1d591` (`git diff ad704d36..eaf1d591 -- src scripts` **empty**); delta
`ad704d36..eaf1d591` = **1 commit / 83 files** (81 evidence files + `docs/sr-010-m2-host-create-ingress.md`
+ `docs/sr-010-stage-m-provenance-20261209.md`), no `src/`, `tests/test_*`, `docs/规范/**`, `docs/SR/**`,
`Agent.md`, `pyproject.toml`, `uv.lock` or `.github/**`; the preceding `ad704d36` is the review-fix
commit (“repair the review-found doc corruption and residual P2 items”), which restores both Stage-M
docs from the clean `11c81fb0` blobs and re-applies only the intended head edits — both docs are now
valid UTF-8 with **0 U+FFFD** (41,869 B and 15,107 B), the stray
`provenance/host/problems.txt` is gone (N-2 fixed; only the meaningful `provenance/problems.txt`
remains), and the R-06 usage placeholders now read `<canonical-LF checkout …>` /
`<stage-m build evidence dir>` / `<two independent rebuild summary.json>` server-side. The regenerated
evidence (`eaf1d591`, run at `ad704d36`) is internally consistent: 154 files / 2,225,604 B, 149
`SHA256SUMS` entries, `provenance.json` `complete=true`, `host.head=ad704d36…`, `trackedDirty=0`,
`runtimeView={trackedDirty:349, eolOnly:true, patchBytes:19,314,409, patchSha256:320a56f5…}`,
`status=PROVENANCE_COMPLETE`, and verification PASS at 55 finalizer / 251 provenance / 153 index checks
with 0 failures (the −1 vs. the previous run is exactly the removed `host/problems.txt`); no PR-head
substitution (`eaf1d591` absent from evidence, `ad704d36` recorded in 10 files), semantics unchanged
(`PASS / BLOCKED / BLOCKED / PARTIAL / PASS`), external pins unchanged (ca-skills `41c19872`, Compiler
`15935d34`/tag `8108593e`, Provider PR #59 `6ac96456`, Plugin `c821f4e0`, Mock-AMF `fb8aa523`, Owner
`989e064c`/build `5837a9a0…`), artifact tree digests unchanged
(`8111befd…`/`92358eb3…`/`667081b1…`) and the repo `ARTIFACT-PROVENANCE.json` still byte-equal to the
archived copy. PR #221 remains **OPEN / Draft** (`mergeable=MERGEABLE`, not merged), `git tag
--points-at HEAD` empty, no ca-agent-next releases, issues #222/#223/#224/#225/#197 still OPEN; CI on
`eaf1d591` shows **`Python Toolchain Policy` = success** (plus success on lock-consistency, review
context and SR-003 provenance; both `Module tests` runs were still `in_progress` at query time —
superseded-run transients, not failures). PR body is updated to the final heads/numbers (154 files,
55/251/153, `tracked_dirty=349`, 19.3 MB) and now records both independent-review verdicts
(`APPROVE_FOR_READY` and `INTEGRATION_APPROVE`). **Final verdict: `INTEGRATION_APPROVE`** (integration
scope only — not a GitHub approval; no merge/Ready/release/tag authorized). **Remaining P0/P1: none.**
Remaining items are NOTEs only: the pre-existing `tests/fixtures/compiler2/*` `.gitattributes` LF-pin
note (outside this delta; blob-level fidelity verified), and the transient CI in-progress module-test
conclusions to re-read once settled. No new cross-repository contradiction was found.
