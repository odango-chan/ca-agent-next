# SR-010 Stage M — ONE real-lab PDU session lifecycle (Create -> QoS Modify -> Release)

**Verdict: `PASS`** — one real OpenAMSM lab instance, one real PDU session
(`imsi-999700000000001`, PSI 6), one real Mock-AMF peer process, and three formal Compiler
`/2` Procedures driven through the real `ca-agent-next` Host runtime, the real
Provider and the real Owner.

Lifecycle driver: `scripts/e2e/run-lifecycle-full.sh`; the full trace is
`run.log` in this directory.

## Per-leg verdict table

| leg | procedure | driver | Host verdict | Owner evidence | independent N4/state | verdict |
| --- | --- | --- | --- | --- | --- | --- |
| Create | `establish-pdu-session-mas` via the real OpenAMSM plugin ingress | `m2_host_create_full.py` | `PASS` | 13/13 receipts TERMINAL/COMMITTED | PFCP 50/51 + `/pdu-info` active (PSI 6) | PASS |
| Modify | `modify-pdu-session-mas` (formal start; real bitrate-only 0xC9, no 5QI) | `m2_host_modify_live.py --facade-listen` | `PASS` | 1/1 receipt `sha256:544aa…dc03ab4c` TERMINAL/COMMITTED | PFCP 52/53 Update QER + `/pdu-info` GBR/MBR | PASS |
| Release | `release-pdu-session-mas` (real 0xD1 -> Owner build -> 0xD4 + N2 release response) | `m2_host_release_live.py` | `PASS` | 7/7 receipts TERMINAL/COMMITTED | PFCP 54/55 + UPF sessions 0 + `/pdu-info` empty + SM context removed | PASS |

Whole chain: **PASS** — exactly one lab
start/stop (`run.log`), one real Mock-AMF process kept alive across all three
legs, and the same PSI 6 / IPv4 10.45.0.2 session observed
from the create leg through the modify leg to the release leg.

## Key identifiers and digests

| item | value |
| --- | --- |
| Owner build identity | `sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b` (recomputed from `/home/z00587616/env-main`; patches 0001, 0006-0024) |
| Create committed sequence | validate_subscription, secondary_auth, create_context, register_uecm, create_policy, decide_anchor, allocate_address, update_policy, create_charging, create_user_plane, signal_access, activate_forwarding, emit_events |
| Create N1/N2 delivered by the Owner to the real AMF (Namf transfer) | N1 `sha256:509c74c7d0535f8be70796de67a106ab108d0585c81592aa2b76d48fac0a0ac6` (PDU_RES_SETUP_REQ, QFIs `AQ==`); N2 `sha256:1f6be7faa6b25990b49a84e1e40c5ecd16c8fb79eb49516bc034c99634fba1d3`; cause `N1_N2_TRANSFER_INITIATED` |
| Modify N1 0xC9 captured live from the real Mock AMF | `sha256:7624a030213c18c0186369ce0f6ec7c46eb728817cfa8e28bc722e6ad34e0284` (30 B, message type `0xc9`) |
| Same N1 in the real AMF peer ledger (`nsmf.ue_modify.request_sent.requestDigest`) | `sha256:7624a030213c18c0186369ce0f6ec7c46eb728817cfa8e28bc722e6ad34e0284` — **matches the Host-owned `n1Message` material** |
| Modify Host-owned N1 material sha256 | `sha256:7624a030213c18c0186369ce0f6ec7c46eb728817cfa8e28bc722e6ad34e0284` (30 B) |
| Modify Provider decode | status `SUCCESS`, `qualified=True`, message `PDU_SESSION_MODIFICATION_REQUEST`; corrected CA-SL gate `PASS` over 11 conditions |
| Modify Owner receipt | `sha256:544aa71e2b0e0154b7945f3339d888d2ea45054889dd9de03f20c7e8dc03ab4c` state `COMMITTED` commit `COMMITTED` originalInvocationId `mod-orig-20261209T060719Z-1` |
| Owner-built Modify Command observed by the real AMF | `sha256:ac7a0aebe72aed0f998a0a8cdf98315aeed765402c084717b3f3557be0b5c23b` (QFI 1 / 5QI 9) |
| Release N1 0xD1 (from the real AMF) | `sha256:f3a0b9e13ad3a5c5938d86ea40dc0efcffcf8e442b28765a96702ad1fb2d4175` (4 B) |
| N1 0xD4 Release Complete (from the real AMF) | `sha256:856c25fa2dbbee268d82ef1ea6aca122fcd74617279a0d9029844b53688981f7` (4 B) |
| N2 release response (from the real AMF/RAN side) | `sha256:6e340b9cffb37a989ca544e6bb780a2c78901d3fb33738768511a30617afa01d` (1 B) |
| Owner-built Release Command observed by the real AMF | N1 `sha256:32dbf03cd147740d5e754751dbcefb3028deb085ede07017bcd635c3a4ee10cb`, N2 `sha256:c555eab45d08845ae9f10d452a99bfcb06f74a50b988fe7e48dd323789b88ee3` (1 B) |
| Release Owner receipts | [{"capability": "mas.ssm.n1.release.build", "invocation": "rel-orig-20261209T060719Z-1", "receiptId": "sha256:56810adeb0ffe56726bc96f632947b38a1c9cfadaf1bbc24aa04e7af9efee259", "state": "COMMITTED"}, {"capability": "mas.ssm.n1.release.confirm.n1", "invocation": "rel-orig-20261209T060719Z-2", "receiptId": "sha256:be473faef3e53d4005c53d79515c3bf5ef7929e932fcaa05bb2e8fb7eacf0508", "state": "COMMITTED"}, {"capability": "mas.ssm.n1.release.confirm.n2", "invocation": "rel-orig-20261209T060719Z-3", "receiptId": "sha256:18a05a5bf2a680202c1e1b29593a702983189df6be143527dc8d2f4aa76e2040", "state": "COMMITTED"}, {"capability": "mas.pa.sm.policy.delete", "invocation": "rel-orig-20261209T060719Z-4", "receiptId": "sha256:4313673790ebdc8de0615bb4da63f3a79a4b280ff5ba389d2f8bed4c89502599", "state": "COMMITTED"}, {"capability": "mas.upn.up.session.delete", "invocation": "rel-orig-20261209T060719Z-5", "receiptId": "sha256:3b49d6878c81eea7d3ce859ea0907b6dc28bb79b10625f9e2e0d72d9e806a33a", "state": "COMMITTED"}, {"capability": "mas.se.release-event-marker.write", "invocation": "rel-orig-20261209T060719Z-6", "receiptId": "sha256:477ddf5d8ebd1c888fd7974a9ef96d43c973388f7a9e00efadfdf50d4c013452", "state": "COMMITTED"}, {"capability": "mas.sc.context.release", "invocation": "rel-orig-20261209T060719Z-7", "receiptId": "sha256:9806e091e58cc91c9540a913c6a855fbca5635b34787293ba02d783cdeccac90", "state": "COMMITTED"}] |
| PFCP message types decoded on `lo` from one capture | `[50, 51, 52, 53, 54, 55]` |
| Receipt files captured | 21 (create 13, modify 1, release 7) |

