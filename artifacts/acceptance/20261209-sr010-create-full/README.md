# M2 Host-driven PDU Session Create through the OpenAMSM plugin ingress — COMPLETE

Real lab run `2026-12-08T18:56:43Z` (WSL2). **Verdict: `M2_HOST_CREATE_FULL__13_OF_13_COMMITTED`.**

This is the run that closes the create leg of the Goal: the real Host runtime ingests a real
Nsmf `PostSmContexts` through the merged OpenAMSM plugin, executes the **formal** Compiler `/2`
`establish-pdu-session-mas` Procedure end to end — including the parked `SSM.SIGNAL_UE_AN`
frame resumed by the real AMF `UpdateSMContext` continuation — and gets **13/13 real Owner
receipts COMMITTED**, a real N4 Session Establishment and a real active PDU session.

## Topology / pins

| item | value |
| --- | --- |
| Plugin | `ca-openamsm-plugin` prebuilt package, binary sha256 `0da15d89…` (Go 1.26.8, deps `ca-client-tools v1.3.0`), manifest sha256 `caae76cb…` — see `plugin-sha256.txt` |
| Provider | PR #59 build, sha256 in `provider-sha256.txt`; all 21+2 callables `READY` |
| Owner | real OpenAMSM 2.8.0 lab, `owner.buildIdentity=sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b` (matches owner-mas-1.6.0) |
| Mock AMF | `env-5gc-sim@fb8aa523` build, sha256 `mock-amf-sha256.txt`; `namf-comm` accepted `200 N1_N2_TRANSFER_INITIATED` |
| Host artifact | real Compiler `/2` establish artifact (`artifact-sha256.txt`), admitted through the real import/assurance path (admission is a **labelled synthetic** admission — see doubles) |
| Session | `imsi-999700000000001`, PSI 6, DNN internet, S-NSSAI 1/000001 |

## Verdict table

| # | check | result |
| --- | --- | --- |
| 1 | plugin process reaches READY through the real `PluginManager` (real manifest + `event.ingress`/`event.delivery`) | PASS |
| 2 | real Mock AMF `PostSmContexts` (multipart JSON + unified-Codec N1 `0xC1`, 8 bytes sha256 `95d8896d…`) accepted by the plugin's h2c SBI listener | PASS |
| 3 | plugin emits `nsmf.create-sm-context`, Host validates/imports the N1 artifact into the one `ArtifactStore`, `AgentHost` resolves the real establish Skill | PASS (`ingressRecordsFinal`) |
| 4 | formal Procedure starts at `admit_request`; `decode_n1` dispatches to the real Provider with the Host-owned N1 material (no start-node slice) | PASS |
| 5 | 13 MUTATION journals PREPARED→ATTEMPTED→COMMITTED, each receipt `phase=TERMINAL`, `state=COMMITTED`, `commit.commitState=COMMITTED`, pinned build identity, `transaction.correlationId` == journal correlation | **13/13 PASS** |
| 6 | parked `SSM.SIGNAL_UE_AN` (Owner PREPARED) resumed by the real AMF `UpdateSMContext` continuation and terminalised COMMITTED | PASS (receipt `sha256:df120aa5…`) |
| 7 | real Namf N1N2 transfer accepted by Mock AMF: N1 64 B `509c74c7…`, N2 47 B `b777694f…`, NGAP `PDU_RES_SETUP_REQ`, UPF TEID 27787 @ 10.30.20.7 | PASS |
| 8 | PFCP N4: Session Establishment Request/Response (50/51) + modification (52/53) | PASS (`pfcp-messages.tsv`) |
| 9 | SMF/UPF state: `/pdu-info` pre empty → post active session PSI 6, IPv4 10.45.0.2, IPv6 2001:db8:cafe::2, QFI 1 / 5QI 9, N3 TEIDs, `pdu_state=active`; UPF session | PASS (`pdu-info-*.json`, `upf-metrics-*.txt`) |
| 10 | Host Run verdict `PASS`, `failedChecks=[]`, `committedCount=13`, `journalEntries=13`, `mockAmfExit=0` | PASS (`host-create-full.stdout.json`) |

Committed sequence: `validate_subscription`, `secondary_auth`, `create_context`, `register_uecm`,
`create_policy`, `decide_anchor`, `allocate_address`, `update_policy`, `create_charging`,
`create_user_plane`, **`signal_access`**, `activate_forwarding`, `emit_events`
(each with its receipt id in `host-create-full-run.json.committedMutations`).

## What is real vs adapted vs doubled (from `testDoubles` + `procedureAdapters`)

Real: the plugin process and its SBI ingress/delivery, manifest/schema validation, the
`ArtifactStore` import, `SkillResolver`, `ProcedureRunner`, `ActionBoundary`,
`MutationGateway`, `InvocationJournal`, the typed Provider transport, the real
`owner-mas-1.6.0` callables, the Owner receipts and commit proofs, the parked-receipt
continuation, N1/N2 bytes, PFCP, SMF/UPF state, Mock AMF.

**Doubled / adapted (labelled, not to be counted as product evidence):**
`whenEvaluator` = `TEST_DOUBLE_WHEN_RUNTIME` (no CEL executed); `selectionModel` =
`DeterministicSelectionModel`; `predicates` = `HARNESS_VALUE_BASED` (receipt-gated, compiled
CEL not executed); `responseProjection` = deployment `RunPolicy.response_for` (the Owner
receipt schema carries no SBI body); `admission` = fixture-permissive manifest schema +
installed packages synthesized from the artifact's own `dependencyClosure` + synthetic
`SKILL.md`; `sbiGateway` = deployment adapter (create early-ack + update relay);
`argumentMaterialization` = harness adapter (`inputs.*` static + `<node>.operation.output.*`
from real prior Owner responses); `ownerOutputEvidence` = real Owner context read.

## Reproduce

Driver `scripts/e2e/m2_host_create_full.py` (see its `--help`); lab start/stop and pins are in
`environment.txt`, `lab-pids.txt`, `smf-config-used.yaml`, `mock-amf-sha256.txt`; the previous
partial run and its stop diagnosis are in `../20261209-sr010-create-real-lab/`.

## Boundaries

No upstream changes; no merge/ready/tag. Lab stopped, config restored, no leftover processes or
listeners (`leftover-*.txt`, `restored-config-check.txt`). 13 new Owner receipts were produced
(`receipts-new-count.txt`); the pre-existing receipts are untouched and hashed in
`receipts-before.txt`/`receipts-after.txt` + `owner-receipts-sha256.txt`.
