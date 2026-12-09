#!/usr/bin/env python3
"""M2 Host-driven live E2E: real ca-agent-next Host -> real Provider -> real Owner.

What runs (all real, no scripted evidence):

  1. the formal CA-SL 1.6.0 *modify* Compiler /2 artifact is loaded through the
     Host's own path: SkillImporter -> load_compiler2_layout ->
     validate_assurance -> preflight_compiler2_artifact;
  2. the published Provider v1 runtime-bindings sidecar is loaded through
     runtime/provider_bindings.load_runtime_bindings and the Capability binding
     is verified with verify_procedure_bindings;
  3. the Host path is assembled from real components:
     ProcedureRunner -> ActionBoundary -> MutationGateway -> PluginManager ->
     StdioProviderV2Driver spawning the real `ca-client-tools provider serve`
     against the real OpenAMSM SMF (lab started by run-m2-host-owner.sh);
  4. the Owner receipt/commit proof arrives in the REAL Provider mutation
     response and is projected into `ProviderOwnerEvidenceSource` by a thin
     transport adapter (`LiveProviderResponseSource`) that only re-shapes the
     already-received Provider response bytes - it invents no evidence;
  5. the journal entry, gateway code, receipt and independent state are
     asserted and written to the evidence directory.

Two runs are recorded deliberately:

  * `full`: the formal procedure from its formal `start` node. The formal
    `decode_n1` observation needs the Host-owned private N1 artifact input and a
    real N1 5GSM Modify Request, which the QoS-delta Host path does not own; the
    run is expected to fail closed there and the exact blocker is recorded.
  * `mutation`: the same formal procedure document entered at its formal
    `apply_qos_delta` operation node (in-memory entry override only; the artifact
    bytes are untouched). This proves the M2 target: Host -> Provider -> Owner
    COMMITTED receipt through the journal.

The only Host-side adapter is `resolve_procedure_inputs`: PR #217's Runner
passes compiled `operation.arguments` literally, while the formal artifact
declares `inputs.<path>` expressions; this harness materializes exactly those
declared expressions from the verified Run Context (no value is invented) and
records the substitution map as evidence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
from collections.abc import Mapping as _Mapping
from dataclasses import dataclass, field, fields as dataclass_fields, is_dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

import yaml  # noqa: E402

from ca_agent_next.runtime import (  # noqa: E402
    ActionBoundary,
    ActionScope,
    DemoOwnerContext,
    InMemoryInvocationJournal,
    DemoOriginalInvocationIds,
    MutationGatewayCode,
    OwnerIdentity,
    OwnerOutcomeStatus,
    OwnerScope,
    ProviderOwnerEvidenceSource,
    RunnerStatus,
    assemble_demo_path_from_run,
    verify_procedure_bindings,
)
from ca_agent_next.runtime.provider_bindings import (  # noqa: E402
    load_runtime_bindings,
)
from ca_agent_next.skills import ResolverRun, SkillImporter  # noqa: E402
from ca_agent_next.skills._assurance import (  # noqa: E402
    InstalledPackage,
    assurance_digest,
    validate_assurance,
)
from ca_agent_next.skills._assurance_preflight import (  # noqa: E402
    preflight_compiler2_artifact,
)
from ca_agent_next.skills._compiler2_artifact import (  # noqa: E402
    load_compiler2_layout,
)
from ca_agent_next.artifacts import ArtifactInput, ArtifactLimits  # noqa: E402
from ca_agent_next.plugins import (  # noqa: E402
    PluginManager,
    ProviderBindingSpec,
    ProviderLimits,
    ProviderV2Config,
    StdioProviderV2Driver,
)
from ca_agent_next.plugins.provider_v2 import ArtifactSlotSpec  # noqa: E402

ARTIFACTS = REPO / "tests" / "e2e" / "artifacts" / "ca-sl-1.6.0"
FIXTURES = REPO / "tests" / "fixtures"
SIDECAR = Path(os.environ.get("M2_SIDECAR", str(REPO / "tests" / "e2e" / "artifacts" / "provider" / "runtime-bindings-owner160.yaml")))
MANIFEST_SCHEMA = FIXTURES / "compiler2" / "artifact-manifest.schema.json"

MODIFY_ARTIFACT = ARTIFACTS / "modify-pdu-session-mas"
MODIFY_SKILL_ID = "modify-pdu-session-mas"
MODIFY_CAPABILITY = "mas.upn.up.qos.delta"
MODIFY_CALLABLE = "UPN.MODIFY_QOS_DELTA"
MODIFY_BACKEND = "openamsm.smf.mas.upn.modify_qos_delta"
MODIFY_STEP_NODE = "apply_qos_delta"
CODEC_CAPABILITY = "protocol.nas.5gsm.decode"
CODEC_CALLABLE = "ca-client-tools.codec.nas.5gsm.decode"
CODEC_BACKEND = "protocol.nas.5gsm.decode"
NAS_MEDIA = "application/vnd.3gpp.5gnas"
NGAP_MEDIA = "application/vnd.3gpp.ngap"

#: Host-owned N1 private material: the REAL 33-byte 5GSM PDU Session
#: Modification Request the pinned Mock AMF sent for this session, extracted
#: from its wire capture (see tests/e2e/artifacts/n1/PROVENANCE.md). Never
#: synthesized and never a Skill/LLM argument.
N1_PATH = (REPO / "tests" / "e2e" / "artifacts" / "n1" / "modify-request.n1")
N1_EXPECTED_SHA256 = (
    "21c9f0f9338b929a41a1f5bff833f4b022d9d53f8f0a7ddce9edfc0445581f6b"
)

PROVIDER_ID = "ca-client-tools.sbi"
PROVIDER_VERSION = "1.1.0-dev"
PROVIDER_CATALOG_VERSION = "3"
PROVIDER_EXECUTABLE = os.environ.get(
    "M2_PROVIDER_BINARY", "/tmp/provider-live/ca-client-tools"
)

EXPECTED_OWNER_BUILD_IDENTITY = (
    "sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b"
)


# ---------------------------------------------------------------------------
# Host import / Assurance / preflight path
# ---------------------------------------------------------------------------


class PortRuntime:
    """CheckedExprRuntime seam: the Host repo ships no CEL runtime (SR-013 is
    external). It only proves the compiled when program loads; it executes no
    predicate. Used exactly as _art-integration/validation/validate_artifacts.py.
    """

    def __init__(self) -> None:
        self.loads = 0
        self.loaded: list[dict[str, Any]] = []

    def load(self, *, checked_expr: bytes, descriptor_set: bytes,
             declared_types: tuple[str, ...]) -> "PortRuntime":
        if not checked_expr or not descriptor_set:
            raise ValueError("empty checked expression / descriptor set")
        self.loads += 1
        self.loaded.append({
            "checkedSha256": _sha256(checked_expr),
            "descriptorSha256": _sha256(descriptor_set),
            "declaredTypes": list(declared_types),
        })
        return self

    def evaluate(self, event: object, typed_input: object | None = None) -> object:
        return event


def _sha256(data: bytes) -> str:
    import hashlib

    return "sha256:" + hashlib.sha256(data).hexdigest()


def artifact_bytes(artifact_dir: Path) -> tuple[bytes, dict[str, bytes]]:
    manifest = (artifact_dir / "manifest.json").read_bytes()
    files = {
        path.relative_to(artifact_dir).as_posix(): path.read_bytes()
        for path in sorted(artifact_dir.rglob("*"))
        if path.is_file() and path.name != "manifest.json"
    }
    return manifest, files


def mas_installed_package() -> InstalledPackage:
    owner = ARTIFACTS / "installed" / "owner-mas-1.6.0"
    manifest = json.loads((owner / "manifest.json").read_text(encoding="utf-8"))
    catalog = yaml.safe_load((owner / "tool-catalog.yaml").read_text(encoding="utf-8"))
    guarantees = yaml.safe_load(
        (owner / "evidence-guarantees.yaml").read_text(encoding="utf-8"))
    internal = {entry["callable"] for entry in manifest.get("internalOnly", [])}
    callables: set[str] = set()
    schemas: set[str] = set()
    for contract in catalog["spec"]["contracts"]:
        if contract["id"] in internal:
            continue
        callables.add(contract["id"])
        schemas.add(contract["inputSchema"]["$ref"])
        schemas.add(contract["outputSchema"]["$ref"])
    return InstalledPackage(
        dependency_id="mas",
        stable_package_id=manifest["package"]["stableId"],
        version=manifest["package"]["version"],
        publisher_id=manifest["owner"]["id"],
        publisher_kind="owner",
        callable_exports=frozenset(callables),
        schema_exports=frozenset(schemas),
        evidence_exports=frozenset(guarantees),
    )


def package_json_installed(dependency_id: str, path: Path) -> InstalledPackage:
    doc = json.loads(path.read_text(encoding="utf-8"))
    callables = {e["id"] for e in doc["exports"] if e["kind"] == "callable"}
    schemas = {e["id"] for e in doc["exports"] if e["kind"] == "schema"}
    evidence = {e["id"] for e in doc["exports"] if e["kind"] == "evidenceGuarantee"}
    return InstalledPackage(
        dependency_id=dependency_id,
        stable_package_id=doc["packageId"],
        version=doc["version"],
        publisher_id=doc["publisher"]["id"],
        publisher_kind=doc["publisher"]["kind"],
        callable_exports=frozenset(callables),
        schema_exports=frozenset(schemas),
        evidence_exports=frozenset(evidence),
    )


def load_formal_artifact() -> dict[str, Any]:
    official_schema = json.loads(MANIFEST_SCHEMA.read_text(encoding="utf-8"))
    manifest_bytes, output_files = artifact_bytes(MODIFY_ARTIFACT)
    layout = load_compiler2_layout(
        manifest_bytes,
        output_files,
        official_manifest_schema=official_schema,
    )
    tmp = Path(tempfile.mkdtemp(prefix="m2-host-package-"))
    try:
        package_root = tmp / MODIFY_SKILL_ID
        package_root.mkdir()
        shutil.copyfile(
            ARTIFACTS / "skills" / MODIFY_SKILL_ID / "SKILL.md",
            package_root / "SKILL.md",
        )
        candidate = SkillImporter.import_package(package_root)
    finally:
        shutil.rmtree(tmp, True)
    runtime = PortRuntime()
    installed = {
        "mas": mas_installed_package(),
        "provider": package_json_installed(
            "provider", ARTIFACTS / "installed" / "provider-interface-3.0.0" / "package.json"),
        "host-context": package_json_installed(
            "host-context",
            ARTIFACTS / "installed" / "host-context-1.6.0-CANDIDATE" / "package.json"),
    }
    assurance = validate_assurance(
        candidate,
        layout,
        manifest_bytes=manifest_bytes,
        installed_packages=installed,
        when_runtime=runtime,
    )
    # The separate pairing preflight the Host uses before trusting a package.
    preflight = preflight_compiler2_artifact(
        ARTIFACTS / "skills" / MODIFY_SKILL_ID,
        manifest_bytes=manifest_bytes,
        output_files=output_files,
        official_manifest_schema=official_schema,
    )
    procedure_path = layout.skills[MODIFY_SKILL_ID].procedure_path
    procedure_document = json.loads(layout.output_files[procedure_path].decode("utf-8"))
    return {
        "layout": layout,
        "manifest_sha256": _sha256(manifest_bytes),
        "output_digests": {path: _sha256(data) for path, data in output_files.items()},
        "candidate": candidate,
        "assurance": assurance,
        "assurance_digest": assurance_digest(assurance),
        "when_loads": runtime.loads,
        "when_loaded": runtime.loaded,
        "preflight": {
            "skill_id": preflight.skill_id,
            "compiled_capabilities": len(preflight.compiled_skill.capability_bindings),
        },
        "procedure_document": procedure_document,
    }


# ---------------------------------------------------------------------------
# Provider deployment (real process) with a response recorder
# ---------------------------------------------------------------------------


class RecordingProviderDriver(StdioProviderV2Driver):
    """The stock stdio driver plus a recorder of the real frames it received.

    It neither re-sends nor re-shapes anything: it records the exact invocation
    frame the Host emitted and the exact Provider result frame it received, so
    the Owner-evidence adapter below is a projection of real bytes.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.invocations: dict[str, dict[str, Any]] = {}
        self.responses: dict[str, dict[str, Any]] = {}

    def invoke_tool_async(self, callable_id, arguments, *, invocation_id, timeout,
                          host_invocation=None, artifact_inputs=None):
        staged = None
        if artifact_inputs:
            # #221 passes a tuple of ArtifactInput values (Host-owned READ
            # material); record exactly those bytes, never a path or a
            # Plugin-supplied reference.
            staged = {}
            for material in artifact_inputs:
                slot = getattr(material, "slot", None)
                data = getattr(material, "data", b"") or b""
                staged[slot] = {
                    "bytes": len(data),
                    "sha256": _sha256(data),
                    "mediaType": getattr(material, "media_type", None),
                }
        self.invocations[invocation_id] = {
            "callableId": callable_id,
            "arguments": dict(arguments),
            "hostInvocation": dict(host_invocation) if host_invocation else None,
            "hostMaterialStaged": staged,
        }
        return super().invoke_tool_async(
            callable_id,
            arguments,
            invocation_id=invocation_id,
            timeout=timeout,
            host_invocation=host_invocation,
            artifact_inputs=artifact_inputs,
        )

    def _prepare_arguments(self, binding, arguments, invocation_id,
                           artifact_inputs=None):
        # Record the exact Provider-visible arguments AFTER the driver injected
        # the Host artifact reference at the declared slot pointer.
        prepared = super()._prepare_arguments(
            binding, arguments, invocation_id, artifact_inputs)
        record = self.invocations.get(invocation_id)
        if record is not None:
            record["preparedArguments"] = dict(prepared)
        return prepared

    def _outcome_for(self, invocation_id, request_id, future):
        outcome = super()._outcome_for(invocation_id, request_id, future)
        if outcome.result is not None:
            self.responses[invocation_id] = dict(outcome.result)
        return outcome


