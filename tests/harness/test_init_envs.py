"""init declares test hosts safely: a production-looking or unlabelled host is refused before anything is written."""
import json
import tempfile
import unittest
from pathlib import Path

from qc_harness.harness import setup


class InitEnvTest(unittest.TestCase):
    def init(self, envs=(), prod=()):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        home = Path(self.tmp.name)
        (home / 'projects' / 'shop').mkdir(parents=True)
        return home, setup.init_workspace(home, 't', 'T', {'SHOP': 'projects/shop'}, ['you'], home, envs, prod)

    def test_declared_hosts_reach_policy_and_browser_allowlist(self):
        home, report = self.init(['SHOP:STG=api.shop.stg.acme.test,admin.shop.stg.acme.test', 'SHOP:DEV=shop.dev.acme.test'],
                                 [r'\.acme\.live$'])
        self.assertEqual(report['environments']['SHOP']['STAGING'], ['api.shop.stg.acme.test', 'admin.shop.stg.acme.test'])
        policy = (home / 'config' / 'qa-safety-policy.yaml').read_text()
        self.assertIn('"api.shop.stg.acme.test"', policy)
        self.assertIn(r'"\\.acme\\.live$"', policy)
        hosts = json.loads((home / 'config' / 'webwright-hosts.json').read_text())
        self.assertEqual(hosts['projects']['shop']['dev'], ['shop.dev.acme.test'])
        self.assertEqual(hosts['production']['absolute'], [r'\.acme\.live$'])
        self.assertTrue((home / 'config' / 'tracker-workflow.md').is_file())

    def test_production_or_unlabelled_hosts_are_refused_and_nothing_is_written(self):
        for spec, prod, reason in (('SHOP:STG=api.prod.acme.test', (), 'INIT_PRODUCTION_HOST'),
                                   ('SHOP:STG=api.stg.acme.live', (r'\.acme\.live$',), 'INIT_PRODUCTION_HOST'),
                                   ('SHOP:DEV=api.acme.io', (), 'INIT_HOST_WITHOUT_ENV_LABEL'),
                                   ('SHOP:PROD=api.stg.acme.test', (), 'INIT_BAD_ENV'),
                                   ('OTHER:DEV=api.dev.acme.test', (), 'INIT_BAD_ENV')):
            with self.assertRaises(ValueError) as ctx:
                self.init([spec], prod)
            self.assertIn(reason, str(ctx.exception))
            self.assertFalse((Path(self.tmp.name) / 'config' / 'workspace.json').exists())

    def test_no_env_keeps_everything_denied_and_says_so(self):
        _, report = self.init()
        self.assertIn('every execution stays denied', report['next_steps'][0])


if __name__ == '__main__':
    unittest.main()
