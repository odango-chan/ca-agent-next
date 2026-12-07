"""D1a module tests: structural only, not published Bundle interop (SR-004)."""

from __future__ import annotations

import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from ca_agent_next.skills._assurance_preflight import (
    AssurancePreflightError,
    preflight_compiler2_artifact,
)
from ca_agent_next.skills import (
    CatalogError,
    CatalogErrorCode,
    SkillCatalog,
    SkillImportError,
    SkillImporter,
)

from ca_agent_next.skills._compiler2_artifact import (
    ARTIFACT_API,
    LANGUAGE_TARGET,
    Compiler2LayoutError,
    load_compiler2_layout,
)

PREFIX = "skills/example/compiled/"
PROCEDURE = PREFIX + "procedure.json"
INGRESS = PREFIX + "ingress-links.json"
DESCRIPTOR = PREFIX + "request-schema/descriptor.json"
G4_ROOT = PREFIX + "request-schema/g4/root.json"
G4_RESOURCE = PREFIX + "request-schema/g4/resources/1.json"
CHECKED = PREFIX + "when.checked.pb"
WHEN_DESCRIPTOR = PREFIX + "when.types.pb"
SCRIPT = PREFIX + "scripts/example.py"
SCRIPT_SCHEMA = PREFIX + "scripts/schemas/1.json"
SCRIPT_SCHEMA_2 = PREFIX + "scripts/schemas/2.json"

# Controlled raw bytes, not ``write_text``: the latter applies platform
# newline translation (CRLF on Windows) and would make the byte-level
# assertions below platform-dependent. The product's byte validation is
# intentionally NOT relaxed; only the fixture write is pinned to LF.
SAMPLE_SKILL_MD_BYTES = (
    b"---\nname: example\ndescription: Example skill.\n---\n# Example\n"
)
OTHER_SKILL_MD_BYTES = b"---\nname: other\ndescription: Different skill.\n---\n"

