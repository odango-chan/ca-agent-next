"""SR-004 阶段 READY 范围模块验收：AC-004-01/02/05/06A。

覆盖无 Assurance Skill Package 的正向导入、Front Matter / 共享资源 / Schema /
Script Registry 负例、路径与符号链接安全、Artifact 与作者源拒绝、Package
snapshot 文本读取边界，以及 Compiler/子进程隔离。

运行方式：

    uv run --no-sync --locked --group dev --extra plugins python -m unittest discover -s tests -p test_importer.py -v
"""

from __future__ import annotations

import ast
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest import mock

import ca_agent_next.skills as skills_package
import ca_agent_next.skills.importer as importer_module

from ca_agent_next.skills import (
    MAX_SCHEMA_AMPLIFICATION_FACTOR,
    MAX_SCHEMA_DISTINCT_NODES,
    MAX_SCHEMA_EXPANSION_NODES,
    MAX_TEXT_BYTES,
    SYSTEM_CAPABILITY_RESOURCE_READ,
    SYSTEM_CAPABILITY_SCRIPT_EXECUTE,
    PackageSnapshot,
    ScriptEntry,
    SkillImportCandidate,
    SkillImportError,
    SkillImportErrorCode,
    SkillImporter,
)

NAME = "demo-skill"
DESCRIPTION = "A reusable demo skill."

NORMALIZE_INPUT_SCHEMA = """\
type: object
properties:
  text:
    type: string
required:
  - text
additionalProperties: false
"""

NORMALIZE_OUTPUT_SCHEMA = """\
type: object
properties:
  normalized:
    type: string
required:
  - normalized
additionalProperties: false
"""

PREDICATE_INPUT_SCHEMA = """\
type: object
properties:
  text:
    type: string
  evidence:
    type: object
    properties:
      text:
        type: object
        properties:
          refs:
            type: array
            items:
              type: string
required:
  - text
  - evidence
additionalProperties: false
"""

NORMALIZE_SCRIPT = """\
def run(payload):
    raise RuntimeError("transform script must not execute during import")
"""

PREDICATE_SCRIPT = """\
def evaluate(payload):
    raise RuntimeError("predicate script must not execute during import")
"""

UNREFERENCED_SCRIPT = """\
raise RuntimeError("unreferenced script must not be imported during import")
"""


def _registry(*entries: str) -> str:
    if not entries:
        return "scripts: {}\n"
    return "scripts:\n" + "".join(entries)


def _transform_entry(
    *,
    script_id: str = "normalize-qos",
    file: str = "scripts/normalize_qos.py",
    entrypoint: str = "run",
    input_schema: str = "schemas/normalize-input.schema.yaml",
    output_schema: str = "schemas/normalize-output.schema.yaml",
    extra: str = "",
) -> str:
    output_line = (
        f"    outputSchema: {output_schema}\n" if output_schema is not None else ""
    )
    body = (
        f"  {script_id}:\n"
        f"    file: {file}\n"
        f"    entrypoint: {entrypoint}\n"
        f"    purpose: transform\n"
        f"    inputSchema: {input_schema}\n"
        f"{output_line}"
        f"{extra}"
    )
    return body


def _predicate_entry(
    *,
    script_id: str = "qos-is-valid",
    file: str = "scripts/qos_is_valid.py",
    entrypoint: str = "evaluate",
    input_schema: str = "schemas/predicate-input.schema.yaml",
    extra: str = "",
) -> str:
    return (
        f"  {script_id}:\n"
        f"    file: {file}\n"
        f"    entrypoint: {entrypoint}\n"
        f"    purpose: predicate\n"
        f"    inputSchema: {input_schema}\n"
        f"{extra}"
    )


VALID_REGISTRY = _registry(_transform_entry(), _predicate_entry())


def _nested_flow_schema(depth: int) -> str:
    """构造紧凑的 JSON/YAML flow 风格深层嵌套 Schema，避免缩进撑爆 1 MiB。"""
    document = '{"type": "object"}'
    for _ in range(depth):
        document = '{"type": "object", "properties": {"n": ' + document + "}}"
    return document + "\n"


def _alias_dag_schema(depth: int) -> str:
    """构造 2^depth 展开次数的 YAML alias DAG（文本仍小于 2 KiB）。"""
    lines = ["node0: &node0", "  type: object"]
    for index in range(1, depth + 1):
        lines.extend(
            [
                f"node{index}: &node{index}",
                "  allOf:",
                f"    - *node{index - 1}",
                f"    - *node{index - 1}",
            ]
        )
    lines.extend(
        [
            "type: object",
            "allOf:",
            f"  - *node{depth}",
            f"  - *node{depth}",
        ]
    )
    return "\n".join(lines) + "\n"


def _module_file(module: str) -> tuple[Path, bool] | None:
    """把模块名解析为仓库内的源文件；返回 (path, is_package)。"""
    base = Path(__file__).resolve().parents[1] / "src"
    target = base.joinpath(*module.split("."))
    module_file = target.with_suffix(".py")
    if module_file.is_file():
        return module_file, False
    package_file = target / "__init__.py"
    if package_file.is_file():
        return package_file, True
    return None


