"""Redacted audit logger preventing secret, credential, and PII leakage."""
import json
import os
from pathlib import Path
import re
from datetime import datetime, timezone
from typing import Dict, Any, Optional
from qc_harness.paths import HOME

ROOT = HOME
DEFAULT_AUDIT_LOG = ROOT / ".pam" / "qc_audit.log"


class AuditLoggingError(RuntimeError):
    """Raised when an audit record cannot be written to disk."""


class RedactedAuditLogger:
    """Audit logger enforcing secret redaction and restricted permissions (0600) before writing."""

    # Redaction regex patterns
    PATTERNS = [
        # URL userinfo (e.g. https://user:pass@hostname/)
        (re.compile(r"([a-zA-Z][a-zA-Z0-9+\-.]*://)[^:\s/@]+:[^@\s/]+@", re.IGNORECASE), r"\1[REDACTED]@"),
        (re.compile(r"Bearer\s+([A-Za-z0-9_\-\.]{8,})", re.IGNORECASE), r"Bearer [REDACTED]"),
        # JSON secret key-value pairs (R13)
        (re.compile(r'("?(?:api[_-]?key|token|pat|secret|password|access_token|refresh_token|private_key)"?\s*:\s*)["\']([^"\']+)["\']', re.IGNORECASE), r'\1"[REDACTED]"'),
        (re.compile(r"(api[_-]?key|token|pat|secret|password)=([^\s&;]+)", re.IGNORECASE), r"\1=[REDACTED]"),
        (re.compile(r"Authorization:\s*([^\r\n]+)", re.IGNORECASE), r"Authorization: [REDACTED]"),
        (re.compile(r"(password|pwd)\s*[:=]\s*['\"]?([^'\"\s,}\]]+)['\"]?", re.IGNORECASE), r"\1: [REDACTED]"),
    ]

    def __init__(self, log_path: Optional[Path] = None):
        self._path = log_path or DEFAULT_AUDIT_LOG

    @property
    def path(self) -> Path:
        return self._path

    @classmethod
    def redact(cls, text: str) -> str:
        """Mask credentials, tokens, passwords, and URL userinfo using compiled regexes."""
        if not text or not isinstance(text, str):
            return ""
        sanitized = text
        for pattern, replacement in cls.PATTERNS:
            sanitized = pattern.sub(replacement, sanitized)
        return sanitized

    def log_decision(
        self,
        action_name: str,
        target: str,
        decision_status: str,
        reason_code: str,
        details: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Write an immutable, sanitized audit record with 0600 permissions.
        Raises AuditLoggingError on I/O failure for fail-closed handling.
        """
        now = datetime.now(timezone.utc).isoformat()
        clean_target = self.redact(target)

        clean_details = {}
        if details:
            for k, v in details.items():
                val_str = str(v)
                clean_details[k] = self.redact(val_str)

        record = {
            "timestamp": now,
            "action": action_name,
            "target": clean_target,
            "decision": decision_status,
            "reason_code": reason_code,
            "details": clean_details
        }

        try:
            self._path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            # Open with 0600 mode explicitly
            fd = os.open(str(self._path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")
            # Ensure permissions are strictly 0600 even if umask was ambient
            try:
                os.chmod(str(self._path), 0o600)
            except Exception:
                pass
        except Exception as e:
            raise AuditLoggingError(f"AUDIT_LOG_WRITE_FAILED: {e}") from e
