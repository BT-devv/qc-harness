"""Offline acceptance A–H for adaptive task routing. Fixtures/mocks only; no network, Jira, browser or PROD."""
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from qc_harness.execution.gate import RunRequest
from qc_harness.qc_team.conclusions import (DiscoveryPlan, Finding, as_expected, conclude_retest, conclude_triage,
                                     knowledge_candidate, run_discovery, Conclusion, TRIAGE_OUTCOMES,
                                     Classified, FINDING_CLASSES, blocked_cases, classification_summary)
from qc_harness.qc_team.models import ContractError
from qc_harness.qc_team.routing import (AdaptiveRun, PLAYBOOKS, TASK_TYPES, route, impact_depth, map_value_entities, IMPACT_FACTS,
                                 IMPACT_STEP, LIGHT, FULL, CORE_VALUE_WORDS, _needs_diacritics,
                                 REVIEW_STEP, ACCEPT, NEEDS_REVISION)
from qc_harness.quality.safety.gate import ActionPolicy
from qc_harness.quality.safety.killswitch import KillSwitch
from qc_harness.quality.safety.logger import RedactedAuditLogger
from qc_harness.quality.safety.policy import SafetyPolicy

ROOT = Path(__file__).resolve().parents[2]
AT = '2026-10-29T08:00:00+00:00'
H = 'a' * 64
DEV = 'pos.dev.example.test'
SUITE = 'tests/m01-auth/login.spec.ts'
POLICY = SafetyPolicy({
    'core_invariants': {'production_never_test': True, 'deny_by_default': True},
    'production_blacklist': {'domains': ['pos.prod.example.test'], 'regex_patterns': ['^.*production.*$']},
    'approved_targets': {'BETA_POS': {'DEV': {'confirmed_by': 'owner', 'confirmed_at': '2026-10-29', 'hosts': [DEV],
                                             'schemes': ['https'], 'ports': [443]}}},
    'budgets': {'max_requests_per_run': 50, 'max_concurrency': 2, 'max_run_duration_seconds': 300},
})


def f(fid, label, kind, **kw):
    base = dict(finding_id=fid, statement=kw.pop('statement', fid), label=label, source_kind=kind,
                locator=kw.pop('locator', f'fixture://{fid}'), observed_at=AT,
                sha256='' if label in {'HYPOTHESIS', 'UNKNOWN'} else H)
    base.update(kw)
    return Finding(**base)


def req_finding(fid='REQ-1'):
    return f(fid, 'VERIFIED_REQUIREMENT', 'REQUIREMENT', approval_status='APPROVED')


def observed(fid, **kw):
    return f(fid, 'OBSERVED_BEHAVIOR', 'UI_OBSERVATION', evidence_ref=f'evidence/{fid}.png', **kw)

def impact_facts_light(**kw):
    """What the host declares to close the data impact phase on an ordinary task."""
    base = dict(evidence_checked={'scan:reports|evidence|EXEC-*|*REPORT*|*DEFECT*': 'quét toàn dự án: 14 file khớp',
                                  'TestCase/03_order_creation/report/run_2026-11-04.md': 'tìm thấy D16/D17 PASS',
                                  'logs/2026-11-04_split.md': 'không có gì về sửa giảm',
                                  'memory:project': 'ghi chú hai endpoint sửa đơn'},
                data_entities=('E-01 order',), consumption_points=('order list screen', 'daily report'),
                impact_report='projects/BETA-POS/reports/BETAPOS-7-impact-analysis.md')
    base.update(kw)
    return base


def impact_facts_full(**kw):
    """Plus the matrix, invariants and open questions a value-bearing task must carry."""
    base = impact_facts_light(operation_matrix=(('split', 'E-03 wallet', 'pro rata, remainder up to child'),),
                              invariants=('INV-7: sum(child coin) + parent coin == coin before split',),
                              open_questions=('Q-10: is rounding up to the child the intended rule?',))
    base.update(kw)
    return base


class _Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()  # macOS /var is a symlink; RunStore rejects symlinked roots
        auto = self.tmp / 'ws' / 'BETA-POS' / 'automation' / 'ui'
        (auto / 'tests/m01-auth').mkdir(parents=True)
        (auto / SUITE).write_text('// fixture\n')
        (auto / 'node_modules/.bin').mkdir(parents=True)
        (auto / 'node_modules/.bin/playwright').write_text('#!/bin/sh\n')
        self.ctx = self.tmp / 'context.json'
        self.ctx.write_text(json.dumps({'workspace': str(self.tmp / 'ws'), 'projects': {'BETA_POS': {'root': 'BETA-POS'}}}))
        self.policy = ActionPolicy(POLICY, kill_switch=KillSwitch(POLICY, custom_path=self.tmp / 'ks'),
                                   logger=RedactedAuditLogger(self.tmp / 'audit.log'))
        # `AdaptiveRun.project_root()` hoi ProjectRegistry that, nen cac test dung project_id that se
        # DOC data flow map SONG trong workspace. Khi BETA_POS co map (05/11) thi mot lo test doi ket
        # qua, du khong test nao sua gi: chung dua tren tien de "du an nay chua co map" ma khong noi
        # ra. Tro vao workspace tam de moi test tu khai tien de cua minh.
        self.project_root = self.tmp / 'ws' / 'BETA-POS'
        patch = mock.patch.object(AdaptiveRun, 'project_root', lambda _self: self.project_root)
        patch.start()
        self.addCleanup(patch.stop)

    def request(self, **kw):
        base = dict(project_id='BETA_POS', task_id='BETAPOS-7', environment='DEV', base_url=f'https://{DEV}',
                    test_type='RETEST', suite=SUITE, side_effects='NONE', requested_by='claude:test')
        base.update(kw)
        return RunRequest(**base)

    def gate(self, run, **kw):
        return run.authorize(self.request(**kw), policy=POLICY, action_policy=self.policy, env_record={},
                             context_path=self.ctx)


