# M2 round-5 — Host-driven formal RELEASE Procedure, real Host → Provider → Owner

**Verdict: PASS** — the complete formal CA-SL 1.6.0 `release-pdu-session-mas`
Procedure (11 nodes) runs on the real Host runtime from its formal `start` to
`goal-pass`/`SUCCEEDED`, driven across the real AMF-side events, with **all seven
Owner mutations executed by the real Provider against the real OpenAMSM and each
receipt `phase=TERMINAL`, `state=COMMITTED`, `commit.commitState=COMMITTED`**.

```
Mock AMF (real AMF-side peer)
  ──UpdateSMContext(0xD1 Release Request)──▶ harness h2c facade ─▶ Host Procedure
        admit_request (predicate on real Run Context)              PASS
        decode_n1 (REAL Provider READ over the real 0xD1 bytes)    SUCCEEDED
        decode_n1 postcondition                                    PASS
        build_command (REAL Owner SSM.BUILD_RELEASE_COMMAND;
           Owner builds N1 Release Command 0xD3 + N2 PDU_RES_REL_CMD)
        decode_n2_command (REAL Provider READ over the built N2)   SUCCEEDED
        decode_n2_command postcondition                            PASS
  ◀── facade returns the REAL built N1/N2 command ───────────────────────────
  ──UpdateSMContext(0xD4 Release Complete)──▶ facade ─▶ Host
        confirm_n1 (REAL Owner)                                    SUCCEEDED / COMMITTED
  ──UpdateSMContext(N2 Release Response)────▶ facade ─▶ Host
        confirm_n2          REAL Owner                             SUCCEEDED / COMMITTED
        delete_policy       REAL Owner PA.DELETE_SM_POLICY_C       COMMITTED (PCF_TRANSACTION)
        delete_user_plane   REAL Owner UPN.DELETE_UP_SESSION       COMMITTED (PFCP_DELETE)
        emit_release_event  REAL Owner SE.EMIT_RELEASE_EVENT_C     COMMITTED (LOCAL_MARKER)
        release_context     REAL Owner SC.RELEASE_SM_CONTEXT_C     COMMITTED (LOCAL_STATE)
        release_context postcondition                              goal-pass
```

The h2c Nsmf UpdateSMContext facade is a **harness component**, not product
code and not a second runtime: it only carries the real Mock AMF exchange into
the Host Procedure (one HTTP request = one real event) and returns the Owner-
built command. The Host never calls the Owner directly; every Owner invoke is
the one the Provider makes through its typed MAS binding.

## Verdict table

| stage | result | evidence |
|---|---|---|
| formal release artifact imported (importer + `/2` layout + assurance + preflight) | **PASS** | `release-host-run.json` → `import` |
| published v1 sidecar (22 bindings) verified for the 7 mutation capabilities | **PASS** | `bindings`, `sidecar-sha256.txt` |
| Provider process: 7 MUTATION + 2 READ bindings READY, artifact channel live | **PASS** | `provider` |
| `admit_request` predicate on the real Run Context | **PASS** | trace `release-request` |
| `decode_n1` REAL Provider READ over the real N1 0xD1 | **PASS** | `decode.n1` |
| `build_command` REAL Owner build (N1 0xD3 + N2 command) | **PASS / COMMITTED** | mutation 1 |
| `decode_n2_command` REAL Provider READ over the Owner-built N2 | **PASS** | `decode.n2Command` |
| `confirm_n1` / `confirm_n2` after the real 0xD4 / N2 release response | **PASS / COMMITTED** | mutations 2–3 |
| `delete_policy` / `delete_user_plane` / `emit_release_event` / `release_context` | **PASS / COMMITTED** | mutations 4–7 |
| Host journal: exactly 7 mutation entries, READs not journaled | **PASS** | `journalEntries`, `checks` |
| Host gateway `MUTATION_COMMITTED` per mutation, Runner terminal `goal-pass` | **PASS** | trace, `checks` (10/10) |
| independent durability: each of the 7 Owner receipts read directly matches the Host receipt | **PASS** | `owner-receipts-direct.json` |
| independent PFCP Session Deletion 54/55 | **PASS** | `pfcp-delete-summary.txt` |
| independent SMF session removed / `/pdu-info` empty / UPF sessions 0 | **PASS** | `pdu-info-post.json`, `smf-*`, `upf-metrics-post.txt` |
| Host-driven Create / Modify | **N/A this round** | proven in #219 / round-4 evidence |

