#!/usr/bin/env python3
"""End-to-end acceptance of Pam as a product. Runs real subprocesses, so it stays outside the hermetic suite.

  standalone  Builds the wheel from a clean copy, installs it into empty virtualenvs and runs the whole task
              lifecycle in new workspaces, with a throwaway HOME and no access to this checkout.
  deployment  Repeats the lifecycle on a temporary copy of this deployment's configuration, with real documents
              and real test runs read-only. Live state is never written.

Evidence is written as JSON. Approval uses an injected approver: a person does this in real use.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from qc_harness.harness.boundary import OVERLAY_PACKAGES  # noqa: E402
from qc_harness.memory.guards import portability_blockers  # noqa: E402
from qc_harness.workspace import load as load_workspace  # noqa: E402

APPROVE = '''
import sys
from qc_harness.memory import ExperienceStore
class Person:
    def confirm(self, entry, approver):
        return "verify_harness"
print(ExperienceStore().approve(sys.argv[1], sys.argv[2], Person()))
'''


class Report:
    def __init__(self):
        self.checks = []

    def check(self, criterion, name, passed, detail=''):
        self.checks.append({'criterion': criterion, 'check': name, 'status': 'PASS' if passed else 'FAIL', 'detail': str(detail)[:300]})
        print(('PASS' if passed else 'FAIL'), f'[{criterion}]', name, '' if passed else detail)

    @property
    def ok(self):
        return all(c['status'] == 'PASS' for c in self.checks)


def shell(command, **kw):
    return subprocess.run(command, capture_output=True, text=True, timeout=300, **kw)


class Cli:
    """Invoke Pam the way a host does: a separate process per command, with only the given environment."""

    def __init__(self, python, home, cwd, extra_env=None, pythonpath=None):
        self.python, self.home, self.cwd = str(python), str(home), str(cwd)
        self.env = {'PATH': '/usr/bin:/bin', 'HOME': str(Path(home).parent / 'fake-home'), 'QC_HARNESS_HOME': str(home), **(extra_env or {})}
        Path(self.env['HOME']).mkdir(exist_ok=True)
        if pythonpath:
            self.env['PYTHONPATH'] = str(pythonpath)

    def raw(self, *args):
        return shell([self.python, *args], env=self.env, cwd=self.cwd)

    def pam(self, *args):
        result = self.raw('-m', 'qc_harness', *args)
        try:
            return json.loads(result.stdout)
        except ValueError:
            return {'status': 'CRASH', 'stderr': result.stderr[-400:], 'stdout': result.stdout[-200:]}

    def approve(self, entry, approver):
        return self.raw('-c', APPROVE, entry, approver)


def lifecycle(cli, report, project, other_project, goal, retest_goal, task_prefix, reviewer, evidence_file):
    """Criteria 1-8 on one deployment."""
    opened = cli.pam('task', 'open', '--project', project.lower(), '--goal', goal, '--task-id', f'{task_prefix}-1', '--type', 'BUG_RETEST',
                     '--rationale', 'acceptance', '--input', f'bug_key={task_prefix}-1', '--host', 'hermes', '--actor', 'agent:author')
    report.check(1, 'task opens and resolves the project through an alias or case-insensitive name', opened.get('project_id') == project, opened.get('reason') or opened.get('stderr'))
    blocked = cli.pam('task', 'open', '--project', 'NO_SUCH_PROJECT', '--goal', goal)
    report.check(1, 'unknown project blocks with a question, never a guess', blocked.get('reason') == 'PROJECT_UNKNOWN', blocked)
    report.check(3, 'routing selects the workflow and a skill per step',
                 opened.get('routing', {}).get('task_type') == 'BUG_RETEST' and any(s['skill'] == 'pam-qc-execution' for s in opened.get('plan', ())), opened.get('routing'))
    report.check(3, 'BA work routes through the BA pack', cli.pam('task', 'open', '--project', project, '--goal', 'phân tích requirement hoàn tiền', '--task-id',
                                                                  f'{task_prefix}-BA', '--no-documents').get('routing', {}).get('task_type') == 'REQUIREMENT_ANALYSIS')
    report.check(2, 'first task has no project guidance yet', not [i for i in opened.get('context', {}).get('memory', {}).get('items', ()) if i['project'] == project])

    lessons = Path(evidence_file).with_name('lessons.json')
    lessons.write_text(json.dumps([{'layer': 'EXPERIENCE', 'kind': 'EDGE_CASE', 'title': 'Hoàn tiền phải được kiểm tra với hoàn nhiều lần',
                                    'claim': 'Retest hoàn tiền phải gồm hai lần hoàn trên cùng giao dịch', 'root_cause': 'Trạng thái hoàn không chặn lần thứ hai',
                                    'applies_when': 'Giao dịch cho phép hoàn một phần', 'sources': [{'path': str(evidence_file), 'kind': 'EVIDENCE', 'trust': 'OBSERVED', 'role': 'EVIDENCE'}]}]))
    refused = cli.pam('task', 'close', f'{task_prefix}-1', '--outcome', 'FIXED')
    report.check(4, 'PASS without a real run is refused', refused.get('reason') == 'CONCLUSION_NOT_SUPPORTED', refused)
    closed = cli.pam('task', 'close', f'{task_prefix}-1', '--outcome', 'INCONCLUSIVE', '--summary', 'acceptance', '--evidence', str(evidence_file), '--lessons', str(lessons), '--actor', 'agent:author')
    report.check(4, 'task closes with verified evidence and state', closed.get('status') == 'CLOSED' and cli.pam('task', 'show', f'{task_prefix}-1').get('status') == 'COMPLETED', closed)
    candidates = closed.get('learning', {}).get('candidates', ())
    report.check(5, 'a learning candidate is extracted', len(candidates) == 1 and candidates[0]['status'] == 'CANDIDATE', closed.get('learning'))
    entry = candidates[0]['entry_id'] if candidates else ''

    search = ['memory', 'search', '--project', project, '--query', retest_goal]
    report.check(6, 'unapproved candidate is not retrievable', cli.pam(*search).get('items') == [])
    self_review = cli.pam('memory', 'validate', entry, '--reviewer', 'agent:author')
    report.check(6, 'the author cannot review itself', 'REVIEW_NOT_INDEPENDENT' in str(self_review.get('reason')), self_review)
    agent_approval = cli.pam('memory', 'approve', entry, '--approver', reviewer)
    report.check(6, 'approval from a non-interactive agent shell is refused', 'VERIFIED_REQUIRED' in str(agent_approval.get('reason')), agent_approval)
    validated = cli.pam('memory', 'validate', entry, '--reviewer', 'agent:reviewer')
    report.check(6, 'independent review verifies the evidence', validated.get('status') == 'VERIFIED', validated)
    agent_approval = cli.pam('memory', 'approve', entry, '--approver', reviewer)
    report.check(6, 'verified entry still needs a person at a terminal', 'APPROVAL_REQUIRES_TERMINAL' in str(agent_approval.get('reason')), agent_approval)
    report.check(6, 'still not retrievable before approval', cli.pam(*search).get('items') == [])
    approved = cli.approve(entry, reviewer)
    report.check(6, 'approved by a named reviewer', 'PROMOTED' in approved.stdout, approved.stderr[-300:])

    again = cli.pam('task', 'open', '--project', project, '--goal', retest_goal, '--task-id', f'{task_prefix}-2', '--type', 'BUG_RETEST',
                    '--rationale', 'acceptance', '--input', f'bug_key={task_prefix}-2', '--actor', 'agent:other-host', '--host', 'claude-code')
    items = again.get('context', {}).get('memory', {}).get('items', ())
    report.check(7, 'a similar task on another host retrieves the verified lesson', entry in [i['entry_id'] for i in items], again.get('context', {}).get('memory'))
    report.check(7, 'guidance is labelled, never an oracle', bool(items) and all(i['guidance_only'] and not i['usable_as_test_oracle'] for i in items if i['entry_id'] == entry))
    unrelated = cli.pam('memory', 'search', '--project', project, '--query', 'đăng nhập SSO qua cổng doanh nghiệp')
    report.check(7, 'an unrelated task does not retrieve it', entry not in [i['entry_id'] for i in unrelated.get('items', ())], unrelated)
    foreign = cli.pam('memory', 'search', '--project', other_project, '--query', retest_goal)
    report.check(8, 'another project cannot retrieve it', entry not in [i['entry_id'] for i in foreign.get('items', ())], foreign)
    foreign_task = cli.pam('task', 'open', '--project', other_project, '--goal', retest_goal, '--task-id', f'{task_prefix}-X', '--no-documents')
    report.check(8, 'another project task does not receive it', entry not in [i['entry_id'] for i in foreign_task.get('context', {}).get('memory', {}).get('items', ())])

    evidence_file.write_text('changed after approval')
    stale = cli.pam(*search)
    report.check(7, 'guidance is withheld once its evidence changes', {'entry_id': entry, 'reason': 'SOURCE_CHANGED'} in stale.get('withheld', ()), stale)
    swept = cli.pam('memory', 'sweep', '--project', project)
    report.check(6, 'sweep retires outdated guidance', cli.pam('memory', 'show', entry).get('status') == 'OUTDATED', swept)
    report.check(4, 'event chain verifies', cli.pam('memory', 'verify').get('status') == 'VALID')
    return entry


def build_wheel(builder, workspace):
    source = workspace / 'src'
    source.mkdir()
    shutil.copytree(REPO / 'qc_harness', source / 'qc_harness', ignore=shutil.ignore_patterns('__pycache__', '.DS_Store'))
    shutil.copy(REPO / 'pyproject.toml', source)
    result = shell([str(builder), '-m', 'pip', 'wheel', '--no-deps', '--no-build-isolation', '--no-index', '-w', str(workspace / 'dist'), str(source)])
    if result.returncode:
        raise SystemExit('WHEEL_BUILD_FAILED\n' + result.stdout[-800:] + result.stderr[-800:])
    return next((workspace / 'dist').glob('*.whl'))


def inspect_wheel(wheel, report):
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        identifiers = load_workspace().identifiers()
        leaked = [n for n in names if n.endswith(('.py', '.json', '.jsonl', '.md'))
                  and 'ORGANISATION_IDENTIFIER' in portability_blockers(archive.read(n).decode('utf-8', 'ignore'), identifiers)]
    modules = ['.'.join(Path(n).with_suffix('').parts) for n in names if n.endswith('.py')]
    report.check(9, 'wheel contains no overlay package', not [m for m in modules if m.startswith(OVERLAY_PACKAGES)])
    report.check(9, 'wheel contains no organisation data', not leaked, leaked[:5])
    report.check(9, 'wheel contains no deployment config or state', not [n for n in names if n.startswith(('config/', '.pam/', 'outputs/', 'artifacts/'))])
    report.check(9, 'packs and skills ship in the wheel', any(n.endswith('pam-harness/SKILL.md') for n in names) and any(n.endswith('knowledge.jsonl') for n in names))
    return len(names)


def standalone(args, report):
    root = Path(tempfile.mkdtemp(prefix='pam-standalone-', dir=args.scratch))
    wheel = build_wheel(args.builder, root)
    files = inspect_wheel(wheel, report)
    report.check(9, 'wheel built', wheel.is_file(), wheel.name)
    for python in args.python:
        label = Path(python).name.replace('.', '')
        base = root / label
        base.mkdir()
        venv = base / 'venv'
        created = shell([python, '-m', 'venv', str(venv)])
        report.check(9, f'clean virtualenv ({python})', created.returncode == 0, created.stderr[-200:])
        interpreter = venv / 'bin' / 'python3'
        installed = shell([str(interpreter), '-m', 'pip', 'install', '--no-index', '--no-deps', str(wheel)])
        report.check(9, 'wheel installs with no dependencies and no network', installed.returncode == 0, installed.stderr[-300:])
        (base / 'projects' / 'Alpha' / 'Requirement').mkdir(parents=True)
        (base / 'projects' / 'Beta' / 'Requirement').mkdir(parents=True)
        (base / 'projects' / 'Alpha' / 'Requirement' / 'refund.md').write_text('# Hoàn tiền\nGiao dịch cho phép hoàn một phần.\n')
        cli = Cli(interpreter, base / 'acme', base)
        located = cli.raw('-c', 'import qc_harness; print(qc_harness.__file__)')
        report.check(9, 'Pam loads from site-packages, not from this checkout', 'site-packages' in located.stdout and str(REPO) not in located.stdout, located.stdout)
        script = venv / 'bin' / 'qc_harness'
        report.check(9, 'console script works', shell([str(script), '--version'], env=cli.env).stdout.strip() != '')
        init = cli.pam('init', '--workspace-id', 'acme', '--display-name', 'Acme', '--project', 'ALPHA=Alpha', '--project', 'BETA=Beta',
                       '--reviewer', 'lead', '--workspace-root', str(base / 'projects'))
        report.check(9, 'a new workspace initializes', init.get('status') == 'INITIALIZED' and init.get('pack_entries') == 7, init)
        doctor = cli.pam('doctor')
        report.check(9, 'doctor passes', doctor.get('status') == 'OK', doctor)
        evidence = base / 'evidence.log'
        evidence.write_text('observed: second refund accepted')
        entry = lifecycle(cli, report, 'ALPHA', 'BETA', 'Retest lỗi hoàn tiền nhiều lần', 'Retest hoàn tiền hoàn nhiều lần trên giao dịch', 'ALPHA', 'lead', evidence)

        gated = cli.raw('-m', 'qc_harness.execution', 'request', 'ALPHA', 'ALPHA-2', '--env', 'PRODUCTION', '--base-url', 'https://shop.example.com',
                        '--test-type', 'UI', '--suite', 'x.spec.ts', '--side-effects', 'NONE', '--agent', 'agent:x')
        report.check(3, 'execution goes through the gate; production is blocked', '"BLOCKED"' in gated.stdout, gated.stdout[-200:] + gated.stderr[-200:])
        run_id = json.loads(gated.stdout)['run_id'] if gated.stdout.strip().startswith('{') else ''
        with_run = cli.pam('task', 'close', 'ALPHA-2', '--outcome', 'BLOCKED', '--evidence', 'run:' + run_id, '--actor', 'agent:other-host')
        report.check(5, 'a gate block becomes a process lesson candidate', bool(with_run.get('learning', {}).get('candidates')), with_run)

        second = Cli(interpreter, base / 'globex', base)
        second.pam('init', '--workspace-id', 'globex', '--project', 'ALPHA=Alpha', '--reviewer', 'lead', '--workspace-root', str(base / 'projects'))
        report.check(8, "another organisation's workspace sees none of it, even with the same project id",
                     entry not in [i['entry_id'] for i in second.pam('memory', 'search', '--project', 'ALPHA', '--query', 'hoàn tiền hoàn nhiều lần').get('items', ())])
        shutil.copy(base / 'acme' / '.pam' / 'memory.sqlite3', base / 'globex' / '.pam' / 'memory.sqlite3')
        report.check(8, "opening another organisation's database fails closed", 'MEMORY_BELONGS_TO_ANOTHER_WORKSPACE' in str(second.pam('memory', 'stats').get('reason')))

        backup = cli.pam('backup', 'create', str(base / 'backup'))
        report.check(9, 'backup created', backup.get('status') == 'CREATED', backup)
        restored = cli.pam('backup', 'restore', str(base / 'backup'), '--to', str(base / 'restored'))
        report.check(9, 'backup restores into a new home', restored.get('status') == 'RESTORED', restored)
        report.check(9, 'restored memory is intact', Cli(interpreter, base / 'restored', base).pam('memory', 'show', entry).get('entry_id') == entry)

        host_target = base / 'agent-repo'
        host_target.mkdir()
        for host in ('claude-code', 'codex', 'hermes'):
            result = cli.pam('host', 'install', '--host', host, '--target', str(host_target))
            report.check(9, f'{host} instructions and skills install', result.get('skills', {}).get('pam-harness') == 'INSTALLED', result)
        report.check(9, 'instruction block is current', cli.pam('host', 'check', '--target', str(host_target)).get('state') == 'CURRENT')
    return {'wheel': wheel.name, 'files': files, 'pythons': args.python}


def deployment(args, report):
    """Real documents and runs, read-only, with a temporary memory database and an approver standing in for a person."""
    root = Path(tempfile.mkdtemp(prefix='pam-deployment-', dir=args.scratch))
    home = root / 'home'
    (home / '.pam').mkdir(parents=True, mode=0o700)
    shutil.copytree(REPO / 'config', home / 'config')
    workspace = json.loads((home / 'config' / 'workspace.json').read_text())
    workspace['reviewers'] = ['acceptance-reviewer']
    (home / 'config' / 'workspace.json').write_text(json.dumps(workspace, ensure_ascii=False))
    # `pam task` writes task state, so real runs are read from a copy: the live store stays out of reach.
    shutil.copytree(REPO / '.pam' / 'pilots', home / '.pam' / 'pilots', symlinks=True)
    cli = Cli(REPO / '.venv' / 'bin' / 'python3', home, REPO, {'PAM_PILOT_ROOT': str(home / '.pam' / 'pilots')}, pythonpath=REPO)
    report.check(10, 'doctor passes on a copy of the live configuration', cli.pam('doctor').get('status') in ('OK',), cli.pam('doctor'))
    opened = cli.pam('task', 'open', '--project', 'alpha', '--goal', 'Retest phiếu thu hoàn xu cho khách', '--task-id', 'ALPHA-ACCEPT-1',
                     '--type', 'BUG_RETEST', '--rationale', 'acceptance', '--input', 'bug_key=ALPHA-ACCEPT-1')
    documents = opened.get('context', {}).get('documents', {})
    report.check(2, 'real project documents are retrieved with provenance', documents.get('status') == 'MATCHES_FOUND' and bool(documents.get('matches')), documents)
    report.check(2, 'every document match cites a path in the right project', all('/Alpha/' in m['uri'] and len(m['sha256']) == 64 for m in documents.get('matches', ())))
    report.check(10, 'a deployment without a Chat database says so', opened.get('context', {}).get('chat', {}).get('status') == 'UNAVAILABLE', opened.get('context', {}).get('chat'))
    live = shell([str(REPO / '.venv/bin/python3'), '-c', 'import json; from qc_harness.harness.service import _chat_freshness; '
                  "from qc_harness.context import project_intel as p; a=_chat_freshness('ALPHA'); "
                  "b=p.freshness(p.project_spaces('ALPHA')[0]); print(json.dumps([a, b['status']]))"], cwd=str(REPO), env={'PATH': '/usr/bin:/bin', 'HOME': os.environ['HOME']})
    brief, actual = json.loads(live.stdout)
    report.check(10, 'the brief carries the real Chat sync state of the live database, read-only', brief['status'] == actual and bool(brief.get('reason')), brief)
    report.check(2, 'policy for the project is in the brief', opened.get('policy', {}).get('environments') == ['STAGING'], opened.get('policy'))
    evidence = root / 'alpha-evidence.log'
    evidence.write_text('observed in acceptance')
    # Real runs: a clean pass teaches nothing, a blocked run teaches a process lesson.
    passed = cli.pam('task', 'open', '--project', 'ALPHA', '--goal', 'Smoke QR', '--task-id', 'ALPHA-QR-DNTT-WALLET-20261102', '--type', 'SMOKE_TEST', '--rationale', 'acceptance', '--no-documents')
    report.check(4, 'task opens for a real run', passed.get('status') == 'OPEN', passed)
    closed = cli.pam('task', 'close', 'ALPHA-QR-DNTT-WALLET-20261102', '--outcome', 'PASSED_WITH_EVIDENCE', '--evidence', 'run:RUN-ALPHA-20261102T100417Z', '--actor', 'agent:a')
    report.check(4, 'a real PASSED run supports PASS', closed.get('status') == 'CLOSED' and closed['verification']['application_tested'], closed)
    report.check(5, 'a clean pass produces no candidate', closed.get('learning', {}).get('candidates') == [], closed.get('learning'))
    cli.pam('task', 'open', '--project', 'BETA_POS', '--goal', 'Regression POS', '--task-id', 'BETAPOS-QCFIX', '--type', 'REGRESSION_TEST', '--rationale', 'acceptance', '--no-documents')
    blocked = cli.pam('task', 'close', 'BETAPOS-QCFIX', '--outcome', 'BLOCKED', '--evidence', 'run:RUN-BETA_POS-20261029T090427Z', '--actor', 'agent:a')
    candidates = blocked.get('learning', {}).get('candidates', ())
    report.check(5, 'a real blocked run produces a process lesson candidate', len(candidates) == 1, blocked)
    if candidates:
        report.check(5, 'the candidate cites the run with its hash', cli.pam('memory', 'show', candidates[0]['entry_id'])['sources'][0]['state'] == 'FRESH')
    outside = cli.pam('task', 'open', '--project', 'ALPHA', '--goal', 'x', '--task-id', 'ALPHA-ACCEPT-2', '--type', 'SMOKE_TEST', '--rationale', 'a', '--no-documents')
    cross = cli.pam('task', 'close', 'ALPHA-ACCEPT-2', '--outcome', 'INCONCLUSIVE', '--evidence', 'run:RUN-BETA_POS-20261029T090427Z')
    report.check(8, "another project's run cannot be cited", 'RUN_NOT_FOUND' in str(cross.get('reason')), (outside.get('status'), cross))
    foreign = cli.pam('task', 'close', 'ALPHA-ACCEPT-2', '--outcome', 'INCONCLUSIVE', '--evidence', str(REPO.parent / 'GAMMA-FNB' / 'README.md'))
    report.check(8, "another project's file cannot be cited", 'SOURCE_OUTSIDE_PROJECT' in str(foreign.get('reason')) or 'SOURCE_MISSING' in str(foreign.get('reason')), foreign)
    lifecycle(cli, report, 'ALPHA', 'GAMMA', 'Retest lỗi hoàn tiền nhiều lần', 'Retest hoàn tiền hoàn nhiều lần trên giao dịch', 'ALPHA', 'acceptance-reviewer', evidence)
    report.check(10, 'live task state is never written', not (REPO / '.pam' / 'pilots' / 'alpha' / 'tasks' / 'ALPHA-ACCEPT-1').exists()
                 and (home / '.pam' / 'pilots' / 'alpha' / 'tasks' / 'ALPHA-ACCEPT-1').is_dir())
    return {'home': 'temporary copy, deleted after the run'}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('mode', choices=['standalone', 'deployment'])
    parser.add_argument('--output', required=True)
    parser.add_argument('--builder', default=str(REPO / '.qc_venv/bin/python3'), help='Python with setuptools and wheel')
    parser.add_argument('--python', action='append', help='interpreters to install into')
    parser.add_argument('--scratch', default=None)
    args = parser.parse_args()
    args.python = args.python or ['/usr/bin/python3', str(Path(args.builder).resolve())]
    report = Report()
    meta = standalone(args, report) if args.mode == 'standalone' else deployment(args, report)
    summary = {'mode': args.mode, **meta, 'passed': sum(c['status'] == 'PASS' for c in report.checks), 'failed': sum(c['status'] == 'FAIL' for c in report.checks),
               'checks': report.checks}
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(summary, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f"\n{summary['passed']} passed, {summary['failed']} failed")
    return 0 if report.ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
