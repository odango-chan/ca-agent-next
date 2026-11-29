"""SR-004 无 Assurance Skill Package 导入器。

本模块是 SR-004 阶段 READY 范围内的消费端边界：只接收调用方已物化的单
Skill 包根目录，做静态结构与共享资源检查，返回 :class:`SkillImportCandidate`。
它不调用 Compiler、不启动子进程、不执行 ``scripts/`` 中的任何代码，也不
创建 Catalog generation 或授予业务 Capability。

设计依据：

- ``docs/SR/SR-004-已发布技能包导入.md`` §2.1、§2.3、§5（AC-004-01/02/05/06A）；
- ``docs/设计说明书/F02-Skill管理与选择/Skill管理与选择设计说明书.md``
  §2.1、§2.3、§4、§5；
- ``docs/设计说明书/F05-Context与Artifact管理/Context与Artifact管理设计说明书.md``
  §2.1（Host Skill Resource Read：允许根、相对路径、UTF-8、1 MiB）；
- ``docs/设计说明书/F04-Runtime执行/Runtime执行设计说明书.md``
  §10.3、§10.4（``host.skill-script.execute`` / ``host.skill-resource.read``）；
- ``docs/规范/CA-SL 1.6.0完整语言规范.md`` §8.2～§8.4（Script Registry、
  transform/predicate 输出契约、PredicateEvaluationResult）。
"""

from __future__ import annotations

import ast
import json
import math
import os
import posixpath
import re
import stat
import urllib.parse
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError
from ruamel.yaml.tokens import KeyToken, ScalarToken

from ca_agent_next.plugins.errors import PluginError
from ca_agent_next.plugins.manifest import check_offline_schema_refs

__all__ = [
    "MAX_SCHEMA_DEPTH",
    "MAX_SCHEMA_EXPANSION_NODES",
    "MAX_TEXT_BYTES",
    "SYSTEM_CAPABILITY_RESOURCE_READ",
    "SYSTEM_CAPABILITY_SCRIPT_EXECUTE",
    "PackageSnapshot",
    "ResourceEntry",
    "ScriptEntry",
    "SkillImportCandidate",
    "SkillImportError",
    "SkillImportErrorCode",
    "SkillImporter",
]

#: F05 §2.1 固定的单次文本读取上限（1 MiB）。
MAX_TEXT_BYTES = 1024 * 1024

#: Schema 文档允许的最大容器嵌套深度；更深的文档 fail-closed，避免把
#: 递归型 Schema 交给 jsonschema 触发 ``RecursionError``。
MAX_SCHEMA_DEPTH = 128

#: Schema 文档按 DAG 展开后的最大节点预算。YAML alias 共享会让
#: ``Draft202012Validator.check_schema`` / ``check_offline_schema_refs``
#: 按出现次数递归展开；2^N alias DAG 必须在进入 jsonschema 前快速拒绝。
MAX_SCHEMA_EXPANSION_NODES = 4096

#: F05 §2.1 / F04 §10.4 的 Host-owned system Capability。
SYSTEM_CAPABILITY_RESOURCE_READ = "host.skill-resource.read"
SYSTEM_CAPABILITY_SCRIPT_EXECUTE = "host.skill-script.execute"

