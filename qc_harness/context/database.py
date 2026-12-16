"""Database migrations and persistence repository for ContextCase and UserFeedback."""
import json
import sqlite3
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
from .models import ContextCase, TruthCategory, SignalType, ReconciliationStatus
from ..chat_access import ChatAccess
from qc_harness.paths import HOME

ROOT = HOME


def get_db_path(custom_path: Optional[Path] = None) -> Path:
    return custom_path or (ROOT / ".pam" / "chat.sqlite3")


def ensure_context_schema(db_path: Optional[Path] = None) -> None:
    """Migrate database schema safely to support ContextCase and user feedback."""
    path = get_db_path(db_path)
    path.parent.mkdir(mode=0o700, exist_ok=True)

    with sqlite3.connect(str(path)) as conn:
        cur = conn.cursor()

        # 1. context_cases table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS context_cases (
                case_id TEXT PRIMARY KEY,
                canonical_title TEXT NOT NULL,
                project_id TEXT NOT NULL,
                source_conversations TEXT NOT NULL,
                source_messages TEXT NOT NULL,
                linked_jira_issues TEXT NOT NULL,
                linked_documents TEXT NOT NULL,
                entities_and_participants TEXT NOT NULL,
                business_background TEXT,
                problem_statement TEXT,
                actual_behavior TEXT,
                expected_behavior TEXT,
                conversation_timeline TEXT NOT NULL,
                proposals TEXT,
                confirmed_decisions TEXT,
                unresolved_questions TEXT,
                affected_modules TEXT,
                impact_analysis TEXT,
                confirmed_owner TEXT,
                suspected_owner TEXT,
                signal_type TEXT NOT NULL,
                reconciliation_status TEXT NOT NULL,
                current_status TEXT NOT NULL,
                next_action TEXT,
                action_for_user TEXT,
                is_user_action_required INTEGER NOT NULL DEFAULT 0,
                evidence_list TEXT,
                confidence REAL NOT NULL DEFAULT 0.8,
                last_verified_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                audit_history TEXT
            )
        """)

        # 2. Indexes for context_cases
        cur.execute("CREATE INDEX IF NOT EXISTS idx_cases_project ON context_cases(project_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_cases_signal ON context_cases(signal_type)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_cases_user_action ON context_cases(is_user_action_required)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_cases_updated ON context_cases(updated_at)")

        # 3. user_feedback table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                case_id TEXT NOT NULL,
                correction_type TEXT NOT NULL,
                previous_value TEXT,
                corrected_value TEXT,
                reviewer_id TEXT NOT NULL,
                reason TEXT,
                created_at TEXT NOT NULL,
                applied INTEGER NOT NULL DEFAULT 1
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_feedback_case ON user_feedback(case_id)")

        # 4. FTS5 table for cases
        try:
            cur.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS cases_fts USING fts5(
                    case_id UNINDEXED,
                    canonical_title,
                    problem_statement,
                    business_background,
                    confirmed_decisions,
                    affected_modules
                )
            """)
        except sqlite3.OperationalError:
            # FTS5 might already exist or not supported
            pass

        conn.commit()


