"""Project Intelligence: read-only QC knowledge extracted from the synced local Chat database.

Host agents query this instead of running `gws`: Host → this module → `.pam/chat.sqlite3` (opened
read-only). Derived items live in a separate `.pam/project_intel.sqlite3`; the Chat DB schema is not
changed (rollback = delete that file). Every read is limited to spaces that are both approved in
`config/chat.json` (ChatAccess) and mapped to the project in `config/project-sources.yaml`.

Extraction is deterministic keyword matching. A single message never becomes a CONFIRMED decision:
confirmation needs a later reply from a different sender in the same thread. Sender role or model
confidence is never evidence. Chat items enter QC as HYPOTHESIS / SOURCE_INFERENCE, never as an
approved requirement; overlaps with documented requirements become conflict records.
"""
import argparse
import hashlib
import json
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..chat_access import ChatAccess, space_of
from qc_harness.security.privacy import PrivacyValidator
from ..quality.safety.policy import parse_simple_yaml
from .retrieval.entity_resolver import extract_jira_keys
from qc_harness.paths import HOME

ROOT = HOME
CHAT_DB = ROOT / '.pam' / 'chat.sqlite3'
INTEL_DB = ROOT / '.pam' / 'project_intel.sqlite3'
SOURCES = ROOT / 'config' / 'project-sources.yaml'
SCHEMA_VERSION = 1

ITEM_TYPES = ('BUSINESS_DECISION', 'REQUIREMENT_CHANGE', 'FEATURE_CLARIFICATION', 'DEV_FIX_NOTICE',
              'DEPLOYMENT_NOTICE', 'CUSTOMER_ISSUE', 'QC_TEST_REQUEST', 'TEST_RISK', 'OPEN_QUESTION')
DECISION_TYPES = ('BUSINESS_DECISION', 'REQUIREMENT_CHANGE')
DECISION_STATUSES = ('PROPOSED', 'CONFIRMED', 'DISPUTED', 'SUPERSEDED', 'UNKNOWN')
# Notices are REPORTED (what someone said happened); questions are OPEN or ANSWERED.
SIGNALS = {
    'BUSINESS_DECISION': ('chốt', 'quyết định', 'thống nhất', 'decided', 'decision', 'approve'),
    'REQUIREMENT_CHANGE': ('thay đổi yêu cầu', 'đổi lại', 'change request', 'từ nay', 'không còn', 'bỏ tính năng',
                           'thay vì', 'đổi rule', 'đổi logic'),
    'FEATURE_CLARIFICATION': ('làm rõ', 'nghĩa là', 'clarify', 'hiểu là', 'ý là', 'tức là'),
    'DEV_FIX_NOTICE': ('đã fix', 'fix xong', 'đã sửa', 'fixed', 'đã xử lý lỗi', 'resolved'),
    'DEPLOYMENT_NOTICE': ('deploy', 'đã lên stg', 'đã lên dev', 'up stg', 'release', 'đã build', 'lên production'),
    'CUSTOMER_ISSUE': ('khách hàng', 'khách báo', 'khách phản ánh', 'customer', 'cửa hàng báo', 'store báo'),
    'QC_TEST_REQUEST': ('nhờ test', 'test giúp', 'retest', 'qc check', 'kiểm tra giúp', 'nhờ qc', 'test lại'),
    'TEST_RISK': ('rủi ro', 'risk', 'ảnh hưởng', 'regression', 'cẩn thận', 'side effect'),
}
CONFIRM = ('ok chốt', 'đồng ý', 'confirmed', 'xác nhận', 'approve', 'approved', 'chốt vậy', 'duyệt')
DISPUTE = ('không đồng ý', 'chưa chốt', 'khoan', 'không phải vậy', 'not agree', 'disagree', 'sai rồi', 'chưa đúng')
REQ_ID = re.compile(r'\b(BR|FR|UC|AC|REQ|NFR)[-_ ]?(\d+(?:\.\d+)*)\b', re.I)
RELEVANCE = {
    'BUG_RETEST': ('DEV_FIX_NOTICE', 'DEPLOYMENT_NOTICE', 'REQUIREMENT_CHANGE', 'BUSINESS_DECISION', 'CUSTOMER_ISSUE'),
    'ISSUE_TRIAGE': ('CUSTOMER_ISSUE', 'FEATURE_CLARIFICATION', 'BUSINESS_DECISION', 'REQUIREMENT_CHANGE'),
    'FEATURE_TEST': ('REQUIREMENT_CHANGE', 'QC_TEST_REQUEST', 'FEATURE_CLARIFICATION', 'BUSINESS_DECISION'),
    'SYSTEM_DISCOVERY': ('BUSINESS_DECISION', 'FEATURE_CLARIFICATION', 'OPEN_QUESTION'),
    'SMOKE_TEST': ('DEPLOYMENT_NOTICE', 'DEV_FIX_NOTICE', 'CUSTOMER_ISSUE', 'REQUIREMENT_CHANGE'),
    'REGRESSION_TEST': ('DEPLOYMENT_NOTICE', 'DEV_FIX_NOTICE', 'CUSTOMER_ISSUE', 'REQUIREMENT_CHANGE'),
    'GENERAL_QC_INVESTIGATION': ITEM_TYPES,
}
_privacy = PrivacyValidator()


