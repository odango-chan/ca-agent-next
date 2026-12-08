"""SR-010 / issue #94: Host-side plugin-event → Resolver → Runner composition.

These are **module tests**: no lab, no real Owner, no real 5GC. They exercise the
product composition root against:

* the real :class:`ca_agent_next.skills.SkillResolver` over an activated,
  assured Catalog generation (real ``ValidatedAssurance`` fixture);
* the real ``ProcedureRunner`` / ``ActionScope`` / ``MutationGateway`` /
  ``InvocationJournal`` wiring through ``assemble_demo_path_from_run``;
* the real ``ActionBoundary`` over the one real ``PluginManager`` carrying a fake
  Provider tools driver (no Provider process is started);
* the real typed-Provider Owner evidence port (``ProviderOwnerEvidenceSource``
  over a fake typed response transport), so no scripted Demo evidence is used.

The Events have the exact ``nsmf.create-sm-context`` wrapper shape the merged
``ca-openamsm-plugin`` emits (``{operationId, request}`` plus source/channel
metadata); the Plugin manifest is the real declaration shape (artifact slots,
``description``) loaded through the Manager's own ``load_manifest``.
"""

from __future__ import annotations

import dataclasses
import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent
sys.path.insert(0, str(TESTS_DIR))
sys.path.insert(0, str(REPO_ROOT / "src"))

from ca_agent_next.runtime import (  # noqa: E402
    ActionBoundary,
    AgentHost,
    AgentHostCode,
    AgentHostError,
    AgentHostResultKind,
    AgentHostRunStatus,
    PendingDelivery,
    PluginEventContract,
    PluginManagerDeliveryTransport,
    ResponseArtifact,
    RunPlan,
    RunResponse,
)
from ca_agent_next.plugins import (  # noqa: E402
    PluginManager,
    PluginState,
    ToolsExtensionDriver,
)
from ca_agent_next.plugins.manager import ToolOutcome, ToolStatus  # noqa: E402
from ca_agent_next.skills import (  # noqa: E402
    SelectionDecision,
    SelectionDecisionKind,
    SkillCatalog,
    SkillImporter,
    WhenEvaluation,
    WhenState,
    validate_assurance,
)
from ca_agent_next.skills._assurance import InstalledPackage  # noqa: E402
from ca_agent_next.skills._compiler2_artifact import (  # noqa: E402
    ARTIFACT_API,
    LANGUAGE_TARGET,
    load_compiler2_layout,
)
from ca_agent_next.contracts import Event  # noqa: E402

from test_assurance import FIXTURE_SCHEMA  # noqa: E402
from test_demo_composition import (  # noqa: E402
    OWNER_CONTEXT,
    ScriptedPredicates,
)

# ---------------------------------------------------------------------------
# The real OpenAMSM plugin manifest shape (copied declarations, not the binary)
# ---------------------------------------------------------------------------

PLUGIN_ID = "urn:connectionagent:plugin:openamsm"
CREATE_EVENT = "nsmf.create-sm-context"
UPDATE_EVENT = "nsmf.update-sm-context"
CONTINUATION_EVENT = "nsmf.update-sm-context.continuation"

_SBI_RESPONSE_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": ["object", "null"],
    "additionalProperties": True,
}

_LITERAL_OBJECT_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": True,
}

_PLUGIN_MANIFEST = """\
apiVersion: connectionagent.io/plugin-package/v1alpha1
kind: Plugin
metadata:
  id: urn:connectionagent:plugin:openamsm
  version: 0.1.0
process:
  executable: bin/ca-openamsm-plugin
  args: [serve]
  protocol: connectionagent.io/plugin-ipc/v1alpha1
extensions:
  event.ingress:
    events:
      - type: nsmf.create-sm-context
        description: Normalized Nsmf PostSmContexts ingress.
        requestSchema: schemas/create.request.json
        artifacts:
          input:
            - slot: n1.request
              mediaType: application/vnd.3gpp.5gnas
              required: false
            - slot: n2.request
              mediaType: application/vnd.3gpp.ngap
              required: false
      - type: nsmf.update-sm-context
        description: Normalized Nsmf UpdateSmContext ingress.
        requestSchema: schemas/update.request.json
        artifacts:
          input:
            - slot: n1.request
              mediaType: application/vnd.3gpp.5gnas
              required: true
            - slot: n2.request
              mediaType: application/vnd.3gpp.ngap
              required: false
      - type: nsmf.update-sm-context.continuation
        description: Normalized UpdateSmContext continuation.
        requestSchema: schemas/continuation.request.json
        artifacts:
          input:
            - slot: n1.confirmation
              mediaType: application/vnd.3gpp.5gnas
              required: false
  event.delivery:
    responses:
      - eventType: nsmf.create-sm-context
        responseSchema: schemas/sbi-response.json
        artifacts:
          output:
            - slot: n1.response
              mediaType: application/vnd.3gpp.5gnas
              required: false
            - slot: n2.response
              mediaType: application/vnd.3gpp.ngap
              required: false
      - eventType: nsmf.update-sm-context
        responseSchema: schemas/sbi-response.json
        artifacts:
          output:
            - slot: n1.response
              mediaType: application/vnd.3gpp.5gnas
              required: false
"""