class CaseRepository:
    """Repository for persisting, retrieving, and querying ContextCases."""

    def __init__(self, db_path: Optional[Path] = None, access: Optional[ChatAccess] = None):
        self.db_path = get_db_path(db_path)
        self.access = access or ChatAccess.load()
        ensure_context_schema(self.db_path)

    def save_case(self, case: ContextCase) -> None:
        """Upsert a ContextCase into SQLite and update FTS."""
        data = case.to_dict()
        now_str = datetime.now(timezone.utc).isoformat()
        data["updated_at"] = now_str

        with sqlite3.connect(str(self.db_path)) as conn:
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO context_cases (
                    case_id, canonical_title, project_id, source_conversations, source_messages,
                    linked_jira_issues, linked_documents, entities_and_participants,
                    business_background, problem_statement, actual_behavior, expected_behavior,
                    conversation_timeline, proposals, confirmed_decisions, unresolved_questions,
                    affected_modules, impact_analysis, confirmed_owner, suspected_owner,
                    signal_type, reconciliation_status, current_status, next_action,
                    action_for_user, is_user_action_required, evidence_list, confidence,
                    last_verified_at, created_at, updated_at, audit_history
                ) VALUES (
                    :case_id, :canonical_title, :project_id, :source_conversations, :source_messages,
                    :linked_jira_issues, :linked_documents, :entities_and_participants,
                    :business_background, :problem_statement, :actual_behavior, :expected_behavior,
                    :conversation_timeline, :proposals, :confirmed_decisions, :unresolved_questions,
                    :affected_modules, :impact_analysis, :confirmed_owner, :suspected_owner,
                    :signal_type, :reconciliation_status, :current_status, :next_action,
                    :action_for_user, :is_user_action_required, :evidence_list, :confidence,
                    :last_verified_at, :created_at, :updated_at, :audit_history
                )
                ON CONFLICT(case_id) DO UPDATE SET
                    canonical_title = excluded.canonical_title,
                    project_id = excluded.project_id,
                    source_conversations = excluded.source_conversations,
                    source_messages = excluded.source_messages,
                    linked_jira_issues = excluded.linked_jira_issues,
                    linked_documents = excluded.linked_documents,
                    entities_and_participants = excluded.entities_and_participants,
                    business_background = excluded.business_background,
                    problem_statement = excluded.problem_statement,
                    actual_behavior = excluded.actual_behavior,
                    expected_behavior = excluded.expected_behavior,
                    conversation_timeline = excluded.conversation_timeline,
                    proposals = excluded.proposals,
                    confirmed_decisions = excluded.confirmed_decisions,
                    unresolved_questions = excluded.unresolved_questions,
                    affected_modules = excluded.affected_modules,
                    impact_analysis = excluded.impact_analysis,
                    confirmed_owner = excluded.confirmed_owner,
                    suspected_owner = excluded.suspected_owner,
                    signal_type = excluded.signal_type,
                    reconciliation_status = excluded.reconciliation_status,
                    current_status = excluded.current_status,
                    next_action = excluded.next_action,
                    action_for_user = excluded.action_for_user,
                    is_user_action_required = excluded.is_user_action_required,
                    evidence_list = excluded.evidence_list,
                    confidence = excluded.confidence,
                    last_verified_at = excluded.last_verified_at,
                    updated_at = excluded.updated_at,
                    audit_history = excluded.audit_history
            """, {
                "case_id": case.case_id,
                "canonical_title": case.canonical_title,
                "project_id": case.project_id,
                "source_conversations": json.dumps(case.source_conversations),
                "source_messages": json.dumps(case.source_messages),
                "linked_jira_issues": json.dumps(case.linked_jira_issues),
                "linked_documents": json.dumps(case.linked_documents),
                "entities_and_participants": json.dumps(case.entities_and_participants),
                "business_background": case.business_background,
                "problem_statement": case.problem_statement,
                "actual_behavior": case.actual_behavior,
                "expected_behavior": case.expected_behavior,
                "conversation_timeline": json.dumps([e.to_dict() for e in case.conversation_timeline]),
                "proposals": json.dumps(case.proposals),
                "confirmed_decisions": json.dumps(case.confirmed_decisions),
                "unresolved_questions": json.dumps(case.unresolved_questions),
                "affected_modules": json.dumps(case.affected_modules),
                "impact_analysis": json.dumps(case.impact_analysis),
                "confirmed_owner": case.confirmed_owner,
                "suspected_owner": case.suspected_owner,
                "signal_type": case.signal_type.value,
                "reconciliation_status": case.reconciliation_status.value,
                "current_status": case.current_status,
                "next_action": case.next_action,
                "action_for_user": case.action_for_user,
                "is_user_action_required": 1 if case.is_user_action_required else 0,
                "evidence_list": json.dumps([ev.to_dict() for ev in case.evidence_list]),
                "confidence": case.confidence,
                "last_verified_at": case.last_verified_at,
                "created_at": case.created_at,
                "updated_at": now_str,
                "audit_history": json.dumps(case.audit_history)
            })

            # Update FTS
            try:
                cur.execute("DELETE FROM cases_fts WHERE case_id = ?", (case.case_id,))
                cur.execute("""
                    INSERT INTO cases_fts (
                        case_id, canonical_title, problem_statement,
                        business_background, confirmed_decisions, affected_modules
                    ) VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    case.case_id,
                    case.canonical_title,
                    case.problem_statement,
                    case.business_background,
                    " ".join(case.confirmed_decisions),
                    " ".join(case.affected_modules)
                ))
            except sqlite3.OperationalError:
                pass

            conn.commit()

    def get_case(self, case_id: str) -> Optional[ContextCase]:
        """Retrieve a ContextCase by ID."""
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM context_cases WHERE case_id = ?", (case_id,)).fetchone()
            if not row:
                return None
            case = self._row_to_case(row)
            return case if self.access.can_read_case(case) else None

    def list_cases(
        self,
        project_id: Optional[str] = None,
        only_user_action: bool = False,
        limit: int = 50
    ) -> List[ContextCase]:
        """List cases with optional filters."""
        query = "SELECT * FROM context_cases WHERE 1=1"
        params: List[Any] = []

        if project_id:
            query += " AND project_id = ?"
            params.append(project_id)
        if only_user_action:
            query += " AND is_user_action_required = 1"

        query += " ORDER BY updated_at DESC LIMIT ?"
        params.append(limit)

        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(query, params).fetchall()
            return self._readable([self._row_to_case(r) for r in rows])

    def _readable(self, cases: List[ContextCase]) -> List[ContextCase]:
        return [c for c in cases if self.access.can_read_case(c)]

    def search_cases(self, keyword: str, limit: int = 10) -> List[ContextCase]:
        """Search cases by keyword using FTS5 with LIKE fallback."""
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            try:
                # Try FTS5
                case_ids = [
                    r["case_id"] for r in conn.execute(
                        "SELECT case_id FROM cases_fts WHERE cases_fts MATCH ? LIMIT ?",
                        (keyword, limit)
                    ).fetchall()
                ]
                if case_ids:
                    placeholders = ",".join("?" for _ in case_ids)
                    rows = conn.execute(
                        f"SELECT * FROM context_cases WHERE case_id IN ({placeholders})",
                        case_ids
                    ).fetchall()
                    return self._readable([self._row_to_case(r) for r in rows])
            except Exception:
                pass

            # Fallback to LIKE
            like_pat = f"%{keyword}%"
            rows = conn.execute(
                "SELECT * FROM context_cases WHERE canonical_title LIKE ? OR problem_statement LIKE ? LIMIT ?",
                (like_pat, like_pat, limit)
            ).fetchall()
            return self._readable([self._row_to_case(r) for r in rows])

    def _row_to_case(self, row: sqlite3.Row) -> ContextCase:
        d = dict(row)
        d["source_conversations"] = json.loads(d["source_conversations"])
        d["source_messages"] = json.loads(d["source_messages"])
        d["linked_jira_issues"] = json.loads(d.get("linked_jira_issues") or "[]")
        d["linked_documents"] = json.loads(d.get("linked_documents") or "[]")
        d["entities_and_participants"] = json.loads(d.get("entities_and_participants") or "{}")
        d["conversation_timeline"] = json.loads(d.get("conversation_timeline") or "[]")
        d["proposals"] = json.loads(d.get("proposals") or "[]")
        d["confirmed_decisions"] = json.loads(d.get("confirmed_decisions") or "[]")
        d["unresolved_questions"] = json.loads(d.get("unresolved_questions") or "[]")
        d["affected_modules"] = json.loads(d.get("affected_modules") or "[]")
        d["impact_analysis"] = json.loads(d.get("impact_analysis") or "{}")
        d["evidence_list"] = json.loads(d.get("evidence_list") or "[]")
        d["audit_history"] = json.loads(d.get("audit_history") or "[]")
        d["is_user_action_required"] = bool(d.get("is_user_action_required", 0))
        return ContextCase.from_dict(d)