def _now():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.astimezone(timezone.utc).isoformat()


def _parse(value):
    dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


# ---------------------------------------------------------------- access / sources
def project_spaces(project, access=None, sources_path=SOURCES):
    """(readable, not_readable) spaces mapped to `project`; unmapped or unapproved spaces are never read."""
    access = access or ChatAccess.load()
    projects = parse_simple_yaml(Path(sources_path).read_text(encoding='utf-8'))['projects']
    if project not in projects:
        raise ValueError('unknown project: ' + str(project))
    mapped = projects[project].get('spaces')
    mapped = [s for s in mapped if space_of(s) == s] if isinstance(mapped, list) else []
    return sorted(s for s in mapped if access.can_read(s)), sorted(s for s in mapped if not access.can_read(s))


def jira_prefix(project, sources_path=SOURCES):
    return parse_simple_yaml(Path(sources_path).read_text(encoding='utf-8'))['projects'][project].get('jira_key') or ''


def unmapped_approved_spaces(access=None, sources_path=SOURCES):
    access = access or ChatAccess.load()
    projects = parse_simple_yaml(Path(sources_path).read_text(encoding='utf-8'))['projects']
    mapped = {s for p in projects.values() if isinstance(p.get('spaces'), list) for s in p['spaces']}
    return sorted(access.read_spaces - mapped)


def _readonly(path):
    return sqlite3.connect(f'file:{Path(path)}?mode=ro', uri=True)


def load_messages(chat_db, spaces):
    """Read messages of the given (already authorized) spaces. Deleted messages are skipped."""
    if not spaces:
        return []
    out = []
    with _readonly(chat_db) as db:
        marks = ','.join('?' for _ in spaces)
        for name, space, thread, created, payload, digest in db.execute(
                f'SELECT name, space, thread, created, payload, digest FROM messages WHERE space IN ({marks}) '
                f'ORDER BY created ASC', list(spaces)):
            msg = json.loads(payload)
            if msg.get('deleteTime'):
                continue
            out.append({'name': name, 'space': space, 'thread': thread or name, 'created': created,
                        'updated': msg.get('lastUpdateTime') or created, 'text': msg.get('text') or '',
                        'sender': (msg.get('sender') or {}).get('name', ''), 'digest': digest})
    return out


# ---------------------------------------------------------------- extraction
def classify(text):
    low = ' '.join(text.casefold().split())
    types = [t for t, words in SIGNALS.items() if any(w in low for w in words)]
    if low.rstrip().endswith('?') and not types:
        types.append('OPEN_QUESTION')
    return types


def topic_refs(text, prefix):
    keys = [k for k in extract_jira_keys(text) if not prefix or k.startswith(prefix + '-')]
    reqs = sorted({f'{m.group(1).upper()}-{m.group(2)}' for m in REQ_ID.finditer(text)})
    return keys, reqs


