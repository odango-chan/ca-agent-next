"""D-026-P12 L3 Codec Result Profile Gate 与 AC-026-18 消费侧负例的单元测试。

测试分三层：

1. ``parse_profile_ownership``：R-1～R-7、R-10 的解析与拒绝行为，含 R-3 的
   空白/行边界与生产级多行标记块解析；
2. ``CodecResultGate.check``：调用预期、profile 身份、白名单字段、status /
   qualified 的允许位（N-18-01/02b/03/04/05/06 的消费侧注入路径）；
3. ``ActionBoundary`` 集成：Gate 拒绝时不产生 Observation、不进入后继节点、
   Owner mutation 为 0；越权在派发前拒绝且 Provider 调用次数为 0（N-18-07）。

真实 Provider 的 L1/L2 路径与真实 initialize/catalog/invoke 证据由
AC-026-16 验收脚本单独取证；本文件不伪造真实 Provider 结果。
"""

from __future__ import annotations

import copy
import unittest
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from ca_agent_next.plugins import PluginManager
from ca_agent_next.plugins.driver import PROVIDER_V2_PROTOCOL, ToolsExtensionDriver
from ca_agent_next.plugins.errors import PluginError, PluginErrorCode
from ca_agent_next.plugins.manager import (
    CancelledOutcome,
    DeliveryOutcome,
    ToolOutcome,
    ToolStatus,
)
from ca_agent_next.runtime import (
    CODEC_FAMILY_NAS,
    CODEC_FAMILY_N2,
    ActionBoundary,
    ActionRejectionCode,
    ActionRequest,
    ActionScope,
    ActionStatus,
    CodecCallExpectation,
    CodecHostInput,
    CodecHostInvocation,
    CodecInterfacePackage,
    CodecProfileGateError,
    CodecResultGate,
    ProfileGateCode,
    ProfileOwnership,
    parse_profile_ownership,
)
from ca_agent_next.runtime.profile_gate import NAS_PROFILE_DOMAIN

PROVIDER_ID = "fake.codec.provider"
NAS_CAPABILITY = "protocol.nas.5gsm.decode"
NAS_CALLABLE = "ca-client-tools.codec.nas.5gsm.decode"
N2_CAPABILITY = "protocol.ngap.n2-sm-transfer.decode"
N2_CALLABLE = "ca-client-tools.codec.ngap.n2-sm-transfer.decode"
NAS_MEDIA = "application/vnd.3gpp.5gnas"
NGAP_MEDIA = "application/vnd.3gpp.ngap"
# CA 独立向量：0xD1 PDU Session Release Request 四字节头。
NAS_D1_BYTES = bytes.fromhex("2e0501d1")

_NAS_FIELDS = {
    "PDU_SESSION_ESTABLISHMENT_REQUEST": (
        "pduSessionType",
        "sscMode",
        "capability5GSM",
    ),
    "PDU_SESSION_ESTABLISHMENT_ACCEPT": (
        "pduSessionType",
        "sessionAmbr",
        "authorizedQosFlows",
        "qosRules",
        "cause5gsm",
    ),
    "PDU_SESSION_ESTABLISHMENT_REJECT": ("cause5gsm", "backoffTimer"),
    "PDU_SESSION_MODIFICATION_REQUEST": (
        "requestedQosFlows",
        "requestedQosHasUnauthorizedFiveQi",
        "qosRules",
        "cause5gsm",
    ),
    "PDU_SESSION_MODIFICATION_REJECT": ("cause5gsm", "backoffTimer"),
    "PDU_SESSION_MODIFICATION_COMMAND": (
        "sessionAmbr",
        "authorizedQosFlows",
        "qosRules",
        "cause5gsm",
    ),
    "PDU_SESSION_MODIFICATION_COMPLETE": (),
    "PDU_SESSION_MODIFICATION_COMMAND_REJECT": ("cause5gsm",),
    "PDU_SESSION_RELEASE_REQUEST": ("cause5gsm",),
    "PDU_SESSION_RELEASE_REJECT": ("cause5gsm",),
    "PDU_SESSION_RELEASE_COMMAND": ("cause5gsm", "backoffTimer", "accessType"),
    "PDU_SESSION_RELEASE_COMPLETE": ("cause5gsm",),
    "UNKNOWN": (),
}

_N2_FIELDS = {
    "PDUSessionResourceSetupRequestTransfer": (
        "sessionAmbr",
        "ulUpTransport",
        "pduSessionType",
        "qosFlows",
    ),
    "PDUSessionResourceSetupResponseTransfer": (
        "dlQosFlowPerTnl",
        "qosFlowsFailed",
    ),
    "PDUSessionResourceModifyRequestTransfer": (
        "sessionAmbr",
        "ulUpTransportList",
        "qosFlows",
    ),
    "PDUSessionResourceModifyResponseTransfer": (
        "dlUpTransport",
        "ulUpTransport",
        "qosFlows",
    ),
    "PDUSessionResourceReleaseCommandTransfer": ("cause",),
    "PDUSessionResourceReleaseResponseTransfer": (),
    "UNKNOWN": (),
}


def _render_block(fields_by_profile: Mapping[str, tuple[str, ...]]) -> str:
    lines = []
    for profile, fields in fields_by_profile.items():
        if not fields:
            lines.append(f"{profile} = none ;")
        else:
            lines.append(f"{profile} = {'|'.join(fields)} ;")
    return " ".join(lines)


def _description(fields_by_profile: Mapping[str, tuple[str, ...]]) -> str:
    return (
        "Explanatory prose outside the block is not parsed. "
        "[[profile-field-ownership]] "
        + _render_block(fields_by_profile)
        + " [[/profile-field-ownership]] trailing prose"
    )


def _projection_properties(
    fields_by_profile: Mapping[str, tuple[str, ...]]
) -> frozenset[str]:
    return frozenset(item for fields in fields_by_profile.values() for item in fields)


def _synthetic_package() -> CodecInterfacePackage:
    nas = parse_profile_ownership(
        _description(_NAS_FIELDS),
        _projection_properties(_NAS_FIELDS),
        CODEC_FAMILY_NAS,
        schema_id="urn:test:nas-output",
    )
    n2 = parse_profile_ownership(
        _description(_N2_FIELDS),
        _projection_properties(_N2_FIELDS),
        CODEC_FAMILY_N2,
        schema_id="urn:test:n2-output",
    )
    return CodecInterfacePackage(
        package_id="urn:test:codec-interface",
        version="3.0.0",
        api_version="connectionagent.io/interface-package/2",
        ownership=MappingProxyType({CODEC_FAMILY_NAS: nas, CODEC_FAMILY_N2: n2}),
        schemas=MappingProxyType({}),
        callables_by_family=MappingProxyType(
            {
                CODEC_FAMILY_NAS: MappingProxyType({NAS_CAPABILITY: NAS_CALLABLE}),
                CODEC_FAMILY_N2: MappingProxyType({N2_CAPABILITY: N2_CALLABLE}),
            }
        ),
    )