def _write_plugin_package(root: Path, *, required_output: bool = False) -> Path:
    package = root / "openamsm.plugin"
    (package / "bin").mkdir(parents=True)
    (package / "schemas").mkdir()
    (package / "bin" / "ca-openamsm-plugin").write_bytes(b"")
    (package / "schemas" / "create.request.json").write_text(
        json.dumps(_LITERAL_OBJECT_SCHEMA), encoding="utf-8"
    )
    (package / "schemas" / "update.request.json").write_text(
        json.dumps(_LITERAL_OBJECT_SCHEMA), encoding="utf-8"
    )
    (package / "schemas" / "continuation.request.json").write_text(
        json.dumps(_LITERAL_OBJECT_SCHEMA), encoding="utf-8"
    )
    (package / "schemas" / "sbi-response.json").write_text(
        json.dumps(_SBI_RESPONSE_SCHEMA), encoding="utf-8"
    )
    text = _PLUGIN_MANIFEST
    if required_output:
        text = text.replace(
            "            - slot: n1.response\n"
            "              mediaType: application/vnd.3gpp.5gnas\n"
            "              required: false\n",
            "            - slot: n1.response\n"
            "              mediaType: application/vnd.3gpp.5gnas\n"
            "              required: true\n",
            1,
        )
    (package / "plugin.yaml").write_text(text, encoding="utf-8")
    return package


def _load_contract(root: Path, *, required_output: bool = False):
    from ca_agent_next.plugins import load_manifest

    manifest = load_manifest(_write_plugin_package(root, required_output=required_output))
    return manifest, PluginEventContract.from_manifest(manifest)


# ---------------------------------------------------------------------------
# Real Assurance fixture: one assured "establish" Skill with its own schema
# ---------------------------------------------------------------------------

SKILL_ID = "create-sm-context-establish"
PREFIX = f"skills/{SKILL_ID}/compiled/"
PROCEDURE = PREFIX + "procedure.json"
INGRESS = PREFIX + "ingress-links.json"
DESCRIPTOR = PREFIX + "request-schema/descriptor.json"
G4_ROOT = PREFIX + "request-schema/g4/root.json"
G4_RESOURCE = PREFIX + "request-schema/g4/resources/1.json"

SKILL_MD = (
    b"---\nname: create-sm-context-establish\n"
    b"description: Establish the 5GSM SM context from an Nsmf Create.\n---\n"
    b"# Establish\n"
).decode("ascii")

#: The Skill-owned request schema: the normalized Nsmf Create wrapper.
CREATE_ROOT_DOCUMENT = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": False,
    "required": ["operationId", "request"],
    "properties": {
        "operationId": {"const": "PostSmContexts"},
        "request": {
            "type": "object",
            "additionalProperties": True,
            "required": ["supi", "pduSessionId", "dnn", "requestType"],
            "properties": {
                "supi": {"type": "string"},
                "pduSessionId": {"type": "integer"},
                "dnn": {"type": "string"},
                "requestType": {"const": "INITIAL_REQUEST"},
            },
        },
    },
}

G4_RESOURCE_DOCUMENT = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "properties": {"qfi": {"type": "integer"}},
}

#: precondition (binds Run inputs) -> observation (real ActionBoundary READ).
ESTABLISH_PROCEDURE = {
    "start": "establish",
    "inputs": {"psi": "context.psi"},
    "nodes": {
        "establish": {
            "precondition": {"predicates": ["urn:predicate:ue-eligible"]},
            "observation": {
                "capability": "urn:example:observe",
                "arguments": {"psi": 1, "dnn": "internet"},
            },
        },
    },
}

#: precondition passes, postcondition FAIL explicitly routes to the reserved
#: Invocation terminal FAILED (PR #217 classification).
FAILED_PROCEDURE = {
    "start": "act",
    "nodes": {
        "act": {
            "precondition": {"predicates": ["urn:predicate:ready"]},
            "postcondition": {
                "predicates": ["urn:predicate:committed"],
                "routes": {"FAIL": "FAILED"},
            },
        },
    },
}

#: A predicate UNKNOWN is never a pass and never a failure claim: fail closed.
UNKNOWN_PROCEDURE = {
    "start": "act",
    "nodes": {
        "act": {
            "precondition": {"predicates": ["urn:predicate:ue-eligible"]},
            "observation": {
                "capability": "urn:example:observe",
                "arguments": {"psi": 1},
            },
        },
    },
}

RUN_CONTEXT = {"psi": 6}

CREATE_PAYLOAD = {
    "operationId": "PostSmContexts",
    "request": {
        "supi": "imsi-001010000000001",
        "pduSessionId": 6,
        "dnn": "internet",
        "requestType": "INITIAL_REQUEST",
    },
}


