# Host-owned N1 private material: real 5GSM PDU Session Modification Request

`modify-request.n1` is the **exact 33-byte N1 5GSM PDU Session Modification
Request (0xC9)** that the pinned Mock AMF (AMF-side test peer) sent for
`imsi-999700000000001` / PSI 6 / transaction `tx-1-1` during the real M1
lifecycle run. It is used by the M2 Host-driven E2E as the Host-owned
`n1Message` artifact / `n1_sm` private material for the formal procedure's
`decode_n1` READ. It was **not synthesized**; it was extracted from the wire.

| item | value |
|---|---|
| bytes | 33 |
| hex | `2e0601c979001a01604501010902030100c8030301019004030101f405030103e8` |
| sha256 | `21c9f0f9338b929a41a1f5bff833f4b022d9d53f8f0a7ddce9edfc0445581f6b` |
| mock ledger digest | `sha256:21c9f0f9338b929a41a1f5bff833f4b022d9d53f8f0a7ddce9edfc0445581f6b` (**matches**) |
| source capture | `/tmp/m1-20261208/evidence/run-02/sbi.pcap` (cleartext h2c on `lo`), sha256 in `source-capture-sha256.txt` |
| source ledger | `/tmp/m1-20261208/evidence/run-02/peer-events-at-barrier.json`, event `nsmf.ue_modify.request_sent` (`requestBytes=33`, `requestDigest=sha256:21c9f0f9…`) |
| extraction | `scripts/e2e/lab/extract-n1.py` scans real HTTP/2 DATA payloads for the multipart `application/vnd.3gpp.5gnas` part whose body is EPD `0x2e` + type `0xc9`; no message was generated |
| metadata | `extraction.json` |

Decoded header (from the bytes): EPD `0x2e`, PDU Session Identity `6`,
Procedure Transaction Identity `1`, message type `0xc9`
(`PDU_SESSION_MODIFICATION_REQUEST`).
