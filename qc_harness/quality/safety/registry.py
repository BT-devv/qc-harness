"""Environment and target registry for PAM Quality Domain."""
import re
from typing import Dict, Any, Optional, Tuple
from .models import EnvironmentType
from .policy import SafetyPolicy


class EnvironmentRegistry:
    """Registry maintaining approved environment profiles and production detection patterns."""

    def __init__(self, policy: SafetyPolicy):
        self._policy = policy
        self._blacklist = policy.production_blacklist
        self._targets = policy.approved_targets
        self._compiled_regexes = [
            re.compile(p, re.IGNORECASE) for p in self._blacklist.get("regex_patterns", [])
        ]

    def classify_hostname(self, hostname: str) -> EnvironmentType:
        """Classify a given hostname into DEV, STAGING, PRODUCTION, or UNKNOWN."""
        clean_host = hostname.strip().lower()
        if not clean_host:
            return EnvironmentType.UNKNOWN

        # 1. Immediate check against production blacklist domains
        for prod_domain in self._blacklist.get("domains", []):
            if clean_host == prod_domain.lower() or clean_host.endswith("." + prod_domain.lower()):
                return EnvironmentType.PRODUCTION

        # 2. Check against compiled production regexes
        for pattern in self._compiled_regexes:
            if pattern.search(clean_host):
                return EnvironmentType.PRODUCTION

        # 3. Check approved targets
        for project_id, envs in self._targets.items():
            for env_name, config in envs.items():
                approved_hosts = [h.lower() for h in config.get("hosts", [])]
                if clean_host in approved_hosts:
                    return EnvironmentType(env_name) if env_name in ("DEV", "STAGING") else EnvironmentType.UNKNOWN

        # 4. Unknown environment by default
        return EnvironmentType.UNKNOWN

    def resolve_environment(self, project_id: str, hostname: str, port: Optional[int] = None) -> EnvironmentType:
        """Resolve the environment a host actually belongs to within one project's approved targets.

        PRODUCTION if the host matches the blacklist; UNKNOWN if it is not listed for the project
        or is listed under more than one environment (ambiguous).
        """
        clean_host = (hostname or "").strip().lower()
        if not clean_host:
            return EnvironmentType.UNKNOWN
        if self.is_production(clean_host):
            return EnvironmentType.PRODUCTION
        candidates = {clean_host, f"{clean_host}:{port}"} if port else {clean_host}
        matches = {
            env_name.upper()
            for env_name, config in self._targets.get(project_id.strip().upper(), {}).items()
            if candidates & {h.lower() for h in config.get("hosts", [])}
        }
        if len(matches) != 1:
            return EnvironmentType.UNKNOWN
        env = matches.pop()
        return EnvironmentType(env) if env in ("DEV", "STAGING") else EnvironmentType.UNKNOWN

    def get_target_config(self, project_id: str, target_env: str) -> Optional[Dict[str, Any]]:
        """Retrieve approved target config for given project and environment."""
        p_clean = project_id.strip().upper()
        e_clean = target_env.strip().upper()
        return self._targets.get(p_clean, {}).get(e_clean)

    def is_production(self, hostname: str) -> bool:
        """Return True if hostname matches any production signature."""
        return self.classify_hostname(hostname) == EnvironmentType.PRODUCTION
