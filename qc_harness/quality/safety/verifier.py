"""Target verifier enforcing URL, port, DNS, CIDR, and redirect boundaries."""
import ipaddress
from urllib.parse import urlparse
from typing import Dict, Any, Optional, List, Tuple
from .models import SafetyDecision, DecisionStatus, EnvironmentType
from .registry import EnvironmentRegistry
from .policy import SafetyPolicy


class TargetVerifier:
    """Verifies target URLs, schemes, ports, DNS aliases, CIDRs, and redirects before action execution."""

    def __init__(self, registry: EnvironmentRegistry, policy: SafetyPolicy):
        self._registry = registry
        self._policy = policy
        self._dangerous_ports = set(
            policy.production_blacklist.get("dangerous_ports", [22, 25, 465, 587, 3306, 5432, 1433, 6379, 27017])
        )

    def verify_url(self, url: str, project_id: str, target_env: str) -> SafetyDecision:
        """Verify that a target URL belongs to the approved project and environment."""
        if not url or not isinstance(url, str):
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="INVALID_URL",
                message="Target URL cannot be empty or invalid.",
                policy_rule="P0-4_UNKNOWN_DENIED"
            )

        try:
            parsed = urlparse(url.strip())
        except Exception as e:
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="MALFORMED_URL",
                message=f"URL parsing failed: {e}",
                policy_rule="P0-4_UNKNOWN_DENIED"
            )

        scheme = (parsed.scheme or "").lower()
        if scheme not in ("http", "https"):
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="UNSUPPORTED_SCHEME",
                message=f"Scheme '{scheme}' is forbidden. Only HTTP/HTTPS permitted.",
                policy_rule="P0-4_UNKNOWN_DENIED"
            )

        hostname = (parsed.hostname or "").lower()
        if not hostname:
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="MISSING_HOSTNAME",
                message="Target URL lacks a valid hostname.",
                policy_rule="P0-4_UNKNOWN_DENIED"
            )

        # 0. Check for embedded credentials (URL userinfo)
        if parsed.username or parsed.password:
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="CREDENTIALS_IN_URL",
                message="URLs containing embedded userinfo credentials (user:pass@) are forbidden.",
                policy_rule="P0-4_UNKNOWN_DENIED"
            )

        # 1. Check Port
        try:
            port = parsed.port
        except ValueError as e:
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="INVALID_PORT",
                message=f"Target URL has invalid non-numeric port: {e}",
                policy_rule="P0-4_UNKNOWN_DENIED"
            )

        if port is None:
            port = 443 if scheme == "https" else 80

        if port in self._dangerous_ports:
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="DANGEROUS_PORT_BLOCKED",
                message=f"Port {port} is classified as dangerous/production-adjacent.",
                policy_rule="P0-2_PRODUCTION_GUARD"
            )

        # 2. Check if Production Blacklist Matches Hostname
        if self._registry.is_production(hostname):
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="PRODUCTION_ENVIRONMENT",
                message=f"Hostname '{hostname}' matches Production blacklist. ALL TESTING FORBIDDEN.",
                policy_rule="P0-2_PRODUCTION_GUARD"
            )

        # 3. Retrieve Target Environment Profile
        target_cfg = self._registry.get_target_config(project_id, target_env)
        if not target_cfg:
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="UNAPPROVED_PROJECT_OR_ENV",
                message=f"No approved configuration found for project '{project_id}' in env '{target_env}'.",
                policy_rule="P0-1_AUTHORIZED_ENV_ONLY"
            )

        # 4. Check Allowed Hosts (Exact match or Host:Port)
        host_with_port = f"{hostname}:{port}" if parsed.port else hostname
        approved_hosts = [h.lower() for h in target_cfg.get("hosts", [])]

        if hostname not in approved_hosts and host_with_port not in approved_hosts:
            # Check if this is a deceptive/fake staging hostname
            if any(k in hostname for k in ("stg", "staging", "dev", "test", "sit")):
                return SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="FAKE_STAGING_HOSTNAME",
                    message=f"Hostname '{hostname}' contains staging keywords but is NOT in administrator allowlist.",
                    policy_rule="P0-4_UNKNOWN_DENIED"
                )
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="UNKNOWN_ENVIRONMENT",
                message=f"Hostname '{hostname}' is not authorized for {project_id}/{target_env}.",
                policy_rule="P0-4_UNKNOWN_DENIED"
            )

        # 5. Check Allowed Schemes and Ports for this target
        allowed_schemes = [s.lower() for s in target_cfg.get("schemes", ["https"])]
        if scheme not in allowed_schemes:
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="SCHEME_NOT_ALLOWED",
                message=f"Scheme '{scheme}' not permitted for target {project_id}/{target_env}.",
                policy_rule="P0-1_AUTHORIZED_ENV_ONLY"
            )

        allowed_ports = target_cfg.get("ports", [443, 80])
        if port not in allowed_ports:
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="PORT_NOT_ALLOWED",
                message=f"Port {port} not permitted for target {project_id}/{target_env}.",
                policy_rule="P0-1_AUTHORIZED_ENV_ONLY"
            )

        return SafetyDecision(
            status=DecisionStatus.ALLOW,
            reason_code="TARGET_VERIFIED",
            message=f"Target {url} verified successfully for {project_id}/{target_env}.",
            policy_rule="P0-1_AUTHORIZED_ENV_ONLY",
            metadata={"hostname": hostname, "port": port, "scheme": scheme}
        )

    def verify_redirect(self, source_url: str, redirect_url: str, project_id: str, target_env: str) -> SafetyDecision:
        """Verify that an HTTP redirect chain does not redirect to Production or unapproved hosts."""
        dest_decision = self.verify_url(redirect_url, project_id, target_env)
        if not dest_decision.is_allowed:
            if dest_decision.reason_code == "PRODUCTION_ENVIRONMENT":
                return SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="REDIRECT_TO_PRODUCTION",
                    message=f"Redirect from '{source_url}' to '{redirect_url}' targets PRODUCTION. HARD BLOCK.",
                    policy_rule="P0-2_PRODUCTION_GUARD"
                )
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="UNAPPROVED_REDIRECT_TARGET",
                message=f"Redirect destination '{redirect_url}' is not approved: {dest_decision.message}",
                policy_rule="P0-4_UNKNOWN_DENIED"
            )
        return dest_decision

    def verify_dns_alias(
        self,
        hostname: str,
        resolved_cnames: Optional[List[str]] = None,
        resolved_ips: Optional[List[str]] = None
    ) -> SafetyDecision:
        """
        Verify that DNS aliases, CNAMEs, and resolved IPs do not point to Production.
        Fails closed on missing or empty DNS resolution evidence.
        Uses ipaddress CIDR subnet matching.
        """
        cnames = resolved_cnames or []
        ips = resolved_ips or []

        if not cnames and not ips:
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="NO_DNS_EVIDENCE",
                message=f"No DNS resolution evidence (CNAME or IP) provided for '{hostname}'. Failing closed.",
                policy_rule="P0-4_UNKNOWN_DENIED"
            )

        # 1. Check CNAMEs
        for cname in cnames:
            clean_cname = cname.strip().lower()
            if self._registry.is_production(clean_cname):
                return SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="DNS_ALIAS_TO_PRODUCTION",
                    message=f"Hostname '{hostname}' resolves via CNAME '{clean_cname}' to PRODUCTION.",
                    policy_rule="P0-4_UNKNOWN_DENIED"
                )

        # 2. Check Resolved IPs against Production IP ranges and CIDRs
        prod_ip_ranges = list(self._policy.production_blacklist.get("ip_ranges", []))
        # Build list of ip_network objects
        parsed_networks = []
        for net_str in prod_ip_ranges:
            try:
                parsed_networks.append(ipaddress.ip_network(str(net_str).strip(), strict=False))
            except ValueError:
                pass

        for ip_str in ips:
            clean_ip = str(ip_str).strip()
            try:
                ip_obj = ipaddress.ip_address(clean_ip)
            except ValueError:
                return SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="INVALID_RESOLVED_IP",
                    message=f"Resolved IP '{clean_ip}' is not a valid IPv4 or IPv6 address.",
                    policy_rule="P0-4_UNKNOWN_DENIED"
                )

            # Check CIDR containment
            for network in parsed_networks:
                if ip_obj in network:
                    return SafetyDecision(
                        status=DecisionStatus.DENY,
                        reason_code="DNS_RESOLVES_TO_PRODUCTION_IP",
                        message=f"Hostname '{hostname}' resolves to IP '{clean_ip}' within production range '{network}'.",
                        policy_rule="P0-4_UNKNOWN_DENIED"
                    )

            # Check exact string match as well
            if clean_ip in prod_ip_ranges:
                return SafetyDecision(
                    status=DecisionStatus.DENY,
                    reason_code="DNS_RESOLVES_TO_PRODUCTION_IP",
                    message=f"Hostname '{hostname}' resolves to Production IP '{clean_ip}'.",
                    policy_rule="P0-4_UNKNOWN_DENIED"
                )

        # 3. Check Hostname Approval Status (Unknown hostnames fail closed)
        env_type = self._registry.classify_hostname(hostname)
        if env_type == EnvironmentType.PRODUCTION:
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="PRODUCTION_ENVIRONMENT",
                message=f"Hostname '{hostname}' matches Production blacklist. ALL TESTING FORBIDDEN.",
                policy_rule="P0-2_PRODUCTION_GUARD"
            )
        if env_type == EnvironmentType.UNKNOWN:
            return SafetyDecision(
                status=DecisionStatus.DENY,
                reason_code="UNKNOWN_ENVIRONMENT",
                message=f"Hostname '{hostname}' is not in approved targets. Failing closed.",
                policy_rule="P0-4_UNKNOWN_DENIED"
            )

        return SafetyDecision(
            status=DecisionStatus.ALLOW,
            reason_code="DNS_VERIFIED",
            message=f"DNS resolution for '{hostname}' verified safe.",
            policy_rule="P0-1_AUTHORIZED_ENV_ONLY"
        )
