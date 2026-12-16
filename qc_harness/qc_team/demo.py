"""Executable synthetic walkthrough; no connector/browser/application calls."""
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import uuid
from .models import TaskManifest, SourceRef, Clarification, ImpactEdge, Case, Preflight, Evidence, Result, Review, Handoff, now, digest
from .gates import intake, scope_impact, plan_gate, cases_gate, preflight_gate, PREFLIGHT_CHECKS, PLAN_KEYS, GateDecision, report_gate, handoff_gate
from .evidence import validate_result, coverage
from qc_harness.state.projects import _load_context
from .storage import RunStore
from .workflow import Workflow
from .provenance import ProjectRegistry


def sample(project=None, task_type='FEATURE_TEST'):
    meta = ProjectRegistry().resolve(project or sorted(_load_context()['projects'])[0])
    ts = now()
    task = TaskManifest('DEMO-' + task_type, meta['project_id'], meta['project_root'], meta['jira_project_key'],
                        'Synthetic fixture: bounded voucher behavior', task_type, ('voucher',), ('real application',),
                        ('fixture-role',), 'OFFLINE', 'OFFLINE', ('SYNTHETIC-R1',), ('synthetic only; no external effects',), (), 'fixture-lead', ts)
    # Fixture metadata encodes a contract precondition, NOT a real PO approval or grant.
    source = SourceRef('SYNTHETIC-R1', 'REQUIREMENT', task.project_id, 'fixture:qc-v3', 'rule:1', 'fixture-v1', digest('fixture:input 2 -> output 4'), ts,
                       'SYNTHETIC_TEST_CONTRACT', 'HIGH', 'VERIFIED_FACT', 'APPROVED', ts, ('voucher',))
    case = Case('SYNTHETIC-TC1', task.project_id, '1', ('SYNTHETIC-R1',), 'Synthetic double', ('fixture loaded',), 'fixture-role',
                'fixture:input=2', ('call local double(2)', 'compare exact value'), '4', (source.source_id,), 'MODEL', 'OFFLINE', 'P2', author_id='fixture-designer', oracle_status='CONFIRMED', techniques=('EP',))
    discovery = [{'channel': x, 'status': 'UNAVAILABLE', 'reason': 'offline fixture, no live readback'} for x in ('JIRA_EXACT', 'THREAD_LATEST', 'SOURCE_REGISTER', 'BASELINE_CR_FRS', 'USER_CORRECTIONS')]
    discovery[-2] = {'channel': 'BASELINE_CR_FRS', 'status': 'FOUND', 'source_ref': source.source_id}
    if task_type == 'EXPLORATORY':
        discovery.append({'channel': 'CHARTER', 'status': 'FOUND', 'objective': 'observe local fixture transformation', 'side_effect_limit': 'none'})
    edge = ImpactEdge('fixture-input', 'fixture', 'fixture-output', 'DIRECT', 'local function output', (source.source_id,), 'HIGH', 'LOW', 'VERIFIED_FACT')
    return task, source, case, discovery, edge


