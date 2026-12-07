"""D1a module tests: structural only, not published Bundle interop (SR-004)."""

from __future__ import annotations

import copy
import json
import unittest

from ca_agent_next.skills._compiler2_artifact import (
    ARTIFACT_API,
    LANGUAGE_TARGET,
    Compiler2LayoutError,
    load_compiler2_layout,
)

PREFIX = "skills/example/compiled/"
PROCEDURE = PREFIX + "procedure.json"
INGRESS = PREFIX + "ingress-links.json"
CHECKED = PREFIX + "when-checked-expr.pb"
DESCRIPTOR = PREFIX + "when-descriptor-set.pb"
G4_ROOT = PREFIX + "request-schema.json"

# This tiny Schema checks consumer Schema-injection behavior; it is NOT an
# official Compiler Schema or an authority for product acceptance.
FIXTURE_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "required": [
        "apiVersion",
        "languageTarget",
        "generator",
        "validationScope",
        "dependencyClosure",
        "skills",
        "outputFiles",
    ],
    "properties": {
        "apiVersion": {"type": "string"},
        "languageTarget": {"type": "string"},
        "generator": {"type": "object"},
        "validationScope": {"type": "object"},
        "dependencyClosure": {"type": "array"},
        "skills": {"type": "array"},
        "outputFiles": {"type": "array"},
    },
    "additionalProperties": False,
}


def fixture() -> tuple[dict, dict[str, bytes]]:
    binding = {
        "capabilityId": "urn:example:run",
        "dependencyId": "mas",
        "stablePackageId": "urn:owner:example",
        "owner": "owner.example",
        "callableId": "EXAMPLE.RUN",
        "kind": "operation",
        "effect": "MUTATION",
        "inputSchemaRef": "urn:example:run-in",
        "outputSchemaRef": "urn:example:run-out",
    }
    manifest = {
        "apiVersion": ARTIFACT_API,
        "languageTarget": LANGUAGE_TARGET,
        "validationScope": {
            "status": "STATIC_LANGUAGE_VALIDATION",
            "validatedPasses": ["static-check"],
            "notValidated": ["runtime-execution"],
        },
        "generator": {"name": "ca-skill-compiler", "version": "3.0.0"},
        "dependencyClosure": [
            {
                "dependencyId": "mas",
                "stablePackageId": "urn:owner:example",
                "version": "1.6.0",
                "publisher": {"id": "owner.example", "kind": "owner"},
                "callableExports": [
                    {"kind": "operation", "id": "EXAMPLE.RUN", "owner": "owner.example"}
                ],
                "schemaExports": [],
            }
        ],
        "skills": [
            {
                "name": "example",
                "sourceFiles": ["skills/example/SKILL.md"],
                "compiledFiles": [PROCEDURE, INGRESS],
                "capabilityBindings": [binding],
            }
        ],
        "outputFiles": [
            {"path": PROCEDURE, "role": "procedure"},
            {"path": INGRESS, "role": "ingress-links"},
        ],
    }
    return manifest, {PROCEDURE: b"{}", INGRESS: b"{}"}


def load(
    document: dict, output_files: dict[str, bytes], schema: dict | None = None
):
    return load_compiler2_layout(
        json.dumps(document).encode("utf-8"),
        output_files,
        official_manifest_schema=FIXTURE_SCHEMA if schema is None else schema,
    )


