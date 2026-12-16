"""Many tasks per project: own directories, independent versions, the root slot left as it was, project isolation."""
import hashlib
import json
import multiprocessing
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from qc_harness.execution import gate
from qc_harness.state.__main__ import main as state_cli

from qc_harness.state import ProjectError, StateConflict, StateError, TaskStateStore
from tests.test_task_state import _make_workspace

BOTH = frozenset({"ALPHA", "BETA_POS"})


def _race_update(ctx_path, pilot_root, project, task_id, agent, barrier, out):
    os.environ["PAM_PILOT_ROOT"] = pilot_root
    with mock.patch("qc_harness.state.projects.PILOT_PROJECTS", BOTH):
        store = TaskStateStore(project, Path(ctx_path))
    barrier.wait()
    try:
        store.update(task_id, 1, agent, append={"completed_steps": [f"step by {agent}"]})
        out.put((task_id, "ok"))
    except StateConflict:
        out.put((task_id, "conflict"))


def _race_create(ctx_path, pilot_root, task_id, agent, barrier, out):
    os.environ["PAM_PILOT_ROOT"] = pilot_root
    with mock.patch("qc_harness.state.projects.PILOT_PROJECTS", BOTH):
        store = TaskStateStore("ALPHA", Path(ctx_path))
    barrier.wait()
    try:
        store.create_task(task_id, f"objective of {agent}", agent)
        out.put("ok")
    except StateConflict:
        out.put("conflict")


