"""Evidence contract for adaptive QC: knowledge labels, bounded discovery and outcome criteria.

Outcomes are computed from recorded findings, never accepted as free text. Observed behaviour never
becomes expected behaviour, new knowledge is always PENDING_REVIEW, and NOT_A_BUG is not an outcome.
"""
from dataclasses import dataclass, field, asdict
import re
from .models import require, timestamp

KNOWLEDGE_LABELS = ('VERIFIED_REQUIREMENT', 'OBSERVED_BEHAVIOR', 'SOURCE_INFERENCE', 'HYPOTHESIS', 'UNKNOWN')
SOURCE_KINDS = ('REQUIREMENT', 'PO_DECISION', 'JIRA', 'SOURCE_CODE', 'CONFIG', 'API_SPEC', 'UI_OBSERVATION',
                'API_OBSERVATION', 'PRIOR_EVIDENCE', 'KNOWLEDGE', 'CUSTOMER_REPORT', 'CHAT')
# Only these kinds may carry an approved expected behaviour; everything else is evidence about As-Is.
REQUIREMENT_AUTHORITY = ('REQUIREMENT', 'PO_DECISION', 'JIRA')
OBSERVATION_KINDS = ('UI_OBSERVATION', 'API_OBSERVATION', 'PRIOR_EVIDENCE', 'CUSTOMER_REPORT')
# Pam's own reproduction: an observation made in this task, not a customer claim or old evidence.
REPRODUCTION_KINDS = ('UI_OBSERVATION', 'API_OBSERVATION')
# CHAT: synced Google Chat via qc_harness.context.project_intel; at most an inference, never an approved oracle.
INFERENCE_KINDS = ('SOURCE_CODE', 'CONFIG', 'API_SPEC', 'KNOWLEDGE', 'JIRA', 'REQUIREMENT', 'CHAT')
DISCOVERY_PRIORITY = ('REQUIREMENT', 'PO_DECISION', 'JIRA', 'CHAT', 'API_SPEC', 'SOURCE_CODE', 'CONFIG',
                      'PRIOR_EVIDENCE', 'KNOWLEDGE', 'UI_OBSERVATION', 'API_OBSERVATION')

RETEST_OUTCOMES = ('FIXED', 'STILL_FAILING', 'NOT_REPRODUCIBLE', 'BLOCKED', 'INCONCLUSIVE')
TRIAGE_OUTCOMES = ('CONFIRMED_BUG', 'LIKELY_BUG_UNVERIFIED', 'EXPECTED_BEHAVIOR', 'REQUIREMENT_GAP',
                   'CONFIG_OR_DATA_ISSUE', 'INSUFFICIENT_EVIDENCE')
TEST_OUTCOMES = ('PASSED_WITH_EVIDENCE', 'FAILED_WITH_EVIDENCE', 'DESIGN_ONLY_NOT_RUN', 'BLOCKED', 'INCONCLUSIVE')
DISCOVERY_OUTCOMES = ('KNOWLEDGE_CAPTURED_PENDING_REVIEW', 'INSUFFICIENT_EVIDENCE')
INVESTIGATION_OUTCOMES = ('ANSWERED_WITH_EVIDENCE', 'REROUTED', 'INSUFFICIENT_EVIDENCE')
EXECUTION_STATUSES = ('PASS', 'FAIL', 'BLOCKED', 'NOT_RUN', 'INCONCLUSIVE', 'INFRA_ERROR')


@dataclass(frozen=True)
class Finding:
    finding_id: str
    statement: str
    label: str
    source_kind: str
    locator: str
    observed_at: str
    sha256: str = ''
    evidence_ref: str = ''
    approval_status: str = 'UNKNOWN'
    tags: tuple = ()
    supports: tuple = ()
    contradicts: tuple = ()

    def __post_init__(self):
        require(bool(self.finding_id and self.statement and self.locator), 'finding provenance incomplete')
        require(self.label in KNOWLEDGE_LABELS, 'invalid knowledge label')
        require(self.source_kind in SOURCE_KINDS, 'invalid source kind')
        require(self.approval_status in {'APPROVED', 'DRAFT', 'UNKNOWN', 'REJECTED'}, 'invalid approval status')
        timestamp(self.observed_at)
        if self.label not in {'HYPOTHESIS', 'UNKNOWN'}:
            require(bool(re.fullmatch(r'[a-f0-9]{64}', self.sha256)), 'source hash required')
        if self.label == 'VERIFIED_REQUIREMENT':
            require(self.source_kind in REQUIREMENT_AUTHORITY and self.approval_status == 'APPROVED',
                    'verified requirement needs an approved requirement-authority source')
        elif self.label == 'OBSERVED_BEHAVIOR':
            require(self.source_kind in OBSERVATION_KINDS and bool(self.evidence_ref),
                    'observed behaviour needs an observation source and evidence reference')
        elif self.label == 'SOURCE_INFERENCE':
            require(self.source_kind in INFERENCE_KINDS, 'inference needs a code/spec/config/knowledge source')

    @property
    def reproduced_here(self):
        return self.label == 'OBSERVED_BEHAVIOR' and self.source_kind in REPRODUCTION_KINDS


