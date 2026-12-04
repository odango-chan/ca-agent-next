"""SR-026 示例正常 T2 派发入口（examples/codec_read/run.py）单元测试。

这些测试只验证 **example 范围** 的 ``CodecReadEntry``：期望对齐、Host
Invocation 组装、fail-closed 拒绝顺序与受 Guard 的 ``ActionBoundary`` 组合。
真实 Provider 进程路径由 ``scripts/sr026_host_t2_acceptance.py`` 取证；本文件
用注入驱动替身，不代表真实 Provider 结果，也不声明 SR-007 生产组合根。
"""

from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any
from unittest.mock import patch

# 仓库根的 example 包不在 tests top-level dir 下；显式加入 sys.path，保证
# `python -m unittest discover -s tests` 在 Linux/Windows 上都能导入 examples.*。
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ca_agent_next.plugins.driver import PROVIDER_V2_PROTOCOL, ToolsExtensionDriver
from ca_agent_next.plugins.manager import (
    CancelledOutcome,
    DeliveryOutcome,
    ToolOutcome,
    ToolStatus,
)
from ca_agent_next.runtime import (
    CODEC_FAMILY_NAS,
    CODEC_FAMILY_N2,
    ActionBoundary,
    ActionRejectionCode,
    ActionRequest,
    ActionScope,
    ActionStatus,
    CodecCallExpectation,
    CodecHostInput,
    CodecHostInvocation,
    CodecInterfacePackage,
    ProfileGateCode,
    ProfileOwnership,
)
from ca_agent_next.runtime.profile_gate import (
    N2_PROFILE_DOMAIN,
    NAS_PROFILE_DOMAIN,
)
from examples.codec_read import run as codec_read

PROVIDER_ID = "example.codec.provider"
NAS_CAPABILITY = "protocol.nas.5gsm.decode"
NAS_CALLABLE = "ca-client-tools.codec.nas.5gsm.decode"
N2_CAPABILITY = "protocol.ngap.n2-sm-transfer.decode"
N2_CALLABLE = "ca-client-tools.codec.ngap.n2-sm-transfer.decode"
NAS_MEDIA = "application/vnd.3gpp.5gnas"
NGAP_MEDIA = "application/vnd.3gpp.ngap"
NAS_SLOT = "n1Message"
N2_SLOT = "n2Message"
NAS_RUN_ID = "codec-read-unit-run"
NAS_D1 = bytes.fromhex("2e0501d1")
N2_BYTES = b"\x00\x01"

NAS_RESULT: dict[str, Any] = {
    "protocol": CODEC_FAMILY_NAS,
    "messageType": "PDU_SESSION_RELEASE_REQUEST",
    "status": "SUCCESS",
    "qualification": {"qualified": True},
    "projection": {"cause5gsm": 1},
}
N2_RESULT: dict[str, Any] = {
    "protocol": CODEC_FAMILY_N2,
    "root": "PDUSessionResourceSetupRequestTransfer",
    "status": "SUCCESS",
    "qualification": {"qualified": True},
    "projection": {"pduSessionType": 1},
}

_PROVIDER_YAML: dict[str, Any] = {
    "apiVersion": "ca.tool-provider-runtime-binding/v2",
    "providerId": PROVIDER_ID,
    "providerVersion": "3.0.0",
    "protocol": "ca-client-tools.provider/v2",
    "transport": {"type": "stdio", "argv": ["./provider"]},
    "interfacePackagePath": "interface",
    "runtimeBindingsPath": "runtime-bindings.yaml",
    "bindings": [
        {
            "publicCallableId": NAS_CALLABLE,
            "backendOperationId": "protocol.nas.5gsm.decode",
        },
        {
            "publicCallableId": N2_CALLABLE,
            "backendOperationId": "protocol.ngap.n2-sm-transfer.decode",
        },
    ],
}

