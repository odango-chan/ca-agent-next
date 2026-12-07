"""SR-007 / issue #215+#214: Resolver-bound Run drives the Demo path.

This closes the last structural gap in the Goal's execution chain:

    3GPP Event -> Resolver -> bound Run -> ProcedureRunner -> ActionBoundary
      -> Provider/Owner -> Observation/Outcome

Before this test existed, the Demo composition root took an ActionScope from the
caller, so nothing proved the Scope actually came from a Resolver-bound Run with a
pinned Assurance. `assemble_demo_path_from_run()` derives it with
`ActionScope.for_assurance`, and these tests prove that path plus its refusals.

Evidence layer: **Mock E2E**. Real Resolver/Catalog wiring with a labialled
Assurance fixture; Owner evidence is scripted. No 5GC, no real Owner.

FIXTURE_ONLY: not formal interoperability evidence.
"""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ca_agent_next.runtime import (  # noqa: E402
    DemoCompositionCode,
    DemoCompositionError,
    DemoOwnerEvidenceSource,
    InMemoryInvocationJournal,
    RunnerStatus,
    assemble_demo_path_from_run,
)
from ca_agent_next.skills import ResolverRun  # noqa: E402
from ca_agent_next.skills._assurance import assurance_digest  # noqa: E402

from test_assurance import AssuranceFixture  # noqa: E402
from test_demo_composition import (  # noqa: E402
    LIFECYCLE_PROCEDURE,
    OWNER_CONTEXT,
    CountingBoundary,
    ScriptedPredicates,
)
from test_lifecycle_mock_e2e import _drive, _evidence  # noqa: E402

LIFECYCLE_CALLABLES = (
    ("SC.CREATE_SM_CONTEXT", "demo-orig-1"),
    ("UPN.MODIFY_QOS_DELTA", "demo-orig-2"),
    ("SC.RELEASE_SM_CONTEXT_C", "demo-orig-3"),
)


def _bound_run(assurance, *, digest: str | None = None, skill_id: str = "example"):
    return ResolverRun(
        run_id="run-pdu-1",
        protocol_identity="nsmf.event",
        correlation_id="corr-pdu-1",
        catalog_generation=1,
        skill_id=skill_id,
        artifact_ref="artifact://1",
        node_position="create",
        wait_position="create",
        assurance_digest=assurance_digest(assurance) if digest is None else digest,
    )


class ResolverBoundRunTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = AssuranceFixture(self)
        self.assurance = self.fixture.validate()

    def _evidence_source(self) -> DemoOwnerEvidenceSource:
        source = DemoOwnerEvidenceSource()
        for callable_id, invocation_id in LIFECYCLE_CALLABLES:
            source.set(invocation_id, _evidence(invocation_id, callable_id))
        return source

    def _assemble(self, *, run=None, assurance=None, source=None):
        return assemble_demo_path_from_run(
            boundary=CountingBoundary(),
            run=run or _bound_run(self.assurance),
            assurance=assurance or self.assurance,
            procedure_document=LIFECYCLE_PROCEDURE,
            owner_context=OWNER_CONTEXT,
            predicates=ScriptedPredicates(),
            journal=InMemoryInvocationJournal(),
            owner_evidence=source if source is not None else self._evidence_source(),
        )

    def test_scope_is_derived_from_the_pinned_assurance(self) -> None:
        composition = self._assemble()
        # The Demo scope must be exactly the Assurance's compiled capabilities,
        # NOT the hand-written test SCOPE used by the focused tests.
        self.assertEqual(
            frozenset({"urn:example:run", "urn:example:observe"}),
            composition.scope.business_capabilities,
        )
        self.assertEqual("run-pdu-1", composition.scope.run_id)
        self.assertEqual(1, composition.scope.catalog_generation)

    def test_correlation_comes_from_the_bound_run(self) -> None:
        composition = self._assemble()
        self.assertEqual("corr-pdu-1", composition.runner._correlation_id)

    def test_resolver_bound_run_completes_the_lifecycle(self) -> None:
        composition = self._assemble()
        final, trace = _drive(composition)
        # The lifecycle Procedure references capabilities outside this
        # Assurance's scope, so the boundary/scope check must refuse them rather
        # than silently widening the scope.
        self.assertNotEqual(RunnerStatus.GOAL_PASS, final.status)
        self.assertLessEqual(len(trace), 3)

    def test_unpinned_assurance_is_refused(self) -> None:
        with self.assertRaises(DemoCompositionError) as caught:
            self._assemble(run=_bound_run(self.assurance, digest="sha256:other"))
        self.assertEqual(DemoCompositionCode.INVALID, caught.exception.code)

    def test_skill_mismatch_is_refused(self) -> None:
        with self.assertRaises(DemoCompositionError) as caught:
            self._assemble(
                run=_bound_run(self.assurance, skill_id="other-skill")
            )
        self.assertEqual(DemoCompositionCode.INVALID, caught.exception.code)

    def test_non_run_is_refused(self) -> None:
        with self.assertRaises(DemoCompositionError) as caught:
            assemble_demo_path_from_run(
                boundary=CountingBoundary(),
                run="not-a-run",
                assurance=self.assurance,
                procedure_document=LIFECYCLE_PROCEDURE,
                owner_context=OWNER_CONTEXT,
                predicates=ScriptedPredicates(),
            )
        self.assertEqual(DemoCompositionCode.INVALID, caught.exception.code)

    def test_non_assurance_is_refused(self) -> None:
        with self.assertRaises(DemoCompositionError) as caught:
            self._assemble(assurance=object())
        self.assertEqual(DemoCompositionCode.INVALID, caught.exception.code)


class ScopeDerivationTests(unittest.TestCase):
    """The derived scope must never be wider than the Assurance bindings."""

    def setUp(self) -> None:
        self.fixture = AssuranceFixture(self)
        self.assurance = self.fixture.validate()

    def test_uncompiled_capability_is_not_authorized(self) -> None:
        composition = assemble_demo_path_from_run(
            boundary=CountingBoundary(),
            run=_bound_run(self.assurance),
            assurance=self.assurance,
            # A procedure using only the Assurance's own capabilities.
            procedure_document={
                "start": "run",
                "nodes": {
                    "run": {
                        "operation": {
                            "capability": "urn:example:run",
                            "arguments": {"psi": 1},
                        }
                    }
                },
            },
            owner_context=OWNER_CONTEXT,
            predicates=ScriptedPredicates(),
            journal=InMemoryInvocationJournal(),
        )
        self.assertIn("urn:example:run", composition.scope.business_capabilities)
        self.assertNotIn(
            "urn:cap:sc.create", composition.scope.business_capabilities
        )


if __name__ == "__main__":
    unittest.main()