class Compiler2LayoutTests(unittest.TestCase):
    def setUp(self) -> None:
        self.document, self.files = fixture()

    def assert_code(self, code: str, document: dict | None = None,
                    files: dict[str, bytes] | None = None) -> None:
        with self.assertRaises(Compiler2LayoutError) as caught:
            load(self.document if document is None else document,
                 self.files if files is None else files)
        self.assertEqual(code, caught.exception.code)

    def test_minimum_compiler2_layout_is_indexed_and_immutable(self) -> None:
        index = load(self.document, self.files)
        self.assertEqual({ "example" }, set(index.skills))
        self.assertEqual(PROCEDURE, index.skills["example"].procedure_path)
        self.assertEqual(INGRESS, index.skills["example"].ingress_links_path)
        self.assertEqual(
            "EXAMPLE.RUN",
            index.skills["example"].capability_bindings["urn:example:run"]["callableId"],
        )
        with self.assertRaises(TypeError):
            index.skills["other"] = index.skills["example"]
        with self.assertRaises(TypeError):
            index.skills["example"].capability_bindings["urn:example:run"]["effect"] = "READ"

    def test_valid_compiler_artifact_without_procedure_is_indexed(self) -> None:
        # Compiler v3.0.0 internal/sl16/build.go emits procedure.json only
        # when checked.Procedure is not None; ingress-links.json is unconditional.
        item = self.document["skills"][0]
        item["compiledFiles"].remove(PROCEDURE)
        self.document["outputFiles"] = [
            entry for entry in self.document["outputFiles"] if entry["path"] != PROCEDURE
        ]
        del self.files[PROCEDURE]
        layout = load(self.document, self.files)
        self.assertIsNone(layout.skills["example"].procedure_path)
        self.assertEqual(INGRESS, layout.skills["example"].ingress_links_path)

    def test_reject_legacy_or_wrong_language(self) -> None:
        self.document["apiVersion"] = "connectionagent.io/compiler-artifact/v1alpha5"
        self.assert_code("ARTIFACT_API_UNSUPPORTED")
        self.document["apiVersion"] = ARTIFACT_API
        self.document["languageTarget"] = "connectionagent.io/v1alpha5"
        self.assert_code("ARTIFACT_API_UNSUPPORTED")

    def test_reject_wrong_generator(self) -> None:
        self.document["generator"]["name"] = "other-compiler"
        self.assert_code("ARTIFACT_API_UNSUPPORTED")

    def test_reject_json_duplicate_keys_and_bad_bytes(self) -> None:
        duplicate = (
            b'{"apiVersion":"connectionagent.io/compiler-artifact/2",'
            b'"apiVersion":"connectionagent.io/compiler-artifact/2"}'
        )
        for raw in (duplicate, b"{broken", b"\xff"):
            with self.subTest(raw=raw):
                with self.assertRaises(Compiler2LayoutError) as caught:
                    load_compiler2_layout(
                        raw, self.files, official_manifest_schema=FIXTURE_SCHEMA
                    )
                self.assertEqual("MANIFEST_INVALID", caught.exception.code)

    def test_reject_schema_violation_or_bad_installed_schema(self) -> None:
        self.document["unknown"] = "not in fixture schema"
        self.assert_code("MANIFEST_INVALID")
        self.document.pop("unknown")
        with self.assertRaises(Compiler2LayoutError) as caught:
            load(self.document, self.files, {"type": "not-a-valid-type"})
        self.assertEqual("MANIFEST_SCHEMA_INVALID", caught.exception.code)

    def test_reject_missing_or_undeclared_output(self) -> None:
        self.assert_code("OUTPUT_FILES_INVALID", files={PROCEDURE: b"{}"})
        more = dict(self.files)
        more[PREFIX + "other.json"] = b"{}"
        self.assert_code("OUTPUT_FILES_INVALID", files=more)

    def test_reject_empty_output_and_path_traversal(self) -> None:
        files = dict(self.files)
        files[INGRESS] = b""
        self.assert_code("OUTPUT_FILES_INVALID", files=files)
        files = {PROCEDURE: b"{}", "skills/example/compiled/../bad": b"{}"}
        self.assert_code("OUTPUT_FILES_INVALID", files=files)

    def test_reject_duplicate_declared_output(self) -> None:
        self.document["outputFiles"].append(copy.deepcopy(self.document["outputFiles"][0]))
        self.assert_code("OUTPUT_FILES_INVALID")

    def test_reject_wrong_skill_or_wrong_role(self) -> None:
        self.document["skills"][0]["compiledFiles"] = [
            "skills/other/compiled/procedure.json", INGRESS
        ]
        self.assert_code("SKILL_LAYOUT_INVALID")
        self.document["skills"][0]["compiledFiles"] = [PROCEDURE, INGRESS]
        self.document["outputFiles"][1]["role"] = "procedure"
        self.assert_code("SKILL_LAYOUT_INVALID")

    def test_reject_orphan_output(self) -> None:
        extra = PREFIX + "unreferenced.json"
        self.document["outputFiles"].append({"path": extra, "role": "script-schema"})
        self.files[extra] = b"{}"
        self.assert_code("OUTPUT_FILES_INVALID")

    def test_reject_ambiguous_dependency_and_missing_binding(self) -> None:
        self.document["dependencyClosure"].append(
            copy.deepcopy(self.document["dependencyClosure"][0])
        )
        self.assert_code("DEPENDENCY_INVALID")
        self.document["dependencyClosure"].pop()
        self.document["skills"][0]["capabilityBindings"][0]["callableId"] = "NOT.PUBLIC"
        self.assert_code("CAPABILITY_BINDING_INVALID")

    def test_reject_stale_binding_package_and_duplicate_capability(self) -> None:
        binding = self.document["skills"][0]["capabilityBindings"][0]
        binding["stablePackageId"] = "urn:owner:stale"
        self.assert_code("CAPABILITY_BINDING_INVALID")
        binding["stablePackageId"] = "urn:owner:example"
        self.document["skills"][0]["capabilityBindings"].append(copy.deepcopy(binding))
        self.assert_code("CAPABILITY_BINDING_INVALID")

    def test_reject_two_capabilities_for_one_callable(self) -> None:
        original = self.document["skills"][0]["capabilityBindings"][0]
        other = copy.deepcopy(original)
        other["capabilityId"] = "urn:example:other"
        self.document["skills"][0]["capabilityBindings"].append(other)
        self.assert_code("CAPABILITY_BINDING_INVALID")

    def test_reject_duplicate_callable_export(self) -> None:
        exports = self.document["dependencyClosure"][0]["callableExports"]
        exports.append(copy.deepcopy(exports[0]))
        self.assert_code("CAPABILITY_BINDING_INVALID")

    def test_reject_same_callable_export_id_with_different_owner(self) -> None:
        exports = self.document["dependencyClosure"][0]["callableExports"]
        shadow = copy.deepcopy(exports[0])
        shadow["owner"] = "another.owner"
        exports.append(shadow)
        self.assert_code("CAPABILITY_BINDING_INVALID")

    def test_reject_mutating_observation(self) -> None:
        binding = self.document["skills"][0]["capabilityBindings"][0]
        binding["kind"] = "observation"
        binding["effect"] = "MUTATION"
        self.document["dependencyClosure"][0]["callableExports"][0]["kind"] = "observation"
        self.assert_code("CAPABILITY_BINDING_INVALID")

    def test_when_bytes_and_roles_are_pinned_to_skill(self) -> None:
        item = self.document["skills"][0]
        item["compiledFiles"].extend([CHECKED, DESCRIPTOR])
        item["when"] = {
            "checkedExprPath": CHECKED,
            "descriptorSetPath": DESCRIPTOR,
            "sourcePath": "skills/example/assurance/contract.yaml",
            "sourceRange": {
                "startLine": 1, "startColumn": 1, "endLine": 1, "endColumn": 100
            },
        }
        self.document["outputFiles"].extend([
            {"path": CHECKED, "role": "when-checked-expr"},
            {"path": DESCRIPTOR, "role": "when-descriptor-set"},
        ])
        self.files[CHECKED] = b"checked-expr-fixture"
        self.files[DESCRIPTOR] = b"descriptor-fixture"
        layout = load(self.document, self.files)
        self.assertEqual((CHECKED, DESCRIPTOR), layout.skills["example"].when_paths)
        self.document["outputFiles"][-1]["role"] = "script-schema"
        self.assert_code("SKILL_LAYOUT_INVALID")

    def test_g4_root_requires_declared_compiled_file(self) -> None:
        self.document["skills"][0]["requestSchema"] = {
            "sourceRef": "schemas/request.schema.yaml",
            "rootDialect": "g4",
            "rootLocation": {"artifactPath": G4_ROOT},
            "resources": [],
        }
        self.assert_code("SKILL_LAYOUT_INVALID")


if __name__ == "__main__":
    unittest.main()