# This tiny Schema checks consumer Schema-injection behavior; it is NOT an
# official Compiler Schema or an authority for product acceptance. The real
# official `artifact-manifest.schema.json` is exercised by the separate
# `OfficialManifestSchemaTests` below when the pinned release is available.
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
                "schemaExports": [
                    {"id": "urn:example:run-in", "dialect": "g4"},
                    {"id": "urn:example:run-out", "dialect": "g4"},
                ],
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

    def test_reject_unresolved_capability_schema_refs(self) -> None:
        # The official Compiler rejects this as CAPABILITY_SCHEMA_MISMATCH; the
        # Runtime reader must not accept a binding whose Schemas do not resolve.
        binding = self.document["skills"][0]["capabilityBindings"][0]
        for field_name in ("inputSchemaRef", "outputSchemaRef"):
            with self.subTest(field=field_name):
                original = binding[field_name]
                binding[field_name] = "urn:ghost:schema"
                self.assert_code("CAPABILITY_BINDING_INVALID")
                binding[field_name] = original

    def test_reject_duplicate_schema_export_identity(self) -> None:
        exports = self.document["dependencyClosure"][0]["schemaExports"]
        exports.append(copy.deepcopy(exports[0]))
        self.assert_code("CAPABILITY_BINDING_INVALID")

    def test_when_bytes_and_roles_are_pinned_to_skill(self) -> None:
        item = self.document["skills"][0]
        item["compiledFiles"].extend([CHECKED, WHEN_DESCRIPTOR])
        item["when"] = {
            "checkedExprPath": CHECKED,
            "descriptorSetPath": WHEN_DESCRIPTOR,
            "sourcePath": "skills/example/assurance/contract.yaml",
            "sourceRange": {
                "startLine": 1, "startColumn": 1, "endLine": 1, "endColumn": 100
            },
        }
        self.document["outputFiles"].extend([
            {"path": CHECKED, "role": "when-checked-expr"},
            {"path": WHEN_DESCRIPTOR, "role": "when-descriptor-set"},
        ])
        self.files[CHECKED] = b"checked-expr-fixture"
        self.files[WHEN_DESCRIPTOR] = b"descriptor-fixture"
        layout = load(self.document, self.files)
        self.assertEqual((CHECKED, WHEN_DESCRIPTOR), layout.skills["example"].when_paths)
        self.assertEqual(
            "skills/example/assurance/contract.yaml",
            layout.skills["example"].when.source_path,
        )
        self.assertEqual((1, 1, 1, 100), layout.skills["example"].when.source_range)
        self.document["outputFiles"][-1]["role"] = "script-schema"
        self.assert_code("SKILL_LAYOUT_INVALID")

    def test_reject_foreign_when_source_path(self) -> None:
        # README: when.sourcePath is exactly this Skill's Contract.
        item = self.document["skills"][0]
        item["compiledFiles"].extend([CHECKED, WHEN_DESCRIPTOR])
        item["when"] = {
            "checkedExprPath": CHECKED,
            "descriptorSetPath": WHEN_DESCRIPTOR,
            "sourcePath": "skills/evil/assurance/contract.yaml",
            "sourceRange": {
                "startLine": 1, "startColumn": 1, "endLine": 1, "endColumn": 2
            },
        }
        self.document["outputFiles"].extend([
            {"path": CHECKED, "role": "when-checked-expr"},
            {"path": WHEN_DESCRIPTOR, "role": "when-descriptor-set"},
        ])
        self.files[CHECKED] = b"x"
        self.files[WHEN_DESCRIPTOR] = b"y"
        self.assert_code("SKILL_LAYOUT_INVALID")

    def test_when_program_must_match_compiled_files(self) -> None:
        # A declared when must have both compiled files; the files must not
        # exist without the declaration either.
        item = self.document["skills"][0]
        item["when"] = {
            "checkedExprPath": CHECKED,
            "descriptorSetPath": WHEN_DESCRIPTOR,
            "sourcePath": "skills/example/assurance/contract.yaml",
            "sourceRange": {
                "startLine": 1, "startColumn": 1, "endLine": 1, "endColumn": 2
            },
        }
        self.assert_code("SKILL_LAYOUT_INVALID")
        item.pop("when")
        item["compiledFiles"].extend([CHECKED, WHEN_DESCRIPTOR])
        self.document["outputFiles"].extend([
            {"path": CHECKED, "role": "when-checked-expr"},
            {"path": WHEN_DESCRIPTOR, "role": "when-descriptor-set"},
        ])
        self.files[CHECKED] = b"x"
        self.files[WHEN_DESCRIPTOR] = b"y"
        self.assert_code("SKILL_LAYOUT_INVALID")

    def test_g4_root_requires_declared_compiled_file(self) -> None:
        self.document["skills"][0]["requestSchema"] = {
            "sourceRef": "schemas/request.schema.yaml",
            "rootDialect": "g4",
            "rootLocation": {"artifactPath": G4_ROOT},
            "resources": [],
        }
        self.assert_code("SKILL_LAYOUT_INVALID")

    def _declare_g4(self, resources: list[dict] | None = None) -> None:
        item = self.document["skills"][0]
        compiled = [PROCEDURE, INGRESS, DESCRIPTOR, G4_ROOT]
        outputs = [
            {"path": PROCEDURE, "role": "procedure"},
            {"path": INGRESS, "role": "ingress-links"},
            {"path": DESCRIPTOR, "role": "request-schema-descriptor"},
            {"path": G4_ROOT, "role": "request-schema-g4-root"},
        ]
        for entry in resources or []:
            compiled.append(entry["artifactPath"])
            outputs.append(
                {"path": entry["artifactPath"], "role": "request-schema-g4-resource"}
            )
        item["compiledFiles"] = compiled
        item["requestSchema"] = {
            "sourceRef": "schemas/request.schema.yaml",
            "rootDialect": "g4",
            "rootLocation": {"artifactPath": G4_ROOT},
            "resources": resources or [],
        }
        self.document["outputFiles"] = outputs
        files = {PROCEDURE: b"{}", INGRESS: b"{}", DESCRIPTOR: b"{}", G4_ROOT: b"{}"}
        for entry in resources or []:
            files[entry["artifactPath"]] = b"{}"
        self.files = files

    def test_g4_closure_is_indexed(self) -> None:
        self._declare_g4([{"dialect": "g4", "artifactPath": G4_RESOURCE}])
        layout = load(self.document, self.files)
        schema = layout.skills["example"].request_schema
        self.assertEqual("g4", schema.root_dialect)
        self.assertEqual(G4_ROOT, schema.root_artifact_path)
        self.assertEqual((G4_RESOURCE,), schema.resource_paths)
        self.assertEqual(DESCRIPTOR, schema.descriptor_path)

    def test_g4_requires_descriptor(self) -> None:
        self._declare_g4()
        # Drop the declaration first so the mismatch is a Skill-layout defect
        # rather than an undeclared output file.
        self.document["skills"][0]["requestSchema"].pop("rootLocation")
        self.assert_code("MANIFEST_INVALID")
        self.document["skills"][0]["requestSchema"]["rootLocation"] = {
            "artifactPath": G4_ROOT
        }
        self.document["outputFiles"] = [
            entry
            for entry in self.document["outputFiles"]
            if entry["path"] != DESCRIPTOR
        ]
        self.document["skills"][0]["compiledFiles"].remove(DESCRIPTOR)
        del self.files[DESCRIPTOR]
        self.assert_code("SKILL_LAYOUT_INVALID")

    def test_g4_resource_must_belong_to_this_skill(self) -> None:
        # A Schema closure must never escape into another Skill's compiled files.
        self._declare_g4()
        foreign = "skills/other/compiled/request-schema/g4/resources/1.json"
        self.document["skills"][0]["requestSchema"]["resources"] = [
            {"dialect": "g4", "artifactPath": foreign}
        ]
        self.assert_code("SKILL_LAYOUT_INVALID")

    def test_g4_resource_must_be_declared(self) -> None:
        self._declare_g4()
        self.document["skills"][0]["requestSchema"]["resources"] = [
            {"dialect": "g4", "artifactPath": PREFIX + "request-schema/g4/resources/9.json"}
        ]
        self.assert_code("SKILL_LAYOUT_INVALID")

    def test_g4_orphan_resource_is_rejected(self) -> None:
        self._declare_g4([{"dialect": "g4", "artifactPath": G4_RESOURCE}])
        self.document["skills"][0]["requestSchema"]["resources"] = []
        self.assert_code("SKILL_LAYOUT_INVALID")

    def test_descriptor_without_request_schema_is_rejected(self) -> None:
        self.document["skills"][0]["compiledFiles"].append(DESCRIPTOR)
        self.document["outputFiles"].append(
            {"path": DESCRIPTOR, "role": "request-schema-descriptor"}
        )
        self.files[DESCRIPTOR] = b"{}"
        self.assert_code("SKILL_LAYOUT_INVALID")

    def test_oas3_closure_requires_root_and_dependency(self) -> None:
        item = self.document["skills"][0]
        dep = self.document["dependencyClosure"][0]
        dep["publisher"] = {"id": "oas.publisher", "kind": "3gpp-common"}
        dep["schemaExports"].append({"id": "urn:oas:root", "dialect": "openapi-3.0"})
        root = {
            "dependencyId": "mas",
            "sourceFile": "openapi/common.yaml",
            "pointer": "#/components/schemas/Root",
        }
        item["compiledFiles"].append(DESCRIPTOR)
        self.document["outputFiles"].append(
            {"path": DESCRIPTOR, "role": "request-schema-descriptor"}
        )
        self.files[DESCRIPTOR] = b"{}"
        item["requestSchema"] = {
            "sourceRef": "schemas/request.schema.yaml",
            "rootDialect": "openapi-3.0",
            "rootLocation": copy.deepcopy(root),
            "resources": [{"dialect": "openapi-3.0", **copy.deepcopy(root)}],
        }
        layout = load(self.document, self.files)
        self.assertEqual(
            "openapi-3.0", layout.skills["example"].request_schema.root_dialect
        )

        item["requestSchema"]["resources"] = []
        self.assert_code("SKILL_LAYOUT_INVALID")
        item["requestSchema"]["resources"] = [{"dialect": "openapi-3.0", **root}]
        item["requestSchema"]["rootLocation"]["dependencyId"] = "ghost"
        item["requestSchema"]["resources"] = [
            {"dialect": "openapi-3.0", "dependencyId": "ghost",
             "sourceFile": "openapi/common.yaml",
             "pointer": "#/components/schemas/Root"}
        ]
        self.assert_code("SKILL_LAYOUT_INVALID")

    def test_oas3_rejects_local_g4_files_and_mixed_dialects(self) -> None:
        item = self.document["skills"][0]
        dep = self.document["dependencyClosure"][0]
        dep["schemaExports"].append({"id": "urn:oas:root", "dialect": "openapi-3.0"})
        root = {
            "dependencyId": "mas",
            "sourceFile": "openapi/common.yaml",
            "pointer": "#/components/schemas/Root",
        }
        item["compiledFiles"].extend([DESCRIPTOR, G4_ROOT])
        self.document["outputFiles"].extend([
            {"path": DESCRIPTOR, "role": "request-schema-descriptor"},
            {"path": G4_ROOT, "role": "request-schema-g4-root"},
        ])
        self.files[DESCRIPTOR] = b"{}"
        self.files[G4_ROOT] = b"{}"
        item["requestSchema"] = {
            "sourceRef": "schemas/request.schema.yaml",
            "rootDialect": "openapi-3.0",
            "rootLocation": copy.deepcopy(root),
            "resources": [{"dialect": "openapi-3.0", **copy.deepcopy(root)}],
        }
        self.assert_code("SKILL_LAYOUT_INVALID")
        item["compiledFiles"] = [PROCEDURE, INGRESS, DESCRIPTOR]
        self.document["outputFiles"] = [
            entry
            for entry in self.document["outputFiles"]
            if entry["path"] != G4_ROOT
        ]
        del self.files[G4_ROOT]
        item["requestSchema"]["resources"] = [
            {"dialect": "g4", "artifactPath": G4_ROOT}
        ]
        self.assert_code("SKILL_LAYOUT_INVALID")

    def test_context_bindings_are_resolved(self) -> None:
        item = self.document["skills"][0]
        dep = self.document["dependencyClosure"][0]
        item["contextBindings"] = [
            {
                "name": "ue",
                "dependencyId": "mas",
                "stablePackageId": "urn:owner:example",
                "schemaId": "urn:example:run-in",
                "dialect": "g4",
                "schemaPath": "schemas/ue.schema.yaml",
            }
        ]
        layout = load(self.document, self.files)
        self.assertEqual("ue", layout.skills["example"].context_bindings["ue"].name)
        self.assertEqual(
            "urn:example:run-in",
            layout.skills["example"].context_bindings["ue"].schema_id,
        )

        cases = {
            "ghost-dependency": {"dependencyId": "ghost"},
            "unknown-schema": {"schemaId": "urn:ghost"},
            "dialect-mismatch": {"dialect": "openapi-3.0"},
            "package-mismatch": {"stablePackageId": "urn:owner:other"},
        }
        for label, override in cases.items():
            with self.subTest(label=label):
                binding = {
                    "name": "ue",
                    "dependencyId": "mas",
                    "stablePackageId": "urn:owner:example",
                    "schemaId": "urn:example:run-in",
                    "dialect": "g4",
                    "schemaPath": "schemas/ue.schema.yaml",
                }
                binding.update(override)
                item["contextBindings"] = [binding]
                self.assert_code("CONTEXT_BINDING_INVALID")

    def test_scripts_are_indexed_and_fail_closed(self) -> None:
        item = self.document["skills"][0]
        item["compiledFiles"].extend([SCRIPT, SCRIPT_SCHEMA, SCRIPT_SCHEMA_2])
        self.document["outputFiles"].extend([
            {"path": SCRIPT, "role": "script-source"},
            {"path": SCRIPT_SCHEMA, "role": "script-schema"},
            {"path": SCRIPT_SCHEMA_2, "role": "script-schema"},
        ])
        self.files[SCRIPT] = b"# script\n"
        self.files[SCRIPT_SCHEMA] = b"{}"
        self.files[SCRIPT_SCHEMA_2] = b"{}"
        item["scripts"] = [
            {
                "scriptId": "normalize",
                "purpose": "transform",
                "entrypoint": "run",
                "sourcePath": "scripts/normalize.py",
                "artifactPath": SCRIPT,
                "inputSchema": {
                    "sourcePath": "schemas/in.schema.yaml",
                    "artifactPath": SCRIPT_SCHEMA,
                    "resources": [],
                },
                "outputSchema": {
                    "sourcePath": "schemas/out.schema.yaml",
                    "artifactPath": SCRIPT_SCHEMA_2,
                    "resources": [],
                },
            }
        ]
        layout = load(self.document, self.files)
        self.assertEqual(
            SCRIPT_SCHEMA_2, layout.skills["example"].scripts["normalize"].output_schema_path
        )

        # An escaping Package-relative source is rejected, not silently indexed.
        item["scripts"][0]["sourcePath"] = "scripts/../../escape.py"
        self.assert_code("SCRIPT_BINDING_INVALID")
        item["scripts"][0]["sourcePath"] = "scripts/normalize.py"

        # A predicate must not declare an output Schema.
        item["scripts"][0]["purpose"] = "predicate"
        self.assert_code("SCRIPT_BINDING_INVALID")
        item["scripts"][0]["purpose"] = "transform"

        # An unbound compiled Script file is an orphan.
        item["scripts"] = []
        self.assert_code("SCRIPT_BINDING_INVALID")

    def test_evidence_guarantees_are_resolved(self) -> None:
        item = self.document["skills"][0]
        dep = self.document["dependencyClosure"][0]
        dep["evidenceGuaranteeExports"] = [
            {
                "id": "urn:evidence:commit",
                "owner": "owner.example",
                "sourcePath": "evidence/commit.yaml",
            }
        ]
        item["evidenceGuarantees"] = [
            {
                "predicateId": "urn:predicate:committed",
                "parameter": "evidence",
                "guarantee": "OWNER_COMMIT",
                "dependencyId": "mas",
                "stablePackageId": "urn:owner:example",
                "exportId": "urn:evidence:commit",
                "owner": "owner.example",
                "sourcePath": "evidence/commit.yaml",
            }
        ]
        layout = load(self.document, self.files)
        self.assertEqual(
            1, len(layout.skills["example"].evidence_guarantees)
        )
        cases = {
            "ghost-dependency": {"dependencyId": "ghost"},
            "unknown-export": {"exportId": "urn:evidence:missing"},
            "owner-mismatch": {"owner": "another.owner"},
            "source-mismatch": {"sourcePath": "evidence/other.yaml"},
            "package-mismatch": {"stablePackageId": "urn:owner:other"},
        }
        base = copy.deepcopy(item["evidenceGuarantees"][0])
        for label, override in cases.items():
            with self.subTest(label=label):
                forged = copy.deepcopy(base)
                forged.update(override)
                item["evidenceGuarantees"] = [forged]
                self.assert_code("EVIDENCE_GUARANTEE_INVALID")

    def test_reject_foreign_source_files(self) -> None:
        self.document["skills"][0]["sourceFiles"] = ["skills/other/SKILL.md"]
        self.assert_code("SKILL_LAYOUT_INVALID")
        self.document["skills"][0]["sourceFiles"] = [
            "skills/example/../../../outside.md"
        ]
        self.assert_code("SKILL_LAYOUT_INVALID")

    def test_reject_windows_hostile_paths(self) -> None:
        for hostile in (
            "skills/example/compiled/a.",
            "skills/example/compiled/a ",
            "skills/example/compiled/con.json",
        ):
            with self.subTest(path=hostile):
                document = copy.deepcopy(self.document)
                files = dict(self.files)
                document["outputFiles"] = [
                    {"path": hostile, "role": "procedure"},
                    {"path": INGRESS, "role": "ingress-links"},
                ]
                document["skills"][0]["compiledFiles"] = [hostile, INGRESS]
                files.pop(PROCEDURE, None)
                files[hostile] = b"{}"
                with self.assertRaises(Compiler2LayoutError) as caught:
                    load(document, files)
                self.assertEqual("OUTPUT_FILES_INVALID", caught.exception.code)


