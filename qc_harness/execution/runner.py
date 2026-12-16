"""Gated external execution: the gate must allow before any runner starts; results land in a RunRecord.

- playwright: runs one suite from the project's automation dir with BASE_URL pinned to the verified
  target, workers capped by the policy concurrency budget, and Playwright's own report/screenshots/traces
  written into the run's raw/ evidence folder.
- http: runs API steps from a JSON suite. Every request goes through TrustedDispatcher (ActionPolicy per
  request, budgets, kill switch) with a live transport that never follows redirects.

Header values may reference environment variables as ${NAME}; they are resolved at send time and never
written to evidence. Raw evidence is scanned for credentials by RunRecord.finalize.
"""
import hashlib
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from qc_harness.quality.safety.dispatcher import DispatcherSecurityError, TrustedDispatcher
from qc_harness.quality.safety.gate import ActionPolicy
from qc_harness.quality.safety.models import ActionContext, ActionType, SafetyDecision
from qc_harness.quality.safety.policy import load_policy

from .evidence import RunRecord, new_run_id
from .gate import GateResult, RunRequest, evaluate

HTTP_TIMEOUT_SECONDS = 30
_ENV_REF = re.compile(r"\$\{([A-Z0-9_]+)\}")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # a 3xx is returned to the test, never followed
        return None


