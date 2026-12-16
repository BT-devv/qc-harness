---
name: pam-ba-spec-review
description: BA hat (reviewer) — review a spec or User Story INDEPENDENTLY, blind to the writer's reasoning. Blind derivation first, then testability of every BR/AC, gaps/contradictions/ambiguity, cross-check against rules in force and the data-flow map, the 14 dimensions, 8–10 simulated developer misreadings, and the ready-for-dev checklist. Output is a list of findings with severity and a concrete fix; at most one return round. Use when the user says "review the spec", "review the FRS", "review the story", "is the spec ready for dev?", or after pam-ba-spec-writing.
---

# Pam Skill — Independent Spec Review (BA reviewer)

## 1. Purpose & Scope

Serves spec review, and is the independent-review step of `REQUIREMENT_ANALYSIS` and change-request
impact work. Run by a reviewer role on **a different agent and a different model** from the writer (rule
T4 — `pam-ba-requirement`, "Hat-separation rules"). Only one model available ⇒ still run with a blind
context and record `same-model review`.

**Single job: find where the spec will make developers and QC misunderstand.** Do not rewrite the
document, do not make business decisions, do not pick an option for a `Q-`. Passing review **is not
approval**: a passing document only moves to `REVIEWED`, rules stay `[assumed]` (T1).

Output: `<project dir>/reports/<KEY|work-name>-spec-review.md`.

## 2. What "independent" means

| May read | May not read |
|---|---|
| The spec/story under review | the writer's draft notes or session history |
| Original sources: thread, ticket, customer documents | the reasoning parts of the dossier (only its As-Is table, `EV-` evidence log, `Q-`) |
| Project registers — feature inventory, data-flow map + `CF-`, decision log, risk register — **only relevant entries** | specs of other projects |
| The deployment's label taxonomy and abuse/failure catalogue | |

Whoever requests the review passes **paths only**, not a summary of "what I was thinking". If a summary
is attached ⇒ ignore it.

## 3. Procedure — 7 passes, in order

### Pass 1 — Blind derivation (BEFORE opening the spec)
Read only the original sources and the registers. List on your own: rules that must exist, states,
roles, touched entities, consumers, questions that must be asked. Then open the spec. **Anything only on
the reviewer's list is a gap in the spec.**

### Pass 2 — Testability of every BR/AC
For **each** `BR-` and `AC-`: would two independent QCs derive the same concrete expected result?

| Sign of untestability | Example |
|---|---|
| Vague Then | "displays correctly", "shows an error", "handles appropriately" |
| Threshold without a clear boundary | "more than 5 days" — does 5 count? |
| Formula without example, or example computed wrong | recompute every example |
| Missing rounding, unit, order of application | discount before or after tax |
| One rule bundling several conditions | one BR with three branches |
| AC without BR, BR without AC | |

### Pass 3 — Gaps, contradictions, ambiguity
- **Gaps:** a mandatory section of `pam-ba-spec-writing` empty without `not applicable: reason`; forbidden
  transitions; blocked roles; legacy records; error messages.
- **Contradictions:** BR vs BR, BR vs AC, BR vs state machine or permission matrix.
- **Ambiguity:** a sentence with two readings — write both readings down.
- **Fabrication:** message text, error code, threshold or formula without a source and without `[assumed]`/`Q-`.
- **Wrong label:** BR marked `[confirmed]` without a `CF-`; `[observed]`/`[code]` standing as To-Be.

### Pass 4 — Cross-check rules in force and the data-flow map
- Does a new rule contradict a rule in force (`CF-` in the map, `APPROVED` `DEC-`, another `APPROVED`
  spec)? Contradiction without a superseding `CR-`/`DEC-` ⇒ a `BLOCKER` finding.
- Touched entities: does the spec cover **every consumer** in the map's `E-xx` entry? Unmentioned consumer ⇒ finding.
- Entity invariants (totals preserved, never negative…): does any rule break them?

### Pass 5 — 14 dimensions and the abuse/failure catalogue
Check the spec's 14-dimension table: does each dimension end correctly (BR/AC, `not applicable: reason`,
`Q-`)? Does the "not applicable" reason hold — e.g. "`CONC` not applicable" for an action that deducts a
balance does not hold. Walk the abuse/failure catalogue; any item touching the feature on which the spec
is silent ⇒ finding.

