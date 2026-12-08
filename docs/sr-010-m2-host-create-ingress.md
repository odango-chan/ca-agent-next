# SR-010 / issue #94: M2 Host create-ingress evidence (lab-free)

**Status: Phase-1 lab-free evidence GREEN. This is NOT a real Owner/5GC E2E.**

This note records the first end-to-end drive of a PDU Session Create through the
merged **OpenAMSM Event Plugin -> Host PluginManager -> AgentHost -> Resolver ->
ProcedureRunner** path. The Provider/Owner and the Skill used for execution are
**clearly-labelled deterministic test doubles/fixtures**; the plugin binary, the
plugin manifest/schemas and every Host component under test are the real merged
implementations.

Because this slice uses a fake Provider/Owner, its evidence layer is
**Mock/Test-Double E2E**, not Owner E2E. A real-lab result is NOT claimed.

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
| Model/selection port + When evaluator | **TEST DOUBLE** (`DeterministicSelectionModel`, `AbsentWhenEvaluator`) |
| Executed Skill package | **TEST FIXTURE** (`fixture-establish-pdu-session`): compiler-/2-shaped, plugin-wrapper request schema, two nodes: one MUTATION operation + one READ observation |
| Real `establish-pdu-session-mas` artifact | **admitted and probed separately**; not executed (see below) |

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
- 50 acceptance checks, 0 failed.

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
   generation (correlation = external request id). The Host terminal is
   `goal-pass` / `RUNNER_TERMINAL`, Host result kind `procedure.succeeded`.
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
   `n1.response` artifact (7 test-double NAS bytes). `PluginManager` stages the
   bytes in the Host-owned outbound root, sends relative descriptors in
   `delivery.dispatch`, and deletes them after the terminal.
8. Plugin returns the live SBI response: `201` + `multipart/related` JSON data
   part equal to the Host body + one `application/vnd.3gpp.5gnas` binary part
   whose bytes equal the staged `n1.response` artifact exactly. `delivery.result`
   is `delivered` / 201.

IPC frames observed: `host.initialize` -> `plugin.ready` -> `ingress.event` ->
`ingress.ack` (accepted, host called) -> `delivery.dispatch` ->
`delivery.result` -> `host.shutdown`/`plugin.stopped`.

## Findings / gaps

1. **Outbound artifact Content-ID.** `ResponseArtifact` has no Content-ID field,
   so `PluginManager`'s outbound descriptor has no `contentId`; the plugin
   serializes the N1 response part **without** a `Content-ID`, although a real
   Nsmf `201` multipart response references its N1 part by content-id. The
   Host-side bytes/status/body are correct; this is a response-contract gap.
2. **A published Provider binding is required for any MUTATION dispatch.**
   With `RunPlan.bindings=None`, the real `ActionBoundary` refuses a MUTATION
   (`OWNER_INVOCATION_BINDING_MISSING`) because it requires the projected typed
   `hostInvocation`. The harness therefore passes the real Provider v1 sidecar;
   this is a deployment-wiring requirement discovered by the slice, not a bug.
3. **Real establish artifact is not resolvable from the plugin Event payload.**
   The artifact admits into the real Assurance projection (with an injected
   *test-double* CheckedExpr runtime; the official CEL runtime is not installed),
   but the product configuration fails closed at the Resolver:
   - Skill-owned request-schema qualification of the plugin payload is
     `rejected`: `Event payload does not match the Skill request schema at
     <root>`; the real establish Skill expects the business context
     `{supi, pduSessionId, dnn, sNssai}`, while the plugin Event payload is the
     normalized SBI wrapper `{operationId, request}`;
   - the Resolver therefore returns `RESOLVER_NO_SEMANTIC_CANDIDATE`
     (`AGENT_HOST_RESOLVER_REJECTED`). The artifact also declares a compiled
     `when` program, and no official CEL runtime exists in this repo.
   - Diagnostic only, with schema qualification off: the Run binds and proceeds
     through the real 14-stage procedure until the first mutation stops with
     `RUNNER_MUTATION_UNKNOWN`, because the fake Owner receipt is not keyed by
     the real Callable; this is expected for the double, not a product result.
4. **Missing Host context-binding projection.** The artifact manifest declares
   `contextBindings` and the plugin Event carries the business request inside
   `{operationId, request}`, but `AgentHost` has no deployment-provided
   projection from the plugin wrapper to the Skill business context before
   schema/when qualification. `RunPolicy.plan` runs *after* resolution, so it
   cannot bridge this today.
5. **What remains for a fully real Host-driven Create** (beyond this harness):
   the Host context-binding projection (gap 4); the official CheckedExpr/CEL
   runtime for artifact `when`; a real Model selection port and a real compiled
   predicate evaluator; a real Provider client transport + authoritative Owner
   receipt/commit proof (replacing both test doubles); and a real N1/N2 round
   trip (Create -> UpdateSMContext continuation -> UpdateSMContext) with the
   Owner's `SSM.SIGNAL_UE_AN`/N1N2 transfer and the plugin's
   `nsmf.update-sm-context.continuation` re-entry into the same Run.

## Tests

- `uv run --no-sync --locked python -m unittest tests.test_m2_host_create_ingress`:
  6 tests pass.
  The full-subprocess E2E is the harness itself (not a unittest), because it
  needs a built Go plugin binary and external Provider bindings.
- existing `tests/test_host_ingress.py`: 55 tests pass.

## Phase 2 (real lab): NOT RUN

The real-lab variant was **not attempted** inside this time budget: Phase 1 was
completed first and the remaining budget was used to make the Phase-1 evidence
reviewable. Lab readiness was sampled only: WSL `/tmp/env-main` is present,
`/tmp/provider-live/ca-client-tools-catalogfix` exists, and **no** lab listeners
(7777/18091/18092/8091/18080) or OpenAMSM/Provider processes were running.

No real-lab result, Owner response, or terminal is claimed. The expected
stopping point from the task brief (inside `s10 SSM.SIGNAL_UE_AN`, Owner parked,
the N1N2 round trip needing `UpdateSMContext` to return as a continuation into
the same Run) remains an **expectation**, not an observation.
