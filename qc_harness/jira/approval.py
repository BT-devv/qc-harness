"""Persistent candidate-to-Jira approval queue and draft issue proposal engine."""
import json
import re
import sqlite3
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

from .models import JiraIssue
from .mapping import ProjectMapping, get_mapping_by_project_id
from ..context.models import ContextCase
from qc_harness.paths import HOME

ROOT = HOME


@dataclass
class DraftIssueProposal:
    proposal_id: str
    candidate_id: str
    project_key: str
    issue_type: str
    summary: str
    description: str
    components: List[str] = field(default_factory=list)
    labels: List[str] = field(default_factory=list)
    priority: str = "Medium"
    suggested_assignee: Optional[str] = None
    acceptance_criteria: List[str] = field(default_factory=list)
    regression_test_links: List[str] = field(default_factory=list)
    duplicate_warnings: List[Dict[str, Any]] = field(default_factory=list)
    similarity_score: float = 0.0
    status: str = "DRAFT"  # DRAFT, PENDING_REVIEW, APPROVED, REJECTED
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    approved_by: Optional[str] = None
    approved_at: Optional[str] = None
    rejection_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DraftIssueProposal":
        return cls(
            proposal_id=data["proposal_id"],
            candidate_id=data["candidate_id"],
            project_key=data["project_key"],
            issue_type=data.get("issue_type", "Task"),
            summary=data["summary"],
            description=data.get("description", ""),
            components=data.get("components", []),
            labels=data.get("labels", []),
            priority=data.get("priority", "Medium"),
            suggested_assignee=data.get("suggested_assignee"),
            acceptance_criteria=data.get("acceptance_criteria", []),
            regression_test_links=data.get("regression_test_links", []),
            duplicate_warnings=data.get("duplicate_warnings", []),
            similarity_score=float(data.get("similarity_score", 0.0)),
            status=data.get("status", "DRAFT"),
            created_at=data.get("created_at", datetime.now(timezone.utc).isoformat()),
            approved_by=data.get("approved_by"),
            approved_at=data.get("approved_at"),
            rejection_reason=data.get("rejection_reason")
        )


def compute_string_similarity(s1: str, s2: str) -> float:
    """Compute token Jaccard similarity between two strings."""
    tokens1 = set(re.findall(r"\w+", s1.lower()))
    tokens2 = set(re.findall(r"\w+", s2.lower()))
    if not tokens1 or not tokens2:
        return 0.0
    intersection = tokens1.intersection(tokens2)
    union = tokens1.union(tokens2)
    return round(len(intersection) / len(union), 3)