def _excerpt(space, text):
    allowed, clean, _ = _privacy.evaluate_item_privacy(space, text)
    if not allowed:
        return '[withheld: sensitive content]'
    clean = ' '.join(clean.split())
    return clean[:160] + ('…' if len(clean) > 160 else '')


def extract(project, messages, prefix, retrieved_at):
    """Turn messages into typed items with provenance and evidence-based status."""
    by_thread = {}
    for m in messages:
        by_thread.setdefault(m['thread'], []).append(m)
    items = []
    for m in messages:
        replies = [r for r in by_thread[m['thread']] if r['created'] > m['created']]
        is_reply = by_thread[m['thread']][0] is not m
        low = m['text'].casefold()
        verdict_reply = is_reply and any(w in low for w in CONFIRM + DISPUTE)
        for item_type in classify(m['text']):
            if verdict_reply and item_type in DECISION_TYPES:
                continue  # a confirm/dispute reply is evidence about the root decision, not a new decision
            keys, reqs = topic_refs(m['text'], prefix)
            status, evidence, verification = 'REPORTED', [], 'UNVERIFIED'
            if item_type in DECISION_TYPES:
                status = 'PROPOSED'
                for r in replies:  # chronological: the latest explicit signal from another sender wins
                    if r['sender'] == m['sender']:
                        continue
                    low = r['text'].casefold()
                    if any(w in low for w in DISPUTE):
                        status, evidence, verification = 'DISPUTED', [r['name']], 'THREAD_DISPUTED'
                    elif any(w in low for w in CONFIRM):
                        status, evidence, verification = 'CONFIRMED', [r['name']], 'THREAD_CONFIRMED'
            elif item_type == 'OPEN_QUESTION':
                answered = [r['name'] for r in replies if r['sender'] != m['sender']]
                status, evidence = ('ANSWERED', answered[:1]) if answered else ('OPEN', [])
            items.append({
                'item_id': _sha(f"{m['name']}|{item_type}"), 'project_id': project, 'item_type': item_type,
                'status': status, 'space': m['space'], 'message_name': m['name'], 'thread': m['thread'],
                'source_created': m['created'], 'source_updated': m['updated'], 'retrieved_at': retrieved_at,
                'jira_keys': keys, 'topic_refs': reqs, 'excerpt': _excerpt(m['space'], m['text']),
                'message_digest': m['digest'], 'confidence': 'MEDIUM' if keys or reqs else 'LOW',
                'verification': verification, 'superseded_by': None, 'evidence_refs': evidence})
    _supersede(items)
    return items


def _supersede(items):
    """A newer CONFIRMED decision on the same Jira key / requirement ID / thread supersedes older ones."""
    decisions = sorted((i for i in items if i['item_type'] in DECISION_TYPES), key=lambda i: i['source_created'])
    for idx, old in enumerate(decisions):
        if old['status'] == 'DISPUTED':
            continue
        topics = set(old['jira_keys']) | set(old['topic_refs']) | {old['thread']}
        newer = [n for n in decisions[idx + 1:] if n['status'] == 'CONFIRMED' and n['message_name'] != old['message_name']
                 and topics & (set(n['jira_keys']) | set(n['topic_refs']) | {n['thread']})]
        if newer:
            old['status'], old['superseded_by'] = 'SUPERSEDED', newer[-1]['item_id']


def detect_conflicts(project, items, requirements, detected_at):
    """Chat decisions/changes touching a documented requirement → conflict record; never an override."""
    out = []
    for req in requirements:
        ids = {t.upper() for t in req.tags} | set(getattr(req, 'rule_ids', ()))
        for item in items:
            if item['item_type'] not in DECISION_TYPES + ('FEATURE_CLARIFICATION',) or item['status'] == 'SUPERSEDED':
                continue
            shared = ids & (set(item['topic_refs']) | set(item['jira_keys']))
            if shared:
                out.append({'conflict_id': _sha(f"{item['item_id']}|{req.locator}"), 'project_id': project,
                            'topic': ','.join(sorted(shared)), 'chat_item_id': item['item_id'],
                            'chat_ref': item['message_name'], 'chat_status': item['status'],
                            'source_kind': req.source_kind, 'source_locator': req.locator, 'source_label': req.label,
                            'detail': 'Chat discussion touches a documented requirement; documented expected '
                                      'behaviour is kept until PO/Jira confirms a change',
                            'status': 'OPEN', 'detected_at': detected_at})
    return out