Machine-readable: `release-host-run.json` (`verdict`, `checks`), 
`independent-verification.json` (`verdict`, `checks`).

## Per-mutation receipts (real Owner receipts, through the real Provider)

| # | capability | callable | originalInvocationId | receiptId | phase/state | commitState | commitBasis |
|---|---|---|---|---|---|---|---|
| 1 | `mas.ssm.n1.release.build` | `SSM.BUILD_RELEASE_COMMAND` | `demo-orig-1` | `sha256:ea9733fb…b368e7ca` | TERMINAL / COMMITTED | COMMITTED | LOCAL_STATE |
| 2 | `mas.ssm.n1.release.confirm.n1` | `SSM.RELEASE_CONFIRM_N1` | `demo-orig-2` | `sha256:5bb513db…4835e866` | TERMINAL / COMMITTED | COMMITTED | LOCAL_STATE |
| 3 | `mas.ssm.n1.release.confirm.n2` | `SSM.RELEASE_CONFIRM_N2` | `demo-orig-3` | `sha256:8f391b97…3f84cd7a` | TERMINAL / COMMITTED | COMMITTED | LOCAL_STATE |
| 4 | `mas.pa.sm.policy.delete` | `PA.DELETE_SM_POLICY_C` | `demo-orig-4` | `sha256:25896b1f…322df74f` | TERMINAL / COMMITTED | COMMITTED | PCF_TRANSACTION |
| 5 | `mas.upn.up.session.delete` | `UPN.DELETE_UP_SESSION` | `demo-orig-5` | `sha256:41200d96…66fb2f122` | TERMINAL / COMMITTED | COMMITTED | PFCP_DELETE |
| 6 | `mas.se.release-event-marker.write` | `SE.EMIT_RELEASE_EVENT_C` | `demo-orig-6` | `sha256:8fc82d48…775bfad5` | TERMINAL / COMMITTED | COMMITTED | LOCAL_MARKER |
| 7 | `mas.sc.context.release` | `SC.RELEASE_SM_CONTEXT_C` | `demo-orig-7` | `sha256:cd60b092…5aa2182` | TERMINAL / COMMITTED | COMMITTED | LOCAL_STATE |

