"""Adaptive task routing: a structured record of the task type, per-type playbooks and code-confirmed steps.

The host model may classify intent and recommend steps; this module validates the type, keeps the
rationale, decides which playbook step is actually next from recorded facts, and refuses execution
steps without an allowed `qc_harness.execution.gate.evaluate` result. Nothing here runs a test or a connector.
"""
import functools
import re
import unicodedata
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from qc_harness.workspace import load as load_workspace
from .models import require, digest, now, ContractError
from .conclusions import (Conclusion, Finding, EXECUTION_STATUSES, RETEST_OUTCOMES, TRIAGE_OUTCOMES,
                          TEST_OUTCOMES, DISCOVERY_OUTCOMES, INVESTIGATION_OUTCOMES, evidence_quality)
from .gates import VALUE_DOMAINS, VALUE_WORDS

TASK_TYPES = ('FEATURE_TEST', 'BUG_RETEST', 'ISSUE_TRIAGE', 'SYSTEM_DISCOVERY', 'REGRESSION_TEST', 'SMOKE_TEST',
              'GENERAL_QC_INVESTIGATION')
# Bridge to the V3 TaskManifest vocabulary (qc_harness.qc_team.models.TASK_TYPES); informational only.
V3_MANIFEST_TYPE = {'FEATURE_TEST': 'FEATURE_TEST', 'BUG_RETEST': 'BUG_RETEST', 'ISSUE_TRIAGE': 'INCIDENT_INVESTIGATION',
                    'SYSTEM_DISCOVERY': 'EXPLORATORY', 'REGRESSION_TEST': 'REGRESSION', 'SMOKE_TEST': 'REGRESSION',
                    'GENERAL_QC_INVESTIGATION': 'EXPLORATORY'}
DECIDERS = ('HOST_MODEL', 'USER', 'RULES')
# Deterministic hints (Vietnamese/English). They advise and cross-check; they never override a valid choice.
INTENT_SIGNALS = {
    'BUG_RETEST': ('retest', 'test lại', 're-test', 'verify fix', 'xác nhận fix', 'đã fix', 'kiểm tra lại bug'),
    'ISSUE_TRIAGE': ('khách hàng', 'khách báo', 'customer', 'phản ánh', 'sự cố', 'incident', 'triage', 'có phải bug'),
    'SYSTEM_DISCOVERY': ('khám phá', 'discovery', 'tìm hiểu hệ thống', 'thiếu tài liệu', 'không có tài liệu',
                         'chưa có requirement', 'hoạt động thế nào'),
    'REGRESSION_TEST': ('regression', 'hồi quy', 'trước release', 'before release'),
    'SMOKE_TEST': ('smoke', 'sanity', 'kiểm tra nhanh', 'sau deploy', 'after deploy', 'health check'),
    'FEATURE_TEST': ('tính năng', 'feature', 'chức năng', 'user story', 'test case', 'acceptance criteria'),
}
INPUT_SIGNALS = {'customer_report': ('ISSUE_TRIAGE', 2), 'requirement_refs': ('FEATURE_TEST', 1),
                 'bug_key': ('BUG_RETEST', 1), 'suite': ('REGRESSION_TEST', 1)}
REQUIRED_INPUTS = {'BUG_RETEST': ('bug_key',), 'ISSUE_TRIAGE': ('customer_report',)}
PROD_ENVIRONMENTS = {'PROD', 'PRODUCTION', 'LIVE'}

READ_ONLY, ANALYSIS, EXECUTION, CONCLUSION = 'READ_ONLY', 'ANALYSIS', 'EXECUTION', 'CONCLUSION'

# --- Data impact analysis: a mandatory phase, run at a depth this module decides (never the host model) ---
IMPACT_STEP = 'data_impact_analysis'
LIGHT, FULL = 'LIGHT', 'FULL'
# Where a project keeps its own view of which data carries value.
DATA_FLOW_MAP = 'knowledge/data-flow-map.md'
IMPACT_CONFIG = 'knowledge/impact-config.yml'
# Generic value words only, and every one must be tied to money or value. Anything a particular
# business calls its own (loyalty coin, store credit, a named voucher scheme) belongs in that
# project's impact-config.yml, not in shared code.
#
# Dropped 2026-11-05 as too broad: 'permission' / 'quyền' (access control is not value — and a task
# that really is about permissions still goes FULL by declaring risk_domains), 'điểm' (folded to
# 'diem' it hit 'địa điểm', 'điểm đến', 'quan điểm' and even 'điểm tiêu thụ', this file's own
# vocabulary), 'discount' / 'chiết khấu' (present in nearly every commerce feature; the project's
# data flow map answers that question better).
# Các cụm ≥2 âm tiết của 'tiền' bù cho việc 'tiền' một âm tiết phải khớp đúng dấu: chúng sống sót
# qua việc bỏ dấu, nên "so tien cua don" vẫn vào FULL trong khi "tien do sprint" thì không.
CORE_VALUE_WORDS = ('money', 'refund', 'inventory', 'loyalty', 'invoice', 'payment', 'wallet',
                    'tiền', 'tồn kho', 'hóa đơn', 'thanh toán', 'hoàn tiền', 'ví tiền', 'số dư',
                    'số tiền', 'tiền hàng', 'trả tiền', 'thu tiền', 'tiền thừa', 'tiền mặt')
# --- Reviewer gate: bắt buộc ở mức FULL, bỏ qua ở LIGHT (self-check nhanh là đủ) ---
REVIEW_STEP = 'case_review'
ACCEPT, NEEDS_REVISION = 'ACCEPT', 'NEEDS_REVISION'
REVIEW_VERDICTS = (ACCEPT, NEEDS_REVISION)
# Reviewer khai gì khi đóng bước. `gaps` được rỗng khi ACCEPT, nhưng phải khai.
REVIEW_FACTS = ('reviewer_id', 'review_verdict', 'reviewed', 'gaps', 'reviewer_invocation', 'misclassified')
# `reviewer_invocation` là bằng chứng reviewer đã chạy trong context RIÊNG: id của lần gọi subagent,
# đường dẫn transcript, hay mã run. Phải tra lại được — đổi nhãn vai thì không tạo ra thứ này.
REVIEWER_INVOCATION = re.compile(r'[/:#-]|\d')
# Nhãn nghe như một lần gọi nhưng không trỏ tới đâu cả.
VAGUE_INVOCATIONS = {'subagent', 'reviewer', 'agent', 'task', 'self', 'manual', 'me', 'same session',
                     'cung phien', 'cùng phiên', 'da goi', 'đã gọi', 'yes', 'done', 'n/a', 'na', '-'}