def as_expected(finding):
    """Only an approved requirement defines expected behaviour; As-Is never defines To-Be."""
    require(finding is not None and finding.label == 'VERIFIED_REQUIREMENT',
            'expected behaviour requires VERIFIED_REQUIREMENT, not ' + (finding.label if finding else 'nothing'))
    return finding


# --- Classifying what a QC run found: four kinds, each with its own destination ---
# BUG goes to Jira. CONFLICT and GAP go to BA/PO as questions, in a fixed shape a BA skill can read
# without asking back. UX goes into an improvement report and is NEVER logged as a bug.
FINDING_CLASSES = ('BUG', 'CONFLICT', 'GAP', 'UX')
# Fields a CONFLICT or GAP must carry. Fixed on purpose: the whole point is that the next reader does
# not have to come back and ask what was meant.
ASK_FIELDS = ('description', 'evidence', 'entities', 'consumption_points', 'risk', 'question')
UX_PRIORITIES = ('CAO', 'TRUNG', 'THAP')


@dataclass(frozen=True)
class Classified:
    """One thing a QC run found, and where it goes.

    Not a parallel evidence system: `evidence` points at `Finding` ids and at the evidence codes of the
    project's data flow map. This record only adds the verdict and the fields that verdict needs.
    """
    finding_id: str
    finding_class: str
    description: str
    evidence: tuple = ()
    entities: tuple = ()
    consumption_points: tuple = ()
    risk: str = ''
    question: str = ''
    # Deliberately empty: proposing what the business rule should be is BA/PO work, not QC's. A QC run
    # that fills this in is answering a question it was supposed to ask.
    proposal: str = ''
    # CONFLICT/GAP: exactly which cases wait on the answer. Everything else keeps running.
    blocks_cases: tuple = ()
    priority: str = ''
    screenshot: str = ''
    jira_key: str = ''

    def __post_init__(self):
        require(bool(self.finding_id and self.description), 'a classified finding needs an id and a description')
        require(self.finding_class in FINDING_CLASSES,
                'finding_class must be one of ' + ', '.join(FINDING_CLASSES))
        require(bool(self.evidence), 'a classified finding needs evidence: Finding ids or map evidence codes')
        require(not self.proposal,
                'proposal stays empty: deciding what the rule should be is BA/PO work, and a filled '
                'proposal is a question answered by the wrong party')
        if self.finding_class in {'CONFLICT', 'GAP'}:
            missing = [f for f in ASK_FIELDS if not getattr(self, f)]
            require(not missing, f'{self.finding_class} needs ' + ', '.join(missing) +
                    ' - this goes to BA/PO and has to be readable without a follow-up')
            require(not self.jira_key, f'{self.finding_class} is a question for BA/PO, not a bug ticket')
        if self.finding_class == 'CONFLICT':
            require(len(self.evidence) >= 2,
                    'CONFLICT names at least two sources: a conflict with one side is not a conflict')
        if self.finding_class == 'UX':
            require(self.priority in UX_PRIORITIES, 'UX needs priority ' + '/'.join(UX_PRIORITIES))
            require(bool(self.screenshot), 'UX needs a screenshot: "hard to use" is not reviewable as text')
            require(not self.jira_key, 'UX is an improvement report, never a bug ticket')
            require(not self.question, 'UX is not a question for BA/PO; it is a report')
        if self.finding_class == 'BUG':
            require(bool(self.entities) and bool(self.risk),
                    'BUG needs the data entities it touches and the risk, for the bug log Anh huong section')

    def public(self):
        return asdict(self)


def blocked_cases(records):
    """Which cases wait on an unanswered question - and only those.

    The rule is that an open question blocks the cases that depend on it, not the suite. So the answer
    is a map from case to the questions it waits on; a case not in the map runs normally.
    """
    waiting = {}
    for record in records:
        if record.finding_class not in {'CONFLICT', 'GAP'}:
            continue
        for case_id in record.blocks_cases:
            waiting.setdefault(case_id, []).append(record.finding_id)
    return {case: sorted(ids) for case, ids in sorted(waiting.items())}


