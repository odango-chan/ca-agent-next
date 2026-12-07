"""SR-005 进程内不可变 SkillCatalog（本仓 Skill 链路阶段）。

本模块只接收 SR-004 已经验证过的 :class:`SkillImportCandidate`，在内存中
构造不可变 Catalog generation，并在整批校验通过后原子激活。它不读取宿主
文件系统、不调用 Importer、Compiler 或子进程，也不解析 CEL / when 程序；
这些仍属于 SR-004 / SR-013 / SR-006 的范围。

设计依据：

- ``docs/SR/SR-005-技能目录与条件程序消费.md`` §2、§3、§4、§5
  （AC-005-01/03/04/06）与 §5.1；
- ``docs/设计说明书/F02-Skill管理与选择/Skill管理与选择设计说明书.md``
  §5（Catalog 生命周期、不可变快照、generation、Invocation pinning）；
- ``docs/SR/SR-004-已发布技能包导入.md`` 与 ``skills/importer.py`` 中
  :class:`SkillImportCandidate` / :class:`PackageSnapshot` /
  :class:`ScriptEntry` 的真实字段。

实现选择：

- :meth:`SkillCatalog.activate` 明确**拒绝空批次**
  （``CATALOG_BATCH_EMPTY``）。Catalog 的激活入口只服务显式 Skill
  import/update；空批次不是一次更新，若允许会让 generation 无意义递增并
  让“激活成功”失去可审计语义。
- 只接受精确的 :class:`SkillImportCandidate`（包括拒绝其子类）和精确的
  :class:`PackageSnapshot`。当前阶段没有正式的 1.6.0 Assurance Artifact，
  ``has_assurance=True``、未知 Artifact/Capability 字段一律拒绝，不做
  Schema-only 降级，也不回退旧 compiler。
- 激活驻留时复制 candidate 顶层字段以及 ``scripts`` / ``resources`` 中的
  dataclass 和 ``metadata`` tuple；源 candidate 此后被篡改不会改变已驻留
  快照。``get()`` 返回的 frozen dataclass 仍可能被 Python 的
  ``object.__setattr__`` 改写，Catalog 的不可变性承诺覆盖代际/映射与源对象
  隔离，而不是阻止持有者绕过 Python 的 frozen 限制。
- 校验只看 candidate 与已驻留的内存 snapshot；``PackageSnapshot`` 是导入时
  建立的只读字节快照，不表示宿主路径，因此本模块不会触碰符号链接或任何
  文件系统条目。
"""

from __future__ import annotations

import posixpath
import re
import threading
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, fields, replace
from types import MappingProxyType
from typing import Any

from ruamel.yaml import YAML

from .importer import (
    _load_yaml as _load_importer_yaml,
    _split_front_matter,
    _validate_front_matter as _validate_importer_front_matter,
    SYSTEM_CAPABILITY_RESOURCE_READ,
    SYSTEM_CAPABILITY_SCRIPT_EXECUTE,
    PackageSnapshot,
    ResourceEntry,
    ScriptEntry,
    SkillImportCandidate,
    SkillImportError,
    SkillImportErrorCode,
    media_type_for_path,
)

__all__ = [
    "CATALOG_ERROR_CODES",
    "CatalogError",
    "CatalogErrorCode",
    "CatalogGeneration",
    "SkillCatalog",
]


class CatalogErrorCode:
    """SkillCatalog 的固定错误码（稳定机器接口，只作为字符串常量集合）。"""

    BATCH_EMPTY = "CATALOG_BATCH_EMPTY"
    BATCH_INVALID = "CATALOG_BATCH_INVALID"
    CANDIDATE_INVALID = "CATALOG_CANDIDATE_INVALID"
    DUPLICATE_SKILL_ID = "CATALOG_DUPLICATE_SKILL_ID"
    GENERATION_INVALID = "CATALOG_GENERATION_INVALID"
    GENERATION_MISMATCH = "CATALOG_GENERATION_MISMATCH"
    SKILL_NOT_FOUND = "CATALOG_SKILL_NOT_FOUND"


CATALOG_ERROR_CODES = frozenset(
    value
    for name, value in vars(CatalogErrorCode).items()
    if name.isupper() and isinstance(value, str)
)