# Tối đa MỘT vòng trả lại. Vòng thứ hai không treo task: thiếu sót được ghi vào báo cáo và đi tiếp.
# Lý do: kiểm soát không được làm chậm luồng test; một reviewer trả lại mãi là một reviewer chặn QC.
REVIEW_MAX_RETURNS = 1
# Bước bị mở lại khi reviewer trả lại.
REVIEW_REOPENS = 'test_design'
# Facts the host declares to close the step. Code checks they were declared, not that they are correct;
# whether the content holds up is for the reviewer gate and pam-qc-evidence-review.
IMPACT_FACTS = {LIGHT: ('evidence_checked', 'data_entities', 'consumption_points', 'impact_report'),
                FULL: ('evidence_checked', 'data_entities', 'consumption_points', 'impact_report',
                       'operation_matrix', 'invariants', 'open_questions')}
# `open_questions` may legitimately be empty; every other fact must carry something.
IMPACT_FACTS_MAY_BE_EMPTY = {'open_questions'}
# `evidence_checked` names each source looked at and what it gave. A source has to be findable again.
EVIDENCE_SOURCE = re.compile(r'/|\.md$|\.json$|\.xlsx$|\.csv$|^[A-Z][A-Z0-9]*-\d+|^memory[:/]|^scan:', re.I)
# Pha 1 cua buoc tra bang chung: quet TEN FILE toan du an theo mau, chi liet ke. Nguon ghi lai pha
# nay bat dau bang 'scan:' va ket qua phai co SO FILE khop.
EVIDENCE_SCAN = re.compile(r'^scan:', re.I)
# Ket qua cua dong scan phai mang mot con so: "14 file khop", "0 file", "khop 3"...
EVIDENCE_SCAN_COUNT = re.compile(r'\d')
# Answers that assert the lookup happened without saying what it found.
VAGUE_RESULTS = {'done', 'yes', 'y', 'checked', 'ok', 'okay', 'true', '1', 'no', 'none', 'na', 'n/a', 'nothing',
                 '-', 'xong', 'da tra', 'da kiem', 'da xem', 'co', 'khong', 'khong co'}
_ENTITY_CODE = re.compile(r'\bE-\d+\b', re.I)
# Index row of a data flow map: | E-03 | <name> | <value-bearing?> | ...
# Bo dau nhan manh quanh ma thuc the: mot bang viet `| **E-01** |` hay `| `E-01` |` van la mot
# dong hop le. Regex cu doi ma TRAN, nen mot map viet dam parse ra RONG — va rong khong phan
# biet duoc voi 'du an khong co map', tuc luat 'map truoc tu khoa' tat trong im lang.
_MAP_ROW = re.compile(r'^\|[\s*`_]*(E-\d+)[\s*`_]*\|[^|]*\|([^|]*)\|', re.I | re.M)


def _fold(text):
    """Strip Vietnamese diacritics so 'ví xu' and 'vi xu' match the same word.

    QC goals get typed both ways. Folding both sides keeps the depth decision from hanging on
    whether someone used diacritics.
    """
    nfd = unicodedata.normalize('NFD', text or '').casefold()
    return ''.join(c for c in nfd if not unicodedata.combining(c)).replace('đ', 'd').replace('đ', 'd')


def _needs_diacritics(word):
    """A one-syllable Vietnamese word must match with its diacritics; anything else matches folded.

    Folding is what lets 'vi xu' find 'ví xu', but on a single syllable it also makes 'tiền' match
    'tiến độ' and 'tiện ích'. Two syllables carry enough signal to survive folding; one does not.
    Words with no diacritics (every English term here) are unaffected.
    """
    w = str(word).strip()
    return len(w.split()) < 2 and _fold(w) != w.casefold()


def _prepare_words(words):
    """(needle, match_folded) per word, computed once so matching stays a plain substring test."""
    out = []
    for word in words:
        w = str(word).strip()
        if not w:
            continue
        out.append((w.casefold(), False) if _needs_diacritics(w) else (_fold(w), True))
    return tuple(out)



def _match_words(words, raw, folded):
    """Which of `words` appear in the text, each by its own rule."""
    return tuple(needle for needle, use_folded in _prepare_words(words)
                 if needle in (folded if use_folded else raw))


def _as_tuples(value, names):
    """JSON gives lists back; the dataclasses declare tuples. Convert only the declared ones."""
    return {k: (tuple(v) if k in names and isinstance(v, list) else v) for k, v in value.items()}


def _restore_finding(data):
    from .conclusions import Finding
    return Finding(**_as_tuples(data, {'tags', 'supports', 'contradicts'}))


def _restore_conclusion(data):
    return Conclusion(**_as_tuples(data, {'reasons', 'evidence_refs', 'based_on'}))


