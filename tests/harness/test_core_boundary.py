"""Pam Core stays free of deployment data, and deployment data stays out of the wheel."""
import ast
import importlib.util
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from qc_harness import paths, workspace
from qc_harness.harness.boundary import OVERLAY_PACKAGES
from qc_harness.memory.guards import portability_blockers

ROOT = Path(__file__).resolve().parents[2]


def core_files():
    for path in sorted((ROOT / 'qc_harness').rglob('*')):
        if not path.is_file() or path.suffix not in ('.py', '.json', '.jsonl', '.md') or '__pycache__' in path.parts:
            continue
        module = '.'.join(path.relative_to(ROOT).with_suffix('').parts)
        if not module.startswith(OVERLAY_PACKAGES):
            yield path, module


class CoreBoundaryTests(unittest.TestCase):
    def test_wheel_excludes_exactly_the_overlay(self):
        text = (ROOT / 'pyproject.toml').read_text(encoding='utf-8')
        excluded = re.search(r'^exclude = \[(.*?)\]', text, re.M).group(1)
        self.assertEqual(sorted(x.rstrip('*') for x in re.findall(r'"([^"]+)"', excluded)), sorted(OVERLAY_PACKAGES))

    def test_core_never_imports_an_overlay_package_at_module_level(self):
        for path, module in core_files():
            if path.suffix != '.py':
                continue
            for node in ast.parse(path.read_text(encoding='utf-8')).body:
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    names = [node.module]
                elif isinstance(node, ast.ImportFrom) and node.level:
                    base = module.split('.')[:-node.level] if path.name != '__init__.py' else module.split('.')[:-(node.level - 1) or None]
                    names = ['.'.join(base + ([node.module] if node.module else []))]
                self.assertFalse([n for n in names if n.startswith(OVERLAY_PACKAGES)], f'{module} imports overlay: {names}')

    def test_core_holds_no_organisation_identifier(self):
        identifiers = workspace.load().identifiers()
        leaked = []
        for path, _ in core_files():
            text = path.read_text(encoding='utf-8')
            if portability_blockers(text, identifiers).count('ORGANISATION_IDENTIFIER'):
                found = sorted(n for n in identifiers if re.search(r'(?<!\w)' + re.escape(n.casefold()) + r'(?!\w)', text.casefold()))
                leaked.append(f'{path.relative_to(ROOT)}: {len(found)}')
        self.assertEqual(leaked, [])

    def test_no_absolute_paths_in_core(self):
        for path, _ in core_files():
            self.assertNotIn('/Volumes/', path.read_text(encoding='utf-8'), path)

    @unittest.skip("needs a live deployment")

    def test_pack_skills_are_in_sync_and_clean(self):
        spec = importlib.util.spec_from_file_location('build_pack_skills', ROOT / 'scripts/build_pack_skills.py')
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        identifiers = workspace.load().identifiers()
        for path, text in builder.plan().items():
            self.assertEqual(path.read_text(encoding='utf-8'), text, f'{path} is stale: run scripts/build_pack_skills.py')
            self.assertNotIn('ORGANISATION_IDENTIFIER', portability_blockers(text, identifiers), path)


class DeploymentLocationTests(unittest.TestCase):
    def test_pam_home_selects_the_deployment(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'QC_HARNESS_HOME': tmp}):
            self.assertEqual(paths.home(), Path(tmp).resolve())
            self.assertEqual(paths.state_dir(), Path(tmp).resolve() / '.pam')

    def test_source_checkout_is_its_own_home_by_default(self):
        with mock.patch.dict(os.environ):
            os.environ.pop('QC_HARNESS_HOME', None)
            self.assertEqual(paths.home(), ROOT)

    def test_missing_profile_is_an_empty_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = workspace.load(Path(tmp))
        self.assertEqual(empty.workspace_id, 'unconfigured')
        self.assertEqual(empty.project_ids(), frozenset())
        self.assertEqual(empty.reviewers, ())
        self.assertEqual(empty.host_rules(), {})

    def test_unsupported_profile_schema_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'workspace.json').write_text(json.dumps({'schema_version': 99}))
            with self.assertRaises(workspace.WorkspaceError):
                workspace.load(Path(tmp))


