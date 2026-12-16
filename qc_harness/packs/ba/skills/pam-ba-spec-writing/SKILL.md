---
name: pam-ba-spec-writing
description: BA hat — write a functional spec (FRS) and User Stories from the requirement dossier. Every rule gets a BR- code, every acceptance criterion an AC- code in testable Given/When/Then; state machine (valid and forbidden transitions), permission matrix, data dictionary, formulas with hand-worked numeric examples, error messages, NFRs, out of scope, legacy records, version history. Mandatory 14-dimension and abuse/failure sweep while writing; proposes an RR rank; document status DRAFT → REVIEWED → APPROVED → SUPERSEDED; changes go through CR-. Use when the user says "write the FRS", "write the spec", "write the story", "draft the AC", "change request", or after pam-ba-requirement.
---

# Pam Skill — Spec and User Story Writing (BA)

## 1. Purpose & Scope

Serves **`REQUIREMENT_ANALYSIS`** (the writing phase, after `pam-ba-requirement`) and change-request
impact work (writing a `CR-`). Required input: the requirement dossier from `pam-ba-requirement`. No
dossier ⇒ run that skill first; never write a spec from a single chat message.

**Hat-separation rules T1–T5**: see `pam-ba-requirement`. Every rule written here is `[assumed]` until
approved (T1) and must pass `pam-ba-spec-review` by a different agent/model (T4).

Place the document in the project's requirement folder (`<project dir>/requirements/`, or wherever the
project README points). If the deployment ships FRS / User Story / ready-for-dev templates, use them for
form; the mandatory sections below are the minimum content either way.

## 2. Codes and document status

| Code | Meaning | Rule |
|---|---|---|
| `BR-<FEAT>-<n>` | business rule | one rule, one checkable condition; codes never reused — a dropped rule is struck through with `SUPERSEDED by …` |
| `AC-<FEAT>-<n>` | acceptance criterion | Given/When/Then; each AC points to ≥1 `BR-` |
| `NFR-<n>` | non-functional requirement | a number and how it is measured — never "fast", "stable" |
| `Q-<n>` | open question | taken from the dossier, numbering kept |
| `CR-<n>` | change request | see section 8 |
| `US-<FEAT>-<n>` | User Story | points to its `AC-` |

`<FEAT>` is a short feature code (e.g. `LEAVE`, `STOCK`); reuse the code from the feature inventory if one exists.

Document status (at the top of the file and in the version history):

```
DRAFT ──spec review passed──> REVIEWED ──authorised approval──> APPROVED ──replaced──> SUPERSEDED
  ^                              │
  └──── returned (max one round, see pam-ba-spec-review) ────┘
```

- `DRAFT`: being written. Every BR is `[assumed]`.
- `REVIEWED`: passed independent review; still `[assumed]` — review is not approval.
- `APPROVED`: an authorised person approved. Record **one** `CF-xx` in the project's confirmation log
  (CF section of `<project dir>/knowledge/data-flow-map.md`) listing exactly the approved `BR-`/`AC-`.
  BRs not in that list stay `[assumed]`.
- `SUPERSEDED`: a newer version or an approved `CR-` replaces it. Never delete; note what replaces it.
- The agent **never** moves a document to `APPROVED` itself — only on a traceable approval (source, date, who).

## 3. Mandatory spec sections

A section that does not apply says "not applicable: <reason>" — never delete a section.

