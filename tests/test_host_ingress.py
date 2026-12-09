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
import hashlib
import json
import os
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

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
    ObservationMaterialBinding,
    PendingDelivery,
    PluginDeliveryTransport,
    PluginEventContract,
    PluginManagerDeliveryTransport,
    ResponseArtifact,
    RunPlan,
    RunResponse,
    RuntimeBinding,
    RuntimeBindingsPackage,
)
from ca_agent_next.runtime import host_ingress as host_ingress_module  # noqa: E402
from ca_agent_next.plugins import (  # noqa: E402
    PluginArtifactCode,
    PluginArtifactStaging,
    PluginManager,
    PluginProcess,
    PluginState,
    PluginTimeouts,
    ToolsExtensionDriver,
    load_manifest,
)
from ca_agent_next.plugins.ipc import Frame  # noqa: E402
from ca_agent_next.plugins.manager import (  # noqa: E402
    DeliveryArtifact,
    DeliveryOutcome,
    ToolOutcome,
    ToolStatus,
)
from ca_agent_next.artifacts import (  # noqa: E402
    ArtifactDirection,
    ArtifactInput,
    ArtifactLimits,
    ArtifactStore,
)
from ca_agent_next.plugins.manifest import IPC_API_VERSION  # noqa: E402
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
from ca_agent_next.contracts import Event, HostError  # noqa: E402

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
            - slot: n2.confirmation
              mediaType: application/vnd.3gpp.ngap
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
      - eventType: nsmf.update-sm-context.continuation
        responseSchema: schemas/sbi-response.json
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

#: The Skill-owned request schema *after* a declared Event → Skill context
#: projection: it expects the business context, never the plugin SBI wrapper.
PROJECTED_ROOT_DOCUMENT = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": False,
    "required": ["supi", "pduSessionId", "dnn"],
    "properties": {
        "supi": {"type": "string"},
        "pduSessionId": {"type": "integer"},
        "dnn": {"type": "string"},
        "requestType": {"const": "INITIAL_REQUEST"},
    },
}

#: The same declarative projection the Host consumes: JSON-Pointer sources into
#: the plugin Event payload plus optional literal constants. No business keyword
#: appears in the Host code — this is data.
CREATE_CONTEXT_PROJECTION = {
    "fields": {
        "supi": "/request/supi",
        "pduSessionId": "/request/pduSessionId",
        "dnn": "/request/dnn",
    },
    "constants": {"requestType": "INITIAL_REQUEST"},
}


def _write_projected_plugin_package(
    root: Path,
    projection: dict | None = None,
    *,
    required_output: bool = False,
) -> Path:
    """Write the plugin package with a manifest-declared ``contextProjection``."""
    package = _write_plugin_package(root, required_output=required_output)
    manifest = (package / "plugin.yaml").read_text(encoding="utf-8")
    rendered = json.dumps(
        CREATE_CONTEXT_PROJECTION if projection is None else projection
    )
    # Inject as YAML flow mapping under the first (create) Event declaration.
    needle = "        requestSchema: schemas/create.request.json\n"
    replacement = needle + f"        contextProjection: {rendered}\n"
    if needle not in manifest:  # pragma: no cover - guards the fixture itself
        raise AssertionError("plugin manifest fixture changed shape")
    (package / "plugin.yaml").write_text(
        manifest.replace(needle, replacement, 1), encoding="utf-8"
    )
    return package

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

#: A Procedure whose only action is a MUTATION; used by the wait/continuation
#: tests (parked Owner outcome -> WAITING -> same-Run continuation).
MUTATION_PROCEDURE = {
    "start": "mutate",
    "nodes": {
        "mutate": {
            "operation": {"capability": "urn:example:run", "arguments": {"psi": 6}},
        }
    },
}

