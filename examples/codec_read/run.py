"""SR-026 T2 Codec READ 消费演示启动器（example 范围，非生产组合根）。

本模块**不是** SR-007 的统一 Action Boundary 生产组合根：SR-007 仍为
DRAFT / NOT_STARTED，本文件只在 ``examples/`` 内演示 Host/T2 如何通过**已存在
的生产派发缝** ``ca_agent_next.runtime.ActionBoundary`` 消费官方 Provider
v3.0.0 的 Codec READ：

- 由 :func:`examples.codec_read.provider_package.load_provider_package` 从
  官方已解包 Provider 包装载 Provider 身份、stdio 传输、Interface Package
  与 READ binding（不硬编码 Provider/Callable/Capability ID）；
- 用 ``CodecResultGate``（D-026-P12 L3）与固定调用预期构造 ActionBoundary；
- 真实 ``StdioProviderV2Driver`` 子进程执行 initialize / catalog / invoke，
  Host 负责把 N1/N2 原始字节暂存到 ArtifactStore，并按 Invocation 绑定；
- 不实现 Deterministic Procedure、不进入后继业务节点、不做 Owner mutation。

因此本演示是**证据/演示范围**：没有生产 Host 组合根、没有第二套 Plugin
Manager / Registry / Codec Manager，也不改变 SR-007 的 DRAFT 状态。

Provider 可信部署环境（``CA_OPENAMSM_*``）必须由调用方在 ``build`` **之前**
设置；本模块不读取、不修改、不伪造任何环境变量或凭据。

演示 CLI（从仓根，使用已安装的 ``ca-agent-next`` 与 plugins extra）::

    python -m examples.codec_read.run \
        --provider-package <extracted ca-client-tools_3.0.0_windows_amd64> \
        --catalog-version 3 \
        --family NAS_5GSM \
        --expected-profile PDU_SESSION_RELEASE_REQUEST \
        --input-hex 2e0501d1

退出码：观测成功返回 0；拒绝/失败返回 1；非法 CLI 由 argparse 返回 2。
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import uuid
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any

from ca_agent_next.artifacts import ArtifactLimits
from ca_agent_next.contracts import JSONValue, is_json_value
from ca_agent_next.plugins import PluginManager, PluginTimeouts
from ca_agent_next.plugins.provider_v2 import (
    ProviderLimits,
    ProviderV2Config,
    StdioProviderV2Driver,
)
from ca_agent_next.runtime import (
    ActionBoundary,
    ActionOutcome,
    ActionRejectionCode,
    ActionRequest,
    ActionScope,
    ActionStatus,
    CodecCallExpectation,
    CodecHostInput,
    CodecHostInvocation,
    CodecInterfacePackage,
    CodecProfileGateError,
    CodecResultGate,
    load_codec_interface_package,
)

from .provider_package import ProviderDeployment, load_provider_package

__all__ = ["CodecReadEntry"]

_DEFAULT_REQUEST_TIMEOUT = 20.0


def _non_blank(value: object) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _rejected(
    code: str, *, capability_id: str | None, detail: str
) -> ActionOutcome:
    return ActionOutcome(
        status=ActionStatus.REJECTED,
        code=code,
        capability_id=capability_id,
        detail=detail,
    )


class CodecReadEntry:
    """SR-026 消费演示的最小 Host/T2 正常派发入口（example 范围）。

    组合内容严格限定为“已存在的生产缝 + 官方发布包”：

    - 官方 Provider 包经严格装载得到部署输入；
    - 官方 Interface Package 经 ``load_codec_interface_package`` 解析；
    - ``ActionBoundary`` 注入 L3 ``CodecResultGate``、固定调用预期和受 Guard
      的 Capability 集合；
    - 唯一 ``PluginManager`` 管理真实 ``StdioProviderV2Driver`` 进程。

    本类不注册任何生产 Service、不新增 Skill/Capability/Owner 语义；``close``
    关闭 Manager 与 Provider 进程。
    """

    __slots__ = (
        "_boundary",
        "_capability_bindings",
        "_declared_private",
        "_deployment",
        "_driver",
        "_expectations",
        "_gate",
        "_interface_package",
        "_manager",
        "_private_defaults",
    )

    def __init__(
        self,
        *,
        deployment: ProviderDeployment,
        interface_package: CodecInterfacePackage,
        gate: CodecResultGate,
        expectations: Mapping[str, CodecCallExpectation],
        private_defaults: Mapping[str, Mapping[str, JSONValue]],
        declared_private: Mapping[str, frozenset[str]],
        driver: StdioProviderV2Driver,
        manager: PluginManager,
        boundary: ActionBoundary,
    ) -> None:
        self._deployment = deployment
        self._interface_package = interface_package
        self._gate = gate
        self._expectations = MappingProxyType(dict(expectations))
        self._private_defaults = MappingProxyType(
            {
                capability_id: MappingProxyType(dict(values))
                for capability_id, values in private_defaults.items()
            }
        )
        self._declared_private = MappingProxyType(dict(declared_private))
        self._capability_bindings = MappingProxyType(
            {
                capability_id: expectation.callable_id
                for capability_id, expectation in expectations.items()
            }
        )
        self._driver = driver
        self._manager = manager
        self._boundary = boundary

    # -- construction -------------------------------------------------

    @classmethod
    def build(
        cls,
        package_root: str | Path,
        *,
        catalog_version: str,
        expectations: Mapping[str, CodecCallExpectation],
        artifact_root: str | Path,
        limits: ProviderLimits | None = None,
        artifact_limits: ArtifactLimits | None = None,
        request_timeout: float = _DEFAULT_REQUEST_TIMEOUT,
        private_argument_enums: Mapping[str, tuple[str, ...]] | None = None,
        private_arguments_by_capability: (
            Mapping[str, Mapping[str, JSONValue]] | None
        ) = None,
    ) -> "CodecReadEntry":
        """装载官方 Provider 包、启动真实 Provider 进程并组合演示入口。

        调用方必须在调用本方法**之前**设置 Provider 可信部署所需的
        ``CA_OPENAMSM_*`` 环境（若该 Provider 版本要求）；本方法不设置环境。
        """

        if artifact_root is None:
            raise ValueError("artifact_root is required")
        if not math.isfinite(float(request_timeout)) or float(request_timeout) <= 0:
            raise ValueError("request_timeout must be a finite positive number")
        if limits is not None and not isinstance(limits, ProviderLimits):
            raise ValueError("limits must be ProviderLimits")
        if artifact_limits is not None and not isinstance(
            artifact_limits, ArtifactLimits
        ):
            raise ValueError("artifact_limits must be ArtifactLimits")

        deployment = load_provider_package(
            package_root,
            catalog_version=catalog_version,
            private_argument_enums=private_argument_enums,
        )
        interface_package = load_codec_interface_package(deployment.interface_root)
        gate = CodecResultGate(interface_package)
        validated, private_defaults, declared_private = _validate_expectations(
            deployment=deployment,
            interface_package=interface_package,
            expectations=expectations,
            private_arguments_by_capability=private_arguments_by_capability,
        )

        config = ProviderV2Config(
            provider_id=deployment.provider_id,
            provider_version=deployment.provider_version,
            executable=str(deployment.executable),
            catalog_version=deployment.catalog_version,
            bindings=deployment.bindings,
            args=deployment.args,
            cwd=str(deployment.cwd),
            limits=limits if limits is not None else ProviderLimits(),
            artifact_limits=(
                artifact_limits
                if artifact_limits is not None
                else ArtifactLimits()
            ),
            artifact_root=Path(artifact_root),
            request_timeout=float(request_timeout),
        )
        driver = StdioProviderV2Driver(config)
        manager = PluginManager(
            object(), timeouts=PluginTimeouts(request=float(request_timeout))
        )
        manager.register_driver(driver)
        try:
            boundary = ActionBoundary(
                manager,
                plugin_id=deployment.provider_id,
                capability_bindings={
                    capability_id: expectation.callable_id
                    for capability_id, expectation in validated.items()
                },
                codec_gate=gate,
                codec_expectations=validated,
                codec_guarded_capabilities=frozenset(validated),
            )
        except BaseException:
            manager.shutdown_all()
            raise
        return cls(
            deployment=deployment,
            interface_package=interface_package,
            gate=gate,
            expectations=validated,
            private_defaults=private_defaults,
            declared_private=declared_private,
            driver=driver,
            manager=manager,
            boundary=boundary,
        )

    # -- read-only views ---------------------------------------------

    @property
    def plugin_id(self) -> str:
        return self._deployment.provider_id

    @property
    def deployment(self) -> ProviderDeployment:
        return self._deployment

    @property
    def interface_package(self) -> CodecInterfacePackage:
        return self._interface_package

    @property
    def gate(self) -> CodecResultGate:
        return self._gate

    @property
    def driver(self) -> StdioProviderV2Driver:
        return self._driver

    @property
    def manager(self) -> PluginManager:
        return self._manager

    @property
    def boundary(self) -> ActionBoundary:
        return self._boundary

    @property
    def catalog_entries(self) -> Mapping[str, Mapping[str, Any]]:
        return self._driver.catalog_entries()

    # -- dispatch -----------------------------------------------------

    def dispatch(
        self,
        request: ActionRequest,
        scope: ActionScope,
        *,
        inputs: Mapping[str, tuple[str, bytes]] | None = None,
        private_arguments: Mapping[str, JSONValue] | None = None,
        invocation_id: str | None = None,
    ) -> ActionOutcome:
        """通过 ``ActionBoundary`` 派发一次 Codec READ 演示调用。

        ``inputs`` 只接受该 Capability 发布 binding 的唯一输入 slot，值为
        ``(mediaType, raw_bytes)``；原始字节由 Host 暂存，不进入模型参数。
        任何缺失/多余 slot、mediaType 不符或越权默认参数都在 Provider IPC
        之前拒绝。
        """

        if type(request) is not ActionRequest:
            return self._boundary.dispatch(request, scope)
        capability_id = request.capability_id
        expectation = self._expectations.get(capability_id)
        if expectation is None:
            if inputs:
                return _rejected(
                    ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                    capability_id=capability_id,
                    detail=(
                        "Host raw inputs are only valid for guarded codec "
                        "capabilities"
                    ),
                )
            return self._boundary.dispatch(request, scope)

        if not isinstance(inputs, Mapping):
            return _rejected(
                ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                capability_id=capability_id,
                detail="Host invocation requires exactly one raw input slot",
            )
        expected_slot = expectation.slot
        keys = set(inputs)
        if keys != {expected_slot}:
            detail = (
                "Host invocation is missing the expected input slot"
                if expected_slot not in keys
                else "Host invocation carries unexpected input slot(s)"
            )
            return _rejected(
                ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                capability_id=capability_id,
                detail=detail,
            )
        raw_input = inputs[expected_slot]
        if type(raw_input) is not tuple or len(raw_input) != 2:
            return _rejected(
                ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                capability_id=capability_id,
                detail="Host input must be a (mediaType, bytes) tuple",
            )
        media_type, data = raw_input
        if (
            not _non_blank(media_type)
            or not isinstance(data, bytes)
            or not data
        ):
            return _rejected(
                ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                capability_id=capability_id,
                detail="Host input is missing mediaType/bytes",
            )
        if media_type != expectation.media_type:
            return _rejected(
                ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                capability_id=capability_id,
                detail="Host input mediaType does not match the call expectation",
            )

        if invocation_id is None:
            invocation_id = uuid.uuid4().hex
        elif not _non_blank(invocation_id):
            return _rejected(
                ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                capability_id=capability_id,
                detail="Host invocation ID must be a non-empty string",
            )

        declared = self._declared_private.get(capability_id, frozenset())
        merged: dict[str, JSONValue] = dict(
            self._private_defaults.get(capability_id, {})
        )
        if private_arguments is not None:
            if not isinstance(private_arguments, Mapping):
                return _rejected(
                    ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                    capability_id=capability_id,
                    detail="Host private arguments must be a JSON object",
                )
            for name, value in private_arguments.items():
                if name not in declared:
                    return _rejected(
                        ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                        capability_id=capability_id,
                        detail=(
                            "Host private argument is not declared by the "
                            "deployment binding"
                        ),
                    )
                merged[name] = value

        context = CodecHostInvocation(
            invocation_id=invocation_id,
            inputs=(
                CodecHostInput(
                    slot=expected_slot,
                    media_type=media_type,
                    data=data,
                ),
            ),
            private_arguments=merged or None,
        )
        return self._boundary.dispatch(
            request, scope, codec_invocation=context
        )

    # -- lifecycle ----------------------------------------------------

    def close(self) -> None:
        """关闭唯一 Plugin Manager 与真实 Provider 进程（幂等尽力而为）。"""

        self._manager.shutdown_all()


# ---------------------------------------------------------------------------
# 期望校验（fail-closed）
# ---------------------------------------------------------------------------


def _validate_expectations(
    *,
    deployment: ProviderDeployment,
    interface_package: CodecInterfacePackage,
    expectations: Mapping[str, CodecCallExpectation],
    private_arguments_by_capability: (
        Mapping[str, Mapping[str, JSONValue]] | None
    ),
) -> tuple[
    dict[str, CodecCallExpectation],
    dict[str, dict[str, JSONValue]],
    dict[str, frozenset[str]],
]:
    """把 Host 固定调用预期对齐到**同一份已发布包**，任何不一致即拒绝。"""

    if not isinstance(expectations, Mapping):
        raise ValueError("expectations must be a mapping")
    callable_bindings = {
        binding.callable_id: binding for binding in deployment.bindings
    }
    validated: dict[str, CodecCallExpectation] = {}
    declared_private: dict[str, frozenset[str]] = {}
    for capability_id, expectation in expectations.items():
        if not _non_blank(capability_id):
            raise ValueError(
                "expectation capability IDs must be non-empty strings"
            )
        if type(expectation) is not CodecCallExpectation:
            raise ValueError(
                "expectations must map to CodecCallExpectation instances"
            )
        try:
            expectation.validate()
        except CodecProfileGateError:
            raise ValueError(
                "codec call expectation is invalid"
            ) from None
        if expectation.capability_id != capability_id:
            raise ValueError(
                "codec call expectation capability ID does not match its key"
            )
        family_map = interface_package.callables_by_family.get(
            expectation.family
        )
        if not isinstance(family_map, Mapping):
            raise ValueError(
                "codec call expectation family is not published by the "
                "interface package"
            )
        published_callable = family_map.get(capability_id)
        if published_callable is None:
            raise ValueError(
                "codec call expectation capability is not published by the "
                "interface package"
            )
        if expectation.callable_id != published_callable:
            raise ValueError(
                "codec call expectation callable does not match the published "
                "callable"
            )
        binding = callable_bindings.get(expectation.callable_id)
        if binding is None:
            raise ValueError(
                "codec call expectation callable has no deployment binding"
            )
        if len(binding.input_slots) != 1:
            raise ValueError(
                "this demo supports exactly one input artifact slot per "
                "Codec READ binding"
            )
        slot = binding.input_slots[0]
        if (
            slot.slot != expectation.slot
            or slot.media_type != expectation.media_type
        ):
            raise ValueError(
                "codec call expectation slot/mediaType does not match the "
                "deployment binding"
            )
        validated[capability_id] = expectation
        declared_private[capability_id] = frozenset(
            spec.name for spec in binding.private_arguments
        )

    defaults: dict[str, dict[str, JSONValue]] = {}
    if private_arguments_by_capability is not None:
        if not isinstance(private_arguments_by_capability, Mapping):
            raise ValueError(
                "private_arguments_by_capability must be a mapping"
            )
        for capability_id, values in private_arguments_by_capability.items():
            if capability_id not in validated:
                raise ValueError(
                    "private argument defaults reference an unknown codec "
                    "capability"
                )
            if not isinstance(values, Mapping):
                raise ValueError(
                    "private argument defaults must be JSON objects"
                )
            declared = declared_private[capability_id]
            resolved: dict[str, JSONValue] = {}
            for name, value in values.items():
                if not _non_blank(name):
                    raise ValueError(
                        "private argument default names must be non-empty "
                        "strings"
                    )
                if name not in declared:
                    raise ValueError(
                        "private argument default is not declared by the "
                        "deployment binding"
                    )
                try:
                    valid = is_json_value(value)
                except Exception:  # noqa: BLE001 - 非法值统一 fail-closed
                    valid = False
                if not valid:
                    raise ValueError(
                        "private argument default must be a JSON value"
                    )
                resolved[name] = value
            defaults[capability_id] = resolved
    return validated, defaults, declared_private


# ---------------------------------------------------------------------------
# 演示 CLI（从仓根 ``python -m examples.codec_read.run``）
# ---------------------------------------------------------------------------


def _json_argument(raw: str) -> JSONValue:
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


def _published_single(
    interface_package: CodecInterfacePackage,
    family: str,
) -> tuple[str, str]:
    mapping = interface_package.callables_by_family.get(family)
    if not isinstance(mapping, Mapping) or len(mapping) != 1:
        raise SystemExit(
            f"interface package must publish exactly one callable for {family}"
        )
    capability_id, callable_id = next(iter(mapping.items()))
    return capability_id, callable_id


def _observation_document(
    observation: Mapping[str, Any] | None,
) -> Mapping[str, Any] | None:
    if not isinstance(observation, Mapping):
        return None
    if "httpStatus" in observation or "response" in observation:
        if observation.get("problem") is not None:
            return None
        status = observation.get("httpStatus")
        if not isinstance(status, int) or isinstance(status, bool):
            return None
        if not 200 <= status <= 299:
            return None
        inner = observation.get("response")
        return inner if isinstance(inner, Mapping) else None
    return observation


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider-package", required=True)
    parser.add_argument("--catalog-version", default="3")
    parser.add_argument(
        "--family",
        required=True,
        choices=("NAS_5GSM", "NGAP_N2_SM_TRANSFER"),
    )
    parser.add_argument(
        "--expected-profile",
        action="append",
        required=True,
        help="repeatable expected profile (NAS messageType or N2 root)",
    )
    parser.add_argument("--input-hex", required=True)
    parser.add_argument(
        "--private-argument",
        action="append",
        default=[],
        metavar="NAME=JSON",
        help="Host private argument (repeatable)",
    )
    parser.add_argument("--artifact-root", default=None)
    parser.add_argument("--request-timeout", type=float, default=20.0)
    args = parser.parse_args(argv)

    # 只读预装载用于从同一发布包派生 Family → Function 身份（不启动进程）。
    deployment = load_provider_package(
        args.provider_package, catalog_version=args.catalog_version
    )
    interface_package = load_codec_interface_package(deployment.interface_root)
    capability_id, callable_id = _published_single(
        interface_package, args.family
    )
    binding = next(
        binding
        for binding in deployment.bindings
        if binding.callable_id == callable_id
    )
    if len(binding.input_slots) != 1:
        raise SystemExit("binding must declare exactly one input artifact slot")
    slot = binding.input_slots[0]
    expectation = CodecCallExpectation(
        capability_id=capability_id,
        callable_id=callable_id,
        family=args.family,
        expected_profiles=frozenset(args.expected_profile),
        media_type=slot.media_type,
        slot=slot.slot,
    )
    private: dict[str, JSONValue] = {}
    for item in args.private_argument:
        name, separator, raw_value = item.partition("=")
        if not separator or not name:
            raise SystemExit("--private-argument must be NAME=JSON")
        private[name] = _json_argument(raw_value)

    import tempfile

    tmp = tempfile.mkdtemp(prefix="codec-read-demo-")
    artifact_root = (
        Path(args.artifact_root) if args.artifact_root else Path(tmp) / "artifacts"
    )
    try:
        entry = CodecReadEntry.build(
            args.provider_package,
            catalog_version=args.catalog_version,
            expectations={capability_id: expectation},
            artifact_root=artifact_root,
            request_timeout=args.request_timeout,
            private_arguments_by_capability=(
                {capability_id: private} if private else None
            ),
        )
        try:
            request = ActionRequest(
                run_id="codec-read-demo-run",
                catalog_generation=1,
                skill_id="codec-read-demo-skill",
                capability_id=capability_id,
                arguments={},
                correlation_id="codec-read-demo-corr",
            )
            scope = ActionScope(
                run_id="codec-read-demo-run",
                skill_id="codec-read-demo-skill",
                catalog_generation=1,
                business_capabilities=frozenset({capability_id}),
                system_capabilities=frozenset(),
            )
            outcome = entry.dispatch(
                request,
                scope,
                inputs={slot.slot: (slot.media_type, bytes.fromhex(args.input_hex))},
            )
            document = _observation_document(outcome.observation)
            print(
                json.dumps(
                    {
                        "provider_id": entry.plugin_id,
                        "provider_version": entry.deployment.provider_version,
                        "capability_id": capability_id,
                        "callable_id": callable_id,
                        "status": outcome.status,
                        "code": outcome.code,
                        "invocation_id": outcome.invocation_id,
                        "profile": (
                            None
                            if document is None
                            else document.get("messageType")
                            or document.get("root")
                        ),
                        "observation_status": (
                            None if document is None else document.get("status")
                        ),
                        "detail": outcome.detail,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0 if outcome.status == ActionStatus.OBSERVATION else 1
        finally:
            entry.close()
    finally:
        import shutil

        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
