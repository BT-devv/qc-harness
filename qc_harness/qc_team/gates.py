"""Fail-closed domain gates; booleans here never issue runtime ApprovalGrants."""
from dataclasses import dataclass
from datetime import datetime, timezone
from .models import require, timestamp, digest


# Risk domains and words that mark a task as value-bearing: money, stock, loyalty, invoice, permission.
# `qc_harness.qc_team.routing.impact_depth` reuses these to decide how deep data impact analysis must go.
VALUE_DOMAINS = {'MONEY', 'REFUND', 'INVENTORY', 'LOYALTY', 'INVOICE', 'PERMISSION'}
VALUE_WORDS = ('money', 'refund', 'inventory', 'loyalty', 'invoice', 'permission', 'tiền', 'tồn kho', 'quyền',
               'hóa đơn', 'điểm')


@dataclass(frozen=True)
class GateDecision:
    status: str
    blockers: tuple = ()
    ready_scope: tuple = ()
    questions: tuple = ()
    gate: str = ''
    task_id: str = ''
    artifact_hash: str = ''

    @property
    def allowed(self):
        return self.status == 'READY'


def intake(manifest, discovery, clarifications, confirmed_scopes=(), source_register=(), registry=None):
    # Every route must record discovery attempts, including unavailable sources.
    channels = {'JIRA_EXACT', 'THREAD_LATEST', 'SOURCE_REGISTER', 'BASELINE_CR_FRS', 'USER_CORRECTIONS'}
    missing = sorted(channels - {d.get('channel') for d in discovery if d.get('status') in {'FOUND', 'NOT_FOUND', 'UNAVAILABLE'}})
    blockers = ['discovery:' + x for x in missing]
    from .provenance import ProjectRegistry
    try:
        meta = (registry or ProjectRegistry()).resolve(manifest.project_id)
        if (manifest.project_id, manifest.project_root, manifest.jira_project_key) != (meta['project_id'], meta['project_root'], meta['jira_project_key']):
            blockers.append('project identity/root/Jira mapping mismatch')
    except (ValueError, OSError, KeyError):
        blockers.append('unverified project registry')
    approved = {scope for src in source_register if src.project_id == manifest.project_id and src.source_id in manifest.allowed_sources and src.approval_status == 'APPROVED' and src.label == 'VERIFIED_FACT' and src.kind in {'REQUIREMENT', 'CR', 'PO_DECISION'} and src.effective_at and timestamp(src.effective_at) <= datetime.now(timezone.utc) and timestamp(src.observed_at) <= datetime.now(timezone.utc) for scope in src.scope}
    if manifest.task_type != 'EXPLORATORY':
        blockers.extend('uncovered oracle scope:' + scope for scope in manifest.scope if scope not in approved)
    for key in ('scope', 'actors', 'channel', 'allowed_sources', 'constraints'):
        if not getattr(manifest, key):
            blockers.append('missing:' + key)
    questions = tuple(c.question_id for c in clarifications if c.classification == 'BLOCKING' and not c.answer) if not missing else ()
    unresolved = [c for c in clarifications if not c.answer and c.classification != 'NON_BLOCKING']
    blockers.extend('clarification:' + c.question_id for c in unresolved)
    if manifest.task_type == 'EXPLORATORY':
        if not any(d.get('channel') == 'CHARTER' and d.get('status') == 'FOUND' for d in discovery):
            blockers.append('bounded exploratory charter required')
    clear = tuple(s for s in confirmed_scopes if s in manifest.scope and s in approved and not any(s in q.affects_scope for q in unresolved))
    partial_safe = all(b.startswith(('clarification:', 'uncovered oracle scope:')) for b in blockers)
    status = 'PARTIALLY_READY' if blockers and clear and not missing and partial_safe else 'BLOCKED' if blockers else 'READY'
    return GateDecision(status, tuple(blockers), clear, questions, 'INTAKE', manifest.task_id, digest([manifest.task_id, discovery, [c.question_id for c in clarifications]]))