def _qualification(qualified: bool = True) -> dict[str, Any]:
    return {
        "complete": True,
        "qualified": qualified,
        "rawPreserved": True,
        "structuralParse": True,
        "projectionValid": True,
        "reencodeEligible": True,
        "reencodeVerified": True,
        "extensionRisk": False,
        "consumedBits": 1,
        "totalBits": 1,
        "ieToDo": [],
    }


def _nas_result(
    profile: str = "PDU_SESSION_RELEASE_REQUEST",
    *,
    protocol: str = "NAS_5GSM",
    status: str = "SUCCESS",
    projection: Mapping[str, Any] | None = None,
    qualified: bool = True,
    psi: int = 5,
    pti: int = 1,
) -> dict[str, Any]:
    return {
        "protocol": protocol,
        "status": status,
        "messageType": profile,
        "messageTypeCode": 209,
        "lifecycle": "RELEASE",
        "direction": "UE_TO_NETWORK",
        "rawLength": 4,
        "header": {
            "extendedProtocolDiscriminator": 46,
            "pduSessionIdentity": psi,
            "procedureTransactionIdentity": pti,
        },
        "projection": dict(projection or {}),
        "ies": [],
        "qualification": _qualification(qualified),
        "diagnostics": [{"code": "RAW_BYTES_PRESERVED", "message": "ok"}],
    }


def _n2_result(
    root: str = "PDUSessionResourceSetupRequestTransfer",
    *,
    status: str = "SUCCESS",
    projection: Mapping[str, Any] | None = None,
    qualified: bool = True,
) -> dict[str, Any]:
    return {
        "protocol": "NGAP_N2_SM_TRANSFER",
        "status": status,
        "root": root,
        "lifecycle": "CREATE",
        "direction": "REQUEST",
        "rawLength": 52,
        "projection": dict(projection or {}),
        "ies": [],
        "qualification": _qualification(qualified),
        "diagnostics": [],
    }


def _nas_expectation(
    profiles: frozenset[str] = frozenset({"PDU_SESSION_RELEASE_REQUEST"}),
    *,
    psi: int | None = None,
    pti: int | None = None,
    qfi: frozenset[int] | None = None,
) -> CodecCallExpectation:
    return CodecCallExpectation(
        capability_id=NAS_CAPABILITY,
        callable_id=NAS_CALLABLE,
        family=CODEC_FAMILY_NAS,
        expected_profiles=profiles,
        media_type=NAS_MEDIA,
        slot="n1Message",
        psi=psi,
        pti=pti,
        qfi=qfi,
    )


def _n2_expectation(
    profiles: frozenset[str] = frozenset({"PDUSessionResourceSetupRequestTransfer"}),
) -> CodecCallExpectation:
    return CodecCallExpectation(
        capability_id=N2_CAPABILITY,
        callable_id=N2_CALLABLE,
        family=CODEC_FAMILY_N2,
        expected_profiles=profiles,
        media_type=NGAP_MEDIA,
        slot="n2Message",
    )


class _FakeArtifactStore:
    """最小 ArtifactStore 替身：记录暂存/回收，并可注入失败。"""

    def __init__(self) -> None:
        self.created: list[str] = []
        self.published: list[tuple[str, str, str, bytes]] = []
        self.released: list[tuple[str, str]] = []
        self.aborted: list[str] = []
        self.sealed: list[str] = []
        self.foreign_inputs: dict[str, tuple[object, ...]] = {}
        self.fail_create: Exception | None = None
        self.fail_publish: Exception | None = None

    def inputs_for(self, invocation_id: str) -> tuple[object, ...]:
        return self.foreign_inputs.get(invocation_id, ())

    def create_invocation(self, invocation_id: str, *, output_slots=None) -> None:
        if self.fail_create is not None:
            raise self.fail_create
        self.created.append(invocation_id)

    def publish_input(
        self, invocation_id: str, slot: str, media_type: str, data: bytes
    ) -> None:
        if self.fail_publish is not None:
            raise self.fail_publish
        self.published.append((invocation_id, slot, media_type, data))

    def release(self, invocation_id: str, *, reason: str = "released") -> int:
        self.released.append((invocation_id, reason))
        return 0

    def abort_staged(self, invocation_id: str) -> int:
        self.aborted.append(invocation_id)
        return 0

    def seal_invocation(self, invocation_id: str) -> None:
        self.sealed.append(invocation_id)


class _FakeCodecHandle:
    def __init__(self, outcome: ToolOutcome) -> None:
        self._outcome = outcome
        self.invocation_id = outcome.invocation_id
        self.callable_id = outcome.callable_id

    def done(self) -> bool:
        return True

    def wait(self, timeout: float | None = None) -> ToolOutcome:
        return self._outcome


class _FakeCodecDriver(ToolsExtensionDriver):
    """仅用于 Action Boundary 集成测试的注入驱动；不代表真实 Provider。"""

    def __init__(self, result: Mapping[str, Any]) -> None:
        self.result = result
        self.invoke_calls = 0
        self.invoke_kwargs: list[dict[str, Any]] = []
        self.artifact_store = _FakeArtifactStore()
        self.fail_invoke: Exception | None = None
        self.terminal_status: ToolStatus = ToolStatus.RESULT
        self._closed = False

    @property
    def plugin_id(self) -> str:
        return PROVIDER_ID

    @property
    def protocol(self) -> str:
        return PROVIDER_V2_PROTOCOL

    @property
    def extensions(self) -> frozenset[str]:
        return frozenset({"tools"})

    @property
    def state(self) -> str:
        return "STOPPED" if self._closed else "READY"

    @property
    def pending_count(self) -> int:
        return 0

    def start(self) -> None:
        return None

    def invoke_tool_async(
        self,
        callable_id: str,
        arguments: Mapping[str, Any],
        *,
        invocation_id: str,
        timeout: float,
        private_arguments: Mapping[str, Any] | None = None,
    ):
        self.invoke_calls += 1
        self.invoke_kwargs.append(
            {"invocation_id": invocation_id, "private_arguments": private_arguments}
        )
        if self.fail_invoke is not None:
            raise self.fail_invoke
        return _FakeCodecHandle(
            ToolOutcome(
                invocation_id=invocation_id,
                callable_id=callable_id,
                status=self.terminal_status,
                result=(
                    copy.deepcopy(dict(self.result))
                    if self.terminal_status is ToolStatus.RESULT
                    else None
                ),
                message_id="msg-1",
            )
        )

    def dispatch_delivery(self, **kwargs: Any) -> DeliveryOutcome:
        raise AssertionError("delivery is outside this fake")

    def cancel_operation(self, *args: Any, **kwargs: Any) -> CancelledOutcome:
        raise AssertionError("cancel is outside this fake")

    def close(self) -> None:
        self._closed = True


