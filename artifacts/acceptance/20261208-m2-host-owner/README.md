# M2 Host-driven live E2E â€?real ca-agent-next Host â†?real Provider â†?real Owner

**Verdict: PASS** â€?the real Host runtime dispatched the formal CA-SL 1.6.0
QoS-Modify mutation through the real Provider process to the real OpenAMSM
Owner, and the Owner returned a real COMMITTED receipt + commit proof that the
Host journal/gateway accepted. One real PDU session, one real PFCP
`Update QER (52/53)`, independent SMF/UPF readback.

This is the M2 target of the Goal: **Host â†?Provider â†?Owner COMMITTED**, not a
Mock-E2E and not a Provider-only run.

## What actually ran

```
formal CA-SL 1.6.0 modify artifact (Compiler v3.0.0 /2)
  -> SkillImporter.import_package            (Host)
  -> load_compiler2_layout                   (Host)
  -> validate_assurance                      (Host; when runtime seam)
  -> preflight_compiler2_artifact            (Host)
  -> load_runtime_bindings + verify_procedure_bindings (published v1 sidecar)
  -> ProcedureRunner  (formal procedure, entered at its formal apply_qos_delta node)
  -> ActionBoundary   (single dispatch boundary; Effect/Scope checks)
  -> MutationGateway  (journal-before-dispatch; Owner evidence required for COMMIT)
  -> PluginManager -> StdioProviderV2Driver -> `ca-client-tools provider serve`
  -> real OpenAMSM SMF /nsmf-mas-orchestration/v1/invoke -> real PDU session
  -> Owner Receipt + Commit Proof in the Provider response -> Host journal decides COMMITTED
```

Nothing in the Owner path is mocked. The Mock AMF is only the AMF-side SBI test
peer used to create/terminate the N1/N2 legs of the session (Scheme C NW-Agent
relay), exactly as in the M1/Provider-live harness; it never answers for the SMF
and never produces a receipt. The Host never calls the Owner directly: the only
Owner invoke is the one the Provider process makes.

## Verdict table

| step | verdict | evidence |
|---|---|---|
| formal modify artifact loaded (import + `/2` layout + assurance + preflight) | **PASS** | `host-run.json` (`import`, `preflight`) |
| published v1 sidecar loaded + Capability binding verified | **PASS** | `host-run.json` (`bindings`), `sidecar-sha256.txt` |
| real Provider process started (`provider serve`), MUTATION binding READY | **PASS** | `host-run.json` (`provider`), `provider-sha256.txt` |
| Host journal entry written **before** dispatch (`phase=attempted`) | **PASS** | `host-run.json` (`journalEntries.demo-orig-1`) |
| Provider received the exact 8-field `hostInvocation` | **PASS** | `host-run.json` (`providerRequest`) |
| one real Owner mutation (`UPN.MODIFY_QOS_DELTA`, QFI 1, 5QI 9, GFBR 200/400 kbps, MFBR 500/1000 kbps) | **PASS** | `smf-window.txt`, Owner receipt |
| Owner receipt `phase=TERMINAL`, `state=COMMITTED` | **PASS** | see receipt below |
| Owner commit proof `commit.commitState=COMMITTED`, same `originalInvocationId` | **PASS** | `host-run.json` (`ownerCommit`) |
| Host gateway code `MUTATION_COMMITTED`; Runner `goal-pass` | **PASS** | `host-run.json` (`verdict`, `gatewayCodeCommitted`) |
| Owner durable receipt read directly from the Owner matches the Host receipt | **PASS** | `owner-receipt-direct.json`, `independent-verification.json` |
| journal transaction correlation == receipt transaction correlation | **PASS** | `independent-verification.json` |
| independent PFCP `Session Modification Request (52)` / `Response (53)` Update QER | **PASS** | `pfcp-update-qer-summary.txt`, `host-mutation-pfcp.pcap` |
| independent `/pdu-info` modified GBR/MBR | **PASS** | `pdu-info-pre.json` vs `pdu-info-post.json` |
| UPF active sessions | **PASS** (=1) | `upf-metrics-post.txt` |
| full formal procedure from its formal `start` (`admit_request`) | **BLOCKED (recorded)** | `host-run.json` (`phases.full`): `decode_n1` READ refused `RUNNER_ACTION_REJECTED` â€?no published callable binding for `protocol.nas.5gsm.decode` in this deployment |
| Host-driven Create / Release | **NOT_RUN** (out of this round) | â€?|

Machine-readable: `host-run.json` (`checks`, `failedChecks`, `verdict`) and
`independent-verification.json`.

### The real receipt