Every receipt also carries `owner.buildIdentity=sha256:5837a9a0…` (the pinned
owner-mas-1.6.0 contract value), `owner.deploymentId=urn:connectionagent:deployment:ac-lab`,
`owner.instanceId=urn:openamsm:owner-instance:smf-local-wsl`, and the
Owner-observable transaction correlation (the 63-char Owner echo of that
mutation's Provider idempotency key). The Host journal records exactly that
correlation per mutation, so the `receipt scope/transaction identity` check in
`OwnerOutcomeCoordinator` passes on real bytes for all seven.

## Real bytes (all captured from the wire / Owner, never synthesized)

| item | bytes | hex | sha256 |
|---|---|---|---|
| N1 Release Request 0xD1 (from Mock AMF) | 4 | `2e0601d1` | `f3a0b9e1…d4175` (matches Mock AMF `releaseRequestDigest`) |
| N1 Release Command 0xD3 (Owner build output) | 4 | `2e0601d324` | `sha256:32dbf03c…ee10cb` (Mock AMF `releaseCommandDigest`) |
| N2 PDU_RES_REL_CMD (Owner build output) | 1 | `10` | `sha256:c555eab4…88ee3` (Mock AMF `releaseN2CommandDigest`) |
| N1 Release Complete 0xD4 (from Mock AMF) | 4 | `2e0601d4` | `856c25fa…8981f7` |
| N2 Release Response (from Mock AMF/RAN side) | 1 | `00` | `6e340b9c…afa01d` |

Provider-visible requests (recorded, not re-shaped): `decode_n1` received only
`{"n1_sm":{"artifactRef":"art_…"}}` with the Host-staged 4-byte 0xD1; the Provider
GET the artifact over `ca-host.artifact-store/v2` and decoded it
(`PDU_SESSION_RELEASE_REQUEST`, PSI 6, PTI 1, `rawLength=4`, `status=SUCCESS`).
`decode_n2_command` received `n2_root=PDUSessionResourceReleaseCommandTransfer`
plus the Host-staged Owner-built N2 bytes and decoded `NGAP_N2_SM_TRANSFER`
(`rawLength=1`, `status=SUCCESS`). The N2 decode is a READ; it is not journaled.

## Independent network proof

* PFCP on `lo`: `Session Deletion Request (54)` with the establishment/case
  SEID and `Session Deletion Response (55)`, `Cause=Request accepted`, including
  the Usage Report (see `pfcp-delete.txt` / `pfcp-delete-summary.txt`).
* UPF `fivegs_upffunction_upf_sessionnbr 0`.
* SMF: `[Removed] Number of SMF-Sessions is now 0` (count ≥1 in
  `smf-sessions-removed-count.txt`).
* `/pdu-info` after release: `{"items":[],"pager":{…"count":0}}` — SM context gone.
* Mock AMF scenario status `PASS`; session state `RELEASED` in
  `mock-amf-result.json`.

## Host-side product changes in this PR (minimal, real, tested)

1. **`ProcedureRunner(argument_binder=…)`** — the formal `/2` release Procedure
   declares cross-stage argument expressions (`inputs.*`,
   `<node>.operation.output.<field>`). The composition root supplies a binder
   that resolves them against the admitted Run Context and the observations
   already recorded in the cursor, and injects **Host-private arguments**
   (`release_txn` for `r-build`) that no Skill/LLM/caller can author. Without a
   binder the compiled arguments stay literal (unchanged behavior).
2. **Dynamic observation materials** — `observation_materials` entries may be
   callables receiving the cursor observations, so the N2 codec READ gets the
   real bytes the previous Owner mutation just built. Static mapping behavior is
   unchanged.
3. **`assemble_demo_path(..., mutation_identity=…)`** — a composition-root seam
   for the per-mutation identity; needed because one release Run contains seven
   mutations, each with its own Owner-observable transaction correlation and the
   Owner-published release generation. The default Demo identity is unchanged.
4. The Host-owned artifact-input path added in round 4 is reused unchanged for
   both codec READs (`n1Message` / `n2Message` slots); MUTATION dispatches may
   not carry artifact inputs.

Tests: `tests/test_release_argument_binding.py` (5 tests: binder resolution +
private injection, literal fallback, dynamic material, invalid material, custom
identity controls the journal transaction). Affected modules gate: see
`run.log`/PR comment.

Harness (not product): the h2c UpdateSMContext facade, the fresh-SCP step (the
relay keeps a pooled HTTP/2 connection to the killed NW-Agent endpoint; SCP is
restarted and given time to re-establish its PCF client before the release
barrier), the private-argument values, and the value-based predicate evaluator
(SR-013 CEL runtime remains external). No fake receipt, byte or predicate is
produced; the receipt/commit bytes in this directory come from the real Owner.

## Pins / environment

| item | value |
|---|---|
| Host branch / base | PR #219 branch, base PR #217 head `852d01c1…` |
| Release artifact | ca-skill-compiler v3.0.0 `/2` output `release-pdu-session-mas`, manifest sha256 `3725e95f83f51553a96f5ab51ef570796f1afd29c1d4da2b5ddc02ba25a188d4`, committed under `tests/e2e/artifacts/ca-sl-1.6.0/release-pdu-session-mas/` with `PROVENANCE.md` + `SHA256SUMS.txt` |
| Skill source | ca-skills PR #105 head `ca1fe1c8…`, `skills/release-pdu-session-mas/SKILL.md` |
| Provider | PR #59 build sha256 `a3409607…efbc46` (`provider serve`), catalog v3 |
| Provider sidecar | `bcd838a8…a817a3b3` (22 bindings), vendored |
| Owner | real OpenAMSM 2.8.0 lab, patches `0001`,`0006`–`0024` (no `0025`), build identity `sha256:5837a9a0…fe35b`, `OPENAMSM_MAS_RECEIPT_DIR` + real receipts |
| Mock AMF | `/tmp/m1-20261208/evidence/run-02/tools/mock-amf-linux`, scenario `mock-amf-release-hold.yaml` (copied) |
| Lab | `env-openamsm` local profile; SMF 10.30.20.4, UPF 10.30.20.7, SCP 10.30.20.200; Scheme C for establishment, Host facade for the release exchange |

## Reproduce

```bash
cd /mnt/c/.../_wt-m2-e2e
bash scripts/e2e/run-m2-release.sh       # WSL: Provider ELF + lab loopback
# -> artifacts/acceptance/20261208-m2-host-release/ (this directory)
```

Driver: `scripts/e2e/m2_host_release_live.py`; lab/NW-Agent prerequisites:
`scripts/e2e/lab/establish-scheme-c-hold.sh`, `patch-smf-scheme-c.py`,
`patch-smf-trace-debug.py`, `compute-owner-identity.sh`. Unit gates use the
Windows repo venv (`PYTHONPATH=src;.;tests`).

## What is NOT proven / boundaries

* Host-driven Create and Modify are proven in the round-4 evidence
  (`artifacts/acceptance/20261208-m2-host-owner/`); this directory covers Release.
* Publication/release packaging of the Provider v1 sidecar (PR #59 output is not
  a released Provider asset).
* Host-driven reconcile of an UNKNOWN occurrence.
* SR-013 CEL predicate runtime (external); the E2E uses the documented
  value-based evaluator over the compiled predicate arguments, fail-closed.
* Provider packaged `v3.0.0` binary: the tested Provider is the PR #59 source
  build (`initialize` reports `1.1.0-dev`; release stamps `3.0.0` via ldflags).
* The h2c UpdateSMContext facade and the fresh-SCP step are harness components
  for this E2E, not shipped product.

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
| `release-host-run.json` | import/assurance/preflight, bindings, Provider deployment, full Procedure trace across the three real events, per-mutation Provider requests/responses, all 7 receipts+commits, N1/N2 bytes + digests, decode request/response, checks, verdict |
| `independent-verification.json` | checks from Owner/PFCP/SMF/UPF evidence (not the Host decision) |
| `owner-receipts-direct.json`, `owner-receipt-*.json` | durable Owner receipts read directly from the Owner, one per mutation |
| `release-pfcp.pcap`, `pfcp-delete.txt`, `pfcp-delete-summary.txt`, `pfcp-messages.tsv` | N4 capture + decoded Session Deletion 54/55 |
| `pdu-info-{at-barrier,pre,post}.json`, `upf-metrics-*.txt`, `smf-metrics-post.txt`, `smf-window.txt`, `smf-key-lines.txt`, `smf-sessions-removed-count.txt` | independent SMF/UPF state |
| `mock-amf.log`, `mock-amf-result.json`, `mock-amf-scenario.yaml`, `session-at-barrier.json` | real AMF-side exchange and its digests |
| `mas-trace.jsonl`, `smf-config-used.yaml`, `smf-baseline.yaml`, `owner-process-environment.txt`, `owner-build-identity.txt`, `provider-sha256.txt`, `provider-buildinfo.txt`, `sidecar-sha256.txt`, `artifacts-sha256-check.txt`, `environment.txt`, `run.log`, `run-outcome.txt` | pins, lab identity, artifact digest verification |
| `SHA256SUMS` | digests of every evidence file except itself and `run.log` |
