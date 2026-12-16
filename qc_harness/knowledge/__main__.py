"""python3 -m qc_harness.knowledge {index,status,query}."""
import argparse
import json
from .index import KnowledgeIndex


def main():
    parser = argparse.ArgumentParser(description='Pam local project documentation')
    parser.add_argument('command', choices=['index','status','query'])
    parser.add_argument('--project')
    parser.add_argument('--topic')
    parser.add_argument('--category', choices=['REQUIREMENT','TEST_CASE','TEST_DATA','GOVERNANCE','REFERENCE'])
    parser.add_argument('--limit',type=int,default=8)
    args = parser.parse_args()
    if args.command=='query' and (not args.project or not args.topic):
        parser.error('query requires --project and --topic')
    index = KnowledgeIndex()
    try:
        if args.command=='index':
            result = [index.refresh(p) for p in ([args.project] if args.project else index.config['projects'])]
        elif args.command=='query':
            result = index.dossier(args.project,args.topic,args.category,args.limit)
        else:
            result = index.status()
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0
    except (OSError,ValueError) as exc:
        print(json.dumps({'status':'ERROR','error':str(exc)},ensure_ascii=False))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
