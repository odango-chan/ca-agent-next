"""SR-010 模块验收：AC-010-01～AC-010-05。

覆盖 Host-owned ArtifactStore、``ca-host.artifact-store/v2`` no-hash channel、
唯一 Plugin Manager 内的 Provider v2 Driver、取消/超时/退出清理，以及
no-decode / 缺 Codec 的 fail-closed 路径。

测试 Provider 是 ``tests/fixtures/provider_v2_fake.py`` 计数型进程；它不是
正式 Provider，也不构成 AC-010-09 互操作证据。运行方式：

    uv run --no-sync --locked --group dev --extra plugins python -m unittest discover -s tests -p test_artifact_channel.py -v
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ca_agent_next import artifacts as artifacts_module
from ca_agent_next.artifacts import (
    ARTIFACT_CHANNEL_API_VERSION,
    ArtifactChannelServer,
    ArtifactDirection,
    ArtifactError,
    ArtifactErrorCode,
    ArtifactLimits,
    ArtifactStore,
)
from ca_agent_next.plugins import (
    ArtifactSlotSpec,
    PluginError,
    PluginErrorCode,
    PluginManager,
    ProviderBindingSpec,
    ProviderLimits,
    ProviderV2Config,
    StdioProviderV2Driver,
    ToolStatus,
)
from ca_agent_next.plugins.provider_v2 import PrivateArgumentSpec

REPO_ROOT = Path(__file__).resolve().parent.parent
FAKE_PROVIDER = Path(__file__).resolve().parent / "fixtures" / "provider_v2_fake.py"
NAS_MEDIA = "application/vnd.3gpp.5gnas"
NGAP_MEDIA = "application/vnd.3gpp.ngap"
JSON_MEDIA = "application/json"
PROVIDER_ID = "ca-test.provider"
PROVIDER_VERSION = "2.0.0"
CATALOG_VERSION = "cat-1"
N2_ROOT_VALUES = (
    "PDUSessionResourceSetupRequestTransfer",
    "PDUSessionResourceSetupResponseTransfer",
    "PDUSessionResourceModifyRequestTransfer",
    "PDUSessionResourceModifyResponseTransfer",
    "PDUSessionResourceReleaseCommandTransfer",
    "PDUSessionResourceReleaseResponseTransfer",
)


def _new_ref_pattern() -> str:
    return r"^art_[A-Za-z0-9_-]{43}$"


def _http(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
) -> tuple[int, dict[str, str], bytes]:
    request = Request(url, method=method, headers=dict(headers or {}), data=body)
    try:
        with urlopen(request, timeout=10) as response:
            return (
                response.status,
                {key.lower(): value for key, value in response.headers.items()},
                response.read(),
            )
    except HTTPError as error:
        try:
            return (
                error.code,
                {key.lower(): value for key, value in error.headers.items()},
                error.read(),
            )
        finally:
            error.close()


def _raw_partial_post(
    host: str,
    port: int,
    *,
    headers: dict[str, str],
    body: bytes,
    declared_length: int,
) -> int:
    """发送短于 Content-Length 的 POST，返回 Host 状态码。"""
    lines = [
        "POST /v2/artifacts HTTP/1.1",
        f"Host: {host}:{port}",
        "Connection: close",
    ]
    lines.extend(f"{key}: {value}" for key, value in headers.items())
    lines.append(f"Content-Length: {declared_length}")
    payload = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body
    with socket.create_connection((host, port), timeout=10) as connection:
        connection.sendall(payload)
        connection.shutdown(socket.SHUT_WR)
        chunks: list[bytes] = []
        while True:
            chunk = connection.recv(4096)
            if not chunk:
                break
            chunks.append(chunk)
    response = b"".join(chunks)
    first_line = response.split(b"\r\n", 1)[0].decode("latin-1")
    return int(first_line.split(" ")[1])


def _read_http_response(
    connection: socket.socket, *, timeout: float = 2.0
) -> bytes:
    """读到 header 完整且 content-length body 收满，或 EOF/整体超时。"""
    deadline = time.monotonic() + timeout
    data = b""
    while time.monotonic() < deadline:
        connection.settimeout(max(0.001, deadline - time.monotonic()))
        try:
            chunk = connection.recv(4096)
        except (ConnectionResetError, TimeoutError):
            break
        if not chunk:
            break
        data += chunk
        head, separator, body = data.partition(b"\r\n\r\n")
        if not separator:
            continue
        length: int | None = None
        for line in head.split(b"\r\n")[1:]:
            name, _, value = line.partition(b":")
            if name.strip().lower() == b"content-length":
                try:
                    length = int(value.strip())
                except ValueError:
                    length = None
        if length is not None and len(body) >= length:
            break
    return data


def _assert_no_digest(headers: dict[str, str]) -> None:
    for key in headers:
        lowered = key.lower()
        if "sha256" in lowered or "digest" in lowered or "checksum" in lowered:
            raise AssertionError(f"unexpected digest header: {key}")


class _StoreTestCase(unittest.TestCase):
    def _store(self, **limit_overrides: object) -> ArtifactStore:
        values = {
            "max_artifact_bytes": 16,
            "max_aggregate_bytes": 32,
            "max_attachments": 4,
            "ttl_seconds": 60.0,
        }
        values.update(limit_overrides)
        limits = ArtifactLimits(**values)  # type: ignore[arg-type]
        store = ArtifactStore(self._tmp, limits=limits)
        self.addCleanup(store.close)
        return store

    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="ca-artifact-test-")
        self.addCleanup(shutil.rmtree, self._tmp, True)


class ArtifactStoreTests(_StoreTestCase):
    def test_reference_is_opaque_and_does_not_encode_identity(self) -> None:
        store = self._store()
        store.create_invocation("inv-secret")
        binding = store.publish_input(
            "inv-secret", "n1Message", NAS_MEDIA, b"\x2e\x05\x01\xd1"
        )

        self.assertRegex(binding.artifact_ref, _new_ref_pattern())
        self.assertNotIn("inv-secret", binding.artifact_ref)
        self.assertNotIn("n1Message", binding.artifact_ref)
        self.assertNotIn("/", binding.artifact_ref)
        self.assertNotIn(".", binding.artifact_ref)
        self.assertEqual(binding.byte_length, 4)
        self.assertEqual(binding.media_type, NAS_MEDIA)
        self.assertEqual(binding.direction, ArtifactDirection.INPUT)
        public = binding.public_view()
        self.assertNotIn("path", public)
        self.assertNotIn("url", public)
        self.assertNotIn("digest", public)

    def test_input_round_trip(self) -> None:
        store = self._store()
        store.create_invocation("inv-1")
        binding = store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"abc")
        self.assertEqual(
            store.read_input(
                binding.artifact_ref, invocation_id="inv-1", slot="n1Message"
            ),
            b"abc",
        )

    def test_cross_invocation_reference_is_rejected(self) -> None:
        store = self._store()
        store.create_invocation("inv-1")
        binding = store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"abc")
        with self.assertRaises(ArtifactError) as context:
            store.read_input(
                binding.artifact_ref, invocation_id="inv-2", slot="n1Message"
            )
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_REFERENCE_INVALID
        )

    def test_direction_and_slot_mismatch_are_rejected(self) -> None:
        store = self._store()
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        source = store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"abc")
        with self.assertRaises(ArtifactError) as wrong_direction:
            store.authorize(
                source.artifact_ref,
                invocation_id="inv-1",
                slot="n1Message",
                direction=ArtifactDirection.OUTPUT,
            )
        self.assertEqual(
            wrong_direction.exception.code,
            ArtifactErrorCode.ARTIFACT_DIRECTION_MISMATCH,
        )
        with self.assertRaises(ArtifactError) as wrong_slot:
            store.read_input(
                source.artifact_ref, invocation_id="inv-1", slot="decoded"
            )
        self.assertEqual(
            wrong_slot.exception.code, ArtifactErrorCode.ARTIFACT_SLOT_MISMATCH
        )
        output = store.publish_output("inv-1", "decoded", JSON_MEDIA, b"{}")
        with self.assertRaises(ArtifactError) as output_as_input:
            store.read_input(
                output.artifact_ref, invocation_id="inv-1", slot="decoded"
            )
        self.assertEqual(
            output_as_input.exception.code,
            ArtifactErrorCode.ARTIFACT_DIRECTION_MISMATCH,
        )
        self.assertEqual(
            store.read_output(
                output.artifact_ref, invocation_id="inv-1", slot="decoded"
            ),
            b"{}",
        )

    def test_expired_reference_is_rejected_and_removed(self) -> None:
        clock = [1000.0]
        store = ArtifactStore(
            self._tmp,
            limits=ArtifactLimits(ttl_seconds=10),
            clock=lambda: clock[0],
        )
        self.addCleanup(store.close)
        store.create_invocation("inv-1")
        binding = store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"abc")
        clock[0] += 11
        with self.assertRaises(ArtifactError) as context:
            store.read_input(
                binding.artifact_ref, invocation_id="inv-1", slot="n1Message"
            )
        self.assertEqual(context.exception.code, ArtifactErrorCode.ARTIFACT_EXPIRED)
        self.assertIsNone(store.binding(binding.artifact_ref))
        self.assertEqual(store.stats()["artifacts"], 0)

    def test_per_artifact_quota(self) -> None:
        store = self._store(max_artifact_bytes=4, max_aggregate_bytes=64)
        store.create_invocation("inv-1")
        with self.assertRaises(ArtifactError) as context:
            store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"12345")
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_QUOTA_EXCEEDED
        )

    def test_aggregate_quota(self) -> None:
        store = self._store(max_artifact_bytes=8, max_aggregate_bytes=10)
        store.create_invocation("inv-1")
        store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"12345678")
        with self.assertRaises(ArtifactError) as context:
            store.publish_input("inv-1", "n2Message", NAS_MEDIA, b"abcd")
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_QUOTA_EXCEEDED
        )
        self.assertEqual(store.stats()["artifacts"], 1)

    def test_begin_output_reserves_declared_bytes_atomically(self) -> None:
        store = self._store(max_artifact_bytes=8, max_aggregate_bytes=10)
        store.create_invocation(
            "inv-1", output_slots={"a": JSON_MEDIA, "b": JSON_MEDIA}
        )
        first = store.begin_output("inv-1", "a", JSON_MEDIA, declared_bytes=8)
        with self.assertRaises(ArtifactError) as context:
            store.begin_output("inv-1", "b", JSON_MEDIA, declared_bytes=4)
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_QUOTA_EXCEEDED
        )
        # 声明长度的预留不依赖已写入字节；abort 后必须精确释放。
        first.abort()
        second = store.begin_output("inv-1", "b", JSON_MEDIA, declared_bytes=4)
        second.write(b"1234")
        second.finish()
        self.assertEqual(len(store.commit_outputs("inv-1")), 1)

    def test_finish_releases_unwritten_declared_reservation(self) -> None:
        store = self._store(max_artifact_bytes=8, max_aggregate_bytes=10)
        store.create_invocation(
            "inv-1", output_slots={"a": JSON_MEDIA, "b": JSON_MEDIA}
        )
        first = store.begin_output("inv-1", "a", JSON_MEDIA, declared_bytes=8)
        first.write(b"ab")
        first.finish()
        # 声明 8 但只写了 2：finish 后应按实际 2 字节计数，
        # 因而只剩 8 字节配额，仍可接受另一条声明 8 的输出。
        second = store.begin_output("inv-1", "b", JSON_MEDIA, declared_bytes=8)
        second.write(b"12345678")
        second.finish()
        bindings = store.commit_outputs("inv-1")
        self.assertEqual(
            sorted(item.byte_length for item in bindings), [2, 8]
        )

    def test_attachment_quota(self) -> None:
        store = self._store(
            max_artifact_bytes=4, max_aggregate_bytes=64, max_attachments=2
        )
        store.create_invocation("inv-1")
        store.publish_input("inv-1", "slot-a", NAS_MEDIA, b"a")
        store.publish_input("inv-1", "slot-b", NAS_MEDIA, b"b")
        with self.assertRaises(ArtifactError) as context:
            store.publish_input("inv-1", "slot-c", NAS_MEDIA, b"c")
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_QUOTA_EXCEEDED
        )

    def test_release_clears_all_invocation_material(self) -> None:
        store = self._store()
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        source = store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"abc")
        output = store.publish_output("inv-1", "decoded", JSON_MEDIA, b"{}")
        self.assertEqual(store.release("inv-1", reason="cancelled"), 2)
        self.assertEqual(store.stats()["artifacts"], 0)
        for binding, direction in (
            (source, ArtifactDirection.INPUT),
            (output, ArtifactDirection.OUTPUT),
        ):
            with self.assertRaises(ArtifactError) as context:
                store.authorize(
                    binding.artifact_ref,
                    invocation_id="inv-1",
                    slot=binding.slot,
                    direction=direction,
                )
            self.assertEqual(
                context.exception.code, ArtifactErrorCode.ARTIFACT_NOT_FOUND
            )
        self.assertEqual(store.release("inv-1"), 0)

    def test_oversized_staged_write_aborts_and_frees_slot(self) -> None:
        store = self._store(
            max_artifact_bytes=4, max_aggregate_bytes=16, max_attachments=1
        )
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        staged = store.begin_output("inv-1", "decoded", JSON_MEDIA)
        with self.assertRaises(ArtifactError) as context:
            staged.write(b"12345")
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_QUOTA_EXCEEDED
        )
        staged.abort()
        self.assertEqual(store.outputs_for("inv-1"), ())
        retry = store.begin_output("inv-1", "decoded", JSON_MEDIA)
        retry.write(b"ok")
        retry.finish()
        self.assertEqual(store.commit_outputs("inv-1")[0].byte_length, 2)

    def test_duplicate_input_and_output_slots_are_rejected(self) -> None:
        store = self._store()
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"a")
        with self.assertRaises(ArtifactError) as duplicate_input:
            store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"b")
        self.assertEqual(
            duplicate_input.exception.code, ArtifactErrorCode.ARTIFACT_SLOT_MISMATCH
        )
        first = store.begin_output("inv-1", "decoded", JSON_MEDIA)
        with self.assertRaises(ArtifactError) as duplicate_output:
            store.begin_output("inv-1", "decoded", JSON_MEDIA)
        self.assertEqual(
            duplicate_output.exception.code,
            ArtifactErrorCode.ARTIFACT_SLOT_MISMATCH,
        )
        first.abort()

    def test_staged_output_is_not_readable_until_commit(self) -> None:
        store = self._store()
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        staged = store.begin_output("inv-1", "decoded", JSON_MEDIA)
        staged.write(b"ab")
        self.assertEqual(store.outputs_for("inv-1"), ())
        self.assertEqual(store.stats()["artifacts"], 0)
        staged.write(b"c")
        staged_ref = staged.finish()
        self.assertEqual(store.outputs_for("inv-1"), ())
        self.assertEqual(store.stats()["staged"], 1)
        bindings = store.commit_outputs("inv-1")
        self.assertEqual(len(bindings), 1)
        self.assertEqual(bindings[0].artifact_ref, staged_ref)
        self.assertEqual(bindings[0].byte_length, 3)
        outputs = store.outputs_for("inv-1")
        self.assertEqual(len(outputs), 1)
        self.assertEqual(outputs[0].artifact_ref, staged_ref)
        self.assertEqual(
            store.read_output(
                staged_ref, invocation_id="inv-1", slot="decoded"
            ),
            b"abc",
        )

    def test_aborted_output_leaves_no_artifact_and_frees_attachment(self) -> None:
        store = self._store(
            max_artifact_bytes=8, max_aggregate_bytes=16, max_attachments=1
        )
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        staged = store.begin_output("inv-1", "decoded", JSON_MEDIA)
        staged.write(b"ab")
        staged.abort()
        self.assertEqual(store.outputs_for("inv-1"), ())
        self.assertEqual(store.stats()["artifacts"], 0)
        # abort 释放了唯一的 attachment 预留，下一次仍可发布。
        retry = store.begin_output("inv-1", "decoded", JSON_MEDIA)
        retry.write(b"z")
        retry.finish()
        self.assertEqual(store.commit_outputs("inv-1")[0].byte_length, 1)

    def test_sealed_inputs_are_purged_and_completed_id_cannot_be_recreated(self) -> None:
        store = self._store()
        store.create_invocation("inv-sealed", output_slots={"decoded": JSON_MEDIA})
        binding = store.publish_input(
            "inv-sealed", "n1Message", NAS_MEDIA, b"old"
        )
        self.assertEqual(len(store.inputs_for("inv-sealed")), 1)
        store.seal_invocation("inv-sealed")
        self.assertEqual(store.inputs_for("inv-sealed"), ())
        self.assertIsNone(store.binding(binding.artifact_ref))
        with self.assertRaises(ArtifactError) as context:
            store.read_input(
                binding.artifact_ref,
                invocation_id="inv-sealed",
                slot="n1Message",
            )
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_NOT_FOUND
        )
        with self.assertRaises(ArtifactError) as context:
            store.create_invocation(
                "inv-sealed", output_slots={"decoded": JSON_MEDIA}
            )
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_REFERENCE_INVALID
        )

    def test_completed_tombstone_survives_expire(self) -> None:
        clock = [1000.0]
        store = ArtifactStore(
            self._tmp,
            limits=ArtifactLimits(ttl_seconds=5),
            clock=lambda: clock[0],
        )
        self.addCleanup(store.close)
        store.create_invocation("inv-sealed")
        store.publish_input("inv-sealed", "n1Message", NAS_MEDIA, b"old")
        store.seal_invocation("inv-sealed")
        clock[0] += 6
        self.assertEqual(store.expire(), 0)
        self.assertEqual(store.stats()["invocations"], 0)
        with self.assertRaises(ArtifactError) as context:
            store.create_invocation("inv-sealed")
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_REFERENCE_INVALID
        )

    def test_completed_tombstone_eviction_allows_reuse_without_stale_material(
        self,
    ) -> None:
        clock = [1000.0]
        store = ArtifactStore(
            self._tmp,
            limits=ArtifactLimits(ttl_seconds=5),
            clock=lambda: clock[0],
        )
        self.addCleanup(store.close)
        store.create_invocation("victim", output_slots={"decoded": JSON_MEDIA})
        old_input = store.publish_input("victim", "n1Message", NAS_MEDIA, b"old")
        old_output = store.publish_output("victim", "decoded", JSON_MEDIA, b"out")
        store.seal_invocation("victim")
        clock[0] += 6
        store.expire()
        self.assertEqual(store.stats()["invocations"], 0)
        self.assertIsNone(store.binding(old_input.artifact_ref))
        self.assertIsNone(store.binding(old_output.artifact_ref))
        # 墓碑窗口内即使 state 已被回收仍拒绝重新登记。
        with self.assertRaises(ArtifactError) as context:
            store.create_invocation("victim", output_slots={"decoded": JSON_MEDIA})
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_REFERENCE_INVALID
        )
        # 4096 个后续终态把 victim 淘汰出有界墓碑；此时允许重新登记，
        # 但旧输入/旧输出必须已经不可读。
        for index in range(4096):
            filler = f"filler-{index}"
            store.create_invocation(filler)
            store.seal_invocation(filler)
        store.create_invocation("victim", output_slots={"decoded": JSON_MEDIA})
        self.assertEqual(store.inputs_for("victim"), ())
        self.assertEqual(store.outputs_for("victim"), ())
        with self.assertRaises(ArtifactError):
            store.read_input(
                old_input.artifact_ref,
                invocation_id="victim",
                slot="n1Message",
            )
        with self.assertRaises(ArtifactError):
            store.read_output(
                old_output.artifact_ref,
                invocation_id="victim",
                slot="decoded",
            )
        # 新登记的同 ID 只能看到新发布的材料。
        store.publish_input("victim", "n1Message", NAS_MEDIA, b"new")
        self.assertEqual(len(store.inputs_for("victim")), 1)

    def test_sealed_expired_invocation_rejects_host_publish(self) -> None:
        clock = [1000.0]
        store = ArtifactStore(
            self._tmp,
            limits=ArtifactLimits(ttl_seconds=5),
            clock=lambda: clock[0],
        )
        self.addCleanup(store.close)
        store.create_invocation("inv-pub", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-pub", "n1Message", NAS_MEDIA, b"old")
        store.seal_invocation("inv-pub")
        clock[0] += 6
        store.expire()
        self.assertEqual(store.stats()["invocations"], 0)
        with self.assertRaises(ArtifactError) as context:
            store.publish_input("inv-pub", "n1Message", NAS_MEDIA, b"new")
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_REFERENCE_INVALID
        )
        with self.assertRaises(ArtifactError) as context:
            store.publish_output("inv-pub", "decoded", JSON_MEDIA, b"out")
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_REFERENCE_INVALID
        )
        self.assertEqual(store.stats()["invocations"], 0)

    def test_long_invocation_id_tombstone_key_is_bounded(self) -> None:
        clock = [1000.0]
        store = ArtifactStore(
            self._tmp,
            limits=ArtifactLimits(ttl_seconds=5),
            clock=lambda: clock[0],
        )
        self.addCleanup(store.close)
        long_id = "inv-" + "x" * 1024
        store.create_invocation(long_id, output_slots={"decoded": JSON_MEDIA})
        old_input = store.publish_input(long_id, "n1Message", NAS_MEDIA, b"old")
        store.seal_invocation(long_id)
        clock[0] += 6
        store.expire()
        # 墓碑只保存有界键：短键原样、超长键为 sha256: + 64 hex。
        keys = list(store._completed_set)
        self.assertEqual(len(keys), 1)
        self.assertTrue(keys[0].startswith("sha256:"))
        self.assertLessEqual(len(keys[0]), 7 + 64)
        self.assertNotIn(long_id, store._completed_set)
        with self.assertRaises(ArtifactError) as context:
            store.create_invocation(long_id)
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_REFERENCE_INVALID
        )
        # 4096 个后续终态淘汰后允许复用同一超长 ID，但旧材料不可读。
        for index in range(4096):
            filler = f"filler-{index}"
            store.create_invocation(filler)
            store.seal_invocation(filler)
        store.create_invocation(long_id, output_slots={"decoded": JSON_MEDIA})
        self.assertEqual(store.inputs_for(long_id), ())
        self.assertIsNone(store.binding(old_input.artifact_ref))
        self.assertEqual(store.outputs_for(long_id), ())

    def test_tombstone_key_namespace_prevents_sha256_collision(self) -> None:
        clock = [1000.0]
        store = ArtifactStore(
            self._tmp,
            limits=ArtifactLimits(ttl_seconds=5),
            clock=lambda: clock[0],
        )
        self.addCleanup(store.close)
        lookalike = "sha256:" + "a" * 64
        store.create_invocation(lookalike, output_slots={"decoded": JSON_MEDIA})
        store.seal_invocation(lookalike)
        clock[0] += 6
        store.expire()
        self.assertIn("raw:" + lookalike, store._completed_set)
        self.assertNotIn(lookalike, store._completed_set)
        with self.assertRaises(ArtifactError) as context:
            store.create_invocation(lookalike)
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_REFERENCE_INVALID
        )
        with self.assertRaises(ArtifactError) as context:
            store.publish_input(lookalike, "n1Message", NAS_MEDIA, b"x")
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_REFERENCE_INVALID
        )
        with self.assertRaises(ArtifactError) as context:
            store.publish_output(lookalike, "decoded", JSON_MEDIA, b"x")
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_REFERENCE_INVALID
        )

    def test_seal_unknown_invocation_does_not_block_future_create(self) -> None:
        store = self._store()
        store.seal_invocation("never-registered")
        store.create_invocation("never-registered")
        self.assertEqual(store.inputs_for("never-registered"), ())


class ArtifactLimitsTests(_StoreTestCase):
    def test_defaults_match_f05_v2_baseline(self) -> None:
        limits = ArtifactLimits()
        self.assertEqual(limits.max_artifact_bytes, 1 * 1024 * 1024)
        self.assertEqual(limits.max_aggregate_bytes, 4 * 1024 * 1024)
        self.assertEqual(limits.max_attachments, 8)
        self.assertEqual(limits.request_timeout_ms, 3000)
        self.assertEqual(limits.ttl_seconds, 600.0)

    def test_non_finite_ttl_is_rejected(self) -> None:
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(ArtifactError):
                ArtifactLimits(ttl_seconds=value).validate()


class ArtifactStoreFailureTests(_StoreTestCase):
    def test_replace_failure_rolls_back_quota_and_staged(self) -> None:
        store = self._store(max_artifact_bytes=8, max_aggregate_bytes=10)
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        staged = store.begin_output("inv-1", "decoded", JSON_MEDIA)
        staged.write(b"1234")
        staged.finish()
        with mock.patch(
            "ca_agent_next.artifacts.os.replace", side_effect=OSError("boom")
        ), self.assertRaises(ArtifactError) as context:
            store.commit_outputs("inv-1")
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_TRANSFER_FAILED
        )
        self.assertEqual(store.staged_for("inv-1"), ())
        self.assertEqual(store.outputs_for("inv-1"), ())
        retry = store.begin_output("inv-1", "decoded", JSON_MEDIA)
        retry.write(b"12345678")
        retry.finish()
        self.assertEqual(store.commit_outputs("inv-1")[0].byte_length, 8)

    def test_multi_output_commit_is_all_or_nothing(self) -> None:
        store = self._store(max_artifact_bytes=8, max_aggregate_bytes=16)
        store.create_invocation(
            "inv-1", output_slots={"a": JSON_MEDIA, "b": JSON_MEDIA}
        )
        first = store.begin_output("inv-1", "a", JSON_MEDIA)
        first.write(b"aa")
        first.finish()
        second = store.begin_output("inv-1", "b", JSON_MEDIA)
        second.write(b"bb")
        second.finish()
        real_replace = os.replace
        calls = {"count": 0}

        def flaky_replace(source, target):
            calls["count"] += 1
            if calls["count"] == 2:
                raise OSError("second rename failed")
            return real_replace(source, target)

        with mock.patch(
            "ca_agent_next.artifacts.os.replace", side_effect=flaky_replace
        ), self.assertRaises(ArtifactError) as context:
            store.commit_outputs("inv-1")
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_TRANSFER_FAILED
        )
        self.assertEqual(store.outputs_for("inv-1"), ())
        self.assertEqual(store.staged_for("inv-1"), ())
        # 失败后 attachment 已释放，可重新完整发布两个输出。
        again_a = store.begin_output("inv-1", "a", JSON_MEDIA)
        again_a.write(b"aa")
        again_a.finish()
        again_b = store.begin_output("inv-1", "b", JSON_MEDIA)
        again_b.write(b"bb")
        again_b.finish()
        self.assertEqual(len(store.commit_outputs("inv-1")), 2)

    def test_expire_prunes_idle_empty_invocation_state(self) -> None:
        clock = [1000.0]
        store = ArtifactStore(
            self._tmp,
            limits=ArtifactLimits(ttl_seconds=10),
            clock=lambda: clock[0],
        )
        self.addCleanup(store.close)
        store.create_invocation("inv-idle")
        store.expire(now=1011.0)
        self.assertEqual(store.stats()["invocations"], 0)

    def test_expire_prunes_completed_empty_invocation_state(self) -> None:
        clock = [1000.0]
        store = ArtifactStore(
            self._tmp,
            limits=ArtifactLimits(ttl_seconds=10),
            clock=lambda: clock[0],
        )
        self.addCleanup(store.close)
        store.create_invocation("inv-1")
        store.seal_invocation("inv-1")
        store.expire(now=1011.0)
        self.assertEqual(store.stats()["invocations"], 0)

    def test_expire_prunes_released_invocation_state(self) -> None:
        clock = [1000.0]
        store = ArtifactStore(
            self._tmp,
            limits=ArtifactLimits(ttl_seconds=10),
            clock=lambda: clock[0],
        )
        self.addCleanup(store.close)
        store.create_invocation("inv-1")
        store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"abc")
        store.release("inv-1")
        self.assertEqual(store.stats()["invocations"], 1)
        store.expire(now=1011.0)
        self.assertEqual(store.stats()["invocations"], 0)


class ArtifactChannelTests(_StoreTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.store = ArtifactStore(
            self._tmp,
            limits=ArtifactLimits(
                max_artifact_bytes=8,
                max_aggregate_bytes=16,
                max_attachments=3,
                request_timeout_ms=2000,
                ttl_seconds=60,
            ),
        )
        self.addCleanup(self.store.close)
        self.channel = ArtifactChannelServer(self.store).start()
        self.addCleanup(self.channel.stop)
        self.contract = self.channel.contract()
        self.store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        self.source = self.store.publish_input(
            "inv-1", "n1Message", NAS_MEDIA, b"\x2e\x05\x01\xd1"
        )

    def _headers(
        self, *, invocation: str = "inv-1", slot: str = "n1Message"
    ) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.contract['processToken']}",
            "X-CA-Invocation": invocation,
            "X-CA-Slot": slot,
        }

    def test_contract_is_closed_v2_no_hash(self) -> None:
        self.assertEqual(
            self.contract["apiVersion"], ARTIFACT_CHANNEL_API_VERSION
        )
        self.assertEqual(ARTIFACT_CHANNEL_API_VERSION, "ca-host.artifact-store/v2")
        self.assertTrue(self.contract["baseUrl"].startswith("http://127.0.0.1:"))
        self.assertEqual(
            set(self.contract),
            {
                "apiVersion",
                "baseUrl",
                "processToken",
                "requestTimeoutMs",
                "maxArtifactBytes",
                "maxAggregateBytes",
                "maxAttachments",
            },
        )
        lowered = json.dumps(self.contract).lower()
        for token in ("sha256", "digest", "checksum"):
            self.assertNotIn(token, lowered)

    def test_post_digest_headers_are_rejected(self) -> None:
        base = f"{self.contract['baseUrl']}/v2/artifacts"
        for header in (
            "X-CA-Artifact-Sha256",
            "X-CA-Artifact-Digest",
            "X-CA-Artifact-Checksum",
            "Digest",
            "X-Checksum",
        ):
            with self.subTest(header=header):
                headers = self._headers(slot="decoded")
                headers["Content-Type"] = JSON_MEDIA
                headers[header] = "sha256=" + "0" * 64
                status, _, body = _http(
                    base, method="POST", headers=headers, body=b""
                )
                self.assertEqual(status, 400)
                self.assertIn(b"ARTIFACT_TRANSFER_FAILED", body)
                self.assertEqual(self.store.staged_for("inv-1"), ())

    def test_non_ascii_authorization_is_rejected_cleanly(self) -> None:
        status, _, body = _http(
            f"{self.contract['baseUrl']}/v2/artifacts/{self.source.artifact_ref}",
            headers={
                "Authorization": "Bearer tok\xe9n",
                "X-CA-Invocation": "inv-1",
                "X-CA-Slot": "n1Message",
            },
        )
        self.assertEqual(status, 401)
        self.assertIn(b"ARTIFACT_REFERENCE_INVALID", body)

    def test_late_post_after_completion_is_rejected(self) -> None:
        self.store.seal_invocation("inv-1")
        headers = self._headers(slot="decoded")
        headers["Content-Type"] = JSON_MEDIA
        status, _, body = _http(
            f"{self.contract['baseUrl']}/v2/artifacts",
            method="POST",
            headers=headers,
            body=b"{}",
        )
        self.assertEqual(status, 409)
        self.assertIn(b"ARTIFACT_REFERENCE_INVALID", body)
        self.assertEqual(self.store.staged_for("inv-1"), ())

    def test_token_is_required(self) -> None:
        status, _, body = _http(
            f"{self.contract['baseUrl']}/v2/artifacts/{self.source.artifact_ref}",
            headers={"X-CA-Invocation": "inv-1", "X-CA-Slot": "n1Message"},
        )
        self.assertEqual(status, 401)
        self.assertIn(b"ARTIFACT_REFERENCE_INVALID", body)
        status, _, _ = _http(
            f"{self.contract['baseUrl']}/v2/artifacts/{self.source.artifact_ref}",
            headers={
                "Authorization": "Bearer wrong-token",
                "X-CA-Invocation": "inv-1",
                "X-CA-Slot": "n1Message",
            },
        )
        self.assertEqual(status, 401)

    def test_get_returns_exact_bytes_without_digest_headers(self) -> None:
        status, headers, body = _http(
            f"{self.contract['baseUrl']}/v2/artifacts/{self.source.artifact_ref}",
            headers=self._headers(),
        )
        self.assertEqual(status, 200)
        self.assertEqual(body, b"\x2e\x05\x01\xd1")
        self.assertEqual(headers["content-type"], NAS_MEDIA)
        self.assertEqual(headers["content-length"], "4")
        _assert_no_digest(headers)

    def test_get_rejects_wrong_invocation_slot_and_output(self) -> None:
        url = f"{self.contract['baseUrl']}/v2/artifacts/{self.source.artifact_ref}"
        status, _, body = _http(url, headers=self._headers(invocation="inv-2"))
        self.assertEqual(status, 409)
        self.assertIn(b"ARTIFACT_REFERENCE_INVALID", body)
        status, _, body = _http(url, headers=self._headers(slot="decoded"))
        self.assertEqual(status, 409)
        self.assertIn(b"ARTIFACT_SLOT_MISMATCH", body)
        output = self.store.publish_output("inv-1", "decoded", JSON_MEDIA, b"{}")
        status, _, body = _http(
            f"{self.contract['baseUrl']}/v2/artifacts/{output.artifact_ref}",
            headers=self._headers(slot="decoded"),
        )
        self.assertEqual(status, 409)
        self.assertIn(b"ARTIFACT_DIRECTION_MISMATCH", body)

    def test_v1_artifact_path_is_not_served(self) -> None:
        status, _, _ = _http(
            f"{self.contract['baseUrl']}/v1/artifacts/{self.source.artifact_ref}",
            headers=self._headers(),
        )
        self.assertEqual(status, 404)

    def test_get_rejects_unknown_and_malformed_references(self) -> None:
        status, _, _ = _http(
            f"{self.contract['baseUrl']}/v2/artifacts/art_" + "A" * 43,
            headers=self._headers(),
        )
        self.assertEqual(status, 404)
        status, _, _ = _http(
            f"{self.contract['baseUrl']}/v2/artifacts/../../etc/passwd",
            headers=self._headers(),
        )
        self.assertEqual(status, 404)

    def test_post_publishes_output_and_returns_opaque_reference(self) -> None:
        headers = self._headers(slot="decoded")
        headers["Content-Type"] = JSON_MEDIA
        status, response_headers, body = _http(
            f"{self.contract['baseUrl']}/v2/artifacts",
            method="POST",
            headers=headers,
            body=b"{}",
        )
        self.assertEqual(status, 201)
        reference = json.loads(body)["artifactRef"]

        self.assertRegex(reference, _new_ref_pattern())
        # POST 只形成 staged 输出；整体结果通过前不可读、不进入已发布集合。
        self.assertEqual(self.store.outputs_for("inv-1"), ())
        staged = self.store.staged_for("inv-1")
        self.assertEqual(len(staged), 1)
        self.assertEqual(staged[0].artifact_ref, reference)
        with self.assertRaises(ArtifactError) as staged_unreadable:
            self.store.read_output(
                reference, invocation_id="inv-1", slot="decoded"
            )
        self.assertEqual(
            staged_unreadable.exception.code, ArtifactErrorCode.ARTIFACT_NOT_FOUND
        )
        self.store.commit_outputs("inv-1")
        outputs = self.store.outputs_for("inv-1")
        self.assertEqual(len(outputs), 1)
        self.assertEqual(outputs[0].artifact_ref, reference)
        self.assertEqual(
            self.store.read_output(reference, invocation_id="inv-1", slot="decoded"),
            b"{}",
        )
        _assert_no_digest(response_headers)

    def test_post_rejects_missing_headers_bad_media_and_quota(self) -> None:
        base = f"{self.contract['baseUrl']}/v2/artifacts"
        headers = self._headers(slot="decoded")
        headers["Content-Type"] = JSON_MEDIA
        status, _, _ = _http(base, method="POST", headers=headers, body=b"")
        # 空 body 是合法 Artifact；仍必须成功原子发布。
        self.assertEqual(status, 201)
        self.store.release("inv-1")
        self.store.create_invocation("inv-2", output_slots={"decoded": JSON_MEDIA})

        headers = self._headers(invocation="inv-2")
        headers["Content-Type"] = JSON_MEDIA
        status, _, body = _http(base, method="POST", headers=headers, body=b"{}")
        self.assertEqual(status, 409)
        self.assertIn(b"ARTIFACT_SLOT_MISMATCH", body)

        headers = self._headers(invocation="inv-2", slot="decoded")
        headers["Content-Type"] = NAS_MEDIA
        status, _, body = _http(base, method="POST", headers=headers, body=b"{}")
        self.assertEqual(status, 415)
        self.assertIn(b"ARTIFACT_MEDIA_TYPE_MISMATCH", body)

        headers = self._headers(invocation="inv-2", slot="decoded")
        headers["Content-Type"] = JSON_MEDIA
        headers["Content-Length"] = "9"
        status, _, body = _http(base, method="POST", headers=headers, body=b"123456789")
        self.assertEqual(status, 413)
        self.assertIn(b"ARTIFACT_QUOTA_EXCEEDED", body)

    def test_post_requires_invocation_and_slot_headers(self) -> None:
        base = f"{self.contract['baseUrl']}/v2/artifacts"
        headers = {
            "Authorization": f"Bearer {self.contract['processToken']}",
            "Content-Type": JSON_MEDIA,
        }
        status, _, body = _http(base, method="POST", headers=headers, body=b"{}")
        self.assertEqual(status, 400)
        self.assertIn(b"ARTIFACT_REFERENCE_INVALID", body)

    def test_post_enforces_aggregate_quota_before_accepting(self) -> None:
        store = ArtifactStore(
            self._tmp,
            limits=ArtifactLimits(
                max_artifact_bytes=8,
                max_aggregate_bytes=10,
                max_attachments=4,
                request_timeout_ms=2000,
            ),
        )
        self.addCleanup(store.close)
        channel = ArtifactChannelServer(store).start()
        self.addCleanup(channel.stop)
        store.create_invocation("inv-q", output_slots={"a": JSON_MEDIA, "b": JSON_MEDIA})
        token = channel.contract()["processToken"]
        base = f"{channel.contract()['baseUrl']}/v2/artifacts"
        for slot in ("a", "b"):
            headers = {
                "Authorization": f"Bearer {token}",
                "X-CA-Invocation": "inv-q",
                "X-CA-Slot": slot,
                "Content-Type": JSON_MEDIA,
            }
            status, _, body = _http(
                base, method="POST", headers=headers, body=b"12345678"
            )
            if slot == "a":
                self.assertEqual(status, 201)
            else:
                self.assertEqual(status, 413)
                self.assertIn(b"ARTIFACT_QUOTA_EXCEEDED", body)
        self.assertEqual(len(store.staged_for("inv-q")), 1)

    def test_concurrent_posts_cannot_exceed_aggregate_quota(self) -> None:
        store = ArtifactStore(
            self._tmp,
            limits=ArtifactLimits(
                max_artifact_bytes=8,
                max_aggregate_bytes=10,
                max_attachments=4,
                request_timeout_ms=2000,
            ),
        )
        self.addCleanup(store.close)
        channel = ArtifactChannelServer(store).start()
        self.addCleanup(channel.stop)
        store.create_invocation(
            "inv-race", output_slots={"a": JSON_MEDIA, "b": JSON_MEDIA}
        )
        contract = channel.contract()
        base = f"{contract['baseUrl']}/v2/artifacts"
        token = contract["processToken"]
        barrier = threading.Barrier(2)
        results: dict[str, tuple[int, bytes]] = {}
        lock = threading.Lock()

        def upload(slot: str) -> None:
            headers = {
                "Authorization": f"Bearer {token}",
                "X-CA-Invocation": "inv-race",
                "X-CA-Slot": slot,
                "Content-Type": JSON_MEDIA,
            }
            barrier.wait(5)
            status, _, body = _http(
                base, method="POST", headers=headers, body=b"12345678"
            )
            with lock:
                results[slot] = (status, body)

        threads = [
            threading.Thread(target=upload, args=(slot,)) for slot in ("a", "b")
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        self.assertEqual(len(results), 2)
        statuses = sorted(status for status, _ in results.values())
        self.assertEqual(statuses, [201, 413])
        rejected = next(body for status, body in results.values() if status == 413)
        self.assertIn(b"ARTIFACT_QUOTA_EXCEEDED", rejected)
        staged = store.staged_for("inv-race")
        self.assertEqual(len(staged), 1)
        self.assertLessEqual(
            sum(item.byte_length for item in staged),
            store.limits.max_aggregate_bytes,
        )
        # 单条输出最终提交后仍不得超过聚合上限。
        committed = store.commit_outputs("inv-race")
        self.assertEqual(len(committed), 1)
        self.assertLessEqual(
            sum(item.byte_length for item in store.outputs_for("inv-race")),
            store.limits.max_aggregate_bytes,
        )

    def test_channel_slow_body_times_out(self) -> None:
        store = ArtifactStore(
            self._tmp,
            limits=ArtifactLimits(
                max_artifact_bytes=8,
                max_aggregate_bytes=64,
                max_attachments=4,
                request_timeout_ms=200,
            ),
        )
        self.addCleanup(store.close)
        channel = ArtifactChannelServer(store).start()
        self.addCleanup(channel.stop)
        store.create_invocation("inv-slow", output_slots={"decoded": JSON_MEDIA})
        contract = channel.contract()
        port = int(contract["baseUrl"].rsplit(":", 1)[1])
        lines = [
            "POST /v2/artifacts HTTP/1.1",
            f"Host: 127.0.0.1:{port}",
            "Connection: close",
            f"Authorization: Bearer {contract['processToken']}",
            "X-CA-Invocation: inv-slow",
            "X-CA-Slot: decoded",
            f"Content-Type: {JSON_MEDIA}",
            "Content-Length: 8",
        ]
        started = time.monotonic()
        with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
            request = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + b"ab"
            connection.sendall(request)
            time.sleep(0.5)
            data = _read_http_response(connection)
        elapsed = time.monotonic() - started
        # 正常 deadline 响应远小于 1s；_read_http_response 的 2s 上限仅防挂起。
        self.assertLess(elapsed, 1.0)
        head, separator, body = data.partition(b"\r\n\r\n")
        self.assertTrue(
            separator, f"incomplete HTTP response: {data[:200]!r}"
        )
        status_line = head.split(b"\r\n", 1)[0]
        self.assertTrue(
            status_line.startswith(b"HTTP/1.1 400"),
            f"unexpected status: {status_line!r}",
        )
        # deadline 必须返回明确的 400 + ARTIFACT_ 错误体，不得放宽到 408
        # 或静默断连。
        self.assertIn(b"ARTIFACT_", body)
        self.assertEqual(store.outputs_for("inv-slow"), ())
        self.assertEqual(store.staged_for("inv-slow"), ())

    def test_post_finish_deadline_discards_staged_without_201(self) -> None:
        store = ArtifactStore(
            self._tmp,
            limits=ArtifactLimits(
                max_artifact_bytes=8,
                max_aggregate_bytes=64,
                max_attachments=4,
                request_timeout_ms=200,
            ),
        )
        self.addCleanup(store.close)
        channel = ArtifactChannelServer(store).start()
        self.addCleanup(channel.stop)
        store.create_invocation("inv-finish", output_slots={"decoded": JSON_MEDIA})
        contract = channel.contract()
        headers = {
            "Authorization": f"Bearer {contract['processToken']}",
            "X-CA-Invocation": "inv-finish",
            "X-CA-Slot": "decoded",
            "Content-Type": JSON_MEDIA,
        }
        original_finish = artifacts_module.StagedOutput.finish

        def delayed_finish(staged_output):
            time.sleep(0.55)
            return original_finish(staged_output)

        with mock.patch.object(
            artifacts_module.StagedOutput, "finish", delayed_finish
        ):
            status, _, body = _http(
                f"{contract['baseUrl']}/v2/artifacts",
                method="POST",
                headers=headers,
                body=b"12345678",
            )
        # finish 超过 deadline 后必须丢弃 staged 并返回 400，绝不能 201。
        self.assertEqual(status, 400)
        self.assertIn(b"ARTIFACT_", body)
        self.assertEqual(store.staged_for("inv-finish"), ())
        self.assertEqual(store.outputs_for("inv-finish"), ())

    def test_channel_max_attachments_is_enforced(self) -> None:
        store = ArtifactStore(
            self._tmp,
            limits=ArtifactLimits(
                max_artifact_bytes=8,
                max_aggregate_bytes=64,
                max_attachments=1,
                request_timeout_ms=2000,
            ),
        )
        self.addCleanup(store.close)
        channel = ArtifactChannelServer(store).start()
        self.addCleanup(channel.stop)
        store.create_invocation("inv-a", output_slots={"a": JSON_MEDIA, "b": JSON_MEDIA})
        base = f"{channel.contract()['baseUrl']}/v2/artifacts"
        token = channel.contract()["processToken"]
        for slot in ("a", "b"):
            headers = {
                "Authorization": f"Bearer {token}",
                "X-CA-Invocation": "inv-a",
                "X-CA-Slot": slot,
                "Content-Type": JSON_MEDIA,
            }
            status, _, body = _http(base, method="POST", headers=headers, body=b"x")
            if slot == "a":
                self.assertEqual(status, 201)
            else:
                self.assertEqual(status, 413)
                self.assertIn(b"ARTIFACT_QUOTA_EXCEEDED", body)

    def test_post_partial_body_is_discarded(self) -> None:
        headers = self._headers(slot="decoded")
        headers["Content-Type"] = JSON_MEDIA
        status = _raw_partial_post(
            "127.0.0.1",
            int(self.contract["baseUrl"].rsplit(":", 1)[1]),
            headers=headers,
            body=b"ab",
            declared_length=8,
        )
        self.assertEqual(status, 400)
        self.assertEqual(self.store.outputs_for("inv-1"), ())
        self.assertEqual(self.store.staged_for("inv-1"), ())
        # 失败上传必须精确释放声明长度的预留；同 slot 的重试可正常完成。
        headers = self._headers(slot="decoded")
        headers["Content-Type"] = JSON_MEDIA
        status, _, _ = _http(
            f"{self.contract['baseUrl']}/v2/artifacts",
            method="POST",
            headers=headers,
            body=b"12345678",
        )
        self.assertEqual(status, 201)
        self.assertEqual(len(self.store.staged_for("inv-1")), 1)

    def test_expired_reference_returns_410(self) -> None:
        clock = [1000.0]
        store = ArtifactStore(
            self._tmp,
            limits=ArtifactLimits(ttl_seconds=5, request_timeout_ms=2000),
            clock=lambda: clock[0],
        )
        self.addCleanup(store.close)
        channel = ArtifactChannelServer(store).start()
        self.addCleanup(channel.stop)
        store.create_invocation("inv-exp")
        binding = store.publish_input("inv-exp", "n1Message", NAS_MEDIA, b"x")
        clock[0] += 6
        status, _, body = _http(
            f"{channel.contract()['baseUrl']}/v2/artifacts/{binding.artifact_ref}",
            headers={
                "Authorization": f"Bearer {channel.contract()['processToken']}",
                "X-CA-Invocation": "inv-exp",
                "X-CA-Slot": "n1Message",
            },
        )
        self.assertEqual(status, 410)
        self.assertIn(b"ARTIFACT_EXPIRED", body)


class _ProviderTestCase(_StoreTestCase):
    def _make_driver(
        self,
        *,
        with_channel: bool = True,
        mode: str = "normal",
        unsupported: list[str] | None = None,
        catalog_omit: list[str] | None = None,
        catalog_mode: str | None = None,
        include_private: bool = False,
        provider_version: str = PROVIDER_VERSION,
        provider_id: str = PROVIDER_ID,
        artifact_limits: ArtifactLimits | None = None,
        register: bool = True,
        max_frame_bytes: int = 256 * 1024,
        max_in_flight: int = 4,
        catalog_response_version: str | None = None,
        result_schema: dict | None = None,
        initialize_timeout: float = 5.0,
        request_timeout: float = 5.0,
        shutdown_timeout: float = 2.0,
    ) -> tuple[StdioProviderV2Driver, PluginManager, Path, Path]:
        tmp = Path(self._tmp)
        trace = tmp / "trace.jsonl"
        marker = tmp / "marker"
        fake_bindings = [
            {
                "backendOperationId": "backend.codec",
                "effect": "READ",
                "responseSchema": result_schema,
                "artifactSlots": {
                    "inputs": [
                        {
                            "pointer": "/n1_sm",
                            "slot": "n1Message",
                            "mediaType": NAS_MEDIA,
                            "required": True,
                        }
                    ],
                    "outputs": [
                        {
                            "pointer": "/decoded",
                            "slot": "decoded",
                            "mediaType": JSON_MEDIA,
                            "required": True,
                        }
                    ],
                },
            },
            {"backendOperationId": "backend.plain", "effect": "READ"},
            {
                "backendOperationId": "backend.optional",
                "effect": "READ",
                "responseSchema": result_schema,
                "artifactSlots": {
                    "inputs": [
                        {
                            "pointer": "/n1_sm",
                            "slot": "n1Message",
                            "mediaType": NAS_MEDIA,
                            "required": False,
                        }
                    ]
                },
            },
        ]
        host_bindings = [
            ProviderBindingSpec(
                "test.codec.decode",
                "backend.codec",
                input_slots=(
                    ArtifactSlotSpec("/n1_sm", "n1Message", NAS_MEDIA, True),
                ),
                output_slots=(
                    ArtifactSlotSpec("/decoded", "decoded", JSON_MEDIA, True),
                ),
            ),
            ProviderBindingSpec("test.plain.read", "backend.plain"),
            ProviderBindingSpec(
                "test.codec.optional",
                "backend.optional",
                input_slots=(
                    ArtifactSlotSpec("/n1_sm", "n1Message", NAS_MEDIA, False),
                ),
            ),
        ]
        if include_private:
            # 模拟 Provider 3.0.0 的 N2 SM Transfer READ：Artifact slot
            # （n2Message，指针 /n2_sm）加 Host 私有参数 n2_root 六值闭合枚举。
            fake_bindings.append(
                {
                    "backendOperationId": "backend.n2",
                    "effect": "READ",
                    "privateArguments": [
                        {
                            "name": "n2_root",
                            "required": True,
                            "allowedValues": list(N2_ROOT_VALUES),
                        }
                    ],
                    "artifactSlots": {
                        "inputs": [
                            {
                                "pointer": "/n2_sm",
                                "slot": "n2Message",
                                "mediaType": NGAP_MEDIA,
                                "required": True,
                            }
                        ]
                    },
                }
            )
            host_bindings.append(
                ProviderBindingSpec(
                    "test.n2.decode",
                    "backend.n2",
                    input_slots=(
                        ArtifactSlotSpec(
                            "/n2_sm", "n2Message", NGAP_MEDIA, True
                        ),
                    ),
                    private_arguments=(
                        PrivateArgumentSpec(
                            "n2_root", True, N2_ROOT_VALUES
                        ),
                    ),
                )
            )
        config_path = tmp / "provider-config.json"
        config_path.write_text(
            json.dumps(
                {
                    "providerId": provider_id,
                    "providerVersion": PROVIDER_VERSION,
                    "catalogVersion": CATALOG_VERSION,
                    "bindings": fake_bindings,
                    "unsupported": list(unsupported or []),
                    "catalog_omit": list(catalog_omit or []),
                    "catalogMode": catalog_mode,
                    "mode": mode,
                    "outputHex": "0a0b0c",
                    "trace": str(trace),
                    "marker": str(marker),
                    "catalogResponseVersion": catalog_response_version,
                }
            ),
            encoding="utf-8",
        )
        limits = ArtifactLimits(
            max_artifact_bytes=64,
            max_aggregate_bytes=256,
            max_attachments=4,
            request_timeout_ms=5000,
            ttl_seconds=60,
        )
        if artifact_limits is not None:
            limits = artifact_limits
        config = ProviderV2Config(
            provider_id=PROVIDER_ID,
            provider_version=provider_version,
            catalog_version=CATALOG_VERSION,
            executable=sys.executable,
            args=(str(FAKE_PROVIDER), "--config", str(config_path)),
            cwd=str(REPO_ROOT),
            bindings=tuple(host_bindings),
            limits=ProviderLimits(
                max_frame_bytes=max_frame_bytes,
                max_in_flight=max_in_flight,
                max_call_duration_ms=5000,
            ),
            artifact_limits=limits if with_channel else None,
            artifact_root=tmp / "artifact-store",
            initialize_timeout=initialize_timeout,
            request_timeout=request_timeout,
            shutdown_timeout=shutdown_timeout,
        )
        driver = StdioProviderV2Driver(config)
        manager = PluginManager(object())
        self.addCleanup(manager.shutdown_all)
        if register:
            manager.register_driver(driver)
        return driver, manager, trace, marker

    @staticmethod
    def _trace(path: Path) -> list[dict[str, object]]:
        if not path.exists():
            return []
        return [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def _wait_pending_zero(self, driver: StdioProviderV2Driver, timeout: float = 5.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and driver.pending_count:
            time.sleep(0.02)
        self.assertEqual(driver.pending_count, 0)

    def _invoke_codec(self, driver, manager, invocation_id: str = "inv-1"):
        store = driver.artifact_store
        assert store is not None
        store.create_invocation(invocation_id, output_slots={"decoded": JSON_MEDIA})
        store.publish_input(invocation_id, "n1Message", NAS_MEDIA, b"abcd")
        return manager.invoke_tool(
            PROVIDER_ID,
            "test.codec.decode",
            {},
            invocation_id=invocation_id,
            timeout=5,
        )

    def _wait_trace(
        self, path: Path, event: str, timeout: float = 5.0
    ) -> dict[str, object]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for record in self._trace(path):
                if record.get("event") == event:
                    return record
            time.sleep(0.02)
        self.fail(f"trace event {event!r} was not observed")


class ProviderV2InitializeTests(_ProviderTestCase):
    def test_manager_initializes_provider_and_partitions_bindings(self) -> None:
        driver, manager, trace, marker = self._make_driver()
        self.assertTrue(marker.is_file())
        self.assertEqual(driver.state, "READY")
        self.assertEqual(driver.binding_status("test.codec.decode"), "READY")
        self.assertEqual(driver.binding_status("test.plain.read"), "READY")
        self.assertEqual(
            set(driver.available_callables()),
            {"test.codec.decode", "test.plain.read", "test.codec.optional"},
        )
        self.assertEqual(driver.counters["initialize"], 1)
        self.assertEqual(driver.counters["catalog"], 1)
        events = [record["event"] for record in self._trace(trace)]
        self.assertEqual(events[:3], ["start", "initialize", "catalog"])
        self.assertIn(PROVIDER_ID, manager.plugin_ids())

    def test_missing_channel_marks_artifact_bindings_not_configured(self) -> None:
        driver, manager, trace, _ = self._make_driver(with_channel=False)
        self.assertEqual(driver.binding_status("test.codec.decode"), "NOT_CONFIGURED")
        self.assertEqual(driver.binding_status("test.plain.read"), "READY")
        outcome = manager.invoke_tool(
            PROVIDER_ID,
            "test.plain.read",
            {},
            invocation_id="inv-plain",
            timeout=5,
        )
        self.assertEqual(outcome.status, ToolStatus.RESULT)
        self.assertEqual(outcome.result["codecCalls"], 0)
        self.assertEqual(outcome.result["channelConfigured"], False)
        self.assertEqual(driver.counters["invoke"], 1)
        self.assertNotIn("artifactGets", driver.counters)
        with self.assertRaises(PluginError) as context:
            manager.invoke_tool(
                PROVIDER_ID,
                "test.codec.decode",
                {},
                invocation_id="inv-codec",
                timeout=5,
            )
        self.assertEqual(
            context.exception.code, PluginErrorCode.BACKEND_OPERATION_UNSUPPORTED
        )
        self.assertEqual(driver.counters["invoke"], 1)
        invoke_events = [
            record
            for record in self._trace(trace)
            if record["event"] == "invoke_start"
        ]
        self.assertEqual(len(invoke_events), 1)

    def test_invalid_channel_configuration_fails_before_process_start(self) -> None:
        with self.assertRaises(PluginError) as context:
            self._make_driver(
                artifact_limits=ArtifactLimits(max_artifact_bytes=0)
            )
        self.assertEqual(
            context.exception.code,
            PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
        )
        self.assertFalse((Path(self._tmp) / "marker").exists())

    def test_non_finite_config_timeouts_fail_before_process_start(self) -> None:
        for name in ("initialize_timeout", "request_timeout", "shutdown_timeout"):
            with self.subTest(name=name):
                with self.assertRaises(PluginError) as context:
                    self._make_driver(**{name: float("inf")})
                self.assertEqual(
                    context.exception.code,
                    PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
                )
                self.assertFalse((Path(self._tmp) / "marker").exists())

    def test_catalog_missing_effect_fails_closed(self) -> None:
        with self.assertRaises(PluginError) as context:
            self._make_driver(mode="omit_effect")
        self.assertEqual(
            context.exception.code,
            PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
        )

    def test_invalid_channel_bounds_fail_before_process_start(self) -> None:
        with self.assertRaises(PluginError) as context:
            self._make_driver(
                artifact_limits=ArtifactLimits(
                    max_artifact_bytes=16, max_aggregate_bytes=8
                )
            )
        self.assertEqual(
            context.exception.code,
            PluginErrorCode.PROVIDER_CONFIGURATION_INVALID,
        )
        self.assertFalse((Path(self._tmp) / "marker").exists())

    def test_unsupported_backend_is_not_available(self) -> None:
        driver, manager, trace, _ = self._make_driver(
            unsupported=["backend.codec"]
        )
        self.assertEqual(
            driver.binding_status("test.codec.decode"), "NOT_IMPLEMENTED"
        )
        with self.assertRaises(PluginError) as context:
            manager.invoke_tool(
                PROVIDER_ID,
                "test.codec.decode",
                {},
                invocation_id="inv-codec",
                timeout=5,
            )
        self.assertEqual(
            context.exception.code, PluginErrorCode.BACKEND_OPERATION_UNSUPPORTED
        )
        self.assertEqual(driver.counters["invoke"], 0)
        self.assertEqual(
            [record for record in self._trace(trace) if record["event"] == "invoke_start"],
            [],
        )

    def test_catalog_must_partition_every_requested_backend(self) -> None:
        with self.assertRaises(PluginError) as context:
            self._make_driver(catalog_omit=["backend.plain"])
        self.assertEqual(
            context.exception.code,
            PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
        )

    def test_malformed_catalog_response_schema_fails_closed(self) -> None:
        with self.assertRaises(PluginError) as context:
            self._make_driver(result_schema={"type": 123})
        self.assertEqual(
            context.exception.code, PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID
        )

    def test_catalog_external_ref_response_schema_fails_closed(self) -> None:
        # 远程/外部 $ref 必须在 catalog 阶段离线拒绝：不能等到结果求值时
        # 由 jsonschema 抛出非 ValidationError 的引用异常。
        external = {
            "type": "object",
            "properties": {
                "decoded": {"$ref": "https://example.invalid/schema.json"}
            },
        }
        driver, manager, trace, marker = self._make_driver(
            register=False, result_schema=external
        )
        self.addCleanup(driver.close)
        with self.assertRaises(PluginError) as context:
            driver.start()
        self.assertEqual(
            context.exception.code, PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID
        )
        self.assertNotEqual(driver.state, "READY")
        self.assertEqual(driver.state, "STOPPED")
        self.assertIsNone(manager.driver(PROVIDER_ID))
        events = [record["event"] for record in self._trace(trace)]
        self.assertEqual(events[:3], ["start", "initialize", "catalog"])
        self.assertNotIn("invoke_start", events)
        self.assertFalse(
            [event for event in events if event.startswith("artifact_")]
        )
        # Provider 进程确实启动过，失败发生在 catalog 而不是 spawn 之前。
        self.assertTrue(marker.is_file())

    def test_catalog_dynamic_ref_response_schema_fails_closed(self) -> None:
        driver, _, _, _ = self._make_driver(
            register=False,
            result_schema={"$dynamicRef": "https://example.invalid/dynamic.json"},
        )
        self.addCleanup(driver.close)
        with self.assertRaises(PluginError) as context:
            driver.start()
        self.assertEqual(
            context.exception.code, PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID
        )

    def test_catalog_unresolvable_local_ref_response_schema_fails_closed(self) -> None:
        driver, _, _, _ = self._make_driver(
            register=False,
            result_schema={"$ref": "#/definitions/not-declared"},
        )
        self.addCleanup(driver.close)
        with self.assertRaises(PluginError) as context:
            driver.start()
        self.assertEqual(
            context.exception.code, PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID
        )

    def test_provider_echoing_channel_credentials_fails_closed(self) -> None:
        with self.assertRaises(PluginError) as context:
            self._make_driver(mode="echo_channel_credentials")
        self.assertEqual(
            context.exception.code, PluginErrorCode.PROVIDER_CONFIGURATION_INVALID
        )

    def test_catalog_version_mismatch_fails_closed(self) -> None:
        with self.assertRaises(PluginError) as context:
            self._make_driver(catalog_response_version="cat-2")
        self.assertEqual(
            context.exception.code,
            PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
        )

    def test_provider_identity_mismatch_fails_closed(self) -> None:
        with self.assertRaises(PluginError) as context:
            self._make_driver(provider_version="9.9.9")
        self.assertEqual(
            context.exception.code, PluginErrorCode.HANDSHAKE_MISMATCH
        )
        self.assertTrue((Path(self._tmp) / "marker").exists())

    def test_provider_id_mismatch_fails_closed(self) -> None:
        with self.assertRaises(PluginError) as context:
            self._make_driver(provider_id="ca-test.other-provider")
        self.assertEqual(
            context.exception.code, PluginErrorCode.HANDSHAKE_MISMATCH
        )
        self.assertTrue((Path(self._tmp) / "marker").exists())

    def test_provider_binding_spec_rejects_mutation_effect(self) -> None:
        binding = ProviderBindingSpec(
            "test.mutation", "backend.mutation", effect="MUTATION"
        )
        with self.assertRaises(PluginError) as context:
            binding.validate()
        self.assertEqual(
            context.exception.code, PluginErrorCode.PROVIDER_CONFIGURATION_INVALID
        )

    def test_duplicate_driver_registration_is_rejected(self) -> None:
        driver, manager, _, _ = self._make_driver()
        with self.assertRaises(PluginError) as context:
            manager.register_driver(StdioProviderV2Driver(driver._config))
        self.assertEqual(context.exception.code, PluginErrorCode.INVALID_ARGUMENT)


class ProviderV2InvokeTests(_ProviderTestCase):
    def test_invoke_reads_input_and_publishes_output_through_v2_channel(self) -> None:
        driver, manager, trace, _ = self._make_driver()
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        store.publish_input(
            "inv-1", "n1Message", NAS_MEDIA, b"\x2e\x05\x01\xd1"
        )
        outcome = manager.invoke_tool(
            PROVIDER_ID,
            "test.codec.decode",
            {},
            invocation_id="inv-1",
            timeout=5,
        )
        self.assertEqual(outcome.status, ToolStatus.RESULT)
        self.assertEqual(outcome.result["received"][0]["status"], 200)
        self.assertEqual(outcome.result["received"][0]["byteLength"], 4)
        self.assertEqual(
            outcome.result["received"][0]["contentType"], NAS_MEDIA
        )
        self.assertFalse(outcome.result["received"][0]["digestHeader"])
        self.assertEqual(outcome.result["codecCalls"], 1)
        self.assertEqual(outcome.result["outputPostStatus"], 201)
        outputs = store.outputs_for("inv-1")
        self.assertEqual(len(outputs), 1)
        self.assertEqual(outputs[0].slot, "decoded")
        self.assertEqual(
            store.read_output(
                outputs[0].artifact_ref,
                invocation_id="inv-1",
                slot="decoded",
            ),
            b"\x0a\x0b\x0c",
        )
        self.assertEqual(driver.counters["artifactGets"], 1)
        self.assertEqual(driver.counters["artifactPosts"], 1)
        get_events = [
            record for record in self._trace(trace) if record["event"] == "artifact_get"
        ]
        self.assertEqual(len(get_events), 1)
        self.assertFalse(get_events[0]["digestHeader"])

    def test_cross_invocation_artifact_is_rejected_before_invoke(self) -> None:
        driver, manager, trace, _ = self._make_driver()
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-a", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-a", "n1Message", NAS_MEDIA, b"abcd")
        with self.assertRaises(PluginError) as context:
            manager.invoke_tool(
                PROVIDER_ID,
                "test.codec.decode",
                {},
                invocation_id="inv-b",
                timeout=5,
            )
        self.assertEqual(
            context.exception.code, PluginErrorCode.ARTIFACT_REFERENCE_INVALID
        )
        self.assertEqual(driver.counters["invoke"], 0)
        self.assertEqual(
            [
                record
                for record in self._trace(trace)
                if record["event"] == "invoke_start"
            ],
            [],
        )

    def test_pre_dispatch_failure_allows_same_id_retry(self) -> None:
        driver, manager, _, _ = self._make_driver()
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-retry", output_slots={"decoded": JSON_MEDIA})
        with self.assertRaises(PluginError):
            manager.invoke_tool(
                PROVIDER_ID,
                "test.codec.decode",
                {},
                invocation_id="inv-retry",
                timeout=5,
            )
        store.publish_input("inv-retry", "n1Message", NAS_MEDIA, b"abcd")
        outcome = manager.invoke_tool(
            PROVIDER_ID,
            "test.codec.decode",
            {},
            invocation_id="inv-retry",
            timeout=5,
        )
        self.assertEqual(outcome.status, ToolStatus.RESULT)

    def test_reader_parse_exception_fails_closed(self) -> None:
        from ca_agent_next.plugins import provider_v2 as provider_module

        driver, manager, _, _ = self._make_driver()
        with mock.patch.object(
            provider_module.json, "loads", side_effect=RecursionError
        ):
            outcome = manager.invoke_tool(
                PROVIDER_ID,
                "test.plain.read",
                {},
                invocation_id="inv-deep",
                timeout=3,
            )
        self.assertEqual(outcome.status, ToolStatus.ERROR)
        self.assertEqual(
            outcome.error["code"], PluginErrorCode.PROTOCOL_FRAME_INVALID
        )
        self.assertEqual(driver.state, "STOPPED")
        self.assertEqual(driver.pending_count, 0)

    def test_missing_required_input_is_rejected_before_invoke(self) -> None:
        driver, manager, _, _ = self._make_driver()
        with self.assertRaises(PluginError) as context:
            manager.invoke_tool(
                PROVIDER_ID,
                "test.codec.decode",
                {},
                invocation_id="inv-empty",
                timeout=5,
            )
        self.assertEqual(
            context.exception.code, PluginErrorCode.ARTIFACT_REFERENCE_INVALID
        )
        self.assertEqual(driver.counters["invoke"], 0)

    def test_caller_supplied_artifact_ref_is_never_forwarded(self) -> None:
        driver, manager, _, _ = self._make_driver()
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        forged = "art_" + "A" * 43
        outcome = manager.invoke_tool(
            PROVIDER_ID,
            "test.codec.optional",
            {"n1_sm": {"artifactRef": forged}},
            invocation_id="inv-1",
            timeout=5,
        )
        self.assertEqual(outcome.status, ToolStatus.RESULT)
        self.assertEqual(outcome.result["received"], [])
        self.assertEqual(outcome.result["codecCalls"], 0)
        self.assertEqual(driver.counters["artifactGets"], 0)

    def test_authorized_ref_replaces_caller_field(self) -> None:
        driver, manager, _, _ = self._make_driver()
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"\x2e\x05\x01\xd1")
        forged = "art_" + "A" * 43
        outcome = manager.invoke_tool(
            PROVIDER_ID,
            "test.codec.decode",
            {"n1_sm": {"artifactRef": forged}},
            invocation_id="inv-1",
            timeout=5,
        )
        self.assertEqual(outcome.status, ToolStatus.RESULT)
        self.assertEqual(outcome.result["received"][0]["byteLength"], 4)
        self.assertNotEqual(
            outcome.result["received"][0]["status"], 404
        )

    def test_error_after_post_discards_staged_output(self) -> None:
        driver, manager, _, _ = self._make_driver(mode="error_after_post")
        outcome = self._invoke_codec(driver, manager)
        self.assertEqual(outcome.status, ToolStatus.ERROR)
        store = driver.artifact_store
        assert store is not None
        self.assertEqual(store.outputs_for("inv-1"), ())
        self.assertEqual(store.staged_for("inv-1"), ())
        self.assertEqual(driver.counters["artifactPosts"], 1)

    def test_missing_required_output_fails_invoke(self) -> None:
        driver, manager, _, _ = self._make_driver(mode="skip_output")
        outcome = self._invoke_codec(driver, manager)
        self.assertEqual(outcome.status, ToolStatus.ERROR)
        store = driver.artifact_store
        assert store is not None
        self.assertEqual(store.outputs_for("inv-1"), ())
        self.assertEqual(store.staged_for("inv-1"), ())
        self.assertEqual(outcome.error["code"], PluginErrorCode.REMOTE_RESPONSE_INVALID)

    def test_forged_result_reference_fails_invoke(self) -> None:
        driver, manager, _, _ = self._make_driver(mode="forged_result_ref")
        outcome = self._invoke_codec(driver, manager)
        self.assertEqual(outcome.status, ToolStatus.ERROR)
        self.assertEqual(outcome.error["code"], PluginErrorCode.REMOTE_RESPONSE_INVALID)
        store = driver.artifact_store
        assert store is not None
        self.assertEqual(store.outputs_for("inv-1"), ())
        self.assertEqual(store.staged_for("inv-1"), ())
        self.assertEqual(driver.counters["artifactPosts"], 1)

    def test_result_schema_reference_error_is_converged(self) -> None:
        driver, manager, _, _ = self._make_driver()
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-ref", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-ref", "n1Message", NAS_MEDIA, b"abcd")
        # 绕过 catalog：内部注入 catalog 阶段本应拒绝的外部引用 Schema，
        # 使结果求值抛出 jsonschema 的引用异常（非 ValidationError）。
        driver._bindings["test.codec.decode"].result_schema = {
            "$ref": "https://example.invalid/schema.json"
        }
        outcome = manager.invoke_tool(
            PROVIDER_ID,
            "test.codec.decode",
            {},
            invocation_id="inv-ref",
            timeout=5,
        )
        self.assertEqual(outcome.status, ToolStatus.ERROR)
        self.assertEqual(outcome.error["code"], PluginErrorCode.REMOTE_RESPONSE_INVALID)
        self.assertEqual(store.staged_for("inv-ref"), ())
        self.assertEqual(store.outputs_for("inv-ref"), ())
        self.assertEqual(driver._active, {})
        self.assertIn("inv-ref", driver._terminal_set)
        self.assertEqual(driver.state, "READY")
        # 同一 Provider 仍可服务新的 Invocation，未被单个坏结果毒化。
        again = manager.invoke_tool(
            PROVIDER_ID,
            "test.plain.read",
            {},
            invocation_id="inv-after-ref",
            timeout=5,
        )
        self.assertEqual(again.status, ToolStatus.RESULT)

    def test_finalize_exception_is_converged_and_clears_state(self) -> None:
        driver, manager, _, _ = self._make_driver()
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-boom", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-boom", "n1Message", NAS_MEDIA, b"abcd")
        with mock.patch.object(
            driver, "_finalize_outputs", side_effect=RuntimeError("boom")
        ):
            outcome = manager.invoke_tool(
                PROVIDER_ID,
                "test.codec.decode",
                {},
                invocation_id="inv-boom",
                timeout=5,
            )
        self.assertEqual(outcome.status, ToolStatus.ERROR)
        self.assertEqual(outcome.error["code"], PluginErrorCode.REMOTE_RESPONSE_INVALID)
        self.assertEqual(store.staged_for("inv-boom"), ())
        self.assertEqual(store.outputs_for("inv-boom"), ())
        self.assertEqual(driver._active, {})
        self.assertIn("inv-boom", driver._terminal_set)
        self.assertEqual(driver.state, "READY")
        again = manager.invoke_tool(
            PROVIDER_ID,
            "test.plain.read",
            {},
            invocation_id="inv-after-boom",
            timeout=5,
        )
        self.assertEqual(again.status, ToolStatus.RESULT)

    def test_deeply_nested_result_recursion_is_converged(self) -> None:
        from ca_agent_next.plugins.provider_v2 import _ActiveInvocation

        driver, _, _, _ = self._make_driver()
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-deep", output_slots={"decoded": JSON_MEDIA})
        staged = store.begin_output("inv-deep", "decoded", JSON_MEDIA)
        staged.write(b"x")
        artifact_ref = staged.finish()
        binding = next(
            item
            for item in driver._config.bindings
            if item.callable_id == "test.codec.decode"
        )
        active = _ActiveInvocation(
            "inv-deep", "test.codec.decode", "req-deep", binding
        )
        result: dict[str, object] = {"artifactRef": artifact_ref}
        for _ in range(998):
            result = {"nested": result}
        failure = driver._finalize_outputs(active, result)
        self.assertIsNotNone(failure)
        assert failure is not None
        self.assertEqual(failure.code, PluginErrorCode.REMOTE_RESPONSE_INVALID)
        self.assertEqual(store.staged_for("inv-deep"), ())
        self.assertEqual(store.outputs_for("inv-deep"), ())

    def test_duplicate_output_post_is_rejected(self) -> None:
        driver, manager, trace, _ = self._make_driver(mode="duplicate_post")
        outcome = self._invoke_codec(driver, manager)
        self.assertEqual(outcome.status, ToolStatus.RESULT)
        store = driver.artifact_store
        assert store is not None
        outputs = store.outputs_for("inv-1")
        self.assertEqual(len(outputs), 1)
        post_events = [
            record
            for record in self._trace(trace)
            if record["event"] == "artifact_post"
        ]
        self.assertEqual([event["status"] for event in post_events], [201, 409])

    def test_invalid_timeouts_do_not_poison_invocation(self) -> None:
        _, manager, _, _ = self._make_driver(with_channel=False)
        for bad in (0, -1, float("nan"), "3"):
            with self.assertRaises(PluginError) as context:
                manager.invoke_tool(
                    PROVIDER_ID,
                    "test.plain.read",
                    {},
                    invocation_id="inv-bad",
                    timeout=bad,
                )
            self.assertEqual(
                context.exception.code, PluginErrorCode.INVALID_ARGUMENT
            )
        outcome = manager.invoke_tool(
            PROVIDER_ID,
            "test.plain.read",
            {},
            invocation_id="inv-bad",
            timeout=5,
        )
        self.assertEqual(outcome.status, ToolStatus.RESULT)

    def test_completed_invocation_id_cannot_be_reused(self) -> None:
        driver, manager, _, _ = self._make_driver()
        first = self._invoke_codec(driver, manager, "inv-once")
        self.assertEqual(first.status, ToolStatus.RESULT)
        with self.assertRaises(PluginError) as context:
            manager.invoke_tool(
                PROVIDER_ID,
                "test.plain.read",
                {},
                invocation_id="inv-once",
                timeout=5,
            )
        self.assertEqual(context.exception.code, PluginErrorCode.INVALID_ARGUMENT)

    def test_terminal_tombstone_eviction_does_not_reuse_sealed_input(self) -> None:
        driver, manager, _, _ = self._make_driver()
        outcome = self._invoke_codec(driver, manager, "inv-evict")
        self.assertEqual(outcome.status, ToolStatus.RESULT)
        store = driver.artifact_store
        assert store is not None
        # seal 后输入立即清除，不再可供同一 ID 的后续调用消费。
        self.assertEqual(store.inputs_for("inv-evict"), ())
        # 模拟 provider_v2 有界终态墓碑（maxlen=4096）的淘汰。
        with driver._lock:
            for index in range(4096):
                driver._remember_terminal_locked(f"filler-{index}")
        self.assertNotIn("inv-evict", driver._terminal_set)
        # 墓碑淘汰后 store 仍以 completed 状态 fail-closed，不允许重新登记。
        with self.assertRaises(ArtifactError) as context:
            store.create_invocation(
                "inv-evict", output_slots={"decoded": JSON_MEDIA}
            )
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_REFERENCE_INVALID
        )
        self.assertEqual(store.inputs_for("inv-evict"), ())
        # 同 ID 再调用因缺少已授权输入被拒绝，不会回退消费旧 sealed 输入。
        with self.assertRaises(PluginError) as context:
            manager.invoke_tool(
                PROVIDER_ID,
                "test.codec.decode",
                {},
                invocation_id="inv-evict",
                timeout=5,
            )
        self.assertEqual(
            context.exception.code, PluginErrorCode.ARTIFACT_REFERENCE_INVALID
        )
        self.assertEqual(driver.counters["invoke"], 1)

    def test_error_invocation_id_rejected_after_immediate_expiry(self) -> None:
        driver, manager, _, _ = self._make_driver(mode="error_after_post")
        outcome = self._invoke_codec(driver, manager, "inv-error")
        self.assertEqual(outcome.status, ToolStatus.ERROR)
        store = driver.artifact_store
        assert store is not None
        self.assertEqual(store.staged_for("inv-error"), ())
        # ERROR 路径 seal 后没有 inputs/outputs，_seal() 的 sweep 会立即回收
        # state；有界 completed 墓碑仍必须拒绝同 ID 重新登记。
        self.assertEqual(store.stats()["invocations"], 0)
        with self.assertRaises(ArtifactError) as context:
            store.create_invocation(
                "inv-error", output_slots={"decoded": JSON_MEDIA}
            )
        self.assertEqual(
            context.exception.code, ArtifactErrorCode.ARTIFACT_REFERENCE_INVALID
        )

    def test_deep_nested_result_over_wire_is_converged(self) -> None:
        driver, manager, _, _ = self._make_driver(mode="deep_nested_result")
        store = driver.artifact_store
        assert store is not None
        store.create_invocation(
            "inv-deep-wire", output_slots={"decoded": JSON_MEDIA}
        )
        store.publish_input("inv-deep-wire", "n1Message", NAS_MEDIA, b"abcd")
        outcome = manager.invoke_tool(
            PROVIDER_ID,
            "test.codec.decode",
            {},
            invocation_id="inv-deep-wire",
            timeout=5,
        )
        self.assertEqual(outcome.status, ToolStatus.ERROR)
        self.assertEqual(
            outcome.error["code"], PluginErrorCode.REMOTE_RESPONSE_INVALID
        )
        self.assertEqual(store.staged_for("inv-deep-wire"), ())
        self.assertEqual(store.outputs_for("inv-deep-wire"), ())
        self.assertEqual(driver._active, {})
        self.assertEqual(store.inputs_for("inv-deep-wire"), ())
        self.assertIn("inv-deep-wire", driver._terminal_set)
        self.assertEqual(driver.state, "READY")
        again = manager.invoke_tool(
            PROVIDER_ID,
            "test.plain.read",
            {},
            invocation_id="inv-after-deep-wire",
            timeout=5,
        )
        self.assertEqual(again.status, ToolStatus.RESULT)

    def test_duplicate_during_finalization_is_rejected(self) -> None:
        driver, manager, _, _ = self._make_driver()
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"abcd")
        started = threading.Event()
        release = threading.Event()
        original = driver._finalize_outputs

        def delayed(active, result):
            started.set()
            release.wait(3)
            return original(active, result)

        with mock.patch.object(driver, "_finalize_outputs", side_effect=delayed):
            handle = manager.invoke_tool_async(
                PROVIDER_ID, "test.codec.decode", {}, invocation_id="inv-1"
            )
            self.assertTrue(started.wait(3))
            with self.assertRaises(PluginError) as context:
                manager.invoke_tool(
                    PROVIDER_ID,
                    "test.plain.read",
                    {},
                    invocation_id="inv-1",
                    timeout=5,
                )
            self.assertEqual(
                context.exception.code, PluginErrorCode.INVALID_ARGUMENT
            )
            release.set()
            outcome = handle.wait(5)
        self.assertEqual(outcome.status, ToolStatus.RESULT)

    def test_partial_output_upload_is_discarded(self) -> None:
        driver, manager, _, _ = self._make_driver(mode="partial_upload")
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"abcd")
        outcome = manager.invoke_tool(
            PROVIDER_ID,
            "test.codec.decode",
            {},
            invocation_id="inv-1",
            timeout=5,
        )
        # 必需输出上传失败时 invoke 不得冒充成功；staged 与已发布集合都为空。
        self.assertEqual(outcome.status, ToolStatus.ERROR)
        self.assertEqual(store.outputs_for("inv-1"), ())
        self.assertEqual(store.staged_for("inv-1"), ())
        self.assertEqual(driver.counters["artifactPosts"], 0)


class ProviderV2LifecycleTests(_ProviderTestCase):
    def test_cancel_releases_invocation_artifacts(self) -> None:
        driver, manager, trace, _ = self._make_driver(mode="slow_invoke")
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        source = store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"abcd")
        handle = manager.invoke_tool_async(
            PROVIDER_ID, "test.codec.decode", {}, invocation_id="inv-1"
        )
        self._wait_trace(trace, "invoke_start")
        cancelled = manager.cancel_operation(
            PROVIDER_ID, "inv-1", reason="test", timeout=5
        )
        self.assertEqual(cancelled.disposition, "cancelled")
        self.assertEqual(store.inputs_for("inv-1"), ())
        self.assertIsNone(store.binding(source.artifact_ref))
        outcome = handle.wait(5)
        self.assertEqual(outcome.status, ToolStatus.CANCELLED)
        self.assertEqual(driver.state, "READY")

    def test_timeout_releases_only_invocation_and_keeps_provider(self) -> None:
        driver, manager, _, _ = self._make_driver(mode="slow_invoke")
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"abcd")
        handle = manager.invoke_tool_async(
            PROVIDER_ID, "test.codec.decode", {}, invocation_id="inv-1"
        )
        outcome = handle.wait(0.5)
        self.assertEqual(outcome.status, ToolStatus.TIMEOUT)
        self.assertEqual(store.inputs_for("inv-1"), ())
        self.assertEqual(driver.state, "READY")
        self._wait_pending_zero(driver)
        # 超时只影响该 Invocation；同一 Provider 仍可继续服务普通调用。
        again = manager.invoke_tool(
            PROVIDER_ID, "test.plain.read", {}, invocation_id="inv-after", timeout=5
        )
        self.assertEqual(again.status, ToolStatus.RESULT)

    def test_cancel_with_staged_output_discards_it(self) -> None:
        driver, manager, trace, _ = self._make_driver(mode="post_then_slow")
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"abcd")
        handle = manager.invoke_tool_async(
            PROVIDER_ID, "test.codec.decode", {}, invocation_id="inv-1"
        )
        self._wait_trace(trace, "artifact_post")
        self.assertEqual(len(store.staged_for("inv-1")), 1)
        cancelled = manager.cancel_operation(
            PROVIDER_ID, "inv-1", reason="test", timeout=5
        )
        self.assertEqual(cancelled.disposition, "cancelled")
        self.assertEqual(store.staged_for("inv-1"), ())
        self.assertEqual(store.outputs_for("inv-1"), ())
        self.assertEqual(handle.wait(5).status, ToolStatus.CANCELLED)

    def test_provider_exit_mid_invoke_cleans_pending(self) -> None:
        driver, manager, _, _ = self._make_driver(mode="exit_on_invoke")
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"abcd")
        handle = manager.invoke_tool_async(
            PROVIDER_ID, "test.codec.decode", {}, invocation_id="inv-1"
        )
        outcome = handle.wait(5)
        self.assertEqual(outcome.status, ToolStatus.ABORTED)
        self.assertEqual(store.inputs_for("inv-1"), ())
        self.assertEqual(driver.state, "STOPPED")
        self.assertEqual(driver.counters["protocolViolations"], 0)

    def test_frame_too_large_releases_invocation(self) -> None:
        driver, manager, trace, _ = self._make_driver(max_frame_bytes=4096)
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-big", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-big", "n1Message", NAS_MEDIA, b"abcd")
        with self.assertRaises(PluginError) as context:
            manager.invoke_tool(
                PROVIDER_ID,
                "test.codec.decode",
                {"padding": "x" * 8000},
                invocation_id="inv-big",
                timeout=5,
            )
        self.assertEqual(
            context.exception.code, PluginErrorCode.PROTOCOL_FRAME_TOO_LARGE
        )
        self.assertEqual(driver.counters["invoke"], 0)
        self.assertEqual(driver.pending_count, 0)
        self.assertEqual(store.inputs_for("inv-big"), ())
        self.assertEqual(
            manager.cancel_operation(PROVIDER_ID, "inv-big", timeout=1).disposition,
            "unsupported",
        )
        self.assertEqual(
            [
                record
                for record in self._trace(trace)
                if record["event"] == "invoke_start"
            ],
            [],
        )

    def test_expired_input_is_rejected_before_invoke(self) -> None:
        driver, manager, trace, _ = self._make_driver(
            artifact_limits=ArtifactLimits(
                max_artifact_bytes=64,
                max_aggregate_bytes=256,
                max_attachments=4,
                request_timeout_ms=5000,
                ttl_seconds=0.2,
            )
        )
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-exp", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-exp", "n1Message", NAS_MEDIA, b"abcd")
        time.sleep(0.4)
        with self.assertRaises(PluginError) as context:
            manager.invoke_tool(
                PROVIDER_ID,
                "test.codec.decode",
                {},
                invocation_id="inv-exp",
                timeout=5,
            )
        self.assertEqual(
            context.exception.code, PluginErrorCode.ARTIFACT_REFERENCE_INVALID
        )
        self.assertEqual(driver.counters["invoke"], 0)
        self.assertEqual(store.inputs_for("inv-exp"), ())
        self.assertEqual(
            [
                record
                for record in self._trace(trace)
                if record["event"] == "invoke_start"
            ],
            [],
        )

    def test_manager_timeout_is_honored_for_slow_provider(self) -> None:
        driver, manager, trace, _ = self._make_driver(mode="slow_invoke")
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"abcd")
        started = time.monotonic()
        outcome = manager.invoke_tool(
            PROVIDER_ID,
            "test.codec.decode",
            {},
            invocation_id="inv-1",
            timeout=0.3,
        )
        elapsed = time.monotonic() - started
        self.assertEqual(outcome.status, ToolStatus.TIMEOUT)
        self.assertLess(elapsed, 3.0)
        self.assertEqual(driver.state, "READY")
        self._wait_pending_zero(driver)
        invoke = self._wait_trace(trace, "invoke_start")
        deadline = datetime.fromisoformat(
            str(invoke["deadline"])
        ).timestamp()
        self.assertLess(deadline - float(invoke["ts"]), 1.5)

    def test_pending_map_drains_after_max_in_flight_calls(self) -> None:
        driver, manager, _, _ = self._make_driver(
            with_channel=False, max_in_flight=2
        )
        for index in range(6):
            outcome = manager.invoke_tool(
                PROVIDER_ID,
                "test.plain.read",
                {},
                invocation_id=f"inv-{index}",
                timeout=5,
            )
            self.assertEqual(outcome.status, ToolStatus.RESULT)
            self.assertEqual(driver.pending_count, 0)

    def test_concurrent_duplicate_invocation_is_rejected(self) -> None:
        driver, manager, trace, _ = self._make_driver(mode="slow_invoke")
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"abcd")
        barrier = threading.Barrier(2)
        results: list[tuple[str, object]] = []
        lock = threading.Lock()

        def call() -> None:
            barrier.wait()
            try:
                handle = manager.invoke_tool_async(
                    PROVIDER_ID,
                    "test.codec.decode",
                    {},
                    invocation_id="inv-1",
                )
            except PluginError as error:
                with lock:
                    results.append(("error", error.code))
            else:
                with lock:
                    results.append(("ok", handle))

        threads = [threading.Thread(target=call) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=5)
        self.assertEqual(len(results), 2)
        errors = [code for kind, code in results if kind == "error"]
        handles = [item for kind, item in results if kind == "ok"]
        self.assertEqual(errors, [PluginErrorCode.INVALID_ARGUMENT])
        self.assertEqual(len(handles), 1)
        self._wait_trace(trace, "invoke_start")
        manager.cancel_operation(PROVIDER_ID, "inv-1", timeout=5)
        handles[0].wait(5)

    def test_result_schema_failure_does_not_publish(self) -> None:
        schema = {
            "type": "object",
            "required": ["httpStatus", "artifactRef"],
            "properties": {
                "httpStatus": {"type": "integer"},
                "artifactRef": {"type": "string"},
            },
            "additionalProperties": True,
        }
        driver, manager, _, _ = self._make_driver(
            mode="schema_invalid_result", result_schema=schema
        )
        outcome = self._invoke_codec(driver, manager)
        self.assertEqual(outcome.status, ToolStatus.ERROR)
        self.assertEqual(outcome.error["code"], PluginErrorCode.REMOTE_RESPONSE_INVALID)
        store = driver.artifact_store
        assert store is not None
        self.assertEqual(store.outputs_for("inv-1"), ())
        self.assertEqual(store.staged_for("inv-1"), ())

    def test_result_without_required_reference_fails(self) -> None:
        driver, manager, _, _ = self._make_driver(mode="no_result_ref")
        outcome = self._invoke_codec(driver, manager)
        self.assertEqual(outcome.status, ToolStatus.ERROR)
        store = driver.artifact_store
        assert store is not None
        self.assertEqual(store.outputs_for("inv-1"), ())
        self.assertEqual(store.staged_for("inv-1"), ())

    def test_cancel_ack_without_terminal_response_does_not_leak_pending(self) -> None:
        driver, manager, trace, _ = self._make_driver(
            mode="cancel_ack_then_hang", max_in_flight=1
        )
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-hang", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-hang", "n1Message", NAS_MEDIA, b"abcd")
        handle = manager.invoke_tool_async(
            PROVIDER_ID, "test.codec.decode", {}, invocation_id="inv-hang"
        )
        self._wait_trace(trace, "invoke_start")
        cancelled = manager.cancel_operation(
            PROVIDER_ID, "inv-hang", reason="test", timeout=5
        )
        self.assertEqual(cancelled.disposition, "cancelled")
        self.assertEqual(handle.wait(5).status, ToolStatus.CANCELLED)
        self._wait_pending_zero(driver)
        again = manager.invoke_tool(
            PROVIDER_ID, "test.plain.read", {}, invocation_id="inv-after", timeout=5
        )
        self.assertEqual(again.status, ToolStatus.RESULT)

    def test_explicit_cancel_works_at_max_in_flight_one(self) -> None:
        driver, manager, trace, _ = self._make_driver(
            mode="post_then_slow", max_in_flight=1
        )
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-cancel", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-cancel", "n1Message", NAS_MEDIA, b"abcd")
        handle = manager.invoke_tool_async(
            PROVIDER_ID, "test.codec.decode", {}, invocation_id="inv-cancel"
        )
        self._wait_trace(trace, "artifact_post")
        cancelled = manager.cancel_operation(
            PROVIDER_ID, "inv-cancel", reason="test", timeout=5
        )
        self.assertEqual(cancelled.disposition, "cancelled")
        self.assertEqual(store.staged_for("inv-cancel"), ())
        self.assertEqual(store.outputs_for("inv-cancel"), ())
        self.assertEqual(handle.wait(5).status, ToolStatus.CANCELLED)

    def test_timeouts_with_ignored_cancel_do_not_exhaust_capacity(self) -> None:
        driver, manager, _, _ = self._make_driver(
            mode="ignore_cancel", max_in_flight=2
        )
        store = driver.artifact_store
        assert store is not None
        for index in range(2):
            invocation = f"inv-slow-{index}"
            store.create_invocation(invocation, output_slots={"decoded": JSON_MEDIA})
            store.publish_input(invocation, "n1Message", NAS_MEDIA, b"abcd")
            outcome = manager.invoke_tool(
                PROVIDER_ID,
                "test.codec.decode",
                {},
                invocation_id=invocation,
                timeout=0.3,
            )
            self.assertEqual(outcome.status, ToolStatus.TIMEOUT)
        self.assertEqual(driver.pending_count, 0)
        self.assertEqual(driver.state, "READY")
        again = manager.invoke_tool(
            PROVIDER_ID, "test.plain.read", {}, invocation_id="inv-after", timeout=5
        )
        self.assertEqual(again.status, ToolStatus.RESULT)

    def test_background_expiry_removes_unused_artifacts(self) -> None:
        driver, _, _, _ = self._make_driver(
            artifact_limits=ArtifactLimits(
                max_artifact_bytes=64,
                max_aggregate_bytes=256,
                max_attachments=4,
                request_timeout_ms=5000,
                ttl_seconds=0.2,
            )
        )
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"abcd")
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and store.inputs_for("inv-1"):
            time.sleep(0.05)
        self.assertEqual(store.inputs_for("inv-1"), ())

    def test_duplicate_active_invocation_is_rejected(self) -> None:
        driver, manager, trace, _ = self._make_driver(mode="slow_invoke")
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"abcd")
        handle = manager.invoke_tool_async(
            PROVIDER_ID, "test.codec.decode", {}, invocation_id="inv-1"
        )
        self._wait_trace(trace, "invoke_start")
        with self.assertRaises(PluginError) as context:
            manager.invoke_tool_async(
                PROVIDER_ID, "test.plain.read", {}, invocation_id="inv-1"
            )
        self.assertEqual(context.exception.code, PluginErrorCode.INVALID_ARGUMENT)
        manager.cancel_operation(PROVIDER_ID, "inv-1", timeout=5)
        handle.wait(5)

    def test_close_releases_all_invocation_material(self) -> None:
        driver, manager, _, _ = self._make_driver()
        store = driver.artifact_store
        assert store is not None
        store.create_invocation("inv-1", output_slots={"decoded": JSON_MEDIA})
        store.publish_input("inv-1", "n1Message", NAS_MEDIA, b"abcd")
        manager.shutdown_all()
        self.assertEqual(driver.state, "STOPPED")
        self.assertTrue(store.closed)
        self.assertEqual(store.inputs_for("inv-1"), ())


class ProviderV2CatalogContractTests(_ProviderTestCase):
    """Provider 3.0.0 公开契约：supported=ID 字符串，bindings=同序 descriptor。"""

    def test_published_catalog_shape_is_accepted_end_to_end(self) -> None:
        driver, _, trace, _ = self._make_driver()
        for callable_id in (
            "test.codec.decode",
            "test.plain.read",
            "test.codec.optional",
        ):
            self.assertEqual(driver.binding_status(callable_id), "READY")
        entries = driver.catalog_entries()
        self.assertEqual(
            set(entries),
            {"test.codec.decode", "test.plain.read", "test.codec.optional"},
        )
        codec = entries["test.codec.decode"]
        self.assertEqual(codec["backendOperationId"], "backend.codec")
        self.assertEqual(codec["effect"], "READ")
        self.assertEqual(
            codec["artifactSlots"]["inputs"][0]["slot"], "n1Message"
        )
        catalog_event = self._wait_trace(trace, "catalog")
        self.assertEqual(
            catalog_event["supported"],
            ["backend.codec", "backend.plain", "backend.optional"],
        )

    def test_catalog_entries_is_read_only_snapshot(self) -> None:
        driver, _, _, _ = self._make_driver()
        entries = driver.catalog_entries()
        with self.assertRaises(TypeError):
            entries["test.codec.decode"] = {}  # type: ignore[index]
        # 深拷贝快照：就地修改不会污染 Driver 内部的已验证 descriptor。
        entries["test.codec.decode"]["effect"] = "MUTATION"
        self.assertEqual(
            driver.catalog_entries()["test.codec.decode"]["effect"], "READ"
        )

    def test_catalog_entries_empty_before_start(self) -> None:
        driver, _, _, _ = self._make_driver(register=False)
        self.addCleanup(driver.close)
        self.assertEqual(dict(driver.catalog_entries()), {})

    def test_supported_entries_as_objects_are_rejected(self) -> None:
        with self.assertRaises(PluginError) as context:
            self._make_driver(catalog_mode="supported_objects")
        self.assertEqual(
            context.exception.code,
            PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
        )

    def test_supported_with_non_string_entry_is_rejected(self) -> None:
        with self.assertRaises(PluginError) as context:
            self._make_driver(catalog_mode="supported_mixed")
        self.assertEqual(
            context.exception.code,
            PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
        )

    def test_duplicate_supported_entry_is_rejected(self) -> None:
        with self.assertRaises(PluginError) as context:
            self._make_driver(catalog_mode="duplicate_supported")
        self.assertEqual(
            context.exception.code,
            PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
        )

    def test_missing_bindings_descriptor_is_rejected(self) -> None:
        with self.assertRaises(PluginError) as context:
            self._make_driver(catalog_mode="bindings_missing")
        self.assertEqual(
            context.exception.code,
            PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
        )

    def test_bindings_not_matching_supported_order_is_rejected(self) -> None:
        with self.assertRaises(PluginError) as context:
            self._make_driver(catalog_mode="bindings_reversed")
        self.assertEqual(
            context.exception.code,
            PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
        )

    def test_bindings_array_is_required(self) -> None:
        with self.assertRaises(PluginError) as context:
            self._make_driver(catalog_mode="bindings_not_array")
        self.assertEqual(
            context.exception.code,
            PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
        )

    def test_descriptor_unknown_backend_id_is_rejected(self) -> None:
        with self.assertRaises(PluginError) as context:
            self._make_driver(catalog_mode="bindings_unknown")
        self.assertEqual(
            context.exception.code,
            PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
        )

    def test_unknown_unsupported_reason_is_rejected(self) -> None:
        with self.assertRaises(PluginError) as context:
            self._make_driver(
                catalog_mode="unsupported_unknown_reason",
                unsupported=["backend.codec"],
            )
        self.assertEqual(
            context.exception.code,
            PluginErrorCode.PROVIDER_BINDING_CATALOG_INVALID,
        )


class PrivateArgumentSpecTests(unittest.TestCase):
    """ProviderBindingSpec 私有参数声明的 fail-closed 校验。"""

    def _spec(self, *args, **kwargs) -> ProviderBindingSpec:
        return ProviderBindingSpec(*args, **kwargs)

    def test_private_argument_declaration_is_accepted(self) -> None:
        binding = self._spec(
            "test.n2.decode",
            "backend.n2",
            private_arguments=(
                PrivateArgumentSpec("n2_root", True, N2_ROOT_VALUES),
                PrivateArgumentSpec("optional_flag", False),
            ),
        )
        binding.validate()

    def test_empty_private_argument_name_is_rejected(self) -> None:
        binding = self._spec(
            "test.n2.decode",
            "backend.n2",
            private_arguments=(PrivateArgumentSpec("  ", True),),
        )
        with self.assertRaises(PluginError) as context:
            binding.validate()
        self.assertEqual(
            context.exception.code, PluginErrorCode.PROVIDER_CONFIGURATION_INVALID
        )

    def test_duplicate_private_argument_name_is_rejected(self) -> None:
        binding = self._spec(
            "test.n2.decode",
            "backend.n2",
            private_arguments=(
                PrivateArgumentSpec("n2_root", True),
                PrivateArgumentSpec("n2_root", False),
            ),
        )
        with self.assertRaises(PluginError) as context:
            binding.validate()
        self.assertEqual(
            context.exception.code, PluginErrorCode.PROVIDER_CONFIGURATION_INVALID
        )

    def test_empty_allowed_values_entry_is_rejected(self) -> None:
        binding = self._spec(
            "test.n2.decode",
            "backend.n2",
            private_arguments=(PrivateArgumentSpec("n2_root", True, ("a", "")),),
        )
        with self.assertRaises(PluginError) as context:
            binding.validate()
        self.assertEqual(
            context.exception.code, PluginErrorCode.PROVIDER_CONFIGURATION_INVALID
        )

    def test_duplicate_allowed_values_is_rejected(self) -> None:
        binding = self._spec(
            "test.n2.decode",
            "backend.n2",
            private_arguments=(
                PrivateArgumentSpec("n2_root", True, ("a", "a")),
            ),
        )
        with self.assertRaises(PluginError) as context:
            binding.validate()
        self.assertEqual(
            context.exception.code, PluginErrorCode.PROVIDER_CONFIGURATION_INVALID
        )

    def test_private_argument_colliding_with_artifact_pointer_is_rejected(
        self,
    ) -> None:
        binding = self._spec(
            "test.n2.decode",
            "backend.n2",
            input_slots=(
                ArtifactSlotSpec("/n2_sm", "n2Message", NGAP_MEDIA, True),
            ),
            private_arguments=(PrivateArgumentSpec("n2_sm", True),),
        )
        with self.assertRaises(PluginError) as context:
            binding.validate()
        self.assertEqual(
            context.exception.code, PluginErrorCode.PROVIDER_CONFIGURATION_INVALID
        )


class ProviderV2PrivateArgumentTests(_ProviderTestCase):
    """Host 私有（非 Artifact）参数的注入、校验与隔离。"""

    _N2_BYTES = bytes.fromhex(
        "00000400820008080f4240200f4240008b000a01f0ac101f3d263f25910086"
        "0001000088000700010000091d00"
    )

    def _invoke_n2(
        self,
        driver,
        manager,
        *,
        invocation_id: str = "inv-n2",
        private_arguments=None,
        model_arguments=None,
    ):
        store = driver.artifact_store
        assert store is not None
        store.create_invocation(invocation_id)
        store.publish_input(
            invocation_id, "n2Message", NGAP_MEDIA, self._N2_BYTES
        )
        return manager.invoke_tool(
            PROVIDER_ID,
            "test.n2.decode",
            model_arguments or {},
            invocation_id=invocation_id,
            timeout=5,
            private_arguments=private_arguments,
        )

    def test_host_private_argument_is_injected_at_top_level(self) -> None:
        driver, manager, trace, _ = self._make_driver(include_private=True)
        self.assertEqual(driver.binding_status("test.n2.decode"), "READY")
        root = N2_ROOT_VALUES[0]
        outcome = self._invoke_n2(
            driver, manager, private_arguments={"n2_root": root}
        )
        self.assertEqual(outcome.status, ToolStatus.RESULT)
        self.assertEqual(outcome.result["codecCalls"], 1)
        self.assertEqual(outcome.result["received"][0]["slot"], "n2Message")
        event = self._wait_trace(trace, "invoke_private_arguments")
        self.assertEqual(event["privateArguments"], {"n2_root": root})

    def test_missing_required_private_argument_is_rejected_before_dispatch(
        self,
    ) -> None:
        driver, manager, trace, _ = self._make_driver(include_private=True)
        with self.assertRaises(PluginError) as context:
            self._invoke_n2(driver, manager)
        self.assertEqual(
            context.exception.code, PluginErrorCode.BACKEND_ARGUMENTS_INVALID
        )
        self.assertEqual(driver.counters["invoke"], 0)
        self.assertEqual(
            [
                record
                for record in self._trace(trace)
                if record["event"] == "invoke_start"
            ],
            [],
        )

    def test_unknown_private_argument_name_is_rejected(self) -> None:
        driver, manager, _, _ = self._make_driver(include_private=True)
        with self.assertRaises(PluginError) as context:
            self._invoke_n2(
                driver,
                manager,
                private_arguments={
                    "n2_root": N2_ROOT_VALUES[0],
                    "bogus_root": "x",
                },
            )
        self.assertEqual(
            context.exception.code, PluginErrorCode.BACKEND_ARGUMENTS_INVALID
        )
        self.assertEqual(driver.counters["invoke"], 0)

    def test_disallowed_private_argument_value_is_rejected(self) -> None:
        driver, manager, _, _ = self._make_driver(include_private=True)
        with self.assertRaises(PluginError) as context:
            self._invoke_n2(
                driver,
                manager,
                private_arguments={"n2_root": "NotAClosedRootValue"},
            )
        self.assertEqual(
            context.exception.code, PluginErrorCode.BACKEND_ARGUMENTS_INVALID
        )
        self.assertEqual(driver.counters["invoke"], 0)

    def test_non_scalar_private_argument_value_is_rejected(self) -> None:
        driver, manager, _, _ = self._make_driver(include_private=True)
        with self.assertRaises(PluginError) as context:
            self._invoke_n2(
                driver,
                manager,
                private_arguments={"n2_root": {"$ref": "x"}},
            )
        self.assertEqual(
            context.exception.code, PluginErrorCode.BACKEND_ARGUMENTS_INVALID
        )
        self.assertEqual(driver.counters["invoke"], 0)

    def test_model_supplied_private_argument_is_stripped(self) -> None:
        driver, manager, trace, _ = self._make_driver(include_private=True)
        host_root = N2_ROOT_VALUES[0]
        model_root = N2_ROOT_VALUES[4]
        outcome = self._invoke_n2(
            driver,
            manager,
            private_arguments={"n2_root": host_root},
            model_arguments={"n2_root": model_root},
        )
        self.assertEqual(outcome.status, ToolStatus.RESULT)
        event = self._wait_trace(trace, "invoke_private_arguments")
        # Host 值胜出；模型自造的同名顶层参数被剥离。
        self.assertEqual(event["privateArguments"], {"n2_root": host_root})

    def test_private_arguments_rejected_for_binding_without_declaration(
        self,
    ) -> None:
        driver, manager, _, _ = self._make_driver()
        with self.assertRaises(PluginError) as context:
            manager.invoke_tool(
                PROVIDER_ID,
                "test.plain.read",
                {},
                invocation_id="inv-plain-private",
                timeout=5,
                private_arguments={"n2_root": N2_ROOT_VALUES[0]},
            )
        self.assertEqual(
            context.exception.code, PluginErrorCode.BACKEND_ARGUMENTS_INVALID
        )
        self.assertEqual(driver.counters["invoke"], 0)

    def test_private_argument_values_are_not_echoed_in_errors(self) -> None:
        driver, manager, _, _ = self._make_driver(include_private=True)
        secret = "PDUSessionResourceSecretTransfer"
        with self.assertRaises(PluginError) as context:
            self._invoke_n2(
                driver, manager, private_arguments={"n2_root": secret}
            )
        error = context.exception
        self.assertEqual(error.code, PluginErrorCode.BACKEND_ARGUMENTS_INVALID)
        self.assertNotIn(secret, json.dumps(error.details))
        self.assertNotIn(secret, str(error))


if __name__ == "__main__":
    unittest.main()