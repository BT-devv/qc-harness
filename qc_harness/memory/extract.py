"""Learning candidates from a finished task. Most tasks teach nothing new, and that is a valid result.

Only signals produce candidates: an unexpected failure, a gate that stopped work, a human correction, or a
lesson the agent states explicitly with its evidence. A clean pass produces none. Candidates are capture
requests; nothing here becomes guidance without review and approval.
"""
from typing import Any, Dict, Iterable, List, Sequence

MAX_CANDIDATES = 5
DEFECT_OUTCOMES = ('STILL_FAILING', 'FAILED_WITH_EVIDENCE', 'CONFIRMED_BUG')
_LESSON_FIELDS = ('layer', 'kind', 'title', 'claim', 'epistemic', 'root_cause', 'resolution', 'applies_when',
                  'avoid_when', 'confidence', 'tags')


def _run_ref(run: Dict[str, Any]) -> Dict[str, Any]:
    return {'uri': f"run:{run['project_id']}/{run['run_id']}", 'kind': 'TEST_RUN', 'trust': 'OBSERVED', 'role': 'EVIDENCE',
            'sha256': run['_sha256']}


def from_runs(task: Dict[str, Any], runs: Iterable[Dict[str, Any]], outcome: str) -> List[Dict[str, Any]]:
    found = []
    for run in runs:
        if run.get('label') != 'SYSTEM':
            continue
        reference = run['run_id']
        if run['state'] == 'FAILED' and outcome in DEFECT_OUTCOMES:
            failed = [c for c in run.get('cases', ()) if c.get('status') != 'PASSED'][:3]
            names = ', '.join(str(c.get('case_id')) for c in failed) or 'unnamed case'
            found.append({'layer': 'EXPERIENCE', 'kind': 'DEFECT_PATTERN', 'epistemic': 'OBSERVATION',
                          'title': f"Failure observed in {run.get('suite') or 'suite'}",
                          'claim': f"Run {reference} on {run.get('environment')} failed at: {names}.",
                          'sources': [_run_ref(run)]})
        elif run['state'] == 'BLOCKED':
            reasons = sorted({c.get('check') for c in (run.get('gate') or {}).get('checks', ()) if c.get('status') != 'PASS'})
            found.append({'layer': 'EXPERIENCE', 'kind': 'PROCESS_LESSON', 'epistemic': 'OBSERVATION',
                          'title': 'Execution gate stopped a run: ' + ', '.join(str(r) for r in reasons or ['unknown']),
                          'claim': f"Run {reference} on {run.get('environment')} was blocked by the checks: "
                                   f"{', '.join(str(r) for r in reasons)}. Confirm these before requesting a similar run.",
                          'sources': [_run_ref(run)]})
        elif run['state'] in ('ERROR', 'INCOMPLETE'):
            found.append({'layer': 'EXPERIENCE', 'kind': 'TOOL_LESSON', 'epistemic': 'OBSERVATION',
                          'title': f"Run ended in {run['state']}, not a product result",
                          'claim': f"Run {reference} on {run.get('environment')} ended {run['state']} (exit {run.get('exit_code')}). "
                                   'Treat it as an infrastructure result and read its analysis before retrying.',
                          'sources': [_run_ref(run)]})
    return found


def from_lessons(lessons: Sequence[Dict[str, Any]], evidence: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Lessons stated by the agent. Without observed evidence behind them they stay hypotheses."""
    found = []
    for lesson in lessons:
        request = {k: lesson[k] for k in _LESSON_FIELDS if k in lesson}
        refs = list(lesson.get('sources') or evidence)
        observed = any(r.get('trust') in ('OBSERVED', 'AUTHORITATIVE') for r in refs)
        request.setdefault('layer', 'EXPERIENCE')
        request.setdefault('kind', 'TASK_APPROACH')
        request['epistemic'] = lesson.get('epistemic', 'OBSERVATION' if observed else 'HYPOTHESIS')
        found.append({**request, 'sources': refs})
    return found


def from_corrections(corrections: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """A person correcting the agent is the strongest signal, and still a candidate until reviewed."""
    return [{'layer': 'EXPERIENCE', 'kind': 'PROCESS_LESSON', 'epistemic': 'OBSERVATION', 'title': c['title'],
             'claim': c['claim'], 'avoid_when': c.get('avoid_when', ''),
             'sources': [{'uri': c.get('uri', 'feedback:' + c.get('by', 'reviewer')), 'kind': 'FEEDBACK', 'trust': 'REPORTED',
                          'role': 'EVIDENCE'}]} for c in corrections]


def candidates(task: Dict[str, Any], runs: Sequence[Dict[str, Any]], outcome: str, lessons: Sequence[Dict[str, Any]] = (),
               corrections: Sequence[Dict[str, Any]] = (), evidence: Sequence[Dict[str, Any]] = ()) -> Dict[str, Any]:
    ordered = [*from_corrections(corrections), *from_lessons(lessons, evidence), *from_runs(task, runs, outcome)]
    return {'requests': ordered[:MAX_CANDIDATES], 'deferred': max(0, len(ordered) - MAX_CANDIDATES)}