class Compiler2LaxSchemaTests(unittest.TestCase):
    """A caller-supplied Schema must never turn a defect into a bare exception."""

    def setUp(self) -> None:
        self.document, self.files = fixture()

    def test_missing_required_arrays_fail_closed(self) -> None:
        lax = {"type": "object"}
        for key in ("outputFiles", "skills"):
            with self.subTest(key=key):
                document = copy.deepcopy(self.document)
                document.pop(key)
                with self.assertRaises(Compiler2LayoutError) as caught:
                    load(document, self.files, lax)
                self.assertEqual("MANIFEST_INVALID", caught.exception.code)

    def test_untyped_json_document_fails_closed(self) -> None:
        lax = {"type": "object"}
        for raw in (b"[]", b'"text"', b"123"):
            with self.subTest(raw=raw):
                with self.assertRaises(Compiler2LayoutError) as caught:
                    load_compiler2_layout(raw, {}, official_manifest_schema=lax)
                self.assertEqual("MANIFEST_INVALID", caught.exception.code)

    def test_recursion_and_schema_ref_defects_fail_closed(self) -> None:
        lax = {"type": "object"}
        deep = (
            b'{"apiVersion":"connectionagent.io/compiler-artifact/2",'
            b'"languageTarget":"connectionagent.io/v1.6.0",'
            b'"generator":{"name":"ca-skill-compiler","version":"3.0.0"},'
            b'"validationScope":{},"dependencyClosure":[],"skills":[],'
            b'"outputFiles":[],"x":' + b"[" * 100000 + b"]" * 100000 + b"}"
        )
        with self.assertRaises(Compiler2LayoutError) as caught:
            load_compiler2_layout(deep, {}, official_manifest_schema=lax)
        self.assertEqual("MANIFEST_INVALID", caught.exception.code)

        unresolvable = {
            "type": "object",
            "properties": {"apiVersion": {"$ref": "#/$defs/missing"}},
        }
        with self.assertRaises(Compiler2LayoutError) as caught:
            load(self.document, self.files, unresolvable)
        self.assertEqual("MANIFEST_SCHEMA_INVALID", caught.exception.code)