class _SuccessorRecorder:
    """后继业务节点与 Owner mutation 的最小计数替身。"""

    def __init__(self) -> None:
        self.successor_calls = 0
        self.owner_mutations = 0

    def successor(self, outcome: Any) -> None:
        self.successor_calls += 1

    def mutate_owner(self) -> None:
        self.owner_mutations += 1


# ---------------------------------------------------------------------------
# R-1～R-10：标记块解析
# ---------------------------------------------------------------------------


class ProfileOwnershipParseTests(unittest.TestCase):
    def _parse(self, description: str, properties: frozenset[str] | None = None):
        return parse_profile_ownership(
            description,
            properties if properties is not None else _projection_properties(_NAS_FIELDS),
            CODEC_FAMILY_NAS,
        )

    def test_production_style_description_parses_all_profiles(self) -> None:
        ownership = self._parse(_description(_NAS_FIELDS))
        self.assertEqual(set(ownership.profiles), set(NAS_PROFILE_DOMAIN))
        self.assertEqual(
            ownership.fields_for("PDU_SESSION_RELEASE_REQUEST"), frozenset({"cause5gsm"})
        )
        self.assertEqual(ownership.fields_for("UNKNOWN"), frozenset())
        self.assertEqual(ownership.fields_for("PDU_SESSION_MODIFICATION_COMPLETE"), frozenset())

    def test_r2_prose_outside_block_is_ignored(self) -> None:
        description = (
            "PDU_SESSION_RELEASE_REQUEST = bogus|fields; "
            "[[profile-field-ownership]] "
            + _render_block(_NAS_FIELDS)
            + " [[/profile-field-ownership]] "
            "PDU_SESSION_RELEASE_COMMAND = moreBogus;"
        )
        ownership = self._parse(description)
        self.assertEqual(
            ownership.fields_for("PDU_SESSION_RELEASE_REQUEST"), frozenset({"cause5gsm"})
        )

    def test_r3_whitespace_and_line_boundaries_are_accepted(self) -> None:
        block_lines = []
        for profile, fields in _NAS_FIELDS.items():
            rendered = "none" if not fields else " | ".join(fields)
            block_lines.append(f"\t{profile}\t=\t{rendered}\t;\r\n")
        description = (
            "[[profile-field-ownership]]\r\n"
            + "\r\n".join(block_lines)
            + "\r\n[[/profile-field-ownership]]"
        )
        ownership = self._parse(description)
        self.assertEqual(ownership.fields_for("PDU_SESSION_ESTABLISHMENT_REQUEST"), frozenset(_NAS_FIELDS["PDU_SESSION_ESTABLISHMENT_REQUEST"]))

    def test_r3_marker_on_separate_lines_from_first_statement(self) -> None:
        description = (
            "[[profile-field-ownership]]\n\n\n"
            + _render_block(_NAS_FIELDS)
            + "\n\n[[/profile-field-ownership]]"
        )
        self._parse(description)

    def test_r3_missing_semicolon_is_rejected(self) -> None:
        description = (
            "[[profile-field-ownership]] PDU_SESSION_RELEASE_REQUEST = cause5gsm "
            "[[/profile-field-ownership]]"
        )
        with self.assertRaises(CodecProfileGateError) as context:
            self._parse(description)
        self.assertEqual(context.exception.rule, "R-3")

    def test_r3_identifier_internal_whitespace_is_rejected(self) -> None:
        description = (
            "[[profile-field-ownership]] PDU_SESSION_RELEASE REQUEST = cause5gsm ; "
            "[[/profile-field-ownership]]"
        )
        with self.assertRaises(CodecProfileGateError):
            self._parse(description)

    def test_r1_missing_duplicate_reversed_and_nested_markers_are_rejected(self) -> None:
        base = _render_block(_NAS_FIELDS)
        cases = {
            "missing": base,
            "duplicate_start": (
                "[[profile-field-ownership]] "
                + base
                + " [[profile-field-ownership]] [[/profile-field-ownership]]"
            ),
            "reversed": "[[/profile-field-ownership]] " + base + " [[profile-field-ownership]]",
            "no_end": "[[profile-field-ownership]] " + base,
        }
        for name, description in cases.items():
            with self.subTest(name=name):
                with self.assertRaises(CodecProfileGateError) as context:
                    self._parse(description)
                self.assertEqual(context.exception.rule, "R-1")

    def test_r4_empty_field_set_and_none_mixing_are_rejected(self) -> None:
        for name, statement in {
            "empty_rhs": "PDU_SESSION_RELEASE_REQUEST = ;",
            "none_with_field": "PDU_SESSION_RELEASE_REQUEST = none|cause5gsm ;",
        }.items():
            with self.subTest(name=name):
                fields = dict(_NAS_FIELDS)
                fields["PDU_SESSION_RELEASE_REQUEST"] = ()
                description = _description(fields).replace(
                    "PDU_SESSION_RELEASE_REQUEST = none ;", statement
                )
                with self.assertRaises(CodecProfileGateError):
                    self._parse(description)

    def test_r5_duplicate_profile_is_rejected(self) -> None:
        fields = dict(_NAS_FIELDS)
        description = _description(fields).replace(
            "[[/profile-field-ownership]]",
            " PDU_SESSION_RELEASE_REQUEST = cause5gsm ; [[/profile-field-ownership]]",
        )
        with self.assertRaises(CodecProfileGateError) as context:
            self._parse(description)
        self.assertEqual(context.exception.rule, "R-5")

    def test_r6_duplicate_field_is_rejected(self) -> None:
        fields = dict(_NAS_FIELDS)
        fields["PDU_SESSION_RELEASE_REQUEST"] = ("cause5gsm", "cause5gsm")
        with self.assertRaises(CodecProfileGateError) as context:
            self._parse(_description(fields))
        self.assertEqual(context.exception.rule, "R-6")

    def test_r7_missing_or_unknown_profile_is_rejected(self) -> None:
        missing = dict(_NAS_FIELDS)
        missing.pop("PDU_SESSION_RELEASE_COMPLETE")
        with self.assertRaises(CodecProfileGateError) as context:
            self._parse(_description(missing))
        self.assertEqual(context.exception.rule, "R-7")
        unknown = dict(_NAS_FIELDS)
        unknown["PDU_SESSION_ESTABLISHMENT_ACCEPT_V9"] = ("cause5gsm",)
        with self.assertRaises(CodecProfileGateError) as context:
            self._parse(_description(unknown))
        self.assertEqual(context.exception.rule, "R-7")

    def test_r9_field_absent_from_projection_properties_is_rejected(self) -> None:
        fields = dict(_NAS_FIELDS)
        fields["PDU_SESSION_RELEASE_REQUEST"] = ("cause5gsm", "notInSchema")
        with self.assertRaises(CodecProfileGateError) as context:
            self._parse(
                _description(fields),
                _projection_properties(fields) - {"notInSchema"},
            )
        self.assertEqual(context.exception.rule, "R-9")

    def test_r10_unknown_must_be_empty(self) -> None:
        fields = dict(_NAS_FIELDS)
        fields["UNKNOWN"] = ("cause5gsm",)
        with self.assertRaises(CodecProfileGateError) as context:
            self._parse(_description(fields))
        self.assertEqual(context.exception.rule, "R-10")

    def test_unknown_family_is_rejected(self) -> None:
        with self.assertRaises(CodecProfileGateError):
            parse_profile_ownership(_description(_NAS_FIELDS), {"cause5gsm"}, "BOGUS")


