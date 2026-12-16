"""The harness contract every host uses: open a task, work it, close it with evidence.

Task -> Context -> Knowledge/Experience Retrieval -> Planning (open_task)
Skills/Workflow -> Tools -> Execution (the host, through qc_harness.execution)
Verification -> Evidence -> Learning (close_task)

This module only coordinates existing parts and never runs a test or calls a connector. Functions take and
return plain data, so the CLI and any future service share one behaviour.

The task ledger and the file-based task state cannot commit together, so state is written first and the ledger
last: state can still change, the ledger's hash chain cannot. Repeating an open or a close with the same task
finishes whatever was interrupted, and reconcile() reports anything that was not.
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from qc_harness.memory import ExperienceStore, MemoryStoreError, retrieve
from qc_harness.memory import extract
from qc_harness.memory.store import sha256_file
from qc_harness.qc_team import routing
from qc_harness.state import ProjectError, StateConflict, StateError, TaskStateStore
from qc_harness.state.store import TERMINAL_STATUSES
from qc_harness.workspace import load as load_workspace

from .packs import pack_knowledge, register_workflows

PASS_OUTCOMES = ('PASSED_WITH_EVIDENCE', 'FIXED')
FAIL_OUTCOMES = ('FAILED_WITH_EVIDENCE', 'STILL_FAILING')
BLOCKED_OUTCOMES = ('BLOCKED', 'INSUFFICIENT_EVIDENCE')
LEDGER_TO_STATE = {'COMPLETED': 'DONE', 'BLOCKED': 'BLOCKED', 'CANCELLED': 'CANCELLED'}
HANDOFF_RECORDED = ('CREATED', 'RESUMED')


def _blocked(reason: str, **extra) -> Dict[str, Any]:
    return {'status': 'BLOCKED', 'reason': reason, **extra}


def _state_blocked(exc: Exception, **extra) -> Dict[str, Any]:
    return _blocked(str(exc).split(':')[0], detail=str(exc), **extra)


def _state_store(project: str) -> Optional[TaskStateStore]:
    """The project's task state, or None where it is not enabled. Handoff never stops work that runs without it."""
    try:
        return TaskStateStore(project)
    except (ProjectError, OSError, KeyError):
        return None


def _handoff_view(states: TaskStateStore, state: Dict[str, Any], status: str) -> Dict[str, Any]:
    return {'status': status, 'version': state['version'], 'state_status': state['status'],
            'path': str(states.task_dir(state['task_id'])), 'next_actions': state['next_actions'],
            'open_questions': state['open_questions']}


def _open_handoff(task_id: str, project: str, goal: str, actor: str, next_actions: Sequence[str]) -> Dict[str, Any]:
    states = _state_store(project)
    if states is None:
        return {'status': 'NOT_ENABLED'}
    try:
        return _handoff_view(states, states.create_task(task_id, goal, actor, next_actions=next_actions, ledger=True), 'CREATED')
    except StateConflict:
        state = states.load(task_id)  # recorded earlier without a ledger row: an interrupted open, or an older task
    if state.get('closure'):
        raise StateError(f"TASK_ALREADY_CLOSED: {task_id} ended with {state['closure'].get('outcome')}")
    return _handoff_view(states, state, 'RESUMED')


def _close_handoff(task: Dict[str, Any], status: str, outcome: str, summary: str, evidence: Sequence[str], actor: str,
                   expected_version: Optional[int]) -> Dict[str, Any]:
    states = _state_store(task['project'])
    if states is None:
        return {'status': 'NOT_ENABLED'}
    if not states.has_task(task['task_id']):
        return {'status': 'NOT_TRACKED'}
    state = states.load(task['task_id'])
    closure = state.get('closure')
    if closure and closure.get('outcome') != outcome:
        raise StateError(f"CLOSE_MISMATCH: {task['task_id']} already ended with {closure.get('outcome')}")
    if closure:
        return _handoff_view(states, state, 'ALREADY_CLOSED')
    version = state['version'] if expected_version is None else expected_version
    closed = states.close(task['task_id'], version, actor, LEDGER_TO_STATE[status], outcome, summary, evidence)
    return _handoff_view(states, closed, 'CLOSED')