# ---------------------------------------------------------------- persisted store
class IntelStore:
    def __init__(self, path=INTEL_DB):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript('''
              CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS items (item_id TEXT PRIMARY KEY, project_id TEXT NOT NULL,
                item_type TEXT NOT NULL, status TEXT NOT NULL, source_created TEXT NOT NULL, body TEXT NOT NULL);
              CREATE INDEX IF NOT EXISTS items_by_project ON items(project_id, item_type, source_created);
              CREATE TABLE IF NOT EXISTS conflicts (conflict_id TEXT PRIMARY KEY, project_id TEXT NOT NULL,
                body TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS snapshots (project_id TEXT NOT NULL, digest TEXT NOT NULL,
                created_at TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY (project_id, digest));
            ''')
            db.execute('INSERT OR IGNORE INTO meta VALUES (?, ?)', ('schema_version', str(SCHEMA_VERSION)))
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    def _db(self):
        return sqlite3.connect(str(self.path))

    def upsert(self, items, conflicts=(), project=None):
        """Idempotent: same message+type is one row; a changed message updates it in place.

        With `project`, rows of that project not produced by this extraction (deleted messages, retired
        rules) are removed, so a snapshot never shows context the source no longer supports.
        """
        stats = {'added': 0, 'updated': 0, 'unchanged': 0, 'removed': 0}
        with self._db() as db:
            if project is not None:
                keep = {i['item_id'] for i in items}
                gone = [r[0] for r in db.execute('SELECT item_id FROM items WHERE project_id=?', (project,)) if r[0] not in keep]
                db.executemany('DELETE FROM items WHERE item_id=?', [(g,) for g in gone])
                keep_c = {c['conflict_id'] for c in conflicts}
                db.executemany('DELETE FROM conflicts WHERE conflict_id=?', [(r[0],) for r in db.execute(
                    'SELECT conflict_id FROM conflicts WHERE project_id=?', (project,)) if r[0] not in keep_c])
                stats['removed'] = len(gone)
            for item in items:
                body = json.dumps(item, sort_keys=True, ensure_ascii=False)
                old = db.execute('SELECT body FROM items WHERE item_id=?', (item['item_id'],)).fetchone()
                if old and json.loads(old[0]) | {'retrieved_at': ''} == item | {'retrieved_at': ''}:
                    stats['unchanged'] += 1
                    continue
                stats['updated' if old else 'added'] += 1
                db.execute('INSERT OR REPLACE INTO items VALUES (?,?,?,?,?,?)', (item['item_id'], item['project_id'],
                           item['item_type'], item['status'], item['source_created'], body))
            for c in conflicts:
                db.execute('INSERT OR REPLACE INTO conflicts VALUES (?,?,?)',
                           (c['conflict_id'], c['project_id'], json.dumps(c, sort_keys=True, ensure_ascii=False)))
        return stats

    def items(self, project, types=None, jira_key=None, since=None, limit=50):
        sql, args = 'SELECT body FROM items WHERE project_id=?', [project]
        if types:
            sql += f" AND item_type IN ({','.join('?' for _ in types)})"
            args += list(types)
        if since:
            sql += ' AND source_created >= ?'
            args.append(since)
        with self._db() as db:
            rows = [json.loads(r[0]) for r in db.execute(sql + ' ORDER BY source_created DESC', args)]
        if jira_key:
            rows = [r for r in rows if jira_key in r['jira_keys']]
        return rows[:limit]

    def conflicts(self, project):
        with self._db() as db:
            return [json.loads(r[0]) for r in db.execute('SELECT body FROM conflicts WHERE project_id=?', (project,))]

    def save_snapshot(self, snapshot):
        body = json.dumps(snapshot, sort_keys=True, ensure_ascii=False)
        digest = _sha(json.dumps({k: v for k, v in snapshot.items() if k != 'generated_at'}, sort_keys=True,
                                 ensure_ascii=False))
        with self._db() as db:
            db.execute('INSERT OR IGNORE INTO snapshots VALUES (?,?,?,?)',
                       (snapshot['project_id'], digest, snapshot['generated_at'], body))
        return digest

    def latest_snapshot(self, project):
        with self._db() as db:
            row = db.execute('SELECT body FROM snapshots WHERE project_id=? ORDER BY created_at DESC LIMIT 1',
                             (project,)).fetchone()
        return json.loads(row[0]) if row else None