class _CaseFixture:
    """Temp Skill package + validated /2 layout for the establish Skill."""

    def __init__(self, test: unittest.TestCase) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        test.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / SKILL_ID
        self.root.mkdir()
        (self.root / "SKILL.md").write_text(SKILL_MD, encoding="utf-8")
        self.manifest = self._manifest()
        self.files = self._files()

    def _manifest(self) -> dict:
        binding_run = {
            "capabilityId": "urn:example:run",
            "dependencyId": "mas",
            "stablePackageId": "urn:owner:example",
            "owner": "owner.example",
            "callableId": "EXAMPLE.RUN",
            "kind": "operation",
            "effect": "MUTATION",
            "inputSchemaRef": "urn:example:run-in",
            "outputSchemaRef": "urn:example:run-out",
        }
        binding_observe = {
            "capabilityId": "urn:example:observe",
            "dependencyId": "mas",
            "stablePackageId": "urn:owner:example",
            "owner": "owner.example",
            "callableId": "EXAMPLE.OBSERVE",
            "kind": "observation",
            "effect": "READ",
            "inputSchemaRef": "urn:example:run-in",
            "outputSchemaRef": "urn:example:run-out",
        }
        return {
            "apiVersion": ARTIFACT_API,
            "languageTarget": LANGUAGE_TARGET,
            "validationScope": {
                "status": "STATIC_LANGUAGE_VALIDATION",
                "validatedPasses": ["static-check"],
                "notValidated": ["runtime-execution"],
            },
            "generator": {"name": "ca-skill-compiler", "version": "3.0.0"},
            "dependencyClosure": [
                {
                    "dependencyId": "mas",
                    "stablePackageId": "urn:owner:example",
                    "version": "1.6.0",
                    "publisher": {"id": "owner.example", "kind": "owner"},
                    "callableExports": [
                        {
                            "kind": "operation",
                            "id": "EXAMPLE.RUN",
                            "owner": "owner.example",
                        },
                        {
                            "kind": "observation",
                            "id": "EXAMPLE.OBSERVE",
                            "owner": "owner.example",
                        },
                    ],
                    "schemaExports": [
                        {"id": "urn:example:run-in", "dialect": "g4"},
                        {"id": "urn:example:run-out", "dialect": "g4"},
                    ],
                }
            ],
            "skills": [
                {
                    "name": SKILL_ID,
                    "sourceFiles": [f"skills/{SKILL_ID}/SKILL.md"],
                    "compiledFiles": [
                        PROCEDURE,
                        INGRESS,
                        DESCRIPTOR,
                        G4_ROOT,
                        G4_RESOURCE,
                    ],
                    "capabilityBindings": [binding_run, binding_observe],
                    "requestSchema": {
                        "sourceRef": "schemas/request.schema.yaml",
                        "rootDialect": "g4",
                        "rootLocation": {"artifactPath": G4_ROOT},
                        "resources": [
                            {"dialect": "g4", "artifactPath": G4_RESOURCE}
                        ],
                    },
                }
            ],
            "outputFiles": [
                {"path": path, "role": role}
                for path, role in (
                    (PROCEDURE, "procedure"),
                    (INGRESS, "ingress-links"),
                    (DESCRIPTOR, "request-schema-descriptor"),
                    (G4_ROOT, "request-schema-g4-root"),
                    (G4_RESOURCE, "request-schema-g4-resource"),
                )
            ],
        }

    def _files(self) -> dict[str, bytes]:
        return {
            PROCEDURE: json.dumps(ESTABLISH_PROCEDURE).encode("utf-8"),
            INGRESS: b'{"operations":[]}',
            DESCRIPTOR: b'{"dialect":"g4"}',
            G4_ROOT: json.dumps(CREATE_ROOT_DOCUMENT).encode("utf-8"),
            G4_RESOURCE: json.dumps(G4_RESOURCE_DOCUMENT).encode("utf-8"),
        }

    def candidate(self):
        return SkillImporter.import_package(self.root)

    def layout(self):
        return load_compiler2_layout(
            json.dumps(self.manifest).encode("utf-8"),
            self.files,
            official_manifest_schema=FIXTURE_SCHEMA,
        )

    def installed(self) -> dict[str, InstalledPackage]:
        return {
            "mas": InstalledPackage(
                dependency_id="mas",
                stable_package_id="urn:owner:example",
                version="1.6.0",
                publisher_id="owner.example",
                publisher_kind="owner",
                callable_exports=frozenset({"EXAMPLE.RUN", "EXAMPLE.OBSERVE"}),
                schema_exports=frozenset(
                    {"urn:example:run-in", "urn:example:run-out"}
                ),
                evidence_exports=frozenset(),
            )
        }

    def validate(self):
        return validate_assurance(
            self.candidate(),
            self.layout(),
            manifest_bytes=json.dumps(self.manifest).encode("utf-8"),
            installed_packages=self.installed(),
        )


# ---------------------------------------------------------------------------
# Test doubles for the external ports only (model, when, provider process)
# ---------------------------------------------------------------------------


