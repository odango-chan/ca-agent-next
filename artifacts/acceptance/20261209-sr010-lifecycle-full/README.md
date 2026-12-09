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
| Modify | `modify-pdu-session-mas` (formal start; real bitrate-only 0xC9, no 5QI) | `m2_host_modify_live.py --facade-listen` | `PASS` | 1/1 receipt `sha256:1910d…20207208` TERMINAL/COMMITTED | PFCP 52/53 Update QER + `/pdu-info` GBR/MBR | PASS |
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
| Create N1/N2 delivered by the Owner to the real AMF (Namf transfer) | N1 `sha256:509c74c7d0535f8be70796de67a106ab108d0585c81592aa2b76d48fac0a0ac6` (PDU_RES_SETUP_REQ, QFIs `AQ==`); N2 `sha256:fb0957145b847aa8f9205f550b20599e18858716246d692c9b171814f5d82093`; cause `N1_N2_TRANSFER_INITIATED` |
| Modify N1 0xC9 captured live from the real Mock AMF | `sha256:7624a030213c18c0186369ce0f6ec7c46eb728817cfa8e28bc722e6ad34e0284` (30 B, message type `0xc9`) |
| Same N1 in the real AMF peer ledger (`nsmf.ue_modify.request_sent.requestDigest`) | `sha256:7624a030213c18c0186369ce0f6ec7c46eb728817cfa8e28bc722e6ad34e0284` — **matches the Host-owned `n1Message` material** |
| Modify Host-owned N1 material sha256 | `sha256:7624a030213c18c0186369ce0f6ec7c46eb728817cfa8e28bc722e6ad34e0284` (30 B) |
| Modify Provider decode | status `SUCCESS`, `qualified=True`, message `PDU_SESSION_MODIFICATION_REQUEST`; corrected CA-SL gate `PASS` over 11 conditions |
| Modify Owner receipt | `sha256:1910dd74fbda19b01465d3a6e1cf449e97322a400758af6698a0f1ee20207208` state `COMMITTED` commit `COMMITTED` originalInvocationId `mod-orig-20261209T030134Z-1` |
| Owner-built Modify Command observed by the real AMF | `sha256:ac7a0aebe72aed0f998a0a8cdf98315aeed765402c084717b3f3557be0b5c23b` (QFI 1 / 5QI 9) |
| Release N1 0xD1 (from the real AMF) | `sha256:f3a0b9e13ad3a5c5938d86ea40dc0efcffcf8e442b28765a96702ad1fb2d4175` (4 B) |
| N1 0xD4 Release Complete (from the real AMF) | `sha256:856c25fa2dbbee268d82ef1ea6aca122fcd74617279a0d9029844b53688981f7` (4 B) |
| N2 release response (from the real AMF/RAN side) | `sha256:6e340b9cffb37a989ca544e6bb780a2c78901d3fb33738768511a30617afa01d` (1 B) |
| Owner-built Release Command observed by the real AMF | N1 `sha256:32dbf03cd147740d5e754751dbcefb3028deb085ede07017bcd635c3a4ee10cb`, N2 `sha256:c555eab45d08845ae9f10d452a99bfcb06f74a50b988fe7e48dd323789b88ee3` (1 B) |
| Release Owner receipts | [{"capability": "mas.ssm.n1.release.build", "invocation": "rel-orig-20261209T030134Z-1", "receiptId": "sha256:098e6b1e5a5ec3dcd8f83fcb38fcb8121a143a95c036a9703edbe4df9cf168ae", "state": "COMMITTED"}, {"capability": "mas.ssm.n1.release.confirm.n1", "invocation": "rel-orig-20261209T030134Z-2", "receiptId": "sha256:6043a0de4bfea1e2d6a8838e799c92f2263e9fd55f13e3640c6d16bd3e6195b6", "state": "COMMITTED"}, {"capability": "mas.ssm.n1.release.confirm.n2", "invocation": "rel-orig-20261209T030134Z-3", "receiptId": "sha256:24ce72dbebc5605e45822d32771684925dab5d345314e88b2db714e23599ee0c", "state": "COMMITTED"}, {"capability": "mas.pa.sm.policy.delete", "invocation": "rel-orig-20261209T030134Z-4", "receiptId": "sha256:262507d65178ddf781e2ba6174920d0ee6fbcadc3b7f1080095cdfb72d745d23", "state": "COMMITTED"}, {"capability": "mas.upn.up.session.delete", "invocation": "rel-orig-20261209T030134Z-5", "receiptId": "sha256:837b4eba78017b6765b8120d468deeb0d356fc041b7126c36a1be0176d27e653", "state": "COMMITTED"}, {"capability": "mas.se.release-event-marker.write", "invocation": "rel-orig-20261209T030134Z-6", "receiptId": "sha256:fd8d3df5064d7728ef1cea2e836e58ec3ae99e65bebfb3cf71a83836485ff894", "state": "COMMITTED"}, {"capability": "mas.sc.context.release", "invocation": "rel-orig-20261209T030134Z-7", "receiptId": "sha256:7fd7be7f18721a9d1248643409a95813dce038ff3bf3e4d77d9313d8fce24832", "state": "COMMITTED"}] |
| PFCP message types decoded on `lo` from one capture | `[50, 51, 52, 53, 54, 55]` |
| Receipt files captured | 21 (create 13, modify 1, release 7) |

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
  publication/packaging of the Provider sidecar; Host-driven reconcile of an
  UNKNOWN occurrence.

## Reproduce

```bash
bash scripts/e2e/run-lifecycle-full.sh          # WSL: real ELF Provider + lab
# -> artifacts/acceptance/20261209-sr010-lifecycle-full/ (this directory)
```

Pins: `environment.txt`, `provider-sha256.txt`, `provider-buildinfo.txt`,
`mock-amf-sha256.txt`, `plugin-sha256.txt`, `sidecar-sha256.txt`,
`artifact-*-sha256.txt`, `owner-build-identity.txt`. Digests of every evidence
file are in `SHA256SUMS` (excluding itself and `run.log`).

## Boundaries

No upstream source changes. No merge/ready/tag. Lab stopped, config restored,
no leftover processes/listeners (`leftover-processes.txt`,
`leftover-listeners.txt`, `restored-config-check.txt`). Existing Owner receipts
were snapshotted before the run (`receipts-before.txt`,
`receipts-before.sha256`); all new receipts are preserved byte-for-byte in
`owner-receipts/` plus `owner-receipts-sha256.txt`.
