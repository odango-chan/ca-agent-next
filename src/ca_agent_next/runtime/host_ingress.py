"""SR-010 / issue #94: the product Event-ingress → Resolver → Runner composition.

This module is the **product composition root** that was missing between the
merged Event Plugin and the merged Runtime. It adds no second execution
mechanism and no second schema authority: every component it drives already
exists and is independently tested.

The single product path assembled here is::

    PluginManager ingress.event
      -> AgentHost.handle_event(Event)          (this module)
      -> EventEnvelope + SkillResolver.resolve_new_event
      -> Resolver-bound Run (pinned Catalog generation / Assurance)
      -> assemble_demo_path_from_run (existing ActionBoundary + MutationGateway
         + InvocationJournal + Owner evidence port)
      -> ProcedureRunner to a terminal
      -> HostResult + a Host-owned response obligation (delivery phase)

Boundaries this module deliberately keeps:

* **The schema authority is not duplicated.** The Manager has already validated
  the Event body against the *Plugin manifest* ``requestSchema``. The Resolver's
  ``RequestSchemaQualifier`` validates it again against the *Skill-owned*
  Assurance ``requestSchema`` (see :class:`AssuranceRequestSchemaQualifier`).
  ``AgentHost`` never invents a third payload schema and never interprets the
  payload's business fields.
* **The Resolver stays the only Run owner.** New-Event dedupe, identity
  conflict and continuation lookup are the Resolver's, not re-implemented here.
  A declared continuation event type is resumed only through
  ``SkillResolver.resolve_continuation``: the original Run is looked up by
  ``(protocol_identity, correlation_id)``, its Skill/generation/position facts
  are read from the Host's waiting-Run snapshot (never from the Plugin), and a
  rejection surfaces the Resolver's exact ``CONTINUATION_*`` code. No second Run
  and no re-selection is ever produced.
* **Artifact bytes stay in Host-owned staging.** Inbound descriptors are
  verified and imported by the Plugin Manager into the one Host
  ``ArtifactStore``; this root sees only opaque ``artifactRef`` values and
  validates them against the manifest's declared input slots. Outbound response
  bytes are staged by the Manager into the Plugin's Host-owned outbound
  directory and only relative descriptors travel in ``delivery.dispatch``.
* **The delivery phase is explicit.** ``handle_event`` runs on the Plugin
  Manager's stdout reader thread; waiting for ``delivery.result`` inside it
  would self-lock (the same reason ``examples/echo`` defers its response). The
  obligation is recorded and drained *after* ingress returns, through
  :meth:`AgentHost.deliver_pending`.
* **No scripted Owner evidence in the product path.** A :class:`RunPlan` whose
  ``owner_evidence`` is the Demo-only ``DemoOwnerEvidenceSource`` is refused.
  The real port (``ProviderOwnerEvidenceSource`` over a typed Provider response)
  is injected by the deployment.

What is still required to drive a *real* Create through ``ca-openamsm-plugin``
is listed in the PR body; this module intentionally fails closed at each of
those remaining gaps (unusable plan, unknown terminal, missing response
contract, deployment-owned continuation identity header).
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import uuid
from collections import OrderedDict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Any, Protocol

from ..artifacts import (
    ArtifactDirection,
    ArtifactLimits,
    ArtifactStore,
)
from ..contracts import (
    Event,
    HostError,
    HostResult,
    JSONValue,
    ModelProposal,
    Run,
    is_json_value,
)
from ..plugins.manifest import (
    ContextProjection,
    EventArtifactSlot,
    EventBinding,
    PluginManifest,
    ResponseBinding,
    parse_context_projection,
    validate_instance,
)
from ..skills import (
    CatalogError,
    ContinuationOutcome,
    ContinuationRequest,
    EventEnvelope,
    RequestSchemaQualifier,
    ResolutionOutcome,
    ResolutionStatus,
    ResolverError,
    ResolverRun,
    RunFactSource,
    RunFacts,
    RunIdSource,
    SchemaQualification,
    SchemaQualificationKind,
    SkillCatalog,
    SkillImportCandidate,
    SkillResolver,
    SkillSelectionModel,
    ValidatedAssurance,
    WhenEvaluator,
    assurance_digest,
)
from .action import ActionBoundary
from .demo_composition import (
    DemoComposition,
    DemoCompositionError,
    DemoOwnerContext,
    DemoOwnerEvidenceSource,
    assemble_demo_path_from_run,
)
from .invocation_journal import (
    InMemoryInvocationJournal,
    InvocationJournal,
    InvocationJournalError,
)
from .mutation_gateway import OriginalInvocationIds
from .observation_materials import (
    HostObservationMaterials,
    ObservationMaterialBinding,
    validate_observation_material_bindings,
)
from .procedure import (
    ParkedMutation,
    ProcedureRunner,
    ProcedureRunnerCode,
    ProcedureRunnerError,
    RunnerCursor,
    RunnerOutcome,
    RunnerStatus,
    parse_procedure,
)
from .provider_bindings import RuntimeBindingsPackage

__all__ = [
    "AGENT_HOST_CODES",
    "AgentHost",
    "AgentHostCode",
    "AgentHostError",
    "AgentHostInvocationIds",
    "AgentHostResultKind",
    "AgentHostRunStatus",
    "AssuranceRequestSchemaQualifier",
    "ContextProjectionError",
    "HostExecution",
    "PendingDelivery",
    "PendingDeliveryResult",
    "PluginDeliveryTransport",
    "PluginEventContract",
    "PluginManagerDeliveryTransport",
    "ResponseArtifact",
    "RunExecution",
    "RunPlan",
    "RunPolicy",
    "RunResponse",
    "SkillProcedureSource",
    "apply_context_projection",
]

# ---------------------------------------------------------------------------
# Stable diagnostics
# ---------------------------------------------------------------------------


class AgentHostCode:
    """Stable, closed diagnostic vocabulary of the product composition root.

    ``AgentHostError`` always raises a protocol-level :class:`HostError` whose
    ``code`` stays inside the frozen ``HostError`` set (so the Plugin Manager's
    ``ingress.ack`` keeps working unchanged); this class carries the richer Host
    diagnostic for evidence, tests and logs.
    """

    # Contract / Event shape
    EVENT_INVALID = "AGENT_HOST_EVENT_INVALID"
    EVENT_PLUGIN_MISMATCH = "AGENT_HOST_EVENT_PLUGIN_MISMATCH"
    EVENT_TYPE_UNDECLARED = "AGENT_HOST_EVENT_TYPE_UNDECLARED"
    CONTEXT_PROJECTION_INVALID = "AGENT_HOST_CONTEXT_PROJECTION_INVALID"
    # Continuation (the Resolver stays the only Run owner)
    CONTINUATION_REJECTED = "AGENT_HOST_CONTINUATION_REJECTED"
    CONTINUATION_RECEIPT_EXPIRED = "AGENT_HOST_CONTINUATION_RECEIPT_EXPIRED"
    WAITING_RUNS_EXHAUSTED = "AGENT_HOST_WAITING_RUNS_EXHAUSTED"
    #: A parked MUTATION Run's continuation woke it but the re-read Owner outcome
    #: is still not terminal: fail closed, never advance on an unknown commit.
    MUTATION_WAIT_CONTINUATION_UNRESOLVED = (
        "AGENT_HOST_MUTATION_WAIT_CONTINUATION_UNRESOLVED"
    )
    #: No Owner evidence exists yet for the parked invocation at resume time.
    MUTATION_WAIT_EVIDENCE_MISSING = "AGENT_HOST_MUTATION_WAIT_EVIDENCE_MISSING"
    #: The Owner evidence fetched at resume time is unusable/mismatched.
    MUTATION_WAIT_EVIDENCE_INVALID = "AGENT_HOST_MUTATION_WAIT_EVIDENCE_INVALID"
    #: The bounded wait expired before any continuation arrived. Distinct from a
    #: hard Owner failure: the Run's fate is unknown and nothing was re-dispatched.
    MUTATION_PARKED_TIMEOUT = "AGENT_HOST_MUTATION_PARKED_TIMEOUT"
    #: Host observation material is declared but the Host cannot resolve it.
    OBSERVATION_MATERIAL_UNAVAILABLE = (
        "AGENT_HOST_OBSERVATION_MATERIAL_UNAVAILABLE"
    )
    # Artifact staging
    INPUT_ARTIFACT_MISSING = "AGENT_HOST_INPUT_ARTIFACT_MISSING"
    INPUT_ARTIFACT_UNSUPPORTED = "AGENT_HOST_INPUT_ARTIFACT_UNSUPPORTED"
    INPUT_ARTIFACT_INVALID = "AGENT_HOST_INPUT_ARTIFACT_INVALID"
    RESPONSE_ARTIFACT_MISSING = "AGENT_HOST_RESPONSE_ARTIFACT_MISSING"
    RESPONSE_ARTIFACT_UNDECLARED = "AGENT_HOST_RESPONSE_ARTIFACT_UNDECLARED"
    RESPONSE_ARTIFACT_NOT_TRANSPORTABLE = (
        "AGENT_HOST_RESPONSE_ARTIFACT_NOT_TRANSPORTABLE"
    )
    RESPONSE_ARTIFACT_CONTENT_ID_INVALID = (
        "AGENT_HOST_RESPONSE_ARTIFACT_CONTENT_ID_INVALID"
    )
    RESPONSE_ARTIFACT_CONTENT_ID_DUPLICATE = (
        "AGENT_HOST_RESPONSE_ARTIFACT_CONTENT_ID_DUPLICATE"
    )
    # Resolver
    RESOLVER_REJECTED = "AGENT_HOST_RESOLVER_REJECTED"
    RESOLVER_FAILED = "AGENT_HOST_RESOLVER_FAILED"
    CATALOG_GENERATION_CHANGED = "AGENT_HOST_CATALOG_GENERATION_CHANGED"
    ASSURANCE_UNAVAILABLE = "AGENT_HOST_ASSURANCE_UNAVAILABLE"
    ASSURANCE_MISMATCH = "AGENT_HOST_ASSURANCE_MISMATCH"
    # Run assembly / execution
    PROCEDURE_UNAVAILABLE = "AGENT_HOST_PROCEDURE_UNAVAILABLE"
    RUN_PLAN_INVALID = "AGENT_HOST_RUN_PLAN_INVALID"
    OWNER_EVIDENCE_SCRIPTED = "AGENT_HOST_OWNER_EVIDENCE_SCRIPTED"
    RUN_ASSEMBLY_REJECTED = "AGENT_HOST_RUN_ASSEMBLY_REJECTED"
    RUN_INPUT_UNBOUND = "AGENT_HOST_RUN_INPUT_UNBOUND"
    RUN_ALREADY_STARTED = "AGENT_HOST_RUN_ALREADY_STARTED"
    RUN_EXECUTION_FAILED = "AGENT_HOST_RUN_EXECUTION_FAILED"
    RUN_NOT_TERMINAL = "AGENT_HOST_RUN_NOT_TERMINAL"
    RUN_OUTCOME_UNKNOWN = "AGENT_HOST_RUN_OUTCOME_UNKNOWN"
    RUN_TERMINAL_INVALID = "AGENT_HOST_RUN_TERMINAL_INVALID"
    # Delivery / response obligation
    RESPONSE_CHANNEL_MISSING = "AGENT_HOST_RESPONSE_CHANNEL_MISSING"
    RESPONSE_UNAVAILABLE = "AGENT_HOST_RESPONSE_UNAVAILABLE"
    RESPONSE_INVALID = "AGENT_HOST_RESPONSE_INVALID"
    RESPONSE_BODY_INVALID = "AGENT_HOST_RESPONSE_BODY_INVALID"
    RESPONSE_DISPATCH_FAILED = "AGENT_HOST_RESPONSE_DISPATCH_FAILED"
    INTERNAL_ERROR = "AGENT_HOST_INTERNAL_ERROR"


AGENT_HOST_CODES = frozenset(
    value
    for name, value in vars(AgentHostCode).items()
    if name.isupper() and isinstance(value, str)
)


class AgentHostError(HostError):
    """Fail-closed product-Host rejection.

    The public exception type stays :class:`HostError` because that is the only
    error type the merged Plugin Manager understands (it becomes a rejected
    ``ingress.ack``). ``diagnostic_code`` is the finer, stable Host-side reason
    and ``resolver_code`` carries the Resolver outcome code when applicable.
    """

    def __init__(
        self,
        diagnostic_code: str,
        message: str,
        *,
        host_code: str = "EVENT_INVALID",
        details: Mapping[str, Any] | None = None,
        resolver_code: str | None = None,
    ) -> None:
        if diagnostic_code not in AGENT_HOST_CODES:
            raise ValueError(f"unknown AgentHost diagnostic code: {diagnostic_code!r}")
        safe_message = (
            "event is invalid" if host_code == "EVENT_INVALID" else "host internal error"
        )
        super().__init__(host_code, safe_message)
        self.diagnostic_code = diagnostic_code
        self.details = MappingProxyType(dict(details or {}))
        self.resolver_code = resolver_code
        # HostError already set the public message; attach the safe diagnostic.
        self.args = (f"{diagnostic_code}: {message}",)

    @property
    def reason(self) -> str:
        return self.args[0]


def _fail(
    code: str,
    message: str,
    *,
    host_code: str = "EVENT_INVALID",
    details: Mapping[str, Any] | None = None,
    resolver_code: str | None = None,
) -> None:
    raise AgentHostError(
        code,
        message,
        host_code=host_code,
        details=details,
        resolver_code=resolver_code,
    )


def _internal(
    code: str, message: str, *, details: Mapping[str, Any] | None = None
) -> None:
    _fail(code, message, host_code="HOST_INTERNAL_ERROR", details=details)


# ---------------------------------------------------------------------------
# Declarative Plugin-Event payload → Skill context projection
# ---------------------------------------------------------------------------
#
# The mapping itself never lives here: it is declared per Event type in the
# Plugin manifest (``contextProjection``) or, when the frozen Plugin package
# cannot carry that field, in the Host deployment configuration keyed by
# ``(plugin id, event type)``. This module only owns the generic mechanics:
# resolve RFC 6901 JSON Pointers into the Event payload, merge literal constants
# and fail closed when a declared source is missing. No Create/Modify/Release or
# 5GSM knowledge is encoded in this file.

#: Host-owned metadata key that keeps the pre-projection payload in the
#: Resolver's content digest, so a projection can never make two different raw
#: Event payloads look like the same Event for identity-conflict purposes.
_PROJECTION_SOURCE_DIGEST_KEY = "hostContextProjectionSourceDigest"

#: RFC 2045 ``token`` subset accepted for a ``Content-ID`` value (the Host never
#: writes the enclosing ``<...>``; the Plugin does). The token is header-safe by
#: construction: no CR, LF, whitespace, ``<``, ``>`` or other tspecials.
_CONTENT_ID_TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+~-]*$")
_MAX_CONTENT_ID_LENGTH = 128


class ContextProjectionError(Exception):
    """A declared projection source did not resolve in the Event payload."""

    def __init__(self, *, event_type: str, target: str, source: str) -> None:
        self.event_type = event_type
        self.target = target
        self.source = source
        super().__init__(
            f"projection source {source!r} for {target!r} is missing "
            f"from the {event_type!r} Event payload"
        )

    def as_details(self) -> dict[str, str]:
        return {
            "eventType": self.event_type,
            "target": self.target,
            "source": self.source,
        }


def _pointer_tokens(source: str) -> list[str]:
    tokens: list[str] = []
    for raw in source[1:].split("/"):
        tokens.append(raw.replace("~1", "/").replace("~0", "~"))
    return tokens


def _resolve_context_pointer(payload: object, source: str) -> tuple[bool, Any]:
    current: object = payload
    for token in _pointer_tokens(source):
        if isinstance(current, Mapping):
            if token not in current:
                return False, None
            current = current[token]
        elif isinstance(current, list):
            if not token.isdigit():
                return False, None
            index = int(token)
            if index >= len(current):
                return False, None
            current = current[index]
        else:
            return False, None
    return True, current


def apply_context_projection(
    projection: ContextProjection,
    payload: Mapping[str, Any],
    *,
    event_type: str = "<event>",
) -> dict[str, Any]:
    """Build the Skill context declared by one validated projection.

    Every declared source must resolve; a missing one raises
    :class:`ContextProjectionError` so the Host can fail closed with a stable
    diagnostic instead of passing a partial context to Schema qualification.
    """
    if type(projection) is not ContextProjection:
        raise ValueError("projection must be a validated ContextProjection")
    if not isinstance(payload, Mapping):
        raise ValueError("event payload must be a mapping")
    context: dict[str, Any] = {}
    for target, source in projection.fields.items():
        found, value = _resolve_context_pointer(payload, source)
        if not found:
            raise ContextProjectionError(
                event_type=event_type, target=target, source=source
            )
        context[target] = value
    for target, constant in projection.constants.items():
        context[target] = constant
    return context


def _projection_source_digest(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


# ---------------------------------------------------------------------------
# Plugin contract taken from the already-validated manifest
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PluginEventContract:
    """The Event/Delivery contract of exactly one validated Plugin package.

    Built only from a :class:`~ca_agent_next.plugins.manifest.PluginManifest`
    that the Manager already loaded and validated (``load_manifest``). It adds no
    field and no authority: the request/response JSON Schemas, the declared
    Event types and the declared artifact slots are the Plugin package's.
    """

    plugin_id: str
    events: Mapping[str, EventBinding]
    responses: Mapping[str, ResponseBinding]

    @classmethod
    def from_manifest(cls, manifest: object) -> "PluginEventContract":
        if type(manifest) is not PluginManifest:
            raise ValueError(
                "PluginEventContract requires an already-validated PluginManifest"
            )
        return cls(
            plugin_id=manifest.plugin_id,
            events=MappingProxyType(dict(manifest.event_bindings)),
            responses=MappingProxyType(dict(manifest.response_bindings)),
        )

    def input_slots(self, event_type: str) -> tuple[EventArtifactSlot, ...]:
        binding = self.events.get(event_type)
        return () if binding is None else binding.input_artifacts

    def output_slots(self, event_type: str) -> tuple[EventArtifactSlot, ...]:
        binding = self.responses.get(event_type)
        return () if binding is None else binding.output_artifacts


def _resolve_context_projections(
    contract: PluginEventContract,
    document: Mapping[str, Mapping[str, Any]] | None,
) -> Mapping[str, ContextProjection]:
    """Validate the Host deployment's declarative projection attachment.

    The deployment document is keyed by ``plugin id`` → ``event type`` →
    ``contextProjection``. A Host is composed for exactly one plugin contract, so
    only its own plugin entry is consumed; entries for other Plugins are ignored
    (the same deployment document may be shared). The declared projection must
    not duplicate one already carried by the Plugin manifest, must name a
    manifest-declared Event type and must be a closed, well-formed declaration.
    """
    if document is None:
        return MappingProxyType({})
    if not isinstance(document, Mapping):
        raise ValueError("context projections must be a mapping by plugin id")
    for plugin_key in document:
        if not isinstance(plugin_key, str) or not plugin_key.strip():
            raise ValueError("context projection plugin ids must be non-empty strings")
    per_event = document.get(contract.plugin_id)
    if per_event is None:
        return MappingProxyType({})
    if not isinstance(per_event, Mapping):
        raise ValueError(
            f"context projections for {contract.plugin_id!r} must be a mapping "
            "by event type"
        )
    resolved: dict[str, ContextProjection] = {}
    for event_type, raw_projection in per_event.items():
        if not isinstance(event_type, str) or not event_type.strip():
            raise ValueError("context projection event types must be non-empty strings")
        binding = contract.events.get(event_type)
        if binding is None:
            raise ValueError(
                f"context projection names event type {event_type!r}, which the "
                "Plugin manifest does not declare"
            )
        if binding.context_projection is not None:
            raise ValueError(
                f"event type {event_type!r} declares a contextProjection both in "
                "the Plugin manifest and in the Host deployment configuration"
            )
        try:
            resolved[event_type] = parse_context_projection(
                raw_projection,
                where=f"contextProjections.{contract.plugin_id}.{event_type}",
            )
        except ValueError as exc:
            raise ValueError(str(exc)) from None
    return MappingProxyType(resolved)


# ---------------------------------------------------------------------------
# Deployment ports (the composition root owns no business policy)
# ---------------------------------------------------------------------------


class SkillProcedureSource(Protocol):
    """Returns the compiled/deterministic Procedure document of one Skill.

    The deployment adapter resolves it from the *pinned* compiled artifact whose
    digest the validated Assurance already carries. This module never reads a
    file or invents one.
    """

    def procedure_document(self, skill_id: str) -> object:
        ...


@dataclass(frozen=True)
class ResponseArtifact:
    """One Host-produced outbound N1/N2 artifact for a response obligation.

    The bytes stay Host-owned and never enter the Plugin NDJSON frames: the
    Manager stages them into the Plugin's Host-owned ``outboundDirectory`` and
    sends only relative descriptors in ``delivery.dispatch`` (F05 §9). No
    ``artifactRef`` is handed to a Delivery Plugin.

    ``content_id`` is the optional SBI ``Content-ID`` token (RFC 2045, without
    the enclosing angle brackets) that a multipart/related response part is
    referenced by. It is Host-supplied deployment data, not derived from the
    plugin descriptor: the Manager forwards it verbatim and the Plugin emits the
    ``Content-ID`` header. When present it must be a non-empty token, unique per
    response obligation and free of CR/LF.
    """

    slot: str
    media_type: str
    data: bytes
    content_id: str | None = None


@dataclass(frozen=True)
class RunResponse:
    """The Host-owned SBI response body/status the Plugin must deliver."""

    status_code: int
    body: JSONValue
    headers: Mapping[str, str] = field(default_factory=dict)
    artifacts: tuple[ResponseArtifact, ...] = ()


@dataclass(frozen=True)
class RunPlan:
    """Deployment-supplied facts needed to execute one resolved Run.

    ``AgentHost`` derives the Assurance, the pinned generation and the compiled
    Procedure itself; everything business/deployment-specific comes from the
    injected :class:`RunPolicy`. This keeps the composition root free of
    Create/Modify/Release knowledge.
    """

    owner_context: DemoOwnerContext
    predicates: object
    owner_evidence: object
    bindings: RuntimeBindingsPackage | None = None
    run_context: Mapping[str, Any] = field(default_factory=dict)
    max_actions: int | None = None


@dataclass(frozen=True)
class RunExecution:
    """Read-only view of one executed Run, handed to the response policy."""

    run: ResolverRun
    assurance: ValidatedAssurance
    procedure_document: object
    terminal: RunnerOutcome
    cursor: RunnerCursor
    status: str
    code: str


class RunPolicy(Protocol):
    """Deployment policy port: run facts and the SBI response projection.

    ``plan`` is called once per newly bound Run, before any dispatch. It must
    supply the Owner context/evidence port/bindings and the Run Context used to
    bind ``procedure.inputs``. ``response_for`` is called only for a genuine
    success terminal, so a failure can never be reported as a delivered SBI
    success.
    """

    def plan(
        self,
        *,
        event: Event,
        envelope: EventEnvelope,
        resolution: ResolutionOutcome,
        assurance: ValidatedAssurance,
        procedure_document: object,
    ) -> RunPlan:
        ...

    def response_for(self, *, execution: RunExecution) -> RunResponse | None:
        ...


# ---------------------------------------------------------------------------
# Resolver providers that reuse the Skill-owned, already-validated inputs
# ---------------------------------------------------------------------------


class AssuranceRequestSchemaQualifier:
    """Request-Schema qualifier bound to the activated Assurance generation.

    There is exactly one schema authority per layer and this is the Skill-owned
    one: the payload is validated against the ``ValidatedAssurance``
    ``requestSchema`` projection (a G.4 JSON Schema closure). Nothing here
    re-declares a schema, merges one, or reads the payload's business fields.

    OAS3 roots are recognised but not re-validated here: an OAS3 projection only
    pins the external operation location (the resource bytes are the Plugin's
    own OAS3 consumer contract), so there is no self-contained JSON Schema to
    apply. It reports ``NOT_DECLARED`` instead of silently "passing" anything.
    """

    __slots__ = ("_catalog", "_generation")

    def __init__(
        self,
        catalog: SkillCatalog,
        *,
        generation: object,
    ) -> None:
        if type(catalog) is not SkillCatalog:
            raise ValueError("schema qualifier requires a SkillCatalog")
        self._catalog = catalog
        self._generation = generation

    def qualify(
        self, candidate: SkillImportCandidate, event: EventEnvelope
    ) -> SchemaQualification:
        try:
            assurance = self._catalog.assurance(
                candidate.skill_id, generation=self._generation
            )
        except CatalogError:
            return SchemaQualification(SchemaQualificationKind.NOT_DECLARED)
        except Exception:  # noqa: BLE001 - a provider must fail closed, not crash
            return SchemaQualification(
                SchemaQualificationKind.REJECTED,
                "Skill request schema is not readable",
            )
        projection = getattr(assurance, "request_schema", None)
        if projection is None:
            return SchemaQualification(SchemaQualificationKind.NOT_DECLARED)
        if projection.root_dialect != "g4":
            # The OAS3 closure is pinned by location only; its payload schema is
            # the Plugin package's own requestSchema (already validated by the
            # Manager). Re-declaring it here would be a second authority.
            return SchemaQualification(SchemaQualificationKind.NOT_DECLARED)
        try:
            errors = validate_instance(projection.root, event.payload)
        except Exception:  # noqa: BLE001 - unusable schema fails closed
            return SchemaQualification(
                SchemaQualificationKind.REJECTED,
                "Skill request schema cannot validate the Event payload",
            )
        if errors:
            return SchemaQualification(
                SchemaQualificationKind.REJECTED,
                "Event payload does not match the Skill request schema at "
                + errors[0],
            )
        return SchemaQualification(
            SchemaQualificationKind.PASSED, typed_input=event.payload
        )


#: Generic Host-side wait marker for a Run opened by an Event type that declares
#: a continuation. It is an opaque Runtime position (CA-SL 1.6.0 has no Skill
#: author-level Wait); the Resolver only compares it against its own Run snapshot
#: and never re-selects from it.
_CONTINUATION_WAIT_POSITION = "host:continuation"

#: A declared ``X.continuation`` Event type links (generically, without any
#: business knowledge) to the manifest-declared ``X`` Event type whose Runs wait
#: for it.
_CONTINUATION_SUFFIX = ".continuation"


def _validate_mutation_continuation_event_types(
    contract: PluginEventContract,
    declared_continuations: Iterable[str],
    declared: Mapping[str, str] | None,
) -> dict[str, str]:
    """Validate the deployment link used by the MUTATION wait model.

    Keys are base Event types whose Run may park at a MUTATION; values are the
    **declared continuation Event types** that resume that same Run. Both must be
    manifest-declared, the value must be a declared continuation type, and the
    link itself is data only (no Capability / business keyword is consulted).
    """
    if declared is None:
        return {}
    if not isinstance(declared, Mapping):
        raise ValueError(
            "mutation continuation event types must be a mapping"
        )
    declared_continuation_set = frozenset(declared_continuations)
    normalized: dict[str, str] = {}
    for base_event_type, continuation_event_type in declared.items():
        for name, value in (
            ("base event type", base_event_type),
            ("continuation event type", continuation_event_type),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"mutation continuation {name} must be a non-empty string"
                )
        if base_event_type not in contract.events:
            raise ValueError(
                "mutation continuation base event type is not declared by the "
                "manifest"
            )
        if continuation_event_type not in contract.events:
            raise ValueError(
                "mutation continuation event type is not declared by the manifest"
            )
        if continuation_event_type not in declared_continuation_set:
            raise ValueError(
                "mutation continuation event type is not declared as a "
                "continuation Event type"
            )
        normalized[base_event_type] = continuation_event_type
    return normalized


class _AssuranceRunFacts(RunFactSource):
    """Run initial position facts derived from the pinned procedure/assurance.

    When the ingress Event type declares a continuation, the Run opens at the
    Procedure start with a Host-owned wait position so the Resolver can later
    resume *this* Run. Resume does not call this provider: continuation lookup
    reuses the original Run snapshot (no re-selection, no new Run).
    """

    __slots__ = ("_procedures", "_continuable_event_types")

    def __init__(
        self,
        procedures: SkillProcedureSource,
        continuable_event_types: Iterable[str] = (),
    ) -> None:
        self._procedures = procedures
        self._continuable_event_types = frozenset(continuable_event_types)

    def bind(
        self,
        event: EventEnvelope,
        candidate: SkillImportCandidate,
        catalog_generation: int,
    ) -> RunFacts:
        del catalog_generation
        try:
            document = self._procedures.procedure_document(candidate.skill_id)
            procedure = parse_procedure(document)
        except Exception as exc:  # noqa: BLE001 - provider port must fail closed
            _internal(
                AgentHostCode.PROCEDURE_UNAVAILABLE,
                "the Skill procedure is unavailable",
                details={
                    "skillId": candidate.skill_id,
                    "reason": type(exc).__name__,
                },
            )
        wait_position = (
            _CONTINUATION_WAIT_POSITION
            if event.event_type in self._continuable_event_types
            else None
        )
        return RunFacts(
            artifact_ref=f"event:{event.event_id}",
            node_position=procedure.start,
            wait_position=wait_position,
        )


class AgentHostInvocationIds(OriginalInvocationIds):
    """Monotonic in-process original Invocation id allocator.

    Exactly the counter the existing Demo composition already uses; the product
    root is not a durability claim. A process exit invalidates unfinished Runs.
    """

    __slots__ = ("_prefix", "_counter", "_lock")

    def __init__(self, prefix: str = "host-orig") -> None:
        self._prefix = prefix
        self._counter = 0
        self._lock = threading.Lock()

    def allocate(self) -> str:
        with self._lock:
            self._counter += 1
            return f"{self._prefix}-{self._counter}"


class _SequentialRunIds(RunIdSource):
    __slots__ = ("_prefix", "_counter", "_lock")

    def __init__(self, prefix: str) -> None:
        self._prefix = prefix
        self._counter = 0
        self._lock = threading.Lock()

    def new_run_id(self) -> str:
        with self._lock:
            self._counter += 1
            return f"{self._prefix}-{self._counter}"


# ---------------------------------------------------------------------------
# Terminal classification and results
# ---------------------------------------------------------------------------


class AgentHostRunStatus:
    """Terminal classification of one executed Run (not an Owner enum)."""

    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REJECTED = "rejected"
    #: The Event opened its Run but the Run is waiting for a declared
    #: continuation; no Procedure stage has run and no delivery exists yet.
    WAITING = "waiting"


class AgentHostResultKind:
    """``HostResult.proposal.kind`` values produced by this root.

    The merged Manager ignores the returned :class:`HostResult` (it only records
    that ``handle_event`` returned instead of raising). The kind is therefore the
    only place a caller/test can see the *terminal* class without a second result
    type, so a FAILED/REJECTED terminal is never reported as a success.
    """

    SUCCEEDED = "procedure.succeeded"
    FAILED = "procedure.failed"
    REJECTED = "procedure.rejected"
    WAITING = "procedure.waiting"


@dataclass(frozen=True)
class _ParkedExecution:
    """Everything the same-Run continuation needs to finish a parked MUTATION.

    The Run stays owned by the Resolver; the Host keeps the assembled composition,
    the Runner cursor (which retains the ATTEMPTED mutation record and the corridor
    observation history), the bound Procedure inputs and the deployment plan facts
    needed to re-read the parked invocation's Owner outcome and to project the
    response. Nothing here is a second Run or a second dispatch path.
    """

    event: Event
    envelope: EventEnvelope
    run: ResolverRun
    resolution: ResolutionOutcome
    skill: SkillImportCandidate
    assurance: ValidatedAssurance
    procedure_document: object
    composition: DemoComposition
    runner: ProcedureRunner
    cursor: RunnerCursor
    bound_inputs: Mapping[str, Any]
    owner_evidence: object
    parked: ParkedMutation


@dataclass(frozen=True)
class _WaitingRun:
    """A Run opened by an ingress Event and waiting for its continuation.

    The Host keeps only the Resolver-bound Run snapshot; the Resolver remains the
    only Run owner and the only continuation lookup authority. The Host's index
    is keyed by the same ``(protocol_identity, correlation_id)`` pair so the
    ContinuationRequest facts always come from the Host, never from the Plugin.

    ``parked`` is set when the Run is WAITING at a MUTATION whose Owner frame is
    parked; the continuation then resumes that same cursor instead of opening a
    new execution. An empty ``parked`` is the pre-execution wait (the Run has not
    dispatched anything yet).
    """

    run: ResolverRun
    host_result: HostResult
    created_at: float = 0.0
    parked: "_ParkedExecution | None" = None


@dataclass(frozen=True)
class HostExecution:
    """Everything observable about one accepted Event after execution."""

    event_id: str
    run: ResolverRun
    resolution: ResolutionOutcome
    terminal: RunnerOutcome
    status: str
    code: str
    host_result: HostResult
    response: "PendingDelivery | None"
    #: Non-None when the execution stopped WAITING at a parked MUTATION.
    parked: "_ParkedExecution | None" = None


@dataclass(frozen=True)
class PendingDelivery:
    """A ready Host-owned response obligation for the explicit delivery phase."""

    response_obligation_id: str
    response_channel_id: str
    event_type: str
    run_id: str
    status_code: int
    body: JSONValue
    headers: Mapping[str, str] = field(default_factory=dict)
    artifacts: tuple[ResponseArtifact, ...] = ()
    delivery_id: str = ""

    def artifact_slots(self) -> tuple[str, ...]:
        return tuple(artifact.slot for artifact in self.artifacts)


@dataclass(frozen=True)
class PendingDeliveryResult:
    """Outcome of draining one :class:`PendingDelivery` through a transport."""

    pending: PendingDelivery
    status: str
    status_code: int | None = None
    error: str | None = None

    @property
    def delivered(self) -> bool:
        return self.status == "delivered"


class PluginDeliveryTransport(Protocol):
    """Post-ingress delivery port; adapted to the one PluginManager below."""

    def dispatch(self, pending: PendingDelivery) -> object:
        ...


class PluginManagerDeliveryTransport:
    """Adapts the one merged ``PluginManager`` to the delivery phase.

    This adds no transport: it calls the Manager's existing
    ``dispatch_delivery`` outside the ingress callback. When the obligation
    carries Host-produced bytes the Manager stages them into the Plugin's
    Host-owned ``outboundDirectory`` and sends relative descriptors (F05 §9);
    when it carries none the frame stays byte-identical to the body-only path.
    A Manager without artifact staging fails closed instead of silently
    delivering an incomplete response.
    """

    __slots__ = ("_manager", "_plugin_id")

    def __init__(self, manager: object, plugin_id: str) -> None:
        dispatch_delivery = getattr(manager, "dispatch_delivery", None)
        if not callable(dispatch_delivery):
            raise ValueError("delivery transport requires the one PluginManager")
        if not isinstance(plugin_id, str) or not plugin_id.strip():
            raise ValueError("delivery transport requires a non-empty plugin id")
        self._manager = manager
        self._plugin_id = plugin_id

    def dispatch(self, pending: PendingDelivery) -> object:
        if pending.artifacts:
            if not getattr(
                self._manager, "supports_outbound_artifact_staging", False
            ):
                _internal(
                    AgentHostCode.RESPONSE_ARTIFACT_NOT_TRANSPORTABLE,
                    "the PluginManager cannot stage outbound artifacts",
                    details={"slots": list(pending.artifact_slots())},
                )
            # Imported lazily so the runtime package does not pull the
            # subprocess-owning Manager into every import of this module.
            from ..plugins.manager import DeliveryArtifact

            artifacts = tuple(
                DeliveryArtifact(
                    slot=artifact.slot,
                    media_type=artifact.media_type,
                    data=artifact.data,
                    content_id=artifact.content_id,
                )
                for artifact in pending.artifacts
            )
        else:
            artifacts = ()
        return self._manager.dispatch_delivery(
            self._plugin_id,
            response_obligation_id=pending.response_obligation_id,
            response_channel_id=pending.response_channel_id,
            event_type=pending.event_type,
            body=pending.body,
            status_code=pending.status_code,
            headers=dict(pending.headers),
            delivery_id=pending.delivery_id or None,
            artifacts=artifacts,
        )


# ---------------------------------------------------------------------------
# The composition root
# ---------------------------------------------------------------------------

_MAX_TERMINAL_STEPS = 512
_MAX_CONTINUATION_RECEIPTS = 4096
#: Host-process lifecycle bounds, not protocol constants. A Run opened at
#: ingress and waiting for a continuation is Host memory; without a bound a
#: Plugin that never sends the continuation (or sends it after a crash/restart)
#: would retain one waiting entry per Event forever. When the cap is reached a
#: *new* waiting Event fails closed with ``AGENT_HOST_WAITING_RUNS_EXHAUSTED``;
#: entries older than the TTL are dropped and their Resolver Run ended so a
#: late continuation gets the Resolver's stable ``CONTINUATION_RUN_ENDED``.
_MAX_WAITING_RUNS = 1024
_WAITING_RUN_TTL_SECONDS = 900.0


def _validate_event(event: object) -> Event:
    if type(event) is not Event:
        _fail(AgentHostCode.EVENT_INVALID, "event is not an Event")
    for field_name, value in (
        ("event_id", event.event_id),
        ("ingress_id", event.ingress_id),
        ("event_type", event.event_type),
    ):
        if type(value) is not str or not value.strip():
            _fail(
                AgentHostCode.EVENT_INVALID,
                f"event {field_name} is not a non-empty string",
            )
    if not isinstance(event.payload, Mapping) or not isinstance(
        event.source, Mapping
    ):
        _fail(AgentHostCode.EVENT_INVALID, "event payload/source must be objects")
    try:
        valid = is_json_value(event.payload) and is_json_value(event.source)
    except Exception:  # noqa: BLE001 - external value must not crash the Host
        valid = False
    if not valid:
        _fail(AgentHostCode.EVENT_INVALID, "event payload/source is not JSON")
    for field_name, value in (
        ("external_request_id", event.external_request_id),
        ("response_channel_id", event.response_channel_id),
    ):
        if value is not None and (type(value) is not str or not value.strip()):
            _fail(
                AgentHostCode.EVENT_INVALID,
                f"event {field_name} is invalid",
            )
    if type(event.artifact_refs) is not tuple:
        _fail(AgentHostCode.EVENT_INVALID, "event artifact_refs must be a tuple")
    for ref in event.artifact_refs:
        if type(ref) is not str or not ref.strip():
            _fail(AgentHostCode.EVENT_INVALID, "event artifact_ref is invalid")
    return event


class AgentHost:
    """The one product Host composition consumed by ``PluginManager``.

    Construction pins the currently active Catalog generation. A Run therefore
    executes against exactly the generation the Resolver selected, never against
    a newer one; a re-activation after construction fails closed instead of
    silently changing the Assurance/Procedure under a Run.
    """

    def __init__(
        self,
        *,
        catalog: SkillCatalog,
        contract: PluginEventContract,
        procedures: SkillProcedureSource,
        selection_model: SkillSelectionModel,
        when_evaluator: WhenEvaluator,
        policy: RunPolicy,
        boundary: ActionBoundary,
        journal: InvocationJournal | None = None,
        invocation_ids: OriginalInvocationIds | None = None,
        run_id_prefix: str = "host-run",
        continuation_event_types: Iterable[str] = (),
        enable_schema_qualification: bool = True,
        artifact_store: ArtifactStore | None = None,
        context_projections: Mapping[str, Mapping[str, Any]] | None = None,
        observation_materials: Mapping[
            str, Iterable[ObservationMaterialBinding]
        ]
        | None = None,
        mutation_continuation_event_types: Mapping[str, str] | None = None,
        mutation_identity: object | None = None,
    ) -> None:
        if type(catalog) is not SkillCatalog:
            raise ValueError("AgentHost requires the one SkillCatalog")
        if type(contract) is not PluginEventContract:
            raise ValueError("AgentHost requires a PluginEventContract")
        if type(boundary) is not ActionBoundary:
            # The Runner must dispatch through the one real ActionBoundary; a
            # scripted/counted boundary is a test double, not the product path.
            raise ValueError("AgentHost requires the one ActionBoundary")
        if artifact_store is not None and type(artifact_store) is not ArtifactStore:
            raise ValueError("AgentHost requires the one Host ArtifactStore")
        # Host-owned READ material source declaration (SR-010 M2 gap 1). Closed
        # validation at construction: a malformed mapping is a deployment error,
        # and declared material without the one ArtifactStore cannot be resolved.
        if mutation_identity is not None and not callable(
            getattr(mutation_identity, "for_stage", None)
        ):
            raise ValueError(
                "AgentHost mutation identity source must implement for_stage"
            )
        declared_observation_materials = validate_observation_material_bindings(
            observation_materials
        )
        if declared_observation_materials and artifact_store is None:
            raise ValueError(
                "AgentHost observation material requires the one Host ArtifactStore"
            )
        for name, provider, method in (
            ("selection_model", selection_model, "select"),
            ("when_evaluator", when_evaluator, "evaluate"),
            ("procedures", procedures, "procedure_document"),
            ("policy", policy, "plan"),
        ):
            if not callable(getattr(provider, method, None)):
                raise ValueError(f"AgentHost requires a usable {name}")
        if not callable(getattr(policy, "response_for", None)):
            raise ValueError("AgentHost requires a usable response policy")
        if journal is not None:
            # Any existing journal implementing the SR-007 port is accepted: the
            # in-memory one is the default, and a deployment may inject the
            # durable journal without this root inventing a persistence boundary.
            for method in ("record", "lookup"):
                if not callable(getattr(journal, method, None)):
                    raise ValueError(
                        "AgentHost journal must implement the InvocationJournal port"
                    )

        declared_continuations = tuple(continuation_event_types)
        for event_type in declared_continuations:
            if event_type not in contract.events:
                raise ValueError(
                    "continuation event type is not declared by the manifest"
                )
        # A generic link, not business knowledge: a declared ``X.continuation``
        # event type means an Event of the manifest-declared ``X`` type opens a
        # Run that waits for that continuation. If ``X`` is not declared the
        # mapping is empty and every continuation still fails closed through the
        # Resolver's own codes.
        continuable_event_types = frozenset(
            event_type[: -len(_CONTINUATION_SUFFIX)]
            for event_type in declared_continuations
            if event_type.endswith(_CONTINUATION_SUFFIX)
            and event_type[: -len(_CONTINUATION_SUFFIX)] in contract.events
        )
        # Deployment link for the MUTATION wait model (SR-010 M2 gap 2): a base
        # Event type whose Run may park at a MUTATION is resumed by the declared
        # continuation Event type named here. Business-agnostic data: no
        # capability id, no Create/5GSM knowledge.
        mutation_continuations = _validate_mutation_continuation_event_types(
            contract, declared_continuations, mutation_continuation_event_types
        )

        self._catalog = catalog
        self._contract = contract
        # The effective projection set: manifest-declared projections (the
        # preferred home) plus the deployment attachment for Event types the
        # frozen Plugin package cannot declare. Both are validated closed, and a
        # duplicate declaration is refused by _resolve_context_projections.
        deployment_projections = _resolve_context_projections(
            contract, context_projections
        )
        effective_projections: dict[str, ContextProjection] = {
            event_type: binding.context_projection
            for event_type, binding in contract.events.items()
            if binding.context_projection is not None
        }
        effective_projections.update(deployment_projections)
        self._context_projections = MappingProxyType(effective_projections)
        self._procedures = procedures
        self._policy = policy
        self._boundary = boundary
        self._artifact_store = artifact_store
        self._generation = catalog.pin()
        self._journal = journal if journal is not None else InMemoryInvocationJournal()
        self._invocation_ids = (
            invocation_ids
            if invocation_ids is not None
            else AgentHostInvocationIds()
        )
        self._continuation_event_types = frozenset(declared_continuations)
        self._continuable_event_types = continuable_event_types
        self._mutation_continuation_event_types = MappingProxyType(
            mutation_continuations
        )
        self._observation_material_bindings = declared_observation_materials
        # Deployment-supplied identity source for the per-MUTATION journal
        # transaction (same pass-through seam ``assemble_demo_path_from_run``
        # already exposes). Business-agnostic data: no Capability knowledge.
        self._mutation_identity = mutation_identity
        self._run_ids = _SequentialRunIds(run_id_prefix)
        self._lock = threading.RLock()
        self._executions: dict[str, HostExecution] = {}
        self._started: set[str] = set()
        self._waiting: dict[str, _WaitingRun] = {}
        self._waiting_by_correlation: dict[tuple[str, str], str] = {}
        # Resolver receipt mirror: an accepted continuation message_id keeps the
        # exact Host-owned identity facts it was accepted under, so a replay
        # rebuilds a byte-identical ContinuationRequest (the Resolver then
        # replays its stored outcome instead of reporting a message conflict).
        # The cache is a bounded LRU; evicted keys are remembered in a second
        # bounded window so a replay that can no longer be rebuilt exactly fails
        # closed *before* the Resolver can report a misleading conflict/ended
        # code. See :meth:`_remember_continuation_request_locked`.
        self._continuation_requests: OrderedDict[
            tuple[str, str, str], ContinuationRequest
        ] = OrderedDict()
        self._evicted_continuation_receipts: OrderedDict[
            tuple[str, str, str], None
        ] = OrderedDict()
        self._pending: list[PendingDelivery] = []
        self._last: HostExecution | None = None

        qualifier: RequestSchemaQualifier
        if enable_schema_qualification:
            qualifier = AssuranceRequestSchemaQualifier(
                catalog, generation=self._generation
            )
        else:  # pragma: no cover - explicit opt-out is for focused diagnostics
            qualifier = _NotDeclaredQualifier()
        self._resolver = SkillResolver(
            catalog,
            schema_qualifier=qualifier,
            when_evaluator=when_evaluator,
            selection_model=selection_model,
            run_facts=_AssuranceRunFacts(
                procedures,
                continuable_event_types
                | frozenset(self._mutation_continuation_event_types),
            ),
            run_ids=self._run_ids,
        )

    # -- read-only views ---------------------------------------------------

    @property
    def plugin_id(self) -> str:
        return self._contract.plugin_id

    @property
    def context_projection_event_types(self) -> tuple[str, ...]:
        """Declared Event types the Host applies a Skill-context projection to."""
        return tuple(sorted(self._context_projections))

    @property
    def catalog_generation(self) -> int:
        return self._generation.generation

    @property
    def last_execution(self) -> HostExecution | None:
        with self._lock:
            return self._last

    @property
    def executions(self) -> tuple[HostExecution, ...]:
        with self._lock:
            return tuple(self._executions.values())

    @property
    def waiting_run_ids(self) -> tuple[str, ...]:
        """Run IDs held in the bounded waiting index.

        A Run is here either because it opened at ingress and waits for its
        declared continuation, or because it parked at a MUTATION whose Owner
        frame awaits the external SBI continuation.
        """
        with self._lock:
            return tuple(self._waiting)

    def pending_deliveries(self) -> tuple[PendingDelivery, ...]:
        with self._lock:
            return tuple(self._pending)

    # -- ingress -----------------------------------------------------------

    def handle_event(self, event: Event) -> HostResult:
        """Resolve, execute to a terminal, and record one Host Result.

        Raises :class:`AgentHostError` (a :class:`HostError`) on every fail-closed
        condition; the Manager turns that into a rejected ``ingress.ack``. No
        second Run is created for a duplicate Event id, and a Run that was already
        started is never re-dispatched.
        """
        validated = _validate_event(event)
        event_type = validated.event_type
        if validated.ingress_id != self._contract.plugin_id:
            _fail(
                AgentHostCode.EVENT_PLUGIN_MISMATCH,
                "ingress id does not match the plugin contract",
            )
        if event_type not in self._contract.events:
            _fail(
                AgentHostCode.EVENT_TYPE_UNDECLARED,
                "event type is not declared by the plugin manifest",
                details={"eventType": event_type},
            )
        # Every ingress pass is an opportunity to reclaim waiting Runs that can
        # no longer be resumed; the wait index is bounded this way even when no
        # continuation ever arrives.
        self._expire_waiting_runs()
        if event_type in self._continuation_event_types:
            return self._handle_continuation(validated)
        return self._handle_new_event(validated)

    # -- new Events --------------------------------------------------------

    def _handle_new_event(self, event: Event) -> HostResult:
        event_type = event.event_type
        self._check_input_artifacts(event_type, event)
        self._check_response_channel(event_type, event)
        envelope = self._envelope(event)
        envelope = self._project_envelope(event, envelope)
        try:
            resolution = self._resolver.resolve_new_event(envelope)
        except ResolverError as exc:
            _fail(
                AgentHostCode.RESOLVER_FAILED,
                "the resolver refused the event",
                resolver_code=exc.code,
                details={"reason": exc.code},
            )
        except AgentHostError:
            raise
        except Exception as exc:  # noqa: BLE001 - provider defect stays fail-closed
            _internal(
                AgentHostCode.RESOLVER_FAILED,
                "the resolver failed unexpectedly",
                details={"reason": type(exc).__name__},
            )

        if resolution.status != ResolutionStatus.BOUND:
            _fail(
                AgentHostCode.RESOLVER_REJECTED,
                "the resolver did not bind a Skill",
                resolver_code=resolution.code,
                details={
                    "status": resolution.status,
                    "code": resolution.code,
                    "generation": resolution.catalog_generation,
                },
            )
        run = resolution.run
        skill = resolution.skill
        if run is None or skill is None:
            _internal(
                AgentHostCode.RESOLVER_REJECTED,
                "a bound resolution carried no Run or Skill",
            )
        if event_type in self._continuable_event_types:
            return self._open_waiting_run(event, run)
        return self._run_bound_event(
            event=event,
            envelope=envelope,
            resolution=resolution,
            run=run,
            skill=skill,
        )

    # -- continuation Events (the Resolver stays the only Run owner) -------

    def _handle_continuation(self, event: Event) -> HostResult:
        """Resume the original Run bound to this Event's correlation.

        The lookup key is exactly ``(protocol_identity, correlation_id)``, the
        same key the Resolver uses. The request's Skill/generation/position
        facts come from the Host's own waiting-Run snapshot, never from the
        Plugin payload, so the Resolver's identity checks stay meaningful. The
        continuation Event's verified inbound ``artifactRef`` values are carried
        on the Event handed to ``RunPolicy.plan`` (no raw bytes, no staging
        paths, no second Run, no re-selection).
        """
        event_type = event.event_type
        self._check_input_artifacts(event_type, event)
        self._check_response_channel(event_type, event)
        correlation_id = event.external_request_id or event.event_id
        with self._lock:
            waiting_run_id = self._waiting_by_correlation.get(
                (event.ingress_id, correlation_id)
            )
            waiting = (
                self._waiting.get(waiting_run_id)
                if waiting_run_id is not None
                else None
            )
            snapshot = None if waiting is None else waiting.run
        request = self._continuation_request(event, snapshot)
        receipt_key = (event.ingress_id, correlation_id, event.event_id)
        with self._lock:
            remembered = self._continuation_requests.get(receipt_key)
            evicted = (
                remembered is None
                and receipt_key in self._evicted_continuation_receipts
            )
        if evicted:
            # Failing closed is the only safe answer once the exact accepted
            # identity facts have been evicted: rebuilding the request from a
            # missing/stale snapshot could make the Resolver report a misleading
            # conflict or "run ended" for a perfectly legitimate replay.
            _fail(
                AgentHostCode.CONTINUATION_RECEIPT_EXPIRED,
                "the Host continuation receipt for this message was evicted; "
                "the accepted replay can no longer be rebuilt exactly",
                details={
                    "eventId": event.event_id,
                    "maxReceipts": _MAX_CONTINUATION_RECEIPTS,
                },
            )
        if remembered is not None:
            # Keep the accepted identity facts; only the message payload varies
            # (same id + different payload must still be a Resolver conflict).
            request = replace(
                request,
                skill_id=remembered.skill_id,
                catalog_generation=remembered.catalog_generation,
                artifact_ref=remembered.artifact_ref,
                node_position=remembered.node_position,
                wait_position=remembered.wait_position,
            )
        try:
            outcome: ContinuationOutcome = self._resolver.resolve_continuation(
                request
            )
        except ResolverError as exc:
            _fail(
                AgentHostCode.CONTINUATION_REJECTED,
                "the resolver refused the continuation request",
                resolver_code=exc.code,
                details={"reason": exc.code},
            )
        except AgentHostError:
            raise
        except Exception as exc:  # noqa: BLE001 - provider defect stays fail-closed
            _internal(
                AgentHostCode.RESOLVER_FAILED,
                "the resolver failed unexpectedly during continuation",
                details={"reason": type(exc).__name__},
            )
        if not outcome.accepted or outcome.run is None or outcome.skill is None:
            _fail(
                AgentHostCode.CONTINUATION_REJECTED,
                "the resolver rejected the continuation",
                resolver_code=outcome.code,
                details={"code": outcome.code},
            )
        run = outcome.run
        skill = outcome.skill
        if snapshot is not None and run.run_id != snapshot.run_id:
            _internal(
                AgentHostCode.CONTINUATION_REJECTED,
                "the continuation resolved to a different Run",
                details={"runId": run.run_id},
            )
        with self._lock:
            self._remember_continuation_request_locked(receipt_key, request)
        resolution = ResolutionOutcome(
            status=ResolutionStatus.BOUND,
            code=outcome.code,
            catalog_generation=run.catalog_generation,
            run=run,
            skill=skill,
        )
        with self._lock:
            waiting = self._waiting.get(run.run_id)
        if waiting is not None and waiting.parked is not None:
            # Same-Run MUTATION continuation: the continuation Event that resumes
            # the parked Owner frame resumes THIS Run at its waiting mutation.
            return self._resume_parked_run(
                event=event,
                resolution=resolution,
                run=run,
                waiting=waiting,
            )
        return self._run_bound_event(
            event=event,
            envelope=self._envelope(event),
            resolution=resolution,
            run=run,
            skill=skill,
        )

    def _resume_parked_run(
        self,
        *,
        event: Event,
        resolution: ResolutionOutcome,
        run: ResolverRun,
        waiting: _WaitingRun,
    ) -> HostResult:
        """Resume the same parked Run and terminalise its MUTATION.

        The Resolver has already consumed the Wait and resolved the original Run.
        The Host re-reads the Owner outcome for the Journal's parked original
        invocation (receipt query / evidence source), clears the parked cursor
        and advances the Procedure from it. Nothing is re-dispatched and no second
        Journal entry is created.
        """
        parked = waiting.parked
        assert parked is not None
        # The Wait is consumed: release the Host waiting entry immediately so a
        # post-resume failure cannot retain it (the Resolver remains the Run owner).
        with self._lock:
            self._discard_waiting_locked(run)
            self._started.discard(run.run_id)
        if run.run_id != parked.run.run_id:  # pragma: no cover - resolver invariant
            _internal(
                AgentHostCode.CONTINUATION_REJECTED,
                "the continuation resolved a different parked Run",
                details={"runId": run.run_id},
            )
        parked_mutation = parked.parked
        invocation_id = parked_mutation.original_invocation_id
        try:
            evidence = parked.owner_evidence.fetch(invocation_id)
        except AgentHostError:
            raise
        except Exception as exc:  # noqa: BLE001 - transport defects fail closed
            _fail(
                AgentHostCode.MUTATION_WAIT_EVIDENCE_INVALID,
                "the parked invocation's Owner evidence could not be re-read",
                details={
                    "originalInvocationId": invocation_id,
                    "reason": type(exc).__name__,
                },
            )
        if evidence is None:
            _fail(
                AgentHostCode.MUTATION_WAIT_EVIDENCE_MISSING,
                "no Owner outcome exists yet for the parked invocation",
                details={"originalInvocationId": invocation_id},
            )
        try:
            owner_outcome = parked.composition.gateway.resolve_owner_outcome(
                invocation_id, evidence
            )
        except InvocationJournalError as exc:
            _fail(
                AgentHostCode.MUTATION_WAIT_EVIDENCE_INVALID,
                "the parked invocation's Owner evidence is unusable",
                details={
                    "originalInvocationId": invocation_id,
                    "reason": exc.code,
                },
            )
        except AgentHostError:
            raise
        except Exception as exc:  # noqa: BLE001 - evidence defects fail closed
            _fail(
                AgentHostCode.MUTATION_WAIT_EVIDENCE_INVALID,
                "the parked invocation's Owner evidence could not be evaluated",
                details={
                    "originalInvocationId": invocation_id,
                    "reason": type(exc).__name__,
                },
            )
        try:
            step = parked.runner.resume_parked(
                parked.cursor,
                owner_outcome_status=owner_outcome.status,
            )
        except ProcedureRunnerError as exc:
            _internal(
                AgentHostCode.RUN_EXECUTION_FAILED,
                "the parked Run could not be resumed",
                details={"code": exc.code},
            )
        if step.status == RunnerStatus.WAITING or (
            step.code == ProcedureRunnerCode.MUTATION_PARKED_UNRESOLVED
        ):
            _fail(
                AgentHostCode.MUTATION_WAIT_CONTINUATION_UNRESOLVED,
                "the continuation arrived but the Owner outcome is still parked",
                details={"originalInvocationId": invocation_id},
            )
        terminal = step
        if step.status == RunnerStatus.ADVANCED:
            terminal = self._drive(
                parked.runner, step.cursor, parked.bound_inputs
            )
        if terminal.status == RunnerStatus.WAITING:  # pragma: no cover - same Drive
            _fail(
                AgentHostCode.MUTATION_WAIT_CONTINUATION_UNRESOLVED,
                "the resumed Run parked again before reaching a terminal",
                details={"originalInvocationId": invocation_id},
            )
        status, code = self._classify_terminal(terminal)
        host_result = HostResult(
            run=Run(run_id=run.run_id, event_id=event.event_id),
            proposal=ModelProposal(
                kind=_RESULT_KIND_BY_STATUS[status],
                payload={
                    "runId": run.run_id,
                    "status": status,
                    "code": code,
                },
            ),
        )
        execution = RunExecution(
            run=run,
            assurance=parked.assurance,
            procedure_document=parked.procedure_document,
            terminal=terminal,
            cursor=terminal.cursor,
            status=status,
            code=code,
        )
        response: PendingDelivery | None = None
        response_error: AgentHostError | None = None
        if status == AgentHostRunStatus.SUCCEEDED:
            try:
                response = self._response_for(event=event, execution=execution)
            except AgentHostError as exc:
                response_error = exc
        recorded = HostExecution(
            event_id=event.event_id,
            run=run,
            resolution=resolution,
            terminal=terminal,
            status=status,
            code=code,
            host_result=host_result,
            response=response,
        )
        with self._lock:
            self._executions[run.run_id] = recorded
            self._last = recorded
            if response is not None:
                self._pending.append(response)
        try:
            self._resolver.complete_run(run.run_id)
        except ResolverError:  # pragma: no cover - Run was just resumed
            pass
        if response_error is not None:
            raise response_error
        return host_result


    def _continuation_request(
        self,
        event: Event,
        snapshot: ResolverRun | None,
    ) -> ContinuationRequest:
        """Build the continuation message from Host-owned facts only.

        A missing snapshot still produces a well-formed request: the Resolver
        then returns its own ``CONTINUATION_NOT_FOUND`` (unknown correlation) or
        ``CONTINUATION_NOT_WAITING`` (bound Run without a wait position), so this
        root surfaces the Resolver's codes instead of inventing new semantics.
        """
        correlation_id = event.external_request_id or event.event_id
        unknown = "unknown"
        if snapshot is not None:
            skill_id = snapshot.skill_id
            catalog_generation = snapshot.catalog_generation
            artifact_ref = snapshot.artifact_ref
            node_position = snapshot.node_position
            wait_position = snapshot.wait_position or unknown
        else:
            skill_id = unknown
            catalog_generation = self._generation.generation
            artifact_ref = unknown
            node_position = unknown
            wait_position = unknown
        return ContinuationRequest(
            protocol_identity=event.ingress_id,
            correlation_id=correlation_id,
            message_id=event.event_id,
            skill_id=skill_id,
            catalog_generation=catalog_generation,
            artifact_ref=artifact_ref,
            node_position=node_position,
            wait_position=wait_position,
            payload=dict(event.payload),
        )

    # -- Run binding / execution ------------------------------------------

    def _open_waiting_run(
        self, event: Event, run: ResolverRun
    ) -> HostResult:
        """Record the Run as waiting for its declared continuation.

        Neither the Procedure nor the Owner is invoked: the Run is opened at
        ingress and completed by the continuation Event, which is why no second
        Run is ever minted for the same SM context.
        """
        with self._lock:
            previous = self._waiting.get(run.run_id)
            if previous is not None:
                return previous.host_result
            if run.run_id in self._started or run.run_id in self._executions:
                _fail(
                    AgentHostCode.RUN_ALREADY_STARTED,
                    "this Run has already started and cannot be re-opened",
                    details={"runId": run.run_id, "eventId": event.event_id},
                )
            if len(self._waiting) >= _MAX_WAITING_RUNS:
                _fail(
                    AgentHostCode.WAITING_RUNS_EXHAUSTED,
                    "the Host is already holding the maximum number of "
                    "continuation waits",
                    details={
                        "maxWaitingRuns": _MAX_WAITING_RUNS,
                        "eventId": event.event_id,
                    },
                )
            host_result = HostResult(
                run=Run(run_id=run.run_id, event_id=event.event_id),
                proposal=ModelProposal(
                    kind=AgentHostResultKind.WAITING,
                    payload={
                        "runId": run.run_id,
                        "status": AgentHostRunStatus.WAITING,
                    },
                ),
            )
            self._waiting[run.run_id] = _WaitingRun(
                run=run,
                host_result=host_result,
                created_at=time.monotonic(),
            )
            self._waiting_by_correlation[
                (run.protocol_identity, run.correlation_id)
            ] = run.run_id
        return host_result

    def _expire_waiting_runs(self) -> None:
        """Drop waiting Runs older than the Host-process TTL and end them.

        The waiting index is Host memory for a Run the Resolver still owns. A
        dropped entry must not leave a Resolver Run that a later continuation
        can wake with unknown facts, so the Run is completed at the Resolver:
        any late continuation then fails closed with the Resolver's stable
        ``CONTINUATION_RUN_ENDED`` instead of an identity-mismatch guess.

        A *parked mutation* wait is different from the pre-execution wait: the
        MUTATION has already reached the Owner and its outcome is still unknown.
        Expiring it records a distinct fail-closed terminal
        (``AGENT_HOST_MUTATION_PARKED_TIMEOUT``) so the "no continuation arrived"
        path can never be mistaken for an Owner failure, and ends the Resolver Run
        so the late continuation is isolated. Nothing is re-dispatched.
        """
        cutoff = time.monotonic() - _WAITING_RUN_TTL_SECONDS
        expired: list[_WaitingRun] = []
        with self._lock:
            for waiting in list(self._waiting.values()):
                if waiting.created_at <= cutoff:
                    self._discard_waiting_locked(waiting.run)
                    expired.append(waiting)
        for waiting in expired:
            if waiting.parked is not None:
                timed_out = self._parked_terminal_execution(
                    waiting.parked, AgentHostCode.MUTATION_PARKED_TIMEOUT
                )
                with self._lock:
                    self._executions[waiting.run.run_id] = timed_out
                    self._last = timed_out
                    self._started.discard(waiting.run.run_id)
            try:
                self._resolver.complete_run(waiting.run.run_id)
            except ResolverError:  # pragma: no cover - the Run was just bound
                pass

    def _discard_waiting_locked(self, run: ResolverRun) -> None:
        """Remove one waiting Run from both indexes (caller holds the lock)."""
        self._waiting.pop(run.run_id, None)
        correlation_key = (run.protocol_identity, run.correlation_id)
        if self._waiting_by_correlation.get(correlation_key) == run.run_id:
            del self._waiting_by_correlation[correlation_key]

    def _remember_continuation_request_locked(
        self,
        key: tuple[str, str, str],
        request: ContinuationRequest,
    ) -> None:
        """Remember one accepted continuation in the bounded replay cache.

        Eviction policy: the cache is an LRU capped at
        ``_MAX_CONTINUATION_RECEIPTS``; the oldest evicted key is recorded in a
        second bounded window of the same size. A replay whose receipt is still
        in the cache is rebuilt byte-identically (the Resolver replays its
        outcome); a replay whose receipt was evicted *but is still remembered as
        evicted* fails closed with ``AGENT_HOST_CONTINUATION_RECEIPT_EXPIRED``
        rather than being mistaken for a message conflict/ended Run. Once both
        bounded windows have rolled over the Host can no longer prove the replay
        was accepted, so it degrades to the Resolver's own fail-closed
        conflict/identity codes -- never to a false success.
        """
        receipts = self._continuation_requests
        receipts[key] = request
        receipts.move_to_end(key)
        evicted = self._evicted_continuation_receipts
        evicted.pop(key, None)
        while len(receipts) > _MAX_CONTINUATION_RECEIPTS:
            old_key, _ = receipts.popitem(last=False)
            evicted[old_key] = None
            evicted.move_to_end(old_key)
            while len(evicted) > _MAX_CONTINUATION_RECEIPTS:
                evicted.popitem(last=False)

    def _run_bound_event(
        self,
        *,
        event: Event,
        envelope: EventEnvelope,
        resolution: ResolutionOutcome,
        run: ResolverRun,
        skill: SkillImportCandidate,
    ) -> HostResult:
        """Execute one bound Run, record it, and complete it in the Resolver."""
        # Duplicate Event id: the Resolver returns the identical Run snapshot.
        # Return the recorded Host Result instead of executing the Run again.
        with self._lock:
            previous = self._executions.get(run.run_id)
            if previous is not None:
                self._last = previous
                return previous.host_result
            if run.run_id in self._started:
                _fail(
                    AgentHostCode.RUN_ALREADY_STARTED,
                    "this Run has already started and cannot be dispatched again",
                    details={"runId": run.run_id, "eventId": event.event_id},
                )
            self._started.add(run.run_id)

        try:
            execution, response_error = self._execute(
                event=event,
                envelope=envelope,
                resolution=resolution,
                run=run,
                skill=skill,
            )
        except AgentHostError:
            with self._lock:
                self._started.discard(run.run_id)
                # The Resolver already consumed the Wait (if this was a
                # continuation), so the waiting entry must not survive a
                # post-resolver failure either.
                self._discard_waiting_locked(run)
            raise
        except Exception as exc:  # noqa: BLE001 - no unknown failure becomes success
            with self._lock:
                self._started.discard(run.run_id)
                self._discard_waiting_locked(run)
            _internal(
                AgentHostCode.INTERNAL_ERROR,
                "the Run failed unexpectedly",
                details={"reason": type(exc).__name__},
            )

        # Record the execution BEFORE raising a post-execution composition error:
        # the Run may already have dispatched mutations, so a duplicate Event must
        # replay the recorded result instead of executing the Run a second time.
        if execution.parked is not None:
            # The Run is WAITING, not terminal: keep the Resolver Run open (the
            # continuation resolves it) and park it in the same bounded waiting
            # index the pre-execution waits use. No delivery obligation exists yet.
            self._open_parked_run(run=run, execution=execution)
            return execution.host_result
        with self._lock:
            self._executions[run.run_id] = execution
            self._last = execution
            self._discard_waiting_locked(run)
            if execution.response is not None:
                self._pending.append(execution.response)
        # The Resolver owns Run liveness: a terminal Run still replays its
        # recorded Host result (duplicate id), but a *new* continuation message
        # must fail with CONTINUATION_RUN_ENDED instead of resuming it.
        try:
            self._resolver.complete_run(run.run_id)
        except ResolverError:  # pragma: no cover - Run was just bound
            pass
        if response_error is not None:
            raise response_error
        return execution.host_result

    def _open_parked_run(
        self, *, run: ResolverRun, execution: HostExecution
    ) -> None:
        """Park one WAITING Run at its mutation in the bounded waiting index."""
        parked = execution.parked
        assert parked is not None
        with self._lock:
            previous = self._executions.get(run.run_id)
            if previous is not None:  # pragma: no cover - caller dedupes
                return
            if len(self._waiting) >= _MAX_WAITING_RUNS:
                # The mutation was already dispatched and journaled, so the Run
                # cannot be resumed by a continuation the Host refuses to hold.
                # Fail closed with the stable resource code and end the Resolver
                # Run so a late continuation gets CONTINUATION_RUN_ENDED.
                timed_out = self._parked_terminal_execution(
                    parked, AgentHostCode.WAITING_RUNS_EXHAUSTED
                )
                self._executions[run.run_id] = timed_out
                self._last = timed_out
                self._started.discard(run.run_id)
                should_end = True
            else:
                self._executions[run.run_id] = execution
                self._last = execution
                self._waiting[run.run_id] = _WaitingRun(
                    run=run,
                    host_result=execution.host_result,
                    created_at=time.monotonic(),
                    parked=parked,
                )
                self._waiting_by_correlation[
                    (run.protocol_identity, run.correlation_id)
                ] = run.run_id
                should_end = False
        if should_end:
            try:
                self._resolver.complete_run(run.run_id)
            except ResolverError:  # pragma: no cover - Run was just bound
                pass
            _fail(
                AgentHostCode.WAITING_RUNS_EXHAUSTED,
                "the Host is already holding the maximum number of "
                "continuation waits",
                details={
                    "maxWaitingRuns": _MAX_WAITING_RUNS,
                    "runId": run.run_id,
                },
            )

    def _parked_terminal_execution(
        self, parked: _ParkedExecution, code: str
    ) -> HostExecution:
        """Build the fail-closed terminal execution of an expired/refused parked Run.

        Distinct from a hard Owner failure: nothing was re-dispatched and the
        Owner outcome for the parked original invocation remains unknown; the Run
        is only reported as no-longer-waiting so it cannot be resumed later.
        """
        terminal = RunnerOutcome(
            status=RunnerStatus.FAILED,
            code=code,
            cursor=parked.cursor,
            stage=None,
            detail=(
                "the parked mutation's bounded wait ended before a continuation "
                "terminalised the Owner outcome"
            ),
        )
        host_result = HostResult(
            run=Run(run_id=parked.run.run_id, event_id=parked.event.event_id),
            proposal=ModelProposal(
                kind=AgentHostResultKind.FAILED,
                payload={
                    "runId": parked.run.run_id,
                    "status": AgentHostRunStatus.FAILED,
                    "code": code,
                },
            ),
        )
        return HostExecution(
            event_id=parked.event.event_id,
            run=parked.run,
            resolution=parked.resolution,
            terminal=terminal,
            status=AgentHostRunStatus.FAILED,
            code=code,
            host_result=host_result,
            response=None,
        )

    def _envelope(self, event: Event) -> EventEnvelope:
        return EventEnvelope(
            protocol_identity=event.ingress_id,
            correlation_id=(event.external_request_id or event.event_id),
            event_id=event.event_id,
            event_type=event.event_type,
            payload=dict(event.payload),
            business_metadata=dict(event.source),
            # Raw bytes never enter the Resolver: verified inbound material is
            # already a Host-owned opaque reference on ``event.artifact_refs``.
            artifacts=(),
        )

    def _project_envelope(
        self, event: Event, envelope: EventEnvelope
    ) -> EventEnvelope:
        """Replace the plugin payload with the declared Skill context.

        Applied only to new Events, before the Resolver's request-Schema
        qualification, ``when`` evaluation and selection: those three stages must
        see the Skill business context, not the plugin's SBI wrapper. A declared
        but unresolvable source fails closed with
        ``AGENT_HOST_CONTEXT_PROJECTION_INVALID`` before the Resolver is called.

        The pre-projection payload digest travels in Host-owned business metadata
        so the Resolver's same-Event-id content-conflict check still covers the
        original plugin payload; the projection only decides *what the Skill
        sees*, never *which Event identity the Host accepts*.
        """
        projection = self._context_projections.get(event.event_type)
        if projection is None:
            return envelope
        try:
            payload = apply_context_projection(
                projection, event.payload, event_type=event.event_type
            )
        except ContextProjectionError as exc:
            _fail(
                AgentHostCode.CONTEXT_PROJECTION_INVALID,
                "the declared Event context projection cannot be applied",
                details=exc.as_details(),
            )
        metadata = dict(envelope.business_metadata)
        metadata[_PROJECTION_SOURCE_DIGEST_KEY] = _projection_source_digest(
            event.payload
        )
        return replace(
            envelope,
            payload=payload,
            business_metadata=metadata,
        )

    # -- explicit delivery phase ------------------------------------------

    def deliver_pending(
        self, transport: PluginDeliveryTransport
    ) -> tuple[PendingDeliveryResult, ...]:
        """Drain recorded response obligations through the delivery transport.

        Called by the product composition *after* the Manager's ingress callback
        returns (waiting for ``delivery.result`` inside it would self-lock). A
        dispatch failure is reported as an ``unknown``/``failed`` terminal; it is
        never converted into a business success and is never retried.
        """
        with self._lock:
            pending = tuple(self._pending)
            self._pending.clear()
        results: list[PendingDeliveryResult] = []
        for item in pending:
            try:
                outcome = transport.dispatch(item)
            except AgentHostError:
                raise
            except Exception as exc:  # noqa: BLE001 - transport defect is UNKNOWN
                results.append(
                    PendingDeliveryResult(
                        pending=item,
                        status="unknown",
                        error=type(exc).__name__,
                    )
                )
                continue
            status = getattr(outcome, "status", None)
            if status not in ("delivered", "failed", "unknown"):
                status = "unknown"
            results.append(
                PendingDeliveryResult(
                    pending=item,
                    status=status,
                    status_code=getattr(outcome, "status_code", None),
                    error=None,
                )
            )
        return tuple(results)

    # -- internals ---------------------------------------------------------

    def _check_input_artifacts(self, event_type: str, event: Event) -> None:
        """Validate Host artifact refs against the manifest's declared input slots.

        The Manager already verified the staged bytes and imported them into the
        one Host ``ArtifactStore``; this root never sees bytes or ``stagingPath``.
        It only proves each opaque reference is an inbound binding for a slot the
        Plugin manifest declares for this Event type, and that every required
        slot is covered. Without a Store the references cannot be resolved, so
        the composition fails closed instead of trusting an opaque string.
        """
        declared_input = {
            slot.slot: slot for slot in self._contract.input_slots(event_type)
        }
        required = tuple(
            slot.slot for slot in declared_input.values() if slot.required
        )
        refs = event.artifact_refs
        if not refs:
            if required:
                _fail(
                    AgentHostCode.INPUT_ARTIFACT_MISSING,
                    "a required input artifact slot has no Host-staged artifact",
                    details={"eventType": event_type, "slots": list(required)},
                )
            return
        store = self._artifact_store
        if store is None:
            _fail(
                AgentHostCode.INPUT_ARTIFACT_UNSUPPORTED,
                "this Host has no ArtifactStore to resolve ingress artifact references",
                details={"eventType": event_type},
            )
        declared_output = {
            slot.slot: slot for slot in self._contract.output_slots(event_type)
        }
        seen: set[str] = set()
        for ref in refs:
            binding = store.binding(ref)
            if binding is None:
                _fail(
                    AgentHostCode.INPUT_ARTIFACT_INVALID,
                    "an ingress artifact reference is unknown to the ArtifactStore",
                    details={"eventType": event_type},
                )
            if binding.direction is not ArtifactDirection.INPUT:
                _fail(
                    AgentHostCode.INPUT_ARTIFACT_INVALID,
                    "an ingress artifact reference is not an inbound artifact",
                    details={"eventType": event_type, "slot": binding.slot},
                )
            slot = declared_input.get(binding.slot)
            if slot is None:
                if binding.slot in declared_output:
                    _fail(
                        AgentHostCode.INPUT_ARTIFACT_INVALID,
                        "an ingress artifact reference has the wrong direction for this slot",
                        details={"eventType": event_type, "slot": binding.slot},
                    )
                _fail(
                    AgentHostCode.INPUT_ARTIFACT_INVALID,
                    "an ingress artifact reference names a slot this Event does not declare",
                    details={"eventType": event_type, "slot": binding.slot},
                )
            if binding.media_type != slot.media_type:
                _fail(
                    AgentHostCode.INPUT_ARTIFACT_INVALID,
                    "an ingress artifact reference has the wrong media type",
                    details={"eventType": event_type, "slot": binding.slot},
                )
            if binding.slot in seen:
                _fail(
                    AgentHostCode.INPUT_ARTIFACT_INVALID,
                    "two ingress artifact references cover the same slot",
                    details={"eventType": event_type, "slot": binding.slot},
                )
            seen.add(binding.slot)
        missing = [slot for slot in required if slot not in seen]
        if missing:
            _fail(
                AgentHostCode.INPUT_ARTIFACT_MISSING,
                "a required input artifact slot has no Host-staged artifact",
                details={"eventType": event_type, "slots": missing},
            )

    def _check_response_channel(self, event_type: str, event: Event) -> None:
        if event_type not in self._contract.responses:
            return
        channel = event.response_channel_id
        if type(channel) is not str or not channel.strip():
            _fail(
                AgentHostCode.RESPONSE_CHANNEL_MISSING,
                "a delivery obligation requires a response channel",
                details={"eventType": event_type},
            )

    def _assurance_for(self, skill_id: str, resolution: ResolutionOutcome) -> ValidatedAssurance:
        if resolution.catalog_generation != self._generation.generation:
            _fail(
                AgentHostCode.CATALOG_GENERATION_CHANGED,
                "the Catalog generation changed after this Host was composed",
                details={
                    "boundGeneration": resolution.catalog_generation,
                    "hostGeneration": self._generation.generation,
                },
            )
        try:
            assurance = self._catalog.assurance(
                skill_id, generation=self._generation
            )
        except CatalogError as exc:
            _fail(
                AgentHostCode.ASSURANCE_UNAVAILABLE,
                "the selected Skill has no validated Assurance",
                details={"skillId": skill_id, "reason": exc.code},
            )
        except Exception as exc:  # noqa: BLE001
            _fail(
                AgentHostCode.ASSURANCE_UNAVAILABLE,
                "the selected Skill Assurance cannot be read",
                details={"skillId": skill_id, "reason": type(exc).__name__},
            )
        if type(assurance) is not ValidatedAssurance:
            _internal(
                AgentHostCode.ASSURANCE_UNAVAILABLE,
                "the Catalog returned an unusable Assurance",
            )
        return assurance

    def _procedure_for(
        self, skill: SkillImportCandidate, assurance: ValidatedAssurance
    ) -> object:
        try:
            document = self._procedures.procedure_document(skill.skill_id)
        except AgentHostError:
            raise
        except Exception as exc:  # noqa: BLE001
            _fail(
                AgentHostCode.PROCEDURE_UNAVAILABLE,
                "the compiled Procedure is unavailable",
                details={"skillId": skill.skill_id, "reason": type(exc).__name__},
            )
        try:
            parse_procedure(document)
        except ProcedureRunnerError as exc:
            _fail(
                AgentHostCode.PROCEDURE_UNAVAILABLE,
                "the compiled Procedure is not a valid /2 procedure",
                details={"skillId": skill.skill_id, "reason": exc.code},
            )
        return document

    def _plan_for(
        self,
        *,
        event: Event,
        envelope: EventEnvelope,
        resolution: ResolutionOutcome,
        assurance: ValidatedAssurance,
        procedure_document: object,
    ) -> RunPlan:
        try:
            plan = self._policy.plan(
                event=event,
                envelope=envelope,
                resolution=resolution,
                assurance=assurance,
                procedure_document=procedure_document,
            )
        except AgentHostError:
            raise
        except Exception as exc:  # noqa: BLE001
            _fail(
                AgentHostCode.RUN_PLAN_INVALID,
                "the deployment could not plan this Run",
                details={"reason": type(exc).__name__},
            )
        if type(plan) is not RunPlan:
            _internal(
                AgentHostCode.RUN_PLAN_INVALID,
                "the deployment returned an unusable Run plan",
            )
        if type(plan.owner_context) is not DemoOwnerContext:
            _fail(
                AgentHostCode.RUN_PLAN_INVALID,
                "the Run plan carries no verified Owner context",
            )
        if not callable(getattr(plan.predicates, "evaluate", None)):
            _fail(
                AgentHostCode.RUN_PLAN_INVALID,
                "the Run plan carries no predicate evaluator",
            )
        if type(plan.owner_evidence) is DemoOwnerEvidenceSource:
            _fail(
                AgentHostCode.OWNER_EVIDENCE_SCRIPTED,
                "the product path refuses scripted Owner evidence",
            )
        if not callable(getattr(plan.owner_evidence, "fetch", None)):
            _fail(
                AgentHostCode.RUN_PLAN_INVALID,
                "the Run plan carries no authoritative Owner evidence port",
            )
        if plan.bindings is not None and type(plan.bindings) is not RuntimeBindingsPackage:
            _fail(
                AgentHostCode.RUN_PLAN_INVALID,
                "the Run plan carries an unusable Provider bindings package",
            )
        if not isinstance(plan.run_context, Mapping):
            _fail(
                AgentHostCode.RUN_PLAN_INVALID,
                "the Run plan Run Context must be a mapping",
            )
        max_actions = plan.max_actions
        if max_actions is not None and (
            type(max_actions) is not int or max_actions < 0
        ):
            _fail(
                AgentHostCode.RUN_PLAN_INVALID,
                "max_actions must be a non-negative integer or None",
            )
        return plan

    def _execute(
        self,
        *,
        event: Event,
        envelope: EventEnvelope,
        resolution: ResolutionOutcome,
        run: ResolverRun,
        skill: SkillImportCandidate,
    ) -> tuple[HostExecution, AgentHostError | None]:
        assurance = self._assurance_for(skill.skill_id, resolution)
        digest = assurance_digest(assurance)
        if run.assurance_digest != digest:
            _fail(
                AgentHostCode.ASSURANCE_MISMATCH,
                "the bound Run does not pin the selected Skill Assurance",
                details={"runId": run.run_id, "skillId": skill.skill_id},
            )
        procedure_document = self._procedure_for(skill, assurance)
        plan = self._plan_for(
            event=event,
            envelope=envelope,
            resolution=resolution,
            assurance=assurance,
            procedure_document=procedure_document,
        )
        # Host-owned READ material (gap 1): resolved from this Event's verified
        # inbound artifact refs through the one ArtifactStore. The port is handed
        # to the Runner, which asks it once per observation stage; [] is the
        # default ("no private material") and keeps every existing demo unchanged.
        observation_materials: HostObservationMaterials | None = None
        if self._observation_material_bindings:
            if self._artifact_store is None:  # pragma: no cover - ctor refuses
                _fail(
                    AgentHostCode.OBSERVATION_MATERIAL_UNAVAILABLE,
                    "Host observation material requires the one Host ArtifactStore",
                )
            observation_materials = HostObservationMaterials(
                store=self._artifact_store,
                artifact_refs=event.artifact_refs,
                bindings=self._observation_material_bindings,
            )

        try:
            composition = assemble_demo_path_from_run(
                boundary=self._boundary,
                run=run,
                assurance=assurance,
                procedure_document=procedure_document,
                owner_context=plan.owner_context,
                predicates=plan.predicates,
                max_actions=plan.max_actions,
                journal=self._journal,
                invocation_ids=self._invocation_ids,
                owner_evidence=plan.owner_evidence,
                bindings=plan.bindings,
                observation_materials=observation_materials,
                mutation_identity=self._mutation_identity,
            )
        except DemoCompositionError as exc:
            _fail(
                AgentHostCode.RUN_ASSEMBLY_REJECTED,
                "the Run could not be assembled from the existing components",
                details={"code": exc.code, **dict(exc.details)},
            )
        except ProcedureRunnerError as exc:
            _fail(
                AgentHostCode.RUN_ASSEMBLY_REJECTED,
                "the Run assembly rejected the Procedure",
                details={"code": exc.code},
            )
        except AgentHostError:
            raise
        except Exception as exc:  # noqa: BLE001
            _internal(
                AgentHostCode.RUN_ASSEMBLY_REJECTED,
                "the Run assembly failed unexpectedly",
                details={"reason": type(exc).__name__},
            )

        runner = composition.runner
        try:
            bound_inputs = runner.bind_inputs(dict(plan.run_context))
        except ProcedureRunnerError as exc:
            _fail(
                AgentHostCode.RUN_INPUT_UNBOUND,
                "a declared Procedure input has no Run Context value",
                details={"code": exc.code},
            )
        cursor = runner.initial_cursor()
        terminal = self._drive(runner, cursor, bound_inputs)
        if terminal.status == RunnerStatus.WAITING:
            # The Run parked at a MUTATION whose Owner frame awaits an external
            # SBI continuation. It is not terminal: keep the same Run, its cursor
            # and the journaled original invocation, and wait in the Host's
            # bounded waiting index for the continuation.
            parked_mutation = terminal.cursor.parked
            if type(parked_mutation) is not ParkedMutation:  # pragma: no cover
                _internal(
                    AgentHostCode.RUN_NOT_TERMINAL,
                    "a WAITING Run carries no parked mutation",
                )
            host_result = HostResult(
                run=Run(run_id=run.run_id, event_id=event.event_id),
                proposal=ModelProposal(
                    kind=AgentHostResultKind.WAITING,
                    payload={
                        "runId": run.run_id,
                        "status": AgentHostRunStatus.WAITING,
                        "code": terminal.code,
                    },
                ),
            )
            parked = _ParkedExecution(
                event=event,
                envelope=envelope,
                run=run,
                resolution=resolution,
                skill=skill,
                assurance=assurance,
                procedure_document=procedure_document,
                composition=composition,
                runner=runner,
                cursor=terminal.cursor,
                bound_inputs=bound_inputs,
                owner_evidence=plan.owner_evidence,
                parked=parked_mutation,
            )
            return (
                HostExecution(
                    event_id=event.event_id,
                    run=run,
                    resolution=resolution,
                    terminal=terminal,
                    status=AgentHostRunStatus.WAITING,
                    code=terminal.code,
                    host_result=host_result,
                    response=None,
                    parked=parked,
                ),
                None,
            )
        status, code = self._classify_terminal(terminal)
        host_result = HostResult(
            run=Run(run_id=run.run_id, event_id=event.event_id),
            proposal=ModelProposal(
                kind=_RESULT_KIND_BY_STATUS[status],
                payload={
                    "runId": run.run_id,
                    "status": status,
                    "code": code,
                },
            ),
        )
        execution = RunExecution(
            run=run,
            assurance=assurance,
            procedure_document=procedure_document,
            terminal=terminal,
            cursor=terminal.cursor,
            status=status,
            code=code,
        )
        response: PendingDelivery | None = None
        response_error: AgentHostError | None = None
        if status == AgentHostRunStatus.SUCCEEDED:
            try:
                response = self._response_for(event=event, execution=execution)
            except AgentHostError as exc:
                # The Run is terminal but its response obligation is unusable: the
                # ingress remains rejected and no incomplete delivery is emitted.
                response_error = exc
        return (
            HostExecution(
                event_id=event.event_id,
                run=run,
                resolution=resolution,
                terminal=terminal,
                status=status,
                code=code,
                host_result=host_result,
                response=response,
            ),
            response_error,
        )

    def _drive(
        self,
        runner: ProcedureRunner,
        cursor: RunnerCursor,
        bound_inputs: Mapping[str, Any],
    ) -> RunnerOutcome:
        terminal_statuses = (
            RunnerStatus.WAITING,
            RunnerStatus.GOAL_PASS,
            RunnerStatus.FAILED,
            RunnerStatus.REJECTED,
        )
        step: RunnerOutcome | None = None
        for _ in range(_MAX_TERMINAL_STEPS):
            try:
                step = runner.advance(cursor, bound_inputs=bound_inputs)
            except ProcedureRunnerError as exc:
                _internal(
                    AgentHostCode.RUN_EXECUTION_FAILED,
                    "the Procedure Runner rejected the Run",
                    details={"code": exc.code},
                )
            except Exception as exc:  # noqa: BLE001
                _internal(
                    AgentHostCode.RUN_EXECUTION_FAILED,
                    "the Procedure Runner failed unexpectedly",
                    details={"reason": type(exc).__name__},
                )
            if step.status in terminal_statuses:
                return step
            if step.status != RunnerStatus.ADVANCED:
                _fail(
                    AgentHostCode.RUN_NOT_TERMINAL,
                    "the Procedure Runner did not reach a terminal",
                    details={"status": step.status, "code": step.code},
                )
            cursor = step.cursor
        _fail(
            AgentHostCode.RUN_NOT_TERMINAL,
            "the Procedure Runner exceeded the terminal step bound",
            details={"steps": _MAX_TERMINAL_STEPS},
        )

    def _classify_terminal(self, terminal: RunnerOutcome) -> tuple[str, str]:
        stage = terminal.stage
        if terminal.status == RunnerStatus.WAITING:
            # WAITING is not a terminal: the caller must park the Run and record a
            # waiting entry. Reaching the terminal classifier is a composition bug.
            _fail(
                AgentHostCode.RUN_NOT_TERMINAL,
                "a WAITING Run cannot be classified as a terminal",
                details={"code": terminal.code},
            )
        if stage is not None and stage.unknown:
            # MUTATION_UNKNOWN / predicate UNKNOWN: never a pass and never a
            # failure claim either. Fail closed and leave recovery to Reconcile.
            _fail(
                AgentHostCode.RUN_OUTCOME_UNKNOWN,
                "the Run stopped on an UNKNOWN outcome",
                details={"code": terminal.code},
            )
        if terminal.status == RunnerStatus.GOAL_PASS:
            if stage is not None and not stage.passed:
                _fail(
                    AgentHostCode.RUN_TERMINAL_INVALID,
                    "a GOAL_PASS terminal did not record a passed stage",
                    details={"code": terminal.code},
                )
            return AgentHostRunStatus.SUCCEEDED, terminal.code
        if terminal.status == RunnerStatus.FAILED:
            return AgentHostRunStatus.FAILED, terminal.code
        if terminal.status == RunnerStatus.REJECTED:
            return AgentHostRunStatus.REJECTED, terminal.code
        _fail(
            AgentHostCode.RUN_NOT_TERMINAL,
            "the Run ended without a classified terminal",
            details={"status": terminal.status},
        )

    def _response_for(
        self, *, event: Event, execution: RunExecution
    ) -> PendingDelivery | None:
        binding = self._contract.responses.get(event.event_type)
        if binding is None:
            # The package declares no delivery response for this Event type:
            # there is nothing to send and nothing to invent.
            return None
        try:
            response = self._policy.response_for(execution=execution)
        except AgentHostError:
            raise
        except Exception as exc:  # noqa: BLE001
            _fail(
                AgentHostCode.RESPONSE_INVALID,
                "the deployment could not project a response",
                details={"reason": type(exc).__name__},
            )
        if response is None:
            _fail(
                AgentHostCode.RESPONSE_UNAVAILABLE,
                "the delivery contract declares a response but none was projected",
                details={"eventType": event.event_type, "runId": execution.run.run_id},
            )
        if type(response) is not RunResponse:
            _internal(
                AgentHostCode.RESPONSE_INVALID,
                "the deployment returned an unusable response",
            )
        self._validate_response(binding, response, event.event_type)
        channel = event.response_channel_id
        assert isinstance(channel, str)
        return PendingDelivery(
            response_obligation_id=uuid.uuid4().hex,
            response_channel_id=channel,
            event_type=event.event_type,
            run_id=execution.run.run_id,
            status_code=response.status_code,
            body=response.body,
            headers=MappingProxyType(dict(response.headers)),
            artifacts=tuple(response.artifacts),
            delivery_id=uuid.uuid4().hex,
        )

    def _validate_response(
        self,
        binding: ResponseBinding,
        response: RunResponse,
        event_type: str,
    ) -> None:
        status_code = response.status_code
        if (
            type(status_code) is not int
            or isinstance(status_code, bool)
            or not 100 <= status_code <= 599
        ):
            _fail(
                AgentHostCode.RESPONSE_INVALID,
                "the response status code is not an HTTP status",
                details={"eventType": event_type},
            )
        if not isinstance(response.headers, Mapping):
            _fail(
                AgentHostCode.RESPONSE_INVALID,
                "the response headers must be a mapping",
            )
        for key, value in response.headers.items():
            if type(key) is not str or type(value) is not str:
                _fail(
                    AgentHostCode.RESPONSE_INVALID,
                    "the response headers must map strings to strings",
                )
            # P2-12: the headers are forwarded to the Plugin, which writes them
            # onto the wire. CR/LF/NUL in a value would let the deployment policy
            # double smuggle extra header lines (or truncate the value) through
            # what the Host validated as one header.
            if "\r" in value or "\n" in value or "\x00" in value:
                _fail(
                    AgentHostCode.RESPONSE_INVALID,
                    "a response header value contains a CR, LF or NUL character",
                    details={"eventType": event_type, "header": key},
                )
        try:
            valid_body = is_json_value(response.body)
        except Exception:  # noqa: BLE001
            valid_body = False
        if not valid_body:
            _fail(
                AgentHostCode.RESPONSE_BODY_INVALID,
                "the response body is not a JSON value",
                details={"eventType": event_type},
            )
        errors = validate_instance(binding.response_schema, response.body)
        if errors:
            _fail(
                AgentHostCode.RESPONSE_BODY_INVALID,
                "the response body does not match the delivery response schema",
                details={"eventType": event_type, "path": errors[0]},
            )

        if type(response.artifacts) is not tuple:
            _fail(
                AgentHostCode.RESPONSE_INVALID,
                "the response artifacts must be a tuple",
            )
        limits = (
            self._artifact_store.limits
            if self._artifact_store is not None
            else ArtifactLimits()
        )
        if len(response.artifacts) > limits.max_attachments:
            _fail(
                AgentHostCode.RESPONSE_INVALID,
                "the response artifact count exceeds maxAttachments",
                details={"eventType": event_type},
            )
        declared = {slot.slot: slot for slot in binding.output_artifacts}
        produced: set[str] = set()
        content_ids: set[str] = set()
        aggregate = 0
        for artifact in response.artifacts:
            if type(artifact) is not ResponseArtifact:
                _fail(
                    AgentHostCode.RESPONSE_INVALID,
                    "the response artifact is not a ResponseArtifact",
                )
            content_id = artifact.content_id
            if content_id is not None:
                if (
                    type(content_id) is not str
                    or not content_id
                    or len(content_id) > _MAX_CONTENT_ID_LENGTH
                    or _CONTENT_ID_TOKEN_RE.match(content_id) is None
                ):
                    _fail(
                        AgentHostCode.RESPONSE_ARTIFACT_CONTENT_ID_INVALID,
                        "the response artifact Content-ID is not an RFC 2045 token",
                        details={"eventType": event_type, "slot": artifact.slot},
                    )
                if content_id in content_ids:
                    _fail(
                        AgentHostCode.RESPONSE_ARTIFACT_CONTENT_ID_DUPLICATE,
                        "two response artifacts carry the same Content-ID",
                        details={"eventType": event_type, "contentId": content_id},
                    )
                content_ids.add(content_id)
            slot = declared.get(artifact.slot)
            if slot is None:
                _fail(
                    AgentHostCode.RESPONSE_ARTIFACT_UNDECLARED,
                    "the response carries an undeclared artifact slot",
                    details={"eventType": event_type, "slot": artifact.slot},
                )
            if artifact.media_type != slot.media_type:
                _fail(
                    AgentHostCode.RESPONSE_INVALID,
                    "the response artifact media type disagrees with the manifest",
                    details={"eventType": event_type, "slot": artifact.slot},
                )
            if type(artifact.data) is not bytes or not artifact.data:
                _fail(
                    AgentHostCode.RESPONSE_INVALID,
                    "the response artifact carries no bytes",
                    details={"eventType": event_type, "slot": artifact.slot},
                )
            if len(artifact.data) > limits.max_artifact_bytes:
                _fail(
                    AgentHostCode.RESPONSE_INVALID,
                    "the response artifact exceeds maxArtifactBytes",
                    details={"eventType": event_type, "slot": artifact.slot},
                )
            aggregate += len(artifact.data)
            if aggregate > limits.max_aggregate_bytes:
                _fail(
                    AgentHostCode.RESPONSE_INVALID,
                    "the response artifacts exceed maxAggregateBytes",
                    details={"eventType": event_type},
                )
            if artifact.slot in produced:
                _fail(
                    AgentHostCode.RESPONSE_INVALID,
                    "the response carries a duplicate artifact slot",
                    details={"eventType": event_type, "slot": artifact.slot},
                )
            produced.add(artifact.slot)
        missing = tuple(
            slot.slot
            for slot in binding.output_artifacts
            if slot.required and slot.slot not in produced
        )
        if missing:
            _fail(
                AgentHostCode.RESPONSE_ARTIFACT_MISSING,
                "a required response artifact slot was not produced",
                details={"eventType": event_type, "slots": list(missing)},
            )


_RESULT_KIND_BY_STATUS: Mapping[str, str] = MappingProxyType(
    {
        AgentHostRunStatus.SUCCEEDED: AgentHostResultKind.SUCCEEDED,
        AgentHostRunStatus.FAILED: AgentHostResultKind.FAILED,
        AgentHostRunStatus.REJECTED: AgentHostResultKind.REJECTED,
    }
)


class _NotDeclaredQualifier:
    """Diagnostic-only qualifier; never the product configuration."""

    __slots__ = ()

    def qualify(
        self, candidate: SkillImportCandidate, event: EventEnvelope
    ) -> SchemaQualification:
        del candidate, event
        return SchemaQualification(SchemaQualificationKind.NOT_DECLARED)
