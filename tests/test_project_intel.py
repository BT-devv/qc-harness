"""Offline acceptance for Project Intelligence. Synthetic Chat DB built with the real qc_harness.sync schema; no gws."""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from qc_harness.chat_access import ChatAccess
from qc_harness.context import project_intel as pi
from qc_harness.qc_team.conclusions import Finding, as_expected
from qc_harness.qc_team.routing import AdaptiveRun, route
from qc_harness.sync import connect, record_run_history, save_space

NOW = datetime(2026, 10, 29, 9, 0, tzinfo=timezone.utc)
RA, RX, LA = 'spaces/ALPHAA', 'spaces/ALPHAX', 'spaces/LAMA'
SOURCES = '''projects:
  ALPHA:
    jira_key: "ALPHA"
    spaces:
      - "spaces/ALPHAA"
      - "spaces/ALPHAX"
  GAMMA:
    jira_key: "GMX"
    spaces:
      - "spaces/LAMA"
  EMPTY:
    jira_key: "DLT"
    spaces: []
'''


def at(minutes):
    return (NOW - timedelta(minutes=minutes)).isoformat().replace('+00:00', 'Z')


def msg(space, mid, text, minutes_ago, sender='users/dev', thread=None, **extra):
    return {'name': f'{space}/messages/{mid}', 'createTime': at(minutes_ago), 'text': text,
            'sender': {'name': sender, 'type': 'HUMAN'}, 'thread': {'name': f'{space}/threads/{thread or mid}'}, **extra}


class ProjectIntelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.chat_db = self.tmp / 'chat.sqlite3'
        self.sources = self.tmp / 'project-sources.yaml'
        self.sources.write_text(SOURCES)
        self.access = ChatAccess(read_spaces=frozenset({RA, LA}))  # ALPHAX mapped but NOT approved
        self.store = pi.IntelStore(self.tmp / 'intel.sqlite3')
        self.db = connect(self.chat_db)
        self.put(RA, [])
        self.put(LA, [])
        self.put(RX, [msg(RX, 'secret', 'Chốt: dữ liệu space chưa duyệt ALPHA-1', 30)])
        self.run_history(succeeded=3, failed=0)

    def tearDown(self):
        self.db.close()

    def put(self, space, messages, watermark=NOW):
        save_space(self.db, space, messages, watermark.isoformat(), watermark.isoformat(), 'ALL')

    def run_history(self, succeeded, failed, minutes_ago=5):
        record_run_history(self.db, {'started_at': at(minutes_ago), 'finished_at': at(minutes_ago), 'status':
                                     'COMPLETE' if not failed else 'PARTIAL', 'spaces': succeeded + failed,
                                     'succeeded': succeeded, 'failed': failed, 'errors': {'AUTH': failed} if failed else {}})

    def analyze(self, project='ALPHA', requirements=()):
        return pi.analyze(project, self.store, self.chat_db, self.access, self.sources, requirements, now=NOW)

    def fresh(self, project='ALPHA', now=NOW):
        readable, _ = pi.project_spaces(project, self.access, self.sources)
        return pi.freshness(readable, self.chat_db, now=now)

    def items(self, project='ALPHA', **kw):
        return self.store.items(project, **kw)

    # 1
    def test_proposal_is_not_confirmed(self):
        self.put(RA, [msg(RA, 'd1', 'Chốt: giảm 10% cho member hạng vàng ALPHA-10', 60, sender='users/po'),
                      msg(RA, 'd1r', 'ok chốt', 50, sender='users/po', thread='d1')])  # self-confirmation
        self.analyze()
        decision = self.items(types=('BUSINESS_DECISION',))[0]
        self.assertEqual((decision['status'], decision['verification']), ('PROPOSED', 'UNVERIFIED'))
        self.put(RA, [msg(RA, 'd1r2', 'Không đồng ý, chưa chốt', 40, sender='users/ba', thread='d1')])
        self.analyze()
        self.assertEqual(self.items(types=('BUSINESS_DECISION',))[0]['status'], 'DISPUTED')

    # 2
    def test_newer_confirmed_decision_supersedes_older(self):
        self.put(RA, [msg(RA, 'old', 'Thống nhất: phí ship 20k ALPHA-20', 300, sender='users/po'),
                      msg(RA, 'oldok', 'Đồng ý', 290, sender='users/lead', thread='old'),
                      msg(RA, 'new', 'Quyết định mới: phí ship 30k ALPHA-20', 100, sender='users/po'),
                      msg(RA, 'newok', 'Xác nhận', 90, sender='users/lead', thread='new'),
                      msg(RA, 'prop', 'Đề xuất quyết định: phí ship 0đ ALPHA-20', 10, sender='users/sale')])
        self.analyze()
        rows = {r['message_name'].rsplit('/', 1)[1]: r for r in self.items(types=('BUSINESS_DECISION',))}
        self.assertEqual(rows['old']['status'], 'SUPERSEDED')
        self.assertEqual(rows['old']['superseded_by'], rows['new']['item_id'])
        self.assertEqual(rows['new']['status'], 'CONFIRMED')  # newer PROPOSED does not supersede it
        self.assertEqual(rows['new']['evidence_refs'], [f'{RA}/messages/newok'])
        self.assertEqual(rows['prop']['status'], 'PROPOSED')

    # 3
    def test_frs_conflict_creates_record_without_override(self):
        frs = Finding('FRS-BR12', 'BR-12: điểm tích theo 1%', 'VERIFIED_REQUIREMENT', 'REQUIREMENT',
                      'Requirement/FRS.md:120-128', NOW.isoformat(), sha256='b' * 64, approval_status='APPROVED',
                      tags=('BR-12',))
        self.put(RA, [msg(RA, 'c1', 'Từ nay đổi rule BR-12 thành tích 2%', 30, sender='users/sale')])
        self.assertEqual(self.analyze(requirements=[frs])['conflicts'], 1)
        conflict = self.store.conflicts('ALPHA')[0]
        self.assertEqual((conflict['status'], conflict['source_locator'], conflict['chat_status']),
                         ('OPEN', 'Requirement/FRS.md:120-128', 'PROPOSED'))
        self.assertIs(as_expected(frs), frs)  # documented expected behaviour stays the oracle
        snap = pi.build_snapshot('ALPHA', self.store, self.fresh(), now=NOW)
        self.assertEqual(snap['conflicts'][0]['topic'], 'BR-12')

    # 4
    def test_fix_notice_links_to_bug_retest(self):
        self.put(RA, [msg(RA, 'f1', 'ALPHA-1504 đã fix trên nhánh develop, nhờ QC retest', 20),
                      msg(RA, 'f2', 'ALPHA-999 đã fix', 15)])
        self.analyze()
        ctx = pi.task_context('ALPHA', 'BUG_RETEST', self.store, self.fresh(), jira_keys=('ALPHA-1504',))
        self.assertTrue(ctx['facts']['fix_notice_found'])
        self.assertTrue(all('ALPHA-1504' in f.tags for f in ctx['findings']))
        self.assertTrue(all(f.label == 'HYPOTHESIS' and f.source_kind == 'CHAT' for f in ctx['findings']))
        run = AdaptiveRun.start(route('ALPHA-1504', 'ALPHA', 'retest bug', {'bug_key': 'ALPHA-1504'}))
        run.complete('load_bug_context', ctx['facts'], ctx['findings'])
        self.assertTrue(run.facts['fix_notice_found'])
        self.assertNotIn('fix_build_confirmed', run.facts)  # a chat notice is not a confirmed build

    # 5
    def test_deploy_notice_creates_qc_attention_and_smoke_priority(self):
        self.put(RA, [msg(RA, 'dp', 'Đã deploy STG bản 1.4.2 gồm ALPHA-31, ALPHA-32', 25)])
        self.analyze()
        snap = pi.build_snapshot('ALPHA', self.store, self.fresh(), now=NOW)
        self.assertEqual(snap['qc_attention'][0]['action'], 'smoke/regression on deployed scope')
        self.assertEqual(snap['qc_attention'][0]['refs'], ['ALPHA-31', 'ALPHA-32'])
        ctx = pi.task_context('ALPHA', 'SMOKE_TEST', self.store, self.fresh())
        self.assertEqual(set(ctx['priorities']), {'ALPHA-31', 'ALPHA-32'})

    # 6
    def test_project_isolation(self):
        self.put(RA, [msg(RA, 'r1', 'Chốt rule ALPHA-5', 20)])
        self.put(LA, [msg(LA, 'l1', 'Khách hàng báo lỗi voucher GMX-7', 20)])
        self.analyze('ALPHA')
        self.analyze('GAMMA')
        self.assertTrue(all(i['space'] == LA for i in self.items('GAMMA')))
        self.assertTrue(all(i['space'] == RA for i in self.items('ALPHA')))
        self.assertNotIn(RA, pi.project_spaces('GAMMA', self.access, self.sources)[0])
        with self.assertRaises(PermissionError):
            pi.thread('GAMMA', f'{RA}/threads/r1', access=self.access, sources_path=self.sources)

    # 7
    def test_local_query_never_calls_gws(self):
        self.put(RA, [msg(RA, 'q1', 'ALPHA-40 đã fix', 20)])
        with mock.patch('subprocess.run', side_effect=AssertionError('gws must not run')), \
                mock.patch('qc_harness.google_chat.GoogleChat._call_once', side_effect=AssertionError('no live Chat')):
            self.assertFalse(self.analyze()['gws_called'])
            pi.build_snapshot('ALPHA', self.store, self.fresh(), now=NOW)
            pi.task_context('ALPHA', 'BUG_RETEST', self.store, self.fresh(), jira_keys=('ALPHA-40',))

    # 8
    def test_new_session_reads_persisted_snapshot(self):
        self.put(RA, [msg(RA, 's1', 'Đã deploy DEV ALPHA-50', 20)])
        self.analyze()
        snap = pi.build_snapshot('ALPHA', self.store, self.fresh(), now=NOW)
        fresh_session = pi.IntelStore(self.tmp / 'intel.sqlite3')
        self.assertEqual(fresh_session.latest_snapshot('ALPHA'), snap)
        self.assertIsNone(fresh_session.latest_snapshot('GAMMA'))

    # 9
    def test_partial_failed_and_stale_freshness_are_explicit(self):
        self.assertEqual(self.fresh()['status'], 'FRESH')
        self.assertEqual(self.fresh(now=NOW + timedelta(hours=5))['status'], 'STALE')
        self.run_history(succeeded=2, failed=1, minutes_ago=1)
        self.assertEqual(self.fresh()['status'], 'PARTIAL')
        self.run_history(succeeded=0, failed=3, minutes_ago=0)
        fresh = self.fresh()
        self.assertEqual((fresh['status'], fresh['last_run_errors']), ('FAILED', {'AUTH': 3}))
        snap = pi.build_snapshot('ALPHA', self.store, fresh, now=NOW)
        self.assertIn('Context freshness is FAILED', snap['notice'])
        ctx = pi.task_context('ALPHA', 'FEATURE_TEST', self.store, fresh)
        self.assertTrue(ctx['questions'][0].startswith('Q-CHAT-FRESHNESS: Chat context is FAILED'))

    # 10
    def test_no_chat_evidence_no_decision(self):
        self.put(RA, [msg(RA, 'n1', 'Chào buổi sáng mọi người', 20)])
        self.analyze()
        snap = pi.build_snapshot('ALPHA', self.store, self.fresh(), now=NOW)
        self.assertEqual(snap['confirmed_decisions'], [])
        self.assertEqual(pi.task_context('ALPHA', 'ISSUE_TRIAGE', self.store, self.fresh())['findings'], [])
        empty = pi.freshness(pi.project_spaces('EMPTY', self.access, self.sources)[0], self.chat_db, now=NOW)
        self.assertEqual(empty['status'], 'NO_ACCESS')
        self.assertEqual(pi.task_context('EMPTY', 'BUG_RETEST', self.store, empty)['status'], 'NO_ACCESS')
        self.assertEqual(pi.task_context('ALPHA', 'SMOKE_TEST', self.store, self.fresh(), skip_reason='no chat needed')['status'],
                         'SKIPPED')

    # 11
    def test_unapproved_space_never_read(self):
        report = self.analyze()
        self.assertEqual(report['spaces_not_authorized'], [RX])
        self.assertFalse(any(i['space'] == RX for i in self.items()))
        with self.assertRaises(PermissionError):
            pi.thread('ALPHA', f'{RX}/threads/secret', access=self.access, sources_path=self.sources)

    # 12
    def test_repeat_analysis_and_edits_do_not_duplicate(self):
        self.put(RA, [msg(RA, 'e1', 'ALPHA-60 đã fix', 20)])
        first = self.analyze()
        again = self.analyze()
        self.assertEqual((again['added'], again['updated'], again['unchanged']), (0, 0, first['items']))
        self.put(RA, [msg(RA, 'e1', 'ALPHA-60 đã fix, đã deploy STG', 20, lastUpdateTime=at(5))])  # edited message
        edited = self.analyze()
        self.assertEqual((edited['added'], edited['updated']), (1, 1))  # new DEPLOYMENT item, fix item updated
        self.assertEqual(len(self.items()), 2)
        self.put(RA, [msg(RA, 'e1', 'x', 20, deleteTime=at(1))])
        self.assertEqual(self.analyze()['removed'], 2)  # deleted message: its context is withdrawn
        self.assertEqual(self.items(), [])

    def test_open_question_and_excerpt_redaction(self):
        self.put(RA, [msg(RA, 'q', 'Màn hình đổi trả có cần duyệt không?', 30),
                      msg(RA, 'k', 'Token: Bearer abcdefghijklmnopqrstuvwxyz0123 chốt luôn ALPHA-70', 25)])
        self.analyze()
        q = self.items(types=('OPEN_QUESTION',))[0]
        self.assertEqual(q['status'], 'OPEN')
        self.assertIn('[REDACTED_TOKEN]', self.items(types=('BUSINESS_DECISION',))[0]['excerpt'])


if __name__ == '__main__':
    unittest.main()


@unittest.skip("needs a live deployment")
class PermissionScopeTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[1]

    def test_repo_claude_permissions_stay_narrow(self):
        import json
        settings = json.loads((self.ROOT / '.claude/settings.json').read_text())
        allow = settings['permissions']['allow']
        self.assertNotIn('defaultMode', settings['permissions'])
        for rule in allow:
            self.assertNotRegex(rule, r'^Bash\((gws|python3|\.venv/bin/python3) ?\*?\)$')
            self.assertNotIn('gws', rule)
        self.assertNotIn('bypassPermissions', json.dumps(settings))

    def test_context_script_is_read_only_subset(self):
        # Static check: the offline suite blocks subprocesses (tests/__init__.py hermetic hook).
        script = (self.ROOT / 'scripts/pam-context.sh').read_text()
        allowed = script.split('case "${1:-}" in', 1)[1].split(')', 1)[0].strip()
        self.assertEqual(allowed.split('|'), ['snapshot', 'query', 'freshness', 'thread', 'coverage'])
        self.assertNotIn('gws', script.split('\n', 2)[2])
