---
name: release-pdu-session-mas
description: Fulfil an admitted UE-requested PDU Session Release through the published OpenAMSM SMF MAS 1.6.0 Scheme C Owner transaction.
---

# Release PDU Session through the OpenAMSM SMF MAS (CA-SL 1.6.0)

**Language target:** `connectionagent.io/v1.6.0` only. There is no v1alpha5 compatibility
path, alias, fallback or migration. The former v1alpha5 source of this Skill is read-only
history under [`archive/v1alpha5/examples/skills/release-pdu-session-mas/`](../../../archive/v1alpha5/examples/skills/release-pdu-session-mas/SKILL.md).

## When to use

Use this Skill for one admitted **UE-requested PDU Session Release**
(`event.type == "nsmf.update-sm-context"` with request kind `RELEASE`, entry kind
`UE_INITIATED`, OpenAMSM trigger 2 = `UE_REQUESTED`). AMF-initiated `ReleaseSMContext`,
network-triggered release, session creation/modification and late N1/N2 continuations of an
earlier occurrence are out of scope and must be reported NOT_RUN / BLOCKED rather than
coerced into this Skill.

## Deterministic source of truth

The deterministic contract is this package's CA-SL 1.6.0 Assurance:
`assurance/contract.yaml`, `assurance/procedure.yaml`, `assurance/predicates.yaml` and the
Skill-owned `schemas/*.schema.yaml`. There is no Python procedure, no generated procedure
and no local Script in this package.

## Business semantics

- Admission is gated on public request fields only (SUPI, PDU Session ID, entry kind,
  numeric trigger, PTI). The raw retained N1 0xD1 bytes stay in Host-owned artifact slots.
- The published Provider v3.0.0 READ Capability `protocol.nas.5gsm.decode` confirms the
  retained N1 is the expected PDU Session Release Request for this PSI.
- The Owner `mas.ssm.n1.release.build` builds the N1 Release Command (0xD3) and the N2
  PDU Session Resource Release Command for the Host-private release transaction and
  generation. `build` is the single PTI binding occurrence.
- The published Provider v3.0.0 READ Capability `protocol.ngap.n2-sm-transfer.decode`
  independently confirms the built N2 transfer root is
  `PDUSessionResourceReleaseCommandTransfer` with info type `PDU_RES_REL_CMD`.
- `mas.ssm.n1.release.confirm.n1` and `mas.ssm.n1.release.confirm.n2` are both bound to the
  same build transaction / generation. The Skill does not fabricate confirmations and does
  not retry a mutation.
- Cleanup runs exactly once in the published Owner order: policy association delete,
  user-plane session delete, local release-event marker, then SM Context release/finalize.
  Charging delete is optional and is not a node; compensation/replan is not authored.

## Completion

Completion for this exact occurrence requires the final aggregate Postcondition PASS over:

1. the SM Context release result reports `RELEASING` and `user_plane_ready = "0"`, and
2. both N1 and N2 confirmations were accepted for the same build transaction.

The Skill never reports an unconfirmed release as `SUCCEEDED`. It does not claim the AMF or
UE observed the command, that PCF/UDM callbacks were delivered, or that user-plane traffic
ceased.

## Failure and uncertainty

A proven business rejection fails closed. A mutation whose outcome cannot be proven is
**not** proof that it did not commit; the exact `OUTCOME_UNKNOWN` / `UNKNOWN` author route
keys are preserved and fail closed to `FAILED` because the frozen Compiler `/2` Check
surface used for local evidence accepts only `SUCCEEDED` / `FAILED` invocation terminals.
The Skill never retries a mutation under a new identity.

## Qualification boundary

This is author source plus static Compiler Check/Build evidence only. It is **not**
Runtime, Owner, Provider, 5GC E2E or product qualification. The Host Context and Owner
Interface Packages used for local Compiler evidence are marked CANDIDATE where no official
1.6.0 publication exists. See `docs/releases/ca-sl-1.6.0.md`.

## Decode semantic consumption (CA-SL 1.6.0)

Real 3GPP N1 (retained `0xD1`) and the Owner-built N2 release command →
Provider Codec Decode → business gate → Owner Receipt / Commit Proof.

| Decoded field | Source | Used by | Status |
| --- | --- | --- | --- |
| `protocol`, `status`, `messageType`, `lifecycle`, `direction` | N1 5GSM header | `release.n1_request_admitted` | enforced (SUCCESS, release request, RELEASE, UE→network) |
| `qualification.qualified` | Provider Codec | `release.n1_request_admitted` | enforced (must be true) |
| `header.pduSessionIdentity` | N1 5GSM header | `release.n1_request_admitted` | enforced (present + equal to SBI PDU Session ID) |
| `header.procedureTransactionIdentity` (PTI) | N1 5GSM header | — | **BLOCKED**: decoded integer vs Owner decimal-string `pti`; no conversion / cross-type comparison, and SourcePath cannot bind the optional header |
| N2 `root`, `lifecycle`, `direction`, `status`, `qualification.qualified` | Owner-built N2 command | `release.n2_command_built` | enforced |
| N2 transaction identifiers (`psi`/`pti`/`release_txn`/`release_generation`) | — | — | **not provided by the N2 Codec Schema** (verified); the transaction ids exist only in the Owner build output and are carried into the confirm operations |

The `mas.ssm.n1.release.build` Owner input keeps `pti` from `inputs.pti`: because the
decoded integer PTI cannot be bound or strictly compared in CA-SL 1.6.0, the required
pre-build PTI consistency gate is **not expressible**. This is execution-path behavior
only; Decode-to-Operation PTI binding is NOT claimed. A compliant fix requires the same
language extension described in `modify-pdu-session-mas/SKILL.md` (canonical decimal
string projection/conversion, or an Owner/Provider contract change).