def _documents(project: str, goal: str, limit: int = 3) -> Dict[str, Any]:
    """Pointers into project documents. Unavailable sources are reported, never treated as empty knowledge."""
    from qc_harness.knowledge.index import KnowledgeIndex
    try:
        dossier = KnowledgeIndex().dossier(project, goal, limit=limit, partial=True)
    except (OSError, ValueError, KeyError) as exc:
        return {'status': 'UNAVAILABLE', 'reason': type(exc).__name__ + ': ' + str(exc)[:120]}
    return {'status': dossier['status'], 'indexed_documents': dossier['indexed_documents'],
            'matches': [{'uri': m['source_uri'], 'heading': m['heading'], 'category': m['category'], 'authority': m['authority'],
                         'sha256': m['sha256']} for m in dossier['matched_documents']]}


def _chat_freshness(project: str) -> Dict[str, Any]:
    from qc_harness.context import project_intel
    try:
        readable, _ = project_intel.project_spaces(project)
        fresh = project_intel.freshness(readable)
    except Exception as exc:  # Chat context is optional; its failure must not stop a task from opening.
        return {'status': 'UNAVAILABLE', 'reason': type(exc).__name__}
    keys = ('status', 'reason', 'age_hours', 'last_run_status', 'last_run_errors', 'last_successful_run')
    return {k: fresh[k] for k in keys if k in fresh}


def _policy(project: str) -> Dict[str, Any]:
    from qc_harness.quality.safety.policy import PolicyConfigurationError, load_policy
    try:
        targets = load_policy().approved_targets.get(project, {})
    except (PolicyConfigurationError, OSError, ValueError):
        return {'status': 'UNAVAILABLE', 'execution': 'DENIED_UNTIL_POLICY_LOADS'}
    workspace = load_workspace()
    allowed = workspace.allowed_envs().get(project)
    return {'environments': sorted(e for e in targets if allowed is None or e in allowed), 'production': 'NEVER_TESTED',
            'execution': 'only through qc_harness.execution; direct tool calls are not gated'}


def open_task(goal: str, project: str = '', task_id: str = '', task_type: Optional[str] = None, rationale: str = '',
              decided_by: str = 'HOST_MODEL', inputs: Optional[Dict[str, str]] = None, facts: Optional[Dict[str, bool]] = None,
              host: str = '', actor: str = '', limit: int = 5, with_documents: bool = True,
              store: Optional[ExperienceStore] = None) -> Dict[str, Any]:
    if not (goal or '').strip():
        return _blocked('GOAL_REQUIRED')
    workspace = load_workspace()
    project_id = workspace.resolve(project)
    if not project_id:
        # Never guessed from the sender or the wording: a wrong project crosses a data boundary.
        return _blocked('PROJECT_UNKNOWN', question='Which project?', projects=sorted(workspace.project_ids()))
    register_workflows()
    key = workspace.projects[project_id].get('jira_key') or project_id
    if not task_id:
        # Repeating `open` for the same goal resumed nothing before and minted a new id each time,
        # so the ledger filled up with empty tasks. Resume instead.
        existing = _open_task_with_same_goal(project_id, goal)
        if existing:
            return _resume_task(existing, project_id, goal, task_type, decided_by, rationale,
                                inputs, facts, actor or host, store)
    task_id = task_id or f"{key}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    try:
        decision = routing.route(task_id, project_id, goal, inputs or {}, task_type, decided_by if task_type else 'RULES', rationale)
    except ValueError as exc:
        return _blocked('ROUTING_REFUSED', detail=str(exc))
    run = routing.AdaptiveRun.start(decision, facts or {})
    next_step = run.next_step()
    store = store or ExperienceStore()
    routed = {'task_type': decision.task_type, 'decided_by': decision.decided_by, 'rationale': decision.rationale,
              'ambiguous': decision.ambiguous, 'rule_disagreement': decision.rule_disagreement,
              'decision_hash': decision.decision_hash, 'missing_inputs': list(decision.missing_inputs)}
    if store.has_task(task_id):
        return _blocked('TASK_EXISTS', task_id=task_id)
    try:
        handoff = _open_handoff(task_id, project_id, goal, actor or host or 'unknown', [next_step.step_id] if next_step else [])
    except (StateError, ProjectError) as exc:
        return _state_blocked(exc, task_id=task_id)
    try:
        store.open_task(task_id, project_id, decision.task_type, goal, host, actor, {**routed, 'handoff': handoff['status']})
    except MemoryStoreError as exc:
        return _blocked(str(exc), task_id=task_id, handoff=handoff)
    snapshot = _save_run(project_id, task_id, run)
    memory = retrieve(store, project_id, ' '.join([goal, *(inputs or {}).values()]), decision.task_type, limit, task_id=task_id)
    return {'status': 'OPEN', 'task_id': task_id, 'run_snapshot': snapshot,
            'step_with': f'pam task step {task_id} <step_id> --facts <file.json>', 'project_id': project_id, 'workspace': workspace.workspace_id,
            'routing': routed, 'plan': run.plan(), 'next_step': next_step.step_id if next_step else None,
            'questions': run.questions, 'context': {'memory': memory, 'documents': _documents(project_id, goal) if with_documents
                                                    else {'status': 'SKIPPED'}, 'chat': _chat_freshness(project_id)},
            'handoff': handoff, 'policy': _policy(project_id), 'application_status': 'NOT_RUN', 'close_with': f'pam task close {task_id} --outcome <OUTCOME>',
            'valid_outcomes': list(routing.OUTCOMES[decision.task_type])}