def scope_impact(manifest, edges):
    blockers = []
    if not edges:
        blockers.append('impact map missing')
    if any(not e.source_refs for e in edges):
        blockers.append('impact source missing')
    high = bool(set(manifest.risk_domains) & VALUE_DOMAINS) or any(x in ' '.join(manifest.scope).casefold()
                                                                   for x in VALUE_WORDS)
    if high and not any(e.edge_type in {'INDIRECT', 'SHARED_STATE', 'INTEGRATION', 'CROSS_CHANNEL'} for e in edges):
        blockers.append('cross-module impact required')
    if high and not any('reconcil' in c.casefold() or 'rollback' in c.casefold() for c in manifest.constraints):
        blockers.append('rollback/reconciliation constraint required')
    return GateDecision('BLOCKED' if blockers else 'READY', tuple(blockers), gate='IMPACT', task_id=manifest.task_id, artifact_hash=digest([e.node_id for e in edges]))


PLAN_KEYS = {'objective', 'test_basis', 'version', 'included', 'excluded', 'layers', 'strategy', 'roles', 'environment', 'fixture', 'dependencies', 'test_data', 'risks', 'priority', 'stop_resume', 'reporting', 'approval'}


def plan_gate(plan, review, task_id=''):
    missing = sorted(k for k in PLAN_KEYS if k not in plan or plan[k] is None or (k not in {'excluded', 'dependencies'} and not plan[k]))
    if review.verdict != 'ACCEPT' or review.artifact_hash != digest(plan):
        missing.append('independent review of this plan required')
    return GateDecision('BLOCKED' if missing else 'READY', tuple(missing), gate='PLAN', task_id=task_id, artifact_hash=digest(plan))


def cases_gate(cases, source_register, review, task_id=''):
    blockers = []
    if not cases or len({c.case_id for c in cases}) != len(cases):
        blockers.append('empty/duplicate cases')
    sources = {s.source_id: s for s in source_register}
    if len(sources) != len(source_register):
        blockers.append('duplicate source IDs')
    for c in cases:
        if c.oracle_status != 'CONFIRMED' or not c.expected or not c.oracle_refs:
            blockers.append(c.case_id + ':unconfirmed oracle')
        covered_rules = {r for ref in c.oracle_refs if ref in sources for r in (sources[ref].rule_ids or (sources[ref].source_id,))}
        if not set(c.requirement_ids) <= covered_rules:
            blockers.append(c.case_id + ':requirements not bound to source rules')
        for ref in c.oracle_refs:
            s = sources.get(ref)
            superseded = {old for src in source_register if src.project_id == c.project_id and src.approval_status == 'APPROVED' and src.effective_at and timestamp(src.effective_at) <= datetime.now(timezone.utc) and set(src.scope) & set(s.scope if s else ()) for old in src.supersedes}
            competing = [src for src in source_register if src.project_id == c.project_id and src.source_id != ref and src.source_id not in superseded and src.approval_status == 'APPROVED' and src.label == 'VERIFIED_FACT' and src.effective_at and timestamp(src.effective_at) <= datetime.now(timezone.utc) and set(src.rule_ids or (src.source_id,)) & set(c.requirement_ids)]
            if competing:
                blockers.append(c.case_id + ':conflicting active oracle sources')
            if ref in superseded:
                blockers.append(c.case_id + ':superseded oracle')
            if not s or s.project_id != c.project_id or s.approval_status != 'APPROVED' or s.kind not in {'REQUIREMENT', 'CR', 'PO_DECISION'} or not s.effective_at or timestamp(s.effective_at) > datetime.now(timezone.utc) or s.label != 'VERIFIED_FACT' or timestamp(s.observed_at) > datetime.now(timezone.utc):
                blockers.append(c.case_id + ':invalid source')
        if c.author_id == review.reviewer_id:
            blockers.append(c.case_id + ':self review')
    from dataclasses import asdict
    if review.verdict != 'ACCEPT' or review.artifact_hash != digest([asdict(c) for c in cases]):
        blockers.append('independent review of cases required')
    return GateDecision('BLOCKED' if blockers else 'READY', tuple(blockers), gate='CASES', task_id=task_id, artifact_hash=digest([asdict(c) for c in cases]))