class _WhenAbsent:
    def evaluate(self, candidate, event) -> WhenEvaluation:  # noqa: ANN001
        del candidate, event
        return WhenEvaluation(state=WhenState.ABSENT)


class _SelectFirst:
    def __init__(self) -> None:
        self.requests: list[object] = []

    def select(self, request) -> SelectionDecision:  # noqa: ANN001
        self.requests.append(request)
        return SelectionDecision(
            kind=SelectionDecisionKind.SKILL,
            skill_id=request.candidates[0].skill_id,
        )


class _StaticProcedures:
    def __init__(self, document: object, by_skill: dict[str, object] | None = None):
        self._document = document
        self._by_skill = dict(by_skill or {})

    def procedure_document(self, skill_id: str) -> object:
        return self._by_skill.get(skill_id, self._document)


class _RecordingProviderDriver(ToolsExtensionDriver):
    """A fake Provider tools driver managed by the one real PluginManager."""

    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self._state = PluginState.READY.value

    @property
    def plugin_id(self) -> str:
        return "fake.provider"

    @property
    def protocol(self) -> str:
        return "fake-provider/v2"

    @property
    def extensions(self) -> frozenset[str]:
        return frozenset({"tools"})

    @property
    def state(self) -> str:
        return self._state

    @property
    def pending_count(self) -> int:
        return 0

    def start(self) -> None:
        self._state = PluginState.READY.value

    def invoke_tool_async(
        self,
        callable_id,
        arguments,
        *,
        invocation_id,
        timeout,
        host_invocation=None,
    ):
        del timeout
        self.calls.append(
            {
                "callableId": callable_id,
                "arguments": dict(arguments),
                "invocationId": invocation_id,
                "hostInvocation": host_invocation,
            }
        )
        outcome = ToolOutcome(
            invocation_id=invocation_id,
            callable_id=callable_id,
            status=ToolStatus.RESULT,
            result={"ok": True, "callable": callable_id},
        )
        return _ImmediateHandle(outcome)

    def dispatch_delivery(self, **kwargs):  # noqa: ANN003
        raise AssertionError("the fake Provider driver is tools-only")

    def cancel_operation(self, invocation_id, *, reason, timeout):  # noqa: ANN001
        raise AssertionError("not used")

    def close(self) -> None:
        self._state = PluginState.STOPPED.value


class _ImmediateHandle:
    def __init__(self, outcome: ToolOutcome) -> None:
        self._outcome = outcome
        self.invocation_id = outcome.invocation_id
        self.callable_id = outcome.callable_id

    def done(self) -> bool:
        return True

    def wait(self, timeout=None) -> ToolOutcome:  # noqa: ANN001
        del timeout
        return self._outcome


class _FakeTypedProviderResponses:
    """A typed Provider mutation response transport (no Provider process)."""

    def __init__(self) -> None:
        self.requests: list[str] = []

    def fetch_response(self, original_invocation_id: str) -> object:
        self.requests.append(original_invocation_id)
        return None


class _RecordingTransport:
    def __init__(self) -> None:
        self.pending: list[PendingDelivery] = []

    def dispatch(self, pending: PendingDelivery) -> object:
        self.pending.append(pending)
        return _TransportOutcome(status="delivered", status_code=pending.status_code)


class _TransportOutcome:
    def __init__(self, *, status: str, status_code: int | None) -> None:
        self.status = status
        self.status_code = status_code


class _Policy:
    """Test deployment policy: real ports, no business fabrication."""

    def __init__(self, *, response: RunResponse | None = None):
        self.predicates = ScriptedPredicates()
        self.evidence = _FakeTypedProviderResponses()
        self._response = response

    def provider_evidence(self):
        from ca_agent_next.runtime import ProviderOwnerEvidenceSource

        return ProviderOwnerEvidenceSource(self.evidence)

    def plan(self, **_kwargs: object) -> RunPlan:
        return RunPlan(
            owner_context=OWNER_CONTEXT,
            predicates=self.predicates,
            owner_evidence=self.provider_evidence(),
            run_context=RUN_CONTEXT,
        )

    def response_for(self, *, execution) -> RunResponse | None:  # noqa: ANN001
        del execution
        return self._response


# ---------------------------------------------------------------------------
# Host composition helper
# ---------------------------------------------------------------------------


class _Composed:
    def __init__(self, *, host, driver, manager, policy, procedures) -> None:
        self.host = host
        self.driver = driver
        self.manager = manager
        self.policy = policy
        self.procedures = procedures


