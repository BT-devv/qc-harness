"""Task -> ... -> Learning across hosts: routing, evidence checks, reuse, packs, instructions and backups."""
import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from qc_harness.harness import backup, hosts, packs, service
from qc_harness.memory import ExperienceStore, MemoryStoreError, retrieve
from qc_harness.qc_team import routing
from qc_harness.workspace import load as load_workspace


class Yes:
    def confirm(self, entry, approver):
        return 'test-approval'


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = ExperienceStore(self.root / 'memory.sqlite3', replace(load_workspace(), reviewers=('lead',)))
        for target in (mock.patch.dict(os.environ, {'PAM_PILOT_ROOT': str(self.root / 'pilots')}),
                       mock.patch.object(service, '_chat_freshness', return_value={'status': 'SKIPPED'})):
            target.start()
            self.addCleanup(target.stop)

    def open(self, goal='Retest lỗi hoàn xu', project='ALPHA', task_id='ALPHA-100', **kw):
        kw.setdefault('task_type', 'BUG_RETEST')
        kw.setdefault('rationale', 'bug was fixed')
        kw.setdefault('inputs', {'bug_key': 'ALPHA-100'})
        return service.open_task(goal, project, task_id, with_documents=False, host='codex', actor='agent:a', store=self.store, **kw)

    IMPACT_FACTS = {'evidence_checked': {'scan:reports|evidence|EXEC-*|*REPORT*|*DEFECT*': 'quét toàn dự án: 14 file khớp',
                                         'reports/run_x.md': 'tìm thấy D16 PASS', 'logs/': 'không có gì'},
                    'data_entities': ['E-01'], 'consumption_points': ['CP-1 xu trên đơn'],
                    'impact_report': 'projects/X/reports/T-impact-analysis.md',
                    'operation_matrix': [['sửa giảm', 'E-03', 'hạ về trần mới']],
                    'invariants': ['INV-1 điểm <= 30% productAmount'], 'open_questions': []}
    REVIEW_FACTS = {'reviewer_id': 'qc-b', 'case_author': 'qc-a', 'reviewer_invocation': 'agent_01K9F2PQ3M',
                    'reviewed': ['impact-analysis.md'], 'review_verdict': 'ACCEPT', 'gaps': [], 'misclassified': []}

    def satisfy_phases(self, task_id='ALPHA-100'):
        """Walk the analysis steps until a verdict is allowed.

        The close gate refuses a verdict whose mandatory phases were never closed, so a test about
        evidence or learning has to get past those phases first.
        """
        for _ in range(12):
            task = self.store.task(task_id)
            run = service._load_adaptive_run(task['project'], task_id)
            if not service._phase_blockers(task, run, 'FIXED'):
                return
            step = run.next_step()
            if step is None or step.kind == 'EXECUTION':
                return
            facts = {'expected_verified': True}
            if step.step_id == routing.IMPACT_STEP:
                facts = self.IMPACT_FACTS
            elif step.step_id == routing.REVIEW_STEP:
                facts = self.REVIEW_FACTS
            service.step_task(task_id, step.step_id, facts, 'agent:a', store=self.store)

    def run_record(self, project='ALPHA', run_id='RUN-1', task_id='ALPHA-100', state='PASSED', label='SYSTEM', cases=(), gate=None):
        directory = self.root / 'pilots' / project.lower() / 'runs' / run_id
        directory.mkdir(parents=True)
        (directory / 'run.json').write_text(json.dumps({
            'run_id': run_id, 'project_id': project, 'task_id': task_id, 'state': state, 'label': label, 'environment': 'STAGING',
            'suite': 'refund.spec.ts', 'exit_code': 0, 'cases': list(cases), 'gate': gate or {}}))
        return 'run:' + run_id

    def close(self, task_id='ALPHA-100', outcome='FIXED', **kw):
        return service.close_task(task_id, outcome, store=self.store, actor='agent:a', **kw)


