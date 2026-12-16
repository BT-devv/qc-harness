# Roadmap

## Done in 0.3.0

- QC pack: test-card, test-planning, execution, data-impact, lead synced with the latest method (environment check first, hotfix two-phase, regression by touched zone, layer verdicts, runnable cases).
- New skills: risk model (RR1–RR4 register, depth floors, label taxonomy, abuse catalogue), chartered exploration, read-only branch review.
- BA pack: requirement and PO decision updated (hat-separation rules); new spec writing, blind spec review, PO release/UAT.

## Done in 0.2.0

- Private-data guard: `qc_harness.security.leak` (built-in rules + an owner denylist kept outside the repo),
  `tests/test_no_private_data.py`, pre-commit hook (`scripts/install-hooks.sh`), CI workflow.
- Demo project: `examples/demo/run_demo.py` on `tests/mock_app`.
- Production host patterns for the browser guard read from `config/webwright-hosts.json` (no longer in code).
- Every skill the router plans is shipped (`pam-tracker-reconciliation`, `pam-thread-investigator`);
  a test keeps it that way.
- `playbook/` merged into the packs as `references/` of each skill; links checked by a test.
- New skills: `pam-qc-test-card`, `pam-qc-lead`, `pam-qc-reporting`. Subagents installed by `host install`.
- 20 more generalised lessons in pack knowledge (27 total).
- `init --env/--prod-pattern`: declares test hosts, refuses unlabelled or production-looking ones; enables task
  state so mandatory phases are enforced on a new deployment (they were silently off before).
- Revocation store no longer writes `.pam/` into the current directory.

## Next

1. **Rewrite the acceptance suites on the demo project** — `qc_team/test_acceptance.py` and
   `test_adapters_storage.py` were left out because they read real project documents.
2. **Separate the demo profile from the test fixtures** — `config/` doubles as the test profile and makes a
   source checkout its own deployment; move it to `tests/fixtures/profile/` and ship a minimal `config.example/`.
3. **Demo through the execution gate** — the demo checks the fake app directly; a gated run on `127.0.0.1`
   needs an `http` + dynamic-port target in the policy.
4. **English skills** — skills are Vietnamese with an English description; add full English versions of
   `pam-qc-test-card`, `pam-qc-reporting`, `pam-qc-data-impact`.
5. **State dir name** — runtime state is still `.pam/`; consider `.qc-harness/` with a migration.
6. **Tracker adapters as code** — today the tracker is described in `config/tracker-workflow.md` and driven by
   the host's own tools; a thin adapter interface would let the harness verify writes itself.
