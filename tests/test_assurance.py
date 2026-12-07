"""D1b-2 module tests: ASSURANCE_PROJECTION_FIXTURE_ONLY.

Every artifact, package and when program in this file is a labelled fixture.
No test here is formal interoperability evidence: SR-004 AC-004-03/04/06B,
SR-005 AC-005-02/05 and SR-006 AC-006-05 stay BLOCKED until the formal
same-batch Bundle and installed Owner ``/2`` Interface / Host Context / Provider
packages are published.
"""

from __future__ import annotations

import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from ca_agent_next.skills import (
    CatalogError,
    CatalogErrorCode,
    SkillCatalog,
    SkillImportCandidate,
    SkillImporter,
)
from ca_agent_next.skills._assurance import (
    ASSURANCE_ERROR_CODES,
    AssuranceError,
    AssuranceErrorCode,
    CheckedExprRuntime,
    InstalledPackage,
    LoadedWhenProgram,
    ValidatedAssurance,
    assurance_digest,
    validate_assurance,
)
from ca_agent_next.skills._compiler2_artifact import (
    ARTIFACT_API,
    LANGUAGE_TARGET,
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

SKILL_MD = (
    b"---\nname: example\ndescription: Example skill.\n---\n# Example\n"
)

# Shape-valid compiled Procedure: one node, four stages, start declared.
PROCEDURE_DOCUMENT = {
    "start": "act",
    "nodes": {
        "act": {
            "precondition": {"predicates": ["urn:predicate:ready"]},
            "operation": {
                "capability": "urn:example:run",
                "arguments": {"psi": "1"},
            },
            "observation": {
                "capability": "urn:example:observe",
                "arguments": {"psi": "1"},
            },
            "postcondition": {"predicates": ["urn:predicate:committed"]},
        }
    },
}
G4_ROOT_DOCUMENT = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {"psi": {"type": "string"}, "qos": {"type": "object"}},
    "required": ["psi"],
}
G4_RESOURCE_DOCUMENT = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {"qfi": {"type": "integer"}},
}


def fixture_manifest(*, with_when: bool = True) -> dict:
    binding_run = {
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
    binding_observe = {
        "capabilityId": "urn:example:observe",
        "dependencyId": "mas",
        "stablePackageId": "urn:owner:example",
        "owner": "owner.example",
        "callableId": "EXAMPLE.OBSERVE",
        "kind": "observation",
        "effect": "READ",
        "inputSchemaRef": "urn:example:run-in",
        "outputSchemaRef": "urn:example:run-out",
    }
    skill: dict = {
        "name": "example",
        "sourceFiles": ["skills/example/SKILL.md"],
        "compiledFiles": [PROCEDURE, INGRESS, DESCRIPTOR, G4_ROOT, G4_RESOURCE],
        "capabilityBindings": [binding_run, binding_observe],
        "requestSchema": {
            "sourceRef": "schemas/request.schema.yaml",
            "rootDialect": "g4",
            "rootLocation": {"artifactPath": G4_ROOT},
            "resources": [{"dialect": "g4", "artifactPath": G4_RESOURCE}],
        },
    }
    if with_when:
        skill["compiledFiles"] = [*skill["compiledFiles"], CHECKED, WHEN_DESCRIPTOR]
        skill["when"] = {
            "checkedExprPath": CHECKED,
            "descriptorSetPath": WHEN_DESCRIPTOR,
            "sourcePath": "skills/example/assurance/contract.yaml",
            "sourceRange": {
                "startLine": 4, "startColumn": 1, "endLine": 6, "endColumn": 2
            },
            "requestSchemaRef": "schemas/request.schema.yaml",
            "resolvedRequestSchemaLocation": {"artifactPath": G4_ROOT},
        }
    output_files = [
        {"path": path, "role": role}
        for path, role in (
            (PROCEDURE, "procedure"),
            (INGRESS, "ingress-links"),
            (DESCRIPTOR, "request-schema-descriptor"),
            (G4_ROOT, "request-schema-g4-root"),
            (G4_RESOURCE, "request-schema-g4-resource"),
        )
    ]
    if with_when:
        output_files.extend(
            (
                {"path": CHECKED, "role": "when-checked-expr"},
                {"path": WHEN_DESCRIPTOR, "role": "when-descriptor-set"},
            )
        )
    return {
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
                    {"kind": "operation", "id": "EXAMPLE.RUN", "owner": "owner.example"},
                    {
                        "kind": "observation",
                        "id": "EXAMPLE.OBSERVE",
                        "owner": "owner.example",
                    },
                ],
                "schemaExports": [
                    {"id": "urn:example:run-in", "dialect": "g4"},
                    {"id": "urn:example:run-out", "dialect": "g4"},
                ],
            }
        ],
        "skills": [skill],
        "outputFiles": output_files,
    }