class _RuntimeImportScanner(ast.NodeVisitor):
    """只收集运行时 import；``if TYPE_CHECKING:`` 分支不是运行时依赖。"""

    def __init__(self) -> None:
        self.nodes: list[ast.Import | ast.ImportFrom] = []

    def visit_If(self, node: ast.If) -> None:
        if isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING":
            return
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        self.nodes.append(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        self.nodes.append(node)


def _local_import_closure(entry: str) -> tuple[set[str], set[str]]:
    """静态遍历 ``ca_agent_next`` 依赖闭包，返回 (模块, import 目标)。

    包含父包 ``__init__``：Python 在导入子模块时必然执行父包初始化。非
    ``ca_agent_next`` 目标只记录不继续遍历。
    """
    resolved: set[str] = set()
    imported: set[str] = set()
    queue = [entry]
    while queue:
        module = queue.pop()
        if module in resolved:
            continue
        resolved.add(module)
        parts = module.split(".")
        for index in range(1, len(parts)):
            parent = ".".join(parts[:index])
            if parent.startswith("ca_agent_next") and parent not in resolved:
                queue.append(parent)
        located = _module_file(module)
        if located is None:
            continue
        path, is_package = located
        tree = ast.parse(path.read_bytes())
        scanner = _RuntimeImportScanner()
        scanner.visit(tree)
        for node in scanner.nodes:
            targets: list[str] = []
            if isinstance(node, ast.Import):
                targets = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0:
                    base = node.module or ""
                else:
                    if is_package:
                        base_parts = parts
                    else:
                        base_parts = parts[:-1]
                    keep = len(base_parts) - (node.level - 1)
                    base = ".".join(base_parts[:keep])
                    if node.module:
                        base = f"{base}.{node.module}" if base else node.module
                targets = [base] if base else []
            for target in targets:
                imported.add(target)
                if target.startswith("ca_agent_next"):
                    queue.append(target)
    return resolved, imported


class _Package:
    """临时目录中的真实 Skill Package 构造 helper（不依赖仓库 fixture）。"""

    def __init__(self, case: unittest.TestCase, directory_name: str = NAME) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        case.addCleanup(self._temporary.cleanup)
        self.case = case
        self.directory_name = directory_name
        self.base = Path(self._temporary.name)
        self.root = self.base / directory_name
        self.root.mkdir()

    def write(self, relative: str, content: str | bytes) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        # 显式写 UTF-8 bytes：Windows 的 write_text 会把 \n 变成 \r\n，
        # 而 Importer 的 snapshot 按原始字节保留正文；测试必须跨平台使用 LF。
        data = content if isinstance(content, bytes) else content.encode("utf-8")
        path.write_bytes(data)
        return path

    def mkdir(self, relative: str) -> Path:
        path = self.root / relative
        path.mkdir(parents=True, exist_ok=True)
        return path

    def write_outside(self, relative: str, content: str | bytes) -> Path:
        path = self.base / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        data = content if isinstance(content, bytes) else content.encode("utf-8")
        path.write_bytes(data)
        return path

    def skill_md(
        self,
        *,
        name: str | None = None,
        description: str = DESCRIPTION,
        extra: str = "",
        body: str = "# Demo\n\nFollow this guide.\n",
        raw: str | None = None,
    ) -> Path:
        if raw is not None:
            return self.write("SKILL.md", raw)
        effective_name = self.directory_name if name is None else name
        front_matter = f"name: {effective_name}\ndescription: {description}\n"
        if extra:
            front_matter += extra
            if not front_matter.endswith("\n"):
                front_matter += "\n"
        return self.write("SKILL.md", f"---\n{front_matter}---\n{body}")

    def import_package(self) -> SkillImportCandidate:
        return SkillImporter.import_package(self.root)

    def assert_rejected(self, code: str) -> SkillImportError:
        with self.case.assertRaises(SkillImportError) as raised:
            self.import_package()
        exception = raised.exception
        self.case.assertEqual(
            exception.code,
            code,
            f"unexpected error: {exception.code} {exception.message} {exception.details}",
        )
        self.case.assertNotIsInstance(exception, SkillImportCandidate)
        return exception


def _write_standard_schemas(package: _Package) -> None:
    package.write("schemas/normalize-input.schema.yaml", NORMALIZE_INPUT_SCHEMA)
    package.write("schemas/normalize-output.schema.yaml", NORMALIZE_OUTPUT_SCHEMA)
    package.write("schemas/predicate-input.schema.yaml", PREDICATE_INPUT_SCHEMA)


def _write_standard_scripts(package: _Package) -> None:
    package.write("scripts/normalize_qos.py", NORMALIZE_SCRIPT)
    package.write("scripts/qos_is_valid.py", PREDICATE_SCRIPT)
    package.write("scripts/unreferenced_helper.py", UNREFERENCED_SCRIPT)


def _full_package(case: unittest.TestCase, *, directory_name: str = NAME) -> _Package:
    package = _Package(case, directory_name=directory_name)
    package.skill_md(
        extra=(
            "license: Apache-2.0\n"
            "compatibility: Works with the demo environment\n"
            "metadata:\n"
            "  owner: demo-team\n"
            "allowed-tools: read write\n"
        )
    )
    _write_standard_schemas(package)
    _write_standard_scripts(package)
    package.write("scripts/manifest.yaml", VALID_REGISTRY)
    package.write("references/guide.md", "# Guide\n\nUse the normalize script.\n")
    package.write("assets/logo.bin", b"\x89PNG\r\n\x1a\n\x00\x01\x02\xff")
    return package


def _registry_package(
    case: unittest.TestCase,
    registry_text: str,
    *,
    extra_files: dict[str, str | bytes] | None = None,
) -> _Package:
    package = _Package(case)
    package.skill_md()
    _write_standard_schemas(package)
    _write_standard_scripts(package)
    package.write("scripts/manifest.yaml", registry_text)
    for relative, content in (extra_files or {}).items():
        package.write(relative, content)
    return package


def _schema_package(
    case: unittest.TestCase, schemas: dict[str, str | bytes]
) -> _Package:
    package = _Package(case)
    package.skill_md()
    for relative, content in schemas.items():
        package.write(relative, content)
    return package


class MinimalPackageTests(unittest.TestCase):
    """AC-004-01 正向导入的最小与完整路径。"""

    def test_minimal_skill_md_only_package(self) -> None:
        package = _Package(self)
        package.skill_md(body="# Demo\n\nOnly guidance.\n")

        candidate = package.import_package()

        self.assertEqual(candidate.skill_id, NAME)
        self.assertEqual(candidate.description, DESCRIPTION)
        self.assertFalse(candidate.has_assurance)
        self.assertEqual(candidate.scripts, ())
        self.assertEqual(candidate.resources, ())
        self.assertEqual(
            candidate.exposed_system_capabilities,
            (SYSTEM_CAPABILITY_RESOURCE_READ,),
        )
        self.assertEqual(candidate.snapshot.paths, ("SKILL.md",))
        self.assertEqual(candidate.skill_md, package.root.joinpath("SKILL.md").read_text())
        self.assertNotIn("when", candidate.skill_md)

    def test_skill_md_body_is_preserved_verbatim(self) -> None:
        body = "# Title  \n\n  indented line\n\nTrailing spaces   \n"
        package = _Package(self)
        package.skill_md(body=body)
        raw = package.root.joinpath("SKILL.md").read_text()

        candidate = package.import_package()

        self.assertEqual(candidate.skill_md, raw)
        self.assertTrue(candidate.skill_md.endswith(body))
        self.assertEqual(candidate.snapshot.read_text("SKILL.md"), raw)

    def test_full_package_returns_snapshot_registry_and_capabilities(self) -> None:
        package = _full_package(self)

        candidate = package.import_package()

        self.assertFalse(candidate.has_assurance)
        self.assertEqual(
            candidate.exposed_system_capabilities,
            (SYSTEM_CAPABILITY_RESOURCE_READ, SYSTEM_CAPABILITY_SCRIPT_EXECUTE),
        )
        self.assertEqual(
            [entry.script_id for entry in candidate.scripts],
            ["normalize-qos", "qos-is-valid"],
        )
        entries = {entry.script_id: entry for entry in candidate.scripts}
        self.assertEqual(
            entries["normalize-qos"],
            ScriptEntry(
                script_id="normalize-qos",
                file="scripts/normalize_qos.py",
                entrypoint="run",
                purpose="transform",
                input_schema="schemas/normalize-input.schema.yaml",
                output_schema="schemas/normalize-output.schema.yaml",
            ),
        )
        self.assertEqual(
            entries["qos-is-valid"],
            ScriptEntry(
                script_id="qos-is-valid",
                file="scripts/qos_is_valid.py",
                entrypoint="evaluate",
                purpose="predicate",
                input_schema="schemas/predicate-input.schema.yaml",
                output_schema=None,
            ),
        )
        resource_paths = {resource.path for resource in candidate.resources}
        self.assertEqual(
            resource_paths,
            {
                "schemas/normalize-input.schema.yaml",
                "schemas/normalize-output.schema.yaml",
                "schemas/predicate-input.schema.yaml",
                "scripts/manifest.yaml",
                "scripts/normalize_qos.py",
                "scripts/qos_is_valid.py",
                "scripts/unreferenced_helper.py",
                "references/guide.md",
                "assets/logo.bin",
            },
        )
        self.assertNotIn("SKILL.md", resource_paths)
        self.assertEqual(
            candidate.snapshot.read_text("scripts/manifest.yaml"), VALID_REGISTRY
        )
        self.assertEqual(
            candidate.snapshot.read_bytes("assets/logo.bin"),
            b"\x89PNG\r\n\x1a\n\x00\x01\x02\xff",
        )
        self.assertEqual(
            candidate.snapshot.read_text("scripts/unreferenced_helper.py"),
            UNREFERENCED_SCRIPT,
        )
        # 脚本未被 import/执行：模块级 raise 若被执行会直接使导入失败。
        self.assertNotIn("normalize_qos", sys.modules)
        self.assertNotIn("qos_is_valid", sys.modules)

    def test_optional_front_matter_fields_are_metadata_only(self) -> None:
        package = _Package(self)
        package.skill_md(
            extra=(
                "license: MIT\n"
                "compatibility: Demo compatibility\n"
                "metadata:\n"
                "  owner: team\n"
                "  stage: demo\n"
                "allowed-tools: read write\n"
            )
        )

        candidate = package.import_package()

        self.assertEqual(candidate.license, "MIT")
        self.assertEqual(candidate.compatibility, "Demo compatibility")
        self.assertEqual(candidate.metadata, (("owner", "team"), ("stage", "demo")))
        self.assertEqual(candidate.allowed_tools, ("read", "write"))
        self.assertEqual(
            candidate.exposed_system_capabilities,
            (SYSTEM_CAPABILITY_RESOURCE_READ,),
        )
        self.assertEqual(candidate.scripts, ())

    def test_resource_entries_expose_byte_length_and_media_type(self) -> None:
        package = _full_package(self)

        candidate = package.import_package()
        resources = {resource.path: resource for resource in candidate.resources}

        guide = resources["references/guide.md"]
        self.assertEqual(guide.byte_length, len("# Guide\n\nUse the normalize script.\n"))
        self.assertEqual(guide.media_type, "text/markdown")
        self.assertEqual(
            resources["assets/logo.bin"].media_type, "application/octet-stream"
        )
        self.assertEqual(
            resources["scripts/manifest.yaml"].media_type, "application/yaml"
        )
        self.assertEqual(
            resources["scripts/normalize_qos.py"].media_type, "text/x-python"
        )
        self.assertEqual(
            resources["schemas/normalize-input.schema.yaml"].media_type,
            "application/yaml",
        )

    def test_compatibility_500_boundary_is_accepted(self) -> None:
        package = _Package(self)
        package.skill_md(extra="compatibility: " + "c" * 500 + "\n")

        candidate = package.import_package()

        self.assertEqual(len(candidate.compatibility or ""), 500)

    def test_name_and_description_boundaries_are_accepted(self) -> None:
        long_name = "a" * 64
        package = _Package(self, directory_name=long_name)
        long_description = "d" * 1024
        package.skill_md(description=long_description)

        candidate = package.import_package()

        self.assertEqual(candidate.skill_id, long_name)
        self.assertEqual(len(candidate.description), 1024)

    def test_python_sources_without_registry_are_resource_only(self) -> None:
        package = _Package(self)
        package.skill_md()
        package.write("scripts/helper.py", UNREFERENCED_SCRIPT)

        candidate = package.import_package()

        self.assertEqual(candidate.scripts, ())
        self.assertEqual(
            candidate.exposed_system_capabilities,
            (SYSTEM_CAPABILITY_RESOURCE_READ,),
        )
        self.assertEqual(
            candidate.snapshot.read_text("scripts/helper.py"), UNREFERENCED_SCRIPT
        )

    def test_yaml_12_scalar_semantics_are_used(self) -> None:
        package = _Package(self)
        package.skill_md(
            raw=(
                "---\n"
                f"name: {NAME}\n"
                "description: yes\n"
                "---\n"
                "body\n"
            )
        )

        candidate = package.import_package()

        self.assertEqual(candidate.description, "yes")


class FrontMatterTests(unittest.TestCase):
    """AC-004-01/02：SKILL.md Front Matter 与必需/可选字段。"""

    def test_missing_skill_md(self) -> None:
        package = _Package(self)
        package.assert_rejected(SkillImportErrorCode.SKILL_MD_MISSING)

    def test_skill_md_is_a_directory(self) -> None:
        package = _Package(self)
        package.mkdir("SKILL.md")
        package.assert_rejected(SkillImportErrorCode.SKILL_MD_MISSING)

    def test_missing_front_matter(self) -> None:
        package = _Package(self)
        package.skill_md(raw="# No front matter\n")
        package.assert_rejected(SkillImportErrorCode.FRONT_MATTER_MISSING)

    def test_unterminated_front_matter(self) -> None:
        package = _Package(self)
        package.skill_md(raw="---\nname: demo-skill\ndescription: A demo.\n")
        package.assert_rejected(SkillImportErrorCode.FRONT_MATTER_MISSING)

    def test_front_matter_not_a_mapping(self) -> None:
        package = _Package(self)
        package.skill_md(raw="---\n- name: demo-skill\n---\nbody\n")
        package.assert_rejected(SkillImportErrorCode.FRONT_MATTER_NOT_MAPPING)

    def test_empty_front_matter_is_not_a_mapping(self) -> None:
        package = _Package(self)
        package.skill_md(raw="---\n---\nbody\n")
        package.assert_rejected(SkillImportErrorCode.FRONT_MATTER_NOT_MAPPING)

    def test_front_matter_syntax_error(self) -> None:
        package = _Package(self)
        package.skill_md(raw="---\nname: [unclosed\n---\nbody\n")
        package.assert_rejected(SkillImportErrorCode.FRONT_MATTER_SYNTAX)

    def test_front_matter_duplicate_key(self) -> None:
        package = _Package(self)
        package.skill_md(
            raw=(
                "---\n"
                "name: demo-skill\n"
                "description: First.\n"
                "description: Second.\n"
                "---\n"
                "body\n"
            )
        )
        package.assert_rejected(SkillImportErrorCode.FRONT_MATTER_DUPLICATE_KEY)

    def test_front_matter_non_string_key(self) -> None:
        package = _Package(self)
        package.skill_md(
            raw=(
                "---\n"
                "name: demo-skill\n"
                "description: A demo.\n"
                "1: value\n"
                "---\n"
                "body\n"
            )
        )
        package.assert_rejected(SkillImportErrorCode.FRONT_MATTER_UNKNOWN_FIELD)

    def test_name_is_required_and_must_be_a_string(self) -> None:
        cases = {
            "missing": (
                "---\ndescription: A demo.\n---\nbody\n",
                SkillImportErrorCode.SKILL_NAME_INVALID,
            ),
            "numeric": (
                "---\nname: 42\ndescription: A demo.\n---\nbody\n",
                SkillImportErrorCode.SKILL_NAME_INVALID,
            ),
        }
        for label, (raw, code) in cases.items():
            with self.subTest(label=label):
                package = _Package(self)
                package.skill_md(raw=raw)
                package.assert_rejected(code)

    def test_name_invalid_forms(self) -> None:
        invalid_names = {
            "empty": "",
            "uppercase": "Demo-Skill",
            "underscore": "demo_skill",
            "space": "demo skill",
            "leading-hyphen": "-demo-skill",
            "trailing-hyphen": "demo-skill-",
            "double-hyphen": "demo--skill",
            "too-long": "a" * 65,
            "non-ascii": "démo-skill",
        }
        for label, name in invalid_names.items():
            with self.subTest(label=label):
                package = _Package(self)
                package.skill_md(name=name)
                package.assert_rejected(SkillImportErrorCode.SKILL_NAME_INVALID)

    def test_name_must_equal_package_directory_name(self) -> None:
        package = _Package(self, directory_name="other-skill")
        package.skill_md(name="demo-skill")
        exception = package.assert_rejected(SkillImportErrorCode.SKILL_NAME_INVALID)
        self.assertEqual(exception.details["expected"], "other-skill")
        self.assertEqual(exception.details["actual"], "demo-skill")

    def test_description_invalid_forms(self) -> None:
        cases = {
            "missing": "---\nname: demo-skill\n---\nbody\n",
            "empty": "---\nname: demo-skill\ndescription: \"\"\n---\nbody\n",
            "blank": "---\nname: demo-skill\ndescription: \"   \"\n---\nbody\n",
            "too-long": (
                "---\nname: demo-skill\ndescription: " + "d" * 1025 + "\n---\nbody\n"
            ),
            "numeric": "---\nname: demo-skill\ndescription: 42\n---\nbody\n",
        }
        for label, raw in cases.items():
            with self.subTest(label=label):
                package = _Package(self)
                package.skill_md(raw=raw)
                package.assert_rejected(SkillImportErrorCode.SKILL_DESCRIPTION_INVALID)

    def test_unknown_top_level_field_is_rejected(self) -> None:
        package = _Package(self)
        package.skill_md(extra="surprise: value\n")
        exception = package.assert_rejected(
            SkillImportErrorCode.FRONT_MATTER_UNKNOWN_FIELD
        )
        self.assertEqual(exception.details["field"], "surprise")

    def test_when_in_front_matter_without_assurance_is_rejected(self) -> None:
        package = _Package(self)
        package.skill_md(extra="when: true\n")
        package.assert_rejected(SkillImportErrorCode.FRONT_MATTER_WHEN_UNSUPPORTED)

    def test_when_in_front_matter_with_assurance_is_rejected(self) -> None:
        package = _Package(self)
        package.skill_md(extra="when: true\n")
        package.write("assurance/contract.yaml", "when: true\n")
        package.assert_rejected(SkillImportErrorCode.FRONT_MATTER_WHEN_UNSUPPORTED)

    def test_optional_fields_explicit_null_are_rejected(self) -> None:
        for field in ("license", "compatibility", "metadata", "allowed-tools"):
            with self.subTest(field=field):
                package = _Package(self)
                package.skill_md(extra=f"{field}: null\n")
                exception = package.assert_rejected(
                    SkillImportErrorCode.FRONT_MATTER_FIELD_INVALID
                )
                self.assertEqual(exception.details["field"], field)

    def test_non_json_front_matter_values_are_rejected(self) -> None:
        cases = {
            "binary-license": 'license: !!binary "aGVsbG8="\n',
            "set-metadata": "metadata: !!set\n  ? owner\n  ? stage\n",
            "numeric-metadata-key": "metadata:\n  1: value\n",
            "date-license": "license: 2026-01-01\n",
            "nested-binary": (
                "metadata:\n  owner: !!binary \"aGVsbG8=\"\n"
            ),
            "non-finite-license": "license: .nan\n",
        }
        for label, extra in cases.items():
            with self.subTest(label=label):
                package = _Package(self)
                package.skill_md(extra=extra)
                package.assert_rejected(
                    SkillImportErrorCode.FRONT_MATTER_FIELD_INVALID
                )

    def test_merge_key_in_front_matter_is_rejected(self) -> None:
        package = _Package(self)
        package.skill_md(
            raw=(
                "---\n"
                "name: demo-skill\n"
                "description: A demo.\n"
                "base: &base\n"
                "  owner: team\n"
                "metadata:\n"
                "  <<: *base\n"
                "---\n"
                "body\n"
            )
        )
        package.assert_rejected(SkillImportErrorCode.YAML_MERGE_KEY_UNSUPPORTED)

    def test_optional_field_invalid_types(self) -> None:
        cases = {
            "license": "license: 42\n",
            "compatibility-too-long": "compatibility: " + "c" * 501 + "\n",
            "compatibility-numeric": "compatibility: 42\n",
            "metadata-not-mapping": "metadata: [one, two]\n",
            "metadata-non-string-value": "metadata:\n  owner: 42\n",
            "allowed-tools-numeric": "allowed-tools: 42\n",
        }
        for label, extra in cases.items():
            with self.subTest(label=label):
                package = _Package(self)
                package.skill_md(extra=extra)
                package.assert_rejected(
                    SkillImportErrorCode.FRONT_MATTER_FIELD_INVALID
                )


class AssuranceAndArtifactTests(unittest.TestCase):
    """AC-004-02/06A：作者源、旧 Artifact、Development 与未知 API。"""

    def test_assurance_author_source_is_rejected_without_downgrade(self) -> None:
        package = _Package(self)
        package.skill_md()
        package.write("assurance/contract.yaml", "when: true\n")
        package.assert_rejected(
            SkillImportErrorCode.ASSURANCE_AUTHOR_SOURCE_UNSUPPORTED
        )

    def test_empty_assurance_directory_is_also_an_author_source(self) -> None:
        package = _Package(self)
        package.skill_md()
        package.mkdir("assurance")
        package.assert_rejected(
            SkillImportErrorCode.ASSURANCE_AUTHOR_SOURCE_UNSUPPORTED
        )

    def test_root_contract_yaml_without_assurance_is_unknown(self) -> None:
        package = _Package(self)
        package.skill_md()
        package.write("contract.yaml", "when: true\n")
        package.assert_rejected(SkillImportErrorCode.PACKAGE_ENTRY_UNKNOWN)

    def test_artifact_api_matrix_is_rejected(self) -> None:
        v1alpha5 = "connectionagent.io/compiler-artifact/v1alpha5"
        development = "connectionagent.io/compiler-development-artifact/v1alpha1"
        v1alpha6 = "connectionagent.io/compiler-artifact/v1alpha6"
        cases: dict[str, tuple[object, str]] = {
            "v1alpha5": (
                {
                    "apiVersion": v1alpha5,
                    "languageTarget": v1alpha5,
                    "skillId": NAME,
                },
                SkillImportErrorCode.LEGACY_BUNDLE_UNSUPPORTED,
            ),
            "v1alpha5-language-target-only": (
                {"languageTarget": v1alpha5},
                SkillImportErrorCode.LEGACY_BUNDLE_UNSUPPORTED,
            ),
            "development-v1alpha1": (
                {
                    "apiVersion": development,
                    "languageTarget": "connectionagent.io/v1.6.0",
                    "executionStatus": "NOT_ADMITTED",
                },
                SkillImportErrorCode.ARTIFACT_API_UNSUPPORTED,
            ),
            "v1alpha6-candidate": (
                {"apiVersion": v1alpha6},
                SkillImportErrorCode.ARTIFACT_API_UNSUPPORTED,
            ),
            "unknown-api": (
                {"apiVersion": "connectionagent.io/compiler-artifact/v9"},
                SkillImportErrorCode.ARTIFACT_API_UNSUPPORTED,
            ),
            "api-version-not-string": (
                {"apiVersion": 1},
                SkillImportErrorCode.ARTIFACT_API_UNSUPPORTED,
            ),
            "no-api-legacy-dto": (
                {"buildId": "legacy-build", "procedure": {}},
                SkillImportErrorCode.LEGACY_BUNDLE_UNSUPPORTED,
            ),
            "no-api-plain-json": (
                {"skillId": NAME},
                SkillImportErrorCode.ARTIFACT_API_UNSUPPORTED,
            ),
            "manifest-json-not-object": (
                [1, 2, 3],
                SkillImportErrorCode.ARTIFACT_API_UNSUPPORTED,
            ),
        }
        for label, (payload, code) in cases.items():
            with self.subTest(label=label):
                package = _Package(self)
                package.skill_md()
                package.write("manifest.json", json.dumps(payload))
                package.assert_rejected(code)

    def test_manifest_json_with_invalid_json_is_rejected(self) -> None:
        package = _Package(self)
        package.skill_md()
        package.write("manifest.json", "{not valid json")
        package.assert_rejected(SkillImportErrorCode.ARTIFACT_API_UNSUPPORTED)

    def test_legacy_bundle_and_build_dto_markers_are_rejected(self) -> None:
        for marker in ("procedure.json", "ingress-links.json", "bundle.json", "build.json"):
            with self.subTest(marker=marker):
                package = _Package(self)
                package.skill_md()
                package.write(marker, "{}\n")
                package.assert_rejected(
                    SkillImportErrorCode.LEGACY_BUNDLE_UNSUPPORTED
                )

    def test_artifact_rejection_returns_no_candidate_and_no_capabilities(self) -> None:
        package = _Package(self)
        package.skill_md()
        package.write(
            "manifest.json",
            json.dumps({"apiVersion": "connectionagent.io/compiler-artifact/v1alpha5"}),
        )
        with mock.patch.object(importer_module, "SkillImportCandidate") as candidate:
            with self.assertRaises(SkillImportError) as raised:
                package.import_package()
        self.assertEqual(
            raised.exception.code, SkillImportErrorCode.LEGACY_BUNDLE_UNSUPPORTED
        )
        candidate.assert_not_called()
        self.assertFalse(hasattr(raised.exception, "exposed_system_capabilities"))
        self.assertFalse(hasattr(raised.exception, "has_assurance"))


class PathSafetyTests(unittest.TestCase):
    """AC-004-02：路径穿越、符号链接、未知条目与规范化冲突。"""

    def test_symlinked_file_is_rejected(self) -> None:
        package = _Package(self)
        package.skill_md()
        package.mkdir("references")
        target = package.write_outside("outside.md", "# Outside\n")
        (package.root / "references" / "linked.md").symlink_to(target)
        package.assert_rejected(SkillImportErrorCode.PACKAGE_PATH_INVALID)

    def test_symlinked_directory_is_rejected(self) -> None:
        package = _Package(self)
        package.skill_md()
        package.mkdir("references")
        outside_dir = package.base / "outside-dir"
        outside_dir.mkdir()
        (outside_dir / "secret.md").write_text("secret", encoding="utf-8")
        (package.root / "references" / "linked-dir").symlink_to(
            outside_dir, target_is_directory=True
        )
        package.assert_rejected(SkillImportErrorCode.PACKAGE_PATH_INVALID)

    def test_symlinked_skill_md_is_rejected(self) -> None:
        package = _Package(self)
        target = package.write_outside("outside-skill.md", "# Outside\n")
        (package.root / "SKILL.md").symlink_to(target)
        package.assert_rejected(SkillImportErrorCode.PACKAGE_PATH_INVALID)

    def test_backslash_in_entry_name_is_rejected(self) -> None:
        # Windows 文件系统把 "\\" 当路径分隔符，无法物化含反斜杠的文件名；
        # 因此直接在 PackageSnapshot 公共 API 上验证同一路径规则。
        with self.assertRaises(SkillImportError) as raised:
            PackageSnapshot(
                {"references/back\\slash.md": b"text\n"}
            )
        self.assertEqual(
            raised.exception.code, SkillImportErrorCode.PACKAGE_PATH_INVALID
        )

    def test_casefold_conflict_in_snapshot_is_rejected(self) -> None:
        # 大小写不敏感宿主文件系统无法同时物化仅大小写不同的条目；快照构造器
        # 与 Importer 共用同一 casefold 规则，因此直接验证公开快照 API。
        with self.assertRaises(SkillImportError) as raised:
            PackageSnapshot(
                {
                    "references/Guide.md": b"a",
                    "references/guide.md": b"b",
                }
            )
        self.assertEqual(
            raised.exception.code, SkillImportErrorCode.PACKAGE_PATH_INVALID
        )

    def test_unknown_top_level_file_is_rejected(self) -> None:
        package = _Package(self)
        package.skill_md()
        package.write("README.md", "# Not a skill file\n")
        exception = package.assert_rejected(SkillImportErrorCode.PACKAGE_ENTRY_UNKNOWN)
        self.assertEqual(exception.details["path"], "README.md")

    def test_unknown_top_level_directory_is_rejected(self) -> None:
        package = _Package(self)
        package.skill_md()
        package.write("docs/notes.md", "# Notes\n")
        package.assert_rejected(SkillImportErrorCode.PACKAGE_ENTRY_UNKNOWN)

    def test_allowed_root_directory_replaced_by_file_is_rejected(self) -> None:
        package = _Package(self)
        package.skill_md()
        package.write("references", "not a directory\n")
        package.assert_rejected(SkillImportErrorCode.PACKAGE_ENTRY_UNKNOWN)

    def test_absolute_and_traversal_registry_paths_are_rejected(self) -> None:
        values = {
            "absolute": "/tmp/evil.py",
            "parent": "../evil.py",
            "normalized-parent": "scripts/../evil.py",
            "backslash": "scripts\\evil.py",
        }
        for label, value in values.items():
            with self.subTest(label=label):
                package = _registry_package(
                    self,
                    _registry(_transform_entry(file=value)),
                )
                package.assert_rejected(
                    SkillImportErrorCode.SCRIPT_REGISTRY_INVALID
                )

    def test_absolute_and_traversal_schema_paths_are_rejected(self) -> None:
        values = {
            "absolute": "/tmp/input.schema.yaml",
            "parent": "../schemas/normalize-input.schema.yaml",
            "dot-prefix": "./schemas/normalize-input.schema.yaml",
        }
        for label, value in values.items():
            with self.subTest(label=label):
                package = _registry_package(
                    self,
                    _registry(_transform_entry(input_schema=value)),
                )
                package.assert_rejected(
                    SkillImportErrorCode.SCRIPT_CONTRACT_INVALID
                )

    def test_missing_and_non_directory_roots_are_rejected(self) -> None:
        package = _Package(self)
        missing = package.base / "missing"
        file_root = package.write_outside("root-file", "not a directory\n")
        for label, root in {"missing": missing, "file": file_root}.items():
            with self.subTest(label=label):
                with self.assertRaises(SkillImportError) as raised:
                    SkillImporter.import_package(root)
                self.assertEqual(
                    raised.exception.code,
                    SkillImportErrorCode.PACKAGE_UNREADABLE,
                )

    def test_nul_and_illegal_root_types_are_rejected(self) -> None:
        roots: dict[str, object] = {
            "nul": "\x00",
            "nul-bytes": b"\x00",
            "none": None,
            "integer": 123,
            "object": object(),
        }
        for label, root in roots.items():
            with self.subTest(label=label):
                with self.assertRaises(SkillImportError) as raised:
                    SkillImporter.import_package(root)  # type: ignore[arg-type]
                self.assertEqual(
                    raised.exception.code,
                    SkillImportErrorCode.PACKAGE_UNREADABLE,
                )


class SchemaTests(unittest.TestCase):
    """AC-004-01/02：schemas/ 的 YAML 1.2、Draft 2020-12 与离线 $ref。"""

    def test_schema_document_must_be_a_mapping(self) -> None:
        package = _schema_package(
            self, {"schemas/bad.schema.yaml": "- one\n- two\n"}
        )
        package.assert_rejected(SkillImportErrorCode.SCHEMA_FILE_INVALID)

    def test_schema_must_pass_draft_202012_check(self) -> None:
        package = _schema_package(
            self, {"schemas/bad.schema.yaml": "type: 42\n"}
        )
        package.assert_rejected(SkillImportErrorCode.SCHEMA_FILE_INVALID)

    def test_external_ref_is_rejected(self) -> None:
        package = _schema_package(
            self,
            {
                "schemas/external.schema.yaml": (
                    "$ref: https://example.com/schema.json\n"
                )
            },
        )
        package.assert_rejected(SkillImportErrorCode.SCHEMA_REF_UNSUPPORTED)

    def test_unresolved_local_ref_is_rejected(self) -> None:
        package = _schema_package(
            self,
            {
                "schemas/broken.schema.yaml": (
                    "$defs: {}\n$ref: '#/$defs/missing'\n"
                )
            },
        )
        package.assert_rejected(SkillImportErrorCode.SCHEMA_REF_UNSUPPORTED)

    def test_schema_extension_must_be_schema_yaml(self) -> None:
        package = _schema_package(
            self, {"schemas/plain.yaml": "type: object\n"}
        )
        package.assert_rejected(SkillImportErrorCode.SCHEMA_FILE_INVALID)

    def test_schema_yaml_syntax_error(self) -> None:
        package = _schema_package(
            self, {"schemas/broken.schema.yaml": "type: [unclosed\n"}
        )
        package.assert_rejected(SkillImportErrorCode.SCHEMA_FILE_INVALID)

    def test_schema_duplicate_keys_are_rejected(self) -> None:
        package = _schema_package(
            self,
            {
                "schemas/duplicate.schema.yaml": (
                    "type: object\nproperties:\n  text:\n    type: string\n"
                    "properties:\n  other:\n    type: string\n"
                )
            },
        )
        package.assert_rejected(SkillImportErrorCode.SCHEMA_FILE_INVALID)

    def test_cyclic_alias_is_rejected(self) -> None:
        schema = """\
$defs:
  node: &node
    type: object
    properties:
      child: *node
type: object
properties:
  root: *node
"""
        package = _schema_package(self, {"schemas/cyclic.schema.yaml": schema})
        with mock.patch.object(importer_module, "SkillImportCandidate") as candidate:
            exception = package.assert_rejected(
                SkillImportErrorCode.SCHEMA_FILE_INVALID
            )
        candidate.assert_not_called()
        self.assertEqual(exception.details["location"], "schemas/cyclic.schema.yaml")

    def test_alias_dag_expansion_budget_is_enforced(self) -> None:
        for depth in (14, 20):
            with self.subTest(depth=depth):
                schema = _alias_dag_schema(depth)
                self.assertLess(len(schema.encode("utf-8")), 2048)
                package = _schema_package(
                    self, {"schemas/dag.schema.yaml": schema}
                )
                with mock.patch.object(
                    importer_module.Draft202012Validator, "check_schema"
                ) as check_schema, mock.patch.object(
                    importer_module, "check_offline_schema_refs"
                ) as offline_refs:
                    started = time.perf_counter()
                    exception = package.assert_rejected(
                        SkillImportErrorCode.SCHEMA_FILE_INVALID
                    )
                    elapsed = time.perf_counter() - started
                check_schema.assert_not_called()
                offline_refs.assert_not_called()
                self.assertEqual(
                    exception.details["reason"], "expansion amplification"
                )
                self.assertEqual(
                    exception.details["maxExpandedNodes"],
                    MAX_SCHEMA_EXPANSION_NODES,
                )
                self.assertEqual(
                    exception.details["amplificationFactor"],
                    MAX_SCHEMA_AMPLIFICATION_FACTOR,
                )
                self.assertGreater(
                    exception.details["expandedNodes"],
                    exception.details["distinctNodes"],
                )
                self.assertLess(elapsed, 1.0)

    def test_large_flat_schemas_are_accepted(self) -> None:
        cases = {
            "properties-2047": {
                "type": "object",
                "properties": {
                    f"p{index}": {"type": "string"} for index in range(2047)
                },
            },
            "enum-4094": {
                "type": "string",
                "enum": [f"v{index}" for index in range(4094)],
            },
            "oneOf-2000": {
                "oneOf": [{"type": "string"}] * 2000,
            },
            "properties-5000": {
                "type": "object",
                "properties": {
                    f"p{index}": {"type": "string"} for index in range(5000)
                },
            },
        }
        for label, document in cases.items():
            with self.subTest(label=label):
                schema = json.dumps(document, separators=(",", ":")) + "\n"
                self.assertLess(len(schema.encode("utf-8")), MAX_TEXT_BYTES)
                package = _schema_package(
                    self, {"schemas/large.schema.yaml": schema}
                )
                candidate = package.import_package()
                self.assertEqual(
                    candidate.snapshot.read_text("schemas/large.schema.yaml"),
                    schema,
                )

    def test_schema_distinct_node_budget_is_enforced(self) -> None:
        document = {
            "type": "object",
            "properties": {
                f"p{index}": {"type": "string"} for index in range(50001)
            },
        }
        with self.assertRaises(SkillImportError) as raised:
            importer_module._check_schema_graph(document)
        self.assertEqual(
            raised.exception.code, SkillImportErrorCode.SCHEMA_FILE_INVALID
        )
        self.assertEqual(raised.exception.details["reason"], "schema too large")
        self.assertEqual(
            raised.exception.details["maxDistinctNodes"],
            MAX_SCHEMA_DISTINCT_NODES,
        )
        self.assertGreater(
            raised.exception.details["distinctNodes"], MAX_SCHEMA_DISTINCT_NODES
        )

    def test_shared_defs_ref_schema_is_accepted(self) -> None:
        schema = """\
$defs:
  payload:
    type: object
    properties:
      text:
        type: string
type: object
properties:
  first:
    $ref: '#/$defs/payload'
  second:
    $ref: '#/$defs/payload'
"""
        package = _schema_package(self, {"schemas/shared.schema.yaml": schema})

        candidate = package.import_package()

        self.assertEqual(
            candidate.snapshot.read_text("schemas/shared.schema.yaml"), schema
        )

    def test_deep_nested_schemas_are_rejected(self) -> None:
        for depth in (200, 500, 900):
            with self.subTest(depth=depth):
                schema = _nested_flow_schema(depth)
                self.assertLess(len(schema.encode("utf-8")), MAX_TEXT_BYTES)
                package = _schema_package(
                    self, {"schemas/deep.schema.yaml": schema}
                )
                with mock.patch.object(
                    importer_module, "SkillImportCandidate"
                ) as candidate:
                    package.assert_rejected(
                        SkillImportErrorCode.SCHEMA_FILE_INVALID
                    )
                candidate.assert_not_called()

    def test_non_json_yaml_values_are_rejected(self) -> None:
        cases = {
            "binary": 'default: !!binary "aGVsbG8="\n',
            "set": "default: !!set\n  ? a\n  ? b\n",
            "numeric-key": "1: value\ntype: object\n",
            "date": "default: 2026-01-01\n",
            "nan": "default: .nan\n",
            "infinity": "default: .inf\n",
            "negative-infinity": "default: -.inf\n",
        }
        for label, schema in cases.items():
            with self.subTest(label=label):
                package = _schema_package(
                    self, {"schemas/non-json.schema.yaml": schema}
                )
                package.assert_rejected(SkillImportErrorCode.SCHEMA_FILE_INVALID)

    def test_merge_key_in_schema_is_rejected(self) -> None:
        schema = """\
definitions: &definitions
  type: object
type: object
properties:
  payload:
    <<: *definitions
"""
        package = _schema_package(self, {"schemas/merge.schema.yaml": schema})
        package.assert_rejected(SkillImportErrorCode.YAML_MERGE_KEY_UNSUPPORTED)

    def test_flow_merge_key_is_rejected(self) -> None:
        schema = """\
type: object
properties:
  child: {<<: {type: object}, type: object}
"""
        package = _schema_package(self, {"schemas/merge-flow.schema.yaml": schema})
        package.assert_rejected(SkillImportErrorCode.YAML_MERGE_KEY_UNSUPPORTED)

    def test_anchored_merge_key_is_rejected(self) -> None:
        schema = """\
base: &base
  type: object
type: object
properties:
  child:
    &anchor <<: *base
    type: object
"""
        package = _schema_package(self, {"schemas/merge-anchor.schema.yaml": schema})
        package.assert_rejected(SkillImportErrorCode.YAML_MERGE_KEY_UNSUPPORTED)

    def test_explicit_merge_tag_is_rejected(self) -> None:
        schema = """\
base: &base
  type: object
type: object
properties:
  child:
    !!merge '<<': *base
    type: object
"""
        package = _schema_package(
            self, {"schemas/merge-explicit.schema.yaml": schema}
        )
        package.assert_rejected(SkillImportErrorCode.YAML_MERGE_KEY_UNSUPPORTED)

    def test_quoted_merge_text_key_is_accepted(self) -> None:
        schema = """\
type: object
properties:
  "<<":
    type: string
"""
        package = _schema_package(
            self, {"schemas/quoted-merge.schema.yaml": schema}
        )

        candidate = package.import_package()

        self.assertEqual(
            candidate.snapshot.read_text("schemas/quoted-merge.schema.yaml"), schema
        )

    def test_literal_block_merge_text_is_accepted(self) -> None:
        schemas = {
            "literal": (
                "type: object\n"
                "description: |\n"
                "  <<: this is literal text, not a merge key\n"
                "properties:\n"
                "  value:\n"
                "    type: string\n"
            ),
            "folded": (
                "type: object\n"
                "description: >\n"
                "  <<: this is folded text, not a merge key\n"
                "properties:\n"
                "  value:\n"
                "    type: string\n"
            ),
        }
        for label, schema in schemas.items():
            with self.subTest(label=label):
                package = _schema_package(
                    self, {"schemas/literal.schema.yaml": schema}
                )
                candidate = package.import_package()
                self.assertEqual(candidate.scripts, ())

    def test_local_ref_closure_is_accepted(self) -> None:
        schema = """\
$defs:
  payload:
    type: object
    properties:
      text:
        type: string
type: object
properties:
  payload:
    $ref: '#/$defs/payload'
"""
        package = _schema_package(self, {"schemas/local.schema.yaml": schema})

        candidate = package.import_package()

        self.assertEqual(
            candidate.snapshot.read_text("schemas/local.schema.yaml"), schema
        )
        self.assertEqual(candidate.scripts, ())


class ScriptRegistryTests(unittest.TestCase):
    """AC-004-01/02：scripts/manifest.yaml、entrypoint 与 I/O 契约。"""

    def test_registry_top_level_field_must_be_scripts(self) -> None:
        package = _registry_package(
            self,
            _registry(_transform_entry()) + "version: 1\n",
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_REGISTRY_INVALID)

    def test_registry_scripts_must_be_non_empty_mapping(self) -> None:
        for label, text in {
            "empty-mapping": "scripts: {}\n",
            "list": "scripts:\n  - normalize\n",
            "empty-document": "",
        }.items():
            with self.subTest(label=label):
                package = _registry_package(self, text)
                package.assert_rejected(
                    SkillImportErrorCode.SCRIPT_REGISTRY_INVALID
                )

    def test_registry_entry_must_be_a_mapping(self) -> None:
        package = _registry_package(
            self,
            "scripts:\n  normalize-qos:\n    - file\n",
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_REGISTRY_INVALID)

    def test_duplicate_script_id_is_rejected(self) -> None:
        text = _registry(
            _transform_entry(),
            _transform_entry(script_id="normalize-qos"),
        )
        package = _registry_package(self, text)
        package.assert_rejected(SkillImportErrorCode.SCRIPT_REGISTRY_INVALID)

    def test_missing_registry_field_is_rejected(self) -> None:
        text = _registry(
            _predicate_entry().replace("    entrypoint: evaluate\n", "")
        )
        package = _registry_package(self, text)
        package.assert_rejected(SkillImportErrorCode.SCRIPT_REGISTRY_INVALID)

    def test_unknown_registry_field_is_rejected(self) -> None:
        package = _registry_package(
            self,
            _registry(_transform_entry(extra="    llmInvocable: true\n")),
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_REGISTRY_INVALID)

    def test_registry_file_must_be_under_scripts(self) -> None:
        package = _registry_package(
            self,
            _registry(
                _transform_entry(file="schemas/normalize-input.schema.yaml")
            ),
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_REGISTRY_INVALID)

    def test_registry_file_must_exist(self) -> None:
        package = _registry_package(
            self, _registry(_transform_entry(file="scripts/missing.py"))
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_REGISTRY_INVALID)

    def test_registry_file_must_be_python(self) -> None:
        package = _registry_package(
            self,
            _registry(_transform_entry(file="scripts/unreferenced_helper.txt")),
            extra_files={"scripts/unreferenced_helper.txt": "def run(x):\n    pass\n"},
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_REGISTRY_INVALID)

    def test_entrypoint_must_exist_at_top_level(self) -> None:
        package = _registry_package(
            self, _registry(_predicate_entry(entrypoint="missing"))
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_REGISTRY_INVALID)

    def test_nested_entrypoint_is_rejected(self) -> None:
        nested = """\
def outer():
    def inner():
        return None
    return inner
"""
        package = _registry_package(
            self,
            _registry(_predicate_entry(entrypoint="inner")),
            extra_files={"scripts/qos_is_valid.py": nested},
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_REGISTRY_INVALID)

    def test_async_entrypoint_is_rejected(self) -> None:
        async_source = """\
async def evaluate(payload):
    return payload
"""
        package = _registry_package(
            self,
            _registry(_predicate_entry()),
            extra_files={"scripts/qos_is_valid.py": async_source},
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_REGISTRY_INVALID)

    def test_script_source_syntax_error_is_rejected(self) -> None:
        package = _registry_package(
            self,
            _registry(_transform_entry()),
            extra_files={"scripts/normalize_qos.py": "def run(:\n"},
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_REGISTRY_INVALID)

    def test_purpose_must_be_transform_or_predicate(self) -> None:
        text = _registry(
            _transform_entry().replace("purpose: transform", "purpose: operation")
        )
        package = _registry_package(self, text)
        package.assert_rejected(SkillImportErrorCode.SCRIPT_REGISTRY_INVALID)

    def test_transform_requires_output_schema(self) -> None:
        package = _registry_package(
            self, _registry(_transform_entry(output_schema=None))
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_REGISTRY_INVALID)

    def test_predicate_must_not_declare_output_schema(self) -> None:
        package = _registry_package(
            self,
            _registry(
                _predicate_entry(
                    extra="    outputSchema: schemas/normalize-output.schema.yaml\n"
                )
            ),
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_CONTRACT_INVALID)

    def test_missing_input_schema_is_rejected(self) -> None:
        package = _registry_package(
            self,
            _registry(
                _transform_entry(input_schema="schemas/missing.schema.yaml")
            ),
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_CONTRACT_INVALID)

    def test_output_schema_must_be_a_validated_package_schema(self) -> None:
        package = _registry_package(
            self,
            _registry(
                _transform_entry(output_schema="references/not-a-schema.yaml")
            ),
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_CONTRACT_INVALID)

    def test_predicate_input_schema_must_cover_evidence(self) -> None:
        no_evidence = """\
type: object
properties:
  text:
    type: string
required:
  - text
additionalProperties: false
"""
        package = _registry_package(
            self,
            _registry(
                _predicate_entry(input_schema="schemas/no-evidence.schema.yaml")
            ),
            extra_files={"schemas/no-evidence.schema.yaml": no_evidence},
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_CONTRACT_INVALID)

    def test_predicate_evidence_must_allow_object(self) -> None:
        evidence_not_object = """\
type: object
properties:
  text:
    type: string
  evidence:
    type: string
required:
  - text
  - evidence
"""
        package = _registry_package(
            self,
            _registry(
                _predicate_entry(
                    input_schema="schemas/evidence-string.schema.yaml"
                )
            ),
            extra_files={"schemas/evidence-string.schema.yaml": evidence_not_object},
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_CONTRACT_INVALID)

    def test_predicate_input_schema_root_must_be_object(self) -> None:
        root_string = """\
type: string
properties:
  evidence:
    type: object
"""
        package = _registry_package(
            self,
            _registry(
                _predicate_entry(
                    input_schema="schemas/root-string.schema.yaml"
                )
            ),
            extra_files={"schemas/root-string.schema.yaml": root_string},
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_CONTRACT_INVALID)

    def test_duplicate_top_level_entrypoint_is_rejected(self) -> None:
        duplicated = """\
def run(payload):
    return payload

def run(payload):
    return payload
"""
        package = _registry_package(
            self,
            _registry(_transform_entry()),
            extra_files={"scripts/normalize_qos.py": duplicated},
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_CONTRACT_INVALID)

    def test_entrypoint_must_be_uniquely_bound_to_sync_function(self) -> None:
        cases: dict[str, tuple[str, str]] = {
            "async-function": (
                "async def run(payload):\n"
                "    return payload\n",
                SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
            ),
            "def-and-async": (
                "def run(payload):\n"
                "    return payload\n\n"
                "async def run(payload):\n"
                "    return payload\n",
                SkillImportErrorCode.SCRIPT_CONTRACT_INVALID,
            ),
            "assign-only": (
                "run = lambda payload: payload\n",
                SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
            ),
            "def-and-assign": (
                "def run(payload):\n"
                "    return payload\n\n"
                "run = 1\n",
                SkillImportErrorCode.SCRIPT_CONTRACT_INVALID,
            ),
            "def-and-delete": (
                "def run(payload):\n"
                "    return payload\n\n"
                "del run\n",
                SkillImportErrorCode.SCRIPT_CONTRACT_INVALID,
            ),
            "delete-only": (
                "del run\n",
                SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
            ),
            "annotated-assign-only": (
                "run: object = None\n",
                SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
            ),
            "class-only": (
                "class run:\n    pass\n",
                SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
            ),
            "import-from-only": (
                "from helper import run\n",
                SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
            ),
            "import-only": (
                "import run\n",
                SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
            ),
            "for-target-only": (
                "for run in []:\n    pass\n",
                SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
            ),
            "with-target-only": (
                "from contextlib import nullcontext\n"
                "with nullcontext() as run:\n"
                "    pass\n",
                SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
            ),
            "decorator-named-expression-rebinds": (
                "def run(payload):\n"
                "    return payload\n\n"
                "@(run := lambda function: function)\n"
                "def other(payload):\n"
                "    return payload\n",
                SkillImportErrorCode.SCRIPT_CONTRACT_INVALID,
            ),
            "default-named-expression-rebinds": (
                "def run(payload):\n"
                "    return payload\n\n"
                "def other(value=(run := None)):\n"
                "    return value\n",
                SkillImportErrorCode.SCRIPT_CONTRACT_INVALID,
            ),
        }
        for label, (source, expected) in cases.items():
            with self.subTest(label=label):
                package = _registry_package(
                    self,
                    _registry(_transform_entry()),
                    extra_files={"scripts/normalize_qos.py": source},
                )
                package.assert_rejected(expected)

    def test_conditional_entrypoint_is_rejected(self) -> None:
        sources = {
            "if-false": (
                "if False:\n"
                "    def run(payload):\n"
                "        return payload\n"
            ),
            "if-type-checking": (
                "from typing import TYPE_CHECKING\n"
                "if TYPE_CHECKING:\n"
                "    def run(payload):\n"
                "        return payload\n"
            ),
            "if-true": (
                "if True:\n"
                "    def run(payload):\n"
                "        return payload\n"
            ),
            "try-body": (
                "try:\n"
                "    def run(payload):\n"
                "        return payload\n"
                "except Exception:\n"
                "    pass\n"
            ),
            "for-body": (
                "for _ in ():\n"
                "    def run(payload):\n"
                "        return payload\n"
            ),
            "with-body": (
                "from contextlib import nullcontext\n"
                "with nullcontext():\n"
                "    def run(payload):\n"
                "        return payload\n"
            ),
            "unconditional-plus-conditional": (
                "def run(payload):\n"
                "    return payload\n\n"
                "if False:\n"
                "    def run(payload):\n"
                "        return payload\n"
            ),
        }
        for label, source in sources.items():
            with self.subTest(label=label):
                package = _registry_package(
                    self,
                    _registry(_transform_entry()),
                    extra_files={"scripts/normalize_qos.py": source},
                )
                with mock.patch.object(
                    importer_module, "SkillImportCandidate"
                ) as candidate:
                    package.assert_rejected(
                        SkillImportErrorCode.SCRIPT_CONTRACT_INVALID
                    )
                candidate.assert_not_called()

    def test_deep_expression_scan_does_not_escape_recursion(self) -> None:
        deep_binop = "1" + " + 1" * 500
        deep_attribute = "payload" + ".a" * 500
        deep_if_expression = "0"
        for _ in range(500):
            deep_if_expression = f"1 if True else ({deep_if_expression})"
        cases = {
            "binop-chain": f"value = {deep_binop}\n",
            "attribute-chain": f"value = {deep_attribute}\n",
            "decorator-argument": (
                f"@wrap({deep_binop})\n"
                "def other(payload):\n"
                "    return payload\n"
            ),
            "default-argument": (
                f"def other(value={deep_binop}):\n"
                "    return value\n"
            ),
            "deep-if-expression": f"value = {deep_if_expression}\n",
        }
        for label, source in cases.items():
            with self.subTest(label=label):
                package = _registry_package(
                    self,
                    _registry(_transform_entry()),
                    extra_files={"scripts/normalize_qos.py": source},
                )
                with mock.patch.object(
                    importer_module, "SkillImportCandidate"
                ) as candidate:
                    package.assert_rejected(
                        SkillImportErrorCode.SCRIPT_REGISTRY_INVALID
                    )
                candidate.assert_not_called()

    def test_deep_expression_with_valid_entrypoint_is_accepted(self) -> None:
        deep_binop = "1" + " + 1" * 500
        source = (
            "def run(payload):\n"
            "    return payload\n\n"
            f"value = {deep_binop}\n"
        )
        package = _registry_package(
            self,
            _registry(_transform_entry()),
            extra_files={"scripts/normalize_qos.py": source},
        )

        candidate = package.import_package()

        self.assertEqual(
            [entry.script_id for entry in candidate.scripts], ["normalize-qos"]
        )

    def test_empty_or_blank_script_id_is_rejected(self) -> None:
        for label, script_id in {
            "empty": '""',
            "blank": '"   "',
        }.items():
            with self.subTest(label=label):
                package = _registry_package(
                    self, _registry(_transform_entry(script_id=script_id))
                )
                package.assert_rejected(
                    SkillImportErrorCode.SCRIPT_REGISTRY_INVALID
                )

    def test_manifest_rejects_non_json_yaml_values(self) -> None:
        cases = {
            "set-scripts": "scripts: !!set\n  ? normalize\n",
            "numeric-script-id": (
                "scripts:\n"
                "  1:\n"
                "    file: scripts/normalize_qos.py\n"
                "    entrypoint: run\n"
                "    purpose: transform\n"
                "    inputSchema: schemas/normalize-input.schema.yaml\n"
                "    outputSchema: schemas/normalize-output.schema.yaml\n"
            ),
            "null-script-id": (
                "scripts:\n"
                "  null:\n"
                "    file: scripts/normalize_qos.py\n"
                "    entrypoint: run\n"
                "    purpose: transform\n"
                "    inputSchema: schemas/normalize-input.schema.yaml\n"
                "    outputSchema: schemas/normalize-output.schema.yaml\n"
            ),
            "non-finite-schema-path": (
                "scripts:\n"
                "  normalize-qos:\n"
                "    file: scripts/normalize_qos.py\n"
                "    entrypoint: run\n"
                "    purpose: transform\n"
                "    inputSchema: schemas/normalize-input.schema.yaml\n"
                "    outputSchema: .inf\n"
            ),
        }
        for label, registry_text in cases.items():
            with self.subTest(label=label):
                package = _registry_package(self, registry_text)
                package.assert_rejected(
                    SkillImportErrorCode.SCRIPT_REGISTRY_INVALID
                )

    def test_merge_key_in_manifest_is_rejected(self) -> None:
        registry_text = """\
defaults: &defaults
  purpose: transform
scripts:
  normalize-qos:
    <<: *defaults
    file: scripts/normalize_qos.py
    entrypoint: run
    inputSchema: schemas/normalize-input.schema.yaml
    outputSchema: schemas/normalize-output.schema.yaml
"""
        package = _registry_package(self, registry_text)
        package.assert_rejected(SkillImportErrorCode.YAML_MERGE_KEY_UNSUPPORTED)

    def test_predicate_evidence_ref_is_supported(self) -> None:
        schema = """\
$defs:
  evidence:
    type: object
    properties:
      text:
        type: object
        properties:
          refs:
            type: array
            items:
              type: string
type: object
properties:
  text:
    type: string
  evidence:
    $ref: '#/$defs/evidence'
required:
  - text
  - evidence
"""
        package = _registry_package(
            self,
            _registry(
                _predicate_entry(input_schema="schemas/evidence-ref.schema.yaml")
            ),
            extra_files={"schemas/evidence-ref.schema.yaml": schema},
        )

        candidate = package.import_package()

        self.assertEqual(
            [entry.script_id for entry in candidate.scripts], ["qos-is-valid"]
        )

    def test_predicate_evidence_anchor_ref_is_supported(self) -> None:
        schema = """\
$defs:
  evidence:
    $anchor: evidence
    type: object
    properties:
      text:
        type: object
        properties:
          refs:
            type: array
            items:
              type: string
type: object
properties:
  text:
    type: string
  evidence:
    $ref: '#evidence'
"""
        package = _registry_package(
            self,
            _registry(
                _predicate_entry(input_schema="schemas/evidence-anchor.schema.yaml")
            ),
            extra_files={"schemas/evidence-anchor.schema.yaml": schema},
        )

        candidate = package.import_package()

        self.assertEqual(
            [entry.script_id for entry in candidate.scripts], ["qos-is-valid"]
        )

    def test_predicate_evidence_ref_to_non_object_is_rejected(self) -> None:
        schema = """\
$defs:
  evidence:
    type: string
type: object
properties:
  text:
    type: string
  evidence:
    $ref: '#/$defs/evidence'
"""
        package = _registry_package(
            self,
            _registry(
                _predicate_entry(input_schema="schemas/evidence-ref.schema.yaml")
            ),
            extra_files={"schemas/evidence-ref.schema.yaml": schema},
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_CONTRACT_INVALID)

    def test_predicate_empty_evidence_schema_is_rejected(self) -> None:
        schema = """\
type: object
properties:
  text:
    type: string
  evidence: {}
"""
        package = _registry_package(
            self,
            _registry(
                _predicate_entry(input_schema="schemas/evidence-empty.schema.yaml")
            ),
            extra_files={"schemas/evidence-empty.schema.yaml": schema},
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_CONTRACT_INVALID)

    def test_predicate_requires_business_parameter_besides_evidence(self) -> None:
        schema = """\
type: object
properties:
  evidence:
    type: object
    additionalProperties:
      type: object
      properties:
        refs:
          type: array
          items:
            type: string
"""
        package = _registry_package(
            self,
            _registry(
                _predicate_entry(
                    input_schema="schemas/evidence-only.schema.yaml"
                )
            ),
            extra_files={"schemas/evidence-only.schema.yaml": schema},
        )
        package.assert_rejected(SkillImportErrorCode.SCRIPT_CONTRACT_INVALID)

    def test_predicate_evidence_additional_properties_shape_is_supported(self) -> None:
        schema = """\
type: object
properties:
  text:
    type: string
  evidence:
    type: object
    additionalProperties:
      type: object
      properties:
        refs:
          type: array
          items:
            type: string
"""
        package = _registry_package(
            self,
            _registry(
                _predicate_entry(
                    input_schema="schemas/evidence-additional.schema.yaml"
                )
            ),
            extra_files={"schemas/evidence-additional.schema.yaml": schema},
        )

        candidate = package.import_package()

        self.assertEqual(
            [entry.script_id for entry in candidate.scripts], ["qos-is-valid"]
        )

    def test_shared_script_file_is_allowed_for_two_entries(self) -> None:
        shared = """\
def run(payload):
    return payload

def evaluate(payload):
    return payload
"""
        text = _registry(
            _transform_entry(file="scripts/shared.py"),
            _predicate_entry(
                script_id="shared-predicate",
                file="scripts/shared.py",
                entrypoint="evaluate",
            ),
        )
        package = _registry_package(
            self,
            text,
            extra_files={
                "scripts/shared.py": shared,
                "schemas/predicate-input.schema.yaml": PREDICATE_INPUT_SCHEMA,
            },
        )

        candidate = package.import_package()

        self.assertEqual(
            [(entry.script_id, entry.entrypoint) for entry in candidate.scripts],
            [("normalize-qos", "run"), ("shared-predicate", "evaluate")],
        )


class SnapshotReadTests(unittest.TestCase):
    """F05 §2.1 文本资源读取：路径、UTF-8 与 1 MiB 上限。"""

    def test_utf8_text_roundtrip(self) -> None:
        text = "第一行\n第二行 – ünïcode\n"
        snapshot = PackageSnapshot({"references/notes.md": text.encode("utf-8")})

        self.assertEqual(snapshot.read_text("references/notes.md"), text)
        self.assertEqual(snapshot.paths, ("references/notes.md",))
        self.assertIn("references/notes.md", snapshot)

    def test_exact_limit_is_accepted(self) -> None:
        snapshot = PackageSnapshot({"references/limit.txt": b"x" * MAX_TEXT_BYTES})

        self.assertEqual(
            len(snapshot.read_text("references/limit.txt")), MAX_TEXT_BYTES
        )

    def test_over_limit_is_rejected_without_truncation(self) -> None:
        package = _Package(self)
        package.skill_md()
        package.write("references/large.txt", "a" * (MAX_TEXT_BYTES + 1))

        candidate = package.import_package()

        with self.assertRaises(SkillImportError) as raised:
            candidate.snapshot.read_text("references/large.txt")
        self.assertEqual(
            raised.exception.code, SkillImportErrorCode.RESOURCE_TOO_LARGE
        )
        self.assertEqual(raised.exception.details["byteLength"], MAX_TEXT_BYTES + 1)
        self.assertEqual(
            len(candidate.snapshot.read_bytes("references/large.txt")),
            MAX_TEXT_BYTES + 1,
        )

    def test_invalid_utf8_is_rejected(self) -> None:
        snapshot = PackageSnapshot({"assets/logo.bin": b"\xff\xfe\x00\x01"})

        with self.assertRaises(SkillImportError) as raised:
            snapshot.read_text("assets/logo.bin")
        self.assertEqual(
            raised.exception.code,
            SkillImportErrorCode.RESOURCE_MEDIA_TYPE_UNSUPPORTED,
        )

    def test_invalid_paths_are_rejected(self) -> None:
        snapshot = PackageSnapshot({"references/notes.md": b"hello"})
        invalid_paths = {
            "absolute": "/etc/passwd",
            "parent": "references/../SKILL.md",
            "backslash": "references\\notes.md",
            "empty": "",
            "dot": ".",
            "empty-segment": "references//notes.md",
            "dot-prefix": "./references/notes.md",
        }
        for label, path in invalid_paths.items():
            with self.subTest(label=label):
                with self.assertRaises(SkillImportError) as raised:
                    snapshot.read_text(path)
                self.assertEqual(
                    raised.exception.code,
                    SkillImportErrorCode.RESOURCE_PATH_INVALID,
                )

    def test_unregistered_paths_are_rejected(self) -> None:
        snapshot = PackageSnapshot({"references/notes.md": b"hello"})
        for label, path in {
            "missing": "references/missing.md",
            "case-mismatch": "References/notes.md",
            "other-root": "assets/notes.md",
        }.items():
            with self.subTest(label=label):
                with self.assertRaises(SkillImportError) as raised:
                    snapshot.read_text(path)
                self.assertEqual(
                    raised.exception.code, SkillImportErrorCode.RESOURCE_NOT_FOUND
                )

    def test_read_bytes_missing_and_invalid_paths(self) -> None:
        snapshot = PackageSnapshot({"references/notes.md": b"hello"})
        with self.assertRaises(SkillImportError) as raised:
            snapshot.read_bytes("references/missing.md")
        self.assertEqual(
            raised.exception.code, SkillImportErrorCode.RESOURCE_NOT_FOUND
        )
        for path in ("/etc/passwd", "../notes.md", "references\\notes.md", ""):
            with self.subTest(path=path):
                with self.assertRaises(SkillImportError) as raised:
                    snapshot.read_bytes(path)
                self.assertEqual(
                    raised.exception.code,
                    SkillImportErrorCode.RESOURCE_PATH_INVALID,
                )

    def test_snapshot_attribute_assignment_is_rejected(self) -> None:
        snapshot = PackageSnapshot({"references/notes.md": b"hello"})
        with self.assertRaises(AttributeError):
            snapshot._files = {}  # type: ignore[misc]
        with self.assertRaises(AttributeError):
            snapshot.new_attribute = "value"  # type: ignore[attr-defined]
        self.assertEqual(snapshot.read_text("references/notes.md"), "hello")

    def test_snapshot_is_immutable_and_byte_exact(self) -> None:
        data = b"\x00\x01\x02\xfe"
        snapshot = PackageSnapshot({"assets/raw.bin": bytearray(data)})

        self.assertEqual(snapshot.read_bytes("assets/raw.bin"), data)
        self.assertEqual(len(snapshot), 1)
        with self.assertRaises(TypeError):
            snapshot._files["assets/raw.bin"] = b"changed"  # type: ignore[index]


class CompilerIsolationTests(unittest.TestCase):
    """AC-004-05 / AC-004-06A：无 Compiler、无子进程、无降级。"""

    def test_success_path_invokes_no_subprocess(self) -> None:
        package = _full_package(self)
        with mock.patch.object(subprocess, "run") as run, mock.patch.object(
            subprocess, "Popen"
        ) as popen, mock.patch.object(subprocess, "call") as call, mock.patch.object(
            subprocess, "check_output"
        ) as check_output, mock.patch.object(
            os, "system"
        ) as system:
            candidate = package.import_package()
        run.assert_not_called()
        popen.assert_not_called()
        call.assert_not_called()
        check_output.assert_not_called()
        system.assert_not_called()
        self.assertEqual(
            len(candidate.exposed_system_capabilities),
            2,
        )

    def test_failure_paths_invoke_no_subprocess(self) -> None:
        builders = {
            "invalid-front-matter": self._invalid_front_matter_package,
            "assurance-author-source": self._assurance_package,
            "legacy-artifact": self._legacy_artifact_package,
            "invalid-registry": lambda: _registry_package(
                self, _registry(_transform_entry(file="scripts/missing.py"))
            ),
        }
        for label, builder in builders.items():
            with self.subTest(label=label):
                package = builder()
                with mock.patch.object(subprocess, "run") as run, mock.patch.object(
                    subprocess, "Popen"
                ) as popen:
                    with self.assertRaises(SkillImportError):
                        package.import_package()
                run.assert_not_called()
                popen.assert_not_called()

    def test_importer_module_has_no_compiler_or_subprocess_import(self) -> None:
        source_path = Path(importer_module.__file__)
        tree = ast.parse(source_path.read_bytes())
        imported: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module)
        self.assertTrue(imported)
        self.assertFalse(
            [name for name in imported if "compiler" in name.lower()],
            imported,
        )
        self.assertFalse(
            [
                name
                for name in imported
                if name == "subprocess" or name.startswith("subprocess.")
            ],
            imported,
        )
        self.assertFalse(
            [name for name in imported if name.startswith("skillc")],
            imported,
        )

    def test_importer_dependency_closure_has_no_compiler_or_subprocess(self) -> None:
        modules, imported = _local_import_closure("ca_agent_next.skills.importer")

        self.assertIn("ca_agent_next.skills.importer", modules)
        self.assertIn("ca_agent_next.plugins.manifest", modules)
        self.assertFalse(
            [name for name in imported if "compiler" in name.lower()],
            sorted(imported),
        )
        self.assertFalse(
            [
                name
                for name in imported
                if name == "subprocess" or name.startswith("subprocess.")
            ],
            sorted(imported),
        )
        self.assertFalse(
            [
                module
                for module in modules
                if "compiler" in module.lower() or "skillc" in module.lower()
            ],
            sorted(modules),
        )

    def test_import_succeeds_with_raising_scripts(self) -> None:
        package = _full_package(self)
        candidate = package.import_package()
        self.assertEqual(len(candidate.scripts), 2)
        # 读取源码是允许的资源操作；模块级 raise 不会因为导入或读取而执行。
        self.assertEqual(
            candidate.snapshot.read_text("scripts/normalize_qos.py"),
            NORMALIZE_SCRIPT,
        )
        self.assertEqual(
            candidate.snapshot.read_text("scripts/unreferenced_helper.py"),
            UNREFERENCED_SCRIPT,
        )

    def test_legacy_and_author_source_failures_construct_no_candidate(self) -> None:
        cases = {
            "assurance": (
                self._assurance_package,
                SkillImportErrorCode.ASSURANCE_AUTHOR_SOURCE_UNSUPPORTED,
            ),
            "v1alpha5": (
                self._legacy_artifact_package,
                SkillImportErrorCode.LEGACY_BUNDLE_UNSUPPORTED,
            ),
            "development": (
                self._development_artifact_package,
                SkillImportErrorCode.ARTIFACT_API_UNSUPPORTED,
            ),
        }
        for label, (builder, expected_code) in cases.items():
            with self.subTest(label=label):
                package = builder()
                with mock.patch.object(
                    importer_module, "SkillImportCandidate"
                ) as candidate:
                    with self.assertRaises(SkillImportError) as raised:
                        package.import_package()
                self.assertEqual(raised.exception.code, expected_code)
                candidate.assert_not_called()

    def _assurance_package(self) -> _Package:
        package = _Package(self)
        package.skill_md()
        package.write("assurance/contract.yaml", "when: true\n")
        return package

    def _invalid_front_matter_package(self) -> _Package:
        package = _Package(self)
        package.skill_md(raw="# missing front matter\n")
        return package

    def _legacy_artifact_package(self) -> _Package:
        package = _Package(self)
        package.skill_md()
        package.write(
            "manifest.json",
            json.dumps(
                {
                    "apiVersion": "connectionagent.io/compiler-artifact/v1alpha5",
                    "languageTarget": "connectionagent.io/v1alpha5",
                    "procedure": {},
                }
            ),
        )
        return package

    def _development_artifact_package(self) -> _Package:
        package = _Package(self)
        package.skill_md()
        package.write(
            "manifest.json",
            json.dumps(
                {
                    "apiVersion": (
                        "connectionagent.io/compiler-development-artifact/v1alpha1"
                    ),
                    "executionStatus": "NOT_ADMITTED",
                }
            ),
        )
        return package


