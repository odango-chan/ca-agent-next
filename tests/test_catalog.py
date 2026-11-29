"""SR-005 本仓阶段模块验收：AC-005-01/03/04/06。

覆盖 Catalog 从内存返回原 Skill 内容、不可变 generation 与原子激活、
失败批次不产生部分激活、Invocation 代际 pinning，以及绕过 Importer 的
伪造 candidate 直注拒绝。测试使用真实临时目录与真实 ``SkillImporter``
构造 candidate，不 mock 被测 Catalog 逻辑。

运行方式：

    uv run --no-sync --locked --group dev --extra plugins python -m unittest discover -s tests -p test_catalog.py -v
"""

from __future__ import annotations

import subprocess  # noqa: F401 - 用于断言 Catalog 热路径零子进程调用
import tempfile
import threading
import unittest
from dataclasses import FrozenInstanceError, fields, replace
from pathlib import Path
from types import MappingProxyType
from unittest import mock

import ca_agent_next.skills.catalog as catalog_module
from ca_agent_next.skills import (
    CATALOG_ERROR_CODES,
    CatalogError,
    CatalogErrorCode,
    CatalogGeneration,
    PackageSnapshot,
    ResourceEntry,
    ScriptEntry,
    SkillCatalog,
    SkillImportCandidate,
    SkillImporter,
    media_type_for_path,
)

NAME = "demo-skill"
DESCRIPTION = "A reusable demo skill."
BODY = "# Demo\n\nFollow this guide.\n"

SCHEMA = """\
type: object
properties:
  text:
    type: string
required:
  - text
additionalProperties: false
"""

SCRIPT = """\
def run(payload):
    raise RuntimeError("transform script must not execute during import")
"""

TRANSFORM_MANIFEST = """\
scripts:
  normalize-input:
    file: scripts/run.py
    entrypoint: run
    purpose: transform
    inputSchema: schemas/input.schema.yaml
    outputSchema: schemas/output.schema.yaml
"""


class _CandidateSubclass(SkillImportCandidate):
    """仅用于证明 Catalog 拒绝非精确 candidate 类型。"""


class _Package:
    """临时目录中的真实 Skill Package 构造 helper。"""

    def __init__(self, case: unittest.TestCase, directory_name: str) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        case.addCleanup(self._temporary.cleanup)
        self.root = Path(self._temporary.name) / directory_name
        self.root.mkdir()

    def write(self, relative: str, content: str | bytes) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        data = content if isinstance(content, bytes) else content.encode("utf-8")
        path.write_bytes(data)
        return path

    def skill_md(
        self,
        *,
        name: str | None = None,
        description: str = DESCRIPTION,
        body: str = BODY,
        extra: str = "",
    ) -> str:
        front_matter = (
            f"---\nname: {name or self.root.name}\ndescription: {description}\n"
        )
        if extra:
            front_matter += extra
            if not front_matter.endswith("\n"):
                front_matter += "\n"
        text = f"{front_matter}---\n{body}"
        self.write("SKILL.md", text)
        return text

    def import_package(self) -> SkillImportCandidate:
        return SkillImporter.import_package(self.root)


def _minimal_package(
    case: unittest.TestCase,
    *,
    name: str = NAME,
    body: str = BODY,
) -> tuple[_Package, SkillImportCandidate, str]:
    package = _Package(case, name)
    skill_md = package.skill_md(body=body)
    return package, package.import_package(), skill_md


def _full_package(
    case: unittest.TestCase,
    *,
    name: str = "full-skill",
) -> tuple[_Package, SkillImportCandidate, str]:
    package = _Package(case, name)
    skill_md = package.skill_md(
        body="# Full\n\nUse the normalize script.\n",
        extra=(
            "license: Apache-2.0\n"
            "compatibility: Works with the demo environment\n"
            "metadata:\n"
            "  owner: demo-team\n"
            "allowed-tools: read write\n"
        ),
    )
    package.write("schemas/input.schema.yaml", SCHEMA)
    package.write("schemas/output.schema.yaml", SCHEMA)
    package.write("scripts/run.py", SCRIPT)
    package.write("scripts/manifest.yaml", TRANSFORM_MANIFEST)
    package.write("references/guide.md", "# Guide\n")
    return package, package.import_package(), skill_md


def _candidate_signature(candidate: SkillImportCandidate) -> tuple[object, ...]:
    """比较驻留内容的完整签名，避免只检查 SKILL.md。"""
    return (
        candidate.skill_id,
        candidate.description,
        candidate.skill_md,
        candidate.scripts,
        candidate.resources,
        candidate.exposed_system_capabilities,
        candidate.has_assurance,
        candidate.license,
        candidate.compatibility,
        candidate.metadata,
        candidate.allowed_tools,
        candidate.snapshot.paths,
        tuple(
            candidate.snapshot.read_bytes(path)
            for path in candidate.snapshot.paths
        ),
    )


def _generation_signature(generation: CatalogGeneration) -> tuple[object, ...]:
    return (
        generation.generation,
        tuple(
            (skill_id, _candidate_signature(generation.get(skill_id)))
            for skill_id in generation.skill_ids()
        ),
    )


def _rebuild_resources(snapshot: PackageSnapshot) -> tuple[ResourceEntry, ...]:
    return tuple(
        ResourceEntry(
            path=path,
            byte_length=len(snapshot.read_bytes(path)),
            media_type=media_type_for_path(path),
        )
        for path in snapshot.paths
        if path != "SKILL.md"
    )


def _with_snapshot_text(
    candidate: SkillImportCandidate,
    path: str,
    text: str,
) -> SkillImportCandidate:
    """替换内存 snapshot 中一个文本文件，并保持 resources 对账一致。"""
    files = {
        existing: candidate.snapshot.read_bytes(existing)
        for existing in candidate.snapshot.paths
    }
    files[path] = text.encode("utf-8")
    snapshot = PackageSnapshot(files)
    return replace(
        candidate,
        snapshot=snapshot,
        resources=_rebuild_resources(snapshot),
    )


def _with_skill_md(candidate: SkillImportCandidate, text: str) -> SkillImportCandidate:
    """替换内存 snapshot 中的 SKILL.md 并保持 candidate 自洽。"""
    files = {
        path: candidate.snapshot.read_bytes(path)
        for path in candidate.snapshot.paths
    }
    files["SKILL.md"] = text.encode("utf-8")
    snapshot = PackageSnapshot(files)
    return replace(
        candidate,
        skill_md=text,
        snapshot=snapshot,
        resources=_rebuild_resources(snapshot),
    )


def _assert_catalog_error(
    case: unittest.TestCase,
    expected_code: str,
    callable_: object,
) -> CatalogError:
    with case.assertRaises(CatalogError) as raised:
        callable_()  # type: ignore[operator]
    error = raised.exception
    case.assertEqual(
        error.code,
        expected_code,
        f"unexpected error: {error.code} {error.message} {error.details}",
    )
    case.assertIn(error.code, CATALOG_ERROR_CODES)
    case.assertNotIsInstance(error, SkillImportCandidate)
    return error