# ---------------------------------------------------------------- freshness / snapshot
def freshness(spaces, chat_db=CHAT_DB, now=None, max_age_hours=2):
    """Sync freshness for the project's readable spaces, from checkpoints and the latest sync run."""
    now = now or _now()
    if not spaces:
        return {'status': 'NO_ACCESS', 'reason': 'no approved Chat space mapped to this project'}
    with _readonly(chat_db) as db:
        marks = ','.join('?' for _ in spaces)
        cps = dict(db.execute(f'SELECT space, watermark FROM checkpoints WHERE space IN ({marks})', list(spaces)))
        cov = dict(db.execute(f'SELECT space, scope FROM coverage WHERE space IN ({marks})', list(spaces)))
        last = db.execute('SELECT started_at, status, spaces_succeeded, spaces_failed, error_summary FROM run_history '
                          "WHERE run_type='incremental' ORDER BY id DESC LIMIT 1").fetchone()
        ok = db.execute("SELECT max(started_at) FROM run_history WHERE run_type='incremental' AND spaces_failed=0").fetchone()
    missing = sorted(set(spaces) - set(cps))
    oldest = min(cps.values()) if cps else None
    age = round((now - _parse(oldest)).total_seconds() / 3600, 2) if oldest else None
    out = {'last_sync_attempt': last[0] if last else None, 'last_run_status': last[1] if last else None,
           'last_run_errors': json.loads(last[4]) if last and last[4] else {}, 'last_successful_run': ok[0] if ok else None,
           'oldest_watermark': oldest, 'age_hours': age, 'never_synced_spaces': missing,
           'coverage': {s: cov.get(s, 'WINDOW_OR_UNKNOWN') for s in spaces}}
    if last and last[2] == 0 and last[3] > 0:
        out['status'], out['reason'] = 'FAILED', 'latest sync run failed for every space'
    elif (last and last[3] > 0) or missing:
        out['status'], out['reason'] = 'PARTIAL', 'latest sync run had failures or spaces never synced'
    elif age is None or age > max_age_hours:
        out['status'], out['reason'] = 'STALE', f'oldest checkpoint older than {max_age_hours}h'
    else:
        out['status'], out['reason'] = 'FRESH', 'latest run complete and checkpoints recent'
    return out


def _brief(item):
    return {k: item[k] for k in ('item_type', 'status', 'source_created', 'jira_keys', 'topic_refs', 'excerpt',
                                 'message_name', 'thread')}


