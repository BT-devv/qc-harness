---
name: pam-po-release
description: PO hat — acceptance and release. Generate UAT scenarios from approved ACs, set acceptance criteria before running, build a go/no-go release-readiness report by risk rank (tested, untested, open FAILs, residual risks, who accepts each risk), and write release notes; drafts stakeholder messages but sending waits for approval. Go/no-go is the user's decision — the agent only recommends. Use when the user says "UAT", "acceptance", "can we release?", "go/no-go", "release notes".
---

# Pam Skill — Acceptance and Release Readiness (PO)

## 1. Purpose & Scope

Covers UAT (scenarios, acceptance results) and release readiness (go/no-go report, release notes).
The pack does not declare dedicated task types for these flows; run them as analysis tasks and record the
facts below, or use your deployment's task types if it defines them.

**Hat-separation rules T1–T5**: see `pam-ba-requirement`. Here: UAT stands only on approved ACs (T1, T2);
**go/no-go is the user's decision**, the agent only recommends (T3); the agent is never the person who
accepts a risk.

Outputs: `<project dir>/reports/<release|KEY>-uat-plan.md`, `<release>-release-readiness.md`,
`<release>-release-note.md`. Use the deployment's UAT-plan and release-note templates if present.

## 2. Part 1 — UAT scenarios from ACs

UAT differs from QC testing: the accepter is a **business user**, scenarios are written in business
language and follow real work, not test technique.

1. Collect the `AC-` list of the release's stories. Each AC must stand on an `APPROVED` document or be
   `[confirmed CF-xx]`. An AC still `[assumed]` is **not** a UAT oracle: list it under "ACs not approved —
   approval needed before UAT", batched into "needs you". While unapproved ACs remain in scope, acceptance
   **cannot fully pass** (`UAT_PARTIAL`), even if every other scenario passes.
2. Each AC ⇒ ≥1 scenario `UAT-<n>`; one scenario may cover several ACs if it is one continuous task.
3. Each scenario: **accepter role**, preconditions + required data, steps in business language, expected
   result **copied from the AC's Then** (never reworded), AC references, layer (`UI`/`IOS`/`ANDROID`/
   `MINIAPP`), environment.
4. At least one end-to-end scenario per RR1/RR2 feature (start → last consumer, e.g. create order →
   end-of-day report).
5. AC → UAT traceability table: no approved AC without a scenario.

UAT runs on an allowed test environment (DEV/STG/UAT as declared). Data on production is handled by the user.

## 3. Part 2 — Acceptance criteria

Set **before** UAT runs, written in the UAT plan, approved by the user with the plan. Defaults by RR rank
(the user may change them — record a `DEC-`):

| Feature rank | Passes when |
|---|---|
| RR1 | 100% scenarios `PASS@<declared layer>`; 0 open FAIL; every AC has a UI/app-layer result (not API only) |
| RR2 | 100% scenarios have a result; 0 open P1 FAIL; open P2/P3 FAILs need an accepting `DEC-` |
| RR3, RR4 | ≥1 run per AC; open FAILs listed, each with an accepting or deferring `DEC-` |

Layered results: `PASS@API` for a case declared at UI **is not** acceptance (counts as untested). An app on
two platforms gets one result per platform. A layer that cannot run because of a declared and approved
limitation ⇒ "not checked at layer X — declared limitation".

## 4. Part 3 — Release-readiness report

One page, conclusion first. Count from real data (execution records, tracker), never from memory.

```
# Release <name> — Readiness
Agent recommendation: GO | GO_WITH_RISKS | NO_GO — <one-line reason>
Decision: <waiting for user> | DEC-xx (who, date)
Scope: DEC-<release scope> + changes DEC-…  · Build: <commit/build id> · Environments tested: <…>
```

| Section | Content |
|---|---|
| Tested | per feature: RR rank, AC count, `PASS@layer`, result source |
| Untested | ACs/scenarios/layers not run and **why** (`BLOCKED:<reason>`) |
| Open FAILs | bug key, feature, RR rank, P level, who is fixing, workaround |
| Residual risks | each: if it happens who is hurt and how, likelihood, how it would be detected after release, rollback |
| Risk acceptance | per risk one authorised person + `DEC-`; none yet ⇒ "waiting for user" |
| Out of scope / deferred | items removed from the release and their `DEC-` |
| Legacy records, migration | what must run before/after release, who does it |

