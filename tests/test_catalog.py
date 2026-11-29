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
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from types import MappingProxyType
from unittest import mock

from ca_agent_next.skills import (
    CATALOG_ERROR_CODES,
    CatalogError,
    CatalogErrorCode,
    CatalogGeneration,
    PackageSnapshot,
    ScriptEntry,
    SkillCatalog,
    SkillImportCandidate,
    SkillImporter,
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
    ) -> str:
        text = (
            f"---\nname: {name or self.root.name}\ndescription: {description}\n---\n"
            f"{body}"
        )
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
    skill_md = package.skill_md(body="# Full\n\nUse the normalize script.\n")
    package.write("schemas/input.schema.yaml", SCHEMA)
    package.write("schemas/output.schema.yaml", SCHEMA)
    package.write("scripts/run.py", SCRIPT)
    package.write("scripts/manifest.yaml", TRANSFORM_MANIFEST)
    package.write("references/guide.md", "# Guide\n")
    return package, package.import_package(), skill_md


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
        _, candidate, skill_md = _minimal_package(self, name="source-skill")
        catalog = SkillCatalog()
        catalog.activate([candidate])

        object.__setattr__(candidate, "skill_md", "tampered after activation")

        self.assertEqual(catalog.get("source-skill").skill_md, skill_md)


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

        third = CatalogGeneration(3, {"first-skill": first})
        self.assertIsInstance(third.skills, MappingProxyType)
        with self.assertRaises(TypeError):
            third.skills["second-skill"] = second  # type: ignore[index]

    def test_invalid_generation_values_are_rejected(self) -> None:
        _, candidate, _ = _minimal_package(self, name="generation-skill")
        for invalid in (-1, True, "1", 1.0):
            with self.subTest(generation=invalid):
                _assert_catalog_error(
                    self,
                    CatalogErrorCode.GENERATION_INVALID,
                    lambda: CatalogGeneration(invalid, {candidate.skill_id: candidate}),  # type: ignore[arg-type]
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
        self.baseline_content = {
            skill_id: self.active.get(skill_id).skill_md
            for skill_id in self.active.skill_ids()
        }

    def _assert_unchanged(self) -> None:
        current = self.catalog.current
        self.assertEqual(current.generation, self.baseline_generation)
        self.assertEqual(current.skill_ids(), self.baseline_ids)
        for skill_id, skill_md in self.baseline_content.items():
            self.assertEqual(current.get(skill_id).skill_md, skill_md)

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

    def _assert_unchanged(self) -> None:
        current = self.catalog.current
        self.assertEqual(current.generation, self.baseline_generation)
        self.assertEqual(current.skill_ids(), ("baseline-skill",))
        self.assertEqual(current.get("baseline-skill").skill_md, self.baseline_skill_md)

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
                    self.assertEqual(generation.generation, generation.generation)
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