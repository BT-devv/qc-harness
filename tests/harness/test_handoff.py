"""`pam task` keeps the ledger and the detailed handoff together, across failures, retries and projects."""
import json
from contextlib import redirect_stdout
from io import StringIO
from unittest import mock

from qc_harness.execution import __main__ as execution_cli
from qc_harness.harness import cli, service
from qc_harness.memory import MemoryStoreError
from qc_harness.state import StateError, TaskStateStore

from tests.harness.test_harness_flow import Base

BOTH = frozenset({'ALPHA', 'BETA_POS'})


class HandoffBase(Base):
    def setUp(self):
        super().setUp()
        self.states = TaskStateStore('ALPHA')
        self.closing_run = self.run_record()

    def reconcile(self, project=''):
        return service.reconcile(project, store=self.store)


class OpenTests(HandoffBase):
    def test_open_records_both_sides(self):
        result = self.open()
        self.assertEqual((result['status'], result['handoff']['status'], result['handoff']['version']), ('OPEN', 'CREATED', 1))
        state = self.states.load('ALPHA-100')
        self.assertEqual((state['objective'], state['updated_by'], state['ledger']), ('Retest lỗi hoàn xu', 'agent:a', True))
        self.assertEqual(state['next_actions'], result['handoff']['next_actions'])
        self.assertEqual(result['handoff']['path'], str(self.states.root / 'tasks' / 'ALPHA-100'))
        self.assertEqual(self.store.task('ALPHA-100')['routing']['handoff'], 'CREATED')
        self.assertEqual(self.reconcile('ALPHA')['status'], 'OK')

    def test_many_open_tasks_in_one_project(self):
        for n in (100, 101, 102):
            self.assertEqual(self.open(task_id=f'ALPHA-{n}', inputs={'bug_key': f'ALPHA-{n}'})['handoff']['status'], 'CREATED')
        self.assertEqual([t['task_id'] for t in self.states.list_tasks()], ['ALPHA-100', 'ALPHA-101', 'ALPHA-102'])
        self.assertEqual(self.reconcile('ALPHA')['status'], 'OK')

    def test_state_failure_leaves_the_ledger_untouched(self):
        with mock.patch.object(TaskStateStore, 'create_task', side_effect=StateError('LOCK_HELD: x')):
            result = self.open()
        self.assertEqual((result['status'], result['reason']), ('BLOCKED', 'LOCK_HELD'))
        self.assertEqual(self.store.stats()['tasks'], 0)

    def test_ledger_failure_then_retry_finishes_the_open(self):
        with mock.patch.object(self.store, 'open_task', side_effect=MemoryStoreError('DB_BUSY')):
            result = self.open()
        self.assertEqual((result['status'], result['reason'], result['handoff']['status']), ('BLOCKED', 'DB_BUSY', 'CREATED'))
        self.assertEqual([(d['kind'], d['task_id']) for d in self.reconcile()['drift']], [('STATE_WITHOUT_LEDGER', 'ALPHA-100')])
        again = self.open()
        self.assertEqual((again['status'], again['handoff']['status'], again['handoff']['version']), ('OPEN', 'RESUMED', 1))
        self.assertEqual(self.reconcile()['status'], 'OK')

    def test_a_task_already_in_the_ledger_is_refused_and_state_stays(self):
        self.open()
        self.states.update('ALPHA-100', 1, 'agent:a', status='IN_PROGRESS')
        result = self.open()
        self.assertEqual((result['status'], result['reason']), ('BLOCKED', 'TASK_EXISTS'))
        self.assertEqual(self.states.load('ALPHA-100')['version'], 2)

    def test_task_of_another_project_is_refused_on_both_sides(self):
        result = self.open(task_id='GMX-1', inputs={'bug_key': 'GMX-1'})
        self.assertEqual((result['status'], result['reason']), ('BLOCKED', 'TASK_OUTSIDE_PROJECT'))
        self.assertEqual(self.store.stats()['tasks'], 0)

    def test_project_without_task_state_opens_as_before(self):
        # Du an lam vi du o day phai la du an CHUA bat task state. GAMMA tung dong vai do, nhung
        # da bat 2026-11-05 — doi sang DELTA. Khi rollout tiep thi doi tiep, dung bo test.
        result = self.open(project='DELTA', task_id='DLT-1', inputs={'bug_key': 'DLT-1'})
        self.assertEqual((result['status'], result['handoff']), ('OPEN', {'status': 'NOT_ENABLED'}))
        closed = self.close('DLT-1', outcome='BLOCKED')
        self.assertEqual((closed['status'], closed['handoff']), ('CLOSED', {'status': 'NOT_ENABLED'}))

    def test_project_missing_from_context_opens_as_before(self):
        self.assertIsNone(service._state_store('OMEGA'))


