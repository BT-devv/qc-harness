"""Gated execution: routine QC on owner-confirmed DEV/STAGING runs without an ApprovalGrant;
PROD, unknown hosts, unconfirmed environments and destructive runs stay blocked."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from qc_harness.execution import (EvidenceError, RunRecord, RunRequest, check_no_internal_stacktrace, evaluate,
                           run_external_request, run_local_fixture)
from qc_harness.quality.safety.gate import ActionPolicy
from qc_harness.quality.safety.killswitch import KillSwitch
from qc_harness.quality.safety.logger import RedactedAuditLogger
from qc_harness.quality.safety.models import DecisionStatus, SafetyDecision
from qc_harness.quality.safety.policy import SafetyPolicy
from qc_harness.state import TaskStateStore

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "alpha_1505"
HOST = "api.alpha.stg.example.test"
URL = f"https://{HOST}"
SUITE = "functional/web/tests/smoke_readonly.spec.ts"
KAPPA_DEV = "pos.dev.example.test"
KAPPA_STG_API = "api.stg.kappa.example.test"
KAPPA_UI_SUITE = "tests/m01-auth/login.spec.ts"
KAPPA_API_SUITE = "api/smoke.json"

POLICY = SafetyPolicy({
    "core_invariants": {"production_never_test": True, "deny_by_default": True},
    "production_blacklist": {"domains": ["prod.example.test"], "regex_patterns": ["^.*production.*$"]},
    "approved_targets": {
        "ALPHA": {"STAGING": {"hosts": [HOST, "alpha-nostg.example.test"], "schemes": ["https"], "ports": [443]},
                  "DEV": {"hosts": ["api.dev.example.test"], "schemes": ["https"], "ports": [443]}},
        "KAPPA": {"DEV": {"confirmed_by": "owner", "confirmed_at": "2026-10-29", "hosts": [KAPPA_DEV],
                            "schemes": ["https"], "ports": [443]},
                    "STAGING": {"confirmed_by": "owner", "confirmed_at": "2026-10-29", "hosts": [KAPPA_STG_API],
                                "schemes": ["https"], "ports": [443]}}},
    "budgets": {"max_requests_per_run": 50, "max_concurrency": 2, "max_run_duration_seconds": 300},
})
CONFIRMED = {"environments": {"STAGING": {"owner_confirmed": True, "confirmed_by": "owner", "confirmed_at": "2026-10-29",
                                          "confirmed_hosts": [HOST, "alpha-nostg.example.test"]}}}
PW_REPORT = {"suites": [{"title": "m01-auth/login.spec.ts", "specs": [], "suites": [{"title": "Login", "specs": [
    {"title": "TC-AUTH-001 login ok", "file": "m01-auth/login.spec.ts",
     "tests": [{"projectName": "chromium", "status": "expected", "results": [{"status": "passed", "duration": 900}]}]},
    {"title": "TC-AUTH-002 skipped", "file": "m01-auth/login.spec.ts",
     "tests": [{"projectName": "chromium", "status": "skipped", "results": [{"status": "skipped"}]}]}]}]}]}


class _Allow:
    def evaluate(self, ctx):
        return SafetyDecision(DecisionStatus.ALLOW, "OK", "test", "TEST")


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        ws = self.tmp / "ws"
        auto = ws / "Alpha" / "Automation"
        (auto / "functional/web/tests").mkdir(parents=True)
        (auto / SUITE).write_text("// smoke\n")
        beta = ws / "KAPPA-CLINIC" / "automation" / "ui"
        (beta / "tests/m01-auth").mkdir(parents=True)
        (beta / "api").mkdir()
        (beta / KAPPA_UI_SUITE).write_text("// login\n")
        (beta / KAPPA_API_SUITE).write_text(json.dumps({"steps": [
            {"id": "API-01", "method": "GET", "path": "/health", "expect_status": 200},
            {"id": "API-02", "method": "POST", "path": "/api/customers", "expect_status": 201,
             "side_effects": "CREATES_TEST_DATA", "headers": {"Authorization": "Bearer ${PAM_TEST_TOKEN}"},
             "json": {"name": "QC test"}}]}))
        for a in (auto, beta):
            (a / "node_modules/.bin").mkdir(parents=True)
            (a / "node_modules/.bin/playwright").write_text("#!/bin/sh\n")
        self.beta_auto = beta
        self.ctx = self.tmp / "context.json"
        self.ctx.write_text(json.dumps({"workspace": str(ws), "projects": {
            "ALPHA": {"root": "Alpha"}, "KAPPA": {"root": "KAPPA-CLINIC"}}}))
        self._old = os.environ.get("PAM_PILOT_ROOT")
        os.environ["PAM_PILOT_ROOT"] = str(self.tmp / "pilots")
        self.store = TaskStateStore("ALPHA", self.ctx)
        self.store.create("ALPHA-1505", "retest", "claude:test")
        ks = KillSwitch(POLICY, custom_path=self.tmp / "killswitch")
        self.real_policy = ActionPolicy(POLICY, kill_switch=ks, logger=RedactedAuditLogger(self.tmp / "audit.log"))

    def tearDown(self):
        if self._old is None:
            os.environ.pop("PAM_PILOT_ROOT", None)
        else:
            os.environ["PAM_PILOT_ROOT"] = self._old

    def req(self, **kw):
        base = dict(project_id="ALPHA", task_id="ALPHA-1505", environment="STAGING", base_url=URL,
                    test_type="SMOKE", suite=SUITE, side_effects="NONE", requested_by="claude:test")
        base.update(kw)
        return RunRequest(**base)

    def beta(self, **kw):
        base = dict(project_id="KAPPA", task_id="KPC-1", environment="DEV", base_url=f"https://{KAPPA_DEV}",
                    test_type="UI", suite=KAPPA_UI_SUITE, side_effects="NONE", requested_by="claude:test")
        base.update(kw)
        return RunRequest(**base)

    def gate(self, req, record=CONFIRMED, ap=None):
        return evaluate(req, policy=POLICY, action_policy=ap or _Allow(), env_record=record, context_path=self.ctx)

    def failed(self, result):
        return {c["check"] for c in result.checks if c["status"] == "FAIL"}

    # ---- gate ----
    def test_routine_ui_on_confirmed_dev_allowed_without_grant(self):
        r = self.gate(self.beta(), record={}, ap=self.real_policy)
        self.assertTrue(r.allowed, r.reasons)
        auth = next(c for c in r.checks if c["check"] == "AUTHORIZATION")
        self.assertIn("QC_ROUTINE_PERMITTED", auth["reason"])

    def test_routine_api_and_crud_on_confirmed_staging_allowed_without_grant(self):
        for tt, se in (("API", "NONE"), ("CRUD", "CREATES_TEST_DATA"), ("RETEST", "MODIFIES_TEST_DATA"),
                       ("E2E", "CREATES_TEST_DATA"), ("REGRESSION", "NONE")):
            r = self.gate(self.beta(environment="STAGING", base_url=f"https://{KAPPA_STG_API}", runner="http",
                                   suite=KAPPA_API_SUITE, test_type=tt, side_effects=se), record={}, ap=self.real_policy)
            self.assertTrue(r.allowed, (tt, r.reasons))

    def test_shared_state_needs_grant_and_destructive_denied(self):
        r = self.gate(self.beta(side_effects="MUTATES_SHARED_STATE"), record={}, ap=self.real_policy)
        self.assertEqual(self.failed(r), {"AUTHORIZATION"})
        self.assertIn("NEEDS_APPROVAL", next(c for c in r.checks if c["check"] == "AUTHORIZATION")["reason"])
        self.assertIn("SIDE_EFFECTS", self.failed(self.gate(self.beta(side_effects="DESTRUCTIVE"), record={})))
        self.assertIn("SIDE_EFFECTS", self.failed(self.gate(self.beta(side_effects="UNDECLARED"), record={})))

    def test_alpha_staging_runs_once_owner_confirmed(self):
        self.assertTrue(self.gate(self.req(), ap=self.real_policy).allowed)

    def test_unconfirmed_environment_denied(self):
        self.assertTrue({"ENVIRONMENT", "HOST"} <= self.failed(self.gate(self.req(), record={})))

    def test_production_unknown_and_dev_env_denied(self):
        for kw in ({"environment": "PRODUCTION"}, {"environment": "UAT"},
                   {"environment": "DEV", "base_url": "https://api.dev.example.test"}):
            self.assertIn("ENVIRONMENT", self.failed(self.gate(self.req(**kw))))
        for kw in ({"environment": "PROD", "base_url": "https://prod.example.test"},
                   {"base_url": "https://kappaclinic-dev.internal.example.com"},
                   {"base_url": f"https://{KAPPA_STG_API}"}):  # STG host declared as DEV
            r = self.gate(self.beta(**kw), record={}, ap=self.real_policy)
            self.assertFalse(r.allowed, kw)
            self.assertIn("HOST", self.failed(r), kw)

    def test_host_rules(self):
        for url in ("https://other.stg.example.test", "https://alpha-nostg.example.test",
                    "https://prod.example.test", f"http://{HOST}"):
            self.assertIn("HOST", self.failed(self.gate(self.req(base_url=url))), url)

    def test_performance_denied(self):
        for tt in ("LOAD", "STRESS", "PERFORMANCE"):
            self.assertIn("TEST_TYPE", self.failed(self.gate(self.beta(test_type=tt), record={})))

    def test_suite_must_stay_inside_automation_dir_and_runner_must_exist(self):
        self.assertIn("SUITE", self.failed(self.gate(self.beta(suite="../../../etc/passwd"), record={})))
        self.assertIn("SUITE", self.failed(self.gate(self.beta(suite=KAPPA_API_SUITE), record={})))  # not a .ts
        (self.beta_auto / "node_modules/.bin/playwright").unlink()
        self.assertIn("RUNNER", self.failed(self.gate(self.beta(), record={})))

    def test_kill_switch_blocks_routine_run(self):
        (self.tmp / "killswitch").write_text("on")
        self.assertIn("AUTHORIZATION", self.failed(self.gate(self.beta(), record={}, ap=self.real_policy)))

    def test_task_must_belong_to_project(self):
        self.assertEqual(self.failed(self.gate(self.req(task_id="KPC-1"))), {"PROJECT"})
        self.assertIn("PROJECT", self.failed(self.gate(self.beta(task_id="ALPHA-1"), record={})))

    # ---- execution path ----
    def test_blocked_request_recorded_and_nothing_runs(self):
        calls = []
        run = run_external_request(self.req(), self.store, run_id="RUN-T1", policy=POLICY,
                                   action_policy=self.real_policy, env_record={}, context_path=self.ctx,
                                   popen=lambda *a, **k: calls.append(a))
        self.assertEqual((run["state"], run["label"], run["exit_code"]), ("BLOCKED", "SYSTEM", None))
        self.assertEqual(calls, [])
        rec = RunRecord("ALPHA", "RUN-T1")
        self.assertIn("DENIED", (rec.dir / "analysis.md").read_text())
        self.assertEqual(json.loads((rec.dir / "results.jsonl").read_text())["status"], "BLOCKED")
        self.assertEqual(list(rec.raw.iterdir()), [])
        self.assertEqual(self.store.load("ALPHA-1505")["test_runs"], ["RUN-T1: BLOCKED (SYSTEM)"])

    def test_ui_run_on_dev_executes_playwright_with_pinned_base_url(self):
        seen = {}

        def fake_run(cmd, **kw):
            seen.update(cmd=cmd, **kw)
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(PW_REPORT), stderr="")

        run = run_external_request(self.beta(), None, run_id="RUN-UI1", policy=POLICY,
                                   action_policy=self.real_policy, context_path=self.ctx, popen=fake_run)
        self.assertEqual(run["state"], "PASSED", run)
        self.assertEqual(seen["env"]["BASE_URL"], f"https://{KAPPA_DEV}")
        self.assertEqual(seen["cwd"], str(self.beta_auto.resolve()))
        self.assertIn("--workers=2", seen["cmd"])
        self.assertIn(KAPPA_UI_SUITE, seen["cmd"])
        self.assertEqual([c["status"] for c in run["cases"]], ["PASSED"])
        self.assertIn("raw/playwright-report.json", run["evidence"])

    def test_ui_failure_is_reported_failed(self):
        report = json.loads(json.dumps(PW_REPORT))
        report["suites"][0]["suites"][0]["specs"][0]["tests"][0]["results"][0]["status"] = "failed"
        run = run_external_request(self.beta(), None, run_id="RUN-UI2", policy=POLICY,
                                   action_policy=self.real_policy, context_path=self.ctx,
                                   popen=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, json.dumps(report), ""))
        self.assertEqual(run["state"], "FAILED")

    def test_api_run_on_staging_dispatches_each_step_through_policy(self):
        sent = []

        def transport(ctx, decision, step):
            sent.append((ctx.http_method, ctx.target_url, decision.reason_code, step))
            return {"status": 200 if ctx.http_method == "GET" else 201, "body": b"{}"}

        run = run_external_request(self.beta(environment="STAGING", base_url=f"https://{KAPPA_STG_API}", runner="http",
                                            test_type="API", suite=KAPPA_API_SUITE, side_effects="CREATES_TEST_DATA"),
                                   None, run_id="RUN-API1", policy=POLICY, action_policy=self.real_policy,
                                   context_path=self.ctx, transport=transport)
        self.assertEqual(run["state"], "PASSED", run)
        self.assertEqual([(m, u, r) for m, u, r, _ in sent],
                         [("GET", f"https://{KAPPA_STG_API}/health", "QC_ROUTINE_PERMITTED"),
                          ("POST", f"https://{KAPPA_STG_API}/api/customers", "QC_ROUTINE_PERMITTED")])
        self.assertEqual(sent[1][3]["json"], {"name": "QC test"})
        report = (RunRecord("KAPPA", "RUN-API1").raw / "api-report.json").read_text()
        self.assertNotIn("Bearer", report)  # headers never written to evidence

    def test_api_step_to_shared_state_is_blocked_without_grant(self):
        suite = self.beta_auto / "api/shared.json"
        suite.write_text(json.dumps({"steps": [{"id": "CFG-01", "method": "PUT", "path": "/api/settings",
                                                "side_effects": "MUTATES_SHARED_STATE"}]}))
        sent = []
        run = run_external_request(self.beta(environment="STAGING", base_url=f"https://{KAPPA_STG_API}", runner="http",
                                            test_type="API", suite="api/shared.json"),
                                   None, run_id="RUN-API2", policy=POLICY, action_policy=self.real_policy,
                                   context_path=self.ctx, transport=lambda *a: sent.append(a))
        self.assertEqual(sent, [])
        self.assertEqual(run["cases"][0]["status"], "BLOCKED")
        self.assertIn("APPROVAL_REQUIRED", run["cases"][0]["reason"])
        self.assertNotEqual(run["state"], "PASSED")

    # ---- local fixture ----
    def test_oracle(self):
        self.assertTrue(all(a["passed"] for a in check_no_internal_stacktrace({"error": {"code": "X", "message": "m"}})))
        bad = check_no_internal_stacktrace({"error": {"StackTrace": "x"}})
        self.assertFalse(bad[0]["passed"])
        self.assertFalse(check_no_internal_stacktrace({"m": "at Alpha.A.B.C(int x)"})[1]["passed"])

    def test_local_fixture_run_stores_local_test_evidence(self):
        run = run_local_fixture(self.store, "ALPHA-1505", sorted(FIXTURES.glob("*.json")), "claude:test",
                                run_id="RUN-L1")
        self.assertEqual((run["state"], run["label"]), ("PASSED", "LOCAL_TEST"))
        self.assertEqual(len(run["cases"]), 3)
        self.assertIn("raw/report.json", run["evidence"])
        rec = RunRecord("ALPHA", "RUN-L1")
        self.assertIn("not** a ALPHA system test result", (rec.dir / "analysis.md").read_text())
        self.assertEqual(self.store.load("ALPHA-1505")["test_runs"], ["RUN-L1: PASSED (LOCAL_TEST)"])

    def test_local_fixture_wrong_expectation_fails(self):
        f = self.tmp / "wrong.json"
        f.write_text(json.dumps({"case_id": "LT-X", "expect": "compliant", "body": {"stackTrace": "x"}}))
        run = run_local_fixture(self.store, "ALPHA-1505", [f], "claude:test", run_id="RUN-L2")
        self.assertEqual(run["state"], "FAILED")

    # ---- evidence rules ----
    def test_passed_without_evidence_is_refused(self):
        rec = RunRecord("ALPHA", "RUN-T6")
        rec.start(self.req().public(), {}, "RUNNING")
        with self.assertRaises(EvidenceError):
            rec.finalize("PASSED", [{"case_id": "x", "status": "PASSED"}], 0, None, "")
        with self.assertRaises(EvidenceError):
            rec.finalize("PASSED", [], 0, rec.raw / "missing.json", "")

    def test_interrupted_run_becomes_incomplete_without_retry(self):
        rec = RunRecord("ALPHA", "RUN-T7")
        rec.start(self.req().public(), {}, "READY")
        rec.update(state="RUNNING", runner={"pid": 999999})
        run = rec.reconcile(pid_alive=lambda pid: False)
        self.assertEqual((run["state"], run["retry"]["allowed"]), ("INCOMPLETE", False))

    def test_credential_in_raw_evidence_is_quarantined(self):
        rec = RunRecord("ALPHA", "RUN-T8")
        rec.start(self.req().public(), {}, "RUNNING")
        report = rec.raw / "report.json"
        report.write_text("ok")
        # synthetic private-key header assembled at runtime so the repo itself holds no key material
        (rec.raw / "trace.txt").write_text("-----BEGIN " + "RSA PRIVATE KEY-----\nAAAA\n-----END " + "RSA PRIVATE KEY-----\n")
        run = rec.finalize("PASSED", [{"case_id": "x", "status": "PASSED"}], 0, report, "")
        self.assertEqual(run["state"], "ERROR")
        self.assertFalse((rec.raw / "trace.txt").exists())

    def test_a_bearer_header_in_a_trace_is_masked_and_the_run_still_reports(self):
        """GAP-01: truoc day moi run co xac thuc deu tu quarantine trace cua no va tra ve ERROR."""
        rec = RunRecord("ALPHA", "RUN-T9")
        rec.start(self.req().public(), {}, "RUNNING")
        report = rec.raw / "report.json"
        report.write_text("ok")
        token = "eyJhbGciOiJIUzI1NiJ9." + "eyJzdWIiOiJxYyJ9." + "s1gnatur3s1gnatur3s1gn"
        trace = rec.raw / "recording.network"
        trace.write_text('{"name":"authorization","value":"Bearer ' + token + '"}\n', encoding="utf-8")
        run = rec.finalize("PASSED", [{"case_id": "x", "status": "PASSED"}], 0, report, "")
        self.assertEqual(run["state"], "PASSED", "evidence da sach thi khong con ly do danh ERROR")
        self.assertEqual(run["quarantined"], [])
        self.assertEqual(run["redacted"], {"files": 1, "lines": 1})
        self.assertTrue(trace.is_file(), "bang chung duoc giu lai, chi gia tri bi xoa")
        self.assertNotIn(token, trace.read_text(encoding="utf-8"))
        self.assertIn("## REDACTED", (rec.dir / "analysis.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()


class SuiteWorkersTests(unittest.TestCase):
    """GAP-02: the policy budget is an upper bound on concurrency, never a target."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def config(self, body):
        (self.dir / 'playwright.config.ts').write_text(body, encoding='utf-8')

    def test_reads_the_workers_the_suite_asks_for(self):
        from qc_harness.execution.runner import _suite_workers
        self.config('export default defineConfig({\n  fullyParallel: false,\n  workers: 1,\n});\n')
        self.assertEqual(_suite_workers(self.dir), 1)

    def test_no_config_or_no_workers_means_no_opinion(self):
        from qc_harness.execution.runner import _suite_workers
        self.assertIsNone(_suite_workers(self.dir))
        self.config('export default defineConfig({ retries: 2 });\n')
        self.assertIsNone(_suite_workers(self.dir))

    def test_the_gate_caps_but_never_raises(self):
        from qc_harness.execution.runner import _suite_workers
        self.config('export default defineConfig({ workers: 1 });\n')
        wanted, budget = _suite_workers(self.dir), 4
        self.assertEqual(min(wanted, budget), 1, 'a suite asking for 1 worker must get 1')
        self.config('export default defineConfig({ workers: 8 });\n')
        wanted = _suite_workers(self.dir)
        self.assertEqual(min(wanted, budget), budget, 'and the budget still caps a greedy suite')

    def test_single_line_config_and_lookalike_names(self):
        from qc_harness.execution.runner import _suite_workers
        self.config('export default defineConfig({ workers: 1 });\n')
        self.assertEqual(_suite_workers(self.dir), 1, 'config một dòng cũng phải bắt được')
        self.config('export default defineConfig({ maxWorkers: 8, _workers: 9 });\n')
        self.assertIsNone(_suite_workers(self.dir), 'tên gần giống không được tính')


