"""SR-010 M2 gap 1: Host observation material reaches the Provider invocation.

The path under test (no Provider process, no Owner):

    HostObservationMaterials (ArtifactStore bytes)
      -> Runner ActionRequest.artifact_inputs
      -> ActionBoundary (READ only, before IPC)
      -> PluginManager.invoke_tool(artifact_inputs=...)
      -> StdioProviderV2Driver._prepare_arguments
           publish into the invocation's declared private input slot
           and inject only the opaque artifactRef at the binding pointer.

The fake Provider tools driver at Manager level proves the forwarding and the
fail-closed refusals; the v2 driver's own argument preparation proves the store
round-trip and the declared-slot validation.
"""

from __future__ import annotations

import sys
import unittest

from ca_agent_next.artifacts import ArtifactInput, ArtifactLimits, ArtifactStore
from ca_agent_next.plugins import (
    ArtifactSlotSpec,
    PluginError,
    PluginErrorCode,
    PluginManager,
    PluginState,
    ProviderBindingSpec,
    ProviderV2Config,
    StdioProviderV2Driver,
    ToolsExtensionDriver,
)
from ca_agent_next.plugins.manager import ToolOutcome, ToolStatus

NAS_MEDIA = "application/vnd.3gpp.5gnas"
NAS_BYTES = b"\xc1\x01\x06"
PROVIDER_ID = "test.material-provider"


class _MaterialDriver(ToolsExtensionDriver):
    """Fake driver that can take Host observation material (records it)."""

    supports_artifact_inputs = True

    def __init__(self) -> None:
        self._state = PluginState.READY.value
        self.calls: list[dict] = []

    @property
    def plugin_id(self) -> str:
        return PROVIDER_ID

    @property
    def protocol(self) -> str:
        return "fake-provider/v2"

    @property
    def extensions(self) -> frozenset[str]:
        return frozenset({"tools"})

    @property
    def state(self) -> str:
        return self._state

    @property
    def pending_count(self) -> int:
        return 0

    def start(self) -> None:
        self._state = PluginState.READY.value

    def invoke_tool_async(
        self, callable_id, arguments, *, invocation_id, timeout,
        host_invocation=None, artifact_inputs=None,
    ):
        del timeout
        self.calls.append(
            {
                "callableId": callable_id,
                "arguments": dict(arguments),
                "invocationId": invocation_id,
                "hostInvocation": host_invocation,
                "artifactInputs": artifact_inputs,
            }
        )
        return _Immediate(
            ToolOutcome(
                invocation_id=invocation_id,
                callable_id=callable_id,
                status=ToolStatus.RESULT,
                result={"ok": True},
            )
        )

    def dispatch_delivery(self, **_kwargs):  # noqa: ANN003
        raise AssertionError("not used")

    def cancel_operation(self, *_args, **_kwargs):  # noqa: ANN002, ANN003
        raise AssertionError("not used")

    def close(self) -> None:
        self._state = PluginState.STOPPED.value


class _NoMaterialDriver(_MaterialDriver):
    """Fake driver that cannot receive Host observation material."""

    supports_artifact_inputs = False


class _Immediate:
    def __init__(self, outcome: ToolOutcome) -> None:
        self._outcome = outcome
        self.invocation_id = outcome.invocation_id
        self.callable_id = outcome.callable_id

    def done(self) -> bool:
        return True

    def wait(self, timeout=None) -> ToolOutcome:  # noqa: ANN001
        del timeout
        return self._outcome


def _material() -> ArtifactInput:
    return ArtifactInput(slot="n1Message", media_type=NAS_MEDIA, data=NAS_BYTES)


class PluginManagerMaterialForwardingTests(unittest.TestCase):
    def _manager(self, driver) -> PluginManager:  # noqa: ANN001
        manager = PluginManager(object())
        manager.register_driver(driver)
        self.addCleanup(manager.shutdown_all)
        return manager

    def test_material_is_forwarded_to_a_supporting_driver(self) -> None:
        driver = _MaterialDriver()
        manager = self._manager(driver)
        outcome = manager.invoke_tool(
            PROVIDER_ID,
            "test.codec.decode",
            {},
            invocation_id="read-inv-1",
            artifact_inputs=(_material(),),
        )
        self.assertEqual(ToolStatus.RESULT, outcome.status)
        self.assertEqual(1, len(driver.calls))
        self.assertEqual((_material(),), driver.calls[0]["artifactInputs"])
        # No hostInvocation: a READ frame keeps its public shape.
        self.assertIsNone(driver.calls[0]["hostInvocation"])

    def test_material_without_a_supporting_driver_fails_closed(self) -> None:
        driver = _NoMaterialDriver()
        manager = self._manager(driver)
        with self.assertRaises(PluginError) as caught:
            manager.invoke_tool(
                PROVIDER_ID,
                "test.codec.decode",
                {},
                invocation_id="read-inv-1",
                artifact_inputs=(_material(),),
            )
        self.assertEqual(
            PluginErrorCode.BACKEND_OPERATION_UNSUPPORTED, caught.exception.code
        )
        self.assertEqual([], driver.calls)

    def test_material_is_refused_together_with_a_host_invocation(self) -> None:
        driver = _MaterialDriver()
        manager = self._manager(driver)
        with self.assertRaises(PluginError) as caught:
            manager.invoke_tool(
                PROVIDER_ID,
                "test.codec.decode",
                {},
                invocation_id="read-inv-1",
                artifact_inputs=(_material(),),
                host_invocation={"originalInvocationId": "read-inv-1"},
            )
        self.assertEqual(PluginErrorCode.INVALID_ARGUMENT, caught.exception.code)
        self.assertEqual([], driver.calls)

    def test_duplicate_or_malformed_material_is_refused(self) -> None:
        driver = _MaterialDriver()
        manager = self._manager(driver)
        for bad in (
            (_material(), _material()),
            (object(),),
        ):
            with self.assertRaises(PluginError) as caught:
                manager.invoke_tool(
                    PROVIDER_ID,
                    "test.codec.decode",
                    {},
                    invocation_id="read-inv-1",
                    artifact_inputs=bad,  # type: ignore[arg-type]
                )
            self.assertEqual(
                PluginErrorCode.INVALID_ARGUMENT, caught.exception.code
            )
        self.assertEqual([], driver.calls)