_SKILL_MD = "SKILL.md"
_REGISTRY_PATH = "scripts/manifest.yaml"
_ALLOWED_ROOT_DIRS = frozenset({"schemas", "scripts", "references", "assets"})
_FRONT_MATTER_FIELDS = frozenset(
    {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
)

_SKILL_NAME_MAX_LEN = 64
_DESCRIPTION_MAX_LEN = 1024
_COMPATIBILITY_MAX_LEN = 500
_SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

#: 已知 Compiler 产物 / 旧 Bundle、旧 DTO 的根文件标记。出现即按 Artifact
#: 拒绝，不能把它们当成普通无 Assurance Package。
_ARTIFACT_MARKER_FILES = frozenset(
    {
        "manifest.json",
        "procedure.json",
        "ingress-links.json",
        "artifact.json",
        "artifacts.json",
        "bundle.json",
        "bundle-manifest.json",
        "build.json",
        "build-manifest.json",
        "compiler-artifact.json",
        "runtime-artifact.json",
        "capability-bindings.json",
        "skill.json",
    }
)
_LEGACY_DTO_KEYS = frozenset(
    {
        "build",
        "buildId",
        "procedure",
        "ingressLinks",
        "dtoVersion",
        "artifactVersion",
        "schemaDigest",
        "packageDigest",
    }
)
_FROZEN_ARTIFACT_V1ALPHA5 = "connectionagent.io/compiler-artifact/v1alpha5"
_DEVELOPMENT_ARTIFACT_V1ALPHA1 = (
    "connectionagent.io/compiler-development-artifact/v1alpha1"
)
_V1ALPHA6 = "connectionagent.io/compiler-artifact/v1alpha6"

#: JSON 数据模型允许的标量类型集合。
_JSON_SCALAR_TYPES = (str, int, float, bool, type(None))

#: 本地引用解析未命中时的哨兵。
_MISSING = object()

_MEDIA_TYPES = {
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".yaml": "application/yaml",
    ".yml": "application/yaml",
    ".json": "application/json",
    ".py": "text/x-python",
    ".txt": "text/plain",
    ".csv": "text/csv",
    ".toml": "application/toml",
}


class SkillImportErrorCode:
    """Skill Importer 的固定错误码（只作为字符串常量集合）。

    错误码是稳定的机器接口；``message`` 只用于诊断，测试与调用方应以
    ``code`` 为准。
    """

    # 包根 / 路径 / 条目
    PACKAGE_UNREADABLE = "PACKAGE_UNREADABLE"
    PACKAGE_PATH_INVALID = "PACKAGE_PATH_INVALID"
    PACKAGE_ENTRY_UNKNOWN = "PACKAGE_ENTRY_UNKNOWN"

    # SKILL.md / Front Matter
    SKILL_MD_MISSING = "SKILL_MD_MISSING"
    FRONT_MATTER_MISSING = "FRONT_MATTER_MISSING"
    FRONT_MATTER_SYNTAX = "FRONT_MATTER_SYNTAX"
    FRONT_MATTER_DUPLICATE_KEY = "FRONT_MATTER_DUPLICATE_KEY"
    FRONT_MATTER_NOT_MAPPING = "FRONT_MATTER_NOT_MAPPING"
    FRONT_MATTER_UNKNOWN_FIELD = "FRONT_MATTER_UNKNOWN_FIELD"
    FRONT_MATTER_FIELD_INVALID = "FRONT_MATTER_FIELD_INVALID"
    FRONT_MATTER_WHEN_UNSUPPORTED = "FRONT_MATTER_WHEN_UNSUPPORTED"
    SKILL_NAME_INVALID = "SKILL_NAME_INVALID"
    SKILL_DESCRIPTION_INVALID = "SKILL_DESCRIPTION_INVALID"

    # Artifact / Assurance 作者源
    ASSURANCE_AUTHOR_SOURCE_UNSUPPORTED = "ASSURANCE_AUTHOR_SOURCE_UNSUPPORTED"
    ARTIFACT_API_UNSUPPORTED = "ARTIFACT_API_UNSUPPORTED"
    LEGACY_BUNDLE_UNSUPPORTED = "LEGACY_BUNDLE_UNSUPPORTED"

    # schemas/ 与 scripts/
    SCHEMA_FILE_INVALID = "SCHEMA_FILE_INVALID"
    SCHEMA_REF_UNSUPPORTED = "SCHEMA_REF_UNSUPPORTED"
    SCRIPT_REGISTRY_INVALID = "SCRIPT_REGISTRY_INVALID"
    SCRIPT_CONTRACT_INVALID = "SCRIPT_CONTRACT_INVALID"

    # YAML 解析边界
    YAML_MERGE_KEY_UNSUPPORTED = "YAML_MERGE_KEY_UNSUPPORTED"

    # PackageSnapshot 文本读取（F05 §2.1 拒绝诊断）
    RESOURCE_PATH_INVALID = "RESOURCE_PATH_INVALID"
    RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND"
    RESOURCE_TOO_LARGE = "RESOURCE_TOO_LARGE"
    RESOURCE_MEDIA_TYPE_UNSUPPORTED = "RESOURCE_MEDIA_TYPE_UNSUPPORTED"


class SkillImportError(Exception):
    """Skill Importer 的唯一公开失败类型。

    ``code`` 是 :class:`SkillImportErrorCode` 中的常量；``details`` 只包含
    安全的结构化上下文（相对路径、字段名、Script ID 等），不包含原始异常
    文本、绝对宿主路径或脚本内容。
    """

    def __init__(
        self,
        code: str,
        message: str,
        *,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.details = dict(details or {})
        super().__init__(f"{code}: {message}")

    def __repr__(self) -> str:  # pragma: no cover - 便于诊断
        return f"SkillImportError(code={self.code!r}, message={self.message!r})"


def _raise(
    code: str,
    message: str,
    *,
    details: Mapping[str, Any] | None = None,
) -> None:
    raise SkillImportError(code, message, details=details)


def _check_relative_path(path: object, *, code: str, field: str) -> str:
    """校验包根相对路径的 POSIX 规范化形式。

    拒绝绝对路径、反斜杠、空段、``.`` / ``..``、重复分隔符和任何需要
    ``normpath`` 才能规范化的形式。调用方仍须用 Package snapshot 或文件
    集合确认该路径确实存在。
    """
    if not isinstance(path, str) or path == "":
        _raise(code, "package relative path must be a non-empty string", details={"field": field})
    if "\x00" in path:
        _raise(code, "package relative path contains NUL", details={"field": field})
    if "\\" in path:
        _raise(code, "package relative path must use forward slashes", details={"field": field})
    if path.startswith("/"):
        _raise(code, "absolute package paths are not allowed", details={"field": field})
    if path != posixpath.normpath(path):
        _raise(code, "package relative path is not normalized", details={"field": field})
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        _raise(
            code,
            "package relative path escapes the package root or has an empty segment",
            details={"field": field},
        )
    return path


def _validate_entry_name(name: object, *, parent: str) -> None:
    """校验文件系统条目名；拒绝空名、``.`` / ``..``、反斜杠与 NUL。"""
    if not isinstance(name, str) or name in ("", ".", ".."):
        _raise(
            SkillImportErrorCode.PACKAGE_PATH_INVALID,
            "package entry name is invalid",
            details={"parent": parent},
        )
    if "\x00" in name or "\\" in name:
        _raise(
            SkillImportErrorCode.PACKAGE_PATH_INVALID,
            "package entry name contains a forbidden character",
            details={"parent": parent},
        )


def _media_type(path: str) -> str:
    suffix = posixpath.splitext(path)[1].lower()
    return _MEDIA_TYPES.get(suffix, "application/octet-stream")


@dataclass(frozen=True)
class ScriptEntry:
    """``scripts/manifest.yaml`` 中一条通过静态校验的 Script 登记。

    ``input_schema`` / ``output_schema`` 是 Package 根相对路径；predicate
    的 ``output_schema`` 恒为 ``None``，其输出由 CA-SL 1.6.0 固定的
    PredicateEvaluationResult 契约约束，而不是通用 outputSchema。
    """

    script_id: str
    file: str
    entrypoint: str
    purpose: str
    input_schema: str
    output_schema: str | None


@dataclass(frozen=True)
class ResourceEntry:
    """Package snapshot 中一个只读共享资源（不含 SKILL.md 本身）。"""

    path: str
    byte_length: int
    media_type: str


class PackageSnapshot:
    """导入时建立的只读内存快照：包根相对路径 → 原始字节。

    快照构造后不再访问宿主文件系统；:meth:`read_text` 实现 F05 §2.1 的
    文本资源读取语义：精确相对路径、UTF-8、1 MiB 上限、超限/非法编码
    完整拒绝，不截断。
    """

    __slots__ = ("_files", "_casefold_index")

    def __init__(self, files: Mapping[str, bytes]) -> None:
        copied: dict[str, bytes] = {}
        index: dict[str, str] = {}
        for path, data in files.items():
            normalized = _check_relative_path(
                path,
                code=SkillImportErrorCode.RESOURCE_PATH_INVALID,
                field="snapshot.path",
            )
            if not isinstance(data, (bytes, bytearray)):
                raise TypeError("snapshot entries must be bytes")
            folded = normalized.casefold()
            previous = index.get(folded)
            if previous is not None and previous != normalized:
                _raise(
                    SkillImportErrorCode.PACKAGE_PATH_INVALID,
                    "package paths conflict after case folding",
                    details={"path": normalized, "conflictsWith": previous},
                )
            index[folded] = normalized
            copied[normalized] = bytes(data)
        object.__setattr__(self, "_files", MappingProxyType(copied))
        object.__setattr__(self, "_casefold_index", MappingProxyType(index))

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("PackageSnapshot is immutable")

    @property
    def paths(self) -> tuple[str, ...]:
        """快照内全部文件路径（按码点排序）。"""
        return tuple(sorted(self._files))

    def __contains__(self, path: object) -> bool:
        return isinstance(path, str) and path in self._files

    def __len__(self) -> int:
        return len(self._files)

    def read_bytes(self, path: str) -> bytes:
        """按精确相对路径读取原始字节。"""
        resolved = self._resolve(path)
        return self._files[resolved]

    def read_text(self, path: str) -> str:
        """读取 UTF-8 文本；超过 1 MiB 或非 UTF-8 时完整拒绝。"""
        data = self.read_bytes(path)
        if len(data) > MAX_TEXT_BYTES:
            _raise(
                SkillImportErrorCode.RESOURCE_TOO_LARGE,
                "text resource exceeds the 1 MiB Host limit",
                details={"path": path, "byteLength": len(data)},
            )
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            _raise(
                SkillImportErrorCode.RESOURCE_MEDIA_TYPE_UNSUPPORTED,
                "resource is not valid UTF-8 text",
                details={"path": path},
            )
        return ""  # pragma: no cover - 仅为类型收窄

    def _resolve(self, path: object) -> str:
        normalized = _check_relative_path(
            path,
            code=SkillImportErrorCode.RESOURCE_PATH_INVALID,
            field="path",
        )
        if normalized not in self._files:
            _raise(
                SkillImportErrorCode.RESOURCE_NOT_FOUND,
                "resource is not present in the package snapshot",
                details={"path": normalized},
            )
        return normalized


@dataclass(frozen=True)
class SkillImportCandidate:
    """已通过静态校验的 Skill import candidate。

    Importer 只返回该值；Catalog generation、原子激活与 Invocation pinning
    属于 SR-005，不在本模块内发生。``has_assurance`` 在本阶段恒为
    ``False``；``allowed_tools`` 只是源文档元数据，不构成任何 Capability
    或 Callable 授权。
    """

    skill_id: str
    description: str
    skill_md: str
    snapshot: PackageSnapshot
    scripts: tuple[ScriptEntry, ...]
    resources: tuple[ResourceEntry, ...]
    exposed_system_capabilities: tuple[str, ...]
    has_assurance: bool = False
    license: str | None = None
    compatibility: str | None = None
    metadata: tuple[tuple[str, str], ...] = ()
    allowed_tools: tuple[str, ...] = ()


class SkillImporter:
    """SR-004 无 Assurance Package 导入器（无状态、无 Compiler 调用）。"""

    @staticmethod
    def import_package(root: str | Path) -> SkillImportCandidate:
        """导入一个已物化的无 Assurance Skill Package 根目录。

        成功返回经过验证的 candidate；所有失败路径都抛出
        :class:`SkillImportError`，不返回部分 candidate，也不降级为其它
        导入路径。
        """
        root_path = _coerce_root(root)
        skill_md_bytes = _read_skill_md(root_path)
        skill_md = _decode_text(
            skill_md_bytes,
            location=_SKILL_MD,
            size_code=SkillImportErrorCode.RESOURCE_TOO_LARGE,
            encoding_code=SkillImportErrorCode.RESOURCE_MEDIA_TYPE_UNSUPPORTED,
        )
        yaml_text, _body = _split_front_matter(skill_md)
        front_matter = _load_yaml(
            yaml_text,
            location="SKILL.md front matter",
            syntax_code=SkillImportErrorCode.FRONT_MATTER_SYNTAX,
            duplicate_code=SkillImportErrorCode.FRONT_MATTER_DUPLICATE_KEY,
        )
        root_name = os.path.basename(os.path.abspath(root_path))
        validated_front_matter = _validate_front_matter(front_matter, root_name=root_name)

        files = _scan_package(root_path)
        files[_SKILL_MD] = skill_md_bytes
        _check_casefold_conflicts(files)
        snapshot = PackageSnapshot(files)

        schemas = _validate_schemas(files)
        scripts = _load_script_registry(files, schemas)

        capabilities: tuple[str, ...] = (SYSTEM_CAPABILITY_RESOURCE_READ,)
        if scripts:
            capabilities = capabilities + (SYSTEM_CAPABILITY_SCRIPT_EXECUTE,)
        resources = tuple(
            ResourceEntry(
                path=path,
                byte_length=len(files[path]),
                media_type=_media_type(path),
            )
            for path in sorted(files)
            if path != _SKILL_MD
        )
        return SkillImportCandidate(
            skill_id=validated_front_matter["name"],
            description=validated_front_matter["description"],
            skill_md=skill_md,
            snapshot=snapshot,
            scripts=scripts,
            resources=resources,
            exposed_system_capabilities=capabilities,
            has_assurance=False,
            license=validated_front_matter["license"],
            compatibility=validated_front_matter["compatibility"],
            metadata=validated_front_matter["metadata"],
            allowed_tools=validated_front_matter["allowed_tools"],
        )


def _coerce_root(root: str | Path) -> str:
    try:
        root_path = os.fspath(root)
    except (TypeError, ValueError):
        _raise(
            SkillImportErrorCode.PACKAGE_UNREADABLE,
            "package root must be a filesystem path",
        )
    if isinstance(root_path, bytes):
        root_path = os.fsdecode(root_path)
    if not isinstance(root_path, str) or root_path == "":
        _raise(
            SkillImportErrorCode.PACKAGE_UNREADABLE,
            "package root must be a non-empty filesystem path",
        )
    try:
        info = os.stat(root_path)
    except (OSError, ValueError):
        _raise(
            SkillImportErrorCode.PACKAGE_UNREADABLE,
            "package root does not exist or is not accessible",
        )
    if not stat.S_ISDIR(info.st_mode):
        _raise(
            SkillImportErrorCode.PACKAGE_UNREADABLE,
            "package root is not a directory",
        )
    return root_path


def _read_regular_file(
    full_path: str,
    *,
    relative: str,
    missing_code: str = SkillImportErrorCode.PACKAGE_PATH_INVALID,
) -> bytes:
    """以 ``O_NOFOLLOW`` 读取普通文件，拒绝符号链接与非普通文件。"""
    flags = os.O_RDONLY
    flags |= getattr(os, "O_NOFOLLOW", 0)
    flags |= getattr(os, "O_BINARY", 0)
    try:
        descriptor = os.open(full_path, flags)
    except FileNotFoundError:
        _raise(
            missing_code,
            "package file disappeared during import",
            details={"path": relative},
        )
    except OSError as exc:
        _raise(
            SkillImportErrorCode.PACKAGE_PATH_INVALID,
            "package file cannot be opened without following links",
            details={"path": relative, "errno": exc.errno},
        )
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            _raise(
                SkillImportErrorCode.PACKAGE_PATH_INVALID,
                "package entry is not a regular file",
                details={"path": relative},
            )
        chunks: list[bytes] = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks)
    except OSError as exc:
        _raise(
            SkillImportErrorCode.PACKAGE_PATH_INVALID,
            "package file cannot be read",
            details={"path": relative, "errno": exc.errno},
        )
    finally:
        os.close(descriptor)
    return b""  # pragma: no cover - 仅为类型收窄


def _read_skill_md(root_path: str) -> bytes:
    full_path = os.path.join(root_path, _SKILL_MD)
    try:
        info = os.lstat(full_path)
    except FileNotFoundError:
        _raise(
            SkillImportErrorCode.SKILL_MD_MISSING,
            "package root must contain SKILL.md",
        )
    except OSError:
        _raise(
            SkillImportErrorCode.PACKAGE_UNREADABLE,
            "package root cannot be inspected",
        )
    if stat.S_ISLNK(info.st_mode):
        _raise(
            SkillImportErrorCode.PACKAGE_PATH_INVALID,
            "SKILL.md must not be a symbolic link",
            details={"path": _SKILL_MD},
        )
    if not stat.S_ISREG(info.st_mode):
        _raise(
            SkillImportErrorCode.SKILL_MD_MISSING,
            "SKILL.md must be a regular file",
            details={"path": _SKILL_MD},
        )
    return _read_regular_file(
        full_path,
        relative=_SKILL_MD,
        missing_code=SkillImportErrorCode.SKILL_MD_MISSING,
    )


def _scan_package(root_path: str) -> dict[str, bytes]:
    """遍历包根允许目录，返回包根相对路径 → 字节。

    遍历只用 ``os.scandir`` / ``os.lstat``，不跟随任何符号链接；未知顶层
    条目、``assurance/`` 作者源与 Compiler 产物标记在这里拒绝。
    """
    files: dict[str, bytes] = {}
    try:
        with os.scandir(root_path) as iterator:
            root_entries = sorted(iterator, key=lambda entry: entry.name)
    except OSError:
        _raise(
            SkillImportErrorCode.PACKAGE_UNREADABLE,
            "package root cannot be listed",
        )
    for entry in root_entries:
        name = entry.name
        _validate_entry_name(name, parent=".")
        full_path = os.path.join(root_path, name)
        try:
            info = os.lstat(full_path)
        except OSError:
            _raise(
                SkillImportErrorCode.PACKAGE_PATH_INVALID,
                "package entry cannot be inspected",
                details={"path": name},
            )
        if name == _SKILL_MD:
            # SKILL.md 由 _read_skill_md 单独读取；这里只确认它不是目录。
            if not stat.S_ISREG(info.st_mode):  # pragma: no cover - 已提前拒绝
                _raise(
                    SkillImportErrorCode.SKILL_MD_MISSING,
                    "SKILL.md must be a regular file",
                    details={"path": _SKILL_MD},
                )
            continue
        if stat.S_ISLNK(info.st_mode):
            _raise(
                SkillImportErrorCode.PACKAGE_PATH_INVALID,
                "package entries must not be symbolic links",
                details={"path": name},
            )
        if name == "assurance":
            _raise(
                SkillImportErrorCode.ASSURANCE_AUTHOR_SOURCE_UNSUPPORTED,
                "assurance/ author source is not a supported runtime artifact",
                details={"path": "assurance"},
            )
        if name in _ARTIFACT_MARKER_FILES:
            _reject_artifact_marker(full_path, name, info)
        if stat.S_ISDIR(info.st_mode):
            if name not in _ALLOWED_ROOT_DIRS:
                _raise(
                    SkillImportErrorCode.PACKAGE_ENTRY_UNKNOWN,
                    "package root contains an unsupported directory",
                    details={"path": name},
                )
            _walk_allowed_directory(full_path, name, files)
        elif stat.S_ISREG(info.st_mode):
            _raise(
                SkillImportErrorCode.PACKAGE_ENTRY_UNKNOWN,
                "package root contains an unsupported file",
                details={"path": name},
            )
        else:
            _raise(
                SkillImportErrorCode.PACKAGE_PATH_INVALID,
                "package root contains a non-regular entry",
                details={"path": name},
            )
    return files


def _walk_allowed_directory(directory: str, relative: str, files: dict[str, bytes]) -> None:
    try:
        with os.scandir(directory) as iterator:
            entries = sorted(iterator, key=lambda entry: entry.name)
    except OSError:
        _raise(
            SkillImportErrorCode.PACKAGE_UNREADABLE,
            "package directory cannot be listed",
            details={"path": relative},
        )
    for entry in entries:
        name = entry.name
        _validate_entry_name(name, parent=relative)
        child_relative = f"{relative}/{name}"
        _check_relative_path(
            child_relative,
            code=SkillImportErrorCode.PACKAGE_PATH_INVALID,
            field="path",
        )
        full_path = os.path.join(directory, name)
        try:
            info = os.lstat(full_path)
        except OSError:
            _raise(
                SkillImportErrorCode.PACKAGE_PATH_INVALID,
                "package entry cannot be inspected",
                details={"path": child_relative},
            )
        if stat.S_ISLNK(info.st_mode):
            _raise(
                SkillImportErrorCode.PACKAGE_PATH_INVALID,
                "package entries must not be symbolic links",
                details={"path": child_relative},
            )
        if stat.S_ISDIR(info.st_mode):
            _walk_allowed_directory(full_path, child_relative, files)
        elif stat.S_ISREG(info.st_mode):
            files[child_relative] = _read_regular_file(
                full_path, relative=child_relative
            )
        else:
            _raise(
                SkillImportErrorCode.PACKAGE_PATH_INVALID,
                "package contains a non-regular entry",
                details={"path": child_relative},
            )


def _check_casefold_conflicts(files: Mapping[str, bytes]) -> None:
    seen: dict[str, str] = {}
    for path in sorted(files):
        folded = path.casefold()
        previous = seen.get(folded)
        if previous is not None and previous != path:
            _raise(
                SkillImportErrorCode.PACKAGE_PATH_INVALID,
                "package paths conflict after case folding",
                details={"path": path, "conflictsWith": previous},
            )
        seen[folded] = path


def _reject_artifact_marker(full_path: str, name: str, info: os.stat_result) -> None:
    """拒绝根目录 Compiler 产物标记；``manifest.json`` 解析 API 后分类。"""
    if name != "manifest.json" or not stat.S_ISREG(info.st_mode):
        _raise(
            SkillImportErrorCode.LEGACY_BUNDLE_UNSUPPORTED,
            "legacy compiler artifact or build DTO is not a supported package input",
            details={"path": name},
        )
    data = _read_regular_file(full_path, relative=name)
    if len(data) > MAX_TEXT_BYTES:
        _raise(
            SkillImportErrorCode.ARTIFACT_API_UNSUPPORTED,
            "compiler artifact manifest is not a supported package input",
            details={"path": name, "reason": "manifest-too-large"},
        )
    try:
        document = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        _raise(
            SkillImportErrorCode.ARTIFACT_API_UNSUPPORTED,
            "compiler artifact manifest is not readable JSON",
            details={"path": name},
        )
    _reject_artifact_document(document, name=name)


def _reject_artifact_document(document: object, *, name: str) -> None:
    """按 ``apiVersion`` / ``languageTarget`` 拒绝全部已知/未知 Artifact API。"""
    if not isinstance(document, Mapping):
        _raise(
            SkillImportErrorCode.ARTIFACT_API_UNSUPPORTED,
            "compiler artifact manifest must be a JSON object",
            details={"path": name},
        )
    api_version = document.get("apiVersion")
    language_target = document.get("languageTarget")
    if api_version == _FROZEN_ARTIFACT_V1ALPHA5 or language_target == _FROZEN_ARTIFACT_V1ALPHA5:
        _raise(
            SkillImportErrorCode.LEGACY_BUNDLE_UNSUPPORTED,
            "frozen v1alpha5 compiler artifact is not a supported runtime input",
            details={"path": name, "apiVersion": _FROZEN_ARTIFACT_V1ALPHA5},
        )
    if api_version == _DEVELOPMENT_ARTIFACT_V1ALPHA1:
        _raise(
            SkillImportErrorCode.ARTIFACT_API_UNSUPPORTED,
            "development compiler artifact is NOT_ADMITTED and not a runtime input",
            details={"path": name, "apiVersion": _DEVELOPMENT_ARTIFACT_V1ALPHA1},
        )
    if api_version is None:
        if any(key in document for key in _LEGACY_DTO_KEYS):
            _raise(
                SkillImportErrorCode.LEGACY_BUNDLE_UNSUPPORTED,
                "legacy compiler build DTO is not a supported package input",
                details={"path": name},
            )
        _raise(
            SkillImportErrorCode.ARTIFACT_API_UNSUPPORTED,
            "compiler artifact manifest declares no supported apiVersion",
            details={"path": name},
        )
    if not isinstance(api_version, str):
        _raise(
            SkillImportErrorCode.ARTIFACT_API_UNSUPPORTED,
            "compiler artifact apiVersion must be a string",
            details={"path": name},
        )
    details: dict[str, Any] = {"path": name, "apiVersion": api_version}
    if api_version == _V1ALPHA6:
        details["reason"] = "v1alpha6-candidate"
    else:
        details["reason"] = "unknown-api"
    _raise(
        SkillImportErrorCode.ARTIFACT_API_UNSUPPORTED,
        "compiler artifact apiVersion is not supported by this importer",
        details=details,
    )


def _decode_text(
    data: bytes,
    *,
    location: str,
    size_code: str,
    encoding_code: str,
) -> str:
    if len(data) > MAX_TEXT_BYTES:
        _raise(
            size_code,
            "text file exceeds the 1 MiB Host limit",
            details={"path": location, "byteLength": len(data)},
        )
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        _raise(
            encoding_code,
            "file is not valid UTF-8 text",
            details={"path": location},
        )
    return ""  # pragma: no cover - 仅为类型收窄


def _split_front_matter(text: str) -> tuple[str, str]:
    """拆分 ``---`` 包裹的 YAML Front Matter 与原始 Markdown 正文。"""
    if not text.startswith("---"):
        _raise(
            SkillImportErrorCode.FRONT_MATTER_MISSING,
            "SKILL.md must start with a YAML front matter block",
        )
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].rstrip("\r\n") != "---":
        _raise(
            SkillImportErrorCode.FRONT_MATTER_MISSING,
            "SKILL.md must start with a YAML front matter block",
        )
    closing_index: int | None = None
    for index in range(1, len(lines)):
        if lines[index].rstrip("\r\n") == "---":
            closing_index = index
            break
    if closing_index is None:
        _raise(
            SkillImportErrorCode.FRONT_MATTER_MISSING,
            "SKILL.md front matter block has no closing delimiter",
        )
    return "".join(lines[1:closing_index]), "".join(lines[closing_index + 1 :])