### Pass 6 — Simulate 8–10 developer misreadings
Think of 8–10 ways a careful developer could still misread the spec and produce plausible code: flipped
boundary, a forgotten state branch, applying the rule to legacy records, wrong order of calculation, a
forgotten role, a forgotten consumer, no guard against two simultaneous requests, reading "cancel" as
"delete". For each:

| # | Misreading | Rule/AC that prevents it | Prevented? |
|---|---|---|---|
| H-01 | leave days refunded even for a request whose leave date has passed | BR-LEAVE-05 "cancel only before the leave date" + AC-LEAVE-06 | yes |
| H-02 | clicking cancel twice refunds twice | — | **no** ⇒ finding |

A misreading **no rule/AC prevents** ⇒ a finding with a concrete proposed rule/AC.

### Pass 7 — Ready-for-dev checklist
Run the deployment's ready-for-dev checklist (reviewer part) if it has one; otherwise check: every
mandatory section present or justified, every BR testable, every formula exemplified, state machine and
permission matrix complete, legacy handling stated, open `Q-` listed with levels. Each line: pass / fail
(pointing to a finding).

## 4. Findings — severity and format

| Severity | Meaning | Example |
|---|---|---|
| `BLOCKER` | handed to dev as is, it will almost surely be built wrong or QC has no oracle | untestable AC on a money rule; contradicts a rule in force; formula example computed wrong |
| `MAJOR` | easy to misread, fixable this round | missing forbidden transition; missing blocked role; silent on legacy records |
| `MINOR` | wording, formatting, a missing secondary example | |

Every finding has five parts — the writer can fix it without asking:

```
SR-04 [BLOCKER] AC-LEAVE-04 does not state the balance after cancelling
- Where: AC-LEAVE-04 (Then)
- Why wrong: Then only says "request becomes Cancelled"; BR-LEAVE-05 says days are refunded. Two QCs will derive two expectations.
- Found in pass: 2 (testability), 6 (H-03)
- Proposed fix: add "leave balance increases by exactly the request's days" to Then, with example: 5 left, cancel a 2-day request ⇒ 7
```

Each finding belongs to one of three categories: `missing` · `contradiction` · `untestable` (mapping in section 6).

Findings are **proposals**: where a business decision is needed, the proposal is a new `Q-` (level, A/B),
never a rule the reviewer picked.

## 5. Verdict and the one-return rule

| Verdict | When | Outcome | `independent_review.result` | Document |
|---|---|---|---|---|
| `PASS` | **every** finding handled: fixed, or the writer gave a reason and the reviewer accepted it (`"resolved": true` + `resolution`) — including `MINOR` | `SPEC_ACCEPTED` | `ACCEPT` | moves to `REVIEWED` |
| `RETURN` | at least one finding unhandled | `SPEC_CHANGES_REQUESTED` | `NEEDS_REVISION` | stays `DRAFT`, writer fixes |

- **At most one return round.** If findings remain open after round two ⇒ close `RETURN` one last time,
  **no third round**: open items go into the report and "needs you", and the work moves on — the reviewer
  does not block forever. The parent task closes `REQUIREMENT_GAPS_FOUND` or `NEEDS_OWNER_DECISION`; an
  authorised person decides whether to proceed (recorded as a `DEC-`). Never mark an unhandled finding
  `resolved` to get a `PASS`.
- An open `BLOCKER` means never "ready for dev" (readiness requires `ACCEPT`).
- Round two reviews only what was changed, with passes 2 and 3 on that part; no new findings outside the
  changes unless they are `BLOCKER`.

## 6. Closing the step (`pam task`)

Record these facts; deployments that enforce BA gates check exactly these keys, otherwise they land in
the run log.

| Context | Step | Facts |
|---|---|---|
| Standalone spec review | review step (after `load_context`, then `conclude`) | `spec_findings`, `reviewer`, `spec_author`, `author_model`, `reviewer_model` (+ `same_model_note` when equal) |
| Review inside `REQUIREMENT_ANALYSIS` / change-request impact | independent-review step | `independent_review` (shape in `pam-ba-spec-writing`, "Closing the steps") |

