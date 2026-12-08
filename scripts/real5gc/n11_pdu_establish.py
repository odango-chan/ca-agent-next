#!/usr/bin/env python3
"""Drive a real PDU Session Establishment through the SMF N11 API.

The SMF's N11 create needs a *real* N1 NAS 5GSM PDU Session Establishment Request
in the multipart body, keyed by ``n1SmMsg.contentId``. This constructs that NAS
message byte-for-byte so the UE/gNB side is not required:

  N1 SM PDU Session Establishment Request (0xC1)
    - PDU session identity / PTI
    - PDU session type (IPv4)
    - SSC mode
    - requested DNN
    - requested S-NSSAI

Sending it makes the SMF run its OES.Start path and create a PFCP session on the
UPF. In the archived environment (no candidate patch 0024) the session is then
torn down because the SMF cannot decode its own downlink N1 (see
upstream-defect-n1-iei.md), so this is NOT currently a precondition that holds for
a QoS modify. On the pinned accepted identity (OpenAMSM patches 0001, 0006-0021)
the standard N11 path does complete; see phase-report.md §5.1.

DIAGNOSTIC driver — direct N11 peer; NOT Host E2E evidence. Lab-only hardcoded
parameters; never product configuration.

Nothing here is a second runtime: it speaks the standard 3GPP N11 interface that
the real SMF already serves.
"""

from __future__ import annotations

import json
import socket
import sys
import uuid

import h2.config
import h2.connection
import h2.events

SMF, PORT = "10.30.20.4", 7777
SUPI, PSI, PTI = "imsi-999700000000001", 1, 1
DNN = "internet"
SST = 1

# NAS 5GSM message types (24.501 table 9.7.1)
PDU_SESSION_ESTABLISHMENT_REQUEST = 0xC1
# Information element identifiers (24.501 table 9.7.2)
# TV-format IEs use their 4-bit IEI as the high nibble (24.501 9.11.4.x "O TV 1").
IE_PDU_SESSION_TYPE_TV = 0x9
IE_SSC_MODE_TV = 0x5
IE_DNN = 0x39
IE_S_NSSAI = 0x22


def build_n1_sm() -> bytes:
    """Build the NAS 5GSM PDU Session Establishment Request."""
    # EPD(1)=0x2e 5GSM, PSI(1), PTI(1), MT(1)
    header = bytes([0x2E, PSI, PTI, PDU_SESSION_ESTABLISHMENT_REQUEST])

    iels = bytearray()

    # PDU session type and SSC mode are "O TV 1" IEs (24.501 9.11.4.11 /
    # 9.11.4.16), NOT TLV: a single octet laid out as
    #   type:4 (high nibble) | spare:1 | value:3 (low 3 bits)
    # Encoding them as TLV shifts every following IE and the decoder reads a
    # bogus length (observed as pkbuf_pull size:8707).
    iels += bytes([(IE_PDU_SESSION_TYPE_TV << 4) | 0x01])  # IPv4
    iels += bytes([(IE_SSC_MODE_TV << 4) | 0x01])        # SSC mode 1
    # DNN as a length-prefixed label string. The IE value is exactly the label
    # encoding: <len><label>... . An extra filler byte shifts every following IE
    # and makes the decoder read a bogus length (observed as pkbuf_pull size:8707).
    labels = bytearray()
    for part in DNN.split("."):
        encoded = part.encode("ascii")
        labels.append(len(encoded))
        labels += encoded
    iels += bytes([IE_DNN, len(labels)]) + bytes(labels)
    # S-NSSAI: SST + SD. SD is mandatory here: with SST only the SMF queries
    # UDR with SD=0xffffff and the subscription lookup fails (defect #10).
    sd = bytes.fromhex("000001")
    iels += bytes([IE_S_NSSAI, 0x01 + len(sd), SST]) + sd

    return header + bytes(iels)


