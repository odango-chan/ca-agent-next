#!/usr/bin/env python3
"""Reference conformance runner for the NAS Release Request Codec READ output.

This is a design-repo conformance artifact, not Provider product code. It
validates the normative schema plus the cross-field invariants that standard
JSON Schema cannot express. Requires the `jsonschema` package.

Run:
    python validate_codec_output_conformance.py
"""

from __future__ import annotations

import json
import pathlib
import sys

try:
    from jsonschema import Draft202012Validator
except ImportError:  # pragma: no cover - dependency is documented in the header.
    print("jsonschema is required: pip install jsonschema", file=sys.stderr)
    raise SystemExit(2)


HERE = pathlib.Path(__file__).resolve().parent
SCHEMA_PATH = HERE / "nas-pdu-session-release-request-output.schema.json"
FIXTURES_PATH = HERE / "nas-pdu-session-release-request-output.conformance.json"


def invariant_errors(instance: dict) -> list[str]:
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

    raw_count = sum(1 for d in diagnostics if d["code"] == "RAW_BYTES_PRESERVED")
    if raw_count != 1:
        errors.append(f"RAW_BYTES_PRESERVED count {raw_count} != 1")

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


def main() -> int:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    fixtures = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)

    failures = 0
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

        errors = invariant_errors(instance)
        invariants_valid = not errors
        if invariants_valid != case["expectInvariantsValid"]:
            failures += 1
            print(f"FAIL {case_id}: invariants_valid={invariants_valid}, expected={case['expectInvariantsValid']}")
            for error in errors[:5]:
                print("  invariant:", error)
            continue

        print(f"OK   {case_id}: schema valid, invariants={invariants_valid}")

    if failures:
        print(f"\n{failures} conformance case(s) failed", file=sys.stderr)
        return 1
    print(f"\nall {len(fixtures['cases'])} conformance cases passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())