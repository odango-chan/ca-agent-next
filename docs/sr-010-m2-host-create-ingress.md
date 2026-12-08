# SR-010 / issue #94: M2 Host create-ingress evidence (lab-free)

**Status: Phase-1 lab-free evidence GREEN; Phase-2 gap closure (declarative
Event→Skill context projection, response Content-ID) GREEN. This is NOT a real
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
Phase-1 report: (A) the declarative Event payload → Skill context projection,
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
| Event payload → Skill context projection | **real Host feature**; the declaration is harness deployment data (plugin id + event type) because the frozen plugin manifest cannot carry it |
| Response `Content-ID` | **real Host/PluginManager/plugin path**: `ResponseArtifact.contentId` → outbound descriptor `contentId` → plugin `Content-ID` header + `n1SmMsg.contentId` reference (the body itself is the RunPolicy double's) |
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

### A. Declarative Event payload → Skill context projection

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
  marker — both fail at manifest load); constants are JSON scalar literals only;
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
    keyed by the real Callable) — expected for the double, not a product result.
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
     is not keyed by the real Callable — expected for the double, not a product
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
  **sealed as soon as the Event has been handed to the Host** — accepted,
  Host-rejected or unexpected-failure paths alike — and the now-empty invocation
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
  `_verify_ingress_artifacts` no longer does `lstat` → `resolve` → `read_bytes`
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

The real Host runtime (`ActionBoundary → MutationGateway → InvocationJournal →
ProviderOwnerEvidenceSource`) drove the real Compiler `/2` establish Procedure against the real
`ca-client-tools` Provider process and the real OpenAMSM 2.8.0 lab. Ten MUTATION nodes produced
real Owner receipts (`phase=TERMINAL`, `state=COMMITTED`, `owner.buildIdentity=sha256:5837a9a0…`,
`transaction.correlationId` equal to the journal correlation):

| # | node | Owner callable | receipt |
| --- | --- | --- | --- |
| 1 | `validate_subscription` | `SC.VALIDATE_SUBSCRIPTION` | COMMITTED `e65ab7ee…` |
| 2 | `secondary_auth` | `SAA.SECONDARY_AUTH` | COMMITTED `55f5aa86…` |
| 3 | `create_context` | `SC.CREATE_SM_CONTEXT` | COMMITTED `bc833a61…` |
| 4 | `register_uecm` | `SC.REGISTER_UECM` | COMMITTED `f9ee6e9e…` |
| 5 | `create_policy` | `PA.CREATE_SM_POLICY` | COMMITTED `1c8c69b7…` |
| 6 | `decide_anchor` | `UPS.DECIDE_ANCHOR` | COMMITTED `26aea1b8…` |
| 7 | `allocate_address` | `IAM.ALLOCATE_ADDRESS` | COMMITTED `e36b1c5b…` |
| 8 | `update_policy` | `PA.UPDATE_SM_POLICY` | COMMITTED `ea959bfb…` |
| 9 | `create_charging` | `CA.CREATE_CHARGING` | COMMITTED `7ec35d13…` |
| 10 | `create_user_plane` | `UPN.CREATE_UP_SESSION` | COMMITTED `c2644eda…` |
| 11 | `signal_access` | `SSM.SIGNAL_UE_AN` | **PREPARED / UNKNOWN**, never terminalised |

### Exact stop diagnosis

* Host journal `cl-final-orig-11` (`mas.ssm.ue.an.signal`) is at phase `attempted`.
* Provider invoke returned `{"code":"TIMEOUT","httpStatus":0,"outputs":{}}`; the SMF log at the
  same second shows `RST_STREAM received: stream_id=21` — the Provider cancelled at its 30 s
  hard deadline.
* The Owner durable store nevertheless holds a real receipt for that exact invocation with
  `phase=PREPARED`, `state=UNKNOWN`, `commit=null` — the Owner **parked** the frame awaiting the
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

## Known limitations / follow-ups

These items from the independent review of PR #221 remain **tracked, not fixed**
in this slice (no behaviour below is claimed as closed):

- **Content-ID JSON body reference is not Host-correlated.** The
  `n1SmMsg.contentId` in the `201` body is authored by the deployment
  `RunPolicy` double; the Host neither derives nor validates the reference
  against `ResponseArtifact.contentId` — the check only string-compares the two.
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