_BINDINGS_YAML: dict[str, Any] = {
    "apiVersion": "ca.tool-provider-runtime-bindings/v2",
    "providerId": PROVIDER_ID,
    "providerVersion": "3.0.0",
    "interfacePackage": {
        "packageId": "urn:example:codec-interface",
        "version": "3.0.0",
    },
    "bindings": [
        {
            "runtimeOperationId": NAS_CALLABLE,
            "backendOperationId": "protocol.nas.5gsm.decode",
            "effect": "READ",
            "privateArguments": [
                {
                    "name": "n1_sm",
                    "source": "PRIVATE_MATERIAL",
                    "artifact": {
                        "direction": "INPUT",
                        "slot": NAS_SLOT,
                        "mediaType": NAS_MEDIA,
                        "required": True,
                    },
                }
            ],
            "artifactSlots": {
                "inputs": [
                    {
                        "slot": NAS_SLOT,
                        "pointer": "/n1_sm",
                        "mediaType": NAS_MEDIA,
                        "required": True,
                    }
                ],
                "outputs": [],
            },
        },
        {
            "runtimeOperationId": N2_CALLABLE,
            "backendOperationId": "protocol.ngap.n2-sm-transfer.decode",
            "effect": "READ",
            "privateArguments": [
                {
                    "name": "n2_sm",
                    "source": "PRIVATE_MATERIAL",
                    "artifact": {
                        "direction": "INPUT",
                        "slot": N2_SLOT,
                        "mediaType": NGAP_MEDIA,
                        "required": True,
                    },
                },
                {"name": "n2_root", "source": "PRIVATE_MATERIAL"},
            ],
            "artifactSlots": {
                "inputs": [
                    {
                        "slot": N2_SLOT,
                        "pointer": "/n2_sm",
                        "mediaType": NGAP_MEDIA,
                        "required": True,
                    }
                ],
                "outputs": [],
            },
        },
    ],
}


# ---------------------------------------------------------------------------
# 测试替身
# ---------------------------------------------------------------------------


class _FakeArtifactStore:
    def __init__(self) -> None:
        self.created: list[str] = []
        self.published: list[tuple[str, str, str, bytes]] = []
        self.released: list[tuple[str, str]] = []
        self.aborted: list[str] = []
        self.sealed: list[str] = []

    def inputs_for(self, invocation_id: str) -> tuple[object, ...]:
        return ()

    def create_invocation(self, invocation_id: str, *, output_slots=None) -> None:
        self.created.append(invocation_id)

    def publish_input(
        self, invocation_id: str, slot: str, media_type: str, data: bytes
    ) -> None:
        self.published.append((invocation_id, slot, media_type, data))

    def release(self, invocation_id: str, *, reason: str = "released") -> int:
        self.released.append((invocation_id, reason))
        return 0

    def abort_staged(self, invocation_id: str) -> int:
        self.aborted.append(invocation_id)
        return 0

    def seal_invocation(self, invocation_id: str) -> None:
        self.sealed.append(invocation_id)


class _FakeHandle:
    def __init__(self, outcome: ToolOutcome) -> None:
        self._outcome = outcome
        self.invocation_id = outcome.invocation_id
        self.callable_id = outcome.callable_id

    def done(self) -> bool:
        return True

    def wait(self, timeout: float | None = None) -> ToolOutcome:
        return self._outcome


class _FakeProviderDriver(ToolsExtensionDriver):
    """注入驱动替身；只用于验证 example 入口组装，不代表真实 Provider。"""

    def __init__(self, config: Any) -> None:
        self.config = config
        self.result: Mapping[str, Any] = NAS_RESULT
        self.invoke_calls = 0
        self.invoke_kwargs: list[dict[str, Any]] = []
        self.artifact_store = _FakeArtifactStore()
        self._closed = False

    @property
    def plugin_id(self) -> str:
        return self.config.provider_id

    @property
    def protocol(self) -> str:
        return PROVIDER_V2_PROTOCOL

    @property
    def extensions(self) -> frozenset[str]:
        return frozenset({"tools"})

    @property
    def state(self) -> str:
        return "STOPPED" if self._closed else "READY"

    @property
    def pending_count(self) -> int:
        return 0

    @property
    def counters(self) -> Mapping[str, int]:
        return {"invoke": self.invoke_calls}

    def catalog_entries(self) -> Mapping[str, Mapping[str, Any]]:
        return MappingProxyType(
            {
                binding.callable_id: {
                    "backendOperationId": binding.backend_operation_id,
                    "effect": "READ",
                }
                for binding in self.config.bindings
            }
        )

    def binding_status(self, callable_id: str) -> str | None:
        for binding in self.config.bindings:
            if binding.callable_id == callable_id:
                return "READY"
        return None

    def available_callables(self) -> tuple[str, ...]:
        return tuple(binding.callable_id for binding in self.config.bindings)

    def start(self) -> None:
        return None

    def invoke_tool_async(
        self,
        callable_id: str,
        arguments: Mapping[str, Any],
        *,
        invocation_id: str,
        timeout: float,
        private_arguments: Mapping[str, Any] | None = None,
    ):
        self.invoke_calls += 1
        self.invoke_kwargs.append(
            {
                "callable_id": callable_id,
                "invocation_id": invocation_id,
                "private_arguments": private_arguments,
                "arguments": dict(arguments),
            }
        )
        return _FakeHandle(
            ToolOutcome(
                invocation_id=invocation_id,
                callable_id=callable_id,
                status=ToolStatus.RESULT,
                result=copy.deepcopy(dict(self.result)),
                message_id="msg-unit-1",
            )
        )

    def dispatch_delivery(self, **kwargs: Any) -> DeliveryOutcome:
        raise AssertionError("delivery is outside this fake")

    def cancel_operation(self, *args: Any, **kwargs: Any) -> CancelledOutcome:
        raise AssertionError("cancel is outside this fake")

    def close(self) -> None:
        self._closed = True


