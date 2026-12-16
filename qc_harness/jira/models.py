"""Data models for Jira issues, projects, and reconciliation results."""
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone


@dataclass
class JiraIssue:
    key: str
    summary: str
    issue_type: str
    status: str
    project_key: str
    assignee: Optional[str] = None
    reporter: Optional[str] = None
    description: str = ""
    labels: List[str] = field(default_factory=list)
    components: List[str] = field(default_factory=list)
    created: Optional[str] = None
    updated: Optional[str] = None
    priority: Optional[str] = None
    subtasks: List[str] = field(default_factory=list)
    raw_fields: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_api_dict(cls, data: Dict[str, Any]) -> "JiraIssue":
        fields = data.get("fields", {})
        assignee_info = fields.get("assignee")
        reporter_info = fields.get("reporter")
        issuetype_info = fields.get("issuetype", {})
        status_info = fields.get("status", {})
        project_info = fields.get("project", {})
        priority_info = fields.get("priority", {})

        subtask_keys = [
            st.get("key") for st in fields.get("subtasks", []) if st.get("key")
        ]

        return cls(
            key=data.get("key", ""),
            summary=fields.get("summary", ""),
            issue_type=issuetype_info.get("name", "Unknown"),
            status=status_info.get("name", "Unknown"),
            project_key=project_info.get("key", data.get("key", "").split("-")[0] if "-" in data.get("key", "") else ""),
            assignee=assignee_info.get("displayName") if assignee_info else None,
            reporter=reporter_info.get("displayName") if reporter_info else None,
            description=fields.get("description") or "",
            labels=fields.get("labels", []),
            components=[c.get("name") for c in fields.get("components", []) if c.get("name")],
            created=fields.get("created"),
            updated=fields.get("updated"),
            priority=priority_info.get("name") if isinstance(priority_info, dict) else None,
            subtasks=subtask_keys,
            raw_fields=fields
        )


@dataclass
class JiraProject:
    id: str
    key: str
    name: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class JiraSearchResult:
    total: int
    issues: List[JiraIssue]
    jql: str
    start_at: int = 0
    max_results: int = 50