class DurationBudgetTests(unittest.TestCase):
    """GAP-01: một ngân sách cho mọi loại run thì run sâu bị giết, và run bị giết không báo được gì."""

    def test_full_depth_gets_its_own_budget_when_declared(self):
        from qc_harness.execution.runner import _duration_budget
        both = {'max_run_duration_seconds': 300, 'max_run_duration_seconds_full': 900}
        self.assertEqual(_duration_budget(both, 'FULL'), 900)
        self.assertEqual(_duration_budget(both, 'LIGHT'), 300)
        self.assertEqual(_duration_budget(both, None), 300, 'không biết mức thì dùng ngân sách chung')

    def test_without_the_full_key_one_budget_applies_to_both(self):
        from qc_harness.execution.runner import _duration_budget
        only = {'max_run_duration_seconds': 300}
        self.assertEqual((_duration_budget(only, 'FULL'), _duration_budget(only, 'LIGHT')), (300, 300))

    def test_the_policy_declares_a_bigger_budget_for_full(self):
        budgets = _policy_budgets()
        self.assertGreater(budgets['max_run_duration_seconds_full'], budgets['max_run_duration_seconds'])

    def test_a_bad_full_budget_is_refused(self):
        from qc_harness.quality.safety.policy import PolicyConfigurationError
        for bad in (0, -1, 'nine hundred', True):
            with self.assertRaises(PolicyConfigurationError, msg=repr(bad)):
                SafetyPolicy({'core_invariants': {'production_never_test': True, 'deny_by_default': True},
                              'budgets': {'max_run_duration_seconds': 300, 'max_run_duration_seconds_full': bad}})


