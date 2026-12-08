"""SR-007 issue #58-D: project a REAL published binding into an Owner invocation.

Given the binding the Provider actually generates from the official Owner 1.6.0
publication, prove the Host can build the exact Owner invocation a dispatch would
carry: the private backend operation, the Host invocation fields, and the argument
values taken from the verified session scope.

Evidence layer: Provider artifact consumption. Pure projection: no Owner process
runs and nothing is dispatched. Real 5GC E2E stays NOT_RUN.
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ca_agent_next.runtime import (  # noqa: E402
    HOST_CONTEXT_FIELDS,
    OwnerInvocationCode,
    OwnerInvocationError,
    OwnerInvocationScope,
    load_runtime_bindings,
    project_owner_invocation,
    require_mutation_binding,
)

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "provider"
SIDECAR = FIXTURE_DIR / "runtime-bindings-owner160.yaml"

SCOPE = OwnerInvocationScope(
    supi="imsi-001010000000001",
    psi=1,
    session_ref="smf-session-1",
    session_generation="1",
    deployment_id="deploy-1",
    owner_instance_id="mas-1",
)


def _binding(capability_id: str, callable_id: str):
    import yaml

    package = load_runtime_bindings(
        yaml.safe_load(SIDECAR.read_text(encoding="utf-8"))
    )
    return require_mutation_binding(
        package,
        capability_id=capability_id,
        owner_callable_id=callable_id,
        action_scope_fields=HOST_CONTEXT_FIELDS,
    )


class CreateProjectionTests(unittest.TestCase):
    def test_create_invocation_is_fully_projectable(self) -> None:
        binding = _binding("mas.sc.context.create", "SC.CREATE_SM_CONTEXT")
        invocation = project_owner_invocation(
            binding=binding,
            scope=SCOPE,
            original_invocation_id="orig-create-1",
            arguments={"psi": 1, "dnn": "internet"},
        )
        self.assertEqual(
            "openamsm.smf.mas.sc.create_sm_context",
            invocation.backend_operation_id,
        )
        self.assertEqual("SC.CREATE_SM_CONTEXT", invocation.owner_callable_id)
        self.assertEqual("mas.sc.context.create", invocation.capability_id)
        # The original invocation identity is carried, never minted.
        self.assertEqual(
            "orig-create-1", invocation.host_invocation["originalInvocationId"]
        )
        # Host context fields come from the verified scope.
        self.assertEqual("imsi-001010000000001", invocation.host_invocation["supi"])
        self.assertEqual(1, invocation.host_invocation["psi"])
        self.assertEqual("deploy-1", invocation.host_invocation["deploymentId"])
        self.assertEqual("mas-1", invocation.host_invocation["ownerInstanceId"])
        # The private scope version is the binding's contract value, not a Host
        # constant, and the optional smContextRef is absent when unset.
        self.assertEqual(
            "openamsm.mas-host-invocation/v1",
            invocation.host_invocation["version"],
        )
        self.assertNotIn("smContextRef", invocation.host_invocation)

    def test_optional_sm_context_ref_is_carried_when_the_scope_has_it(self) -> None:
        binding = _binding("mas.sc.context.create", "SC.CREATE_SM_CONTEXT")
        scoped = OwnerInvocationScope(
            supi="imsi-001010000000001",
            psi=1,
            session_ref="smf-session-1",
            session_generation="1",
            deployment_id="deploy-1",
            owner_instance_id="mas-1",
            sm_context_ref="smctx-1",
        )
        invocation = project_owner_invocation(
            binding=binding,
            scope=scoped,
            original_invocation_id="orig-create-1",
            arguments={},
        )
        self.assertEqual("smctx-1", invocation.host_invocation["smContextRef"])
        self.assertEqual(8, len(invocation.host_invocation))

    def test_scope_arguments_are_filled_from_the_scope(self) -> None:
        binding = _binding("mas.upn.up.qos.delta", "UPN.MODIFY_QOS_DELTA")
        invocation = project_owner_invocation(
            binding=binding,
            scope=SCOPE,
            original_invocation_id="orig-modify-1",
            arguments={"qfi": 9, "gfbr_ul": "100 Mbps"},
        )
        # ue_identity is mapped from the supi scope field, not supplied by caller.
        self.assertEqual(
            "imsi-001010000000001", invocation.arguments["ue_identity"]
        )
        self.assertEqual(9, invocation.arguments["qfi"])
        self.assertEqual("100 Mbps", invocation.arguments["gfbr_ul"])

    def test_modify_qos_carries_the_original_invocation(self) -> None:
        binding = _binding("mas.upn.up.qos.delta", "UPN.MODIFY_QOS_DELTA")
        invocation = project_owner_invocation(
            binding=binding,
            scope=SCOPE,
            original_invocation_id="orig-modify-1",
            arguments={"qfi": 9},
        )
        self.assertIn("originalInvocationId", invocation.host_invocation)
        self.assertEqual(
            "orig-modify-1", invocation.host_invocation["originalInvocationId"]
        )

    def test_distinct_invocations_produce_distinct_identities(self) -> None:
        binding = _binding("mas.sc.context.release", "SC.RELEASE_SM_CONTEXT_C")
        first = project_owner_invocation(
            binding=binding,
            scope=SCOPE,
            original_invocation_id="orig-release-1",
            arguments={},
        )
        second = project_owner_invocation(
            binding=binding,
            scope=SCOPE,
            original_invocation_id="orig-release-2",
            arguments={},
        )
        self.assertNotEqual(
            first.host_invocation["originalInvocationId"],
            second.host_invocation["originalInvocationId"],
        )


class ProjectionRefusalTests(unittest.TestCase):
    def test_missing_original_invocation_id_is_refused(self) -> None:
        binding = _binding("mas.sc.context.create", "SC.CREATE_SM_CONTEXT")
        with self.assertRaises(OwnerInvocationError) as caught:
            project_owner_invocation(
                binding=binding,
                scope=SCOPE,
                original_invocation_id="",
                arguments={},
            )
        self.assertEqual(OwnerInvocationCode.INVALID, caught.exception.code)

    def test_missing_scope_value_is_refused(self) -> None:
        binding = _binding("mas.sc.context.create", "SC.CREATE_SM_CONTEXT")
        incomplete = OwnerInvocationScope(
            supi="",
            psi=1,
            session_ref="smf-session-1",
            session_generation="1",
            deployment_id="deploy-1",
            owner_instance_id="mas-1",
        )
        with self.assertRaises(OwnerInvocationError) as caught:
            project_owner_invocation(
                binding=binding,
                scope=incomplete,
                original_invocation_id="orig-1",
                arguments={},
            )
        # An empty supi must not silently become the dispatched scope value.
        self.assertIn(
            caught.exception.code,
            (OwnerInvocationCode.SCOPE_MISSING, OwnerInvocationCode.INVALID),
        )

    def test_non_binding_is_refused(self) -> None:
        with self.assertRaises(OwnerInvocationError) as caught:
            project_owner_invocation(
                binding=object(),
                scope=SCOPE,
                original_invocation_id="orig-1",
                arguments={},
            )
        self.assertEqual(OwnerInvocationCode.INVALID, caught.exception.code)


if __name__ == "__main__":
    unittest.main()
