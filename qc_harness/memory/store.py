"""Knowledge and experience store: one file per workspace, one review lifecycle for every entry.

Writes go through this class so that lifecycle rules, content guards, project scope and the hash-chained
event log cannot be skipped by callers. The local caller is trusted: this is a guardrail with an audit
trail, not an authentication boundary against someone running as the same OS user.
"""
import hashlib
import json
import os
import sqlite3
import sys
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Protocol, Sequence, Tuple

from qc_harness import paths
from qc_harness.knowledge.index import normalize
from qc_harness.workspace import Workspace, load as load_workspace

from . import guards, schema
from .lifecycle import (ALL_PROJECTS, CONFIDENCE, EPISTEMIC, KINDS, LAYERS, OPEN_FOR_REVIEW, RETIRED, SCOPES,
                        SOURCE_KINDS, SOURCE_ROLES, STATUSES, TRANSITIONS, TRUST, USE_VERDICTS)

_SENSITIVE_PARTS = ('.env', 'credential', 'client_secret', '.git', '.aws', '.ssh')
_TEXT_FIELDS = ('title', 'claim', 'root_cause', 'resolution', 'applies_when', 'avoid_when')
MAX_TEXT = 4000


class MemoryStoreError(RuntimeError):
    """Refused operation. The message names a reason code and never echoes stored or matched content."""


class Approver(Protocol):
    def confirm(self, entry: Dict[str, Any], approver: str) -> str:
        """Return an approval reference, or raise MemoryStoreError."""


class TerminalApprover:
    """Approval typed by a person at a terminal. An agent's non-interactive shell cannot answer it."""

    def confirm(self, entry: Dict[str, Any], approver: str) -> str:
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            raise MemoryStoreError('APPROVAL_REQUIRES_TERMINAL: a person must run this in an interactive terminal')
        code = entry['fingerprint'][:6]
        print(f"[{entry['entry_id']}] {entry['title']}\n{entry['claim']}\nScope: {entry['scope']} / {entry['project']}")
        if input(f'{approver}, type {code} to approve: ').strip() != code:
            raise MemoryStoreError('APPROVAL_NOT_CONFIRMED')
        return 'terminal:' + code


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z')


def _canonical(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(65536), b''):
            digest.update(chunk)
    return digest.hexdigest()


