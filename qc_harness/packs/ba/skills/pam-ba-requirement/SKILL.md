---
name: pam-ba-requirement
description: Analyze requirements like an experienced Senior Business Analyst before any spec is written — rebuild context from threads, tickets and project registers, observe As-Is with a source label on every line, contrast As-Is with To-Be, separate confirmed from proposed, draft BR-/AC- codes, and batch open questions Q- into one round with A/B options. Never invents rules, formulas or error copy. Holds the hat-separation rules T1–T5 shared by all BA/PO skills. Use when the user says "analyze this requirement", "clarify the requirement", "the customer wants…", "change the business flow…", or a card is in a BA stage.
---

# Pam Skill 03 — Business Analyst Requirement Analysis

## 1. Purpose & Scope

Serves task type **`REQUIREMENT_ANALYSIS`** (the elicitation phase, before `pam-ba-spec-writing`) and
the As-Is part of a change-request impact assessment. The output is a **requirement dossier**, not a
spec: the spec is written by `pam-ba-spec-writing` from this dossier.

It distinguishes what the business actually wants from implementation details, drafts testable rules
and acceptance criteria, uncovers hidden constraints, and flags ambiguities before engineering begins.

Output location: `<project dir>/reports/<KEY|work-name>-requirement-analysis.md`.

## 2. Hat-separation rules — single source for all BA/PO skills

The same agent may write a requirement, decide on it and test it. These five rules stop it from
writing, approving and grading its own work. `pam-ba-spec-writing`, `pam-ba-spec-review`,
`pam-po-decision` and `pam-po-release` **point here** instead of copying them.

| # | Rule | Consequence |
|---|---|---|
| T1 | Rules, ACs, formulas and messages written by the agent carry **`[assumed]`** until a **person with approval authority** confirms them | Only after approval do they become `[confirmed CF-xx]`; a `DRAFT`/`REVIEWED` document is still `[assumed]` |
| T2 | **QC never uses an unapproved rule as an oracle** to call a bug | Cases built on `[assumed]` rules are `TENTATIVE`; a mismatch is recorded as "needs business confirmation", not FAIL |
| T3 | **The agent never approves product decisions** | In the PO hat the agent frames options and a recommendation; status stays `PROPOSED` until an authorised person decides |
| T4 | **A spec written by one agent is reviewed by a different agent on a different model, blind to the writer's reasoning** (`pam-ba-spec-review`) | If only one model is available, still review with a blind context and record "same-model review" |
| T5 | **A card in a BA stage is BA work, not test work** | A BA-stage card found in a test flow ⇒ tell the user; do BA work only when the user assigns it |

