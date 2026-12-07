# 上游观察：SMF 构建的下行 N1 IEI 字段赋值

> 文档版本：1.0.0
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：不声明该观察已被上游确认或修复；不构成 OpenAMSM 缺陷定论；不修改上游源码

Discovered while integrating a real CA-SL 1.6.0 Host against a real OpenAMSM 5GC
(`env-openamsm` pinned to OpenAMSM 2.8.0, `upstreamTreeSha256 7dfe5a3d…`).
This is reported as an observation for the upstream owners; **no upstream file was
modified** in this work.

### Summary

`gsm_build_pdu_session_establishment_accept()` writes the SSC mode into the
**IE Type** nibble of the *Selected PDU session type* IE. The NAS encoder copies
the struct verbatim (`memcpy`), so the emitted octet carries an invalid IEI
instead of `0x9`.

### Location

`src/smf/gsm-build.c:137-138`

```c
selected_pdu_session_type->type  = sess->session.ssc_mode;
selected_pdu_session_type->value = sess->session.session_type;
```

### Why this is wrong

The IE is declared as `O TV 1` (24.501 §9.11.4.11):

```c
/* lib/nas/5gs/types.h */
typedef struct ogs_nas_pdu_session_type_s {
    ED3(uint8_t type:4;,      /* IE Type: must be the IEI (0x9) */
        uint8_t spare:1;,
        uint8_t value:3;)     /* PDU session type: 1=IPv4, 2=IPv6, 3=IPv4v6 … */
} __attribute__ ((packed)) ogs_nas_pdu_session_type_t;
```

`type` is the **IE identifier**, not a business field. Assigning
`sess->session.ssc_mode` (1, 2 or 3) into it produces IEI `0x1`/`0x2`/`0x3`
instead of `0x9`.

The encoder never corrects it:

```c
/* lib/nas/5gs/ies.c:5449 */
int ogs_nas_5gs_encode_pdu_session_type(
        ogs_pkbuf_t *pkbuf, ogs_nas_pdu_session_type_t *pdu_session_type)
{
    int size = sizeof(ogs_nas_pdu_session_type_t);
    ogs_assert(ogs_pkbuf_pull(pkbuf, size));
    memcpy(pkbuf->data - size, pdu_session_type, size);   /* verbatim */
    ...
}
```

### Observed symptom

Establishing a PDU Session over the real N11 (`POST
/nsmf-pdusession/v1/sm-contexts`) returns **201 Created** and the PFCP session is
created on the UPF:

```
[upf] INFO: [Added] Number of UPF-Sessions is now 1
[gtp] INFO: gtp_connect() [10.30.20.4]:2152
[upf] INFO: UE F-SEID[UP:0xeca CP:0xac0] APN[internet] PDN-Type[3] IPv4[10.45.0.2]
```

Immediately afterwards the SMF fails to decode its own downlink N1 and tears the
session down:

```
[nas] ERROR: Unknown type(0x0) or not implemented
[nas] ERROR: Unknown type(0x1) or not implemented
[nas] ERROR: Unknown type(0x22) or not implemented
[nas] ERROR: Unknown type(0x4) or not implemented
[smf] ERROR: ogs_nas_5gsm_decode() failed (smf-sm.c:1569)
[smf] ERROR: EPC Session Released by Error Indication (gsm-sm.c:1562)
[smf] ERROR: [1] PFCP deletion unresolved; retain SM context (gsm-sm.c:4637)
[upf] INFO: [Removed] Number of UPF-sessions is now 0
```

The `Unknown type` values are exactly the octets that follow the corrupted one,
read one byte out of phase — the signature of a wrong IEI/nibble rather than a
bad payload.

### Impact

The 5GC establishment path cannot reach a committed session: the PFCP user plane
comes up and is then torn down, so any subsequent QoS modification has no legal
target (`upn_session_established()` is false, `MODIFY_UP_SESSION` → `E_VALIDATE`).

This also blocks the CA-SL 1.6.0 Host E2E: Create succeeds at the N11 level but the
session never survives to be modified.

### Reproduction

1. Run the real 5GC (`env-openamsm`, profile `local`), with a provisioned
   subscriber whose slice carries `sst=1 sd=000001`.
2. `POST /nsmf-pdusession/v1/sm-contexts` over h2c with a multipart body whose
   N1 part (`Content-ID`) is a NAS 5GSM **PDU Session Establishment Request**:
   `2e <psi> <pti> c1` followed by
   `91` (PDU session type TV, IPv4), `51` (SSC mode TV, mode 1),
   `39 09 08"internet"` (DNN), `22 03 01 00 00 01` (S-NSSAI sst+sd).
3. Observe 201 + `UPF-Sessions now 1`, then the `Unknown type` cascade and
   `UPF-Sessions now 0`.

### Suggested fix

```c
selected_pdu_session_type->type  = 0x9;   /* PDU session type IEI */
selected_pdu_session_type->value = sess->session.session_type;
```

and keep `ssc_mode` out of the *PDU session type* IE (SSC mode has its own IE,
`O TV 1`, IEI `0x5`, built by `ogs_nas_5gs_encode_ssc_mode`).

### Scope note

Reported against OpenAMSM 2.8.0 as provided in the `env-openamsm` snapshot. I did
not verify whether a newer upstream revision already fixes this. No patch was
applied here; the defect was found while validating Host integration, and the
finding is recorded so the real E2E blocker is precisely attributable.