class CatalogError(Exception):
    """SkillCatalog 的唯一公开失败类型。

    ``code`` 是 :class:`CatalogErrorCode` 中的常量；``message`` 只用于诊断；
    ``details`` 只包含安全的结构化上下文（Skill ID、相对路径、字段名、
    数量等），不包含原始异常文本或绝对宿主路径。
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
        return f"CatalogError(code={self.code!r}, message={self.message!r})"


def _raise(
    code: str,
    message: str,
    *,
    details: Mapping[str, Any] | None = None,
) -> None:
    raise CatalogError(code, message, details=details)


#: ``SkillImportCandidate`` 的全部 dataclass 字段；实例 ``__dict__`` 的键
#: 必须严格等于该集合。这样 ``object.__setattr__`` 注入的旧 Artifact、
#: requestSchema root、capabilityBindings 等未知属性会被拒绝，而不是被
#: Catalog 静默忽略。
_CANDIDATE_FIELD_NAMES = frozenset(field.name for field in fields(SkillImportCandidate))

_MANIFEST_PATH = "scripts/manifest.yaml"
_SKILL_MD_PATH = "SKILL.md"

_ALLOWED_SYSTEM_CAPABILITIES = frozenset(
    (SYSTEM_CAPABILITY_RESOURCE_READ, SYSTEM_CAPABILITY_SCRIPT_EXECUTE)
)
_SCRIPT_PURPOSES = frozenset(("transform", "predicate"))
_SKILL_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

#: 仅 :class:`SkillCatalog` 可创建 CatalogGeneration 的模块私有令牌。
_GENERATION_TOKEN = object()


def _safe_type_name(value: object) -> str:
    """返回对象的类型名，不信任恶意 metaclass 的 ``__name__``。"""
    try:
        name = type(value).__name__
    except Exception:  # noqa: BLE001 - 诊断字段不能成为第二个失败点
        return "<unknown>"
    return name if type(name) is str else "<unknown>"


def _safe_skill_id(candidate: object) -> str | None:
    value = getattr(candidate, "skill_id", None)
    return value if type(value) is str else None


def _check_relative_snapshot_path(
    path: object,
    *,
    field: str,
    snapshot: PackageSnapshot,
    required_prefix: str | None = None,
    required_suffix: str | None = None,
) -> str:
    """校验包根相对路径并确认它存在于内存 snapshot。

    与 Importer 已建立的 snapshot 语义一致：POSIX 相对路径、无 NUL /
    反斜杠 / 绝对路径、``posixpath.normpath`` 后不变、无空段 / ``.`` /
    ``..``。snapshot 只保存文件字节，不保存链接元数据，因此这里不需要也
    不能解析符号链接。
    """
    if type(path) is not str or path == "":
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate script path must be a non-empty string",
            details={"field": field},
        )
    if "\x00" in path:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate script path contains NUL",
            details={"field": field},
        )
    if "\\" in path:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate script path must use forward slashes",
            details={"field": field, "path": path},
        )
    if path.startswith("/"):
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate script path must be relative to the package root",
            details={"field": field, "path": path},
        )
    if path != posixpath.normpath(path):
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate script path is not normalized",
            details={"field": field, "path": path},
        )
    if any(part in ("", ".", "..") for part in path.split("/")):
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate script path escapes the package root",
            details={"field": field, "path": path},
        )
    if required_prefix is not None and not path.startswith(required_prefix):
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate script path is outside the required package directory",
            details={"field": field, "path": path},
        )
    if required_suffix is not None and not path.endswith(required_suffix):
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate script path has an unsupported file extension",
            details={"field": field, "path": path},
        )
    if path not in snapshot:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate references a path that is not present in the package snapshot",
            details={"field": field, "path": path},
        )
    return path


def _check_candidate_identity(candidate: object) -> None:
    """校验 candidate 的类型、实例字段集合与 Skill ID。"""
    if type(candidate) is not SkillImportCandidate:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "catalog activation only accepts SkillImportCandidate instances",
            details={"reason": "candidate-type"},
        )
    skill_id = _safe_skill_id(candidate)
    try:
        raw_fields = vars(candidate)
    except TypeError:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate has no inspectable instance field mapping",
            details={"reason": "candidate-fields"},
        )
    if type(raw_fields) is not dict:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate instance field mapping must be a plain dict",
            details={"reason": "candidate-fields"},
        )
    actual_fields = list(raw_fields)
    string_fields = {name for name in actual_fields if type(name) is str}
    non_string_types = sorted(
        _safe_type_name(name) for name in actual_fields if type(name) is not str
    )
    unknown = string_fields - _CANDIDATE_FIELD_NAMES
    missing = _CANDIDATE_FIELD_NAMES - string_fields
    if non_string_types or unknown or missing:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate instance fields do not match the supported dataclass fields",
            details={
                "skillId": skill_id,
                "unknown": sorted(unknown),
                "missing": sorted(missing),
                "nonStringFieldTypes": non_string_types,
            },
        )


def _copy_for_residency(candidate: SkillImportCandidate) -> SkillImportCandidate:
    """复制 candidate 顶层与嵌套 dataclass，避免源对象共享可变条目。

    顶层字符串不可变；``scripts`` / ``resources`` 元组里的 dataclass 是
    frozen dataclass，但 ``object.__setattr__`` 仍可改写，因此逐项 ``replace``
    复制。``PackageSnapshot`` 也重新构造为独立副本，避免源 candidate 的
    snapshot 对象被 ``object.__setattr__`` 替换后影响驻留内容。``metadata``
    重建 tuple。格式非法的容器保持原样，由后续校验拒绝。

    边界：本复制对抗正常 API 与源对象篡改，不承诺对抗持有驻留对象的恶意
    代码（Python ``object.__setattr__`` 可绕过 frozen）。
    """
    scripts = candidate.scripts
    if type(scripts) is tuple:
        scripts = tuple(
            replace(entry) if type(entry) is ScriptEntry else entry
            for entry in scripts
        )
    resources = candidate.resources
    if type(resources) is tuple:
        resources = tuple(
            replace(entry) if type(entry) is ResourceEntry else entry
            for entry in resources
        )
    metadata = candidate.metadata
    if type(metadata) is tuple:
        metadata = tuple(
            tuple(pair) if type(pair) is tuple else pair
            for pair in metadata
        )
    allowed_tools = candidate.allowed_tools
    if type(allowed_tools) is tuple:
        allowed_tools = tuple(allowed_tools)
    capabilities = candidate.exposed_system_capabilities
    if type(capabilities) is tuple:
        capabilities = tuple(capabilities)
    snapshot = candidate.snapshot
    if type(snapshot) is PackageSnapshot:
        snapshot = PackageSnapshot(snapshot._files)
    return replace(
        candidate,
        snapshot=snapshot,
        scripts=scripts,
        resources=resources,
        metadata=metadata,
        allowed_tools=allowed_tools,
        exposed_system_capabilities=capabilities,
    )


def _validate_metadata(candidate: SkillImportCandidate, *, skill_id: str) -> None:
    metadata = candidate.metadata
    if type(metadata) is not tuple:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate metadata must be a tuple of string pairs",
            details={"skillId": skill_id, "reason": "metadata-type"},
        )
    for pair in metadata:
        if (
            type(pair) is not tuple
            or len(pair) != 2
            or not all(type(item) is str for item in pair)
        ):
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "candidate metadata entries must be string pairs",
                details={"skillId": skill_id, "reason": "metadata-entry"},
            )


def _validate_allowed_tools(candidate: SkillImportCandidate, *, skill_id: str) -> None:
    allowed_tools = candidate.allowed_tools
    if type(allowed_tools) is not tuple or not all(
        type(item) is str for item in allowed_tools
    ):
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate allowed tools must be a tuple of strings",
            details={"skillId": skill_id, "reason": "allowed-tools-type"},
        )


def _candidate_from_assurance(assurance: object) -> SkillImportCandidate:
    """从 Assurance 投影重建 candidate，并把它固定为 ``has_assurance=True``。

    投影在导入期已用同一份 ``source_snapshot`` 验证过；这里只从该快照重建
    candidate，避免"投影一套字节、驻留另一套字节"。
    """
    original = getattr(assurance, "candidate", None)
    if type(original) is not SkillImportCandidate:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "assurance projection carries no import candidate",
            details={"reason": "candidate-missing"},
        )
    return replace(original, has_assurance=True)


def _validate_candidate(
    candidate: SkillImportCandidate, *, assured: bool = False
) -> None:
    """对单个 candidate 执行全部内存校验；不读取文件系统。

    ``assured=True`` 是 D1b-2 的准入路径：它只允许 ``has_assurance is True``，
    并且仍然执行下面全部 SKILL.md / snapshot / script / resource 复核。裸
    candidate 的默认路径保持不变（仍要求 ``has_assurance is False``）。
    """
    skill_id = _safe_skill_id(candidate)
    if skill_id is None or skill_id == "" or skill_id != skill_id.strip():
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate skill ID must be a non-empty stable string",
            details={"skillId": skill_id},
        )
    if "\x00" in skill_id:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate skill ID contains NUL",
            details={"skillId": skill_id},
        )
    if len(skill_id) > 64 or _SKILL_ID_RE.fullmatch(skill_id) is None:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate skill ID must be 1-64 lowercase letters, digits or single hyphens",
            details={"skillId": skill_id, "reason": "skill-id-format"},
        )
    if (
        type(candidate.description) is not str
        or not candidate.description.strip()
        or len(candidate.description) > 1024
    ):
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate description must be a non-empty string of at most 1024 characters",
            details={"skillId": skill_id, "reason": "description"},
        )
    if candidate.license is not None and type(candidate.license) is not str:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate license must be a string or None",
            details={"skillId": skill_id, "reason": "license"},
        )
    if candidate.compatibility is not None and (
        type(candidate.compatibility) is not str
        or not 1 <= len(candidate.compatibility) <= 500
    ):
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate compatibility must be a string of 1-500 characters or None",
            details={"skillId": skill_id, "reason": "compatibility"},
        )
    _validate_metadata(candidate, skill_id=skill_id)
    _validate_allowed_tools(candidate, skill_id=skill_id)
    if candidate.has_assurance is not False and not assured:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "assurance candidates are not supported in the current catalog stage",
            details={"skillId": skill_id, "reason": "assurance"},
        )
    if assured and candidate.has_assurance is not True:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "assured activation requires a candidate marked with assurance",
            details={"skillId": skill_id, "reason": "assurance"},
        )

    snapshot = candidate.snapshot
    if type(snapshot) is not PackageSnapshot:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate snapshot must be a PackageSnapshot",
            details={"skillId": skill_id, "reason": "snapshot-type"},
        )
    if type(candidate.skill_md) is not str:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate SKILL.md content must be text",
            details={"skillId": skill_id, "reason": "skill-md-type"},
        )
    if _SKILL_MD_PATH not in snapshot:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate snapshot must contain SKILL.md",
            details={"skillId": skill_id, "path": _SKILL_MD_PATH},
        )
    try:
        snapshot_skill_md = snapshot.read_text(_SKILL_MD_PATH)
    except SkillImportError as exc:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate snapshot SKILL.md cannot be read as text",
            details={
                "skillId": skill_id,
                "path": _SKILL_MD_PATH,
                "reason": exc.code,
            },
        )
    if snapshot_skill_md != candidate.skill_md:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate SKILL.md text does not match its package snapshot",
            details={"skillId": skill_id, "path": _SKILL_MD_PATH},
        )

    _validate_front_matter_name(candidate, skill_id=skill_id)
    _validate_scripts(candidate, snapshot, skill_id=skill_id)
    _validate_resources(candidate, snapshot, skill_id=skill_id)
    _validate_capabilities(candidate, skill_id=skill_id)


def _validate_front_matter_name(
    candidate: SkillImportCandidate, *, skill_id: str
) -> None:
    """用 Importer 的权威规则复核 SKILL.md Front Matter。

    Catalog 直注路径不能只比对 ``name``：否则绕过 Importer 的 candidate
    可以携带 ``when``、未知顶层字段或与 candidate 字段不一致的元数据。
    这里复用 Importer 的同一校验函数，仅把错误映射为稳定的 Catalog 错误。
    """
    try:
        front_matter, _body = _split_front_matter(candidate.skill_md)
        document = _load_importer_yaml(
            front_matter,
            location="SKILL.md front matter",
            syntax_code=SkillImportErrorCode.FRONT_MATTER_SYNTAX,
            duplicate_code=SkillImportErrorCode.FRONT_MATTER_DUPLICATE_KEY,
            yaml=_InMemoryYAML(typ="safe"),
        )
    except SkillImportError as exc:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate SKILL.md front matter cannot be parsed",
            details={
                "skillId": skill_id,
                "reason": "front-matter",
                "importerCode": exc.code,
            },
        )
    except Exception:  # noqa: BLE001 - 统一映射为 candidate 无效
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate SKILL.md front matter cannot be parsed",
            details={"skillId": skill_id, "reason": "front-matter"},
        )
    if not isinstance(document, Mapping):
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate SKILL.md front matter must be a mapping",
            details={"skillId": skill_id, "reason": "front-matter"},
        )
    try:
        validated = _validate_importer_front_matter(document, root_name=skill_id)
    except SkillImportError as exc:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate SKILL.md front matter failed Importer validation",
            details={
                "skillId": skill_id,
                "reason": "front-matter",
                "importerCode": exc.code,
            },
        )
    expected = {
        "description": candidate.description,
        "license": candidate.license,
        "compatibility": candidate.compatibility,
        "metadata": candidate.metadata,
        "allowed_tools": candidate.allowed_tools,
    }
    for field_name, candidate_value in expected.items():
        if validated[field_name] != candidate_value:
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "candidate metadata disagrees with SKILL.md front matter",
                details={
                    "skillId": skill_id,
                    "reason": "front-matter-mismatch",
                    "field": field_name,
                },
            )


def _validate_scripts(
    candidate: SkillImportCandidate,
    snapshot: PackageSnapshot,
    *,
    skill_id: str,
) -> None:
    scripts = candidate.scripts
    if type(scripts) is not tuple:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate scripts must be a tuple",
            details={"skillId": skill_id, "reason": "scripts-type"},
        )
    entries: dict[str, ScriptEntry] = {}
    for entry in scripts:
        if type(entry) is not ScriptEntry:
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "candidate script entries must be ScriptEntry instances",
                details={"skillId": skill_id, "reason": "script-entry-type"},
            )
        script_id = entry.script_id
        if type(script_id) is not str or script_id == "" or script_id != script_id.strip():
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "candidate script ID must be a non-empty stable string",
                details={"skillId": skill_id, "scriptId": script_id},
            )
        if "\x00" in script_id:
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "candidate script ID contains NUL",
                details={"skillId": skill_id, "scriptId": script_id},
            )
        if script_id in entries:
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "candidate contains duplicate script IDs",
                details={"skillId": skill_id, "scriptId": script_id},
            )
        purpose = entry.purpose
        if type(purpose) is not str or purpose not in _SCRIPT_PURPOSES:
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "candidate script purpose must be transform or predicate",
                details={"skillId": skill_id, "scriptId": script_id},
            )
        if type(entry.entrypoint) is not str or entry.entrypoint == "":
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "candidate script entrypoint must be a non-empty string",
                details={"skillId": skill_id, "scriptId": script_id},
            )
        _check_relative_snapshot_path(
            entry.file,
            field=f"scripts.{script_id}.file",
            snapshot=snapshot,
            required_prefix="scripts/",
            required_suffix=".py",
        )
        _check_relative_snapshot_path(
            entry.input_schema,
            field=f"scripts.{script_id}.inputSchema",
            snapshot=snapshot,
            required_prefix="schemas/",
            required_suffix=".schema.yaml",
        )
        if purpose == "transform":
            _check_relative_snapshot_path(
                entry.output_schema,
                field=f"scripts.{script_id}.outputSchema",
                snapshot=snapshot,
                required_prefix="schemas/",
                required_suffix=".schema.yaml",
            )
        elif entry.output_schema is not None:
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "predicate script entries must not declare an output schema",
                details={"skillId": skill_id, "scriptId": script_id},
            )
        entries[script_id] = entry

    if _MANIFEST_PATH not in snapshot:
        if entries:
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "candidate declares scripts without a script manifest in its snapshot",
                details={"skillId": skill_id, "path": _MANIFEST_PATH},
            )
        return

    try:
        manifest_text = snapshot.read_text(_MANIFEST_PATH)
    except SkillImportError as exc:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate script manifest cannot be read as text",
            details={
                "skillId": skill_id,
                "path": _MANIFEST_PATH,
                "reason": exc.code,
            },
        )
    document = _load_manifest(manifest_text, skill_id=skill_id)
    if not isinstance(document, Mapping):
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate script manifest must be a mapping",
            details={"skillId": skill_id, "path": _MANIFEST_PATH},
        )
    unknown_top = sorted(str(key) for key in document if key != "scripts")
    if unknown_top:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate script manifest contains unknown top-level fields",
            details={
                "skillId": skill_id,
                "path": _MANIFEST_PATH,
                "fields": unknown_top,
            },
        )
    raw_scripts = document.get("scripts")
    if not isinstance(raw_scripts, Mapping):
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate script manifest must declare a scripts mapping",
            details={"skillId": skill_id, "path": _MANIFEST_PATH},
        )
    if len(raw_scripts) == 0:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate script manifest must declare a non-empty scripts mapping",
            details={"skillId": skill_id, "path": _MANIFEST_PATH},
        )
    if set(raw_scripts) != set(entries):
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate script entries do not match the script manifest",
            details={
                "skillId": skill_id,
                "path": _MANIFEST_PATH,
                "reason": "script-id-set",
            },
        )
    for script_id, entry in entries.items():
        raw_entry = raw_scripts[script_id]
        if not isinstance(raw_entry, Mapping):
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "candidate script manifest entry must be a mapping",
                details={"skillId": skill_id, "scriptId": script_id},
            )
        allowed_fields = {"file", "entrypoint", "purpose", "inputSchema"}
        if entry.purpose == "transform":
            allowed_fields.add("outputSchema")
        elif "outputSchema" in raw_entry:
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "predicate script manifest entry must not declare outputSchema",
                details={"skillId": skill_id, "scriptId": script_id},
            )
        unknown_fields = sorted(
            str(key) for key in raw_entry if key not in allowed_fields
        )
        missing_fields = sorted(allowed_fields - set(raw_entry))
        if unknown_fields or missing_fields:
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "candidate script manifest entry has unknown or missing fields",
                details={
                    "skillId": skill_id,
                    "scriptId": script_id,
                    "path": _MANIFEST_PATH,
                    "unknown": unknown_fields,
                    "missing": missing_fields,
                },
            )
        expected = {
            "file": entry.file,
            "entrypoint": entry.entrypoint,
            "purpose": entry.purpose,
            "inputSchema": entry.input_schema,
        }
        if entry.purpose == "transform":
            expected["outputSchema"] = entry.output_schema
        for field_name, expected_value in expected.items():
            if raw_entry.get(field_name) != expected_value:
                _raise(
                    CatalogErrorCode.CANDIDATE_INVALID,
                    "candidate script entry disagrees with its script manifest",
                    details={
                        "skillId": skill_id,
                        "scriptId": script_id,
                        "field": field_name,
                        "path": _MANIFEST_PATH,
                    },
                )


class _InMemoryYAML(YAML):
    """不扫描 ruamel 插件目录的 safe YAML 加载器。

    ``ruamel.yaml`` 0.18.x 的 ``YAML.__init__`` 会调用本方法并用 ``glob``
    扫描自身包目录寻找插件；Catalog 的校验只允许使用内存数据，因此覆盖
    插件发现并显式返回空列表。升级 ruamel 时需要复核该钩子仍存在，否则
    会重新引入目录扫描。
    """

    def official_plug_ins(self) -> list[str]:
        return []


def _load_manifest(text: str, *, skill_id: str) -> object:
    """解析候选内存 snapshot 中的 Script Registry（不触碰文件系统）。"""
    try:
        return _load_importer_yaml(
            text,
            location=str(_MANIFEST_PATH),
            syntax_code=SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
            duplicate_code=SkillImportErrorCode.SCRIPT_REGISTRY_INVALID,
            yaml=_InMemoryYAML(typ="safe"),
        )
    except SkillImportError as exc:
        if exc.code == SkillImportErrorCode.YAML_MERGE_KEY_UNSUPPORTED:
            message = "candidate script manifest must not use YAML merge keys"
        else:
            message = "candidate script manifest is not valid YAML 1.2"
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            message,
            details={
                "skillId": skill_id,
                "path": _MANIFEST_PATH,
                "importerCode": exc.code,
            },
        )


def _validate_resources(
    candidate: SkillImportCandidate,
    snapshot: PackageSnapshot,
    *,
    skill_id: str,
) -> None:
    resources = candidate.resources
    if type(resources) is not tuple:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate resources must be a tuple",
            details={"skillId": skill_id, "reason": "resources-type"},
        )
    expected_paths = tuple(path for path in snapshot.paths if path != _SKILL_MD_PATH)
    seen: set[str] = set()
    for resource in resources:
        if type(resource) is not ResourceEntry:
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "candidate resource entries must be ResourceEntry instances",
                details={"skillId": skill_id, "reason": "resource-entry-type"},
            )
        path = resource.path
        _check_relative_snapshot_path(
            path,
            field="resources.path",
            snapshot=snapshot,
        )
        if path == _SKILL_MD_PATH:
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "candidate resources must not include SKILL.md",
                details={"skillId": skill_id, "path": path},
            )
        if path in seen:
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "candidate resources contain a duplicate path",
                details={"skillId": skill_id, "path": path},
            )
        seen.add(path)
        try:
            actual_bytes = snapshot.read_bytes(path)
        except SkillImportError:
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "candidate resource is not present in the package snapshot",
                details={"skillId": skill_id, "path": path},
            )
        if type(resource.byte_length) is not int or resource.byte_length != len(
            actual_bytes
        ):
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "candidate resource byte length disagrees with its snapshot",
                details={"skillId": skill_id, "path": path},
            )
        if (
            type(resource.media_type) is not str
            or resource.media_type != media_type_for_path(path)
        ):
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "candidate resource media type disagrees with the shared mapping",
                details={
                    "skillId": skill_id,
                    "path": path,
                    "mediaType": resource.media_type
                    if isinstance(resource.media_type, str)
                    else None,
                },
            )
    actual_paths = tuple(resource.path for resource in resources)
    expected_set = set(expected_paths)
    actual_set = set(actual_paths)
    if actual_set != expected_set:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate resources must exactly cover the snapshot files except SKILL.md",
            details={
                "skillId": skill_id,
                "missing": sorted(expected_set - actual_set),
                "unexpected": sorted(actual_set - expected_set),
                "expectedCount": len(expected_paths),
                "actualCount": len(actual_paths),
            },
        )


def _validate_capabilities(candidate: SkillImportCandidate, *, skill_id: str) -> None:
    capabilities = candidate.exposed_system_capabilities
    if type(capabilities) is not tuple or not all(
        type(item) is str for item in capabilities
    ):
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate system capabilities must be a tuple of strings",
            details={"skillId": skill_id, "reason": "capabilities-type"},
        )
    unknown = set(capabilities) - _ALLOWED_SYSTEM_CAPABILITIES
    if unknown:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate declares unsupported system capabilities",
            details={"skillId": skill_id, "unknown": sorted(unknown)},
        )
    if SYSTEM_CAPABILITY_RESOURCE_READ not in capabilities:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate must retain the resource read system capability",
            details={"skillId": skill_id, "reason": "capabilities"},
        )
    has_scripts = bool(candidate.scripts)
    has_script_capability = SYSTEM_CAPABILITY_SCRIPT_EXECUTE in capabilities
    if has_scripts is not has_script_capability:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate script execution capability disagrees with its script registry",
            details={"skillId": skill_id, "reason": "capabilities"},
        )


def _materialize_batch(candidates: object) -> tuple[SkillImportCandidate, ...]:
    """把任意 iterable 物化为 tuple；失败只抛 CatalogError。"""
    if isinstance(candidates, (str, bytes, bytearray)):
        _raise(
            CatalogErrorCode.BATCH_INVALID,
            "candidate batch must be an iterable of SkillImportCandidate values",
            details={"reason": "batch-type"},
        )
    try:
        batch = tuple(candidates)  # type: ignore[arg-type]
    except TypeError:
        _raise(
            CatalogErrorCode.BATCH_INVALID,
            "candidate batch is not iterable",
            details={"reason": "batch-type"},
        )
    except Exception as exc:  # noqa: BLE001 - 迭代器异常也必须是稳定 CatalogError
        _raise(
            CatalogErrorCode.BATCH_INVALID,
            "candidate batch iteration failed",
            details={"reason": _safe_type_name(exc)},
        )
    if not batch:
        _raise(
            CatalogErrorCode.BATCH_EMPTY,
            "catalog activation requires at least one candidate",
            details={"reason": "empty-batch"},
        )
    return batch


def _validate_snapshot_storage(
    snapshot: PackageSnapshot,
    *,
    skill_id: str | None,
) -> None:
    """在任何生成/比较之前校验 snapshot 只含精确 ``str`` 键。

    ``PackageSnapshot`` 正常构造时已把键规范化为内建 ``str``；但 frozen
    对象仍可被 ``object.__setattr__`` 替换 ``_files``。Catalog 不能信任
    这种替换，必须在复制/成员查找前拒绝非 ``MappingProxyType`` 容器或
    非精确 ``str`` 键，避免恶意 ``__eq__``/``__iter__`` 泄漏。
    """
    try:
        files = snapshot._files
    except Exception as exc:  # noqa: BLE001 - 属性访问失败也必须是 CatalogError
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate snapshot storage cannot be read",
            details={"skillId": skill_id, "reason": _safe_type_name(exc)},
        )
    if type(files) is not MappingProxyType:
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate snapshot storage must be an immutable mapping",
            details={"skillId": skill_id, "reason": "snapshot-storage"},
        )
    try:
        keys = list(files)
    except Exception as exc:  # noqa: BLE001 - 迭代失败也必须是 CatalogError
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate snapshot storage cannot be enumerated",
            details={"skillId": skill_id, "reason": _safe_type_name(exc)},
        )
    if any(type(key) is not str for key in keys):
        _raise(
            CatalogErrorCode.CANDIDATE_INVALID,
            "candidate snapshot keys must be exact strings",
            details={"skillId": skill_id, "reason": "snapshot-key-type"},
        )


def _validate_batch(
    batch: tuple[SkillImportCandidate, ...],
) -> dict[str, SkillImportCandidate]:
    """整批校验并返回可驻留的 candidate 副本；任一失败不产生部分结果。"""
    validated: dict[str, SkillImportCandidate] = {}
    for candidate in batch:
        _check_candidate_identity(candidate)
        snapshot = candidate.snapshot
        if type(snapshot) is PackageSnapshot:
            _validate_snapshot_storage(
                snapshot,
                skill_id=_safe_skill_id(candidate),
            )
        # 先冻结实例字段副本，避免调用方在后续校验/驻留期间通过
        # object.__setattr__ 改写 Catalog 已持有的 candidate。
        try:
            frozen = _copy_for_residency(candidate)
        except Exception as exc:  # noqa: BLE001 - 复制/存储失败统一归一化
            _raise(
                CatalogErrorCode.CANDIDATE_INVALID,
                "candidate cannot be copied for catalog residency",
                details={"reason": _safe_type_name(exc)},
            )
        if type(frozen.snapshot) is PackageSnapshot:
            _validate_snapshot_storage(
                frozen.snapshot,
                skill_id=_safe_skill_id(frozen),
            )
        _validate_candidate(frozen)
        skill_id = frozen.skill_id
        if skill_id in validated:
            _raise(
                CatalogErrorCode.DUPLICATE_SKILL_ID,
                "catalog activation batch contains a duplicate skill ID",
                details={"skillId": skill_id},
            )
        validated[skill_id] = frozen
    return validated


@dataclass(frozen=True, slots=True, init=False)
class CatalogGeneration:
    """一个不可变 Catalog 快照。

    ``skills`` 以 :class:`types.MappingProxyType` 暴露；快照构造后不再改变。
    构造受模块私有 ``_GENERATION_TOKEN`` 门控，作为**正常 API 的构造守卫**
    （不是安全边界；可导入的 token 或 ``object.__new__`` 可被蓄意代码绕过）。
    :class:`SkillCatalog` 是唯一权威代际来源；调用方必须通过 ``current`` /
    ``pin()`` 获取权威快照，不能自行伪造 generation 号，也不应把本门控当作
    跨信任域的安全控制。
    """

    generation: int
    skills: Mapping[str, SkillImportCandidate]
    assurances: Mapping[str, object] = field(default_factory=dict)

    def __init__(
        self,
        generation: int,
        skills: Mapping[str, SkillImportCandidate],
        *,
        assurances: Mapping[str, object] | None = None,
        _token: object | None = None,
    ) -> None:
        if _token is not _GENERATION_TOKEN:
            _raise(
                CatalogErrorCode.GENERATION_INVALID,
                "catalog generations can only be created by SkillCatalog.activate",
                details={"field": "generation"},
            )
        if isinstance(generation, bool) or not isinstance(generation, int):
            _raise(
                CatalogErrorCode.GENERATION_INVALID,
                "catalog generation must be an integer",
                details={"field": "generation"},
            )
        if generation < 0:
            _raise(
                CatalogErrorCode.GENERATION_INVALID,
                "catalog generation must not be negative",
                details={"field": "generation"},
            )
        if not isinstance(skills, Mapping):
            _raise(
                CatalogErrorCode.GENERATION_INVALID,
                "catalog generation skills must be a mapping",
                details={"field": "skills"},
            )
        copied: dict[str, SkillImportCandidate] = {}
        for skill_id, candidate in skills.items():
            if not isinstance(skill_id, str) or skill_id == "":
                _raise(
                    CatalogErrorCode.GENERATION_INVALID,
                    "catalog generation skill IDs must be non-empty strings",
                    details={"field": "skills"},
                )
            if type(candidate) is not SkillImportCandidate:
                _raise(
                    CatalogErrorCode.GENERATION_INVALID,
                    "catalog generation may only contain SkillImportCandidate values",
                    details={"skillId": skill_id, "field": "skills"},
                )
            copied[skill_id] = candidate
        copied_assurances: dict[str, object] = {}
        for skill_id, assurance in (assurances or {}).items():
            if type(skill_id) is not str or skill_id == "":
                _raise(
                    CatalogErrorCode.GENERATION_INVALID,
                    "catalog generation assurance keys must be non-empty strings",
                    details={"field": "assurances"},
                )
            if skill_id not in copied:
                _raise(
                    CatalogErrorCode.GENERATION_INVALID,
                    "catalog generation assurance has no matching Skill",
                    details={"skillId": skill_id, "field": "assurances"},
                )
            copied_assurances[skill_id] = assurance
        object.__setattr__(self, "generation", generation)
        object.__setattr__(self, "skills", MappingProxyType(copied))
        object.__setattr__(
            self, "assurances", MappingProxyType(copied_assurances)
        )

    def get(self, skill_id: str) -> SkillImportCandidate:
        """返回该代际中的 candidate；不存在时抛 ``CATALOG_SKILL_NOT_FOUND``。"""
        if type(skill_id) is not str or skill_id not in self.skills:
            _raise(
                CatalogErrorCode.SKILL_NOT_FOUND,
                "skill ID is not present in this catalog generation",
                details={"skillId": skill_id if type(skill_id) is str else None},
            )
        return self.skills[skill_id]

    def skill_ids(self) -> tuple[str, ...]:
        """返回该代际可见 Skill ID 的稳定排序元组。"""
        return tuple(sorted(self.skills))

    def __contains__(self, skill_id: object) -> bool:
        return type(skill_id) is str and skill_id in self.skills

    def __len__(self) -> int:
        return len(self.skills)


class SkillCatalog:
    """Host / Core-owned 的进程内 Skill Catalog。

    当前代际的引用由 ``threading.RLock`` 保护；:class:`CatalogGeneration`
    本身不可变，因此调用方可在无锁情况下安全读取已取得的代际快照。
    """

    __slots__ = ("_lock", "_current")

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._current = CatalogGeneration(0, {}, _token=_GENERATION_TOKEN)

    @property
    def current(self) -> CatalogGeneration:
        """当前不可变代际快照。"""
        with self._lock:
            return self._current

    @property
    def generation(self) -> int:
        """当前代际号。"""
        with self._lock:
            return self._current.generation

    def skill_ids(self) -> tuple[str, ...]:
        """当前代际可见 Skill ID。"""
        return self.current.skill_ids()

    def __contains__(self, skill_id: object) -> bool:
        return skill_id in self.current

    def activate(self, candidates: Iterable[SkillImportCandidate]) -> CatalogGeneration:
        """校验整批 candidate 并原子激活新代际。

        新代际**整批替换**当前可见集合，而不是在旧集合上合并；调用方更新
        单个 Skill 时应提交完整的目标集合。空批次以
        ``CATALOG_BATCH_EMPTY`` 拒绝。校验全部在构建新 snapshot 前完成；
        任一失败都不会改变当前 generation 或可见 Skill 集合。成功时
        generation 单调 +1，并返回新快照。
        """
        batch = _materialize_batch(candidates)
        validated = _validate_batch(batch)
        with self._lock:
            snapshot = CatalogGeneration(
                self._current.generation + 1,
                validated,
                _token=_GENERATION_TOKEN,
            )
            self._current = snapshot
            return snapshot

    def get(
        self,
        skill_id: str,
        *,
        generation: int | None = None,
    ) -> SkillImportCandidate:
        """按当前代际或显式代际读取 candidate。

        ``generation=None`` 使用读取瞬间的当前代际；显式代际必须与当前代际
        完全一致，跨代际读取一律以 ``CATALOG_GENERATION_MISMATCH`` 拒绝。
        """
        if generation is not None:
            if type(generation) is not int:
                _raise(
                    CatalogErrorCode.GENERATION_INVALID,
                    "explicit catalog generation must be an integer",
                    details={"field": "generation"},
                )
            if generation < 0:
                _raise(
                    CatalogErrorCode.GENERATION_INVALID,
                    "explicit catalog generation must not be negative",
                    details={"field": "generation"},
                )
        with self._lock:
            current = self._current
        if generation is not None and generation != current.generation:
            _raise(
                CatalogErrorCode.GENERATION_MISMATCH,
                "explicit catalog generation does not match the active generation",
                details={
                    "requestedGeneration": generation,
                    "activeGeneration": current.generation,
                },
            )
        return current.get(skill_id)

    def pin(self) -> CatalogGeneration:
        """固定当前代际快照；后续激活不影响该对象（Invocation pinning）。"""
        with self._lock:
            return self._current

    # -- D1b-2: validated Assurance residency ------------------------------

    def activate_assured(
        self, assurances: Iterable[object]
    ) -> CatalogGeneration:
        """把一批**已校验** Assurance 投影与它们对应的 candidate 原子驻留。

        与 :meth:`activate` 的区别只在准入路径：

        * 每个元素必须是 :class:`~._assurance.ValidatedAssurance`（由
          ``validate_assurance`` 构造，模块私有令牌守卫）；裸
          ``SkillImportCandidate`` 一律以 ``CATALOG_CANDIDATE_INVALID`` 拒绝。
        * 每个 candidate 都从投影自带的、导入期固定的 ``source_snapshot`` 重建，
          因此驻留内容与 Assurance 投影来自同一份字节，不存在"投影一套、驻留
          另一套"的窗口。
        * 任一投影不合法、批次内 Skill ID 重复或同一 Skill 已在该代际驻留时，
          **整批失败**且当前 generation 与可见集合保持不变。

        成功时返回新代际；``CatalogGeneration.get`` 仍返回
        :class:`SkillImportCandidate`（``has_assurance=True``），Assurance 投影由
        :meth:`assurance` / :meth:`assurance_digest` 只读暴露。
        """
        # 延迟导入避免 skills 子包在模块初始化期形成环。
        from ._assurance import AssuranceError, ValidatedAssurance, assurance_digest

        if isinstance(assurances, (str, bytes, bytearray)):
            _raise(
                CatalogErrorCode.BATCH_INVALID,
                "assured activation batch must be an iterable of projections",
                details={"reason": "batch-type"},
            )
        try:
            batch = tuple(assurances)
        except TypeError:
            _raise(
                CatalogErrorCode.BATCH_INVALID,
                "assured activation batch is not iterable",
                details={"reason": "batch-type"},
            )
        except Exception as exc:  # noqa: BLE001 - 迭化异常也必须是稳定 CatalogError
            _raise(
                CatalogErrorCode.BATCH_INVALID,
                "assured activation batch could not be materialized",
                details={"reason": _safe_type_name(exc)},
            )
        if not batch:
            _raise(
                CatalogErrorCode.BATCH_EMPTY,
                "assured activation batch must not be empty",
                details={"reason": "batch-empty"},
            )

        validated: dict[str, SkillImportCandidate] = {}
        projections: dict[str, ValidatedAssurance] = {}
        for item in batch:
            if type(item) is not ValidatedAssurance:
                _raise(
                    CatalogErrorCode.CANDIDATE_INVALID,
                    "assured activation only accepts validated Assurance projections",
                    details={"reason": "projection-type"},
                )
            skill_id = item.skill_id
            if skill_id in validated:
                _raise(
                    CatalogErrorCode.DUPLICATE_SKILL_ID,
                    "assured activation batch contains a duplicate skill ID",
                    details={"skillId": skill_id},
                )
            if skill_id in projections:
                _raise(
                    CatalogErrorCode.DUPLICATE_SKILL_ID,
                    "assured activation batch contains a duplicate projection",
                    details={"skillId": skill_id},
                )
            try:
                candidate = _candidate_from_assurance(item)
            except Exception as exc:  # noqa: BLE001 - 重建失败统一归一化
                _raise(
                    CatalogErrorCode.CANDIDATE_INVALID,
                    "assured candidate cannot be materialized from its snapshot",
                    details={
                        "skillId": skill_id,
                        "reason": _safe_type_name(exc),
                    },
                )
            _check_candidate_identity(candidate)
            candidate = _copy_for_residency(candidate)
            _validate_candidate(candidate, assured=True)
            try:
                digest = assurance_digest(item)
            except AssuranceError as exc:
                _raise(
                    CatalogErrorCode.CANDIDATE_INVALID,
                    "assurance projection has no stable identity",
                    details={"skillId": skill_id, "reason": exc.code},
                )
            validated[skill_id] = candidate
            projections[skill_id] = item
            del digest  # identity is recomputed lazily by assurance_digest()

        with self._lock:
            snapshot = CatalogGeneration(
                self._current.generation + 1,
                validated,
                assurances=projections,
                _token=_GENERATION_TOKEN,
            )
            self._current = snapshot
            return snapshot

    def assurance(
        self, skill_id: str, *, generation: CatalogGeneration | None = None
    ) -> object:
        """返回代际内该 Skill 的已校验 Assurance 投影。

        ``generation=None`` 使用读取瞬间的当前代际；传入已 pin 的代际即可取回
        该代际的 Assurance（旧 Run 不因新代际激活而改变）。
        """
        target = self.current if generation is None else generation
        if type(target) is not CatalogGeneration:
            _raise(
                CatalogErrorCode.GENERATION_INVALID,
                "assurance lookup requires a catalog generation",
                details={"field": "generation"},
            )
        assurance = target.assurances.get(skill_id)
        if assurance is None:
            _raise(
                CatalogErrorCode.SKILL_NOT_FOUND,
                "skill has no validated Assurance in this generation",
                details={"skillId": skill_id},
            )
        return assurance

    def assurance_digest(self, skill_id: str) -> str:
        """返回当前代际该 Skill 的 Assurance 身份摘要（Run 绑定用）。"""
        from ._assurance import assurance_digest

        return assurance_digest(self.assurance(skill_id))  # type: ignore[arg-type]