class _HostTests(unittest.TestCase):
    maxDiff = None

    def setUp(self) -> None:
        self.assurance_fixture = _CaseFixture(self)
        self.assurance = self.assurance_fixture.validate()
        self._tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.manifest, self.contract = _load_contract(self._tmp / "contract")

    def _compose(
        self,
        *,
        procedure: object | None = None,
        contract: PluginEventContract | None = None,
        policy: _Policy | None = None,
        continuation_event_types: tuple[str, ...] = (),
    ) -> _Composed:
        document = procedure if procedure is not None else ESTABLISH_PROCEDURE
        catalog = SkillCatalog()
        catalog.activate_assured((self.assurance,))
        driver = _RecordingProviderDriver()
        manager = PluginManager(host=object())
        manager.register_driver(driver)
        self.addCleanup(manager.shutdown_all)
        boundary = ActionBoundary(
            manager,
            plugin_id=driver.plugin_id,
            capability_bindings={"urn:example:observe": "EXAMPLE.OBSERVE"},
        )
        policy = policy or _Policy(
            response=RunResponse(
                status_code=201,
                body={"statusCode": 201, "runId": "bound"},
                headers={"Location": "/sm-contexts/1"},
            )
        )
        procedures = _StaticProcedures(document)
        host = AgentHost(
            catalog=catalog,
            contract=contract if contract is not None else self.contract,
            procedures=procedures,
            selection_model=_SelectFirst(),
            when_evaluator=_WhenAbsent(),
            policy=policy,
            boundary=boundary,
            continuation_event_types=continuation_event_types,
        )
        return _Composed(
            host=host,
            driver=driver,
            manager=manager,
            policy=policy,
            procedures=procedures,
        )

    def _event(
        self,
        *,
        event_id: str = "evt-create-1",
        event_type: str = CREATE_EVENT,
        payload: object | None = None,
        external_request_id: str | None = "req-1",
        response_channel_id: str | None = "ch-1",
        artifact_refs: tuple[str, ...] = (),
    ) -> Event:
        return Event(
            event_id=event_id,
            ingress_id=PLUGIN_ID,
            event_type=event_type,
            payload=CREATE_PAYLOAD if payload is None else payload,  # type: ignore[arg-type]
            source={"protocol": "nsmf-pdusession", "peerId": "mock-amf"},
            external_request_id=external_request_id,
            response_channel_id=response_channel_id,
            artifact_refs=artifact_refs,
        )


# ---------------------------------------------------------------------------
# A. Manifest contract + a valid Create starts the establish Run
# ---------------------------------------------------------------------------


class PluginContractTests(_HostTests):
    def test_manifest_declares_artifact_slots_and_description(self) -> None:
        create = self.manifest.event_bindings[CREATE_EVENT]
        self.assertEqual("Normalized Nsmf PostSmContexts ingress.", create.description)
        self.assertEqual(
            [("n1.request", False), ("n2.request", False)],
            [(slot.slot, slot.required) for slot in create.input_artifacts],
        )
        self.assertEqual(
            "application/vnd.3gpp.5gnas",
            create.input_artifacts[0].media_type,
        )
        update = self.manifest.event_bindings[UPDATE_EVENT]
        self.assertTrue(update.input_artifacts[0].required)
        response = self.manifest.response_bindings[CREATE_EVENT]
        self.assertEqual(
            ["n1.response", "n2.response"],
            [slot.slot for slot in response.output_artifacts],
        )
        self.assertFalse(response.output_artifacts[0].required)

    def test_contract_requires_the_validated_manifest_type(self) -> None:
        with self.assertRaises(ValueError):
            PluginEventContract.from_manifest(object())

    def test_event_bindings_have_default_artifact_slots(self) -> None:
        """An artifact-free manifest keeps the old shape (empty slot tuples)."""
        from ca_agent_next.plugins import EventBinding

        binding = EventBinding(
            event_type="x", request_schema_path="a.json", request_schema={}
        )
        self.assertEqual((), binding.input_artifacts)
        self.assertIsNone(binding.description)

    def test_artifact_direction_is_closed(self) -> None:
        """An ingress Event cannot declare ``output`` (and vice versa)."""
        from ca_agent_next.plugins import load_manifest

        package = _write_plugin_package(self._tmp / "wrong-direction")
        manifest = (package / "plugin.yaml").read_text(encoding="utf-8")
        broken = manifest.replace(
            "        artifacts:\n          input:\n"
            "            - slot: n1.request\n"
            "              mediaType: application/vnd.3gpp.5gnas\n"
            "              required: false\n",
            "        artifacts:\n          output:\n"
            "            - slot: n1.response\n"
            "              mediaType: application/vnd.3gpp.5gnas\n"
            "              required: false\n",
            1,
        )
        (package / "plugin.yaml").write_text(broken, encoding="utf-8")
        from ca_agent_next.plugins import PluginError, PluginErrorCode

        with self.assertRaises(PluginError) as caught:
            load_manifest(package)
        self.assertEqual(
            PluginErrorCode.MANIFEST_UNKNOWN_FIELD, caught.exception.code
        )

    def test_staging_requires_existing_host_owned_directories(self) -> None:
        from ca_agent_next.plugins import PluginArtifactStaging, load_manifest

        staging = PluginArtifactStaging(
            inbound_directory=self._tmp / "missing-inbound",
            outbound_directory=self._tmp / "missing-outbound",
        )
        with self.assertRaises(Exception):
            staging.validate()
        inbound = self._tmp / "inbound"
        outbound = self._tmp / "outbound"
        inbound.mkdir()
        outbound.mkdir()
        valid = PluginArtifactStaging(
            inbound_directory=inbound, outbound_directory=outbound
        )
        self.assertEqual(
            {
                "inboundDirectory": str(inbound),
                "outboundDirectory": str(outbound),
            },
            valid.payload(),
        )
        manager = PluginManager(host=object(), artifact_staging=valid)
        self.assertIsNotNone(manager)


