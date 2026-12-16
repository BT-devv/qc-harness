"""Dependency boundary and shared resource isolation checker."""
import re
from typing import Dict, Any, Optional
import urllib.parse
from .models import SafetyDecision, DecisionStatus
from .policy import SafetyPolicy


class DependencyBoundaryCheck:
    """Verifies that DEV/STAGING environments do not share hazardous Production resources."""

    def __init__(self, policy: SafetyPolicy):
        self._policy = policy
        self._prod_blacklist = policy.production_blacklist
        self._compiled_regexes = [
            re.compile(p, re.IGNORECASE) for p in self._prod_blacklist.get("regex_patterns", [])
        ]
        # Collect approved hostnames from approved targets
        self._approved_hosts = set()
        for project, envs in policy.approved_targets.items():
            for env, cfg in envs.items():
                for h in cfg.get("hosts", []):
                    self._approved_hosts.add(str(h).lower())

    def _extract_db_host(self, conn_str: str) -> Optional[str]:
        """Extract database hostname from connection string or URL."""
        # Try URI parsing (postgres://, mysql://, etc.)
        if "://" in conn_str:
            try:
                parsed = urllib.parse.urlparse(conn_str)
                if parsed.hostname:
                    return parsed.hostname.lower()
            except Exception:
                pass

        # Try key-value format (Server=...; Host=...; Data Source=...)
        m = re.search(r"(?:server|host|data source)\s*=\s*([^;,\s]+)", conn_str, re.IGNORECASE)
        if m:
            return m.group(1).lower().strip()

        return None

    def verify_database_boundary(self, connection_string: Optional[str]) -> SafetyDecision:
        """Verify that a database connection string does not point to Production or unknown databases."""
        if not connection_string:
            return SafetyDecision(
                status=DecisionStatus.ALLOW,
                reason_code="NO_DB_CONNECTION",
                message="No direct database connection string supplied.",
                policy_rule="P0-4_BOUNDARY_ISOLATION"
            )

        clean_conn = connection_string.strip()
        conn_lower = clean_conn.lower()

        # 1. Check production domain blacklist
        for prod_domain in self._prod_blacklist.get("domains", []):
            if prod_domain.lower() in conn_lower:
                return SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="SHARED_PROD_DATABASE",
                    message=f"Database connection string references Production domain '{prod_domain}'.",
                    policy_rule="P0-4_BOUNDARY_ISOLATION"
                )

        # 2. Check production regex patterns
        for pattern in self._compiled_regexes:
            if pattern.search(conn_lower):
                return SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="SHARED_PROD_DATABASE",
                    message="Database connection string matches Production regex pattern.",
                    policy_rule="P0-4_BOUNDARY_ISOLATION"
                )

        # 3. Check production indicators
        prod_indicators = [
            r"(server|host|data source)\s*=\s*[^;]*(prod|production)",
            r"(database|dbname|initial catalog)\s*=\s*[^;]*(prod|production)",
            r"(user|uid|username)\s*=\s*[^;]*(prod|production)",
            r"prod-db",
            r"production-db",
            r"-prod\.",
            r"\.prod\.",
            r"[a-z0-9]_prod\b",
        ]
        for indicator in prod_indicators:
            if re.search(indicator, conn_lower):
                return SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="SHARED_PROD_DATABASE",
                    message=f"Database connection string references Production indicator '{indicator}'.",
                    policy_rule="P0-4_BOUNDARY_ISOLATION"
                )

        # 4. Strict isolation: Verify that database target is an approved test target or verified local mock
        if conn_lower in (":memory:", "file::memory:", "sqlite:///:memory:"):
            return SafetyDecision(
                status=DecisionStatus.ALLOW,
                reason_code="DATABASE_BOUNDARY_SAFE",
                message="In-memory SQLite database verified safe.",
                policy_rule="P0-4_BOUNDARY_ISOLATION"
            )

        db_host = self._extract_db_host(clean_conn)
        if db_host:
            is_local = db_host in ("localhost", "127.0.0.1", "::1", "mock", "sandbox", "fake")
            is_approved = db_host in self._approved_hosts
            if not is_local and not is_approved:
                return SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="UNKNOWN_DATABASE_TARGET",
                    message=f"Database host '{db_host}' is not in approved targets or local sandbox. Failing closed.",
                    policy_rule="P0-4_BOUNDARY_ISOLATION",
                    metadata={"host": db_host}
                )
        else:
            # S07: Must parse to valid host in approved test hosts or valid local SQLite file
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="UNKNOWN_DATABASE_TARGET",
                message="Database connection string cannot be resolved to an approved test target.",
                policy_rule="P0-4_BOUNDARY_ISOLATION"
            )

        return SafetyDecision(
            status=DecisionStatus.ALLOW,
            reason_code="DATABASE_BOUNDARY_SAFE",
            message="Database connection string verified isolated from Production.",
            policy_rule="P0-4_BOUNDARY_ISOLATION"
        )

    def verify_dependencies(self, dependencies: Optional[Dict[str, Any]]) -> SafetyDecision:
        """
        Verify downstream services: outbound email, SMS, payments, object storage, databases, and message queues.
        DEV/STAGING using production or unverified outbound channels must be BLOCKED.
        Missing inventory (None) must not imply safety (S07).
        """
        if dependencies is None:
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="MISSING_DEPENDENCY_INVENTORY",
                message="Missing dependency inventory. Explicit inventory declaration required.",
                policy_rule="P0-4_BOUNDARY_ISOLATION"
            )

        if len(dependencies) == 0:
            return SafetyDecision(
                status=DecisionStatus.ALLOW,
                reason_code="NO_HAZARDOUS_DEPENDENCIES",
                message="No hazardous external downstream dependencies declared.",
                policy_rule="P0-4_BOUNDARY_ISOLATION"
            )

        for key, val in dependencies.items():
            key_clean = str(key).strip()
            val_clean = str(val).strip()
            val_lower = val_clean.lower()

            # 1. Hard deny on production targets
            is_prod_target = any(
                p in val_lower for p in ("prod", "production", "live", "real", "vnpay.vn", "stripe.com/live")
            )
            for prod_domain in self._prod_blacklist.get("domains", []):
                if prod_domain.lower() in val_lower:
                    is_prod_target = True

            if is_prod_target:
                return SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="SHARED_PROD_DEPENDENCY",
                    message=f"Downstream dependency '{key_clean}' points to PRODUCTION service '{val_clean}'.",
                    policy_rule="P0-4_BOUNDARY_ISOLATION",
                    metadata={"dependency": key_clean, "target": val_clean}
                )

            # 2. Verify target identity (strictly on hostname/origin, NEVER on URL query string or substring '.sandbox')
            is_verified = False

            if "://" in val_clean:
                try:
                    parsed = urllib.parse.urlparse(val_clean)
                    host = (parsed.hostname or "").lower()
                    if host in ("localhost", "127.0.0.1", "::1"):
                        is_verified = True
                    elif host in self._approved_hosts:
                        is_verified = True
                except Exception:
                    pass
            else:
                # Plain token check (must match whole token from approved hosts or memory)
                if val_lower in (":memory:", "localhost", "127.0.0.1"):
                    is_verified = True
                elif val_lower in self._approved_hosts:
                    is_verified = True

            if not is_verified:
                return SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="UNVERIFIED_DEPENDENCY",
                    message=f"Downstream dependency '{key_clean}' points to unverified target '{val_clean}'. "
                            f"Must be an explicitly verified test sandbox or mock.",
                    policy_rule="P0-4_BOUNDARY_ISOLATION",
                    metadata={"dependency": key_clean, "target": val_clean}
                )

        return SafetyDecision(
            status=DecisionStatus.ALLOW,
            reason_code="DEPENDENCY_BOUNDARY_SAFE",
            message="Downstream dependencies verified safe and decoupled from Production.",
            policy_rule="P0-4_BOUNDARY_ISOLATION"
        )

