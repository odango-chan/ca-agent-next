"""唯一 Plugin Manager：包加载、子进程生命周期、IPC 与 Extension 分发。

Manager 是 SR-003 的唯一 Plugin 入口。它注入既有 F01 ``Host``，Event 只能
经由 ``Host.handle_event(Event) -> HostResult`` 进入 Agent Core；Manager 不
创建第二个 Host、AgentLoop、ModelClient、Provider Manager、Tool Registry 或
Codec Manager，也不承担 Skill 选择、Callable Scope 授权或 Owner Outcome
判断。

公开门面：:

    PluginManager(
        host, *, timeouts=None, config=None,
        artifact_staging=PluginArtifactStaging(...), artifact_store=ArtifactStore(),
    )
    PluginManager.start(manifest_path) -> PluginProcess
    PluginManager.invoke_tool(plugin_id, callable_id, arguments, ...) -> ToolOutcome
    PluginManager.invoke_tool_async(...) -> ToolInvocation
    PluginManager.dispatch_delivery(plugin_id, ..., artifacts=...) -> DeliveryOutcome
    PluginManager.cancel_operation(plugin_id, invocation_id, ...) -> CancelledOutcome
    PluginManager.stop(plugin_id) / PluginManager.shutdown_all()

The Event/Delivery staging boundary (F05 §7～§9) is implemented here: ingress
artifact descriptors are verified by :class:`PluginProcess` and imported into
the one Host :class:`ArtifactStore`, and Host-produced delivery bytes are
staged into the Plugin's Host-owned outbound directory. No raw bytes ever enter
the IPC frames and no Host ``artifactRef`` is ever sent to a Plugin. Each
ingress import publishes under a fresh invocation id and is sealed as soon as
the Event has been handed to the Host (success or rejection), so inbound bytes
are readable exactly for the synchronous hand-off and never retained until
``store.close()``.

进程状态机：CONFIGURED → STARTING → READY / NOT_READY → STOPPING → STOPPED。

设计依据：SR-003 §2～§5；F03 §3～§10；Plugin IPC v1alpha1 §4～§5。
"""

from __future__ import annotations

import errno
import hashlib
import json
import logging
import os
import re
import stat
import subprocess
import threading
import time
import uuid
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Future, TimeoutError as FutureTimeoutError
from dataclasses import dataclass, field, replace
from enum import Enum
from pathlib import Path, PurePosixPath
from typing import Any

from ..artifacts import (
    ArtifactError,
    ArtifactInput,
    ArtifactLimits,
    ArtifactStore,
)
from ..contracts import Event, HostError, is_json_value
from .driver import ToolsExtensionDriver, ToolInvocationHandle
from .errors import PluginError, PluginErrorCode
from .ipc import Frame, PendingRequest, PendingRegistry, encode_frame, parse_frame
from .manifest import IPC_API_VERSION, PluginManifest, load_manifest, validate_instance

__all__ = [
    "PluginManager",
    "PluginProcess",
    "PluginState",
    "PluginTimeouts",
    "PluginArtifactStaging",
    "PluginArtifactCode",
    "DeliveryArtifact",
    "ToolStatus",
    "ToolOutcome",
    "ToolInvocation",
    "DeliveryOutcome",
    "CancelledOutcome",
    "IngressRecord",
    "FrameRecord",
]

_LOG = logging.getLogger("ca_agent_next.plugins")


class PluginState(str, Enum):
    CONFIGURED = "CONFIGURED"
    STARTING = "STARTING"
    READY = "READY"
    NOT_READY = "NOT_READY"
    STOPPING = "STOPPING"
    STOPPED = "STOPPED"


class ToolStatus(str, Enum):
    RESULT = "result"
    ERROR = "error"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"
    ABORTED = "aborted"
    UNKNOWN = "unknown"


_DELIVERY_DISPOSITIONS = frozenset({"delivered", "failed", "unknown"})
_CANCEL_DISPOSITIONS = frozenset({"cancelled", "too_late", "unsupported"})
_ACK_DISPOSITIONS = frozenset(
    {"accepted", "duplicate_attached", "conflict", "rejected"}
)

# 长期状态的实现级生命周期上限。它们不是 IPC 协议字段，只是防止单个进程的
# 诊断/去重记录无限增长；超过上限时按插入顺序淘汰最旧条目。
_MAX_FRAME_RECORDS = 4096
_MAX_INBOUND_MESSAGE_IDS = 8192
_MAX_EVENT_FINGERPRINTS = 4096
_MAX_TERMINAL_RECORDS = 4096


class PluginArtifactCode:
    """Stable diagnostics for the Event/Delivery Plugin staging boundary.

    F05 §7～§9 is the single staging contract: relative ``stagingPath``
    descriptors plus the exact bytes on the Host-owned inbound/outbound
    directories. Every failure is fail-closed and keeps a stable code so an
    ``ingress.ack`` / ``PluginError`` can be asserted without parsing text.
    """

    DESCRIPTOR_INVALID = "ARTIFACT_DESCRIPTOR_INVALID"
    SLOT_UNDECLARED = "ARTIFACT_SLOT_UNDECLARED"
    DIRECTION_MISMATCH = "ARTIFACT_DIRECTION_MISMATCH"
    MEDIA_TYPE_MISMATCH = "ARTIFACT_MEDIA_TYPE_MISMATCH"
    PATH_ESCAPE = "ARTIFACT_PATH_ESCAPE"
    FILE_MISSING = "ARTIFACT_FILE_MISSING"
    EMPTY_FILE = "ARTIFACT_EMPTY_FILE"
    BYTE_LENGTH_MISMATCH = "ARTIFACT_BYTE_LENGTH_MISMATCH"
    DIGEST_MISMATCH = "ARTIFACT_DIGEST_MISMATCH"
    DUPLICATE_SLOT = "ARTIFACT_DUPLICATE_SLOT"
    REQUIRED_MISSING = "ARTIFACT_REQUIRED_MISSING"
    QUOTA_EXCEEDED = "ARTIFACT_QUOTA_EXCEEDED"
    STORE_REJECTED = "ARTIFACT_STORE_REJECTED"
    WRITE_FAILED = "ARTIFACT_WRITE_FAILED"
    CHANNEL_NOT_CONFIGURED = "ARTIFACT_CHANNEL_NOT_CONFIGURED"
    CONTENT_ID_INVALID = "ARTIFACT_CONTENT_ID_INVALID"
    CONTENT_ID_DUPLICATE = "ARTIFACT_CONTENT_ID_DUPLICATE"


#: Descriptor keys from F05 §7 plus the optional ``digest`` redundancy field.
#: v2 does not compute or store a digest; a supplied digest is only verified
#: against the staged bytes before import (never derived from / added to the
#: Host artifact reference).
_INGRESS_DESCRIPTOR_KEYS = frozenset(
    {"slot", "mediaType", "contentId", "stagingPath", "byteLength", "digest", "direction"}
)
#: Outbound mirror of the inbound descriptor key set: the same optional
#: ``contentId`` field is transported, so the Plugin can attach the multipart
#: ``Content-ID`` header a real SBI response references. No extra outbound key is
#: invented (no artifactRef, no digest, no direction).
_OUTBOUND_DESCRIPTOR_KEYS = frozenset(
    {"slot", "mediaType", "contentId", "stagingPath", "byteLength"}
)
_CONTENT_ID_TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+~-]*$")
_MAX_CONTENT_ID_LENGTH = 128
_CONTINUATION_SUFFIX = ".continuation"
_SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")
#: Inbound verification opens the staged file once (preferably with
#: ``O_NOFOLLOW``) and checks the *opened handle*: regular-file type, real-path
#: containment and a bounded read. This removes the ``lstat`` → ``resolve`` →
#: ``read_bytes`` TOCTOU window on a Plugin-writable directory.
_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_O_BINARY = getattr(os, "O_BINARY", 0)
_READ_CHUNK_BYTES = 65536


class _IngressArtifactFailure(Exception):
    """Internal fail-closed descriptor/import diagnostic (never escapes ack)."""

    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}")


@dataclass(frozen=True)
class DeliveryArtifact:
    """Host-produced response bytes handed to the Manager for outbound staging.

    The Host keeps ownership of the bytes and of every ``artifactRef``; the
    Manager only writes them into the Plugin's Host-owned ``outboundDirectory``
    and sends the relative descriptors. ``media_type`` must equal the declared
    Response output slot. ``content_id`` is the optional SBI ``Content-ID`` token
    (without ``<>``) the Host wants the Plugin to attach to that multipart part;
    it is forwarded verbatim in the descriptor and the Plugin emits the header.
    """

    slot: str
    media_type: str
    data: bytes
    content_id: str | None = None


@dataclass(frozen=True)
class _IngressArtifact:
    """One verified inbound staging file ready to import into the ArtifactStore."""

    slot: str
    media_type: str
    content_id: str | None
    staging_path: str
    byte_length: int
    digest: str | None
    path: Path
    data: bytes


@dataclass(frozen=True)
class _IngressArtifactDigest:
    """Exact imported inbound bytes recorded under one Event identity.

    The descriptor fingerprint alone cannot tell a genuine idempotent retry from
    a retry that re-stages *different* bytes at the same path (the v2 descriptor
    carries no required digest), so the accepted bytes are remembered here as
    their SHA-256 and length and re-checked when a duplicate arrives. Only the
    digest is kept, never the bytes themselves.
    """

    slot: str
    staging_path: str
    byte_length: int
    sha256: str


@dataclass(frozen=True)
class _IngressFingerprint:
    """Recorded identity of one ingress Event for idempotent duplicate handling.

    It is registered *before* verification so concurrent duplicates do not call
    the Host twice; ``artifacts`` is filled once the exact bytes have been
    imported. A Host-rejected Event unregisters its record so a retry is
    processed again instead of being silently attached.
    """

    fingerprint: str
    state: str
    artifacts: tuple[_IngressArtifactDigest, ...] = ()


@dataclass(frozen=True)
class PluginTimeouts:
    """集中配置的超时值；测试可注入较短的值。"""

    start: float = 10.0
    request: float = 10.0
    cancel: float = 5.0
    shutdown: float = 5.0
    terminate: float = 3.0
    grace_ms: int = 1000


@dataclass(frozen=True)
class PluginArtifactStaging:
    """Host-owned local staging roots and bounds for one Event/Delivery Plugin.

    The Plugin Package/IPC protocol already carries these two directories in
    ``host.initialize.payload.artifactStaging``; only the Host-side value was
    missing. The Host creates and owns both roots (the Plugin validates and must
    not create them) and keeps the raw N1/N2/... bytes on the filesystem: no
    bytes ever travel over IPC.

    This object is also the deployment boundary for the staging size/count
    limits: ingress import and outbound staging both enforce ``limits`` before
    reading/writing bytes. ``limits`` defaults to the existing
    :class:`~ca_agent_next.artifacts.ArtifactLimits` deployment baseline instead
    of re-declaring a second numeric vocabulary.

    Ingress artifact *import* is implemented by the ``ingress.event`` handling
    path of :class:`PluginProcess`: descriptors are verified, the bytes are
    published into the one Host :class:`ArtifactStore`, and the Event handed to
    the Host carries only the opaque Host references. Outbound delivery bytes
    are staged by :meth:`PluginProcess.stage_outbound_artifacts`.
    """

    inbound_directory: Path
    outbound_directory: Path
    limits: ArtifactLimits = field(default_factory=ArtifactLimits)

    def validate(self) -> "PluginArtifactStaging":
        """Both roots must already exist as directories; the Host never guesses."""
        for field_name, directory in (
            ("inboundDirectory", self.inbound_directory),
            ("outboundDirectory", self.outbound_directory),
        ):
            path = Path(directory)
            if not path.is_absolute():
                raise PluginError(
                    PluginErrorCode.INVALID_ARGUMENT,
                    "artifact staging directory must be absolute",
                    details={"field": field_name},
                )
            if not path.is_dir():
                raise PluginError(
                    PluginErrorCode.INVALID_ARGUMENT,
                    "artifact staging directory does not exist",
                    details={"field": field_name},
                )
        if Path(self.inbound_directory) == Path(self.outbound_directory):
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "artifact staging inbound and outbound directories must differ",
                details={"field": "artifactStaging"},
            )
        if type(self.limits) is not ArtifactLimits:
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "artifact staging limits must be an ArtifactLimits value",
                details={"field": "artifactStaging"},
            )
        try:
            self.limits.validate()
        except ArtifactError:
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "artifact staging limits are invalid",
                details={"field": "artifactStaging"},
            ) from None
        return self

    def payload(self) -> dict[str, str]:
        return {
            "inboundDirectory": str(self.inbound_directory),
            "outboundDirectory": str(self.outbound_directory),
        }


@dataclass(frozen=True)
class CancelledOutcome:
    target_operation_id: str
    disposition: str
    cancel_message_id: str
    correlation_id: str


@dataclass(frozen=True)
class ToolOutcome:
    invocation_id: str
    callable_id: str
    status: ToolStatus
    result: Mapping[str, Any] | None = None
    error: Mapping[str, Any] | None = None
    message_id: str | None = None
    cancellation: CancelledOutcome | None = None


@dataclass(frozen=True)
class DeliveryOutcome:
    delivery_id: str
    response_obligation_id: str
    status: str
    status_code: int | None = None
    message_id: str | None = None
    error: Mapping[str, Any] | None = None


@dataclass(frozen=True)
class IngressRecord:
    message_id: str
    disposition: str
    event: Event | None
    ack_payload: Mapping[str, Any]
    host_called: bool
    error_code: str | None = None


@dataclass(frozen=True)
class FrameRecord:
    direction: str
    frame: Mapping[str, Any]


