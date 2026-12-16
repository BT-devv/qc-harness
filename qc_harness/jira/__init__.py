"""Jira integration package for Pam providing secure read-only access, project mappings, and approval queue."""
from .models import JiraIssue, JiraProject, JiraSearchResult
from .client import JiraClient, SecurityError
from .adapter import JiraAdapter
from .approval import DraftIssueProposal, ApprovalQueue, compute_string_similarity
from .mapping import (
    ProjectMapping,
    PROJECT_REGISTRY,
    MULTI_PROJECT_SPACES,
    get_mapping_by_project_id,
    get_mapping_by_jira_key,
    resolve_project_from_space_and_text,
)

__all__ = [
    "JiraClient",
    "SecurityError",
    "JiraIssue",
    "JiraProject",
    "JiraSearchResult",
    "JiraAdapter",
    "DraftIssueProposal",
    "ApprovalQueue",
    "compute_string_similarity",
    "ProjectMapping",
    "PROJECT_REGISTRY",
    "MULTI_PROJECT_SPACES",
    "get_mapping_by_project_id",
    "get_mapping_by_jira_key",
    "resolve_project_from_space_and_text",
]
