"""SR-008 SKILL.md-only Echo 真实 Host E2E（AC-008-01 / AC-008-04 限定）。

所有用例都通过 ``python -m examples.echo.run`` 启动器运行：

- ``--scenario all`` 使用一个 launcher 进程顺序执行六个场景；
- 每个场景重新创建 Catalog、Resolver、垂直组合与唯一 PluginManager，并启动新的 Go Echo Plugin 子进程；
- F01 ``Host`` 对象仅在场景实际需要模型提议时由 ``host_factory`` 创建；
- 模型只来自 ``examples/echo/scenarios/model.json`` 的有序脚本；
- 不使用 Compiler、正式 Assurance Bundle 或 Echo Interface Package。

覆盖成功、业务拒绝、模型失败/候选越界、真实 IPC Delivery 故障、Assurance
场景 BLOCKED 与非法 CLI。正式 1.6.0 Echo Assurance Bundle/Compiler Verify
和 EX-17 仍为 BLOCKED/NOT_RUN，本文件不声明它们。

运行方式::

    uv run --no-sync --locked --group dev --extra plugins python -m unittest discover -s tests -p test_echo_host.py -v
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parent
sys.path.insert(0, str(TESTS_DIR))

import plugin_test_support as support  # noqa: E402

SRC = REPO_ROOT / "src"
MODEL_FIXTURE = REPO_ROOT / "examples" / "echo" / "scenarios" / "model.json"
PLUGIN_PACKAGE = REPO_ROOT / "examples" / "echo" / "plugin" / "plugin.yaml"
SKILLS = REPO_ROOT / "examples" / "echo" / "skills"
SCENARIOS = (
    "guide",
    "denied",
    "unsupported",
    "exhausted",
    "selection-outside-candidates",
    "delivery-failure",
)

#: 运行环境不得向 Host 提供 Compiler 或凭据；这些变量名在测试进程中移除，
#: 以证明 SKILL.md-only 路径不读取它们。
_UNWANTED_ENV = frozenset(
    {
        "CA_COMPILER",
        "CA_COMPILER_PATH",
        "COMPILER_BIN",
        "COMPILER_PATH",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "DEEPSEEK_API_KEY",
        "AZURE_OPENAI_API_KEY",
    }
)


def _environment() -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key not in _UNWANTED_ENV}
    path_entries = [str(SRC), str(REPO_ROOT)]
    existing = env.get("PYTHONPATH")
    if existing:
        path_entries.append(existing)
    env["PYTHONPATH"] = os.pathsep.join(path_entries)
    return env


def _base_arguments(scenario: str, *, timeout: str = "10") -> list[str]:
    return [
        "--scenario",
        scenario,
        "--model-fixture",
        str(MODEL_FIXTURE),
        "--plugin",
        str(PLUGIN_PACKAGE),
        "--skills",
        str(SKILLS),
        "--timeout",
        timeout,
    ]


def _run_launcher(arguments: list[str], *, timeout: float = 180.0):
    return subprocess.run(
        [sys.executable, "-m", "examples.echo.run", *arguments],
        cwd=str(REPO_ROOT),
        env=_environment(),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _evidence(result: subprocess.CompletedProcess[str]) -> dict[str, object]:
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    if not lines:
        raise AssertionError(
            "launcher produced no JSON evidence line; stderr:\n" + result.stderr
        )
    return json.loads(lines[-1])


def _scenario(evidence: dict[str, object], name: str) -> dict[str, object]:
    scenarios = evidence["scenarios"]
    assert isinstance(scenarios, list)
    for item in scenarios:
        if item["scenario"] == name:
            return item
    raise AssertionError(f"scenario {name!r} is missing from the evidence")


def _frame_types(item: dict[str, object]) -> list[str]:
    plugin = item["plugin"]
    assert isinstance(plugin, dict)
    frames = plugin["frames"]
    assert isinstance(frames, list)
    return [frame["type"] for frame in frames]


def _check_ok(item: dict[str, object], label: str) -> dict[str, object]:
    checks = item["checks"]
    assert isinstance(checks, list)
    for check in checks:
        if check["check"] == label:
            if not check["ok"]:
                raise AssertionError(f"check {label!r} failed: {check!r}")
            return check
    raise AssertionError(f"check {label!r} is missing")


def setUpModule() -> None:  # noqa: N802 - unittest 约定
    support.ensure_echo_binary()


class AllScenarioHostE2ETests(unittest.TestCase):
    """一次 ``--scenario all`` 覆盖六个 SKILL.md-only 场景。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.result = _run_launcher(_base_arguments("all"))
        cls.evidence = _evidence(cls.result)

    def test_all_scenarios_pass_with_fresh_runtime_compositions_and_plugin_processes(self) -> None:
        self.assertEqual(self.result.returncode, 0, self.result.stderr)
        evidence = self.evidence
        self.assertEqual(evidence["status"], "PASS")
        self.assertEqual(evidence["kind"], "sr-008-echo-skill-md-only-host-e2e")
        self.assertEqual(evidence["mode"], "llm-guided")
        self.assertEqual(evidence["compilerInvocations"], 0)
        self.assertEqual(evidence["assuranceArtifacts"], "NONE")
        self.assertFalse(evidence["interfaceConsumed"])
        scenarios = evidence["scenarios"]
        self.assertEqual([item["scenario"] for item in scenarios], list(SCENARIOS))
        for item in scenarios:
            with self.subTest(scenario=item["scenario"]):
                self.assertEqual(item["status"], "PASS")
                self.assertIsNone(item["error"])
                cleanup = item["cleanup"]
                self.assertTrue(cleanup["tempDirRemoved"])
                self.assertTrue(cleanup["pluginExited"])
                plugin = item["plugin"]
                handshake = cleanup["shutdownHandshake"]
                if item["scenario"] == "delivery-failure":
                    self.assertIsNotNone(cleanup["pluginExitCode"])
                    self.assertEqual(cleanup["terminationMode"], "request-timeout-abort")
                    self.assertEqual(handshake["requestCount"], 0)
                    self.assertEqual(handshake["replyCount"], 0)
                    self.assertFalse(handshake["correlationMatched"])
                    self.assertIn(
                        "PROCESS_ABORTED request timeout (delivery.dispatch)",
                        plugin["diagnostics"],
                    )
                else:
                    self.assertEqual(cleanup["pluginExitCode"], 0)
                    self.assertEqual(cleanup["terminationMode"], "graceful-shutdown")
                    self.assertEqual(handshake["requestCount"], 1)
                    self.assertEqual(handshake["replyCount"], 1)
                    self.assertTrue(handshake["correlationMatched"])
                self.assertNotEqual(plugin["pid"], cleanup["hostPid"])
                self.assertEqual(item["counts"]["mutationDispatches"], 0)

        pids = [item["plugin"]["pid"] for item in scenarios]
        self.assertEqual(len(set(pids)), len(SCENARIOS), "each scenario needs a fresh plugin")
        host_pids = {item["cleanup"]["hostPid"] for item in scenarios}
        self.assertEqual(len(host_pids), 1, "one launcher process runs all scenario compositions")

    def test_guide_covers_request_selection_execution_result_response(self) -> None:
        guide = _scenario(self.evidence, "guide")
        self.assertEqual(
            guide["request"],
            {
                "eventId": "evt1",
                "ingressId": "example.echo",
                "eventType": "echo.request",
                "externalRequestId": "client-1",
                "correlationId": "client-1",
                "responseChannelId": "ch1",
                "payload": {"text": "hello"},
                "source": {"protocol": "echo", "peerId": "test-peer"},
            },
        )
        selection = guide["selection"]
        self.assertEqual(selection["reason"], "semantic")
        self.assertEqual(selection["candidates"], ["echo-guide"])
        self.assertEqual(selection["selectedSkillId"], "echo-guide")
        self.assertEqual(selection["selectionCalls"], 1)

        execution = guide["execution"]
        self.assertEqual(execution["hostClass"], "Host")
        self.assertEqual(
            execution["hostInstances"],
            [{"runId": "echo-run-1", "hostClass": "Host"}],
        )
        self.assertEqual(execution["modelRequestRunIds"], ["echo-run-1"])

        run = guide["run"]
        self.assertEqual(run["runId"], "echo-run-1")
        self.assertEqual(run["skillId"], "echo-guide")
        self.assertEqual(run["availableModes"], ["llm-guided"])
        self.assertEqual(run["artifactRef"], "echo://skill-only/echo-guide")

        result = guide["result"]
        self.assertEqual(result["status"], "delivered")
        self.assertEqual(result["code"], "ECHO_TEXT_DELIVERED")
        self.assertEqual(result["text"], "hello")
        self.assertEqual(result["proposalKind"], "echo.guidance")

        response = guide["response"]
        self.assertTrue(response["delivered"])
        self.assertEqual(response["status"], "delivered")
        self.assertEqual(response["statusCode"], 200)
        self.assertEqual(response["body"], {"text": "hello"})
        self.assertEqual(response["code"], "ECHO_TEXT_DELIVERED")

        self.assertEqual(
            guide["counts"],
            {
                "eventIngress": 1,
                "skillSelections": 1,
                "modelProposals": 1,
                "toolDispatches": 0,
                "deliveryDispatches": 1,
                "newRuns": 1,
                "mutationDispatches": 0,
                "compilerInvocations": 0,
            },
        )
        self.assertEqual(
            _frame_types(guide),
            [
                "host.initialize",
                "plugin.ready",
                "ingress.event",
                "ingress.ack",
                "delivery.dispatch",
                "delivery.result",
                "host.shutdown",
                "plugin.stopped",
            ],
        )
        _check_ok(guide, "wrong-correlation probe code")
        probe = _check_ok(guide, "wrong-correlation probe dispatched 0 deliveries")
        self.assertIsNone(probe["detail"])
        before = _check_ok(guide, "Delivery dispatches before valid response")
        self.assertEqual(before["detail"], 0)

    def test_denied_action_rejects_before_ipc_and_never_delivers(self) -> None:
        denied = _scenario(self.evidence, "denied")
        result = denied["result"]
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(result["code"], "CAPABILITY_OUT_OF_SCOPE")
        self.assertEqual(result["actionStatus"], "rejected")
        self.assertEqual(result["actionCode"], "CAPABILITY_OUT_OF_SCOPE")
        self.assertIsNone(result["invocationId"])
        self.assertIsNone(result["text"])
        self.assertEqual(denied["counts"]["toolDispatches"], 0)
        self.assertEqual(denied["counts"]["deliveryDispatches"], 0)
        frames = _frame_types(denied)
        self.assertNotIn("tools.invoke", frames)
        self.assertNotIn("delivery.dispatch", frames)

    def test_model_exception_and_selection_failure_are_fail_closed(self) -> None:
        exhausted = _scenario(self.evidence, "exhausted")
        self.assertEqual(exhausted["result"]["status"], "rejected")
        self.assertEqual(exhausted["result"]["code"], "MODEL_CLIENT_FAILED")
        self.assertIsNone(exhausted["result"]["proposalKind"])
        self.assertEqual(exhausted["counts"]["modelProposals"], 1)
        self.assertEqual(exhausted["counts"]["deliveryDispatches"], 0)
        ack = exhausted["plugin"]["frames"][3]
        self.assertEqual(ack["type"], "ingress.ack")
        self.assertEqual(ack["identity"]["disposition"], "rejected")

        outside = _scenario(self.evidence, "selection-outside-candidates")
        self.assertEqual(outside["result"]["status"], "rejected")
        self.assertEqual(
            outside["result"]["code"],
            "RESOLVER_MODEL_SELECTION_OUTSIDE_CANDIDATES",
        )
        self.assertEqual(outside["selection"]["selectionCalls"], 1)
        self.assertEqual(outside["counts"]["modelProposals"], 0)
        self.assertEqual(outside["counts"]["newRuns"], 0)
        self.assertEqual(outside["execution"]["hostInstances"], [])
        self.assertEqual(outside["counts"]["deliveryDispatches"], 0)

    def test_delivery_fault_converges_to_unknown_without_fabricated_success(self) -> None:
        failure = _scenario(self.evidence, "delivery-failure")
        self.assertEqual(failure["result"]["status"], "result-ready")
        response = failure["response"]
        self.assertFalse(response["delivered"])
        self.assertEqual(response["code"], "ECHO_DELIVERY_FAILED")
        self.assertEqual(response["status"], "unknown")
        self.assertIsNone(response["statusCode"])
        self.assertEqual(response["body"], {"text": "hello"})
        self.assertEqual(failure["counts"]["deliveryDispatches"], 1)
        plugin = failure["plugin"]
        self.assertEqual(plugin["testOnlyFault"], ["--fault=wrong-delivery-id"])
        self.assertEqual(plugin["args"], ["serve", "--fault=wrong-delivery-id"])
        self.assertIn("delivery.result", _frame_types(failure))
        bogus = next(
            frame
            for frame in plugin["frames"]
            if frame["type"] == "delivery.result"
        )
        self.assertEqual(bogus["identity"]["deliveryId"], "del-bogus")
        self.assertIsNotNone(failure["cleanup"]["pluginExitCode"])


