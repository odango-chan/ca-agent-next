"""SR-007 issue #58-D: the Real Provider sidecar gates the Demo assembly.

Proves the Host refuses to assemble a Run whose Procedure needs a mutation the
installed Provider sidecar does not publish, and accepts the one it does — using
the byte-for-byte sidecar the Provider generator produced from the official Owner
1.6.0 publication.

Evidence layer: Provider artifact consumption + Mock E2E. No Owner process runs,
no mutation is dispatched. Real 5GC E2E stays NOT_RUN.
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ca_agent_next.runtime import (  # noqa: E402
    DemoCompositionCode,
    DemoCompositionError,
    DemoOwnerEvidenceSource,
    InMemoryInvocationJournal,
    RunnerStatus,
    assemble_demo_path_from_run,
    load_runtime_bindings,
    verify_procedure_bindings,
)

from test_demo_composition import (  # noqa: E402
    OWNER_CONTEXT,
    CountingBoundary,
    ScriptedPredicates,
)
from test_lifecycle_mock_e2e import _drive, _evidence  # noqa: E402
from test_resolver_bound_run import _bound_run  # noqa: E402

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "provider"
SIDECAR = FIXTURE_DIR / "runtime-bindings-owner160.yaml"

#: The Owner 1.6.0 capabilities the Demo lifecycle Procedure uses. These are the
#: REAL published capability ids, not the focused-test aliases.
REAL_CAPABILITIES = {
    "create": "mas.sc.context.create",
    "observe": "mas.upn.up.qos.delta",
    "modify": "mas.upn.up.qos.delta",
    "release": "mas.sc.context.release",
}


def _load_package():
    import yaml

    return load_runtime_bindings(
        yaml.safe_load(SIDECAR.read_text(encoding="utf-8"))
    )


def _owner_context_with_real_callables() -> DemoOwnerContext:
    from ca_agent_next.runtime import DemoOwnerContext, OwnerIdentity, OwnerScope

    return DemoOwnerContext(
        owner=OWNER_CONTEXT.owner,
        scope=OWNER_CONTEXT.scope,
        binding_dependency_id="mas",
        binding_stable_package_id="urn:openamsm:mas:tool-contracts",
        assurance_digest="sha256:assurance",
        callable_by_capability={
            "mas.sc.context.create": "SC.CREATE_SM_CONTEXT",
            "mas.upn.up.qos.delta": "UPN.MODIFY_QOS_DELTA",
            "mas.sc.context.release": "SC.RELEASE_SM_CONTEXT_C",
        },
    )


#: A Create -> Modify(QoS) -> Release Procedure over the REAL Owner capabilities.
REAL_LIFECYCLE_PROCEDURE = {
    "start": "create",
    "inputs": {"psi": "context.psi"},
    "nodes": {
        "create": {
            "operation": {
                "capability": "mas.sc.context.create",
                "arguments": {"psi": 1, "dnn": "internet"},
            },
        },
        "modify": {
            "operation": {
                "capability": "mas.upn.up.qos.delta",
                "arguments": {
                    "qfi": 9,
                    "gfbr_ul": "100 Mbps",
                    "gfbr_dl": "200 Mbps",
                    "mfbr_ul": "200 Mbps",
                    "mfbr_dl": "400 Mbps",
                },
            },
        },
        "release": {
            "operation": {
                "capability": "mas.sc.context.release",
                "arguments": {"psi": 1},
            },
        },
    },
}


class RealSidecarTests(unittest.TestCase):
    def test_assembly_accepts_the_real_published_contract(self) -> None:
        package = _load_package()
        context = _owner_context_with_real_callables()
        resolved = verify_procedure_bindings(
            procedure_document=REAL_LIFECYCLE_PROCEDURE,
            package=package,
            owner_context=context,
        )
        self.assertEqual(3, len(resolved))
        self.assertEqual(
            "SC.CREATE_SM_CONTEXT",
            resolved["mas.sc.context.create"].owner_callable_id,
        )
        self.assertEqual(
            "UPN.MODIFY_QOS_DELTA",
            resolved["mas.upn.up.qos.delta"].owner_callable_id,
        )
        self.assertEqual(
            "SC.RELEASE_SM_CONTEXT_C",
            resolved["mas.sc.context.release"].owner_callable_id,
        )

    def test_assembly_refuses_an_unpublished_capability(self) -> None:
        package = _load_package()
        context = _owner_context_with_real_callables()
        procedure = {
            "start": "bogus",
            "nodes": {
                "bogus": {
                    "operation": {
                        "capability": "mas.not.a.published.capability",
                        "arguments": {},
                    }
                }
            },
        }
        with self.assertRaises(DemoCompositionError) as caught:
            verify_procedure_bindings(
                procedure_document=procedure,
                package=package,
                owner_context=context,
            )
        self.assertEqual(
            DemoCompositionCode.IDENTITY_INVALID, caught.exception.code
        )

    def test_assembly_refuses_a_wrong_callable_for_a_capability(self) -> None:
        package = _load_package()
        from ca_agent_next.runtime import DemoOwnerContext

        wrong = DemoOwnerContext(
            owner=OWNER_CONTEXT.owner,
            scope=OWNER_CONTEXT.scope,
            binding_dependency_id="mas",
            binding_stable_package_id="urn:openamsm:mas:tool-contracts",
            assurance_digest="sha256:assurance",
            callable_by_capability={
                "mas.sc.context.create": "SC.REGISTER_UECM",
                "mas.upn.up.qos.delta": "UPN.MODIFY_QOS_DELTA",
                "mas.sc.context.release": "SC.RELEASE_SM_CONTEXT_C",
            },
        )
        procedure = {
            "start": "create",
            "nodes": {
                "create": {
                    "operation": {
                        "capability": "mas.sc.context.create",
                        "arguments": {"psi": 1},
                    }
                }
            },
        }
        with self.assertRaises(DemoCompositionError) as caught:
            verify_procedure_bindings(
                procedure_document=procedure,
                package=package,
                owner_context=wrong,
            )
        self.assertEqual(
            DemoCompositionCode.BINDING_UNUSABLE, caught.exception.code
        )
        self.assertIn("bindingCode", caught.exception.details)

    def test_observation_capability_does_not_require_a_mutation_binding(
        self,
    ) -> None:
        """A READ observation must assemble without any mutation binding.

        The Capability used here is the published READ binding
        (``mas.receipt.query``); an observation stage is a READ, so it is not a
        mutation requirement. A MUTATION capability placed in an observation
        stage is refused by the ActionBoundary's Effect check at dispatch time
        (see ``test_mutation_effect_closure``), never advanced on IPC success.
        """
        package = _load_package()
        context = _owner_context_with_real_callables()
        procedure = {
            "start": "watch",
            "nodes": {
                "watch": {
                    "observation": {
                        "capability": "mas.receipt.query",
                        "arguments": {"psi": 1},
                    }
                }
            },
        }
        resolved = verify_procedure_bindings(
            procedure_document=procedure,
            package=package,
            owner_context=context,
        )
        self.assertEqual({}, resolved)


class AssemblyRefusalTests(unittest.TestCase):
    """The from-run entry must refuse a Procedure the sidecar cannot cover.

    Note: the fixture Assurance only authorises urn:example:* capabilities, so a
    procedure over REAL Owner capabilities is refused by scope derivation before
    the binding check is reached. The binding check is therefore proven directly
    through verify_procedure_bindings, and here we prove the from-run entry refuses
    rather than silently assembling something it cannot dispatch.
    """

    def test_from_run_refuses_a_procedure_outside_the_pinned_assurance(self) -> None:
        from test_assurance import AssuranceFixture

        fixture = AssuranceFixture(self)
        assurance = fixture.validate()
        package = _load_package()
        with self.assertRaises(DemoCompositionError) as caught:
            assemble_demo_path_from_run(
                boundary=CountingBoundary(),
                run=_bound_run(assurance),
                assurance=assurance,
                procedure_document=REAL_LIFECYCLE_PROCEDURE,
                owner_context=_owner_context_with_real_callables(),
                predicates=ScriptedPredicates(),
                journal=InMemoryInvocationJournal(),
                bindings=package,
            )
        # The pinned Assurance does not authorise these Owner capabilities, so the
        # scope derivation refuses before any dispatch.
        self.assertEqual(DemoCompositionCode.INVALID, caught.exception.code)

    def test_from_run_without_bindings_skips_the_binding_check(self) -> None:
        """Omitting bindings leaves the preflight opt-in, never silently permissive."""
        from test_assurance import AssuranceFixture

        fixture = AssuranceFixture(self)
        assurance = fixture.validate()
        # With no sidecar supplied the binding preflight is not applied; the
        # ActionScope check still applies, so this still refuses for scope reasons.
        with self.assertRaises(DemoCompositionError) as caught:
            assemble_demo_path_from_run(
                boundary=CountingBoundary(),
                run=_bound_run(assurance),
                assurance=assurance,
                procedure_document=REAL_LIFECYCLE_PROCEDURE,
                owner_context=_owner_context_with_real_callables(),
                predicates=ScriptedPredicates(),
                journal=InMemoryInvocationJournal(),
            )
        self.assertEqual(DemoCompositionCode.INVALID, caught.exception.code)


if __name__ == "__main__":
    unittest.main()
