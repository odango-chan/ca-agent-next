"""SR-004 / SR-005 Skill 导入与 Catalog 的公开 API。

包根 ``ca_agent_next`` 的公共导出保持既有固定列表；Skill Importer 与
Catalog 的类型只从本子包导出。Importer 不调用 Compiler、不启动子进程、
不执行包内 Script，只返回 :class:`SkillImportCandidate`；Catalog 在内存中
构造不可变 generation 并原子激活。
"""

from __future__ import annotations

from .importer import (
    MAX_SCHEMA_AMPLIFICATION_FACTOR,
    MAX_SCHEMA_DEPTH,
    MAX_SCHEMA_DISTINCT_NODES,
    MAX_SCHEMA_EXPANSION_NODES,
    MAX_TEXT_BYTES,
    SYSTEM_CAPABILITY_RESOURCE_READ,
    SYSTEM_CAPABILITY_SCRIPT_EXECUTE,
    PackageSnapshot,
    ResourceEntry,
    ScriptEntry,
    SkillImportCandidate,
    SkillImportError,
    SkillImportErrorCode,
    SkillImporter,
    media_type_for_path,
)
from .catalog import (
    CATALOG_ERROR_CODES,
    CatalogError,
    CatalogErrorCode,
    CatalogGeneration,
    SkillCatalog,
)

__all__ = [
    "CATALOG_ERROR_CODES",
    "CatalogError",
    "CatalogErrorCode",
    "CatalogGeneration",
    "MAX_SCHEMA_AMPLIFICATION_FACTOR",
    "MAX_SCHEMA_DEPTH",
    "MAX_SCHEMA_DISTINCT_NODES",
    "MAX_SCHEMA_EXPANSION_NODES",
    "MAX_TEXT_BYTES",
    "SYSTEM_CAPABILITY_RESOURCE_READ",
    "SYSTEM_CAPABILITY_SCRIPT_EXECUTE",
    "PackageSnapshot",
    "ResourceEntry",
    "ScriptEntry",
    "SkillCatalog",
    "SkillImportCandidate",
    "SkillImportError",
    "SkillImportErrorCode",
    "SkillImporter",
    "media_type_for_path",
]