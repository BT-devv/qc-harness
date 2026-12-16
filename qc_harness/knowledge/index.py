"""Bounded, read-only source adapter and local documentation index (stdlib only)."""
import hashlib
import json
import os
import re
import sqlite3
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from qc_harness.security import SecurityGate
from qc_harness.workspace import load as load_workspace
from qc_harness.paths import HOME

ROOT = HOME
CONFIG = ROOT / 'config/context.json'
DENIED = {'node_modules', 'automation', 'mobile', 'codebase', 'scripts', 'evidence',
          'logs', 'report', 'reports', 'test-results', 'playwright-report', '__pycache__'}
IDS = re.compile(r'\b(?:BR|AC|TC|UC|US|CR|AE)[-_][A-Za-z0-9][A-Za-z0-9_.-]*')


def normalize(text):
    text = unicodedata.normalize('NFD', text.casefold().replace('đ', 'd'))
    return ''.join(c for c in text if unicodedata.category(c) != 'Mn')


def allowed_name(path):
    return not any(part.startswith('.') or part.lower() in DENIED
                   or any(x in part.lower() for x in ('credential', 'client_secret', '.env'))
                   for part in path.parts)


def safe_path(root, relative):
    rel = Path(relative)
    if rel.is_absolute() or '..' in rel.parts or not rel.parts or not allowed_name(rel):
        raise PermissionError('UNAPPROVED_PATH')
    cursor = root
    for part in rel.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise PermissionError('SYMLINK_NOT_ALLOWED')
    result = cursor.resolve()
    if root not in result.parents:
        raise PermissionError('PATH_ESCAPE')
    return result


def category(path):
    name = path.name.lower()
    parts = {p.lower() for p in path.parts}
    if 'spec_conflict' in name or 'source_register' in name:
        return 'GOVERNANCE'
    if 'test_data' in name:
        return 'TEST_DATA'
    if parts & {'test', 'testcase'} or 'test_case' in name:
        return 'TEST_CASE'
    if parts & {'requirement', 'document'} or name.startswith(('prd','frs','spec_','br_','cr_')):
        return 'REQUIREMENT'
    return 'REFERENCE'


def source_labels(path, content):
    """Hints for review, never assertions of approval or supersession."""
    labels = []
    lower = path.lower()
    for tokens, label in [(['draft','rfc'], 'DRAFT_OR_RFC'),
                          (['archive','history','first document'], 'HISTORICAL_PATH'),
                          (list(load_workspace().derived_spec_paths), 'DERIVED_SPEC')]:
        if any(t in lower for t in tokens):
            labels.append(label)
    versions = sorted(set(re.findall(r'\bv\d+(?:[._]\d+)*', path+' '+content[:1000], re.I)))
    return labels, versions


def chunks(text):
    """Keep exact line references; bounded excerpts, preserving section headings."""
    lines = text.splitlines()
    heading = ''
    start = 0
    for i, line in enumerate(lines):
        if (line.startswith('#') or i - start >= 60) and i > start:
            yield start + 1, i, heading, '\n'.join(lines[start:i])
            start = i
        if line.startswith('#'):
            heading = line.lstrip('#').strip()
    if start < len(lines):
        yield start + 1, len(lines), heading, '\n'.join(lines[start:])