class ResumeTests(HandoffBase):
    """A task recorded before the harness, as ALPHA-1505 is in the real store."""

    def setUp(self):
        super().setUp()
        self.states.create('ALPHA-100', 'retest from the pilot', 'claude:old')
        self.states.update('ALPHA-100', 1, 'claude:old', status='IN_PROGRESS', append={'next_actions': ['continue']})
        self.state_bytes = (self.states.root / 'state.json').read_bytes()

    def test_opening_adopts_it_without_writing_state(self):
        result = self.open()
        self.assertEqual((result['status'], result['handoff']['status'], result['handoff']['version']), ('OPEN', 'RESUMED', 2))
        self.assertEqual(result['handoff']['next_actions'], ['continue'])
        self.assertEqual((self.states.root / 'state.json').read_bytes(), self.state_bytes)
        self.assertFalse((self.states.root / 'tasks').exists())

    def test_it_closes_in_place(self):
        self.open()
        self.satisfy_phases()
        closed = self.close(evidence=[self.closing_run])
        self.assertEqual((closed['status'], closed['handoff']['status'], closed['handoff']['version']), ('CLOSED', 'CLOSED', 3))
        self.assertEqual(json.loads((self.states.root / 'state.json').read_text())['closure']['outcome'], 'FIXED')
        self.assertEqual(self.reconcile()['status'], 'OK')

    def test_a_task_ended_earlier_cannot_be_reopened(self):
        self.states.close('ALPHA-100', 2, 'claude:old', 'DONE', 'FIXED')
        result = self.open()
        self.assertEqual((result['status'], result['reason']), ('BLOCKED', 'TASK_ALREADY_CLOSED'))
        self.assertEqual(self.store.stats()['tasks'], 0)


class CloseTests(HandoffBase):
    def setUp(self):
        super().setUp()
        self.open()
        # Cổng phase bắt buộc: một verdict không được đóng khi phase chưa chạy.
        self.satisfy_phases()

    def test_close_ends_both_sides_with_the_same_outcome(self):
        closed = self.close(evidence=[self.closing_run], summary='refund works')
        self.assertEqual((closed['status'], closed['handoff']['status'], closed['handoff']['state_status']), ('CLOSED', 'CLOSED', 'DONE'))
        state, task = self.states.load('ALPHA-100'), self.store.task('ALPHA-100')
        self.assertEqual((task['status'], task['outcome']), ('COMPLETED', 'FIXED'))
        self.assertEqual((state['status'], state['closure']['outcome'], state['closure']['summary']), ('DONE', 'FIXED', 'refund works'))
        self.assertEqual(state['closure']['evidence'], closed['verification']['evidence'])
        self.assertEqual(self.reconcile()['status'], 'OK')

    def test_blocked_outcome_maps_to_blocked(self):
        self.assertEqual(self.close(outcome='BLOCKED')['handoff']['state_status'], 'BLOCKED')
        self.assertEqual(self.store.task('ALPHA-100')['status'], 'BLOCKED')
        self.assertEqual(self.reconcile()['status'], 'OK')

    def test_a_refused_conclusion_changes_nothing(self):
        result = self.close(outcome='FIXED')
        self.assertEqual((result['status'], result['reason']), ('BLOCKED', 'CONCLUSION_NOT_SUPPORTED'))
        state = self.states.load('ALPHA-100')
        self.assertEqual((state['version'], state.get('closure')), (1, None))
        self.assertEqual(self.store.task('ALPHA-100')['status'], 'OPEN')

    def test_stale_expected_version_leaves_the_ledger_open(self):
        self.states.update('ALPHA-100', 1, 'codex:b', append={'completed_steps': ['newer work']})
        result = self.close(evidence=[self.closing_run], expected_version=1)
        self.assertEqual((result['status'], result['reason']), ('BLOCKED', 'STATE_CONFLICT'))
        self.assertEqual(self.store.task('ALPHA-100')['status'], 'OPEN')
        self.assertEqual(self.close(evidence=[self.closing_run], expected_version=2)['status'], 'CLOSED')

    def test_writer_racing_the_close_is_not_lost(self):
        real_load, raced = TaskStateStore.load, []

        def load(store, task_id):
            state = real_load(store, task_id)
            if not raced:  # another agent writes between the close reading the version and writing
                raced.append(True)
                store.update(task_id, state['version'], 'codex:b', append={'completed_steps': ['raced']})
            return state

        with mock.patch.object(TaskStateStore, 'load', load):
            result = self.close(evidence=[self.closing_run])
        self.assertEqual((result['status'], result['reason']), ('BLOCKED', 'STATE_CONFLICT'))
        self.assertEqual([c['step'] for c in self.states.load('ALPHA-100')['completed_steps']], ['raced'])
        self.assertEqual(self.close(evidence=[self.closing_run])['status'], 'CLOSED')

    def test_ledger_failure_then_retry_finishes_the_close(self):
        with mock.patch.object(self.store, 'close_task', side_effect=MemoryStoreError('DB_BUSY')):
            with self.assertRaises(MemoryStoreError):
                self.close(evidence=[self.closing_run])
        self.assertEqual(self.states.load('ALPHA-100')['status'], 'DONE')
        self.assertEqual([d['kind'] for d in self.reconcile()['drift']], ['STATUS_MISMATCH'])
        again = self.close(evidence=[self.closing_run])
        self.assertEqual((again['status'], again['handoff']['status']), ('CLOSED', 'ALREADY_CLOSED'))
        self.assertEqual(self.states.load('ALPHA-100')['version'], 2)
        self.assertEqual(self.reconcile()['status'], 'OK')

    def test_retry_with_another_outcome_is_refused(self):
        with mock.patch.object(self.store, 'close_task', side_effect=MemoryStoreError('DB_BUSY')):
            with self.assertRaises(MemoryStoreError):
                self.close(evidence=[self.closing_run])
        result = self.close(outcome='BLOCKED')
        self.assertEqual((result['status'], result['reason']), ('BLOCKED', 'CLOSE_MISMATCH'))
        self.assertEqual(self.store.task('ALPHA-100')['status'], 'OPEN')

    def test_ledger_task_without_state_still_closes(self):
        self.store.open_task('ALPHA-7', 'ALPHA', 'BUG_RETEST', 'older', '', 'agent:a', {})
        result = self.close('ALPHA-7', outcome='BLOCKED')
        self.assertEqual((result['status'], result['handoff']), ('CLOSED', {'status': 'NOT_TRACKED'}))


