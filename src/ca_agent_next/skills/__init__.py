"""SR-004 无 Assurance Skill Package 导入的公开 API。

包根 ``ca_agent_next`` 的公共导出保持既有固定列表；Skill Importer 的
类型只从本子包导出。模块本身不调用 Compiler、不启动子进程、不执行包内
Script；它只返回 :class:`SkillImportCandidate`，Catalog 激活归 SR-005。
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
)

__all__ = [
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
    "SkillImportCandidate",
    "SkillImportError",
    "SkillImportErrorCode",
    "SkillImporter",
]