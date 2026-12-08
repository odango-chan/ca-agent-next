"""Extract the real N1 5GSM PDU Session Modification Request from a wire capture.

Input: a pcap containing cleartext h2c HTTP/2 DATA frames (mock AMF <-> SCP/SMF
side of the M1/Provider-live lab). For every HTTP/2 DATA payload, decode the
hex, scan for a multipart part whose Content-Type is
application/vnd.3gpp.5gnas, and return the part body that is a 5GSM message with
EPD 0x2e and message type 0xc9 (PDU Session Modification Request).

No message is generated: the returned bytes are exactly the bytes observed on
the wire. The caller verifies the SHA-256 against the mock AMF ledger digest.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

NAS_5GSM_EPD = 0x2E
PDU_SESSION_MODIFICATION_REQUEST = 0xC9
NAS_PART_MARKER = b"Content-Type: application/vnd.3gpp.5gnas\r\n\r\n"


def http2_data_payloads(pcap: Path) -> list[bytes]:
    completed = subprocess.run(
        ["tshark", "-r", str(pcap), "-Y", "http2.data.data", "-T", "fields",
         "-e", "http2.data.data"],
        capture_output=True, text=True, check=True,
    )
    payloads = []
    for line in completed.stdout.splitlines():
        text = line.strip().replace(":", "")
        if not text:
            continue
        try:
            payloads.append(bytes.fromhex(text))
        except ValueError:
            continue
    return payloads


def find_n1_modification_requests(payloads: list[bytes]) -> list[bytes]:
    found = []
    for payload in payloads:
        for match in re.finditer(re.escape(NAS_PART_MARKER), payload):
            body = payload[match.end():]
            # The multipart boundary that follows the part body starts with CRLF.
            end = body.find(b"\r\n--")
            candidate = body if end < 0 else body[:end]
            if (len(candidate) >= 4
                    and candidate[0] == NAS_5GSM_EPD
                    and candidate[3] == PDU_SESSION_MODIFICATION_REQUEST):
                found.append(candidate)
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pcap", required=True)
    parser.add_argument("--out", required=True, help="output .n1 file")
    parser.add_argument("--expect-sha256", default="")
    parser.add_argument("--ledger", default="", help="mock-amf ledger JSON (optional)")
    parser.add_argument("--ledger-digest-field", default="requestDigest")
    parser.add_argument("--meta-out", default="")
    args = parser.parse_args()

    payloads = http2_data_payloads(Path(args.pcap))
    candidates = find_n1_modification_requests(payloads)
    unique = []
    for candidate in candidates:
        if candidate not in unique:
            unique.append(candidate)
    if not unique:
        print("no N1 modification request found on the wire", file=sys.stderr)
        return 1
    # Longest match after the marker heuristic; prefer an exact ledger digest.
    expected = args.expect_sha256.removeprefix("sha256:")
    chosen = None
    for candidate in unique:
        digest = hashlib.sha256(candidate).hexdigest()
        if expected and digest == expected:
            chosen = candidate
            break
    if chosen is None:
        chosen = unique[0]
    digest = hashlib.sha256(chosen).hexdigest()
    ledger_digest = None
    if args.ledger:
        ledger = json.loads(Path(args.ledger).read_text())
        for event in ledger.get("events", []):
            if event.get("type") == "nsmf.ue_modify.request_sent":
                ledger_digest = (event.get("detail") or {}).get(
                    args.ledger_digest_field)
                break
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(chosen)
    meta = {
        "sourcePcap": str(args.pcap),
        "http2DataPayloadsScanned": len(payloads),
        "n1Bytes": len(chosen),
        "n1Hex": chosen.hex(),
        "sha256": "sha256:" + digest,
        "ledgerDigest": ledger_digest,
        "ledgerMatches": (ledger_digest == "sha256:" + digest)
        if ledger_digest else None,
        "extraction": "scanned real HTTP/2 DATA payloads for the multipart "
                       "application/vnd.3gpp.5gnas part carrying a 5GSM "
                       "PDU_SESSION_MODIFICATION_REQUEST (EPD 0x2e, type 0xc9); "
                       "no message was generated",
    }
    if args.meta_out:
        Path(args.meta_out).write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))
    return 0 if (ledger_digest is None or meta["ledgerMatches"]) else 2


if __name__ == "__main__":
    raise SystemExit(main())