def _ownership(
    family: str,
    domain: frozenset[str],
    owned_profile: str,
    fields: frozenset[str],
) -> ProfileOwnership:
    profiles = {profile: frozenset() for profile in domain}
    profiles[owned_profile] = fields
    return ProfileOwnership(
        family=family,
        schema_id=f"{family}:v3",
        profiles=MappingProxyType(profiles),
    )


def _interface_package() -> CodecInterfacePackage:
    return CodecInterfacePackage(
        package_id="urn:example:codec-interface",
        version="3.0.0",
        api_version="connectionagent.io/interface-package/2",
        ownership=MappingProxyType(
            {
                CODEC_FAMILY_NAS: _ownership(
                    CODEC_FAMILY_NAS,
                    NAS_PROFILE_DOMAIN,
                    "PDU_SESSION_RELEASE_REQUEST",
                    frozenset({"cause5gsm"}),
                ),
                CODEC_FAMILY_N2: _ownership(
                    CODEC_FAMILY_N2,
                    N2_PROFILE_DOMAIN,
                    "PDUSessionResourceSetupRequestTransfer",
                    frozenset({"pduSessionType"}),
                ),
            }
        ),
        schemas=MappingProxyType({}),
        callables_by_family=MappingProxyType(
            {
                CODEC_FAMILY_NAS: MappingProxyType(
                    {NAS_CAPABILITY: NAS_CALLABLE}
                ),
                CODEC_FAMILY_N2: MappingProxyType(
                    {N2_CAPABILITY: N2_CALLABLE}
                ),
            }
        ),
    )


def _nas_expectation(**overrides: Any) -> CodecCallExpectation:
    values: dict[str, Any] = {
        "capability_id": NAS_CAPABILITY,
        "callable_id": NAS_CALLABLE,
        "family": CODEC_FAMILY_NAS,
        "expected_profiles": frozenset({"PDU_SESSION_RELEASE_REQUEST"}),
        "media_type": NAS_MEDIA,
        "slot": NAS_SLOT,
    }
    values.update(overrides)
    return CodecCallExpectation(**values)


def _n2_expectation(**overrides: Any) -> CodecCallExpectation:
    values: dict[str, Any] = {
        "capability_id": N2_CAPABILITY,
        "callable_id": N2_CALLABLE,
        "family": CODEC_FAMILY_N2,
        "expected_profiles": frozenset(
            {"PDUSessionResourceSetupRequestTransfer"}
        ),
        "media_type": NGAP_MEDIA,
        "slot": N2_SLOT,
    }
    values.update(overrides)
    return CodecCallExpectation(**values)


class CodecReadEntryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="codec-read-entry-test-"))
        self.addCleanup(self._cleanup)
        self.package_root = self.tmp / "package"
        (self.package_root / "interface").mkdir(parents=True)
        (self.package_root / "provider.exe").write_bytes(b"fake-provider")
        self._write_package()
        self.interface = _interface_package()
        self._patch(
            "load_codec_interface_package",
            lambda root: self.interface,
        )
        self._patch("StdioProviderV2Driver", _FakeProviderDriver)

    def _cleanup(self) -> None:
        import shutil

        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write_package(self) -> None:
        (self.package_root / "provider.yaml").write_text(
            json.dumps(_PROVIDER_YAML, indent=2), encoding="utf-8"
        )
        (self.package_root / "runtime-bindings.yaml").write_text(
            json.dumps(_BINDINGS_YAML, indent=2), encoding="utf-8"
        )

    def _patch(self, name: str, value: Any) -> None:
        patcher = patch.object(codec_read, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _build(
        self,
        expectations: Mapping[str, CodecCallExpectation] | None = None,
        **kwargs: Any,
    ) -> Any:
        if expectations is None:
            expectations = {NAS_CAPABILITY: _nas_expectation()}
        return codec_read.CodecReadEntry.build(
            self.package_root,
            catalog_version="3",
            expectations=expectations,
            artifact_root=self.tmp / "artifacts",
            **kwargs,
        )

    @staticmethod
    def _scope(
        capability_id: str | None = NAS_CAPABILITY,
    ) -> ActionScope:
        return ActionScope(
            run_id=NAS_RUN_ID,
            skill_id="codec-read-unit-skill",
            catalog_generation=1,
            business_capabilities=(
                frozenset() if capability_id is None else frozenset({capability_id})
            ),
            system_capabilities=frozenset(),
        )

    @staticmethod
    def _request(
        capability_id: str = NAS_CAPABILITY,
    ) -> ActionRequest:
        return ActionRequest(
            run_id=NAS_RUN_ID,
            catalog_generation=1,
            skill_id="codec-read-unit-skill",
            capability_id=capability_id,
            arguments={},
            correlation_id="codec-read-unit-corr",
        )

    # -- construction -------------------------------------------------

    def test_build_exposes_deployment_and_guarded_boundary(self) -> None:
        entry = self._build()
        self.addCleanup(entry.close)
        self.assertEqual(entry.plugin_id, PROVIDER_ID)
        self.assertEqual(entry.deployment.provider_version, "3.0.0")
        self.assertIs(entry.interface_package, self.interface)
        self.assertEqual(
            entry.boundary.codec_guarded_capabilities,
            frozenset({NAS_CAPABILITY}),
        )
        self.assertEqual(entry.driver.state, "READY")
        self.assertEqual(
            set(entry.catalog_entries), {NAS_CALLABLE, N2_CALLABLE}
        )

    def test_build_rejects_unknown_capability(self) -> None:
        expectation = _nas_expectation(capability_id="protocol.unknown.decode")
        with self.assertRaises(ValueError):
            self._build(expectations={"protocol.unknown.decode": expectation})

    def test_build_rejects_callable_mismatch(self) -> None:
        expectation = _nas_expectation(callable_id=N2_CALLABLE)
        with self.assertRaises(ValueError):
            self._build(expectations={NAS_CAPABILITY: expectation})

    def test_build_rejects_slot_or_media_mismatch(self) -> None:
        for overrides in (
            {"slot": N2_SLOT},
            {"media_type": NGAP_MEDIA},
        ):
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValueError):
                    self._build(
                        expectations={
                            NAS_CAPABILITY: _nas_expectation(**overrides)
                        }
                    )

    def test_build_rejects_undeclared_private_default(self) -> None:
        with self.assertRaises(ValueError):
            self._build(
                private_arguments_by_capability={
                    NAS_CAPABILITY: {"n2_root": "x"}
                }
            )

    def test_build_rejects_non_json_private_default(self) -> None:
        with self.assertRaises(ValueError):
            self._build(
                expectations={N2_CAPABILITY: _n2_expectation()},
                private_arguments_by_capability={
                    N2_CAPABILITY: {"n2_root": object()}
                },
            )

    def test_build_rejects_invalid_expectations_mapping(self) -> None:
        with self.assertRaises(ValueError):
            codec_read.CodecReadEntry.build(
                self.package_root,
                catalog_version="3",
                expectations=["not-a-mapping"],
                artifact_root=self.tmp / "artifacts",
            )

    def test_build_rejects_missing_artifact_root(self) -> None:
        with self.assertRaises(ValueError):
            codec_read.CodecReadEntry.build(
                self.package_root,
                catalog_version="3",
                expectations={NAS_CAPABILITY: _nas_expectation()},
                artifact_root=None,
            )

    # -- allowed dispatch ---------------------------------------------

    def test_dispatch_stages_raw_bytes_and_returns_observation(self) -> None:
        entry = self._build()
        self.addCleanup(entry.close)
        outcome = entry.dispatch(
            self._request(),
            self._scope(),
            inputs={NAS_SLOT: (NAS_MEDIA, NAS_D1)},
        )
        self.assertEqual(outcome.status, ActionStatus.OBSERVATION)
        self.assertEqual(outcome.observation, NAS_RESULT)
        self.assertIsNotNone(outcome.invocation_id)
        assert outcome.invocation_id is not None
        self.assertEqual(len(outcome.invocation_id), 32)
        self.assertEqual(entry.driver.invoke_calls, 1)
        self.assertEqual(
            entry.driver.artifact_store.published,
            [
                (
                    outcome.invocation_id,
                    NAS_SLOT,
                    NAS_MEDIA,
                    NAS_D1,
                )
            ],
        )

    def test_dispatch_uses_explicit_invocation_id(self) -> None:
        entry = self._build()
        self.addCleanup(entry.close)
        outcome = entry.dispatch(
            self._request(),
            self._scope(),
            inputs={NAS_SLOT: (NAS_MEDIA, NAS_D1)},
            invocation_id="unit-invocation-1",
        )
        self.assertEqual(outcome.invocation_id, "unit-invocation-1")

    def test_dispatch_merges_private_defaults_and_override(self) -> None:
        entry = self._build(
            expectations={N2_CAPABILITY: _n2_expectation()},
            private_arguments_by_capability={
                N2_CAPABILITY: {"n2_root": "ROOT-A"}
            },
        )
        self.addCleanup(entry.close)
        entry.driver.result = N2_RESULT
        outcome = entry.dispatch(
            self._request(N2_CAPABILITY),
            self._scope(N2_CAPABILITY),
            inputs={N2_SLOT: (NGAP_MEDIA, N2_BYTES)},
        )
        self.assertEqual(outcome.status, ActionStatus.OBSERVATION)
        self.assertEqual(
            entry.driver.invoke_kwargs[0]["private_arguments"],
            {"n2_root": "ROOT-A"},
        )
        entry.dispatch(
            self._request(N2_CAPABILITY),
            self._scope(N2_CAPABILITY),
            inputs={N2_SLOT: (NGAP_MEDIA, N2_BYTES)},
            private_arguments={"n2_root": "ROOT-B"},
        )
        self.assertEqual(
            entry.driver.invoke_kwargs[1]["private_arguments"],
            {"n2_root": "ROOT-B"},
        )

    def test_dispatch_enforces_l3_gate_after_real_result(self) -> None:
        entry = self._build(
            expectations={
                NAS_CAPABILITY: _nas_expectation(
                    expected_profiles=frozenset(
                        {"PDU_SESSION_RELEASE_COMMAND"}
                    )
                )
            }
        )
        self.addCleanup(entry.close)
        outcome = entry.dispatch(
            self._request(),
            self._scope(),
            inputs={NAS_SLOT: (NAS_MEDIA, NAS_D1)},
        )
        self.assertEqual(outcome.status, ActionStatus.REJECTED)
        self.assertEqual(outcome.code, ProfileGateCode.PROFILE_MISMATCH)
        self.assertIsNone(outcome.observation)
        self.assertEqual(entry.driver.invoke_calls, 1)

    # -- pre-dispatch fail-closed ------------------------------------

    def test_dispatch_rejects_invalid_host_inputs_before_invoke(self) -> None:
        entry = self._build()
        self.addCleanup(entry.close)
        variants: dict[str, Any] = {
            "missing_inputs": None,
            "empty_inputs": {},
            "extra_slot": {
                NAS_SLOT: (NAS_MEDIA, NAS_D1),
                N2_SLOT: (NGAP_MEDIA, N2_BYTES),
            },
            "wrong_media": {NAS_SLOT: (NGAP_MEDIA, NAS_D1)},
            "empty_bytes": {NAS_SLOT: (NAS_MEDIA, b"")},
            "not_tuple": {NAS_SLOT: [NAS_MEDIA, NAS_D1]},
        }
        for name, inputs in variants.items():
            with self.subTest(name=name):
                outcome = entry.dispatch(
                    self._request(), self._scope(), inputs=inputs
                )
                self.assertEqual(outcome.status, ActionStatus.REJECTED)
                self.assertEqual(
                    outcome.code,
                    ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID,
                )
                self.assertIsNone(outcome.observation)
        self.assertEqual(entry.driver.invoke_calls, 0)

    def test_dispatch_rejects_undeclared_call_private_argument(self) -> None:
        entry = self._build()
        self.addCleanup(entry.close)
        outcome = entry.dispatch(
            self._request(),
            self._scope(),
            inputs={NAS_SLOT: (NAS_MEDIA, NAS_D1)},
            private_arguments={"n2_root": "x"},
        )
        self.assertEqual(outcome.code, ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID)
        self.assertEqual(entry.driver.invoke_calls, 0)

    def test_dispatch_rejects_blank_invocation_id(self) -> None:
        entry = self._build()
        self.addCleanup(entry.close)
        outcome = entry.dispatch(
            self._request(),
            self._scope(),
            inputs={NAS_SLOT: (NAS_MEDIA, NAS_D1)},
            invocation_id=" ",
        )
        self.assertEqual(outcome.code, ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID)
        self.assertEqual(entry.driver.invoke_calls, 0)

    def test_dispatch_rejects_inputs_for_unguarded_capability(self) -> None:
        entry = self._build()
        self.addCleanup(entry.close)
        outcome = entry.dispatch(
            self._request(N2_CAPABILITY),
            self._scope(N2_CAPABILITY),
            inputs={N2_SLOT: (NGAP_MEDIA, N2_BYTES)},
        )
        self.assertEqual(outcome.code, ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID)
        self.assertEqual(entry.driver.invoke_calls, 0)

    def test_dispatch_delegates_invalid_request_to_boundary(self) -> None:
        entry = self._build()
        self.addCleanup(entry.close)
        outcome = entry.dispatch(object(), self._scope())  # type: ignore[arg-type]
        self.assertEqual(
            outcome.code, ActionRejectionCode.REQUEST_INVALID
        )
        self.assertEqual(entry.driver.invoke_calls, 0)

    # -- guarded boundary fail-closed ---------------------------------

    def test_boundary_without_host_context_is_rejected_before_invoke(self) -> None:
        entry = self._build()
        self.addCleanup(entry.close)
        outcome = entry.boundary.dispatch(
            self._request(), self._scope()
        )
        self.assertEqual(
            outcome.code, ActionRejectionCode.CODEC_HOST_CONTEXT_MISSING
        )
        self.assertEqual(entry.driver.invoke_calls, 0)

    def test_boundary_without_expectation_is_rejected_before_invoke(self) -> None:
        entry = self._build()
        self.addCleanup(entry.close)
        boundary = ActionBoundary(
            entry.manager,
            plugin_id=entry.plugin_id,
            capability_bindings={NAS_CAPABILITY: NAS_CALLABLE},
            codec_gate=entry.gate,
            codec_expectations={},
            codec_guarded_capabilities=frozenset({NAS_CAPABILITY}),
        )
        outcome = boundary.dispatch(
            self._request(),
            self._scope(),
            codec_invocation=CodecHostInvocation(
                "unit-expectation-missing",
                (CodecHostInput(NAS_SLOT, NAS_MEDIA, NAS_D1),),
            ),
        )
        self.assertEqual(
            outcome.code, ActionRejectionCode.CODEC_EXPECTATION_MISSING
        )
        self.assertEqual(entry.driver.invoke_calls, 0)

    def test_guarded_capability_without_gate_is_rejected_at_construction(
        self,
    ) -> None:
        entry = self._build()
        self.addCleanup(entry.close)
        with self.assertRaises(ValueError):
            ActionBoundary(
                entry.manager,
                plugin_id=entry.plugin_id,
                capability_bindings={NAS_CAPABILITY: NAS_CALLABLE},
                codec_expectations={NAS_CAPABILITY: _nas_expectation()},
                codec_guarded_capabilities=frozenset({NAS_CAPABILITY}),
            )

    # -- lifecycle ----------------------------------------------------

    def test_close_shuts_down_driver(self) -> None:
        entry = self._build()
        entry.close()
        self.assertEqual(entry.driver.state, "STOPPED")


if __name__ == "__main__":
    unittest.main()
