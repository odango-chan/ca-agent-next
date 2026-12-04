"""SR-026 T2 Codec READ 消费演示：官方 Provider 包的严格装载器（example 范围）。

本模块位于 ``examples/``，**不是生产组合根**，也不属于任何 READY SR 的
生产 API。它只把一份已解包的官方 Provider 包目录转换为 SR-026 消费演示所需
的 Host 部署输入：

- ``provider.yaml``（``ca.tool-provider-runtime-binding/v2``）提供 Provider
  身份、stdio 传输、可执行文件、Interface Package 路径与发布摘要；
- ``runtime-bindings.yaml``（``ca.tool-provider-runtime-bindings/v2``）提供
  每个可调用 READ 操作的 backend 映射、Artifact 输入 slot 与 Host 私有参数。

装载器只读取这两个已发布文件，**不硬编码任何 Provider ID / Callable ID /
Capability ID**，也不在本地建立第二份白名单。任何不一致都 fail-closed 抛
``ValueError``，错误信息只含字段名/路径类别，不回显文件内容或凭据。

输出 :class:`ProviderDeployment` 是冻结值对象，供
``examples.codec_read.run.CodecReadEntry`` 的演示路径配置 Provider v2 Driver；
本模块不启动进程，也不修改任何 pin。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ca_agent_next.plugins.provider_v2 import (
    ArtifactSlotSpec,
    PrivateArgumentSpec,
    ProviderBindingSpec,
)

__all__ = [
    "ProviderDeployment",
    "load_provider_package",
]

_PROVIDER_API_VERSION = "ca.tool-provider-runtime-binding/v2"
_BINDINGS_API_VERSION = "ca.tool-provider-runtime-bindings/v2"
_PROVIDER_PROTOCOL = "ca-client-tools.provider/v2"


@dataclass(frozen=True)
class ProviderDeployment:
    """一份已发布 Provider 包的只读 Host 部署视图（演示输入）。"""

    package_root: Path
    provider_id: str
    provider_version: str
    catalog_version: str
    executable: Path
    args: tuple[str, ...]
    cwd: Path
    interface_root: Path
    bindings: tuple[ProviderBindingSpec, ...]
    callable_ids: frozenset[str]
    interface_snapshot_digest: str | None
    backend_catalog_digest: str | None


# ---------------------------------------------------------------------------
# 基础校验工具（错误信息稳定且不回显内容）
# ---------------------------------------------------------------------------


def _fail(label: str, message: str) -> None:
    raise ValueError(f"{label}: {message}")


def _is_non_blank(value: object) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _require_mapping(value: object, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        _fail(label, "must be an object")
    return value


def _require_non_blank_str(value: object, label: str) -> str:
    if not _is_non_blank(value):
        _fail(label, "must be a non-empty string")
    return str(value)


def _require_bool(value: object, label: str) -> bool:
    if not isinstance(value, bool):
        _fail(label, "must be a boolean")
    return value


def _require_list(value: object, label: str) -> list[Any]:
    if not isinstance(value, list):
        _fail(label, "must be an array")
    return value


def _contained_relative_path(
    package_root: Path,
    value: object,
    label: str,
    *,
    expect_directory: bool,
    expect_file: bool,
) -> Path:
    """校验 ``value`` 是 package_root 内存在的相对路径并返回解析后路径。"""

    raw = _require_non_blank_str(value, label)
    candidate = Path(raw)
    if candidate.is_absolute() or ".." in candidate.parts:
        _fail(label, "must be a contained relative path")
    resolved = (package_root / candidate).resolve()
    try:
        resolved.relative_to(package_root)
    except ValueError:
        _fail(label, "must stay inside the package root")
    if expect_directory and not resolved.is_dir():
        _fail(label, "must reference an existing directory")
    if expect_file and not resolved.is_file():
        _fail(label, "must reference an existing file")
    return resolved


def _read_yaml_mapping(path: Path, label: str) -> Mapping[str, Any]:
    """用 YAML 1.2 safe loader 读取一个对象；异常信息不含文件内容。"""

    try:
        from ruamel.yaml import YAML

        yaml = YAML(typ="safe")
        yaml.version = (1, 2)
        with path.open("r", encoding="utf-8") as handle:
            document = yaml.load(handle)
    except (OSError, UnicodeDecodeError):
        _fail(label, "cannot be read")
    except Exception:  # noqa: BLE001 - YAML 解析异常统一 fail-closed
        _fail(label, "is not valid YAML")
    if not isinstance(document, Mapping):
        _fail(label, "must be a YAML object")
    return document


def _optional_digest(
    source: Mapping[str, Any], key: str, label: str
) -> str | None:
    value = source.get(key)
    if value is None:
        return None
    return _require_non_blank_str(value, f"{label}.{key}")


# ---------------------------------------------------------------------------
# 公开 API
# ---------------------------------------------------------------------------


def load_provider_package(
    package_root: str | Path,
    *,
    catalog_version: str,
    private_argument_enums: Mapping[str, tuple[str, ...]] | None = None,
) -> ProviderDeployment:
    """把已解包 Provider 包目录装载为冻结部署输入（严格 fail-closed）。"""

    root = Path(package_root).resolve()
    if not root.is_dir():
        _fail("package_root", "must be an existing directory")
    catalog = _require_non_blank_str(catalog_version, "catalog_version")
    enums = _normalize_private_argument_enums(private_argument_enums)

    provider_label = "provider.yaml"
    provider = _read_yaml_mapping(root / "provider.yaml", provider_label)

    api_version = provider.get("apiVersion")
    if api_version != _PROVIDER_API_VERSION:
        _fail(
            f"{provider_label}.apiVersion",
            f"must equal {_PROVIDER_API_VERSION}",
        )
    protocol = provider.get("protocol")
    if protocol != _PROVIDER_PROTOCOL:
        _fail(
            f"{provider_label}.protocol",
            f"must equal {_PROVIDER_PROTOCOL}",
        )
    provider_id = _require_non_blank_str(
        provider.get("providerId"), f"{provider_label}.providerId"
    )
    provider_version = _require_non_blank_str(
        provider.get("providerVersion"), f"{provider_label}.providerVersion"
    )

    transport = _require_mapping(
        provider.get("transport"), f"{provider_label}.transport"
    )
    if transport.get("type") != "stdio":
        _fail(f"{provider_label}.transport.type", "must equal stdio")
    argv_raw = _require_list(
        transport.get("argv"), f"{provider_label}.transport.argv"
    )
    if not argv_raw:
        _fail(f"{provider_label}.transport.argv", "must not be empty")
    argv = tuple(
        _require_non_blank_str(item, f"{provider_label}.transport.argv[{index}]")
        for index, item in enumerate(argv_raw)
    )

    interface_root = _contained_relative_path(
        root,
        provider.get("interfacePackagePath"),
        f"{provider_label}.interfacePackagePath",
        expect_directory=True,
        expect_file=False,
    )
    bindings_path = _contained_relative_path(
        root,
        provider.get("runtimeBindingsPath"),
        f"{provider_label}.runtimeBindingsPath",
        expect_directory=False,
        expect_file=True,
    )
    interface_snapshot_digest = _optional_digest(
        provider, "interfaceSnapshotDigest", provider_label
    )
    backend_catalog_digest = _optional_digest(
        provider, "backendCatalogDigest", provider_label
    )
    executable = _resolve_executable(root, argv[0])

    bindings_label = "runtime-bindings.yaml"
    bindings_document = _read_yaml_mapping(bindings_path, bindings_label)
    if bindings_document.get("apiVersion") != _BINDINGS_API_VERSION:
        _fail(
            f"{bindings_label}.apiVersion",
            f"must equal {_BINDINGS_API_VERSION}",
        )
    for field_name, expected in (
        ("providerId", provider_id),
        ("providerVersion", provider_version),
    ):
        actual = _require_non_blank_str(
            bindings_document.get(field_name),
            f"{bindings_label}.{field_name}",
        )
        if actual != expected:
            _fail(f"{bindings_label}.{field_name}", "must match provider.yaml")
    interface_package = _require_mapping(
        bindings_document.get("interfacePackage"),
        f"{bindings_label}.interfacePackage",
    )
    _require_non_blank_str(
        interface_package.get("packageId"),
        f"{bindings_label}.interfacePackage.packageId",
    )
    _require_non_blank_str(
        interface_package.get("version"),
        f"{bindings_label}.interfacePackage.version",
    )

    binding_entries = _require_list(
        bindings_document.get("bindings"), f"{bindings_label}.bindings"
    )
    if not binding_entries:
        _fail(f"{bindings_label}.bindings", "must not be empty")

    bindings: list[ProviderBindingSpec] = []
    callable_ids: set[str] = set()
    backend_ids: set[str] = set()
    for index, entry in enumerate(binding_entries):
        label = f"{bindings_label}.bindings[{index}]"
        bindings.append(
            _parse_binding(
                entry,
                label=label,
                enums=enums,
                callable_ids=callable_ids,
                backend_ids=backend_ids,
            )
        )
    _cross_check_provider_bindings(
        provider.get("bindings"),
        bindings=bindings,
        label=f"{provider_label}.bindings",
    )

    return ProviderDeployment(
        package_root=root,
        provider_id=provider_id,
        provider_version=provider_version,
        catalog_version=catalog,
        executable=executable,
        args=argv[1:],
        cwd=root,
        interface_root=interface_root,
        bindings=tuple(bindings),
        callable_ids=frozenset(callable_ids),
        interface_snapshot_digest=interface_snapshot_digest,
        backend_catalog_digest=backend_catalog_digest,
    )


# ---------------------------------------------------------------------------
# 内部解析
# ---------------------------------------------------------------------------


def _normalize_private_argument_enums(
    value: Mapping[str, tuple[str, ...]] | None,
) -> dict[str, tuple[str, ...]]:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        _fail("private_argument_enums", "must be a mapping")
    normalized: dict[str, tuple[str, ...]] = {}
    for name, allowed in value.items():
        key = _require_non_blank_str(name, "private_argument_enums key")
        if not isinstance(allowed, tuple):
            _fail(
                f"private_argument_enums[{key}]",
                "must be a tuple of non-empty strings",
            )
        seen: set[str] = set()
        for item in allowed:
            if not _is_non_blank(item):
                _fail(
                    f"private_argument_enums[{key}]",
                    "entries must be non-empty strings",
                )
            if item in seen:
                _fail(
                    f"private_argument_enums[{key}]",
                    "entries must be unique",
                )
            seen.add(item)
        normalized[key] = allowed
    return normalized


def _resolve_executable(root: Path, argv0: str) -> Path:
    raw = _require_non_blank_str(argv0, "provider.yaml.transport.argv[0]")
    relative = Path(raw)
    if relative.is_absolute() or ".." in relative.parts:
        _fail(
            "provider.yaml.transport.argv[0]",
            "must be a contained relative path",
        )
    candidates = [root / relative]
    if not relative.suffix:
        candidates.append(root / (str(relative) + ".exe"))
    for candidate in candidates:
        if candidate.is_file():
            resolved = candidate.resolve()
            try:
                resolved.relative_to(root)
            except ValueError:
                _fail(
                    "provider.yaml.transport.argv[0]",
                    "must resolve inside the package root",
                )
            return resolved
    _fail(
        "provider.yaml.transport.argv[0]",
        "does not resolve to an executable file inside the package",
    )
    raise AssertionError("unreachable")  # pragma: no cover


def _parse_binding(
    entry: object,
    *,
    label: str,
    enums: Mapping[str, tuple[str, ...]],
    callable_ids: set[str],
    backend_ids: set[str],
) -> ProviderBindingSpec:
    source = _require_mapping(entry, label)
    callable_id = _require_non_blank_str(
        source.get("runtimeOperationId"), f"{label}.runtimeOperationId"
    )
    backend_id = _require_non_blank_str(
        source.get("backendOperationId"), f"{label}.backendOperationId"
    )
    if callable_id in callable_ids:
        _fail(f"{label}.runtimeOperationId", "must be unique per deployment")
    if backend_id in backend_ids:
        _fail(f"{label}.backendOperationId", "must be unique per deployment")
    callable_ids.add(callable_id)
    backend_ids.add(backend_id)

    effect = source.get("effect")
    if effect != "READ":
        _fail(
            f"{label}.effect",
            "only READ operations are supported by this deployment loader",
        )

    artifact_slots = _require_mapping(
        source.get("artifactSlots") or {}, f"{label}.artifactSlots"
    )
    input_slots = _parse_slots(
        artifact_slots.get("inputs"), f"{label}.artifactSlots.inputs"
    )
    output_slots = _parse_slots(
        artifact_slots.get("outputs"), f"{label}.artifactSlots.outputs"
    )
    private_arguments = _parse_private_arguments(
        source.get("privateArguments"),
        label=f"{label}.privateArguments",
        input_slots=input_slots,
        enums=enums,
    )
    binding = ProviderBindingSpec(
        callable_id=callable_id,
        backend_operation_id=backend_id,
        effect=str(effect),
        input_slots=input_slots,
        output_slots=output_slots,
        private_arguments=private_arguments,
    )
    try:
        binding.validate()
    except Exception:  # noqa: BLE001 - PluginError 统一收敛为 ValueError
        _fail(label, "does not form a valid READ binding")
    return binding


def _parse_slots(raw: object, label: str) -> tuple[ArtifactSlotSpec, ...]:
    if raw is None:
        return ()
    entries = _require_list(raw, label)
    slots: list[ArtifactSlotSpec] = []
    seen: set[str] = set()
    for index, item in enumerate(entries):
        item_label = f"{label}[{index}]"
        source = _require_mapping(item, item_label)
        slot = _require_non_blank_str(source.get("slot"), f"{item_label}.slot")
        pointer = _require_non_blank_str(
            source.get("pointer"), f"{item_label}.pointer"
        )
        if not pointer.startswith("/"):
            _fail(f"{item_label}.pointer", "must be a JSON pointer")
        media_type = _require_non_blank_str(
            source.get("mediaType"), f"{item_label}.mediaType"
        )
        required = _require_bool(
            source.get("required", True), f"{item_label}.required"
        )
        if slot in seen:
            _fail(label, "artifact slot names must be unique per binding")
        seen.add(slot)
        slots.append(
            ArtifactSlotSpec(
                pointer=pointer,
                slot=slot,
                media_type=media_type,
                required=required,
            )
        )
    return tuple(slots)


def _parse_private_arguments(
    raw: object,
    *,
    label: str,
    input_slots: tuple[ArtifactSlotSpec, ...],
    enums: Mapping[str, tuple[str, ...]],
) -> tuple[PrivateArgumentSpec, ...]:
    if raw is None:
        return ()
    entries = _require_list(raw, label)
    scalars: list[PrivateArgumentSpec] = []
    seen_names: set[str] = set()
    referenced_slots: set[str] = set()
    for index, item in enumerate(entries):
        item_label = f"{label}[{index}]"
        source = _require_mapping(item, item_label)
        name = _require_non_blank_str(source.get("name"), f"{item_label}.name")
        if name in seen_names:
            _fail(label, "private argument names must be unique per binding")
        seen_names.add(name)
        required = _require_bool(
            source.get("required", True), f"{item_label}.required"
        )
        artifact = source.get("artifact")
        if artifact is not None:
            _validate_artifact_private_argument(
                artifact,
                item_label=f"{item_label}.artifact",
                input_slots=input_slots,
                referenced_slots=referenced_slots,
            )
            # artifact 私有参数由 slot 承载，不是标量私有值。
            continue
        allowed_values = enums.get(name, ())
        spec = PrivateArgumentSpec(
            name=name,
            required=required,
            allowed_values=tuple(allowed_values),
        )
        try:
            spec.validate()
        except Exception:  # noqa: BLE001 - PluginError 统一收敛为 ValueError
            _fail(item_label, "does not form a valid private argument")
        scalars.append(spec)

    missing = [
        spec.slot for spec in input_slots if spec.slot not in referenced_slots
    ]
    if missing:
        _fail(
            label,
            "every declared input slot must be provided by exactly one "
            "artifact private argument",
        )
    return tuple(scalars)


def _validate_artifact_private_argument(
    raw: object,
    *,
    item_label: str,
    input_slots: tuple[ArtifactSlotSpec, ...],
    referenced_slots: set[str],
) -> None:
    artifact = _require_mapping(raw, item_label)
    direction = artifact.get("direction")
    if direction is not None and direction != "INPUT":
        _fail(f"{item_label}.direction", "must equal INPUT when declared")
    slot = _require_non_blank_str(artifact.get("slot"), f"{item_label}.slot")
    media_type = _require_non_blank_str(
        artifact.get("mediaType"), f"{item_label}.mediaType"
    )
    required = _require_bool(
        artifact.get("required", True), f"{item_label}.required"
    )
    matches = [spec for spec in input_slots if spec.slot == slot]
    if len(matches) != 1:
        _fail(
            item_label,
            "must reference exactly one declared input artifact slot",
        )
    declared = matches[0]
    if media_type != declared.media_type:
        _fail(
            f"{item_label}.mediaType",
            "must match the declared input artifact slot",
        )
    if required != declared.required:
        _fail(
            f"{item_label}.required",
            "must match the declared input artifact slot",
        )
    pointer = artifact.get("pointer")
    if pointer is not None and pointer != declared.pointer:
        _fail(
            f"{item_label}.pointer",
            "must match the declared input artifact slot pointer",
        )
    if slot in referenced_slots:
        _fail(
            item_label,
            "input artifact slot is referenced by more than one private argument",
        )
    referenced_slots.add(slot)


def _cross_check_provider_bindings(
    raw: object,
    *,
    bindings: list[ProviderBindingSpec],
    label: str,
) -> None:
    """provider.yaml 的部署 binding 列表（若声明）必须与详细定义一致。"""

    if raw is None:
        return
    entries = _require_list(raw, label)
    declared: set[tuple[str, str]] = set()
    for index, item in enumerate(entries):
        item_label = f"{label}[{index}]"
        source = _require_mapping(item, item_label)
        callable_id = _require_non_blank_str(
            source.get("publicCallableId"), f"{item_label}.publicCallableId"
        )
        backend_id = _require_non_blank_str(
            source.get("backendOperationId"),
            f"{item_label}.backendOperationId",
        )
        declared.add((callable_id, backend_id))
    detailed = {
        (binding.callable_id, binding.backend_operation_id)
        for binding in bindings
    }
    if declared != detailed:
        _fail(label, "must exactly match runtime-bindings.yaml bindings")