**Person with approval authority** = the user; a project PIC only when the user has delegated that
authority (recorded in the deployment's people/roles config). Someone merely mentioned in a thread is
**not** an approver. The agent is never the approver — even when the user says "if it looks fine to
you, go ahead": that delegation is recorded as a `DEC-` whose decision maker is the user, not as the
agent approving.

Which tracker statuses count as "BA stage" (e.g. `Open`, `Requirement collected`, `Analyzed`) is
declared in the deployment's tracker configuration.

## 3. Trigger Conditions

Activate this skill when:
- A new feature, enhancement, or requirement modification is requested.
- A requirement candidate needs structured decomposition before User Stories or a functional spec.
- Requested changes must be compared against existing system behavior.
- Missing constraints, business rules, or edge cases must be identified in a team request.

## 4. Input & Output Contract

### Input Contract
- `case_context`: thread history and classification from `pam-thread-investigator`.
- `project_context`: existing rules and registers from `pam-project-context`.
- `raw_requirement_text`: raw excerpts describing the desired change.
- Ticket data (description, comments, history, links) read through the tracker adapter (read-only).

### Output Contract
A requirement dossier containing:
- `role_check`: hat, task type, card status (step 0).
- `business_objective`: the commercial or operational purpose (why), measured if measurable.
- `existing_behavior`: As-Is, every line with a source label.
- `requested_behavior`: To-Be, only what the requester said, with source.
- `as_is_vs_to_be`: the comparison table (step 3).
- `confirmed` vs `proposed`: separated (step 4).
- `draft_rules_and_ac`: `BR-` rules (labelled; unapproved = `[assumed]`) and ≥1 `AC-` per rule in Given/When/Then.
- `open_questions`: `Q-01…Q-n`, one batch, HIGH first, each with A/B and consequences.
- `data_impact`: touched entities, consumers, invariants, legacy records; each source checked + result.
- `out_of_scope`, `not_done` (what was not observed/read and why).

## 5. Step-by-Step Procedure

### Step 0 — Enter the right hat
Answer before reading anything else and write it at the top of the dossier:
1. **Is this BA work?** "Is there a bug?" is QC; "which first / do we ship?" is PO (`pam-po-decision`,
   `pam-po-release`). Work touching several hats goes **in sequence**, one output per hat.
2. **Is it a customer report not yet confirmed as a bug or a request?** ⇒ it is a user report; only the
   user or PIC confirms whether it is a bug or a story. This dossier starts only after "it's a requirement".
3. **What status is the card in?** Record it. Rule T5.

### Step 1 — Rebuild context
Never start from one chat message. Run `pam-thread-investigator` on the source thread and every thread
it points to; read the ticket (description, comments, history, links), prior requirement documents of
the project, and the shared business registers:

| Register | Location | Used for |
|---|---|---|
| Feature inventory | `<project dir>/knowledge/feature-inventory.md` | which features exist, on which screen, for which role |
| Data-flow map + `CF-` confirmation log | `<project dir>/knowledge/data-flow-map.md` | touched entities, consumers, confirmed rules |
| Decision log | `<project dir>/knowledge/decision-log.md` | decisions in force, which were superseded |
| Risk register | `<project dir>/knowledge/risk-register.md` | `RR` rank of touched features |

Register missing ⇒ write "no register X" in the dossier; do not build registers at this step.

Record **who asked**, **why**, **who is affected**, and **what was said to be decided and by whom**.
An "ok" in a thread only means "read" until it is clear what it agrees to.

### Step 2 — Observe As-Is, one source label per line
As-Is is **what the system does**, not what a document says. Observe on **test environments only**
(never production), read code only through a read-only branch reader, read documents. Every line carries
exactly one label:

| Label | When | Usable as To-Be / oracle? |
|---|---|---|
| `[doc]` | document **approved for this scope** | yes |
| `[confirmed CF-xx]` | confirmed by an authorised person, traceable | yes |
| `[observed EV-xx]` | measured on a test environment, evidence records the build | **no** — evidence only |
| `[code]` | read from source; may be stale or not deployed | **no** |
| `[assumed]` | inference, convention, or written by the agent (T1) | **no** |

- `[observed]` contradicting `[doc]`/`[confirmed]`, or business-absurd (negative balance, double deduction,
  privilege escalation) ⇒ record as a **suspected defect** and hand to QC; never put it in As-Is as correct.
- Two documents disagree without an approved supersede ⇒ `CONFLICT`; never assume the newer one wins.
  Check creation, approval and effective dates and scope (e.g. full cancellation vs partial return).
- Observation older than the current build ⇒ re-check or downgrade to `[assumed]`.
- Cannot observe (no environment, no access) ⇒ "As-Is not observed: <reason>"; never fill from memory.

### Step 3 — As-Is next to To-Be
One table, one behavior per row. To-Be holds only what **the requester said**, with source; anything the
agent adds to fill gaps goes in the "Proposal" column, never mixed into To-Be.

| # | Behavior | As-Is (label) | To-Be — stated (source) | Agent proposal (`[assumed]`) | Status |
|---|---|---|---|---|---|
| 1 | Cancel an approved leave request | not allowed `[observed EV-02]` | allowed before the leave date (thread, requester) | refund the deducted leave days | `Q-01` |
| 2 | Message when reason is empty | "Please enter a reason" `[observed EV-01]` | not stated | keep as is | agent proposal (LOW) |

Status takes only: `DECIDED (CF-xx/DEC-xx)` · `PROPOSED` · `Q-xx` · `CONFLICT` · `OUT OF SCOPE`.

### Step 4 — Separate confirmed from proposed
- **Confirmed** only when traceable to an `APPROVED` `CF-`/`DEC-` or an approved `[doc]`.
- Everything else is a **proposal** `[assumed]` — even if the agent is sure, even if a developer already
  coded it.
- Never turn a proposal into a decision by writing it into To-Be, an AC, or the ticket description.

### Step 5 — Batch open questions into ONE round
Every place where sources are silent and behavior is affected is a `Q-`. Severity decides who settles it:

| Level | What | Handling |
|---|---|---|
| LOW | validation, formatting, ordinary messages; wrong is visible at once and cheap to fix | agent proposes by convention, listed under "agent proposals" — still `[assumed]`, reviewers can object |
| MEDIUM | core business behavior that touches no value | goes into the question round |
| HIGH | touches money, points/credits, vouchers, receivables, stock, permissions, or unrecoverable data | goes into the question round, listed first |

Each `Q-` follows this shape so the answerer only picks A or B:

```
Q-01 [HIGH] Does cancelling an approved leave request refund leave days?
- Why ask: To-Be allows cancelling but says nothing about the balance. [observed EV-02] cancelling is blocked today.
- A (agent proposal): refund the full deducted days → balance matches the real calendar; must block cancelling after the leave date.
- B: no refund, status change only → balance lower than reality; users must ask HR to fix it by hand.
- Until answered: related BRs stay [assumed], QC keeps cases TENTATIVE (T2).
```

**One round**: all MEDIUM and HIGH `Q-` in one message, HIGH first, numbered continuously. No drip-feeding.
Drafting is the agent's job; **sending to developers or customers needs the user's approval** — put the
draft in the "needs you" part of the result. No one to ask (unattended run) ⇒ keep `Q-` open and continue.

### Step 6 — Cross-check data impact
For each touched entity, look up its `E-xx` entry in the data-flow map (see `pam-qc-data-impact`):
consumers, invariants, legacy records. Record a result for every source checked — "nothing about X" is a
valid result, "checked" is not. Entity missing from the map ⇒ a question or a map note; never invent consumers.

## 6. Failure & Uncertainty Handling — MUST

1. **No fabrication** of rules, formulas, thresholds, error codes, message copy, HTTP codes or retry counts.
   Sources silent ⇒ `Q-` or an `[assumed]` proposal, never written as fact.
2. **Every As-Is line has a source label**; an unlabelled line does not exist.
3. **To-Be holds only what was said**, with source; proposals live in their own column.
4. **Questions go in one round**, each with A/B and the consequence of each option.
5. **Running behavior is not To-Be** just because it runs.
6. **No creating, editing or transitioning tickets** during analysis; never fill estimates, dates or assignees.
7. **Do not conflate implementation with requirement**: "use a cache" is an architecture choice, not a
   business requirement.
8. **Hat-separation rules T1–T5** above.

## 7. Dossier Template

```
# <KEY|work name> — Requirement analysis (DRAFT)
Hat: BA · Task type: REQUIREMENT_ANALYSIS · Card status: <…> · Proposed RR: <RRx | no register>
## Context          — who asked, why, who is affected, sources (thread, ticket, documents)
## As-Is            — labelled table; suspected defects listed separately
## As-Is vs To-Be   — step 3 table
## Confirmed        — each item + CF/DEC
## Proposals        — each item [assumed], LOW/MEDIUM/HIGH
## Draft rules & AC — every To-Be/proposal row becomes a BR- (labelled; unapproved = [assumed])
                      with ≥1 AC- in Given/When/Then; pam-ba-spec-writing keeps the codes
## Open questions   — Q-01…Q-n (one round, HIGH first)
## Data impact      — entities E-xx, consumers, invariants, legacy records; sources checked + results
## Out of scope     — heard but not done this time, and who said so
## Not done         — what was not observed/read, and why
```

## 8. Closing the step (`pam task`)

Task type `REQUIREMENT_ANALYSIS`, step `analyse_requirement`. Record these facts; deployments that
enforce BA gates check exactly these keys, otherwise they land in the run log:

- `br_ids`: non-empty list. Each rule is a string `"BR-LEAVE-02 [assumed] Approved request can be
  cancelled before the leave start date"`, or `{"id", "text", "assumed": true}`, or — only when approved —
  `{"id", "text", "approved_by": "<approver name>"}`. An `approved_by` that is the agent, a generic word
  ("self", "agent", "ai") or a placeholder (`<…>`, `TODO`, `tbd`, `n/a`, empty) is invalid (T1, T3).
- `ac_ids`: non-empty list; each has an `AC-` code **and** measurable content
  (`"AC-LEAVE-01 Given … When … Then balance = 7"`). "Works correctly" / "as expected" is invalid.
- `open_questions`: list of `Q-…`; may be empty but must be declared.

```json
{"br_ids": ["BR-LEAVE-01 Only the requester can cancel their own request (approved: <approver name>)",
            "BR-LEAVE-02 [assumed] An approved request can be cancelled while the leave start date > today"],
 "ac_ids": ["AC-LEAVE-01 Given 5 leave days left and an approved 2-day request starting tomorrow When cancelled Then status Cancelled, balance = 7"],
 "open_questions": ["Q-01 [HIGH] Refund leave days on cancelling an approved request? A: full refund · B: no refund"]}
```

```
pam task step <TASK_ID> analyse_requirement --facts facts-analyse.json
```

The following steps (spec writing, data-impact cross-check, independent review) are in `pam-ba-spec-writing`.

## 9. Validation Checklist
- [ ] Hat, task type and card status recorded; a BA-stage card has no test step
- [ ] Business objective stated without technical jargon
- [ ] Context built from thread + ticket + registers, not from one message
- [ ] Every As-Is line labelled; no `[observed]`/`[code]` line stands as To-Be
- [ ] Suspected defects separated from As-Is
- [ ] Draft `BR-`/`AC-` list exists; unapproved rules carry `[assumed]`
- [ ] No message, error code, formula or threshold without a source
- [ ] Every "confirmed" item points to an approved CF/DEC/[doc]
- [ ] Every `Q-` has a level, A/B and consequences; one round, HIGH first
- [ ] Data-flow map checked for each entity, with a result per source
- [ ] "Not done" honestly lists what was not observed

## 10. Lessons

Approved guidance arrives through `pam task open`. New lessons are proposed at `pam task close`; only an
approver can promote them.
