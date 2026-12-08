"""SR-007 issue #58-D: the Host consumes the REAL Provider runtime-bindings sidecar.

This test loads the sidecar the Provider generator actually produced from the
official Owner 1.6.0 publication and asserts the Host-side preflight accepts the
lifecycle mutations and rejects tampered variants.

Evidence layer: **Provider artifact consumption**. The sidecar under
tests/fixtures/provider/runtime-bindings-owner160.yaml is a byte-for-byte copy of
the generator output recorded in ca-client-tools PR #59
(artifacts/issue58/sidecar160/runtime-bindings.yaml). It is NOT hand-written.

This is still not a real 5GC E2E: no Owner process runs and no mutation is
dispatched. Provider/Owner dispatch remains BLOCKED behind the release of that
sidecar; real E2E stays NOT_RUN.
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ca_agent_next.runtime import (  # noqa: E402
    HOST_CONTEXT_FIELDS,
    RuntimeBindingCode,
    RuntimeBindingError,
    load_runtime_bindings,
    required_host_context_fields,
    require_mutation_binding,
)

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "provider"
SIDECAR = FIXTURE_DIR / "runtime-bindings-owner160.yaml"
PROVENANCE = FIXTURE_DIR / "runtime-bindings-owner160.provenance.json"

#: The frozen Owner 1.6.0 publication this sidecar must pin.
OWNER_PUBLICATION_DIGEST = (
    "sha256:630e8206157344b21fc42cb58dc4322f3c6fc5da4b8ed99fd743f2b8eefa061b"
)


def _load_document() -> dict:
    yaml = __import__("yaml")
    return yaml.safe_load(SIDECAR.read_text(encoding="utf-8"))


class InstalledSidecarTests(unittest.TestCase):
    def setUp(self) -> None:
        self.package = load_runtime_bindings(_load_document())

    def test_provenance_is_recorded(self) -> None:
        provenance = json.loads(PROVENANCE.read_text(encoding="utf-8"))
        self.assertEqual(
            "odango-chan/ca-client-tools#59", provenance["sourceIssue"]
        )
        self.assertEqual(
            "artifacts/issue58/sidecar160/runtime-bindings.yaml",
            provenance["sourcePath"],
        )
        self.assertEqual(
            "owner-mas-1.6.0", provenance["ownerRelease"]
        )
        self.assertEqual(
            OWNER_PUBLICATION_DIGEST, provenance["ownerPublicationDigest"]
        )

    def test_pins_the_official_owner_publication(self) -> None:
        self.assertEqual(
            OWNER_PUBLICATION_DIGEST, self.package.owner_publication_digest
        )
        self.assertEqual("1.6.0", self.package.owner_version)
        self.assertEqual(
            "urn:openamsm:mas:tool-contracts", self.package.owner_stable_id
        )
        self.assertEqual(23, self.package.owner_operation_count)

    def test_binding_inventory(self) -> None:
        self.assertEqual(22, len(self.package.bindings))
        self.assertEqual(21, len(self.package.mutation_bindings()))
        self.assertEqual(1, len(self.package.read_bindings()))
        # The single READ binding is the Owner receipt-query evidence read.
        read = self.package.read_bindings()[0]
        self.assertEqual("MAS.RECEIPT_QUERY", read.owner_callable_id)

    def test_no_retired_or_legacy_callable_is_published(self) -> None:
        forbidden = {
            "SSM.PARSE_N1_MODIFY",
            "SSM.PARSE_N1_RELEASE",
            "SC.UPDATE_SM_CONTEXT",
            "UPN.MODIFY_UP_SESSION_INTENT",
            "SSM.SIGNAL_UE_AN_MODIFY",
            "SSM.SIGNAL_UE_AN_RELEASE",
            "PA.DELETE_SM_POLICY",
            "SC.RELEASE_SM_CONTEXT",
            "SE.EMIT_RELEASE_EVENT",
            "UPN.MODIFY_QOS_FLOWS",
        }
        self.assertEqual(set(), forbidden & set(self.package.bindings))

    def test_every_mutation_binding_wires_owner_receipt(self) -> None:
        for binding in self.package.mutation_bindings():
            self.assertEqual("OWNER_RECEIPT", binding.commit_proof_mode, binding.owner_callable_id)
            self.assertTrue(binding.receipt_schema, binding.owner_callable_id)

    def test_every_binding_references_a_verified_file(self) -> None:
        for binding in self.package.bindings.values():
            self.assertIn(binding.input_schema_ref, self.package.files)
            self.assertIn(binding.output_schema_ref, self.package.files)


class LifecycleBindingTests(unittest.TestCase):
    """The exact three lifecycle mutations the Demo needs."""

    def setUp(self) -> None:
        self.package = load_runtime_bindings(_load_document())

    def _require(self, capability_id: str, callable_id: str):
        return require_mutation_binding(
            self.package,
            capability_id=capability_id,
            owner_callable_id=callable_id,
            action_scope_fields=HOST_CONTEXT_FIELDS,
        )

    def test_create_binding(self) -> None:
        binding = self._require("mas.sc.context.create", "SC.CREATE_SM_CONTEXT")
        self.assertEqual("MUTATION", binding.effect)
        self.assertEqual(
            "openamsm.smf.mas.sc.create_sm_context", binding.backend_operation_id
        )

    def test_modify_qos_binding(self) -> None:
        binding = self._require("mas.upn.up.qos.delta", "UPN.MODIFY_QOS_DELTA")
        self.assertEqual("MUTATION", binding.effect)
        self.assertEqual(
            "openamsm.smf.mas.upn.modify_qos_delta", binding.backend_operation_id
        )
        self.assertIn("originalInvocationId", binding.host_fields)

    def test_release_binding(self) -> None:
        binding = self._require("mas.sc.context.release", "SC.RELEASE_SM_CONTEXT_C")
        self.assertEqual("MUTATION", binding.effect)

    def test_wire_ok_is_receipt_not_committed(self) -> None:
        """IPC success must map to RECEIPT, never to COMMITTED."""
        document = _load_document()
        binding = next(
            item
            for item in document["bindings"]
            if item["ownerCallableId"] == "UPN.MODIFY_QOS_DELTA"
        )
        outcomes = binding["observation"]["outcomes"]
        self.assertEqual("RECEIPT", outcomes["WIRE_OK"])
        for failure in ("TIMEOUT", "TRANSPORT_ERROR", "OWNER_TIMEOUT", "OWNER_ERROR"):
            self.assertEqual("UNKNOWN", outcomes[failure], failure)
        self.assertNotIn("COMMITTED", set(outcomes.values()))


class RejectionTests(unittest.TestCase):
    """A tampered or wrong binding must be rejected, not silently used."""

    def _document(self) -> dict:
        return _load_document()

    def test_unknown_capability_is_refused(self) -> None:
        package = load_runtime_bindings(self._document())
        with self.assertRaises(RuntimeBindingError) as caught:
            require_mutation_binding(
                package,
                capability_id="mas.not.published",
                owner_callable_id="SC.CREATE_SM_CONTEXT",
                action_scope_fields=HOST_CONTEXT_FIELDS,
            )
        self.assertEqual(RuntimeBindingCode.BINDING_MISSING, caught.exception.code)

    def test_wrong_owner_callable_is_refused(self) -> None:
        package = load_runtime_bindings(self._document())
        with self.assertRaises(RuntimeBindingError) as caught:
            require_mutation_binding(
                package,
                capability_id="mas.upn.up.qos.delta",
                owner_callable_id="UPN.MODIFY_UP_SESSION",
                action_scope_fields=HOST_CONTEXT_FIELDS,
            )
        self.assertEqual(RuntimeBindingCode.CALLABLE_MISMATCH, caught.exception.code)

    def test_missing_scope_field_is_refused(self) -> None:
        package = load_runtime_bindings(self._document())
        with self.assertRaises(RuntimeBindingError) as caught:
            require_mutation_binding(
                package,
                capability_id="mas.upn.up.qos.delta",
                owner_callable_id="UPN.MODIFY_QOS_DELTA",
                # The Host can supply every required field except psi, so the
                # binding cannot be dispatched.
                action_scope_fields=tuple(
                    field for field in HOST_CONTEXT_FIELDS if field != "psi"
                ),
            )
        self.assertEqual(
            RuntimeBindingCode.SCOPE_FIELD_UNUSABLE, caught.exception.code
        )

    def test_read_binding_cannot_be_used_as_a_mutation(self) -> None:
        package = load_runtime_bindings(self._document())
        with self.assertRaises(RuntimeBindingError) as caught:
            require_mutation_binding(
                package,
                capability_id=package.read_bindings()[0].capability_id,
                owner_callable_id="MAS.RECEIPT_QUERY",
                action_scope_fields=HOST_CONTEXT_FIELDS,
            )
        self.assertEqual(RuntimeBindingCode.EFFECT_MISMATCH, caught.exception.code)

    def test_wrong_api_version_is_refused(self) -> None:
        document = self._document()
        document["apiVersion"] = "ca.tool-provider-runtime-bindings/v0"
        with self.assertRaises(RuntimeBindingError) as caught:
            load_runtime_bindings(document)
        self.assertEqual(
            RuntimeBindingCode.API_VERSION_MISMATCH, caught.exception.code
        )

    def test_tampered_schema_reference_is_refused(self) -> None:
        document = self._document()
        target = next(
            item
            for item in document["bindings"]
            if item["ownerCallableId"] == "SC.CREATE_SM_CONTEXT"
        )
        target["inputSchema"]["$ref"] = "runtime/schemas/not-recorded.schema.json"
        with self.assertRaises(RuntimeBindingError) as caught:
            load_runtime_bindings(document)
        self.assertEqual(RuntimeBindingCode.FILE_UNVERIFIED, caught.exception.code)

    def test_mutation_without_commit_proof_is_refused(self) -> None:
        document = self._document()
        target = next(
            item
            for item in document["bindings"]
            if item["ownerCallableId"] == "SC.CREATE_SM_CONTEXT"
        )
        target.pop("commitProof")
        with self.assertRaises(RuntimeBindingError) as caught:
            load_runtime_bindings(document)
        self.assertEqual(
            RuntimeBindingCode.COMMIT_PROOF_MISSING, caught.exception.code
        )

    def test_duplicate_capability_binding_is_refused(self) -> None:
        """A second binding claiming an already-bound Capability must be refused."""
        document = self._document()
        original = next(
            item
            for item in document["bindings"]
            if item["ownerCallableId"] == "SC.CREATE_SM_CONTEXT"
        )
        clone = json.loads(json.dumps(original))
        clone["runtimeBindingId"] = "duplicated-binding"
        clone["runtimeOperationId"] = "SC.REGISTER_UECM"
        clone["ownerCallableId"] = "SC.REGISTER_UECM"
        # Keep the SAME capabilityId: this is the duplicate the Host must refuse.
        document["bindings"].append(clone)
        # The loader refuses a second binding for an already-bound Owner callable
        # before any Capability lookup can hide the duplication.
        with self.assertRaises(RuntimeBindingError) as caught:
            load_runtime_bindings(document)
        self.assertEqual(
            RuntimeBindingCode.DUPLICATE_BINDING, caught.exception.code
        )


class PerBindingScopeTests(unittest.TestCase):
    """Required Host-context fields are derived from each published binding.

    The Provider-generated formal sidecar maps ``mas.saa.secondary.auth``'s
    ``ue_identity`` from supi only (no PSI), while the session/QoS mutations do
    require PSI. A global ``("supi", "psi")`` demand rejected the SAA binding for
    the wrong reason, so the preflight now derives the requirement per binding
    from ``hostInvocation.fields``/``hostInvocation.arguments``.
    """

    @staticmethod
    def _document() -> dict:
        return _load_document()

    @staticmethod
    def _saa_without_psi() -> dict:
        """The formal SAA binding shape: ue_identity→supi and no psi field."""
        document = _load_document()
        target = next(
            item
            for item in document["bindings"]
            if item["ownerCallableId"] == "SAA.SECONDARY_AUTH"
        )
        invocation = target["hostInvocation"]
        invocation["fields"] = [
            field for field in invocation["fields"] if field["name"] != "psi"
        ]
        invocation["arguments"] = [
            argument
            for argument in invocation["arguments"]
            if argument["argument"] != "psi"
        ]
        return document

    def test_saa_binding_without_psi_is_accepted_without_psi_in_scope(self) -> None:
        package = load_runtime_bindings(self._saa_without_psi())
        binding = require_mutation_binding(
            package,
            capability_id="mas.saa.secondary.auth",
            owner_callable_id="SAA.SECONDARY_AUTH",
            # The Run context has supi/session/generation but no PSI for SAA.
            action_scope_fields=(
                "supi",
                "sessionRef",
                "sessionGeneration",
                "deploymentId",
                "ownerInstanceId",
            ),
        )
        self.assertNotIn("psi", binding.host_fields)
        self.assertNotIn("psi", binding.required_host_fields)
        self.assertEqual(
            ("deploymentId", "ownerInstanceId", "sessionRef", "supi"),
            required_host_context_fields(binding),
        )
        # A field absent from the binding must not be demanded.
        self.assertNotIn("psi", dict(binding.scope_arguments).values())

    def test_psi_requiring_mutation_is_still_refused_without_psi(self) -> None:
        package = load_runtime_bindings(self._document())
        with self.assertRaises(RuntimeBindingError) as caught:
            require_mutation_binding(
                package,
                capability_id="mas.upn.up.qos.delta",
                owner_callable_id="UPN.MODIFY_QOS_DELTA",
                action_scope_fields=tuple(
                    field for field in HOST_CONTEXT_FIELDS if field != "psi"
                ),
            )
        self.assertEqual(
            RuntimeBindingCode.SCOPE_FIELD_UNUSABLE, caught.exception.code
        )
        self.assertEqual("psi", caught.exception.details.get("scopeField"))

    def test_every_published_mutation_binding_accepts_the_full_scope(self) -> None:
        package = load_runtime_bindings(self._document())
        for binding in package.mutation_bindings():
            resolved = require_mutation_binding(
                package,
                capability_id=binding.capability_id,
                owner_callable_id=binding.owner_callable_id,
                action_scope_fields=HOST_CONTEXT_FIELDS,
            )
            self.assertEqual(binding, resolved)

    def test_unknown_required_host_context_field_is_refused(self) -> None:
        document = self._document()
        target = next(
            item
            for item in document["bindings"]
            if item["ownerCallableId"] == "SC.CREATE_SM_CONTEXT"
        )
        target["hostInvocation"]["fields"].append(
            {"name": "tenant", "source": "HOST_CONTEXT", "required": True}
        )
        package = load_runtime_bindings(document)
        with self.assertRaises(RuntimeBindingError) as caught:
            require_mutation_binding(
                package,
                capability_id="mas.sc.context.create",
                owner_callable_id="SC.CREATE_SM_CONTEXT",
                action_scope_fields=HOST_CONTEXT_FIELDS,
            )
        self.assertEqual(
            RuntimeBindingCode.SCOPE_FIELD_UNUSABLE, caught.exception.code
        )
        self.assertEqual("tenant", caught.exception.details.get("scopeField"))


if __name__ == "__main__":
    unittest.main()
