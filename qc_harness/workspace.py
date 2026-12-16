"""The active deployment's profile: which organisation and projects this Pam serves.

Everything organisation-specific (projects, aliases, people, Chat spaces, hosts, secret location) lives in
<QC_HARNESS_HOME>/config/workspace.json, merged with the project registry in config/project-sources.yaml. Pam
Core holds no such data. A missing profile is an empty workspace: nothing is configured or allowed.
"""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Optional, Tuple

from qc_harness import paths

DEFAULT_SECRET_DIR = "~/.qc-harness-secrets"
GENERAL = "GENERAL"


class WorkspaceError(RuntimeError):
    """Malformed workspace profile."""


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise WorkspaceError(f"WORKSPACE_PROFILE_UNREADABLE: {path}: {type(exc).__name__}") from None


def _read_sources(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {}
    from qc_harness.quality.safety.policy import parse_simple_yaml
    return parse_simple_yaml(path.read_text(encoding="utf-8")).get("projects", {}) or {}


@dataclass(frozen=True)
class Workspace:
    workspace_id: str
    display_name: str
    secret_dir: str
    internal_domains: Tuple[str, ...]
    reviewers: Tuple[str, ...]
    default_user: str
    integrations: Dict[str, Any]
    projects: Dict[str, Dict[str, Any]]
    people: Dict[str, Dict[str, Any]]
    member_aliases: Dict[str, List[str]]
    multi_project_spaces: Dict[str, List[str]]
    extra_jira_prefixes: Tuple[str, ...] = ()
    derived_spec_paths: Tuple[str, ...] = ()
    source_projects: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    # ---------- projects ----------
    def project_ids(self) -> FrozenSet[str]:
        return frozenset(self.projects)

    def aliases(self) -> Dict[str, str]:
        table = {}
        for pid, spec in self.projects.items():
            table[pid] = pid
            for alias in spec.get("aliases", ()):
                table[alias.upper()] = pid
        return table

    def resolve(self, name: str) -> Optional[str]:
        return self.aliases().get((name or "").strip().upper())

    def task_state_projects(self) -> FrozenSet[str]:
        return frozenset(p for p, s in self.projects.items() if s.get("task_state"))

    def env_record_projects(self) -> FrozenSet[str]:
        return frozenset(p for p, s in self.projects.items() if s.get("owner_env_record"))

    def host_rules(self) -> Dict[str, Dict[str, str]]:
        return {p: dict(s["host_rules"]) for p, s in self.projects.items() if s.get("host_rules")}

    def allowed_envs(self) -> Dict[str, set]:
        return {p: set(s["allowed_envs"]) for p, s in self.projects.items() if s.get("allowed_envs")}

    def automation_dirs(self) -> Dict[str, str]:
        return {p: s["automation_dir"] for p, s in self.projects.items() if s.get("automation_dir")}

    def extra_source_patterns(self) -> Dict[str, Tuple[str, ...]]:
        return {p: tuple(s["extra_source_patterns"]) for p, s in self.projects.items()
                if s.get("extra_source_patterns")}

    def text_patterns(self) -> List[Tuple[str, "re.Pattern"]]:
        return [(p, re.compile(rx, re.IGNORECASE)) for p, s in self.projects.items()
                for rx in s.get("text_patterns", ())]

    # ---------- Chat spaces ----------
    def space_projects(self) -> Dict[str, str]:
        """Every known space -> project. A project-specific mapping wins over GENERAL."""
        table = {}
        for pid, spec in self.source_projects.items():
            if pid == GENERAL:
                for space in spec.get("spaces") or ():
                    table[space] = GENERAL
        for pid, spec in self.projects.items():
            if pid != GENERAL:
                for space in spec.get("spaces", ()):
                    table[space] = pid
        return table

    def project_for_space(self, space_id: str) -> str:
        lowered = (space_id or "").lower()
        for space, pid in self.space_projects().items():
            if space.split("/")[-1].lower() in lowered:
                return pid
        return GENERAL

    # ---------- Jira ----------
    def jira_domain(self) -> str:
        return str(self.integrations.get("jira", {}).get("domain", "")).rstrip("/")

    def jira_prefixes(self) -> FrozenSet[str]:
        keys = {s.get("jira_key") for s in self.projects.values() if s.get("jira_key")}
        return frozenset(keys | set(self.extra_jira_prefixes))

    def secret_path(self) -> Path:
        return Path(self.secret_dir).expanduser()

    def identifiers(self) -> FrozenSet[str]:
        """Strings that mark content as belonging to this organisation; they may not reach a portable pack."""
        names = {self.workspace_id, self.display_name, *self.internal_domains}
        for pid, spec in self.projects.items():
            names.update([pid, *spec.get("aliases", ()), spec.get("display_name", ""), spec.get("jira_key") or ""])
        for info in self.people.values():
            names.update([info.get("name", ""), info.get("email", "")])
        for aliases in self.member_aliases.values():
            names.update(a for a in aliases if len(a) > 4)
        if self.jira_domain():
            names.add(self.jira_domain().split("://")[-1])
        return frozenset(n for n in names if n and len(n) > 2)


def _project_table(profile: Dict[str, Any], context: Dict[str, Any], sources: Dict[str, Any]) -> Dict[str, Dict]:
    declared = profile.get("projects", {})
    table = {}
    for pid in {*context.get("projects", {}), *declared, *(p for p in sources if p != GENERAL)}:
        spec = dict(declared.get(pid, {}))
        source = sources.get(pid) or {}
        if source.get("name") and not spec.get("display_name"):
            spec["display_name"] = source["name"]
        if source.get("jira_key") and not spec.get("jira_key"):
            spec["jira_key"] = source["jira_key"]
        spec["spaces"] = sorted({*spec.get("spaces", ()), *(source.get("spaces") or ())})
        spec["doc_root"] = spec.get("doc_root") or context.get("projects", {}).get(pid, {}).get("root") \
            or source.get("approved_root")
        table[pid] = spec
    return table


_CACHE: Dict[Tuple[str, Tuple[int, ...]], Workspace] = {}


def load(config_dir: Optional[Path] = None) -> Workspace:
    base = Path(config_dir or paths.config_dir())
    files = (base / "workspace.json", base / "context.json", base / "project-sources.yaml")
    stamp = tuple(f.stat().st_mtime_ns if f.is_file() else 0 for f in files)
    key = (str(base), stamp)
    if key in _CACHE:
        return _CACHE[key]
    profile, context = _read_json(files[0]), _read_json(files[1])
    sources = _read_sources(files[2])
    if profile.get("schema_version", 1) != 1:
        raise WorkspaceError(f"WORKSPACE_SCHEMA_UNSUPPORTED: {profile.get('schema_version')}")
    workspace = Workspace(
        workspace_id=profile.get("workspace_id", "unconfigured"),
        display_name=profile.get("display_name", ""),
        secret_dir=profile.get("secret_dir", DEFAULT_SECRET_DIR),
        internal_domains=tuple(profile.get("internal_domains", ())),
        reviewers=tuple(profile.get("reviewers", ())),
        default_user=profile.get("default_user", ""),
        integrations=profile.get("integrations", {}),
        projects=_project_table(profile, context, sources),
        people=profile.get("people", {}),
        member_aliases=profile.get("member_aliases", {}),
        multi_project_spaces=profile.get("multi_project_spaces", {}),
        extra_jira_prefixes=tuple(profile.get("extra_jira_prefixes", ())),
        derived_spec_paths=tuple(profile.get("derived_spec_paths", ())),
        source_projects=sources,
    )
    _CACHE[key] = workspace
    return workspace
