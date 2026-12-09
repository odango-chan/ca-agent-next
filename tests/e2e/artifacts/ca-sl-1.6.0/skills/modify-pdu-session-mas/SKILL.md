---
name: modify-pdu-session-mas
description: Fulfil an admitted UE-requested PDU Session Modification through the published OpenAMSM SMF MAS 1.6.0 Owner QoS-delta capability.
---

# Modify PDU Session through the OpenAMSM SMF MAS (CA-SL 1.6.0)

**Language target:** `connectionagent.io/v1.6.0` only. There is no v1alpha5 compatibility
path, alias, fallback or migration. The former v1alpha5 source of this Skill is read-only
history under [`archive/v1alpha5/examples/skills/modify-pdu-session-mas/`](../../../archive/v1alpha5/examples/skills/modify-pdu-session-mas/SKILL.md).

## When to use

Use this Skill for one admitted **UE-requested PDU Session Modification**
(`event.type == "nsmf.update-sm-context"` with request kind `MODIFY`) of an existing
session. AMF-initiated and network-triggered modifications, Service Request activation,
session release and N2/N1 continuations of an earlier occurrence are out of scope and
must not be coerced into this Skill.

## Deterministic source of truth

The deterministic contract is this package's CA-SL 1.6.0 Assurance:
`assurance/contract.yaml`, `assurance/procedure.yaml`, `assurance/predicates.yaml` and the
Skill-owned `schemas/*.schema.yaml`. There is no transform script, no Python procedure and
no second Runtime: the Owner callable consumes the Host-normalized typed request directly.

## Business semantics

- The admitted request is gated on the public request fields only (SUPI, PDU Session ID,
  Host-classified entry kind). The raw N1 5GSM `0xC9` bytes are retained by the Host and
  are never Skill arguments.
- The published Provider v3.0.0 READ Capability `protocol.nas.5gsm.decode` decodes the
  retained N1 request. Admission is a strict qualification gate: `status == "SUCCESS"`,
  `qualification.qualified == true`, exactly one `requestedQosFlows` entry, non-`0xC9`,
  non-MODIFY or non-UE-to-network results fail closed.
- The 5GSM Header is mandatory: the decoded `header.pduSessionIdentity` must equal the
  SBI PDU Session ID. A missing header is a FAIL, not a pass.
- A Requested QoS that carries a 5QI parameter is **unqualified by design**. The Provider
  preserves that value only as `fiveQiWithoutAuthorization` and sets
  `requestedQosHasUnauthorizedFiveQi`; this Skill never reads
  `fiveQiWithoutAuthorization` and never forwards it as the Owner `five_qi`.
  `inputs.qosTarget.five_qi` is Host-supplied: its provenance and authorization are
  **outside this Skill and unverified** (in the evidenced M2 run it happened to equal the
  decoded unauthorized value, which is exactly why the value equality must not be assumed).
- BLOCKED (CA-SL 1.6.0 language/contract): the decoded integer QFI/GFBR/MFBR fields
  cannot be bound to, or field-by-field compared with, the Owner decimal-string
  parameters. The frozen CEL profile has no array element indexing (and no list macros),
  no int<->decimal-string conversion and no cross-type comparison; argument SourcePath
  cannot address `requestedQosFlows[0]`. The Owner mutation therefore still consumes the
  Host-normalized `inputs.qosTarget` values, and the admission gate never receives that
  target, so a *qualified* 0xC9 whose requested values differ from `inputs.qosTarget`
  would still reach the Owner call. This is **execution-path behavior only**;
  Decode-to-Operation semantic binding and the required value-equality gate are NOT
  claimed and NOT met. See "Decode semantic consumption" below for the exact minimal
  language extension required and for the resulting product consequence.

## Completion

Completion for this exact occurrence requires a final aggregate Postcondition PASS over:

1. the Owner applied result reporting the same target as the Host-normalized
   `inputs.qosTarget`, with `APPLIED` + N1/N2 dispatched or the authoritative `ALREADY`;
   and
