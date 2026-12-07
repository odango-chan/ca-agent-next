"""SR-007 D3: crash-safe journal tests. DURABLE_JOURNAL_FIXTURE_ONLY.

Proves the durability contract that makes UNKNOWN recovery safe:

* a record returned by ``record()``/``advance_phase()`` is already on disk;
* a fresh journal instance over the same file replays it, including phase order;
* a torn trailing record fails closed instead of being silently ignored;
* a corrupt or wrong-version record fails closed.

These are real file writes to a temporary directory; no Owner or network is
involved. SR-011 E2E stays NOT_RUN.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import os
import sys

# The SR-028 gate discovers ``tests/`` as a flat directory (not a package), so
# cross-module imports must go through the tests directory itself.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ca_agent_next.runtime import (  # noqa: E402
    FileInvocationJournal,
    InvocationJournalCode,
    InvocationJournalError,
)
from test_invocation_journal import entry  # noqa: E402


class DurableJournalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "journal" / "invocations.jsonl"

    def _journal(self) -> FileInvocationJournal:
        journal = FileInvocationJournal(self.path)
        self.addCleanup(journal.close)
        return journal

    def test_declares_itself_durable(self) -> None:
        self.assertIs(True, FileInvocationJournal(self._dir_path()).durable)

    def _dir_path(self) -> Path:
        path = Path(self.tmp.name) / "d" / "j.jsonl"
        journal = FileInvocationJournal(path)
        journal.close()
        return path

    def test_record_survives_a_fresh_instance(self) -> None:
        journal = self._journal()
        original = entry()
        journal.record(original)
        # A brand new instance reading the same file must see it: this is the
        # crash-recovery property, not just in-memory retention.
        reopened = FileInvocationJournal(self.path)
        self.addCleanup(reopened.close)
        replayed = reopened.lookup("inv-1")
        self.assertIsNotNone(replayed)
        self.assertEqual("inv-1", replayed.original_invocation_id)
        self.assertEqual("prepared", replayed.dispatch_phase)
        self.assertEqual(original.argument_digest, replayed.argument_digest)

    def test_phase_advance_is_appended_and_replayed(self) -> None:
        journal = self._journal()
        journal.record(entry())
        journal.advance_phase("inv-1", "attempted")
        reopened = FileInvocationJournal(self.path)
        self.addCleanup(reopened.close)
        self.assertEqual("attempted", reopened.lookup("inv-1").dispatch_phase)
        # The on-disk history keeps BOTH phases, proving the ordering.
        lines = [
            json.loads(line)
            for line in self.path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        self.assertEqual(["prepared", "attempted"], [l["dispatchPhase"] for l in lines])

    def test_duplicate_invocation_is_refused(self) -> None:
        journal = self._journal()
        journal.record(entry())
        with self.assertRaises(InvocationJournalError) as caught:
            journal.record(entry(argument_digest="sha256:other"))
        self.assertEqual(InvocationJournalCode.ENTRY_EXISTS, caught.exception.code)

    def test_duplicate_is_also_refused_after_reopen(self) -> None:
        journal = self._journal()
        journal.record(entry())
        journal.close()
        reopened = FileInvocationJournal(self.path)
        self.addCleanup(reopened.close)
        with self.assertRaises(InvocationJournalError) as caught:
            reopened.record(entry())
        self.assertEqual(InvocationJournalCode.ENTRY_EXISTS, caught.exception.code)

    def test_advance_of_unknown_invocation_is_refused(self) -> None:
        journal = self._journal()
        with self.assertRaises(InvocationJournalError) as caught:
            journal.advance_phase("inv-ghost", "attempted")
        self.assertEqual(InvocationJournalCode.ENTRY_NOT_FOUND, caught.exception.code)

    def test_torn_trailing_record_fails_closed(self) -> None:
        journal = self._journal()
        journal.record(entry())
        journal.close()
        # Simulate a crash mid-write: no trailing newline.
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write('{"version":1,"originalInvocationId":"inv')
        with self.assertRaises(InvocationJournalError) as caught:
            FileInvocationJournal(self.path)
        self.assertEqual(InvocationJournalCode.ENTRY_INVALID, caught.exception.code)

    def test_corrupt_record_fails_closed(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("not json\n", encoding="utf-8")
        with self.assertRaises(InvocationJournalError) as caught:
            FileInvocationJournal(self.path)
        self.assertEqual(InvocationJournalCode.ENTRY_INVALID, caught.exception.code)

    def test_wrong_version_fails_closed(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps({"version": 99, "originalInvocationId": "inv-1"}) + "\n",
            encoding="utf-8",
        )
        with self.assertRaises(InvocationJournalError) as caught:
            FileInvocationJournal(self.path)
        self.assertEqual(InvocationJournalCode.ENTRY_INVALID, caught.exception.code)

    def test_missing_required_fields_fail_closed(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps({"version": 1, "originalInvocationId": "inv-1"}) + "\n",
            encoding="utf-8",
        )
        with self.assertRaises(InvocationJournalError) as caught:
            FileInvocationJournal(self.path)
        self.assertEqual(InvocationJournalCode.ENTRY_INVALID, caught.exception.code)

    def test_journal_path_cannot_be_a_directory(self) -> None:
        directory = Path(self.tmp.name) / "as-dir"
        directory.mkdir()
        with self.assertRaises(InvocationJournalError) as caught:
            FileInvocationJournal(directory)
        self.assertEqual(
            InvocationJournalCode.CONFIGURATION_INVALID, caught.exception.code
        )

    def test_multiple_invocations_coexist(self) -> None:
        journal = self._journal()
        journal.record(entry())
        journal.record(
            entry(
                original_invocation_id="inv-2",
                node_id="mutate-2",
                transaction=__import__(
                    "ca_agent_next.runtime", fromlist=["TransactionIdentity"]
                ).TransactionIdentity(correlation_id="corr-2"),
            )
        )
        reopened = FileInvocationJournal(self.path)
        self.addCleanup(reopened.close)
        self.assertEqual("inv-1", reopened.lookup("inv-1").original_invocation_id)
        self.assertEqual("inv-2", reopened.lookup("inv-2").original_invocation_id)

    def test_rejects_non_entry_records(self) -> None:
        journal = self._journal()
        with self.assertRaises(InvocationJournalError):
            journal.record("not-an-entry")  # type: ignore[arg-type]


class DurabilityOrderingTests(unittest.TestCase):
    """The journal must be durable BEFORE the gateway dispatches."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "journal.jsonl"

    def test_gateway_order_with_a_real_durable_journal(self) -> None:
        from ca_agent_next.runtime import (
            ActionOutcome,
            ActionScope,
            ActionStatus,
            MutationGateway,
        )
        from test_mutation_gateway import (
            SCOPE,
            CountingBoundary,
            SequenceIds,
            identity,
        )

        journal = FileInvocationJournal(self.path)
        self.addCleanup(journal.close)
        seen: list[str | None] = []

        path = self.path

        class PhaseSeeingBoundary(CountingBoundary):
            def dispatch(self, request: object, scope: object) -> object:
                # Read from a FRESH instance: this proves the record was flushed
                # to disk before dispatch, not merely held in memory.
                other = FileInvocationJournal(path)
                try:
                    seen.append(other.lookup("inv-1").dispatch_phase)  # type: ignore[union-attr]
                finally:
                    other.close()
                return super().dispatch(request, scope)

        gateway = MutationGateway(
            boundary=PhaseSeeingBoundary(),
            journal=journal,
            invocation_ids=SequenceIds(),
        )
        gateway.dispatch_mutation(identity=identity(), scope=SCOPE, arguments={})
        self.assertEqual(["attempted"], seen)


if __name__ == "__main__":
    unittest.main()