def _reject_yaml_merge_keys(text: str, *, location: str) -> None:
    """用 YAML token 扫描拒绝 ``<<`` 键，而不是行首文本正则。

    只检查 ``KeyToken`` 之后的键标量，因此 literal / folded block 标量里的
    ``<<:`` 文本不会被误判；块式与 flow mapping 都能覆盖。扫描失败时交给
    :func:`_load_yaml` 的解析路径统一产生稳定语法错误。
    """
    yaml = YAML(typ="safe")
    yaml.version = (1, 2)
    try:
        tokens = list(yaml.scan(text))
    except Exception:  # 非法 YAML 由 load_all 统一映射为 syntax_code
        return
    expect_key = False
    for token in tokens:
        if isinstance(token, KeyToken):
            expect_key = True
            continue
        if expect_key:
            expect_key = False
            if isinstance(token, ScalarToken) and token.value == "<<":
                _raise(
                    SkillImportErrorCode.YAML_MERGE_KEY_UNSUPPORTED,
                    "YAML merge keys are not supported",
                    details={"location": location},
                )


def _load_yaml(
    text: str,
    *,
    location: str,
    syntax_code: str,
    duplicate_code: str,
) -> object:
    """按 YAML 1.2 安全解析单个文档，拒绝重复键、多文档与 merge key。"""
    _reject_yaml_merge_keys(text, location=location)
    yaml = YAML(typ="safe")
    yaml.version = (1, 2)
    yaml.allow_duplicate_keys = False
    try:
        documents = [document for document in yaml.load_all(text)]
    except Exception as exc:  # ruamel 的异常类型随版本变化，按类别分流
        name = type(exc).__name__
        if name == "DuplicateKeyError":
            _raise(
                duplicate_code,
                "YAML document contains duplicate keys",
                details={"location": location},
            )
        if isinstance(exc, YAMLError):
            _raise(
                syntax_code,
                "YAML document is not valid YAML 1.2",
                details={"location": location},
            )
        _raise(
            syntax_code,
            "YAML document is not valid YAML 1.2",
            details={"location": location, "reason": name},
        )
    if len(documents) == 0:
        return None
    if len(documents) != 1:
        _raise(
            syntax_code,
            "YAML document must contain exactly one document",
            details={"location": location, "documents": len(documents)},
        )
    return documents[0]


