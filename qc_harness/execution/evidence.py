"""Run records: .pam/pilots/<project>/runs/<run_id>/{run.json, results.jsonl, raw/, analysis.md}.

`label` says what was tested: LOCAL_TEST (synthetic fixture on this machine) or SYSTEM (the real
application). A LOCAL_TEST result is never a system test result.

PASSED is only accepted with a real execution: exit code 0, a raw runner report on disk, at least
one case result, and every case passed. Raw output is scanned with qc_harness.security; anything that
contains a credential is quarantined and the run becomes ERROR.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from qc_harness.security.redact import redact_tree
from qc_harness.security.scanner import scan_file
from qc_harness.state.projects import runs_store

RUN_STATES = ("PLANNED", "READY", "WAITING_APPROVAL", "RUNNING", "PASSED", "FAILED",
              "BLOCKED", "CANCELLED", "ERROR", "INCOMPLETE", "INCONCLUSIVE")
# INCONCLUSIVE: the runner finished and nothing failed, but the suite's own step evidence shows it
# measured nothing - operations that never happened, or invariants blocked on an open question. It is
# not FAILED (no defect was shown) and must never be PASSED (nothing was checked).
TERMINAL = ("PASSED", "FAILED", "BLOCKED", "CANCELLED", "ERROR", "INCOMPLETE", "INCONCLUSIVE")


class EvidenceError(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def new_run_id(project_id: str) -> str:
    return f"RUN-{project_id}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"


class RunRecord:
    def __init__(self, project_id: str, run_id: str):
        self.project_id, self.run_id = project_id, run_id
        self.dir = runs_store(project_id) / run_id
        self.raw = self.dir / "raw"

    @property
    def path(self) -> Path:
        return self.dir / "run.json"

    def load(self) -> Dict[str, Any]:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def start(self, request: Dict[str, Any], gate: Dict[str, Any], state: str,
              label: str = "SYSTEM") -> Dict[str, Any]:
        if label not in ("LOCAL_TEST", "SYSTEM"):
            raise EvidenceError(f"INVALID_LABEL: {label}")
        if self.dir.exists():
            raise EvidenceError(f"RUN_EXISTS: {self.run_id}")
        self.raw.mkdir(parents=True)
        run = {"schema": "qc_harness.test_run.v1", "run_id": self.run_id, "project_id": self.project_id,
               "task_id": request["task_id"], "label": label, "environment": request["environment"],
               "base_url": request["base_url"], "test_type": request["test_type"], "suite": request["suite"],
               "side_effects": request["side_effects"], "requested_by": request["requested_by"],
               "state": state, "version": 1, "created_at": _now(), "updated_at": _now(),
               "gate": gate, "runner": None, "exit_code": None, "cases": [], "evidence": [],
               "retry": {"allowed": request["side_effects"] == "NONE",
                         "reason": "side-effect-free" if request["side_effects"] == "NONE" else "side effects declared"}}
        self._write(run)
        return run

    def update(self, **fields) -> Dict[str, Any]:
        run = self.load()
        if run["state"] in TERMINAL:
            raise EvidenceError(f"RUN_FINALIZED: {self.run_id} is {run['state']}")
        if "state" in fields and fields["state"] not in RUN_STATES:
            raise EvidenceError(f"INVALID_RUN_STATE: {fields['state']}")
        run.update(fields)
        run["version"] += 1
        run["updated_at"] = _now()
        self._write(run)
        return run

    def finalize(self, state: str, cases: List[Dict[str, Any]], exit_code: Optional[int],
                 report: Optional[Path], analysis: str) -> Dict[str, Any]:
        if state not in TERMINAL:
            raise EvidenceError(f"NOT_TERMINAL: {state}")
        if state == "PASSED":
            if exit_code != 0 or report is None or not report.is_file() or not cases \
                    or any(c["status"] != "PASSED" for c in cases):
                raise EvidenceError("PASSED_WITHOUT_EVIDENCE: need exit 0, raw report and all cases passed")
        # Mask credential values FIRST, then scan. Traces record request headers verbatim, so every
        # authenticated run used to quarantine its own evidence and come back ERROR with nothing to read.
        # Redaction is driven by the scanner itself and keeps a rewrite only when a re-scan is clean, so
        # anything it cannot clean still goes to quarantine.
        redacted = redact_tree(self.raw)
        quarantined = self._quarantine_secrets()
        if redacted["files"]:
            analysis += (f"\n\n## REDACTED\nCredential values were masked in {redacted['files']} file(s) "
                         f"({redacted['lines']} line(s)) before storing. The evidence is kept; only the "
                         "values are gone. A line the mask could not clean is quarantined instead.\n")
        if quarantined:
            state = "ERROR"
            analysis += ("\n\n## VERIFIED RESULT\nRaw evidence contained credential-like content that "
                         f"masking could not clear, and was quarantined ({len(quarantined)} file(s)); run "
                         "marked ERROR.\n")
        with (self.dir / "results.jsonl").open("w", encoding="utf-8") as fh:
            for c in cases:
                fh.write(json.dumps(c, ensure_ascii=False) + "\n")
        (self.dir / "analysis.md").write_text(analysis, encoding="utf-8")
        evidence = sorted(os.path.relpath(p, self.dir) for p in self.raw.rglob("*") if p.is_file())
        run = self.load()
        run.update(state=state, cases=cases, exit_code=exit_code, evidence=evidence,
                   quarantined=quarantined, redacted=redacted, updated_at=_now(), version=run["version"] + 1)
        self._write(run)
        return run

    def reconcile(self, pid_alive=None) -> Dict[str, Any]:
        """A RUNNING record whose runner process is gone becomes INCOMPLETE (no automatic retry)."""
        run = self.load()
        pid = (run.get("runner") or {}).get("pid")
        alive = pid_alive or _pid_alive
        if run["state"] == "RUNNING" and not (pid and alive(pid)):
            run.update(state="INCOMPLETE", updated_at=_now(), version=run["version"] + 1,
                       retry={"allowed": False, "reason": "interrupted; human review before any rerun"})
            self._write(run)
        return run

    def _quarantine_secrets(self) -> List[str]:
        bad = []
        for p in list(self.raw.rglob("*")):
            if p.is_file() and scan_file(p).credentials:
                q = self.dir / "quarantine" / p.relative_to(self.raw)
                q.parent.mkdir(parents=True, exist_ok=True)
                os.chmod(q.parent, 0o700)
                p.replace(q)
                bad.append(str(q.relative_to(self.dir)))
        return bad

    def _write(self, run: Dict[str, Any]) -> None:
        tmp = self.dir / f".run.json.{os.getpid()}.tmp"
        tmp.write_text(json.dumps(run, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, self.path)


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False
