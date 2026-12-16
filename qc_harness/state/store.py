"""File-based task state shared by every agent (Claude, Codex, Antigravity).

Contract: .pam/pilots/<project>/tasks/<task_id>/state.json (+ events.jsonl, handoff.md), one directory
per task; the directories are the list of tasks, there is no index to drift. The project root keeps the
original single-task slot: a task recorded there stays there and is read and written as before.
Writes use optimistic versioning: the caller passes the version it read; the store takes an
exclusive lock file for that task, re-reads the state, refuses the write if the version moved, then
writes a temp file and os.replace()s it. A stale writer gets StateConflict, never a silent overwrite.
The lock is cooperative: it protects writers that use this module, not arbitrary edits.

A task opened through the harness carries `ledger: true`: the task ledger owns its lifecycle, so it
ends only through close(), which records `closure`. A closed task takes no further writes.

Provenance: `source_refs` holds only allowlisted origins (project documents, jira:<KEY>-N).
`artifacts` holds files an agent produced inside the pilot store, with hash, creator and review
status; they start PENDING_REVIEW and are never treated as verified knowledge.
All file paths are relative to the workspace root (config/context.json "workspace").
"""
import copy
import fnmatch
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from qc_harness.workspace import load as load_workspace

from .projects import ProjectError, _load_context, jira_key, pilot_root, project_roots, project_store, resolve_project, workspace_root

SCHEMA = "qc_harness.task_state.v2"
LEGACY_SCHEMAS = ("qc_harness.task_state.v1",)  # v1 had no `artifacts`; upgraded on the next write
STATUSES = ("OPEN", "IN_PROGRESS", "BLOCKED", "WAITING_APPROVAL", "PENDING_USER_TEST", "DONE", "CANCELLED")
TERMINAL_STATUSES = ("DONE", "CANCELLED")
TASKS_DIR = "tasks"
SUMMARY_FIELDS = ("task_id", "status", "version", "updated_at", "objective", "ledger", "closure")
LIST_FIELDS =("completed_steps", "decisions", "source_refs", "next_actions", "open_questions",
               "evidence_refs", "test_runs")
REVIEW_STATUSES = ("PENDING_REVIEW",)  # approval workflow is not part of the pilot
STORE_FILES = frozenset({"state.json", "events.jsonl", "handoff.md", ".state.lock"})
# Allowlisted origins beyond config/context.json subtrees/baseline/governance, relative to the project root.
EXTRA_SOURCE_PATTERNS = load_workspace().extra_source_patterns()
TASK_ID_RE = re.compile(r"^[A-Z][A-Z0-9_]*-[A-Za-z0-9_.-]+$")
JIRA_REF_RE = re.compile(r"^jira:([A-Z][A-Z0-9]*)-\d+$")
LOCK_TIMEOUT_S = 10.0


class StateError(RuntimeError):
    pass


class StateConflict(StateError):
    """The state changed since the caller read it (or the task already exists)."""


class LockTimeout(StateError):
    """Another writer holds the lock; it is never broken automatically."""


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