class LiveProviderResponseSource:
    """Thin transport adapter: recorded real Provider response -> Owner evidence.

    The Provider returns the Owner receipt inline in its mutation observation
    (`result["response"]["observation"]["receipt"]`, receipt contains the Owner
    commit block at `receipt["commit"]`). `ProviderOwnerEvidenceSource` consumes
    `{"observation": {"receipt": ...}, "commit": ...}`. This adapter performs
    only that documented re-shaping of already-received bytes; a missing
    response yields None, which the gateway keeps UNKNOWN.
    """

    def __init__(self, driver: RecordingProviderDriver) -> None:
        self._driver = driver

    def fetch_response(self, original_invocation_id: str) -> object:
        raw = self._driver.responses.get(original_invocation_id)
        if raw is None:
            return None
        response = raw.get("response") if isinstance(raw, dict) else None
        if not isinstance(response, dict):
            return None
        observation = response.get("observation")
        if not isinstance(observation, dict):
            return None
        receipt = observation.get("receipt")
        if not isinstance(receipt, dict):
            return None
        commit = receipt.get("commit")
        return {"observation": {"receipt": receipt}, "commit": commit}


# ---------------------------------------------------------------------------
# Procedure input binding (documented harness adapter) and predicates
# ---------------------------------------------------------------------------


def _resolve_path(context: dict[str, Any], expression: str) -> Any:
    """Resolve `inputs.a.b` against the bound Run Context."""
    assert expression.startswith("inputs."), expression
    current: Any = context["inputs"]
    for part in expression[len("inputs."):].split("."):
        current = current[part]
    return current


def resolve_procedure_inputs(document: dict[str, Any], bound_inputs: dict[str, Any],
                             *, start_node: str | None = None) -> tuple[dict[str, Any], dict[str, str]]:
    """Materialize the artifact's declared `inputs.<path>` argument expressions.

    PR #217's Runner passes compiled `operation.arguments` verbatim; the formal
    artifact declares Host-context expressions instead. This adapter substitutes
    exactly the declared expressions from the verified Run Context and refuses
    (KeyError) if a declared source is absent. Literal arguments are untouched.
    """
    context = {"inputs": dict(bound_inputs)}
    substitutions: dict[str, str] = {}
    resolved = json.loads(json.dumps(document))  # deep copy; never mutate artifact bytes
    for node_id, node in resolved.get("nodes", {}).items():
        for stage_kind, stage in node.items():
            if not isinstance(stage, dict):
                continue
            arguments = stage.get("arguments")
            if not isinstance(arguments, dict):
                continue
            new_arguments = {}
            for name, value in arguments.items():
                if isinstance(value, str) and value.startswith("inputs."):
                    substituted = _resolve_path(context, value)
                    new_arguments[name] = substituted
                    substitutions[f"{node_id}.{stage_kind}.arguments.{name}"] = (
                        f"{value} -> {substituted!r}")
                else:
                    new_arguments[name] = value
            stage["arguments"] = new_arguments
    if start_node is not None:
        resolved["start"] = start_node
    return resolved, substitutions