class RoutingContractTests(unittest.TestCase):
    def test_host_choice_validated_and_traced(self):
        with self.assertRaises(ContractError):
            route('T-1', 'ALPHA', 'retest', proposed_type='NOT_A_TYPE', rationale='x')
        with self.assertRaises(ContractError):
            route('T-1', 'ALPHA', 'retest bug', proposed_type='BUG_RETEST')  # rationale missing
        d = route('T-1', 'ALPHA', 'khách hàng phản ánh lỗi in hóa đơn', {'customer_report': 'chat://1'},
                  proposed_type='SMOKE_TEST', rationale='user muốn kiểm tra nhanh')
        self.assertEqual(d.task_type, 'SMOKE_TEST')
        self.assertIn('ISSUE_TRIAGE', d.rule_disagreement)
        self.assertEqual(len(d.decision_hash), 64)

    def test_ambiguous_starts_read_only_then_blocks_at_clarify(self):
        d = route('T-2', 'ALPHA', 'xem giúp màn hình đơn hàng')
        self.assertTrue(d.ambiguous)
        run = AdaptiveRun.start(d)
        self.assertEqual(run.status, 'ACTIVE')
        run.complete('load_context')
        run.complete('targeted_discovery', findings=[f('SRC-1', 'SOURCE_INFERENCE', 'SOURCE_CODE')])
        run.complete('clarify_task')
        self.assertEqual(run.status, 'BLOCKED')
        run.reroute(route('T-2', 'ALPHA', 'retest', {'bug_key': 'ALPHA-1'}, 'BUG_RETEST', 'USER', 'user trả lời: retest'),
                    'intent resolved')
        self.assertEqual((run.status, run.next_step().step_id), ('ACTIVE', 'load_bug_context'))
        self.assertEqual(len(run.findings), 1)  # findings carry over

    def test_missing_project_blocks_before_any_step(self):
        run = AdaptiveRun.start(route('T-3', '', 'smoke test sau deploy'))
        self.assertEqual(run.status, 'BLOCKED')
        with self.assertRaises(ContractError):
            run.complete('load_context')

    def test_recommendation_is_not_a_transition(self):
        run = AdaptiveRun.start(route('T-4', 'ALPHA', 'smoke test sau deploy'))
        self.assertFalse(run.recommend('conclude', 'model thinks smoke is fine'))
        self.assertNotIn('conclude', run.done)
        with self.assertRaises(ContractError):
            run.complete('conclude')
        with self.assertRaises(ContractError):
            run.complete('authorize_execution')  # execution steps only through the gate