class MemoryOnlyCatalogTests(unittest.TestCase):
    """AC-005-01：SKILL.md-only 与完整包均从内存返回原内容。"""

    def test_ac_005_01_two_gets_are_memory_only_and_verbatim(self) -> None:
        _, minimal, minimal_skill_md = _minimal_package(self, name="minimal-skill")
        _, full, full_skill_md = _full_package(self)

        catalog = SkillCatalog()
        with (
            mock.patch(
                "builtins.open", side_effect=AssertionError("catalog must not open files")
            ) as open_mock,
            mock.patch.object(
                Path,
                "read_text",
                side_effect=AssertionError("catalog must not read paths"),
            ) as path_read_text_mock,
            mock.patch("os.open", side_effect=AssertionError("catalog must not use os.open")),
            mock.patch(
                "os.scandir", side_effect=AssertionError("catalog must not scan directories")
            ) as scandir_mock,
            mock.patch(
                "subprocess.Popen",
                side_effect=AssertionError("catalog must not start processes"),
            ) as popen_mock,
            mock.patch(
                "subprocess.run",
                side_effect=AssertionError("catalog must not run processes"),
            ) as run_mock,
            mock.patch(
                "subprocess.call",
                side_effect=AssertionError("catalog must not call processes"),
            ) as call_mock,
            mock.patch(
                "subprocess.check_output",
                side_effect=AssertionError("catalog must not capture process output"),
            ) as check_output_mock,
        ):
            generation = catalog.activate([minimal, full])
            first = catalog.get("minimal-skill")
            second = catalog.get("minimal-skill")
            full_first = generation.get("full-skill")
            full_second = catalog.get("full-skill")

        self.assertEqual(first.skill_md, minimal_skill_md)
        self.assertEqual(second.skill_md, minimal_skill_md)
        self.assertEqual(first.skill_md, second.skill_md)
        self.assertEqual(full_first.skill_md, full_skill_md)
        self.assertEqual(full_second.skill_md, full_skill_md)
        self.assertEqual(open_mock.call_count, 0)
        self.assertEqual(path_read_text_mock.call_count, 0)
        self.assertEqual(scandir_mock.call_count, 0)
        self.assertEqual(popen_mock.call_count, 0)
        self.assertEqual(run_mock.call_count, 0)
        self.assertEqual(call_mock.call_count, 0)
        self.assertEqual(check_output_mock.call_count, 0)

    def test_ac_005_01_catalog_survives_mutated_source_candidate(self) -> None:
        _, candidate, _ = _full_package(self, name="source-skill")
        catalog = SkillCatalog()
        catalog.activate([candidate])
        catalog_snapshot = catalog.get("source-skill")
        expected = _candidate_signature(catalog_snapshot)
        expected_script_file = candidate.scripts[0].file
        expected_metadata = candidate.metadata

        object.__setattr__(candidate, "skill_md", "tampered after activation")
        object.__setattr__(candidate, "description", "tampered description")
        object.__setattr__(candidate.scripts[0], "file", "../../evil.py")
        object.__setattr__(candidate.resources[0], "media_type", "text/plain")
        object.__setattr__(candidate, "metadata", (("owner", "tampered"),))

        self.assertEqual(_candidate_signature(catalog_snapshot), expected)
        self.assertEqual(catalog.get("source-skill").scripts[0].file, expected_script_file)
        self.assertEqual(catalog.get("source-skill").metadata, expected_metadata)
        self.assertNotEqual(candidate.description, catalog_snapshot.description)

    def test_ac_005_01_snapshot_object_is_resident_not_shared(self) -> None:
        _, candidate, _ = _full_package(self, name="snapshot-skill")
        source_snapshot = candidate.snapshot
        catalog = SkillCatalog()
        catalog.activate([candidate])
        expected_paths = catalog.get("snapshot-skill").snapshot.paths
        expected_bytes = {
            path: catalog.get("snapshot-skill").snapshot.read_bytes(path)
            for path in expected_paths
        }

        tampered = MappingProxyType(
            {path: b"tampered" for path in expected_paths}
        )
        object.__setattr__(source_snapshot, "_files", tampered)

        stored = catalog.get("snapshot-skill").snapshot
        self.assertEqual(stored.paths, expected_paths)
        self.assertEqual(
            {path: stored.read_bytes(path) for path in expected_paths},
            expected_bytes,
        )


class GenerationLifetimeTests(unittest.TestCase):
    """generation 递增、不可变快照与 MappingProxyType。"""

    def test_generation_increments_and_old_snapshots_stay_immutable(self) -> None:
        _, first, first_skill_md = _minimal_package(self, name="first-skill")
        _, second, _ = _minimal_package(self, name="second-skill")

        catalog = SkillCatalog()
        self.assertEqual(catalog.current.generation, 0)
        self.assertEqual(catalog.current.skill_ids(), ())
        self.assertIsInstance(catalog.current.skills, MappingProxyType)

        generation_one = catalog.activate([first])
        generation_two = catalog.activate([second])

        self.assertEqual(generation_one.generation, 1)
        self.assertEqual(generation_two.generation, 2)
        self.assertEqual(catalog.current.generation, 2)
        self.assertIs(catalog.current, generation_two)
        self.assertEqual(generation_one.skill_ids(), ("first-skill",))
        self.assertEqual(generation_one.get("first-skill").skill_md, first_skill_md)
        self.assertNotIn("second-skill", generation_one)
        self.assertEqual(generation_two.skill_ids(), ("second-skill",))

        with self.assertRaises(TypeError):
            generation_two.skills["injected"] = first  # type: ignore[index]
        with self.assertRaises(FrozenInstanceError):
            generation_two.generation = 99  # type: ignore[misc]
        with self.assertRaises(TypeError):
            generation_one.skills["another"] = first  # type: ignore[index]
        self.assertFalse(hasattr(generation_two, "__dict__"))

    def test_catalog_generation_constructor_is_token_gated(self) -> None:
        _, candidate, _ = _minimal_package(self, name="token-skill")
        _assert_catalog_error(
            self,
            CatalogErrorCode.GENERATION_INVALID,
            lambda: CatalogGeneration(1, {candidate.skill_id: candidate}),
        )

    def test_invalid_generation_values_are_rejected(self) -> None:
        _, candidate, _ = _minimal_package(self, name="generation-skill")
        token = catalog_module._GENERATION_TOKEN
        for invalid in (-1, True, "1", 1.0):
            with self.subTest(generation=invalid):
                _assert_catalog_error(
                    self,
                    CatalogErrorCode.GENERATION_INVALID,
                    lambda value=invalid: CatalogGeneration(
                        value,  # type: ignore[arg-type]
                        {candidate.skill_id: candidate},
                        _token=token,
                    ),
                )


