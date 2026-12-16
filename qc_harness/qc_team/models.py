"""V3 audit contracts. No network, secret storage or implicit approval issuance."""
from dataclasses import dataclass, field, asdict, fields
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
import re


class ContractError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise ContractError(message)


def validate_types(instance):
    for f in fields(instance):
        value = getattr(instance, f.name)
        expected = f.type
        if expected is tuple:
            require(isinstance(value, (tuple, list)), f.name + ': array required')
        elif expected in (str, dict, int, bool):
            require(type(value) is expected, f.name + ': invalid field type')


def timestamp(value):
    try:
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        require(dt.tzinfo is not None, 'timezone required')
        return dt
    except (TypeError, AttributeError, ValueError) as exc:
        raise ContractError('invalid aware timestamp') from exc


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), default=str).encode()).hexdigest()


class State(str, Enum):
    NEW = 'NEW'
    DISCOVERY = 'DISCOVERY'
    SOURCE_RECONCILIATION = 'SOURCE_RECONCILIATION'
    RUNTIME_RECON = 'RUNTIME_RECON'
    CLARIFICATION = 'CLARIFICATION'
    SCOPE_READY = 'SCOPE_READY'
    IMPACT_ANALYZED = 'IMPACT_ANALYZED'
    PLAN_REVIEWED = 'PLAN_REVIEWED'
    CASES_REVIEWED = 'CASES_REVIEWED'
    EXECUTION_READY = 'EXECUTION_READY'
    RUNNING = 'RUNNING'
    RESULT_REVIEW = 'RESULT_REVIEW'
    REPORTED = 'REPORTED'
    HANDOFF = 'HANDOFF'
    BLOCKED = 'BLOCKED'
    PARTIALLY_READY = 'PARTIALLY_READY'
    AWAITING_APPROVAL = 'AWAITING_APPROVAL'
    STALE = 'STALE'
    NEEDS_RECONCILIATION = 'NEEDS_RECONCILIATION'
    CANCELLED = 'CANCELLED'


TASK_TYPES = {'FEATURE_TEST', 'REGRESSION', 'EXPLORATORY', 'BUG_RETEST', 'TEST_DESIGN_ONLY', 'AUTOMATION', 'INCIDENT_INVESTIGATION'}
RESULT_TYPES = {'STATIC_ANALYSIS', 'TEST_DESIGN', 'AUTOMATION_CODE_VALIDATION', 'APPLICATION_EXECUTION', 'JIRA_READBACK', 'DRIVE_READBACK'}
STATUSES = {'PASS', 'FAIL', 'BLOCKED', 'NOT_RUN', 'INCONCLUSIVE', 'NOT_APPLICABLE', 'INFRA_ERROR'}
LABELS = {'VERIFIED_FACT', 'REPORTED_FACT', 'INFERENCE', 'HYPOTHESIS', 'UNKNOWN', 'CONFLICT', 'OUTDATED'}


@dataclass(frozen=True)
class SourceRef:
    source_id: str
    kind: str
    project_id: str
    uri: str
    locator: str
    version: str
    sha256: str
    observed_at: str
    authority: str
    confidence: str
    label: str = 'REPORTED_FACT'
    approval_status: str = 'UNKNOWN'
    effective_at: str = ''
    scope: tuple = ()
    supersedes: tuple = ()
    rule_ids: tuple = ()

    def __post_init__(self):
        validate_types(self)
        require(all((self.source_id, self.kind, self.project_id, self.uri, self.locator, self.version, self.authority)), 'incomplete provenance')
        require(bool(re.fullmatch(r'[a-f0-9]{64}', self.sha256)), 'source hash required')
        require(self.label in LABELS, 'invalid knowledge label')
        require(self.confidence in {'HIGH', 'MEDIUM', 'LOW', 'UNKNOWN'}, 'invalid confidence')
        require(self.approval_status in {'APPROVED', 'DRAFT', 'UNKNOWN', 'REJECTED'}, 'invalid source approval')
        timestamp(self.observed_at)
        if self.effective_at:
            timestamp(self.effective_at)


@dataclass(frozen=True)
class TaskManifest:
    task_id: str
    project_id: str
    project_root: str
    jira_project_key: str
    goal: str
    task_type: str
    scope: tuple
    exclusions: tuple
    actors: tuple
    channel: str
    environment_intent: str
    allowed_sources: tuple
    constraints: tuple
    dependencies: tuple
    lead_id: str
    created_at: str
    feature_version: str = 'UNKNOWN'
    approvals: tuple = ()
    risk_domains: tuple = ()
    schema_version: int = 3

    def __post_init__(self):
        validate_types(self)
        require(self.schema_version == 3, 'unsupported schema version')
        require(all((self.task_id, self.project_id, self.project_root, self.goal, self.lead_id)), 'incomplete identity')
        require(bool(re.fullmatch(r'[A-Za-z0-9_-]+', self.task_id)), 'unsafe task id')
        require(self.task_type in TASK_TYPES, 'unknown task type')
        require(self.environment_intent in {'OFFLINE', 'DEV', 'STAGING', 'UNKNOWN'}, 'production tasks prohibited')
        timestamp(self.created_at)


@dataclass(frozen=True)
class Clarification:
    question_id: str
    question: str
    classification: str
    source_refs: tuple
    affects_scope: tuple
    options: tuple = ()
    answer: str = ''
    decision_ref: str = ''

    def __post_init__(self):
        validate_types(self)
        require(bool(self.question_id and self.question), 'question identity required')
        require(self.classification in {'BLOCKING', 'NON_BLOCKING', 'CAN_BE_RESOLVED_BY_DISCOVERY'}, 'invalid question class')
        require(not self.answer or bool(self.decision_ref), 'answer needs decision provenance')