def _steady_writer(ctx_path, pilot_root, project, task_id, agent, steps, barrier, out):
    """Retries on conflict the way an agent must, so every step lands exactly once."""
    os.environ["PAM_PILOT_ROOT"] = pilot_root
    with mock.patch("qc_harness.state.projects.PILOT_PROJECTS", BOTH):
        store = TaskStateStore(project, Path(ctx_path))
    barrier.wait()
    for i in range(steps):
        while True:
            try:
                store.update(task_id, store.load(task_id)["version"], agent, append={"completed_steps": [f"{agent}-{i}"]})
                break
            except StateConflict:
                continue
    out.put(agent)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.ctx = _make_workspace(self.tmp)
        spec = json.loads(self.ctx.read_text(encoding="utf-8"))
        spec["projects"]["BETA_POS"]["subtrees"] = ["Document"]
        self.ctx.write_text(json.dumps(spec), encoding="utf-8")
        self.ws = self.tmp / "ws"
        self.pilots = self.ws / "pam/runtime/.pam/pilots"
        for patcher in (mock.patch.dict(os.environ, {"PAM_PILOT_ROOT": str(self.pilots)}),
                        mock.patch("qc_harness.state.projects.PILOT_PROJECTS", BOTH)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.store = TaskStateStore("ALPHA", self.ctx)
        self.beta = TaskStateStore("BETA_POS", self.ctx)

    def run_all(self, target, argsets):
        ctx = multiprocessing.get_context("fork")
        barrier, out = ctx.Barrier(len(argsets)), ctx.Queue()
        procs = [ctx.Process(target=target, args=(str(self.ctx), str(self.pilots), *args, barrier, out)) for args in argsets]
        for p in procs:
            p.start()
        got = [out.get(timeout=30) for _ in procs]
        for p in procs:
            p.join(30)
        return got


class MultiTaskTests(Base):
    def test_tasks_live_in_their_own_directories(self):
        self.store.create_task("ALPHA-1", "one", "claude:a", ["Alpha/Requirement/spec.md"], ["next"])
        self.store.create_task("ALPHA-2", "two", "codex:b")
        for task in ("ALPHA-1", "ALPHA-2"):
            directory = self.store.root / "tasks" / task
            self.assertEqual(self.store.task_dir(task), directory)
            self.assertEqual(self.store.load(task)["schema"], "qc_harness.task_state.v2")
            self.assertEqual({p.name for p in directory.iterdir()}, {"state.json", "events.jsonl", "handoff.md"})
        self.assertFalse((self.store.root / "state.json").exists())
        self.assertEqual([t["task_id"] for t in self.store.list_tasks()], ["ALPHA-1", "ALPHA-2"])
        self.assertEqual({t["location"] for t in self.store.list_tasks()}, {"TASKS"})

    def test_each_task_has_its_own_version(self):
        self.store.create_task("ALPHA-1", "one", "a")
        self.store.create_task("ALPHA-2", "two", "a")
        self.store.update("ALPHA-1", 1, "a", append={"completed_steps": ["x"]})
        self.store.update("ALPHA-1", 2, "a", append={"completed_steps": ["y"]})
        self.assertEqual(self.store.update("ALPHA-2", 1, "b", status="IN_PROGRESS")["version"], 2)
        with self.assertRaises(StateConflict):
            self.store.update("ALPHA-1", 1, "c", append={"completed_steps": ["stale"]})
        s = self.store.load("ALPHA-1")
        self.assertEqual((s["version"], [c["step"] for c in s["completed_steps"]]), (3, ["x", "y"]))

    def test_duplicate_task_is_conflict(self):
        self.store.create_task("ALPHA-1", "one", "a")
        with self.assertRaises(StateConflict):
            self.store.create_task("ALPHA-1", "again", "b")
        self.assertEqual(self.store.load("ALPHA-1")["objective"], "one")

    def test_concurrent_writers_conflict_per_task_only(self):
        self.store.create_task("ALPHA-1", "one", "a")
        self.store.create_task("ALPHA-2", "two", "a")
        got = self.run_all(_race_update, [("ALPHA", "ALPHA-1", "p1"), ("ALPHA", "ALPHA-1", "p2"),
                                          ("ALPHA", "ALPHA-2", "p3"), ("ALPHA", "ALPHA-2", "p4")])
        for task in ("ALPHA-1", "ALPHA-2"):
            self.assertEqual(sorted(r for t, r in got if t == task), ["conflict", "ok"])
            self.assertEqual(self.store.load(task)["version"], 2)

    def test_concurrent_create_has_one_winner(self):
        got = self.run_all(_race_create, [("ALPHA-1", f"p{i}") for i in range(4)])
        self.assertEqual(sorted(got), ["conflict"] * 3 + ["ok"])
        events = (self.store.task_dir("ALPHA-1") / "events.jsonl").read_text().splitlines()
        self.assertEqual(len(events), 1)

    def test_ids_that_collide_on_this_filesystem_fail_closed(self):
        self.store.create_task("ALPHA-abc", "lower", "a")
        if not (self.store.root / "tasks" / "ALPHA-ABC").exists():
            self.skipTest("case-sensitive filesystem")
        with self.assertRaises(StateConflict):
            self.store.create_task("ALPHA-ABC", "upper", "b")
        with self.assertRaises(StateError):
            self.store.load("ALPHA-ABC")

    def test_unsafe_ids_rejected(self):
        for bad in ("ALPHA-1\n", "ALPHA-../x", "ALPHA-a/b", "ALPHA-", "", "alpha-1"):
            with self.assertRaises(StateError, msg=repr(bad)):
                self.store.create_task(bad, "x", "a")
        self.assertFalse((self.store.root / "tasks").exists())

    def test_symlinked_task_directory_rejected(self):
        self.beta.create_task("BETAPOS-1", "beta", "a")
        (self.store.root / "tasks").mkdir(parents=True)
        (self.store.root / "tasks" / "ALPHA-1").symlink_to(self.beta.task_dir("BETAPOS-1"))
        with self.assertRaises(ProjectError):
            self.store.create_task("ALPHA-1", "x", "a")
        with self.assertRaises(ProjectError):
            self.store.load("ALPHA-1")

    def test_writing_to_an_unknown_task_leaves_nothing_behind(self):
        with self.assertRaises(StateError):
            self.store.update("ALPHA-404", 1, "a", status="IN_PROGRESS")
        with self.assertRaises(StateError):
            self.store.close("ALPHA-404", 1, "a", "DONE", "FIXED")
        self.assertFalse((self.store.root / "tasks").exists())

    def test_artifact_rules_hold_inside_a_task_directory(self):
        self.store.create_task("ALPHA-1", "one", "a")
        directory = self.store.task_dir("ALPHA-1")
        (directory / "notes.md").write_text("draft\n", encoding="utf-8")
        rel = os.path.relpath(directory, self.ws)
        s = self.store.update("ALPHA-1", 1, "a", artifacts=[(f"{rel}/notes.md", "codex:x")])
        self.assertEqual(s["artifacts"][0]["review_status"], "PENDING_REVIEW")
        for name in ("state.json", "events.jsonl", "handoff.md"):
            with self.assertRaises(StateError):
                self.store.update("ALPHA-1", 2, "a", artifacts=[(f"{rel}/{name}", "a")])

    def test_unreadable_task_is_reported_not_hidden(self):
        self.store.create_task("ALPHA-1", "one", "a")
        for name, body in (("ALPHA-2", "{not json"),
                           ("ALPHA-3", json.dumps({"schema": "qc_harness.task_state.v2", "project_id": "BETA_POS", "task_id": "ALPHA-3"})),
                           ("ALPHA-4", json.dumps({"schema": "qc_harness.task_state.v2", "project_id": "ALPHA", "task_id": "ALPHA-5"}))):
            (self.store.root / "tasks" / name).mkdir()
            (self.store.root / "tasks" / name / "state.json").write_text(body, encoding="utf-8")
        listed = {t["task_id"]: t["status"] for t in self.store.list_tasks()}
        self.assertEqual(listed, {"ALPHA-1": "OPEN", "ALPHA-2": "INVALID", "ALPHA-3": "INVALID", "ALPHA-4": "INVALID"})
        for task in ("ALPHA-2", "ALPHA-3", "ALPHA-4"):
            with self.assertRaises(StateError):
                self.store.load(task)


class RootSlotTests(Base):
    """A task already in the root slot, like ALPHA-1505 in the real store, keeps working exactly as before."""

    def setUp(self):
        super().setUp()
        self.store.create("ALPHA-1505", "retest", "claude:a", ["Alpha/Requirement/spec.md"])

    def digests(self):
        return {name: hashlib.sha256((self.store.root / name).read_bytes()).hexdigest()
                for name in ("state.json", "events.jsonl", "handoff.md")}

    def test_reading_never_touches_the_slot(self):
        before = self.digests()
        self.store.create_task("ALPHA-1", "new", "a")
        state = self.store.load("ALPHA-1505")
        self.store.stale_sources(state)
        self.store.list_tasks()
        self.store.has_task("ALPHA-1505")
        self.assertEqual(self.digests(), before)
        self.assertEqual([t["location"] for t in self.store.list_tasks()], ["ROOT_SLOT", "TASKS"])
        self.assertFalse((self.store.root / "tasks" / "ALPHA-1505").exists())

    def test_updates_stay_in_the_slot_and_keep_cas(self):
        self.store.create_task("ALPHA-1", "new", "a")
        self.assertEqual(self.store.task_dir("ALPHA-1505"), self.store.root)
        self.store.update("ALPHA-1505", 1, "a", status="IN_PROGRESS")
        with self.assertRaises(StateConflict):
            self.store.update("ALPHA-1505", 1, "b", status="BLOCKED")
        self.assertEqual(self.store.load("ALPHA-1505")["version"], 2)
        self.assertEqual(self.store.load("ALPHA-1")["version"], 1)
        self.assertFalse((self.store.root / "tasks" / "ALPHA-1505").exists())

    def test_one_id_cannot_exist_twice(self):
        with self.assertRaises(StateConflict):
            self.store.create_task("ALPHA-1505", "again", "a")
        self.assertFalse((self.store.root / "tasks").exists())

    def test_slot_cannot_take_an_id_from_tasks(self):
        other = self.beta
        other.create_task("BETAPOS-1", "beta", "a")
        with self.assertRaises(StateConflict):
            other.create("BETAPOS-1", "again", "b")
        self.assertFalse((other.root / "state.json").exists())

    def test_fields_an_older_writer_left_are_kept(self):
        path = self.store.root / "state.json"
        state = json.loads(path.read_text())
        state["custom_note"] = "kept"
        path.write_text(json.dumps(state))
        self.assertEqual(self.store.update("ALPHA-1505", 1, "a", status="IN_PROGRESS")["custom_note"], "kept")

    def test_a_corrupt_slot_is_refused_not_guessed(self):
        (self.store.root / "state.json").write_text("{broken", encoding="utf-8")
        with self.assertRaises(StateError):
            self.store.load("ALPHA-1505")
        with self.assertRaises(StateError):
            self.store.create_task("ALPHA-1", "new", "a")


class LifecycleTests(Base):
    def test_close_records_closure_and_ends_writes(self):
        self.store.create_task("ALPHA-1", "one", "a", ledger=True)
        s = self.store.close("ALPHA-1", 1, "claude:a", "DONE", "FIXED", "works", ["run:RUN-1"])
        self.assertEqual((s["status"], s["version"], s["closure"]["outcome"], s["closure"]["evidence"]),
                         ("DONE", 2, "FIXED", ["run:RUN-1"]))
        handoff = (self.store.task_dir("ALPHA-1") / "handoff.md").read_text(encoding="utf-8")
        self.assertIn("## Closure\n- FIXED (claude:a", handoff)
        self.assertIn("run:RUN-1", handoff)
        events = (self.store.task_dir("ALPHA-1") / "events.jsonl").read_text().splitlines()
        self.assertEqual(json.loads(events[-1])["op"], "close")
        with self.assertRaises(StateError) as ctx:
            self.store.update("ALPHA-1", 2, "b", append={"completed_steps": ["late"]})
        self.assertIn("TASK_CLOSED", str(ctx.exception))
        with self.assertRaises(StateError):
            self.store.close("ALPHA-1", 2, "b", "DONE", "FIXED")

    def test_close_keeps_cas(self):
        self.store.create_task("ALPHA-1", "one", "a", ledger=True)
        self.store.update("ALPHA-1", 1, "a", status="IN_PROGRESS")
        with self.assertRaises(StateConflict):
            self.store.close("ALPHA-1", 1, "a", "DONE", "FIXED")
        self.assertNotIn("closure", self.store.load("ALPHA-1"))

    def test_ledger_task_ends_only_through_close(self):
        self.store.create_task("ALPHA-1", "one", "a", ledger=True)
        for status in ("DONE", "CANCELLED"):
            with self.assertRaises(StateError) as ctx:
                self.store.update("ALPHA-1", 1, "a", status=status)
            self.assertIn("USE_PAM_TASK_CLOSE", str(ctx.exception))
        self.assertEqual(self.store.update("ALPHA-1", 1, "a", status="BLOCKED")["status"], "BLOCKED")

    def test_task_outside_the_ledger_keeps_its_old_freedom(self):
        self.store.create_task("ALPHA-1", "one", "a")
        self.assertEqual(self.store.update("ALPHA-1", 1, "a", status="DONE")["status"], "DONE")
        self.assertEqual(self.store.update("ALPHA-1", 2, "a", status="IN_PROGRESS")["status"], "IN_PROGRESS")

    def test_open_task_handoff_has_no_closure_section(self):
        self.store.create_task("ALPHA-1", "one", "a")
        self.assertNotIn("## Closure", (self.store.task_dir("ALPHA-1") / "handoff.md").read_text(encoding="utf-8"))


class TwoProjectTests(Base):
    def test_task_ids_belong_to_one_project(self):
        self.assertEqual(self.beta.create_task("BETAPOS-1", "jira key", "a")["project_id"], "BETA_POS")
        self.assertEqual(self.beta.create_task("BETA_POS-1", "project id", "a")["project_id"], "BETA_POS")
        for store, foreign in ((self.store, "BETAPOS-1"), (self.store, "BETA_POS-1"), (self.beta, "ALPHA-1")):
            with self.assertRaises(ProjectError):
                store.create_task(foreign, "x", "a")
            with self.assertRaises(ProjectError):
                store.load(foreign)
            self.assertFalse(store.has_task(foreign))

    def test_listing_shows_only_the_own_project(self):
        self.store.create_task("ALPHA-1", "r", "a")
        self.beta.create_task("BETAPOS-1", "h", "a")
        self.assertEqual([t["task_id"] for t in self.store.list_tasks()], ["ALPHA-1"])
        self.assertEqual([t["task_id"] for t in self.beta.list_tasks()], ["BETAPOS-1"])
        self.assertNotEqual(self.store.root, self.beta.root)

    def test_sources_stay_allowlisted_per_project(self):
        self.assertEqual(self.beta.create_task("BETAPOS-1", "h", "a", ["BETA-POS/Document/frs.md", "jira:BETAPOS-1"])["version"], 1)
        self.store.create_task("ALPHA-1", "r", "a")
        for store, task, ref in ((self.store, "ALPHA-1", "BETA-POS/Document/frs.md"), (self.store, "ALPHA-1", "jira:BETAPOS-1"),
                                 (self.beta, "BETAPOS-1", "Alpha/Requirement/spec.md"), (self.beta, "BETAPOS-1", "jira:ALPHA-1")):
            version = store.load(task)["version"]
            with self.assertRaises(ProjectError):
                store.update(task, version, "a", append={"source_refs": [ref]})
            with self.assertRaises(ProjectError):
                store.create_task(task + "x", "y", "a", [ref])

    def test_artifact_of_another_project_rejected(self):
        self.beta.create_task("BETAPOS-1", "h", "a")
        self.store.create_task("ALPHA-1", "r", "a")
        path = self.beta.task_dir("BETAPOS-1") / "notes.md"
        path.write_text("x\n", encoding="utf-8")
        with self.assertRaises(ProjectError):
            self.store.update("ALPHA-1", 1, "a", artifacts=[(os.path.relpath(path, self.ws), "a")])

    def test_two_projects_written_in_parallel_stay_apart(self):
        self.store.create_task("ALPHA-1", "r", "a")
        self.beta.create_task("BETAPOS-1", "h", "a")
        steps = 8
        got = self.run_all(_steady_writer, [("ALPHA", "ALPHA-1", "alpha-a", steps), ("ALPHA", "ALPHA-1", "alpha-b", steps),
                                            ("BETA_POS", "BETAPOS-1", "beta-a", steps), ("BETA_POS", "BETAPOS-1", "beta-b", steps)])
        self.assertEqual(len(got), 4)
        for store, task, prefix in ((self.store, "ALPHA-1", "alpha-"), (self.beta, "BETAPOS-1", "beta-")):
            state = store.load(task)
            done = [c["step"] for c in state["completed_steps"]]
            self.assertEqual(state["version"], 1 + 2 * steps)
            self.assertEqual(len(done), len(set(done)))
            self.assertEqual(len(done), 2 * steps)
            self.assertTrue(all(step.startswith(prefix) for step in done))
            events = (store.task_dir(task) / "events.jsonl").read_text().splitlines()
            self.assertEqual([json.loads(e)["version"] for e in events], list(range(1, 2 + 2 * steps)))
            self.assertFalse(list(store.task_dir(task).glob(".state*")))


class CliTests(Base):
    def cli(self, *args):
        out, err = StringIO(), StringIO()
        with mock.patch("qc_harness.state.projects.CONTEXT_CONFIG", self.ctx), redirect_stdout(out), redirect_stderr(err):
            code = state_cli(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_create_and_list(self):
        self.assertEqual(self.cli("list", "ALPHA")[1].strip(), "[]")
        for task in ("ALPHA-1", "ALPHA-2"):
            code, out, _ = self.cli("create", "ALPHA", task, "--objective", "o", "--agent", "codex")
            self.assertEqual((code, json.loads(out)["version"]), (0, 1))
        code, out, _ = self.cli("list", "ALPHA")
        self.assertEqual((code, [t["task_id"] for t in json.loads(out)]), (0, ["ALPHA-1", "ALPHA-2"]))
        self.assertEqual(self.cli("create", "ALPHA", "ALPHA-1", "--objective", "o", "--agent", "codex")[0], 3)

    def test_closed_task_refuses_the_cli(self):
        self.store.create_task("ALPHA-1", "o", "a", ledger=True)
        code, _, err = self.cli("update", "ALPHA", "ALPHA-1", "--expected-version", "1", "--agent", "a", "--status", "DONE")
        self.assertEqual(code, 2)
        self.assertIn("USE_PAM_TASK_CLOSE", err)


class GateStaysSeparateTests(Base):
    def test_enabling_task_state_does_not_open_the_environment_record(self):
        for project in ("alpha", "beta_pos"):
            (self.pilots / project).mkdir(parents=True, exist_ok=True)
            (self.pilots / project / "environments.json").write_text('{"owner_confirmed": true}', encoding="utf-8")
        self.assertEqual(gate.load_environment_record("ALPHA"), {"owner_confirmed": True})
        self.assertEqual(gate.load_environment_record("BETA_POS"), {})


if __name__ == "__main__":
    unittest.main()
