"""Secure, strictly read-only Jira client interfacing with Jira Data Center and Jira MCP."""
import json
import os
import subprocess
import time
import urllib.request
import urllib.error
import urllib.parse
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone

from .models import JiraIssue, JiraProject, JiraSearchResult
from ..security.secret_store import SecretStoreError, read_env_secret
from qc_harness.paths import HOME
from qc_harness.workspace import load as load_workspace

ROOT = HOME


class SecurityError(RuntimeError):
    """Raised when an unauthorized write or security policy violation occurs."""


class JiraClient:
    """
    Read-only Jira Client for the Jira Data Center configured in the workspace profile.
    Enforces write restrictions at the code level.
    """

    def __init__(
        self,
        domain: Optional[str] = None,
        keychain_service: Optional[str] = None,
        keychain_account: Optional[str] = None,
        audit_log_path: Optional[Path] = None,
        timeout_seconds: int = 15
    ):
        settings = load_workspace().integrations.get("jira", {})
        self.domain = (domain or settings.get("domain", "")).rstrip("/")
        self.base_url = f"{self.domain}/rest/api/2"
        self.keychain_service = keychain_service or settings.get("keychain_service", "")
        self.keychain_account = keychain_account or settings.get("keychain_account", "")
        self.audit_log_path = audit_log_path or (ROOT / ".pam" / "jira_audit.log")
        self.timeout = timeout_seconds
        self._cached_token: Optional[str] = None

    def _get_pat(self) -> str:
        """Retrieve the Personal Access Token from the owner's secret file (jira.env in the workspace secret store)."""
        # In offline/test mode, refuse to access the secret store or return live credentials
        if os.environ.get("PAM_TEST_MODE") == "1":
            raise RuntimeError("TEST_MODE_ACTIVE: Live Keychain and credentials access disabled in test mode.")

        if self._cached_token:
            return self._cached_token

        # Check environment variable override first (if passed by secure launcher)
        env_token = os.environ.get("JIRA_API_TOKEN")
        if env_token:
            self._cached_token = env_token
            return env_token

        try:
            self._cached_token = read_env_secret("jira.env", "JIRA_API_TOKEN")
            return self._cached_token
        except SecretStoreError as exc:
            raise RuntimeError(f"JIRA_AUTH_FAILED: {exc}") from None

    def _audit_log(self, action: str, target: str, status: str, detail: str = "") -> None:
        """Record structured audit log without exposing credentials."""
        self.audit_log_path.parent.mkdir(mode=0o700, exist_ok=True)
        now_str = datetime.now(timezone.utc).isoformat()
        entry = {
            "timestamp": now_str,
            "action": action,
            "target": target,
            "status": status,
            "detail": detail
        }
        with self.audit_log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    def _request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        max_retries: int = 3
    ) -> Dict[str, Any]:
        """Send authenticated GET request to Jira REST API with retry and backoff."""
        # STRICT SECURITY ENFORCEMENT: Block any non-GET request
        if method.upper() != "GET":
            self._audit_log("BLOCKED_WRITE_ATTEMPT", path, "REJECTED", f"Method {method} blocked")
            raise SecurityError(
                f"WRITE_OPERATIONS_DISABLED: HTTP {method} to '{path}' is blocked. "
                "Pam operates under strict read-only Jira safety."
            )

        token = self._get_pat()
        query_string = ""
        if params:
            query_string = "?" + urllib.parse.urlencode(params)

        url = f"{self.base_url}{path}{query_string}"
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json"
        }

        start_time = time.time()
        for attempt in range(max_retries):
            try:
                req = urllib.request.Request(url, headers=headers, method="GET")
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    elapsed = round(time.time() - start_time, 2)
                    data = json.loads(resp.read().decode("utf-8"))
                    self._audit_log("READ", path, "SUCCESS", f"{elapsed}s")
                    return data
            except urllib.error.HTTPError as e:
                elapsed = round(time.time() - start_time, 2)
                err_body = e.read().decode("utf-8", errors="replace")
                # Do not retry on 401/403/404
                if e.code in (401, 403, 404):
                    self._audit_log("READ", path, f"HTTP_{e.code}", err_body[:100])
                    if e.code == 404:
                        return {}
                    raise RuntimeError(f"Jira API error HTTP {e.code}: {err_body}")

                # Retry on 429, 500, 502, 503, 504
                if attempt < max_retries - 1:
                    sleep_time = (2 ** attempt)
                    time.sleep(sleep_time)
                else:
                    self._audit_log("READ", path, f"HTTP_{e.code}", f"Exhausted retries: {err_body[:100]}")
                    raise RuntimeError(f"Jira API failed after {max_retries} attempts: HTTP {e.code}")
            except Exception as e:
                if attempt < max_retries - 1:
                    time.sleep(1)
                else:
                    self._audit_log("READ", path, "NETWORK_ERROR", str(e))
                    raise RuntimeError(f"Jira connection failure: {str(e)}")

        return {}

    # --- Read-Only Methods ---

    def get_issue(self, issue_key: str) -> Optional[JiraIssue]:
        """Fetch issue details by key (e.g. ABC-123)."""
        clean_key = issue_key.strip().upper()
        data = self._request("GET", f"/issue/{clean_key}")
        if not data or "key" not in data:
            return None
        return JiraIssue.from_api_dict(data)

    def search_issues(self, jql: str, max_results: int = 50) -> JiraSearchResult:
        """Search issues using JQL."""
        params = {
            "jql": jql,
            "maxResults": max_results,
            "fields": "summary,status,issuetype,assignee,reporter,description,labels,components,created,updated,subtasks"
        }
        data = self._request("GET", "/search", params=params)
        raw_issues = data.get("issues", [])
        issues = [JiraIssue.from_api_dict(i) for i in raw_issues]
        return JiraSearchResult(
            total=data.get("total", len(issues)),
            issues=issues,
            jql=jql,
            start_at=data.get("startAt", 0),
            max_results=max_results
        )

    def list_projects(self) -> List[JiraProject]:
        """List all accessible Jira projects."""
        data = self._request("GET", "/project")
        if not isinstance(data, list):
            return []
        return [
            JiraProject(id=p.get("id", ""), key=p.get("key", ""), name=p.get("name", ""))
            for p in data
        ]

    def get_create_issue_metadata(self, project_key: str) -> Dict[str, Any]:
        """Get valid issue types and fields for a project."""
        clean_key = project_key.strip().upper()
        return self._request("GET", f"/issue/createmeta/{clean_key}/issuetypes")

    def list_boards(self) -> List[Dict[str, Any]]:
        """List Agile boards."""
        token = self._get_pat()
        url = f"{self.domain}/rest/agile/1.0/board"
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json"
        }
        req = urllib.request.Request(url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("values", [])

    # --- Write Prevention Stubs (Explicit Technical Enforcement) ---

    def create_issue(self, *args, **kwargs):
        raise SecurityError(
            "WRITE_OPERATIONS_DISABLED: create_issue is strictly disabled in Pam read-only mode."
        )

    def update_issue(self, *args, **kwargs):
        raise SecurityError(
            "WRITE_OPERATIONS_DISABLED: update_issue is strictly disabled in Pam read-only mode."
        )

    def add_comment(self, *args, **kwargs):
        raise SecurityError(
            "WRITE_OPERATIONS_DISABLED: add_comment is strictly disabled in Pam read-only mode."
        )

    def transition_issue(self, *args, **kwargs):
        raise SecurityError(
            "WRITE_OPERATIONS_DISABLED: transition_issue is strictly disabled in Pam read-only mode."
        )