class ExperienceStore:
    def __init__(self, db_path: Optional[Path] = None, workspace: Optional[Workspace] = None):
        self.workspace = workspace or load_workspace()
        self.db_path = Path(db_path) if db_path else paths.state_dir() / 'memory.sqlite3'
        self.backup_dir = self.db_path.parent / 'backups'
        self._open()

    # ---------- connection ----------
    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(str(self.db_path), timeout=10)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        return db

    def _open(self) -> None:
        self.db_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.db_path.is_symlink():
            raise MemoryStoreError('MEMORY_DB_SYMLINK_NOT_ALLOWED')
        fd = os.open(str(self.db_path), os.O_CREAT | os.O_WRONLY, 0o600)
        os.close(fd)
        self.db_path.chmod(0o600)
        db = self._connect()
        try:
            schema.migrate(db, self.backup_dir)
            db.execute('PRAGMA journal_mode=WAL')
            with db:
                db.execute("INSERT OR IGNORE INTO workspace_meta VALUES ('workspace_id', ?)", (self.workspace.workspace_id,))
            stored = db.execute("SELECT value FROM workspace_meta WHERE key='workspace_id'").fetchone()[0]
            if stored != self.workspace.workspace_id:
                raise MemoryStoreError('MEMORY_BELONGS_TO_ANOTHER_WORKSPACE')
        finally:
            db.close()

    @contextmanager
    def _tx(self):
        db = self._connect()
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.execute('COMMIT')
        except BaseException:
            if db.in_transaction:
                db.execute('ROLLBACK')
            raise
        finally:
            db.close()

    @contextmanager
    def _read(self):
        db = self._connect()
        try:
            yield db
        finally:
            db.close()

    # ---------- event log ----------
    @staticmethod
    def _event(db, actor: str, event: str, entry_id: Optional[str] = None, task_id: Optional[str] = None, **detail) -> None:
        row = db.execute('SELECT hash FROM events ORDER BY seq DESC LIMIT 1').fetchone()
        prev = row[0] if row else ''
        at = now()
        body = {'at': at, 'actor': actor, 'kind': event, 'entry_id': entry_id, 'task_id': task_id, 'detail': detail}
        digest = hashlib.sha256((prev + _canonical(body)).encode()).hexdigest()
        db.execute('INSERT INTO events (at,actor,kind,entry_id,task_id,detail,prev_hash,hash) VALUES (?,?,?,?,?,?,?,?)',
                   (at, actor, event, entry_id, task_id, _canonical(detail), prev, digest))

    def verify_chain(self) -> Dict[str, Any]:
        with self._read() as db:
            prev, count = '', 0
            for row in db.execute('SELECT * FROM events ORDER BY seq'):
                body = {'at': row['at'], 'actor': row['actor'], 'kind': row['kind'], 'entry_id': row['entry_id'],
                        'task_id': row['task_id'], 'detail': json.loads(row['detail'])}
                if row['prev_hash'] != prev or row['hash'] != hashlib.sha256((prev + _canonical(body)).encode()).hexdigest():
                    return {'status': 'BROKEN', 'at_seq': row['seq'], 'events': count}
                prev, count = row['hash'], count + 1
            return {'status': 'VALID', 'events': count, 'head': prev}

    # ---------- scope ----------
    def _project(self, project: str) -> str:
        if project == ALL_PROJECTS:
            return project
        resolved = self.workspace.resolve(project)
        if not resolved:
            raise MemoryStoreError(f'UNKNOWN_PROJECT: {project}')
        return resolved

    def visible_clause(self, project: str) -> Tuple[str, Tuple[str, ...]]:
        """The only definition of what a project may see: its own entries and workspace-wide ones."""
        return "(e.project = ? OR e.project = '*')", (self._project(project),)

    def _foreign_roots(self, project: str) -> List[Path]:
        from qc_harness.state.projects import project_roots
        try:
            roots = project_roots()
        except (OSError, KeyError, ValueError):
            return []
        return [root.resolve() for pid, root in roots.items() if pid != project]

    # ---------- sources (pointers, never copies of the content) ----------
    def add_source(self, db, project: str, kind: str, uri: str, trust: str = 'UNKNOWN', sha256: Optional[str] = None,
                   version: str = '', observed_at: Optional[str] = None) -> str:
        if kind not in SOURCE_KINDS or trust not in TRUST:
            raise MemoryStoreError(f'INVALID_SOURCE: {kind}/{trust}')
        source_id = 'S-' + hashlib.sha256(_canonical([project, kind, uri, version, sha256]).encode()).hexdigest()[:16]
        db.execute('INSERT OR IGNORE INTO sources VALUES (?,?,?,?,?,?,?,?)',
                   (source_id, project, kind, uri, version, sha256, trust, observed_at or now()))
        return source_id

    def file_uri(self, path: Path, project: str) -> Tuple[str, str]:
        """(uri, sha256) for a local file. Sensitive paths and other projects' files are refused."""
        target = Path(path).expanduser().resolve()
        if any(marker in part.lower() for part in target.parts for marker in _SENSITIVE_PARTS):
            raise MemoryStoreError('SOURCE_PATH_SENSITIVE')
        if any(root == target or root in target.parents for root in self._foreign_roots(project)):
            raise MemoryStoreError('SOURCE_OUTSIDE_PROJECT')
        if not target.is_file():
            raise MemoryStoreError('SOURCE_MISSING')
        return 'file:' + str(target), sha256_file(target)

    def source_state(self, row) -> str:
        """FRESH, CHANGED, MISSING, or UNVERIFIABLE for sources that live in another system."""
        uri, expected = row['uri'], row['sha256']
        if uri.startswith('file:') and expected:
            target = Path(uri[5:])
            if not target.is_file():
                return 'MISSING'
            return 'FRESH' if sha256_file(target) == expected else 'CHANGED'
        if uri.startswith('run:') and expected:
            run_file = self._run_file(uri)
            if run_file is None or not run_file.is_file():
                return 'MISSING'
            return 'FRESH' if sha256_file(run_file) == expected else 'CHANGED'
        return 'UNVERIFIABLE'

    @staticmethod
    def _run_file(uri: str) -> Optional[Path]:
        from qc_harness.state.projects import runs_store
        try:
            project, run_id = uri[4:].split('/', 1)
            return runs_store(project) / run_id / 'run.json'
        except (ValueError, Exception):
            return None

    def attach_sources(self, db, entry_id: str, project: str, refs: Iterable[Dict[str, Any]]) -> int:
        """refs: {path|uri, kind, trust, role, locator, sha256, version}. Returns how many were attached."""
        count = 0
        for ref in refs:
            role = ref.get('role', 'SOURCE')
            if role not in SOURCE_ROLES:
                raise MemoryStoreError(f'INVALID_SOURCE_ROLE: {role}')
            uri, sha = ref.get('uri'), ref.get('sha256')
            owner = project if project != ALL_PROJECTS else (ref.get('project') or ALL_PROJECTS)
            if ref.get('path'):
                if project == ALL_PROJECTS and not ref.get('project'):
                    raise MemoryStoreError('SHARED_ENTRY_SOURCE_NEEDS_PROJECT')
                uri, sha = self.file_uri(Path(ref['path']), owner)
            if not uri:
                raise MemoryStoreError('SOURCE_URI_REQUIRED')
            source_id = self.add_source(db, owner, ref.get('kind', 'DOCUMENT'), uri, ref.get('trust', 'UNKNOWN'), sha,
                                        ref.get('version', ''), ref.get('observed_at'))
            db.execute('INSERT OR IGNORE INTO entry_sources VALUES (?,?,?,?)',
                       (entry_id, source_id, role, ref.get('locator', '')))
            count += 1
        return count

    # ---------- capture ----------
    @staticmethod
    def _fingerprint(project: str, kind: str, title: str, claim: str) -> str:
        return hashlib.sha256(_canonical([project, kind, normalize(title), normalize(claim)]).encode()).hexdigest()

    def capture(self, *, project: str, layer: str, kind: str, title: str, claim: str, author: str,
                epistemic: str = 'OBSERVATION', scope: str = 'PROJECT', sources: Sequence[Dict[str, Any]] = (),
                task_id: Optional[str] = None, root_cause: str = '', resolution: str = '', applies_when: str = '',
                avoid_when: str = '', task_types: Sequence[str] = (), tags: Sequence[str] = (), confidence: str = 'LOW',
                expires_at: Optional[str] = None, supersedes: Optional[str] = None) -> Dict[str, Any]:
        """Record what was learned. It is never guidance: no source keeps it OBSERVED, a source makes it a CANDIDATE."""
        project = self._project(project)
        if layer not in LAYERS or kind not in KINDS[layer]:
            raise MemoryStoreError(f'INVALID_KIND: {layer}/{kind}')
        if epistemic not in ('OBSERVATION', 'HYPOTHESIS'):
            raise MemoryStoreError('NEW_ENTRY_CANNOT_BE_VERIFIED: use validate and approve')
        if scope not in SCOPES or confidence not in CONFIDENCE:
            raise MemoryStoreError(f'INVALID_SCOPE_OR_CONFIDENCE: {scope}/{confidence}')
        if scope == 'PORTABLE':
            raise MemoryStoreError('PORTABLE_ONLY_BY_GENERALIZE')
        if (scope == 'PROJECT') == (project == ALL_PROJECTS):
            raise MemoryStoreError('SCOPE_PROJECT_MISMATCH: project entries name a project, workspace entries use *')
        if not (title.strip() and claim.strip()) or not author.strip():
            raise MemoryStoreError('TITLE_CLAIM_AUTHOR_REQUIRED')
        texts = dict(title=title, claim=claim, root_cause=root_cause, resolution=resolution,
                     applies_when=applies_when, avoid_when=avoid_when)
        if any(len(value) > MAX_TEXT for value in texts.values()):
            raise MemoryStoreError('TEXT_TOO_LONG')
        blob = '\n'.join(texts.values())
        credentials, personal = guards.findings(blob)
        if credentials:
            raise MemoryStoreError('BLOCKED_CREDENTIAL: ' + ','.join(credentials))
        if personal and scope != 'PROJECT':
            raise MemoryStoreError('BLOCKED_PII_IN_SHARED_SCOPE: ' + ','.join(personal))
        quarantined = guards.injection(blob)
        fingerprint = self._fingerprint(project, kind, title, claim)
        stamp = now()
        with self._tx() as db:
            active = db.execute('SELECT entry_id, status FROM entries WHERE fingerprint=? AND status NOT IN (%s)'
                                % ','.join('?' * len(RETIRED)), (fingerprint, *RETIRED)).fetchone()
            if active:
                attached = self.attach_sources(db, active['entry_id'], project, sources)
                self._event(db, author, 'CORROBORATED', active['entry_id'], task_id, sources_added=attached)
                return {'entry_id': active['entry_id'], 'status': active['status'], 'duplicate': True}
            old = None
            if supersedes:
                old = db.execute('SELECT project, kind FROM entries WHERE entry_id=?', (supersedes,)).fetchone()
                if not old or (old['project'], old['kind']) != (project, kind):
                    raise MemoryStoreError('SUPERSEDES_UNRELATED_ENTRY')
            entry_id = 'K-' + uuid.uuid4().hex[:12]
            db.execute('''INSERT INTO entries (entry_id, project, scope, layer, kind, epistemic, status, title, claim,
                          root_cause, resolution, applies_when, avoid_when, task_types, tags, confidence, has_pii, task_id,
                          author, supersedes, fingerprint, normalized, created_at, updated_at, expires_at)
                          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                       (entry_id, project, scope, layer, kind, epistemic, 'OBSERVED', title, claim, root_cause, resolution,
                        applies_when, avoid_when, json.dumps(sorted(task_types)), json.dumps(sorted(tags), ensure_ascii=False),
                        confidence, int(bool(personal)), task_id, author, supersedes, fingerprint,
                        normalize(' '.join([*texts.values(), *tags])), stamp, stamp, expires_at))
            attached = self.attach_sources(db, entry_id, project, sources)
            self._event(db, author, 'CAPTURED', entry_id, task_id, layer=layer, kind=kind, sources=attached)
            status = 'OBSERVED'
            if quarantined:
                status = self._move(db, entry_id, 'OBSERVED', 'REJECTED', author, 'QUARANTINED_INSTRUCTION_LIKE_CONTENT')
            elif attached:
                status = self._move(db, entry_id, 'OBSERVED', 'CANDIDATE', author, 'has provenance')
            return {'entry_id': entry_id, 'status': status, 'duplicate': False, 'has_pii': bool(personal)}

    # ---------- lifecycle ----------
    def _move(self, db, entry_id: str, current: str, target: str, actor: str, reason: str, **fields) -> str:
        if target not in STATUSES or target not in TRANSITIONS[current]:
            raise MemoryStoreError(f'ILLEGAL_TRANSITION: {current} -> {target}')
        columns = ', '.join(f'{name}=?' for name in fields)
        db.execute(f"UPDATE entries SET status=?, updated_at=?{', ' + columns if columns else ''} WHERE entry_id=?",
                   (target, now(), *fields.values(), entry_id))
        self._event(db, actor, 'TRANSITION', entry_id, **{'from': current, 'to': target, 'reason': reason})
        return target

    def get(self, entry_id: str, project: Optional[str] = None) -> Dict[str, Any]:
        with self._read() as db:
            row = db.execute('SELECT * FROM entries WHERE entry_id=?', (entry_id,)).fetchone()
            if not row or (project and row['project'] not in (self._project(project), ALL_PROJECTS)):
                raise MemoryStoreError('ENTRY_NOT_VISIBLE')
            refs = db.execute('''SELECT s.*, x.role, x.locator FROM entry_sources x JOIN sources s USING(source_id)
                                 WHERE x.entry_id=?''', (entry_id,)).fetchall()
            entry = dict(row)
            entry.pop('normalized')
            entry['task_types'], entry['tags'] = json.loads(entry['task_types']), json.loads(entry['tags'])
            entry['sources'] = [{**dict(r), 'state': self.source_state(r)} for r in refs]
            return entry

    def _blockers(self, entry: Dict[str, Any]) -> List[str]:
        blockers = []
        if not entry['sources']:
            blockers.append('SOURCE_REQUIRED')
        for ref in entry['sources']:
            if ref['role'] != 'COUNTER_EVIDENCE' and ref['state'] in ('CHANGED', 'MISSING'):
                blockers.append(f"PROVENANCE_{ref['state']}")
        if entry['epistemic'] == 'HYPOTHESIS' and not any(
                r['role'] == 'EVIDENCE' and r['trust'] in ('AUTHORITATIVE', 'OBSERVED') for r in entry['sources']):
            blockers.append('HYPOTHESIS_NEEDS_EVIDENCE')
        if entry['expires_at'] and entry['expires_at'] <= now():
            blockers.append('EXPIRED')
        blob = '\n'.join(entry[name] for name in _TEXT_FIELDS)
        if guards.injection(blob):
            blockers.append('INSTRUCTION_LIKE_CONTENT')
        if guards.findings(blob)[0]:
            blockers.append('CREDENTIAL_CONTENT')
        return sorted(set(blockers))

    def validate(self, entry_id: str, reviewer: str, note: str = '') -> Dict[str, Any]:
        """Independent evidence review: a reviewer other than the author, and every provenance check passing."""
        entry = self.get(entry_id)
        if entry['status'] not in ('CANDIDATE', 'VALIDATING'):
            raise MemoryStoreError(f"NOT_A_CANDIDATE: {entry['status']}")
        if not reviewer.strip() or reviewer == entry['author']:
            raise MemoryStoreError('REVIEW_NOT_INDEPENDENT')
        blockers = self._blockers(entry)
        with self._tx() as db:
            self._event(db, reviewer, 'VALIDATION', entry_id, blockers=blockers, note=note)
            status = entry['status']
            if not blockers:
                if status == 'CANDIDATE':
                    status = self._move(db, entry_id, status, 'VALIDATING', reviewer, 'review started')
                status = self._move(db, entry_id, status, 'VERIFIED', reviewer, note or 'evidence reviewed', reviewer=reviewer,
                                    epistemic='VERIFIED', verified_at=now())
        return {'entry_id': entry_id, 'status': status, 'blockers': blockers}

    def approve(self, entry_id: str, approver: str, proof: Optional[Approver] = None) -> Dict[str, Any]:
        """Promote to guidance. Only a named reviewer of this workspace, never the author, and always re-checked."""
        entry = self.get(entry_id)
        if entry['status'] != 'VERIFIED':
            raise MemoryStoreError(f"VERIFIED_REQUIRED: {entry['status']}")
        if approver not in self.workspace.reviewers:
            raise MemoryStoreError('APPROVER_NOT_A_WORKSPACE_REVIEWER')
        if approver == entry['author']:
            raise MemoryStoreError('AUTHOR_CANNOT_APPROVE')
        blockers = self._blockers(entry)
        if blockers:
            raise MemoryStoreError('APPROVAL_BLOCKED: ' + ','.join(blockers))
        reference = (proof or TerminalApprover()).confirm(entry, approver)
        with self._tx() as db:
            status = self._move(db, entry_id, 'VERIFIED', 'PROMOTED', approver, 'approved: ' + reference, approver=approver)
            if entry['supersedes']:
                old = db.execute('SELECT status FROM entries WHERE entry_id=?', (entry['supersedes'],)).fetchone()
                self._move(db, entry['supersedes'], old['status'], 'SUPERSEDED', approver, 'replaced by ' + entry_id)
        return {'entry_id': entry_id, 'status': status, 'approver': approver}

    def _change(self, entry_id: str, target: str, actor: str, reason: str) -> Dict[str, Any]:
        if not reason.strip():
            raise MemoryStoreError('REASON_REQUIRED')
        with self._tx() as db:
            row = db.execute('SELECT status FROM entries WHERE entry_id=?', (entry_id,)).fetchone()
            if not row:
                raise MemoryStoreError('ENTRY_NOT_VISIBLE')
            return {'entry_id': entry_id, 'status': self._move(db, entry_id, row['status'], target, actor, reason)}

    def reject(self, entry_id: str, actor: str, reason: str) -> Dict[str, Any]:
        return self._change(entry_id, 'REJECTED', actor, reason)

    def revoke(self, entry_id: str, actor: str, reason: str) -> Dict[str, Any]:
        return self._change(entry_id, 'REVOKED', actor, reason)

    def reopen(self, entry_id: str, actor: str, reason: str) -> Dict[str, Any]:
        """An OUTDATED entry returns to review. A CONFLICTED one needs a successor, not a status reset."""
        if self.get(entry_id)['status'] != 'OUTDATED':
            raise MemoryStoreError('ONLY_OUTDATED_REOPENS: a conflict is resolved by a superseding entry')
        return self._change(entry_id, 'CANDIDATE', actor, reason)

    def challenge(self, entry_id: str, actor: str, reason: str, counter: Sequence[Dict[str, Any]] = ()) -> Dict[str, Any]:
        """Dispute an entry; it leaves retrieval at once. Counter-evidence is kept next to the original."""
        entry = self.get(entry_id)
        with self._tx() as db:
            refs = [{**ref, 'role': 'COUNTER_EVIDENCE'} for ref in counter]
            self.attach_sources(db, entry_id, entry['project'], refs)
            return {'entry_id': entry_id, 'status': self._move(db, entry_id, entry['status'], 'CONFLICTED', actor, reason)}

    def sweep(self, project: Optional[str] = None, actor: str = 'pam:sweep') -> List[Dict[str, Any]]:
        """Retire guidance whose evidence changed or whose validity ended."""
        changes = []
        with self._read() as db:
            where, args = ('status IN (?, ?)', ('PROMOTED', 'VERIFIED'))
            if project:
                where += ' AND project=?'
                args += (self._project(project),)
            ids = [r[0] for r in db.execute(f'SELECT entry_id FROM entries WHERE {where}', args)]
        for entry_id in ids:
            entry = self.get(entry_id)
            reasons = [b for b in self._blockers(entry) if b.startswith('PROVENANCE') or b == 'EXPIRED']
            if reasons:
                self._change(entry_id, 'OUTDATED', actor, ','.join(reasons))
                changes.append({'entry_id': entry_id, 'reasons': reasons})
        return changes

    # ---------- generalization ----------
    def generalize(self, entry_id: str, *, title: str, claim: str, author: str, scope: str = 'WORKSPACE',
                   applies_when: str = '', avoid_when: str = '') -> Dict[str, Any]:
        """Restate a promoted project lesson so that it can be shared. The original stays private to its project.

        Text is rewritten by the caller, never copied: a shared entry cannot inherit project detail by default.
        It starts as a new candidate and needs its own review and approval.
        """
        origin = self.get(entry_id)
        if origin['status'] != 'PROMOTED' or origin['scope'] != 'PROJECT':
            raise MemoryStoreError('GENERALIZE_NEEDS_PROMOTED_PROJECT_ENTRY')
        if scope not in ('WORKSPACE', 'PORTABLE'):
            raise MemoryStoreError(f'INVALID_SCOPE: {scope}')
        blob = '\n'.join((title, claim, applies_when, avoid_when))
        credentials, personal = guards.findings(blob)
        if credentials or personal:
            raise MemoryStoreError('BLOCKED_SENSITIVE_IN_SHARED_SCOPE')
        if scope == 'PORTABLE':
            blockers = guards.portability_blockers(blob, self.workspace.identifiers())
            if blockers:
                raise MemoryStoreError('NOT_PORTABLE: ' + ','.join(blockers))
        stamp = now()
        new_id = 'K-' + uuid.uuid4().hex[:12]
        with self._tx() as db:
            db.execute('''INSERT INTO entries (entry_id, project, scope, layer, kind, epistemic, status, title, claim,
                          applies_when, avoid_when, task_types, tags, confidence, author, fingerprint, normalized,
                          created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                       (new_id, ALL_PROJECTS, scope, origin['layer'], origin['kind'], 'OBSERVATION', 'OBSERVED', title, claim,
                        applies_when, avoid_when, json.dumps(origin['task_types']), '[]', origin['confidence'], author,
                        self._fingerprint(ALL_PROJECTS, origin['kind'], title, claim),
                        normalize(' '.join((title, claim, applies_when))), stamp, stamp))
            source = self.add_source(db, ALL_PROJECTS, 'TASK', 'entry:' + entry_id, 'OBSERVED', None, '', stamp)
            db.execute('INSERT INTO entry_sources VALUES (?,?,?,?)', (new_id, source, 'SOURCE', ''))
            self._event(db, author, 'GENERALIZED', new_id, origin_scope=origin['scope'], origin=entry_id, scope=scope)
            status = self._move(db, new_id, 'OBSERVED', 'CANDIDATE', author, 'generalized from a promoted lesson')
        return {'entry_id': new_id, 'status': status, 'scope': scope}

    def install_pack_entry(self, row: Dict[str, Any]) -> int:
        """Organisation-free methodology reviewed by the pack's publisher. Returns 1 when newly installed."""
        text = '\n'.join((row['title'], row['claim']))
        if guards.portability_blockers(text, self.workspace.identifiers()) or any(guards.findings(text)):
            raise MemoryStoreError('PACK_ENTRY_NOT_PORTABLE')
        publisher = f"pack:{row['pack']}@{row['pack_version']}"
        fingerprint = self._fingerprint(ALL_PROJECTS, row['kind'], row['title'], row['claim'])
        stamp = now()
        with self._tx() as db:
            if db.execute('SELECT 1 FROM entries WHERE fingerprint=?', (fingerprint,)).fetchone():
                return 0
            entry_id = 'K-' + fingerprint[:12]
            db.execute('''INSERT INTO entries (entry_id, project, scope, layer, kind, epistemic, status, title, claim, tags,
                          confidence, author, reviewer, approver, fingerprint, normalized, created_at, updated_at, verified_at)
                          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                       (entry_id, ALL_PROJECTS, 'PORTABLE', row.get('layer', 'KNOWLEDGE'), row['kind'], 'VERIFIED', 'PROMOTED',
                        row['title'], row['claim'], json.dumps(row.get('tags', ())), row.get('confidence', 'MEDIUM'), publisher,
                        publisher, publisher, fingerprint, normalize(text + ' ' + ' '.join(row.get('tags', ()))), stamp, stamp, stamp))
            source = self.add_source(db, ALL_PROJECTS, 'PACK', publisher, 'AUTHORITATIVE', None, row['pack_version'], stamp)
            db.execute('INSERT INTO entry_sources VALUES (?,?,?,?)', (entry_id, source, 'SOURCE', ''))
            self._event(db, publisher, 'PACK_INSTALLED', entry_id)
        return 1

    # ---------- task ledger ----------
    def open_task(self, task_id: str, project: str, task_type: str, goal: str, host: str, actor: str,
                  routing: Dict[str, Any]) -> None:
        with self._tx() as db:
            if db.execute('SELECT 1 FROM tasks WHERE task_id=?', (task_id,)).fetchone():
                raise MemoryStoreError('TASK_EXISTS')
            db.execute('''INSERT INTO tasks (task_id, project, task_type, goal, status, host, actor, opened_at, routing)
                          VALUES (?,?,?,?,'OPEN',?,?,?,?)''',
                       (task_id, project, task_type, goal, host, actor, now(), _canonical(routing)))
            self._event(db, actor or 'unknown', 'TASK_OPENED', task_id=task_id, task_type=task_type, host=host)

    def task(self, task_id: str) -> Dict[str, Any]:
        with self._read() as db:
            row = db.execute('SELECT * FROM tasks WHERE task_id=?', (task_id,)).fetchone()
            if not row:
                raise MemoryStoreError('UNKNOWN_TASK')
            task = dict(row)
            task['routing'], task['verification'] = json.loads(task['routing']), json.loads(task['verification'])
            task['entries'] = [dict(r) for r in db.execute(
                'SELECT entry_id, status, kind, title FROM entries WHERE task_id=?', (task_id,))]
            return task

    def has_task(self, task_id: str) -> bool:
        with self._read() as db:
            return db.execute('SELECT 1 FROM tasks WHERE task_id=?', (task_id,)).fetchone() is not None

    def tasks(self, project: Optional[str] = None) -> List[Dict[str, Any]]:
        where, args = ('WHERE project=?', (project,)) if project else ('', ())
        with self._read() as db:
            rows = [dict(r) for r in db.execute(f'SELECT task_id, project, status, outcome, routing FROM tasks {where}', args)]
        for row in rows:
            row['routing'] = json.loads(row['routing'])
        return rows

    def retype_task(self, task_id: str, task_type: str, actor: str, routing: Dict[str, Any]) -> bool:
        """Correct the task type of an OPEN task. Returns whether anything changed.

        A task routed to the wrong playbook could not be corrected: re-running `open` with the same goal
        resumes the task and used to drop `--type` in silence, and the mandatory-phase gate reads the type
        from here - so the wrong type meant the gate asked for nothing. The old value is not erased: the
        event log keeps it, so the correction is auditable.
        """
        with self._tx() as db:
            row = db.execute('SELECT status, task_type FROM tasks WHERE task_id=?', (task_id,)).fetchone()
            if not row:
                raise MemoryStoreError('UNKNOWN_TASK')
            if row['status'] != 'OPEN':
                raise MemoryStoreError(f"TASK_ALREADY_CLOSED: {row['status']}")
            if row['task_type'] == task_type:
                return False
            db.execute('UPDATE tasks SET task_type=?, routing=? WHERE task_id=?',
                       (task_type, _canonical(routing), task_id))
            self._event(db, actor or 'unknown', 'TASK_RETYPED', task_id=task_id,
                        task_type=task_type, previous=row['task_type'])
            return True

    def close_task(self, task_id: str, status: str, outcome: str, summary: str, actor: str,
                   verification: Dict[str, Any]) -> None:
        with self._tx() as db:
            row = db.execute('SELECT status FROM tasks WHERE task_id=?', (task_id,)).fetchone()
            if not row:
                raise MemoryStoreError('UNKNOWN_TASK')
            if row['status'] != 'OPEN':
                raise MemoryStoreError(f"TASK_ALREADY_CLOSED: {row['status']}")
            db.execute('UPDATE tasks SET status=?, outcome=?, summary=?, closed_at=?, verification=? WHERE task_id=?',
                       (status, outcome, summary, now(), _canonical(verification), task_id))
            self._event(db, actor, 'TASK_CLOSED', task_id=task_id, status=status, outcome=outcome)

    # ---------- use and review ----------
    def record_use(self, entry_id: str, verdict: str, task_id: Optional[str] = None, note: str = '') -> None:
        if verdict not in USE_VERDICTS:
            raise MemoryStoreError(f'INVALID_VERDICT: {verdict}')
        with self._tx() as db:
            db.execute('INSERT INTO uses (entry_id, task_id, verdict, note, at) VALUES (?,?,?,?,?)',
                       (entry_id, task_id, verdict, note, now()))

    def review_queue(self, project: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        states = ','.join('?' * len(OPEN_FOR_REVIEW))
        sql = f'''SELECT e.entry_id, e.project, e.scope, e.layer, e.kind, e.epistemic, e.status, e.title, e.author,
                  e.confidence, e.created_at,
                  (SELECT COUNT(*) FROM uses u WHERE u.entry_id=e.entry_id AND u.verdict='MISLEADING') AS misleading
                  FROM entries e WHERE (e.status IN ({states}) OR (e.status='PROMOTED' AND EXISTS (
                    SELECT 1 FROM uses u WHERE u.entry_id=e.entry_id AND u.verdict='MISLEADING')))'''
        args: Tuple = OPEN_FOR_REVIEW
        if project:
            clause, extra = self.visible_clause(project)
            sql, args = sql + ' AND ' + clause, args + extra
        with self._read() as db:
            rows = db.execute(sql + ' ORDER BY e.status DESC, e.created_at LIMIT ?', (*args, limit)).fetchall()
        return [dict(r) for r in rows]

    def stats(self) -> Dict[str, Any]:
        with self._read() as db:
            by_status = dict(db.execute('SELECT status, COUNT(*) FROM entries GROUP BY status').fetchall())
            return {'workspace_id': self.workspace.workspace_id, 'schema_version': schema.version(db),
                    'entries': by_status, 'sources': db.execute('SELECT COUNT(*) FROM sources').fetchone()[0],
                    'tasks': db.execute('SELECT COUNT(*) FROM tasks').fetchone()[0],
                    'uses': db.execute('SELECT COUNT(*) FROM uses').fetchone()[0]}