def build_snapshot(project, store, fresh, now=None, recent_days=14, per_section=5, refs_only=False):
    """Short per-project context; each entry keeps the message/thread reference for drill-down."""
    now = now or _now()
    since = _iso(now - timedelta(days=recent_days))

    def pick(types, statuses=None):
        rows = store.items(project, types, since=since, limit=200)
        return [i for i in rows if not statuses or i['status'] in statuses][:per_section]

    attention = []
    for i in pick(('DEPLOYMENT_NOTICE', 'DEV_FIX_NOTICE', 'CUSTOMER_ISSUE', 'QC_TEST_REQUEST', 'TEST_RISK',
                   'REQUIREMENT_CHANGE')):
        action = {'DEPLOYMENT_NOTICE': 'smoke/regression on deployed scope', 'DEV_FIX_NOTICE': 'retest linked bug',
                  'CUSTOMER_ISSUE': 'triage customer issue', 'QC_TEST_REQUEST': 'requested QC test',
                  'TEST_RISK': 'cover reported risk', 'REQUIREMENT_CHANGE': 'update test basis after confirmation'}
        attention.append({'action': action[i['item_type']], 'refs': i['jira_keys'] + i['topic_refs'],
                          'source': i['message_name'], 'source_created': i['source_created']})
    snap = {'project_id': project, 'generated_at': _iso(now), 'last_sync': fresh.get('oldest_watermark'),
            'freshness': {k: fresh.get(k) for k in ('status', 'reason', 'last_sync_attempt', 'last_successful_run',
                                                    'last_run_errors', 'age_hours')},
            'confirmed_decisions': [_brief(i) for i in pick(DECISION_TYPES, ('CONFIRMED',))],
            'recent_requirement_changes': [_brief(i) for i in pick(('REQUIREMENT_CHANGE',))],
            'active_issues': [_brief(i) for i in pick(('CUSTOMER_ISSUE',))],
            'recent_fix_and_deploy_notices': [_brief(i) for i in pick(('DEV_FIX_NOTICE', 'DEPLOYMENT_NOTICE'))],
            'qc_attention': attention[:per_section],
            'conflicts': store.conflicts(project)[:per_section],
            'open_questions': [_brief(i) for i in pick(('OPEN_QUESTION',), ('OPEN',))],
            'notice': 'Chat items are reported/proposed context, not approved requirements. '
                      + ('' if fresh.get('status') == 'FRESH' else f"Context freshness is {fresh.get('status')}: "
                         'do not claim the full project situation is known.')}
    if refs_only:
        for section in ('confirmed_decisions', 'recent_requirement_changes', 'active_issues',
                        'recent_fix_and_deploy_notices', 'open_questions'):
            for entry in snap[section]:
                entry.pop('excerpt', None)
    store.save_snapshot(snap)
    return snap


def analyze(project, store, chat_db=CHAT_DB, access=None, sources_path=SOURCES, requirements=(), now=None):
    """Read the project's authorized spaces from the local DB, extract items, persist idempotently."""
    readable, blocked = project_spaces(project, access, sources_path)
    now = now or _now()
    items = extract(project, load_messages(chat_db, readable), jira_prefix(project, sources_path), _iso(now))
    conflicts = detect_conflicts(project, items, requirements, _iso(now))
    stats = store.upsert(items, conflicts, project=project)
    return {'project_id': project, 'spaces_read': readable, 'spaces_not_authorized': blocked,
            'items': len(items), 'conflicts': len(conflicts), **stats, 'gws_called': False}


# ---------------------------------------------------------------- adaptive workflow integration
def task_context(project, task_type, store, fresh, jira_keys=(), skip_reason=''):
    """Chat context for one adaptive task. Optional: skip when irrelevant, inaccessible or already sufficient."""
    from ..qc_team.conclusions import Finding
    if skip_reason:
        return {'status': 'SKIPPED', 'reason': skip_reason, 'findings': [], 'facts': {}, 'questions': []}
    if fresh.get('status') == 'NO_ACCESS':
        return {'status': 'NO_ACCESS', 'reason': fresh['reason'], 'findings': [], 'facts': {'chat_context': 'NO_ACCESS'},
                'questions': []}
    types = RELEVANCE.get(task_type, ITEM_TYPES)
    items = store.items(project, types, limit=200)
    if jira_keys:
        linked = [i for i in items if set(jira_keys) & set(i['jira_keys'])]
        items = linked + [i for i in items if i['item_type'] == 'DEPLOYMENT_NOTICE' and i not in linked][:3]
    findings = [Finding(finding_id='CHAT-' + i['item_id'][:12], statement=f"{i['item_type']} ({i['status']}): {i['excerpt']}",
                        label='SOURCE_INFERENCE' if i['status'] == 'CONFIRMED' else 'HYPOTHESIS', source_kind='CHAT',
                        locator=i['message_name'], observed_at=i['retrieved_at'],
                        sha256=i['message_digest'] if i['status'] == 'CONFIRMED' else '',
                        tags=tuple(i['jira_keys'] + i['topic_refs'] + [i['item_type']]))
                for i in items[:20]]
    facts = {'chat_context': fresh.get('status'),
             'fix_notice_found': any(i['item_type'] == 'DEV_FIX_NOTICE' for i in items),
             'deploy_notice_found': any(i['item_type'] == 'DEPLOYMENT_NOTICE' for i in items)}
    questions = [] if fresh.get('status') == 'FRESH' else [
        f"Q-CHAT-FRESHNESS: Chat context is {fresh.get('status')} ({fresh.get('reason')}); confirm recent changes via Jira/dev."]
    priorities = {}
    if task_type in ('SMOKE_TEST', 'REGRESSION_TEST'):
        for i in items:
            for ref in i['jira_keys'] + i['topic_refs']:
                priorities[ref] = priorities.get(ref, 0) + 1
    return {'status': fresh.get('status'), 'findings': findings, 'facts': facts, 'questions': questions,
            'priorities': sorted(priorities, key=lambda k: -priorities[k])[:10]}


