"""Execution gate for gated QC runs: every check must PASS before a runner starts.

Flow: request -> environment resolution (policy config + endpoint) -> ActionPolicy (risk
classification) -> runner. Routine QC (UI/API/E2E/regression/retest, CRUD on test data) on an
owner-confirmed DEV/STAGING target runs without an ApprovalGrant; ActionPolicy asks for a grant only
for high-risk actions and denies production, unknown targets and destructive operations.

Reuses qc_harness.quality.safety.ActionPolicy (kill switch, production guard, approved_targets, endpoint
environment resolution, risk classification, ApprovalGrant verification when one is required) and adds
checks ActionPolicy does not cover: test type, declared side effects, owner-confirmed environment,
project host rules, suite location and runner availability. Nothing here adds hosts to any allowlist.
"""
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from qc_harness.paths import HOME
from qc_harness.quality.safety.gate import ActionPolicy
from qc_harness.quality.safety.models import ActionContext, ActionType, SideEffects
from qc_harness.quality.safety.policy import SafetyPolicy, load_policy
from qc_harness.state.projects import ENV_RECORD_PROJECTS, ProjectError, jira_key, pilot_root, project_roots, \
    resolve_known_project
from qc_harness.workspace import load as load_workspace

ALLOWED_TEST_TYPES = frozenset({"SMOKE", "UI", "API", "E2E", "REGRESSION", "RETEST", "CRUD", "FUNCTIONAL"})
FORBIDDEN_TEST_TYPES = frozenset({"PERFORMANCE", "LOAD", "STRESS", "SOAK", "SPIKE", "DESTRUCTIVE"})
ALLOWED_SIDE_EFFECTS = frozenset(s.value for s in SideEffects) - {SideEffects.DESTRUCTIVE.value}
# Per-project rules from the workspace profile: required host substring, permitted environments, and the
# automation root (relative to the project root) that suites are resolved inside.
_WORKSPACE = load_workspace()
PROJECT_HOST_RULES = _WORKSPACE.host_rules()
PROJECT_ALLOWED_ENVS = _WORKSPACE.allowed_envs()
AUTOMATION_DIRS = _WORKSPACE.automation_dirs()
RUNNERS = {"playwright": (".ts", ".js"), "http": (".json",)}
# API step suites authored by Pam live in Pam's own repo (source projects stay read-only).
PAM_SUITES = HOME / "qc_suites"


@dataclass
class RunRequest:
    project_id: str
    task_id: str
    environment: str
    base_url: str
    test_type: str
    suite: str                       # path relative to the project's automation dir
    side_effects: str = "UNDECLARED"  # NONE | CREATES_TEST_DATA | MODIFIES_TEST_DATA | MUTATES_SHARED_STATE | DESTRUCTIVE
    runner: str = "playwright"       # playwright (UI/E2E) | http (API steps from a JSON suite)
    # Run only the cases whose title matches, instead of the whole suite file. A targeted re-run (one
    # measurement is missing, the rest of the suite already ran) has to stay INSIDE the gate; without
    # this the only way to re-run one case was to call the runner directly, which is how a run ends up
    # unrecorded. A selected run is a SUBSET and every record says so, so it can never read as "the
    # suite passed".
    select: str = ""
    requested_by: str = ""
    approval_grant: Optional[Any] = None  # only needed when ActionPolicy classifies the run as high risk

    def public(self) -> Dict[str, Any]:
        d = asdict(self)
        d["approval_grant"] = "PRESENT" if self.approval_grant else None
        return d


@dataclass
class GateResult:
    allowed: bool
    checks: List[Dict[str, str]] = field(default_factory=list)
    project: str = ""
    suite_path: Optional[Path] = None
    automation_dir: Optional[Path] = None

    @property
    def reasons(self) -> List[str]:
        return [f"{c['check']}: {c['reason']}" for c in self.checks if c["status"] != "PASS"]


def load_environment_record(project_id: str) -> Dict[str, Any]:
    """Owner confirmation record for the projects the workspace names; other projects use policy."""
    if project_id not in ENV_RECORD_PROJECTS:
        return {}
    path = pilot_root() / project_id.lower() / "environments.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _blacklisted(policy: SafetyPolicy, host: str) -> bool:
    bl = policy.production_blacklist
    if host in tuple(bl.get("domains", ())):
        return True
    return any(re.match(p, host) for p in bl.get("regex_patterns", ()))


def _confirmation(target: Any, env_info: Dict[str, Any]) -> Optional[str]:
    """Who confirmed this environment: the policy target itself or the owner environment record."""
    if target.get("confirmed_by") and target.get("confirmed_at"):
        return f"{target['confirmed_by']} ({target['confirmed_at']}, qa-safety-policy)"
    if env_info.get("owner_confirmed") is True and env_info.get("confirmed_by") and env_info.get("confirmed_at"):
        return f"{env_info['confirmed_by']} ({env_info['confirmed_at']}, environments.json)"
    return None


