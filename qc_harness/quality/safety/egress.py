"""Network egress interceptor and adapter guard preventing unauthorized outbound requests."""
from pathlib import Path
import re
from typing import Optional, Dict, Any, Callable
from .models import ActionContext, SafetyDecision, DecisionStatus, ActionType
from .gate import ActionPolicy
from .approval import ApprovalGrant
from .dispatcher import TrustedDispatcher, DispatcherSecurityError


class SecurityViolationError(RuntimeError):
    """Raised when an operation is blocked by the PAM Quality Safety Gate."""
    def __init__(self, decision: SafetyDecision):
        super().__init__(f"[{decision.reason_code}] {decision.message}")
        self.decision = decision


class NetworkEgressGuard:
    """
    Interceptor wrapping execution adapters (HTTP, Browser, API).
    Ensures no outbound request leaves the system without explicit ActionPolicy approval
    and TrustedDispatcher authorization.
    """

    DANGEROUS_BINARIES = (
        "curl", "wget", "nc", "ncat", "netcat", "telnet", "ssh", "scp", "sftp",
        "nmap", "socat", "bash", "sh", "zsh", "ksh", "csh", "sudo", "su", "eval",
        "exec", "python", "python3", "perl", "ruby", "node", "php"
    )

    SHELL_ESCAPE_PATTERNS = [
        re.compile(r"[;\|\&`\$\(\)\<\>]")
    ]

    def __init__(self, action_policy: ActionPolicy, allow_live: bool = False):
        self._policy = action_policy
        self._dispatcher = TrustedDispatcher(action_policy, allow_live=allow_live)

    @property
    def action_policy(self) -> ActionPolicy:
        return self._policy

    @property
    def dispatcher(self) -> TrustedDispatcher:
        return self._dispatcher

    def intercept_request(
        self,
        url: str,
        method: str,
        project_id: str,
        target_env: str,
        tenant_id: Optional[str] = None,
        run_id: Optional[str] = None,
        approval_grant: Optional[ApprovalGrant] = None,
        approval_token: Optional[str] = None,
        approval_expires_at: Optional[str] = None,
        request_count: int = 0,
        concurrency: int = 1,
        duration: float = 0.0,
        raw_instruction: Optional[str] = None
    ) -> SafetyDecision:
        """Evaluate request before transport dispatch. Raises SecurityViolationError if denied."""
        ctx = ActionContext(
            project_id=project_id,
            target_env=target_env,
            target_url=url,
            http_method=method.upper(),
            action_type=ActionType.HTTP_REQUEST,
            tenant_id=tenant_id,
            run_id=run_id,
            approval_grant=approval_grant,
            approval_token=approval_token,
            approval_expires_at=approval_expires_at,
            request_count_in_run=request_count,
            current_concurrency=concurrency,
            run_duration_seconds=duration,
            client_type="api",
            raw_instruction=raw_instruction
        )

        try:
            self._dispatcher.dispatch(ctx)
            return self._policy.evaluate(ctx)
        except DispatcherSecurityError as e:
            raise SecurityViolationError(e.decision)

    def intercept_browser_navigation(
        self,
        url: str,
        project_id: str,
        target_env: str,
        tenant_id: Optional[str] = None,
        run_id: Optional[str] = None,
        approval_grant: Optional[ApprovalGrant] = None,
        approval_token: Optional[str] = None
    ) -> SafetyDecision:
        """Evaluate browser navigation URL before page dispatch."""
        ctx = ActionContext(
            project_id=project_id,
            target_env=target_env,
            target_url=url,
            http_method="GET",
            action_type=ActionType.BROWSER_NAVIGATE,
            tenant_id=tenant_id,
            run_id=run_id,
            approval_grant=approval_grant,
            approval_token=approval_token,
            client_type="browser"
        )

        try:
            self._dispatcher.dispatch(ctx)
            return self._policy.evaluate(ctx)
        except DispatcherSecurityError as e:
            raise SecurityViolationError(e.decision)

    def intercept_cli_execution(
        self,
        command: str,
        project_id: str,
        target_env: str,
        tenant_id: Optional[str] = None,
        run_id: Optional[str] = None,
        approval_grant: Optional[ApprovalGrant] = None
    ) -> SafetyDecision:
        """
        Evaluate CLI commands attempting to run network or test tools.
        Enforces that generic shell cannot bypass TargetVerifier.
        Strictly blocks raw shells, script interpreters, and pipeline chaining.
        """
        clean_cmd = command.strip().lower()

        # 1. Block shell meta-characters and command injection
        for pat in self.SHELL_ESCAPE_PATTERNS:
            if pat.search(clean_cmd):
                decision = SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="RAW_SHELL_EGRESS_BLOCKED",
                    message="Shell pipeline operators (; | && || ` $() < >) are strictly blocked.",
                    policy_rule="P0-9_GUARDRAIL_AT_ADAPTER_LEVEL"
                )
                raise SecurityViolationError(decision)

        # 2. Block direct network tools and raw script execution (R11: check basename as well as full token)
        tokens = clean_cmd.split()
        if tokens:
            raw_binary = tokens[0]
            cmd_binary = Path(raw_binary).name.lower()
            if raw_binary in self.DANGEROUS_BINARIES or cmd_binary in self.DANGEROUS_BINARIES:
                decision = SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="RAW_SHELL_EGRESS_BLOCKED",
                    message=f"Direct shell invocation of '{cmd_binary}' is blocked. Must use gated QC adapters.",
                    policy_rule="P0-9_GUARDRAIL_AT_ADAPTER_LEVEL"
                )
                raise SecurityViolationError(decision)

        ctx = ActionContext(
            project_id=project_id,
            target_env=target_env,
            action_type=ActionType.CLI_COMMAND,
            client_type="cli",
            raw_instruction=command,
            tenant_id=tenant_id,
            run_id=run_id,
            approval_grant=approval_grant
        )

        try:
            self._dispatcher.dispatch(ctx)
            return self._policy.evaluate(ctx)
        except DispatcherSecurityError as e:
            raise SecurityViolationError(e.decision)

