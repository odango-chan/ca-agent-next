#!/usr/bin/env python3
"""DIAGNOSTIC driver — direct N11 + Owner orchestration; NOT Host E2E evidence.

Drive UPN.CREATE_UP_SESSION on an N11-created session (real user plane).

No CA Agent Next Host/Runtime is involved: it speaks N11 and the Owner
orchestration endpoint directly, so its output is diagnostic only. Lab-only
hardcoded parameters; never product configuration.

The MAS orchestration path alone cannot create a session usable by
IAM.ALLOCATE_ADDRESS because `sess->session.session_type` is only populated by
the N11 create (it carries pduSessionType) or by an EPC handler. That is a real
upstream constraint (context.c:2233 assertion), not something this script works
around by patching OpenAMSM.

So: N11 creates the session (session_type set correctly), then the orchestration
endpoint drives UPN.CREATE_UP_SESSION on that same smContextRef to bring the PFCP
user plane up, which is the precondition for a QoS modify.
"""

from __future__ import annotations

import argparse
import json
import socket
import time
import uuid

import h2.config
import h2.connection
import h2.events

SMF, PORT, TOKEN = "10.30.20.4", 7777, "change-me"
SUPI, PSI, PTI = "imsi-999700000000001", 1, 1
DNN, SST, SD = "internet", 1, "000001"

PDU_SESSION_ESTABLISHMENT_REQUEST = 0xC1
IE_PDU_SESSION_TYPE_TV, IE_SSC_MODE_TV = 0x9, 0x5
IE_DNN, IE_S_NSSAI = 0x39, 0x22


def build_n1_sm() -> bytes:
    header = bytes([0x2E, PSI, PTI, PDU_SESSION_ESTABLISHMENT_REQUEST])
    iels = bytearray()
    iels += bytes([(IE_PDU_SESSION_TYPE_TV << 4) | 0x01])
    iels += bytes([(IE_SSC_MODE_TV << 4) | 0x01])
    labels = bytearray()
    for part in DNN.split("."):
        enc = part.encode("ascii")
        labels.append(len(enc))
        labels += enc
    iels += bytes([IE_DNN, len(labels)]) + bytes(labels)
    sd = bytes.fromhex(SD)
    iels += bytes([IE_S_NSSAI, 0x01 + len(sd), SST]) + sd
    return header + bytes(iels)


def _request(method, path, body, content_type, token=None):
    conn = h2.connection.H2Connection(
        config=h2.config.H2Configuration(client_side=True)
    )
    sock = socket.create_connection((SMF, PORT), timeout=60)
    conn.initiate_connection()
    sock.sendall(conn.data_to_send())
    headers = [
        (":method", method),
        (":scheme", "http"),
        (":authority", f"{SMF}:{PORT}"),
        (":path", path),
        ("content-type", content_type),
        ("content-length", str(len(body))),
    ]
    if token:
        headers.append(("x-openamsm-orch-token", token))
    conn.send_headers(stream_id=1, headers=headers)
    conn.send_data(1, body, end_stream=True)
    sock.sendall(conn.data_to_send())

    status, data, location = None, b"", None
    for _ in range(300):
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


def establish():
    n1 = build_n1_sm()
    boundary = "----dsh" + uuid.uuid4().hex
    cid = "5gnas-sm"
    app = json.dumps(
        {
            "supi": SUPI,
            "pduSessionId": PSI,
            "dnn": DNN,
            "sNssai": {"sst": SST, "sd": SD},
            "servingNetwork": {"mcc": "999", "mnc": "70"},
            "guami": {"plmnId": {"mcc": "999", "mnc": "70"}, "amfId": "0101"},
            "ratType": "NR",
            "anType": "3GPP_ACCESS",
            "servingNfId": "3d31ce8a-f239-41f1-86a0-a967f441f4aa",
            "ueLocation": {
                "nrLocation": {
                    "tai": {"plmnId": {"mcc": "999", "mnc": "70"}, "tac": "000001"},
                    "ncgi": {"plmnId": {"mcc": "999", "mnc": "70"}, "nrCellId": "000000001"},
                }
            },
            "smContextStatusUri": "http://10.30.20.5:7777/namf-callback/v1/sm-context-status/1",
            "n1SmMsg": {"contentId": cid},
        }
    ).encode()
    parts = bytearray()
    parts += f"--{boundary}\r\n".encode()
    parts += b"Content-Type: application/json\r\n\r\n"
    parts += app + b"\r\n"
    parts += f"--{boundary}\r\n".encode()
    parts += b"Content-Type: application/vnd.3gpp.5gnas\r\n"
    parts += f"Content-ID: {cid}\r\n\r\n".encode()
    parts += n1 + b"\r\n"
    parts += f"--{boundary}--\r\n".encode()
    return _request(
        "POST",
        "/nsmf-pdusession/v1/sm-contexts",
        bytes(parts),
        f"multipart/related; boundary={boundary}",
    )


