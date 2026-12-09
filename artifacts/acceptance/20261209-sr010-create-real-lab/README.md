# SR-010 / issue #94: real-lab Host-driven PDU Session Create — attempt evidence

**Verdict: STOPPED AS EXPECTED at the 11th of 13 mutations.** Ten real Owner
mutations COMMITTED (real `phase=TERMINAL`, `state=COMMITTED` receipts with the
pinned Owner build identity), then `SSM.SIGNAL_UE_AN` (`signal_access`) was
dispatched to the real Owner, the Owner created a durable **PREPARED / UNKNOWN**
receipt for it, the Provider's invoke was cancelled by its own call deadline and
returned `TIMEOUT`, and the Host stopped with `RUNNER_MUTATION_UNKNOWN` — the
`UpdateSMContext` continuation that would resume the same Run was never armed.

This is a **real-lab result for the Host runtime → real Provider → real Owner
execution path**, starting the formal Procedure at its first MUTATION node. It is
**not** a full 13/13 lifecycle, **not** an N1/N2 round trip, and **not** a
plugin-ingress result: the real `ca-openamsm-plugin` + Mock AMF ingress was
**not** exercised in this attempt (see "What was NOT run" and the two verified
Host gaps below).

## Verdict table

| item | result | evidence |
|---|---|---|
| real `/2` establish artifact admitted (manifest + procedure + request schema + when bytes) | **PASS** (2 labelled synthetic admission inputs) | `host-create-run.json` → `admission` |
| real Provider v1 sidecar resolves all **13** MUTATION capabilities | **PASS** | `bindings.resolvedMutations` |
| real Provider process started; all bindings `READY` | **PASS** | `provider.bindingStatuses` |
| `validate_subscription` (`SC.VALIDATE_SUBSCRIPTION`) | **COMMITTED** | receipt `sha256:e65ab7ee…` |
| `secondary_auth` (`SAA.SECONDARY_AUTH`) | **COMMITTED** | receipt `sha256:55f5aa86…` |
| `create_context` (`SC.CREATE_SM_CONTEXT`) | **COMMITTED** | receipt `sha256:bc833a61…` |
| `register_uecm` (`SC.REGISTER_UECM`) | **COMMITTED** | receipt `sha256:f9ee6e9e…` |
| `create_policy` (`PA.CREATE_SM_POLICY`) | **COMMITTED** | receipt `sha256:1c8c69b7…` |
| `decide_anchor` (`UPS.DECIDE_ANCHOR`) | **COMMITTED** | receipt `sha256:26aea1b8…` |
| `allocate_address` (`IAM.ALLOCATE_ADDRESS`) | **COMMITTED** | receipt `sha256:e36b1c5b…` |
| `update_policy` (`PA.UPDATE_SM_POLICY`) | **COMMITTED** | receipt `sha256:ea959bfb…` |
| `create_charging` (`CA.CREATE_CHARGING`) | **COMMITTED** | receipt `sha256:7ec35d13…` |
| `create_user_plane` (`UPN.CREATE_UP_SESSION`) | **COMMITTED** | receipt `sha256:c2644eda…` |
| `signal_access` (`SSM.SIGNAL_UE_AN`) | **NO COMMIT** — Owner receipt `PREPARED / UNKNOWN`, Provider `TIMEOUT`, Host `RUNNER_MUTATION_UNKNOWN` | `owner-signal-receipt.json`, `host-create-run.json` → `unresolvedMutations` |
| `activate_forwarding`, `emit_events` | **NOT REACHED** | trace ends at `signal_access` |
| journal ↔ receipt transaction correlation | **PASS for all 10** | `committedMutations[].transactionCorrelation == journalCorrelation` |
| Owner build identity | **PASS** `sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b` | every receipt `owner.buildIdentity` |
| independent PFCP proof of `create_user_plane` | **NOT CAPTURED** — capture window contains only PFCP Heartbeats (1/2), no N4 Session Establishment (50/51) | `pfcp-messages.tsv`, `pfcp-summary.txt` |
| independent network state | **NOT PROVEN** — `/pdu-info` pre==post, `pdu_state=inactive` (session never activated) | `pdu-info-pre.json`, `pdu-info-post.json` |
| real plugin ingress + Mock AMF `PostSmContexts` | **NOT RUN** | see below |

Machine-readable: `host-create-run.json` (`verdict`, `checks`, `committedMutations`,
`unresolvedMutations`, `providerInvocations`, `providerResponses`, `journalEntries`).