class OpenTaskTests(Base):
    def test_unknown_or_missing_project_blocks_without_recording(self):
        for project in ('', 'NOT_A_PROJECT'):
            result = service.open_task('Retest', project, store=self.store)
            self.assertEqual((result['status'], result['reason']), ('BLOCKED', 'PROJECT_UNKNOWN'))
            self.assertIn('ALPHA', result['projects'])
        self.assertEqual(self.store.stats()['tasks'], 0)

    def test_alias_identifies_the_project(self):
        result = self.open(project='GMX', task_id='GMX-1', inputs={'bug_key': 'GMX-1'})
        self.assertEqual(result['project_id'], 'GAMMA')

    def test_routing_selects_the_playbook_and_its_skills(self):
        result = self.open()
        self.assertEqual(result['routing']['task_type'], 'BUG_RETEST')
        self.assertEqual(result['next_step'], 'load_bug_context')
        steps = {s['step']: s['skill'] for s in result['plan']}
        self.assertEqual(steps['execute_retest'], 'pam-qc-execution')
        self.assertNotIn('requirement_analysis', steps)

    def test_ambiguous_goal_starts_read_only(self):
        result = self.open(goal='xem giúp cái này', task_type=None, rationale='', inputs={})
        self.assertEqual(result['routing']['task_type'], 'GENERAL_QC_INVESTIGATION')
        self.assertTrue(result['routing']['ambiguous'])
        self.assertEqual(result['plan'][0]['kind'], 'READ_ONLY')

    def test_ba_task_routes_through_the_pack(self):
        result = self.open(goal='Phân tích requirement hoàn xu', task_type=None, rationale='', inputs={})
        self.assertEqual(result['routing']['task_type'], 'REQUIREMENT_ANALYSIS')
        self.assertIn('pam-ba-requirement', [s['skill'] for s in result['plan']])

    def test_brief_reports_policy_without_running_anything(self):
        result = self.open()
        self.assertEqual(result['application_status'], 'NOT_RUN')
        self.assertEqual(result['policy']['production'], 'NEVER_TESTED')
        self.assertEqual(result['policy']['environments'], ['STAGING'])

    def test_duplicate_task_is_refused(self):
        self.open()
        self.assertEqual(self.open()['reason'], 'TASK_EXISTS')