Standalone outcomes: `SPEC_ACCEPTED` (rejected while any finding lacks `"resolved": true`) ·
`SPEC_CHANGES_REQUESTED` (rejected when there are no findings) · `INSUFFICIENT_EVIDENCE`.

- `reviewer`: reviewer role + model, e.g. `"spec-reviewer (model-b)"`; differs from `spec_author`, is not
  the writing agent or a generic word ("self", "agent", "ai", "same session"), not a placeholder (`<…>`,
  `TODO`, `tbd`, `n/a`).
- `author_model`, `reviewer_model`: models of writer and reviewer. Missing ⇒ issue. Equal ⇒ `same_model_note`
  required (why only one model, how blindness was kept); the result says "same-model review".
- `spec_author`: writer role + model, from the document header.
- `spec_findings`: `{"missing": [...], "contradiction": [...], "untestable": [...]}`; each finding is a
  string or `{"text", "where", "severity", "resolved", "resolution"}`. No findings at all ⇒
  `"none: <what was checked>"`.
- Mapping from pass 3: gaps → `missing`; contradictions, wrong labels, conflicts with rules in force →
  `contradiction`; ambiguity, fabrication, unmeasurable Then, miscomputed examples → `untestable`.
  `BLOCKER`/`MAJOR`/`MINOR` go in `severity`.

```json
{"spec_author": "ba-writer (model-a)", "reviewer": "spec-reviewer (model-b)",
 "author_model": "model-a", "reviewer_model": "model-b",
 "spec_findings": {
   "missing": [{"text": "SR-02 forbidden transition Cancelled → Approved missing", "where": "section 4", "severity": "MAJOR", "resolved": true, "resolution": "added in v0.3"}],
   "contradiction": [],
   "untestable": [{"text": "SR-04 Then of AC-LEAVE-04 does not state the balance", "where": "AC-LEAVE-04", "severity": "BLOCKER", "resolved": false}]}}
```

```
pam task open --project <ID> --goal 'Review spec <feature> v0.3'
pam task step <TASK_ID> <review step> --facts facts-spec-review.json
pam task close <TASK_ID> --outcome SPEC_CHANGES_REQUESTED --evidence <project dir>/reports/<work>-spec-review.md
```

## 7. Report template

```
# <KEY|work name> — Spec review <version>
Reviewer: <role> · model: <…> · different model from writer: yes/no ("same-model review")
Inputs read: <paths> · Not read: writer's reasoning
Verdict: PASS (SPEC_ACCEPTED) | RETURN (SPEC_CHANGES_REQUESTED), round 1/2 · Ready for dev: yes / no (n BLOCKER)
Counts: BR n (testable k) · AC m (testable j) · 14 dimensions: x/14 ended correctly · H-: 9 misreadings, 2 not prevented
## Gaps from blind derivation
## Findings (BLOCKER first)
## Developer misreading table H-01…H-n
## Ready-for-dev checklist
## Findings still open (round 2)
```

## 8. MUST

1. Blind derivation **before** reading the spec.
2. Never read the writer's reasoning; state what was read, what was not, same or different model.
3. Review **every** BR and AC — no sampling.
4. Recompute every numeric example.
5. 8–10 misreadings, each pointing to a preventing rule/AC or becoming a finding.
6. Every finding has severity, location, reason and a concrete fix.
7. No business decisions; never move the document to `APPROVED`.
8. One return round.
9. The reviewer writes nothing on the tracker; a question comment on the card is done by the writer or lead.

## 9. Self-check

- [ ] Blind-derivation list written before opening the spec
- [ ] BR/AC reviewed = BR/AC in the document
- [ ] Every numeric example recomputed
- [ ] All 14 dimensions; every "not applicable" reason challenged
- [ ] 8–10 H- rows; every "not prevented" row became a finding
- [ ] No finding without a proposed fix
- [ ] Verdict matches the rule: `PASS` only when all findings `resolved`; open BLOCKER ⇒ not ready for dev
- [ ] Facts file has `reviewer` ≠ `spec_author`, findings in the right three categories

## 10. Lessons

Approved guidance arrives through `pam task open`. New lessons are proposed at `pam task close`; only an
approver can promote them.