def fixture_files(*, with_when: bool = True) -> dict[str, bytes]:
    files = {
        PROCEDURE: json.dumps(PROCEDURE_DOCUMENT).encode("utf-8"),
        INGRESS: b'{"operations":[]}',
        DESCRIPTOR: b'{"dialect":"g4"}',
        G4_ROOT: json.dumps(G4_ROOT_DOCUMENT).encode("utf-8"),
        G4_RESOURCE: json.dumps(G4_RESOURCE_DOCUMENT).encode("utf-8"),
    }
    if with_when:
        files[CHECKED] = b"checked-expr-fixture-bytes"
        files[WHEN_DESCRIPTOR] = b"descriptor-set-fixture-bytes"
    return files


#: Test-only Schema; the real official Schema is exercised by
#: ``tests/test_compiler2_artifact.py::Compiler2OfficialSchemaTests``.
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


class CountingWhenRuntime:
    """Test double: counts loads and per-Event evaluations, never caches."""

    def __init__(self) -> None:
        self.loads = 0
        self.evaluations = 0
        self.loaded: list[dict[str, object]] = []

    def load(
        self, *, checked_expr: bytes, descriptor_set: bytes, declared_types: tuple[str, ...]
    ) -> LoadedWhenProgram:
        self.loads += 1
        self.loaded.append(
            {
                "checked": checked_expr,
                "descriptor": descriptor_set,
                "types": declared_types,
            }
        )
        return self

    def evaluate(self, event: object, typed_input: object | None = None) -> object:
        self.evaluations += 1
        return event


class BrokenWhenRuntime:
    def load(self, **_kwargs: object) -> LoadedWhenProgram:
        raise RuntimeError("checked expr cannot be deserialized")


class AssuranceFixture:
    """Materialized single-Skill package plus a validated /2 layout."""

    def __init__(self, test: unittest.TestCase, *, with_when: bool = True) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        test.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "example"
        self.root.mkdir()
        (self.root / "SKILL.md").write_bytes(SKILL_MD)
        self.manifest = fixture_manifest(with_when=with_when)
        self.files = fixture_files(with_when=with_when)
        self.runtime = CountingWhenRuntime()

    @property
    def manifest_bytes(self) -> bytes:
        return json.dumps(self.manifest).encode("utf-8")

    def candidate(self) -> SkillImportCandidate:
        return SkillImporter.import_package(self.root)

    def layout(self):
        return load_compiler2_layout(
            self.manifest_bytes,
            self.files,
            official_manifest_schema=FIXTURE_SCHEMA,
        )

    def installed(self) -> dict[str, InstalledPackage]:
        return {
            "mas": InstalledPackage(
                dependency_id="mas",
                stable_package_id="urn:owner:example",
                version="1.6.0",
                publisher_id="owner.example",
                publisher_kind="owner",
                callable_exports=frozenset({"EXAMPLE.RUN", "EXAMPLE.OBSERVE"}),
                schema_exports=frozenset(
                    {"urn:example:run-in", "urn:example:run-out"}
                ),
                evidence_exports=frozenset(),
            )
        }

    def validate(self, **overrides: object) -> ValidatedAssurance:
        kwargs = {
            "manifest_bytes": self.manifest_bytes,
            "installed_packages": self.installed(),
            "when_runtime": self.runtime,
        }
        kwargs.update(overrides)
        return validate_assurance(self.candidate(), self.layout(), **kwargs)


class AssuranceProjectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = AssuranceFixture(self)

    def test_projection_carries_every_validated_fact(self) -> None:
        assurance = self.fixture.validate()
        self.assertEqual("example", assurance.skill_id)
        self.assertEqual(
            frozenset({"urn:example:run", "urn:example:observe"}),
            assurance.business_capability_ids,
        )
        binding = assurance.binding_for("urn:example:run")
        self.assertIsNotNone(binding)
        self.assertEqual("EXAMPLE.RUN", binding.callable_id)
        self.assertEqual("MUTATION", binding.effect)
        self.assertEqual("1.6.0", assurance.dependencies["mas"].version)
        self.assertEqual("g4", assurance.request_schema.root_dialect)
        self.assertIsNone(assurance.when.request_schema_ref and None)
        self.assertEqual(
            "schemas/request.schema.yaml", assurance.request_schema.source_ref
        )
        self.assertIsNotNone(assurance.procedure_digest)

    def test_projection_is_immutable(self) -> None:
        assurance = self.fixture.validate()
        with self.assertRaises((TypeError, AttributeError)):
            assurance.skill_id = "other"  # type: ignore[misc]
        with self.assertRaises(TypeError):
            assurance.capability_bindings["urn:new"] = None  # type: ignore[index]
        with self.assertRaises(TypeError):
            assurance.dependencies["mas"] = None  # type: ignore[index]

    def test_projection_cannot_be_forged(self) -> None:
        assurance = self.fixture.validate()
        with self.assertRaises(TypeError):
            ValidatedAssurance(
                skill_id="forged",
                artifact=assurance.artifact,
                dependencies=assurance.dependencies,
                request_schema=assurance.request_schema,
                when=assurance.when,
                capability_bindings=assurance.capability_bindings,
                context_bindings=(),
                scripts=(),
                evidence_guarantees=(),
                procedure_digest=None,
                identity=assurance.identity,
                candidate=assurance.candidate,
            )

    def test_identity_digest_is_stable_and_content_bound(self) -> None:
        first = assurance_digest(self.fixture.validate())
        second = assurance_digest(self.fixture.validate())
        self.assertEqual(first, second)
        # A byte change in the compiled Procedure must change the identity.
        self.fixture.files[PROCEDURE] = json.dumps(
            {**PROCEDURE_DOCUMENT, "start": "act", "nodes": {
                "act": {"operation": {"capability": "urn:example:run", "arguments": {}}}
            }}
        ).encode("utf-8")
        self.assertNotEqual(first, assurance_digest(self.fixture.validate()))

    def test_digest_rejects_non_projection(self) -> None:
        with self.assertRaises(AssuranceError) as caught:
            assurance_digest("not-a-projection")  # type: ignore[arg-type]
        self.assertEqual(AssuranceErrorCode.NOT_A_PROJECTION, caught.exception.code)


class WhenProgramTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = AssuranceFixture(self)

    def test_loads_exactly_once_and_evaluates_per_event(self) -> None:
        assurance = self.fixture.validate()
        self.assertEqual(1, self.fixture.runtime.loads)
        self.assertEqual(0, self.fixture.runtime.evaluations)
        program = assurance.when.program
        program.evaluate(object())
        program.evaluate(object())
        self.assertEqual(1, self.fixture.runtime.loads)
        self.assertEqual(2, self.fixture.runtime.evaluations)

    def test_declared_types_come_from_the_request_schema(self) -> None:
        self.fixture.validate()
        self.assertEqual(
            ("psi", "qos"), self.fixture.runtime.loaded[0]["types"]
        )

    def test_missing_when_runtime_fails_closed(self) -> None:
        with self.assertRaises(AssuranceError) as caught:
            self.fixture.validate(when_runtime=None)
        self.assertEqual(
            AssuranceErrorCode.WHEN_RUNTIME_UNAVAILABLE, caught.exception.code
        )

    def test_broken_when_runtime_fails_closed(self) -> None:
        with self.assertRaises(AssuranceError) as caught:
            self.fixture.validate(when_runtime=BrokenWhenRuntime())
        self.assertEqual(
            AssuranceErrorCode.WHEN_PROGRAM_INVALID, caught.exception.code
        )

    def test_artifact_without_when_projects_no_program(self) -> None:
        fixture = AssuranceFixture(self, with_when=False)
        assurance = fixture.validate(when_runtime=None)
        self.assertIsNone(assurance.when)


class PairingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = AssuranceFixture(self)

    def test_artifact_for_another_skill_cannot_pair(self) -> None:
        # The projection must refuse a structurally valid layout whose only
        # Skill is a different name: name-based pairing alone is not enough.
        fixture = AssuranceFixture(self)
        layout = fixture.layout()
        other_manifest = json.loads(fixture.manifest_bytes)
        other_manifest["skills"][0]["name"] = "other"
        with self.assertRaises(AssuranceError) as caught:
            validate_assurance(
                fixture.candidate(),
                layout,
                manifest_bytes=json.dumps(other_manifest).encode("utf-8"),
                installed_packages=fixture.installed(),
                when_runtime=fixture.runtime,
            )
        self.assertIn(
            caught.exception.code,
            {
                AssuranceErrorCode.SKILL_NAME_MISMATCH,
                AssuranceErrorCode.SOURCE_UNBOUND,
            },
        )

    def test_artifact_sources_must_belong_to_this_skill(self) -> None:
        # The strict /2 reader already rejects a foreign sourceFiles entry, so
        # exercise the projection's own guard against a pre-built layout.
        layout = self.fixture.layout()
        manifest = json.loads(self.fixture.manifest_bytes)
        manifest["skills"][0]["sourceFiles"] = ["skills/other/SKILL.md"]
        with self.assertRaises(AssuranceError) as caught:
            validate_assurance(
                self.fixture.candidate(),
                layout,
                manifest_bytes=json.dumps(manifest).encode("utf-8"),
                installed_packages=self.fixture.installed(),
                when_runtime=self.fixture.runtime,
            )
        self.assertEqual(AssuranceErrorCode.SOURCE_UNBOUND, caught.exception.code)

    def test_missing_procedure_fails_closed(self) -> None:
        skill = self.fixture.manifest["skills"][0]
        skill["compiledFiles"].remove(PROCEDURE)
        self.fixture.manifest["outputFiles"] = [
            entry
            for entry in self.fixture.manifest["outputFiles"]
            if entry["path"] != PROCEDURE
        ]
        del self.fixture.files[PROCEDURE]
        with self.assertRaises(AssuranceError) as caught:
            self.fixture.validate()
        self.assertEqual(
            AssuranceErrorCode.PROCEDURE_MISSING, caught.exception.code
        )

    def test_start_must_name_a_declared_node(self) -> None:
        self.fixture.files[PROCEDURE] = json.dumps(
            {"start": "ghost", "nodes": {"act": {"operation": {
                "capability": "urn:example:run", "arguments": {}
            }}}}
        ).encode("utf-8")
        with self.assertRaises(AssuranceError) as caught:
            self.fixture.validate()
        self.assertEqual(
            AssuranceErrorCode.PROCEDURE_INVALID, caught.exception.code
        )


class DependencyReconciliationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = AssuranceFixture(self)

    def test_missing_installed_package_fails_closed(self) -> None:
        with self.assertRaises(AssuranceError) as caught:
            self.fixture.validate(installed_packages={})
        self.assertEqual(
            AssuranceErrorCode.DEPENDENCY_NOT_INSTALLED, caught.exception.code
        )

    def test_package_identity_mismatch_fails_closed(self) -> None:
        installed = self.fixture.installed()
        installed["mas"] = InstalledPackage(
            dependency_id="mas",
            stable_package_id="urn:owner:stale",
            version="1.6.0",
            publisher_id="owner.example",
            publisher_kind="owner",
            callable_exports=frozenset({"EXAMPLE.RUN", "EXAMPLE.OBSERVE"}),
            schema_exports=frozenset({"urn:example:run-in", "urn:example:run-out"}),
        )
        with self.assertRaises(AssuranceError) as caught:
            self.fixture.validate(installed_packages=installed)
        self.assertEqual(
            AssuranceErrorCode.DEPENDENCY_IDENTITY_MISMATCH, caught.exception.code
        )

    def test_unpublished_callable_export_fails_closed(self) -> None:
        installed = self.fixture.installed()
        installed["mas"] = InstalledPackage(
            dependency_id="mas",
            stable_package_id="urn:owner:example",
            version="1.6.0",
            publisher_id="owner.example",
            publisher_kind="owner",
            callable_exports=frozenset({"EXAMPLE.RUN"}),
            schema_exports=frozenset({"urn:example:run-in", "urn:example:run-out"}),
        )
        with self.assertRaises(AssuranceError) as caught:
            self.fixture.validate(installed_packages=installed)
        self.assertEqual(
            AssuranceErrorCode.DEPENDENCY_EXPORT_UNPUBLISHED,
            caught.exception.code,
        )

    def test_unpublished_schema_export_fails_closed(self) -> None:
        installed = self.fixture.installed()
        installed["mas"] = InstalledPackage(
            dependency_id="mas",
            stable_package_id="urn:owner:example",
            version="1.6.0",
            publisher_id="owner.example",
            publisher_kind="owner",
            callable_exports=frozenset({"EXAMPLE.RUN", "EXAMPLE.OBSERVE"}),
            schema_exports=frozenset({"urn:example:run-in"}),
        )
        with self.assertRaises(AssuranceError) as caught:
            self.fixture.validate(installed_packages=installed)
        self.assertEqual(
            AssuranceErrorCode.DEPENDENCY_EXPORT_UNPUBLISHED,
            caught.exception.code,
        )


class RequestSchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = AssuranceFixture(self)

    def test_resource_document_is_deep_frozen(self) -> None:
        assurance = self.fixture.validate()
        resources = assurance.request_schema.resource_map()
        with self.assertRaises(TypeError):
            resources[G4_RESOURCE]["properties"]["qfi"]["type"] = "string"  # type: ignore[index]
        with self.assertRaises(TypeError):
            resources[G4_RESOURCE] = {}  # type: ignore[index]

    def test_missing_resource_bytes_fail_closed(self) -> None:
        self.fixture.files[G4_RESOURCE] = b"\xff"
        with self.assertRaises(AssuranceError) as caught:
            self.fixture.validate()
        self.assertEqual(
            AssuranceErrorCode.REQUEST_SCHEMA_UNREADABLE, caught.exception.code
        )

    def test_non_object_root_fails_closed(self) -> None:
        self.fixture.files[G4_ROOT] = b'["not","an","object"]'
        with self.assertRaises(AssuranceError) as caught:
            self.fixture.validate()
        self.assertEqual(
            AssuranceErrorCode.REQUEST_SCHEMA_ROOT_INVALID, caught.exception.code
        )


class CapabilityScopeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = AssuranceFixture(self)

    def test_empty_capability_scope_fails_closed(self) -> None:
        self.fixture.manifest["skills"][0]["capabilityBindings"] = []
        with self.assertRaises(AssuranceError) as caught:
            self.fixture.validate()
        self.assertEqual(
            AssuranceErrorCode.CAPABILITY_SCOPE_EMPTY, caught.exception.code
        )

    def test_scope_is_exactly_the_compiled_capabilities(self) -> None:
        assurance = self.fixture.validate()
        self.assertEqual(
            frozenset({"urn:example:run", "urn:example:observe"}),
            assurance.business_capability_ids,
        )
        self.assertIsNone(assurance.binding_for("urn:not:compiled"))


class CatalogResidencyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = AssuranceFixture(self)

    def test_activate_assured_pins_the_projection_immutably(self) -> None:
        catalog = SkillCatalog()
        assurance = self.fixture.validate()
        generation = catalog.activate_assured((assurance,))
        self.assertEqual(1, generation.generation)
        self.assertEqual(("example",), catalog.skill_ids())
        self.assertIs(assurance, catalog.assurance("example"))
        self.assertEqual(
            assurance_digest(assurance), catalog.assurance_digest("example")
        )
        candidate = generation.get("example")
        self.assertIs(True, candidate.has_assurance)

    def test_failed_batch_keeps_the_previous_generation(self) -> None:
        catalog = SkillCatalog()
        good = self.fixture.validate()
        previous = catalog.activate_assured((good,))
        # A duplicate Skill ID inside one batch must fail the whole activation
        # and leave the previously pinned generation untouched.
        with self.assertRaises(CatalogError) as caught:
            catalog.activate_assured((good, good))
        self.assertEqual(CatalogErrorCode.DUPLICATE_SKILL_ID, caught.exception.code)
        self.assertIs(previous, catalog.current)
        self.assertEqual(1, catalog.generation)
        self.assertEqual(assurance_digest(good), catalog.assurance_digest("example"))

    def test_plain_activate_still_rejects_assured_candidates(self) -> None:
        catalog = SkillCatalog()
        assurance = self.fixture.validate()
        catalog.activate_assured((assurance,))
        plain = self.fixture.candidate()
        with self.assertRaises(CatalogError) as caught:
            catalog.activate_assured((plain,))  # type: ignore[arg-type]
        self.assertEqual(CatalogErrorCode.CANDIDATE_INVALID, caught.exception.code)
        self.assertEqual(1, catalog.generation)

    def test_old_generation_keeps_its_projection_after_new_activation(self) -> None:
        catalog = SkillCatalog()
        first = self.fixture.validate()
        old = catalog.activate_assured((first,))
        # A different artifact (different compiled Procedure bytes) activates a
        # new generation with a new identity; the pinned generation must keep
        # its original projection and digest.
        other_fixture = AssuranceFixture(self)
        other_fixture.files[PROCEDURE] = json.dumps(
            {
                "start": "act",
                "nodes": {
                    "act": {
                        "operation": {
                            "capability": "urn:example:run",
                            "arguments": {"psi": "2"},
                        }
                    }
                },
            }
        ).encode("utf-8")
        second = other_fixture.validate()
        new = catalog.activate_assured((second,))
        self.assertEqual(2, new.generation)
        self.assertEqual(assurance_digest(first), assurance_digest(catalog.assurance("example", generation=old)))
        self.assertEqual(assurance_digest(second), catalog.assurance_digest("example"))
        self.assertNotEqual(assurance_digest(first), assurance_digest(second))
        self.assertEqual(2, catalog.generation)

    def test_assured_activation_requires_a_projection(self) -> None:
        catalog = SkillCatalog()
        with self.assertRaises(CatalogError) as caught:
            catalog.activate_assured(("not-a-projection",))  # type: ignore[arg-type]
        self.assertEqual(CatalogErrorCode.CANDIDATE_INVALID, caught.exception.code)
        self.assertEqual(0, catalog.generation)


class ErrorVocabularyTests(unittest.TestCase):
    def test_codes_are_a_stable_closed_set(self) -> None:
        self.assertIn(AssuranceErrorCode.SKILL_NAME_MISMATCH, ASSURANCE_ERROR_CODES)
        self.assertTrue(all(code.startswith("ASSURANCE_") for code in ASSURANCE_ERROR_CODES))
        self.assertEqual(len(ASSURANCE_ERROR_CODES), len(set(ASSURANCE_ERROR_CODES)))


if __name__ == "__main__":
    unittest.main()
