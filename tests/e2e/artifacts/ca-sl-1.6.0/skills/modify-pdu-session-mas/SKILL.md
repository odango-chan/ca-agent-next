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
`assurance/contract.yaml`, `assurance/procedure.yaml`, `assurance/predicates.yaml`, the
Skill-owned `schemas/*.schema.yaml` and the single local transform script registered in
`scripts/manifest.yaml`. There is no Python procedure and no second Runtime.

## Business semantics

- The admitted request is gated on the public request fields only (SUPI, PDU Session ID,
  Host-classified entry kind). The raw N1 5GSM `0xC9` bytes are retained by the Host and
  are never Skill arguments.
- The published Provider v3.0.0 READ Capability `protocol.nas.5gsm.decode` decodes the
  retained N1 request. Non-`0xC9`, non-MODIFY, non-UE-to-network, `INVALID` or
  `UNSUPPORTED_MESSAGE` results fail closed.
- Exactly one requested QoS flow description is admitted. The Provider projection marks a
  Requested QoS that carries a 5QI parameter as not qualified by design; that value is
  preserved as `fiveQiWithoutAuthorization` and the Skill passes it as the requested
  `five_qi` for the Owner to validate against the authorized session state. The Skill
  never fabricates a 5QI or bitrate.
- The single local transform script deterministically normalizes the typed Provider
  projection into the exact flat decimal-string fields the Owner callable requires. It
  performs no I/O and no authorization decision.
- The Owner `mas.upn.up.qos.delta` mutation applies the requested QoS delta and reports
  `qos_delta_state`. Completion requires `APPLIED` with the N1/N2 dispatch fact, or the
  Owner's authoritative `ALREADY`, and the applied target must equal the decoded target
  field by field.

## Completion

Completion for this exact occurrence requires a final aggregate Postcondition PASS over:

1. the single decoded N1 target (`qfi`, `five_qi`, `gfbr_*`, `mfbr_*`), and
2. the Owner applied result reporting the same target, with `APPLIED` + N1/N2 dispatched
   or the authoritative `ALREADY`.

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
