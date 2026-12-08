"""D1b-2 / issue #215: ActionScope derived from a validated Assurance.

The Scope is the authorization surface. It must come from the validated
projection and the Run that pinned it — never from a Skill, a model, or the
Mutation Gateway. These tests pin that rule.

FIXTURE_ONLY: the Assurance here is a labelled fixture, not formal interop.
"""

from __future__ import annotations

import unittest

from ca_agent_next.runtime import ActionScope
from ca_agent_next.skills import ResolverRun
from ca_agent_next.skills._assurance import assurance_digest

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_assurance import AssuranceFixture  # noqa: E402


def run_for(assurance, *, digest: str | None = None, skill_id: str | None = None) -> ResolverRun:
    return ResolverRun(
        run_id="run-1",
        protocol_identity="nsmf.event",
        correlation_id="corr-1",
        catalog_generation=1,
        skill_id=skill_id or assurance.skill_id,
        artifact_ref="artifact://1",
        node_position="act",
        wait_position="act",
        assurance_digest=assurance_digest(assurance) if digest is None else digest,
    )


class ScopeFromAssuranceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = AssuranceFixture(self)
        self.assurance = self.fixture.validate()

    def test_scope_is_exactly_the_compiled_capabilities(self) -> None:
        scope = ActionScope.for_assurance(run_for(self.assurance), self.assurance)
        self.assertEqual(
            frozenset({"urn:example:run", "urn:example:observe"}),
            scope.business_capabilities,
        )
        self.assertEqual("run-1", scope.run_id)
        self.assertEqual("example", scope.skill_id)
        self.assertEqual(1, scope.catalog_generation)

    def test_scope_never_contains_an_uncompiled_capability(self) -> None:
        scope = ActionScope.for_assurance(run_for(self.assurance), self.assurance)
        self.assertNotIn("urn:not:compiled", scope.business_capabilities)
        self.assertIsInstance(scope.business_capabilities, frozenset)

    def test_scope_preserves_each_binding_effect(self) -> None:
        """F2: the Scope carries the Assurance Effect, not just the Capability."""
        scope = ActionScope.for_assurance(run_for(self.assurance), self.assurance)
        self.assertEqual(
            {"urn:example:run": "MUTATION", "urn:example:observe": "READ"},
            dict(scope.capability_effects),
        )
        self.assertEqual("MUTATION", scope.effect_for("urn:example:run"))
        self.assertEqual("READ", scope.effect_for("urn:example:observe"))
        self.assertIsNone(scope.effect_for("urn:not:compiled"))

    def test_scope_refuses_a_binding_whose_kind_and_effect_conflict(self) -> None:
        """A READ Effect on an ``operation`` binding must not be silently kept."""
        # The Compiler enforces observation=>READ but not operation=>MUTATION, so
        # the Scope is the last place this contradiction can be refused.
        self.fixture.manifest["skills"][0]["capabilityBindings"][0]["effect"] = "READ"
        assurance = self.fixture.validate()
        with self.assertRaises(ValueError) as caught:
            ActionScope.for_assurance(run_for(assurance), assurance)
        self.assertIn("conflict", str(caught.exception))

    def test_system_capabilities_are_the_host_owned_pair_only(self) -> None:
        scope = ActionScope.for_assurance(run_for(self.assurance), self.assurance)
        self.assertEqual(
            frozenset({"host.skill-resource.read", "host.skill-script.execute"}),
            scope.system_capabilities,
        )

    def test_unpinned_assurance_is_refused(self) -> None:
        # A Run bound to a different Assurance must never inherit this Scope.
        with self.assertRaises(ValueError):
            ActionScope.for_assurance(
                run_for(self.assurance, digest="sha256:other"), self.assurance
            )

    def test_run_without_pinned_assurance_is_refused(self) -> None:
        unpinned = ResolverRun(
            run_id="run-1",
            protocol_identity="nsmf.event",
            correlation_id="corr-1",
            catalog_generation=1,
            skill_id="example",
            artifact_ref="artifact://1",
            node_position="act",
            wait_position="act",
        )
        with self.assertRaises(ValueError):
            ActionScope.for_assurance(unpinned, self.assurance)

    def test_skill_mismatch_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            ActionScope.for_assurance(
                run_for(self.assurance, skill_id="other-skill"), self.assurance
            )

    def test_non_projection_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            ActionScope.for_assurance(run_for(self.assurance), object())

    def test_plain_candidate_still_gets_an_empty_business_scope(self) -> None:
        scope = ActionScope.for_skill(run_for(self.assurance), self.fixture.candidate())
        self.assertEqual(frozenset(), scope.business_capabilities)


if __name__ == "__main__":
    unittest.main()