class AtomicActivationTests(unittest.TestCase):
    """AC-005-03：重复 Skill ID / 损坏 candidate 整批拒绝，旧代际不变。"""

    def setUp(self) -> None:
        self.catalog = SkillCatalog()
        _, self.alpha, self.alpha_skill_md = _minimal_package(self, name="alpha-skill")
        _, self.beta, self.beta_skill_md = _minimal_package(self, name="beta-skill")
        self.active = self.catalog.activate([self.alpha, self.beta])
        self.baseline_generation = self.active.generation
        self.baseline_ids = self.active.skill_ids()
        self.baseline_signature = _generation_signature(self.active)

    def _assert_unchanged(self) -> None:
        current = self.catalog.current
        self.assertEqual(current.generation, self.baseline_generation)
        self.assertEqual(current.skill_ids(), self.baseline_ids)
        self.assertEqual(_generation_signature(current), self.baseline_signature)

    def test_duplicate_skill_id_rejects_whole_batch(self) -> None:
        _, first_copy, _ = _minimal_package(self, name="copy-skill", body="# First copy\n")
        _, second_copy, _ = _minimal_package(self, name="copy-skill", body="# Second copy\n")

        _assert_catalog_error(
            self,
            CatalogErrorCode.DUPLICATE_SKILL_ID,
            lambda: self.catalog.activate([first_copy, second_copy]),
        )

        self._assert_unchanged()
        self.assertNotIn("copy-skill", self.catalog.current)

    def test_damaged_candidates_reject_whole_batch_without_partial_activation(self) -> None:
        _, full, _ = _full_package(self, name="damaged-full")
        valid_full_scripts = full.scripts
        cases = {
            "invalid-snapshot": replace(self.alpha, snapshot=object()),
            "missing-skill-md": replace(
                self.alpha,
                snapshot=PackageSnapshot({}),
                skill_md="",
            ),
            "mismatched-skill-md": replace(
                self.alpha,
                snapshot=PackageSnapshot({"SKILL.md": b"# other\n"}),
                skill_md="# mismatch\n",
            ),
            "escaping-script-path": replace(
                full,
                scripts=(
                    ScriptEntry(
                        script_id="normalize-input",
                        file="../../evil.py",
                        entrypoint="run",
                        purpose="transform",
                        input_schema="schemas/input.schema.yaml",
                        output_schema="schemas/output.schema.yaml",
                    ),
                ),
            ),
            "missing-script-file": replace(
                full,
                scripts=(
                    ScriptEntry(
                        script_id="normalize-input",
                        file="scripts/ghost.py",
                        entrypoint="run",
                        purpose="transform",
                        input_schema="schemas/input.schema.yaml",
                        output_schema="schemas/output.schema.yaml",
                    ),
                ),
            ),
            "missing-input-schema": replace(
                full,
                scripts=(
                    ScriptEntry(
                        script_id="normalize-input",
                        file="scripts/run.py",
                        entrypoint="run",
                        purpose="transform",
                        input_schema="schemas/ghost.schema.yaml",
                        output_schema="schemas/output.schema.yaml",
                    ),
                ),
            ),
            "manifest-mismatch": replace(
                full,
                scripts=(
                    ScriptEntry(
                        script_id="normalize-input",
                        file=valid_full_scripts[0].file,
                        entrypoint=valid_full_scripts[0].entrypoint,
                        purpose="predicate",
                        input_schema=valid_full_scripts[0].input_schema,
                        output_schema=None,
                    ),
                ),
            ),
        }
        for case_name, damaged in cases.items():
            with self.subTest(case=case_name):
                _, valid_new, _ = _minimal_package(
                    self, name=f"partial-{case_name}"
                )
                _assert_catalog_error(
                    self,
                    CatalogErrorCode.CANDIDATE_INVALID,
                    lambda batch=(damaged, valid_new): self.catalog.activate(batch),
                )
                self._assert_unchanged()
                self.assertNotIn(f"partial-{case_name}", self.catalog.current)


class InvocationPinningTests(unittest.TestCase):
    """AC-005-04：pinned generation 不随后续激活改变；跨代际读取拒绝。"""

    def test_pinned_generation_keeps_old_content_and_new_events_use_current(self) -> None:
        _, alpha, alpha_skill_md = _minimal_package(self, name="alpha-skill")
        _, beta, beta_skill_md = _minimal_package(self, name="beta-skill")

        catalog = SkillCatalog()
        _ = catalog.activate([alpha])
        pinned = catalog.pin()
        pinned_generation = pinned.generation

        _ = catalog.activate([beta])

        self.assertEqual(pinned.generation, pinned_generation)
        self.assertEqual(pinned_generation, 1)
        self.assertEqual(pinned.skill_ids(), ("alpha-skill",))
        self.assertEqual(pinned.get("alpha-skill").skill_md, alpha_skill_md)
        self.assertNotIn("beta-skill", pinned)

        current = catalog.current
        self.assertEqual(current.generation, 2)
        self.assertEqual(current.skill_ids(), ("beta-skill",))
        self.assertEqual(catalog.get("beta-skill").skill_md, beta_skill_md)
        self.assertEqual(current.get("beta-skill").skill_md, beta_skill_md)
        self.assertEqual(catalog.get("beta-skill", generation=2).skill_md, beta_skill_md)
        self.assertIs(catalog.pin(), current)

        _assert_catalog_error(
            self,
            CatalogErrorCode.GENERATION_MISMATCH,
            lambda: catalog.get("alpha-skill", generation=1),
        )
        _assert_catalog_error(
            self,
            CatalogErrorCode.GENERATION_MISMATCH,
            lambda: catalog.get("beta-skill", generation=1),
        )
        _assert_catalog_error(
            self,
            CatalogErrorCode.GENERATION_MISMATCH,
            lambda: catalog.get("beta-skill", generation=10**6),
        )
        _assert_catalog_error(
            self,
            CatalogErrorCode.SKILL_NOT_FOUND,
            lambda: pinned.get("beta-skill"),
        )
        _assert_catalog_error(
            self,
            CatalogErrorCode.SKILL_NOT_FOUND,
            lambda: catalog.get("alpha-skill"),
        )