@dataclass
class RealPredicateEvaluator:
    """Deterministic evaluation of the formal modify predicates from real facts.

    The Host repo ships no CEL runtime (the Assurance `when` seam is external /
    SR-013); the Assurance here is only checked to load. Predicates are
    therefore evaluated by this explicit, value-based evaluator over the live
    Run Context and the real Owner outputs. A value outside the predicate's
    admitted set produces FAIL, never PASS.

    `pdu.modify.request.admitted(supi, psi, entryKind, qfi, five_qi, gfbr_ul,
    gfbr_dl, mfbr_ul, mfbr_dl)`
    `pdu.modify.n1_request_admitted(decoded, pduSessionId)`
    `pdu.modify.qos_delta_applied(operation_output, qosTarget)`

    HARNESS-ONLY ADAPTATION for evidence set
    20261208-m2-host-owner-modify-positive: the `pdu.modify.n1_request_admitted`
    body is the faithful, value-based projection of the corrected ca-skills
    PR #105 CEL expression (head 41c1987) onto the real Provider decode output.
    The Host ships no CEL runtime for the Assurance seam (SR-013), so this
    evaluator is the harness's Host-side adapter, not product code; it invents
    no value. Every evaluation is retained in `evaluations` so the evidence
    records the exact real facts the gate saw.
    """

    _MISSING = object()
    #: The #221 Runner forwards the compiled predicate declarations (id plus
    #: argument expressions) only to evaluators that opt in.
    supports_predicate_specs = True

    evaluations: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def _resolve_expression(cls, expression: str, bound: dict, observations):
        """Resolve one compiled predicate argument against the real Run state."""
        if expression.startswith("inputs."):
            current: object = bound
            for part in expression[len("inputs."):].split("."):
                if not isinstance(current, dict) or part not in current:
                    return cls._MISSING
                current = current[part]
            return current
        node_id = expression.split(".", 1)[0]
        records = [
            value for value in dict(observations or {}).values()
            if isinstance(value, _Mapping) and value.get("__node") == node_id
        ]
        if not records:
            return cls._MISSING
        # Provider result frame of the last observation of that node.
        return records[-1]

    def evaluate(self, *, run_id, node_id, kind, predicates, action_observations,
                 stage_evidence, inputs=None) -> str:
        import re

        bound = dict(inputs or {})
        stage_evidence = dict(stage_evidence or {})
        specs = stage_evidence.get("predicateSpecs")
        if not specs:
            specs = tuple((predicate, ()) for predicate in predicates)

        def canonical(value, maximum):
            return (isinstance(value, str)
                    and re.fullmatch(r"[1-9][0-9]{0,12}", value) is not None
                    and 1 <= int(value) <= maximum)

        def request_admitted(values) -> str:
            supi, psi, entry_kind, qfi, five_qi = values[:5]
            gfbr_ul, gfbr_dl, mfbr_ul, mfbr_dl = values[5:9]
            if not (isinstance(supi, str)
                    and re.fullmatch(r"imsi-[0-9]{1,15}", supi) is not None
                    and isinstance(psi, int) and 1 <= psi <= 15
                    and entry_kind in (
                        "UE_INITIATED", "AMF_INITIATED", "NETWORK_TRIGGERED")
                    and canonical(qfi, 63)
                    and canonical(five_qi, 255)
                    and all(canonical(value, 9999999999999)
                            for value in (gfbr_ul, gfbr_dl, mfbr_ul, mfbr_dl))
                    and int(gfbr_ul) <= int(mfbr_ul)
                    and int(gfbr_dl) <= int(mfbr_dl)):
                return "FAIL"
            return "PASS"

        def n1_request_admitted(values) -> tuple[str, dict[str, Any]]:
            """Corrected CA-SL 1.6.0 gate, projected from the ca-skills #105 CEL.

            CEL body (PR #105 head 41c1987) evaluated faithfully, field by
            field:
              decoded.protocol == "NAS_5GSM" &&
              decoded.status == "SUCCESS" &&
              decoded.messageType == "PDU_SESSION_MODIFICATION_REQUEST" &&
              decoded.lifecycle == "MODIFY" &&
              decoded.direction == "UE_TO_NETWORK" &&
              decoded.qualification.qualified == true &&
              has(decoded.header) &&
              decoded.header.pduSessionIdentity == pduSessionId &&
              has(decoded.projection.requestedQosFlows) &&
              size(decoded.projection.requestedQosFlows) == 1 &&
              (!has(decoded.projection.requestedQosHasUnauthorizedFiveQi) ||
               decoded.projection.requestedQosHasUnauthorizedFiveQi == false)

            The compiled procedure passes `decode_n1.observation.output` (the
            real Provider result frame `{"httpStatus", "response"}`) and
            `inputs.pduSessionId`; the decoded object is the frame's real
            `response`. The frozen CA-SL 1.6.0 CEL profile cannot express the
            int <-> decimal-string equality between the decoded QFI/GFBR/MFBR
            values and the Owner operation parameters; that remains the
            documented language/contract blocker and is deliberately NOT
            invented in this evaluator.
            """
            decoded, psi = values[0], values[1]
            detail: dict[str, Any] = {
                "predicate": "pdu.modify.n1_request_admitted",
                "parameterExpressions": [
                    "decode_n1.observation.output", "inputs.pduSessionId"],
                "pduSessionId": _jsonable(psi),
                "conditions": {},
            }
            if not isinstance(decoded, _Mapping):
                detail["failure"] = (
                    "decoded argument is not a decoded-object mapping")
                return "UNKNOWN", detail
            inner = decoded.get("response")
            decoded_object: Any = inner if isinstance(inner, _Mapping) else decoded
            detail["containerKeys"] = sorted(str(key) for key in decoded.keys())
            if not isinstance(decoded_object, _Mapping):
                detail["failure"] = "decoded output carries no decoded object"
                return "UNKNOWN", detail
            projection = decoded_object.get("projection")
            header = decoded_object.get("header")
            qualification = decoded_object.get("qualification")
            flows = (projection.get("requestedQosFlows")
                     if isinstance(projection, _Mapping) else None)
            has_flow_field = (isinstance(projection, _Mapping)
                              and "requestedQosFlows" in projection)
            unauthorized_present = (
                isinstance(projection, _Mapping)
                and "requestedQosHasUnauthorizedFiveQi" in projection)
            unauthorized = (projection.get("requestedQosHasUnauthorizedFiveQi")
                            if isinstance(projection, _Mapping) else None)
            conditions = {
                "protocol_is_nas_5gsm":
                    decoded_object.get("protocol") == "NAS_5GSM",
                "status_is_success":
                    decoded_object.get("status") == "SUCCESS",
                "messageType_is_modify_request":
                    decoded_object.get("messageType")
                    == "PDU_SESSION_MODIFICATION_REQUEST",
                "lifecycle_is_modify":
                    decoded_object.get("lifecycle") == "MODIFY",
                "direction_is_ue_to_network":
                    decoded_object.get("direction") == "UE_TO_NETWORK",
                "qualification_qualified_true":
                    isinstance(qualification, _Mapping)
                    and qualification.get("qualified") is True,
                "header_present": isinstance(header, _Mapping),
                "header_psi_equals_pduSessionId":
                    isinstance(header, _Mapping)
                    and header.get("pduSessionIdentity") == psi,
                "requestedQosFlows_present": has_flow_field,
                "requestedQosFlows_size_one":
                    isinstance(flows, list) and len(flows) == 1,
                "requestedQosHasUnauthorizedFiveQi_absent_or_false":
                    (not unauthorized_present) or unauthorized is False,
            }
            detail["conditions"] = conditions
            detail["observed"] = {
                "protocol": decoded_object.get("protocol"),
                "status": decoded_object.get("status"),
                "messageType": decoded_object.get("messageType"),
                "messageTypeCode": decoded_object.get("messageTypeCode"),
                "lifecycle": decoded_object.get("lifecycle"),
                "direction": decoded_object.get("direction"),
                "qualification": _jsonable(qualification),
                "header": _jsonable(header),
                "requestedQosFlowsCount":
                    (len(flows) if isinstance(flows, list) else None),
                "requestedQosFlows": _jsonable(flows),
                "requestedQosHasUnauthorizedFiveQiPresent":
                    unauthorized_present,
                "requestedQosHasUnauthorizedFiveQi": _jsonable(unauthorized),
                "rawLength": decoded_object.get("rawLength"),
            }
            detail["failedConditions"] = [
                name for name, ok in conditions.items() if not ok]
            return ("PASS" if all(conditions.values()) else "FAIL"), detail

        def qos_delta_applied(values) -> str:
            output, target = values[0], values[1]
            if not isinstance(output, _Mapping) or not isinstance(target, _Mapping):
                return "UNKNOWN"
            observation = (output.get("response") or {}).get("observation") or {}
            if not isinstance(observation, _Mapping) or observation.get("code") != "WIRE_OK":
                return "UNKNOWN"
            outputs = observation.get("outputs") or {}
            if (outputs.get("qos_delta_state") != "APPLIED"
                    or outputs.get("n1n2_dispatched") != "1"):
                return "FAIL"
            for key in ("qfi", "five_qi", "gfbr_ul", "gfbr_dl", "mfbr_ul", "mfbr_dl"):
                if str(target.get(key)) != outputs.get(key):
                    return "FAIL"
            return "PASS"

        unknown = False
        for predicate_id, argument_expressions in specs:
            resolved = [
                self._resolve_expression(expression, bound, action_observations)
                for expression in argument_expressions
            ]
            detail: dict[str, Any] | None = None
            if any(value is self._MISSING for value in resolved):
                outcome = "UNKNOWN"
                detail = {"failure": "argument expression did not resolve"}
            elif predicate_id == "pdu.modify.request.admitted":
                if len(resolved) != 9:
                    outcome = "UNKNOWN"
                    detail = {"failure": "predicate signature requires 9 arguments"}
                else:
                    outcome = request_admitted(resolved)
            elif predicate_id == "pdu.modify.n1_request_admitted":
                if len(resolved) != 2:
                    outcome = "UNKNOWN"
                    detail = {"failure": "corrected signature requires 2 arguments"}
                else:
                    outcome, detail = n1_request_admitted(resolved)
            elif predicate_id == "pdu.modify.qos_delta_applied":
                if len(resolved) != 2:
                    outcome = "UNKNOWN"
                    detail = {"failure": "signature requires 2 arguments"}
                else:
                    outcome = qos_delta_applied(resolved)
            else:
                outcome = "UNKNOWN"
                detail = {"failure": "unknown predicate"}
            self.evaluations.append({
                "runId": run_id,
                "nodeId": node_id,
                "kind": kind,
                "predicate": predicate_id,
                "argumentExpressions": list(argument_expressions),
                "resolvedArguments": [
                    "<MISSING>" if value is self._MISSING else _jsonable(value)
                    for value in resolved
                ],
                "detail": detail,
                "outcome": outcome,
            })
            if outcome == "FAIL":
                return "FAIL"
            if outcome != "PASS":
                unknown = True
        return "UNKNOWN" if unknown else "PASS"