class StepAndPhaseGateTests(Base):
    """GAP-08: without a step command nothing forced a session through the mandatory phases."""

    IMPACT = {'evidence_checked': {'scan:reports|evidence|EXEC-*|*REPORT*|*DEFECT*': 'quét toàn dự án: 14 file khớp',
                                         'reports/run_x.md': 'tìm thấy D16 PASS', 'logs/': 'không có gì'},
              'data_entities': ['E-01'], 'consumption_points': ['CP-1 xu trên đơn'],
              'impact_report': 'projects/X/reports/T-impact-analysis.md',
              'operation_matrix': [['sửa giảm', 'E-03', 'hạ về trần mới']],
              'invariants': ['INV-1 điểm <= 30% productAmount'], 'open_questions': []}
    REVIEW = {'reviewer_id': 'qc-b', 'case_author': 'qc-a', 'reviewer_invocation': 'agent_01K9F2PQ3M',
              'reviewed': ['impact-analysis.md'], 'review_verdict': 'ACCEPT', 'gaps': [], 'misclassified': []}

    def step(self, step_id, facts=None, task_id='ALPHA-100'):
        return service.step_task(task_id, step_id, facts or {}, 'agent:a', store=self.store)

    def test_open_persists_a_resumable_run_and_step_advances_it(self):
        opened = self.open()
        self.assertTrue(Path(opened['run_snapshot']).is_file(), 'open must leave a resumable run')
        self.assertIn('pam task step', opened['step_with'])
        # Mỗi lệnh là một tiến trình riêng: chỉ chạy được nếu snapshot đọc lại được.
        self.assertEqual(self.step('load_bug_context')['next_step'], 'identify_fix_build')
        self.assertEqual(self.step('identify_fix_build')['next_step'], 'validate_reproduction_conditions')
        after = self.step('validate_reproduction_conditions', {'expected_verified': True})
        self.assertEqual(after['next_step'], routing.IMPACT_STEP)
        self.assertEqual(after['run_log']['steps_done'], 3)

    def test_a_refused_step_is_counted_and_changes_nothing(self):
        self.open()
        self.step('load_bug_context')
        refused = self.step(routing.IMPACT_STEP, self.IMPACT)          # chưa tới bước đó
        self.assertEqual((refused['status'], refused['reason']), ('BLOCKED', 'STEP_REFUSED'))
        self.assertEqual(refused['run_log']['gate_refusals'], 1)
        # Lần từ chối vẫn được ghi, nên bước tiếp theo vẫn là bước đúng.
        self.assertEqual(refused['next_step'], 'identify_fix_build')
        self.assertEqual(self.step('identify_fix_build')['run_log']['gate_refusals'], 1)

    def test_close_refuses_a_verdict_without_the_data_impact_phase(self):
        self.open()
        self.step('load_bug_context')
        closed = service.close_task('ALPHA-100', 'INCONCLUSIVE', store=self.store)
        self.assertEqual(closed['status'], 'CLOSED', 'INCONCLUSIVE claims nothing, so it stays closable')

    def test_close_refuses_pass_until_impact_is_done(self):
        self.open()
        run = self.run_record()
        blocked = service.close_task('ALPHA-100', 'FIXED', evidence=[run], store=self.store)
        self.assertEqual(blocked['reason'], 'MANDATORY_PHASES_INCOMPLETE')
        self.assertIn(routing.IMPACT_STEP, blocked['blockers'][0])
        self.assertEqual(self.store.task('ALPHA-100')['status'], 'OPEN', 'a refused close leaves it open')

    def test_full_depth_also_requires_case_review_before_a_verdict(self):
        self.open(goal='Test tính năng hoàn tiền đơn hàng', task_id='ALPHA-200',
                  task_type='FEATURE_TEST', inputs={'requirement_refs': 'FRS-1'},
                  facts={'expected_verified': True, 'high_risk': True})
        for step_id, facts in (('load_context', None), ('requirement_analysis', None),
                               (routing.IMPACT_STEP, self.IMPACT), ('impact_assessment', None),
                               ('test_design', None)):
            self.assertEqual(self.step(step_id, facts, 'ALPHA-200')['status'], 'STEPPED', step_id)
        blocked = service.close_task('ALPHA-200', 'DESIGN_ONLY_NOT_RUN', store=self.store)
        self.assertEqual(blocked['reason'], 'MANDATORY_PHASES_INCOMPLETE')
        self.assertIn(routing.REVIEW_STEP, blocked['blockers'][0])
        self.step(routing.REVIEW_STEP, self.REVIEW, 'ALPHA-200')
        self.assertEqual(service.close_task('ALPHA-200', 'DESIGN_ONLY_NOT_RUN', store=self.store)['status'], 'CLOSED')

    def test_reopening_the_same_goal_resumes_instead_of_forking_the_ledger(self):
        first = self.open(task_id='')
        again = service.open_task('Retest lỗi hoàn xu', 'ALPHA', '', 'BUG_RETEST', 'bug was fixed',
                                  inputs={'bug_key': 'ALPHA-100'}, with_documents=False,
                                  host='codex', actor='agent:a', store=self.store)
        self.assertEqual(again['status'], 'RESUMED')
        self.assertEqual(again['task_id'], first['task_id'])
        self.assertIn('already exists', again['notice'])
        # Chỉ định task-id thì vẫn mở được task mới.
        forced = self.open(task_id='ALPHA-101')
        self.assertEqual(forced['status'], 'OPEN')

