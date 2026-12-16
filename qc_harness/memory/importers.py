"""Bring existing lesson files into the store as candidates. Their claimed status is never trusted."""
import re
from pathlib import Path
from typing import Any, Dict

from .lifecycle import ALL_PROJECTS
from .store import ExperienceStore


def _section(text: str, name: str) -> str:
    match = re.search(rf'^## {re.escape(name)}\n(.*?)(?=^## |\Z)', text, re.M | re.S)
    return match.group(1).strip() if match else ''


def import_lesson_file(store: ExperienceStore, path: Path, author: str, project: str = ALL_PROJECTS) -> Dict[str, Any]:
    """A Markdown lesson (docs/lessons format): one candidate pointing back at its file."""
    path = Path(path)
    text = path.read_text(encoding='utf-8')
    heading = re.search(r'^# (.+)$', text, re.M)
    claim = (_section(text, 'Prevention') or _section(text, 'Lesson') or text)[:3500]
    return store.capture(project=project, scope='WORKSPACE' if project == ALL_PROJECTS else 'PROJECT', layer='EXPERIENCE',
                         kind='PROCESS_LESSON', title=(heading.group(1) if heading else path.stem)[:200], claim=claim,
                         root_cause=_section(text, 'Root cause')[:3500], author=author,
                         sources=[{'path': str(path), 'kind': 'DOCUMENT', 'trust': 'REPORTED', 'project': project}])