class PartialEvidenceTests(unittest.TestCase):
    """GAP-14: ban ghi PARTIAL bao "khong test nao de lai artifact" trong khi artifact CO tren dia —
    Playwright van dang ghi luc don, con ham nay doc truoc khi no ghi xong."""

    class _Clock:
        """Dong ho gia: moi lan `sleep` thi thoi gian nhay, va co the lam viec gi do giua cac lan."""

        def __init__(self, on_sleep=None):
            self.t, self.on_sleep, self.slept = 0.0, on_sleep or (lambda n: None), 0

        def now(self):
            return self.t

        def sleep(self, seconds):
            self.slept += 1
            self.t += seconds
            self.on_sleep(self.slept)

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.results = Path(self._tmp.name) / "raw" / "test-results"
        self.results.mkdir(parents=True)
        self.addCleanup(self._tmp.cleanup)

        class _Rec:
            raw = self.results.parent
        self.rec = _Rec()

    def _case(self, name, size=10):
        d = self.results / name
        d.mkdir(exist_ok=True)
        (d / "trace.zip").write_bytes(b"x" * size)

    def test_an_artifact_written_during_shutdown_is_still_listed(self):
        from qc_harness.execution.runner import _partial_evidence
        clock = self._Clock(on_sleep=lambda n: self._case("EXEC-03-chromium") if n == 2 else None)
        out = _partial_evidence(self.rec, sleep=clock.sleep, clock=clock.now)
        self.assertEqual(out["dirs"], ["EXEC-03-chromium"], "doc sau khi cay thu muc dung yen")
        self.assertTrue(out["settled"])

    def test_a_tree_that_never_settles_says_so_instead_of_claiming_a_list(self):
        from qc_harness.execution.runner import _partial_evidence
        grow = self._Clock()
        grow.on_sleep = lambda n: self._case(f"EXEC-{n:02d}-chromium")
        out = _partial_evidence(self.rec, sleep=grow.sleep, clock=grow.now, timeout=5.0)
        self.assertFalse(out["settled"], "cay con thay doi thi khong duoc noi la da chot")
        self.assertGreaterEqual(out["waited_seconds"], 5.0)

    def test_a_quiet_tree_is_read_at_once_and_hidden_dirs_are_left_out(self):
        from qc_harness.execution.runner import _partial_evidence
        self._case("EXEC-01-chromium")
        (self.results / ".playwright-artifacts-0").mkdir()
        clock = self._Clock()
        out = _partial_evidence(self.rec, sleep=clock.sleep, clock=clock.now)
        self.assertEqual(out["dirs"], ["EXEC-01-chromium"])
        self.assertTrue(out["settled"])

    def test_a_file_still_growing_counts_as_not_settled_yet(self):
        from qc_harness.execution.runner import _partial_evidence
        self._case("EXEC-01-chromium", size=1)
        clock = self._Clock()
        clock.on_sleep = lambda n: self._case("EXEC-01-chromium", size=n * 100) if n < 3 else None
        out = _partial_evidence(self.rec, sleep=clock.sleep, clock=clock.now)
        self.assertTrue(out["settled"])
        self.assertGreater(out["waited_seconds"], 0, "phai cho qua luc file con lon len")

    def test_no_results_directory_is_an_empty_settled_list(self):
        from qc_harness.execution.runner import _partial_evidence

        class _Empty:
            raw = Path(self._tmp.name) / "nowhere"
        clock = self._Clock()
        out = _partial_evidence(_Empty(), sleep=clock.sleep, clock=clock.now)
        self.assertEqual(out["dirs"], [])
        self.assertTrue(out["settled"])


