# Setup — use qc-harness with your own agent

**English** below · [Tiếng Việt](#tiếng-việt)

## 1. Install (once per machine)

```sh
git clone <this repo> qc-harness && cd qc-harness
python3 -m venv .venv && . .venv/bin/activate
python -m pip install --upgrade pip  # needed: pip < 21.3 (macOS system Python 3.9) cannot install this
python -m pip install -e .           # Python 3.9+, no third-party dependency
python examples/demo/run_demo.py     # optional: 10-minute tour on a fake app
```

## 2. Create your deployment (once per team or per person)

A deployment is a folder outside this repo that holds your config, projects and runtime state.

```sh
export QC_HARNESS_HOME=~/qc-work
mkdir -p ~/qc-work/projects/shop
qc-harness init --workspace-id myteam --display-name "My Team" \
  --project SHOP=projects/shop --reviewer you --workspace-root ~/qc-work \
  --env SHOP:STG=api.shop.stg.mycompany.io,admin.shop.stg.mycompany.io \
  --env SHOP:DEV=api.shop.dev.mycompany.io \
  --prod-pattern '\.mycompany\.com$'
qc-harness doctor
```

- `--env` declares test hosts. A host without an environment label (`dev`, `stg`, `staging`, `test`, `qa`,
  `uat`) or one that matches a production pattern is refused. Nothing else can be executed: undeclared
  hosts stop the run.
- `--prod-pattern` adds your production domains to the deny list (regex, repeatable).
- Then edit `~/qc-work/config/tracker-workflow.md`: which tools read and write your tracker
  (Jira MCP, Linear, GitHub CLI…), which statuses mean "ready for QA", the PASS/FAIL transitions.
- Secrets never go in config. Integrations read them from `~/.qc-harness-secrets/` (mode 700) at run time.

## 3. Connect your agent

```sh
qc-harness host install --host claude-code --target /path/to/your/repo --dry-run   # look first
qc-harness host install --host claude-code --target /path/to/your/repo
```

| Host | Instructions | Skills | Subagents / roles |
|---|---|---|---|
| `claude-code` | `AGENTS.md` + `CLAUDE.md` (`@AGENTS.md`) | `.claude/skills/` | `.claude/agents/` (real subagents) |
| `codex` | `AGENTS.md` | `.agents/skills/` | `.agents/roles/` (briefs the lead hands to workers) |
| `hermes` | `AGENTS.md` | `.hermes/skills/` | `.hermes/roles/` |
| `generic` (Antigravity, Gemini, any shell-capable agent) | `AGENTS.md` | `.agents/skills/` | `.agents/roles/` |

The installer only writes inside a managed block of `AGENTS.md` and never overwrites a skill you edited
(it reports `KEPT_LOCAL_VERSION`). Run it again after `git pull` to update.

Skills appear in the **target repo**, not in this folder: opening an agent inside `qc-harness/` itself
shows no QC skill.

## 4. Daily use

| You say | Skill |
|---|---|
| "test card SHOP-12" / "check ticket SHOP-12" | `pam-qc-test-card` — 8 steps, evidence, tracker update |
| "retest SHOP-12" | `pam-qc-test-card` with `--type BUG_RETEST` |
| "test SHOP-12, SHOP-13, SHOP-14" or "/qc-lead" | `pam-qc-lead` — plans and delegates to subagents |
| "customer reports X" | `qc` → triage + `pam-tracker-reconciliation` |
| any comment, bug or report | `pam-qc-reporting` templates |

## 5. What makes the quality, and where it lives

| Source | Where |
|---|---|
| Gates in code: production deny, mandatory impact analysis, independent case review at FULL depth, verdict needs a gated run | `qc_harness/` |
| Workflow and output standard | skills in `qc_harness/packs/qc/skills/` (+ `references/` methodology) |
| Lessons that apply to any project | `qc_harness/packs/qc/knowledge.jsonl` — installed by `init`, retrieved by `task open` |
| Your project knowledge (data flow map, business rules) | `<deployment>/projects/<id>/knowledge/` — you build it; `pam-qc-data-impact` explains how |
| Your company's lessons | add a pack under `<deployment>/packs/<name>/` (same layout as `packs/qc`) |

## 6. Sharing a fork safely

```sh
sh scripts/install-hooks.sh                      # commit gate: secret scan + private-data check
export QC_HARNESS_LEAK_DENYLIST=~/private/leak-denylist.txt   # your customer names, real keys; kept OUTSIDE the repo
python3 -m qc_harness.security.leak .            # run it any time
```

---

## Tiếng Việt

1. **Cài:** trong thư mục repo: `python3 -m venv .venv && . .venv/bin/activate`, `python -m pip install --upgrade pip` (pip cũ của Python 3.9 trên macOS không cài được), rồi `python -m pip install -e .`; thử `python3 examples/demo/run_demo.py`.
2. **Tạo deployment** (thư mục riêng, ngoài repo): `qc-harness init … --env <ID>:STG=<host> --prod-pattern '<regex>'`.
   Host không có nhãn môi trường hoặc giống production bị từ chối. Sửa `config/tracker-workflow.md`
   cho đúng tracker. Secret để ở `~/.qc-harness-secrets/`, không bao giờ trong config.
3. **Nối agent:** `qc-harness host install --host <claude-code|codex|hermes|generic> --target <repo>` —
   skill + subagent được cài **vào repo đích**; mở agent trong chính folder harness sẽ không thấy skill.
4. **Dùng:** "test card SHOP-12" ⇒ `pam-qc-test-card`; nhiều ticket ⇒ `pam-qc-lead`; mọi comment/bug ⇒
   mẫu `pam-qc-reporting`.
5. **Chất lượng đến từ:** gate trong code + skill/phương pháp + bài học chung (cài sẵn) + tri thức dự án
   do bạn tự xây (data flow map). Bài học riêng công ty: thêm một pack ở `<deployment>/packs/`.
6. **Chia sẻ bản fork:** `sh scripts/install-hooks.sh`, đặt `QC_HARNESS_LEAK_DENYLIST` trỏ tới danh sách
   tên khách/mã thật **nằm ngoài repo**.