def orchestrate(mas, op, step, inputs, sm_context_ref):
    payload = {
        "sessionRef": f"{SUPI}:{PSI}",
        "smContextRef": sm_context_ref,
        "stepId": step,
        "mas": mas,
        "op": op,
        "idempotencyKey": str(uuid.uuid4()),
        "inputs": inputs,
    }
    status, _loc, data = _request(
        "POST",
        "/nsmf-mas-orchestration/v1/invoke",
        json.dumps(payload).encode(),
        "application/json",
        token=TOKEN,
    )
    return status, data.decode(errors="replace")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="n11-upn-modify-evidence.json")
    arguments = parser.parse_args()

    print("=" * 78)
    print(f"N11 create -> UPN.CREATE_UP_SESSION -> QoS modify   supi={SUPI} psi={PSI}")
    print("=" * 78)

    print("\n[1/3] N11 ESTABLISH (sets session_type correctly)")
    status, location, body = establish()
    print(f"  HTTP {status}  Location={location}")
    if status != "201":
        print(f"  body: {body[:300]!r}")
        return 1
    ref = location.rsplit("/", 1)[-1]
    print(f"  smContextRef={ref}")

    print("\n[2/3] UPN.CREATE_UP_SESSION via orchestration (bring PFCP user plane up)")
    up_status, up_body = orchestrate(
        "UPN",
        "CREATE_UP_SESSION",
        "s8",
        {
            "upIntent": "{}",
            "upAnchorReady": "1",
            "ueAddrAllocated": "1",
            "dnn": DNN,
            "sNssai": {"sst": SST, "sd": SD},
            "pdu_session_type": "IPV4",
        },
        ref,
    )
    print(f"  HTTP {up_status}")
    print(f"  {up_body[:400]}")

    print("\n[3/3] UPN.MODIFY_UP_SESSION  (QoS GBR/MBR delta)")
    mod_status, mod_body = orchestrate(
        "UPN",
        "MODIFY_UP_SESSION",
        "c-apply",
        {
            "qos_flows_delta": "1",
            "qfi": "9",
            "five_qi": "9",
            "gfbr_ul": "100 Mbps",
            "gfbr_dl": "200 Mbps",
            "mfbr_ul": "200 Mbps",
            "mfbr_dl": "400 Mbps",
        },
        ref,
    )
    print(f"  HTTP {mod_status}")
    print(f"  {mod_body[:500]}")

    ok = mod_status == "200"
    print("\n" + "=" * 78)
    print("  ESTABLISH   : N11 create accepted (201) — establishment NOT "
          "completed (see upstream-defect-n1-iei.md)")
    print(f"  CREATE_UP   : {up_status}")
    print(f"  MODIFY(QoS) : {'PASS' if ok else 'FAILED'}")
    print("=" * 78)

    with open(arguments.out, "w", encoding="utf-8") as handle:
        json.dump(
            {
                "evidenceLevel": (
                    "driver-script-diagnostic (direct N11 + Owner orchestration; "
                    "NOT Host E2E)"
                ),
                "provenance": {
                    "capturedAtUtc": time.strftime(
                        "%Y-%m-%dT%H:%M:%SZ", time.gmtime()
                    ),
                    "script": "scripts/real5gc/n11_upn_modify.py",
                },
                "supi": SUPI,
                "psi": PSI,
                "smContextRef": ref,
                "establish": status,
                "createUpSession": {"http": up_status, "body": up_body[:600]},
                "modify": {"http": mod_status, "body": mod_body[:800]},
            },
            handle,
            indent=2,
            sort_keys=True,
        )
        handle.write("\n")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