#: A Procedure whose only action is a READ; used by the Host observation-material
#: tests (the private material must reach the READ dispatch).
MATERIAL_OBSERVATION_PROCEDURE = {
    "start": "decode",
    "nodes": {
        "decode": {
            "observation": {
                "capability": "urn:example:observe",
                "arguments": {},
            }
        }
    },
}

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

    def __init__(
        self,
        test: unittest.TestCase,
        *,
        request_document: dict | None = None,
    ) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        test.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / SKILL_ID
        self.root.mkdir()
        (self.root / "SKILL.md").write_text(SKILL_MD, encoding="utf-8")
        self.request_document = request_document or CREATE_ROOT_DOCUMENT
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
            G4_ROOT: json.dumps(self.request_document).encode("utf-8"),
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

    supports_artifact_inputs = True
    supports_typed_host_invocation = True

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
        artifact_inputs=None,
    ):
        del timeout
        self.calls.append(
            {
                "callableId": callable_id,
                "arguments": dict(arguments),
                "invocationId": invocation_id,
                "hostInvocation": host_invocation,
                "artifactInputs": artifact_inputs,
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


class _CaptureHost:
    """Records the Event the Manager hands to ``Host.handle_event``."""

    def __init__(self) -> None:
        self.calls: list[Event] = []
        self.error: Exception | None = None

    def handle_event(self, event: Event):
        from ca_agent_next.contracts import HostResult, ModelProposal, Run

        self.calls.append(event)
        if self.error is not None:
            raise self.error
        return HostResult(
            run=Run(run_id="run-captured", event_id=event.event_id),
            proposal=ModelProposal(kind="test.captured", payload={"ok": True}),
        )


class _StoreInspectingHost(_CaptureHost):
    """Reads every Host ref through the Store *during* the hand-off.

    The Manager seals the ingress invocation as soon as ``handle_event``
    returns, so the synchronous hand-off is the only point at which the staged
    bytes are readable; this host records both the bytes and the Event.
    """

    def __init__(self, store: ArtifactStore) -> None:
        super().__init__()
        self.store = store
        self.observed: list[dict[str, bytes]] = []

    def handle_event(self, event: Event):
        observed: dict[str, bytes] = {}
        for ref in event.artifact_refs:
            binding = self.store.binding(ref)
            assert binding is not None
            observed[binding.slot] = self.store.read_input(
                ref, invocation_id=binding.invocation_id, slot=binding.slot
            )
        self.observed.append(observed)
        return super().handle_event(event)


class _DelegatingCaptureHost:
    """Records the Manager→Host hand-off while delegating to the real AgentHost.

    ``observed_bindings`` is sampled *inside* the hand-off because the Manager
    seals the ingress Invocation immediately after ``handle_event`` returns.
    """

    def __init__(self, host: object, store: ArtifactStore) -> None:
        self.host = host
        self.store = store
        self.calls: list[Event] = []
        self.results: list[object] = []
        self.errors: list[BaseException] = []
        self.observed_bindings: list[
            tuple[str, tuple[tuple[str, str, str], ...]]
        ] = []

    def handle_event(self, event: Event):
        self.calls.append(event)
        bindings: list[tuple[str, str, str]] = []
        for ref in event.artifact_refs:
            binding = self.store.binding(ref)
            if binding is None:
                bindings.append(("", "", ""))
            else:
                bindings.append(
                    (binding.slot, binding.media_type, binding.direction.value)
                )
        self.observed_bindings.append((event.event_type, tuple(bindings)))
        try:
            result = self.host.handle_event(event)  # type: ignore[attr-defined]
        except BaseException as exc:  # noqa: BLE001 - re-raised for the Manager
            self.errors.append(exc)
            raise
        self.results.append(result)
        return result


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
        self.planned_artifacts: list[tuple[str, tuple[str, ...]]] = []
        self.planned_payloads: list[dict] = []
        self.planned_resolutions: list[dict] = []

    def provider_evidence(self):
        from ca_agent_next.runtime import ProviderOwnerEvidenceSource

        return ProviderOwnerEvidenceSource(self.evidence)

    def plan(self, **kwargs: object) -> RunPlan:
        event = kwargs["event"]
        self.planned_artifacts.append(
            (event.event_type, tuple(event.artifact_refs))
        )
        envelope = kwargs["envelope"]
        resolution = kwargs["resolution"]
        self.planned_payloads.append(dict(envelope.payload))
        self.planned_resolutions.append(
            {
                "status": getattr(resolution, "status", None),
                "code": getattr(resolution, "code", None),
                "skillId": getattr(getattr(resolution, "run", None), "skill_id", None),
            }
        )
        return RunPlan(
            owner_context=OWNER_CONTEXT,
            predicates=self.predicates,
            owner_evidence=self.provider_evidence(),
            run_context=RUN_CONTEXT,
        )

    def response_for(self, *, execution) -> RunResponse | None:  # noqa: ANN001
        del execution
        return self._response


class _FailingContinuationPolicy(_Policy):
    """Deployment policy that refuses the continuation Event's plan."""

    def plan(self, **kwargs: object) -> RunPlan:
        event = kwargs["event"]
        if event.event_type == CONTINUATION_EVENT:
            raise RuntimeError("continuation planning is unavailable")
        return super().plan(**kwargs)


class _ParkedTypedProviderResponses:
    """Typed Provider response transport that can return a parked Owner receipt.

    The receipt names the exact journaled invocation and identity fields, so the
    real ``ProviderOwnerEvidenceSource``/``OwnerOutcomeCoordinator`` classify it.
    ``phase``/``state`` are flipped by a test to simulate the Owner terminalising
    the frame between dispatch and continuation.
    """

    def __init__(self) -> None:
        self.event = None
        self.phase = "PREPARED"
        self.state = "UNKNOWN"
        self.return_none = False
        self.fetches: list[str] = []

    def fetch_response(self, original_invocation_id: str) -> object:
        self.fetches.append(original_invocation_id)
        if self.return_none:
            return None
        correlation_id = (
            self.event.external_request_id or self.event.event_id
        )
        receipt = {
            "schemaVersion": "openamsm.mas-mutation-receipt/v1",
            "receiptId": "receipt-" + original_invocation_id,
            "phase": self.phase,
            "state": self.state,
            "owner": {
                "id": OWNER_CONTEXT.owner.owner_id,
                "instanceId": OWNER_CONTEXT.owner.instance_id,
                "buildIdentity": OWNER_CONTEXT.owner.build_identity,
                "deploymentId": OWNER_CONTEXT.owner.deployment_id,
            },
            "originalInvocationId": original_invocation_id,
            "operation": {"callable": "EXAMPLE.RUN", "effect": "MUTATION"},
            "scope": {
                "supi": OWNER_CONTEXT.scope.supi,
                "psi": OWNER_CONTEXT.scope.psi,
                "sessionRef": OWNER_CONTEXT.scope.session_ref,
                "sessionGeneration": OWNER_CONTEXT.scope.session_generation,
            },
            "transaction": {"correlationId": correlation_id},
            "resultDigest": "sha256:result",
        }
        response: dict = {"observation": {"receipt": receipt}}
        if self.state == "COMMITTED":
            response["commit"] = {
                "originalInvocationId": original_invocation_id,
                "commitState": "COMMITTED",
            }
        return response


class _ParkedPolicy(_Policy):
    """Deployment policy whose Owner evidence starts as a parked (PREPARED) frame.

    The fixture Skill's MUTATION Capability is ``urn:example:run`` with Owner
    Callable ``EXAMPLE.RUN``; this policy supplies the published binding the
    Mutation Gateway needs to project the typed-MAS hostInvocation (the same
    deployment wiring the real-lab harness passes from the Provider sidecar).
    """

    def __init__(self, *, response: RunResponse | None = None) -> None:
        super().__init__(response=response)
        self.parked = _ParkedTypedProviderResponses()

    def provider_evidence(self):
        from ca_agent_next.runtime import ProviderOwnerEvidenceSource

        return ProviderOwnerEvidenceSource(self.parked)

    def plan(self, **kwargs: object) -> RunPlan:
        plan = super().plan(**kwargs)
        self.parked.event = kwargs["event"]
        return dataclasses.replace(
            plan,
            owner_context=_PARKED_OWNER_CONTEXT,
            bindings=_fixture_mutation_bindings(),
        )


def _fixture_mutation_bindings() -> RuntimeBindingsPackage:
    binding = RuntimeBinding(
        runtime_binding_id="example-run",
        runtime_operation_id="EXAMPLE.RUN",
        backend_operation_id="example.run",
        owner_callable_id="EXAMPLE.RUN",
        effect="MUTATION",
        capability_id="urn:example:run",
        input_schema_ref="runtime/schemas/example-run.input.schema.json",
        output_schema_ref="runtime/schemas/example-run.output.schema.json",
        host_fields=(
            "deploymentId",
            "ownerInstanceId",
            "originalInvocationId",
            "sessionRef",
            "supi",
            "psi",
        ),
        required_host_fields=(
            "deploymentId",
            "ownerInstanceId",
            "originalInvocationId",
            "sessionRef",
            "supi",
            "psi",
        ),
        host_invocation_version="openamsm.mas-host-invocation/v1",
        commit_proof_mode="OWNER_RECEIPT",
    )
    return RuntimeBindingsPackage(
        api_version="connectionagent.io/provider-runtime-bindings/v1",
        provider_id="fixture.provider",
        provider_version="1.0.0",
        owner_stable_id=OWNER_CONTEXT.owner.owner_id,
        owner_version="1.6.0",
        owner_publication_digest="sha256:publication",
        owner_manifest_digest="sha256:manifest",
        owner_operation_count=1,
        bindings={"EXAMPLE.RUN": binding},
        files={},
        raw={},
    )


_PARKED_OWNER_CONTEXT = dataclasses.replace(
    OWNER_CONTEXT,
    callable_by_capability={
        **dict(OWNER_CONTEXT.callable_by_capability),
        "urn:example:run": "EXAMPLE.RUN",
    },
)


# ---------------------------------------------------------------------------
# Host composition helper
# ---------------------------------------------------------------------------


class _Composed:
    def __init__(
        self, *, host, driver, manager, policy, procedures, selection
    ) -> None:
        self.host = host
        self.driver = driver
        self.manager = manager
        self.policy = policy
        self.procedures = procedures
        self.selection = selection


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
        artifact_store: ArtifactStore | None = None,
        assurance: object | None = None,
        context_projections: dict | None = None,
        when_evaluator: object | None = None,
        observation_materials: dict | None = None,
        mutation_continuation_event_types: dict | None = None,
    ) -> _Composed:
        document = procedure if procedure is not None else ESTABLISH_PROCEDURE
        catalog = SkillCatalog()
        catalog.activate_assured((self.assurance if assurance is None else assurance,))
        driver = _RecordingProviderDriver()
        manager = PluginManager(host=object())
        manager.register_driver(driver)
        self.addCleanup(manager.shutdown_all)
        boundary = ActionBoundary(
            manager,
            plugin_id=driver.plugin_id,
            capability_bindings={
                "urn:example:observe": "EXAMPLE.OBSERVE",
                "urn:example:run": "EXAMPLE.RUN",
            },
        )
        policy = policy or _Policy(
            response=RunResponse(
                status_code=201,
                body={"statusCode": 201, "runId": "bound"},
                headers={"Location": "/sm-contexts/1"},
            )
        )
        procedures = _StaticProcedures(document)
        selection = _SelectFirst()
        host = AgentHost(
            catalog=catalog,
            contract=contract if contract is not None else self.contract,
            procedures=procedures,
            selection_model=selection,
            when_evaluator=_WhenAbsent()
            if when_evaluator is None
            else when_evaluator,
            policy=policy,
            boundary=boundary,
            continuation_event_types=continuation_event_types,
            artifact_store=artifact_store,
            context_projections=context_projections,
            observation_materials=observation_materials,
            mutation_continuation_event_types=mutation_continuation_event_types,
        )
        return _Composed(
            host=host,
            driver=driver,
            manager=manager,
            policy=policy,
            procedures=procedures,
            selection=selection,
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

    # -- Artifact staging helpers ------------------------------------------

    def _artifact_channel(
        self,
        *,
        limits: ArtifactLimits | None = None,
        store_limits: ArtifactLimits | None = None,
    ) -> tuple[ArtifactStore, PluginArtifactStaging, Path]:
        """Real Store + Host-owned inbound/outbound roots for one test."""
        root = self._tmp / ("channel-" + uuid.uuid4().hex)
        inbound = root / "inbound"
        outbound = root / "outbound"
        inbound.mkdir(parents=True)
        outbound.mkdir()
        store = ArtifactStore(root / "store", limits=store_limits)
        self.addCleanup(store.close)
        staging = PluginArtifactStaging(
            inbound_directory=inbound,
            outbound_directory=outbound,
            limits=limits or ArtifactLimits(),
        )
        return store, staging, inbound

    @staticmethod
    def _stage_inbound(
        inbound: Path,
        event_id: str,
        name: str,
        data: bytes,
        *,
        slot: str = "n1.request",
        media_type: str = "application/vnd.3gpp.5gnas",
        byte_length: int | None = None,
        digest: str | None = None,
        staging_path: str | None = None,
        extra: dict | None = None,
    ) -> dict:
        event_dir = inbound / f"event-{event_id}"
        event_dir.mkdir(parents=True, exist_ok=True)
        target = event_dir / name
        target.write_bytes(data)
        descriptor: dict = {
            "slot": slot,
            "mediaType": media_type,
            "stagingPath": staging_path or f"event-{event_id}/{name}",
            "byteLength": len(data) if byte_length is None else byte_length,
        }
        if digest is not None:
            descriptor["digest"] = digest
        if extra:
            descriptor.update(extra)
        return descriptor

    @staticmethod
    def _frame(payload: dict, message_id: str = "m-test-1") -> Frame:
        return Frame(
            api_version=IPC_API_VERSION,
            message_id=message_id,
            type="ingress.event",
            payload=payload,
        )

    def _process(
        self,
        *,
        staging: PluginArtifactStaging | None,
        store: ArtifactStore | None,
        host: object | None = None,
        required_output: bool = False,
    ) -> PluginProcess:
        manifest = load_manifest(
            _write_plugin_package(
                self._tmp / ("process-" + uuid.uuid4().hex),
                required_output=required_output,
            )
        )
        process = PluginProcess(
            manifest,
            host if host is not None else _CaptureHost(),
            PluginTimeouts(),
            artifact_staging=staging,
            artifact_store=store,
        )
        return process

    @staticmethod
    def _ingress_payload(
        *,
        event_id: str,
        event_type: str,
        artifacts: list[dict] | None = None,
        payload: object | None = None,
        external_request_id: str | None = "req-1",
        response_channel_id: str | None = "ch-1",
    ) -> dict:
        return {
            "eventId": event_id,
            "ingressId": PLUGIN_ID,
            "eventType": event_type,
            "externalRequestId": external_request_id,
            "responseChannelId": response_channel_id,
            "source": {"protocol": "nsmf-pdusession", "peerId": "mock-amf"},
            "payload": CREATE_PAYLOAD if payload is None else payload,
            "artifacts": [] if artifacts is None else artifacts,
        }

    def _input_refs(
        self,
        store: ArtifactStore,
        slots: dict[str, tuple[str, bytes]],
    ) -> tuple[str, ...]:
        """Publish real input bytes through the one Store and return Host refs."""
        invocation = "test-ingress-" + uuid.uuid4().hex
        refs: list[str] = []
        for slot, (media_type, data) in slots.items():
            binding = store.publish_input(invocation, slot, media_type, data)
            refs.append(binding.artifact_ref)
        return tuple(refs)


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
# Declarative Event payload -> Skill context projection
# ---------------------------------------------------------------------------


class ContextProjectionManifestTests(_HostTests):
    """The projection is declared data, validated closed at manifest load."""

    def _load_projected(self, projection: dict | None = None, *, name: str = "ok"):
        from ca_agent_next.plugins import load_manifest

        package = _write_projected_plugin_package(
            self._tmp / ("projected-" + name), projection
        )
        return load_manifest(package)

    def test_manifest_declares_a_closed_projection(self) -> None:
        manifest = self._load_projected()
        binding = manifest.event_bindings[CREATE_EVENT]
        self.assertIsNotNone(binding.context_projection)
        assert binding.context_projection is not None
        self.assertEqual(
            CREATE_CONTEXT_PROJECTION["fields"],
            dict(binding.context_projection.fields),
        )
        self.assertEqual(
            {"requestType": "INITIAL_REQUEST"},
            dict(binding.context_projection.constants),
        )
        # Only the Event type that declared it carries a projection.
        self.assertIsNone(manifest.event_bindings[UPDATE_EVENT].context_projection)

    def test_malformed_projection_fails_manifest_load(self) -> None:
        from ca_agent_next.plugins import PluginError, PluginErrorCode

        cases = {
            "unknownKey": {"fields": {"supi": "/request/supi"}, "bogus": 1},
            "badPointer": {"fields": {"supi": "request/supi"}},
            "emptyPointerSegment": {"fields": {"supi": "/request//supi"}},
            "leadingZeroArrayIndex": {
                "fields": {"supi": "/request/pduSessions/01"}
            },
            "arrayAppendMarker": {"fields": {"supi": "/request/pduSessions/-"}},
            "hostOwnedTarget": {"fields": {"payload": "/request/supi"}},
            "fieldConstantCollision": {
                "fields": {"supi": "/request/supi"},
                "constants": {"supi": "x"},
            },
            "nonScalarConstant": {
                "fields": {"supi": "/request/supi"},
                "constants": {"requestType": ["INITIAL_REQUEST"]},
            },
            "emptyFields": {"fields": {}},
            "notAMapping": ["/request/supi"],
        }
        for name, projection in cases.items():
            with self.subTest(name=name):
                with self.assertRaises(PluginError) as caught:
                    self._load_projected(projection, name="bad-" + name)
                self.assertEqual(
                    PluginErrorCode.MANIFEST_FIELD_INVALID, caught.exception.code
                )


class ContextProjectionHostTests(_HostTests):
    """The Host applies the projection before Schema qualification / when / Resolver."""

    def setUp(self) -> None:
        super().setUp()
        self.projected_fixture = _CaseFixture(
            self, request_document=PROJECTED_ROOT_DOCUMENT
        )
        self.projected_assurance = self.projected_fixture.validate()

    def _deployment(self, projection: dict | None = None) -> dict:
        return {
            PLUGIN_ID: {
                CREATE_EVENT: (
                    CREATE_CONTEXT_PROJECTION if projection is None else projection
                )
            }
        }

    def _compose_projected(self, **kwargs: object) -> _Composed:
        return self._compose(
            assurance=self.projected_assurance,
            context_projections=kwargs.pop("context_projections", self._deployment()),
            **kwargs,
        )

    def test_projection_builds_the_skill_context_before_qualification(self) -> None:
        composed = self._compose_projected()
        self.assertEqual((CREATE_EVENT,), composed.host.context_projection_event_types)
        result = composed.host.handle_event(self._event())
        self.assertEqual(AgentHostResultKind.SUCCEEDED, result.proposal.kind)
        self.assertEqual(SKILL_ID, composed.host.last_execution.run.skill_id)
        self.assertEqual(
            [
                {
                    "supi": CREATE_PAYLOAD["request"]["supi"],
                    "pduSessionId": CREATE_PAYLOAD["request"]["pduSessionId"],
                    "dnn": CREATE_PAYLOAD["request"]["dnn"],
                    "requestType": "INITIAL_REQUEST",
                }
            ],
            composed.policy.planned_payloads,
        )
        self.assertEqual(SKILL_ID, composed.policy.planned_resolutions[0]["skillId"])

    def test_without_projection_the_business_schema_still_rejects(self) -> None:
        composed = self._compose(assurance=self.projected_assurance)
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(self._event())
        self.assertEqual(
            AgentHostCode.RESOLVER_REJECTED, caught.exception.diagnostic_code
        )
        self.assertEqual(
            "RESOLVER_NO_SEMANTIC_CANDIDATE", caught.exception.resolver_code
        )
        self.assertEqual((), composed.host.executions)

    def test_projection_can_be_declared_in_the_plugin_manifest(self) -> None:
        from ca_agent_next.plugins import load_manifest

        manifest = load_manifest(
            _write_projected_plugin_package(self._tmp / "from-manifest")
        )
        contract = PluginEventContract.from_manifest(manifest)
        composed = self._compose(
            contract=contract, assurance=self.projected_assurance
        )
        self.assertEqual((CREATE_EVENT,), composed.host.context_projection_event_types)
        composed.host.handle_event(self._event())
        self.assertEqual(SKILL_ID, composed.host.last_execution.run.skill_id)

    def test_missing_projection_source_fails_closed(self) -> None:
        composed = self._compose_projected()
        broken = {
            "operationId": "PostSmContexts",
            "request": {"supi": "imsi-001010000000001", "pduSessionId": 6},
        }
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(self._event(payload=broken))
        error = caught.exception
        self.assertEqual(
            AgentHostCode.CONTEXT_PROJECTION_INVALID, error.diagnostic_code
        )
        self.assertEqual("dnn", error.details["target"])
        self.assertEqual("/request/dnn", error.details["source"])
        self.assertEqual((), composed.host.executions)
        self.assertEqual([], composed.driver.calls)
        self.assertEqual([], composed.policy.planned_artifacts)

    def test_projection_keeps_event_identity_conflict_detection(self) -> None:
        composed = self._compose_projected()
        composed.host.handle_event(self._event())
        changed_raw = json.loads(json.dumps(CREATE_PAYLOAD))
        changed_raw["request"]["servingNfId"] = "different-but-unprojected"
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(self._event(payload=changed_raw))
        self.assertEqual(
            AgentHostCode.RESOLVER_REJECTED, caught.exception.diagnostic_code
        )
        self.assertEqual(
            "RESOLVER_EVENT_IDENTITY_CONFLICT", caught.exception.resolver_code
        )
        self.assertEqual(1, len(composed.host.executions))

    def test_deployment_projection_attachment_is_validated_closed(self) -> None:
        from ca_agent_next.plugins import load_manifest

        manifest = load_manifest(
            _write_projected_plugin_package(self._tmp / "dup-declaration")
        )
        manifest_contract = PluginEventContract.from_manifest(manifest)
        cases = {
            "undeclaredEventType": {
                PLUGIN_ID: {"nsmf.undeclared": CREATE_CONTEXT_PROJECTION}
            },
            "malformedProjection": {
                PLUGIN_ID: {CREATE_EVENT: {"fields": {"supi": "request/supi"}}}
            },
            "hostOwnedTarget": {
                PLUGIN_ID: {CREATE_EVENT: {"fields": {"eventType": "/request/supi"}}}
            },
            "wrongPluginShape": {PLUGIN_ID: ["not", "a", "mapping"]},
            "wrongDocument": ["not", "a", "mapping"],
        }
        for name, document in cases.items():
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    AgentHost(
                        catalog=self._catalog(),
                        contract=self.contract,
                        procedures=_StaticProcedures(ESTABLISH_PROCEDURE),
                        selection_model=_SelectFirst(),
                        when_evaluator=_WhenAbsent(),
                        policy=_Policy(),
                        boundary=self._boundary(),
                        context_projections=document,
                    )
        # A projection declared by the manifest and again by the deployment is
        # ambiguous and refuses composition instead of silently overriding.
        with self.assertRaises(ValueError):
            AgentHost(
                catalog=self._catalog(),
                contract=manifest_contract,
                procedures=_StaticProcedures(ESTABLISH_PROCEDURE),
                selection_model=_SelectFirst(),
                when_evaluator=_WhenAbsent(),
                policy=_Policy(),
                boundary=self._boundary(),
                context_projections=self._deployment(),
            )

    def _catalog(self):
        catalog = SkillCatalog()
        catalog.activate_assured((self.assurance,))
        return catalog

    def _boundary(self):
        driver = _RecordingProviderDriver()
        manager = PluginManager(host=object())
        manager.register_driver(driver)
        self.addCleanup(manager.shutdown_all)
        return ActionBoundary(
            manager,
            plugin_id=driver.plugin_id,
            capability_bindings={"urn:example:observe": "EXAMPLE.OBSERVE"},
        )

    def test_apply_context_projection_helper_resolves_pointers_and_arrays(self) -> None:
        from ca_agent_next.plugins import parse_context_projection
        from ca_agent_next.runtime import (
            ContextProjectionError,
            apply_context_projection,
        )

        projection = parse_context_projection(
            {
                "fields": {
                    "sst": "/request/sNssai/sst",
                    "firstPdu": "/pduSessions/0",
                },
                "constants": {"requestType": "INITIAL_REQUEST"},
            },
            where="test",
        )
        context = apply_context_projection(
            projection,
            {
                "request": {"sNssai": {"sst": 1}},
                "pduSessions": [6],
            },
            event_type="test.event",
        )
        self.assertEqual(
            {"sst": 1, "firstPdu": 6, "requestType": "INITIAL_REQUEST"}, context
        )
        with self.assertRaises(ContextProjectionError) as caught:
            apply_context_projection(
                projection, {"request": {}}, event_type="test.event"
            )
        self.assertEqual("sst", caught.exception.target)
        self.assertEqual("/request/sNssai/sst", caught.exception.source)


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
            AgentHostCode.CONTINUATION_REJECTED,
            caught.exception.diagnostic_code,
        )
        # The Resolver's exact code is surfaced, not re-invented.
        self.assertEqual(
            "RESOLVER_CONTINUATION_NOT_FOUND", caught.exception.resolver_code
        )
        self.assertEqual((), composed.host.executions)
        self.assertEqual((), composed.host.waiting_run_ids)
        self.assertEqual(
            0,
            len(composed.selection.requests),
            "a continuation never re-selects a Skill",
        )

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

    def test_response_header_values_with_control_characters_fail_closed(self) -> None:
        for value in (
            "/sm-contexts/1\r\nX-Injected: 1",
            "/sm-contexts/1\r",
            "/sm-contexts/1\n",
            "/sm-contexts\x00/1",
        ):
            with self.subTest(value=value):
                composed = self._compose(
                    policy=_Policy(
                        response=RunResponse(
                            status_code=201,
                            body={"statusCode": 201, "runId": "bound"},
                            headers={"Location": value},
                        )
                    )
                )
                with self.assertRaises(AgentHostError) as caught:
                    composed.host.handle_event(self._event())
                self.assertEqual(
                    AgentHostCode.RESPONSE_INVALID,
                    caught.exception.diagnostic_code,
                )
                # No obligation with an unsafe header is ever handed to the
                # delivery phase.
                self.assertEqual((), composed.host.pending_deliveries())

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


# ---------------------------------------------------------------------------
# Response artifact Content-ID (SBI multipart N1/N2 part reference)
# ---------------------------------------------------------------------------


class ResponseContentIdTests(_HostTests):
    def _compose_with_artifacts(
        self, artifacts: tuple[ResponseArtifact, ...]
    ) -> _Composed:
        policy = _Policy(
            response=RunResponse(
                status_code=201,
                body={"statusCode": 201, "runId": "bound"},
                headers={"Location": "/sm-contexts/1"},
                artifacts=artifacts,
            )
        )
        return self._compose(policy=policy)

    def test_content_id_is_carried_to_the_pending_and_delivery_artifact(self) -> None:
        composed = self._compose_with_artifacts(
            (
                ResponseArtifact(
                    "n1.response",
                    NAS_MEDIA,
                    NAS_BYTES,
                    content_id="5gnas-sm",
                ),
            )
        )
        composed.host.handle_event(self._event())
        pending = composed.host.pending_deliveries()[0]
        self.assertEqual("5gnas-sm", pending.artifacts[0].content_id)
        transport = _RecordingTransport()
        composed.host.deliver_pending(transport)
        self.assertEqual("5gnas-sm", transport.pending[0].artifacts[0].content_id)

    def test_invalid_content_id_fails_closed(self) -> None:
        for invalid in ("", " ", "a\r\nb", "a b", "<5gnas-sm>", "x" * 129, 7):
            with self.subTest(content_id=invalid):
                composed = self._compose_with_artifacts(
                    (
                        ResponseArtifact(
                            "n1.response",
                            NAS_MEDIA,
                            NAS_BYTES,
                            content_id=invalid,  # type: ignore[arg-type]
                        ),
                    )
                )
                with self.assertRaises(AgentHostError) as caught:
                    composed.host.handle_event(self._event())
                self.assertEqual(
                    AgentHostCode.RESPONSE_ARTIFACT_CONTENT_ID_INVALID,
                    caught.exception.diagnostic_code,
                )
                self.assertEqual((), composed.host.pending_deliveries())

    def test_duplicate_content_id_fails_closed(self) -> None:
        composed = self._compose_with_artifacts(
            (
                ResponseArtifact(
                    "n1.response", NAS_MEDIA, NAS_BYTES, content_id="dup"
                ),
                ResponseArtifact(
                    "n2.response", NGAP_MEDIA, NGAP_BYTES, content_id="dup"
                ),
            )
        )
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(self._event())
        self.assertEqual(
            AgentHostCode.RESPONSE_ARTIFACT_CONTENT_ID_DUPLICATE,
            caught.exception.diagnostic_code,
        )
        self.assertEqual((), composed.host.pending_deliveries())

    def test_absent_content_id_keeps_the_outbound_descriptor_key_set(self) -> None:
        _store, staging, _inbound = self._artifact_channel()
        process = self._process(staging=staging, store=None)
        descriptors, paths = process.stage_outbound_artifacts(
            CREATE_EVENT,
            (DeliveryArtifact("n1.response", NAS_MEDIA, NAS_BYTES),),
        )
        self.addCleanup(process._discard_outbound, paths)
        self.assertNotIn("contentId", descriptors[0])
        self.assertEqual(
            {"slot", "mediaType", "stagingPath", "byteLength"},
            set(descriptors[0]),
        )

    def test_manager_descriptor_carries_a_valid_content_id(self) -> None:
        _store, staging, _inbound = self._artifact_channel()
        process = self._process(staging=staging, store=None)
        descriptors, paths = process.stage_outbound_artifacts(
            CREATE_EVENT,
            (
                DeliveryArtifact(
                    "n1.response", NAS_MEDIA, NAS_BYTES, content_id="5gnas-sm"
                ),
            ),
        )
        self.addCleanup(process._discard_outbound, paths)
        self.assertEqual("5gnas-sm", descriptors[0]["contentId"])
        self.assertEqual(
            {"slot", "mediaType", "contentId", "stagingPath", "byteLength"},
            set(descriptors[0]),
        )

    def test_manager_rejects_invalid_and_duplicate_content_ids(self) -> None:
        _store, staging, _inbound = self._artifact_channel()
        process = self._process(staging=staging, store=None)
        for invalid in ("", "a b", "<n1>", "a\r\nb"):
            with self.subTest(content_id=invalid):
                with self.assertRaises(Exception) as caught:
                    process.stage_outbound_artifacts(
                        CREATE_EVENT,
                        (
                            DeliveryArtifact(
                                "n1.response",
                                NAS_MEDIA,
                                NAS_BYTES,
                                content_id=invalid,
                            ),
                        ),
                    )
                self.assertEqual(
                    PluginArtifactCode.CONTENT_ID_INVALID,
                    getattr(caught.exception, "code", None),
                )
        with self.assertRaises(Exception) as duplicate:
            process.stage_outbound_artifacts(
                CREATE_EVENT,
                (
                    DeliveryArtifact(
                        "n1.response", NAS_MEDIA, NAS_BYTES, content_id="dup"
                    ),
                    DeliveryArtifact(
                        "n2.response", NGAP_MEDIA, NGAP_BYTES, content_id="dup"
                    ),
                ),
            )
        self.assertEqual(
            PluginArtifactCode.CONTENT_ID_DUPLICATE,
            getattr(duplicate.exception, "code", None),
        )
        self.assertEqual([], list(Path(staging.outbound_directory).iterdir()))

    def test_delivery_transport_forwards_the_content_id_to_the_manager(self) -> None:
        class _FakeManager:
            supports_outbound_artifact_staging = True

            def __init__(self) -> None:
                self.calls: list[dict] = []

            def dispatch_delivery(self, plugin_id, **kwargs):  # noqa: ANN001
                self.calls.append({"plugin_id": plugin_id, **kwargs})
                return DeliveryOutcome(
                    delivery_id=kwargs.get("delivery_id") or "d",
                    response_obligation_id=kwargs["response_obligation_id"],
                    status="delivered",
                    status_code=kwargs["status_code"],
                )

        manager = _FakeManager()
        transport = PluginManagerDeliveryTransport(manager, PLUGIN_ID)
        transport.dispatch(
            PendingDelivery(
                response_obligation_id="o-cid",
                response_channel_id="ch-cid",
                event_type=CREATE_EVENT,
                run_id="run-cid",
                status_code=201,
                body={"statusCode": 201},
                artifacts=(
                    ResponseArtifact(
                        "n1.response",
                        NAS_MEDIA,
                        NAS_BYTES,
                        content_id="5gnas-sm",
                    ),
                ),
                delivery_id="d-cid",
            )
        )
        forwarded = manager.calls[0]["artifacts"][0]
        self.assertIsInstance(forwarded, DeliveryArtifact)
        self.assertEqual("5gnas-sm", forwarded.content_id)


# ---------------------------------------------------------------------------
# Inbound artifact import: real bytes -> Host ArtifactStore -> Event refs
# ---------------------------------------------------------------------------

NAS_MEDIA = "application/vnd.3gpp.5gnas"
NGAP_MEDIA = "application/vnd.3gpp.ngap"
NAS_BYTES = b"\x7e\x00\x41\x2b\x06\x00\x00\x00\x00"
NGAP_BYTES = b"\x00\x15\x40\x01\x00\x00\x01"

CONTINUATION_PAYLOAD = {
    "operationId": "UpdateSmContext",
    "smContextRef": "ref-1",
    "request": {},
    "discriminator": {"n1MessageType": "0xD4"},
}


class _InboundArtifactTests(_HostTests):
    def _rejected_code(self, process: PluginProcess, payload: dict) -> str:
        process._on_ingress(self._frame(payload))
        record = process.ingress_records[-1]
        self.assertEqual("rejected", record.disposition)
        self.assertFalse(record.host_called)
        self.assertIsNone(record.event)
        return record.error_code  # type: ignore[return-value]

    def test_real_bytes_are_imported_and_only_host_refs_reach_the_event(self) -> None:
        store, staging, inbound = self._artifact_channel()
        capture = _StoreInspectingHost(store)
        process = self._process(staging=staging, store=store, host=capture)
        descriptors = [
            self._stage_inbound(
                inbound,
                "evt-in-1",
                "n1.bin",
                NAS_BYTES,
                digest=hashlib.sha256(NAS_BYTES).hexdigest(),
            ),
            self._stage_inbound(
                inbound,
                "evt-in-1",
                "n2.bin",
                NGAP_BYTES,
                slot="n2.request",
                media_type=NGAP_MEDIA,
            ),
        ]
        process._on_ingress(
            self._frame(
                self._ingress_payload(
                    event_id="evt-in-1",
                    event_type=CREATE_EVENT,
                    artifacts=descriptors,
                )
            )
        )
        record = process.ingress_records[-1]
        self.assertEqual("accepted", record.disposition)
        self.assertTrue(record.host_called)
        self.assertEqual(1, len(capture.calls))
        event = capture.calls[0]
        self.assertEqual(2, len(event.artifact_refs))
        for ref in event.artifact_refs:
            self.assertRegex(ref, r"^art_[A-Za-z0-9_-]{43}$")
        # The refs resolve only inside the synchronous Host hand-off.
        self.assertEqual(
            {"n1.request": NAS_BYTES, "n2.request": NGAP_BYTES},
            capture.observed[0],
        )
        # P2-5: the ingress invocation is sealed and its empty state reclaimed as
        # soon as the Event has been handed to the Host, not at store.close().
        self.assertEqual(0, store.stats()["artifacts"])
        self.assertEqual(0, store.stats()["invocations"])
        for ref in event.artifact_refs:
            self.assertIsNone(store.binding(ref))
        # F05 §8: the Host imports, then cleans the inbound staging files.
        self.assertFalse((inbound / "event-evt-in-1").exists())
        # Neither raw bytes nor a staging path ever enters the Event. The refs
        # are opaque tokens (regex asserted above); check the full byte
        # sequences rather than a two-character fragment, which a random
        # base64url token can legitimately contain.
        for ref in event.artifact_refs:
            self.assertNotIn(NAS_BYTES.hex(), ref)
            self.assertNotIn(NGAP_BYTES.hex(), ref)
            self.assertNotIn("event-evt-in-1", ref)
        self.assertNotIn("event-evt-in-1", repr(event.artifact_refs))

    def test_accepted_events_do_not_grow_retained_ingress_invocations(self) -> None:
        store, staging, inbound = self._artifact_channel()
        capture = _StoreInspectingHost(store)
        process = self._process(staging=staging, store=store, host=capture)
        for index in range(25):
            descriptor = self._stage_inbound(
                inbound, f"evt-n-{index}", "n1.bin", NAS_BYTES
            )
            process._on_ingress(
                self._frame(
                    self._ingress_payload(
                        event_id=f"evt-n-{index}",
                        event_type=CREATE_EVENT,
                        external_request_id=f"req-{index}",
                        artifacts=[descriptor],
                    ),
                    message_id=f"m-{index}",
                )
            )
            self.assertEqual(
                "accepted", process.ingress_records[-1].disposition
            )
            # Every accepted Event releases exactly the invocation it imported:
            # no artifacts, no invocation state, no growth over N Events.
            stats = dict(store.stats())
            self.assertEqual(0, stats["artifacts"])
            self.assertEqual(0, stats["invocations"])
        self.assertEqual(25, len(capture.calls))
        self.assertEqual(25, len(capture.observed))
        for observed in capture.observed:
            self.assertEqual({"n1.request": NAS_BYTES}, observed)

    def test_host_rejection_releases_the_imported_invocation(self) -> None:
        store, staging, inbound = self._artifact_channel()
        capture = _StoreInspectingHost(store)
        capture.error = HostError("EVENT_INVALID", "event is invalid")
        process = self._process(staging=staging, store=store, host=capture)
        descriptor = self._stage_inbound(
            inbound, "evt-rejected", "n1.bin", NAS_BYTES
        )
        process._on_ingress(
            self._frame(
                self._ingress_payload(
                    event_id="evt-rejected",
                    event_type=CREATE_EVENT,
                    artifacts=[descriptor],
                )
            )
        )
        record = process.ingress_records[-1]
        self.assertEqual("rejected", record.disposition)
        self.assertTrue(record.host_called)
        # The Host saw the real bytes, then the failed hand-off released them.
        self.assertEqual({"n1.request": NAS_BYTES}, capture.observed[0])
        self.assertEqual(0, store.stats()["artifacts"])
        self.assertEqual(0, store.stats()["invocations"])
        self.assertIsNone(store.binding(capture.calls[0].artifact_refs[0]))

    def test_duplicate_ingress_is_attached_without_reimporting_bytes(self) -> None:
        store, staging, inbound = self._artifact_channel()
        capture = _CaptureHost()
        process = self._process(staging=staging, store=store, host=capture)
        descriptor = self._stage_inbound(
            inbound, "evt-dup-1", "n1.bin", NAS_BYTES
        )
        payload = self._ingress_payload(
            event_id="evt-dup-1",
            event_type=CREATE_EVENT,
            artifacts=[descriptor],
        )
        process._on_ingress(self._frame(payload, message_id="m-1"))
        stats_after_first = dict(store.stats())
        process._on_ingress(self._frame(payload, message_id="m-2"))
        self.assertEqual("accepted", process.ingress_records[0].disposition)
        self.assertEqual(
            "duplicate_attached", process.ingress_records[1].disposition
        )
        self.assertFalse(process.ingress_records[1].host_called)
        self.assertEqual(1, len(capture.calls))
        self.assertEqual(stats_after_first, dict(store.stats()))

    def test_duplicate_ingress_with_changed_bytes_is_a_conflict_and_cleans_staging(
        self,
    ) -> None:
        """The v2 descriptor carries no digest, so the retried bytes are compared."""
        store, staging, inbound = self._artifact_channel()
        capture = _CaptureHost()
        process = self._process(staging=staging, store=store, host=capture)
        descriptor = self._stage_inbound(
            inbound, "evt-conf-1", "n1.bin", NAS_BYTES
        )
        payload = self._ingress_payload(
            event_id="evt-conf-1",
            event_type=CREATE_EVENT,
            artifacts=[descriptor],
        )
        process._on_ingress(self._frame(payload, message_id="m-1"))
        self.assertEqual("accepted", process.ingress_records[0].disposition)
        stats_after_first = dict(store.stats())
        # Same Event identity and descriptor, but the retry re-stages DIFFERENT
        # bytes at the same staging path (same length, no descriptor digest).
        changed = bytes(byte ^ 0xFF for byte in NAS_BYTES)
        self._stage_inbound(inbound, "evt-conf-1", "n1.bin", changed)
        process._on_ingress(self._frame(payload, message_id="m-2"))
        second = process.ingress_records[1]
        self.assertEqual("conflict", second.disposition)
        self.assertEqual("EVENT_CONFLICT", second.error_code)
        self.assertFalse(second.host_called)
        self.assertEqual(1, len(capture.calls))
        self.assertEqual(stats_after_first, dict(store.stats()))
        # The changed bytes were never imported and the retried file is removed.
        self.assertEqual(
            [], [path for path in inbound.rglob("*") if path.is_file()]
        )

    def test_duplicate_ingress_with_same_bytes_cleans_the_retried_file(self) -> None:
        store, staging, inbound = self._artifact_channel()
        capture = _CaptureHost()
        process = self._process(staging=staging, store=store, host=capture)
        descriptor = self._stage_inbound(
            inbound, "evt-dup-2", "n1.bin", NAS_BYTES
        )
        payload = self._ingress_payload(
            event_id="evt-dup-2",
            event_type=CREATE_EVENT,
            artifacts=[descriptor],
        )
        process._on_ingress(self._frame(payload, message_id="m-1"))
        stats_after_first = dict(store.stats())
        # A genuine idempotent retry re-stages the recorded bytes.
        self._stage_inbound(inbound, "evt-dup-2", "n1.bin", NAS_BYTES)
        process._on_ingress(self._frame(payload, message_id="m-2"))
        second = process.ingress_records[1]
        self.assertEqual("duplicate_attached", second.disposition)
        self.assertFalse(second.host_called)
        self.assertEqual(1, len(capture.calls))
        self.assertEqual(stats_after_first, dict(store.stats()))
        self.assertEqual(
            [], [path for path in inbound.rglob("*") if path.is_file()]
        )

    def test_host_rejected_ingress_is_reprocessed_on_retry(self) -> None:
        from ca_agent_next.contracts import HostError

        store, staging, inbound = self._artifact_channel()
        host = _CaptureHost()
        host.error = HostError("EVENT_INVALID", "event is invalid")
        process = self._process(staging=staging, store=store, host=host)
        descriptor = self._stage_inbound(
            inbound, "evt-rej-1", "n1.bin", NAS_BYTES
        )
        payload = self._ingress_payload(
            event_id="evt-rej-1",
            event_type=CREATE_EVENT,
            artifacts=[descriptor],
        )
        process._on_ingress(self._frame(payload, message_id="m-1"))
        first = process.ingress_records[0]
        self.assertEqual("rejected", first.disposition)
        self.assertTrue(first.host_called)
        self.assertEqual("EVENT_INVALID", first.error_code)
        # A Host-rejected Event was never attached, so a retry of the same
        # identity must be processed again instead of acked duplicate_attached.
        self._stage_inbound(inbound, "evt-rej-1", "n1.bin", NAS_BYTES)
        process._on_ingress(self._frame(payload, message_id="m-2"))
        second = process.ingress_records[1]
        self.assertEqual("rejected", second.disposition)
        self.assertTrue(second.host_called)
        self.assertEqual("EVENT_INVALID", second.error_code)
        self.assertEqual(2, len(host.calls))
        self.assertEqual(
            [], [path for path in inbound.rglob("*") if path.is_file()]
        )

    def test_artifact_failure_path_cleans_the_staged_bytes(self) -> None:
        store, staging, inbound = self._artifact_channel()
        process = self._process(staging=staging, store=store)
        descriptor = self._stage_inbound(
            inbound,
            "evt-bad",
            "n1.bin",
            NAS_BYTES,
            digest=hashlib.sha256(NGAP_BYTES).hexdigest(),
        )
        code = self._rejected_code(
            process,
            self._ingress_payload(
                event_id="evt-bad",
                event_type=CREATE_EVENT,
                artifacts=[descriptor],
            ),
        )
        self.assertEqual(PluginArtifactCode.DIGEST_MISMATCH, code)
        self.assertEqual(
            [], [path for path in inbound.rglob("*") if path.is_file()]
        )

    def test_rejected_payload_cleans_lexically_contained_staged_files(self) -> None:
        store, staging, inbound = self._artifact_channel()
        process = self._process(staging=staging, store=store)
        descriptor = self._stage_inbound(inbound, "evt-bad", "n1.bin", NAS_BYTES)
        # An undeclared event type is rejected before any descriptor validation;
        # the staged file inside the Host-owned inbound root is still removed.
        code = self._rejected_code(
            process,
            self._ingress_payload(
                event_id="evt-bad",
                event_type="nsmf.undeclared",
                artifacts=[descriptor],
            ),
        )
        self.assertEqual("EVENT_TYPE_UNDECLARED", code)
        self.assertEqual(
            [], [path for path in inbound.rglob("*") if path.is_file()]
        )

    def test_undeclared_slot_fails_closed(self) -> None:
        store, staging, inbound = self._artifact_channel()
        process = self._process(staging=staging, store=store)
        descriptor = self._stage_inbound(
            inbound, "evt-bad", "x.bin", NAS_BYTES, slot="n9.request"
        )
        code = self._rejected_code(
            process,
            self._ingress_payload(
                event_id="evt-bad", event_type=CREATE_EVENT, artifacts=[descriptor]
            ),
        )
        self.assertEqual(PluginArtifactCode.SLOT_UNDECLARED, code)
        self.assertEqual(0, store.stats()["artifacts"])

    def test_direction_mismatch_fails_closed(self) -> None:
        store, staging, inbound = self._artifact_channel()
        process = self._process(staging=staging, store=store)
        # ``n1.response`` is declared by the delivery binding (output), never by
        # the ingress Event binding (input).
        descriptor = self._stage_inbound(
            inbound,
            "evt-bad",
            "x.bin",
            NAS_BYTES,
            slot="n1.response",
        )
        code = self._rejected_code(
            process,
            self._ingress_payload(
                event_id="evt-bad", event_type=CREATE_EVENT, artifacts=[descriptor]
            ),
        )
        self.assertEqual(PluginArtifactCode.DIRECTION_MISMATCH, code)

    def test_media_type_mismatch_fails_closed(self) -> None:
        store, staging, inbound = self._artifact_channel()
        process = self._process(staging=staging, store=store)
        descriptor = self._stage_inbound(
            inbound, "evt-bad", "x.bin", NAS_BYTES, media_type=NGAP_MEDIA
        )
        code = self._rejected_code(
            process,
            self._ingress_payload(
                event_id="evt-bad", event_type=CREATE_EVENT, artifacts=[descriptor]
            ),
        )
        self.assertEqual(PluginArtifactCode.MEDIA_TYPE_MISMATCH, code)

    def test_path_traversal_and_absolute_paths_fail_closed(self) -> None:
        store, staging, inbound = self._artifact_channel()
        process = self._process(staging=staging, store=store)
        outside = self._tmp / "outside.bin"
        outside.write_bytes(NAS_BYTES)
        for staging_path in ("../outside.bin", str(outside.resolve())):
            with self.subTest(staging_path=staging_path):
                descriptor = self._stage_inbound(
                    inbound,
                    "evt-bad",
                    "x.bin",
                    NAS_BYTES,
                    staging_path=staging_path,
                )
                code = self._rejected_code(
                    process,
                    self._ingress_payload(
                        event_id="evt-bad",
                        event_type=CREATE_EVENT,
                        artifacts=[descriptor],
                    ),
                )
                self.assertEqual(PluginArtifactCode.PATH_ESCAPE, code)

    def test_symlink_escape_fails_closed(self) -> None:
        from plugin_test_support import make_dir_link

        store, staging, inbound = self._artifact_channel()
        process = self._process(staging=staging, store=store)
        outside_dir = self._tmp / "outside-dir"
        outside_dir.mkdir()
        (outside_dir / "n1.bin").write_bytes(NAS_BYTES)
        try:
            make_dir_link(inbound / "escape", outside_dir)
        except RuntimeError:  # pragma: no cover - platform cannot link
            self.skipTest("platform cannot create a directory link")
        descriptor = self._stage_inbound(
            inbound,
            "evt-bad",
            "ignored.bin",
            NAS_BYTES,
            staging_path="escape/n1.bin",
        )
        code = self._rejected_code(
            process,
            self._ingress_payload(
                event_id="evt-bad", event_type=CREATE_EVENT, artifacts=[descriptor]
            ),
        )
        self.assertEqual(PluginArtifactCode.PATH_ESCAPE, code)

    def test_missing_file_fails_closed(self) -> None:
        store, staging, inbound = self._artifact_channel()
        process = self._process(staging=staging, store=store)
        descriptor = {
            "slot": "n1.request",
            "mediaType": NAS_MEDIA,
            "stagingPath": "event-evt-bad/absent.bin",
            "byteLength": len(NAS_BYTES),
        }
        code = self._rejected_code(
            process,
            self._ingress_payload(
                event_id="evt-bad", event_type=CREATE_EVENT, artifacts=[descriptor]
            ),
        )
        self.assertEqual(PluginArtifactCode.FILE_MISSING, code)

    def test_symlink_swapped_after_resolution_fails_closed(self) -> None:
        """P2-6: the file the handle opened is checked, not the old path facts.

        The swap is injected at open time (the deterministic stand-in for the
        ``lstat`` → ``resolve`` → open race): verification must reject the
        opened object because it is outside the Host-owned inbound root or no
        longer the same file the path names.
        """
        store, staging, inbound = self._artifact_channel()
        process = self._process(staging=staging, store=store)
        descriptor = self._stage_inbound(
            inbound, "evt-swap", "n1.bin", NAS_BYTES
        )
        outside = self._tmp / "outside-swap.bin"
        outside.write_bytes(NAS_BYTES)
        original_open = PluginProcess._open_inbound_handle

        def swapped(instance, path, slot):  # noqa: ANN001
            return original_open(instance, outside, slot)

        with mock.patch.object(
            PluginProcess,
            "_open_inbound_handle",
            autospec=True,
            side_effect=swapped,
        ):
            code = self._rejected_code(
                process,
                self._ingress_payload(
                    event_id="evt-swap",
                    event_type=CREATE_EVENT,
                    artifacts=[descriptor],
                ),
            )
        # Both are fail-closed: O_NOFOLLOW rejects the link itself, while a
        # directory fails the open/regular-file check before any read.
        self.assertIn(
            code,
            (PluginArtifactCode.PATH_ESCAPE, PluginArtifactCode.FILE_MISSING),
        )
        self.assertEqual(0, store.stats()["artifacts"])

    def test_non_regular_staged_path_fails_closed_on_every_platform(self) -> None:
        """P2-6: the verified path must be a regular file, never a link/dir.

        With ``O_NOFOLLOW`` the final component itself is checked, so a
        symbolic link inside the inbound root is rejected by the open. On
        platforms without ``O_NOFOLLOW`` (Windows) the handle-based
        ``fstat``/regular-file check is the fallback; exercise it with a
        staged directory so the case is never silently skipped (the repo
        gate treats any skip as a failure).
        """
        store, staging, inbound = self._artifact_channel()
        process = self._process(staging=staging, store=store)
        descriptor = self._stage_inbound(
            inbound, "evt-link", "n1.bin", NAS_BYTES
        )
        link = inbound / "event-evt-link" / "link.bin"
        if getattr(os, "O_NOFOLLOW", 0):
            target = inbound / "event-evt-link" / "n1.bin"
            try:
                os.symlink(target.name, link)
            except (OSError, NotImplementedError):
                # A platform with O_NOFOLLOW but without symlink privilege:
                # fall through to the directory case below, still fail closed.
                pass
            else:
                descriptor["stagingPath"] = "event-evt-link/link.bin"
        if not link.exists():
            (inbound / "event-evt-link" / "n1.bin").unlink()
            (inbound / "event-evt-link" / "n1.bin").mkdir()
            descriptor["stagingPath"] = "event-evt-link/n1.bin"
        code = self._rejected_code(
            process,
            self._ingress_payload(
                event_id="evt-link",
                event_type=CREATE_EVENT,
                artifacts=[descriptor],
            ),
        )
        # Both are fail-closed: O_NOFOLLOW rejects the link itself, while a
        # directory fails the open/regular-file check before any read.
        self.assertIn(
            code,
            (PluginArtifactCode.PATH_ESCAPE, PluginArtifactCode.FILE_MISSING),
        )
        self.assertEqual(0, store.stats()["artifacts"])

    def test_file_growth_between_size_check_and_read_fails_closed(self) -> None:
        """P2-6: a write that lands after fstat is caught by the bounded read."""
        import ca_agent_next.plugins.manager as manager_module

        store, staging, inbound = self._artifact_channel()
        process = self._process(staging=staging, store=store)
        descriptor = self._stage_inbound(
            inbound, "evt-grow", "n1.bin", NAS_BYTES
        )
        target = inbound / "event-evt-grow" / "n1.bin"
        real_read = manager_module.PluginProcess._read_inbound_bytes

        def grow_then_read(fd: int, byte_length: int, slot: str) -> bytes:
            with target.open("ab") as handle:
                handle.write(b"X")
            return real_read(fd, byte_length, slot)

        with mock.patch.object(
            PluginProcess,
            "_read_inbound_bytes",
            staticmethod(grow_then_read),
        ):
            code = self._rejected_code(
                process,
                self._ingress_payload(
                    event_id="evt-grow",
                    event_type=CREATE_EVENT,
                    artifacts=[descriptor],
                ),
            )
        self.assertEqual(PluginArtifactCode.BYTE_LENGTH_MISMATCH, code)

    def test_declared_byte_length_and_digest_mismatch_fail_closed(self) -> None:
        store, staging, inbound = self._artifact_channel()
        process = self._process(staging=staging, store=store)
        wrong_length = self._stage_inbound(
            inbound, "evt-bad", "a.bin", NAS_BYTES, byte_length=len(NAS_BYTES) + 1
        )
        code = self._rejected_code(
            process,
            self._ingress_payload(
                event_id="evt-bad", event_type=CREATE_EVENT, artifacts=[wrong_length]
            ),
        )
        self.assertEqual(PluginArtifactCode.BYTE_LENGTH_MISMATCH, code)

        wrong_digest = self._stage_inbound(
            inbound,
            "evt-bad-2",
            "a.bin",
            NAS_BYTES,
            digest=hashlib.sha256(NGAP_BYTES).hexdigest(),
        )
        code = self._rejected_code(
            process,
            self._ingress_payload(
                event_id="evt-bad-2", event_type=CREATE_EVENT, artifacts=[wrong_digest]
            ),
        )
        self.assertEqual(PluginArtifactCode.DIGEST_MISMATCH, code)

    def test_duplicate_slot_fails_closed(self) -> None:
        store, staging, inbound = self._artifact_channel()
        process = self._process(staging=staging, store=store)
        descriptors = [
            self._stage_inbound(inbound, "evt-bad", "a.bin", NAS_BYTES),
            self._stage_inbound(inbound, "evt-bad", "b.bin", NAS_BYTES),
        ]
        code = self._rejected_code(
            process,
            self._ingress_payload(
                event_id="evt-bad", event_type=CREATE_EVENT, artifacts=descriptors
            ),
        )
        self.assertEqual(PluginArtifactCode.DUPLICATE_SLOT, code)

    def test_required_input_slot_missing_fails_closed(self) -> None:
        store, staging, inbound = self._artifact_channel()
        process = self._process(staging=staging, store=store)
        # Update declares ``n1.request`` required; only ``n2.request`` is staged.
        descriptor = self._stage_inbound(
            inbound,
            "evt-upd",
            "n2.bin",
            NGAP_BYTES,
            slot="n2.request",
            media_type=NGAP_MEDIA,
        )
        code = self._rejected_code(
            process,
            self._ingress_payload(
                event_id="evt-upd",
                event_type=UPDATE_EVENT,
                artifacts=[descriptor],
            ),
        )
        self.assertEqual(PluginArtifactCode.REQUIRED_MISSING, code)

    def test_artifact_store_rejection_fails_closed(self) -> None:
        store, staging, inbound = self._artifact_channel(
            store_limits=ArtifactLimits(
                max_artifact_bytes=4, max_aggregate_bytes=4
            )
        )
        process = self._process(staging=staging, store=store)
        descriptor = self._stage_inbound(
            inbound, "evt-bad", "n1.bin", NAS_BYTES
        )
        code = self._rejected_code(
            process,
            self._ingress_payload(
                event_id="evt-bad", event_type=CREATE_EVENT, artifacts=[descriptor]
            ),
        )
        self.assertEqual(PluginArtifactCode.STORE_REJECTED, code)
        self.assertEqual(0, store.stats()["artifacts"])

    def test_artifact_staging_not_configured_fails_closed(self) -> None:
        process = self._process(staging=None, store=None)
        descriptor = {
            "slot": "n1.request",
            "mediaType": NAS_MEDIA,
            "stagingPath": "event-evt-bad/n1.bin",
            "byteLength": len(NAS_BYTES),
        }
        code = self._rejected_code(
            process,
            self._ingress_payload(
                event_id="evt-bad", event_type=CREATE_EVENT, artifacts=[descriptor]
            ),
        )
        self.assertEqual(PluginArtifactCode.CHANNEL_NOT_CONFIGURED, code)
        record = process.ingress_records[-1]
        self.assertIsNone(record.event)
        self.assertFalse(record.host_called)

    def test_unknown_descriptor_field_fails_closed(self) -> None:
        store, staging, inbound = self._artifact_channel()
        process = self._process(staging=staging, store=store)
        descriptor = self._stage_inbound(
            inbound, "evt-bad", "n1.bin", NAS_BYTES, extra={"rawBytes": "AA=="}
        )
        code = self._rejected_code(
            process,
            self._ingress_payload(
                event_id="evt-bad", event_type=CREATE_EVENT, artifacts=[descriptor]
            ),
        )
        self.assertEqual(PluginArtifactCode.DESCRIPTOR_INVALID, code)


# ---------------------------------------------------------------------------
# Outbound delivery staging: Host bytes -> plugin outboundDirectory descriptors
# ---------------------------------------------------------------------------


class _OutboundArtifactTests(_HostTests):
    def test_host_bytes_are_staged_under_a_unique_name_and_described(self) -> None:
        _store, staging, _inbound = self._artifact_channel()
        process = self._process(staging=staging, store=None)
        descriptors, paths = process.stage_outbound_artifacts(
            CREATE_EVENT,
            (
                DeliveryArtifact("n1.response", NAS_MEDIA, NAS_BYTES),
                DeliveryArtifact("n2.response", NGAP_MEDIA, NGAP_BYTES),
            ),
        )
        self.addCleanup(process._discard_outbound, paths)
        self.assertEqual(2, len(descriptors))
        self.assertEqual(2, len(paths))
        outbound_root = Path(staging.outbound_directory).resolve()
        self.assertEqual(
            ["n1.response", "n2.response"],
            [descriptor["slot"] for descriptor in descriptors],
        )
        seen_names: set[str] = set()
        for descriptor, path in zip(descriptors, paths):
            self.assertNotIn("/", descriptor["stagingPath"])
            self.assertNotIn("\\", descriptor["stagingPath"])
            self.assertTrue(descriptor["stagingPath"].endswith(".bin"))
            self.assertNotIn(descriptor["stagingPath"], seen_names)
            seen_names.add(descriptor["stagingPath"])
            # Compare resolved parents: Windows may hand back an 8.3 short\n            # name (e.g. RUNNER~1) for the temp root while the staging root was\n            # built from the unexpanded path.\n            self.assertEqual(path.parent.resolve(), outbound_root.resolve())
            self.assertEqual(str(path.name), descriptor["stagingPath"])
            self.assertEqual(
                int(descriptor["byteLength"]), len(path.read_bytes())
            )
        process._discard_outbound(paths)
        self.assertEqual([], list(outbound_root.iterdir()))

    def test_dispatch_payload_carries_descriptors_and_cleans_the_files(self) -> None:
        _store, staging, _inbound = self._artifact_channel()
        process = self._process(staging=staging, store=None)
        captured: dict = {}

        def fake_send(pending, message_type, payload):  # noqa: ANN001
            captured["payload"] = payload
            captured["files_at_send"] = list(
                Path(staging.outbound_directory).iterdir()
            )
            pending.future.set_result(
                DeliveryOutcome(
                    delivery_id="d-1",
                    response_obligation_id="o-1",
                    status="delivered",
                    status_code=201,
                )
            )

        with mock.patch.object(process, "_send_request", side_effect=fake_send):
            outcome = process.dispatch_delivery(
                delivery_id="d-1",
                response_obligation_id="o-1",
                response_channel_id="ch-1",
                event_type=CREATE_EVENT,
                body={"statusCode": 201},
                status_code=201,
                headers={},
                timeout=1.0,
                artifacts=(DeliveryArtifact("n1.response", NAS_MEDIA, NAS_BYTES),),
            )
        self.assertEqual("delivered", outcome.status)
        payload = captured["payload"]
        self.assertEqual(1, len(payload["artifacts"]))
        descriptor = payload["artifacts"][0]
        self.assertEqual("n1.response", descriptor["slot"])
        self.assertEqual(NAS_MEDIA, descriptor["mediaType"])
        self.assertEqual(len(NAS_BYTES), descriptor["byteLength"])
        self.assertEqual(1, len(captured["files_at_send"]))
        # F05 §9.5: staged outbound files are removed after the terminal.
        self.assertEqual([], list(Path(staging.outbound_directory).iterdir()))

    def test_body_only_dispatch_keeps_the_empty_artifacts_frame(self) -> None:
        _store, staging, _inbound = self._artifact_channel()
        process = self._process(staging=staging, store=None)
        captured: dict = {}

        def fake_send(pending, message_type, payload):  # noqa: ANN001
            captured["payload"] = payload
            pending.future.set_result(
                DeliveryOutcome(
                    delivery_id="d-2",
                    response_obligation_id="o-2",
                    status="delivered",
                    status_code=200,
                )
            )

        with mock.patch.object(process, "_send_request", side_effect=fake_send):
            process.dispatch_delivery(
                delivery_id="d-2",
                response_obligation_id="o-2",
                response_channel_id="ch-2",
                event_type=CREATE_EVENT,
                body={"statusCode": 200},
                status_code=200,
                headers={},
                timeout=1.0,
            )
        self.assertEqual([], captured["payload"]["artifacts"])
        self.assertEqual([], list(Path(staging.outbound_directory).iterdir()))

    def test_undeclared_and_mismatched_outbound_slots_fail_closed(self) -> None:
        _store, staging, _inbound = self._artifact_channel()
        process = self._process(staging=staging, store=None)
        with self.assertRaises(Exception) as undeclared:
            process.stage_outbound_artifacts(
                CREATE_EVENT,
                (DeliveryArtifact("n9.response", NAS_MEDIA, NAS_BYTES),),
            )
        self.assertEqual(
            PluginArtifactCode.SLOT_UNDECLARED,
            getattr(undeclared.exception, "code", None),
        )
        with self.assertRaises(Exception) as mismatch:
            process.stage_outbound_artifacts(
                CREATE_EVENT,
                (DeliveryArtifact("n1.response", NGAP_MEDIA, NAS_BYTES),),
            )
        self.assertEqual(
            PluginArtifactCode.MEDIA_TYPE_MISMATCH,
            getattr(mismatch.exception, "code", None),
        )
        with self.assertRaises(Exception) as duplicate:
            process.stage_outbound_artifacts(
                CREATE_EVENT,
                (
                    DeliveryArtifact("n1.response", NAS_MEDIA, NAS_BYTES),
                    DeliveryArtifact("n1.response", NAS_MEDIA, NAS_BYTES),
                ),
            )
        self.assertEqual(
            PluginArtifactCode.DUPLICATE_SLOT,
            getattr(duplicate.exception, "code", None),
        )

    def test_outbound_size_quota_fails_closed(self) -> None:
        _store, staging, _inbound = self._artifact_channel(
            limits=ArtifactLimits(max_artifact_bytes=4, max_aggregate_bytes=8)
        )
        process = self._process(staging=staging, store=None)
        with self.assertRaises(Exception) as quota:
            process.stage_outbound_artifacts(
                CREATE_EVENT,
                (DeliveryArtifact("n1.response", NAS_MEDIA, NAS_BYTES),),
            )
        self.assertEqual(
            PluginArtifactCode.QUOTA_EXCEEDED,
            getattr(quota.exception, "code", None),
        )

    def test_required_output_slot_missing_fails_closed(self) -> None:
        _store, staging, _inbound = self._artifact_channel()
        process = self._process(
            staging=staging, store=None, required_output=True
        )
        with self.assertRaises(Exception) as missing:
            process.stage_outbound_artifacts(
                CREATE_EVENT,
                (DeliveryArtifact("n2.response", NGAP_MEDIA, NGAP_BYTES),),
            )
        self.assertEqual(
            PluginArtifactCode.REQUIRED_MISSING,
            getattr(missing.exception, "code", None),
        )

    def test_outbound_write_failure_fails_closed(self) -> None:
        _store, staging, _inbound = self._artifact_channel()
        process = self._process(staging=staging, store=None)
        with mock.patch(
            "ca_agent_next.plugins.manager.os.open", side_effect=OSError("denied")
        ):
            with self.assertRaises(Exception) as failed:
                process.stage_outbound_artifacts(
                    CREATE_EVENT,
                    (DeliveryArtifact("n1.response", NAS_MEDIA, NAS_BYTES),),
                )
        self.assertEqual(
            PluginArtifactCode.WRITE_FAILED,
            getattr(failed.exception, "code", None),
        )
        self.assertEqual([], list(Path(staging.outbound_directory).iterdir()))

    def test_delivery_transport_stages_artifacts_through_the_manager(self) -> None:
        class _FakeManager:
            supports_outbound_artifact_staging = True

            def __init__(self) -> None:
                self.calls: list[dict] = []

            def dispatch_delivery(self, plugin_id, **kwargs):  # noqa: ANN001
                self.calls.append({"plugin_id": plugin_id, **kwargs})
                return DeliveryOutcome(
                    delivery_id=kwargs.get("delivery_id") or "d",
                    response_obligation_id=kwargs["response_obligation_id"],
                    status="delivered",
                    status_code=kwargs["status_code"],
                )

        manager = _FakeManager()
        transport = PluginManagerDeliveryTransport(manager, PLUGIN_ID)
        pending = PendingDelivery(
            response_obligation_id="o-3",
            response_channel_id="ch-3",
            event_type=CREATE_EVENT,
            run_id="run-3",
            status_code=201,
            body={"statusCode": 201},
            artifacts=(ResponseArtifact("n1.response", NAS_MEDIA, NAS_BYTES),),
            delivery_id="d-3",
        )
        result = transport.dispatch(pending)
        self.assertEqual("delivered", result.status)
        call = manager.calls[0]
        artifacts = call["artifacts"]
        self.assertEqual(1, len(artifacts))
        self.assertIsInstance(artifacts[0], DeliveryArtifact)
        self.assertEqual("n1.response", artifacts[0].slot)
        self.assertEqual(NAS_BYTES, artifacts[0].data)
        # Body-only obligations keep the old call shape (no artifact staging).
        transport.dispatch(
            PendingDelivery(
                response_obligation_id="o-4",
                response_channel_id="ch-4",
                event_type=CREATE_EVENT,
                run_id="run-4",
                status_code=200,
                body={"statusCode": 200},
            )
        )
        self.assertEqual((), manager.calls[1]["artifacts"])


# ---------------------------------------------------------------------------
# Continuation correlation: the same Run is resumed, never re-selected
# ---------------------------------------------------------------------------


class _ContinuationTests(_HostTests):
    def _waiting_composition(
        self, *, policy: _Policy | None = None
    ) -> tuple[_Composed, PluginProcess, _DelegatingCaptureHost, Path, ArtifactStore]:
        store, staging, inbound = self._artifact_channel()
        composed = self._compose(
            continuation_event_types=(CONTINUATION_EVENT,),
            artifact_store=store,
            policy=policy,
        )
        # The real AgentHost is the Manager's Host, so every ingress Event runs
        # the product path exactly once; the delegating capture only observes the
        # hand-off (the ingress Invocation is sealed right after it returns).
        capture = _DelegatingCaptureHost(composed.host, store)
        process = self._process(staging=staging, store=store, host=capture)
        self._send_waiting_update(
            process=process,
            inbound=inbound,
            event_id="evt-update-1",
            external_request_id="corr-1",
        )
        waiting_result = capture.results[-1]
        self.assertEqual(
            AgentHostResultKind.WAITING, waiting_result.proposal.kind
        )
        self.assertEqual((), composed.host.executions)
        self.assertEqual([], composed.driver.calls)
        self.assertEqual(1, len(composed.host.waiting_run_ids))
        return composed, process, capture, inbound, store

    def _send_waiting_update(
        self,
        *,
        process: PluginProcess,
        inbound: Path,
        event_id: str,
        external_request_id: str,
    ) -> None:
        descriptor = self._stage_inbound(
            inbound, event_id, "n1.bin", NAS_BYTES
        )
        process._on_ingress(
            self._frame(
                self._ingress_payload(
                    event_id=event_id,
                    event_type=UPDATE_EVENT,
                    external_request_id=external_request_id,
                    artifacts=[descriptor],
                ),
                message_id="m-" + event_id,
            )
        )

    def _send_continuation(
        self,
        *,
        process: PluginProcess,
        inbound: Path,
        event_id: str,
        external_request_id: str = "corr-1",
        payload: dict | None = None,
    ) -> None:
        artifacts = [
            self._stage_inbound(
                inbound,
                event_id,
                "n1.bin",
                NAS_BYTES,
                slot="n1.confirmation",
            ),
            self._stage_inbound(
                inbound,
                event_id,
                "n2.bin",
                NGAP_BYTES,
                slot="n2.confirmation",
                media_type=NGAP_MEDIA,
            ),
        ]
        process._on_ingress(
            self._frame(
                self._ingress_payload(
                    event_id=event_id,
                    event_type=CONTINUATION_EVENT,
                    external_request_id=external_request_id,
                    response_channel_id="ch-cont-1",
                    payload=CONTINUATION_PAYLOAD if payload is None else payload,
                    artifacts=artifacts,
                ),
                message_id="m-" + event_id,
            )
        )

    def test_continuation_resumes_the_same_run_with_its_artifact_refs(self) -> None:
        composed, process, capture, inbound, store = self._waiting_composition()
        waiting_run_id = composed.host.waiting_run_ids[0]
        selection_before = len(composed.selection.requests)
        # P2-5: the original Event's inbound bytes are released at hand-off.
        self.assertEqual(0, store.stats()["artifacts"])
        self.assertEqual(0, store.stats()["invocations"])
        self._send_continuation(
            process=process,
            inbound=inbound,
            event_id="evt-cont-1",
        )
        result = capture.results[-1]

        # Same Run, same Skill: no second Run and no re-selection.
        self.assertEqual(AgentHostResultKind.SUCCEEDED, result.proposal.kind)
        self.assertEqual(1, len(composed.host.executions))
        execution = composed.host.executions[0]
        self.assertEqual(waiting_run_id, execution.run.run_id)
        self.assertEqual(SKILL_ID, execution.run.skill_id)
        self.assertEqual(selection_before, len(composed.selection.requests))
        self.assertEqual(
            waiting_run_id, composed.host.last_execution.run.run_id
        )
        self.assertEqual((), composed.host.waiting_run_ids)

        # Exactly one Procedure observation dispatch and one response obligation
        # on the continuation's own channel.
        self.assertEqual(1, len(composed.driver.calls))
        deliveries = composed.host.pending_deliveries()
        self.assertEqual(1, len(deliveries))
        self.assertEqual("ch-cont-1", deliveries[0].response_channel_id)
        self.assertEqual(waiting_run_id, deliveries[0].run_id)

        # The continuation's verified N1/N2 refs (not bytes, not paths) reached
        # the deployment plan as real Host input bindings.
        planned_type, planned_refs = composed.policy.planned_artifacts[-1]
        self.assertEqual(CONTINUATION_EVENT, planned_type)
        self.assertEqual(2, len(planned_refs))
        observed_type, observed_bindings = capture.observed_bindings[-1]
        self.assertEqual(CONTINUATION_EVENT, observed_type)
        self.assertEqual(
            {
                "n1.confirmation": NAS_MEDIA,
                "n2.confirmation": NGAP_MEDIA,
            },
            {slot: media for slot, media, _direction in observed_bindings if slot},
        )
        for slot, _media, direction in observed_bindings:
            self.assertIsNotNone(slot)
            self.assertEqual("input", direction)

        # P2-5 continuation lifecycle: the refs were readable exactly during the
        # hand-off, then released on the terminal Run.
        self.assertEqual(0, store.stats()["artifacts"])
        self.assertEqual(0, store.stats()["invocations"])
        for ref in planned_refs:
            self.assertIsNone(store.binding(ref))

    def test_continuation_after_a_terminal_run_is_rejected_as_ended(self) -> None:
        composed, process, capture, inbound, _store = self._waiting_composition()
        self._send_continuation(
            process=process,
            inbound=inbound,
            event_id="evt-cont-1",
        )
        self.assertEqual(
            AgentHostResultKind.SUCCEEDED, capture.results[-1].proposal.kind
        )

        self._send_continuation(
            process=process,
            inbound=inbound,
            event_id="evt-cont-2",
            payload={**CONTINUATION_PAYLOAD, "request": {"later": True}},
        )
        caught = capture.errors[-1]
        self.assertIsInstance(caught, AgentHostError)
        self.assertEqual(
            AgentHostCode.CONTINUATION_REJECTED,
            caught.diagnostic_code,
        )
        self.assertEqual(
            "RESOLVER_CONTINUATION_RUN_ENDED", caught.resolver_code
        )
        self.assertEqual(1, len(composed.host.executions))

    def test_continuation_for_a_non_waiting_run_fails_closed(self) -> None:
        class _RefusingPolicy(_Policy):
            def plan(self, **kwargs: object) -> RunPlan:
                raise RuntimeError("no deployment plan for this Event")

        store, _staging, _inbound = self._artifact_channel()
        composed = self._compose(
            continuation_event_types=(CONTINUATION_EVENT,),
            artifact_store=store,
            policy=_RefusingPolicy(),
        )
        create_event = self._event(
            event_id="evt-create-x",
            event_type=CREATE_EVENT,
            external_request_id="corr-x",
            response_channel_id="ch-x",
        )
        with self.assertRaises(AgentHostError):
            composed.host.handle_event(create_event)
        continuation = self._event(
            event_id="evt-cont-x",
            event_type=CONTINUATION_EVENT,
            external_request_id="corr-x",
            response_channel_id="ch-x",
            payload=CONTINUATION_PAYLOAD,
        )
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(continuation)
        self.assertEqual(
            "RESOLVER_CONTINUATION_NOT_WAITING",
            caught.exception.resolver_code,
        )

    def test_continuation_identity_mismatch_surfaces_the_resolver_code(self) -> None:
        composed, process, capture, inbound, _store = self._waiting_composition()
        original = composed.host._continuation_request  # noqa: SLF001

        def forged(event, snapshot):  # noqa: ANN001
            return dataclasses.replace(
                original(event, snapshot), node_position="forged-node"
            )

        with mock.patch.object(
            composed.host, "_continuation_request", side_effect=forged
        ):
            self._send_continuation(
                process=process,
                inbound=inbound,
                event_id="evt-cont-forged",
            )
        caught = capture.errors[-1]
        self.assertIsInstance(caught, AgentHostError)
        self.assertEqual(
            "RESOLVER_CONTINUATION_IDENTITY_MISMATCH",
            caught.resolver_code,
        )
        self.assertEqual((), composed.host.executions)
        # A rejected continuation does not consume the Wait: the Run is still
        # resumable by a correct message.
        self.assertEqual(1, len(composed.host.waiting_run_ids))

    def test_late_continuation_after_a_consumed_wait_fails_closed(self) -> None:
        composed, process, capture, inbound, _store = self._waiting_composition(
            policy=_FailingContinuationPolicy()
        )
        self._send_continuation(
            process=process,
            inbound=inbound,
            event_id="evt-cont-1",
        )
        first_error = capture.errors[-1]
        self.assertIsInstance(first_error, AgentHostError)
        self.assertEqual(
            AgentHostCode.RUN_PLAN_INVALID, first_error.diagnostic_code
        )
        # P2-4: the Resolver consumed the Wait but the Run did not end; the Host
        # still releases the waiting entry on this post-resolver failure so it
        # cannot be retained forever.
        self.assertEqual((), composed.host.waiting_run_ids)
        # A *new* late message still fails closed. The Host no longer holds the
        # snapshot it would need to prove staleness, so the Resolver reports the
        # identity mismatch instead of STALE; no Run is woken either way.
        self._send_continuation(
            process=process,
            inbound=inbound,
            event_id="evt-cont-late",
        )
        caught = capture.errors[-1]
        self.assertIsInstance(caught, AgentHostError)
        self.assertEqual(
            "RESOLVER_CONTINUATION_IDENTITY_MISMATCH", caught.resolver_code
        )

    def test_waiting_run_cap_bounds_the_host_index(self) -> None:
        composed, process, capture, inbound, store = self._waiting_composition()
        with mock.patch.object(host_ingress_module, "_MAX_WAITING_RUNS", 2):
            self._send_waiting_update(
                process=process,
                inbound=inbound,
                event_id="evt-update-2",
                external_request_id="corr-2",
            )
            self.assertEqual(
                AgentHostResultKind.WAITING, capture.results[-1].proposal.kind
            )
            self.assertEqual(2, len(composed.host.waiting_run_ids))
            self._send_waiting_update(
                process=process,
                inbound=inbound,
                event_id="evt-update-3",
                external_request_id="corr-3",
            )
        error = capture.errors[-1]
        self.assertIsInstance(error, AgentHostError)
        self.assertEqual(
            AgentHostCode.WAITING_RUNS_EXHAUSTED, error.diagnostic_code
        )
        self.assertEqual("rejected", process.ingress_records[-1].disposition)
        self.assertEqual(2, len(composed.host.waiting_run_ids))
        # The refused Event's imported bytes were released as well (P2-5).
        self.assertEqual(0, store.stats()["artifacts"])
        self.assertEqual(0, store.stats()["invocations"])

    def test_expired_waiting_run_is_dropped_and_late_continuation_ends(self) -> None:
        composed, process, capture, inbound, _store = self._waiting_composition()
        with mock.patch.object(
            host_ingress_module, "_WAITING_RUN_TTL_SECONDS", -1.0
        ):
            self._send_continuation(
                process=process,
                inbound=inbound,
                event_id="evt-cont-expired",
            )
        error = capture.errors[-1]
        self.assertIsInstance(error, AgentHostError)
        # The Resolver Run is ended when its waiting entry expires, so the late
        # continuation gets the stable ended code instead of waking the Run.
        self.assertEqual("RESOLVER_CONTINUATION_RUN_ENDED", error.resolver_code)
        self.assertEqual((), composed.host.waiting_run_ids)
        self.assertEqual((), composed.host.executions)

    def test_evicted_continuation_receipt_fails_closed_instead_of_a_wrong_replay(
        self,
    ) -> None:
        composed, process, capture, inbound, _store = self._waiting_composition()
        with mock.patch.object(
            host_ingress_module, "_MAX_CONTINUATION_RECEIPTS", 1
        ):
            self._send_continuation(
                process=process,
                inbound=inbound,
                event_id="evt-cont-1",
            )
            self.assertEqual(
                AgentHostResultKind.SUCCEEDED, capture.results[-1].proposal.kind
            )
            self._send_waiting_update(
                process=process,
                inbound=inbound,
                event_id="evt-update-2",
                external_request_id="corr-2",
            )
            self.assertEqual(
                AgentHostResultKind.WAITING, capture.results[-1].proposal.kind
            )
            self._send_continuation(
                process=process,
                inbound=inbound,
                event_id="evt-cont-2",
                external_request_id="corr-2",
            )
            self.assertEqual(
                AgentHostResultKind.SUCCEEDED, capture.results[-1].proposal.kind
            )
            # The second accepted receipt evicted the first from the bounded
            # cache; both windows stay bounded.
            self.assertEqual(1, len(composed.host._continuation_requests))
            self.assertEqual(
                1, len(composed.host._evicted_continuation_receipts)
            )
        executions = len(composed.host.executions)
        # A replay of the evicted message must fail closed: after eviction the
        # Host cannot rebuild the exact accepted facts, and a rebuilt request
        # would make the Resolver report a misleading conflict.
        replay = self._event(
            event_id="evt-cont-1",
            event_type=CONTINUATION_EVENT,
            external_request_id="corr-1",
            response_channel_id="ch-cont-1",
            payload=CONTINUATION_PAYLOAD,
            artifact_refs=(),
        )
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(replay)
        self.assertEqual(
            AgentHostCode.CONTINUATION_RECEIPT_EXPIRED,
            caught.exception.diagnostic_code,
        )
        self.assertEqual(executions, len(composed.host.executions))

    def test_duplicate_continuation_replays_and_conflict_is_rejected(self) -> None:
        composed, _process, _capture, _inbound, store = self._waiting_composition()
        # Drive the Host directly here: the Manager would legitimately dedupe the
        # replayed ingress.message before the Host could demonstrate replay.
        refs = self._input_refs(
            store,
            {
                "n1.confirmation": (NAS_MEDIA, NAS_BYTES),
                "n2.confirmation": (NGAP_MEDIA, NGAP_BYTES),
            },
        )
        continuation = self._event(
            event_id="evt-cont-dup",
            event_type=CONTINUATION_EVENT,
            external_request_id="corr-1",
            response_channel_id="ch-cont-1",
            payload=CONTINUATION_PAYLOAD,
            artifact_refs=refs,
        )
        first_result = composed.host.handle_event(continuation)
        driver_calls = len(composed.driver.calls)

        replay_result = composed.host.handle_event(continuation)
        self.assertEqual(first_result, replay_result)
        self.assertEqual(1, len(composed.host.executions))
        self.assertEqual(driver_calls, len(composed.driver.calls))

        # Same message id, different normalized content: the Resolver already
        # accepted that id, so it rejects the conflict with its own code.
        conflicting = dataclasses.replace(
            continuation,
            payload={
                **CONTINUATION_PAYLOAD,
                "request": {"different": True},
            },
        )
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(conflicting)
        self.assertEqual(
            "RESOLVER_CONTINUATION_MESSAGE_CONFLICT",
            caught.exception.resolver_code,
        )


class HostObservationMaterialTests(_HostTests):
    """SR-010 M2 gap 1: a READ receives its Host-private material at dispatch."""

    def _material_binding(self, *, required: bool = True) -> ObservationMaterialBinding:
        return ObservationMaterialBinding(
            source_slot="n1.request",
            slot="n1Message",
            media_type=NAS_MEDIA,
            required=required,
        )

    def _compose_material_host(self, store, *, required: bool = True) -> _Composed:
        return self._compose(
            procedure=MATERIAL_OBSERVATION_PROCEDURE,
            artifact_store=store,
            observation_materials={
                "urn:example:observe": (self._material_binding(required=required),)
            },
        )

    def test_read_dispatches_with_the_store_backed_material(self) -> None:
        store, _staging, _inbound = self._artifact_channel()
        refs = self._input_refs(
            store, {"n1.request": (NAS_MEDIA, NAS_BYTES)}
        )
        composed = self._compose_material_host(store)
        result = composed.host.handle_event(self._event(artifact_refs=refs))
        self.assertEqual(AgentHostResultKind.SUCCEEDED, result.proposal.kind)
        self.assertEqual(1, len(composed.driver.calls))
        dispatch = composed.driver.calls[0]
        material = ArtifactInput(
            slot="n1Message",
            media_type=NAS_MEDIA,
            data=NAS_BYTES,
            source_artifact_ref=refs[0],
        )
        self.assertEqual((material,), dispatch["artifactInputs"])

    def test_missing_required_material_fails_closed_before_dispatch(self) -> None:
        store, _staging, _inbound = self._artifact_channel()
        composed = self._compose_material_host(store)
        result = composed.host.handle_event(self._event(artifact_refs=()))
        self.assertEqual(AgentHostResultKind.REJECTED, result.proposal.kind)
        self.assertEqual(
            "RUNNER_OBSERVATION_MATERIAL_MISSING", result.proposal.payload["code"]
        )
        self.assertEqual([], composed.driver.calls)

    def test_optional_absent_material_ignores_the_read(self) -> None:
        store, _staging, _inbound = self._artifact_channel()
        composed = self._compose_material_host(store, required=False)
        result = composed.host.handle_event(self._event(artifact_refs=()))
        self.assertEqual(AgentHostResultKind.SUCCEEDED, result.proposal.kind)
        self.assertIsNone(composed.driver.calls[0]["artifactInputs"])

    def test_material_declaration_requires_the_host_artifact_store(self) -> None:
        with self.assertRaises(ValueError):
            self._compose(
                procedure=MATERIAL_OBSERVATION_PROCEDURE,
                observation_materials={
                    "urn:example:observe": (self._material_binding(),)
                },
            )

    def test_malformed_material_declaration_is_refused(self) -> None:
        store, _staging, _inbound = self._artifact_channel()
        with self.assertRaises(ValueError):
            self._compose(
                procedure=MATERIAL_OBSERVATION_PROCEDURE,
                artifact_store=store,
                observation_materials={
                    "urn:example:observe": (object(),),
                },
            )


class MutationWaitContinuationTests(_HostTests):
    """SR-010 M2 gap 2: a parked MUTATION waits and its continuation resumes it."""

    def _parked_composition(self) -> tuple[_Composed, _ParkedPolicy]:
        policy = _ParkedPolicy(
            response=RunResponse(
                status_code=201,
                body={"statusCode": 201, "runId": "parked"},
                headers={"Location": "/sm-contexts/1"},
            )
        )
        composed = self._compose(
            procedure=MUTATION_PROCEDURE,
            policy=policy,
            continuation_event_types=(CONTINUATION_EVENT,),
            mutation_continuation_event_types={CREATE_EVENT: CONTINUATION_EVENT},
        )
        return composed, policy

    def _park(self, composed: _Composed) -> tuple[str, object]:
        result = composed.host.handle_event(self._event())
        self.assertEqual(AgentHostResultKind.WAITING, result.proposal.kind)
        self.assertEqual(AgentHostRunStatus.WAITING, result.proposal.payload["status"])
        self.assertEqual(1, len(composed.host.waiting_run_ids))
        self.assertEqual(1, len(composed.driver.calls))
        self.assertEqual(1, len(composed.host.executions))
        self.assertEqual(
            AgentHostRunStatus.WAITING, composed.host.executions[0].status
        )
        entry = composed.host._journal.lookup("host-orig-1")
        self.assertIsNotNone(entry)
        # The journal entry stays at the ATTEMPTED phase: no terminal commit.
        self.assertEqual("attempted", entry.dispatch_phase)
        return composed.host.waiting_run_ids[0], result

    def _continuation(self, **overrides) -> Event:
        defaults = dict(
            event_id="evt-cont-1",
            event_type=CONTINUATION_EVENT,
            external_request_id="req-1",
            response_channel_id="ch-cont-1",
        )
        defaults.update(overrides)
        return self._event(**defaults)

    def test_parked_mutation_moves_the_run_to_waiting_not_failed(self) -> None:
        composed, _policy = self._parked_composition()
        self._park(composed)
        # No terminal classification, no delivery, no second Run.
        self.assertEqual(tuple(), composed.host.pending_deliveries())
        self.assertEqual(1, len(composed.host.executions))

    def test_continuation_resumes_the_same_run_and_commits_the_receipt(self) -> None:
        composed, policy = self._parked_composition()
        run_id, _result = self._park(composed)
        step = composed.host.executions[0].terminal.cursor.parked
        self.assertEqual("host-orig-1", step.original_invocation_id)

        policy.parked.phase = "TERMINAL"
        policy.parked.state = "COMMITTED"
        resumed = composed.host.handle_event(self._continuation())

        self.assertEqual(AgentHostResultKind.SUCCEEDED, resumed.proposal.kind)
        self.assertEqual((), composed.host.waiting_run_ids)
        execution = composed.host.executions[0]
        self.assertEqual(run_id, execution.run.run_id)
        self.assertEqual(AgentHostRunStatus.SUCCEEDED, execution.status)
        self.assertEqual(1, len(composed.host.executions))
        # Replay-safe: exactly one dispatch and one journal entry.
        self.assertEqual(1, len(composed.driver.calls))
        entries = dict(getattr(composed.host._journal, "_entries", {}))
        self.assertEqual(1, len(entries))
        # The Owner outcome was re-read for the parked invocation.
        self.assertEqual(
            ["host-orig-1", "host-orig-1"], policy.parked.fetches
        )
        deliveries = composed.host.pending_deliveries()
        self.assertEqual(1, len(deliveries))
        self.assertEqual("ch-cont-1", deliveries[0].response_channel_id)

        # A replay of the same continuation is idempotent: same recorded result,
        # no second dispatch and no second journal entry.
        replay = composed.host.handle_event(self._continuation())
        self.assertEqual(resumed, replay)
        self.assertEqual(1, len(composed.driver.calls))
        self.assertEqual(1, len(dict(getattr(composed.host._journal, "_entries", {}))))
        self.assertEqual(1, len(composed.host.pending_deliveries()))

    def test_continuation_evidence_still_parked_fails_closed(self) -> None:
        composed, _policy = self._parked_composition()
        self._park(composed)
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(self._continuation())
        self.assertEqual(
            AgentHostCode.MUTATION_WAIT_CONTINUATION_UNRESOLVED,
            caught.exception.diagnostic_code,
        )
        self.assertEqual((), composed.host.waiting_run_ids)
        self.assertEqual(1, len(composed.driver.calls))

    def test_continuation_without_owner_evidence_fails_closed(self) -> None:
        composed, policy = self._parked_composition()
        self._park(composed)
        policy.parked.return_none = True
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(self._continuation())
        self.assertEqual(
            AgentHostCode.MUTATION_WAIT_EVIDENCE_MISSING,
            caught.exception.diagnostic_code,
        )
        self.assertEqual((), composed.host.waiting_run_ids)
        self.assertEqual(1, len(composed.driver.calls))

    def test_continuation_with_not_committed_owner_outcome_fails_closed(self) -> None:
        composed, policy = self._parked_composition()
        self._park(composed)
        policy.parked.phase = "TERMINAL"
        policy.parked.state = "NOT_COMMITTED"
        result = composed.host.handle_event(self._continuation())
        self.assertEqual(AgentHostResultKind.REJECTED, result.proposal.kind)
        self.assertEqual(
            "RUNNER_MUTATION_NOT_COMMITTED", result.proposal.payload["code"]
        )
        self.assertEqual((), composed.host.waiting_run_ids)
        self.assertEqual(1, len(composed.driver.calls))

    def test_continuation_for_an_unknown_run_still_fails_closed(self) -> None:
        composed, _policy = self._parked_composition()
        self._park(composed)
        with self.assertRaises(AgentHostError) as caught:
            composed.host.handle_event(
                self._continuation(
                    event_id="evt-cont-unknown",
                    external_request_id="corr-unknown",
                )
            )
        self.assertEqual(
            AgentHostCode.CONTINUATION_REJECTED, caught.exception.diagnostic_code
        )
        self.assertEqual(
            "RESOLVER_CONTINUATION_NOT_FOUND", caught.exception.resolver_code
        )

    def test_no_continuation_arrived_fails_closed_on_the_bounded_ttl(self) -> None:
        composed, _policy = self._parked_composition()
        self._park(composed)
        run_id = composed.host.waiting_run_ids[0]
        with mock.patch.object(
            host_ingress_module, "_WAITING_RUN_TTL_SECONDS", -1.0
        ):
            with self.assertRaises(AgentHostError) as caught:
                composed.host.handle_event(self._continuation())
        # The late continuation is isolated as an ended Run...
        self.assertEqual(
            "RESOLVER_CONTINUATION_RUN_ENDED", caught.exception.resolver_code
        )
        # ...and the timeout path recorded its own distinct fail-closed terminal.
        self.assertEqual((), composed.host.waiting_run_ids)
        expired = composed.host.executions[0]
        self.assertEqual(run_id, expired.run.run_id)
        self.assertEqual(AgentHostRunStatus.FAILED, expired.status)
        self.assertEqual(
            AgentHostCode.MUTATION_PARKED_TIMEOUT, expired.code
        )
        self.assertEqual(1, len(composed.driver.calls))

    def test_parked_wait_is_bounded_by_the_existing_cap(self) -> None:
        composed, policy = self._parked_composition()
        with mock.patch.object(host_ingress_module, "_MAX_WAITING_RUNS", 0):
            with self.assertRaises(AgentHostError) as caught:
                composed.host.handle_event(self._event())
        self.assertEqual(
            AgentHostCode.WAITING_RUNS_EXHAUSTED,
            caught.exception.diagnostic_code,
        )
        self.assertEqual((), composed.host.waiting_run_ids)
        # The mutation was dispatched exactly once before the cap refused the
        # wait; the Host did not re-dispatch or claim a commit.
        self.assertEqual(1, len(composed.driver.calls))

    def test_mutation_continuation_link_is_validated_closed(self) -> None:
        with self.assertRaises(ValueError):
            self._compose(
                procedure=MUTATION_PROCEDURE,
                continuation_event_types=(CONTINUATION_EVENT,),
                mutation_continuation_event_types={CREATE_EVENT: "not.declared"},
            )
        with self.assertRaises(ValueError):
            self._compose(
                procedure=MUTATION_PROCEDURE,
                continuation_event_types=(CONTINUATION_EVENT,),
                mutation_continuation_event_types={"not.declared": CONTINUATION_EVENT},
            )


if __name__ == "__main__":
    unittest.main()