```
schemaVersion: openamsm.mas-mutation-receipt/v1
receiptId:     sha256:ea9733fb78dc61a49f2277db1c8bfbd9064ae074fc7de82dd2738255b368e7ca
phase:         TERMINAL
state:         COMMITTED
owner:         id=openamsm.smf.mas
               instanceId=urn:openamsm:owner-instance:smf-local-wsl
               deploymentId=urn:connectionagent:deployment:ac-lab
               buildIdentity=sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b
originalInvocationId: demo-orig-1          (the Host journal's original invocation)
operation:     callable=UPN.MODIFY_QOS_DELTA mas=UPN op=MODIFY_UP_SESSION stepId=c-apply effect=MUTATION
scope:         supi=imsi-999700000000001 psi=6 sessionRef=host-m2-session-20261208 smContextRef=1
transaction:   correlationId=bf3965845e226bf18ea4ad92c8c5ff1ca63fb10b510eeb5c7de5e110a309d46
commitBasis:   PFCP_TRANSACTION
commit:        {originalInvocationId: demo-orig-1, commitState: COMMITTED}
```

`owner.buildIdentity` is exactly the value pinned by the owner-mas-1.6.0 contract
(`contracts/owner/openamsm-mas/1.6.0/deployment-binding.yaml`).

### Independent state proof

`/pdu-info` before: `qos_flows:[{qfi:1,5qi:9}]`; after:
`qos_flows:[{qfi:1,5qi:9,gbr_ul:200000,gbr_dl:400000,mbr_ul:500000,mbr_dl:1000000}]`.

PFCP on `lo`:

```text
Message Type: PFCP Session Modification Request (52)
    Update QER: QER ID 1
        MBR  UL MBR: 500   DL MBR: 1000
        GBR  UL GBR: 200  DL GBR: 400
Message Type: PFCP Session Modification Response (53)
```

## Pins

| item | value |
|---|---|
| Host base | `ca-agent-next` PR #217 head `852d01c19bcddbb23e7b8a18e26cf608644b435d` |
| Host harness branch | `feat/issue-197-m2-host-owner-e2e` (this worktree) |
| Formal artifact | ca-skill-compiler v3.0.0 `/2`, from `_art-integration/artifacts/modify-pdu-session-mas`; see `tests/e2e/artifacts/ca-sl-1.6.0/PROVENANCE.md` + `SHA256SUMS.txt` (14 files verified) |
| Skill source | ca-skills PR #105 head `ca1fe1c8ecf1551aaff1a0c37404871b3d755b67` |
| Compiler | v3.0.0 release binary sha256 `65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342` |
| Provider binary | PR #59 build, sha256 `a3409607a081340936fba3c86636deb812be6dbdf0a78392ca33050202efbc46` (`provider serve`, go1.26.8 linux/amd64) |
| Provider sidecar | PR #59 output sha256 `bcd838a8e8b7e77de58a17cbd3435cc0be5b2ce72da4ae74be352453a817a3b3` (22 bindings), vendored under `tests/e2e/artifacts/provider/` |
| Owner | real OpenAMSM 2.8.0 lab, patches `0001`, `0006`â€“`0024` (no `0025`); tree `sha256:7dfe5a3dâ€¦`; patch identity / `owner.buildIdentity` `sha256:5837a9a0â€¦` |
| Lab | `env-openamsm` local profile; SMF 10.30.20.4, UPF 10.30.20.7, SCP 10.30.20.200; receipts dir `OPENAMSM_MAS_RECEIPT_DIR`, identity `OPENAMSM_BUILD_IDENTITY` (proven in `owner-process-environment.txt`) |
| AMF-side test peer | pinned Mock AMF binary `7fda27b6â€¦`, NW-Agent Scheme C facade `127.0.0.1:18091`, Mock AMF `127.0.0.1:18092` |

## Exact commands

```bash
# 1. Host runtime + lab (WSL: the Provider is a Linux binary and SBI/PFCP live
#    on WSL loopback aliases)
cd /mnt/c/.../_wt-m2-e2e
bash scripts/e2e/run-m2-host-owner.sh
#    -> artifacts/acceptance/20261208-m2-host-owner/ (this directory)
#    The script stops a stale lab, renders the Scheme C + receipt profile, starts
#    the stack, creates one real session, captures PFCP, runs the Host driver,
#    verifies independently, stops the lab and restores the pristine config.
```

```bash
# 2. repository unit gates (Windows repo venv)
cd C:\...\_wt-m2-e2e
$env:PYTHONPATH="src;.;tests"
C:\...\ca-agent-next\.venv\Scripts\python.exe -m unittest \
  tests.test_provider_mutation_dispatch tests.test_runner_mutation_closure \
  tests.test_demo_composition tests.test_owner_evidence_source \
  tests.test_owner_invocation tests.test_assurance tests.test_compiler2_artifact \
  tests.test_provider_binding_assembly tests.test_procedure_runner \
  tests.test_owner_evidence_matrix tests.test_plugin
```

The Host-side driver is `scripts/e2e/m2_host_owner_live.py`; it is invoked by
the shell harness with the pinned paths and writes `host-run.json`.
`M2_PROVIDER_BINARY` can override the Provider binary; `M2_SIDECAR` the sidecar.

## Host-side adaptations (explicit, minimal, and evidenced)

