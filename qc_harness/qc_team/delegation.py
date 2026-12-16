"""Bounded local QC worker contracts; no connector, LLM or native spawn calls.

Callbacks are trusted local Python code, not a security sandbox. They must use
WorkerContext.authorize for their capabilities and cooperate with cancellation.
Only read-only, independent work is eligible for local thread fan-out. Mutable
work is serialized. Native multi-agent integration is deliberately not implied.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from threading import Event
from typing import Any, Callable, Mapping, Optional, Tuple


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _timestamp(value: str) -> datetime:
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Timezone required")
    return stamp


def _within(path: str, root: str) -> bool:
    candidate, boundary = Path(path).resolve(), Path(root).resolve()
    return candidate == boundary or boundary in candidate.parents


READ_ACTIONS = frozenset({"READ_LOCAL", "STATIC_ANALYSIS"})
LOCAL_ACTIONS = READ_ACTIONS | {"WRITE_ARTIFACT"}
EXTERNAL_ACTIONS = frozenset({"JIRA_WRITE", "CHAT_SEND", "DRIVE_UPLOAD", "DEPLOY",
                              "DYNAMIC_TEST", "CREDENTIAL_WRITE"})


@dataclass(frozen=True)
class Budget:
    max_tokens: int
    deadline_at: str
    max_retries: int = 0
    backoff_seconds: float = 0.0

    def __post_init__(self):
        if self.max_tokens <= 0 or not 0 <= self.max_retries <= 3:
            raise ValueError("Positive token ceiling and retries in 0..3 required")
        if not 0 <= self.backoff_seconds <= 10:
            raise ValueError("Backoff must be in 0..10 seconds")
        _timestamp(self.deadline_at)


@dataclass(frozen=True)
class TaskEnvelope:
    task_id: str
    project_id: str
    role: str
    objective: str
    scope: Tuple[str, ...]
    read_paths: Tuple[str, ...]
    allowed_tools: Tuple[str, ...]
    allowed_actions: Tuple[str, ...]
    source_refs: Tuple[Any, ...]
    expected_artifacts: Tuple[str, ...]
    budget: Budget
    dependency_ids: Tuple[str, ...] = ()
    stop_conditions: Tuple[str, ...] = ()
    reviewer_id: str = ""
    shared_resources: Tuple[str, ...] = ()
    parent_task_id: str = ""
    lane: str = "STANDARD"
    project_root: str = ""
    jira_project_key: Optional[str] = None

    def __post_init__(self):
        if not all((self.task_id, self.project_id, self.role, self.objective, self.scope)):
            raise ValueError("Task identity, objective and bounded scope required")
        if self.lane not in {"FAST", "STANDARD", "DEEP", "EXECUTION"}:
            raise ValueError("Unknown workload lane")
        if not self.allowed_actions or not set(self.allowed_actions) <= LOCAL_ACTIONS:
            raise ValueError("Local orchestrator grants only local capabilities")
        if self.budget.max_retries and not set(self.allowed_actions) <= READ_ACTIONS:
            raise ValueError("Mutable callbacks cannot be automatically retried")
        if self.project_root and any(not _within(p, self.project_root) for p in self.read_paths):
            raise ValueError("Read path escapes project root")
        if len(set(self.expected_artifacts)) != len(self.expected_artifacts):
            raise ValueError("Duplicate artifact ownership")


@dataclass(frozen=True)
class TaskResult:
    task_id: str
    project_id: str
    status: str
    artifacts: Tuple[str, ...] = ()
    claims_with_evidence: Tuple[Mapping[str, Any], ...] = ()
    questions: Tuple[str, ...] = ()
    blockers: Tuple[str, ...] = ()
    risks: Tuple[str, ...] = ()
    cost_if_available: Optional[Mapping[str, Any]] = None
    changes_requested: Tuple[str, ...] = ()
    observed_at: str = field(default_factory=utc_now)

    def __post_init__(self):
        if self.status not in {"COMPLETED", "BLOCKED", "INFRA_ERROR", "CANCELLED",
                               "STALE", "NEEDS_RECONCILIATION"}:
            raise ValueError("Worker status is not an application PASS verdict")
        _timestamp(self.observed_at)
        for claim in self.claims_with_evidence:
            if not all(key in claim for key in ("claim_id", "value", "source_refs")):
                raise ValueError("Claims need identity, value and provenance")
            if not claim["source_refs"]:
                raise ValueError("Claims without provenance cannot be aggregated")


@dataclass(frozen=True)
class BatchResult:
    mode: str
    results: Tuple[TaskResult, ...]
    status: str
    conflicts: Tuple[Mapping[str, Any], ...] = ()
    native_agents_spawned: int = 0


class WorkerContext:
    """Cooperative capability checks; never execute a tool merely by checking it."""

    def __init__(self, envelope: TaskEnvelope, cancelled: Event):
        self.envelope, self.cancelled = envelope, cancelled
        self.tokens_used = 0

    def checkpoint(self):
        if self.cancelled.is_set():
            raise InterruptedError("Cancelled")
        if datetime.now(timezone.utc) >= _timestamp(self.envelope.budget.deadline_at):
            raise TimeoutError("Worker deadline expired")

    def record_tokens(self, measured_tokens: int):
        if measured_tokens < 0:
            raise ValueError("Negative token measurement")
        self.tokens_used += measured_tokens
        if self.tokens_used > self.envelope.budget.max_tokens:
            raise PermissionError("Token budget exhausted")

    def authorize(self, tool: str, action: str, path: Optional[str] = None):
        self.checkpoint()
        if tool not in self.envelope.allowed_tools or action not in self.envelope.allowed_actions:
            raise PermissionError("Tool/action outside worker capability")
        if action == "READ_LOCAL" and (not path or not any(
                _within(path, root) for root in self.envelope.read_paths)):
            raise PermissionError("Read outside worker path scope")
        if action == "WRITE_ARTIFACT" and (not path or Path(path).resolve() not in {
                Path(p).resolve() for p in self.envelope.expected_artifacts}):
            raise PermissionError("Worker is not artifact owner")


class Orchestrator:
    """Local callback scheduler with fail-closed isolation and dependency handling.

    ``parallel_local`` opts into Python threads for independent static work.
    ``native_available`` is only recorded capability input; no native adapter is
    installed here. Uncooperative callbacks cannot be forcibly stopped by Python
    threads, so this scheduler is not suitable for untrusted or live I/O workers.
    """

    def __init__(self, max_workers: int = 2, *, parallel_local: bool = False,
                 native_available: bool = False,
                 parent_envelopes: Optional[Mapping[str, TaskEnvelope]] = None):
        if not 1 <= max_workers <= 3:
            raise ValueError("Concurrency must be 1..3")
        self.max_workers, self.parallel_local = max_workers, parallel_local
        self.native_available = native_available
        self.parents = parent_envelopes or {}
        self.cancelled = Event()
        self._completed_ids = set()

    def cancel(self):
        self.cancelled.set()

    def _validate(self, tasks):
        ids, owners, parent_budgets = set(), set(), {}
        for task in tasks:
            if task.task_id in ids or task.task_id in self._completed_ids:
                raise ValueError("Duplicate task/run: use a new identity for resume")
            ids.add(task.task_id)
            artifacts = {str(Path(p).resolve()) for p in task.expected_artifacts}
            if owners & artifacts:
                raise ValueError("One mutable artifact must have one owner")
            owners.update(artifacts)
            if task.parent_task_id:
                parent = self.parents.get(task.parent_task_id)
                if not parent or parent.project_id != task.project_id:
                    raise PermissionError("Missing parent or cross-project delegation")
                if (not set(task.scope) <= set(parent.scope)
                        or not set(task.allowed_tools) <= set(parent.allowed_tools)
                        or not set(task.allowed_actions) <= set(parent.allowed_actions)
                        or any(not any(_within(p, root) for root in parent.read_paths)
                               for p in task.read_paths)
                        or not set(task.expected_artifacts) <= set(parent.expected_artifacts)
                        or any(ref not in parent.source_refs for ref in task.source_refs)
                        or task.project_root != parent.project_root
                        or task.budget.max_tokens > parent.budget.max_tokens
                        or _timestamp(task.budget.deadline_at) > _timestamp(parent.budget.deadline_at)):
                    raise PermissionError("Delegation widens parent scope or budget")
                parent_budgets[task.parent_task_id] = (
                    parent_budgets.get(task.parent_task_id, 0) + task.budget.max_tokens)
                if parent_budgets[task.parent_task_id] > parent.budget.max_tokens:
                    raise PermissionError("Child token ceilings exceed parent budget")
        if any(set(task.dependency_ids) - ids for task in tasks):
            raise ValueError("Unknown dependency")

    @staticmethod
    def _status(task, status, reason):
        return TaskResult(task.task_id, task.project_id, status, blockers=(reason,))

    def _execute(self, task, worker):
        context = WorkerContext(task, self.cancelled)
        for attempt in range(task.budget.max_retries + 1):
            try:
                context.checkpoint()
                result = worker(task, context)
                context.checkpoint()
                if not isinstance(result, TaskResult):
                    raise ValueError("Worker did not return TaskResult")
                if (result.task_id != task.task_id or result.project_id != task.project_id
                        or not set(result.artifacts) <= set(task.expected_artifacts)):
                    raise PermissionError("Worker output identity/artifact scope mismatch")
                return result
            except InterruptedError:
                return self._status(task, "CANCELLED", "Cooperative cancellation")
            except TimeoutError:
                return self._status(task, "STALE", "Deadline expired; revalidate before resuming")
            except (PermissionError, ValueError) as exc:
                return self._status(task, "BLOCKED", type(exc).__name__)
            except Exception as exc:
                if attempt == task.budget.max_retries:
                    # Avoid copying exception messages that may contain private data.
                    return self._status(task, "INFRA_ERROR", type(exc).__name__)
                if self.cancelled.wait(task.budget.backoff_seconds * (attempt + 1)):
                    return self._status(task, "CANCELLED", "Cancelled during backoff")

    def run(self, envelopes, worker: Callable[[TaskEnvelope, WorkerContext], TaskResult]) -> BatchResult:
        tasks = tuple(envelopes)
        self._validate(tasks)
        pending, results = list(tasks), {}
        used_threads = False
        while pending:
            ready = [t for t in pending if set(t.dependency_ids) <= results.keys()]
            if not ready:
                for task in pending:
                    results[task.task_id] = self._status(task, "BLOCKED", "Dependency cycle")
                break
            eligible = []
            for task in ready:
                if any(results[d].status != "COMPLETED" for d in task.dependency_ids):
                    results[task.task_id] = self._status(task, "BLOCKED", "Dependency incomplete")
                    pending.remove(task)
                else:
                    eligible.append(task)
            # Mutable, shared-state, EXECUTION and FAST lanes always serialize.
            independent = [t for t in eligible if set(t.allowed_actions) <= READ_ACTIONS
                           and not t.shared_resources and t.lane not in {"FAST", "EXECUTION"}]
            if self.parallel_local and self.max_workers > 1 and len(independent) > 1:
                batch = independent[:self.max_workers]
                used_threads = True
                with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                    futures = {t.task_id: executor.submit(self._execute, t, worker) for t in batch}
                    for task in batch:
                        results[task.task_id] = futures[task.task_id].result()
                        pending.remove(task)
            elif eligible:
                task = eligible[0]
                results[task.task_id] = self._execute(task, worker)
                pending.remove(task)
        ordered = tuple(results[t.task_id] for t in tasks)
        self._completed_ids.update(t.task_id for t in tasks)
        claims, conflicts = {}, []
        for result in ordered:
            for claim in result.claims_with_evidence:
                key = result.project_id, claim["claim_id"]
                attributed = dict(claim, author_task_id=result.task_id, observed_at=result.observed_at)
                previous = claims.setdefault(key, [])
                if previous and any(item["value"] != claim["value"] for item in previous):
                    conflicts.append({"project_id": key[0], "claim_id": key[1],
                                      "status": "NEEDS_RECONCILIATION",
                                      "outputs": tuple(previous + [attributed])})
                previous.append(attributed)
        status = ("NEEDS_RECONCILIATION" if conflicts else
                  "COMPLETED" if all(r.status == "COMPLETED" for r in ordered) else "PARTIAL")
        return BatchResult("THREADED_LOCAL" if used_threads else "SEQUENTIAL_LOCAL",
                           ordered, status, tuple(conflicts))