def _non_blank_str(value: object) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _payload_keys(payload: Mapping[str, Any]) -> frozenset[str]:
    return frozenset(key for key in payload if isinstance(key, str))


class PluginProcess:
    """一个已加载 Manifest 的 Plugin 子进程及其 Extension 注册状态。"""

    def __init__(
        self,
        manifest: PluginManifest,
        host: Any,
        timeouts: PluginTimeouts,
        *,
        config: Mapping[str, Any] | None = None,
        artifact_staging: PluginArtifactStaging | None = None,
        artifact_store: ArtifactStore | None = None,
    ) -> None:
        self._manifest = manifest
        self._host = host
        self._timeouts = timeouts
        self._config = dict(config or {})
        self._artifact_staging = artifact_staging
        if artifact_store is not None and type(artifact_store) is not ArtifactStore:
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "artifact store must be the one Host ArtifactStore",
            )
        self._artifact_store = artifact_store
        self._lock = threading.RLock()
        self._write_lock = threading.Lock()
        self._state = PluginState.CONFIGURED
        self._extensions: frozenset[str] = frozenset()
        self._proc: subprocess.Popen[bytes] | None = None
        self._reader: threading.Thread | None = None
        self._stderr_reader: threading.Thread | None = None
        self._pending = PendingRegistry()
        self._seq = 0
        self._handshake_done = False
        self._handshake_error: PluginError | None = None
        self._initialize_message_id: str | None = None
        self._shutdown_message_id: str | None = None
        self._stopped_seen = False
        self._shutdown_in_flight = 0
        self._shutdown_inflight_divergent = False
        self._write_closed = False
        self._eof = False
        self._aborting = False
        self._ready_event = threading.Event()
        self._stopped_event = threading.Event()
        self._exited_event = threading.Event()
        self._diagnostics: deque[str] = deque(maxlen=200)
        self._frames: deque[FrameRecord] = deque(maxlen=_MAX_FRAME_RECORDS)
        self._ingress_records: deque[IngressRecord] = deque(
            maxlen=_MAX_FRAME_RECORDS
        )
        self._inbound_message_ids: dict[str, None] = {}
        self._event_fingerprints: dict[str, _IngressFingerprint] = {}
        self._tool_terminals: dict[str, ToolOutcome] = {}
        self._delivery_terminals: dict[str, DeliveryOutcome] = {}
        self._tool_dispatches = 0
        self._delivery_dispatches = 0
        self._unmatched_replies = 0
        self._duplicate_inbound = 0
        self._protocol_violations = 0

    # -- 只读视图 ----------------------------------------------------------

    @property
    def manifest(self) -> PluginManifest:
        return self._manifest

    @property
    def plugin_id(self) -> str:
        return self._manifest.plugin_id

    @property
    def pid(self) -> int | None:
        proc = self._proc
        return None if proc is None else proc.pid

    @property
    def exit_code(self) -> int | None:
        """已退出进程的退出码；进程尚在运行时为 ``None``。

        该值只用于运行证据（进程是否正常退出），不参与任何终态判定，
        也不能把 Plugin 自报状态提升为 Host 侧成功。
        """
        proc = self._proc
        return None if proc is None else proc.returncode

    @property
    def state(self) -> PluginState:
        with self._lock:
            return self._state

    @property
    def extensions(self) -> frozenset[str]:
        with self._lock:
            return self._extensions if self._state is PluginState.READY else frozenset()

    @property
    def timeouts(self) -> PluginTimeouts:
        return self._timeouts

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    @property
    def frames(self) -> tuple[FrameRecord, ...]:
        with self._lock:
            return tuple(self._frames)

    @property
    def ingress_records(self) -> tuple[IngressRecord, ...]:
        with self._lock:
            return tuple(self._ingress_records)

    @property
    def diagnostics(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(self._diagnostics)

    @property
    def tool_dispatches(self) -> int:
        return self._tool_dispatches

    @property
    def delivery_dispatches(self) -> int:
        return self._delivery_dispatches

    @property
    def unmatched_replies(self) -> int:
        return self._unmatched_replies

    @property
    def duplicate_inbound_frames(self) -> int:
        return self._duplicate_inbound

    @property
    def protocol_violations(self) -> int:
        return self._protocol_violations

    @property
    def shutdown_in_flight(self) -> int:
        """最近一次 ``plugin.stopped`` 中 Plugin **自报**的进程内在途操作数。

        这是 Plugin 侧诊断值，不是 Manager 待决计数的权威来源；Host 侧权威
        计数是本进程的 ``PendingRegistry``（见 :attr:`pending_count`）。
        """

        with self._lock:
            return self._shutdown_in_flight

    @property
    def shutdown_in_flight_divergent(self) -> bool:
        """最近一次停止时 Plugin 自报计数是否与 Host 本地待决数不一致。"""

        with self._lock:
            return self._shutdown_inflight_divergent

    def tool_terminal(self, invocation_id: str) -> ToolOutcome | None:
        with self._lock:
            return self._tool_terminals.get(invocation_id)

    def delivery_terminal(self, response_obligation_id: str) -> DeliveryOutcome | None:
        with self._lock:
            return self._delivery_terminals.get(response_obligation_id)

    # -- 生命周期 ----------------------------------------------------------

    def start(self) -> "PluginProcess":
        with self._lock:
            if self._state is not PluginState.CONFIGURED:
                raise PluginError(
                    PluginErrorCode.INVALID_ARGUMENT,
                    "plugin process has already been started",
                    details={"pluginId": self.plugin_id, "state": self._state.value},
                )
            self._state = PluginState.STARTING

        if self._artifact_staging is not None:
            # Fail before spawning a process if the Host-owned roots are unusable:
            # the Plugin would reject the handshake and exit anyway, but the Host
            # must not start a doomed peer.
            self._artifact_staging.validate()

        # 在任何进程启动前完成 initialize 帧的构造与 JSON 编码；非法 config
        # 或不可序列化的对象必须在这里失败，不能留下仍运行的 Plugin 进程。
        initialize_message_id = self._next_message_id()
        initialize_payload = {
            "pluginId": self._manifest.plugin_id,
            "expectedVersion": self._manifest.version,
            "ipcVersion": IPC_API_VERSION,
            "config": dict(self._config),
        }
        if self._artifact_staging is not None:
            # The protocol field already exists; the Host now supplies the two
            # Host-owned directories instead of omitting the whole object.
            initialize_payload["artifactStaging"] = (
                self._artifact_staging.payload()
            )
        try:
            initialize_data = encode_frame(
                initialize_message_id, "host.initialize", initialize_payload
            )
        except PluginError:
            with self._lock:
                self._state = PluginState.NOT_READY
            raise

        command = [str(self._manifest.executable_path), *self._manifest.args]
        kwargs: dict[str, Any] = {
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "cwd": str(self._manifest.package_root),
        }
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            self._proc = subprocess.Popen(command, **kwargs)
        except OSError as exc:
            with self._lock:
                self._state = PluginState.NOT_READY
            raise PluginError(
                PluginErrorCode.PROCESS_START_FAILED,
                "plugin process could not be started",
                details={"reason": type(exc).__name__},
            ) from None

        # Popen 成功之后的每条异常路径都必须回收进程、Reader Thread 注册表和
        # 进程状态，避免 NOT_READY 但仍运行的孤儿进程。
        self._initialize_message_id = initialize_message_id
        try:
            self._reader = threading.Thread(
                target=self._read_stdout,
                name=f"plugin-{self.plugin_id}-stdout",
                daemon=True,
            )
            self._stderr_reader = threading.Thread(
                target=self._read_stderr,
                name=f"plugin-{self.plugin_id}-stderr",
                daemon=True,
            )
            self._reader.start()
            self._stderr_reader.start()
            self._write_outbound(
                initialize_message_id,
                "host.initialize",
                initialize_payload,
                data=initialize_data,
            )
        except Exception as exc:
            self._abort_process("startup failure")
            if isinstance(exc, PluginError):
                raise
            raise PluginError(
                PluginErrorCode.PROCESS_START_FAILED,
                "plugin process could not be initialized",
                details={"reason": type(exc).__name__},
            ) from None

        if not self._ready_event.wait(self._timeouts.start):
            self._abort_process("startup timeout")
            raise PluginError(
                PluginErrorCode.IPC_TIMEOUT,
                "plugin did not complete the handshake before the startup timeout",
                details={"pluginId": self.plugin_id},
            )

        # Reader 收到 plugin.ready 后会通知启动线程；然而故障注入的 peer
        # 可以紧接着退出，Reader 的 EOF 清理会先将 READY -> NOT_READY。
        # 必须在同一锁下采样握手结果和退出状态，不能把这种 *已收到*
        # ready 的正常时序竞争误报为 IPC_TIMEOUT。
        with self._lock:
            error = self._handshake_error
            ready = self._state is PluginState.READY
            exited = self._eof
            handshake_accepted = self._handshake_done and error is None
        if error is not None:
            self._abort_process("handshake mismatch")
            raise error
        if not ready:
            self._abort_process(
                "startup process exit" if exited else "handshake incomplete"
            )
            if exited:
                phase = "after" if handshake_accepted else "before"
                raise PluginError(
                    PluginErrorCode.PROCESS_EXITED,
                    f"plugin process exited {phase} the startup handshake",
                    details={"pluginId": self.plugin_id, "phase": phase},
                )
            raise PluginError(
                PluginErrorCode.IPC_TIMEOUT,
                "plugin did not complete the handshake before the startup timeout",
                details={"pluginId": self.plugin_id},
            )
        return self

    def stop(self) -> None:
        with self._lock:
            if self._state is PluginState.STOPPED:
                return
            self._state = PluginState.STOPPING
            self._stopped_seen = False
            self._shutdown_in_flight = 0
            self._shutdown_inflight_divergent = False
        proc = self._proc
        if proc is not None and proc.poll() is None:
            try:
                shutdown_message_id = self._next_message_id()
                # 先登记 messageId，再写帧：plugin.stopped 可能立刻到达。
                self._shutdown_message_id = shutdown_message_id
                self._write_outbound(
                    shutdown_message_id,
                    "host.shutdown",
                    {"gracePeriodMs": self._timeouts.grace_ms},
                )
            except PluginError:
                pass
            self._stopped_event.wait(self._timeouts.shutdown)
        self._terminate()
        self._finalize_exit()
        with self._lock:
            self._state = PluginState.STOPPED
            self._extensions = frozenset()
            self._shutdown_message_id = None

    def wait_for_exit(self, timeout: float | None = None) -> bool:
        return self._exited_event.wait(self._timeouts.terminate if timeout is None else timeout)

    def wait_for_ingress(self, count: int, timeout: float | None = None) -> bool:
        limit = self._timeouts.start if timeout is None else timeout
        deadline = time.monotonic() + limit
        while time.monotonic() < deadline:
            with self._lock:
                if len(self._ingress_records) >= count:
                    return True
            time.sleep(0.005)
        return False

    def wait_for(self, predicate: Callable[["PluginProcess"], bool], timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate(self):
                return True
            time.sleep(0.005)
        return False

    # -- 进程 I/O ----------------------------------------------------------

    def _read_stderr(self) -> None:
        proc = self._proc
        if proc is None or proc.stderr is None:
            return
        try:
            for raw in proc.stderr:
                line = raw.decode("utf-8", errors="replace").rstrip()
                if not line:
                    continue
                with self._lock:
                    self._diagnostics.append(line)
                _LOG.debug("plugin %s stderr: %s", self.plugin_id, line)
        except (OSError, ValueError):
            return

    def _read_stdout(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            return
        try:
            while True:
                raw = proc.stdout.readline()
                if not raw:
                    break
                if not raw.strip():
                    continue
                try:
                    frame = parse_frame(raw)
                except PluginError as exc:
                    self._on_protocol_error(exc)
                    continue
                try:
                    self._dispatch(frame)
                except Exception:  # pragma: no cover - 防御性
                    _LOG.exception("plugin %s failed to handle frame", self.plugin_id)
        except (OSError, ValueError):
            pass
        finally:
            self._finalize_exit()

    def _on_protocol_error(self, error: PluginError) -> None:
        with self._lock:
            self._protocol_violations += 1
            self._diagnostics.append(f"PROTOCOL_VIOLATION {error.details}")
            if not self._handshake_done and self._handshake_error is None:
                self._handshake_error = error
                self._handshake_done = True
                self._ready_event.set()

    def _dispatch(self, frame: Frame) -> None:
        with self._lock:
            if frame.message_id in self._inbound_message_ids:
                self._duplicate_inbound += 1
                self._diagnostics.append(
                    f"DUPLICATE_INBOUND_MESSAGE_ID {frame.message_id} {frame.type}"
                )
                return
            self._inbound_message_ids[frame.message_id] = None
            if len(self._inbound_message_ids) > _MAX_INBOUND_MESSAGE_IDS:
                self._inbound_message_ids.pop(next(iter(self._inbound_message_ids)))
            handshake_done = self._handshake_done

        self._record_frame("plugin->host", frame.as_mapping())

        if not handshake_done and frame.type != "plugin.ready":
            self._on_protocol_error(
                PluginError(
                    PluginErrorCode.IPC_PROTOCOL_VIOLATION,
                    "plugin sent a frame before the handshake completed",
                    details={"type": frame.type},
                )
            )
            return

        if frame.type == "plugin.ready":
            self._on_ready(frame)
        elif frame.type == "ingress.event":
            self._on_ingress(frame)
        elif frame.type == "tools.result":
            self._on_tools_result(frame)
        elif frame.type == "delivery.result":
            self._on_delivery_result(frame)
        elif frame.type == "plugin.cancelled":
            self._on_cancelled(frame)
        elif frame.type == "plugin.stopped":
            self._on_stopped(frame)

    def _on_stopped(self, frame: Frame) -> None:
        """校验并处理 ``plugin.stopped``；错误关联/畸形 payload 均 fail closed。

        ``inFlightCount`` 的语义边界（见 AR-003-03 与 IPC 规范 §5.1）：

        - 它是 **Plugin 进程在停止瞬间自报的进程内在途操作数**，属于 Plugin
          侧诊断值；协议只要求它是非负整数。
        - 它不是 Manager 已知待决数的权威来源，也不是 Host 操作的终态依据。
          Host 侧的权威计数是本进程的 ``PendingRegistry``。
        - 两者不相等时只记录诊断 ``SHUTDOWN_INFLIGHT_DIVERGENCE``，不升级为
          协议违规，也不改变任何操作的终态判定。
        - 无论 Plugin 自报多少，Host 侧在 ``plugin.stopped`` 时仍未获终态的
          Tool/Delivery 一律收敛为 ``UNKNOWN``：停止确认不能证明这些操作已完成。
        """
        payload = frame.payload
        if _payload_keys(payload) != frozenset({"inFlightCount"}):
            self._note_protocol_violation("SHUTDOWN_PAYLOAD_INVALID", frame)
            return
        in_flight = payload["inFlightCount"]
        if (
            not isinstance(in_flight, int)
            or isinstance(in_flight, bool)
            or in_flight < 0
        ):
            self._note_protocol_violation("SHUTDOWN_INFLIGHT_INVALID", frame)
            return
        with self._lock:
            expected = self._shutdown_message_id
            if expected is None:
                self._note_protocol_violation_locked(
                    "SHUTDOWN_NOT_REQUESTED", frame
                )
                return
            if frame.correlation_id != expected:
                self._note_protocol_violation_locked(
                    "SHUTDOWN_CORRELATION_MISMATCH", frame
                )
                return
            if self._stopped_seen:
                self._note_protocol_violation_locked("SHUTDOWN_DUPLICATE", frame)
                return
            self._stopped_seen = True
            self._shutdown_in_flight = in_flight
            host_pending = len(self._pending)
            if in_flight != host_pending:
                self._shutdown_inflight_divergent = True
                self._diagnostics.append(
                    "SHUTDOWN_INFLIGHT_DIVERGENCE "
                    f"plugin={in_flight} host={host_pending}"
                )
        # Host 侧 PendingRegistry 是权威：未被证实的操作不得提升为成功或
        # 普通完成。这里不依赖 Plugin 自报计数是否为零。
        self._abort_pending(ToolStatus.UNKNOWN)
        self._stopped_event.set()

    def _note_protocol_violation(self, reason: str, frame: Frame) -> None:
        with self._lock:
            self._note_protocol_violation_locked(reason, frame)

    def _note_protocol_violation_locked(self, reason: str, frame: Frame) -> None:
        self._protocol_violations += 1
        self._diagnostics.append(f"PROTOCOL_VIOLATION {reason} {frame.type}")

    def _on_ready(self, frame: Frame) -> None:
        error: PluginError | None = None
        with self._lock:
            if self._handshake_done:
                self._protocol_violations += 1
                return
            self._handshake_done = True
            if frame.correlation_id != self._initialize_message_id:
                error = PluginError(
                    PluginErrorCode.HANDSHAKE_MISMATCH,
                    "plugin.ready does not correlate with host.initialize",
                )
            elif _payload_keys(frame.payload) != frozenset(
                {"pluginId", "pluginVersion", "ipcVersion", "extensions"}
            ):
                error = PluginError(
                    PluginErrorCode.HANDSHAKE_MISMATCH,
                    "plugin.ready payload does not match the handshake contract",
                )
            elif frame.payload.get("pluginId") != self._manifest.plugin_id:
                error = PluginError(
                    PluginErrorCode.HANDSHAKE_MISMATCH,
                    "plugin.ready pluginId does not match the manifest",
                )
            elif frame.payload.get("pluginVersion") != self._manifest.version:
                error = PluginError(
                    PluginErrorCode.HANDSHAKE_MISMATCH,
                    "plugin.ready pluginVersion does not match the manifest",
                )
            elif frame.payload.get("ipcVersion") != IPC_API_VERSION:
                error = PluginError(
                    PluginErrorCode.HANDSHAKE_MISMATCH,
                    "plugin.ready ipcVersion does not match the manifest",
                )
            else:
                raw_extensions = frame.payload.get("extensions")
                if not isinstance(raw_extensions, list) or not all(
                    isinstance(item, str) for item in raw_extensions
                ):
                    error = PluginError(
                        PluginErrorCode.HANDSHAKE_MISMATCH,
                        "plugin.ready extensions must be a string array",
                    )
                elif len(set(raw_extensions)) != len(raw_extensions):
                    error = PluginError(
                        PluginErrorCode.HANDSHAKE_MISMATCH,
                        "plugin.ready extensions contain duplicates",
                    )
                elif frozenset(raw_extensions) != self._manifest.extensions:
                    error = PluginError(
                        PluginErrorCode.HANDSHAKE_MISMATCH,
                        "plugin.ready extensions do not match the manifest",
                        details={
                            "declared": sorted(self._manifest.extensions),
                            "reported": sorted(raw_extensions),
                        },
                    )
                else:
                    self._extensions = frozenset(raw_extensions)
                    self._state = PluginState.READY
            if error is not None:
                self._handshake_error = error
                self._state = PluginState.NOT_READY
                self._extensions = frozenset()
                self._diagnostics.append(f"HANDSHAKE_MISMATCH {error.message}")
            self._ready_event.set()

    # -- Event ingress -----------------------------------------------------

    def _on_ingress(self, frame: Frame) -> None:
        payload = frame.payload
        event_value = payload.get("eventId")
        event_id = event_value if isinstance(event_value, str) else ""
        event, descriptors, error_code, error_detail = self._validate_ingress(payload)

        if event is None:
            # A rejected Event never consumes the bytes the Plugin staged for it,
            # so remove the lexically-contained staged files best effort instead
            # of leaking Host-owned inbound files on every validation rejection.
            self._cleanup_raw_staged_artifacts(payload)
            self._reject_ingress(
                frame,
                event_id,
                error_code or "EVENT_REJECTED",
                error_detail or "event is invalid",
            )
            return

        fingerprint = self._fingerprint(event, descriptors)
        with self._lock:
            previous = self._event_fingerprints.get(event.event_id)
        if previous is not None:
            disposition = (
                "duplicate_attached"
                if previous.fingerprint == fingerprint
                and self._duplicate_bytes_match(previous.artifacts, descriptors)
                else "conflict"
            )
            # The retried bytes are never imported on either disposition, so the
            # files the retry re-staged must not be left behind in the Host-owned
            # inbound root.
            self._cleanup_staged_artifacts(descriptors)
            if disposition == "duplicate_attached":
                ack = {"eventId": event.event_id, "disposition": disposition}
            else:
                ack = {
                    "eventId": event.event_id,
                    "disposition": disposition,
                    "error": {
                        "code": "EVENT_CONFLICT",
                        "message": "event identity conflicts with a previous event",
                        "retryable": False,
                    },
                }
            self._try_send_ack(ack, frame.message_id)
            with self._lock:
                self._ingress_records.append(
                    IngressRecord(
                        message_id=frame.message_id,
                        disposition=disposition,
                        event=event,
                        ack_payload=ack,
                        host_called=False,
                        error_code=None if disposition == "duplicate_attached" else "EVENT_CONFLICT",
                    )
                )
            return

        # 先登记指纹，保证并发重复 ingress 不会重复调用 Host。
        with self._lock:
            self._event_fingerprints[event.event_id] = _IngressFingerprint(
                fingerprint=fingerprint, state="accepted"
            )
            if len(self._event_fingerprints) > _MAX_EVENT_FINGERPRINTS:
                self._event_fingerprints.pop(next(iter(self._event_fingerprints)))

        ingress_invocation: str | None = None
        if descriptors:
            try:
                verified = self._verify_ingress_artifacts(descriptors)
                event, ingress_invocation = self._import_ingress_artifacts(
                    event, verified
                )
                self._record_ingress_artifacts(event.event_id, fingerprint, verified)
            except _IngressArtifactFailure as exc:
                # Import never happened: unregister the fingerprint so a corrected
                # retry of the same Event identity is re-validated, never silently
                # attached to an Event the Host never received.
                self._cleanup_staged_artifacts(descriptors)
                self._unregister_ingress_fingerprint(event.event_id, fingerprint)
                if ingress_invocation is not None:  # pragma: no cover - defensive
                    self._release_ingress_invocation(ingress_invocation)
                self._reject_ingress(frame, event_id, exc.code, exc.detail)
                return

        host_called = False
        try:
            self._host.handle_event(event)
            host_called = True
            ack = {"eventId": event.event_id, "disposition": "accepted"}
            error_code = None
        except HostError as exc:
            host_called = True
            error_code = exc.code
            # The Host never accepted the Event, so its identity must not turn a
            # corrected retry into a duplicate_attached ack.
            self._unregister_ingress_fingerprint(event.event_id, fingerprint)
            ack = {
                "eventId": event.event_id,
                "disposition": "rejected",
                "error": {
                    "code": exc.code,
                    "message": exc.safe_message,
                    "retryable": False,
                },
            }
        except Exception:
            host_called = True
            error_code = "HOST_ERROR"
            self._unregister_ingress_fingerprint(event.event_id, fingerprint)
            ack = {
                "eventId": event.event_id,
                "disposition": "rejected",
                "error": {
                    "code": "HOST_ERROR",
                    "message": "host rejected event",
                    "retryable": False,
                },
            }
        finally:
            # The Host has now consumed the Event (or refused it). Nothing reads
            # the staged inputs after this hand-off -- not even a continuation,
            # whose waiting-Run snapshot carries only Resolver facts and whose
            # own Event carries its own refs -- so the ingress Invocation is
            # sealed on every path and its empty state reclaimed immediately.
            if ingress_invocation is not None:
                self._release_ingress_invocation(ingress_invocation)

        self._try_send_ack(ack, frame.message_id)
        with self._lock:
            self._ingress_records.append(
                IngressRecord(
                    message_id=frame.message_id,
                    disposition=ack["disposition"],
                    event=event,
                    ack_payload=ack,
                    host_called=host_called,
                    error_code=error_code,
                )
            )

    def _reject_ingress(
        self,
        frame: Frame,
        event_id: str,
        code: str,
        detail: str,
    ) -> None:
        ack = {
            "eventId": event_id,
            "disposition": "rejected",
            "error": {
                "code": code,
                "message": detail,
                "retryable": False,
            },
        }
        self._try_send_ack(ack, frame.message_id)
        with self._lock:
            self._ingress_records.append(
                IngressRecord(
                    message_id=frame.message_id,
                    disposition="rejected",
                    event=None,
                    ack_payload=ack,
                    host_called=False,
                    error_code=code,
                )
            )

    # -- Inbound artifact import (F05 §7～§8) ------------------------------

    def _import_ingress_artifacts(
        self,
        event: Event,
        artifacts: Sequence[_IngressArtifact],
    ) -> tuple[Event, str]:
        """Import verified inbound bytes and return the Event with Host refs.

        The one Host :class:`ArtifactStore` is the only artifact authority: the
        Plugin-supplied ``stagingPath`` never leaves this method, and the Event
        handed to the Host carries only opaque Host ``artifactRef`` values. Any
        publish failure releases the whole ingress invocation so no partial
        input set is readable.

        The returned invocation id is the caller's handle for the bounded
        lifecycle: :meth:`_release_ingress_invocation` seals it as soon as the
        Event has been handed to the Host (success *or* rejection), so staged
        inputs are never retained until ``store.close()``.
        """
        store = self._artifact_store
        if store is None:  # pragma: no cover - guarded during validation
            raise _IngressArtifactFailure(
                PluginArtifactCode.CHANNEL_NOT_CONFIGURED,
                "ingress artifact import requires the Host ArtifactStore",
            )
        invocation_id = f"ingress:{uuid.uuid4().hex}"
        refs: list[str] = []
        try:
            for artifact in artifacts:
                binding = store.publish_input(
                    invocation_id,
                    artifact.slot,
                    artifact.media_type,
                    artifact.data,
                )
                refs.append(binding.artifact_ref)
        except ArtifactError as exc:
            try:
                store.release(invocation_id)
            except Exception:  # noqa: BLE001 - cleanup is best effort
                pass
            raise _IngressArtifactFailure(
                PluginArtifactCode.STORE_REJECTED,
                "the Host ArtifactStore rejected the staged artifact: " + exc.code,
            ) from None
        except Exception as exc:  # noqa: BLE001 - store defect stays fail-closed
            try:
                store.release(invocation_id)
            except Exception:  # noqa: BLE001
                pass
            raise _IngressArtifactFailure(
                PluginArtifactCode.STORE_REJECTED,
                "the Host ArtifactStore failed: " + type(exc).__name__,
            ) from None
        self._cleanup_inbound(artifacts)
        return replace(event, artifact_refs=tuple(refs)), invocation_id

    def _release_ingress_invocation(self, invocation_id: str) -> None:
        """Seal one ingress invocation and reclaim its (now empty) state.

        Called after every Host hand-off, including a rejected Event. The Host
        validates and consumes the opaque refs synchronously inside
        ``handle_event``; a declared continuation never needs the *original*
        Event's refs because the waiting-Run snapshot keeps only the
        Resolver-bound facts and the continuation Event carries its own refs.
        Sealing drops the staged inputs and marks the invocation completed;
        ``expire()`` then removes the empty state right away, so N accepted
        Events cannot accumulate retained invocations while the bounded
        completed-tombstone ring in the Store still prevents id reuse.

        Cleanup is best effort: an unexpected Store defect must never turn an
        already-decided ingress ack into a different outcome.
        """
        store = self._artifact_store
        if store is None:  # pragma: no cover - only reachable when configured
            return
        try:
            store.seal_invocation(invocation_id)
        except Exception:  # noqa: BLE001 - cleanup is best effort
            pass
        try:
            store.expire()
        except Exception:  # noqa: BLE001
            pass

    @classmethod
    def _cleanup_inbound(cls, artifacts: Sequence[_IngressArtifact]) -> None:
        """Best-effort removal of the imported inbound files (F05 §8)."""
        cls._cleanup_staged_paths([artifact.path for artifact in artifacts])

    def _duplicate_bytes_match(
        self,
        recorded: Sequence[_IngressArtifactDigest],
        descriptors: Sequence[Mapping[str, Any]],
    ) -> bool:
        """True when a duplicate's re-staged bytes equal the imported bytes.

        A v2 descriptor carries no required ``digest``, so the descriptor
        fingerprint alone cannot distinguish a genuine idempotent retry from a
        retry that re-staged *different* bytes at the same staging path. The
        recorded SHA-256/length of the bytes imported by the first attempt is
        re-checked here (bounded read, never imported again). A duplicate that
        does not re-stage its files is still a duplicate — the first attempt
        already imported the exact bytes — but any re-staged bytes that differ
        make the Event a conflict.
        """
        if not recorded:
            return True
        if len(recorded) != len(descriptors):
            return False
        for expected, descriptor in zip(recorded, descriptors):
            if (
                descriptor.get("slot") != expected.slot
                or descriptor.get("stagingPath") != expected.staging_path
            ):
                return False
            path = self._staged_path(descriptor.get("stagingPath"))
            if path is None:
                return False
            try:
                info = path.lstat()
            except OSError:
                continue  # not re-staged: nothing contradicts the recorded bytes
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                return False
            if info.st_size != expected.byte_length:
                return False
            try:
                with path.open("rb") as handle:
                    data = handle.read(expected.byte_length + 1)
            except OSError:
                return False
            if len(data) != expected.byte_length:
                return False
            if hashlib.sha256(data).hexdigest() != expected.sha256:
                return False
        return True

    def _record_ingress_artifacts(
        self,
        event_id: str,
        fingerprint: str,
        artifacts: Sequence[_IngressArtifact],
    ) -> None:
        """Attach the exact bytes the first attempt imported to its fingerprint."""
        digests = tuple(
            _IngressArtifactDigest(
                slot=artifact.slot,
                staging_path=artifact.staging_path,
                byte_length=artifact.byte_length,
                sha256=hashlib.sha256(artifact.data).hexdigest(),
            )
            for artifact in artifacts
        )
        with self._lock:
            current = self._event_fingerprints.get(event_id)
            if current is not None and current.fingerprint == fingerprint:
                self._event_fingerprints[event_id] = _IngressFingerprint(
                    fingerprint=fingerprint,
                    state="accepted",
                    artifacts=digests,
                )

    def _unregister_ingress_fingerprint(self, event_id: str, fingerprint: str) -> None:
        """Forget an Event identity the Host never accepted (fail-closed retry)."""
        with self._lock:
            current = self._event_fingerprints.get(event_id)
            if current is not None and current.fingerprint == fingerprint:
                del self._event_fingerprints[event_id]

    def _staged_path(self, staging_path: object) -> Path | None:
        """Lexically-contained staged file path, or ``None`` when unusable.

        Used only by duplicate-byte verification and best-effort cleanup; it
        applies the same lexical containment rules as the import path and never
        resolves a symbolic link.
        """
        if not isinstance(staging_path, str):
            return None
        staging = self._artifact_staging
        if staging is None:
            return None
        try:
            return self._resolve_inbound_path(
                Path(staging.inbound_directory), staging_path
            )
        except _IngressArtifactFailure:
            return None

    def _cleanup_staged_artifacts(
        self, descriptors: Sequence[Mapping[str, Any]]
    ) -> None:
        """Best-effort removal of files a non-importing attempt staged."""
        paths: list[Path] = []
        for descriptor in descriptors:
            if not isinstance(descriptor, Mapping):
                continue
            path = self._staged_path(descriptor.get("stagingPath"))
            if path is not None:
                paths.append(path)
        self._cleanup_staged_paths(paths)

    def _cleanup_raw_staged_artifacts(self, payload: Mapping[str, Any]) -> None:
        """Best-effort cleanup for a rejected payload with unvalidated descriptors.

        Only lexically-contained relative ``stagingPath`` values are considered;
        absolute, traversal and malformed paths are ignored exactly like the
        import path does.
        """
        raw = payload.get("artifacts")
        if not isinstance(raw, list):
            return
        paths: list[Path] = []
        for item in raw:
            if not isinstance(item, Mapping):
                continue
            path = self._staged_path(item.get("stagingPath"))
            if path is not None:
                paths.append(path)
        self._cleanup_staged_paths(paths)

    @staticmethod
    def _cleanup_staged_paths(paths: Sequence[Path]) -> None:
        """Unlink staged files and prune their now-empty parent directories.

        Every path is lexically inside the Host-owned inbound root (checked by
        :meth:`_staged_path`); cleanup is best effort, so a missing file or an
        unremovable directory never changes the ack.
        """
        parents: set[Path] = set()
        for path in paths:
            try:
                path.unlink()
            except OSError:
                continue
            parents.add(path.parent)
        for parent in sorted(parents, key=lambda item: len(item.parts), reverse=True):
            try:
                parent.rmdir()
            except OSError:
                pass

    def _validate_ingress(
        self, payload: Mapping[str, Any]
    ) -> tuple[
        Event | None,
        tuple[_IngressArtifact, ...],
        str | None,
        str | None,
    ]:
        allowed = {
            "eventId",
            "ingressId",
            "eventType",
            "externalRequestId",
            "responseChannelId",
            "source",
            "payload",
            "artifacts",
        }
        if _payload_keys(payload) - allowed:
            return None, (), "UNKNOWN_FIELD", "ingress.event payload has an unknown field"
        for required in ("eventId", "ingressId", "eventType", "source", "payload"):
            if required not in payload:
                return None, (), "MISSING_FIELD", f"ingress.event is missing {required}"

        event_id = payload["eventId"]
        ingress_id = payload["ingressId"]
        event_type = payload["eventType"]
        for name, value in (
            ("eventId", event_id),
            ("ingressId", ingress_id),
            ("eventType", event_type),
        ):
            if not _non_blank_str(value):
                return None, (), "FIELD_INVALID", f"ingress.event {name} is invalid"

        if ingress_id != self._manifest.plugin_id:
            return None, (), "INGRESS_ID_MISMATCH", "ingressId does not match the manifest id"
        binding = self._manifest.event_bindings.get(event_type)
        if binding is None:
            return (
                None,
                (),
                "EVENT_TYPE_UNDECLARED",
                "eventType is not declared by the manifest",
            )

        source = payload["source"]
        if not isinstance(source, Mapping):
            return None, (), "SOURCE_INVALID", "ingress.event source must be an object"
        if not is_json_value(source):
            return (
                None,
                (),
                "SOURCE_INVALID",
                "ingress.event source is not a JSON object",
            )
        for key in ("protocol", "peerId"):
            if not _non_blank_str(source.get(key)):
                return (
                    None,
                    (),
                    "SOURCE_INVALID",
                    f"ingress.event source.{key} is invalid",
                )

        artifacts_raw = payload.get("artifacts", [])
        if not isinstance(artifacts_raw, list):
            return (
                None,
                (),
                "ARTIFACTS_INVALID",
                "ingress.event artifacts must be an array",
            )
        try:
            artifacts = self._validate_ingress_artifacts(event_type, artifacts_raw)
        except _IngressArtifactFailure as exc:
            return None, (), exc.code, exc.detail

        body = payload["payload"]
        if not isinstance(body, Mapping):
            return None, (), "PAYLOAD_INVALID", "ingress.event payload must be an object"
        if not is_json_value(body):
            return (
                None,
                (),
                "PAYLOAD_INVALID",
                "ingress.event payload is not valid JSON",
            )
        schema_errors = validate_instance(binding.request_schema, body)
        if schema_errors:
            return (
                None,
                (),
                "PAYLOAD_SCHEMA_INVALID",
                "ingress.event payload does not match requestSchema",
            )

        external_request_id = payload.get("externalRequestId")
        response_channel_id = payload.get("responseChannelId")
        for name, value in (
            ("externalRequestId", external_request_id),
            ("responseChannelId", response_channel_id),
        ):
            if value is not None and not _non_blank_str(value):
                return None, (), "FIELD_INVALID", f"ingress.event {name} is invalid"

        event = Event(
            event_id=event_id,
            ingress_id=ingress_id,
            event_type=event_type,
            payload=dict(body),
            source=dict(source),
            external_request_id=external_request_id,
            response_channel_id=response_channel_id,
            artifact_refs=(),
        )
        return event, artifacts, None, None

    def _validate_ingress_artifacts(
        self, event_type: str, raw: Sequence[object]
    ) -> tuple[Mapping[str, Any], ...]:
        """Validate the staged descriptor *declarations* (no filesystem reads).

        This is the structural half of F05 §7～§8: channel configured, declared
        slot/direction/media type, unique slot, size bounds, lexical relative-path
        containment (absolute, traversal) and every required input slot. File
        existence, symlink resolution, real byte length and the optional digest
        are verified by :meth:`_verify_ingress_artifacts` only for a new Event, so
        an idempotent duplicate does not need the bytes again; a duplicate that
        *does* re-stage bytes has them compared against the imported digest.
        """
        if not raw:
            return ()
        staging = self._artifact_staging
        if staging is None or self._artifact_store is None:
            raise _IngressArtifactFailure(
                PluginArtifactCode.CHANNEL_NOT_CONFIGURED,
                "artifact staging is not configured for this Plugin",
            )
        limits = staging.limits
        if len(raw) > limits.max_attachments:
            raise _IngressArtifactFailure(
                PluginArtifactCode.QUOTA_EXCEEDED,
                "ingress artifact count exceeds maxAttachments",
            )
        binding = self._manifest.event_bindings.get(event_type)
        if binding is None:  # pragma: no cover - checked before descriptors
            raise _IngressArtifactFailure(
                PluginArtifactCode.SLOT_UNDECLARED,
                "event type is not declared by the manifest",
            )
        declared_input = {slot.slot: slot for slot in binding.input_artifacts}
        response = self._manifest.response_bindings.get(event_type)
        declared_output = (
            {slot.slot: slot for slot in response.output_artifacts}
            if response is not None
            else {}
        )
        inbound_root = Path(staging.inbound_directory)

        descriptors: list[Mapping[str, Any]] = []
        seen: set[str] = set()
        aggregate = 0
        for index, item in enumerate(raw):
            if not isinstance(item, Mapping):
                raise _IngressArtifactFailure(
                    PluginArtifactCode.DESCRIPTOR_INVALID,
                    f"artifact descriptor {index} must be an object",
                )
            unknown = set(item) - _INGRESS_DESCRIPTOR_KEYS
            if unknown:
                raise _IngressArtifactFailure(
                    PluginArtifactCode.DESCRIPTOR_INVALID,
                    f"artifact descriptor {index} has an unknown field",
                )
            slot = item.get("slot")
            if not _non_blank_str(slot):
                raise _IngressArtifactFailure(
                    PluginArtifactCode.DESCRIPTOR_INVALID,
                    f"artifact descriptor {index} slot is invalid",
                )
            direction = item.get("direction")
            if direction is not None and (
                not isinstance(direction, str) or direction.lower() != "input"
            ):
                raise _IngressArtifactFailure(
                    PluginArtifactCode.DIRECTION_MISMATCH,
                    f"artifact descriptor {index} is not an inbound artifact",
                )
            media_type = item.get("mediaType")
            if not _non_blank_str(media_type):
                raise _IngressArtifactFailure(
                    PluginArtifactCode.DESCRIPTOR_INVALID,
                    f"artifact descriptor {index} mediaType is invalid",
                )
            content_id = item.get("contentId")
            if content_id is not None and not _non_blank_str(content_id):
                raise _IngressArtifactFailure(
                    PluginArtifactCode.DESCRIPTOR_INVALID,
                    f"artifact descriptor {index} contentId is invalid",
                )
            staging_path = item.get("stagingPath")
            if not _non_blank_str(staging_path):
                raise _IngressArtifactFailure(
                    PluginArtifactCode.DESCRIPTOR_INVALID,
                    f"artifact descriptor {index} stagingPath is invalid",
                )
            byte_length = item.get("byteLength")
            if (
                not isinstance(byte_length, int)
                or isinstance(byte_length, bool)
                or byte_length <= 0
            ):
                raise _IngressArtifactFailure(
                    PluginArtifactCode.DESCRIPTOR_INVALID,
                    f"artifact descriptor {index} byteLength is invalid",
                )
            digest_value = item.get("digest")
            canonical_digest: str | None = None
            if digest_value is not None:
                if not isinstance(digest_value, str):
                    raise _IngressArtifactFailure(
                        PluginArtifactCode.DESCRIPTOR_INVALID,
                        f"artifact descriptor {index} digest is invalid",
                    )
                raw_digest = digest_value.strip()
                if raw_digest.lower().startswith("sha256:"):
                    raw_digest = raw_digest[len("sha256:") :]
                if _SHA256_HEX_RE.fullmatch(raw_digest) is None:
                    raise _IngressArtifactFailure(
                        PluginArtifactCode.DESCRIPTOR_INVALID,
                        f"artifact descriptor {index} digest is not a SHA-256 hex value",
                    )
                canonical_digest = raw_digest.lower()

            if slot not in declared_input:
                if slot in declared_output:
                    raise _IngressArtifactFailure(
                        PluginArtifactCode.DIRECTION_MISMATCH,
                        f"artifact slot {slot!r} is declared for outbound, not inbound",
                    )
                raise _IngressArtifactFailure(
                    PluginArtifactCode.SLOT_UNDECLARED,
                    f"artifact slot {slot!r} is not declared for this ingress Event",
                )
            if slot in seen:
                raise _IngressArtifactFailure(
                    PluginArtifactCode.DUPLICATE_SLOT,
                    f"artifact slot {slot!r} appears more than once",
                )
            declared = declared_input[slot]
            if media_type != declared.media_type:
                raise _IngressArtifactFailure(
                    PluginArtifactCode.MEDIA_TYPE_MISMATCH,
                    f"artifact slot {slot!r} media type does not match the manifest",
                )
            if byte_length > limits.max_artifact_bytes:
                raise _IngressArtifactFailure(
                    PluginArtifactCode.QUOTA_EXCEEDED,
                    f"artifact slot {slot!r} exceeds maxArtifactBytes",
                )
            aggregate += byte_length
            if aggregate > limits.max_aggregate_bytes:
                raise _IngressArtifactFailure(
                    PluginArtifactCode.QUOTA_EXCEEDED,
                    "ingress artifacts exceed maxAggregateBytes",
                )
            self._resolve_inbound_path(inbound_root, staging_path)
            seen.add(slot)
            descriptors.append(
                {
                    "slot": slot,
                    "mediaType": media_type,
                    "contentId": content_id,
                    "stagingPath": staging_path.replace("\\", "/"),
                    "byteLength": byte_length,
                    "digest": canonical_digest,
                }
            )

        missing = sorted(
            slot.slot
            for slot in binding.input_artifacts
            if slot.required and slot.slot not in seen
        )
        if missing:
            raise _IngressArtifactFailure(
                PluginArtifactCode.REQUIRED_MISSING,
                "a required input artifact slot has no staged file: "
                + ", ".join(missing),
            )
        return tuple(descriptors)

    def _verify_ingress_artifacts(
        self, descriptors: Sequence[Mapping[str, Any]]
    ) -> tuple[_IngressArtifact, ...]:
        """Verify the staged files for a new Event and read the exact bytes."""
        staging = self._artifact_staging
        if staging is None:  # pragma: no cover - guarded by validation
            raise _IngressArtifactFailure(
                PluginArtifactCode.CHANNEL_NOT_CONFIGURED,
                "artifact staging is not configured for this Plugin",
            )
        try:
            real_root = Path(staging.inbound_directory).resolve(strict=True)
        except OSError:
            raise _IngressArtifactFailure(
                PluginArtifactCode.CHANNEL_NOT_CONFIGURED,
                "artifact inbound directory is not readable",
            ) from None
        verified: list[_IngressArtifact] = []
        for descriptor in descriptors:
            slot = descriptor["slot"]
            byte_length = descriptor["byteLength"]
            digest = descriptor["digest"]
            path = self._resolve_inbound_path(
                real_root, descriptor["stagingPath"]
            )
            fd: int | None = None
            try:
                # P2-6: one opened handle is the authority. ``lstat`` /
                # ``resolve`` / ``read_bytes`` are not separate steps, so a
                # Plugin-side swap cannot redirect the bytes that get verified.
                fd = self._open_inbound_handle(path, slot)
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode):
                    raise _IngressArtifactFailure(
                        PluginArtifactCode.PATH_ESCAPE,
                        f"artifact slot {slot!r} staging path is not a regular file",
                    )
                handle_path = self._fd_real_path(fd)
                if handle_path is not None:
                    # The fd path names the opened object itself; a swap after
                    # ``open`` cannot make this point somewhere else.
                    try:
                        handle_path.relative_to(real_root)
                    except ValueError:
                        raise _IngressArtifactFailure(
                            PluginArtifactCode.PATH_ESCAPE,
                            f"artifact slot {slot!r} staging path escapes "
                            "the inbound directory",
                        ) from None
                else:
                    self._check_inbound_handle_fallback(
                        path, real_root, info, slot
                    )
                if info.st_size != byte_length:
                    raise _IngressArtifactFailure(
                        PluginArtifactCode.BYTE_LENGTH_MISMATCH,
                        f"artifact slot {slot!r} declared byteLength does not "
                        "match the file",
                    )
                if info.st_size <= 0:
                    raise _IngressArtifactFailure(
                        PluginArtifactCode.EMPTY_FILE,
                        f"artifact slot {slot!r} staged file is empty",
                    )
                # Read at most ``byteLength + 1``: one extra byte proves the
                # file grew after the size check instead of buffering it all.
                data = self._read_inbound_bytes(fd, byte_length, slot)
            finally:
                if fd is not None:
                    os.close(fd)
            if len(data) > byte_length:
                raise _IngressArtifactFailure(
                    PluginArtifactCode.BYTE_LENGTH_MISMATCH,
                    f"artifact slot {slot!r} staged file grew after the "
                    "declared length was verified",
                )
            if not data:
                raise _IngressArtifactFailure(
                    PluginArtifactCode.EMPTY_FILE,
                    f"artifact slot {slot!r} staged file is empty",
                )
            if len(data) != byte_length:
                raise _IngressArtifactFailure(
                    PluginArtifactCode.BYTE_LENGTH_MISMATCH,
                    f"artifact slot {slot!r} actual byte count does not match byteLength",
                )
            if digest is not None and hashlib.sha256(data).hexdigest() != digest:
                raise _IngressArtifactFailure(
                    PluginArtifactCode.DIGEST_MISMATCH,
                    f"artifact slot {slot!r} digest does not match the file",
                )
            verified.append(
                _IngressArtifact(
                    slot=slot,
                    media_type=descriptor["mediaType"],
                    content_id=descriptor["contentId"],
                    staging_path=descriptor["stagingPath"],
                    byte_length=byte_length,
                    digest=digest,
                    path=path,
                    data=data,
                )
            )
        return tuple(verified)

    def _open_inbound_handle(self, path: Path, slot: str) -> int:
        """Open one staged file read-only, refusing to follow a final symlink.

        ``O_NOFOLLOW`` is the primary defence where the platform offers it. A
        platform without it (Windows) still gets the opened-handle checks in
        :meth:`_verify_ingress_artifacts`, which detect the escape from the
        handle's real path or, for the fallback, from the file identity.
        """
        flags = os.O_RDONLY | _O_BINARY
        if _O_NOFOLLOW:
            flags |= _O_NOFOLLOW
        try:
            return os.open(path, flags)
        except OSError as exc:
            if _O_NOFOLLOW and exc.errno in (errno.ELOOP, errno.EMLINK):
                raise _IngressArtifactFailure(
                    PluginArtifactCode.PATH_ESCAPE,
                    f"artifact slot {slot!r} staging path is a symbolic link",
                ) from None
            raise _IngressArtifactFailure(
                PluginArtifactCode.FILE_MISSING,
                f"artifact slot {slot!r} staged file is missing",
            ) from None

    @staticmethod
    def _fd_real_path(fd: int) -> Path | None:
        """Real path of an opened handle where the OS exposes it.

        Linux exposes ``/proc/self/fd/N`` and the BSDs/macOS ``/dev/fd/N``; both
        name the opened object, not the path that was opened. Windows has no
        such handle-to-path link, so the caller falls back to an identity check.
        """
        for template in ("/proc/self/fd/{fd}", "/dev/fd/{fd}"):
            try:
                target = os.readlink(template.format(fd=fd))
            except (OSError, NotImplementedError):
                continue
            if target.endswith(" (deleted)"):
                target = target[: -len(" (deleted)")]
            if os.path.isabs(target):
                return Path(target)
        return None

    def _check_inbound_handle_fallback(
        self,
        path: Path,
        real_root: Path,
        opened: os.stat_result,
        slot: str,
    ) -> None:
        """Containment check for platforms without an fd real path (Windows).

        The handle is already pinned, so this only has to reject a path that no
        longer resolves inside the Host-owned root or that changed identity
        between the caller's path handling and ``open``.
        """
        try:
            resolved = path.resolve(strict=True)
            resolved.relative_to(real_root)
            linked = resolved.stat()
        except (OSError, ValueError):
            raise _IngressArtifactFailure(
                PluginArtifactCode.PATH_ESCAPE,
                f"artifact slot {slot!r} staging path escapes the inbound directory",
            ) from None
        if not stat.S_ISREG(linked.st_mode):
            raise _IngressArtifactFailure(
                PluginArtifactCode.PATH_ESCAPE,
                f"artifact slot {slot!r} staging path is not a regular file",
            )
        if (linked.st_dev, linked.st_ino) != (opened.st_dev, opened.st_ino):
            raise _IngressArtifactFailure(
                PluginArtifactCode.PATH_ESCAPE,
                f"artifact slot {slot!r} staging path changed during verification",
            )

    @staticmethod
    def _read_inbound_bytes(fd: int, byte_length: int, slot: str) -> bytes:
        """Read at most ``byte_length + 1`` bytes from the opened handle."""
        remaining = byte_length + 1
        chunks: list[bytes] = []
        while remaining > 0:
            try:
                chunk = os.read(fd, min(remaining, _READ_CHUNK_BYTES))
            except OSError:
                raise _IngressArtifactFailure(
                    PluginArtifactCode.FILE_MISSING,
                    f"artifact slot {slot!r} staged file is not readable",
                ) from None
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    @staticmethod
    def _resolve_inbound_path(real_root: Path, relative: str) -> Path:
        """Resolve a relative ``stagingPath`` inside the inbound real root.

        Absolute paths, drive/alternate-stream colons, NUL, traversal and any
        ``.``/``..`` component are rejected before touching the filesystem; the
        caller additionally verifies the resolved real path stays inside the
        (symlink-resolved) inbound root.
        """
        normalized = relative.replace("\\", "/")
        if (
            "\x00" in relative
            or ":" in normalized
            or normalized.startswith("/")
            or normalized.startswith("//")
        ):
            raise _IngressArtifactFailure(
                PluginArtifactCode.PATH_ESCAPE,
                "ingress artifact stagingPath is absolute or invalid",
            )
        parts = PurePosixPath(normalized).parts
        if not parts or any(part in ("..", ".") for part in parts):
            raise _IngressArtifactFailure(
                PluginArtifactCode.PATH_ESCAPE,
                "ingress artifact stagingPath escapes the inbound directory",
            )
        candidate = real_root.joinpath(*parts)
        try:
            candidate.relative_to(real_root)
        except ValueError:
            raise _IngressArtifactFailure(
                PluginArtifactCode.PATH_ESCAPE,
                "ingress artifact stagingPath escapes the inbound directory",
            ) from None
        return candidate

    def _try_send_ack(self, ack: Mapping[str, Any], event_message_id: str) -> None:
        try:
            self._send("ingress.ack", ack, correlation_id=event_message_id)
        except PluginError as exc:
            with self._lock:
                self._diagnostics.append(f"ACK_NOT_SENT {exc.code}")

    @staticmethod
    def _fingerprint(
        event: Event, descriptors: Sequence[Mapping[str, Any]] = ()
    ) -> str:
        try:
            return json.dumps(
                {
                    "eventType": event.event_type,
                    "externalRequestId": event.external_request_id,
                    "responseChannelId": event.response_channel_id,
                    "source": event.source,
                    "payload": event.payload,
                    # Full descriptor identity (slot/media/contentId/path/length/
                    # digest) is the cheap duplicate identity; the exact imported
                    # bytes are recorded separately and re-checked on a duplicate
                    # so a retry that re-stages different bytes is a conflict.
                    "artifacts": [dict(item) for item in descriptors],
                },
                sort_keys=True,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )
        except (TypeError, ValueError):  # pragma: no cover - 已由校验排除
            return repr(event)

    # -- Tools / Delivery / Cancel 回复 ------------------------------------

    def _on_tools_result(self, frame: Frame) -> None:
        correlation_id = frame.correlation_id
        if correlation_id is None:
            return
        pending = self._pending.get(correlation_id)
        if pending is None or pending.kind != "tools":
            with self._lock:
                self._unmatched_replies += 1
            return

        payload = frame.payload
        allowed = {"invocationId", "result", "error"}
        if _payload_keys(payload) - allowed:
            return
        invocation_id = payload.get("invocationId")
        if not isinstance(invocation_id, str) or invocation_id != pending.operation_id:
            with self._lock:
                self._unmatched_replies += 1
            return
        has_result = "result" in payload
        has_error = "error" in payload
        if has_result == has_error:
            return
        if has_result and not is_json_value(payload["result"]):
            return
        if has_error:
            error = payload["error"]
            if not isinstance(error, Mapping):
                return
            if not _non_blank_str(error.get("code")) or not _non_blank_str(
                error.get("message")
            ):
                return

        pending = self._pending.pop_matching(correlation_id, "tools")
        if pending is None:
            return
        callable_id = str(pending.context.get("callableId", ""))
        if has_result:
            outcome = ToolOutcome(
                invocation_id=invocation_id,
                callable_id=callable_id,
                status=ToolStatus.RESULT,
                result=dict(payload["result"]) if isinstance(payload["result"], Mapping) else payload["result"],
                message_id=frame.message_id,
            )
        else:
            outcome = ToolOutcome(
                invocation_id=invocation_id,
                callable_id=callable_id,
                status=ToolStatus.ERROR,
                error=dict(payload["error"]),
                message_id=frame.message_id,
            )
        self._record_tool_terminal(outcome)
        if not pending.future.done():
            pending.future.set_result(outcome)

    def _on_delivery_result(self, frame: Frame) -> None:
        correlation_id = frame.correlation_id
        if correlation_id is None:
            return
        pending = self._pending.get(correlation_id)
        if pending is None or pending.kind != "delivery":
            with self._lock:
                self._unmatched_replies += 1
            return

        payload = frame.payload
        allowed = {"deliveryId", "disposition", "statusCode", "error"}
        if _payload_keys(payload) - allowed:
            return
        delivery_id = payload.get("deliveryId")
        if not isinstance(delivery_id, str) or delivery_id != pending.operation_id:
            with self._lock:
                self._unmatched_replies += 1
            return
        disposition = payload.get("disposition")
        if disposition not in _DELIVERY_DISPOSITIONS:
            return
        status_code = payload.get("statusCode")
        if status_code is not None and (
            not isinstance(status_code, int) or isinstance(status_code, bool)
        ):
            return
        error = payload.get("error")
        if error is not None and not isinstance(error, Mapping):
            return

        pending = self._pending.pop_matching(correlation_id, "delivery")
        if pending is None:
            return
        obligation_id = str(pending.context.get("responseObligationId", ""))
        outcome = DeliveryOutcome(
            delivery_id=delivery_id,
            response_obligation_id=obligation_id,
            status=disposition,
            status_code=status_code,
            message_id=frame.message_id,
            error=None if error is None else dict(error),
        )
        with self._lock:
            self._delivery_terminals.setdefault(obligation_id, outcome)
            if len(self._delivery_terminals) > _MAX_TERMINAL_RECORDS:
                self._delivery_terminals.pop(next(iter(self._delivery_terminals)))
        if not pending.future.done():
            pending.future.set_result(outcome)

    def _on_cancelled(self, frame: Frame) -> None:
        correlation_id = frame.correlation_id
        if correlation_id is None:
            return
        pending = self._pending.get(correlation_id)
        if pending is None or pending.kind != "cancel":
            with self._lock:
                self._unmatched_replies += 1
            return

        payload = frame.payload
        allowed = {"targetOperationId", "disposition", "error"}
        if _payload_keys(payload) - allowed:
            return
        target = payload.get("targetOperationId")
        if not isinstance(target, str) or target != pending.operation_id:
            with self._lock:
                self._unmatched_replies += 1
            return
        disposition = payload.get("disposition")
        if disposition not in _CANCEL_DISPOSITIONS:
            return

        pending = self._pending.pop_matching(correlation_id, "cancel")
        if pending is None:
            return
        outcome = CancelledOutcome(
            target_operation_id=target,
            disposition=disposition,
            cancel_message_id=pending.message_id,
            correlation_id=correlation_id,
        )
        if not pending.future.done():
            pending.future.set_result(outcome)

        # 只有明确的 ``cancelled`` 才终结原 Tool 操作。``too_late`` 与
        # ``unsupported`` 只完成取消请求本身，原操作继续等待自身终态；随后到达
        # 的原始 tools.result 仍必须能完成原 Invocation。
        if disposition != "cancelled":
            return
        tool_pending = self._pending.pop_operation(target, "tools")
        if tool_pending is None:
            return
        cancelled = ToolOutcome(
            invocation_id=target,
            callable_id=str(tool_pending.context.get("callableId", "")),
            status=ToolStatus.CANCELLED,
            cancellation=outcome,
            message_id=frame.message_id,
        )
        self._record_tool_terminal(cancelled)
        if not tool_pending.future.done():
            tool_pending.future.set_result(cancelled)

    def _record_tool_terminal(self, outcome: ToolOutcome) -> None:
        with self._lock:
            self._tool_terminals.setdefault(outcome.invocation_id, outcome)
            if len(self._tool_terminals) > _MAX_TERMINAL_RECORDS:
                self._tool_terminals.pop(next(iter(self._tool_terminals)))

    # -- 出站请求 ----------------------------------------------------------

    def _next_message_id(self) -> str:
        with self._lock:
            self._seq += 1
            return f"h{self._seq}"

    def _send(
        self,
        message_type: str,
        payload: Mapping[str, Any],
        *,
        correlation_id: str | None = None,
    ) -> str:
        message_id = self._next_message_id()
        self._write_outbound(
            message_id, message_type, payload, correlation_id=correlation_id
        )
        return message_id

    def _write_outbound(
        self,
        message_id: str,
        message_type: str,
        payload: Mapping[str, Any],
        *,
        correlation_id: str | None = None,
        data: bytes | None = None,
    ) -> None:
        if data is None:
            data = encode_frame(
                message_id, message_type, payload, correlation_id=correlation_id
            )
        frame: dict[str, Any] = {
            "apiVersion": IPC_API_VERSION,
            "messageId": message_id,
        }
        if correlation_id is not None:
            frame["correlationId"] = correlation_id
        frame["type"] = message_type
        frame["payload"] = dict(payload)
        with self._write_lock:
            proc = self._proc
            if proc is None or proc.poll() is not None or self._write_closed:
                raise PluginError(
                    PluginErrorCode.PROCESS_EXITED,
                    "plugin process is not accepting frames",
                )
            try:
                assert proc.stdin is not None
                proc.stdin.write(data)
                proc.stdin.flush()
            except (BrokenPipeError, OSError, ValueError):
                self._write_closed = True
                raise PluginError(
                    PluginErrorCode.PROCESS_EXITED,
                    "plugin process is not accepting frames",
                ) from None
        self._record_frame("host->plugin", frame)
        return message_id

    def _record_frame(self, direction: str, frame: Mapping[str, Any]) -> None:
        with self._lock:
            self._frames.append(FrameRecord(direction=direction, frame=dict(frame)))

    def _begin_request(
        self,
        kind: str,
        operation_id: str,
        context: Mapping[str, Any] | None = None,
    ) -> PendingRequest:
        message_id = self._next_message_id()
        pending = PendingRequest(
            kind=kind,
            message_id=message_id,
            operation_id=operation_id,
            context=dict(context or {}),
        )
        self._pending.register(message_id, pending)
        return pending

    def _send_request(
        self,
        pending: PendingRequest,
        message_type: str,
        payload: Mapping[str, Any],
    ) -> None:
        data = encode_frame(pending.message_id, message_type, payload)
        with self._write_lock:
            proc = self._proc
            if proc is None or proc.poll() is not None or self._write_closed:
                self._pending.pop_matching(pending.message_id, pending.kind)
                raise PluginError(
                    PluginErrorCode.PROCESS_EXITED,
                    "plugin process is not accepting frames",
                )
            try:
                assert proc.stdin is not None
                proc.stdin.write(data)
                proc.stdin.flush()
            except (BrokenPipeError, OSError, ValueError):
                self._write_closed = True
                self._pending.pop_matching(pending.message_id, pending.kind)
                raise PluginError(
                    PluginErrorCode.PROCESS_EXITED,
                    "plugin process is not accepting frames",
                ) from None
        self._record_frame(
            "host->plugin",
            {
                "apiVersion": IPC_API_VERSION,
                "messageId": pending.message_id,
                "type": message_type,
                "payload": dict(payload),
            },
        )

    # -- 由 Manager 调用的分发操作 -----------------------------------------

    def begin_tool(
        self, callable_id: str, arguments: Mapping[str, Any], invocation_id: str, context: Mapping[str, Any] | None = None
    ) -> PendingRequest:
        pending = self._begin_request(
            "tools",
            invocation_id,
            {"callableId": callable_id, **(context or {})},
        )
        payload = {
            "invocationId": invocation_id,
            "callableId": callable_id,
            "arguments": dict(arguments),
            "invocationContext": {},
            "artifactRefs": [],
        }
        self._send_request(pending, "tools.invoke", payload)
        self._tool_dispatches += 1
        return pending

    def stage_outbound_artifacts(
        self,
        event_type: str,
        artifacts: Sequence[DeliveryArtifact],
    ) -> tuple[tuple[Mapping[str, Any], ...], tuple[Path, ...]]:
        """Write Host-produced response bytes into the outbound staging root.

        F05 §9: the Host verifies the current response obligation's declared
        output slots, writes the exact bytes under a Host-chosen unique name in
        the Host-owned ``outboundDirectory`` and sends only relative descriptors
        in ``delivery.dispatch``. The Plugin reads those files during the
        dispatch; the Host removes them after the terminal. No artifactRef,
        inbound path or raw bytes are exposed to the Delivery Plugin.
        """
        artifacts = tuple(artifacts or ())
        if not artifacts:
            return (), ()
        staging = self._artifact_staging
        if staging is None:
            raise PluginError(
                PluginArtifactCode.CHANNEL_NOT_CONFIGURED,
                "outbound artifact staging is not configured for this Plugin",
            )
        binding = self._manifest.response_bindings.get(event_type)
        if binding is None:
            raise PluginError(
                PluginArtifactCode.SLOT_UNDECLARED,
                "eventType is not declared by the event.delivery extension",
                details={"eventType": event_type},
            )
        declared = {slot.slot: slot for slot in binding.output_artifacts}
        limits = staging.limits
        if len(artifacts) > limits.max_attachments:
            raise PluginError(
                PluginArtifactCode.QUOTA_EXCEEDED,
                "delivery artifact count exceeds maxAttachments",
            )
        seen: set[str] = set()
        content_ids: set[str] = set()
        aggregate = 0
        for artifact in artifacts:
            if type(artifact) is not DeliveryArtifact:
                raise PluginError(
                    PluginErrorCode.INVALID_ARGUMENT,
                    "delivery artifacts must be DeliveryArtifact values",
                )
            slot = declared.get(artifact.slot)
            if slot is None:
                raise PluginError(
                    PluginArtifactCode.SLOT_UNDECLARED,
                    "delivery carries an undeclared output artifact slot",
                    details={"slot": artifact.slot},
                )
            if artifact.media_type != slot.media_type:
                raise PluginError(
                    PluginArtifactCode.MEDIA_TYPE_MISMATCH,
                    "delivery artifact media type disagrees with the manifest",
                    details={"slot": artifact.slot},
                )
            if type(artifact.data) is not bytes:
                raise PluginError(
                    PluginErrorCode.INVALID_ARGUMENT,
                    "delivery artifact data must be bytes",
                )
            content_id = artifact.content_id
            if content_id is not None:
                if (
                    type(content_id) is not str
                    or not content_id
                    or len(content_id) > _MAX_CONTENT_ID_LENGTH
                    or _CONTENT_ID_TOKEN_RE.match(content_id) is None
                ):
                    raise PluginError(
                        PluginArtifactCode.CONTENT_ID_INVALID,
                        "delivery artifact Content-ID is not an RFC 2045 token",
                        details={"slot": artifact.slot},
                    )
                if content_id in content_ids:
                    raise PluginError(
                        PluginArtifactCode.CONTENT_ID_DUPLICATE,
                        "two delivery artifacts carry the same Content-ID",
                        details={"contentId": content_id},
                    )
                content_ids.add(content_id)
            if not artifact.data:
                raise PluginError(
                    PluginArtifactCode.EMPTY_FILE,
                    "delivery artifact carries no bytes",
                    details={"slot": artifact.slot},
                )
            if artifact.slot in seen:
                raise PluginError(
                    PluginArtifactCode.DUPLICATE_SLOT,
                    "delivery carries a duplicate artifact slot",
                    details={"slot": artifact.slot},
                )
            if len(artifact.data) > limits.max_artifact_bytes:
                raise PluginError(
                    PluginArtifactCode.QUOTA_EXCEEDED,
                    "delivery artifact exceeds maxArtifactBytes",
                    details={"slot": artifact.slot},
                )
            aggregate += len(artifact.data)
            if aggregate > limits.max_aggregate_bytes:
                raise PluginError(
                    PluginArtifactCode.QUOTA_EXCEEDED,
                    "delivery artifacts exceed maxAggregateBytes",
                )
            seen.add(artifact.slot)
        missing = sorted(
            slot.slot
            for slot in binding.output_artifacts
            if slot.required and slot.slot not in seen
        )
        if missing:
            raise PluginError(
                PluginArtifactCode.REQUIRED_MISSING,
                "a required delivery artifact slot was not produced: "
                + ", ".join(missing),
            )

        outbound_root = Path(staging.outbound_directory)
        try:
            real_root = outbound_root.resolve(strict=True)
        except OSError:
            raise PluginError(
                PluginArtifactCode.CHANNEL_NOT_CONFIGURED,
                "outbound artifact staging directory is not readable",
            ) from None
        descriptors: list[Mapping[str, Any]] = []
        written: list[Path] = []
        try:
            for artifact in artifacts:
                name = uuid.uuid4().hex + ".bin"
                target = outbound_root / name
                try:
                    descriptor = os.open(
                        target,
                        os.O_WRONLY
                        | os.O_CREAT
                        | os.O_EXCL
                        | getattr(os, "O_BINARY", 0),
                        0o600,
                    )
                except OSError:
                    raise PluginError(
                        PluginArtifactCode.WRITE_FAILED,
                        "outbound artifact staging file could not be created",
                        details={"slot": artifact.slot},
                    ) from None
                written.append(target)
                try:
                    view = memoryview(artifact.data)
                    while view:
                        chunk = os.write(descriptor, view)
                        if chunk <= 0:  # pragma: no cover - defensive
                            raise OSError("short write")
                        view = view[chunk:]
                except OSError:
                    raise PluginError(
                        PluginArtifactCode.WRITE_FAILED,
                        "outbound artifact staging file could not be written",
                        details={"slot": artifact.slot},
                    ) from None
                finally:
                    try:
                        os.close(descriptor)
                    except OSError:  # pragma: no cover - defensive
                        pass
                try:
                    target.resolve(strict=True).relative_to(real_root)
                except (OSError, ValueError):
                    raise PluginError(
                        PluginArtifactCode.PATH_ESCAPE,
                        "outbound artifact staging file escaped the outbound directory",
                        details={"slot": artifact.slot},
                    ) from None
                descriptor: dict[str, object] = {
                    "slot": artifact.slot,
                    "mediaType": artifact.media_type,
                    "stagingPath": name,
                    "byteLength": len(artifact.data),
                }
                if artifact.content_id is not None:
                    descriptor["contentId"] = artifact.content_id
                if set(descriptor) - _OUTBOUND_DESCRIPTOR_KEYS:
                    raise PluginError(
                        PluginArtifactCode.DESCRIPTOR_INVALID,
                        "outbound descriptor carries a non-contract field",
                        details={"slot": artifact.slot},
                    )
                descriptors.append(descriptor)
        except BaseException:
            self._discard_outbound(written)
            raise
        return tuple(descriptors), tuple(written)

    @staticmethod
    def _discard_outbound(paths: Sequence[Path]) -> None:
        for path in paths:
            try:
                path.unlink()
            except OSError:
                pass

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
        artifacts: Sequence[DeliveryArtifact] = (),
    ) -> DeliveryOutcome:
        descriptors, staged_paths = self.stage_outbound_artifacts(
            event_type, artifacts
        )
        try:
            pending = self._begin_request(
                "delivery",
                delivery_id,
                {"responseObligationId": response_obligation_id},
            )
            payload = {
                "deliveryId": delivery_id,
                "responseObligationId": response_obligation_id,
                "responseChannelId": response_channel_id,
                "eventType": event_type,
                "statusCode": status_code,
                "headers": dict(headers),
                "body": body,
                "artifacts": [dict(descriptor) for descriptor in descriptors],
            }
            self._send_request(pending, "delivery.dispatch", payload)
            self._delivery_dispatches += 1
            outcome = self._await(pending, timeout)
            if outcome is None:
                popped = self._pending.pop_matching(pending.message_id, "delivery")
                if popped is None:
                    if pending.future.done():
                        return pending.future.result()
                    timeout_outcome = DeliveryOutcome(
                        delivery_id=delivery_id,
                        response_obligation_id=response_obligation_id,
                        status="unknown",
                    )
                else:
                    timeout_outcome = DeliveryOutcome(
                        delivery_id=delivery_id,
                        response_obligation_id=response_obligation_id,
                        status="unknown",
                    )
                    if not popped.future.done():
                        popped.future.set_result(timeout_outcome)
                with self._lock:
                    self._delivery_terminals.setdefault(
                        response_obligation_id, timeout_outcome
                    )
                    if len(self._delivery_terminals) > _MAX_TERMINAL_RECORDS:
                        self._delivery_terminals.pop(
                            next(iter(self._delivery_terminals))
                        )
                # 请求超时后进程不得继续 READY：终止进程、注销 Extension，并把
                # 其他 pending 收敛到明确终态；不重试已派发操作。
                self._timeout_process("delivery.dispatch")
                return timeout_outcome
            return outcome
        finally:
            # F05 §9.5: the outbound staging files live only for this dispatch.
            self._discard_outbound(staged_paths)

    def cancel_operation(
        self, invocation_id: str, *, reason: str, timeout: float
    ) -> CancelledOutcome:
        pending = self._begin_request("cancel", invocation_id)
        payload = {"targetOperationId": invocation_id, "reason": reason}
        self._send_request(pending, "host.cancel", payload)
        outcome = self._await(pending, timeout)
        if outcome is None:
            popped = self._pending.pop_matching(pending.message_id, "cancel")
            if popped is None and pending.future.done():
                return pending.future.result()
            self._timeout_process("host.cancel")
            raise PluginError(
                PluginErrorCode.IPC_TIMEOUT,
                "plugin did not answer host.cancel before the timeout",
                details={"pluginId": self.plugin_id},
            )
        return outcome

    def expire(self, pending: PendingRequest) -> Future[Any] | None:
        """移除并返回超时请求的 future（已由其他路径完成时返回 None）。"""
        popped = self._pending.pop_matching(pending.message_id, pending.kind)
        if popped is None:
            return None
        return popped.future

    def _timeout_process(self, request_kind: str) -> None:
        """按 IPC §5.1 处理请求超时：终止进程并清理全部关联状态。"""
        self._abort_process(f"request timeout ({request_kind})")

    @staticmethod
    def _await(pending: PendingRequest, timeout: float) -> Any | None:
        try:
            return pending.future.result(timeout)
        except FutureTimeoutError:
            return None

    # -- 进程终止清理 ------------------------------------------------------

    def _abort_process(self, reason: str) -> None:
        """强制进程离开 READY，终止子进程并收敛全部 pending。"""
        with self._lock:
            self._aborting = True
            self._write_closed = True
            if self._state is not PluginState.STOPPED:
                self._state = PluginState.NOT_READY
            self._extensions = frozenset()
            self._diagnostics.append(f"PROCESS_ABORTED {reason}")
        # 先收敛 pending（UNKNOWN），再终止进程；避免 Reader Thread 先看到 EOF
        # 而把在途操作记成普通 ABORTED。
        self._abort_pending(ToolStatus.UNKNOWN)
        self._terminate()
        self._abort_pending(ToolStatus.UNKNOWN)
        self._ready_event.set()
        self._stopped_event.set()
        self._exited_event.set()

    def _terminate(self) -> None:
        proc = self._proc
        if proc is None:
            return
        try:
            if proc.stdin is not None:
                proc.stdin.close()
        except (OSError, ValueError):
            pass
        try:
            proc.wait(timeout=self._timeouts.terminate)
        except subprocess.TimeoutExpired:
            proc.terminate()
            try:
                proc.wait(timeout=self._timeouts.terminate)
            except subprocess.TimeoutExpired:
                proc.kill()
                try:
                    proc.wait(timeout=self._timeouts.terminate)
                except subprocess.TimeoutExpired:  # pragma: no cover
                    pass
        for stream in (proc.stdout, proc.stderr):
            try:
                if stream is not None:
                    stream.close()
            except (OSError, ValueError):
                pass

    def _finalize_exit(self) -> None:
        with self._lock:
            if self._eof:
                return
            self._eof = True
            # 优雅关闭尚未完成就退出时，仍待决的操作无法被证实，必须保持
            # UNKNOWN；只有非关闭路径（崩溃/中断）才用 ABORTED 表示“确定未完成”。
            shutting_down = self._state is PluginState.STOPPING
            if self._state is PluginState.STOPPING:
                self._state = PluginState.STOPPED
            elif self._state is not PluginState.STOPPED:
                self._state = PluginState.NOT_READY
            self._extensions = frozenset()
            aborting = self._aborting
        self._abort_pending(
            ToolStatus.UNKNOWN if (aborting or shutting_down) else ToolStatus.ABORTED
        )
        self._ready_event.set()
        self._stopped_event.set()
        self._exited_event.set()

    def _abort_pending(
        self, tool_status: ToolStatus = ToolStatus.ABORTED
    ) -> None:
        for pending in self._pending.pop_all():
            if pending.future.done():
                continue
            if pending.kind == "tools":
                outcome = ToolOutcome(
                    invocation_id=pending.operation_id,
                    callable_id=str(pending.context.get("callableId", "")),
                    status=tool_status,
                )
                self._record_tool_terminal(outcome)
                pending.future.set_result(outcome)
            elif pending.kind == "delivery":
                outcome = DeliveryOutcome(
                    delivery_id=pending.operation_id,
                    response_obligation_id=str(
                        pending.context.get("responseObligationId", "")
                    ),
                    status="unknown",
                )
                with self._lock:
                    self._delivery_terminals.setdefault(
                        outcome.response_obligation_id, outcome
                    )
                    if len(self._delivery_terminals) > _MAX_TERMINAL_RECORDS:
                        self._delivery_terminals.pop(
                            next(iter(self._delivery_terminals))
                        )
                pending.future.set_result(outcome)
            else:
                pending.future.set_exception(
                    PluginError(
                        PluginErrorCode.PROCESS_EXITED,
                        "plugin process exited while the request was pending",
                    )
                )


class ToolInvocation:
    """一次 ``tools.invoke`` 的待决句柄。"""

    def __init__(
        self,
        process: PluginProcess,
        invocation_id: str,
        callable_id: str,
        pending: PendingRequest,
    ) -> None:
        self._process = process
        self.invocation_id = invocation_id
        self.callable_id = callable_id
        self._pending = pending

    @property
    def message_id(self) -> str:
        return self._pending.message_id

    def done(self) -> bool:
        return self._pending.future.done()

    def wait(self, timeout: float | None = None) -> ToolOutcome:
        effective = (
            self._process.timeouts.request if timeout is None else timeout
        )
        future = self._pending.future
        try:
            return future.result(effective)
        except FutureTimeoutError:
            pass
        if future.done():
            return future.result()
        expired = self._process.expire(self._pending)
        if expired is not None:
            outcome = ToolOutcome(
                invocation_id=self.invocation_id,
                callable_id=self.callable_id,
                status=ToolStatus.TIMEOUT,
            )
            self._process._record_tool_terminal(outcome)
            if not expired.done():
                expired.set_result(outcome)
            # Tool 请求超时同样必须终止进程并注销 Extension；已派发操作不重试。
            self._process._timeout_process("tools.invoke")
            return outcome
        return future.result()


class PluginManager:
    """唯一 Plugin Manager 门面。"""

    def __init__(
        self,
        host: Any,
        *,
        timeouts: PluginTimeouts | None = None,
        config: Mapping[str, Any] | None = None,
        artifact_staging: PluginArtifactStaging | None = None,
        artifact_store: ArtifactStore | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._host = host
        self._timeouts = timeouts or PluginTimeouts()
        self._config = dict(config or {})
        if (
            artifact_staging is not None
            and type(artifact_staging) is not PluginArtifactStaging
        ):
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "artifact staging must be a PluginArtifactStaging",
            )
        if artifact_store is not None and type(artifact_store) is not ArtifactStore:
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "artifact store must be the one Host ArtifactStore",
            )
        self._artifact_staging = artifact_staging
        self._artifact_store = artifact_store
        self._logger = logger or _LOG
        self._processes: dict[str, PluginProcess] = {}
        self._drivers: dict[str, ToolsExtensionDriver] = {}
        self._lock = threading.RLock()

    @property
    def timeouts(self) -> PluginTimeouts:
        return self._timeouts

    @property
    def artifact_staging(self) -> PluginArtifactStaging | None:
        return self._artifact_staging

    @property
    def artifact_store(self) -> ArtifactStore | None:
        return self._artifact_store

    @property
    def supports_outbound_artifact_staging(self) -> bool:
        """True when this Manager can stage Host bytes for ``delivery.dispatch``."""
        return self._artifact_staging is not None

    def start(
        self,
        manifest_path: str | os.PathLike[str],
        *,
        config: Mapping[str, Any] | None = None,
    ) -> PluginProcess:
        """校验整个 Manifest 后启动 Plugin 进程并完成握手。"""
        manifest = load_manifest(manifest_path)
        config_value = self._config if config is None else config
        if not isinstance(config_value, Mapping):
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "plugin config must be a JSON object",
                details={"pluginId": manifest.plugin_id},
            )
        try:
            normalized_config = dict(config_value)
            json.dumps(normalized_config, allow_nan=False)
        except (TypeError, ValueError):
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "plugin config must be JSON-serializable",
                details={"pluginId": manifest.plugin_id},
            ) from None
        with self._lock:
            existing = self._processes.get(manifest.plugin_id)
            if existing is not None or manifest.plugin_id in self._drivers:
                raise PluginError(
                    PluginErrorCode.INVALID_ARGUMENT,
                    "plugin is already managed by this manager",
                    details={"pluginId": manifest.plugin_id},
                )
            process = PluginProcess(
                manifest,
                self._host,
                self._timeouts,
                config=normalized_config,
                artifact_staging=self._artifact_staging,
                artifact_store=self._artifact_store,
            )
            # 先占位再启动：启动期间并发的第二次 start 必须被拒绝，不能出现
            # 两个进程争用同一 pluginId。
            self._processes[manifest.plugin_id] = process
        try:
            process.start()
        except BaseException:
            # 启动失败不构成有效的 Manager-owned Process。仅当占位仍属于本次
            # process 时回滚，避免误删并发启动成功后替换的注册。
            with self._lock:
                if self._processes.get(manifest.plugin_id) is process:
                    del self._processes[manifest.plugin_id]
            raise
        return process

    def process(self, plugin_id: str) -> PluginProcess | None:
        with self._lock:
            return self._processes.get(plugin_id)

    def plugin_ids(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(self._processes) + tuple(
                key for key in self._drivers if key not in self._processes
            )

    def register_driver(self, driver: ToolsExtensionDriver) -> None:
        """把 Tools Extension Driver 纳入唯一 Manager 的生命周期。

        Driver 不建立第二个 Manager 或 Callable Registry；Manager 只保存
        ``pluginId -> driver`` 的进程内派发映射。重复 ``pluginId`` 明确拒绝。
        """
        plugin_id = getattr(driver, "plugin_id", None)
        protocol = getattr(driver, "protocol", None)
        if not _non_blank_str(plugin_id) or not _non_blank_str(protocol):
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "driver must expose a non-empty pluginId and protocol",
            )
        with self._lock:
            if plugin_id in self._processes or plugin_id in self._drivers:
                raise PluginError(
                    PluginErrorCode.INVALID_ARGUMENT,
                    "plugin is already managed by this manager",
                    details={"pluginId": plugin_id},
                )
            self._drivers[plugin_id] = driver
        try:
            driver.start()
        except Exception:
            with self._lock:
                self._drivers.pop(plugin_id, None)
            try:
                driver.close()
            except Exception:  # pragma: no cover - 清理尽力而为
                pass
            raise

    def driver(self, plugin_id: str) -> ToolsExtensionDriver | None:
        with self._lock:
            return self._drivers.get(plugin_id)

    def extensions(self, plugin_id: str) -> frozenset[str]:
        process = self.process(plugin_id)
        if process is not None:
            return process.extensions
        driver = self.driver(plugin_id)
        return frozenset() if driver is None else driver.extensions

    def pending_count(self, plugin_id: str) -> int:
        process = self.process(plugin_id)
        if process is not None:
            return process.pending_count
        driver = self.driver(plugin_id)
        return 0 if driver is None else driver.pending_count

    @property
    def total_tool_dispatches(self) -> int:
        with self._lock:
            return sum(item.tool_dispatches for item in self._processes.values())

    @property
    def total_delivery_dispatches(self) -> int:
        with self._lock:
            return sum(item.delivery_dispatches for item in self._processes.values())

    def _require_ready(self, plugin_id: str) -> PluginProcess:
        process = self.process(plugin_id)
        if process is None:
            raise PluginError(
                PluginErrorCode.PLUGIN_NOT_READY,
                "plugin is not managed by this manager",
                details={"pluginId": plugin_id},
            )
        if process.state is not PluginState.READY:
            raise PluginError(
                PluginErrorCode.PLUGIN_NOT_READY,
                "plugin is not READY",
                details={"pluginId": plugin_id, "state": process.state.value},
            )
        return process

    def invoke_tool_async(
        self,
        plugin_id: str,
        callable_id: str,
        arguments: Mapping[str, Any],
        *,
        invocation_id: str | None = None,
        timeout: float | None = None,
        host_invocation: Mapping[str, Any] | None = None,
        artifact_inputs: tuple[ArtifactInput, ...] | None = None,
    ) -> ToolInvocation | ToolInvocationHandle:
        process = self.process(plugin_id)
        driver = None if process is not None else self.driver(plugin_id)
        if process is None and driver is None:
            raise PluginError(
                PluginErrorCode.PLUGIN_NOT_READY,
                "plugin is not managed by this manager",
                details={"pluginId": plugin_id},
            )
        if not _non_blank_str(callable_id):
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "callableId must be a non-empty string",
            )
        if not isinstance(arguments, Mapping) or not is_json_value(arguments):
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "tool arguments must be a JSON object",
            )
        if host_invocation is not None:
            if not isinstance(host_invocation, Mapping) or not is_json_value(
                host_invocation
            ):
                raise PluginError(
                    PluginErrorCode.INVALID_ARGUMENT,
                    "hostInvocation must be a JSON object",
                )
        materials = self._validate_artifact_inputs(artifact_inputs)
        if materials and host_invocation is not None:
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "Host observation material is only valid for a READ dispatch",
            )
        if invocation_id is None:
            invocation_id = uuid.uuid4().hex
        elif not _non_blank_str(invocation_id):
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "invocationId must be a non-empty string",
            )
        if driver is not None:
            if driver.state != PluginState.READY.value:
                raise PluginError(
                    PluginErrorCode.PLUGIN_NOT_READY,
                    "driver is not READY",
                    details={"pluginId": plugin_id, "state": driver.state},
                )
            if "tools" not in driver.extensions:
                raise PluginError(
                    PluginErrorCode.PLUGIN_NOT_READY,
                    "driver does not export the tools extension",
                    details={"pluginId": plugin_id},
                )
            supports_typed = getattr(
                driver, "supports_typed_host_invocation", False
            )
            if host_invocation is not None and not supports_typed:
                raise PluginError(
                    PluginErrorCode.INVALID_ARGUMENT,
                    "this driver does not support the typed hostInvocation",
                    details={"pluginId": plugin_id},
                )
            supports_materials = getattr(
                driver, "supports_artifact_inputs", False
            )
            if materials and not supports_materials:
                # A READ privately needs Host material the deployed driver cannot
                # receive. Refuse here, before any invoke frame is emitted.
                raise PluginError(
                    PluginErrorCode.BACKEND_OPERATION_UNSUPPORTED,
                    "this driver does not support Host observation material",
                    details={"pluginId": plugin_id},
                )
            if host_invocation is None:
                if materials:
                    return driver.invoke_tool_async(
                        callable_id,
                        arguments,
                        invocation_id=invocation_id,
                        timeout=(
                            self._timeouts.request if timeout is None else timeout
                        ),
                        artifact_inputs=materials,
                    )
                return driver.invoke_tool_async(
                    callable_id,
                    arguments,
                    invocation_id=invocation_id,
                    timeout=self._timeouts.request if timeout is None else timeout,
                )
            return driver.invoke_tool_async(
                callable_id,
                arguments,
                invocation_id=invocation_id,
                timeout=self._timeouts.request if timeout is None else timeout,
                host_invocation=host_invocation,
            )
        assert process is not None
        if materials:
            # A native Plugin process has no private Provider artifact channel: it
            # must never receive Host private READ material.
            raise PluginError(
                PluginErrorCode.BACKEND_OPERATION_UNSUPPORTED,
                "native plugins cannot receive Host observation material",
                details={"pluginId": plugin_id},
            )
        if host_invocation is not None:
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "native plugins do not support the typed hostInvocation",
                details={"pluginId": plugin_id},
            )
        if "tools" not in process.extensions:
            raise PluginError(
                PluginErrorCode.PLUGIN_NOT_READY,
                "plugin does not export the tools extension",
                details={"pluginId": plugin_id},
            )
        pending = process.begin_tool(callable_id, arguments, invocation_id)
        return ToolInvocation(process, invocation_id, callable_id, pending)

    def invoke_tool(
        self,
        plugin_id: str,
        callable_id: str,
        arguments: Mapping[str, Any],
        *,
        invocation_id: str | None = None,
        timeout: float | None = None,
        host_invocation: Mapping[str, Any] | None = None,
        artifact_inputs: tuple[ArtifactInput, ...] | None = None,
    ) -> ToolOutcome:
        handle = self.invoke_tool_async(
            plugin_id,
            callable_id,
            arguments,
            invocation_id=invocation_id,
            timeout=timeout,
            host_invocation=host_invocation,
            artifact_inputs=artifact_inputs,
        )
        return handle.wait(timeout)

    @staticmethod
    def _validate_artifact_inputs(
        artifact_inputs: tuple[ArtifactInput, ...] | None,
    ) -> tuple[ArtifactInput, ...]:
        """Validate the Host-owned READ material a dispatch is carrying.

        The Manager forwards the bytes to the Provider driver untouched; it only
        proves the call site supplied a well-formed, non-empty, duplicate-free set
        of Host :class:`ArtifactInput` values.
        """
        if artifact_inputs is None:
            return ()
        if not isinstance(artifact_inputs, tuple) or not artifact_inputs:
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "artifact_inputs must be a non-empty tuple",
            )
        seen: set[str] = set()
        for material in artifact_inputs:
            if type(material) is not ArtifactInput:
                raise PluginError(
                    PluginErrorCode.INVALID_ARGUMENT,
                    "artifact_inputs entries must be ArtifactInput values",
                )
            if (
                not _non_blank_str(material.slot)
                or not _non_blank_str(material.media_type)
                or not isinstance(material.data, (bytes, bytearray, memoryview))
            ):
                raise PluginError(
                    PluginErrorCode.INVALID_ARGUMENT,
                    "an artifact input requires a slot, media type and bytes",
                )
            if material.slot in seen:
                raise PluginError(
                    PluginErrorCode.INVALID_ARGUMENT,
                    "artifact input slots must be unique per dispatch",
                    details={"slot": material.slot},
                )
            seen.add(material.slot)
        return artifact_inputs

    def dispatch_delivery(
        self,
        plugin_id: str,
        *,
        response_obligation_id: str,
        response_channel_id: str,
        event_type: str,
        body: Any,
        status_code: int = 200,
        headers: Mapping[str, str] | None = None,
        delivery_id: str | None = None,
        timeout: float | None = None,
        artifacts: Sequence[DeliveryArtifact] | None = None,
    ) -> DeliveryOutcome:
        artifacts_value = tuple(artifacts or ())
        if artifacts_value and any(
            type(artifact) is not DeliveryArtifact for artifact in artifacts_value
        ):
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "delivery artifacts must be DeliveryArtifact values",
            )
        driver = self.driver(plugin_id)
        if driver is not None:
            if artifacts_value:
                raise PluginError(
                    PluginArtifactCode.CHANNEL_NOT_CONFIGURED,
                    "outbound artifact staging requires a native Event Plugin process",
                    details={"pluginId": plugin_id},
                )
            if driver.state != PluginState.READY.value:
                raise PluginError(
                    PluginErrorCode.PLUGIN_NOT_READY,
                    "driver is not READY",
                    details={"pluginId": plugin_id, "state": driver.state},
                )
            if "event.delivery" not in driver.extensions:
                raise PluginError(
                    PluginErrorCode.PLUGIN_NOT_READY,
                    "driver does not export the event.delivery extension",
                    details={"pluginId": plugin_id},
                )
            effective_timeout = (
                self._timeouts.request if timeout is None else timeout
            )
            return driver.dispatch_delivery(
                delivery_id=delivery_id or uuid.uuid4().hex,
                response_obligation_id=response_obligation_id,
                response_channel_id=response_channel_id,
                event_type=event_type,
                body=body,
                status_code=status_code,
                headers=dict(headers or {}),
                timeout=effective_timeout,
            )
        process = self._require_ready(plugin_id)
        if "event.delivery" not in process.extensions:
            raise PluginError(
                PluginErrorCode.PLUGIN_NOT_READY,
                "plugin does not export the event.delivery extension",
                details={"pluginId": plugin_id},
            )
        for name, value in (
            ("responseObligationId", response_obligation_id),
            ("responseChannelId", response_channel_id),
            ("eventType", event_type),
        ):
            if not _non_blank_str(value):
                raise PluginError(
                    PluginErrorCode.INVALID_ARGUMENT,
                    f"{name} must be a non-empty string",
                )
        binding = process.manifest.response_bindings.get(event_type)
        if binding is None:
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "eventType is not declared by the event.delivery extension",
                details={"eventType": event_type},
            )
        if not is_json_value(body):
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "delivery body must be a JSON value",
            )
        schema_errors = validate_instance(binding.response_schema, body)
        if schema_errors:
            raise PluginError(
                PluginErrorCode.DELIVERY_SCHEMA_INVALID,
                "delivery body does not match responseSchema",
                details={"eventType": event_type},
            )
        if not isinstance(status_code, int) or isinstance(status_code, bool):
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT, "statusCode must be an integer"
            )
        if status_code < 100 or status_code > 599:
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "statusCode must be an HTTP status code",
            )
        headers_value: Mapping[str, str] = {}
        if headers is not None:
            if not isinstance(headers, Mapping):
                raise PluginError(
                    PluginErrorCode.INVALID_ARGUMENT, "headers must be an object"
                )
            for key, value in headers.items():
                if not isinstance(key, str) or not isinstance(value, str):
                    raise PluginError(
                        PluginErrorCode.INVALID_ARGUMENT,
                        "headers must map strings to strings",
                    )
            headers_value = dict(headers)
        if delivery_id is None:
            delivery_id = uuid.uuid4().hex
        elif not _non_blank_str(delivery_id):
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "deliveryId must be a non-empty string",
            )
        effective_timeout = (
            self._timeouts.request if timeout is None else timeout
        )
        return process.dispatch_delivery(
            delivery_id=delivery_id,
            response_obligation_id=response_obligation_id,
            response_channel_id=response_channel_id,
            event_type=event_type,
            body=body,
            status_code=status_code,
            headers=headers_value,
            timeout=effective_timeout,
            artifacts=artifacts_value,
        )

    def cancel_operation(
        self,
        plugin_id: str,
        invocation_id: str,
        *,
        reason: str = "caller_cancelled",
        timeout: float | None = None,
    ) -> CancelledOutcome:
        driver = self.driver(plugin_id)
        if driver is not None:
            if driver.state != PluginState.READY.value:
                raise PluginError(
                    PluginErrorCode.PLUGIN_NOT_READY,
                    "driver is not READY",
                    details={"pluginId": plugin_id, "state": driver.state},
                )
            if "tools" not in driver.extensions:
                raise PluginError(
                    PluginErrorCode.PLUGIN_NOT_READY,
                    "driver does not export the tools extension",
                    details={"pluginId": plugin_id},
                )
            effective_timeout = (
                self._timeouts.cancel if timeout is None else timeout
            )
            return driver.cancel_operation(
                invocation_id, reason=reason, timeout=effective_timeout
            )
        process = self._require_ready(plugin_id)
        if "tools" not in process.extensions:
            raise PluginError(
                PluginErrorCode.PLUGIN_NOT_READY,
                "plugin does not export the tools extension",
                details={"pluginId": plugin_id},
            )
        if not _non_blank_str(invocation_id):
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT,
                "invocationId must be a non-empty string",
            )
        if not _non_blank_str(reason):
            raise PluginError(
                PluginErrorCode.INVALID_ARGUMENT, "reason must be a non-empty string"
            )
        effective_timeout = self._timeouts.cancel if timeout is None else timeout
        return process.cancel_operation(
            invocation_id, reason=reason, timeout=effective_timeout
        )

    def stop(self, plugin_id: str) -> None:
        process = self.process(plugin_id)
        if process is not None:
            process.stop()
            return
        with self._lock:
            driver = self._drivers.pop(plugin_id, None)
        if driver is not None:
            driver.close()

    def shutdown_all(self) -> None:
        with self._lock:
            processes = list(self._processes.values())
            drivers = list(self._drivers.values())
            self._drivers.clear()
        for driver in reversed(drivers):
            driver.close()
        for process in reversed(processes):
            process.stop()
