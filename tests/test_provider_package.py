"""SR-026 示例 Provider 包装载器（examples/codec_read/provider_package.py）测试。

覆盖严格 fail-closed 语义：发布身份、stdio 传输、相对路径包含、可执行文件
解析、READ-only binding、Artifact slot 与私有参数一致性、重复声明与摘要字段。
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from examples.codec_read.provider_package import (
    ProviderDeployment,
    load_provider_package,
)


def _provider_payload() -> dict[str, Any]:
    return {
        "apiVersion": "ca.tool-provider-runtime-binding/v2",
        "providerId": "example.provider.sbi",
        "providerVersion": "9.9.9",
        "protocol": "ca-client-tools.provider/v2",
        "backendCatalogDigest": "sha256:" + "a" * 64,
        "transport": {
            "type": "stdio",
            "argv": ["./bin/provider", "serve", "--flag"],
        },
        "interfacePackagePath": "interface",
        "interfaceSnapshotDigest": "sha256:" + "b" * 64,
        "runtimeBindingsPath": "runtime-bindings.yaml",
        "bindings": [
            {
                "publicCallableId": "example.codec.nas.decode",
                "backendOperationId": "protocol.nas.decode",
            }
        ],
    }


def _bindings_payload() -> dict[str, Any]:
    return {
        "apiVersion": "ca.tool-provider-runtime-bindings/v2",
        "providerId": "example.provider.sbi",
        "providerVersion": "9.9.9",
        "interfacePackage": {
            "packageId": "urn:example:interface",
            "version": "9.9.9",
        },
        "bindings": [
            {
                "runtimeBindingId": "example-codec-nas-decode",
                "runtimeOperationId": "example.codec.nas.decode",
                "backendOperationId": "protocol.nas.decode",
                "effect": "READ",
                "privateArguments": [
                    {
                        "name": "n1_sm",
                        "source": "PRIVATE_MATERIAL",
                        "artifact": {
                            "direction": "INPUT",
                            "slot": "n1Message",
                            "mediaType": "application/vnd.3gpp.5gnas",
                            "required": True,
                        },
                    },
                    {
                        "name": "root",
                        "source": "PRIVATE_MATERIAL",
                        "required": False,
                    },
                ],
                "artifactSlots": {
                    "inputs": [
                        {
                            "slot": "n1Message",
                            "pointer": "/n1_sm",
                            "mediaType": "application/vnd.3gpp.5gnas",
                            "required": True,
                        }
                    ],
                    "outputs": [],
                },
            }
        ],
    }


class _PackageFixture:
    """在临时目录写一份最小但结构完整的已解包 Provider 包。"""

    def __init__(self, testcase: unittest.TestCase) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="provider-package-test-"))
        testcase.addCleanup(self._cleanup)
        (self.root / "interface").mkdir()
        (self.root / "bin").mkdir()
        (self.root / "bin" / "provider.exe").write_bytes(b"fake-provider")
        self.provider = _provider_payload()
        self.bindings = _bindings_payload()
        self.write()

    def _cleanup(self) -> None:
        import shutil

        shutil.rmtree(self.root, ignore_errors=True)

    def write(self) -> None:
        (self.root / "provider.yaml").write_text(
            json.dumps(self.provider, indent=2), encoding="utf-8"
        )
        (self.root / "runtime-bindings.yaml").write_text(
            json.dumps(self.bindings, indent=2), encoding="utf-8"
        )

    def binding(self) -> dict[str, Any]:
        return self.bindings["bindings"][0]

    def load(self, **kwargs: Any) -> ProviderDeployment:
        return load_provider_package(
            self.root, catalog_version="3", **kwargs
        )


class ProviderPackageLoadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = _PackageFixture(self)

    def test_valid_package_parses_identity_transport_and_bindings(self) -> None:
        deployment = self.fixture.load()
        self.assertIsInstance(deployment, ProviderDeployment)
        self.assertEqual(deployment.provider_id, "example.provider.sbi")
        self.assertEqual(deployment.provider_version, "9.9.9")
        self.assertEqual(deployment.catalog_version, "3")
        self.assertEqual(deployment.package_root, self.fixture.root.resolve())
        self.assertEqual(deployment.cwd, self.fixture.root.resolve())
        self.assertEqual(
            deployment.executable,
            (self.fixture.root / "bin" / "provider.exe").resolve(),
        )
        self.assertEqual(deployment.args, ("serve", "--flag"))
        self.assertEqual(
            deployment.interface_root,
            (self.fixture.root / "interface").resolve(),
        )
        self.assertEqual(
            deployment.callable_ids, frozenset({"example.codec.nas.decode"})
        )
        self.assertEqual(
            deployment.interface_snapshot_digest, "sha256:" + "b" * 64
        )
        self.assertEqual(
            deployment.backend_catalog_digest, "sha256:" + "a" * 64
        )
        self.assertEqual(len(deployment.bindings), 1)
        binding = deployment.bindings[0]
        self.assertEqual(binding.callable_id, "example.codec.nas.decode")
        self.assertEqual(binding.backend_operation_id, "protocol.nas.decode")
        self.assertEqual(binding.effect, "READ")
        self.assertEqual(len(binding.input_slots), 1)
        self.assertEqual(binding.input_slots[0].slot, "n1Message")
        self.assertEqual(binding.input_slots[0].pointer, "/n1_sm")
        self.assertEqual(
            [spec.name for spec in binding.private_arguments], ["root"]
        )
        self.assertFalse(binding.private_arguments[0].required)

    def test_digests_are_optional(self) -> None:
        self.fixture.provider.pop("interfaceSnapshotDigest")
        self.fixture.provider.pop("backendCatalogDigest")
        self.fixture.write()
        deployment = self.fixture.load()
        self.assertIsNone(deployment.interface_snapshot_digest)
        self.assertIsNone(deployment.backend_catalog_digest)

    def test_private_argument_enums_are_injected(self) -> None:
        deployment = self.fixture.load(
            private_argument_enums={"root": ("root-a", "root-b")}
        )
        spec = deployment.bindings[0].private_arguments[0]
        self.assertEqual(spec.allowed_values, ("root-a", "root-b"))

    def test_provider_id_is_not_hardcoded(self) -> None:
        self.fixture.provider["providerId"] = "another.vendor.provider"
        self.fixture.bindings["providerId"] = "another.vendor.provider"
        self.fixture.provider["bindings"] = [
            {
                "publicCallableId": "another.vendor.read",
                "backendOperationId": "another.backend.read",
            }
        ]
        self.fixture.bindings["bindings"][0][
            "runtimeOperationId"
        ] = "another.vendor.read"
        self.fixture.bindings["bindings"][0][
            "backendOperationId"
        ] = "another.backend.read"
        self.fixture.write()
        deployment = self.fixture.load()
        self.assertEqual(deployment.provider_id, "another.vendor.provider")
        self.assertEqual(
            deployment.callable_ids, frozenset({"another.vendor.read"})
        )

    def test_output_slots_are_parsed(self) -> None:
        self.fixture.binding()["artifactSlots"]["outputs"] = [
            {
                "slot": "decoded",
                "pointer": "/decoded",
                "mediaType": "application/json",
                "required": False,
            }
        ]
        self.fixture.write()
        deployment = self.fixture.load()
        outputs = deployment.bindings[0].output_slots
        self.assertEqual(len(outputs), 1)
        self.assertEqual(outputs[0].slot, "decoded")
        self.assertFalse(outputs[0].required)


class ProviderPackageRejectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = _PackageFixture(self)

    def _expect_value_error(self) -> None:
        self.fixture.write()
        with self.assertRaises(ValueError):
            self.fixture.load()

    def test_rejects_wrong_provider_api_version(self) -> None:
        self.fixture.provider["apiVersion"] = "ca.tool-provider-runtime-binding/v1"
        self._expect_value_error()

    def test_rejects_wrong_protocol(self) -> None:
        self.fixture.provider["protocol"] = "ca-client-tools.provider/v1"
        self._expect_value_error()

    def test_rejects_non_stdio_transport(self) -> None:
        self.fixture.provider["transport"]["type"] = "http"
        self._expect_value_error()

    def test_rejects_empty_argv(self) -> None:
        self.fixture.provider["transport"]["argv"] = []
        self._expect_value_error()

    def test_rejects_absolute_interface_package_path(self) -> None:
        self.fixture.provider["interfacePackagePath"] = "C:\\outside\\interface"
        self._expect_value_error()

    def test_rejects_escaping_relative_interface_path(self) -> None:
        self.fixture.provider["interfacePackagePath"] = "../interface"
        self._expect_value_error()

    def test_rejects_missing_interface_directory(self) -> None:
        self.fixture.provider["interfacePackagePath"] = "missing-interface"
        self._expect_value_error()

    def test_rejects_missing_executable(self) -> None:
        self.fixture.provider["transport"]["argv"] = ["./bin/missing"]
        self._expect_value_error()

    def test_rejects_executable_outside_package(self) -> None:
        self.fixture.provider["transport"]["argv"] = ["../outside"]
        self._expect_value_error()

    def test_rejects_missing_runtime_bindings_file(self) -> None:
        (self.fixture.root / "runtime-bindings.yaml").unlink()
        with self.assertRaises(ValueError):
            self.fixture.load()

    def test_rejects_wrong_bindings_api_version(self) -> None:
        self.fixture.bindings["apiVersion"] = "ca.tool-provider-runtime-bindings/v1"
        self._expect_value_error()

    def test_rejects_provider_id_mismatch(self) -> None:
        self.fixture.bindings["providerId"] = "other.provider"
        self._expect_value_error()

    def test_rejects_provider_version_mismatch(self) -> None:
        self.fixture.bindings["providerVersion"] = "0.0.1"
        self._expect_value_error()

    def test_rejects_empty_interface_package_identity(self) -> None:
        self.fixture.bindings["interfacePackage"]["packageId"] = " "
        self._expect_value_error()

    def test_rejects_empty_binding_list(self) -> None:
        self.fixture.bindings["bindings"] = []
        self._expect_value_error()

    def test_rejects_effect_other_than_read(self) -> None:
        self.fixture.binding()["effect"] = "MUTATION"
        self._expect_value_error()

    def test_rejects_duplicate_callable_ids(self) -> None:
        duplicate = json.loads(json.dumps(self.fixture.binding()))
        duplicate["backendOperationId"] = "protocol.nas.decode.2"
        self.fixture.bindings["bindings"].append(duplicate)
        self._expect_value_error()

    def test_rejects_duplicate_private_argument_names(self) -> None:
        self.fixture.binding()["privateArguments"].append(
            {"name": "root", "source": "PRIVATE_MATERIAL"}
        )
        self._expect_value_error()

    def test_rejects_artifact_slot_media_type_mismatch(self) -> None:
        self.fixture.binding()["privateArguments"][0]["artifact"][
            "mediaType"
        ] = "application/json"
        self._expect_value_error()

    def test_rejects_artifact_slot_required_mismatch(self) -> None:
        self.fixture.binding()["privateArguments"][0]["artifact"][
            "required"
        ] = False
        self._expect_value_error()

    def test_rejects_artifact_slot_pointer_mismatch(self) -> None:
        self.fixture.binding()["privateArguments"][0]["artifact"][
            "pointer"
        ] = "/other"
        self._expect_value_error()

    def test_rejects_unreferenced_input_slot(self) -> None:
        self.fixture.binding()["privateArguments"] = [
            spec
            for spec in self.fixture.binding()["privateArguments"]
            if spec.get("artifact") is None
        ]
        self._expect_value_error()

    def test_rejects_duplicate_artifact_slot_reference(self) -> None:
        duplicate = json.loads(
            json.dumps(self.fixture.binding()["privateArguments"][0])
        )
        duplicate["name"] = "n1_sm_again"
        self.fixture.binding()["privateArguments"].append(duplicate)
        self._expect_value_error()

    def test_rejects_provider_bindings_cross_check_mismatch(self) -> None:
        self.fixture.provider["bindings"][0][
            "backendOperationId"
        ] = "protocol.other.decode"
        self._expect_value_error()

    def test_rejects_invalid_private_argument_enums(self) -> None:
        with self.assertRaises(ValueError):
            self.fixture.load(private_argument_enums={"root": ["a", "b"]})

    def test_rejects_duplicate_private_argument_enums_entries(self) -> None:
        with self.assertRaises(ValueError):
            self.fixture.load(
                private_argument_enums={"root": ("a", "a")}
            )

    def test_rejects_invalid_yaml_document(self) -> None:
        (self.fixture.root / "provider.yaml").write_text(
            ":::not yaml::: [", encoding="utf-8"
        )
        with self.assertRaises(ValueError):
            self.fixture.load()


if __name__ == "__main__":
    unittest.main()