2. the decode admission gate above.

The Postcondition compares the Owner result with `inputs.qosTarget` only. It does **not**
compare the decoded N1 requested QoS with either, because CA-SL 1.6.0 cannot express that
comparison (see the BLOCKED note). Completion must therefore not be read as
"decoded N1 == Owner execution parameters".

`PFCP_APPLIED_N1N2_FAILED`, a missing field, a different target or an unknown state cannot
satisfy completion. The final Postcondition PASS is the only route to `SUCCEEDED`.

## Failure and uncertainty

A proven business rejection fails closed. After the mutation may have been sent,
`OUTCOME_UNKNOWN` must not be treated as proof that it did not commit; the author route
key is preserved and fails closed to `FAILED` because the frozen Compiler `/2` Check
surface used for local evidence accepts only `SUCCEEDED` / `FAILED` invocation terminals.
The Skill never retries the mutation under a new identity and never invents an outcome.

## Qualification boundary

This is author source plus static Compiler Check/Build evidence only. It is **not**
Runtime, Owner, Provider, 5GC E2E or product qualification. The Host Context and Owner
Interface Packages used for local Compiler evidence are marked CANDIDATE where no
official 1.6.0 publication exists. See `docs/releases/ca-sl-1.6.0.md`.

## Decode semantic consumption (CA-SL 1.6.0)

Real 3GPP N1 (retained `0xC9`) → Provider Codec Decode (`protocol.nas.5gsm.decode`) →
business gate → Owner Receipt / Commit Proof.

| Decoded field | Source | Used by | Status |
| --- | --- | --- | --- |
| `protocol`, `status`, `messageType`, `lifecycle`, `direction` | N1 5GSM header | `pdu.modify.n1_request_admitted` | enforced (SUCCESS + message type/lifecycle/direction) |
| `qualification.qualified` | Provider Codec | `pdu.modify.n1_request_admitted` | enforced (must be true) |
| `header.pduSessionIdentity` | N1 5GSM header | `pdu.modify.n1_request_admitted` | enforced (present + equal to SBI PSI) |
| `projection.requestedQosFlows` (count) | N1 QoS flow descriptions | `pdu.modify.n1_request_admitted` | enforced (exactly one) |
| `projection.requestedQosHasUnauthorizedFiveQi` | N1 QoS flow descriptions | `pdu.modify.n1_request_admitted` | enforced (must be absent/false) |
| `projection.requestedQosFlows[0].qfi` / `gfbr*` / `mfbr*` | N1 QoS flow descriptions | — | **BLOCKED** (see below) |
| `projection.requestedQosFlows[0].fiveQiWithoutAuthorization` | N1 QoS flow descriptions | — | never consumed as authorized 5QI |

Minimal language/contract gaps blocking the required field-by-field binding (all verified
against Compiler `v3.0.0`):

1. No explicit int → decimal-string conversion (or cross-type comparison) in CA-SL 1.6.0
   expressions: `string(x)` / `int(x)` are rejected (`CEL_INVALID`) and int vs string
   `==` has no matching overload. The Owner QoS parameters are decimal strings.
2. No array element access: `_[_]` indexing is rejected by the checked CEL, no macros are
   allowed, and argument SourcePath cannot address `requestedQosFlows[0]` (an
   unsupported path silently becomes a string literal).
3. Compiler `3.0.0` does not parse or type-check Predicate `evaluator.expression` bodies
   (only evaluator shape), so a predicate cannot be statically proven; the local semantic
   tests evaluate the authored CEL with the reference `cel-python` runtime.

A compliant fix requires a CA-SL language/Profile extension (canonical decimal-string
projection or conversion + array element access + predicate expression compilation) or a
Provider/Owner contract change (the codec projects canonical decimal strings, or an
Owner callable exposes the normalized target). Neither is a Skill-only change; none was
made here.
