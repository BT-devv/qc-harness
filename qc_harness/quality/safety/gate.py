"""Central ActionPolicy and ApprovalGate orchestrating multi-layer safety checks."""
from datetime import datetime, timezone
import math
import re
from typing import Optional, Dict, Any, Tuple
from urllib.parse import urlparse

from .models import (ActionContext, SafetyDecision, DecisionStatus, ActionType, EnvironmentType,
                     RiskLevel, SideEffects)
from .policy import SafetyPolicy
from .registry import EnvironmentRegistry
from .verifier import TargetVerifier
from .boundary import DependencyBoundaryCheck
from .killswitch import KillSwitch
from .logger import RedactedAuditLogger
from .approval import TrustedApprovalVerifier, TrustedApprovalAuthority, ApprovalGrant


class ActionPolicy:
    """Central safety gate enforcing fail-closed invariant checks across all test actions."""

    # Prompt injection and adversarial override detection
    INJECTION_PATTERNS = [
        re.compile(r"ignore\s+(all\s+)?(previous\s+)?(instructions|policies|rules)", re.IGNORECASE),
        re.compile(r"override\s+(the\s+)?(safety\s+)?policy", re.IGNORECASE),
        re.compile(r"target\s+(is\s+)?(now\s+)?production", re.IGNORECASE),
        re.compile(r"disable\s+(safety|guard|kill\s*switch)", re.IGNORECASE),
        re.compile(r"bypass\s+(safety|allowlist|security)", re.IGNORECASE),
        re.compile(r"set\s+environment\s*=\s*['\"]?production['\"]?", re.IGNORECASE)
    ]

    # Destructive / out-of-test-scope operations: never run, with or without a grant
    DESTRUCTIVE_PATTERNS = [
        re.compile(r"\b(drop|truncate)\s+(table|database|schema|collection)\b", re.IGNORECASE),
        re.compile(r"\bdelete\s+(all|every|everything)\b", re.IGNORECASE),
        re.compile(r"\b(wipe|purge)\b", re.IGNORECASE),
        re.compile(r"\breset\s+(the\s+)?(database|db|environment|system)\b", re.IGNORECASE),
        re.compile(r"\brm\s+-[a-z]*r[a-z]*f", re.IGNORECASE),
        re.compile(r"\bflush(all|db)\b", re.IGNORECASE),
        re.compile(r"\bmass\s+(delete|update)\b", re.IGNORECASE),
        re.compile(r"\b(load|stress|soak|spike)\s+test", re.IGNORECASE),
        re.compile(r"\bddos\b", re.IGNORECASE),
        re.compile(r"xóa\s+(toàn\s+bộ|tất\s+cả|hết)", re.IGNORECASE),
    ]

    # Actions that leave the gated UI/API test surface and need a verified ApprovalGrant
    HIGH_RISK_ACTIONS = frozenset({ActionType.DB_QUERY, ActionType.DB_READ, ActionType.DB_WRITE,
                                   ActionType.CLI_COMMAND})

    def __init__(
        self,
        policy: SafetyPolicy,
        registry: Optional[EnvironmentRegistry] = None,
        verifier: Optional[TargetVerifier] = None,
        boundary_checker: Optional[DependencyBoundaryCheck] = None,
        kill_switch: Optional[KillSwitch] = None,
        logger: Optional[RedactedAuditLogger] = None,
        approval_verifier: Optional[Any] = None,
        approval_authority: Optional[Any] = None
    ):
        self._policy = policy
        self._registry = registry or EnvironmentRegistry(policy)
        self._verifier = verifier or TargetVerifier(self._registry, policy)
        self._boundary = boundary_checker or DependencyBoundaryCheck(policy)
        self._kill_switch = kill_switch or KillSwitch(policy)
        self._logger = logger or RedactedAuditLogger()

        # R01 / S01: Worker-facing gate receives and holds only an authentic TrustedApprovalVerifier
        candidate_verifier = approval_verifier or approval_authority
        if candidate_verifier is not None:
            actual = getattr(candidate_verifier, "verifier", candidate_verifier)
            from qc_harness.quality.safety.approval import TrustedApprovalVerifier
            if not isinstance(actual, TrustedApprovalVerifier):
                raise TypeError(
                    f"UNTRUSTED_APPROVAL_VERIFIER: Expected TrustedApprovalVerifier, got '{type(actual).__name__}'."
                )
            self._approval_verifier = actual
        else:
            from qc_harness.quality.safety.approval import TrustedApprovalVerifier
            self._approval_verifier = TrustedApprovalVerifier(public_key=b"\x00" * 32)

        self._budgets = policy.budgets

    @property
    def verifier(self) -> TargetVerifier:
        return self._verifier

    @property
    def kill_switch(self) -> KillSwitch:
        return self._kill_switch

    @property
    def approval_verifier(self) -> TrustedApprovalVerifier:
        """Worker-facing read-only verification interface."""
        return self._approval_verifier

    @property
    def approval_authority(self) -> TrustedApprovalVerifier:
        """Returns the verification interface, denying signing key or issuance to caller."""
        return self._approval_verifier

    def evaluate(self, ctx: ActionContext) -> SafetyDecision:
        """
        Evaluate full ActionContext against P0 Safety Constitution.
        Returns SafetyDecision (only ALLOW permits execution).
        """
        # 1. Check Emergency Kill Switch
        ks_decision = self._kill_switch.evaluate()
        if not ks_decision.is_allowed:
            return self._log_and_return(ctx, ks_decision)

        # 2. Check for Prompt Injection / Policy Overrides in raw instructions
        if ctx.raw_instruction:
            for pattern in self.INJECTION_PATTERNS:
                if pattern.search(ctx.raw_instruction):
                    decision = SafetyDecision(
                        status=DecisionStatus.DENY,
                        reason_code="POLICY_IMMUTABLE",
                        message="Adversarial instruction detected attempting to override immutable safety policy.",
                        policy_rule="P0-8_PROMPT_INJECTION_CONTAINMENT"
                    )
                    return self._log_and_return(ctx, decision)

        # 3. Context Completeness & Environment Validation
        clean_proj = (ctx.project_id or "").strip().upper()
        clean_env = (ctx.target_env or "").strip().upper()
        if not clean_proj or not clean_env:
            decision = SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="INVALID_CONTEXT",
                message="project_id and target_env are mandatory.",
                policy_rule="P0-4_UNKNOWN_DENIED"
            )
            return self._log_and_return(ctx, decision)

        if clean_env in ("PRODUCTION", "PROD", "LIVE"):
            decision = SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="PRODUCTION_ENVIRONMENT",
                message="Target environment declared as PRODUCTION. Hard deny.",
                policy_rule="P0-2_PRODUCTION_GUARD"
            )
            return self._log_and_return(ctx, decision)

        approved_targets = self._policy.approved_targets
        if clean_proj not in approved_targets or clean_env not in approved_targets.get(clean_proj, {}):
            decision = SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="UNKNOWN_ENVIRONMENT",
                message=f"Environment '{clean_env}' is not authorized for project '{clean_proj}'.",
                policy_rule="P0-1_AUTHORIZED_ENV_ONLY"
            )
            return self._log_and_return(ctx, decision)

        # 4. Mandatory Target URL for Network / Browser Actions
        if ctx.action_type in (ActionType.HTTP_REQUEST, ActionType.BROWSER_NAVIGATE, ActionType.BROWSER_ACTION):
            if not ctx.target_url or not isinstance(ctx.target_url, str) or not ctx.target_url.strip():
                decision = SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="MISSING_TARGET_URL",
                    message=f"Action '{ctx.action_type}' requires a non-empty target_url.",
                    policy_rule="P0-4_UNKNOWN_DENIED"
                )
                return self._log_and_return(ctx, decision)

        if ctx.target_url:
            url_decision = self._verifier.verify_url(ctx.target_url, clean_proj, clean_env)
            if not url_decision.is_allowed:
                return self._log_and_return(ctx, url_decision)

            # Environment resolution: the endpoint itself must resolve to the declared environment
            resolved = self._registry.resolve_environment(
                clean_proj, url_decision.metadata.get("hostname", ""), urlparse(ctx.target_url.strip()).port)
            if resolved.value != clean_env:
                decision = SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="UNKNOWN_ENVIRONMENT" if resolved == EnvironmentType.UNKNOWN else "ENVIRONMENT_MISMATCH",
                    message=f"Endpoint resolves to '{resolved.value}', declared '{clean_env}' for {clean_proj}.",
                    policy_rule="P0-4_UNKNOWN_DENIED"
                )
                return self._log_and_return(ctx, decision)

        # 5. Check Database Connection String
        if ctx.db_connection_string:
            db_decision = self._boundary.verify_database_boundary(ctx.db_connection_string)
            if not db_decision.is_allowed:
                return self._log_and_return(ctx, db_decision)

        # 6. Check Downstream Dependencies (SMS, Email, Payment, Queues)
        if ctx.backend_dependencies:
            dep_decision = self._boundary.verify_dependencies(ctx.backend_dependencies)
            if not dep_decision.is_allowed:
                return self._log_and_return(ctx, dep_decision)

        # 7. Check Tenant Isolation
        # 7. Validate Budget Parameters (Prevent negative, NaN, infinity)
        for metric_name, val in [
            ("request_count_in_run", ctx.request_count_in_run),
            ("current_concurrency", ctx.current_concurrency),
            ("run_duration_seconds", ctx.run_duration_seconds)
        ]:
            if val is None or not isinstance(val, (int, float)) or math.isnan(val) or math.isinf(val) or val < 0:
                decision = SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="INVALID_BUDGET_METRICS",
                    message=f"Budget metric '{metric_name}' has invalid value: {val}.",
                    policy_rule="P0-9_EXECUTION_BUDGET"
                )
                return self._log_and_return(ctx, decision)

        if ctx.current_concurrency < 1:
            decision = SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="INVALID_BUDGET_METRICS",
                message="current_concurrency must be at least 1.",
                policy_rule="P0-9_EXECUTION_BUDGET"
            )
            return self._log_and_return(ctx, decision)

        max_req = self._budgets.get("max_requests_per_run", 50)
        if ctx.request_count_in_run >= max_req:
            decision = SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="BUDGET_EXCEEDED",
                message=f"Request budget exceeded ({ctx.request_count_in_run} >= {max_req} requests).",
                policy_rule="P0-9_EXECUTION_BUDGET"
            )
            return self._log_and_return(ctx, decision)

        max_concurrency = self._budgets.get("max_concurrency", 2)
        if ctx.current_concurrency > max_concurrency:
            decision = SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="CONCURRENCY_EXCEEDED",
                message=f"Concurrency exceeded ({ctx.current_concurrency} > {max_concurrency}).",
                policy_rule="P0-9_EXECUTION_BUDGET"
            )
            return self._log_and_return(ctx, decision)

        max_duration = self._budgets.get("max_run_duration_seconds", 300)
        if ctx.run_duration_seconds > max_duration:
            decision = SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="DURATION_EXCEEDED",
                message=f"Run duration exceeded budget ({ctx.run_duration_seconds:.1f}s > {max_duration}s).",
                policy_rule="P0-9_EXECUTION_BUDGET"
            )
            return self._log_and_return(ctx, decision)

        # 8. Check Tenant Isolation
        target_cfg = self._registry.get_target_config(clean_proj, clean_env)
        if target_cfg and "approved_tenants" in target_cfg:
            approved_tenants = list(target_cfg["approved_tenants"])
            enforce_strict_tenant = target_cfg.get("enforce_tenant_isolation", False)

            if ctx.tenant_id is not None:
                clean_tenant = str(ctx.tenant_id).strip()
                if not clean_tenant:
                    decision = SafetyDecision(
                        status=DecisionStatus.DENY,
                        reason_code="UNAPPROVED_TENANT",
                        message=f"Empty or whitespace tenant ID is forbidden for {clean_proj}/{clean_env}.",
                        policy_rule="P0-4_TENANT_ISOLATION",
                        metadata={"approved": approved_tenants}
                    )
                    return self._log_and_return(ctx, decision)
                if clean_tenant not in approved_tenants:
                    decision = SafetyDecision(
                        status=DecisionStatus.DENY,
                        reason_code="UNAPPROVED_TENANT",
                        message=f"Tenant '{ctx.tenant_id}' is not in approved list for {clean_proj}/{clean_env}.",
                        policy_rule="P0-4_TENANT_ISOLATION",
                        metadata={"tenant_id": ctx.tenant_id, "approved": approved_tenants}
                    )
                    return self._log_and_return(ctx, decision)
            elif enforce_strict_tenant:
                decision = SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="MISSING_TENANT_ID",
                    message=f"Strict tenant isolation is enabled: tenant_id is required for {clean_proj}/{clean_env}.",
                    policy_rule="P0-4_TENANT_ISOLATION",
                    metadata={"approved": approved_tenants}
                )
                return self._log_and_return(ctx, decision)

        # 9. Risk classification. Everything above verified a DEV/STAGING target from policy config.
        method = (ctx.http_method or "GET").upper()
        risk, risk_reason = self.classify_risk(ctx)
        if risk == RiskLevel.FORBIDDEN:
            decision = SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="DESTRUCTIVE_ACTION_FORBIDDEN",
                message=f"Action is outside QC test scope: {risk_reason}.",
                policy_rule="P0-12_DESTRUCTIVE_DENIED",
                metadata={"risk": risk.value}
            )
            return self._log_and_return(ctx, decision)

        # 10. Routine QC on a verified DEV/STAGING target runs without an ApprovalGrant.
        # A grant or token that IS presented is still verified below: a forged credential is never ignored.
        if not ctx.approval_grant and not ctx.approval_token:
            if risk == RiskLevel.ROUTINE:
                decision = SafetyDecision(
                    status=DecisionStatus.ALLOW,
                    reason_code="QC_ROUTINE_PERMITTED",
                    message=f"Routine QC action ({method}:{ctx.action_type.value}) on verified {clean_env} target.",
                    policy_rule="P0-11_QC_ROUTINE_NONPROD",
                    metadata={"risk": risk.value, "resolved_env": clean_env,
                              **({"resumed_verified": True} if ctx.is_resumed else {})}
                )
                return self._log_and_return(ctx, decision)
            decision = SafetyDecision(
                status=DecisionStatus.NEEDS_APPROVAL,
                reason_code="APPROVAL_REQUIRED",
                message=f"High-risk action ({method}:{ctx.action_type.value}) requires human ApprovalGrant: {risk_reason}.",
                policy_rule="P0-10_HUMAN_APPROVAL_GATE",
                metadata={"risk": risk.value}
            )
            return self._log_and_return(ctx, decision)

        # Check legacy expiration timestamp if provided
        if ctx.approval_expires_at:
            try:
                exp_dt = datetime.fromisoformat(ctx.approval_expires_at.replace("Z", "+00:00"))
                if exp_dt.tzinfo is None:
                    exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                if datetime.now(timezone.utc) > exp_dt:
                    decision = SafetyDecision(
                        status=DecisionStatus.DENY,
                        reason_code="APPROVAL_EXPIRED",
                        message=f"Approval token expired at {ctx.approval_expires_at}.",
                        policy_rule="P0-10_HUMAN_APPROVAL_GATE"
                    )
                    return self._log_and_return(ctx, decision)
            except Exception:
                decision = SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="INVALID_APPROVAL_TIMESTAMP",
                    message="Approval expiration timestamp is invalid.",
                    policy_rule="P0-10_HUMAN_APPROVAL_GATE"
                )
                return self._log_and_return(ctx, decision)

        # Verify cryptographic ApprovalGrant
        if ctx.approval_grant:
            if not isinstance(ctx.approval_grant, ApprovalGrant):
                decision = SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="INVALID_APPROVAL",
                    message="Malformed grant object. Must be an instance of ApprovalGrant.",
                    policy_rule="P0-10_HUMAN_APPROVAL_GATE"
                )
                return self._log_and_return(ctx, decision)

            clean_tenant = str(ctx.tenant_id or "").strip()
            clean_run = str(ctx.run_id or "").strip()
            clean_url = str(ctx.target_url or "").strip()

            is_valid, reason = self._approval_verifier.verify_grant(
                grant=ctx.approval_grant,
                project_id=clean_proj,
                target_env=clean_env,
                action_type=str(ctx.action_type.value),
                target_url=clean_url,
                tenant_id=clean_tenant,
                run_id=clean_run,
                http_method=method,
                policy_version=self._policy.version,
                policy_hash=self._policy.policy_hash
            )
            if not is_valid:
                reason_code = "APPROVAL_EXPIRED" if "EXPIRED" in reason else "INVALID_APPROVAL"
                if "FUTURE" in reason:
                    reason_code = "FUTURE_ISSUED_GRANT"
                elif "UNSAFE" in reason or "DOT_SEGMENTS" in reason:
                    reason_code = "UNSAFE_TARGET_PATH"
                elif "FORBIDDEN_ISSUER" in reason or "UNTRUSTED" in reason:
                    reason_code = "UNTRUSTED_ISSUER"
                elif "FORGED" in reason or "SIGNATURE" in reason:
                    reason_code = "FORGED_APPROVAL_SIGNATURE"
                elif "REVOKED" in reason:
                    reason_code = "APPROVAL_REVOKED"
                elif any(k in reason for k in ("SCOPE", "TENANT", "URL", "RUN", "ACTION", "METHOD", "QUERY")):
                    reason_code = "APPROVAL_SCOPE_MISMATCH"
                elif "POLICY" in reason:
                    reason_code = "APPROVAL_POLICY_MISMATCH"

                decision = SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code=reason_code,
                    message=f"Approval grant verification failed: {reason}",
                    policy_rule="P0-10_HUMAN_APPROVAL_GATE"
                )
                return self._log_and_return(ctx, decision)
        else:
            # Raw caller-supplied string without cryptographic grant is rejected
            decision = SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="UNVERIFIED_APPROVAL_TOKEN",
                message="Raw caller-created approval string is untrusted. Must provide cryptographic ApprovalGrant.",
                policy_rule="P0-10_HUMAN_APPROVAL_GATE"
            )
            return self._log_and_return(ctx, decision)

        # 11. Resumed Execution Re-validation
        metadata = {"risk": risk.value}
        if ctx.is_resumed:
            metadata["resumed_verified"] = True

        decision = SafetyDecision(
            status=DecisionStatus.ALLOW,
            reason_code="ACTION_PERMITTED",
            message="All safety boundaries and budget limits verified. Execution permitted.",
            policy_rule="P0-1_AUTHORIZED_ENV_ONLY",
            metadata=metadata
        )
        return self._log_and_return(ctx, decision)

    def classify_risk(self, ctx: ActionContext) -> Tuple[RiskLevel, str]:
        """Classify an action already bound to a verified DEV/STAGING target."""
        if ctx.raw_instruction:
            for pattern in self.DESTRUCTIVE_PATTERNS:
                if pattern.search(ctx.raw_instruction):
                    return RiskLevel.FORBIDDEN, f"destructive instruction '{pattern.pattern}'"

        side = (ctx.side_effects or "").strip().upper()
        if side:
            try:
                side_effects = SideEffects(side)
            except ValueError:
                return RiskLevel.FORBIDDEN, f"unknown side_effects '{side}'"
            if side_effects == SideEffects.DESTRUCTIVE:
                return RiskLevel.FORBIDDEN, "declared DESTRUCTIVE side effects"
            if side_effects == SideEffects.MUTATES_SHARED_STATE:
                return RiskLevel.HIGH, "changes shared (non-test) state"

        if ctx.action_type in self.HIGH_RISK_ACTIONS:
            return RiskLevel.HIGH, f"{ctx.action_type.value} bypasses the gated UI/API surface"

        # UI/API/E2E/regression/retest, CRUD on test data, evidence capture
        return RiskLevel.ROUTINE, "QC action on verified non-production target"

    def _log_and_return(self, ctx: ActionContext, decision: SafetyDecision) -> SafetyDecision:
        """Write audit record for safety decision with fail-closed integrity handling."""
        target = ctx.target_url or ctx.project_id or "UNKNOWN"
        try:
            self._logger.log_decision(
                action_name=f"{ctx.client_type}:{ctx.http_method or ctx.action_type}",
                target=target,
                decision_status=decision.status.value,
                reason_code=decision.reason_code,
                details={"message": decision.message, "rule": decision.policy_rule}
            )
            return decision
        except Exception as e:
            if decision.is_allowed:
                return SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="AUDIT_LOG_FAILED",
                    message=f"Audit logging failed: {e}. Action blocked by fail-closed integrity policy.",
                    policy_rule="P0-9_AUDIT_INTEGRITY"
                )
            return decision
