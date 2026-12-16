"""`pam`: the stable command-line contract for agent hosts. Every command prints one JSON document."""
import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

from qc_harness import __version__


def _pairs(items: List[str], cast=str) -> Dict[str, Any]:
    return {k: cast(v) for k, v in (item.split('=', 1) for item in items)}


def _json_file(path: str) -> Any:
    return json.loads(Path(path).read_text(encoding='utf-8')) if path else []


def _source_args(sub) -> None:
    sub.add_argument('--source', action='append', default=[], metavar='PATH', help='local file; hash recorded')
    sub.add_argument('--uri', action='append', default=[], metavar='jira:KEY-1', help='reference to another system')
    sub.add_argument('--evidence', action='append', default=[], metavar='PATH', help='local evidence file')


def _refs(args) -> List[Dict[str, str]]:
    return ([{'path': p, 'kind': 'DOCUMENT', 'trust': 'REPORTED', 'role': 'SOURCE'} for p in args.source]
            + [{'path': p, 'kind': 'EVIDENCE', 'trust': 'OBSERVED', 'role': 'EVIDENCE'} for p in args.evidence]
            + [{'uri': u, 'kind': 'JIRA' if u.startswith('jira:') else 'DOCUMENT', 'trust': 'REPORTED', 'role': 'SOURCE'} for u in args.uri])


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog='pam', description=__doc__)
    root.add_argument('--home', help='deployment folder (or set QC_HARNESS_HOME)')
    root.add_argument('--version', action='version', version=__version__)
    top = root.add_subparsers(dest='area', required=True)

    p = top.add_parser('init', help='create a deny-by-default deployment')
    p.add_argument('--workspace-id', required=True)
    p.add_argument('--display-name', default='')
    p.add_argument('--project', action='append', required=True, metavar='ID=FOLDER')
    p.add_argument('--reviewer', action='append', default=[])
    p.add_argument('--workspace-root', default='.')
    p.add_argument('--env', action='append', default=[], metavar='PROJECT:DEV|STG=HOST[,HOST]',
                   help='declare a test host; refused if it matches a production pattern or has no env label')
    p.add_argument('--prod-pattern', action='append', default=[], metavar='REGEX',
                   help='extra production host pattern, e.g. "\\.mycompany\\.com$"; always denied')
    top.add_parser('doctor', help='check the deployment; no network, no secrets')
    top.add_parser('packs', help='list installed skill and workflow packs')

    task = top.add_parser('task').add_subparsers(dest='action', required=True)
    p = task.add_parser('open')
    p.add_argument('--goal', required=True)
    p.add_argument('--project', default='')
    p.add_argument('--task-id', default='')
    p.add_argument('--type')
    p.add_argument('--rationale', default='')
    p.add_argument('--decided-by', default='HOST_MODEL', choices=['HOST_MODEL', 'USER'])
    p.add_argument('--input', action='append', default=[], metavar='KEY=VALUE')
    p.add_argument('--fact', action='append', default=[], metavar='NAME=true|false')
    p.add_argument('--host', default='')
    p.add_argument('--actor', default='')
    p.add_argument('--limit', type=int, default=5)
    p.add_argument('--no-documents', action='store_true')
    p = task.add_parser('close')
    p.add_argument('task_id')
    p.add_argument('--outcome', required=True)
    p.add_argument('--summary', default='')
    p.add_argument('--evidence', action='append', default=[], metavar='run:ID|jira:KEY-1|PATH')
    p.add_argument('--lessons', default='', help='JSON list of lessons learned')
    p.add_argument('--corrections', default='', help='JSON list of human corrections')
    p.add_argument('--use', action='append', default=[], metavar='ENTRY=VERDICT')
    p.add_argument('--actor', default='')
    p.add_argument('--expected-version', type=int, help='task state version you last read; default: the current one')
    p = task.add_parser('step', help='close one playbook step for real — what makes the mandatory phases mandatory')
    p.add_argument('task_id')
    p.add_argument('step_id', help="playbook step id, e.g. data_impact_analysis (see `pam task show`)")
    p.add_argument('--facts', help='JSON file with the facts this step declares')
    p.add_argument('--fact', action='append', default=[], metavar='KEY=VALUE', help='one fact; repeatable')
    p.add_argument('--actor', default='')
    p = task.add_parser('show')
    p.add_argument('task_id')
    p = task.add_parser('reconcile', help='report where the ledger and task state disagree; repairs nothing')
    p.add_argument('--project', default='')

    memory = top.add_parser('memory').add_subparsers(dest='action', required=True)
    p = memory.add_parser('search')
    p.add_argument('--project', required=True)
    p.add_argument('--query', required=True)
    p.add_argument('--task-type')
    p.add_argument('--limit', type=int, default=5)
    p.add_argument('--budget', type=int, default=3000)
    p.add_argument('--include-unverified', action='store_true')
    p = memory.add_parser('capture')
    p.add_argument('--project', required=True)
    p.add_argument('--layer', required=True, choices=['KNOWLEDGE', 'EXPERIENCE'])
    p.add_argument('--kind', required=True)
    p.add_argument('--title', required=True)
    p.add_argument('--claim', required=True)
    p.add_argument('--author', required=True)
    p.add_argument('--epistemic', default='OBSERVATION', choices=['OBSERVATION', 'HYPOTHESIS'])
    p.add_argument('--scope', default='PROJECT', choices=['PROJECT', 'WORKSPACE'])
    p.add_argument('--root-cause', default='')
    p.add_argument('--resolution', default='')
    p.add_argument('--applies-when', default='')
    p.add_argument('--avoid-when', default='')
    p.add_argument('--supersedes')
    _source_args(p)
    p = memory.add_parser('queue')
    p.add_argument('--project')
    p = memory.add_parser('show')
    p.add_argument('entry_id')
    p = memory.add_parser('validate')
    p.add_argument('entry_id')
    p.add_argument('--reviewer', required=True)
    p.add_argument('--note', default='')
    p = memory.add_parser('approve', help='run by a person in a terminal')
    p.add_argument('entry_id')
    p.add_argument('--approver', required=True)
    for name in ('reject', 'revoke', 'reopen', 'challenge'):
        p = memory.add_parser(name)
        p.add_argument('entry_id')
        p.add_argument('--actor', required=True)
        p.add_argument('--reason', required=True)
        if name == 'challenge':
            _source_args(p)
    p = memory.add_parser('generalize')
    p.add_argument('entry_id')
    p.add_argument('--title', required=True)
    p.add_argument('--claim', required=True)
    p.add_argument('--author', required=True)
    p.add_argument('--scope', default='WORKSPACE', choices=['WORKSPACE', 'PORTABLE'])
    p.add_argument('--applies-when', default='')
    p = memory.add_parser('sweep')
    p.add_argument('--project')
    p = memory.add_parser('import-lesson')
    p.add_argument('path')
    p.add_argument('--author', required=True)
    p.add_argument('--project', default='*')
    memory.add_parser('seed-packs', help='install reviewed methodology from packs')
    memory.add_parser('stats')
    memory.add_parser('verify')

    host = top.add_parser('host').add_subparsers(dest='action', required=True)
    for name in ('install', 'check'):
        p = host.add_parser(name)
        p.add_argument('--target', default='.')
        p.add_argument('--pam', default='pam', help='how this host invokes Pam')
        p.add_argument('--python', default='python3')
        if name == 'install':
            p.add_argument('--host', required=True)
            p.add_argument('--dry-run', action='store_true')

    backup = top.add_parser('backup').add_subparsers(dest='action', required=True)
    p = backup.add_parser('create')
    p.add_argument('path')
    p = backup.add_parser('verify')
    p.add_argument('path')
    p = backup.add_parser('restore')
    p.add_argument('path')
    p.add_argument('--to', required=True)
    return root


