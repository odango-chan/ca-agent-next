# Host-owned N1 private material: real bit-rate-only 5GSM PDU Session Modification Request

`modify-request-no-fiveqi.n1` is the **exact 30-byte N1 5GSM PDU Session
Modification Request (0xC9)** that the pinned Mock AMF (AMF-side test peer)
sent for `imsi-999700000000001` / PSI 6 / transaction `tx-1-1` during the real
positive-N1 capture run in the `/tmp/env-main` lab. It carries QFI 1 and the
bit rates (200/400 kbps GFBR, 500/1000 kbps MFBR) but **no 5QI** - i.e. a
bit-rate-only modification request, which the Provider Codec qualifies
(`status SUCCESS`, `qualification.qualified == true`) and which the corrected
CA-SL 1.6.0 `pdu.modify.n1_request_admitted` gate therefore admits.

It was **not synthesized**. It was extracted from the real HTTP/2 wire capture
of the Mock AMF -> SCP/SMF `0xC9` transaction; the extraction script scans real
HTTP/2 DATA payloads for the multipart `application/vnd.3gpp.5gnas` part, and
the extracted SHA-256 is verified against the Mock AMF's own ledger digest.

| item | value |
|---|---|
| bytes | 30 |
| hex | `2e0601c979001701604402030100c8030301019004030101f405030103e8` |
| sha256 | `7624a030213c18c0186369ce0f6ec7c46eb728817cfa8e28bc722e6ad34e0284` |
| Mock AMF ledger digest (`requestDigest`) | `sha256:7624a030213c18c0186369ce0f6ec7c46eb728817cfa8e28bc722e6ad34e0284` (**matches**) |
| source capture | `artifacts/acceptance/20261208-m2-host-owner-modify-positive/capture/sbi-capture.pcap` (cleartext h2c on `lo`), sha256 below |
| source ledger | `artifacts/acceptance/20261208-m2-host-owner-modify-positive/capture/peer-events-at-modify.json`, event `nsmf.ue_modify.request_sent` (`requestBytes=30`, `requestDigest=sha256:7624a030...`) |
| Mock AMF binary | `/tmp/m1-20261208/evidence/run-02/tools/mock-amf-linux`, sha256 `7fda27b666e3be0bb51b564394f5fb33b92b34a4ce032e9239be153229d8bfb5` |
| Mock AMF scenario | `scripts/e2e/lab/mock-amf-modify-capture-positive.yaml` (create/modify lifecycle, `fiveQI` omitted, holds at `await-control`) |
| capture driver | `scripts/e2e/run-n1-capture-positive.sh` (capture run only; no receipt/PFCP/lifecycle claim) |
| extraction | `scripts/e2e/lab/extract-n1.py`; meta in `capture/n1-extraction.json` |

## Wire / ledger digests

From `capture/capture-sha256.txt` (real capture artifacts):

```
7624a030213c18c0186369ce0f6ec7c46eb728817cfa8e28bc722e6ad34e0284  capture/n1-modify-request-no-fiveqi.n1
aed1c5339bbdf2c9b7a7ceaf2a7cd532af274c2be5d2b40382ae79d6ec91995e  capture/sbi-capture.pcap
f1104a1a1f0a18156b93b4cab77c09c314397001dac506dfc1a3a521b127a018  capture/peer-events-at-modify.json
7fda27b666e3be0bb51b564394f5fb33b92b34a4ce032e9239be153229d8bfb5  /tmp/m1-20261208/evidence/run-02/tools/mock-amf-linux
4dfe49911e0df5604e6ab669c79cfb6a3b3ef0ecd4b7371bd6a70aa7eddb5927  scripts/e2e/lab/mock-amf-modify-capture-positive.yaml
```

The Mock AMF scenario reached the real UE modification transaction
(`nsmf.ue_modify.request_sent`: `requestBytes=30`, `requestCodec.status=SUCCESS`,
`requestCodec.qualified=true`) and the extracted bytes are exactly those bytes.
The capture run was only a capture: the Owner receipt, PFCP and `/pdu-info`
evidence of this repository's positive E2E come from the separate Host-driven
mutation run, not from this capture run.

## Difference from the committed five-QI fixture

`modify-request.n1` (33 bytes, sha256
`21c9f0f9338b929a41a1f5bff833f4b022d9d53f8f0a7ddce9edfc0445581f6b`) is the older
real 0xC9 that requested 5QI 9 without authorization; it decodes
`NOT_QUALIFIED` and is rejected by the corrected gate (see the negative E2E
evidence set). This 30-byte fixture is a **different real request** emitted by
the same pinned peer with `fiveQI` omitted; the Provider decode of it is
recorded in the positive evidence set (`decode-provider-response.json`).
