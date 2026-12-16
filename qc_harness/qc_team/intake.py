"""Persist safe discovery-first intake. Retrieval candidates never become approved rules."""
from dataclasses import asdict
import uuid
from .models import TaskManifest, Clarification, now
from .gates import intake
from .provenance import ProjectRegistry
from .adapters.knowledge import discover
from .storage import RunStore


def create_intake(project, task_id, goal, topic, output, task_type='FEATURE_TEST', registry=None, discovery_adapter=None):
    registry = registry or ProjectRegistry()
    meta = registry.resolve(project)
    retrieved = (discovery_adapter or discover)(project, topic)
    dossier = retrieved['dossier']
    # Keep source pointers/hash/line ranges, not raw extracted document/DM text.
    candidates = [{k: d[k] for k in ('source_path', 'start_line', 'end_line', 'sha256', 'category', 'authority', 'approval_status', 'indexed_at') if k in d} for d in dossier.get('matched_documents', [])]
    manifest = TaskManifest(task_id, meta['project_id'], meta['project_root'], meta['jira_project_key'], goal,
                            task_type, (topic,), ('production', 'external writes'), (), '', 'UNKNOWN',
                            tuple(d.get('source_path', '') for d in candidates), ('no dynamic execution authorized',), (), 'LOCAL_LEAD_UNASSIGNED', now())
    attempts = [{'channel': x, 'status': 'UNAVAILABLE', 'reason': 'read-only connector adapter not configured'} for x in ('JIRA_EXACT', 'THREAD_LATEST', 'USER_CORRECTIONS')]
    attempts += [{'channel': 'BASELINE_CR_FRS', 'status': 'FOUND' if candidates else 'NOT_FOUND', 'source_candidates': len(candidates)},
                 {'channel': 'SOURCE_REGISTER', 'status': 'FOUND' if dossier.get('baseline_and_governance') else 'NOT_FOUND'}]
    questions = [Clarification('Q-SCOPE', 'Which actor/channel and bounded scope should be tested?', 'BLOCKING', (), (topic,), ('design only', 'bounded exploratory charter', 'authorized DEV/STG execution')),
                 Clarification('Q-ORACLE', 'Which effective approved rule or bounded exploratory charter defines the oracle?', 'BLOCKING', tuple(d.get('source_path', '') for d in candidates), (topic,))]
    decision = intake(manifest, attempts, questions, registry=registry)
    store = RunStore(output)
    run = store.create_run(meta['project_id'], task_id, 'intake-' + uuid.uuid4().hex[:12])
    relative = str(run.relative_to(store.root))
    payloads = {'TASK_MANIFEST': asdict(manifest), 'SOURCE_CANDIDATES': candidates,
                'DISCOVERY_ATTEMPTS': attempts, 'BASELINE_GOVERNANCE': dossier.get('baseline_and_governance', []),
                'CLARIFICATIONS': [asdict(q) for q in questions], 'INTAKE_GATE': asdict(decision)}
    for name, payload in payloads.items():
        store.append(relative, name, payload)
    return {'run_path': str(run), 'state': decision.status, 'questions_after_discovery': list(decision.questions),
            'blockers': list(decision.blockers), 'source_candidate_count': len(candidates), 'application_status': 'NOT_RUN',
            'notice': 'Candidates are not approved oracles; unavailable connectors remain unresolved.'}