1. **Provider catalog envelope compatibility (source fix in this branch).**
   PR #217's `StdioProviderV2Driver._catalog` only accepted the historical
   fixture envelope where `supported` holds descriptor objects. The real
   Provider v2 frame (provider-protocol-v2.md Â§3) carries backend operation IDs
   in `supported` and descriptors in `bindings`; against the real Provider the
   Host failed at `catalog` with `PROVIDER_BINDING_CATALOG_INVALID`. The driver
   now accepts both shapes, and
   `tests/test_provider_mutation_dispatch.py::RealProviderCatalogEnvelopeTests`
   pins the real shape (adds no new protocol and weakens no existing test).
2. **Procedure argument binding adapter (harness-side).** PR #217's Runner
   passes compiled `operation.arguments` literally (there is even a unit test
   asserting arguments are never derived from inputs), while the formal
   artifact declares Host-context expressions (`inputs.qosTarget.qfi`, â€?.
   `resolve_procedure_inputs` materializes exactly those declared expressions
   from the verified Run Context and records the substitution map in
   `host-run.json`. No value is invented; the Owner contract's canonical
   decimal strings are used.
3. **Owner evidence transport adapter (harness-side).** The Provider returns
   the Owner receipt inline in its mutation observation. `LiveProviderResponseSource`
   re-shapes the already-received Provider response bytes into the
   `ProviderOwnerEvidenceSource` contract (`{"observation": {"receipt": â€¦},
   "commit": â€¦}` where `commit` is the receipt's own commit block). It performs
   no I/O and fabricates no receipt; a missing response stays `None` = UNKNOWN.
4. **Owner-observable transaction correlation (documented finding).** PR #217's
   `OwnerOutcomeCoordinator` requires journal transaction `correlationId` to
   equal the receipt's. The Owner encodes the Provider idempotency key into a
   64-byte C buffer with `ogs_cpystrn`, so the receipt carries the **first 63
   hex chars** of the 64-char Provider idempotency key (verified:
   `provider_wire_idempotency_key_prefix` in `independent-verification.json`).
   The journal records that Owner-observable form; the full key is retained in
   `host-run.json` and the prefix relation is asserted.
5. **Full-procedure entry (recorded blocker, not hidden).** From the formal
   `start`, the `decode_n1` READ (`protocol.nas.5gsm.decode`) is refused by the
   ActionBoundary (`RUNNER_ACTION_REJECTED`: no published callable binding for
   that Capability in this deployment; the Host would also need a Host-owned N1
   artifact input and a real N1 5GSM Modify Request, which the QoS-delta Host
   path does not own). The M2 slice therefore enters the same formal procedure
   document at its formal `apply_qos_delta` operation node; the artifact bytes
   are untouched. This is the exact remaining gap for the full
   Createâ†’Modifyâ†’Release Host-driven lifecycle.
6. **Sidecar fixture drift (recorded).** `tests/fixtures/provider/runtime-bindings-owner160.yaml`
   at this branch head is not byte-identical to the PR #59 publication
   (fixture blob `e0e96533â€¦` / 102,707 bytes vs publication `bcd838a8â€¦` /
   99,954 bytes) although its provenance JSON claims the publication digest.
   The live run consumes the vendored exact publication bytes and verifies the
   digest; the fixture is not modified.

## What is NOT proven

* Full Host-driven Create â†?Modify â†?Release lifecycle (Create/Release are not
  driven through the Host in this round; the full formal procedure is blocked at
  `decode_n1` as recorded above).
* Publication/release packaging of the Provider v1 sidecar (the sidecar is a PR
  #59 generated artifact that is not a published Provider release asset).
* Host-driven reconcile of an UNKNOWN occurrence.
* Provider release `v3.0.0` packaged binary: the tested Provider is the PR #59
  source build, whose `providerVersion` is the development default
  `1.1.0-dev` (the release stamps `3.0.0`); the runtime binding closure is the
  PR #59 v1 sidecar.

## Evidence inventory

| file | content |
|---|---|
| `host-run.json` | Host import/assurance/preflight, binding resolution, Provider deployment, journal entries, Provider request/response, Owner receipt + commit, checks and verdict |
| `independent-verification.json` | checks derived only from Owner/PFCP/SMF evidence (not the Host receipt decision) |
| `owner-receipt-direct.json`, `owner-receipts/` | durable Owner receipt read directly from the Owner, and the raw receipt files |
| `host-mutation-pfcp.pcap`, `pfcp-update-qer*.txt`, `pfcp-messages.tsv` | N4 capture and decoded Update QER |
| `pdu-info-{at-barrier,pre,post}.json`, `upf-metrics-*.txt` | independent SMF/UPF state |
| `smf-window.txt`, `smf-key-lines.txt`, `mas-trace.jsonl` | Owner MAS invoke/response window and MAS trace |
| `session-at-barrier.json`, `mock-amf-result.json` | session establishment facts |
| `environment.txt`, `provider-*.txt`, `owner-*.txt`, `sidecar-sha256.txt`, `artifacts-sha256-check.txt` | identity/build pins and digest verification |
| `run.log`, `run-outcome.txt` | harness log/outcome (`host_driver_exit=0`, `independent_verification_exit=0`) |
| `SHA256SUMS` | digests of every evidence file except itself and `run.log` |