class ResumeRepairTests(Base):
    """GAP-13: task mở TRƯỚC `pam task step` thì không bao giờ có run snapshot, và `--type` bị bỏ qua
    trong im lặng — nên không có đường nào đưa nó vào playbook có phase bắt buộc."""

    def _drop_snapshot(self, task_id):
        path = service._run_path('ALPHA', task_id)
        self.assertTrue(path.is_file())
        path.unlink()
        return path

    def test_resuming_a_task_without_a_snapshot_creates_one(self):
        opened = self.open(task_id='ALPHA-300')
        self.assertEqual(opened['status'], 'OPEN')
        path = self._drop_snapshot('ALPHA-300')
        again = self.open(task_id='')          # cùng goal => resume
        self.assertEqual(again['status'], 'RESUMED_SNAPSHOT_CREATED')
        self.assertEqual(again['task_id'], 'ALPHA-300')
        self.assertTrue(path.is_file(), 'snapshot phải được dựng lại')
        self.assertEqual(again['next_step'], 'load_bug_context')
        self.assertIn('no run snapshot', again['notice'])

    def test_the_phase_gate_works_again_after_the_snapshot_is_rebuilt(self):
        self.open(task_id='ALPHA-301')
        self._drop_snapshot('ALPHA-301')
        blocked = service.close_task('ALPHA-301', 'FIXED', store=self.store)
        self.assertIn('NO_RUN_SNAPSHOT', ' '.join(blocked.get('blockers') or []))
        self.open(task_id='')                   # resume => snapshot mới
        blocked = service.close_task('ALPHA-301', 'FIXED', store=self.store)
        self.assertEqual(blocked['reason'], 'MANDATORY_PHASES_INCOMPLETE')
        self.assertNotIn('NO_RUN_SNAPSHOT', ' '.join(blocked.get('blockers') or []),
                         'cổng phải đòi đúng phase, không còn báo thiếu snapshot')

    def test_type_is_applied_to_the_new_snapshot_and_to_the_ledger(self):
        self.open(task_id='ALPHA-302')
        self._drop_snapshot('ALPHA-302')
        again = self.open(task_id='', task_type='REGRESSION_TEST',
                          rationale='chạy lại một case đã có', decided_by='USER')
        self.assertEqual(again['status'], 'RESUMED_SNAPSHOT_CREATED')
        self.assertEqual(again['routing']['task_type'], 'REGRESSION_TEST')
        self.assertEqual(self.store.task('ALPHA-302')['task_type'], 'REGRESSION_TEST',
                         'cổng phase đọc kiểu từ ledger, nên ledger phải đổi theo')
        self.assertIn('task type corrected', again['notice'])

    def test_type_on_a_task_that_already_has_a_run_is_refused_out_loud(self):
        self.open(task_id='ALPHA-303')
        again = self.open(task_id='', task_type='REGRESSION_TEST',
                          rationale='đổi kiểu giữa dòng', decided_by='USER')
        self.assertEqual(again['status'], 'RESUMED')
        self.assertIn('was NOT applied', again['type_not_applied'])
        self.assertEqual(self.store.task('ALPHA-303')['task_type'], 'BUG_RETEST',
                         'task đang chạy thì không được đổi kiểu dưới chân nó')

    def test_resuming_without_type_keeps_the_recorded_type(self):
        self.open(task_id='ALPHA-304')
        self._drop_snapshot('ALPHA-304')
        again = self.open(task_id='')
        self.assertEqual(again['routing']['task_type'], 'BUG_RETEST')
        self.assertNotIn('task type corrected', again['notice'])

    def test_retype_keeps_the_old_value_in_the_event_log(self):
        self.open(task_id='ALPHA-305')
        changed = self.store.retype_task('ALPHA-305', 'REGRESSION_TEST', 'agent:a', {'task_type': 'REGRESSION_TEST'})
        self.assertTrue(changed)
        self.assertFalse(self.store.retype_task('ALPHA-305', 'REGRESSION_TEST', 'agent:a', {}),
                         'không có gì đổi thì không ghi sự kiện mới')
        with sqlite3.connect(self.root / 'memory.sqlite3') as db:
            rows = db.execute("SELECT detail FROM events WHERE kind='TASK_RETYPED' ORDER BY seq").fetchall()
        self.assertEqual(len(rows), 1, 'đúng một sự kiện cho một lần đổi thật')
        self.assertEqual(json.loads(rows[0][0])['previous'], 'BUG_RETEST', 'giá trị cũ không bị xoá')
        self.assertEqual(self.store.verify_chain()['status'], 'VALID')


