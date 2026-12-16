"""Local fixture runs. Nothing here starts a process or touches the network.

- run_local_fixture: checks synthetic, non-sensitive fixtures with a local oracle and stores the
  result + evidence as LOCAL_TEST (never a system result).
Real-environment runs go through runner.run_external_request (gate first).
"""
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from qc_harness.state.store import TaskStateStore

from .evidence import RunRecord, new_run_id

# Fixture oracle: an error response must not expose internal stack traces.
STACK_KEYS = {"stacktrace", "stack_trace", "stack"}
FRAME_RE = re.compile(r"\bat [A-Z][\w.`<>]+\.[\w`<>]+\(")


def _walk(node: Any, path: str = "$"):
    if isinstance(node, dict):
        for k, v in node.items():
            yield f"{path}.{k}", k, v
            yield from _walk(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _walk(v, f"{path}[{i}]")


def check_no_internal_stacktrace(body: Any) -> List[Dict[str, Any]]:
    keys = [p for p, k, _ in _walk(body) if str(k).lower() in STACK_KEYS]
    frames = [p for p, _, v in _walk(body) if isinstance(v, str) and FRAME_RE.search(v)]
    return [
        {"assertion": "no stack-trace field in error body", "passed": not keys, "locations": keys},
        {"assertion": "no .NET stack frame text in any string value", "passed": not frames, "locations": frames},
    ]


def run_local_fixture(store: TaskStateStore, task_id: str, fixtures: Iterable[Path], actor: str,
                      run_id: Optional[str] = None) -> Dict[str, Any]:
    store.load(task_id)
    record = RunRecord(store.project_id, run_id or new_run_id(store.project_id) + "-LOCAL")
    request = {"task_id": task_id, "environment": "LOCAL", "base_url": "", "test_type": "LOCAL_FIXTURE",
               "suite": "qc_harness.execution.local.check_no_internal_stacktrace", "side_effects": "NONE",
               "requested_by": actor}
    record.start(request, {"allowed": True, "checks": [{"check": "LOCAL_ONLY", "status": "PASS",
                                                         "reason": "synthetic fixture, no network, no process"}]},
                 "RUNNING", label="LOCAL_TEST")
    cases, report = [], []
    for f in fixtures:
        f = Path(f)
        data = json.loads(f.read_text(encoding="utf-8"))
        shutil.copy2(f, record.raw / f.name)
        assertions = check_no_internal_stacktrace(data["body"])
        verdict = "compliant" if all(a["passed"] for a in assertions) else "violation"
        ok = verdict == data["expect"]
        report.append({"fixture": f.name, "expect": data["expect"], "verdict": verdict, "assertions": assertions})
        cases.append({"case_id": data["case_id"], "fixture": f.name, "label": "LOCAL_TEST",
                      "status": "PASSED" if ok else "FAILED",
                      "expected": data["expect"], "actual": verdict})
    report_path = record.raw / "report.json"
    report_path.write_text(json.dumps({"label": "LOCAL_TEST", "results": report}, ensure_ascii=False, indent=2),
                           encoding="utf-8")
    state = "PASSED" if cases and all(c["status"] == "PASSED" for c in cases) else "FAILED"
    analysis = (f"# Analysis — {record.run_id} (LOCAL_TEST)\n\n## VERIFIED RESULT\n"
                f"Local oracle check on {len(cases)} synthetic fixture(s): "
                + ", ".join(f"{c['case_id']}={c['status']}" for c in cases)
                + ".\n\nThis proves only that the oracle and evidence storage work on synthetic data. "
                  f"It is **not** a {store.project_id} system test result: no application API, STAGING or browser was called.\n")
    run = record.finalize(state, cases, 0, report_path, analysis)
    _record_on_task(store, task_id, actor, record, run)
    return run


def _record_on_task(store: TaskStateStore, task_id: str, actor: str, record: RunRecord, run: Dict[str, Any]) -> None:
    state = store.load(task_id)
    store.update(task_id, state["version"], actor,
                 append={"test_runs": [f"{record.run_id}: {run['state']} ({run['label']})"],
                         "evidence_refs": [os.path.relpath(record.path, store.root)]},
                 note=f"run {record.run_id} {run['state']}")
