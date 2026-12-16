"""Emergency Kill Switch mechanism for halting Autonomous QC actions immediately."""
import hmac
import os
from pathlib import Path
from typing import Optional
from .models import SafetyDecision, DecisionStatus
from .policy import SafetyPolicy

class KillSwitch:
    """
    Emergency kill switch for Autonomous QC execution.
    Can be tripped via file flag (.pam/qc_killswitch) or programmatic invocation.
    Does NOT affect or stop Google Chat sync or Personal Task Hub.
    Resetting requires an authenticated operator key. No public default key exists.
    """

    def __init__(
        self,
        policy: SafetyPolicy,
        custom_path: Optional[Path] = None,
        operator_key: Optional[str] = None
    ):
        self._policy = policy
        self._path = custom_path or policy.kill_switch_path
        self._operator_key = operator_key or os.environ.get("PAM_QC_OPERATOR_KEY")
        self._memory_override = False

    @property
    def path(self) -> Path:
        return self._path

    def is_active(self) -> bool:
        """Check if kill switch is tripped either in memory or on the filesystem."""
        if self._memory_override:
            return True
        try:
            return self._path.exists()
        except Exception:
            # If filesystem is unreachable or errored, fail-closed
            return True

    def trip(self, reason: str = "Emergency manual abort") -> None:
        """Trip the kill switch programmatically and write the flag file."""
        self._memory_override = True
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_text(f"TRIPPED: {reason}\n", encoding="utf-8")
        except Exception:
            pass

    def reset(self, operator_key: Optional[str] = None) -> None:
        """
        Reset the kill switch. Requires valid configured operator key to prevent unauthorized clearance.
        """
        if not self._operator_key:
            raise PermissionError("UNAUTHORIZED_RESET: No operator key is configured for emergency kill switch reset.")

        if not operator_key or not hmac.compare_digest(operator_key, self._operator_key):
            raise PermissionError("UNAUTHORIZED_RESET: Valid operator key required to reset emergency kill switch.")

        self._memory_override = False
        try:
            if self._path.exists():
                self._path.unlink()
        except Exception:
            pass

    def evaluate(self) -> SafetyDecision:
        """Return a SafetyDecision reflecting the current kill switch state."""
        if self.is_active():
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="KILL_SWITCH_ACTIVE",
                message="Emergency QC Kill Switch is ACTIVE. All test operations halted.",
                policy_rule="P0-9_KILL_SWITCH_ENFORCEMENT"
            )
        return SafetyDecision(
            status=DecisionStatus.ALLOW,
            reason_code="KILL_SWITCH_INACTIVE",
            message="Kill switch is clear.",
            policy_rule="P0-9_KILL_SWITCH_ENFORCEMENT"
        )