class PublicApiTests(unittest.TestCase):
    """公开 API 的稳定性与 candidate 不可变性。"""

    def test_public_exports_are_available(self) -> None:
        self.assertIs(skills_package.SkillImporter, SkillImporter)
        self.assertIs(skills_package.SkillImportError, SkillImportError)
        self.assertIs(skills_package.PackageSnapshot, PackageSnapshot)
        self.assertIs(skills_package.ScriptEntry, ScriptEntry)
        self.assertIs(skills_package.SkillImportCandidate, SkillImportCandidate)

    def test_candidate_is_frozen_and_has_no_assurance(self) -> None:
        package = _Package(self)
        package.skill_md()
        candidate = package.import_package()
        self.assertFalse(candidate.has_assurance)
        with self.assertRaises(FrozenInstanceError):
            candidate.skill_id = "changed"  # type: ignore[misc]

    def test_lazy_plugin_exports_are_visible_in_dir(self) -> None:
        import ca_agent_next.plugins as plugins_package

        exposed = set(dir(plugins_package))
        self.assertTrue(set(plugins_package.__all__) <= exposed)
        self.assertIn("PluginManager", exposed)
        self.assertIn("StdioProviderV2Driver", exposed)

    def test_import_does_not_require_repository_fixtures(self) -> None:
        package = _Package(self)
        package.skill_md()
        candidate = package.import_package()
        self.assertEqual(candidate.snapshot.paths, ("SKILL.md",))
        self.assertTrue(stat.S_ISREG(package.root.joinpath("SKILL.md").stat().st_mode))


if __name__ == "__main__":
    unittest.main()