"""SR-007 D3: a crash-safe original-Invocation Journal.

``FileInvocationJournal`` is a ``durable = True`` implementation of the
:class:`~ca_agent_next.runtime.invocation_journal.InvocationJournal` port. It is
an **append-only, fsync'd JSONL log**: a record is on disk (and flushed) before
``record()``/``advance_phase()`` return, so a process crash cannot lose an
invocation that was already handed to the dispatcher.

Design constraints that follow SR-007 §5.5 and F04 §5.5:

* one file per journal, append-only — never rewrite earlier lines;
* a phase advance is a new line, not an in-place edit, so the on-disk history
  shows ``prepared`` then ``attempted`` and a reader can prove ordering;
* replay is last-write-wins per ``originalInvocationId``;
* a torn/partial trailing line (crash mid-write) is detected and **rejected**,
  not silently ignored: an unreadable journal must fail closed, because a
  journal you cannot trust cannot justify not re-sending a mutation;
* no second business database: this is a file the Host owns and points at. The
  production composition root must place it inside the Host persistence
  boundary rather than inventing a parallel store.

This module performs no dispatch and knows nothing about Capabilities.
"""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from .invocation_journal import (
    InvocationJournalCode,
    InvocationJournalEntry,
    InvocationJournalError,
    OwnerIdentity,
    OwnerScope,
    TransactionIdentity,
)

__all__ = ["FileInvocationJournal", "JOURNAL_RECORD_VERSION"]

JOURNAL_RECORD_VERSION = 1

_REQUIRED_FIELDS = (
    "originalInvocationId",
    "runId",
    "nodeId",
    "stage",
    "capabilityId",
    "callableId",
    "effect",
    "bindingDependencyId",
    "bindingStablePackageId",
    "assuranceDigest",
    "catalogGeneration",
    "scope",
    "transaction",
    "owner",
    "argumentDigest",
    "dispatchPhase",
)


def _fail(
    code: str, message: str, *, details: Mapping[str, Any] | None = None
) -> None:
    raise InvocationJournalError(code, message, details=details)


def _entry_to_record(entry: InvocationJournalEntry) -> dict[str, Any]:
    return {
        "version": JOURNAL_RECORD_VERSION,
        "originalInvocationId": entry.original_invocation_id,
        "runId": entry.run_id,
        "nodeId": entry.node_id,
        "stage": entry.stage,
        "capabilityId": entry.capability_id,
        "callableId": entry.callable_id,
        "effect": entry.effect,
        "bindingDependencyId": entry.binding_dependency_id,
        "bindingStablePackageId": entry.binding_stable_package_id,
        "assuranceDigest": entry.assurance_digest,
        "catalogGeneration": entry.catalog_generation,
        "scope": dict(entry.scope.as_mapping()),
        "transaction": dict(entry.transaction.as_mapping()),
        "owner": dict(entry.owner.as_mapping()),
        "argumentDigest": entry.argument_digest,
        "dispatchPhase": entry.dispatch_phase,
    }


def _record_to_entry(record: Mapping[str, Any], *, line: int) -> InvocationJournalEntry:
    missing = [name for name in _REQUIRED_FIELDS if name not in record]
    if missing:
        _fail(
            InvocationJournalCode.ENTRY_INVALID,
            "journal record is missing required fields",
            details={"line": line, "missing": missing},
        )
    scope = record["scope"]
    transaction = record["transaction"]
    owner = record["owner"]
    if not all(isinstance(item, Mapping) for item in (scope, transaction, owner)):
        _fail(
            InvocationJournalCode.ENTRY_INVALID,
            "journal record identity blocks must be objects",
            details={"line": line},
        )
    try:
        return InvocationJournalEntry(
            original_invocation_id=record["originalInvocationId"],
            run_id=record["runId"],
            node_id=record["nodeId"],
            stage=record["stage"],
            capability_id=record["capabilityId"],
            callable_id=record["callableId"],
            effect=record["effect"],
            binding_dependency_id=record["bindingDependencyId"],
            binding_stable_package_id=record["bindingStablePackageId"],
            assurance_digest=record["assuranceDigest"],
            catalog_generation=record["catalogGeneration"],
            scope=OwnerScope(
                supi=scope["supi"],
                psi=scope["psi"],
                session_ref=scope["sessionRef"],
                session_generation=scope["sessionGeneration"],
                sm_context_ref=scope.get("smContextRef"),
            ),
            transaction=TransactionIdentity(
                correlation_id=transaction["correlationId"],
                frame_epoch=transaction.get("frameEpoch"),
                n4_seid=transaction.get("n4Seid"),
                policy_assoc_id=transaction.get("policyAssocId"),
                release_generation=transaction.get("releaseGeneration"),
                release_txn=transaction.get("releaseTxn"),
                upf_id=transaction.get("upfId"),
            ),
            owner=OwnerIdentity(
                owner_id=owner["id"],
                instance_id=owner["instanceId"],
                build_identity=owner["buildIdentity"],
                deployment_id=owner["deploymentId"],
            ),
            argument_digest=record["argumentDigest"],
            dispatch_phase=record["dispatchPhase"],
        )
    except (KeyError, TypeError, ValueError) as exc:
        _fail(
            InvocationJournalCode.ENTRY_INVALID,
            "journal record does not describe a valid entry",
            details={"line": line, "reason": type(exc).__name__},
        )


