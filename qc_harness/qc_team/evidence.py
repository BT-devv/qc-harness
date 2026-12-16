"""Evidence-backed result validation. Offline proof never implies app execution."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
from dataclasses import asdict
from .models import require, RESULT_TYPES, timestamp, digest
from .gates import preflight_gate, cases_gate, GateDecision
from qc_harness.knowledge.index import safe_path


def validate_result(result, case, preflight, evidence, run_root, current_session, review=None, source_register=(), case_review=None):
    require(timestamp(result.observed_at) <= datetime.now(timezone.utc), 'future result observation')
    require(result.project_id == case.project_id == preflight.project_id, 'cross-project result')
    require(result.run_id == preflight.run_id and result.task_id == preflight.task_id, 'wrong run/task')
    require(result.session_id == current_session == preflight.session_id, 'stale session')
    require(result.case_id == case.case_id and result.case_revision == case.revision, 'stale case revision')
    require(result.expected == case.expected, 'oracle altered')
    require(result.status != 'PASS' or result.executed, 'unexecuted PASS denied')
    if result.executed:
        require(result.status not in {'NOT_RUN', 'BLOCKED', 'NOT_APPLICABLE'}, 'inconsistent execution status')
        require(case_review is not None and cases_gate((case,), source_register, case_review, result.task_id).allowed, 'reviewed source-bound case required')
        require(bool(result.actual and result.action_log), 'no executed observation')
        require(result.status != 'PASS' or result.assertion_checked, 'PASS requires checked assertion')
        require(case.oracle_status == 'CONFIRMED', 'oracle unconfirmed')
        require(bool(result.evidence_ids), 'PASS requires evidence')
        require(preflight_gate(preflight, current_session).allowed, 'preflight blocked/stale')
        if result.category == 'APPLICATION_EXECUTION':
            require(preflight.environment in {'DEV', 'STAGING'} and case.environment == preflight.environment, 'offline is not application execution')
        elif result.category == 'AUTOMATION_CODE_VALIDATION':
            require(preflight.environment == 'OFFLINE', 'mock category needs offline target')
        require(review is not None and review.verdict == 'ACCEPT' and review.author_id == case.author_id and review.reviewer_id != case.author_id and review.artifact_hash == digest(asdict(result)), 'independent result review required')
        by_id = {e.evidence_id: e for e in evidence}
        require(len(by_id) == len(evidence), 'duplicate evidence ids')
        for key in result.evidence_ids:
            require(key in by_id, 'missing evidence id')
            e = by_id[key]
            require((e.run_id, e.session_id, e.task_id, e.project_id, e.build, e.case_id, e.case_revision, e.fingerprint) ==
                    (result.run_id, result.session_id, result.task_id, result.project_id, preflight.build, case.case_id, case.revision, preflight.fingerprint()), 'unbound evidence')
            require(timestamp(preflight.observed_at) <= timestamp(e.observed_at) <= timestamp(result.observed_at), 'stale/future evidence')
            root = Path(run_root).absolute()
            require(not any(p.is_symlink() for p in (root, *root.parents)), 'symlink evidence root denied')
            path = safe_path(root.resolve(), e.path)
            require(path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == e.sha256, 'evidence hash mismatch')
    return GateDecision('READY', gate='RESULT', task_id=result.task_id, artifact_hash=digest(asdict(result)))


def coverage(confirmed_requirements, cases, results, validations=()):
    """Every ratio has a defined denominator; no release verdict from local tests."""
    confirmed = set(confirmed_requirements)
    designed = {r for c in cases if c.oracle_status == 'CONFIRMED' for r in c.requirement_ids} & confirmed
    identities = {(c.case_id, c.revision) for c in cases}
    receipts = {v.artifact_hash for v in validations if v.allowed and v.gate == 'RESULT'}
    projects = {c.project_id for c in cases}
    require(len(projects) <= 1, 'aggregate per project before manager report')
    application = [r for r in results if digest(asdict(r)) in receipts and r.project_id in projects and r.category == 'APPLICATION_EXECUTION' and r.executed and (r.case_id, r.case_revision) in identities]
    executed = {(r.case_id, r.case_revision) for r in application if r.status not in {'NOT_RUN', 'BLOCKED', 'NOT_APPLICABLE'}}
    passed = {(r.case_id, r.case_revision) for r in application if r.status == 'PASS'}
    return {'design': {'numerator': len(designed), 'denominator': len(confirmed), 'unit': 'confirmed requirement IDs'},
            'application_execution': {'numerator': len(executed), 'denominator': len(identities), 'unit': 'case revisions', 'status': 'NOT_RUN' if not application else 'OBSERVED'},
            'application_passed': {'numerator': len(passed), 'denominator': len(identities), 'unit': 'case revisions'},
            'unvalidated_result_count': sum(digest(asdict(r)) not in receipts for r in results),
            'categories': {cat: sum(r.category == cat for r in results) for cat in sorted(RESULT_TYPES)},
            'release_verdict': 'NOT_EVALUATED'}
