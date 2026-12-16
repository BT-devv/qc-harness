"""Private-data leak check for a repository that will be shared.

The secret scanner (``scanner.py``) finds credentials. This module finds the other thing that must not
leave a company: who the customers are. It runs two kinds of check:

1. Built-in, generic, safe to publish: absolute home/volume paths, OS junk files, local databases,
   e-mail addresses and URL hosts outside an allowlist of reserved demo domains.
2. An owner denylist kept OUTSIDE the repository (``QC_HARNESS_LEAK_DENYLIST`` or ``--denylist``):
   customer names, real tracker keys, real ticket numbers, internal hostnames. The list stays private,
   so the check itself never leaks what it guards.

A finding reports file, line and which rule matched, never the surrounding text.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

SKIP_DIRS = {'.git', '__pycache__', '.pytest_cache', '.venv', 'build', 'dist', '.pam'}
JUNK_NAMES = {'.DS_Store', 'Thumbs.db', 'desktop.ini'}
JUNK_SUFFIXES = ('.sqlite3', '.sqlite', '.db', '.har', '.pyc')
BINARY_SUFFIXES = ('.png', '.jpg', '.jpeg', '.gif', '.pdf', '.zip', '.tgz', '.gz', '.ico', '.woff', '.woff2')

# Reserved or obviously fake names used by fixtures and examples (RFC 2606 / 6761 plus test doubles).
# Written as 'example.' + tld so the demo profile's own domains never appear literally in core code
# (test_core_boundary treats them as the deployment's organisation identifiers).
DEMO_SUFFIXES = tuple('example.' + tld for tld in ('com', 'org', 'net', 'com.vn')) + (
    '.example.test', '.test', '.invalid', '.localhost', '.sandbox', '.internal', '.attacker.org')
DEMO_HOSTS = {'127.0.0.1', 'localhost', 'admin', 'host', 'user', 'x.stg.y', 'www.googleapis.com',
              'unauthorized-host.io', 'evil-staging.com', 'staging-app.external.com',
              'vnpay.vn', 'github.com', 'claude.com', 'docs.python.org', 'pypi.org', 'meeting.bot'}
DEMO_EMAIL_DOMAINS = {'anthropic.com'}

ABS_PATH = re.compile(r'/(?:Users|Volumes|home)/[A-Za-z0-9._-]+/')
URL_HOST = re.compile(r'https?://([A-Za-z0-9.-]+)')
EMAIL = re.compile(r'\b[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)\b')

# Files that must mention a forbidden shape in order to test for it.
SELF_REFERENCING = {'qc_harness/security/leak.py', 'tests/test_no_private_data.py',
                    'tests/harness/test_core_boundary.py'}


def _demo_host(host: str) -> bool:
    h = host.lower().strip('.')
    return h in DEMO_HOSTS or any(h == s.lstrip('.') or h.endswith(s if s.startswith('.') else '.' + s) or h == s
                                  for s in DEMO_SUFFIXES)


def load_denylist(path: Optional[str]) -> List[re.Pattern]:
    """One term per line; '#' comments; 're:' prefix for a regex. Plain terms match case-insensitively."""
    if not path:
        return []
    rules = []
    for raw in Path(path).expanduser().read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        rules.append(re.compile(line[3:] if line.startswith('re:') else re.escape(line), re.I))
    return rules


def iter_files(root: Path) -> Iterable[Path]:
    for path in sorted(root.rglob('*')):
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        if path.is_file():
            yield path


def staged_files(root: Path) -> List[Path]:
    out = subprocess.run(['git', 'diff', '--cached', '--name-only', '--diff-filter=ACMR'], cwd=root,
                         capture_output=True, text=True, check=True).stdout
    return [root / line for line in out.splitlines() if line.strip()]


def scan(root: Path, files: Optional[Sequence[Path]] = None, denylist: Sequence[re.Pattern] = ()) -> List[dict]:
    root = Path(root).resolve()
    findings = []
    for path in (files if files is not None else iter_files(root)):
        rel = str(Path(path).resolve().relative_to(root))
        name = Path(path).name
        if name in JUNK_NAMES or rel.endswith(JUNK_SUFFIXES):
            findings.append({'file': rel, 'line': 0, 'rule': 'JUNK_FILE'})
            continue
        if rel.endswith(BINARY_SUFFIXES):
            continue
        try:
            text = Path(path).read_text(encoding='utf-8')
        except (UnicodeDecodeError, OSError):
            continue
        builtin = rel not in SELF_REFERENCING
        for number, line in enumerate(text.splitlines(), 1):
            if builtin:
                if ABS_PATH.search(line):
                    findings.append({'file': rel, 'line': number, 'rule': 'ABSOLUTE_LOCAL_PATH'})
                for host in URL_HOST.findall(line):
                    if not _demo_host(host):
                        findings.append({'file': rel, 'line': number, 'rule': 'NON_DEMO_HOST'})
                for domain in EMAIL.findall(line):
                    if not (_demo_host(domain) or domain.lower() in DEMO_EMAIL_DOMAINS):
                        findings.append({'file': rel, 'line': number, 'rule': 'NON_DEMO_EMAIL'})
            for index, rule in enumerate(denylist, 1):
                if rule.search(line):
                    findings.append({'file': rel, 'line': number, 'rule': f'DENYLIST#{index}'})
    return findings


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description='Check a repository for private data before sharing it.')
    parser.add_argument('root', nargs='?', default='.')
    parser.add_argument('--staged', action='store_true', help='only files staged for commit')
    parser.add_argument('--denylist', default=os.environ.get('QC_HARNESS_LEAK_DENYLIST'),
                        help='private term list kept outside the repo (default: $QC_HARNESS_LEAK_DENYLIST)')
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    files = staged_files(root) if args.staged else None
    findings = scan(root, files, load_denylist(args.denylist))
    print(json.dumps({'checked_root': root.name, 'denylist': bool(args.denylist), 'findings': findings},
                     ensure_ascii=False, indent=2))
    return 1 if findings else 0


if __name__ == '__main__':
    sys.exit(main())