# ---------------------------------------------------------------------------
# Assembly and drive
# ---------------------------------------------------------------------------


def _jsonable(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        # Field-by-field (no asdict deepcopy: journal mappings are proxies).
        return {
            field.name: _jsonable(getattr(value, field.name))
            for field in dataclass_fields(value)
        }
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def build_owner_context(assurance, *, supi, psi, session_ref, session_generation,
                        sm_context_ref, deployment_id, owner_instance_id) -> DemoOwnerContext:
    callables = {
        capability: view.callable_id
        for capability, view in assurance.capability_bindings.items()
    }
    return DemoOwnerContext(
        owner=OwnerIdentity(
            owner_id="openamsm.smf.mas",
            instance_id=owner_instance_id,
            build_identity=EXPECTED_OWNER_BUILD_IDENTITY,
            deployment_id=deployment_id,
        ),
        scope=OwnerScope(
            supi=supi,
            psi=psi,
            session_ref=session_ref,
            session_generation=session_generation,
            sm_context_ref=sm_context_ref,
        ),
        binding_dependency_id="mas",
        binding_stable_package_id="urn:openamsm:mas:tool-contracts",
        assurance_digest=assurance_digest(assurance),
        callable_by_capability=callables,
    )


def _provider_idempotency_key(deployment_id: str, owner_instance_id: str,
                              original_invocation_id: str) -> str:
    """The Provider's typed-MAS idempotency key for one exact occurrence.

    Mirrors `internal/openamsm/smf/mas/invoke.go prepareInvoke`:
    sha256(JSON([deploymentId, ownerInstanceId, originalInvocationId])) as
    lowercase hex. It is derived, never invented: the harness proves after the
    run that the real Owner receipt and the real Provider wire request carry
    exactly this value.
    """
    import hashlib

    identity = json.dumps(
        [deployment_id, owner_instance_id, original_invocation_id],
        separators=(",", ":"),
    )
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()

def drive(composition, bound_inputs, max_steps: int = 12) -> list[dict[str, Any]]:
    runner = composition.runner
    cursor = runner.initial_cursor()
    trace: list[dict[str, Any]] = []
    for _ in range(max_steps):
        step = runner.advance(cursor, bound_inputs=bound_inputs)
        trace.append({
            "status": step.status,
            "code": step.code,
            "node": cursor.node_id,
            "detail": step.detail,
            "action": _jsonable(step.action) if getattr(step, "action", None) else None,
            "stage": _jsonable(step.stage) if getattr(step, "stage", None) else None,
        })
        if step.status in (RunnerStatus.GOAL_PASS, RunnerStatus.FAILED, RunnerStatus.REJECTED):
            return trace
        cursor = step.cursor
    raise RuntimeError("the Procedure did not terminate within the step budget")


class StaticObservationMaterials:
    """Harness ObservationMaterialSource for the demo-path composition.

    Carries only Host-owned private READ material the driver already owns (the
    real N1/N2 bytes). It never embeds a path or a Plugin-supplied reference.
    """

    def __init__(self, declarations):
        self._declarations = declarations

    def materials_for(self, *, capability_id, **_host_facts):
        entries = self._declarations.get(capability_id)
        if not entries:
            return {}
        resolved = {}
        for slot, spec in entries.items():
            data = spec["data"]
            if callable(data):
                data = data()
            resolved[slot] = ArtifactInput(
                slot=slot,
                media_type=spec["mediaType"],
                data=bytes(data or b""),
            )
        return resolved


# ---------------------------------------------------------------------------
# Harness h2c UpdateSMContext facade (not product code): carries the real
# Mock AMF's 0xC9 / 0xCC / PDU_RES_MOD_RSP updates into the Host Run and returns
# the transport statuses the real SBI peer requires. It never shapes a receipt,
# byte or predicate.
# ---------------------------------------------------------------------------


def parse_multipart_related(content_type: str, body: bytes):
    if "boundary=" not in content_type:
        raise ValueError("no multipart boundary")
    boundary = content_type.split("boundary=", 1)[1].strip().strip('"')
    marker = b"--" + boundary.encode()
    parts: dict[str, dict] = {}
    root: dict = {}
    for chunk in body.split(marker):
        chunk = chunk.strip(b"\r\n")
        if not chunk or chunk.startswith(b"--"):
            continue
        if b"\r\n\r\n" not in chunk:
            continue
        raw_headers, payload = chunk.split(b"\r\n\r\n", 1)
        headers: dict[str, str] = {}
        for line in raw_headers.decode("utf-8", "replace").split("\r\n"):
            if ":" in line:
                key, value = line.split(":", 1)
                headers[key.strip().lower()] = value.strip()
        content_id = headers.get("content-id", "").strip()
        media_type = headers.get("content-type", "").split(";")[0].strip().lower()
        record = {"mediaType": media_type, "data": payload}
        if content_id:
            parts[content_id] = record
        if media_type == "application/json":
            try:
                root = json.loads(payload)
            except json.JSONDecodeError:
                pass
    return root, parts


def part_by_media_type(parts: dict[str, dict], media_type: str):
    for record in parts.values():
        if record["mediaType"] == media_type:
            return record["data"]
    return None


def facade_main(args) -> int:
    import threading
    import time as _time

    from m2_host_create_full import H2Server

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    host, port_text = args.facade_listen.rsplit(":", 1)
    lock = threading.Lock()
    state: dict = {
        "facade": args.facade_listen,
        "events": [],
        "n1Sha256": None,
        "n1Hex": None,
        "rc": None,
        "completeResponses": 0,
        "lastEventAt": None,
        "error": None,
    }
    finished = threading.Event()

    def _record(kind: str, request_path: str, n1, n2, n2_type, body: bytes) -> None:
        with lock:
            state["events"].append(
                {
                    "kind": kind,
                    "path": request_path,
                    "bodyBytes": len(body),
                    "bodySha256": "sha256:" + hashlib.sha256(body).hexdigest(),
                    "n1Bytes": len(n1) if n1 is not None else None,
                    "n1Sha256": ("sha256:" + hashlib.sha256(n1).hexdigest())
                    if n1 is not None else None,
                    "n1MessageType": (n1[3] if n1 is not None and len(n1) > 3 else None),
                    "n2Bytes": len(n2) if n2 is not None else None,
                    "n2Sha256": ("sha256:" + hashlib.sha256(n2).hexdigest())
                    if n2 is not None else None,
                    "n2SmInfoType": n2_type,
                }
            )
            state["lastEventAt"] = _time.time()

    def handler(method: str, request_path: str, headers, body: bytes):
        if method != "POST":
            return 405, {}, b""
        try:
            root, parts = parse_multipart_related(
                headers.get("content-type", ""), body)
        except Exception as exc:  # noqa: BLE001
            return 400, {"content-type": "application/json"}, json.dumps(
                {"error": f"{type(exc).__name__}: {exc}"}).encode()
        n1 = part_by_media_type(parts, NAS_MEDIA)
        n2 = part_by_media_type(parts, NGAP_MEDIA)
        n2_type = (root or {}).get("n2SmInfoType")
        kind = None
        if n1 is not None and len(n1) > 3:
            if n1[3] == 0xC9:
                kind = "modify-request"
            elif n1[3] == 0xCC:
                kind = "modify-complete"
        if kind is None and n2 is not None and n2_type == "PDU_RES_MOD_RSP":
            kind = "modify-n2-response"
        _record(kind or "unclassified", request_path, n1, n2, n2_type, body)
        if kind == "modify-request":
            with lock:
                if state["n1Sha256"] is not None:
                    return 409, {"content-type": "application/json"}, json.dumps(
                        {"error": "duplicate modify request"}).encode()
                n1_path = out / "n1-modify-request.n1"
                n1_path.write_bytes(n1)
                state["n1Sha256"] = "sha256:" + hashlib.sha256(n1).hexdigest()
                state["n1Hex"] = n1.hex()
                args.n1 = str(n1_path)
                args.n1_expected_sha256 = hashlib.sha256(n1).hexdigest()
            rc = run_batch(args)
            with lock:
                state["rc"] = int(rc)
            if rc != 0:
                finished.set()
            return (200 if rc == 0 else 500), {"content-type": "application/json"}, b""
        if kind in ("modify-complete", "modify-n2-response"):
            with lock:
                state["completeResponses"] += 1
                if state["completeResponses"] >= 2:
                    finished.set()
            return 204, {}, b""
        return 409, {"content-type": "application/json"}, json.dumps(
            {"error": "unexpected update", "kind": kind}).encode()

    server = H2Server(handler, host=host, port=int(port_text))
    started = _time.monotonic()
    try:
        while not finished.wait(0.2):
            with lock:
                complete = state["completeResponses"]
                rc = state["rc"]
                last_event = state["lastEventAt"]
            if rc is not None and complete >= 2:
                break
            if _time.monotonic() - started > args.facade_timeout:
                with lock:
                    state["error"] = "facade timeout waiting for the Mock AMF update exchange"
                break
            if rc is not None and last_event is not None and _time.monotonic() - last_event > 5.0:
                with lock:
                    state["error"] = ("facade: modify Run finished but the Mock AMF "
                                      "completion updates did not arrive")
                break
    finally:
        server.close()

    (out / "modify-facade-events.json").write_text(
        json.dumps(_jsonable(state), indent=2) + "\n", encoding="utf-8")
    return int(state["rc"]) if state["rc"] is not None else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, help="evidence directory")
    parser.add_argument("--supi", default="imsi-999700000000001")
    parser.add_argument("--psi", type=int, default=6)
    parser.add_argument("--session-ref", default="host-m2-session-20261208")
    parser.add_argument("--session-generation", default="0")
    parser.add_argument("--sm-context-ref", default="1")
    parser.add_argument("--deployment-id", default="urn:connectionagent:deployment:ac-lab")
    parser.add_argument("--owner-instance-id",
                        default="urn:openamsm:owner-instance:smf-local-wsl")
    parser.add_argument("--entry-kind", default="UE_INITIATED")
    parser.add_argument("--qfi", default="1")
    parser.add_argument("--five-qi", default="9")
    parser.add_argument("--gfbr-ul", default="200000")
    parser.add_argument("--gfbr-dl", default="400000")
    parser.add_argument("--mfbr-ul", default="500000")
    parser.add_argument("--mfbr-dl", default="1000000")
    parser.add_argument("--phase", default="full", choices=["full", "mutation"])
    parser.add_argument(
        "--invocation-prefix", default="mod-orig",
        help="per-leg Owner invocation-id namespace (the Owner enforces durable "
             "idempotency on the exact originalInvocationId)")
    parser.add_argument(
        "--n1", default=str(N1_PATH),
        help="Host-owned N1 5GSM private material; default is the committed "
             "five-QI fixture. The positive E2E passes the real no-fiveQI "
             "0xC9 captured from the pinned Mock AMF.")
    parser.add_argument(
        "--n1-expected-sha256", default="",
        help="optional expected sha256 of the --n1 file (with or without the "
             "sha256: prefix); the run fails closed on mismatch")
    parser.add_argument(
        "--facade-listen", default="",
        help="harness h2c UpdateSMContext facade address; when set the real "
             "Mock AMF 0xC9 request drives the formal Run in this process")
    parser.add_argument("--facade-timeout", type=float, default=180.0)
    args = parser.parse_args()
    if args.facade_listen:
        return facade_main(args)
    return run_batch(args)


