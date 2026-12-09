"""``ca-client-tools.provider/v2`` 的唯一 Tools Extension Driver。

本模块实现 SR-010 的 Host 侧 Provider v2 适配缝：

- 进程、NDJSON 帧、initialize / catalog / invoke / cancel；
- initialize 传入闭合 ``artifactChannel``，catalog 按 artifact slot 判定
  ``READY`` / ``NOT_CONFIGURED`` / ``NOT_IMPLEMENTED``；
- 当前 Invocation 的输入 Artifact 只按 Host 侧声明注入 ``{"artifactRef": ...}``；
- 取消、超时、Provider 退出后释放该 Invocation 的全部材料；
- 仍由唯一个 ``PluginManager`` 通过 ``register_driver`` 管理生命周期。

它不创建第二个 Manager / Registry / Runtime，不解释 Owner Outcome，也不
创建 Skill 或 Capability。Provider v2 的公开 Capability ↔ Callable 映射由
部署输入（``ProviderBindingSpec``）投影，不是新的权威注册表。

设计依据：F03.05 v0.4.12 §6.3～§6.4、§8.1、§8.2.1；F05 v0.4.16 §5～§6、
§9～§11；SR-010 AC-010-01～05。v1 SHA-256 契约不在本模块实现。
"""

from __future__ import annotations

import copy
import json
import logging
import math
import os
import subprocess
import threading
import uuid
from collections import deque
from collections.abc import Mapping
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeoutError
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError, ValidationError

from ..artifacts import (
    ArtifactChannelServer,
    ArtifactDirection,
    ArtifactError,
    ArtifactInput,
    ArtifactLimits,
    ArtifactStore,
)
from .driver import (
    PROVIDER_V2_PROTOCOL,
    ProviderV2ToolsExtensionDriver,
    ToolInvocationHandle,
)
from .errors import PluginError, PluginErrorCode
from .manifest import check_offline_schema_refs
from .manager import (
    CancelledOutcome,
    DeliveryOutcome,
    ToolOutcome,
    ToolStatus,
)

__all__ = [
    "ArtifactSlotSpec",
    "ProviderBindingSpec",
    "ProviderLimits",
    "ProviderV2Config",
    "StdioProviderV2Driver",
]

_LOG = logging.getLogger("ca_agent_next.plugins.provider_v2")
_MAX_REQUEST_ID = 128
_RESPONSE_KEYS = frozenset(
    {"protocolVersion", "type", "requestId", "ok", "result", "error"}
)
_DEFAULT_HOST_INSTANCE = "ca-agent-next-host"

#: The exact private typed-MAS ``hostInvocation`` key set of Provider v2. The
#: Provider accepts exactly these keys (``smContextRef`` optional) and nothing
#: else; the Host builds the frame itself, so it must never widen it.
_HOST_INVOCATION_REQUIRED_KEYS = frozenset(
    {
        "version",
        "deploymentId",
        "ownerInstanceId",
        "originalInvocationId",
        "sessionRef",
        "supi",
        "psi",
    }
)
_HOST_INVOCATION_OPTIONAL_KEYS = frozenset({"smContextRef"})
_HOST_INVOCATION_KEYS = _HOST_INVOCATION_REQUIRED_KEYS | _HOST_INVOCATION_OPTIONAL_KEYS


@dataclass(frozen=True)
class ProviderLimits:
    """initialize.limits 的 Host 侧边界；Provider 必须接受同一组值。"""

    max_frame_bytes: int = 1024 * 1024
    max_in_flight: int = 8
    max_call_duration_ms: int = 30_000

    def validate(self) -> None:
        for name, value in (
            ("maxFrameBytes", self.max_frame_bytes),
            ("maxInFlight", self.max_in_flight),
            ("maxCallDurationMs", self.max_call_duration_ms),
        ):
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                raise PluginError(
                    PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                    f"{name} must be a positive integer",
                )
        if self.max_in_flight > 128:
            raise PluginError(
                PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                "maxInFlight must not exceed 128",
            )

    def wire(self) -> Mapping[str, int]:
        return {
            "maxFrameBytes": self.max_frame_bytes,
            "maxInFlight": self.max_in_flight,
            "maxCallDurationMs": self.max_call_duration_ms,
        }


@dataclass(frozen=True)
class ArtifactSlotSpec:
    """Host 部署声明的一个私有 Artifact slot；不是公开 Skill Schema。"""

    pointer: str
    slot: str
    media_type: str
    required: bool = True

    def validate(self) -> None:
        if not isinstance(self.pointer, str) or not self.pointer.startswith("/"):
            raise PluginError(
                PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                "artifact slot pointer must be a JSON pointer",
            )
        if not isinstance(self.slot, str) or not self.slot.strip():
            raise PluginError(
                PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                "artifact slot name must be a non-empty string",
            )
        if not isinstance(self.media_type, str) or not self.media_type.strip():
            raise PluginError(
                PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                "artifact slot mediaType must be a non-empty string",
            )
        if not isinstance(self.required, bool):
            raise PluginError(
                PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                "artifact slot required must be a boolean",
            )


@dataclass(frozen=True)
class ProviderBindingSpec:
    """部署选定的 public Callable → private backendOperationId 投影。

    ``effect`` 只能是 ``READ`` 或 ``MUTATION``。``MUTATION`` 表示该 Callable 是
    Provider 的私有 typed-MAS runtime binding：它**只能**通过 Host 投影的
    ``hostInvocation`` 派发，不能走公开工具目录/普通 READ 调用路径。本类只
    校验部署声明；typed-MAS 派发约束由 Driver 在 ``invoke`` 前强制。
    """

    callable_id: str
    backend_operation_id: str
    effect: str = "READ"
    input_slots: tuple[ArtifactSlotSpec, ...] = ()
    output_slots: tuple[ArtifactSlotSpec, ...] = ()

    def validate(self) -> None:
        for name, value in (
            ("callableId", self.callable_id),
            ("backendOperationId", self.backend_operation_id),
        ):
            if not isinstance(value, str) or not value.strip():
                raise PluginError(
                    PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                    f"{name} must be a non-empty string",
                )
        if self.effect not in ("READ", "MUTATION"):
            raise PluginError(
                PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                "effect must be READ or MUTATION",
            )
        seen_slots: set[str] = set()
        for spec in (*self.input_slots, *self.output_slots):
            if not isinstance(spec, ArtifactSlotSpec):
                raise PluginError(
                    PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                    "artifact slots must be ArtifactSlotSpec instances",
                )
            spec.validate()
            if spec.slot in seen_slots:
                raise PluginError(
                    PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                    "artifact slot names must be unique per binding",
                )
            seen_slots.add(spec.slot)

    @property
    def artifact_bearing(self) -> bool:
        return bool(self.input_slots or self.output_slots)


@dataclass(frozen=True)
class ProviderV2Config:
    """部署固定的 Provider 进程与绑定快照。

    ``artifact_limits`` 为 ``None`` 表示未配置 channel；artifact-bearing
    binding 必须保持 ``NOT_CONFIGURED``。显式提供的 limits 在进程启动前
    校验，非法值 fail-closed，不产生任何远端 I/O。
    """

    provider_id: str
    provider_version: str
    executable: str
    catalog_version: str
    bindings: tuple[ProviderBindingSpec, ...]
    args: tuple[str, ...] = ()
    cwd: str | os.PathLike[str] | None = None
    limits: ProviderLimits = field(default_factory=ProviderLimits)
    artifact_limits: ArtifactLimits | None = None
    artifact_root: str | os.PathLike[str] | None = None
    host_instance_id: str = _DEFAULT_HOST_INSTANCE
    provider_instance_id: str | None = None
    producer_invocation_id: str | None = None
    initialize_timeout: float = 10.0
    request_timeout: float = 10.0
    shutdown_timeout: float = 2.0

    def validate(self) -> None:
        for name, value in (
            ("providerId", self.provider_id),
            ("providerVersion", self.provider_version),
            ("executable", self.executable),
            ("catalogVersion", self.catalog_version),
            ("hostInstanceId", self.host_instance_id),
        ):
            if not isinstance(value, str) or not value.strip():
                raise PluginError(
                    PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                    f"{name} must be a non-empty string",
                )
        if not isinstance(self.bindings, tuple) or not self.bindings:
            raise PluginError(
                PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                "bindings must be a non-empty tuple",
            )
        callables: set[str] = set()
        backends: set[str] = set()
        for binding in self.bindings:
            if not isinstance(binding, ProviderBindingSpec):
                raise PluginError(
                    PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                    "bindings must be ProviderBindingSpec instances",
                )
            binding.validate()
            if binding.callable_id in callables:
                raise PluginError(
                    PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                    "callableId must be unique per provider deployment",
                )
            if binding.backend_operation_id in backends:
                raise PluginError(
                    PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                    "backendOperationId must be unique per provider deployment",
                )
            callables.add(binding.callable_id)
            backends.add(binding.backend_operation_id)
        if not isinstance(self.limits, ProviderLimits):
            raise PluginError(
                PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                "limits must be ProviderLimits",
            )
        self.limits.validate()
        if self.artifact_limits is not None:
            if not isinstance(self.artifact_limits, ArtifactLimits):
                raise PluginError(
                    PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                    "artifactLimits must be ArtifactLimits",
                )
            try:
                self.artifact_limits.validate()
            except ArtifactError as error:
                raise PluginError(
                    PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                    error.message,
                ) from None
        for name, value in (
            ("initializeTimeout", self.initialize_timeout),
            ("requestTimeout", self.request_timeout),
            ("shutdownTimeout", self.shutdown_timeout),
        ):
            if (
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not math.isfinite(value)
                or value <= 0
            ):
                raise PluginError(
                    PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                    f"{name} must be a finite positive number",
                )
        if self.producer_invocation_id is not None and (
            not isinstance(self.producer_invocation_id, str)
            or not self.producer_invocation_id.strip()
        ):
            raise PluginError(
                PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                "producerInvocationId must be a non-empty string when provided",
            )
        if not isinstance(self.args, tuple) or any(
            not isinstance(item, str) for item in self.args
        ):
            raise PluginError(
                PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                "args must be a tuple of strings",
            )
        if self.provider_instance_id is not None and (
            not isinstance(self.provider_instance_id, str)
            or not self.provider_instance_id.strip()
        ):
            raise PluginError(
                PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                "providerInstanceId must be a non-empty string when provided",
            )
        if self.artifact_root is not None and not isinstance(
            self.artifact_root, (str, os.PathLike)
        ):
            raise PluginError(
                PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                "artifactRoot must be a path",
            )