class Compiler2OfficialSchemaTests(unittest.TestCase):
    """Validate against the real published Compiler v3.0.0 /2 manifest Schema.

    The Schema is vendored byte-for-byte from release
    ``ca-skill-compiler-contracts-2-v3.0.0.zip`` with its own provenance record
    (``tests/fixtures/compiler2/*.provenance.json``). It is a *test input* that
    proves the reader is checked against the frozen contract instead of a
    hand-written subset; it is not a Runtime contract and qualifies no AC.
    """

    FIXTURE = Path(__file__).resolve().parent / "fixtures" / "compiler2"
    SCHEMA_PATH = FIXTURE / "artifact-manifest.schema.json"
    PROVENANCE_PATH = FIXTURE / "artifact-manifest.schema.provenance.json"

    def setUp(self) -> None:
        if not self.SCHEMA_PATH.is_file():
            self.fail("vendored official /2 manifest Schema is missing")
        self.provenance = json.loads(self.PROVENANCE_PATH.read_text(encoding="utf-8"))
        self.raw_schema = self.SCHEMA_PATH.read_bytes()

    def test_vendored_schema_matches_its_recorded_provenance(self) -> None:
        # A Windows checkout with core.autocrlf can hand us CRLF worktree bytes
        # even for an LF blob; the provenance digest is defined over the canonical
        # LF form recorded at vendoring time.
        canonical = self.raw_schema.replace(b"\r\n", b"\n")
        self.assertEqual(
            self.provenance["memberSha256"],
            hashlib.sha256(canonical).hexdigest(),
        )
        self.assertEqual(
            self.provenance["memberByteLength"], len(canonical)
        )
        schema = json.loads(self.raw_schema)
        self.assertEqual(self.provenance["schemaId"], schema["$id"])

    def test_official_schema_accepts_the_minimum_fixture(self) -> None:
        document, files = fixture()
        layout = load(document, files, json.loads(self.raw_schema))
        self.assertEqual({"example"}, set(layout.skills))

    def test_official_schema_rejects_unknown_extra_field(self) -> None:
        document, files = fixture()
        document["unknown"] = "x"
        with self.assertRaises(Compiler2LayoutError) as caught:
            load(document, files, json.loads(self.raw_schema))
        self.assertEqual("MANIFEST_INVALID", caught.exception.code)

    def test_official_schema_rejects_missing_required_field(self) -> None:
        document, files = fixture()
        document.pop("validationScope")
        with self.assertRaises(Compiler2LayoutError) as caught:
            load(document, files, json.loads(self.raw_schema))
        self.assertEqual("MANIFEST_INVALID", caught.exception.code)


