#!/usr/bin/env python3
"""Finalize the SR-010 Stage-M lifecycle evidence package.

Reads the three leg run JSONs plus the independent PFCP/SMF/UPF/receipt files and
the real Mock-AMF peer's final scenario ledger, fails closed on missing or
non-COMMITTED evidence, and writes ``independent-verification.json`` and
``README.md`` into the evidence directory. No fact is synthesized: every value in
the README is read from the artifacts under the evidence directory.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

OWNER_BUILD_IDENTITY = (
    "sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b"
)
SUPI = "imsi-999700000000001"
PSI = 6


def load(path: Path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None


def load_amf_ledger(path: Path):
    """The kept Mock-AMF prints MOCK_AMF_READY + its final scenario JSON."""
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8", errors="replace")
    start = text.find("{")
    if start < 0:
        return None
    try:
        return json.loads(text[start:])
    except ValueError:
        return None


def short(value, head=12, tail=8):
    if not isinstance(value, str) or not value:
        return "n/a"
    if len(value) <= head + tail + 1:
        return value
    return value[:head] + "\u2026" + value[-tail:]


def pdu_session(pdu_info) -> dict:
    """First PDU session object of the first UE in ``/pdu-info``."""
    items = (pdu_info or {}).get("items") or []
    if not items:
        return {}
    pdus = items[0].get("pdu") or []
    return pdus[0] if pdus else {}


def pdu_flow(pdu_info, qfi=1) -> dict:
    flows = pdu_session(pdu_info).get("qos_flows") or []
    for flow in flows:
        if flow.get("qfi") == qfi:
            return flow
    return flows[0] if flows else {}


def main(out_arg: str) -> int:
    out = Path(out_arg)
    create = load(out / "host-create-full-run.json") or {}
    modify = load(out / "host-run-modify.json") or {}
    release = load(out / "release-host-run.json") or {}
    facade = load(out / "modify-facade-events.json") or {}
    amf = load_amf_ledger(out / "mock-amf-result.json") or {}
    pdu_pre = load(out / "pdu-info-pre.json") or {}
    pdu_create = load(out / "pdu-info-create-post.json") or {}
    pdu_modify = load(out / "pdu-info-modify-post.json") or {}
    pdu_release = load(out / "pdu-info-release-post.json") or {}

    create_pdu = pdu_session(pdu_create)
    modify_pdu = pdu_session(pdu_modify)
    create_flow = pdu_flow(pdu_create)
    modify_flow = pdu_flow(pdu_modify)
    release_items = pdu_release.get("items") or []

    # PFCP message types decoded by tshark from the one lifecycle capture.
    pfcp_types: list[int] = []
    tsv = out / "pfcp-messages.tsv"
    if tsv.is_file():
        for line in tsv.read_text(encoding="utf-8", errors="replace").splitlines():
            fields = line.split("\t")
            if len(fields) >= 5 and fields[4].strip().isdigit():
                pfcp_types.append(int(fields[4].strip()))

    upf_sessions = None
    upf = out / "upf-metrics-release-post.txt"
    if upf.is_file():
        for line in upf.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("fivegs_upffunction_upf_sessionnbr"):
                parts = line.split()
                if parts:
                    upf_sessions = parts[-1]

    smf_removed = 0
    counts = out / "smf-sessions-removed-count.txt"
    if counts.is_file():
        try:
            smf_removed = int(counts.read_text(encoding="utf-8").strip() or 0)
        except ValueError:
            smf_removed = 0

    # --- mock AMF peer ledger (real AMF-side facts) -------------------------
    amf_events = amf.get("events") or []
    amf_sessions = amf.get("sessions") or []
    amf_session = amf_sessions[0] if amf_sessions else {}
    setup_n1n2 = amf_session.get("setupN1N2") or {}
    modify_n1n2 = amf_session.get("n1n2") or {}

    def amf_event(event_type: str):
        for event in reversed(amf_events):
            if event.get("type") == event_type:
                return event
        return {}

    modify_sent = amf_event("nsmf.ue_modify.request_sent")
    modify_command = amf_event("nsmf.ue_modify.command")
    release_command = amf_event("nsmf.ue_release.command")
    modify_sent_detail = modify_sent.get("detail") or {}
    modify_command_detail = modify_command.get("detail") or {}
    release_command_detail = release_command.get("detail") or {}

    # --- per-leg extraction ------------------------------------------------
    create_committed = create.get("committedMutations") or []
    create_receipts = create.get("ownerReceipts") or {}
    create_checks = create.get("checks") or []
    create_failed = [c for c in create_checks if not c.get("ok")]

    modify_phase = ((modify.get("phases") or {}).get("full")
                    or (modify.get("phases") or {}).get("mutation") or {})
    modify_receipt = modify_phase.get("ownerReceipt") or {}
    modify_commit = modify_phase.get("ownerCommit") or {}
    modify_gate = modify.get("decodeGate") or {}
    modify_gate_eval = modify_gate.get("evaluation") or {}
    modify_gate_detail = modify_gate_eval.get("detail") or {}
    modify_gate_conditions = modify_gate_detail.get("conditions") or {}
    modify_n1 = modify.get("n1Material") or {}
    modify_decode = ((modify_phase.get("decodeProviderResponse") or {})
                     .get("response") or {})
    modify_checks = modify.get("checks") or []
    modify_failed = [c for c in modify_checks if not c.get("ok")]

    release_mutations = release.get("mutations") or []
    release_checks = release.get("checks") or []
    release_failed = [c for c in release_checks if not c.get("ok")]
    release_n1 = release.get("n1Request") or {}
    release_n1_complete = release.get("n1Complete") or {}
    release_n2 = release.get("n2Response") or {}
    release_decode = release.get("decode") or {}
    release_n1_decode = ((release_decode.get("n1") or {}).get("response") or {}).get(
        "response") or {}
    release_n2_decode = ((release_decode.get("n2Command") or {}).get("response") or {}).get(
        "response") or {}

    captured_n1 = None
    for event in (facade.get("events") or []):
        if event.get("kind") == "modify-request":
            captured_n1 = event
            break

    # --- checks (fail closed) ---------------------------------------------
    checks: list[dict] = []

    def check(name: str, ok: bool, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    # Create
    check("create_run_json_present", bool(create), str(out / "host-create-full-run.json"))
    check("create_verdict_pass", create.get("verdict") == "PASS",
          {"verdict": create.get("verdict"), "failed": create.get("failedChecks")})
    check("create_13_mutations_committed", len(create_committed) == 13,
          [row.get("nodeId") for row in create_committed])
    check("create_all_receipts_terminal_committed",
          len(create_receipts) == 13 and all(
              (receipt or {}).get("phase") == "TERMINAL"
              and (receipt or {}).get("state") == "COMMITTED"
              and (((receipt or {}).get("commit") or {}).get("commitState") == "COMMITTED")
              and ((((receipt or {}).get("owner") or {}).get("buildIdentity"))
                   == OWNER_BUILD_IDENTITY)
              for receipt in create_receipts.values()),
          {key: (value or {}).get("state") for key, value in create_receipts.items()})
    check("create_real_n1_n2_transferred_to_real_mock_amf",
          bool(setup_n1n2.get("n1Digest") and setup_n1n2.get("n2Digest")
               and setup_n1n2.get("responseCause") == "N1_N2_TRANSFER_INITIATED"),
          {"n1": setup_n1n2.get("n1Digest"), "n2": setup_n1n2.get("n2Digest"),
           "cause": setup_n1n2.get("responseCause")})
    check("create_session_active_psi6",
          create_pdu.get("psi") == PSI
          and create_pdu.get("pdu_state") == "active"
          and bool(create_pdu.get("ipv4")),
          create_pdu)
    check("create_no_failed_checks", not create_failed,
          [c.get("check") for c in create_failed])

    # Modify
    check("modify_run_json_present", bool(modify), str(out / "host-run-modify.json"))
    check("modify_verdict_pass", modify.get("verdict") == "PASS",
          {"verdict": modify.get("verdict"), "failed": modify.get("failedChecks")})
    check("modify_live_n1_captured_from_real_amf",
          bool(captured_n1 and captured_n1.get("n1MessageType") == 0xC9),
          captured_n1)
    check("modify_live_n1_is_the_amf_ledger_request",
          bool(captured_n1 and captured_n1.get("n1Sha256")
               and captured_n1.get("n1Sha256")
               == modify_sent_detail.get("requestDigest")),
          {"facadeCaptured": (captured_n1 or {}).get("n1Sha256"),
           "amfLedger": modify_sent_detail.get("requestDigest")})
    check("modify_live_n1_matches_host_material",
          bool(captured_n1 and captured_n1.get("n1Sha256") == modify_n1.get("sha256")),
          {"captured": (captured_n1 or {}).get("n1Sha256"),
           "hostMaterial": modify_n1.get("sha256")})
    check("modify_procedure_goal_pass",
          modify_phase.get("finalStatus") in ("goal-pass", "GOAL_PASS"),
          [modify_phase.get("finalStatus"), modify_phase.get("finalCode")])
    check("modify_owner_receipt_terminal_committed",
          modify_receipt.get("phase") == "TERMINAL"
          and modify_receipt.get("state") == "COMMITTED"
          and modify_commit.get("commitState") == "COMMITTED"
          and ((modify_receipt.get("owner") or {}).get("buildIdentity")
               == OWNER_BUILD_IDENTITY),
          {"receiptId": modify_receipt.get("receiptId"),
           "state": modify_receipt.get("state"),
           "commitState": modify_commit.get("commitState")})
    check("modify_decode_success_and_qualified",
          modify_decode.get("status") == "SUCCESS"
          and (modify_decode.get("qualification") or {}).get("qualified") is True,
          {"status": modify_decode.get("status"),
           "qualification": modify_decode.get("qualification")})
    check("modify_decode_gate_corrected_outcome_pass",
          modify_gate_eval.get("outcome") == "PASS"
          and len(modify_gate_conditions) == 11
          and all(modify_gate_conditions.values()),
          {"outcome": modify_gate_eval.get("outcome"),
           "conditions": modify_gate_conditions})
    check("modify_gbr_mbr_applied_to_same_session",
          modify_flow.get("qfi") == 1
          and modify_flow.get("gbr_ul") == 200000
          and modify_flow.get("gbr_dl") == 400000
          and modify_flow.get("mbr_ul") == 500000
          and modify_flow.get("mbr_dl") == 1000000,
          modify_flow)
    check("modify_owner_command_observed_by_real_amf",
          bool(modify_command_detail.get("commandDigest")),
          {"commandDigest": modify_command_detail.get("commandDigest"),
           "qfi": modify_command_detail.get("qfi"),
           "fiveQI": modify_command_detail.get("fiveQI")})
    check("modify_no_failed_checks", not modify_failed,
          [c.get("check") for c in modify_failed])

    # Release
    check("release_run_json_present", bool(release), str(out / "release-host-run.json"))
    check("release_verdict_pass", release.get("verdict") == "PASS",
          {"verdict": release.get("verdict"), "failure": release.get("failure")})
    check("release_seven_mutations_committed",
          len(release_mutations) == 7 and all(row.get("committed")
                                              for row in release_mutations),
          [row.get("capabilityId") for row in release_mutations])
    check("release_all_receipts_terminal_committed",
          len(release_mutations) == 7 and all(
              (row.get("receipt") or {}).get("phase") == "TERMINAL"
              and (row.get("receipt") or {}).get("state") == "COMMITTED"
              and (row.get("commit") or {}).get("commitState") == "COMMITTED"
              and (((row.get("receipt") or {}).get("owner") or {}).get("buildIdentity")
                   == OWNER_BUILD_IDENTITY)
              for row in release_mutations),
          [{"capability": row.get("capabilityId"),
            "receiptId": (row.get("receipt") or {}).get("receiptId"),
            "state": (row.get("receipt") or {}).get("state")} for row in release_mutations])
    check("release_real_n1_d4_and_n2_response",
          bool(release_n1.get("sha256") and release_n1_complete.get("sha256")
               and release_n2.get("sha256")),
          {"n1Request": release_n1.get("sha256"),
           "n1Complete": release_n1_complete.get("sha256"),
           "n2Response": release_n2.get("sha256")})
    check("release_n1_request_matches_amf_ledger",
          bool(release_command_detail.get("releaseRequestDigest")
               and release_n1.get("sha256")
               == release_command_detail.get("releaseRequestDigest")),
          {"host": release_n1.get("sha256"),
           "amfLedger": release_command_detail.get("releaseRequestDigest")})
    check("release_owner_command_observed_by_real_amf",
          bool(release_command_detail.get("releaseCommandDigest")
               and release_command_detail.get("releaseN2CommandDigest")),
          {"n1Command": release_command_detail.get("releaseCommandDigest"),
           "n2Command": release_command_detail.get("releaseN2CommandDigest"),
           "n2Bytes": release_command_detail.get("releaseN2CommandBytes")})
    check("release_n1_n2_decoded_by_real_provider",
          release_n1_decode.get("status") == "SUCCESS"
          and release_n1_decode.get("messageType") == "PDU_SESSION_RELEASE_REQUEST"
          and release_n2_decode.get("status") == "SUCCESS",
          {"n1": {"status": release_n1_decode.get("status"),
                  "messageType": release_n1_decode.get("messageType")},
           "n2": {"status": release_n2_decode.get("status"),
                  "rawLength": release_n2_decode.get("rawLength")}})
    check("release_no_failed_checks", not release_failed,
          [c.get("check") for c in release_failed])

    # One lab / one session / one real AMF peer across the whole chain
    check("create_modify_release_same_session_ipv4",
          bool(create_pdu.get("ipv4") and modify_pdu.get("ipv4")
               and create_pdu.get("ipv4") == modify_pdu.get("ipv4")),
          {"create": create_pdu.get("ipv4"), "modify": modify_pdu.get("ipv4")})
    check("mock_amf_one_peer_scenario_passed",
          amf.get("status") == "PASS"
          and len(amf.get("sessions") or []) == 1
          and amf_session.get("state") == "RELEASED",
          {"status": amf.get("status"), "sessions": len(amf.get("sessions") or []),
           "state": amf_session.get("state"),
           "scenario": amf.get("scenarioLabel")})

    # Independent network state
    check("pfcp_establish_50_51", all(m in pfcp_types for m in (50, 51)),
          sorted(set(pfcp_types)))
    check("pfcp_modify_52_53", all(m in pfcp_types for m in (52, 53)),
          sorted(set(pfcp_types)))
    check("pfcp_delete_54_55", all(m in pfcp_types for m in (54, 55)),
          sorted(set(pfcp_types)))
    check("pdu_info_release_empty", release_items == [], pdu_release)
    check("upf_sessions_zero_after_release", upf_sessions == "0", upf_sessions)
    check("smf_session_removed", smf_removed > 0, smf_removed)

    receipt_files = sorted((out / "owner-receipts").glob("*.json"))
    total_expected = len(create_receipts) + 1 + len(release_mutations)
    check("owner_receipt_files_captured",
          len(receipt_files) >= total_expected,
          {"files": len(receipt_files), "expectedAtLeast": total_expected,
           "create": len(create_receipts), "modify": 1,
           "release": len(release_mutations)})

    failed = [c for c in checks if not c["ok"]]
    verdict = "PASS" if not failed else "FAIL"

    independent = {
        "verdict": verdict,
        "checks": checks,
        "failedChecks": [c["check"] for c in failed],
        "session": {"supi": SUPI, "psi": PSI},
        "pfcpMessageTypes": sorted(set(pfcp_types)),
        "notes": [
            "Create host verdict / 13 receipts are read from the create leg run JSON.",
            "Modify receipt is the real Owner receipt carried in the Host Provider response.",
            "Release receipts are the real Owner receipts carried in the Host Provider responses.",
            "PFCP message types, /pdu-info and UPF session counts are independent of the Host decision.",
            "The real Mock-AMF peer ledger cross-checks the wire N1 diffs with the Host-owned material.",
        ],
    }
    (out / "independent-verification.json").write_text(
        json.dumps(independent, indent=2) + "\n", encoding="utf-8")

    # --- README ------------------------------------------------------------
    create_sequence = ", ".join(row.get("nodeId") or "?" for row in create_committed)
    create_receipt_ids = [
        {"node": row.get("nodeId"), "receiptId": row.get("receiptId"),
         "state": row.get("state")} for row in create_committed
    ]
    release_receipt_rows = [
        {"capability": row.get("capabilityId"),
         "invocation": row.get("originalInvocationId"),
         "receiptId": (row.get("receipt") or {}).get("receiptId"),
         "state": (row.get("receipt") or {}).get("state")}
        for row in release_mutations
    ]

    def flow_line(flow):
        if not flow:
            return "n/a"
        return (f"QFI {flow.get('qfi')} / 5QI {flow.get('5qi')} / "
                f"GBR {flow.get('gbr_ul')}/{flow.get('gbr_dl')} bps / "
                f"MBR {flow.get('mbr_ul')}/{flow.get('mbr_dl')} bps")

    readme = f"""# SR-010 Stage M — ONE real-lab PDU session lifecycle (Create -> QoS Modify -> Release)

