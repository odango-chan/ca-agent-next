"""D-026-P12 的消费端（L3）Codec Result Profile Gate。

本模块实现 SR-026 §3.3 的 L3 消费层与 P1-2 的 C-L3-01～C-L3-06 义务：

    Host / Runtime（T2）在把 Codec Result 交给后继业务节点之前，独立复核

    ① 调用预期：Capability/Callable、Artifact slot/direction、期望的 profile
       （NAS ``messageType`` 或其集合，N2 ``root``）、PSI/PTI/QFI 关联；
    ② 返回的 profile 身份与调用预期一致；
    ③ ``projection`` 字段全部落在该 profile 的发布白名单内；
    ④ ``status`` 与 ``qualification.qualified`` 允许继续业务处理。

白名单载体是**同一份已发布** Interface Package 中两份族 Output Schema 的
``projection`` description 标记块，按 SR-026 §3.3 的 R-1～R-10 解析。本模块不
建第二套白名单，也不从 Go 结构体或内部 Catalog 反推：

- R-1～R-7、R-9、R-10 由本模块解析并校验；
- R-8（与 Provider 执行表逐字段相等）是 Producer 侧发布义务（O-01），
  Consumer 不持有执行表，故不以任何第二来源替代；该义务由 Provider 的
  ``projection_whitelist_test.go`` 取证。

拒绝语义（SR-026 §3.3 失败语义 / F03 §8.2.4）：任一检查失败即拒绝继续业务
处理——不产生有效 Observation、不进入后继业务节点、Owner mutation 为 0；不得
重试、降级或用原始 bytes 自行再解码「换一个结果」。
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

__all__ = [
    "CODEC_FAMILY_NAS",
    "CODEC_FAMILY_N2",
    "CODEC_PROFILE_GATE_CODES",
    "CODEC_PROFILE_GATE_LAYER",
    "CodecCallExpectation",
    "CodecInterfacePackage",
    "CodecProfileGateError",
    "CodecResultGate",
    "GateDecision",
    "ProfileGateCode",
    "ProfileOwnership",
    "load_codec_interface_package",
    "parse_profile_ownership",
]

CODEC_FAMILY_NAS = "NAS_5GSM"
CODEC_FAMILY_N2 = "NGAP_N2_SM_TRANSFER"
CODEC_PROFILE_GATE_LAYER = "L3"

_MARKER_START = "[[profile-field-ownership]]"
_MARKER_END = "[[/profile-field-ownership]]"
_NONE_TOKEN = "none"
_UNKNOWN_PROFILE = "UNKNOWN"

# SR-026 §4 / §5 的冻结 profile 域（R-7）。
NAS_PROFILE_DOMAIN = frozenset(
    {
        "PDU_SESSION_ESTABLISHMENT_REQUEST",
        "PDU_SESSION_ESTABLISHMENT_ACCEPT",
        "PDU_SESSION_ESTABLISHMENT_REJECT",
        "PDU_SESSION_MODIFICATION_REQUEST",
        "PDU_SESSION_MODIFICATION_REJECT",
        "PDU_SESSION_MODIFICATION_COMMAND",
        "PDU_SESSION_MODIFICATION_COMPLETE",
        "PDU_SESSION_MODIFICATION_COMMAND_REJECT",
        "PDU_SESSION_RELEASE_REQUEST",
        "PDU_SESSION_RELEASE_REJECT",
        "PDU_SESSION_RELEASE_COMMAND",
        "PDU_SESSION_RELEASE_COMPLETE",
        _UNKNOWN_PROFILE,
    }
)
N2_PROFILE_DOMAIN = frozenset(
    {
        "PDUSessionResourceSetupRequestTransfer",
        "PDUSessionResourceSetupResponseTransfer",
        "PDUSessionResourceModifyRequestTransfer",
        "PDUSessionResourceModifyResponseTransfer",
        "PDUSessionResourceReleaseCommandTransfer",
        "PDUSessionResourceReleaseResponseTransfer",
        _UNKNOWN_PROFILE,
    }
)

_PROFILE_DOMAIN = {
    CODEC_FAMILY_NAS: NAS_PROFILE_DOMAIN,
    CODEC_FAMILY_N2: N2_PROFILE_DOMAIN,
}

# 两份族 Output Schema 的 $id 后缀（发布身份，不是本地副本）。
_FAMILY_SCHEMA_ID = {
    CODEC_FAMILY_NAS: "codec-nas-5gsm-decode-output:v3",
    CODEC_FAMILY_N2: "codec-ngap-n2-sm-transfer-decode-output:v3",
}

# 允许继续业务处理的 status；其余状态一律不得放行（含 SUCCESS 以外全部）。
_DEFAULT_CONTINUE_STATUSES = frozenset({"SUCCESS"})


class ProfileGateCode:
    """L3 Gate 的稳定拒绝码。"""

    CARRIER_INVALID = "CODEC_PROFILE_CARRIER_INVALID"
    RESULT_INVALID = "CODEC_RESULT_INVALID"
    PROTOCOL_MISMATCH = "CODEC_PROTOCOL_MISMATCH"
    PROFILE_MISMATCH = "CODEC_PROFILE_MISMATCH"
    FIELD_NOT_OWNED = "CODEC_PROFILE_FIELD_OUT_OF_PROFILE"
    NOT_QUALIFIED = "CODEC_NOT_QUALIFIED"
    STATUS_NOT_ALLOWED = "CODEC_STATUS_NOT_ALLOWED"
    EXPECTATION_INVALID = "CODEC_EXPECTATION_INVALID"
    GATE_INTERNAL = "CODEC_PROFILE_GATE_INTERNAL"


CODEC_PROFILE_GATE_CODES = frozenset(
    value
    for name, value in vars(ProfileGateCode).items()
    if name.isupper() and isinstance(value, str)
)


class CodecProfileGateError(ValueError):
    """发布契约载体（R-1～R-10）解析失败；属于发布缺陷，必须 fail-closed。"""

    def __init__(self, code: str, message: str, *, rule: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.rule = rule


@dataclass(frozen=True)
class ProfileOwnership:
    """一份族 Output Schema 解析出的 profile → 字段白名单。"""

    family: str
    schema_id: str
    profiles: Mapping[str, frozenset[str]]

    def owns(self, profile: str) -> bool:
        return profile in self.profiles

    def fields_for(self, profile: str) -> frozenset[str]:
        return self.profiles[profile]


@dataclass(frozen=True)
class CodecCallExpectation:
    """一次 Codec READ 调用的 Host 侧固定预期。

    ``expected_profiles`` 是 NAS 可接受的 ``messageType`` 集合或 N2 允许的
    ``root`` 集合；空集合是非法预期（fail-closed）。``psi`` / ``pti`` / ``qfi``
    是可选的关联预期：提供时结果必须与之一致。
    """

    capability_id: str
    callable_id: str
    family: str
    expected_profiles: frozenset[str]
    media_type: str
    slot: str
    direction: str | None = None
    lifecycle: str | None = None
    psi: int | None = None
    pti: int | None = None
    qfi: frozenset[int] | None = None

    def validate(self) -> None:
        for name, value in (
            ("capability_id", self.capability_id),
            ("callable_id", self.callable_id),
            ("media_type", self.media_type),
            ("slot", self.slot),
        ):
            if not isinstance(value, str) or not value.strip():
                raise CodecProfileGateError(
                    ProfileGateCode.EXPECTATION_INVALID,
                    f"{name} must be a non-empty string",
                )
        if self.family not in _PROFILE_DOMAIN:
            raise CodecProfileGateError(
                ProfileGateCode.EXPECTATION_INVALID,
                "family must be one of the frozen codec families",
            )
        if not isinstance(self.expected_profiles, frozenset) or not self.expected_profiles:
            raise CodecProfileGateError(
                ProfileGateCode.EXPECTATION_INVALID,
                "expected_profiles must be a non-empty frozenset",
            )
        for profile in self.expected_profiles:
            if profile not in _PROFILE_DOMAIN[self.family]:
                raise CodecProfileGateError(
                    ProfileGateCode.EXPECTATION_INVALID,
                    f"expected profile {profile!r} is not in the frozen family domain",
                )
        if self.direction is not None and self.direction not in {
            "UE_TO_NETWORK",
            "NETWORK_TO_UE",
        }:
            raise CodecProfileGateError(
                ProfileGateCode.EXPECTATION_INVALID,
                "direction must be UE_TO_NETWORK or NETWORK_TO_UE when supplied",
            )
        if self.psi is not None and (
            not isinstance(self.psi, int) or isinstance(self.psi, bool) or not 1 <= self.psi <= 15
        ):
            raise CodecProfileGateError(
                ProfileGateCode.EXPECTATION_INVALID,
                "psi must be an integer in [1, 15] when supplied",
            )
        if self.pti is not None and (
            not isinstance(self.pti, int) or isinstance(self.pti, bool) or not 0 <= self.pti <= 254
        ):
            raise CodecProfileGateError(
                ProfileGateCode.EXPECTATION_INVALID,
                "pti must be an integer in [0, 254] when supplied",
            )
        if self.qfi is not None:
            if not isinstance(self.qfi, frozenset) or not self.qfi:
                raise CodecProfileGateError(
                    ProfileGateCode.EXPECTATION_INVALID,
                    "qfi must be a non-empty frozenset when supplied",
                )
            for value in self.qfi:
                if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 63:
                    raise CodecProfileGateError(
                        ProfileGateCode.EXPECTATION_INVALID,
                        "qfi entries must be integers in [0, 63]",
                    )


@dataclass(frozen=True)
class GateDecision:
    """L3 复核结果；``allowed`` 为 False 时 ``code`` 必为稳定拒绝码。"""

    allowed: bool
    code: str | None = None
    detail: str | None = None
    profile: str | None = None
    layer: str = CODEC_PROFILE_GATE_LAYER


def _reject(
    code: str,
    detail: str,
    *,
    profile: str | None = None,
) -> GateDecision:
    return GateDecision(
        allowed=False, code=code, detail=detail, profile=profile
    )


# ---------------------------------------------------------------------------
# R-1～R-10：标记块解析
# ---------------------------------------------------------------------------


def _skip_whitespace(text: str, index: int) -> int:
    while index < len(text) and text[index] in " \t\r\n":
        index += 1
    return index


def _read_identifier(text: str, index: int) -> tuple[str, int]:
    start = index
    while index < len(text) and text[index] not in " \t\r\n=;|":
        index += 1
    return text[start:index], index


def _require(tokens: Mapping[str, Any], name: str, value: Any) -> None:
    if tokens[name] != value:
        raise CodecProfileGateError(
            ProfileGateCode.CARRIER_INVALID,
            f"expected {value!r} but found {tokens[name]!r}",
            rule="R-3",
        )


def _parse_block_statements(block: str) -> list[tuple[str, tuple[str, ...] | None]]:
    """按 R-3/R-4 解析块内 ``profile = field|field ;`` 语句。

    返回 ``(profile, fields)`` 列表；``fields is None`` 表示 ``none`` 空集合。
    任何语法错误都抛 :class:`CodecProfileGateError`。
    """

    statements: list[tuple[str, tuple[str, ...] | None]] = []
    index = _skip_whitespace(block, 0)
    while index < len(block):
        profile, index = _read_identifier(block, index)
        if not profile:
            raise CodecProfileGateError(
                ProfileGateCode.CARRIER_INVALID,
                "profile identifier is missing",
                rule="R-3",
            )
        index = _skip_whitespace(block, index)
        if index >= len(block) or block[index] != "=":
            raise CodecProfileGateError(
                ProfileGateCode.CARRIER_INVALID,
                f"profile {profile!r} is not followed by '='",
                rule="R-3",
            )
        index = _skip_whitespace(block, index + 1)
        first, index_after = _read_identifier(block, index)
        if not first:
            raise CodecProfileGateError(
                ProfileGateCode.CARRIER_INVALID,
                f"profile {profile!r} has an empty field set; use 'none'",
                rule="R-4",
            )
        index = _skip_whitespace(block, index_after)
        if first == _NONE_TOKEN:
            if index < len(block) and block[index] == "|":
                raise CodecProfileGateError(
                    ProfileGateCode.CARRIER_INVALID,
                    f"profile {profile!r} mixes 'none' with fields",
                    rule="R-4",
                )
            if index >= len(block) or block[index] != ";":
                raise CodecProfileGateError(
                    ProfileGateCode.CARRIER_INVALID,
                    f"profile {profile!r} statement is missing ';'",
                    rule="R-3",
                )
            statements.append((profile, None))
            index = _skip_whitespace(block, index + 1)
            continue
        fields = [first]
        while index < len(block) and block[index] == "|":
            index = _skip_whitespace(block, index + 1)
            field, index_after = _read_identifier(block, index)
            if not field:
                raise CodecProfileGateError(
                    ProfileGateCode.CARRIER_INVALID,
                    f"profile {profile!r} has a dangling field separator",
                    rule="R-3",
                )
            fields.append(field)
            index = _skip_whitespace(block, index_after)
        if index >= len(block) or block[index] != ";":
            raise CodecProfileGateError(
                ProfileGateCode.CARRIER_INVALID,
                f"profile {profile!r} statement is missing ';'",
                rule="R-3",
            )
        statements.append((profile, tuple(fields)))
        index = _skip_whitespace(block, index + 1)
    return statements


def parse_profile_ownership(
    description: object,
    projection_properties: Iterable[str],
    family: str,
    *,
    schema_id: str = "",
) -> ProfileOwnership:
    """从族 Output Schema 的 ``projection.description`` 解析白名单。

    严格执行 R-1～R-7、R-9、R-10；R-8 是 Producer 侧义务，不在 Consumer 重建。
    任何不满足都抛 :class:`CodecProfileGateError`（发布缺陷，fail-closed）。
    """

    if family not in _PROFILE_DOMAIN:
        raise CodecProfileGateError(
            ProfileGateCode.CARRIER_INVALID,
            "unknown codec family",
        )
    if not isinstance(description, str) or not description:
        raise CodecProfileGateError(
            ProfileGateCode.CARRIER_INVALID,
            "projection.description must be a non-empty string",
            rule="R-1",
        )
    properties = frozenset(
        item for item in projection_properties if isinstance(item, str) and item
    )

    # R-1：恰好一个起始标记与一个结束标记，顺序正确且不得嵌套。
    starts = _find_all(description, _MARKER_START)
    ends = _find_all(description, _MARKER_END)
    if len(starts) != 1 or len(ends) != 1:
        raise CodecProfileGateError(
            ProfileGateCode.CARRIER_INVALID,
            "description must contain exactly one ownership marker block",
            rule="R-1",
        )
    start = starts[0]
    end = ends[0]
    if end < start:
        raise CodecProfileGateError(
            ProfileGateCode.CARRIER_INVALID,
            "ownership marker block end precedes its start",
            rule="R-1",
        )
    block_start = start + len(_MARKER_START)
    if _MARKER_START in description[block_start:end]:
        raise CodecProfileGateError(
            ProfileGateCode.CARRIER_INVALID,
            "ownership marker block must not nest",
            rule="R-1",
        )

    # R-2：标记之外是说明文字，不参与解析。
    block = description[block_start:end]
    statements = _parse_block_statements(block)

    declared: dict[str, tuple[str, ...] | None] = {}
    for profile, fields in statements:
        # R-5：同一 profile 只允许声明一次。
        if profile in declared:
            raise CodecProfileGateError(
                ProfileGateCode.CARRIER_INVALID,
                f"profile {profile!r} is declared more than once",
                rule="R-5",
            )
        # R-6：同一 profile 内同一字段只允许出现一次。
        if fields is not None:
            seen: set[str] = set()
            for field in fields:
                if field in seen:
                    raise CodecProfileGateError(
                        ProfileGateCode.CARRIER_INVALID,
                        f"profile {profile!r} declares field {field!r} more than once",
                        rule="R-6",
                    )
                seen.add(field)
        declared[profile] = fields

    # R-7：声明集合必须等于该族的冻结 profile 集合。
    domain = _PROFILE_DOMAIN[family]
    unknown = set(declared) - domain
    missing = domain - set(declared)
    if unknown:
        raise CodecProfileGateError(
            ProfileGateCode.CARRIER_INVALID,
            "ownership block declares unknown profile(s): "
            + ", ".join(sorted(unknown)),
            rule="R-7",
        )
    if missing:
        raise CodecProfileGateError(
            ProfileGateCode.CARRIER_INVALID,
            "ownership block is missing profile(s): " + ", ".join(sorted(missing)),
            rule="R-7",
        )

    # R-9：每个声明字段必须存在于同一份 Schema 的 projection.properties。
    profiles: dict[str, frozenset[str]] = {}
    for profile, fields in declared.items():
        declared_fields = frozenset(fields or ())
        undeclared = declared_fields - properties
        if undeclared:
            raise CodecProfileGateError(
                ProfileGateCode.CARRIER_INVALID,
                f"profile {profile!r} declares field(s) absent from "
                "projection.properties: " + ", ".join(sorted(undeclared)),
                rule="R-9",
            )
        profiles[profile] = declared_fields

    # R-10：UNKNOWN 必须声明且为空集合。
    if profiles.get(_UNKNOWN_PROFILE) != frozenset():
        raise CodecProfileGateError(
            ProfileGateCode.CARRIER_INVALID,
            "UNKNOWN profile must be declared as an empty field set",
            rule="R-10",
        )

    return ProfileOwnership(
        family=family,
        schema_id=schema_id,
        profiles=MappingProxyType(profiles),
    )


def _find_all(text: str, token: str) -> list[int]:
    positions: list[int] = []
    index = text.find(token)
    while index != -1:
        positions.append(index)
        index = text.find(token, index + len(token))
    return positions


# ---------------------------------------------------------------------------
# Interface Package 解析
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CodecInterfacePackage:
    """已发布 Interface Package 的只读 Codec 视图。"""

    package_id: str
    version: str
    api_version: str
    ownership: Mapping[str, ProfileOwnership]
    schemas: Mapping[str, Mapping[str, Any]]
    callables_by_family: Mapping[str, Mapping[str, str]]

    def schema_for(self, family: str) -> Mapping[str, Any] | None:
        return self.schemas.get(family)

    def ownership_for(self, family: str) -> ProfileOwnership:
        return self.ownership[family]


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CodecProfileGateError(
            ProfileGateCode.CARRIER_INVALID,
            f"cannot read {path.name}: {type(error).__name__}",
        ) from None


def load_codec_interface_package(package_root: str | Path) -> CodecInterfacePackage:
    """从已发布 Interface Package 目录解析两份族 Output Schema 与白名单。

    只接受 ``connectionagent.io/interface-package/2``；不复制、不重建白名单。
    """

    root = Path(package_root)
    manifest_path = root / "package.json"
    if not manifest_path.is_file():
        raise CodecProfileGateError(
            ProfileGateCode.CARRIER_INVALID,
            "interface package has no package.json",
        )
    manifest = _load_json(manifest_path)
    if not isinstance(manifest, Mapping):
        raise CodecProfileGateError(
            ProfileGateCode.CARRIER_INVALID,
            "package.json must be an object",
        )
    api_version = manifest.get("apiVersion")
    if api_version != "connectionagent.io/interface-package/2":
        raise CodecProfileGateError(
            ProfileGateCode.CARRIER_INVALID,
            "interface package apiVersion is not connectionagent.io/interface-package/2",
        )
    exports = manifest.get("exports")
    files = manifest.get("files")
    if not isinstance(exports, list) or not isinstance(files, list):
        raise CodecProfileGateError(
            ProfileGateCode.CARRIER_INVALID,
            "package.json exports/files must be arrays",
        )
    listed_files = {
        str(item.get("path"))
        for item in files
        if isinstance(item, Mapping) and isinstance(item.get("path"), str)
    }

    schema_exports: dict[str, str] = {}
    callable_outputs: dict[str, str] = {}
    capability_of_callable: dict[str, str] = {}
    for export in exports:
        if not isinstance(export, Mapping):
            continue
        kind = export.get("kind")
        export_id = export.get("id")
        if not isinstance(export_id, str):
            continue
        if kind == "schema" and isinstance(export.get("path"), str):
            path = str(export["path"])
            if path not in listed_files:
                raise CodecProfileGateError(
                    ProfileGateCode.CARRIER_INVALID,
                    f"schema export path {path!r} is not listed in files[]",
                )
            schema_exports[export_id] = path
        elif kind == "callable" and isinstance(export.get("outputSchemaRef"), str):
            callable_outputs[export_id] = str(export["outputSchemaRef"])
    for export in exports:
        if isinstance(export, Mapping) and export.get("kind") == "capability":
            callables = export.get("callables")
            capability_id = export.get("id")
            if isinstance(callables, list) and isinstance(capability_id, str):
                for callable_id in callables:
                    if isinstance(callable_id, str):
                        capability_of_callable[callable_id] = capability_id

    schemas: dict[str, dict[str, Any]] = {}
    ownership: dict[str, ProfileOwnership] = {}
    for family, id_suffix in _FAMILY_SCHEMA_ID.items():
        matches = [
            (schema_id, path)
            for schema_id, path in schema_exports.items()
            if schema_id.endswith(id_suffix)
        ]
        if len(matches) != 1:
            raise CodecProfileGateError(
                ProfileGateCode.CARRIER_INVALID,
                f"interface package must export exactly one {id_suffix} schema",
            )
        schema_id, relative_path = matches[0]
        if relative_path.startswith("/") or ".." in Path(relative_path).parts:
            raise CodecProfileGateError(
                ProfileGateCode.CARRIER_INVALID,
                "schema path must be a contained relative path",
            )
        document = _load_json(root / relative_path)
        if not isinstance(document, Mapping):
            raise CodecProfileGateError(
                ProfileGateCode.CARRIER_INVALID,
                f"{relative_path} must be a JSON object",
            )
        if document.get("$id") != schema_id:
            raise CodecProfileGateError(
                ProfileGateCode.CARRIER_INVALID,
                f"{relative_path} $id does not match its export identity",
            )
        projection = document.get("properties")
        projection = (
            projection.get("projection") if isinstance(projection, Mapping) else None
        )
        if not isinstance(projection, Mapping):
            raise CodecProfileGateError(
                ProfileGateCode.CARRIER_INVALID,
                f"{relative_path} has no projection object",
            )
        properties = projection.get("properties")
        if not isinstance(properties, Mapping):
            raise CodecProfileGateError(
                ProfileGateCode.CARRIER_INVALID,
                f"{relative_path} projection has no properties",
            )
        description = projection.get("description")
        ownership[family] = parse_profile_ownership(
            description,
            (str(name) for name in properties),
            family,
            schema_id=schema_id,
        )
        schemas[family] = dict(document)

    callables_by_family: dict[str, dict[str, str]] = {}
    for family, id_suffix in _FAMILY_SCHEMA_ID.items():
        mapping: dict[str, str] = {}
        for callable_id, output_schema_ref in callable_outputs.items():
            if output_schema_ref.endswith(id_suffix):
                capability_id = capability_of_callable.get(callable_id)
                if capability_id is None:
                    raise CodecProfileGateError(
                        ProfileGateCode.CARRIER_INVALID,
                        f"callable {callable_id!r} is not bound by a capability",
                    )
                mapping[capability_id] = callable_id
        if len(mapping) != 1:
            raise CodecProfileGateError(
                ProfileGateCode.CARRIER_INVALID,
                f"interface package must bind exactly one callable to {id_suffix}",
            )
        callables_by_family[family] = mapping

    package_id = manifest.get("packageId")
    version = manifest.get("version")
    if not isinstance(package_id, str) or not isinstance(version, str):
        raise CodecProfileGateError(
            ProfileGateCode.CARRIER_INVALID,
            "packageId/version must be strings",
        )
    return CodecInterfacePackage(
        package_id=package_id,
        version=version,
        api_version=api_version,
        ownership=MappingProxyType(ownership),
        schemas=MappingProxyType(schemas),
        callables_by_family=MappingProxyType(callables_by_family),
    )


# ---------------------------------------------------------------------------
# L3 Gate
# ---------------------------------------------------------------------------


def _unwrap_provider_result(result: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """把 Provider wire 成功信封解包为内层 Codec Result。

    - 无 ``httpStatus`` / ``response`` 键：视为已解包的 Codec Result（受控注入与
      已有消费用例）。
    - 有信封：``httpStatus`` 必须是 2xx，且 ``response`` 是对象；``problem``
      形式不是成功 Codec Result。
    """

    if "httpStatus" not in result and "response" not in result:
        return result
    status = result.get("httpStatus")
    if not isinstance(status, int) or isinstance(status, bool) or not 200 <= status <= 299:
        return None
    if "problem" in result:
        return None
    inner = result.get("response")
    if not isinstance(inner, Mapping):
        return None
    return inner


class CodecResultGate:
    """L3 消费复核：调用预期 + profile 身份 + 白名单字段 + status/qualified。"""

    __slots__ = ("_continue_statuses", "_package")

    def __init__(
        self,
        package: CodecInterfacePackage,
        *,
        continue_statuses: Iterable[str] = _DEFAULT_CONTINUE_STATUSES,
    ) -> None:
        if type(package) is not CodecInterfacePackage:
            raise ValueError("codec result gate requires a parsed interface package")
        statuses = frozenset(continue_statuses)
        if not statuses or not statuses <= {
            "SUCCESS",
            "PARTIAL",
            "INVALID",
            "UNSUPPORTED_MESSAGE",
            "UNSUPPORTED_IE",
            "DUPLICATE_IE",
            "NOT_QUALIFIED",
        }:
            raise ValueError("continue_statuses must be a non-empty status subset")
        self._package = package
        self._continue_statuses = statuses

    @classmethod
    def from_interface_package(
        cls, package_root: str | Path
    ) -> "CodecResultGate":
        return cls(load_codec_interface_package(package_root))

    @property
    def package(self) -> CodecInterfacePackage:
        return self._package

    @property
    def continue_statuses(self) -> frozenset[str]:
        return self._continue_statuses

    def check(
        self,
        result: object,
        expectation: CodecCallExpectation,
        *,
        capability_id: str | None = None,
        callable_id: str | None = None,
    ) -> GateDecision:
        """复核一个已返回的 Codec Result；不得重试或再解码。"""

        try:
            if type(expectation) is not CodecCallExpectation:
                return _reject(
                    ProfileGateCode.EXPECTATION_INVALID,
                    "call expectation must be a CodecCallExpectation",
                )
            expectation.validate()
            if capability_id is not None and capability_id != expectation.capability_id:
                return _reject(
                    ProfileGateCode.EXPECTATION_INVALID,
                    "dispatched capability does not match the call expectation",
                )
            if callable_id is not None and callable_id != expectation.callable_id:
                return _reject(
                    ProfileGateCode.EXPECTATION_INVALID,
                    "dispatched callable does not match the call expectation",
                )
            if not isinstance(result, Mapping):
                return _reject(
                    ProfileGateCode.RESULT_INVALID,
                    "codec result must be a JSON object",
                )

            # Provider wire envelope（`ca-client-tools.provider/v2` §4）：成功结果
            # 形如 ``{"httpStatus": 200, "response": <Codec Result>}``。Host/T2
            # 只把内层 Codec Result 交给后继节点；非 200 或不含内层文档一律拒绝。
            document = _unwrap_provider_result(result)
            if document is None:
                return _reject(
                    ProfileGateCode.RESULT_INVALID,
                    "provider result envelope is invalid or not a successful 200",
                )
            result = document

            # L1（消费侧结构复核）：同一发布 Schema 校验封闭结果结构。
            schema_error = self._schema_error(expectation.family, result)
            if schema_error is not None:
                return _reject(ProfileGateCode.RESULT_INVALID, schema_error)

            # ② 协议族身份（N-18-06 错协议族）。
            protocol = result.get("protocol")
            if protocol != expectation.family:
                return _reject(
                    ProfileGateCode.PROTOCOL_MISMATCH,
                    "returned protocol family does not match the call expectation",
                )

            # ④ status 与 qualified 允许位（N-18-04、N-18-05 截断）。
            # 先于 profile 身份判定：截断/非资格化结果按 status 拒绝，不得先被
            # 当作「profile 错配」而掩盖真实的不可继续状态。
            profile = self._profile_of(result, expectation.family)
            status = result.get("status")
            if status == "NOT_QUALIFIED":
                return _reject(
                    ProfileGateCode.NOT_QUALIFIED,
                    "codec result is explicitly NOT_QUALIFIED",
                    profile=str(profile) if profile else None,
                )
            if status not in self._continue_statuses:
                return _reject(
                    ProfileGateCode.STATUS_NOT_ALLOWED,
                    "codec result status does not allow continuation",
                    profile=str(profile) if profile else None,
                )
            qualification = result.get("qualification")
            if not isinstance(qualification, Mapping) or qualification.get(
                "qualified"
            ) is not True:
                return _reject(
                    ProfileGateCode.NOT_QUALIFIED,
                    "codec result is not qualified for business continuation",
                    profile=str(profile) if profile else None,
                )

            # ② profile 身份（N-18-01、N-18-06 D4 当 D1）。
            if profile is None:
                return _reject(
                    ProfileGateCode.RESULT_INVALID,
                    "codec result has no profile identity field",
                )
            if profile not in _PROFILE_DOMAIN[expectation.family]:
                return _reject(
                    ProfileGateCode.RESULT_INVALID,
                    "codec result carries an unknown profile identity",
                    profile=str(profile),
                )
            if profile not in expectation.expected_profiles:
                return _reject(
                    ProfileGateCode.PROFILE_MISMATCH,
                    "returned profile does not match the call expectation",
                    profile=str(profile),
                )

            # ② direction/lifecycle 预期（提供时）。
            if expectation.direction is not None:
                if result.get("direction") != expectation.direction:
                    return _reject(
                        ProfileGateCode.PROFILE_MISMATCH,
                        "returned direction does not match the call expectation",
                        profile=str(profile),
                    )
            if expectation.lifecycle is not None:
                if result.get("lifecycle") != expectation.lifecycle:
                    return _reject(
                        ProfileGateCode.PROFILE_MISMATCH,
                        "returned lifecycle does not match the call expectation",
                        profile=str(profile),
                    )

            # ③ projection 字段全部落在该 profile 的发布白名单内。
            projection = result.get("projection")
            if not isinstance(projection, Mapping):
                return _reject(
                    ProfileGateCode.RESULT_INVALID,
                    "codec result projection must be an object",
                    profile=str(profile),
                )
            ownership = self._package.ownership_for(expectation.family)
            allowed_fields = ownership.fields_for(str(profile))
            unexpected = set(projection) - allowed_fields
            if unexpected:
                return _reject(
                    ProfileGateCode.FIELD_NOT_OWNED,
                    "projection carries field(s) not owned by the returned profile: "
                    + ", ".join(sorted(str(item) for item in unexpected)),
                    profile=str(profile),
                )

            # ③ profile 内 QoS 字段边界（N-18-03 受控注入路径）。
            qos_error = _check_qos_boundary(str(profile), projection)
            if qos_error is not None:
                return _reject(
                    ProfileGateCode.FIELD_NOT_OWNED,
                    qos_error,
                    profile=str(profile),
                )

            # ① PSI/PTI/QFI 关联（提供时）。
            correlation_error = _check_correlation(result, projection, expectation)
            if correlation_error is not None:
                return _reject(
                    ProfileGateCode.PROFILE_MISMATCH,
                    correlation_error,
                    profile=str(profile),
                )

            return GateDecision(allowed=True, profile=str(profile))
        except CodecProfileGateError as error:
            return _reject(error.code, error.message)
        except Exception:  # noqa: BLE001 - 复核异常必须 fail-closed
            return _reject(
                ProfileGateCode.GATE_INTERNAL,
                "codec profile gate failed closed",
            )

    # -- helpers -----------------------------------------------------

    def _schema_error(self, family: str, result: Mapping[str, Any]) -> str | None:
        schema = self._package.schema_for(family)
        if schema is None:
            return None
        try:
            from jsonschema import Draft202012Validator
        except ImportError:  # pragma: no cover - plugins extra 未安装时
            return None
        try:
            Draft202012Validator(dict(schema)).validate(dict(result))
            return None
        except Exception:  # noqa: BLE001 - 结构不符一律拒绝
            return "codec result does not match the published family output schema"

    @staticmethod
    def _profile_of(result: Mapping[str, Any], family: str) -> str | None:
        if family == CODEC_FAMILY_NAS:
            value = result.get("messageType")
        else:
            value = result.get("root")
        return value if isinstance(value, str) else None


def _check_qos_boundary(
    profile: str, projection: Mapping[str, Any]
) -> str | None:
    requested_profiles = {"PDU_SESSION_MODIFICATION_REQUEST"}
    authorized_profiles = {
        "PDU_SESSION_ESTABLISHMENT_ACCEPT",
        "PDU_SESSION_MODIFICATION_COMMAND",
    }
    if profile in requested_profiles:
        flows = projection.get("requestedQosFlows")
        if isinstance(flows, list):
            for flow in flows:
                if isinstance(flow, Mapping) and "fiveQi" in flow:
                    return "Requested QoS flow must not carry an authorization fiveQi"
        if projection.get("requestedQosHasUnauthorizedFiveQi") is True:
            return "Requested QoS carries an unauthorized fiveQi and is not qualified"
    if profile in authorized_profiles:
        flows = projection.get("authorizedQosFlows")
        if isinstance(flows, list):
            for flow in flows:
                if not isinstance(flow, Mapping):
                    continue
                if "fiveQiWithoutAuthorization" in flow:
                    return (
                        "Authorized QoS flow must not carry "
                        "fiveQiWithoutAuthorization"
                    )
                if "fiveQi" not in flow:
                    return "Authorized QoS flow is missing the authorization fiveQi"
    return None


def _check_correlation(
    result: Mapping[str, Any],
    projection: Mapping[str, Any],
    expectation: CodecCallExpectation,
) -> str | None:
    header = result.get("header")
    if expectation.psi is not None or expectation.pti is not None:
        if not isinstance(header, Mapping):
            return "codec result carries no NAS header for PSI/PTI correlation"
        if (
            expectation.psi is not None
            and header.get("pduSessionIdentity") != expectation.psi
        ):
            return "returned PSI does not match the call expectation"
        if (
            expectation.pti is not None
            and header.get("procedureTransactionIdentity") != expectation.pti
        ):
            return "returned PTI does not match the call expectation"
    if expectation.qfi is not None:
        observed: set[int] = set()
        for key in (
            "qosFlows",
            "qosRules",
            "requestedQosFlows",
            "authorizedQosFlows",
            "dlQosFlowPerTnl",
        ):
            entries = projection.get(key)
            if isinstance(entries, list):
                for entry in entries:
                    if isinstance(entry, Mapping) and isinstance(entry.get("qfi"), int):
                        observed.add(int(entry["qfi"]))
        if not observed:
            return "codec result carries no QFI to correlate"
        outside = observed - expectation.qfi
        if outside:
            return "returned QFI is outside the expected association"
    return None
