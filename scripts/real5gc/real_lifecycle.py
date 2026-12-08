#!/usr/bin/env python3
"""Direct Owner MAS-orchestration calls against a real OpenAMSM SMF.

DIAGNOSTIC driver — direct Owner HTTP; NOT Host E2E evidence.

  Create  -> SC.CREATE_SM_CONTEXT
  Modify  -> UPN.MODIFY_UP_SESSION  (QoS GBR/MBR delta)
  Release -> SC.RELEASE_SM_CONTEXT

Same UE/SUPI/PSI/session generation throughout.

It does NOT go through the CA Agent Next Host/Runtime: it posts hand-built
requests to the Owner HTTP endpoint, so its output is Owner-level evidence only
and must never be reported as Host E2E. The Host execution path is covered by the
unit / Mock E2E gates, not by this script.

Usage:
  uv run --no-sync --locked --group dev --extra plugins python scripts/real5gc/real_lifecycle.py \
      --smf 10.30.20.4 --token change-me --git-head e013c0c9 \
      --out artifacts/real-lifecycle-evidence.json
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

import h2.config
import h2.connection
import h2.events

PATH = "/nsmf-mas-orchestration/v1/invoke"


@dataclass
class OwnerCall:
    phase: str
    step_id: str
    mas: str
    op: str
    inputs: dict[str, Any]
    http: str | None = None
    body: dict[str, Any] | None = None
    error: str | None = None
    request: dict[str, Any] = field(default_factory=dict)

    def ok(self) -> bool:
        return self.http == "200" and (self.body or {}).get("status") == "OK"


def invoke(host: str, port: int, token: str, call: OwnerCall) -> OwnerCall:
    payload = {
        "sessionRef": call.request["sessionRef"],
        "stepId": call.step_id,
        "mas": call.mas,
        "op": call.op,
        "idempotencyKey": call.request["idempotencyKey"],
        "inputs": call.inputs,
    }
    body = json.dumps(payload).encode()
    try:
        conn = h2.connection.H2Connection(
            config=h2.config.H2Configuration(client_side=True)
        )
        sock = socket.create_connection((host, port), timeout=30)
        conn.initiate_connection()
        sock.sendall(conn.data_to_send())
        conn.send_headers(
            stream_id=1,
            headers=[
                (":method", "POST"),
                (":scheme", "http"),
                (":authority", f"{host}:{port}"),
                (":path", PATH),
                ("content-type", "application/json"),
                ("content-length", str(len(body))),
                ("x-openamsm-orch-token", token),
            ],
        )
        conn.send_data(1, body, end_stream=True)
        sock.sendall(conn.data_to_send())
        status: str | None = None
        data = b""
        for _ in range(120):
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
        call.http = status
        try:
            call.body = json.loads(data) if data else None
        except json.JSONDecodeError:
            call.body = {"raw": data.decode(errors="replace")[:400]}
    except OSError as exc:
        call.error = f"{type(exc).__name__}: {exc}"
    return call


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smf", default="10.30.20.4")
    parser.add_argument("--port", type=int, default=7777)
    parser.add_argument("--token", default="change-me")
    parser.add_argument("--supi", default="imsi-999700000000001")
    parser.add_argument("--psi", default="1")
    parser.add_argument("--git-head", default="")
    parser.add_argument("--out", required=True)
    arguments = parser.parse_args()

    session_ref = f"{arguments.supi}:{arguments.psi}"

    def make(phase: str, step: str, mas: str, op: str, inputs: dict) -> OwnerCall:
        return OwnerCall(
            phase=phase,
            step_id=step,
            mas=mas,
            op=op,
            inputs=inputs,
            request={
                "sessionRef": session_ref,
                "idempotencyKey": str(uuid.uuid4()),
            },
        )

    calls = [
        make(
            "create",
            "s3",
            "SC",
            "CREATE_SM_CONTEXT",
            {
                "ue_identity": arguments.supi,
                "psi": arguments.psi,
                "dnn": "internet",
                "sNssai": {"sst": 1},
                "subSummary": "{}",
            },
        ),
        make(
            "modify",
            "c-apply",
            "UPN",
            "MODIFY_UP_SESSION",
            {
                "qos_flows_delta": "1",
                "qfi": "9",
                "five_qi": "9",
                "gfbr_ul": "100 Mbps",
                "gfbr_dl": "200 Mbps",
                "mfbr_ul": "200 Mbps",
                "mfbr_dl": "400 Mbps",
            },
        ),
        make(
            "release",
            "r-sc",
            "SC",
            "RELEASE_SM_CONTEXT",
            {"release": "1", "finalize": "1", "trigger": "UE_REQUESTED"},
        ),
    ]

    print(f"session: {session_ref}   owner: {arguments.smf}:{arguments.port}")
    print()
    for call in calls:
        invoke(arguments.smf, arguments.port, arguments.token, call)
        if call.error:
            print(f"  {call.phase:8s} {call.mas}.{call.op:24s} ERROR {call.error}")
        else:
            rendered = json.dumps(call.body, sort_keys=True)
            print(
                f"  {call.phase:8s} {call.mas}.{call.op:24s} HTTP {call.http} "
                f"{rendered[:220]}"
            )

    print()
    verdicts = {call.phase: call.ok() for call in calls}
    print("  Owner HTTP level only (NOT Host E2E):")
    for phase, ok in verdicts.items():
        print(f"  {phase.upper():8s} {'OWNER_HTTP_OK' if ok else 'OWNER_HTTP_FAILED'}")

    evidence = {
        "kind": "DirectOwnerMasOrchestrationEvidence",
        "evidenceLevel": (
            "owner-direct-http (NOT Host E2E; SC.CREATE_SM_CONTEXT is not PDU "
            "Session Establishment)"
        ),
        "provenance": {
            "gitHead": arguments.git_head,
            "capturedAtUtc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "command": " ".join(sys.argv),
            "script": "scripts/real5gc/real_lifecycle.py",
        },
        "ownerEndpoint": f"http://{arguments.smf}:{arguments.port}{PATH}",
        "transport": "h2c prior-knowledge",
        "supi": arguments.supi,
        "psi": arguments.psi,
        "sessionRef": session_ref,
        "phases": [
            {
                "phase": call.phase,
                "mas": call.mas,
                "op": call.op,
                "stepId": call.step_id,
                "http": call.http,
                "ownerResponse": call.body,
                "inputs": call.inputs,
                "error": call.error,
                "ownerHttpOk": call.ok(),
            }
            for call in calls
        ],
        "ownerHttpVerdicts": {
            "createSmContext": verdicts.get("create", False),
            "modify": verdicts.get("modify", False),
            "releaseSmContext": verdicts.get("release", False),
        },
        "ownerHttpAllOk": all(verdicts.values()),
    }
    with open(arguments.out, "w", encoding="utf-8") as handle:
        json.dump(evidence, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(f"\nwrote {arguments.out}")
    return 0 if all(verdicts.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