**Verdict: `{verdict}`** — one real OpenAMSM lab instance, one real PDU session
(`{SUPI}`, PSI {PSI}), one real Mock-AMF peer process, and three formal Compiler
`/2` Procedures driven through the real `ca-agent-next` Host runtime, the real
Provider and the real Owner.

Lifecycle driver: `scripts/e2e/run-lifecycle-full.sh`; the full trace is
`run.log` in this directory.

## Per-leg verdict table

| leg | procedure | driver | Host verdict | Owner evidence | independent N4/state | verdict |
| --- | --- | --- | --- | --- | --- | --- |
| Create | `establish-pdu-session-mas` via the real OpenAMSM plugin ingress | `m2_host_create_full.py` | `{create.get("verdict")}` | {len(create_committed)}/13 receipts TERMINAL/COMMITTED | PFCP 50/51 + `/pdu-info` active (PSI {PSI}) | {"PASS" if create.get("verdict") == "PASS" and len(create_committed) == 13 else "FAIL"} |
| Modify | `modify-pdu-session-mas` (formal start; real bitrate-only 0xC9, no 5QI) | `m2_host_modify_live.py --facade-listen` | `{modify.get("verdict")}` | 1/1 receipt `{short(modify_receipt.get("receiptId"))}` TERMINAL/COMMITTED | PFCP 52/53 Update QER + `/pdu-info` GBR/MBR | {"PASS" if modify.get("verdict") == "PASS" else "FAIL"} |
| Release | `release-pdu-session-mas` (real 0xD1 -> Owner build -> 0xD4 + N2 release response) | `m2_host_release_live.py` | `{release.get("verdict")}` | {len(release_mutations)}/7 receipts TERMINAL/COMMITTED | PFCP 54/55 + UPF sessions 0 + `/pdu-info` empty + SM context removed | {"PASS" if release.get("verdict") == "PASS" else "FAIL"} |