def evaluate(req: RunRequest, *, policy: Optional[SafetyPolicy] = None,
             action_policy: Optional[ActionPolicy] = None,
             env_record: Optional[Dict[str, Any]] = None,
             context_path: Optional[Path] = None) -> GateResult:
    checks: List[Dict[str, str]] = []

    def add(name: str, ok: bool, reason: str) -> None:
        checks.append({"check": name, "status": "PASS" if ok else "FAIL", "reason": reason})

    # 1. Project
    try:
        project = resolve_known_project(req.project_id, context_path)
        key = jira_key(project)
        ok = req.task_id.startswith(key + "-")
        add("PROJECT", ok, project if ok else f"task {req.task_id} is not a {key} task")
    except ProjectError as exc:
        add("PROJECT", False, str(exc))
        return GateResult(False, checks)

    policy = policy or load_policy()
    env = (req.environment or "").strip().upper()
    record = env_record if env_record is not None else load_environment_record(project)
    env_info = record.get("environments", {}).get(env, {})
    target = policy.approved_targets.get(project, {}).get(env, {})
    confirmed = _confirmation(target, env_info) if target else None

    # 2. Test type
    tt = (req.test_type or "").upper()
    if tt in FORBIDDEN_TEST_TYPES:
        add("TEST_TYPE", False, f"{tt} is never run (performance/load/destructive)")
    else:
        add("TEST_TYPE", tt in ALLOWED_TEST_TYPES, tt if tt in ALLOWED_TEST_TYPES else f"{tt or 'UNSET'} not in {sorted(ALLOWED_TEST_TYPES)}")

    # 3. Side effects must be declared; DESTRUCTIVE never runs. Risk is decided by ActionPolicy (check 6).
    se = (req.side_effects or "").upper()
    add("SIDE_EFFECTS", se in ALLOWED_SIDE_EFFECTS,
        se if se in ALLOWED_SIDE_EFFECTS else f"{se or 'UNDECLARED'}: declare one of {sorted(ALLOWED_SIDE_EFFECTS)}")

    # 4. Environment (declared in policy, allowed for the project, confirmed by the owner)
    if env in ("PRODUCTION", "PROD", "LIVE"):
        add("ENVIRONMENT", False, "PRODUCTION: active testing forbidden")
    elif not target:
        add("ENVIRONMENT", False, f"{env or 'UNSET'} not in qa-safety-policy approved_targets.{project}")
    elif project in PROJECT_ALLOWED_ENVS and env not in PROJECT_ALLOWED_ENVS[project]:
        add("ENVIRONMENT", False, f"{env} not allowed by {project} project rules")
    elif not confirmed:
        add("ENVIRONMENT", False, f"{project}.{env} not confirmed by project owner (policy confirmed_by/confirmed_at "
                                  f"or environments.json: {env_info.get('status', 'NO_RECORD')})")
    else:
        add("ENVIRONMENT", True, f"{project}.{env} confirmed by {confirmed}")

    # 5. Exact host
    parsed = urlparse(req.base_url or "")
    host = (parsed.hostname or "").lower()
    rule = PROJECT_HOST_RULES.get(project, {}).get(env)
    policy_hosts = tuple(target.get("hosts", ())) if target else ()
    if parsed.scheme != "https" or not host:
        add("HOST", False, f"base_url must be an https URL with a host (got {req.base_url!r})")
    elif _blacklisted(policy, host):
        add("HOST", False, f"{host} matches production_blacklist")
    elif rule and rule not in host:
        add("HOST", False, f"{host} violates {project} rule: {env} host must contain '{rule}'")
    elif host not in policy_hosts:
        add("HOST", False, f"{host} not in qa-safety-policy approved_targets.{project}.{env}.hosts")
    elif not (target.get("confirmed_by") or host in env_info.get("confirmed_hosts", [])):
        add("HOST", False, f"{host} not in owner-confirmed hosts for {project}.{env}")
    else:
        add("HOST", True, host)

    # 6. Authorization: ActionPolicy resolves the endpoint's environment and classifies risk.
    ap = action_policy or ActionPolicy(policy)
    decision = ap.evaluate(ActionContext(
        project_id=project, target_env=env, target_url=req.base_url,
        http_method="GET",
        action_type=ActionType.HTTP_REQUEST if req.runner == "http" else ActionType.BROWSER_NAVIGATE,
        side_effects=se or None, approval_grant=req.approval_grant, run_id=req.task_id,
        client_type=req.runner))
    add("AUTHORIZATION", decision.is_allowed, f"ActionPolicy {decision.status.value}: {decision.reason_code}")

    # 7. Suite: inside the project's automation dir, present on disk, matching the runner
    suite_path = automation = None
    rel = AUTOMATION_DIRS.get(project)
    if rel:
        automation = (project_roots(context_path)[project] / rel).resolve()
    roots = [r for r in (automation, (PAM_SUITES / project.lower()).resolve() if req.runner == "http" else None) if r]
    if not roots:
        add("SUITE", False, f"no automation dir configured for {project}")
    else:
        candidates = [(r / (req.suite or "")).resolve() for r in roots]
        inside = [c for c, r in zip(candidates, roots) if req.suite and r in c.parents]
        suite_path = next((c for c in inside if c.is_file()), inside[0] if inside else None)
        where = " or ".join(str(r) for r in roots)
        if not inside:
            add("SUITE", False, f"{req.suite!r} must be a path inside {where}")
        elif not suite_path.is_file():
            add("SUITE", False, f"{req.suite} not found under {where}")
        elif not suite_path.name.endswith(RUNNERS.get(req.runner, ())):
            add("SUITE", False, f"{req.suite} is not a {req.runner} suite")
        else:
            add("SUITE", True, req.suite)

    # 8. Runner available
    if req.runner == "http":
        add("RUNNER", True, "http (built-in, every request through TrustedDispatcher)")
    elif req.runner == "playwright":
        binary = automation / "node_modules" / ".bin" / "playwright" if automation else None
        ok = bool(binary and binary.is_file())
        add("RUNNER", ok, str(binary) if ok else f"playwright not installed under {project}/{rel} (npm ci)")
    else:
        add("RUNNER", False, f"unknown runner {req.runner!r}; use one of {sorted(RUNNERS)}")

    return GateResult(all(c["status"] == "PASS" for c in checks), checks, project, suite_path, automation)