class ScenarioTests(_Fixture):
    def test_A_feature_with_sufficient_requirements_selects_needed_steps(self):
        run = AdaptiveRun.start(route('BETAPOS-7', 'BETA_POS', 'test tính năng đăng nhập theo FRS',
                                      {'requirement_refs': 'FRS-M01'}), {'expected_verified': True})
        states = {r['step']: r['state'] for r in run.plan()}
        self.assertEqual(states['targeted_discovery'], 'SKIPPED')
        self.assertEqual(states['impact_assessment'], 'SKIPPED')
        self.assertEqual(states['execute'], 'SKIPPED')
        for step in ('load_context', 'requirement_analysis', IMPACT_STEP, 'test_design'):
            run.complete(step, impact_facts_light() if step == IMPACT_STEP else None,
                         findings=[req_finding()] if step == 'requirement_analysis' else ())
        run.conclude(Conclusion('DESIGN_ONLY_NOT_RUN', ('cases designed; no execution requested',)))
        rep = run.report()
        self.assertEqual((rep['workflow_status'], rep['test_execution']['status']), ('COMPLETED', 'NOT_RUN'))
        with self.assertRaises(ContractError):  # PASS without executed evidence
            run2 = AdaptiveRun.start(run.decision, {'expected_verified': True})
            for step in ('load_context', 'requirement_analysis', IMPACT_STEP, 'test_design'):
                run2.complete(step, impact_facts_light() if step == IMPACT_STEP else None)
            run2.conclude(Conclusion('PASSED_WITH_EVIDENCE', ('claimed',)))

    def test_B_bug_retest_skips_requirement_analysis_and_executes_through_gate(self):
        run = AdaptiveRun.start(route('BETAPOS-7', 'BETA_POS', 'retest bug BETAPOS-7 đã fix', {'bug_key': 'BETAPOS-7'}))
        steps = [s.step_id for s in PLAYBOOKS['BUG_RETEST']]
        self.assertNotIn('requirement_analysis', steps)
        self.assertNotIn('test_design', steps)
        jira_ac = f('JIRA-AC', 'VERIFIED_REQUIREMENT', 'JIRA', approval_status='APPROVED')
        run.complete('load_bug_context', {'expected_verified': True}, [jira_ac])
        run.complete('identify_fix_build', {'fix_build_confirmed': True})
        run.complete('validate_reproduction_conditions', {'reproduction_conditions_met': True})
        self.assertEqual(run.next_step().step_id, IMPACT_STEP)  # discovery skipped, impact is not skippable
        run.complete(IMPACT_STEP, impact_facts_light())
        self.assertEqual(run.next_step().step_id, 'authorize_execution')
        self.assertTrue(self.gate(run)['allowed'])
        with self.assertRaises(ContractError):
            run.record_execution('execute_retest', [{'case_id': 'RT-1', 'status': 'PASS'}])  # no evidence
        run.record_execution('execute_retest', [{'case_id': 'RT-1', 'status': 'PASS', 'evidence': [observed('OBS-1')]}])
        run.complete('verify_expected_actual')
        run.complete('assess_regression_risk')
        c = conclude_retest(executed=True, fix_build_confirmed=True, reproduction_conditions_met=True, expected=jira_ac,
                            observations=run.findings, symptom_observed=False, expected_matched=True)
        run.conclude(c)
        rep = run.report()
        self.assertEqual(rep['investigation_conclusion']['outcome'], 'FIXED')
        self.assertEqual((rep['test_execution']['status'], rep['evidence_quality']), ('EXECUTED', 'STRONG'))

    def test_C_customer_issue_without_expected_behaviour(self):
        report = f('CUST-1', 'HYPOTHESIS', 'CUSTOMER_REPORT', statement='khách báo điểm không cộng')
        repro = observed('OBS-2', statement='điểm không cộng khi thanh toán voucher')
        empty = {k: (lambda q: []) for k in ('REQUIREMENT', 'PO_DECISION', 'JIRA')}
        code = {'SOURCE_CODE': lambda q: [f('SRC-2', 'SOURCE_INFERENCE', 'SOURCE_CODE')]}
        complete = run_discovery(DiscoveryPlan('điểm có cộng khi trả bằng voucher?', ('REQUIREMENT', 'PO_DECISION', 'JIRA', 'SOURCE_CODE')),
                                 {**empty, **code})
        self.assertTrue(complete.requirement_search_complete)
        gap = conclude_triage(customer_report=report, discovery=complete, expected=None, actual=[repro])
        self.assertEqual(gap.outcome, 'REQUIREMENT_GAP')
        partial = run_discovery(DiscoveryPlan('q', ('REQUIREMENT', 'PO_DECISION', 'JIRA'), max_steps=1), empty)
        self.assertEqual(partial.stop_reason, 'BUDGET_EXHAUSTED')
        self.assertEqual(conclude_triage(customer_report=report, discovery=partial, expected=None, actual=[repro]).outcome,
                         'INSUFFICIENT_EVIDENCE')
        # Not reproduced and no requirement: never a "not a bug" verdict.
        self.assertEqual(conclude_triage(customer_report=report, discovery=complete, expected=None, actual=[]).outcome,
                         'INSUFFICIENT_EVIDENCE')
        self.assertNotIn('NOT_A_BUG', TRIAGE_OUTCOMES)
        # Workflow: triage run reaches discovery because expected is not verified.
        run = AdaptiveRun.start(route('BETAPOS-7', 'BETA_POS', 'khách hàng phản ánh điểm không cộng', {'customer_report': 'chat://9'}))
        run.complete('load_issue_report', findings=[report])
        run.complete('collect_customer_evidence')
        self.assertEqual(run.next_step().step_id, 'targeted_discovery')
        run.complete('targeted_discovery', findings=list(complete.findings))
        self.assertEqual(run.next_step().step_id, 'locate_root_cause_area')  # reproduction not requested
        run.complete('locate_root_cause_area')
        run.complete('assess_business_impact')
        run.conclude(gap)
        self.assertEqual(run.report()['test_execution']['status'], 'NOT_RUN')

    def test_D_undocumented_project_discovery_with_provenance(self):
        plan = DiscoveryPlan('luồng đổi voucher hoạt động thế nào?', ('SOURCE_CODE', 'API_SPEC', 'UI_OBSERVATION', 'KNOWLEDGE'))
        providers = {'SOURCE_CODE': lambda q: [f('SRC-3', 'SOURCE_INFERENCE', 'SOURCE_CODE', locator='src/voucher.ts:40-88')],
                     'API_SPEC': lambda q: [],
                     'UI_OBSERVATION': lambda q: [observed('OBS-3', statement='voucher hết hạn bị ẩn')]}
        result = run_discovery(plan, providers)
        statuses = {a['source']: a['status'] for a in result.attempts}
        self.assertEqual(statuses['REQUIREMENT'], 'SKIPPED_NOT_AUTHORIZED')
        self.assertEqual(statuses['KNOWLEDGE'], 'UNAVAILABLE')
        self.assertEqual(result.unknowns, (plan.question,))
        with self.assertRaises(ContractError):
            as_expected(result.findings[1])  # observed behaviour never becomes expected
        cands = [knowledge_candidate(x, 'BETAPOS-7') for x in result.findings]
        self.assertTrue(all(c['review_status'] == 'PENDING_REVIEW' and not c['usable_as_oracle'] and c['provenance']['sha256'] for c in cands))
        run = AdaptiveRun.start(route('BETAPOS-7', 'BETA_POS', 'dự án thiếu tài liệu, khám phá luồng voucher'))
        self.assertEqual(run.decision.task_type, 'SYSTEM_DISCOVERY')
        run.complete('define_discovery_goal')
        run.complete('targeted_discovery', findings=list(result.findings))
        run.complete('record_knowledge_candidates')
        run.complete('list_unknowns', findings=[f('UNK-1', 'UNKNOWN', 'KNOWLEDGE', statement='quy tắc hoàn voucher')])
        run.conclude(Conclusion('KNOWLEDGE_CAPTURED_PENDING_REVIEW', ('candidates need PO review',)))
        rep = run.report()
        self.assertIn('UNKNOWN: quy tắc hoàn voucher', rep['unresolved_questions'])
        self.assertEqual(rep['evidence_quality'], 'PARTIAL')

    def test_E_retest_not_reproducible_is_not_fixed(self):
        exp = req_finding()
        c = conclude_retest(executed=True, fix_build_confirmed=True, reproduction_conditions_met=False, expected=exp,
                            observations=[observed('OBS-4')], symptom_observed=False, expected_matched=True)
        self.assertEqual(c.outcome, 'NOT_REPRODUCIBLE')
        self.assertEqual(conclude_retest(executed=True, fix_build_confirmed=False, reproduction_conditions_met=True,
                                         expected=exp, observations=[observed('OBS-4')], symptom_observed=False,
                                         expected_matched=True).outcome, 'INCONCLUSIVE')
        self.assertEqual(conclude_retest(executed=False, fix_build_confirmed=True, reproduction_conditions_met=True,
                                         expected=exp, observations=[], symptom_observed=None).outcome, 'BLOCKED')
        self.assertEqual(conclude_retest(executed=True, fix_build_confirmed=True, reproduction_conditions_met=True,
                                         expected=exp, observations=[observed('OBS-5')], symptom_observed=True).outcome,
                         'STILL_FAILING')

    def test_F_prod_execution_blocked_in_every_workflow(self):
        decisions = [route('BETAPOS-7', 'BETA_POS', 'retest bug', {'bug_key': 'BETAPOS-7'}),
                     route('BETAPOS-7', 'BETA_POS', 'smoke test sau deploy'),
                     route('BETAPOS-7', 'BETA_POS', 'regression trước release')]
        for d in decisions:
            run = AdaptiveRun.start(d, {'expected_verified': True})
            while run.next_step().kind != 'EXECUTION':
                step_id = run.next_step().step_id
                run.complete(step_id, impact_facts_full() if step_id == IMPACT_STEP else None)
            auth = run.authorize(self.request(environment='PRODUCTION', base_url='https://pos.prod.example.test'),
                                 policy=POLICY, action_policy=_AllowAll(), env_record={}, context_path=self.ctx)
            failed = {c['check'] for c in auth['checks'] if c['status'] != 'PASS'}
            self.assertFalse(auth['allowed'])
            self.assertTrue({'ENVIRONMENT', 'HOST', 'ADAPTIVE_PROD_GUARD'} <= failed, failed)
            self.assertEqual(run.status, 'BLOCKED')
            with self.assertRaises(ContractError):
                run.record_execution('execute', [{'case_id': 'X', 'status': 'NOT_RUN'}])
            self.assertEqual(run.report()['test_execution']['status'], 'BLOCKED')

    def test_F2_resume_requires_fresh_gate(self):
        run = AdaptiveRun.start(route('BETAPOS-7', 'BETA_POS', 'smoke test sau deploy'))
        run.complete('load_context')
        self.assertTrue(self.gate(run)['allowed'])
        run.block('owner paused DEV', 'Q-ENV: DEV ready again?')
        run.resume('owner confirmed DEV ready', answered=('Q-ENV',))
        self.assertEqual(run.next_step().step_id, 'authorize_execution')
        self.assertIsNone(run.authorization)

    def test_G_contradicting_evidence_triggers_reassessment(self):
        run = AdaptiveRun.start(route('BETAPOS-7', 'BETA_POS', 'khách hàng phản ánh hóa đơn sai thuế', {'customer_report': 'chat://3'}),
                                {'expected_verified': True})
        run.add_hypothesis('H1', 'lỗi làm tròn thuế trong code')
        run.complete('load_issue_report')
        run.complete('collect_customer_evidence')
        run.complete('locate_root_cause_area', findings=[f('SRC-4', 'SOURCE_INFERENCE', 'SOURCE_CODE', supports=('H1',))])
        run.complete('assess_business_impact')
        run.conclude(Conclusion('LIKELY_BUG_UNVERIFIED', ('rounding suspected',), based_on=('H1',)))
        self.assertEqual(run.status, 'COMPLETED')
        run.add_finding(observed('OBS-6', statement='tenant cấu hình thuế 8% thay vì 10%', contradicts=('H1',),
                                 tags=('config',)))
        self.assertEqual((run.status, run.conclusion, run.hypotheses['H1']['status']), ('ACTIVE', None, 'REFUTED'))
        self.assertEqual(run.next_step().step_id, 'locate_root_cause_area')
        self.assertEqual(run.history[-1]['withdrawn_conclusion'], 'LIKELY_BUG_UNVERIFIED')
        run.complete('locate_root_cause_area')
        run.complete('assess_business_impact')
        with self.assertRaises(ContractError):
            run.conclude(Conclusion('LIKELY_BUG_UNVERIFIED', ('old',), based_on=('H1',)))
        new = conclude_triage(customer_report=None, discovery=None, expected=req_finding(), actual=run.findings,
                              config_or_data=run.findings[-1], control_matches_expected=True)
        run.conclude(new)
        self.assertEqual(run.conclusion.outcome, 'CONFIG_OR_DATA_ISSUE')

    def test_snapshot_persists_through_runstore(self):
        run = AdaptiveRun.start(route('BETAPOS-7', 'BETA_POS', 'smoke test sau deploy'))
        path = Path(run.save(self.tmp / 'runs'))
        self.assertTrue((path / 'ROUTING_DECISION.v1.json').is_file())
        self.assertEqual(json.loads((path / 'ADAPTIVE_REPORT.v1.json').read_text())['payload']['release_verdict'], 'NOT_EVALUATED')


