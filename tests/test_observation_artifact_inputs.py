"""Host-owned observation artifact inputs (issue #197 M2 follow-up).

Proves the minimal real Host support the full formal modify Procedure needs for
its `decode_n1` observation:

* ``ActionRequest.artifact_inputs`` carries Host-owned private material
  (slot -> raw bytes) that never appears in a Skill/LLM/caller argument;
* ``ActionBoundary`` forwards it only for a READ dispatch and rejects it on a
  MUTATION;
* ``PluginManager`` forwards it to the Provider v2 driver, which stages the
  bytes into the Host ArtifactStore and injects only an ``artifactRef`` at the
  declared slot pointer (the Provider really GETs the bytes);
* ``ProcedureRunner`` takes the per-Capability material from the composition
  root and attaches it to the observation ActionRequest.

The N1 material used here is the committed real 33-byte Mock AMF
PDU Session Modification Request (see tests/e2e/artifacts/n1/PROVENANCE.md).
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ca_agent_next.artifacts import ArtifactLimits
from ca_agent_next.plugins import (
    ArtifactSlotSpec,
    PluginError,
    PluginManager,
    ProviderBindingSpec,
    ProviderLimits,
    ProviderV2Config,
    StdioProviderV2Driver,
    ToolStatus,
)
from ca_agent_next.runtime import (
    ActionBoundary,
    ActionEffect,
    ActionOutcome,
    ActionRequest,
    ActionScope,
    ActionStatus,
    ProcedureRunner,
    parse_procedure,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
FAKE_PROVIDER = Path(__file__).resolve().parent / "fixtures" / "provider_v2_fake.py"
N1_PATH = REPO_ROOT / "tests" / "e2e" / "artifacts" / "n1" / "modify-request.n1"
N1_SHA256 = "21c9f0f9338b929a41a1f5bff833f4b022d9d53f8f0a7ddce9edfc0445581f6b"
NAS_MEDIA = "application/vnd.3gpp.5gnas"
PROVIDER_ID = "ca-test.observation-artifacts"
PROVIDER_VERSION = "3.0.0"
CATALOG_VERSION = "cat-observation-1"
READ_CALLABLE = "ca-client-tools.codec.nas.5gsm.decode"
READ_BACKEND = "protocol.nas.5gsm.decode"
READ_CAPABILITY = "protocol.nas.5gsm.decode"
MUTATION_CAPABILITY = "mas.upn.up.qos.delta"
MUTATION_CALLABLE = "UPN.MODIFY_QOS_DELTA"
MUTATION_BACKEND = "openamsm.smf.mas.upn.modify_qos_delta"


class _ProviderFixture(unittest.TestCase):
    """Starts the counting fixture Provider with one artifact READ binding."""

    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="ca-observation-artifacts-")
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
                            "backendOperationId": READ_BACKEND,
                            "effect": "READ",
                            "artifactSlots": {
                                "inputs": [
                                    {
                                        "slot": "n1Message",
                                        "pointer": "/n1_sm",
                                        "mediaType": NAS_MEDIA,
                                        "required": True,
                                    }
                                ],
                                "outputs": [],
                            },
                        },
                        {
                            "backendOperationId": MUTATION_BACKEND,
                            "effect": "MUTATION",
                        },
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
                    READ_CALLABLE,
                    READ_BACKEND,
                    effect="READ",
                    input_slots=(
                        ArtifactSlotSpec(
                            pointer="/n1_sm",
                            slot="n1Message",
                            media_type=NAS_MEDIA,
                            required=True,
                        ),
                    ),
                ),
                ProviderBindingSpec(
                    MUTATION_CALLABLE, MUTATION_BACKEND, effect="MUTATION"
                ),
            ),
            limits=ProviderLimits(max_call_duration_ms=5000),
            artifact_limits=ArtifactLimits(ttl_seconds=60),
            artifact_root=Path(self._tmp) / "artifacts",
        )
        self.driver = StdioProviderV2Driver(config)
        self.manager = PluginManager(object())
        self.manager.register_driver(self.driver)
        self.addCleanup(self.manager.shutdown_all)

    def _trace_events(self, event: str) -> list[dict]:
        if not self.trace.exists():
            return []
        return [
            json.loads(line)
            for line in self.trace.read_text(encoding="utf-8").splitlines()
            if line.strip() and json.loads(line).get("event") == event
        ]


class ObservationArtifactPlumbingTests(_ProviderFixture):
    def test_read_dispatch_stages_host_bytes_and_provider_gets_them(self) -> None:
        n1 = N1_PATH.read_bytes()
        self.assertEqual(N1_SHA256, hashlib.sha256(n1).hexdigest())
        self.assertEqual("READY", self.driver.binding_status(READ_CALLABLE))
        outcome = self.manager.invoke_tool(
            PROVIDER_ID,
            READ_CALLABLE,
            {},
            invocation_id="read-artifact-1",
            timeout=10,
            artifact_inputs={"n1Message": n1},
        )
        self.assertEqual(ToolStatus.RESULT, outcome.status)
        assert outcome.result is not None
        # The fixture Provider really resolved the reference through the Host
        # artifact channel: one codec input was received with the exact bytes.
        self.assertEqual(1, outcome.result.get("codecCalls"))
        received = outcome.result.get("received") or []
        self.assertEqual(1, len(received))
        self.assertEqual(33, received[0]["byteLength"])
        self.assertEqual("n1Message", received[0]["slot"])
        # The Provider-visible argument holds only the reference object.
        invoke = self._trace_events("invoke_start")
        self.assertEqual(1, len(invoke))
        self.assertEqual(READ_BACKEND, invoke[0]["backendOperationId"])

    def test_read_without_host_material_fails_closed(self) -> None:
        with self.assertRaises(PluginError):
            self.manager.invoke_tool(
                PROVIDER_ID,
                READ_CALLABLE,
                {},
                invocation_id="read-artifact-missing",
                timeout=10,
            )
        self.assertEqual([], self._trace_events("invoke_start"))

    def test_boundary_rejects_artifact_inputs_on_a_mutation(self) -> None:
        boundary = ActionBoundary(
            self.manager,
            plugin_id=PROVIDER_ID,
            capability_bindings={
                READ_CAPABILITY: READ_CALLABLE,
                MUTATION_CAPABILITY: MUTATION_CALLABLE,
            },
        )
        scope = ActionScope(
            run_id="run-obs-1",
            skill_id="modify-pdu-session-mas",
            catalog_generation=1,
            business_capabilities=frozenset(
                {READ_CAPABILITY, MUTATION_CAPABILITY}
            ),
            system_capabilities=frozenset(),
            capability_effects={
                READ_CAPABILITY: ActionEffect.READ,
                MUTATION_CAPABILITY: ActionEffect.MUTATION,
            },
        )
        outcome = boundary.dispatch(
            ActionRequest(
                run_id="run-obs-1",
                catalog_generation=1,
                skill_id="modify-pdu-session-mas",
                capability_id=MUTATION_CAPABILITY,
                effect=ActionEffect.MUTATION,
                arguments={},
                correlation_id="corr-1",
                invocation_id="mutation-with-artifact",
                artifact_inputs={"n1Message": N1_PATH.read_bytes()},
            ),
            scope,
        )
        self.assertEqual(ActionStatus.REJECTED, outcome.status)
        self.assertEqual([], self._trace_events("invoke_start"))


class _RecordingBoundary:
    def __init__(self) -> None:
        self.requests: list[ActionRequest] = []

    def dispatch(self, request: ActionRequest, scope: ActionScope) -> ActionOutcome:
        self.requests.append(request)
        return ActionOutcome(
            status=ActionStatus.OBSERVATION,
            code="ACTION_OBSERVED",
            capability_id=request.capability_id,
            invocation_id=request.invocation_id or "read-1",
            observation={"ok": True},
        )


class _AlwaysPassPredicates:
    def evaluate(self, **_: object) -> str:
        return "PASS"


class ObservationMaterialRunnerTests(unittest.TestCase):
    PROCEDURE = {
        "start": "decode",
        "nodes": {
            "decode": {
                "observation": {
                    "capability": READ_CAPABILITY,
                    "arguments": {},
                }
            }
        },
    }

    def test_runner_attaches_material_to_the_observation_request(self) -> None:
        boundary = _RecordingBoundary()
        scope = ActionScope(
            run_id="run-obs-2",
            skill_id="modify-pdu-session-mas",
            catalog_generation=1,
            business_capabilities=frozenset({READ_CAPABILITY}),
            system_capabilities=frozenset(),
            capability_effects={READ_CAPABILITY: ActionEffect.READ},
        )
        runner = ProcedureRunner(
            procedure=parse_procedure(self.PROCEDURE),
            scope=scope,
            boundary=boundary,
            predicates=_AlwaysPassPredicates(),
            correlation_id="corr-obs-2",
            observation_materials={
                READ_CAPABILITY: {"n1Message": N1_PATH.read_bytes()}
            },
        )
        runner.advance(runner.initial_cursor())
        self.assertEqual(1, len(boundary.requests))
        self.assertEqual(
            {"n1Message": N1_PATH.read_bytes()},
            dict(boundary.requests[0].artifact_inputs or {}),
        )

    def test_runner_refuses_malformed_material(self) -> None:
        with self.assertRaises(Exception) as caught:
            ProcedureRunner(
                procedure=parse_procedure(self.PROCEDURE),
                scope=ActionScope(
                    run_id="run-obs-3",
                    skill_id="modify-pdu-session-mas",
                    catalog_generation=1,
                    business_capabilities=frozenset({READ_CAPABILITY}),
                    system_capabilities=frozenset(),
                    capability_effects={READ_CAPABILITY: ActionEffect.READ},
                ),
                boundary=_RecordingBoundary(),
                predicates=_AlwaysPassPredicates(),
                correlation_id="corr-obs-3",
                observation_materials={READ_CAPABILITY: {"n1Message": "not-bytes"}},
            )
        self.assertIn("PROCEDURE_INVALID", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