def run_batch(args) -> int:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    evidence: dict[str, Any] = {"phases": {}}

    loaded = load_formal_artifact()
    assurance = loaded["assurance"]
    n1_path = Path(args.n1)
    n1_bytes = n1_path.read_bytes()
    n1_digest = _sha256(n1_bytes)
    n1_expected = args.n1_expected_sha256.removeprefix("sha256:")
    if not n1_expected and n1_path.resolve() == N1_PATH.resolve():
        n1_expected = N1_EXPECTED_SHA256
    if n1_expected and n1_digest != "sha256:" + n1_expected:
        raise SystemExit(
            f"Host-owned N1 material digest mismatch: {n1_digest} != "
            f"sha256:{n1_expected}")
    evidence["n1Material"] = {
        "path": str(n1_path),
        "bytes": len(n1_bytes),
        "hex": n1_bytes.hex(),
        "sha256": n1_digest,
        "expectedSha256": ("sha256:" + n1_expected) if n1_expected else None,
        "source": "real Mock AMF 5GSM PDU Session Modification Request (0xC9), "
                   "captured from the wire; see the provenance file next to "
                   "the fixture under tests/e2e/artifacts/n1/",
    }
    evidence["import"] = {
        "skillId": loaded["candidate"].skill_id,
        "hasAssurance": loaded["candidate"].has_assurance,
        "artifactManifestSha256": loaded["manifest_sha256"],
        "artifactOutputs": loaded["output_digests"],
        "assuranceDigest": loaded["assurance_digest"],
        "businessCapabilities": sorted(assurance.business_capability_ids),
        "capabilityBindings": {
            capability: {
                "callableId": view.callable_id,
                "effect": view.effect,
                "dependencyId": view.dependency_id,
                "owner": view.owner,
            }
            for capability, view in assurance.capability_bindings.items()
        },
        "whenLoads": loaded["when_loads"],
        "preflight": loaded["preflight"],
    }

    sidecar_document = yaml.safe_load(SIDECAR.read_text(encoding="utf-8"))
    package = load_runtime_bindings(sidecar_document)
    owner_context = build_owner_context(
        assurance,
        supi=args.supi,
        psi=args.psi,
        session_ref=args.session_ref,
        session_generation=args.session_generation,
        sm_context_ref=args.sm_context_ref,
        deployment_id=args.deployment_id,
        owner_instance_id=args.owner_instance_id,
    )
    bindings = verify_procedure_bindings(
        procedure_document=loaded["procedure_document"],
        package=package,
        owner_context=owner_context,
    )
    evidence["bindings"] = {
        "sidecarApiVersion": package.api_version,
        "providerId": package.provider_id,
        "providerVersion": package.provider_version,
        "ownerVersion": package.owner_version,
        "bindingCount": len(package.bindings),
        "resolved": {
            capability: {
                "runtimeBindingId": binding.runtime_binding_id,
                "backendOperationId": binding.backend_operation_id,
                "ownerCallableId": binding.owner_callable_id,
                "effect": binding.effect,
                "hostInvocationVersion": binding.host_invocation_version,
                "requiredHostFields": list(binding.required_host_fields),
            }
            for capability, binding in bindings.items()
        },
    }

    artifact_root = Path(
        os.environ.get("M2_ARTIFACT_ROOT")
        or tempfile.mkdtemp(prefix="m2-host-artifacts-")
    )
    provider_config = ProviderV2Config(
        provider_id=PROVIDER_ID,
        provider_version=PROVIDER_VERSION,
        catalog_version=PROVIDER_CATALOG_VERSION,
        executable=PROVIDER_EXECUTABLE,
        args=("provider", "serve"),
        bindings=(
            ProviderBindingSpec(MODIFY_CALLABLE, MODIFY_BACKEND, effect="MUTATION"),
            # The public Provider READ the formal procedure declares at
            # decode_n1. The Host supplies its raw N1 through the Host-owned
            # n1Message artifact slot; the reference object is injected at the
            # published /n1_sm pointer after caller validation.
            ProviderBindingSpec(
                CODEC_CALLABLE,
                CODEC_BACKEND,
                effect="READ",
                input_slots=(
                    ArtifactSlotSpec(
                        pointer="/n1_sm",
                        slot="n1Message",
                        media_type="application/vnd.3gpp.5gnas",
                        required=True,
                    ),
                ),
            ),
        ),
        limits=ProviderLimits(max_call_duration_ms=30000),
        artifact_limits=ArtifactLimits(
            max_artifact_bytes=1024 * 1024,
            max_aggregate_bytes=1024 * 1024,
            max_attachments=2,
            request_timeout_ms=3000,
            ttl_seconds=300.0,
        ),
        artifact_root=artifact_root,
        initialize_timeout=15.0,
        request_timeout=30.0,
        shutdown_timeout=5.0,
        host_instance_id="host-m2-20261208",
        provider_instance_id="provider-m2-20261208",
        producer_invocation_id=None,
    )
    driver = RecordingProviderDriver(provider_config)
    manager = PluginManager(object())
    manager.register_driver(driver)
    evidence["provider"] = {
        "executable": PROVIDER_EXECUTABLE,
        "providerId": PROVIDER_ID,
        "providerVersion": PROVIDER_VERSION,
        "catalogVersion": PROVIDER_CATALOG_VERSION,
        "availableCallables": list(driver.available_callables()),
        "bindingStatus": driver.binding_status(MODIFY_CALLABLE),
        "readBindingStatus": driver.binding_status(CODEC_CALLABLE),
        "artifactChannelConfigured": driver.artifact_channel is not None,
    }
    try:
        boundary = ActionBoundary(
            manager,
            plugin_id=PROVIDER_ID,
            capability_bindings={
                MODIFY_CAPABILITY: MODIFY_CALLABLE,
                CODEC_CAPABILITY: CODEC_CALLABLE,
            },
        )
        owner_evidence = ProviderOwnerEvidenceSource(
            LiveProviderResponseSource(driver))
        journal = InMemoryInvocationJournal()

        # bind_inputs() looks up flat keys named exactly as the artifact's
        # "context.<path>" sources (context.request.entryKind -> "request.entryKind").
        context = {
            "request.entryKind": args.entry_kind,
            "request.pduSessionId": args.psi,
            "request.supi": args.supi,
            "request.qosTarget": {
                "qfi": args.qfi,
                "five_qi": args.five_qi,
                "gfbr_ul": args.gfbr_ul,
                "gfbr_dl": args.gfbr_dl,
                "mfbr_ul": args.mfbr_ul,
                "mfbr_dl": args.mfbr_dl,
            },
        }

        # PR #217's OwnerOutcomeCoordinator requires the journaled transaction
        # correlation to equal the Owner receipt's transaction.correlationId.
        # The Owner echoes the Provider's typed-invoke idempotency key, which is
        # deterministically derived from the exact occurrence identity by the
        # Provider (internal/openamsm/smf/mas/invoke.go prepareInvoke). The
        # gateway allocates "demo-orig-<n>" from its in-process counter, so the
        # first mutation's occurrence identity is known before dispatch; derive
        # the same key here and prove after dispatch that the real Owner receipt
        # and the real Provider wire request both carry exactly this value.
        expected_original_invocation_id = f"{args.invocation_prefix}-1"
        provider_idempotency_key = _provider_idempotency_key(
            args.deployment_id, args.owner_instance_id,
            expected_original_invocation_id,
        )
        # The Owner stores the invoke correlation in a 64-byte C buffer with
        # ogs_cpystrn (size-1 copy), so its receipt transaction.correlationId is
        # the first 63 characters of the Provider idempotency key. The journal
        # records exactly the Owner-observable correlation; the full Provider
        # key is retained for the prefix proof.
        owner_transaction_correlation = provider_idempotency_key[:63]

        observation_materials = StaticObservationMaterials(
            {
                CODEC_CAPABILITY: {
                    "n1Message": {
                        "mediaType": NAS_MEDIA,
                        "data": lambda: n1_bytes,
                    },
                },
            }
        )
        predicate_evaluator = RealPredicateEvaluator()

        def assemble(procedure_document, phase_journal):
            return assemble_demo_path_from_run(
                boundary=boundary,
                run=ResolverRun(
                    run_id="run-m2-modify-1",
                    protocol_identity="nsmf.event",
                    correlation_id=owner_transaction_correlation,
                    catalog_generation=1,
                    skill_id=assurance.skill_id,
                    artifact_ref="artifact://ca-sl-1.6.0/modify-pdu-session-mas",
                    node_position="modify",
                    wait_position=None,
                    assurance_digest=loaded["assurance_digest"],
                ),
                assurance=assurance,
                procedure_document=procedure_document,
                owner_context=owner_context,
                predicates=predicate_evaluator,
                journal=phase_journal,
                owner_evidence=owner_evidence,
                bindings=package,
                observation_materials=observation_materials,
                invocation_ids=DemoOriginalInvocationIds(
                    prefix=args.invocation_prefix),
            )

        bound_inputs = {
            "supi": args.supi,
            "pduSessionId": args.psi,
            "entryKind": args.entry_kind,
            "qosTarget": context["request.qosTarget"],
        }

        def run_phase(procedure_document, label, entry, substitutions):
            phase_journal = InMemoryInvocationJournal()
            composition = assemble(procedure_document, phase_journal)
            bound = composition.runner.bind_inputs(context)
            trace = drive(composition, bound)
            entries = dict(getattr(phase_journal, "_entries", {}))
            journal_entry = next(iter(entries.values())) if entries else None
            original_id = (
                journal_entry.original_invocation_id if journal_entry else None)
            provider_response = (
                driver.responses.get(original_id) if original_id else None)
            receipt = commit = None
            if isinstance(provider_response, dict):
                observation = (provider_response.get("response") or {}).get(
                    "observation") or {}
                receipt = observation.get("receipt")
                if isinstance(receipt, dict):
                    commit = receipt.get("commit")
            owner_outcome = None
            owner_outcome_error = None
            if journal_entry is not None and receipt is not None:
                try:
                    owner_outcome = composition.gateway.resolve_owner_outcome(
                        original_id,
                        ProviderOwnerEvidenceSource(
                            LiveProviderResponseSource(driver)).fetch(
                                original_id),
                    )
                except Exception as error:  # noqa: BLE001 - record, never upgrade
                    owner_outcome_error = f"{type(error).__name__}: {error}"
            decode_request = decode_response = None
            for invocation_id, invocation in driver.invocations.items():
                if invocation.get("callableId") == CODEC_CALLABLE:
                    decode_request = invocation
                    decode_response = driver.responses.get(invocation_id)
            phase = {
                "entry": entry,
                "procedureInputBinding": {
                    "adapter": "resolve_procedure_inputs (harness-side; the "
                               "PR #217 Runner passes compiled operation "
                               "arguments literally)",
                    "entryNode": entry,
                    "substitutions": substitutions,
                },
                "trace": trace,
                "finalStatus": trace[-1]["status"],
                "finalCode": trace[-1]["code"],
                "journalEntries": _jsonable(entries),
                "originalInvocationId": original_id,
                "providerRequest": (
                    driver.invocations.get(original_id) if original_id else None),
                "providerResponse": provider_response,
                "ownerReceipt": receipt,
                "ownerCommit": commit,
                "ownerOutcome": _jsonable(owner_outcome) if owner_outcome else None,
                "ownerOutcomeError": owner_outcome_error,
                "gatewayCodeCommitted":
                    owner_outcome is not None
                    and owner_outcome.status == OwnerOutcomeStatus.COMMITTED,
                "decodeProviderRequest": decode_request,
                "decodeProviderResponse": decode_response,
            }
            evidence["phases"][label] = phase
            return phase

        if args.phase == "full":
            resolved_full_document, full_substitutions = resolve_procedure_inputs(
                loaded["procedure_document"], bound_inputs, start_node=None)
            run_phase(resolved_full_document, "full",
                      "formal start (admit_request)", full_substitutions)
        else:
            resolved_slice_document, slice_substitutions = resolve_procedure_inputs(
                loaded["procedure_document"], bound_inputs,
                start_node=MODIFY_STEP_NODE)
            run_phase(resolved_slice_document, "mutation",
                      MODIFY_STEP_NODE, slice_substitutions)
    finally:
        manager.shutdown_all()

    # -- assertions (fail closed; never upgrade UNKNOWN to PASS) --------------
    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool, detail: Any = "") -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    check("import_preflight", loaded["preflight"]["skill_id"] == MODIFY_SKILL_ID,
          loaded["preflight"])
    check("assurance_scope",
          MODIFY_CAPABILITY in assurance.business_capability_ids,
          sorted(assurance.business_capability_ids))
    check("binding_resolved", MODIFY_CAPABILITY in bindings,
          sorted(bindings))
    check("provider_binding_ready", driver.binding_status(MODIFY_CALLABLE) == "READY",
          driver.binding_status(MODIFY_CALLABLE))

    mutation_phase = (
        evidence["phases"].get(args.phase)
        or evidence["phases"].get("full")
        or evidence["phases"].get("mutation")
    )
    if mutation_phase:
        receipt = mutation_phase.get("ownerReceipt") or {}
        commit = mutation_phase.get("ownerCommit") or {}
        owner_outcome = mutation_phase.get("ownerOutcome") or {}
        check("run_goal_pass",
              mutation_phase["finalStatus"] == RunnerStatus.GOAL_PASS,
              [mutation_phase["finalStatus"], mutation_phase["finalCode"]])
        check("gateway_committed",
              mutation_phase["gatewayCodeCommitted"],
              owner_outcome.get("status"))
        check("journal_entry_present",
              bool(mutation_phase.get("originalInvocationId")),
              mutation_phase.get("originalInvocationId"))
        check("receipt_phase_terminal", receipt.get("phase") == "TERMINAL",
              receipt.get("phase"))
        check("receipt_state_committed", receipt.get("state") == "COMMITTED",
              receipt.get("state"))
        check("commit_state_committed", commit.get("commitState") == "COMMITTED",
              commit.get("commitState"))
        journal_correlation = next(
            (entry.get("transaction", {}).get("correlation_id")
             for entry in (mutation_phase.get("journalEntries") or {}).values()),
            None,
        )
        check("journal_transaction_correlation_derived",
              journal_correlation == owner_transaction_correlation,
              {"journal": journal_correlation,
               "derived": owner_transaction_correlation})
        check("journal_is_provider_idempotency_key_prefix",
              isinstance(journal_correlation, str)
              and provider_idempotency_key.startswith(journal_correlation),
              {"providerKey": provider_idempotency_key,
               "journal": journal_correlation})
        check("receipt_transaction_correlation_matches_journal",
              (receipt.get("transaction") or {}).get("correlationId")
              == journal_correlation,
              {"receipt": (receipt.get("transaction") or {}).get("correlationId"),
               "journal": journal_correlation})
        check("receipt_original_invocation_matches_journal",
              receipt.get("originalInvocationId")
              == mutation_phase.get("originalInvocationId"),
              {"receipt": receipt.get("originalInvocationId"),
               "journal": mutation_phase.get("originalInvocationId")})
        check("commit_original_invocation_matches_journal",
              commit.get("originalInvocationId")
              == mutation_phase.get("originalInvocationId"),
              commit.get("originalInvocationId"))
        check("owner_build_identity",
              (receipt.get("owner") or {}).get("buildIdentity")
              == EXPECTED_OWNER_BUILD_IDENTITY,
              (receipt.get("owner") or {}).get("buildIdentity"))
        check("owner_deployment_id",
              (receipt.get("owner") or {}).get("deploymentId") == args.deployment_id,
              (receipt.get("owner") or {}).get("deploymentId"))
        check("owner_instance_id",
              (receipt.get("owner") or {}).get("instanceId") == args.owner_instance_id,
              (receipt.get("owner") or {}).get("instanceId"))
        check("scope_supi_psi",
              (receipt.get("scope") or {}).get("supi") == args.supi
              and (receipt.get("scope") or {}).get("psi") == args.psi,
              receipt.get("scope"))
        check("callable",
              (receipt.get("operation") or {}).get("callable") == MODIFY_CALLABLE,
              (receipt.get("operation") or {}).get("callable"))
        outputs = (((mutation_phase.get("providerResponse") or {}).get("response")
                    or {}).get("observation") or {}).get("outputs") or {}
        check("qos_delta_state_applied", outputs.get("qos_delta_state") == "APPLIED",
              outputs.get("qos_delta_state"))
        check("n1n2_dispatched", outputs.get("n1n2_dispatched") == "1",
              outputs.get("n1n2_dispatched"))
        check("host_invocation_original_id",
              ((mutation_phase.get("providerRequest") or {}).get("hostInvocation")
               or {}).get("originalInvocationId")
              == mutation_phase.get("originalInvocationId"),
              (mutation_phase.get("providerRequest") or {}).get("hostInvocation"))
        journal_entries = mutation_phase.get("journalEntries") or {}
        check("journal_only_the_mutation",
              len(journal_entries) == 1
              and next(iter(journal_entries.values()), {}).get("capability_id")
              == MODIFY_CAPABILITY,
              {"count": len(journal_entries),
               "capabilities": [entry.get("capability_id")
                                for entry in journal_entries.values()]})
        if args.phase == "full":
            decode_response = (
                (mutation_phase.get("decodeProviderResponse") or {}).get("response")
                or {})
            decode_header = decode_response.get("header") or {}
            decode_request = mutation_phase.get("decodeProviderRequest") or {}
            decode_slots = (decode_request.get("preparedArguments") or {}).get("n1_sm")
            check("decode_read_dispatched_through_provider",
                  bool(decode_request) and isinstance(decode_slots, dict)
                  and decode_slots.get("artifactRef") is not None,
                  {"callableId": decode_request.get("callableId"),
                   "preparedArgument": decode_slots})
            check("decode_message_type",
                  decode_response.get("messageType")
                  == "PDU_SESSION_MODIFICATION_REQUEST",
                  decode_response.get("messageType"))
            check("decode_psi_matches_run_input",
                  decode_header.get("pduSessionIdentity") == args.psi,
                  decode_header.get("pduSessionIdentity"))
            check("decode_pti",
                  isinstance(decode_header.get("procedureTransactionIdentity"), int),
                  decode_header.get("procedureTransactionIdentity"))
            check("decode_raw_length",
                  decode_response.get("rawLength") == len(n1_bytes),
                  {"decoded": decode_response.get("rawLength"),
                   "hostMaterialBytes": len(n1_bytes)})
            check("full_procedure_goal_pass",
                  mutation_phase.get("finalStatus") == RunnerStatus.GOAL_PASS,
                  [mutation_phase.get("finalStatus"),
                   mutation_phase.get("finalCode")])
    else:
        check("mutation_phase_run", False, "mutation phase not executed")

    # ------------------------------------------------------------------
    # Corrected decode gate + positive-route evidence (harness-only checks
    # over real facts: the real Provider decode output, the real Host trace
    # and the real Owner receipt/commit).
    # ------------------------------------------------------------------
    gate_evaluations = [
        item for item in predicate_evaluator.evaluations
        if item.get("predicate") == "pdu.modify.n1_request_admitted"
    ]
    decode_gate = gate_evaluations[-1] if gate_evaluations else {}
    gate_detail = decode_gate.get("detail") or {}
    gate_conditions = gate_detail.get("conditions") or {}
    gate_observed = gate_detail.get("observed") or {}
    phase_for_gate = mutation_phase or {}
    decode_frame = phase_for_gate.get("decodeProviderResponse") or {}
    decode_object = decode_frame.get("response") or {}
    decode_header = decode_object.get("header") or {}
    decode_qualification = decode_object.get("qualification") or {}
    decode_projection = decode_object.get("projection") or {}
    decode_flows = decode_projection.get("requestedQosFlows")
    decode_flows = decode_flows if isinstance(decode_flows, list) else []
    gate_expected_conditions = {
        "protocol_is_nas_5gsm",
        "status_is_success",
        "messageType_is_modify_request",
        "lifecycle_is_modify",
        "direction_is_ue_to_network",
        "qualification_qualified_true",
        "header_present",
        "header_psi_equals_pduSessionId",
        "requestedQosFlows_present",
        "requestedQosFlows_size_one",
        "requestedQosHasUnauthorizedFiveQi_absent_or_false",
    }
    check("n1_material_digest_recorded",
          isinstance(n1_digest, str) and n1_digest.startswith("sha256:")
          and len(n1_bytes) > 0 and decode_object.get("rawLength") == len(n1_bytes),
          {"sha256": n1_digest, "bytes": len(n1_bytes),
           "decodedRawLength": decode_object.get("rawLength")})
    if n1_expected:
        check("n1_material_digest_matches_expected",
              n1_digest == "sha256:" + n1_expected,
              {"actual": n1_digest, "expected": "sha256:" + n1_expected})
    check("decode_gate_predicate_evaluated",
          len(gate_evaluations) == 1,
          {"evaluations": len(gate_evaluations)})
    check("decode_gate_argument_expressions_corrected",
          decode_gate.get("argumentExpressions")
          == ["decode_n1.observation.output", "inputs.pduSessionId"],
          decode_gate.get("argumentExpressions"))
    check("decode_gate_condition_set_matches_corrected_cel",
          set(gate_conditions) == gate_expected_conditions,
          {"extra": sorted(set(gate_conditions) - gate_expected_conditions),
           "missing": sorted(gate_expected_conditions - set(gate_conditions))})
    check("decode_gate_all_conditions_true",
          len(gate_conditions) == len(gate_expected_conditions)
          and all(gate_conditions.values()),
          {"conditions": gate_conditions,
           "failedConditions": gate_detail.get("failedConditions")})
    check("decode_gate_outcome_pass", decode_gate.get("outcome") == "PASS",
          decode_gate.get("outcome"))
    check("decode_status_success", decode_object.get("status") == "SUCCESS",
          decode_object.get("status"))
    check("decode_qualified_true",
          isinstance(decode_qualification, _Mapping)
          and decode_qualification.get("qualified") is True,
          _jsonable(decode_qualification))
    check("decode_no_unauthorized_fiveqi",
          ("requestedQosHasUnauthorizedFiveQi" not in decode_projection)
          or decode_projection.get("requestedQosHasUnauthorizedFiveQi") is False,
          {"present": "requestedQosHasUnauthorizedFiveQi" in decode_projection,
           "value": decode_projection.get("requestedQosHasUnauthorizedFiveQi")})
    check("decode_exactly_one_requested_qos_flow",
          len(decode_flows) == 1, {"count": len(decode_flows)})
    check("decode_real_header_matches_run_input",
          decode_header.get("pduSessionIdentity") == args.psi
          and decode_object.get("protocol") == "NAS_5GSM"
          and decode_object.get("messageType")
          == "PDU_SESSION_MODIFICATION_REQUEST"
          and decode_object.get("messageTypeCode") == 201
          and decode_object.get("lifecycle") == "MODIFY"
          and decode_object.get("direction") == "UE_TO_NETWORK",
          {"protocol": decode_object.get("protocol"),
           "messageType": decode_object.get("messageType"),
           "messageTypeCode": decode_object.get("messageTypeCode"),
           "lifecycle": decode_object.get("lifecycle"),
           "direction": decode_object.get("direction"),
           "header": _jsonable(decode_header)})
    trace_for_gate = phase_for_gate.get("trace") or []
    decode_postcondition = [
        step for step in trace_for_gate
        if step.get("node") == "decode_n1"
        and (step.get("stage") or {}).get("kind") == "postcondition"
    ]
    check("trace_decode_postcondition_pass",
          bool(decode_postcondition)
          and decode_postcondition[-1]["stage"].get("code") == "PASS",
          [step.get("stage") for step in decode_postcondition])
    check("trace_reaches_apply_qos_delta",
          any(step.get("node") == "apply_qos_delta" for step in trace_for_gate),
          [step.get("node") for step in trace_for_gate])
    terminal_steps = [
        step for step in trace_for_gate
        if step.get("status") == RunnerStatus.GOAL_PASS
        and step.get("code") == "RUNNER_TERMINAL"
    ]
    terminal_detail = terminal_steps[-1].get("detail") if terminal_steps else None
    check("host_final_status_via_succeeded_route",
          terminal_detail == "outcome 'PASS' routes to terminal target 'SUCCEEDED'",
          {"terminalDetail": terminal_detail,
           "finalStatus": phase_for_gate.get("finalStatus"),
           "finalCode": phase_for_gate.get("finalCode")})
    check("host_terminal_not_via_reserved_failed_target",
          not any(step.get("detail")
                  == "outcome 'FAIL' routes to terminal target 'FAILED'"
                  for step in trace_for_gate),
          {"reservedFailedRoutes": sum(
              1 for step in trace_for_gate
              if step.get("detail")
              == "outcome 'FAIL' routes to terminal target 'FAILED'")})

    # Observation ONLY (explicitly not proof): the decoded integer N1 QoS
    # values and the Host-normalized Owner decimal-string parameters were
    # configured to coincide. CA-SL 1.6.0 CEL cannot prove this equality (no
    # array element access, no int<->decimal-string conversion, no cross-type
    # comparison), so the evidence records it as an observation.
    decoded_flow = decode_flows[0] if decode_flows else {}
    qos_target = {
        "qfi": args.qfi,
        "five_qi": args.five_qi,
        "gfbr_ul": args.gfbr_ul,
        "gfbr_dl": args.gfbr_dl,
        "mfbr_ul": args.mfbr_ul,
        "mfbr_dl": args.mfbr_dl,
    }

    def _same_decimal(integer_value, decimal_string) -> bool:
        return (isinstance(integer_value, int)
                and isinstance(decimal_string, str)
                and decimal_string.isdigit()
                and integer_value == int(decimal_string))

    value_coincidence = {
        "qfi": _same_decimal(decoded_flow.get("qfi"), qos_target["qfi"]),
        "gfbr_ul": _same_decimal(decoded_flow.get("gfbrUplinkBps"),
                                 qos_target["gfbr_ul"]),
        "gfbr_dl": _same_decimal(decoded_flow.get("gfbrDownlinkBps"),
                                 qos_target["gfbr_dl"]),
        "mfbr_ul": _same_decimal(decoded_flow.get("mfbrUplinkBps"),
                                 qos_target["mfbr_ul"]),
        "mfbr_dl": _same_decimal(decoded_flow.get("mfbrDownlinkBps"),
                                 qos_target["mfbr_dl"]),
        "five_qi_present_in_n1": "fiveQiWithoutAuthorization" in decoded_flow
        or "fiveQi" in decoded_flow,
    }
    check("n1_and_owner_values_coincide_observation_only",
          all(value_coincidence[name] for name in
              ("qfi", "gfbr_ul", "gfbr_dl", "mfbr_ul", "mfbr_dl")),
          {"decodedRequestedQosFlow": _jsonable(decoded_flow),
           "ownerQosTarget": qos_target,
           "coincidence": value_coincidence,
           "claimedAsProof": False,
           "note": "observation only; CA-SL 1.6.0 CEL cannot express the "
                   "decoded-integer vs Owner-decimal-string equality"})

    evidence["decodeGate"] = {
        "predicate": "pdu.modify.n1_request_admitted",
        "correctedCelSource": "ca-skills PR #105 head 41c1987 "
                              "skills/modify-pdu-session-mas/assurance/"
                              "predicates.yaml",
        "evaluation": _jsonable(decode_gate),
        "expectedConditions": sorted(gate_expected_conditions),
    }
    evidence["n1Material"]["requestedQosFlows"] = _jsonable(decode_flows)
    evidence["positiveObservation"] = {
        "decodedRequestedQosFlow": _jsonable(decoded_flow),
        "ownerOperationQosTarget": qos_target,
        "coincidence": value_coincidence,
        "claimedAsProof": False,
        "notProven": "decode -> Owner value equality is NOT proven: the frozen "
                     "CA-SL 1.6.0 CEL profile has no array element access and "
                     "no int<->decimal-string conversion/ comparison, so the "
                     "decoded integer QFI/GFBR/MFBR cannot be bound to the "
                     "Owner decimal-string parameters.",
        "unitNote": "The scenario expresses the Mock AMF request bit rates in "
                    "kbps (200/400, 500/1000); the Owner parameters are bit/s "
                    "decimal strings (200000/400000, 500000/1000000) and the "
                    "Provider decode projects bps integers. The values coincide "
                    "numerically by construction; that is an observation, not "
                    "a semantic proof by the Skill language.",
    }
    evidence["findings"] = [
        {
            "id": "HOST_RUNNER_RESERVED_FAILED_TARGET_IS_TERMINAL_SUCCESS",
            "observation": (
                "Pre-existing Host Runner behavior: an undeclared route target "
                "such as the CA-SL reserved sentinel 'FAILED' is treated by "
                "`_route_to` as a terminal target and yields "
                "RunnerStatus.GOAL_PASS / RUNNER_TERMINAL. This E2E does not "
                "modify that behavior."),
            "impactOnThisRun": (
                "None on the positive verdict: this run's terminal route is "
                "the declared 'PASS -> SUCCEEDED' route (verified by check "
                "host_final_status_via_succeeded_route) after the Owner "
                "mutation COMMITTED, so the goal-pass status is reached by the "
                "success path, not by the reserved FAILED mapping."),
            "hostSource": (
                "src/ca_agent_next/runtime/procedure.py (_route_to; "
                "official semantics comment: 'an undeclared target is a "
                "terminal target')"),
            "positiveRunTerminalDetail": terminal_detail,
        },
    ]

    failed = [item for item in checks if not item["ok"]]
    evidence["checks"] = checks
    evidence["failedChecks"] = [item["check"] for item in failed]
    evidence["verdict"] = "PASS" if not failed else "FAIL"
    evidence["predicateEvaluations"] = _jsonable(predicate_evaluator.evaluations)
    (out / "host-run.json").write_text(
        json.dumps(_jsonable(evidence), indent=2) + "\n", encoding="utf-8")
    (out / "decode-provider-response.json").write_text(
        json.dumps(_jsonable(decode_frame), indent=2) + "\n", encoding="utf-8")
    (out / "provider-frames.json").write_text(
        json.dumps({"invocations": _jsonable(driver.invocations),
                    "responses": _jsonable(driver.responses)},
                   indent=2) + "\n", encoding="utf-8")
    (out / "n1-modify-request.n1").write_bytes(n1_bytes)
    (out / "n1-sha256.txt").write_text(
        f"{n1_digest.removeprefix('sha256:')}  n1-modify-request.n1\n"
        f"bytes={len(n1_bytes)}\nhex={n1_bytes.hex()}\n"
        f"decoded_provider_sha256=<see decode-provider-response.json>\n",
        encoding="utf-8")
    (out / "decode-gate-evaluations.json").write_text(
        json.dumps(_jsonable(gate_evaluations), indent=2) + "\n",
        encoding="utf-8")
    active_phase = (
        evidence["phases"].get(args.phase)
        or evidence["phases"].get("full")
        or evidence["phases"].get("mutation")
        or {}
    )
    print(json.dumps({
        "verdict": evidence["verdict"],
        "failedChecks": evidence["failedChecks"],
        "phase": args.phase,
        "finalStatus": active_phase.get("finalStatus"),
        "finalCode": active_phase.get("finalCode"),
        "originalInvocationId": active_phase.get("originalInvocationId"),
        "receiptState": (active_phase.get("ownerReceipt") or {}).get("state"),
        "commitState": (active_phase.get("ownerCommit") or {}).get("commitState"),
        "n1Sha256": n1_digest,
        "decodeStatus": decode_object.get("status"),
        "decodeQualified": decode_qualification.get("qualified"),
        "decodeGateOutcome": decode_gate.get("outcome"),
    }, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