class AcmeProfileCompatibilityTests(unittest.TestCase):
    """The behaviour formerly hardcoded in Core, now read from config, is unchanged."""

    def setUp(self):
        self.ws = workspace.load()

    def test_aliases(self):
        for alias, project in (('GAMMA-FNB', 'GAMMA'), ('GMX', 'GAMMA'), ('BETA-POS', 'BETA_POS'), ('BETA HRM', 'BETA_HRM'),
                               ('DLT', 'DELTA'), ('WEB-PORTAL', 'WEB_PORTAL')):
            self.assertEqual(self.ws.resolve(alias), project)

    def test_execution_rules(self):
        from qc_harness.execution import gate
        # Bang nay la bang PIN trang thai rollout: moi du an bat task state + host_rules phai
        # duoc them vao day MOT CACH CO Y, de khong ai noi guard mot du an ma khong ai biet.
        self.assertEqual(gate.PROJECT_HOST_RULES,
                         {'ALPHA': {'STAGING': '.stg.'}, 'GAMMA': {'DEV': '.dev.'}})
        self.assertEqual(gate.PROJECT_ALLOWED_ENVS,
                         {'ALPHA': {'STAGING'}, 'GAMMA': {'DEV'}})
        self.assertEqual(gate.AUTOMATION_DIRS,
                         {'ALPHA': 'Automation', 'BETA_POS': 'automation/ui', 'GAMMA': 'VoucherSuite',
                          'BETA_LOYALTY': 'Automation'})

    def test_jira_keys_keep_the_registry_value(self):
        from qc_harness.state.projects import jira_key
        self.assertEqual(jira_key('GAMMA'), 'GMX')
        self.assertEqual(jira_key('BETA_HRM'), 'BETAHRM')
        self.assertEqual(jira_key('WEB_PORTAL'), 'WEB_PORTAL')

    def test_task_state_opens_only_to_the_approved_projects(self):
        from qc_harness.state.projects import ENV_RECORD_PROJECTS, PILOT_PROJECTS
        # Rollout 2026-11-05: + GAMMA, + BETA_LOYALTY. Them du an thi sua day, dung noi long assert.
        self.assertEqual(PILOT_PROJECTS, frozenset({'ALPHA', 'BETA_POS', 'GAMMA', 'BETA_LOYALTY'}))
        self.assertEqual(ENV_RECORD_PROJECTS, frozenset({'ALPHA'}))

    def test_jira_domain_and_secret_location(self):
        from qc_harness.security.secret_store import SECRET_DIR
        self.assertEqual(self.ws.jira_domain(), 'https://jira.example.com')
        self.assertEqual(SECRET_DIR, Path.home() / '.qc-harness-secrets')

    def test_space_map_is_consistent_and_fixes_earlier_drift(self):
        self.assertEqual(self.ws.project_for_space('spaces/DEMOSPC0004'), 'ALPHA')       # [Alpha][Dashboard]
        self.assertEqual(self.ws.project_for_space('spaces/DEMOSPC0008'), 'BETA_POS')     # [BETA][Dashboard]
        self.assertEqual(self.ws.project_for_space('spaces/DEMOSPC0009'), 'BETA_LOYALTY')
        self.assertEqual(self.ws.project_for_space('spaces/DEMOSPC0014'), 'GENERAL')
        self.assertEqual(self.ws.project_for_space('spaces/unknown'), 'GENERAL')

    def test_production_connection_strings_still_denied_without_organisation_names_in_code(self):
        from qc_harness.quality.safety.boundary import DependencyBoundaryCheck
        from qc_harness.quality.safety.policy import load_policy
        check = DependencyBoundaryCheck(load_policy())
        for conn in ('Server=db.example.com.vn;Database=x', 'host=x;database=alpha_prod', 'gamma_prod', 'pos_prod'):
            decision = check.verify_database_boundary(conn)
            self.assertEqual(decision.status.value, 'DENY', conn)


class PackSkillsCleanTests(unittest.TestCase):
    def test_pack_skills_carry_no_organisation_identifier(self):
        identifiers = workspace.load().identifiers()
        for path in sorted((ROOT / 'qc_harness/packs').rglob('*.md')):
            text = path.read_text(encoding='utf-8')
            self.assertNotIn('ORGANISATION_IDENTIFIER', portability_blockers(text, identifiers), path)
