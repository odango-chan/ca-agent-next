"""SR-007 / issue #214: the Host → Provider typed-MAS MUTATION dispatch hop.

Closes the last Host-side gap before a real Host→Provider→Owner lifecycle run:
the Host now projects the private ``hostInvocation`` from the verified Run
context and emits it on the Provider v2 ``invoke`` frame, while READ frames stay
unchanged and a MUTATION without the projected scope is refused before any I/O.

The Provider peer is the counting fixture ``tests/fixtures/provider_v2_fake.py``
(not the real Provider). It records the exact ``hostInvocation`` object it
received, so the frame assertion is made against what crossed the process
boundary. No real Owner process runs; Real 5GC E2E stays NOT_RUN.
"""

from __future__ import annotations

import dataclasses
import itertools
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ca_agent_next.plugins import (  # noqa: E402
    PluginError,
    PluginErrorCode,
    PluginManager,
    ProviderBindingSpec,
    ProviderLimits,
    ProviderV2Config,
    StdioProviderV2Driver,
)
from ca_agent_next.runtime import (  # noqa: E402
    ActionBoundary,
    ActionRejectionCode,
    ActionRequest,
    ActionScope,
    ActionStatus,
    HOST_CONTEXT_FIELDS,
    InMemoryInvocationJournal,
    MutationGateway,
    MutationGatewayCode,
    MutationGatewayError,
    MutationIdentity,
    OwnerIdentity,
    OwnerInvocationScope,
    OwnerScope,
    ProviderOwnerEvidenceSource,
    TransactionIdentity,
    load_runtime_bindings,
    require_mutation_binding,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
FAKE_PROVIDER = Path(__file__).resolve().parent / "fixtures" / "provider_v2_fake.py"
SIDECAR = (
    Path(__file__).resolve().parent
    / "fixtures"
    / "provider"
    / "runtime-bindings-owner160.yaml"
)

PROVIDER_ID = "ca-test.mutation-provider"
PROVIDER_VERSION = "3.0.0"
CATALOG_VERSION = "cat-mutation-1"

#: The REAL published Owner 1.6.0 capability/callable/backend ids for Create SM
#: Context, taken from the Provider-generated sidecar fixture.
CAPABILITY = "mas.sc.context.create"
OWNER_CALLABLE = "SC.CREATE_SM_CONTEXT"
BACKEND_OPERATION = "openamsm.smf.mas.sc.create_sm_context"
HOST_INVOCATION_VERSION = "openamsm.mas-host-invocation/v1"

READ_CAPABILITY = "mas.receipt.query"
READ_CALLABLE = "MAS.RECEIPT_QUERY"
READ_BACKEND = "openamsm.smf.mas.receipt.query"

OWNER = OwnerIdentity(
    owner_id="openamsm.smf.mas",
    instance_id="mas-1",
    build_identity="openamsm-1.6.0+build7",
    deployment_id="deploy-1",
)
OWNER_SCOPE = OwnerScope(
    supi="imsi-001010000000001",
    psi=1,
    session_ref="smf-session-1",
    session_generation="1",
    sm_context_ref="smctx-1",
)
RUN_ID = "run-mutation-1"
SKILL_ID = "example-skill"


def _mutation_scope() -> ActionScope:
    return ActionScope(
        run_id=RUN_ID,
        skill_id=SKILL_ID,
        catalog_generation=1,
        business_capabilities=frozenset({CAPABILITY, READ_CAPABILITY}),
        system_capabilities=frozenset(),
        capability_effects={CAPABILITY: "MUTATION", READ_CAPABILITY: "READ"},
    )


def _mutation_identity() -> MutationIdentity:
    return MutationIdentity(
        run_id=RUN_ID,
        skill_id=SKILL_ID,
        node_id="create",
        stage="operation",
        capability_id=CAPABILITY,
        callable_id=OWNER_CALLABLE,
        binding_dependency_id="mas",
        binding_stable_package_id="urn:openamsm:mas:tool-contracts",
        assurance_digest="sha256:assurance",
        catalog_generation=1,
        scope=OWNER_SCOPE,
        transaction=TransactionIdentity(correlation_id="corr-mut-1"),
        owner=OWNER,
    )


def _published_binding():
    import yaml

    package = load_runtime_bindings(
        yaml.safe_load(SIDECAR.read_text(encoding="utf-8"))
    )
    return require_mutation_binding(
        package,
        capability_id=CAPABILITY,
        owner_callable_id=OWNER_CALLABLE,
        action_scope_fields=HOST_CONTEXT_FIELDS,
    )


def _host_invocation(original_invocation_id: str) -> dict:
    """The exact 8-field typed-MAS object the Provider must receive."""
    return {
        "version": HOST_INVOCATION_VERSION,
        "deploymentId": OWNER.deployment_id,
        "ownerInstanceId": OWNER.instance_id,
        "originalInvocationId": original_invocation_id,
        "sessionRef": OWNER_SCOPE.session_ref,
        "supi": OWNER_SCOPE.supi,
        "psi": OWNER_SCOPE.psi,
        "smContextRef": OWNER_SCOPE.sm_context_ref,
    }


class SequenceIds:
    def __init__(self, prefix: str = "orig") -> None:
        self._counter = itertools.count(1)
        self._prefix = prefix

    def allocate(self) -> str:
        return f"{self._prefix}-{next(self._counter)}"


class _ProviderResponseClient:
    """Test double for the typed Provider mutation-response port (no transport)."""

    def fetch_response(self, original_invocation_id: str) -> object:
        receipt = {
            "schemaVersion": "openamsm.mas-mutation-receipt/v1",
            "receiptId": "receipt-" + original_invocation_id,
            "phase": "TERMINAL",
            "state": "COMMITTED",
            "owner": dict(OWNER.as_mapping()),
            "originalInvocationId": original_invocation_id,
            "operation": {
                "callable": OWNER_CALLABLE,
                "mas": "smf",
                "op": "create_sm_context",
                "stepId": "s1",
                "effect": "MUTATION",
            },
            "scope": dict(OWNER_SCOPE.as_mapping()),
            "transaction": {"correlationId": "corr-mut-1"},
            "resultDigest": "sha256:result",
        }
        return {
            "observation": {"receipt": receipt},
            "commit": {
                "originalInvocationId": original_invocation_id,
                "commitState": "COMMITTED",
            },
        }


class _MutationProviderTestCase(unittest.TestCase):
    """Spawns the counting fixture Provider with one MUTATION + one READ binding."""

    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="ca-mutation-dispatch-test-")
        self.addCleanup(shutil.rmtree, self._tmp, True)
        self.trace = Path(self._tmp) / "trace.jsonl"
        self.manager = self._start_provider()
        self.addCleanup(self.manager.shutdown_all)

    def _start_provider(self) -> PluginManager:
        tmp = Path(self._tmp)
        config_path = tmp / "provider-config.json"
        config_path.write_text(
            json.dumps(
                {
                    "providerId": PROVIDER_ID,
                    "providerVersion": PROVIDER_VERSION,
                    "catalogVersion": CATALOG_VERSION,
                    "bindings": [
                        {"backendOperationId": BACKEND_OPERATION, "effect": "MUTATION"},
                        {"backendOperationId": READ_BACKEND, "effect": "READ"},
                    ],
                    "trace": str(self.trace),
                }
            ),
            encoding="utf-8",
        )
        config = ProviderV2Config(
            provider_id=PROVIDER_ID,
            provider_version=PROVIDER_VERSION,
            catalog_version=CATALOG_VERSION,
            executable=sys.executable,
            args=(str(FAKE_PROVIDER), "--config", str(config_path)),
            cwd=str(REPO_ROOT),
            bindings=(
                ProviderBindingSpec(
                    OWNER_CALLABLE, BACKEND_OPERATION, effect="MUTATION"
                ),
                ProviderBindingSpec(READ_CALLABLE, READ_BACKEND, effect="READ"),
            ),
            limits=ProviderLimits(max_call_duration_ms=5000),
            initialize_timeout=10.0,
            request_timeout=10.0,
            shutdown_timeout=2.0,
        )
        driver = StdioProviderV2Driver(config)
        manager = PluginManager(object())
        manager.register_driver(driver)
        return manager

    def _trace_events(self, event: str) -> list[dict]:
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            if not self.trace.exists():
                time.sleep(0.02)
                continue
            records = [
                json.loads(line)
                for line in self.trace.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            found = [record for record in records if record.get("event") == event]
            if found:
                return found
            time.sleep(0.02)
        self.fail(f"trace event {event!r} was not observed")

    def _invoke_starts(self) -> list[dict]:
        return self._trace_events("invoke_start")

    def _trace_events_or_empty(self) -> list[dict]:
        """The invoke frames observed so far, without waiting for one."""
        time.sleep(0.1)
        if not self.trace.exists():
            return []
        records = [
            json.loads(line)
            for line in self.trace.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        return [record for record in records if record.get("event") == "invoke_start"]


class DriverMutationFrameTests(_MutationProviderTestCase):
    def test_mutation_binding_is_accepted_and_emits_the_exact_host_invocation(
        self,
    ) -> None:
        expected = _host_invocation("orig-direct-1")
        outcome = self.manager.invoke_tool(
            PROVIDER_ID,
            OWNER_CALLABLE,
            {"psi": 1},
            invocation_id="orig-direct-1",
            host_invocation=expected,
            timeout=10,
        )
        self.assertEqual("result", outcome.status.value)
        starts = self._invoke_starts()
        self.assertEqual(1, len(starts))
        # Exactly the 8-field typed-MAS object crossed the process boundary.
        self.assertEqual(expected, starts[0]["hostInvocation"])
        self.assertEqual(8, len(starts[0]["hostInvocation"]))
        self.assertEqual(
            HOST_INVOCATION_VERSION, starts[0]["hostInvocation"]["version"]
        )

    def test_read_invoke_frame_is_unchanged(self) -> None:
        outcome = self.manager.invoke_tool(
            PROVIDER_ID,
            READ_CALLABLE,
            {"psi": 1},
            invocation_id="read-1",
            timeout=10,
        )
        self.assertEqual("result", outcome.status.value)
        starts = self._invoke_starts()
        self.assertEqual(1, len(starts))
        # No private hostInvocation key on the READ frame.
        self.assertFalse(starts[0]["hasHostInvocation"])
        self.assertIsNone(starts[0]["hostInvocation"])

    def test_mutation_binding_cannot_be_dispatched_as_a_plain_tool(self) -> None:
        with self.assertRaises(PluginError) as caught:
            self.manager.invoke_tool(
                PROVIDER_ID,
                OWNER_CALLABLE,
                {},
                invocation_id="plain-mutation",
                timeout=10,
            )
        self.assertEqual(
            PluginErrorCode.BACKEND_OPERATION_UNSUPPORTED, caught.exception.code
        )
        self.assertEqual([], self._trace_events_or_empty())

    def test_read_binding_rejects_the_typed_host_invocation(self) -> None:
        with self.assertRaises(PluginError) as caught:
            self.manager.invoke_tool(
                PROVIDER_ID,
                READ_CALLABLE,
                {},
                invocation_id="read-typed",
                host_invocation=_host_invocation("read-typed"),
                timeout=10,
            )
        self.assertEqual(
            PluginErrorCode.BACKEND_OPERATION_UNSUPPORTED, caught.exception.code
        )

    def test_host_invocation_key_set_is_strict(self) -> None:
        widened = dict(_host_invocation("strict-1"))
        widened["supi2"] = "imsi-001010000000002"
        with self.assertRaises(PluginError) as caught:
            self.manager.invoke_tool(
                PROVIDER_ID,
                OWNER_CALLABLE,
                {},
                invocation_id="strict-1",
                host_invocation=widened,
                timeout=10,
            )
        self.assertEqual(
            PluginErrorCode.INVALID_ARGUMENT, caught.exception.code
        )

    def test_host_invocation_original_id_must_match_the_invocation(self) -> None:
        with self.assertRaises(PluginError) as caught:
            self.manager.invoke_tool(
                PROVIDER_ID,
                OWNER_CALLABLE,
                {},
                invocation_id="orig-a",
                host_invocation=_host_invocation("orig-b"),
                timeout=10,
            )
        self.assertEqual(
            PluginErrorCode.INVALID_ARGUMENT, caught.exception.code
        )


class BoundaryFailClosedTests(_MutationProviderTestCase):
    def _boundary(self) -> ActionBoundary:
        return ActionBoundary(
            self.manager,
            plugin_id=PROVIDER_ID,
            capability_bindings={
                CAPABILITY: OWNER_CALLABLE,
                READ_CAPABILITY: READ_CALLABLE,
            },
        )

    def _mutation_request(self, **overrides) -> ActionRequest:
        base = dict(
            run_id=RUN_ID,
            catalog_generation=1,
            skill_id=SKILL_ID,
            capability_id=CAPABILITY,
            effect="MUTATION",
            arguments={"psi": 1},
            correlation_id="corr-mut-1",
            invocation_id="orig-boundary-1",
        )
        base.update(overrides)
        return ActionRequest(**base)

    def test_missing_owner_scope_is_rejected_before_any_io(self) -> None:
        outcome = self._boundary().dispatch(
            self._mutation_request(host_invocation=_host_invocation("orig-boundary-1")),
            _mutation_scope(),
        )
        self.assertEqual(ActionStatus.REJECTED, outcome.status)
        self.assertEqual(
            ActionRejectionCode.OWNER_INVOCATION_SCOPE_MISSING, outcome.code
        )
        self.assertEqual([], self._trace_events_or_empty())

    def test_missing_host_invocation_is_rejected_before_any_io(self) -> None:
        scope = OwnerInvocationScope(
            supi=OWNER_SCOPE.supi,
            psi=OWNER_SCOPE.psi,
            session_ref=OWNER_SCOPE.session_ref,
            session_generation=OWNER_SCOPE.session_generation,
            deployment_id=OWNER.deployment_id,
            owner_instance_id=OWNER.instance_id,
            sm_context_ref=OWNER_SCOPE.sm_context_ref,
        )
        outcome = self._boundary().dispatch(
            self._mutation_request(owner_scope=scope), _mutation_scope()
        )
        self.assertEqual(ActionStatus.REJECTED, outcome.status)
        self.assertEqual(
            ActionRejectionCode.OWNER_INVOCATION_BINDING_MISSING, outcome.code
        )
        self.assertEqual([], self._trace_events_or_empty())

    def test_host_invocation_original_id_mismatch_is_rejected(self) -> None:
        scope = OwnerInvocationScope(
            supi=OWNER_SCOPE.supi,
            psi=OWNER_SCOPE.psi,
            session_ref=OWNER_SCOPE.session_ref,
            session_generation=OWNER_SCOPE.session_generation,
            deployment_id=OWNER.deployment_id,
            owner_instance_id=OWNER.instance_id,
            sm_context_ref=OWNER_SCOPE.sm_context_ref,
        )
        outcome = self._boundary().dispatch(
            self._mutation_request(
                owner_scope=scope,
                host_invocation=_host_invocation("orig-other"),
            ),
            _mutation_scope(),
        )
        self.assertEqual(ActionStatus.REJECTED, outcome.status)
        self.assertEqual(
            ActionRejectionCode.OWNER_INVOCATION_ORIGINAL_ID_MISMATCH,
            outcome.code,
        )
        self.assertEqual([], self._trace_events_or_empty())

    def test_read_stage_frame_stays_unchanged_through_the_boundary(self) -> None:
        outcome = self._boundary().dispatch(
            ActionRequest(
                run_id=RUN_ID,
                catalog_generation=1,
                skill_id=SKILL_ID,
                capability_id=READ_CAPABILITY,
                effect="READ",
                arguments={"psi": 1},
                correlation_id="corr-read-1",
            ),
            _mutation_scope(),
        )
        self.assertEqual(ActionStatus.OBSERVATION, outcome.status)
        starts = self._invoke_starts()
        self.assertEqual(1, len(starts))
        self.assertFalse(starts[0]["hasHostInvocation"])


class GatewayMutationHopTests(_MutationProviderTestCase):
    def _gateway(self, *, with_evidence: bool) -> MutationGateway:
        return MutationGateway(
            boundary=ActionBoundary(
                self.manager,
                plugin_id=PROVIDER_ID,
                capability_bindings={CAPABILITY: OWNER_CALLABLE},
            ),
            journal=InMemoryInvocationJournal(),
            invocation_ids=SequenceIds(),
            owner_evidence=(
                ProviderOwnerEvidenceSource(_ProviderResponseClient())
                if with_evidence
                else None
            ),
            owner_invocation_bindings={CAPABILITY: _published_binding()},
        )

    def test_provider_success_stays_unknown_without_receipt_evidence(self) -> None:
        result = self._gateway(with_evidence=False).dispatch_mutation(
            identity=_mutation_identity(),
            scope=_mutation_scope(),
            arguments={"psi": 1},
        )
        # IPC/provider success is NOT a commit.
        self.assertEqual(MutationGatewayCode.UNKNOWN, result.code)
        self.assertFalse(result.committed)
        starts = self._invoke_starts()
        self.assertEqual(1, len(starts))
        self.assertEqual(
            _host_invocation("orig-1"), starts[0]["hostInvocation"]
        )

    def test_provider_success_with_receipt_evidence_is_committed(self) -> None:
        result = self._gateway(with_evidence=True).dispatch_mutation(
            identity=_mutation_identity(),
            scope=_mutation_scope(),
            arguments={"psi": 1},
        )
        self.assertEqual(MutationGatewayCode.COMMITTED, result.code)
        self.assertTrue(result.committed)
        self.assertEqual(
            result.journal_entry.original_invocation_id,
            result.owner_outcome.original_invocation_id,
        )
        starts = self._invoke_starts()
        self.assertEqual(
            result.journal_entry.original_invocation_id,
            starts[0]["hostInvocation"]["originalInvocationId"],
        )


class GatewayProjectionFailClosedTests(unittest.TestCase):
    """A MUTATION that cannot be projected never reaches the dispatch boundary."""

    class _RecordingBoundary:
        def __init__(self) -> None:
            self.calls: list[object] = []

        def dispatch(self, request: object, scope: object) -> object:
            self.calls.append(request)
            raise AssertionError("a refused projection must not dispatch")

    def _gateway(self, boundary):
        return MutationGateway(
            boundary=boundary,
            journal=InMemoryInvocationJournal(),
            invocation_ids=SequenceIds(),
            owner_invocation_bindings={CAPABILITY: _published_binding()},
        )

    def test_empty_owner_scope_is_refused_before_dispatch(self) -> None:
        boundary = self._RecordingBoundary()
        identity = dataclasses.replace(
            _mutation_identity(),
            scope=OwnerScope(
                supi="",
                psi=1,
                session_ref="smf-session-1",
                session_generation="1",
            ),
        )
        with self.assertRaises(MutationGatewayError) as caught:
            self._gateway(boundary).dispatch_mutation(
                identity=identity,
                scope=_mutation_scope(),
                arguments={},
            )
        # Fail closed with the projection's stable owner code, not a READ fallback.
        self.assertEqual("OWNER_INVOCATION_SCOPE_MISSING", caught.exception.code)
        self.assertEqual([], boundary.calls)

    def test_missing_published_binding_is_refused_before_dispatch(self) -> None:
        boundary = self._RecordingBoundary()
        with self.assertRaises(MutationGatewayError) as caught:
            MutationGateway(
                boundary=boundary,
                journal=InMemoryInvocationJournal(),
                invocation_ids=SequenceIds(),
                owner_invocation_bindings={},
            ).dispatch_mutation(
                identity=_mutation_identity(),
                scope=_mutation_scope(),
                arguments={},
            )
        self.assertEqual(
            MutationGatewayCode.OWNER_INVOCATION_BINDING_MISSING,
            caught.exception.code,
        )
        self.assertEqual([], boundary.calls)


class RealProviderCatalogEnvelopeTests(unittest.TestCase):
    """The real Provider v2 catalog envelope.

    provider-protocol-v2.md section 3: ``supported`` carries backend operation
    IDs and the descriptors travel in ``bindings``. The historical fixture
    envelope (descriptor objects inside ``supported``) is still accepted, but a
    live Provider must be consumable - this test pins the real shape end to end
    through the stock driver and proves a MUTATION reaches COMMITTED.
    """

    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="ca-real-catalog-envelope-")
        self.addCleanup(shutil.rmtree, self._tmp, True)
        self.trace = Path(self._tmp) / "trace.jsonl"
        config_path = Path(self._tmp) / "provider-config.json"
        config_path.write_text(
            json.dumps(
                {
                    "providerId": PROVIDER_ID,
                    "providerVersion": PROVIDER_VERSION,
                    "catalogVersion": CATALOG_VERSION,
                    "mode": "catalog_ids_envelope",
                    "bindings": [
                        {
                            "backendOperationId": BACKEND_OPERATION,
                            "effect": "MUTATION",
                        }
                    ],
                    "trace": str(self.trace),
                }
            ),
            encoding="utf-8",
        )
        config = ProviderV2Config(
            provider_id=PROVIDER_ID,
            provider_version=PROVIDER_VERSION,
            catalog_version=CATALOG_VERSION,
            executable=sys.executable,
            args=(str(FAKE_PROVIDER), "--config", str(config_path)),
            cwd=str(REPO_ROOT),
            bindings=(
                ProviderBindingSpec(
                    OWNER_CALLABLE, BACKEND_OPERATION, effect="MUTATION"
                ),
            ),
            limits=ProviderLimits(max_call_duration_ms=5000),
        )
        self.driver = StdioProviderV2Driver(config)
        self.manager = PluginManager(object())
        self.manager.register_driver(self.driver)
        self.addCleanup(self.manager.shutdown_all)

    def test_catalog_ids_envelope_is_ready_and_committed(self) -> None:
        self.assertEqual("READY", self.driver.binding_status(OWNER_CALLABLE))
        gateway = MutationGateway(
            boundary=ActionBoundary(
                self.manager,
                plugin_id=PROVIDER_ID,
                capability_bindings={CAPABILITY: OWNER_CALLABLE},
            ),
            journal=InMemoryInvocationJournal(),
            invocation_ids=SequenceIds(),
            owner_evidence=ProviderOwnerEvidenceSource(
                _ProviderResponseClient()
            ),
            owner_invocation_bindings={CAPABILITY: _published_binding()},
        )
        result = gateway.dispatch_mutation(
            identity=_mutation_identity(),
            scope=_mutation_scope(),
            arguments={"psi": 1},
        )
        self.assertEqual(MutationGatewayCode.COMMITTED, result.code)
        self.assertTrue(result.committed)


if __name__ == "__main__":
    unittest.main()