# Mandatory phases live in code, not in a document: without a step command nothing forced a real
# session through them, because the gate only fires when something calls `complete()`.
RUN_SNAPSHOT = 'adaptive_run.json'
PHASE_REQUIRED_TYPES = ('FEATURE_TEST', 'BUG_RETEST', 'REGRESSION_TEST')
# A verdict about the application needs the analysis behind it. BLOCKED/INSUFFICIENT_EVIDENCE claim
# nothing, so they stay closable - otherwise a task blocked at intake could never be closed.
PHASE_EXEMPT_OUTCOMES = BLOCKED_OUTCOMES + ('INCONCLUSIVE', 'NOT_REPRODUCIBLE', 'CANCELLED')


def _run_path(project: str, task_id: str) -> Path:
    return TaskStateStore(project).task_dir(task_id) / RUN_SNAPSHOT


def _task_state_enabled(project: str) -> bool:
    """Some projects have no task state; then there is nowhere to keep a resumable run."""
    try:
        TaskStateStore(project)
        return True
    except (StateError, ProjectError):
        return False


def _save_run(project: str, task_id: str, run) -> str:
    """Persist the resumable run next to its task state. Written on refusals too, so `run_log`
    counts how often a gate said no. No task state for this project means no snapshot: say so by
    returning an empty path rather than failing the open."""
    if not _task_state_enabled(project):
        return ''
    path = _run_path(project, task_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(run.snapshot(), ensure_ascii=False, indent=2), encoding='utf-8')
    return str(path)


def _load_adaptive_run(project: str, task_id: str):
    if not _task_state_enabled(project):
        return None
    path = _run_path(project, task_id)
    if not path.is_file():
        return None
    try:
        return routing.AdaptiveRun.restore(json.loads(path.read_text(encoding='utf-8')))
    except (ValueError, OSError, TypeError):
        return None