def _validate_json_model(document: object, *, code: str, location: str) -> None:
    """迭代校验文档只含 JSON 数据模型值。

    允许的容器是 ``dict`` / ``list``，标量是 ``str`` / ``int`` / ``float`` /
    ``bool`` / ``None``；映射键必须是字符串。``bytes``（``!!binary``）、
    ``set``（``!!set``）、日期、YAML 递归 alias 等一律拒绝。遍历使用显式
    栈与 :func:`id` 去重，不依赖 Python 递归深度。
    """
    active: set[int] = set()
    expanded: set[int] = set()
    stack: list[tuple[object, bool]] = [(document, False)]
    while stack:
        node, exiting = stack.pop()
        if isinstance(node, Mapping):
            identity = id(node)
            if exiting:
                active.discard(identity)
                expanded.add(identity)
                continue
            if identity in active:
                _raise(
                    code,
                    "document contains a cyclic YAML alias",
                    details={"location": location},
                )
            if identity in expanded:
                continue
            for key in node:
                if not isinstance(key, str):
                    _raise(
                        code,
                        "document mapping keys must be strings",
                        details={"location": location, "keyType": type(key).__name__},
                    )
            active.add(identity)
            stack.append((node, True))
            for value in reversed(tuple(node.values())):
                stack.append((value, False))
        elif isinstance(node, list):
            identity = id(node)
            if exiting:
                active.discard(identity)
                expanded.add(identity)
                continue
            if identity in active:
                _raise(
                    code,
                    "document contains a cyclic YAML alias",
                    details={"location": location},
                )
            if identity in expanded:
                continue
            active.add(identity)
            stack.append((node, True))
            for item in reversed(tuple(node)):
                stack.append((item, False))
        elif isinstance(node, float):
            if not math.isfinite(node):
                _raise(
                    code,
                    "document contains a non-finite JSON number",
                    details={
                        "location": location,
                        "valueType": "float",
                    },
                )
        elif isinstance(node, _JSON_SCALAR_TYPES):
            continue
        else:
            _raise(
                code,
                "document contains a value outside the JSON data model",
                details={"location": location, "valueType": type(node).__name__},
            )


