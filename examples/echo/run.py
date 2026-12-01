"""SR-008 SKILL.md-only Echo 真实 Host 端到端启动器。

本启动器只组合已合入 main 的真实模块，不 mock 被测链路：

- 真实 ``SkillImporter`` → ``SkillCatalog`` → ``SkillResolver``；
- 真实 F01 ``Host`` 执行唯一一次模型调用（``Host`` 的 ``run_id_factory``
  返回 Resolver 已绑定的 Run ID，Run 身份不分叉）；
- 唯一 ``PluginManager`` 启动真实 Go Echo Plugin 子进程，Event 由该进程的
  ``ingress.event`` 产生，Delivery 也回到同一 ``plugin_id``；
- 模型只来自 ``examples/echo/scenarios/model.json`` 的有序脚本，不使用真实
  Provider，也不读取凭据或网络。

流程固定为 Request → Skill Selection → Execution → Result → Response：Event
ingress 回调内完成选择与执行，Response 阶段在 ingress 返回后显式执行，避免
在同一个 Plugin IPC reader 线程上等待 ``delivery.result``。

场景：

- ``guide``：SKILL.md-only ``echo-guide`` 交付 ``{"text": "hello"}``；
  交付前先做错 correlation 负例探针（IPC=0），随后恰好一次文本 Delivery。
- ``denied``：模型提议未授权业务 Capability，Action Boundary 在 IPC 前拒绝。
- ``unsupported``：模型返回不支持的结果种类，拒绝且无 Delivery。
- ``exhausted``：模型脚本耗尽，Host 以 ``MODEL_CLIENT_FAILED`` 失败。
- ``selection-outside-candidates``：选择模型返回候选集外的 Skill，Resolver
  在执行前拒绝（模型调用 0）。
- ``delivery-failure``：Go Plugin 以 test-only ``wrong-delivery-id`` 故障响应
  错误 deliveryId；Host 侧等待超时并把 Delivery 收敛为 ``unknown``。

``deterministic`` / ``guided`` 依赖正式 1.6.0 Echo Assurance Bundle 与
Echo Interface Package，当前未发布：启动器明确返回 BLOCKED（退出码 1），
不伪造 Assurance Artifact，也不调用 Compiler。

退出码：全部必需断言通过返回 0；运行错误、超时或证据缺失返回 1；非法 CLI
由 argparse 返回 2。``all`` 对每个 SKILL.md-only 场景启动新的 Host 与 Go
Plugin 子进程。

运行方式（从仓根，``PYTHONPATH`` 指向本仓 ``src``）::

    python -m examples.echo.run --scenario all \
        --model-fixture examples/echo/scenarios/model.json \
        --plugin examples/echo/plugin/plugin.yaml \
        --skills examples/echo/skills --timeout 30
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ca_agent_next.contracts import Event, HostError, HostResult
from ca_agent_next.host import Host
from ca_agent_next.plugins import PluginManager, PluginProcess, PluginTimeouts, load_manifest
from ca_agent_next.plugins.errors import PluginError
from ca_agent_next.runtime import ActionRejectionCode
from ca_agent_next.skills import (
    EXECUTION_MODE_LLM_GUIDED,
    ResolverErrorCode,
    SkillCatalog,
    SkillImporter,
    SkillResolver,
    derive_available_modes,
)

from examples.echo.fixture_model import (
    FixtureRunFacts,
    ScenarioModel,
    SequentialRunIds,
    SkillMdOnlySchemaQualifier,
    SkillMdOnlyWhenEvaluator,
    load_model_fixture,
    load_run_facts,
)
from examples.echo.host_pipeline import EchoIngressPipeline
from examples.echo.skill_only import (
    EchoCode,
    EchoDeliveryAttempt,
    EchoSkillOnlyVertical,
    EchoStatus,
)

__all__ = [
    "BLOCKED_SCENARIOS",
    "SCENARIO_ORDER",
    "main",
    "run",
]

_SCHEMA_VERSION = 1
_EVIDENCE_KIND = "sr-008-echo-skill-md-only-host-e2e"

SCENARIO_ORDER = (
    "guide",
    "denied",
    "unsupported",
    "exhausted",
    "selection-outside-candidates",
    "delivery-failure",
)

#: 需要正式发布物才能运行的场景；本启动器不伪造这些输入。
BLOCKED_SCENARIOS: Mapping[str, str] = {
    "deterministic": (
        "AC-008-02 requires the formal 1.6.0 Echo Assurance Bundle and "
        "Compiler Verify; the same bundle is not published in SR-027 yet"
    ),
    "guided": (
        "AC-008-03 requires the same formal 1.6.0 Echo Assurance Bundle and "
        "Echo Interface Package; those deployment artifacts are not published"
    ),
}

#: 只有 ``delivery-failure`` 需要复制包并注入 test-only Plugin 故障参数。
_SCENARIO_PLUGIN_ARGS: Mapping[str, tuple[str, ...]] = {
    "delivery-failure": ("--fault=wrong-delivery-id",),
}

_ACK_ACCEPTED = "accepted"
_ACK_REJECTED = "rejected"


class ScenarioFailure(Exception):
    """场景的必需断言失败；携带安全、可直接写入证据的说明。"""


class _HostSlot:
    """PluginManager 构造期与 pipeline 之间的晚绑定句柄。

    Manager 需要 host 对象先于 vertical/pipeline 存在，而 vertical 又需要
    Manager。该句柄只做委托，不实现任何 Host、Router 或 IPC 逻辑。
    """

    __slots__ = ("_pipeline",)

    def __init__(self) -> None:
        self._pipeline: EchoIngressPipeline | None = None

    def attach(self, pipeline: EchoIngressPipeline) -> None:
        if type(pipeline) is not EchoIngressPipeline:
            raise ValueError("host slot requires the echo ingress pipeline")
        if self._pipeline is not None:
            raise ValueError("host slot is already attached")
        self._pipeline = pipeline

    def handle_event(self, event: Event) -> HostResult:
        if self._pipeline is None:
            raise HostError("EVENT_INVALID", "event is invalid")
        return self._pipeline.handle_event(event)


class _Expectation:
    """一个场景的必需断言集合。"""

    __slots__ = (
        "ack_disposition",
        "delivery_attempt_code",
        "delivery_dispatches",
        "delivery_expected",
        "delivery_status",
        "model_calls",
        "new_runs",
        "outcome_code",
        "outcome_status",
        "probe_wrong_correlation",
        "selection_calls",
        "tool_dispatches",
    )

    def __init__(
        self,
        *,
        outcome_status: str,
        outcome_code: str,
        delivery_expected: bool,
        delivery_attempt_code: str,
        delivery_status: str | None = None,
        model_calls: int,
        selection_calls: int,
        new_runs: int,
        tool_dispatches: int = 0,
        delivery_dispatches: int = 0,
        ack_disposition: str = _ACK_ACCEPTED,
        probe_wrong_correlation: bool = False,
    ) -> None:
        self.outcome_status = outcome_status
        self.outcome_code = outcome_code
        self.delivery_expected = delivery_expected
        self.delivery_attempt_code = delivery_attempt_code
        self.delivery_status = delivery_status
        self.model_calls = model_calls
        self.selection_calls = selection_calls
        self.new_runs = new_runs
        self.tool_dispatches = tool_dispatches
        self.delivery_dispatches = delivery_dispatches
        self.ack_disposition = ack_disposition
        self.probe_wrong_correlation = probe_wrong_correlation


_EXPECTATIONS: Mapping[str, _Expectation] = {
    "guide": _Expectation(
        outcome_status=EchoStatus.DELIVERED,
        outcome_code=EchoCode.TEXT_DELIVERED,
        delivery_expected=True,
        delivery_attempt_code=EchoCode.TEXT_DELIVERED,
        delivery_status="delivered",
        model_calls=1,
        selection_calls=1,
        new_runs=1,
        delivery_dispatches=1,
        probe_wrong_correlation=True,
    ),
    "denied": _Expectation(
        outcome_status=EchoStatus.REJECTED,
        outcome_code=ActionRejectionCode.CAPABILITY_OUT_OF_SCOPE,
        delivery_expected=False,
        delivery_attempt_code=EchoCode.DELIVERY_FAILED,
        model_calls=1,
        selection_calls=1,
        new_runs=1,
    ),
    "unsupported": _Expectation(
        outcome_status=EchoStatus.REJECTED,
        outcome_code=EchoCode.MODEL_PROPOSAL_UNSUPPORTED,
        delivery_expected=False,
        delivery_attempt_code=EchoCode.DELIVERY_FAILED,
        model_calls=1,
        selection_calls=1,
        new_runs=1,
    ),
    "exhausted": _Expectation(
        outcome_status=EchoStatus.REJECTED,
        outcome_code="MODEL_CLIENT_FAILED",
        delivery_expected=False,
        delivery_attempt_code=EchoCode.DELIVERY_FAILED,
        model_calls=1,
        selection_calls=1,
        new_runs=1,
        ack_disposition=_ACK_REJECTED,
    ),
    "selection-outside-candidates": _Expectation(
        outcome_status=EchoStatus.REJECTED,
        outcome_code=ResolverErrorCode.MODEL_SELECTION_OUTSIDE_CANDIDATES,
        delivery_expected=False,
        delivery_attempt_code=EchoCode.DELIVERY_FAILED,
        model_calls=0,
        selection_calls=1,
        new_runs=0,
        ack_disposition=_ACK_REJECTED,
    ),
    "delivery-failure": _Expectation(
        # 执行阶段已产出 result-ready；失败的只是显式 Response 阶段。
        outcome_status=EchoStatus.RESULT_READY,
        outcome_code=EchoCode.RESULT_READY,
        delivery_expected=True,
        delivery_attempt_code=EchoCode.DELIVERY_FAILED,
        delivery_status="unknown",
        model_calls=1,
        selection_calls=1,
        new_runs=1,
        delivery_dispatches=1,
    ),
}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="examples.echo.run",
        description=(
            "SR-008 SKILL.md-only Echo real Host E2E launcher. "
            "deterministic/guided require unpublished formal 1.6.0 Echo assets."
        ),
        allow_abbrev=False,
    )
    parser.add_argument(
        "--scenario",
        required=True,
        choices=[*SCENARIO_ORDER, "all", *sorted(BLOCKED_SCENARIOS)],
        help="scenario to run; each scenario starts a fresh Host and Go Plugin",
    )
    parser.add_argument(
        "--model-fixture",
        required=True,
        help="ordered model/selection fixture JSON",
    )
    parser.add_argument(
        "--plugin",
        required=True,
        help="real Go Echo Plugin package directory or plugin.yaml",
    )
    parser.add_argument(
        "--skills",
        required=True,
        help="directory containing the echo-guide SKILL.md-only package",
    )
    parser.add_argument(
        "--interface",
        default=None,
        help=(
            "formal Echo Interface Package root; only consumed by the blocked "
            "Assurance scenarios"
        ),
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="startup/ingress/delivery deadline in seconds (default 30)",
    )
    parser.add_argument(
        "--evidence-out",
        default=None,
        help="optional path for the complete JSON evidence object",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        _write_error("CLI_USAGE_ERROR", "--timeout must be a positive finite number")
        return 2
    return run(args)


def run(args: argparse.Namespace) -> int:
    """执行选定场景并输出证据；返回进程退出码。"""
    if args.scenario in BLOCKED_SCENARIOS:
        evidence = {
            "schemaVersion": _SCHEMA_VERSION,
            "kind": _EVIDENCE_KIND,
            "status": "BLOCKED",
            "scenario": args.scenario,
            "blockedBy": BLOCKED_SCENARIOS[args.scenario],
            "interfaceProvided": args.interface is not None,
            "testedSha": _tested_sha(),
            "environment": _environment(),
            "note": (
                "No Assurance Bundle, Echo Interface Package or Compiler "
                "Verify was produced or simulated for this scenario."
            ),
        }
        _emit(evidence, args.evidence_out)
        return 1

    fixture_path = Path(args.model_fixture)
    plugin_path = Path(args.plugin)
    skills_root = Path(args.skills)
    for label, path in (
        ("model fixture", fixture_path),
        ("plugin package", plugin_path),
        ("skills directory", skills_root),
    ):
        if not path.exists():
            _write_error("PATH_NOT_FOUND", f"{label} does not exist: {path}")
            return 1

    try:
        model_document = load_model_fixture(fixture_path)
        run_facts_document = load_run_facts(fixture_path.parent / "run-facts.json")
    except Exception as exc:  # noqa: BLE001 - 夹具错误必须给出稳定诊断
        _write_error(
            "FIXTURE_INVALID",
            f"cannot load Echo fixtures: {type(exc).__name__}: {exc}",
        )
        return 1

    scenarios = SCENARIO_ORDER if args.scenario == "all" else (args.scenario,)
    results = []
    for name in scenarios:
        spec = model_document["scenarios"].get(name)
        if spec is None:
            results.append(
                _failed_evidence(
                    name,
                    f"model fixture has no scenario {name!r}",
                    args,
                )
            )
            continue
        results.append(
            _run_scenario(
                name,
                spec,
                args=args,
                run_facts_document=run_facts_document,
                skills_root=skills_root,
                plugin_path=plugin_path,
            )
        )

    status = "PASS" if all(item["status"] == "PASS" for item in results) else "FAIL"
    aggregate = {
        "schemaVersion": _SCHEMA_VERSION,
        "kind": _EVIDENCE_KIND,
        "status": status,
        "scenario": args.scenario,
        "mode": EXECUTION_MODE_LLM_GUIDED,
        "testedSha": _tested_sha(),
        "environment": _environment(),
        "skillsRoot": str(skills_root.resolve()),
        "pluginPath": str(plugin_path.resolve()),
        "interfaceProvided": args.interface is not None,
        "interfaceConsumed": False,
        "compilerInvocations": 0,
        "assuranceArtifacts": "NONE",
        "scenarios": results,
    }
    _emit(aggregate, args.evidence_out)
    return 0 if status == "PASS" else 1


# ---------------------------------------------------------------------------
# 单场景执行
# ---------------------------------------------------------------------------


def _run_scenario(
    name: str,
    spec: Mapping[str, Any],
    *,
    args: argparse.Namespace,
    run_facts_document: Mapping[str, Any],
    skills_root: Path,
    plugin_path: Path,
) -> dict[str, Any]:
    expectation = _EXPECTATIONS[name]
    work_dir = Path(tempfile.mkdtemp(prefix=f"echo-e2e-{name}-"))
    model = ScenarioModel(name, spec)
    evidence: dict[str, Any] = {
        "scenario": name,
        "mode": EXECUTION_MODE_LLM_GUIDED,
        "status": "FAIL",
        "checks": [],
        "error": None,
        "request": None,
        "selection": None,
        "execution": None,
        "run": None,
        "result": None,
        "response": None,
        "counts": None,
        "plugin": None,
        "cleanup": None,
    }
    manager: PluginManager | None = None
    process: PluginProcess | None = None
    checks: list[dict[str, Any]] = evidence["checks"]

    def record(ok: bool, label: str, detail: object = None) -> None:
        checks.append({"check": label, "ok": bool(ok), "detail": detail})

    try:
        candidate = SkillImporter.import_package(skills_root / "echo-guide")
        catalog = SkillCatalog()
        generation = catalog.activate([candidate])
        schema_qualifier = SkillMdOnlySchemaQualifier()
        when_evaluator = SkillMdOnlyWhenEvaluator()
        run_facts = FixtureRunFacts(run_facts_document)
        run_ids = SequentialRunIds()
        resolver = SkillResolver(
            catalog,
            schema_qualifier=schema_qualifier,
            when_evaluator=when_evaluator,
            selection_model=model,
            run_facts=run_facts,
            run_ids=run_ids,
        )

        hosts: list[dict[str, Any]] = []

        def host_factory(run_id: str) -> Host:
            # Run 身份由 Resolver 先行绑定；Host 只经 run_id_factory 接收它。
            host = Host(model, run_id_factory=lambda bound=run_id: bound)
            hosts.append({"runId": run_id, "hostClass": type(host).__name__})
            return host

        host_slot = _HostSlot()
        manager = PluginManager(host_slot, timeouts=_plugin_timeouts(args.timeout))
        vertical = EchoSkillOnlyVertical(
            resolver=resolver,
            model=model,
            plugin_manager=manager,
            plugin_id="example.echo",
            event_type="echo.request",
            host_factory=host_factory,
            defer_response=True,
        )
        pipeline = EchoIngressPipeline(vertical)
        host_slot.attach(pipeline)

        package: Path = plugin_path
        fault_args = _SCENARIO_PLUGIN_ARGS.get(name, ())
        if fault_args:
            package = _materialize_plugin(plugin_path, fault_args, work_dir)

        started = time.monotonic()
        process = manager.start(package)
        evidence["plugin"] = {
            "pluginId": process.plugin_id,
            "pid": process.pid,
            "extensions": sorted(process.extensions),
            "packageRoot": str(process.manifest.package_root),
            "executable": str(process.manifest.executable_path),
            "args": list(process.manifest.args),
            "testOnlyFault": list(fault_args),
        }
        record(process.extensions == frozenset({"event.ingress", "event.delivery", "tools"}),
               "plugin exposes event.ingress + event.delivery + tools",
               sorted(process.extensions))

        received = process.wait_for_ingress(1, timeout=args.timeout)
        evidence["plugin"]["ingressWaitSeconds"] = round(time.monotonic() - started, 3)
        record(received, "plugin ingress event received before timeout")
        if not received:
            raise ScenarioFailure("plugin did not deliver an ingress event before the timeout")

        outcome = pipeline.last_outcome
        record(outcome is not None, "vertical outcome recorded for the ingress event")
        if outcome is None:
            raise ScenarioFailure("no vertical outcome was recorded")

        request_event = pipeline.last_event
        assert request_event is not None
        evidence["request"] = {
            "eventId": request_event.event_id,
            "ingressId": request_event.ingress_id,
            "eventType": request_event.event_type,
            "externalRequestId": request_event.external_request_id,
            "correlationId": (pipeline.last_envelope.correlation_id
                              if pipeline.last_envelope is not None else None),
            "responseChannelId": request_event.response_channel_id,
            "payload": dict(request_event.payload),
            "source": dict(request_event.source),
        }
        if model.selection_requests:
            selection_request = model.selection_requests[0]
            evidence["selection"] = {
                "reason": selection_request.reason,
                "catalogGeneration": selection_request.catalog_generation,
                "eventType": selection_request.event_type,
                "candidates": [item.skill_id for item in selection_request.candidates],
                "selectedSkillId": outcome.skill_id,
                "selectionCalls": model.selection_calls,
            }
        evidence["execution"] = {
            "hostClass": "Host",
            "hostInstances": hosts,
            "modelProposals": model.propose_calls,
            "modelRequestRunIds": [
                request.run.run_id for request in model.requests
            ],
        }

        if outcome.run_id is not None:
            run = resolver.get_run(outcome.run_id)
            evidence["run"] = {
                "runId": run.run_id,
                "skillId": run.skill_id,
                "catalogGeneration": run.catalog_generation,
                "artifactRef": run.artifact_ref,
                "nodePosition": run.node_position,
                "availableModes": list(derive_available_modes(candidate)),
                "ended": run.ended,
            }
        record(model.selection_calls == expectation.selection_calls,
               "skill selection calls", model.selection_calls)
        record(model.propose_calls == expectation.model_calls,
               "model proposal calls", model.propose_calls)
        record(run_ids.calls == expectation.new_runs,
               "new Runs", run_ids.calls)
        record(run_facts.binds == expectation.new_runs,
               "Run fact binds", run_facts.binds)
        record(process.tool_dispatches == expectation.tool_dispatches,
               "Tool dispatches", process.tool_dispatches)
        record(len(hosts) == (1 if expectation.model_calls else 0),
               "F01 Host instances used", len(hosts))
        record(process.protocol_violations == 0,
               "plugin protocol violations", process.protocol_violations)

        ingress = process.ingress_records[0] if process.ingress_records else None
        record(ingress is not None and ingress.ack_payload.get("disposition")
               == expectation.ack_disposition,
               "ingress.ack disposition",
               None if ingress is None else ingress.ack_payload)

        # -- 响应阶段（Result → Response） --------------------------------
        probe: EchoDeliveryAttempt | None = None
        if expectation.probe_wrong_correlation:
            probe = pipeline.probe_wrong_correlation()
            record(probe is not None, "wrong-correlation probe executed")
            if probe is not None:
                record(not probe.delivered, "wrong-correlation probe rejected")
                record(probe.code == EchoCode.RESPONSE_CORRELATION_MISMATCH,
                       "wrong-correlation probe code", probe.code)
                record(probe.delivery is None, "wrong-correlation probe dispatched 0 deliveries")
            record(process.delivery_dispatches == 0,
                   "Delivery dispatches before valid response", process.delivery_dispatches)

        attempt: EchoDeliveryAttempt | None = None
        if expectation.delivery_expected:
            attempt = pipeline.respond()
            record(attempt is not None, "explicit response stage executed")
            if attempt is not None:
                record(attempt.delivered == (expectation.delivery_status == "delivered"),
                       "delivery delivered flag", attempt.delivered)
                record(attempt.code == expectation.delivery_attempt_code,
                       "delivery code", attempt.code)
                record(attempt.delivery is not None
                       and attempt.delivery.status == expectation.delivery_status,
                       "delivery terminal status",
                       None if attempt.delivery is None else attempt.delivery.status)
        else:
            record(process.delivery_dispatches == 0,
                   "no Delivery for rejected result", process.delivery_dispatches)

        # 响应阶段完成后读取垂直切片的真实终态（result-ready → delivered）。
        final_outcome = pipeline.last_outcome or outcome
        record(final_outcome.status == expectation.outcome_status,
               "vertical outcome status", final_outcome.status)
        record(final_outcome.code == expectation.outcome_code,
               "vertical outcome code", final_outcome.code)
        evidence["result"] = {
            "status": final_outcome.status,
            "code": final_outcome.code,
            "text": final_outcome.text,
            "actionStatus": (
                None if final_outcome.action is None else final_outcome.action.status
            ),
            "actionCode": (
                None if final_outcome.action is None else final_outcome.action.code
            ),
            "invocationId": (
                None if final_outcome.action is None
                else final_outcome.action.invocation_id
            ),
            "proposalKind": (
                None if final_outcome.proposal is None
                else final_outcome.proposal.kind
            ),
        }

        evidence["response"] = None if attempt is None else {
            "delivered": attempt.delivered,
            "code": attempt.code,
            "deliveryId": None if attempt.delivery is None else attempt.delivery.delivery_id,
            "responseObligationId": (
                None if attempt.delivery is None
                else attempt.delivery.response_obligation_id
            ),
            "status": None if attempt.delivery is None else attempt.delivery.status,
            "statusCode": None if attempt.delivery is None else attempt.delivery.status_code,
            "body": (
                {"text": final_outcome.text}
                if final_outcome.text is not None
                else None
            ),
        }

        record(process.delivery_dispatches == expectation.delivery_dispatches,
               "Delivery dispatch count", process.delivery_dispatches)

        evidence["counts"] = {
            "eventIngress": len(process.ingress_records),
            "skillSelections": model.selection_calls,
            "modelProposals": model.propose_calls,
            "toolDispatches": process.tool_dispatches,
            "deliveryDispatches": process.delivery_dispatches,
            "newRuns": run_ids.calls,
            "mutationDispatches": 0,
            "compilerInvocations": 0,
        }
        record(process.tool_dispatches == expectation.tool_dispatches,
               "Tool dispatch count on the real IPC channel",
               process.tool_dispatches)
        record(not any(
                   frame.frame.get("type") == "tools.invoke"
                   for frame in process.frames
               ),
               "no tools.invoke frame on the real IPC channel")

        evidence["plugin"]["frames"] = _frame_summary(process)
        evidence["plugin"]["diagnostics"] = list(process.diagnostics)[-8:]
    except ScenarioFailure as exc:
        evidence["error"] = str(exc)
    except PluginError as exc:
        evidence["error"] = f"PluginError: {exc.code}: {exc.message}"
        if evidence.get("plugin") is None:
            evidence["plugin"] = {
                "startError": exc.code,
                "startErrorMessage": exc.message,
            }
        traceback.print_exc()
    except Exception as exc:  # noqa: BLE001 - 证据必须记录任何运行异常
        evidence["error"] = f"{type(exc).__name__}: {exc}"
        traceback.print_exc()
    finally:
        cleanup: dict[str, Any] = {
            "hostPid": os.getpid(),
            "tempDir": str(work_dir),
        }
        if manager is not None:
            try:
                manager.shutdown_all()
            except Exception as exc:  # noqa: BLE001 - 清理失败写入证据
                cleanup["shutdownError"] = f"{type(exc).__name__}: {exc}"
        if process is not None:
            cleanup["pluginExited"] = process.wait_for_exit(args.timeout)
            cleanup["pluginExitCode"] = process.exit_code
            cleanup["pluginState"] = process.state.value
            cleanup["pendingOperations"] = process.pending_count
            cleanup["shutdownInFlight"] = process.shutdown_in_flight
            shutdown = _shutdown_handshake_summary(process)
            cleanup["shutdownHandshake"] = shutdown
            diagnostics = list(process.diagnostics)
            if shutdown["correlationMatched"]:
                cleanup["terminationMode"] = "graceful-shutdown"
            elif any(
                item == "PROCESS_ABORTED request timeout (delivery.dispatch)"
                for item in diagnostics
            ):
                cleanup["terminationMode"] = "request-timeout-abort"
            else:
                cleanup["terminationMode"] = "unconfirmed"
            plugin_evidence = evidence.get("plugin")
            if isinstance(plugin_evidence, dict):
                # Include shutdown frames and post-timeout diagnostics, not only
                # the frames observed before the cleanup phase.
                plugin_evidence["frames"] = _frame_summary(process)
                plugin_evidence["diagnostics"] = diagnostics[-8:]
        shutil.rmtree(work_dir, ignore_errors=True)
        cleanup["tempDirRemoved"] = not work_dir.exists()
        evidence["cleanup"] = cleanup

    if evidence["error"] is None:
        record(bool(evidence["cleanup"].get("pluginExited")),
               "plugin process exited")
        record(bool(evidence["cleanup"].get("tempDirRemoved")),
               "temporary work directory removed")
        handshake = evidence["cleanup"].get("shutdownHandshake", {})
        if name == "delivery-failure":
            record(evidence["cleanup"].get("pluginExitCode") is not None,
                   "faulted plugin has a recorded exit code",
                   evidence["cleanup"].get("pluginExitCode"))
            record(evidence["cleanup"].get("terminationMode") == "request-timeout-abort",
                   "delivery timeout uses the request-timeout abort path",
                   evidence["cleanup"].get("terminationMode"))
            record(
                handshake.get("requestCount") == 0
                and handshake.get("replyCount") == 0
                and not handshake.get("correlationMatched"),
                "delivery timeout is not reported as a graceful shutdown handshake",
                handshake,
            )
        else:
            record(evidence["cleanup"].get("pluginExitCode") == 0,
                   "plugin exit code is 0",
                   evidence["cleanup"].get("pluginExitCode"))
            record(evidence["cleanup"].get("terminationMode") == "graceful-shutdown",
                   "plugin completed graceful shutdown",
                   evidence["cleanup"].get("terminationMode"))
            record(
                handshake.get("requestCount") == 1
                and handshake.get("replyCount") == 1
                and handshake.get("correlationMatched"),
                "host.shutdown is acknowledged by correlated plugin.stopped",
                handshake,
            )
        record(all(item["ok"] for item in checks), "all scenario checks passed")

    evidence["status"] = (
        "PASS" if evidence["error"] is None and all(item["ok"] for item in checks)
        else "FAIL"
    )
    if evidence["status"] != "PASS":
        _write_error(
            "SCENARIO_FAILED",
            f"{name}: "
            + (evidence["error"] or "; ".join(
                item["check"] for item in checks if not item["ok"]
            )),
        )
    return evidence


# ---------------------------------------------------------------------------
# 资源、证据与环境辅助
# ---------------------------------------------------------------------------


def _plugin_timeouts(timeout: float) -> PluginTimeouts:
    return PluginTimeouts(
        start=timeout,
        request=timeout,
        cancel=timeout,
        shutdown=timeout,
        terminate=max(1.0, min(3.0, timeout)),
        grace_ms=200,
    )


def _materialize_plugin(
    plugin_path: Path,
    extra_args: tuple[str, ...],
    work_dir: Path,
) -> Path:
    """复制真实包并只改 ``process.args``，用于 test-only Plugin 故障注入。

    可执行文件从原包精确复制（保留 Windows ``.exe`` 解析），不重新编译。
    """
    manifest_path = plugin_path
    if manifest_path.is_dir():
        manifest_path = manifest_path / "plugin.yaml"
    manifest = load_manifest(manifest_path)
    destination = work_dir / "plugin-package"
    shutil.copytree(
        manifest.package_root,
        destination,
        ignore=shutil.ignore_patterns("bin"),
    )
    relative_executable = manifest.executable_path.relative_to(manifest.package_root)
    target_executable = destination / relative_executable
    target_executable.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(manifest.executable_path, target_executable)

    manifest_text = (destination / "plugin.yaml").read_text(encoding="utf-8")
    arguments = ["serve", *extra_args]
    replacement = "  args:\n" + "".join(
        f"    - {json.dumps(argument)}\n" for argument in arguments
    )
    updated, count = re.subn(
        r"(?m)^  args: \[.*\]$",
        replacement.rstrip("\n"),
        manifest_text,
    )
    if count != 1:
        raise ScenarioFailure(
            "plugin manifest has no flow-style process.args line to replace"
        )
    (destination / "plugin.yaml").write_text(updated, encoding="utf-8")
    return destination


def _frame_summary(process: PluginProcess) -> list[dict[str, Any]]:
    summary: list[dict[str, Any]] = []
    for record in process.frames:
        frame = record.frame
        payload = frame.get("payload")
        identity = None
        if isinstance(payload, Mapping):
            identity = {
                key: payload[key]
                for key in (
                    "eventId",
                    "invocationId",
                    "deliveryId",
                    "responseObligationId",
                    "responseChannelId",
                    "callableId",
                    "disposition",
                    "inFlightCount",
                )
                if key in payload
            }
        summary.append(
            {
                "direction": record.direction,
                "type": frame.get("type"),
                "messageId": frame.get("messageId"),
                "correlationId": frame.get("correlationId"),
                "identity": identity,
            }
        )
    return summary


def _failed_evidence(name: str, message: str, args: argparse.Namespace) -> dict[str, Any]:
    _write_error("SCENARIO_FAILED", f"{name}: {message}")
    return {
        "scenario": name,
        "status": "FAIL",
        "checks": [],
        "error": message,
        "cleanup": {"tempDirRemoved": True, "pluginExited": True},
        "testedSha": _tested_sha(),
        "environment": _environment(),
        "interfaceProvided": args.interface is not None,
    }


def _environment() -> dict[str, Any]:
    return {
        "python": sys.version.split()[0],
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "goVersion": _go_version(),
    }


def _go_version() -> str | None:
    executable = shutil.which("go")
    if executable is None:
        return None
    try:
        completed = subprocess.run(
            [executable, "version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return completed.stdout.strip() or None


def _shutdown_handshake_summary(process: PluginProcess) -> dict[str, Any]:
    """从真实 IPC 帧核对 host.shutdown 与 plugin.stopped 的关联。"""
    frames = process.frames
    requests = [
        record.frame
        for record in frames
        if record.direction == "host->plugin"
        and record.frame.get("type") == "host.shutdown"
    ]
    replies = [
        record.frame
        for record in frames
        if record.direction == "plugin->host"
        and record.frame.get("type") == "plugin.stopped"
    ]
    matched = any(
        reply.get("correlationId") == request.get("messageId")
        for request in requests
        for reply in replies
    )
    return {
        "requestCount": len(requests),
        "replyCount": len(replies),
        "correlationMatched": matched,
        "requestMessageIds": [item.get("messageId") for item in requests],
        "replyCorrelationIds": [item.get("correlationId") for item in replies],
    }


def _tested_sha() -> str | None:
    repository = Path(__file__).resolve().parents[2]
    try:
        completed = subprocess.run(
            ["git", "-C", str(repository), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    return completed.stdout.strip() or None


def _write_error(code: str, message: str) -> None:
    line = json.dumps(
        {
            "schema_version": _SCHEMA_VERSION,
            "error": {"code": code, "message": message},
        },
        separators=(",", ":"),
        ensure_ascii=False,
    )
    sys.stderr.write(line + "\n")


def _emit(evidence: Mapping[str, Any], evidence_out: str | None) -> None:
    encoded = json.dumps(evidence, ensure_ascii=False, separators=(",", ":"))
    sys.stdout.write(encoded + "\n")
    sys.stdout.flush()
    if evidence_out:
        path = Path(evidence_out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    raise SystemExit(main())