# ---------------------------------------------------------------------------
# Gate 决策：消费侧受控注入路径
# ---------------------------------------------------------------------------


class CodecResultGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.gate = CodecResultGate(_synthetic_package())

    def _assert_rejected(self, decision, code: str) -> None:
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.code, code)
        self.assertEqual(decision.layer, "L3")

    def test_matching_nas_and_n2_results_are_allowed(self) -> None:
        nas = self.gate.check(_nas_result(), _nas_expectation())
        self.assertTrue(nas.allowed)
        self.assertEqual(nas.profile, "PDU_SESSION_RELEASE_REQUEST")
        n2 = self.gate.check(_n2_result(), _n2_expectation())
        self.assertTrue(n2.allowed)
        self.assertEqual(n2.profile, "PDUSessionResourceSetupRequestTransfer")

    def test_provider_success_envelope_is_unwrapped(self) -> None:
        envelope = {"httpStatus": 200, "response": _nas_result()}
        decision = self.gate.check(envelope, _nas_expectation())
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.profile, "PDU_SESSION_RELEASE_REQUEST")

    def test_non_200_or_problem_envelope_is_rejected(self) -> None:
        for envelope in (
            {"httpStatus": 404, "problem": {"status": 404}},
            {"httpStatus": 200, "problem": {"status": 200, "cause": "X"}},
            {"httpStatus": 200, "response": "not-an-object"},
            {"httpStatus": 200},
        ):
            with self.subTest(envelope=envelope):
                decision = self.gate.check(envelope, _nas_expectation())
                self._assert_rejected(decision, ProfileGateCode.RESULT_INVALID)

    def test_n18_01_profile_mismatch_is_rejected(self) -> None:
        decision = self.gate.check(
            _nas_result("PDU_SESSION_RELEASE_COMMAND"), _nas_expectation()
        )
        self._assert_rejected(decision, ProfileGateCode.PROFILE_MISMATCH)

    def test_n18_02b_cross_profile_field_is_rejected(self) -> None:
        # 同一 profile 的已声明字段放行（对照）。
        owned = _nas_result(
            "PDU_SESSION_RELEASE_COMPLETE", projection={"cause5gsm": 36}
        )
        self.assertTrue(
            self.gate.check(
                owned, _nas_expectation(frozenset({"PDU_SESSION_RELEASE_COMPLETE"}))
            ).allowed
        )
        # 注入一份属于另一 profile 的字段：L3 仍独立拒绝。
        injected = _nas_result(
            "PDU_SESSION_RELEASE_COMPLETE",
            projection={"cause5gsm": 36, "sessionAmbr": {}},
        )
        decision = self.gate.check(
            injected,
            _nas_expectation(frozenset({"PDU_SESSION_RELEASE_COMPLETE"})),
        )
        self._assert_rejected(decision, ProfileGateCode.FIELD_NOT_OWNED)

    def test_n18_03_injected_requested_qos_five_qi_is_rejected(self) -> None:
        result = _nas_result(
            "PDU_SESSION_MODIFICATION_REQUEST",
            projection={"requestedQosFlows": [{"qfi": 1, "fiveQi": 9}]},
        )
        decision = self.gate.check(
            result,
            _nas_expectation(frozenset({"PDU_SESSION_MODIFICATION_REQUEST"})),
        )
        self._assert_rejected(decision, ProfileGateCode.FIELD_NOT_OWNED)

    def test_n18_03_authorized_qos_missing_five_qi_is_rejected(self) -> None:
        result = _nas_result(
            "PDU_SESSION_ESTABLISHMENT_ACCEPT",
            projection={
                "authorizedQosFlows": [{"qfi": 1, "operation": 1}],
            },
        )
        decision = self.gate.check(
            result,
            _nas_expectation(frozenset({"PDU_SESSION_ESTABLISHMENT_ACCEPT"})),
        )
        self._assert_rejected(decision, ProfileGateCode.FIELD_NOT_OWNED)

    def test_n18_04_not_qualified_and_qualified_false_are_rejected(self) -> None:
        mislabelled = _nas_result(status="PARTIAL", qualified=True)
        decision = self.gate.check(mislabelled, _nas_expectation())
        self._assert_rejected(decision, ProfileGateCode.STATUS_NOT_ALLOWED)
        unqualified = _nas_result(qualified=False)
        decision = self.gate.check(unqualified, _nas_expectation())
        self._assert_rejected(decision, ProfileGateCode.NOT_QUALIFIED)
        explicit = _nas_result(status="NOT_QUALIFIED")
        decision = self.gate.check(explicit, _nas_expectation())
        self._assert_rejected(decision, ProfileGateCode.NOT_QUALIFIED)

    def test_n18_05_truncated_invalid_status_is_rejected(self) -> None:
        decision = self.gate.check(
            _nas_result(status="INVALID"), _nas_expectation()
        )
        self._assert_rejected(decision, ProfileGateCode.STATUS_NOT_ALLOWED)

    def test_n18_06_wrong_protocol_family_is_rejected(self) -> None:
        decision = self.gate.check(_n2_result(), _nas_expectation())
        self._assert_rejected(decision, ProfileGateCode.PROTOCOL_MISMATCH)

    def test_n18_06_d4_consumed_as_d1_is_rejected(self) -> None:
        decision = self.gate.check(
            _nas_result("PDU_SESSION_RELEASE_COMPLETE"),
            _nas_expectation(frozenset({"PDU_SESSION_RELEASE_REQUEST"})),
        )
        self._assert_rejected(decision, ProfileGateCode.PROFILE_MISMATCH)

    def test_non_object_result_is_rejected(self) -> None:
        decision = self.gate.check(["not", "an", "object"], _nas_expectation())
        self._assert_rejected(decision, ProfileGateCode.RESULT_INVALID)

    def test_psi_and_pti_correlation_is_enforced(self) -> None:
        decision = self.gate.check(
            _nas_result(psi=7, pti=2),
            _nas_expectation(psi=5, pti=1),
        )
        self._assert_rejected(decision, ProfileGateCode.PROFILE_MISMATCH)
        allowed = self.gate.check(
            _nas_result(psi=7, pti=2),
            _nas_expectation(psi=7, pti=2),
        )
        self.assertTrue(allowed.allowed)

    def test_qfi_correlation_is_enforced(self) -> None:
        result = _nas_result(
            "PDU_SESSION_ESTABLISHMENT_ACCEPT",
            projection={
                "authorizedQosFlows": [{"qfi": 9, "operation": 1, "fiveQi": 9}],
            },
        )
        decision = self.gate.check(
            result,
            _nas_expectation(
                frozenset({"PDU_SESSION_ESTABLISHMENT_ACCEPT"}),
                qfi=frozenset({1, 2}),
            ),
        )
        self._assert_rejected(decision, ProfileGateCode.PROFILE_MISMATCH)

    def test_expectation_mismatch_with_dispatch_is_rejected(self) -> None:
        decision = self.gate.check(
            _nas_result(), _nas_expectation(), capability_id=N2_CAPABILITY
        )
        self._assert_rejected(decision, ProfileGateCode.EXPECTATION_INVALID)

    def test_invalid_expectation_fails_closed(self) -> None:
        bad = CodecCallExpectation(
            capability_id=NAS_CAPABILITY,
            callable_id=NAS_CALLABLE,
            family=CODEC_FAMILY_NAS,
            expected_profiles=frozenset({"BOGUS_PROFILE"}),
            media_type=NAS_MEDIA,
            slot="n1Message",
        )
        decision = self.gate.check(_nas_result(), bad)
        self._assert_rejected(decision, ProfileGateCode.EXPECTATION_INVALID)


