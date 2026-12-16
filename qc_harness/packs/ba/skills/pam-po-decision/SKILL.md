---
name: pam-po-decision
description: Track product decisions, priorities, scope changes, commitments, and governance from a Senior Product Owner perspective — keep the DEC- decision log (PROPOSED/APPROVED/REJECTED/SUPERSEDED, who decided, source, date, what it supersedes), tell messages apart from decisions and mentions apart from assignments, control release scope against a baseline, rank the backlog by value × RR × developer-reported effort, and turn recurring user reports and bugs into backlog proposals. Approved decisions that change test expectations produce CF- entries QC can use as oracle. Use when the user asks "is this decided?", "who decided?", "prioritize", "scope of this release", "trade-off", or a change request CR- needs a decision.
---

# Pam Skill 05 — Product Owner Decision Tracking

## 1. Purpose & Scope

Serves task type **`PO_DECISION_SUPPORT`**, the decision step of release readiness
(`pam-po-release`), and the accept/reject decision for a change request `CR-`. Backlog ranking and
scope control run as analysis work whose output goes into the decision log.

**Hat-separation rules T1–T5**: see `pam-ba-requirement`, section "Hat-separation rules". In the PO hat
the key rule is **T3: the agent never approves product decisions** — it frames options and a
recommendation, and every `DEC-` it records stays `PROPOSED` until an authorised person decides.

Decision log: `<project dir>/knowledge/decision-log.md`. Older per-project decision files are read as
legacy logs; new decisions go into `decision-log.md` with a back-reference. One log is shared by the QC,
BA and PO hats — not one copy per hat.

## 2. Trigger Conditions

Activate this skill when:
- Evaluating whether a request is an approved decision or an open suggestion.
- Detecting scope changes, feature cutbacks, or requirement overrides.
- Determining confirmed task ownership vs informal mentions.
- Ranking a backlog, controlling release scope, or deciding on a `CR-`.
- Assessing blockers, delivery timelines, and milestone commitments.

## 3. Core PO Decision Principles

| Principle | Meaning |
|---|---|
| A message is not a decision | "maybe drop column X", "I think we should…", "ok" ⇒ `PROPOSED` until an authorised person states clearly what is decided |
| Know what "ok" agrees to | read ≠ agreed; agreeing to the idea ≠ deciding the details |
| Mention ≠ assignment | tagging someone ("Alex, can you check?") makes them the person asked; separate **requester**, **confirmed assignee**, **reviewer**, **approver** |
| Newer does not win by itself | a message from someone without authority does not override an `APPROVED` `DEC-`; that needs a new `DEC-` from an authorised person |
| Coded ≠ decided | running behavior is `[observed]`, not a decision |
| The agent is never the decision maker | even when delegated ("if it looks fine, go ahead") — record a `DEC-` with the user as decision maker and the delegation as source |

Who may decide what is configured per deployment (people and roles). No such table ⇒ **only the user**
decides product questions.

## 4. Input & Output Contract

### Input Contract
- `conversation_timeline`: chronological events from `pam-thread-investigator`.
- `stakeholder_roles`: participants mapped to roles (client, PM, PO, tech lead, dev, QA).
- `topic`: feature, rule, release or issue under discussion.
- Tracker data read through the tracker adapter (read-only).

### Output Contract — one decision-log row

| Field | Required | Notes |
|---|---|---|
| `DEC-<n>` | yes | numbers never reused |
| Topic, scope | yes | which feature / rule / release |
| Options considered | yes | A/B with consequences (from `Q-` if any) |
| Decision | yes | one checkable sentence |
| Status | yes | `PROPOSED` · `APPROVED` · `REJECTED` · `SUPERSEDED` |
| Decided by | when `APPROVED`/`REJECTED` | **role** + login name; must hold authority |
| Source | yes | ticket + comment, message (thread + anchor), minutes — traceable |
| Date | yes | date of the decision, not of recording |
| Supersedes | when applicable | `SUPERSEDES DEC-xx`; the old row becomes `SUPERSEDED by DEC-yy`, never deleted |
| Rules/AC touched | when applicable | `BR-`, `AC-`, `CR-` |
| `CF-` produced | when `APPROVED` **and** it changes a test expectation | see section 6 |
| Notes | when applicable | `source says decided, decision maker missing` · `conflicting sources` · `Q-` raised |

Also report: `ownership_matrix` (requester, confirmed assignee, reviewers, approver), `blockers`
(what exactly is missing, who holds the key), `deadline_and_priority` (only explicit, sourced dates).