@dataclass
class _Pending:
    request_id: str
    method: str
    future: Future[Any] = field(default_factory=Future)


@dataclass
class _BindingState:
    spec: ProviderBindingSpec
    status: str = "NOT_CONFIGURED"
    descriptor: Mapping[str, Any] | None = None
    result_schema: Mapping[str, Any] | None = None


@dataclass
class _ActiveInvocation:
    invocation_id: str
    callable_id: str
    request_id: str
    binding: ProviderBindingSpec
    timeout: float = 10.0
    result_schema: Mapping[str, Any] | None = None


class _ProviderInvocationHandle:
    """Manager 可见的统一 Tool 句柄。"""

    def __init__(
        self,
        driver: StdioProviderV2Driver,
        invocation_id: str,
        callable_id: str,
        request_id: str,
        future: Future[Any],
        timeout: float,
    ) -> None:
        self._driver = driver
        self.invocation_id = invocation_id
        self.callable_id = callable_id
        self._request_id = request_id
        self._future = future
        self._timeout = timeout

    @property
    def message_id(self) -> str:
        return self._request_id

    def done(self) -> bool:
        return self._future.done()

    def wait(self, timeout: float | None = None) -> ToolOutcome:
        effective = (
            self._timeout if timeout is None else min(timeout, self._timeout)
        )
        try:
            return self._future.result(effective)
        except FutureTimeoutError:
            pass
        if self._future.done():
            return self._future.result()
        self._driver._abandon_invocation(self.invocation_id, "timeout")
        return ToolOutcome(
            invocation_id=self.invocation_id,
            callable_id=self.callable_id,
            status=ToolStatus.TIMEOUT,
            message_id=self._request_id,
        )


