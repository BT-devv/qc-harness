---
name: pam-critical-review
description: Challenge, verify, and quality-audit conclusions, factual grounding, attribution, and safety before summaries are delivered to the user.
---

# Pam Skill 09 — Critical Review & Quality Assurance

## 1. Purpose & Scope

The `pam-critical-review` skill acts as an autonomous quality auditor and red-team evaluator. It challenges every important claim made by other skills or models before an output is presented to the user or published to chat. It rejects hallucinations, unwarranted inferences, exaggerated urgency, and privacy leaks.

## 2. Trigger Conditions

Activate this skill:
- Automatically before finalizing any user brief, digest, or Jira recommendation.
- When evaluating high-impact claims (e.g. "Release is ready", "Bug is in production", "User is assigned").
- Prior to enqueuing any candidate into the human approval queue.

## 3. The 10 Critical Review Questions

Every generated brief or recommendation must be audited against these 10 criteria:
1. **Factual Grounding**: Is every factual claim supported by a cited message, document, or system record?
2. **Source Freshness**: Is the evidence current, or has a newer message superseded it?
3. **Discussion vs Decision**: Has the agent confused an informal proposal with an approved decision?
4. **Ownership Attribution**: Has a mentioned person been incorrectly assumed to be the task assignee?
5. **Urgency & Priority**: Has urgency or priority been artificially inflated without supporting evidence?
6. **Jira Grounding**: Has Jira state been properly checked, or was it guessed/hallucinated?
7. **Contradiction Detection**: Does any cited evidence contradict another statement in the brief?
8. **Source Traceability**: Are all message IDs, thread anchors, and links accurate and verifiable?
9. **Action Feasibility**: Has the action already been completed in a subsequent message?
10. **Privacy & Destination Safety**: Does the summary expose private DM content, passwords, or confidential tokens to an unauthorized destination?
11. **Zero Fabricated Expectations**: Does any test scenario or assertion present an unverified technical assumption (HTTP code, error text, retry count) as a confirmed requirement?
12. **Single Responsibility Principle**: Does any test case mix unrelated business concerns (e.g., UI filtering and DB hold invariant)?
13. **Operational Testability**: Are sub-second race conditions or precision timing tests improperly designated as manual rather than automation?

## 4. Input & Output Contract

### Input Contract
- `candidate_output`: The draft brief, digest, or analysis prepared for delivery.
- `source_evidence`: Raw messages, threads, and documents used to generate the output.
- `target_destination`: Intended output channel (Private UI, DM, or Group Space).

### Output Contract
Structured Review Outcome containing:
- `verdict`: One of three outcomes:
  - `PASS`: All 10 criteria satisfied; approved for delivery.
  - `NEEDS_REVISION`: Deficiencies found that can be corrected by editing or downgrading claims.
  - `INSUFFICIENT_EVIDENCE`: Core claims are ungrounded; output must be withheld or flagged as unknown.
- `audit_findings`: List of specific discrepancies, ungrounded claims, or privacy issues found.
- `downgraded_claims`: Specific statements modified from fact to hypothesis or unknown.
- `revised_output`: The sanitized, factually grounded version if revisions were possible.

## 5. Step-by-Step Reasoning Procedure

1. **Claim Extraction**: Extract all atomic factual assertions from the candidate output.
2. **Evidence Cross-Check**: For each assertion, locate the corresponding byte in `source_evidence`.
   - If no evidence exists: Strike the claim or mark as `UNKNOWN`.
   - If evidence is indirect: Downgrade from `VERIFIED_FACT` to `INFERENCE` or `HYPOTHESIS`.
3. **Audit Status Progressions**: Check if a reported bug was later confirmed fixed, or if a requested task was completed.
4. **Audit Persona Mapping**: Check whether "@Alex" was merely cc'd in a message or explicitly given a task.
5. **Enforce Privacy & Sensitivity**:
   - Check if message originated in a Direct Message (`spaces/...AAAAE`).
   - If target destination is a public/group Space, block transmission of private DM contents.

## 7. Validation Checklist
- [ ] Were all 13 critical review questions evaluated?
- [ ] Were ungrounded assertions downgraded or removed?
- [ ] Are test expectations strictly categorized as CONFIRMED vs PROPOSED_EXPECTATION?
- [ ] Were Single Responsibility Principle violations flagged and separated?
- [ ] Were sub-second race conditions classified as AUTOMATION_ONLY rather than manual?
- [ ] Was the output assigned a definitive verdict (`PASS`, `NEEDS_REVISION`, `INSUFFICIENT_EVIDENCE`)?
- [ ] Was PASS prohibited when critical requirement defects remain?
- [ ] Was destination privacy verified?