def _check_schema_graph(document: Mapping[str, Any]) -> None:
    """迭代检查 Schema 容器图的环、深度与 DAG 展开节点预算。

    以 ``memo_nodes[id]`` / ``memo_depth[id]`` 后序计算每个容器的展开节点
    数与最大深度；共享 alias（DAG）按出现次数累加节点数，因此 2^N alias
    DAG 会在进入 jsonschema 前被快速拒绝，而不是按出现次数递归展开。
    环、超深或超预算都映射为 ``SCHEMA_FILE_INVALID``。
    """
    memo_nodes: dict[int, int] = {}
    memo_depth: dict[int, int] = {}
    state: dict[int, int] = {}
    stack: list[tuple[object, bool]] = [(document, False)]
    while stack:
        node, exiting = stack.pop()
        if not isinstance(node, (Mapping, list)):
            continue
        identity = id(node)
        if exiting:
            nodes = 1
            depth = 1
            if isinstance(node, Mapping):
                children: tuple[object, ...] = tuple(node.values())
            else:
                children = tuple(node)
            for child in children:
                if isinstance(child, (Mapping, list)):
                    child_identity = id(child)
                    nodes += memo_nodes[child_identity]
                    depth = max(depth, memo_depth[child_identity] + 1)
                else:
                    nodes += 1
                    depth = max(depth, 2)
                if nodes > MAX_SCHEMA_EXPANSION_NODES:
                    nodes = MAX_SCHEMA_EXPANSION_NODES + 1
            memo_nodes[identity] = nodes
            memo_depth[identity] = depth
            state[identity] = 2
            if nodes > MAX_SCHEMA_EXPANSION_NODES:
                _raise(
                    SkillImportErrorCode.SCHEMA_FILE_INVALID,
                    "schema document exceeds the supported expansion budget",
                    details={
                        "reason": "expansion budget exceeded",
                        "maxExpandedNodes": MAX_SCHEMA_EXPANSION_NODES,
                    },
                )
            if depth > MAX_SCHEMA_DEPTH:
                _raise(
                    SkillImportErrorCode.SCHEMA_FILE_INVALID,
                    "schema document exceeds the supported nesting depth",
                    details={"maxDepth": MAX_SCHEMA_DEPTH},
                )
            continue
        current_state = state.get(identity)
        if current_state == 1:
            _raise(
                SkillImportErrorCode.SCHEMA_FILE_INVALID,
                "schema document contains a cyclic YAML alias",
                details={"reason": "cyclic alias"},
            )
        if current_state == 2:
            continue
        state[identity] = 1
        stack.append((node, True))
        if isinstance(node, Mapping):
            children = tuple(node.values())
        else:
            children = tuple(node)
        for child in reversed(children):
            if isinstance(child, (Mapping, list)):
                stack.append((child, False))