| # | Section | Requirement |
|---|---|---|
| 1 | Goal, scope, roles | why, for whom; reference the dossier |
| 2 | As-Is vs To-Be | copy the dossier table, keep source labels |
| 3 | Rules `BR-` | each: condition → result, source label, related `Q-` |
| 4 | State machine | table of **all** valid transitions (from → event → to, who may) **and** at least the important **forbidden** transitions with the system's reaction |
| 5 | Permission matrix | role × action: allowed / blocked; include scope (own vs others', branch/warehouse/tenant) and direct URL/API calls |
| 6 | Data dictionary | field, type, required, domain, default, unit, rounding, source |
| 7 | Formulas | formula + **hand-worked numeric examples** (section 5) |
| 8 | Error messages | code/condition → displayed text; unsourced text is `Q-` or `[assumed]`, never presented as decided |
| 9 | ACs `AC-` | testable Given/When/Then (section 4) |
| 10 | NFR | number + measurement method (response time, volume, basic security) |
| 11 | Data impact | entities `E-xx`, consumers, invariants — from the dossier |
| 12 | Legacy records | data existing before the change: correct as is, needs migration, or kept — say which, with an example |
| 13 | Out of scope | heard but not done, and who said so |
| 14 | 14-dimension + abuse sweep | table in section 6 |
| 15 | Open questions | open `Q-`, level, A/B |
| 16 | Proposed RR rank | section 7 |
| 17 | Traceability | BR → AC → US (QC continues down to cases and bugs) |
| 18 | Version history | version, date, status, who edited, what changed, which `CR-` |

## 4. Testable ACs

An AC is testable when two independent readers derive **the same concrete expected result**.

```
AC-LEAVE-04 (BR-LEAVE-02, BR-LEAVE-05)
Given an employee has 5 leave days left and an approved 2-day request whose start date has not passed
When the employee cancels the request
Then the request becomes Cancelled, the leave balance = 7, and the manager receives a cancellation notice
```

Fails if Then says "displays correctly", "handles appropriately", "shows an error", "fast" without saying
exactly what. Every AC touching a threshold needs an AC or example **at the boundary** (below, at, above).

## 5. Formulas with hand-worked examples

Numeric examples become **QC's oracle** once the document is approved. Each formula has ≥2 examples: one
ordinary, one at a boundary or a rounding case. Show every step, not just the answer. Numbers below are
made up.

```
BR-STOCK-07 Closing stock value = Σ(quantity on hand × average unit cost), rounded to the smallest currency unit, half up
Example 1: 10 units × 20.00 = 200.00 ; 4 boxes × 12.50 = 50.00 ⇒ 250.00
Example 2 (rounding): 3 units × 3.335 = 10.005 ⇒ 10.01
```

No source for the rounding rule, the order of deductions, or negative values ⇒ `Q-`; never choose for the business.

## 6. 14 dimensions and the abuse/failure catalogue — while writing

This is the cheapest place to stop defects. Walk all 14 dimensions (the same dimensions
`pam-qc-test-planning` uses for case design) and every relevant item of the deployment's abuse/failure
catalogue. **Every row ends in exactly one place**: a rule/AC, `not applicable: <reason>`, or a `Q-`.
An empty row ⇒ the spec is not finished.

| Dimension | Question the BA must answer | Ends in |
|---|---|---|
| `HAPPY` | how does the main flow go | BR/AC |
| `ALT` | alternative flows, other entry points (app/web/import) | |
| `NEG` | wrong, empty, duplicate, over-length data | |
| `BVA` | which thresholds, which side of the boundary (≤ or <) | |
| `STATE` | valid and forbidden transitions | |
| `ROLE` | who may, who is blocked, direct API calls | |
| `CONC` | double click, two people editing, replayed request | |
| `E2E` | which consumers read this data | |
| `ABUSE` | what a malicious user could exploit | |
| `INTEG` | third party slow, wrong, duplicate response; network loss mid-flow | |
| `TIME` | expiry, midnight, month end, time zones, device clock changes | |
| `LEGACY` | old records, migrated data | |
| `UX` | display, copy, empty states | |
| `NFR` | performance, volume, basic security | |

For `ABUSE` the BA **writes the blocking rule** (e.g. "each code can be used once, even with two
simultaneous requests"); the BA does not run attacks — that belongs to the test phase.

## 7. Proposed RR rank for a new feature

Impact (1–3) × Likelihood of breaking (1–3; a never-tested new feature gets +1), hard floor: impact 3 ⇒
not lower than RR2. Show the calculation, e.g. `Impact 3 (leave balance) × Likelihood 2 (new + calendar
integration) = 6 ⇒ RR1`. This is a **proposal** for the risk register; the user approves. Until approved,
a new feature is treated as RR1.

## 8. Change requests — `CR-`

Changing an `APPROVED` document ⇒ do not edit in place. Open a `CR-`:

```
CR-03 Allow cancelling an approved leave request
- Requested by, source, date: <…>
- Rules replaced: BR-LEAVE-02 (struck, SUPERSEDED by BR-LEAVE-10); new: BR-LEAVE-10, BR-LEAVE-11 — old codes never reused
- AC affected: AC-LEAVE-04 changed, AC-LEAVE-11 new
- Cases to redo: every case pointing to BR-LEAVE-02 / AC-LEAVE-04 (QC searches by code)
- Regression zones to rerun: Z-<code> from <project dir>/knowledge/regression-zones.md, or "no zone register"
- Legacy records: <how requests approved before the effective date are handled>
- Data impact: E-xx, consumers
- Status: DRAFT → (spec review) → awaiting approval; the decision is a DEC- in pam-po-decision
```

Approved CR ⇒ a new `APPROVED` spec version, the old one `SUPERSEDED`, old rules struck with the replacing code.

## 9. Putting it on the tracker

- Create stories/epics, edit descriptions, move BA steps **only through the tracker adapter**, dry-run first
  when the adapter supports it.
- **Never fill** estimate, dates, due date, assignee, QC owner or component the user has not stated — ask
  once, batched into "needs you". Effort belongs to developers.
- Editing a description someone else wrote ⇒ add a comment saying what changed and why.
- The tracker description copies only ACs that exist in the spec, keeps `AC-` codes, and states the
  document status (`DRAFT`/`REVIEWED`/`APPROVED`) so QC knows whether rules are approved (T2).
- Move a story to "analyzed / ready for dev" only when: the document is `APPROVED` (or the user explicitly
  lets it go with `[assumed]` parts, recorded as a `DEC-`), the ready-for-dev checklist passes, and an
  independent review happened.

## 10. Closing the steps (`pam task`)

Record these facts on each step; deployments that enforce BA gates check exactly these keys, otherwise
they land in the run log. Facts from earlier steps are merged at close.

### `REQUIREMENT_ANALYSIS`

| Step | Skill | Facts |
|---|---|---|
| `load_context`, thread reconstruction | `pam-project-context`, `pam-thread-investigator` | — |
| `analyse_requirement` | `pam-ba-requirement` | `br_ids`, `ac_ids`, `open_questions` (draft) |
| spec writing | **this skill** | `dimension_review`; final `br_ids`, `ac_ids`, `open_questions`; `spec_author` |
| data-impact cross-check | `pam-qc-data-impact` | `data_impact_check` |
| independent review | `pam-ba-spec-review` (other agent) | `independent_review` |
| `conclude` | `pam-qc-handoff` | — |

Outcomes such as `REQUIREMENT_READY` (or a deployment's `READY_FOR_DEV`) require all facts and
`independent_review.result` = `ACCEPT`; with `NEEDS_REVISION` close as `REQUIREMENT_GAPS_FOUND`.
`INSUFFICIENT_EVIDENCE` claims nothing.

| Fact | Shape |
|---|---|
| `br_ids` | list of rules: `"BR-… [assumed] <text>"` or `{"id", "text", "assumed": true}`; approved: `{"id", "text", "approved_by": "<person>"}`. The agent or a generic word is never an approver |
| `ac_ids` | list of `"AC-… <measurable Given/When/Then>"` or `{"id", "text"}` |
| `open_questions` | list of `"Q-… …"`; may be empty, must be declared |
| `dimension_review` | `{dimension: result}` — result is BR/AC codes, `"N/A: <reason>"` or `Q-…`; never "ok" |
| `data_impact_check` | `{source: result}` per entity/source checked; "nothing about X" is valid, "checked" is not |
| `spec_author` | writer role + model, e.g. `"ba-writer (model-a)"` |
| `independent_review` | `{"reviewer", "result": "ACCEPT"\|"NEEDS_REVISION", "invocation", "report", "author_model", "reviewer_model", "same_model_note"}` — `reviewer` differs from `spec_author`, is not the writing agent, not a placeholder; missing models is an issue; same model without `same_model_note` is an issue |

```json
{"spec_author": "ba-writer (model-a)",
 "br_ids": ["BR-LEAVE-02 [assumed] An approved request can be cancelled while the start date > today",
            "BR-LEAVE-03 [assumed] Cancelling an approved request restores exactly the request's days"],
 "ac_ids": ["AC-LEAVE-01 Given 5 days left, an approved 2-day request starting tomorrow When cancelled Then Cancelled, balance = 7",
            "AC-LEAVE-02 Given an approved request starting today When cancelled Then rejected, balance unchanged"],
 "open_questions": ["Q-01 [HIGH] Refund days on cancel? A: refund · B: no refund"],
 "dimension_review": {"HAPPY": "AC-LEAVE-01", "BVA": "AC-LEAVE-01, AC-LEAVE-02", "CONC": "BR-LEAVE-05",
                      "INTEG": "N/A: no external system", "TIME": "Q-08"}}
```

```json
{"independent_review": {"reviewer": "spec-reviewer (model-b)", "result": "ACCEPT",
                        "invocation": "<subagent invocation id>", "report": "<project dir>/reports/<work>-spec-review.md",
                        "author_model": "model-a", "reviewer_model": "model-b"}}
```

(A real `dimension_review` covers all 14 dimensions; the example is shortened.)

```
pam task open --project <ID> --type REQUIREMENT_ANALYSIS --goal '<work>: analysis + spec'
pam task step <TASK_ID> analyse_requirement --facts facts-analyse.json
pam task step <TASK_ID> <spec-writing step> --facts facts-write-spec.json
pam task step <TASK_ID> <review step> --facts facts-review.json
pam task close <TASK_ID> --outcome REQUIREMENT_READY --evidence <project dir>/requirements/<spec>.md
```

Step ids beyond those declared in `packs/ba/pack.json` depend on the deployment's playbook; use the
`next_step` the task returns. "Ready" means the spec is complete enough to hand over; rules stay
`[assumed]` until approved (T1) — say so in the result.

### Change request impact

Steps: context → `assess_change` (`pam-ba-requirement`: As-Is, touched rules) → data-impact cross-check
(`data_impact_check`) → rework scope (`pam-qc-test-planning` + section 8: `cr_impact`) → independent review
(`independent_review`, same shape and rules) → conclude.

`cr_impact` = `{"id": "CR-…", "replaced_rules": ["BR-…"], "new_rules": [<br_ids shape>],
"cases_to_redo": [...] | "N/A: <reason>", "regression_zones": ["Z-…"] | "N/A: <reason>"}`; must replace or
add at least one rule.

```json
{"cr_impact": {"id": "CR-03", "replaced_rules": ["BR-LEAVE-02"],
               "new_rules": ["BR-LEAVE-10 [assumed] An approved request can be cancelled until 12:00 the day before the leave"],
               "cases_to_redo": ["every case pointing to BR-LEAVE-02 or AC-LEAVE-02"],
               "regression_zones": "N/A: project has no regression-zone register"}}
```

Accepting or rejecting the `CR-` is still a `DEC-` in `pam-po-decision`, before the new version becomes `APPROVED`.

## 11. MUST

1. Every rule has a `BR-` code, every criterion an `AC-` code in testable Given/When/Then.
2. Every formula has ≥2 hand-worked examples, one at a boundary or rounding case.
3. The state machine includes **forbidden** transitions; the permission matrix includes **blocked** roles.
4. All 14 dimensions + the abuse catalogue, each row ending in BR/AC, `not applicable: reason`, or `Q-`.
5. Legacy-record handling is stated.
6. No invented message text, error codes, thresholds or rounding rules: no source ⇒ `Q-` or `[assumed]`.
7. Never move the document to `APPROVED`; never fill estimates, dates or assignees.
8. Hat-separation rules T1–T5.

## 12. Self-check before independent review

- [ ] Count: `n` BR, `m` AC; every AC points to a BR; every BR has ≥1 AC or a stated reason
- [ ] No vague Then; every threshold has a boundary example
- [ ] Every formula example recomputed once and matches
- [ ] 14-dimension table has no empty cell
- [ ] RR rank shows its calculation
- [ ] Document status and version history correct; no BR marked `[confirmed]` without a `CF-`

## 13. Lessons

Approved guidance arrives through `pam task open`. New lessons are proposed at `pam task close`; only an
approver can promote them.