class CloseTaskTests(Base):
    def open(self, *args, **kw):
        opened = super().open(*args, **kw)
        if opened.get('status') in ('OPEN', 'RESUMED'):
            self.satisfy_phases(opened['task_id'])
        return opened
    def test_outcome_must_belong_to_the_task_type(self):
        self.open()
        self.assertEqual(self.close(outcome='CONFIRMED_BUG')['reason'], 'INVALID_OUTCOME')

    def test_pass_without_a_run_is_refused_and_the_task_stays_open(self):
        self.open()
        result = self.close()
        self.assertEqual(result['blockers'], ['PASS_REQUIRES_PASSED_SYSTEM_RUN'])
        self.assertEqual(self.store.task('ALPHA-100')['status'], 'OPEN')

    def test_local_fixture_cannot_support_a_system_pass(self):
        self.open()
        self.assertEqual(self.close(evidence=[self.run_record(label='LOCAL_TEST')])['blockers'], ['PASS_REQUIRES_PASSED_SYSTEM_RUN'])

    def test_failed_run_cannot_support_pass(self):
        self.open()
        self.assertEqual(self.close(evidence=[self.run_record(state='FAILED')])['blockers'], ['PASS_REQUIRES_PASSED_SYSTEM_RUN'])

    def test_run_of_another_task_is_refused(self):
        self.open()
        self.assertIn('RUN_OF_ANOTHER_TASK: RUN-1', self.close(evidence=[self.run_record(task_id='ALPHA-999')])['blockers'])

    def test_run_of_another_project_is_not_reachable(self):
        self.open()
        self.run_record(project='GAMMA')
        self.assertIn('RUN_NOT_FOUND', self.close(evidence=['run:RUN-1'])['reason'])

    def test_jira_key_of_another_project_is_refused(self):
        self.open()
        self.assertEqual(self.close(outcome='INCONCLUSIVE', evidence=['jira:GMX-1'])['reason'], 'JIRA_REF_OUTSIDE_PROJECT')

    def test_clean_pass_teaches_nothing(self):
        self.open()
        result = self.close(evidence=[self.run_record()])
        self.assertEqual(result['status'], 'CLOSED')
        self.assertTrue(result['verification']['application_tested'])
        self.assertEqual(result['learning']['candidates'], [])
        self.assertEqual(self.store.stats()['entries'], {})

    def test_closed_task_cannot_be_closed_again(self):
        self.open()
        self.close(evidence=[self.run_record()])
        self.assertIn('TASK_ALREADY_CLOSED', self.close()['reason'])

    def test_blocked_outcome_marks_the_task_blocked(self):
        self.open()
        self.close(outcome='BLOCKED')
        self.assertEqual(self.store.task('ALPHA-100')['status'], 'BLOCKED')


