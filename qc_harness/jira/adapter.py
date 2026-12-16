"""High-level Jira adapter interfacing Pam runtime with Jira Data Center and MCP."""
import json
import logging
import re
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone

from qc_harness.paths import config_dir

from .models import JiraIssue, JiraSearchResult, JiraProject
from .client import JiraClient, SecurityError
from .mapping import (
    PROJECT_REGISTRY,
    ProjectMapping,
    get_mapping_by_project_id,
    get_mapping_by_jira_key,
    resolve_project_from_space_and_text,
)
from ..context.models import ReconciliationStatus

logger = logging.getLogger(__name__)

def _offline_cache() -> Dict[str, Dict[str, Any]]:
    """Fallback knowledge base when the live connection is unavailable; deployment data, optional."""
    try:
        return json.loads((config_dir() / "jira-offline-cache.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


OFFLINE_JIRA_CACHE: Dict[str, Dict[str, Any]] = _offline_cache()


class JiraAdapter:
    """
    High-level Jira adapter for Pam.
    Handles read-only queries, live API calls, offline fallbacks,
    duplicate search, and candidate reconciliation.
    """

    def __init__(self, client: Optional[JiraClient] = None, allow_live: bool = True):
        self.allow_live = allow_live
        self._client = client
        self._live_initialized = False
        self._issue_cache: Dict[str, JiraIssue] = {}

    @property
    def client(self) -> Optional[JiraClient]:
        if not self.allow_live:
            return None
        if self._client is None and not self._live_initialized:
            try:
                candidate = JiraClient()
                candidate._get_pat()
                self._client = candidate
            except Exception as e:
                logger.debug(f"Live Jira client unavailable, falling back to offline mode: {e}")
                self._client = None
            self._live_initialized = True
        return self._client


    def get_issue(self, issue_key: str) -> Optional[JiraIssue]:
        """Fetch Jira issue by key, checking memory cache, live Jira, then offline fallback."""
        clean_key = issue_key.strip().upper()
        if clean_key in self._issue_cache:
            return self._issue_cache[clean_key]

        # 1. Try Live Jira Client
        if self.client:
            try:
                issue = self.client.get_issue(clean_key)
                if issue:
                    self._issue_cache[clean_key] = issue
                    return issue
            except Exception as e:
                logger.warning(f"Live Jira get_issue failed for {clean_key}: {e}")

        # 2. Try Offline Cache
        if clean_key in OFFLINE_JIRA_CACHE:
            raw = OFFLINE_JIRA_CACHE[clean_key]
            issue = JiraIssue(
                key=raw["key"],
                summary=raw["summary"],
                issue_type=raw.get("issue_type", "Task"),
                status=raw.get("status", "Unknown"),
                project_key=raw.get("project_key", clean_key.split("-")[0]),
                assignee=raw.get("assignee")
            )
            self._issue_cache[clean_key] = issue
            return issue

        return None

    def search_issues(self, jql: str, max_results: int = 50) -> JiraSearchResult:
        """Execute JQL search against live Jira with empty result fallback if offline."""
        if self.client:
            try:
                return self.client.search_issues(jql, max_results=max_results)
            except Exception as e:
                logger.warning(f"Live Jira search_issues failed: {e}")

        return JiraSearchResult(total=0, issues=[], jql=jql, max_results=max_results)

    def find_related_issues(
        self,
        project_key: str,
        text: str,
        max_results: int = 10
    ) -> List[JiraIssue]:
        """Search Jira for issues in a project matching text keywords."""
        if not self.client or not project_key:
            return []

        # Sanitize search text for JQL query
        sanitized = re.sub(r'[^\w\s]', ' ', text)
        words = [w.strip() for w in sanitized.split() if len(w.strip()) >= 4]
        if not words:
            return []

        # Use up to 3 most relevant distinctive words
        search_term = " AND ".join(f'text ~ "{w}"' for w in words[:3])
        jql = f'project = "{project_key}" AND ({search_term}) ORDER BY updated DESC'

        try:
            res = self.client.search_issues(jql, max_results=max_results)
            return res.issues
        except Exception as e:
            logger.warning(f"find_related_issues failed for JQL '{jql}': {e}")
            return []

    def reconcile_candidate(
        self,
        title: str,
        text: str,
        project_id: str,
        explicit_keys: Optional[List[str]] = None,
        space_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Reconcile a work candidate against live Jira issues and authoritative mappings.
        Produces a source-backed recommendation and outcome status.
        """
        # 1. Resolve Project Mapping
        mapping = get_mapping_by_project_id(project_id)
        if not mapping and space_id:
            resolved = resolve_project_from_space_and_text(space_id, text)
            if resolved:
                mapping = resolved[0]
        if not mapping:
            resolved = resolve_project_from_space_and_text("", f"{title} {text}")
            if resolved:
                mapping = resolved[0]

        jira_project_key = mapping.jira_project_key if mapping else (
            project_id.split("-")[0] if "-" in project_id else project_id
        )

        # 2. Extract explicit Jira issue keys
        combined_text = f"{title} {text}"
        extracted_keys: List[str] = []
        if explicit_keys:
            extracted_keys.extend(explicit_keys)

        pattern = r"\b([A-Z]{2,10}-\d+)\b"
        for match in re.findall(pattern, combined_text):
            clean = match.upper()
            if clean not in extracted_keys:
                extracted_keys.append(clean)

        matched_issues: List[Dict[str, Any]] = []
        live_queried = False

        # 3. Lookup explicit tickets
        for key in extracted_keys:
            issue = self.get_issue(key)
            if issue:
                live_queried = True
                matched_issues.append({
                    "key": issue.key,
                    "project": issue.project_key,
                    "summary": issue.summary,
                    "status": issue.status,
                    "assignee": issue.assignee or "Unassigned",
                    "issue_type": issue.issue_type,
                    "updated": issue.updated,
                    "verified_source": "Live Jira Data Center" if self.client else "Offline Verified Cache"
                })
            else:
                matched_issues.append({
                    "key": key,
                    "project": key.split("-")[0],
                    "summary": f"Referenced ticket {key}",
                    "status": "UNKNOWN (Unverified in Jira)",
                    "assignee": "Unknown",
                    "issue_type": "Issue",
                    "verified_source": "Unverified Key"
                })

        # 4. Search for related existing tickets if no explicit keys found
        if not matched_issues and jira_project_key and self.client:
            related = self.find_related_issues(jira_project_key, f"{title} {text}", max_results=5)
            for r in related:
                matched_issues.append({
                    "key": r.key,
                    "project": r.project_key,
                    "summary": r.summary,
                    "status": r.status,
                    "assignee": r.assignee or "Unassigned",
                    "issue_type": r.issue_type,
                    "updated": r.updated,
                    "verified_source": "Live Jira Search (Duplicate Candidate)"
                })

        # 5. Evaluate Reconciliation Outcome
        lower_text = combined_text.lower()
        if matched_issues:
            closed_statuses = {"Closed", "Done", "Resolved", "Released", "Closed / Production"}
            all_closed = all(m["status"] in closed_statuses or m["status"].startswith("Closed") for m in matched_issues)
            
            dev_or_staging = any(
                "staging" in m["status"].lower()
                or "dev" in m["status"].lower()
                or "progress" in m["status"].lower()
                for m in matched_issues
            )
            verification_context = any(k in lower_text for k in ["kiểm tra", "test", "dev", "staging", "review", "chờ qc", "nghiệm thu"])

            if all_closed:
                if any(k in lower_text for k in ["lỗi lại", "vẫn bị", "reopen", "chưa được", "chưa fix"]):
                    status = ReconciliationStatus.UPDATE_REQUIRED
                    recommendation = (
                        f"Vé {', '.join(m['key'] for m in matched_issues)} đã đóng trên Jira, "
                        "nhưng hội thoại thảo luận lỗi tái diễn. Cần kiểm tra để re-open hoặc tạo bug mới."
                    )
                elif verification_context:
                    status = ReconciliationStatus.FOLLOW_UP
                    issue_keys = ", ".join(m["key"] for m in matched_issues)
                    recommendation = (
                        f"Vé {issue_keys} đã hoàn tất dev trên Jira (Status: {matched_issues[0]['status']}) "
                        "nhưng đang được kiểm tra / nghiệm thu trên môi trường Dev/Staging."
                    )
                else:
                    status = ReconciliationStatus.COMPLETED
                    recommendation = (
                        f"Tất cả các vé liên quan ({', '.join(m['key'] for m in matched_issues)}) "
                        "đã được đóng/hoàn thành trên Jira."
                    )
                dup_risk = 1.0

            elif dev_or_staging:
                status = ReconciliationStatus.FOLLOW_UP
                issue_keys = ", ".join(m["key"] for m in matched_issues)
                recommendation = (
                    f"Vé {issue_keys} đang trong quá trình phát triển/kiểm thử (Status: {matched_issues[0]['status']}). "
                    "Cần theo dõi nghiệm thu trên môi trường Dev/Staging trước khi Golive."
                )
                dup_risk = 1.0
            else:
                status = ReconciliationStatus.EXISTING_ISSUE
                issue_keys = ", ".join(m["key"] for m in matched_issues)
                recommendation = (
                    f"Đã đối chiếu với vé Jira đang mở: {issue_keys} (Status: {matched_issues[0]['status']}, "
                    f"Assignee: {matched_issues[0]['assignee']})."
                )
                dup_risk = 1.0

        else:
            # No matching Jira tickets found
            task_signals = [
                "xin card", "cần tạo card", "tạo task", "tạo bug", "làm thêm",
                "bổ sung", "chỉnh sửa", "fix bug", "sửa lỗi", "triển khai"
            ]
            is_new_work = any(sig in lower_text for sig in task_signals)

            if is_new_work:
                status = ReconciliationStatus.NEW_TASK
                proj_name = mapping.display_name if mapping else jira_project_key
                recommendation = (
                    f"Chưa có card Jira tương ứng trên dự án {proj_name} ({jira_project_key}). "
                    "Cần lập bản nháp Draft Issue Proposal và xin phê duyệt trước khi tạo card."
                )
                dup_risk = 0.15
            elif len(text.strip()) < 35 or any(k in lower_text for k in ["chào anh", "cafe", "trà sữa", "thảo luận"]):
                status = ReconciliationStatus.INFORMATION_ONLY
                recommendation = "Trao đổi mang tính thông tin / thảo luận, không yêu cầu vé Jira."
                dup_risk = 0.0
            else:
                status = ReconciliationStatus.CLARIFICATION_REQUIRED
                recommendation = (
                    f"Chưa xác định được vé Jira tương ứng trên dự án {jira_project_key}. "
                    "Cần làm rõ phạm vi nghiệp vụ và đối chiếu với PO/Tech Lead."
                )
                dup_risk = 0.5

        return {
            "status": status.value,
            "matched_issues": matched_issues,
            "duplicate_risk": dup_risk,
            "recommendation": recommendation,
            "extracted_keys": extracted_keys,
            "read_only_verified": True,
            "live_queried": live_queried,
            "project_key": jira_project_key,
            "project_name": mapping.display_name if mapping else jira_project_key
        }