def _validate_front_matter(document: object, *, root_name: str) -> dict[str, Any]:
    if not isinstance(document, Mapping):
        _raise(
            SkillImportErrorCode.FRONT_MATTER_NOT_MAPPING,
            "SKILL.md front matter must be a YAML mapping",
        )
    for key in document:
        if not isinstance(key, str):
            _raise(
                SkillImportErrorCode.FRONT_MATTER_UNKNOWN_FIELD,
                "SKILL.md front matter keys must be strings",
            )
        if key == "when":
            _raise(
                SkillImportErrorCode.FRONT_MATTER_WHEN_UNSUPPORTED,
                "SKILL.md front matter must not declare when",
                details={"field": "when"},
            )
        if key not in _FRONT_MATTER_FIELDS:
            _raise(
                SkillImportErrorCode.FRONT_MATTER_UNKNOWN_FIELD,
                "SKILL.md front matter contains an unknown top-level field",
                details={"field": key},
            )

    _validate_json_model(
        document,
        code=SkillImportErrorCode.FRONT_MATTER_FIELD_INVALID,
        location="SKILL.md front matter",
    )

    name = document.get("name")
    if not isinstance(name, str):
        _raise(
            SkillImportErrorCode.SKILL_NAME_INVALID,
            "SKILL.md front matter requires a string name",
            details={"field": "name"},
        )
    if len(name) > _SKILL_NAME_MAX_LEN or _SKILL_NAME_RE.fullmatch(name) is None:
        _raise(
            SkillImportErrorCode.SKILL_NAME_INVALID,
            "Skill name must be 1-64 lowercase letters, digits or single hyphens",
            details={"field": "name"},
        )
    if name != root_name:
        _raise(
            SkillImportErrorCode.SKILL_NAME_INVALID,
            "Skill name must equal the package root directory name",
            details={"field": "name", "expected": root_name, "actual": name},
        )

    description = document.get("description")
    if (
        not isinstance(description, str)
        or len(description) > _DESCRIPTION_MAX_LEN
        or not description.strip()
    ):
        _raise(
            SkillImportErrorCode.SKILL_DESCRIPTION_INVALID,
            "Skill description must be a non-empty string of at most 1024 characters",
            details={"field": "description"},
        )

    if "license" in document:
        license_value = document["license"]
        if not isinstance(license_value, str):
            _raise(
                SkillImportErrorCode.FRONT_MATTER_FIELD_INVALID,
                "license must be a string",
                details={"field": "license"},
            )
    else:
        license_value = None

    if "compatibility" in document:
        compatibility = document["compatibility"]
        compatible_length = (
            len(compatibility) if isinstance(compatibility, str) else 0
        )
        if not isinstance(compatibility, str) or not 1 <= compatible_length <= (
            _COMPATIBILITY_MAX_LEN
        ):
            _raise(
                SkillImportErrorCode.FRONT_MATTER_FIELD_INVALID,
                "compatibility must be a string of 1-500 characters",
                details={"field": "compatibility"},
            )
    else:
        compatibility = None

    metadata: list[tuple[str, str]] = []
    if "metadata" in document:
        metadata_value = document["metadata"]
        if not isinstance(metadata_value, Mapping):
            _raise(
                SkillImportErrorCode.FRONT_MATTER_FIELD_INVALID,
                "metadata must be a string to string mapping",
                details={"field": "metadata"},
            )
        for key, value in metadata_value.items():
            if not isinstance(key, str) or not isinstance(value, str):
                _raise(
                    SkillImportErrorCode.FRONT_MATTER_FIELD_INVALID,
                    "metadata must be a string to string mapping",
                    details={"field": "metadata"},
                )
            metadata.append((key, value))

    allowed_tools: tuple[str, ...] = ()
    if "allowed-tools" in document:
        allowed_tools_value = document["allowed-tools"]
        if not isinstance(allowed_tools_value, str):
            _raise(
                SkillImportErrorCode.FRONT_MATTER_FIELD_INVALID,
                "allowed-tools must be a space separated string",
                details={"field": "allowed-tools"},
            )
        # 仅保留为源文档元数据；不解释为 Provider/Callable 授权。
        allowed_tools = tuple(allowed_tools_value.split())

    return {
        "name": name,
        "description": description,
        "license": license_value,
        "compatibility": compatibility,
        "metadata": tuple(metadata),
        "allowed_tools": allowed_tools,
    }


def _validate_schemas(files: Mapping[str, bytes]) -> dict[str, Mapping[str, Any]]:
    """校验 ``schemas/`` 下全部 YAML Schema 并返回路径 → 文档。"""
    schemas: dict[str, Mapping[str, Any]] = {}
    for path in sorted(files):
        if not path.startswith("schemas/"):
            continue
        if not path.endswith(".schema.yaml"):
            _raise(
                SkillImportErrorCode.SCHEMA_FILE_INVALID,
                "shared schema files must use the .schema.yaml extension",
                details={"path": path},
            )
        text = _decode_text(
            files[path],
            location=path,
            size_code=SkillImportErrorCode.SCHEMA_FILE_INVALID,
            encoding_code=SkillImportErrorCode.SCHEMA_FILE_INVALID,
        )
        document = _load_yaml(
            text,
            location=path,
            syntax_code=SkillImportErrorCode.SCHEMA_FILE_INVALID,
            duplicate_code=SkillImportErrorCode.SCHEMA_FILE_INVALID,
        )
        if not isinstance(document, Mapping):
            _raise(
                SkillImportErrorCode.SCHEMA_FILE_INVALID,
                "schema document must be a YAML mapping",
                details={"path": path},
            )
        _validate_json_model(
            document,
            code=SkillImportErrorCode.SCHEMA_FILE_INVALID,
            location=path,
        )
        _check_schema_graph(document)
        try:
            Draft202012Validator.check_schema(dict(document))
        except (SchemaError, RecursionError, TypeError):
            _raise(
                SkillImportErrorCode.SCHEMA_FILE_INVALID,
                "schema document is not a valid Draft 2020-12 schema",
                details={"path": path},
            )
        try:
            check_offline_schema_refs(document, location=path)
        except PluginError as exc:
            _raise(
                SkillImportErrorCode.SCHEMA_REF_UNSUPPORTED,
                "schema references must resolve offline inside the same document",
                details={"path": path, "reason": exc.code},
            )
        except (RecursionError, TypeError):
            _raise(
                SkillImportErrorCode.SCHEMA_FILE_INVALID,
                "schema reference closure exceeds the supported structure",
                details={"path": path},
            )
        schemas[path] = document
    return schemas


def _load_script_registry(
    files: Mapping[str, bytes],
    schemas: Mapping[str, Mapping[str, Any]],
) -> tuple[ScriptEntry, ...]:
    """校验 ``scripts/manifest.yaml``；不存在时返回空 Registry。"""
    if _REGISTRY_PATH not in files:
        return ()
    text = _decode_text(
        files[_REGISTRY_PATH],
        location=_REGISTRY_PATH,
        size_code=SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
        encoding_code=SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
    )
    document = _load_yaml(
        text,
        location=_REGISTRY_PATH,
        syntax_code=SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
        duplicate_code=SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
    )
    if not isinstance(document, Mapping):
        _raise(
            SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
            "script registry must be a YAML mapping",
            details={"path": _REGISTRY_PATH},
        )
    _validate_json_model(
        document,
        code=SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
        location=_REGISTRY_PATH,
    )
    unknown_top = [str(key) for key in document if key != "scripts"]
    if unknown_top:
        _raise(
            SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
            "script registry contains unknown top-level fields",
            details={"path": _REGISTRY_PATH, "fields": sorted(unknown_top)},
        )
    raw_scripts = document.get("scripts")
    if not isinstance(raw_scripts, Mapping) or not raw_scripts:
        _raise(
            SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
            "script registry scripts must be a non-empty mapping",
            details={"path": _REGISTRY_PATH},
        )

    entries: list[ScriptEntry] = []
    for script_id, entry in raw_scripts.items():
        if not isinstance(script_id, str) or not script_id.strip() or script_id != script_id.strip():
            _raise(
                SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
                "script IDs must be non-empty stable strings",
                details={"path": _REGISTRY_PATH},
            )
        if not isinstance(entry, Mapping):
            _raise(
                SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
                "script registry entry must be a mapping",
                details={"scriptId": script_id},
            )
        purpose = entry.get("purpose")
        if purpose not in ("transform", "predicate"):
            _raise(
                SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
                "script purpose must be transform or predicate",
                details={"scriptId": script_id},
            )
        expected = {"file", "entrypoint", "purpose", "inputSchema"}
        if purpose == "transform":
            expected.add("outputSchema")
        elif "outputSchema" in entry:
            _raise(
                SkillImportErrorCode.SCRIPT_CONTRACT_INVALID,
                "predicate scripts must not declare outputSchema",
                details={"scriptId": script_id},
            )
        missing = sorted(field for field in expected if field not in entry)
        unknown = sorted(str(field) for field in entry if field not in expected)
        if missing or unknown:
            _raise(
                SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
                "script registry entry has missing or unknown fields",
                details={
                    "scriptId": script_id,
                    "missing": missing,
                    "unknown": unknown,
                },
            )
        file_value = entry["file"]
        file_path = _check_relative_path(
            file_value,
            code=SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
            field=f"scripts.{script_id}.file",
        )
        if not file_path.startswith("scripts/") or not file_path.endswith(".py"):
            _raise(
                SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
                "script file must be a .py file under scripts/",
                details={"scriptId": script_id, "file": file_path},
            )
        if file_path not in files:
            _raise(
                SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
                "script file is not present in the package snapshot",
                details={"scriptId": script_id, "file": file_path},
            )
        entrypoint = entry["entrypoint"]
        if not isinstance(entrypoint, str) or not entrypoint:
            _raise(
                SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
                "script entrypoint must be a non-empty string",
                details={"scriptId": script_id},
            )
        tree = _parse_python_file(files[file_path], path=file_path, script_id=script_id)
        scanner = _TopLevelBindingScan(entrypoint)
        scanner.visit(tree)
        bindings = scanner.bindings
        if not bindings:
            _raise(
                SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
                "script entrypoint must be a top-level function definition",
                details={
                    "scriptId": script_id,
                    "file": file_path,
                    "entrypoint": entrypoint,
                },
            )
        if len(bindings) != 1:
            _raise(
                SkillImportErrorCode.SCRIPT_CONTRACT_INVALID,
                "script entrypoint must be uniquely bound at module top level",
                details={
                    "scriptId": script_id,
                    "file": file_path,
                    "entrypoint": entrypoint,
                    "bindings": [kind for kind, _line in bindings],
                },
            )
        if bindings[0][0] != "sync-function":
            _raise(
                SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
                "script entrypoint must be a top-level synchronous function definition",
                details={
                    "scriptId": script_id,
                    "file": file_path,
                    "entrypoint": entrypoint,
                    "binding": bindings[0][0],
                },
            )
        input_schema = _registry_schema_path(
            entry["inputSchema"],
            files=files,
            schemas=schemas,
            script_id=script_id,
            field="inputSchema",
        )
        output_schema: str | None = None
        if purpose == "transform":
            output_schema = _registry_schema_path(
                entry["outputSchema"],
                files=files,
                schemas=schemas,
                script_id=script_id,
                field="outputSchema",
            )
        if purpose == "predicate":
            _check_predicate_input_schema(
                schemas[input_schema], script_id=script_id, path=input_schema
            )
        entries.append(
            ScriptEntry(
                script_id=script_id,
                file=file_path,
                entrypoint=entrypoint,
                purpose=purpose,
                input_schema=input_schema,
                output_schema=output_schema,
            )
        )
    return tuple(sorted(entries, key=lambda entry: entry.script_id))