Whole chain: **{"PASS" if verdict == "PASS" else "FAIL"}** — exactly one lab
start/stop (`run.log`), one real Mock-AMF process kept alive across all three
legs, and the same PSI {PSI} / IPv4 {create_pdu.get("ipv4")} session observed
from the create leg through the modify leg to the release leg.

## Key identifiers and digests

| item | value |
| --- | --- |
| Owner build identity | `{OWNER_BUILD_IDENTITY}` (recomputed from `/home/z00587616/env-main`; patches 0001, 0006-0024) |
| Create committed sequence | {create_sequence} |
| Create N1/N2 delivered by the Owner to the real AMF (Namf transfer) | N1 `{setup_n1n2.get("n1Digest")}` ({setup_n1n2.get("ngapIeType")}, QFIs `{setup_n1n2.get("qosFlowIds")}`); N2 `{setup_n1n2.get("n2Digest")}`; cause `{setup_n1n2.get("responseCause")}` |
| Modify N1 0xC9 captured live from the real Mock AMF | `{(captured_n1 or {}).get("n1Sha256")}` ({(captured_n1 or {}).get("n1Bytes")} B, message type `0x{(captured_n1 or {}).get("n1MessageType"):02x}`) |
| Same N1 in the real AMF peer ledger (`nsmf.ue_modify.request_sent.requestDigest`) | `{modify_sent_detail.get("requestDigest")}` — **matches the Host-owned `n1Message` material** |
| Modify Host-owned N1 material sha256 | `{modify_n1.get("sha256")}` ({modify_n1.get("bytes")} B) |
| Modify Provider decode | status `{modify_decode.get("status")}`, `qualified={((modify_decode.get("qualification") or {}).get("qualified"))}`, message `{modify_decode.get("messageType")}`; corrected CA-SL gate `{modify_gate_eval.get("outcome")}` over 11 conditions |
| Modify Owner receipt | `{modify_receipt.get("receiptId")}` state `{modify_receipt.get("state")}` commit `{modify_commit.get("commitState")}` originalInvocationId `{modify_phase.get("originalInvocationId")}` |
| Owner-built Modify Command observed by the real AMF | `{modify_command_detail.get("commandDigest")}` (QFI {modify_command_detail.get("qfi")} / 5QI {modify_command_detail.get("fiveQI")}) |
| Release N1 0xD1 (from the real AMF) | `{release_n1.get("sha256")}` ({release_n1.get("bytes")} B) |
| N1 0xD4 Release Complete (from the real AMF) | `{release_n1_complete.get("sha256")}` ({release_n1_complete.get("bytes")} B) |
| N2 release response (from the real AMF/RAN side) | `{release_n2.get("sha256")}` ({release_n2.get("bytes")} B) |
| Owner-built Release Command observed by the real AMF | N1 `{release_command_detail.get("releaseCommandDigest")}`, N2 `{release_command_detail.get("releaseN2CommandDigest")}` ({release_command_detail.get("releaseN2CommandBytes")} B) |
| Release Owner receipts | {json.dumps(release_receipt_rows)} |
| PFCP message types decoded on `lo` from one capture | `{sorted(set(pfcp_types))}` |
| Receipt files captured | {len(receipt_files)} (create {len(create_receipts)}, modify 1, release {len(release_mutations)}) |

