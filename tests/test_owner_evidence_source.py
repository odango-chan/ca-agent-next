"""SR-007 F3: strict typed-Provider OwnerEvidenceSource (no transport invented).

The source consumes the Provider v1 Runtime Bindings contract
(``observation.receipt`` / ``commit.commitState``) supplied by an injected
Provider client port, validates the shape and returns the existing
``OwnerEvidence``. Missing evidence stays ``None`` (UNKNOWN); a malformed or
disagreeing response raises (the gateway maps that to UNKNOWN, never COMMITTED).
"""

from __future__ import annotations

import unittest

from ca_agent_next.runtime import (
    OwnerEvidence,
    OwnerEvidenceCode,
    OwnerEvidenceError,
    ProviderOwnerEvidenceSource,
    project_provider_mutation_response,
)

INVOCATION = "orig-1"


def _receipt(
    invocation: str = INVOCATION,
    *,
    state: str = "COMMITTED",
    schema_version: str = "openamsm.mas-mutation-receipt/v1",
) -> dict:
    return {
        "schemaVersion": schema_version,
        "receiptId": "receipt-1",
        "phase": "TERMINAL",
        "state": state,
        "owner": {
            "id": "openamsm.smf.mas",
            "instanceId": "mas-1",
            "buildIdentity": "openamsm-1.6.0+build7",
            "deploymentId": "deploy-1",
        },
        "originalInvocationId": invocation,
        "operation": {"callable": "UPN.MODIFY_QOS_DELTA", "effect": "MUTATION"},
        "scope": {
            "supi": "imsi-001010000000001",
            "psi": 1,
            "sessionRef": "smf-session-1",
            "sessionGeneration": "2",
        },
        "transaction": {"correlationId": "corr-1"},
    }


def _response(
    invocation: str = INVOCATION,
    *,
    state: str = "COMMITTED",
    commit_state: str = "COMMITTED",
    schema_version: str = "openamsm.mas-mutation-receipt/v1",
) -> dict:
    return {
        "observation": {
            "receipt": _receipt(
                invocation, state=state, schema_version=schema_version
            )
        },
        "commit": {
            "originalInvocationId": invocation,
            "commitState": commit_state,
        },
    }


class _Client:
    def __init__(self, responses: dict[str, object]) -> None:
        self._responses = dict(responses)

    def fetch_response(self, original_invocation_id: str) -> object:
        return self._responses.get(original_invocation_id)


class ProjectionTests(unittest.TestCase):
    def test_committed_response_projects_receipt_and_commit_proof(self) -> None:
        evidence = project_provider_mutation_response(
            _response(), original_invocation_id=INVOCATION
        )
        self.assertIsInstance(evidence, OwnerEvidence)
        self.assertEqual(INVOCATION, evidence.receipt["originalInvocationId"])
        self.assertEqual(INVOCATION, evidence.proof["originalInvocationId"])
        self.assertEqual("COMMITTED", evidence.proof["commitState"])

    def test_not_committed_response_keeps_state_and_no_commit_proof(self) -> None:
        response = _response(state="NOT_COMMITTED", commit_state="NOT_COMMITTED")
        evidence = project_provider_mutation_response(
            response, original_invocation_id=INVOCATION
        )
        self.assertEqual("NOT_COMMITTED", evidence.receipt["state"])
        self.assertEqual("NOT_COMMITTED", evidence.proof["commitState"])

    def test_missing_observation_or_receipt_means_no_evidence(self) -> None:
        self.assertIsNone(
            project_provider_mutation_response({}, original_invocation_id=INVOCATION)
        )
        self.assertIsNone(
            project_provider_mutation_response(
                {"observation": {"code": "WIRE_OK"}},
                original_invocation_id=INVOCATION,
            )
        )

    def test_schema_version_mismatch_is_refused(self) -> None:
        with self.assertRaises(OwnerEvidenceError) as caught:
            project_provider_mutation_response(
                _response(schema_version="openamsm.mas-mutation-receipt/v9"),
                original_invocation_id=INVOCATION,
            )
        self.assertEqual(
            OwnerEvidenceCode.RECEIPT_SCHEMA_VERSION_MISMATCH,
            caught.exception.code,
        )

    def test_receipt_for_another_invocation_is_refused(self) -> None:
        with self.assertRaises(OwnerEvidenceError) as caught:
            project_provider_mutation_response(
                _response(invocation="orig-OTHER"),
                original_invocation_id=INVOCATION,
            )
        self.assertEqual(
            OwnerEvidenceCode.INVOCATION_MISMATCH, caught.exception.code
        )

    def test_commit_for_another_invocation_is_refused(self) -> None:
        response = _response()
        response["commit"]["originalInvocationId"] = "orig-OTHER"
        with self.assertRaises(OwnerEvidenceError) as caught:
            project_provider_mutation_response(
                response, original_invocation_id=INVOCATION
            )
        self.assertEqual(
            OwnerEvidenceCode.INVOCATION_MISMATCH, caught.exception.code
        )

    def test_committed_receipt_without_commit_block_is_refused(self) -> None:
        response = _response()
        response.pop("commit")
        with self.assertRaises(OwnerEvidenceError) as caught:
            project_provider_mutation_response(
                response, original_invocation_id=INVOCATION
            )
        self.assertEqual(
            OwnerEvidenceCode.COMMIT_INVALID, caught.exception.code
        )

    def test_commit_block_disagreeing_with_a_committed_receipt_is_refused(
        self,
    ) -> None:
        with self.assertRaises(OwnerEvidenceError) as caught:
            project_provider_mutation_response(
                _response(state="COMMITTED", commit_state="NOT_COMMITTED"),
                original_invocation_id=INVOCATION,
            )
        self.assertEqual(
            OwnerEvidenceCode.COMMIT_DISAGREES, caught.exception.code
        )

    def test_unknown_receipt_state_is_refused(self) -> None:
        response = _response()
        response["observation"]["receipt"]["state"] = "MAYBE"
        with self.assertRaises(OwnerEvidenceError) as caught:
            project_provider_mutation_response(
                response, original_invocation_id=INVOCATION
            )
        self.assertEqual(OwnerEvidenceCode.RECEIPT_INVALID, caught.exception.code)

    def test_non_object_response_is_refused(self) -> None:
        with self.assertRaises(OwnerEvidenceError) as caught:
            project_provider_mutation_response(
                ["not", "a", "map"], original_invocation_id=INVOCATION
            )
        self.assertEqual(OwnerEvidenceCode.RESPONSE_INVALID, caught.exception.code)


class SourceTests(unittest.TestCase):
    def test_source_returns_none_when_the_provider_has_no_evidence(self) -> None:
        source = ProviderOwnerEvidenceSource(_Client({}))
        self.assertIsNone(source.fetch(INVOCATION))

    def test_source_projects_the_matching_response(self) -> None:
        source = ProviderOwnerEvidenceSource(
            _Client({INVOCATION: _response()})
        )
        evidence = source.fetch(INVOCATION)
        self.assertIsInstance(evidence, OwnerEvidence)
        self.assertEqual(INVOCATION, evidence.receipt["originalInvocationId"])

    def test_source_requires_a_response_port(self) -> None:
        with self.assertRaises(OwnerEvidenceError) as caught:
            ProviderOwnerEvidenceSource(object())  # type: ignore[arg-type]
        self.assertEqual(
            OwnerEvidenceCode.SOURCE_INVALID, caught.exception.code
        )


if __name__ == "__main__":
    unittest.main()