class PluginStagingStartTests(_HostTests):
    def test_unusable_staging_fails_before_starting_the_peer(self) -> None:
        from ca_agent_next.plugins import (
            PluginArtifactStaging,
            PluginError,
            PluginErrorCode,
        )

        package = _write_plugin_package(self._tmp / "staging-package")
        manager = PluginManager(
            host=object(),
            artifact_staging=PluginArtifactStaging(
                inbound_directory=self._tmp / "absent-in",
                outbound_directory=self._tmp / "absent-out",
            ),
        )
        with self.assertRaises(PluginError) as caught:
            manager.start(package)
        self.assertEqual(
            PluginErrorCode.INVALID_ARGUMENT, caught.exception.code
        )
        self.assertIsNone(manager.process(PLUGIN_ID))
        self.assertEqual((), manager.plugin_ids())


class ValidCreateRunTests(_HostTests):
    def test_create_selects_the_establish_skill_and_runs_with_expected_inputs(
        self,
    ) -> None:
        composed = self._compose()
        result = composed.host.handle_event(self._event())

        self.assertEqual("evt-create-1", result.run.event_id)
        executions = composed.host.executions
        self.assertEqual(1, len(executions))
        execution = executions[0]
        self.assertEqual(AgentHostRunStatus.SUCCEEDED, execution.status)
        self.assertEqual(SKILL_ID, execution.run.skill_id)
        # The original external request identity is the protocol correlation.
        self.assertEqual("req-1", execution.run.correlation_id)
        self.assertEqual(AgentHostResultKind.SUCCEEDED, result.proposal.kind)
        # The real Runner bound the declared procedure.inputs from Run Context
        # and the real predicate evaluator saw them.
        self.assertEqual({"psi": 6}, composed.policy.predicates.calls[0]["inputs"])
        # The real ActionBoundary dispatched the observation through the one
        # PluginManager to the fake Provider driver with the compiled arguments.
        self.assertEqual(1, len(composed.driver.calls))
        call = composed.driver.calls[0]
        self.assertEqual("EXAMPLE.OBSERVE", call["callableId"])
        self.assertEqual({"psi": 1, "dnn": "internet"}, call["arguments"])
        # A successful terminal produced exactly one Host-owned obligation.
        deliveries = composed.host.pending_deliveries()
        self.assertEqual(1, len(deliveries))
        pending = deliveries[0]
        self.assertEqual(CREATE_EVENT, pending.event_type)
        self.assertEqual("ch-1", pending.response_channel_id)
        self.assertEqual(201, pending.status_code)
        self.assertEqual({"statusCode": 201, "runId": "bound"}, pending.body)
        self.assertEqual({"Location": "/sm-contexts/1"}, dict(pending.headers))
        self.assertEqual(execution.run.run_id, pending.run_id)
        self.assertTrue(pending.response_obligation_id)

    def test_duplicate_event_id_is_deduped_by_the_resolver(self) -> None:
        composed = self._compose()
        first = composed.host.handle_event(self._event())
        second = composed.host.handle_event(self._event())

        self.assertEqual(first.run.run_id, second.run.run_id)
        self.assertEqual(1, len(composed.host.executions))
        # Exactly one Provider dispatch and one delivery obligation.
        self.assertEqual(1, len(composed.driver.calls))
        self.assertEqual(1, len(composed.host.pending_deliveries()))

    def test_delivery_phase_drains_the_recorded_obligation(self) -> None:
        composed = self._compose()
        composed.host.handle_event(self._event())
        transport = _RecordingTransport()
        results = composed.host.deliver_pending(transport)

        self.assertEqual(1, len(results))
        self.assertTrue(results[0].delivered)
        self.assertEqual(201, results[0].status_code)
        self.assertEqual(1, len(transport.pending))
        self.assertEqual((), composed.host.pending_deliveries())

    def test_missing_external_request_id_falls_back_to_the_event_id(self) -> None:
        composed = self._compose()
        event = self._event(event_id="evt-no-request", external_request_id=None)
        composed.host.handle_event(event)
        execution = composed.host.last_execution
        assert execution is not None
        self.assertEqual("evt-no-request", execution.run.correlation_id)

    def test_plugin_manager_accepts_the_agent_host_by_constructor_injection(
        self,
    ) -> None:
        composed = self._compose()
        manager = PluginManager(composed.host)
        self.assertIs(manager._host, composed.host)  # noqa: SLF001 - wiring proof
        self.assertEqual(PLUGIN_ID, composed.host.plugin_id)