def _binding_names(target: ast.expr) -> list[str]:
    """收集赋值/for/with 目标中直接绑定的名字。"""
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, (ast.Tuple, ast.List)):
        names: list[str] = []
        for element in target.elts:
            names.extend(_binding_names(element))
        return names
    if isinstance(target, ast.Starred):
        return _binding_names(target.value)
    return []


class _TopLevelBindingScan(ast.NodeVisitor):
    """收集模块顶层对目标 name 的绑定，不进入嵌套函数/类/lambda 作用域。"""

    def __init__(self, target: str) -> None:
        self.target = target
        self.bindings: list[tuple[str, int]] = []

    def _bind(self, kind: str, node: ast.AST) -> None:
        self.bindings.append((kind, getattr(node, "lineno", 0)))

    def _visit_arguments(self, arguments: ast.arguments) -> None:
        """访问 def/lambda 头部在定义时求值的表达式（不含函数体）。"""
        for default in arguments.defaults:
            self.visit(default)
        for default in arguments.kw_defaults:
            if default is not None:
                self.visit(default)
        all_arguments = (
            arguments.posonlyargs
            + arguments.args
            + arguments.kwonlyargs
            + ([arguments.vararg] if arguments.vararg else [])
            + ([arguments.kwarg] if arguments.kwarg else [])
        )
        for argument in all_arguments:
            if argument.annotation is not None:
                self.visit(argument.annotation)

    def _visit_function_header(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> None:
        for decorator in node.decorator_list:
            self.visit(decorator)
        self._visit_arguments(node.args)
        if node.returns is not None:
            self.visit(node.returns)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        if node.name == self.target:
            self._bind("sync-function", node)
        # 函数体是局部作用域；头部表达式仍在模块作用域求值。
        self._visit_function_header(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        if node.name == self.target:
            self._bind("async-function", node)
        self._visit_function_header(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        if node.name == self.target:
            self._bind("class", node)
        for decorator in node.decorator_list:
            self.visit(decorator)
        for base in node.bases:
            self.visit(base)
        for keyword in node.keywords:
            self.visit(keyword.value)
        # 类体是独立作用域，不产生模块顶层绑定。

    def visit_Lambda(self, node: ast.Lambda) -> None:
        # lambda 体是独立作用域；默认参数/注解在模块作用域求值。
        self._visit_arguments(node.args)

    def visit_Assign(self, node: ast.Assign) -> None:
        for target in node.targets:
            for name in _binding_names(target):
                if name == self.target:
                    self._bind("assign", node)
        self.visit(node.value)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        for name in _binding_names(node.target):
            if name == self.target:
                self._bind("annotated-assign", node)
        if node.value is not None:
            self.visit(node.value)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        for name in _binding_names(node.target):
            if name == self.target:
                self._bind("augmented-assign", node)
        self.visit(node.value)

    def visit_Delete(self, node: ast.Delete) -> None:
        for target in node.targets:
            for name in _binding_names(target):
                if name == self.target:
                    self._bind("delete", node)

    def visit_For(self, node: ast.For) -> None:
        for name in _binding_names(node.target):
            if name == self.target:
                self._bind("for-target", node)
        self.generic_visit(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        for name in _binding_names(node.target):
            if name == self.target:
                self._bind("for-target", node)
        self.generic_visit(node)

    def visit_With(self, node: ast.With) -> None:
        for item in node.items:
            if item.optional_vars is not None:
                for name in _binding_names(item.optional_vars):
                    if name == self.target:
                        self._bind("with-target", node)
        self.generic_visit(node)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        for item in node.items:
            if item.optional_vars is not None:
                for name in _binding_names(item.optional_vars):
                    if name == self.target:
                        self._bind("with-target", node)
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.name == self.target:
            self._bind("except-target", node)
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            bound = alias.asname or alias.name.split(".", 1)[0]
            if bound == self.target:
                self._bind("import", node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            bound = alias.asname or alias.name
            if bound == self.target:
                self._bind("import-from", node)

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        for name in _binding_names(node.target):
            if name == self.target:
                self._bind("named-expression", node)
        self.visit(node.value)

    def visit_MatchAs(self, node: ast.MatchAs) -> None:
        if node.name == self.target:
            self._bind("match-capture", node)
        self.generic_visit(node)

    def visit_MatchStar(self, node: ast.MatchStar) -> None:
        if node.name == self.target:
            self._bind("match-capture", node)

    def visit_MatchMapping(self, node: ast.MatchMapping) -> None:
        if node.rest == self.target:
            self._bind("match-capture", node)
        self.generic_visit(node)


def _parse_python_file(data: bytes, *, path: str, script_id: str) -> ast.Module:
    try:
        return ast.parse(data, filename=path)
    except (SyntaxError, ValueError):
        _raise(
            SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
            "script file is not valid Python source",
            details={"scriptId": script_id, "file": path},
        )
    raise AssertionError("unreachable")  # pragma: no cover


def _registry_schema_path(
    value: object,
    *,
    files: Mapping[str, bytes],
    schemas: Mapping[str, Mapping[str, Any]],
    script_id: str,
    field: str,
) -> str:
    if not isinstance(value, str):
        _raise(
            SkillImportErrorCode.SCRIPT_CONTRACT_INVALID,
            "script schema reference must be a package relative string",
            details={"scriptId": script_id, "field": field},
        )
    path = _check_relative_path(
        value,
        code=SkillImportErrorCode.SCRIPT_CONTRACT_INVALID,
        field=f"scripts.{script_id}.{field}",
    )
    if path not in schemas:
        _raise(
            SkillImportErrorCode.SCRIPT_CONTRACT_INVALID,
            "script schema reference must point to a validated package schema",
            details={"scriptId": script_id, "field": field, "path": path},
        )
    if not path.startswith("schemas/"):
        _raise(
            SkillImportErrorCode.SCRIPT_CONTRACT_INVALID,
            "script schema references must live under schemas/",
            details={"scriptId": script_id, "field": field, "path": path},
        )
    if path not in files:  # pragma: no cover - schemas 必然来自 files
        _raise(
            SkillImportErrorCode.SCRIPT_CONTRACT_INVALID,
            "script schema file is not present in the package snapshot",
            details={"scriptId": script_id, "field": field, "path": path},
        )
    return path


def _resolve_local_ref(root: Mapping[str, Any], ref: object) -> object:
    """解析同一文档内的 ``#`` / ``#/pointer`` / ``#anchor`` 引用。

    外部引用已由 :func:`check_offline_schema_refs` 拒绝；本函数只为
    Predicate inputSchema 的静态判断求值已通过离线闭包的本地引用。
    无法解析时返回 :data:`_MISSING`，调用方按 fail-closed 处理。
    """
    if not isinstance(ref, str) or not ref.startswith("#"):
        return _MISSING
    fragment = urllib.parse.unquote(ref[1:])
    if fragment == "":
        return root
    if fragment.startswith("/"):
        current: object = root
        for token in fragment[1:].split("/"):
            token = token.replace("~1", "/").replace("~0", "~")
            if isinstance(current, Mapping):
                if token not in current:
                    return _MISSING
                current = current[token]
            elif isinstance(current, list):
                try:
                    index = int(token)
                except ValueError:
                    return _MISSING
                if index < 0 or index >= len(current):
                    return _MISSING
                current = current[index]
            else:
                return _MISSING
        return current
    stack: list[object] = [root]
    seen: set[int] = set()
    while stack:
        node = stack.pop()
        if isinstance(node, Mapping):
            identity = id(node)
            if identity in seen:
                continue
            seen.add(identity)
            if (
                node.get("$anchor") == fragment
                or node.get("$dynamicAnchor") == fragment
            ):
                return node
            stack.extend(node.values())
        elif isinstance(node, list):
            identity = id(node)
            if identity in seen:
                continue
            seen.add(identity)
            stack.extend(node)
    return _MISSING


def _deref(schema: object, root: Mapping[str, Any]) -> object:
    """迭代解析本地 ``$ref`` 链；环或不可解析返回 :data:`_MISSING`。"""
    current = schema
    seen: set[int] = set()
    while isinstance(current, Mapping) and "$ref" in current:
        target = _resolve_local_ref(root, current.get("$ref"))
        if target is _MISSING:
            return _MISSING
        identity = id(target)
        if identity in seen:
            return _MISSING
        seen.add(identity)
        current = target
    return current


def _type_includes(type_value: object, expected: str) -> bool:
    if isinstance(type_value, str):
        return type_value == expected
    if isinstance(type_value, list):
        return expected in type_value
    return False


def _schema_allows_type(schema: object, root: Mapping[str, Any], expected: str) -> bool:
    """判断 Schema（可含本地 ``$ref``）是否明确允许 ``expected`` 类型。"""
    if not isinstance(schema, Mapping):
        return False
    if "$ref" in schema:
        target = _deref(schema, root)
        if target is _MISSING or not isinstance(target, Mapping):
            return False
        if not _type_includes(target.get("type"), expected):
            return False
        # Draft 2020-12 允许 $ref 与同级关键字共同约束；同级 type 不得冲突。
        sibling_type = schema.get("type")
        return sibling_type is None or _type_includes(sibling_type, expected)
    return _type_includes(schema.get("type"), expected)


def _allows_object_type(type_value: object) -> bool:
    """未声明 type 的 Schema 允许任意 JSON 值，因此也允许 object。"""
    if type_value is None:
        return True
    return _type_includes(type_value, "object")


def _schema_allows_object(schema: object, root: Mapping[str, Any]) -> bool:
    """判断 Schema（可含本地 ``$ref``）是否明确允许 JSON Object。"""
    if not isinstance(schema, Mapping):
        return False
    if "$ref" in schema:
        target = _deref(schema, root)
        if target is _MISSING or not isinstance(target, Mapping):
            return False
        if not _allows_object_type(target.get("type")):
            return False
        return _allows_object_type(schema.get("type"))
    return _allows_object_type(schema.get("type"))


def _has_refs_projection(schema: object, root: Mapping[str, Any]) -> bool:
    """``{refs: string[]}`` 形状：object 且 ``refs`` 为 string 数组。"""
    resolved = _deref(schema, root)
    if resolved is _MISSING or not isinstance(resolved, Mapping):
        return False
    if not _schema_allows_object(schema, root):
        return False
    properties = resolved.get("properties")
    if not isinstance(properties, Mapping) or "refs" not in properties:
        return False
    refs_schema = properties["refs"]
    if not _schema_allows_type(refs_schema, root, "array"):
        return False
    refs_resolved = _deref(refs_schema, root)
    if not isinstance(refs_resolved, Mapping):
        return False
    items = refs_resolved.get("items")
    return _schema_allows_type(items, root, "string")


def _evidence_projection_is_supported(
    schema: object, root: Mapping[str, Any]
) -> bool:
    """Evidence projection 必须是 ``{parameterName: {refs: string[]}}``。

    Evidence 固定为对象；参数名可以来自 ``properties`` 或
    ``additionalProperties``。每个参数值必须是对象并声明 ``refs`` 为
    string 数组。空 ``{}``、``type: object`` 之类无法证明 projection 的
    Schema 一律拒绝。
    """
    if not _schema_allows_object(schema, root):
        return False
    resolved = _deref(schema, root)
    if resolved is _MISSING or not isinstance(resolved, Mapping):
        return False
    properties = resolved.get("properties")
    if isinstance(properties, Mapping) and properties:
        return all(
            _has_refs_projection(value, root) for value in properties.values()
        )
    additional = resolved.get("additionalProperties")
    if isinstance(additional, Mapping):
        return _has_refs_projection(additional, root)
    return False


def _check_predicate_input_schema(
    schema: Mapping[str, Any], *, script_id: str, path: str
) -> None:
    """Predicate inputSchema 必须覆盖 Host 注入的 Evidence projection。

    支持的静态 Schema 子集仅限 ``type`` / ``properties`` /
    ``additionalProperties`` / 本地 ``$ref``（``#``、``#/...``、``#anchor``）。
    ``allOf`` / ``oneOf`` / ``anyOf`` 不做组合展开，按 fail-closed 拒绝。
    """
    if not _schema_allows_object(schema, schema):
        _raise(
            SkillImportErrorCode.SCRIPT_CONTRACT_INVALID,
            "predicate inputSchema must describe an object",
            details={"scriptId": script_id, "path": path},
        )
    resolved = _deref(schema, schema)
    if resolved is _MISSING or not isinstance(resolved, Mapping):
        _raise(
            SkillImportErrorCode.SCRIPT_CONTRACT_INVALID,
            "predicate inputSchema must be statically resolvable",
            details={"scriptId": script_id, "path": path},
        )
    properties = resolved.get("properties")
    if not isinstance(properties, Mapping) or "evidence" not in properties:
        _raise(
            SkillImportErrorCode.SCRIPT_CONTRACT_INVALID,
            "predicate inputSchema must declare the evidence property",
            details={"scriptId": script_id, "path": path},
        )
    business_parameters = [name for name in properties if name != "evidence"]
    if not business_parameters:
        _raise(
            SkillImportErrorCode.SCRIPT_CONTRACT_INVALID,
            "predicate inputSchema must declare at least one business parameter",
            details={"scriptId": script_id, "path": path},
        )
    if not _evidence_projection_is_supported(properties["evidence"], schema):
        _raise(
            SkillImportErrorCode.SCRIPT_CONTRACT_INVALID,
            "predicate evidence must describe the fixed "
            "{parameter: {refs: string[]}} projection; supported subset is "
            "type/properties/additionalProperties/local $ref",
            details={"scriptId": script_id, "path": path},
        )
