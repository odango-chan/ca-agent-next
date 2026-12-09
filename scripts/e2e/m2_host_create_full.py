#!/usr/bin/env python3
"""SR-010 / issue #94: complete real-lab Host-driven PDU Session Create.

This driver composes, in one run:

  real Mock AMF  --h2c-->  deployment SBI gateway  --h2c-->  real ca-openamsm-plugin
      (real PostSmContexts multipart JSON + N1 0xC1, real UpdateSMContext N2)
  real PluginManager -> AgentHost -> Resolver -> ProcedureRunner
  real ActionBoundary -> MutationGateway -> InvocationJournal
  real ca-client-tools Provider process -> real OpenAMSM Owner (MAS orchestration)
  real Owner receipts (parked SIGNAL + terminal continuation), real PFCP, /pdu-info

It is the advertised wiring of ``docs/sr-010-m2-host-create-ingress.md``:

* the Procedure starts at its formal ``admit_request`` node (no start-node slice);
* Host-owned READ material for ``decode_n1`` comes from the real plugin-ingested
  ``n1.request`` artifact (ObservationMaterialBinding) and is published by the
  real Provider v2 artifact channel into the binding's ``n1Message`` slot;
* ``signal_access`` parks (Owner PREPARED receipt) and the AMF's real
  ``UpdateSMContext`` reaches the Host as ``nsmf.update-sm-context.continuation``
  with the create Event's correlation, resuming the same Run.

Honesty: everything below that is a test double is labelled in the evidence
(``testDoubles``); the Owner/PFCP/AMF/decode inputs are real.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from dataclasses import dataclass, field, fields as dataclass_fields, is_dataclass
from pathlib import Path
from typing import Any, Mapping

import h2.config
import h2.connection
import h2.events
import yaml

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ca_agent_next.artifacts import ArtifactLimits, ArtifactStore  # noqa: E402
from ca_agent_next.plugins import (  # noqa: E402
    ArtifactSlotSpec,
    PluginArtifactStaging,
    PluginManager,
    PluginTimeouts,
    ProviderBindingSpec,
    ProviderLimits,
    ProviderV2Config,
    StdioProviderV2Driver,
    load_manifest,
)
from ca_agent_next.runtime import (  # noqa: E402
    ActionBoundary,
    AgentHost,
    AgentHostInvocationIds,
    DemoOwnerContext,
    InMemoryInvocationJournal,
    MutationIdentity,
    ObservationMaterialBinding,
    OwnerIdentity,
    OwnerOutcomeStatus,
    OwnerScope,
    PluginEventContract,
    PluginManagerDeliveryTransport,
    ProviderOwnerEvidenceSource,
    RunPlan,
    RunResponse,
    RunnerStatus,
    TransactionIdentity,
    verify_procedure_bindings,
)
from ca_agent_next.runtime.provider_bindings import load_runtime_bindings  # noqa: E402
from ca_agent_next.skills import SkillImporter  # noqa: E402
from ca_agent_next.skills._assurance import (  # noqa: E402
    InstalledPackage,
    assurance_digest,
    validate_assurance,
)
from ca_agent_next.skills._compiler2_artifact import load_compiler2_layout  # noqa: E402
from ca_agent_next.skills import SkillCatalog  # noqa: E402

DEFAULT_ARTIFACT = Path(
    "/mnt/c/Users/z00587616/Documents/ConnectionAgent/.agent-tmp/skill-validation"
    "/artifacts/establish-pdu-session-mas/artifact"
)
DEFAULT_SIDECAR = Path(
    "/mnt/c/Users/z00587616/Documents/ConnectionAgent/_wt-provider59/artifacts/issue58"
    "/sidecar160/runtime-bindings.yaml"
)
DEFAULT_MANIFEST_SCHEMA = REPO / "tests" / "fixtures" / "compiler2" / "artifact-manifest.schema.json"

PLUGIN_ID = "urn:connectionagent:plugin:openamsm"
SKILL_ID = "establish-pdu-session-mas"
CREATE_EVENT = "nsmf.create-sm-context"
CONTINUATION_EVENT = "nsmf.update-sm-context.continuation"
PROVIDER_PLUGIN_ID = "ca-client-tools.sbi"
PROVIDER_VERSION = "1.1.0-dev"
PROVIDER_CATALOG_VERSION = "3"
NAS = "application/vnd.3gpp.5gnas"
NGAP = "application/vnd.3gpp.ngap"
EXPECTED_OWNER_BUILD_IDENTITY = (
    "sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b"
)
SMF_SBI_ORIGIN = "http://10.30.20.4:7777"
SMF_ADDRESS = "10.30.20.4:7777"

BUSINESS_CONTEXT = {
    "supi": "imsi-999700000000001",
    "pduSessionId": 6,
    "dnn": "internet",
    "sNssai": {"sst": 1, "sd": "000001"},
}

CONTEXT_PROJECTION = {
    "fields": {
        "supi": "/request/supi",
        "pduSessionId": "/request/pduSessionId",
        "dnn": "/request/dnn",
        "sNssai": "/request/sNssai",
    },
    "constants": {},
}

DECODE_CAPABILITY = "protocol.nas.5gsm.decode"
DECODE_CALLABLE = "ca-client-tools.codec.nas.5gsm.decode"
CONTEXT_READ_CAPABILITY = "openamsm.smf.mas.context.read"
CONTEXT_READ_CALLABLE = "ca-client-tools.openamsm.smf.mas.context.read"


class HarnessError(RuntimeError):
    pass


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _jsonable(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: _jsonable(getattr(value, field.name))
            for field in dataclass_fields(value)
        }
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, (bytes, bytearray)):
        return {"hex": bytes(value).hex(), "byteLength": len(value)}
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if hasattr(value, "value"):
        return _jsonable(value.value)
    if hasattr(value, "as_mapping"):
        return _jsonable(value.as_mapping())
    return repr(value)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


# ---------------------------------------------------------------------------
# Minimal h2c server/client (prior knowledge); the real plugin and the real
# Owner SMF SBI listeners are h2c, so the deployment gateway must be too.
# ---------------------------------------------------------------------------


class H2Server:
    def __init__(self, handler, *, host: str = "127.0.0.1", port: int | None = None) -> None:
        self._handler = handler
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((host, 0 if port is None else port))
        self._sock.listen(16)
        self.address = "127.0.0.1:%d" % self._sock.getsockname()[1]
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, name="h2-gateway", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._stop.set()
        try:
            self._sock.close()
        except OSError:
            pass

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                connection, _addr = self._sock.accept()
            except OSError:
                return
            threading.Thread(
                target=self._handle_connection,
                args=(connection,),
                name="h2-gateway-conn",
                daemon=True,
            ).start()

    def _handle_connection(self, connection: socket.socket) -> None:
        config = h2.config.H2Configuration(client_side=False, header_encoding="utf-8")
        conn = h2.connection.H2Connection(config=config)
        conn.initiate_connection()
        connection.sendall(conn.data_to_send())
        streams: dict[int, dict[str, Any]] = {}
        try:
            while True:
                chunk = connection.recv(65535)
                if not chunk:
                    return
                for event in conn.receive_data(chunk):
                    if isinstance(event, h2.events.RequestReceived):
                        streams[event.stream_id] = {
                            "headers": {name: value for name, value in event.headers},
                            "body": bytearray(),
                        }
                    elif isinstance(event, h2.events.DataReceived):
                        stream = streams.get(event.stream_id)
                        if stream is not None:
                            stream["body"].extend(event.data)
                        conn.acknowledge_received_data(
                            event.flow_controlled_length, event.stream_id
                        )
                    elif isinstance(event, h2.events.StreamEnded):
                        stream = streams.pop(event.stream_id, None)
                        if stream is None:
                            continue
                        status, headers, body = self._dispatch(stream)
                        pseudo = [(b":status", str(status).encode("ascii"))]
                        header_pairs = pseudo + [
                            (name.encode("ascii"), str(value).encode("ascii"))
                            for name, value in headers.items()
                        ]
                        conn.send_headers(event.stream_id, header_pairs, end_stream=False)
                        if body:
                            conn.send_data(event.stream_id, body, end_stream=True)
                        else:
                            conn.send_data(event.stream_id, b"", end_stream=True)
                        connection.sendall(conn.data_to_send())
                    elif isinstance(event, h2.events.ConnectionTerminated):
                        return
                connection.sendall(conn.data_to_send())
        except OSError:
            return
        finally:
            try:
                connection.close()
            except OSError:
                pass

    def _dispatch(self, stream: Mapping[str, Any]):
        headers = stream["headers"]
        method = headers.get(":method", "")
        path = headers.get(":path", "")
        body = bytes(stream["body"])
        try:
            status, response_headers, response_body = self._handler(
                method, path, headers, body
            )
        except Exception as exc:  # noqa: BLE001 - gateway failure is evidence
            payload = json.dumps(
                {"error": type(exc).__name__, "detail": str(exc)[:500]}
            ).encode("utf-8")
            return 500, {"content-type": "application/json"}, payload
        return status, response_headers, response_body


def h2_request(
    address: str,
    method: str,
    path: str,
    *,
    headers: Mapping[str, str] | None = None,
    body: bytes = b"",
    timeout: float = 120.0,
) -> tuple[int, dict[str, str], bytes]:
    host, port_text = address.rsplit(":", 1)
    sock = socket.create_connection((host, int(port_text)), timeout=timeout)
    try:
        config = h2.config.H2Configuration(client_side=True, header_encoding="utf-8")
        conn = h2.connection.H2Connection(config=config)
        conn.initiate_connection()
        sock.sendall(conn.data_to_send())
        stream_id = conn.get_next_available_stream_id()
        request_headers = [
            (":method", method),
            (":scheme", "http"),
            (":authority", address),
            (":path", path),
            ("content-length", str(len(body))),
        ]
        request_headers.extend(
            (name.lower(), str(value)) for name, value in (headers or {}).items()
        )
        conn.send_headers(stream_id, request_headers, end_stream=False)
        conn.send_data(stream_id, body, end_stream=True)
        sock.sendall(conn.data_to_send())
        status = 0
        response_headers: dict[str, str] = {}
        received = bytearray()
        while True:
            chunk = sock.recv(65535)
            if not chunk:
                raise HarnessError("h2 connection closed before response ended")
            for event in conn.receive_data(chunk):
                if isinstance(event, h2.events.ResponseReceived):
                    for name, value in event.headers:
                        if name == ":status":
                            status = int(value)
                        else:
                            response_headers[name] = value
                elif isinstance(event, h2.events.DataReceived):
                    received.extend(event.data)
                    conn.acknowledge_received_data(
                        event.flow_controlled_length, event.stream_id
                    )
                elif isinstance(event, h2.events.StreamEnded):
                    return status, response_headers, bytes(received)
            sock.sendall(conn.data_to_send())
    finally:
        sock.close()


# ---------------------------------------------------------------------------
# Admission / catalog
# ---------------------------------------------------------------------------


def artifact_files(artifact_dir: Path) -> tuple[bytes, dict[str, bytes]]:
    manifest = (artifact_dir / "manifest.json").read_bytes()
    files = {
        path.relative_to(artifact_dir).as_posix(): path.read_bytes()
        for path in sorted(artifact_dir.rglob("*"))
        if path.is_file() and path.name != "manifest.json"
    }
    return manifest, files


class _WhenRuntimeLoadOnly:
    """CheckedExprRuntime seam: loads the compiled when program, evaluates none."""

    def __init__(self) -> None:
        self.loads = 0

    def load(self, *, checked_expr: bytes, descriptor_set: bytes, declared_types):
        if not checked_expr or not descriptor_set:
            raise ValueError("empty checked expression / descriptor set")
        self.loads += 1
        from ca_agent_next.skills import WhenEvaluation, WhenState

        class _Program:
            def evaluate(self, event, typed_input=None):  # noqa: ANN001
                del event, typed_input
                return WhenEvaluation(state=WhenState.TRUE)

        return _Program()


class WhenTestDouble:
    """TEST DOUBLE for the external CEL runtime: always selects (state true)."""

    label = "TEST_DOUBLE_WHEN_RUNTIME (no CEL executed)"

    def load(self, *, checked_expr: bytes, descriptor_set: bytes, declared_types):
        del checked_expr, descriptor_set, declared_types
        from ca_agent_next.skills import WhenEvaluation, WhenState

        class _Program:
            def evaluate(self, event, typed_input=None):  # noqa: ANN001
                del event, typed_input
                return WhenEvaluation(state=WhenState.TRUE)

        return _Program()

    def evaluate(self, candidate, event):  # noqa: ANN001
        from ca_agent_next.skills import WhenEvaluation, WhenState

        del candidate, event
        return WhenEvaluation(state=WhenState.TRUE)


@dataclass(frozen=True)
class SelectionTestDouble:
    """TEST DOUBLE for the model selection port (deterministic single choice)."""

    label = "DeterministicSelectionModel (test double)"

    def select(self, request):  # noqa: ANN001
        from ca_agent_next.skills import SelectionDecision, SelectionDecisionKind

        return SelectionDecision(
            kind=SelectionDecisionKind.SKILL,
            skill_id=request.candidates[0].skill_id,
        )


def admit_artifact(artifact_dir: Path, manifest_schema: Path) -> dict:
    manifest_bytes, files = artifact_files(artifact_dir)
    manifest = json.loads(manifest_bytes)
    skill_name = manifest["skills"][0]["name"]
    official_schema = json.loads(manifest_schema.read_text(encoding="utf-8"))
    layout = load_compiler2_layout(
        manifest_bytes, files, official_manifest_schema=official_schema
    )
    installed = {}
    for dependency in manifest.get("dependencyClosure", []):
        installed[dependency["dependencyId"]] = InstalledPackage(
            dependency_id=dependency["dependencyId"],
            stable_package_id=dependency["stablePackageId"],
            version=dependency["version"],
            publisher_id=dependency["publisher"]["id"],
            publisher_kind=dependency["publisher"]["kind"],
            callable_exports=frozenset(
                export["id"] for export in dependency.get("callableExports", [])
            ),
            schema_exports=frozenset(
                export["id"] for export in dependency.get("schemaExports", [])
            ),
            evidence_exports=frozenset(
                export["id"]
                for export in dependency.get("evidenceGuaranteeExports", [])
            ),
        )
    when_runtime = _WhenRuntimeLoadOnly()
    with tempfile.TemporaryDirectory(prefix="create-full-package-") as tmp:
        package_root = Path(tmp) / skill_name
        package_root.mkdir(parents=True)
        (package_root / "SKILL.md").write_text(
            f"---\nname: {skill_name}\ndescription: compiled establish artifact.\n---\n",
            encoding="utf-8",
        )
        candidate = SkillImporter.import_package(package_root)
        assurance = validate_assurance(
            candidate,
            layout,
            manifest_bytes=manifest_bytes,
            installed_packages=installed,
            when_runtime=when_runtime,
        )
    procedure_path = next(
        output["path"]
        for output in manifest["outputFiles"]
        if output["role"] == "procedure"
    )
    procedure_document = json.loads(files[procedure_path].decode("utf-8"))
    node_capabilities = {}
    for node_id, node in procedure_document.get("nodes", {}).items():
        for stage_kind in ("operation", "observation"):
            stage = node.get(stage_kind)
            if isinstance(stage, dict):
                node_capabilities[node_id] = stage.get("capability")
    return {
        "manifest": manifest,
        "manifestSha256": "sha256:" + _sha256_hex(manifest_bytes),
        "outputDigests": {
            path: "sha256:" + _sha256_hex(data) for path, data in files.items()
        },
        "candidate": candidate,
        "assurance": assurance,
        "assuranceDigest": assurance_digest(assurance),
        "whenProgramsLoaded": when_runtime.loads,
        "procedureDocument": procedure_document,
        "nodeCapabilities": node_capabilities,
        "admission": {
            "manifestSchemaSource": str(manifest_schema),
            "installedPackagesSource": (
                "synthesized from the artifact's own dependencyClosure "
                "(self-consistent by construction; labelled, not official)"
            ),
            "packaging": "synthetic SKILL.md (compiled artifact has no source package)",
            "whenRuntime": "load-only seam (no CEL evaluated)",
        },
    }


def static_input_arguments(procedure_document: dict, context: dict[str, Any]) -> tuple[dict, list]:
    """Materialize compiled ``inputs.<path>`` references (documented adapter)."""
    substitutions: list[dict[str, Any]] = []
    document = json.loads(json.dumps(procedure_document))

    def resolve(expression: str) -> Any:
        current: Any = context
        for part in expression[len("inputs."):].split("."):
            current = current[part]
        return current

    for node_id, node in document.get("nodes", {}).items():
        for stage_kind in ("operation", "observation", "precondition", "postcondition"):
            stage = node.get(stage_kind)
            if not isinstance(stage, dict):
                continue
            arguments = stage.get("arguments")
            if not isinstance(arguments, dict):
                continue
            for name, value in list(arguments.items()):
                if isinstance(value, str) and value.startswith("inputs."):
                    arguments[name] = resolve(value)
                    substitutions.append(
                        {
                            "node": node_id,
                            "stage": stage_kind,
                            "argument": name,
                            "expression": value,
                            "resolved": arguments[name],
                        }
                    )
    return document, substitutions


# ---------------------------------------------------------------------------
# Provider: real process + recording + compiled-argument materialization
# ---------------------------------------------------------------------------


class ProviderArgumentMaterializer:
    """Deployment adapter for compiled argument references.

    ``inputs.*`` are materialized before assembly; ``<node>.operation.output.*``
    are materialized here from the real prior Owner responses. The parked
    ``signal_access`` outputs are not available from a receipt, so they come from
    a real Owner context read (``OwnerOutputEvidence``, labelled adapter) rather
    than being invented.
    """

    _NODE_REF = __import__("re").compile(
        r"^(?P<node>[A-Za-z0-9_]+)\.operation\.output\.(?P<field>.+)$"
    )

    def __init__(self, node_capabilities: dict[str, str],
                 callable_to_capability: dict[str, str] | None = None,
                 owner_outputs: "OwnerOutputEvidence | None" = None) -> None:
        self._node_capabilities = dict(node_capabilities)
        self._callable_to_capability = dict(callable_to_capability or {})
        self._outputs_by_capability: dict[str, dict[str, Any]] = {}
        self._owner_outputs = owner_outputs
        self.unresolved: list[dict[str, Any]] = []
        self.substitutions: list[dict[str, Any]] = []

    def record_response(self, callable_id: str, response: Any) -> None:
        if not isinstance(response, dict):
            return
        capability = self._callable_to_capability.get(callable_id, callable_id)
        observation = (response.get("response") or {}).get("observation")
        if isinstance(observation, dict) and isinstance(observation.get("outputs"), dict):
            outputs = dict(observation["outputs"])
            self._outputs_by_capability[capability] = outputs
            self._outputs_by_capability[callable_id] = outputs

    def materialize(self, arguments: dict[str, Any]) -> dict[str, Any]:
        resolved: dict[str, Any] = {}
        for name, value in arguments.items():
            if isinstance(value, str):
                match = self._NODE_REF.match(value)
                if match is not None:
                    node = match.group("node")
                    field_name = match.group("field")
                    capability = self._node_capabilities.get(node)
                    outputs = self._outputs_by_capability.get(capability or "")
                    if outputs is None or field_name not in outputs:
                        owner = self._owner_outputs
                        owner_value = (
                            owner.resolve(node, field_name) if owner is not None else None
                        )
                        if owner_value is None:
                            self.unresolved.append(
                                {"argument": name, "expression": value, "node": node}
                            )
                            raise KeyError(
                                f"cannot resolve compiled argument {name}={value!r}"
                            )
                        resolved[name] = owner_value
                        self.substitutions.append(
                            {
                                "argument": name,
                                "expression": value,
                                "resolved": owner_value,
                                "source": f"{node}.operation.output (real Owner context read)",
                            }
                        )
                        continue
                    resolved[name] = outputs[field_name]
                    self.substitutions.append(
                        {
                            "argument": name,
                            "expression": value,
                            "resolved": resolved[name],
                            "source": f"{node}.operation.output",
                        }
                    )
                    continue
            resolved[name] = value
        return resolved


class RecordingProviderDriver(StdioProviderV2Driver):
    """Stock Provider v2 driver plus exact frame recording (no re-shaping)."""

    def __init__(self, *args: Any, materializer: ProviderArgumentMaterializer, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._materializer = materializer
        self.invocations: dict[str, dict[str, Any]] = {}
        self.responses: dict[str, dict[str, Any]] = {}

    def invoke_tool_async(self, callable_id, arguments, *, invocation_id, timeout,
                          host_invocation=None, artifact_inputs=None):
        prepared = self._materializer.materialize(dict(arguments))
        self.invocations[invocation_id] = {
            "callableId": callable_id,
            "arguments": dict(arguments),
            "materializedArguments": dict(prepared),
            "hostInvocation": dict(host_invocation) if host_invocation else None,
            "artifactInputSlots": [
                {"slot": item.slot, "mediaType": item.media_type, "byteLength": len(item.data)}
                for item in (artifact_inputs or ())
            ],
        }
        return super().invoke_tool_async(
            callable_id,
            prepared,
            invocation_id=invocation_id,
            timeout=timeout,
            host_invocation=host_invocation,
            artifact_inputs=artifact_inputs,
        )

    def _outcome_for(self, invocation_id, request_id, future):  # noqa: ANN001
        outcome = super()._outcome_for(invocation_id, request_id, future)
        if outcome.result is not None:
            self.responses[invocation_id] = dict(outcome.result)
            record = self.invocations.get(invocation_id)
            if record is not None:
                self._materializer.record_response(
                    record["callableId"], dict(outcome.result)
                )
        return outcome


class OwnerOutputEvidence:
    """Real Owner output evidence for the parked MUTATION (labelled adapter).

    The parked ``SSM.SIGNAL_UE_AN`` invocation's outputs cannot be read from its
    receipt (the receipt carries a result digest, not outputs) and the Provider's
    original call was cancelled at its deadline. The lab therefore reads the
    real Owner's ``SSM`` context through the real Provider READ capability
    ``openamsm.smf.mas.context.read``; this is a deployment output-evidence
    adapter, not an Owner receipt claim for the parked invoke.
    """

    label = "Owner context read (openamsm.smf.mas.context.read, real Owner state)"

    def __init__(self, manager: PluginManager, *, supi: str, psi: int) -> None:
        self._manager = manager
        self._supi = supi
        self._psi = psi
        self._cache: dict[tuple[str, str], Any] = {}
        self.reads: list[dict[str, Any]] = []

    def resolve(self, node: str, field_name: str) -> Any:
        if node != "signal_access":
            return None
        if not self._cache:
            self._refresh()
        key = (node, field_name)
        return self._cache.get(key)

    def _refresh(self) -> None:
        from ca_agent_next.plugins import PluginManager as _PM  # noqa: F401

        outcome = self._manager.invoke_tool(
            PROVIDER_PLUGIN_ID,
            CONTEXT_READ_CALLABLE,
            {
                "supi": self._supi,
                "pduSessionId": self._psi,
                "contextKind": "ssm",
            },
            timeout=20.0,
        )
        result = dict(outcome.result or {})
        response = result.get("response") or {}
        context = response.get("context") if isinstance(response, dict) else None
        self.reads.append(
            {
                "callableId": CONTEXT_READ_CALLABLE,
                "arguments": {"supi": self._supi, "pduSessionId": self._psi, "contextKind": "ssm"},
                "resultCode": (result.get("response") or {}).get("code")
                if isinstance(result.get("response"), dict)
                else None,
                "httpStatus": result.get("httpStatus"),
                "response": response,
            }
        )
        if not isinstance(context, dict):
            return
        mapping = {
            "an_tunnel_teid": context.get("ranTeid"),
            "an_tunnel_ip": context.get("anTunnelIp"),
            "an_tunnel": context.get("anTunnel"),
        }
        for field_name, value in mapping.items():
            if value is None:
                continue
            if isinstance(value, (int, float)):
                value = str(int(value))
            self._cache[("signal_access", field_name)] = value


class LiveProviderResponseSource:
    """Owner evidence: recorded real Provider response, else the durable receipt.

    The Provider's ``TIMEOUT`` response for the parked SIGNAL carries no receipt,
    so the port re-queries the Owner durable receipt store for that exact original
    invocation (PREPARED at dispatch -> PARKED; terminal at resume -> COMMITTED).
    """

    def __init__(self, driver: RecordingProviderDriver, receipts_dir: Path | None) -> None:
        self._driver = driver
        self._receipts_dir = receipts_dir
        self.fetches: list[dict[str, Any]] = []

    def fetch_response(self, original_invocation_id: str) -> object:
        raw = self._driver.responses.get(original_invocation_id)
        if isinstance(raw, dict):
            response = raw.get("response")
            if isinstance(response, dict):
                observation = response.get("observation")
                if isinstance(observation, dict) and isinstance(
                    observation.get("receipt"), dict
                ):
                    self.fetches.append(
                        {
                            "originalInvocationId": original_invocation_id,
                            "source": "real Provider response observation",
                            "receiptPhase": observation["receipt"].get("phase"),
                            "receiptState": observation["receipt"].get("state"),
                        }
                    )
                    return {
                        "observation": {"receipt": observation["receipt"]},
                        "commit": response.get("commit") or observation["receipt"].get("commit"),
                    }
        receipt = self._receipt_from_store(original_invocation_id)
        if receipt is None:
            self.fetches.append(
                {
                    "originalInvocationId": original_invocation_id,
                    "source": "owner durable receipt store",
                    "found": False,
                }
            )
            return None
        self.fetches.append(
            {
                "originalInvocationId": original_invocation_id,
                "source": "owner durable receipt store",
                "found": True,
                "receiptPhase": receipt.get("phase"),
                "receiptState": receipt.get("state"),
            }
        )
        return {
            "observation": {"receipt": receipt},
            "commit": receipt.get("commit"),
        }

    def _receipt_from_store(self, original_invocation_id: str) -> dict | None:
        if self._receipts_dir is None or not self._receipts_dir.is_dir():
            return None
        for path in sorted(self._receipts_dir.glob("*.json")):
            try:
                document = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if document.get("originalInvocationId") == original_invocation_id:
                return document
        return None


# ---------------------------------------------------------------------------
# Predicates (labelled harness value-based; no CEL)
# ---------------------------------------------------------------------------


class ReceiptGatedPredicates:
    """HARNESS_VALUE_BASED predicate evaluator (no product CEL runtime).

    A referenced MUTATION output proves PASS only when its observation or its
    durable Owner receipt is a ``COMMITTED`` terminal; a READ must have returned
    a positive observation. Anything missing/unknown yields UNKNOWN, never PASS.
    """

    label = "HARNESS_VALUE_BASED (receipt-gated; compiled CEL not executed)"

    def __init__(self, node_capabilities: dict[str, str],
                 owner_evidence: LiveProviderResponseSource,
                 journal: InMemoryInvocationJournal) -> None:
        self._node_capabilities = dict(node_capabilities)
        self._owner_evidence = owner_evidence
        self._journal = journal
        self.calls: list[dict[str, Any]] = []

    def _journal_invocation_for_node(self, node: str) -> str | None:
        entries = dict(getattr(self._journal, "_entries", {}))
        for entry in entries.values():
            if getattr(entry, "node_id", None) == node:
                return entry.original_invocation_id
        return None

    def evaluate(self, *, run_id, node_id, kind, predicates, action_observations,
                 stage_evidence, inputs=None) -> str:
        specs = list(stage_evidence.get("predicateSpecs") or ())
        if not specs:
            specs = [(predicate, ()) for predicate in predicates]
        unknown = False
        for predicate_id, expressions in specs:
            record: dict[str, Any] = {
                "predicate": predicate_id,
                "nodeId": node_id,
                "kind": kind,
                "arguments": {},
            }
            for expression in expressions:
                if expression.startswith("inputs."):
                    value = (inputs or {}).get(expression[len("inputs."):])
                    if value is None:
                        unknown = True
                        record["arguments"][expression] = {"missing": True}
                    else:
                        record["arguments"][expression] = value
                    continue
                node = expression.split(".", 1)[0]
                record["arguments"][expression] = {
                    "node": node,
                    "capability": self._node_capabilities.get(node),
                }
                observation = None
                for item in (action_observations or {}).values():
                    if isinstance(item, dict) and item.get("__node") == node:
                        observation = item
                if observation is None:
                    invocation_id = self._journal_invocation_for_node(node)
                    if invocation_id is not None:
                        evidence = self._owner_evidence.fetch_response(invocation_id)
                        receipt = ((evidence or {}).get("observation") or {}).get("receipt")
                        if (
                            isinstance(receipt, dict)
                            and receipt.get("phase") == "TERMINAL"
                            and receipt.get("state") == "COMMITTED"
                        ):
                            record["arguments"][expression].update(
                                {
                                    "source": "durable Owner receipt",
                                    "receiptState": receipt.get("state"),
                                    "receiptPhase": receipt.get("phase"),
                                    "receiptId": receipt.get("receiptId"),
                                }
                            )
                            continue
                    unknown = True
                    record["arguments"][expression]["missing"] = True
                    continue
                response = (observation.get("response") or {})
                observation_body = response.get("observation") or {}
                receipt = observation_body.get("receipt") or {}
                commit = receipt.get("commit") or {}
                record["arguments"][expression].update(
                    {
                        "code": observation_body.get("code"),
                        "receiptState": receipt.get("state"),
                        "commitState": commit.get("commitState"),
                    }
                )
                if observation_body.get("code") != "WIRE_OK":
                    return "UNKNOWN"
                if expression.endswith(".observation.output"):
                    continue
                if receipt.get("phase") != "TERMINAL":
                    return "UNKNOWN"
                if receipt.get("state") != "COMMITTED":
                    return "UNKNOWN"
                if commit.get("commitState") != "COMMITTED":
                    return "UNKNOWN"
            self.calls.append(record)
        return "UNKNOWN" if unknown else "PASS"


# ---------------------------------------------------------------------------
# Identity / Owner context / policy
# ---------------------------------------------------------------------------


def build_owner_context(assurance, *, supi: str, psi: int, session_ref: str,
                        deployment_id: str, owner_instance_id: str) -> DemoOwnerContext:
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
            session_generation="0",
            sm_context_ref="1",
        ),
        binding_dependency_id="mas",
        binding_stable_package_id="urn:openamsm:mas:tool-contracts",
        assurance_digest=assurance_digest(assurance),
        callable_by_capability=callables,
    )


def _provider_idempotency_key(deployment_id: str, owner_instance_id: str,
                              original_invocation_id: str) -> str:
    identity = json.dumps(
        [deployment_id, owner_instance_id, original_invocation_id],
        separators=(",", ":"),
    )
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


class ProviderCorrelationIdentity:
    """Per-mutation journal identity whose correlation is Owner-observable."""

    def __init__(self, context, *, deployment_id: str, owner_instance_id: str,
                 prefix: str) -> None:
        self._context = context
        self._deployment_id = deployment_id
        self._owner_instance_id = owner_instance_id
        self._prefix = prefix
        self._counter = 0

    def for_stage(self, *, run_id, skill_id, node_id, stage, capability_id,
                  catalog_generation, correlation_id) -> MutationIdentity:
        callable_id = self._context.callable_by_capability.get(capability_id)
        if not isinstance(callable_id, str) or not callable_id:
            raise RuntimeError(f"no Callable for {capability_id}")
        self._counter += 1
        original = f"{self._prefix}-{self._counter}"
        owner_correlation = _provider_idempotency_key(
            self._deployment_id, self._owner_instance_id, original
        )[:63]
        return MutationIdentity(
            run_id=run_id,
            skill_id=skill_id,
            node_id=node_id,
            stage=stage,
            capability_id=capability_id,
            callable_id=callable_id,
            binding_dependency_id=self._context.binding_dependency_id,
            binding_stable_package_id=self._context.binding_stable_package_id,
            assurance_digest=self._context.assurance_digest,
            catalog_generation=catalog_generation,
            scope=self._context.scope,
            transaction=TransactionIdentity(correlation_id=owner_correlation),
            owner=self._context.owner,
        )


def provider_bindings_from_sidecar(package) -> tuple[list[ProviderBindingSpec], dict]:
    specs: list[ProviderBindingSpec] = []
    described: dict[str, Any] = {}
    seen_backends: set[str] = set()
    for capability, binding in sorted(package.bindings.items()):
        if getattr(binding, "effect", None) != "MUTATION":
            continue
        if binding.backend_operation_id in seen_backends:
            continue
        seen_backends.add(binding.backend_operation_id)
        specs.append(
            ProviderBindingSpec(
                binding.owner_callable_id,
                binding.backend_operation_id,
                effect="MUTATION",
            )
        )
        described[capability] = {
            "runtimeBindingId": binding.runtime_binding_id,
            "backendOperationId": binding.backend_operation_id,
            "ownerCallableId": binding.owner_callable_id,
            "requiredHostFields": list(binding.required_host_fields),
        }
    return specs, described


class DeploymentRunPolicy:
    """Deployment data for one Run: real Owner context + real evidence ports.

    The *response projection* is a labelled deployment double (the Owner receipt
    schema carries no SBI response projection): the create response is the
    gateway's early acknowledgement and the continuation response is a 200 with
    an empty JSON object.
    """

    def __init__(self, *, owner_context, predicates, owner_evidence, bindings,
                 run_context) -> None:
        self._owner_context = owner_context
        self._predicates = predicates
        self._owner_evidence = owner_evidence
        self._bindings = bindings
        self._run_context = dict(run_context)
        self.planned_events: list[dict[str, Any]] = []
        self.responses: list[dict[str, Any]] = []

    def plan(self, *, event, envelope, resolution, assurance, procedure_document) -> RunPlan:
        self.planned_events.append(
            {
                "eventId": event.event_id,
                "eventType": event.event_type,
                "externalRequestId": event.external_request_id,
                "artifactRefs": list(event.artifact_refs),
                "payloadKeys": sorted(event.payload),
            }
        )
        return RunPlan(
            owner_context=self._owner_context,
            predicates=self._predicates,
            owner_evidence=self._owner_evidence,
            bindings=self._bindings,
            run_context=self._run_context,
        )

    def response_for(self, *, execution) -> RunResponse:
        event_type = execution.run and getattr(execution, "event_type", None)
        del event_type
        status = getattr(execution, "status", None)
        if status != "succeeded":
            return None
        response = RunResponse(
            status_code=200,
            body={
                "statusCode": 200,
                "source": (
                    "DeploymentRunPolicy response projection (TEST DOUBLE): the "
                    "Owner receipt schema carries no SBI response body"
                ),
                "runId": execution.run.run_id,
                "terminalCode": execution.code,
            },
            headers={"content-type": "application/json"},
        )
        self.responses.append(
            {
                "runId": execution.run.run_id,
                "status": status,
                "statusCode": response.status_code,
                "body": _jsonable(response.body),
            }
        )
        return response


class TestDoubleCaptureProxyHost:
    """Composition shim so the Manager can be built before the AgentHost."""

    def __init__(self) -> None:
        self.target: AgentHost | None = None
        self.events: list[Any] = []
        self.host_errors: list[dict[str, Any]] = []

    def handle_event(self, event):  # noqa: ANN001
        if self.target is None:
            raise RuntimeError("AgentHost is not composed yet")
        self.events.append(event)
        try:
            return self.target.handle_event(event)
        except Exception as exc:  # noqa: BLE001 - recorded, re-raised
            self.host_errors.append(
                {
                    "errorType": type(exc).__name__,
                    "code": getattr(exc, "code", None),
                    "diagnosticCode": getattr(exc, "diagnostic_code", None),
                    "resolverCode": getattr(exc, "resolver_code", None),
                    "message": getattr(exc, "safe_message", None) or str(exc)[:1000],
                    "details": _jsonable(getattr(exc, "details", None)),
                }
            )
            raise


class ProcedureSource:
    def __init__(self, document: dict) -> None:
        self._document = document

    def procedure_document(self, skill_id: str) -> object:
        del skill_id
        return self._document


# ---------------------------------------------------------------------------
# Deployment SBI gateway: Mock AMF <-> (real Owner SMF | real plugin ingress)
# ---------------------------------------------------------------------------


class SbiGateway:
    """Deployment endpoint terminating ``/nsmf-pdusession/v1`` for the AMF.

    * Create is forwarded to the real plugin SBI listener and *early-acknowledged*
      to the AMF (the SBI response projection is a labelled deployment double),
      because the Host Run parks at ``signal_access`` before it can deliver a
      terminal create response.
    * Update is relayed first to the real Owner SMF (the Owner's parked SIGNAL
      frame is completed by exactly that SBI continuation), waits for the durable
      receipt to become TERMINAL, and only then forwards the same AMF bytes to the
      real plugin ingress: the continuation Event the Host resumes on.
    """

    def __init__(self, *, external_request_id: str, receipts_source: LiveProviderResponseSource,
                 parked_receipt_prefix: str, update_mode: str = "control",
                 listen: str = "") -> None:
        self.plugin_address: str | None = None
        self.external_request_id = external_request_id
        self._receipts = receipts_source
        self._receipt_prefix = parked_receipt_prefix
        self._update_mode = update_mode
        self.records: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        port = None
        if listen:
            port = int(listen.rsplit(":", 1)[1])
        self._server = H2Server(self._handle, host="127.0.0.1", port=port)

    @property
    def address(self) -> str:
        return self._server.address

    def close(self) -> None:
        self._server.close()

    def _record(self, item: dict[str, Any]) -> None:
        with self._lock:
            self.records.append(item)

    def _handle(self, method: str, path: str, headers: Mapping[str, str], body: bytes):
        if method == "POST" and path == "/nsmf-pdusession/v1/sm-contexts":
            return self._create(body, headers)
        if method == "POST" and path.startswith(
            "/nsmf-pdusession/v1/sm-contexts/"
        ) and path.endswith("/modify"):
            return self._modify(path, body, headers)
        self._record(
            {"kind": "unmapped", "method": method, "path": path, "bodyBytes": len(body)}
        )
        return 404, {"content-type": "text/plain"}, b"unmapped path"

    def _create(self, body: bytes, headers: Mapping[str, str]):
        target = self.plugin_address
        if target is None:
            self._record({"kind": "create", "error": "plugin address unknown"})
            return 503, {"content-type": "text/plain"}, b"plugin not ready"
        record = {
            "kind": "create",
            "path": "/nsmf-pdusession/v1/sm-contexts",
            "contentType": headers.get("content-type", ""),
            "bodyBytes": len(body),
            "bodySha256": _sha256_hex(body),
            "earlyAcknowledged": True,
            "earlyAckSource": (
                "deployment SBI gateway create response projection (test double; "
                "the Host Run parks before a terminal create response exists)"
            ),
            "forwardedToPlugin": False,
        }
        self._record(record)

        def forward() -> None:
            try:
                status, response_headers, response_body = h2_request(
                    target,
                    "POST",
                    "/sm-contexts",
                    headers={
                        "content-type": headers.get("content-type", ""),
                        "x-ca-request-id": self.external_request_id,
                    },
                    body=body,
                    timeout=300.0,
                )
                record.update(
                    {
                        "forwardedToPlugin": True,
                        "pluginStatus": status,
                        "pluginHeaders": dict(response_headers),
                        "pluginBodyBytes": len(response_body),
                        "pluginBodySha256": _sha256_hex(response_body),
                        "pluginBodyText": response_body.decode("utf-8", "replace")[:2000],
                    }
                )
            except Exception as exc:  # noqa: BLE001 - recorded, never hidden
                record.update(
                    {
                        "forwardedToPlugin": True,
                        "pluginForwardError": f"{type(exc).__name__}: {exc}"[:500],
                    }
                )

        threading.Thread(target=forward, name="sbi-create-forward", daemon=True).start()
        location = "/nsmf-pdusession/v1/sm-contexts/1"
        payload = json.dumps(
            {
                "statusCode": 201,
                "source": "deployment SBI gateway early acknowledgement (test double)",
            }
        ).encode("utf-8")
        return 201, {
            "content-type": "application/json",
            "location": location,
        }, payload

    def _modify(self, path: str, body: bytes, headers: Mapping[str, str]):
        smf_path = path
        record: dict[str, Any] = {
            "kind": "update",
            "path": path,
            "contentType": headers.get("content-type", ""),
            "bodyBytes": len(body),
            "bodySha256": _sha256_hex(body),
            "smfRequest": {"path": smf_path},
        }
        self._record(record)
        try:
            smf_status, smf_headers, smf_body = h2_request(
                SMF_ADDRESS,
                "POST",
                smf_path,
                headers={"content-type": headers.get("content-type", "")},
                body=body,
                timeout=60.0,
            )
            record["smfRequest"].update(
                {
                    "status": smf_status,
                    "headers": dict(smf_headers),
                    "bodyBytes": len(smf_body),
                    "bodySha256": _sha256_hex(smf_body),
                }
            )
        except Exception as exc:  # noqa: BLE001 - recorded
            record["smfRequest"].update(
                {"error": f"{type(exc).__name__}: {exc}"[:500]}
            )
            return 502, {"content-type": "application/json"}, json.dumps(
                {"error": "SMF relay failed", "detail": type(exc).__name__}
            ).encode("utf-8")
        # The Owner completes the parked frame from this SBI update; the receipt
        # must be TERMINAL before the Host is asked to re-read it (the Host fails
        # closed and cannot retry the same continuation).
        if self._update_mode == "control":
            record["receiptWait"] = self._wait_for_terminal_receipt(60.0)
        else:
            record["receiptWait"] = {
                "skipped": "early in-flight completion mode (labelled)"
            }
        if self._update_mode == "early":
            # In-flight completion: this SBI update lands inside the Provider's
            # call window, so the Owner terminalises the receipt and the Provider
            # returns COMMITTED -- the Run never parks. The same bytes must NOT be
            # re-ingested as a continuation Event for the already-started Run
            # (that would only be a late duplicate), so the SMF's own 2xx is
            # returned to the AMF. This mode is labelled: continuation-Event
            # resume is exercised by the companion parked-stop run.
            record["pluginRequest"] = {
                "skipped": "early in-flight completion mode (labelled)",
                "reason": (
                    "the Owner terminalised the frame while the Provider call was "
                    "still in flight; the Run did not park and this update is not a "
                    "continuation for it"
                ),
            }
            return smf_status, dict(smf_headers), smf_body
        plugin_path = "/sm-contexts/" + path.split(
            "/nsmf-pdusession/v1/sm-contexts/", 1
        )[1]
        try:
            status, plugin_headers, plugin_body = h2_request(
                self.plugin_address or "",
                "POST",
                plugin_path,
                headers={
                    "content-type": headers.get("content-type", ""),
                    "x-ca-request-id": self.external_request_id,
                },
                body=body,
                timeout=300.0,
            )
            record["pluginRequest"] = {
                "path": plugin_path,
                "status": status,
                "headers": dict(plugin_headers),
                "bodyBytes": len(plugin_body),
                "bodySha256": _sha256_hex(plugin_body),
                "bodyText": plugin_body.decode("utf-8", "replace")[:2000],
            }
            return status, dict(plugin_headers), plugin_body
        except Exception as exc:  # noqa: BLE001 - recorded
            record["pluginRequest"] = {
                "path": plugin_path,
                "error": f"{type(exc).__name__}: {exc}"[:500],
            }
            return 502, {"content-type": "application/json"}, json.dumps(
                {"error": "plugin relay failed", "detail": type(exc).__name__}
            ).encode("utf-8")

    def _wait_for_terminal_receipt(self, timeout: float) -> dict[str, Any]:
        started = time.monotonic()
        observed: list[dict[str, Any]] = []
        while time.monotonic() - started < timeout:
            receipt = self._receipts._receipt_from_store(self._parked_invocation_id())
            if receipt is not None:
                observed.append(
                    {
                        "phase": receipt.get("phase"),
                        "state": receipt.get("state"),
                        "receiptId": receipt.get("receiptId"),
                    }
                )
                if receipt.get("phase") == "TERMINAL":
                    return {
                        "waitedSeconds": round(time.monotonic() - started, 3),
                        "receipt": observed[-1],
                        "attempts": len(observed),
                    }
            time.sleep(0.05)
        return {
            "waitedSeconds": round(time.monotonic() - started, 3),
            "timedOut": True,
            "observed": observed[-5:],
        }

    def _parked_invocation_id(self) -> str:
        return self._parked_id

    @property
    def parked_invocation_id(self) -> str:
        return getattr(self, "_parked_id", "")

    @parked_invocation_id.setter
    def parked_invocation_id(self, value: str) -> None:
        self._parked_id = value


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def prepare_plugin_package(*, package_dir: Path | None, work_root: Path,
                           go: str = "go") -> dict:
    package = work_root / "openamsm.plugin"
    package.mkdir(parents=True, exist_ok=True)
    provenance: dict[str, Any] = {}
    if package_dir is not None:
        shutil.copytree(package_dir, package, dirs_exist_ok=True)
        provenance["mode"] = "prebuilt-package"
        provenance["source"] = str(package_dir)
    else:  # pragma: no cover - the run script passes a prepared package
        raise HarnessError("--plugin-package is required")
    binary = package / "bin" / "ca-openamsm-plugin"
    if not binary.exists():
        raise HarnessError(f"plugin binary missing at {binary}")
    provenance["binaryPath"] = str(binary)
    provenance["binarySha256"] = _sha256_file(binary)
    provenance["binaryBytes"] = binary.stat().st_size
    provenance["manifestSha256"] = _sha256_file(package / "plugin.yaml")
    try:
        provenance["goVersionM"] = subprocess.run(
            ["go", "version", "-m", str(binary)],
            capture_output=True, text=True, timeout=60,
        ).stdout.strip()
    except Exception as exc:  # noqa: BLE001
        provenance["goVersionM"] = f"unavailable: {exc}"
    provenance["packageRoot"] = str(package)
    return provenance


def write_mock_amf_inputs(work_root: Path, *, listen: str, gateway_address: str,
                          supi: str, psi: int, dnn: str, sst: int, sd: str,
                          n3_address: str, n3_teid: int,
                          update_mode: str = "control",
                          lifecycle: bool = False) -> tuple[Path, Path]:
    config = {
        "version": "mock-amf/v1alpha1",
        "listen": listen,
        "amfApiRoot": "http://" + listen,
        "nsmfApiRoot": "http://" + gateway_address,
        "routing": "openamsm_agent_step_override",
        "userAgent": "AMF-MockAMF",
        "requestTimeout": "120s",
        "scenarioTimeout": "300s",
    }
    config_path = work_root / "mock-amf.yaml"
    config_path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    scenario_steps: list[dict[str, Any]] = [{"action": "create", "ue": 0}]
    if lifecycle:
        # One real AMF-side peer drives the whole session lifecycle. The create
        # leg runs in in-flight completion mode: the AMF's update-setup-response
        # is posted while the Owner's signal frame orchestration stream is still
        # open, so the real Owner terminalises the parked frame and replies
        # COMMITTED (this is the only mode the pinned Owner can terminalise; see
        # ../20261209-sr010-create-parked-stop/). The following await-control
        # barrier is released by the modify leg after it binds the same gateway
        # address; the release barrier is released by the release leg.
        scenario_steps.extend(
            [
                {"action": "await-n1n2", "ue": 0, "timeout": "120s"},
                {"action": "update-setup-response", "ue": 0, "timeout": "120s"},
                {"action": "await-control", "ue": 0, "timeout": "1200s"},
                {"action": "ue-modify-request", "ue": 0, "timeout": "120s"},
                {"action": "await-modify-command", "ue": 0, "timeout": "120s"},
                {"action": "ue-modify-complete", "ue": 0, "timeout": "120s"},
                {"action": "ue-modify-n2-response", "ue": 0, "timeout": "120s"},
                {"action": "await-control", "ue": 0, "timeout": "1200s"},
                {"action": "ue-release-request", "ue": 0, "timeout": "120s"},
                {"action": "ue-release-complete", "ue": 0, "timeout": "120s"},
                {"action": "ue-release-n2-response", "ue": 0, "timeout": "120s"},
            ]
        )
    elif update_mode == "control":
        scenario_steps.extend(
            [
                {"action": "await-n1n2", "ue": 0},
                {"action": "await-control", "ue": 0, "timeout": "240s"},
                {"action": "update-setup-response", "ue": 0},
            ]
        )
    else:
        # Early mode: the AMF answers N1N2 inside the Provider call window so the
        # Owner terminalises the frame while the orchestration stream is alive.
        scenario_steps.extend(
            [
                {"action": "await-n1n2", "ue": 0},
                {"action": "update-setup-response", "ue": 0},
            ]
        )
    scenario = {
        "version": "mock-amf/v1alpha1",
        "name": "sr010-create-full",
        "scenarioLabel": "sr010-create-full-1",
        "ues": [
            {
                "supi": supi,
                "pduSessionId": psi,
                "dnn": dnn,
                "sNssai": {"sst": sst, "sd": sd},
                "nas": {"pti": 1, "pduSessionType": "IPV4", "sscMode": 1},
                "ran": {
                    "n3Address": n3_address,
                    "n3Teid": n3_teid,
                    "qosFlowIds": [1],
                },
                **(
                    {
                        "modify": {
                            "qfi": 1,
                            "gfbrUplinkKbps": 200,
                            "gfbrDownlinkKbps": 400,
                            "mfbrUplinkKbps": 500,
                            "mfbrDownlinkKbps": 1000,
                        }
                    }
                    if lifecycle else {}
                ),
            }
        ],
        "steps": scenario_steps,
    }
    scenario_path = work_root / "mock-amf-scenario.yaml"
    scenario_path.write_text(yaml.safe_dump(scenario, sort_keys=False), encoding="utf-8")
    return config_path, scenario_path


@dataclass
class RunResult:
    evidence: dict[str, Any] = field(default_factory=dict)
    checks: list[dict[str, Any]] = field(default_factory=list)

    def check(self, name: str, ok: bool, detail: Any = "") -> None:
        self.checks.append({"check": name, "ok": bool(ok), "detail": _jsonable(detail)})


def drive(composition, bound_inputs, max_steps: int = 64) -> list[dict[str, Any]]:
    runner = composition.runner
    cursor = runner.initial_cursor()
    trace: list[dict[str, Any]] = []
    for _ in range(max_steps):
        node = cursor.node_id
        step = runner.advance(cursor, bound_inputs=bound_inputs)
        trace.append(
            {
                "node": node,
                "status": step.status,
                "code": step.code,
                "detail": step.detail,
                "stage": _jsonable(step.stage) if getattr(step, "stage", None) else None,
                "cursor": {"nodeId": step.cursor.node_id, "stageIndex": step.cursor.stage_index},
            }
        )
        if step.status in (
            RunnerStatus.GOAL_PASS,
            RunnerStatus.FAILED,
            RunnerStatus.REJECTED,
            RunnerStatus.WAITING,
        ):
            return trace
        cursor = step.cursor
    raise HarnessError("the Procedure did not terminate within the step budget")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--work", default="/tmp/create-full-work")
    parser.add_argument("--artifact", default=str(DEFAULT_ARTIFACT))
    parser.add_argument("--manifest-schema", default=str(DEFAULT_MANIFEST_SCHEMA))
    parser.add_argument("--sidecar", default=str(DEFAULT_SIDECAR))
    parser.add_argument("--plugin-package", required=True)
    parser.add_argument("--provider-binary", default="/tmp/provider-live/ca-client-tools")
    parser.add_argument("--mock-amf-binary", default="/tmp/provider-live/mock-amf-head")
    parser.add_argument("--mock-amf-listen", default="127.0.0.1:18091")
    parser.add_argument(
        "--gateway-listen", default="",
        help="fixed deployment-gateway h2c address (the lifecycle scenario keeps "
             "the real AMF peer pointed at it while later legs bind the same port)")
    parser.add_argument(
        "--lifecycle", action="store_true",
        help="one real Mock AMF scenario drives create -> modify -> release; the "
             "create leg stops at the next await-control barrier")
    parser.add_argument(
        "--keep-mock-amf", action="store_true",
        help="leave the real Mock AMF peer running at its await-control barrier "
             "and record its pid/configuration for the following legs")
    parser.add_argument("--receipts-dir", default="/tmp/provider-live/receipts-live")
    parser.add_argument("--supi", default=BUSINESS_CONTEXT["supi"])
    parser.add_argument("--psi", type=int, default=BUSINESS_CONTEXT["pduSessionId"])
    parser.add_argument("--dnn", default=BUSINESS_CONTEXT["dnn"])
    parser.add_argument("--sst", type=int, default=1)
    parser.add_argument("--sd", default="000001")
    parser.add_argument("--n3-address", default="10.10.0.8")
    parser.add_argument("--n3-teid", type=int, default=1001)
    parser.add_argument("--session-ref", default="")
    parser.add_argument("--external-request-id", default="")
    parser.add_argument("--invocation-prefix", default="")
    parser.add_argument("--deployment-id", default="urn:connectionagent:deployment:ac-lab")
    parser.add_argument("--owner-instance-id", default="urn:openamsm:owner-instance:smf-local-wsl")
    parser.add_argument("--provider-timeout", type=float, default=30.0)
    parser.add_argument(
        "--amf-update-mode",
        choices=("control", "early"),
        default="control",
        help=(
            "control: the AMF waits for the Host to park, then its UpdateSMContext "
            "is relayed to the Owner and re-ingested as the same-Run continuation. "
            "early: the AMF answers N1N2 inside the Provider call window so the "
            "Owner terminalises the receipt in flight (full lifecycle; the "
            "continuation Event is not exercised)."
        ),
    )
    parser.add_argument(
        "--expect-parked-stop",
        action="store_true",
        help="label a control-mode run that stops at the Owner parked frame as an honest expected stop",
    )
    args = parser.parse_args(argv)

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    session_ref = args.session_ref or f"host-create-full-{stamp}"
    external_id = args.external_request_id or f"create-full-req-{stamp}"
    invocation_prefix = args.invocation_prefix or f"cf-orig-{stamp}"
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    receipts_dir = Path(args.receipts_dir)

    result = RunResult()
    evidence: dict[str, Any] = {
        "kind": "sr-010-host-driven-create-full-real-lab",
        "realLab": True,
        "labFree": False,
        "generatedAtUtc": stamp,
        "businessRequest": {
            "supi": args.supi,
            "pduSessionId": args.psi,
            "dnn": args.dnn,
            "sNssai": {"sst": args.sst, "sd": args.sd},
        },
        "identities": {
            "sessionRef": session_ref,
            "externalRequestId": external_id,
            "invocationPrefix": invocation_prefix,
            "deploymentId": args.deployment_id,
            "ownerInstanceId": args.owner_instance_id,
        },
    }
    result.evidence = evidence

    admitted = admit_artifact(Path(args.artifact), Path(args.manifest_schema))
    assurance = admitted["assurance"]
    procedure_document = admitted["procedureDocument"]
    node_capabilities = admitted["nodeCapabilities"]
    evidence["admission"] = {
        "artifactPath": args.artifact,
        "skillId": assurance.skill_id,
        "artifactManifestSha256": admitted["manifestSha256"],
        "artifactOutputDigests": admitted["outputDigests"],
        "businessCapabilities": sorted(assurance.business_capability_ids),
        "capabilityBindings": {
            capability: {
                "callableId": view.callable_id,
                "effect": view.effect,
                "owner": view.owner,
            }
            for capability, view in assurance.capability_bindings.items()
        },
        "assuranceDigest": admitted["assuranceDigest"],
        "whenProgramsLoaded": admitted["whenProgramsLoaded"],
        **admitted["admission"],
    }

    package = load_runtime_bindings(yaml.safe_load(Path(args.sidecar).read_text(encoding="utf-8")))
    owner_context = build_owner_context(
        assurance,
        supi=args.supi,
        psi=args.psi,
        session_ref=session_ref,
        deployment_id=args.deployment_id,
        owner_instance_id=args.owner_instance_id,
    )
    resolved_bindings = verify_procedure_bindings(
        procedure_document=procedure_document,
        package=package,
        owner_context=owner_context,
    )
    evidence["bindings"] = {
        "sidecar": args.sidecar,
        "sidecarSha256": "sha256:" + _sha256_file(Path(args.sidecar)),
        "sidecarApiVersion": package.api_version,
        "providerId": package.provider_id,
        "ownerVersion": package.owner_version,
        "mutationBindingsInSidecar": len(package.mutation_bindings()),
        "resolvedMutations": {
            capability: {
                "runtimeBindingId": binding.runtime_binding_id,
                "backendOperationId": binding.backend_operation_id,
                "ownerCallableId": binding.owner_callable_id,
                "effect": binding.effect,
                "requiredHostFields": list(binding.required_host_fields),
            }
            for capability, binding in resolved_bindings.items()
        },
    }

    procedure_inputs = {
        "supi": args.supi,
        "pduSessionId": args.psi,
        "dnn": args.dnn,
        "sNssai": {"sst": args.sst, "sd": args.sd},
    }
    resolved_document, static_substitutions = static_input_arguments(
        procedure_document, procedure_inputs
    )
    evidence["procedureAdapters"] = {
        "startNode": resolved_document.get("start"),
        "startNodeSlice": None,
        "staticInputSubstitutions": static_substitutions,
        "dynamicArgumentResolution": (
            "harness adapter: <node>.operation.output.* from the real prior Owner "
            "responses; parked signal_access outputs from a real Owner SSM context "
            "read (no receipt outputs exist for a parked invoke)"
        ),
    }

    # ---- plugin package / manager / provider --------------------------------
    provenance = prepare_plugin_package(
        package_dir=Path(args.plugin_package), work_root=work
    )
    evidence["plugin"] = {
        **provenance,
        "expectedDocumentedBinarySha256": (
            "1b162c8f745f14e695252bc36d6e72bdeccc0cf6788f9b68fe011f280b426e78 "
            "(go1.26.6 reference build; this run's binary is recorded verbatim)"
        ),
    }
    inbound = work / "host-inbound"
    outbound = work / "host-outbound"
    inbound.mkdir(parents=True, exist_ok=True)
    outbound.mkdir(parents=True, exist_ok=True)
    store = ArtifactStore(work / "artifact-store", limits=ArtifactLimits())
    staging = PluginArtifactStaging(
        inbound_directory=inbound, outbound_directory=outbound
    )
    manifest = load_manifest(provenance["packageRoot"] + "/plugin.yaml")
    contract = PluginEventContract.from_manifest(manifest)
    evidence["pluginContract"] = {
        "pluginId": manifest.plugin_id,
        "version": manifest.version,
        "extensions": sorted(manifest.extensions),
        "declaredEvents": sorted(manifest.event_bindings),
        "declaredResponses": sorted(manifest.response_bindings),
        "createInputSlots": [
            {"slot": slot.slot, "mediaType": slot.media_type, "required": slot.required}
            for slot in contract.input_slots(CREATE_EVENT)
        ],
        "continuationInputSlots": [
            {"slot": slot.slot, "mediaType": slot.media_type, "required": slot.required}
            for slot in contract.input_slots(CONTINUATION_EVENT)
        ],
    }

    proxy_host = TestDoubleCaptureProxyHost()
    plugin_listen = "127.0.0.1:%d" % _free_port()
    manager = PluginManager(
        host=proxy_host,
        timeouts=PluginTimeouts(),
        config={
            "peerId": "mock-amf-create-full",
            "externalRequestHeader": "X-CA-Request-Id",
            "sbi": {"listenAddress": plugin_listen, "maxRequestBytes": 1 << 20},
            "timeouts": {
                "ackTimeoutMs": 300000,
                "deliveryTimeoutMs": 300000,
                "shutdownGraceMs": 3000,
            },
            "limits": {"maxResponseBytes": 1 << 20},
        },
        artifact_staging=staging,
        artifact_store=store,
    )
    boundary = ActionBoundary(
        manager,
        plugin_id=PROVIDER_PLUGIN_ID,
        capability_bindings={
            capability: view.callable_id
            for capability, view in assurance.capability_bindings.items()
        },
    )
    journal = InMemoryInvocationJournal()
    receipt_source = LiveProviderResponseSource(
        driver=None,  # bound below
        receipts_dir=receipts_dir,
    )
    # The evidence port is constructed after the driver exists; use a small
    # forwarder so the port instance identity stays stable for the policy.
    class _EvidencePort:
        def __init__(self) -> None:
            self.inner: LiveProviderResponseSource | None = None

        def fetch(self, original_invocation_id: str):
            assert self.inner is not None
            return self.inner.fetch_response(original_invocation_id)

        def fetch_response(self, original_invocation_id: str):
            assert self.inner is not None
            return self.inner.fetch_response(original_invocation_id)

    evidence_port = _EvidencePort()
    owner_evidence = ProviderOwnerEvidenceSource(evidence_port)

    callable_to_capability = {
        view.callable_id: capability
        for capability, view in assurance.capability_bindings.items()
    }
    owner_outputs = OwnerOutputEvidence(manager, supi=args.supi, psi=args.psi)
    materializer = ProviderArgumentMaterializer(
        node_capabilities, callable_to_capability, owner_outputs=owner_outputs
    )
    specs, described = provider_bindings_from_sidecar(package)
    specs.append(
        ProviderBindingSpec(
            CONTEXT_READ_CALLABLE,
            "openamsm.smf.mas.context.read",
            effect="READ",
        )
    )
    specs.append(
        ProviderBindingSpec(
            DECODE_CALLABLE,
            "protocol.nas.5gsm.decode",
            effect="READ",
            input_slots=(ArtifactSlotSpec("/n1_sm", "n1Message", NAS, True),),
        )
    )
    artifact_root = Path(tempfile.mkdtemp(prefix="create-full-provider-artifacts-"))
    provider_config = ProviderV2Config(
        provider_id=PROVIDER_PLUGIN_ID,
        provider_version=PROVIDER_VERSION,
        catalog_version=PROVIDER_CATALOG_VERSION,
        executable=args.provider_binary,
        args=("provider", "serve"),
        bindings=tuple(specs),
        limits=ProviderLimits(max_call_duration_ms=30000),
        artifact_limits=ArtifactLimits(
            max_artifact_bytes=1024 * 1024,
            max_aggregate_bytes=1024 * 1024,
            max_attachments=2,
            request_timeout_ms=3000,
            ttl_seconds=300.0,
        ),
        artifact_root=artifact_root,
        initialize_timeout=20.0,
        request_timeout=args.provider_timeout,
        shutdown_timeout=5.0,
        host_instance_id=f"host-create-full-{stamp}",
        provider_instance_id=f"provider-create-full-{stamp}",
        producer_invocation_id=None,
    )
    driver = RecordingProviderDriver(provider_config, materializer=materializer)
    receipt_source._driver = driver
    evidence_port.inner = receipt_source
    manager.register_driver(driver)
    evidence["provider"] = {
        "binary": args.provider_binary,
        "binarySha256": "sha256:" + _sha256_file(Path(args.provider_binary)),
        "declaredBindings": described,
        "availableCallables": sorted(driver.available_callables()),
        "bindingStatuses": {
            spec.callable_id: driver.binding_status(spec.callable_id) for spec in specs
        },
        "artifactChannelConfigured": driver.artifact_channel is not None,
        "readBindings": {
            "contextRead": {"callableId": CONTEXT_READ_CALLABLE, "effect": "READ"},
            "codecDecode": {
                "callableId": DECODE_CALLABLE,
                "effect": "READ",
                "artifactInputSlots": [
                    {"pointer": "/n1_sm", "slot": "n1Message", "mediaType": NAS, "required": True}
                ],
            },
        },
    }

    catalog = SkillCatalog()
    catalog.activate_assured((assurance,))
    run_context = {
        "request.supi": args.supi,
        "request.pduSessionId": args.psi,
        "request.dnn": args.dnn,
        "request.sNssai": {"sst": args.sst, "sd": args.sd},
    }
    predicates = ReceiptGatedPredicates(
        node_capabilities, receipt_source, journal
    )
    policy = DeploymentRunPolicy(
        owner_context=owner_context,
        predicates=predicates,
        owner_evidence=owner_evidence,
        bindings=package,
        run_context=run_context,
    )
    observation_bindings = {
        DECODE_CAPABILITY: (
            ObservationMaterialBinding(
                source_slot="n1.request",
                slot="n1Message",
                media_type=NAS,
                required=True,
            ),
        )
    }
    agent_host = AgentHost(
        catalog=catalog,
        contract=contract,
        procedures=ProcedureSource(resolved_document),
        selection_model=SelectionTestDouble(),
        when_evaluator=WhenTestDouble(),
        policy=policy,
        boundary=boundary,
        journal=journal,
        invocation_ids=AgentHostInvocationIds(prefix=invocation_prefix),
        run_id_prefix="create-full-run",
        continuation_event_types=(CONTINUATION_EVENT,),
        mutation_continuation_event_types={CREATE_EVENT: CONTINUATION_EVENT},
        artifact_store=store,
        context_projections={PLUGIN_ID: {CREATE_EVENT: CONTEXT_PROJECTION}},
        observation_materials=observation_bindings,
        mutation_identity=ProviderCorrelationIdentity(
            owner_context,
            deployment_id=args.deployment_id,
            owner_instance_id=args.owner_instance_id,
            prefix=invocation_prefix,
        ),
    )
    proxy_host.target = agent_host
    evidence["testDoubles"] = {
        "whenEvaluator": WhenTestDouble.label,
        "selectionModel": SelectionTestDouble.label,
        "predicates": ReceiptGatedPredicates.label,
        "responseProjection": (
            "DeploymentRunPolicy response_for (create response = SBI gateway early ack; "
            "continuation response = 200 JSON projection; the Owner receipt schema "
            "carries no SBI response body)"
        ),
        "admission": (
            "fixture-permissive manifest schema + installed package catalog synthesized "
            "from the artifact dependencyClosure + synthetic SKILL.md (labelled, not "
            "official admission evidence)"
        ),
        "sbiGateway": "deployment adapter (path termination, create early ack, update relay)",
        "ownerOutputEvidence": OwnerOutputEvidence.label,
        "argumentMaterialization": (
            "harness adapter: inputs.* static + <node>.operation.output.* from real "
            "prior Owner responses"
        ),
    }

    process = None
    mock_amf = None
    gateway = SbiGateway(
        external_request_id=external_id,
        receipts_source=receipt_source,
        parked_receipt_prefix=invocation_prefix,
        update_mode=args.amf_update_mode,
        listen=args.gateway_listen,
    )
    evidence["amfUpdateMode"] = args.amf_update_mode
    evidence["lifecycle"] = {
        "enabled": bool(args.lifecycle),
        "gatewayListen": gateway.address,
        "keepMockAmf": bool(args.keep_mock_amf),
        "mockAmfListen": args.mock_amf_listen,
    }
    delivery_transport = PluginManagerDeliveryTransport(manager, PLUGIN_ID)
    delivery_stop = threading.Event()
    delivery_records: list[dict[str, Any]] = []

    def delivery_loop() -> None:
        while not delivery_stop.is_set():
            try:
                pending = agent_host.pending_deliveries()
                if pending:
                    results = agent_host.deliver_pending(delivery_transport)
                    for item in results:
                        delivery_records.append(
                            {
                                "status": item.status,
                                "statusCode": item.status_code,
                                "error": item.error,
                                "responseChannelId": item.pending.response_channel_id,
                                "eventType": item.pending.event_type,
                            }
                        )
            except Exception as exc:  # noqa: BLE001 - recorded
                delivery_records.append(
                    {"error": f"{type(exc).__name__}: {exc}"[:500]}
                )
            time.sleep(0.05)

    delivery_thread = threading.Thread(
        target=delivery_loop, name="delivery-loop", daemon=True
    )
    phase: dict[str, Any] = {"status": "not_started"}
    try:
        process = manager.start(provenance["packageRoot"] + "/plugin.yaml")
        evidence["pluginProcess"] = {
            "pid": process.pid,
            "state": process.state.value,
            "extensions": sorted(process.extensions),
        }
        result.check("plugin_reaches_ready", process.state.value == "READY", process.state.value)
        result.check(
            "provider_bindings_ready",
            all(
                driver.binding_status(spec.callable_id) == "READY" for spec in specs
            ),
            {
                spec.callable_id: driver.binding_status(spec.callable_id)
                for spec in specs
            },
        )
        gateway.plugin_address = plugin_listen
        delivery_thread.start()
        amf_listen = args.mock_amf_listen
        config_path, scenario_path = write_mock_amf_inputs(
            work,
            listen=amf_listen,
            gateway_address=gateway.address,
            supi=args.supi,
            psi=args.psi,
            dnn=args.dnn,
            sst=args.sst,
            sd=args.sd,
            n3_address=args.n3_address,
            n3_teid=args.n3_teid,
            update_mode=args.amf_update_mode,
            lifecycle=args.lifecycle,
        )
        amf_stdout = work / "mock-amf.stdout.log"
        amf_stderr = work / "mock-amf.stderr.log"
        stdout_handle = amf_stdout.open("wb")
        stderr_handle = amf_stderr.open("wb")
        mock_amf = subprocess.Popen(
            [
                args.mock_amf_binary,
                "run",
                "--config",
                str(config_path),
                "--scenario",
                str(scenario_path),
                "--json",
            ],
            stdout=stdout_handle,
            stderr=stderr_handle,
        )
        evidence["mockAmf"] = {
            "binary": args.mock_amf_binary,
            "binarySha256": "sha256:" + _sha256_file(Path(args.mock_amf_binary)),
            "listen": amf_listen,
            "nsmfApiRoot": "http://" + gateway.address,
            "routePath": "create -> deployment gateway -> plugin ingress; update -> gateway -> real Owner SMF then plugin ingress",
            "routing": "openamsm_agent_step_override",
            "scenario": str(scenario_path),
            "config": str(config_path),
        }
        deadline = time.monotonic() + 30
        ready = False
        while time.monotonic() < deadline:
            text = amf_stdout.read_text(errors="replace") if amf_stdout.exists() else ""
            if "MOCK_AMF_READY" in text:
                ready = True
                break
            time.sleep(0.1)
        result.check("mock_amf_ready", ready, amf_stdout.read_text(errors="replace")[:500])

        # ---- wait for the create Run to park at signal_access --------------
        park_deadline = time.monotonic() + 120
        parked: Any = None
        rejected_early = False
        while time.monotonic() < park_deadline:
            for execution in agent_host.executions:
                if getattr(execution, "status", None) == "waiting":
                    parked = execution
                    break
            if parked is not None:
                break
            if args.amf_update_mode != "control" and any(
                getattr(execution, "status", None)
                in ("succeeded", "failed", "rejected")
                for execution in agent_host.executions
            ):
                # Early completion mode: the Run finishes in flight; there is no
                # parked wait to arm.
                break
            if any(
                record.disposition == "rejected" for record in process.ingress_records
            ):
                rejected_early = True
                break
            time.sleep(0.1)
        evidence["createPhase"] = {
            "mode": args.amf_update_mode,
            "parked": parked is not None,
            "rejectedEarly": rejected_early,
            "hostErrors": proxy_host.host_errors,
            "execution": _jsonable(parked) if parked is not None else None,
            "ingressRecords": [
                {
                    "disposition": record.disposition,
                    "hostCalled": record.host_called,
                    "eventType": record.event.event_type if record.event else None,
                    "errorCode": record.error_code,
                }
                for record in process.ingress_records
            ],
            "waitingRunIds": list(agent_host.waiting_run_ids),
        }
        if args.amf_update_mode == "control":
            result.check(
                "create_run_parked_at_owner_frame",
                parked is not None,
                {
                    "executionStatus": getattr(parked, "status", None),
                    "waitingRunIds": list(agent_host.waiting_run_ids),
                },
            )
        if parked is not None:
            parked_mutation = parked.terminal.cursor.parked
            parked_invocation_id = getattr(parked_mutation, "original_invocation_id", "")
            gateway.parked_invocation_id = parked_invocation_id
            evidence["createPhase"]["parkedMutation"] = _jsonable(parked_mutation)
            # Give the Manager IPC reader a moment to return from the parked
            # handle_event before the continuation ingress arrives.
            time.sleep(1.0)
            try:
                status, headers, body = h2_request(
                    amf_listen,
                    "POST",
                    "/mock-amf/v1/continue",
                    headers={"content-length": "0"},
                    body=b"",
                    timeout=10.0,
                )
                evidence["createPhase"]["controlSignal"] = {
                    "path": "/mock-amf/v1/continue",
                    "status": status,
                    "headers": dict(headers),
                    "body": body.decode("utf-8", "replace")[:500],
                }
                result.check(
                    "mock_amf_control_signal_accepted", status in (200, 204), status
                )
            except Exception as exc:  # noqa: BLE001 - recorded
                evidence["createPhase"]["controlSignal"] = {
                    "error": f"{type(exc).__name__}: {exc}"[:500]
                }
                result.check("mock_amf_control_signal_accepted", False, repr(exc))

        # ---- wait for the resumed Run terminal ----------------------------
        terminal: Any = None
        terminal_deadline = time.monotonic() + 180
        while time.monotonic() < terminal_deadline:
            for execution in agent_host.executions:
                if getattr(execution, "status", None) in (
                    "succeeded",
                    "failed",
                    "rejected",
                ):
                    terminal = execution
                    break
            if terminal is not None:
                break
            time.sleep(0.1)
        if terminal is None and agent_host.last_execution is not None:
            terminal = agent_host.last_execution
        evidence["resumePhase"] = {
            "terminal": _jsonable(terminal) if terminal is not None else None,
            "ingressRecords": [
                {
                    "disposition": record.disposition,
                    "hostCalled": record.host_called,
                    "eventType": record.event.event_type if record.event else None,
                    "errorCode": record.error_code,
                }
                for record in process.ingress_records
            ],
            "waitingRunIds": list(agent_host.waiting_run_ids),
            "deliveries": delivery_records,
        }
        result.check(
            "same_run_resumed_to_terminal"
            if args.amf_update_mode == "control"
            else "run_reached_terminal_in_flight",
            terminal is not None
            and getattr(terminal, "status", None) == "succeeded",
            {
                "status": getattr(terminal, "status", None),
                "code": getattr(terminal, "code", None),
                "runId": getattr(getattr(terminal, "run", None), "run_id", None),
            },
        )
        # One Run: the create Run and the resumed Run are the same id.
        run_ids = {execution.run.run_id for execution in agent_host.executions}
        evidence["runIdentity"] = {"runIds": sorted(run_ids), "count": len(run_ids)}
        if args.amf_update_mode == "control":
            result.check(
                "continuation_resumed_the_same_run", len(run_ids) == 1, sorted(run_ids)
            )
        # The continuation must NOT have re-dispatched the parked mutation.
        journal_entries = dict(getattr(journal, "_entries", {}))
        signal_entries = [
            entry
            for entry in journal_entries.values()
            if getattr(entry, "node_id", None) == "signal_access"
        ]
        evidence["signalJournal"] = [
            {
                "originalInvocationId": entry.original_invocation_id,
                "dispatchPhase": entry.dispatch_phase,
                "callableId": entry.callable_id,
                "transaction": dict(entry.transaction.as_mapping()),
            }
            for entry in signal_entries
        ]
        result.check(
            "signal_access_dispatched_exactly_once",
            len(signal_entries) == 1,
            len(signal_entries),
        )
        result.check(
            "signal_access_journal_reached_attempted",
            bool(signal_entries)
            and signal_entries[0].dispatch_phase == "attempted",
            [entry.dispatch_phase for entry in signal_entries],
        )
        parked_invocation_id = ""
        if parked is not None:
            parked_invocation_id = getattr(
                parked.terminal.cursor.parked, "original_invocation_id", ""
            )
        elif signal_entries:
            parked_invocation_id = signal_entries[0].original_invocation_id
        parked_receipt = receipt_source._receipt_from_store(parked_invocation_id)
        evidence["parkedSignalReceipt"] = _jsonable(parked_receipt)
        result.check(
            "parked_signal_receipt_terminal_committed_after_resume",
            bool(parked_receipt)
            and parked_receipt.get("phase") == "TERMINAL"
            and parked_receipt.get("state") == "COMMITTED",
            {
                "mode": args.amf_update_mode,
                "phase": (parked_receipt or {}).get("phase"),
                "state": (parked_receipt or {}).get("state"),
                "receiptId": (parked_receipt or {}).get("receiptId"),
            },
        )
        evidence["hostErrors"] = proxy_host.host_errors
        evidence["resumePhase"]["hostErrors"] = proxy_host.host_errors
        # Give the delivery loop + the asynchronous create forward a moment to
        # record the real plugin SBI response before teardown.
        time.sleep(2.0)
    except Exception as exc:  # noqa: BLE001 - record, never upgrade
        evidence["error"] = {
            "type": type(exc).__name__,
            "message": str(exc)[:2000],
            "traceback": traceback.format_exc()[-6000:],
        }
        phase["status"] = "error"
    finally:
        delivery_stop.set()
        try:
            delivery_thread.join(10)
        except Exception:  # noqa: BLE001
            pass
        if mock_amf is not None:
            if args.keep_mock_amf:
                # Leave the real AMF-side peer alive at its next await-control
                # barrier so the following legs keep the SAME peer session state.
                lifecycle_state = {
                    "pid": mock_amf.pid,
                    "mockAmfListen": args.mock_amf_listen,
                    "gatewayListen": gateway.address,
                    "scenario": str(work / "mock-amf-scenario.yaml"),
                    "config": str(work / "mock-amf.yaml"),
                    "stdout": str(work / "mock-amf.stdout.log"),
                    "stderr": str(work / "mock-amf.stderr.log"),
                    "keptRunning": True,
                }
                (out / "lifecycle-create-state.json").write_text(
                    json.dumps(lifecycle_state, indent=2) + "\n", encoding="utf-8")
                evidence["mockAmfKeptRunning"] = lifecycle_state
            else:
                try:
                    mock_amf.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    mock_amf.kill()
                    mock_amf.wait(timeout=10)
                evidence["mockAmfResult"] = {
                    "exitCode": mock_amf.returncode,
                    "stdout": (work / "mock-amf.stdout.log").read_text(errors="replace"),
                    "stderr": (work / "mock-amf.stderr.log").read_text(errors="replace")[-8000:],
                }
        try:
            manager.shutdown_all()
        except Exception as exc:  # noqa: BLE001
            evidence["pluginShutdownError"] = f"{type(exc).__name__}: {exc}"[:500]
        try:
            driver.close()
        except Exception as exc:  # noqa: BLE001
            evidence["providerCloseError"] = f"{type(exc).__name__}: {exc}"[:500]
        gateway.close()
        if process is not None:
            evidence["ingressRecordsFinal"] = [
                {
                    "disposition": record.disposition,
                    "hostCalled": record.host_called,
                    "eventType": record.event.event_type if record.event else None,
                    "errorCode": record.error_code,
                }
                for record in process.ingress_records
            ]

    # ---- evidence assembly -------------------------------------------------
    gateways_records = list(gateway.records)
    evidence["sbiGateway"] = {
        "address": gateway.address,
        "records": gateways_records,
    }
    evidence["executions"] = [_jsonable(item) for item in agent_host.executions]
    evidence["journalEntries"] = {
        invocation_id: {
            "originalInvocationId": entry.original_invocation_id,
            "nodeId": entry.node_id,
            "capabilityId": entry.capability_id,
            "callableId": entry.callable_id,
            "effect": entry.effect,
            "dispatchPhase": entry.dispatch_phase,
            "argumentDigest": entry.argument_digest,
            "owner": dict(entry.owner.as_mapping()),
            "scope": dict(entry.scope.as_mapping()),
            "transaction": dict(entry.transaction.as_mapping()),
        }
        for invocation_id, entry in dict(getattr(journal, "_entries", {})).items()
    }
    evidence["providerInvocations"] = dict(driver.invocations)
    evidence["providerResponses"] = dict(driver.responses)
    evidence["predicateEvaluator"] = {
        "label": ReceiptGatedPredicates.label,
        "calls": predicates.calls,
    }
    evidence["argumentMaterialization"] = {
        "unresolved": materializer.unresolved,
        "substitutions": materializer.substitutions,
    }
    evidence["ownerOutputEvidence"] = {
        "label": OwnerOutputEvidence.label,
        "reads": owner_outputs.reads,
    }
    evidence["ownerEvidenceFetches"] = receipt_source.fetches
    evidence["deliveries"] = delivery_records

    # Real receipt snapshots for every journaled invocation.
    receipts: dict[str, Any] = {}
    for entry in dict(getattr(journal, "_entries", {})).values():
        receipt = receipt_source._receipt_from_store(entry.original_invocation_id)
        receipts[entry.original_invocation_id] = _jsonable(receipt)
    evidence["ownerReceipts"] = receipts
    committed = [
        {
            "originalInvocationId": invocation_id,
            "nodeId": record["nodeId"],
            "capabilityId": record["capabilityId"],
            "callableId": record["callableId"],
            "receiptId": (receipts.get(invocation_id) or {}).get("receiptId"),
            "phase": (receipts.get(invocation_id) or {}).get("phase"),
            "state": (receipts.get(invocation_id) or {}).get("state"),
            "commitState": ((receipts.get(invocation_id) or {}).get("commit") or {}).get(
                "commitState"
            ),
            "ownerBuildIdentity": (
                (receipts.get(invocation_id) or {}).get("owner") or {}
            ).get("buildIdentity"),
            "transactionCorrelation": (
                (receipts.get(invocation_id) or {}).get("transaction") or {}
            ).get("correlationId"),
            "journalCorrelation": record["transaction"].get("correlationId"),
        }
        for invocation_id, record in evidence["journalEntries"].items()
        if (receipts.get(invocation_id) or {}).get("phase") == "TERMINAL"
        and (receipts.get(invocation_id) or {}).get("state") == "COMMITTED"
    ]
    evidence["committedMutations"] = committed
    evidence["committedCount"] = len(committed)

    # ---- checks -----------------------------------------------------------
    result.check("admission_skill_id", assurance.skill_id == SKILL_ID, assurance.skill_id)
    result.check(
        "sidecar_resolved_13_mutations",
        len(resolved_bindings) == 13,
        sorted(resolved_bindings),
    )
    terminal_execution = next(
        (
            execution
            for execution in agent_host.executions
            if getattr(execution, "status", None) == "succeeded"
        ),
        None,
    )
    result.check(
        "procedure_reached_goal_pass",
        terminal_execution is not None
        and getattr(terminal_execution.terminal, "status", None) == RunnerStatus.GOAL_PASS,
        getattr(getattr(terminal_execution, "terminal", None), "code", None),
    )
    result.check(
        "all_13_mutations_committed",
        len(committed) == 13,
        [item["nodeId"] for item in committed],
    )
    result.check(
        "all_receipts_terminal_committed_with_owner_identity",
        all(
            item["phase"] == "TERMINAL"
            and item["state"] == "COMMITTED"
            and item["commitState"] == "COMMITTED"
            and item["ownerBuildIdentity"] == EXPECTED_OWNER_BUILD_IDENTITY
            for item in committed
        )
        and len(committed) == 13,
        [
            {
                "node": item["nodeId"],
                "phase": item["phase"],
                "state": item["state"],
                "commit": item["commitState"],
                "owner": item["ownerBuildIdentity"],
            }
            for item in committed
        ],
    )
    result.check(
        "transaction_correlation_matches_journal",
        all(
            item["transactionCorrelation"] == item["journalCorrelation"]
            for item in committed
        ),
        [
            {"node": item["nodeId"], "journal": item["journalCorrelation"], "receipt": item["transactionCorrelation"]}
            for item in committed
            if item["transactionCorrelation"] != item["journalCorrelation"]
        ],
    )
    create_record = next(
        (record for record in gateways_records if record.get("kind") == "create"), None
    )
    update_record = next(
        (record for record in gateways_records if record.get("kind") == "update"), None
    )
    amf_scenario_doc: dict[str, Any] = {}
    amf_stdout_text = (evidence.get("mockAmfResult") or {}).get("stdout", "")
    if not amf_stdout_text and args.keep_mock_amf:
        # The kept peer only prints its final scenario JSON when the whole
        # lifecycle scenario ends; until then its live event log is the evidence.
        kept = evidence.get("mockAmfKeptRunning") or {}
        stderr_path = kept.get("stderr")
        if stderr_path and Path(stderr_path).is_file():
            amf_stdout_text = Path(stderr_path).read_text(errors="replace")
        evidence["mockAmfLiveEventLog"] = {
            "path": stderr_path,
            "namfN1N2Accepted": [
                line for line in amf_stdout_text.splitlines()
                if "event=namf.n1n2.accepted" in line
            ][-3:],
            "namfN1N2Parsed": [
                line for line in amf_stdout_text.splitlines()
                if "event=namf.n1n2.parsed" in line
            ][-3:],
        }
    _json_start = amf_stdout_text.find("{")
    if _json_start >= 0:
        try:
            amf_scenario_doc = json.loads(amf_stdout_text[_json_start:])
        except ValueError:
            amf_scenario_doc = {}
    amf_events = amf_scenario_doc.get("events") or []
    n1n2_parsed = next(
        (event for event in amf_events if event.get("type") == "namf.n1n2.parsed"), None
    )
    n1n2_received = next(
        (event for event in amf_events if event.get("type") == "namf.n1n2.received"), None
    )
    create_bound = next(
        (event for event in amf_events if event.get("type") == "nsmf.create.bound"), None
    )
    evidence["n1n2"] = {
        "source": (
            "real Owner Namf N1N2 transfer received by the real Mock AMF "
            "(namf-comm POST accepted 200 N1_N2_TRANSFER_INITIATED)"
        ),
        "createRequestN1Sha256": (create_bound or {}).get("detail", {}).get("createN1Digest"),
        "createRequestN1Bytes": (create_bound or {}).get("detail", {}).get("createN1Bytes"),
        "n1Sha256": (n1n2_parsed or {}).get("detail", {}).get("n1Digest"),
        "n1Bytes": (n1n2_parsed or {}).get("detail", {}).get("n1Bytes"),
        "n2Sha256": (n1n2_parsed or {}).get("detail", {}).get("n2Digest"),
        "n2Bytes": (n1n2_parsed or {}).get("detail", {}).get("n2Bytes"),
        "ngapIeType": (n1n2_parsed or {}).get("detail", {}).get("ngapIeType"),
        "upfTeid": (n1n2_parsed or {}).get("detail", {}).get("upfTeid"),
        "upfAddress": (n1n2_parsed or {}).get("detail", {}).get("upfAddress"),
        "qosFlowIdsBase64": (n1n2_parsed or {}).get("detail", {}).get("qosFlowIds"),
        "receivedDigests": {
            "n1": (n1n2_received or {}).get("detail", {}).get("n1Digest"),
            "n2": (n1n2_received or {}).get("detail", {}).get("n2Digest"),
        },
        "amfAcceptedCause": next(
            (
                event.get("detail", {}).get("cause")
                for event in amf_events
                if event.get("type") == "namf.n1n2.accepted"
            ),
            None,
        ),
    }
    if args.keep_mock_amf:
        live = evidence.get("mockAmfLiveEventLog") or {}
        result.check(
            "real_n1_n2_transfer_accepted_by_real_mock_amf",
            bool(live.get("namfN1N2Accepted"))
            and any("N1_N2_TRANSFER_INITIATED" in line
                    for line in live.get("namfN1N2Accepted") or []),
            live,
        )
    else:
        result.check(
            "real_n1_n2_transferred_to_real_mock_amf",
            bool(evidence["n1n2"]["n1Sha256"] and evidence["n1n2"]["n2Sha256"]),
            evidence["n1n2"],
        )
    result.check(
        "real_mock_amf_post_sm_contexts_forwarded_to_plugin",
        bool(create_record and create_record.get("forwardedToPlugin")),
        create_record,
    )
    if args.amf_update_mode == "control":
        result.check(
            "real_mock_amf_update_relayed_to_owner_then_plugin_continuation",
            bool(
                update_record
                and update_record.get("smfRequest", {}).get("status") == 204
                and update_record.get("pluginRequest", {}).get("status") in (200, 204)
            ),
            update_record,
        )
    else:
        result.check(
            "real_mock_amf_update_completed_owner_frame_in_flight",
            bool(
                update_record
                and update_record.get("smfRequest", {}).get("status") == 204
                and (update_record.get("pluginRequest") or {}).get("skipped")
            ),
            update_record,
        )
    result.check(
        "decode_n1_read_received_host_owned_n1_material",
        any(
            call.get("callableId") == DECODE_CALLABLE
            and call.get("artifactInputSlots")
            for call in driver.invocations.values()
        ),
        [
            {
                "callableId": call.get("callableId"),
                "artifactInputSlots": call.get("artifactInputSlots"),
            }
            for call in driver.invocations.values()
            if call.get("callableId") == DECODE_CALLABLE
        ],
    )
    if args.keep_mock_amf:
        result.check(
            "mock_amf_peer_kept_running_at_lifecycle_barrier",
            bool((evidence.get("mockAmfKeptRunning") or {}).get("pid")),
            evidence.get("mockAmfKeptRunning"),
        )
    else:
        result.check(
            "mock_amf_scenario_passed",
            bool(
                (evidence.get("mockAmfResult") or {}).get("exitCode") == 0
                and amf_scenario_doc.get("status") == "PASS"
            ),
            amf_stdout_text[:1000],
        )

    failed = [item for item in result.checks if not item["ok"]]
    evidence["checks"] = result.checks
    evidence["failedChecks"] = [item["check"] for item in failed]
    evidence["verdict"] = "PASS" if not failed else "FAIL"
    if evidence.get("error"):
        evidence["verdict"] = "ERROR"
    if args.expect_parked_stop and not evidence.get("error"):
        # Honest expected-stop labelling: this run *intends* to stop at the Owner
        # parked frame because the pinned lab Owner cannot terminalise a frame
        # after the Provider cancelled its orchestration stream (see README).
        # Only the checks that assume completion may fail; everything else must
        # pass and the exact stop mechanism must be recorded.
        expected_failures = {
            "same_run_resumed_to_terminal",
            "procedure_reached_goal_pass",
            "all_13_mutations_committed",
            "all_receipts_terminal_committed_with_owner_identity",
            "real_mock_amf_update_relayed_to_owner_then_plugin_continuation",
            "mock_amf_scenario_passed",
            "parked_signal_receipt_terminal_committed_after_resume",
        }
        unexpected = [c for c in failed if c["check"] not in expected_failures]
        host_errors = evidence.get("hostErrors") or []
        evidence["expectedStop"] = {
            "label": "STOPPED_AT_OWNER_PARKED_FRAME",
            "parked": (evidence.get("createPhase") or {}).get("parked"),
            "waitingRunIds": (evidence.get("createPhase") or {}).get("waitingRunIds"),
            "continuationDiagnostic": host_errors[-1] if host_errors else None,
            "parkedReceipt": evidence.get("parkedSignalReceipt"),
            "unexpectedFailures": [c["check"] for c in unexpected],
            "mechanism": (
                "The Host parked the same Run at signal_access (RUNNER_MUTATION_PARKED) "
                "after the Provider's 30 s invoke deadline. The AMF's real "
                "UpdateSMContext reached the real Owner SMF (HTTP 204) and then the "
                "real plugin ingress as nsmf.update-sm-context.continuation with the "
                "create Event correlation; the Host re-read the Owner durable receipt "
                "for the parked invocation. The receipt is still PREPARED because the "
                "pinned lab Owner's mas_orchestration_try_complete() destroys the "
                "frame without finalising the receipt once the orchestration stream "
                "is gone (src/smf/mas/common/mas-orchestration-sbi.c, 'if (!stream) "
                "smf_mas_frame_destroy(sess)' before smf_mas_receipt_finish). The "
                "Host therefore fails closed with "
                "AGENT_HOST_MUTATION_WAIT_CONTINUATION_UNRESOLVED and does not "
                "fabricate a commit."
            ),
        }
        evidence["verdict"] = (
            "STOPPED_AT_OWNER_PARKED_FRAME" if not unexpected else "FAIL"
        )
        failed = unexpected
    (out / "host-create-full-run.json").write_text(
        json.dumps(_jsonable(evidence), indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "verdict": evidence["verdict"],
                "failedChecks": [item["check"] for item in failed],
                "committedCount": evidence.get("committedCount"),
                "journalEntries": len(evidence.get("journalEntries") or {}),
                "mockAmfExit": (evidence.get("mockAmfResult") or {}).get("exitCode"),
                "error": evidence.get("error", {}).get("message") if evidence.get("error") else None,
            },
            indent=2,
        )
    )
    return 0 if not failed and not evidence.get("error") else 1


if __name__ == "__main__":
    raise SystemExit(main())