def _task(args) -> Dict[str, Any]:
    from . import service
    if args.action == 'open':
        return service.open_task(args.goal, args.project, args.task_id, args.type, args.rationale, args.decided_by, _pairs(args.input),
                                 _pairs(args.fact, lambda v: v.lower() == 'true'), args.host, args.actor, args.limit, not args.no_documents)
    if args.action == 'step':
        facts = dict(_json_file(args.facts) or {}) if args.facts else {}
        facts.update(_pairs(args.fact))
        return service.step_task(args.task_id, args.step_id, facts, args.actor)
    if args.action == 'close':
        return service.close_task(args.task_id, args.outcome, args.summary, args.evidence, _json_file(args.lessons),
                                  _json_file(args.corrections), _pairs(args.use), args.actor,
                                  expected_version=args.expected_version)
    if args.action == 'reconcile':
        return service.reconcile(args.project)
    return service.show_task(args.task_id)


def _memory(args) -> Any:
    from qc_harness.memory import ExperienceStore, retrieve
    store = ExperienceStore()
    action = args.action
    if action == 'search':
        return retrieve(store, args.project, args.query, args.task_type, args.limit, args.budget, args.include_unverified)
    if action == 'capture':
        return store.capture(project=args.project, layer=args.layer, kind=args.kind, title=args.title, claim=args.claim,
                             author=args.author, epistemic=args.epistemic, scope=args.scope, sources=_refs(args),
                             root_cause=args.root_cause, resolution=args.resolution, applies_when=args.applies_when,
                             avoid_when=args.avoid_when, supersedes=args.supersedes)
    if action == 'queue':
        return store.review_queue(args.project)
    if action == 'show':
        return store.get(args.entry_id)
    if action == 'validate':
        return store.validate(args.entry_id, args.reviewer, args.note)
    if action == 'approve':
        return store.approve(args.entry_id, args.approver)
    if action == 'challenge':
        return store.challenge(args.entry_id, args.actor, args.reason, _refs(args))
    if action in ('reject', 'revoke', 'reopen'):
        return getattr(store, action)(args.entry_id, args.actor, args.reason)
    if action == 'generalize':
        return store.generalize(args.entry_id, title=args.title, claim=args.claim, author=args.author, scope=args.scope,
                                applies_when=args.applies_when)
    if action == 'sweep':
        return store.sweep(args.project)
    if action == 'import-lesson':
        from qc_harness.memory.importers import import_lesson_file
        return import_lesson_file(store, Path(args.path), args.author, args.project)
    if action == 'seed-packs':
        from .service import seed_pack_knowledge
        return {'installed': seed_pack_knowledge(store)}
    return store.stats() if action == 'stats' else store.verify_chain()