# ---------------------------------------------------------------------------
# B/C/D/F. Fail-closed ingress paths
# ---------------------------------------------------------------------------


class FailClosedIngressTests(_HostTests):
    def test_unknown_event_type_fails_closed(self) -> None:
        composed = self._compose()
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(
                self._event(event_type="nsmf.delete-sm-context")
            )
        self.assertEqual(
            AgentHostCode.EVENT_TYPE_UNDECLARED, caught.exception.diagnostic_code
        )
        self.assertEqual((), composed.host.executions)
        self.assertEqual([], composed.driver.calls)

    def test_undeclared_plugin_ingress_id_fails_closed(self) -> None:
        composed = self._compose()
        event = dataclasses.replace(self._event(), ingress_id="urn:other")
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(event)
        self.assertEqual(
            AgentHostCode.EVENT_PLUGIN_MISMATCH, caught.exception.diagnostic_code
        )

    def test_duplicate_event_id_with_different_content_is_a_conflict(self) -> None:
        composed = self._compose()
        composed.host.handle_event(self._event())
        conflicting = dataclasses.replace(
            self._event(),
            payload={
                "operationId": "PostSmContexts",
                "request": {
                    "supi": "imsi-001010000000002",
                    "pduSessionId": 7,
                    "dnn": "internet",
                    "requestType": "INITIAL_REQUEST",
                },
            },
        )
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(conflicting)
        self.assertEqual(
            AgentHostCode.RESOLVER_REJECTED, caught.exception.diagnostic_code
        )
        self.assertEqual(
            "RESOLVER_EVENT_IDENTITY_CONFLICT", caught.exception.resolver_code
        )
        self.assertEqual(1, len(composed.host.executions))

    def test_resolver_rejection_fails_closed_with_the_resolver_code(self) -> None:
        composed = self._compose()
        rejected = dataclasses.replace(
            self._event(),
            payload={
                "operationId": "PostSmContexts",
                "request": {"supi": 123, "pduSessionId": "not-int"},
            },
        )
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(rejected)
        error = caught.exception
        self.assertEqual(AgentHostCode.RESOLVER_REJECTED, error.diagnostic_code)
        self.assertEqual("RESOLVER_NO_SEMANTIC_CANDIDATE", error.resolver_code)
        self.assertEqual((), composed.host.executions)
        self.assertEqual([], composed.driver.calls)

    def test_required_input_artifact_slot_fails_closed(self) -> None:
        composed = self._compose()
        update_event = self._event(
            event_id="evt-update-1", event_type=UPDATE_EVENT
        )
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(update_event)
        self.assertEqual(
            AgentHostCode.INPUT_ARTIFACT_MISSING, caught.exception.diagnostic_code
        )
        self.assertEqual((), composed.host.executions)
        self.assertEqual([], composed.driver.calls)

    def test_ingress_artifact_refs_are_refused_until_imported(self) -> None:
        composed = self._compose()
        event = dataclasses.replace(self._event(), artifact_refs=("art_1",))
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(event)
        self.assertEqual(
            AgentHostCode.INPUT_ARTIFACT_UNSUPPORTED,
            caught.exception.diagnostic_code,
        )

    def test_continuation_event_type_fails_closed_without_a_new_run(self) -> None:
        composed = self._compose(
            continuation_event_types=(CONTINUATION_EVENT,)
        )
        event = self._event(
            event_id="evt-cont-1",
            event_type=CONTINUATION_EVENT,
            payload={"n1": {"messageType": "0xD4"}},
        )
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(event)
        self.assertEqual(
            AgentHostCode.CONTINUATION_UNSUPPORTED,
            caught.exception.diagnostic_code,
        )
        self.assertEqual((), composed.host.executions)

    def test_delivery_response_requires_a_response_channel(self) -> None:
        composed = self._compose()
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(
                self._event(response_channel_id=None)
            )
        self.assertEqual(
            AgentHostCode.RESPONSE_CHANNEL_MISSING,
            caught.exception.diagnostic_code,
        )

    def test_scripted_owner_evidence_is_refused_in_the_product_path(self) -> None:
        class _ScriptedPolicy(_Policy):
            def plan(self, **_kwargs: object) -> RunPlan:
                from ca_agent_next.runtime import DemoOwnerEvidenceSource

                return RunPlan(
                    owner_context=OWNER_CONTEXT,
                    predicates=self.predicates,
                    owner_evidence=DemoOwnerEvidenceSource(),
                    run_context=RUN_CONTEXT,
                )

        composed = self._compose(policy=_ScriptedPolicy())
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(self._event())
        self.assertEqual(
            AgentHostCode.OWNER_EVIDENCE_SCRIPTED,
            caught.exception.diagnostic_code,
        )
        self.assertEqual((), composed.host.executions)
        self.assertEqual([], composed.driver.calls)


# ---------------------------------------------------------------------------
# E. Terminal mapping: success only for a genuine success terminal
# ---------------------------------------------------------------------------