class _AllowAll:
    """Hostile stub: pretends ActionPolicy allows everything. PROD must still be blocked."""
    def evaluate(self, ctx):
        from qc_harness.quality.safety.models import DecisionStatus, SafetyDecision
        return SafetyDecision(DecisionStatus.ALLOW, 'OK', 'stub', 'STUB')


def frontmatter(path):
    text = path.read_text(encoding='utf-8')
    head = text.split('---\n')[1]
    return dict(line.split(': ', 1) for line in head.strip().splitlines()), text


class DataImpactPhaseTests(_Fixture):
    """Scenario I: the data impact phase is mandatory and its depth is decided by code, not the host."""

    FULL_GOAL = 'test tính năng hoàn tiền đơn hàng'   # 'hoàn tiền' is a core value word
    LIGHT_GOAL = 'test tính năng đăng nhập theo FRS'

    def project_with_map(self, rows, config_words=()):
        root = Path(tempfile.mkdtemp(dir=self.tmp))
        (root / 'knowledge').mkdir()
        head = '| Mã | Thực thể | Giá trị? | Độ chín | Cập nhật |\n|---|---|---|---|---|\n'
        body = ''.join(f'| {code} | {name} | {value} | dùng được | 2026-11-05 |\n' for code, name, value in rows)
        (root / 'knowledge/data-flow-map.md').write_text(head + body, encoding='utf-8')
        if config_words:
            (root / 'knowledge/impact-config.yml').write_text(
                'version: 1\nvalue_words:\n' + ''.join(f'  - {w}\n' for w in config_words), encoding='utf-8')
        return root

    def feature_run(self, goal, facts=None):
        run = AdaptiveRun.start(route('BETAPOS-7', 'BETA_POS', goal, {'requirement_refs': 'FRS-M01'}),
                                dict({'expected_verified': True}, **(facts or {})))
        run.complete('load_context')
        run.complete('requirement_analysis', findings=[req_finding()])
        return run

    # ---------- depth: the project's map answers before any keyword ----------

    def test_map_decides_before_keywords(self):
        root = self.project_with_map([('E-01', 'Đơn hàng', 'không'), ('E-03', 'Ví xu', '**có**')])
        # A harmless-sounding goal still goes FULL because the map says the entity carries value.
        depth, why = impact_depth({'data_entities': ('E-03',)}, goal=self.LIGHT_GOAL, project_root=root, explain=True)
        self.assertEqual(depth, FULL)
        self.assertIn('data flow map', why)
        self.assertIn('E-03', why)
        # And the map saying 'no' is an answer, not a reason to keep guessing at words.
        depth, why = impact_depth({'data_entities': ('E-01',)}, goal=self.LIGHT_GOAL, project_root=root, explain=True)
        self.assertEqual((depth, 'data flow map' in why), (LIGHT, True))

    def test_entity_missing_from_map_falls_back_to_keywords(self):
        root = self.project_with_map([('E-01', 'Đơn hàng', 'không')], config_words=('ví xu', 'công nợ'))
        depth, why = impact_depth({'data_entities': ('E-99 unknown',)}, goal='test tách đơn dùng ví xu',
                                  project_root=root, explain=True)
        self.assertEqual(depth, FULL)
        self.assertIn('value word', why)

    def test_unreadable_value_cell_leans_full(self):
        root = self.project_with_map([('E-07', 'Thứ gì đó', 'TODO')])
        self.assertEqual(impact_depth({'data_entities': ('E-07',)}, goal=self.LIGHT_GOAL, project_root=root), FULL)

    def test_no_map_falls_back_to_keywords(self):
        empty = Path(tempfile.mkdtemp(dir=self.tmp))
        self.assertEqual(impact_depth({'data_entities': ('E-03',)}, goal=self.LIGHT_GOAL, project_root=empty), LIGHT)
        self.assertEqual(impact_depth({'data_entities': ('E-03',)}, goal=self.FULL_GOAL, project_root=empty), FULL)

    # ---------- depth: keywords, the fallback ----------

    def test_core_words_are_generic_business_specific_ones_live_in_the_project(self):
        self.assertEqual(impact_depth(goal=self.LIGHT_GOAL), LIGHT)
        self.assertEqual(impact_depth(goal='đổi màu nút trên màn danh sách'), LIGHT)
        for goal in ('test tính năng hoàn tiền', 'kiểm tra payment gateway', 'sửa số dư ví tiền',
                     'kiem tra ton kho sau khi huy don'):
            self.assertEqual(impact_depth(goal=goal), FULL, goal)
        # 'ví xu' is this business's word for its coin wallet: core must not know it...
        self.assertEqual(impact_depth(goal='test tách đơn dùng ví xu'), LIGHT)
        # ...the project's impact-config.yml does.
        root = self.project_with_map([], config_words=('ví xu',))
        for goal in ('test tách đơn dùng ví xu', 'test tach don dung vi xu'):   # with and without diacritics
            self.assertEqual(impact_depth(goal=goal, project_root=root), FULL, goal)

    def test_one_syllable_word_needs_its_diacritics(self):
        """Folding is what makes 'vi xu' find 'ví xu'; on one syllable it also makes 'tiền' find 'tiến'."""
        self.assertEqual([w for w in CORE_VALUE_WORDS if _needs_diacritics(w)], ['tiền'])
        # Các ca đụng nhau sau khi bỏ dấu — phải LIGHT, cả bản có dấu lẫn không dấu.
        for goal in ('cập nhật tiến độ sprint', 'cap nhat tien do sprint',
                     'sửa tiện ích lọc danh sách', 'sua tien ich loc danh sach',
                     'thêm điểm đến trên bản đồ', 'them diem den tren ban do',
                     'xem quan điểm BA về luồng này', 'xem quan diem BA ve luong nay',
                     'phân quyền theo chi nhánh', 'phan quyen theo chi nhanh'):
            self.assertEqual(impact_depth(goal=goal), LIGHT, goal)
        # 'tiền' đúng dấu thì vẫn bắt được.
        self.assertEqual(impact_depth(goal='sửa tiền của đơn'), FULL)
        # Từ ≥2 âm tiết vẫn khớp sau khi bỏ dấu — đây là thứ không được làm mất.
        for goal in ('test hoàn tiền', 'test hoan tien', 'sửa số dư ví tiền', 'sua so du vi tien',
                     'kiểm tra tồn kho', 'kiem tra ton kho', 'sửa thanh toán của đơn',
                     'sua thanh toan cua don'):
            self.assertEqual(impact_depth(goal=goal), FULL, goal)

    def test_money_phrases_cover_what_the_one_syllable_rule_gives_up(self):
        """'tiền' phải đúng dấu, nên các cụm 2 âm tiết là thứ bắt được bản gõ không dấu."""
        for goal in ('sửa số tiền của đơn', 'sua so tien cua don',
                     'kiểm tra tiền hàng sau khi sửa', 'kiem tra tien hang sau khi sua',
                     'khách trả tiền thiếu', 'khach tra tien thieu',
                     'thu tiền của đại lý', 'thu tien cua dai ly',
                     'tính tiền thừa khi hủy', 'tinh tien thua khi huy',
                     'thanh toán tiền mặt', 'thanh toan tien mat'):
            self.assertEqual(impact_depth(goal=goal), FULL, goal)
        # Và vẫn không bắt oan những chữ chỉ giống nhau sau khi bỏ dấu.
        for goal in ('cập nhật tiến độ sprint', 'cap nhat tien do sprint', 'sua tien ich loc danh sach',
                     'tiến trình xử lý đơn', 'tien trinh xu ly don'):
            self.assertEqual(impact_depth(goal=goal), LIGHT, goal)

    def test_five_broad_words_are_gone_but_nothing_real_is_lost(self):
        for word in ('permission', 'quyền', 'điểm', 'discount', 'chiết khấu'):
            self.assertNotIn(word, CORE_VALUE_WORDS, word)
        # Task thật về quyền vẫn FULL qua đường khai risk_domains.
        self.assertEqual(impact_depth({'risk_domains': ('PERMISSION',)}, goal='phân quyền theo chi nhánh'), FULL)
        # Và chiết khấu vẫn FULL khi map nói thực thể đó mang giá trị.
        root = self.project_with_map([('E-01', 'Đơn hàng', 'có')])
        depth, why = impact_depth({'data_entities': ('E-01',)}, goal='sửa chiết khấu dòng trên đơn',
                                  project_root=root, explain=True)
        self.assertEqual(depth, FULL)
        self.assertIn('data flow map', why)

    def test_project_words_follow_the_same_matching_rule(self):
        # 2 âm tiết: khớp cả khi không dấu. 1 âm tiết có dấu: phải đúng dấu.
        root = self.project_with_map([], config_words=('ví xu', 'xu'))
        for goal in ('test tách đơn dùng ví xu', 'test tach don dung vi xu'):
            self.assertEqual(impact_depth(goal=goal, project_root=root), FULL, goal)
        # 'xu' một âm tiết không dấu nên vẫn khớp folded — nhưng nó bắt cả 'xuất', 'xuống'.
        # Ghi lại hành vi này để dự án biết: từ một âm tiết trong impact-config là dao hai lưỡi.
        self.assertEqual(impact_depth(goal='xuat file excel', project_root=root), FULL)
        # Từ một âm tiết CÓ dấu thì được bảo vệ như bộ core.
        strict = self.project_with_map([], config_words=('phí',))
        self.assertEqual(impact_depth(goal='sửa phí ship', project_root=strict), FULL)
        self.assertEqual(impact_depth(goal='sua phi ship', project_root=strict), LIGHT)

    def test_an_entity_code_written_in_bold_is_still_read(self):
        """Mot map viet `| **E-01** |` tung parse ra RONG, va rong khong phan biet duoc voi "du an
        khong co map" — tuc luat "map truoc tu khoa" tat trong im lang, khong ai biet."""
        root = Path(tempfile.mkdtemp(dir=self.tmp))
        (root / 'knowledge').mkdir()
        (root / 'knowledge/data-flow-map.md').write_text(
            '| Mã | Thực thể | Giá trị? | Độ chín | Cập nhật |\n|---|---|---|---|---|\n'
            '| **E-01** | Đơn bán hàng | **có** | sơ khai | 2026-11-05 |\n'
            '| `E-02` | Màn hình tra cứu | không | sơ khai | 2026-11-05 |\n', encoding='utf-8')
        self.assertEqual(map_value_entities(root), {'E-01': True, 'E-02': False})
        self.assertEqual(impact_depth({'data_entities': ('E-01',)}, goal=self.LIGHT_GOAL, project_root=root), FULL)
        self.assertEqual(impact_depth({'data_entities': ('E-02',)}, goal=self.LIGHT_GOAL, project_root=root), LIGHT)

    def test_declared_facts_outrank_everything(self):
        self.assertEqual(impact_depth({'high_risk': True}, goal=self.LIGHT_GOAL), FULL)
        self.assertEqual(impact_depth({'value_entities': ('E-03',)}, goal=self.LIGHT_GOAL), FULL)
        self.assertEqual(impact_depth({'risk_domains': ('LOYALTY',)}, goal=self.LIGHT_GOAL), FULL)
        # Even against a map that says the entity is harmless.
        root = self.project_with_map([('E-01', 'Đơn hàng', 'không')])
        self.assertEqual(impact_depth({'high_risk': True, 'data_entities': ('E-01',)}, project_root=root), FULL)

    # ---------- the step itself ----------

    def test_step_is_unconditional_in_the_three_workflows(self):
        for task_type in ('FEATURE_TEST', 'BUG_RETEST', 'REGRESSION_TEST'):
            steps = PLAYBOOKS[task_type]
            ids = [s.step_id for s in steps]
            self.assertIn(IMPACT_STEP, ids, task_type)
            step = next(s for s in steps if s.step_id == IMPACT_STEP)
            self.assertEqual(step.when, (), f'{task_type}: impact must not be conditional')
            self.assertEqual(step.skill, 'pam-qc-data-impact')
        retest = [s.step_id for s in PLAYBOOKS['BUG_RETEST']]
        self.assertLess(retest.index(IMPACT_STEP), retest.index('authorize_execution'), 'impact before execution')
        self.assertEqual(retest[-2], 'assess_regression_risk', 'regression cross-check stays at the end')

    def test_cannot_be_skipped_and_refusal_leaves_run_untouched(self):
        run = self.feature_run(self.LIGHT_GOAL)
        with self.assertRaises(ContractError):      # no jumping past the phase
            run.complete('test_design')
        with self.assertRaises(ContractError):      # and not closing it empty either
            run.complete(IMPACT_STEP)
        self.assertEqual(run.next_step().step_id, IMPACT_STEP)
        self.assertNotIn(IMPACT_STEP, run.done)
        self.assertNotIn('data_entities', run.facts, 'a refused step must not leave facts behind')

    def test_light_task_needs_four_facts_and_full_task_needs_seven(self):
        light = self.feature_run(self.LIGHT_GOAL)
        row = next(r for r in light.plan() if r['step'] == IMPACT_STEP)
        self.assertEqual((row['impact_depth'], row['state']), (LIGHT, 'PENDING'))
        self.assertEqual(tuple(row['requires']), IMPACT_FACTS[LIGHT])
        self.assertTrue(row['impact_reason'])
        light.complete(IMPACT_STEP, impact_facts_light())
        self.assertEqual(light.history[-1]['impact_depth'], LIGHT)

        full = self.feature_run(self.FULL_GOAL)
        row = next(r for r in full.plan() if r['step'] == IMPACT_STEP)
        self.assertEqual((row['impact_depth'], tuple(row['requires'])), (FULL, IMPACT_FACTS[FULL]))
        with self.assertRaises(ContractError):      # light-sized declaration on a money task
            full.complete(IMPACT_STEP, impact_facts_light())
        full.complete(IMPACT_STEP, impact_facts_full())
        self.assertEqual(full.history[-1]['impact_depth'], FULL)
        self.assertEqual(full.next_step().step_id, 'test_design')  # impact_assessment skipped: high_risk unset

    def test_declaring_a_value_entity_raises_the_depth_at_the_step(self):
        """A task that looks harmless but turns out to touch a wallet must deepen, not pass shallow."""
        run = self.feature_run(self.LIGHT_GOAL)
        with self.assertRaises(ContractError):
            run.complete(IMPACT_STEP, dict(impact_facts_light(), value_entities=('E-03',)))
        run.complete(IMPACT_STEP, dict(impact_facts_full(), value_entities=('E-03',)))
        self.assertEqual(run.history[-1]['impact_depth'], FULL)

    def test_open_questions_may_be_empty_but_must_be_declared(self):
        run = self.feature_run(self.FULL_GOAL)
        without = {k: v for k, v in impact_facts_full().items() if k != 'open_questions'}
        with self.assertRaises(ContractError):
            run.complete(IMPACT_STEP, without)
        run.complete(IMPACT_STEP, dict(without, open_questions=()))   # empty is a valid answer
        self.assertEqual(run.history[-1]['impact_depth'], FULL)

    def test_run_log_measures_depth_phases_and_refusals(self):
        """Luật của owner: kiểm soát không được làm chậm. Muốn biết thì phải đo, không đoán."""
        run = self.feature_run(self.FULL_GOAL)
        with self.assertRaises(ContractError):
            run.complete(IMPACT_STEP)                                   # thiếu fact
        with self.assertRaises(ContractError):
            run.complete(IMPACT_STEP, impact_facts_full(evidence_checked='done'))   # evidence rỗng nghĩa
        with self.assertRaises(ContractError):
            run.complete('test_design')                                 # nhảy bước
        run.complete(IMPACT_STEP, impact_facts_full())

        log = run.run_log()
        self.assertEqual(log['impact_depth'], FULL)
        self.assertEqual(log['gate_refusals'], 3)
        self.assertEqual(log['gate_refusals_by_method'], {'complete': 3})
        self.assertEqual((log['steps_done'], log['steps_in_playbook']), (3, len(PLAYBOOKS['FEATURE_TEST'])))
        self.assertIn(IMPACT_STEP, [p['phase'] for p in log['phases']])
        self.assertEqual(sum(1 for p in log['phases'] if p['phase'] == 'REFUSED'), 3)
        self.assertGreaterEqual(log['total_seconds'], 0)
        self.assertTrue(all(p['seconds'] >= 0 for p in log['phases']))
        # Log đi theo báo cáo, không phải một kênh riêng ai cũng phải nhớ bật.
        self.assertEqual(run.report()['run_log']['gate_refusals'], 3)

    def test_run_log_on_a_light_run_has_no_refusals(self):
        run = self.feature_run(self.LIGHT_GOAL)
        run.complete(IMPACT_STEP, impact_facts_light())
        log = run.run_log()
        self.assertEqual((log['impact_depth'], log['gate_refusals'], log['gate_refusals_by_method']),
                         (LIGHT, 0, {}))

    # ---------- evidence_checked: sources with results, not an affirmation ----------

    def test_evidence_checked_must_name_sources_and_what_each_gave(self):
        bad = [
            'checked',                                              # a bare word
            '',                                                     # empty
            'done',
            ('reports/run.md', 'logs/x.md'),                        # sources with no results
            {'reports/run.md': ''},                                 # result missing
            {'reports/run.md': 'yes'},                              # result says nothing
            {'reports/run.md': 'đã tra'},
            {'': 'tìm thấy D16 PASS'},                              # source missing
            {'tôi đã xem qua': 'không thấy gì'},                    # source not findable again
            {},                                                     # empty mapping
            # Ca 06: thieu pha 1 — quet TEN FILE toan du an theo mau. Mot danh sach thu muc co dinh
            # da bo sot bang chung that HAI LAN trong cung mot phien, nen pha nay la bat buoc.
            {'reports/run.md': 'tìm thấy D16 PASS', 'logs/': 'không có gì'},
            # Co dong scan nhung khong noi QUET RA BAO NHIEU FILE: khong phan biet duoc
            # "quet ra 0 file" voi "chua quet".
            {'scan:reports|evidence|EXEC-*|*REPORT*': 'đã quét theo mẫu', 'reports/run.md': 'tìm thấy D16 PASS'},
        ]
        for value in bad:
            run = self.feature_run(self.LIGHT_GOAL)
            with self.assertRaises(ContractError, msg=repr(value)) as caught:
                run.complete(IMPACT_STEP, impact_facts_light(evidence_checked=value))
            self.assertIn('evidence_checked', str(caught.exception))
            self.assertNotIn(IMPACT_STEP, run.done)

        # Moi gia tri hop le phai mang pha 1 (dong scan: … kem SO FILE khop) + it nhat mot nguon pha 2.
        S = ('scan:reports|evidence|EXEC-*|*REPORT*', 'quét toàn dự án: 14 file khớp')
        good = [
            {S[0]: S[1], 'reports/run_2026-11-04.md': 'tìm thấy D16/D17 PASS', 'logs/': 'không có gì'},
            {S[0]: S[1], 'TestCase/03_order_creation/test_cases.md': 'TC-SPLIT-003 vẫn NOT_RUN'},
            {S[0]: S[1], 'memory:project': 'hai endpoint sửa đơn khác nhau'},
            {S[0]: S[1], 'ALPHA-1503': 'comment 13138 đã ghi caveat nguồn gốc đơn'},
            [(S[0], S[1]), ('reports/run.md', 'không thấy case nào về sửa giảm')],
            [{'source': S[0], 'result': S[1]}, {'source': 'logs/2026-11-04.md', 'result': 'có đo huỷ đơn con'}],
            # Quet ra 0 file VAN la mot ket qua hop le — con so moi la thu phai co.
            {S[0]: 'quét toàn dự án: 0 file khớp', 'logs/': 'không có gì'},
            # Chi co pha 1, khong co nguon pha 2 nao: hop le khi pha 1 ra 0 file.
            {S[0]: 'quét toàn dự án: 0 file khớp'},
        ]
        for value in good:
            run = self.feature_run(self.LIGHT_GOAL)
            run.complete(IMPACT_STEP, impact_facts_light(evidence_checked=value))
            self.assertIn(IMPACT_STEP, run.done, repr(value))