## Exact stop diagnosis

`host-create-run.json` → `phases.create.trace[-1]`:

```
signal_access  failed  RUNNER_MUTATION_UNKNOWN
  "the Owner outcome is UNKNOWN; the Run stops and must not be blindly retried or advanced"
```

The last dispatched mutation is the formal Procedure's `s10` step
(`SSM.SIGNAL_UE_AN`, provider callable `SSM.SIGNAL_UE_AN`). What the layers say:

1. **Host (journal)** — `cl-final-orig-11`, dispatch phase `attempted`,
   `capability=mas.ssm.ue.an.signal`, correlation
   `3d02da3e472ab802f5354e6e40e8bfeab9e7ce25c969a609aaaee3fbeebd2f9`.
2. **Provider** — the invoke observation is
   `{"code": "TIMEOUT", "httpStatus": 0, "outputs": {}}` with no Owner receipt in
   the response (`host-create-run.json` → `providerResponses["cl-final-orig-11"]`).
3. **Owner (durable receipt store, read directly)** — a receipt exists for the
   exact original invocation but it is **not terminal**:
   `phase=PREPARED`, `state=UNKNOWN`, `commit=null`, `terminalAt=null`
   (`owner-signal-receipt.json`). The Owner accepted the invocation and parked it
   awaiting the N1N2/`UpdateSMContext` continuation; nothing ever completed it.
4. **SMF log** at the same instant shows the Provider cancelling the orchestration
   stream: `RST_STREAM received: stream_id=21` and
   `on_stream_close_callback() failed (8:CANCEL)`
   (`smf-window-clean.txt`, 12/09 00:10:01.091). The Provider's hard call
   deadline fired while the Owner-side frame stayed parked.
5. **AMF log** contains **no** Namf N1N2 exchange for this Run; the Owner never
   terminalised the parked SIGNAL frame.

Mechanism missing (file:line):

* The Owner side parks the agent-step SIGNAL frame and waits for a continuation:
  lab SMF source `src/smf/sbi-path.c:324-347` (`namf_peer=agent_relay` N1N2
  branch) and `src/smf/mas/common/mas-orchestration-sbi.c` `arm_waiter` /
  `try_complete` (the parked orchestration frame is completed by an
  `UpdateSMContext` arriving at the Owner).
* The Host side has **no wait stage and no create continuation**: the Product
  `ProcedureRunner` executes action stages synchronously and a non-COMMITTED
  outcome is terminal (`src/ca_agent_next/runtime/procedure.py::_run_mutation_stage`
  → `ProcedureRunnerCode.MUTATION_UNKNOWN`); `AgentHost` only arms a waiting Run
  for Event types declared with the `.continuation` suffix and the plugin's
  declaration is `nsmf.update-sm-context.continuation` (an UpdateSMContext
  continuation resumes an `nsmf.update-sm-context` Run, not the create Run):
  `src/ca_agent_next/runtime/host_ingress.py` `_handle_new_event` /
  `_open_waiting_run` / `_continuable_event_types` (~lines 1044-1060, 1240-1248,
  1401-1448). `waiting_run_ids` is empty in this run.
* Therefore the create Run cannot suspend at `SIGNAL_UE_AN` and be resumed by the
  UpdateSMContext that would complete the Owner's parked frame; the Provider
  times out at 30 s (Provider hard `maxCallDurationMs`) and the Host stops.

## What is real vs adapted vs doubled