class TaskStateStore:
    def __init__(self, project: str, context_path: Optional[Path] = None):
        self.project_id = resolve_project(project, context_path)
        self.root = project_store(self.project_id)
        self._context_path = context_path
        self._workspace = workspace_root(context_path).resolve()
        roots = project_roots(context_path)
        self._own_root = roots[self.project_id].resolve()
        self._foreign_roots = [r.resolve() for pid, r in roots.items() if pid != self.project_id]
        self._jira_key = jira_key(self.project_id)
        declared_key = load_workspace().projects.get(self.project_id, {}).get("jira_key")
        self._task_prefixes = tuple(p for p in {self.project_id, self._jira_key, declared_key} if p)
        proj = _load_context(context_path)["projects"][self.project_id]
        self._source_patterns = tuple(
            [f"{s}/*" for s in proj.get("subtrees", [])]
            + list(proj.get("baseline_files", [])) + list(proj.get("governance_files", []))
            + list(EXTRA_SOURCE_PATTERNS.get(self.project_id, ())))

    # ---------- paths ----------
    def task_dir(self, task_id: str) -> Path:
        self._check_task_id(task_id)
        return self.root if self._in_root_slot(task_id) else self._own_dir(task_id)

    def state_path(self, task_id: str) -> Path:
        return self.task_dir(task_id) / "state.json"

    def has_task(self, task_id: str) -> bool:
        try:
            return self.state_path(task_id).is_file()
        except (StateError, ProjectError):
            return False

    def current_task_id(self) -> str:
        """The task in the root slot."""
        path = self.root / "state.json"
        if not path.is_file():
            raise StateError(f"NO_TASK: {self.root}")
        try:
            return json.loads(path.read_text(encoding="utf-8"))["task_id"]
        except (ValueError, KeyError):
            raise StateError(f"STATE_INVALID: {path}") from None

    def _in_root_slot(self, task_id: str) -> bool:
        return (self.root / "state.json").is_file() and self.current_task_id() == task_id

    def _own_dir(self, task_id: str) -> Path:
        path = self.root / TASKS_DIR / task_id
        if path.is_symlink() or path.parent.is_symlink():
            raise ProjectError(f"TASK_DIR_IS_SYMLINK: {path}")
        return path

    def _check_task_id(self, task_id: str) -> None:
        if not TASK_ID_RE.fullmatch(task_id or ""):
            raise StateError(f"INVALID_TASK_ID: {task_id!r}")
        if not task_id.startswith(tuple(p + "-" for p in self._task_prefixes)):
            raise ProjectError(f"TASK_OUTSIDE_PROJECT: {task_id} is not a {self.project_id} task")

    # ---------- paths relative to the workspace root ----------
    def _resolve(self, ref: str, kind: str) -> Path:
        path = Path(ref)
        abs_path = (path if path.is_absolute() else self._workspace / path).resolve()
        if not (abs_path == self._workspace or self._workspace in abs_path.parents):
            raise ProjectError(f"{kind}_OUTSIDE_WORKSPACE: {ref}")
        if not abs_path.is_file():
            hint = ""
            if not path.is_absolute() and (Path.cwd() / path).is_file():
                hint = (f" — paths are relative to the workspace root {self._workspace}; "
                        f"did you mean {os.path.relpath((Path.cwd() / path).resolve(), self._workspace)!r}?")
            raise StateError(f"{kind}_MISSING: {ref}{hint}")
        return abs_path

    def _rel(self, abs_path: Path) -> str:
        return os.path.relpath(abs_path, self._workspace)

    # ---------- source references (allowlisted origins only) ----------
    def source_ref(self, ref: str) -> Dict[str, Any]:
        """Build a hashed reference to an allowlisted origin. Generated files and other projects are rejected."""
        m = JIRA_REF_RE.match(ref)
        if m:
            if m.group(1) != self._jira_key:
                raise ProjectError(f"SOURCE_OUTSIDE_PROJECT: {ref}")
            return {"ref": ref, "kind": "jira", "sha256": None}
        abs_path = self._resolve(ref, "SOURCE")
        reason = self.source_rejection(abs_path)
        if reason:
            raise ProjectError(f"{reason}: {ref}")
        return {"ref": self._rel(abs_path), "kind": "file", "sha256": _sha256(abs_path)}

    def source_rejection(self, abs_path: Path) -> Optional[str]:
        """Why a resolved file may not be a source (None if it is allowlisted)."""
        pilots = pilot_root().resolve()
        if abs_path == pilots or pilots in abs_path.parents or ".pam" in abs_path.parts:
            return "SOURCE_IS_GENERATED"  # agent output: register it with --artifact instead
        for foreign in self._foreign_roots:
            if foreign == abs_path or foreign in abs_path.parents:
                return "SOURCE_OUTSIDE_PROJECT"
        if self._own_root not in abs_path.parents:
            return "SOURCE_NOT_IN_SCOPE"
        rel = os.path.relpath(abs_path, self._own_root)
        if not any(fnmatch.fnmatchcase(rel, pat) for pat in self._source_patterns):
            return "SOURCE_NOT_ALLOWLISTED"
        return None

    def stale_sources(self, state: Dict[str, Any]) -> List[Dict[str, str]]:
        """Return file refs whose content hash no longer matches (STALE context)."""
        return self._stale(state.get("source_refs", []), "ref", lambda s: s.get("kind") == "file")

    def legacy_sources(self, state: Dict[str, Any]) -> List[Dict[str, str]]:
        """Source refs recorded before the allowlist that would be rejected today (e.g. generated files)."""
        out = []
        for src in state.get("source_refs", []):
            if src.get("kind") == "file":
                reason = self.source_rejection((self._workspace / src["ref"]).resolve())
                if reason:
                    out.append({"ref": src["ref"], "reason": reason})
        return out

    # ---------- artifacts (agent output inside the pilot store) ----------
    def artifact_ref(self, path: str, creator: str, actor: str) -> Dict[str, Any]:
        abs_path = self._resolve(path, "ARTIFACT")
        store = self.root.resolve()
        if store not in abs_path.parents:
            raise ProjectError(f"ARTIFACT_OUTSIDE_PILOT_STORE: {path} (artifacts must live under {self._rel(store)})")
        if abs_path.name in STORE_FILES and (abs_path.parent == store or abs_path.parent.parent == store / TASKS_DIR):
            raise StateError(f"ARTIFACT_IS_STATE_FILE: {path}")
        return {"path": self._rel(abs_path), "sha256": _sha256(abs_path), "creator": creator,
                "review_status": "PENDING_REVIEW", "registered_by": actor, "registered_at": _now()}

    def stale_artifacts(self, state: Dict[str, Any]) -> List[Dict[str, str]]:
        return self._stale(state.get("artifacts", []), "path", lambda a: True)

    def _stale(self, items, key, select) -> List[Dict[str, str]]:
        stale = []
        for item in items:
            if not select(item):
                continue
            p = self._workspace / item[key]
            current = _sha256(p) if p.is_file() else None
            if current != item.get("sha256"):
                stale.append({key: item[key], "recorded": item.get("sha256"), "current": current})
        return stale

    # ---------- read ----------
    def _read(self, path: Path) -> Dict[str, Any]:
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            raise StateError(f"STATE_INVALID: {path}") from None
        if state.get("schema") not in (SCHEMA,) + LEGACY_SCHEMAS or state.get("project_id") != self.project_id:
            raise StateError(f"STATE_INVALID: {path}")
        state.setdefault("artifacts", [])
        return state

    def load(self, task_id: str) -> Dict[str, Any]:
        path = self.state_path(task_id)
        if not path.is_file():
            raise StateError(f"TASK_NOT_FOUND: {self.project_id}/{task_id}")
        state = self._read(path)
        if state.get("task_id") != task_id:
            raise StateError(f"TASK_NOT_FOUND: {task_id} ({path.parent} holds {state.get('task_id')})")
        return state

    def list_tasks(self) -> List[Dict[str, Any]]:
        """Every task of this project, root slot first. An unreadable task is reported, never skipped."""
        paths = [self.root / "state.json"] + sorted((self.root / TASKS_DIR).glob("*/state.json"))
        return [self._summary(p) for p in paths if p.is_file()]

    def _summary(self, path: Path) -> Dict[str, Any]:
        in_slot = path.parent == self.root
        entry = {"location": "ROOT_SLOT" if in_slot else "TASKS", "path": str(path)}
        try:
            state = self._read(path)
        except (StateError, OSError) as exc:
            return {**entry, "task_id": path.parent.name, "status": "INVALID", "reason": str(exc)}
        if not in_slot and state.get("task_id") != path.parent.name:
            return {**entry, "task_id": path.parent.name, "status": "INVALID", "reason": f"holds {state.get('task_id')}"}
        return {**entry, **{k: state.get(k) for k in SUMMARY_FIELDS}}

    # ---------- write ----------
    def _new_state(self, task_id: str, objective: str, actor: str, refs: List[Dict[str, Any]],
                   next_actions: Iterable[str], status: str, now: str) -> Dict[str, Any]:
        return {
            "schema": SCHEMA, "project_id": self.project_id, "task_id": task_id,
            "objective": objective, "status": self._status(status), "version": 1,
            "created_at": now, "updated_at": now, "updated_by": actor,
            "completed_steps": [], "decisions": [], "source_refs": refs,
            "next_actions": list(next_actions), "open_questions": [],
            "evidence_refs": [], "test_runs": [], "artifacts": [],
        }

    def create(self, task_id: str, objective: str, actor: str, source_refs: Iterable[str] = (),
               next_actions: Iterable[str] = (), status: str = "OPEN") -> Dict[str, Any]:
        """Fill the root slot, the original single-task path. New work goes through create_task()."""
        refs = [self.source_ref(r) for r in source_refs]
        self._check_task_id(task_id)
        with self._lock(self.root):
            if (self.root / "state.json").exists():
                raise StateConflict(f"TASK_EXISTS: pilot store {self.root} already holds {self.current_task_id()}")
            if (self._own_dir(task_id) / "state.json").exists():
                raise StateConflict(f"TASK_EXISTS: {self.project_id}/{task_id}")
            now = _now()
            state = self._new_state(task_id, objective, actor, refs, next_actions, status, now)
            self._write(self.root, state, {"op": "create", "actor": actor, "version": 1, "at": now})
            return state

    def create_task(self, task_id: str, objective: str, actor: str, source_refs: Iterable[str] = (),
                    next_actions: Iterable[str] = (), status: str = "OPEN", ledger: bool = False) -> Dict[str, Any]:
        """Start a task in its own directory. `ledger` marks one whose lifecycle the task ledger owns."""
        refs = [self.source_ref(r) for r in source_refs]
        self._check_task_id(task_id)
        self._status(status)
        if self._in_root_slot(task_id):
            raise StateConflict(f"TASK_EXISTS: {self.project_id}/{task_id}")
        directory = self._own_dir(task_id)
        with self._lock(directory):
            if (directory / "state.json").exists():
                raise StateConflict(f"TASK_EXISTS: {self.project_id}/{task_id}")
            now = _now()
            state = self._new_state(task_id, objective, actor, refs, next_actions, status, now)
            if ledger:
                state["ledger"] = True
            self._write(directory, state, {"op": "create", "actor": actor, "version": 1, "at": now})
            return state

    def _writable(self, task_id: str, expected_version: int) -> Dict[str, Any]:
        """The stored task, if the caller's version is current and the task is still open. Call under the lock."""
        current = self.load(task_id)
        if current["version"] != expected_version:
            raise StateConflict(
                f"VERSION_CONFLICT: {self.project_id}/{task_id} is at version {current['version']}, "
                f"caller expected {expected_version}; reload and re-apply")
        if current.get("closure"):
            raise StateError(f"TASK_CLOSED: {self.project_id}/{task_id} ended with {current['closure'].get('outcome')}")
        return current

    def update(self, task_id: str, expected_version: int, actor: str, *,
               status: Optional[str] = None, objective: Optional[str] = None,
               append: Optional[Dict[str, List[Any]]] = None,
               replace: Optional[Dict[str, List[Any]]] = None,
               artifacts: Sequence[Tuple[str, str]] = (),
               remove_sources: Sequence[str] = (),
               note: str = "") -> Dict[str, Any]:
        """Apply a change only if the stored version still equals expected_version.

        artifacts: (workspace-relative path, creator) pairs to register or re-hash.
        remove_sources: recorded source refs to drop (e.g. generated files recorded before v2).
        """
        append, replace = append or {}, replace or {}
        for field in list(append) + list(replace):
            if field not in LIST_FIELDS:
                raise StateError(f"UNKNOWN_FIELD: {field}")
        new_refs = [self.source_ref(r) for r in append.get("source_refs", [])]
        new_artifacts = [self.artifact_ref(p, c, actor) for p, c in artifacts]
        self.load(task_id)  # an unknown task must fail before its lock creates a directory for it
        with self._lock(self.task_dir(task_id)):
            current = self._writable(task_id, expected_version)
            if status in TERMINAL_STATUSES and current.get("ledger"):
                raise StateError(f"USE_PAM_TASK_CLOSE: {self.project_id}/{task_id} is closed through the task ledger")
            state = copy.deepcopy(current)
            now = _now()
            migrated = state.get("schema") != SCHEMA
            state["schema"] = SCHEMA
            recorded = {s["ref"] for s in state["source_refs"]}
            missing = [r for r in remove_sources if r not in recorded]
            if missing:
                raise StateError(f"SOURCE_NOT_RECORDED: {missing}")
            state["source_refs"] = [s for s in state["source_refs"] if s["ref"] not in set(remove_sources)]
            by_path = {a["path"]: a for a in state["artifacts"]}
            for art in new_artifacts:
                old = by_path.get(art["path"])
                if old and old["sha256"] == art["sha256"]:
                    continue  # unchanged content keeps its record
                if old:
                    art["previous_sha256"] = old["sha256"]
                by_path[art["path"]] = art
            state["artifacts"] = list(by_path.values())
            for field, values in replace.items():
                state[field] = [self.source_ref(v) for v in values] if field == "source_refs" else list(values)
            for field, values in append.items():
                if field == "source_refs":
                    known = {s["ref"] for s in state["source_refs"]}
                    state["source_refs"] += [r for r in new_refs if r["ref"] not in known]
                elif field == "completed_steps":
                    state[field] += [v if isinstance(v, dict) else {"step": v, "at": now, "by": actor} for v in values]
                else:
                    state[field] += list(values)
            if status:
                state["status"] = self._status(status)
            if objective:
                state["objective"] = objective
            state["version"] = expected_version + 1
            state["updated_at"] = now
            state["updated_by"] = actor
            fields = set(append) | set(replace) | ({"status"} if status else set())
            fields |= ({"artifacts"} if new_artifacts else set()) | ({"source_refs"} if remove_sources else set())
            event = {"op": "update", "actor": actor, "version": state["version"], "at": now, "note": note,
                     "fields": sorted(fields)}
            if remove_sources:
                event["removed_sources"] = list(remove_sources)
            if new_artifacts:
                event["artifacts"] = [{"path": a["path"], "sha256": a["sha256"]} for a in new_artifacts]
            if migrated:
                event["schema_migrated"] = f"{current.get('schema')} -> {SCHEMA}"
            self._write(self.task_dir(task_id), state, event)
            return state

    def close(self, task_id: str, expected_version: int, actor: str, status: str, outcome: str,
              summary: str = "", evidence: Sequence[str] = ()) -> Dict[str, Any]:
        """Record how the task ended; the only path that writes `closure`."""
        self.load(task_id)
        with self._lock(self.task_dir(task_id)):
            state = copy.deepcopy(self._writable(task_id, expected_version))
            now = _now()
            state["schema"] = SCHEMA
            state["status"] = self._status(status)
            state["closure"] = {"outcome": outcome, "status": status, "summary": summary, "evidence": list(evidence),
                                "at": now, "by": actor}
            state["version"] = expected_version + 1
            state["updated_at"] = now
            state["updated_by"] = actor
            self._write(self.task_dir(task_id), state, {"op": "close", "actor": actor, "version": state["version"],
                                                        "at": now, "outcome": outcome, "status": status})
            return state

    @staticmethod
    def _status(value: str) -> str:
        if value not in STATUSES:
            raise StateError(f"INVALID_STATUS: {value}")
        return value

    def _write(self, d: Path, state: Dict[str, Any], event: Dict[str, Any]) -> None:
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / f".state.json.{os.getpid()}.tmp"
        with tmp.open("w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, d / "state.json")
        with (d / "events.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
        (d / "handoff.md").write_text(render_handoff(state), encoding="utf-8")

    class _LockCtx:
        def __init__(self, path: Path, timeout: float):
            self.path, self.timeout, self.fd = path, timeout, None

        def __enter__(self):
            self.path.parent.mkdir(parents=True, exist_ok=True)
            deadline = time.monotonic() + self.timeout
            while True:
                try:
                    self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                    os.write(self.fd, f"{os.getpid()} {_now()}\n".encode())
                    return self
                except FileExistsError:
                    if time.monotonic() >= deadline:
                        raise LockTimeout(f"LOCK_HELD: {self.path} (remove only after confirming no writer is running)")
                    time.sleep(0.02)

        def __exit__(self, *exc):
            os.close(self.fd)
            os.unlink(self.path)
            return False

    def _lock(self, directory: Path) -> "TaskStateStore._LockCtx":
        return self._LockCtx(directory / ".state.lock", LOCK_TIMEOUT_S)


def render_handoff(state: Dict[str, Any]) -> str:
    def bullets(items, fmt=str):
        return "\n".join(f"- {fmt(i)}" for i in items) or "- (none)"

    def step(s):
        ev = f" — evidence: {', '.join(s.get('evidence', []))}" if s.get("evidence") else ""
        return f"{s.get('step')} ({s.get('by')}, {s.get('at')}){ev}"

    def decision(d):
        if isinstance(d, dict):
            return f"{d.get('id', '')} {d.get('text', '')} — source: {d.get('source', '?')}".strip()
        return str(d)

    def src(s):
        return f"`{s['ref']}`" + (f" ({s['sha256'][:19]}…)" if s.get("sha256") else "")

    def art(a):
        return f"`{a['path']}` — {a['review_status']}, created by {a['creator']} ({a['sha256'][:19]}…)"

    closure = state.get("closure")
    ended = ""
    if closure:
        evidence = f" — evidence: {', '.join(closure['evidence'])}" if closure.get("evidence") else ""
        ended = (f"\n## Closure\n- {closure['outcome']} ({closure['by']}, {closure['at']}){evidence}\n"
                 + (f"- {closure['summary']}\n" if closure.get("summary") else ""))

    return f"""# HANDOFF — {state['project_id']} / {state['task_id']}

> Generated from `state.json` version {state['version']} at {state['updated_at']} by {state['updated_by']}.
> Do not edit by hand. Paths are relative to the workspace root. Resume: `python3 -m qc_harness.state show {state['project_id']} {state['task_id']}`.
> Update only with `python3 -m qc_harness.state update … --expected-version {state['version']}`.

**Objective:** {state['objective']}
**Status:** {state['status']}

## Completed steps
{bullets(state['completed_steps'], step)}

## Confirmed decisions
{bullets(state['decisions'], decision)}

## Open questions
{bullets(state['open_questions'])}

## Next actions
{bullets(state['next_actions'])}

## Test runs
{bullets(state['test_runs'])}

## Evidence
{bullets(state['evidence_refs'])}

## Source references (allowlisted origins)
{bullets(state['source_refs'], src)}

## Artifacts (agent output — not verified knowledge until reviewed)
{bullets(state.get('artifacts', []), art)}
{ended}"""
