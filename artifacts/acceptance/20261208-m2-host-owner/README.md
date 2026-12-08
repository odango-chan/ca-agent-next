# M2 Host-driven live E2E — real Host → real Provider → real Owner (full formal modify Procedure)

**Verdict: PASS** — the **complete formal CA-SL 1.6.0 modify Procedure** runs from
its formal `start` node to `goal-pass` on the real Host, dispatching the real
`decode_n1` Provider READ over Host-owned real N1 bytes and the real
`apply_qos_delta` Owner mutation through the Provider, ending in a real Owner
Receipt + Commit Proof that the Host journal/gateway accepts as COMMITTED.
Independent PFCP `Update QER (52/53)` and `/pdu-info` readback prove the network
state.

```
admit_request (predicate, PASS)
  -> decode_n1 (REAL Provider READ protocol.nas.5gsm.decode over real N1 0xC9)
        postcondition PASS (decoded PSI/PTI/message from the real decode)
  -> apply_qos_delta (REAL Owner UPN.MODIFY_QOS_DELTA, COMMITTED receipt)
        postcondition PASS (real Owner outputs)
  -> goal-pass
```

Nothing in the Owner path is mocked. The Mock AMF is only the AMF-side SBI test
peer that creates the N1/N2 legs of the session (Scheme C NW-Agent relay); it
never answers for the SMF and never produces a receipt. The Host never calls the
Owner directly: the only Owner invoke is the one the Provider process makes.

## Verdict table

| step | verdict | evidence |
|---|---|---|
| formal modify artifact loaded (importer + `/2` layout + assurance + preflight) | **PASS** | `host-run.json` (`import`, `preflight`) |
| published v1 sidecar + Capability bindings verified | **PASS** | `host-run.json` (`bindings`), `sidecar-sha256.txt` |
| Provider process started; MUTATION + codec READ bindings READY, artifact channel live | **PASS** | `host-run.json` (`provider`) |
| `admit_request` predicate on real Run Context | **PASS** | trace step 0 |
| `decode_n1` REAL Provider READ over the real N1 bytes | **PASS** | `host-run.json` (`phases.full.decodeProviderRequest/Response`) |
| decode output PSI/PTI/message/rawLength consistent with the real 0xC9 | **PASS** | checks `decode_*` |
| `decode_n1` postcondition evaluated on the **real decoded values** | **PASS** | trace step 2 |
| `apply_qos_delta` REAL Owner mutation through Provider | **PASS** | receipt below |
| `apply_qos_delta` postcondition evaluated on the **real Owner outputs** | **PASS** | trace step 4 |
| journal: exactly ONE mutation entry (the READ is not journaled) | **PASS** | `journalEntries`, `journal_only_the_mutation` |
| Owner receipt `phase=TERMINAL`, `state=COMMITTED`, commit proof COMMITTED | **PASS** | receipt below |
| Host gateway `MUTATION_COMMITTED`, Runner terminal `goal-pass` | **PASS** | trace, `checks` |
| Owner durable receipt read directly matches the Host receipt | **PASS** | `owner-receipt-direct.json` |
| independent PFCP `Session Modification (52/53)` Update QER | **PASS** | `pfcp-update-qer-summary.txt` |
| independent `/pdu-info` modified GBR/MBR, UPF sessions | **PASS** | `pdu-info-{pre,post}.json`, `upf-metrics-post.txt` |
| Host-driven Create / Release | **NOT_RUN** | out of this round |

Machine-readable: `host-run.json` (`verdict`, `checks`, `failedChecks`) and
`independent-verification.json`.

## The real decode (closes the recorded `decode_n1` blocker)

Host-owned private material: the **real 33-byte N1 5GSM PDU Session Modification
Request (0xC9)** that the pinned Mock AMF sent for this session, extracted from
its wire capture (never synthesized):

* hex `2e0601c979001a01604501010902030100c8030301019004030101f405030103e8`
* sha256 `21c9f0f9338b929a41a1f5bff833f4b022d9d53f8f0a7ddce9edfc0445581f6b`
  (matches the Mock AMF ledger `requestDigest`)
* committed at `tests/e2e/artifacts/n1/` with `PROVENANCE.md` + extraction script
  + source capture digests.

Wire path: `ActionRequest.artifact_inputs["n1Message"]` (Host-owned bytes) →
`PluginManager` → Provider v2 driver **stages the bytes into the Host
ArtifactStore** → only `{"artifactRef": "art_…"}` is injected at the published
`/n1_sm` slot pointer → the Provider **GETs the artifact over the Host artifact
channel (`ca-host.artifact-store/v2`)**, decodes the bytes and returns:

```
messageType=PDU_SESSION_MODIFICATION_REQUEST  messageTypeCode=201
header={extendedProtocolDiscriminator:46, pduSessionIdentity:6,
        procedureTransactionIdentity:1}
lifecycle=MODIFY  direction=UE_TO_NETWORK  rawLength=33
status=NOT_QUALIFIED  qualification.structuralParse=true
        qualification.projectionValid=true
projection.requestedQosFlows[0]={qfi:1, fiveQi:9, gfbrUplinkBps:200000,
        gfbrDownlinkBps:400000, mfbrUplinkBps:500000, mfbrDownlinkBps:1000000}
```

The postcondition predicate `pdu.modify.n1_request_admitted` was evaluated on
these real decoded values (message type, decoded PSI == Run PSI 6, integer PTI,
structural parse + projection valid, rawLength > 0). A value outside the
admitted set returns FAIL, never PASS.

## Receipt / commit (mutation stage)

```
schemaVersion: openamsm.mas-mutation-receipt/v1
receiptId:     sha256:ea9733fb78dc61a49f2277db1c8bfbd9064ae074fc7de82dd2738255b368e7ca
phase:         TERMINAL          state: COMMITTED
originalInvocationId: demo-orig-1      (the Host journal's original invocation)
operation:     callable=UPN.MODIFY_QOS_DELTA mas=UPN op=MODIFY_UP_SESSION stepId=c-apply
commitBasis:   PFCP_TRANSACTION
owner:         id=openamsm.smf.mas instanceId=urn:openamsm:owner-instance:smf-local-wsl
               deploymentId=urn:connectionagent:deployment:ac-lab
               buildIdentity=sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b
commit:        {originalInvocationId: demo-orig-1, commitState: COMMITTED}
```

(The build identity is exactly the pinned owner-mas-1.6.0 contract value.)

## Independent network proof

`/pdu-info` before `qos_flows:[{qfi:1,5qi:9}]`; after
`[{qfi:1,5qi:9,gbr_ul:200000,gbr_dl:400000,mbr_ul:500000,mbr_dl:1000000}]`.
PFCP on `lo`: `Session Modification Request (52)` with `Update QER` id 1
`GBR UL 200 / DL 400 kbps`, `MBR UL 500 / DL 1000 kbps`, `Response (53)`;
UPF active sessions 1.

## Host-side product changes in this PR (minimal, tested)

1. **Host-owned observation artifact inputs** (real Host support, not a
   harness-side hack): `ActionRequest.artifact_inputs` (slot → bytes) is
   threaded through `ActionBoundary` → `PluginManager` → `ToolsExtensionDriver`.
   The Provider v2 driver stages the bytes into the Host `ArtifactStore` and
   injects only an `artifactRef` at the declared slot pointer; a MUTATION
   dispatch carrying artifact inputs is rejected before I/O, and a native
   plugin rejects them. Tests:
   `tests/test_observation_artifact_inputs.py` (5 tests, including the real
   N1 bytes being received by a provider fixture through the channel).
2. **Compiled predicate arguments**: the `/2` Procedure declares predicates as
   `{"predicate": id, "arguments": [...]}`; the parser previously kept only
   string entries and dropped the object form, so predicate stages passed
   trivially. The parser now records `CompiledStage.predicate_specs`, and the
   Runner exposes them to the evaluator as
   `stage_evidence["predicateSpecs"]` (existing evaluator signatures are
   unchanged). Tests: `tests/test_procedure_runner.py` (compiled
   predicate-arguments case).
