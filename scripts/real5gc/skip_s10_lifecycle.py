#!/usr/bin/env python3
"""DIAGNOSTIC driver — direct Owner orchestration; NOT Host E2E evidence.

Try to reach a real QoS modify without the N1N2 leg.

Insight this tests: in plan_provider=local the PFCP leg works (N11 establish proves
it, the UPF gets an F-SEID), and patch 0025 gives orchestration-created sessions a
session_type so IAM.ALLOCATE_ADDRESS no longer aborts. The step that cannot work
here is s10 SIGNAL_UE_AN (it needs a RAN F-TEID from the AMF). So drive s3..s9,
skip s10, and see whether upn_session_established() then holds well enough for
UPN.MODIFY_UP_SESSION (QoS GBR/MBR) and for RELEASE_SM_CONTEXT to run.

Note: this experiment is NOT sufficient. Per phase-report.md §5, skipping s10 does
not help when the EST completion path is not total: the PFCP reply can be dropped
at the n4-handler early returns and the parked frame is never completed. A 200
here only shows the Owner accepts the calls in this diagnostic shape; it is not a
real lifecycle result and must not be reported as Create/Modify/Release evidence.

No CA Agent Next Host/Runtime is involved: it posts directly to the Owner
orchestration endpoint. Lab-only hardcoded parameters; never product
configuration.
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
SUPI, PSI = "imsi-999700000000001", 1
DNN, SST, SD = "internet", 1, "000001"


def _req(path: str, body: bytes):
    conn = h2.connection.H2Connection(config=h2.config.H2Configuration(client_side=True))
    sock = socket.create_connection((SMF, PORT), timeout=45)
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

# s3..s9 only. s10 SIGNAL_UE_AN is deliberately skipped: it needs a RAN F-TEID.
ESTABLISH = [
    ("s3",  "SC",  "CREATE_SM_CONTEXT", {**BASE, "subSummary": "{}",
                                         "pdu_session_type": "IPV4"}),
    ("s3r", "SC",  "REGISTER_UECM", {**BASE, "sessionKeys": "sess-1"}),
    ("s4",  "UPS", "DECIDE_ANCHOR", {"dnn": DNN, "sNssai": {"sst": SST}}),
    ("s5",  "IAM", "ALLOCATE_ADDRESS", {"dnn": DNN, "allocator": "LOCAL_POOL"}),
    ("s6",  "PA",  "CREATE_SM_POLICY", {**BASE, "pdu_session_type": "IPV4"}),
    ("s7",  "CA",  "CREATE_CHARGING", {**BASE, "ratingGroupRefs": "default"}),
    ("s8",  "UPN", "CREATE_UP_SESSION", {
        "upIntent": "{}", "upAnchorReady": "1", "ueAddrAllocated": "1",
        "dnn": DNN, "sNssai": {"sst": SST, "sd": SD},
        "pdu_session_type": "IPV4"}),
    ("s9",  "IAM", "CONFIRM_ADDRESS", {"dnn": DNN, "allocator": "LOCAL_POOL"}),
]

QOS = {
    "qos_flows_delta": "1", "qfi": "9", "five_qi": "9",
    "gfbr_ul": "100 Mbps", "gfbr_dl": "200 Mbps",
    "mfbr_ul": "200 Mbps", "mfbr_dl": "400 Mbps",
}

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--out", default="skip-s10-evidence.json")
arguments = parser.parse_args()

print("=" * 78)
print("local mode + patch 0025: drive s3..s9, skip s10, then QoS modify")
print("=" * 78)

ref = None
for step, mas, op, inputs in ESTABLISH:
    st, body = invoke(step, mas, op, inputs, ref)
    ok = st == "200" and '"status":"OK"' in body.replace(" ", "")
    print(f"  {step:4s} {mas}.{op:24s} HTTP {st}  {'OK' if ok else ''}")
    if op == "CREATE_SM_CONTEXT" and st == "200":
        try:
            ref = (json.loads(body).get("outputs") or {}).get("sm_context_ref")
        except Exception:
            pass
        print(f"        smContextRef={ref}")
    if not ok:
        print(f"        {body[:170]}")

print(f"\n  smContextRef = {ref}")
print("\n[NOW] UPN.MODIFY_UP_SESSION  (real QoS GBR/MBR delta)")
st, body = invoke("m1", "UPN", "MODIFY_UP_SESSION", QOS, ref)
modify_ok = st == "200" and '"status":"OK"' in body.replace(" ", "")
print(f"  HTTP {st}  {'OWNER_HTTP_OK' if modify_ok else 'FAILED'}")
print(f"  {body[:300]}")

print("\n[NOW] SC.RELEASE_SM_CONTEXT")
st2, body2 = invoke("r1", "SC", "RELEASE_SM_CONTEXT", {**BASE, "sessionKeys": "sess-1"}, ref)
release_ok = st2 in ("200", "204")
print(f"  HTTP {st2}  {'OWNER_HTTP_OK' if release_ok else 'FAILED'}")
print(f"  {body2[:300]}")

print("\n" + "=" * 78)
print(f"  CREATE (s3..s9) : see above")
print(f"  MODIFY (QoS)    : {'OWNER_HTTP_OK' if modify_ok else 'FAILED'}")
print(f"  RELEASE         : {'OWNER_HTTP_OK' if release_ok else 'FAILED'}")
print("  (Owner HTTP only; not Host E2E)")
print("=" * 78)

json.dump(
    {"evidenceLevel": "driver-script-diagnostic (direct Owner orchestration; "
                      "NOT Host E2E)",
     "provenance": {
         "capturedAtUtc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
         "script": "scripts/real5gc/skip_s10_lifecycle.py",
     },
     "supi": SUPI, "psi": PSI, "smContextRef": ref,
     "modifyHttp": st, "modifyBody": body[:600],
     "releaseHttp": st2, "releaseBody": body2[:600]},
    open(arguments.out, "w", encoding="utf-8"),
    indent=2, sort_keys=True,
)