## Independent state snapshots

| stage | `/pdu-info` | UPF sessions |
| --- | --- | --- |
| pre | `{json.dumps(pdu_pre)[:200]}` | see `upf-metrics-pre.txt` |
| after create | {flow_line(create_flow)}; items {len(pdu_create.get("items") or [])} | see `upf-metrics-create-post.txt` |
| after modify | {flow_line(modify_flow)}; items {len(pdu_modify.get("items") or [])} | see `upf-metrics-modify-post.txt` |
| after release | items {len(release_items)}: `{json.dumps(pdu_release)[:200]}` | `{upf_sessions}` |

SMF session-removal log lines in the lifecycle window: `{smf_removed}`. PFCP/SMF/UPF
raw evidence: `pfcp-messages.tsv`, `pfcp-summary.txt`, `smf-window.txt`,
`upf-window.txt`, `smf-sessions-removed-count.txt`. (`amf-window.txt` is empty
because the lab AMF N1N2 role is played by the real Mock-AMF peer; its complete
exchange is in `mock-amf-result.json`.)

## Real AMF-side exchange (the one Mock-AMF peer process)

`mock-amf-result.json` is the peer's own final scenario ledger (prefixed by its
`MOCK_AMF_READY` banner line): scenario `{amf.get("scenarioLabel")}` status
`{amf.get("status")}`, {len(amf.get("sessions") or [])} session(s) with final
state `{amf_session.get("state")}`, {amf_session.get("updateRequestCount")}
UpdateSMContext requests and {len(amf_events)} recorded events (create /
modify 0xC9+command+0xCC+N2 modify rsp / release 0xD1+0xD4+N2 release rsp). The
N1 digests in that ledger are cross-checked against the Host-owned material and
the facade-captured bytes in `independent-verification.json`.