class ReportTests(HandoffBase):
    def test_show_joins_ledger_and_handoff(self):
        self.open()
        self.states.update('ALPHA-100', 1, 'codex:b', status='IN_PROGRESS', append={'open_questions': ['which env?']})
        shown = service.show_task('ALPHA-100', self.store)
        self.assertEqual((shown['status'], shown['handoff']['state_status'], shown['handoff']['version']), ('OPEN', 'IN_PROGRESS', 2))
        self.assertEqual((shown['handoff']['open_questions'], shown['drift']), (['which env?'], []))

    def test_show_reports_drift(self):
        self.open()
        self.satisfy_phases()
        with mock.patch.object(self.store, 'close_task', side_effect=MemoryStoreError('DB_BUSY')):
            with self.assertRaises(MemoryStoreError):
                self.close(evidence=[self.closing_run])
        self.assertEqual(service.show_task('ALPHA-100', self.store)['drift'], ['STATUS_MISMATCH'])

    def test_older_records_are_legacy_not_drift(self):
        self.store.open_task('ALPHA-7', 'ALPHA', 'BUG_RETEST', 'ledger only', '', 'agent:a', {})
        self.states.create('ALPHA-1505', 'state only', 'claude:old')
        report = self.reconcile('ALPHA')
        self.assertEqual(report['status'], 'OK')
        self.assertEqual(sorted((i['kind'], i['task_id']) for i in report['legacy']),
                         [('LEDGER_WITHOUT_STATE', 'ALPHA-7'), ('STATE_WITHOUT_LEDGER', 'ALPHA-1505')])
        self.assertEqual(service.show_task('ALPHA-7', self.store)['handoff'], {'status': 'NOT_TRACKED'})

    def test_lost_state_is_drift(self):
        self.open()
        (self.states.task_dir('ALPHA-100') / 'state.json').unlink()
        self.assertEqual([i['kind'] for i in self.reconcile()['drift']], ['LEDGER_WITHOUT_STATE'])
        self.assertEqual(service.show_task('ALPHA-100', self.store)['drift'], ['LEDGER_WITHOUT_STATE'])

    def test_state_ended_outside_the_ledger_is_drift(self):
        self.open()
        path = self.states.task_dir('ALPHA-100') / 'state.json'
        state = json.loads(path.read_text())
        state['status'] = 'DONE'
        path.write_text(json.dumps(state))
        self.assertEqual(self.reconcile()['drift'], [{'project': 'ALPHA', 'task_id': 'ALPHA-100', 'kind': 'STATUS_MISMATCH',
                                                      'ledger': 'OPEN', 'state': 'DONE'}])

    def test_shadowed_and_invalid_states_are_drift(self):
        self.states.create('ALPHA-1505', 'slot', 'claude:old')
        for name, body in (('ALPHA-1505', json.dumps({**self.states.load('ALPHA-1505'), 'objective': 'copy'})), ('ALPHA-9', '{bad')):
            (self.states.root / 'tasks' / name).mkdir(parents=True)
            (self.states.root / 'tasks' / name / 'state.json').write_text(body, encoding='utf-8')
        self.assertEqual(sorted(i['kind'] for i in self.reconcile()['drift']), ['SHADOWED_TASK', 'STATE_INVALID'])

    def test_reconcile_never_writes(self):
        self.open()
        before = sorted((p, p.stat().st_mtime_ns) for p in self.states.root.rglob('*') if p.is_file())
        events = self.store.stats()
        self.reconcile()
        self.assertEqual(sorted((p, p.stat().st_mtime_ns) for p in self.states.root.rglob('*') if p.is_file()), before)
        self.assertEqual(self.store.stats(), events)

    def test_unknown_project_is_refused_and_disabled_projects_are_named(self):
        self.assertEqual(self.reconcile('NOPE')['reason'], 'PROJECT_UNKNOWN')
        self.assertEqual(self.reconcile('DELTA')['not_enabled'], ['DELTA'])

    def test_cli_exposes_show_reconcile_and_expected_version(self):
        args = cli.parser().parse_args(['task', 'close', 'ALPHA-1', '--outcome', 'FIXED', '--expected-version', '3'])
        self.assertEqual(args.expected_version, 3)
        with mock.patch.object(service, 'reconcile', return_value={'status': 'OK'}) as reconcile:
            self.assertEqual(cli.run(cli.parser().parse_args(['task', 'reconcile', '--project', 'ALPHA'])), {'status': 'OK'})
        reconcile.assert_called_once_with('ALPHA')
        with mock.patch.object(service, 'show_task', return_value={'drift': []}) as show:
            cli.run(cli.parser().parse_args(['task', 'show', 'ALPHA-1']))
        show.assert_called_once_with('ALPHA-1')