def run_demo(output, project=None, task_type='FEATURE_TEST'):
    task, source, case, discovery, edge = sample(project, task_type)
    store = RunStore(output)
    run_id = 'offline-' + uuid.uuid4().hex[:12]
    run_root = store.create_run(task.project_id, task.task_id, run_id)
    relative = str(run_root.relative_to(store.root))
    session = 'session-' + uuid.uuid4().hex[:8]
    workflow = Workflow(task.task_id)
    workflow.transition('DISCOVERY')
    question = Clarification('Q1', 'Which bounded fixture scope?', 'BLOCKING', (source.source_id,), ('voucher',), ('fixture only',))
    ambiguous = intake(task, discovery, (question,))
    workflow.transition('SOURCE_RECONCILIATION')
    workflow.transition('CLARIFICATION')
    # The demo resolves only its own fixture scope; no real decision/approval is issued.
    resolved = replace(question, answer='synthetic fixture only', decision_ref='fixture:demo-definition')
    workflow.transition('SCOPE_READY', intake(task, discovery, (resolved,), task.scope, (source,)))
    workflow.transition('IMPACT_ANALYZED', scope_impact(task, (edge,)))
    plan = {k: [] for k in PLAN_KEYS}
    plan.update(test_data='fixture:2', risks=['fixture only'], priority='P2', objective=task.goal, test_basis=[source.source_id], version='fixture-v1', included=list(task.scope), layers=['MODEL'], roles=['fixture-role'], environment='OFFLINE', fixture='fixture:2', strategy='exact equality', stop_resume='stop on mismatch', reporting='offline only', approval='NO_LIVE_APPROVAL_REQUESTED')
    def review(payload):
        return Review('deterministic-fixture-validator', 'fixture-designer', digest(payload), 'ACCEPT', (), (), ('fixture:demo-definition',), now())
    workflow.transition('PLAN_REVIEWED', plan_gate(plan, review(plan), task.task_id))
    workflow.transition('CASES_REVIEWED', cases_gate((case,), (source,), review([asdict(case)]), task.task_id))
    preflight = Preflight(run_id, session, task.task_id, task.project_id, 'OFFLINE', 'fixture:local', 'fixture', 'fixture-v1', 'fixture-role', 'none', 'fixture-schema-v1', 'NO_UI', 'fixture:2', 'LOCAL_ONLY', {k: 'VERIFIED' for k in PREFLIGHT_CHECKS}, (source.source_id,), now())
    workflow.transition('EXECUTION_READY', preflight_gate(preflight, session))
    workflow.transition('RUNNING', preflight_gate(preflight, session))
    actual = 2 * 2
    assert str(actual) == case.expected
    payload = {'operation': 'local double(2)', 'expected': case.expected, 'actual': str(actual), 'scope': 'SYNTHETIC_MODEL_ONLY'}
    proof = json.dumps(payload, sort_keys=True).encode()
    (run_root / 'assertion.json').write_bytes(proof)
    evidence = Evidence('E1', run_id, session, task.task_id, task.project_id, preflight.build, 'assertion.json', hashlib.sha256(proof).hexdigest(), now(), 'SYNTHETIC_ASSERTION', case.case_id, case.revision, preflight.fingerprint())
    result = Result(run_id, session, task.task_id, task.project_id, case.case_id, case.revision, 'AUTOMATION_CODE_VALIDATION', 'PASS', case.expected, str(actual), ('local double(2)', 'exact comparison'), ('E1',), now(), True, True, 'no side effects')
    result_review = review(asdict(result))
    decision = validate_result(result, case, preflight, (evidence,), run_root, session, result_review, (source,), review([asdict(case)]))
    workflow.transition('RESULT_REVIEW', decision)
    summary = coverage(case.requirement_ids, (case,), (result,), (decision,))
    workflow.transition('REPORTED', report_gate(summary, review(summary), task.task_id))
    handoff = Handoff(task.task_id, 1, ('synthetic pipeline executed',), ('application execution NOT_RUN', 'Jira/Drive readback NOT_RUN', 'real independent review NOT_RUN'),
                      ('fixture scope only',), (), ('E1',), ('synthetic source is not product authority',), ('revalidate real task and environment',), digest(summary), ('sources', 'session', 'environment', 'build', 'approval'), now())
    workflow.transition('HANDOFF', handoff_gate(handoff, summary))
    artifacts = {'TASK_MANIFEST': asdict(task), 'SOURCE_REGISTER': [asdict(source)], 'CLARIFICATIONS': {'before': asdict(question), 'after': asdict(resolved), 'ambiguous_gate': asdict(ambiguous)},
                 'IMPACT_GRAPH': [asdict(edge)], 'TEST_PLAN': plan, 'TEST_CASES': [asdict(case)], 'PREFLIGHT': asdict(preflight), 'EXECUTION_RESULTS': [asdict(result)],
                 'EVIDENCE_INDEX': [asdict(evidence)], 'DEFECT_PROPOSALS': [], 'REVIEW': asdict(result_review), 'HANDOFF': asdict(handoff), 'WORKFLOW': workflow.history, 'SUMMARY': summary}
    for name, body in artifacts.items():
        store.append(relative, name, body)
    (run_root / 'HANDOFF.md').write_text('# Synthetic offline handoff\n\nApplication: NOT_RUN. Jira/Drive: NOT_RUN. No live approvals issued.\n\nRevalidate sources, build, session, permissions and oracle before application execution.\n')
    return {'run_path': str(run_root), 'workflow': workflow.state.value, **summary}
