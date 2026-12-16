"""Cross-agent task state: optimistic versioning, no silent overwrite, project isolation, provenance."""
import json
import multiprocessing
import os
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from qc_harness.state.__main__ import main as state_cli

from qc_harness.state import ProjectError, StateConflict, StateError, TaskStateStore, resolve_project


def _make_workspace(tmp: Path) -> Path:
    ws = tmp / "ws"
    for root in ("Alpha/Requirement", "Alpha/Codebase", "KAPPA-CLINIC/Document", "pam/runtime/.pam/pilots/alpha"):
        (ws / root).mkdir(parents=True)
    (ws / "Alpha/Requirement/spec.md").write_text("rule v1\n", encoding="utf-8")
    (ws / "Alpha/AGENTS.md").write_text("rules\n", encoding="utf-8")
    (ws / "Alpha/Codebase/app.ts").write_text("code\n", encoding="utf-8")
    (ws / "KAPPA-CLINIC/Document/frs.md").write_text("beta\n", encoding="utf-8")
    (ws / "pam/runtime/.pam/pilots/alpha/context.md").write_text("generated\n", encoding="utf-8")
    ctx = {"workspace": str(ws), "projects": {
        "ALPHA": {"root": "Alpha", "subtrees": ["Requirement"]}, "KAPPA": {"root": "KAPPA-CLINIC"}}}
    path = tmp / "context.json"
    path.write_text(json.dumps(ctx), encoding="utf-8")
    return path


def _racer(ctx_path, pilot_root, agent, barrier, out):
    os.environ["PAM_PILOT_ROOT"] = pilot_root
    store = TaskStateStore("ALPHA", Path(ctx_path))
    barrier.wait()
    try:
        store.update("ALPHA-1", 1, agent, append={"completed_steps": [f"step by {agent}"]})
        out.put((agent, "ok"))
    except StateConflict:
        out.put((agent, "conflict"))


class TaskStateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ctx = _make_workspace(self.tmp)
        self._old = os.environ.get("PAM_PILOT_ROOT")
        self.ws = self.tmp / "ws"
        os.environ["PAM_PILOT_ROOT"] = str(self.ws / "pam/runtime/.pam/pilots")
        self.store = TaskStateStore("ALPHA", self.ctx)
        self.store.create("ALPHA-1", "objective", "claude:test", ["Alpha/Requirement/spec.md", "jira:ALPHA-1"],
                          ["next 1"])

    def tearDown(self):
        if self._old is None:
            os.environ.pop("PAM_PILOT_ROOT", None)
        else:
            os.environ["PAM_PILOT_ROOT"] = self._old

    def test_create_records_schema_hashes_and_handoff(self):
        s = self.store.load("ALPHA-1")
        self.assertEqual((s["schema"], s["project_id"], s["version"]), ("qc_harness.task_state.v2", "ALPHA", 1))
        self.assertEqual(s["artifacts"], [])
        self.assertTrue(s["source_refs"][0]["sha256"].startswith("sha256:"))
        handoff = (self.store.root / "handoff.md").read_text(encoding="utf-8")
        self.assertIn("--expected-version 1", handoff)
        self.assertEqual(self.store.root.name, "alpha")
        self.assertEqual(self.store.current_task_id(), "ALPHA-1")

    def test_stale_writer_gets_conflict_not_overwrite(self):
        self.store.update("ALPHA-1", 1, "claude:a", append={"completed_steps": ["first"]})
        with self.assertRaises(StateConflict):
            self.store.update("ALPHA-1", 1, "codex:b", append={"completed_steps": ["second"]})
        s = self.store.load("ALPHA-1")
        self.assertEqual(s["version"], 2)
        self.assertEqual([c["step"] for c in s["completed_steps"]], ["first"])

    def test_duplicate_create_is_conflict(self):
        with self.assertRaises(StateConflict):
            self.store.create("ALPHA-1", "again", "codex:b")
        with self.assertRaises(StateConflict):
            self.store.create("ALPHA-2", "second task in same pilot store", "codex:b")
        with self.assertRaises(StateError):
            self.store.load("ALPHA-2")

    def test_concurrent_threads_exactly_one_wins(self):
        results, barrier = [], threading.Barrier(8)

        def go(i):
            barrier.wait()
            try:
                self.store.update("ALPHA-1", 1, f"agent{i}", append={"completed_steps": [f"s{i}"]})
                results.append("ok")
            except StateConflict:
                results.append("conflict")

        threads = [threading.Thread(target=go, args=(i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(results.count("ok"), 1)
        self.assertEqual(results.count("conflict"), 7)
        s = self.store.load("ALPHA-1")
        self.assertEqual((s["version"], len(s["completed_steps"])), (2, 1))
        events = (self.store.task_dir("ALPHA-1") / "events.jsonl").read_text().splitlines()
        self.assertEqual(len(events), 2)

    def test_concurrent_processes_exactly_one_wins(self):
        ctx = multiprocessing.get_context("fork")
        barrier, out = ctx.Barrier(2), ctx.Queue()
        procs = [ctx.Process(target=_racer, args=(str(self.ctx), os.environ["PAM_PILOT_ROOT"], a, barrier, out))
                 for a in ("claude:p1", "codex:p2")]
        for p in procs:
            p.start()
        for p in procs:
            p.join(20)
        got = sorted(out.get(timeout=5)[1] for _ in procs)
        self.assertEqual(got, ["conflict", "ok"])
        self.assertEqual(self.store.load("ALPHA-1")["version"], 2)

    def test_stale_source_detected_after_requirement_changes(self):
        self.assertEqual(self.store.stale_sources(self.store.load("ALPHA-1")), [])
        (self.tmp / "ws/Alpha/Requirement/spec.md").write_text("rule v2\n", encoding="utf-8")
        stale = self.store.stale_sources(self.store.load("ALPHA-1"))
        self.assertEqual([x["ref"] for x in stale], ["Alpha/Requirement/spec.md"])

    def test_other_project_data_is_rejected(self):
        with self.assertRaises(ProjectError):
            self.store.update("ALPHA-1", 1, "codex", append={"source_refs": ["KAPPA-CLINIC/Document/frs.md"]})
        with self.assertRaises(ProjectError):
            self.store.update("ALPHA-1", 1, "codex", append={"source_refs": ["jira:KPC-307"]})
        with self.assertRaises(ProjectError):
            self.store.create("KPC-307", "x", "codex")
        with mock.patch("qc_harness.state.projects.PILOT_PROJECTS", frozenset({"ALPHA"})), self.assertRaises(ProjectError):
            TaskStateStore("KAPPA-CLINIC", self.ctx)
        self.assertEqual(resolve_project("alpha", self.ctx), "ALPHA")
        self.assertEqual(self.store.load("ALPHA-1")["version"], 1)

    def test_paths_outside_project_scope_rejected(self):
        outside = self.tmp / "elsewhere.md"
        outside.write_text("x", encoding="utf-8")
        with self.assertRaises(ProjectError):
            self.store.source_ref(str(outside))

    def test_invalid_status_and_field(self):
        with self.assertRaises(StateError):
            self.store.update("ALPHA-1", 1, "a", status="PASSED")
        with self.assertRaises(StateError):
            self.store.update("ALPHA-1", 1, "a", append={"secret": ["x"]})


    # ---------- provenance: sources vs artifacts ----------
    ART = "pam/runtime/.pam/pilots/alpha/context.md"

    def cli(self, *args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = state_cli(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_generated_pilot_file_rejected_as_source(self):
        with self.assertRaises(ProjectError) as ctx:
            self.store.source_ref(self.ART)
        self.assertIn("SOURCE_IS_GENERATED", str(ctx.exception))

    def test_source_allowlist(self):
        self.assertEqual(self.store.source_ref("Alpha/Requirement/spec.md")["kind"], "file")
        with self.assertRaises(ProjectError) as ctx:
            self.store.source_ref("Alpha/Codebase/app.ts")
        self.assertIn("SOURCE_NOT_ALLOWLISTED", str(ctx.exception))
        self.assertEqual(self.store.source_ref("Alpha/AGENTS.md")["ref"], "Alpha/AGENTS.md")  # EXTRA pattern

    def test_artifact_registered_pending_review_with_creator_and_hash(self):
        s = self.store.update("ALPHA-1", 1, "claude:a", artifacts=[(self.ART, "codex:x")])
        art = s["artifacts"][0]
        self.assertEqual((art["path"], art["creator"], art["review_status"], art["registered_by"]),
                         (self.ART, "codex:x", "PENDING_REVIEW", "claude:a"))
        self.assertTrue(art["sha256"].startswith("sha256:"))
        self.assertEqual(s["source_refs"][0]["ref"], "Alpha/Requirement/spec.md")  # sources untouched
        self.assertNotIn(self.ART, [x["ref"] for x in s["source_refs"]])
        self.assertIn("not verified knowledge", (self.store.root / "handoff.md").read_text())

    def test_artifact_must_live_in_pilot_store_and_not_be_state_file(self):
        with self.assertRaises(ProjectError):
            self.store.update("ALPHA-1", 1, "a", artifacts=[("Alpha/Requirement/spec.md", "a")])
        with self.assertRaises(StateError):
            self.store.update("ALPHA-1", 1, "a", artifacts=[("pam/runtime/.pam/pilots/alpha/state.json", "a")])
        self.assertEqual(self.store.load("ALPHA-1")["version"], 1)

    def test_artifact_hash_tracking_and_rehash(self):
        self.store.update("ALPHA-1", 1, "a", artifacts=[(self.ART, "a")])
        same = self.store.update("ALPHA-1", 2, "a", artifacts=[(self.ART, "a")])
        self.assertNotIn("previous_sha256", same["artifacts"][0])
        (self.ws / self.ART).write_text("edited\n", encoding="utf-8")
        stale = self.store.stale_artifacts(self.store.load("ALPHA-1"))
        self.assertEqual([x["path"] for x in stale], [self.ART])
        s = self.store.update("ALPHA-1", 3, "b", artifacts=[(self.ART, "b")])
        self.assertIn("previous_sha256", s["artifacts"][0])
        self.assertEqual(self.store.stale_artifacts(s), [])
        self.assertEqual(len(s["artifacts"]), 1)

    def test_paths_are_workspace_relative_with_hint(self):
        cwd = os.getcwd()
        os.chdir(self.ws / "pam/runtime")
        try:
            with self.assertRaises(StateError) as ctx:
                self.store.update("ALPHA-1", 1, "codex", artifacts=[(".pam/pilots/alpha/context.md", "codex")])
        finally:
            os.chdir(cwd)
        self.assertIn("relative to the workspace root", str(ctx.exception))
        self.assertIn(self.ART, str(ctx.exception))

    def test_remove_source_keeps_history(self):
        with self.assertRaises(StateError):
            self.store.update("ALPHA-1", 1, "a", remove_sources=["Alpha/AGENTS.md"])
        s = self.store.update("ALPHA-1", 1, "a", remove_sources=["jira:ALPHA-1"])
        self.assertEqual([x["ref"] for x in s["source_refs"]], ["Alpha/Requirement/spec.md"])
        last = json.loads((self.store.root / "events.jsonl").read_text().splitlines()[-1])
        self.assertEqual(last["removed_sources"], ["jira:ALPHA-1"])

    def test_v1_state_is_readable_flagged_and_migrated_on_write(self):
        path = self.store.root / "state.json"
        old = json.loads(path.read_text())
        old["schema"] = "qc_harness.task_state.v1"
        old.pop("artifacts")
        old["source_refs"].append({"ref": self.ART, "kind": "file", "sha256": "sha256:x"})
        path.write_text(json.dumps(old))
        s = self.store.load("ALPHA-1")
        self.assertEqual(s["artifacts"], [])
        self.assertEqual(self.store.legacy_sources(s), [{"ref": self.ART, "reason": "SOURCE_IS_GENERATED"}])
        s = self.store.update("ALPHA-1", 1, "claude", remove_sources=[self.ART], artifacts=[(self.ART, "claude")],
                              append={"completed_steps": ["fix provenance"]})
        self.assertEqual((s["schema"], s["version"]), ("qc_harness.task_state.v2", 2))
        self.assertEqual(self.store.legacy_sources(s), [])
        events = [json.loads(x) for x in (self.store.root / "events.jsonl").read_text().splitlines()]
        self.assertEqual(len(events), 2)
        self.assertEqual(events[-1]["schema_migrated"], "qc_harness.task_state.v1 -> qc_harness.task_state.v2")

    def test_concurrent_artifact_registration_one_wins(self):
        ctx = multiprocessing.get_context("fork")
        barrier, out = ctx.Barrier(2), ctx.Queue()
        procs = [ctx.Process(target=_artifact_racer, args=(str(self.ctx), os.environ["PAM_PILOT_ROOT"], a,
                                                           self.ART, barrier, out))
                 for a in ("claude:p1", "codex:p2")]
        for p in procs:
            p.start()
        for p in procs:
            p.join(20)
        self.assertEqual(sorted(out.get(timeout=5)[1] for _ in procs), ["conflict", "ok"])
        s = self.store.load("ALPHA-1")
        self.assertEqual((s["version"], len(s["artifacts"])), (2, 1))

    def test_cli_artifact_and_verify(self):
        import qc_harness.state.projects as projects
        old = projects.CONTEXT_CONFIG
        projects.CONTEXT_CONFIG = self.ctx
        try:
            code, _, err = self.cli("update", "ALPHA", "ALPHA-1", "--expected-version", "1", "--agent", "claude:t",
                                    "--source", self.ART)
            self.assertEqual(code, 2)
            self.assertIn("SOURCE_IS_GENERATED", err)
            code, out, _ = self.cli("update", "ALPHA", "ALPHA-1", "--expected-version", "1", "--agent", "claude:t",
                                    "--artifact", self.ART, "--artifact-creator", "codex:x")
            self.assertEqual((code, json.loads(out)["version"]), (0, 2))
            self.assertEqual(self.cli("verify", "ALPHA", "ALPHA-1")[0], 0)
            (self.ws / self.ART).write_text("changed\n", encoding="utf-8")
            code, out, _ = self.cli("verify", "ALPHA", "ALPHA-1")
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)["stale_artifacts"][0]["path"], self.ART)
            code, _, err = self.cli("update", "ALPHA", "ALPHA-1", "--expected-version", "1", "--agent", "codex",
                                    "--complete", "late")
            self.assertEqual(code, 3)
        finally:
            projects.CONTEXT_CONFIG = old


def _artifact_racer(ctx_path, pilot_root, agent, art, barrier, out):
    os.environ["PAM_PILOT_ROOT"] = pilot_root
    store = TaskStateStore("ALPHA", Path(ctx_path))
    barrier.wait()
    try:
        store.update("ALPHA-1", 1, agent, artifacts=[(art, agent)])
        out.put((agent, "ok"))
    except StateConflict:
        out.put((agent, "conflict"))


if __name__ == "__main__":
    unittest.main()
