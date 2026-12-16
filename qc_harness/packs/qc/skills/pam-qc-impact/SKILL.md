---
name: pam-qc-impact
description: Analyze feature changes and defects from a Quality Control perspective, evaluating regression risks, test scenario coverage, environment readiness, and reproduction criteria.
---

# Pam Skill 04 — Quality Control & Impact Analysis

## 1. Purpose & Scope

The `pam-qc-impact` skill evaluates requirements, code changes, and bug reports from the perspective of a Senior QA/QC Lead. It determines testing readiness, identifies affected workflows, outlines critical test scenarios, evaluates regression hazards, and prevents premature release claims.

## 2. Trigger Conditions

Activate this skill when:
- A developer claims a bug is fixed or a task is ready ("đã lên dev", "đã fix", "deploy stg rồi").
- A new feature or change request is being designed, requiring test matrix estimation.
- A defect is reported in chat and needs reproduction validation and severity assessment.
- Evaluating release readiness for a production deployment.

## 3. Core QC Principles

1. **"Đã lên Dev" != "Prod Ready"**: A deployment to dev or staging only proves code compiled and deployed to a test environment; it does NOT constitute acceptance testing or production readiness.
2. **Never Fabricate Reproduction Steps or Expected Results**: If reproduction steps, expected codes, or business formulas are missing, mark as `UNKNOWN / CLARIFICATION_REQUIRED`. Never fabricate HTTP codes or error messages.
3. **Verify Regression Blast Radius**: Every change to shared modules (e.g., pricing engines, stock valuation, order processing) impacts adjacent workflows.
4. **9-Dimension Testability Gate**: Evaluate every scenario across 9 dimensions. Classify as `MANUAL_DESIGN_READY` vs `AUTOMATION_DESIGN_READY` based on operational feasibility (do NOT use arbitrary fixed time thresholds like 1000ms; sub-second race conditions must be `AUTOMATION_DESIGN_READY`).
5. **Single Responsibility Principle (SRP) for Tests**: Each test case must verify EXACTLY ONE primary concern (separate UI RBAC filtering from Database Invariants).

## 4. Input & Output Contract

### Input Contract
- `feature_or_defect`: Summary of the change or defect.
- `target_environment`: DEV, STAGING, or PRODUCTION.
- `affected_modules`: Modules modified or reported broken.
- `conversation_context`: Chat messages containing logs, screenshots, or error reports.

### Output Contract
Structured QC Impact Dossier containing:
- `defect_assessment`: Expected vs actual behavior, severity (CRITICAL, HIGH, MEDIUM, LOW), reproduction status.
- `affected_user_roles`: User roles affected (Cashier, Store Manager, Accountant, Admin).
- `impacted_modules`: Upstream and downstream modules affected.
- `test_matrix`:
  - Functional test scenarios (Happy path).
  - Negative and edge-case scenarios (Boundary conditions, concurrency, network drop).
- `regression_risks`: Potential side effects on existing stable functionality.
- `environment_readiness`: Verified status across DEV, STAGING, and PROD.
- `release_verdict`: READY_FOR_TESTING, TESTING_BLOCKED, DEFECT_CONFIRMED, NOT_READY_FOR_PROD.

## 5. Step-by-Step Reasoning Procedure

1. **Verify Evidence of Defect**:
   - Is there a reproduction URL, screenshot, error log, or specific customer/order ID?
   - If only a verbal complaint exists ("lỗi rồi"), mark as `REPORTED_FACT (Unconfirmed Defect)`.
2. **Analyze Root Cause & Technical Mechanics**:
   - Check if the issue stems from version mismatch (e.g. `StockValueReport` vs `StockValueReportV2`), concurrency (`DbUpdateConcurrencyException`), data volume timeouts, or missing permissions.
3. **Assess Environment Lifecycle**:
   - Trace deployment progression: Local -> Dev -> Staging -> Prod.
   - Confirm whether QC has signed off on Staging before any Prod discussion.
4. **Identify Regression Blast Radius**:
   - For report changes: Does changing column formulas alter exported Excel numbers used by Accounting?
   - For inventory changes: Does adjusting stock calculation break POS checkout or warehouse transfers?
5. **Formulate Edge Cases & Test Scenarios**:
   - Zero values, negative balances, multi-branch filters, massive data sets (>10,000 rows).

## 7. Validation Checklist
- [ ] Is environment state strictly distinguished (Dev vs Staging vs Prod)?
- [ ] Are regression risks identified for adjacent business modules?
- [ ] Are test scenarios concrete with explicit inputs and expected outputs?
- [ ] Are unverified defects prevented from being reported as confirmed facts?
- [ ] Are test cases compliant with Single Responsibility Principle (UI RBAC separated from DB Invariants)?
- [ ] Is testability evaluated across 9 dimensions without assigning sub-second race conditions to manual QC?
