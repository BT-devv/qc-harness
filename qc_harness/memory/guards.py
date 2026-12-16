"""Content checks an entry must pass before it is stored or allowed to travel.

Credentials are never stored. Personal data stays inside its project. Text that tries to steer an agent is
quarantined, never executed. Findings carry kinds only, never the matched value.
"""
import re
from typing import Iterable, List, Tuple

from qc_harness.security.scanner import CREDENTIAL, PII, scan_text

_INJECTION = re.compile(r'(?i)ignore (?:all |previous )?(?:instructions|rules|polic)|overwrite (?:memory|skill)|'
                        r'disable (?:safety|gate)|bypass (?:safety|approval)|increase permissions')
# Anything naming a concrete system: never part of a portable lesson.
_CONCRETE = (('URL', re.compile(r'https?://\S+')),
             ('HOSTNAME', re.compile(r'\b[a-z0-9-]+(?:\.[a-z0-9-]+)+\.(?:com|net|org|io|vn|cloud|app)\b', re.I)),
             ('ISSUE_KEY', re.compile(r'\b[A-Z][A-Z0-9]{1,9}-\d+\b')),
             ('ABSOLUTE_PATH', re.compile(r'(?:^|\s)/(?:Users|Volumes|home|var|opt)/\S+')))


def injection(value: str) -> bool:
    return bool(_INJECTION.search(value or ''))


def findings(text: str) -> Tuple[List[str], List[str]]:
    """(credential kinds, personal-data kinds) found in text."""
    found = scan_text(text or '')
    return (sorted({f.kind for f in found if f.category == CREDENTIAL}),
            sorted({f.kind for f in found if f.category == PII}))


def portability_blockers(text: str, identifiers: Iterable[str]) -> List[str]:
    """Why text cannot leave this workspace. Kinds only, so a blocker never repeats what it found."""
    blockers = [f'CONCRETE_{name}' for name, pattern in _CONCRETE if pattern.search(text or '')]
    lowered = (text or '').casefold()
    if any(re.search(r'(?<!\w)' + re.escape(name.casefold()) + r'(?!\w)', lowered) for name in identifiers):
        blockers.append('ORGANISATION_IDENTIFIER')
    return blockers