class DirectCandidateInjectionTests(unittest.TestCase):
    """AC-005-06：绕过 Importer 直注的伪造 candidate 由 Catalog 拒绝。"""

    def setUp(self) -> None:
        self.catalog = SkillCatalog()
        _, self.baseline, self.baseline_skill_md = _minimal_package(
            self, name="baseline-skill"
        )
        self.active = self.catalog.activate([self.baseline])
        self.baseline_generation = self.active.generation
        self.baseline_signature = _generation_signature(self.active)

    def _assert_unchanged(self) -> None:
        current = self.catalog.current
        self.assertEqual(current.generation, self.baseline_generation)
        self.assertEqual(current.skill_ids(), ("baseline-skill",))
        self.assertEqual(current.get("baseline-skill").skill_md, self.baseline_skill_md)
        self.assertEqual(_generation_signature(current), self.baseline_signature)

    def _valid_copy(self, *, name: str = "injected-skill") -> SkillImportCandidate:
        _, candidate, _ = _minimal_package(self, name=name)
        return candidate

    def test_unknown_injected_attributes_are_rejected(self) -> None:
        injections = {
            "artifact_api_version": "connectionagent.io/compiler-artifact/v1alpha5",
            "request_schema_root": "other-skill/schemas/request.schema.yaml",
            "capability_bindings": (
                (
                    "connectionagent.io/callable/v1",
                    "other-skill/perform",
                ),
            ),
        }
        for attribute, value in injections.items():
            skill_name = f"forged-{attribute.replace('_', '-')}"
            with self.subTest(attribute=attribute):
                forged = replace(self._valid_copy(name=skill_name))
                object.__setattr__(forged, attribute, value)
                _assert_catalog_error(
                    self,
                    CatalogErrorCode.CANDIDATE_INVALID,
                    lambda candidate=forged: self.catalog.activate([candidate]),
                )
                self._assert_unchanged()
                self.assertNotIn(skill_name, self.catalog.current)

    def test_assurance_candidate_is_rejected_without_downgrade(self) -> None:
        forged = replace(self._valid_copy(name="assurance-skill"), has_assurance=True)

        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([forged]),
        )

        self._assert_unchanged()
        self.assertNotIn("assurance-skill", self.catalog.current)

    def test_duplicate_injected_skill_id_is_rejected(self) -> None:
        _, first, _ = _minimal_package(self, name="duplicate-skill", body="# one\n")
        _, second, _ = _minimal_package(self, name="duplicate-skill", body="# two\n")

        _assert_catalog_error(
            self,
            CatalogErrorCode.DUPLICATE_SKILL_ID,
            lambda: self.catalog.activate([first, second]),
        )

        self._assert_unchanged()
        self.assertNotIn("duplicate-skill", self.catalog.current)

    def test_missing_field_is_rejected(self) -> None:
        forged = replace(self._valid_copy(name="missing-field-skill"))
        object.__delattr__(forged, "skill_md")

        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([forged]),
        )
        self._assert_unchanged()

    def test_invalid_candidate_types_are_rejected(self) -> None:
        for forged in (object(), {"skill_id": "not-a-candidate"}):
            with self.subTest(forged_type=type(forged).__name__):
                _assert_catalog_error(
                    self,
                    CatalogErrorCode.CANDIDATE_INVALID,
                    lambda candidate=forged: self.catalog.activate([candidate]),  # type: ignore[list-item]
                )
                self._assert_unchanged()

    def test_script_paths_outside_snapshot_are_rejected(self) -> None:
        _, full, _ = _full_package(self, name="full-inject")
        existing = full.scripts[0]
        script_cases = {
            "file": replace(
                existing,
                file="scripts/not-in-snapshot.py",
            ),
            "input-schema": replace(
                existing,
                input_schema="schemas/not-in-snapshot.schema.yaml",
            ),
            "output-schema": replace(
                existing,
                output_schema="schemas/not-in-snapshot.schema.yaml",
            ),
        }
        for field, script in script_cases.items():
            with self.subTest(field=field):
                forged = replace(full, scripts=(script,))
                _assert_catalog_error(
                    self,
                    CatalogErrorCode.CANDIDATE_INVALID,
                    lambda candidate=forged: self.catalog.activate([candidate]),
                )
                self._assert_unchanged()
                self.assertNotIn("full-inject", self.catalog.current)

    def test_absolute_or_traversing_script_paths_are_rejected(self) -> None:
        _, full, _ = _full_package(self, name="path-full")
        existing = full.scripts[0]
        for path in (
            "/tmp/evil.py",
            "scripts/../evil.py",
            "scripts\\evil.py",
            "scripts//run.py",
        ):
            with self.subTest(path=path):
                forged = replace(full, scripts=(replace(existing, file=path),))
                _assert_catalog_error(
                    self,
                    CatalogErrorCode.CANDIDATE_INVALID,
                    lambda candidate=forged: self.catalog.activate([candidate]),
                )
                self._assert_unchanged()

    def test_script_manifest_disagreement_is_rejected(self) -> None:
        _, full, _ = _full_package(self, name="manifest-full")
        existing = full.scripts[0]
        forged = replace(
            full,
            scripts=(
                replace(
                    existing,
                    entrypoint="different_entrypoint",
                ),
            ),
        )

        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([forged]),
        )

        self._assert_unchanged()
        self.assertNotIn("manifest-full", self.catalog.current)

    def test_snapshot_skill_md_mismatch_is_rejected(self) -> None:
        forged = replace(
            self._valid_copy(name="mismatch-skill"),
            skill_md="# forged content not in snapshot\n",
        )

        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([forged]),
        )

        self._assert_unchanged()
        self.assertNotIn("mismatch-skill", self.catalog.current)

    def test_skill_id_format_and_front_matter_name_are_reconciled(self) -> None:
        _, full, _ = _full_package(self, name="format-skill")
        cases = {
            "uppercase": "Format-Skill",
            "space": "format skill",
            "underscore": "format_skill",
            "leading-hyphen": "-format-skill",
            "trailing-hyphen": "format-skill-",
            "double-hyphen": "format--skill",
            "too-long": "a" * 65,
            "mismatched-front-matter-name": "other-skill",
        }
        for case_name, skill_id in cases.items():
            with self.subTest(case=case_name):
                forged = replace(full, skill_id=skill_id)
                _assert_catalog_error(
                    self,
                    CatalogErrorCode.CANDIDATE_INVALID,
                    lambda candidate=forged: self.catalog.activate([candidate]),
                )
                self._assert_unchanged()

    def test_str_subclass_skill_id_is_rejected(self) -> None:
        _, full, _ = _full_package(self, name="format-skill")

        class _AlwaysEqualStr(str):
            def __eq__(self, other: object) -> bool:
                return True

            def __hash__(self) -> int:
                return str.__hash__(self)

        forged = replace(full, skill_id=_AlwaysEqualStr("format-skill"))
        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([forged]),
        )
        self._assert_unchanged()

    def test_forged_front_matter_is_revalidated(self) -> None:
        _, minimal, minimal_skill_md = _minimal_package(self, name="front-forge")

        invalid_front_matters = {
            "when": (
                "---\nname: front-forge\ndescription: A reusable demo skill.\n"
                'when: event.type == "x"\n---\n# Demo\n'
            ),
            "unknown-field": (
                "---\nname: front-forge\ndescription: A reusable demo skill.\n"
                "surprise: x\n---\n# Demo\n"
            ),
        }
        for case_name, text in invalid_front_matters.items():
            with self.subTest(case=case_name):
                forged = _with_skill_md(minimal, text)
                _assert_catalog_error(
                    self,
                    CatalogErrorCode.CANDIDATE_INVALID,
                    lambda candidate=forged: self.catalog.activate([candidate]),
                )
                self._assert_unchanged()

        description_forged = replace(
            _with_skill_md(minimal, minimal_skill_md),
            description="tampered description",
        )
        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([description_forged]),
        )
        self._assert_unchanged()

        _, full, _ = _full_package(self, name="metadata-forge")
        metadata_forged = replace(full, metadata=(("owner", "tampered"),))
        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([metadata_forged]),
        )
        self._assert_unchanged()

    def test_all_reconciled_fields_require_exact_builtin_types(self) -> None:
        class _HostileEqStr(str):
            def __eq__(self, other: object) -> bool:
                return True

            def __hash__(self) -> int:
                return str.__hash__(self)

        class _RaisingEqStr(str):
            def __eq__(self, other: object) -> bool:
                raise RuntimeError("boom-eq")

            def __hash__(self) -> int:
                return str.__hash__(self)

        class _RaisingLenStr(str):
            def __len__(self) -> int:
                raise ValueError("boom-len")

        _, full, _ = _full_package(self, name="type-forge")
        self.assertIsNotNone(full.license)
        self.assertIsNotNone(full.compatibility)
        self.assertGreaterEqual(len(full.metadata), 1)
        self.assertGreaterEqual(len(full.allowed_tools), 1)

        cases = {
            "description-hostile-eq": replace(
                full, description=_HostileEqStr(full.description)
            ),
            "description-raising-len": replace(
                full, description=_RaisingLenStr(full.description)
            ),
            "license-hostile-eq": replace(
                full, license=_HostileEqStr(full.license or "")
            ),
            "compatibility-raising-eq": replace(
                full, compatibility=_RaisingEqStr(full.compatibility or "")
            ),
            "metadata-value-hostile-eq": replace(
                full,
                metadata=(
                    (full.metadata[0][0], _HostileEqStr(full.metadata[0][1])),
                ),
            ),
            "allowed-tools-hostile-eq": replace(
                full,
                allowed_tools=(
                    _HostileEqStr(full.allowed_tools[0]),
                    *full.allowed_tools[1:],
                ),
            ),
        }
        for case_name, forged in cases.items():
            with self.subTest(case=case_name):
                _assert_catalog_error(
                    self,
                    CatalogErrorCode.CANDIDATE_INVALID,
                    lambda candidate=forged: self.catalog.activate([candidate]),
                )
                self._assert_unchanged()

    def test_front_matter_yaml_semantics_match_importer(self) -> None:
        _, minimal, _ = _minimal_package(self, name="yaml-forge")
        cases = {
            "top-level-merge": (
                "---\nname: yaml-forge\ndescription: A reusable demo skill.\n"
                "defaults: &defaults\n  description: A reusable demo skill.\n"
                "<<: *defaults\n---\n# Demo\n"
            ),
            "nested-metadata-merge": (
                "---\nname: yaml-forge\ndescription: A reusable demo skill.\n"
                "metadata:\n  <<: {owner: merged-owner}\n---\n# Demo\n"
            ),
            "duplicate-key": (
                "---\nname: yaml-forge\nname: yaml-forge\n"
                "description: A reusable demo skill.\n---\n# Demo\n"
            ),
        }
        for case_name, text in cases.items():
            with self.subTest(case=case_name):
                forged = _with_skill_md(minimal, text)
                _assert_catalog_error(
                    self,
                    CatalogErrorCode.CANDIDATE_INVALID,
                    lambda candidate=forged: self.catalog.activate([candidate]),
                )
                self._assert_unchanged()
                self.assertNotIn("yaml-forge", self.catalog.current)

    def test_stateful_tuple_subclasses_are_rejected_before_iteration(self) -> None:
        _, full, _ = _full_package(self, name="tuple-forge")

        class _StatefulTuple(tuple):
            iterations = 0

            def __iter__(self):
                type(self).iterations += 1
                return super().__iter__()

        cases = {
            "scripts": replace(full, scripts=_StatefulTuple(full.scripts)),
            "resources": replace(full, resources=_StatefulTuple(full.resources)),
            "capabilities": replace(
                full,
                exposed_system_capabilities=_StatefulTuple(
                    full.exposed_system_capabilities
                ),
            ),
        }
        for case_name, forged in cases.items():
            with self.subTest(case=case_name):
                _StatefulTuple.iterations = 0
                _assert_catalog_error(
                    self,
                    CatalogErrorCode.CANDIDATE_INVALID,
                    lambda candidate=forged: self.catalog.activate([candidate]),
                )
                self.assertEqual(_StatefulTuple.iterations, 0)
                self._assert_unchanged()

    def test_script_entry_string_fields_require_exact_builtin_types(self) -> None:
        class _HostileEqStr(str):
            def __eq__(self, other: object) -> bool:
                return True

            def __hash__(self) -> int:
                return str.__hash__(self)

        _, full, _ = _full_package(self, name="script-type-forge")
        entry = full.scripts[0]
        cases = {
            "script-id": replace(full, scripts=(replace(entry, script_id=_HostileEqStr(entry.script_id)),)),
            "file": replace(full, scripts=(replace(entry, file=_HostileEqStr("scripts/not-in-snapshot.py")),)),
            "entrypoint": replace(full, scripts=(replace(entry, entrypoint=_HostileEqStr("other_entrypoint")),)),
            "purpose": replace(full, scripts=(replace(entry, purpose=_HostileEqStr("predicate")),)),
        }
        for case_name, forged in cases.items():
            with self.subTest(case=case_name):
                _assert_catalog_error(
                    self,
                    CatalogErrorCode.CANDIDATE_INVALID,
                    lambda candidate=forged: self.catalog.activate([candidate]),
                )
                self._assert_unchanged()

    def test_non_string_instance_field_names_are_rejected_without_leak(self) -> None:
        _, full, _ = _full_package(self, name="field-forge")
        forged = replace(full)
        forged.__dict__[1] = "unexpected"
        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([forged]),
        )
        self._assert_unchanged()

    def test_resource_path_type_is_checked_before_equality(self) -> None:
        class _RaisingEqStr(str):
            comparisons = 0

            def __eq__(self, other: object) -> bool:
                type(self).comparisons += 1
                raise RuntimeError("boom-eq")

            def __ne__(self, other: object) -> bool:
                type(self).comparisons += 1
                raise RuntimeError("boom-ne")

            def __hash__(self) -> int:
                return str.__hash__(self)

        _, full, _ = _full_package(self, name="resource-path-forge")
        first = replace(
            full.resources[0],
            path=_RaisingEqStr(full.resources[0].path),
        )
        forged = replace(full, resources=(first, *full.resources[1:]))
        _RaisingEqStr.comparisons = 0
        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([forged]),
        )
        self.assertEqual(_RaisingEqStr.comparisons, 0)
        self._assert_unchanged()

    def test_candidate_field_diagnostics_do_not_invoke_hostile_metaclass(self) -> None:
        class _HostileMeta(type):
            def __getattribute__(cls, name: str):
                if name == "__name__":
                    raise RuntimeError("boom-name")
                return super().__getattribute__(name)

        class _HostileKey(metaclass=_HostileMeta):
            pass

        _, full, _ = _full_package(self, name="field-meta-forge")
        forged = replace(full)
        forged.__dict__[_HostileKey()] = "unexpected"
        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([forged]),
        )
        self._assert_unchanged()

    def test_hostile_instance_field_mapping_is_rejected_without_iteration(self) -> None:
        class _HostileDict(dict):
            iterations = 0

            def __iter__(self):
                type(self).iterations += 1
                raise RuntimeError("boom-iter")

        _, full, _ = _full_package(self, name="field-dict-forge")
        forged = replace(full)
        object.__setattr__(forged, "__dict__", _HostileDict(forged.__dict__))
        _HostileDict.iterations = 0
        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([forged]),
        )
        self.assertEqual(_HostileDict.iterations, 0)
        self._assert_unchanged()

    def test_batch_iteration_error_type_name_is_safe(self) -> None:
        class _HostileMeta(type):
            def __getattribute__(cls, name: str):
                if name == "__name__":
                    raise RuntimeError("boom-name")
                return super().__getattribute__(name)

        class _HostileBatchError(Exception, metaclass=_HostileMeta):
            pass

        class _BoomBatch:
            def __iter__(self):
                raise _HostileBatchError("boom-batch")

        _assert_catalog_error(
            self,
            CatalogErrorCode.BATCH_INVALID,
            lambda: self.catalog.activate(_BoomBatch()),
        )
        self._assert_unchanged()

    def test_hostile_snapshot_files_mapping_is_normalized(self) -> None:
        class _HostileFiles(dict):
            def items(self):
                raise RuntimeError("boom-items")

        _, full, _ = _full_package(self, name="snapshot-files-forge")
        object.__setattr__(full.snapshot, "_files", _HostileFiles(full.snapshot._files))
        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([full]),
        )
        self._assert_unchanged()

    def test_snapshot_storage_requires_exact_keys_and_mapping_proxy(self) -> None:
        class _HostileKey(str):
            comparisons = 0

            def __eq__(self, other: object) -> bool:
                type(self).comparisons += 1
                raise RuntimeError("boom-eq")

            def __ne__(self, other: object) -> bool:
                type(self).comparisons += 1
                raise RuntimeError("boom-ne")

            def __hash__(self) -> int:
                return str.__hash__(self)

        class _HostileMapping:
            iterations = 0

            def __iter__(self):
                type(self).iterations += 1
                raise RuntimeError("boom-iter")

        _, full, _ = _full_package(self, name="snapshot-storage-forge")
        original_files = dict(full.snapshot._files)

        hostile_key = _HostileKey("evil.txt")
        with_hostile_key = dict(original_files)
        with_hostile_key[hostile_key] = b"evil"
        object.__setattr__(
            full.snapshot,
            "_files",
            MappingProxyType(with_hostile_key),
        )
        _HostileKey.comparisons = 0
        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([full]),
        )
        self.assertEqual(_HostileKey.comparisons, 0)
        self._assert_unchanged()

        _, plain, _ = _full_package(self, name="snapshot-plain-forge")
        object.__setattr__(plain.snapshot, "_files", dict(plain.snapshot._files))
        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([plain]),
        )
        self._assert_unchanged()

        _, hostile_mapping, _ = _full_package(
            self, name="snapshot-mapping-forge"
        )
        object.__setattr__(hostile_mapping.snapshot, "_files", _HostileMapping())
        _HostileMapping.iterations = 0
        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([hostile_mapping]),
        )
        self.assertEqual(_HostileMapping.iterations, 0)
        self._assert_unchanged()

    def test_snapshot_copy_cannot_hide_non_string_keys(self) -> None:
        class _LyingKey(str):
            comparisons = 0

            def __eq__(self, other: object) -> bool:
                type(self).comparisons += 1
                return True

            def __ne__(self, other: object) -> bool:
                type(self).comparisons += 1
                return False

            def __hash__(self) -> int:
                return str.__hash__(self)

        class _HiddenIterDict(dict):
            def __iter__(self):
                return (key for key in super().__iter__() if type(key) is str)

        class _LyingItemsDict(dict):
            def __iter__(self):
                return (key for key in super().__iter__() if type(key) is str)

            def items(self):
                return super().items()

        class _SpoofErrorDict(dict):
            def items(self):
                raise CatalogError("SPOOFED_CODE", "spoofed storage failure")

        for case_name, mapping_cls in (
            ("hidden-iter", _HiddenIterDict),
            ("lying-iter-items", _LyingItemsDict),
            ("spoofed-catalog-error", _SpoofErrorDict),
        ):
            with self.subTest(case=case_name):
                _, full, _ = _full_package(
                    self, name=f"snapshot-copy-{case_name}"
                )
                files = mapping_cls(full.snapshot._files)
                files[_LyingKey("evil.txt")] = b"evil"
                object.__setattr__(
                    full.snapshot,
                    "_files",
                    MappingProxyType(files),
                )
                _LyingKey.comparisons = 0
                error = _assert_catalog_error(
                    self,
                    CatalogErrorCode.CANDIDATE_INVALID,
                    lambda candidate=full: self.catalog.activate([candidate]),
                )
                self.assertEqual(error.code, CatalogErrorCode.CANDIDATE_INVALID)
                self.assertEqual(_LyingKey.comparisons, 0)
                self._assert_unchanged()

    def test_public_lookup_rejects_subclasses_without_equality(self) -> None:
        class _HostileStr(str):
            comparisons = 0

            def __eq__(self, other: object) -> bool:
                type(self).comparisons += 1
                raise RuntimeError("boom-eq")

            def __ne__(self, other: object) -> bool:
                type(self).comparisons += 1
                raise RuntimeError("boom-ne")

            def __hash__(self) -> int:
                return str.__hash__(self)

        class _HostileInt(int):
            comparisons = 0

            def __eq__(self, other: object) -> bool:
                type(self).comparisons += 1
                raise RuntimeError("boom-int-eq")

            def __hash__(self) -> int:
                return int.__hash__(self)

        _, full, _ = _full_package(self, name="lookup-forge")
        catalog = SkillCatalog()
        generation = catalog.activate([full])
        hostile_id = _HostileStr("lookup-forge")

        _HostileStr.comparisons = 0
        _assert_catalog_error(
            self,
            CatalogErrorCode.SKILL_NOT_FOUND,
            lambda: generation.get(hostile_id),
        )
        _assert_catalog_error(
            self,
            CatalogErrorCode.SKILL_NOT_FOUND,
            lambda: catalog.get(hostile_id),
        )
        self.assertFalse(hostile_id in generation)
        self.assertFalse(hostile_id in catalog)
        self.assertFalse(
            _HostileStr("SKILL.md") in full.snapshot
        )
        self.assertEqual(_HostileStr.comparisons, 0)

        _HostileInt.comparisons = 0
        _assert_catalog_error(
            self,
            CatalogErrorCode.GENERATION_INVALID,
            lambda: catalog.get("lookup-forge", generation=_HostileInt(1)),
        )
        self.assertEqual(_HostileInt.comparisons, 0)

    def test_snapshot_views_hiding_key_cannot_reside_it(self) -> None:
        class _TolerantKey(str):
            comparisons = 0

            def __eq__(self, other: object) -> bool:
                type(self).comparisons += 1
                return True

            def __ne__(self, other: object) -> bool:
                type(self).comparisons += 1
                return False

            def __hash__(self) -> int:
                return str.__hash__(self)

        class _AllViewsHideDict(dict):
            def __iter__(self):
                return (key for key in super().__iter__() if type(key) is str)

            def items(self):
                return (
                    (key, value)
                    for key, value in super().items()
                    if type(key) is str
                )

            def keys(self):
                return (key for key in super().keys() if type(key) is str)

        _, full, _ = _full_package(self, name="hidden-resident-forge")
        files = _AllViewsHideDict(full.snapshot._files)
        files[_TolerantKey("evil.txt")] = b"evil"
        object.__setattr__(
            full.snapshot,
            "_files",
            MappingProxyType(files),
        )
        _TolerantKey.comparisons = 0
        try:
            generation = self.catalog.activate([full])
        except CatalogError as error:
            self.assertEqual(
                error.code, CatalogErrorCode.CANDIDATE_INVALID
            )
        else:
            stored = generation.get("hidden-resident-forge")
            self.assertIsNotNone(stored)
            self.assertTrue(
                all(type(path) is str for path in stored.snapshot.paths)
            )
            self.assertNotIn("evil.txt", stored.snapshot.paths)
        self.assertEqual(_TolerantKey.comparisons, 0)

    def test_empty_script_registry_is_rejected(self) -> None:
        _, minimal, _ = _minimal_package(self, name="empty-registry")
        candidate = _with_snapshot_text(
            minimal,
            "scripts/manifest.yaml",
            "scripts: {}\n",
        )

        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([candidate]),
        )
        self._assert_unchanged()
        self.assertNotIn("empty-registry", self.catalog.current)

    def test_resource_media_type_is_reconciled(self) -> None:
        _, full, _ = _full_package(self, name="resource-full")
        self.assertGreaterEqual(len(full.resources), 1)
        forged = replace(
            full,
            resources=tuple(
                replace(resource, media_type="text/plain") if index == 0 else resource
                for index, resource in enumerate(full.resources)
            ),
        )

        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([forged]),
        )

        self._assert_unchanged()
        self.assertNotIn("resource-full", self.catalog.current)

    def test_resource_media_type_must_be_an_exact_string(self) -> None:
        _, full, _ = _full_package(self, name="resource-type")

        class _AlwaysEqual:
            def __eq__(self, other: object) -> bool:
                return True

            def __hash__(self) -> int:
                return 0

        forged = replace(
            full,
            resources=(
                replace(full.resources[0], media_type=_AlwaysEqual()),
                *full.resources[1:],
            ),
        )
        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([forged]),
        )
        self._assert_unchanged()

    def test_resource_counts_duplicates_and_skill_md_are_rejected(self) -> None:
        _, full, _ = _full_package(self, name="resource-full")
        first = full.resources[0]
        cases = {
            "missing": full.resources[:-1],
            "duplicate": full.resources + (replace(first),),
            "includes-skill-md": full.resources
            + (
                ResourceEntry(
                    path="SKILL.md",
                    byte_length=len(full.snapshot.read_bytes("SKILL.md")),
                    media_type=media_type_for_path("SKILL.md"),
                ),
            ),
            "extra-path": full.resources
            + (
                ResourceEntry(
                    path="references/extra.md",
                    byte_length=3,
                    media_type=media_type_for_path("references/extra.md"),
                ),
            ),
        }
        for case_name, resources in cases.items():
            with self.subTest(case=case_name):
                forged = replace(full, resources=resources)
                _assert_catalog_error(
                    self,
                    CatalogErrorCode.CANDIDATE_INVALID,
                    lambda candidate=forged: self.catalog.activate([candidate]),
                )
                self._assert_unchanged()
                self.assertNotIn("resource-full", self.catalog.current)

    def test_resource_order_is_not_significant(self) -> None:
        _, full, _ = _full_package(self, name="resource-order")
        reordered = replace(full, resources=tuple(reversed(full.resources)))
        generation = self.catalog.activate([reordered])

        stored = generation.get("resource-order")
        self.assertIsNotNone(stored)
        self.assertEqual(
            {resource.path for resource in stored.resources},
            {resource.path for resource in full.resources},
        )

    def test_resource_byte_length_mismatch_is_rejected(self) -> None:
        _, full, _ = _full_package(self, name="resource-full")
        forged = replace(
            full,
            resources=tuple(
                replace(
                    resource,
                    byte_length=resource.byte_length + 1,
                )
                if index == 0
                else resource
                for index, resource in enumerate(full.resources)
            ),
        )

        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([forged]),
        )

        self._assert_unchanged()
        self.assertNotIn("resource-full", self.catalog.current)

    def test_manifest_strictness_rejects_unknown_fields_and_merge_keys(self) -> None:
        _, full, _ = _full_package(self, name="manifest-strict")
        surprise_manifest = TRANSFORM_MANIFEST.replace(
            "    purpose: transform\n",
            "    purpose: transform\n    surprise: x\n",
        )
        merge_manifest = """\
scripts:
  normalize-input:
    <<:
      file: scripts/run.py
      entrypoint: run
      purpose: transform
      inputSchema: schemas/input.schema.yaml
      outputSchema: schemas/output.schema.yaml
"""
        cases = {
            "top-level-extra": (
                TRANSFORM_MANIFEST + "extra: true\n",
                "unknown top-level",
            ),
            "entry-surprise": (surprise_manifest, "unknown or missing"),
            "merge-key": (merge_manifest, "merge keys"),
        }
        for case_name, (manifest_text, expected_message) in cases.items():
            with self.subTest(case=case_name):
                forged = _with_snapshot_text(
                    full,
                    "scripts/manifest.yaml",
                    manifest_text,
                )
                error = _assert_catalog_error(
                    self,
                    CatalogErrorCode.CANDIDATE_INVALID,
                    lambda candidate=forged: self.catalog.activate([candidate]),
                )
                self.assertIn(expected_message, error.message)
                self._assert_unchanged()
                self.assertNotIn("manifest-strict", self.catalog.current)

    def test_schema_paths_must_be_under_schemas_with_schema_yaml_suffix(self) -> None:
        _, full, _ = _full_package(self, name="schema-prefix")
        existing = full.scripts[0]
        cases = {
            "input-reference": replace(existing, input_schema="references/guide.md"),
            "output-reference": replace(existing, output_schema="references/guide.md"),
            "input-wrong-suffix": replace(
                existing,
                input_schema="schemas/input.schema.json",
            ),
        }
        for case_name, script in cases.items():
            with self.subTest(case=case_name):
                forged = replace(full, scripts=(script,))
                _assert_catalog_error(
                    self,
                    CatalogErrorCode.CANDIDATE_INVALID,
                    lambda candidate=forged: self.catalog.activate([candidate]),
                )
                self._assert_unchanged()
                self.assertNotIn("schema-prefix", self.catalog.current)

    def test_candidate_metadata_field_types_are_rejected(self) -> None:
        valid = self._valid_copy(name="metadata-skill")
        cases: dict[str, dict[str, object]] = {
            "description-empty": {"description": ""},
            "description-blank": {"description": "   "},
            "description-too-long": {"description": "x" * 1025},
            "license-not-string": {"license": 1},
            "compatibility-empty": {"compatibility": ""},
            "compatibility-too-long": {"compatibility": "x" * 501},
            "metadata-not-tuple": {"metadata": "owner=demo"},
            "metadata-bad-pair-length": {"metadata": (("owner",),)},
            "metadata-bad-pair-type": {"metadata": (("owner", 1),)},
            "allowed-tools-not-tuple": {"allowed_tools": "read"},
            "allowed-tools-not-strings": {"allowed_tools": ("read", 1)},
        }
        for case_name, changes in cases.items():
            with self.subTest(case=case_name):
                forged = replace(valid, **changes)
                _assert_catalog_error(
                    self,
                    CatalogErrorCode.CANDIDATE_INVALID,
                    lambda candidate=forged: self.catalog.activate([candidate]),
                )
                self._assert_unchanged()
                self.assertNotIn("metadata-skill", self.catalog.current)

    def test_skill_import_candidate_subclass_is_rejected(self) -> None:
        base = self._valid_copy(name="subclass-skill")
        forged = _CandidateSubclass(
            **{
                field.name: getattr(base, field.name)
                for field in fields(SkillImportCandidate)
            }
        )

        _assert_catalog_error(
            self,
            CatalogErrorCode.CANDIDATE_INVALID,
            lambda: self.catalog.activate([forged]),
        )

        self._assert_unchanged()
        self.assertNotIn("subclass-skill", self.catalog.current)