PREFLIGHT_CHECKS = {'connection', 'access', 'feature_flags', 'api_schema', 'selectors', 'fixture', 'integration_sandbox', 'outages', 'requirements'}


def preflight_gate(preflight, session_id, previous=None, at=None, max_age_seconds=900, action_policy=None, action_context=None):
    at = at or datetime.now(timezone.utc)
    blockers = []
    if preflight.session_id != session_id:
        blockers.append('new session requires new preflight')
    age = (at - timestamp(preflight.observed_at)).total_seconds()
    if age < 0 or age > max_age_seconds:
        blockers.append('stale/future preflight')
    if preflight.environment not in {'DEV', 'STAGING', 'OFFLINE'}:
        blockers.append('production or unknown environment denied')
    # Approval is decided by ActionPolicy risk classification below: routine QC on a verified
    # DEV/STAGING target needs no grant; a documentary approval_ref never authorizes anything.
    if preflight.environment != 'OFFLINE' and not preflight.verified_nonproduction:
        blockers.append('verified nonproduction target required')
    if preflight.environment != 'OFFLINE':
        from qc_harness.quality.safety.gate import ActionPolicy
        from qc_harness.quality.safety.models import ActionContext
        if not isinstance(action_policy, ActionPolicy) or not isinstance(action_context, ActionContext):
            blockers.append('existing trusted ActionPolicy and ActionContext required; live integration NOT_VERIFIED')
        elif (action_context.project_id, action_context.target_env, action_context.target_url, action_context.tenant_id, action_context.test_account_role, action_context.run_id) != (preflight.project_id, preflight.environment, preflight.base_url, preflight.tenant, preflight.role, preflight.run_id):
            blockers.append('action context differs from preflight')
        elif not action_policy.evaluate(action_context).is_allowed:
            blockers.append('existing safety policy denied action')
    elif not preflight.base_url.startswith('fixture:'):
        blockers.append('offline preflight requires fixture URI')
    for field in ('base_url', 'tenant', 'build', 'role', 'flags', 'api_schema', 'selectors', 'fixture_ref', 'integration_sandbox', 'source_refs'):
        value = getattr(preflight, field)
        if not value or value == 'UNKNOWN':
            blockers.append('unknown:' + field)
    blockers.extend('check:' + k for k in PREFLIGHT_CHECKS if preflight.checks.get(k) != 'VERIFIED')
    drift = previous is not None and previous.fingerprint() != preflight.fingerprint()
    if drift:
        blockers.append('DRIFT_DETECTED: reconcile sources/plan/cases')
    return GateDecision('STALE' if drift else 'BLOCKED' if blockers else 'READY', tuple(blockers), gate='PREFLIGHT', task_id=preflight.task_id, artifact_hash=preflight.fingerprint())


def report_gate(summary, review, task_id):
    blockers = []
    if review.verdict != 'ACCEPT' or review.artifact_hash != digest(summary):
        blockers.append('report review hash/verdict mismatch')
    if summary.get('release_verdict') != 'NOT_EVALUATED':
        blockers.append('release approval is outside this framework')
    return GateDecision('BLOCKED' if blockers else 'READY', tuple(blockers), gate='REPORT', task_id=task_id, artifact_hash=digest(summary))


def handoff_gate(handoff, summary):
    blockers = () if handoff.handoff_source_hash == digest(summary) else ('handoff source hash mismatch',)
    return GateDecision('BLOCKED' if blockers else 'READY', blockers, gate='HANDOFF', task_id=handoff.task_id, artifact_hash=digest(summary))


def revalidate_cases(cases, preflight, session_id, previous):
    """Return stale/blocked revisions on drift without changing any oracle."""
    from dataclasses import replace
    decision = preflight_gate(preflight, session_id, previous=previous)
    status = 'STALE' if decision.status == 'STALE' else 'BLOCKED' if not decision.allowed else None
    return decision, tuple(replace(c, status=status) if status else c for c in cases)
