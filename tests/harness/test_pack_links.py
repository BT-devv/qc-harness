"""Every relative link inside a pack must resolve, both in the source tree and after host install.

Skills are copied side by side into <repo>/.claude/skills/<name>/, so a link may point inside its own
skill folder or to a sibling skill ('../<other-skill>/...'), never outside the skills folder.
"""
import re
import unittest
from pathlib import Path

PACKS = Path(__file__).resolve().parents[2] / 'qc_harness' / 'packs'
LINK = re.compile(r'\]\(([^)#\s]+)(?:#[^)]*)?\)')


class PackLinksTest(unittest.TestCase):
    def test_relative_links_resolve_inside_skills_folder(self):
        broken = []
        for pack in PACKS.iterdir():
            skills = pack / 'skills'
            for doc in pack.rglob('*.md'):
                for target in LINK.findall(doc.read_text(encoding='utf-8')):
                    if re.match(r'[a-z]+:', target):
                        continue
                    resolved = (doc.parent / target).resolve()
                    inside = skills in resolved.parents or (pack / 'agents') in resolved.parents
                    if not resolved.exists() or not inside:
                        broken.append(f'{doc.relative_to(PACKS)} -> {target}')
        self.assertEqual(broken, [])

    def test_every_skill_has_name_and_description(self):
        for skill in PACKS.glob('*/skills/*/SKILL.md'):
            head = skill.read_text(encoding='utf-8').split('---')[1]
            self.assertIn(f'name: {skill.parent.name}', head, skill)
            self.assertIn('description:', head, skill)


if __name__ == '__main__':
    unittest.main()