class FileInvocationJournal:
    """Append-only, fsync'd JSONL journal. ``durable`` is True."""

    durable = True

    __slots__ = ("_lock", "_path", "_stream")

    def __init__(self, path: str | os.PathLike[str]) -> None:
        target = Path(path)
        if target.exists() and target.is_dir():
            _fail(
                InvocationJournalCode.CONFIGURATION_INVALID,
                "journal path is a directory",
                details={"path": str(target)},
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        self._path = target
        self._lock = threading.RLock()
        # Reject a pre-existing torn tail before accepting new records.
        self._replay()
        self._stream = target.open("a", encoding="utf-8", newline="\n")

    # -- port ------------------------------------------------------------

    @property
    def path(self) -> Path:
        return self._path

    def record(self, entry: InvocationJournalEntry) -> None:
        if type(entry) is not InvocationJournalEntry:
            _fail(
                InvocationJournalCode.ENTRY_INVALID,
                "journal accepts InvocationJournalEntry values only",
            )
        with self._lock:
            existing = self._replay().get(entry.original_invocation_id)
            if existing is not None:
                _fail(
                    InvocationJournalCode.ENTRY_EXISTS,
                    "original invocation ID is already journaled",
                    details={"originalInvocationId": entry.original_invocation_id},
                )
            self._append(_entry_to_record(entry))

    def lookup(self, original_invocation_id: str) -> InvocationJournalEntry | None:
        if type(original_invocation_id) is not str or not original_invocation_id:
            _fail(
                InvocationJournalCode.ENTRY_INVALID,
                "originalInvocationId must be a non-empty string",
            )
        with self._lock:
            return self._replay().get(original_invocation_id)

    def advance_phase(
        self, original_invocation_id: str, dispatch_phase: str
    ) -> InvocationJournalEntry:
        if type(original_invocation_id) is not str or not original_invocation_id:
            _fail(
                InvocationJournalCode.ENTRY_INVALID,
                "originalInvocationId must be a non-empty string",
            )
        if type(dispatch_phase) is not str or not dispatch_phase:
            _fail(
                InvocationJournalCode.ENTRY_INVALID,
                "dispatchPhase must be a non-empty string",
            )
        with self._lock:
            entries = self._replay()
            current = entries.get(original_invocation_id)
            if current is None:
                _fail(
                    InvocationJournalCode.ENTRY_NOT_FOUND,
                    "no journal entry to advance",
                    details={"originalInvocationId": original_invocation_id},
                )
            advanced = replace(current, dispatch_phase=dispatch_phase)
            self._append(_entry_to_record(advanced))
            return advanced

    def require(self, original_invocation_id: str) -> InvocationJournalEntry:
        entry = self.lookup(original_invocation_id)
        if entry is None:
            _fail(
                InvocationJournalCode.ENTRY_NOT_FOUND,
                "no journal entry for this original invocation",
                details={"originalInvocationId": original_invocation_id},
            )
        return entry

    def close(self) -> None:
        with self._lock:
            if not self._stream.closed:
                self._stream.flush()
                os.fsync(self._stream.fileno())
                self._stream.close()

    # -- internals -------------------------------------------------------

    def _append(self, record: Mapping[str, Any]) -> None:
        line = json.dumps(
            dict(record),
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        try:
            self._stream.write(line + "\n")
            self._stream.flush()
            # The durability point: a returned record is on stable storage.
            os.fsync(self._stream.fileno())
        except OSError as exc:
            _fail(
                InvocationJournalCode.CONFIGURATION_INVALID,
                "journal write could not be made durable",
                details={"reason": type(exc).__name__},
            )

    def _replay(self) -> dict[str, InvocationJournalEntry]:
        """Read the whole log; last write wins. A torn tail fails closed."""
        if not self._path.exists():
            return {}
        try:
            raw = self._path.read_bytes()
        except OSError as exc:
            _fail(
                InvocationJournalCode.CONFIGURATION_INVALID,
                "journal could not be read",
                details={"reason": type(exc).__name__},
            )
        if raw and not raw.endswith(b"\n"):
            # A crash mid-write leaves a partial line. Refusing is the only
            # honest option: a journal we cannot fully trust cannot justify
            # "do not re-send this mutation".
            _fail(
                InvocationJournalCode.ENTRY_INVALID,
                "journal ends with a torn record; refusing to trust it",
                details={"path": str(self._path)},
            )
        entries: dict[str, InvocationJournalEntry] = {}
        for index, chunk in enumerate(raw.splitlines(), start=1):
            if not chunk.strip():
                continue
            try:
                record = json.loads(chunk.decode("utf-8"))
            except (ValueError, UnicodeError) as exc:
                _fail(
                    InvocationJournalCode.ENTRY_INVALID,
                    "journal contains an undecodable record",
                    details={"line": index, "reason": type(exc).__name__},
                )
            if not isinstance(record, Mapping):
                _fail(
                    InvocationJournalCode.ENTRY_INVALID,
                    "journal record must be an object",
                    details={"line": index},
                )
            if record.get("version") != JOURNAL_RECORD_VERSION:
                _fail(
                    InvocationJournalCode.ENTRY_INVALID,
                    "journal record has an unsupported version",
                    details={"line": index, "version": str(record.get("version"))},
                )
            entry = _record_to_entry(record, line=index)
            entries[entry.original_invocation_id] = entry
        return entries