def http_transport(ctx: ActionContext, decision: SafetyDecision, step: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Live HTTP transport for TrustedDispatcher; only called after the policy allowed ctx."""
    step = step or {}
    headers = {k: _ENV_REF.sub(lambda m: os.environ.get(m.group(1), ""), str(v))
               for k, v in (step.get("headers") or {}).items()}
    data = None
    if step.get("json") is not None:
        data = json.dumps(step["json"]).encode("utf-8")
        headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(ctx.target_url, data=data, method=ctx.http_method or "GET", headers=headers)
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=HTTP_TIMEOUT_SECONDS) as resp:
            status, resp_headers, body = resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        status, resp_headers, body = exc.code, dict(exc.headers or {}), exc.read()
    return {"status": status, "location": resp_headers.get("Location"),
            "content_type": resp_headers.get("Content-Type"), "body": body}


def run_external_request(req: RunRequest, store=None, run_id: Optional[str] = None,
                         transport: Optional[Callable] = None, popen=subprocess.run,
                         **gate_kwargs) -> Dict[str, Any]:
    """Evaluate the gate; if allowed run the suite, otherwise record BLOCKED. Returns the final run."""
    if store is not None:
        store.load(req.task_id)
    policy = gate_kwargs.get("policy") or load_policy()
    gate_kwargs["policy"] = policy
    action_policy = gate_kwargs.get("action_policy") or ActionPolicy(policy)
    gate_kwargs["action_policy"] = action_policy
    gate = evaluate(req, **gate_kwargs)
    project = gate.project or req.project_id.upper()
    record = RunRecord(project, run_id or new_run_id(project))
    gate_view = {"allowed": gate.allowed, "checks": gate.checks}

    if not gate.allowed:
        record.start(req.public(), gate_view, "BLOCKED")
        analysis = (f"# Analysis — {record.run_id}\n\n## VERIFIED RESULT\nExternal execution DENIED by the gate. "
                    "No runner started, no request was sent. No case may be reported as PASSED.\n\n### Failed checks\n"
                    + "\n".join(f"- {r}" for r in gate.reasons) + "\n")
        run = record.finalize("BLOCKED", [{"case_id": req.suite, "status": "BLOCKED", "reason": "; ".join(gate.reasons)}],
                              None, None, analysis)
    else:
        record.start(req.public(), gate_view, "RUNNING")
        if req.runner == "http":
            run = _run_http(req, gate, record, action_policy, transport or http_transport)
        else:
            run = _run_playwright(req, gate, record, policy, popen)
    if store is not None:
        _record_on_task(store, req.task_id, req.requested_by or "qc_harness.execution", record, run)
    return run


def _suite_workers(automation_dir) -> Optional[int]:
    """`workers` the suite's own Playwright config asks for, if it states one.

    The policy budget is an upper bound, not a target. A suite that sets `workers: 1` usually does so
    because its assertions share state - a wallet balance, a stock level - and two workers make those
    measurements quietly wrong. Capping is right; raising is not.
    """
    for name in ("playwright.config.ts", "playwright.config.js"):
        config = automation_dir / name
        if not config.is_file():
            continue
        try:
            # Khong neo dau dong: config mot dong `{ workers: 1 }` cung phai bat duoc.
            # Chan truoc bang (?<![A-Za-z0-9_]) de khong trung `maxWorkers` hay `_workers`.
            found = re.search(r"(?<![A-Za-z0-9_])workers\s*:\s*(\d+)", config.read_text(encoding="utf-8"))
        except OSError:
            return None
        if found:
            return max(1, int(found.group(1)))
    return None


def _impact_depth(project: str, task_id: str) -> Optional[str]:
    """LIGHT/FULL from the task's adaptive run snapshot, if one exists.

    The depth already says what decides how long a run takes: a FULL task snapshots every consumption
    point and usually builds a chain of records to do it. One budget for both means the deep runs get
    killed, and a killed run used to report nothing at all.
    """
    try:
        from qc_harness.state import TaskStateStore
        path = TaskStateStore(project).task_dir(task_id) / "adaptive_run.json"
        if not path.is_file():
            return None
        snapshot = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    for entry in reversed(snapshot.get("history") or []):
        if entry.get("impact_depth"):
            return str(entry["impact_depth"])
    return None


def _duration_budget(budgets, depth: Optional[str]) -> float:
    """FULL gets its own budget when the policy declares one; otherwise the single budget applies."""
    default = budgets.get("max_run_duration_seconds", 300)
    if depth == "FULL":
        return budgets.get("max_run_duration_seconds_full", default)
    return default


# Playwright keeps writing artifacts while it shuts down, so the directory read in the timeout handler
# can still be empty a moment after the process is gone. Reading it too early reported "no test left
# artifacts" for a run whose artifacts were on disk - which turns a partial result into a total loss, at
# the one place built to prevent a total loss. So wait for the tree to stop changing first.
PARTIAL_SETTLE_TIMEOUT = 20.0
PARTIAL_SETTLE_QUIET = 1.5
PARTIAL_SETTLE_INTERVAL = 0.5


def _tree_fingerprint(results: Path) -> tuple:
    """Every path under `results` with its size. Changes while anything is still being written."""
    out = []
    for path in sorted(results.rglob("*")):
        try:
            out.append((str(path.relative_to(results)), path.stat().st_size if path.is_file() else -1))
        except OSError:
            continue
    return tuple(out)


def _partial_evidence(record: RunRecord, sleep=time.sleep, clock=time.monotonic,
                      timeout: float = PARTIAL_SETTLE_TIMEOUT, quiet: float = PARTIAL_SETTLE_QUIET,
                      interval: float = PARTIAL_SETTLE_INTERVAL) -> Dict[str, Any]:
    """Per-test artifacts Playwright wrote before it was stopped: which tests had actually started.

    Taken only once the artifact tree has been unchanged for `quiet` seconds, or `timeout` is reached.
    `settled` says which of the two happened, because a list taken while writing was still going is not
    the same claim as a list taken after it stopped.
    """
    results = record.raw / "test-results"
    started = clock()
    last, stable_since, settled = None, started, False
    while True:
        fingerprint = _tree_fingerprint(results) if results.is_dir() else ()
        moment = clock()
        if fingerprint != last:
            last, stable_since = fingerprint, moment
        elif moment - stable_since >= quiet:
            settled = True
            break
        if moment - started >= timeout:
            break
        sleep(interval)
    dirs = sorted(p.name for p in results.iterdir()
                  if p.is_dir() and not p.name.startswith(".")) if results.is_dir() else []
    return {"dirs": dirs, "settled": settled, "waited_seconds": round(clock() - started, 1)}


# A suite writes its own per-step evidence; the gate used to be unable to see it, so a suite where every
# operation silently no-opped reported "all passed". These read that evidence and tell the two apart.
STEP_EVIDENCE_DIR = "step-evidence"
STEP_EVIDENCE_ENV = "PAM_STEP_EVIDENCE_DIR"


def _step_evidence_tally(directory: Path) -> Dict[str, Dict[str, int]]:
    """Per case: how many invariants were actually computed, and how many could not be.

    A record counts as an invariant only when it names one (`detail.invariant`), so a suite's setup
    steps and its notes about consumption points it cannot reach do not distort the tally.
    """
    tally: Dict[str, Dict[str, int]] = {}
    if not directory.is_dir():
        return tally
    for path in sorted(directory.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        for row in payload.get("results") or []:
            detail = row.get("detail") or {}
            if not isinstance(detail, dict) or not detail.get("invariant"):
                continue
            case = str(row.get("step") or "?").split("/")[0]
            counts = tally.setdefault(case, {"passed": 0, "failed": 0, "not_run": 0, "blocked": 0})
            verdict = str(row.get("verdict") or "")
            if detail.get("state") == "NOT_RUN":
                counts["not_run"] += 1
            elif verdict == "BLOCKED_DATA":
                counts["blocked"] += 1
            elif verdict == "PASS":
                counts["passed"] += 1
            elif verdict == "FAIL":
                counts["failed"] += 1
    return tally


def _inconclusive_cases(tally: Dict[str, Dict[str, int]]) -> List[str]:
    """Cases that checked nothing, or where what could not be checked outweighs what could.

    Green here would be a lie: the operation under test never happened, or every invariant is waiting
    on an open question. Reported per case, because one hollow case does not void the others.
    """
    out = []
    for case, c in sorted(tally.items()):
        counted, unchecked = c["passed"] + c["failed"], c["not_run"] + c["blocked"]
        if counted == 0 or unchecked > counted:
            out.append(case)
    return out


def _playwright_cmd(binary, rel_suite: str, workers: int, output, select: str) -> List[str]:
    """The runner command. Split out so the selection flag is testable without a run store."""
    cmd = [str(binary), "test", rel_suite, "--reporter=json",
           f"--workers={workers}", f"--output={output}"]
    # --grep matches the test TITLE, so a selection names cases, never a file: the suite file is
    # already fixed by the gate and a selection can never widen the run beyond it.
    if select:
        cmd += ["--grep", select]
    return cmd


def _run_playwright(req: RunRequest, gate: GateResult, record: RunRecord, policy, popen) -> Dict[str, Any]:
    budgets = policy.budgets
    binary = gate.automation_dir / "node_modules" / ".bin" / "playwright"
    rel_suite = os.path.relpath(gate.suite_path, gate.automation_dir)
    budget_workers = budgets.get("max_concurrency", 2)
    wanted = _suite_workers(gate.automation_dir)
    workers = min(wanted, budget_workers) if wanted else budget_workers
    cmd = _playwright_cmd(binary, rel_suite, workers, record.raw / "test-results", req.select)
    step_evidence = record.raw / STEP_EVIDENCE_DIR
    step_evidence.mkdir(parents=True, exist_ok=True)
    # The suite copies its own step evidence here, so this record can read what the suite measured.
    env = dict(os.environ, BASE_URL=req.base_url, CI="1", **{STEP_EVIDENCE_ENV: str(step_evidence)})
    depth = _impact_depth(req.project_id, req.task_id)
    budget = _duration_budget(budgets, depth)
    record.update(runner={"name": "playwright", "cmd": cmd[1:], "cwd": str(gate.automation_dir),
                          "impact_depth": depth or "UNKNOWN", "duration_budget_seconds": budget})
    try:
        proc = popen(cmd, cwd=str(gate.automation_dir), env=env, capture_output=True, text=True, timeout=budget)
    except subprocess.TimeoutExpired as exc:
        (record.raw / "stderr.txt").write_text(str(exc.stderr or ""), encoding="utf-8")
        scan = _partial_evidence(record)
        started = scan["dirs"]
        record.update(partial={"reason": "DURATION_BUDGET_EXCEEDED", "impact_depth": depth or "UNKNOWN",
                               "duration_budget_seconds": budget, "tests_with_artifacts": started,
                               "artifacts_settled": scan["settled"],
                               "artifacts_waited_seconds": scan["waited_seconds"]})
        return record.finalize("INCOMPLETE", [], None, None,
                               f"# Analysis — {record.run_id}\n\n## PARTIAL RESULT\nRunner exceeded the run "
                               f"duration budget ({budget:g}s, depth {depth or 'UNKNOWN'}) and was stopped.\n\n"
                               f"Tests that left artifacts before the stop ({len(started)}): "
                               + (", ".join(started) if started else "none") + ".\n\n"
                               "What this does and does not say: a test listed above **started**; it does not say it "
                               "passed, and a test not listed may still have run without leaving artifacts. No PASS "
                               "may be claimed from a stopped run.\n"
                               + ("" if scan["settled"] else
                                  "\nThe artifact directory was STILL CHANGING when this list was taken "
                                  f"({scan['waited_seconds']:g}s of waiting); more artifacts may have landed "
                                  "after it. Read `raw/test-results/` directly before concluding anything.\n")
                               + "\nThe suite's own step evidence is kept under `raw/" + STEP_EVIDENCE_DIR
                               + "/` when the suite writes it there.\n")
    report = record.raw / "playwright-report.json"
    report.write_text(proc.stdout or "", encoding="utf-8")
    (record.raw / "stderr.txt").write_text(proc.stderr or "", encoding="utf-8")
    try:
        cases, skipped = _playwright_cases(json.loads(proc.stdout or "{}"))
    except ValueError:
        cases, skipped = [], 0
    tally = _step_evidence_tally(step_evidence)
    hollow = _inconclusive_cases(tally)
    if not cases:
        state = "ERROR"
    elif proc.returncode == 0 and all(c["status"] == "PASSED" for c in cases):
        # Green from the runner is not enough: the suite's own evidence decides whether anything was
        # measured. A case that computed no invariant, or more unchecked than checked, is not a pass.
        state = "INCONCLUSIVE" if hollow else "PASSED"
    else:
        state = "FAILED"
    record.update(step_evidence={"by_case": tally, "inconclusive_cases": hollow})
    return record.finalize(state, cases, proc.returncode, report,
                           _analysis(record, req, cases, skipped, "Playwright", tally, hollow))


def _playwright_cases(report: Dict[str, Any]):
    cases, skipped = [], 0

    def walk(suite, titles):
        nonlocal skipped
        for spec in suite.get("specs", []):
            for test in spec.get("tests", []):
                results = test.get("results") or [{}]
                last = results[-1]
                status = last.get("status") or test.get("status")
                if status == "skipped" or test.get("status") == "skipped":
                    skipped += 1
                    continue
                cases.append({"case_id": " > ".join(titles + [spec.get("title", "")]).strip(" >"),
                              "project": test.get("projectName"), "file": spec.get("file"),
                              "status": "PASSED" if status in ("passed", "expected") else "FAILED",
                              "actual": status, "duration_ms": last.get("duration"),
                              "error": ((last.get("error") or {}).get("message") or "")[:2000]})
        for child in suite.get("suites", []):
            walk(child, titles + [child.get("title", "")])

    for top in report.get("suites", []):
        walk(top, [])
    return cases, skipped


def _run_http(req: RunRequest, gate: GateResult, record: RunRecord, action_policy: ActionPolicy,
              transport: Callable) -> Dict[str, Any]:
    suite = json.loads(gate.suite_path.read_text(encoding="utf-8"))
    current: Dict[str, Any] = {}
    dispatcher = TrustedDispatcher(action_policy, allow_live=True,
                                   live_transport=lambda c, d: transport(c, d, current))
    record.update(runner={"name": "http", "suite": req.suite, "steps": len(suite.get("steps", []))})
    base = req.base_url.rstrip("/")
    cases, log = [], []
    for i, step in enumerate(suite.get("steps", [])):
        case_id = step.get("id") or f"STEP-{i + 1}"
        method = (step.get("method") or "GET").upper()
        url = base + "/" + str(step.get("path", "")).lstrip("/")
        ctx = ActionContext(project_id=gate.project, target_env=req.environment.upper(), target_url=url,
                            http_method=method, action_type=ActionType.HTTP_REQUEST,
                            side_effects=step.get("side_effects") or req.side_effects,
                            approval_grant=req.approval_grant, run_id=record.run_id, request_count_in_run=i,
                            client_type="http")
        entry = {"case_id": case_id, "method": method, "url": url, "expect_status": step.get("expect_status")}
        current.clear()
        current.update(headers=step.get("headers"), json=step.get("json"))
        try:
            resp = dispatcher.dispatch(ctx)
        except DispatcherSecurityError as exc:
            entry.update(status="BLOCKED", reason=f"{exc.decision.reason_code}: {exc.decision.message}")
            cases.append({"case_id": case_id, "status": "BLOCKED", "reason": entry["reason"]})
            log.append(entry)
            continue
        except (urllib.error.URLError, OSError) as exc:
            entry.update(status="INFRA_ERROR", reason=str(exc))
            cases.append({"case_id": case_id, "status": "INFRA_ERROR", "reason": str(exc)})
            log.append(entry)
            continue
        body = resp.get("body") or b""
        body_file = record.raw / f"{re.sub(r'[^A-Za-z0-9_.-]', '_', case_id)}.body"
        body_file.write_bytes(body)
        expected = step.get("expect_status")
        ok = expected is None or resp["status"] == expected
        entry.update(actual_status=resp["status"], location=resp.get("location"),
                     content_type=resp.get("content_type"), body_sha256=hashlib.sha256(body).hexdigest(),
                     body_file=body_file.name, status="PASSED" if ok else "FAILED")
        log.append(entry)
        cases.append({"case_id": case_id, "status": entry["status"], "expected": expected,
                      "actual": resp["status"]})
    report = record.raw / "api-report.json"
    report.write_text(json.dumps({"label": "SYSTEM", "base_url": req.base_url, "steps": log},
                                 ensure_ascii=False, indent=2), encoding="utf-8")
    if not cases:
        state = "ERROR"
    elif all(c["status"] == "PASSED" for c in cases):
        state = "PASSED"
    elif any(c["status"] == "FAILED" for c in cases):
        state = "FAILED"
    else:
        state = "ERROR"
    exit_code = 0 if state == "PASSED" else 1
    return record.finalize(state, cases, exit_code, report, _analysis(record, req, cases, 0, "HTTP"))


def _analysis(record: RunRecord, req: RunRequest, cases: List[Dict[str, Any]], skipped: int, runner: str,
              tally: Optional[Dict[str, Dict[str, int]]] = None, hollow: Optional[List[str]] = None) -> str:
    counts: Dict[str, int] = {}
    for c in cases:
        counts[c["status"]] = counts.get(c["status"], 0) + 1
    lines = [f"# Analysis — {record.run_id} (SYSTEM)", ""]
    if req.select:
        # Say it before the numbers: a subset that is all green says nothing about what was left out.
        lines += ["## SUBSET RUN",
                  f"Only cases matching `{req.select}` ran. The other cases in `{req.suite}` were NOT "
                  "run by this record, so no claim about them follows from it.", ""]
    lines += ["## VERIFIED RESULT",
             f"{runner} run against {req.environment.upper()} `{req.base_url}`, suite `{req.suite}`"
             + (f" (subset `{req.select}`)" if req.select else "") + ": "
             + (", ".join(f"{k}={v}" for k, v in sorted(counts.items())) or "no executed cases")
             + (f", skipped={skipped}" if skipped else "") + ".", ""]
    lines += [f"- {c['case_id']}: {c['status']}" for c in cases]
    if tally:
        lines += ["", "## STEP EVIDENCE (from the suite)",
                  "Invariants the suite recorded, per case. `not_run` = the operation never happened; "
                  "`blocked` = no authoritative source for the expected, so the number is kept and no "
                  "verdict is claimed.", "",
                  "| case | passed | failed | not_run | blocked |", "|---|---|---|---|---|"]
        for case, c in sorted(tally.items()):
            lines.append(f"| {case} | {c['passed']} | {c['failed']} | {c['not_run']} | {c['blocked']} |")
    if hollow:
        lines += ["", "## INCONCLUSIVE",
                  "These cases measured nothing, or left more unchecked than checked: "
                  + ", ".join(hollow) + ".",
                  "A green runner result for them says the test ran, not that anything was verified."]
    return "\n".join(lines) + "\n"


def _record_on_task(store, task_id: str, actor: str, record: RunRecord, run: Dict[str, Any]) -> None:
    state = store.load(task_id)
    store.update(task_id, state["version"], actor,
                 append={"test_runs": [f"{record.run_id}: {run['state']} ({run['label']})"],
                         "evidence_refs": [os.path.relpath(record.path, store.root)]},
                 note=f"run {record.run_id} {run['state']}")