def run(args) -> Any:
    if args.area == 'init':
        from qc_harness import paths
        from . import service, setup
        from qc_harness.memory import ExperienceStore
        report = setup.init_workspace(paths.home(), args.workspace_id, args.display_name or args.workspace_id,
                                      dict(p.split('=', 1) for p in args.project), args.reviewer, Path(args.workspace_root),
                                      args.env, args.prod_pattern)
        report['pack_entries'] = service.seed_pack_knowledge(ExperienceStore())
        return report
    if args.area == 'doctor':
        from .setup import doctor
        return doctor()
    if args.area == 'packs':
        from .packs import load_packs
        return load_packs()
    if args.area == 'task':
        return _task(args)
    if args.area == 'memory':
        return _memory(args)
    if args.area == 'host':
        from . import hosts
        if args.action == 'install':
            return hosts.install(args.host, Path(args.target), args.pam, args.python, args.dry_run)
        return hosts.check(Path(args.target), args.pam, args.python)
    from . import backup
    if args.action == 'create':
        return backup.create(Path(args.path))
    if args.action == 'verify':
        return backup.verify(Path(args.path))
    return backup.restore(Path(args.path), Path(args.to))


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    try:
        result = run(args)
    except (RuntimeError, ValueError, OSError, KeyError) as exc:
        print(json.dumps({'status': 'BLOCKED', 'reason': str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 2 if isinstance(result, dict) and result.get('status') in ('BLOCKED', 'FAIL') else 0
