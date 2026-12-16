"""Data models and truth categorizations for Pam Context Intelligence."""
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone


class TruthCategory(str, Enum):
    VERIFIED_FACT = "VERIFIED_FACT"
    REPORTED_FACT = "REPORTED_FACT"
    INFERENCE = "INFERENCE"
    HYPOTHESIS = "HYPOTHESIS"
    UNKNOWN = "UNKNOWN"
    CONFLICT = "CONFLICT"
    OUTDATED = "OUTDATED"


class SignalType(str, Enum):
    NEW_TASK = "NEW_TASK"
    BUG = "BUG"
    REQUIREMENT = "REQUIREMENT"
    REQUIREMENT_CHANGE = "REQUIREMENT_CHANGE"
    INVESTIGATION = "INVESTIGATION"
    REVIEW_TEST = "REVIEW_TEST"
    FOLLOW_UP = "FOLLOW_UP"
    BLOCKER = "BLOCKER"
    DECISION = "DECISION"
    INFORMATION_ONLY = "INFORMATION_ONLY"
    COMPLETED_WORK = "COMPLETED_WORK"
    UNCLEAR_CANDIDATE = "UNCLEAR_CANDIDATE"


class ReconciliationStatus(str, Enum):
    NEW_TASK = "NEW_TASK"
    EXISTING_ISSUE = "EXISTING_ISSUE"
    UPDATE_REQUIRED = "UPDATE_REQUIRED"
    FOLLOW_UP = "FOLLOW_UP"
    CLARIFICATION_REQUIRED = "CLARIFICATION_REQUIRED"
    INFORMATION_ONLY = "INFORMATION_ONLY"
    COMPLETED = "COMPLETED"
    NOT_RELEVANT = "NOT_RELEVANT"
    JIRA_NOT_VERIFIED = "JIRA_NOT_VERIFIED"


class ReviewVerdict(str, Enum):
    PASS = "PASS"
    NEEDS_REVISION = "NEEDS_REVISION"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class ResponseDepth(str, Enum):
    QUICK = "QUICK"
    STANDARD = "STANDARD"
    DEEP = "DEEP"


@dataclass
class TimelineEvent:
    timestamp: str
    speaker_id: str
    speaker_name: str
    summary: str
    truth_category: TruthCategory
    source_message_id: str
    is_milestone: bool = True
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["truth_category"] = self.truth_category.value
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TimelineEvent":
        tc = data.get("truth_category", TruthCategory.REPORTED_FACT.value)
        if isinstance(tc, str):
            tc = TruthCategory(tc)
        return cls(
            timestamp=data["timestamp"],
            speaker_id=data.get("speaker_id", "Unknown"),
            speaker_name=data.get("speaker_name", "Unknown"),
            summary=data["summary"],
            truth_category=tc,
            source_message_id=data["source_message_id"],
            is_milestone=data.get("is_milestone", True),
            metadata=data.get("metadata", {})
        )


@dataclass
class EvidenceItem:
    evidence_id: str
    category: TruthCategory
    source_type: str  # "CHAT_MESSAGE", "PROJECT_DOC", "JIRA", "USER_FEEDBACK"
    source_uri: str
    excerpt: str
    verified_by: Optional[str] = None
    confidence: float = 1.0

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["category"] = self.category.value
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EvidenceItem":
        cat = data.get("category", TruthCategory.REPORTED_FACT.value)
        if isinstance(cat, str):
            cat = TruthCategory(cat)
        return cls(
            evidence_id=data["evidence_id"],
            category=cat,
            source_type=data["source_type"],
            source_uri=data["source_uri"],
            excerpt=data["excerpt"],
            verified_by=data.get("verified_by"),
            confidence=data.get("confidence", 1.0)
        )