def multipart_body(n1_bytes: bytes, content_id: str = "n1") -> tuple[bytes, str]:
    """Encode an N11 create body with the N1 SM part as multipart."""
    boundary = "----dsh" + uuid.uuid4().hex
    app_json = json.dumps(
        {
            "supi": SUPI,
            "pduSessionId": PSI,
            "dnn": DNN,
            "sNssai": {"sst": SST, "sd": "000001"},
            "servingNetwork": {"mcc": "999", "mnc": "70"},
            "guami": {"plmnId": {"mcc": "999", "mnc": "70"}, "amfId": "0101"},
            "ratType": "NR",
            "anType": "3GPP_ACCESS",
            "servingNfId": "3d31ce8a-f239-41f1-86a0-a967f441f4aa",
            "ueLocation": {
                "nrLocation": {
                    "tai": {"plmnId": {"mcc": "999", "mnc": "70"}, "tac": "000001"},
                    "ncgi": {
                        "plmnId": {"mcc": "999", "mnc": "70"},
                        "nrCellId": "000000001",
                    },
                }
            },
            "smContextStatusUri": (
                "http://10.30.20.5:7777/namf-callback/v1/sm-context-status/1"
            ),
            "n1SmMsg": {"contentId": content_id},
        }
    ).encode()

    # The SMF multipart parser (lib/sbi/message.c on_part_header) accepts ONLY
    # Content-Type and Content-ID per part, and keys parts by Content-ID. A
    # Content-Disposition header is rejected as an unknown field.
    parts = bytearray()
    parts += f"--{boundary}\r\n".encode()
    parts += b"Content-Type: application/json\r\n\r\n"
    parts += app_json + b"\r\n"
    parts += f"--{boundary}\r\n".encode()
    parts += b"Content-Type: application/vnd.3gpp.5gnas\r\n"
    parts += f"Content-ID: {content_id}\r\n\r\n".encode()
    parts += n1_bytes + b"\r\n"
    parts += f"--{boundary}--\r\n".encode()

    return bytes(parts), f"multipart/related; boundary={boundary}"


def post(path: str, body: bytes, content_type: str):
    conn = h2.connection.H2Connection(
        config=h2.config.H2Configuration(client_side=True)
    )
    sock = socket.create_connection((SMF, PORT), timeout=40)
    conn.initiate_connection()
    sock.sendall(conn.data_to_send())
    conn.send_headers(
        stream_id=1,
        headers=[
            (":method", "POST"),
            (":scheme", "http"),
            (":authority", f"{SMF}:{PORT}"),
            (":path", path),
            ("content-type", content_type),
            ("content-length", str(len(body))),
        ],
    )
    conn.send_data(1, body, end_stream=True)
    sock.sendall(conn.data_to_send())

    status, data, location = None, b"", None
    for _ in range(200):
        try:
            chunk = sock.recv(65535)
        except socket.timeout:
            break
        if not chunk:
            break
        for event in conn.receive_data(chunk):
            if isinstance(event, h2.events.ResponseReceived):
                for key, value in event.headers:
                    if key == b":status":
                        status = value.decode()
                    elif key == b"location":
                        location = value.decode()
            elif isinstance(event, h2.events.DataReceived):
                data += event.data
                conn.acknowledge_received_data(
                    event.flow_controlled_length, event.stream_id
                )
        sock.sendall(conn.data_to_send())
        if status is not None and data:
            break
    sock.close()
    return status, location, data


def main() -> int:
    n1 = build_n1_sm()
    print(f"N1 SM PDU Session Establishment Request ({len(n1)} bytes): {n1.hex()}")

    body, content_type = multipart_body(n1)
    print(f"multipart body: {len(body)} bytes")

    status, location, data = post(
        "/nsmf-pdusession/v1/sm-contexts", body, content_type
    )
    print()
    print(f"HTTP {status}")
    if location:
        print(f"Location: {location}")
    rendered = data.decode(errors="replace")
    print(f"body: {rendered[:700]}")
    return 0 if status and status.startswith("2") else 1


if __name__ == "__main__":
    raise SystemExit(main())
