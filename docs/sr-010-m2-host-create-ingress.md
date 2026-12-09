# SR-010 / issue #94: M2 Host create-ingress evidence (lab-free)

**Status: Phase-1 lab-free evidence GREEN; Phase-2 gap closure (declarative
Event閳壌kill context projection, response Content-ID) GREEN. This is NOT a real
Owner/5GC E2E.**

This note records the first end-to-end drive of a PDU Session Create through the
merged **OpenAMSM Event Plugin -> Host PluginManager -> AgentHost -> Resolver ->
ProcedureRunner** path. The Provider/Owner and the Skill used for execution are
**clearly-labelled deterministic test doubles/fixtures**; the plugin binary, the
plugin manifest/schemas and every Host component under test are the real merged
implementations.

Because this slice uses a fake Provider/Owner, its evidence layer is
**Mock/Test-Double E2E**, not Owner E2E. A real-lab result is NOT claimed.

Phase 2 closes the two remaining in-repo Host-ingress items recorded by the
Phase-1 report: (A) the declarative Event payload 閳?Skill context projection,
proved with the real `establish-pdu-session-mas` `/2` artifact (the resolver now
binds it), and (B) `Content-ID` on response artifacts, proved end-to-end against
the real plugin's multipart `201` response. The official CheckedExpr/CEL
runtime, a real Model port, a real predicate evaluator, a real Provider transport
and a real Owner receipt remain outside this slice.

## What is real vs what is faked