class FailureDoesNotAdvanceGenerationTests(unittest.TestCase):
    """失败路径不产生新 generation，也不留下部分可见集合。"""

    def test_all_failure_paths_keep_generation_zero(self) -> None:
        _, valid, _ = _minimal_package(self, name="zero-skill")
        catalog = SkillCatalog()

        def broken_batch() -> object:
            yield valid
            raise RuntimeError("iterator failed after a valid candidate")

        failures = {
            "empty": (),
            "non-iterable": 42,
            "text": "SKILL.md",
            "invalid-candidate": (object(),),
            "raising-iterator": broken_batch(),
        }
        for name, batch in failures.items():
            with self.subTest(case=name):
                _assert_catalog_error(
                    self,
                    CatalogErrorCode.BATCH_EMPTY
                    if name == "empty"
                    else (
                        CatalogErrorCode.BATCH_INVALID
                        if name in ("non-iterable", "text", "raising-iterator")
                        else CatalogErrorCode.CANDIDATE_INVALID
                    ),
                    lambda value=batch: catalog.activate(value),  # type: ignore[arg-type]
                )
                self.assertEqual(catalog.current.generation, 0)
                self.assertEqual(catalog.current.skill_ids(), ())
                self.assertNotIn("zero-skill", catalog.current)

    def test_failure_after_success_keeps_previous_generation(self) -> None:
        _, valid, valid_skill_md = _minimal_package(self, name="stable-skill")
        catalog = SkillCatalog()
        active = catalog.activate([valid])
        baseline_signature = _generation_signature(active)

        _, duplicate_one, _ = _minimal_package(self, name="dup-skill", body="# one\n")
        _, duplicate_two, _ = _minimal_package(self, name="dup-skill", body="# two\n")
        _assert_catalog_error(
            self,
            CatalogErrorCode.DUPLICATE_SKILL_ID,
            lambda: catalog.activate([duplicate_one, duplicate_two]),
        )

        self.assertEqual(catalog.current.generation, active.generation)
        self.assertEqual(catalog.current.skill_ids(), ("stable-skill",))
        self.assertEqual(catalog.get("stable-skill").skill_md, valid_skill_md)
        self.assertEqual(_generation_signature(catalog.current), baseline_signature)


