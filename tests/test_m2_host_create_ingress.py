"""SR-010 / issue #94: M2 Host create-ingress harness tests.

The full lab-free E2E (real plugin binary subprocess + real PluginManager +
AgentHost) is exercised by ``scripts/e2e/m2_host_create_ingress.py`` and is
opt-in here because it needs a built Go binary:

    CA_M2_PLUGIN_SOURCE=/path/to/ca-openamsm-plugin@c821f4e0 \
    CA_M2_PROVIDER_BINDINGS=/path/to/runtime-bindings.yaml \
    uv run --with h2 python -m unittest tests.test_m2_host_create_ingress

The default tests cover the harness's wire construction, the labelled test
doubles' contract, and the fixture Skill admission path. They do not start a
process and are not an Owner/5GC E2E.
"""

from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_ROOT = REPO_ROOT / "src"
TESTS_DIR = Path(__file__).resolve().parent
for path in (str(SRC_ROOT), str(TESTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

from ca_agent_next.runtime import (  # noqa: E402
    OwnerOutcomeCoordinator,
    OwnerOutcomeStatus,
    ProviderOwnerEvidenceSource,
)

_SPEC = importlib.util.spec_from_file_location(
    "m2_host_create_ingress",
    REPO_ROOT / "scripts" / "e2e" / "m2_host_create_ingress.py",
)
assert _SPEC is not None and _SPEC.loader is not None
HARNESS = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = HARNESS  # dataclasses resolve their module at import
_SPEC.loader.exec_module(HARNESS)


class MultipartRequestTests(unittest.TestCase):
    def test_create_request_is_multipart_with_json_and_n1_parts(self) -> None:
        body, content_type = HARNESS.build_multipart_request(
            request_json=HARNESS.CREATE_REQUEST_JSON,
            n1_bytes=bytes.fromhex(HARNESS.N1_CREATE_REQUEST_HEX),
        )
        self.assertTrue(content_type.startswith("multipart/related; boundary="))
        boundary = content_type.split("boundary=", 1)[1]
        self.assertIn(b"--" + boundary.encode("ascii"), body)
        # The JSON part and the N1 part carry the Mock-AMF content-id.
        self.assertIn(b"Content-ID: <root>", body)
        self.assertIn(b"Content-ID: <5gnas-sm>", body)
        self.assertIn(b"Content-Type: application/vnd.3gpp.5gnas", body)
        self.assertIn(b'"n1SmMsg": {"contentId": "5gnas-sm"}', body)

    def test_n1_create_bytes_are_the_5gsm_establishment_request_header(self) -> None:
        n1 = bytes.fromhex(HARNESS.N1_CREATE_REQUEST_HEX)
        # 5GSM EPD 0x2e, PSI 6, PTI 1, message type 0xc1 (Establishment Request).
        self.assertEqual([0x2E, 0x06, 0x01, 0xC1], list(n1[:4]))
        self.assertIn("EncodeEstablishmentRequest", HARNESS.N1_CREATE_REQUEST_PROVENANCE)

    def test_multipart_response_decoder_keeps_bytes_verbatim(self) -> None:
        boundary = "test-boundary"
        payload = b'{"statusCode":201}'
        binary = bytes.fromhex(HARNESS.N1_RESPONSE_ACCEPT_TEST_DOUBLE.hex())
        body = (
            b"--"
            + boundary.encode()
            + b"\r\nContent-Type: application/json\r\n\r\n"
            + payload
            + b"\r\n--"
            + boundary.encode()
            + b"\r\nContent-Type: application/vnd.3gpp.5gnas\r\n\r\n"
            + binary
            + b"\r\n--"
            + boundary.encode()
            + b"--\r\n"
        )
        decoded = HARNESS.decode_multipart_response(
            f"multipart/related; boundary={boundary}", body
        )
        self.assertEqual(payload, decoded["jsonPart"]["payload"])
        self.assertEqual(binary, decoded["parts"][0]["payload"])


class FakeOwnerEvidenceTests(unittest.TestCase):
    def test_fake_receipt_projects_through_the_real_evidence_port(self) -> None:
        identity = HARNESS.FakeOwnerIdentity(
            supi="imsi-001010000000001",
            psi=6,
            session_ref="session-ref-1",
            session_generation="1",
            correlation_id="req-1",
        )
        source = ProviderOwnerEvidenceSource(
            HARNESS.FakeTypedProviderResponses(identity=identity)
        )
        evidence = source.fetch("host-orig-1")
        self.assertIsNotNone(evidence)
        assert evidence is not None
        self.assertEqual(
            "openamsm.mas-mutation-receipt/v1",
            evidence.receipt["schemaVersion"],
        )
        self.assertEqual("host-orig-1", evidence.receipt["originalInvocationId"])

    def test_fake_receipt_is_committed_but_labelled_test_double(self) -> None:
        identity = HARNESS.FakeOwnerIdentity(
            supi="imsi-001010000000001",
            psi=6,
            session_ref="session-ref-1",
            session_generation="1",
            correlation_id="req-1",
        )
        raw = HARNESS.FakeTypedProviderResponses(identity=identity).fetch_response(
            "host-orig-1"
        )
        receipt = raw["observation"]["receipt"]
        self.assertEqual("COMMITTED", receipt["state"])
        self.assertTrue(receipt["owner"]["buildIdentity"].startswith("TEST-DOUBLE"))
        # The caller must never mistake this for real Owner evidence.
        self.assertEqual("sha256:test-double-fake-owner-result", receipt["resultDigest"])

    def test_fixture_skill_is_admitted_by_the_real_assurance_path(self) -> None:
        with tempfile.TemporaryDirectory(prefix="m2-fixture-skill-") as tmp:
            package_root = HARNESS.build_fixture_skill_package(Path(tmp))
            assurance = HARNESS.build_fixture_assurance(package_root.parent)
        self.assertEqual(HARNESS.FIXTURE_SKILL_ID, assurance.skill_id)
        self.assertEqual(
            {HARNESS.MUTATION_CAPABILITY, HARNESS.READ_CAPABILITY},
            set(assurance.business_capability_ids),
        )


@unittest.skipUnless(
    os.environ.get("CA_M2_E2E") == "1"
    and os.environ.get("CA_M2_PLUGIN_SOURCE")
    and os.environ.get("CA_M2_PROVIDER_BINDINGS"),
    "set CA_M2_E2E=1, CA_M2_PLUGIN_SOURCE and CA_M2_PROVIDER_BINDINGS to run "
    "the real-plugin subprocess E2E",
)
class RealPluginIngressE2ETests(unittest.TestCase):
    def test_create_ingress_reaches_a_201_sbi_response(self) -> None:
        with tempfile.TemporaryDirectory(prefix="m2-e2e-") as tmp:
            work_root = Path(tmp) / "work"
            work_root.mkdir()
            provenance = HARNESS.prepare_plugin_package(
                plugin_source=Path(os.environ["CA_M2_PLUGIN_SOURCE"]),
                plugin_package=None,
                work_root=work_root,
            )
            bindings = HARNESS.load_provider_bindings(
                Path(os.environ["CA_M2_PROVIDER_BINDINGS"])
            )
            result = HARNESS.run_create_ingress(
                package_root=Path(provenance["packageRoot"]),
                out_dir=Path(tmp) / "out",
                keep_work=True,
                work_root=work_root,
                provider_bindings=bindings,
            )
        self.assertTrue(result.passed(), [c for c in result.checks if not c["ok"]])


if __name__ == "__main__":
    unittest.main()