## 5. Step-by-Step Procedure

1. **Identify proposals**: detect options being introduced ("what if we do option 1…", "I propose dropping X").
2. **Trace approval evolution**: accepted by an authorised person, countered, or left pending.
3. **Detect superseded decisions**: record the full chain — previous decision → reason → new decision.
   Always check the latest messages of the thread for a later change.
4. **Analyze blocker causality**: what is missing (ticket, API spec, access, test data) and who holds it.
5. **Verify deadlines**: record a date only when explicitly stated; never fabricate dates or estimates.

### Two common cases when building the log from real sources

**Source says "decided" but not who decided** ("agreed", "team aligned", "lead confirmed"):
- "Decided by" = `unknown — source only says "<quote ≤ 8 words>"`.
- Status **`PROPOSED`**, never `APPROVED`; note `source says decided, decision maker missing`.
- List every such row under **"Decision maker to confirm"** and ask **once** (batched into "needs you").
  After an authorised person confirms ⇒ fill name and confirmation source, then set `APPROVED`.

**Two sources disagree about the same decision** (e.g. a document drops feature X from the release while
a card is implementing X):
- One single `DEC-` row, status **`PROPOSED`**; Source lists **both**, each with its date; note
  `conflicting sources`.
- Raise one `Q-` for the authorised person: "A: per <source 1> · B: per <source 2>", with consequences.
- **Never pick the newer source**, the "more official" one, or the one matching running behavior.

## 6. Approved decision ⇒ `CF-` for QC

Only an `APPROVED` decision **that changes a test expectation** produces a `CF-`. Decisions that do not
touch expectations (release scope, priority order, deferrals) leave the column `—`.

1. Add a `CF-xx` row to the **"CF confirmation log"** section of `<project dir>/knowledge/data-flow-map.md`:
   date, who confirmed (role), where (`DEC-xx` + original source), content as one checkable sentence.
   No such section yet ⇒ **create it with the first `CF-`**, following the data-flow-map template of
   `pam-qc-data-impact`.
2. Write the `CF-xx` number in the `DEC-` row.
3. Related BR/AC change label `[assumed]` → `[confirmed CF-xx]`; QC drops `TENTATIVE` from cases built on them.
4. `DEC-` becomes `REJECTED` or `SUPERSEDED` ⇒ find every BR/AC/case carrying the related codes and fix the whole set.

A `PROPOSED` `DEC-` produces **no** `CF-` and is never an oracle (T2).

## 7. Release scope control

1. **Baseline:** when a release is agreed, record its item list (stories/CRs/bugs) as one `DEC-`
   "scope of release <name>". No such `DEC-` ⇒ the release has no scope yet; tell the user, do not create it.
2. **Every change** after the baseline — add, remove, defer — is its own `DEC-` pointing to the scope `DEC-`.
3. **Scope-creep warning** when: items are added without removing equivalent ones; RR1/RR2 items are added
   while less test time remains than in previous releases (use measured numbers, not guesses); or total
   developer-reported effort exceeds the baseline. The warning shows the numbers and proposes what to cut —
   the user decides.
4. Never change dates, assignees or defer items on the tracker without an `APPROVED` `DEC-`.

## 8. Backlog ranking

```
Priority score = Value × RR factor ÷ Effort
```

| Component | Scale | Source |
|---|---|---|
| Value | 1–3: 3 = money/customer/compliance loss if not done · 2 = core flow slow or manual · 1 = convenience | requester / user; the agent only **proposes** `[assumed]` with reasons |
| RR factor | RR1 = 4 · RR2 = 3 · RR3 = 2 · RR4 = 1 — rank of the touched feature in the risk register | `risk-register.md`; not ranked ⇒ RR1 |
| Effort | points / person-days **reported by developers** | developer estimate on the tracker or a sourced developer statement |

- **No effort ⇒ no score.** The item goes to "cannot rank — waiting for developer effort" with the name
  of who to ask. Never estimate on their behalf, never fill estimates.
- The score is a **proposed order**; the final order is a user `DEC-`. State which items were pushed down and why.
- Open bugs in an RR1 feature with impact 3 are always listed first, separately, even with a low score —
  for visibility, not auto-promotion.

Example (generic domain, made-up numbers):

| Item | Value | RR | Effort (dev) | Score |
|---|---|---|---|---|
| Block using one discount code twice | 3 | RR1 (4) | 2 | 6.0 |
| Export order list to file | 2 | RR3 (2) | 1 | 4.0 |
| Change button colour | 1 | RR4 (1) | 0.5 | 2.0 |
| Change delivery-fee formula | 3 | RR1 (4) | none yet | — waiting for dev |