# ---------------------------------------------------------------------------
# Action Boundary 集成：无 Observation / 无后继节点 / Owner mutation=0
# ---------------------------------------------------------------------------


class ActionBoundaryGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.successor = _SuccessorRecorder()
        self.package = _synthetic_package()
        self.gate = CodecResultGate(self.package)
        self.expectations = {
            NAS_CAPABILITY: _nas_expectation(),
            N2_CAPABILITY: _n2_expectation(),
        }

    def _boundary(self, driver: _FakeCodecDriver) -> ActionBoundary:
        manager = PluginManager(object())
        self.addCleanup(manager.shutdown_all)
        manager.register_driver(driver)
        return ActionBoundary(
            manager,
            plugin_id=PROVIDER_ID,
            capability_bindings={
                NAS_CAPABILITY: NAS_CALLABLE,
                N2_CAPABILITY: N2_CALLABLE,
            },
            codec_gate=self.gate,
            codec_expectations=self.expectations,
        )

    @staticmethod
    def _scope(capabilities: frozenset[str]) -> ActionScope:
        return ActionScope(
            run_id="gate-run",
            skill_id="gate-skill",
            catalog_generation=1,
            business_capabilities=capabilities,
            system_capabilities=frozenset(),
        )

    @staticmethod
    def _request(capability_id: str) -> ActionRequest:
        return ActionRequest(
            run_id="gate-run",
            catalog_generation=1,
            skill_id="gate-skill",
            capability_id=capability_id,
            arguments={},
            correlation_id="corr-1",
        )

    def test_allowed_result_produces_observation_and_successor_runs(self) -> None:
        driver = _FakeCodecDriver(_nas_result())
        boundary = self._boundary(driver)
        outcome = boundary.dispatch(
            self._request(NAS_CAPABILITY),
            self._scope(frozenset({NAS_CAPABILITY})),
            codec_invocation=CodecHostInvocation(
                "inv-gate-allow",
                (CodecHostInput("n1Message", NAS_MEDIA, NAS_D1_BYTES),),
            ),
        )
        self.assertEqual(outcome.status, ActionStatus.OBSERVATION)
        self.assertEqual(driver.invoke_calls, 1)
        # 后继节点只在 Observation 时执行；Owner mutation 仍为 0（READ only）。
        if outcome.status == ActionStatus.OBSERVATION:
            self.successor.successor(outcome)
        self.assertEqual(self.successor.successor_calls, 1)
        self.assertEqual(self.successor.owner_mutations, 0)

    def test_gate_rejection_blocks_observation_successor_and_mutation(self) -> None:
        driver = _FakeCodecDriver(_nas_result("PDU_SESSION_RELEASE_COMMAND"))
        boundary = self._boundary(driver)
        outcome = boundary.dispatch(
            self._request(NAS_CAPABILITY),
            self._scope(frozenset({NAS_CAPABILITY})),
            codec_invocation=CodecHostInvocation(
                "inv-gate-reject",
                (CodecHostInput("n1Message", NAS_MEDIA, NAS_D1_BYTES),),
            ),
        )
        self.assertEqual(outcome.status, ActionStatus.REJECTED)
        self.assertEqual(outcome.code, ProfileGateCode.PROFILE_MISMATCH)
        self.assertIsNone(outcome.observation)
        self.assertIsNotNone(outcome.invocation_id)
        if outcome.status == ActionStatus.OBSERVATION:
            self.successor.successor(outcome)
        self.assertEqual(self.successor.successor_calls, 0)
        self.assertEqual(self.successor.owner_mutations, 0)
        # 结果已从 Provider 返回，Gate 在消费边界拒绝；不重试。
        self.assertEqual(driver.invoke_calls, 1)

    def test_unauthorized_capability_is_rejected_before_provider_dispatch(self) -> None:
        driver = _FakeCodecDriver(_nas_result())
        boundary = self._boundary(driver)
        outcome = boundary.dispatch(
            self._request(NAS_CAPABILITY),
            self._scope(frozenset()),
        )
        self.assertEqual(outcome.status, ActionStatus.REJECTED)
        self.assertEqual(outcome.code, ActionRejectionCode.CAPABILITY_OUT_OF_SCOPE)
        self.assertIsNone(outcome.observation)
        self.assertEqual(driver.invoke_calls, 0)
        self.assertEqual(self.successor.successor_calls, 0)
        self.assertEqual(self.successor.owner_mutations, 0)

    def test_published_codec_capability_without_gate_fails_closed(self) -> None:
        """P1：可信契约中的 Codec READ 一旦绑定，缺 Gate 即拒绝构造。"""

        driver = _FakeCodecDriver(_nas_result())
        manager = PluginManager(object())
        self.addCleanup(manager.shutdown_all)
        manager.register_driver(driver)
        for capability_id, callable_id in (
            (NAS_CAPABILITY, NAS_CALLABLE),
            ("protocol.nas.5gsm.decode", "ca-client-tools.codec.nas.5gsm.decode"),
            # 即使 capability ID 与已发布 ID 不一致，已发布 Codec Callable 也不能
            # 降级为普通 Tool 派发。
            ("deployment.alias.codec.read", NAS_CALLABLE),
        ):
            with self.subTest(capability_id=capability_id, callable_id=callable_id):
                with self.assertRaises(ValueError):
                    ActionBoundary(
                        manager,
                        plugin_id=PROVIDER_ID,
                        capability_bindings={capability_id: callable_id},
                    )
        self.assertEqual(driver.invoke_calls, 0)


