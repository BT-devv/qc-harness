"""Shared Chat space authorization.

Read/sync access (`approved_spaces` / `allow_all_spaces`) and notification
targets (`notify_spaces`) are separate permissions. Every path that reads
stored Chat data into AI context must filter through `ChatAccess`.
Fails closed: a missing or unreadable config grants no read access.
"""
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from qc_harness.paths import HOME

ROOT = HOME
CONFIG = ROOT / "config" / "chat.json"
SPACE_REF = re.compile(r"spaces/[A-Za-z0-9_-]+")


def space_of(ref: Optional[str]) -> Optional[str]:
    """Return the `spaces/<id>` prefix of a space, thread or message name."""
    if not isinstance(ref, str):
        return None
    m = SPACE_REF.match(ref)
    return m.group(0) if m else None


@dataclass(frozen=True)
class ChatAccess:
    read_spaces: frozenset = frozenset()
    allow_all: bool = False
    notify_spaces: frozenset = frozenset()

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "ChatAccess":
        path = path or os.environ.get("PAM_CHAT_CONFIG") or CONFIG
        try:
            cfg = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        return cls(
            read_spaces=frozenset(s for s in cfg.get("approved_spaces", []) if space_of(s) == s),
            allow_all=cfg.get("allow_all_spaces") is True,
            notify_spaces=frozenset(s for s in cfg.get("notify_spaces", []) if space_of(s) == s),
        )

    # --- read / sync ---
    def can_read(self, ref: Optional[str]) -> bool:
        space = space_of(ref)
        return space is not None and (self.allow_all or space in self.read_spaces)

    def sql_clause(self, column: str = "space") -> Tuple[str, List[str]]:
        """SQL fragment (starting with AND) restricting `column` to readable spaces."""
        if self.allow_all:
            return "", []
        if not self.read_spaces:
            return " AND 0", []
        spaces = sorted(self.read_spaces)
        return f" AND {column} IN ({','.join('?' for _ in spaces)})", spaces

    def filter_messages(self, messages: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return [m for m in messages if self.can_read(m.get("_space") or m.get("space") or m.get("name"))]

    def can_read_case(self, case: Any) -> bool:
        """A case is readable only if every Chat space it was built from is readable."""
        if self.allow_all:
            return True
        refs = []
        for field in ("source_conversations", "source_messages"):
            refs.extend(_collect_refs(getattr(case, field, None) if not isinstance(case, dict) else case.get(field)))
        spaces = {space_of(r) for r in refs} - {None}
        return all(s in self.read_spaces for s in spaces)

    # --- notification (independent of read access) ---
    def can_notify(self, space: Optional[str]) -> bool:
        return isinstance(space, str) and space in self.notify_spaces


def _collect_refs(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return SPACE_REF.findall(value)
    if isinstance(value, dict):
        return [r for v in value.values() for r in _collect_refs(v)]
    if isinstance(value, (list, tuple, set)):
        return [r for v in value for r in _collect_refs(v)]
    return _collect_refs(getattr(value, "__dict__", None))