class ProviderV2ArgumentPreparationTests(unittest.TestCase):
    """The v2 driver publishes the bytes and injects only the opaque reference."""

    def setUp(self) -> None:
        self.store = ArtifactStore(
            limits=ArtifactLimits(
                max_artifact_bytes=1024,
                max_aggregate_bytes=4096,
                max_attachments=4,
                request_timeout_ms=1000,
                ttl_seconds=60,
            )
        )
        self.addCleanup(self.store.close)
        self.config = ProviderV2Config(
            provider_id=PROVIDER_ID,
            provider_version="1.0.0",
            catalog_version="cat-1",
            executable=sys.executable,
            bindings=(
                ProviderBindingSpec(
                    "test.codec.decode",
                    "codec.nas.5gsm.decode",
                    input_slots=(
                        ArtifactSlotSpec("/n1_sm", "n1Message", NAS_MEDIA, True),
                    ),
                ),
                ProviderBindingSpec("test.plain.read", "plain.read"),
            ),
            artifact_limits=ArtifactLimits(
                max_artifact_bytes=1024,
                max_aggregate_bytes=4096,
                max_attachments=4,
                request_timeout_ms=1000,
                ttl_seconds=60,
            ),
        )
        self.binding = self.config.bindings[0]

    def _driver(self) -> StdioProviderV2Driver:
        driver = StdioProviderV2Driver(self.config)
        driver._store = self.store  # noqa: SLF001 - channel not started here
        return driver

    def test_material_is_published_and_only_the_ref_is_injected(self) -> None:
        driver = self._driver()
        prepared = driver._prepare_arguments(  # noqa: SLF001
            self.binding, {"other": 1}, "read-inv-1", (_material(),)
        )
        self.assertEqual(1, prepared["other"])
        self.assertIn("n1_sm", prepared)
        injected = prepared["n1_sm"]
        self.assertEqual({"artifactRef": injected["artifactRef"]}, injected)
        binding = self.store.binding(injected["artifactRef"])
        self.assertIsNotNone(binding)
        self.assertEqual("n1Message", binding.slot)
        self.assertEqual(NAS_MEDIA, binding.media_type)
        self.assertEqual(
            NAS_BYTES,
            self.store.read_input(
                injected["artifactRef"],
                invocation_id="read-inv-1",
                slot="n1Message",
            ),
        )

    def test_required_input_missing_fails_closed(self) -> None:
        driver = self._driver()
        with self.assertRaises(PluginError) as caught:
            driver._prepare_arguments(  # noqa: SLF001
                self.binding, {}, "read-inv-1", None
            )
        self.assertEqual(
            PluginErrorCode.ARTIFACT_REFERENCE_INVALID, caught.exception.code
        )

    def test_undeclared_material_slot_fails_closed(self) -> None:
        driver = self._driver()
        with self.assertRaises(PluginError) as caught:
            driver._prepare_arguments(  # noqa: SLF001
                self.binding,
                {},
                "read-inv-1",
                (ArtifactInput(slot="otherSlot", media_type=NAS_MEDIA, data=b"x"),),
            )
        self.assertEqual(
            PluginErrorCode.ARTIFACT_REFERENCE_INVALID, caught.exception.code
        )

    def test_media_type_mismatch_fails_closed(self) -> None:
        driver = self._driver()
        with self.assertRaises(PluginError) as caught:
            driver._prepare_arguments(  # noqa: SLF001
                self.binding,
                {},
                "read-inv-1",
                (
                    ArtifactInput(
                        slot="n1Message",
                        media_type="application/vnd.3gpp.ngap",
                        data=b"x",
                    ),
                ),
            )
        self.assertEqual(
            PluginErrorCode.ARTIFACT_REFERENCE_INVALID, caught.exception.code
        )

    def test_material_on_a_non_artifact_binding_fails_closed(self) -> None:
        driver = self._driver()
        plain = self.config.bindings[1]
        with self.assertRaises(PluginError) as caught:
            driver._prepare_arguments(  # noqa: SLF001
                plain, {}, "read-inv-1", (_material(),)
            )
        # The binding declares no private input slot for the material: refuse
        # before publishing anything rather than silently dropping the bytes.
        self.assertEqual(
            PluginErrorCode.ARTIFACT_REFERENCE_INVALID,
            caught.exception.code,
        )

    def test_no_material_keeps_the_read_arguments_unchanged(self) -> None:
        driver = self._driver()
        binding = self.config.bindings[1]
        prepared = driver._prepare_arguments(  # noqa: SLF001
            binding, {"a": 1}, "read-inv-1", None
        )
        self.assertEqual({"a": 1}, prepared)


if __name__ == "__main__":
    unittest.main()
