#!/usr/bin/env python3
"""DIAGNOSTIC ONLY — NOT ACCEPTED EVIDENCE — DO NOT USE TO CLOSE THE P0.

Temporary AMF-side SBI relay. It answers the SMF's
Namf_Communication_N1N2MessageTransfer with a canned 200 response and then posts
a synthetic Nsmf_PDUSession_UpdateSMContext carrying a fabricated RAN N3 F-TEID
(10.30.20.7 / TEID 1). Because it fabricates the N1N2 round trip and the RAN
tunnel identity, ANY lifecycle result produced while it is running is a
diagnostic observation only:

  - it must NOT be recorded as real 5GC Create/Modify/Release evidence;
  - it must NOT be used to claim that the async-completion P0 is fixed;
  - it does NOT count as Host E2E (no CA Agent Next Host/Runtime is exercised);
  - the SR-007 Goal explicitly forbids bypassing the async-completion defect
    with a temporary relay.

Purpose: observe where the SMF's park/completion path stalls (diagnostics only).
It plays the AMF's role on the SBI only as a probe:

  1. accept POST /namf-comm/v1/ue-contexts/<supi>/n1-n2-messages
  2. answer 200 with the N1N2TransferRsp shape the SMF expects
  3. post a synthetic Nsmf_PDUSession_UpdateSMContext to observe how the SMF
     handles the fabricated RAN F-TEID

No second runtime, no upstream edits. Lab-only, hardcoded lab addresses; never
product code or product configuration.
"""

from __future__ import annotations

import json
import socket
import threading
import time
import uuid

import h2.config
import h2.connection
import h2.events
import h2.settings

SMF_HOST, SMF_PORT = "10.30.20.4", 7777
LISTEN_HOST, LISTEN_PORT = "10.30.20.50", 7777
RAN_N3_IP = "10.30.20.7"
RAN_N3_TEID = 1

# Diagnostics only: relay-observed events. Never acceptance evidence.
EVENTS: list[dict] = []
LOCK = threading.Lock()


def record(kind: str, detail: dict) -> None:
    with LOCK:
        EVENTS.append({"at": time.time(), "kind": kind, **detail})
    print(f"[relay] {kind}: {json.dumps(detail)[:200]}", flush=True)


def smf_request(method: str, path: str, body: bytes, content_type: str):
    """Talk to the SMF over h2c (the SBI transport)."""
    conn = h2.connection.H2Connection(config=h2.config.H2Configuration(client_side=True))
    sock = socket.create_connection((SMF_HOST, SMF_PORT), timeout=20)
    conn.initiate_connection()
    sock.sendall(conn.data_to_send())
    conn.send_headers(
        1,
        [
            (":method", method),
            (":scheme", "http"),
            (":authority", f"{SMF_HOST}:{SMF_PORT}"),
            (":path", path),
            ("content-type", content_type),
            ("content-length", str(len(body))),
        ],
    )
    conn.send_data(1, body, end_stream=True)
    sock.sendall(conn.data_to_send())

    status, data = None, b""
    for _ in range(200):
        try:
            chunk = sock.recv(65535)
        except socket.timeout:
            break
        if not chunk:
            break
        for ev in conn.receive_data(chunk):
            if isinstance(ev, h2.events.ResponseReceived):
                for k, v in ev.headers:
                    if k == b":status":
                        status = v.decode()
            elif isinstance(ev, h2.events.DataReceived):
                data += ev.data
                conn.acknowledge_received_data(ev.flow_controlled_length, ev.stream_id)
        sock.sendall(conn.data_to_send())
        if status and data:
            break
    sock.close()
    return status, data.decode(errors="replace")


def send_update_sm_context(supi: str, psi: int, sm_context_ref: str | None) -> None:
    """Deliver the RAN F-TEID as the AMF would after the N2 Setup Response."""
    body = json.dumps(
        {
            "n2SmInfoType": "PDU_RES_SETUP_RSP",
            "n2SmInfo": {
                "n3Address": RAN_N3_IP,
                "n3Teid": RAN_N3_TEID,
            },
            "ratType": "NR",
            "anType": "3GPP_ACCESS",
        }
    ).encode()
    ref = sm_context_ref or "1"
    status, txt = smf_request(
        "POST",
        f"/nsmf-pdusession/v1/sm-contexts/{ref}/modify",
        body,
        "application/json",
    )
    record("update-sm-context", {"http": status, "body": txt[:300]})


def handle_connection(sock: socket.socket) -> None:
    conn = h2.connection.H2Connection(config=h2.config.H2Configuration(client_side=False))
    conn.initiate_connection()
    conn.update_settings({h2.settings.SettingCodes.ENABLE_PUSH: 0})
    sock.sendall(conn.data_to_send())

    while True:
        try:
            chunk = sock.recv(65535)
        except (socket.timeout, OSError):
            break
        if not chunk:
            break

        for ev in conn.receive_data(chunk):
            if isinstance(ev, h2.events.RequestReceived):
                headers = {k.decode(): v.decode() for k, v in ev.headers}
                path = headers.get(":path", "")
                length = int(headers.get("content-length") or 0)
                record("request", {"path": path, "len": length})

                def respond(stream_id=ev.stream_id, p=path):
                    body = json.dumps(
                        {
                            "cause": "OK",
                            "n1n2MessageTransferUri": (
                                f"http://{LISTEN_HOST}:{LISTEN_PORT}"
                                "/namf-comm/v1/ue-contexts/x/n1-n2-messages/1"
                            ),
                        }
                    ).encode()
                    conn.send_headers(
                        stream_id,
                        [
                            (":status", "200"),
                            ("content-type", "application/json"),
                            ("content-length", str(len(body))),
                        ],
                    )
                    conn.send_data(stream_id, body, end_stream=True)
                    sock.sendall(conn.data_to_send())

                    if "n1-n2-messages" in p:
                        # Play the AMF completing the round trip.
                        threading.Thread(
                            target=send_update_sm_context,
                            args=("imsi-999700000000001", 1, None),
                            daemon=True,
                        ).start()

                threading.Timer(0.05, respond).start()

        sock.sendall(conn.data_to_send())

    sock.close()


def main() -> int:
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((LISTEN_HOST, LISTEN_PORT))
    srv.listen(16)
    print(f"[relay] listening on {LISTEN_HOST}:{LISTEN_PORT}", flush=True)
    print(f"[relay] will answer N1N2 and then POST UpdateSMContext to "
          f"{SMF_HOST}:{SMF_PORT}", flush=True)
    srv.settimeout(1.0)
    try:
        while True:
            try:
                client, _addr = srv.accept()
            except socket.timeout:
                continue
            client.settimeout(30)
            threading.Thread(target=handle_connection, args=(client,), daemon=True).start()
    except KeyboardInterrupt:
        pass
    finally:
        srv.close()
        print(f"[relay] done; events={len(EVENTS)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
