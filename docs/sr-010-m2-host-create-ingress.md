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
| Owner mutation receipt / commit proof | **TEST DOUBLE** (`FakeTypedProviderResponses` fabricates a COMMITTED receipt + proof for the journaled invocation) |
| Predicate evaluator | **TEST DOUBLE** (`ScriptedPredicates`, always PASS) |
| Model/selection port + When evaluator | **TEST DOUBLE** (`DeterministicSelectionModel`, labelled `TEST_DOUBLE_WHEN_RUNTIME` in the real-artifact probe) |
| Executed Skill package | **TEST FIXTURE** (`fixture-establish-pdu-session`): compiler-/2-shaped, plugin-wrapper request schema, two nodes: one MUTATION operation + one READ observation |
| Event payload → Skill context projection | **real Host feature**; the declaration is harness deployment data (plugin id + event type) because the frozen plugin manifest cannot carry it |
| Response `Content-ID` | **real Host/PluginManager/plugin path**: `ResponseArtifact.contentId` → outbound descriptor `contentId` → plugin `Content-ID` header + `n1SmMsg.contentId` reference |
| Real `establish-pdu-session-mas` artifact | **admitted and resolved** in the projection probe; not executed (see below) |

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
- Phase-1: 50 acceptance checks, 0 failed.
- Phase-2 (same plugin/binary/manifest, `--real-artifact` probe included): **64
  acceptance checks, 0 failed.** The 50 fixture-path checks are unchanged; the
  new checks are 1 Host response `Content-ID` propagation check, 3 real-plugin
  multipart `Content-ID`/JSON-reference checks and 10 real establish `/2`
  projection checks.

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
7. Real response obligation: status `201`, `Location` header, Host body, one
   `n1.response` artifact (7 test-double NAS bytes) carrying
   `contentId = "5gnas-sm"`. `PluginManager` stages the bytes in the Host-owned
   outbound root, sends relative descriptors in `delivery.dispatch` (including
   `contentId`), and deletes them after the terminal.
8. Plugin returns the live SBI response: `201` + `multipart/related` JSON data
   part equal to the Host body + one `application/vnd.3gpp.5gnas` binary part
   whose bytes equal the staged `n1.response` artifact exactly, **with
   `Content-ID: <5gnas-sm>` on that part and the JSON part's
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
  escapes, no control characters); constants are JSON scalar literals only;
  manifest violations fail `load_manifest` as `MANIFEST_FIELD_INVALID`.
- **Fail closed.** Every declared source must resolve. A missing source stops
  the ingress with `AGENT_HOST_CONTEXT_PROJECTION_INVALID` before the Resolver
  sees anything (no Run, no dispatch). The projection is applied only to new
  Events; a continuation resumes the already-bound Run and is not re-qualified.
- **Identity is not weakened.** The Host puts a digest of the pre-projection
  payload into Host-owned business metadata, so two different raw plugin payloads
  that project to the same Skill context are still an
  `RESOLVER_EVENT_IDENTITY_CONFLICT`.
- **Real artifact proof (same canonical run).** The probe replays the **live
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
    Skill context and execution proceeded to its first mutation, which stopped
    as `RUNNER_MUTATION_UNKNOWN` because the fake Owner receipt is not keyed by
    the real Callable — expected for the double, not a product result.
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
unchanged. In this run the Host body also references the same token from
`n1SmMsg.contentId`; the SBI response schema is an open object, which is where
the schema allows that reference.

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
   - the probe's execution then stops at the first real mutation
     (`RUNNER_MUTATION_UNKNOWN`) because the fake Owner receipt is not keyed by
     the real Callable — expected for the double, not a product result.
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
  8 tests pass (multipart wire shapes incl. decoded `Content-ID`, the harness
  projection declaration, fake Owner evidence, fixture admission).
  The full-subprocess E2E is the harness itself (not a unittest), because it
  needs a built Go plugin binary and external Provider bindings.
- `tests/test_host_ingress.py`: 71 tests pass (55 pre-existing + 16 new:
  projection declared/validated/applied/missing-source/malformed/collision/
  identity-conflict, Content-ID valid/invalid/duplicate/descriptor propagation).
- Full repo suite: see the commit/PR message; the only failures are the
  pre-existing Windows environment errors (symlink privilege, `TEMP`-path Go
  build), not product failures.

## Phase 2 (real lab): NOT RUN

The real-lab variant was **not attempted** inside this time budget: the work was
limited to the two in-repo Host-ingress items. No real-lab result, Owner
response, or terminal is claimed. The expected stopping point from the task
brief (inside `s10 SSM.SIGNAL_UE_AN`, Owner parked, the N1N2 round trip needing
`UpdateSMContext` to return as a continuation into the same Run) remains an
**expectation**, not an observation.
