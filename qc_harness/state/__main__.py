"""CLI for cross-agent task state. Any agent can run it; no Claude-specific features needed.

  python3 -m qc_harness.state list <PROJECT>                   # every task of the project
  python3 -m qc_harness.state show <PROJECT> <TASK>            # handoff + version + stale-source check
  python3 -m qc_harness.state verify <PROJECT> <TASK>          # exit 1 if a source/artifact hash changed
  python3 -m qc_harness.state update <PROJECT> <TASK> --expected-version 3 --agent codex \
      --complete "..." --next "..." --status IN_PROGRESS \
      --artifact <pam-dir>/.pam/pilots/<project>/testcases_draft.md --artifact-creator codex:<session>

Every path is relative to the workspace root, not the current directory:
  sources   = allowlisted project documents (e.g. <Project>/Requirement/...) or jira:KEY-N
  artifacts = files an agent wrote inside <pam-dir>/.pam/pilots/<project>/ (PENDING_REVIEW)
"""
import argparse
import json
import sys

from .projects import ProjectError
from .store import StateConflict, StateError, TaskStateStore, render_handoff


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python3 -m qc_harness.state")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("list", "show", "verify", "create", "update"):
        sp = sub.add_parser(name)
        sp.add_argument("project")
        if name != "list":
            sp.add_argument("task_id")
        if name == "show":
            sp.add_argument("--json", action="store_true")
        if name in ("create", "update"):
            sp.add_argument("--agent", required=True, help="who writes, e.g. claude:<session> or codex:<session>")
            sp.add_argument("--source", action="append", default=[],
                            help="allowlisted origin, workspace-relative (e.g. <Project>/AGENTS.md) or jira:KEY-N")
            sp.add_argument("--next", action="append", default=[], dest="next_actions")
            sp.add_argument("--status")
        if name == "create":
            sp.add_argument("--objective", required=True)
        if name == "update":
            sp.add_argument("--expected-version", type=int, required=True)
            sp.add_argument("--complete", action="append", default=[])
            sp.add_argument("--decision", action="append", default=[], help="JSON {id,text,source} or text")
            sp.add_argument("--question", action="append", default=[])
            sp.add_argument("--evidence", action="append", default=[])
            sp.add_argument("--test-run", action="append", default=[])
            sp.add_argument("--replace-next", action="store_true", help="replace next_actions instead of appending")
            sp.add_argument("--artifact", action="append", default=[],
                            help="agent-written file in the pilot store, workspace-relative; registered or re-hashed")
            sp.add_argument("--artifact-creator", help="who wrote the artifact files (default: --agent)")
            sp.add_argument("--remove-source", action="append", default=[],
                            help="drop a recorded source ref (e.g. a generated file recorded before v2)")
            sp.add_argument("--note", default="")
    a = p.parse_args(argv)
    try:
        store = TaskStateStore(a.project)
        if a.cmd == "list":
            print(json.dumps(store.list_tasks(), ensure_ascii=False, indent=2))
        elif a.cmd in ("show", "verify"):
            state = store.load(a.task_id)
            checks = {"stale_sources": store.stale_sources(state), "stale_artifacts": store.stale_artifacts(state),
                      "legacy_sources": store.legacy_sources(state)}
            if a.cmd == "verify":
                print(json.dumps({"task_id": a.task_id, "version": state["version"], **checks},
                                 ensure_ascii=False, indent=2))
                return 1 if any(checks.values()) else 0
            if a.json:
                print(json.dumps({"state": state, **checks}, ensure_ascii=False, indent=2))
            else:
                print(render_handoff(state))
                print("## Hash and provenance check")
                for key, label in (("stale_sources", "STALE source"), ("stale_artifacts", "CHANGED artifact"),
                                   ("legacy_sources", "NOT-ALLOWLISTED source (recorded before v2)")):
                    for item in checks[key]:
                        print(f"- {label}: " + json.dumps(item, ensure_ascii=False))
                if not any(checks.values()):
                    print("- all sources and artifacts match recorded hashes; all sources allowlisted")
        elif a.cmd == "create":
            state = store.create_task(a.task_id, a.objective, a.agent, a.source, a.next_actions, a.status or "OPEN")
            print(json.dumps({"created": a.task_id, "version": state["version"]}))
        else:
            decisions = []
            for d in a.decision:
                try:
                    decisions.append(json.loads(d))
                except ValueError:
                    decisions.append(d)
            append = {k: v for k, v in {
                "completed_steps": a.complete, "decisions": decisions, "open_questions": a.question,
                "evidence_refs": a.evidence, "test_runs": a.test_run, "source_refs": a.source,
                "next_actions": [] if a.replace_next else a.next_actions}.items() if v}
            replace = {"next_actions": a.next_actions} if a.replace_next else {}
            creator = a.artifact_creator or a.agent
            state = store.update(a.task_id, a.expected_version, a.agent, status=a.status,
                                 append=append, replace=replace, note=a.note,
                                 artifacts=[(path, creator) for path in a.artifact],
                                 remove_sources=a.remove_source)
            print(json.dumps({"updated": a.task_id, "version": state["version"]}))
        return 0
    except StateConflict as exc:
        print(f"CONFLICT: {exc}", file=sys.stderr)
        return 3
    except (StateError, ProjectError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