@dataclass
class ContextCase:
    case_id: str
    canonical_title: str
    project_id: str
    source_conversations: List[str]
    source_messages: List[str]
    linked_jira_issues: List[str] = field(default_factory=list)
    linked_documents: List[str] = field(default_factory=list)
    entities_and_participants: Dict[str, Any] = field(default_factory=dict)
    business_background: str = ""
    problem_statement: str = ""
    actual_behavior: str = ""
    expected_behavior: str = ""
    conversation_timeline: List[TimelineEvent] = field(default_factory=list)
    proposals: List[str] = field(default_factory=list)
    confirmed_decisions: List[str] = field(default_factory=list)
    unresolved_questions: List[str] = field(default_factory=list)
    affected_modules: List[str] = field(default_factory=list)
    impact_analysis: Dict[str, Any] = field(default_factory=dict)
    confirmed_owner: Optional[str] = None
    suspected_owner: Optional[str] = None
    signal_type: SignalType = SignalType.NEW_TASK
    reconciliation_status: ReconciliationStatus = ReconciliationStatus.JIRA_NOT_VERIFIED
    current_status: str = "OPEN"
    next_action: str = ""
    action_for_user: str = ""
    is_user_action_required: bool = False
    evidence_list: List[EvidenceItem] = field(default_factory=list)
    confidence: float = 0.8
    last_verified_at: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    audit_history: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "case_id": self.case_id,
            "canonical_title": self.canonical_title,
            "project_id": self.project_id,
            "source_conversations": self.source_conversations,
            "source_messages": self.source_messages,
            "linked_jira_issues": self.linked_jira_issues,
            "linked_documents": self.linked_documents,
            "entities_and_participants": self.entities_and_participants,
            "business_background": self.business_background,
            "problem_statement": self.problem_statement,
            "actual_behavior": self.actual_behavior,
            "expected_behavior": self.expected_behavior,
            "conversation_timeline": [e.to_dict() for e in self.conversation_timeline],
            "proposals": self.proposals,
            "confirmed_decisions": self.confirmed_decisions,
            "unresolved_questions": self.unresolved_questions,
            "affected_modules": self.affected_modules,
            "impact_analysis": self.impact_analysis,
            "confirmed_owner": self.confirmed_owner,
            "suspected_owner": self.suspected_owner,
            "signal_type": self.signal_type.value,
            "reconciliation_status": self.reconciliation_status.value,
            "current_status": self.current_status,
            "next_action": self.next_action,
            "action_for_user": self.action_for_user,
            "is_user_action_required": self.is_user_action_required,
            "evidence_list": [ev.to_dict() for ev in self.evidence_list],
            "confidence": self.confidence,
            "last_verified_at": self.last_verified_at,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "audit_history": self.audit_history
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ContextCase":
        sig_type = data.get("signal_type", SignalType.NEW_TASK.value)
        if isinstance(sig_type, str):
            sig_type = SignalType(sig_type)

        rec_status = data.get("reconciliation_status", ReconciliationStatus.JIRA_NOT_VERIFIED.value)
        if isinstance(rec_status, str):
            rec_status = ReconciliationStatus(rec_status)

        timeline = [
            TimelineEvent.from_dict(e) if isinstance(e, dict) else e
            for e in data.get("conversation_timeline", [])
        ]
        evidence = [
            EvidenceItem.from_dict(ev) if isinstance(ev, dict) else ev
            for ev in data.get("evidence_list", [])
        ]

        return cls(
            case_id=data["case_id"],
            canonical_title=data["canonical_title"],
            project_id=data["project_id"],
            source_conversations=data.get("source_conversations", []),
            source_messages=data.get("source_messages", []),
            linked_jira_issues=data.get("linked_jira_issues", []),
            linked_documents=data.get("linked_documents", []),
            entities_and_participants=data.get("entities_and_participants", {}),
            business_background=data.get("business_background", ""),
            problem_statement=data.get("problem_statement", ""),
            actual_behavior=data.get("actual_behavior", ""),
            expected_behavior=data.get("expected_behavior", ""),
            conversation_timeline=timeline,
            proposals=data.get("proposals", []),
            confirmed_decisions=data.get("confirmed_decisions", []),
            unresolved_questions=data.get("unresolved_questions", []),
            affected_modules=data.get("affected_modules", []),
            impact_analysis=data.get("impact_analysis", {}),
            confirmed_owner=data.get("confirmed_owner"),
            suspected_owner=data.get("suspected_owner"),
            signal_type=sig_type,
            reconciliation_status=rec_status,
            current_status=data.get("current_status", "OPEN"),
            next_action=data.get("next_action", ""),
            action_for_user=data.get("action_for_user", ""),
            is_user_action_required=data.get("is_user_action_required", False),
            evidence_list=evidence,
            confidence=data.get("confidence", 0.8),
            last_verified_at=data.get("last_verified_at"),
            created_at=data.get("created_at", datetime.now(timezone.utc).isoformat()),
            updated_at=data.get("updated_at", datetime.now(timezone.utc).isoformat()),
            audit_history=data.get("audit_history", [])
        )
