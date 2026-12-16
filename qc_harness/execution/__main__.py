"""CLI for gated QC execution.

  python3 -m qc_harness.execution local <PROJECT> <TASK> --fixture <fixture.json> --agent codex:<s>
  python3 -m qc_harness.execution request <PROJECT> <TASK> --env DEV --base-url https://<approved-host> \
      --test-type UI --suite <suite.spec.ts> --side-effects NONE --agent claude:<s>
  python3 -m qc_harness.execution request <PROJECT> <TASK> --env STAGING --base-url https://<approved-host> \
      --test-type API --runner http --suite <steps.json> --side-effects NONE --agent claude:<s>
  python3 -m qc_harness.execution show <PROJECT> <RUN_ID>

`request` runs the suite when the gate allows (routine QC on owner-confirmed DEV/STAGING needs no
ApprovalGrant) and records BLOCKED otherwise.
"""
import argparse
import json
import sys
from pathlib import Path

from qc_harness.state.projects import PILOT_PROJECTS, resolve_known_project
from qc_harness.state.store import TaskStateStore

from .evidence import RunRecord
from .gate import RunRequest
from .local import run_local_fixture
from .runner import run_external_request


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python3 -m qc_harness.execution")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("local")
    sp.add_argument("project")
    sp.add_argument("task_id")
    sp.add_argument("--fixture", action="append", required=True)
    sp.add_argument("--agent", required=True)
    sp = sub.add_parser("request")
    sp.add_argument("project")
    sp.add_argument("task_id")
    for opt in ("--env", "--base-url", "--test-type", "--suite", "--side-effects", "--agent"):
        sp.add_argument(opt, required=True)
    sp.add_argument("--runner", default="playwright", choices=("playwright", "http"))
    sp.add_argument("--select", default="", help="run only cases whose title matches (recorded as a SUBSET run)")
    sp = sub.add_parser("show")
    sp.add_argument("project")
    sp.add_argument("run_id")
    a = p.parse_args(argv)

    project = resolve_known_project(a.project)
    if a.cmd == "show":
        print(json.dumps(RunRecord(project, a.run_id).load(), ensure_ascii=False, indent=2))
        return 0
    store = TaskStateStore(project) if project in PILOT_PROJECTS else None  # task state: enabled projects only
    if store and a.cmd != "local" and not store.has_task(a.task_id):
        store = None  # the run is still gated and recorded; there is just no task state to append it to
    if a.cmd == "local":
        run = run_local_fixture(store or TaskStateStore(project), a.task_id, [Path(f) for f in a.fixture], a.agent)
    else:
        req = RunRequest(project_id=project, task_id=a.task_id, environment=a.env, base_url=a.base_url,
                         test_type=a.test_type, suite=a.suite, side_effects=a.side_effects, runner=a.runner,
                         select=a.select, requested_by=a.agent)
        run = run_external_request(req, store)
    print(json.dumps({"run_id": run["run_id"], "state": run["state"], "label": run["label"],
                      "run_dir": str(RunRecord(project, run["run_id"]).dir)}, ensure_ascii=False, indent=2))
    return 0 if run["state"] == "PASSED" else 4


if __name__ == "__main__":
    sys.exit(main())
