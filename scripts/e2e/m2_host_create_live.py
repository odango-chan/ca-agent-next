#!/usr/bin/env python3
"""Real-lab Host-driven PDU Session Create attempt (SR-010 / issue #94, phase 2).

This driver runs the **real merged Host runtime** against the **real Provider
process** and the **real OpenAMSM 2.8.0 Owner lab** for the formal Compiler/2
``establish-pdu-session-mas`` Procedure.

What is real in this run
------------------------
* the real ``establish-pdu-session-mas`` /2 artifact (manifest + procedure +
  request schema + when program bytes) from the Compiler validation store;
* host admission (``load_compiler2_layout`` + ``validate_assurance``), the
  Catalog generation, ``assemble_demo_path_from_run`` (ActionBoundary ->
  MutationGateway -> InvocationJournal -> ProviderOwnerEvidenceSource) and the
  real ProcedureRunner;
* the real published Provider v1 Runtime Bindings sidecar (owner 1.6.0) and the
  real ``ca-client-tools`` Provider process (``provider serve``, unchanged
  binary) dispatching typed ``hostInvocation`` MAS mutations;
* the real OpenAMSM lab (SMF/UPF/AMF/...) and therefore real Owner receipts,
  real commit proofs and (for ``create_user_plane``) real PFCP.

Documented harness-side adaptations (not Owner/Provider facts)
--------------------------------------------------------------
* ``START_NODE``: the compiled procedure is started at the first MUTATION node
  (``validate_subscription``) because the Host runtime on this head has no path
  to feed the ``decode_n1`` READ its Host-owned PRIVATE_MATERIAL (``n1_sm``).
  That gap is recorded in the evidence, not hidden.
* static ``inputs.<path>`` materialization in operation arguments (the
  documented adapter inherited from the M2 Modify evidence; the Runner passes
  compiled argument expressions verbatim).
* dynamic ``<node>.operation.output.<field>`` materialization in the Provider
  invocation arguments from the real prior Owner responses (same class of
  adapter: the Runner does not resolve compiled argument references).
* the stage predicates are evaluated by this driver's explicit, value-based
  evaluator (receipt-gated), because no product CEL runtime exists; it is
  labelled ``HARNESS_VALUE_BASED`` and never counts as CEL evaluation.

Usage (see ``run-create-live.sh``):
    uv run --no-sync --locked python scripts/e2e/m2_host_create_live.py \
        --out <dir> [--start-node validate_subscription]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from dataclasses import dataclass, fields as dataclass_fields, is_dataclass
from pathlib import Path
from typing import Any

import yaml

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ca_agent_next.artifacts import ArtifactLimits  # noqa: E402
from ca_agent_next.plugins import (  # noqa: E402
    PluginManager,
    ProviderBindingSpec,
    ProviderLimits,
    ProviderV2Config,
    StdioProviderV2Driver,
)
from ca_agent_next.runtime import (  # noqa: E402
    ActionBoundary,
    ActionScope,
    AgentHostInvocationIds,
    DemoOwnerContext,
    InMemoryInvocationJournal,
    MutationIdentity,
    OwnerIdentity,
    OwnerOutcomeStatus,
    OwnerScope,
    TransactionIdentity,
    ProviderOwnerEvidenceSource,
    RunnerStatus,
    assemble_demo_path_from_run,
    verify_procedure_bindings,
)
from ca_agent_next.runtime.provider_bindings import load_runtime_bindings  # noqa: E402
from ca_agent_next.skills import ResolverRun, SkillImporter  # noqa: E402
from ca_agent_next.skills._assurance import (  # noqa: E402
    InstalledPackage,
    assurance_digest,
    validate_assurance,
)
from ca_agent_next.skills._compiler2_artifact import load_compiler2_layout  # noqa: E402

DEFAULT_ARTIFACT = Path(
    r"C:\Users\z00587616\Documents\ConnectionAgent\.agent-tmp\skill-validation"
    r"\artifacts\establish-pdu-session-mas\artifact"
)
DEFAULT_SIDECAR = Path(
    r"C:\Users\z00587616\Documents\ConnectionAgent\_wt-provider59\artifacts\issue58"
    r"\sidecar160\runtime-bindings.yaml"
)
DEFAULT_MANIFEST_SCHEMA = REPO / "tests" / "fixtures" / "compiler2" / "artifact-manifest.schema.json"

SKILL_ID = "establish-pdu-session-mas"
CREATE_EVENT = "nsmf.create-sm-context"
PROVIDER_ID = "ca-client-tools.sbi"
PROVIDER_VERSION = "1.1.0-dev"
PROVIDER_CATALOG_VERSION = "3"
EXPECTED_OWNER_BUILD_IDENTITY = (
    "sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b"
)
START_NODE_FIRST_MUTATION = "validate_subscription"

BUSINESS_CONTEXT = {
    "supi": "imsi-999700000000001",
    "pduSessionId": 6,
    "dnn": "internet",
    "sNssai": {"sst": 1, "sd": "000001"},
}

READ_ONLY_CAPABILITIES = {"protocol.nas.5gsm.decode", "openamsm.smf.mas.context.read"}

#: Lab ``nf`` -> backend operation id for the Provider v2 driver. The two
#: READ capabilities are observation-only and never dispatch an Owner mutation.
READ_BACKENDS = {
    "openamsm.smf.mas.context.read": "openamsm.smf.mas.context.read",
    "protocol.nas.5gsm.decode": "protocol.nas.5gsm.decode",
}


def _sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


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
    if hasattr(value, "value"):  # enum
        return _jsonable(value.value)
    return repr(value)


def artifact_files(artifact_dir: Path) -> tuple[bytes, dict[str, bytes]]:
    manifest = (artifact_dir / "manifest.json").read_bytes()
    files = {
        path.relative_to(artifact_dir).as_posix(): path.read_bytes()
        for path in sorted(artifact_dir.rglob("*"))
        if path.is_file() and path.name != "manifest.json"
    }
    return manifest, files


class _WhenRuntimeLoadOnly:
    """CheckedExprRuntime seam: loads the compiled when program, evaluates none.

    The Host repository ships no CEL runtime (SR-013 external), so admission can
    only prove the compiled program bytes load. The *selection* ``when`` is a
    labelled test double in this run (no CEL executed).
    """

    def __init__(self) -> None:
        self.loads = 0

    def load(self, *, checked_expr: bytes, descriptor_set: bytes, declared_types):
        if not checked_expr or not descriptor_set:
            raise ValueError("empty checked expression / descriptor set")
        self.loads += 1
        # Admission projects the compiled when program and needs a callable
        # ``evaluate``; no CEL is executed (labelled TEST DOUBLE semantics).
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


@dataclass(frozen=True)
class SelectionTestDouble:
    """TEST DOUBLE for the model selection port (deterministic single choice)."""

    label = "DeterministicSelectionModel (test double)"

    def select(self, request):  # noqa: ANN001
        return request.candidates[0]


def admit_artifact(artifact_dir: Path, manifest_schema: Path) -> dict:
    """Admit the compiled /2 artifact through the real Host assurance path."""
    manifest_bytes, files = artifact_files(artifact_dir)
    manifest = json.loads(manifest_bytes)
    skill_name = manifest["skills"][0]["name"]
    official_schema = json.loads(manifest_schema.read_text(encoding="utf-8"))
    layout = load_compiler2_layout(
        manifest_bytes, files, official_manifest_schema=official_schema
    )
    # Installed package catalog: this head has no committed CA-SL 1.6.0 installed
    # package store, so it is synthesized from the artifact's own
    # dependencyClosure. Labelled: the dependency-identity check is then
    # self-consistent by construction and is NOT official admission evidence.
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
    with tempfile.TemporaryDirectory(prefix="create-live-package-") as tmp:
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
        "manifestSha256": _sha256(manifest_bytes),
        "outputDigests": {path: _sha256(data) for path, data in files.items()},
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


# ---------------------------------------------------------------------------
# Provider process: real stdio driver + recorded frames + argument adapter
# ---------------------------------------------------------------------------


class ProviderArgumentMaterializer:
    """Deployment adapter for compiled argument references.

    The Host Runner passes ``operation.arguments`` verbatim. The formal /2
    artifact declares argument values as ``inputs.<path>`` (materialized
    statically before assembly) and ``<node>.operation.output.<field>``
    (materialized here from the **real** prior Owner response outputs). A
    reference that cannot be resolved raises: it never silently becomes a
    literal string owned by the Provider/Owner.
    """

    _NODE_REF = re.compile(r"^(?P<node>[A-Za-z0-9_]+)\.operation\.output\.(?P<field>.+)$")

    def __init__(self, node_capabilities: dict[str, str],
                 callable_to_capability: dict[str, str] | None = None) -> None:
        self._node_capabilities = dict(node_capabilities)
        self._callable_to_capability = dict(callable_to_capability or {})
        self._outputs_by_capability: dict[str, dict[str, Any]] = {}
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
                    capability = self._node_capabilities.get(node)
                    outputs = self._outputs_by_capability.get(capability or "")
                    if outputs is None or match.group("field") not in outputs:
                        self.unresolved.append(
                            {"argument": name, "expression": value, "node": node}
                        )
                        raise KeyError(
                            f"cannot resolve compiled argument {name}={value!r}"
                        )
                    resolved[name] = outputs[match.group("field")]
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
                          host_invocation=None):
        prepared = self._materializer.materialize(dict(arguments))
        self.invocations[invocation_id] = {
            "callableId": callable_id,
            "arguments": dict(arguments),
            "materializedArguments": dict(prepared),
            "hostInvocation": dict(host_invocation) if host_invocation else None,
        }
        return super().invoke_tool_async(
            callable_id,
            prepared,
            invocation_id=invocation_id,
            timeout=timeout,
            host_invocation=host_invocation,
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


class LiveProviderResponseSource:
    """Recorded real Provider response -> the Owner-evidence port input shape."""

    def __init__(self, driver: RecordingProviderDriver) -> None:
        self._driver = driver

    def fetch_response(self, original_invocation_id: str) -> object:
        raw = self._driver.responses.get(original_invocation_id)
        if not isinstance(raw, dict):
            return None
        response = raw.get("response")
        if not isinstance(response, dict):
            return None
        observation = response.get("observation")
        if not isinstance(observation, dict):
            return None
        receipt = observation.get("receipt")
        if not isinstance(receipt, dict):
            return None
        return {"observation": {"receipt": receipt}, "commit": receipt.get("commit")}


# ---------------------------------------------------------------------------
# Predicate evaluation (labelled harness value-based; no CEL)
# ---------------------------------------------------------------------------


class ReceiptGatedPredicates:
    """HARNESS_VALUE_BASED predicate evaluator (no product CEL runtime).

    It proves only what the artifact's compiled argument references say:
    every referenced MUTATION output must be a real Owner ``WIRE_OK`` response
    carrying a ``COMMITTED`` receipt, and every referenced ``inputs.*`` value must
    be present. A response that is missing, not WIRE_OK, or not COMMITTED yields
    UNKNOWN/FAIL -- never PASS. It is NOT the artifact's CEL predicate.
    """

    label = "HARNESS_VALUE_BASED (receipt-gated; compiled CEL not executed)"

    def __init__(self, node_capabilities: dict[str, str]) -> None:
        self._node_capabilities = dict(node_capabilities)
        self.calls: list[dict[str, Any]] = []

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
                if receipt.get("state") != "COMMITTED":
                    return "UNKNOWN"
                if commit.get("commitState") != "COMMITTED":
                    return "UNKNOWN"
            self.calls.append(record)
        return "UNKNOWN" if unknown else "PASS"


# ---------------------------------------------------------------------------
# Run context / Owner context assembly
# ---------------------------------------------------------------------------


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
    """The Provider's typed-MAS idempotency key for one exact occurrence.

    Mirrors ``internal/openamsm/smf/mas/invoke.go prepareInvoke``:
    sha256(JSON([deploymentId, ownerInstanceId, originalInvocationId])) lowercase
    hex. It is derived, never invented; the Owner receipt is proved to carry the
    63-char prefix (``ogs_cpystrn`` size-1 copy) as ``transaction.correlationId``.
    """
    identity = json.dumps(
        [deployment_id, owner_instance_id, original_invocation_id],
        separators=(",", ":"),
    )
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


class ProviderCorrelationIdentity:
    """Per-mutation journal identity whose correlation is Owner-observable.

    The Host journal/coordinator requires the journaled transaction correlation
    to equal the Owner receipt's ``transaction.correlationId``. The Owner echoes
    the Provider idempotency key of *that* original invocation, so a multi
    mutation Run needs a per-mutation correlation (the compiled rendered Run has
    one correlation for all stages). This is the same general identity seam the
    release slice uses; it contains no Create/5GSM knowledge.
    """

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
    for capability, binding in sorted(package.bindings.items()):
        if capability in READ_ONLY_CAPABILITIES:
            continue
        if getattr(binding, "effect", None) != "MUTATION":
            continue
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


# ---------------------------------------------------------------------------
# Drive + evidence
# ---------------------------------------------------------------------------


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
                "action": _jsonable(step.action) if getattr(step, "action", None) else None,
                "cursor": {
                    "nodeId": step.cursor.node_id,
                    "stageIndex": step.cursor.stage_index,
                },
            }
        )
        if step.status in (RunnerStatus.GOAL_PASS, RunnerStatus.FAILED, RunnerStatus.REJECTED):
            return trace
        cursor = step.cursor
    raise RuntimeError("the Procedure did not terminate within the step budget")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--artifact", default=str(DEFAULT_ARTIFACT))
    parser.add_argument("--manifest-schema", default=str(DEFAULT_MANIFEST_SCHEMA))
    parser.add_argument("--sidecar", default=str(DEFAULT_SIDECAR))
    parser.add_argument("--provider-binary", default=os.environ.get("PROVIDER_BIN", ""))
    parser.add_argument("--start-node", default=START_NODE_FIRST_MUTATION)
    parser.add_argument("--supi", default=BUSINESS_CONTEXT["supi"])
    parser.add_argument("--psi", type=int, default=BUSINESS_CONTEXT["pduSessionId"])
    parser.add_argument("--dnn", default=BUSINESS_CONTEXT["dnn"])
    parser.add_argument("--sst", type=int, default=1)
    parser.add_argument("--sd", default="000001")
    parser.add_argument("--session-ref", default="host-create-live-20261208")
    parser.add_argument("--deployment-id", default="urn:connectionagent:deployment:ac-lab")
    parser.add_argument("--owner-instance-id", default="urn:openamsm:owner-instance:smf-local-wsl")
    parser.add_argument("--external-request-id", default="create-live-req-1")
    parser.add_argument("--run-id", default="run-create-live-1")
    parser.add_argument("--invocation-prefix", default="create-live-orig")
    parser.add_argument("--provider-timeout", type=float, default=30.0)
    args = parser.parse_args(argv)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    evidence: dict[str, Any] = {
        "kind": "sr-010-host-driven-create-real-lab",
        "realLab": True,
        "labFree": False,
        "startNode": args.start_node,
        "businessRequest": {
            "supi": args.supi,
            "pduSessionId": args.psi,
            "dnn": args.dnn,
            "sNssai": {"sst": args.sst, "sd": args.sd},
        },
    }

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
        session_ref=args.session_ref,
        deployment_id=args.deployment_id,
        owner_instance_id=args.owner_instance_id,
    )
    resolved_bindings = verify_procedure_bindings(
        procedure_document=procedure_document,
        package=package,
        owner_context=owner_context,
    )
    evidence["bindings"] = {
        "sidecar": str(args.sidecar),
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

    # Static inputs.* materialization (documented adapter). ``procedure.inputs``
    # maps each input name to a ``context.<path>`` source; the compiled argument
    # expressions then reference ``inputs.<name>``.
    run_context = {
        "request.supi": args.supi,
        "request.pduSessionId": args.psi,
        "request.dnn": args.dnn,
        "request.sNssai": {"sst": args.sst, "sd": args.sd},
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
    if args.start_node:
        resolved_document["start"] = args.start_node
    evidence["procedureAdapters"] = {
        "startNode": args.start_node,
        "startNodeReason": (
            "the Host runtime on this head has no path to supply the decode_n1 READ "
            "its Host-owned PRIVATE_MATERIAL (n1_sm); starting at the first MUTATION "
            "node is a documented harness slice, not a product behaviour"
        ),
        "staticInputSubstitutions": static_substitutions,
    }

    callable_to_capability = {
        view.callable_id: capability
        for capability, view in assurance.capability_bindings.items()
    }
    materializer = ProviderArgumentMaterializer(
        node_capabilities, callable_to_capability
    )
    specs, described = provider_bindings_from_sidecar(package)
    # READ observation (context.read) is dispatched through the boundary; add a
    # Provider binding only when the Procedure actually contains it (it does).
    for capability, callable_id in assurance.capability_bindings.items():
        if capability == "openamsm.smf.mas.context.read":
            specs.append(
                ProviderBindingSpec(
                    callable_id.callable_id,
                    READ_BACKENDS["openamsm.smf.mas.context.read"],
                    effect="READ",
                )
            )
    evidence["providerDeployment"] = {
        "executable": args.provider_binary,
        "bindings": described,
        "readBinding": "openamsm.smf.mas.context.read",
        "providerTimeoutSeconds": args.provider_timeout,
        "limits": "maxCallDurationMs=30000 (Provider hard ceiling)",
    }

    artifact_root = Path(tempfile.mkdtemp(prefix="create-live-provider-artifacts-"))
    provider_config = ProviderV2Config(
        provider_id=PROVIDER_ID,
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
        host_instance_id="host-create-live-20261208",
        provider_instance_id="provider-create-live-20261208",
        producer_invocation_id=None,
    )
    driver = RecordingProviderDriver(provider_config, materializer=materializer)

    # The *real* merged PluginManager owns the one registered Provider driver.
    manager = PluginManager(object())
    manager.register_driver(driver)
    boundary = ActionBoundary(
        manager,
        plugin_id=PROVIDER_ID,
        capability_bindings={
            capability: view.callable_id
            for capability, view in assurance.capability_bindings.items()
        },
    )
    journal = InMemoryInvocationJournal()
    predicates = ReceiptGatedPredicates(node_capabilities)
    evidence_transport = LiveProviderResponseSource(driver)
    owner_evidence = ProviderOwnerEvidenceSource(evidence_transport)

    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool, detail: Any = "") -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    phase: dict[str, Any] = {"status": "not_started"}
    try:
        # PluginManager.register_driver() owns the driver lifecycle (it starts
        # the real Provider process); no second start here.
        evidence["provider"] = {
            "availableCallables": sorted(driver.available_callables()),
            "bindingStatuses": {
                spec.callable_id: driver.binding_status(spec.callable_id)
                for spec in specs
            },
            "artifactChannelConfigured": driver.artifact_channel is not None,
        }
        check(
            "provider_bindings_ready",
            all(
                driver.binding_status(spec.callable_id) == "READY"
                for spec in specs
            ),
            {spec.callable_id: driver.binding_status(spec.callable_id) for spec in specs},
        )

        run = ResolverRun(
            run_id=args.run_id,
            protocol_identity="nsmf.event",
            correlation_id=args.external_request_id,
            catalog_generation=1,
            skill_id=assurance.skill_id,
            artifact_ref="artifact://establish-pdu-session-mas",
            node_position="create",
            wait_position=None,
            assurance_digest=admitted["assuranceDigest"],
        )
        composition = assemble_demo_path_from_run(
            boundary=boundary,
            run=run,
            assurance=assurance,
            procedure_document=resolved_document,
            owner_context=owner_context,
            predicates=predicates,
            journal=journal,
            invocation_ids=AgentHostInvocationIds(prefix=args.invocation_prefix),
            mutation_identity=ProviderCorrelationIdentity(
                owner_context,
                deployment_id=args.deployment_id,
                owner_instance_id=args.owner_instance_id,
                prefix=args.invocation_prefix,
            ),
            owner_evidence=owner_evidence,
            bindings=package,
        )
        bound_inputs = composition.runner.bind_inputs(run_context)
        started = time.monotonic()
        trace = drive(composition, bound_inputs)
        elapsed = time.monotonic() - started
        terminal = trace[-1]
        phase.update(
            {
                "status": "terminated",
                "trace": trace,
                "finalStatus": terminal["status"],
                "finalCode": terminal["code"],
                "terminalNode": terminal["cursor"]["nodeId"],
                "elapsedSeconds": round(elapsed, 3),
                "boundInputs": _jsonable(dict(bound_inputs)),
            }
        )
    except Exception as exc:  # noqa: BLE001 - record, never upgrade
        phase.update(
            {
                "status": "error",
                "errorType": type(exc).__name__,
                "message": str(exc)[:2000],
            }
        )
    finally:
        try:
            driver.close()
        except Exception as exc:  # noqa: BLE001
            phase["providerCloseError"] = repr(exc)

    # Journal + Provider frames.
    entries = dict(getattr(journal, "_entries", {}))
    journal_entries: dict[str, Any] = {}
    committed: list[dict[str, Any]] = []
    for invocation_id, entry in entries.items():
        record = {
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
        journal_entries[entry.original_invocation_id] = record
        provider_request = driver.invocations.get(invocation_id)
        provider_response = driver.responses.get(invocation_id)
        receipt = None
        commit = None
        observation_code = None
        if isinstance(provider_response, dict):
            observation = (provider_response.get("response") or {}).get("observation") or {}
            observation_code = observation.get("code")
            receipt = observation.get("receipt")
            if isinstance(receipt, dict):
                commit = receipt.get("commit")
        mutation = {
            **record,
            "providerRequest": provider_request,
            "providerResponse": provider_response,
            "observationCode": observation_code,
            "ownerReceipt": receipt,
            "ownerCommit": commit,
            "committed": (
                isinstance(receipt, dict)
                and receipt.get("phase") == "TERMINAL"
                and receipt.get("state") == "COMMITTED"
                and isinstance(commit, dict)
                and commit.get("commitState") == "COMMITTED"
                and observation_code == "WIRE_OK"
            ),
        }
        if mutation["committed"]:
            committed.append(mutation)

    phase["journalEntries"] = journal_entries
    phase["providerInvocations"] = dict(driver.invocations)
    phase["providerResponses"] = dict(driver.responses)
    # Diagnostic: feed the recorded real Provider response through the exact
    # Owner-evidence port the gateway used, so a gateway UNKNOWN can be told
    # apart from a missing/invalid Owner receipt.
    probe_ids = list(driver.responses) or list(journal_entries)
    if probe_ids:
        try:
            projected = owner_evidence.fetch(probe_ids[0])
            phase["ownerEvidenceProbe"] = {
                "originalInvocationId": probe_ids[0],
                "projected": _jsonable(projected),
            }
            try:
                resolved = composition.gateway.resolve_owner_outcome(
                    probe_ids[0], projected
                )
                phase["ownerEvidenceProbe"]["resolve"] = _jsonable(resolved)
            except Exception as exc:  # noqa: BLE001 - diagnostic only
                phase["ownerEvidenceProbe"]["resolveError"] = (
                    f"{type(exc).__name__}: {exc}"[:1000]
                )
        except Exception as exc:  # noqa: BLE001 - diagnostic only
            phase["ownerEvidenceProbe"] = {
                "originalInvocationId": probe_ids[0],
                "error": f"{type(exc).__name__}: {exc}"[:1000],
            }
    phase["committedMutations"] = [
        {
            "originalInvocationId": item["originalInvocationId"],
            "nodeId": item["nodeId"],
            "capabilityId": item["capabilityId"],
            "callableId": item["callableId"],
            "receiptId": (item["ownerReceipt"] or {}).get("receiptId"),
            "receiptState": (item["ownerReceipt"] or {}).get("state"),
            "receiptPhase": (item["ownerReceipt"] or {}).get("phase"),
            "commitState": (item["ownerCommit"] or {}).get("commitState"),
            "ownerBuildIdentity": ((item["ownerReceipt"] or {}).get("owner") or {}).get("buildIdentity"),
            "transactionCorrelation": ((item["ownerReceipt"] or {}).get("transaction") or {}).get("correlationId"),
            "journalCorrelation": item["transaction"].get("correlationId"),
            "operation": (item["ownerReceipt"] or {}).get("operation"),
            "observationCode": item["observationCode"],
        }
        for item in committed
    ]
    unresolved = [
        {
            "originalInvocationId": invocation_id,
            "nodeId": record["nodeId"],
            "capabilityId": record["capabilityId"],
            "callableId": record["callableId"],
            "providerResponse": driver.responses.get(invocation_id),
            "providerRequest": driver.invocations.get(invocation_id),
            "observationCode": (
                (((driver.responses.get(invocation_id) or {}).get("response") or {})
                 .get("observation") or {}).get("code")
            ),
        }
        for invocation_id, record in journal_entries.items()
        if invocation_id not in {item["originalInvocationId"] for item in committed}
    ]
    phase["unresolvedMutations"] = unresolved
    phase["committedCount"] = len(committed)
    phase["journalCount"] = len(journal_entries)
    evidence["phases"] = {"create": phase}
    evidence["predicateEvaluator"] = {
        "label": ReceiptGatedPredicates.label,
        "calls": predicates.calls,
    }
    evidence["testDoubles"] = {
        "whenEvaluator": WhenTestDouble.label,
        "selectionModel": SelectionTestDouble.label,
        "predicates": ReceiptGatedPredicates.label,
        "argumentMaterialization": (
            "harness adapter: inputs.* static + <node>.operation.output.* from real "
            "prior Owner responses"
        ),
        "startNodeSlice": args.start_node,
    }
    evidence["argumentMaterialization"] = {
        "unresolved": materializer.unresolved,
        "dynamicSubstitutions": materializer.substitutions,
    }

    # -- checks -----------------------------------------------------------
    check("admission_skill_id", assurance.skill_id == SKILL_ID, assurance.skill_id)
    check(
        "admission_business_capabilities",
        len(assurance.business_capability_ids) == 15,
        sorted(assurance.business_capability_ids),
    )
    check(
        "sidecar_resolved_13_mutations",
        len(resolved_bindings) == 13,
        sorted(resolved_bindings),
    )
    check(
        "provider_bindings_ready",
        all(v == "READY" for v in (evidence.get("provider") or {}).get("bindingStatuses", {}).values())
        if (evidence.get("provider") or {}).get("bindingStatuses")
        else False,
        (evidence.get("provider") or {}).get("bindingStatuses"),
    )
    check("procedure_terminated", phase.get("status") == "terminated", phase.get("status"))
    check("committed_mutations_gt_0", len(committed) > 0, len(committed))
    journal_count = len(journal_entries)
    check(
        "journal_attempts_accounted",
        journal_count == len(committed) + len(phase.get("unresolvedMutations") or []),
        {
            "journal": journal_count,
            "committed": len(committed),
            "unresolved": len(phase.get("unresolvedMutations") or []),
        },
    )
    check(
        "committed_mutations_count_10",
        len(committed) == 10,
        [item["nodeId"] for item in committed],
    )
    check(
        "stopped_at_signal_access_with_owner_error",
        phase.get("terminalNode") == "signal_access"
        and phase.get("finalCode") == "RUNNER_MUTATION_UNKNOWN"
        and [item["nodeId"] for item in (phase.get("unresolvedMutations") or [])]
        == ["signal_access"],
        {
            "terminalNode": phase.get("terminalNode"),
            "finalCode": phase.get("finalCode"),
            "unresolved": [item["nodeId"] for item in (phase.get("unresolvedMutations") or [])],
        },
    )
    check(
        "all_receipts_terminal_committed",
        all(
            item["ownerReceipt"].get("phase") == "TERMINAL"
            and item["ownerReceipt"].get("state") == "COMMITTED"
            and (item["ownerCommit"] or {}).get("commitState") == "COMMITTED"
            for item in committed
        ),
        [item["originalInvocationId"] for item in committed],
    )
    check(
        "all_receipts_owner_build_identity",
        all(
            ((item["ownerReceipt"] or {}).get("owner") or {}).get("buildIdentity")
            == EXPECTED_OWNER_BUILD_IDENTITY
            for item in committed
        ),
        sorted(
            {
                ((item["ownerReceipt"] or {}).get("owner") or {}).get("buildIdentity")
                for item in committed
            }
        ),
    )
    check(
        "transaction_correlation_matches_journal",
        all(
            ((item["ownerReceipt"] or {}).get("transaction") or {}).get("correlationId")
            == item["transaction"].get("correlationId")
            for item in committed
        ),
        [
            {
                "journal": item["transaction"].get("correlationId"),
                "receipt": ((item["ownerReceipt"] or {}).get("transaction") or {}).get("correlationId"),
            }
            for item in committed
        ],
    )

    failed = [item for item in checks if not item["ok"]]
    evidence["checks"] = checks
    evidence["failedChecks"] = [item["check"] for item in failed]
    evidence["verdict"] = (
        "STOPPED_AS_EXPECTED"
        if not failed
        else "FAIL"
    )
    (out / "host-create-run.json").write_text(
        json.dumps(_jsonable(evidence), indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "verdict": evidence["verdict"],
                "failedChecks": evidence["failedChecks"],
                "finalStatus": phase.get("finalStatus"),
                "finalCode": phase.get("finalCode"),
                "terminalNode": phase.get("terminalNode"),
                "committedMutations": phase.get("committedCount"),
                "journalEntries": journal_count,
            },
            indent=2,
        )
    )
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