3. **Provider catalog envelope** (from #219, unchanged): the driver accepts the
   real Provider v2 envelope (ids in `supported`, descriptors in `bindings`).

Documented harness-side adaptations (no fake results): the composition-root
`observation_materials` maps the codec Capability to the Host N1 bytes; the
formal artifact's `inputs.<path>` argument expressions are materialized from the
verified Run Context; the real Owner receipt arrives in the real Provider
response and a thin transport adapter re-shapes those already-received bytes for
`ProviderOwnerEvidenceSource`; the Owner-observable transaction correlation is
the 63-char Owner echo of the Provider idempotency key (prefix proven in
`independent-verification.json`). Predicate evaluation is value-based because
the SR-013 CEL runtime remains external.

## Pins / environment

| item | value |
|---|---|
| Host base | PR #217 head `852d01c19bcddbb23e7b8a18e26cf608644b435d` |
| Formal artifact | ca-skill-compiler v3.0.0 `/2` output, `tests/e2e/artifacts/ca-sl-1.6.0/` (14 files, `SHA256SUMS.txt`, `PROVENANCE.md`) |
| Skill source | ca-skills PR #105 head `ca1fe1c8` |
| Compiler binary | `skillc2_v3.0.0_windows_amd64.exe` sha256 `65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342` |
| Provider | PR #59 build sha256 `a3409607a081340936fba3c86636deb812be6dbdf0a78392ca33050202efbc46` (`provider serve`) |
| Provider sidecar | PR #59 output `bcd838a8e8b7e77de58a17cbd3435cc0be5b2ce72da4ae74be352453a817a3b3` (22 bindings), vendored |
| Owner | real OpenAMSM 2.8.0 lab, patches `0001`,`0006`–`0024` (no `0025`), tree `7dfe5a3d…`, `owner.buildIdentity` `sha256:5837a9a0…` |
| Host-owned N1 | `tests/e2e/artifacts/n1/modify-request.n1`, sha256 `21c9f0f9…` (real Mock AMF 0xC9, see its `PROVENANCE.md`) |
| Lab | `env-openamsm` local profile, SMF/UPF/SCP on 10.30.20.x; receipt env vars proven in `owner-process-environment.txt` |

## Reproduce

```bash
cd /mnt/c/.../_wt-m2-e2e
bash scripts/e2e/run-m2-host-owner.sh     # WSL: Provider ELF + lab loopback
# -> artifacts/acceptance/20261208-m2-host-owner/ (this directory)
```

The driver is `scripts/e2e/m2_host_owner_live.py`; unit gates use the Windows
repo venv (`PYTHONPATH=src;.;tests`, `python -m unittest ...`).

## What is NOT proven

* Host-driven Create and Release (this round proves Modify end to end).
* Publication/release packaging of the Provider v1 sidecar (PR #59 output is not
  a released Provider asset).
* Host-driven reconcile of an UNKNOWN occurrence.
* SR-013 CEL predicate runtime (external); the E2E uses the documented
  value-based evaluator over the compiled predicate arguments.
* Provider packaged `v3.0.0` binary: the tested Provider is the PR #59 source
  build (release reports `3.0.0` via ldflags; `initialize` shows `1.1.0-dev`).

## Evaluation fidelity (2026-12-08 clarification)

What is real in this run: the compiler `/2` artifacts, import/assurance/preflight,
the Provider v1 runtime-binding sidecar, the typed Provider transaction, the real
`owner-mas-1.6.0` callables, the Owner receipts and commit proofs (read directly
from the Owner), N4/PFCP, and the SMF/UPF state.

What is **not** the product evaluator: `when` applicability and the stage
predicates are evaluated by the harness value-based evaluator
(`RealPredicateEvaluator`) over the compiled predicate arguments, not by a
product CEL runtime. That runtime is not available yet: `ca-runtime`'s `/2`
wiring plan is `PLAN_ONLY / NOT_STARTED / BLOCKED_ON_AC_013_03_FREEZE` and states
that Procedure execution, `when` CheckedExpr and Script/Evidence semantics stay
NOT_RUN until the AC-013-03 field freeze (ca-runtime docs, 2025-12-01 plan;
ca-skill-compiler#62 open). The official CEL implementation (cel-go) exists but
is internal to ca-runtime and is not a published port.

So this evidence proves the Host→Provider→Owner execution path and the real
Owner commit, not product-faithful CEL evaluation. Any acceptance statement must
keep the two apart.

## Evidence inventory

| file | content |
|---|---|
| `host-run.json` | import/assurance/preflight, bindings, Provider deployment, full Procedure trace, journal entries, real decode request/response, Owner receipt/commit, checks and verdict |
| `independent-verification.json` | checks from Owner/PFCP/SMF evidence (not the Host decision) |
| `owner-receipt-direct.json`, `owner-receipts/` | durable Owner receipt read directly from the Owner |
| `host-mutation-pfcp.pcap`, `pfcp-update-qer*`, `pfcp-messages.tsv` | N4 capture + decoded Update QER |
| `pdu-info-*.json`, `upf-metrics-*.txt` | independent SMF/UPF state |
| `smf-window.txt`, `mas-trace.jsonl` | Owner MAS invoke/response window + MAS trace |
| `environment.txt`, `provider-*`, `owner-*`, `sidecar-sha256.txt`, `artifacts-sha256-check.txt` | pins and digest verification |
| `run.log`, `run-outcome.txt` | harness log/outcome |
| `SHA256SUMS` | digests of every evidence file except itself and `run.log` |
