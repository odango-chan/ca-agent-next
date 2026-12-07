#!/usr/bin/env python3
"""Minimal Agent Relay: receive the SMF's Namf N1N2MessageTransfer and answer it.

This is the counterpart the `plan_provider=agent_step` mode expects
(src/smf/sbi-path.c "Scheme C: namf_peer=agent_relay ... Direct to Agent; do not
go via SCP"). It plays the AMF's role on the SBI:

  1. accept POST /namf-comm/v1/ue-contexts/<supi>/n1-n2-messages
  2. answer 200 with the N1N2TransferRsp shape the SMF needs
  3. then deliver the RAN F-TEID back via Nsmf_PDUSession_UpdateSMContext
     (that is what lets OES s11 MODIFY_UP_SESSION run and the user plane survive)

Only standard 3GPP SBI. No second runtime, no upstream edits.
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

# What the relay has seen, for the acceptance report.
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
