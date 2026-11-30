#!/usr/bin/env python3
"""Reference conformance runner for the private Catalog v3 artifactSlots object.

This is a design-repo conformance artifact, not Provider product code. It
validates the normative schema plus same-direction slot uniqueness and the
Codec fixed mapping that standard JSON Schema cannot express. Requires the
`jsonschema` package.

Run:
    python validate_artifact_slots_conformance.py
"""

from __future__ import annotations

import json
import pathlib
import sys

try:
    from jsonschema import Draft202012Validator
except ImportError:  # pragma: no cover
    print("jsonschema is required: pip install jsonschema", file=sys.stderr)
    raise SystemExit(2)


HERE = pathlib.Path(__file__).resolve().parent
SCHEMA_PATH = HERE / "artifact-slots.schema.json"
FIXTURES_PATH = HERE / "artifact-slots.conformance.json"

CODEC_INPUT = {
    "slot": "n1Message",
    "pointer": "/n1_sm",
    "mediaType": "application/vnd.3gpp.5gnas",
    "required": True,
}


def invariant_errors(case: dict, instance: dict) -> list[str]:
    errors: list[str] = []
    inputs = instance["inputs"]
    outputs = instance["outputs"]

    for direction, entries in (("inputs", inputs), ("outputs", outputs)):
        slots = [entry["slot"] for entry in entries]
        if len(slots) != len(set(slots)):
            errors.append(f"{direction} slot values are not unique: {slots}")

    if case.get("codec") is True:
        if inputs != [CODEC_INPUT]:
            errors.append(f"Codec inputs must be exactly {CODEC_INPUT}, got {inputs}")
        if outputs != []:
            errors.append(f"Codec outputs must be exactly [], got {outputs}")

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

        errors = invariant_errors(case, instance)
        invariants_valid = not errors
        if invariants_valid != case["expectInvariantsValid"]:
            failures += 1
            print(f"FAIL {case_id}: invariants_valid={invariants_valid}, expected={case['expectInvariantsValid']}")
            for error in errors[:4]:
                print("  invariant:", error)
            continue

        print(f"OK   {case_id}: schema valid, invariants={invariants_valid}")

    if failures:
        print(f"\n{failures} artifactSlots conformance case(s) failed", file=sys.stderr)
        return 1
    print(f"\nall {len(fixtures['cases'])} artifactSlots conformance cases passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())