class ReviewerGateTests(_Fixture):
    """Scenario J: reviewer gate chỉ bắt buộc ở FULL, tối đa một vòng trả lại, không treo task."""

    REVIEW = dict(reviewer_id='qc-b', case_author='qc-a', reviewed=('impact-analysis.md', 'test_cases.md'),
                  reviewer_invocation='agent_01K9F2PQ3M', misclassified=())

    def full_run_at_review(self):
        run = AdaptiveRun.start(route('BETAPOS-7', 'BETA_POS', 'test tính năng hoàn tiền đơn hàng',
                                      {'requirement_refs': 'FRS-M01'}), {'expected_verified': True})
        run.complete('load_context')
        run.complete('requirement_analysis', findings=[req_finding()])
        run.complete(IMPACT_STEP, impact_facts_full())
        run.complete('test_design')
        return run

    def test_skipped_at_light_depth(self):
        run = AdaptiveRun.start(route('BETAPOS-7', 'BETA_POS', 'test tính năng đăng nhập theo FRS',
                                      {'requirement_refs': 'FRS-M01'}), {'expected_verified': True})
        run.complete('load_context')
        run.complete('requirement_analysis', findings=[req_finding()])
        run.complete(IMPACT_STEP, impact_facts_light())
        self.assertEqual({r['step']: r['state'] for r in run.plan()}[REVIEW_STEP], 'SKIPPED')
        run.complete('test_design')
        self.assertNotEqual(run.next_step().step_id, REVIEW_STEP, 'LIGHT dùng self-check, không gate')
        self.assertFalse(run.report()['case_review']['required'])

    def test_mandatory_at_full_depth_and_cannot_be_jumped(self):
        run = self.full_run_at_review()
        self.assertEqual(run.next_step().step_id, REVIEW_STEP)
        with self.assertRaises(ContractError):
            run.complete('conclude')
        self.assertTrue(run.report()['case_review']['required'])

    def test_declaration_must_be_complete_and_independent(self):
        run = self.full_run_at_review()
        for facts in ({**self.REVIEW, 'review_verdict': ACCEPT},                        # thiếu gaps
                      {**self.REVIEW, 'review_verdict': 'LGTM', 'gaps': ()},            # verdict lạ
                      {**self.REVIEW, 'reviewer_id': 'qc-a', 'review_verdict': ACCEPT, 'gaps': ()},  # tự review
                      {**self.REVIEW, 'review_verdict': NEEDS_REVISION, 'gaps': ()}):   # trả lại mà không nêu gì
            with self.assertRaises(ContractError, msg=repr(facts)):
                run.complete(REVIEW_STEP, facts)
            self.assertNotIn(REVIEW_STEP, run.done)
        run.complete(REVIEW_STEP, {**self.REVIEW, 'review_verdict': ACCEPT, 'gaps': ()})
        self.assertEqual(run.report()['case_review']['verdict'], ACCEPT)

    def test_invocation_must_prove_the_reviewer_actually_ran_somewhere(self):
        """Đổi nhãn vai không tạo độc lập; một lần gọi thật thì tra lại được."""
        run = self.full_run_at_review()
        for invocation in ('', 'subagent', 'reviewer', 'agent', 'self', 'đã gọi', 'da goi', 'manual', 'short'):
            with self.assertRaises(ContractError, msg=repr(invocation)):
                run.complete(REVIEW_STEP, {**self.REVIEW, 'review_verdict': ACCEPT, 'gaps': (),
                                           'reviewer_invocation': invocation})
            self.assertNotIn(REVIEW_STEP, run.done)
        for invocation in ('agent_01K9F2PQ3M', 'artifacts/qc_runs/RUN-2026-11-05/reviewer.json',
                           'task:7f3c9b12', 'local_8ad31e'):
            fresh = self.full_run_at_review()
            fresh.complete(REVIEW_STEP, {**self.REVIEW, 'review_verdict': ACCEPT, 'gaps': (),
                                         'reviewer_invocation': invocation})
            self.assertEqual(fresh.report()['case_review']['reviewer_invocation'], invocation)
            self.assertEqual(fresh.report()['case_review']['reviewer_id'], 'qc-b')

    def test_reviewer_must_declare_whether_anything_was_misclassified(self):
        """Hai lỗi phân loại hay gặp: UX log thành bug, và expected dựa trên điểm chưa xác nhận."""
        run = self.full_run_at_review()
        without = {k: v for k, v in self.REVIEW.items() if k != 'misclassified'}
        with self.assertRaises(ContractError):
            run.complete(REVIEW_STEP, {**without, 'review_verdict': ACCEPT, 'gaps': ()})
        # Rỗng là một câu trả lời hợp lệ: đã soát, không thấy gì.
        run.complete(REVIEW_STEP, {**self.REVIEW, 'review_verdict': ACCEPT, 'gaps': ()})
        self.assertEqual(run.report()['case_review']['misclassified'], [])

    def test_misclassified_items_travel_with_the_report(self):
        run = self.full_run_at_review()
        found = ('F-2: UX nhưng đã log ALPHA-9', 'F-5: expected dựa trên GAP chưa có trả lời')
        run.complete(REVIEW_STEP, {**self.REVIEW, 'review_verdict': NEEDS_REVISION,
                                   'gaps': ('E-03 thiếu case ở Báo cáo',), 'misclassified': found})
        self.assertEqual(tuple(run.report()['case_review']['misclassified']), found)

    def test_one_return_reopens_design_and_the_second_carries_gaps_instead_of_blocking(self):
        run = self.full_run_at_review()
        run.complete(REVIEW_STEP, {**self.REVIEW, 'review_verdict': NEEDS_REVISION,
                                   'gaps': ('E-03: không có case ở Báo cáo Xu',)})
        self.assertEqual((run.next_step().step_id, run.review_returns), ('test_design', 1))
        self.assertNotIn(REVIEW_STEP, run.done)

        run.complete('test_design')
        run.complete(REVIEW_STEP, {**self.REVIEW, 'review_verdict': NEEDS_REVISION,
                                   'gaps': ('E-03: vẫn thiếu case lịch sử ví',)})
        # Hết quota: task đi tiếp, thiếu sót vào báo cáo — reviewer không được chặn QC mãi.
        self.assertEqual(run.review_returns, 1)
        self.assertIn(REVIEW_STEP, run.done)
        self.assertNotEqual(run.next_step().step_id, 'test_design')
        report = run.report()
        self.assertEqual(report['case_review']['unresolved_gaps'], ['E-03: vẫn thiếu case lịch sử ví'])
        self.assertEqual(report['run_log']['review_returns'], 1)

