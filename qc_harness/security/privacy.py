"""Privacy validation and sensitive information sanitizer for Google Chat notifications."""
import re
from typing import List, Optional, Tuple

from qc_harness.workspace import load as load_workspace

# Patterns for credentials and secrets
SECRET_PATTERNS = [
    (re.compile(r"(?i)(bearer\s+)([a-zA-Z0-9_\-\./+=]{20,})"), r"\1[REDACTED_TOKEN]"),
    (re.compile(r"(?i)(pat\s*[:=]\s*)([a-zA-Z0-9_\-\./+=]{20,})"), r"\1[REDACTED_PAT]"),
    (re.compile(r"(?i)(api[_-]?key\s*[:=]\s*)([a-zA-Z0-9_\-]{16,})"), r"\1[REDACTED_API_KEY]"),
    (re.compile(r"(?i)(password\s*[:=]\s*)([^\s]{4,})"), r"\1[REDACTED_PASSWORD]"),
    (re.compile(r"(?i)(secret\s*[:=]\s*)([a-zA-Z0-9_\-]{16,})"), r"\1[REDACTED_SECRET]"),
    (re.compile(r"AIza[0-9A-Za-z-_]{35}"), "[REDACTED_GCP_KEY]"),
]

# Sensitive employee or financial terms that should not be reposted from private chats
SENSITIVE_FINANCIAL_PATTERNS = [
    re.compile(r"(?i)(bảng lương|lương tháng|sổ tiết kiệm|số tài khoản|stk:\s*\d+|cmnd|cccd)"),
]


class PrivacyValidator:
    """Enforces destination boundaries, sanitizes credentials, and prevents DM privacy leaks."""

    def __init__(self, allowed_destination: Optional[str] = None):
        self.allowed_destination = (allowed_destination if allowed_destination is not None else
                                    load_workspace().integrations.get("google_chat", {}).get("notify_space", ""))

    def validate_destination(self, destination: str) -> Tuple[bool, str]:
        """Verify that destination is strictly the approved space."""
        if destination != self.allowed_destination:
            return False, f"BLOCKED: Kênh nhận '{destination}' không phải là TB's Space ({self.allowed_destination}) được phê duyệt."
        return True, "Destination approved."

    def sanitize_text(self, text: str) -> str:
        """Strip any credentials, tokens, or private secrets from text."""
        sanitized = text
        for pattern, replacement in SECRET_PATTERNS:
            sanitized = pattern.sub(replacement, sanitized)
        return sanitized

    def evaluate_item_privacy(self, space_id: str, text: str) -> Tuple[bool, str, str]:
        """
        Evaluate an update item before including in digest.
        Returns: (is_permitted, sanitized_text, reason)
        """
        # 1. Sanitize any secrets
        sanitized = self.sanitize_text(text)

        # 2. Check if source is a 1:1 Direct Message (IDs typically end with AAAAE)
        is_dm = "AAAAE" in space_id or space_id.startswith("spaces/dm_")

        if is_dm:
            # Check for sensitive financial or salary data
            for pat in SENSITIVE_FINANCIAL_PATTERNS:
                if pat.search(sanitized):
                    return False, "", "BLOCKED_PII: Tin nhắn từ DM chứa thông tin lương/tài chính cá nhân nhạy cảm."

        return True, sanitized, "OK"
