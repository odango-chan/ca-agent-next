"""Host-owned observation material for READ stages (SR-010 / issue #94, M2).

A READ Capability may require a **Host-private** input that a Skill/Plugin payload
must never carry itself: the formal establish Procedure's ``decode_n1``
observation needs the Host-owned N1 bytes (the Provider binding takes them through
a private ``n1_sm``/``n1Message`` artifact slot, not through the public argument
object). The Plugin Event already imported those bytes into the one Host
:class:`~ca_agent_next.artifacts.ArtifactStore` and carries only opaque Host-owned
``artifactRef`` values, so the Host can resolve them *through the store*.

This module adds the generic seam that was missing:

* :class:`ObservationMaterialBinding` — business-agnostic deployment data that
  maps a READ Capability's private Provider artifact slot to an ingress artifact
  slot (for example ``n1Message`` ← ``n1.request``). It contains no
  Create/5GSM/Update knowledge;
* :class:`ObservationMaterialSource` — the injected port the Procedure Runner
  asks, once per READ stage, for the materials that stage needs;
* :class:`HostObservationMaterials` — the Host-owned implementation: it reads the
  bytes from the Event's verified inbound artifact bindings **only through the
  ArtifactStore** (never a Plugin path) and returns them as
  :class:`~ca_agent_next.artifacts.ArtifactInput` values;
* :class:`NoObservationMaterials` — the "none" default, so every existing Demo /
  test composition keeps its exact behaviour (an empty material set is passed
  through as "no private material").

Fail closed: a declared **required** material whose source artifact is absent, a
direction/media-type mismatch, or an unreadable reference raises
:class:`ObservationMaterialError` with a stable code. The Runner turns that into a
rejection *before* any dispatch, so a missing Host material can never be
fabricated into a Provider call.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Protocol

from ..artifacts import (
    ArtifactDirection,
    ArtifactError,
    ArtifactInput,
    ArtifactStore,
)

__all__ = [
    "ObservationMaterialBinding",
    "ObservationMaterialCode",
    "ObservationMaterialError",
    "ObservationMaterialSource",
    "HostObservationMaterials",
    "NoObservationMaterials",
    "validate_observation_material_bindings",
]


class ObservationMaterialCode:
    """Stable fail-closed diagnostics of the Host observation-material seam."""

    MISSING = "OBSERVATION_MATERIAL_MISSING"
    INVALID = "OBSERVATION_MATERIAL_INVALID"


class ObservationMaterialError(ValueError):
    """A declared observation material cannot be resolved or is unusable."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.details = dict(details or {})
        super().__init__(f"{code}: {message}")


def _non_blank(value: object) -> bool:
    return isinstance(value, str) and value.strip() != ""


@dataclass(frozen=True)
class ObservationMaterialBinding:
    """One Host-owned material mapping for a READ Capability.

    ``source_slot`` is the ingress artifact slot the Event carries (verified and
    imported by the Plugin Manager); ``slot`` is the Provider binding's private
    input artifact slot the bytes must be published under; ``media_type`` is the
    single media type both sides must agree on. Data only — no business logic.
    """

    source_slot: str
    slot: str
    media_type: str
    required: bool = True


def validate_observation_material_bindings(
    bindings: Mapping[str, Sequence[ObservationMaterialBinding]] | None,
) -> Mapping[str, tuple[ObservationMaterialBinding, ...]]:
    """Validate the deployment declaration and freeze it.

    Closed: every Capability key and every slot/media-type field must be a
    non-empty string, ``required`` must be a boolean, and one Capability may not
    declare the same Provider slot twice. A malformed declaration is a deployment
    error (``ValueError`` at Host construction), never a silent drop.
    """
    if bindings is None:
        return MappingProxyType({})
    if not isinstance(bindings, Mapping):
        raise ValueError("observation material bindings must be a mapping")
    normalized: dict[str, tuple[ObservationMaterialBinding, ...]] = {}
    for capability_id, declared in bindings.items():
        if not _non_blank(capability_id):
            raise ValueError(
                "observation material bindings require non-empty Capability IDs"
            )
        if isinstance(declared, ObservationMaterialBinding):
            entries = (declared,)
        elif isinstance(declared, Sequence) and not isinstance(declared, (str, bytes)):
            entries = tuple(declared)
        else:
            raise ValueError(
                "observation material bindings must be a sequence of "
                "ObservationMaterialBinding values"
            )
        if not entries:
            raise ValueError(
                "an observation material binding list must not be empty"
            )
        seen: set[str] = set()
        for entry in entries:
            if type(entry) is not ObservationMaterialBinding:
                raise ValueError(
                    "observation material bindings must be "
                    "ObservationMaterialBinding values"
                )
            for name, value in (
                ("sourceSlot", entry.source_slot),
                ("slot", entry.slot),
                ("mediaType", entry.media_type),
            ):
                if not _non_blank(value):
                    raise ValueError(
                        f"observation material binding {name} must be a "
                        "non-empty string"
                    )
            if type(entry.required) is not bool:
                raise ValueError(
                    "observation material binding required must be a boolean"
                )
            if entry.slot in seen:
                raise ValueError(
                    "one Capability may not declare the same observation "
                    "artifact slot twice"
                )
            seen.add(entry.slot)
        normalized[capability_id] = tuple(entries)
    return MappingProxyType(normalized)


