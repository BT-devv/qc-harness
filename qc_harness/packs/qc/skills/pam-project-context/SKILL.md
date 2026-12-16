---
name: pam-project-context
description: Access, index, and reconcile authoritative project documentation, BRD/FRD, business rules, and test suites across approved project repositories.
---

# Pam Skill 02 — Project Context

## 1. Purpose & Scope

The `pam-project-context` skill retrieves and indexes authoritative project documentation from approved read-only local directories across configured projects. It provides the ground truth for business rules, acceptance criteria, technical architecture, and test cases, preventing hallucinated requirements and ensuring chat discussions are evaluated against documented baselines.

## 2. Trigger Conditions

Activate this skill when:
- Analyzing a requirement or defect against existing project specifications.
- Checking whether a proposed change modifies an established business rule or baseline architecture.
- Looking up documented test cases, user stories, or functional modules for a project.
- Verifying whether a feature mentioned in chat (e.g. `StockValueReportV2`, `Phiếu thu tạm`) has an existing design doc or specification.

## 3. Approved Sources & Allowlist Policy

Only access documentation from explicitly approved roots configured in `config/project-sources.yaml`:
- Document Types: BRD, FRD, SRS, User Stories, API Specs, Test Scenarios, Regression Plans, Release Notes.
- Formats: Markdown (`.md`), Plain Text (`.txt`).
- Prohibited: Never access `.git/`, `.env`, secrets, binary build artifacts, or unapproved directories.
- Privacy & Safety: Never transmit internal project documentation to unapproved external cloud LLMs.

## 4. Input & Output Contract

### Input Contract
- `project_id`: Canonical project identifier (from the workspace profile).
- `topic_keywords`: List of keywords, module names, or entity terms (e.g. `["footer", "đơn hàng", "công nợ"]`).
- `document_category`: Optional filter (`REQUIREMENT`, `TEST_CASE`, `ARCHITECTURE`, `RELEASE`).

### Output Contract
Structured Project Context Dossier containing:
- `project_metadata`: Project ID, repository reference, approved document path.
- `matched_documents`: List of documents matching the query with version, mtime, and section headings.
- `established_business_rules`: Documented rules governing the feature.
- `acceptance_criteria`: Documented acceptance criteria from specifications.
- `test_coverage_status`: Existing test case IDs and scenarios covering the module.
- `documentation_gaps`: Missing, obsolete, or conflicting documentation flagged.

## 5. Step-by-Step Reasoning Procedure

1. **Resolve Project Domain**: Match discussion context to canonical project ID using `config/project-sources.yaml`.
2. **Scan Approved Root**: Locate approved documentation files within the project directory.
3. **Extract Section Context**: Extract relevant headings, subheadings, tables, and formula definitions matching the topic.
4. **Distinguish Document Authority**:
   - Approved BRD/FRD = High authority for business intent.
   - Test Cases = Authority for expected verification behavior, but do NOT override approved BRD changes.
   - Release Notes = Authority for historical deployment state.
5. **Compare Chat Proposal vs Documented Baseline**:
   - Identify whether the chat request is a NEW requirement, a MODIFICATION of an existing rule, or a DEFECT against documented behavior.
6. **Flag Stale Documentation**: If chat consensus has diverged from documented specs without a documentation update, flag as `CONFLICT (Documentation Stale)`.

## 6. Failure & Uncertainty Handling

- **Project Root Not Found / Unapproved**: If a project folder is not in the approved allowlist, return `UNKNOWN (Documentation repository not accessible or unapproved)`. Never invent or guess specifications.
- **Ambiguous Document Version**: If multiple versions exist (e.g. `v1.0.md` and `v2.0.md`), compare modification timestamps and flag any discrepancy.

## 8. Validation Checklist
- [ ] Is every cited document path inside the approved allowlist?
- [ ] Are document versions, paths, and sections explicitly recorded?
- [ ] Are documented business rules distinguished from test cases?
- [ ] Is external AI transmission disabled for confidential files?
