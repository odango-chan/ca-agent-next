#!/usr/bin/env python3
"""DIAGNOSTIC driver — direct Owner orchestration; NOT Host E2E evidence.

Drive the real OES establish plan step by step via the orchestration invoke API.

The OES plan (establish/pdu-internet-v3.json) is a fixed 14-step catalogue
sequence. The orchestration endpoint invokes ONE catalogue op at a time, which is
how an NW-Agent drives the plan. No CA Agent Next Host/Runtime is involved.

This still depends on the SMF's async PFCP completion path: per phase-report.md
§5, UPN.CREATE_UP_SESSION parks the frame, the UPF reply must run the
smf_mas_on_southbound completion hook, and if the parked frame is never completed
(early returns / no N4 timer) the PFCP response cannot advance the session. So
driving the plan here cannot by itself make a QoS Modify succeed.

Lab-only hardcoded parameters; never product configuration.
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
PATH = "/nsmf-mas-orchestration/v1/invoke"
SUPI, PSI = "imsi-999700000000001", 1
SESSION_REF = f"{SUPI}:{PSI}"


def invoke(step_id: str, mas: str, op: str, inputs: dict, sm_context_ref: str | None = None):
    payload = {
        "sessionRef": SESSION_REF,
        "stepId": step_id,
        "mas": mas,
        "op": op,
        "idempotencyKey": str(uuid.uuid4()),
        "inputs": inputs,
    }
    if sm_context_ref:
        payload["smContextRef"] = sm_context_ref
    body = json.dumps(payload).encode()

    conn = h2.connection.H2Connection(
        config=h2.config.H2Configuration(client_side=True)
    )
    sock = socket.create_connection((SMF, PORT), timeout=60)
    conn.initiate_connection()
    sock.sendall(conn.data_to_send())
    conn.send_headers(
        stream_id=1,
        headers=[
            (":method", "POST"),
            (":scheme", "http"),
            (":authority", f"{SMF}:{PORT}"),
            (":path", PATH),
            ("content-type", "application/json"),
            ("content-length", str(len(body))),
            ("x-openamsm-orch-token", TOKEN),
        ],
    )
    conn.send_data(1, body, end_stream=True)
    sock.sendall(conn.data_to_send())

    status, data = None, b""
    for _ in range(400):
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
            elif isinstance(event, h2.events.DataReceived):
                data += event.data
                conn.acknowledge_received_data(
                    event.flow_controlled_length, event.stream_id
                )
        sock.sendall(conn.data_to_send())
        if status is not None and data:
            break
    sock.close()
    try:
        parsed = json.loads(data) if data else None
    except json.JSONDecodeError:
        parsed = {"raw": data.decode(errors="replace")[:300]}
    return status, parsed


# Fixed arguments per catalogue op (from the Owner typed binding wire contract).
BASE = {"ue_identity": SUPI, "psi": str(PSI), "dnn": "internet", "sNssai": {"sst": 1, "sd": "000001"}}

STEPS = [
    ("s1", "SC", "VALIDATE_SUBSCRIPTION", {**BASE, "subSummary": "{}"}),
    ("s2", "SAA", "SECONDARY_AUTH", {"ue_identity": SUPI, "required": "0"}),
    ("s3", "SC", "CREATE_SM_CONTEXT", {**BASE, "subSummary": "{}"}),
    ("s3r", "SC", "REGISTER_UECM", {"ue_identity": SUPI, "psi": str(PSI), "sessionKeys": "sess-1"}),
    ("s4", "UPS", "DECIDE_ANCHOR", {"dnn": "internet", "sNssai": {"sst": 1}}),
    ("s5", "IAM", "ALLOCATE_ADDRESS", {"dnn": "internet", "allocator": "LOCAL_POOL", "upAnchorReady": "1"}),
    ("s3p", "PA", "CREATE_SM_POLICY", {**BASE, "pdu_session_type": "IPV4", "sessionKeys": "sess-1"}),
    ("s7", "CA", "CREATE_CHARGING", {"ue_identity": SUPI, "psi": str(PSI), "ratingGroupRefs": "default"}),
    ("s8", "UPN", "CREATE_UP_SESSION", {"upIntent": "{}", "upAnchorReady": "1",
                                       "ueAddrAllocated": "1", "dnn": "internet",
                                       "sNssai": {"sst": 1}, "pdu_session_type": "IPV4"}),
    ("s9", "IAM", "CONFIRM_ADDRESS", {"dnn": "internet", "allocator": "LOCAL_POOL"}),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="oes-plan-drive-evidence.json")
    arguments = parser.parse_args()

    print("=" * 78)
    print("Drive OES establish plan via orchestration invoke")
    print(f"  owner: {SMF}:{PORT}   session: {SESSION_REF}")
    print("=" * 78)

    sm_context_ref = None
    results = []
    for step, mas, op, inputs in STEPS:
        status, body = invoke(step, mas, op, inputs, sm_context_ref)
        label = f"{mas}.{op}"
        ok = status == "200" and (body or {}).get("status") == "OK"
        outs = (body or {}).get("outputs") or {}
        print(f"  {step:5s} {label:28s} HTTP {status:4}  {'OK' if ok else ''}")
        if outs:
            print(f"        outputs: {json.dumps(outs)[:220]}")
        if not ok and body:
            print(f"        body: {json.dumps(body)[:220]}")
        results.append((step, label, status, body))

        # Capture the smContextRef produced by CREATE_SM_CONTEXT so later steps
        # bind to the same session.
        if op == "CREATE_SM_CONTEXT" and ok:
            sm_context_ref = outs.get("sm_context_ref")
            print(f"        smContextRef={sm_context_ref}")

        if op == "CREATE_UP_SESSION" and ok:
            if outs.get("n4_seid"):
                print(f"        n4Seid={outs.get('n4_seid')}  PFCP session up")
            else:
                print(
                    "        PFCP request accepted; completion not confirmed "
                    "(see phase-report.md §5)"
                )
            break
        if op == "CREATE_UP_SESSION" and not ok:
            print("        CREATE_UP_SESSION did not succeed; stopping.")

    print()
    print("=" * 78)
    reached_upn = any(
        lbl == "UPN.CREATE_UP_SESSION" and st == "200" and (bd or {}).get("status") == "OK"
        for _step, lbl, st, bd in results
    )
    print(f"  CREATE_UP_SESSION owner-http ok: {reached_upn}")
    print(f"  smContextRef: {sm_context_ref}")

    with open(arguments.out, "w", encoding="utf-8") as handle:
        json.dump(
            {
                "evidenceLevel": (
                    "driver-script-diagnostic (direct Owner orchestration; "
                    "NOT Host E2E)"
                ),
                "provenance": {
                    "capturedAtUtc": time.strftime(
                        "%Y-%m-%dT%H:%M:%SZ", time.gmtime()
                    ),
                    "script": "scripts/real5gc/oes_plan_drive.py",
                },
                "sessionRef": SESSION_REF,
                "smContextRef": sm_context_ref,
                "userPlaneEstablished": reached_upn,
                "steps": [
                    {"stepId": s, "op": l, "http": st, "body": bd}
                    for s, l, st, bd in results
                ],
            },
            handle,
            indent=2,
            sort_keys=True,
        )
        handle.write("\n")
    print(f"\nwrote {arguments.out}")
    return 0 if reached_upn else 1


if __name__ == "__main__":
    raise SystemExit(main())