class BlockedAssuranceScenarioTests(unittest.TestCase):
    """AC-008-02/03 依赖未发布的正式包，启动器必须显式 BLOCKED。"""

    def test_assurance_scenarios_are_blocked_and_never_simulated(self) -> None:
        for scenario in ("deterministic", "guided"):
            with self.subTest(scenario=scenario):
                result = _run_launcher(_base_arguments(scenario))
                self.assertEqual(result.returncode, 1, result.stderr)
                evidence = _evidence(result)
                self.assertEqual(evidence["status"], "BLOCKED")
                self.assertEqual(evidence["scenario"], scenario)
                self.assertIn("1.6.0", evidence["blockedBy"])
                self.assertFalse(evidence["interfaceProvided"])
                self.assertNotIn("scenarios", evidence)


class LauncherCliAndStartupFailureTests(unittest.TestCase):
    """CLI 用法错误返回 2；真实 Plugin 启动失败返回 1 且仍输出证据。"""

    def test_invalid_or_missing_arguments_exit_2(self) -> None:
        for arguments in ([], ["--scenario", "not-a-scenario"]):
            with self.subTest(arguments=arguments):
                result = _run_launcher(arguments)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")

    def test_plugin_start_failure_is_evidence_failure(self) -> None:
        for fault, expected_code in (
            ("no-ready", "PROCESS_EXITED"),
            ("stall-before-ready", "IPC_TIMEOUT"),
        ):
            with self.subTest(fault=fault):
                temporary = tempfile.TemporaryDirectory()
                self.addCleanup(temporary.cleanup)
                package = support.copy_package(
                    Path(temporary.name) / f"faulted-{fault}.echo",
                    args=["serve", f"--fault={fault}"],
                )
                arguments = _base_arguments("guide", timeout="2")
                arguments[arguments.index("--plugin") + 1] = str(
                    package / "plugin.yaml"
                )
                result = _run_launcher(arguments)
                self.assertEqual(result.returncode, 1, result.stderr)
                evidence = _evidence(result)
                self.assertEqual(evidence["status"], "FAIL")
                scenario = evidence["scenarios"][0]
                self.assertEqual(scenario["status"], "FAIL")
                self.assertIn("PluginError", scenario["error"])
                self.assertIn(expected_code, scenario["error"])
                self.assertEqual(scenario["plugin"]["startError"], expected_code)
                self.assertTrue(scenario["cleanup"]["tempDirRemoved"])


if __name__ == "__main__":
    unittest.main()