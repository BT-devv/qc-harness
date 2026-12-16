"""Automated tests for historical backfill resumption and batching."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from qc_harness.google_chat import Page, ChatError
from qc_harness.sync import connect, save_space, save_backfill_batch, run_backfill


class BackfillTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = connect(Path(self.tmp.name) / "test.sqlite3")
        self.space = "spaces/test"
        # Seed an existing message and checkpoint
        save_space(
            self.db, self.space,
            [{'name': f"{self.space}/messages/m1", 'createTime': '2026-10-10T10:00:00Z', 'text': 'recent'}],
            '2026-10-13T12:00:00Z', '2026-10-13T12:00:00Z'
        )

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_backfill_resumes_from_oldest_timestamp_and_preserves_watermark(self):
        chat = Mock()
        # Older message before 2026-10-10T10:00:00Z
        older_msg = {'name': f"{self.space}/messages/m0", 'createTime': '2026-10-01T08:00:00Z', 'text': 'older'}
        chat.message_pages.return_value = [Page([older_msg])]

        options = dict(workers=1)
        report = run_backfill(self.db, chat, options, target_space=self.space, max_batches=1)

        self.assertEqual(report["succeeded"], 1)
        self.assertEqual(report["added"], 1)

        # Verify query was called with before equal to the oldest known message
        self.assertEqual(chat.message_pages.call_args.kwargs["before"], "2026-10-10T10:00:00Z")

        # Verify the original forward watermark was NOT altered by backfill
        cp = self.db.execute("SELECT watermark FROM checkpoints WHERE space=?", (self.space,)).fetchone()
        self.assertEqual(cp[0], "2026-10-13T12:00:00Z")

        # Verify older message was saved
        row = self.db.execute("SELECT count(*) FROM messages WHERE name=?", (older_msg['name'],)).fetchone()
        self.assertEqual(row[0], 1)

    def test_backfill_marks_coverage_all_when_exhausted(self):
        chat = Mock()
        # Empty page indicates no older messages left
        chat.message_pages.return_value = [Page([])]

        options = dict(workers=1)
        report = run_backfill(self.db, chat, options, target_space=self.space, max_batches=1)

        self.assertIn(self.space, report["completed_spaces"])
        cov = self.db.execute("SELECT scope FROM coverage WHERE space=?", (self.space,)).fetchone()
        self.assertEqual(cov[0], "ALL")


if __name__ == "__main__":
    unittest.main()