Recommendation rules (the agent applies them, the user decides):

| Condition | Recommendation |
|---|---|
| RR1 feature has an open FAIL, or an RR1 AC is untested at its declared layer | `NO_GO` — unless an `APPROVED` `DEC-` accepts that risk, then `GO_WITH_RISKS` |
| RR2 has an open P1 FAIL | `NO_GO` (same exception) |
| Only RR3–RR4 FAIL/untested items, or RR2 P2/P3 FAILs, each with an accepting `DEC-` | `GO_WITH_RISKS`, listing the conditions |
| Acceptance criteria met, no unowned residual risk | `GO` |
| Not enough data to count | `NO_GO` + "missing data: …" — never guess |

## 5. Part 4 — Release notes and stakeholder messages

- Release notes: changes in user language, effect on daily work, actions users must take, known open
  issues (matching "Open FAILs"), how to report problems. No internal codes, personal names or local
  paths in customer-facing text.
- Only include what `PASS`ed or was explicitly accepted; never advertise a failing feature.
- **Drafting is the agent's job; sending needs approval** (messages to developers/customers, posts to shared
  channels) — put the draft in "needs you" and send only after the user approves content and recipients.

## 6. Closing the steps (`pam task`)

Record these facts; deployments that enforce gates check exactly these keys, otherwise they land in the
run log. `decision.by` and `risk_accepted_by` must be **a named person** (the user's or PIC's login), never
the agent, a generic word or a placeholder (`<…>`, `TODO`, `tbd`, `n/a`, empty). Every product decision
(`GO`, `GO_WITH_RISKS`, `NO_GO`, `UAT_ACCEPTED`, `UAT_REJECTED`) requires `decision`; nobody has decided
yet ⇒ close `NEEDS_OWNER_DECISION`.

### UAT

| Step | Facts |
|---|---|
| `load_context` | — |
| build UAT plan (Parts 1, 2) | `uat_trace` (results not needed yet), `unapproved_ac` |
| record UAT results | `uat_trace` with a `result` per scenario |
| `conclude` | — |

Outcomes: `UAT_ACCEPTED` · `UAT_REJECTED` · `UAT_PARTIAL` · `NEEDS_OWNER_DECISION` · `INSUFFICIENT_EVIDENCE` · `BLOCKED`.

- `uat_trace` = `[{"scenario": "UAT-01", "ac": "AC-…" | ["AC-…"], "required_layer": "UI" | ["IOS", "ANDROID"], "result": "PASS@UI" | ["PASS@IOS", "FAIL@ANDROID"]}]`.
  `result` is `PASS`/`FAIL`/`NOT_RUN`/`BLOCKED`, optionally with a layer (`@API`, `@UI`, `@IOS`, `@ANDROID`,
  `@MINIAPP`). **One row per scenario**; several layers ⇒ lists. Declared UI with only `PASS@API` ⇒ not done;
  each platform needs its own `PASS`; a `waiver` points to the declared layer limitation.
- `unapproved_ac` = list of `[assumed]` ACs excluded; may be empty, must be declared.
- `decision` = `{"by": "<accepter name>", "result": "ACCEPTED"|"REJECTED", "where": "<comment / minutes>"}` —
  required for `UAT_ACCEPTED` and `UAT_REJECTED`, must match the outcome. `UAT_ACCEPTED` also requires every
  `result` to be PASS at the required layers and `unapproved_ac` empty. `UAT_PARTIAL` is an execution state
  and needs no `decision`.
- Choosing the outcome: all PASS, no unapproved AC, signed ⇒ `UAT_ACCEPTED` · someone authorised rejects
  (RR1/RR2 FAIL or criteria violated) ⇒ `UAT_REJECTED` · not finished (NOT_RUN, BLOCKED, unapproved AC) ⇒
  `UAT_PARTIAL` · finished with full results but unsigned ⇒ `NEEDS_OWNER_DECISION`.

```json
{"unapproved_ac": ["AC-CART-10"],
 "uat_trace": [{"scenario": "UAT-01", "ac": "AC-CART-07", "required_layer": ["UI", "ANDROID"], "result": ["PASS@UI", "FAIL@ANDROID"]},
               {"scenario": "UAT-03", "ac": "AC-CART-08", "required_layer": "UI", "result": "NOT_RUN"}]}
```