class ObservationMaterialSource(Protocol):
    """Port: materials needed by one READ stage, keyed by Provider slot.

    The Runner calls this with the stage facts only. The implementation decides
    from Host-owned data (deployment bindings + the Event's verified inbound
    artifact references); the Skill, the Plugin payload and the model never supply
    bytes or paths.
    """

    def materials_for(
        self,
        *,
        capability_id: str,
        run_id: str,
        skill_id: str,
        node_id: str,
        stage: str,
        catalog_generation: int,
        correlation_id: str,
    ) -> Mapping[str, ArtifactInput]:
        ...


class NoObservationMaterials:
    """The "none" default: no Capability receives private READ material."""

    __slots__ = ()

    def materials_for(
        self,
        *,
        capability_id: str,
        run_id: str,
        skill_id: str,
        node_id: str,
        stage: str,
        catalog_generation: int,
        correlation_id: str,
    ) -> Mapping[str, ArtifactInput]:
        del capability_id, run_id, skill_id, node_id, stage
        del catalog_generation, correlation_id
        return MappingProxyType({})


class HostObservationMaterials:
    """Resolve READ materials from the Event's Host-owned artifact refs.

    The bytes are read exactly once, from the one Host ArtifactStore, using the
    verified inbound binding's own ``invocation_id``/``slot``. No staging path,
    Plugin path or Plugin-supplied reference is ever consulted.
    """

    __slots__ = ("_by_ref", "_bindings", "_refs", "_store")

    def __init__(
        self,
        *,
        store: ArtifactStore,
        artifact_refs: Iterable[str],
        bindings: Mapping[str, Sequence[ObservationMaterialBinding]],
    ) -> None:
        if type(store) is not ArtifactStore:
            raise ValueError(
                "Host observation materials require the one Host ArtifactStore"
            )
        self._store = store
        self._refs = tuple(artifact_refs)
        self._bindings = bindings
        self._by_ref: Mapping[str, Any] | None = None

    def _index(self) -> Mapping[str, Any]:
        if self._by_ref is not None:
            return self._by_ref
        by_slot: dict[str, Any] = {}
        for ref in self._refs:
            binding = self._store.binding(ref)
            if binding is None:
                raise ObservationMaterialError(
                    ObservationMaterialCode.INVALID,
                    "an ingress artifact reference is unknown to the ArtifactStore",
                    details={"artifactRef": ref},
                )
            if binding.direction is not ArtifactDirection.INPUT:
                raise ObservationMaterialError(
                    ObservationMaterialCode.INVALID,
                    "an ingress observation material reference is not inbound",
                    details={"slot": binding.slot, "direction": binding.direction.value},
                )
            if binding.slot in by_slot:
                raise ObservationMaterialError(
                    ObservationMaterialCode.INVALID,
                    "an ingress Event carries more than one artifact for a slot",
                    details={"slot": binding.slot},
                )
            by_slot[binding.slot] = (binding, ref)
        self._by_ref = MappingProxyType(by_slot)
        return self._by_ref

    def materials_for(
        self,
        *,
        capability_id: str,
        run_id: str,
        skill_id: str,
        node_id: str,
        stage: str,
        catalog_generation: int,
        correlation_id: str,
    ) -> Mapping[str, ArtifactInput]:
        del run_id, skill_id, node_id, stage, catalog_generation, correlation_id
        declared = self._bindings.get(capability_id, ())
        if not declared:
            return MappingProxyType({})
        by_slot = self._index()
        materials: dict[str, ArtifactInput] = {}
        for spec in declared:
            item = by_slot.get(spec.source_slot)
            if item is None:
                if spec.required:
                    raise ObservationMaterialError(
                        ObservationMaterialCode.MISSING,
                        "a required Host observation material is not present on "
                        "this Event",
                        details={
                            "capabilityId": capability_id,
                            "sourceSlot": spec.source_slot,
                            "slot": spec.slot,
                        },
                    )
                continue
            binding, ref = item
            if binding.media_type != spec.media_type:
                raise ObservationMaterialError(
                    ObservationMaterialCode.INVALID,
                    "the Host observation material media type does not match the "
                    "declared binding",
                    details={
                        "capabilityId": capability_id,
                        "slot": spec.slot,
                        "expected": spec.media_type,
                        "actual": binding.media_type,
                    },
                )
            try:
                data = self._store.read_input(
                    ref,
                    invocation_id=binding.invocation_id,
                    slot=binding.slot,
                )
            except ArtifactError as exc:
                raise ObservationMaterialError(
                    ObservationMaterialCode.INVALID,
                    "the Host observation material could not be read from the "
                    "ArtifactStore",
                    details={"capabilityId": capability_id, "reason": exc.code},
                ) from None
            materials[spec.slot] = ArtifactInput(
                slot=spec.slot,
                media_type=spec.media_type,
                data=data,
                source_artifact_ref=ref,
            )
        return MappingProxyType(materials)
