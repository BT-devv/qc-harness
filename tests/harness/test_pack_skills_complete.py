"""A routed plan must never point an agent at a skill that no pack ships."""
import re
import unittest
from pathlib import Path

from qc_harness.harness import packs
from qc_harness.qc_team import routing

ROOT = Path(__file__).resolve().parents[2]


class PackSkillsCompleteTest(unittest.TestCase):
    def test_every_routed_skill_is_shipped(self):
        shipped = set(packs.skill_sources())
        source = (ROOT / 'qc_harness' / 'qc_team' / 'routing.py').read_text(encoding='utf-8')
        referenced = set(re.findall(r"skill='([a-z0-9-]+)'", source))
        for pack in packs.load_packs().values():
            for spec in pack.get('task_types', {}).values():
                referenced |= {s.get('skill') for s in spec['steps'] if s.get('skill')}
        self.assertEqual(sorted(referenced - shipped), [])

    def test_pack_manifest_lists_exactly_its_skill_folders(self):
        for pack in packs.load_packs().values():
            folders = {p.parent.name for p in Path(pack['path']).glob('skills/*/SKILL.md')}
            self.assertEqual(sorted(folders), sorted(pack['skills']), pack['id'])

    def test_skills_mentioned_in_skill_text_exist(self):
        shipped = set(packs.skill_sources())
        missing = []
        for skill in packs.skill_sources().values():
            for doc in skill.rglob('*.md'):
                for name in re.findall(r'`(pam-[a-z0-9-]+)`', doc.read_text(encoding='utf-8')):
                    if name not in shipped:
                        missing.append(f'{doc.relative_to(ROOT)}: {name}')
        self.assertEqual(missing, [])

    def test_agents_shipped(self):
        self.assertEqual(sorted(packs.agent_sources()),
                         ['impact-coverage-reviewer', 'qc-reporter', 'tc-maintainer', 'test-designer'])


if __name__ == '__main__':
    unittest.main()