def classification_summary(records):
    """Counts per class plus the two mistakes a reviewer is asked to look for."""
    counts = {name: 0 for name in FINDING_CLASSES}
    for record in records:
        counts[record.finding_class] += 1
    return {'counts': counts,
            'ux_logged_as_bug': [r.finding_id for r in records if r.finding_class == 'UX' and r.jira_key],
            'questions_without_blocked_cases': [r.finding_id for r in records
                                                if r.finding_class in {'CONFLICT', 'GAP'} and not r.blocks_cases]}


def knowledge_candidate(finding, task_id):
    """New project knowledge with provenance; review is a human step outside this code."""
    require(finding.label != 'UNKNOWN', 'unknowns are questions, not knowledge')
    return {'task_id': task_id, 'statement': finding.statement, 'label': finding.label,
            'provenance': {'source_kind': finding.source_kind, 'locator': finding.locator, 'sha256': finding.sha256,
                           'evidence_ref': finding.evidence_ref, 'observed_at': finding.observed_at},
            'review_status': 'PENDING_REVIEW', 'approved': False,
            'usable_as_oracle': False}


@dataclass(frozen=True)
class DiscoveryPlan:
    """Targeted discovery: one question, authorized source kinds, a step budget and a stop condition."""
    question: str
    allowed_sources: tuple
    max_steps: int = 5
    stop_on: tuple = ('VERIFIED_REQUIREMENT',)

    def __post_init__(self):
        require(bool(self.question), 'discovery question required')
        require(0 < self.max_steps <= 20, 'bounded discovery budget required')
        require(all(s in SOURCE_KINDS for s in self.allowed_sources), 'unknown discovery source')
        require(all(s in KNOWLEDGE_LABELS for s in self.stop_on), 'invalid stop label')


@dataclass(frozen=True)
class DiscoveryResult:
    question: str
    findings: tuple
    attempts: tuple
    stop_reason: str
    unknowns: tuple

    @property
    def answered(self):
        return self.stop_reason == 'ANSWERED'

    @property
    def requirement_search_complete(self):
        """Every requirement-authority source was actually searched (not skipped/unavailable)."""
        searched = {a['source'] for a in self.attempts if a['status'] in {'FOUND', 'NOT_FOUND'}}
        return set(REQUIREMENT_AUTHORITY) <= searched

    def public(self):
        return {'question': self.question, 'stop_reason': self.stop_reason, 'attempts': list(self.attempts),
                'findings': [asdict(f) for f in self.findings], 'unknowns': list(self.unknowns),
                'requirement_search_complete': self.requirement_search_complete}


def run_discovery(plan, providers):
    """Query authorized providers in authority order until answered, budget spent or sources exhausted.

    `providers` maps source kind -> callable(question) -> iterable of Finding. Providers are fixtures,
    local readers or host-agent observations; this function never opens connectors itself.
    """
    findings, attempts, steps, stop = [], [], 0, 'SOURCES_EXHAUSTED'
    for source in DISCOVERY_PRIORITY:
        if source not in plan.allowed_sources:
            attempts.append({'source': source, 'status': 'SKIPPED_NOT_AUTHORIZED'})
            continue
        if source not in providers:
            attempts.append({'source': source, 'status': 'UNAVAILABLE'})
            continue
        if steps >= plan.max_steps:
            attempts.append({'source': source, 'status': 'SKIPPED_BUDGET'})
            stop = 'BUDGET_EXHAUSTED'
            continue
        steps += 1
        found = tuple(providers[source](plan.question))
        require(all(isinstance(f, Finding) and f.source_kind == source for f in found), 'provider returned foreign finding')
        findings.extend(found)
        attempts.append({'source': source, 'status': 'FOUND' if found else 'NOT_FOUND', 'count': len(found)})
        if any(f.label in plan.stop_on for f in found):
            stop = 'ANSWERED'
            break
    unknowns = () if stop == 'ANSWERED' else (plan.question,)
    return DiscoveryResult(plan.question, tuple(findings), tuple(attempts), stop, unknowns)


@dataclass(frozen=True)
class Conclusion:
    outcome: str
    reasons: tuple
    evidence_refs: tuple = ()
    based_on: tuple = ()
    criteria: dict = field(default_factory=dict)


def _evidence(findings):
    return tuple(f.evidence_ref or f.locator for f in findings)


