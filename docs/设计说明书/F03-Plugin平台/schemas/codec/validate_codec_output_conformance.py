#!/usr/bin/env python3
"""Reference conformance runner for the SR-026 Codec READ output profiles.

This is a design-repo conformance artifact, not Provider product code. It
validates each normative schema plus the cross-field invariants that standard
JSON Schema cannot express, and it re-checks every embedded golden vector
(sha256 of the declared hex and byte length vs rawLength).

Profiles:
  * nas-pdu-session-release-request      0xD1 Release Request (Provider 2.0.0 first batch)
  * nas-pdu-session-modification-request 0xC9 Requested QoS (never carries 5QI)
  * nas-pdu-session-modification-command 0xCB Authorized QoS (the authoritative 5QI source)

Requires the `jsonschema` package.

Run:
    python validate_codec_output_conformance.py
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys

try:
    from jsonschema import Draft202012Validator
except ImportError:  # pragma: no cover - dependency is documented in the header.
    print("jsonschema is required: pip install jsonschema", file=sys.stderr)
    raise SystemExit(2)


HERE = pathlib.Path(__file__).resolve().parent

# TS 24.501 5GSM message types used to distinguish "known but out of scope"
# from "undefined". Kept explicit so the distinction is normative and testable.
KNOWN_5GSM_MESSAGE_TYPES = frozenset(
    {0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCC,
     0xD1, 0xD2, 0xD3, 0xD4, 0xD6}
)

MODIFICATION_NOT_QUALIFIED_CODES = frozenset(
    {
        "NAS_QOS_OPERATION_OUT_OF_SCOPE",
        "NAS_QOS_FLOW_EXTENSION_UNSUPPORTED",
        "NAS_MULTIPLE_QOS_FLOWS",
        "NAS_QOS_TARGET_INCOMPLETE",
        "NAS_QOS_PARAMETER_UNSUPPORTED",
        "NAS_BITRATE_OUT_OF_RANGE",
        "NAS_BITRATE_ORDER_INVALID",
    }
)

RAW = "RAW_BYTES_PRESERVED"


# --------------------------------------------------------------------------- #
# Release Request profile (0xD1) - unchanged Provider 2.0.0 semantics.
# --------------------------------------------------------------------------- #
def release_invariant_errors(instance: dict) -> list[str]:
    errors: list[str] = []
    q = instance["qualification"]
    status = instance["status"]
    raw_length = instance["rawLength"]
    total_bits = q["totalBits"]
    consumed_bits = q["consumedBits"]
    diagnostics = instance["diagnostics"]

    if total_bits != raw_length * 8:
        errors.append(f"totalBits {total_bits} != rawLength*8 {raw_length * 8}")
    if not (0 <= consumed_bits <= total_bits):
        errors.append(f"consumedBits {consumed_bits} outside 0..{total_bits}")

    if status == "INVALID":
        if consumed_bits != 0:
            errors.append(f"INVALID requires consumedBits=0, got {consumed_bits}")
        if q["structuralParse"] or q["complete"]:
            errors.append("INVALID requires structuralParse=false and complete=false")
        if "header" in instance or "message" in instance:
            errors.append("INVALID must omit header and message")
        if instance["messageType"] != "UNKNOWN" or instance["messageTypeCode"] != 0:
            errors.append("INVALID requires messageType=UNKNOWN and messageTypeCode=0")
    elif status == "UNSUPPORTED_MESSAGE":
        if consumed_bits != 32:
            errors.append(f"UNSUPPORTED_MESSAGE requires consumedBits=32, got {consumed_bits}")
        if not q["structuralParse"] or q["complete"]:
            errors.append("UNSUPPORTED_MESSAGE requires structuralParse=true and complete=false")
        if q["ieToDo"] != []:
            errors.append("UNSUPPORTED_MESSAGE requires ieToDo == []")
    elif status in {"UNSUPPORTED_IE", "DUPLICATE_IE"}:
        if not (32 <= consumed_bits < total_bits):
            errors.append(
                f"{status} requires 32 <= consumedBits < totalBits, got {consumed_bits}/{total_bits}"
            )
        if not q["structuralParse"] or q["complete"]:
            errors.append(f"{status} requires structuralParse=true and complete=false")
        if q["ieToDo"] != []:
            errors.append(f"{status} requires ieToDo == []")
    elif status == "PARTIAL":
        if consumed_bits != total_bits:
            errors.append(f"PARTIAL requires consumedBits == totalBits, got {consumed_bits}/{total_bits}")
        if not q["structuralParse"] or q["complete"]:
            errors.append("PARTIAL requires structuralParse=true and complete=false")
        if not q["ieToDo"]:
            errors.append("PARTIAL requires non-empty ieToDo")
    elif status in {"SUCCESS", "NOT_QUALIFIED"}:
        if consumed_bits != total_bits:
            errors.append(f"{status} requires consumedBits == totalBits, got {consumed_bits}/{total_bits}")
        if not q["structuralParse"] or not q["complete"]:
            errors.append(f"{status} requires structuralParse=true and complete=true")
        if q["ieToDo"] != []:
            errors.append(f"{status} requires ieToDo == []")

    raw_count = sum(1 for d in diagnostics if d["code"] == RAW)
    if raw_count != 1:
        errors.append(f"{RAW} count {raw_count} != 1")

    if status == "SUCCESS":
        for flag in (
            "complete",
            "qualified",
            "rawPreserved",
            "structuralParse",
            "projectionValid",
            "reencodeEligible",
            "reencodeVerified",
        ):
            if q[flag] is not True:
                errors.append(f"SUCCESS requires {flag}=true")
        if q["ieToDo"] != []:
            errors.append("SUCCESS requires ieToDo == []")
    elif q["qualified"] is not False:
        errors.append(f"non-SUCCESS {status} requires qualified=false")

    if q["reencodeVerified"] and not q["reencodeEligible"]:
        errors.append("reencodeVerified=true requires reencodeEligible=true")

    if q["complete"] is True and status not in {"SUCCESS", "NOT_QUALIFIED"}:
        errors.append(f"{status} must not be complete")

    return errors


# --------------------------------------------------------------------------- #
# Modification profiles (0xC9 requested / 0xCB authorized).
# --------------------------------------------------------------------------- #
def modification_common_errors(instance: dict, *, is_request: bool) -> list[str]:
    errors: list[str] = []
    q = instance["qualification"]
    status = instance["status"]
    raw_length = instance["rawLength"]
    total_bits = q["totalBits"]
    consumed_bits = q["consumedBits"]
    code = instance["messageTypeCode"]
    codes = [d["code"] for d in instance["diagnostics"]]
    others = [c for c in codes if c != RAW]

    profile_capability = (
        "protocol.nas.5gsm.modification-request.decode"
        if is_request
        else "protocol.nas.5gsm.modification-command.decode"
    )
    expected_type = (
        "PDU_SESSION_MODIFICATION_REQUEST"
        if is_request
        else "PDU_SESSION_MODIFICATION_COMMAND"
    )
    expected_code = 201 if is_request else 203
    expected_authority = "REQUESTED_ONLY" if is_request else "AUTHORIZED"
    flow_key = "requestedQosFlow" if is_request else "authorizedQosFlow"
    allowed_success_extra = {"NAS_FIVE_QI_NOT_AUTHORITATIVE"} if is_request else set()

    if total_bits != raw_length * 8:
        errors.append(f"totalBits {total_bits} != rawLength*8 {raw_length * 8}")
    if not (0 <= consumed_bits <= total_bits):
        errors.append(f"consumedBits {consumed_bits} outside 0..{total_bits}")
    if instance["qosAuthority"] != expected_authority:
        errors.append(
            f"{profile_capability} requires qosAuthority={expected_authority}, "
            f"got {instance['qosAuthority']}"
        )

    if codes.count(RAW) != 1:
        errors.append(f"diagnostics must contain exactly one {RAW}, got {codes.count(RAW)}")

    if status == "INVALID":
        if consumed_bits != 0:
            errors.append(f"INVALID requires consumedBits=0, got {consumed_bits}")
        if "header" in instance:
            errors.append("INVALID must omit header")
        if instance["messageType"] != "UNKNOWN" or code != 0:
            errors.append("INVALID requires messageType=UNKNOWN and messageTypeCode=0")
        if q["structuralParse"] or q["complete"] or q["projectionValid"]:
            errors.append("INVALID requires structuralParse=complete=projectionValid=false")
        if len(others) != 1 or others[0] not in {
            "NAS_HEADER_INVALID",
            "NAS_LENGTH_INVALID",
            "NAS_ENCODING_INVALID",
        }:
            errors.append(f"INVALID requires exactly one header/length/encoding code, got {others}")
    else:
        header = instance.get("header")
        if not isinstance(header, dict):
            errors.append(f"{status} requires header")
        else:
            if header["extendedProtocolDiscriminator"] != 46:
                errors.append("header EPD must be 46")
            if not (1 <= header["pduSessionIdentity"] <= 15):
                errors.append("header pduSessionIdentity must be 1..15")
            pti = header["procedureTransactionIdentity"]
            if is_request and not (1 <= pti <= 254):
                errors.append("requested-QoS profile requires PTI 1..254")
            if not is_request and not (0 <= pti <= 254):
                errors.append("authorized-QoS profile requires PTI 0..254")

    if status in {"SUCCESS", "NOT_QUALIFIED"}:
        if instance["messageType"] != expected_type or code != expected_code:
            errors.append(
                f"{status} requires {expected_type}/{expected_code}, "
                f"got {instance['messageType']}/{code}"
            )
        if consumed_bits != total_bits:
            errors.append(f"{status} requires consumedBits == totalBits")
        if not q["structuralParse"] or not q["complete"] or not q["projectionValid"]:
            errors.append(f"{status} requires structuralParse=complete=projectionValid=true")
    elif status == "UNSUPPORTED_MESSAGE":
        if instance["messageType"] != "UNKNOWN":
            errors.append("UNSUPPORTED_MESSAGE requires messageType=UNKNOWN")
        if code == expected_code:
            errors.append("UNSUPPORTED_MESSAGE must not carry the in-profile message type code")
        if consumed_bits != 32:
            errors.append(f"UNSUPPORTED_MESSAGE requires consumedBits=32, got {consumed_bits}")
        if not q["structuralParse"] or q["complete"] or q["projectionValid"]:
            errors.append("UNSUPPORTED_MESSAGE requires structuralParse=true, complete=projectionValid=false")
        expected_diag = (
            "MESSAGE_TYPE_OUT_OF_SCOPE"
            if code in KNOWN_5GSM_MESSAGE_TYPES
            else "MESSAGE_TYPE_UNKNOWN"
        )
        if others != [expected_diag]:
            errors.append(f"UNSUPPORTED_MESSAGE requires [{expected_diag}], got {others}")
    elif status in {"UNSUPPORTED_IE", "DUPLICATE_IE"}:
        if instance["messageType"] != expected_type or code != expected_code:
            errors.append(f"{status} requires {expected_type}/{expected_code}, got {instance['messageType']}/{code}")
        if not (32 <= consumed_bits < total_bits):
            errors.append(f"{status} requires 32 <= consumedBits < totalBits, got {consumed_bits}/{total_bits}")
        if not q["structuralParse"] or q["complete"] or q["projectionValid"]:
            errors.append(f"{status} requires structuralParse=true, complete=projectionValid=false")
        expected_diag = "NAS_UNKNOWN_IEI" if status == "UNSUPPORTED_IE" else "NAS_DUPLICATE_IEI"
        if others != [expected_diag]:
            errors.append(f"{status} requires [{expected_diag}], got {others}")
    elif status == "NOT_QUALIFIED":
        if others and (len(others) != 1 or others[0] not in MODIFICATION_NOT_QUALIFIED_CODES):
            errors.append(
                f"NOT_QUALIFIED requires exactly one {sorted(MODIFICATION_NOT_QUALIFIED_CODES)}, "
                f"got {others}"
            )
        if not others:
            errors.append("NOT_QUALIFIED requires exactly one reason code")

    if status == "SUCCESS":
        if flow_key not in instance:
            errors.append(f"SUCCESS requires {flow_key}")
        else:
            flow = instance[flow_key]
            if is_request:
                try:
                    if int(flow["gfbr_ul"]) > int(flow["mfbr_ul"]):
                        errors.append("SUCCESS requires gfbr_ul <= mfbr_ul (Owner rejects reversed GBR/MBR)")
                    if int(flow["gfbr_dl"]) > int(flow["mfbr_dl"]):
                        errors.append("SUCCESS requires gfbr_dl <= mfbr_dl (Owner rejects reversed GBR/MBR)")
                except (KeyError, ValueError):
                    errors.append(f"SUCCESS {flow_key} must carry numeric decimal bitrates")
            else:
                ratio_keys = ("gfbr_ul", "gfbr_dl", "mfbr_ul", "mfbr_dl")
                present = [k for k in ratio_keys if k in flow]
                if len(present) not in (0, 4):
                    errors.append(
                        "authorized QoS requires either no GBR/MBR (non-GBR) or the complete set; got "
                        + str(present)
                    )
                elif present:
                    try:
                        if int(flow["gfbr_ul"]) > int(flow["mfbr_ul"]):
                            errors.append("authorized SUCCESS requires gfbr_ul <= mfbr_ul")
                        if int(flow["gfbr_dl"]) > int(flow["mfbr_dl"]):
                            errors.append("authorized SUCCESS requires gfbr_dl <= mfbr_dl")
                    except ValueError:
                        errors.append("authorized SUCCESS bitrates must be numeric decimal strings")
        if q["qualified"] is not True:
            errors.append("SUCCESS requires qualified=true")
        if q["complete"] is not True:
            errors.append("SUCCESS requires complete=true")
        if len(others) > 1 or any(c not in allowed_success_extra for c in others):
            errors.append(f"SUCCESS may only add {sorted(allowed_success_extra)}, got {others}")
    else:
        if flow_key in instance:
            errors.append(f"non-SUCCESS {status} must omit {flow_key}")
        if q["qualified"] is not False:
            errors.append(f"non-SUCCESS {status} requires qualified=false")

    if q["complete"] is True and status not in {"SUCCESS", "NOT_QUALIFIED"}:
        errors.append(f"{status} must not be complete")

    if q["rawPreserved"] is not True:
        errors.append("rawPreserved must be true")
    if q["reencodeEligible"] is not False or q["reencodeVerified"] is not False:
        errors.append("lossy projection requires reencodeEligible=false and reencodeVerified=false")
    if q["ieToDo"] != []:
        errors.append("closed first-batch decoder requires ieToDo == []")

    return errors


def modification_request_invariant_errors(instance: dict) -> list[str]:
    return modification_common_errors(instance, is_request=True)


def modification_command_invariant_errors(instance: dict) -> list[str]:
    return modification_common_errors(instance, is_request=False)


# --------------------------------------------------------------------------- #
# Golden-vector re-check shared by every profile that embeds input bytes.
# --------------------------------------------------------------------------- #
def vector_errors(case: dict, instance: dict) -> list[str]:
    errors: list[str] = []
    vector = case.get("vector")
    if not vector:
        return errors
    try:
        raw = bytes.fromhex(vector["hex"])
    except ValueError:
        return ["vector.hex is not valid hex"]
    if len(raw) != instance["rawLength"]:
        errors.append(f"vector byteLength {len(raw)} != rawLength {instance['rawLength']}")
    if vector.get("byteLength") != len(raw):
        errors.append("vector.byteLength does not match the decoded hex length")
    digest = hashlib.sha256(raw).hexdigest()
    if vector.get("sha256") != digest:
        errors.append(f"vector.sha256 {vector.get('sha256')} != recomputed {digest}")
    # The instance header must describe the same bytes the vector carries.
    if "header" in instance:
        h = instance["header"]
        if len(raw) < 4:
            errors.append("vector shorter than the 4-octet 5GSM header")
        else:
            if raw[0] != 0x2E:
                errors.append(f"vector EPD 0x{raw[0]:02x} != 46")
            if raw[1] != h["pduSessionIdentity"]:
                errors.append(f"vector PSI {raw[1]} != header {h['pduSessionIdentity']}")
            if raw[2] != h["procedureTransactionIdentity"]:
                errors.append(f"vector PTI {raw[2]} != header {h['procedureTransactionIdentity']}")
            if raw[3] != instance["messageTypeCode"]:
                errors.append(f"vector type {raw[3]} != messageTypeCode {instance['messageTypeCode']}")
    elif instance.get("status") != "INVALID":
        errors.append("non-INVALID vector case must declare a header matching the bytes")
    return errors


PROFILES = [
    (
        "nas-pdu-session-release-request-output",
        release_invariant_errors,
    ),
    (
        "nas-pdu-session-modification-request-output",
        modification_request_invariant_errors,
    ),
    (
        "nas-pdu-session-modification-command-output",
        modification_command_invariant_errors,
    ),
]


def run_profile(name: str, invariant_fn) -> tuple[int, int]:
    schema_path = HERE / f"{name}.schema.json"
    fixtures_path = HERE / f"{name}.conformance.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    fixtures = json.loads(fixtures_path.read_text(encoding="utf-8"))
    if fixtures.get("schema") != schema_path.name:
        print(f"FAIL {name}: fixtures.schema does not name {schema_path.name}")
        return 1, 0
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)

    failures = 0
    print(f"\n== {name} ==")
    for case in fixtures["cases"]:
        case_id = case["id"]
        instance = case["instance"]
        schema_errors = sorted(validator.iter_errors(instance), key=lambda e: list(e.path))
        schema_valid = not schema_errors
        if schema_valid != case["expectSchemaValid"]:
            failures += 1
            print(f"FAIL {case_id}: schema_valid={schema_valid}, expected={case['expectSchemaValid']}")
            for error in schema_errors[:3]:
                print("  schema:", list(error.path), error.message)
            continue

        if not schema_valid:
            print(f"OK   {case_id}: schema rejected as expected")
            continue

        errors = invariant_fn(instance) + vector_errors(case, instance)
        invariants_valid = not errors
        if invariants_valid != case["expectInvariantsValid"]:
            failures += 1
            print(f"FAIL {case_id}: invariants_valid={invariants_valid}, expected={case['expectInvariantsValid']}")
            for error in errors[:5]:
                print("  invariant:", error)
            continue

        suffix = " + golden vector verified" if case.get("vector") else ""
        print(f"OK   {case_id}: schema valid, invariants={invariants_valid}{suffix}")

    return failures, len(fixtures["cases"])


def main() -> int:
    total_failures = 0
    total_cases = 0
    for name, invariant_fn in PROFILES:
        failures, count = run_profile(name, invariant_fn)
        total_failures += failures
        total_cases += count

    if total_failures:
        print(f"\n{total_failures} conformance case(s) failed", file=sys.stderr)
        return 1
    print(f"\nall {total_cases} conformance cases across {len(PROFILES)} profiles passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