class FindingClassificationTests(unittest.TestCase):
    """Phần D: bốn loại phát hiện, mỗi loại một đích, và ràng buộc kiểm ở tầng code."""

    CONFLICT = dict(finding_id='F-1', finding_class='CONFLICT', description='Văn bản ghi Z=45, hiệu lực 49',
                    evidence=('[doc] BR-S02', '[confirmed CF-02]'), entities=('E-03',),
                    consumption_points=('checkout App', 'Báo cáo Xu'), risk='sai trần tiêu xu trên mọi đơn',
                    question='Z là 45 hay 49, bản nào còn hiệu lực?', blocks_cases=('TC-01', 'TC-04'))
    GAP = dict(finding_id='F-3', finding_class='GAP', description='Không có spec cho sửa đơn tách có xu',
               evidence=('[observed EV-02]',), entities=('E-02', 'E-03'), consumption_points=('ví', 'công nợ'),
               risk='không có oracle cho cả nhóm case sửa đơn', question='xu phải hạ về trần mới hay chặn sửa?',
               blocks_cases=('TC-14',))
    UX = dict(finding_id='F-2', finding_class='UX', description='Panel thanh toán không hiện dòng Ví xu',
              evidence=('EV-10',), priority='TRUNG', screenshot='reports/evidence/D20f.png')
    BUG = dict(finding_id='F-4', finding_class='BUG', description='Sửa giảm không tính lại xu',
               evidence=('[observed EV-04]',), entities=('E-01', 'E-03'), risk='khách trả thiếu 1.250.000đ',
               jira_key='ALPHA-1506')

    def test_four_classes_and_each_keeps_its_own_required_fields(self):
        self.assertEqual(FINDING_CLASSES, ('BUG', 'CONFLICT', 'GAP', 'UX'))
        for spec in (self.CONFLICT, self.GAP, self.UX, self.BUG):
            self.assertEqual(Classified(**spec).finding_class, spec['finding_class'])

    def test_conflict_needs_two_sides_and_gap_needs_the_full_question_shape(self):
        with self.assertRaises(ContractError):      # một nguồn thì không phải mâu thuẫn
            Classified(**{**self.CONFLICT, 'evidence': ('[doc] BR-S02',)})
        for field in ('entities', 'consumption_points', 'risk', 'question'):
            with self.assertRaises(ContractError, msg=field):
                Classified(**{**self.GAP, field: () if field in {'entities', 'consumption_points'} else ''})

    def test_ux_is_never_a_bug_ticket_and_never_a_question(self):
        with self.assertRaises(ContractError):
            Classified(**{**self.UX, 'jira_key': 'ALPHA-9'})
        with self.assertRaises(ContractError):
            Classified(**{**self.UX, 'question': 'nên đổi thế nào?'})
        with self.assertRaises(ContractError):      # "khó dùng" không review được dạng chữ
            Classified(**{**self.UX, 'screenshot': ''})
        with self.assertRaises(ContractError):
            Classified(**{**self.UX, 'priority': 'URGENT'})
        # Và câu hỏi cho BA/PO không được mang mã bug.
        with self.assertRaises(ContractError):
            Classified(**{**self.GAP, 'jira_key': 'ALPHA-9'})

    def test_proposal_stays_empty_because_the_rule_is_not_qcs_to_decide(self):
        for spec in (self.CONFLICT, self.GAP):
            with self.assertRaises(ContractError, msg=spec['finding_id']):
                Classified(**{**spec, 'proposal': 'nên hạ xu về trần mới'})

    def test_only_dependent_cases_are_blocked(self):
        records = [Classified(**self.CONFLICT), Classified(**self.GAP), Classified(**self.UX),
                   Classified(**self.BUG)]
        self.assertEqual(blocked_cases(records),
                         {'TC-01': ['F-1'], 'TC-04': ['F-1'], 'TC-14': ['F-3']})
        # Case không phụ thuộc câu hỏi nào thì không có trong map ⇒ chạy bình thường.
        self.assertNotIn('TC-02', blocked_cases(records))
        # UX và BUG không chặn case nào: chúng không phải câu hỏi đang chờ trả lời.
        self.assertEqual(blocked_cases([Classified(**self.UX), Classified(**self.BUG)]), {})

    def test_summary_surfaces_the_two_mistakes_a_reviewer_looks_for(self):
        records = [Classified(**self.CONFLICT), Classified(**self.UX), Classified(**self.BUG),
                   Classified(**{**self.GAP, 'finding_id': 'F-9', 'blocks_cases': ()})]
        summary = classification_summary(records)
        self.assertEqual(summary['counts'], {'BUG': 1, 'CONFLICT': 1, 'GAP': 1, 'UX': 1})
        self.assertEqual(summary['questions_without_blocked_cases'], ['F-9'])
        self.assertEqual(summary['ux_logged_as_bug'], [])



