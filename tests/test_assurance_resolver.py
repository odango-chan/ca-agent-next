"""D1b-2 resolver consumption: ASSURANCE_RESOLVER_FIXTURE_ONLY.

Proves the three Resolver-side behaviours D1b-2 owns:

* a bound Run pins the validated Assurance identity of its generation;
* a SKILL.md-only Skill keeps today's behaviour (no Assurance, no digest);
* continuation reuses the original Run and never re-resolves or re-evaluates.

SR-005 AC-005-02/05 and SR-006 AC-006-05 stay BLOCKED: fixtures are not formal
CheckedExpr/DescriptorSet interoperability evidence.
"""

from __future__ import annotations

import unittest

from ca_agent_next.skills import (
    ContinuationRequest,
    EventEnvelope,
    ResolutionStatus,
    RunFacts,
    SchemaQualification,
    SchemaQualificationKind,
    SelectionDecision,
    SelectionDecisionKind,
    SkillCatalog,
    SkillImportCandidate,
    SkillResolver,
    WhenEvaluation,
    WhenState,
)
from ca_agent_next.skills._assurance import assurance_digest

import os
import sys

# The SR-028 gate discovers ``tests/`` as a flat directory (not as a package),
# so cross-module imports must go through the tests directory itself.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_assurance import AssuranceFixture  # noqa: E402


class QualifyPass:
    def qualify(
        self, candidate: SkillImportCandidate, event: EventEnvelope
    ) -> SchemaQualification:
        return SchemaQualification(kind=SchemaQualificationKind.PASSED)


class WhenAbsent:
    def __init__(self) -> None:
        self.calls = 0

    def evaluate(
        self, candidate: SkillImportCandidate, event: EventEnvelope
    ) -> WhenEvaluation:
        self.calls += 1
        return WhenEvaluation(state=WhenState.ABSENT)


class SelectOnlyCandidate:
    def __init__(self) -> None:
        self.calls = 0

    def select(self, request) -> SelectionDecision:  # type: ignore[no-untyped-def]
        self.calls += 1
        return SelectionDecision(
            kind=SelectionDecisionKind.SKILL,
            skill_id=request.candidates[0].skill_id,
        )


class Facts:
    def bind(
        self,
        event: EventEnvelope,
        candidate: SkillImportCandidate,
        generation: int,
    ) -> RunFacts:
        return RunFacts(
            artifact_ref="artifact://1",
            node_position="act",
            wait_position="act",
        )


class Ids:
    def __init__(self) -> None:
        self.next = 0

    def new_run_id(self) -> str:
        self.next += 1
        return f"run-{self.next}"


def event(correlation: str = "corr-1") -> EventEnvelope:
    return EventEnvelope(
        protocol_identity="nsmf.event",
        correlation_id=correlation,
        event_id="evt-1",
        event_type="nsmf.create-sm-context",
        payload={"psi": "1"},
    )


class AssuredResolutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = AssuranceFixture(self)
        self.assurance = self.fixture.validate()
        self.catalog = SkillCatalog()
        self.generation = self.catalog.activate_assured((self.assurance,))
        self.when = WhenAbsent()
        self.model = SelectOnlyCandidate()
        self.resolver = SkillResolver(
            self.catalog,
            schema_qualifier=QualifyPass(),
            when_evaluator=self.when,
            selection_model=self.model,
            run_facts=Facts(),
            run_ids=Ids(),
        )

    def test_bound_run_pins_the_assurance_identity(self) -> None:
        outcome = self.resolver.resolve_new_event(event())
        self.assertEqual(ResolutionStatus.BOUND, outcome.status)
        self.assertIsNotNone(outcome.run)
        self.assertEqual(
            assurance_digest(self.assurance), outcome.run.assurance_digest
        )
        self.assertEqual(
            assurance_digest(self.assurance),
            self.catalog.assurance_digest("example"),
        )

    def test_continuation_reuses_the_pinned_assurance(self) -> None:
        bound = self.resolver.resolve_new_event(event())
        run = bound.run
        self.assertIsNotNone(run)
        self.resolver.complete_run(run.run_id)
        # A NEW generation with a different Assurance must not rewrite the Run.
        other = AssuranceFixture(self)
        other.files["skills/example/compiled/procedure.json"] = (
            '{"start":"act","nodes":{"act":{"operation":'
            '{"capability":"urn:example:run","arguments":{"psi":"2"}}}}}'
        ).encode("utf-8")
        second = other.validate()
        self.catalog.activate_assured((second,))
        self.assertNotEqual(
            assurance_digest(second), assurance_digest(self.assurance)
        )
        restored = self.resolver.get_run(run.run_id)
        self.assertEqual(
            assurance_digest(self.assurance), restored.assurance_digest
        )
        self.assertEqual(2, self.catalog.generation)

    def test_continuation_does_not_reevaluate_when(self) -> None:
        bound = self.resolver.resolve_new_event(event())
        run = bound.run
        self.assertIsNotNone(run)
        evaluations_before = self.when.calls
        selections_before = self.model.calls
        continuation = ContinuationRequest(
            protocol_identity="nsmf.event",
            correlation_id="corr-1",
            message_id="msg-1",
            skill_id="example",
            catalog_generation=run.catalog_generation,
            artifact_ref=run.artifact_ref,
            node_position=run.node_position,
            wait_position="act",
        )
        result = self.resolver.resolve_continuation(continuation)
        self.assertTrue(result.accepted)
        self.assertEqual(evaluations_before, self.when.calls)
        self.assertEqual(selections_before, self.model.calls)
        self.assertEqual(
            assurance_digest(self.assurance), result.run.assurance_digest
        )


class SkillOnlyResolutionTests(unittest.TestCase):
    def setUp(self) -> None:
        import tempfile
        from pathlib import Path

        from ca_agent_next.skills import SkillImporter

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name) / "plain"
        root.mkdir()
        (root / "SKILL.md").write_bytes(
            b"---\nname: plain\ndescription: Plain skill.\n---\n# Plain\n"
        )
        self.catalog = SkillCatalog()
        self.catalog.activate((SkillImporter.import_package(root),))
        self.resolver = SkillResolver(
            self.catalog,
            schema_qualifier=QualifyPass(),
            when_evaluator=WhenAbsent(),
            selection_model=SelectOnlyCandidate(),
            run_facts=Facts(),
            run_ids=Ids(),
        )

    def test_skill_only_run_has_no_assurance_digest(self) -> None:
        outcome = self.resolver.resolve_new_event(event("corr-plain"))
        self.assertEqual(ResolutionStatus.BOUND, outcome.status)
        self.assertIsNone(outcome.run.assurance_digest)
        self.assertFalse(outcome.skill.has_assurance)

    def test_catalog_reports_no_assurance_for_skill_only(self) -> None:
        from ca_agent_next.skills import CatalogError

        with self.assertRaises(CatalogError):
            self.catalog.assurance("plain")


if __name__ == "__main__":
    unittest.main()