class KnowledgeIndex:
    def __init__(self, config_path=CONFIG, db_path=None, gate=None):
        self.config_path = Path(config_path)
        self.config = json.loads(self.config_path.read_text())
        self.workspace = Path(self.config['workspace']).resolve()
        self.gate = gate or SecurityGate()
        self.db_path = Path(db_path) if db_path else ROOT / self.config.get('knowledge_db', '.pam/knowledge.sqlite3')

    def project(self, project_id):
        # Reload permissions on every operation, including long-lived callers.
        self.config = json.loads(self.config_path.read_text())
        if not self.config.get('enabled', False):
            raise PermissionError('PROJECT_CONTEXT_DISABLED')
        p = self.config.get('projects', {}).get(project_id)
        if not p or p['root'] not in self.config.get('approved_roots', []):
            raise PermissionError('PROJECT_NOT_APPROVED')
        if Path(self.config['workspace']).resolve() != self.workspace:
            raise PermissionError('WORKSPACE_CHANGED_REOPEN_INDEX')
        root = safe_path(self.workspace, p['root'])
        if not root.is_dir():
            raise FileNotFoundError('PROJECT_ROOT_UNAVAILABLE')
        return p, root

    def connect(self):
        self.db_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Only our private output directory is changed, never source roots.
        self.db_path.parent.chmod(0o700)
        if self.db_path.is_symlink():
            raise PermissionError('INDEX_SYMLINK_NOT_ALLOWED')
        fd = os.open(str(self.db_path), os.O_CREAT | os.O_WRONLY, 0o600)
        os.close(fd)
        self.db_path.chmod(0o600)
        db = sqlite3.connect(str(self.db_path))
        db.row_factory = sqlite3.Row
        db.executescript('''
            PRAGMA foreign_keys=ON;
            CREATE TABLE IF NOT EXISTS documents (
              project TEXT, path TEXT, category TEXT, sha256 TEXT, mtime_ns INTEGER,
              indexed_at TEXT, PRIMARY KEY(project,path));
            CREATE TABLE IF NOT EXISTS chunks (
              project TEXT, path TEXT, start_line INTEGER, end_line INTEGER,
              heading TEXT, content TEXT, normalized TEXT, identifiers TEXT,
              FOREIGN KEY(project,path) REFERENCES documents(project,path) ON DELETE CASCADE);
            CREATE INDEX IF NOT EXISTS chunk_project ON chunks(project);
            CREATE TABLE IF NOT EXISTS inventories (
              project TEXT PRIMARY KEY, indexed_at TEXT, report TEXT);
        ''')
        return db

    def inventory(self, project_id):
        spec, root = self.project(project_id)
        paths, gaps = set(), []
        for subtree in spec.get('subtrees', []):
            base = safe_path(root, subtree)
            if not base.is_dir():
                gaps.append({'path': subtree, 'reason': 'MISSING_SUBTREE'})
                continue
            def onerror(exc):
                raise OSError('INVENTORY_FAILED') from None
            for current, dirs, files in os.walk(base, followlinks=False, onerror=onerror):
                dirs[:] = sorted(d for d in dirs if allowed_name(Path(d)) and not (Path(current)/d).is_symlink())
                for name in sorted(files):
                    rel = (Path(current)/name).relative_to(root)
                    if allowed_name(rel):
                        paths.add(str(rel))
        paths.update(spec.get('files', []))
        docs = []
        for rel in sorted(paths):
            try:
                path = safe_path(root, rel)
                if path.suffix.lower() not in {'.md', '.txt'}:
                    if path.suffix.lower() in {'.pdf', '.doc', '.docx', '.xls', '.xlsx', '.csv'}:
                        gaps.append({'path': rel, 'reason': 'UNSUPPORTED_FORMAT'})
                    continue
                if path.stat().st_size > self.config.get('max_file_bytes', 2000000):
                    gaps.append({'path': rel, 'reason': 'FILE_TOO_LARGE'})
                    continue
                # Bounded read and recheck to avoid accidental traversal after inventory.
                with path.open('rb') as stream:
                    raw = stream.read(self.config.get('max_file_bytes', 2000000) + 1)
                if len(raw) > self.config.get('max_file_bytes', 2000000):
                    gaps.append({'path': rel, 'reason': 'FILE_TOO_LARGE'})
                    continue
                text = raw.decode('utf-8-sig')
                if '\x00' in text:
                    raise UnicodeError()
                # Never ingest credentials. A blocked document is dropped, so a refresh also removes
                # previously indexed copies. PII stays within this configured project root.
                decision = self.gate.evaluate(path, 'knowledge', project_root=root, data=raw,
                                              display_path=f'{project_id}/{rel}', trusted_scope=True)
                if not decision.allowed:
                    gaps.append({'path': rel, 'reason': decision.status,
                                 'kinds': sorted({f['kind'] for f in decision.findings})})
                    continue
                docs.append((rel, category(Path(rel)), hashlib.sha256(raw).hexdigest(),
                             path.stat().st_mtime_ns, text))
            except (OSError, UnicodeError) as exc:
                gaps.append({'path': rel, 'reason': type(exc).__name__})
        return docs, gaps

    def refresh(self, project_id):
        docs, gaps = self.inventory(project_id)
        now = datetime.now(timezone.utc).isoformat()
        db = self.connect()
        try:
            with db:
                old = {r['path']: r['sha256'] for r in db.execute('SELECT path,sha256 FROM documents WHERE project=?', (project_id,))}
                current = {d[0] for d in docs}
                removed = set(old) - current
                for path in removed:
                    db.execute('DELETE FROM documents WHERE project=? AND path=?', (project_id, path))
                changed = 0
                for path, kind, sha, mtime, body in docs:
                    if old.get(path) == sha:
                        db.execute('UPDATE documents SET category=?,mtime_ns=?,indexed_at=? WHERE project=? AND path=?',
                                   (kind,mtime,now,project_id,path))
                        continue
                    changed += 1
                    db.execute('DELETE FROM documents WHERE project=? AND path=?', (project_id, path))
                    db.execute('INSERT INTO documents VALUES (?,?,?,?,?,?)', (project_id,path,kind,sha,mtime,now))
                    db.executemany('INSERT INTO chunks VALUES (?,?,?,?,?,?,?,?)',
                        [(project_id,path,a,b,h,t,normalize(h+' '+t),json.dumps(sorted(set(IDS.findall(t)))))
                         for a,b,h,t in chunks(body)])
                report = {'project_id':project_id, 'indexed_documents':len(docs), 'changed':changed,
                          'removed':len(removed), 'categories':dict(Counter(d[1] for d in docs)),
                          'gaps':gaps, 'indexed_at':now}
                db.execute('INSERT OR REPLACE INTO inventories VALUES (?,?,?)', (project_id,now,json.dumps(report)))
            return report
        finally:
            db.close()

    def dossier(self, project_id, topic, document_category=None, limit=8, partial=False):
        """partial=True ranks chunks matching at least half the terms: a task goal is a sentence, not a keyword."""
        spec, root = self.project(project_id)
        if not topic.strip() or not 1 <= limit <= 30:
            raise ValueError('TOPIC_AND_LIMIT_REQUIRED')
        terms = re.findall(r'[\w-]+', normalize(topic))[:20]
        if not terms:
            raise ValueError('TOPIC_WORDS_REQUIRED')
        report = self.refresh(project_id)
        db = self.connect()
        try:
            rows = db.execute('''SELECT c.*,d.category,d.sha256,d.mtime_ns,d.indexed_at
                FROM chunks c JOIN documents d USING(project,path) WHERE c.project=?''', (project_id,)).fetchall()
            ranked = []
            phrase = normalize(topic)
            for row in rows:
                if document_category and row['category'] != document_category:
                    continue
                haystack = normalize(row['path'])+' '+row['normalized']
                matched = sum(term in haystack for term in terms)
                if matched < (max(1, (len(terms) + 1) // 2) if partial else len(terms)):
                    continue
                score = (20 if phrase in haystack else 0) + sum(min(haystack.count(t),10) for t in terms)
                if row['path'] in spec.get('baseline_files',[]):
                    score += 30
                labels, _ = source_labels(row['path'],row['content'])
                if labels:
                    score -= 10
                ranked.append((score, row))
            ranked.sort(key=lambda item: (-item[0], item[1]['path'], item[1]['start_line']))
            matches = []
            per_file = Counter()
            for score,row in ranked:
                if len(matches) >= limit:
                    break
                if per_file[row['path']] >= 2:
                    continue
                per_file[row['path']] += 1
                r = dict(row)
                r.pop('normalized')
                r['identifiers'] = json.loads(r['identifiers'])
                r['source_path'] = str(safe_path(root,r['path']))
                r['source_uri'] = f"{r['source_path']}:{r['start_line']}"
                r['approval_status'] = 'NOT_INFERRED'
                r['review_labels'], r['version_mentions'] = source_labels(r['path'],r['content'])
                r['authority'] = ('BASELINE_REFERENCE' if r['path'] in spec.get('baseline_files',[]) else
                                  'GOVERNANCE' if r['category']=='GOVERNANCE' else 'REQUIRES_SOURCE_REVIEW')
                # Keep line range honest: return the entire bounded chunk, not a synthetic summary.
                r['score'] = score
                matches.append(r)
            references = []
            for rel in spec.get('baseline_files',[])+spec.get('governance_files',[]):
                row = db.execute('SELECT sha256 FROM documents WHERE project=? AND path=?',(project_id,rel)).fetchone()
                references.append({'path':str(safe_path(root,rel)), 'status':'INDEXED' if row else 'UNAVAILABLE',
                                   'sha256':row['sha256'] if row else None})
            return {'project_id':project_id,'topic':topic,'status':'MATCHES_FOUND' if matches else 'NO_MATCH_IN_INDEX',
                    'matched_documents':matches,'baseline_and_governance':references,
                    'documentation_gaps':report['gaps'], 'indexed_documents':report['indexed_documents'],
                    'test_coverage_status':'NOT_EVALUATED', 'external_ai_used':False,
                    'notice':'Trích nguồn chưa chứng minh phê duyệt, coverage hay PASS. Đọc baseline, CR và sổ xung đột trước khi kết luận.'}
        finally:
            db.close()

    def status(self):
        reports = []
        for project_id in self.config.get('projects',{}):
            try:
                self.project(project_id)
            except (OSError, ValueError):
                continue
            if not self.db_path.exists():
                reports.append({'project_id':project_id,'status':'NOT_INDEXED'})
                continue
            db = self.connect()
            try:
                row = db.execute('SELECT report FROM inventories WHERE project=?',(project_id,)).fetchone()
                reports.append(json.loads(row[0]) if row else {'project_id':project_id,'status':'NOT_INDEXED'})
            finally:
                db.close()
        return reports
