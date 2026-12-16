# qc-harness

**English** · [Tiếng Việt](README.vi.md)

An agent harness for QC work. It gives Claude Code, Codex, Gemini/Antigravity (or any agent that can run a
shell command) one shared contract for a QC task: open the task, get a routed plan of skills, run each step
behind safety gates, close with evidence, and turn approved lessons into knowledge the next task can use.

The default agent persona is **Pam**, a QC teammate. Skills are named `pam-*`.

Built for a **solo QC** juggling several projects and for **small teams** that want agents to do the
repetitive QC work while a human stays in control.

## Why

Prompting an agent to "test this ticket" works until it doesn't: it tests production by accident, claims a
PASS without evidence, forgets what it learned last week, or mixes up two projects. qc-harness puts those
rules in code instead of in a prompt:

| Problem | What the harness does |
|---|---|
| Agent touches production | Deny-by-default execution gate; unknown or production hosts are blocked, fail-closed |
| "PASS" with no proof | A task closes only with evidence bound to the task; offline checks are never reported as an app PASS |
| Secrets leak into logs, git or chat | Security gate scans before every commit, sync or export; secrets stay outside the workspace |
| Context mixes across projects | Each project is isolated; knowledge is tagged by project and never crosses over |
| Lessons get lost | Lessons from closed tasks become *candidates*; only a human reviewer can promote them |
| Different agents, different habits | One CLI contract (`pam task open/step/close`) and one skill set for every host |

## Quickstart

Requires Python 3.9+. No third-party dependencies.

```sh
git clone <this repo> qc-harness && cd qc-harness
python3 -m venv .venv && . .venv/bin/activate && python -m pip install --upgrade pip
pip install -e .

# create a deployment (deny-by-default) for your own projects
mkdir -p ~/qc-work/projects/shop
qc-harness --home ~/qc-work init --workspace-id myteam --display-name "My Team" \
  --project SHOP=projects/shop --reviewer you --workspace-root ~/qc-work \
  --env SHOP:STG=api.shop.stg.mycompany.io --prod-pattern '\.mycompany\.com$'

qc-harness --home ~/qc-work doctor          # every check should be OK
qc-harness --home ~/qc-work task open --project SHOP --goal "retest SHOP-12 login with wrong password" \
  --type BUG_RETEST --input bug_key=SHOP-12
```

See the whole flow on a fake app first: `python3 examples/demo/run_demo.py` (10 minutes, `127.0.0.1` only).

`task open` returns JSON with the routed task type (feature test, bug retest, regression, triage…), the
plan of steps and the skill for each step. Your agent follows that plan.

Install the skills into your agent host:

```sh
qc-harness --home ~/qc-work host install --host claude-code --target /path/to/your/repo --dry-run
# hosts: claude-code (.claude/skills + .claude/agents), codex / generic (.agents/skills + .agents/roles), hermes
```

Skills are installed **into the target repo**. Opening an agent inside the `qc-harness` folder itself shows
no QC skill. Per-agent instructions: [SETUP.md](SETUP.md).

## Skills (pack `qc`)

| Skill | When |
|---|---|
| `pam-qc-test-card` | "test card / check ticket <KEY>" — 8 steps, screenshot evidence, tracker update |
| `pam-qc-lead` | several tickets or team mode — plans, delegates to subagents, verifies |
| `pam-qc-reporting` | every comment, bug or report — templates, failure block, impact section, annotated screenshots |
| `pam-qc-data-impact` | mandatory phase before writing cases or verifying a bug |
| `pam-qc-test-planning`, `pam-qc-execution`, `pam-qc-evidence-review` | case design, data-driven execution, evidence challenge |
| `pam-tracker-reconciliation`, `pam-thread-investigator` | reconcile with the tracker, rebuild conversation context |
| `qc`, `pam-harness`, `pam-qc-intake`, `pam-qc-requirement-gate`, `pam-qc-system-impact`, `pam-qc-impact`, `pam-qc-orchestrator`, `pam-qc-handoff`, `pam-project-context` | routing and the remaining plan steps |

Subagents: `test-designer`, `impact-coverage-reviewer`, `qc-reporter`, `tc-maintainer`. Shared knowledge
installed by `init`: 27 generalised lessons (`qc_harness/packs/qc/knowledge.jsonl`). Skills are written in
Vietnamese with an English description; the CLI, gates and knowledge are in English.

Set `QC_HARNESS_HOME=~/qc-work` once and you can drop `--home`. `pam` is an alias of `qc-harness`.

## Layout

```
qc_harness/          the package (core)
  harness/           CLI, packs, host install, doctor, backup
  qc_team/           QC routing, gates, evidence, provenance
  execution/         execution gate (environments, hosts, approvals)
  quality/safety/    safety policy, egress control, kill switch
  security/          secret scanner and gate
  memory/            knowledge & experience DB with review lifecycle
  state/             task state, multi-task, handoff
  context/ knowledge/  project context and local document index
  jira/              optional Jira adapter (offline-first)
  packs/qc, packs/ba skill packs (SKILL.md) and portable knowledge
  packs/qc/agents     subagent definitions installed by `host install`
examples/demo/       runnable 10-minute tour on the fake app
tools/webwright_guard/ network-level production guard for browser automation
config/              demo deployment profile used by the test suite (fake data)
tests/               offline test suite
```

## Concepts

- **Deployment**: a folder (`QC_HARNESS_HOME`) with your config, projects and runtime state (`.pam/`). Your
  data lives there, never in this repo.
- **Pack**: a set of skills plus routing rules and portable knowledge. `qc` ships today; `ba` is early.
- **Task**: `open` → `step` → `close`. Every step is logged; closing needs evidence and an outcome.
- **Knowledge & experience**: lessons start as candidates and need a reviewer to be promoted. Only
  promoted entries reach the next task.
- **Gates**: execution, security and egress checks are code, not prompt text. They fail closed.

## Integrations (optional)

Core runs with no integration. Optional adapters: Jira (tracker), Google Chat (team messages), Google
Drive (document sync). Each one needs its secret in the owner's secret store
(`~/.qc-harness-secrets/`, mode 700) and is denied until configured.

## Tests

```sh
python3 -m pytest -q tests        # or: python3 scripts/run-offline-tests.py
python3 -m qc_harness.security.leak .   # no private data before sharing (also a pre-commit hook)
```

The suite is offline and hermetic. Tests marked `needs a live deployment` are skipped here.

## Status

0.3.0. Extracted from a QC agent used daily on real projects. Company data was removed and replaced with a
fake demo profile (Acme, projects ALPHA/KAPPA/GAMMA/DELTA); `tests/test_no_private_data.py` and the commit hook
keep it that way. See [ROADMAP.md](ROADMAP.md).

## License

[MIT](LICENSE)
