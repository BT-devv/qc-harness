"""Trusted transport dispatcher binding outbound execution directly to verified SafetyDecisions."""
import threading
from typing import Optional, Dict, Any, Callable
from .models import ActionContext, SafetyDecision, DecisionStatus, ActionType
from .gate import ActionPolicy
from .killswitch import KillSwitch


class DispatcherSecurityError(RuntimeError):
    """Raised when an outbound action is blocked or fails pre-dispatch security checks."""
    def __init__(self, decision: SafetyDecision):
        super().__init__(f"[{decision.reason_code}] {decision.message}")
        self.decision = decision


_SHARED_RUN_DISPATCH_COUNTS: Dict[str, int] = {}
_SHARED_RUN_LOCK = threading.Lock()


class TrustedDispatcher:
    """
    Authoritative transport dispatcher.
    All outbound HTTP, Browser, DB, or CLI test actions MUST be executed through this dispatcher.
    Enforces atomic budgets (R11), pre-dispatch kill switch verification, fresh grant re-verification (R04),
    and prevents unvetted network access.
    """

    def __init__(
        self,
        action_policy: ActionPolicy,
        allow_live: bool = False,
        mock_transport_handler: Optional[Callable[[ActionContext, SafetyDecision], Any]] = None,
        max_requests_budget: Optional[int] = None,
        live_transport: Optional[Callable[[ActionContext, SafetyDecision], Any]] = None
    ):
        self._policy = action_policy
        self._kill_switch = action_policy.kill_switch
        self._allow_live = allow_live
        self._mock_handler = mock_transport_handler
        self._live_transport = live_transport
        self._lock = threading.Lock()
        self._active_concurrency = 0

        budgets = getattr(action_policy._policy, "budgets", {}) or {}
        policy_max = budgets.get("max_requests_per_run", 50)
        # S08: Only trusted composition may lower limits, never raise policy cap
        if max_requests_budget is not None:
            self._max_requests = min(policy_max, int(max_requests_budget))
        else:
            self._max_requests = policy_max
        self._max_concurrency = budgets.get("max_concurrency", 2)
        self._dispatched_count = 0
        self._max_requests_budget = self._max_requests

    @property
    def max_requests_budget(self) -> int:
        return self._max_requests

    @property
    def action_policy(self) -> ActionPolicy:
        return self._policy

    @property
    def dispatched_count(self) -> int:
        return self._dispatched_count

    @classmethod
    def get_run_count(cls, run_id: str) -> int:
        with _SHARED_RUN_LOCK:
            return _SHARED_RUN_DISPATCH_COUNTS.get(str(run_id).strip(), 0)

    def dispatch(self, ctx: ActionContext) -> Any:
        """
        Evaluate context, verify pre-dispatch safety and kill switch, and execute transport.
        Raises DispatcherSecurityError if denied.
        """
        # 1. Evaluate policy gate
        decision = self._policy.evaluate(ctx)
        if not decision.is_allowed:
            raise DispatcherSecurityError(decision)

        # 2. Atomic budget reservation across instances bound to run_id (R11, S08)
        run_key = str(ctx.run_id or "default_run").strip()
        with _SHARED_RUN_LOCK:
            run_total = _SHARED_RUN_DISPATCH_COUNTS.get(run_key, 0)
            if run_total >= self._max_requests:
                budget_deny = SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="EXECUTION_BUDGET_EXCEEDED",
                    message=f"Dispatcher request limit exceeded for run '{run_key}' ({run_total} >= {self._max_requests}).",
                    policy_rule="P0-9_EXECUTION_BUDGET"
                )
                raise DispatcherSecurityError(budget_deny)
            _SHARED_RUN_DISPATCH_COUNTS[run_key] = run_total + 1
            self._dispatched_count = _SHARED_RUN_DISPATCH_COUNTS[run_key]

        with self._lock:
            if self._active_concurrency >= self._max_concurrency:
                conc_deny = SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="CONCURRENCY_EXCEEDED",
                    message=f"Dispatcher concurrency limit exceeded ({self._active_concurrency} >= {self._max_concurrency}).",
                    policy_rule="P0-9_EXECUTION_BUDGET"
                )
                raise DispatcherSecurityError(conc_deny)
            self._active_concurrency += 1

        try:
            # 3. Pre-dispatch fresh Kill Switch check (defense against in-flight race conditions)
            if self._kill_switch.is_active():
                abort_decision = SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="KILL_SWITCH_ACTIVE_PRE_DISPATCH",
                    message="Emergency kill switch tripped immediately prior to transport dispatch. Execution aborted.",
                    policy_rule="P0-9_KILL_SWITCH_ENFORCEMENT"
                )
                raise DispatcherSecurityError(abort_decision)

            # 4. Pre-dispatch fresh Revocation check & grant re-validation (R04)
            if ctx.approval_grant:
                if self._policy.approval_verifier.is_revoked(ctx.approval_grant.grant_id):
                    revoked_decision = SafetyDecision(
                        status=DecisionStatus.DENY,
                        reason_code="APPROVAL_REVOKED",
                        message=f"Approval grant '{ctx.approval_grant.grant_id}' was revoked prior to dispatch.",
                        policy_rule="P0-10_HUMAN_APPROVAL_GATE"
                    )
                    raise DispatcherSecurityError(revoked_decision)

                # Re-validate grant scope against active policy state
                is_valid, reason = self._policy.approval_verifier.verify_grant(
                    grant=ctx.approval_grant,
                    project_id=ctx.project_id,
                    target_env=ctx.target_env,
                    action_type=str(ctx.action_type.value),
                    target_url=ctx.target_url or "",
                    tenant_id=ctx.tenant_id or "",
                    run_id=ctx.run_id or "",
                    http_method=(ctx.http_method or "GET").upper(),
                    policy_version=self._policy._policy.version,
                    policy_hash=self._policy._policy.policy_hash
                )
                if not is_valid:
                    reval_decision = SafetyDecision(
                        status=DecisionStatus.DENY,
                        reason_code="APPROVAL_EXPIRED" if "EXPIRED" in reason else "INVALID_APPROVAL",
                        message=f"Pre-dispatch grant re-verification failed: {reason}",
                        policy_rule="P0-10_HUMAN_APPROVAL_GATE"
                    )
                    raise DispatcherSecurityError(reval_decision)

            # 5. Live network barrier (Hermetic enforcement)
            if not self._allow_live:
                if self._mock_handler:
                    return self._mock_handler(ctx, decision)
                # Default hermetic response
                return {
                    "status": "HERMETIC_MOCK_SUCCESS",
                    "action": ctx.action_type.value,
                    "target": ctx.target_url or ctx.project_id,
                    "decision_reason": decision.reason_code
                }

            # Live transport runs only after the policy ALLOW above, budget reservation and fresh checks.
            if self._live_transport is not None:
                return self._live_transport(ctx, decision)
            raise DispatcherSecurityError(SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="LIVE_TRANSPORT_NOT_CONFIGURED",
                message="Live execution requested but no live transport was composed.",
                policy_rule="P0-1_AUTHORIZED_ENV_ONLY"
            ))
        finally:
            with self._lock:
                self._active_concurrency -= 1