## 9. From user reports and recurring bugs to the backlog

1. Read user reports and closed/open bugs in the period the user names, **current project only**.
2. Group by feature and behavior pattern (same screen, same action, same entity).
3. A pattern seen ≥2 times ⇒ one **backlog proposal**: a `PROPOSED` `DEC-` with the source list, count,
   feature, RR rank and what to do.
4. A user report not confirmed as a bug by the user/PIC **stays a user report** — the proposal does not
   turn it into a bug and does not close it.
5. A pattern that reveals a requirement defect (missing/wrong rule) ⇒ suggest a `CR-` to the BA and tag
   the root cause as a requirement gap.

## 10. Closing the step (`pam task`)

| Task type | Step | Facts |
|---|---|---|
| `PO_DECISION_SUPPORT` | `frame_decision` (then `assess_impact`, `conclude`) | no gate; outcomes `RECOMMENDATION_READY` · `NEEDS_OWNER_DECISION` · `INSUFFICIENT_EVIDENCE` |
| Release readiness (`pam-po-release`) | decision step after status collection | `decision` |
| Change request | no dedicated step | accept/reject the `CR-` as a `DEC-`; close the impact task as assessed or `NEEDS_OWNER_DECISION` |

`decision` = `{"by": "<decision maker name>", "result": "<GO|GO_WITH_RISKS|NO_GO>", "where": "<source>",
"dec": "DEC-xx"}`. Declare it only when the `DEC-` is `APPROVED`: `by` is a named authorised person and
`where` is traceable. Every product decision (release go/no-go, UAT accept/reject) requires `decision`;
`by` must not be the agent, a generic word ("self", "agent", "ai") or a placeholder (`<…>`, `TODO`,
`tbd`, `n/a`, empty). While the `DEC-` is `PROPOSED` ⇒ **do not declare `decision`**; close with
`NEEDS_OWNER_DECISION`.

```json
{"decision": {"by": "<decision maker name>", "result": "GO_WITH_RISKS", "where": "<comment on the release epic, date>", "dec": "DEC-007"}}
```

```
pam task open --project <ID> --type PO_DECISION_SUPPORT --goal '<topic>: options for the PO'
pam task close <TASK_ID> --outcome NEEDS_OWNER_DECISION --evidence <project dir>/knowledge/decision-log.md
```

## 11. MUST

1. Every decision has a `DEC-`, status, traceable source and date; `APPROVED` has an authorised decision maker.
2. The agent never moves a `DEC-` to `APPROVED`/`REJECTED`.
3. Messages, an "ok", and running behavior are not decisions.
4. A mention is not an assignment; separate requester / assignee / reviewer / approver.
5. Superseding never deletes the old row; record `SUPERSEDES`.
6. `APPROVED` changing a test expectation ⇒ `CF-` in the CF confirmation log (create the section if missing).
7. "Decided" without a decision maker, or conflicting sources ⇒ `PROPOSED`; never pick a side.
8. Effort only from developers; no effort ⇒ no score. Never fill estimates, dates or assignees.
9. Every scope change after the baseline is a `DEC-`; creep is warned with numbers.

## 12. Validation Checklist
- [ ] Every row has a traceable source (not "it was said in chat")
- [ ] No `APPROVED` `DEC-` decided by the agent, by someone without authority, or by "unknown"
- [ ] "Source says decided, decision maker missing" rows are `PROPOSED` and listed under "Decision maker to confirm"
- [ ] Conflicting sources ⇒ one `PROPOSED` `DEC-` listing both sources + dates, with a `Q-`
- [ ] Latest messages of the thread checked for a later change
- [ ] Every `APPROVED` touching behavior has a `CF-`; every `SUPERSEDED` points to its replacement
- [ ] No effort in the ranking table that was not reported by a developer
- [ ] Backlog proposals from user reports do not call them bugs

## 13. Integration notes

- Chat context: `pam-thread-investigator` (deployment-approved sources only).
- Tracker: read through the tracker adapter; user-report open/close follows the deployment's tracker
  workflow configuration. Developer effort = the estimate developers set on their own tasks.
- Messaging developers or customers to ask for a decision needs user approval — draft it into "needs you".

## 14. Lessons

Approved guidance arrives through `pam task open`. New lessons are proposed at `pam task close`; only an
approver can promote them.