def _resume_task(task_id: str, project_id: str, goal: str, task_type: Optional[str], decided_by: str,
                 rationale: str, inputs, facts, actor: str, store) -> Dict[str, Any]:
    """Resume the OPEN task for this goal - and repair what the first `open` could not give it.

    Two holes this closes. A task opened before `pam task step` existed has no run snapshot, so the
    mandatory-phase gate reports NO_RUN_SNAPSHOT and the depth-based run budget falls back to the short
    one; the advice was "reopen it", which did nothing, because reopening resumes this same task. And
    `--type` was dropped in silence, so a task routed to the wrong playbook could never be corrected -
    and the type is what the phase gate reads.

    So: create the missing snapshot here, apply `--type` when one is given, and when the type cannot be
    applied say which and why instead of ignoring it.
    """
    store = store or ExperienceStore()
    view = show_task(task_id, store=store)
    current_type = view.get('task_type') or ''
    notes = [f'an OPEN task for this goal already exists ({task_id}); resumed instead of opening a second '
             f'one. Pass --task-id to force a new one.']
    run = _load_adaptive_run(project_id, task_id)
    wanted = task_type or current_type

    if run is not None:
        # A run is already under way: changing its type would invalidate the steps it has closed.
        if task_type and task_type != current_type:
            return {**view, 'status': 'RESUMED', 'notice': ' '.join(notes),
                    'type_not_applied': f'--type {task_type} was NOT applied: this task is {current_type} '
                                        f'and already has a run snapshot with closed steps. Close it, or '
                                        f'pass --task-id to open a separate task with the type you want.'}
        return {**view, 'status': 'RESUMED', 'notice': ' '.join(notes)}

    if not _task_state_enabled(project_id):
        return {**view, 'status': 'RESUMED', 'notice': ' '.join(notes),
                'type_not_applied': 'this project has no task state, so there is no snapshot to create and '
                                    '--type cannot change anything here.' if task_type else ''}

    try:
        decision = routing.route(task_id, project_id, goal, inputs or {}, wanted,
                                 decided_by if task_type else 'RULES', rationale)
    except ValueError as exc:
        return _blocked('ROUTING_REFUSED', detail=str(exc), task_id=task_id)
    run = routing.AdaptiveRun.start(decision, facts or {})
    snapshot = _save_run(project_id, task_id, run)
    routed = {'task_type': decision.task_type, 'decided_by': decision.decided_by, 'rationale': decision.rationale,
              'ambiguous': decision.ambiguous, 'rule_disagreement': decision.rule_disagreement,
              'decision_hash': decision.decision_hash, 'missing_inputs': list(decision.missing_inputs)}
    retyped = False
    if decision.task_type != current_type:
        try:
            retyped = store.retype_task(task_id, decision.task_type, actor or 'unknown',
                                        {**view.get('routing', {}), **routed})
        except MemoryStoreError as exc:
            return {**view, 'status': 'RESUMED', 'run_snapshot': snapshot, 'notice': ' '.join(notes),
                    'type_not_applied': f'snapshot created as {decision.task_type}, but the ledger kept '
                                        f'{current_type}: {exc}. The phase gate reads the ledger, so it '
                                        f'still applies the old type.'}
    notes.append(f'this task had no run snapshot (opened before `pam task step` existed), so one was created '
                 f'now as {decision.task_type}; `pam task step` and the phase gate work from here on.')
    if retyped:
        notes.append(f'task type corrected {current_type} -> {decision.task_type}; the previous value stays '
                     f'in the event log.')
    out = {**show_task(task_id, store=store), 'status': 'RESUMED_SNAPSHOT_CREATED', 'task_id': task_id,
           'run_snapshot': snapshot, 'routing': routed, 'plan': run.plan(),
           'step_with': f'pam task step {task_id} <step_id> --facts <file.json>',
           'notice': ' '.join(notes)}
    nxt = run.next_step()
    out['next_step'] = nxt.step_id if nxt else None
    return out


def _open_task_with_same_goal(project_id: str, goal: str) -> str:
    """An OPEN task for the same project and goal. Repeating `open` must resume, not fork the ledger."""
    wanted = ' '.join((goal or '').split()).casefold()
    try:
        tasks = TaskStateStore(project_id).list_tasks()
    except (StateError, ProjectError):
        return ''
    for entry in tasks:
        if entry.get('status') != 'OPEN':
            continue
        task_id = entry.get('task_id') or ''
        # `list_tasks` calls it `objective`; accept `goal` too in case the summary shape changes.
        state_goal = ' '.join(str(entry.get('objective') or entry.get('goal') or '').split()).casefold()
        if task_id and state_goal and state_goal == wanted:
            return task_id
    return ''


def _missing_phases(task_type: str, task_id: str, run) -> List[str]:
    """Which mandatory phases this task never closed. Shared by the close gate and the audit."""
    if task_type not in PHASE_REQUIRED_TYPES:
        return []
    if run is None:
        return [f'NO_RUN_SNAPSHOT: this task never ran a step. Use `pam task step {task_id} '
                f'{routing.IMPACT_STEP} --facts <file.json>`']
    missing = []
    if routing.IMPACT_STEP not in run.done:
        missing.append(f'{routing.IMPACT_STEP}_NOT_COMPLETED: the data impact phase is mandatory for {task_type}')
    elif run.facts.get('impact_full') and any(s.step_id == routing.REVIEW_STEP for s in run.playbook) \
            and routing.REVIEW_STEP not in run.done:
        missing.append(f'{routing.REVIEW_STEP}_NOT_COMPLETED: depth is FULL, so independent case review is '
                       f'mandatory before a verdict')
    return missing