class StepEvidenceTests(unittest.TestCase):
    """GAP-15: gate bao PASSED=2 trong khi evidence cua suite co 7 NOT_RUN va 0 invariant duoc tinh."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def _write(self, name, rows):
        (self.dir / name).write_text(json.dumps({'runTag': name, 'results': rows}, ensure_ascii=False),
                                     encoding='utf-8')

    @staticmethod
    def _inv(step, verdict, code='INV-1', **detail):
        return {'step': step, 'check': code, 'verdict': verdict, 'detail': {'invariant': code, **detail}}

    def test_tally_counts_by_case_and_ignores_non_invariant_rows(self):
        from qc_harness.execution.runner import _step_evidence_tally
        self._write('a.json', [
            {'step': 'EXEC-01/setup-grant', 'check': 'cap xu', 'verdict': 'PASS', 'detail': {'balance': 10}},
            self._inv('EXEC-01/INV-7', 'PASS', 'INV-7'),
            self._inv('EXEC-01/INV-5', 'FAIL', 'INV-5'),
            self._inv('EXEC-02/INV-1', 'INFO', 'INV-1', state='NOT_RUN'),
            self._inv('EXEC-02/INV-11', 'BLOCKED_DATA', 'INV-11', blockedBy='Q-24'),
            {'step': 'EXEC-05/CP-6', 'check': 'NOT_RUN', 'verdict': 'INFO', 'detail': {'consumptionPoint': 'CP-6'}},
        ])
        tally = _step_evidence_tally(self.dir)
        self.assertEqual(tally['EXEC-01'], {'passed': 1, 'failed': 1, 'not_run': 0, 'blocked': 0})
        self.assertEqual(tally['EXEC-02'], {'passed': 0, 'failed': 0, 'not_run': 1, 'blocked': 1})
        self.assertNotIn('EXEC-05', tally, 'dong khong nêu invariant khong duoc lam lech phep dem')

    def test_a_case_that_computed_nothing_is_inconclusive(self):
        from qc_harness.execution.runner import _inconclusive_cases
        self.assertEqual(_inconclusive_cases({'EXEC-02': {'passed': 0, 'failed': 0, 'not_run': 5, 'blocked': 0}}),
                         ['EXEC-02'])
        self.assertEqual(_inconclusive_cases({'EXEC-03': {'passed': 0, 'failed': 0, 'not_run': 0, 'blocked': 2}}),
                         ['EXEC-03'], 'toan BLOCKED cung la chua kiem duoc gi')

    def test_mostly_not_run_is_inconclusive_even_with_one_pass(self):
        from qc_harness.execution.runner import _inconclusive_cases
        self.assertEqual(_inconclusive_cases({'X': {'passed': 1, 'failed': 0, 'not_run': 4, 'blocked': 0}}), ['X'])

    def test_a_real_measurement_is_not_inconclusive(self):
        from qc_harness.execution.runner import _inconclusive_cases
        self.assertEqual(_inconclusive_cases({'EXEC-01': {'passed': 6, 'failed': 1, 'not_run': 0, 'blocked': 1}}), [])

    def test_one_hollow_case_does_not_void_the_others(self):
        from qc_harness.execution.runner import _inconclusive_cases
        self.assertEqual(_inconclusive_cases({'A': {'passed': 3, 'failed': 0, 'not_run': 0, 'blocked': 0},
                                              'B': {'passed': 0, 'failed': 0, 'not_run': 2, 'blocked': 0}}), ['B'])

    def test_missing_or_broken_evidence_is_not_a_crash(self):
        from qc_harness.execution.runner import _step_evidence_tally
        self.assertEqual(_step_evidence_tally(self.dir / 'nope'), {})
        (self.dir / 'bad.json').write_text('{not json', encoding='utf-8')
        self.assertEqual(_step_evidence_tally(self.dir), {})

    def test_INCONCLUSIVE_is_a_terminal_run_state(self):
        from qc_harness.execution.evidence import RUN_STATES, TERMINAL
        self.assertIn('INCONCLUSIVE', RUN_STATES)
        self.assertIn('INCONCLUSIVE', TERMINAL)

    def test_the_analysis_names_the_hollow_cases_and_the_counts(self):
        from qc_harness.execution.runner import _analysis
        from qc_harness.execution.gate import RunRequest

        class _Rec:
            run_id = 'RUN-X'

        req = RunRequest(project_id='ALPHA', task_id='T', environment='staging', base_url='https://x.stg.y',
                         test_type='regression', suite='tests/a.spec.ts', side_effects='NONE', requested_by='qc')
        text = _analysis(_Rec(), req, [{'case_id': 'EXEC-02', 'status': 'PASSED'}], 0, 'Playwright',
                         {'EXEC-02': {'passed': 0, 'failed': 0, 'not_run': 5, 'blocked': 0}}, ['EXEC-02'])
        self.assertIn('## STEP EVIDENCE', text)
        self.assertIn('## INCONCLUSIVE', text)
        self.assertIn('| EXEC-02 | 0 | 0 | 5 | 0 |', text)

    def test_the_suite_is_told_where_to_copy_its_evidence(self):
        from qc_harness.execution.runner import STEP_EVIDENCE_ENV, STEP_EVIDENCE_DIR
        self.assertEqual(STEP_EVIDENCE_ENV, 'PAM_STEP_EVIDENCE_DIR')
        self.assertTrue(STEP_EVIDENCE_DIR)


class SelectedRunTests(unittest.TestCase):
    """Chạy lại ĐÚNG một case phải ở trong cổng. Không có đường này thì cách duy nhất để đo lại một
    phép đo còn thiếu là gọi runner trực tiếp — và run đó không được ghi vào đâu cả."""

    def test_select_becomes_a_grep_on_the_case_title(self):
        from qc_harness.execution.runner import _playwright_cmd
        cmd = _playwright_cmd('/bin/pw', 'tests/a.spec.ts', 1, '/out', 'EXEC-02/portal')
        self.assertIn('--grep', cmd)
        self.assertEqual(cmd[cmd.index('--grep') + 1], 'EXEC-02/portal')
        self.assertEqual(cmd[2], 'tests/a.spec.ts', 'lựa chọn không được đổi file suite cổng đã chốt')

    def test_no_select_means_the_whole_suite_file(self):
        from qc_harness.execution.runner import _playwright_cmd
        self.assertNotIn('--grep', _playwright_cmd('/bin/pw', 'tests/a.spec.ts', 1, '/out', ''))

    def test_the_analysis_says_SUBSET_before_the_counts(self):
        from qc_harness.execution.runner import _analysis
        from qc_harness.execution.gate import RunRequest

        class _Rec:
            run_id = 'RUN-X'

        req = RunRequest(project_id='ALPHA', task_id='T', environment='staging', base_url='https://x.stg.y',
                         test_type='regression', suite='tests/a.spec.ts', side_effects='NONE',
                         select='EXEC-03', requested_by='qc')
        text = _analysis(_Rec(), req, [{'case_id': 'EXEC-03', 'status': 'PASSED'}], 0, 'Playwright')
        self.assertIn('## SUBSET RUN', text)
        self.assertLess(text.index('## SUBSET RUN'), text.index('## VERIFIED RESULT'),
                        'cảnh báo phải đứng TRƯỚC con số, không thì người đọc đã kết luận rồi')
        self.assertIn('EXEC-03', text)
        whole = _analysis(_Rec(), RunRequest(project_id='ALPHA', task_id='T', environment='staging',
                                             base_url='https://x.stg.y', test_type='regression',
                                             suite='tests/a.spec.ts', side_effects='NONE', requested_by='qc'),
                          [{'case_id': 'EXEC-03', 'status': 'PASSED'}], 0, 'Playwright')
        self.assertNotIn('SUBSET', whole, 'run đủ bộ thì không được gắn nhãn subset')


def _policy_budgets():
    from qc_harness.quality.safety.policy import parse_simple_yaml
    return parse_simple_yaml(Path('config/qa-safety-policy.yaml').read_text(encoding='utf-8'))['budgets']
