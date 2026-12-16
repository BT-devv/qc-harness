"""Create a new deployment and report the health of an existing one. Neither touches the network or secrets."""
import json
import re
import shutil
import stat
from pathlib import Path
from typing import Any, Dict, List, Sequence

from qc_harness import __version__, paths
from qc_harness.memory import ExperienceStore
from qc_harness.memory import schema
from qc_harness.workspace import load as load_workspace

from .packs import load_packs

POLICY_TEMPLATE = '''# Safety policy for this Pam deployment. Deny by default: no target can run until an owner lists it.
version: "1.0"
policy_name: "pam-qa-safety-policy"
core_invariants:
  production_never_test: true
  deny_by_default: true
  fail_closed_on_unknown: true
  require_explicit_allow: true
  block_external_ai_source_submission: true
kill_switch:
  file_path: ".pam/qc_killswitch"
  check_interval_seconds: 1
production_blacklist:
  domains:
    - "production.invalid"
  regex_patterns:
    - "^.*\\\\.prod\\\\..*$"
    - "^.*-prod\\\\..*$"
    - "^.*production.*$"
{extra_prod}
  dangerous_ports:
    - 22
    - 25
    - 3306
    - 5432
    - 6379
    - 27017
approved_targets:
{targets}
budgets:
  max_requests_per_run: 50
  max_concurrency: 2
  max_run_duration_seconds: 300
'''
SECURITY_POLICY = {
    'schema_version': 1,
    'description': 'What each destination accepts. Credentials are always blocked.',
    'destinations': {'git': {'pii': 'block', 'unscannable': 'block'},
                     'drive': {'pii': 'allow_in_project_scope', 'unscannable': 'block'},
                     'knowledge': {'pii': 'allow_in_project_scope', 'unscannable': 'skip'},
                     'dataset': {'pii': 'block', 'unscannable': 'block'}}}


def _write_new(path: Path, text: str) -> None:
    if path.exists():
        raise FileExistsError(f'CONFIG_EXISTS: {path}')
    path.write_text(text, encoding='utf-8')


ENV_NAMES = {'DEV': 'DEV', 'STG': 'STAGING', 'STAGING': 'STAGING'}
ENV_LABEL = re.compile(r'(^|[.-])(dev|stg|staging|test|qa|uat|sandbox)([.-]|$)', re.I)
LOCAL_HOSTS = {'localhost', '127.0.0.1', '::1'}


def parse_envs(specs: Sequence[str], projects: Dict[str, str], prod_patterns: Sequence[str]) -> Dict[str, Dict[str, List[str]]]:
    """'SHOP:STG=api.shop.stg.mycompany.io,admin.shop.stg.mycompany.io' -> {'SHOP': {'STAGING': [...]}}.

    Refuses a host that matches a production pattern or carries no environment label: a test target must
    say which environment it is, so a production host cannot slip in by a typo.
    """
    rules = [re.compile(r, re.I) for r in prod_patterns] + [re.compile(r, re.I) for r in
                                                              (r'\.prod\.', r'-prod\.', r'production')]
    envs: Dict[str, Dict[str, List[str]]] = {}
    for spec in specs:
        try:
            left, hosts = spec.split('=', 1)
            pid, env = left.split(':', 1)
        except ValueError:
            raise ValueError(f'INIT_BAD_ENV: {spec!r}; use PROJECT:DEV|STG=host[,host]')
        pid, env = pid.strip(), ENV_NAMES.get(env.strip().upper())
        if pid not in projects or not env:
            raise ValueError(f'INIT_BAD_ENV: {spec!r}; project must be one of {sorted(projects)} and env DEV or STG')
        for host in (h.strip().lower() for h in hosts.split(',') if h.strip()):
            if any(r.search(host) for r in rules):
                raise ValueError(f'INIT_PRODUCTION_HOST: {host} matches a production pattern')
            if host not in LOCAL_HOSTS and not ENV_LABEL.search(host):
                raise ValueError(f'INIT_HOST_WITHOUT_ENV_LABEL: {host}; a test host must carry dev/stg/staging/test/qa/uat')
            envs.setdefault(pid, {}).setdefault(env, []).append(host)
    return envs


