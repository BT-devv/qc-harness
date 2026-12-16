"""Local-only CLI. None of these commands execute product tests or connectors."""
import argparse
import json
from pathlib import Path
from .models import TaskManifest, SourceRef, Clarification, ImpactEdge, Case, Preflight, Evidence, Result, Review, Handoff
from .demo import run_demo
from .intake import create_intake
from .storage import RunStore
from .routing import TASK_TYPES

CONTRACTS = {'task_manifest': TaskManifest, 'source_ref': SourceRef, 'clarification': Clarification, 'impact_edge': ImpactEdge, 'case': Case, 'preflight': Preflight, 'evidence': Evidence, 'result': Result, 'review': Review, 'handoff': Handoff}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    demo = commands.add_parser('demo', help='Execute synthetic model walkthrough; application NOT_RUN')
    demo.add_argument('--output', default='artifacts/qc_runs')
    demo.add_argument('--project', default=None)
    demo.add_argument('--type', default='FEATURE_TEST', choices=['FEATURE_TEST', 'REGRESSION', 'EXPLORATORY'])
    start = commands.add_parser('intake', help='Local project-scoped discovery; unresolved rules remain BLOCKED')
    start.add_argument('--project', required=True)
    start.add_argument('--task-id', required=True)
    start.add_argument('--goal', required=True)
    start.add_argument('--topic', required=True)
    start.add_argument('--output', default='artifacts/qc_runs')
    start.add_argument('--type', default='FEATURE_TEST', choices=['FEATURE_TEST', 'REGRESSION', 'EXPLORATORY', 'BUG_RETEST', 'TEST_DESIGN_ONLY', 'AUTOMATION', 'INCIDENT_INVESTIGATION'])
    validate = commands.add_parser('validate', help='Validate structural contract only; does not authorize PASS')
    validate.add_argument('kind', choices=sorted(CONTRACTS))
    validate.add_argument('path')
    resume = commands.add_parser('resume', help='Inspect handoff and require new-session revalidation')
    resume.add_argument('run_path')
    routing = commands.add_parser('route', help='Record/validate task routing and print the adaptive playbook; runs nothing')
    routing.add_argument('--project', default='')
    routing.add_argument('--task-id', required=True)
    routing.add_argument('--goal', required=True)
    routing.add_argument('--type', choices=TASK_TYPES, help='type chosen by the host model or user')
    routing.add_argument('--decided-by', default='HOST_MODEL', choices=['HOST_MODEL', 'USER'])
    routing.add_argument('--rationale', default='')
    routing.add_argument('--input', action='append', default=[], metavar='KEY=VALUE',
                         help='bug_key, customer_report, requirement_refs, suite, ...')
    routing.add_argument('--fact', action='append', default=[], metavar='NAME=true|false',
                         help='expected_verified, execution_requested, high_risk, reproduction_requested')
    args = parser.parse_args()
    try:
        if args.command == 'demo':
            result = run_demo(args.output, args.project, args.type)
        elif args.command == 'intake':
            result = create_intake(args.project, args.task_id, args.goal, args.topic, args.output, args.type)
        elif args.command == 'route':
            from .routing import AdaptiveRun, route
            inputs = dict(x.split('=', 1) for x in args.input)
            facts = {k: v.lower() == 'true' for k, v in (x.split('=', 1) for x in args.fact)}
            decision = route(args.task_id, args.project, args.goal, inputs, args.type,
                             args.decided_by if args.type else 'RULES', args.rationale)
            run = AdaptiveRun.start(decision, facts)
            nxt = run.next_step()
            result = {'routing': decision.public(), 'workflow_status': run.status, 'plan': run.plan(),
                      'next_step': nxt.step_id if nxt else None, 'questions': run.questions,
                      'application_status': 'NOT_RUN', 'residual_risks': run.report()['residual_risks']}
        elif args.command == 'validate':
            data = json.loads(Path(args.path).read_text())
            CONTRACTS[args.kind](**data)
            result = {'contract': 'VALID', 'semantic_gates': 'NOT_EVALUATED', 'application_status': 'NOT_RUN'}
        else:
            path = Path(args.run_path).absolute()
            store = RunStore(path.parent)
            body = store.read(path.name, 'HANDOFF', 1)
            Handoff(**body['payload'])
            result = {'state': 'STALE', 'handoff': body, 'application_status': 'NOT_RUN', 'required': ['new session preflight', 'source/case/review revalidation', 'scoped execution approval']}
        print(json.dumps(result, indent=2))
        return 0
    except (ValueError, OSError, TypeError, KeyError) as exc:
        print(json.dumps({'status': 'BLOCKED', 'reason': str(exc)}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