class TerminalMappingTests(_HostTests):
    def test_failed_reserved_terminal_is_a_failure_result_not_success(self) -> None:
        policy = _Policy(response=None)
        policy.predicates = ScriptedPredicates(
            results={"precondition": "PASS", "postcondition": "FAIL"}
        )
        composed = self._compose(procedure=FAILED_PROCEDURE, policy=policy)
        result = composed.host.handle_event(self._event())

        execution = composed.host.last_execution
        self.assertIsNotNone(execution)
        assert execution is not None
        self.assertEqual(AgentHostRunStatus.FAILED, execution.status)
        self.assertEqual("RUNNER_TERMINAL_FAILED", execution.code)
        self.assertEqual(AgentHostResultKind.FAILED, result.proposal.kind)
        self.assertFalse(result.proposal.payload["status"] == "succeeded")
        # No SBI response is fabricated for a failure terminal.
        self.assertEqual((), composed.host.pending_deliveries())

    def test_success_kind_is_never_used_for_a_failed_terminal(self) -> None:
        policy = _Policy(response=None)
        policy.predicates = ScriptedPredicates(
            results={"precondition": "PASS", "postcondition": "FAIL"}
        )
        composed = self._compose(procedure=FAILED_PROCEDURE, policy=policy)
        result = composed.host.handle_event(self._event())
        self.assertNotEqual(AgentHostResultKind.SUCCEEDED, result.proposal.kind)

    def test_unknown_outcome_fails_closed_instead_of_claiming_a_terminal(self) -> None:
        policy = _Policy(response=None)
        policy.predicates = ScriptedPredicates(
            results={"precondition": "UNKNOWN"}
        )
        composed = self._compose(procedure=UNKNOWN_PROCEDURE, policy=policy)
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(self._event())
        self.assertEqual(
            AgentHostCode.RUN_OUTCOME_UNKNOWN, caught.exception.diagnostic_code
        )
        self.assertEqual((), composed.host.executions)
        self.assertEqual((), composed.host.pending_deliveries())

    def test_declared_delivery_without_a_projected_response_fails_closed(self) -> None:
        composed = self._compose(policy=_Policy(response=None))
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(self._event())
        self.assertEqual(
            AgentHostCode.RESPONSE_UNAVAILABLE, caught.exception.diagnostic_code
        )
        # The Run was executed exactly once and is not re-runnable by a retry.
        self.assertEqual(1, len(composed.host.executions))
        self.assertEqual(1, len(composed.driver.calls))


# ---------------------------------------------------------------------------
# Response artifacts declared by the delivery contract
# ---------------------------------------------------------------------------


class ResponseArtifactTests(_HostTests):
    def test_required_response_artifact_slot_fails_closed(self) -> None:
        _manifest, contract = _load_contract(
            self._tmp / "required-output", required_output=True
        )
        composed = self._compose(contract=contract)
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(self._event())
        self.assertEqual(
            AgentHostCode.RESPONSE_ARTIFACT_MISSING,
            caught.exception.diagnostic_code,
        )
        self.assertEqual((), composed.host.pending_deliveries())

    def test_response_body_must_match_the_delivery_schema(self) -> None:
        bad_schema = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "type": "object",
            "required": ["statusCode"],
            "additionalProperties": False,
            "properties": {"statusCode": {"const": 201}},
        }
        manifest, contract = _load_contract(self._tmp / "bad-body")
        response_binding = dataclasses.replace(
            contract.responses[CREATE_EVENT], response_schema=bad_schema
        )
        responses = dict(contract.responses)
        responses[CREATE_EVENT] = response_binding
        contract = PluginEventContract(
            plugin_id=contract.plugin_id,
            events=contract.events,
            responses=responses,
        )
        composed = self._compose(contract=contract)
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(self._event())
        self.assertEqual(
            AgentHostCode.RESPONSE_BODY_INVALID,
            caught.exception.diagnostic_code,
        )

    def test_manager_delivery_transport_refuses_unstaged_artifact_bytes(self) -> None:
        manifest, _contract = _load_contract(self._tmp / "transport")
        manager = PluginManager(host=object())
        self.addCleanup(manager.shutdown_all)
        transport = PluginManagerDeliveryTransport(manager, manifest.plugin_id)
        pending = PendingDelivery(
            response_obligation_id="obligation-1",
            response_channel_id="ch-1",
            event_type=CREATE_EVENT,
            run_id="run-1",
            status_code=200,
            body={},
            artifacts=(
                ResponseArtifact(
                    slot="n1.response",
                    media_type="application/vnd.3gpp.5gnas",
                    data=b"\x01",
                ),
            ),
        )
        with self.assertRaises(AgentHostError) as caught:
            transport.dispatch(pending)
        self.assertEqual(
            AgentHostCode.RESPONSE_ARTIFACT_NOT_TRANSPORTABLE,
            caught.exception.diagnostic_code,
        )


if __name__ == "__main__":
    unittest.main()