def _counts_refusals(method):
    """Log a refusal before letting it fly, so `run_log` can count how often a gate says no."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        except ContractError as exc:
            self._refuse(method.__name__, exc)
            raise
    return wrapper


def _parse_time(text):
    try:
        return datetime.fromisoformat(str(text))
    except (TypeError, ValueError):
        return None


def _read(root, relative):
    try:
        return (Path(root) / relative).read_text(encoding='utf-8')
    except (OSError, TypeError, ValueError):
        return ''


def map_value_entities(project_root):
    """Read the data flow map's index: {entity code -> does it carry value}.

    An unreadable or oddly written 'value?' cell counts as value-bearing: a map we cannot parse is a
    reason to analyse more, not less.
    """
    table = {}
    for code, cell in _MAP_ROW.findall(_read(project_root, DATA_FLOW_MAP)):
        folded = ''.join(c for c in _fold(cell) if c.isalpha())
        table[code.upper()] = False if folded == 'khong' else True
    return table


def project_value_words(project_root):
    """Business terms this project uses for value-bearing data, from its impact-config.yml."""
    text = _read(project_root, IMPACT_CONFIG)
    if not text.strip():
        return ()
    try:
        from qc_harness.quality.safety.policy import parse_simple_yaml
        words = parse_simple_yaml(text).get('value_words')
    except Exception:
        return ()
    # An inline `value_words: []` parses to the string '[]' in this YAML subset; only a real list counts,
    # otherwise the characters would be matched one by one.
    if not isinstance(words, (list, tuple)):
        return ()
    return tuple(str(w) for w in words if str(w).strip())


def impact_depth(facts=None, goal='', scope=(), project_root=None, explain=False):
    """How deep the mandatory data impact phase must go: FULL or LIGHT, decided here.

    Order matters. The project's own data flow map answers first - it is the thing QC maintains and
    the thing that knows which entities carry money, coin, stock or permission. Keywords are only the
    fallback for a project with no map yet, or an entity the map has not reached. Unclear signals
    resolve to FULL: extra analysis is cheap next to a missed money case.
    """
    facts = facts or {}
    decide = lambda depth, why: (depth, why) if explain else depth

    if facts.get('high_risk'):
        return decide(FULL, 'declared high_risk')
    if facts.get('value_entities'):
        return decide(FULL, 'declared value_entities: ' + ', '.join(map(str, facts['value_entities'])))
    hit = set(facts.get('risk_domains') or ()) & VALUE_DOMAINS
    if hit:
        return decide(FULL, 'risk_domains: ' + ', '.join(sorted(hit)))

    # Priority 1 - the project's data flow map.
    codes = [c.upper() for e in (facts.get('data_entities') or ()) for c in _ENTITY_CODE.findall(str(e))]
    table = map_value_entities(project_root) if project_root else {}
    if table and codes:
        valued = [c for c in codes if table.get(c)]
        if valued:
            return decide(FULL, 'data flow map: ' + ', '.join(sorted(set(valued))) + ' carry value')
        if all(c in table for c in codes):
            return decide(LIGHT, 'data flow map: no entity touched carries value')
        # Some entity is not in the map yet - fall through to keywords for those.

    # Priority 2 - keywords. Generic ones live here; business-specific ones in impact-config.yml.
    # Both sets go through the same matching rule, so a project word behaves no differently.
    words = CORE_VALUE_WORDS + (project_value_words(project_root) if project_root else ())
    raw = ' '.join([goal or '', *(scope or ()), *(map(str, facts.get('data_entities') or ()))]).casefold()
    found = _match_words(words, raw, _fold(raw))
    if found:
        return decide(FULL, 'value word: ' + ', '.join(sorted(set(found))))
    return decide(LIGHT, 'no value signal in map, facts or wording')


def _evidence_problems(value):
    """`evidence_checked` must name the sources looked at and what each one gave.

    Ca 01 of the missed-case postmortem: a step marked 'checked' while two measured operations sat
    unread in reports/ and logs/. A bare affirmation is what that looks like, so it is refused here.
    """
    shape = ('evidence_checked must name each source checked and what it gave, and must start with the '
             'phase-1 name sweep, e.g. {"scan:reports|evidence|EXEC-*|*REPORT*": "quet toan du an: 14 file '
             'khop", "reports/run_2026-11-04.md": "tim thay D16/D17 PASS", "logs/": "khong co"}')
    if isinstance(value, dict):
        items = list(value.items())
    elif isinstance(value, (list, tuple)):
        items = []
        for row in value:
            if isinstance(row, dict):
                items.append((row.get('source'), row.get('result')))
            elif isinstance(row, (list, tuple)) and len(row) == 2:
                items.append((row[0], row[1]))
            else:
                items.append((row, None))
    else:
        return [shape]
    if not items:
        return ['evidence_checked is empty; ' + shape]
    problems = []
    scans = []
    for source, result in items:
        src, res = str(source or '').strip(), str(result or '').strip()
        if not src:
            problems.append('a checked source is empty')
        elif not EVIDENCE_SOURCE.search(src):
            problems.append(f'source {src!r} is not a findable path or id (reports/…, logs/…, a case file, '
                            f'a ticket key, memory:…, or scan:… for the phase-1 sweep)')
        if not res:
            problems.append(f'source {src!r} has no result: say what it gave, or that it gave nothing')
        elif _fold(res) in VAGUE_RESULTS:
            problems.append(f'source {src!r} says {res!r}, which does not say what was found')
        elif EVIDENCE_SCAN.search(src) and not EVIDENCE_SCAN_COUNT.search(res):
            # Ca 06: khong co con so thi khong phan biet duoc "quet ra 0 file" voi "chua quet".
            problems.append(f'scan source {src!r} must say HOW MANY files matched, e.g. "quet toan du an: '
                            f'14 file khop" (0 is a valid count)')
    if not any(EVIDENCE_SCAN.search(str(src or '')) for src, _ in items):
        # Ca 06: mot DANH SACH THU MUC co dinh bo sot bang chung hai lan trong cung mot phien. Pha 1 quet
        # TEN FILE toan du an theo mau, nen no khong phu thuoc viec co nghi ra ten thu muc hay khong.
        problems.append('evidence_checked has no "scan:…" source: phase 1 is a name sweep over the WHOLE '
                        'project (reports/ evidence/ test-execution/ runs/ outputs/ _reviews/ logs/, and '
                        'EXEC-* *REPORT* *DEFECT* *run_* *execution* *regression* *triage* *findings*), '
                        'recorded with how many files matched. A fixed folder list missed real evidence '
                        'twice in one session (Ca 06)')
    return problems


@dataclass(frozen=True)
class Step:
    step_id: str
    kind: str
    when: tuple = ()      # ((fact, value), ...): step applies only if every fact equals value (missing = False)
    skill: str = ''       # canonical skill a host agent uses for this step

    def applies(self, facts):
        return all(bool(facts.get(name, False)) == value for name, value in self.when)


_AUTH = Step('authorize_execution', EXECUTION, skill='pam-qc-execution')


def _auth_if(fact):
    return Step('authorize_execution', EXECUTION, ((fact, True),), 'pam-qc-execution')


_DISCOVER = Step('targeted_discovery', READ_ONLY, (('expected_verified', False),), 'pam-qc-requirement-gate')
# Unconditional on purpose: the step most worth skipping is the one that catches the missed case.
_IMPACT = Step(IMPACT_STEP, ANALYSIS, skill='pam-qc-data-impact')
# Chỉ chạy khi bước impact đã đóng ở mức FULL (fact `impact_full` do code đặt, không phải model).
_REVIEW = Step(REVIEW_STEP, ANALYSIS, (('impact_full', True),), 'pam-qc-evidence-review')

PLAYBOOKS = {
    'FEATURE_TEST': (
        Step('load_context', READ_ONLY, skill='pam-project-context'),
        Step('requirement_analysis', ANALYSIS, skill='pam-qc-requirement-gate'),
        _DISCOVER,
        _IMPACT,
        Step('impact_assessment', ANALYSIS, (('high_risk', True),), 'pam-qc-system-impact'),
        Step('test_design', ANALYSIS, skill='pam-qc-test-planning'),
        _REVIEW,
        _auth_if('execution_requested'),
        Step('execute', EXECUTION, (('execution_requested', True),), 'pam-qc-execution'),
        Step('verify_results', ANALYSIS, (('execution_requested', True),), 'pam-qc-evidence-review'),
        Step('conclude', CONCLUSION, skill='pam-qc-handoff')),
    'BUG_RETEST': (
        Step('load_bug_context', READ_ONLY, skill='pam-tracker-reconciliation'),
        Step('identify_fix_build', READ_ONLY),
        Step('validate_reproduction_conditions', ANALYSIS),
        _DISCOVER,
        _IMPACT,
        _AUTH,
        Step('execute_retest', EXECUTION, skill='pam-qc-execution'),
        Step('verify_expected_actual', ANALYSIS, skill='pam-qc-evidence-review'),
        Step('assess_regression_risk', ANALYSIS, skill='pam-qc-system-impact'),
        Step('conclude', CONCLUSION, skill='pam-qc-handoff')),
    'ISSUE_TRIAGE': (
        Step('load_issue_report', READ_ONLY, skill='pam-thread-investigator'),
        Step('collect_customer_evidence', READ_ONLY),
        _DISCOVER,
        _auth_if('reproduction_requested'),
        Step('reproduce', EXECUTION, (('reproduction_requested', True),), 'pam-qc-execution'),
        Step('locate_root_cause_area', ANALYSIS, skill='pam-qc-system-impact'),
        Step('assess_business_impact', ANALYSIS, skill='pam-qc-impact'),
        Step('conclude', CONCLUSION, skill='pam-qc-handoff')),
    'SYSTEM_DISCOVERY': (
        Step('define_discovery_goal', ANALYSIS),
        Step('targeted_discovery', READ_ONLY, skill='pam-qc-requirement-gate'),
        Step('record_knowledge_candidates', ANALYSIS, skill='pam-project-context'),
        Step('list_unknowns', ANALYSIS),
        Step('conclude', CONCLUSION, skill='pam-qc-handoff')),
    'REGRESSION_TEST': (
        Step('load_context', READ_ONLY, skill='pam-project-context'),
        Step('select_regression_scope', ANALYSIS, skill='pam-qc-test-planning'),
        _IMPACT,
        Step('impact_assessment', ANALYSIS, skill='pam-qc-system-impact'),
        _REVIEW,
        _AUTH,
        Step('execute', EXECUTION, skill='pam-qc-execution'),
        Step('verify_results', ANALYSIS, skill='pam-qc-evidence-review'),
        Step('conclude', CONCLUSION, skill='pam-qc-handoff')),
    'SMOKE_TEST': (
        Step('load_context', READ_ONLY, skill='pam-project-context'),
        _AUTH,
        Step('execute', EXECUTION, skill='pam-qc-execution'),
        Step('verify_results', ANALYSIS, skill='pam-qc-evidence-review'),
        Step('conclude', CONCLUSION, skill='pam-qc-handoff')),
    'GENERAL_QC_INVESTIGATION': (
        Step('load_context', READ_ONLY, skill='pam-project-context'),
        Step('targeted_discovery', READ_ONLY, skill='pam-qc-intake'),
        Step('clarify_task', ANALYSIS, skill='pam-qc-intake'),
        Step('conclude', CONCLUSION, skill='pam-qc-handoff')),
}
# Steps reopened when new evidence refutes a hypothesis a conclusion relied on.
REASSESS_FROM = {'BUG_RETEST': 'verify_expected_actual', 'ISSUE_TRIAGE': 'locate_root_cause_area',
                 'SYSTEM_DISCOVERY': 'record_knowledge_candidates', 'FEATURE_TEST': 'verify_results',
                 'REGRESSION_TEST': 'verify_results', 'SMOKE_TEST': 'verify_results',
                 'GENERAL_QC_INVESTIGATION': 'clarify_task'}
OUTCOMES = {'BUG_RETEST': RETEST_OUTCOMES, 'ISSUE_TRIAGE': TRIAGE_OUTCOMES, 'SYSTEM_DISCOVERY': DISCOVERY_OUTCOMES,
            'FEATURE_TEST': TEST_OUTCOMES, 'REGRESSION_TEST': TEST_OUTCOMES, 'SMOKE_TEST': TEST_OUTCOMES,
            'GENERAL_QC_INVESTIGATION': INVESTIGATION_OUTCOMES}
RESIDUAL_RISKS = ('Direct host Bash/browser/Jira MCP calls are not guarded by this code; only runs submitted through '
                  'qc_harness.execution are gated.',
                  'Execution results are recorded, not re-run: evidence hashes bind them, but this layer cannot prove '
                  'the host used `python3 -m qc_harness.execution request`.')


def register_task_type(task_type, steps, outcomes, signals=(), required_inputs=(), reassess_from=None):
    """Add a workflow from a pack. A pack extends the engine; it can neither replace a type nor skip the gate."""
    global TASK_TYPES
    require(task_type not in TASK_TYPES, 'task type already defined: ' + task_type)
    ids = [s.step_id for s in steps]
    require(len(set(ids)) == len(ids) and bool(steps) and steps[-1].kind == CONCLUSION, 'a workflow ends in one conclusion')
    for index, step in enumerate(steps):
        require(step.kind in (READ_ONLY, ANALYSIS, EXECUTION, CONCLUSION), 'unknown step kind: ' + step.kind)
        if step.kind == EXECUTION and step.step_id != 'authorize_execution':
            require('authorize_execution' in ids[:index], 'an execution step must follow authorize_execution')
    require(bool(outcomes), 'a workflow declares its outcomes')
    TASK_TYPES += (task_type,)
    PLAYBOOKS[task_type] = tuple(steps)
    OUTCOMES[task_type] = tuple(outcomes)
    REASSESS_FROM[task_type] = reassess_from or ids[0]
    INTENT_SIGNALS[task_type] = tuple(signals)
    if required_inputs:
        REQUIRED_INPUTS[task_type] = tuple(required_inputs)


def suggest(goal, inputs=None):
    """Rank task types by deterministic signals; ties and zero scores mean ambiguity."""
    text, inputs = (goal or '').casefold(), inputs or {}
    scores = {t: [] for t in TASK_TYPES}
    for task_type, words in INTENT_SIGNALS.items():
        scores[task_type] += ['intent:' + w for w in words if w in text]
    for key, (task_type, weight) in INPUT_SIGNALS.items():
        if inputs.get(key):
            scores[task_type] += ['input:' + key] * weight
    return sorted(((t, len(s), tuple(s)) for t, s in scores.items()), key=lambda r: (-r[1], TASK_TYPES.index(r[0])))


@dataclass(frozen=True)
class RoutingDecision:
    task_id: str
    project_id: str
    goal: str
    task_type: str
    decided_by: str
    rationale: str
    signals: tuple
    candidates: tuple
    ambiguous: bool
    missing_inputs: tuple
    blocking_questions: tuple
    rule_disagreement: str
    recorded_at: str
    decision_hash: str = ''

    @property
    def v3_manifest_type(self):
        return V3_MANIFEST_TYPE.get(self.task_type, 'EXPLORATORY')

    def public(self):
        return {**asdict(self), 'v3_manifest_type': self.v3_manifest_type}


def route(task_id, project_id, goal, inputs=None, proposed_type=None, decided_by='HOST_MODEL', rationale=''):
    """Record a routing choice. A proposed type must be valid and justified; rules only cross-check it."""
    inputs = inputs or {}
    require(bool(task_id and goal), 'task id and goal required')
    require(decided_by in DECIDERS, 'unknown decider')
    ranked = suggest(goal, inputs)
    top, runner_up = ranked[0], ranked[1]
    disagreement = ''
    if proposed_type is not None:
        require(proposed_type in TASK_TYPES, 'unknown task type: ' + str(proposed_type))
        require(decided_by != 'RULES', 'a proposed type is decided by HOST_MODEL or USER')
        require(bool(rationale.strip()), 'routing rationale required for a proposed type')
        task_type, ambiguous = proposed_type, False
        if top[1] >= 2 and top[0] != proposed_type and dict((t, s) for t, s, _ in ranked)[proposed_type] == 0:
            disagreement = f'rules favour {top[0]} ({", ".join(top[2])}); kept {proposed_type} per rationale'
    elif top[1] == 0 or top[1] == runner_up[1]:
        task_type, ambiguous, decided_by = 'GENERAL_QC_INVESTIGATION', True, 'RULES'
        rationale = rationale or 'no unique intent signal; start read-only investigation'
    else:
        task_type, ambiguous, decided_by = top[0], False, 'RULES'
        rationale = rationale or 'deterministic signals: ' + ', '.join(top[2])
    missing = tuple(k for k in REQUIRED_INPUTS.get(task_type, ()) if not inputs.get(k))
    blocking = tuple([f"Q-PROJECT: which project ({', '.join(sorted(load_workspace().project_ids()))})?"]
                     if not project_id else [])
    body = dict(task_id=task_id, project_id=project_id, goal=goal, task_type=task_type, decided_by=decided_by,
                rationale=rationale, signals=dict((t, s) for t, _, s in ranked)[task_type],
                candidates=tuple((t, n) for t, n, _ in ranked if n), ambiguous=ambiguous, missing_inputs=missing,
                blocking_questions=blocking, rule_disagreement=disagreement, recorded_at=now())
    return RoutingDecision(**body, decision_hash=digest(body))


@dataclass
class AdaptiveRun:
    decision: RoutingDecision
    facts: dict = field(default_factory=dict)
    status: str = 'ACTIVE'                   # ACTIVE | BLOCKED | COMPLETED
    done: dict = field(default_factory=dict)
    findings: list = field(default_factory=list)
    hypotheses: dict = field(default_factory=dict)
    questions: list = field(default_factory=list)
    history: list = field(default_factory=list)
    authorization: object = None
    execution_results: list = field(default_factory=list)
    conclusion: object = None
    blocked_reason: str = ''
    refusals: list = field(default_factory=list)
    review_returns: int = 0
    unresolved_gaps: tuple = ()
    _root_cache: object = None

    @classmethod
    def start(cls, decision, facts=None):
        run = cls(decision, dict(facts or {}))
        run._log('ROUTED', task_type=decision.task_type, decided_by=decision.decided_by, rationale=decision.rationale,
                 decision_hash=decision.decision_hash)
        run.questions.extend(decision.blocking_questions)
        if decision.ambiguous:
            # Non-blocking: read-only steps may proceed; clarify_task blocks if still unresolved.
            run.questions.append('Q-INTENT: which outcome do you need (retest, triage, feature test, discovery, ...)?')
        if decision.blocking_questions:
            run._block('blocking question before any step: ' + decision.blocking_questions[0])
        return run

    @property
    def playbook(self):
        return PLAYBOOKS[self.decision.task_type]

    def _log(self, kind, **data):
        self.history.append({'kind': kind, 'at': now(), **data})

    def _block(self, reason):
        self.status, self.blocked_reason = 'BLOCKED', reason
        self._log('BLOCKED', reason=reason)

    def project_root(self):
        """The project's folder, or None. Soft on purpose: a map we cannot find must not stop the run."""
        if self._root_cache is None:
            self._root_cache = ''
            try:
                from .provenance import ProjectRegistry
                self._root_cache = ProjectRegistry().resolve(self.decision.project_id)['project_root']
            except Exception:
                pass
        return self._root_cache or None

    def impact_depth(self, facts=None, explain=False):
        merged = {**self.facts, **(facts or {})}
        return impact_depth(merged, goal=self.decision.goal, project_root=self.project_root(), explain=explain)

    def plan(self):
        rows = []
        for step in self.playbook:
            state = 'DONE' if step.step_id in self.done else 'PENDING' if step.applies(self.facts) else 'SKIPPED'
            row = {'step': step.step_id, 'kind': step.kind, 'skill': step.skill, 'state': state,
                   'condition': [f'{k}={v}' for k, v in step.when]}
            if step.step_id == IMPACT_STEP:
                depth, why = self.impact_depth(explain=True)
                row.update(impact_depth=depth, impact_reason=why, requires=list(IMPACT_FACTS[depth]))
            rows.append(row)
        return rows

    def next_step(self):
        if self.status != 'ACTIVE':
            return None
        return next((s for s in self.playbook if s.step_id not in self.done and s.applies(self.facts)), None)

    def recommend(self, step_id, reason, by='HOST_MODEL'):
        """Model suggestion. Logged as unconfirmed; only `complete`/`authorize`/... change state."""
        nxt = self.next_step()
        accepted = bool(nxt and nxt.step_id == step_id)
        self._log('RECOMMENDATION', step=step_id, by=by, reason=reason, confirmed=False,
                  code_next=nxt.step_id if nxt else None, would_accept=accepted)
        return accepted

    def _expect(self, step_id, kinds):
        require(self.status == 'ACTIVE', f'run is {self.status}: {self.blocked_reason}')
        nxt = self.next_step()
        require(nxt is not None and nxt.step_id == step_id, f'illegal step {step_id}; code-confirmed next is '
                                                           f'{nxt.step_id if nxt else None}')
        require(nxt.kind in kinds, f'{step_id} is {nxt.kind}; use the matching method')
        return nxt

    def _check_impact(self, facts):
        """Refuse to close the mandatory data impact phase until its facts are declared.

        Checked before anything is recorded, so a refusal leaves the run untouched. Code verifies the
        declaration exists and is specific enough to re-check; whether its content is right is for the
        reviewer gate and pam-qc-evidence-review.
        """
        merged = {**self.facts, **(facts or {})}
        depth, why = self.impact_depth(facts, explain=True)
        missing = [k for k in IMPACT_FACTS[depth]
                   if k not in merged or (not merged[k] and k not in IMPACT_FACTS_MAY_BE_EMPTY)]
        require(not missing, f'{IMPACT_STEP} at depth {depth} ({why}) needs declared facts: ' + ', '.join(missing))
        problems = _evidence_problems(merged['evidence_checked'])
        require(not problems, f'{IMPACT_STEP}: evidence_checked rejected - ' + '; '.join(problems))
        return depth

    def _check_review(self, facts):
        """Reviewer gate: kiểm khai báo, và cho trả lại đúng một vòng.

        Người viết case không tự review được chính mình, nên `reviewer_id` phải khác `actor` của các
        bước trước. Code chỉ kiểm điều kiểm được: có khai đủ không, có độc lập không, đã trả lại mấy
        vòng. Nội dung thiếu sót là việc của reviewer.
        """
        merged = {**self.facts, **(facts or {})}
        # `gaps` và `misclassified` được rỗng (= không tìm thấy gì), nhưng phải khai.
        optional_empty = {'gaps', 'misclassified'}
        missing = [k for k in REVIEW_FACTS if k not in merged or (not merged[k] and k not in optional_empty)]
        require(not missing, f'{REVIEW_STEP} needs declared facts: ' + ', '.join(missing))
        verdict = str(merged['review_verdict']).upper()
        require(verdict in REVIEW_VERDICTS, f'{REVIEW_STEP}: review_verdict must be one of ' + ', '.join(REVIEW_VERDICTS))
        invocation = str(merged['reviewer_invocation']).strip()
        require(len(invocation) >= 8 and REVIEWER_INVOCATION.search(invocation)
                and _fold(invocation).casefold() not in VAGUE_INVOCATIONS,
                f'{REVIEW_STEP}: reviewer_invocation must reference the actual reviewer run so it can be '
                f'looked up later (subagent/task id, transcript path, run id) - got {invocation!r}')
        author = str(merged.get('case_author') or '').strip().casefold()
        reviewer = str(merged['reviewer_id']).strip().casefold()
        require(not author or reviewer != author,
                f'{REVIEW_STEP}: reviewer_id must differ from case_author ({reviewer!r}); renaming a role '
                f'does not create independence')
        if verdict == NEEDS_REVISION:
            require(merged['gaps'], f'{REVIEW_STEP}: NEEDS_REVISION must list the gaps it found')
            if self.review_returns >= REVIEW_MAX_RETURNS:
                # Hết quota trả lại: ghi thiếu sót vào báo cáo rồi đi tiếp, không treo task.
                return verdict, tuple(merged['gaps'])
        return verdict, ()

    def _apply_review(self, verdict, facts):
        """Trả lại một vòng thì mở lại bước thiết kế case; vòng sau thì đi tiếp kèm thiếu sót."""
        if verdict != NEEDS_REVISION:
            return False
        gaps = tuple((facts or {}).get('gaps') or self.facts.get('gaps') or ())
        if self.review_returns < REVIEW_MAX_RETURNS:
            self.review_returns += 1
            self.done.pop(REVIEW_STEP, None)
            self.done.pop(REVIEW_REOPENS, None)
            self._log('REVIEW_RETURNED', round=self.review_returns, gaps=list(gaps), reopened=REVIEW_REOPENS)
            return True
        self.unresolved_gaps = gaps
        self._log('REVIEW_GAPS_CARRIED', round=self.review_returns + 1, gaps=list(gaps),
                  note='review return quota spent; gaps reported instead of blocking the task')
        return False

    @_counts_refusals
    def complete(self, step_id, facts=None, findings=(), note=''):
        step = self._expect(step_id, (READ_ONLY, ANALYSIS))
        depth = self._check_impact(facts) if step_id == IMPACT_STEP else ''
        review = self._check_review(facts) if step_id == REVIEW_STEP else None
        for f in findings:
            self.add_finding(f)
        self.facts.update(facts or {})
        if depth:
            # Điều kiện của reviewer gate do code đặt từ mức đã tính, không nhận khai từ host.
            self.facts['impact_full'] = depth == FULL
        if step_id == 'clarify_task' and self.decision.ambiguous and not self.facts.get('intent_resolved'):
            self._block('task intent still ambiguous after read-only investigation')
            return
        self.done[step_id] = {'at': now(), 'note': note, 'findings': [f.finding_id for f in findings]}
        self._log('TRANSITION', step=step_id, confirmed=True, facts=sorted((facts or {}).keys()),
                  **({'impact_depth': depth} if depth else {}),
                  **({'review_verdict': review[0]} if review else {}))
        if review and self._apply_review(review[0], facts):
            return

    @_counts_refusals
    def authorize(self, request, **gate_kwargs):
        """Run the existing execution gate. PROD-like targets block here even if a gate stub would allow."""
        from qc_harness.execution.gate import evaluate
        self._expect('authorize_execution', (EXECUTION,))
        require(request.project_id == self.decision.project_id and request.task_id == self.decision.task_id,
                'run request is not for this task')
        result = evaluate(request, **gate_kwargs)
        prod = (request.environment or '').strip().upper() in PROD_ENVIRONMENTS
        allowed = result.allowed and not prod
        self.authorization = {'allowed': allowed, 'environment': request.environment, 'base_url': request.base_url,
                              'checks': result.checks + ([{'check': 'ADAPTIVE_PROD_GUARD', 'status': 'FAIL',
                                                           'reason': 'production execution is never run'}] if prod else [])}
        self._log('AUTHORIZATION', allowed=allowed, failed=[c['check'] for c in self.authorization['checks'] if c['status'] != 'PASS'])
        if not allowed:
            self._block('execution gate denied: ' + '; '.join(f"{c['check']}: {c['reason']}" for c in self.authorization['checks'] if c['status'] != 'PASS'))
            return self.authorization
        self.done['authorize_execution'] = {'at': now(), 'environment': request.environment}
        return self.authorization

    @_counts_refusals
    def record_execution(self, step_id, results):
        """Record runner output produced through qc_harness.execution. PASS/FAIL need bound evidence."""
        self._expect(step_id, (EXECUTION,))
        require(bool(self.authorization and self.authorization['allowed']), 'no allowed execution authorization')
        require(bool(results), 'empty execution result')
        for r in results:
            require(r['status'] in EXECUTION_STATUSES, 'invalid execution status')
            if r['status'] in {'PASS', 'FAIL'}:
                ev = r.get('evidence', ())
                require(bool(ev) and all(isinstance(e, Finding) and e.reproduced_here for e in ev),
                        f"{r['case_id']}: {r['status']} needs observation evidence from this run")
                for e in ev:
                    self.add_finding(e)
        self.execution_results.extend(results)
        self.facts['executed'] = True
        self.done[step_id] = {'at': now(), 'results': len(results)}
        self._log('TRANSITION', step=step_id, confirmed=True, statuses=[r['status'] for r in results])

    def add_hypothesis(self, hypothesis_id, statement):
        self.hypotheses[hypothesis_id] = {'statement': statement, 'status': 'OPEN'}
        self._log('HYPOTHESIS', id=hypothesis_id)

    def add_finding(self, finding):
        require(isinstance(finding, Finding), 'finding contract required')
        if any(f.finding_id == finding.finding_id for f in self.findings):
            return
        self.findings.append(finding)
        for hid in finding.supports:
            if self.hypotheses.get(hid, {}).get('status') == 'OPEN':
                self.hypotheses[hid]['status'] = 'SUPPORTED'
        refuted = [h for h in finding.contradicts if self.hypotheses.get(h, {}).get('status') in {'OPEN', 'SUPPORTED'}]
        for hid in refuted:
            self.hypotheses[hid]['status'] = 'REFUTED'
        if refuted:
            self.reassess('evidence ' + finding.finding_id + ' refutes ' + ', '.join(refuted))

    def reassess(self, reason):
        """Reopen analysis from the type's reassessment step; a stale conclusion is withdrawn, not kept."""
        start = REASSESS_FROM[self.decision.task_type]
        ids = [s.step_id for s in self.playbook]
        reopened = [i for i in ids[ids.index(start):] if i in self.done]
        for i in reopened:
            self.done.pop(i)
        withdrawn = self.conclusion.outcome if self.conclusion else None
        self.conclusion = None
        if self.status == 'COMPLETED':
            self.status = 'ACTIVE'
        self._log('REASSESS', reason=reason, reopened=reopened, withdrawn_conclusion=withdrawn)

    def block(self, reason, question=''):
        if question:
            self.questions.append(question)
        self._block(reason)

    def resume(self, reason, facts=None, answered=()):
        """Resume after BLOCKED. Prior authorization never carries over: execution must re-pass the gate."""
        require(self.status == 'BLOCKED', 'only a blocked run resumes')
        require(bool(reason), 'resume reason required')
        self.questions = [q for q in self.questions if not any(q.startswith(a) for a in answered)]
        self.facts.update(facts or {})
        self.authorization = None
        if 'authorize_execution' in self.done and not self.facts.get('executed'):
            self.done.pop('authorize_execution')
        self.status, self.blocked_reason = 'ACTIVE', ''
        self._log('RESUME', reason=reason, answered=list(answered))

    def reroute(self, decision, reason):
        """Switch to a better-fitting playbook after investigation; findings carry over, steps do not."""
        require(decision.task_id == self.decision.task_id and decision.project_id == self.decision.project_id,
                'reroute must keep task and project')
        require(not decision.ambiguous, 'reroute target must be unambiguous')
        self._log('REROUTE', from_type=self.decision.task_type, to_type=decision.task_type, reason=reason)
        self.decision, self.done, self.authorization, self.conclusion = decision, {}, None, None
        self.questions = [q for q in self.questions if not q.startswith('Q-INTENT')]
        if self.status == 'BLOCKED':
            self.status, self.blocked_reason = 'ACTIVE', ''

    @_counts_refusals
    def conclude(self, conclusion):
        self._expect('conclude', (CONCLUSION,))
        require(isinstance(conclusion, Conclusion), 'conclusion contract required')
        require(conclusion.outcome in OUTCOMES[self.decision.task_type],
                f'{conclusion.outcome} is not a {self.decision.task_type} outcome')
        require(all(self.hypotheses.get(h, {}).get('status') != 'REFUTED' for h in conclusion.based_on),
                'conclusion relies on a refuted hypothesis')
        if conclusion.outcome == 'PASSED_WITH_EVIDENCE':
            require(bool(self.execution_results) and all(r['status'] == 'PASS' for r in self.execution_results),
                    'PASS requires executed results that all passed with evidence')
        self.conclusion = conclusion
        self.done['conclude'] = {'at': now(), 'outcome': conclusion.outcome}
        self.status = 'COMPLETED'
        self._log('TRANSITION', step='conclude', confirmed=True, outcome=conclusion.outcome)

    def _refuse(self, method, exc):
        """Record a gate refusal, then let it fly.

        Counted because the standing rule is that these controls must not slow QC down. A rule that
        refuses often is either wrong or badly explained, and that only shows up in numbers.
        """
        reason = str(exc).split('\n')[0][:200]
        self.refusals.append({'at': now(), 'method': method, 'reason': reason})
        self._log('REFUSED', method=method, reason=reason)

    def run_log(self):
        """What the controls cost this run: depth, seconds per phase, how often a gate refused.

        Derived from `history`, which already timestamps every state change - no extra bookkeeping to
        drift out of sync.
        """
        entries = [h for h in self.history if h['kind'] != 'RECOMMENDATION']
        phases, previous = [], None
        for entry in entries:
            at = _parse_time(entry['at'])
            if previous is not None and at is not None:
                phases.append({'phase': entry.get('step') or entry['kind'],
                               'seconds': round((at - previous).total_seconds(), 3)})
            previous = at if at is not None else previous
        depth = next((h.get('impact_depth') for h in reversed(self.history) if h.get('impact_depth')), None)
        by_method = {}
        for refusal in self.refusals:
            by_method[refusal['method']] = by_method.get(refusal['method'], 0) + 1
        return {'impact_depth': depth, 'phases': phases,
                'total_seconds': round(sum(p['seconds'] for p in phases), 3),
                'gate_refusals': len(self.refusals), 'gate_refusals_by_method': by_method,
                'review_returns': self.review_returns,
                'steps_done': len(self.done), 'steps_in_playbook': len(self.playbook)}

    def report(self):
        """Keep workflow, execution, conclusion, evidence and open questions as separate claims."""
        statuses = [r['status'] for r in self.execution_results]
        if self.execution_results:
            execution = 'EXECUTED'
        elif self.authorization and not self.authorization['allowed']:
            execution = 'BLOCKED'
        else:
            execution = 'NOT_RUN'
        return {'task_id': self.decision.task_id, 'project_id': self.decision.project_id,
                'task_type': self.decision.task_type, 'routing': {'decided_by': self.decision.decided_by,
                                                                 'rationale': self.decision.rationale,
                                                                 'ambiguous': self.decision.ambiguous,
                                                                 'rule_disagreement': self.decision.rule_disagreement},
                'workflow_status': self.status, 'blocked_reason': self.blocked_reason, 'steps': self.plan(),
                'test_execution': {'status': execution, 'results': {s: statuses.count(s) for s in sorted(set(statuses))}},
                'investigation_conclusion': asdict(self.conclusion) if self.conclusion else None,
                'evidence_quality': evidence_quality(self.findings),
                'hypotheses': self.hypotheses,
                'unresolved_questions': list(self.questions) + [f'UNKNOWN: {f.statement}' for f in self.findings if f.label == 'UNKNOWN'],
                'run_log': self.run_log(),
                'case_review': {'required': bool(self.facts.get('impact_full')),
                                'verdict': self.facts.get('review_verdict'),
                                'reviewer_id': self.facts.get('reviewer_id'),
                                'reviewer_invocation': self.facts.get('reviewer_invocation'),
                                'returns': self.review_returns,
                                'misclassified': list(self.facts.get('misclassified') or ()),
                                'unresolved_gaps': list(self.unresolved_gaps)},
                'release_verdict': 'NOT_EVALUATED', 'residual_risks': list(RESIDUAL_RISKS)}

    SNAPSHOT_SCHEMA = 'qc_harness.adaptive_run.v1'

    def snapshot(self):
        """Everything needed to continue this run in another process.

        `save()` writes append-only evidence; this is the resumable state. Without it there is no way
        to close one step per CLI call, and then nothing forces a real session through the mandatory
        phases - the gate only fires when something calls `complete()`.
        """
        return {'schema': self.SNAPSHOT_SCHEMA, 'decision': self.decision.public(), 'facts': dict(self.facts),
                'status': self.status, 'done': dict(self.done), 'findings': [asdict(f) for f in self.findings],
                'hypotheses': dict(self.hypotheses), 'questions': list(self.questions), 'history': list(self.history),
                'authorization': self.authorization, 'execution_results': list(self.execution_results),
                'conclusion': asdict(self.conclusion) if self.conclusion else None,
                'blocked_reason': self.blocked_reason, 'refusals': list(self.refusals),
                'review_returns': self.review_returns, 'unresolved_gaps': list(self.unresolved_gaps)}

    @classmethod
    def restore(cls, data):
        """Rebuild a run from `snapshot()`. Tuples survive the JSON round trip as tuples again."""
        require(isinstance(data, dict) and data.get('schema') == cls.SNAPSHOT_SCHEMA,
                'unknown adaptive run snapshot schema')
        fields = {f: data['decision'][f] for f in RoutingDecision.__dataclass_fields__ if f in data['decision']}
        fields['candidates'] = tuple(tuple(c) for c in fields.get('candidates') or ())
        for name in ('signals', 'missing_inputs', 'blocking_questions'):
            fields[name] = tuple(fields.get(name) or ())
        run = cls(RoutingDecision(**fields), dict(data.get('facts') or {}))
        run.status = data.get('status', 'ACTIVE')
        run.done = dict(data.get('done') or {})
        run.findings = [_restore_finding(f) for f in data.get('findings') or ()]
        run.hypotheses = dict(data.get('hypotheses') or {})
        run.questions = list(data.get('questions') or ())
        run.history = list(data.get('history') or ())
        run.authorization = data.get('authorization')
        run.execution_results = list(data.get('execution_results') or ())
        conclusion = data.get('conclusion')
        run.conclusion = _restore_conclusion(conclusion) if conclusion else None
        run.blocked_reason = data.get('blocked_reason', '')
        run.refusals = list(data.get('refusals') or ())
        run.review_returns = int(data.get('review_returns') or 0)
        run.unresolved_gaps = tuple(data.get('unresolved_gaps') or ())
        return run

    def save(self, store_root):
        """Append-only snapshot through the existing RunStore (local files only)."""
        import uuid
        from .storage import RunStore
        store = RunStore(store_root)
        run = store.create_run(self.decision.project_id, self.decision.task_id, 'adaptive-' + uuid.uuid4().hex[:12])
        relative = str(run.relative_to(store.root))
        store.append(relative, 'ROUTING_DECISION', self.decision.public())
        store.append(relative, 'ADAPTIVE_REPORT', {**self.report(), 'history': self.history,
                                                   'findings': [asdict(f) for f in self.findings]})
        return str(run)
