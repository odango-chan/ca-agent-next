"""SR-003 唯一 Plugin Manager 与 Plugin Package/IPC v1alpha1 适配。

包根 ``ca_agent_next`` 的公共导出保持 SR-002 的固定列表；Plugin 相关类型只从
本子包导出，不新增包根公共符号。

``manifest`` / ``errors`` / ``driver`` 是轻量 Schema 与协议模块，保持 eager；
`Manager` / Provider v2 会 ``import subprocess``，改为按需加载，避免仅复用
``check_offline_schema_refs`` 的调用方（如 SR-004 Importer）在 import 阶段
把子进程能力带入依赖闭包。公共名称与 ``__all__`` 不变。
"""

from __future__ import annotations

import importlib

from .driver import (
    PROVIDER_V2_PROTOCOL,
    DriverProtocol,
    ProviderV2ToolsExtensionDriver,
    ToolInvocationHandle,
    ToolsExtensionDriver,
)
from .errors import PluginError, PluginErrorCode
from .manifest import (
    EXTENSION_KEYS,
    HOST_OWNED_CONTEXT_FIELDS,
    IPC_API_VERSION,
    PACKAGE_API_VERSION,
    ContextProjection,
    EventArtifactSlot,
    EventBinding,
    PluginManifest,
    ResponseBinding,
    load_manifest,
    parse_context_projection,
)

_LAZY_ATTRIBUTES: dict[str, str] = {
    "PluginManager": "manager",
    "PluginProcess": "manager",
    "PluginState": "manager",
    "PluginTimeouts": "manager",
    "PluginArtifactStaging": "manager",
    "PluginArtifactCode": "manager",
    "DeliveryArtifact": "manager",
    "ToolInvocation": "manager",
    "ToolOutcome": "manager",
    "ToolStatus": "manager",
    "DeliveryOutcome": "manager",
    "CancelledOutcome": "manager",
    "IngressRecord": "manager",
    "FrameRecord": "manager",
    "ArtifactSlotSpec": "provider_v2",
    "ProviderBindingSpec": "provider_v2",
    "ProviderLimits": "provider_v2",
    "ProviderV2Config": "provider_v2",
    "StdioProviderV2Driver": "provider_v2",
}


def __getattr__(name: str) -> object:
    module_name = _LAZY_ATTRIBUTES.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module = importlib.import_module(f".{module_name}", __name__)
    value = getattr(module, name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))


__all__ = [
    "PluginManager",
    "PluginProcess",
    "PluginState",
    "PluginTimeouts",
    "PluginArtifactStaging",
    "PluginArtifactCode",
    "DeliveryArtifact",
    "ToolInvocation",
    "ToolOutcome",
    "ToolStatus",
    "DeliveryOutcome",
    "CancelledOutcome",
    "IngressRecord",
    "FrameRecord",
    "PluginManifest",
    "ContextProjection",
    "HOST_OWNED_CONTEXT_FIELDS",
    "parse_context_projection",
    "EventArtifactSlot",
    "EventBinding",
    "ResponseBinding",
    "PluginError",
    "PluginErrorCode",
    "load_manifest",
    "PACKAGE_API_VERSION",
    "IPC_API_VERSION",
    "EXTENSION_KEYS",
    "PROVIDER_V2_PROTOCOL",
    "DriverProtocol",
    "ToolInvocationHandle",
    "ToolsExtensionDriver",
    "ProviderV2ToolsExtensionDriver",
    "ArtifactSlotSpec",
    "ProviderBindingSpec",
    "ProviderLimits",
    "ProviderV2Config",
    "StdioProviderV2Driver",
]