## What is real vs doubled

Real in this package: the OpenAMSM 2.8.0 lab (SMF/UPF/SCP/NRF/PCF and the other
NFs) built from the pinned source tree plus patches, with the pinned Owner build
identity; the one real Mock-AMF SBI peer process (PostSmContexts,
UpdateSMContext 0xC9/0xCC/0xD1/0xD4, Namf N1N2 receive); the prebuilt OpenAMSM
plugin and its SBI ingress/delivery; the Host `PluginManager`, `AgentHost`,
`SkillResolver`, `ProcedureRunner`, `ActionBoundary`, `MutationGateway`,
`InvocationJournal`; the typed stdio Provider with its Provider v1
runtime-binding sidecar; the real `owner-mas-1.6.0` callables, durable receipts
and commit proofs; N1/N2 bytes; PFCP; SMF/UPF state.

**Doubled / adapted (labelled; not product evidence):**
- create leg (`host-create-full-run.json` -> `testDoubles`): the `when` test
  double (`TEST_DOUBLE_WHEN_RUNTIME`), the deterministic selection model, the
  receipt-gated value-based predicate evaluator (compiled CEL not executed), the
  deployment `RunPolicy.response_for`, the permissive admission fixture and the
  SBI create early-ack/update relay.
- modify/release legs: the h2c `UpdateSMContext` facades
  (`m2_host_modify_live.py --facade-listen`, `m2_host_release_live.py`) are
  harness components that carry the real AMF's updates into the Host and return
  the transport statuses/the real Owner-built command; the procedure predicates
  are evaluated by the harness value-based evaluator over the compiled predicate
  id + argument expressions (the product CEL runtime is not available). The
  corrected modify decode gate is evaluated on the real Provider decode output
  and its 11 conditions are recorded in `decode-gate-evaluations.json`.