def conclude_retest(*, executed, fix_build_confirmed, reproduction_conditions_met, expected, observations,
                    symptom_observed, expected_matched=False):
    """Retest verdict. Absence of the symptom alone is never FIXED."""
    seen = [f for f in observations if f.reproduced_here]
    criteria = {'executed': bool(executed), 'fix_build_confirmed': bool(fix_build_confirmed),
                'reproduction_conditions_met': bool(reproduction_conditions_met),
                'expected_verified': bool(expected and expected.label == 'VERIFIED_REQUIREMENT'),
                'observations_with_evidence': len(seen), 'symptom_observed': symptom_observed,
                'expected_matched': bool(expected_matched)}
    if not executed:
        return Conclusion('BLOCKED', ('retest not executed through an authorized run',), criteria=criteria)
    if not seen:
        return Conclusion('INCONCLUSIVE', ('no observation with evidence from this retest',), criteria=criteria)
    if symptom_observed:
        return Conclusion('STILL_FAILING', ('original symptom observed after fix',), _evidence(seen), criteria=criteria)
    if not reproduction_conditions_met:
        return Conclusion('NOT_REPRODUCIBLE', ('reproduction conditions could not be recreated; symptom absence is not a fix',),
                          _evidence(seen), criteria=criteria)
    missing = [k for k in ('fix_build_confirmed', 'expected_verified', 'expected_matched') if not criteria[k]]
    if missing:
        return Conclusion('INCONCLUSIVE', tuple('missing:' + k for k in missing), _evidence(seen), criteria=criteria)
    return Conclusion('FIXED', ('expected behaviour asserted on confirmed fix build under original conditions',),
                      _evidence(seen) + (expected.locator,), criteria=criteria)


def conclude_triage(*, customer_report, discovery, expected, actual, actual_matches_expected=None,
                    config_or_data=None, control_matches_expected=False, based_on=()):
    """Customer-issue verdict; each outcome has an explicit evidence criterion."""
    reproduced = [f for f in actual if f.reproduced_here]
    verified = bool(expected and expected.label == 'VERIFIED_REQUIREMENT')
    customer_evidence = bool(customer_report and customer_report.evidence_ref)
    criteria = {'reproduced': bool(reproduced), 'expected_label': expected.label if expected else 'UNKNOWN',
                'customer_evidence': customer_evidence, 'actual_matches_expected': actual_matches_expected,
                'requirement_search_complete': discovery.requirement_search_complete if discovery else False,
                'config_or_data_evidence': bool(config_or_data and config_or_data.label in {'OBSERVED_BEHAVIOR', 'VERIFIED_REQUIREMENT'}),
                'control_matches_expected': bool(control_matches_expected)}
    refs = _evidence(reproduced)

    def done(outcome, *reasons):
        return Conclusion(outcome, reasons, refs, tuple(based_on), criteria)

    if verified and criteria['config_or_data_evidence'] and control_matches_expected and reproduced:
        return done('CONFIG_OR_DATA_ISSUE', 'behaviour follows config/data; control setup matches approved expected')
    if verified and reproduced and actual_matches_expected is False:
        return done('CONFIRMED_BUG', 'reproduced with evidence and contradicts approved requirement')
    if verified and reproduced and actual_matches_expected is True:
        return done('EXPECTED_BEHAVIOR', 'reproduced behaviour matches approved requirement')
    if verified and not reproduced and customer_evidence:
        return done('LIKELY_BUG_UNVERIFIED', 'customer evidence conflicts with requirement but not reproduced')
    if not verified and reproduced and criteria['requirement_search_complete']:
        return done('REQUIREMENT_GAP', 'behaviour observed; all requirement-authority sources searched, none defines it')
    if not verified and reproduced and expected and expected.label == 'SOURCE_INFERENCE' and actual_matches_expected is False:
        return done('LIKELY_BUG_UNVERIFIED', 'contradicts source inference only; needs requirement confirmation')
    return done('INSUFFICIENT_EVIDENCE', 'criteria for a stronger outcome not met')


def evidence_quality(findings):
    labels = {f.label for f in findings}
    observed = any(f.reproduced_here for f in findings)
    if 'VERIFIED_REQUIREMENT' in labels and observed:
        return 'STRONG'
    if 'VERIFIED_REQUIREMENT' in labels or 'OBSERVED_BEHAVIOR' in labels:
        return 'PARTIAL'
    if labels & {'SOURCE_INFERENCE', 'HYPOTHESIS'}:
        return 'WEAK'
    return 'NONE'
