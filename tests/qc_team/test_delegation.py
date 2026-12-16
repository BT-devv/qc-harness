"""Synthetic local scheduler checks; no application or connector execution."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Lock
import unittest

from qc_harness.qc_team.delegation import Budget, Orchestrator, TaskEnvelope, TaskResult


def envelope(task_id="a", project="ALPHA", **changes):
    task = TaskEnvelope(task_id, project, "INVESTIGATOR", "Inspect synthetic source",
                        ("voucher",), ("/tmp/qc-source",), ("read",),
                        ("READ_LOCAL",), ("fixture:source",), (),
                        Budget(100, (datetime.now(timezone.utc) + timedelta(minutes=1)).isoformat()))
    return replace(task, **changes)


def complete(task, context):
    context.checkpoint()
    return TaskResult(task.task_id, task.project_id, "COMPLETED")


class DelegationTests(unittest.TestCase):
    def test_native_unavailable_falls_back_truthfully(self):
        result = Orchestrator(native_available=False).run([envelope(), envelope("b")], complete)
        self.assertEqual(result.mode, "SEQUENTIAL_LOCAL")
        self.assertEqual(result.native_agents_spawned, 0)
        self.assertEqual(result.status, "COMPLETED")

    def test_four_projects_are_isolated_with_bounded_fanout(self):
        rendezvous = Barrier(2, timeout=2)
        running, peak = 0, 0
        lock = Lock()

        def worker(task, context):
            nonlocal running, peak
            with lock:
                running += 1
                peak = max(peak, running)
            rendezvous.wait()
            with lock:
                running -= 1
            return TaskResult(task.task_id, task.project_id, "COMPLETED",
                              claims_with_evidence=({"claim_id": "stacking", "value": task.project_id,
                                                     "source_refs": ("fixture:" + task.project_id,)},))

        tasks = [envelope(str(i), p) for i, p in enumerate(("ALPHA", "GAMMA", "DELTA", "BETA_POS"))]
        result = Orchestrator(max_workers=2, parallel_local=True).run(tasks, worker)
        self.assertEqual(result.mode, "THREADED_LOCAL")
        self.assertEqual(peak, 2)
        self.assertFalse(result.conflicts)
        self.assertEqual([r.project_id for r in result.results], [t.project_id for t in tasks])

    def test_shared_resource_is_serialized_across_projects(self):
        running, peak = 0, 0

        def worker(task, context):
            nonlocal running, peak
            running += 1
            peak = max(peak, running)
            running -= 1
            return complete(task, context)

        tasks = [envelope("a", "GAMMA", shared_resources=("tenant:shared",)),
                 envelope("b", "DELTA", shared_resources=("tenant:shared",))]
        result = Orchestrator(parallel_local=True).run(tasks, worker)
        self.assertEqual(result.mode, "SEQUENTIAL_LOCAL")
        self.assertEqual(peak, 1)

    def test_parent_scope_cannot_expand(self):
        parent = envelope("parent")
        child = envelope("child", parent_task_id="parent", read_paths=("/etc",))
        with self.assertRaises(PermissionError):
            Orchestrator(parent_envelopes={"parent": parent}).run([child], complete)

    def test_child_cannot_cross_project(self):
        parent = envelope("parent")
        child = envelope("child", "GAMMA", parent_task_id="parent")
        with self.assertRaises(PermissionError):
            Orchestrator(parent_envelopes={"parent": parent}).run([child], complete)

    def test_children_share_parent_budget_and_source_scope(self):
        parent = envelope("parent")
        first = envelope("a", parent_task_id="parent", budget=parent.budget)
        second = envelope("b", parent_task_id="parent", budget=parent.budget)
        with self.assertRaises(PermissionError):
            Orchestrator(parent_envelopes={"parent": parent}).run([first, second], complete)
        child = replace(first, source_refs=("fixture:other-project",))
        with self.assertRaises(PermissionError):
            Orchestrator(parent_envelopes={"parent": parent}).run([child], complete)

    def test_path_traversal_and_symlink_escape(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            root.mkdir()
            (root / "escape").symlink_to(Path(tmp))
            with self.assertRaises(ValueError):
                envelope(read_paths=(str(root / "escape" / "private"),), project_root=str(root))
            with self.assertRaises(ValueError):
                envelope(read_paths=(str(root / ".." / "private"),), project_root=str(root))

    def test_worker_tool_and_path_permissions(self):
        def unauthorized(task, context):
            context.authorize("read", "READ_LOCAL", "/etc/passwd")
            return complete(task, context)

        result = Orchestrator().run([envelope()], unauthorized)
        self.assertEqual(result.results[0].status, "BLOCKED")

    def test_external_actions_never_granted(self):
        for action in ("JIRA_WRITE", "CHAT_SEND", "DRIVE_UPLOAD", "DEPLOY", "DYNAMIC_TEST"):
            with self.subTest(action=action), self.assertRaises(ValueError):
                envelope(allowed_actions=(action,))

    def test_duplicate_run_is_rejected(self):
        runner = Orchestrator()
        task = envelope()
        runner.run([task], complete)
        with self.assertRaises(ValueError):
            runner.run([task], complete)

    def test_same_artifact_cannot_have_two_owners(self):
        tasks = [envelope("a", expected_artifacts=("/tmp/result.json",)),
                 envelope("b", expected_artifacts=("/tmp/result.json",))]
        with self.assertRaises(ValueError):
            Orchestrator().run(tasks, complete)

    def test_worker_cannot_return_another_project(self):
        def worker(task, context):
            return TaskResult(task.task_id, "DELTA", "COMPLETED")

        self.assertEqual(Orchestrator().run([envelope()], worker).results[0].status, "BLOCKED")

    def test_conflicting_claims_preserve_both_sources(self):
        def worker(task, context):
            return TaskResult(task.task_id, task.project_id, "COMPLETED", claims_with_evidence=(
                {"claim_id": "refund.rounding", "value": task.task_id, "source_refs": ("fixture:" + task.task_id,)},))

        result = Orchestrator().run([envelope("old"), envelope("new")], worker)
        self.assertEqual(result.status, "NEEDS_RECONCILIATION")
        self.assertEqual([c["value"] for c in result.conflicts[0]["outputs"]], ["old", "new"])
        self.assertEqual(len(result.results), 2)

    def test_partial_failure_blocks_only_dependents(self):
        def worker(task, context):
            if task.task_id == "a":
                raise RuntimeError("synthetic infrastructure outage")
            return complete(task, context)

        result = Orchestrator().run([envelope("a"), envelope("b", dependency_ids=("a",)),
                                     envelope("c")], worker)
        self.assertEqual([r.status for r in result.results], ["INFRA_ERROR", "BLOCKED", "COMPLETED"])
        self.assertEqual(result.status, "PARTIAL")

    def test_cancellation_and_stale_deadline(self):
        runner = Orchestrator()
        runner.cancel()
        self.assertEqual(runner.run([envelope()], complete).results[0].status, "CANCELLED")
        old = Budget(100, (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat())
        self.assertEqual(Orchestrator().run([envelope(budget=old)], complete).results[0].status, "STALE")

    def test_retry_and_token_budget_are_bounded(self):
        calls = []

        def transient(task, context):
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("fixture transient")
            return complete(task, context)

        task = envelope()
        task = replace(task, budget=replace(task.budget, max_retries=1))
        self.assertEqual(Orchestrator().run([task], transient).status, "COMPLETED")
        self.assertEqual(len(calls), 2)

        def costly(task, context):
            context.record_tokens(101)
            return complete(task, context)

        self.assertEqual(Orchestrator().run([envelope()], costly).results[0].status, "BLOCKED")
        with self.assertRaises(ValueError):
            replace(task, allowed_actions=("WRITE_ARTIFACT",))

    def test_dependency_cycles_and_unknowns(self):
        with self.assertRaises(ValueError):
            Orchestrator().run([envelope(dependency_ids=("missing",))], complete)
        tasks = [envelope("a", dependency_ids=("b",)), envelope("b", dependency_ids=("a",))]
        result = Orchestrator().run(tasks, complete)
        self.assertTrue(all(r.status == "BLOCKED" for r in result.results))

    def test_no_unproven_claim_or_application_pass(self):
        with self.assertRaises(ValueError):
            TaskResult("a", "ALPHA", "PASS")
        with self.assertRaises(ValueError):
            TaskResult("a", "ALPHA", "COMPLETED", claims_with_evidence=(
                {"claim_id": "x", "value": True, "source_refs": ()},))


if __name__ == "__main__":
    unittest.main()