def _targets_yaml(projects: Dict[str, str], envs: Dict[str, Dict[str, List[str]]]) -> str:
    blocks = []
    for pid in projects:
        project_envs = envs.get(pid) or {'DEV': ['localhost']}
        lines = [f'  {pid}:']
        for env, hosts in project_envs.items():
            lines += [f'    {env}:', '      hosts:'] + [f'        - "{h}"' for h in hosts]
            lines += ['      schemes:', '        - "https"', '      ports:', '        - 443']
        blocks.append('\n'.join(lines))
    return '\n'.join(blocks)


def init_workspace(home: Path, workspace_id: str, display_name: str, projects: Dict[str, str], reviewers: Sequence[str],
                   workspace_root: Path, envs: Sequence[str] = (), prod_patterns: Sequence[str] = ()) -> Dict[str, Any]:
    """Write a minimal, deny-by-default configuration. Existing files are never replaced."""
    if not projects:
        raise ValueError('INIT_NEEDS_A_PROJECT: --project ID=folder')
    for rx in prod_patterns:
        re.compile(rx)
    env_map = parse_envs(envs, projects, prod_patterns)
    config = Path(home) / 'config'
    config.mkdir(parents=True, exist_ok=True)
    (Path(home) / '.pam').mkdir(mode=0o700, exist_ok=True)
    root = Path(workspace_root).resolve()
    profile = {'schema_version': 1, 'workspace_id': workspace_id, 'display_name': display_name, 'reviewers': list(reviewers),
               'internal_domains': [], 'integrations': {},
               'projects': {pid: {'display_name': pid, 'doc_root': folder, 'task_state': True} for pid, folder in projects.items()}}
    context = {'workspace': str(root), 'approved_roots': sorted(projects.values()), 'approved_files': [], 'external_ai_allowed': False,
               'enabled': True, 'approval_basis': 'pam init', 'knowledge_db': '.pam/knowledge.sqlite3', 'formats': ['.md', '.txt'],
               'max_file_bytes': 2000000,
               'projects': {pid: {'root': folder, 'subtrees': ['Requirement', 'TestCase'], 'baseline_files': [], 'governance_files': []}
                            for pid, folder in projects.items()}}
    targets = _targets_yaml(projects, env_map)
    extra_prod = '\n'.join('    - ' + json.dumps(rx) for rx in prod_patterns)
    _write_new(config / 'workspace.json', json.dumps(profile, ensure_ascii=False, indent=2) + '\n')
    _write_new(config / 'context.json', json.dumps(context, ensure_ascii=False, indent=2) + '\n')
    sources = '\n'.join(f'  {pid}:\n    name: "{pid}"\n    jira_key: "{pid}"\n    approved_root: "{folder}"\n    spaces: []'
                        for pid, folder in projects.items())
    _write_new(config / 'project-sources.yaml', f'projects:\n{sources}\n')
    _write_new(config / 'qa-safety-policy.yaml', POLICY_TEMPLATE.format(targets=targets, extra_prod=extra_prod).replace('\n\napproved_targets', '\napproved_targets'))
    hosts = {'_doc': 'Browser-automation allowlist + production patterns. Deny-by-default: undeclared host => stop.',
             'production': {'absolute': list(prod_patterns), 'unless_labelled': []},
             'projects': {pid.lower(): {k.lower().replace('staging', 'stg'): v for k, v in e.items()} for pid, e in env_map.items()}}
    _write_new(config / 'webwright-hosts.json', json.dumps(hosts, ensure_ascii=False, indent=2) + '\n')
    tracker = Path(__file__).resolve().parent.parent / 'packs' / 'qc' / 'skills' / 'pam-qc-test-card' / 'references' / 'tracker-workflow.example.md'
    if tracker.is_file() and not (config / 'tracker-workflow.md').exists():
        shutil.copyfile(tracker, config / 'tracker-workflow.md')
    _write_new(config / 'security-policy.json', json.dumps(SECURITY_POLICY, indent=2) + '\n')
    _write_new(config / 'security-exceptions.json', json.dumps({'schema_version': 1, 'exceptions': []}, indent=2) + '\n')
    next_steps = ['edit config/tracker-workflow.md for your tracker',
                  'qc-harness host install --host <claude-code|codex|generic> --target <your repo>']
    if not env_map:
        next_steps.insert(0, 'no DEV/STG host declared: every execution stays denied until you add --env or edit config/qa-safety-policy.yaml')
    return {'status': 'INITIALIZED', 'home': str(home), 'workspace_id': workspace_id, 'projects': sorted(projects),
            'environments': env_map, 'next_steps': next_steps}