## Provenance (Issue #224)

The executed Host is the WSL Python process running the Head below; the PR head is
recorded as the review snapshot only and is never substituted for the executed head.

| item | value |
| --- | --- |
| Executed Host head | `96baab0614c5d9a1d3379f600b49c85badf3ad42` (`feat/sr-010-create-ingress-e2e`, checkout view `windows-git`) |
| Host HEAD (short) | `96baab0614c5…adf3ad42` |
| Host worktree | tracked-dirty entries `0`; archived patch `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (0 bytes) |
| Host runtime view | WSL git tracked-dirty `395`, EOL-only diff `True` (drvfs CRLF only, no content change) |
| Skill source | `odango-chan/ca-skills` PR #105 head `41c19872dbc93231bcd31df2e8a509f1eceaf21a` (OPEN/DRAFT (candidate, not a release)) |
| Compiler | `ca-skill-compiler` 3.0.0 commit `15935d345f153e7898a59089480131145109b27a`, binary sha256 `65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342` |
| Provider | commit `6ac964561406353e4699a0bb6213c998e37c7ea9`, binary sha256 `2179833e1270dba4cc447fcf58a2ff405f4871f2ff24430d2254ccc704c7972f` |
| Plugin | commit `c821f4e027a1ac0dff599367e0b694a577d8f25b`, binary sha256 `99ffa8973947153fab44e3b19c28f2a443e675ded3585d688f1e59714ff70d35`, manifest sha256 `caae76cb662520175a0b74b83bf2c6348972b22c4b14a69d99462042f03dba4b` |
| Mock AMF | commit `fb8aa523167df51deaa2980d8d0feadf1bfc2e62`, binary sha256 `31c059156ae34731f3f659bb6171035e01468f6f54a86486653ae88e23b3c99e` |
| Owner | build identity `sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b` (upstream tree `7dfe5a3db4d4bc920bfaa7b844b80336698f90f6c7086b060b93afa4c8556c8d`, 20 patches) |
| Provider sidecar | sha256 `bcd838a8e8b7e77de58a17cbd3435cc0be5b2ce72da4ae74be352453a817a3b3` |
| Provenance verdict | **COMPLETE** (none) |

| artifact | source tree digest | archived artifact tree digest | files | rebuild |
| --- | --- | --- | --- | --- |
| `establish-pdu-session-mas` | `28a67ae95882467c145b46dac2a6504a542cc4c0f742ee3af4285d9d43ea99da` | `8111befd28f697fd7d7ce96fd1592c174653f6a2089dc6e238d752485d0a7dae` | 7 | VERIFIED |
| `modify-pdu-session-mas` | `80df8ea1b642d30132155640d5748014d530df40c3140ce9db617849c9ea1c02` | `92358eb348f1c4db3ccb1c3cc6c16938a9d86d57b7dfcdf7505b7b825a607c10` | 8 | VERIFIED |
| `release-pdu-session-mas` | `4e4f71a729b8f50176005d9f07d8ef37702ce8f9c48903d4eef79e690edae730` | `667081b1ff1bfd1bfd44c71c8d48535db1dfff1a407f0031cbdc0093c4598d45` | 7 | VERIFIED |

Every value above is machine-checked in `provenance.json` and independently
re-verified (SHA256SUMS, archived artifact trees, decoded Compiler build inputs,
recomputed Owner identity) by `scripts/e2e/lab/verify-provenance.py`; the raw
output is `provenance/verification.txt`.

## Product-semantics status (Issues #222/#223/#225) — per dimension, never derived

The real business side effects are one dimension. Product `when`/predicate
execution, NAS Decode→Owner data consumption and real Plugin ingress for
Modify/Release are reported separately and are NOT implied by the PASS above.

| dimension | status | issue | basis |
| --- | --- | --- | --- |
| `business_side_effects` | **PASS** | #197 | One real PDU session through the real Provider and real owner-mas-1.6.0; owner receipts/commit proofs, N1/N2, PFCP and final cleanup are checked independently in this run JSON. |
| `product_predicate` | **BLOCKED** | #222 | when evaluator: TEST_DOUBLE_WHEN_RUNTIME (no CEL executed); predicate evaluator: HARNESS_VALUE_BASED (receipt-gated; compiled CEL not executed); create predicate calls: 0. The product CA-SL 1.6.0 CEL/G.4 runtime is not wired in the Next Python Host (AC-013-03 / Runtime /2 freeze), so this dimension is NOT proven even though the business side effects are real. |
| `decode_data_consumption` | **BLOCKED** | #223 | Modify owner QoS arguments still bind 'inputs.qosTarget' (owner_args_from_inputs=True); decode_n1 postcondition conditions ['direction_is_ue_to_network', 'header_present', 'header_psi_equals_pduSessionId', 'lifecycle_is_modify', 'messageType_is_modify_request', 'protocol_is_nas_5gsm', 'qualification_qualified_true', 'requestedQosFlows_present', 'requestedQosFlows_size_one', 'requestedQosHasUnauthorizedFiveQi_absent_or_false', 'status_is_success']; qos flow operation code gated=False. Decode->Owner value equality is not proven (Issue #223 contract decision pending); this dimension is separate from the business side effects. |
| `plugin_ingress` | **PARTIAL** | #225 | Create real plugin ingress=True; Modify real plugin ingress=False; Release real plugin ingress=False. Create enters through the real ca-openamsm-plugin SBI ingress; Modify/Release use the harness h2c UpdateSMContext facade, so complete Plugin ingress remains PARTIAL / NOT_RUN until the owning ingress is closed. |
| `provenance` | **PASS** | #224 | Skill source commit + per-file SHA-256, the three complete Compiler /2 artifact trees, Compiler identity/build command, executed Host head and worktree state, and Provider/Plugin/Mock AMF/Owner identities are captured and independently re-verified. Verdict: COMPLETE. PR head is not used as the executed Host head. |

## Independent state snapshots

| stage | `/pdu-info` | UPF sessions |
| --- | --- | --- |
| pre | `{"items": [], "pager": {"page": 0, "page_size": 100, "count": 0}}` | see `upf-metrics-pre.txt` |
| after create | QFI 1 / 5QI 9 / GBR None/None bps / MBR None/None bps; items 1 | see `upf-metrics-create-post.txt` |
| after modify | QFI 1 / 5QI 9 / GBR 200000/400000 bps / MBR 500000/1000000 bps; items 1 | see `upf-metrics-modify-post.txt` |
| after release | items 0: `{"items": [], "pager": {"page": 0, "page_size": 100, "count": 0}}` | `0` |

SMF session-removal log lines in the lifecycle window: `1`. PFCP/SMF/UPF
raw evidence: `pfcp-messages.tsv`, `pfcp-summary.txt`, `smf-window.txt`,
`upf-window.txt`, `smf-sessions-removed-count.txt`. (`amf-window.txt` is empty
because the lab AMF N1N2 role is played by the real Mock-AMF peer; its complete
exchange is in `mock-amf-result.json`.)

## Real AMF-side exchange (the one Mock-AMF peer process)

`mock-amf-result.json` is the peer's own final scenario ledger (prefixed by its
`MOCK_AMF_READY` banner line): scenario `sr010-create-full-1` status
`PASS`, 1 session(s) with final
state `RELEASED`, 7
UpdateSMContext requests and 41 recorded events (create /
modify 0xC9+command+0xCC+N2 modify rsp / release 0xD1+0xD4+N2 release rsp). The
N1 digests in that ledger are cross-checked against the Host-owned material and
the facade-captured bytes in `independent-verification.json`.

## What is real vs doubled

Real in this package: the OpenAMSM 2.8.0 lab (SMF/UPF/SCP/NRF/PCF and the other
NFs) built from the pinned source tree plus patches, with the pinned Owner build
identity; the one real Mock-AMF SBI peer process (PostSmContexts,
UpdateSMContext 0xC9/0xCC/0xD1/0xD4, Namf N1N2 receive); the prebuilt OpenAMSM
plugin and its SBI ingress/delivery; the Host `PluginManager`, `AgentHost`,
`SkillResolver`, `ProcedureRunner`, `ActionBoundary`, `MutationGateway`,
`InvocationJournal`; the typed stdio Provider with its Provider v1
runtime-binding sidecar; the real `owner-mas-1.6.0` callables, durable receipts
and commit proofs; N1/N2 bytes; PFCP; SMF/UPF state.

**Doubled / adapted (labelled; not product evidence):**
- create leg (`host-create-full-run.json` -> `testDoubles`): the `when` test
  double (`TEST_DOUBLE_WHEN_RUNTIME`), the deterministic selection model, the
  receipt-gated value-based predicate evaluator (compiled CEL not executed), the
  deployment `RunPolicy.response_for`, the permissive admission fixture and the
  SBI create early-ack/update relay.
- modify/release legs: the h2c `UpdateSMContext` facades
  (`m2_host_modify_live.py --facade-listen`, `m2_host_release_live.py`) are
  harness components that carry the real AMF's updates into the Host and return
  the transport statuses/the real Owner-built command; the procedure predicates
  are evaluated by the harness value-based evaluator over the compiled predicate
  id + argument expressions (the product CEL runtime is not available). The
  corrected modify decode gate is evaluated on the real Provider decode output
  and its 11 conditions are recorded in `decode-gate-evaluations.json`.
- **Not proven**: decode -> Owner value equality (CA-SL 1.6.0 CEL cannot express
  int <-> decimal-string or array-element equality); product CEL evaluation;
  complete real Modify/Release plugin ingress; publication/packaging of the
  Provider sidecar; Host-driven reconcile of an UNKNOWN occurrence.
  See `semantics-status.json` for the machine-readable per-dimension status and
  `docs/issue-222-product-cel-gap-20261209.md`,
  `docs/issue-223-decode-owner-contract-decision-20261209.md` and
  `docs/issue-225-update-sm-context-ingress-20261209.md` for the exact gaps.

## Reproduce

```bash
bash scripts/e2e/run-lifecycle-full.sh          # WSL: real ELF Provider + lab
# -> artifacts/acceptance/20261209-sr010-lifecycle-provenance/ (this directory)
```

Pins: `environment.txt`, `provider-sha256.txt`, `provider-buildinfo.txt`,
`mock-amf-sha256.txt`, `plugin-sha256.txt`, `sidecar-sha256.txt`,
`artifact-*-sha256.txt`, `owner-build-identity.txt`. Digests of every evidence
file are in `SHA256SUMS` (excluding itself and `run.log`). Issue #224 provenance
is in `provenance.json`, `semantics-status.json`,
`provenance/ARTIFACT-PROVENANCE.json`, the archived `provenance/artifacts/<skill>/`
trees and independently checked in `provenance/verification.txt`.

## Boundaries

No upstream source changes. No merge/ready/tag. Lab stopped, config restored,
no leftover processes/listeners (`leftover-processes.txt`,
`leftover-listeners.txt`, `restored-config-check.txt`). Existing Owner receipts
were snapshotted before the run (`receipts-before.txt`,
`receipts-before.sha256`); all new receipts are preserved byte-for-byte in
`owner-receipts/` plus `owner-receipts-sha256.txt`.