def thread(project, thread_ref, retriever=None, access=None, sources_path=SOURCES):
    """Drill-down to an original thread, only inside this project's authorized spaces."""
    readable, _ = project_spaces(project, access, sources_path)
    if space_of(thread_ref) not in readable:
        raise PermissionError('thread is outside this project or not authorized')
    from .retrieval.thread_retriever import ThreadRetriever
    retriever = retriever or ThreadRetriever(access=access)
    return [{'name': m.get('name'), 'created': m.get('_created'), 'sender': (m.get('sender') or {}).get('name'),
             'text': _excerpt(m.get('_space', ''), m.get('text') or '')} for m in retriever.get_thread_messages(thread_ref)]


def main(argv=None):
    parser = argparse.ArgumentParser(description='Read-only project context from the local Chat DB (never calls gws).')
    sub = parser.add_subparsers(dest='cmd', required=True)
    for name in ('analyze', 'snapshot', 'query', 'freshness', 'thread', 'coverage'):
        p = sub.add_parser(name)
        if name != 'coverage':
            p.add_argument('--project', required=True)
        if name == 'snapshot':
            p.add_argument('--refresh', action='store_true', help='rebuild from local DBs instead of the persisted one')
            p.add_argument('--refs-only', action='store_true', help='omit message excerpts')
        if name == 'query':
            p.add_argument('--type', action='append', choices=ITEM_TYPES)
            p.add_argument('--jira')
            p.add_argument('--task-type', choices=sorted(RELEVANCE))
            p.add_argument('--limit', type=int, default=20)
        if name == 'thread':
            p.add_argument('--ref', required=True)
    args = parser.parse_args(argv)
    try:
        if args.cmd == 'coverage':
            access = ChatAccess.load()
            projects = parse_simple_yaml(SOURCES.read_text(encoding='utf-8'))['projects']
            out = {'approved_spaces': len(access.read_spaces), 'unmapped_approved_spaces': unmapped_approved_spaces(access),
                   'projects': {p: dict(zip(('readable', 'not_authorized'), project_spaces(p, access))) for p in projects}}
        elif args.cmd == 'thread':
            out = thread(args.project, args.ref)
        else:
            store = IntelStore()
            readable, _ = project_spaces(args.project)
            fresh = freshness(readable)
            if args.cmd == 'analyze':
                out = {**analyze(args.project, store), 'freshness': fresh}
            elif args.cmd == 'freshness':
                out = fresh
            elif args.cmd == 'snapshot':
                out = store.latest_snapshot(args.project)
                if args.refresh or out is None:
                    out = build_snapshot(args.project, store, fresh, refs_only=args.refs_only)
                    out['source'] = 'rebuilt from local DB'
                else:
                    out['source'] = 'persisted snapshot'
                    out['current_freshness'] = fresh
            else:
                types = args.type or (RELEVANCE[args.task_type] if args.task_type else None)
                out = {'freshness': fresh['status'], 'items': store.items(args.project, types, args.jira, limit=args.limit)}
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0
    except (ValueError, PermissionError, sqlite3.Error, OSError) as exc:
        print(json.dumps({'status': 'BLOCKED', 'reason': f'{type(exc).__name__}: {exc}'}))
        return 2


if __name__ == '__main__':
    sys.exit(main())