### Release readiness

| Step | Skill | Facts |
|---|---|---|
| `load_context` | | — |
| collect release status (Part 3) | **this skill** | `untested`, `residual_risks`, `rr1_failures`, `recommendation` |
| decide release | `pam-po-decision` | `decision` once the user has decided |
| `conclude` | | — |

Outcomes: `GO` · `GO_WITH_RISKS` · `NO_GO` · `NEEDS_OWNER_DECISION` · `INSUFFICIENT_EVIDENCE` · `BLOCKED`.

| Fact | Shape |
|---|---|
| `untested` | list (AC/scenario/layer not run + reason), or `"none: <what was checked>"` |
| `residual_risks` | list (each names its owner or "waiting for user"), or `"none: <what was checked>"` |
| `rr1_failures` | `[{"case": "<case/bug>", "risk_accepted_by": "<person>"}]`; may be empty, must be declared; missing owner ⇒ cannot close `GO*` |
| `recommendation` | the agent's proposal: `"GO"` / `"GO_WITH_RISKS"` / `"NO_GO"` (or `{"verdict", "why"}`) |
| `decision` | `{"by": "<decision maker>", "result": "GO"\|"GO_WITH_RISKS"\|"NO_GO", "where": "<source>"}` — outcome must equal `decision.result` |

Also useful in the report (not gated): `tested`, `open_fails`, `scope_decision` (scope `DEC-`).

Closing rules: `GO` with any `residual_risks`/`rr1_failures` ⇒ rejected, use `GO_WITH_RISKS`;
`GO`/`GO_WITH_RISKS` with an `rr1_failures` entry lacking a real `risk_accepted_by` ⇒ rejected.
**The outcome is the user's decision, not the agent's recommendation**: a complete report with no decision
yet ⇒ close `NEEDS_OWNER_DECISION`, even when the recommendation is `NO_GO`.

```json
{"untested": ["AC-BOOK-05 at ANDROID — BLOCKED:ENV, emulator has no build yet"],
 "residual_risks": ["Rescheduling close to the slot on a slow network may create two bookings — owner: waiting for user"],
 "rr1_failures": [{"case": "UAT-04 FAIL@ANDROID", "risk_accepted_by": "<decision maker name>"}],
 "recommendation": {"verdict": "GO_WITH_RISKS", "why": "one RR1 FAIL with an accepted risk"},
 "decision": {"by": "<decision maker name>", "result": "GO_WITH_RISKS", "where": "<comment on the release epic, date>"}}
```

```
pam task open --project <ID> --goal 'Release readiness <name>'
pam task step <TASK_ID> <status step> --facts facts-release.json
pam task step <TASK_ID> <decision step> --facts facts-decision.json
pam task close <TASK_ID> --outcome GO_WITH_RISKS --evidence <project dir>/reports/<release>-release-readiness.md
# no decision yet: --outcome NEEDS_OWNER_DECISION
```

## 7. MUST

1. UAT stands only on approved ACs; `[assumed]` ACs are excluded and listed.
2. UAT expected results are copied from the AC's Then, never reworded.
3. Acceptance criteria are set before running.
4. The report has: tested, untested (with reasons), open FAILs, residual risks, who accepts each.
5. `PASS@API` never replaces a declared UI/app-layer result.
6. The recommendation follows the table; go/no-go and risk acceptance are the user's (`DEC-`).
7. Stakeholder messages: drafted, sending waits for approval.
8. Never manipulate production data.
9. Acceptance on the tracker (start / sign-off / fail) goes through the tracker adapter, dry-run first;
   sign-off is a product decision ⇒ run for real only after the user approved it (recorded as a `DEC-`).

## 8. Self-check

- [ ] Every approved AC has ≥1 UAT scenario; no scenario stands on an `[assumed]` AC
- [ ] Counts in the report come from named sources and match the tracker
- [ ] Every residual risk has an owner or "waiting for user"
- [ ] Recommendation matches the rule table; every exception has a `DEC-`
- [ ] Release notes contain no internal codes or personal names and do not hide open issues
- [ ] No message sent without approval

## 9. Lessons

Approved guidance arrives through `pam task open`. New lessons are proposed at `pam task close`; only an
approver can promote them.