class Compiler2ImporterPreflightTests(unittest.TestCase):
    """Structural pairing only: never admits runnable Assurance."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "example"
        self.root.mkdir()
        (self.root / "SKILL.md").write_bytes(SAMPLE_SKILL_MD_BYTES)
        self.document, self.files = fixture()

    def preflight(self):
        return preflight_compiler2_artifact(
            self.root,
            manifest_bytes=json.dumps(self.document).encode("utf-8"),
            output_files=self.files,
            official_manifest_schema=FIXTURE_SCHEMA,
        )

    def test_pairs_declared_skill_with_compiled_layout_without_scope(self) -> None:
        result = self.preflight()
        self.assertEqual("example", result.skill_id)
        self.assertEqual("Example skill.", result.description)
        self.assertEqual(PROCEDURE, result.compiled_skill.procedure_path)
        self.assertEqual(b"{}", result.artifact_layout.output_files[PROCEDURE])
        self.assertEqual(
            SAMPLE_SKILL_MD_BYTES,
            result.source_snapshot.read_bytes("SKILL.md"),
        )
        # This is deliberately not an activatable candidate.
        self.assertFalse(hasattr(result, "has_assurance"))

    def test_catalog_refuses_preflight_and_preserves_active_generation(self) -> None:
        catalog = SkillCatalog()
        original = SkillImporter.import_package(self.root)
        previous = catalog.activate((original,))
        self.assertEqual(1, previous.generation)
        with self.assertRaises(CatalogError) as caught:
            catalog.activate((self.preflight(),))
        self.assertEqual(CatalogErrorCode.CANDIDATE_INVALID, caught.exception.code)
        self.assertIs(catalog.current, previous)
        self.assertEqual(("example",), catalog.skill_ids())

    def test_preflight_rejects_other_skill_name_even_with_valid_compiled_layout(self) -> None:
        other = Path(self.tmp.name) / "other"
        other.mkdir()
        (other / "SKILL.md").write_bytes(OTHER_SKILL_MD_BYTES)
        with self.assertRaises(AssurancePreflightError) as caught:
            preflight_compiler2_artifact(
                other,
                manifest_bytes=json.dumps(self.document).encode("utf-8"),
                output_files=self.files,
                official_manifest_schema=FIXTURE_SCHEMA,
            )
        self.assertEqual("SKILL_NAME_MISMATCH", caught.exception.code)

    def test_invalid_compiler_api_fails_closed_as_import_error(self) -> None:
        self.document["apiVersion"] = "connectionagent.io/compiler-artifact/v1alpha5"
        with self.assertRaises(AssurancePreflightError) as caught:
            self.preflight()
        self.assertEqual("ARTIFACT_LAYOUT_INVALID", caught.exception.code)
        self.assertEqual("ARTIFACT_API_UNSUPPORTED", caught.exception.artifact_code)

    def test_author_source_is_not_a_published_runtime_skill_package(self) -> None:
        assurance = self.root / "assurance"
        assurance.mkdir()
        (assurance / "contract.yaml").write_text("{}", encoding="utf-8")
        with self.assertRaises(SkillImportError):
            self.preflight()

    def test_compiler_without_procedure_remains_staging_only(self) -> None:
        self.document["skills"][0]["compiledFiles"].remove(PROCEDURE)
        self.document["outputFiles"] = [
            item for item in self.document["outputFiles"] if item["path"] != PROCEDURE
        ]
        del self.files[PROCEDURE]
        stage = self.preflight()
        self.assertIsNone(stage.compiled_skill.procedure_path)
        with self.assertRaises(CatalogError):
            SkillCatalog().activate((stage,))

    def test_preflight_surfaces_layout_defects_as_controlled_errors(self) -> None:
        # A defective artifact must never escape as KeyError/RecursionError from
        # the composition seam; it stays a controlled preflight rejection.
        for label, mutate in (
            ("unknown-dependency", lambda: self.document["skills"][0].update(
                contextBindings=[{
                    "name": "ue",
                    "dependencyId": "ghost",
                    "stablePackageId": "urn:nobody",
                    "schemaId": "urn:none",
                    "dialect": "g4",
                    "schemaPath": "schemas/ue.schema.yaml",
                }]
            )),
            ("unresolved-schema-ref", lambda: self.document["skills"][0][
                "capabilityBindings"
            ][0].update(inputSchemaRef="urn:ghost:in")),
            ("foreign-when-source", lambda: self._add_foreign_when()),
        ):
            with self.subTest(label=label):
                self.document, self.files = fixture()
                mutate()
                with self.assertRaises(AssurancePreflightError) as caught:
                    self.preflight()
                self.assertEqual("ARTIFACT_LAYOUT_INVALID", caught.exception.code)

    def _add_foreign_when(self) -> None:
        item = self.document["skills"][0]
        item["compiledFiles"].extend([CHECKED, WHEN_DESCRIPTOR])
        item["when"] = {
            "checkedExprPath": CHECKED,
            "descriptorSetPath": WHEN_DESCRIPTOR,
            "sourcePath": "skills/evil/assurance/contract.yaml",
            "sourceRange": {
                "startLine": 1, "startColumn": 1, "endLine": 1, "endColumn": 2
            },
        }
        self.document["outputFiles"].extend([
            {"path": CHECKED, "role": "when-checked-expr"},
            {"path": WHEN_DESCRIPTOR, "role": "when-descriptor-set"},
        ])
        self.files[CHECKED] = b"x"
        self.files[WHEN_DESCRIPTOR] = b"y"

    def test_preflight_does_not_accept_a_foreign_same_named_artifact(self) -> None:
        # The pairing is by Skill ID plus this Skill's own sourceFiles; a foreign
        # artifact that merely declares the same name must not pair.
        self.document["skills"][0]["sourceFiles"] = ["skills/other/SKILL.md"]
        self.document, self.files = self.document, self.files
        with self.assertRaises(AssurancePreflightError) as caught:
            self.preflight()
        self.assertEqual("ARTIFACT_LAYOUT_INVALID", caught.exception.code)



if __name__ == "__main__":
    unittest.main()
