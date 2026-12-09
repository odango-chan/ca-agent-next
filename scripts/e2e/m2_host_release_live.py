#!/usr/bin/env python3
"""M2 round-5: Host-driven **Release** Procedure E2E, real Host -> Provider -> Owner.

The complete formal CA-SL 1.6.0 release Procedure is executed by the real Host
runtime. Because a release is event-driven (the AMF-side peer sends the UE
release request, then the Release Complete and the N2 release response), the
Host Procedure is driven across those real events by a minimal h2c Nsmf
UpdateSMContext **test facade** (harness component, not product code, not a
second runtime):

  Mock AMF --UpdateSMContext(0xD1)--> facade --> Host Procedure
      admit_request (predicate) -> decode_n1 (REAL Provider READ over the real
      0xD1 bytes) -> build_command (REAL Owner SSM.BUILD_RELEASE_COMMAND through
      the Provider: Owner builds N1 0xD3 + N2 PDU_RES_REL_CMD)
      => facade returns the REAL built N1/N2 command to the Mock AMF
  Mock AMF --UpdateSMContext(0xD4)--> facade -> Host confirm_n1 (REAL Owner)
  Mock AMF --UpdateSMContext(N2 release response)--> facade -> Host confirm_n2
      -> delete_policy -> delete_user_plane -> emit_release_event
      -> release_context -> SUCCEEDED

All seven mutations go through the Host journal/gateway and the real Provider;
the READs are not journaled. No receipt, byte or predicate is fabricated.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import shutil
import ssl
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "scripts" / "e2e"))

import yaml  # noqa: E402

from ca_agent_next.artifacts import ArtifactLimits  # noqa: E402
from ca_agent_next.plugins import (  # noqa: E402
    PluginManager,
    ProviderBindingSpec,
    ProviderLimits,
    ProviderV2Config,
    StdioProviderV2Driver,
)
from ca_agent_next.plugins.provider_v2 import ArtifactSlotSpec  # noqa: E402
from ca_agent_next.runtime import (  # noqa: E402
    ActionBoundary,
    DemoOriginalInvocationIds,
    MutationIdentity,
    OwnerScope,
    TransactionIdentity,
    DemoOwnerContext,
    InMemoryInvocationJournal,
    OwnerIdentity,
    OwnerOutcomeStatus,
    OwnerScope,
    ProviderOwnerEvidenceSource,
    RunnerStatus,
    assemble_demo_path_from_run,
    verify_procedure_bindings,
)
from ca_agent_next.runtime.provider_bindings import load_runtime_bindings  # noqa: E402
from ca_agent_next.skills import ResolverRun, SkillImporter  # noqa: E402
from ca_agent_next.skills._assurance import (  # noqa: E402
    assurance_digest,
    validate_assurance,
)
from ca_agent_next.skills._assurance_preflight import (  # noqa: E402
    preflight_compiler2_artifact,
)
from ca_agent_next.skills._compiler2_artifact import load_compiler2_layout  # noqa: E402

import m2_host_modify_live as common  # noqa: E402

ARTIFACTS = REPO / "tests" / "e2e" / "artifacts" / "ca-sl-1.6.0"


def _mas_installed_package():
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
    from ca_agent_next.skills._assurance import InstalledPackage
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
FIXTURES = REPO / "tests" / "fixtures"
SIDECAR = Path(os.environ.get(
    "M2_SIDECAR",
    str(REPO / "tests" / "e2e" / "artifacts" / "provider" / "runtime-bindings-owner160.yaml"),
))
MANIFEST_SCHEMA = FIXTURES / "compiler2" / "artifact-manifest.schema.json"
RELEASE_SKILL_ID = "release-pdu-session-mas"
RELEASE_ARTIFACT = ARTIFACTS / RELEASE_SKILL_ID
PROVIDER_ID = "ca-client-tools.sbi"
PROVIDER_VERSION = "1.1.0-dev"
PROVIDER_CATALOG_VERSION = "3"
PROVIDER_EXECUTABLE = os.environ.get(
    "M2_PROVIDER_BINARY", "/tmp/provider-live/ca-client-tools")
EXPECTED_OWNER_BUILD_IDENTITY = (
    "sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b")
NAS_MEDIA = "application/vnd.3gpp.5gnas"
NGAP_MEDIA = "application/vnd.3gpp.ngap"

#: release Procedure capabilities in execution order (from the formal artifact).
RELEASE_MUTATIONS = (
    "mas.ssm.n1.release.build",
    "mas.ssm.n1.release.confirm.n1",
    "mas.ssm.n1.release.confirm.n2",
    "mas.pa.sm.policy.delete",
    "mas.upn.up.session.delete",
    "mas.se.release-event-marker.write",
    "mas.sc.context.release",
)
NAS_DECODE_CAPABILITY = "protocol.nas.5gsm.decode"
NGAP_DECODE_CAPABILITY = "protocol.ngap.n2-sm-transfer.decode"
#: Public Provider v3 READ Tools (contracts/provider-bindings/v3): codec READs
#: are public Provider Tools, not v1 sidecar mutation bindings.
READ_CODECS = {
    NAS_DECODE_CAPABILITY: (
        "ca-client-tools.codec.nas.5gsm.decode",
        "protocol.nas.5gsm.decode",
    ),
    NGAP_DECODE_CAPABILITY: (
        "ca-client-tools.codec.ngap.n2-sm-transfer.decode",
        "protocol.ngap.n2-sm-transfer.decode",
    ),
}


def sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------
# Multipart (application/related) helpers - the Mock AMF wire format.
# ---------------------------------------------------------------------------


def parse_multipart(content_type: str, body: bytes) -> tuple[dict, dict[str, dict]]:
    if "boundary=" not in content_type:
        raise ValueError("no multipart boundary")
    boundary = content_type.split("boundary=", 1)[1].strip().strip('"')
    marker = b"--" + boundary.encode()
    parts: dict[str, dict] = {}
    root: dict = {}
    chunks = body.split(marker)
    for chunk in chunks:
        chunk = chunk.strip(b"\r\n")
        if not chunk or chunk == b"--":
            continue
        if chunk.startswith(b"--"):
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


def build_multipart(parts: list[tuple[str, str, bytes]]) -> tuple[str, bytes]:
    boundary = "m2hostrelease" + hashlib.sha256(
        os.urandom(16)).hexdigest()[:24]
    body = b""
    for content_id, media_type, payload in parts:
        body += b"--" + boundary.encode() + b"\r\n"
        body += f"Content-Id: {content_id}\r\n".encode()
        body += f"Content-Type: {media_type}\r\n\r\n".encode()
        body += payload + b"\r\n"
    body += b"--" + boundary.encode() + b"--\r\n"
    return f'multipart/related; type="application/json"; boundary={boundary}', body


def part_by_media(parts: dict[str, dict], media_type: str) -> bytes | None:
    for record in parts.values():
        if record["mediaType"] == media_type:
            return record["data"]
    return None


# ---------------------------------------------------------------------------
# Host Procedure orchestration
# ---------------------------------------------------------------------------


def host_observation_payload(observations: dict, node_id: str):
    """Raw Provider result recorded for one observation node."""
    records = [
        value for value in dict(observations or {}).values()
        if hasattr(value, "get") and value.get("__node") == node_id
    ]
    return records[-1] if records else None


def host_observation_outputs(observations: dict, node_id: str) -> dict:
    """Provider observation outputs recorded for one operation node."""
    records = [
        value for value in dict(observations or {}).values()
        if hasattr(value, "get") and value.get("__node") == node_id
    ]
    if not records:
        return {}
    payload = records[-1]
    response = payload.get("response")
    if not hasattr(response, "get"):
        return {}
    observation = response.get("observation")
    if not hasattr(observation, "get"):
        return {}
    return dict(observation.get("outputs") or {})


class _ProviderCorrelationIdentity:
    """Per-mutation identity whose transaction correlation is the Owner-observable
    echo of that mutation's Provider idempotency key.

    The Provider derives ``sha256(JSON([deploymentId, ownerInstanceId,
    originalInvocationId]))``; the Owner stores it in a 64-byte C buffer with
    ``ogs_cpystrn`` (size-1 copy), so the real receipt carries the 63-char prefix.
    The journal records exactly that Owner-observable correlation, never an
    invented one; each of the seven mutations gets its own value.
    """

    __slots__ = ("_context", "_run", "_counter", "_deployment_id",
                 "_owner_instance_id", "_prefix")

    def __init__(self, context, run, deployment_id: str,
                 owner_instance_id: str, prefix: str = "demo-orig") -> None:
        self._context = context
        self._run = run
        self._counter = 0
        self._deployment_id = deployment_id
        self._owner_instance_id = owner_instance_id
        self._prefix = prefix

    def for_stage(self, *, run_id, skill_id, node_id, stage, capability_id,
                  catalog_generation, correlation_id):
        callable_id = self._context.callable_by_capability.get(capability_id)
        if not isinstance(callable_id, str) or not callable_id:
            raise RuntimeError(f"no Callable for {capability_id}")
        self._counter += 1
        original = f"{self._prefix}-{self._counter}"
        owner_correlation = common._provider_idempotency_key(
            self._deployment_id, self._owner_instance_id, original)[:63]
        return MutationIdentity(
            run_id=run_id, skill_id=skill_id, node_id=node_id, stage=stage,
            capability_id=capability_id, callable_id=callable_id,
            binding_dependency_id=self._context.binding_dependency_id,
            binding_stable_package_id=self._context.binding_stable_package_id,
            assurance_digest=self._context.assurance_digest,
            catalog_generation=catalog_generation,
            scope=OwnerScope(
                supi=self._context.scope.supi,
                psi=self._context.scope.psi,
                session_ref=self._context.scope.session_ref,
                session_generation=self._run.release_generation_state,
                sm_context_ref=self._context.scope.sm_context_ref,
            ),
            transaction=TransactionIdentity(correlation_id=owner_correlation),
            owner=self._context.owner,
        )


class HostReleaseRun:
    """The real Host path for one release Procedure plus its journal."""

    #: The #221 Runner forwards the compiled predicate declarations (id plus
    #: argument expressions) only to evaluators that opt in.
    supports_predicate_specs = True

    def __init__(self, args: argparse.Namespace, out: Path) -> None:
        self.args = args
        self.out = out
        self.loaded = self._load_artifact()
        self.assurance = self.loaded["assurance"]
        self.release_txn = args.release_txn
        self.n1_request: bytes | None = None
        self.n1_complete: bytes | None = None
        self.n2_response: bytes | None = None
        self.phase = "await_release_request"
        self.finished = False
        self.failure: str | None = None
        self.trace_phases: list[dict[str, Any]] = []
        self.composition = None
        self.bound_inputs: dict[str, Any] = {}
        self.cursor = None
        self.journal = InMemoryInvocationJournal()
        self.release_generation_state = "0"
        self.driver: common.RecordingProviderDriver | None = None
        self.manager: PluginManager | None = None
        self._start_provider()

    # -- Host import / assurance / preflight --------------------------------
    def _load_artifact(self) -> dict[str, Any]:
        official_schema = json.loads(MANIFEST_SCHEMA.read_text(encoding="utf-8"))
        manifest_bytes = (RELEASE_ARTIFACT / "manifest.json").read_bytes()
        output_files = {
            path.relative_to(RELEASE_ARTIFACT).as_posix(): path.read_bytes()
            for path in sorted(RELEASE_ARTIFACT.rglob("*"))
            if path.is_file() and path.name != "manifest.json"
        }
        layout = load_compiler2_layout(
            manifest_bytes, output_files, official_manifest_schema=official_schema)
        tmp = Path(tempfile.mkdtemp(prefix="m2-release-package-"))
        try:
            package_root = tmp / RELEASE_SKILL_ID
            package_root.mkdir()
            shutil.copyfile(
                ARTIFACTS / "skills" / RELEASE_SKILL_ID / "SKILL.md",
                package_root / "SKILL.md")
            candidate = SkillImporter.import_package(package_root)
        finally:
            shutil.rmtree(tmp, True)
        runtime = common.PortRuntime()
        installed = {
            "mas": _mas_installed_package(),
            "provider": common.package_json_installed(
                "provider",
                ARTIFACTS / "installed" / "provider-interface-3.0.0" / "package.json"),
            "host-context": common.package_json_installed(
                "host-context",
                ARTIFACTS / "installed" / "host-context-1.6.0-CANDIDATE" / "package.json"),
        }
        assurance = validate_assurance(
            candidate, layout, manifest_bytes=manifest_bytes,
            installed_packages=installed, when_runtime=runtime)
        preflight = preflight_compiler2_artifact(
            ARTIFACTS / "skills" / RELEASE_SKILL_ID,
            manifest_bytes=manifest_bytes, output_files=output_files,
            official_manifest_schema=official_schema)
        procedure_path = layout.skills[RELEASE_SKILL_ID].procedure_path
        procedure_document = json.loads(
            layout.output_files[procedure_path].decode("utf-8"))
        return {
            "candidate": candidate,
            "assurance": assurance,
            "assurance_digest": assurance_digest(assurance),
            "procedure_document": procedure_document,
            "manifestSha256": sha256(manifest_bytes),
            "outputDigests": {p: sha256(d) for p, d in output_files.items()},
            "preflightSkill": preflight.skill_id,
            "whenLoads": runtime.loads,
        }

    # -- provider deployment -------------------------------------------------
    def _start_provider(self) -> None:
        self.owner_context = common.build_owner_context(
            self.assurance,
            supi=self.args.supi, psi=self.args.psi,
            session_ref=self.args.session_ref,
            session_generation="0",
            sm_context_ref=self.args.sm_context_ref,
            deployment_id="urn:connectionagent:deployment:ac-lab",
            owner_instance_id="urn:openamsm:owner-instance:smf-local-wsl",
        )
        sidecar = yaml.safe_load(SIDECAR.read_text(encoding="utf-8"))
        self.package = load_runtime_bindings(sidecar)
        self.bindings = verify_procedure_bindings(
            procedure_document=self.loaded["procedure_document"],
            package=self.package,
            owner_context=self.owner_context,
        )
        specs = []
        for capability, binding in self.bindings.items():
            if binding.effect == "MUTATION":
                specs.append(ProviderBindingSpec(
                    binding.owner_callable_id, binding.backend_operation_id,
                    effect="MUTATION"))
        specs.append(ProviderBindingSpec(
            READ_CODECS[NAS_DECODE_CAPABILITY][0],
            READ_CODECS[NAS_DECODE_CAPABILITY][1],
            effect="READ",
            input_slots=(ArtifactSlotSpec(
                pointer="/n1_sm", slot="n1Message",
                media_type=NAS_MEDIA, required=True),)))
        specs.append(ProviderBindingSpec(
            READ_CODECS[NGAP_DECODE_CAPABILITY][0],
            READ_CODECS[NGAP_DECODE_CAPABILITY][1],
            effect="READ",
            input_slots=(ArtifactSlotSpec(
                pointer="/n2_sm", slot="n2Message",
                media_type=NGAP_MEDIA, required=True),)))
        artifact_root = Path(os.environ.get(
            "M2_ARTIFACT_ROOT") or tempfile.mkdtemp(prefix="m2-release-artifacts-"))
        config = ProviderV2Config(
            provider_id=PROVIDER_ID,
            provider_version=PROVIDER_VERSION,
            catalog_version=PROVIDER_CATALOG_VERSION,
            executable=PROVIDER_EXECUTABLE,
            args=("provider", "serve"),
            bindings=tuple(specs),
            limits=ProviderLimits(max_call_duration_ms=30000),
            artifact_limits=ArtifactLimits(
                max_artifact_bytes=1024 * 1024,
                max_aggregate_bytes=2 * 1024 * 1024,
                max_attachments=4,
                request_timeout_ms=3000,
                ttl_seconds=600.0),
            artifact_root=artifact_root,
            initialize_timeout=15.0,
            request_timeout=30.0,
            shutdown_timeout=5.0,
            host_instance_id="host-m2-release-20261208",
            provider_instance_id="provider-m2-release-20261208",
        )
        self.driver = common.RecordingProviderDriver(config)
        self.manager = PluginManager(object())
        self.manager.register_driver(self.driver)
        self.boundary = ActionBoundary(
            self.manager,
            plugin_id=PROVIDER_ID,
            capability_bindings={
                **{
                    capability: binding.owner_callable_id
                    for capability, binding in self.bindings.items()
                },
                **{
                    capability: callable_id
                    for capability, (callable_id, _backend) in READ_CODECS.items()
                },
            },
        )

    # -- Host-side argument binding + private material ----------------------
    def _resolve_expression(self, expression: str, bound: dict, observations: dict):
        if expression.startswith("inputs."):
            current: Any = bound
            for part in expression[len("inputs."):].split("."):
                if not hasattr(current, "get") or part not in current:
                    return None
                current = current[part]
            return current
        node_id = expression.split(".", 1)[0]
        if expression.endswith(".observation.output"):
            return host_observation_payload(observations, node_id)
        outputs = host_observation_outputs(observations, node_id)
        if expression.endswith(".operation.output"):
            return outputs
        remainder = expression.split(".", 1)[1] if "." in expression else ""
        if not remainder:
            return outputs
        suffix = remainder
        for prefix in ("operation.output.", "observation.output."):
            if suffix.startswith(prefix):
                suffix = suffix[len(prefix):]
                break
        current = outputs
        for part in suffix.split("."):
            if not hasattr(current, "get") or part not in current:
                return None
            current = current[part]
        return current

    def _binder(self, arguments, bound_inputs, observations):
        resolved: dict[str, Any] = {}
        for name, value in arguments.items():
            if isinstance(value, str) and (
                    value.startswith("inputs.") or
                    "operation.output" in value or "observation.output" in value):
                resolved[name] = self._resolve_expression(
                    value, dict(bound_inputs), observations)
            else:
                resolved[name] = value
        return resolved

    def _private_arguments(self, capability_id: str) -> dict[str, Any]:
        """Host-owned private arguments that are never Skill/LLM/caller input."""
        if capability_id == "mas.ssm.n1.release.build":
            return {"release_txn": self.release_txn}
        if capability_id == NGAP_DECODE_CAPABILITY:
            return {"n2_root": "PDUSessionResourceReleaseCommandTransfer"}
        return {}

    def _binder_with_private(self, arguments, bound_inputs, observations):
        resolved = self._binder(arguments, bound_inputs, observations)
        capability = self._current_capability
        if capability:
            resolved.update(self._private_arguments(capability))
        # The published typed MAS contract declares pti as a decimal string
        # (PTI is bound by the Owner inside the transaction); the Run Context
        # carries it as an integer. Normalize only this declared wire type.
        if capability == "mas.ssm.n1.release.build" and "pti" in resolved:
            resolved["pti"] = str(resolved["pti"])
        # The Owner publishes the release generation in the build command output;
        # from then on every release op's receipt carries that generation as its
        # sessionGeneration (the same explicit release_generation input). Track the
        # real published value so the journal identity matches the real receipt.
        build_outputs = host_observation_outputs(
            observations, "build_command")
        generation = build_outputs.get("release_generation")
        if isinstance(generation, str) and generation:
            self.release_generation_state = generation
        return resolved

    # -- predicates (value-based; SR-013 CEL runtime remains external) ------
    def evaluate(self, *, run_id, node_id, kind, predicates,
                 action_observations, stage_evidence, inputs=None):
        stage_evidence = dict(stage_evidence or {})
        specs = stage_evidence.get("predicateSpecs") or tuple(
            (p, ()) for p in predicates)
        bound = dict(inputs or {})

        def output_of(node: str):
            records = [
                value for value in dict(action_observations or {}).values()
                if hasattr(value, "get") and value.get("__node") == node
            ]
            if not records:
                return None
            payload = records[-1]
            response = payload.get("response")
            if not hasattr(response, "get"):
                return None
            if "observation" in response:
                return dict(response["observation"].get("outputs") or {})
            return dict(response)

        unknown = False
        for predicate_id, expressions in specs:
            values = [self._resolve_expression(e, bound, action_observations)
                      for e in expressions]
            if any(v is None for v in values):
                unknown = True
                continue
            if predicate_id == "release.request.admitted":
                supi, psi, entry_kind, trigger = values[0], values[1], values[2], values[3]
                ok = (isinstance(supi, str) and supi.startswith("imsi-")
                      and isinstance(psi, int) and 1 <= psi <= 15
                      and entry_kind in ("UE_INITIATED", "AMF_INITIATED",
                                         "NETWORK_TRIGGERED")
                      and isinstance(trigger, int) and 0 <= trigger <= 15)
                if not ok:
                    return "FAIL"
            elif predicate_id == "release.n1_request_admitted":
                output, psi = values[0], values[1]
                if not hasattr(output, "get"):
                    unknown = True
                    continue
                response = output.get("response")
                if not hasattr(response, "get"):
                    unknown = True
                    continue
                header = response.get("header") or {}
                qualification = response.get("qualification") or {}
                if (response.get("messageType") != "PDU_SESSION_RELEASE_REQUEST"
                        or header.get("pduSessionIdentity") != psi
                        or not (isinstance(qualification, dict)
                                and qualification.get("structuralParse") is True)
                        or not isinstance(response.get("rawLength"), int)
                        or response["rawLength"] <= 0):
                    return "FAIL"
            elif predicate_id == "release.command_built":
                outputs = values[0] if hasattr(values[0], 'get') else output_of("build_command")
                if not hasattr(outputs, 'get'):
                    unknown = True
                    continue
                for key in ("n1_sm_hex", "n2_sm_hex", "release_txn",
                            "release_generation", "release_phase"):
                    if not outputs.get(key):
                        return "FAIL"
                if outputs.get("release_phase") != "command_built":
                    return "FAIL"
                for key, length in (("n1_sm_hex", "n1"), ("n2_sm_hex", "n2")):
                    value = outputs.get(key) or ""
                    if len(value) % 2 or len(value) == 0:
                        return "FAIL"
                    try:
                        bytes.fromhex(value)
                    except ValueError:
                        return "FAIL"
            elif predicate_id == "release.n2_command_built":
                output, build_outputs = values[0], values[1]
                if not hasattr(output, "get"):
                    unknown = True
                    continue
                response = output.get("response")
                if not hasattr(response, "get"):
                    unknown = True
                    continue
                if response.get("status") not in ("SUCCESS", "PARTIAL",
                                                  "NOT_QUALIFIED"):
                    return "FAIL"
                qualification = response.get("qualification") or {}
                if not (isinstance(qualification, dict)
                        and qualification.get("structuralParse") is True):
                    return "FAIL"
            elif predicate_id in ("release.n1_confirmed", "release.n2_confirmed"):
                outputs = values[0] if hasattr(values[0], 'get') else None
                if outputs is None:
                    unknown = True
                    continue
                expected = "1"
                if predicate_id == "release.n1_confirmed":
                    if str(outputs.get("n1_released")) != expected:
                        return "FAIL"
                else:
                    if str(outputs.get("n2_released")) != expected:
                        return "FAIL"
            elif predicate_id == "release.policy_deleted":
                outputs = values[0] if hasattr(values[0], 'get') else None
                if outputs is None or not hasattr(outputs, 'get') or str(outputs.get("terminated")) != "1":
                    return "FAIL"
            elif predicate_id == "release.user_plane_deleted":
                outputs = values[0] if hasattr(values[0], 'get') else None
                if outputs is None or not hasattr(outputs, 'get') or str(outputs.get("released")) != "1":
                    return "FAIL"
            elif predicate_id == "release.event_marker_written":
                outputs = values[0] if hasattr(values[0], 'get') else None
                if outputs is None or not hasattr(outputs, 'get') or str(outputs.get("last_event")) != "1":
                    return "FAIL"
            elif predicate_id == "release.completed":
                outputs, n1_out, n2_out = values[0], values[1], values[2]
                if not all(hasattr(v, 'get') for v in (outputs, n1_out, n2_out)):
                    unknown = True
                    continue
                if (outputs.get("lifecycle") != "RELEASING"
                        or str(outputs.get("user_plane_ready")) != "0"):
                    return "FAIL"
                if str(n1_out.get("n1_released")) != "1" or str(n2_out.get("n2_released")) != "1":
                    return "FAIL"
            else:
                unknown = True
        return "UNKNOWN" if unknown else "PASS"

    # -- assembly ------------------------------------------------------------
    def _assemble(self):
        self._current_capability = None

        def material(capability_id):
            if capability_id == NAS_DECODE_CAPABILITY:
                return lambda observations: {"n1Message": self.n1_request}
            if capability_id == NGAP_DECODE_CAPABILITY:
                def dynamic(observations):
                    outputs = host_observation_outputs(observations, "build_command")
                    n2_hex = outputs.get("n2_sm_hex") or ""
                    return {"n2Message": bytes.fromhex(n2_hex)}
                return dynamic
            return None

        def _built_n2_bytes():
            outputs = host_observation_outputs(
                dict(getattr(self.cursor, "observations", {}) or {}),
                "build_command",
            )
            return bytes.fromhex(outputs.get("n2_sm_hex") or "")

        materials = common.StaticObservationMaterials(
            {
                NAS_DECODE_CAPABILITY: {
                    "n1Message": {
                        "mediaType": NAS_MEDIA,
                        "data": lambda: self.n1_request or b"",
                    },
                },
                NGAP_DECODE_CAPABILITY: {
                    "n2Message": {
                        "mediaType": NGAP_MEDIA,
                        "data": _built_n2_bytes,
                    },
                },
            }
        )
        self.composition = assemble_demo_path_from_run(
            boundary=self.boundary,
            run=ResolverRun(
                run_id="run-m2-release-1",
                protocol_identity="nsmf.event",
                correlation_id=self.release_txn,
                catalog_generation=1,
                skill_id=self.assurance.skill_id,
                artifact_ref="artifact://ca-sl-1.6.0/release-pdu-session-mas",
                node_position="release",
                wait_position=None,
                assurance_digest=self.loaded["assurance_digest"],
            ),
            assurance=self.assurance,
            procedure_document=self.loaded["procedure_document"],
            owner_context=self.owner_context,
            predicates=self,
            journal=self.journal,
            owner_evidence=ProviderOwnerEvidenceSource(
                common.LiveProviderResponseSource(self.driver)),
            bindings=self.package,
            observation_materials=materials,
            argument_binder=self._binder_with_private,
            invocation_ids=DemoOriginalInvocationIds(
                prefix=self.args.invocation_prefix),
            mutation_identity=_ProviderCorrelationIdentity(
                self.owner_context,
                self,
                "urn:connectionagent:deployment:ac-lab",
                "urn:openamsm:owner-instance:smf-local-wsl",
                self.args.invocation_prefix),
        )
        self.runner = self.composition.runner
        self.context_inputs = {
            "request.supi": self.args.supi,
            "request.pduSessionId": self.args.psi,
            "request.pti": self.args.pti,
            "request.entryKind": "UE_INITIATED",
            "request.trigger": 1,
        }
        self.bound_inputs = dict(self.runner.bind_inputs(self.context_inputs))
        self.cursor = self.runner.initial_cursor()

    # -- stepping ------------------------------------------------------------
    def _next_stage(self):
        procedure = self.runner.procedure
        node = procedure.node(self.cursor.node_id)
        if node is None:
            return None
        if self.cursor.stage_index >= len(node.stages):
            return None
        return node.stages[self.cursor.stage_index]

    def _advance_until(self, stop_capability: str | None, phase: str,
                       max_steps: int = 30) -> bool:
        trace = []
        self._current_capability = None
        try:
            return self._advance_until_inner(stop_capability, phase, max_steps, trace)
        except Exception as error:
            self.trace_phases.append({
                "phase": phase, "trace": trace,
                "error": f"{type(error).__name__}: {error}"})
            raise

    def _advance_until_inner(self, stop_capability, phase, max_steps, trace) -> bool:
        for _ in range(max_steps):
            stage = self._next_stage()
            if stage is not None:
                self._current_capability = stage.capability_id
                if stop_capability and stage.kind == "operation" and \
                        stage.capability_id == stop_capability:
                    self.trace_phases.append({"phase": phase, "trace": trace,
                                              "stoppedBefore": stop_capability})
                    return True
            self._current_capability = stage.capability_id if stage else None
            step = self.runner.advance(self.cursor, bound_inputs=self.bound_inputs)
            trace.append({
                "node": self.cursor.node_id,
                "stage": stage.kind if stage else None,
                "capability": stage.capability_id if stage else None,
                "status": step.status,
                "code": step.code,
                "detail": step.detail,
            })
            self.cursor = step.cursor
            if step.status in (RunnerStatus.GOAL_PASS, RunnerStatus.FAILED,
                               RunnerStatus.REJECTED):
                self.trace_phases.append({"phase": phase, "trace": trace,
                                          "finalStatus": step.status,
                                          "finalCode": step.code})
                return step.status == RunnerStatus.GOAL_PASS
        raise RuntimeError(f"phase {phase} did not settle")

    # -- request handlers ----------------------------------------------------
    def handle_first_update(self, path: str, content_type: str, body: bytes):
        root, parts = parse_multipart(content_type, body)
        n1 = part_by_media(parts, NAS_MEDIA)
        if not n1:
            raise ValueError("release request has no N1 part")
        self.n1_request = n1
        self._assemble()
        ok = self._advance_until(
            stop_capability="mas.ssm.n1.release.confirm.n1", phase="release-request")
        if not ok:
            raise RuntimeError("Host release Procedure failed before confirm_n1")
        outputs = host_observation_outputs(
            dict(self.cursor.observations), "build_command")
        n1_hex = outputs.get("n1_sm_hex") or ""
        n2_hex = outputs.get("n2_sm_hex") or ""
        command = {
            "n1": bytes.fromhex(n1_hex),
            "n2": bytes.fromhex(n2_hex),
            "outputs": dict(outputs),
        }
        root = {
            "n1SmMsg": {"contentId": "5gnas-sm"},
            "n2SmInfoType": "PDU_RES_REL_CMD",
            "n2SmInfo": {"contentId": "ngap-sm"},
        }
        ct, payload = build_multipart([
            ("root", "application/json", json.dumps(root).encode()),
            ("5gnas-sm", NAS_MEDIA, command["n1"]),
            ("ngap-sm", NGAP_MEDIA, command["n2"]),
        ])
        self.phase = "await_n1_complete"
        return 200, {"content-type": ct}, payload, command

    def handle_n1_complete(self, path: str, content_type: str, body: bytes):
        root, parts = parse_multipart(content_type, body)
        n1 = part_by_media(parts, NAS_MEDIA)
        if not n1:
            raise ValueError("release complete has no N1 part")
        self.n1_complete = n1
        ok = self._advance_until(
            stop_capability="mas.ssm.n1.release.confirm.n2",
            phase="release-complete")
        if not ok:
            raise RuntimeError("Host release Procedure failed before confirm_n2")
        self.phase = "await_n2_response"
        return 204, {}, b"", {"bytes": len(n1), "sha256": sha256(n1)}

    def handle_n2_response(self, path: str, content_type: str, body: bytes):
        root, parts = parse_multipart(content_type, body)
        n2 = part_by_media(parts, NGAP_MEDIA)
        if not n2:
            raise ValueError("N2 release response has no NGAP part")
        self.n2_response = n2
        ok = self._advance_until(stop_capability=None, phase="n2-response")
        self.finished = True
        if not ok:
            raise RuntimeError("Host release Procedure did not reach SUCCEEDED")
        return 204, {}, b"", {"bytes": len(n2), "sha256": sha256(n2),
                              "n2SmInfoType": root.get("n2SmInfoType")}

    def handle_update(self, path: str, content_type: str, body: bytes):
        try:
            if self.phase == "await_release_request":
                status, headers, payload, command = self.handle_first_update(
                    path, content_type, body)
                return status, headers, payload
            if self.phase == "await_n1_complete":
                status, headers, payload, meta = self.handle_n1_complete(
                    path, content_type, body)
                return status, headers, payload
            if self.phase == "await_n2_response":
                status, headers, payload, meta = self.handle_n2_response(
                    path, content_type, body)
                return status, headers, payload
            return 409, {"content-type": "application/problem+json"}, json.dumps(
                {"title": "unexpectedUpdate", "status": 409}).encode()
        except Exception as error:  # noqa: BLE001 - facade must report, not crash
            self.failure = f"{type(error).__name__}: {error}"
            self.finished = True
            return 500, {"content-type": "application/problem+json"}, json.dumps(
                {"title": "hostProcedureFailed", "status": 500,
                 "detail": str(error)[:300]}).encode()

    # -- evidence ------------------------------------------------------------
    def evidence(self) -> dict[str, Any]:
        entries = dict(getattr(self.journal, "_entries", {}))
        mutation_rows = []
        for original_id, entry in entries.items():
            response = self.driver.responses.get(original_id)
            receipt = commit = None
            if isinstance(response, dict):
                observation = (response.get("response") or {}).get(
                    "observation") or {}
                receipt = observation.get("receipt")
                if isinstance(receipt, dict):
                    commit = receipt.get("commit")
            outcome = None
            outcome_error = None
            if receipt is not None:
                try:
                    outcome = self.composition.gateway.resolve_owner_outcome(
                        original_id,
                        ProviderOwnerEvidenceSource(
                            common.LiveProviderResponseSource(self.driver)).fetch(
                                original_id))
                except Exception as error:  # noqa: BLE001
                    outcome_error = f"{type(error).__name__}: {error}"
            mutation_rows.append({
                "originalInvocationId": original_id,
                "capabilityId": entry.capability_id,
                "callableId": entry.callable_id,
                "dispatchPhase": entry.dispatch_phase,
                "providerRequest": self.driver.invocations.get(original_id),
                "providerResponse": response,
                "receipt": receipt,
                "commit": commit,
                "ownerOutcome": common._jsonable(outcome) if outcome else None,
                "ownerOutcomeError": outcome_error,
                "committed": outcome is not None
                and outcome.status == OwnerOutcomeStatus.COMMITTED,
            })
        decode = {}
        for invocation_id, invocation in self.driver.invocations.items():
            if invocation.get("callableId") == READ_CODECS[NAS_DECODE_CAPABILITY][0]:
                decode["n1"] = {
                    "request": invocation,
                    "response": self.driver.responses.get(invocation_id)}
            if invocation.get("callableId") == READ_CODECS[NGAP_DECODE_CAPABILITY][0]:
                decode["n2Command"] = {
                    "request": invocation,
                    "response": self.driver.responses.get(invocation_id)}
        return {
            "verdict": "PASS" if (
                self.finished and self.failure is None
                and len(mutation_rows) == len(RELEASE_MUTATIONS)
                and all(row["committed"] for row in mutation_rows)
            ) else "FAIL",
            "failure": self.failure,
            "releaseTxn": self.release_txn,
            "import": {
                "skillId": self.loaded["candidate"].skill_id,
                "artifactManifestSha256": self.loaded["manifestSha256"],
                "assuranceDigest": self.loaded["assurance_digest"],
                "businessCapabilities": sorted(
                    self.assurance.business_capability_ids),
                "outputDigests": self.loaded["outputDigests"],
                "preflightSkill": self.loaded["preflightSkill"],
                "whenLoads": self.loaded["whenLoads"],
            },
            "bindings": {
                "bindingCount": len(self.package.bindings),
                "resolved": {
                    capability: {
                        "runtimeBindingId": binding.runtime_binding_id,
                        "backendOperationId": binding.backend_operation_id,
                        "ownerCallableId": binding.owner_callable_id,
                        "effect": binding.effect,
                    }
                    for capability, binding in self.bindings.items()
                },
            },
            "provider": {
                "executable": PROVIDER_EXECUTABLE,
                "availableCallables": list(self.driver.available_callables()),
                "statuses": {
                    binding.owner_callable_id: self.driver.binding_status(
                        binding.owner_callable_id)
                    for binding in self.bindings.values()
                },
            },
            "n1Request": {
                "bytes": len(self.n1_request or b""),
                "hex": (self.n1_request or b"").hex(),
                "sha256": sha256(self.n1_request or b""),
            },
            "n1Complete": {
                "bytes": len(self.n1_complete or b""),
                "hex": (self.n1_complete or b"").hex(),
                "sha256": sha256(self.n1_complete or b""),
            },
            "n2Response": {
                "bytes": len(self.n2_response or b""),
                "hex": (self.n2_response or b"").hex(),
                "sha256": sha256(self.n2_response or b""),
            },
            "decode": decode,
            "tracePhases": self.trace_phases,
            "journalEntries": common._jsonable(entries),
            "mutations": mutation_rows,
            "checks": self._checks(mutation_rows),
        }

    def _checks(self, rows):
        checks = []

        def check(name, ok, detail=""):
            checks.append({"check": name, "ok": bool(ok), "detail": common._jsonable(detail)})

        check("procedure_finished", self.finished and not self.failure, self.failure)
        check("seven_mutations", len(rows) == len(RELEASE_MUTATIONS),
              [row["capabilityId"] for row in rows])
        check("mutation_capability_set",
              sorted(row["capabilityId"] for row in rows) == sorted(RELEASE_MUTATIONS),
              sorted(row["capabilityId"] for row in rows))
        for row in rows:
            receipt = row["receipt"] or {}
            commit = row["commit"] or {}
            check(f"receipt_committed:{row['capabilityId']}",
                  receipt.get("phase") == "TERMINAL"
                  and receipt.get("state") == "COMMITTED"
                  and commit.get("commitState") == "COMMITTED"
                  and commit.get("originalInvocationId") == row["originalInvocationId"]
                  and row["committed"], {
                      "receiptId": receipt.get("receiptId"),
                      "state": receipt.get("state"),
                      "commitState": commit.get("commitState")})
        return checks


# ---------------------------------------------------------------------------
# Minimal h2c Nsmf UpdateSMContext server (harness component).
# ---------------------------------------------------------------------------


@dataclass
class _Request:
    headers: dict[str, str]
    body: bytes
    path: str


class H2Facade:
    def __init__(self, run: HostReleaseRun, host: str, port: int) -> None:
        import h2.config
        import h2.connection
        import h2.events

        self._h2 = h2
        self.run = run
        self.host = host
        self.port = port
        self._server = None

    async def _handle(self, reader: asyncio.StreamReader,
                      writer: asyncio.StreamWriter) -> None:
        h2 = self._h2
        config = h2.config.H2Configuration(client_side=False,
                                           header_encoding="utf-8")
        connection = h2.connection.H2Connection(config=config)
        connection.initiate_connection()
        writer.write(connection.data_to_send())
        await writer.drain()
        streams: dict[int, _Request] = {}
        try:
            while True:
                data = await reader.read(65536)
                if not data:
                    return
                events = connection.receive_data(data)
                for event in events:
                    if isinstance(event, h2.events.RequestReceived):
                        headers = {k: v for k, v in event.headers}
                        streams[event.stream_id] = _Request(
                            headers=headers, body=b"",
                            path=headers.get(":path", "/"))
                    elif isinstance(event, h2.events.DataReceived):
                        request = streams.get(event.stream_id)
                        if request is not None:
                            request.body += event.data
                        connection.acknowledge_received_data(
                            event.flow_controlled_length, event.stream_id)
                    elif isinstance(event, h2.events.StreamEnded):
                        request = streams.pop(event.stream_id, None)
                        if request is None:
                            continue
                        status, headers, body = self.run.handle_update(
                            request.path,
                            request.headers.get("content-type", ""),
                            request.body)
                        connection.send_headers(
                            event.stream_id,
                            [(":status", str(status)),
                             ("content-type", headers.get(
                                 "content-type", "application/json"))])
                        if body:
                            connection.send_data(event.stream_id, body,
                                                 end_stream=True)
                        else:
                            connection.send_data(event.stream_id, b"",
                                                 end_stream=True)
                        writer.write(connection.data_to_send())
                        await writer.drain()
                writer.write(connection.data_to_send())
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            return
        finally:
            writer.close()

    async def serve_forever(self) -> None:
        self._server = await asyncio.start_server(
            self._handle, self.host, self.port)
        async with self._server:
            await self._server.serve_forever()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--listen", default="127.0.0.1:18091")
    parser.add_argument("--supi", default="imsi-999700000000001")
    parser.add_argument("--psi", type=int, default=6)
    parser.add_argument("--pti", type=int, default=1)
    parser.add_argument("--sm-context-ref", default="1")
    parser.add_argument("--session-ref", default="host-m2-release-session-20261208")
    parser.add_argument("--release-txn", default="")
    parser.add_argument(
        "--invocation-prefix", default="rel-orig",
        help="per-leg Owner invocation-id namespace (distinct from the create "
             "and modify legs; the Owner enforces durable idempotency)")
    parser.add_argument("--timeout", type=float, default=120.0)
    args = parser.parse_args()
    if not args.release_txn:
        args.release_txn = "hostrel-" + hashlib.sha256(
            os.urandom(8)).hexdigest()[:16]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    host, port = args.listen.rsplit(":", 1)
    facade = H2Facade(None, host, int(port))
    run = HostReleaseRun(args, out)
    facade.run = run
    loop = asyncio.new_event_loop()

    def _stop_when_done():
        if not run.finished:
            loop.call_later(0.2, _stop_when_done)

    facade_server = None

    async def _main():
        nonlocal facade_server
        facade_server = await asyncio.start_server(
            facade._handle, host, int(port))
        started = time.time()
        while not run.finished and time.time() - started < args.timeout:
            await asyncio.sleep(0.2)
        if not run.finished:
            run.failure = "timeout waiting for the Mock AMF release exchange"
        # The AMF/SCP keep their HTTP/2 connection pooled, so waiting for the
        # server to drain open connections would block forever; the exchange is
        # over (or timed out) and the evidence is written after this returns.
        facade_server.close()
        for task in asyncio.all_tasks():
            if task is not asyncio.current_task():
                task.cancel()
        await asyncio.sleep(0.1)

    try:
        loop.run_until_complete(_main())
    finally:
        evidence = run.evidence()
        (out / "release-host-run.json").write_text(
            json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
        if run.manager is not None:
            run.manager.shutdown_all()
        loop.close()
    print(json.dumps({
        "verdict": evidence.get("verdict"),
        "failure": evidence.get("failure"),
        "mutations": len(evidence.get("mutations") or []),
        "committed": sum(1 for row in evidence.get("mutations") or []
                         if row.get("committed")),
    }, indent=2))
    return 0 if evidence.get("verdict") == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