| Piece | Status |
| --- | --- |
| `ca-openamsm-plugin` binary, `plugin.yaml`, `schemas/` | **real**, built from `ca-openamsm-plugin@c821f4e027a1ac0dff599367e0b694a577d8f25b` with `go build -trimpath` |
| SBI h2c listener + Nsmf PostSmContexts multipart ingress | **real plugin process**, real request over HTTP/2 prior knowledge |
| `PluginManager` (manifest validation, inbound artifact import, IPC, outbound staging, delivery) | **real** |
| Host `ArtifactStore`, `AgentHost`, `SkillResolver`, `ProcedureRunner`, `ActionBoundary`, `MutationGateway`, `InvocationJournal` (in-memory), `ProviderOwnerEvidenceSource` | **real merged implementations** |
| Provider v1 Runtime Bindings sidecar (`runtime-bindings.yaml`, sidecar160) | **real**; verified, and the real `MutationGateway` projects the typed `hostInvocation` |
| Provider tools dispatch transport | **TEST DOUBLE** (`FakeProviderToolsDriver`; no Provider process, no PFCP) |
| Deployment `RunPolicy` (`FakeProviderRunPolicy`) | **TEST DOUBLE**: fabricates the `201` response body, `Location` header, `n1.response` bytes, the Owner scope (`supi`/`psi`/`sessionRef`) and the Run context the real Host/Runner consume; the SBI and delivery checks therefore prove the real plumbing, not real Owner business data |
| Owner mutation receipt / commit proof | **TEST DOUBLE** (`FakeTypedProviderResponses` fabricates a COMMITTED receipt + proof for the journaled invocation) |
| Predicate evaluator | **TEST DOUBLE** (`ScriptedPredicates`, always PASS) |
| Model/selection port + When evaluator | **TEST DOUBLE** (`DeterministicSelectionModel`, labelled `TEST_DOUBLE_WHEN_RUNTIME` in the real-artifact probe) |
| Executed Skill package | **TEST FIXTURE** (`fixture-establish-pdu-session`): compiler-/2-shaped, plugin-wrapper request schema, two nodes: one MUTATION operation + one READ observation |
| Event payload 閳?Skill context projection | **real Host feature**; the declaration is harness deployment data (plugin id + event type) because the frozen plugin manifest cannot carry it |
| Response `Content-ID` | **real Host/PluginManager/plugin path**: `ResponseArtifact.contentId` 閳?outbound descriptor `contentId` 閳?plugin `Content-ID` header + `n1SmMsg.contentId` reference (the body itself is the RunPolicy double's) |
| Real `establish-pdu-session-mas` artifact (projection probe only) | **admitted in an isolated probe only**, and **partially executed** there: two nodes dispatched, then stopped at `RUNNER_MUTATION_UNKNOWN` on the fake Owner receipt. Admission uses a fixture-permissive manifest schema and installed packages synthesized from the artifact's own `dependencyClosure`; it is **not** the official admission path (see below) |
| Synthetic admission inputs of that probe | `manifestSchemaSource`: **fixture-permissive** (a 7-required-key, `additionalProperties: true` stand-in; the official Compiler/2 manifest schema is not applied); `installedPackagesSource`: **synthesized from the artifact's own `dependencyClosure`** (so the "dependency identity matches an installed package" check is self-consistent by construction); `packaging`: **synthetic `SKILL.md`** (the compiled artifact has no source package) |

## Reproduce

```powershell
# Wrapper extracts the plugin commit with `git archive` (plugin checkout is not
# modified), builds the binary, then runs the harness.
scripts/e2e/m2_host_create_ingress.ps1 `
  -PluginRepo ../ca-openamsm-plugin `
  -ProviderBindings ../_wt-provider59/artifacts/issue58/sidecar160/runtime-bindings.yaml `
  -RealArtifact ../.agent-tmp/skill-validation/artifacts/establish-pdu-session-mas/artifact `
  -OutDir .agent-tmp/m2-host-create-ingress
```

Direct invocation:

```bash
uv run --no-sync --locked --with h2 python scripts/e2e/m2_host_create_ingress.py \
  --plugin-source <clean ca-openamsm-plugin@c821f4e0 tree> \
  --provider-bindings <runtime-bindings.yaml> \
  --real-artifact <establish artifact dir> \
  --out <evidence dir>
```

The harness exits 0 only when every acceptance check passes. It writes
`trace.json` (full machine-readable evidence) and `summary.md`.

## Phase-1 result (canonical run)

- Plugin commit: `c821f4e027a1ac0dff599367e0b694a577d8f25b` (`git archive`; LF blobs)
- Binary: `sha256:1b162c8f745f14e695252bc36d6e72bdeccc0cf6788f9b68fe011f280b426e78`
  (built twice via the wrapper in independent temp dirs: byte-identical)
  - `go1.26.6 windows/amd64`, `-trimpath=true`, deps `ca-client-tools v1.3.0`,
    `golang.org/x/net v0.62.0`
- `plugin.yaml` sha256: `c2563b56ac8b385547782ae37d6a55f8d7e7c480983415e57fd459235378398e`
- Phase-1 canonical run (recorded at PR #220): 50 acceptance checks, 0 failed.
  That number is superseded by the unconditional Content-ID checks below.
- Current head, base harness **without** `--real-artifact`: **54 acceptance
  checks, 0 failed** = the 50 Phase-1 checks + 1 deployment-policy response
  `contentId` check + 3 real-plugin multipart `Content-ID`/JSON-reference checks
  (all four are unconditional).
- Current head **with** `--real-artifact` (probe): **64 acceptance checks, 0
  failed** = 54 base + the 10 probe-gated real establish `/2` projection checks.

Stage-by-stage:

1. Real plugin process reaches `READY`; extensions `event.ingress` +
   `event.delivery`; SBI listener bound on `127.0.0.1:<free port>` (h2c,
   prior knowledge).
2. Mock-AMF-shaped Nsmf `PostSmContexts` multipart (JSON `SmContextCreateData`
   + N1 `0xC1`) is POSTed to `/sm-contexts` with `X-CA-Request-Id`. N1 bytes
   provenance: `ca-client-tools v1.3.0 nas5gsm.EncodeEstablishmentRequest(
   PduSessionID=6, PTI=1, IPv4, SSCMode=1)`, the same codec call the Mock AMF
   makes (`ca-5gc-sim@f6a80b46 internal/mockamf/runner.go::buildN1`).
3. Plugin normalizes to `nsmf.create-sm-context` (`{operationId: PostSmContexts,
   request: ...}`), stages the N1 binary part, publishes `ingress.event`.
4. Real `PluginManager` validates the payload against the real manifest
   `requestSchema`, verifies the staged N1 part, imports it into the one Host
   `ArtifactStore` (`n1.request`, 7 bytes, exact round trip) and calls
   `AgentHost.handle_event`.
5. Real `SkillResolver` binds exactly one Run on an activated, assured Catalog
   generation (correlation = external request id). The executed Skill is the
   labelled fixture, whose request schema is intentionally the plugin wrapper;
   the *real* establish `/2` artifact is proven in the separate projection probe
   below (no projection is attached to the fixture run).
6. Real `ProcedureRunner` + `MutationGateway`:
   - `create_context` operation dispatches `SC.CREATE_SM_CONTEXT`
     (`mas.sc.context.create`, MUTATION) with original invocation `host-orig-1`;
   - the gateway journals PREPARED -> ATTEMPTED **before** the boundary call;
   - the real `ActionBoundary` + `PluginManager` forwards the Provider-v1
     `hostInvocation` projected from the real sidecar: `deploymentId`,
     `ownerInstanceId`, `originalInvocationId`, `sessionRef`, `supi`, `psi`;
   - the fake typed Provider evidence port returns a COMMITTED receipt + commit
     proof for `host-orig-1`, so the real coordinator classifies COMMITTED;
   - `observe_context` observation dispatches the bound READ callable.
7. Response obligation fed by the deployment-policy test double: status `201`,
   `Location` header, fabricated body, one `n1.response` artifact (7
   test-double NAS bytes) carrying `contentId = "5gnas-sm"`. `PluginManager`
   stages the bytes in the Host-owned outbound root, sends relative descriptors
   in `delivery.dispatch` (including `contentId`), and deletes them after the
   terminal.
8. Plugin returns the live SBI response: `201` + `multipart/related` JSON data
   part equal to the deployment-policy body + one `application/vnd.3gpp.5gnas`
   binary part whose bytes equal the staged `n1.response` artifact exactly,
   **with `Content-ID: <5gnas-sm>` on that part and the JSON part's
   `n1SmMsg.contentId` referencing the same token**. `delivery.result` is
   `delivered` / 201.

IPC frames observed: `host.initialize` -> `plugin.ready` -> `ingress.event` ->
`ingress.ack` (accepted, host called) -> `delivery.dispatch` ->
`delivery.result` -> `host.shutdown`/`plugin.stopped`.

## Phase-2 gap closure

### A. Declarative Event payload 閳?Skill context projection

The phase-1 gap was: the plugin Event payload is the SBI wrapper
`{operationId, request}`, while the real `establish-pdu-session-mas` Skill owns a
business request schema `{supi, pduSessionId, dnn, sNssai}`. Request-schema
qualification therefore rejected the only candidate and the Resolver returned
`RESOLVER_NO_SEMANTIC_CANDIDATE`.

The Host now applies a **business-agnostic, declarative projection** before
request-schema qualification, `when` evaluation and Resolver selection:

```yaml
# extensible form: per Event type in plugin.yaml (closed schema; unknown keys fail)
events:
  - type: nsmf.create-sm-context
    requestSchema: schemas/create-sm-context.request.schema.json
    contextProjection:
      fields:                       # target Skill context field -> JSON Pointer
        supi: /request/supi
        pduSessionId: /request/pduSessionId
        dnn: /request/dnn
        sNssai: /request/sNssai
      constants:                    # optional literal JSON scalars
        requestType: INITIAL_REQUEST
```

- **Home.** The declaration is data and lives in the plugin manifest
  (`extensions.event.ingress.events[].contextProjection`). The frozen
  `ca-openamsm-plugin` package used here has no such manifest field and its repo
  is read-only for this task, so this run attaches the same declaration as
  **Host deployment configuration keyed by plugin id + event type**
  (`contextProjections.<plugin id>.<event type>`). The harness trace records
  `projectionDeclaration.home` / `.reason` explicitly. Both homes use the same
  closed parser; a projection declared in both places is refused as ambiguous.
- **Validation.** Closed key set (`fields` required non-empty, `constants`
  optional); target names are plain field names and must not collide with
  Host-owned Event/envelope fields; sources are RFC 6901 JSON Pointers
  (`/request/supi`, array indexes supported, no empty segments, no unknown `~`
  escapes, no control characters, no leading-zero array indexes and no `-` append
  marker 閳?both fail at manifest load); constants are JSON scalar literals only;
  manifest violations fail `load_manifest` as `MANIFEST_FIELD_INVALID`.
- **Fail closed.** Every declared source must resolve. A missing source stops
  the ingress with `AGENT_HOST_CONTEXT_PROJECTION_INVALID` before the Resolver
  sees anything (no Run, no dispatch). The projection is applied only to new
  Events; a continuation resumes the already-bound Run and is not re-qualified.
- **Identity is not weakened.** The Host puts a digest of the pre-projection
  payload into Host-owned business metadata, so two different raw plugin payloads
  that project to the same Skill context are still an
  `RESOLVER_EVENT_IDENTITY_CONFLICT`.
- **Real artifact proof (isolated probe, same canonical run).** The probe is a
  diagnostic, **not** the official admission path: it records
  `admission.manifestSchemaSource = fixture-permissive (official Compiler/2
  manifest schema not applied)`, `admission.installedPackagesSource =
  synthesized from dependencyClosure (self-consistent by construction)` and
  `admission.packaging = synthetic SKILL.md`. The probe replays the **live
  Event the real plugin published** (event `evt2-bcc3dffb`, external request id
  `m2-create-req-1`; only its Host-owned inbound `artifactRef`s are dropped
  because the phase-1 `ArtifactStore` lifetime ended). Results in `trace.json`:
  - `skillRequestSchemaQualification.withoutProjection`: `rejected`;
  - `skillRequestSchemaQualification.withProjection`: `passed`, projected
    context `{supi, pduSessionId, dnn, sNssai}`;
  - `productConfigurationWithoutProjection`: `AGENT_HOST_RESOLVER_REJECTED` /
    `RESOLVER_NO_SEMANTIC_CANDIDATE` (the phase-1 gap reproduced);
  - `withProjectionWhenTestDoubleRuntime`: Resolver
    `RESOLVER_SKILL_BOUND`, `status = bound`,
    `skillId = establish-pdu-session-mas`; the policy recorded the projected
    Skill context and the Run **partially executed in the isolated probe**: two
    nodes were dispatched (`ca-client-tools.codec.nas.5gsm.decode`,
    `SC.VALIDATE_SUBSCRIPTION`) before it stopped at
    `RUNNER_MUTATION_UNKNOWN` on the fake Owner receipt (the receipt is not
    keyed by the real Callable) 閳?expected for the double, not a product result.
  - The `when` port in this proof is the labelled
    `TEST_DOUBLE_WHEN_RUNTIME` (no CEL executed). No official
    CheckedExpr/CEL runtime is installed in this repo, so the real compiled
    `when` program still cannot be evaluated. This is recorded as the remaining
    blocker, separated from the projection result.

### B. Response artifact Content-ID

`ResponseArtifact` now has an optional `contentId`. The Host validates it as an
RFC-2045-ish token (non-empty, no whitespace/CR/LF/`<>`, bounded length) and
requires it to be unique per delivery (`AGENT_HOST_RESPONSE_ARTIFACT_CONTENT_ID_INVALID`
/ `..._DUPLICATE` fail closed). `PluginManagerDeliveryTransport` forwards it as
`DeliveryArtifact.content_id`; `PluginManager` re-validates it, writes it in the
outbound delivery descriptor (the outbound key set mirrors the inbound one and
adds no new key) and the real plugin emits the multipart `Content-ID` header
unchanged. In this run the deployment-policy (test double) response body also
references the same token from `n1SmMsg.contentId`; the SBI response schema is an
open object, which is where the schema allows that reference. The Host does not
correlate that JSON reference with the artifact `Content-ID` (see known
limitations), so this is a plumbing check, not an Owner-projection check.

## Findings / gaps

1. **~~Outbound artifact Content-ID~~ (CLOSED in Phase 2).** `ResponseArtifact`
   carries an optional `contentId`; the Manager forwards it in the outbound
   descriptor and the real plugin emits `Content-ID: <5gnas-sm>` on the
   multipart N1 part, referenced from the JSON part.
2. **A published Provider binding is required for any MUTATION dispatch.**
   With `RunPlan.bindings=None`, the real `ActionBoundary` refuses a MUTATION
   (`OWNER_INVOCATION_BINDING_MISSING`) because it requires the projected typed
   `hostInvocation`. The harness therefore passes the real Provider v1 sidecar;
   this is a deployment-wiring requirement discovered by the slice, not a bug.
3. **~~Real establish artifact is not resolvable from the plugin Event payload~~
   (CLOSED in Phase 2 for the resolver gap).** With the declarative projection
   the real Event passes the Skill-owned request-schema qualification and the
   Resolver binds `establish-pdu-session-mas`. Still open in that probe:
   - the artifact declares a compiled `when` program and **no official
     CheckedExpr/CEL runtime is installed**; the probe uses the clearly-labelled
     `TEST_DOUBLE_WHEN_RUNTIME` port, so the real `when` program is not
     evaluated;
   - the probe's execution is only **partial**: two nodes are dispatched
     (`ca-client-tools.codec.nas.5gsm.decode`, `SC.VALIDATE_SUBSCRIPTION`) and
     it then stops at `RUNNER_MUTATION_UNKNOWN` because the fake Owner receipt
     is not keyed by the real Callable 閳?expected for the double, not a product
     result;
   - admission is **not** the official path: the manifest was validated against
     a fixture-permissive schema (`additionalProperties: true`, seven required
     keys), not the official Compiler/2 manifest schema, and the installed
     package catalog was synthesized from the artifact's own
     `dependencyClosure`, so the dependency-identity check is self-consistent by
     construction. A `SKILL.md` was synthesized for packaging. These synthetic
     inputs are recorded in `admission.*` and must not be read as official
     admission evidence.
4. **~~Missing Host context-binding projection~~ (CLOSED in Phase 2).** The
   projection now lives in manifest/deployment data and `AgentHost` applies it
   before schema/`when`/Resolver.
5. **What remains for a fully real Host-driven Create** (beyond this harness):
   the official CheckedExpr/CEL runtime for artifact `when`; a real Model
   selection port and a real compiled predicate evaluator; a real Provider
   client transport + authoritative Owner receipt/commit proof (replacing both
   test doubles); and a real N1/N2 round trip (Create -> UpdateSMContext
   continuation -> UpdateSMContext) with the Owner's
   `SSM.SIGNAL_UE_AN`/N1N2 transfer and the plugin's
   `nsmf.update-sm-context.continuation` re-entry into the same Run.

## Tests

- `uv run --no-sync --locked python -m unittest tests.test_m2_host_create_ingress`:
  7 tests pass (multipart wire shapes incl. decoded `Content-ID`, the harness
  projection declaration, fake Owner evidence, fixture admission).
  The full-subprocess E2E is the harness itself (not a unittest), because it
  needs a built Go plugin binary and external Provider bindings.
- `tests/test_host_ingress.py`: 76 tests pass (55 pre-existing + 21 new:
  projection declared/validated/applied/missing-source/malformed/collision/
  identity-conflict, Content-ID valid/invalid/duplicate/descriptor propagation,
  duplicate/conflict byte re-verification and staging cleanup, Host-rejected
  retry reprocessing, RFC 6901 array-index/append-marker rejection).
- Full repo suite: see the commit/PR message; the only failures are the
  pre-existing Windows environment errors (symlink privilege, `TEMP`-path Go
  build), not product failures.

## Independent-review hardening (P2 items closed in the #220 ingress layer)

The independent review of PR #221 recorded P2 items against the #220 ingress
layer. The highest-risk ones are now closed in `feat/sr-010-plugin-event-run-
composition` (the branch this PR stacks on), with the same evidence gates re-run
on the rebased #221 head:

- **Inbound `ArtifactStore` lifecycle (P2-5, `plugins/manager.py`).** Every
  ingress import publishes under a fresh invocation and that invocation is
  **sealed as soon as the Event has been handed to the Host** 閳?accepted,
  Host-rejected or unexpected-failure paths alike 閳?and the now-empty invocation
  state is reclaimed immediately (`seal_invocation` + `expire`), so N accepted
  Events cannot grow retained invocations until `store.close()`. A continuation
  does **not** need the original Event's N1 refs: the Host waiting-Run snapshot
  keeps only the Resolver-bound facts (the envelope carries no artifact bytes or
  refs) and the continuation Event carries its own verified refs, which are
  released the same way when its Run reaches its terminal. Tests: 25 accepted
  Events keep zero retained artifacts/invocations; a rejected Event still shows
  the real bytes inside the hand-off and releases them; a continuation keeps its
  own refs readable exactly during the hand-off and then releases on terminal.
- **Inbound verification TOCTOU / unbounded read (P2-6, `plugins/manager.py`).**
  `_verify_ingress_artifacts` no longer does `lstat` 閳?`resolve` 閳?`read_bytes`
  as separate path operations. It opens the staged file once with
  `O_RDONLY|O_NOFOLLOW` where the platform has it (and keeps the handle checks
  on platforms that do not), `fstat`s the opened handle for regular-file type
  and declared size, verifies containment on the opened handle's real path
  (`/proc/self/fd` or `/dev/fd`) or on the Windows fallback file identity, and
  reads at most `byteLength + 1` so a write racing the read fails closed. Error
  codes are unchanged. Tests: injected symlink swap at open time, `O_NOFOLLOW`
  final-component rejection (skipped where unavailable), file growth between
  the size check and the read.
- **Continuation waiting-state lifecycle (P2-4, `runtime/host_ingress.py`).** The
  waiting index is bounded (`_MAX_WAITING_RUNS`, fail closed with
  `AGENT_HOST_WAITING_RUNS_EXHAUSTED` on a new wait) and TTL-expired; an expired
  waiting entry also ends its Resolver Run, so a late continuation gets the
  stable `RESOLVER_CONTINUATION_RUN_ENDED` instead of waking a Run with unknown
  facts. Waiting entries are released on **every** terminal path, including a
  failure after the Resolver consumed the Wait (previously only success cleared
  them). The accepted-continuation receipt cache is a bounded LRU plus a bounded
  evicted-key window: a replay that can no longer be rebuilt exactly fails
  closed with `AGENT_HOST_CONTINUATION_RECEIPT_EXPIRED` rather than being
  mistaken for a message conflict/ended Run. Tests: wait cap, TTL expiry,
  post-resolver-failure cleanup, eviction replay.
- **Response header CR/LF/NUL validation (P2-12, `runtime/host_ingress.py`).**
  A response header value containing CR, LF or NUL is rejected with
  `AGENT_HOST_RESPONSE_INVALID` before any delivery obligation is recorded, so a
  hostile/defective deployment policy cannot smuggle an extra header line
  through the Plugin. Test covers CRLF injection, bare CR, bare LF and NUL.

## Real-lab create run (2026-12-09): 10/13 mutations COMMITTED, stopped at `signal_access`

Evidence: `artifacts/acceptance/20261209-sr010-create-real-lab/` (README, `host-create-run.json`,
receipts, PFCP capture, MAS/SMF/AMF windows, pins, `SHA256SUMS`).

The real Host runtime (`ActionBoundary 閳?MutationGateway 閳?InvocationJournal 閳?ProviderOwnerEvidenceSource`) drove the real Compiler `/2` establish Procedure against the real
`ca-client-tools` Provider process and the real OpenAMSM 2.8.0 lab. Ten MUTATION nodes produced
real Owner receipts (`phase=TERMINAL`, `state=COMMITTED`, `owner.buildIdentity=sha256:5837a9a0閳ヮ泦,
`transaction.correlationId` equal to the journal correlation):

| # | node | Owner callable | receipt |
| --- | --- | --- | --- |
| 1 | `validate_subscription` | `SC.VALIDATE_SUBSCRIPTION` | COMMITTED `e65ab7ee閳ヮ泦 |
| 2 | `secondary_auth` | `SAA.SECONDARY_AUTH` | COMMITTED `55f5aa86閳ヮ泦 |
| 3 | `create_context` | `SC.CREATE_SM_CONTEXT` | COMMITTED `bc833a61閳ヮ泦 |
| 4 | `register_uecm` | `SC.REGISTER_UECM` | COMMITTED `f9ee6e9e閳ヮ泦 |
| 5 | `create_policy` | `PA.CREATE_SM_POLICY` | COMMITTED `1c8c69b7閳ヮ泦 |
| 6 | `decide_anchor` | `UPS.DECIDE_ANCHOR` | COMMITTED `26aea1b8閳ヮ泦 |
| 7 | `allocate_address` | `IAM.ALLOCATE_ADDRESS` | COMMITTED `e36b1c5b閳ヮ泦 |
| 8 | `update_policy` | `PA.UPDATE_SM_POLICY` | COMMITTED `ea959bfb閳ヮ泦 |
| 9 | `create_charging` | `CA.CREATE_CHARGING` | COMMITTED `7ec35d13閳ヮ泦 |
| 10 | `create_user_plane` | `UPN.CREATE_UP_SESSION` | COMMITTED `c2644eda閳ヮ泦 |
| 11 | `signal_access` | `SSM.SIGNAL_UE_AN` | **PREPARED / UNKNOWN**, never terminalised |

### Exact stop diagnosis

* Host journal `cl-final-orig-11` (`mas.ssm.ue.an.signal`) is at phase `attempted`.
* Provider invoke returned `{"code":"TIMEOUT","httpStatus":0,"outputs":{}}`; the SMF log at the
  same second shows `RST_STREAM received: stream_id=21` 閳?the Provider cancelled at its 30 s
  hard deadline.
* The Owner durable store nevertheless holds a real receipt for that exact invocation with
  `phase=PREPARED`, `state=UNKNOWN`, `commit=null` 閳?the Owner **parked** the frame awaiting the
  N1N2 `UpdateSMContext` continuation (lab source `src/smf/sbi-path.c` `namf_peer` N1N2 branch +
  `mas/common/mas-orchestration-sbi.c` `arm_waiter`/`try_complete`).
* The Host has no MUTATION wait/continuation model: `runtime/procedure.py::_run_mutation_stage`
  makes any non-COMMITTED outcome terminal, and `runtime/host_ingress.py` only arms waits for
  declared `*.continuation` **Event** types (`nsmf.update-sm-context.continuation` resumes an
  update Run, not the create Run; `waiting_run_ids` stays empty). The create Run therefore cannot
  be resumed by the `UpdateSMContext` that would complete the Owner's parked frame.

### Remaining product gaps for a fully real Host-driven Create

1. **Host-owned READ material.** `host_ingress._execute` and
   `demo_composition.assemble_demo_path_from_run` have no observation-material /
   `artifact_inputs` parameter, so `decode_n1` (which needs the Host-private `n1_sm`) cannot be
   executed against a real Provider. This run therefore started at the first MUTATION node; the
   real plugin ingress + real Mock-AMF `PostSmContexts` leg was **not** exercised and no N1
   sha256 is claimed. The unified-Codec `0xC1` bytes were not used rather than faked.
2. **MUTATION wait/continuation model.** A create Run must be able to park at a MUTATION whose
   Owner frame awaits an external SBI continuation and be resumed by that continuation in the
   same Run (with the Owner's parked receipt then terminalising to COMMITTED). Today the Runner
   has no such state and the ingress only resumes declared continuation Events.

Until both exist, `SSM.SIGNAL_UE_AN` cannot complete and `activate_forwarding` / `emit_events`
are unreachable, so no PFCP N4 Session Establishment (50/51) or `/pdu-info` change is produced by
this path. That is why this run claims real Owner receipts for 10 mutations and **not** a
lifecycle PASS.

## M2 gap closure: Host observation material + MUTATION wait/continuation

The 2026-12-09 real-lab create run (above) proved two Host product blockers. Both
are now implemented generically on `feat/sr-010-create-ingress-e2e`; **no real
Create run is claimed for this closure** 閳?the evidence is unit/integration tests
only.

### Gap 1 閳?Host-owned READ material reaches an observation dispatch

The ingress Event already carries only Host-owned opaque `artifactRef` values; the
Plugin's `n1.request`/`n2.request` bytes are imported into the one
`ArtifactStore` by the real `PluginManager`. The Host now resolves a READ stage's
private material from those refs and threads it through the normal dispatch path.

Interfaces (business-agnostic; all optional with a "none" default):

| layer | interface |
| --- | --- |
| artifact value | `artifacts.ArtifactInput(slot, media_type, data, source_artifact_ref=None)` 閳?bytes only, never a path |
| deployment declaration | `ObservationMaterialBinding(source_slot, slot, media_type, required=True)`; `AgentHost(observation_materials={capability_id: (binding, ...)})`, closed-validated by `validate_observation_material_bindings` (`runtime/observation_materials.py`) |
| port | `ObservationMaterialSource.materials_for(capability_id, run_id, skill_id, node_id, stage, catalog_generation, correlation_id)`; `NoObservationMaterials` is the default |
| Host implementation | `HostObservationMaterials(store, artifact_refs, bindings)` reads the bytes **only** through the one `ArtifactStore` (`store.binding` + `store.read_input` on the verified inbound binding's own invocation/slot) and never from a Plugin/staging path |
| Runner | `ProcedureRunner(observation_materials=...)` asks the port once per observation stage and puts the material on `ActionRequest.artifact_inputs`; `assemble_demo_path[_from_run](observation_materials=...)` passes it through |
| boundary | `ActionBoundary.dispatch` rejects material on a non-READ request/effect and forwards it only for a READ; a driver without `supports_artifact_inputs` is refused before IPC |
| Provider | `PluginManager.invoke_tool(artifact_inputs=...)` 閳?`StdioProviderV2Driver._prepare_arguments` publishes the bytes into **that invocation's** declared private input slot and injects only `{"artifactRef": ...}` at the binding pointer (`/n1_sm` for `n1Message`) |

Stable fail-closed codes:

* `AGENT_HOST_OBSERVATION_MATERIAL_UNAVAILABLE` 閳?declarations exist but the one
  Host `ArtifactStore` is missing (constructing the Host refuses this).
* `OBSERVATION_MATERIAL_MISSING` / `OBSERVATION_MATERIAL_INVALID` 閳?the source
  cannot resolve a **required** declared material (missing ingress slot, direction
  or media-type mismatch, unreadable/released ref). The Runner turns these into
  `RUNNER_OBSERVATION_MATERIAL_MISSING` / `RUNNER_OBSERVATION_MATERIAL_INVALID`
  **before any dispatch** (dispatch count 0).
* `ACTION_OBSERVATION_MATERIAL_UNSUPPORTED` (boundary) /
  `BACKEND_OPERATION_UNSUPPORTED` (Manager) / `ARTIFACT_REFERENCE_INVALID`
  (Provider driver) 閳?the deployed binding/driver cannot take the material. All
  are pre-dispatch refusals; the bytes are never fabricated from an argument.

### Gap 2 閳?MUTATION wait/continuation in the same Run

A MUTATION whose Owner frame is **parked** is no longer terminalised as
`RUNNER_MUTATION_UNKNOWN`. The Run moves to WAITING at that mutation, and the
external SBI continuation resumes **that same Run**.

Parked detection is contract-driven (no Capability check):

* the Owner evidence for the journaled invocation is a **non-TERMINAL receipt**
  (`phase != "TERMINAL"`, e.g. the real `PREPARED / UNKNOWN` receipt) 閳?the
  `OwnerOutcomeCoordinator` returns `OwnerOutcomeStatus.PARKED` /
  `OWNER_OUTCOME_PARKED`; a *TERMINAL* `UNKNOWN` receipt stays the hard UNKNOWN;
* or the Provider's own observation explicitly reports `PENDING`/`PARKED`
  (`_provider_reports_parked`). A positive IPC observation with no evidence is
  still UNKNOWN, and a pre-dispatch rejection/`NOT_COMMITTED` is still a hard
  rejection.

Interfaces / state:

| layer | interface |
| --- | --- |
| Owner outcome | `OwnerOutcomeStatus.PARKED`; `MutationGatewayCode.PARKED` / `MUTATION_GATEWAY_CODES`; `MutationResult.parked` |
| gateway | evidence is now consulted even when the invoke returned no positive observation (a timed-out Provider call may still have parked an Owner frame); a terminal receipt on that path is authoritative recovery |
| Runner | `ParkedMutation(node_id, stage, capability_id, original_invocation_id, code, detail)`; `RunnerCursor.parked`; `RunnerStatus.WAITING` + `RUNNER_MUTATION_PARKED`; re-entering a parked cursor is idempotent and never re-dispatches; `ProcedureRunner.resume_parked(cursor, owner_outcome_status=...)` terminalises with the re-read outcome (`COMMITTED` 閳?normal advance; `NOT_COMMITTED` 閳?rejected; still not terminal 閳?`RUNNER_MUTATION_PARKED_UNRESOLVED`) |
| Host | `AgentHost(mutation_continuation_event_types={base_event_type: continuation_event_type})` (data, validated closed against the manifest); the base Run is bound with a Host-owned wait position, executes normally and parks; `_handle_continuation` detects the parked waiting entry and calls `_resume_parked_run`, which re-reads the Owner outcome, resumes the stored cursor and completes the Resolver Run without a second dispatch/journal entry |

Stable fail-closed codes:

* `AGENT_HOST_MUTATION_WAIT_EVIDENCE_MISSING` / `..._EVIDENCE_INVALID` 閳?the
  continuation arrived but the parked invocation's Owner outcome cannot be
  re-read/evaluated (nothing re-dispatched).
* `AGENT_HOST_MUTATION_WAIT_CONTINUATION_UNRESOLVED` 閳?the continuation arrived
  but the re-read outcome is still parked/not terminal.
* `AGENT_HOST_MUTATION_PARKED_TIMEOUT` 閳?the bounded wait TTL expired before any
  continuation; the timeout records this distinct fail-closed terminal and ends
  the Resolver Run, so a late continuation is isolated (`CONTINUATION_RUN_ENDED`).
  It is explicitly **not** an Owner failure claim.
* Waiting runs reuse the existing bounds (`_MAX_WAITING_RUNS`,
  `_WAITING_RUN_TTL_SECONDS`); a park that cannot be held fails closed with
  `AGENT_HOST_WAITING_RUNS_EXHAUSTED`.

Operational note: the Resolver consumes the Wait when it accepts the continuation,
so a continuation that arrives **before** the Owner has terminalised the parked
invocation fails closed with `AGENT_HOST_MUTATION_WAIT_CONTINUATION_UNRESOLVED` and
cannot be retried on the same Run. The external SBI completion that terminalises
the Owner frame must therefore be the continuation the Host receives.

Tests: `tests/test_host_ingress.py` (+14 Host-level cases: material reaching the
READ dispatch, missing/optional/malformed material, ATTEMPTED journal retained,
same-Run resume with COMMITTED receipt, no re-dispatch, idempotent replay,
still-parked/evidence-missing/not-committed failure codes, unknown-run
continuation, TTL timeout, waiting cap, closed link validation),
`tests/test_runtime_wait_and_materials.py` (19: Runner/gateway/coordinator/
`HostObservationMaterials`), `tests/test_provider_artifact_inputs.py` (10:
Manager forwarding + Driver slot publication/injection).

Gates on this head (2026-12-09):

* full suite `python -m unittest discover -s tests` with `PYTHONPATH=src;.` and
  `TMP/TEMP/GOTMPDIR/GOCACHE` redirected into the workspace:
  **1279 tests, 0 failures, 3 errors** 閳?all three are the known Windows
  environment errors (`test_importer.PathSafetyTests` symlink creation,
  `WinError 1314`: the account lacks the symlink privilege), not product
  failures;
* `scripts/e2e/m2_host_create_ingress.ps1` with the documented args:
  **64/64 acceptance checks, `passed=true`, exit 0**.

### How the real-lab harness (`scripts/e2e/m2_host_create_live.py`) would be wired now

The scratch driver's workarounds and what changes:

1. **Start-node slice 閳?removed.** The formal start (`admit_request` 閳?   `decode_n1`) can now run: the harness declares
   `observation_materials={"protocol.nas.5gsm.decode": (ObservationMaterialBinding(
   source_slot="n1.request", slot="n1Message",
   media_type="application/vnd.3gpp.5gnas"),)}` on the Host composition and
   deploys the Provider READ binding with the `n1Message`/`/n1_sm` input slot.
   The N1 bytes come from the real plugin ingress Event (the plugin stages
   `n1.request`; the Manager imports it; the Host reads it via the ArtifactStore).
   The harness must no longer start at `validate_subscription` nor fake the
   decoded N1.
2. **Per-mutation identity 閳?already product pass-through.** The released
   `assemble_demo_path_from_run(..., mutation_identity=...)` seam (committed at
   `d900becc`) replaces the run's local scratch change; the harness keeps passing
   its `ProviderCorrelationIdentity`.
3. **Parked SIGNAL wait 閳?wired, not sliced.** The harness declares
   `continuation_event_types=("nsmf.update-sm-context.continuation",)` and
   `mutation_continuation_event_types={"nsmf.create-sm-context":
   "nsmf.update-sm-context.continuation"}`, and the continuation Event must carry
   the create Event's correlation id so the Resolver resolves the same Run. The
   Owner-evidence port must be able to **re-query the Owner receipt for the parked
   original invocation** (the Provider `TIMEOUT` response itself carries no
   receipt), which the run's receipt snapshots already provide; the snapshot can
   then serve the PREPARED receipt at dispatch and the terminal receipt on resume.
   `SSM.SIGNAL_UE_AN` no longer ends the Run as `RUNNER_MUTATION_UNKNOWN`.
4. **Still deferred (unchanged by this closure):** compiled
   `inputs.*`/`<node>.operation.output.*` argument resolution remains a harness
   adapter (README gap 2); for the parked mutation its outputs are not available
   from a receipt, so an Owner output-evidence source would be needed; the
   official CEL runtime, real Model port, real predicate evaluator and the real
   Provider/Owner transport remain outside this slice; the real plugin +
   Mock-AMF ingress leg and the N1/N2 round trip are still NOT RUN. No real
   Create result is claimed.


## Known limitations / follow-ups

These items from the independent review of PR #221 remain **tracked, not fixed**
in this slice (no behaviour below is claimed as closed):

- **Content-ID JSON body reference is not Host-correlated.** The
  `n1SmMsg.contentId` in the `201` body is authored by the deployment
  `RunPolicy` double; the Host neither derives nor validates the reference
  against `ResponseArtifact.contentId` 閳?the check only string-compares the two.
- **A resumed Run sees only the continuation payload**, not the original Event
  payload (the waiting-Run snapshot carries Resolver facts, not payload).
- **`--expected-plugin-commit` is inert for the `git archive` wrapper**: it is
  neither checked against the extracted tree nor recorded as a digest. Record a
  tree digest (or verify the extracted `plugin.yaml`/binary provenance) instead.
- **Two probe checks are self-referential**: "the Resolver no longer reports
  `RESOLVER_NO_SEMANTIC_CANDIDATE`" and "the projected Skill context is the
  Skill business context" restate values the probe itself computed, so they add
  little independent signal.
- **Harness robustness:** `_free_port()` has a bind/close race and the
  post-thread `join(30)` is a fixed timeout.
- **Inbound descriptor `contentId` is accepted without validation and silently
  dropped** (only response artifacts carry `Content-ID` today), and the
  Content-ID token regex is duplicated between the Host and Manager.

## Phase 2 (real lab): NOT RUN

The real-lab variant was **not attempted** inside this time budget: the work was
limited to the two in-repo Host-ingress items. No real-lab result, Owner
response, or terminal is claimed. The expected stopping point from the task
brief (inside `s10 SSM.SIGNAL_UE_AN`, Owner parked, the N1N2 round trip needing
`UpdateSMContext` to return as a continuation into the same Run) remains an
**expectation**, not an observation.

## 2026-12-09 Stage-M remediation addendum (issues #222-#225)

The earlier sections of this document describe the create-ingress slice and its
labelled test doubles. They are **superseded for Stage-M verdict purposes** by
the lifecycle evidence runs:

- `artifacts/acceptance/20261209-sr010-lifecycle-full/` 閳?one real PDU session
  (`imsi-999700000000001`, PSI 6), real Provider, real `owner-mas-1.6.0`,
  Create -> QoS Modify -> Release, PFCP 50-55, final cleanup.
- `artifacts/acceptance/20261209-sr010-lifecycle-provenance/` 閳?the same
  lifecycle re-run with executable provenance (Issue #224): executed Host head
  `11c81fb05747834d9c5a081472be411867892a33`, worktree clean, Skill source
  `ca-skills@41c19872`, deterministic Compiler v3.0.0 `/2` artifacts, Provider /
  Plugin / Mock-AMF / Owner identities pinned, 55 finalizer checks + 252
  independent provenance checks + 154 index checks PASS.

Per-dimension status is reported separately and never derived from the business
PASS (`semantics-status.json`):

| dimension | status | issue | meaning |
|---|---|---|---|
| real business side effects | **PASS** | #197 | real Create/Modify/Release through real Provider + real Owner; 21 receipts TERMINAL/COMMITTED, N1/N2, PFCP 50-55, session cleanup |
| product CEL `when` / Predicate | **BLOCKED / NOT_RUN** | #222 | AC-013-03 not PASS, CA-SL 1.6.0 CEL profile declarative-only, frozen `/2` has no predicate program, Runtime `/2` wiring PLAN_ONLY; Host only exposes load-only ports |
| NAS Decode -> Owner data consumption | **BLOCKED** | #223 | Modify Owner QoS args still bind `inputs.qosTarget`; gate does not check the QoS flow operation code; Release PTI not proven equal to decoded header |
| Modify/Release plugin ingress | **PARTIAL / NOT_RUN** | #225 | Create uses the real `ca-openamsm-plugin` SBI ingress; Modify/Release still use the harness h2c UpdateSMContext facade. Owning ingress decision = existing EC04 plugin; real path externally blocked (G6) |
| Artifact / Host provenance | **PASS** | #224 | `provenance.json` COMPLETE, independently verified; PR head never used as the executed Host head |

Design/gap evidence: `docs/issue-222-product-cel-gap-20261209.md`,
`docs/issue-223-decode-owner-contract-decision-20261209.md`,
`docs/issue-225-update-sm-context-ingress-20261209.md`,
`docs/sr-010-stage-m-provenance-20261209.md`.

Boundary: the provenance run head is `11c81fb0`; the subsequent commit adds only
evidence/documentation (no `src/` or `scripts/` change), so the executed Host
code is identical to the PR head at review time (verifiable with
`git diff 11c81fb0..HEAD -- src scripts`). PR #221 stays OPEN / Draft; nothing is
merged, released or tagged.
