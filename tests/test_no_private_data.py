"""The repository must stay shareable: no customer data, local paths or junk files.

Built-in rules always run. The owner's private denylist (customer names, real tracker keys) runs when
QC_HARNESS_LEAK_DENYLIST points at it; the list lives outside the repository on purpose.
"""
import os
import unittest
from pathlib import Path

from qc_harness.security import leak

ROOT = Path(__file__).resolve().parents[1]


class NoPrivateDataTest(unittest.TestCase):
    def test_builtin_rules_find_nothing(self):
        self.assertEqual(leak.scan(ROOT), [], 'run: python3 -m qc_harness.security.leak .')

    def test_owner_denylist_finds_nothing(self):
        path = os.environ.get('QC_HARNESS_LEAK_DENYLIST')
        if not path:
            self.skipTest('QC_HARNESS_LEAK_DENYLIST not set (owner-only check)')
        self.assertEqual(leak.scan(ROOT, denylist=leak.load_denylist(path)), [])

    def test_rules_catch_what_they_claim(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            email = 'bob' + '@' + 'realco.vn'   # built at run time so the repo's own PII gate stays green
            (root / 'a.md').write_text('see /Users/someone/x and https://jira.realco.vn/browse/K-1 '
                                       f'mail {email} ok https://api.alpha.stg.example.com\n')
            (root / '.DS_Store').write_bytes(b'\0')
            (root / 'b.md').write_text('Customer Zeta order\n')
            rules = sorted(f['rule'] for f in leak.scan(root, denylist=[__import__('re').compile('zeta', 2)]))
            self.assertEqual(rules, ['ABSOLUTE_LOCAL_PATH', 'DENYLIST#1', 'JUNK_FILE', 'NON_DEMO_EMAIL', 'NON_DEMO_HOST'])


if __name__ == '__main__':
    unittest.main()