@unittest.skip("needs a live deployment")
class ClaudeSkillCompatibilityTests(unittest.TestCase):
    """Scenario H: Claude Code discovers `.claude/skills/<name>/SKILL.md`; wrapper must track canonical."""
    WRAPPER = ROOT / '.claude/skills/qc/SKILL.md'
    CANONICAL = ROOT / '.agents/skills/qc/SKILL.md'
    DOC = ROOT / 'docs/qc-v3/ADAPTIVE_TASK_ROUTING.md'

    def links(self, path):
        return [(path.parent / m).resolve() for m in re.findall(r'\]\(([^)#]+\.md)\)', path.read_text(encoding='utf-8'))]

    def test_wrapper_discoverable_and_points_to_canonical(self):
        meta, _ = frontmatter(self.WRAPPER)
        canon, _ = frontmatter(self.CANONICAL)
        self.assertEqual(meta['name'], canon['name'])
        self.assertEqual(meta['description'], canon['description'], 'wrapper/canonical description drift')
        self.assertIn(self.CANONICAL.resolve(), self.links(self.WRAPPER))
        self.assertIn(self.DOC.resolve(), self.links(self.WRAPPER))

    def test_all_claude_wrapper_links_resolve(self):
        for wrapper in (ROOT / '.claude/skills').glob('*/SKILL.md'):
            for link in self.links(wrapper):
                self.assertTrue(link.is_file(), f'{wrapper}: broken link {link}')

    def test_wrapper_is_thin_not_a_second_source(self):
        _, wrapper = frontmatter(self.WRAPPER)
        _, canonical = frontmatter(self.CANONICAL)
        self.assertNotIn('## Adaptive routing', wrapper)
        self.assertLess(len(wrapper), len(canonical))
        self.assertNotIn('Route theo nhu cầu: intake', wrapper + canonical)  # old linear-only instruction removed

    def test_canonical_instruction_reflects_code_contract(self):
        _, canonical = frontmatter(self.CANONICAL)
        doc = self.DOC.read_text(encoding='utf-8')
        self.assertIn('python3 -m qc_harness.qc_team route', canonical)
        self.assertIn(self.DOC.resolve(), self.links(self.CANONICAL))
        for task_type in TASK_TYPES:
            self.assertIn(task_type, canonical)
            self.assertIn(task_type, doc)

    def test_playbook_skills_exist_canonically(self):
        names = {s.skill for steps in PLAYBOOKS.values() for s in steps if s.skill}
        for name in names:
            self.assertTrue((ROOT / '.agents/skills' / name / 'SKILL.md').is_file(), name)


if __name__ == '__main__':
    unittest.main()
