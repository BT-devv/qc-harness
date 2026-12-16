"""Project resolution and pilot storage location for cross-agent task state.

Projects, aliases and which of them keep task state come from the workspace profile. Source projects stay
read-only; pilot state lives in the deployment's runtime: .pam/pilots/<project>/ (gitignored).
"""
import json
import os
from pathlib import Path
from typing import Dict, Optional

from qc_harness.paths import HOME
from qc_harness.workspace import load as load_workspace

PAM_ROOT = HOME
CONTEXT_CONFIG = PAM_ROOT / "config" / "context.json"
PROJECT_SOURCES = PAM_ROOT / "config" / "project-sources.yaml"
PILOT_PROJECTS = load_workspace().task_state_projects()
ENV_RECORD_PROJECTS = load_workspace().env_record_projects()

# Routing aliases only (docs/qc-v3/ARCHITECTURE.md); an alias is never a new project.
ALIASES = load_workspace().aliases()


class ProjectError(ValueError):
    """Unknown project, a project outside the pilot, or data that crosses project scope."""


def _load_context(path: Optional[Path] = None) -> Dict:
    return json.loads(Path(path or CONTEXT_CONFIG).read_text(encoding="utf-8"))


def resolve_project(name: str, context_path: Optional[Path] = None) -> str:
    """Return the canonical project ID; raise for unknown names or projects outside the pilot."""
    key = (name or "").strip().upper()
    canonical = ALIASES.get(key, key)
    projects = _load_context(context_path).get("projects", {})
    if canonical not in projects:
        raise ProjectError(f"UNKNOWN_PROJECT: {name!r}")
    if canonical not in PILOT_PROJECTS:
        raise ProjectError(f"PROJECT_NOT_IN_PILOT: {canonical}")
    return canonical


def resolve_known_project(name: str, context_path: Optional[Path] = None) -> str:
    """Return the canonical project ID for any configured project (not limited to the task-state pilot)."""
    key = (name or "").strip().upper()
    canonical = ALIASES.get(key, key)
    if canonical not in _load_context(context_path).get("projects", {}):
        raise ProjectError(f"UNKNOWN_PROJECT: {name!r}")
    return canonical


def jira_key(project_id: str) -> str:
    """Jira project key from config/project-sources.yaml ."""
    workspace = load_workspace()
    declared = (workspace.source_projects.get(project_id) or {}).get("jira_key")
    return str(declared or workspace.projects.get(project_id, {}).get("jira_key") or project_id)


def workspace_root(context_path: Optional[Path] = None) -> Path:
    return Path(_load_context(context_path)["workspace"])


def project_roots(context_path: Optional[Path] = None) -> Dict[str, Path]:
    ctx = _load_context(context_path)
    ws = Path(ctx["workspace"])
    return {pid: ws / p["root"] for pid, p in ctx.get("projects", {}).items()}


def pilot_root() -> Path:
    return Path(os.environ.get("PAM_PILOT_ROOT") or (PAM_ROOT / ".pam" / "pilots"))


def runs_store(project_id: str) -> Path:
    """Run records for gated test execution; any configured project, same root as the pilot store."""
    if project_id not in set(ALIASES.values()):
        raise ProjectError(f"UNKNOWN_PROJECT: {project_id!r}")
    return pilot_root() / project_id.lower() / "runs"


def project_store(project_id: str) -> Path:
    if project_id not in PILOT_PROJECTS:
        raise ProjectError(f"PROJECT_NOT_IN_PILOT: {project_id}")
    return pilot_root() / project_id.lower()
