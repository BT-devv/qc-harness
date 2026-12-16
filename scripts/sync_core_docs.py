#!/usr/bin/env python3
"""Copy methodology documents into the qc pack as skill references, rewriting workspace paths.

Source of truth for these documents may be another checkout (an internal "core" folder). Usage:
    python3 scripts/sync_core_docs.py <source-root>      # source-root has skills/, checklists/, ...
Without an argument the script only rewrites paths in the pack copies already present.
Run the leak check after syncing: python3 -m qc_harness.security.leak .
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / 'qc_harness' / 'packs' / 'qc' / 'skills'

# source (relative to core root) -> destination (relative to pack skills)
MAP = {
    'skills/data-impact-analysis/SKILL.md': 'pam-qc-data-impact/references/method.md',
    'templates/data-flow-map.md': 'pam-qc-data-impact/references/data-flow-map-template.md',
    'skills/data-driven-execution/SKILL.md': 'pam-qc-execution/references/data-driven-execution.md',
    'knowledge/forbidden-host-network-guard.md': 'pam-qc-execution/references/forbidden-host-network-guard.md',
    'agents/impact-coverage-reviewer.md': 'pam-qc-evidence-review/references/impact-coverage-reviewer.md',
    'checklists/missed-case-postmortem.md': 'pam-qc-test-planning/references/missed-case-postmortem.md',
    'checklists/ui-ux-review.md': 'pam-qc-test-planning/references/ui-ux-review.md',
    'knowledge/hoi-quy-theo-vung-cham.md': 'pam-qc-test-planning/references/regression-by-touched-area.md',
}

REWRITES = [
    (r'\.\./\.\./\.\./\.\./core/skills/data-impact-analysis/SKILL\.md', 'references/method.md'),
    (r'\.\./\.\./\.\./\.\./core/skills/data-driven-execution/SKILL\.md', 'references/data-driven-execution.md'),
    (r'\.\./\.\./\.\./\.\./core/knowledge/forbidden-host-network-guard\.md', 'references/forbidden-host-network-guard.md'),
    (r'\.\./\.\./\.\./\.\./core/agents/impact-coverage-reviewer\.md', 'references/impact-coverage-reviewer.md'),
    (r'\.\./\.\./\.\./\.\./core/checklists/ui-ux-review\.md', '../pam-qc-test-planning/references/ui-ux-review.md'),
    (r'\.\./\.\./checklists/ui-ux-review\.md', '../../pam-qc-test-planning/references/ui-ux-review.md'),
    (r'pam/core/skills/data-impact-analysis(/SKILL\.md)?/?', 'pam-qc-data-impact/references/method.md'),
    (r'pam/core/skills/data-driven-execution(/SKILL\.md)?/?', 'pam-qc-execution/references/data-driven-execution.md'),
    (r'pam/core/templates/data-flow-map\.md', 'pam-qc-data-impact/references/data-flow-map-template.md'),
    (r'pam/core/agents/impact-coverage-reviewer(\.md)?', 'pam-qc-evidence-review/references/impact-coverage-reviewer.md'),
    (r'pam/core/knowledge/forbidden-host-network-guard\.md', 'pam-qc-execution/references/forbidden-host-network-guard.md'),
    (r'pam/core/checklists/missed-case-postmortem\.md', 'pam-qc-test-planning/references/missed-case-postmortem.md'),
    (r'pam/core/checklists/', 'pam-qc-test-planning/references/'),
    (r'pam/qc_team/', 'qc_harness/qc_team/'),
    (r'pam/org/knowledge/', '<kho tri thức chung của công ty>/'),
    (r'`pam/core/`', 'pack `qc` (thư mục `references/` của từng skill)'),
    (r'pam/core', 'pack qc'),
    (r'projects/<dự[ -]án>/', '<thư mục dự án>/'),
]


def strip_frontmatter(text: str) -> str:
    if text.startswith('---\n'):
        end = text.find('\n---\n', 4)
        if end != -1:
            return text[end + 5:].lstrip('\n')
    return text


def rewrite(text: str) -> str:
    for pattern, repl in REWRITES:
        text = re.sub(pattern, repl, text)
    return text


def main(argv):
    if len(argv) > 1:
        source = Path(argv[1]).expanduser().resolve()
        for src, dst in MAP.items():
            path = source / src
            if not path.is_file():
                print('missing in source:', src)
                continue
            out = SKILLS / dst
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(rewrite(strip_frontmatter(path.read_text(encoding='utf-8'))), encoding='utf-8')
            print('synced', dst)
    for path in SKILLS.rglob('*.md'):
        text = path.read_text(encoding='utf-8')
        new = rewrite(text)
        if new != text:
            path.write_text(new, encoding='utf-8')
            print('rewrote', path.relative_to(ROOT))


if __name__ == '__main__':
    main(sys.argv)
