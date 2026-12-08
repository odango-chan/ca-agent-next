#!/usr/bin/env python3
"""DIAGNOSTIC driver — direct Owner orchestration; NOT Host E2E evidence.

Minimal path probe: create -> anchor -> address -> PFCP up -> QoS modify -> release.

Skips s3r (REGISTER_UECM hangs, poisoning the frame) and s6 (policy needs PCF).
Only keeps the steps that returned 200 in earlier probes plus s8, whose PFCP leg is
the one that actually has to work for upf_n4_seid to become non-zero.

No CA Agent Next Host/Runtime is involved: this script drives the Owner
orchestration HTTP endpoint directly, so its output is a diagnostic observation
and must never be reported as Host E2E / lifecycle PASS. Lab-only hardcoded
parameters; never product configuration.
"""

from __future__ import annotations

import json
import socket
import uuid

import h2.config
import h2.connection
import h2.events

SMF, PORT, TOKEN = "10.30.20.4", 7777, "change-me"
SUPI, PSI = "imsi-999700000000001", 1
DNN, SST, SD = "internet", 1, "000001"


def _req(path: str, body: bytes):
    conn = h2.connection.H2Connection(config=h2.config.H2Configuration(client_side=True))
    sock = socket.create_connection((SMF, PORT), timeout=45)
    conn.initiate_connection()
    sock.sendall(conn.data_to_send())
    conn.send_headers(1, [
        (":method", "POST"), (":scheme", "http"),
        (":authority", f"{SMF}:{PORT}"), (":path", path),
        ("content-type", "application/json"),
        ("content-length", str(len(body))),
        ("x-openamsm-orch-token", TOKEN)])
    conn.send_data(1, body, end_stream=True)
    sock.sendall(conn.data_to_send())
    status, data = None, b""
    for _ in range(300):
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


def invoke(step, mas, op, inputs, ref=None):
    payload = {"sessionRef": f"{SUPI}:{PSI}", "stepId": step, "mas": mas,
               "op": op, "idempotencyKey": str(uuid.uuid4()), "inputs": inputs}
    if ref:
        payload["smContextRef"] = ref
    return _req("/nsmf-mas-orchestration/v1/invoke", json.dumps(payload).encode())


BASE = {"ue_identity": SUPI, "psi": str(PSI), "dnn": DNN,
        "sNssai": {"sst": SST, "sd": SD}}

STEPS = [
    ("s3", "SC",  "CREATE_SM_CONTEXT", {**BASE, "subSummary": "{}",
                                        "pdu_session_type": "IPV4"}),
    ("s4", "UPS", "DECIDE_ANCHOR", {"dnn": DNN, "sNssai": {"sst": SST}}),
    ("s5", "IAM", "ALLOCATE_ADDRESS", {"dnn": DNN, "allocator": "LOCAL_POOL"}),
    ("s8", "UPN", "CREATE_UP_SESSION", {
        "upIntent": "{}", "upAnchorReady": "1", "ueAddrAllocated": "1",
        "dnn": DNN, "sNssai": {"sst": SST, "sd": SD},
        "pdu_session_type": "IPV4"}),
]

print("=" * 78)
print("minimal path: s3 -> s4 -> s5 -> s8(PFCP) -> modify -> release")
print("=" * 78)

ref = None
for step, mas, op, inputs in STEPS:
    st, body = invoke(step, mas, op, inputs, ref)
    ok = st == "200" and '"status":"OK"' in body.replace(" ", "")
    print(f"  {step:4s} {mas}.{op:24s} HTTP {st}  {'OK' if ok else ''}")
    if op == "CREATE_SM_CONTEXT" and st == "200":
        try:
            ref = (json.loads(body).get("outputs") or {}).get("sm_context_ref")
        except Exception:
            pass
    if not ok:
        print(f"        {body[:200]}")

print(f"\n  smContextRef = {ref}")

print("\n[MODIFY] UPN.MODIFY_UP_SESSION (QoS GBR/MBR)")
st, body = invoke("m1", "UPN", "MODIFY_UP_SESSION", {
    "qos_flows_delta": "1", "qfi": "9", "five_qi": "9",
    "gfbr_ul": "100 Mbps", "gfbr_dl": "200 Mbps",
    "mfbr_ul": "200 Mbps", "mfbr_dl": "400 Mbps"}, ref)
mod_ok = st == "200" and '"status":"OK"' in body.replace(" ", "")
print(f"  HTTP {st}  {'OWNER_HTTP_OK' if mod_ok else 'FAILED'}")
print(f"  {body[:280]}")

print("\n[RELEASE] SC.RELEASE_SM_CONTEXT")
st2, body2 = invoke("r1", "SC", "RELEASE_SM_CONTEXT",
                    {**BASE, "sessionKeys": "sess-1"}, ref)
rel_ok = st2 in ("200", "204")
print(f"  HTTP {st2}  {'OWNER_HTTP_OK' if rel_ok else 'FAILED'}")
print(f"  {body2[:280]}")

print("\n" + "=" * 78)
print(f"  MODIFY(QoS): {'OWNER_HTTP_OK' if mod_ok else 'FAILED'}   "
      f"RELEASE: {'OWNER_HTTP_OK' if rel_ok else 'FAILED'}   (Owner HTTP only; not Host E2E)")
print("=" * 78)