| piece | status |
|---|---|
| real `establish-pdu-session-mas` `/2` artifact (Compiler 3.0.0 output) | **real** (`artifact-sha256.txt`) |
| Host import/assurance/preflight, `ValidatedAssurance`, Catalog generation | **real** |
| real Provider v1 Runtime Bindings sidecar (owner 1.6.0, 22 bindings) | **real**, sha256 in `sidecar-sha256.txt` |
| real `ca-client-tools` Provider process (`provider serve`) and typed `hostInvocation` MAS dispatch | **real** (`provider-sha256.txt`, `provider-buildinfo.txt`); buildDigest in the Provider initialize frame recorded in `host-create-run.json` |
| `ActionBoundary` → `MutationGateway` → `InvocationJournal` → `ProviderOwnerEvidenceSource` | **real merged Host implementations** |
| real OpenAMSM 2.8.0 lab (SMF/UPF/AMF/SCP…), Owner receipts + commit proofs | **real**; owner build identity recomputed = pinned contract; 10 `COMMITTED` receipts + 1 `PREPARED/UNKNOWN` receipt |
| Procedure start node | **ADAPTED**: started at `validate_subscription` (first MUTATION), because the Host cannot feed the pre-mutation `decode_n1` READ its Host-owned private N1 material (see gaps) |
| compiled `inputs.*` operation arguments | **ADAPTED** (harness materialization; the Runner passes compiled argument expressions verbatim) |
| compiled `<node>.operation.output.*` operation arguments | **ADAPTED** (harness materialization from the real prior Owner outputs) |
| stage predicates | **HARNESS VALUE-BASED** (`HARNESS_VALUE_BASED`, receipt-gated); the compiled CEL is **not** executed — no product CEL runtime exists (SR-013 external) |
| `when` selection | **TEST DOUBLE** `TEST_DOUBLE_WHEN_RUNTIME` (no CEL executed) |
| selection model | **TEST DOUBLE** `DeterministicSelectionModel` |
| PFCP / `/pdu-info` proof | **not captured / not changed**; the `create_user_plane` commit is Owner-receipt-only in this evidence |

## Host product changes needed for this attempt (minimal, general, uncommitted)

Both are **business-agnostic compatibility seams ported from existing M2
evidence branches**, not Create/5GSM logic:

1. `src/ca_agent_next/plugins/provider_v2.py` — accept the **published Provider
   v2 catalog envelope** (backend ids in `supported`, descriptors in `bindings`).
   The `#221` head only accepted the legacy shape where `supported` holds
   descriptor objects, so every real Provider catalog was rejected with
   `PROVIDER_BINDING_CATALOG_INVALID: catalog descriptor must be an object`.
2. `src/ca_agent_next/runtime/demo_composition.py` — the existing
   `ProcedureRunner` supports an injectable `mutation_identity`, but
   `assemble_demo_path[_from_run]` hard-wired `DemoIdentitySource` (one Run
   correlation). The Owner receipt's `transaction.correlationId` is the
   per-mutation Provider idempotency-key prefix, so a multi-mutation Run can only
   resolve COMMITTED with a per-mutation identity correlation; the seam is now a
   pass-through option (same one the release slice uses). Without it, every
   mutation after the first is UNKNOWN (`OWNER_RECEIPT_IDENTITY_MISMATCH`).

## Verified Host gaps that block the full formal path / ingress path on this head

1. **No Host-owned observation material for a READ.** `decode_n1` is a READ
   whose input contract (`codec-nas-5gsm-decode-query:v3`) says the raw N1 is
   supplied only through the Host-private `n1_sm` argument/`n1Message` artifact
   slot. `#221` has no `observation_materials`/`artifact_inputs` plumbing:
   `src/ca_agent_next/runtime/host_ingress.py::_execute` calls
   `assemble_demo_path_from_run(...)` without any material argument, and
   `src/ca_agent_next/runtime/demo_composition.py::assemble_demo_path_from_run`
   has no such parameter. The formal start therefore cannot execute `decode_n1`
   against a real Provider on this head.
2. **`operation.arguments` are dispatched verbatim.** `_run_action_stage` does
   `arguments = dict(stage.arguments)` (`src/ca_agent_next/runtime/procedure.py`),
   so compiled `inputs.*` and `<node>.operation.output.*` expressions reach the
   Provider as literal strings unless a deployment adapter materializes them.
3. **Real plugin ingress**: `PluginManager` + real plugin + real Mock AMF
   `PostSmContexts` was **not run** in this attempt. The same `decode_n1` gap
   applies to the formal start; the time budget was spent on the real
   Provider/Owner path, which produced the stop diagnosis above. The Phase-1
   lab-free ingress evidence (54/64 checks) remains the only plugin-ingress
   evidence on this head.

## Evidence inventory