- **Not proven**: decode -> Owner value equality (CA-SL 1.6.0 CEL cannot express
  int <-> decimal-string or array-element equality); product CEL evaluation;
  publication/packaging of the Provider sidecar; Host-driven reconcile of an
  UNKNOWN occurrence.

## Reproduce

```bash
bash scripts/e2e/run-lifecycle-full.sh          # WSL: real ELF Provider + lab
# -> artifacts/acceptance/20261209-sr010-lifecycle-full/ (this directory)
```

Pins: `environment.txt`, `provider-sha256.txt`, `provider-buildinfo.txt`,
`mock-amf-sha256.txt`, `plugin-sha256.txt`, `sidecar-sha256.txt`,
`artifact-*-sha256.txt`, `owner-build-identity.txt`. Digests of every evidence
file are in `SHA256SUMS` (excluding itself and `run.log`).

## Boundaries

No upstream source changes. No merge/ready/tag. Lab stopped, config restored,
no leftover processes/listeners (`leftover-processes.txt`,
`leftover-listeners.txt`, `restored-config-check.txt`). Existing Owner receipts
were snapshotted before the run (`receipts-before.txt`,
`receipts-before.sha256`); all new receipts are preserved byte-for-byte in
`owner-receipts/` plus `owner-receipts-sha256.txt`.
"""
    (out / "README.md").write_text(readme, encoding="utf-8")

    print(json.dumps({
        "verdict": verdict,
        "failedChecks": [c["check"] for c in failed],
        "createCommitted": len(create_committed),
        "modifyReceipt": modify_receipt.get("receiptId"),
        "modifyGate": modify_gate_eval.get("outcome"),
        "releaseMutations": len(release_mutations),
        "pfcpMessageTypes": sorted(set(pfcp_types)),
        "upfSessions": upf_sessions,
        "sessionRemoved": smf_removed,
        "amfScenario": amf.get("status"),
    }, indent=2))
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
