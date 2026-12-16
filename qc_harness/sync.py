"""Local-only Google Chat sync worker.

Guarantees:
- Never prints or exposes message bodies in logs, consoles, or exception traces.
- Strictly read-only; never sends messages, replies, or reactions.
- Idempotent database transactions with per-conversation checkpoints.
- Hourly incremental sync decoupled from deep historical backfill.
- Comprehensive execution history persisted in SQLite `run_history`.
"""
import fcntl
import hashlib
import json
import os
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple
from .google_chat import GoogleChat, Policy, ChatError
from qc_harness.paths import HOME

ROOT = HOME


def stamp(value: datetime) -> str:
    """Format UTC datetime to ISO-8601 string."""
    return value.astimezone(timezone.utc).isoformat()


def parse_stamp(value: str) -> datetime:
    """Parse ISO-8601 string to timezone-aware UTC datetime."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def connect(path: Path) -> sqlite3.Connection:
    """Open or initialize the local SQLite store with strict PRAGMAs and schema."""
    db = sqlite3.connect(str(path))
    db.executescript('''
      PRAGMA secure_delete=ON;
      PRAGMA journal_mode=WAL;
      PRAGMA synchronous=NORMAL;

      CREATE TABLE IF NOT EXISTS messages (
        name TEXT PRIMARY KEY,
        space TEXT NOT NULL,
        thread TEXT,
        created TEXT NOT NULL,
        payload TEXT NOT NULL,
        digest TEXT NOT NULL
      );
      CREATE INDEX IF NOT EXISTS by_thread ON messages(space, thread);
      CREATE INDEX IF NOT EXISTS by_created ON messages(created);

      CREATE TABLE IF NOT EXISTS checkpoints (
        space TEXT PRIMARY KEY,
        watermark TEXT NOT NULL,
        reconciled TEXT NOT NULL
      );

      CREATE TABLE IF NOT EXISTS coverage (
        space TEXT PRIMARY KEY,
        scope TEXT NOT NULL
      );

      CREATE TABLE IF NOT EXISTS run_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_type TEXT NOT NULL,
        started_at TEXT NOT NULL,
        finished_at TEXT NOT NULL,
        duration_seconds REAL NOT NULL,
        status TEXT NOT NULL,
        spaces_discovered INTEGER NOT NULL,
        spaces_succeeded INTEGER NOT NULL,
        spaces_failed INTEGER NOT NULL,
        messages_added INTEGER NOT NULL,
        messages_changed INTEGER NOT NULL,
        messages_observed INTEGER NOT NULL,
        error_summary TEXT
      );
      CREATE INDEX IF NOT EXISTS by_run_started ON run_history(started_at);
    ''')
    return db


def save_space(db: sqlite3.Connection, space: str, messages: List[Dict[str, Any]],
               watermark: str, reconciled: str, coverage: Optional[str] = None) -> Tuple[int, int]:
    """Atomically persist messages and advance conversation checkpoint in one transaction.

    If an error occurs or the sync fails midway, the transaction rolls back,
    preventing checkpoint advancement for incomplete data.
    """
    added = changed = 0
    with db:
        for msg in messages:
            name = msg.get('name', '')
            if not name.startswith(space + '/messages/') or not msg.get('createTime'):
                raise ChatError('INVALID_MESSAGE')
            payload = json.dumps(msg, sort_keys=True, ensure_ascii=False)
            digest = hashlib.sha256(payload.encode('utf-8')).hexdigest()
            old = db.execute('SELECT digest FROM messages WHERE name=?', (name,)).fetchone()
            if old is None:
                added += 1
            elif old[0] != digest:
                changed += 1
            db.execute(
                'INSERT OR REPLACE INTO messages VALUES (?,?,?,?,?,?)',
                (name, space, msg.get('thread', {}).get('name'), msg['createTime'], payload, digest)
            )
        db.execute('INSERT OR REPLACE INTO checkpoints VALUES (?,?,?)', (space, watermark, reconciled))
        if coverage:
            db.execute('INSERT OR REPLACE INTO coverage VALUES (?,?)', (space, coverage))
    return added, changed


def save_backfill_batch(db: sqlite3.Connection, space: str, messages: List[Dict[str, Any]],
                        coverage: Optional[str] = None) -> Tuple[int, int]:
    """Atomically persist backfilled messages without altering the forward watermark checkpoint."""
    added = changed = 0
    with db:
        for msg in messages:
            name = msg.get('name', '')
            if not name.startswith(space + '/messages/') or not msg.get('createTime'):
                raise ChatError('INVALID_MESSAGE')
            payload = json.dumps(msg, sort_keys=True, ensure_ascii=False)
            digest = hashlib.sha256(payload.encode('utf-8')).hexdigest()
            old = db.execute('SELECT digest FROM messages WHERE name=?', (name,)).fetchone()
            if old is None:
                added += 1
            elif old[0] != digest:
                changed += 1
            db.execute(
                'INSERT OR REPLACE INTO messages VALUES (?,?,?,?,?,?)',
                (name, space, msg.get('thread', {}).get('name'), msg['createTime'], payload, digest)
            )
        if coverage:
            db.execute('INSERT OR REPLACE INTO coverage VALUES (?,?)', (space, coverage))
    return added, changed


def run_status(report: Dict[str, Any]) -> str:
    """COMPLETE (no failure), PARTIAL (some spaces failed) or FAILED (no space succeeded)."""
    if not report.get('failed'):
        return 'COMPLETE'
    return 'FAILED' if not report.get('succeeded') else 'PARTIAL'


def fetch_space(chat: GoogleChat, space: str, lower: Optional[str], upper: Optional[str]) -> Tuple[List[Dict[str, Any]], int]:
    """Fetch all pages for a conversation within the [lower, upper] timestamp interval."""
    messages = []
    pages = 0
    for page in chat.message_pages(space, after=lower, before=upper):
        pages += 1
        messages.extend(page.items)
    return messages, pages


def record_run_history(db: sqlite3.Connection, report: Dict[str, Any], run_type: str = 'incremental') -> None:
    """Record execution metrics into the persistent run_history table."""
    try:
        err_summary = json.dumps(report.get('errors', {})) if report.get('errors') else None
        duration = report.get('duration_seconds', 0.0)
        with db:
            db.execute('''
              INSERT INTO run_history (
                run_type, started_at, finished_at, duration_seconds, status,
                spaces_discovered, spaces_succeeded, spaces_failed,
                messages_added, messages_changed, messages_observed, error_summary
              ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                run_type,
                report.get('started_at', stamp(datetime.now(timezone.utc))),
                report.get('finished_at', stamp(datetime.now(timezone.utc))),
                duration,
                report.get('status', 'UNKNOWN'),
                report.get('spaces', 0),
                report.get('succeeded', 0),
                report.get('failed', 0),
                report.get('added', 0),
                report.get('changed', 0),
                report.get('messages_observed', 0),
                err_summary
            ))
    except Exception:
        # Monitoring table recording failure should never crash the collector
        pass


def run(db: sqlite3.Connection, chat: GoogleChat, options: Dict[str, Any], now: Optional[datetime] = None) -> Dict[str, Any]:
    """Execute standard incremental synchronization across authorized conversations.

    - Computes per-conversation synchronization windows using persisted checkpoints.
    - Uses configurable overlap window to capture any updates or edits.
    - Decouples incremental hourly sync from deep backfill to ensure rapid, deterministic completion.
    """
    now = now or datetime.now(timezone.utc)
    start_time = datetime.now(timezone.utc)
    upper = stamp(now)
    history_days = options.get('history_days')
    overlap_minutes = options.get('overlap_minutes', 60)
    reconcile_hours = options.get('reconcile_hours', 24)
    reconcile_window_hours = options.get('reconcile_window_hours', 24)
    workers = options.get('workers', 4)

    if chat.policy.allow_all_spaces:
        spaces = {item['name'] for p in chat.space_pages() for item in p.items}
    else:
        # Whitelist mode: sync only approved spaces; never list or touch others.
        spaces = set(chat.policy.approved_spaces)
    report = dict(
        spaces=len(spaces), succeeded=0, failed=0, added=0, changed=0,
        messages_observed=0, pages=0, multipage_spaces=0, errors={},
        history_days=history_days, thread_test='NOT_OBSERVED',
        started_at=stamp(start_time)
    )

    plans: Dict[str, Tuple[Optional[str], str]] = {}
    for space in sorted(spaces):
        cp = db.execute('SELECT watermark, reconciled FROM checkpoints WHERE space=?', (space,)).fetchone()
        cov = db.execute('SELECT scope FROM coverage WHERE space=?', (space,)).fetchone()

        if cp is None:
            # New conversation never synced before
            if history_days is not None:
                lower = now - timedelta(days=history_days)
            else:
                lower = now - timedelta(days=30)  # Initial 30-day bounded window
            reconciled_stamp = upper
        else:
            last_reconciled = parse_stamp(cp[1])
            is_reconcile_due = (now - last_reconciled) >= timedelta(hours=reconcile_hours)
            # Standard incremental sync with overlap window
            watermark_lower = parse_stamp(cp[0]) - timedelta(minutes=overlap_minutes)

            if is_reconcile_due:
                # Periodic bounded reconcile to catch recent edits/deletes outside the hourly window;
                # never start after the watermark, or messages from an outage are skipped for good
                lower = min(now - timedelta(hours=reconcile_window_hours), watermark_lower)
                reconciled_stamp = upper
            else:
                lower = watermark_lower
                reconciled_stamp = cp[1]

            if history_days is not None:
                floor = now - timedelta(days=history_days)
                if lower is not None:
                    lower = max(floor, lower)

        plans[space] = (stamp(lower) if lower else None, reconciled_stamp)

    thread_candidate = None
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(fetch_space, chat, s, lo, upper): s for s, (lo, _) in plans.items()}
        for future in as_completed(futures):
            space = futures[future]
            try:
                messages, pages = future.result()
                # Maintain existing coverage status if already ALL
                cov_row = db.execute('SELECT scope FROM coverage WHERE space=?', (space,)).fetchone()
                cov_val = cov_row[0] if cov_row else ('WINDOW' if history_days is not None else None)

                added, changed = save_space(db, space, messages, upper, plans[space][1], cov_val)
                report['succeeded'] += 1
                report['added'] += added
                report['changed'] += changed
                report['messages_observed'] += len(messages)
                report['pages'] += pages
                report['multipage_spaces'] += (pages > 1)
                if thread_candidate is None:
                    thread_candidate = next(((space, m['thread']['name']) for m in messages if m.get('thread', {}).get('name')), None)
            except ChatError as exc:
                report['failed'] += 1
                code = str(exc)
                report['errors'][code] = report['errors'].get(code, 0) + 1
            except Exception:
                report['failed'] += 1
                code = 'LOCAL_SYNC_ERROR'
                report['errors'][code] = report['errors'].get(code, 0) + 1

    # Thread relationship sanity check on real observed sample
    if thread_candidate:
        space, thread = thread_candidate
        try:
            sample_floor = now - timedelta(days=history_days) if history_days else None
            pages = list(chat.message_pages(space, thread, after=stamp(sample_floor) if sample_floor else None, before=upper))
            report['thread_test'] = 'PASS' if all(m.get('thread', {}).get('name') == thread for p in pages for m in p.items) and any(p.items for p in pages) else 'FAIL'
            report['thread_messages'] = sum(len(p.items) for p in pages)
        except ChatError as exc:
            report['thread_test'] = str(exc)
        except Exception:
            report['thread_test'] = 'THREAD_CHECK_ERROR'

    # Rolling retention cleanup if history_days is configured
    if history_days is not None:
        floor = now - timedelta(days=history_days)
        with db:
            db.execute('DELETE FROM messages WHERE julianday(created) < julianday(?)', (stamp(floor),))

    end_time = datetime.now(timezone.utc)
    report['stored_messages'] = db.execute('SELECT COUNT(*) FROM messages').fetchone()[0]
    report['stored_threads'] = db.execute('SELECT COUNT(DISTINCT thread) FROM messages WHERE thread IS NOT NULL').fetchone()[0]
    report['checkpoint_count'] = db.execute('SELECT COUNT(*) FROM checkpoints').fetchone()[0]
    report['finished_at'] = stamp(end_time)
    report['duration_seconds'] = round((end_time - start_time).total_seconds(), 2)
    report['status'] = run_status(report)

    record_run_history(db, report, run_type='incremental')
    return report


def run_backfill(db: sqlite3.Connection, chat: GoogleChat, options: Dict[str, Any],
                 target_space: Optional[str] = None, max_batches: int = 20) -> Dict[str, Any]:
    """Execute batched backward historical backfill for conversations not yet marked ALL.

    - Resumes from the earliest message stored locally (`SELECT min(created)`).
    - Queries backwards (`before=oldest_created`).
    - Atomically saves progress per batch so API quota limits or page limits never discard fetched history.
    - Marks `coverage = 'ALL'` when the API returns no older messages.
    """
    start_time = datetime.now(timezone.utc)
    if target_space:
        candidates = [target_space]
    else:
        # Find all spaces not marked 'ALL' in coverage
        rows = db.execute('SELECT space FROM checkpoints WHERE space NOT IN (SELECT space FROM coverage WHERE scope="ALL")').fetchall()
        candidates = [r[0] for r in rows]
    if not chat.policy.allow_all_spaces:
        candidates = [s for s in candidates if s in chat.policy.approved_spaces]

    report = dict(
        spaces=len(candidates), succeeded=0, failed=0, added=0, changed=0,
        messages_observed=0, pages=0, completed_spaces=[], errors={},
        started_at=stamp(start_time)
    )

    for space in candidates:
        space_done = False
        batches_run = 0
        try:
            while not space_done and batches_run < max_batches:
                batches_run += 1
                row = db.execute('SELECT min(created) FROM messages WHERE space=?', (space,)).fetchone()
                oldest_stamp = row[0] if (row and row[0]) else None

                if not oldest_stamp:
                    # No messages locally yet, cannot backfill backwards without initial sync
                    break

                # Fetch a batch of older messages before oldest_stamp
                batch_msgs = []
                batch_pages = 0
                incomplete = False
                try:
                    for page in chat.message_pages(space, before=oldest_stamp):
                        batch_pages += 1
                        batch_msgs.extend(page.items)
                        if batch_pages >= 50:  # Bound each batch to 50 pages (up to 5,000 messages)
                            incomplete = True
                            break
                except ChatError as exc:
                    if str(exc) == 'PAGE_LIMIT_INCOMPLETE':
                        incomplete = True
                    else:
                        raise

                report['pages'] += batch_pages
                report['messages_observed'] += len(batch_msgs)

                if not batch_msgs:
                    # No more older messages returned by API -> space is fully backfilled!
                    save_backfill_batch(db, space, [], coverage='ALL')
                    space_done = True
                    report['completed_spaces'].append(space)
                    break

                # Save the batch of older messages immediately
                cov_mark = 'ALL' if (not incomplete and len(batch_msgs) < 100) else None
                added, changed = save_backfill_batch(db, space, batch_msgs, coverage=cov_mark)
                report['added'] += added
                report['changed'] += changed

                if cov_mark == 'ALL':
                    space_done = True
                    report['completed_spaces'].append(space)

            report['succeeded'] += 1
        except ChatError as exc:
            report['failed'] += 1
            code = str(exc)
            report['errors'][code] = report['errors'].get(code, 0) + 1
        except Exception:
            report['failed'] += 1
            code = 'LOCAL_BACKFILL_ERROR'
            report['errors'][code] = report['errors'].get(code, 0) + 1

    end_time = datetime.now(timezone.utc)
    report['finished_at'] = stamp(end_time)
    report['duration_seconds'] = round((end_time - start_time).total_seconds(), 2)
    report['status'] = run_status(report)
    record_run_history(db, report, run_type='backfill')
    return report


def main() -> int:
    """CLI entrypoint for Pam sync worker."""
    os.umask(0o077)
    state = ROOT / '.pam'
    state.mkdir(mode=0o700, exist_ok=True)
    state.chmod(0o700)

    # Acquire non-blocking exclusive file lock to prevent duplicate runs
    with (state / 'sync.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(json.dumps({'status': 'ALREADY_RUNNING', 'message': 'Another sync worker is currently active.'}))
            return 0

        try:
            policy_data = json.loads((ROOT / 'config/chat.json').read_text())
            policy = Policy.from_config(policy_data)
            options = json.loads((ROOT / 'config/sync.json').read_text())
            db_path = state / 'chat.sqlite3'

            args = sys.argv[1:]
            is_backfill = '--backfill' in args

            with connect(db_path) as db:
                if is_backfill:
                    report = run_backfill(db, GoogleChat(policy), options)
                else:
                    report = run(db, GoogleChat(policy), options)

            # Atomically update last-run.json
            tmp = state / 'last-run.tmp'
            tmp.write_text(json.dumps(report, indent=2))
            tmp.replace(state / 'last-run.json')

            print(json.dumps(report), flush=True)
            return 0 if report['status'] == 'COMPLETE' else 1
        except ChatError as exc:
            print(json.dumps({'status': 'FAILED', 'error': str(exc)}))
            return 1
        except Exception as exc:
            # Never leak stack trace with sensitive payloads
            print(json.dumps({'status': 'FAILED', 'error': 'LOCAL_SYNC_ERROR', 'type': type(exc).__name__}))
            return 1


if __name__ == '__main__':
    raise SystemExit(main())