class StdioProviderV2Driver(ProviderV2ToolsExtensionDriver):
    """Provider v2 的 stdio NDJSON Driver，由唯一 PluginManager 管理。"""

    def __init__(
        self,
        config: ProviderV2Config,
        *,
        logger: logging.Logger | None = None,
    ) -> None:
        self._config = config
        self._logger = logger or _LOG
        self._lock = threading.RLock()
        self._write_lock = threading.Lock()
        self._state = "CONFIGURED"
        self._proc: subprocess.Popen[bytes] | None = None
        self._reader: threading.Thread | None = None
        self._stderr_reader: threading.Thread | None = None
        self._pending: dict[str, _Pending] = {}
        self._bindings: dict[str, _BindingState] = {}
        self._active: dict[str, _ActiveInvocation] = {}
        self._reserving: set[str] = set()
        self._abandoned_order: deque[str] = deque(maxlen=4096)
        self._abandoned_requests: set[str] = set()
        self._control_order: deque[str] = deque(maxlen=4096)
        self._control_requests: set[str] = set()
        self._control_futures: dict[str, Future[Any]] = {}
        self._stale_order: deque[str] = deque(maxlen=4096)
        self._stale_responses: set[str] = set()
        self._terminal_order: deque[str] = deque(maxlen=4096)
        self._terminal_set: set[str] = set()
        self._eof = False
        self._shutdown = False
        self._diagnostics: list[str] = []
        self._counters = {
            "initialize": 0,
            "catalog": 0,
            "invoke": 0,
            "cancel": 0,
            "protocolViolations": 0,
        }
        self._store: ArtifactStore | None = None
        self._channel: ArtifactChannelServer | None = None
        self._artifact_channel_config: Mapping[str, Any] | None = None
        self._cleanup_stop = threading.Event()
        self._cleanup_thread: threading.Thread | None = None

    # -- public properties -------------------------------------------

    @property
    def plugin_id(self) -> str:
        return self._config.provider_id

    @property
    def protocol(self) -> str:
        return PROVIDER_V2_PROTOCOL

    @property
    def extensions(self) -> frozenset[str]:
        return frozenset({"tools"})

    @property
    def state(self) -> str:
        return self._state

    @property
    def pending_count(self) -> int:
        with self._lock:
            return len(self._pending)

    @property
    def request_timeout(self) -> float:
        return self._config.request_timeout

    @property
    def artifact_store(self) -> ArtifactStore | None:
        return self._store

    @property
    def artifact_channel(self) -> ArtifactChannelServer | None:
        return self._channel

    @property
    def counters(self) -> Mapping[str, int]:
        with self._lock:
            snapshot = dict(self._counters)
        if self._channel is not None:
            snapshot.update(
                {
                    "artifactGets": self._channel.counters["gets"],
                    "artifactPosts": self._channel.counters["posts"],
                }
            )
        return snapshot

    @property
    def diagnostics(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(self._diagnostics)

    def binding_status(self, callable_id: str) -> str | None:
        with self._lock:
            state = self._bindings.get(callable_id)
            return None if state is None else state.status

    def available_callables(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(
                callable_id
                for callable_id, state in self._bindings.items()
                if state.status == "READY"
            )

    # -- lifecycle ----------------------------------------------------

    def start(self) -> None:
        with self._lock:
            if self._state != "CONFIGURED":
                raise PluginError(
                    PluginErrorCode.INVALID_ARGUMENT,
                    "provider driver has already been started",
                )
            self._state = "STARTING"
        try:
            self._config.validate()
            self._bindings = {
                binding.callable_id: _BindingState(spec=binding)
                for binding in self._config.bindings
            }
            if self._config.artifact_limits is not None:
                try:
                    self._store = ArtifactStore(
                        self._config.artifact_root,
                        limits=self._config.artifact_limits,
                    )
                    self._channel = ArtifactChannelServer(self._store).start()
                except (ArtifactError, OSError) as error:
                    message = getattr(error, "message", "artifact channel failed")
                    raise PluginError(
                        PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                        message,
                    ) from None
                self._artifact_channel_config = self._channel.contract()
                interval = max(0.05, min(self._store.limits.ttl_seconds / 2.0, 30.0))
                self._cleanup_thread = threading.Thread(
                    target=self._cleanup_loop,
                    args=(interval,),
                    name=f"provider-{self._config.provider_id}-artifact-cleanup",
                    daemon=True,
                )
                self._cleanup_thread.start()
            self._spawn()
            self._initialize()
            self._catalog()
        except BaseException:
            self._terminate("startup failure", release_all=True)
            raise
        with self._lock:
            self._state = "READY"

    def close(self) -> None:
        self._terminate("driver closed", release_all=True)

    def invoke_tool_async(
        self,
        callable_id: str,
        arguments: Mapping[str, Any],
        *,
        invocation_id: str,
        timeout: float,
        host_invocation: Mapping[str, Any] | None = None,
        artifact_inputs: tuple[Any, ...] | None = None,
    ) -> ToolInvocationHandle:
        if not isinstance(invocation_id, str) or not invocation_id.strip():
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "invocationId must be a non-empty string",
            )
        validated_host_invocation: Mapping[str, Any] | None = None
        if host_invocation is not None:
            validated_host_invocation = _validate_host_invocation(
                host_invocation
            )
            if (
                validated_host_invocation["originalInvocationId"]
                != invocation_id
            ):
                raise PluginError(
                    PluginErrorCode.INVALID_ARGUMENT,
                    "hostInvocation.originalInvocationId must be the invocation id",
                    details={"invocationId": invocation_id},
                )
        raw_timeout = self._config.request_timeout if timeout is None else timeout
        if (
            not isinstance(raw_timeout, (int, float))
            or isinstance(raw_timeout, bool)
            or not math.isfinite(raw_timeout)
            or raw_timeout <= 0
        ):
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "timeout must be a finite positive number",
            )
        effective_timeout = min(
            raw_timeout, self._config.limits.max_call_duration_ms / 1000.0
        )
        with self._lock:
            if self._state != "READY":
                raise PluginError(
                    PluginErrorCode.PLUGIN_NOT_READY,
                    "provider is not READY",
                    details={"providerId": self._config.provider_id},
                )
            if (
                invocation_id in self._active
                or invocation_id in self._reserving
                or invocation_id in self._terminal_set
            ):
                raise PluginError(
                    PluginErrorCode.INVALID_ARGUMENT,
                    "invocationId is already active or already completed",
                    details={"invocationId": invocation_id},
                )
            state = self._bindings.get(callable_id)
            if state is None:
                raise PluginError(
                    PluginErrorCode.BACKEND_OPERATION_UNSUPPORTED,
                    "callable is not declared for this provider deployment",
                    details={"callableId": callable_id},
                )
            if state.status != "READY":
                raise PluginError(
                    PluginErrorCode.BACKEND_OPERATION_UNSUPPORTED,
                    "binding is not available",
                    details={"callableId": callable_id, "status": state.status},
                )
            binding = state.spec
            # The typed-MAS hostInvocation is the ONLY dispatch form of a MUTATION
            # binding, and a READ binding must never carry it: this is the
            # "private typed-MAS path only, never the public tool path" rule.
            if binding.effect == "MUTATION" and validated_host_invocation is None:
                raise PluginError(
                    PluginErrorCode.BACKEND_OPERATION_UNSUPPORTED,
                    "a MUTATION binding requires the typed-MAS hostInvocation",
                    details={"callableId": callable_id, "effect": binding.effect},
                )
            if binding.effect != "MUTATION" and validated_host_invocation is not None:
                raise PluginError(
                    PluginErrorCode.BACKEND_OPERATION_UNSUPPORTED,
                    "hostInvocation is only valid for a MUTATION binding",
                    details={"callableId": callable_id, "effect": binding.effect},
                )
            if binding.artifact_bearing and self._channel is None:
                raise PluginError(
                    PluginErrorCode.BACKEND_OPERATION_UNSUPPORTED,
                    "artifact-bearing binding requires an artifact channel",
                    details={"callableId": callable_id, "status": "NOT_CONFIGURED"},
                )
            result_schema = state.result_schema
            # 原子预占 invocationId，避免并发同一 ID 通过 TOCTOU 检查。
            self._reserving.add(invocation_id)
        self._sweep()
        try:
            prepared = self._prepare_arguments(
                binding, arguments, invocation_id, artifact_inputs
            )
        except BaseException:
            if artifact_inputs:
                # A failed preparation must not leave already published private
                # bytes attachable to a later retry of the same invocation id.
                self._release_invocation(
                    invocation_id, "observation material preparation failed"
                )
            # 预派发失败不终结 invocationId：修正输入后可用同一 ID 重试。
            with self._lock:
                self._reserving.discard(invocation_id)
            raise
        request_id = self._next_request_id()
        params: dict[str, Any] = {
            "backendOperationId": binding.backend_operation_id,
            "arguments": prepared,
            "invocation": {
                "invocationId": invocation_id,
                "producerInvocationId": (
                    self._config.producer_invocation_id or invocation_id
                ),
                "deadline": self._deadline(effective_timeout),
            },
        }
        if validated_host_invocation is not None:
            # Present only for the typed-MAS path; READ frames stay byte-for-byte
            # the same (no key at all).
            params["hostInvocation"] = dict(validated_host_invocation)
        try:
            with self._lock:
                pending = self._request_locked("invoke", params, request_id)
            self._write_request(request_id, "invoke", params)
        except BaseException:
            with self._lock:
                self._pending.pop(request_id, None)
                self._reserving.discard(invocation_id)
            self._release_invocation(invocation_id, "dispatch failed")
            raise
        with self._lock:
            self._reserving.discard(invocation_id)
            self._active[invocation_id] = _ActiveInvocation(
                invocation_id,
                callable_id,
                request_id,
                binding,
                effective_timeout,
                result_schema,
            )
            self._counters["invoke"] += 1
        outcome_future: Future[Any] = Future()

        def _on_done(completed: Future[Any]) -> None:
            try:
                outcome = self._outcome_for(
                    invocation_id, request_id, completed
                )
            except BaseException as error:  # noqa: BLE001 - 收敛到句柄
                if not outcome_future.done():
                    outcome_future.set_exception(error)
                return
            if not outcome_future.done():
                outcome_future.set_result(outcome)

        pending.future.add_done_callback(_on_done)
        return _ProviderInvocationHandle(
            self,
            invocation_id,
            callable_id,
            request_id,
            outcome_future,
            effective_timeout,
        )

    def dispatch_delivery(
        self,
        *,
        delivery_id: str,
        response_obligation_id: str,
        response_channel_id: str,
        event_type: str,
        body: Any,
        status_code: int,
        headers: Mapping[str, str],
        timeout: float,
    ) -> DeliveryOutcome:
        raise PluginError(
            PluginErrorCode.BACKEND_OPERATION_UNSUPPORTED,
            "provider v2 does not export the event.delivery extension",
        )

    def cancel_operation(
        self, invocation_id: str, *, reason: str, timeout: float
    ) -> CancelledOutcome:
        with self._lock:
            active = self._active.get(invocation_id)
            if active is None:
                return CancelledOutcome(
                    target_operation_id=invocation_id,
                    disposition="unsupported",
                    cancel_message_id="",
                    correlation_id="",
                )
            cancel_id = self._next_request_id()
            future: Future[Any] = Future()
            if len(self._control_order) == self._control_order.maxlen:
                self._control_requests.discard(self._control_order[0])
            self._control_order.append(cancel_id)
            self._control_requests.add(cancel_id)
            self._control_futures[cancel_id] = future
            self._counters["cancel"] += 1
            target_request_id = active.request_id
        try:
            self._write_request(
                cancel_id, "cancel", {"targetRequestId": target_request_id}
            )
        except BaseException:
            with self._lock:
                self._control_requests.discard(cancel_id)
                self._control_futures.pop(cancel_id, None)
            raise
        try:
            result = future.result(timeout)
        except FutureTimeoutError:
            with self._lock:
                self._control_futures.pop(cancel_id, None)
            self._abandon_invocation(invocation_id, "cancel timeout")
            raise PluginError(
                PluginErrorCode.IPC_TIMEOUT,
                "provider did not acknowledge cancel before the timeout",
                details={"invocationId": invocation_id},
            ) from None
        except PluginError:
            with self._lock:
                self._control_futures.pop(cancel_id, None)
            self._abandon_invocation(invocation_id, "cancel failed")
            raise
        disposition = "unsupported"
        if isinstance(result, Mapping):
            raw = result.get("status")
            if raw == "CANCEL_REQUESTED":
                disposition = "cancelled"
            elif raw == "ALREADY_COMPLETED":
                disposition = "too_late"
            elif raw == "NOT_FOUND":
                disposition = "unsupported"
        if disposition == "cancelled":
            with self._lock:
                pending = self._pending.pop(target_request_id, None)
                self._remember_abandoned_locked(target_request_id)
            if pending is not None and not pending.future.done():
                pending.future.set_exception(
                    PluginError(
                        PluginErrorCode.CALL_CANCELLED,
                        "invocation was cancelled by the Host",
                    )
                )
            self._release_invocation(invocation_id, "cancelled")
        return CancelledOutcome(
            target_operation_id=invocation_id,
            disposition=disposition,
            cancel_message_id=cancel_id,
            correlation_id=cancel_id,
        )

    # -- private: startup --------------------------------------------

    def _spawn(self) -> None:
        command = [self._config.executable, *self._config.args]
        kwargs: dict[str, Any] = {
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
        }
        if self._config.cwd is not None:
            kwargs["cwd"] = str(self._config.cwd)
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            self._proc = subprocess.Popen(command, **kwargs)
        except OSError:
            raise PluginError(
                PluginErrorCode.PROCESS_START_FAILED,
                "provider process could not be started",
                details={"providerId": self._config.provider_id},
            ) from None
        self._reader = threading.Thread(
            target=self._read_stdout,
            name=f"provider-{self._config.provider_id}-stdout",
            daemon=True,
        )
        self._stderr_reader = threading.Thread(
            target=self._read_stderr,
            name=f"provider-{self._config.provider_id}-stderr",
            daemon=True,
        )
        self._reader.start()
        self._stderr_reader.start()

    def _initialize(self) -> None:
        params: dict[str, Any] = {
            "hostInstanceId": self._config.host_instance_id,
            "providerInstanceId": (
                self._config.provider_instance_id
                or f"{self._config.provider_id}-{uuid.uuid4().hex}"
            ),
            "limits": dict(self._config.limits.wire()),
        }
        if self._artifact_channel_config is not None:
            params["artifactChannel"] = dict(self._artifact_channel_config)
        request_id = self._next_request_id()
        pending = self._request_locked(
            "initialize", params, request_id, counted="initialize"
        )
        self._write_request(request_id, "initialize", params)
        try:
            result = pending.future.result(self._config.initialize_timeout)
        except FutureTimeoutError:
            raise PluginError(
                PluginErrorCode.IPC_TIMEOUT,
                "provider initialize did not complete before the timeout",
                details={"providerId": self._config.provider_id},
            ) from None
        finally:
            with self._lock:
                self._pending.pop(request_id, None)
        if not isinstance(result, Mapping):
            raise PluginError(
                PluginErrorCode.REMOTE_RESPONSE_INVALID,
                "provider initialize result must be an object",
            )
        if result.get("providerId") != self._config.provider_id:
            raise PluginError(
                PluginErrorCode.HANDSHAKE_MISMATCH,
                "provider identity does not match the deployment",
            )
        if result.get("providerVersion") != self._config.provider_version:
            raise PluginError(
                PluginErrorCode.HANDSHAKE_MISMATCH,
                "provider version does not match the deployment",
            )
        if result.get("catalogVersion") != self._config.catalog_version:
            raise PluginError(
                PluginErrorCode.HANDSHAKE_MISMATCH,
                "provider catalogVersion does not match the deployment",
            )
        wire_limits = result.get("limits")
        if wire_limits is not None:
            if not isinstance(wire_limits, Mapping):
                raise PluginError(
                    PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                    "provider initialize limits must be an object",
                )
            for key in ("maxFrameBytes", "maxInFlight", "maxCallDurationMs"):
                value = wire_limits.get(key)
                if (
                    not isinstance(value, int)
                    or isinstance(value, bool)
                    or value <= 0
                ):
                    raise PluginError(
                        PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                        "provider initialize limits are invalid",
                    )
        echo = result.get("artifactChannel")
        if echo is not None:
            if self._artifact_channel_config is None:
                raise PluginError(
                    PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                    "provider reported an artifact channel that was not offered",
                )
            if not isinstance(echo, Mapping):
                raise PluginError(
                    PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                    "provider artifactChannel acknowledgement must be an object",
                )
            forbidden = {"baseUrl", "processToken"}
            if forbidden & set(echo.keys()):
                raise PluginError(
                    PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                    "provider must not echo channel credentials",
                )
            allowed = {
                "apiVersion",
                "requestTimeoutMs",
                "maxArtifactBytes",
                "maxAggregateBytes",
                "maxAttachments",
            }
            if set(echo.keys()) - allowed:
                raise PluginError(
                    PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                    "provider artifactChannel acknowledgement has unknown fields",
                )
            expected = self._artifact_channel_config
            for key in allowed:
                if key in echo and echo[key] != expected.get(key):
                    raise PluginError(
                        PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                        "provider artifactChannel bounds do not match the Host",
                    )

    def _catalog(self) -> None:
        backend_ids: list[str] = []
        for binding in self._config.bindings:
            if binding.backend_operation_id not in backend_ids:
                backend_ids.append(binding.backend_operation_id)
        request_id = self._next_request_id()
        params = {"backendOperationIds": backend_ids}
        pending = self._request_locked("catalog", params, request_id)
        self._write_request(request_id, "catalog", params)
        try:
            result = pending.future.result(self._config.request_timeout)
        except FutureTimeoutError:
            raise PluginError(
                PluginErrorCode.IPC_TIMEOUT,
                "provider catalog did not complete before the timeout",
            ) from None
        finally:
            with self._lock:
                self._pending.pop(request_id, None)
        if not isinstance(result, Mapping):
            raise PluginError(
                PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                "provider catalog result must be an object",
            )
        if result.get("catalogVersion") != self._config.catalog_version:
            raise PluginError(
                PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                "provider catalogVersion mismatch",
            )
        supported = result.get("supported")
        unsupported = result.get("unsupported")
        if not isinstance(supported, list) or not isinstance(unsupported, list):
            raise PluginError(
                PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                "catalog supported/unsupported must be arrays",
            )
        descriptors: dict[str, Mapping[str, Any]] = {}
        supported_ids: list[str] = []
        raw_bindings = result.get("bindings")
        if all(isinstance(item, str) for item in supported):
            # Real Provider v2 envelope (provider-protocol-v2.md §3): the
            # ``supported`` array carries backend operation ids and the private
            # descriptors travel in ``bindings``. The earlier descriptor-object
            # shape is still accepted below for historical fixtures.
            if not isinstance(raw_bindings, list):
                raise PluginError(
                    PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                    "catalog supported ids require a bindings descriptor array",
                )
            for item in raw_bindings:
                if not isinstance(item, Mapping):
                    raise PluginError(
                        PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                        "catalog bindings descriptor must be an object",
                    )
                binding_backend_id = item.get("backendOperationId")
                if (
                    not isinstance(binding_backend_id, str)
                    or binding_backend_id not in backend_ids
                    or binding_backend_id in descriptors
                ):
                    raise PluginError(
                        PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                        "catalog bindings returned an unexpected or duplicate backend id",
                    )
                descriptors[binding_backend_id] = item
            for item in supported:
                if item not in backend_ids or item in supported_ids:
                    raise PluginError(
                        PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                        "catalog returned an unexpected or duplicate backend id",
                    )
                if item not in descriptors:
                    raise PluginError(
                        PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                        "catalog supported id has no descriptor in bindings",
                    )
                supported_ids.append(item)
        else:
            for item in supported:
                if not isinstance(item, Mapping):
                    raise PluginError(
                        PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                        "catalog descriptor must be an object",
                    )
                backend_id = item.get("backendOperationId")
                if (
                    not isinstance(backend_id, str)
                    or backend_id not in backend_ids
                    or backend_id in descriptors
                    or backend_id in supported_ids
                ):
                    raise PluginError(
                        PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                        "catalog returned an unexpected or duplicate backend id",
                    )
                supported_ids.append(backend_id)
                descriptors[backend_id] = item
        unsupported_ids: list[str] = []
        for item in unsupported:
            if not isinstance(item, Mapping):
                raise PluginError(
                    PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                    "catalog unsupported entry must be an object",
                )
            backend_id = item.get("backendOperationId")
            if not isinstance(backend_id, str) or backend_id not in backend_ids:
                raise PluginError(
                    PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                    "catalog unsupported returned an unexpected backend id",
                )
            if backend_id in unsupported_ids or backend_id in supported_ids:
                raise PluginError(
                    PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                    "catalog unsupported ids must be unique and disjoint",
                )
            unsupported_ids.append(backend_id)
        if sorted(supported_ids + unsupported_ids) != sorted(backend_ids):
            raise PluginError(
                PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                "catalog did not partition every requested backend id",
            )
        # 请求顺序保持：catalog 的分区列表都必须是请求序列的子序列。
        if supported_ids != [item for item in backend_ids if item in supported_ids]:
            raise PluginError(
                PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                "catalog supported order does not match the request",
            )
        if unsupported_ids != [
            item for item in backend_ids if item in unsupported_ids
        ]:
            raise PluginError(
                PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                "catalog unsupported order does not match the request",
            )
        for binding in self._config.bindings:
            descriptor = descriptors.get(binding.backend_operation_id)
            state = self._bindings[binding.callable_id]
            if descriptor is None:
                state.status = "NOT_IMPLEMENTED"
                continue
            state.result_schema = self._validate_descriptor(binding, descriptor)
            state.descriptor = descriptor
            if binding.artifact_bearing and self._channel is None:
                state.status = "NOT_CONFIGURED"
            else:
                state.status = "READY"
        with self._lock:
            self._counters["catalog"] += 1

    def _validate_descriptor(
        self, binding: ProviderBindingSpec, descriptor: Mapping[str, Any]
    ) -> Mapping[str, Any] | None:
        effect = descriptor.get("effect")
        if effect != binding.effect:
            raise PluginError(
                PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                "catalog effect is missing or does not match the deployment binding",
            )
        slots = descriptor.get("artifactSlots")
        if slots is None:
            declared_inputs: list[ArtifactSlotSpec] = []
            declared_outputs: list[ArtifactSlotSpec] = []
        elif isinstance(slots, Mapping):
            declared_inputs = self._parse_slots(slots.get("inputs"), "inputs")
            declared_outputs = self._parse_slots(slots.get("outputs"), "outputs")
        else:
            raise PluginError(
                PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                "catalog artifactSlots must be an object",
            )
        if declared_inputs and not binding.input_slots:
            raise PluginError(
                PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                "catalog declares input artifacts not projected by the deployment",
            )
        if declared_outputs and not binding.output_slots:
            raise PluginError(
                PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                "catalog declares output artifacts not projected by the deployment",
            )
        self._require_same_slots(binding.input_slots, declared_inputs, "input")
        self._require_same_slots(binding.output_slots, declared_outputs, "output")
        schema = descriptor.get("responseSchema")
        if schema is None:
            return None
        if not isinstance(schema, Mapping):
            raise PluginError(
                PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                "catalog responseSchema must be an object",
            )
        try:
            Draft202012Validator.check_schema(dict(schema))
        except SchemaError:
            raise PluginError(
                PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                "catalog responseSchema is not a valid JSON Schema",
            ) from None
        except Exception:
            raise PluginError(
                PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                "catalog responseSchema could not be validated offline",
            ) from None
        # catalog 阶段必须完成离线引用闭包校验：远程/外部 ``$ref``、
        # ``$dynamicRef`` 与不可解析 fragment 一律拒绝，否则求值阶段会抛出
        # 非 ValidationError 的引用错误并逃出 finalize。
        try:
            check_offline_schema_refs(dict(schema), location="responseSchema")
        except PluginError as error:
            raise PluginError(
                PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                "catalog responseSchema must be self-contained and offline-resolvable",
                details={"reason": error.message, **dict(error.details)},
            ) from None
        except Exception:
            raise PluginError(
                PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                "catalog responseSchema references could not be validated offline",
            ) from None
        return dict(schema)

    def _parse_slots(self, raw: object, direction: str) -> list[ArtifactSlotSpec]:
        if raw is None:
            return []
        if not isinstance(raw, list):
            raise PluginError(
                PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                f"catalog artifactSlots.{direction} must be an array",
            )
        parsed: list[ArtifactSlotSpec] = []
        for item in raw:
            if not isinstance(item, Mapping):
                raise PluginError(
                    PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                    f"catalog artifactSlots.{direction} entries must be objects",
                )
            pointer = item.get("pointer")
            slot = item.get("slot")
            media_type = item.get("mediaType")
            required = item.get("required", True)
            if not isinstance(pointer, str) or not pointer.startswith("/"):
                raise PluginError(
                    PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                    "catalog artifact slot pointer is invalid",
                )
            if not isinstance(slot, str) or not slot:
                raise PluginError(
                    PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                    "catalog artifact slot name is invalid",
                )
            if not isinstance(media_type, str) or not media_type:
                raise PluginError(
                    PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                    "catalog artifact slot mediaType is invalid",
                )
            if not isinstance(required, bool):
                raise PluginError(
                    PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                    "catalog artifact slot required is invalid",
                )
            parsed.append(ArtifactSlotSpec(pointer, slot, media_type, required))
        return parsed

    def _require_same_slots(
        self,
        expected: tuple[ArtifactSlotSpec, ...],
        declared: list[ArtifactSlotSpec],
        direction: str,
    ) -> None:
        if len(expected) != len(declared):
            raise PluginError(
                PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                f"catalog {direction} artifact slot count does not match the deployment",
            )
        for host_slot, catalog_slot in zip(expected, declared):
            if (
                host_slot.pointer != catalog_slot.pointer
                or host_slot.slot != catalog_slot.slot
                or host_slot.media_type != catalog_slot.media_type
                or host_slot.required != catalog_slot.required
            ):
                raise PluginError(
                    PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
                    f"catalog {direction} artifact slots do not match the deployment",
                )

    # -- private: invocation ------------------------------------------

    def _validate_supplied_inputs(
        self,
        binding: ProviderBindingSpec,
        artifact_inputs: tuple[Any, ...] | None,
    ) -> dict[str, ArtifactInput]:
        """Validate Host-supplied READ material against this binding's slots.

        Fail closed: a material for a slot this binding does not declare, a media
        type disagreement, or a duplicate slot is refused before anything is
        published. Empty/None means "no private material" (the plain READ frame).
        """
        if artifact_inputs is None:
            return {}
        if not isinstance(artifact_inputs, tuple) or not artifact_inputs:
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "artifactInputs must be a non-empty tuple",
            )
        declared = {spec.slot: spec for spec in binding.input_slots}
        supplied: dict[str, ArtifactInput] = {}
        for material in artifact_inputs:
            if type(material) is not ArtifactInput:
                raise PluginError(
                    PluginErrorCode.INVALID_ARGUMENT,
                    "artifactInputs entries must be ArtifactInput values",
                )
            if material.slot in supplied:
                raise PluginError(
                    PluginErrorCode.ARTIFACT_REFERENCE_INVALID,
                    "duplicate Host observation material slot",
                    details={"slot": material.slot},
                )
            spec = declared.get(material.slot)
            if spec is None:
                raise PluginError(
                    PluginErrorCode.ARTIFACT_REFERENCE_INVALID,
                    "Host observation material names a slot this binding does not "
                    "declare",
                    details={"slot": material.slot},
                )
            if spec.media_type != material.media_type:
                raise PluginError(
                    PluginErrorCode.ARTIFACT_REFERENCE_INVALID,
                    "Host observation material mediaType does not match the "
                    "declared slot",
                    details={"slot": material.slot},
                )
            if not isinstance(material.data, (bytes, bytearray, memoryview)):
                raise PluginError(
                    PluginErrorCode.ARTIFACT_REFERENCE_INVALID,
                    "Host observation material must be bytes",
                    details={"slot": material.slot},
                )
            supplied[material.slot] = material
        return supplied

    def _prepare_arguments(
        self,
        binding: ProviderBindingSpec,
        arguments: Mapping[str, Any],
        invocation_id: str,
        artifact_inputs: tuple[Any, ...] | None = None,
    ) -> dict[str, Any]:
        if not isinstance(arguments, Mapping):
            raise PluginError(
                PluginErrorCode.BACKEND_ARGUMENTS_INVALID,
                "tool arguments must be a JSON object",
            )
        prepared = copy.deepcopy(dict(arguments))
        # 模型不可自行构造 artifactRef：所有调用参数中的该字段一律移除，
        # 只有 Host 在声明的私有 slot 上重新注入当前 Invocation 的授权引用。
        _strip_artifact_refs(prepared)
        supplied = self._validate_supplied_inputs(binding, artifact_inputs)
        if not binding.artifact_bearing:
            if supplied:
                raise PluginError(
                    PluginErrorCode.BACKEND_OPERATION_UNSUPPORTED,
                    "this binding declares no private input artifact slot",
                    details={"callableId": binding.callable_id},
                )
            return prepared
        store = self._store
        if store is None:  # pragma: no cover - 由 available 状态先行拦截
            raise PluginError(
                PluginErrorCode.BACKEND_OPERATION_UNSUPPORTED,
                "artifact store is not configured",
            )
        try:
            store.create_invocation(
                invocation_id,
                output_slots={
                    spec.slot: spec.media_type for spec in binding.output_slots
                },
            )
        except ArtifactError as error:
            raise PluginError(error.code, error.message) from None
        if supplied:
            # Host-owned READ material: publish the exact bytes into THIS
            # invocation's declared private input slot. No path, no digest, no
            # Plugin-supplied reference is involved; the Provider later fetches the
            # bytes through the same Host artifact channel a MUTATION output uses.
            try:
                for slot, material in supplied.items():
                    store.publish_input(
                        invocation_id,
                        slot,
                        material.media_type,
                        bytes(material.data),
                    )
            except ArtifactError as error:
                # Do not retain partially published input bytes for a failed
                # dispatch: release the whole invocation state before the frame is
                # emitted.
                try:
                    store.release(invocation_id, reason="observation material rejected")
                except ArtifactError:  # pragma: no cover - store already gone
                    pass
                raise PluginError(error.code, error.message) from None
            except BaseException:
                try:
                    store.release(invocation_id, reason="observation material failed")
                except ArtifactError:  # pragma: no cover - store already gone
                    pass
                raise
        available = {
            item.slot: item for item in store.inputs_for(invocation_id)
        }
        for spec in binding.input_slots:
            # 公开参数不得携带模型自造的 artifactRef；先移除 Host 专属位置，
            # 再仅注入当前 Invocation 已授权的引用。
            _remove_pointer(prepared, spec.pointer)
            item = available.get(spec.slot)
            if item is None:
                if spec.required:
                    raise PluginError(
                        PluginErrorCode.ARTIFACT_REFERENCE_INVALID,
                        "required input artifact is not bound to this invocation",
                        details={"slot": spec.slot},
                    )
                continue
            if item.media_type != spec.media_type:
                raise PluginError(
                    PluginErrorCode.ARTIFACT_REFERENCE_INVALID,
                    "input artifact mediaType does not match the declared slot",
                    details={"slot": spec.slot},
                )
            try:
                store.authorize(
                    item.artifact_ref,
                    invocation_id=invocation_id,
                    slot=spec.slot,
                    direction=ArtifactDirection.INPUT,
                )
            except ArtifactError as error:
                raise PluginError(
                    PluginErrorCode.ARTIFACT_REFERENCE_INVALID,
                    error.message,
                    details={"slot": spec.slot},
                ) from None
            _set_pointer(prepared, spec.pointer, {"artifactRef": item.artifact_ref})
        return prepared

    def _outcome_for(
        self, invocation_id: str, request_id: str, future: Future[Any]
    ) -> ToolOutcome:
        with self._lock:
            active = self._active.get(invocation_id)
        callable_id = active.callable_id if active is not None else ""
        try:
            outcome = self._resolve_outcome(active, invocation_id, request_id, future)
        except Exception:  # noqa: BLE001 - 求值异常必须收敛为明确的 ToolOutcome
            self._discard_staged(invocation_id)
            self._release_invocation(invocation_id, "finalization failed")
            outcome = ToolOutcome(
                invocation_id=invocation_id,
                callable_id=callable_id,
                status=ToolStatus.ERROR,
                error={
                    "code": PluginErrorCode.REMOTE_RESPONSE_INVALID,
                    "message": "provider invoke result could not be finalized",
                },
                message_id=request_id,
            )
        finally:
            # 无论成功、错误还是异常，active/terminal/seal 都必须收敛；否则
            # 会留下可复用的 active 或跳过 staged 清理。
            with self._lock:
                self._active.pop(invocation_id, None)
                self._remember_terminal_locked(invocation_id)
            self._seal(invocation_id)
        return outcome

    def _resolve_outcome(
        self,
        active: _ActiveInvocation | None,
        invocation_id: str,
        request_id: str,
        future: Future[Any],
    ) -> ToolOutcome:
        callable_id = active.callable_id if active is not None else ""
        try:
            result = future.result()
        except PluginError as error:
            if error.code == PluginErrorCode.CALL_CANCELLED:
                self._release_invocation(invocation_id, "provider cancelled")
                return ToolOutcome(
                    invocation_id=invocation_id,
                    callable_id=callable_id,
                    status=ToolStatus.CANCELLED,
                    error={"code": error.code, "message": error.message},
                    message_id=request_id,
                )
            if error.code == PluginErrorCode.PROCESS_EXITED:
                self._release_invocation(invocation_id, "provider exited")
                return ToolOutcome(
                    invocation_id=invocation_id,
                    callable_id=callable_id,
                    status=ToolStatus.ABORTED,
                    error={"code": error.code, "message": error.message},
                    message_id=request_id,
                )
            self._discard_staged(invocation_id)
            return ToolOutcome(
                invocation_id=invocation_id,
                callable_id=callable_id,
                status=ToolStatus.ERROR,
                error={"code": error.code, "message": error.message},
                message_id=request_id,
            )
        if active is None:
            return ToolOutcome(
                invocation_id=invocation_id,
                callable_id=callable_id,
                status=ToolStatus.ERROR,
                error={
                    "code": PluginErrorCode.REMOTE_RESPONSE_INVALID,
                    "message": "invocation terminal state is unknown",
                },
                message_id=request_id,
            )
        if not isinstance(result, Mapping):
            self._discard_staged(invocation_id)
            return ToolOutcome(
                invocation_id=invocation_id,
                callable_id=callable_id,
                status=ToolStatus.ERROR,
                error={
                    "code": PluginErrorCode.REMOTE_RESPONSE_INVALID,
                    "message": "provider invoke result must be an object",
                },
                message_id=request_id,
            )
        failure = self._finalize_outputs(active, result)
        if failure is not None:
            return ToolOutcome(
                invocation_id=invocation_id,
                callable_id=callable_id,
                status=ToolStatus.ERROR,
                error={"code": failure.code, "message": failure.message},
                message_id=request_id,
            )
        return ToolOutcome(
            invocation_id=invocation_id,
            callable_id=callable_id,
            status=ToolStatus.RESULT,
            result=dict(result),
            message_id=request_id,
        )

    def _finalize_outputs(
        self, active: _ActiveInvocation, result: Mapping[str, Any]
    ) -> PluginError | None:
        """整体校验 Schema、slot 与引用后原子发布输出。

        任何非 ``BaseException`` 异常（包括引用求值错误、``RecursionError``
        与 ``TypeError``）都必须丢弃 staged 并收敛为
        ``REMOTE_RESPONSE_INVALID``，不得逃出 Invocation 的终结清理路径。
        """
        try:
            return self._finalize_outputs_checked(active, result)
        except PluginError as error:
            self._discard_staged(active.invocation_id)
            return error
        except ArtifactError as error:
            self._discard_staged(active.invocation_id)
            return PluginError(error.code, error.message)
        except Exception:  # noqa: BLE001 - 求值/遍历异常一律 fail-closed
            self._discard_staged(active.invocation_id)
            return PluginError(
                PluginErrorCode.REMOTE_RESPONSE_INVALID,
                "provider invoke result could not be evaluated",
            )

    def _finalize_outputs_checked(
        self, active: _ActiveInvocation, result: Mapping[str, Any]
    ) -> PluginError | None:
        store = self._store
        if active.result_schema is not None:
            payload = result.get("response", result)
            try:
                Draft202012Validator(dict(active.result_schema)).validate(payload)
            except (ValidationError, TypeError, ValueError):
                raise PluginError(
                    PluginErrorCode.REMOTE_RESPONSE_INVALID,
                    "provider invoke result does not match responseSchema",
                ) from None
        if store is None or not active.binding.output_slots:
            return None
        staged = store.staged_for(active.invocation_id)
        by_slot: dict[str, list[Any]] = {}
        for item in staged:
            by_slot.setdefault(item.slot, []).append(item)
        for spec in active.binding.output_slots:
            items = by_slot.get(spec.slot, [])
            if len(items) > 1:
                raise PluginError(
                    PluginErrorCode.REMOTE_RESPONSE_INVALID,
                    "provider published a duplicate output slot",
                )
            if spec.required and len(items) != 1:
                raise PluginError(
                    PluginErrorCode.REMOTE_RESPONSE_INVALID,
                    "required output artifact is missing from the invoke result",
                    details={"slot": spec.slot},
                )
        declared = {spec.slot for spec in active.binding.output_slots}
        if any(item.slot not in declared for item in staged):
            raise PluginError(
                PluginErrorCode.REMOTE_RESPONSE_INVALID,
                "provider published an undeclared output slot",
            )
        referenced: set[str] = set()
        _collect_result_refs(result, referenced)
        staged_refs = {item.artifact_ref for item in staged}
        if referenced - staged_refs:
            raise PluginError(
                PluginErrorCode.REMOTE_RESPONSE_INVALID,
                "provider result references an artifact that was not staged",
            )
        if staged_refs - referenced:
            raise PluginError(
                PluginErrorCode.REMOTE_RESPONSE_INVALID,
                "staged output is not referenced by the invoke result",
            )
        if staged:
            store.commit_outputs(active.invocation_id)
        return None

    def _seal(self, invocation_id: str) -> None:
        if self._store is not None:
            try:
                self._store.seal_invocation(invocation_id)
            except ArtifactError:
                pass
        self._sweep()

    def _discard_staged(self, invocation_id: str) -> None:
        if self._store is not None:
            try:
                self._store.abort_staged(invocation_id)
            except ArtifactError:
                pass

    def _sweep(self) -> None:
        if self._store is not None:
            try:
                self._store.expire()
            except ArtifactError:
                pass

    def _cleanup_loop(self, interval: float) -> None:
        while not self._cleanup_stop.wait(interval):
            self._sweep()

    def _abandon_invocation(self, invocation_id: str, reason: str) -> None:
        with self._lock:
            active = self._active.pop(invocation_id, None)
            request_id = active.request_id if active is not None else None
            if request_id is not None:
                self._pending.pop(request_id, None)
                self._remember_abandoned_locked(request_id)
            self._reserving.discard(invocation_id)
            self._remember_terminal_locked(invocation_id)
        self._release_invocation(invocation_id, reason)
        if request_id is None:
            return
        # 只放弃当前 Invocation，不终止共享 Provider 进程；控制帧不计入
        # maxInFlight，响应由 _control_requests 丢弃，不会留下 pending。
        cancel_id = self._next_request_id()
        with self._lock:
            if len(self._control_order) == self._control_order.maxlen:
                self._control_requests.discard(self._control_order[0])
            self._control_order.append(cancel_id)
            self._control_requests.add(cancel_id)
        try:
            self._write_request(cancel_id, "cancel", {"targetRequestId": request_id})
        except PluginError:
            with self._lock:
                self._control_requests.discard(cancel_id)
            return
        with self._lock:
            self._counters["cancel"] += 1

    def _remember_abandoned_locked(self, request_id: str) -> None:
        if request_id in self._abandoned_requests:
            return
        if len(self._abandoned_order) == self._abandoned_order.maxlen:
            evicted = self._abandoned_order[0]
            self._abandoned_requests.discard(evicted)
            if len(self._stale_order) == self._stale_order.maxlen:
                self._stale_responses.discard(self._stale_order[0])
            self._stale_order.append(evicted)
            self._stale_responses.add(evicted)
        self._abandoned_order.append(request_id)
        self._abandoned_requests.add(request_id)

    def _remember_terminal_locked(self, invocation_id: str) -> None:
        if not invocation_id:
            return
        if invocation_id in self._terminal_set:
            return
        if len(self._terminal_order) == self._terminal_order.maxlen:
            evicted = self._terminal_order[0]
            self._terminal_set.discard(evicted)
        self._terminal_order.append(invocation_id)
        self._terminal_set.add(invocation_id)

    def _release_invocation(self, invocation_id: str, reason: str) -> None:
        if self._store is not None:
            try:
                self._store.release(invocation_id, reason=reason)
            except ArtifactError:
                pass

    # -- private: frames ---------------------------------------------

    def _read_stdout(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:  # pragma: no cover
            return
        while True:
            try:
                line = proc.stdout.readline(
                    self._config.limits.max_frame_bytes + 1
                )
            except (OSError, ValueError):
                self._on_eof("stdout read failed")
                return
            if not line:
                self._on_eof("provider closed stdout")
                return
            if len(line) > self._config.limits.max_frame_bytes:
                self._protocol_failure(
                    PluginErrorCode.PROTOCOL_FRAME_TOO_LARGE,
                    "provider frame exceeds maxFrameBytes",
                )
                return
            try:
                frame = json.loads(
                    line.decode("utf-8"),
                    parse_constant=_reject_json_constant,
                    object_pairs_hook=_reject_duplicate_keys,
                )
            except (UnicodeDecodeError, ValueError, RecursionError):
                self._protocol_failure(
                    PluginErrorCode.PROTOCOL_FRAME_INVALID,
                    "provider frame is not valid UTF-8 JSON",
                )
                return
            try:
                self._on_frame(frame)
            except Exception:  # noqa: BLE001 - 单帧处理失败必须收敛为协议失败
                self._protocol_failure(
                    PluginErrorCode.PROTOCOL_FRAME_INVALID,
                    "provider frame could not be processed",
                )
                return

    def _read_stderr(self) -> None:
        proc = self._proc
        if proc is None or proc.stderr is None:  # pragma: no cover
            return
        while True:
            try:
                chunk = proc.stderr.read(4096)
            except (OSError, ValueError):
                return
            if not chunk:
                return
            # stderr 只保留长度，不保存原文，避免凭据/业务值进入日志。
            with self._lock:
                self._diagnostics.append("provider stderr chunk")
                if len(self._diagnostics) > 128:
                    del self._diagnostics[0]

    def _on_frame(self, frame: object) -> None:
        if not isinstance(frame, Mapping):
            self._protocol_failure(
                PluginErrorCode.PROTOCOL_FRAME_INVALID,
                "provider frame must be an object",
            )
            return
        if set(frame.keys()) - _RESPONSE_KEYS:
            self._protocol_failure(
                PluginErrorCode.PROTOCOL_FRAME_INVALID,
                "provider frame has unknown fields",
            )
            return
        if frame.get("protocolVersion") != PROVIDER_V2_PROTOCOL:
            self._protocol_failure(
                PluginErrorCode.PROTOCOL_VERSION_UNSUPPORTED,
                "provider frame protocolVersion is unsupported",
            )
            return
        if frame.get("type") != "response":
            self._protocol_failure(
                PluginErrorCode.PROTOCOL_FRAME_INVALID,
                "provider frame type must be response",
            )
            return
        request_id = frame.get("requestId")
        if (
            not isinstance(request_id, str)
            or not request_id
            or len(request_id) > _MAX_REQUEST_ID
            or not request_id.isascii()
        ):
            self._protocol_failure(
                PluginErrorCode.PROTOCOL_REQUEST_ID_INVALID,
                "provider response requestId is invalid",
            )
            return
        ok = frame.get("ok")
        if not isinstance(ok, bool):
            self._protocol_failure(
                PluginErrorCode.PROTOCOL_FRAME_INVALID,
                "provider response ok must be a boolean",
            )
            return
        has_result = "result" in frame
        has_error = "error" in frame
        if ok and not has_result or (not ok) and not has_error:
            self._protocol_failure(
                PluginErrorCode.PROTOCOL_FRAME_INVALID,
                "provider response must carry exactly one of result/error",
            )
            return
        if ok and has_error or (not ok) and has_result:
            self._protocol_failure(
                PluginErrorCode.PROTOCOL_FRAME_INVALID,
                "provider response result/error do not match ok",
            )
            return
        with self._lock:
            if request_id in self._stale_responses:
                self._stale_responses.discard(request_id)
                return
            control_future = self._control_futures.pop(request_id, None)
            is_control = (
                control_future is not None
                or request_id in self._control_requests
            )
            self._control_requests.discard(request_id)
            pending = self._pending.pop(request_id, None)
            abandoned = request_id in self._abandoned_requests
            self._abandoned_requests.discard(request_id)
        if is_control:
            if control_future is not None and not control_future.done():
                if ok:
                    control_future.set_result(frame.get("result"))
                else:
                    control_future.set_exception(self._error_from_frame(frame))
            return
        if pending is None:
            if abandoned:
                # 已超时/放弃请求的迟到响应：丢弃，不视为协议违规。
                return
            self._protocol_failure(
                PluginErrorCode.PROTOCOL_FRAME_INVALID,
                "provider response has no pending request",
            )
            return
        if abandoned:
            # 已超时/放弃的 Invocation：Host 已释放其材料，迟到响应只丢弃。
            return
        if ok:
            if not pending.future.done():
                pending.future.set_result(frame.get("result"))
            return
        if not pending.future.done():
            pending.future.set_exception(self._error_from_frame(frame))

    def _error_from_frame(self, frame: Mapping[str, Any]) -> PluginError:
        error = frame.get("error")
        code = PluginErrorCode.REMOTE_RESPONSE_INVALID
        message = "provider returned an error"
        if isinstance(error, Mapping):
            raw_code = error.get("code")
            if isinstance(raw_code, str) and raw_code.isascii() and raw_code:
                code = raw_code[:96]
            raw_message = error.get("message")
            if isinstance(raw_message, str):
                message = raw_message.replace("\n", " ")[:200]
        return PluginError(code, message)

    def _protocol_failure(self, code: str, message: str) -> None:
        with self._lock:
            self._counters["protocolViolations"] += 1
            self._diagnostics.append(code)
        failure = PluginError(code, message)
        self._fail_pending(failure)
        self._terminate("provider protocol violation", release_all=True)

    def _on_eof(self, reason: str) -> None:
        with self._lock:
            if self._eof:
                return
            self._eof = True
        self._fail_pending(
            PluginError(
                PluginErrorCode.PROCESS_EXITED,
                "provider process exited",
            )
        )
        self._terminate(reason, release_all=True)

    def _fail_pending(self, error: PluginError) -> None:
        with self._lock:
            pending = list(self._pending.values())
            self._pending.clear()
            active = list(self._active.values())
        for item in pending:
            if not item.future.done():
                item.future.set_exception(error)
        for item in active:
            self._release_invocation(item.invocation_id, "provider failure")

    # -- private: requests -------------------------------------------

    def _next_request_id(self) -> str:
        return uuid.uuid4().hex

    def _request_locked(
        self,
        method: str,
        params: Mapping[str, Any],
        request_id: str,
        *,
        counted: str | None = None,
    ) -> _Pending:
        with self._lock:
            if len(self._pending) >= self._config.limits.max_in_flight:
                raise PluginError(
                    PluginErrorCode.PROVIDER_INTERNAL,
                    "provider maxInFlight is exhausted",
                )
            pending = _Pending(request_id=request_id, method=method)
            self._pending[request_id] = pending
            if counted is not None:
                self._counters[counted] = self._counters.get(counted, 0) + 1
            return pending

    def _write_request(
        self, request_id: str, method: str, params: Mapping[str, Any]
    ) -> None:
        frame = {
            "protocolVersion": PROVIDER_V2_PROTOCOL,
            "type": "request",
            "requestId": request_id,
            "method": method,
            "params": dict(params),
        }
        try:
            data = json.dumps(
                frame, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            ).encode("utf-8")
        except (TypeError, ValueError):
            with self._lock:
                self._pending.pop(request_id, None)
            raise PluginError(
                PluginErrorCode.PROVIDER_INTERNAL,
                "provider request is not JSON-serializable",
            ) from None
        if len(data) + 1 > self._config.limits.max_frame_bytes:
            with self._lock:
                self._pending.pop(request_id, None)
            raise PluginError(
                PluginErrorCode.PROTOCOL_FRAME_TOO_LARGE,
                "provider request exceeds maxFrameBytes",
            )
        proc = self._proc
        if proc is None or proc.stdin is None:
            with self._lock:
                self._pending.pop(request_id, None)
            raise PluginError(
                PluginErrorCode.REMOTE_TRANSPORT_ERROR,
                "provider process is not running",
            )
        with self._write_lock:
            try:
                proc.stdin.write(data + b"\n")
                proc.stdin.flush()
            except (BrokenPipeError, OSError, ValueError):
                with self._lock:
                    self._pending.pop(request_id, None)
                raise PluginError(
                    PluginErrorCode.REMOTE_TRANSPORT_ERROR,
                    "provider request could not be written",
                ) from None

    def _deadline(self, timeout: float | None = None) -> str:
        milliseconds = self._config.limits.max_call_duration_ms
        if timeout is not None:
            milliseconds = min(milliseconds, int(timeout * 1000))
        moment = datetime.now(UTC) + timedelta(milliseconds=milliseconds)
        return moment.isoformat(timespec="milliseconds").replace("+00:00", "Z")

    # -- private: shutdown -------------------------------------------

    def _terminate(self, reason: str, *, release_all: bool) -> None:
        with self._lock:
            if self._shutdown:
                return
            self._shutdown = True
            active = list(self._active.values())
            self._active.clear()
            pending = list(self._pending.values())
            self._pending.clear()
            self._reserving.clear()
            self._abandoned_requests.clear()
            self._abandoned_order.clear()
            self._control_requests.clear()
            self._control_order.clear()
            control_futures = list(self._control_futures.values())
            self._control_futures.clear()
            self._stale_responses.clear()
            self._stale_order.clear()
            self._state = "STOPPED"
        for future in control_futures:
            if not future.done():
                future.set_exception(
                    PluginError(
                        PluginErrorCode.PROVIDER_SHUTTING_DOWN,
                        "provider driver is shutting down",
                    )
                )
        for item in pending:
            if not item.future.done():
                item.future.set_exception(
                    PluginError(
                        PluginErrorCode.PROVIDER_SHUTTING_DOWN,
                        "provider driver is shutting down",
                    )
                )
        if release_all:
            for item in active:
                self._release_invocation(item.invocation_id, reason)
        proc = self._proc
        if proc is not None:
            try:
                if proc.stdin is not None:
                    proc.stdin.close()
            except OSError:
                pass
            try:
                proc.wait(timeout=self._config.shutdown_timeout)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:  # pragma: no cover
                    proc.kill()
                    proc.wait(timeout=1.0)
        if proc is not None:
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                try:
                    if stream is not None:
                        stream.close()
                except OSError:
                    pass
        self._proc = None
        self._cleanup_stop.set()
        cleanup_thread = self._cleanup_thread
        self._cleanup_thread = None
        if cleanup_thread is not None:
            cleanup_thread.join(timeout=1.0)
        channel = self._channel
        self._channel = None
        if channel is not None:
            channel.stop()
        store = self._store
        self._store = None
        if store is not None:
            store.close()


def _set_pointer(document: dict[str, Any], pointer: str, value: Any) -> None:
    """把 Host 私有 Artifact 引用写入 JSON pointer；不改写公开 Schema。"""
    segments = pointer.lstrip("/").split("/")
    if not pointer.startswith("/") or not segments or any(not item for item in segments):
        raise PluginError(
            PluginErrorCode.BACKEND_ARGUMENTS_INVALID,
            "artifact slot pointer is invalid",
        )
    current: Any = document
    for raw in segments[:-1]:
        key = raw.replace("~1", "/").replace("~0", "~")
        if not isinstance(current, dict):
            raise PluginError(
                PluginErrorCode.BACKEND_ARGUMENTS_INVALID,
                "artifact slot pointer parent must be an object",
            )
        child = current.get(key)
        if child is None:
            child = {}
            current[key] = child
        elif not isinstance(child, dict):
            raise PluginError(
                PluginErrorCode.BACKEND_ARGUMENTS_INVALID,
                "artifact slot pointer parent must be an object",
            )
        current = child
    key = segments[-1].replace("~1", "/").replace("~0", "~")
    if not isinstance(current, dict):
        raise PluginError(
            PluginErrorCode.BACKEND_ARGUMENTS_INVALID,
            "artifact slot pointer parent must be an object",
        )
    current[key] = value

def _remove_pointer(document: dict[str, Any], pointer: str) -> None:
    segments = pointer.lstrip("/").split("/")
    if not pointer.startswith("/") or not segments:
        return
    current: Any = document
    for raw in segments[:-1]:
        key = raw.replace("~1", "/").replace("~0", "~")
        if not isinstance(current, dict) or key not in current:
            return
        current = current[key]
    if isinstance(current, dict):
        current.pop(segments[-1].replace("~1", "/").replace("~0", "~"), None)


def _strip_artifact_refs(document: Any) -> None:
    """递归移除调用参数中模型自造的 ``artifactRef`` 字段。"""
    if isinstance(document, dict):
        document.pop("artifactRef", None)
        for value in document.values():
            _strip_artifact_refs(value)
    elif isinstance(document, list):
        for value in document:
            _strip_artifact_refs(value)


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON number {value}")


def _validate_host_invocation(raw: object) -> dict[str, Any]:
    """Validate the exact private typed-MAS ``hostInvocation`` key set.

    Provider v2 accepts exactly the 7 required keys plus the optional
    ``smContextRef`` and rejects anything else, so the Host refuses to emit a
    widened frame before any process I/O. The ``version`` value is carried from
    the published binding and is not invented here.
    """
    if not isinstance(raw, Mapping):
        raise PluginError(
            PluginErrorCode.INVALID_ARGUMENT,
            "hostInvocation must be a JSON object",
        )
    keys = set(raw.keys())
    missing = _HOST_INVOCATION_REQUIRED_KEYS - keys
    unknown = keys - _HOST_INVOCATION_KEYS
    if missing or unknown:
        raise PluginError(
            PluginErrorCode.INVALID_ARGUMENT,
            "hostInvocation does not match the exact typed-MAS key set",
            details={
                "missing": sorted(missing),
                "unknown": sorted(str(item) for item in unknown),
            },
        )
    for key in _HOST_INVOCATION_REQUIRED_KEYS - {"psi"}:
        value = raw[key]
        if not isinstance(value, str) or not value.strip():
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "hostInvocation string fields must be non-empty strings",
                details={"field": key},
            )
    psi = raw["psi"]
    if isinstance(psi, bool) or not isinstance(psi, int) or psi <= 0:
        raise PluginError(
            PluginErrorCode.INVALID_ARGUMENT,
            "hostInvocation.psi must be a positive integer",
            details={"field": "psi"},
        )
    if "smContextRef" in raw:
        value = raw["smContextRef"]
        if not isinstance(value, str) or not value.strip():
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "hostInvocation.smContextRef must be a non-empty string",
                details={"field": "smContextRef"},
            )
    # Canonical key order, exactly the Provider's expected object.
    ordered = (
        "version",
        "deploymentId",
        "ownerInstanceId",
        "originalInvocationId",
        "sessionRef",
        "supi",
        "psi",
        "smContextRef",
    )
    return {key: raw[key] for key in ordered if key in raw}


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _collect_result_refs(value: Any, found: set[str]) -> None:
    if isinstance(value, Mapping):
        for key, item in value.items():
            if key in {"artifactRef", "outputArtifactRef"} and isinstance(item, str):
                found.add(item)
            elif key == "artifactRefs" and isinstance(item, (list, tuple)):
                found.update(entry for entry in item if isinstance(entry, str))
            else:
                _collect_result_refs(item, found)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _collect_result_refs(item, found)