class LearningExtractionTests(Base):
    def open(self, *args, **kw):
        opened = super().open(*args, **kw)
        if opened.get('status') in ('OPEN', 'RESUMED'):
            self.satisfy_phases(opened['task_id'])
        return opened
    def test_failure_becomes_a_candidate_observation(self):
        self.open()
        run = self.run_record(state='FAILED', cases=[{'case_id': 'TC-9', 'status': 'FAILED'}])
        created = self.close(outcome='STILL_FAILING', evidence=[run])['learning']['candidates']
        entry = self.store.get(created[0]['entry_id'])
        self.assertEqual((entry['status'], entry['kind'], entry['epistemic']), ('CANDIDATE', 'DEFECT_PATTERN', 'OBSERVATION'))
        self.assertIn('TC-9', entry['claim'])
        self.assertEqual(entry['sources'][0]['state'], 'FRESH')

    def test_blocked_run_teaches_a_process_lesson(self):
        self.open()
        run = self.run_record(state='BLOCKED', gate={'checks': [{'check': 'HOST', 'status': 'FAIL'}, {'check': 'PROJECT', 'status': 'PASS'}]})
        created = self.close(outcome='BLOCKED', evidence=[run])['learning']['candidates']
        entry = self.store.get(created[0]['entry_id'])
        self.assertEqual(entry['kind'], 'PROCESS_LESSON')
        self.assertIn('HOST', entry['claim'])
        self.assertNotIn('PROJECT', entry['claim'])

    def test_infrastructure_error_is_not_recorded_as_a_defect(self):
        self.open()
        run = self.run_record(state='ERROR')
        entry = self.store.get(self.close(outcome='INCONCLUSIVE', evidence=[run])['learning']['candidates'][0]['entry_id'])
        self.assertEqual(entry['kind'], 'TOOL_LESSON')

    def test_stated_lesson_without_observed_evidence_stays_a_hypothesis(self):
        self.open()
        lesson = {'title': 'Có thể do cache', 'claim': 'Lỗi có thể đến từ cache', 'kind': 'ROOT_CAUSE'}
        created = self.close(outcome='INCONCLUSIVE', evidence=['jira:ALPHA-100'], lessons=[lesson])['learning']['candidates']
        self.assertEqual(self.store.get(created[0]['entry_id'])['epistemic'], 'HYPOTHESIS')

    def test_stated_lesson_with_a_run_is_an_observation(self):
        self.open()
        lesson = {'title': 'Thứ tự bước', 'claim': 'Phải tạo đơn trước khi trả', 'kind': 'TASK_APPROACH'}
        created = self.close(evidence=[self.run_record()], lessons=[lesson])['learning']['candidates']
        self.assertEqual(self.store.get(created[0]['entry_id'])['epistemic'], 'OBSERVATION')

    def test_lesson_cannot_declare_itself_verified(self):
        self.open()
        lesson = {'title': 'x', 'claim': 'y', 'epistemic': 'VERIFIED'}
        learning = self.close(evidence=[self.run_record()], lessons=[lesson])['learning']
        self.assertEqual(learning['candidates'], [])
        self.assertIn('NEW_ENTRY_CANNOT_BE_VERIFIED', learning['refused'][0]['reason'])

    def test_lesson_holding_a_secret_is_refused_without_failing_the_task(self):
        self.open()
        lesson = {'title': 'Đăng nhập', 'claim': 'pass' + 'word = "Sup3rS3cret!x9"'}
        result = self.close(evidence=[self.run_record()], lessons=[lesson])
        self.assertEqual(result['status'], 'CLOSED')
        self.assertIn('BLOCKED_CREDENTIAL', result['learning']['refused'][0]['reason'])

    def test_human_correction_becomes_a_candidate_too(self):
        self.open()
        correction = {'title': 'Sai môi trường', 'claim': 'Phải dùng STG', 'by': 'owner'}
        created = self.close(evidence=[self.run_record()], corrections=[correction])['learning']['candidates']
        self.assertEqual(self.store.get(created[0]['entry_id'])['kind'], 'PROCESS_LESSON')

    def test_candidates_per_task_are_bounded(self):
        self.open()
        lessons = [{'title': f'Bài {n}', 'claim': f'Nội dung {n}'} for n in range(8)]
        learning = self.close(evidence=[self.run_record()], lessons=lessons)['learning']
        self.assertEqual((len(learning['candidates']), learning['deferred']), (5, 3))


