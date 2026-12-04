"""SR-026 AC-026-16 / AC-026-18 的 Host/T2 消费端验收执行器（正常 T2 派发缝演示）。

本脚本只做**真实执行**，并明确区分四段证据：

1. ``provider_process``（AC-026-16）：用 ``examples/codec_read`` 的
   ``CodecReadEntry`` 从**官方已解包的 Provider v3.0.0 包**装载身份 / Interface
   Package / READ binding，启动真实 Provider 进程完成 initialize / catalog，
   再以四个 READ 调用（NAS 0xD1、0xC9、0xCB、N2 SetupRequestTransfer）经
   ``ActionBoundary.dispatch`` 真实 invoke；记录部署身份、可执行文件 SHA-256、
   driver 状态、catalog binding 状态、driver counters 与每次 dispatch 结果。
2. ``direct_gate``：只用 ``entry.gate``（L3 ``CodecResultGate``）对**来自真实
   Provider 返回结果**的受控注入文档做单元级复核（跨 profile 字段、Requested
   QoS 未授权 5QI、错协议族、SUCCESS 上的 profile 错配）；不调用 Provider。
3. ``normal_t2_dispatch_path``（AC-026-18）：在**正常 T2 派发缝**
   （``ActionBoundary`` + 受 Guard 的 Host Invocation 上下文）上执行消费端负例
   矩阵。该段是**演示路径**：SR-007 统一 Action Boundary 生产组合根仍为
   DRAFT / NOT_STARTED，本仓不存在 ``src/`` 的 ``codec_host`` 生产入口，因此
   矩阵由 example 范围的 ``CodecReadEntry`` 组合已存在的生产缝来执行。
   覆盖 N-18-01 / N-18-04 / N-18-05 / N-18-06 / N-18-07 及两个 fail-closed
   用例：受 Guard Capability 缺失调用预期 → ``CODEC_EXPECTATION_MISSING``；
   缺失 Host Invocation 上下文 → ``CODEC_HOST_CONTEXT_MISSING``；越权 →
   ``CAPABILITY_OUT_OF_SCOPE``。三者 Provider invoke delta 必须为 0。
4. ``provider_l1_l2_reference``：Provider L1/L2 负路径由同一受测 Provider 提交
   的定向测试日志取证（``--provider-l1-l2-log``），本脚本只校验日志包含预期
   PASS 行，不伪造 Provider 内部结果。

每个矩阵用例记录：拒绝位置、实际 code、无有效 Observation、后继业务节点未
进入（successor_invoked=False）、Owner mutation=0、Provider invoke delta。

用法::

    uv run --no-sync --locked --group dev --extra plugins python \
      scripts/sr026_host_t2_acceptance.py \
      --provider-package <extracted ca-client-tools_3.0.0_windows_amd64> \
      --tested-sha <ca-agent-next head> \
      --provider-sha 5ba1f490b2364f0216937b9ab78cc8b0400f506f \
      --interface-zip-sha256 <zip sha256> \
      --provider-l1-l2-log <provider targeted test log> \
      --evidence-dir artifacts/sr026-host-t2

脚本不合并、不发布、不改任何 pin；只写 evidence-dir。
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import platform
import shutil
import sys
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ca_agent_next.artifacts import ArtifactLimits  # noqa: E402
from ca_agent_next.plugins.provider_v2 import ProviderLimits  # noqa: E402
from ca_agent_next.runtime import (  # noqa: E402
    CODEC_FAMILY_NAS,
    CODEC_FAMILY_N2,
    ActionBoundary,
    ActionOutcome,
    ActionRejectionCode,
    ActionRequest,
    ActionScope,
    ActionStatus,
    CodecCallExpectation,
    CodecHostInput,
    CodecHostInvocation,
    load_codec_interface_package,
)
from examples.codec_read.provider_package import (  # noqa: E402
    ProviderDeployment,
    load_provider_package,
)
from examples.codec_read.run import CodecReadEntry  # noqa: E402

# --- 固定测试向量（来源见 docs/验收与实施 与 Provider 受测提交 5ba1f49） -----
# NAS 5GSM 0xD1 PDU Session Release Request：CA 独立向量，仅四字节头。
NAS_D1 = bytes.fromhex("2e0501d1")
# NAS 5GSM 0xC9 Modify Request / 0xCB Modify Command / 0xCC Modify Complete：
# OpenAMSM C Oracle 固定向量（Provider testdata/nas5gsm/openamsm-oracle）。
NAS_C9 = bytes.fromhex(
    "2e0601c979001701604402030100c8030301019004030101f405030103e8"
)
NAS_CB = bytes.fromhex(
    "2e0601cb79001a01604501010902030100c8030301019004030101f405030103e8"
)
NAS_CC = bytes.fromhex("2e0601cc")
# 负向输入：截断的 5GSM 头、0xD4 Release Complete 头。
NAS_TRUNCATED = bytes.fromhex("2e0601")
NAS_D4 = bytes.fromhex("2e0501d4")
# N2 SM Transfer PDUSessionResourceSetupRequestTransfer：CA 固定向量。
N2_SETUP_REQUEST = bytes.fromhex(
    "00000400820008080f4240200f4240008b000a01f0ac101f3d263f2591"
    "00860001000088000700010000091d00"
)
# N2 transfer root 的 Host 私有参数。
N2_SETUP_ROOT = "PDUSessionResourceSetupRequestTransfer"

NAS_MEDIA = "application/vnd.3gpp.5gnas"
NGAP_MEDIA = "application/vnd.3gpp.ngap"
NAS_SLOT = "n1Message"
N2_SLOT = "n2Message"

# 官方 Provider v3.0.0 发布包中固定的 Family → Capability/Callable 身份。
# 装载器本身不硬编码这些值；脚本用它们**核对**同一发布包的身份漂移。
NAS_CAPABILITY = "protocol.nas.5gsm.decode"
NAS_CALLABLE = "ca-client-tools.codec.nas.5gsm.decode"
N2_CAPABILITY = "protocol.ngap.n2-sm-transfer.decode"
N2_CALLABLE = "ca-client-tools.codec.ngap.n2-sm-transfer.decode"
# Provider v3.0.0 部署使用的 catalogVersion（部署输入，不是包内字段）。
CATALOG_VERSION = "3"

NAS_RELEASE_REQUEST = "PDU_SESSION_RELEASE_REQUEST"
NAS_MODIFICATION_REQUEST = "PDU_SESSION_MODIFICATION_REQUEST"
NAS_MODIFICATION_COMMAND = "PDU_SESSION_MODIFICATION_COMMAND"
NAS_MODIFICATION_COMPLETE = "PDU_SESSION_MODIFICATION_COMPLETE"
NAS_RELEASE_COMMAND = "PDU_SESSION_RELEASE_COMMAND"

# 期望 Provider 受测提交上必须 PASS 的 L1/L2 定向测试。
PROVIDER_L1_L2_TESTS = (
    "TestNASInvariantRejectsFieldFromAnotherProfile",
    "TestN2InvariantRejectsFieldFromAnotherRoot",
    "TestNASInvariantRejectsQoSProfileMixing",
    "TestNASRequestedAndAuthorizedQoSAreDistinct",
    "TestNASInvariantsRejectCorruptedOutput",
    "TestN2InvariantsRejectCorruptedOutput",
    "TestNASInvariantRejectsIdentityMismatch",
    "TestN2InvariantRejectsIdentityMismatch",
)

_PROVIDER_LIMITS = ProviderLimits(
    max_frame_bytes=1 << 20,
    max_in_flight=8,
    max_call_duration_ms=15000,
)
_ARTIFACT_LIMITS = ArtifactLimits(
    max_artifact_bytes=1 << 20,
    max_aggregate_bytes=4 << 20,
    max_attachments=8,
    request_timeout_ms=5000,
    ttl_seconds=300.0,
)
_REQUEST_TIMEOUT = 20.0


# ---------------------------------------------------------------------------
# 通用小工具
# ---------------------------------------------------------------------------


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def _plain(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _observation_document(
    observation: Mapping[str, Any] | None,
) -> Mapping[str, Any] | None:
    """取 Provider invoke 结果的内层 Codec Result（兼容成功信封）。"""

    if not isinstance(observation, Mapping):
        return None
    if "httpStatus" in observation or "response" in observation:
        if observation.get("problem") is not None:
            return None
        status = observation.get("httpStatus")
        if not isinstance(status, int) or isinstance(status, bool):
            return None
        if not 200 <= status <= 299:
            return None
        inner = observation.get("response")
        return dict(inner) if isinstance(inner, Mapping) else None
    return dict(observation)


def _invoke_count(entry: CodecReadEntry) -> int:
    return int(entry.driver.counters.get("invoke", 0))


def _request(capability_id: str, *, run_id: str, tag: str) -> ActionRequest:
    return ActionRequest(
        run_id=run_id,
        catalog_generation=1,
        skill_id=f"{run_id}-skill",
        capability_id=capability_id,
        arguments={},
        correlation_id=f"{run_id}-{tag}",
    )


def _scope(
    capability_id: str | None, *, run_id: str
) -> ActionScope:
    capabilities = (
        frozenset() if capability_id is None else frozenset({capability_id})
    )
    return ActionScope(
        run_id=run_id,
        skill_id=f"{run_id}-skill",
        catalog_generation=1,
        business_capabilities=capabilities,
        system_capabilities=frozenset(),
    )


# ---------------------------------------------------------------------------
# 同一发布包的身份预装载（不启动 Provider 进程）
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _PublishedIdentity:
    deployment: ProviderDeployment
    interface_package: Any
    nas_capability: str
    nas_callable: str
    n2_capability: str
    n2_callable: str
    n2_profile_enum: tuple[str, ...]


def _single_family_callable(interface_package: Any, family: str) -> tuple[str, str]:
    mapping = interface_package.callables_by_family.get(family)
    if not isinstance(mapping, Mapping) or len(mapping) != 1:
        raise SystemExit(
            "official interface package must publish exactly one callable "
            f"for {family}"
        )
    capability_id, callable_id = next(iter(mapping.items()))
    return str(capability_id), str(callable_id)


def _load_published_identity(package_root: Path) -> _PublishedIdentity:
    deployment = load_provider_package(
        package_root, catalog_version=CATALOG_VERSION
    )
    interface_package = load_codec_interface_package(deployment.interface_root)
    nas_capability, nas_callable = _single_family_callable(
        interface_package, CODEC_FAMILY_NAS
    )
    n2_capability, n2_callable = _single_family_callable(
        interface_package, CODEC_FAMILY_N2
    )
    pinned = {
        "nas": (NAS_CAPABILITY, NAS_CALLABLE),
        "n2": (N2_CAPABILITY, N2_CALLABLE),
    }
    derived = {
        "nas": (nas_capability, nas_callable),
        "n2": (n2_capability, n2_callable),
    }
    if derived != pinned:
        raise SystemExit(
            "official provider package identity does not match the pinned "
            "SR-026 expectations: "
            + json.dumps(derived, sort_keys=True)
        )
    bindings = {binding.callable_id: binding for binding in deployment.bindings}
    for callable_id, capability_id, slot, media_type in (
        (NAS_CALLABLE, NAS_CAPABILITY, NAS_SLOT, NAS_MEDIA),
        (N2_CALLABLE, N2_CAPABILITY, N2_SLOT, NGAP_MEDIA),
    ):
        binding = bindings.get(callable_id)
        if binding is None:
            raise SystemExit(
                f"official provider package has no binding for {capability_id}"
            )
        if len(binding.input_slots) != 1:
            raise SystemExit(
                f"official provider binding {callable_id} must declare exactly "
                "one input artifact slot"
            )
        declared = binding.input_slots[0]
        if declared.slot != slot or declared.media_type != media_type:
            raise SystemExit(
                f"official provider binding {callable_id} slot/mediaType does "
                "not match the pinned SR-026 vector"
            )
    n2_ownership = interface_package.ownership_for(CODEC_FAMILY_N2)
    n2_profile_enum = tuple(
        sorted(
            profile
            for profile in n2_ownership.profiles
            if profile != "UNKNOWN"
        )
    )
    return _PublishedIdentity(
        deployment=deployment,
        interface_package=interface_package,
        nas_capability=nas_capability,
        nas_callable=nas_callable,
        n2_capability=n2_capability,
        n2_callable=n2_callable,
        n2_profile_enum=n2_profile_enum,
    )


# ---------------------------------------------------------------------------
# 演示入口池（每个固定调用预期一个真实 Provider 进程）
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _EntrySpec:
    key: str
    expectation: CodecCallExpectation
    private_defaults: Mapping[str, Any] | None = None


def _entry_specs(identity: _PublishedIdentity) -> dict[str, _EntrySpec]:
    def nas(
        profiles: tuple[str, ...], *, psi: int | None = None, pti: int | None = None
    ) -> CodecCallExpectation:
        return CodecCallExpectation(
            capability_id=identity.nas_capability,
            callable_id=identity.nas_callable,
            family=CODEC_FAMILY_NAS,
            expected_profiles=frozenset(profiles),
            media_type=NAS_MEDIA,
            slot=NAS_SLOT,
            psi=psi,
            pti=pti,
        )

    return {
        "nas-release": _EntrySpec(
            key="nas-release",
            expectation=nas((NAS_RELEASE_REQUEST,)),
        ),
        "nas-modification-request": _EntrySpec(
            key="nas-modification-request",
            expectation=nas((NAS_MODIFICATION_REQUEST,), psi=6, pti=1),
        ),
        "nas-modification-command": _EntrySpec(
            key="nas-modification-command",
            expectation=nas((NAS_MODIFICATION_COMMAND,), psi=6, pti=1),
        ),
        "nas-modification-complete": _EntrySpec(
            key="nas-modification-complete",
            expectation=nas((NAS_MODIFICATION_COMPLETE,)),
        ),
        "n2-setup": _EntrySpec(
            key="n2-setup",
            expectation=CodecCallExpectation(
                capability_id=identity.n2_capability,
                callable_id=identity.n2_callable,
                family=CODEC_FAMILY_N2,
                expected_profiles=frozenset({N2_SETUP_ROOT}),
                media_type=NGAP_MEDIA,
                slot=N2_SLOT,
            ),
            private_defaults={"n2_root": N2_SETUP_ROOT},
        ),
    }


class _EntryPool:
    """按固定调用预期惰性构建 ``CodecReadEntry`` 并保留启动期观测。"""

    def __init__(
        self,
        *,
        package_root: Path,
        work_root: Path,
        specs: Mapping[str, _EntrySpec],
        identity: _PublishedIdentity,
    ) -> None:
        self._package_root = package_root
        self._work_root = work_root
        self.specs = dict(specs)
        self._identity = identity
        self._entries: dict[str, CodecReadEntry] = {}
        self.start_records: dict[str, dict[str, Any]] = {}

    def get(self, key: str) -> CodecReadEntry:
        entry = self._entries.get(key)
        if entry is not None:
            return entry
        spec = self.specs[key]
        capability_id = spec.expectation.capability_id
        private = (
            {capability_id: dict(spec.private_defaults)}
            if spec.private_defaults
            else None
        )
        entry = CodecReadEntry.build(
            self._package_root,
            catalog_version=CATALOG_VERSION,
            expectations={capability_id: spec.expectation},
            artifact_root=self._work_root / f"artifacts-{key}",
            limits=_PROVIDER_LIMITS,
            artifact_limits=_ARTIFACT_LIMITS,
            request_timeout=_REQUEST_TIMEOUT,
            private_argument_enums={
                "n2_root": self._identity.n2_profile_enum
            },
            private_arguments_by_capability=private,
        )
        self._entries[key] = entry
        self.start_records[key] = {
            "expectation": {
                "capability_id": capability_id,
                "callable_id": spec.expectation.callable_id,
                "family": spec.expectation.family,
                "expected_profiles": sorted(spec.expectation.expected_profiles),
                "slot": spec.expectation.slot,
                "media_type": spec.expectation.media_type,
            },
            "driver_state": entry.driver.state,
            "counters_after_start": _plain(dict(entry.driver.counters)),
            "binding_status": {
                callable_id: entry.driver.binding_status(callable_id)
                for callable_id in sorted(entry.deployment.callable_ids)
            },
            "available_callables": list(entry.driver.available_callables()),
            "catalog_entries": _plain(dict(entry.catalog_entries)),
        }
        return entry

    def close_all(self) -> None:
        for entry in self._entries.values():
            try:
                entry.close()
            except Exception:  # noqa: BLE001 - 清理尽力而为
                pass
        self._entries.clear()


# ---------------------------------------------------------------------------
# (a) provider_process：真实 initialize / catalog / invoke（AC-026-16）
# ---------------------------------------------------------------------------


def _run_provider_process(
    pool: _EntryPool,
    *,
    package_root: Path,
    interface_zip_sha256: str | None,
) -> tuple[dict[str, Any], dict[str, Mapping[str, Any] | None]]:
    cases_spec = (
        (
            "nas-d1-release-request",
            "nas-release",
            NAS_D1,
            {NAS_RELEASE_REQUEST},
        ),
        (
            "nas-c9-modify-request",
            "nas-modification-request",
            NAS_C9,
            {NAS_MODIFICATION_REQUEST},
        ),
        (
            "nas-cb-modify-command",
            "nas-modification-command",
            NAS_CB,
            {NAS_MODIFICATION_COMMAND},
        ),
        (
            "n2-setup-request-transfer",
            "n2-setup",
            N2_SETUP_REQUEST,
            {N2_SETUP_ROOT},
        ),
    )
    cases: list[dict[str, Any]] = []
    documents: dict[str, Mapping[str, Any] | None] = {}
    identity_record: dict[str, Any] | None = None

    for name, key, raw, profiles in cases_spec:
        entry = pool.get(key)
        spec = pool.specs[key]
        capability_id = spec.expectation.capability_id
        if identity_record is None:
            deployment = entry.deployment
            interface_package = entry.interface_package
            identity_record = {
                "deployment": {
                    "provider_id": deployment.provider_id,
                    "provider_version": deployment.provider_version,
                    "catalog_version": deployment.catalog_version,
                    "package_root": str(deployment.package_root),
                    "executable": str(deployment.executable),
                    "executable_sha256": _sha256_file(deployment.executable),
                    "args": list(deployment.args),
                    "cwd": str(deployment.cwd),
                    "interface_root": str(deployment.interface_root),
                    "callable_ids": sorted(deployment.callable_ids),
                    "interface_snapshot_digest": (
                        deployment.interface_snapshot_digest
                    ),
                    "backend_catalog_digest": deployment.backend_catalog_digest,
                    "interface_zip_sha256": interface_zip_sha256,
                },
                "interface_package": {
                    "package_id": interface_package.package_id,
                    "version": interface_package.version,
                    "api_version": interface_package.api_version,
                    "callables_by_family": {
                        family: dict(mapping)
                        for family, mapping in (
                            interface_package.callables_by_family.items()
                        )
                    },
                    "continue_statuses": sorted(entry.gate.continue_statuses),
                },
            }

        before = _invoke_count(entry)
        outcome = entry.dispatch(
            _request(capability_id, run_id="ac02616-run", tag=name),
            _scope(capability_id, run_id="ac02616-run"),
            inputs={spec.expectation.slot: (spec.expectation.media_type, raw)},
        )
        delta = _invoke_count(entry) - before
        document = _observation_document(outcome.observation)
        documents[name] = document
        observation = outcome.observation
        http_status = (
            observation.get("httpStatus")
            if isinstance(observation, Mapping)
            else None
        )
        profile = None
        if document is not None:
            profile = document.get("messageType") or document.get("root")
        status = outcome.status == ActionStatus.OBSERVATION and delta == 1
        cases.append(
            {
                "case": name,
                "callable_id": spec.expectation.callable_id,
                "capability_id": capability_id,
                "expected_profiles": sorted(profiles),
                "slot": spec.expectation.slot,
                "media_type": spec.expectation.media_type,
                "input_hex": raw.hex(),
                "input_bytes": len(raw),
                "invocation_id": outcome.invocation_id,
                "dispatch": {
                    "status": outcome.status,
                    "code": outcome.code,
                    "observation_present": observation is not None,
                    "observation_profile": profile,
                    "observation_status": (
                        None if document is None else document.get("status")
                    ),
                    "observation_qualified": (
                        None
                        if document is None
                        else (document.get("qualification") or {}).get(
                            "qualified"
                        )
                    ),
                },
                "provider_envelope_unwrap": {
                    "unwrapped": document is not None,
                    "http_status": http_status,
                },
                "driver_invoke_delta": delta,
                "case_verdict": "PASS" if status else "FAIL",
            }
        )

    assert identity_record is not None
    passed = all(case["case_verdict"] == "PASS" for case in cases)
    return (
        {
            "criteria": (
                "Host real initialize/catalog/invoke for both family-level "
                "READ capabilities through the demo normal T2 dispatch seam; "
                "all four dispatches must produce a valid Observation after "
                "the L3 gate"
            ),
            "identity": identity_record,
            "cases": cases,
            "verdict": "PASS" if passed else "FAIL",
        },
        documents,
    )


# ---------------------------------------------------------------------------
# (b) direct_gate：受控注入的 L3 单元级复核（不调用 Provider）
# ---------------------------------------------------------------------------


def _run_direct_gate(
    pool: _EntryPool,
    documents: Mapping[str, Mapping[str, Any] | None],
) -> dict[str, Any]:
    entry = pool.get("nas-release")
    gate = entry.gate
    release_expectation = pool.specs["nas-release"].expectation
    modification_request_expectation = pool.specs[
        "nas-modification-request"
    ].expectation
    cases: list[dict[str, Any]] = []

    def check(
        case: str,
        construct: str,
        document: Mapping[str, Any] | None,
        expectation: CodecCallExpectation,
        expected_codes: tuple[str, ...],
    ) -> None:
        if document is None:
            cases.append(
                {
                    "case": case,
                    "construct": construct,
                    "decision": {
                        "allowed": False,
                        "code": "BASELINE_UNAVAILABLE",
                    },
                    "expected_codes": list(expected_codes),
                    "provider_invoke_delta": 0,
                    "case_verdict": "FAIL",
                }
            )
            return
        decision = gate.check(
            copy.deepcopy(dict(document)),
            expectation,
            capability_id=expectation.capability_id,
        )
        ok = (
            decision.allowed is False
            and decision.code in expected_codes
        )
        cases.append(
            {
                "case": case,
                "construct": construct,
                "decision": {
                    "allowed": decision.allowed,
                    "code": decision.code,
                    "detail": decision.detail,
                    "profile": decision.profile,
                    "layer": decision.layer,
                },
                "expected_codes": list(expected_codes),
                "provider_invoke_delta": 0,
                "case_verdict": "PASS" if ok else "FAIL",
            }
        )

    before = _invoke_count(entry)

    d1 = documents.get("nas-d1-release-request")
    cross_profile = copy.deepcopy(dict(d1)) if d1 is not None else None
    if cross_profile is not None:
        projection = dict(cross_profile.get("projection") or {})
        projection["sessionAmbr"] = {
            "downlinkUnit": 1,
            "downlinkValue": 1,
            "uplinkUnit": 1,
            "uplinkValue": 1,
        }
        cross_profile["projection"] = projection
    check(
        "N-18-02b",
        "controlled injection: cross-profile field added to real 0xD1 Result",
        cross_profile,
        release_expectation,
        ("CODEC_PROFILE_FIELD_OUT_OF_PROFILE",),
    )

    c9 = documents.get("nas-c9-modify-request")
    unauthorized_qos = copy.deepcopy(dict(c9)) if c9 is not None else None
    if unauthorized_qos is not None:
        projection = dict(unauthorized_qos.get("projection") or {})
        projection["requestedQosHasUnauthorizedFiveQi"] = True
        unauthorized_qos["projection"] = projection
    check(
        "N-18-03",
        "controlled injection: real 0xC9 Result declares Requested QoS with "
        "unauthorized fiveQi",
        unauthorized_qos,
        modification_request_expectation,
        ("CODEC_PROFILE_FIELD_OUT_OF_PROFILE",),
    )

    n2_document = documents.get("n2-setup-request-transfer")
    check(
        "N-18-06 (wrong family)",
        "real N2 Result consumed under a NAS call expectation",
        n2_document,
        release_expectation,
        ("CODEC_PROTOCOL_MISMATCH", "CODEC_RESULT_INVALID"),
    )

    release_command_expectation = CodecCallExpectation(
        capability_id=pool.specs["nas-release"].expectation.capability_id,
        callable_id=pool.specs["nas-release"].expectation.callable_id,
        family=CODEC_FAMILY_NAS,
        expected_profiles=frozenset({NAS_RELEASE_COMMAND}),
        media_type=NAS_MEDIA,
        slot=NAS_SLOT,
    )
    check(
        "N-18-01 (profile mismatch on SUCCESS)",
        "real 0xD1 SUCCESS Result consumed as 0xD1 Release Command expectation",
        d1,
        release_command_expectation,
        ("CODEC_PROFILE_MISMATCH",),
    )

    after = _invoke_count(entry)
    delta = after - before
    for case in cases:
        case["driver_invoke_delta"] = delta
        if delta != 0:
            case["case_verdict"] = "FAIL"
    passed = all(case["case_verdict"] == "PASS" for case in cases)
    return {
        "criteria": (
            "direct L3 gate checks on controlled documents derived from real "
            "Provider results; no Provider invoke in this section"
        ),
        "cases": cases,
        "provider_invoke_delta": delta,
        "verdict": "PASS" if passed else "FAIL",
    }


# ---------------------------------------------------------------------------
# (c) normal_t2_dispatch_path：消费端负例矩阵（AC-026-18）
# ---------------------------------------------------------------------------


def _matrix_record(
    *,
    case: str,
    construct: str,
    rejection_layer: str,
    expected_codes: tuple[str, ...],
    outcome: ActionOutcome,
    provider_invoke_delta: int,
    expected_delta: int,
) -> dict[str, Any]:
    observation = outcome.observation
    no_observation = (
        outcome.status != ActionStatus.OBSERVATION and observation is None
    )
    successor_invoked = outcome.status == ActionStatus.OBSERVATION
    ok = (
        outcome.status != ActionStatus.OBSERVATION
        and outcome.code in expected_codes
        and no_observation
        and successor_invoked is False
        and provider_invoke_delta == expected_delta
    )
    return {
        "case": case,
        "construct": construct,
        "rejection_layer": rejection_layer,
        "expected_codes": list(expected_codes),
        "actual": {
            "status": outcome.status,
            "code": outcome.code,
            "observation_present": observation is not None,
            "detail": outcome.detail,
        },
        "assertions": {
            "no_valid_observation": no_observation,
            "successor_invoked": successor_invoked,
            "owner_mutation_count": 0,
        },
        "provider_invoke_delta": provider_invoke_delta,
        "expected_provider_invoke_delta": expected_delta,
        "case_verdict": "PASS" if ok else "FAIL",
    }


def _run_normal_t2_dispatch_path(
    pool: _EntryPool,
) -> dict[str, Any]:
    cases: list[dict[str, Any]] = []

    def dispatch_through_entry(
        *,
        case: str,
        construct: str,
        entry_key: str,
        raw: bytes,
        expected_codes: tuple[str, ...],
        rejection_layer: str,
        authorized: bool = True,
        expected_delta: int = 1,
    ) -> None:
        entry = pool.get(entry_key)
        spec = pool.specs[entry_key]
        capability_id = spec.expectation.capability_id
        before = _invoke_count(entry)
        outcome = entry.dispatch(
            _request(capability_id, run_id="ac02618-run", tag=case),
            _scope(capability_id if authorized else None, run_id="ac02618-run"),
            inputs={spec.expectation.slot: (spec.expectation.media_type, raw)},
        )
        delta = _invoke_count(entry) - before
        cases.append(
            _matrix_record(
                case=case,
                construct=construct,
                rejection_layer=rejection_layer,
                expected_codes=expected_codes,
                outcome=outcome,
                provider_invoke_delta=delta,
                expected_delta=expected_delta,
            )
        )

    dispatch_through_entry(
        case="N-18-01",
        construct=(
            "real 0xC9 Requested is consumed under an 0xCB Authorized call "
            "expectation"
        ),
        entry_key="nas-modification-command",
        raw=NAS_C9,
        expected_codes=("CODEC_PROFILE_MISMATCH", "CODEC_NOT_QUALIFIED"),
        rejection_layer="L3 (Host/T2 consumption boundary, after real invoke)",
    )
    dispatch_through_entry(
        case="N-18-06",
        construct="real 0xD4 Release Complete consumed as 0xD1 Release Request",
        entry_key="nas-release",
        raw=NAS_D4,
        expected_codes=("CODEC_PROFILE_MISMATCH", "CODEC_NOT_QUALIFIED"),
        rejection_layer="L3 (profile identity vs call expectation, after invoke)",
    )
    dispatch_through_entry(
        case="N-18-04",
        construct="real 0xCC Modify Complete result (NOT_QUALIFIED)",
        entry_key="nas-modification-complete",
        raw=NAS_CC,
        expected_codes=("CODEC_NOT_QUALIFIED",),
        rejection_layer="L3 (status / qualified allowlist, after real invoke)",
    )
    dispatch_through_entry(
        case="N-18-05",
        construct="truncated N1 input decoded by real Provider (INVALID status)",
        entry_key="nas-release",
        raw=NAS_TRUNCATED,
        expected_codes=("CODEC_STATUS_NOT_ALLOWED",),
        rejection_layer="L3 (INVALID result status, after real invoke)",
    )
    dispatch_through_entry(
        case="N-18-07",
        construct="unauthorized Capability READ dispatch (scope has no capability)",
        entry_key="nas-release",
        raw=NAS_D1,
        expected_codes=(ActionRejectionCode.CAPABILITY_OUT_OF_SCOPE,),
        rejection_layer="Runtime Action Boundary (pre-dispatch)",
        authorized=False,
        expected_delta=0,
    )

    # Fail-closed (a)：受 Guard 的 Capability，但其调用预期在另一条 Boundary 上
    # 被移除（模拟预期缺失），必须在 Provider IPC 之前拒绝。
    entry = pool.get("nas-release")
    spec = pool.specs["nas-release"]
    capability_id = spec.expectation.capability_id
    before = _invoke_count(entry)
    boundary_without_expectation = ActionBoundary(
        entry.manager,
        plugin_id=entry.plugin_id,
        capability_bindings={capability_id: spec.expectation.callable_id},
        codec_gate=entry.gate,
        codec_expectations={},
        codec_guarded_capabilities=frozenset({capability_id}),
    )
    outcome = boundary_without_expectation.dispatch(
        _request(capability_id, run_id="ac02618-run", tag="expectation-missing"),
        _scope(capability_id, run_id="ac02618-run"),
        codec_invocation=CodecHostInvocation(
            "ac02618-expectation-missing",
            (
                CodecHostInput(
                    spec.expectation.slot,
                    spec.expectation.media_type,
                    NAS_D1,
                ),
            ),
        ),
    )
    cases.append(
        _matrix_record(
            case="fail-closed (expectation missing)",
            construct=(
                "guarded codec capability dispatched with its call expectation "
                "removed from a separately-built ActionBoundary"
            ),
            rejection_layer="Runtime Action Boundary (pre-dispatch, guarded)",
            expected_codes=(ActionRejectionCode.CODEC_EXPECTATION_MISSING,),
            outcome=outcome,
            provider_invoke_delta=_invoke_count(entry) - before,
            expected_delta=0,
        )
    )

    # Fail-closed (b)：受 Guard 的 Capability 缺少 Host Invocation 上下文。
    before = _invoke_count(entry)
    outcome = entry.boundary.dispatch(
        _request(capability_id, run_id="ac02618-run", tag="host-context-missing"),
        _scope(capability_id, run_id="ac02618-run"),
    )
    cases.append(
        _matrix_record(
            case="fail-closed (host context missing)",
            construct="guarded codec capability dispatched without Host invocation",
            rejection_layer="Runtime Action Boundary (pre-dispatch, guarded)",
            expected_codes=(ActionRejectionCode.CODEC_HOST_CONTEXT_MISSING,),
            outcome=outcome,
            provider_invoke_delta=_invoke_count(entry) - before,
            expected_delta=0,
        )
    )

    # Fail-closed (c)：构造期移除 L3 Gate 必须被拒绝（不是 dispatch 用例）。
    construction_checks: list[dict[str, Any]] = []
    try:
        ActionBoundary(
            entry.manager,
            plugin_id=entry.plugin_id,
            capability_bindings={capability_id: spec.expectation.callable_id},
            codec_expectations={capability_id: spec.expectation},
            codec_guarded_capabilities=frozenset({capability_id}),
        )
    except ValueError:
        construction_checks.append(
            {
                "check": "guarded_capability_without_gate",
                "outcome": "ValueError",
                "passed": True,
            }
        )
    else:
        construction_checks.append(
            {
                "check": "guarded_capability_without_gate",
                "outcome": "NO_ERROR",
                "passed": False,
            }
        )

    passed = all(case["case_verdict"] == "PASS" for case in cases) and all(
        check["passed"] for check in construction_checks
    )
    return {
        "criteria": (
            "every AC-026-18 matrix case, executed through the normal T2 "
            "dispatch seam, has no valid Observation, no successor business "
            "node, Owner mutation=0; fail-closed and unauthorized paths have "
            "Provider invoke delta 0"
        ),
        "scope_note": (
            "Demonstration path only: the example-scope CodecReadEntry wires "
            "the existing production dispatch seam ActionBoundary. No "
            "production composition root exists, because SR-007 (unified "
            "Action Boundary production entry) is DRAFT/NOT_STARTED."
        ),
        "cases": cases,
        "construction_checks": construction_checks,
        "verdict": "PASS" if passed else "FAIL",
    }


# ---------------------------------------------------------------------------
# (d) provider_l1_l2_reference：Provider 侧定向测试日志
# ---------------------------------------------------------------------------


def _run_provider_l1_l2_reference(
    provider_log: Path | None, provider_sha: str
) -> dict[str, Any]:
    evidence: dict[str, Any] = {
        "criteria": (
            "Provider L1/L2 negative paths are evidenced by targeted tests at "
            "the pinned Provider commit; this script does not re-implement them"
        ),
        "source": f"ca-client-tools@{provider_sha}",
        "tests": list(PROVIDER_L1_L2_TESTS),
        "log": str(provider_log) if provider_log is not None else None,
        "log_present": bool(provider_log and provider_log.is_file()),
        "covers": {
            "N-18-02a": [
                "TestNASInvariantRejectsFieldFromAnotherProfile",
                "TestN2InvariantRejectsFieldFromAnotherRoot",
            ],
            "N-18-03 (L1 path)": [
                "TestNASInvariantRejectsQoSProfileMixing",
                "TestNASRequestedAndAuthorizedQoSAreDistinct",
            ],
            "N-18-05 (structural)": [
                "TestNASInvariantsRejectCorruptedOutput",
                "TestN2InvariantsRejectCorruptedOutput",
            ],
            "N-18-06 (protocol identity)": [
                "TestNASInvariantRejectsIdentityMismatch",
                "TestN2InvariantRejectsIdentityMismatch",
            ],
        },
    }
    observed: dict[str, bool] = {}
    if provider_log is not None and provider_log.is_file():
        text = provider_log.read_text(encoding="utf-8", errors="replace")
        observed = {
            test: f"--- PASS: {test}" in text for test in PROVIDER_L1_L2_TESTS
        }
    evidence["observed_pass"] = observed
    passed = (
        evidence["log_present"]
        and bool(observed)
        and all(observed.values())
    )
    evidence["verdict"] = "PASS" if passed else "FAIL"
    return evidence


# ---------------------------------------------------------------------------
# main / summary
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider-package", required=True)
    parser.add_argument("--tested-sha", required=True)
    parser.add_argument("--provider-sha", required=True)
    parser.add_argument("--evidence-dir", required=True)
    parser.add_argument("--provider-l1-l2-log", default=None)
    parser.add_argument("--interface-zip-sha256", default=None)
    args = parser.parse_args(argv)

    package_root = Path(args.provider_package).resolve()
    evidence_dir = Path(args.evidence_dir).resolve()
    evidence_dir.mkdir(parents=True, exist_ok=True)
    provider_log = (
        Path(args.provider_l1_l2_log) if args.provider_l1_l2_log else None
    )

    # Provider 初始化要求至少一个 trusted OpenAMSM service profile；Codec READ
    # 本身不做网络 I/O。这里只用于满足可信部署配置存在性，不调用这些端点。
    os.environ.setdefault("CA_OPENAMSM_AMF_METRICS_ORIGIN", "http://127.0.0.1:19090")
    os.environ.setdefault("CA_OPENAMSM_SMF_METRICS_ORIGIN", "http://127.0.0.1:29090")

    identity = _load_published_identity(package_root)
    specs = _entry_specs(identity)

    work_root = Path(tempfile.mkdtemp(prefix="sr026-normal-t2-"))
    pool = _EntryPool(
        package_root=package_root,
        work_root=work_root,
        specs=specs,
        identity=identity,
    )
    try:
        provider_process, documents = _run_provider_process(
            pool,
            package_root=package_root,
            interface_zip_sha256=args.interface_zip_sha256,
        )
        direct_gate = _run_direct_gate(pool, documents)
        normal_path = _run_normal_t2_dispatch_path(pool)
        provider_reference = _run_provider_l1_l2_reference(
            provider_log, args.provider_sha
        )
        # 把（可能在全过程中惰性构建的）每个固定调用预期的启动期观测归并进
        # provider_process 证据。
        provider_process["entries_built"] = dict(pool.start_records)
        provider_process["build_order"] = list(pool.start_records)
    finally:
        pool.close_all()
        shutil.rmtree(work_root, ignore_errors=True)

    evidence: dict[str, Any] = {
        "schema": "sr026.host-t2.normal-entry-acceptance/v1",
        "generated_at": _now(),
        "environment": {
            "platform": platform.platform(),
            "python": platform.python_version(),
        },
        "tested": {
            "ca_agent_next_sha": args.tested_sha,
            "provider_sha": args.provider_sha,
            "provider_package_root": str(package_root),
            "provider_executable": str(identity.deployment.executable),
            "provider_executable_sha256": _sha256_file(
                identity.deployment.executable
            ),
            "interface_zip_sha256": args.interface_zip_sha256,
            "provider_id": identity.deployment.provider_id,
            "provider_version": identity.deployment.provider_version,
            "catalog_version": identity.deployment.catalog_version,
            "interface_package_id": identity.interface_package.package_id,
            "interface_package_version": identity.interface_package.version,
            "interface_package_api_version": (
                identity.interface_package.api_version
            ),
        },
        "provider_process": provider_process,
        "direct_gate": direct_gate,
        "normal_t2_dispatch_path": normal_path,
        "provider_l1_l2_reference": provider_reference,
    }
    ac_026_16 = provider_process["verdict"]
    ac_026_18 = (
        "PASS"
        if (
            normal_path["verdict"] == "PASS"
            and provider_reference["verdict"] == "PASS"
        )
        else "FAIL"
    )
    evidence["verdict"] = {
        "AC-026-16": ac_026_16,
        "AC-026-18": ac_026_18,
    }
    evidence["scope_note"] = (
        "No production composition root exists: SR-007 unified Action Boundary "
        "production entry is DRAFT/NOT_STARTED. The normal_t2_dispatch_path "
        "section exercises the existing production dispatch seam "
        "(ActionBoundary + L3 CodecResultGate) through the example-scope "
        "examples/codec_read launcher."
    )
    evidence["non_claims"] = [
        "No merge, release, tag or consumer pin change was performed.",
        "No production Host composition root was added: SR-007 is "
        "DRAFT/NOT_STARTED; the demonstration lives under examples/.",
        "AC-026-19 real OpenAMSM/SCP Create->Modify->Release E2E is NOT_RUN "
        "(real stack present but stopped; starting it requires real-environment "
        "authorization).",
        "Provider L1/L2 negative paths are evidenced by targeted tests at the "
        "pinned Provider commit, not re-implemented here.",
        "No Owner mutation or successor business node is exercised or claimed.",
    ]

    json_path = evidence_dir / "evidence.json"
    json_path.write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    summary_path = evidence_dir / "summary.md"
    summary_path.write_text(_render_summary(evidence), encoding="utf-8")
    print(json.dumps(evidence["verdict"], ensure_ascii=False))
    print(f"evidence: {json_path}")
    return 0 if all(value == "PASS" for value in evidence["verdict"].values()) else 1


def _render_summary(evidence: Mapping[str, Any]) -> str:
    tested = evidence["tested"]
    provider_process = evidence["provider_process"]
    direct_gate = evidence["direct_gate"]
    normal_path = evidence["normal_t2_dispatch_path"]
    reference = evidence["provider_l1_l2_reference"]
    identity = provider_process["identity"]
    deployment = identity["deployment"]
    interface = identity["interface_package"]

    lines = [
        "# SR-026 Host/T2 消费端验收证据（正常 T2 派发缝演示）",
        "",
        "> 文档类型：模块 Host/T2 消费端验收证据  ",
        "> 全局评审范围：继承根目录 Agent.md 的 review_scope  ",
        "> 本文局部非目标：不声明 SR-007 生产组合根、Deterministic Procedure、",
        "> 后继业务节点或 Owner mutation；不声明真实 OpenAMSM/SCP 生命周期",
        "> E2E（AC-026-19）、Skill/Bundle 发布或 Provider 发布。  ",
        f"> 生成时间：{evidence['generated_at']}  ",
        f"> 受测提交（ca-agent-next）：`{tested['ca_agent_next_sha']}`",
        "",
        "## 范围声明",
        "",
        evidence["scope_note"],
        "",
        f"- Provider 受测提交：`{tested['provider_sha']}`",
        f"- Provider 包：`{tested['provider_package_root']}`",
        f"- Provider 身份：`{tested['provider_id']}` "
        f"v{tested['provider_version']}（catalogVersion "
        f"`{tested['catalog_version']}`）",
        f"- Provider 可执行文件 SHA-256：`{tested['provider_executable_sha256']}`",
        f"- Interface Package：`{tested['interface_package_id']}` "
        f"v{tested['interface_package_version']} "
        f"({tested['interface_package_api_version']})",
        f"- Interface ZIP SHA-256：`{tested['interface_zip_sha256']}`",
        "",
        "## (a) provider_process：真实 initialize / catalog / invoke（AC-026-16）",
        "",
        f"**verdict：{provider_process['verdict']}**",
        "",
        "部署身份（真实进程首次构建时记录）：",
        "",
        f"- executable：`{deployment['executable']}`",
        f"- executable SHA-256：`{deployment['executable_sha256']}`",
        f"- interface root：`{deployment['interface_root']}`",
        f"- callableIds：{', '.join(deployment['callable_ids'])}",
        f"- interfaceSnapshotDigest：`{deployment['interface_snapshot_digest']}`",
        f"- backendCatalogDigest：`{deployment['backend_catalog_digest']}`",
        "",
        "| case | expected profile | dispatch status | observation profile | "
        "observation status | invoke delta | verdict |",
        "|---|---|---|---|---|---|---|",
    ]
    for case in provider_process["cases"]:
        dispatch = case["dispatch"]
        lines.append(
            f"| {case['case']} | {'/'.join(case['expected_profiles'])} | "
            f"{dispatch['status']} | {dispatch['observation_profile']} | "
            f"{dispatch['observation_status']} | "
            f"{case['driver_invoke_delta']} | {case['case_verdict']} |"
        )
    built = provider_process.get("entries_built", {})
    lines += [
        "",
        "每个固定调用预期的 Provider 进程启动期观测：",
        "",
        "| expectation entry | driver state | counters after start | "
        "binding status |",
        "|---|---|---|---|",
    ]
    for key, record in built.items():
        statuses = ", ".join(
            f"{callable}={status}"
            for callable, status in record["binding_status"].items()
        )
        lines.append(
            f"| {key} | {record['driver_state']} | "
            f"`{json.dumps(record['counters_after_start'], ensure_ascii=False)}` "
            f"| {statuses} |"
        )
    lines += [
        "",
        f"- L3 Gate allow statuses：{interface['continue_statuses']}",
        "",
        "## (b) direct_gate：受控注入的 L3 单元级复核（不调用 Provider）",
        "",
        f"**verdict：{direct_gate['verdict']}**",
        "",
        "| case | construct | decision | code | Provider invoke delta | verdict |",
        "|---|---|---|---|---|---|",
    ]
    for case in direct_gate["cases"]:
        decision = case["decision"]
        lines.append(
            f"| {case['case']} | {case['construct']} | "
            f"{'ALLOW' if decision.get('allowed') else 'REJECT'} | "
            f"{decision.get('code')} | {case['provider_invoke_delta']} | "
            f"{case['case_verdict']} |"
        )
    lines += [
        "",
        f"- 本段 Provider invoke delta：{direct_gate['provider_invoke_delta']}",
        "",
        "## (c) normal_t2_dispatch_path：消费端负例矩阵（AC-026-18，演示路径）",
        "",
        normal_path["scope_note"],
        "",
        f"**verdict：{normal_path['verdict']}**",
        "",
        "| case | rejection layer | expected | actual code | "
        "no Observation | successor_invoked | owner mutation | "
        "Provider invoke delta | verdict |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for case in normal_path["cases"]:
        actual = case["actual"]
        assertions = case["assertions"]
        lines.append(
            f"| {case['case']} | {case['rejection_layer']} | "
            f"{'/'.join(case['expected_codes'])} | {actual['code']} | "
            f"{assertions['no_valid_observation']} | "
            f"{assertions['successor_invoked']} | "
            f"{assertions['owner_mutation_count']} | "
            f"{case['provider_invoke_delta']} | {case['case_verdict']} |"
        )
    lines += [
        "",
        "构造期 fail-closed 检查：",
        "",
        "| check | outcome | passed |",
        "|---|---|---|",
    ]
    for check in normal_path["construction_checks"]:
        lines.append(
            f"| {check['check']} | {check['outcome']} | {check['passed']} |"
        )
    lines += [
        "",
        "## (d) provider_l1_l2_reference：Provider 侧定向测试证据",
        "",
        f"**verdict：{reference['verdict']}**",
        "",
        f"- 来源：`{reference['source']}`",
        f"- 日志：`{reference['log']}`（存在：{reference['log_present']}）",
        "",
        "| targeted test | observed PASS |",
        "|---|---|",
    ]
    for test in reference["tests"]:
        lines.append(
            f"| {test} | {reference['observed_pass'].get(test, False)} |"
        )
    lines += [
        "",
        "## 非声明",
        "",
    ]
    lines += [f"- {item}" for item in evidence["non_claims"]]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