def doctor() -> Dict[str, Any]:
    checks: List[Dict[str, str]] = []

    def add(name: str, status: str, detail: str) -> None:
        checks.append({'check': name, 'status': status, 'detail': detail})

    home = paths.home()
    add('HOME', 'OK' if (home / 'config').is_dir() else 'FAIL', str(home))
    workspace = load_workspace()
    add('WORKSPACE', 'OK' if workspace.workspace_id != 'unconfigured' else 'FAIL',
        f'{workspace.workspace_id}: {len(workspace.project_ids())} projects')
    add('REVIEWERS', 'OK' if workspace.reviewers else 'WARN',
        f'{len(workspace.reviewers)} configured' if workspace.reviewers else 'no reviewer: nothing can be promoted')
    try:
        from qc_harness.quality.safety.policy import load_policy
        policy = load_policy()
        add('SAFETY_POLICY', 'OK', 'production_never_test enforced; policy ' + policy.policy_hash[:12])
    except Exception as exc:
        add('SAFETY_POLICY', 'FAIL', f'{type(exc).__name__}: execution stays denied')
    try:
        store = ExperienceStore()
        chain = store.verify_chain()
        stats = store.stats()
        add('MEMORY_DB', 'OK' if stats['schema_version'] == schema.CURRENT else 'FAIL', f"schema v{stats['schema_version']}, {stats['entries']}")
        add('MEMORY_CHAIN', 'OK' if chain['status'] == 'VALID' else 'FAIL', f"{chain['status']}, {chain['events']} events")
    except Exception as exc:
        add('MEMORY_DB', 'FAIL', f'{type(exc).__name__}: {exc}')
    try:
        add('PACKS', 'OK', ', '.join(f"{p['id']}@{p['version']}" for p in load_packs().values()))
    except (OSError, ValueError) as exc:
        add('PACKS', 'FAIL', str(exc))
    try:
        from qc_harness.quality.safety.policy import load_policy as _lp
        targets = _lp().approved_targets or {}
        from collections.abc import Mapping
        hosts = [h for envs in targets.values() if isinstance(envs, Mapping)
                 for env in envs.values() if isinstance(env, Mapping) for h in env.get('hosts', ())]
        real = [h for h in hosts if h not in LOCAL_HOSTS]
        add('TEST_TARGETS', 'OK' if real else 'WARN', f'{len(real)} DEV/STG host(s) declared' if real else 'only localhost: declare DEV/STG hosts to run tests')
    except Exception as exc:
        add('TEST_TARGETS', 'WARN', f'not readable: {type(exc).__name__}')
    directory = workspace.secret_path()
    if not directory.exists():
        add('SECRET_STORE', 'WARN', 'not created; integrations that need a secret will fail closed')
    else:
        mode = stat.S_IMODE(directory.stat().st_mode)
        add('SECRET_STORE', 'OK' if mode == 0o700 else 'FAIL', f'directory mode {oct(mode)}')
    for name, settings in workspace.integrations.items():
        if isinstance(settings, dict) and 'enabled' in settings:
            add('INTEGRATION_' + name.upper(), 'OK', 'enabled' if settings['enabled'] else 'disabled')
    failed = [c for c in checks if c['status'] == 'FAIL']
    return {'status': 'FAIL' if failed else 'OK', 'version': __version__, 'checks': checks}