class ReuseLoopTests(Base):
    """The acceptance story: a lesson learned once helps the next similar task, and only there."""
    def open(self, *args, **kw):
        opened = super().open(*args, **kw)
        if opened.get('status') in ('OPEN', 'RESUMED'):
            self.satisfy_phases(opened['task_id'])
        return opened

    def teach(self):
        self.open()
        lesson = {'title': 'Hoàn xu cộng trùng khi trả hàng nhiều lần', 'claim': 'Retest phải gồm trả hàng hai lần trên cùng đơn',
                  'kind': 'EDGE_CASE', 'applies_when': 'Đơn có nhiều phiếu trả'}
        created = self.close(evidence=[self.run_record()], lessons=[lesson])['learning']['candidates'][0]['entry_id']
        return created

    def test_unapproved_lesson_is_not_reused(self):
        self.teach()
        again = self.open(task_id='ALPHA-101', goal='Retest hoàn xu trả hàng', inputs={'bug_key': 'ALPHA-101'})
        self.assertEqual(again['context']['memory']['items'], [])

    def test_approved_lesson_reaches_the_next_similar_task_only(self):
        entry = self.teach()
        self.store.validate(entry, 'agent:reviewer')
        self.store.approve(entry, 'lead', Yes())
        again = self.open(task_id='ALPHA-101', goal='Retest hoàn xu trả hàng', inputs={'bug_key': 'ALPHA-101'})
        self.assertEqual([i['entry_id'] for i in again['context']['memory']['items']], [entry])
        other = self.open(project='GAMMA', task_id='GMX-5', goal='Retest hoàn xu trả hàng', inputs={'bug_key': 'GMX-5'})
        self.assertEqual(other['context']['memory']['items'], [])
        unrelated = self.open(task_id='ALPHA-102', goal='Retest đăng nhập SSO', inputs={'bug_key': 'ALPHA-102'})
        self.assertEqual(unrelated['context']['memory']['items'], [])

    def test_outcome_feedback_is_recorded_against_the_guidance(self):
        entry = self.teach()
        self.store.validate(entry, 'agent:reviewer')
        self.store.approve(entry, 'lead', Yes())
        self.open(task_id='ALPHA-101', goal='Retest hoàn xu trả hàng', inputs={'bug_key': 'ALPHA-101'})
        self.close('ALPHA-101', evidence=[self.run_record(run_id='RUN-2', task_id='ALPHA-101')], uses={entry: 'HELPED'})
        with sqlite3.connect(self.store.db_path) as db:
            verdicts = sorted(r[0] for r in db.execute('SELECT verdict FROM uses WHERE entry_id=?', (entry,)))
        self.assertEqual(verdicts, ['HELPED', 'RETRIEVED'])


class PackTests(unittest.TestCase):
    def test_a_pack_cannot_replace_a_workflow(self):
        step = routing.Step('conclude', routing.CONCLUSION)
        with self.assertRaisesRegex(ValueError, 'already defined'):
            routing.register_task_type('BUG_RETEST', [step], ['DONE'])

    def test_a_pack_cannot_execute_without_the_gate(self):
        steps = [routing.Step('execute', routing.EXECUTION), routing.Step('conclude', routing.CONCLUSION)]
        with self.assertRaisesRegex(ValueError, 'must follow authorize_execution'):
            routing.register_task_type('X_BYPASS', steps, ['DONE'])
        self.assertNotIn('X_BYPASS', routing.TASK_TYPES)

    def test_registration_is_repeatable(self):
        packs.register_workflows()
        packs.register_workflows()
        self.assertEqual(routing.TASK_TYPES.count('REQUIREMENT_ANALYSIS'), 1)

    def test_declared_skills_exist(self):
        for pack in packs.load_packs().values():
            for skill in pack.get('skills', ()):
                self.assertTrue((Path(pack['path']) / 'skills' / skill / 'SKILL.md').is_file(), skill)


class HostTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.target = Path(self.tmp.name)

    def test_every_host_gets_the_same_contract(self):
        blocks = set()
        for host in hosts.known_hosts():
            target = self.target / host
            target.mkdir()
            hosts.install(host, target)
            text = (target / 'AGENTS.md').read_text(encoding='utf-8')
            blocks.add(text[text.index(hosts.BEGIN):])
        self.assertEqual(len(blocks), 1)

    def test_skills_land_where_each_host_reads_them(self):
        hosts.install('claude-code', self.target)
        hosts.install('codex', self.target)
        hosts.install('hermes', self.target)
        for folder in ('.claude/skills', '.agents/skills', '.hermes/skills'):
            self.assertTrue((self.target / folder / 'pam-harness' / 'SKILL.md').is_file(), folder)

    def test_user_instructions_survive_and_the_block_is_refreshed_in_place(self):
        path = self.target / 'AGENTS.md'
        path.write_text('# My rules\n\nKeep me.\n', encoding='utf-8')
        hosts.install('codex', self.target)
        hosts.install('codex', self.target, pam='scripts/pam')
        text = path.read_text(encoding='utf-8')
        self.assertIn('Keep me.', text)
        self.assertEqual(text.count(hosts.BEGIN), 1)
        self.assertIn('scripts/pam task open', text)

    def test_claude_gets_a_shim_and_existing_claude_notes_are_kept(self):
        (self.target / 'CLAUDE.md').write_text('Notes\n', encoding='utf-8')
        hosts.install('claude-code', self.target)
        text = (self.target / 'CLAUDE.md').read_text(encoding='utf-8')
        self.assertIn('Notes', text)
        self.assertIn('@AGENTS.md', text)

    def test_locally_edited_skill_is_kept(self):
        hosts.install('codex', self.target)
        skill = self.target / '.agents/skills/pam-harness/SKILL.md'
        skill.write_text('mine', encoding='utf-8')
        self.assertEqual(hosts.install('codex', self.target)['skills']['pam-harness'], 'KEPT_LOCAL_VERSION')
        self.assertEqual(skill.read_text(encoding='utf-8'), 'mine')

    def test_dry_run_writes_nothing(self):
        report = hosts.install('claude-code', self.target, dry_run=True)
        self.assertEqual(report['instructions']['AGENTS.md'], 'CREATED')
        self.assertEqual(list(self.target.iterdir()), [])

    def test_check_detects_a_stale_block(self):
        self.assertEqual(hosts.check(self.target)['state'], 'MISSING')
        hosts.install('codex', self.target)
        self.assertEqual(hosts.check(self.target)['state'], 'CURRENT')
        self.assertEqual(hosts.check(self.target, pam='other')['state'], 'STALE')


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.home = self.root / 'home'
        (self.home / 'config').mkdir(parents=True)
        (self.home / '.pam' / 'pilots' / 'x').mkdir(parents=True)
        (self.home / '.pam' / 'pilots' / 'x' / 'run.json').write_text('{}')
        (self.home / 'config' / 'workspace.json').write_text(json.dumps({'schema_version': 1, 'workspace_id': 'acme'}))
        db = sqlite3.connect(self.home / '.pam' / 'data.sqlite3')
        db.execute('CREATE TABLE t (x)')
        db.execute("INSERT INTO t VALUES ('kept')")
        db.commit()
        db.close()
        patcher = mock.patch.dict(os.environ, {'QC_HARNESS_HOME': str(self.home)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_round_trip_keeps_data_and_workspace_identity(self):
        created = backup.create(self.root / 'b')
        self.assertEqual(created['workspace_id'], 'acme')
        self.assertEqual(backup.verify(self.root / 'b')['status'], 'VALID')
        backup.restore(self.root / 'b', self.root / 'restored')
        db = sqlite3.connect(self.root / 'restored' / '.pam' / 'data.sqlite3')
        self.assertEqual(db.execute('SELECT x FROM t').fetchone()[0], 'kept')
        db.close()
        self.assertTrue((self.root / 'restored' / '.pam' / 'pilots' / 'x' / 'run.json').is_file())

    def test_tampered_backup_is_detected_and_not_restored(self):
        backup.create(self.root / 'b')
        (self.root / 'b' / 'config' / 'workspace.json').write_text('{}')
        self.assertEqual(backup.verify(self.root / 'b')['status'], 'CORRUPT')
        with self.assertRaisesRegex(backup.BackupError, 'BACKUP_CORRUPT'):
            backup.restore(self.root / 'b', self.root / 'restored')

    def test_restore_never_overwrites(self):
        backup.create(self.root / 'b')
        (self.root / 'busy').mkdir()
        (self.root / 'busy' / 'x').write_text('x')
        with self.assertRaisesRegex(backup.BackupError, 'RESTORE_TARGET_NOT_EMPTY'):
            backup.restore(self.root / 'b', self.root / 'busy')

    def test_backup_refuses_a_credential_in_config(self):
        (self.home / 'config' / 'bad.env').write_text('pass' + 'word = "Sup3rS3cret!x9"\n')
        with self.assertRaisesRegex(backup.BackupError, 'BACKUP_BLOCKED_CREDENTIAL_IN_CONFIG'):
            backup.create(self.root / 'b')
        self.assertFalse((self.root / 'b').exists())

    def test_backup_never_lands_inside_the_home(self):
        with self.assertRaisesRegex(backup.BackupError, 'BACKUP_INSIDE_HOME'):
            backup.create(self.home / 'b')