def _phase_blockers(task: Dict[str, Any], run, outcome: str) -> List[str]:
    """Refuse a verdict whose mandatory phases were never closed."""
    if outcome in PHASE_EXEMPT_OUTCOMES or not _task_state_enabled(task['project']):
        # Exempt outcomes claim nothing, and no task state means no resumable run. Both are reported
        # in the close result and counted by `reconcile`, never passed over silently.
        return []
    return _missing_phases(task['task_type'], task['task_id'], run)


def _exempt_without_phases(project_id: str, rows: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Tasks closed through the exemption while a mandatory phase was still open.

    The exemption exists so a genuinely blocked task can be closed; it is not a way around the
    analysis. Counted here so the owner can audit it periodically instead of trusting it.
    """
    found = []
    if not _task_state_enabled(project_id):
        return found
    for task_id, row in sorted(rows.items()):
        outcome = row.get('outcome') or ''
        if row.get('status') == 'OPEN' or outcome not in PHASE_EXEMPT_OUTCOMES:
            continue
        task_type = (row.get('routing') or {}).get('task_type') or ''
        missing = _missing_phases(task_type, task_id, _load_adaptive_run(project_id, task_id))
        if missing:
            found.append({'project': project_id, 'task_id': task_id, 'task_type': task_type,
                          'outcome': outcome, 'missing': missing})
    return found


def step_task(task_id: str, step_id: str, facts: Optional[Dict[str, Any]] = None, actor: str = '',
              store: Optional[ExperienceStore] = None) -> Dict[str, Any]:
    """Close one playbook step for real: this is what makes the mandatory phases mandatory.

    The step machine is in `qc_harness.qc_team.routing`; this only loads the run, calls `complete()` and
    saves. A refused step is saved too, so the refusal is counted and the run is unchanged otherwise.
    """
    store = store or ExperienceStore()
    register_workflows()
    try:
        task = store.task(task_id)
    except MemoryStoreError as exc:
        return _blocked(str(exc), task_id=task_id)
    if task['status'] != 'OPEN':
        return _blocked(f"TASK_ALREADY_CLOSED: {task['status']}", task_id=task_id)
    run = _load_adaptive_run(task['project'], task_id)
    if run is None:
        return _blocked('NO_RUN_SNAPSHOT', task_id=task_id,
                        detail='task opened before this command existed; reopen it to get a run snapshot')
    try:
        run.complete(step_id, facts or {})
    except Exception as exc:                      # ContractError and any contract refusal
        _save_run(task['project'], task_id, run)  # keep the REFUSED entry: run_log must count it
        nxt = run.next_step()
        return _blocked('STEP_REFUSED', task_id=task_id, step=step_id, detail=str(exc),
                        next_step=nxt.step_id if nxt else None, run_log=run.run_log())
    path = _save_run(task['project'], task_id, run)
    nxt = run.next_step()
    return {'status': 'STEPPED', 'task_id': task_id, 'project_id': task['project'], 'step': step_id,
            'state': run.status, 'blocked_reason': run.blocked_reason, 'next_step': nxt.step_id if nxt else None,
            'plan': run.plan(), 'run_log': run.run_log(), 'snapshot': path,
            'questions': list(run.questions), 'actor': actor or task.get('actor') or ''}


def _load_run(project: str, run_id: str) -> Dict[str, Any]:
    from qc_harness.execution.evidence import RunRecord
    record = RunRecord(project, run_id)
    if not record.path.is_file():
        raise MemoryStoreError(f'RUN_NOT_FOUND: {run_id}')
    run = record.load()
    if run.get('project_id') != project:
        raise MemoryStoreError('RUN_OUTSIDE_PROJECT')
    run['_sha256'] = sha256_file(record.path)
    return run


def _evidence_refs(store: ExperienceStore, project: str, evidence: Sequence[str]) -> Dict[str, Any]:
    runs, refs = [], []
    jira_key = load_workspace().projects[project].get('jira_key')
    for item in evidence:
        if item.startswith('run:'):
            run = _load_run(project, item[4:])
            runs.append(run)
            refs.append({'uri': f'run:{project}/{run["run_id"]}', 'kind': 'TEST_RUN', 'trust': 'OBSERVED', 'role': 'EVIDENCE',
                         'sha256': run['_sha256']})
        elif item.startswith('jira:'):
            if not jira_key or not item[5:].startswith(jira_key + '-'):
                raise MemoryStoreError('JIRA_REF_OUTSIDE_PROJECT')
            refs.append({'uri': item, 'kind': 'JIRA', 'trust': 'REPORTED', 'role': 'EVIDENCE'})
        else:
            store.file_uri(Path(item), project)
            refs.append({'path': item, 'kind': 'EVIDENCE', 'trust': 'OBSERVED', 'role': 'EVIDENCE'})
    return {'runs': runs, 'refs': refs}


def _claim_blockers(task: Dict[str, Any], outcome: str, runs: List[Dict[str, Any]]) -> List[str]:
    """A conclusion about the application must rest on a real run of this task."""
    system = [r for r in runs if r.get('label') == 'SYSTEM']
    blockers = [f"RUN_OF_ANOTHER_TASK: {r['run_id']}" for r in system if r.get('task_id') != task['task_id']]
    states = {r['state'] for r in system}
    if outcome in PASS_OUTCOMES and ('PASSED' not in states or states - {'PASSED'}):
        blockers.append('PASS_REQUIRES_PASSED_SYSTEM_RUN')
    if outcome in FAIL_OUTCOMES and 'FAILED' not in states:
        blockers.append('FAIL_REQUIRES_FAILED_SYSTEM_RUN')
    return blockers


def close_task(task_id: str, outcome: str, summary: str = '', evidence: Sequence[str] = (), lessons: Sequence[Dict[str, Any]] = (),
               corrections: Sequence[Dict[str, Any]] = (), uses: Optional[Dict[str, str]] = None, actor: str = '',
               store: Optional[ExperienceStore] = None, expected_version: Optional[int] = None) -> Dict[str, Any]:
    """Verify the conclusion, keep the evidence and propose what was learned. Nothing becomes guidance here."""
    store = store or ExperienceStore()
    register_workflows()
    task = store.task(task_id)
    if task['status'] != 'OPEN':
        return _blocked(f"TASK_ALREADY_CLOSED: {task['status']}")
    allowed = routing.OUTCOMES.get(task['task_type'], ())
    if outcome not in allowed:
        return _blocked('INVALID_OUTCOME', valid_outcomes=list(allowed))
    try:
        found = _evidence_refs(store, task['project'], evidence)
    except MemoryStoreError as exc:
        return _blocked(str(exc))
    phases = _phase_blockers(task, _load_adaptive_run(task['project'], task_id), outcome)
    if phases:
        return _blocked('MANDATORY_PHASES_INCOMPLETE', blockers=phases,
                        hint=f'close with an outcome in {list(PHASE_EXEMPT_OUTCOMES)} if the task really is '
                             f'blocked, or run the missing step with `pam task step`')
    blockers = _claim_blockers(task, outcome, found['runs'])
    if blockers:
        return _blocked('CONCLUSION_NOT_SUPPORTED', blockers=blockers)
    actor = actor or task['actor'] or 'unknown'
    verification = {'evidence': [r.get('uri') or r.get('path') for r in found['refs']],
                    'runs': {r['run_id']: {'state': r['state'], 'label': r['label']} for r in found['runs']},
                    'application_tested': any(r.get('label') == 'SYSTEM' and r['state'] in ('PASSED', 'FAILED') for r in found['runs'])}
    if not _task_state_enabled(task['project']):
        phase_gate = 'NOT_ENFORCEABLE: task state is not enabled for this project, so no resumable run exists'
    elif outcome in PHASE_EXEMPT_OUTCOMES and _missing_phases(
            task['task_type'], task_id, _load_adaptive_run(task['project'], task_id)):
        # Closed through the exemption with a phase still open: allowed, but counted by `reconcile`.
        phase_gate = 'EXEMPT_WITHOUT_PHASES'
    else:
        phase_gate = 'ENFORCED'
    status = 'BLOCKED' if outcome in BLOCKED_OUTCOMES else 'COMPLETED'
    try:
        handoff = _close_handoff(task, status, outcome, summary, verification['evidence'], actor, expected_version)
    except StateConflict as exc:
        return _blocked('STATE_CONFLICT', detail=str(exc))
    except (StateError, ProjectError) as exc:
        return _state_blocked(exc)
    store.close_task(task_id, status, outcome, summary, actor, verification)
    for entry_id, verdict in (uses or {}).items():
        store.record_use(entry_id, verdict, task_id)
    plan = extract.candidates(task, found['runs'], outcome, lessons, corrections, found['refs'])
    created, refused = [], []
    for request in plan['requests']:
        try:
            created.append(store.capture(project=task['project'], author=actor, task_id=task_id, task_types=[task['task_type']], **request))
        except MemoryStoreError as exc:
            refused.append({'title': str(request.get('title'))[:80], 'reason': str(exc)})
    return {'status': 'CLOSED', 'task_id': task_id, 'outcome': outcome, 'verification': verification, 'handoff': handoff,
            'phase_gate': phase_gate,
            'learning': {'candidates': created, 'refused': refused, 'deferred': plan['deferred'],
                         'notice': 'Candidates are not guidance. They need `pam memory validate`, then a person running `pam memory approve`.'}}


def _status_drift(ledger_status: str, state: Dict[str, Any]) -> bool:
    if ledger_status == 'OPEN':
        return bool(state.get('closure')) or state['status'] in TERMINAL_STATUSES
    return state['status'] != LEDGER_TO_STATE.get(ledger_status) or not state.get('closure')


def show_task(task_id: str, store: Optional[ExperienceStore] = None) -> Dict[str, Any]:
    store = store or ExperienceStore()
    task = store.task(task_id)
    states = _state_store(task['project'])
    if states is None:
        return {**task, 'handoff': {'status': 'NOT_ENABLED'}, 'drift': []}
    if not states.has_task(task_id):
        lost = task['routing'].get('handoff') in HANDOFF_RECORDED
        return {**task, 'handoff': {'status': 'NOT_TRACKED'}, 'drift': ['LEDGER_WITHOUT_STATE'] if lost else []}
    state = states.load(task_id)
    return {**task, 'handoff': _handoff_view(states, state, 'TRACKED'),
            'drift': ['STATUS_MISMATCH'] if _status_drift(task['status'], state) else []}


def reconcile(project: str = '', store: Optional[ExperienceStore] = None) -> Dict[str, Any]:
    """Where the task ledger and task state disagree. Reports only: nothing here repairs either side."""
    store = store or ExperienceStore()
    workspace = load_workspace()
    projects = sorted(workspace.project_ids())
    if project:
        project_id = workspace.resolve(project)
        if not project_id:
            return _blocked('PROJECT_UNKNOWN', projects=projects)
        projects = [project_id]
    drift, legacy, not_enabled, exempt = [], [], [], []
    for pid in projects:
        states = _state_store(pid)
        if states is None:
            not_enabled.append(pid)
            continue
        rows = {r['task_id']: r for r in store.tasks(pid)}
        exempt.extend(_exempt_without_phases(pid, rows))
        listed = states.list_tasks()
        ids = [entry['task_id'] for entry in listed]
        for entry in listed:
            task_id, row = entry['task_id'], rows.get(entry['task_id'])
            item = {'project': pid, 'task_id': task_id}
            if entry['status'] == 'INVALID':
                drift.append({**item, 'kind': 'STATE_INVALID', 'reason': entry['reason']})
            elif ids.count(task_id) > 1:
                if entry['location'] == 'TASKS':
                    drift.append({**item, 'kind': 'SHADOWED_TASK'})
            elif row is None:
                (legacy if entry['location'] == 'ROOT_SLOT' else drift).append({**item, 'kind': 'STATE_WITHOUT_LEDGER'})
            elif _status_drift(row['status'], entry):
                drift.append({**item, 'kind': 'STATUS_MISMATCH', 'ledger': row['status'], 'state': entry['status']})
        for task_id, row in rows.items():
            if task_id not in ids:
                lost = row['routing'].get('handoff') in HANDOFF_RECORDED
                (drift if lost else legacy).append({'project': pid, 'task_id': task_id, 'kind': 'LEDGER_WITHOUT_STATE'})
    return {'status': 'DRIFT' if drift else 'OK', 'drift': drift, 'legacy': legacy, 'not_enabled': not_enabled,
            'phase_gate': {'exempt_without_phases': exempt, 'count': len(exempt),
                           'note': 'closed through the exemption while a mandatory phase was still open; '
                                   'the exemption is for genuinely blocked tasks, not a way around the analysis'},
            'task_state_not_enabled': not_enabled}


def seed_pack_knowledge(store: Optional[ExperienceStore] = None) -> int:
    """Install reviewed, organisation-free methodology from packs. Runs once per entry."""
    store = store or ExperienceStore()
    added = 0
    for row in pack_knowledge():
        added += store.install_pack_entry(row)
    return added