@dataclass(frozen=True)
class ImpactEdge:
    node_id: str
    module: str
    target: str
    edge_type: str
    reason: str
    source_refs: tuple
    confidence: str
    risk: str
    verification_status: str

    def __post_init__(self):
        validate_types(self)
        require(self.edge_type in {'DIRECT', 'INDIRECT', 'SHARED_STATE', 'INTEGRATION', 'CROSS_CHANNEL', 'NFR'}, 'invalid impact type')
        require(all((self.node_id, self.module, self.target, self.reason, self.source_refs)), 'ungrounded impact')
        require(self.verification_status in LABELS, 'invalid impact verification')


@dataclass(frozen=True)
class Case:
    case_id: str
    project_id: str
    revision: str
    requirement_ids: tuple
    title: str
    preconditions: tuple
    role: str
    test_data_ref: str
    steps: tuple
    expected: str
    oracle_refs: tuple
    layer: str
    environment: str
    priority: str
    dependencies: tuple = ()
    status: str = 'NOT_RUN'
    evidence_ids: tuple = ()
    author_id: str = ''
    reviewer_id: str = ''
    oracle_status: str = 'UNKNOWN'
    techniques: tuple = ()

    def __post_init__(self):
        validate_types(self)
        require(all((self.case_id, self.project_id, self.revision, self.title, self.role, self.test_data_ref, self.steps, self.preconditions)), 'incomplete case')
        require(self.status in STATUSES | {'TENTATIVE', 'STALE'}, 'invalid case status')
        require(self.priority in {'P0', 'P1', 'P2', 'P3'}, 'invalid priority')
        require(self.environment in {'OFFLINE', 'DEV', 'STAGING', 'UNKNOWN'}, 'invalid case target')
        if self.oracle_status == 'CONFIRMED':
            require(bool(self.expected and self.oracle_refs and self.requirement_ids), 'confirmed case needs cited oracle')
        require(self.status != 'PASS', 'case creation cannot record execution PASS; use Result')


@dataclass(frozen=True)
class Preflight:
    run_id: str
    session_id: str
    task_id: str
    project_id: str
    environment: str
    base_url: str
    tenant: str
    build: str
    role: str
    flags: str
    api_schema: str
    selectors: str
    fixture_ref: str
    integration_sandbox: str
    checks: dict
    source_refs: tuple
    observed_at: str
    verified_nonproduction: bool = False
    # Documentary pointer only. Never authorizes live actions.
    approval_ref: str = ''

    def __post_init__(self):
        validate_types(self)
        require(all((self.run_id, self.session_id, self.task_id, self.project_id)), 'preflight identity required')
        timestamp(self.observed_at)

    def fingerprint(self):
        return digest({k: getattr(self, k) for k in ('project_id', 'environment', 'base_url', 'tenant', 'build', 'role', 'flags', 'api_schema', 'selectors', 'fixture_ref', 'integration_sandbox')})


@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    run_id: str
    session_id: str
    task_id: str
    project_id: str
    build: str
    path: str
    sha256: str
    observed_at: str
    kind: str
    case_id: str
    case_revision: str
    fingerprint: str

    def __post_init__(self):
        validate_types(self)
        require(all(asdict(self).values()), 'incomplete evidence binding')
        require(bool(re.fullmatch(r'[a-f0-9]{64}', self.sha256)), 'invalid evidence hash')
        timestamp(self.observed_at)


@dataclass(frozen=True)
class Result:
    run_id: str
    session_id: str
    task_id: str
    project_id: str
    case_id: str
    case_revision: str
    category: str
    status: str
    expected: str
    actual: str
    action_log: tuple
    evidence_ids: tuple
    observed_at: str
    executed: bool = False
    assertion_checked: bool = False
    cleanup_notes: str = 'NOT_RUN'

    def __post_init__(self):
        validate_types(self)
        require(all((self.run_id, self.session_id, self.task_id, self.project_id, self.case_id, self.case_revision)), 'result identity required')
        require(self.category in RESULT_TYPES and self.status in STATUSES, 'invalid result classification')
        timestamp(self.observed_at)


@dataclass(frozen=True)
class Review:
    reviewer_id: str
    author_id: str
    artifact_hash: str
    verdict: str
    findings: tuple
    counterevidence: tuple
    source_refs: tuple
    observed_at: str

    def __post_init__(self):
        validate_types(self)
        require(bool(self.reviewer_id and self.author_id and self.reviewer_id != self.author_id), 'review must be independent')
        require(bool(re.fullmatch(r'[a-f0-9]{64}', self.artifact_hash)), 'review must bind artifact hash')
        require(self.verdict in {'ACCEPT', 'NEEDS_REVISION', 'INSUFFICIENT_EVIDENCE'}, 'invalid review verdict')
        require(bool(self.source_refs), 'review evidence required')
        timestamp(self.observed_at)


@dataclass(frozen=True)
class Handoff:
    task_id: str
    version: int
    what_done: tuple
    what_not_done: tuple
    decisions: tuple
    open_questions: tuple
    evidence: tuple
    risks: tuple
    next_actions: tuple
    handoff_source_hash: str
    revalidate_on_next_session: tuple
    observed_at: str

    def __post_init__(self):
        validate_types(self)
        require(self.version > 0 and bool(self.task_id), 'invalid handoff identity')
        require(bool(re.fullmatch(r'[a-f0-9]{64}', self.handoff_source_hash)), 'handoff source hash required')
        require(bool(self.revalidate_on_next_session), 'resume revalidation required')
        timestamp(self.observed_at)
