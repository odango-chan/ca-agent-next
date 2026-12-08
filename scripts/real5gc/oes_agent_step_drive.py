#!/usr/bin/env python3
"""DIAGNOSTIC driver — direct Owner orchestration; NOT Host E2E evidence.

Drive the OES establish workflow via orchestration in agent_step mode.

No CA Agent Next Host/Runtime is involved: it posts directly to the Owner
orchestration endpoint. The Agent Relay mentioned below is DIAGNOSTIC ONLY
(see agent_relay.py); its output must never be treated as acceptance evidence.

Round 34 established that in plan_provider=agent_step the SMF rejects N11 Create
(AGENT_STEP_NSMF_REJECTED) and expects the Agent to drive OES. The OES establish
plan's own step 3 is SC.CREATE_SM_CONTEXT, which is what creates the session here.

So this probe walks the establish plan's early steps through the orchestration
endpoint and watches whether SMF later reaches s10 SIGNAL_UE_AN and contacts the
Agent Relay instead of failing on NRF discovery.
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
    sock = socket.create_connection((SMF, PORT), timeout=30)
    conn.initiate_connection()
    sock.sendall(conn.data_to_send())
    conn.send_headers(
        1,
        [
            (":method", "POST"),
            (":scheme", "http"),
            (":authority", f"{SMF}:{PORT}"),
            (":path", path),
            ("content-type", "application/json"),
            ("content-length", str(len(body))),
            ("x-openamsm-orch-token", TOKEN),
        ],
    )
    conn.send_data(1, body, end_stream=True)
    sock.sendall(conn.data_to_send())

    status, data = None, b""
    for _ in range(250):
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


def invoke(step: str, mas: str, op: str, inputs: dict, ref: str | None = None):
    payload = {
        "sessionRef": f"{SUPI}:{PSI}",
        "stepId": step,
        "mas": mas,
        "op": op,
        "idempotencyKey": str(uuid.uuid4()),
        "inputs": inputs,
    }
    if ref:
        payload["smContextRef"] = ref
    return _req("/nsmf-mas-orchestration/v1/invoke", json.dumps(payload).encode())


BASE = {"ue_identity": SUPI, "psi": str(PSI), "dnn": DNN,
        "sNssai": {"sst": SST, "sd": SD}}

STEPS = [
    # pdu_session_type is supplied at CREATE_SM_CONTEXT because agent_step never
    # runs the N11 create path that would otherwise derive it from the NAS IE.
    ("s3",  "SC",  "CREATE_SM_CONTEXT", {**BASE, "subSummary": "{}",
                                          "pdu_session_type": "IPV4"}),
    ("s3r", "SC",  "REGISTER_UECM", {**BASE, "sessionKeys": "sess-1"}),
    ("s4",  "UPS", "DECIDE_ANCHOR", {"dnn": DNN, "sNssai": {"sst": SST}}),
    ("s5",  "IAM", "ALLOCATE_ADDRESS", {"dnn": DNN, "allocator": "LOCAL_POOL"}),
    ("s6",  "PA",  "CREATE_SM_POLICY", {**BASE, "pdu_session_type": "IPV4"}),
    ("s7",  "CA",  "CREATE_CHARGING", {**BASE, "ratingGroupRefs": "default"}),
    ("s8",  "UPN", "CREATE_UP_SESSION", {
        "upIntent": "{}", "upAnchorReady": "1", "ueAddrAllocated": "1",
        "dnn": DNN, "sNssai": {"sst": SST, "sd": SD}, "pdu_session_type": "IPV4"}),
    ("s9",  "IAM", "CONFIRM_ADDRESS", {"dnn": DNN, "allocator": "LOCAL_POOL"}),
    ("s10", "SSM", "SIGNAL_UE_AN", {"sessionKeys": "sess-1", "ueAddrAllocated": "1"}),
    ("s11", "UPN", "MODIFY_UP_SESSION", {
        "qos_flows_delta": "1", "qfi": "9", "five_qi": "9",
        "gfbr_ul": "100 Mbps", "gfbr_dl": "200 Mbps",
        "mfbr_ul": "200 Mbps", "mfbr_dl": "400 Mbps"}),
]

print("=" * 78)
print("Drive OES establish in agent_step mode (no N11)")
print("=" * 78)

ref = None
seen_relay_reach = False
for step, mas, op, inputs in STEPS:
    st, body = invoke(step, mas, op, inputs, ref)
    ok = st == "200" and '"status":"OK"' in body.replace(" ", "")
    print(f"  {step:4s} {mas}.{op:24s} HTTP {st}  {'OK' if ok else ''}")
    snippet = body[:200]
    print(f"        {snippet}")

    if op == "CREATE_SM_CONTEXT" and st == "200":
        try:
            d = json.loads(body)
            ref = (d.get("outputs") or {}).get("sm_context_ref")
        except Exception:
            ref = None
        print(f"        smContextRef={ref}")

    if op == "SIGNAL_UE_AN":
        seen_relay_reach = st == "200"
        break

print()
print("=" * 78)
print(f"  smContextRef: {ref}")
print(f"  SIGNAL_UE_AN reached: {seen_relay_reach}")
print("=" * 78)
