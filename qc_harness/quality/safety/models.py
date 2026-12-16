"""Data models and contract types for the PAM Quality Safety Enforcement Layer."""
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Any, Optional, List


class DecisionStatus(str, Enum):
    """Structured outcome of a safety policy evaluation. Only ALLOW permits execution."""
    ALLOW = "ALLOW"
    DENY = "DENY"
    NEEDS_APPROVAL = "NEEDS_APPROVAL"
    UNVERIFIED = "UNVERIFIED"


class EnvironmentType(str, Enum):
    """Environment classification."""
    DEV = "DEV"
    STAGING = "STAGING"
    PRODUCTION = "PRODUCTION"
    UNKNOWN = "UNKNOWN"


class ActionType(str, Enum):
    """Execution modality of requested tool action."""
    HTTP_REQUEST = "HTTP_REQUEST"
    BROWSER_NAVIGATE = "BROWSER_NAVIGATE"
    BROWSER_ACTION = "BROWSER_ACTION"
    DB_QUERY = "DB_QUERY"
    DB_READ = "DB_READ"
    DB_WRITE = "DB_WRITE"
    CLI_COMMAND = "CLI_COMMAND"
    STORAGE_WRITE = "STORAGE_WRITE"


class RiskLevel(str, Enum):
    """Risk of an action on a verified DEV/STAGING target.

    ROUTINE: normal QC work (UI/API/E2E/regression/retest, CRUD on test data, evidence capture);
             runs without an ApprovalGrant.
    HIGH: needs a verified ApprovalGrant (direct DB access, CLI, changes to shared non-test state).
    FORBIDDEN: never runs (destructive or out-of-scope operations).
    """
    ROUTINE = "ROUTINE"
    HIGH = "HIGH"
    FORBIDDEN = "FORBIDDEN"


class SideEffects(str, Enum):
    """Declared data impact of a test action."""
    NONE = "NONE"
    CREATES_TEST_DATA = "CREATES_TEST_DATA"
    MODIFIES_TEST_DATA = "MODIFIES_TEST_DATA"     # update/delete of data the test itself owns
    MUTATES_SHARED_STATE = "MUTATES_SHARED_STATE"  # config, master data or other users' records
    DESTRUCTIVE = "DESTRUCTIVE"


@dataclass(frozen=True)
class SafetyDecision:
    """Immutable verdict produced by safety policy evaluation."""
    status: DecisionStatus
    reason_code: str
    message: str
    policy_rule: str
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def is_allowed(self) -> bool:
        """Strict fail-closed check: only explicit ALLOW permits execution."""
        return self.status == DecisionStatus.ALLOW


@dataclass
class ActionContext:
    """Comprehensive contextual metadata describing an intended test action."""
    project_id: str
    target_env: str
    target_url: Optional[str] = None
    http_method: Optional[str] = None
    action_type: ActionType = ActionType.HTTP_REQUEST
    tenant_id: Optional[str] = None
    test_account_role: Optional[str] = None
    approval_token: Optional[str] = None
    approval_expires_at: Optional[str] = None
    approval_grant: Optional[Any] = None
    run_id: Optional[str] = None
    backend_dependencies: Optional[Dict[str, Any]] = None
    db_connection_string: Optional[str] = None
    request_count_in_run: int = 0
    current_concurrency: int = 1
    run_duration_seconds: float = 0.0
    client_type: str = "api"
    is_resumed: bool = False
    raw_instruction: Optional[str] = None
    side_effects: Optional[str] = None  # SideEffects value; None = not declared (treated by action type)