class ActionBoundaryCodecGuardTests(unittest.TestCase):
    """Guarded Codec READ：缺失 Gate/预期/上下文必须在派发前明确拒绝。"""

    def setUp(self) -> None:
        self.gate = CodecResultGate(_synthetic_package())
        self.expectations = {
            NAS_CAPABILITY: _nas_expectation(),
            N2_CAPABILITY: _n2_expectation(),
        }

    def _manager(self, driver: _FakeCodecDriver) -> PluginManager:
        manager = PluginManager(object())
        self.addCleanup(manager.shutdown_all)
        manager.register_driver(driver)
        return manager

    def _boundary(
        self,
        driver: _FakeCodecDriver,
        *,
        expectations: Mapping[str, CodecCallExpectation] | None = None,
        guarded: frozenset[str] | None = None,
        gate: CodecResultGate | None = None,
    ) -> ActionBoundary:
        return ActionBoundary(
            self._manager(driver),
            plugin_id=PROVIDER_ID,
            capability_bindings={
                NAS_CAPABILITY: NAS_CALLABLE,
                N2_CAPABILITY: N2_CALLABLE,
            },
            codec_gate=self.gate if gate is None else gate,
            codec_expectations=expectations,
            codec_guarded_capabilities=guarded,
        )

    @staticmethod
    def _scope(capabilities: frozenset[str] | None = None) -> ActionScope:
        return ActionScope(
            run_id="guard-run",
            skill_id="guard-skill",
            catalog_generation=1,
            business_capabilities=(
                frozenset({NAS_CAPABILITY}) if capabilities is None else capabilities
            ),
            system_capabilities=frozenset(),
        )

    @staticmethod
    def _request(capability_id: str = NAS_CAPABILITY) -> ActionRequest:
        return ActionRequest(
            run_id="guard-run",
            catalog_generation=1,
            skill_id="guard-skill",
            capability_id=capability_id,
            arguments={},
            correlation_id="guard-corr",
        )

    def test_guarded_capability_requires_gate_at_construction(self) -> None:
        driver = _FakeCodecDriver(_nas_result())
        with self.assertRaises(ValueError):
            ActionBoundary(
                self._manager(driver),
                plugin_id=PROVIDER_ID,
                capability_bindings={NAS_CAPABILITY: NAS_CALLABLE},
                codec_guarded_capabilities=frozenset({NAS_CAPABILITY}),
            )

    def test_guarded_capability_must_be_bound(self) -> None:
        driver = _FakeCodecDriver(_nas_result())
        with self.assertRaises(ValueError):
            ActionBoundary(
                self._manager(driver),
                plugin_id=PROVIDER_ID,
                capability_bindings={NAS_CAPABILITY: NAS_CALLABLE},
                codec_gate=self.gate,
                codec_guarded_capabilities=frozenset({N2_CAPABILITY}),
            )

    def test_missing_expectation_is_rejected_before_provider_invoke(self) -> None:
        driver = _FakeCodecDriver(_nas_result())
        boundary = self._boundary(
            driver,
            expectations=None,
            guarded=frozenset({NAS_CAPABILITY}),
        )
        outcome = boundary.dispatch(self._request(), self._scope())
        self.assertEqual(outcome.status, ActionStatus.REJECTED)
        self.assertEqual(
            outcome.code, ActionRejectionCode.CODEC_EXPECTATION_MISSING
        )
        self.assertIsNone(outcome.observation)
        self.assertEqual(driver.invoke_calls, 0)

    def test_missing_host_context_is_rejected_before_provider_invoke(self) -> None:
        driver = _FakeCodecDriver(_nas_result())
        boundary = self._boundary(
            driver,
            expectations=self.expectations,
            guarded=frozenset({NAS_CAPABILITY}),
        )
        outcome = boundary.dispatch(self._request(), self._scope())
        self.assertEqual(outcome.status, ActionStatus.REJECTED)
        self.assertEqual(
            outcome.code, ActionRejectionCode.CODEC_HOST_CONTEXT_MISSING
        )
        self.assertEqual(driver.invoke_calls, 0)

    def test_invalid_host_context_variants_are_rejected_before_invoke(self) -> None:
        driver = _FakeCodecDriver(_nas_result())
        boundary = self._boundary(
            driver,
            expectations=self.expectations,
            guarded=frozenset({NAS_CAPABILITY}),
        )
        valid_input = CodecHostInput("n1Message", NAS_MEDIA, NAS_D1_BYTES)
        variants = {
            "empty_inputs": CodecHostInvocation("inv-1"),
            "wrong_slot": CodecHostInvocation(
                "inv-1", (CodecHostInput("n2Message", NAS_MEDIA, NAS_D1_BYTES),)
            ),
            "wrong_media": CodecHostInvocation(
                "inv-1", (CodecHostInput("n1Message", NGAP_MEDIA, NAS_D1_BYTES),)
            ),
            "empty_bytes": CodecHostInvocation(
                "inv-1", (CodecHostInput("n1Message", NAS_MEDIA, b""),)
            ),
            "two_inputs": CodecHostInvocation(
                "inv-1", (valid_input, valid_input)
            ),
            "blank_invocation": CodecHostInvocation(
                " ", (valid_input,)
            ),
        }
        for name, context in variants.items():
            with self.subTest(name=name):
                outcome = boundary.dispatch(
                    self._request(), self._scope(), codec_invocation=context
                )
                self.assertEqual(outcome.status, ActionStatus.REJECTED)
                self.assertEqual(
                    outcome.code, ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID
                )
                self.assertEqual(driver.invoke_calls, 0)

    def test_host_context_on_unguarded_capability_is_rejected(self) -> None:
        driver = _FakeCodecDriver(_nas_result())
        manager = self._manager(driver)
        boundary = ActionBoundary(
            manager,
            plugin_id=PROVIDER_ID,
            capability_bindings={
                NAS_CAPABILITY: NAS_CALLABLE,
                "query.plain.read": "query.plain.read.callable",
            },
            codec_gate=self.gate,
            codec_expectations=self.expectations,
        )
        outcome = boundary.dispatch(
            ActionRequest(
                run_id="guard-run",
                catalog_generation=1,
                skill_id="guard-skill",
                capability_id="query.plain.read",
                arguments={},
                correlation_id="guard-corr",
            ),
            self._scope(frozenset({"query.plain.read"})),
            codec_invocation=CodecHostInvocation(
                "inv-1", (CodecHostInput("n1Message", NAS_MEDIA, NAS_D1_BYTES),)
            ),
        )
        self.assertEqual(outcome.status, ActionStatus.REJECTED)
        self.assertEqual(
            outcome.code, ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID
        )
        self.assertEqual(driver.invoke_calls, 0)

    def test_guarded_allowed_path_stages_bytes_and_returns_observation(self) -> None:
        driver = _FakeCodecDriver(_nas_result())
        boundary = self._boundary(
            driver,
            expectations=self.expectations,
            guarded=frozenset({NAS_CAPABILITY}),
        )
        outcome = boundary.dispatch(
            self._request(),
            self._scope(),
            codec_invocation=CodecHostInvocation(
                "inv-guard-1", (CodecHostInput("n1Message", NAS_MEDIA, NAS_D1_BYTES),)
            ),
        )
        self.assertEqual(outcome.status, ActionStatus.OBSERVATION)
        self.assertEqual(driver.invoke_calls, 1)
        self.assertEqual(
            driver.artifact_store.published,
            [("inv-guard-1", "n1Message", NAS_MEDIA, NAS_D1_BYTES)],
        )
        self.assertEqual(driver.invoke_kwargs[0]["invocation_id"], "inv-guard-1")

    def test_guarded_n2_allowed_path_injects_private_arguments(self) -> None:
        driver = _FakeCodecDriver(_n2_result())
        boundary = self._boundary(
            driver,
            expectations=self.expectations,
            guarded=frozenset({N2_CAPABILITY}),
        )
        outcome = boundary.dispatch(
            self._request(N2_CAPABILITY),
            self._scope(frozenset({N2_CAPABILITY})),
            codec_invocation=CodecHostInvocation(
                "inv-guard-n2",
                (CodecHostInput("n2Message", NGAP_MEDIA, b"\x00\x01"),),
                private_arguments={"n2_root": "PDUSessionResourceSetupRequestTransfer"},
            ),
        )
        self.assertEqual(outcome.status, ActionStatus.OBSERVATION)
        self.assertEqual(
            driver.invoke_kwargs[0]["private_arguments"],
            {"n2_root": "PDUSessionResourceSetupRequestTransfer"},
        )

    def test_guarded_profile_mismatch_is_rejected_after_result(self) -> None:
        driver = _FakeCodecDriver(_nas_result("PDU_SESSION_RELEASE_COMMAND"))
        boundary = self._boundary(
            driver,
            expectations=self.expectations,
            guarded=frozenset({NAS_CAPABILITY}),
        )
        outcome = boundary.dispatch(
            self._request(),
            self._scope(),
            codec_invocation=CodecHostInvocation(
                "inv-guard-2", (CodecHostInput("n1Message", NAS_MEDIA, NAS_D1_BYTES),)
            ),
        )
        self.assertEqual(outcome.status, ActionStatus.REJECTED)
        self.assertEqual(outcome.code, ProfileGateCode.PROFILE_MISMATCH)
        self.assertIsNone(outcome.observation)
        self.assertEqual(driver.invoke_calls, 1)

    # -- P1: Guard 不能依赖调用方显式配置 -------------------------------

    def test_guard_parameter_omitted_is_still_enforced(self) -> None:
        driver = _FakeCodecDriver(_nas_result())
        boundary = ActionBoundary(
            self._manager(driver),
            plugin_id=PROVIDER_ID,
            capability_bindings={
                NAS_CAPABILITY: NAS_CALLABLE,
                N2_CAPABILITY: N2_CALLABLE,
            },
            codec_gate=self.gate,
        )
        outcome = boundary.dispatch(self._request(), self._scope())
        self.assertEqual(outcome.status, ActionStatus.REJECTED)
        self.assertEqual(
            outcome.code, ActionRejectionCode.CODEC_EXPECTATION_MISSING
        )
        self.assertEqual(driver.invoke_calls, 0)

    def test_empty_guard_parameter_is_still_enforced(self) -> None:
        driver = _FakeCodecDriver(_nas_result())
        boundary = self._boundary(driver, guarded=frozenset())
        outcome = boundary.dispatch(self._request(), self._scope())
        self.assertEqual(outcome.status, ActionStatus.REJECTED)
        self.assertEqual(
            outcome.code, ActionRejectionCode.CODEC_EXPECTATION_MISSING
        )
        self.assertEqual(driver.invoke_calls, 0)

    def test_guard_set_missing_one_codec_capability_is_still_enforced(self) -> None:
        driver = _FakeCodecDriver(_n2_result())
        boundary = self._boundary(
            driver,
            expectations=self.expectations,
            guarded=frozenset({NAS_CAPABILITY}),
        )
        outcome = boundary.dispatch(
            self._request(N2_CAPABILITY),
            self._scope(frozenset({N2_CAPABILITY})),
        )
        self.assertEqual(outcome.status, ActionStatus.REJECTED)
        self.assertEqual(
            outcome.code, ActionRejectionCode.CODEC_HOST_CONTEXT_MISSING
        )
        self.assertEqual(driver.invoke_calls, 0)

    def test_normal_query_capability_keeps_original_behaviour(self) -> None:
        driver = _FakeCodecDriver(_nas_result())
        boundary = ActionBoundary(
            self._manager(driver),
            plugin_id=PROVIDER_ID,
            capability_bindings={
                NAS_CAPABILITY: NAS_CALLABLE,
                "query.plain.read": "query.plain.read.callable",
            },
            codec_gate=self.gate,
        )
        outcome = boundary.dispatch(
            ActionRequest(
                run_id="guard-run",
                catalog_generation=1,
                skill_id="guard-skill",
                capability_id="query.plain.read",
                arguments={"page": 0},
                correlation_id="guard-corr",
            ),
            self._scope(frozenset({"query.plain.read"})),
        )
        self.assertEqual(outcome.status, ActionStatus.OBSERVATION)
        self.assertEqual(driver.invoke_calls, 1)

    # -- P2: Host 暂存与 Driver 接管的材料所有权 -------------------------

    def test_staging_publish_failure_releases_only_own_invocation(self) -> None:
        driver = _FakeCodecDriver(_nas_result())
        driver.artifact_store.foreign_inputs["foreign-inv"] = (object(),)
        driver.artifact_store.fail_publish = RuntimeError("publish failed")
        boundary = self._boundary(
            driver,
            expectations=self.expectations,
            guarded=frozenset({NAS_CAPABILITY}),
        )
        outcome = boundary.dispatch(
            self._request(),
            self._scope(),
            codec_invocation=CodecHostInvocation(
                "inv-publish-fail",
                (CodecHostInput("n1Message", NAS_MEDIA, NAS_D1_BYTES),),
            ),
        )
        self.assertEqual(outcome.status, ActionStatus.REJECTED)
        self.assertEqual(outcome.code, ActionRejectionCode.PROVIDER_UNAVAILABLE)
        self.assertEqual(driver.invoke_calls, 0)
        self.assertEqual(
            [item[0] for item in driver.artifact_store.released],
            ["inv-publish-fail"],
        )
        self.assertEqual(driver.artifact_store.created, ["inv-publish-fail"])
        # 其它 Invocation 的材料未被触碰。
        self.assertIn("foreign-inv", driver.artifact_store.foreign_inputs)

    def test_foreign_invocation_materials_are_not_touched(self) -> None:
        driver = _FakeCodecDriver(_nas_result())
        driver.artifact_store.foreign_inputs["inv-foreign"] = (object(),)
        boundary = self._boundary(
            driver,
            expectations=self.expectations,
            guarded=frozenset({NAS_CAPABILITY}),
        )
        outcome = boundary.dispatch(
            self._request(),
            self._scope(),
            codec_invocation=CodecHostInvocation(
                "inv-foreign",
                (CodecHostInput("n1Message", NAS_MEDIA, NAS_D1_BYTES),),
            ),
        )
        self.assertEqual(outcome.status, ActionStatus.REJECTED)
        self.assertEqual(
            outcome.code, ActionRejectionCode.CODEC_HOST_CONTEXT_INVALID
        )
        self.assertEqual(driver.invoke_calls, 0)
        self.assertEqual(driver.artifact_store.created, [])
        self.assertEqual(driver.artifact_store.released, [])
        self.assertEqual(driver.artifact_store.published, [])

    def test_pre_dispatch_provider_failure_releases_staging(self) -> None:
        driver = _FakeCodecDriver(_nas_result())
        driver.fail_invoke = PluginError(
            PluginErrorCode.PLUGIN_NOT_READY, "provider is not READY"
        )
        boundary = self._boundary(
            driver,
            expectations=self.expectations,
            guarded=frozenset({NAS_CAPABILITY}),
        )
        outcome = boundary.dispatch(
            self._request(),
            self._scope(),
            codec_invocation=CodecHostInvocation(
                "inv-provider-fail",
                (CodecHostInput("n1Message", NAS_MEDIA, NAS_D1_BYTES),),
            ),
        )
        self.assertEqual(outcome.status, ActionStatus.REJECTED)
        self.assertEqual(outcome.code, ActionRejectionCode.PROVIDER_UNAVAILABLE)
        self.assertIsNone(outcome.observation)
        self.assertEqual(driver.invoke_calls, 1)
        self.assertEqual(
            [item[0] for item in driver.artifact_store.released],
            ["inv-provider-fail"],
        )

    def test_driver_terminal_error_is_not_released_by_boundary(self) -> None:
        driver = _FakeCodecDriver(_nas_result())
        driver.terminal_status = ToolStatus.ERROR
        boundary = self._boundary(
            driver,
            expectations=self.expectations,
            guarded=frozenset({NAS_CAPABILITY}),
        )
        outcome = boundary.dispatch(
            self._request(),
            self._scope(),
            codec_invocation=CodecHostInvocation(
                "inv-terminal",
                (CodecHostInput("n1Message", NAS_MEDIA, NAS_D1_BYTES),),
            ),
        )
        self.assertEqual(outcome.status, ActionStatus.FAILED)
        self.assertEqual(driver.invoke_calls, 1)
        # Driver 已接管终态清理；边界不得再释放同一 Invocation。
        self.assertEqual(driver.artifact_store.released, [])

    def test_create_failure_does_not_release_existing_state(self) -> None:
        driver = _FakeCodecDriver(_nas_result())
        driver.artifact_store.fail_create = RuntimeError("already completed")
        boundary = self._boundary(
            driver,
            expectations=self.expectations,
            guarded=frozenset({NAS_CAPABILITY}),
        )
        outcome = boundary.dispatch(
            self._request(),
            self._scope(),
            codec_invocation=CodecHostInvocation(
                "inv-create-fail",
                (CodecHostInput("n1Message", NAS_MEDIA, NAS_D1_BYTES),),
            ),
        )
        self.assertEqual(outcome.status, ActionStatus.REJECTED)
        self.assertEqual(outcome.code, ActionRejectionCode.PROVIDER_UNAVAILABLE)
        self.assertEqual(driver.artifact_store.released, [])
        self.assertEqual(driver.invoke_calls, 0)


if __name__ == "__main__":
    unittest.main()
