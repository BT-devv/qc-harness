"""Authoritative mapping registry connecting Chat Spaces, Projects, Local Docs, and Jira Project Keys."""
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from qc_harness.workspace import load as load_workspace


@dataclass
class ProjectMapping:
    canonical_id: str
    display_name: str
    jira_project_key: str
    approved_doc_root: Optional[str]
    associated_spaces: List[str]
    default_components: List[str]


def _registry() -> Dict[str, ProjectMapping]:
    """Authoritative mapping from the workspace profile, for projects tracked in Jira."""
    return {
        pid: ProjectMapping(
            canonical_id=pid,
            display_name=spec["display_name"],
            jira_project_key=spec["jira_key"],
            approved_doc_root=spec.get("doc_root"),
            associated_spaces=list(spec.get("spaces", ())),
            default_components=list(spec.get("components", ())),
        )
        for pid, spec in load_workspace().projects.items() if spec.get("jira_registry")
    }


PROJECT_REGISTRY: Dict[str, ProjectMapping] = _registry()

# Cross-cutting Standup and General spaces that frequently discuss multiple projects
MULTI_PROJECT_SPACES: Dict[str, List[str]] = load_workspace().multi_project_spaces


def get_mapping_by_project_id(project_id: str) -> Optional[ProjectMapping]:
    """Retrieve ProjectMapping by canonical ID."""
    return PROJECT_REGISTRY.get(project_id)


def get_mapping_by_jira_key(jira_key: str) -> Optional[ProjectMapping]:
    """Retrieve ProjectMapping by Jira Project Key."""
    for m in PROJECT_REGISTRY.values():
        if m.jira_project_key.upper() == jira_key.upper():
            return m
    return None


def resolve_project_from_space_and_text(space_id: str, text: str = "") -> List[ProjectMapping]:
    """
    Resolve matching projects from space ID and text context.
    Supports multi-project spaces by inspecting discussion keywords.
    """
    lower = text.lower()

    # 1. Check direct space association
    direct_matches = [
        m for m in PROJECT_REGISTRY.values() if space_id in m.associated_spaces
    ]
    if direct_matches:
        return direct_matches

    # 2. Check multi-project spaces
    if space_id in MULTI_PROJECT_SPACES:
        possible_ids = MULTI_PROJECT_SPACES[space_id]
        matched = []
        for pid in possible_ids:
            mapping = PROJECT_REGISTRY[pid]
            # Check keywords
            if (
                pid.lower() in lower
                or mapping.jira_project_key.lower() in lower
                or mapping.display_name.lower() in lower
            ):
                matched.append(mapping)
        if matched:
            return matched
        # Return all possible for the space if no specific keyword matched
        return [PROJECT_REGISTRY[pid] for pid in possible_ids]

    # 3. Fallback: match by keywords in text
    keyword_matches = []
    for m in PROJECT_REGISTRY.values():
        if (
            m.canonical_id.lower() in lower
            or m.jira_project_key.lower() in lower
            or m.display_name.lower() in lower
        ):
            keyword_matches.append(m)

    return keyword_matches
