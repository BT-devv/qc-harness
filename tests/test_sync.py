import sqlite3
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone
from qc_harness.google_chat import ChatError, Page, GoogleChat, Policy
from qc_harness.sync import connect, save_space, run
from unittest.mock import Mock
import json
import subprocess


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = connect(Path(self.tmp.name) / 'db')
        self.msg = {'name': 'spaces/a/messages/m', 'createTime': '2026-10-13T01:00:00Z', 'text': 'private'}

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_idempotent_and_edit(self):
        self.assertEqual(save_space(self.db, 'spaces/a', [self.msg], '2026-10-13T02:00:00+00:00', '2026-10-13T02:00:00+00:00'), (1, 0))
        self.assertEqual(save_space(self.db, 'spaces/a', [self.msg], '2026-10-13T03:00:00+00:00', '2026-10-13T02:00:00+00:00'), (0, 0))
        self.assertEqual(save_space(self.db, 'spaces/a', [dict(self.msg, text='edited')], 'later', 'earlier'), (0, 1))
        self.assertEqual(self.db.execute('select count(*) from messages').fetchone()[0], 1)

    def test_invalid_batch_rolls_back_checkpoint_and_messages(self):
        with self.assertRaises(ChatError):
            save_space(self.db, 'spaces/a', [self.msg, {'name':'spaces/b/messages/x'}], 'now', 'now')
        self.assertEqual(self.db.execute('select count(*) from checkpoints').fetchone()[0], 0)
        self.assertEqual(self.db.execute('select count(*) from messages').fetchone()[0], 0)

    def test_failed_space_has_no_checkpoint(self):
        chat = Mock()
        chat.space_pages.return_value = [Page([{'name':'spaces/a'}])]
        def fail(*args, **kwargs):
            yield Page([self.msg], 'next')
            raise ChatError('AUTH')
        chat.message_pages.side_effect = fail
        result = run(self.db, chat, dict(history_days=30, overlap_minutes=60, reconcile_hours=24, workers=1), datetime(2026,10,13,2,tzinfo=timezone.utc))
        self.assertEqual(result['failed'], 1)
        self.assertEqual(result['checkpoint_count'], 0)
        self.assertEqual(result['stored_messages'], 0)

    def test_retry_then_success(self):
        runner = Mock(side_effect=[subprocess.CompletedProcess([],1,json.dumps({'error':{'code':429}}),''), subprocess.CompletedProcess([],0,'{}','')])
        sleep = Mock()
        self.assertEqual(len(list(GoogleChat(Policy(allow_space_inventory=True),runner,sleep).space_pages())),1)
        self.assertEqual(sleep.call_count,1)

    def test_all_spaces_requires_explicit_true(self):
        runner = Mock(return_value=subprocess.CompletedProcess([],0,'{}',''))
        list(GoogleChat(Policy(allow_all_spaces=True),runner).message_pages('spaces/new'))
        self.assertEqual(runner.call_count,1)

    def test_timestamp_injection_blocked(self):
        runner=Mock()
        with self.assertRaisesRegex(ChatError,'INVALID_TIMESTAMP'):
            list(GoogleChat(Policy(allow_all_spaces=True),runner).message_pages('spaces/a',after='" OR TRUE'))
        runner.assert_not_called()

    def test_incremental_overlap(self):
        save_space(self.db,'spaces/a',[self.msg],'2026-10-13T02:00:00+00:00','2026-10-13T02:00:00+00:00')
        chat=Mock(); chat.space_pages.return_value=[Page([{'name':'spaces/a'}])]; chat.message_pages.return_value=[Page([])]
        run(self.db,chat,dict(history_days=30,overlap_minutes=60,reconcile_hours=24,workers=1),datetime(2026,10,13,3,tzinfo=timezone.utc))
        self.assertEqual(chat.message_pages.call_args.kwargs['after'],'2026-10-13T01:00:00+00:00')

    def test_reconcile_after_outage_starts_from_watermark(self):
        save_space(self.db,'spaces/a',[self.msg],'2026-10-13T02:00:00+00:00','2026-10-13T02:00:00+00:00')
        chat=Mock(); chat.space_pages.return_value=[Page([{'name':'spaces/a'}])]; chat.message_pages.return_value=[Page([])]
        run(self.db,chat,dict(history_days=None,overlap_minutes=60,reconcile_hours=24,workers=1),datetime(2026,10,18,2,tzinfo=timezone.utc))
        self.assertEqual(chat.message_pages.call_args.kwargs['after'],'2026-10-13T01:00:00+00:00')

    def test_reconcile_keeps_bounded_window_when_watermark_is_recent(self):
        save_space(self.db,'spaces/a',[self.msg],'2026-10-14T02:30:00+00:00','2026-10-13T02:00:00+00:00')
        chat=Mock(); chat.space_pages.return_value=[Page([{'name':'spaces/a'}])]; chat.message_pages.return_value=[Page([])]
        run(self.db,chat,dict(history_days=None,overlap_minutes=60,reconcile_hours=24,workers=1),datetime(2026,10,14,3,tzinfo=timezone.utc))
        self.assertEqual(chat.message_pages.call_args.kwargs['after'],'2026-10-13T03:00:00+00:00')

if __name__=='__main__': unittest.main()