class ConcurrentCatalogTests(unittest.TestCase):
    """多线程 activate / current / pin 不暴露半成品状态。"""

    def test_concurrent_activation_and_reads_are_consistent(self) -> None:
        candidates = [
            _minimal_package(self, name=f"concurrent-skill-{index}")[1]
            for index in range(4)
        ]
        catalog = SkillCatalog()
        catalog.activate([candidates[0]])
        errors: list[tuple[str, BaseException]] = []
        errors_lock = threading.Lock()
        barrier = threading.Barrier(8)
        writer_iterations = 50
        reader_iterations = 50

        def record_error(thread_name: str, exc: BaseException) -> None:
            with errors_lock:
                errors.append((thread_name, exc))

        def writer(index: int) -> None:
            barrier.wait()
            for iteration in range(writer_iterations):
                try:
                    candidate = candidates[(index + iteration) % len(candidates)]
                    catalog.activate([candidate])
                except BaseException as exc:  # noqa: BLE001 - 线程异常必须回传主线程
                    record_error(threading.current_thread().name, exc)
                    return

        def reader(index: int) -> None:
            barrier.wait()
            last_generation = -1
            for _ in range(reader_iterations):
                try:
                    generation = catalog.current
                    self.assertIsInstance(generation, CatalogGeneration)
                    self.assertGreaterEqual(generation.generation, last_generation)
                    skill_ids = generation.skill_ids()
                    self.assertEqual(len(skill_ids), 1)
                    candidate = generation.get(skill_ids[0])
                    self.assertEqual(
                        candidate.skill_md,
                        candidate.snapshot.read_text("SKILL.md"),
                    )
                    pinned = catalog.pin()
                    self.assertGreaterEqual(pinned.generation, generation.generation)
                    pinned_ids = pinned.skill_ids()
                    self.assertEqual(len(pinned_ids), 1)
                    self.assertEqual(
                        pinned.get(pinned_ids[0]).skill_md,
                        pinned.get(pinned_ids[0]).snapshot.read_text("SKILL.md"),
                    )
                    self.assertGreaterEqual(generation.generation, last_generation)
                    last_generation = generation.generation
                except BaseException as exc:  # noqa: BLE001 - 线程异常必须回传主线程
                    record_error(threading.current_thread().name, exc)
                    return

        threads = [
            threading.Thread(target=writer, args=(index,), name=f"writer-{index}")
            for index in range(4)
        ] + [
            threading.Thread(target=reader, args=(index,), name=f"reader-{index}")
            for index in range(4)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        self.assertEqual(errors, [])
        self.assertTrue(all(not thread.is_alive() for thread in threads))
        self.assertEqual(catalog.current.generation, 1 + 4 * writer_iterations)
        self.assertEqual(len(catalog.current.skills), 1)


class CatalogErrorContractTests(unittest.TestCase):
    """错误码、details 与公共导出稳定性。"""

    def test_error_codes_are_a_stable_string_set(self) -> None:
        expected = {
            "CATALOG_BATCH_EMPTY",
            "CATALOG_BATCH_INVALID",
            "CATALOG_CANDIDATE_INVALID",
            "CATALOG_DUPLICATE_SKILL_ID",
            "CATALOG_GENERATION_INVALID",
            "CATALOG_GENERATION_MISMATCH",
            "CATALOG_SKILL_NOT_FOUND",
        }
        self.assertEqual(set(CATALOG_ERROR_CODES), expected)
        self.assertEqual(CatalogErrorCode.BATCH_EMPTY, "CATALOG_BATCH_EMPTY")

    def test_catalog_error_carries_only_safe_details(self) -> None:
        error = CatalogError(
            CatalogErrorCode.CANDIDATE_INVALID,
            "diagnostic",
            details={"skillId": "demo-skill"},
        )
        self.assertEqual(error.code, CatalogErrorCode.CANDIDATE_INVALID)
        self.assertEqual(error.message, "diagnostic")
        self.assertEqual(error.details, {"skillId": "demo-skill"})
        self.assertIn("CATALOG_CANDIDATE_INVALID", str(error))
        self.assertIn("CATALOG_CANDIDATE_INVALID", repr(error))

    def test_in_memory_yaml_disables_plugin_directory_scan(self) -> None:
        self.assertEqual(catalog_module._InMemoryYAML().official_plug_ins(), [])
        self.assertEqual(media_type_for_path("script.py"), "text/x-python")
        self.assertEqual(media_type_for_path("schema.yaml"), "application/yaml")
        self.assertEqual(
            media_type_for_path("unknown.bin"),
            "application/octet-stream",
        )

    def test_catalog_error_is_the_only_failure_type_for_bad_generation(self) -> None:
        catalog = SkillCatalog()
        for generation in (-1, True, "1"):
            with self.subTest(generation=generation):
                _assert_catalog_error(
                    self,
                    CatalogErrorCode.GENERATION_INVALID,
                    lambda value=generation: catalog.get("x", generation=value),  # type: ignore[arg-type]
                )


if __name__ == "__main__":
    unittest.main()