class TwoProjectTests(HandoffBase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch('qc_harness.state.projects.PILOT_PROJECTS', BOTH)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_open_and_close_in_two_projects(self):
        self.assertEqual(self.open()['handoff']['status'], 'CREATED')
        self.satisfy_phases()
        self.assertEqual(self.open(project='BETA_POS', task_id='BETAPOS-1', inputs={'bug_key': 'BETAPOS-1'})['handoff']['status'], 'CREATED')
        self.satisfy_phases('BETAPOS-1')
        beta = TaskStateStore('BETA_POS')
        self.assertEqual(([t['task_id'] for t in self.states.list_tasks()], [t['task_id'] for t in beta.list_tasks()]),
                         (['ALPHA-100'], ['BETAPOS-1']))
        run = self.run_record(project='BETA_POS', run_id='RUN-2', task_id='BETAPOS-1')
        self.assertEqual(self.close('BETAPOS-1', evidence=[run])['handoff']['state_status'], 'DONE')
        self.assertEqual(self.states.load('ALPHA-100')['status'], 'OPEN')
        self.assertEqual(self.reconcile()['status'], 'OK')

    def test_default_ids_fit_the_store_for_every_jira_key(self):
        result = service.open_task('Rà soát BETA POS', 'BETA_POS', task_type='GENERAL_QC_INVESTIGATION', rationale='r', with_documents=False,
                                   actor='agent:a', store=self.store)
        self.assertEqual((result['status'], result['handoff']['status']), ('OPEN', 'CREATED'))
        self.assertTrue(result['task_id'].startswith('BETAPOS-'))


class ExecutionTests(HandoffBase):
    def request(self, project, task_id):
        out = StringIO()
        run = {'run_id': 'RUN-9', 'state': 'BLOCKED', 'label': 'SYSTEM'}
        with mock.patch('qc_harness.state.projects.PILOT_PROJECTS', BOTH), mock.patch.object(execution_cli, 'PILOT_PROJECTS', BOTH), \
                mock.patch.object(execution_cli, 'run_external_request', return_value=run) as runner, redirect_stdout(out):
            execution_cli.main(['request', project, task_id, '--env', 'DEV', '--base-url', 'https://dev.example.test', '--test-type', 'UI',
                                '--suite', 'a.spec.ts', '--side-effects', 'NONE', '--agent', 'agent:a'])
        return runner.call_args[0][1]

    def test_run_is_recorded_on_a_known_task(self):
        self.open()
        self.assertEqual(self.request('ALPHA', 'ALPHA-100').project_id, 'ALPHA')

    def test_run_without_task_state_still_reaches_the_gate(self):
        self.assertIsNone(self.request('BETA_POS', 'BETAPOS-1'))
        self.assertIsNone(self.request('BETA_POS', 'OTHER-1'))  # the gate, not the store, refuses a foreign task