| file | content |
|---|---|
| `host-create-run.json` | admission, bindings, Provider deployment, full Runner trace, journal, per-mutation Provider request/response + Owner receipt/commit, committed/unresolved mutations, checks, verdict |
| `owner-receipts/`, `owner-receipts-index.txt` | the 10 COMMITTED receipts + the `cl-final-orig-11` PREPARED/UNKNOWN receipt, copied from the Owner durable store before shutdown |
| `owner-signal-receipt.json` | the parked SIGNAL invocation receipt, verbatim |
| `smf-window*.txt`, `smf-key-lines.txt`, `amf-window*.txt`, `upf-window*.txt` | lab log windows for the run and the stop (`RST_STREAM`/`CANCEL`) |
| `owner-stop-trace.txt` | timestamped stop excerpts |
| `pdu-info-{pre,post}.json`, `upf-metrics-{pre,post}.txt` | independent state (unchanged; session inactive) |
| `host-create-pfcp.pcap`, `pfcp-messages.tsv`, `pfcp-summary.txt`, `pfcp-detail.txt` | N4 capture; **heartbeats only**, no session establishment |
| `provider-sha256.txt`, `provider-buildinfo.txt`, `sidecar-sha256.txt`, `artifact-sha256.txt`, `owner-build-identity.txt`, `environment.txt`, `lab-pids.txt`, `smf-config-used.yaml` | pins |
| `receipts-before.txt`, `receipts-after.txt` | Owner receipt-store snapshot before/after (lab preserved) |
| `leftover-processes.txt`, `leftover-listeners.txt` | empty: lab stopped, config re-rendered, no leftovers |
| `SHA256SUMS` | digests of every evidence file |

## Pins

| item | value |
|---|---|
| Host branch/head | `feat/sr-010-create-ingress-e2e` @ `d63a168fc9e34e633b6c06070e2e03f4f59fc07c` + **uncommitted** scratch changes (`provider_v2.py`, `demo_composition.py`, `scripts/e2e/m2_host_create_live.py`) |
| real establish artifact | `.agent-tmp/skill-validation/artifacts/establish-pdu-session-mas/artifact` (digests in `artifact-sha256.txt`) |
| Provider binary | `/tmp/provider-live/ca-client-tools` sha256 `2179833e1270dba4cc447fcf58a2ff405f4871f2ff24430d2254ccc704c7972f` (`ca-client-tools dev`, buildDigest from its initialize frame) |
| Provider sidecar | `_wt-provider59/artifacts/issue58/sidecar160/runtime-bindings.yaml` (sha256 in `sidecar-sha256.txt`), owner contract 1.6.0, 22 bindings |
| Owner lab | `/tmp/env-main` OpenAMSM 2.8.0, patches `0001`,`0006`–`0024` (no `0025`); `patch_identity=5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b` |
| lab profile change | rendered `smf.mas.plan_provider: agent_step` + `mas_orchestration` (`namf_peer: amf`, token `change-me`, `sbi_public_base http://10.30.20.4:7777`) — lab deployment data only, recorded in `smf-config-used.yaml` |
| Owner receipt store | `/tmp/provider-live/receipts-live` (snapshotted before/after; copied receipts retained here) |

## Reproduce

```bash
# 1) start real lab (script is in the scratch worktree .agent-tmp; same steps as the
#    predecessor M2 lab script, plus the orchestration/agent_step render)
bash .agent-tmp/start-lab.sh
# 2) canonical run (real Provider + real Owner)
OUT=<evidence dir> bash .agent-tmp/run-create-final.sh
# 3) stop lab, restore rendered config, snapshots, digests
OUT=<evidence dir> bash .agent-tmp/finalize.sh
```

The driver is `scripts/e2e/m2_host_create_live.py` (run under WSL with the lab
Python because the Provider binary is an ELF; the repo/Windows venv is not used).

## What remains for a full Host-driven Create

1. Host-owned private observation material for READ bindings (`n1_sm`/`n1Message`
   → Provider artifact channel) so `decode_n1` can run against the real Provider.
2. Compiled argument-expression resolution (`inputs.*` and
   `<node>.operation.output.*`) as a product Runner feature (not a harness adapter).
3. A wait/continuation model for MUTATIONs: the create Run must arm a wait at
   `SSM.SIGNAL_UE_AN`, the Owner's parked orchestration frame must be completed by
   the real `UpdateSMContext`, and the continuation must resume the same Run
   (today only `*.continuation` Event types resume waiting Runs, and the create
   Event type has no such declaration in the frozen plugin manifest).
4. The real plugin ingress path: real plugin subprocess + Mock AMF
   `PostSmContexts` to the plugin's SBI listener, with the same Host runtime
   (blocked by 1 and 3 on this head).
5. A product CEL runtime for `when`/predicates (SR-013 external today).
6. Independent PFCP/N4 and `/pdu-info` proof of a completed create.
