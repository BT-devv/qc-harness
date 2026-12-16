"""Schema of .pam/memory.sqlite3 and its forward migrations.

Holds the Structured Knowledge and Experience layers plus pointers to Source Data; source content itself
stays where it lives. A database with data is snapshotted before any migration runs, so rolling back is
restoring that snapshot. `events` is append-only, enforced by triggers.
"""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List

CURRENT = 1

V1 = """
CREATE TABLE workspace_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE sources (
  source_id    TEXT PRIMARY KEY,
  project      TEXT NOT NULL,
  kind         TEXT NOT NULL,
  uri          TEXT NOT NULL,
  version      TEXT NOT NULL DEFAULT '',
  sha256       TEXT,
  trust        TEXT NOT NULL,
  observed_at  TEXT NOT NULL
);
CREATE INDEX sources_project ON sources(project, kind);

CREATE TABLE tasks (
  task_id      TEXT PRIMARY KEY,
  project      TEXT NOT NULL,
  task_type    TEXT NOT NULL,
  goal         TEXT NOT NULL,
  status       TEXT NOT NULL CHECK (status IN ('OPEN', 'COMPLETED', 'BLOCKED', 'CANCELLED')),
  outcome      TEXT,
  summary      TEXT,
  host         TEXT NOT NULL DEFAULT '',
  actor        TEXT NOT NULL DEFAULT '',
  opened_at    TEXT NOT NULL,
  closed_at    TEXT,
  routing      TEXT NOT NULL DEFAULT '{}',
  verification TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX tasks_project ON tasks(project, status);

CREATE TABLE entries (
  entry_id     TEXT PRIMARY KEY,
  project      TEXT NOT NULL,
  scope        TEXT NOT NULL CHECK (scope IN ('PROJECT', 'WORKSPACE', 'PORTABLE')),
  layer        TEXT NOT NULL CHECK (layer IN ('KNOWLEDGE', 'EXPERIENCE')),
  kind         TEXT NOT NULL,
  epistemic    TEXT NOT NULL CHECK (epistemic IN ('OBSERVATION', 'HYPOTHESIS', 'VERIFIED')),
  status       TEXT NOT NULL,
  title        TEXT NOT NULL,
  claim        TEXT NOT NULL,
  root_cause   TEXT NOT NULL DEFAULT '',
  resolution   TEXT NOT NULL DEFAULT '',
  applies_when TEXT NOT NULL DEFAULT '',
  avoid_when   TEXT NOT NULL DEFAULT '',
  task_types   TEXT NOT NULL DEFAULT '[]',
  tags         TEXT NOT NULL DEFAULT '[]',
  confidence   TEXT NOT NULL DEFAULT 'LOW',
  has_pii      INTEGER NOT NULL DEFAULT 0,
  task_id      TEXT REFERENCES tasks(task_id),
  author       TEXT NOT NULL,
  reviewer     TEXT NOT NULL DEFAULT '',
  approver     TEXT NOT NULL DEFAULT '',
  supersedes   TEXT REFERENCES entries(entry_id),
  fingerprint  TEXT NOT NULL,
  normalized   TEXT NOT NULL,
  created_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL,
  verified_at  TEXT,
  expires_at   TEXT,
  CHECK (scope = 'PROJECT' OR project = '*'),
  CHECK (scope <> 'PROJECT' OR project <> '*')
);
CREATE INDEX entries_lookup ON entries(status, project);
CREATE INDEX entries_fingerprint ON entries(fingerprint);

CREATE TABLE entry_sources (
  entry_id  TEXT NOT NULL REFERENCES entries(entry_id),
  source_id TEXT NOT NULL REFERENCES sources(source_id),
  role      TEXT NOT NULL CHECK (role IN ('SOURCE', 'EVIDENCE', 'COUNTER_EVIDENCE')),
  locator   TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (entry_id, source_id, role)
);

CREATE TABLE uses (
  use_id   INTEGER PRIMARY KEY AUTOINCREMENT,
  entry_id TEXT NOT NULL REFERENCES entries(entry_id),
  task_id  TEXT REFERENCES tasks(task_id),
  verdict  TEXT NOT NULL CHECK (verdict IN ('RETRIEVED', 'APPLIED', 'HELPED', 'NOT_APPLICABLE', 'MISLEADING')),
  note     TEXT NOT NULL DEFAULT '',
  at       TEXT NOT NULL
);
CREATE INDEX uses_entry ON uses(entry_id, verdict);

CREATE TABLE events (
  seq       INTEGER PRIMARY KEY AUTOINCREMENT,
  at        TEXT NOT NULL,
  actor     TEXT NOT NULL,
  kind      TEXT NOT NULL,
  entry_id  TEXT,
  task_id   TEXT,
  detail    TEXT NOT NULL,
  prev_hash TEXT NOT NULL,
  hash      TEXT NOT NULL
);
CREATE TRIGGER events_no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT, 'EVENTS_APPEND_ONLY'); END;
CREATE TRIGGER events_no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT, 'EVENTS_APPEND_ONLY'); END;
"""

MIGRATIONS: Dict[int, str] = {1: V1}


class MigrationError(RuntimeError):
    pass


def version(db: sqlite3.Connection) -> int:
    return db.execute('PRAGMA user_version').fetchone()[0]


def snapshot(db: sqlite3.Connection, directory: Path, label: str) -> Path:
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    target = directory / f'memory-{label}-{stamp}.sqlite3'
    copy = sqlite3.connect(str(target))
    try:
        db.backup(copy)
    finally:
        copy.close()
    target.chmod(0o600)
    return target


def migrate(db: sqlite3.Connection, backup_dir: Path, migrations: Dict[int, str] = None,
            target: int = CURRENT, on_snapshot: Callable[[Path], None] = None) -> List[int]:
    """Apply pending migrations in order, each in one transaction. A newer database is refused, not touched."""
    migrations = migrations if migrations is not None else MIGRATIONS
    current = version(db)
    if current > target:
        raise MigrationError(f'MEMORY_SCHEMA_NEWER_THAN_PAM: database v{current}, this Pam supports v{target}; upgrade Pam')
    pending = [v for v in range(current + 1, target + 1)]
    if pending and current > 0:
        path = snapshot(db, backup_dir, f'before-v{pending[0]}')
        if on_snapshot:
            on_snapshot(path)
    for step in pending:
        if step not in migrations:
            raise MigrationError(f'MEMORY_MIGRATION_MISSING: v{step}')
        script = f'BEGIN;\n{migrations[step]}\nPRAGMA user_version = {step};\nCOMMIT;'
        try:
            db.executescript(script)
        except sqlite3.Error as exc:
            db.rollback()
            raise MigrationError(f'MEMORY_MIGRATION_FAILED: v{step}: {exc}') from None
    return pending