class ApprovalQueue:
    """
    Manages persistent draft Jira proposals in SQLite with human signoff gate.
    Guarantees no automatic ticket creation without human authorization.
    """

    def __init__(self, db_path: Optional[Path] = None, json_export_path: Optional[Path] = None):
        self.db_path = db_path or (ROOT / ".pam" / "chat.sqlite3")
        self.json_export_path = json_export_path or (ROOT / ".pam" / "approval_queue.json")
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        self.db_path.parent.mkdir(mode=0o700, exist_ok=True)
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS jira_proposals (
                    proposal_id TEXT PRIMARY KEY,
                    candidate_id TEXT NOT NULL,
                    project_key TEXT NOT NULL,
                    issue_type TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    description TEXT NOT NULL,
                    components TEXT NOT NULL,
                    labels TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    suggested_assignee TEXT,
                    acceptance_criteria TEXT NOT NULL,
                    regression_test_links TEXT NOT NULL,
                    duplicate_warnings TEXT NOT NULL,
                    similarity_score REAL NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    approved_by TEXT,
                    approved_at TEXT,
                    rejection_reason TEXT
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jira_proposals_status ON jira_proposals(status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jira_proposals_candidate ON jira_proposals(candidate_id)")
            conn.commit()

    def submit_proposal(self, proposal: DraftIssueProposal) -> str:
        """Save a draft proposal to SQLite and sync JSON snapshot."""
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO jira_proposals (
                    proposal_id, candidate_id, project_key, issue_type, summary, description,
                    components, labels, priority, suggested_assignee, acceptance_criteria,
                    regression_test_links, duplicate_warnings, similarity_score, status,
                    created_at, approved_by, approved_at, rejection_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                proposal.proposal_id,
                proposal.candidate_id,
                proposal.project_key,
                proposal.issue_type,
                proposal.summary,
                proposal.description,
                json.dumps(proposal.components, ensure_ascii=False),
                json.dumps(proposal.labels, ensure_ascii=False),
                proposal.priority,
                proposal.suggested_assignee,
                json.dumps(proposal.acceptance_criteria, ensure_ascii=False),
                json.dumps(proposal.regression_test_links, ensure_ascii=False),
                json.dumps(proposal.duplicate_warnings, ensure_ascii=False),
                proposal.similarity_score,
                proposal.status,
                proposal.created_at,
                proposal.approved_by,
                proposal.approved_at,
                proposal.rejection_reason
            ))
            conn.commit()

        self._sync_json_snapshot()
        return proposal.proposal_id

    def get_proposal(self, proposal_id: str) -> Optional[DraftIssueProposal]:
        """Fetch proposal by ID."""
        with sqlite3.connect(str(self.db_path)) as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM jira_proposals WHERE proposal_id = ?", (proposal_id,))
            row = cur.fetchone()
            if not row:
                return None
            return self._row_to_proposal(row)

    def get_proposal_by_candidate(self, candidate_id: str) -> Optional[DraftIssueProposal]:
        """Fetch proposal by candidate ID."""
        with sqlite3.connect(str(self.db_path)) as conn:
            cur = conn.cursor()
            cur.execute("SELECT * FROM jira_proposals WHERE candidate_id = ? ORDER BY created_at DESC LIMIT 1", (candidate_id,))
            row = cur.fetchone()
            if not row:
                return None
            return self._row_to_proposal(row)

    def list_proposals(self, status: Optional[str] = None) -> List[DraftIssueProposal]:
        """List proposals, optionally filtering by status."""
        with sqlite3.connect(str(self.db_path)) as conn:
            cur = conn.cursor()
            if status:
                cur.execute("SELECT * FROM jira_proposals WHERE status = ? ORDER BY created_at DESC", (status,))
            else:
                cur.execute("SELECT * FROM jira_proposals ORDER BY created_at DESC")
            rows = cur.fetchall()
            return [self._row_to_proposal(r) for r in rows]

    def approve_proposal(self, proposal_id: str, reviewer: str) -> DraftIssueProposal:
        """Mark proposal as APPROVED by human reviewer (Strict signoff gate)."""
        prop = self.get_proposal(proposal_id)
        if not prop:
            raise ValueError(f"Proposal {proposal_id} not found.")

        now_str = datetime.now(timezone.utc).isoformat()
        prop.status = "APPROVED"
        prop.approved_by = reviewer
        prop.approved_at = now_str
        self.submit_proposal(prop)
        return prop

    def reject_proposal(self, proposal_id: str, reviewer: str, reason: str) -> DraftIssueProposal:
        """Mark proposal as REJECTED with mandatory rationale."""
        prop = self.get_proposal(proposal_id)
        if not prop:
            raise ValueError(f"Proposal {proposal_id} not found.")

        prop.status = "REJECTED"
        prop.approved_by = reviewer
        prop.rejection_reason = reason
        self.submit_proposal(prop)
        return prop

    def build_proposal_from_case(
        self,
        case: ContextCase,
        suggested_type: str = "Task",
        duplicate_candidates: Optional[List[JiraIssue]] = None
    ) -> DraftIssueProposal:
        """Build structured DraftIssueProposal from ContextCase, verifying mappings and duplicates."""
        mapping = get_mapping_by_project_id(case.project_id)
        project_key = mapping.jira_project_key if mapping else (
            case.project_id.split("-")[0] if "-" in case.project_id else case.project_id
        )

        # 1. Structured Jira Description
        description_lines = [
            "h3. Bối cảnh nghiệp vụ",
            case.business_background or "Chưa có bối cảnh chi tiết.",
            "",
            "h3. Vấn đề cần giải quyết",
            case.problem_statement or case.actual_behavior or "Mô tả trong trao đổi chat.",
            "",
            "h3. Tiêu chí nghiệm thu (Acceptance Criteria)",
        ]
        if case.expected_behavior:
            description_lines.append(f"* {case.expected_behavior}")
        else:
            description_lines.append("* Hoàn thành chức năng đúng theo thỏa thuận và tài liệu BRD.")

        description_lines.extend([
            "",
            "h3. Nguồn tham chiếu & Bằng chứng",
            f"* Case ID: {case.case_id}",
            f"* Hội thoại: {', '.join(case.source_conversations)}",
            f"* Tin nhắn gốc: {', '.join(case.source_messages[:3])}",
        ])

        if case.linked_documents:
            description_lines.append(f"* Tài liệu liên quan: {', '.join(case.linked_documents)}")

        description = "\n".join(description_lines)

        # 2. Check Duplicate Candidates & Similarity Scoring
        duplicate_warnings = []
        max_sim = 0.0
        if duplicate_candidates:
            for cand in duplicate_candidates:
                sim = compute_string_similarity(case.canonical_title, cand.summary)
                if sim > max_sim:
                    max_sim = sim
                if sim >= 0.35:
                    duplicate_warnings.append({
                        "key": cand.key,
                        "summary": cand.summary,
                        "status": cand.status,
                        "assignee": cand.assignee or "Unassigned",
                        "similarity_score": sim
                    })

        components = mapping.default_components if mapping else []
        labels = ["pam-context-intelligence", case.project_id.lower()]

        prop_id = f"prop_{case.case_id}_{uuid.uuid4().hex[:6]}"
        return DraftIssueProposal(
            proposal_id=prop_id,
            candidate_id=case.case_id,
            project_key=project_key,
            issue_type=suggested_type,
            summary=case.canonical_title,
            description=description,
            components=components,
            labels=labels,
            priority="Medium",
            suggested_assignee=case.confirmed_owner or case.suspected_owner,
            acceptance_criteria=[case.expected_behavior] if case.expected_behavior else [],
            regression_test_links=case.linked_documents,
            duplicate_warnings=duplicate_warnings,
            similarity_score=max_sim,
            status="PENDING_REVIEW"
        )

    def _sync_json_snapshot(self) -> None:
        """Export JSON snapshot of active proposals for local auditing."""
        try:
            proposals = self.list_proposals()
            data = [p.to_dict() for p in proposals]
            self.json_export_path.parent.mkdir(mode=0o700, exist_ok=True)
            with self.json_export_path.open("w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _row_to_proposal(self, row: Tuple) -> DraftIssueProposal:
        return DraftIssueProposal(
            proposal_id=row[0],
            candidate_id=row[1],
            project_key=row[2],
            issue_type=row[3],
            summary=row[4],
            description=row[5],
            components=json.loads(row[6]),
            labels=json.loads(row[7]),
            priority=row[8],
            suggested_assignee=row[9],
            acceptance_criteria=json.loads(row[10]),
            regression_test_links=json.loads(row[11]),
            duplicate_warnings=json.loads(row[12]),
            similarity_score=row[13],
            status=row[14],
            created_at=row[15],
            approved_by=row[16],
            approved_at=row[17],
            rejection_reason=row[18]
        )
