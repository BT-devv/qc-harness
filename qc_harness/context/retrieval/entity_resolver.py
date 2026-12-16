"""Entity resolver for team members, projects, and Jira keys."""
import re
from typing import Dict, Any, Optional, List, Tuple

from qc_harness.workspace import load as load_workspace

_WORKSPACE = load_workspace()

# User directory, Chat space ownership and text patterns all come from the workspace profile.
USER_DIRECTORY: Dict[str, Dict[str, str]] = _WORKSPACE.people

SPACE_TO_PROJECT: Dict[str, str] = {s: p for s, p in _WORKSPACE.space_projects().items() if p != "GENERAL"}

PROJECT_PATTERNS: List[Tuple[str, re.Pattern]] = _WORKSPACE.text_patterns()

JIRA_KEY_REGEX = re.compile(r"\b([A-Z]{2,10}-\d+)\b")
JIRA_URL_REGEX = re.compile(re.escape(_WORKSPACE.jira_domain() or "https://jira.invalid").replace("https", "https?", 1)
                            + r"/browse/([A-Z]{2,10}-\d+)")


def resolve_speaker_name(sender_id: str, payload_name: Optional[str] = None) -> str:
    """Resolve a user ID to a human name."""
    if payload_name and payload_name != "Unknown":
        return payload_name
    info = USER_DIRECTORY.get(sender_id)
    if info:
        return info["name"]
    return sender_id.split("/")[-1] if "/" in sender_id else sender_id


def resolve_speaker_role(sender_id: str) -> str:
    info = USER_DIRECTORY.get(sender_id)
    return info["role"] if info else "Contributor"


def is_current_user(sender_id: str) -> bool:
    info = USER_DIRECTORY.get(sender_id)
    return info.get("is_current_user", False) if info else False


def resolve_project_from_context(space_id: str, text: str = "") -> str:
    """Determine project by space mapping or textual heuristics."""
    if space_id in SPACE_TO_PROJECT:
        return SPACE_TO_PROJECT[space_id]

    for proj, pat in PROJECT_PATTERNS:
        if pat.search(text):
            return proj

    return "GENERAL"


def extract_jira_keys(text: str) -> List[str]:
    """Extract unique Jira issue keys from text or URLs."""
    keys = set()
    for match in JIRA_URL_REGEX.finditer(text):
        keys.add(match.group(1))
    for match in JIRA_KEY_REGEX.finditer(text):
        key = match.group(1)
        # Avoid matching common non-Jira acronyms
        prefix = key.split("-")[0]
        if prefix in _WORKSPACE.jira_prefixes():
            keys.add(key)
    return sorted(list(keys))


# Member aliases mapping Google Chat user IDs to common name variations, usernames, and roles
MEMBER_ALIASES: Dict[str, List[str]] = _WORKSPACE.member_aliases


def _build_sorted_alias_list() -> List[Tuple[str, str]]:
    """Build list of (alias, user_id) sorted by alias length descending."""
    alias_list: List[Tuple[str, str]] = []
    for uid, aliases in MEMBER_ALIASES.items():
        for alias in aliases:
            alias_list.append((alias, uid))
    for uid, info in USER_DIRECTORY.items():
        name = info.get("name")
        if name and (name, uid) not in alias_list:
            alias_list.append((name, uid))
    alias_list.sort(key=lambda x: len(x[0]), reverse=True)
    return alias_list


_SORTED_ALIASES = _build_sorted_alias_list()


def resolve_user_id(name_or_query: str) -> Optional[str]:
    """Resolve a name, username, or mention to a Google Chat user ID (e.g. 'users/...')."""
    clean = name_or_query.strip().lstrip("@").strip()
    if clean.startswith("users/"):
        return clean
    clean_lower = clean.lower()
    for alias, uid in _SORTED_ALIASES:
        if alias.lower() == clean_lower:
            return uid
    return None


def format_user_mention(name_or_query: str) -> str:
    """Format a user name or query as a Google Chat mention tag: <users/...>."""
    uid = resolve_user_id(name_or_query)
    if uid:
        return f"<{uid}>"
    clean = name_or_query.strip()
    if clean.startswith("@"):
        return clean
    return f"@{clean}"


def format_chat_mentions(text: str) -> str:
    """
    Parse text and convert plaintext @Mentions into Google Chat XML tag format:
    e.g. '@Full Name' -> '<users/1234>'
         '@anh Name' -> 'anh <users/1234>'
         '@all' -> '<users/all>'
    This enables Google Chat to render real clickable mentions and trigger notifications.
    """
    if not text:
        return text

    res = text
    for alias, uid in _SORTED_ALIASES:
        # Match @alias or @honorific alias, preceded by start of string or non-word character (to avoid emails)
        pattern = re.compile(rf'(?<!\w)@(?:(anh|chị|em|bạn)\s+)?{re.escape(alias)}\b', re.IGNORECASE)
        def _replace_mention(match: re.Match) -> str:
            honorific = match.group(1)
            prefix = f"{honorific} " if honorific else ""
            return f"{prefix}<{uid}>"
        res = pattern.sub(_replace_mention, res)

    return res
